"""Command line for the governed AI extraction contract (offline, contract v1).

Usage:
    python databricks_notebooks/ai_extraction/cli.py contract --check
    python databricks_notebooks/ai_extraction/cli.py validate --input <jsonl> --report <out>
    python databricks_notebooks/ai_extraction/cli.py eval --gold <jsonl> --predictions <jsonl> --split test --report <out>
    python databricks_notebooks/ai_extraction/cli.py cost --pending N --input-tokens N --output-tokens N --model M
    python databricks_notebooks/ai_extraction/cli.py convergence --check <convergence.md>
    python databricks_notebooks/ai_extraction/cli.py docs --check
    python databricks_notebooks/ai_extraction/cli.py metrics --last
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from ai_extraction import contract, cost, governance, metrics as metrics_module, validate  # noqa: E402
from ai_extraction import eval as evaluation  # noqa: E402


def _print_json(payload):
    text = json.dumps(payload, ensure_ascii=False, indent=2)
    try:
        print(text)
    except UnicodeEncodeError:
        print(json.dumps(payload, ensure_ascii=True, indent=2))


def _write_json(path, payload):
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )


def _read_jsonl(path):
    records = []
    with Path(path).open("r", encoding="utf-8-sig") as handle:
        for number, line in enumerate(handle, start=1):
            line = line.strip()
            if not line:
                continue
            try:
                records.append(validate.loads_strict(line))
            except ValueError as exc:
                raise ValueError(f"línea {number} de {path} no es JSON válido: {exc}") from exc
    return records


def _contract(args):
    errors = contract.validate_contract()
    try:
        summary = contract.contract_summary()
    except (OSError, ValueError) as exc:
        summary = {}
        errors = errors + [f"no se pudo resumir el contrato: {exc}"]
    payload = {"status": "ok" if not errors else "error", **summary, "errors": errors}
    _print_json(payload)
    if errors:
        print(f"Contrato inválido: {len(errors)} problema(s).", file=sys.stderr)
        return 1
    print(
        "Contrato válido: "
        f"prompt {contract.PROMPT_VERSION}, esquema {contract.SCHEMA_VERSION}, "
        f"modelo {contract.MODEL}.",
        file=sys.stderr,
    )
    return 0


def _validate(args):
    schema = None
    try:
        if args.schema:
            schema = validate.loads_strict(Path(args.schema).read_text(encoding="utf-8-sig"))
        records = _read_jsonl(args.input)
    except (OSError, ValueError) as exc:
        print(f"Validación imposible: {exc}", file=sys.stderr)
        return 2
    results = []
    for record in records:
        description = record.get("description")
        if not isinstance(description, str) or not description.strip():
            description = record.get("description_clean")
        if not isinstance(description, str) or not description.strip():
            result = {
                "status": "invalid",
                "errors": [{"path": "root", "error": "missing_description"}],
                "value_count": 0,
                "invalid_value_count": 0,
                "abstained_fields": [],
            }
        else:
            result = validate.validate_extraction(
                record.get("extraction"), description=description, schema=schema
            )
        result["sample_id"] = record.get("sample_id")
        results.append(result)
    summary = validate.summarize(results)
    payload = {
        "check": "validate",
        "status": "ok" if summary["counts"]["invalid"] == 0 else "error",
        **summary,
        "samples": results,
    }
    if args.report:
        _write_json(args.report, payload)
    print(
        "Validación: "
        f"{summary['counts']['ok']} ok, {summary['counts']['abstained']} abstenidas, "
        f"{summary['counts']['invalid']} inválidas, "
        f"{summary['invalid_values']}/{summary['values']} valores sin evidencia válida."
    )
    return 0 if summary["counts"]["invalid"] == 0 else 1


def _eval(args):
    try:
        report = evaluation.evaluate_files(
            args.gold, args.predictions, split=args.split, thresholds_path=args.thresholds
        )
    except (OSError, ValueError) as exc:
        print(f"Evaluación imposible: {exc}", file=sys.stderr)
        return 2
    if args.report:
        _write_json(args.report, report)
    metrics = report["metrics"]
    print(
        f"Evaluación split {report['split']}: {report['samples']} muestras, "
        f"evidencia {report['evidence_check']}."
    )
    if report["evidence_check"] != "substring":
        print(
            "[NO VERIFICADO] el gold no trae descripción para todas las muestras: "
            "validez de evidencia y alucinación no se pueden medir por subcadena."
        )
    for key in (
        "schema_valid_rate",
        "evidence_valid_rate",
        "hallucination_rate",
        "skills_f1",
        "skills_must_f1",
        "coverage",
    ):
        print(f"  {key}: {metrics.get(key)}")
    if report["passed"]:
        print("Todos los umbrales se cumplen.")
        return 0
    print(f"Umbrales incumplidos: {len(report['failures'])}")
    for failure in report["failures"]:
        print(
            f"  {failure['metric']}: {failure['value']} "
            f"(exigido {failure['reason']})"
        )
    return 1


def _cost(args):
    try:
        result = cost.estimate(
            pending=args.pending,
            input_tokens=args.input_tokens,
            output_tokens=args.output_tokens,
            model=args.model,
            cap_run_eur=args.cap_run_eur,
            cap_month_eur=args.cap_month_eur,
            month_to_date_eur=args.month_to_date_eur,
            usd_per_eur=args.usd_per_eur,
        )
    except ValueError as exc:
        print(f"Coste no calculable: {exc}", file=sys.stderr)
        return 2
    _print_json(result)
    print(
        f"Coste estimado {result['estimated_cost_eur']:.4f} € para "
        f"{result['pending']} descripciones; caben {result['max_descriptions']} "
        f"({result['reason']}), {result['queued']} en cola."
    )
    return 1 if result["hard_stop"] else 0


def _convergence(args):
    try:
        result = governance.check_convergence(args.check, require_green=args.require_green)
    except (OSError, ValueError) as exc:
        print(f"No se pudo leer la matriz: {exc}", file=sys.stderr)
        return 2
    _print_json(result)
    if result["ok"]:
        print(f"Convergencia completa: {result['rows']}/14 RF con estado y evidencia.")
        return 0
    if result["missing"]:
        print(f"RF sin fila: {', '.join(result['missing'])}", file=sys.stderr)
    for problem in result["invalid"]:
        print(f"  {problem}", file=sys.stderr)
    return 1


def _docs(args):
    result = governance.check_docs(args.root)
    _print_json(result)
    missing = [check["path"] for check in result["checks"] if check["status"] != "ok"]
    if missing:
        print("[NO VERIFICADO] documentación pendiente (T-13):")
        for path in missing:
            print(f"  [NO VERIFICADO] {path}")
        return 1
    print("Documentación de RF-13 presente.")
    return 0


def _metrics(args):
    if not args.last:
        print("metrics: usa --last para leer la última fila y su muestra.", file=sys.stderr)
        return 2
    if args.input:
        path = Path(args.input)
    else:
        env_path = os.environ.get("AI_METRICS_LAST", "").strip()
        if env_path:
            path = Path(env_path)
        else:
            path = (
                Path(__file__).resolve().parents[2]
                / "specs"
                / "013-Governed-AI-Extraction"
                / "evidence"
                / "t09-last-run.json"
            )
    if not path.is_file():
        message = (
            "metrics --last no hay snapshot de la última ejecución; "
            "pasa --input <json> o define AI_METRICS_LAST (el notebook "
            "sync_extraction escribe ops.ai_extraction_runs y ops.ai_review)."
        )
        print("Pendiente: " + message, file=sys.stderr)
        return 3
    try:
        payload = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError) as exc:
        print(f"metrics --last no pudo leer el snapshot: {exc}", file=sys.stderr)
        return 2
    if not isinstance(payload, dict):
        print("metrics --last: el snapshot debe ser un objeto JSON {run, sample}.", file=sys.stderr)
        return 2
    run = payload.get("run") if isinstance(payload.get("run"), dict) else {}
    sample = [
        row for row in (payload.get("sample") if isinstance(payload.get("sample"), list) else [])
        if isinstance(row, dict)
    ]
    check = metrics_module.build_run_check(
        run, cap_run_eur=args.cap_run_eur
    )
    distinct_sample = len(
        {row.get("sample_key") for row in sample if row.get("sample_key")}
    )
    stored_count = run.get("sample_review_count")
    try:
        stored_count = None if stored_count is None else int(stored_count)
    except (TypeError, ValueError):
        stored_count = None
    sample_count = stored_count if stored_count else distinct_sample
    mismatch = (
        stored_count is not None
        and distinct_sample > 0
        and stored_count != distinct_sample
    )
    result = {
        "run": run,
        "check": check,
        "sample_review_count": int(sample_count or 0),
        "sample_review_count_stored": stored_count,
        "sample_review_count_mismatch": mismatch,
        "sample_rows": len(sample),
        "sample": sample,
    }
    _print_json(result)
    return 0 if check["ok"] else 1


def build_parser():
    parser = argparse.ArgumentParser(
        description="Contrato de extracción gobernada con IA (offline, contrato v1)."
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    contract_parser = subparsers.add_parser("contract", help="valida versiones y artefactos")
    contract_parser.add_argument("--check", action="store_true", help="solo validar y salir")
    contract_parser.set_defaults(func=_contract)

    validate_parser = subparsers.add_parser(
        "validate", help="valida extracciones y su evidencia"
    )
    validate_parser.add_argument("--input", required=True, help="JSONL con description y extraction")
    validate_parser.add_argument("--report", help="JSON de salida")
    validate_parser.add_argument("--schema", help="esquema alternativo (por defecto schema_v1.json)")
    validate_parser.set_defaults(func=_validate)

    eval_parser = subparsers.add_parser("eval", help="mide contra el gold set y los umbrales")
    eval_parser.add_argument("--gold", required=True, help="gold set JSONL")
    eval_parser.add_argument("--predictions", required=True, help="predicciones JSONL")
    eval_parser.add_argument("--split", default="test", help="split a evaluar (por defecto test)")
    eval_parser.add_argument("--thresholds", help="thresholds JSON (por defecto thresholds_v1.json)")
    eval_parser.add_argument("--report", help="JSON de salida")
    eval_parser.set_defaults(func=_eval)

    cost_parser = subparsers.add_parser("cost", help="estima coste y hard stop")
    cost_parser.add_argument("--pending", required=True, type=int, help="descripciones pendientes")
    cost_parser.add_argument("--input-tokens", required=True, type=int, help="tokens de entrada por descripción")
    cost_parser.add_argument("--output-tokens", required=True, type=int, help="tokens de salida por descripción")
    cost_parser.add_argument("--model", required=True, help="gpt-oss-20b, gpt-oss-120b, llama-3.3-70b, llama-3.1-8b")
    cost_parser.add_argument("--cap-run-eur", type=float, default=cost.DEFAULT_CAP_RUN_EUR)
    cost_parser.add_argument("--cap-month-eur", type=float, default=cost.DEFAULT_CAP_MONTH_EUR)
    cost_parser.add_argument("--month-to-date-eur", type=float, default=0.0)
    cost_parser.add_argument("--usd-per-eur", type=float, default=cost.DEFAULT_USD_PER_EUR)
    cost_parser.set_defaults(func=_cost)

    convergence_parser = subparsers.add_parser(
        "convergence", help="comprueba la matriz RF → comando → evidencia → estado"
    )
    convergence_parser.add_argument("--check", required=True, metavar="MATRIZ", help="convergence.md")
    convergence_parser.add_argument(
        "--require-green", action="store_true", help="exige Verde o Desviación aprobada"
    )
    convergence_parser.set_defaults(func=_convergence)

    docs_parser = subparsers.add_parser("docs", help="comprueba la documentación de RF-13")
    docs_parser.add_argument("--check", action="store_true", help="solo comprobar")
    docs_parser.add_argument("--root", help="raíz del repositorio (por defecto, la del paquete)")
    docs_parser.set_defaults(func=_docs)

    metrics_parser = subparsers.add_parser("metrics", help="métricas de ejecución (T-09)")
    metrics_parser.add_argument("--last", action="store_true", help="última fila de ops.ai_extraction_runs")
    metrics_parser.add_argument("--input", help="snapshot JSON {run, sample} exportado de ops.ai_extraction_runs/ops.ai_review")
    metrics_parser.add_argument("--cap-run-eur", type=float, default=metrics_module.DEFAULT_CAP_RUN_EUR)
    metrics_parser.set_defaults(func=_metrics)
    return parser


def main(argv=None):
    args = build_parser().parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
