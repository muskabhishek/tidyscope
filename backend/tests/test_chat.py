"""Rule-based chat: parsing, intents, numbers, code and honesty about failures."""

import json

import numpy as np
import pandas as pd
import pytest

from engine import analyze
from engine.chat import Engine, parse


@pytest.fixture(scope="module")
def eng(sleep_path):
    return Engine(analyze(sleep_path))


def ask(eng, q):
    a = eng.ask(q)
    json.dumps(a)  # always serialisable
    return a


def run_code(eng, code):
    """Execute the answer's pandas code against the cleaned data and return the last expression."""
    lines = code.strip().splitlines()
    scope = {"df": eng.df, "pd": pd, "np": np}
    exec("\n".join(lines[:-1]), scope)
    return eval(lines[-1], scope)


# --------------------------------------------------------------------------- #
# Parsing
# --------------------------------------------------------------------------- #
def test_vocabulary_resolves_columns_values_and_plurals(eng):
    p = parse("how many nurses have insomnia", eng.vocab)
    assert p.value_filters == [("Occupation", ["Nurse"]), ("Sleep Disorder", ["Insomnia"])]
    assert p.count
    p = parse("average sleep quality by bmi", eng.vocab)
    assert p.columns == ["Quality of Sleep", "BMI Category"] and p.group == "BMI Category" and p.agg == "mean"


def test_filler_words_not_swallowed(eng):
    p = parse("average heart rate where stress level above 6", eng.vocab)
    assert p.columns == ["Heart Rate", "Stress Level"]
    assert p.numeric_filters == [("Stress Level", ">", 6.0)]


def test_explicit_statistic_beats_ranking_word(eng):
    p = parse("which occupation has the lowest average sleep duration", eng.vocab)
    assert p.agg == "mean" and p.descending is False


def test_typo_tolerance(eng):
    p = parse("avg age by gendr", eng.vocab)
    assert p.group == "Gender" and "Age" in p.columns


# --------------------------------------------------------------------------- #
# Intents & numbers (checked against pandas directly)
# --------------------------------------------------------------------------- #
def test_group_average(eng):
    a = ask(eng, "average sleep duration by occupation")
    assert a["intent"] == "group_aggregate" and a["chart"]["type"] == "group_stats"
    expected = eng.df.groupby("Occupation", observed=True)["Sleep Duration"].mean()
    assert "'Engineer' has the highest average Sleep Duration (7.99)" in a["answer"]["business"]
    assert "Sales Representative" not in a["answer"]["business"]  # only 2 rows: not a headline
    assert any(row[0] == "Sales Representative" for row in a["table"]["rows"])  # …but still in the table
    assert round(expected["Engineer"], 2) == 7.99
    out = run_code(eng, a["code"])
    assert out["mean"].idxmax() == "Engineer"


def test_which_ignores_tiny_groups(eng):
    a = ask(eng, "which occupation has the highest average stress")
    assert a["answer"]["business"].startswith("'Salesperson' has the highest average Stress Level")


def test_conditional_count(eng):
    a = ask(eng, "what percentage of salespersons have insomnia")
    assert "Of the 32 records where Occupation is 'Salesperson', 29 (91%) have Sleep Disorder 'Insomnia'" in a["answer"]["business"]
    hit, share = run_code(eng, a["code"])
    assert hit == 29 and share == pytest.approx(29 / 32)


def test_numeric_filters_and_ranges(eng):
    a = ask(eng, "how many people are older than 50")
    assert a["answer"]["business"].startswith(f"{int((eng.df['Age'] > 50).sum())} records")
    r = ask(eng, "how many have sleep duration between 6 and 7")
    expected = int(((eng.df["Sleep Duration"] >= 6) & (eng.df["Sleep Duration"] <= 7)).sum())
    assert r["answer"]["business"].startswith(f"{expected} records")
    assert run_code(eng, r["code"]) == expected


def test_single_aggregate_with_filters(eng):
    a = ask(eng, "average age of female nurses")
    sub = eng.df[(eng.df["Gender"] == "Female") & (eng.df["Occupation"] == "Nurse")]
    assert f"{sub['Age'].mean():.2f}" in a["answer"]["business"]
    assert run_code(eng, a["code"]) == pytest.approx(sub["Age"].mean())


def test_compare_two_groups(eng):
    a = ask(eng, "compare sleep duration of nurses and engineers")
    assert a["intent"] == "group_aggregate"
    assert [row[0] for row in a["table"]["rows"]] == ["Engineer", "Nurse"]


def test_count_per_group_and_top(eng):
    a = ask(eng, "number of people per bmi category")
    assert a["intent"] == "count_by" and a["chart"]["type"] == "class_balance"
    t = ask(eng, "top 3 occupations by average sleep duration")
    assert len(t["table"]["rows"]) == 3


def test_relationship_drivers_describe(eng):
    rel = ask(eng, "relationship between stress and sleep quality")
    assert rel["intent"] == "relationship" and "lower Quality of Sleep" in rel["answer"]["business"]
    drv = ask(eng, "what affects sleep disorder?")
    assert drv["intent"] == "drivers" and drv["chart"]["type"] == "strength_bars"
    d = ask(eng, "distribution of heart rate")
    assert d["intent"] == "describe" and d["chart"]["type"] == "histogram"


def test_dataset_level_questions(eng):
    assert ask(eng, "any missing values?")["intent"] == "missing"
    dup = ask(eng, "are there duplicates?")
    assert dup["intent"] == "duplicates" and "242" in dup["answer"]["business"]
    assert ask(eng, "give me a summary")["intent"] == "overview"
    assert ask(eng, "show columns")["intent"] == "columns"
    m = ask(eng, "how accurate is the model?")
    assert m["intent"] == "models" and not m["ok"] and "Train models" in m["answer"]["business"]


def test_three_voices(eng):
    a = ask(eng, "average sleep duration by occupation")
    assert len({a["answer"][m] for m in ("learn", "analyst", "business")}) == 3


def test_unknown_is_honest(eng):
    a = ask(eng, "blah foo zzz")
    assert a["intent"] == "unknown" and a["ok"] is False and a["suggestions"]
    assert ask(eng, "")["intent"] == "help"


def test_no_matching_rows(eng):
    a = ask(eng, "how many people are older than 500")
    assert a["answer"]["business"].startswith("0 records")


def test_suggestions_are_answerable(eng):
    for q in eng.suggestions():
        a = ask(eng, q)
        assert a["ok"] and a["intent"] not in {"unknown", "help"}, q
