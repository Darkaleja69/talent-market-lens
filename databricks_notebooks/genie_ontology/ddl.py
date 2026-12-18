"""Idempotent DDL/diff plan for the Genie ontology.

T-02 stub: validates the configuration and returns an empty plan with
``0 changes``. The real DDL for metric views, certification tags and
domains/Pages is implemented in T-04; this module never applies changes.
"""
from __future__ import annotations

from genie_ontology import loader, model, validate


def build_plan_from_directory(
    config_dir, catalog=None, gold_metadata_path=None, require_complete=False
):
    """Validate the configuration and return the dry-run plan (T-02 stub)."""
    catalog_name = catalog or model.DEFAULT_CATALOG
    if not isinstance(catalog_name, str) or not model.CATALOG_PATTERN.match(catalog_name):
        raise ValueError(f"catálogo inválido: {catalog_name!r}")
    bundle = loader.load_config_dir(config_dir)
    gold_metadata = loader.load_gold_metadata(gold_metadata_path)
    report = validate.validate_bundle(
        bundle, gold_metadata, require_complete=require_complete
    )
    if not report["ok"]:
        return {
            "ok": False,
            "stub": True,
            "dry_run": True,
            "catalog": catalog_name,
            "changes": 0,
            "statements": [],
            "managed_objects": [],
            "referenced_objects": [],
            "errors": report["errors"],
            "warnings": report["warnings"],
        }
    summary = report["summary"]
    return {
        "ok": True,
        "stub": True,
        "dry_run": True,
        "catalog": catalog_name,
        "changes": 0,
        "statements": [],
        "managed_objects": summary["managed_objects"],
        "referenced_objects": summary["referenced_objects"],
        "errors": [],
        "warnings": report["warnings"],
        "note": (
            "Stub T-02: la aplicación DDL real (metric views, certificación y "
            "dominios/Pages) se implementa en T-04; no se aplica ningún cambio."
        ),
    }
