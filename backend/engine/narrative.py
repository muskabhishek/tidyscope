"""Short plain-language story of an analysis, shared by the notebook and the HTML report.

Mirrors the frontend's buildSummary so every export reads the same way.
"""

from __future__ import annotations

GRADE_WORDS = {"A": "excellent", "B": "good", "C": "fair", "D": "poor", "F": "very poor"}
MODE_LABEL = {"learn": "Learn", "analyst": "Analyst", "business": "Business"}


def plural(n: int, one: str, many: str | None = None) -> str:
    return f"{n:,} {one if n == 1 else (many or one + 's')}"


def summary_sentences(result, mode: str, ml: dict | None = None) -> list[str]:
    p, q, meta = result.profile, result.quality, result.meta
    out: list[str] = []
    if mode == "business":
        out.append(f"This file has {plural(meta.n_rows, 'record')} with {plural(meta.n_columns, 'field')} each.")
        out.append(f"Overall data quality is {GRADE_WORDS[q['grade']]} ({q.get('display', round(q['score']))} out of 100).")
    elif mode == "learn":
        out.append(
            f"The table has {plural(meta.n_rows, 'row')} (observations) and {plural(meta.n_columns, 'column')} (variables)."
        )
        out.append(
            f"Its data-quality score is {q.get('display', round(q['score']))} out of 100 (grade {q['grade']}): a weighted mix of "
            "completeness, validity, consistency and uniqueness."
        )
    else:
        out.append(f"{plural(meta.n_rows, 'row')} × {plural(meta.n_columns, 'column')}. Quality {q['score']} ({q['grade']}).")

    if p["missing_cells"] == 0:
        out.append("No missing values." if mode == "analyst" else "Nothing is missing — every field is filled in.")
    else:
        worst = max(p["columns"].values(), key=lambda c: c["missing_pct"] or 0)
        out.append(
            f"{p['missing_pct']:.1f}% of all values are missing; the most affected column is "
            f"“{worst['name']}” ({worst['missing_pct']:.1f}%)."
        )

    dups = p["duplicate_rows_ignoring_ids"]
    if dups:
        share = f"{dups / p['n_rows']:.0%}"
        if mode == "business":
            out.append(f"Watch out: {share} of records repeat another record exactly, so totals and averages may be inflated.")
        else:
            out.append(f"{plural(dups, 'row')} ({share}) repeat another row{' apart from the ID' if p['identifier_columns'] else ''}.")

    applied = [op for op in result.plan if op.enabled and op.kind != "convert_type"]
    pending = [op for op in result.plan if not op.enabled]
    if applied or pending:
        fixed = f"{plural(len(applied), 'issue')} fixed automatically" if applied else "No issues needed fixing"
        extra = f", {plural(len(pending), 'suggestion')} left for review" if pending else ""
        out.append(fixed + extra + ".")

    insights = result.eda.get("insights") or []
    if insights:
        out.append(f"Headline finding: {insights[0]['title'][mode]}.")
    if ml:
        out.append(ml["summary"][mode].split(". ")[0].rstrip(".") + ".")
    return out
