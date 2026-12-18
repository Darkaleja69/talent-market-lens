"""Command line for the versioned Genie ontology contract.

``validate``, ``render`` and ``convergence`` are fully offline. ``ddl --dry-run``
reads the live state read-only: either from a JSON snapshot (``--live-state``,
no network) or from the Databricks CLI REST reads (no SQL warehouse).

Usage:
    python databricks_notebooks/genie_ontology/cli.py validate --config-dir <dir> [--gold-metadata <json>] [--require-complete]
    python databricks_notebooks/genie_ontology/cli.py render --config-dir <dir> [--check]
    python databricks_notebooks/genie_ontology/cli.py agents --config-dir <dir> --catalog <catalog|all> [--check]
    python databricks_notebooks/genie_ontology/cli.py ddl --dry-run --config-dir <dir> [--catalog <name>] [--gold-metadata <json>] [--live-state <json>] [--profile <name>] [--json]
    python databricks_notebooks/genie_ontology/cli.py convergence --check <convergence.md> [--require-green]
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from genie_ontology import agent_space, ddl, loader, model, render, validate  # noqa: E402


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


def _agents(args):
    try:
        bundle = loader.load_config_dir(args.config_dir)
        gold_metadata = loader.load_gold_metadata()
        report = validate.validate_bundle(bundle, gold_metadata, require_complete=False)
        if not report["ok"]:
            print(
                "Espacios del agente imposibles: la configuración tiene "
                f"{len(report['errors'])} error(es).",
                file=sys.stderr,
            )
            for error in report["errors"]:
                print(f"  - {error['path']}: {error['message']}", file=sys.stderr)
            return 1
        raw_catalog = args.catalog
        if raw_catalog == "all":
            catalogs = sorted({model.DEV_CATALOG, model.DEFAULT_CATALOG})
        else:
            agent_space.validate_catalog_name(raw_catalog)
            catalogs = [raw_catalog]
        rendered = {}
        for catalog in catalogs:
            space = agent_space.build_space_from_bundle(bundle, catalog)
            problems = agent_space.check_serialized_space(space, expected_catalog=catalog)
            if problems:
                print(
                    f"Espacio del agente inválido para '{catalog}':",
                    file=sys.stderr,
                )
                for problem in problems:
                    print(f"  - {problem}", file=sys.stderr)
                return 1
            rendered[catalog] = agent_space.render_serialized_space(space)
    except (loader.LoadError, ValueError) as exc:
        print(f"Espacios del agente imposibles: {exc}", file=sys.stderr)
        return 2
    except OSError as exc:
        print(
            "Espacios del agente imposibles: no se pudo leer un fichero: " + str(exc),
            file=sys.stderr,
        )
        return 2

    if args.check:
        mismatches = []
        for catalog in sorted(rendered):
            target = agent_space.space_file_path(args.config_dir, catalog)
            label = f"{model.AGENT_SPACES_DIR}/{target.name}"
            if not target.is_file():
                mismatches.append(
                    (
                        label,
                        f"falta el espacio del agente versionado de '{catalog}' "
                        "(regenerar con cli.py agents)",
                    )
                )
                continue
            try:
                existing = target.read_text(encoding="utf-8-sig")
            except (OSError, UnicodeError) as exc:
                print(
                    f"Espacios del agente imposibles: no se pudo leer '{target}': {exc}",
                    file=sys.stderr,
                )
                return 2
            if agent_space.normalize_space_text(existing) != agent_space.normalize_space_text(
                rendered[catalog]
            ):
                mismatches.append(
                    (
                        label,
                        "el espacio del agente versionado no coincide con la "
                        "configuración de agents/ (regenerar con cli.py agents)",
                    )
                )
        if mismatches:
            print(
                f"Espacios del agente desincronizados: {len(mismatches)} problema(s).",
                file=sys.stderr,
            )
            for path, message in mismatches:
                print(f"  - {path}: {message}", file=sys.stderr)
            return 1
        print(
            f"Espacios del agente sincronizados: {len(rendered)} fichero(s).",
            file=sys.stderr,
        )
        return 0

    target_dir = Path(args.config_dir) / model.AGENT_SPACES_DIR
    try:
        target_dir.mkdir(parents=True, exist_ok=True)
        for catalog in sorted(rendered):
            target = agent_space.space_file_path(args.config_dir, catalog)
            target.write_bytes(rendered[catalog].encode("utf-8"))
    except OSError as exc:
        print(
            f"Espacios del agente imposibles: no se pudo escribir el fichero: {exc}",
            file=sys.stderr,
        )
        return 2
    print(
        f"Espacios del agente regenerados: {len(rendered)} fichero(s) en "
        f"'{model.AGENT_SPACES_DIR}/' ({', '.join(sorted(rendered))}).",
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


def _run_databricks_json(args, profile=None):
    """Run a read-only Databricks CLI command and parse its JSON output."""
    command = ["databricks", *args]
    if profile:
        command += ["--profile", profile]
    if args and args[0] != "api":
        command += ["-o", "json"]
    try:
        completed = subprocess.run(
            command,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=120,
        )
    except FileNotFoundError as exc:
        raise RuntimeError(
            "no se encontró el CLI 'databricks' para leer el estado vivo; "
            "usa --live-state <json> o instala/autentica el CLI"
        ) from exc
    except subprocess.TimeoutExpired as exc:
        raise RuntimeError(
            "timeout leyendo el estado vivo con el CLI de Databricks"
        ) from exc
    if completed.returncode != 0:
        return None, (completed.stderr or completed.stdout or "").strip()
    text = (completed.stdout or "").strip()
    if not text:
        return {}, ""
    try:
        return json.loads(text), ""
    except ValueError as exc:
        raise RuntimeError(
            f"salida JSON inválida de 'databricks {args[0]}'"
        ) from exc


def _is_not_found_error(error_text):
    folded = (error_text or "").lower()
    return any(
        token in folded
        for token in (
            "does not exist",
            "doesn't exist",
            "not found",
            "no such",
            "404",
        )
    )


def _resolve_profile(profile):
    """Resolve the Databricks CLI profile without reading or exposing credentials."""
    if profile:
        return profile
    for env_name in ("DATABRICKS_CONFIG_PROFILE", "DATABRICKS_PROFILE"):
        value = (os.environ.get(env_name) or "").strip()
        if value:
            return value
    try:
        completed = subprocess.run(
            ["databricks", "auth", "profiles", "-o", "json"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=30,
        )
    except (FileNotFoundError, subprocess.TimeoutExpired):
        return None
    if completed.returncode != 0:
        return None
    try:
        payload = json.loads(completed.stdout or "{}")
    except ValueError:
        return None
    profiles = payload.get("profiles") if isinstance(payload, dict) else None
    valid = [
        item.get("name")
        for item in profiles or []
        if isinstance(item, dict) and item.get("valid") is True and isinstance(item.get("name"), str)
    ]
    if len(valid) == 1:
        return valid[0]
    return None


def _fetch_pages_with_details(pages_payload, profile=None):
    """Complete the page listing with each page's content (the list omits it)."""
    detailed = []
    for page in ddl.parse_pages_payload(pages_payload):
        name = page.get("name")
        requires_detail = (
            isinstance(name, str)
            and name.startswith("pages/")
            and any(
                field not in page
                for field in ("description", "body", "synonyms", "state")
            )
        )
        if requires_detail:
            detail, _error_text = _run_databricks_json(
                ["api", "get", f"/api/2.0/knowledge/{name}"], profile
            )
            if not isinstance(detail, dict):
                # Never drop the page (would risk a duplicate POST) nor fall
                # back to the summary (would risk a spurious PATCH): fail.
                raise RuntimeError(
                    f"no se pudo leer la Page '{name}' de Unity Catalog "
                    "con el CLI de Databricks"
                )
            detailed.append(detail)
            continue
        detailed.append(page)
    return {"pages": detailed}


def _fetch_live_state_from_databricks(catalog, metric_view_names, profile=None):
    """Read the live state with read-only Databricks CLI REST calls (no SQL warehouse)."""
    profile = _resolve_profile(profile)
    catalog_payload, error_text = _run_databricks_json(
        ["catalogs", "get", catalog], profile
    )
    if catalog_payload is None and not _is_not_found_error(error_text):
        raise RuntimeError(
            f"no se pudo leer el catálogo '{catalog}' con el CLI de Databricks "
            "(revisa el perfil/autenticación)"
        )
    schema_payload = None
    if catalog_payload is not None:
        schema_payload, error_text = _run_databricks_json(
            ["schemas", "get", f"{catalog}.{model.ALLOWED_LAYER}"], profile
        )
        if schema_payload is None and not _is_not_found_error(error_text):
            raise RuntimeError(
                f"no se pudo leer el esquema '{catalog}.{model.ALLOWED_LAYER}' "
                "con el CLI de Databricks"
            )
    tables_payload = None
    table_entries = []
    if catalog_payload is not None and schema_payload is not None:
        tables_payload, error_text = _run_databricks_json(
            ["tables", "list", catalog, model.ALLOWED_LAYER], profile
        )
        if tables_payload is None:
            if not _is_not_found_error(error_text):
                raise RuntimeError(
                    f"no se pudieron listar las tablas gold de '{catalog}' "
                    "con el CLI de Databricks"
                )
        elif isinstance(tables_payload, dict):
            table_entries = tables_payload.get("tables", []) or []
        elif isinstance(tables_payload, list):
            table_entries = tables_payload
    entry_names = []
    for entry in table_entries:
        if isinstance(entry, dict):
            name = entry.get("name")
            if not isinstance(name, str) and isinstance(entry.get("full_name"), str):
                name = entry["full_name"].rsplit(".", 1)[-1]
            if isinstance(name, str) and name:
                entry_names.append(name)
    candidates = sorted(
        set(entry_names) | {name for name in (metric_view_names or []) if isinstance(name, str)}
    )
    table_details = {}
    for name in candidates:
        detail, error_text = _run_databricks_json(
            ["tables", "get", f"{catalog}.{model.ALLOWED_LAYER}.{name}"], profile
        )
        if detail is None:
            if _is_not_found_error(error_text):
                continue
            raise RuntimeError(
                f"no se pudo leer la definición de '{catalog}.{model.ALLOWED_LAYER}.{name}' "
                "con el CLI de Databricks"
            )
        table_details[name] = detail
    metric_view_details = {}
    for name in sorted(
        {item for item in (metric_view_names or []) if isinstance(item, str) and item}
    ):
        detail, error_text = _run_databricks_json(
            [
                "api",
                "get",
                f"/api/2.1/unity-catalog/tables/{catalog}.{model.ALLOWED_LAYER}.{name}",
            ],
            profile,
        )
        if detail is None:
            if _is_not_found_error(error_text):
                continue
            raise RuntimeError(
                f"no se pudieron leer los metadatos de la metric view "
                f"'{catalog}.{model.ALLOWED_LAYER}.{name}' con el CLI de Databricks"
            )
        if isinstance(detail, dict):
            metric_view_details[name] = detail
    tag_payloads = {}
    for name in sorted(set(entry_names) | set(table_details)):
        tags_payload, error_text = _run_databricks_json(
            [
                "entity-tag-assignments",
                "list",
                "tables",
                f"{catalog}.{model.ALLOWED_LAYER}.{name}",
            ],
            profile,
        )
        if tags_payload is None:
            if _is_not_found_error(error_text):
                continue
            raise RuntimeError(
                f"no se pudieron leer los tags de '{catalog}.{model.ALLOWED_LAYER}.{name}' "
                "con el CLI de Databricks"
            )
        tag_payloads[name] = tags_payload
    domains_payload, error_text = _run_databricks_json(
        ["api", "get", model.DOMAINS_REST_PATH], profile
    )
    if domains_payload is None:
        raise RuntimeError(
            "no se pudieron leer los dominios de Unity Catalog con el CLI de Databricks"
        )
    pages_payload, error_text = _run_databricks_json(
        ["api", "get", model.PAGES_REST_PATH], profile
    )
    if pages_payload is None:
        raise RuntimeError(
            "no se pudieron leer las Pages de Unity Catalog con el CLI de Databricks"
        )
    pages_payload = _fetch_pages_with_details(pages_payload, profile=profile)
    return ddl.build_live_state_from_databricks_payloads(
        catalog,
        {
            "catalog": catalog_payload,
            "schema": schema_payload,
            "tables": tables_payload,
            "table_details": table_details,
            "metric_view_details": metric_view_details,
            "tags": tag_payloads,
            "domains": domains_payload,
            "pages": pages_payload,
        },
        metric_view_names=metric_view_names,
    )


def _format_rest_operation(operation):
    line = f"{operation.get('method')} {operation.get('path')}"
    query = operation.get("query")
    if isinstance(query, dict) and query:
        pairs = "&".join(f"{key}={value}" for key, value in sorted(query.items()))
        line = f"{line}?{pairs}"
    return line


def _ddl(args):
    try:
        catalog = args.catalog or model.DEFAULT_CATALOG
        if not isinstance(catalog, str) or not model.CATALOG_PATTERN.match(catalog):
            raise ValueError(f"catálogo inválido: {catalog!r}")
        if args.live_state:
            live_state = args.live_state
        else:
            bundle = loader.load_config_dir(args.config_dir)
            metric_view_names = [
                raw.get("name")
                for raw in bundle.metric_views.values()
                if isinstance(raw, dict) and isinstance(raw.get("name"), str)
            ]
            live_state = _fetch_live_state_from_databricks(
                catalog, metric_view_names, profile=args.profile
            )
        report = ddl.build_plan_from_directory(
            args.config_dir,
            catalog=catalog,
            gold_metadata_path=args.gold_metadata,
            live_state=live_state,
            force_metric_view_metadata=args.force_metric_view_metadata,
        )
    except (loader.LoadError, ValueError, RuntimeError) as exc:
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
        for operation in report["rest_operations"]:
            print(_format_rest_operation(operation))
    print(
        f"DDL calculado para {report['catalog']}: "
        f"{report['changes']} cambio(s), {len(report['statements'])} sentencia(s), "
        f"{len(report['rest_operations'])} operación(es) REST; "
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

    agents_parser = subparsers.add_parser(
        "agents",
        help=(
            "regenera o comprueba los espacios de agente (.geniespace.json) "
            "versionados a partir de agents/"
        ),
    )
    agents_parser.add_argument(
        "--config-dir",
        required=True,
        help="directorio de configuración con agents/ (p. ej. databricks_notebooks/genie_ontology)",
    )
    agents_parser.add_argument(
        "--catalog",
        required=True,
        help="catálogo destino (nombre válido o 'all' para dev y prod)",
    )
    agents_parser.add_argument(
        "--check",
        action="store_true",
        help="comprueba que los .geniespace.json versionados coinciden con el render sin escribir",
    )
    agents_parser.set_defaults(func=_agents)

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
        help="calcula el plan DDL/REST idempotente contra el estado vivo (dry-run, sin aplicar)",
    )
    ddl_parser.add_argument(
        "--dry-run",
        action="store_true",
        required=True,
        help="calcula el diff sin aplicar cambios",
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
        "--live-state",
        default=None,
        help=(
            "snapshot JSON del estado vivo; si se omite, se lee en solo lectura con el CLI "
            "de Databricks (sin SQL warehouse)"
        ),
    )
    ddl_parser.add_argument(
        "--profile",
        default=None,
        help="perfil del CLI de Databricks usado al leer el estado vivo",
    )
    ddl_parser.add_argument(
        "--force-metric-view-metadata",
        default=None,
        metavar="NAMES|all",
        help=(
            "fuerza ALTER VIEW para las metric views indicadas ('all' o nombres separados por comas) "
            "aunque la definición canónica coincida (p. ej. cambio solo de metadatos de agente)"
        ),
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
