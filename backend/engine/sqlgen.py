"""Generate SQL equivalents of analysis questions.

The SQL targets a table called `data` (the uploaded file). It sticks to standard SQL that runs in
DuckDB and PostgreSQL: double-quoted identifiers, CASE instead of FILTER, PERCENTILE_CONT for medians
and quartiles. Every query is tested by executing it in DuckDB against the same data pandas used.

This module is also the foundation for a future large-file mode, where these queries run directly
on files that are too big for memory.
"""

from __future__ import annotations

import pandas as pd

TABLE = "data"

AGG_SQL = {
    "mean": "AVG({x})",
    "median": "PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY {x})",
    "sum": "SUM({x})",
    "max": "MAX({x})",
    "min": "MIN({x})",
    "std": "STDDEV_SAMP({x})",
}
AGG_ALIAS = {"mean": "average", "median": "median", "sum": "total", "max": "highest", "min": "lowest", "std": "std_dev"}


def ident(name: str) -> str:
    """Quoted identifier: "Sleep Duration" (embedded quotes doubled)."""
    return '"' + str(name).replace('"', '""') + '"'


def lit(value) -> str:
    """SQL literal: strings quoted with '' escaping; numbers plain (no thousands separators)."""
    if isinstance(value, bool):
        return "TRUE" if value else "FALSE"
    if isinstance(value, (int, float)):
        if isinstance(value, float) and value.is_integer():
            return str(int(value))
        return repr(value)
    return "'" + str(value).replace("'", "''") + "'"


def agg(func: str, column: str) -> str:
    return AGG_SQL[func].format(x=ident(column))


class Where:
    """Builds WHERE conditions that match the pandas filters exactly, given the DataFrame's dtypes."""

    def __init__(self, df: pd.DataFrame):
        self.df = df

    def _value_cond(self, col: str, values: list[str]) -> str:
        s = self.df[col]
        if pd.api.types.is_bool_dtype(s):
            # pandas compares the text "True"/"False"; SQL compares real booleans
            vals = [v.lower() == "true" for v in values]
            column = ident(col)
        elif pd.api.types.is_numeric_dtype(s):
            # a numeric column used as a category (e.g. 0/1): compare as numbers
            vals = [float(v) if "." in v else int(v) for v in values]
            column = ident(col)
        else:
            vals = values
            column = ident(col)
        if len(vals) == 1:
            return f"{column} = {lit(vals[0])}"
        return f"{column} IN ({', '.join(lit(v) for v in vals)})"

    def conditions(self, value_filters, numeric_filters) -> list[str]:
        out = [self._value_cond(col, vals) for col, vals in value_filters]
        out += [f"{ident(col)} {'=' if op == '==' else op} {lit(float(num))}" for col, op, num in numeric_filters]
        return out

    def clause(self, value_filters, numeric_filters, extra: list[str] | None = None) -> str:
        conds = self.conditions(value_filters, numeric_filters) + (extra or [])
        return ("WHERE " + "\n  AND ".join(conds)) if conds else ""


def lines(*parts: str) -> str:
    """Join non-empty SQL lines and end with a semicolon."""
    return "\n".join(p for p in parts if p).rstrip() + ";"
