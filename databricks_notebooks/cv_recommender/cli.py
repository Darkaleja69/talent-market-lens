"""Command line for the CV recommender contract and convergence matrix (offline).

Usage:
    python databricks_notebooks/cv_recommender/cli.py validate --config-dir <dir> [--artifact <recommender.json>] [--meta <meta.json>]
    python databricks_notebooks/cv_recommender/cli.py convergence --check <convergence.md> [--require-green] [--config-dir <dir>]
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from cv_recommender import contract, convergence  # noqa: E402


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
    return parser


def main(argv=None):
    args = build_parser().parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
