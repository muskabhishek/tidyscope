"""Turn the ingest settings + cleaning plan into a standalone pandas script.

The generated code reproduces `apply_plan` exactly (this is covered by tests),
so users can see — and rerun — everything the platform did.
"""

from __future__ import annotations

from .ingest import IngestMeta
from .operations import Operation


def load_code(meta: IngestMeta, path_var: str = "PATH") -> list[str]:
    if meta.file_type == "excel":
        lines = [
            f"df = pd.read_excel({path_var}, sheet_name={meta.sheet_name!r}, dtype=str, "
            "keep_default_na=False, na_filter=False)"
        ]
    else:
        lines = [
            f"df = pd.read_csv({path_var}, sep={meta.delimiter!r}, encoding={meta.encoding!r}, "
            "dtype=str, keep_default_na=False, na_filter=False)"
        ]
    lines.append("df = df.astype(str)")
    lines.append("df.columns = [str(c) for c in df.columns]")
    if meta.empty_rows_removed:
        lines.append("df = df[~df.apply(lambda c: c.str.strip() == '').all(axis=1)]")
    if meta.empty_columns_removed:
        lines.append(f"df = df.drop(columns={meta.empty_columns_removed!r})")
    if meta.renamed_columns:
        lines.append(f"df = df.rename(columns={meta.renamed_columns!r})")
    lines.append("df = df.reset_index(drop=True)")
    return lines


def cleaning_script(meta: IngestMeta, ops: list[Operation], path: str | None = None) -> str:
    out = [
        '"""Data cleaning steps generated automatically.',
        "",
        f"Source file: {meta.filename}",
        '"""',
        "import pandas as pd",
        "",
        f"PATH = {(path or meta.filename)!r}",
        "",
        "# Read everything as text so placeholder values like 'None' are not silently lost",
        *load_code(meta),
    ]
    for i, op in enumerate([o for o in ops if o.enabled], start=1):
        out.append("")
        out.append(f"# Step {i}: {op.title()}")
        out.append(op.to_code())
    out.append("")
    return "\n".join(out)
