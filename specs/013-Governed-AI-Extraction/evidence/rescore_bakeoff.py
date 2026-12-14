r"""Offline rescore of saved T-02 bake-off responses with the current code.

Reads the raw responses already saved by ``run_bakeoff.py`` (no network, no
model calls), rebuilds predictions with the stored ``usage`` and evaluates them
with ``ai_extraction.eval.evaluate`` against the local labels and thresholds.
It only prints aggregates; descriptions and evidence stay in the local files.

Usage:
    python specs/013-Governed-AI-Extraction/evidence/rescore_bakeoff.py `
      --prompt v4 --model 70b
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO_ROOT / "databricks_notebooks"))

from ai_extraction import bakeoff, contract, labeling  # noqa: E402
from ai_extraction import eval as evaluation  # noqa: E402

DEFAULT_RUNS = Path(
    r"C:\Users\aleja\Documents\talent-market-lens-013-local-data\t02-bakeoff-full\runs"
)
DEFAULT_LABELS = Path(
    r"C:\Users\aleja\Documents\talent-market-lens-013-local-data\t02-labels-dev.jsonl"
)
DEFAULT_REPORT = Path(
    r"C:\Users\aleja\Documents\talent-market-lens-013-local-data\t02-bakeoff-full\rescore-v4-70b.json"
)


def _read_dev_labels(path):
    rows = []
    with Path(path).open("r", encoding="utf-8-sig") as handle:
        for line in handle:
            line = line.strip()
            if not line:
                continue
            row = json.loads(line)
            if str(row.get("split")) == "dev":
                rows.append(row)
    if not rows:
        raise ValueError("el JSONL no trae ofertas con split=dev")
    failures = []
    for row in rows:
        result = labeling.validate_expected(
            row.get("expected"), row.get("description_clean")
        )
        if result.get("status") not in ("ok", "abstained") or result.get("errors"):
            failures.append(str(row.get("sample_id")))
    if failures:
        raise ValueError(f"etiquetas inválidas ({len(failures)}); no se puntúa")
    return rows


def load_predictions(runs_dir, prompt, model):
    """Rebuild eval predictions from saved raw responses and their usage."""
    predictions = []
    errors = 0
    pattern = f"{prompt}__{model}__*.json"
    for path in sorted(Path(runs_dir).glob(pattern)):
        record = json.loads(path.read_text(encoding="utf-8"))
        if record.get("status") != "ok" or not isinstance(record.get("response"), dict):
            errors += 1
            continue
        try:
            parsed = bakeoff.parse_response(record["response"])
        except ValueError:
            errors += 1
            continue
        prediction = {
            "sample_id": record.get("sample_id"),
            "extraction": parsed["content"],
        }
        usage = record.get("usage")
        if isinstance(usage, dict) and usage:
            prediction["usage"] = usage
        if parsed.get("finish_reason") is not None:
            prediction["finish_reason"] = parsed["finish_reason"]
        predictions.append(prediction)
    return predictions, errors


def build_parser():
    parser = argparse.ArgumentParser(
        description="Re-puntuación offline de respuestas crudas del bake-off T-02."
    )
    parser.add_argument("--runs", default=str(DEFAULT_RUNS))
    parser.add_argument("--labels", default=str(DEFAULT_LABELS))
    parser.add_argument("--prompt", default="v4")
    parser.add_argument("--model", default="70b")
    parser.add_argument("--thresholds", default=None)
    parser.add_argument("--report", default=str(DEFAULT_REPORT))
    return parser


def main(argv=None):
    args = build_parser().parse_args(argv)
    try:
        rows = _read_dev_labels(args.labels)
        predictions, errors = load_predictions(args.runs, args.prompt, args.model)
        thresholds = (
            contract.load_thresholds(args.thresholds)
            if args.thresholds
            else contract.load_thresholds()
        )
        report = evaluation.evaluate(
            rows, predictions, split="dev", thresholds=thresholds
        )
    except (OSError, ValueError) as exc:
        print(f"No se puede re-puntuar: {exc}", file=sys.stderr)
        return 2

    summary = {
        "combo": f"{args.prompt}/{args.model}",
        "samples": report["samples"],
        "predictions_matched": report["predictions_matched"],
        "predictions_missing": len(report["predictions_missing"]),
        "raw_error_files": errors,
        "values_extracted": report["values_extracted"],
        "values_with_invalid_evidence": report["values_with_invalid_evidence"],
        "values_accepted": report["values_accepted"],
        "metrics": report["metrics"],
        "failures": report["failures"],
        "passed": report["passed"],
    }
    target = Path(args.report)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
