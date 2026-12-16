"""Regenerate evidence/t09-last-run.json from exported Delta tables (no SQL).

The three tables are expected as local directories downloaded with AzCopy from
ADLS (runs, descriptions, offers) containing their ``_delta_log``. The script
reads the active Delta files from the transaction log, builds the deterministic
review sample with ``metrics.build_review_sample`` and writes the snapshot
consumed by ``cli.py metrics --last``. No network, warehouse or cluster is used.

Example (the paths are local temp copies; never commit SAS or data):
    python specs/013-Governed-AI-Extraction/evidence/make_t09_snapshot.py \
      --runs-dir <tmp>/runs --descriptions-dir <tmp>/descriptions \
      --offers-dir <tmp>/offers --run-id 178250095234395 \
      --out specs/013-Governed-AI-Extraction/evidence/t09-last-run.json
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import pyarrow.parquet as pq

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "databricks_notebooks"))
from ai_extraction import metrics  # noqa: E402


def active_rows(table_root):
    table_root = Path(table_root)
    log_dirs = list(table_root.rglob("_delta_log"))
    if not log_dirs:
        raise SystemExit(f"no _delta_log under {table_root}")
    log_dir = log_dirs[0]
    table_dir = log_dir.parent
    active = {}
    for commit in sorted(log_dir.glob("*.json")):
        for line in commit.read_text(encoding="utf-8").splitlines():
            action = json.loads(line)
            if "add" in action:
                active[action["add"]["path"]] = True
            elif "remove" in action:
                active[action["remove"]["path"]] = False
    rows = []
    for rel, present in active.items():
        path = table_dir / rel
        if present and path.exists():
            rows.extend(pq.read_table(path).to_pylist())
    return rows


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runs-dir", required=True)
    parser.add_argument("--descriptions-dir", required=True)
    parser.add_argument("--offers-dir", required=True)
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--sample-size", type=int, default=metrics.DEFAULT_SAMPLE_SIZE)
    parser.add_argument("--out", required=True)
    args = parser.parse_args(argv)
    runs = active_rows(args.runs_dir)
    descriptions = active_rows(args.descriptions_dir)
    offers = active_rows(args.offers_dir)
    run_rows = [row for row in runs if str(row.get("run_id")) == str(args.run_id)]
    if not run_rows:
        raise SystemExit(f"run_id {args.run_id} not found in {args.runs_dir}")
    sample = metrics.build_review_sample(
        offers, descriptions, run_id=str(args.run_id), sample_size=args.sample_size
    )
    payload = metrics.snapshot_payload(run_rows[0], sample["rows"])
    Path(args.out).write_text(
        json.dumps(payload, ensure_ascii=False, indent=2, default=str) + "\n",
        encoding="utf-8",
    )
    print(
        json.dumps(
            {
                "out": args.out,
                "run_id": str(args.run_id),
                "sample_review_count": sample["sample_review_count"],
                "sample_rows": len(sample["rows"]),
            },
            sort_keys=True,
        )
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
