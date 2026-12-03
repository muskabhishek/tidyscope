"""Dashboard filters, like Superset's native filters, applied to the cleaned data.

A filter is one of:
    {"column": "Region", "values": ["North", "South"]}         # keep these labels
    {"column": "Units", "min": 2, "max": 10}                   # numeric range (either end optional)
    {"column": "Order Date", "min": "2023-01-01", "max": "2023-06-30"}   # date range, whole days

All filters are combined with AND. Each filter becomes, in step:
  * a pandas boolean mask (what the app computes with),
  * a readable pandas expression and a standard-SQL condition (shown to the user, and checked in tests).
Rows with a missing value in a filtered column are left out, in pandas and SQL alike.
"""

from __future__ import annotations

from dataclasses import dataclass
from types import SimpleNamespace

import numpy as np
import pandas as pd

from .profiler import profile_dataset
from .sqlgen import Where, ident, lit

MAX_LABELS = 200  # a category with more labels than this gets no value list (it's an ID or free text)
VALUE_KINDS = {"categorical", "binary", "boolean"}
SMALL_NUMERIC = 12  # numbers with at most this many distinct values can also be picked as labels (ratings 1–5)


class FilterError(ValueError):
    """A filter that doesn't fit the data (unknown column, wrong kind of filter)."""


@dataclass
class Applied:
    mask: pd.Series
    human: str  # "Region is 'North' or 'South' and Units 2–10"
    code: str  # pandas expression for the mask
    sql: list[str]  # SQL conditions, ANDed
    n: int  # rows kept

    @property
    def active(self) -> bool:
        return bool(self.sql)


# --------------------------------------------------------------------------- options
def _kind(s: pd.Series, prof: dict) -> str | None:
    if prof["role"] == "identifier" or prof["semantic_type"] == "text":
        return None
    if pd.api.types.is_datetime64_any_dtype(s):
        return "dates"
    if pd.api.types.is_bool_dtype(s) or prof["semantic_type"] in VALUE_KINDS:
        return "values" if prof["unique"] <= MAX_LABELS else None
    if pd.api.types.is_numeric_dtype(s):
        return "range"
    return "values" if prof["unique"] <= MAX_LABELS else None


def _label(v) -> str:
    """How a value is written in filters — the same text pandas' astype("string") gives."""
    return str(pd.Series([v]).astype("string").iloc[0])


def filter_options(df: pd.DataFrame, profile: dict) -> list[dict]:
    """Every column that can be filtered, with what the filter control needs."""
    out = []
    for col, prof in profile["columns"].items():
        if col not in df.columns:
            continue
        s = df[col]
        kind = _kind(s, prof)
        if kind is None:
            continue
        item: dict = {"column": str(col), "kind": kind, "semantic_type": prof["semantic_type"]}
        present = s.dropna()
        if kind == "values":
            counts = present.astype("string").value_counts()
            item["values"] = [{"value": str(v), "count": int(c)} for v, c in counts.items() if c > 0]
        elif kind == "range":
            x = pd.to_numeric(present, errors="coerce").dropna()
            if x.empty:
                continue
            integer = bool(pd.api.types.is_integer_dtype(s) or np.all(np.mod(x, 1) == 0))
            item.update(min=float(x.min()), max=float(x.max()), integer=integer)
            if x.nunique() <= SMALL_NUMERIC:  # a rating 1–5 is easier to pick from a list
                counts = x.value_counts().sort_index()
                item["values"] = [{"value": _label(s[s == v].iloc[0]), "count": int(c)} for v, c in counts.items()]
        else:
            if present.empty:
                continue
            item.update(min=present.min().date().isoformat(), max=present.max().date().isoformat())
        out.append(item)
    return out


# --------------------------------------------------------------------------- applying
def _num(v) -> float | None:
    if v is None or v == "":
        return None
    try:
        return float(v)
    except (TypeError, ValueError) as exc:
        raise FilterError(f"'{v}' is not a number.") from exc


def _day(v) -> pd.Timestamp | None:
    if v is None or v == "":
        return None
    try:
        return pd.Timestamp(str(v)[:10])
    except (TypeError, ValueError) as exc:
        raise FilterError(f"'{v}' is not a date (use YYYY-MM-DD).") from exc


def _fmt(x: float) -> str:
    return str(int(x)) if float(x).is_integer() else f"{x:g}"


def _q(v) -> str:
    return repr(v)


def apply_filters(df: pd.DataFrame, filters: list[dict] | None) -> Applied:
    mask = pd.Series(True, index=df.index)
    human, code, sql = [], [], []
    where = Where(df)
    for f in filters or []:
        col = f.get("column")
        if col not in df.columns:
            raise FilterError(f"There is no column called '{col}'.")
        s = df[col]
        c = f"df[{_q(col)}]"
        values = f.get("values")
        if values is not None:
            vals = [str(v) for v in values]
            if not vals:
                continue
            mask &= s.astype("string").isin(vals).fillna(False)
            text = (pd.api.types.is_string_dtype(s) or isinstance(s.dtype, pd.CategoricalDtype)) and not pd.api.types.is_bool_dtype(s)
            col_code = c if text else f"{c}.astype(str)"
            if len(vals) == 1:
                human.append(f"{col} is '{vals[0]}'")
                code.append(f"({col_code} == {_q(vals[0])})")
            else:
                human.append(f"{col} is " + " or ".join(f"'{v}'" for v in vals))
                code.append(f"({col_code}.isin({_q(vals)}))")
            sql.append(where._value_cond(col, vals))
            continue

        if pd.api.types.is_datetime64_any_dtype(s):
            lo, hi = _day(f.get("min")), _day(f.get("max"))
            if lo is None and hi is None:
                continue
            if lo is not None:
                mask &= (s >= lo).fillna(False)
                code.append(f"({c} >= {_q(lo.date().isoformat())})")
                sql.append(f"{ident(col)} >= TIMESTAMP {lit(lo.strftime('%Y-%m-%d %H:%M:%S'))}")
            if hi is not None:  # the whole last day counts
                end = hi + pd.Timedelta(days=1)
                mask &= (s < end).fillna(False)
                code.append(f"({c} < {_q(end.date().isoformat())})")
                sql.append(f"{ident(col)} < TIMESTAMP {lit(end.strftime('%Y-%m-%d %H:%M:%S'))}")
            span = (f"{lo.date()} to {hi.date()}" if lo is not None and hi is not None
                    else f"from {lo.date()}" if lo is not None else f"up to {hi.date()}")
            human.append(f"{col} {span}")
            continue

        if not pd.api.types.is_numeric_dtype(s):
            raise FilterError(f"'{col}' is not a number or date column — pick values instead.")
        lo, hi = _num(f.get("min")), _num(f.get("max"))
        if lo is None and hi is None:
            continue
        x = pd.to_numeric(s, errors="coerce").astype("float64")
        if lo is not None:
            mask &= (x >= lo).fillna(False)
            code.append(f"({c} >= {_fmt(lo)})")
            sql.append(f"{ident(col)} >= {lit(lo)}")
        if hi is not None:
            mask &= (x <= hi).fillna(False)
            code.append(f"({c} <= {_fmt(hi)})")
            sql.append(f"{ident(col)} <= {lit(hi)}")
        human.append(f"{col} {_fmt(lo)}–{_fmt(hi)}" if lo is not None and hi is not None
                     else f"{col} ≥ {_fmt(lo)}" if lo is not None else f"{col} ≤ {_fmt(hi)}")

    mask = mask.astype(bool)
    return Applied(mask=mask, human=" and ".join(human), code=" & ".join(code), sql=sql, n=int(mask.sum()))


def filtered_sql(sql: str, applied: Applied) -> str:
    """Run any query on the filtered rows: a CTE named `data` shadows the table (DuckDB and PostgreSQL)."""
    conds = "\n    AND ".join(applied.sql)
    return f"WITH data AS (\n  SELECT * FROM data\n  WHERE {conds}\n)\n{sql}"


def filtered_code(code: str, applied: Applied) -> str:
    return f"# only the rows matching the filters: {applied.human}\ndf = df[{applied.code}]\n\n{code}"


def profile_subset(df: pd.DataFrame, profile: dict) -> dict:
    """Re-profile a subset of rows with the original column types and roles."""
    schema = SimpleNamespace(columns={
        name: SimpleNamespace(role=p["role"], semantic_type=p["semantic_type"]) for name, p in profile["columns"].items()
    })
    return profile_dataset(df, schema)
