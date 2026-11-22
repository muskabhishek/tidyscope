"""EDA statistics, target detection and insight generation."""

import json

import numpy as np
import pandas as pd
import pytest

from engine import analyze, with_target
from engine.eda import AUTO, association, cramers_v, run_eda
from engine.insights import best_lift, fmt


@pytest.fixture(scope="module")
def sleep(sleep_path):
    return analyze(sleep_path)


# --------------------------------------------------------------------------- #
# Measures
# --------------------------------------------------------------------------- #
def test_pearson_perfect_and_independent():
    rng = np.random.default_rng(0)
    x = pd.Series(rng.normal(size=500))
    res = association(x, "numeric", -2 * x + 1, "numeric")
    assert res["measure"] == "pearson" and res["value"] == pytest.approx(1) and res["signed"] == pytest.approx(-1)
    noise = association(x, "numeric", pd.Series(rng.normal(size=500)), "numeric")
    assert noise["value"] < 0.15 and noise["p_value"] > 0.01


def test_cramers_v_identical_vs_independent():
    rng = np.random.default_rng(1)
    a = pd.Series(rng.choice(list("abc"), size=600))
    assert association(a, "categorical", a.copy(), "categorical")["value"] == pytest.approx(1, abs=0.01)
    b = pd.Series(rng.choice(list("xy"), size=600))
    assert association(a, "categorical", b, "categorical")["value"] < 0.1
    assert cramers_v(0, 1, 2, 2) == 0.0


def test_eta_separated_groups():
    g = pd.Series(["lo"] * 50 + ["hi"] * 50)
    v = pd.Series([1.0 + i * 0.01 for i in range(50)] + [10.0 + i * 0.01 for i in range(50)])
    res = association(v, "numeric", g, "categorical")
    assert res["measure"] == "eta" and res["value"] > 0.99 and res["p_value"] < 1e-10


def test_association_needs_enough_rows():
    assert association(pd.Series([1.0, 2.0]), "numeric", pd.Series([2.0, 3.0]), "numeric") is None


# --------------------------------------------------------------------------- #
# Sleep dataset end-to-end
# --------------------------------------------------------------------------- #
def test_target_auto_detected(sleep):
    t = sleep.eda["target"]
    assert t["column"] == "Sleep Disorder" and t["mode"] == "auto"
    assert t["analysis"]["problem_type"] == "classification"
    assert {c["value"] for c in t["analysis"]["classes"]} == {"None", "Sleep Apnea", "Insomnia"}


def test_identifier_excluded(sleep):
    assert sleep.eda["skipped_columns"] == {"Person ID": "identifier"}
    assert "Person ID" not in sleep.eda["associations"]["columns"]


def test_drivers_ranked(sleep):
    drivers = sleep.eda["target"]["analysis"]["drivers"]
    values = [d["value"] for d in drivers]
    assert values == sorted(values, reverse=True)
    assert {d["column"] for d in drivers[:3]} == {"Diastolic BP", "Systolic BP", "Occupation"}


def test_specific_insight_found(sleep):
    texts = [i["body"]["business"] for i in sleep.eda["insights"]]
    assert any("'Salesperson', 91% have Sleep Disorder 'Insomnia'" in t for t in texts)


def test_insights_are_well_formed(sleep):
    insights = sleep.eda["insights"]
    assert 5 <= len(insights) <= 15
    assert [i["score"] for i in insights] == sorted((i["score"] for i in insights), reverse=True)
    assert len({i["id"] for i in insights}) == len(insights)
    for i in insights:
        assert set(i["title"]) == set(i["body"]) == {"learn", "analyst", "business"}
    assert any(i["kind"] == "redundant" and set(i["columns"]) == {"Systolic BP", "Diastolic BP"} for i in insights)


def test_tiny_groups_not_used_as_extremes(sleep):
    # 'Sales Representative' (2 rows) and 'Manager' (1 row) must not be quoted as highest/lowest.
    for i in sleep.eda["insights"]:
        assert "'Sales Representative'" not in i["title"]["business"]
        assert "'Manager'" not in i["title"]["business"]


def test_duplicate_caveat(sleep):
    assert any("65% of rows repeat" in c for c in sleep.eda["caveats"])


def test_change_target(sleep):
    reg = with_target(sleep, "Sleep Duration")
    t = reg.eda["target"]
    assert t["mode"] == "user" and t["analysis"]["problem_type"] == "regression"
    assert t["analysis"]["drivers"][0]["column"] in {"Quality of Sleep", "Stress Level"}

    none = with_target(sleep, None)
    assert none.eda["target"]["column"] is None and none.eda["target"]["analysis"] is None
    assert not any(i["kind"].startswith("target") for i in none.eda["insights"])

    bad = with_target(sleep, "Person ID")
    assert bad.eda["target"]["column"] is None and "identifier" in bad.eda["notes"][0]


def test_json_serialisable(sleep):
    json.dumps(sleep.to_dict())


# --------------------------------------------------------------------------- #
# Helpers & edge cases
# --------------------------------------------------------------------------- #
def test_best_lift_ignores_small_rows():
    chart = {
        "series": ["yes", "no"],
        "overall": [0.2, 0.8],
        "rows": [{"row": "tiny", "n": 3, "shares": [1.0, 0.0]}, {"row": "big", "n": 80, "shares": [0.5, 0.5]}],
    }
    lift = best_lift(chart, total_n=100)
    assert lift["row"] == "big" and lift["cls"] == "yes"


def test_fmt():
    assert fmt(123.999) == "124"
    assert fmt(92.7234) == "92.72"
    assert fmt(4200) == "4,200"
    assert fmt(None) == "—"


def test_no_usable_columns():
    df = pd.DataFrame({"id": [str(i) for i in range(20)]})
    profile = {"columns": {"id": {"role": "identifier", "semantic_type": "identifier"}}, "n_rows": 20,
               "duplicate_rows_ignoring_ids": 0}
    eda = run_eda(df, profile, target=AUTO)
    assert eda["insights"] == [] and eda["target"]["column"] is None
    assert eda["associations"]["columns"] == []


def test_regression_name_hint():
    rng = np.random.default_rng(3)
    df = pd.DataFrame({"area": rng.normal(100, 20, 200), "rooms": rng.integers(1, 6, 200).astype(float)})
    df["price"] = df["area"] * 3 + rng.normal(0, 5, 200)
    profile = {"columns": {c: {"role": "feature", "semantic_type": "numeric_continuous"} for c in df},
               "n_rows": 200, "duplicate_rows_ignoring_ids": 0}
    eda = run_eda(df, profile)
    assert eda["target"]["column"] == "price"
    top = eda["target"]["analysis"]["drivers"][0]
    assert top["column"] == "area" and top["chart"]["type"] == "binned_line"
