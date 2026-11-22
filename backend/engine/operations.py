"""Cleaning operations.

Each operation is a small, serialisable object that knows how to:
  1. apply itself to a DataFrame (returning stats about what changed)
  2. explain itself for the three audiences (learn / analyst / business)
  3. emit the equivalent pandas code (for the exported notebook)

"Undo" is implemented by re-running the plan from the raw data with the
operation disabled, so operations never need an inverse.
"""

from __future__ import annotations

import uuid
from dataclasses import asdict, dataclass, field
from typing import Any, ClassVar

import pandas as pd

TRUTHY = {"true", "yes", "y", "t", "1"}
FALSY = {"false", "no", "n", "f", "0"}


def _q(value: Any) -> str:
    """Python literal for code generation."""
    return repr(value)


@dataclass(kw_only=True)
class Operation:
    kind: ClassVar[str] = "base"
    phase: ClassVar[int] = 0  # execution order bucket

    column: str | None = None
    reason: str = ""
    confidence: str = "high"  # high | medium | low
    enabled: bool = True
    op_id: str = field(default_factory=lambda: uuid.uuid4().hex[:8])

    # -- to implement --------------------------------------------------------
    def apply(self, df: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
        raise NotImplementedError

    def to_code(self) -> str:
        raise NotImplementedError

    def title(self) -> str:
        raise NotImplementedError

    def explain(self) -> dict[str, str]:
        """Text for each audience: learn, analyst, business."""
        raise NotImplementedError

    # -- shared ----------------------------------------------------------------
    def to_dict(self) -> dict:
        d = asdict(self)
        d["kind"] = self.kind
        d["title"] = self.title()
        d["explanation"] = self.explain()
        d["code"] = self.to_code()
        return d

    @staticmethod
    def from_dict(data: dict) -> "Operation":
        cls = OPERATION_REGISTRY[data["kind"]]
        allowed = cls.__dataclass_fields__.keys()
        return cls(**{k: v for k, v in data.items() if k in allowed})


# --------------------------------------------------------------------------- #
@dataclass(kw_only=True)
class StripWhitespace(Operation):
    kind: ClassVar[str] = "strip_whitespace"
    phase: ClassVar[int] = 10

    def apply(self, df):
        before = df[self.column]
        after = before.str.strip()
        changed = int((before != after).sum())
        df[self.column] = after
        return df, {"rows_affected": changed}

    def to_code(self):
        c = _q(self.column)
        return f"df[{c}] = df[{c}].str.strip()"

    def title(self):
        return f"Trim spaces in '{self.column}'"

    def explain(self):
        return {
            "learn": (
                f"Some values in '{self.column}' have invisible spaces at the start or end. "
                "To a computer 'Male' and 'Male ' are different labels, which would split one "
                "group into two. Trimming spaces fixes that."
            ),
            "analyst": f"str.strip() on '{self.column}'.",
            "business": f"Fixed stray spaces in '{self.column}' so identical entries are counted together.",
        }


@dataclass(kw_only=True)
class ReplaceWithMissing(Operation):
    kind: ClassVar[str] = "replace_with_missing"
    phase: ClassVar[int] = 20
    tokens: list[str] = field(default_factory=list)

    def apply(self, df):
        lowered = {t.lower() for t in self.tokens}
        mask = df[self.column].str.lower().isin(lowered)
        df[self.column] = df[self.column].mask(mask)
        return df, {"rows_affected": int(mask.sum())}

    def to_code(self):
        c = _q(self.column)
        toks = _q(sorted({t.lower() for t in self.tokens}))
        return f"df[{c}] = df[{c}].mask(df[{c}].str.lower().isin({toks}))"

    def _shown(self):
        return ", ".join("(blank)" if t == "" else f"'{t}'" for t in self.tokens)

    def title(self):
        return f"Mark {self._shown()} as missing in '{self.column}'"

    def explain(self):
        if not self.enabled:
            return {
                "learn": (
                    f"Not applied: {self.reason} Pandas would normally turn {self._shown()} into a "
                    "missing value automatically — a classic trap. Enable this step only if it really "
                    "means 'not recorded' here."
                ),
                "analyst": f"Kept {self._shown()} as a category. {self.reason}",
                "business": f"Kept {self._shown()} in '{self.column}' as a real answer, not a gap in the data.",
            }
        return {
            "learn": (
                f"In '{self.column}', the entries {self._shown()} are placeholders meaning "
                "'no value recorded'. Marking them as missing (NaN) lets pandas count and handle "
                "them correctly instead of treating them as real text."
            ),
            "analyst": f"{self._shown()} → NaN in '{self.column}'. {self.reason}".strip(),
            "business": f"Recognised {self._shown()} in '{self.column}' as 'not recorded'.",
        }


@dataclass(kw_only=True)
class MergeCategories(Operation):
    kind: ClassVar[str] = "merge_categories"
    phase: ClassVar[int] = 30
    mapping: dict[str, str] = field(default_factory=dict)

    def apply(self, df):
        mask = df[self.column].isin(list(self.mapping))
        df[self.column] = df[self.column].replace(self.mapping)
        return df, {"rows_affected": int(mask.sum())}

    def to_code(self):
        c = _q(self.column)
        return f"df[{c}] = df[{c}].replace({_q(self.mapping)})"

    def _pairs(self):
        return "; ".join(f"'{a}' → '{b}'" for a, b in self.mapping.items())

    def title(self):
        return f"Merge labels in '{self.column}': {self._pairs()}"

    def explain(self):
        return {
            "learn": (
                f"'{self.column}' contains labels that are written differently but mean the same "
                f"thing ({self._pairs()}). If we leave them apart, every count, chart and model "
                f"treats them as separate groups. {self.reason}"
            ),
            "analyst": f"Recode {self._pairs()}. {self.reason}",
            "business": (
                f"Combined duplicate spellings in '{self.column}' ({self._pairs()})."
                if self.enabled
                else f"Possible duplicate labels in '{self.column}' ({self._pairs()}) — left separate; please confirm."
            ),
        }


@dataclass(kw_only=True)
class SplitCompound(Operation):
    kind: ClassVar[str] = "split_compound"
    phase: ClassVar[int] = 40
    separator: str = "/"
    new_columns: list[str] = field(default_factory=list)

    def apply(self, df):
        parts = df[self.column].str.split(self.separator, n=1, expand=True).reindex(columns=[0, 1])
        pos = df.columns.get_loc(self.column)
        for i, name in enumerate(self.new_columns):
            df.insert(pos + 1 + i, name, pd.to_numeric(parts[i].str.strip(), errors="coerce"))
        df = df.drop(columns=[self.column])
        bad = int(df[self.new_columns].isna().any(axis=1).sum())
        return df, {"rows_affected": len(df), "unparsed_rows": bad}

    def to_code(self):
        c = _q(self.column)
        lines = [f"parts = df[{c}].str.split({_q(self.separator)}, n=1, expand=True).reindex(columns=[0, 1])"]
        for i, name in enumerate(self.new_columns):
            lines.append(
                f"df.insert(df.columns.get_loc({c}) + {1 + i}, {_q(name)}, "
                f"pd.to_numeric(parts[{i}].str.strip(), errors='coerce'))"
            )
        lines.append(f"df = df.drop(columns=[{c}])")
        return "\n".join(lines)

    def title(self):
        return f"Split '{self.column}' into {' and '.join(repr(n) for n in self.new_columns)}"

    def explain(self):
        names = " and ".join(f"'{n}'" for n in self.new_columns)
        return {
            "learn": (
                f"'{self.column}' stores two numbers in one text cell (like '126/83'). Text can't be "
                f"averaged, plotted or used by a model, so we split it into two numeric columns, {names}."
            ),
            "analyst": f"Split on '{self.separator}' → {names} (numeric); dropped original.",
            "business": f"Separated '{self.column}' into {names} so each can be analysed.",
        }


@dataclass(kw_only=True)
class ConvertType(Operation):
    kind: ClassVar[str] = "convert_type"
    phase: ClassVar[int] = 50
    to: str = "float"  # float | int | category | datetime | bool | string
    strip_chars: list[str] = field(default_factory=list)

    def apply(self, df):
        s = df[self.column]
        before_missing = int(s.isna().sum())
        if self.to in {"float", "int"}:
            for ch in self.strip_chars:
                s = s.str.replace(ch, "", regex=False)
            s = pd.to_numeric(s.str.strip(), errors="coerce")
            s = s.astype("Int64") if self.to == "int" else s.astype("float64")
        elif self.to == "category":
            s = s.astype("category")
        elif self.to == "datetime":
            s = pd.to_datetime(s, errors="coerce", format="mixed")
        elif self.to == "bool":
            low = s.str.lower()
            s = low.map(lambda v: True if v in TRUTHY else (False if v in FALSY else pd.NA)).astype("boolean")
        elif self.to == "string":
            s = s.astype("string")
        else:
            raise ValueError(f"Unknown target type {self.to!r}")
        df[self.column] = s
        coerced = int(s.isna().sum()) - before_missing
        return df, {"rows_affected": len(df), "coerced_to_missing": max(coerced, 0)}

    def to_code(self):
        c = _q(self.column)
        if self.to in {"float", "int"}:
            expr = f"df[{c}]"
            for ch in self.strip_chars:
                expr += f".str.replace({_q(ch)}, '', regex=False)"
            dtype = "Int64" if self.to == "int" else "float64"
            return f"df[{c}] = pd.to_numeric({expr}.str.strip(), errors='coerce').astype({_q(dtype)})"
        if self.to == "category":
            return f"df[{c}] = df[{c}].astype('category')"
        if self.to == "datetime":
            return f"df[{c}] = pd.to_datetime(df[{c}], errors='coerce', format='mixed')"
        if self.to == "bool":
            return (
                f"df[{c}] = df[{c}].str.lower().map(lambda v: True if v in {_q(sorted(TRUTHY))} "
                f"else (False if v in {_q(sorted(FALSY))} else pd.NA)).astype('boolean')"
            )
        return f"df[{c}] = df[{c}].astype('string')"

    _LABELS = {
        "float": "decimal number", "int": "whole number", "category": "category",
        "datetime": "date/time", "bool": "true/false", "string": "text",
    }

    def title(self):
        return f"Convert '{self.column}' to {self._LABELS.get(self.to, self.to)}"

    def explain(self):
        label = self._LABELS.get(self.to, self.to)
        why = {
            "float": "so we can compute averages, spreads and correlations",
            "int": "so we can compute averages, spreads and correlations",
            "category": "which saves memory and tells every later step these are labels, not free text",
            "datetime": "so we can sort, extract year/month/weekday and plot trends over time",
            "bool": "so yes/no answers are stored consistently",
            "string": "since it is free text",
        }[self.to]
        extra = f" Removed formatting characters {self.strip_chars} first." if self.strip_chars else ""
        return {
            "learn": f"Files store everything as text. We convert '{self.column}' to a {label} {why}.{extra}",
            "analyst": f"'{self.column}' → {self.to}.{extra}",
            "business": f"Recognised '{self.column}' as a {label}.",
        }


@dataclass(kw_only=True)
class DropColumn(Operation):
    kind: ClassVar[str] = "drop_column"
    phase: ClassVar[int] = 60

    def apply(self, df):
        return df.drop(columns=[self.column]), {"rows_affected": len(df)}

    def to_code(self):
        return f"df = df.drop(columns=[{_q(self.column)}])"

    def title(self):
        return f"Drop column '{self.column}'"

    def explain(self):
        return {
            "learn": f"We remove '{self.column}'. {self.reason} A column that never changes carries no information.",
            "analyst": f"Drop '{self.column}': {self.reason}",
            "business": f"Removed '{self.column}' — {self.reason[:1].lower() + self.reason[1:]}",
        }


@dataclass(kw_only=True)
class DropDuplicateRows(Operation):
    kind: ClassVar[str] = "drop_duplicate_rows"
    phase: ClassVar[int] = 70
    ignore_columns: list[str] = field(default_factory=list)

    def _subset(self, df):
        return [c for c in df.columns if c not in self.ignore_columns]

    def apply(self, df):
        before = len(df)
        df = df.drop_duplicates(subset=self._subset(df), ignore_index=True)
        return df, {"rows_affected": before - len(df)}

    def to_code(self):
        if not self.ignore_columns:
            return "df = df.drop_duplicates(ignore_index=True)"
        return (
            f"df = df.drop_duplicates(subset=[c for c in df.columns if c not in {_q(self.ignore_columns)}], "
            "ignore_index=True)"
        )

    def title(self):
        if self.ignore_columns:
            return f"Remove duplicate rows (ignoring {', '.join(self.ignore_columns)})"
        return "Remove duplicate rows"

    def explain(self):
        ign = f" apart from their ID ({', '.join(self.ignore_columns)})" if self.ignore_columns else ""
        return {
            "learn": (
                f"Some rows are exact copies of each other{ign}. Duplicates make some people count "
                "several times, which skews averages, and they leak between train and test sets so a "
                f"model looks better than it really is. {self.reason}"
            ),
            "analyst": f"drop_duplicates{' excluding ' + str(self.ignore_columns) if self.ignore_columns else ''}. {self.reason}",
            "business": (
                f"Removed repeated records{ign}. {self.reason}"
                if self.enabled
                else f"Found repeated records{ign} — kept for now. {self.reason}"
            ),
        }


OPERATION_REGISTRY: dict[str, type[Operation]] = {
    cls.kind: cls
    for cls in (
        StripWhitespace, ReplaceWithMissing, MergeCategories, SplitCompound,
        ConvertType, DropColumn, DropDuplicateRows,
    )
}
