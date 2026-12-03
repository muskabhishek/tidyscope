"""The Explore dashboard: key numbers and one chart per important column, for the filtered rows.

Like a Superset dashboard with native filters: the same filters drive every panel, and each panel
also shows the whole-file figure so the effect of a filter is visible at a glance.
"""

from __future__ import annotations

import re

import numpy as np
import pandas as pd

from .filters import apply_filters, filter_options, profile_subset
from .questions import _diverse

MAX_PANELS = 8
MAX_BARS = 12
BIRTH = re.compile(r"birth|\bdob\b|born", re.I)  # birth dates say little as a timeline


def _mean(s: pd.Series) -> float | None:
    x = pd.to_numeric(s, errors="coerce").dropna()
    return float(x.mean()) if len(x) else None


def _rare_class(series: pd.Series) -> str | None:
    """The class worth tracking: the smallest one with at least 5% of rows (e.g. 'Insomnia', 'defaulted')."""
    shares = series.dropna().astype("string").value_counts(normalize=True)
    big_enough = shares[shares >= 0.05]
    return str(big_enough.index[-1]) if len(big_enough) >= 2 else None


def _share(series: pd.Series, label: str) -> float | None:
    s = series.dropna().astype("string")
    return float((s == label).mean() * 100) if len(s) else None


def _value_counts(s: pd.Series, n_total: int) -> list[dict]:
    counts = s.dropna().astype("string").value_counts()
    counts = counts[counts > 0]
    return [{"value": str(v), "count": int(c), "pct": round(c / max(n_total, 1) * 100, 2)} for v, c in counts.items()]


def _panel(col: str, full: pd.Series, sub: pd.Series, prof: dict, opt: dict) -> dict | None:
    kind = opt["kind"]
    n = len(sub)
    if kind == "dates":
        x = sub.dropna()
        if x.empty:
            return {"column": col, "kind": kind, "chart": None, "summary": "No dates in the filtered rows."}
        span_days = (x.max() - x.min()).days
        freq, word = ("D", "day") if span_days <= 62 else ("M", "month") if span_days <= 3 * 366 else ("Y", "year")
        per = x.dt.to_period(freq).value_counts().sort_index()
        if len(per) > 48:
            per = per.iloc[-48:]
        items = [{"label": str(p), "value": int(c), "n": int(c)} for p, c in per.items()]
        return {"column": col, "kind": kind, "chart": {"type": "value_bars", "label": f"Rows per {word}", "items": items},
                "summary": f"{x.min().date()} to {x.max().date()}"}

    if kind == "values" or (kind == "range" and opt.get("values")):
        items = _value_counts(sub, n)
        if not items:
            return None
        if kind == "range":  # small numbers such as ratings read best in their natural order
            items.sort(key=lambda i: float(i["value"]))
        shown = items[:MAX_BARS]
        top = max(items, key=lambda i: i["count"])
        return {"column": col, "kind": "values",
                "chart": {"type": "class_balance", "column": col, "classes": shown},
                "more": max(len(items) - len(shown), 0),
                "summary": f"Most common: {top['value']} ({top['pct']:.0f}%)"}

    hist = prof.get("histogram")
    if not hist:
        return None
    m, mo = _mean(sub), _mean(full)
    summary = f"Average {m:,.4g}" + (f" (whole file {mo:,.4g})" if mo is not None and m is not None else "") if m is not None else ""
    return {"column": col, "kind": "range", "chart": {"type": "histogram", "column": col, **hist}, "summary": summary}


def build_dashboard(result, filters: list[dict] | None, eng=None) -> dict:
    df, profile, eda = result.clean, result.profile, result.eda
    applied = apply_filters(df, filters)
    sub = df[applied.mask]
    sub_prof = profile_subset(sub, profile) if applied.active else profile
    options = {o["column"]: o for o in cached_options(result)}

    t = eda["target"]["analysis"]
    target = eda["target"]["column"] if t else None

    # key numbers: rows, the outcome, then the numbers most linked to it
    kpis = [{"label": "Rows", "value": applied.n, "overall": len(df), "unit": "rows"}]
    if target and target in df.columns:
        if t["problem_type"] == "classification":
            cls = _rare_class(df[target])
            if cls is not None:
                kpis.append({"label": f"{target}: {cls}", "value": _share(sub[target], cls),
                             "overall": _share(df[target], cls), "unit": "%"})
        else:
            kpis.append({"label": f"Average {target}", "value": _mean(sub[target]), "overall": _mean(df[target]), "unit": None})

    drivers = [d["column"] for d in (t or {}).get("drivers", [])]

    def rank(c):
        return drivers.index(c) if c in drivers else len(drivers)

    cols = [c for c in options if c != target]
    cols.sort(key=rank)
    if eng is not None:  # skip near-copies (Systolic vs Diastolic BP) when a chat engine is at hand
        drop = _diverse_drop(eng, cols)
        cols = [c for c in cols if c not in drop]
    nums = [c for c in cols if options[c]["kind"] == "range" and not options[c].get("values")]
    for c in nums[: 4 - len(kpis) + 1]:
        kpis.append({"label": f"Average {c}", "value": _mean(sub[c]), "overall": _mean(df[c]), "unit": None})
    kpis = kpis[:4]

    panels = []
    # one event timeline (order date, loan date) leads; other dates, such as birth dates, go last
    dates = [c for c in cols if options[c]["kind"] == "dates"]
    lead = [c for c in dates if not BIRTH.search(str(c))][:1]
    ordered = ([target] if target in options else []) + lead + \
              [c for c in cols if options[c]["kind"] != "dates"] + [c for c in dates if c not in lead]
    for c in ordered:
        if len(panels) >= MAX_PANELS:
            break
        p = _panel(c, df[c], sub[c], sub_prof["columns"][c], options[c])
        if p:
            p["is_target"] = c == target
            panels.append(p)

    return {
        "n": applied.n,
        "total": len(df),
        "filters": applied.human,
        "kpis": [{**k, "value": _clean(k["value"]), "overall": _clean(k["overall"])} for k in kpis],
        "panels": panels,
    }


def cached_options(result) -> list[dict]:
    """Filter options depend only on the cleaned data, so they're computed once per analysis result."""
    cached = getattr(result, "_filter_options", None)
    if cached is None:
        cached = filter_options(result.clean, result.profile)
        result._filter_options = cached
    return cached


def _diverse_drop(eng, cols: list[str]) -> set[str]:
    kept = set(_diverse(eng, cols))
    return {c for c in cols if c not in kept}


def _clean(v):
    if v is None:
        return None
    if isinstance(v, (float, np.floating)) and not np.isfinite(v):
        return None
    return round(float(v), 4) if isinstance(v, (float, np.floating)) else int(v)
