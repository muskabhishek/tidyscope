"""Self-contained HTML report (inline CSS + SVG, no scripts, no external requests).

Designed to be emailed, opened offline, or printed to PDF from any browser.
All user-provided text (file name, column names, labels) is HTML-escaped.
"""

from __future__ import annotations

from datetime import date
from html import escape

from .narrative import GRADE_WORDS, MODE_LABEL, summary_sentences

KIND_LABEL = {
    "target_drivers": "Key drivers", "target_driver": "Linked to target", "class_imbalance": "Imbalance",
    "correlation": "Correlation", "group_difference": "Group difference", "category_link": "Category link",
    "redundant": "Near-duplicate", "dominant_value": "Low variety",
}
TYPE_LABEL = {
    "numeric_continuous": "Numeric", "numeric_discrete": "Scale / count", "binary": "Two values",
    "categorical": "Category", "boolean": "Yes / no", "datetime": "Date", "text": "Free text",
    "identifier": "ID", "constant": "Constant", "empty": "Empty", "code": "Code / ID", "duration": "Duration",
}
LEVEL_ICON = {"critical": "●", "warning": "▲", "info": "i"}


def e(x) -> str:
    return escape(str(x), quote=True)


def num(v, digits: int = 2) -> str:
    if v is None:
        return "—"
    v = float(v)
    if abs(v) >= 1000:
        return f"{v:,.0f}"
    if v == int(v):
        return str(int(v))
    return f"{v:.{digits}f}".rstrip("0").rstrip(".")


def trunc(s: str, n: int = 24) -> str:
    s = str(s)
    return s if len(s) <= n else s[: n - 1] + "…"


# --------------------------------------------------------------------------- #
# SVG charts (single hue for magnitude; validated categorical slots for identity)
# --------------------------------------------------------------------------- #
W = 560


def _col_path(x: float, y: float, w: float, h: float, r: float = 4) -> str:
    """Horizontal bar with a rounded data end (right) and square baseline (left)."""
    r = min(r, h / 2, w)
    return f"M{x},{y}H{x + w - r}Q{x + w},{y} {x + w},{y + r}V{y + h - r}Q{x + w},{y + h} {x + w - r},{y + h}H{x}Z"


def svg_hbars(items: list[tuple[str, float, str]], vmax: float | None = None, label_w: int = 170) -> str:
    row, bar_h = 24, 10
    vmax = vmax or max((v for _, v, _ in items), default=1) or 1
    plot_w = W - label_w - 80
    h = row * len(items) + 4
    parts = [f'<svg viewBox="0 0 {W} {h}" role="img" class="chart">']
    for i, (label, v, txt) in enumerate(items):
        y = i * row + 4
        w = max(plot_w * max(v, 0) / vmax, 1.5)
        parts.append(f'<text x="{label_w - 8}" y="{y + 10}" class="lbl" text-anchor="end">{e(trunc(label))}<title>{e(label)}</title></text>')
        parts.append(f'<path d="{_col_path(label_w, y + 1, w, bar_h)}" class="bar"/>')
        parts.append(f'<text x="{label_w + w + 6}" y="{y + 10}" class="val">{e(txt)}</text>')
    parts.append("</svg>")
    return "".join(parts)


def svg_dots(chart: dict) -> str:
    groups = [g for g in chart["groups"] if g["mean"] is not None]
    if not groups:
        return ""
    vals = [v for g in groups for v in (g["mean"], g["q1"], g["q3"]) if v is not None]
    if chart.get("overall_mean") is not None:
        vals.append(chart["overall_mean"])
    lo, hi = min(vals), max(vals)
    pad = (hi - lo) * 0.06 or 1
    lo, hi = lo - pad, hi + pad
    label_w, val_w = 170, 60
    plot_w = W - label_w - val_w
    pos = lambda v: label_w + (v - lo) / (hi - lo) * plot_w  # noqa: E731
    row = 22
    h = row * len(groups) + 26
    p = [f'<svg viewBox="0 0 {W} {h}" role="img" class="chart">']
    if chart.get("overall_mean") is not None:
        x = pos(chart["overall_mean"])
        p.append(f'<line x1="{x}" x2="{x}" y1="0" y2="{row * len(groups)}" class="ref"/>')
    for i, g in enumerate(groups):
        y = i * row + 11
        p.append(f'<text x="{label_w - 8}" y="{y + 4}" class="lbl" text-anchor="end">{e(trunc(g["group"]))} · {g["n"]}</text>')
        if g["q1"] is not None and g["q3"] is not None:
            p.append(f'<line x1="{pos(g["q1"])}" x2="{max(pos(g["q3"]), pos(g["q1"]) + 1)}" y1="{y}" y2="{y}" class="track"/>')
        p.append(f'<circle cx="{pos(g["mean"])}" cy="{y}" r="5" class="dot"/>')
        p.append(f'<text x="{W - 4}" y="{y + 4}" class="val" text-anchor="end">{num(g["mean"])}</text>')
    yb = row * len(groups) + 16
    p.append(f'<text x="{label_w}" y="{yb}" class="axis">{num(lo)}</text>')
    p.append(f'<text x="{label_w + plot_w}" y="{yb}" class="axis" text-anchor="end">{num(hi)}</text>')
    p.append("</svg>")
    note = (
        f'<p class="note">Dot = average {e(chart["value_column"])}; bar = middle 50% of rows; '
        f'line = overall average ({num(chart.get("overall_mean"))}).</p>'
    )
    return "".join(p) + note


def svg_stacked(chart: dict) -> str:
    series = chart["series"]
    rows = [{"row": "All rows", "n": sum(r["n"] for r in chart["rows"]), "shares": chart["overall"]}] + chart["rows"]
    label_w = 170
    plot_w = W - label_w - 4
    row = 20
    legend = '<div class="legend">' + "".join(
        f'<span><i style="background:var(--cat-{min(i, 7) + 1 if s != "Other" else "other"})"></i>{e(s)}</span>'
        for i, s in enumerate(series)
    ) + "</div>"
    h = row * len(rows) + 4
    p = [f'<svg viewBox="0 0 {W} {h}" role="img" class="chart">']
    for i, r in enumerate(rows):
        y = i * row + 3
        p.append(f'<text x="{label_w - 8}" y="{y + 11}" class="lbl{" strong" if i == 0 else ""}" text-anchor="end">{e(trunc(r["row"]))} · {r["n"]}</text>')
        x = float(label_w)
        shares = [s or 0 for s in r["shares"]]
        visible = [k for k, s in enumerate(shares) if s > 0]
        gap = 2
        usable = plot_w - gap * max(len(visible) - 1, 0)
        for k in visible:
            w = usable * shares[k]
            color = "var(--cat-other)" if series[k] == "Other" else f"var(--cat-{k + 1})"
            p.append(f'<rect x="{x:.1f}" y="{y}" width="{max(w, 0.5):.1f}" height="14" rx="2" style="fill:{color}"><title>{e(r["row"])} · {e(series[k])}: {shares[k]:.0%}</title></rect>')
            x += w + gap
    p.append("</svg>")
    table = "<table class='mini'><tr><th></th>" + "".join(f"<th>{e(s)}</th>" for s in series) + "</tr>" + "".join(
        f"<tr><td>{e(r['row'])}</td>" + "".join(f"<td>{(s or 0):.0%}</td>" for s in r["shares"]) + "</tr>" for r in rows
    ) + "</table>"
    return legend + "".join(p) + f"<details><summary>Show numbers</summary>{table}</details>"


def svg_line(chart: dict) -> str:
    pts = chart["points"]
    if len(pts) < 2:
        return ""
    left, top, pw, ph = 50, 10, W - 70, 150
    xs, ys = [p["x"] for p in pts], [p["y"] for p in pts]
    xlo, xhi = min(xs), max(xs)
    ylo, yhi = min(ys), max(ys)
    ypad = (yhi - ylo) * 0.12 or 1
    ylo, yhi = ylo - ypad, yhi + ypad
    X = lambda v: left + (v - xlo) / ((xhi - xlo) or 1) * pw  # noqa: E731
    Y = lambda v: top + ph - (v - ylo) / ((yhi - ylo) or 1) * ph  # noqa: E731
    poly = " ".join(f"{X(p['x']):.1f},{Y(p['y']):.1f}" for p in pts)
    h = top + ph + 34
    out = [f'<svg viewBox="0 0 {W} {h}" role="img" class="chart">',
           f'<line x1="{left}" x2="{left + pw}" y1="{top + ph}" y2="{top + ph}" class="axisline"/>',
           f'<line x1="{left}" x2="{left}" y1="{top}" y2="{top + ph}" class="axisline"/>',
           f'<text x="{left - 6}" y="{top + 8}" class="axis" text-anchor="end">{num(yhi)}</text>',
           f'<text x="{left - 6}" y="{top + ph}" class="axis" text-anchor="end">{num(ylo)}</text>',
           f'<polyline points="{poly}" class="line"/>']
    for p in pts:
        out.append(f'<circle cx="{X(p["x"]):.1f}" cy="{Y(p["y"]):.1f}" r="4" class="dot"><title>{e(chart["x_column"])} ≈ {num(p["x"])}: average {e(chart["y_column"])} {num(p["y"])} ({p["n"]} rows)</title></circle>')
    out.append(f'<text x="{left}" y="{top + ph + 16}" class="axis">{num(xlo)}</text>')
    out.append(f'<text x="{left + pw}" y="{top + ph + 16}" class="axis" text-anchor="end">{num(xhi)}</text>')
    out.append(f'<text x="{left + pw / 2}" y="{top + ph + 30}" class="axis" text-anchor="middle">{e(chart["x_column"])} →</text>')
    out.append("</svg>")
    return "".join(out) + f'<p class="note">Average {e(chart["y_column"])} in each band of {e(chart["x_column"])}.</p>'


def chart_html(chart: dict | None) -> str:
    if not chart:
        return ""
    t = chart["type"]
    if t == "group_stats":
        return svg_dots(chart)
    if t == "stacked_share":
        return svg_stacked(chart)
    if t == "binned_line":
        return svg_line(chart)
    if t == "strength_bars":
        return svg_hbars([(b["column"], b["value"], f"{b['value']:.2f} · {b['strength']}") for b in chart["bars"]], vmax=1)
    if t == "class_balance":
        return svg_hbars([(c["value"], c["count"], f"{c['count']:,} · {c['pct']:.0f}%") for c in chart["classes"]])
    return ""


def mini_hist(counts: list[int]) -> str:
    if not counts:
        return ""
    w, h = 120, 26
    mx = max(counts) or 1
    bw = w / len(counts)
    bars = "".join(
        f'<rect x="{i * bw + 0.5:.1f}" y="{h - c / mx * h:.1f}" width="{max(bw - 1, 0.5):.1f}" height="{c / mx * h:.1f}" class="bar"/>'
        for i, c in enumerate(counts) if c
    )
    return f'<svg viewBox="0 0 {w} {h}" class="spark" aria-hidden="true">{bars}</svg>'


# --------------------------------------------------------------------------- #
# Sections
# --------------------------------------------------------------------------- #
def _quality(q: dict, mode: str) -> str:
    hints = {
        "completeness": "Share of cells with a value", "validity": "Values in the expected format",
        "consistency": "Same thing written the same way", "uniqueness": "Rows that aren't repeats",
    }
    rows = []
    for k, v in q["dimensions"].items():
        level = "" if v >= 90 else ("warn" if v >= 70 else "crit")
        flag = {"warn": " ▲", "crit": " ●"}.get(level, "")
        hint = f'<div class="hint">{hints[k]}</div>' if mode != "analyst" else ""
        rows.append(
            f'<div class="meter"><div class="mrow"><span>{k.title()}{flag}</span><b>{v:.0f}%</b></div>'
            f'<div class="track"><div class="fill {level}" style="width:{max(v, 1):.0f}%"></div></div>{hint}</div>'
        )
    return (
        f'<div class="card quality"><h2>Data quality</h2><div class="score"><b>{q.get("display", round(q["score"]))}</b> / 100 '
        f'<span>Grade <b>{q["grade"]}</b> · {GRADE_WORDS[q["grade"]]}</span></div>{"".join(rows)}</div>'
    )


def _findings(result) -> str:
    items = list(result.profile["warnings"])
    for name, col in result.profile["columns"].items():
        items += [{**w, "column": name} for w in col["warnings"]]
    order = {"critical": 0, "warning": 1, "info": 2}
    items.sort(key=lambda w: order[w["level"]])
    if not items:
        return ""
    lis = "".join(
        f'<li><span class="lvl {w["level"]}">{LEVEL_ICON[w["level"]]}</span><div><b class="tag">{w["level"].upper()}</b>'
        f'{f" <code>{e(w["column"])}</code>" if w.get("column") else ""}<br>{e(w["message"])}</div></li>'
        for w in items
    )
    return f'<section class="card"><h2>Things to know</h2><ul class="findings">{lis}</ul></section>'


def _insights(result, mode: str) -> str:
    ins = (result.eda.get("insights") or [])[:8]
    if not ins:
        return ""
    cards = []
    for i in ins:
        stat = ""
        s = i.get("stat") or {}
        if mode != "business" and s.get("value") is not None:
            p = s.get("p_value")
            ptxt = "p < 0.001" if p is not None and p < 0.001 else (f"p = {p:.3f}" if p is not None else "")
            stat = f'<p class="stat">{e(s.get("measure", ""))} {s["value"]:.2f} · {e(s.get("strength", ""))} · {ptxt} · n = {s.get("n", "")}</p>'
        cards.append(
            f'<article class="card insight"><span class="badge">{KIND_LABEL.get(i["kind"], e(i["kind"]))}</span>'
            f'<h3>{e(i["title"][mode])}</h3><p>{e(i["body"][mode])}</p>{chart_html(i.get("chart"))}{stat}</article>'
        )
    target = result.eda["target"]["column"]
    sub = f' <small>about {e(target)}</small>' if target else ""
    return f'<section><h2 class="sec">{"What the data says" if mode == "business" else "Insights"}{sub}</h2><div class="grid2">{"".join(cards)}</div></section>'


def _models(ml: dict | None, mode: str, target: str | None) -> str:
    if not ml:
        if target:
            return (f'<section class="card"><h2>Prediction</h2><p class="muted">Target: <b>{e(target)}</b>. '
                    "Train models in the app's Models tab and export again to include results here.</p></section>")
        return ""
    # Business readers see the same plain metric as the summary sentence (accuracy / R²).
    plain = "accuracy" if ml["problem_type"] == "classification" else "r2"
    metrics = ml["metrics"] if mode != "business" else [m for m in ml["metrics"] if m["key"] == plain]
    head = "".join(f"<th>{e(m['label'])}</th>" for m in metrics)

    def fmt(key, v):
        if v is None:
            return "—"
        return num(v) if key.startswith("neg_") else f"{v * 100:.1f}%"

    rows = "".join(
        f'<tr class="{"best" if r["is_best"] else ""}"><td>{e(r["label"])}{" <span class=badge>Best</span>" if r["is_best"] else ""}</td>'
        + "".join(f"<td class='n'>{fmt(m['key'], r['scores'][m['key']]['mean'])}</td>" for m in metrics) + "</tr>"
        for r in ml["leaderboard"]
    )
    imp = [(i["column"], max(i["mean"] or 0, 0), f"{(i['mean'] or 0) * 100:.1f}") for i in ml["best"]["importance"][:10]]
    extra = ""
    if ml["best"].get("confusion"):
        labels, m = ml["best"]["confusion"]["labels"], ml["best"]["confusion"]["matrix"]
        cells = []
        for i, row in enumerate(m):
            tot = sum(row) or 1
            tds = "".join(
                f'<td class="cm" style="background:var(--seq-{min(6, int(c / tot * 7))});color:{"#fff" if c / tot > 0.45 else "var(--ink)"}">{c}</td>'
                if c / tot >= 0.1 else f'<td class="cm empty">{c}</td>'
                for c in row
            )
            cells.append(f"<tr><th>{e(labels[i])}</th>{tds}<td class='n'>{row[i] / tot:.0%}</td></tr>")
        extra = (
            '<div><h3>Where it is right and wrong</h3><table class="cmx"><tr><th>actual ↓ / predicted →</th>'
            + "".join(f"<th>{e(l)}</th>" for l in labels) + "<th>Correct</th></tr>" + "".join(cells) + "</table></div>"
        )
    leak = ""
    best = next(r for r in ml["leaderboard"] if r["is_best"])
    honest = best["scores"][ml["primary_metric"]]["mean"] or 0
    if ml["best"].get("leaky_score") is not None and ml["best"]["leaky_score"] - honest > 0.005 and mode != "business":
        leak = (f'<p class="note">Honest score (duplicates kept together): {honest:.1%}. A naive split would report '
                f'{ml["best"]["leaky_score"]:.1%} — too optimistic because repeated rows land in both training and test.</p>')
    return (
        f'<section class="card"><h2>{"Prediction" if mode == "business" else "Baseline models"} — {e(ml["target"])}</h2>'
        f'<p>{e(ml["summary"][mode])}</p>{leak}'
        f'<table class="tbl"><tr><th>Model</th>{head}</tr>{rows}</table>'
        f'<div class="grid2 flat"><div><h3>What drives the prediction</h3>{svg_hbars(imp, label_w=150)}</div>{extra}</div></section>'
    )


def _cleaning(result, mode: str) -> str:
    applied = [op for op in result.plan if op.enabled and op.kind != "convert_type"]
    conv = [op for op in result.plan if op.enabled and op.kind == "convert_type"]
    skipped = [op for op in result.plan if not op.enabled]
    lis = "".join(f"<li><b>{e(op.title())}</b><br><span class='muted'>{e(op.explain()[mode])}</span></li>" for op in applied)
    sk = "".join(f"<li><b>{e(op.title())}</b><br><span class='muted'>{e(op.reason)}</span></li>" for op in skipped)
    out = f'<section class="card"><h2>How the data was cleaned</h2><ul class="steps">{lis or "<li>No structural fixes were needed.</li>"}</ul>'
    if conv:
        out += f'<p class="muted">Plus {len(conv)} type conversions (numbers, categories, dates).</p>'
    if sk:
        out += f'<h3>Suggestions not applied</h3><ul class="steps">{sk}</ul>'
    return out + "</section>"


def _columns(result, mode: str) -> str:
    rows = []
    for name, c in result.profile["columns"].items():
        kind = "ID" if c["role"] == "identifier" else TYPE_LABEL.get(c["semantic_type"], c["semantic_type"])
        if c.get("histogram") and c["role"] != "identifier":
            detail = f'{mini_hist(c["histogram"]["counts"])} <span class="muted">median {num(c.get("median"))} · range {num(c.get("min"))}–{num(c.get("max"))}</span>'
        elif c.get("top_values"):
            top = c["top_values"][0]
            detail = f'<span class="muted">most common: {e(trunc(top["value"], 30))} ({top["pct"]:.0f}%)</span>'
        else:
            detail = ""
        missing = f"{c['missing']:,} ({c['missing_pct']:.1f}%)" if c["missing"] else "—"
        rows.append(f"<tr><td><b>{e(name)}</b></td><td>{e(kind)}</td><td class='n'>{c['unique']:,}</td><td class='n'>{missing}</td><td>{detail}</td></tr>")
    return (
        '<section class="card"><h2>Columns</h2><div class="scroll"><table class="tbl"><tr><th>Column</th><th>Type</th>'
        f'<th>Unique</th><th>Missing</th><th>Shape</th></tr>{"".join(rows)}</table></div></section>'
    )


# --------------------------------------------------------------------------- #
def build_report(result, mode: str = "business", ml: dict | None = None) -> str:
    meta, p = result.meta, result.profile
    summary = "".join(f"<li>{e(s)}</li>" for s in summary_sentences(result, mode, ml))
    caveats = "".join(f'<li><span class="lvl warning">▲</span><div>{e(c)}</div></li>' for c in result.eda.get("caveats") or [])
    tiles = "".join(
        f'<div class="tile"><span>{k}</span><b>{v}</b></div>'
        for k, v in [
            ("Rows", f"{p['n_rows']:,}"), ("Columns", f"{p['n_columns']:,}"),
            ("Missing values", f"{p['missing_cells']:,}"), ("Duplicate rows", f"{p['duplicate_rows_ignoring_ids']:,}"),
        ]
    )
    body = f"""
<header>
  <p class="eyebrow">Data report · {date.today().isoformat()} · {MODE_LABEL[mode]} view</p>
  <h1>{e(meta.filename)}</h1>
  <p class="muted">{meta.n_rows:,} rows × {meta.n_columns:,} columns · {e(meta.file_type.upper())}</p>
</header>
<div class="grid-top">
  <section class="card"><h2>{"In short" if mode == "business" else "Summary"}</h2><ul class="summary">{summary}</ul>
  {f'<ul class="findings caveats">{caveats}</ul>' if caveats else ""}</section>
  {_quality(result.quality, mode)}
</div>
<div class="tiles">{tiles}</div>
{_insights(result, mode)}
{_models(ml, mode, result.eda["target"]["column"])}
{_findings(result)}
{_cleaning(result, mode)}
{_columns(result, mode)}
<footer>Every number in this report comes from rule-based statistics on the cleaned data — no AI model read the data.
Patterns describe associations, not causes.</footer>"""
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{e(meta.filename)} — data report</title>
<style>{CSS}</style></head><body><main>{body}</main></body></html>"""


CSS = """
:root{color-scheme:light;--bg:#f7f7f5;--surface:#fff;--surface-2:#f0efec;--border:#e4e3df;--ink:#0b0b0b;--ink-2:#52514e;--ink-3:#75746f;
--accent:#2a78d6;--track:#cde2fb;--warning:#fab219;--critical:#d03b3b;
--cat-1:#2a78d6;--cat-2:#eb6834;--cat-3:#1baf7a;--cat-4:#eda100;--cat-5:#e87ba4;--cat-6:#008300;--cat-7:#6250d6;--cat-8:#e34948;--cat-other:#9a9890;
--seq-0:#cde2fb;--seq-1:#9ec5f4;--seq-2:#6da7ec;--seq-3:#3987e5;--seq-4:#256abf;--seq-5:#184f95;--seq-6:#0d366b}
@media (prefers-color-scheme:dark){:root{color-scheme:dark;--bg:#121211;--surface:#1a1a19;--surface-2:#242422;--border:#2f2f2c;--ink:#f0efec;--ink-2:#c3c2b7;--ink-3:#96958c;
--accent:#3987e5;--track:#183a63;--cat-1:#3987e5;--cat-2:#d95926;--cat-3:#199e70;--cat-4:#c98500;--cat-5:#d55181;--cat-6:#0ca30c;--cat-7:#9085e9;--cat-8:#e66767;--cat-other:#6f6e68;
--seq-0:#0d366b;--seq-1:#104281;--seq-2:#184f95;--seq-3:#1c5cab;--seq-4:#2a78d6;--seq-5:#5598e7;--seq-6:#86b6ef}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font:15px/1.55 ui-sans-serif,system-ui,-apple-system,"Segoe UI",Roboto,Arial,sans-serif}
main{max-width:1040px;margin:0 auto;padding:32px 16px 48px}h1{font-size:28px;margin:4px 0;letter-spacing:-.01em;overflow-wrap:anywhere}
h2{font-size:17px;margin:0 0 12px}h2.sec{margin:28px 0 12px}h2 small{font-weight:400;color:var(--ink-3);font-size:14px}h3{font-size:15px;margin:6px 0}
.eyebrow{margin:0;color:var(--ink-3);font-size:13px;text-transform:uppercase;letter-spacing:.06em}.muted{color:var(--ink-2)}
.card{background:var(--surface);border:1px solid var(--border);border-radius:12px;padding:20px;margin:16px 0;break-inside:avoid}
.grid-top{display:grid;grid-template-columns:1fr 300px;gap:16px}.grid-top .card{margin:0}.grid2{display:grid;grid-template-columns:1fr 1fr;gap:16px}
.grid2 .card{margin:0}.grid2.flat{margin-top:12px}@media (max-width:760px){.grid-top,.grid2{grid-template-columns:1fr}}
.summary{margin:0;padding-left:18px}.summary li{margin:4px 0}
.score{font-size:15px;color:var(--ink-3);margin-bottom:12px}.score>b{font-size:40px;color:var(--ink);font-weight:600}.score span{float:right;margin-top:18px;color:var(--ink-2)}
.meter{margin:10px 0}.mrow{display:flex;justify-content:space-between;font-size:14px;color:var(--ink-2)}.mrow b{color:var(--ink)}
.track{height:8px;border-radius:99px;background:var(--track);overflow:hidden}.fill{height:100%;border-radius:99px;background:var(--accent)}
.fill.warn{background:var(--warning)}.fill.crit{background:var(--critical)}.hint{font-size:12px;color:var(--ink-3)}
.tiles{display:grid;grid-template-columns:repeat(4,1fr);gap:12px;margin:16px 0}@media (max-width:640px){.tiles{grid-template-columns:repeat(2,1fr)}}
.tile{background:var(--surface);border:1px solid var(--border);border-radius:12px;padding:12px 16px}.tile span{display:block;color:var(--ink-3);font-size:13px}.tile b{font-size:24px;font-weight:600}
.badge{display:inline-block;background:var(--surface-2);color:var(--ink-2);border-radius:6px;padding:1px 7px;font-size:12px;font-weight:600}
.insight p{color:var(--ink-2);margin:6px 0 12px}.insight .stat{font-size:12px;color:var(--ink-3);border-top:1px solid var(--border);padding-top:8px;margin:10px 0 0}
.chart{width:100%;height:auto;display:block;overflow:visible}.chart .lbl{font-size:12px;fill:var(--ink-2)}.chart .lbl.strong{fill:var(--ink);font-weight:600}
.chart .val{font-size:12px;fill:var(--ink)}.chart .axis{font-size:11px;fill:var(--ink-3)}.chart .bar{fill:var(--accent)}
.chart .dot{fill:var(--accent);stroke:var(--surface);stroke-width:2}.chart .track{stroke:var(--track);stroke-width:6;stroke-linecap:round}
.chart .ref{stroke:var(--ink-3);stroke-width:1}.chart .axisline{stroke:var(--border);stroke-width:1}.chart .line{fill:none;stroke:var(--accent);stroke-width:2;stroke-linejoin:round}
.spark{width:120px;height:26px;vertical-align:middle;margin-right:6px}.spark .bar{fill:var(--accent)}
.note{font-size:12px;color:var(--ink-3);margin:6px 0 0}
.legend{display:flex;flex-wrap:wrap;gap:4px 14px;font-size:12px;color:var(--ink-2);margin-bottom:6px}.legend i{display:inline-block;width:10px;height:10px;border-radius:2px;margin-right:5px;vertical-align:-1px}
details summary{cursor:pointer;font-size:12px;color:var(--ink-3);margin-top:6px}
table{border-collapse:collapse;width:100%;font-size:13px}th{text-align:left;color:var(--ink-3);font-weight:500}td,th{padding:6px 8px;border-bottom:1px solid var(--border)}
.n{text-align:right;font-variant-numeric:tabular-nums}tr.best td{background:color-mix(in srgb,var(--accent) 8%,transparent)}
.mini td,.mini th{padding:3px 6px;text-align:right}.mini td:first-child,.mini th:first-child{text-align:left}
.cmx{width:auto}.cmx td.cm{text-align:center;min-width:56px;border:2px solid var(--surface);border-radius:4px}.cmx td.empty{background:var(--surface-2);color:var(--ink-3)}
.findings{list-style:none;margin:0;padding:0}.findings li{display:flex;gap:10px;padding:8px 0;border-bottom:1px solid var(--border)}.findings li:last-child{border:0}
.caveats{margin-top:12px}.lvl{flex:none;width:18px;text-align:center;font-weight:700}.lvl.critical{color:var(--critical)}.lvl.warning{color:#c98500}.lvl.info{color:var(--accent)}
.tag{font-size:11px;letter-spacing:.06em;color:var(--ink-2)}code{background:var(--surface-2);border-radius:4px;padding:0 4px;font-size:12px}
.steps{margin:0;padding-left:18px}.steps li{margin:8px 0}.scroll{overflow-x:auto}
footer{margin-top:32px;color:var(--ink-3);font-size:12px;text-align:center}
@media print{body{background:#fff}main{padding:0}.card,.tile{border-color:#ddd}details{display:none}@page{margin:14mm}}
"""
