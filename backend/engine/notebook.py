"""Export the whole analysis as a runnable Jupyter notebook.

Structure: summary → load → cleaning (one explained cell per step) → profile → EDA
(insights with matplotlib charts) → models (if trained) → caveats. Every code cell is
plain pandas / matplotlib / scikit-learn so the notebook runs anywhere.
"""

from __future__ import annotations

from datetime import date

import nbformat
from nbformat.v4 import new_code_cell, new_markdown_cell, new_notebook

from .codegen import load_code
from .ml import training_parts
from .narrative import MODE_LABEL, summary_sentences

PALETTE = ["#2a78d6", "#eb6834", "#1baf7a", "#eda100", "#e87ba4", "#008300", "#6250d6", "#e34948"]

SETUP = f'''import numpy as np
import pandas as pd
import matplotlib.pyplot as plt

BLUE = "#2a78d6"
PALETTE = {PALETTE!r}
plt.rcParams.update({{"figure.figsize": (8, 4), "axes.spines.top": False, "axes.spines.right": False,
                     "axes.grid": True, "grid.color": "#e9e8e4", "axes.axisbelow": True}})
pd.set_option("display.max_columns", 50)'''

INTRO = {
    "learn": (
        "This notebook walks through the analysis step by step. Each code cell is followed by the reason it exists, "
        "so you can learn the workflow and re-run or change any step."
    ),
    "analyst": "Reproducible pipeline: load → clean → profile → EDA → baseline models.",
    "business": "A record of how the data was checked, cleaned and analysed. Run all cells to reproduce every number.",
}


def _md(text: str):
    return new_markdown_cell(text.strip())


def _code(src: str):
    return new_code_cell(src.strip("\n"))


def build_notebook(result, mode: str = "learn", ml: dict | None = None, path: str | None = None) -> nbformat.NotebookNode:
    meta = result.meta
    cells = []

    # ------------------------------------------------------------------ title
    bullets = "\n".join(f"- {s}" for s in summary_sentences(result, mode, ml))
    cells.append(_md(f"""
# Analysis of `{meta.filename}`

*Generated {date.today().isoformat()} · explanation style: {MODE_LABEL[mode]}*

{INTRO[mode]}

## Summary
{bullets}
"""))
    caveats = result.eda.get("caveats") or []
    if caveats:
        cells.append(_md("> **Caveats**\n>\n" + "\n>\n".join(f"> - {c}" for c in caveats)))

    # ------------------------------------------------------------------- load
    cells.append(_md("## 1. Load the data"))
    if mode == "learn":
        cells.append(_md(
            "Everything is read as **text** first, with pandas' automatic missing-value detection switched off. "
            "Otherwise pandas would silently turn values like `\"None\"` into missing values — which can destroy "
            "real information."
        ))
    cells.append(_code(SETUP))
    cells.append(_code(f"PATH = {(path or meta.filename)!r}  # change this if the file lives elsewhere\n\n" + "\n".join(load_code(meta)) + "\ndf.head()"))

    # --------------------------------------------------------------- cleaning
    cells.append(_md("## 2. Clean the data"))
    enabled = [op for op in result.plan if op.enabled]
    skipped = [op for op in result.plan if not op.enabled]
    # Steps stay in plan order (it matters); consecutive type conversions share one cell.
    conversions: list = []

    def flush_conversions() -> None:
        if not conversions:
            return
        cells.append(_md(
            "**Convert each column to its proper type**  \n"
            + {
                "learn": "Files store everything as text; these lines turn columns into numbers, categories or dates so they can be calculated with.",
                "analyst": "dtype conversions.",
                "business": "Each field is stored as the right kind of value (number, category, date).",
            }[mode]
        ))
        cells.append(_code("\n".join(op.to_code() for op in conversions) + "\ndf.dtypes"))
        conversions.clear()

    for op in enabled:
        if op.kind == "convert_type":
            conversions.append(op)
            continue
        flush_conversions()
        cells.append(_md(f"**{op.title()}**  \n{op.explain()[mode]}"))
        cells.append(_code(op.to_code()))
    flush_conversions()
    if skipped:
        listing = "\n".join(f"- **{op.title()}** — {op.reason}" for op in skipped)
        cells.append(_md(f"**Suggestions that were *not* applied** (enable them in the app if they fit your data):\n\n{listing}"))

    # ---------------------------------------------------------------- profile
    cells.append(_md("## 3. Profile"))
    q = result.quality
    dims = ", ".join(f"{k} {v:.0f}%" for k, v in q["dimensions"].items())
    warn = "\n".join(f"- **{w['level']}** — {w['message']}" for w in result.profile["warnings"]) or "- none"
    cells.append(_md(f"Data quality **{q['score']} / 100 (grade {q['grade']})**: {dims}.\n\n{warn}"))
    ids = result.profile["identifier_columns"]
    cells.append(_code(
        f"ID_COLUMNS = {ids!r}\n"
        "df.drop(columns=ID_COLUMNS).describe(include='all').T"
    ))

    # -------------------------------------------------------------------- EDA
    cells.append(_md("## 4. Explore relationships"))
    numeric_cols = [c for c, k in zip(result.eda["associations"]["columns"], result.eda["associations"]["kinds"]) if k == "numeric"]
    if len(numeric_cols) >= 2:
        if mode == "learn":
            cells.append(_md(
                "A **correlation matrix** shows how pairs of numeric columns move together: +1 (blue) means they rise "
                "together, −1 (red) means one rises as the other falls, 0 means no straight-line link."
            ))
        cells.append(_code(f'''num_cols = {numeric_cols!r}
corr = df[num_cols].corr()
fig, ax = plt.subplots(figsize=(1 + 0.6 * len(num_cols), 0.8 + 0.5 * len(num_cols)))
im = ax.imshow(corr, cmap="RdBu", vmin=-1, vmax=1)
ax.set_xticks(range(len(num_cols)), num_cols, rotation=45, ha="right")
ax.set_yticks(range(len(num_cols)), num_cols)
ax.grid(False)
for i in range(len(num_cols)):
    for j in range(len(num_cols)):
        ax.text(j, i, f"{{corr.iloc[i, j]:.2f}}", ha="center", va="center", fontsize=8,
                color="white" if abs(corr.iloc[i, j]) > 0.6 else "black")
fig.colorbar(im, ax=ax, shrink=0.8)
plt.tight_layout(); plt.show()'''))

    for ins in (result.eda.get("insights") or [])[:8]:
        cells.append(_md(f"### {ins['title'][mode]}\n{ins['body'][mode]}"))
        code = chart_code(ins.get("chart"))
        if code:
            cells.append(_code(code))

    # ----------------------------------------------------------------- models
    target = result.eda["target"]["column"]
    cells.append(_md("## 5. Baseline models"))
    if ml:
        parts = training_parts(ml)
        cells.append(_md(ml["summary"][mode]))
        if mode == "learn":
            cells.append(_md(
                "The next cell defines reusable building blocks: a preprocessing step (fill gaps, scale numbers, "
                "one-hot encode categories) that is learned **inside** each cross-validation fold, the candidate models, "
                "and grouping so identical rows never sit in both training and test data."
            ))
        cells.append(_code(parts["core"]))
        cells.append(_code(parts["setup"]))
        cells.append(_md("Cross-validate every model (this takes a few seconds):"))
        cells.append(_code(parts["evaluate"]))
        cells.append(_code(parts["final"]))
    elif target:
        cells.append(_md(f"Target: **{target}**. Train models in the app's *Models* tab, then export again to add this section."))
    else:
        cells.append(_md("No target column was chosen, so no models were trained."))

    nb = new_notebook(cells=cells)
    nb.metadata.update({
        "kernelspec": {"display_name": "Python 3", "language": "python", "name": "python3"},
        "language_info": {"name": "python"},
    })
    return nb


def chart_code(chart: dict | None) -> str | None:
    """matplotlib code that redraws an insight's chart from `df`."""
    if not chart:
        return None
    t = chart["type"]
    if t == "group_stats":
        v, g = chart["value_column"], chart["group_column"]
        return f'''means = df.groupby({g!r}, observed=True)[{v!r}].mean().dropna().sort_values()
fig, ax = plt.subplots(figsize=(8, 0.35 * len(means) + 1.2))
ax.scatter(means.values, means.index.astype(str), color=BLUE, s=50, zorder=3)
ax.axvline(df[{v!r}].mean(), color="#999", lw=1, label="overall average")
ax.set_xlabel("Average {v}"); ax.set_ylabel({g!r}); ax.legend(frameon=False)
plt.tight_layout(); plt.show()'''
    if t == "stacked_share":
        r, s = chart["row_column"], chart["series_column"]
        return f'''shares = pd.crosstab(df[{r!r}], df[{s!r}], normalize="index")
shares = shares.loc[df[{r!r}].value_counts().index[:12].intersection(shares.index)]
ax = shares.plot.barh(stacked=True, color=PALETTE[: shares.shape[1]], width=0.7, figsize=(8, 0.35 * len(shares) + 1.2))
ax.set_xlabel("Share of rows"); ax.set_xlim(0, 1); ax.invert_yaxis()
ax.legend(title={s!r}, bbox_to_anchor=(1.01, 1), loc="upper left", frameon=False)
plt.tight_layout(); plt.show()'''
    if t == "binned_line":
        x, y = chart["x_column"], chart["y_column"]
        return f'''xs = df[{x!r}].astype(float)
bands = pd.qcut(xs, q=10, duplicates="drop") if xs.nunique() > 10 else xs
line = df.assign(_band=bands).groupby("_band", observed=True).agg(x=({x!r}, "mean"), y=({y!r}, "mean"))
fig, ax = plt.subplots()
ax.plot(line["x"], line["y"], marker="o", color=BLUE, lw=2)
ax.set_xlabel({x!r}); ax.set_ylabel("Average {y}")
plt.tight_layout(); plt.show()'''
    if t == "strength_bars":
        values = {b["column"]: round(b["value"], 3) for b in chart["bars"]}
        return f'''strength = pd.Series({values!r}).sort_values()
ax = strength.plot.barh(color=BLUE, figsize=(8, 0.3 * len(strength) + 1.2))
ax.set_xlabel("Strength of link with {chart['target']} (0–1)"); ax.set_xlim(0, 1)
plt.tight_layout(); plt.show()'''
    if t == "class_balance":
        c = chart["column"]
        return f'''ax = df[{c!r}].value_counts().sort_values().plot.barh(color=BLUE)
ax.set_xlabel("Rows")
plt.tight_layout(); plt.show()'''
    return None


def notebook_json(result, mode: str = "learn", ml: dict | None = None, path: str | None = None) -> str:
    return nbformat.writes(build_notebook(result, mode, ml, path))
