"""Exploratory data analysis: pairwise associations and target analysis.

All relationships are reported on one 0–1 "strength" scale so they can share a heatmap:
  numeric  × numeric      -> |Pearson r|        (signed r, Spearman rho kept as detail)
  category × category     -> Cramér's V         (bias-corrected, Bergsma 2013)
  numeric  × category     -> correlation ratio η (one-way ANOVA p-value)
"""

from __future__ import annotations

import math
import re
import warnings
from dataclasses import dataclass

import numpy as np
import pandas as pd
from scipy import stats

MAX_ROWS = 50_000  # sample above this for speed
MAX_LEVELS = 50  # categorical columns with more labels are skipped
MAX_MATRIX = 30  # cap heatmap size
MIN_N = 10
TOP_GROUPS = 12
TOP_CLASSES = 8  # matches the 8-slot categorical palette; the rest folds into "Other"

STRONG_TARGET_HINT = re.compile(r"(^|[\s_\-])(target|label|class|outcome|y)$|^(target|label|class|outcome)([\s_\-]|$)", re.I)
DOMAIN_TARGET_HINT = re.compile(
    r"disorder|disease|diagnos|churn|default|fraud|surviv|attrition|purchased|approved|converted|"
    r"is[_\s]?spam|risk|result|status",
    re.I,
)
REGRESSION_HINT = re.compile(r"price|salary|income|revenue|sales|cost|charges|amount|value|score|grade|marks|gpa", re.I)


def strength_label(v: float) -> str:
    if v >= 0.5:
        return "strong"
    if v >= 0.3:
        return "moderate"
    if v >= 0.1:
        return "weak"
    return "negligible"


def _f(x) -> float | None:
    if x is None:
        return None
    try:
        x = float(x)
    except (TypeError, ValueError):
        return None
    return None if math.isnan(x) or math.isinf(x) else round(x, 6)


# --------------------------------------------------------------------------- #
# Feature selection
# --------------------------------------------------------------------------- #
@dataclass
class Prepared:
    df: pd.DataFrame  # numeric columns as float, categorical as object (str) with NaN
    kinds: dict[str, str]  # column -> "numeric" | "categorical"
    skipped: dict[str, str]  # column -> reason
    sampled: bool


def prepare(clean: pd.DataFrame, profile: dict) -> Prepared:
    cols = profile["columns"]
    df = clean.sample(MAX_ROWS, random_state=0) if len(clean) > MAX_ROWS else clean
    out: dict[str, pd.Series] = {}
    kinds: dict[str, str] = {}
    skipped: dict[str, str] = {}

    for name in df.columns:
        info = cols.get(name, {})
        role, sem = info.get("role", "feature"), info.get("semantic_type", "")
        s = df[name]
        if role == "identifier":
            skipped[name] = "identifier"
            continue
        if sem in {"constant", "empty"} or s.nunique(dropna=True) < 2:
            skipped[name] = "constant"
            continue
        if pd.api.types.is_datetime64_any_dtype(s):
            skipped[name] = "date (time analysis not yet supported)"
            continue
        if pd.api.types.is_numeric_dtype(s) and not pd.api.types.is_bool_dtype(s):
            if s.nunique(dropna=True) == 2:
                kinds[name] = "categorical"
                out[name] = _as_labels(s)
            else:
                kinds[name] = "numeric"
                out[name] = pd.to_numeric(s, errors="coerce").astype("float64")
            continue
        if sem == "text":
            skipped[name] = "free text"
            continue
        n_levels = s.nunique(dropna=True)
        if n_levels > MAX_LEVELS:
            skipped[name] = f"too many labels ({n_levels})"
            continue
        kinds[name] = "categorical"
        out[name] = _as_labels(s)

    return Prepared(df=pd.DataFrame(out, index=df.index), kinds=kinds, skipped=skipped, sampled=len(clean) > MAX_ROWS)


def _as_labels(s: pd.Series) -> pd.Series:
    def fmt(v):
        if isinstance(v, float) and v.is_integer():
            return str(int(v))
        return str(v)

    return s.astype(object).where(s.notna()).map(lambda v: fmt(v) if v is not None and v == v else np.nan)


# --------------------------------------------------------------------------- #
# Pairwise association
# --------------------------------------------------------------------------- #
def association(x: pd.Series, kx: str, y: pd.Series, ky: str) -> dict | None:
    mask = x.notna() & y.notna()
    x, y = x[mask], y[mask]
    n = int(len(x))
    if n < MIN_N:
        return None

    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        if kx == ky == "numeric":
            if x.std() == 0 or y.std() == 0:
                return None
            r, p = stats.pearsonr(x, y)
            rho = stats.spearmanr(x, y).statistic
            return {"measure": "pearson", "value": _f(abs(r)), "signed": _f(r), "spearman": _f(rho), "p_value": _f(p), "n": n}

        if kx == ky == "categorical":
            table = pd.crosstab(x, y)
            if min(table.shape) < 2:
                return None
            chi2, p, _, _ = stats.chi2_contingency(table, correction=False)
            return {"measure": "cramers_v", "value": _f(cramers_v(chi2, n, *table.shape)), "p_value": _f(p), "n": n}

        num, cat = (x, y) if kx == "numeric" else (y, x)
        groups = [g.to_numpy() for _, g in num.groupby(cat) if len(g) >= 2]
        if len(groups) < 2:
            return None
        grand = num.mean()
        ss_total = float(((num - grand) ** 2).sum())
        if ss_total == 0:
            return None
        ss_between = float(sum(len(g) * (g.mean() - grand) ** 2 for g in groups))
        p = stats.f_oneway(*groups).pvalue
        return {"measure": "eta", "value": _f(math.sqrt(ss_between / ss_total)), "p_value": _f(p), "n": n}


def cramers_v(chi2: float, n: int, r: int, k: int) -> float:
    if n <= 1:
        return 0.0
    phi2 = chi2 / n
    phi2corr = max(0.0, phi2 - (k - 1) * (r - 1) / (n - 1))
    rcorr = r - (r - 1) ** 2 / (n - 1)
    kcorr = k - (k - 1) ** 2 / (n - 1)
    denom = min(kcorr - 1, rcorr - 1)
    return math.sqrt(phi2corr / denom) if denom > 0 else 0.0


def association_matrix(prep: Prepared) -> dict:
    cols = list(prep.kinds)[:MAX_MATRIX]
    n = len(cols)
    matrix: list[list[float | None]] = [[None] * n for _ in range(n)]
    pairs = []
    for i in range(n):
        matrix[i][i] = 1.0
        for j in range(i + 1, n):
            a, b = cols[i], cols[j]
            res = association(prep.df[a], prep.kinds[a], prep.df[b], prep.kinds[b])
            if res is None:
                continue
            matrix[i][j] = matrix[j][i] = res["value"]
            pairs.append({"a": a, "b": b, **res, "strength": strength_label(res["value"] or 0)})
    pairs.sort(key=lambda p: -(p["value"] or 0))
    return {
        "columns": cols,
        "kinds": [prep.kinds[c] for c in cols],
        "matrix": matrix,
        "pairs": pairs,
        "truncated": len(prep.kinds) > MAX_MATRIX,
    }


# --------------------------------------------------------------------------- #
# Chart data for one relationship
# --------------------------------------------------------------------------- #
def group_stats(values: pd.Series, groups: pd.Series, value_col: str, group_col: str) -> dict:
    mask = values.notna() & groups.notna()
    v, g = values[mask], groups[mask]
    rows = []
    for level, sub in v.groupby(g):
        if len(sub) == 0:
            continue
        q1, med, q3 = sub.quantile([0.25, 0.5, 0.75]).tolist()
        rows.append({
            "group": str(level), "n": int(len(sub)), "mean": _f(sub.mean()), "median": _f(med),
            "q1": _f(q1), "q3": _f(q3), "min": _f(sub.min()), "max": _f(sub.max()),
        })
    rows.sort(key=lambda r: -r["n"])
    rows = rows[:TOP_GROUPS]
    rows.sort(key=lambda r: -(r["mean"] or 0))
    return {"type": "group_stats", "value_column": value_col, "group_column": group_col,
            "overall_mean": _f(v.mean()), "groups": rows}


def stacked_share(rows_s: pd.Series, series_s: pd.Series, row_col: str, series_col: str) -> dict:
    mask = rows_s.notna() & series_s.notna()
    r, s = rows_s[mask], series_s[mask]
    classes = s.value_counts().index.tolist()
    shown = classes[:TOP_CLASSES - 1] if len(classes) > TOP_CLASSES else classes
    s = s.where(s.isin(shown), "Other") if len(classes) > TOP_CLASSES else s
    series = shown + (["Other"] if len(classes) > TOP_CLASSES else [])
    table = pd.crosstab(r, s).reindex(columns=series, fill_value=0)
    table = table.loc[table.sum(axis=1).sort_values(ascending=False).index[:TOP_GROUPS]]
    overall = s.value_counts(normalize=True).reindex(series, fill_value=0)
    out_rows = []
    for level, counts in table.iterrows():
        total = int(counts.sum())
        out_rows.append({"row": str(level), "n": total, "shares": [_f(c / total) for c in counts.tolist()]})
    return {"type": "stacked_share", "row_column": row_col, "series_column": series_col,
            "series": [str(x) for x in series], "overall": [_f(x) for x in overall.tolist()], "rows": out_rows}


def binned_line(x: pd.Series, y: pd.Series, x_col: str, y_col: str, bins: int = 10) -> dict:
    mask = x.notna() & y.notna()
    x, y = x[mask], y[mask]
    if x.nunique() <= bins:
        groups = y.groupby(x)
        points = [{"x": _f(k), "x_min": _f(k), "x_max": _f(k), "y": _f(g.mean()), "n": int(len(g))} for k, g in groups]
    else:
        cut = pd.qcut(x, q=bins, duplicates="drop")
        points = []
        for interval, g in y.groupby(cut, observed=True):
            xs = x[g.index]
            points.append({"x": _f(xs.mean()), "x_min": _f(interval.left), "x_max": _f(interval.right),
                           "y": _f(g.mean()), "n": int(len(g))})
    return {"type": "binned_line", "x_column": x_col, "y_column": y_col, "overall_y": _f(y.mean()), "points": points}


def relationship_chart(prep: Prepared, a: str, b: str, focus: str | None = None) -> dict:
    """Chart data for a pair. `focus` (e.g. the target) is put on the y / series axis."""
    if focus == a:
        a, b = b, a
    ka, kb = prep.kinds[a], prep.kinds[b]
    if ka == kb == "numeric":
        return binned_line(prep.df[a], prep.df[b], a, b)
    if ka == kb == "categorical":
        return stacked_share(prep.df[a], prep.df[b], a, b)
    if ka == "numeric":  # numeric a by categorical b
        return group_stats(prep.df[a], prep.df[b], a, b)
    return group_stats(prep.df[b], prep.df[a], b, a)


# --------------------------------------------------------------------------- #
# Target
# --------------------------------------------------------------------------- #
def suggest_targets(prep: Prepared, all_columns: list[str]) -> list[dict]:
    last = all_columns[-1] if all_columns else None
    out = []
    for col, kind in prep.kinds.items():
        s = prep.df[col]
        score, reasons = 0.0, []
        if STRONG_TARGET_HINT.search(col):
            score += 3
            reasons.append("name says it is a target/label")
        elif DOMAIN_TARGET_HINT.search(col):
            score += 2.5
            reasons.append("name looks like an outcome")
        elif REGRESSION_HINT.search(col) and kind == "numeric":
            score += 1.5
            reasons.append("name looks like an amount to predict")
        if col == last:
            score += 1.5
            reasons.append("it is the last column, where targets usually live")
        n_levels = s.nunique()
        if kind == "categorical" and 2 <= n_levels <= 10:
            score += 1
            reasons.append(f"{n_levels} classes — suits classification")
        if s.isna().mean() > 0.3:
            score -= 1
            reasons.append("many missing values")
        if score > 0:
            out.append({"column": col, "score": round(score, 2), "kind": kind, "reasons": reasons})
    out.sort(key=lambda c: -c["score"])
    return out[:5]


def analyze_target(prep: Prepared, target: str) -> dict:
    y = prep.df[target]
    kind = prep.kinds[target]
    info: dict = {"column": target, "problem_type": "classification" if kind == "categorical" else "regression",
                  "n": int(y.notna().sum()), "missing": int(y.isna().sum())}
    if kind == "categorical":
        vc = y.value_counts()
        info["classes"] = [{"value": str(k), "count": int(v), "pct": _f(v / vc.sum() * 100)} for k, v in vc.items()]
        info["majority_share"] = _f(vc.iloc[0] / vc.sum())
        info["minority_share"] = _f(vc.iloc[-1] / vc.sum())
    else:
        info["summary"] = {"mean": _f(y.mean()), "median": _f(y.median()), "std": _f(y.std()),
                           "min": _f(y.min()), "max": _f(y.max())}

    drivers = []
    for col in prep.kinds:
        if col == target:
            continue
        res = association(prep.df[col], prep.kinds[col], y, kind)
        if res is None:
            continue
        drivers.append({
            "column": col, "kind": prep.kinds[col], **res, "strength": strength_label(res["value"] or 0),
            "chart": relationship_chart(prep, col, target, focus=target),
        })
    drivers.sort(key=lambda d: -(d["value"] or 0))
    info["drivers"] = drivers
    return info


# --------------------------------------------------------------------------- #
# Entry point
# --------------------------------------------------------------------------- #
AUTO = "__auto__"  # sentinel: pick the best suggestion (can't clash with a real column name)


def run_eda(clean: pd.DataFrame, profile: dict, target: str | None = AUTO) -> dict:
    """target: AUTO (use the best suggestion), None (no target), or a column name."""
    from .insights import build_insights  # local import: insights depends on this module

    prep = prepare(clean, profile)
    candidates = suggest_targets(prep, list(clean.columns))
    notes: list[str] = []

    chosen: str | None
    if target == AUTO:
        chosen = candidates[0]["column"] if candidates and candidates[0]["score"] >= 2.5 else None
        mode = "auto"
    elif target is None:
        chosen, mode = None, "none"
    elif target in prep.kinds:
        chosen, mode = target, "user"
    else:
        reason = prep.skipped.get(target, "not found in the cleaned data")
        notes.append(f"'{target}' can't be used as the target ({reason}).")
        chosen, mode = None, "none"

    assoc = association_matrix(prep)
    target_info = analyze_target(prep, chosen) if chosen else None

    caveats = _caveats(profile, prep)
    result = {
        "target": {"column": chosen, "mode": mode, "candidates": candidates, "analysis": target_info},
        "associations": assoc,
        "skipped_columns": prep.skipped,
        "sampled": prep.sampled,
        "notes": notes,
        "caveats": caveats,
    }
    result["insights"] = build_insights(prep, assoc, target_info, profile)
    return result


def _caveats(profile: dict, prep: Prepared) -> list[str]:
    out = []
    n = profile["n_rows"]
    dups = profile["duplicate_rows_ignoring_ids"]
    if n and dups / n > 0.3:
        out.append(
            f"{dups / n:.0%} of rows repeat another row. Relationships are real for this file, but p-values "
            "assume independent rows, so they overstate how certain the findings are."
        )
    if n < 100:
        out.append(f"Only {n} rows — treat every pattern as a hint, not a conclusion.")
    if prep.sampled:
        out.append(f"Large file: relationships were computed on a random sample of {MAX_ROWS:,} rows.")
    return out
