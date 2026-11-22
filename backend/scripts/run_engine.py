"""Run the engine on a file and print a readable report.

Usage (from the backend folder):
    .venv/Scripts/python scripts/run_engine.py ../data/samples/sleep_health.csv [--mode learn|analyst|business] [--code]
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.stdout.reconfigure(encoding="utf-8")

from engine import analyze  # noqa: E402


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("path")
    ap.add_argument("--mode", default="analyst", choices=["learn", "analyst", "business"])
    ap.add_argument("--code", action="store_true", help="print the generated pandas script")
    args = ap.parse_args()

    r = analyze(args.path)
    p, q = r.profile, r.quality

    print(f"\n=== {r.meta.filename}  ({r.meta.n_rows} rows x {r.meta.n_columns} cols, "
          f"{r.meta.file_type}, encoding={r.meta.encoding}, sep={r.meta.delimiter!r})")
    print(f"Data quality: {q['score']} ({q['grade']})  {q['dimensions']}")

    print("\n--- Columns (as understood) ---")
    for c in r.schema.columns.values():
        print(f"  {c.name:<26} {c.semantic_type:<20} role={c.role:<11} missing={c.missing_count}")
        for ev in c.evidence:
            print(f"      · {ev}")

    print(f"\n--- Cleaning plan ({args.mode} view) ---")
    status = {e.op_id: e for e in r.log}
    for op in r.plan:
        e = status[op.op_id]
        mark = {"applied": "✔", "skipped": "○", "error": "✖"}[e.status]
        tag = "" if op.enabled else "  [suggestion — not applied]"
        print(f"  {mark} [{op.confidence:<6}] {op.title()}{tag}  {e.stats or ''}{e.error or ''}")
        print(f"        {op.explain()[args.mode]}")

    print("\n--- Dataset warnings ---")
    for w in p["warnings"]:
        print(f"  [{w['level']}] {w['message']}")
    for name, col in p["columns"].items():
        for w in col["warnings"]:
            print(f"  [{w['level']}] {name}: {w['message']}")

    print(f"\nClean shape: {r.clean.shape}")
    print(r.clean.dtypes.to_string())

    if args.code:
        print("\n--- Generated code ---\n" + r.code())


if __name__ == "__main__":
    main()
