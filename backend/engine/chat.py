"""Rule-based question answering over the cleaned data (no language model).

Pipeline:  question → normalise → extract entities (columns, category values, numeric
conditions, aggregation, grouping, top-N) → pick an intent by rules → run a pandas
computation → answer in three voices + chart/table + the exact pandas code.

The vocabulary is built from the dataset itself, so "nurses" resolves to
Occupation = 'Nurse' and "stress" to the 'Stress Level' column.
"""

from __future__ import annotations

import copy
import json
import re
from dataclasses import dataclass, field

import pandas as pd
from rapidfuzz import fuzz, process

from .filters import apply_filters, filtered_code, filtered_sql, profile_subset
from .eda import association, group_stats, prepare, strength_label
from .insights import explain_pair, fmt
from .sqlgen import AGG_ALIAS, TABLE, Where, agg as sql_agg, ident, lines, lit

STOP = {
    "the", "a", "an", "of", "in", "on", "for", "to", "and", "or", "is", "are", "was", "were", "be", "what", "whats",
    "which", "who", "how", "many", "much", "do", "does", "did", "with", "have", "has", "had", "there", "their", "my",
    "me", "show", "tell", "give", "list", "about", "by", "per", "each", "every", "between", "than", "that", "this",
    "it", "its", "all", "any", "people", "records", "rows", "row", "record", "data", "dataset", "file", "value", "values",
    "average", "mean", "median", "total", "sum", "max", "maximum", "min", "minimum", "highest", "lowest", "most", "least",
    "number", "count", "percentage", "percent", "share", "proportion", "top", "bottom", "over", "under", "above", "below",
    "more", "less", "greater", "at", "least", "vs", "versus", "compare", "distribution", "relationship", "correlation",
    "level", "category", "type", "where", "whose", "with", "without", "not", "no", "please", "can", "you", "i",
    "affect", "affects", "influence", "drive", "drives", "predict", "predicts", "impact", "related", "relate",
}
AGG_WORDS = {
    "mean": ["average", "mean", "avg", "typical"],
    "median": ["median"],
    "sum": ["total", "sum", "combined"],
    "max": ["max", "maximum", "highest", "largest", "biggest", "most", "longest", "best", "oldest"],
    "min": ["min", "minimum", "lowest", "smallest", "least", "shortest", "worst", "youngest"],
    "std": ["std", "spread", "variance", "variability", "deviation"],
}
COUNT_RE = re.compile(r"\b(how many|number of|count|how often)\b")
PCT_RE = re.compile(r"\b(percent|percentage|proportion|share|fraction|what %|rate of|% of)\b|%")
GROUP_RE = re.compile(r"\b(by|per|for each|for every|across|grouped by|broken down by|in each|each)\s*$")
WHICH_RE = re.compile(r"\bwhich\b")
REL_RE = re.compile(r"\b(relationship|relation|correlat\w*|related|associated|link\w*|connection|vs|versus|against|depend\w*)\b")
DRIVER_RE = re.compile(r"\b(affect\w*|influenc\w*|driv\w*|predict\w*|impact\w*|matters?|important|explain\w*|cause\w*|determin\w*)\b")
TOP_RE = re.compile(r"\b(top|bottom|first|last)\s+(\d+)\b")
NUM_COND_RE = re.compile(
    r"(?P<op>more than|greater than|over|above|older than|longer than|at least|no less than|"
    r"less than|fewer than|under|below|younger than|shorter than|at most|no more than|"
    r">=|<=|>|<|=|equal to|equals|exactly)\s*(?P<num>-?\d+(?:\.\d+)?)"
)
BETWEEN_RE = re.compile(r"between\s*(?P<a>-?\d+(?:\.\d+)?)\s*(?:and|-|to)\s*(?P<b>-?\d+(?:\.\d+)?)")
OPS = {
    "more than": ">", "greater than": ">", "over": ">", "above": ">", "older than": ">", "longer than": ">", ">": ">",
    "at least": ">=", "no less than": ">=", ">=": ">=",
    "less than": "<", "fewer than": "<", "under": "<", "below": "<", "younger than": "<", "shorter than": "<", "<": "<",
    "at most": "<=", "no more than": "<=", "<=": "<=",
    "=": "==", "equal to": "==", "equals": "==", "exactly": "==",
}
OP_WORD = {">": "above", ">=": "at least", "<": "below", "<=": "at most", "==": "equal to"}


def norm(text: str) -> str:
    text = text.lower().replace("’", "'")
    text = re.sub(r"(\d)\.(\d)", r"\1DOT\2", text)
    text = re.sub(r"[^a-z0-9%<>=]+", " ", text).replace("DOT".lower(), ".")
    return re.sub(r"\s+", " ", text).strip()


def singular(word: str) -> str:
    if len(word) > 3 and word.endswith("ies"):
        return word[:-3] + "y"
    if len(word) > 3 and word.endswith("s") and not word.endswith("ss"):
        return word[:-1]
    return word


def _q(v) -> str:
    return repr(v)


# --------------------------------------------------------------------------- #
# Vocabulary
# --------------------------------------------------------------------------- #
@dataclass
class Vocab:
    df: pd.DataFrame
    kinds: dict[str, str]  # numeric | categorical
    column_names: dict[str, str] = field(default_factory=dict)  # normalised phrase -> column
    column_tokens: dict[frozenset, str] = field(default_factory=dict)
    token_alias: dict[str, str] = field(default_factory=dict)  # unique content word -> column
    values: dict[str, list[tuple[str, str]]] = field(default_factory=dict)  # phrase -> [(column, value)]
    labels: dict[str, dict[str, str]] = field(default_factory=dict)  # column -> number label -> value ("1")


def build_vocab(clean: pd.DataFrame, profile: dict) -> Vocab:
    prep = prepare(clean, profile)
    kinds = dict(prep.kinds)
    v = Vocab(df=clean, kinds=kinds)
    usable = [c for c in clean.columns if profile["columns"].get(c, {}).get("role") != "identifier"]
    token_owner: dict[str, set] = {}
    for col in usable:
        n = norm(col)
        v.column_names[n] = col
        v.column_names[" ".join(singular(w) for w in n.split())] = col
        content = frozenset(singular(w) for w in n.split() if w not in STOP)
        if content:
            v.column_tokens[content] = col
        for w in content:
            token_owner.setdefault(w, set()).add(col)
    v.token_alias = {w: next(iter(cols)) for w, cols in token_owner.items() if len(cols) == 1 and len(w) >= 3}

    for col, kind in kinds.items():
        if kind != "categorical":
            continue
        for val in clean[col].dropna().astype(str).unique()[:200]:
            n = norm(val)
            if n.isdigit():
                # "1" alone is ambiguous, so number labels only count right after their column's name
                # ("loan_default 1") — see the column-number step in parse().
                v.labels.setdefault(col, {})[n] = val
                continue
            if not n:
                continue
            for key in {n, " ".join(singular(w) for w in n.split())}:
                v.values.setdefault(key, []).append((col, val))
    return v


# --------------------------------------------------------------------------- #
# Parsing
# --------------------------------------------------------------------------- #
@dataclass
class Mention:
    kind: str  # column | value
    column: str
    value: str | None
    start: int  # token index
    end: int


@dataclass
class Parsed:
    text: str
    tokens: list[str]
    mentions: list[Mention]
    agg: str | None = None
    count: bool = False
    pct: bool = False
    top_n: int | None = None
    descending: bool = True
    group: str | None = None
    numeric_filters: list[tuple[str, str, float]] = field(default_factory=list)  # (column, op, number)
    which: bool = False
    relation: bool = False
    driver: bool = False

    @property
    def columns(self) -> list[str]:
        out: list[str] = []
        for m in self.mentions:
            if m.kind == "column" and m.column not in out:
                out.append(m.column)
        return out

    @property
    def value_filters(self) -> list[tuple[str, list[str]]]:
        """Category filters in question order, values of the same column merged."""
        out: dict[str, list[str]] = {}
        for m in self.mentions:
            if m.kind == "value":
                out.setdefault(m.column, [])
                if m.value not in out[m.column]:
                    out[m.column].append(m.value)
        return list(out.items())


def parse(question: str, vocab: Vocab) -> Parsed:
    text = norm(question)
    tokens = text.split()
    sing = [singular(t) for t in tokens]
    used = [False] * len(tokens)
    mentions: list[Mention] = []
    mentioned_cols: set[str] = set()

    def take(i, n, m: Mention):
        for k in range(i, i + n):
            used[k] = True
        mentions.append(m)
        if m.kind == "column":
            mentioned_cols.add(m.column)

    # 1) exact column names / values, longest spans first
    for n in range(min(6, len(tokens)), 0, -1):
        for i in range(len(tokens) - n + 1):
            if any(used[i:i + n]):
                continue
            phrase, sphrase = " ".join(tokens[i:i + n]), " ".join(sing[i:i + n])
            col = vocab.column_names.get(phrase) or vocab.column_names.get(sphrase)
            if col:
                take(i, n, Mention("column", col, None, i, i + n))
                continue
            content = frozenset(w for w in sing[i:i + n] if w not in STOP)
            edges_ok = sing[i] not in STOP and sing[i + n - 1] not in STOP  # don't swallow "average", "per", "where"…
            if (n > 1 and edges_ok and content and content in vocab.column_tokens
                    and len(content) == n - sum(w in STOP for w in sing[i:i + n])):
                take(i, n, Mention("column", vocab.column_tokens[content], None, i, i + n))
                continue
            hits = vocab.values.get(phrase) or vocab.values.get(sphrase)
            if hits:
                take(i, n, Mention("value", *_pick_value(hits, mentioned_cols), i, i + n))

    # 2) single words that uniquely identify a column ("stress" -> Stress Level)
    for i, w in enumerate(sing):
        if not used[i] and w in vocab.token_alias and w not in STOP:
            take(i, 1, Mention("column", vocab.token_alias[w], None, i, i + 1))

    # 3) fuzzy matches for typos (longer words only)
    names = list(vocab.column_names)
    value_keys = list(vocab.values)
    for i, w in enumerate(tokens):
        if used[i] or w in STOP or len(w) < 5 or w.isdigit():
            continue
        best_val = process.extractOne(w, value_keys, scorer=fuzz.ratio, score_cutoff=86) if value_keys else None
        best_col = process.extractOne(w, names, scorer=fuzz.ratio, score_cutoff=86)
        if best_val and (not best_col or best_val[1] >= best_col[1]):
            take(i, 1, Mention("value", *_pick_value(vocab.values[best_val[0]], mentioned_cols), i, i + 1))
        elif best_col:
            take(i, 1, Mention("column", vocab.column_names[best_col[0]], None, i, i + 1))

    # 4) a category column followed by one of its number labels: "loan_default 1", "Pclass 3"
    for m in [m for m in mentions if m.kind == "column"]:
        labels = vocab.labels.get(m.column)
        if labels and m.end < len(tokens) and not used[m.end] and tokens[m.end] in labels:
            take(m.end, 1, Mention("value", m.column, labels[tokens[m.end]], m.end, m.end + 1))

    mentions.sort(key=lambda m: m.start)
    p = Parsed(text=text, tokens=tokens, mentions=mentions)

    # aggregation: an explicit statistic ("average", "median", "total") wins; ranking words
    # ("highest", "lowest") then only set the sort direction — "highest average stress" is a mean.
    def first(aggs):
        best = None
        for agg in aggs:
            for w in AGG_WORDS[agg]:
                m = re.search(rf"\b{w}\b", text)
                if m and (best is None or m.start() < best[0]):
                    best = (m.start(), agg)
        return best[1] if best else None

    explicit, ranking = first(["mean", "median", "sum", "std"]), first(["max", "min"])
    p.agg = explicit or ranking
    if explicit and ranking == "min":
        p.descending = False
    p.count = bool(COUNT_RE.search(text))
    p.pct = bool(PCT_RE.search(text))
    p.which = bool(WHICH_RE.search(text))
    p.relation = bool(REL_RE.search(text))
    p.driver = bool(DRIVER_RE.search(text))
    if (t := TOP_RE.search(text)):
        p.top_n = int(t.group(2))
        p.descending = t.group(1) in {"top", "first"}
    if p.agg == "min":
        p.descending = False

    # group-by: a *category* column mentioned right after "by / per / for each …"
    for m in p.mentions:
        if m.kind == "column" and vocab.kinds.get(m.column) == "categorical":
            before = " ".join(tokens[max(0, m.start - 3):m.start])
            if GROUP_RE.search(before):
                p.group = m.column
    # "top 3 occupations by average sleep" -> the category being ranked is the group
    if not p.group and p.top_n:
        p.group = next((m.column for m in p.mentions if m.kind == "column" and vocab.kinds.get(m.column) == "categorical"), None)

    # numeric conditions, attached to the closest numeric column mentioned before (or after) them
    p.numeric_filters = _numeric_conditions(text, tokens, p, vocab)
    return p


def _pick_value(hits: list[tuple[str, str]], mentioned: set[str]) -> tuple[str, str]:
    for col, val in hits:
        if col in mentioned:
            return col, val
    return hits[0]


def _numeric_conditions(text: str, tokens: list[str], p: Parsed, vocab: Vocab) -> list[tuple[str, str, float]]:
    numeric_mentions = [m for m in p.mentions if m.kind == "column" and vocab.kinds.get(m.column) == "numeric"]
    out = []

    def column_near(char_pos: int, op_text: str) -> str | None:
        tok_idx = len(text[:char_pos].split())
        before = [m for m in numeric_mentions if m.end <= tok_idx]
        after = [m for m in numeric_mentions if m.start >= tok_idx]
        if op_text in {"older than", "younger than"}:
            age = next((c for c in vocab.kinds if norm(c) == "age"), None)
            if age:
                return age
        if before:
            return before[-1].column
        if after:
            return after[0].column
        return None

    for m in BETWEEN_RE.finditer(text):
        col = column_near(m.start(), "between")
        if col:
            out += [(col, ">=", float(m.group("a"))), (col, "<=", float(m.group("b")))]
    for m in NUM_COND_RE.finditer(text):
        if BETWEEN_RE.search(text[max(0, m.start() - 30):m.end()]) and m.group("op") in {"and"}:
            continue
        col = column_near(m.start(), m.group("op"))
        if col:
            out.append((col, OPS[m.group("op")], float(m.group("num"))))
    # a numeric column used only as a filter shouldn't also be treated as the measured column
    return out


# --------------------------------------------------------------------------- #
# Answers
# --------------------------------------------------------------------------- #
def _answer(intent: str, understood: str, learn: str, analyst: str, business: str, *, chart=None, table=None,
            code: str | None = None, sql: str | None = None, suggestions: list[str] | None = None,
            ok: bool = True) -> dict:
    return {
        "intent": intent, "ok": ok, "understood": understood,
        "answer": {"learn": learn, "analyst": analyst, "business": business},
        "chart": chart, "table": table, "code": code, "sql": sql, "suggestions": suggestions or [],
    }


def _same(intent, understood, text, **kw):
    return _answer(intent, understood, text, text, text, **kw)


# answers that describe the file itself, not a slice of rows
WHOLE_FILE = {"quality", "overview", "columns", "models", "help", "unknown"}


def have_phrase(value_filters, numeric_filters) -> str:
    """Reads naturally after "have": "Sleep Disorder 'Insomnia'", "Age above 50"."""
    parts = [f"{col} " + " or ".join(f"'{v}'" for v in vals) for col, vals in value_filters]
    parts += [f"{col} {OP_WORD[op]} {fmt(num)}" for col, op, num in numeric_filters]
    return " and ".join(parts)


class Engine:
    def __init__(self, result, ml: dict | None = None):
        self.result = result
        self.df = result.clean
        self.profile = result.profile
        self.eda = result.eda
        self.ml = ml
        self.vocab = build_vocab(self.df, self.profile)
        self.n = len(self.df)
        self.where = Where(self.df)
        self._prep = None
        self._questions: list[dict] | None = None
        self._subset: tuple[str, "Engine"] | None = None  # last filtered engine, reused while filters stay the same

    def prep(self):
        """EDA-prepared frame (sampled, typed), built once per engine — relationship questions reuse it."""
        if self._prep is None:
            self._prep = prepare(self.df, self.profile)
        return self._prep

    def questions(self) -> list[dict]:
        """Verified questions for this dataset (see engine/questions.py), computed once."""
        if self._questions is None:
            from .questions import suggest_questions

            self._questions = suggest_questions(self)
        return self._questions

    # --------------------------------------------------- dashboard filters
    def subset(self, applied) -> "Engine":
        """The same engine over only the filtered rows (vocabulary kept, so every label is still understood)."""
        key = json.dumps(applied.sql)
        if self._subset and self._subset[0] == key:
            return self._subset[1]
        e = copy.copy(self)
        e.df = self.df[applied.mask]
        e.n = len(e.df)
        e.where = Where(e.df)
        e.profile = profile_subset(e.df, self.profile)
        e._prep = None
        e._questions = None
        e._subset = None
        self._subset = (key, e)
        return e

    def ask_filtered(self, question: str, filters: list[dict] | None) -> dict:
        """Answer on the rows that pass the dashboard filters; the shown pandas/SQL include the filter."""
        applied = apply_filters(self.df, filters)
        if not applied.active:
            return self.ask(question)
        if applied.n == 0:
            text = f"No rows match the filters ({applied.human}). Remove or widen a filter to get an answer."
            return {**_same("no_rows", f"Only rows where {applied.human}", text, ok=False), "filters": applied.human}
        a = self.subset(applied).ask(question)
        if a["intent"] in WHOLE_FILE:
            a["understood"] += " — for the whole file (filters don't change this)"
            return a
        a["understood"] += f" — only rows where {applied.human} ({applied.n:,} of {self.n:,})"
        if a.get("code"):
            a["code"] = filtered_code(a["code"], applied)
        if a.get("sql"):
            a["sql"] = filtered_sql(a["sql"], applied)
        a["filters"] = applied.human
        return a

    # ------------------------------------------------------------ filtering
    def mask(self, value_filters, numeric_filters):
        df = self.df
        mask = pd.Series(True, index=df.index)
        parts_h, parts_c = [], []
        for col, vals in value_filters:
            s = df[col].astype("string")
            mask &= s.isin(vals)
            if len(vals) == 1:
                parts_h.append(f"{col} is '{vals[0]}'")
                parts_c.append(f"(df[{_q(col)}] == {_q(vals[0])})")
            else:
                parts_h.append(f"{col} is " + " or ".join(f"'{v}'" for v in vals))
                parts_c.append(f"(df[{_q(col)}].isin({_q(vals)}))")
        for col, op, num in numeric_filters:
            s = pd.to_numeric(df[col], errors="coerce")
            mask &= {">": s > num, ">=": s >= num, "<": s < num, "<=": s <= num, "==": s == num}[op].fillna(False)
            parts_h.append(f"{col} {OP_WORD[op]} {fmt(num)}")
            parts_c.append(f"(df[{_q(col)}] {op} {fmt(num).replace(',', '')})")
        human = " and ".join(parts_h)
        code = " & ".join(parts_c) if parts_c else ""
        return mask, human, code

    # ------------------------------------------------------------- dispatch
    def ask(self, question: str) -> dict:
        q = (question or "").strip()
        if not q:
            return self.help()
        p = parse(q, self.vocab)
        t = p.text
        cols = p.columns
        numeric_cols = [c for c in cols if self.vocab.kinds.get(c) == "numeric"]
        filter_cols = {c for c, _, _ in p.numeric_filters}
        measure_cols = [c for c in numeric_cols if c not in filter_cols]
        value_cols = {c for c, _ in p.value_filters}
        # "bmi obese": the column word only repeats what the value already implies
        cat_cols = [c for c in cols if self.vocab.kinds.get(c) == "categorical" and c not in value_cols]
        cols = [c for c in cols if c not in value_cols or c == p.group]

        if re.search(r"\b(help|what can you do|examples?|what (can|should) i ask)\b", t):
            return self.help()
        if re.search(r"\b(model|models|accuracy|accurate|machine learning|ml|classifier)\b", t) and not cols:
            return self.models()
        if re.search(r"\b(missing|null|nulls|empty|blank|nan)\b", t):
            return self.missing(cols)
        if re.search(r"\bduplicat\w*\b|\brepeat\w*\b", t):
            return self.duplicates()
        if re.search(r"\b(quality|clean|dirty|issues?|problems?)\b", t) and not cols and not p.value_filters:
            return self.quality()
        if re.search(r"\b(columns|fields|variables|features)\b", t) and not cols and not p.value_filters and not p.driver:
            return self.columns()
        if re.search(r"\b(summary|summari[sz]e|overview|describe the data|about the data|about this data)\b", t) and not cols:
            return self.overview()
        if p.driver and len(cols) <= 1 and not p.agg:
            target = cols[0] if cols else self.eda["target"]["column"]
            if target:
                return self.drivers(target)
        if re.search(r"\boutliers?\b|\bunusual\b|\bextreme\b", t) and numeric_cols:
            return self.outliers(numeric_cols[0])

        # aggregate grouped by a category
        group = p.group
        if not group and p.which and cat_cols and (p.agg or measure_cols):
            group = cat_cols[0]
        same_col_values = [(c, v) for c, v in p.value_filters if len(v) > 1]
        if not group and same_col_values and measure_cols:  # "compare sleep of nurses and doctors"
            group = same_col_values[0][0]
        # "what percentage of each <group> have <condition>" -> rate per group
        cond_vf = [(c, v) for c, v in p.value_filters if c != group]
        if group and p.pct and (cond_vf or p.numeric_filters) and not measure_cols:
            return self.rate_by(group, cond_vf, p.numeric_filters)
        if group and (measure_cols or p.agg) and not (p.count and not measure_cols):
            measure = next((c for c in measure_cols if c != group), None)
            if measure:
                return self.group_agg(p, measure, group, p.agg or "mean")
        if group and (p.count or p.pct or not measure_cols):
            return self.count_by(p, group)

        if len(cols) >= 2 and (p.relation or p.driver or re.search(r"\band\b", t)) and not p.agg and not p.count:
            a, b = cols[0], cols[1]
            return self.relationship(a, b)

        if p.count or p.pct:
            return self.count(p)
        if measure_cols and p.agg:
            return self.single_agg(p, measure_cols[0], p.agg)
        if cat_cols and (p.top_n or re.search(r"\b(most common|most frequent|popular|top|frequent|breakdown|split)\b", t)):
            return self.top_values(cat_cols[0], p.top_n or 10)
        if measure_cols and p.value_filters:
            return self.single_agg(p, measure_cols[0], "mean")
        if p.value_filters and not cols:
            return self.count(p)
        if len(cols) == 1:
            return self.describe(cols[0], p)
        if len(cols) >= 2:
            return self.relationship(cols[0], cols[1])
        return self.unknown(q)

    # -------------------------------------------------------------- intents
    def group_agg(self, p: Parsed, measure: str, group: str, agg: str) -> dict:
        vf = [(c, v) for c, v in p.value_filters]
        restrict = next((v for c, v in vf if c == group), None)
        other_vf = [(c, v) for c, v in vf if c != group]
        mask, human, mcode = self.mask(other_vf, p.numeric_filters)
        sub = self.df[mask]
        if restrict:
            sub = sub[sub[group].astype("string").isin(restrict)]
        func = {"mean": "mean", "median": "median", "sum": "sum", "max": "max", "min": "min", "std": "std"}[agg]
        grouped = sub.groupby(group, observed=True)[measure]
        stats = grouped.agg([func, "count"]).dropna()
        if stats.empty:
            return self.no_rows(human)
        # Tiny groups stay in the table/chart but never headline the answer
        # (one odd record shouldn't be "the highest").
        min_n = max(3, int(0.02 * len(sub)))
        big = stats[stats["count"] >= min_n]
        tiny_hidden = 0 < len(big) < len(stats)
        ranked = (big if p.which and not big.empty else stats).sort_values(func, ascending=not p.descending)
        if p.top_n:
            ranked = ranked.head(p.top_n)
        headline = ranked[ranked["count"] >= min_n] if tiny_hidden and not ranked[ranked["count"] >= min_n].empty else ranked
        top_g, top_v = headline.index[0], headline[func].iloc[0]
        low_g, low_v = headline.index[-1], headline[func].iloc[-1]
        word = {"mean": "average", "median": "median", "sum": "total", "max": "highest", "min": "lowest", "std": "spread of"}[agg]
        where = f" (only rows where {human})" if human else ""
        understood = f"{word.capitalize()} {measure} for each {group}{where}"
        if restrict:
            understood += f", comparing {', '.join(restrict)}"
        direction = "highest" if p.descending else "lowest"
        lead = f"'{top_g}' has the {direction} {word} {measure} ({fmt(top_v)})"
        if len(ranked) > 1:
            other = "lowest" if p.descending else "highest"
            lead += f" and '{low_g}' the {other} ({fmt(low_v)})"
        business = lead + "."
        analyst = f"{lead}; {len(ranked)} groups, n per group {int(ranked['count'].min())}–{int(ranked['count'].max())}."
        learn = (
            f"{lead}. We split the rows by {group}, then took the {word} of {measure} inside each group"
            f"{' after keeping only rows where ' + human if human else ''}."
            + (f" Groups with fewer than {min_n} rows aren't used for highest/lowest, so one odd record can't top the list."
               if tiny_hidden else "")
        )
        chart = None
        if agg == "mean":
            prep_vals = pd.to_numeric(sub[measure], errors="coerce")
            labels = sub[group].astype("string").astype(object)
            chart = group_stats(prep_vals, labels, measure, group)
            keep = {str(g) for g in ranked.index}
            chart["groups"] = [g for g in chart["groups"] if g["group"] in keep]
        else:
            chart = {"type": "value_bars", "label": f"{word} {measure}",
                     "items": [{"label": str(g), "value": float(v), "n": int(c)} for g, (v, c) in ranked[[func, "count"]].iterrows()]}
        table = {"columns": [group, f"{word} {measure}", "rows"],
                 "rows": [[str(g), round(float(v), 3), int(c)] for g, (v, c) in ranked[[func, "count"]].iterrows()]}
        src = f"df[{mcode}]" if mcode else "df"
        if restrict:
            src = f"{src}[{src}[{_q(group)}].isin({_q(restrict)})]" if not mcode else f"({src})[lambda d: d[{_q(group)}].isin({_q(restrict)})]"
        code = (f"{src}.groupby({_q(group)}, observed=True)[{_q(measure)}]"
                f".agg([{_q(func)}, 'count']).sort_values({_q(func)}, ascending={not p.descending})")
        extra = [f"{ident(group)} IS NOT NULL"]
        if restrict:
            extra.append(self.where._value_cond(group, restrict))
        alias = ident(f"{AGG_ALIAS[agg]}_{measure}")
        sql = lines(
            f"SELECT {ident(group)}, {sql_agg(agg, measure)} AS {alias}, COUNT({ident(measure)}) AS rows",
            f"FROM {TABLE}",
            self.where.clause(other_vf, p.numeric_filters, extra),
            f"GROUP BY {ident(group)}",
            f"HAVING COUNT({ident(measure)}) >= {min_n}" if p.which and not big.empty else "",
            f"ORDER BY {alias} {'DESC' if p.descending else 'ASC'}",
            f"LIMIT {p.top_n}" if p.top_n else "",
        )
        follow = [f"Distribution of {measure}", f"What affects {measure}?", f"How many rows per {group}?"]
        return _answer("group_aggregate", understood, learn, analyst, business, chart=chart, table=table, code=code,
                       sql=sql, suggestions=follow)

    def single_agg(self, p: Parsed, measure: str, agg: str) -> dict:
        nf = [f for f in p.numeric_filters if f[0] != measure] if p.agg else p.numeric_filters
        mask, human, mcode = self.mask(p.value_filters, nf)
        s = pd.to_numeric(self.df.loc[mask, measure], errors="coerce").dropna()
        if s.empty:
            return self.no_rows(human)
        func = {"mean": s.mean, "median": s.median, "sum": s.sum, "max": s.max, "min": s.min, "std": s.std}[agg]
        val = func()
        word = {"mean": "average", "median": "median", "sum": "total", "max": "highest", "min": "lowest", "std": "standard deviation of"}[agg]
        overall = pd.to_numeric(self.df[measure], errors="coerce")
        overall_v = {"mean": overall.mean, "median": overall.median, "sum": overall.sum, "max": overall.max,
                     "min": overall.min, "std": overall.std}[agg]()
        scope = f" where {human}" if human else ""
        understood = f"{word.capitalize()} {measure}{scope}"
        compare = f", compared with {fmt(overall_v)} across all rows" if human and agg in {"mean", "median"} else ""
        business = f"The {word} {measure}{scope} is {fmt(val)}{compare}."
        analyst = f"{agg}({measure}) = {fmt(val)} (n = {len(s):,}{', std ' + fmt(s.std()) if agg == 'mean' and len(s) > 1 else ''}){compare}."
        learn = business + (f" This is based on {len(s):,} rows." if human else "") + (
            " The median is the middle value, so it isn't pulled around by a few extreme values." if agg == "median" else ""
        )
        code = f"df.loc[{mcode or ':'}, {_q(measure)}].{ {'mean':'mean','median':'median','sum':'sum','max':'max','min':'min','std':'std'}[agg] }()"
        sql = lines(f"SELECT {sql_agg(agg, measure)} AS {ident(AGG_ALIAS[agg] + '_' + measure)}",
                    f"FROM {TABLE}", self.where.clause(p.value_filters, nf))
        return _answer("aggregate", understood, learn, analyst, business, code=code, sql=sql,
                       suggestions=[f"{word.capitalize()} {measure} by {c}" for c in self._cat_suggestions(exclude=measure)[:2]])

    def count(self, p: Parsed) -> dict:
        vf = p.value_filters
        nf = p.numeric_filters
        if not vf and not nf:
            cols = p.columns
            if cols and self.vocab.kinds.get(cols[0]) == "categorical":
                return self.top_values(cols[0], p.top_n or 10)
            return _same("count", "Number of rows", f"The data has {self.n:,} rows.", code="len(df)",
                         sql=lines(f"SELECT COUNT(*) AS rows FROM {TABLE}"))
        # Conditional share when filters span 2+ columns: the first column defines the group,
        # the others the condition. Several conditions on one column (a range) stay together.
        filter_cols = list(dict.fromkeys([c for c, _ in vf] + [c for c, _, _ in nf]))
        if len(filter_cols) >= 2:
            base_col = filter_cols[0]
            base_v = [f for f in vf if f[0] == base_col]
            base_n = [f for f in nf if f[0] == base_col]
            cond_v = [f for f in vf if f[0] != base_col]
            cond_n = [f for f in nf if f[0] != base_col]
            bmask, bhuman, bcode = self.mask(base_v, base_n)
            cmask, chuman, ccode = self.mask(cond_v, cond_n)
            base = int(bmask.sum())
            hit = int((bmask & cmask).sum())
            if base == 0:
                return self.no_rows(bhuman)
            share = hit / base
            overall = cmask.mean()
            understood = f"Rows where {chuman}, among rows where {bhuman}"
            business = (f"Of the {base:,} records where {bhuman}, {hit:,} ({share:.0%}) have {have_phrase(cond_v, cond_n)} "
                        f"— compared with {overall:.0%} of all records.")
            analyst = f"{hit:,}/{base:,} = {share:.1%} (base rate {overall:.1%}, lift {share / overall:.1f}×)." if overall else f"{hit}/{base}"
            learn = business + " Comparing a group's rate with the overall rate shows whether the group really stands out."
            code = f"base = df[{bcode}]\nhit = base[{ccode.replace('df[', 'base[')}]\nlen(hit), len(hit) / len(base)"
            cond = " AND ".join(self.where.conditions(cond_v, cond_n))
            sql = lines(
                f"SELECT SUM(CASE WHEN {cond} THEN 1 ELSE 0 END) AS matching,",
                "       COUNT(*) AS group_rows,",
                f"       SUM(CASE WHEN {cond} THEN 1 ELSE 0 END) * 1.0 / COUNT(*) AS share",
                f"FROM {TABLE}",
                self.where.clause(base_v, base_n),
            )
            return _answer("count", understood, learn, analyst, business, code=code, sql=sql,
                           suggestions=[f"Is {vf[0][0]} related to {vf[1][0]}?" if len(vf) >= 2 else "What affects " + (self.eda['target']['column'] or 'the target') + "?"])
        mask, human, mcode = self.mask(vf, nf)
        hit = int(mask.sum())
        understood = f"Number of rows where {human}"
        business = f"{hit:,} records ({hit / self.n:.0%} of all {self.n:,}) have {have_phrase(vf, nf)}."
        analyst = f"{hit:,} / {self.n:,} rows ({hit / self.n:.1%})."
        learn = business + " We kept only the matching rows and counted them."
        sql = lines(f"SELECT COUNT(*) AS rows FROM {TABLE}", self.where.clause(vf, nf))
        return _answer("count", understood, learn, analyst, business, code=f"df[{mcode}].shape[0]", sql=sql,
                       suggestions=self._follow_for_filter(vf))

    def rate_by(self, group: str, vf, nf) -> dict:
        """Share of rows meeting a condition, within each group (e.g. default rate per state)."""
        cmask, chuman, ccode = self.mask(vf, nf)
        g = self.df[group]
        frame = pd.DataFrame({"g": g.astype("string"), "hit": cmask.astype(float)})[g.notna()]
        stats = frame.groupby("g", observed=True)["hit"].agg(["mean", "count"])
        if stats.empty:
            return self.no_rows(chuman)
        min_n = max(5, int(0.02 * len(frame)))
        ranked = stats.sort_values("mean", ascending=False)
        big = ranked[ranked["count"] >= min_n]
        head = big if not big.empty else ranked
        top_g, top_v = head.index[0], head["mean"].iloc[0]
        low_g, low_v = head.index[-1], head["mean"].iloc[-1]
        overall = float(cmask.mean())
        cond = have_phrase(vf, nf)
        understood = f"Share of rows with {chuman}, within each {group}"
        business = (f"'{top_g}' has the highest share with {cond} ({top_v:.0%}) and '{low_g}' the lowest ({low_v:.0%}), "
                    f"compared with {overall:.0%} overall.")
        analyst = (f"Rate of {chuman} by {group}: max {top_v:.1%} ('{top_g}'), min {low_v:.1%} ('{low_g}'), "
                   f"overall {overall:.1%}; {len(ranked)} groups.")
        learn = business + (f" For each {group} we counted the rows with {cond} and divided by that group's size, "
                            "so big and small groups can be compared fairly."
                            + (f" Groups with fewer than {min_n} rows aren't used for highest/lowest." if len(big) < len(ranked) else ""))
        chart = {"type": "value_bars", "label": f"% with {cond} per {group}",
                 "items": [{"label": str(k), "value": round(float(v) * 100, 2), "n": int(n)}
                           for k, (v, n) in ranked.head(15).iterrows()]}
        table = {"columns": [group, "% with " + cond, "rows"],
                 "rows": [[str(k), round(float(v) * 100, 2), int(n)] for k, (v, n) in ranked.iterrows()]}
        code = (f"hit = {ccode}\n"
                f"(hit.groupby(df[{_q(group)}], observed=True).mean() * 100).sort_values(ascending=False)")
        cond_sql = " AND ".join(self.where.conditions(vf, nf))
        sql = lines(
            f"SELECT {ident(group)},",
            f"       AVG(CASE WHEN {cond_sql} THEN 1.0 ELSE 0 END) * 100 AS percent,",
            "       COUNT(*) AS rows",
            f"FROM {TABLE}",
            f"WHERE {ident(group)} IS NOT NULL",
            f"GROUP BY {ident(group)}",
            "ORDER BY percent DESC",
        )
        return _answer("rate_by", understood, learn, analyst, business, chart=chart, table=table, code=code, sql=sql,
                       suggestions=[f"What affects {vf[0][0]}?" if vf else f"Distribution of {nf[0][0]}"])

    def count_by(self, p: Parsed, group: str) -> dict:
        vf = [(c, v) for c, v in p.value_filters if c != group]
        mask, human, mcode = self.mask(vf, p.numeric_filters)
        vc = self.df.loc[mask, group].astype("string").value_counts()
        if vc.empty:
            return self.no_rows(human)
        total = int(vc.sum())
        items = [{"value": str(k), "count": int(v), "pct": round(v / total * 100, 2)} for k, v in vc.items()]
        top = items[0]
        scope = f" where {human}" if human else ""
        understood = f"Rows per {group}{scope}"
        business = f"'{top['value']}' is the most common {group}{scope} with {top['count']:,} records ({top['pct']:.0f}%)."
        analyst = f"{len(items)} groups; top '{top['value']}' {top['count']:,} ({top['pct']:.1f}%) of {total:,}."
        return _answer("count_by", understood, business, analyst, business,
                       chart={"type": "class_balance", "column": group, "classes": items[:12]},
                       table={"columns": [group, "rows", "%"], "rows": [[i["value"], i["count"], i["pct"]] for i in items]},
                       code=f"df[{mcode}][{_q(group)}].value_counts()" if mcode else f"df[{_q(group)}].value_counts()",
                       sql=self._count_sql(group, vf, p.numeric_filters))

    def _count_sql(self, group: str, vf=(), nf=(), limit: int | None = None) -> str:
        return lines(
            f"SELECT {ident(group)}, COUNT(*) AS rows",
            f"FROM {TABLE}",
            self.where.clause(list(vf), list(nf), [f"{ident(group)} IS NOT NULL"]),
            f"GROUP BY {ident(group)}",
            "ORDER BY rows DESC",
            f"LIMIT {limit}" if limit else "",
        )

    def top_values(self, col: str, n: int) -> dict:
        prof = self.profile["columns"][col]
        items = prof.get("top_values") or []
        if not items:
            return self.describe(col, None)
        top = items[0]
        understood = f"Most common values of {col}"
        business = f"The most common {col} is '{top['value']}' ({top['count']:,} records, {top['pct']:.0f}%), out of {prof['unique']} different values."
        return _answer("top_values", understood, business, business, business,
                       chart={"type": "class_balance", "column": col, "classes": items[:n]},
                       code=f"df[{_q(col)}].value_counts().head({n})", sql=self._count_sql(col, limit=n),
                       suggestions=[f"Average {m} by {col}" for m in self._num_suggestions()[:2]])

    def describe(self, col: str, p: Parsed | None) -> dict:
        prof = self.profile["columns"].get(col)
        if prof is None:
            return self.unknown(col)
        if prof.get("histogram"):
            q1, q3 = prof.get("p25"), prof.get("p75")
            understood = f"Distribution of {col}"
            business = (f"{col} ranges from {fmt(prof['min'])} to {fmt(prof['max'])}; a typical value is {fmt(prof['median'])} "
                        f"and most records fall between {fmt(q1)} and {fmt(q3)}.")
            analyst = (f"mean {fmt(prof['mean'])}, std {fmt(prof['std'])}, median {fmt(prof['median'])}, IQR {fmt(q1)}–{fmt(q3)}, "
                       f"skew {fmt(prof.get('skew'))}, {prof.get('outliers_iqr', 0)} IQR outliers, {prof['missing']} missing.")
            learn = business + (f" The middle half of the data (between the 25th and 75th percentiles) lies between {fmt(q1)} and {fmt(q3)}."
                                + (f" It is skewed, so the median ({fmt(prof['median'])}) describes it better than the mean ({fmt(prof['mean'])})."
                                   if abs(prof.get("skew") or 0) > 1 else ""))
            return _answer("describe", understood, learn, analyst, business,
                           chart={"type": "histogram", "column": col, **prof["histogram"]},
                           code=f"df[{_q(col)}].describe()",
                           sql=lines(
                               f"SELECT COUNT({ident(col)}) AS count, AVG({ident(col)}) AS mean, "
                               f"STDDEV_SAMP({ident(col)}) AS std,",
                               f"       MIN({ident(col)}) AS min,",
                               f"       PERCENTILE_CONT(0.25) WITHIN GROUP (ORDER BY {ident(col)}) AS p25,",
                               f"       PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY {ident(col)}) AS median,",
                               f"       PERCENTILE_CONT(0.75) WITHIN GROUP (ORDER BY {ident(col)}) AS p75,",
                               f"       MAX({ident(col)}) AS max",
                               f"FROM {TABLE}",
                           ),
                           suggestions=[f"Average {col} by {c}" for c in self._cat_suggestions()[:2]] + [f"What affects {col}?"])
        return self.top_values(col, 10)

    def relationship(self, a: str, b: str) -> dict:
        prep = self.prep()
        if a not in prep.kinds or b not in prep.kinds or a == b:
            bad = a if a not in prep.kinds else b
            return _same("relationship", f"Relationship between {a} and {b}",
                         f"I can't analyse '{bad}' ({prep.skipped.get(bad, 'not usable')}).", ok=False)
        target = self.eda["target"]["column"]
        res = explain_pair(prep, a, b, self.profile["n_rows"], focus=target if target in (a, b) else None)
        if res["stat"] is None:
            return _same("relationship", f"Relationship between {a} and {b}", "There aren't enough rows with both values to say.", ok=False)
        s = res["stat"]
        code = {
            "pearson": f"df[[{_q(a)}, {_q(b)}]].corr()",
            "cramers_v": f"pd.crosstab(df[{_q(res['a'])}], df[{_q(res['b'])}], normalize='index')",
            "eta": f"df.groupby({_q(b if prep.kinds[b] == 'categorical' else a)}, observed=True)[{_q(a if prep.kinds[a] == 'numeric' else b)}].describe()",
        }[s["measure"]]
        if s["measure"] == "pearson":
            sql = lines(f"SELECT CORR({ident(a)}, {ident(b)}) AS correlation FROM {TABLE}")
        elif s["measure"] == "cramers_v":
            ra, rb = ident(res["a"]), ident(res["b"])
            sql = lines(f"SELECT {ra}, {rb}, COUNT(*) AS rows", f"FROM {TABLE}",
                        f"WHERE {ra} IS NOT NULL AND {rb} IS NOT NULL", f"GROUP BY {ra}, {rb}", f"ORDER BY {ra}, rows DESC")
        else:
            cat, num = (b, a) if prep.kinds[b] == "categorical" else (a, b)
            sql = lines(f"SELECT {ident(cat)}, COUNT({ident(num)}) AS rows, AVG({ident(num)}) AS {ident('average_' + num)}",
                        f"FROM {TABLE}", f"WHERE {ident(cat)} IS NOT NULL", f"GROUP BY {ident(cat)}", "ORDER BY 3 DESC")
        understood = f"Relationship between {a} and {b}"
        return _answer("relationship", understood, res["body"]["learn"], res["body"]["analyst"] + f" ({s['strength']}).",
                       res["body"]["business"], chart=res["chart"], code=code, sql=sql,
                       suggestions=[f"What affects {b}?", f"Distribution of {a}"])

    def drivers(self, target: str) -> dict:
        prep = self.prep()
        if target not in prep.kinds:
            return _same("drivers", f"What relates to {target}", f"I can't analyse '{target}'.", ok=False)
        rows = []
        for col, kind in prep.kinds.items():
            if col == target:
                continue
            r = association(prep.df[col], kind, prep.df[target], prep.kinds[target])
            if r:
                rows.append((col, r["value"] or 0, r["measure"]))
        rows.sort(key=lambda r: -r[1])
        if not rows:
            return _same("drivers", f"What relates to {target}", "No other columns could be compared with it.", ok=False)
        top = [c for c, v, _ in rows[:3] if v >= 0.1]
        listed = ", ".join(top[:-1]) + (f" and {top[-1]}" if len(top) > 1 else (top[0] if top else ""))
        understood = f"Which columns are most strongly linked to {target}"
        if not top:
            text = f"Nothing is meaningfully linked to {target} in this data."
            return _same("drivers", understood, text)
        business = f"{listed} are most closely linked to {target}." if len(top) > 1 else f"{listed} is most closely linked to {target}."
        analyst = "; ".join(f"{c} {m}={v:.2f}" for c, v, m in rows[:6]) + "."
        learn = business + (" We scored every column's link with it on a 0–1 scale (correlation, Cramér's V or η depending on "
                            "the column types). A strong link is a pattern worth investigating — not proof of cause.")
        chart = {"type": "strength_bars", "target": target,
                 "bars": [{"column": c, "value": v, "measure": m, "strength": strength_label(v)} for c, v, m in rows[:10]]}
        return _answer("drivers", understood, learn, analyst, business, chart=chart,
                       suggestions=[f"Relationship between {top[0]} and {target}"] if top else [])

    def outliers(self, col: str) -> dict:
        prof = self.profile["columns"][col]
        lo, hi = prof.get("outlier_bounds") or [None, None]
        n = prof.get("outliers_iqr", 0)
        understood = f"Unusual values in {col}"
        business = (f"{n} records have an unusually {'high or low' if n else ''} {col} (outside {fmt(lo)}–{fmt(hi)})."
                    if n else f"No unusual values in {col}: everything lies between {fmt(lo)} and {fmt(hi)}.")
        learn = business + (" We used the IQR rule: anything more than 1.5 × the middle-half range below the 25th "
                            "or above the 75th percentile counts as an outlier. Outliers aren't errors by default — check them.")
        code = (f"q1, q3 = df[{_q(col)}].quantile([0.25, 0.75])\niqr = q3 - q1\n"
                f"df[(df[{_q(col)}] < q1 - 1.5 * iqr) | (df[{_q(col)}] > q3 + 1.5 * iqr)]")
        c = ident(col)
        sql = lines(
            "WITH q AS (",
            f"  SELECT PERCENTILE_CONT(0.25) WITHIN GROUP (ORDER BY {c}) AS q1,",
            f"         PERCENTILE_CONT(0.75) WITHIN GROUP (ORDER BY {c}) AS q3",
            f"  FROM {TABLE}",
            ")",
            f"SELECT {TABLE}.*",
            f"FROM {TABLE}, q",
            f"WHERE {c} < q1 - 1.5 * (q3 - q1) OR {c} > q3 + 1.5 * (q3 - q1)",
        )
        return _answer("outliers", understood, learn, f"IQR fences {fmt(lo)}–{fmt(hi)}: {n} outliers.", business,
                       chart={"type": "histogram", "column": col, **prof["histogram"]} if prof.get("histogram") else None,
                       code=code, sql=sql)

    def missing(self, cols: list[str]) -> dict:
        cols_p = self.profile["columns"]
        target = cols or list(cols_p)
        missing = {c: cols_p[c]["missing"] for c in target if c in cols_p}
        total = sum(missing.values())
        has = {c: m for c, m in missing.items() if m}
        understood = "Missing values" + (f" in {', '.join(cols)}" if cols else " per column")
        sql = lines("SELECT " + ",\n       ".join(f"COUNT(*) - COUNT({ident(c)}) AS {ident(c)}" for c in missing),
                    f"FROM {TABLE}")
        if not has:
            text = "No missing values" + (f" in {', '.join(cols)}." if cols else " anywhere in the cleaned data.")
            return _same("missing", understood, text, code="df.isna().sum()", sql=sql)
        worst = max(has, key=has.get)
        business = f"{total:,} values are missing; the most affected column is {worst} ({has[worst]:,})."
        items = [{"value": c, "count": m, "pct": round(m / self.n * 100, 2)} for c, m in sorted(has.items(), key=lambda x: -x[1])]
        return _answer("missing", understood, business, business, business,
                       chart={"type": "class_balance", "column": "missing values", "classes": items[:12]},
                       code="df.isna().sum().sort_values(ascending=False)", sql=sql)

    def duplicates(self) -> dict:
        p = self.profile
        d, ids = p["duplicate_rows_ignoring_ids"], p["identifier_columns"]
        exact = p["duplicate_rows"]
        understood = "Duplicate rows"
        keys = ", ".join(ident(c) for c in self.df.columns if c not in ids)
        sql = lines("SELECT COALESCE(SUM(copies - 1), 0) AS duplicate_rows",
                    f"FROM (SELECT COUNT(*) AS copies FROM {TABLE} GROUP BY {keys}) AS groups")
        if not d:
            return _same("duplicates", understood, "There are no duplicate rows.", code="df.duplicated().sum()", sql=sql)
        business = (f"{d:,} records ({d / self.n:.0%}) repeat another record"
                    f"{' apart from the ID' if ids and d != exact else ''}.")
        learn = business + (" Duplicates can inflate counts and make models look better than they are. You can remove "
                            "them in the Cleaning tab; the Models tab already keeps copies together when testing.")
        code = f"df.drop(columns={ids!r}).duplicated().sum()" if ids else "df.duplicated().sum()"
        return _answer("duplicates", understood, learn, f"{d:,} duplicated rows ({exact} exact).", business,
                       code=code, sql=sql)

    def quality(self) -> dict:
        q = self.result.quality
        dims = ", ".join(f"{k} {v:.0f}%" for k, v in q["dimensions"].items())
        weakest = min(q["dimensions"], key=q["dimensions"].get)
        business = f"Data quality is {q.get('display', round(q['score']))}/100 (grade {q['grade']}). The weakest area is {weakest} ({q['dimensions'][weakest]:.0f}%)."
        return _answer("quality", "Data quality", business + f" Breakdown: {dims}.", f"{q['score']} ({q['grade']}): {dims}.", business)

    def columns(self) -> dict:
        rows = [[c, (prof["semantic_type"] if prof["role"] != "identifier" else "identifier"), prof["unique"], prof["missing"]]
                for c, prof in self.profile["columns"].items()]
        text = f"The cleaned data has {len(rows)} columns: " + ", ".join(r[0] for r in rows) + "."
        return _same("columns", "List of columns", text, table={"columns": ["column", "type", "unique", "missing"], "rows": rows},
                     code="df.dtypes")

    def overview(self) -> dict:
        from .narrative import summary_sentences

        texts = {m: " ".join(summary_sentences(self.result, m, self.ml)) for m in ("learn", "analyst", "business")}
        return _answer("overview", "Summary of the dataset", texts["learn"], texts["analyst"], texts["business"],
                       suggestions=self.suggestions()[:3])

    def models(self) -> dict:
        if not self.ml:
            target = self.eda["target"]["column"]
            msg = (f"No models have been trained yet. Open the Models tab and click “Train models” to predict {target}."
                   if target else "Choose a target column in the Insights tab first, then train models in the Models tab.")
            return _same("models", "Model results", msg, ok=False)
        return _answer("models", f"Model results for {self.ml['target']}", self.ml["summary"]["learn"],
                       self.ml["summary"]["analyst"], self.ml["summary"]["business"])

    def no_rows(self, human: str) -> dict:
        return _same("count", f"Rows where {human}", f"No rows match {human}.", ok=False)

    def help(self) -> dict:
        text = ("Ask about your data in plain words — averages, counts, comparisons, relationships, distributions, "
                "missing values or duplicates. I'll show what I understood, the answer, a chart, and the pandas code.")
        return _same("help", "What I can answer", text, suggestions=self.suggestions())

    def unknown(self, q: str) -> dict:
        examples = [c for c, prof in self.profile["columns"].items() if prof["role"] != "identifier"][:3]
        text = ("I couldn't match that to the data. Try naming a column (e.g. "
                + ", ".join(f"“{c}”" for c in examples)
                + ") and what you want: an average, a count, a comparison or a relationship.")
        return _same("unknown", "Not understood", text, ok=False, suggestions=self.suggestions()[:4])

    # ---------------------------------------------------------- suggestions
    def _cat_suggestions(self, exclude: str | None = None) -> list[str]:
        out = []
        for c, k in self.vocab.kinds.items():
            if k == "categorical" and c != exclude and 2 <= self.df[c].nunique() <= 15:
                out.append(c)
        return out

    def _num_suggestions(self) -> list[str]:
        return [c for c, k in self.vocab.kinds.items() if k == "numeric"]

    def _follow_for_filter(self, vf) -> list[str]:
        nums = self._num_suggestions()[:1]
        if vf and nums:
            return [f"Average {nums[0]} where {vf[0][0]} is {vf[0][1][0]}"]
        return []

    def suggestions(self) -> list[str]:
        """A short list of verified questions (the first few of questions())."""
        return [q["question"] for q in self.questions()[:6]]

def answer_question(result, question: str, ml: dict | None = None) -> dict:
    eng = Engine(result, ml)
    return eng.ask(question)


def suggested_questions(result, ml: dict | None = None) -> list[str]:
    return Engine(result, ml).suggestions()
