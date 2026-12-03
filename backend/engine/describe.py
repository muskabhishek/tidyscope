"""'What is this data about?' — a plain-language description of any dataset, without a language model.

It works from what the data itself contains:
  * the file name and column names are matched against keyword groups (people, health, money, time,
    place, products, travel…) to name the *themes* and guess what one row is (a person, a loan, a trip…);
  * the target found by EDA, its classes or range, the date span, and the data-quality verdict fill in
    the rest.
Nothing is specific to one dataset, so a brand-new file gets a description built the same way.
"""

from __future__ import annotations

import re

import pandas as pd

from .narrative import GRADE_WORDS

# What one row probably is, guessed from words in the file name and column names (first match wins).
ENTITIES = [
    ("loans", ["loan", "emi", "disburs", "ltv", "credit", "borrower", "default"]),
    ("taxi trips", ["trip", "fare", "pickup", "dropoff", "taxi", "ride"]),
    ("orders", ["order", "invoice", "sku", "quantity", "basket", "purchase"]),
    ("transactions", ["transaction", "txn", "merchant", "upi", "payment_id"]),
    ("patients", ["patient", "diagnos", "symptom", "hospital", "clinical"]),
    ("people", ["person", "employee", "student", "customer", "gender", "age", "occupation", "sleep"]),
    ("properties", ["house", "property", "bedroom", "sqft", "rent", "flat"]),
    ("products", ["product", "item", "brand", "rating", "review"]),
    ("market prices", ["mandi", "commodity", "modal", "arrival", "market"]),
    ("readings", ["sensor", "pm2", "pm10", "aqi", "pollut", "temperature", "humidity"]),
]

# Themes the columns are grouped into (a column can match one theme; first match wins).
THEMES = [
    # first, so "Hours_Studied" isn't "time" and "Extracurricular_Activities" isn't "health"
    ("study and performance", ["exam", "grade", "marks", "gpa", "cgpa", "studied", "study", "school", "teacher",
                               "tutor", "attendance", "homework", "motivation", "peer", "extracurricular",
                               "learning", "scores"]),
    ("personal details", ["age", "gender", "sex", "occupation", "education", "marital", "employment",
                          "birth", "dob", "name", "family", "income"]),
    ("health", ["bmi", "blood", "heart", "sleep", "stress", "disease", "disorder", "steps", "activity",
                "weight", "height", "pressure", "glucose", "cholesterol", "symptom"]),
    ("money", ["amount", "price", "fare", "cost", "salary", "balance", "revenue", "tip", "payment", "loan",
               "emi", "fee", "tax", "discount", "refund", "sanction", "disburs", "instal", "ltv", "value"]),
    ("credit history", ["credit", "acct", "account", "overdue", "delinquent", "inquir", "cns", "cibil", "bureau",
                        "history"]),
    ("time", ["date", "time", "year", "month", "day", "hour", "duration"]),
    ("location", ["city", "state", "country", "region", "pincode", "pin", "zip", "lat", "lon", "address",
                  "branch", "district", "market", "station", "location"]),
    ("products", ["product", "category", "item", "brand", "manufacturer", "supplier", "vendor", "model"]),
    ("identity documents", ["aadhar", "aadhaar", "pan", "voter", "passport", "driving", "mobile", "flag"]),
    ("trip details", ["trip", "passenger", "pickup", "dropoff", "rate"]),
]


def _words(text: str) -> str:
    spaced = re.sub(r"([a-z])([A-Z])", r"\1 \2", str(text))
    return " " + re.sub(r"[^a-z0-9]+", " ", spaced.lower()) + " "


def _match(text: str, keywords: list[str]) -> bool:
    w = _words(text)
    return any(f" {k}" in w for k in keywords)


def _join(items: list[str]) -> str:
    items = [i for i in items if i]
    if len(items) <= 1:
        return "".join(items)
    return ", ".join(items[:-1]) + " and " + items[-1]


def guess_entity(filename: str, columns: list[str]) -> str:
    stem = re.sub(r"\.[a-z0-9]+$", "", filename, flags=re.I)
    for entity, keys in ENTITIES:  # the file name is the strongest hint
        if _match(stem, keys):
            return entity
    for entity, keys in ENTITIES:
        if sum(_match(c, keys) for c in columns) >= 2:
            return entity
    return "records"


def group_themes(columns: list[str]) -> list[tuple[str, list[str]]]:
    groups: dict[str, list[str]] = {}
    for col in columns:
        theme = next((t for t, keys in THEMES if _match(col, keys)), "other details")
        groups.setdefault(theme, []).append(col)
    order = [t for t, _ in THEMES] + ["other details"]
    return sorted(groups.items(), key=lambda kv: (-len(kv[1]) if kv[0] != "other details" else 1, order.index(kv[0])))


def describe_dataset(result) -> dict:
    """{'about': {learn, analyst, business}, 'entity', 'themes': [{name, columns}], 'facts': [...]}"""
    p, q, meta, eda = result.profile, result.quality, result.meta, result.eda
    cols = [c for c in p["columns"] if p["columns"][c]["role"] != "identifier"]
    ids = p["identifier_columns"]
    entity = guess_entity(meta.filename, list(p["columns"]))
    themes = group_themes(cols)

    def theme_phrase(name: str, members: list[str]) -> str:
        shown = ", ".join(members[:3]) + (f" and {len(members) - 3} more" if len(members) > 3 else "")
        return f"{name} ({shown})"

    named = [theme_phrase(n, m) for n, m in themes if n != "other details"][:4]
    other = next((m for n, m in themes if n == "other details"), [])
    covers = _join(named) + (f", plus {len(other)} other column{'s' if len(other) != 1 else ''}" if other and named else "")
    if not named:
        covers = ", ".join(cols[:5]) + (f" and {len(cols) - 5} more" if len(cols) > 5 else "")

    sentences = {m: [] for m in ("learn", "analyst", "business")}
    intro = f"This dataset has {p['n_rows']:,} {entity}, each described by {len(cols)} pieces of information."
    for m in sentences:
        sentences[m].append(intro)
    for m in sentences:
        sentences[m].append(f"It covers {covers}.")
    if ids:
        sentences["learn"].append(f"{_join(ids)} {'is a reference number' if len(ids) == 1 else 'are reference numbers'} "
                                  "for each row, so it isn't analysed.")

    # outcome
    t = eda["target"]["analysis"]
    if t:
        col = t["column"]
        if t["problem_type"] == "classification":
            classes = t["classes"][:4]
            split = ", ".join(f"{c['value']} ({c['pct']:.0f}%)" for c in classes)
            sentences["business"].append(f"The key outcome is {col}: {split}.")
            sentences["analyst"].append(f"Target: {col} (classification, {len(t['classes'])} classes: {split}).")
            sentences["learn"].append(
                f"The column that looks like the outcome to explain or predict is {col}. It takes "
                f"{len(t['classes'])} values: {split}. Predicting it is a classification problem."
            )
        else:
            s = t["summary"]
            rng = f"{_fmt(s['min'])} to {_fmt(s['max'])}, typically around {_fmt(s['median'])}"
            sentences["business"].append(f"The key outcome is {col}, which ranges from {rng}.")
            sentences["analyst"].append(f"Target: {col} (regression; {rng}).")
            sentences["learn"].append(
                f"The column that looks like the outcome to explain or predict is {col}, a number from {rng}. "
                "Predicting a number is a regression problem."
            )

    # time span
    span = _date_span(result.clean, p)
    if span:
        for m in sentences:
            sentences[m].append(span)

    # health verdict
    dups = p["duplicate_rows_ignoring_ids"]
    issues = []
    if p["missing_cells"]:
        issues.append(f"{p['missing_pct']:.1f}% of values are missing")
    if p["n_rows"] and dups / p["n_rows"] > 0.05:
        issues.append(f"{dups / p['n_rows']:.0%} of rows repeat another row")
    pending = sum(1 for op in result.plan if not op.enabled)
    verdict = (f"Data quality is {GRADE_WORDS[q['grade']]} ({q.get('display', round(q['score']))}/100)"
               + (f", but {_join(issues)}" if issues else "") + ".")
    for m in sentences:
        sentences[m].append(verdict)
    if pending:
        sentences["business"].append(f"{pending} cleaning question{'s' if pending != 1 else ''} need your decision.")
        sentences["learn"].append(f"{pending} cleaning step{'s' if pending != 1 else ''} were left for you to decide "
                                  "(see Data → Health & fixes).")

    return {
        "about": {m: " ".join(s) for m, s in sentences.items()},
        "entity": entity,
        "themes": [{"name": n, "columns": m} for n, m in themes],
    }


def _fmt(v) -> str:
    if v is None:
        return "—"
    v = float(v)
    if abs(v) >= 1000:
        return f"{v:,.0f}"
    return f"{v:.2f}".rstrip("0").rstrip(".") if v != int(v) else str(int(v))


def _date_span(df: pd.DataFrame, profile: dict) -> str | None:
    dates = [c for c in df.columns if pd.api.types.is_datetime64_any_dtype(df[c])]
    if not dates:
        return None
    # prefer an "event" date over a birth date for the span
    col = next((c for c in dates if not re.search(r"birth|dob", c, re.I)), dates[0])
    s = df[col].dropna()
    if s.empty:
        return None
    lo, hi = s.min(), s.max()
    return f"The records run from {lo:%d %b %Y} to {hi:%d %b %Y} (by {col})."
