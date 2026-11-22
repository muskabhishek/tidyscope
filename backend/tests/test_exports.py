"""Notebook and HTML report exports."""

import json

import matplotlib
import nbformat
import pandas as pd
import pytest

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from engine import analyze, with_target  # noqa: E402
from engine.ml import train_models  # noqa: E402
from engine.notebook import build_notebook, notebook_json  # noqa: E402
from engine.report import build_report  # noqa: E402


@pytest.fixture(scope="module")
def sleep(sleep_path):
    return analyze(sleep_path)


@pytest.fixture(scope="module")
def ml(sleep):
    return train_models(sleep.clean, sleep.profile, sleep.eda)


def run_notebook(nb) -> dict:
    """Execute every code cell in one namespace (like 'Run all'), without a Jupyter kernel."""
    scope: dict = {}
    plt_show = plt.show
    plt.show = lambda *a, **k: plt.close("all")
    try:
        for i, cell in enumerate(nb.cells):
            if cell.cell_type == "code":
                exec(compile(cell.source, f"<cell {i}>", "exec"), scope)
    finally:
        plt.show = plt_show
    return scope


@pytest.mark.parametrize("mode", ["learn", "analyst", "business"])
def test_notebook_runs_and_reproduces_clean_data(sleep, sleep_path, mode):
    nb = build_notebook(sleep, mode=mode, path=str(sleep_path))
    nbformat.validate(nb)
    scope = run_notebook(nb)
    pd.testing.assert_frame_equal(scope["df"], sleep.clean)


def test_notebook_with_models_reproduces_scores(sleep, ml, sleep_path):
    nb = build_notebook(sleep, mode="analyst", ml=ml, path=str(sleep_path))
    scope = run_notebook(nb)
    best = next(r for r in ml["leaderboard"] if r["is_best"])
    got = scope["results"][best["model"]]["balanced_accuracy"]
    assert got == pytest.approx(best["scores"]["balanced_accuracy"]["mean"], abs=1e-6)
    assert hasattr(scope["final_model"], "predict")


def test_notebook_text_follows_mode(sleep):
    learn = notebook_json(sleep, "learn")
    business = notebook_json(sleep, "business")
    assert "(observations)" in learn and "(observations)" not in business
    assert "Train models in the app" in business  # target set, no models yet
    json.loads(learn)  # valid JSON


def test_notebook_regression_and_no_target(sleep, sleep_path):
    reg = with_target(sleep, "Sleep Duration")
    run_notebook(build_notebook(reg, "learn", path=str(sleep_path)))
    none = with_target(sleep, None)
    assert "No target column was chosen" in notebook_json(none, "learn")


# --------------------------------------------------------------------------- #
def test_report_is_self_contained(sleep, ml):
    html = build_report(sleep, mode="business", ml=ml)
    assert html.startswith("<!doctype html>")
    assert "<script" not in html and "http://" not in html and "https://" not in html.split("<footer")[0]
    assert "sleep_health.csv" in html
    assert "65% of records repeat" in html
    assert html.count("<svg") >= 5
    assert "Logistic regression" in html


def test_report_escapes_user_content(sleep):
    evil = sleep.meta.filename
    sleep.meta.filename = "<script>alert(1)</script>.csv"
    try:
        html = build_report(sleep, mode="analyst")
    finally:
        sleep.meta.filename = evil
    assert "<script>alert(1)" not in html and "&lt;script&gt;" in html


def test_report_modes_differ(sleep):
    learn = build_report(sleep, mode="learn")
    analyst = build_report(sleep, mode="analyst")
    assert "(observations)" in learn and "Quality 83.7" in analyst
    assert "Train models" in learn  # no models yet
