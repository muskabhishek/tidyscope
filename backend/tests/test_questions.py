"""The Overview's 'what this data is about' text and its suggested questions.

Questions are generated from the dataset's own columns and values, then each one is
run through the Ask engine and kept only if it is answered with the intended kind
of answer — so every question shown to the user is guaranteed to work.
"""

import duckdb
import pandas as pd
import pytest

from engine import analyze
from engine.chat import Engine
from engine.describe import describe_dataset, group_themes, guess_entity
from engine.questions import candidate_questions, suggest_questions

from .conftest import MESSY_CSV, SAMPLES


@pytest.fixture(scope="module")
def sleep_result(sleep_path):
    return analyze(sleep_path)


@pytest.fixture(scope="module")
def sleep(sleep_result):
    return Engine(sleep_result)


@pytest.fixture(scope="module")
def retail():
    return Engine(analyze(SAMPLES / "retail_orders_messy.csv"))


# --------------------------------------------------------------------------- #
# Description
def test_entity_and_themes():
    assert guess_entity("loan_data.csv", ["loan_amount", "interest_rate"]) == "loans"
    assert guess_entity("x.csv", ["Person ID", "Age", "Gender"]) == "people"
    themes = dict(group_themes(["Age", "Gender", "Heart Rate", "Blood Pressure", "zzz"]))
    assert "Age" in themes["personal details"]
    assert "Heart Rate" in themes["health"]
    assert themes["other details"] == ["zzz"]


def test_description_mentions_the_essentials(sleep_result):
    d = describe_dataset(sleep_result)
    assert d["entity"] == "people"
    assert set(d["about"]) == {"learn", "analyst", "business"}
    text = d["about"]["business"]
    assert "374" in text and "Sleep Disorder" in text
    # every column is placed in exactly one theme
    cols = [c for t in d["themes"] for c in t["columns"]]
    p = sleep_result.profile
    assert sorted(cols) == sorted(c for c in p["columns"] if p["columns"][c]["role"] != "identifier")


def test_description_is_in_the_analysis_payload(sleep_result):
    assert sleep_result.to_dict()["about"]["about"]["analyst"]


# --------------------------------------------------------------------------- #
# Questions
@pytest.mark.parametrize("which", ["sleep", "retail"])
def test_questions_are_verified_and_answerable(which, request):
    eng: Engine = request.getfixturevalue(which)
    qs = suggest_questions(eng)
    assert 10 <= len(qs) <= 15
    assert len({q["question"] for q in qs}) == len(qs)
    allowed = {q: intents for q, _, intents in candidate_questions(eng)}
    for q in qs:
        a = eng.ask(q["question"])
        assert a["ok"], q["question"]
        assert a["intent"] == q["intent"] in allowed[q["question"]], q["question"]
        assert q["category"] in {"outcome", "compare", "relationship", "explore", "quality"}


def test_questions_work_on_an_unseen_file(tmp_path):
    """Nothing is hard-coded per dataset: a brand-new file still gets working questions."""
    p = tmp_path / "anything.csv"
    p.write_text(MESSY_CSV, encoding="utf-8")
    eng = Engine(analyze(p))
    qs = eng.questions()
    assert qs, "expected at least a few questions"
    for q in qs:
        assert eng.ask(q["question"])["ok"], q["question"]


def test_questions_are_cached(sleep):
    assert sleep.questions() is sleep.questions()
    assert sleep.suggestions() == [q["question"] for q in sleep.questions()[:6]]


# --------------------------------------------------------------------------- #
# The share-per-group answer ("What percentage of each X have Y?")
def test_rate_by_matches_pandas_and_sql(sleep):
    a = sleep.ask("What percentage of each Occupation have Sleep Disorder Insomnia?")
    assert a["intent"] == "rate_by"
    df = sleep.df
    expected = (df["Sleep Disorder"].astype(str).eq("Insomnia").groupby(df["Occupation"].astype(str), observed=True).mean() * 100)
    got = {r[0]: r[1] for r in a["table"]["rows"]}
    for occ, pct in got.items():
        assert pct == pytest.approx(expected[occ], abs=0.01)

    con = duckdb.connect()
    con.register("data", df)
    res = con.execute(a["sql"])
    sql = pd.DataFrame(res.fetchall(), columns=[d[0] for d in res.description])
    for occ, pct in zip(sql["Occupation"], sql["percent"]):
        assert float(pct) == pytest.approx(expected[str(occ)], abs=0.01)
    # highest share first
    assert list(sql["percent"]) == sorted(sql["percent"], reverse=True)
