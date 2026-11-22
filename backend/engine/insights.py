"""Turn EDA statistics into ranked, plain-language insights.

Each insight has a score (0–1, higher = more important), the columns it is about,
title + body text for each audience (learn / analyst / business), the statistic
behind it and chart data. Text is generated from templates filled with *specific*
numbers from the data ("43% vs 21% overall"), never generic filler.
"""

from __future__ import annotations

import re
from typing import TYPE_CHECKING

from .eda import relationship_chart, strength_label

if TYPE_CHECKING:
    from .eda import Prepared

MAX_INSIGHTS = 15
MIN_PAIR_STRENGTH = 0.4
MIN_DRIVER_STRENGTH = 0.3
REDUNDANT = 0.9
ALPHA = 0.01


# --------------------------------------------------------------------------- #
# Formatting helpers
# --------------------------------------------------------------------------- #
def fmt(v) -> str:
    if v is None:
        return "—"
    v = round(float(v), 2)
    if abs(v) >= 1000:
        return f"{v:,.0f}"
    if v == int(v):
        return str(int(v))
    text = f"{v:.2f}" if abs(v) < 100 else f"{v:.1f}"
    return text.rstrip("0").rstrip(".")


def pct(x: float | None) -> str:
    return "—" if x is None else f"{x * 100:.0f}%"


def article(word: str) -> str:
    return "an" if word[:1].lower() in "aeiou" else "a"


def p_text(p: float | None) -> str:
    if p is None:
        return "p n/a"
    return "p < 0.001" if p < 0.001 else f"p = {p:.3f}"


def _id(*parts: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", ":".join(parts).lower()).strip("-")


def _insight(kind, score, columns, title, body, stat=None, chart=None) -> dict:
    return {
        "id": _id(kind, *columns),
        "kind": kind,
        "score": round(min(max(score, 0), 1), 3),
        "columns": list(columns),
        "title": title,
        "body": body,
        "stat": stat,
        "chart": chart,
    }


def _same(text: str) -> dict:
    return {"learn": text, "analyst": text, "business": text}


# --------------------------------------------------------------------------- #
# Specific facts pulled from chart data
# --------------------------------------------------------------------------- #
def best_lift(chart: dict, total_n: int) -> dict | None:
    """The (row level, series class) cell whose share most exceeds the overall share."""
    min_n = max(10, int(0.05 * total_n))
    best = None
    for row in chart["rows"]:
        if row["n"] < min_n:
            continue
        for k, share in enumerate(row["shares"]):
            base = chart["overall"][k] or 0
            if share is None or base <= 0 or chart["series"][k] == "Other":
                continue
            diff = share - base
            if best is None or diff > best["diff"]:
                best = {"row": row["row"], "cls": chart["series"][k], "share": share, "overall": base,
                        "n": row["n"], "diff": diff, "lift": share / base}
    return best if best and best["diff"] > 0.05 else None


# --------------------------------------------------------------------------- #
# Templates per relationship type
# --------------------------------------------------------------------------- #
def describe_pair(stat: dict, chart: dict, total_n: int) -> tuple[dict, dict] | None:
    """(title, body) per mode for one relationship, using the chart's concrete numbers."""
    v = stat["value"] or 0
    strength = strength_label(v)
    t = chart["type"]

    if t == "binned_line":
        a, b = chart["x_column"], chart["y_column"]
        r = stat.get("signed") or 0
        direction = "higher" if r > 0 else "lower"
        pts = chart["points"]
        lo, hi = pts[0], pts[-1]
        concrete = (
            f"Where {a} is lowest (around {fmt(lo['x'])}) the average {b} is {fmt(lo['y'])}; "
            f"where it is highest (around {fmt(hi['x'])}) it is {fmt(hi['y'])}."
        )
        title = _same(f"Higher {a} goes with {direction} {b}")
        body = {
            "business": f"Records with higher {a} tend to have {direction} {b}. {concrete}",
            "learn": (
                f"{a} and {b} have a {strength} {'positive' if r > 0 else 'negative'} correlation (r = {r:.2f}): "
                f"when one rises, the other tends to {'rise' if r > 0 else 'fall'}. {concrete} "
                "Correlation shows that two things move together — not that one causes the other."
            ),
            "analyst": (
                f"Pearson r = {r:.2f}, Spearman ρ = {stat.get('spearman') or 0:.2f}, {p_text(stat['p_value'])}, n = {stat['n']}."
            ),
        }
        return title, body

    if t == "group_stats":
        val, grp = chart["value_column"], chart["group_column"]
        min_n = max(5, int(0.02 * total_n))
        groups = [g for g in chart["groups"] if g["mean"] is not None and g["n"] >= min_n]
        if len(groups) < 2:
            return None
        hi, lo = groups[0], groups[-1]
        eta2 = v * v
        title = _same(f"{val} differs by {grp}: {fmt(hi['mean'])} for '{hi['group']}' vs {fmt(lo['mean'])} for '{lo['group']}'")
        means = "; ".join(f"{g['group']} {fmt(g['mean'])}" for g in groups[:5])
        body = {
            "business": (
                f"On average, '{hi['group']}' records have {article(val)} {val} of {fmt(hi['mean'])}, "
                f"while '{lo['group']}' records have {fmt(lo['mean'])}."
            ),
            "learn": (
                f"Average {val} ranges from {fmt(lo['mean'])} ('{lo['group']}') to {fmt(hi['mean'])} ('{hi['group']}'). "
                f"The correlation ratio η = {v:.2f} is {strength}: about {eta2 * 100:.0f}% of the variation in {val} "
                f"lines up with which {grp} group a row belongs to."
            ),
            "analyst": f"η = {v:.2f} (η² = {eta2:.2f}), one-way ANOVA {p_text(stat['p_value'])}, n = {stat['n']}. Means: {means}.",
        }
        return title, body

    if t == "stacked_share":
        rcol, scol = chart["row_column"], chart["series_column"]
        lift = best_lift(chart, total_n)
        if lift is None:
            return None
        title = _same(f"{scol} '{lift['cls']}' is far more common when {rcol} is '{lift['row']}'")
        fact = (
            f"Among records where {rcol} is '{lift['row']}', {pct(lift['share'])} have {scol} '{lift['cls']}' "
            f"— versus {pct(lift['overall'])} overall."
        )
        body = {
            "business": fact,
            "learn": (
                f"{fact} Cramér's V = {v:.2f} measures how strongly two category columns are linked "
                f"(0 = unrelated, 1 = one fully determines the other); this is {strength}."
            ),
            "analyst": (
                f"Cramér's V = {v:.2f}, χ² {p_text(stat['p_value'])}, n = {stat['n']}. "
                f"P({scol}='{lift['cls']}' | {rcol}='{lift['row']}') = {lift['share']:.2f} vs base {lift['overall']:.2f} "
                f"(lift {lift['lift']:.1f}×, {lift['n']} rows)."
            ),
        }
        return title, body
    return None


# --------------------------------------------------------------------------- #
# Builders
# --------------------------------------------------------------------------- #
def _drivers(target_info: dict, total_n: int) -> list[dict]:
    target = target_info["column"]
    strong = [
        d for d in target_info["drivers"]
        if (d["value"] or 0) >= MIN_DRIVER_STRENGTH and (d["p_value"] is None or d["p_value"] < ALPHA)
    ]
    out: list[dict] = []
    if strong:
        top = strong[:3]
        names = [d["column"] for d in top]
        listed = names[0] if len(names) == 1 else ", ".join(names[:-1]) + f" and {names[-1]}"
        verb = "is" if len(names) == 1 else "are"
        bars = {
            "type": "strength_bars",
            "target": target,
            "bars": [{"column": d["column"], "value": d["value"], "measure": d["measure"], "strength": d["strength"]}
                     for d in target_info["drivers"][:10]],
        }
        out.append(_insight(
            "target_drivers", 0.95, [target, *names],
            _same(f"{listed} {verb} most closely linked to {target}"),
            {
                "business": f"These are the fields that differ most between {target} groups — the best place to start looking.",
                "learn": (
                    f"We measured how strongly every column relates to {target} on a 0–1 scale "
                    "(correlation for numbers, Cramér's V for categories, η for number-vs-category). "
                    f"{listed} {verb} the strongest. Strong links make good candidates for predicting {target}, "
                    "but they don't prove cause and effect."
                ),
                "analyst": "Ranked association with target: " + "; ".join(
                    f"{d['column']} {d['measure']}={d['value']:.2f}" for d in top
                ) + ".",
            },
            stat=None, chart=bars,
        ))
    for d in strong[:5]:
        described = describe_pair(d, d["chart"], total_n)
        if described is None:
            continue
        title, body = described
        out.append(_insight("target_driver", 0.6 + 0.3 * (d["value"] or 0), [d["column"], target], title, body,
                            stat=_stat(d), chart=d["chart"]))
    return out


def _imbalance(target_info: dict) -> list[dict]:
    if target_info["problem_type"] != "classification":
        return []
    maj, mino = target_info["majority_share"] or 0, target_info["minority_share"] or 0
    if maj < 0.7 and mino >= 0.1:
        return []
    target = target_info["column"]
    top, low = target_info["classes"][0], target_info["classes"][-1]
    return [_insight(
        "class_imbalance", 0.7, [target],
        _same(f"{target} is imbalanced: '{top['value']}' is {pct(maj)} of rows, '{low['value']}' only {pct(mino)}"),
        {
            "business": (
                f"Most records fall into one group, so a guess of '{top['value']}' every time would already be right "
                f"{pct(maj)} of the time — keep that in mind when judging any prediction."
            ),
            "learn": (
                f"When one class dominates, plain accuracy is misleading: always predicting '{top['value']}' scores {pct(maj)}. "
                "Use stratified train/test splits and metrics like F1 or balanced accuracy, and consider class weights."
            ),
            "analyst": f"Majority {pct(maj)}, minority {pct(mino)}. Stratify splits; report balanced accuracy / macro-F1.",
        },
        chart={"type": "class_balance", "column": target, "classes": target_info["classes"]},
    )]


MAX_PER_COLUMN = 2  # keeps the list varied instead of ten insights about one column


def _pairs(prep: "Prepared", assoc: dict, target: str | None, total_n: int, seen: set) -> list[dict]:
    out = []
    uses: dict[str, int] = {}
    for pair in assoc["pairs"]:
        a, b = pair["a"], pair["b"]
        v = pair["value"] or 0
        if target in (a, b) or frozenset((a, b)) in seen:
            continue
        if uses.get(a, 0) >= MAX_PER_COLUMN or uses.get(b, 0) >= MAX_PER_COLUMN:
            continue
        if v < MIN_PAIR_STRENGTH or (pair["p_value"] is not None and pair["p_value"] >= ALPHA):
            continue
        seen.add(frozenset((a, b)))
        uses[a] = uses.get(a, 0) + 1
        uses[b] = uses.get(b, 0) + 1
        if v >= REDUNDANT:
            out.append(_insight(
                "redundant", 0.7, [a, b],
                _same(f"{a} and {b} carry almost the same information"),
                {
                    "business": f"{a} and {b} move almost in lockstep, so looking at one tells you most of what the other would.",
                    "learn": (
                        f"The two columns are extremely closely related (strength {v:.2f} out of 1). For machine learning "
                        "this is called multicollinearity: near-duplicate inputs can make some models unstable and hard to "
                        "interpret, so it's common to keep just one."
                    ),
                    "analyst": f"{pair['measure']} = {v:.2f}, {p_text(pair['p_value'])}. Consider dropping one before linear modelling.",
                },
                stat=_stat(pair), chart=relationship_chart(prep, a, b),
            ))
            continue
        # For two categories, put the one with fewer labels on the colour (series) axis.
        if prep.kinds[a] == prep.kinds[b] == "categorical" and prep.df[a].nunique() < prep.df[b].nunique():
            a, b = b, a
        chart = relationship_chart(prep, a, b)
        described = describe_pair(pair, chart, total_n)
        if described is None:
            continue
        title, body = described
        kind = {"pearson": "correlation", "eta": "group_difference", "cramers_v": "category_link"}[pair["measure"]]
        out.append(_insight(kind, 0.3 + 0.4 * v, [a, b], title, body, stat=_stat(pair), chart=chart))
    return out


def _dominant(profile: dict, target: str | None, kinds: dict) -> list[dict]:
    out = []
    for name, col in profile["columns"].items():
        if name == target or name not in kinds or kinds[name] != "categorical":
            continue
        top = (col.get("top_values") or [None])[0]
        if top and top["pct"] >= 90:
            out.append(_insight(
                "dominant_value", 0.2, [name],
                _same(f"Almost every record has '{top['value']}' for {name} ({top['pct']:.0f}%)"),
                {
                    "business": f"{name} barely varies, so it can't explain much on its own.",
                    "learn": f"A column where one value covers {top['pct']:.0f}% of rows has little information; models gain little from it.",
                    "analyst": f"Top value share {top['pct']:.1f}% — near-constant; consider dropping or grouping.",
                },
            ))
    return out


def explain_pair(prep: "Prepared", a: str, b: str, total_n: int, focus: str | None = None) -> dict:
    """Statistic, chart and plain-language description for any pair of usable columns."""
    from .eda import association

    for col in (a, b):
        if col not in prep.kinds:
            raise KeyError(col)
    stat = association(prep.df[a], prep.kinds[a], prep.df[b], prep.kinds[b])
    if stat is None:
        return {"a": a, "b": b, "stat": None, "chart": None, "title": None, "body": None}
    stat = {**stat, "strength": strength_label(stat["value"] or 0)}
    if focus is None and prep.kinds[a] == prep.kinds[b] == "categorical" and prep.df[a].nunique() < prep.df[b].nunique():
        a, b = b, a
    chart = relationship_chart(prep, a, b, focus=focus)
    described = describe_pair(stat, chart, total_n)
    if described is None:
        weak = _same(f"No clear pattern between {a} and {b}")
        body = {
            "business": f"{a} and {b} don't show a meaningful link in this data.",
            "learn": f"The relationship strength is {stat['value']:.2f} on a 0–1 scale ({stat['strength']}), too weak to describe as a pattern.",
            "analyst": f"{stat['measure']} = {stat['value']:.2f}, {p_text(stat['p_value'])}, n = {stat['n']}.",
        }
        return {"a": a, "b": b, "stat": _stat(stat), "chart": chart, "title": weak, "body": body}
    title, body = described
    if stat["strength"] in {"weak", "negligible"}:
        note = f" The link is {stat['strength']}, so treat this as a small effect."
        body = {k: v + note for k, v in body.items()}
    return {"a": a, "b": b, "stat": _stat(stat), "chart": chart, "title": title, "body": body}


def _stat(d: dict) -> dict:
    return {k: d.get(k) for k in ("measure", "value", "signed", "spearman", "p_value", "n", "strength") if d.get(k) is not None}


def build_insights(prep: "Prepared", assoc: dict, target_info: dict | None, profile: dict) -> list[dict]:
    total_n = profile["n_rows"]
    target = target_info["column"] if target_info else None
    insights: list[dict] = []
    seen: set = set()
    if target_info:
        insights += _drivers(target_info, total_n)
        insights += _imbalance(target_info)
        seen |= {frozenset((d["column"], target)) for d in target_info["drivers"]}
    insights += _pairs(prep, assoc, target, total_n, seen)
    insights += _dominant(profile, target, prep.kinds)
    insights.sort(key=lambda i: -i["score"])
    return insights[:MAX_INSIGHTS]
