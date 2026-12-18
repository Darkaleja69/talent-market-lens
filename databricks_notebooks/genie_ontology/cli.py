"""Command line for the versioned Genie ontology contract (offline).

Usage:
    python databricks_notebooks/genie_ontology/cli.py validate --config-dir <dir> [--gold-metadata <json>] [--require-complete]
    python databricks_notebooks/genie_ontology/cli.py render --config-dir <dir> [--check]
    python databricks_notebooks/genie_ontology/cli.py ddl --dry-run --config-dir <dir> [--catalog <name>] [--gold-metadata <json>] [--json]
    python databricks_notebooks/genie_ontology/cli.py convergence --check <convergence.md> [--require-green]
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from genie_ontology import ddl, loader, model, render, validate  # noqa: E402


def _print_json(payload):
    text = json.dumps(payload, ensure_ascii=False, indent=2)
    try:
        print(text)
    except UnicodeEncodeError:
        print(json.dumps(payload, ensure_ascii=True, indent=2))


def _validate(args):
    try:
        report = validate.validate_directory(
            args.config_dir,
            gold_metadata_path=args.gold_metadata,
            require_complete=args.require_complete,
        )
    except loader.LoadError as exc:
        print(f"Validación imposible: {exc}", file=sys.stderr)
        return 2
    except OSError as exc:
        print(f"Validación imposible: no se pudo leer un fichero: {exc}", file=sys.stderr)
        return 2
    _print_json(report)
    if report["ok"]:
        summary = report["summary"]
        print(
            "Ontología válida: "
            f"{summary.get('metric_views', 0)} metric views, "
            f"{summary.get('benchmark_questions', 0)} preguntas de benchmark, "
            f"{len(summary.get('domains', []))} dominio(s) y "
            f"{len(summary.get('pages', []))} Page(s); "
            f"secciones presentes: {', '.join(summary.get('sections_present', [])) or 'ninguna'}; "
            f"pendientes: {', '.join(summary.get('sections_missing', [])) or 'ninguna'}.",
            file=sys.stderr,
        )
        for warning in report["warnings"]:
            print(f"  - aviso {warning['path']}: {warning['message']}", file=sys.stderr)
        return 0
    print(f"Ontología inválida: {len(report['errors'])} error(es).", file=sys.stderr)
    for error in report["errors"]:
        print(f"  - {error['path']}: {error['message']}", file=sys.stderr)
    return 1


def _render(args):
    try:
        bundle = loader.load_config_dir(args.config_dir)
    except loader.LoadError as exc:
        print(f"Render imposible: {exc}", file=sys.stderr)
        return 2
    except OSError as exc:
        print(f"Render imposible: no se pudo leer un fichero: {exc}", file=sys.stderr)
        return 2
    if not bundle.metric_views:
        print(
            "No hay metric views JSON que renderizar en "
            f"'{args.config_dir}/{model.METRIC_VIEWS_DIR}'.",
            file=sys.stderr,
        )
        return 1
    if args.check:
        errors = []
        validate.validate_metric_view_yaml_sync(
            bundle.metric_views,
            bundle.metric_view_yamls,
            bundle.metric_view_yaml_files,
            errors,
        )
        if errors:
            print(
                f"YAML versionado desincronizado: {len(errors)} problema(s).",
                file=sys.stderr,
            )
            for error in errors:
                print(f"  - {error['path']}: {error['message']}", file=sys.stderr)
            return 1
        print(
            f"YAML versionado sincronizado: {len(bundle.metric_views)} fichero(s).",
            file=sys.stderr,
        )
        return 0
    rendered = {}
    for stem in sorted(bundle.metric_views):
        try:
            rendered[stem] = render.render_versioned_metric_view(
                bundle.metric_views[stem]
            )
        except (KeyError, TypeError, ValueError) as exc:
            print(
                f"No se pudo renderizar la metric view '{stem}': {exc}",
                file=sys.stderr,
            )
            return 1
    target_dir = Path(args.config_dir) / model.METRIC_VIEWS_YAML_DIR
    try:
        target_dir.mkdir(parents=True, exist_ok=True)
        for stale in sorted(target_dir.glob(f"*{model.METRIC_VIEW_YAML_SUFFIX}")):
            if stale.stem not in rendered:
                stale.unlink()
        for stem in sorted(rendered):
            target = target_dir / f"{stem}{model.METRIC_VIEW_YAML_SUFFIX}"
            target.write_bytes(rendered[stem].encode("utf-8"))
    except OSError as exc:
        print(f"Render imposible: no se pudo escribir el YAML: {exc}", file=sys.stderr)
        return 2
    print(
        f"YAML versionado regenerado: {len(rendered)} fichero(s) en "
        f"'{model.METRIC_VIEWS_YAML_DIR}/' con catálogo "
        f"'{model.CATALOG_PLACEHOLDER}'.",
        file=sys.stderr,
    )
    return 0


def _convergence(args):
    try:
        result = validate.check_convergence(args.check, require_green=args.require_green)
    except (OSError, ValueError) as exc:
        print(f"No se pudo leer la matriz de convergencia: {exc}", file=sys.stderr)
        return 2
    _print_json(result)
    if result["ok"]:
        print(
            f"Convergencia válida: {result['rows']}/{len(model.REQUIRED_RFS)} "
            "RF con comando, evidencia y estado.",
            file=sys.stderr,
        )
        return 0
    if result["missing"]:
        print(f"RF sin fila: {', '.join(result['missing'])}", file=sys.stderr)
    for problem in result["invalid"]:
        print(f"  - {problem}", file=sys.stderr)
    return 1


def _ddl(args):
    try:
        report = ddl.build_plan_from_directory(
            args.config_dir,
            catalog=args.catalog,
            gold_metadata_path=args.gold_metadata,
        )
    except (loader.LoadError, ValueError) as exc:
        print(f"DDL imposible: {exc}", file=sys.stderr)
        return 2
    except OSError as exc:
        print(f"DDL imposible: no se pudo leer un fichero: {exc}", file=sys.stderr)
        return 2
    if not report["ok"]:
        if args.json_output:
            _print_json(report)
        print(
            f"DDL inválido: {len(report['errors'])} error(es); "
            "no se genera ninguna sentencia.",
            file=sys.stderr,
        )
        for error in report["errors"]:
            print(f"  - {error['path']}: {error['message']}", file=sys.stderr)
        return 1
    if args.json_output:
        _print_json(report)
    elif report["changes"] == 0:
        print("0 changes")
    else:
        for statement in report["statements"]:
            print(f"{statement};")
    print(
        f"DDL calculado (stub T-02) para {report['catalog']}: "
        f"{report['changes']} cambio(s), {len(report['statements'])} sentencia(s); "
        "no se aplica ningún cambio.",
        file=sys.stderr,
    )
    for warning in report.get("warnings", []):
        print(f"  - aviso {warning['path']}: {warning['message']}", file=sys.stderr)
    return 0


def build_parser():
    parser = argparse.ArgumentParser(
        description="Ontología versionada de Genie: metric views, certificación, dominios/Pages, agentes y benchmark (offline)."
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    validate_parser = subparsers.add_parser(
        "validate",
        help="valida forma, cobertura, referencias gold, sinónimos, privacidad, certificación y benchmark",
    )
    validate_parser.add_argument(
        "--config-dir",
        required=True,
        help="directorio de configuración (p. ej. databricks_notebooks/genie_ontology o un fixture)",
    )
    validate_parser.add_argument(
        "--gold-metadata",
        help="inventario gold offline (por defecto catalog_metadata/metadata/gold.json)",
    )
    validate_parser.add_argument(
        "--require-complete",
        action="store_true",
        help="exige que todas las secciones del contrato existan (validación final)",
    )
    validate_parser.set_defaults(func=_validate)

    render_parser = subparsers.add_parser(
        "render",
        help="regenera o comprueba los YAML versionados de metric_views/yaml/",
    )
    render_parser.add_argument(
        "--config-dir",
        required=True,
        help="directorio de configuración con metric_views/*.json",
    )
    render_parser.add_argument(
        "--check",
        action="store_true",
        help="comprueba que el YAML versionado coincide con el render sin escribir",
    )
    render_parser.set_defaults(func=_render)

    convergence_parser = subparsers.add_parser(
        "convergence", help="comprueba la matriz RF -> comando -> evidencia -> estado"
    )
    convergence_parser.add_argument(
        "--check", required=True, metavar="MATRIZ", help="ruta a convergence.md"
    )
    convergence_parser.add_argument(
        "--require-green",
        action="store_true",
        help="exige que todas las filas estén en Verde o Desviación aprobada",
    )
    convergence_parser.set_defaults(func=_convergence)

    ddl_parser = subparsers.add_parser(
        "ddl",
        help="calcula el plan DDL idempotente (stub T-02: dry-run vacío, 0 cambios)",
    )
    ddl_parser.add_argument(
        "--dry-run",
        action="store_true",
        required=True,
        help="calcula el diff sin aplicar cambios (único modo de la CLI offline)",
    )
    ddl_parser.add_argument(
        "--config-dir",
        required=True,
        help="directorio de configuración (p. ej. databricks_notebooks/genie_ontology o un fixture)",
    )
    ddl_parser.add_argument(
        "--catalog",
        default=None,
        help="catálogo destino (por defecto job_offers)",
    )
    ddl_parser.add_argument(
        "--gold-metadata",
        help="inventario gold offline (por defecto catalog_metadata/metadata/gold.json)",
    )
    ddl_parser.add_argument(
        "--json",
        action="store_true",
        dest="json_output",
        help="imprime el informe estructurado en JSON en lugar de las sentencias SQL",
    )
    ddl_parser.set_defaults(func=_ddl)
    return parser


def _configure_streams():
    """Avoid UnicodeEncodeError tracebacks on narrow console encodings."""
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is None:
            continue
        try:
            reconfigure(errors="replace")
        except (OSError, ValueError):
            pass


def main(argv=None):
    _configure_streams()
    args = build_parser().parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
