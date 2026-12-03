"""Dashboard filters: pandas and SQL must keep exactly the same rows, and every panel/answer must use them."""

import duckdb
import pandas as pd
import pytest

from engine import analyze
from engine.chat import Engine
from engine.explore import build_dashboard
from engine.filters import FilterError, apply_filters, filter_options, filtered_sql

from .conftest import SAMPLES


@pytest.fixture(scope="module")
def retail():
    return analyze(SAMPLES / "retail_orders_messy.csv")


@pytest.fixture(scope="module")
def sleep(sleep_path):
    return analyze(sleep_path)


def sql_count(df: pd.DataFrame, applied) -> int:
    con = duckdb.connect()
    con.register("data", df)
    return con.execute(filtered_sql("SELECT COUNT(*) FROM data;", applied)).fetchone()[0]


RETAIL_FILTERS = [
    [{"column": "Region", "values": ["North", "South"]}],
    [{"column": "Returned", "values": ["True"]}],  # boolean column
    [{"column": "Rating", "values": ["4", "5"]}],  # small-number column picked as labels
    [{"column": "Unit Price", "min": 50, "max": 200.5}],
    [{"column": "Units", "min": 3}],
    [{"column": "Order Date", "min": "2025-03-01", "max": "2025-03-31"}],  # whole last day included
    [{"column": "Order Date", "max": "2025-02-15"}, {"column": "Category", "values": ["Electronics"]},
     {"column": "Discount", "max": 10}],
]


@pytest.mark.parametrize("filters", RETAIL_FILTERS)
def test_pandas_and_sql_keep_the_same_rows(retail, filters):
    df = retail.clean
    a = apply_filters(df, filters)
    assert 0 < a.n < len(df)
    assert sql_count(df, a) == a.n
    # the pandas code shown to the user selects the same rows
    assert int(eval(a.code, {"df": df, "pd": pd}).sum()) == a.n


def test_date_range_includes_the_last_day(retail):
    df = retail.clean
    a = apply_filters(df, [{"column": "Order Date", "min": "2025-03-01", "max": "2025-03-31"}])
    d = df["Order Date"]
    assert a.n == int(((d >= "2025-03-01") & (d < "2025-04-01")).sum())


def test_empty_or_blank_filters_do_nothing(retail):
    a = apply_filters(retail.clean, [{"column": "Region", "values": []}, {"column": "Units", "min": None}])
    assert not a.active and a.n == len(retail.clean)


@pytest.mark.parametrize("bad", [
    [{"column": "Nope", "values": ["x"]}],
    [{"column": "Region", "min": 1}],
    [{"column": "Units", "min": "lots"}],
    [{"column": "Order Date", "min": "not a date"}],
])
def test_bad_filters_are_rejected(retail, bad):
    with pytest.raises(FilterError):
        apply_filters(retail.clean, bad)


def test_options_cover_the_filterable_columns(retail):
    opts = {o["column"]: o for o in filter_options(retail.clean, retail.profile)}
    assert "Order ID" not in opts  # identifiers can't be filtered
    assert opts["Region"]["kind"] == "values"
    assert sum(v["count"] for v in opts["Region"]["values"]) == retail.clean["Region"].notna().sum()
    assert opts["Unit Price"]["kind"] == "range" and opts["Unit Price"]["min"] < opts["Unit Price"]["max"]
    assert opts["Order Date"]["kind"] == "dates" and opts["Order Date"]["min"] == "2025-01-01"
    assert [v["value"] for v in opts["Rating"]["values"]] == ["1", "2", "3", "4", "5"]


# --------------------------------------------------------------------------- Ask with filters
def test_filtered_answer_uses_only_matching_rows(sleep):
    eng = Engine(sleep)
    filters = [{"column": "Gender", "values": ["Male"]}, {"column": "Age", "min": 40}]
    a = eng.ask_filtered("How many records have Sleep Disorder Insomnia?", filters)
    df = sleep.clean
    keep = df[(df["Gender"] == "Male") & (df["Age"] >= 40)]
    expected = int((keep["Sleep Disorder"] == "Insomnia").sum())
    assert a["answer"]["business"].startswith(f"{expected} records")
    assert "only rows where Gender is 'Male' and Age" in a["understood"]
    # the SQL shown runs on the filtered rows too
    con = duckdb.connect()
    con.register("data", df)
    assert con.execute(a["sql"]).fetchone()[0] == expected
    # and so does the pandas code
    scope = {"df": df, "pd": pd}
    *setup, last = a["code"].strip().split("\n")
    exec("\n".join(setup), scope)
    assert eval(last, scope) == expected


def test_filtered_profile_based_answers_change(sleep):
    eng = Engine(sleep)
    whole = eng.ask("Most common Occupation")["answer"]["business"]
    nurses_only = eng.ask_filtered("Most common Occupation", [{"column": "Occupation", "values": ["Nurse"]}])
    assert "'Nurse'" in nurses_only["answer"]["business"] and "100%" in nurses_only["answer"]["business"]
    assert whole != nurses_only["answer"]["business"]


def test_no_matching_rows(sleep):
    a = Engine(sleep).ask_filtered("Average Age", [{"column": "Age", "min": 1000}])
    assert not a["ok"] and "No rows match" in a["answer"]["business"]


def test_whole_file_answers_say_so(sleep):
    a = Engine(sleep).ask_filtered("Give me a summary of the data", [{"column": "Gender", "values": ["Male"]}])
    assert "whole file" in a["understood"]


# --------------------------------------------------------------------------- Explore dashboard
def test_dashboard_follows_the_filters(sleep):
    eng = Engine(sleep)
    full = build_dashboard(sleep, [], eng)
    men = build_dashboard(sleep, [{"column": "Gender", "values": ["Male"]}], eng)
    assert full["n"] == 374 and men["n"] == int((sleep.clean["Gender"] == "Male").sum())
    assert men["kpis"][0] == {"label": "Rows", "value": men["n"], "overall": 374, "unit": "rows"}
    target = next(p for p in men["panels"] if p["is_target"])
    assert target["column"] == "Sleep Disorder"
    assert sum(c["count"] for c in target["chart"]["classes"]) == men["n"]
    # every panel's numbers are about the filtered rows
    for p in men["panels"]:
        if p["chart"] and p["chart"]["type"] == "histogram":
            assert sum(p["chart"]["counts"]) == men["n"] - int(sleep.clean.loc[sleep.clean["Gender"] == "Male", p["column"]].isna().sum())
    assert 1 <= len(men["panels"]) <= 8


def test_dashboard_with_dates(retail):
    d = build_dashboard(retail, [{"column": "Order Date", "min": "2025-01-01", "max": "2025-06-30"}], Engine(retail))
    timeline = next(p for p in d["panels"] if p["kind"] == "dates")
    assert [i["label"] for i in timeline["chart"]["items"]] == [f"2025-0{m}" for m in range(1, 7)]
    assert sum(i["value"] for i in timeline["chart"]["items"]) == d["n"]
