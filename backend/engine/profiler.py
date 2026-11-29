"""Statistical profile of the cleaned DataFrame plus a data-quality score.

Output is plain JSON-serialisable dicts so the API can return it directly.
"""

from __future__ import annotations

import math

import numpy as np
import pandas as pd

from .schema import DatasetSchema

HIST_BINS = 20
TOP_N = 20


def _num(x) -> float | None:
    """Convert numpy scalars to plain floats; NaN/inf -> None (valid JSON)."""
    if x is None or x is pd.NA:
        return None
    try:
        f = float(x)
    except (TypeError, ValueError):
        return None
    return None if math.isnan(f) or math.isinf(f) else round(f, 6)


def semantic_type_of(series: pd.Series) -> str:
    """Semantic type for an already-typed column (used for columns created by cleaning)."""
    s = series.dropna()
    if s.empty:
        return "empty"
    if s.nunique() == 1:
        return "constant"
    if pd.api.types.is_bool_dtype(series):
        return "boolean"
    if pd.api.types.is_datetime64_any_dtype(series):
        return "datetime"
    if pd.api.types.is_numeric_dtype(series):
        uniq = s.nunique()
        if uniq == 2:
            return "binary"
        is_int = bool((s == np.round(s)).all())
        return "numeric_discrete" if is_int and uniq <= 15 else "numeric_continuous"
    if isinstance(series.dtype, pd.CategoricalDtype):
        return "binary" if s.nunique() == 2 else "categorical"
    return "text"


def profile_dataset(df: pd.DataFrame, schema: DatasetSchema) -> dict:
    roles = {name: c.role for name, c in schema.columns.items()}
    semantic = {name: c.semantic_type for name, c in schema.columns.items()}

    columns = {}
    for name in df.columns:
        sem = semantic.get(name) or semantic_type_of(df[name])
        if sem == "compound":  # split columns keep the parent's schema entry only
            sem = semantic_type_of(df[name])
        columns[name] = profile_column(df[name], sem, roles.get(name, "feature"))

    ids = [c for c in df.columns if roles.get(c) == "identifier"]
    n_rows, n_cols = df.shape
    total_cells = max(n_rows * n_cols, 1)
    n_missing = int(df.isna().sum().sum())
    exact_dups = int(df.duplicated().sum())
    dups_ignoring_ids = int(df.drop(columns=ids).duplicated().sum()) if ids else exact_dups

    type_counts: dict[str, int] = {}
    for p in columns.values():
        key = "identifier" if p["role"] == "identifier" else p["semantic_type"]
        type_counts[key] = type_counts.get(key, 0) + 1

    warnings = []
    if n_rows < 500:
        warnings.append(
            _warn("info", "small_dataset",
                  f"Only {n_rows} rows. Statistics will be noisy and complex models may overfit.")
        )
    if dups_ignoring_ids:
        share = dups_ignoring_ids / max(n_rows, 1)
        level = "critical" if share > 0.3 else "warning"
        suffix = " (ignoring ID columns)" if ids and dups_ignoring_ids != exact_dups else ""
        msg = f"{dups_ignoring_ids} rows ({share:.0%}) duplicate another row{suffix}."
        if share > 0.3:
            msg += " Such heavy repetition suggests synthetic or resampled data."
        warnings.append(_warn(level, "duplicates", msg))
    if n_missing:
        warnings.append(
            _warn("info", "missing", f"{n_missing} missing cells ({n_missing / total_cells:.1%} of the table).")
        )

    return {
        "n_rows": n_rows,
        "n_columns": n_cols,
        "memory_bytes": int(df.memory_usage(deep=True).sum()),
        "missing_cells": n_missing,
        "missing_pct": _num(n_missing / total_cells * 100),
        "duplicate_rows": exact_dups,
        "duplicate_rows_ignoring_ids": dups_ignoring_ids,
        "identifier_columns": ids,
        "type_counts": type_counts,
        "warnings": warnings,
        "columns": columns,
    }


def profile_column(s: pd.Series, semantic_type: str, role: str) -> dict:
    n = len(s)
    missing = int(s.isna().sum())
    present = s.dropna()
    out: dict = {
        "name": s.name,
        "dtype": str(s.dtype),
        "semantic_type": semantic_type,
        "role": role,
        "count": int(len(present)),
        "missing": missing,
        "missing_pct": _num(missing / n * 100 if n else 0),
        "unique": int(present.nunique()),
        "warnings": [],
    }
    if missing / max(n, 1) > 0.4:
        out["warnings"].append(_warn("warning", "high_missing", f"{missing / n:.0%} of values are missing."))

    if role == "identifier":
        out["summary"] = "Identifier — excluded from analysis."
        return out

    if pd.api.types.is_bool_dtype(s):
        out.update(_categorical_stats(present.astype(str), n))
    elif pd.api.types.is_numeric_dtype(s):
        out.update(_numeric_stats(present.astype("float64"), out))
    elif pd.api.types.is_datetime64_any_dtype(s):
        out.update(_datetime_stats(present))
    elif semantic_type == "text":
        lengths = present.astype(str).str.len()
        out.update({"avg_length": _num(lengths.mean()), "max_length": int(lengths.max()) if len(lengths) else 0})
    else:
        out.update(_categorical_stats(present.astype(str), n))
        if out["unique"] > 50:
            out["warnings"].append(
                _warn("warning", "high_cardinality", f"{out['unique']} distinct labels — consider grouping rare ones.")
            )
    return out


def _numeric_stats(x: pd.Series, out: dict) -> dict:
    if x.empty:
        return {}
    q1, med, q3 = x.quantile([0.25, 0.5, 0.75]).tolist()
    iqr = q3 - q1
    lo, hi = q1 - 1.5 * iqr, q3 + 1.5 * iqr
    n_out = int(((x < lo) | (x > hi)).sum())
    skew = x.skew() if len(x) > 2 else 0.0
    counts, edges = np.histogram(x, bins=min(HIST_BINS, max(x.nunique(), 1)))
    stats = {
        "mean": _num(x.mean()),
        "std": _num(x.std()),
        "min": _num(x.min()),
        "p25": _num(q1),
        "median": _num(med),
        "p75": _num(q3),
        "max": _num(x.max()),
        "skew": _num(skew),
        "kurtosis": _num(x.kurt()) if len(x) > 3 else None,
        "zeros": int((x == 0).sum()),
        "negatives": int((x < 0).sum()),
        "outliers_iqr": n_out,
        "outlier_bounds": [_num(lo), _num(hi)],
        "histogram": {"counts": counts.tolist(), "edges": [_num(e) for e in edges]},
    }
    if stats["skew"] is not None and abs(stats["skew"]) > 1:
        direction = "right (long tail of high values)" if stats["skew"] > 0 else "left (long tail of low values)"
        out["warnings"].append(_warn("info", "skewed", f"Strongly skewed to the {direction}; median is more representative than mean."))
    if n_out / len(x) > 0.05:
        out["warnings"].append(_warn("warning", "outliers", f"{n_out} values ({n_out / len(x):.0%}) fall outside the IQR fences."))
    return stats


def _categorical_stats(x: pd.Series, n_total: int) -> dict:
    vc = x.value_counts()
    top = [
        {"value": str(k), "count": int(v), "pct": _num(v / max(len(x), 1) * 100)}
        for k, v in vc.head(TOP_N).items()
    ]
    rare = int((vc / max(len(x), 1) < 0.01).sum())
    stats = {"top_values": top, "n_rare_labels": rare, "other_count": int(vc.iloc[TOP_N:].sum()) if len(vc) > TOP_N else 0}
    if len(vc) > 1:
        stats["imbalance_ratio"] = _num(vc.iloc[0] / vc.iloc[-1])
    return stats


def _datetime_stats(x: pd.Series) -> dict:
    if x.empty:
        return {}
    return {
        "min": x.min().isoformat(),
        "max": x.max().isoformat(),
        "range_days": int((x.max() - x.min()).days),
    }


def _warn(level: str, code: str, message: str) -> dict:
    return {"level": level, "code": code, "message": message}


# --------------------------------------------------------------------------- #
# Data quality score (computed on the RAW data, i.e. before cleaning)
# --------------------------------------------------------------------------- #
def score_text(score: float) -> str:
    """84.3 -> '84'; 99.9 -> '99.9' (rounding would show a perfect 100)."""
    return f"{score:.1f}" if round(score) == 100 and score < 100 else f"{round(score)}"


def quality_score(raw: pd.DataFrame, schema: DatasetSchema) -> dict:
    n_rows, n_cols = raw.shape
    cells = max(n_rows * n_cols, 1)
    cols = schema.columns.values()

    missing = sum(c.missing_count for c in cols)
    invalid = sum(c.n_invalid for c in cols)
    inconsistent = sum(c.whitespace_issues for c in cols) + sum(
        sum(v.counts[x] for x in v.variants)
        for c in cols
        for v in c.category_variants
        if v.confidence in {"high", "medium"}
    )
    stripped = raw.apply(lambda c: c.str.strip())
    ids = schema.identifier_columns
    dups = int(stripped.drop(columns=ids).duplicated().sum()) if ids else int(stripped.duplicated().sum())

    dims = {
        "completeness": 1 - missing / cells,
        "validity": 1 - invalid / cells,
        "consistency": 1 - inconsistent / cells,
        "uniqueness": 1 - dups / max(n_rows, 1),
    }
    weights = {"completeness": 0.3, "validity": 0.25, "consistency": 0.2, "uniqueness": 0.25}
    score = sum(dims[k] * weights[k] for k in dims) * 100
    shown = round(score, 1)
    if score < 100 and shown >= 100:
        shown = 99.9  # a file with any problem must never look perfect
    grade = "A" if score >= 90 else "B" if score >= 80 else "C" if score >= 70 else "D" if score >= 60 else "F"
    return {
        "score": shown,
        "display": score_text(shown),
        "grade": grade,
        "dimensions": {k: round(v * 100, 1) for k, v in dims.items()},
        "details": {
            "missing_cells": missing,
            "invalid_cells": invalid,
            "inconsistent_cells": inconsistent,
            "duplicate_rows": dups,
        },
    }
