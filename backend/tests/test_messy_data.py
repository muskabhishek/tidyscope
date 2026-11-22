"""Messy synthetic data: formats, encodings, tokens, variants, Excel."""

import io

import pandas as pd
import pytest

from engine import analyze
from engine.ingest import IngestError, load_file
from engine.schema import find_category_variants, infer_column


@pytest.fixture
def messy(messy_bytes):
    return analyze(messy_bytes, filename="messy.csv")


def test_encoding_and_delimiter(messy):
    assert messy.meta.delimiter == ";"
    assert messy.meta.encoding == "cp1252"
    assert "café" in messy.raw["Notes"].iloc[0]


def test_empty_column_removed_at_ingest(messy):
    assert "Empty" not in messy.raw.columns
    assert messy.meta.empty_columns_removed == ["Empty"]


def test_row_number_is_identifier(messy):
    assert messy.schema.columns["row"].role == "identifier"


def test_currency_and_percent_parsed(messy):
    assert set(messy.schema.columns["Price"].numeric_strip) == {",", "$"}
    assert messy.clean["Price"].iloc[0] == pytest.approx(1200.50)
    assert messy.clean["Discount"].iloc[2] == 15


def test_missing_tokens_and_invalid_values(messy):
    col = messy.schema.columns["Income"]
    assert set(col.missing_tokens) == {"NA", "?", "N/A"}
    assert col.invalid_values == ["abc"]
    assert messy.clean["Income"].isna().sum() == 4


def test_city_variants(messy):
    city = messy.clean["City"]
    assert set(city.dropna().unique()) == {"New York", "Boston", "Chicago"}


def test_dates_booleans_constants_text(messy):
    sem = {n: c.semantic_type for n, c in messy.schema.columns.items()}
    assert sem["Signup Date"] == "datetime"
    assert sem["Subscribed"] == "boolean"
    assert sem["Notes"] == "text"
    assert pd.api.types.is_datetime64_any_dtype(messy.clean["Signup Date"])
    assert messy.clean["Subscribed"].dtype == "boolean"
    assert "Country" not in messy.clean.columns  # constant column dropped


def test_exact_duplicates_dropped(messy):
    # rows 10 & 11 differ only by row number -> suggestion only; nothing exact
    op = next(o for o in messy.plan if o.kind == "drop_duplicate_rows")
    assert op.ignore_columns == ["row"] and not op.enabled


def test_none_in_numeric_column_is_missing():
    col = infer_column("Score", pd.Series(["1.5", "2.0", "None", "3.25", "4"] * 4))
    assert col.semantic_type == "numeric_continuous"
    assert col.ambiguous_tokens["None"]["decision"] == "missing"


def test_variant_rules():
    v = find_category_variants({"Type 1": 50, "Type 2": 40})
    assert v == []  # different digits => different things
    v = find_category_variants({"Female": 50, "female": 3, "Femal": 2})
    kinds = {x.kind for x in v}
    assert kinds == {"case_whitespace", "typo"}
    v = find_category_variants({"Male": 50, "Female": 40})
    assert v == []


def test_excel_roundtrip(tmp_path):
    df = pd.DataFrame({"id": range(1, 31), "score": [x * 1.5 for x in range(30)], "grp": ["a", "b", "c"] * 10})
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as xw:
        df.to_excel(xw, sheet_name="Data", index=False)
        pd.DataFrame({"x": [1]}).to_excel(xw, sheet_name="Other", index=False)
    r = analyze(buf.getvalue(), filename="book.xlsx")
    assert r.meta.file_type == "excel" and r.meta.sheet_name == "Data"
    assert r.meta.sheet_names == ["Data", "Other"]
    assert r.schema.columns["id"].role == "identifier"
    assert r.clean["score"].iloc[2] == pytest.approx(3.0)


def test_bad_inputs():
    with pytest.raises(IngestError, match="Unsupported"):
        load_file(b"a,b\n1,2", filename="x.json")
    with pytest.raises(IngestError, match="empty"):
        load_file(b"", filename="x.csv")
