"""The generated pandas script must reproduce the engine's cleaned data exactly."""

import pandas as pd

from engine import analyze
from engine.codegen import cleaning_script


def _run_script(code: str) -> pd.DataFrame:
    scope: dict = {}
    exec(compile(code, "<generated>", "exec"), scope)
    return scope["df"]


def test_sleep_script_reproduces_clean_data(sleep_path):
    r = analyze(sleep_path)
    df = _run_script(cleaning_script(r.meta, r.plan, path=str(sleep_path)))
    pd.testing.assert_frame_equal(df, r.clean)


def test_messy_script_reproduces_clean_data(messy_bytes, tmp_path):
    path = tmp_path / "messy.csv"
    path.write_bytes(messy_bytes)
    r = analyze(path)
    df = _run_script(cleaning_script(r.meta, r.plan, path=str(path)))
    pd.testing.assert_frame_equal(df, r.clean)


def test_disabled_steps_not_in_script(sleep_path):
    r = analyze(sleep_path)
    code = r.code()
    assert "Software Engineer" not in code  # low-confidence suggestion
    assert "Normal Weight" in code  # applied merge
