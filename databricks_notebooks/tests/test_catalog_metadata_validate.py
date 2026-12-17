"""Offline tests for the catalog metadata JSON contract (spec 015, T-02).

Standard library + pytest only; no Spark, no network. Fixtures are synthetic
and contain no real data or PII. Test names follow the ``-k`` filters documented
in specs/015-Catalog-Metadata/spec.md and convergence.md: load, coverage,
table_content, column_content, privacy and tags.
"""
import copy
import json
import os
from pathlib import Path
import subprocess
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from catalog_metadata import cli, loader, model, validate  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parents[2]
REFERENCE_INVENTORY = (
    REPO_ROOT
    / "databricks_notebooks"
    / "catalog_metadata"
    / "metadata"
    / "inventory_reference.json"
)
SPEC_CONVERGENCE = REPO_ROOT / "specs" / "015-Catalog-Metadata" / "convergence.md"

DEFAULT_LIVE = {
    "bronze": {"indeed": ["job_key", "title"]},
    "silver": {"offers_indeed": ["job_id", "description_clean"]},
    "gold": {
        "fact_offers": ["job_id", "description_clean"],
        "fact_offer_skills": ["job_id", "skill"],
    },
    "ops": {"run_metrics": ["run_id", "metric"]},
}


def _live():
    return copy.deepcopy(DEFAULT_LIVE)


def _column_metadata(column_name):
    return {
        "comment": f"Stores the {column_name.replace('_', ' ')} value for each record.",
        "tags": {"sensitivity": "none"},
    }


def _table_metadata(schema_name, table_name, columns):
    return {
        "comment": f"Table {table_name} supports business analysis for the job offers model.",
        "grain": f"One row per {table_name} record identified by its business key.",
        "use_when": [f"answering business questions that need {table_name}"],
        "avoid_when": ["inspecting raw ingestion artifacts directly"],
        "freshness": "Updated weekly by the Databricks job on Sundays.",
        "caveats": [],
        "tags": {
            "layer": schema_name,
            "domain": "job_offers",
            "managed_by": "talent-market-lens",
        },
        "columns": {column: _column_metadata(column) for column in columns},
    }


def _schema_metadata(schema_name, tables):
    return {
        "schema": schema_name,
        "comment": f"Schema {schema_name} stores curated data for the job offers project.",
        "tags": {
            "layer": schema_name,
            "domain": "job_offers",
            "managed_by": "talent-market-lens",
        },
        "exclusions": [],
        "environment_exceptions": [],
        "tables": tables,
    }


def _metadata(live=None):
    live = live or _live()
    schema_raws = {}
    for schema_name in model.SCHEMA_NAMES:
        tables = live.get(schema_name, {})
        schema_raws[schema_name] = _schema_metadata(
            schema_name,
            {name: _table_metadata(schema_name, name, cols) for name, cols in tables.items()},
        )
    catalog = {
        "comment": "Central analytical catalog for Talent Market Lens job offer data.",
        "tags": {"domain": "job_offers", "managed_by": "talent-market-lens"},
    }
    return catalog, schema_raws


def _catalog_entry(environment, live):
    schemas = {}
    for schema_name in model.SCHEMA_NAMES:
        tables = {}
        for table_name, columns in live.get(schema_name, {}).items():
            tables[table_name] = {
                "columns": [{"name": column, "type": "string"} for column in columns]
            }
        schemas[schema_name] = {"tables": tables}
    return {"environment": environment, "schemas": schemas}


def _inventory(live=None, catalog_name="job_offers", environment="prod"):
    return {
        "schema_version": "1.0",
        "reference": {"environment": environment, "catalog": catalog_name},
        "catalogs": {
            catalog_name: _catalog_entry(environment, _live() if live is None else live)
        },
    }


def _valid_parts():
    catalog, schemas = _metadata()
    return catalog, schemas, _inventory()


def _assert_error(report, path_part=None, message_part=None):
    assert report["ok"] is False, "se esperaba un informe inválido"
    for error in report["errors"]:
        path_ok = path_part is None or path_part in error["path"]
        message_ok = (
            message_part is None or message_part.lower() in error["message"].lower()
        )
        if path_ok and message_ok:
            return
    raise AssertionError(
        f"no se encontró el error ({path_part!r}, {message_part!r}) en {report['errors']}"
    )


def _write_json(path, payload):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def _write_metadata_dir(directory, catalog, schemas):
    directory.mkdir(parents=True, exist_ok=True)
    _write_json(directory / "catalog.json", catalog)
    for name, raw in schemas.items():
        _write_json(directory / f"{name}.json", raw)


def _env_fixture():
    prod_live = _live()
    prod_live["gold"]["v_ai_review_sample"] = ["offer_id", "review_status"]
    inventory = {
        "schema_version": "1.0",
        "reference": {"environment": "prod", "catalog": "job_offers"},
        "catalogs": {
            "job_offers": _catalog_entry("prod", prod_live),
            "job_offers_dev": _catalog_entry("dev", _live()),
        },
    }
    catalog, schemas = _metadata(prod_live)
    schemas["gold"]["environment_exceptions"].append(
        {
            "object": "v_ai_review_sample",
            "environments": ["dev"],
            "reason": "Prod-only review view; it is not created in the dev catalog.",
        }
    )
    return catalog, schemas, inventory


# --- load -----------------------------------------------------------------


def test_load_strict_json_rejects_duplicate_keys_and_non_finite_values():
    assert loader.loads_strict('{"a": 1}') == {"a": 1}
    with pytest.raises(ValueError):
        loader.loads_strict('{"a": 1, "a": 2}')
    with pytest.raises(ValueError):
        loader.loads_strict('{"a": NaN}')


def test_load_metadata_dir_reads_catalog_and_all_four_schema_files(tmp_path):
    catalog, schemas = _metadata()
    target = tmp_path / "metadata"
    _write_metadata_dir(target, catalog, schemas)
    _write_json(target / "unrelated.json", {"ignored": True})
    loaded_catalog, loaded_schemas = loader.load_raw_metadata(target)
    assert loaded_catalog["comment"] == catalog["comment"]
    assert list(loaded_schemas) == list(model.SCHEMA_NAMES)
    assert loaded_schemas["gold"]["schema"] == "gold"


def test_load_metadata_dir_reports_missing_files_and_invalid_json(tmp_path):
    catalog, schemas = _metadata()
    target = tmp_path / "metadata"
    _write_metadata_dir(target, catalog, schemas)
    (target / "gold.json").unlink()
    with pytest.raises(loader.LoadError) as missing:
        loader.load_raw_metadata(target)
    assert "no se pudo leer" in str(missing.value)
    _write_json(target / "gold.json", schemas["gold"])
    (target / "gold.json").write_text("{not json", encoding="utf-8")
    with pytest.raises(loader.LoadError) as broken:
        loader.load_raw_metadata(target)
    assert "no es JSON válido" in str(broken.value)
    with pytest.raises(loader.LoadError):
        loader.load_raw_metadata(tmp_path / "missing-directory")


def test_load_rejects_invalid_utf8_json_file(tmp_path):
    target = tmp_path / "catalog.json"
    target.write_bytes(b"\xff\xfecatalog")
    with pytest.raises(loader.LoadError) as excinfo:
        loader.load_json(target, "metadatos de catálogo")
    message = str(excinfo.value)
    assert "UTF-8" in message
    assert "no es UTF-8 válido" in message
    assert isinstance(excinfo.value.__cause__, UnicodeError)


def test_load_rejects_duplicate_column_keys_in_schema_file(tmp_path):
    catalog, schemas = _metadata()
    target = tmp_path / "metadata"
    _write_metadata_dir(target, catalog, schemas)
    duplicate_gold = (
        '{"schema": "gold", "comment": "Schema gold stores curated project data.", '
        '"tags": {"layer": "gold", "domain": "job_offers", '
        '"managed_by": "talent-market-lens"}, "tables": {"fact_offers": {'
        '"comment": "Table fact_offers supports the job offers model.", '
        '"grain": "One row per offer identified by its key.", '
        '"use_when": ["answering business questions"], '
        '"avoid_when": ["debugging raw ingestion"], '
        '"freshness": "Updated weekly by the Databricks job.", '
        '"caveats": [], "tags": {"layer": "gold", "domain": "job_offers", '
        '"managed_by": "talent-market-lens"}, "columns": {'
        '"job_id": {"comment": "Unique offer identifier.", '
        '"tags": {"sensitivity": "none"}}, '
        '"job_id": {"comment": "Duplicate offer identifier.", '
        '"tags": {"sensitivity": "none"}}}}}}'
    )
    (target / "gold.json").write_text(duplicate_gold, encoding="utf-8")
    with pytest.raises(loader.LoadError) as excinfo:
        loader.load_raw_metadata(target)
    assert "duplicada" in str(excinfo.value).lower()


def test_load_inventory_reference_fixture_is_valid():
    inventory = loader.load_inventory(REFERENCE_INVENTORY)
    assert inventory["reference"]["catalog"] == "job_offers"
    assert set(inventory["catalogs"]) >= {"job_offers", "job_offers_dev"}
    prod = inventory["catalogs"]["job_offers"]
    dev = inventory["catalogs"]["job_offers_dev"]
    assert prod["environment"] == "prod"
    assert dev["environment"] == "dev"
    assert set(prod["schemas"]) == set(model.SCHEMA_NAMES)
    prod_tables = sum(len(schema["tables"]) for schema in prod["schemas"].values())
    dev_tables = sum(len(schema["tables"]) for schema in dev["schemas"].values())
    assert prod_tables == 31
    assert dev_tables == 28


def test_load_inventory_rejects_malformed_structure():
    bad_environment = _inventory()
    bad_environment["catalogs"]["job_offers"]["environment"] = "staging"
    with pytest.raises(loader.LoadError):
        loader.validate_inventory(bad_environment)

    bad_reference = _inventory()
    bad_reference["reference"]["catalog"] = "missing_catalog"
    with pytest.raises(loader.LoadError):
        loader.validate_inventory(bad_reference)

    duplicate_columns = _inventory()
    duplicate_columns["catalogs"]["job_offers"]["schemas"]["gold"]["tables"]["fact_offers"][
        "columns"
    ] = [{"name": "job_id", "type": "string"}, {"name": "JOB_ID", "type": "string"}]
    with pytest.raises(loader.LoadError):
        loader.validate_inventory(duplicate_columns)


def test_load_build_model_preserves_pk_and_foreign_keys_as_metadata():
    catalog, schemas, inventory = _valid_parts()
    schemas["gold"]["tables"]["fact_offer_skills"]["primary_key"] = ["job_id", "skill"]
    schemas["gold"]["tables"]["fact_offer_skills"]["relationships"] = [
        {"columns": ["job_id"], "references": "gold.fact_offers.job_id"}
    ]
    report = validate.validate_metadata(catalog, schemas, inventory)
    assert report["ok"] is True
    built = model.build_model(catalog, schemas)
    table = built.schemas["gold"].tables["fact_offer_skills"]
    assert table.primary_key == ("job_id", "skill")
    assert table.relationships[0]["references"] == "gold.fact_offers.job_id"


def test_load_shape_rejects_unknown_fields_and_wrong_types():
    catalog, schemas, inventory = _valid_parts()
    schemas["gold"]["extra_field"] = True
    schemas["gold"]["tables"]["fact_offers"]["bogus"] = "x"
    report = validate.validate_metadata(catalog, schemas, inventory)
    _assert_error(report, "gold.extra_field", "desconocido")
    _assert_error(report, "gold.tables.fact_offers.bogus", "desconocido")

    catalog, schemas, inventory = _valid_parts()
    catalog["comment"] = 123
    report = validate.validate_metadata(catalog, schemas, inventory)
    _assert_error(report, "catalog.comment", "debe ser texto")

    catalog, schemas, inventory = _valid_parts()
    del schemas["gold"]["tables"]["fact_offers"]["comment"]
    report = validate.validate_metadata(catalog, schemas, inventory)
    _assert_error(
        report, "gold.tables.fact_offers", "falta el campo obligatorio 'comment'"
    )


# --- coverage -------------------------------------------------------------


def test_coverage_complete_metadata_is_ok():
    catalog, schemas, inventory = _valid_parts()
    report = validate.validate_metadata(catalog, schemas, inventory)
    assert report["ok"] is True
    assert report["errors"] == []
    summary = report["summary"]
    assert summary["catalog"] == "job_offers"
    assert summary["environment"] == "prod"
    assert summary["tables_live"] == 5
    assert summary["columns_live"] == 10
    assert summary["tables_described"] == 5
    assert summary["columns_described"] == 10
    assert summary["environment_exceptions_applied"] == 0


def test_coverage_missing_live_table_is_detected():
    catalog, schemas, inventory = _valid_parts()
    del schemas["ops"]["tables"]["run_metrics"]
    report = validate.validate_metadata(catalog, schemas, inventory)
    _assert_error(
        report, "ops.tables.run_metrics", "tabla viva sin describir ni excluir"
    )


def test_coverage_missing_live_column_is_detected():
    catalog, schemas, inventory = _valid_parts()
    del schemas["gold"]["tables"]["fact_offers"]["columns"]["description_clean"]
    report = validate.validate_metadata(catalog, schemas, inventory)
    _assert_error(
        report,
        "gold.tables.fact_offers.columns.description_clean",
        "columna viva sin describir",
    )


def test_coverage_declared_missing_column_fails_rf8():
    catalog, schemas, inventory = _valid_parts()
    schemas["gold"]["tables"]["fact_offers"]["columns"]["ghost_column"] = _column_metadata(
        "ghost_column"
    )
    report = validate.validate_metadata(catalog, schemas, inventory)
    _assert_error(
        report,
        "gold.tables.fact_offers.columns.ghost_column",
        "columna declarada que no existe en el inventario",
    )


def test_coverage_declared_missing_table_fails_without_environment_exception():
    catalog, schemas, inventory = _valid_parts()
    schemas["gold"]["tables"]["ghost_table"] = _table_metadata(
        "gold", "ghost_table", ["id"]
    )
    report = validate.validate_metadata(catalog, schemas, inventory)
    _assert_error(
        report,
        "gold.tables.ghost_table",
        "tabla declarada que no existe en el inventario",
    )
    _assert_error(report, "gold.tables.ghost_table", "sin excepción de entorno justificada")


def test_coverage_environment_exception_allows_prod_only_object_in_dev():
    catalog, schemas, inventory = _env_fixture()
    prod_report = validate.validate_metadata(
        catalog, schemas, inventory, catalog_name="job_offers"
    )
    assert prod_report["ok"] is True
    assert prod_report["summary"]["environment"] == "prod"

    dev_report = validate.validate_metadata(
        catalog, schemas, inventory, catalog_name="job_offers_dev"
    )
    assert dev_report["ok"] is True
    assert dev_report["summary"]["catalog"] == "job_offers_dev"
    assert dev_report["summary"]["environment"] == "dev"
    assert dev_report["summary"]["environment_exceptions"] == 1
    assert dev_report["summary"]["environment_exceptions_applied"] == 1

    without_exception = copy.deepcopy(schemas)
    without_exception["gold"]["environment_exceptions"] = []
    dev_without = validate.validate_metadata(
        catalog, without_exception, inventory, catalog_name="job_offers_dev"
    )
    _assert_error(dev_without, "gold.tables.v_ai_review_sample", "no existe en el inventario")


def test_coverage_environment_exception_requires_reason_and_declared_table():
    catalog, schemas, inventory = _env_fixture()
    schemas["gold"]["environment_exceptions"][0]["reason"] = ""
    report = validate.validate_metadata(catalog, schemas, inventory)
    _assert_error(report, "gold.environment_exceptions[0].reason", "no puede estar vacío")

    catalog, schemas, inventory = _env_fixture()
    schemas["gold"]["environment_exceptions"][0]["object"] = "ghost_table"
    report = validate.validate_metadata(catalog, schemas, inventory)
    _assert_error(
        report,
        "gold.environment_exceptions[0].object",
        "tabla declarada en 'tables'",
    )


def test_coverage_environment_exception_validation_edge_cases():
    catalog, schemas, inventory = _env_fixture()
    schemas["gold"]["environment_exceptions"][0]["environments"] = ["dev", "prod"]
    report = validate.validate_metadata(catalog, schemas, inventory, catalog_name="job_offers")
    _assert_error(
        report,
        "gold.environment_exceptions[0].environments",
        "no puede cubrir todos los entornos",
    )

    catalog, schemas, inventory = _env_fixture()
    schemas["gold"]["environment_exceptions"][0]["environments"] = ["dev", "dev"]
    report = validate.validate_metadata(catalog, schemas, inventory, catalog_name="job_offers")
    _assert_error(
        report,
        "gold.environment_exceptions[0].environments[1]",
        "entorno duplicado",
    )

    catalog, schemas, inventory = _env_fixture()
    schemas["gold"]["tables"]["ghost_table"] = _table_metadata(
        "gold", "ghost_table", ["id"]
    )
    schemas["gold"]["environment_exceptions"].append(
        {
            "object": "ghost_table",
            "environments": ["dev"],
            "reason": "Ghost table is absent from the dev catalog.",
        }
    )
    report = validate.validate_metadata(
        catalog, schemas, inventory, catalog_name="job_offers_dev"
    )
    _assert_error(
        report,
        "gold.tables.ghost_table",
        "no existe en ningún catálogo del inventario",
    )


def test_coverage_environment_exception_single_live_catalog_skips_cross_catalog_check():
    catalog, schemas, inventory = _env_fixture()
    live_only = {
        "reference": inventory["reference"],
        "catalogs": {"job_offers_dev": inventory["catalogs"]["job_offers_dev"]},
    }
    report = validate.validate_metadata(
        catalog, schemas, live_only, catalog_name="job_offers_dev"
    )
    assert report["ok"] is True
    assert report["summary"]["environment_exceptions_applied"] == 1


def test_coverage_exclusion_with_reason_allows_live_table():
    catalog, schemas, inventory = _valid_parts()
    del schemas["ops"]["tables"]["run_metrics"]
    schemas["ops"]["exclusions"] = [
        {"object": "run_metrics", "reason": "Operational table outside Genie context."}
    ]
    report = validate.validate_metadata(catalog, schemas, inventory)
    assert report["ok"] is True
    assert report["summary"]["tables_excluded"] == 1


def test_coverage_exclusion_requires_object_and_reason():
    catalog, schemas, inventory = _valid_parts()
    del schemas["ops"]["tables"]["run_metrics"]
    schemas["ops"]["exclusions"] = [{"object": "run_metrics", "reason": ""}]
    report = validate.validate_metadata(catalog, schemas, inventory)
    _assert_error(report, "ops.exclusions[0].reason", "no puede estar vacío")

    catalog, schemas, inventory = _valid_parts()
    del schemas["ops"]["tables"]["run_metrics"]
    schemas["ops"]["exclusions"] = [{"object": "", "reason": "Missing object name."}]
    report = validate.validate_metadata(catalog, schemas, inventory)
    _assert_error(report, "ops.exclusions[0].object", "no vacío")


def test_coverage_exclusion_of_nonexistent_object_fails():
    catalog, schemas, inventory = _valid_parts()
    schemas["ops"]["exclusions"] = [
        {"object": "ghost_table", "reason": "Stale exclusion should fail."}
    ]
    report = validate.validate_metadata(catalog, schemas, inventory)
    _assert_error(report, "ops.exclusions", "exclusión de un objeto inexistente")


def test_coverage_object_cannot_be_described_and_excluded():
    catalog, schemas, inventory = _valid_parts()
    schemas["ops"]["exclusions"] = [
        {"object": "run_metrics", "reason": "Contradictory exclusion should fail."}
    ]
    report = validate.validate_metadata(catalog, schemas, inventory)
    _assert_error(report, "ops.tables.run_metrics", "excluido")


# --- table_content --------------------------------------------------------


def test_table_content_requires_fields_and_non_empty_texts():
    base_catalog, base_schemas, inventory = _valid_parts()

    def check(mutate, path_part, message_part):
        catalog = copy.deepcopy(base_catalog)
        schemas = copy.deepcopy(base_schemas)
        mutate(schemas["gold"]["tables"]["fact_offers"])
        report = validate.validate_metadata(catalog, schemas, inventory)
        _assert_error(report, path_part=path_part, message_part=message_part)

    table_path = "gold.tables.fact_offers"
    check(lambda t: t.pop("grain"), table_path, "obligatorio 'grain'")
    check(lambda t: t.update(comment=""), f"{table_path}.comment", "no puede estar vacío")
    check(
        lambda t: t.update(grain="Rows are offers."),
        f"{table_path}.grain",
        "One row per",
    )
    check(lambda t: t.update(use_when=[]), f"{table_path}.use_when", "al menos 1")
    check(
        lambda t: t.update(avoid_when=["   "]),
        f"{table_path}.avoid_when[0]",
        "no puede estar vacío",
    )
    check(lambda t: t.pop("freshness"), table_path, "obligatorio 'freshness'")
    check(lambda t: t.update(caveats="none"), f"{table_path}.caveats", "debe ser una lista")
    check(lambda t: t.update(columns={}), f"{table_path}.columns", "al menos una columna")
    check(
        lambda t: t.update(comment="x" * 1001),
        f"{table_path}.comment",
        "demasiado largo",
    )
    check(lambda t: t.update(comment=123), f"{table_path}.comment", "debe ser texto")


def test_table_content_optional_known_quality_and_caveats():
    catalog, schemas, inventory = _valid_parts()
    table = schemas["gold"]["tables"]["fact_offers"]
    table["known_quality"] = "Duplicate offers are removed before the gold layer."
    table["caveats"] = ["Upstream scrapers may omit salary values."]
    assert validate.validate_metadata(catalog, schemas, inventory)["ok"] is True

    table["known_quality"] = ""
    report = validate.validate_metadata(catalog, schemas, inventory)
    _assert_error(report, "gold.tables.fact_offers.known_quality", "no puede estar vacío")

    table["known_quality"] = "Quality is tracked weekly."
    table["caveats"] = ["Repeated caveat text."] * 13
    report = validate.validate_metadata(catalog, schemas, inventory)
    _assert_error(report, "gold.tables.fact_offers.caveats", "demasiados elementos")


def test_table_content_rejects_invalid_list_items_and_grain_shape():
    catalog, schemas, inventory = _valid_parts()
    table = schemas["gold"]["tables"]["fact_offers"]
    table["use_when"] = [123]
    report = validate.validate_metadata(catalog, schemas, inventory)
    _assert_error(report, "gold.tables.fact_offers.use_when[0]", "debe ser texto")

    catalog, schemas, inventory = _valid_parts()
    schemas["gold"]["tables"]["fact_offers"]["grain"] = "One row per"
    report = validate.validate_metadata(catalog, schemas, inventory)
    assert report["ok"] is False


# --- column_content -------------------------------------------------------


def test_column_content_requires_description_and_sensitivity_tag():
    catalog, schemas, inventory = _valid_parts()
    column = schemas["gold"]["tables"]["fact_offers"]["columns"]["job_id"]
    del column["comment"]
    report = validate.validate_metadata(catalog, schemas, inventory)
    _assert_error(
        report,
        "gold.tables.fact_offers.columns.job_id",
        "falta el campo obligatorio 'comment'",
    )

    catalog, schemas, inventory = _valid_parts()
    schemas["gold"]["tables"]["fact_offers"]["columns"]["job_id"]["comment"] = "   "
    report = validate.validate_metadata(catalog, schemas, inventory)
    _assert_error(
        report,
        "gold.tables.fact_offers.columns.job_id.comment",
        "no puede estar vacío",
    )

    catalog, schemas, inventory = _valid_parts()
    del schemas["gold"]["tables"]["fact_offers"]["columns"]["job_id"]["tags"]
    report = validate.validate_metadata(catalog, schemas, inventory)
    _assert_error(
        report,
        "gold.tables.fact_offers.columns.job_id",
        "falta el campo obligatorio 'tags'",
    )

    catalog, schemas, inventory = _valid_parts()
    schemas["gold"]["tables"]["fact_offers"]["columns"]["job_id"]["tags"] = {}
    report = validate.validate_metadata(catalog, schemas, inventory)
    _assert_error(
        report,
        "gold.tables.fact_offers.columns.job_id.tags",
        "falta el tag obligatorio 'sensitivity'",
    )


def test_column_content_optional_fields_and_limits():
    catalog, schemas, inventory = _valid_parts()
    column = schemas["gold"]["tables"]["fact_offers"]["columns"]["description_clean"]
    column.update(
        unit="text",
        allowed_values=["0", "1"],
        provenance="Scraper description cleaned by the silver job.",
        contract="prompt_v6/schema_v1/llama-3.3-70b",
        confidence="Abstains when evidence is missing.",
    )
    assert validate.validate_metadata(catalog, schemas, inventory)["ok"] is True

    column["unit"] = 5
    report = validate.validate_metadata(catalog, schemas, inventory)
    _assert_error(
        report,
        "gold.tables.fact_offers.columns.description_clean.unit",
        "debe ser texto",
    )

    catalog, schemas, inventory = _valid_parts()
    column = schemas["gold"]["tables"]["fact_offers"]["columns"]["description_clean"]
    column["comment"] = "x" * 1001
    column["unknown"] = True
    column["allowed_values"] = ["same", "SAME"]
    report = validate.validate_metadata(catalog, schemas, inventory)
    _assert_error(report, "gold.tables.fact_offers.columns.description_clean.comment", "demasiado largo")
    _assert_error(report, "gold.tables.fact_offers.columns.description_clean.unknown", "desconocido")
    _assert_error(report, "gold.tables.fact_offers.columns.description_clean.allowed_values[1]", "duplicado")


def test_column_content_supports_ai_contract_and_confidence_fields():
    catalog, schemas, inventory = _valid_parts()
    column = schemas["silver"]["tables"]["offers_indeed"]["columns"]["description_clean"]
    column["contract"] = "prompt_v6 / schema_v1 / llama-3.3-70b"
    column["confidence"] = "Extraction abstains when required evidence is absent."
    assert validate.validate_metadata(catalog, schemas, inventory)["ok"] is True

    column["contract"] = ""
    report = validate.validate_metadata(catalog, schemas, inventory)
    _assert_error(
        report,
        "silver.tables.offers_indeed.columns.description_clean.contract",
        "no puede estar vacío",
    )


# --- privacy --------------------------------------------------------------


def test_privacy_detects_secrets_pii_and_sample_values_without_echo():
    email = "analyst" + "@" + "example.com"
    phone = "+34 " + "600 123 456"
    credential_url = "https://" + "user:" + "pass1234" + "@example.org/path"
    sas_url = "https://acct.blob.core.windows.net/c?sv=2022-01-01&" + "sig=" + "AbCdEf123456"
    bearer = "Authorization: Bearer " + "A1b2C3d4E5f6G7h8"
    databricks_token = "dapi" + "0123456789abcdef0123456789abcdef"
    assignment = "password=" + "hunter2pass"
    sample_uuid = "123e4567" + "-e89b-12d3-a456-426614174000"
    payloads = [
        email,
        phone,
        credential_url,
        sas_url,
        bearer,
        databricks_token,
        assignment,
        sample_uuid,
    ]
    for payload in payloads:
        catalog, schemas, inventory = _valid_parts()
        schemas["gold"]["tables"]["fact_offers"]["comment"] = (
            "Example value that must be rejected " + payload
        )
        report = validate.validate_metadata(catalog, schemas, inventory)
        _assert_error(report, "gold.tables.fact_offers.comment", "no permitido")
        assert all(payload not in error["message"] for error in report["errors"])


def test_privacy_allows_clean_technical_metadata():
    catalog, schemas, inventory = _valid_parts()
    schemas["silver"]["tables"]["offers_indeed"]["columns"]["description_clean"][
        "comment"
    ] = (
        "Cleaned description text. The model consumes input tokens with prompt_v6 "
        "and schema_v1; no raw examples are stored."
    )
    schemas["gold"]["tables"]["fact_offers"]["freshness"] = (
        "Updated weekly on Sundays at 23:00 Europe/Madrid."
    )
    report = validate.validate_metadata(catalog, schemas, inventory)
    assert report["ok"] is True


def test_privacy_scans_exclusion_reasons():
    catalog, schemas, inventory = _valid_parts()
    del schemas["ops"]["tables"]["run_metrics"]
    schemas["ops"]["exclusions"] = [
        {
            "object": "run_metrics",
            "reason": "Contact analyst" + "@" + "example.com before using this table.",
        }
    ]
    report = validate.validate_metadata(catalog, schemas, inventory)
    _assert_error(report, "ops.exclusions[0].reason", "no permitido")


# --- tags -----------------------------------------------------------------


def test_tags_require_mandatory_keys_per_level():
    catalog, schemas, inventory = _valid_parts()
    del catalog["tags"]["managed_by"]
    report = validate.validate_metadata(catalog, schemas, inventory)
    _assert_error(report, "catalog.tags", "falta el tag obligatorio 'managed_by'")

    catalog, schemas, inventory = _valid_parts()
    del schemas["gold"]["tags"]["managed_by"]
    report = validate.validate_metadata(catalog, schemas, inventory)
    _assert_error(report, "gold.tags", "falta el tag obligatorio 'managed_by'")

    catalog, schemas, inventory = _valid_parts()
    del schemas["gold"]["tables"]["fact_offers"]["tags"]["layer"]
    report = validate.validate_metadata(catalog, schemas, inventory)
    _assert_error(report, "gold.tables.fact_offers.tags", "falta el tag obligatorio 'layer'")

    catalog, schemas, inventory = _valid_parts()
    schemas["gold"]["tables"]["fact_offers"]["columns"]["description_clean"]["tags"] = {}
    report = validate.validate_metadata(catalog, schemas, inventory)
    _assert_error(
        report,
        "gold.tables.fact_offers.columns.description_clean.tags",
        "falta el tag obligatorio 'sensitivity'",
    )


def test_tags_reject_unknown_keys_and_invalid_values():
    catalog, schemas, inventory = _valid_parts()
    catalog["tags"]["owner"] = "team"
    catalog["tags"]["domain"] = "Job-Offers"
    report = validate.validate_metadata(catalog, schemas, inventory)
    _assert_error(report, "catalog.tags.owner", "tag desconocido")
    _assert_error(report, "catalog.tags.domain", "valor no válido para 'domain'")

    catalog, schemas, inventory = _valid_parts()
    schemas["gold"]["tags"]["layer"] = "silver"
    report = validate.validate_metadata(catalog, schemas, inventory)
    _assert_error(report, "gold.tags.layer", "debe ser 'gold'")

    catalog, schemas, inventory = _valid_parts()
    schemas["gold"]["tables"]["fact_offers"]["tags"]["managed_by"] = "someone-else"
    report = validate.validate_metadata(catalog, schemas, inventory)
    _assert_error(
        report, "gold.tables.fact_offers.tags.managed_by", "debe ser 'talent-market-lens'"
    )

    catalog, schemas, inventory = _valid_parts()
    column_tags = schemas["gold"]["tables"]["fact_offers"]["columns"]["job_id"]["tags"]
    column_tags["sensitivity"] = "secret"
    column_tags["freshness"] = "hourly"
    column_tags["managed_by"] = ""
    report = validate.validate_metadata(catalog, schemas, inventory)
    _assert_error(report, "columns.job_id.tags.sensitivity", "valor no válido")
    _assert_error(report, "columns.job_id.tags.freshness", "valor no válido")
    _assert_error(report, "columns.job_id.tags.managed_by", "no puede estar vacío")


def test_tags_allow_optional_keys_with_valid_values():
    catalog, schemas, inventory = _valid_parts()
    catalog["tags"].update(sensitivity="none", freshness="weekly")
    schemas["gold"]["tags"].update(sensitivity="internal", freshness="weekly")
    schemas["gold"]["tables"]["fact_offers"]["tags"].update(
        sensitivity="internal", freshness="weekly"
    )
    schemas["gold"]["tables"]["fact_offers"]["columns"]["description_clean"]["tags"].update(
        managed_by="talent-market-lens", domain="job_offers"
    )
    report = validate.validate_metadata(catalog, schemas, inventory)
    assert report["ok"] is True


# --- duplicates and PK/FK -------------------------------------------------


def test_duplicate_columns_case_insensitive_are_detected():
    catalog, schemas, inventory = _valid_parts()
    columns = schemas["gold"]["tables"]["fact_offers"]["columns"]
    columns["JOB_ID"] = _column_metadata("job_id")
    report = validate.validate_metadata(catalog, schemas, inventory)
    _assert_error(
        report,
        "gold.tables.fact_offers.columns.JOB_ID",
        "columna duplicada (sin distinguir mayúsculas)",
    )

    catalog, schemas, inventory = _valid_parts()
    schemas["gold"]["tables"]["FACT_OFFERS"] = _table_metadata(
        "gold", "fact_offers", ["job_id"]
    )
    report = validate.validate_metadata(catalog, schemas, inventory)
    _assert_error(report, "gold.tables.FACT_OFFERS", "tabla duplicada")


def test_primary_key_and_foreign_keys_are_informative_and_well_formed():
    catalog, schemas, inventory = _valid_parts()
    schemas["gold"]["tables"]["fact_offer_skills"]["primary_key"] = ["job_id", "skill"]
    schemas["gold"]["tables"]["fact_offer_skills"]["relationships"] = [
        {"columns": ["job_id"], "references": "gold.fact_offers.job_id"}
    ]
    assert validate.validate_metadata(catalog, schemas, inventory)["ok"] is True

    def check(mutate, path_part, message_part):
        catalog_copy, schemas_copy, inventory_copy = _valid_parts()
        table = schemas_copy["gold"]["tables"]["fact_offer_skills"]
        mutate(table)
        report = validate.validate_metadata(catalog_copy, schemas_copy, inventory_copy)
        _assert_error(report, path_part=path_part, message_part=message_part)

    base = "gold.tables.fact_offer_skills"
    check(lambda t: t.update(primary_key=[]), f"{base}.primary_key", "lista no vacía")
    check(
        lambda t: t.update(primary_key=["missing_column"]),
        f"{base}.primary_key[0]",
        "no está declarada en la tabla",
    )
    check(
        lambda t: t.update(primary_key=["job_id", "JOB_ID"]),
        f"{base}.primary_key[1]",
        "columna duplicada en primary_key",
    )
    check(
        lambda t: t.update(relationships=[{"columns": ["job_id"], "references": "badformat"}]),
        f"{base}.relationships[0].references",
        "formato inválido",
    )
    check(
        lambda t: t.update(
            relationships=[
                {"columns": ["job_id"], "references": "martian.fact_offers.job_id"}
            ]
        ),
        f"{base}.relationships[0].references",
        "esquema desconocido",
    )
    check(
        lambda t: t.update(
            relationships=[
                {"columns": ["job_id"], "references": "gold.unknown_table.job_id"}
            ]
        ),
        f"{base}.relationships[0].references",
        "tabla referenciada no está declarada",
    )
    check(
        lambda t: t.update(
            relationships=[
                {"columns": ["job_id"], "references": "gold.fact_offers.unknown_column"}
            ]
        ),
        f"{base}.relationships[0].references",
        "columna referenciada no está declarada",
    )
    check(
        lambda t: t.update(
            relationships=[
                {"columns": ["missing_column"], "references": "gold.fact_offers.job_id"}
            ]
        ),
        f"{base}.relationships[0].columns[0]",
        "no está declarada en la tabla",
    )
    check(
        lambda t: t.update(relationships=[{"columns": ["job_id"]}]),
        f"{base}.relationships[0]",
        "falta el campo obligatorio 'references'",
    )


# --- convergence ----------------------------------------------------------


def _matrix(states=None, missing=(), evidences=None, commands=None, duplicate=None):
    states = states or {}
    evidences = evidences or {}
    commands = commands or {}
    lines = [
        "# Convergencia",
        "",
        "| RF | Criterio resumido | Comando / prueba | Evidencia | Estado | Notas |",
        "|---|---|---|---|---|---|",
    ]
    for number in range(1, 14):
        rf = f"RF-{number}"
        if rf in missing:
            continue
        state = states.get(rf, "Pendiente")
        command = commands.get(rf, "pytest -q")
        evidence = evidences.get(rf, "—")
        lines.append(f"| {rf} | criterio | {command} | {evidence} | {state} | |")
        if duplicate == rf:
            lines.append(f"| {rf} | criterio | {command} | {evidence} | {state} | |")
    return "\n".join(lines) + "\n"


def _write_matrix(tmp_path, name="convergence.md", **kwargs):
    path = tmp_path / name
    path.write_text(_matrix(**kwargs), encoding="utf-8")
    return path


def test_convergence_complete_matrix_is_ok(tmp_path):
    path = _write_matrix(tmp_path)
    result = validate.check_convergence(path)
    assert result["ok"] is True
    assert result["rows"] == 13
    assert result["missing"] == []
    assert result["invalid"] == []
    assert result["by_status"] == {"Pendiente": 13}


def test_convergence_missing_row_is_detected(tmp_path):
    path = _write_matrix(tmp_path, missing=("RF-13",))
    result = validate.check_convergence(path)
    assert result["ok"] is False
    assert result["missing"] == ["RF-13"]


def test_convergence_invalid_state_is_detected(tmp_path):
    path = _write_matrix(tmp_path, states={"RF-3": "Done"})
    result = validate.check_convergence(path)
    assert result["ok"] is False
    assert any(problem.startswith("RF-3:") for problem in result["invalid"])


def test_convergence_missing_command_is_detected(tmp_path):
    path = _write_matrix(tmp_path, commands={"RF-2": "—"})
    result = validate.check_convergence(path)
    assert result["ok"] is False
    assert any("RF-2:" in problem and "sin comando" in problem for problem in result["invalid"])


def test_convergence_missing_evidence_when_in_progress_is_detected(tmp_path):
    path = _write_matrix(
        tmp_path,
        states={"RF-4": "En curso", "RF-5": "Verde"},
        evidences={"RF-4": "—", "RF-5": ""},
    )
    result = validate.check_convergence(path)
    assert result["ok"] is False
    assert any("RF-4:" in problem and "sin evidencia" in problem for problem in result["invalid"])
    assert any("RF-5:" in problem and "sin evidencia" in problem for problem in result["invalid"])

    pending = _write_matrix(tmp_path, "pending.md")
    assert validate.check_convergence(pending)["invalid"] == []


def test_convergence_duplicate_row_is_detected(tmp_path):
    path = _write_matrix(tmp_path, duplicate="RF-2")
    result = validate.check_convergence(path)
    assert result["ok"] is False
    assert any("fila duplicada" in problem for problem in result["invalid"])


def test_convergence_require_green_fails_for_pending_and_passes_for_green(tmp_path):
    pending = _write_matrix(tmp_path, name="pending.md")
    assert validate.check_convergence(pending, require_green=True)["ok"] is False

    green_states = {
        f"RF-{number}": ("Verde" if number % 2 else "Desviación aprobada")
        for number in range(1, 14)
    }
    green_evidences = {f"RF-{number}": "evidence.md" for number in range(1, 14)}
    green = _write_matrix(
        tmp_path,
        name="green.md",
        states=green_states,
        evidences=green_evidences,
    )
    assert validate.check_convergence(green, require_green=True)["ok"] is True


def test_convergence_cli_exit_codes(tmp_path, capsys):
    pending = _write_matrix(tmp_path, name="pending.md")
    assert cli.main(["convergence", "--check", str(pending)]) == 0
    capsys.readouterr()
    assert cli.main(["convergence", "--check", str(pending), "--require-green"]) == 1
    capsys.readouterr()
    invalid = _write_matrix(tmp_path, name="invalid.md", missing=("RF-7",))
    assert cli.main(["convergence", "--check", str(invalid)]) == 1
    capsys.readouterr()
    assert cli.main(["convergence", "--check", str(tmp_path / "missing.md")]) == 2
    capsys.readouterr()


def test_convergence_without_header_is_invalid(tmp_path):
    path = tmp_path / "empty.md"
    path.write_text("# Sin tabla\n", encoding="utf-8")
    result = validate.check_convergence(path)
    assert result["ok"] is False
    assert result["missing"] == list(validate.REQUIRED_RFS)
    assert any("cabecera" in problem for problem in result["invalid"])


def test_real_convergence_matrix_has_all_rows():
    result = validate.check_convergence(SPEC_CONVERGENCE)
    assert result["ok"] is True
    assert result["rows"] == 13
    assert result["missing"] == []
    assert result["invalid"] == []
    assert set(result["by_status"]) <= set(validate.ALLOWED_STATES)
    assert sum(result["by_status"].values()) == 13


# --- CLI validate ---------------------------------------------------------


def test_cli_validate_passes_with_valid_fixture_and_default_inventory(tmp_path, capsys):
    catalog, schemas = _metadata()
    metadata_dir = tmp_path / "metadata"
    _write_metadata_dir(metadata_dir, catalog, schemas)
    _write_json(metadata_dir / "inventory_reference.json", _inventory())
    code = cli.main(["validate", "--metadata-dir", str(metadata_dir)])
    captured = capsys.readouterr()
    assert code == 0
    payload = json.loads(captured.out)
    assert payload["ok"] is True
    assert payload["summary"]["catalog"] == "job_offers"
    assert "Metadatos válidos" in captured.err


def test_cli_validate_fails_with_invalid_fixture(tmp_path, capsys):
    catalog, schemas = _metadata()
    inventory = _inventory()
    del schemas["ops"]["tables"]["run_metrics"]
    metadata_dir = tmp_path / "metadata"
    _write_metadata_dir(metadata_dir, catalog, schemas)
    inventory_path = tmp_path / "inventory.json"
    _write_json(inventory_path, inventory)
    code = cli.main(
        [
            "validate",
            "--metadata-dir",
            str(metadata_dir),
            "--inventory",
            str(inventory_path),
        ]
    )
    captured = capsys.readouterr()
    assert code == 1
    payload = json.loads(captured.out)
    assert payload["ok"] is False
    assert "Metadatos inválidos" in captured.err
    assert "ops.tables.run_metrics" in captured.err
    assert "tabla viva sin describir ni excluir" in captured.err


def test_cli_validate_reports_load_errors_with_exit_code_2(tmp_path, capsys):
    assert cli.main(["validate", "--metadata-dir", str(tmp_path / "missing")]) == 2
    assert "Validación imposible" in capsys.readouterr().err

    catalog, schemas = _metadata()
    metadata_dir = tmp_path / "metadata"
    _write_metadata_dir(metadata_dir, catalog, schemas)
    assert cli.main(["validate", "--metadata-dir", str(metadata_dir)]) == 2
    assert "Validación imposible" in capsys.readouterr().err

    _write_json(metadata_dir / "inventory_reference.json", _inventory())
    (metadata_dir / "gold.json").write_text("{not json", encoding="utf-8")
    assert cli.main(["validate", "--metadata-dir", str(metadata_dir)]) == 2
    assert "Validación imposible" in capsys.readouterr().err


def test_cli_validate_accepts_inventory_and_catalog_selection(tmp_path, capsys):
    catalog, schemas, inventory = _env_fixture()
    inventory_path = tmp_path / "inventory.json"
    _write_json(inventory_path, inventory)
    with_exception = tmp_path / "with-exception"
    _write_metadata_dir(with_exception, catalog, schemas)
    code = cli.main(
        [
            "validate",
            "--metadata-dir",
            str(with_exception),
            "--inventory",
            str(inventory_path),
            "--catalog",
            "job_offers_dev",
        ]
    )
    captured = capsys.readouterr()
    assert code == 0
    payload = json.loads(captured.out)
    assert payload["summary"]["catalog"] == "job_offers_dev"
    assert payload["summary"]["environment"] == "dev"
    assert payload["summary"]["environment_exceptions_applied"] == 1

    without_exception_schemas = copy.deepcopy(schemas)
    without_exception_schemas["gold"]["environment_exceptions"] = []
    without_exception = tmp_path / "without-exception"
    _write_metadata_dir(without_exception, catalog, without_exception_schemas)
    prod_code = cli.main(
        [
            "validate",
            "--metadata-dir",
            str(without_exception),
            "--inventory",
            str(inventory_path),
            "--catalog",
            "job_offers",
        ]
    )
    capsys.readouterr()
    assert prod_code == 0
    dev_code = cli.main(
        [
            "validate",
            "--metadata-dir",
            str(without_exception),
            "--inventory",
            str(inventory_path),
            "--catalog",
            "job_offers_dev",
        ]
    )
    captured = capsys.readouterr()
    assert dev_code == 1
    assert "gold.tables.v_ai_review_sample" in captured.err


def _cli_path():
    return Path(__file__).resolve().parents[1] / "catalog_metadata" / "cli.py"


def test_cli_validate_invalid_utf8_returns_exit_code_2_without_traceback(tmp_path):
    catalog, schemas = _metadata()
    metadata_dir = tmp_path / "metadata"
    _write_metadata_dir(metadata_dir, catalog, schemas)
    inventory_path = tmp_path / "inventory.json"
    _write_json(inventory_path, _inventory())
    (metadata_dir / "gold.json").write_bytes(b"\xff\xfe not utf8")
    env = {**os.environ, "PYTHONIOENCODING": "cp1252"}
    completed = subprocess.run(
        [
            sys.executable,
            str(_cli_path()),
            "validate",
            "--metadata-dir",
            str(metadata_dir),
            "--inventory",
            str(inventory_path),
        ],
        capture_output=True,
        env=env,
    )
    stdout = completed.stdout.decode("cp1252", errors="replace")
    stderr = completed.stderr.decode("cp1252", errors="replace")
    assert completed.returncode == 2
    assert "Traceback" not in stdout
    assert "Traceback" not in stderr
    assert "Validación imposible" in stderr
    assert "UTF-8" in stderr
    assert stdout.strip() == ""


def test_cli_help_works_with_cp1252_pipe():
    env = {**os.environ, "PYTHONIOENCODING": "cp1252"}
    for args in (["--help"], ["validate", "--help"], ["convergence", "--help"]):
        completed = subprocess.run(
            [sys.executable, str(_cli_path()), *args],
            capture_output=True,
            env=env,
        )
        stdout = completed.stdout.decode("cp1252", errors="replace")
        stderr = completed.stderr.decode("cp1252", errors="replace")
        assert completed.returncode == 0, stderr
        assert "usage:" in stdout.lower()
        assert "Traceback" not in stderr
