"""Baseline modelling: leak-free evaluation, reproducible script, edge cases."""

import json

import numpy as np
import pandas as pd
import pytest

from engine import analyze, with_target
from engine.codegen import cleaning_script
from engine.ml import MLError, duplicate_groups, select_features, train_models, training_script


@pytest.fixture(scope="module")
def sleep(sleep_path):
    return analyze(sleep_path)


@pytest.fixture(scope="module")
def sleep_models(sleep):
    return train_models(sleep.clean, sleep.profile, sleep.eda)


def test_leaderboard(sleep_models):
    m = sleep_models
    assert m["problem_type"] == "classification" and m["primary_metric"] == "balanced_accuracy"
    keys = [r["model"] for r in m["leaderboard"]]
    assert keys == ["baseline", "logistic", "random_forest", "gradient_boosting"]
    base = m["leaderboard"][0]
    assert base["scores"]["balanced_accuracy"]["mean"] == pytest.approx(1 / 3, abs=0.01)
    best = next(r for r in m["leaderboard"] if r["is_best"])
    assert not best["is_baseline"]
    assert best["scores"]["balanced_accuracy"]["mean"] > 0.8
    assert len(best["scores"]["accuracy"]["folds"]) == m["evaluation"]["folds"] == 5


def test_duplicates_kept_together(sleep_models):
    ev = sleep_models["evaluation"]
    assert ev["unique_rows"] == 132 and ev["duplicate_rows"] == 242
    assert sleep_models["best"]["leaky_score"] is not None


def test_features_and_exclusions(sleep_models):
    cols = {f["column"] for f in sleep_models["features"]}
    assert "Person ID" not in cols and "Sleep Disorder" not in cols
    assert {"Occupation", "Diastolic BP", "Sleep Duration"} <= cols
    assert {"column": "Person ID", "reason": "identifier"} in sleep_models["excluded"]


def test_importance_and_confusion(sleep_models):
    best = sleep_models["best"]
    assert len(best["importance"]) == len(sleep_models["features"])
    assert best["importance"][0]["mean"] > 0
    cm = np.array(best["confusion"]["matrix"])
    assert cm.sum() == sleep_models["n_rows"] == 374
    assert best["confusion"]["labels"][0] == "None"
    assert {c["label"] for c in best["per_class"]} == {"None", "Sleep Apnea", "Insomnia"}


def test_summary_texts(sleep_models):
    s = sleep_models["summary"]
    assert set(s) == {"learn", "analyst", "business"}
    assert "Sleep Disorder" in s["business"] and "59%" in s["business"]
    assert "242 rows are exact copies" in s["learn"]
    json.dumps(sleep_models)


def test_generated_script_reproduces_scores(sleep, sleep_models, sleep_path):
    code = training_script(cleaning_script(sleep.meta, sleep.plan, path=str(sleep_path)), sleep_models)
    scope: dict = {}
    exec(compile(code, "<train>", "exec"), scope)
    for row in sleep_models["leaderboard"]:
        got = scope["results"][row["model"]]
        for metric, sc in row["scores"].items():
            assert got[metric] == pytest.approx(sc["mean"], abs=1e-6), (row["model"], metric)
    assert hasattr(scope["final_model"], "predict")


def test_regression(sleep):
    reg = with_target(sleep, "Sleep Duration")
    m = train_models(reg.clean, reg.profile, reg.eda)
    assert m["problem_type"] == "regression" and m["primary_metric"] == "r2"
    best = next(r for r in m["leaderboard"] if r["is_best"])
    assert best["scores"]["r2"]["mean"] > 0.5
    assert m["best"]["regression"]["mae"] > 0 and len(m["best"]["regression"]["points"]) >= 3
    assert "confusion" not in m["best"]


def test_requires_target(sleep):
    none = with_target(sleep, None)
    with pytest.raises(MLError, match="Choose a target"):
        train_models(none.clean, none.profile, none.eda)


def test_leaky_feature_excluded():
    rng = np.random.default_rng(0)
    n = 300
    y = rng.choice(["a", "b"], n)
    df = pd.DataFrame({"x": rng.normal(size=n), "copy_of_y": np.where(y == "a", "A", "B"), "label": y})
    profile = {
        "columns": {
            "x": {"role": "feature", "semantic_type": "numeric_continuous"},
            "copy_of_y": {"role": "feature", "semantic_type": "binary"},
            "label": {"role": "feature", "semantic_type": "binary"},
        },
        "n_rows": n,
        "duplicate_rows_ignoring_ids": 0,
    }
    from engine.eda import run_eda

    eda = run_eda(df, profile, target="label")
    spec = select_features(df, profile, eda)
    assert "copy_of_y" not in spec["categorical"]
    assert any(e["column"] == "copy_of_y" and "leakage" in e["reason"] for e in spec["excluded"])


def test_duplicate_groups_identical_rows_share_id():
    X = pd.DataFrame({"a": [1.0, 1.0, 2.0], "b": ["x", "x", "y"]})
    y = pd.Series(["p", "p", "q"], name="t")
    g = duplicate_groups(X, y)
    assert g[0] == g[1] != g[2]
