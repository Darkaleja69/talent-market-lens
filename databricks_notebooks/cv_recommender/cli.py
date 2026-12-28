"""Command line for the CV recommender contract, evaluation and convergence (offline).

Usage:
    python databricks_notebooks/cv_recommender/cli.py validate --config-dir <dir> [--artifact <recommender.json>] [--meta <meta.json>]
    python databricks_notebooks/cv_recommender/cli.py convergence --check <convergence.md> [--require-green] [--config-dir <dir>]
    python databricks_notebooks/cv_recommender/cli.py eval --bank <dir> --artifact <recommender.json> [--thresholds <json>] [--require-thresholds] [--report <report.json>]
    python databricks_notebooks/cv_recommender/cli.py rollback --version <v> --storage-root <dir> --config-dir <dir> --export-prefix <prefix> [--json]
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from cv_recommender import contract, convergence, evaluate, publish, schema, taxonomy  # noqa: E402


def _read_json_object(path):
    raw = Path(path).read_bytes()
    payload = contract.loads_strict(raw.decode("utf-8-sig"))
    if not isinstance(payload, dict):
        raise ValueError(f"{Path(path).name} debe ser un objeto JSON")
    return payload, raw


def _validate(args):
    if args.meta and not args.artifact:
        print("Validación imposible: --meta requiere --artifact.", file=sys.stderr)
        return 2
    try:
        config = contract.load_config(args.config_dir)
    except (OSError, ValueError) as exc:
        print(f"Validación imposible: no se pudo leer la configuración: {exc}", file=sys.stderr)
        return 2
    findings = []
    checked = 0
    config_errors = contract.validate_config(config)
    if config_errors:
        findings.extend(f"config/contract_v1.json: {error}" for error in config_errors)
    if not config_errors:
        if args.artifact:
            try:
                artifact, raw_bytes = _read_json_object(args.artifact)
                meta = None
                if args.meta:
                    meta, _ = _read_json_object(args.meta)
            except (OSError, ValueError) as exc:
                print(f"Validación imposible: {exc}", file=sys.stderr)
                return 2
            if meta is not None:
                errors = contract.validate_pair(
                    artifact, meta, raw_bytes, config, today=None
                )
                label = f"{Path(args.artifact).name} + {Path(args.meta).name}"
            else:
                errors = contract.validate_artifact(
                    artifact, config, raw_bytes=raw_bytes, today=None
                )
                label = Path(args.artifact).name
            checked += 1
            findings.extend(f"{label}: {error}" for error in errors)
        else:
            valid_dir = Path(args.config_dir) / "fixtures" / "valid"
            artifact_path = valid_dir / "recommender.json"
            meta_path = valid_dir / "meta.json"
            try:
                artifact, raw_bytes = _read_json_object(artifact_path)
                meta = None
                if meta_path.is_file():
                    meta, _ = _read_json_object(meta_path)
            except (OSError, ValueError) as exc:
                print(f"Validación imposible: {exc}", file=sys.stderr)
                return 2
            if meta is not None:
                errors = contract.validate_pair(
                    artifact, meta, raw_bytes, config, today=None
                )
                label = "fixtures/valid/recommender.json + fixtures/valid/meta.json"
            else:
                errors = contract.validate_artifact(
                    artifact, config, raw_bytes=raw_bytes, today=None
                )
                label = "fixtures/valid/recommender.json"
            checked += 1
            findings.extend(f"{label}: {error}" for error in errors)
    if findings:
        print(f"Contrato inválido: {len(findings)} hallazgo(s).")
        for finding in findings:
            print(f"  - {finding}")
        return 1
    summary = contract.config_summary(config)
    print(
        "Contrato válido: "
        f"schema_version={summary['schema_version']}, "
        f"artifact_max_bytes={summary['artifact_max_bytes']}, "
        f"meta_max_bytes={summary['meta_max_bytes']}, "
        f"ops={summary['ops_table']}; "
        f"{checked} fixture(s) o artefacto(s) validado(s)."
    )
    return 0


def _convergence(args):
    required_rfs = None
    if args.config_dir:
        try:
            config = contract.load_config(args.config_dir)
        except (OSError, ValueError) as exc:
            print(
                f"Convergencia imposible: no se pudo leer la configuración: {exc}",
                file=sys.stderr,
            )
            return 2
        config_errors = contract.validate_config(config)
        if config_errors:
            print(
                f"Convergencia imposible: configuración inválida ({len(config_errors)} hallazgo(s)).",
                file=sys.stderr,
            )
            for error in config_errors:
                print(f"  - {error}", file=sys.stderr)
            return 2
        required_rfs = config.get("required_rfs")
    try:
        result = convergence.check_convergence(
            args.check,
            require_green=args.require_green,
            required_rfs=required_rfs,
        )
    except (OSError, ValueError) as exc:
        print(f"No se pudo leer la matriz: {exc}", file=sys.stderr)
        return 2
    states = ", ".join(f"{state}={count}" for state, count in sorted(result["by_status"].items()))
    if result["ok"]:
        print(
            f"Matriz de convergencia válida: {result['rows']} RF "
            f"({states or 'sin filas'})."
        )
        return 0
    print(f"Matriz de convergencia con problemas: {len(result['invalid'])} hallazgo(s).")
    if result["missing"]:
        print(f"  - RF sin fila: {', '.join(result['missing'])}")
    for problem in result["invalid"]:
        print(f"  - {problem}")
    return 1


def _eval(args):
    def impossible(message):
        print(f"Evaluación imposible: {message}", file=sys.stderr)
        return 2

    try:
        contract_config = contract.load_config(contract.PACKAGE_DIR)
    except (OSError, ValueError) as exc:
        return impossible(f"no se pudo leer la configuración del contrato: {exc}")
    contract_errors = contract.validate_config(contract_config)
    if contract_errors:
        print(
            "Evaluación imposible: configuración del contrato inválida "
            f"({len(contract_errors)} hallazgo(s)).",
            file=sys.stderr,
        )
        for error in contract_errors:
            print(f"  - {error}", file=sys.stderr)
        return 2
    try:
        if args.thresholds:
            thresholds, _ = _read_json_object(args.thresholds)
            threshold_errors = evaluate.validate_thresholds_config(
                thresholds, Path(args.thresholds).name
            )
            if threshold_errors:
                print(
                    "Evaluación imposible: umbrales inválidos "
                    f"({len(threshold_errors)} hallazgo(s)).",
                    file=sys.stderr,
                )
                for error in threshold_errors:
                    print(f"  - {error}", file=sys.stderr)
                return 2
        else:
            thresholds = evaluate.get_default_thresholds_config()
    except (OSError, ValueError) as exc:
        return impossible(f"no se pudieron cargar los umbrales: {exc}")
    try:
        bank = evaluate.load_bank(args.bank)
    except (OSError, ValueError) as exc:
        return impossible(str(exc))
    try:
        artifact, raw_bytes = _read_json_object(args.artifact)
    except (OSError, ValueError) as exc:
        return impossible(f"no se pudo leer el artefacto: {exc}")
    artifact_errors = contract.validate_artifact(
        artifact, contract_config, raw_bytes=raw_bytes, today=None
    )
    if artifact_errors:
        print(
            "Evaluación imposible: artefacto inválido contra el contrato "
            f"({len(artifact_errors)} hallazgo(s)).",
            file=sys.stderr,
        )
        for error in artifact_errors:
            print(f"  - {error}", file=sys.stderr)
        return 2
    try:
        loaded_taxonomy = taxonomy.load_taxonomy()
    except (OSError, ValueError) as exc:
        return impossible(f"no se pudo cargar la taxonomía: {exc}")
    try:
        outcome = evaluate.evaluate_bank(bank, artifact, loaded_taxonomy, thresholds)
    except (ValueError, TypeError) as exc:
        return impossible(str(exc))
    report = outcome.report
    report_errors = schema.validate_eval_report(report)
    if report_errors:
        return impossible(
            "el informe de evaluación no cumple el esquema: " + "; ".join(report_errors)
        )
    if args.report:
        try:
            rendered = (
                json.dumps(
                    report, sort_keys=True, indent=2, ensure_ascii=False, allow_nan=False
                )
                + "\n"
            )
            Path(args.report).write_text(rendered, encoding="utf-8", newline="\n")
        except (OSError, ValueError) as exc:
            return impossible(f"no se pudo escribir el informe: {exc}")
    details = outcome.details
    metrics_text = ", ".join(
        f"{key}={value}" for key, value in sorted(report["metrics"].items())
    )
    header = (
        f"model_version={report['model_version']}, data_date={report['data_date']}, "
        f"bank_version={report['bank_version']}, "
        f"thresholds_version={report['thresholds_version']}"
    )
    if report["passed"]:
        print(
            f"Evaluación válida: {header}; {details['retrieval_queries']} consultas de "
            f"recuperación ({details['signal_queries']} de banco + "
            f"{details['holdout_queries']} holdout), {details['cases_total']} casos de "
            "abstención; umbrales cumplidos."
        )
    else:
        print(
            f"Evaluación válida: {header}; umbrales no cumplidos "
            f"({len(report['failures'])} fallo(s))."
        )
        for failure in report["failures"]:
            print(f"  - {failure}")
    print(f"Métricas: {metrics_text}")
    if args.require_thresholds and not report["passed"]:
        return 1
    return 0


def _rollback(args):
    try:
        config = contract.load_config(args.config_dir)
    except (OSError, ValueError) as exc:
        print(
            "Rollback imposible: no se pudo leer la configuración "
            f"({type(exc).__name__}).",
            file=sys.stderr,
        )
        return 2
    config_errors = contract.validate_config(config)
    if config_errors:
        print(
            "Rollback imposible: configuración del contrato inválida "
            f"({len(config_errors)} hallazgo(s)).",
            file=sys.stderr,
        )
        for error in config_errors:
            print(f"  - {error}", file=sys.stderr)
        return 2
    try:
        publish.versioned_artifact_path(config, args.version)
        publish.normalize_export_prefix(args.export_prefix)
        storage = publish.FileSystemPublicationStorage(args.storage_root)
    except publish.PublishError as exc:
        print(f"Rollback imposible: {exc}", file=sys.stderr)
        return 2
    try:
        outcome = publish.rollback_to_version(
            args.version,
            storage=storage,
            config=config,
            export_prefix=args.export_prefix,
            alias_setter=None,
        )
    except publish.PublishError as exc:
        print(f"Rollback rechazado: {exc}", file=sys.stderr)
        return 1
    except Exception as exc:
        print(
            f"Rollback rechazado: error interno ({type(exc).__name__})", file=sys.stderr
        )
        return 1
    if args.json:
        print(
            json.dumps(
                outcome.to_dict(),
                sort_keys=True,
                ensure_ascii=False,
                allow_nan=False,
            )
        )
        return 0
    print(
        "Rollback completado: "
        f"versión={outcome.model_version}, data_date={outcome.data_date}, "
        f"content_sha256={outcome.content_sha256}; "
        f"copia pública actualizada={'sí' if outcome.public_updated else 'no'}, "
        f"latest actualizado={'sí' if outcome.latest_updated else 'no'} "
        f"(repuesto={'sí' if outcome.latest_recreated else 'no'}), "
        f"versión previa en latest={outcome.previous_version or 'ninguna'}; "
        "alias champion=omitido (solo disponible en el clúster)."
    )
    return 0


def build_parser():
    parser = argparse.ArgumentParser(
        description="Contrato de artefacto y convergencia del recomendador de CVs (offline)."
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    validate_parser = subparsers.add_parser(
        "validate", help="valida la configuración y los artefactos del recomendador"
    )
    validate_parser.add_argument(
        "--config-dir",
        required=True,
        help="directorio del paquete con config/contract_v1.json",
    )
    validate_parser.add_argument("--artifact", help="recommender.json a validar")
    validate_parser.add_argument("--meta", help="meta.json del artefacto (junto con --artifact)")
    validate_parser.set_defaults(func=_validate)

    convergence_parser = subparsers.add_parser(
        "convergence", help="comprueba la matriz RF -> comando -> evidencia -> estado"
    )
    convergence_parser.add_argument(
        "--check", required=True, metavar="MATRIZ", help="convergence.md"
    )
    convergence_parser.add_argument(
        "--require-green",
        action="store_true",
        help="exige Verde o Desviación aprobada en todas las filas",
    )
    convergence_parser.add_argument(
        "--config-dir",
        help="directorio con config/contract_v1.json para los RF requeridos",
    )
    convergence_parser.set_defaults(func=_convergence)

    eval_parser = subparsers.add_parser(
        "eval",
        help="evalúa el recomendador offline contra el banco sintético y los umbrales",
    )
    eval_parser.add_argument(
        "--bank",
        required=True,
        help="directorio del banco sintético (manifest.json y CV listados)",
    )
    eval_parser.add_argument("--artifact", required=True, help="recommender.json a evaluar")
    eval_parser.add_argument(
        "--thresholds",
        help="JSON de umbrales (por defecto config/thresholds_v1.json del paquete)",
    )
    eval_parser.add_argument(
        "--require-thresholds",
        action="store_true",
        help="sale con código 1 si no se cumplen los umbrales",
    )
    eval_parser.add_argument(
        "--report", help="ruta donde escribir el informe de evaluación JSON"
    )
    eval_parser.set_defaults(func=_eval)

    rollback_parser = subparsers.add_parser(
        "rollback",
        help="republica una versión versionada como campeón (copia pública y latest)",
    )
    rollback_parser.add_argument(
        "--version", required=True, help="versión vYYYYMMDD-xxxxxxxx a restaurar"
    )
    rollback_parser.add_argument(
        "--storage-root",
        required=True,
        help="directorio raíz del almacén local con gold/recommender_model y export",
    )
    rollback_parser.add_argument(
        "--config-dir",
        required=True,
        help="directorio del paquete con config/contract_v1.json",
    )
    rollback_parser.add_argument(
        "--export-prefix",
        required=True,
        help="prefijo relativo de la copia pública (p. ej. gold/web_export_dev)",
    )
    rollback_parser.add_argument(
        "--json",
        action="store_true",
        help="emite el resultado del rollback como JSON",
    )
    rollback_parser.set_defaults(func=_rollback)
    return parser


def main(argv=None):
    args = build_parser().parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
