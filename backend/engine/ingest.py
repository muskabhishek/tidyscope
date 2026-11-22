"""Load CSV / Excel files into a raw, all-string DataFrame.

Everything is read as text with pandas' automatic NA detection switched off.
That is deliberate: pandas silently turns tokens like "None" or "NA" into
missing values, which destroys information (e.g. "None" meaning "no sleep
disorder"). The schema/cleaning stages decide what is really missing.
"""

from __future__ import annotations

import csv
import io
from dataclasses import asdict, dataclass, field
from pathlib import Path

import pandas as pd

SUPPORTED_EXTENSIONS = {".csv", ".tsv", ".txt", ".xlsx", ".xlsm"}
CANDIDATE_ENCODINGS = ("utf-8-sig", "cp1252", "latin-1")
CANDIDATE_DELIMITERS = ",;\t|"
MAX_FILE_BYTES = 100 * 1024 * 1024  # 100 MB


class IngestError(ValueError):
    """Raised when a file cannot be read; the message is user-facing."""


@dataclass
class IngestMeta:
    filename: str
    file_type: str
    size_bytes: int
    n_rows: int
    n_columns: int
    encoding: str | None = None
    delimiter: str | None = None
    sheet_name: str | None = None
    sheet_names: list[str] = field(default_factory=list)
    renamed_columns: dict[str, str] = field(default_factory=dict)
    empty_rows_removed: int = 0
    empty_columns_removed: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class IngestResult:
    df: pd.DataFrame
    meta: IngestMeta


def load_file(
    source: str | Path | bytes,
    filename: str | None = None,
    sheet_name: str | int | None = None,
) -> IngestResult:
    """Load a file from a path or raw bytes (e.g. an upload)."""
    if isinstance(source, (str, Path)):
        path = Path(source)
        if not path.exists():
            raise IngestError(f"File not found: {path}")
        data = path.read_bytes()
        filename = filename or path.name
    else:
        data = source
        if not filename:
            raise IngestError("A filename is required when loading from bytes.")

    if len(data) == 0:
        raise IngestError("The file is empty.")
    if len(data) > MAX_FILE_BYTES:
        raise IngestError(
            f"File is {len(data) / 1e6:.1f} MB; the limit is {MAX_FILE_BYTES / 1e6:.0f} MB."
        )

    ext = Path(filename).suffix.lower()
    if ext not in SUPPORTED_EXTENSIONS:
        raise IngestError(
            f"Unsupported file type '{ext}'. Supported: {', '.join(sorted(SUPPORTED_EXTENSIONS))}."
        )

    if ext in {".xlsx", ".xlsm"}:
        df, meta = _read_excel(data, filename, sheet_name)
    else:
        df, meta = _read_text(data, filename, ext)

    df, renamed, notes, empty_rows, empty_cols = _tidy_frame(df)
    meta.renamed_columns = renamed
    meta.empty_rows_removed = empty_rows
    meta.empty_columns_removed = empty_cols
    meta.notes.extend(notes)
    meta.n_rows, meta.n_columns = df.shape

    if df.shape[1] == 0 or df.shape[0] == 0:
        raise IngestError("No data rows or columns were found in the file.")
    return IngestResult(df=df, meta=meta)


# --------------------------------------------------------------------------- #
# Readers
# --------------------------------------------------------------------------- #
def _decode(data: bytes) -> tuple[str, str]:
    for enc in CANDIDATE_ENCODINGS:
        try:
            return data.decode(enc), enc
        except UnicodeDecodeError:
            continue
    raise IngestError("Could not detect the text encoding of this file.")  # pragma: no cover


def _sniff_delimiter(text: str, ext: str) -> str:
    if ext == ".tsv":
        return "\t"
    sample = "\n".join(text.splitlines()[:50])
    try:
        return csv.Sniffer().sniff(sample, delimiters=CANDIDATE_DELIMITERS).delimiter
    except csv.Error:
        # Fall back to whichever candidate appears most consistently in the header.
        header = sample.splitlines()[0] if sample else ""
        counts = {d: header.count(d) for d in CANDIDATE_DELIMITERS}
        best = max(counts, key=counts.get)
        return best if counts[best] > 0 else ","


def _read_text(data: bytes, filename: str, ext: str) -> tuple[pd.DataFrame, IngestMeta]:
    text, encoding = _decode(data)
    delimiter = _sniff_delimiter(text, ext)
    try:
        df = pd.read_csv(
            io.StringIO(text),
            sep=delimiter,
            dtype=str,
            keep_default_na=False,
            na_filter=False,
            skipinitialspace=False,
        )
    except (pd.errors.ParserError, pd.errors.EmptyDataError) as exc:
        raise IngestError(f"Could not parse the file as delimited text: {exc}") from exc

    meta = IngestMeta(
        filename=filename,
        file_type="csv",
        size_bytes=len(data),
        n_rows=0,
        n_columns=0,
        encoding=encoding,
        delimiter=delimiter,
    )
    return df, meta


def _read_excel(
    data: bytes, filename: str, sheet_name: str | int | None
) -> tuple[pd.DataFrame, IngestMeta]:
    try:
        book = pd.ExcelFile(io.BytesIO(data), engine="openpyxl")
    except Exception as exc:  # openpyxl raises a variety of errors
        raise IngestError(f"Could not open the Excel workbook: {exc}") from exc

    sheets = [str(s) for s in book.sheet_names]
    chosen = sheet_name if sheet_name is not None else _first_non_empty_sheet(book)
    df = pd.read_excel(book, sheet_name=chosen, dtype=str, keep_default_na=False, na_filter=False)
    meta = IngestMeta(
        filename=filename,
        file_type="excel",
        size_bytes=len(data),
        n_rows=0,
        n_columns=0,
        sheet_name=str(chosen),
        sheet_names=sheets,
    )
    if len(sheets) > 1:
        meta.notes.append(
            f"Workbook has {len(sheets)} sheets; analysed '{chosen}'. Others: "
            + ", ".join(s for s in sheets if s != str(chosen))
        )
    return df, meta


def _first_non_empty_sheet(book: pd.ExcelFile) -> str | int:
    for name in book.sheet_names:
        if not pd.read_excel(book, sheet_name=name, nrows=5, dtype=str).empty:
            return name
    return book.sheet_names[0]


# --------------------------------------------------------------------------- #
# Structural tidy-up (lossless, recorded in meta)
# --------------------------------------------------------------------------- #
def _tidy_frame(
    df: pd.DataFrame,
) -> tuple[pd.DataFrame, dict[str, str], list[str], int, list[str]]:
    notes: list[str] = []
    df = df.astype(str)  # Excel can still hand back mixed objects
    df.columns = [str(c) for c in df.columns]

    # Drop rows / columns that are completely blank.
    blank = df.apply(lambda col: col.str.strip() == "")
    empty_rows = int(blank.all(axis=1).sum())
    if empty_rows:
        df = df.loc[~blank.all(axis=1)]
        notes.append(f"Removed {empty_rows} completely empty row(s).")
    empty_cols = [str(c) for c in df.columns if blank[c].loc[df.index].all()]
    if empty_cols:
        df = df.drop(columns=empty_cols)
        notes.append(f"Removed {len(empty_cols)} completely empty column(s).")

    # Clean header names: strip, fill blanks, de-duplicate.
    renamed: dict[str, str] = {}
    seen: dict[str, int] = {}
    new_cols = []
    for i, col in enumerate(df.columns):
        original = str(col)
        name = " ".join(original.split())
        if not name or name.lower().startswith("unnamed:"):
            name = f"column_{i + 1}"
        base = name
        if base in seen:
            seen[base] += 1
            name = f"{base}_{seen[base]}"
        else:
            seen[base] = 1
        if name != original:
            renamed[original] = name
        new_cols.append(name)
    df.columns = new_cols
    if renamed:
        notes.append(f"Cleaned {len(renamed)} column name(s).")

    return df.reset_index(drop=True), renamed, notes, empty_rows, empty_cols
