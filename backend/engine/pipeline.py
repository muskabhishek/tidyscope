"""High-level entry point: file in, full analysis out."""

from __future__ import annotations

from dataclasses import dataclass, replace
from pathlib import Path
from typing import Callable

import pandas as pd

from .cleaner import LogEntry, apply_plan, build_plan
from .codegen import cleaning_script
from .describe import describe_dataset
from .eda import AUTO, run_eda
from .ingest import IngestMeta, load_file
from .operations import Operation
from .profiler import profile_dataset, quality_score
from .schema import DatasetSchema, infer_schema

# on_progress(stage_key, human_message, fraction_done)
ProgressFn = Callable[[str, str, float], None]

STAGES = [
    ("reading", "Reading the file"),
    ("schema", "Understanding each column"),
    ("planning", "Planning the cleaning steps"),
    ("cleaning", "Cleaning the data"),
    ("profiling", "Profiling the cleaned data"),
    ("eda", "Finding relationships and insights"),
]


@dataclass
class AnalysisResult:
    meta: IngestMeta
    raw: pd.DataFrame
    schema: DatasetSchema
    plan: list[Operation]
    clean: pd.DataFrame
    log: list[LogEntry]
    profile: dict
    quality: dict
    eda: dict
    target: str | None = AUTO  # what was requested: AUTO, None (no target) or a column

    def code(self) -> str:
        return cleaning_script(self.meta, self.plan)

    def to_dict(self) -> dict:
        return {
            "meta": self.meta.to_dict(),
            "quality": self.quality,
            "schema": self.schema.to_dict(),
            "plan": [op.to_dict() for op in self.plan],
            "log": [entry.to_dict() for entry in self.log],
            "profile": self.profile,
            "eda": self.eda,
            "about": describe_dataset(self),
            "code": self.code(),
        }


def analyze(
    source: str | Path | bytes,
    filename: str | None = None,
    sheet_name=None,
    overrides: dict[str, bool] | None = None,
    on_progress: ProgressFn | None = None,
    target: str | None = AUTO,
) -> AnalysisResult:
    """Run the full pipeline. `overrides` maps op_id -> enabled (saved user toggles)."""
    report = _reporter(on_progress)

    report(0)
    loaded = load_file(source, filename=filename, sheet_name=sheet_name)
    raw = loaded.df
    report(1)
    schema = infer_schema(raw)
    report(2)
    plan = build_plan(raw, schema)
    for op in plan:
        if overrides and op.op_id in overrides:
            op.enabled = bool(overrides[op.op_id])
    return _finish(loaded.meta, raw, schema, plan, target, report)


def rerun(result: AnalysisResult, plan: list[Operation] | None = None) -> AnalysisResult:
    """Re-apply a (possibly edited) plan to the original raw data — this is how undo works."""
    plan = plan if plan is not None else result.plan
    return _finish(result.meta, result.raw, result.schema, plan, result.target)


def with_target(result: AnalysisResult, target: str | None) -> AnalysisResult:
    """Recompute only the EDA for a different target (cleaning is unchanged)."""
    eda = run_eda(result.clean, result.profile, target=target)
    return replace(result, eda=eda, target=target)


def _reporter(on_progress: ProgressFn | None):
    def report(i: int) -> None:
        if on_progress:
            key, msg = STAGES[i]
            on_progress(key, msg, i / len(STAGES))

    return report


def _finish(meta, raw, schema, plan, target=AUTO, report=None) -> AnalysisResult:
    report = report or (lambda i: None)
    report(3)
    cleaned = apply_plan(raw, plan)
    report(4)
    profile = profile_dataset(cleaned.df, schema)
    report(5)
    eda = run_eda(cleaned.df, profile, target=target)
    return AnalysisResult(
        meta=meta,
        raw=raw,
        schema=schema,
        plan=plan,
        clean=cleaned.df,
        log=cleaned.log,
        profile=profile,
        quality=quality_score(raw, schema),
        eda=eda,
        target=target,
    )
