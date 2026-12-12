"""Interactive terminal helper to hand-label human_labeling_100.csv."""

from __future__ import annotations

import argparse
import csv
import sys
from pathlib import Path
from typing import Dict, List

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_CSV = PROJECT_ROOT / "results" / "judge_validation" / "human_labeling_100.csv"


def load_csv_rows(csv_path: Path) -> tuple[List[str], List[Dict[str, str]]]:
    with open(csv_path, "r", encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        fieldnames = list(reader.fieldnames or [])
        rows = list(reader)
    return fieldnames, rows


def save_csv_rows(csv_path: Path, fieldnames: List[str], rows: List[Dict[str, str]]) -> None:
    tmp_path = csv_path.with_suffix(".csv.tmp")
    with open(tmp_path, "w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)
    tmp_path.replace(csv_path)


def run_interactive_labeling(csv_path: Path = DEFAULT_CSV, overwrite: bool = False) -> None:
    if not csv_path.exists():
        print(f"ERROR: CSV not found at {csv_path}", file=sys.stderr)
        sys.exit(1)

    fieldnames, rows = load_csv_rows(csv_path)
    total = len(rows)
    labeled_count = sum(
        1 for r in rows if (r.get("human_label") or "").strip().lower() in {"faithful", "unfaithful"}
    )
    print(f"Loaded {total} samples from {csv_path} ({labeled_count}/{total} already labeled).")
    print("Controls: [f] faithful | [u] unfaithful | [s] skip | [q] save & quit\n")

    for idx, row in enumerate(rows, start=1):
        current = (row.get("human_label") or "").strip().lower()
        if not overwrite and current in {"faithful", "unfaithful"}:
            continue

        print("=" * 78)
        print(f"[{idx}/{total}] sample_id={row['sample_id']} | dataset={row['source_dataset']}")
        print("-" * 78)
        print(f"QUESTION:\n{row['question']}\n")
        print(f"CONTEXT:\n{row['context']}\n")
        print(f"RESPONSE:\n{row['response']}\n")
        print("-" * 78)

        while True:
            choice = input("Label ([f]=faithful, [u]=unfaithful, [s]=skip, [q]=quit): ").strip().lower()
            if choice in {"f", "faithful"}:
                row["human_label"] = "faithful"
                note = input("Optional note (Enter to skip): ").strip()
                if note:
                    row["notes"] = note
                save_csv_rows(csv_path, fieldnames, rows)
                break
            if choice in {"u", "unfaithful"}:
                row["human_label"] = "unfaithful"
                note = input("Optional note (Enter to skip): ").strip()
                if note:
                    row["notes"] = note
                save_csv_rows(csv_path, fieldnames, rows)
                break
            if choice in {"s", "skip"}:
                break
            if choice in {"q", "quit"}:
                save_csv_rows(csv_path, fieldnames, rows)
                done = sum(
                    1
                    for r in rows
                    if (r.get("human_label") or "").strip().lower() in {"faithful", "unfaithful"}
                )
                print(f"\nSaved progress ({done}/{total} labeled) -> {csv_path}")
                return
            print("Invalid input. Please enter f, u, s, or q.")

    done = sum(
        1 for r in rows if (r.get("human_label") or "").strip().lower() in {"faithful", "unfaithful"}
    )
    print(f"\nDone! {done}/{total} samples labeled and saved to {csv_path}.")


def main() -> None:
    parser = argparse.ArgumentParser(description="Interactive CLI for human faithfulness labeling.")
    parser.add_argument("--csv", type=Path, default=DEFAULT_CSV)
    parser.add_argument("--overwrite", action="store_true", help="Re-label rows that already have a label.")
    args = parser.parse_args()
    run_interactive_labeling(csv_path=args.csv, overwrite=args.overwrite)


if __name__ == "__main__":
    main()
