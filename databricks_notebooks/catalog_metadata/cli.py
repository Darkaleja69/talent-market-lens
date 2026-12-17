"""Command line for the versioned Unity Catalog metadata contract (offline).

Usage:
    python databricks_notebooks/catalog_metadata/cli.py validate --metadata-dir <dir> [--inventory <json>] [--catalog <name>]
    python databricks_notebooks/catalog_metadata/cli.py convergence --check <convergence.md> [--require-green]
    python databricks_notebooks/catalog_metadata/cli.py ddl --dry-run --metadata-dir <dir> [--inventory <json>] [--catalog <name>] [--json]
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from catalog_metadata import ddl, loader, validate  # noqa: E402


def _print_json(payload):
    text = json.dumps(payload, ensure_ascii=False, indent=2)
    try:
        print(text)
    except UnicodeEncodeError:
        print(json.dumps(payload, ensure_ascii=True, indent=2))


def _validate(args):
    try:
        report = validate.validate_directory(
            args.metadata_dir,
            inventory_path=args.inventory,
            catalog_name=args.catalog,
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
            "Metadatos válidos para "
            f"{summary.get('catalog')} ({summary.get('environment')}): "
            f"{summary.get('tables_described', 0)} tablas y "
            f"{summary.get('columns_described', 0)} columnas descritas; "
            f"{summary.get('tables_live', 0)} tablas y "
            f"{summary.get('columns_live', 0)} columnas vivas en el inventario.",
            file=sys.stderr,
        )
        return 0
    print(f"Metadatos inválidos: {len(report['errors'])} error(es).", file=sys.stderr)
    for error in report["errors"]:
        print(f"  - {error['path']}: {error['message']}", file=sys.stderr)
    return 1


def _convergence(args):
    try:
        result = validate.check_convergence(args.check, require_green=args.require_green)
    except (OSError, ValueError) as exc:
        print(f"No se pudo leer la matriz de convergencia: {exc}", file=sys.stderr)
        return 2
    _print_json(result)
    if result["ok"]:
        print(
            f"Convergencia válida: {result['rows']}/13 RF con comando, evidencia y estado.",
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
            args.metadata_dir,
            inventory_path=args.inventory,
            catalog_name=args.catalog,
        )
    except loader.LoadError as exc:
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
        f"DDL calculado para {report['catalog']} ({report['environment']}): "
        f"{report['changes']} cambio(s), {len(report['statements'])} sentencia(s).",
        file=sys.stderr,
    )
    return 0


def build_parser():
    parser = argparse.ArgumentParser(
        description="Catálogo de metadatos versionado de Unity Catalog (offline)."
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    validate_parser = subparsers.add_parser(
        "validate", help="valida forma, cobertura, contenido, tags y privacidad"
    )
    validate_parser.add_argument(
        "--metadata-dir", required=True, help="directorio con catalog.json y los 4 esquemas"
    )
    validate_parser.add_argument(
        "--inventory",
        help="inventario JSON de referencia (por defecto <metadata-dir>/inventory_reference.json)",
    )
    validate_parser.add_argument(
        "--catalog", help="catálogo del inventario a usar (por defecto el de referencia)"
    )
    validate_parser.set_defaults(func=_validate)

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
        help="calcula el DDL idempotente de comentarios y tags (solo dry-run offline)",
    )
    ddl_parser.add_argument(
        "--dry-run",
        action="store_true",
        required=True,
        help="calcula el diff sin aplicar cambios (único modo de la CLI offline)",
    )
    ddl_parser.add_argument(
        "--metadata-dir", required=True, help="directorio con catalog.json y los 4 esquemas"
    )
    ddl_parser.add_argument(
        "--inventory",
        help="inventario JSON de referencia (por defecto <metadata-dir>/inventory_reference.json)",
    )
    ddl_parser.add_argument(
        "--catalog", help="catálogo del inventario a usar (por defecto el de referencia)"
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
