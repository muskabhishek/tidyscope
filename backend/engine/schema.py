"""Semantic schema inference on the raw (all-string) DataFrame.

For every column we work out:
  * which tokens mean "missing" and which ambiguous tokens ("None") are real categories
  * the semantic type (identifier, numeric, categorical, datetime, compound, ...)
  * formatting problems (stray whitespace, thousands separators, currency/percent signs)
  * category spelling variants that should probably be merged

Every decision carries human-readable `evidence`, so the UI can explain *why*.
"""

from __future__ import annotations

import re
import warnings
from dataclasses import asdict, dataclass, field

import pandas as pd
from rapidfuzz import fuzz

# Tokens that (almost) always mean "no value recorded".
MISSING_TOKENS = {
    "", "na", "n/a", "n.a.", "nan", "null", "#n/a", "#na", "<na>", "?", "-", "--",
    "missing", "undefined", "#null!", "not available",
}
# Tokens that may mean "missing" OR be a legitimate category ("no disorder").
AMBIGUOUS_TOKENS = {"none", "nil"}

BOOLEAN_PAIRS = [{"true", "false"}, {"yes", "no"}, {"y", "n"}, {"t", "f"}]
CURRENCY_CHARS = "$€£₹¥"
THOUSANDS_RE = re.compile(r"^[-+]?\d{1,3}(,\d{3})+(\.\d+)?$")
COMPOUND_RE = re.compile(r"^\s*(-?\d+(?:\.\d+)?)\s*([/x×])\s*(-?\d+(?:\.\d+)?)\s*$")
ID_NAME_RE = re.compile(
    r"(^|[\s_\-.])(id|uuid|guid|key|identifier)$|^(id|uuid|guid)([\s_\-.]|$)|[a-z]Id$",
    re.IGNORECASE,
)
# Extra words that do not change the meaning of a category ("Normal" vs "Normal Weight").
FILLER_WORDS = {
    "weight", "level", "type", "category", "status", "group", "class", "grade",
    "value", "only", "the", "a", "an", "of", "and",
}

TYPE_THRESHOLD = 0.95  # share of values that must parse for a type to be accepted
DATETIME_THRESHOLD = 0.90
SAMPLE_SIZE = 5000


@dataclass
class CategoryVariant:
    canonical: str
    variants: list[str]
    counts: dict[str, int]
    confidence: str  # "high" | "medium" | "low"
    kind: str  # "case_whitespace" | "typo" | "subset"
    reason: str

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class ColumnSchema:
    name: str
    semantic_type: str
    target_dtype: str  # "float" | "int" | "category" | "datetime" | "bool" | "string"
    role: str = "feature"  # "feature" | "identifier" | "constant"
    n_rows: int = 0
    n_values: int = 0  # non-missing after token decisions
    n_unique: int = 0
    missing_tokens: dict[str, int] = field(default_factory=dict)
    ambiguous_tokens: dict[str, dict] = field(default_factory=dict)
    whitespace_issues: int = 0
    numeric_strip: list[str] = field(default_factory=list)
    invalid_values: list[str] = field(default_factory=list)
    n_invalid: int = 0
    compound: dict | None = None
    category_variants: list[CategoryVariant] = field(default_factory=list)
    evidence: list[str] = field(default_factory=list)

    @property
    def missing_count(self) -> int:
        n = sum(self.missing_tokens.values())
        n += sum(v["count"] for v in self.ambiguous_tokens.values() if v["decision"] == "missing")
        return n

    def to_dict(self) -> dict:
        d = asdict(self)
        d["missing_count"] = self.missing_count
        return d


@dataclass
class DatasetSchema:
    columns: dict[str, ColumnSchema]

    @property
    def identifier_columns(self) -> list[str]:
        return [c.name for c in self.columns.values() if c.role == "identifier"]

    def to_dict(self) -> dict:
        return {name: col.to_dict() for name, col in self.columns.items()}


# --------------------------------------------------------------------------- #
# Public API
# --------------------------------------------------------------------------- #
def infer_schema(raw: pd.DataFrame) -> DatasetSchema:
    return DatasetSchema(columns={c: infer_column(c, raw[c]) for c in raw.columns})


def infer_column(name: str, raw: pd.Series) -> ColumnSchema:
    s = raw.astype(str)
    stripped = s.str.strip()
    lower = stripped.str.lower()
    n_rows = len(s)

    strong_mask = lower.isin(MISSING_TOKENS)
    amb_mask = lower.isin(AMBIGUOUS_TOKENS)
    values = stripped[~strong_mask & ~amb_mask]

    col = ColumnSchema(
        name=name,
        semantic_type="empty",
        target_dtype="string",
        n_rows=n_rows,
        whitespace_issues=int((s != stripped).sum()),
        missing_tokens=_token_counts(stripped[strong_mask]),
    )

    _detect_type(col, values)
    _decide_ambiguous(col, stripped[amb_mask], values)

    # Final counts reflect the ambiguous-token decision.
    kept = [t for t, v in col.ambiguous_tokens.items() if v["decision"] == "category"]
    final_values = pd.concat([values, stripped[stripped.isin(kept)]]) if kept else values
    col.n_values = len(final_values)
    col.n_unique = int(final_values.nunique())

    _detect_role(col, values)

    if col.semantic_type in {"categorical", "binary"} and col.role == "feature":
        col.category_variants = find_category_variants(final_values.value_counts().to_dict(), name)

    if col.whitespace_issues:
        col.evidence.append(f"{col.whitespace_issues} value(s) have leading/trailing spaces.")
    return col


# --------------------------------------------------------------------------- #
# Type detection
# --------------------------------------------------------------------------- #
def _detect_type(col: ColumnSchema, values: pd.Series) -> None:
    n = len(values)
    if n == 0:
        col.semantic_type, col.role = "empty", "constant"
        col.evidence.append("Every value is missing.")
        return

    sample = values.sample(min(n, SAMPLE_SIZE), random_state=0) if n > SAMPLE_SIZE else values
    n_unique = values.nunique()

    # 1. Numeric (possibly with thousands separators, %, currency).
    parsed, strip = parse_numeric(values)
    ok = parsed.notna()
    # Accept as numeric if nearly everything parses, or if the leftovers are a couple of junk tokens.
    if ok.mean() >= TYPE_THRESHOLD or (ok.mean() >= 0.8 and values[~ok].nunique() <= 2):
        col.numeric_strip = strip
        bad = values[~ok]
        col.n_invalid = int(len(bad))
        col.invalid_values = sorted(bad.unique().tolist())[:10]
        nums = parsed[ok]
        is_int = bool((nums == nums.round()).all())
        col.target_dtype = "int" if is_int else "float"
        uniq = nums.nunique()
        if uniq == 1:
            col.semantic_type = "constant"
        elif uniq == 2:
            col.semantic_type = "binary"
        elif is_int and uniq <= 15:
            col.semantic_type = "numeric_discrete"
        else:
            col.semantic_type = "numeric_continuous"
        col.evidence.append(f"{ok.mean():.0%} of values are numbers.")
        if strip:
            col.evidence.append(f"Numbers contain formatting characters {strip} that must be removed.")
        if col.n_invalid:
            col.evidence.append(
                f"{col.n_invalid} value(s) are not numbers (e.g. {col.invalid_values[:3]}) and will become missing."
            )
        if col.semantic_type == "numeric_discrete":
            col.evidence.append(f"Whole numbers with only {uniq} distinct values — likely a rating/ordinal scale.")
        return

    # 2. Compound numeric like "126/83" (blood pressure) or "1920x1080".
    m = sample.str.extract(COMPOUND_RE)
    matched = m[0].notna()
    if matched.mean() >= TYPE_THRESHOLD and m.loc[matched, 1].nunique() == 1:
        sep = m.loc[matched, 1].iloc[0]
        col.semantic_type, col.target_dtype = "compound", "string"
        col.compound = {"separator": sep, "new_columns": _compound_names(col.name)}
        col.evidence.append(
            f"Values look like two numbers joined by '{sep}' (e.g. '{sample[matched].iloc[0]}'); "
            "they should be split into separate numeric columns."
        )
        return

    # 3. Boolean words.
    lowered = set(values.str.lower().unique())
    if any(lowered == pair or (lowered < pair and len(lowered) == 1) for pair in BOOLEAN_PAIRS):
        col.semantic_type = "boolean" if len(lowered) == 2 else "constant"
        col.target_dtype = "bool"
        col.evidence.append(f"Only boolean-like values {sorted(lowered)}.")
        return

    # 4. Datetime.
    if sample.str.contains(r"\d").mean() >= DATETIME_THRESHOLD:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            dt = pd.to_datetime(sample, errors="coerce", format="mixed")
        if dt.notna().mean() >= DATETIME_THRESHOLD:
            col.semantic_type, col.target_dtype = "datetime", "datetime"
            col.evidence.append(f"{dt.notna().mean():.0%} of values parse as dates.")
            return

    # 5. Text vs categorical.
    avg_len = sample.str.len().mean()
    avg_words = sample.str.split().str.len().mean()
    unique_ratio = n_unique / n
    if n_unique == 1:
        col.semantic_type, col.target_dtype = "constant", "category"
        col.evidence.append("Only one distinct value.")
    elif avg_len > 40 or (unique_ratio > 0.5 and avg_words > 3):
        col.semantic_type, col.target_dtype = "text", "string"
        col.evidence.append(f"Long free text (avg {avg_len:.0f} chars, {unique_ratio:.0%} unique).")
    else:
        col.semantic_type = "binary" if n_unique == 2 else "categorical"
        col.target_dtype = "category"
        col.evidence.append(f"{n_unique} distinct labels across {n} values.")
        if n_unique > 50:
            col.evidence.append("High cardinality — may need grouping before modelling.")


def parse_numeric(values: pd.Series) -> tuple[pd.Series, list[str]]:
    """Parse strings to numbers, detecting which formatting characters to strip."""
    strip: list[str] = []
    cleaned = values.str.strip()
    for ch in CURRENCY_CHARS:
        if cleaned.str.startswith(ch).mean() > 0.5:
            strip.append(ch)
    if cleaned.str.endswith("%").mean() > 0.5:
        strip.append("%")
    if strip_chars(cleaned, strip).str.match(THOUSANDS_RE).mean() > 0.2:
        strip.append(",")
    return pd.to_numeric(strip_chars(cleaned, strip), errors="coerce"), strip


def strip_chars(series: pd.Series, chars: list[str]) -> pd.Series:
    for ch in chars:
        series = series.str.replace(ch, "", regex=False)
    return series.str.strip()


def _compound_names(name: str) -> list[str]:
    if re.search(r"blood\s*pressure|\bbp\b", name, re.IGNORECASE):
        return ["Systolic BP", "Diastolic BP"]
    return [f"{name} (1)", f"{name} (2)"]


# --------------------------------------------------------------------------- #
# Ambiguous tokens & roles
# --------------------------------------------------------------------------- #
def _decide_ambiguous(col: ColumnSchema, amb: pd.Series, values: pd.Series) -> None:
    if amb.empty:
        return
    categorical = col.semantic_type in {"categorical", "binary", "constant"} and col.target_dtype == "category"
    for token, count in amb.value_counts().items():
        share = count / col.n_rows
        if len(values) == 0:
            decision, reason = "missing", "The column has no other values."
        elif categorical and (share >= 0.02 or count >= 5):
            decision = "category"
            reason = (
                f"'{token}' appears {count} times ({share:.0%}) next to other labels "
                f"({', '.join(map(str, values.value_counts().index[:3]))}), so it most likely means "
                f"'no {col.name.lower()}' rather than a missing value."
            )
        elif categorical:
            decision = "missing"
            reason = f"'{token}' is rare ({count} rows) in a categorical column; treating it as missing."
        else:
            decision = "missing"
            reason = f"'{token}' cannot be a valid value in a {col.semantic_type.replace('_', ' ')} column."
        col.ambiguous_tokens[str(token)] = {"count": int(count), "decision": decision, "reason": reason}
        col.evidence.append(reason)

    # A kept category can turn a 1- or 2-label column into a binary/categorical one.
    kept = [t for t, v in col.ambiguous_tokens.items() if v["decision"] == "category"]
    if kept and categorical:
        n_labels = values.nunique() + len(kept)
        col.semantic_type = "binary" if n_labels == 2 else "categorical"
        col.evidence[0] = (
            f"{n_labels} distinct labels (including {', '.join(repr(t) for t in kept)}) "
            f"across {col.n_rows} values."
        )


def _detect_role(col: ColumnSchema, values: pd.Series) -> None:
    if col.semantic_type in {"constant", "empty"}:
        col.role = "constant"
        return
    n = len(values)
    if n == 0:
        return
    unique_ratio = values.nunique() / n
    name_hint = bool(ID_NAME_RE.search(col.name.strip()))

    if name_hint and unique_ratio >= 0.95:
        col.role = col.semantic_type = "identifier"
        col.evidence.append(
            f"Name looks like an ID and {unique_ratio:.0%} of values are unique — "
            "excluded from statistics and modelling."
        )
        return
    if col.target_dtype == "int" and unique_ratio == 1 and n >= 10:
        nums = pd.to_numeric(strip_chars(values, col.numeric_strip), errors="coerce").dropna()
        if len(nums) == n and nums.max() - nums.min() + 1 == n:
            col.role = col.semantic_type = "identifier"
            col.evidence.append("Every value is unique and consecutive — looks like a row number.")
            return
    if (
        col.semantic_type == "categorical"
        and unique_ratio == 1
        and n >= 20
        and values.str.contains(r"\d").mean() > 0.9
        and not values.str.contains(r"\s").any()
    ):
        col.role = "identifier"
        col.semantic_type = "identifier"
        col.evidence.append("Every value is a unique code — looks like an identifier.")


def _token_counts(series: pd.Series) -> dict[str, int]:
    return {str(k) if k != "" else "(blank)": int(v) for k, v in series.value_counts().items()}


# --------------------------------------------------------------------------- #
# Category variants
# --------------------------------------------------------------------------- #
def _norm(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", value.lower()).strip()


def find_category_variants(counts: dict[str, int], column_name: str = "") -> list[CategoryVariant]:
    """Suggest merges for labels that are probably the same category."""
    counts = {str(k): int(v) for k, v in counts.items()}
    suggestions: list[CategoryVariant] = []

    # 1. Same text after normalising case / whitespace / punctuation -> high confidence.
    groups: dict[str, list[str]] = {}
    for label in counts:
        groups.setdefault(_norm(label), []).append(label)
    representatives: dict[str, int] = {}
    for key, labels in groups.items():
        labels.sort(key=lambda l: -counts[l])
        total = sum(counts[l] for l in labels)
        representatives[labels[0]] = total
        if len(labels) > 1:
            suggestions.append(
                CategoryVariant(
                    canonical=labels[0],
                    variants=labels[1:],
                    counts={l: counts[l] for l in labels},
                    confidence="high",
                    kind="case_whitespace",
                    reason="Identical apart from capitalisation, spacing or punctuation.",
                )
            )

    if len(representatives) > 200:  # pairwise comparison would be too slow / noisy
        return suggestions

    # 2. Typos and subset-phrases between distinct labels.
    filler = FILLER_WORDS | set(_norm(column_name).split())
    labels = sorted(representatives, key=lambda l: -representatives[l])
    merged: set[str] = set()
    for i, a in enumerate(labels):
        for b in labels[i + 1 :]:
            if a in merged or b in merged:
                continue
            na, nb = _norm(a), _norm(b)
            if re.sub(r"\D", "", na) != re.sub(r"\D", "", nb):
                continue  # "Type 1" vs "Type 2" are different things
            ta, tb = set(na.split()), set(nb.split())
            small, big = (ta, tb) if len(ta) <= len(tb) else (tb, ta)
            kind = confidence = reason = None
            if min(len(na), len(nb)) >= 4 and fuzz.ratio(na, nb) >= 90:
                kind, confidence = "typo", "medium"
                reason = f"Spelled almost identically ({fuzz.ratio(na, nb):.0f}% similar) — likely a typo."
            elif min(len(na), len(nb)) >= 4 and na != nb and sorted(na) == sorted(nb):
                kind, confidence = "typo", "medium"
                reason = "Same letters in a different order — likely swapped letters (a typo)."
            elif small and small < big:
                extra = big - small
                kind = "subset"
                if extra <= filler:
                    confidence = "medium"
                    reason = f"Differ only by the generic word(s) {sorted(extra)}."
                else:
                    confidence = "low"
                    reason = (
                        f"One label contains the other but adds {sorted(extra)}, "
                        "which may be a real distinction — please confirm."
                    )
            if kind:
                # a is more frequent (labels sorted by count) -> canonical
                suggestions.append(
                    CategoryVariant(
                        canonical=a,
                        variants=[b],
                        counts={a: representatives[a], b: representatives[b]},
                        confidence=confidence,
                        kind=kind,
                        reason=reason,
                    )
                )
                merged.add(b)
    return suggestions
