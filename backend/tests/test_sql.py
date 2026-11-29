"""Every SQL query shown in chat answers is executed in DuckDB and must match pandas."""

import duckdb
import pandas as pd
import pytest

from engine import analyze
from engine.chat import Engine
from engine.sqlgen import Where, ident, lit

from .conftest import SAMPLES


@pytest.fixture(scope="module")
def eng(sleep_path):
    return Engine(analyze(sleep_path))


@pytest.fixture(scope="module")
def retail():
    return Engine(analyze(SAMPLES / "retail_orders_messy.csv"))


def run(engine: Engine, sql: str):
    con = duckdb.connect()
    con.register("data", engine.df)
    res = con.execute(sql)
    cols = [d[0] for d in res.description]
    return pd.DataFrame(res.fetchall(), columns=cols)


def ask_sql(engine, q):
    a = engine.ask(q)
    assert a["sql"], f"no SQL for: {q}"
    return a, run(engine, a["sql"])


# --------------------------------------------------------------------------- #
def test_quoting():
    assert ident('Sleep "Quality"') == '"Sleep ""Quality"""'
    assert lit("O'Brien") == "'O''Brien'"
    assert lit(50.0) == "50" and lit(6.5) == "6.5" and lit(True) == "TRUE"


def test_group_average_matches_pandas(eng):
    a, out = ask_sql(eng, "average sleep duration by occupation")
    expected = eng.df.groupby("Occupation", observed=True)["Sleep Duration"].mean()
    got = dict(zip(out["Occupation"].astype(str), out.iloc[:, 1]))
    assert set(got) == set(expected.index.astype(str))
    for k, v in got.items():
        assert v == pytest.approx(expected[k])
    assert out.iloc[0, 0] == "Engineer"  # sorted like the answer


def test_which_uses_having(eng):
    a, out = ask_sql(eng, "which occupation has the highest average stress")
    assert "HAVING" in a["sql"] and out.iloc[0, 0] == "Salesperson"


def test_conditional_count(eng):
    _, out = ask_sql(eng, "how many nurses have insomnia?")
    assert out["matching"][0] == 3 and out["group_rows"][0] == 73
    assert out["share"][0] == pytest.approx(3 / 73)


@pytest.mark.parametrize("q,mask", [
    ("how many people are older than 50", lambda d: d["Age"] > 50),
    ("how many have sleep duration between 6 and 7", lambda d: (d["Sleep Duration"] >= 6) & (d["Sleep Duration"] <= 7)),
])
def test_numeric_filters(eng, q, mask):
    _, out = ask_sql(eng, q)
    assert out["rows"][0] == int(mask(eng.df).sum())


@pytest.mark.parametrize("q,func", [
    ("average age of female nurses", lambda d: d[(d.Gender == "Female") & (d.Occupation == "Nurse")]["Age"].mean()),
    ("median age", lambda d: d["Age"].median()),
    ("max daily steps", lambda d: d["Daily Steps"].max()),
    ("average heart rate where stress level above 6", lambda d: d[d["Stress Level"] > 6]["Heart Rate"].mean()),
])
def test_single_aggregates(eng, q, func):
    _, out = ask_sql(eng, q)
    assert float(out.iloc[0, 0]) == pytest.approx(float(func(eng.df)))


def test_counts_per_group_and_top(eng):
    _, out = ask_sql(eng, "number of people per bmi category")
    expected = eng.df["BMI Category"].value_counts()
    assert dict(zip(out.iloc[:, 0].astype(str), out["rows"])) == {str(k): int(v) for k, v in expected.items()}
    a, top = ask_sql(eng, "top 3 occupations by average sleep duration")
    assert len(top) == 3


def test_compare_and_totals(eng):
    _, out = ask_sql(eng, "compare sleep duration of nurses and engineers")
    assert set(out.iloc[:, 0].astype(str)) == {"Nurse", "Engineer"}
    _, tot = ask_sql(eng, "total daily steps by gender")
    expected = eng.df.groupby("Gender", observed=True)["Daily Steps"].sum()
    for g, v in zip(tot.iloc[:, 0].astype(str), tot.iloc[:, 1]):
        assert v == expected[g]


def test_describe_quartiles_match(eng):
    _, out = ask_sql(eng, "distribution of heart rate")
    s = eng.df["Heart Rate"].astype(float)
    assert out["p25"][0] == pytest.approx(s.quantile(0.25))
    assert out["median"][0] == pytest.approx(s.median())
    assert out["std"][0] == pytest.approx(s.std())


def test_relationships(eng):
    a, out = ask_sql(eng, "relationship between stress and sleep quality")
    assert out["correlation"][0] == pytest.approx(eng.df["Stress Level"].astype(float).corr(eng.df["Quality of Sleep"].astype(float)))
    _, ct = ask_sql(eng, "relationship between sleep disorder and bmi category")
    assert ct["rows"].sum() == len(eng.df)
    _, eta = ask_sql(eng, "relationship between age and sleep disorder")
    expected = eng.df.groupby("Sleep Disorder", observed=True)["Age"].mean()
    for g, v in zip(eta.iloc[:, 0].astype(str), eta.iloc[:, 2]):
        assert v == pytest.approx(expected[g])


def test_outliers_missing_duplicates(eng):
    _, out = ask_sql(eng, "outliers in heart rate")
    assert len(out) == eng.profile["columns"]["Heart Rate"]["outliers_iqr"]
    _, miss = ask_sql(eng, "any missing values?")
    assert int(miss.iloc[0].sum()) == 0
    _, dup = ask_sql(eng, "are there duplicates?")
    assert dup["duplicate_rows"][0] == 242


def test_boolean_and_numeric_category_filters(retail):
    w = Where(retail.df)
    con = duckdb.connect()
    con.register("data", retail.df)
    got = con.execute(f"SELECT COUNT(*) FROM data WHERE {w._value_cond('Returned', ['True'])}").fetchone()[0]
    assert got == int(retail.df["Returned"].sum())
    _, out = ask_sql(retail, "average delivery days by region")
    expected = retail.df.groupby("Region", observed=True)["Delivery Days"].mean()
    for g, v in zip(out.iloc[:, 0].astype(str), out.iloc[:, 1]):
        assert v == pytest.approx(expected[g])


def test_every_suggestion_has_runnable_sql(eng, retail):
    for engine in (eng, retail):
        for q in engine.suggestions():
            a = engine.ask(q)
            if a["sql"]:
                run(engine, a["sql"])  # must not raise
