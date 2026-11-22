"""End-to-end expectations on the Kaggle Sleep Health & Lifestyle dataset."""

import json

import pandas as pd
import pytest

from engine import analyze, rerun
from engine.cleaner import set_enabled


@pytest.fixture(scope="module")
def result(sleep_path):
    return analyze(sleep_path)


def test_ingest(result):
    assert result.meta.n_rows == 374
    assert result.meta.n_columns == 13
    assert result.meta.delimiter == ","


def test_person_id_is_identifier(result):
    col = result.schema.columns["Person ID"]
    assert col.role == "identifier"
    assert result.profile["identifier_columns"] == ["Person ID"]


def test_none_kept_as_category(result):
    col = result.schema.columns["Sleep Disorder"]
    assert col.ambiguous_tokens["None"]["decision"] == "category"
    assert col.semantic_type == "categorical"
    clean = result.clean["Sleep Disorder"]
    assert clean.isna().sum() == 0
    assert set(clean.cat.categories) == {"None", "Sleep Apnea", "Insomnia"}
    # ...but the user can still flip that decision
    op = next(o for o in result.plan if o.kind == "replace_with_missing" and o.column == "Sleep Disorder")
    assert op.enabled is False


def test_blood_pressure_split(result):
    assert "Blood Pressure" not in result.clean.columns
    assert result.clean["Systolic BP"].iloc[0] == 126
    assert result.clean["Diastolic BP"].iloc[0] == 83
    cols = list(result.clean.columns)
    assert cols.index("Systolic BP") == cols.index("BMI Category") + 1  # stays in place


def test_bmi_categories_merged(result):
    assert set(result.clean["BMI Category"].cat.categories) == {"Normal", "Overweight", "Obese"}
    assert (result.clean["BMI Category"] == "Normal").sum() == 216


def test_occupation_merge_only_suggested(result):
    op = next(o for o in result.plan if o.kind == "merge_categories" and o.column == "Occupation")
    assert op.confidence == "low" and op.enabled is False
    assert "Software Engineer" in set(result.clean["Occupation"])


def test_types(result):
    sem = {n: c.semantic_type for n, c in result.schema.columns.items()}
    assert sem["Gender"] == "binary"
    assert sem["Stress Level"] == "numeric_discrete"
    assert sem["Sleep Duration"] == "numeric_continuous"
    assert pd.api.types.is_float_dtype(result.clean["Sleep Duration"])


def test_duplicates_flagged_not_dropped(result):
    assert result.profile["duplicate_rows"] == 0
    assert result.profile["duplicate_rows_ignoring_ids"] == 242
    assert any(w["code"] == "duplicates" and w["level"] == "critical" for w in result.profile["warnings"])
    assert len(result.clean) == 374
    assert result.quality["dimensions"]["uniqueness"] < 40


def test_undo_by_disabling(result):
    merge = next(o for o in result.plan if o.kind == "merge_categories" and o.column == "BMI Category")
    plan = set_enabled([*result.plan], merge.op_id, False)
    undone = rerun(result, plan)
    assert "Normal Weight" in set(undone.clean["BMI Category"])
    set_enabled(plan, merge.op_id, True)  # restore shared module fixture


def test_result_is_json_serialisable(result):
    json.dumps(result.to_dict())
