"""PowerPoint presentation of an analysis — the deck you take to your manager.

Structure (16:9):
  title → executive summary → about the data → data preparation → key findings (one per slide)
  → what drives the target → which model works best → what the model relies on
  → recommended next steps → appendix (method, data dictionary)

Design rules
  * Slide titles are *action titles*: the conclusion, not the topic.
  * Charts are native PowerPoint charts (editable data, restylable), never pictures.
  * Every slide carries speaker notes — a short script of what to say.
  * Recommendations are rule-based, derived from the numbers, and labelled as suggestions.
"""

from __future__ import annotations

import io
from datetime import date

from pptx import Presentation
from pptx.chart.data import CategoryChartData
from pptx.dml.color import RGBColor
from pptx.enum.chart import XL_CHART_TYPE, XL_LABEL_POSITION, XL_LEGEND_POSITION
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.util import Emu, Inches, Pt

from .insights import best_lift, fmt
from .narrative import GRADE_WORDS

# ----------------------------------------------------------------------------- palette
INK = RGBColor(0x0B, 0x0B, 0x0B)
INK2 = RGBColor(0x52, 0x51, 0x4E)
INK3 = RGBColor(0x75, 0x74, 0x6F)
ACCENT = RGBColor(0x2A, 0x78, 0xD6)
ACCENT_LIGHT = RGBColor(0x86, 0xB6, 0xEF)
TRACK = RGBColor(0xCD, 0xE2, 0xFB)
SURFACE2 = RGBColor(0xF0, 0xEF, 0xEC)
BORDER = RGBColor(0xE4, 0xE3, 0xDF)
GRAY = RGBColor(0x9A, 0x98, 0x90)
WHITE = RGBColor(0xFF, 0xFF, 0xFF)
WARNING = RGBColor(0xC9, 0x85, 0x00)
CATEGORICAL = ["2A78D6", "EB6834", "1BAF7A", "EDA100", "E87BA4", "008300", "6250D6", "E34948"]
SEQ = ["CDE2FB", "9EC5F4", "6DA7EC", "3987E5", "256ABF", "184F95", "0D366B"]

W, H = Inches(13.333), Inches(7.5)
MARGIN = Inches(0.6)
CONTENT_W = W - 2 * MARGIN
BODY_TOP = Inches(1.75)
BODY_H = Inches(5.05)

MAX_FINDINGS = 5


# ----------------------------------------------------------------------------- helpers
def _short(text: str, n: int) -> str:
    text = " ".join(str(text).split())
    return text if len(text) <= n else text[: n - 1].rstrip() + "…"


def _first_sentence(text: str) -> str:
    for sep in (". ", "! ", "? "):
        if sep in text:
            return text.split(sep)[0].rstrip(".") + "."
    return text


def _pct(x: float | None, digits: int = 0) -> str:
    return "—" if x is None else f"{x * 100:.{digits}f}%"


class Deck:
    def __init__(self, filename: str):
        self.prs = Presentation()
        self.prs.slide_width, self.prs.slide_height = W, H
        self.blank = self.prs.slide_layouts[6]
        self.filename = filename
        self.n = 0

    # ---------------------------------------------------------------- slides
    def slide(self, title: str, kicker: str | None = None, notes: str = ""):
        s = self.prs.slides.add_slide(self.blank)
        self.n += 1
        # accent bar + kicker + action title
        bar = s.shapes.add_shape(MSO_SHAPE.RECTANGLE, MARGIN, Inches(0.5), Inches(0.08), Inches(0.95))
        _fill(bar, ACCENT)
        if kicker:
            self.text(s, MARGIN + Inches(0.25), Inches(0.38), CONTENT_W - Inches(0.25), Inches(0.35),
                      [(kicker.upper(), 11, True, INK3)])
        size = 26 if len(title) <= 80 else 22 if len(title) <= 120 else 19
        self.text(s, MARGIN + Inches(0.25), Inches(0.66), CONTENT_W - Inches(0.25), Inches(1.0),
                  [(title, size, True, INK)], anchor=MSO_ANCHOR.TOP)
        # footer
        self.text(s, MARGIN, H - Inches(0.45), Inches(8), Inches(0.3),
                  [(f"{self.filename} · prepared with Tidyscope", 9, False, INK3)])
        self.text(s, W - MARGIN - Inches(1), H - Inches(0.45), Inches(1), Inches(0.3),
                  [(str(self.n), 9, False, INK3)], align=PP_ALIGN.RIGHT)
        if notes:
            s.notes_slide.notes_text_frame.text = notes
        return s

    # ------------------------------------------------------------------ text
    def text(self, s, x, y, w, h, paras, align=PP_ALIGN.LEFT, anchor=MSO_ANCHOR.TOP, space_after=0):
        """paras: list of (text, size, bold, color) — one paragraph each."""
        box = s.shapes.add_textbox(x, y, w, h)
        tf = box.text_frame
        tf.word_wrap = True
        tf.vertical_anchor = anchor
        tf.margin_left = tf.margin_right = Inches(0.02)
        tf.margin_top = tf.margin_bottom = Inches(0.02)
        for i, (t, size, bold, color) in enumerate(paras):
            p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
            p.alignment = align
            p.space_after = Pt(space_after)
            run = p.add_run()
            run.text = t
            run.font.size = Pt(size)
            run.font.bold = bold
            run.font.color.rgb = color
        return box

    def bullets(self, s, x, y, w, h, items: list[str], size: int = 16, color=INK2, gap: int = 10):
        return self.text(s, x, y, w, h, [(f"•  {t}", size, False, color) for t in items], space_after=gap)

    def card(self, s, x, y, w, h, fill=SURFACE2):
        shape = s.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, x, y, w, h)
        shape.adjustments[0] = 0.06
        _fill(shape, fill)
        shape.shadow.inherit = False
        return shape

    def stat(self, s, x, y, w, h, label: str, value: str, sub: str = ""):
        self.card(s, x, y, w, h)
        paras = [(label, 12, False, INK3), (value, 28, True, INK)]
        if sub:
            paras.append((sub, 11, False, INK3))
        self.text(s, x + Inches(0.2), y + Inches(0.15), w - Inches(0.4), h - Inches(0.3), paras)

    # ---------------------------------------------------------------- charts
    def hbar(self, s, x, y, w, h, labels, values, *, number_format="0.00", colors=None, vmax=None, series="Value",
             title: str | None = None):
        """Horizontal bars, first item on top; single hue unless `colors` given per bar."""
        data = CategoryChartData()
        data.categories = [_short(l, 34) for l in reversed(labels)]
        data.add_series(series, list(reversed([float(v) for v in values])))
        chart = s.shapes.add_chart(XL_CHART_TYPE.BAR_CLUSTERED, x, y, w, h, data).chart
        _style_chart(chart, title)
        plot = chart.plots[0]
        plot.gap_width = 55
        plot.vary_by_categories = False
        _labels(plot, number_format)
        ser = plot.series[0]
        ser.invert_if_negative = False
        _fill(ser, ACCENT)
        if colors:
            for i, c in enumerate(reversed(colors)):
                _fill(ser.points[i], c)
        va = chart.value_axis
        va.visible = False
        va.has_major_gridlines = False
        va.minimum_scale = 0
        if vmax is not None:
            va.maximum_scale = vmax * 1.14  # head-room so the value label after the longest bar fits
        chart.category_axis.tick_labels.font.size = Pt(12)
        chart.category_axis.format.line.color.rgb = BORDER
        return chart

    def stacked(self, s, x, y, w, h, rows: list[str], series: list[str], shares: list[list[float]]):
        data = CategoryChartData()
        data.categories = [_short(r, 30) for r in reversed(rows)]
        for k, name in enumerate(series):
            data.add_series(name, [float(sh[k] or 0) for sh in reversed(shares)])
        chart = s.shapes.add_chart(XL_CHART_TYPE.BAR_STACKED_100, x, y, w, h, data).chart
        _style_chart(chart)
        plot = chart.plots[0]
        plot.gap_width = 45
        plot.overlap = 100
        for k, ser in enumerate(plot.series):
            _fill(ser, GRAY if series[k] == "Other" else RGBColor.from_string(CATEGORICAL[k % 8]))
        # Labels are set per series (a per-point override would otherwise wipe the plot-level settings),
        # and segments too thin to hold a label get an empty one instead of clutter.
        for k, ser in enumerate(plot.series):
            dl = ser.data_labels
            dl.show_value = True
            dl.number_format, dl.number_format_is_linked = "0%", False
            dl.font.size = Pt(10)
            dl.font.color.rgb = WHITE
            dl.position = XL_LABEL_POSITION.CENTER
            for i, sh in enumerate(reversed(shares)):
                if (sh[k] or 0) < 0.08:
                    ser.points[i].data_label.has_text_frame = True
                    ser.points[i].data_label.text_frame.text = ""
        chart.has_legend = True
        chart.legend.position = XL_LEGEND_POSITION.TOP
        chart.legend.include_in_layout = False
        chart.legend.font.size = Pt(11)
        chart.value_axis.visible = False
        chart.value_axis.has_major_gridlines = False
        chart.category_axis.tick_labels.font.size = Pt(11)
        return chart

    def line(self, s, x, y, w, h, labels, values, series: str, number_format="0.0"):
        data = CategoryChartData()
        data.categories = labels
        data.add_series(series, [float(v) for v in values])
        chart = s.shapes.add_chart(XL_CHART_TYPE.LINE_MARKERS, x, y, w, h, data).chart
        _style_chart(chart)
        ser = chart.plots[0].series[0]
        ser.smooth = False
        ser.format.line.color.rgb = ACCENT
        ser.format.line.width = Pt(2.25)
        ser.marker.size = 8
        ser.marker.format.fill.solid()
        ser.marker.format.fill.fore_color.rgb = ACCENT
        ser.marker.format.line.color.rgb = WHITE
        va = chart.value_axis
        # a line shows change, so the axis fits the data instead of starting at zero
        lo, hi = min(values), max(values)
        pad = (hi - lo) * 0.15 or abs(hi) * 0.1 or 1
        va.minimum_scale, va.maximum_scale = lo - pad, hi + pad
        va.has_major_gridlines = True
        va.major_gridlines.format.line.color.rgb = BORDER
        va.tick_labels.font.size = Pt(11)
        va.tick_labels.number_format, va.tick_labels.number_format_is_linked = number_format, False
        va.format.line.fill.background()
        chart.category_axis.tick_labels.font.size = Pt(11)
        chart.category_axis.format.line.color.rgb = BORDER
        return chart

    def table(self, s, x, y, w, rows: list[list[str]], col_widths: list[float], *, size=12, row_h=0.36,
              highlight_row: int | None = None, cell_fill=None, left_cols=frozenset({0})):
        """rows[0] is the header. cell_fill(r, c) -> RGBColor|None for data cells."""
        shape = s.shapes.add_table(len(rows), len(rows[0]), x, y, w, Inches(row_h * len(rows)))
        tbl = shape.table
        total = sum(col_widths)
        for c, cw in enumerate(col_widths):
            tbl.columns[c].width = Emu(int(w * cw / total))
        for r, row in enumerate(rows):
            tbl.rows[r].height = Inches(row_h)
            for c, value in enumerate(row):
                cell = tbl.cell(r, c)
                cell.margin_left = cell.margin_right = Inches(0.08)
                cell.margin_top = cell.margin_bottom = Inches(0.03)
                cell.vertical_anchor = MSO_ANCHOR.MIDDLE
                fill = SURFACE2 if r == 0 else (cell_fill(r, c) if cell_fill else None)
                if fill is None:
                    fill = RGBColor(0xE8, 0xF1, 0xFC) if highlight_row == r else WHITE
                cell.fill.solid()
                cell.fill.fore_color.rgb = fill
                tf = cell.text_frame
                tf.word_wrap = True
                p = tf.paragraphs[0]
                p.alignment = PP_ALIGN.LEFT if c in left_cols else PP_ALIGN.RIGHT
                run = p.add_run()
                run.text = str(value)
                run.font.size = Pt(size)
                run.font.bold = r == 0 or highlight_row == r
                dark = fill not in (WHITE, SURFACE2, RGBColor(0xE8, 0xF1, 0xFC)) and _is_dark(fill)
                run.font.color.rgb = WHITE if dark else (INK3 if r == 0 else INK)
        return tbl

    def save(self) -> bytes:
        buf = io.BytesIO()
        self.prs.save(buf)
        return buf.getvalue()


def _fill(obj, color: RGBColor | str):
    obj.format.fill.solid() if hasattr(obj, "format") else None
    fmt_ = obj.format if hasattr(obj, "format") else obj
    fmt_.fill.solid()
    fmt_.fill.fore_color.rgb = color if isinstance(color, RGBColor) else RGBColor.from_string(color)
    if hasattr(fmt_, "line"):
        fmt_.line.fill.background()


def _is_dark(c: RGBColor) -> bool:
    r, g, b = c[0], c[1], c[2]
    return (0.299 * r + 0.587 * g + 0.114 * b) < 140


def _style_chart(chart, title: str | None = None):
    chart.has_title = bool(title)
    if title:
        chart.chart_title.text_frame.text = title
        run = chart.chart_title.text_frame.paragraphs[0].runs[0]
        run.font.size, run.font.bold, run.font.color.rgb = Pt(13), True, INK2
    chart.has_legend = False
    chart.font.size = Pt(12)
    chart.font.color.rgb = INK2


def _labels(plot, number_format):
    plot.has_data_labels = True
    dl = plot.data_labels
    dl.number_format, dl.number_format_is_linked = number_format, False
    dl.position = XL_LABEL_POSITION.OUTSIDE_END
    dl.font.size = Pt(12)
    dl.font.color.rgb = INK


# ----------------------------------------------------------------------------- content
def _leaky_columns(ml: dict | None) -> set[str]:
    return {e["column"] for e in (ml or {}).get("excluded", []) if "leakage" in e["reason"]}


def _findings(result, ml: dict | None = None) -> list[dict]:
    """Top insights for the 'key findings' slides (the drivers summary gets its own slide).
    Insights built on a leaky column are dropped: they restate the outcome, not explain it."""
    leaky = _leaky_columns(ml)
    out, per_shape = [], {}
    for i in result.eda.get("insights") or []:
        if i["kind"] in {"target_drivers", "dominant_value"} or set(i["columns"]) & leaky:
            continue
        # variety: at most two findings of the same kind *and* chart shape (e.g. "X differs by target")
        shape = (i["kind"], (i.get("chart") or {}).get("type"))
        if per_shape.get(shape, 0) >= 2:
            continue
        per_shape[shape] = per_shape.get(shape, 0) + 1
        out.append(i)
        if len(out) == MAX_FINDINGS:
            break
    return out


def _score_text(score: float) -> str:
    """84 → '84'; 99.6 → '99.6' (never round a non-perfect score up to 100)."""
    return f"{score:.1f}" if round(score) == 100 and score < 100 else f"{round(score)}"


def _chart_for(deck: Deck, s, chart: dict | None, x, y, w, h) -> str:
    """Draw an insight's chart natively; returns a one-line caption."""
    if not chart:
        return ""
    t = chart["type"]
    if t == "group_stats":
        groups = [g for g in chart["groups"] if g["mean"] is not None][:10]
        deck.hbar(s, x, y, w, h, [f"{g['group']} ({g['n']})" for g in groups], [g["mean"] for g in groups],
                  number_format="0.0#", series=f"Average {chart['value_column']}",
                  title=f"Average {chart['value_column']}")
        return f"Average {chart['value_column']} per {chart['group_column']} (rows in brackets)."
    if t == "stacked_share":
        total = sum(r["n"] for r in chart["rows"])
        rows = [{"row": "All rows", "n": total, "shares": chart["overall"]}] + chart["rows"][:9]
        deck.stacked(s, x, y, w, h, [f"{r['row']} ({r['n']})" for r in rows], chart["series"],
                     [r["shares"] for r in rows])
        return f"Share of each {chart['series_column']} within every {chart['row_column']}."
    if t == "binned_line":
        pts = chart["points"]
        labels = [fmt(p["x"]) if p["x_min"] == p["x_max"] else f"{fmt(p['x_min'])}–{fmt(p['x_max'])}" for p in pts]
        deck.line(s, x, y, w, h, labels, [p["y"] for p in pts], series=f"Average {chart['y_column']}")
        return f"Average {chart['y_column']} across bands of {chart['x_column']}."
    if t == "class_balance":
        cls = chart["classes"][:10]
        deck.hbar(s, x, y, w, h, [c["value"] for c in cls], [c["count"] for c in cls], number_format="#,##0")
        return f"Rows per {chart['column']}."
    if t == "strength_bars":
        bars = chart["bars"][:10]
        deck.hbar(s, x, y, w, h, [b["column"] for b in bars], [b["value"] for b in bars], vmax=1)
        return "Strength of link (0 = none, 1 = perfect)."
    return ""


def recommendations(result, ml: dict | None) -> list[tuple[str, str]]:
    """(action, why) pairs derived from the analysis. Suggestions — to be reviewed by people who know the domain."""
    recs: list[tuple[str, str]] = []
    p = result.profile
    eda = result.eda
    target = eda["target"]["column"]
    insights = eda.get("insights") or []

    # 1. the strongest specific pattern about the target (a concrete group beats an average).
    #    Never build advice on a leaky column — it only "predicts" because it is recorded after the outcome.
    leaky = _leaky_columns(ml)
    drivers = [i for i in insights if i["kind"] == "target_driver" and not (set(i["columns"]) & leaky)]
    for ins in drivers:
        ch = ins.get("chart") or {}
        lift = best_lift(ch, p["n_rows"]) if ch.get("type") == "stacked_share" else None
        if lift:
            recs.append((
                f"Investigate why '{lift['row']}' ({ch['row_column']}) shows so much more '{lift['cls']}'",
                f"{_pct(lift['share'])} of them have {ch['series_column']} '{lift['cls']}' vs {_pct(lift['overall'])} overall.",
            ))
            break
    for ins in drivers:
        ch = ins.get("chart") or {}
        if ch.get("type") == "group_stats":
            recs.append((f"Use {ch['value_column']} as an early warning signal for {target}", ins["body"]["business"]))
            break
        if ch.get("type") == "binned_line":
            recs.append((f"Track {ch['x_column']} — it moves with {target}", ins["body"]["business"]))
            break

    # 2. what the models say
    if ml:
        best = next(r for r in ml["leaderboard"] if r["is_best"])
        base = next(r for r in ml["leaderboard"] if r["is_baseline"])
        prim = ml["primary_metric"]
        gain = (best["scores"][prim]["mean"] or 0) - (base["scores"][prim]["mean"] or 0)
        if gain >= 0.25 and (best["scores"][prim]["mean"] or 0) >= 0.75:
            recs.append((
                f"Pilot the {best['label'].lower()} model to flag likely {target} cases",
                f"It scores {_pct(best['scores'][prim]['mean'])} ({_metric_label(ml)}) vs {_pct(base['scores'][prim]['mean'])} "
                "for guessing, tested on records it had not seen.",
            ))
        elif gain < 0.1:
            recs.append((
                f"Collect more informative data before automating predictions of {target}",
                f"The best model only adds {gain * 100:.0f} points over guessing — the current fields carry a weak signal.",
            ))
        else:
            recs.append((
                f"Use the model to prioritise which cases to review — not to decide {target} automatically",
                f"It beats guessing ({_pct(best['scores'][prim]['mean'])} vs {_pct(base['scores'][prim]['mean'])} "
                f"{_metric_label(ml)}) but still makes many mistakes.",
            ))
        for e in ml["excluded"]:
            if "leakage" in e["reason"]:
                recs.append((f"Never use '{e['column']}' to predict {target}",
                             "It is only known after the outcome, so it would make any model look falsely perfect."))
                break

    # 3. data quality
    dups = p["duplicate_rows_ignoring_ids"]
    if p["n_rows"] and dups / p["n_rows"] > 0.3:
        recs.append(("Check how records are collected",
                     f"{dups / p['n_rows']:.0%} of rows repeat another row — totals and averages may be inflated."))
    worst = max(p["columns"].values(), key=lambda c: c["missing_pct"] or 0, default=None)
    if worst and (worst["missing_pct"] or 0) > 40:
        recs.append((f"Improve data capture for '{worst['name']}'",
                     f"{worst['missing_pct']:.0f}% of its values are missing, so it can't support decisions yet."))
    pending = [op for op in result.plan if not op.enabled]
    if pending:
        recs.append((f"Confirm {len(pending)} open data question{'s' if len(pending) != 1 else ''} with the data owner",
                     "; ".join(_short(op.title(), 60) for op in pending[:2]) + (" and more." if len(pending) > 2 else ".")))
    return recs[:6]


def _metric_label(ml: dict) -> str:
    return next(m["label"] for m in ml["metrics"] if m["key"] == ml["primary_metric"]).lower()


# ----------------------------------------------------------------------------- build
def build_deck(result, mode: str = "business", ml: dict | None = None) -> bytes:
    meta, p, q, eda = result.meta, result.profile, result.quality, result.eda
    target = eda["target"]["column"]
    tinfo = eda["target"]["analysis"]
    deck = Deck(meta.filename)
    insights = eda.get("insights") or []
    findings = _findings(result, ml)
    leaky = _leaky_columns(ml)
    recs = recommendations(result, ml)

    # 1 ── title ---------------------------------------------------------------
    s = deck.prs.slides.add_slide(deck.blank)
    deck.n += 1
    band = s.shapes.add_shape(MSO_SHAPE.RECTANGLE, 0, 0, Inches(0.35), H)
    _fill(band, ACCENT)
    title = f"What drives {target}?" if target else f"What {meta.filename} tells us"
    deck.text(s, Inches(1.1), Inches(2.3), Inches(11), Inches(1.6), [(title, 44, True, INK)], anchor=MSO_ANCHOR.BOTTOM)
    deck.text(s, Inches(1.1), Inches(4.05), Inches(11), Inches(1.2), [
        (f"Findings from {meta.filename} · {meta.n_rows:,} records · {meta.n_columns} fields", 18, False, INK2),
        (date.today().strftime("%d %B %Y"), 14, False, INK3),
    ], space_after=6)
    deck.text(s, Inches(1.1), H - Inches(0.9), Inches(11), Inches(0.4), [
        ("Prepared with Tidyscope · every figure is reproducible from the exported notebook", 11, False, INK3)])
    s.notes_slide.notes_text_frame.text = (
        f"Today I'll walk through what the {meta.filename} data tells us"
        + (f" about {target}" if target else "")
        + ": the key findings, how far we can predict it, and what I suggest we do next."
    )

    # 2 ── executive summary ---------------------------------------------------
    msgs: list[tuple[str, str]] = []
    for ins in findings[:3]:
        msgs.append((ins["title"]["business"], _first_sentence(ins["body"]["business"])))
    if ml:
        best = next(r for r in ml["leaderboard"] if r["is_best"])
        msgs.append((f"{best['label']} is the best predictive model", _first_sentence(ml["summary"]["business"])))
    if eda.get("caveats"):
        msgs.append(("Read the numbers with care", _first_sentence(eda["caveats"][0])))
    s = deck.slide("Executive summary", "In one slide",
                   notes="If you remember one slide, make it this one. " + " ".join(f"{i + 1}. {m[0]}." for i, m in enumerate(msgs)))
    row_h = min(Inches(1.0), int(BODY_H / max(len(msgs), 1)))
    for i, (head, sub) in enumerate(msgs):
        y = BODY_TOP + i * row_h
        num = s.shapes.add_shape(MSO_SHAPE.OVAL, MARGIN, y + Inches(0.05), Inches(0.5), Inches(0.5))
        _fill(num, ACCENT)
        num.text_frame.text = str(i + 1)
        r = num.text_frame.paragraphs[0].runs[0]
        r.font.size, r.font.bold, r.font.color.rgb = Pt(16), True, WHITE
        num.text_frame.paragraphs[0].alignment = PP_ALIGN.CENTER
        deck.text(s, MARGIN + Inches(0.75), y, CONTENT_W - Inches(0.75), row_h - Inches(0.05), [
            (_short(head, 140), 17, True, INK), (_short(sub, 220), 13, False, INK2)], space_after=2)

    # 3 ── about the data ------------------------------------------------------
    s = deck.slide(
        f"We analysed {meta.n_rows:,} records; data quality is {GRADE_WORDS[q['grade']]} ({_score_text(q['score'])}/100)",
        "About the data",
        notes=(f"The file has {meta.n_rows:,} rows and {meta.n_columns} columns. The quality score combines completeness, "
               f"validity, consistency and uniqueness; the weakest area is {min(q['dimensions'], key=q['dimensions'].get)}."),
    )
    tile_w = Inches(2.7)
    tiles = [
        ("Records", f"{p['n_rows']:,}", ""),
        ("Fields", f"{p['n_columns']}", f"{len(p['identifier_columns'])} ID" if p["identifier_columns"] else ""),
        ("Missing values", f"{p['missing_cells']:,}", f"{p['missing_pct']:.1f}% of cells"),
        ("Duplicate rows", f"{p['duplicate_rows_ignoring_ids']:,}",
         f"{p['duplicate_rows_ignoring_ids'] / max(p['n_rows'], 1):.0%} of rows"),
    ]
    for i, (lab, val, sub) in enumerate(tiles):
        col, row = i % 2, i // 2
        deck.stat(s, MARGIN + col * (tile_w + Inches(0.25)), BODY_TOP + row * Inches(1.45), tile_w, Inches(1.25), lab, val, sub)
    dims = q["dimensions"]
    colors = [ACCENT if v >= 90 else WARNING if v >= 70 else RGBColor(0xD0, 0x3B, 0x3B) for v in dims.values()]
    deck.hbar(s, Inches(7.0), BODY_TOP - Inches(0.1), Inches(5.7), Inches(2.9), [k.title() for k in dims],
              [v / 100 for v in dims.values()], number_format="0%", vmax=1, colors=colors, series="Quality")
    caveats = eda.get("caveats") or []
    if caveats:
        y = BODY_TOP + Inches(3.05)
        deck.card(s, MARGIN, y, CONTENT_W, Inches(1.75), fill=RGBColor(0xFF, 0xF6, 0xE0))
        deck.text(s, MARGIN + Inches(0.25), y + Inches(0.15), CONTENT_W - Inches(0.5), Inches(1.5),
                  [("Caveats", 13, True, INK)] + [(f"▲  {_short(c, 230)}", 13, False, INK2) for c in caveats[:2]], space_after=4)

    # 4 ── data preparation ----------------------------------------------------
    applied = [op for op in result.plan if op.enabled and op.kind != "convert_type"]
    conversions = [op for op in result.plan if op.enabled and op.kind == "convert_type"]
    pending = [op for op in result.plan if not op.enabled]
    s = deck.slide(
        f"We fixed {len(applied)} data issue{'s' if len(applied) != 1 else ''} automatically"
        + (f"; {len(pending)} need{'s' if len(pending) == 1 else ''} a decision" if pending else ""),
        "Data preparation",
        notes=("Every change is logged and reversible, and the exact Python code is in the appendix files. "
               + " ".join(op.explain()["business"] for op in applied[:4])),
    )
    half = (CONTENT_W - Inches(0.4)) / 2
    fixed = [_short(op.title(), 75) for op in applied[:7]] or ["No structural fixes were needed."]
    if conversions:
        fixed.append(f"Plus {len(conversions)} columns converted to proper types (numbers, categories, dates).")
    deck.text(s, MARGIN, BODY_TOP, half, Inches(0.4), [("Fixed automatically", 15, True, INK)])
    deck.bullets(s, MARGIN, BODY_TOP + Inches(0.5), half, BODY_H - Inches(0.5), fixed, size=14)
    x2 = MARGIN + half + Inches(0.4)
    deck.text(s, x2, BODY_TOP, half, Inches(0.4), [("Waiting for your decision", 15, True, INK)])
    deck.bullets(s, x2, BODY_TOP + Inches(0.5), half, BODY_H - Inches(0.5),
                 [f"{_short(op.title(), 70)} — {_short(op.reason, 110)}" for op in pending[:5]]
                 or ["Nothing — all changes were safe to apply."], size=13)

    # 5 ── key findings --------------------------------------------------------
    for idx, ins in enumerate(findings, start=1):
        s = deck.slide(ins["title"][mode] if mode != "learn" else ins["title"]["business"],
                       f"Finding {idx} of {len(findings)}", notes=ins["body"]["learn"])
        text_w = Inches(4.3)
        paras = [(ins["body"][mode], 15, False, INK2)]
        stat = ins.get("stat") or {}
        if mode != "business" and stat.get("value") is not None:
            pv = stat.get("p_value")
            ptxt = "p < 0.001" if pv is not None and pv < 0.001 else (f"p = {pv:.3f}" if pv is not None else "")
            paras.append((f"{stat.get('measure', '')} {stat['value']:.2f} · {stat.get('strength', '')} · {ptxt} · n = {stat.get('n', '')}",
                          11, False, INK3))
        deck.text(s, MARGIN, BODY_TOP, text_w, BODY_H, paras, space_after=10)
        cx = MARGIN + text_w + Inches(0.4)
        caption = _chart_for(deck, s, ins.get("chart"), cx, BODY_TOP - Inches(0.1), W - cx - MARGIN, BODY_H - Inches(0.35))
        if caption:
            deck.text(s, cx, BODY_TOP + BODY_H - Inches(0.3), W - cx - MARGIN, Inches(0.3), [(caption, 10, False, INK3)])

    # 6 ── what drives the target ---------------------------------------------
    drivers_all = [d for d in (tinfo or {}).get("drivers", []) if d["column"] not in leaky]
    if tinfo and drivers_all:
        top = [d for d in drivers_all if (d["value"] or 0) >= 0.1][:3]
        names = ", ".join(d["column"] for d in top[:-1]) + (f" and {top[-1]['column']}" if len(top) > 1 else (top[0]["column"] if top else ""))
        s = deck.slide(f"{names} are most closely linked to {target}" if len(top) > 1 else f"What is linked to {target}",
                       "What drives the outcome",
                       notes=("We scored how strongly each field relates to the outcome on a 0 to 1 scale, using the right measure "
                              "for numbers and categories. Strong links are where to look first; they show association, not cause."))
        drivers = drivers_all[:10]
        deck.hbar(s, MARGIN, BODY_TOP - Inches(0.1), Inches(7.6), BODY_H, [d["column"] for d in drivers],
                  [d["value"] for d in drivers], vmax=1,
                  colors=[ACCENT if d["value"] >= 0.3 else ACCENT_LIGHT for d in drivers])
        deck.text(s, Inches(8.6), BODY_TOP + Inches(0.2), W - Inches(8.6) - MARGIN, BODY_H, [
            ("How to read this", 15, True, INK),
            ("Each bar is the strength of the link between a field and "
             f"{target}, from 0 (none) to 1 (perfect).", 14, False, INK2),
            ("0.5 or more is strong, 0.3–0.5 moderate.", 14, False, INK2),
            ("A strong link is a lead to investigate — not proof that one causes the other.", 14, False, INK2),
        ] + ([(f"Left out: {', '.join(sorted(leaky))} — only known after the outcome (leakage).", 12, False, INK3)]
             if leaky else []), space_after=10)

    # 7 ── which model works best ---------------------------------------------
    if ml:
        best = next(r for r in ml["leaderboard"] if r["is_best"])
        base = next(r for r in ml["leaderboard"] if r["is_baseline"])
        prim = ml["primary_metric"]
        plabel = next(m["label"] for m in ml["metrics"] if m["key"] == prim)
        s = deck.slide(
            f"{best['label']} predicts {target} best: {_pct(best['scores'][prim]['mean'])} {plabel.lower()} "
            f"vs {_pct(base['scores'][prim]['mean'])} for guessing",
            "Which model works best",
            notes=ml["summary"]["learn"],
        )
        board = ml["leaderboard"]
        colors = [GRAY if r["is_baseline"] else ACCENT if r["is_best"] else ACCENT_LIGHT for r in board]
        deck.hbar(s, MARGIN, BODY_TOP - Inches(0.1), Inches(6.2), Inches(3.0), [r["label"] for r in board],
                  [max(r["scores"][prim]["mean"] or 0, 0) for r in board], number_format="0.0%", vmax=1,
                  colors=colors, series=plabel)
        metrics = ml["metrics"]
        header = ["Model"] + [m["label"] for m in metrics]
        rows = [header]
        for r in board:
            rows.append([r["label"]] + [
                fmt(r["scores"][m["key"]]["mean"]) if m["key"].startswith("neg_") else _pct(r["scores"][m["key"]]["mean"], 1)
                for m in metrics
            ])
        best_row = next(i for i, r in enumerate(board, start=1) if r["is_best"])
        deck.table(s, Inches(7.1), BODY_TOP, W - Inches(7.1) - MARGIN, rows, [2.6] + [1.2] * len(metrics),
                   size=12, highlight_row=best_row)
        verdict = [(ml["summary"]["business"] if mode == "business" else ml["summary"]["analyst"], 13, False, INK2)]
        leaky = ml["best"].get("leaky_score")
        honest = best["scores"][prim]["mean"] or 0
        if leaky is not None and leaky - honest > 0.005:
            verdict.append((f"Tested honestly: a naive split would have claimed {_pct(leaky, 1)} because duplicate rows "
                            "appeared in both training and test data.", 12, False, INK3))
        ev = ml["evaluation"]
        verdict.append((f"Method: {ev['folds']}-fold cross-validation on {ml['n_rows']:,} rows; identical rows kept in the same fold.",
                        11, False, INK3))
        deck.text(s, MARGIN, BODY_TOP + Inches(3.1), CONTENT_W, Inches(1.9), verdict, space_after=6)

        # 8 ── what the model relies on ---------------------------------------
        imp = [i for i in ml["best"]["importance"] if (i["mean"] or 0) > 0][:8]
        s = deck.slide(f"The model relies most on {', '.join(i['column'] for i in imp[:3])}" if imp else "What the model relies on",
                       f"Inside the {best['label'].lower()}",
                       notes=("Importance shows how much the score drops when a field is scrambled. "
                              "The right-hand side shows where the model is right and where it gets confused."))
        if imp:
            deck.hbar(s, MARGIN, BODY_TOP - Inches(0.1), Inches(6.0), BODY_H - Inches(0.4), [i["column"] for i in imp],
                      [i["mean"] for i in imp], number_format="0.000", series="Importance")
            deck.text(s, MARGIN, BODY_TOP + BODY_H - Inches(0.4), Inches(6.0), Inches(0.3),
                      [(f"Drop in {plabel.lower()} when the field is shuffled.", 10, False, INK3)])
        rx = Inches(7.0)
        if ml["best"].get("confusion"):
            labels, mtx = ml["best"]["confusion"]["labels"][:6], ml["best"]["confusion"]["matrix"][:6]
            rows = [["Actual ↓ / predicted →"] + [_short(l, 14) for l in labels] + ["Correct"]]
            shares = []
            for i, row in enumerate(mtx):
                tot = sum(row[:6]) or 1
                rows.append([_short(labels[i], 18)] + [str(v) for v in row[:6]] + [_pct(row[i] / tot)])
                shares.append([v / tot for v in row[:6]])

            def shade(r, c, shares=shares, n=len(labels)):
                if 1 <= c <= n:
                    sh = shares[r - 1][c - 1]
                    return RGBColor.from_string(SEQ[min(6, int(sh * 7))]) if sh >= 0.1 else None
                return None

            deck.text(s, rx, BODY_TOP - Inches(0.05), W - rx - MARGIN, Inches(0.4),
                      [("Where it is right and wrong", 15, True, INK)])
            deck.table(s, rx, BODY_TOP + Inches(0.45), W - rx - MARGIN, rows, [2.2] + [1.1] * len(labels) + [1.0],
                       size=12, row_h=0.5, cell_fill=shade)
            deck.text(s, rx, BODY_TOP + Inches(0.6) + Inches(0.5 * len(rows)), W - rx - MARGIN, Inches(0.6),
                      [("Rows are the real outcome, columns the prediction (on records the model had not seen). "
                        "The diagonal counts correct predictions.", 11, False, INK3)])
        elif ml["best"].get("regression"):
            reg = ml["best"]["regression"]
            deck.text(s, rx, BODY_TOP - Inches(0.05), W - rx - MARGIN, Inches(0.4),
                      [(f"Predicted vs actual {target}", 15, True, INK)])
            pts = reg["points"]
            deck.line(s, rx, BODY_TOP + Inches(0.4), W - rx - MARGIN, Inches(3.6), [fmt(pt["actual"]) for pt in pts],
                      [pt["predicted"] for pt in pts], series=f"Average prediction")
            deck.text(s, rx, BODY_TOP + Inches(4.1), W - rx - MARGIN, Inches(0.8),
                      [(f"Rows grouped by their real {target} (x-axis); a perfect model would follow the real values. "
                        f"Typical error: {fmt(reg['median_abs_error'])}.", 11, False, INK3)])
    elif target:
        s = deck.slide(f"Next: test how well {target} can be predicted", "Prediction",
                       notes="Models were not trained for this export.")
        deck.text(s, MARGIN, BODY_TOP, CONTENT_W, Inches(1), [
            ("Train models in Tidyscope's Models tab and export again to add the model comparison here.", 16, False, INK2)])

    # 9 ── recommendations -----------------------------------------------------
    if recs:
        s = deck.slide("Recommended next steps", "What we suggest",
                       notes=("These suggestions come straight from the numbers; please sense-check them with the people who know "
                              "the business before acting. " + " ".join(f"{a}: {w}" for a, w in recs)))
        cols = 2 if len(recs) > 3 else 1
        card_w = (CONTENT_W - Inches(0.3) * (cols - 1)) / cols
        rows_n = -(-len(recs) // cols)
        card_h = min(Inches(1.45), int((BODY_H - Inches(0.45) - Inches(0.2) * (rows_n - 1)) / rows_n))
        for i, (action, why) in enumerate(recs):
            col, row = i % cols, i // cols
            x = MARGIN + col * (card_w + Inches(0.3))
            y = BODY_TOP + row * (card_h + Inches(0.2))
            deck.card(s, x, y, card_w, card_h)
            deck.text(s, x + Inches(0.25), y + Inches(0.15), card_w - Inches(0.5), card_h - Inches(0.3), [
                (f"{i + 1}.  {_short(action, 110)}", 15, True, INK), (_short(why, 210), 12, False, INK2)], space_after=4)
        deck.text(s, MARGIN, BODY_TOP + BODY_H - Inches(0.3), CONTENT_W, Inches(0.3), [
            ("Suggestions generated from the data — review them with people who know the domain before acting.", 10, False, INK3)])

    # 10 ── appendix: method ---------------------------------------------------
    s = deck.slide("How this analysis was done", "Appendix",
                   notes="Backup slide for questions about the method.")
    method = [
        "Cleaning: rule-based checks for placeholders, inconsistent labels, combined values, wrong types and duplicates. "
        "Every change is logged, reversible and exported as Python code.",
        "Relationships: one 0–1 strength scale — correlation for two numbers, Cramér's V for two categories, "
        "correlation ratio (η) for a number vs a category — each with a significance test.",
    ]
    if ml:
        method.append(
            f"Models: {', '.join(r['label'] for r in ml['leaderboard'])}, compared with {ml['evaluation']['folds']}-fold "
            "cross-validation. Preprocessing is learned inside each fold, identical rows stay in the same fold, and columns "
            "that predict the target suspiciously well on their own are excluded as leakage."
        )
    method.append("No AI model read the data: every number comes from transparent statistics and can be reproduced from "
                  "the exported Jupyter notebook.")
    deck.bullets(s, MARGIN, BODY_TOP, CONTENT_W, BODY_H, method, size=15, gap=14)

    # 11+ ── appendix: data dictionary ----------------------------------------
    type_label = {"numeric_continuous": "Number", "numeric_discrete": "Scale / count", "binary": "Two values",
                  "categorical": "Category", "boolean": "Yes / no", "datetime": "Date", "text": "Text",
                  "identifier": "ID", "constant": "Constant", "empty": "Empty", "code": "Code / ID",
                  "duration": "Duration"}
    entries = []
    for name, c in p["columns"].items():
        kind = "ID" if c["role"] == "identifier" else type_label.get(c["semantic_type"], c["semantic_type"])
        if c.get("histogram") and c["role"] != "identifier":
            detail = f"median {fmt(c.get('median'))}, range {fmt(c.get('min'))}–{fmt(c.get('max'))}"
        elif c.get("top_values"):
            tv = c["top_values"][0]
            detail = f"most common: {_short(tv['value'], 24)} ({tv['pct']:.0f}%)"
        else:
            detail = ""
        entries.append([_short(name, 30), kind, f"{c['missing_pct']:.1f}%" if c["missing"] else "—", f"{c['unique']:,}", detail])
    per = 14
    for page in range(0, len(entries), per):
        part = entries[page: page + per]
        suffix = f" ({page // per + 1}/{-(-len(entries) // per)})" if len(entries) > per else ""
        s = deck.slide(f"Data dictionary{suffix}", "Appendix", notes="Reference: every field after cleaning.")
        deck.table(s, MARGIN, BODY_TOP - Inches(0.1), CONTENT_W, [["Field", "Type", "Missing", "Unique", "Summary"]] + part,
                   [3, 1.6, 1.1, 1.1, 4.4], size=11, row_h=0.33, left_cols={0, 1, 4})

    return deck.save()
