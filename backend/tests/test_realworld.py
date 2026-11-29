"""Real-world patterns found in an Indian vehicle-loan file (dd-mm-yy dates, 2-digit birth years,
'1yrs 11mon' durations, graded codes like 'A-Very Low Risk', numeric ID codes). Synthetic rows only."""

import numpy as np
import pandas as pd
import pytest

from engine import analyze
from engine.codegen import cleaning_script
from engine.profiler import quality_score, score_text
from engine.schema import detect_date_format, find_category_variants, infer_column, infer_schema, parse_numeric


def loan_like(n: int = 300) -> pd.DataFrame:
    rng = np.random.default_rng(7)
    days = rng.integers(1, 29, n)
    months = rng.integers(8, 11, n)  # Aug–Oct 2018
    births = rng.integers(55, 100, n)  # 1955–1999 written as 2 digits
    years, mons = rng.integers(0, 12, n), rng.integers(0, 12, n)
    grades = rng.choice(["A-Very Low Risk", "C-Very Low Risk", "M-Very High Risk", "L-Very High Risk"], n)
    return pd.DataFrame({
        "UniqueID": np.arange(100000, 100000 + n),
        "branch_id": rng.choice([67, 2, 34, 5, 78, 11, 9], n),
        "State_ID": rng.choice(range(1, 15), n),
        "Date.of.Birth": [f"{d:02d}-{m:02d}-{b:02d}" for d, m, b in zip(rng.integers(1, 29, n), rng.integers(1, 13, n), births)],
        "DisbursalDate": [f"{d:02d}-{m:02d}-18" for d, m in zip(days, months)],
        "CREDIT.HISTORY.LENGTH": [f"{y}yrs {m}mon" for y, m in zip(years, mons)],
        "SCORE.DESCRIPTION": grades,
        "disbursed_amount": rng.integers(20000, 90000, n),
        "loan_default": rng.choice([0, 1], n, p=[0.78, 0.22]),
    })


@pytest.fixture(scope="module")
def result(tmp_path_factory):
    path = tmp_path_factory.mktemp("rw") / "loan_like.csv"
    loan_like().to_csv(path, index=False)
    return analyze(path), path


# --------------------------------------------------------------------------- dates
def test_day_first_chosen_for_whole_column():
    s = pd.Series(["03-08-18", "26-09-18", "01-08-18", "12-10-18"])
    assert detect_date_format(s)[0] == "%d-%m-%y"
    col = infer_column("DisbursalDate", s)
    assert col.date_format == "%d-%m-%y"


def test_ambiguous_dates_default_day_first_and_say_so():
    col = infer_column("When", pd.Series(["01-02-18", "03-04-18", "05-06-18"] * 5))
    assert col.date_format == "%d-%m-%y"
    assert any("assumed day-first" in e for e in col.evidence)


def test_iso_dates_unchanged():
    assert detect_date_format(pd.Series(["2024-01-05", "2024-12-31"]))[0] == "%Y-%m-%d"


def test_dates_parsed_correctly_end_to_end(result):
    r, _ = result
    raw, clean = r.raw["DisbursalDate"], r.clean["DisbursalDate"]
    assert clean.dt.year.eq(2018).all() and clean.dt.month.between(8, 10).all()
    first = raw.iloc[0]
    d, m, _y = first.split("-")
    assert (clean.iloc[0].day, clean.iloc[0].month) == (int(d), int(m))


def test_two_digit_birth_years_never_in_future(result):
    r, _ = result
    years = r.clean["Date.of.Birth"].dt.year
    assert years.max() <= 1999 and years.min() >= 1955
    assert r.schema.columns["Date.of.Birth"].date_pivot_year is not None


# ------------------------------------------------------------------- durations
def test_durations_become_months(result):
    r, _ = result
    assert r.schema.columns["CREDIT.HISTORY.LENGTH"].semantic_type == "duration"
    raw, clean = r.raw["CREDIT.HISTORY.LENGTH"], r.clean["CREDIT.HISTORY.LENGTH"]
    for text, months in zip(raw.head(20), clean.head(20)):
        y, m = text.replace("yrs", "").replace("mon", "").split()
        assert months == int(y) * 12 + int(m)


def test_duration_in_days():
    col = infer_column("Wait", pd.Series(["3 days", "10 days", "1 week 2 days", "5 d"] * 5))
    assert col.duration == {"unit": "days"}


# -------------------------------------------------------------- label merging
def test_graded_codes_are_not_merged(result):
    r, _ = result
    assert not any(op.kind == "merge_categories" and op.column == "SCORE.DESCRIPTION" for op in r.plan)
    assert set(r.clean["SCORE.DESCRIPTION"].unique()) == {"A-Very Low Risk", "C-Very Low Risk",
                                                           "M-Very High Risk", "L-Very High Risk"}


def test_merge_rules_still_catch_real_typos_but_not_numbers():
    assert {v.kind for v in find_category_variants({"Female": 50, "Femal": 2})} == {"typo"}
    assert find_category_variants({"West": 50, "Wets": 3})[0].kind == "typo"  # swapped letters
    assert find_category_variants({"11yrs 0mon": 5, "1yrs 10mon": 5}) == []  # same digits, different values


# ----------------------------------------------------------------- ID codes
def test_numeric_id_codes_are_categories(result):
    r, _ = result
    for name in ("branch_id", "State_ID"):
        assert r.schema.columns[name].semantic_type == "code"
        assert isinstance(r.clean[name].dtype, pd.CategoricalDtype)
    assert r.schema.columns["UniqueID"].role == "identifier"  # unique codes stay identifiers
    assert r.schema.columns["disbursed_amount"].semantic_type.startswith("numeric")
    assert not any("branch_id" in (p["a"], p["b"]) and p["measure"] == "pearson"
                   for p in r.eda["associations"]["pairs"])


# --------------------------------------------------------------- derived age
def test_age_at_event_is_derived(result):
    r, _ = result
    age = r.clean["Age at DisbursalDate"]
    assert age.between(17, 65).all()
    expected = ((r.clean["DisbursalDate"] - r.clean["Date.of.Birth"]).dt.days / 365.25).round(1)
    pd.testing.assert_series_equal(age, expected, check_names=False)


# --------------------------------------------------------------- reproducible
def test_exported_cleaning_code_reproduces_everything(result):
    r, path = result
    scope: dict = {}
    exec(compile(cleaning_script(r.meta, r.plan, path=str(path)), "<generated>", "exec"), scope)
    pd.testing.assert_frame_equal(scope["df"], r.clean)


# -------------------------------------------------------------- score + speed
def test_score_never_rounds_up_to_perfect():
    assert score_text(99.96) == "100" or score_text(99.9) == "99.9"
    raw = pd.DataFrame({"a": ["1", "2", ""] + ["3"] * 997})
    q = quality_score(raw, infer_schema(raw))
    assert q["score"] < 100 and q["display"] != "100"


def test_plain_numbers_take_fast_path():
    parsed, strip = parse_numeric(pd.Series([str(i) for i in range(5000)]))
    assert strip == [] and parsed.notna().all()
    parsed, strip = parse_numeric(pd.Series(["$1,200.50", "$80.00"] * 10))
    assert set(strip) == {"$", ","} and parsed.iloc[0] == 1200.5
