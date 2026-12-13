"""Generate silver labels for the T-02 gold set with a strong model.

The labels are **not** human gold: they are produced by DeepSeek V4 Pro through
the local OpenCode Go server, marked ``draft`` and validated with extraction
contract v1. A small stratified human spot-check comes later; absolute quality
stays ``[NO VERIFICADO]`` until then.

Only identifiers, hashes and statuses are written to the repository manifest.
Full descriptions and labels stay in the local data directory, outside the repo.
No prompt, key or description is printed to stdout.

Real label outputs are merged by ``sample_id`` so a resumed subset preserves the
labels of earlier batches; ``--dry-run`` writes fresh ``.dryrun`` scratch files
instead of mixing fake labels.

Usage:
    python specs/013-Governed-AI-Extraction/evidence/make_model_labels.py \
        --split dev --limit 3 --concurrency 1
    python specs/013-Governed-AI-Extraction/evidence/make_model_labels.py \
        --dry-run --limit 3
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO_ROOT / "databricks_notebooks"))

from ai_extraction import contract, labeling  # noqa: E402

DEFAULT_INPUT = Path(
    r"C:\Users\aleja\Documents\talent-market-lens-013-local-data\goldset_local.jsonl"
)
DEFAULT_MANIFEST = Path(__file__).resolve().parent / "t02-silver-manifest.jsonl"
DEFAULT_OPENCODE_EXE = Path(
    r"C:\Users\aleja\AppData\Roaming\npm\node_modules\@opencode\cli\bin\opencode.exe"
)
MAX_REPAIR_ERRORS = 15


def _open_code_exe():
    return Path(os.environ.get("OPENCODE_CLI", str(DEFAULT_OPENCODE_EXE)))


def _timestamp():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _description_hash(row):
    value = row.get("description_hash")
    if isinstance(value, str) and value.strip():
        return value.strip()
    description = row.get("description_clean") or ""
    return hashlib.sha256(description.encode("utf-8")).hexdigest()


def _read_rows(path):
    rows = []
    with Path(path).open("r", encoding="utf-8-sig") as handle:
        for number, line in enumerate(handle, start=1):
            line = line.strip()
            if not line:
                continue
            try:
                row = json.loads(line)
            except ValueError as exc:
                raise ValueError(f"línea {number} no es JSON válido: {exc}") from exc
            if not isinstance(row, dict) or not row.get("sample_id"):
                raise ValueError(f"línea {number} no tiene sample_id")
            rows.append(row)
    return rows


def _select_rows(rows, split, limit):
    selected = rows if split == "all" else [row for row in rows if row.get("split") == split]
    if limit is not None:
        selected = selected[: max(0, int(limit))]
    if not selected:
        raise ValueError(f"no hay ofertas para el split {split!r}")
    return selected


def _flatten(prompt):
    return prompt["system"].rstrip() + "\n\n" + prompt["user"]


def _repair_prompt(base_prompt, errors):
    bullets = "\n".join(f"- {error}" for error in errors[:MAX_REPAIR_ERRORS])
    return {
        "system": base_prompt["system"],
        "user": (
            base_prompt["user"]
            + "\nYour previous answer did not satisfy the contract. Fix these "
            "problems and return only the corrected `expected` JSON object:\n"
            + bullets
            + "\n"
        ),
    }


def _call_opencode(prompt_text, model, variant, exe, timeout=300):
    body = json.dumps(
        {
            "prompt": prompt_text,
            "model": {
                "providerID": labeling.LABELER_PROVIDER,
                "id": model,
                "variant": variant,
            },
        }
    )
    command = [str(exe), "api", "POST", "/api/experimental/generate/text", "-d", body]
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        stdout_path = Path(tmp) / "stdout.txt"
        stderr_path = Path(tmp) / "stderr.txt"
        with stdout_path.open("wb") as stdout_handle, stderr_path.open(
            "wb"
        ) as stderr_handle:
            process = subprocess.Popen(
                command, stdout=stdout_handle, stderr=stderr_handle
            )
            try:
                returncode = process.wait(timeout=timeout)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()
                raise RuntimeError(f"model call timed out after {timeout} s")
        stdout = stdout_path.read_text(encoding="utf-8", errors="replace")
    if returncode != 0:
        tag = ""
        try:
            payload = json.loads(stdout or "{}")
            tag = str(payload.get("_tag") or payload.get("tag") or "")
        except ValueError:
            pass
        suffix = f", {tag}" if tag else ""
        raise RuntimeError(f"model call failed (rc={returncode}{suffix})")
    try:
        payload = json.loads(stdout or "")
    except ValueError as exc:
        raise RuntimeError("model call returned non-JSON stdout") from exc
    data = payload.get("data") if isinstance(payload, dict) else None
    text = data.get("text") if isinstance(data, dict) else None
    if not isinstance(text, str) or not text.strip():
        raise RuntimeError("model returned no text")
    return text


def _fake_expected():
    return {
        "seniority": {"v": "Unknown", "c": "high", "e": None, "r": "dry run: not labelled"},
        "years": {"min": None, "max": None, "c": "high", "e": None, "r": "dry run: not labelled"},
        "education": {
            "level": "unknown",
            "field": None,
            "c": "high",
            "e": None,
            "r": "dry run: not labelled",
        },
        "certifications": [],
        "languages": [],
        "skills": [],
        "benefits": [],
        "contract": {
            "type": "unknown",
            "schedule": "unknown",
            "c": "high",
            "e": None,
            "r": "dry run: not labelled",
        },
        "ai_usage": {
            "uses": None,
            "type": "unknown",
            "c": "high",
            "e": None,
            "r": "dry run: not labelled",
        },
        "salary_mentioned": {
            "mentioned": False,
            "raw": None,
            "min": None,
            "max": None,
            "currency": None,
            "period": "unknown",
            "c": "high",
            "e": None,
            "r": "dry run: not labelled",
        },
    }


def _fake_generate(_prompt_text):
    return json.dumps(_fake_expected(), ensure_ascii=False)


def _validate_and_accept(expected, description):
    result = labeling.validate_expected(expected, description)
    accepted = (
        result.get("schema_valid") is True
        and result.get("status") in ("ok", "abstained")
        and not result.get("errors")
    )
    return result, accepted


def _label_row(row, schema, args, generate, labeler):
    base_prompt = labeling.build_label_prompt(row, schema)
    prompt = base_prompt
    input_tokens = 0
    output_tokens = 0
    attempts = 0
    last_errors = []
    max_attempts = 1 + max(0, int(args.retries))

    while attempts < max_attempts:
        prompt_text = _flatten(prompt)
        attempts += 1
        # Count the attempt as input: a timeout may still have reached the model.
        input_tokens += labeling.estimate_tokens(prompt_text)
        try:
            response_text = generate(prompt_text)
        except Exception as exc:  # network/CLI failure: retry the same prompt
            last_errors = [f"call: {type(exc).__name__}"]
            continue
        output_tokens += labeling.estimate_tokens(response_text)
        try:
            expected = labeling.parse_label_response(response_text)
        except ValueError:
            last_errors = ["root: label response is not valid JSON"]
            prompt = _repair_prompt(base_prompt, last_errors)
            continue
        result, accepted = _validate_and_accept(expected, row["description_clean"])
        if accepted:
            return {
                "sample_id": row["sample_id"],
                "split": row.get("split"),
                "description_hash": _description_hash(row),
                "status": result["status"],
                "attempts": attempts,
                "input_tokens": input_tokens,
                "output_tokens": output_tokens,
                "expected": result["normalized"],
                "notes": (
                    f"silver label by {labeler}; validated {result['status']}; "
                    "pending human spot-check"
                ),
                "labeled_at": _timestamp(),
            }
        last_errors = result.get("errors") or ["root: invalid label"]
        prompt = _repair_prompt(base_prompt, last_errors)

    return {
        "sample_id": row["sample_id"],
        "split": row.get("split"),
        "description_hash": _description_hash(row),
        "status": "error",
        "attempts": attempts,
        "input_tokens": input_tokens,
        "output_tokens": output_tokens,
        "expected": None,
        "errors": last_errors[:MAX_REPAIR_ERRORS],
    }


def _write_jsonl(path, records):
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("w", encoding="utf-8", newline="\n") as handle:
        for record in records:
            handle.write(json.dumps(record, ensure_ascii=False) + "\n")


def _is_inside_repo(path):
    try:
        Path(path).resolve().relative_to(REPO_ROOT.resolve())
        return True
    except ValueError:
        return False


def _merge_manifest(path, records):
    merged = {}
    target = Path(path)
    if target.is_file():
        with target.open("r", encoding="utf-8-sig") as handle:
            for line in handle:
                line = line.strip()
                if not line:
                    continue
                try:
                    row = json.loads(line)
                except ValueError:
                    continue
                if isinstance(row, dict) and row.get("sample_id"):
                    merged[row["sample_id"]] = row
    for record in records:
        merged[record["sample_id"]] = record
    ordered = sorted(
        merged.values(), key=lambda row: (str(row.get("split")), str(row.get("sample_id")))
    )
    _write_jsonl(target, ordered)


def _merge_labels(path, records):
    """Merge label rows by ``sample_id`` and keep the previous rows.

    A resumed subset must not overwrite the labels from earlier batches: rows
    not present in the new batch are preserved, matching ``sample_id`` rows are
    updated and the result is sorted by ``(split, sample_id)``. The manifest has
    its own ``_merge_manifest``; dry-run scratch files use ``_write_jsonl`` so
    they do not accumulate fake labels.
    """
    merged = {}
    target = Path(path)
    if target.is_file():
        with target.open("r", encoding="utf-8-sig") as handle:
            for line in handle:
                line = line.strip()
                if not line:
                    continue
                try:
                    row = json.loads(line)
                except ValueError:
                    continue
                if isinstance(row, dict) and row.get("sample_id"):
                    merged[str(row["sample_id"])] = row
    for record in records:
        merged[str(record["sample_id"])] = record
    ordered = sorted(
        merged.values(),
        key=lambda row: (str(row.get("split")), str(row.get("sample_id"))),
    )
    _write_jsonl(target, ordered)


def _manifest_row(result, args, labeler):
    return {
        "sample_id": result["sample_id"],
        "split": result["split"],
        "description_hash": result["description_hash"],
        "labeler": labeler,
        "model": args.model if not args.dry_run else "dry-run",
        "variant": args.variant if not args.dry_run else "none",
        "status": result["status"],
        "attempts": result["attempts"],
        "estimated_input_tokens": result["input_tokens"],
        "estimated_output_tokens": result["output_tokens"],
        "estimated_cost_usd": round(
            labeling.estimate_cost_usd(result["input_tokens"], result["output_tokens"]), 8
        ),
    }


def _label_record(result, row, labeler):
    return {
        "sample_id": row["sample_id"],
        "split": row.get("split"),
        "description_clean": row.get("description_clean"),
        "expected": result["expected"],
        "labeler": labeler,
        "labeled_at": result["labeled_at"],
        "draft": True,
        "notes": result["notes"],
        "source": row.get("source"),
        "job_id": row.get("job_id"),
        "title": row.get("title"),
    }


def _default_outputs(input_path, split, dry_run):
    suffix = ".dryrun.jsonl" if dry_run else ".jsonl"
    if split == "all":
        return {
            part: input_path.parent / f"t02-labels-{part}{suffix}"
            for part in ("dev", "test")
        }
    return {split: input_path.parent / f"t02-labels-{split}{suffix}"}


def _manifest_path(args):
    if args.dry_run:
        return Path(args.input).parent / "t02-silver-manifest.dryrun.jsonl"
    return DEFAULT_MANIFEST


def build_parser():
    parser = argparse.ArgumentParser(
        description="Etiquetas silver del gold set T-02 con DeepSeek V4 Pro (OpenCode Go)."
    )
    parser.add_argument("--input", default=str(DEFAULT_INPUT), help="gold set local JSONL")
    parser.add_argument("--output", help="JSONL de etiquetas (por defecto, junto al input)")
    parser.add_argument("--split", choices=("dev", "test", "all"), default="dev")
    parser.add_argument("--limit", type=int, help="máximo de ofertas a etiquetar")
    parser.add_argument("--concurrency", type=int, default=4)
    parser.add_argument("--retries", type=int, default=2)
    parser.add_argument("--dry-run", action="store_true", help="generador falso, sin red")
    parser.add_argument("--model", default=labeling.LABELER_MODEL)
    parser.add_argument("--variant", default=labeling.LABELER_VARIANT)
    return parser


def main(argv=None):
    args = build_parser().parse_args(argv)
    try:
        rows = _select_rows(_read_rows(args.input), args.split, args.limit)
    except (OSError, ValueError) as exc:
        print(f"No se pudo leer el gold set: {exc}", file=sys.stderr)
        return 2
    if args.concurrency < 1:
        print("--concurrency debe ser >= 1", file=sys.stderr)
        return 2
    if args.retries < 0:
        print("--retries debe ser >= 0", file=sys.stderr)
        return 2

    schema = contract.load_schema()
    if args.dry_run:
        generate = _fake_generate
        labeler = "dry-run"
        print("[dry-run] generador falso; sin red.")
    else:
        exe = _open_code_exe()
        if not exe.is_file():
            print(f"No existe el CLI de OpenCode: {exe}", file=sys.stderr)
            return 2

        def generate(prompt_text):
            return _call_opencode(prompt_text, args.model, args.variant, exe)

        labeler = f"model:{args.model}"

    planned_targets = (
        [Path(args.output)]
        if args.output
        else list(_default_outputs(Path(args.input), args.split, args.dry_run).values())
    )
    leaked = [target for target in planned_targets if _is_inside_repo(target)]
    if leaked:
        print(
            "Las etiquetas llevan descripciones y no pueden escribirse dentro del "
            "repositorio: " + ", ".join(str(target) for target in leaked),
            file=sys.stderr,
        )
        return 2

    print(
        f"Etiquetando {len(rows)} ofertas (split {args.split}, "
        f"concurrencia {args.concurrency}, reintentos {args.retries})."
    )
    started = time.monotonic()
    results = {}
    failures = 0
    with ThreadPoolExecutor(max_workers=args.concurrency) as executor:
        futures = {
            executor.submit(_label_row, row, schema, args, generate, labeler): row
            for row in rows
        }
        for future in as_completed(futures):
            row = futures[future]
            try:
                result = future.result()
            except Exception as exc:  # defensive: do not lose the row
                result = {
                    "sample_id": row["sample_id"],
                    "split": row.get("split"),
                    "description_hash": _description_hash(row),
                    "status": "error",
                    "attempts": 0,
                    "input_tokens": 0,
                    "output_tokens": 0,
                    "expected": None,
                    "errors": [f"unexpected: {type(exc).__name__}"],
                }
            results[row["sample_id"]] = (row, result)
            if result["status"] == "error":
                failures += 1
                reasons = ", ".join(result.get("errors") or ["unknown"])[:240]
                print(
                    f"{row['sample_id']}: error (intentos={result['attempts']}); "
                    f"{reasons}"
                )
            else:
                print(
                    f"{row['sample_id']}: {result['status']} "
                    f"(intentos={result['attempts']}, "
                    f"{result['input_tokens']}+{result['output_tokens']} tokens est.)"
                )

    ordered_results = [results[row["sample_id"]] for row in rows]

    labels_by_split = {}
    for row, result in ordered_results:
        if result["status"] == "error":
            continue
        labels_by_split.setdefault(row.get("split"), []).append(
            _label_record(result, row, labeler)
        )

    if args.output:
        labels = [
            _label_record(result, row, labeler)
            for row, result in ordered_results
            if result["status"] != "error"
        ]
        if args.dry_run:
            _write_jsonl(args.output, labels)
        else:
            _merge_labels(args.output, labels)
        outputs = [Path(args.output)]
    else:
        outputs = []
        defaults = _default_outputs(Path(args.input), args.split, args.dry_run)
        for split, records in labels_by_split.items():
            target = defaults.get(split) or (
                Path(args.input).parent / f"t02-labels-{split}.jsonl"
            )
            if args.dry_run:
                _write_jsonl(target, records)
            else:
                _merge_labels(target, records)
            outputs.append(target)

    manifest_rows = [
        _manifest_row(result, args, labeler) for _, result in ordered_results
    ]
    manifest_path = _manifest_path(args)
    if args.dry_run:
        _write_jsonl(manifest_path, manifest_rows)
    else:
        _merge_manifest(manifest_path, manifest_rows)
    outputs.append(manifest_path)

    total_cost = sum(
        labeling.estimate_cost_usd(result["input_tokens"], result["output_tokens"])
        for _, result in ordered_results
    )
    elapsed = time.monotonic() - started
    counts = {"ok": 0, "abstained": 0, "error": 0}
    for _, result in ordered_results:
        counts[result["status"]] = counts.get(result["status"], 0) + 1
    print(
        f"Resumen: {counts.get('ok', 0)} ok, {counts.get('abstained', 0)} abstenidas, "
        f"{counts.get('error', 0)} error; coste estimado {total_cost:.6f} USD; "
        f"{elapsed:.1f} s."
    )
    for output in outputs:
        print(f"Escrito: {output}")
    if failures:
        print(
            f"{failures} oferta(s) sin etiqueta válida; se reintentarán en otra pasada.",
            file=sys.stderr,
        )
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
