"""Build a cleaning plan from the inferred schema and apply it.

The plan is an ordered list of operations. Safe fixes are enabled by default;
risky ones are included as *suggestions* (enabled=False) so the user can opt in.
"""

from __future__ import annotations

import hashlib
import re
import json
from dataclasses import asdict, dataclass, field

import pandas as pd

from .operations import (
    ConvertDuration,
    ConvertType,
    DeriveAge,
    DropColumn,
    DropDuplicateRows,
    MergeCategories,
    Operation,
    ReplaceWithMissing,
    SplitCompound,
    StripWhitespace,
)
from .schema import DatasetSchema

AUTO_MERGE_CONFIDENCE = {"high", "medium"}


@dataclass
class LogEntry:
    op_id: str
    title: str
    status: str  # applied | skipped | error
    stats: dict = field(default_factory=dict)
    error: str | None = None

    def to_dict(self) -> dict:
        return self.__dict__.copy()


@dataclass
class CleaningResult:
    df: pd.DataFrame
    log: list[LogEntry]


def build_plan(raw: pd.DataFrame, schema: DatasetSchema) -> list[Operation]:
    ops: list[Operation] = []

    for col in schema.columns.values():
        name = col.name

        if col.whitespace_issues:
            ops.append(StripWhitespace(column=name, reason=f"{col.whitespace_issues} value(s) had extra spaces."))

        tokens = ["" if t == "(blank)" else t for t in col.missing_tokens]
        if tokens:
            ops.append(
                ReplaceWithMissing(
                    column=name,
                    tokens=tokens,
                    reason="These are standard placeholders for 'no value'.",
                )
            )
        for token, info in col.ambiguous_tokens.items():
            ops.append(
                ReplaceWithMissing(
                    column=name,
                    tokens=[token],
                    reason=info["reason"],
                    confidence="medium",
                    enabled=info["decision"] == "missing",
                )
            )

        if col.role == "constant":
            why = "Every value is missing." if col.semantic_type == "empty" else "It has only one distinct value."
            ops.append(DropColumn(column=name, reason=why))
            continue
        if col.role == "identifier":
            continue  # keep IDs untouched; later stages exclude them by role

        for variant in col.category_variants:
            ops.append(
                MergeCategories(
                    column=name,
                    mapping={v: variant.canonical for v in variant.variants},
                    reason=variant.reason,
                    confidence=variant.confidence,
                    enabled=variant.confidence in AUTO_MERGE_CONFIDENCE,
                )
            )

        if col.compound:
            ops.append(
                SplitCompound(
                    column=name,
                    separator=col.compound["separator"],
                    new_columns=col.compound["new_columns"],
                    reason="Two numbers stored in one text field.",
                )
            )
        elif col.duration:
            ops.append(ConvertDuration(column=name, unit=col.duration["unit"],
                                       reason="Durations written as text can't be calculated with."))
        elif col.target_dtype in {"float", "int", "category", "datetime", "bool"}:
            ops.append(ConvertType(column=name, to=col.target_dtype, strip_chars=col.numeric_strip,
                                   date_format=col.date_format, pivot_year=col.date_pivot_year))

    ops.extend(_age_ops(schema))
    ops.extend(_duplicate_ops(raw, schema))
    ops = sorted(ops, key=lambda op: op.phase)  # stable: keeps column order inside a phase
    _assign_stable_ids(ops)
    return ops


def _assign_stable_ids(ops: list[Operation]) -> None:
    """IDs derived from what an op does, so saved toggles survive re-analysis/restarts."""
    seen: set[str] = set()
    for op in ops:
        params = {k: v for k, v in asdict(op).items() if k not in {"op_id", "enabled", "reason", "confidence"}}
        digest = hashlib.sha1(json.dumps([op.kind, params], sort_keys=True, default=str).encode()).hexdigest()
        op_id, i = digest[:10], 1
        while op_id in seen:
            op_id, i = f"{digest[:10]}-{i}", i + 1
        seen.add(op_id)
        op.op_id = op_id


BIRTH_RE = re.compile(r"birth|\bdob\b|d\.?o\.?b|born", re.IGNORECASE)


def _age_ops(schema: DatasetSchema) -> list[Operation]:
    """Birth date + another date column (e.g. loan disbursal) -> age at that event."""
    dates = [c for c in schema.columns.values() if c.semantic_type == "datetime" and c.role == "feature"]
    births = [c for c in dates if BIRTH_RE.search(c.name)]
    events = [c for c in dates if not BIRTH_RE.search(c.name)]
    if not births or not events:
        return []
    birth, event = births[0], events[0]
    return [DeriveAge(column=birth.name, reference_column=event.name, new_column=f"Age at {event.name}",
                      reason="Age at the time of the event is usually more useful than a raw birth date.")]


def _duplicate_ops(raw: pd.DataFrame, schema: DatasetSchema) -> list[Operation]:
    ops: list[Operation] = []
    stripped = raw.apply(lambda c: c.str.strip())
    exact = int(stripped.duplicated().sum())
    if exact:
        ops.append(
            DropDuplicateRows(
                reason=f"{exact} row(s) are exact copies of another row.",
                confidence="high",
            )
        )
    ids = schema.identifier_columns
    if ids:
        loose = int(stripped.drop(columns=ids).duplicated().sum()) - exact
        if loose > 0:
            share = loose / len(raw)
            ops.append(
                DropDuplicateRows(
                    ignore_columns=ids,
                    reason=(
                        f"{loose} row(s) ({share:.0%}) repeat another row in every column except the ID. "
                        "They may be different people with identical answers, so this is not applied "
                        "automatically — but they will inflate model accuracy if left in both train and test."
                    ),
                    confidence="low",
                    enabled=False,
                )
            )
    return ops


def apply_plan(raw: pd.DataFrame, ops: list[Operation]) -> CleaningResult:
    df = raw.copy()
    log: list[LogEntry] = []
    for op in ops:
        if not op.enabled:
            log.append(LogEntry(op.op_id, op.title(), "skipped"))
            continue
        if op.column is not None and op.column not in df.columns:
            log.append(LogEntry(op.op_id, op.title(), "error", error=f"Column '{op.column}' no longer exists."))
            continue
        try:
            df, stats = op.apply(df)
            log.append(LogEntry(op.op_id, op.title(), "applied", stats=stats))
        except Exception as exc:  # one bad op must not kill the whole pipeline
            log.append(LogEntry(op.op_id, op.title(), "error", error=f"{type(exc).__name__}: {exc}"))
    return CleaningResult(df=df, log=log)


def set_enabled(ops: list[Operation], op_id: str, enabled: bool) -> list[Operation]:
    found = False
    for op in ops:
        if op.op_id == op_id:
            op.enabled = enabled
            found = True
    if not found:
        raise KeyError(f"No operation with id {op_id!r}")
    return ops
