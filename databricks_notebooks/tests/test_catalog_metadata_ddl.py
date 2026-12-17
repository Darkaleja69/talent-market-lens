"""Offline tests for the catalog metadata DDL diff generator (spec 015, T-03).

Standard library + pytest only; no Spark, no network. Fixtures are synthetic
and contain no real data or PII. Test names include ``missing``/``invalid`` for
the RF-8 filter documented in specs/015-Catalog-Metadata/spec.md.
"""
import copy
import json
import os
from pathlib import Path
import subprocess
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from catalog_metadata import cli, ddl, model  # noqa: E402

DEFAULT_LIVE = {
    "bronze": {"indeed": ["job_key", "title"]},
    "silver": {"offers_indeed": ["job_id", "description_clean"]},
    "gold": {
        "fact_offers": ["job_id", "description_clean"],
        "fact_offer_skills": ["job_id", "skill"],
    },
    "ops": {"run_metrics": ["run_id", "metric"]},
}


def _desired_metadata(live=None):
    live = copy.deepcopy(DEFAULT_LIVE if live is None else live)
    schema_raws = {}
    for schema_name in model.SCHEMA_NAMES:
        tables = {}
        for table_name, columns in live.get(schema_name, {}).items():
            tables[table_name] = {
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
                "columns": {
                    column: {
                        "comment": f"Stores the {column.replace('_', ' ')} value for each record.",
                        "tags": {"sensitivity": "none"},
                    }
                    for column in columns
                },
            }
        schema_raws[schema_name] = {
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
    catalog = {
        "comment": "Central analytical catalog for Talent Market Lens job offer data.",
        "tags": {"domain": "job_offers", "managed_by": "talent-market-lens"},
    }
    return catalog, schema_raws


def _empty_current(live=None):
    live = copy.deepcopy(DEFAULT_LIVE if live is None else live)
    schemas = {}
    for schema_name in model.SCHEMA_NAMES:
        tables = {}
        for table_name, columns in live.get(schema_name, {}).items():
            tables[table_name] = {
                "comment": None,
                "tags": {},
                "columns": [
                    {"name": column, "comment": None, "tags": {}} for column in columns
                ],
            }
        schemas[schema_name] = {"comment": "", "tags": {}, "tables": tables}
    return {"comment": None, "tags": {}, "schemas": schemas}


def _current_from_metadata(catalog, schema_raws):
    schemas = {}
    for schema_name in model.SCHEMA_NAMES:
        raw_schema = schema_raws[schema_name]
        tables = {}
        for table_name, raw_table in raw_schema["tables"].items():
            tables[table_name] = {
                "comment": raw_table["comment"],
                "tags": dict(raw_table["tags"]),
                "columns": [
                    {
                        "name": column_name,
                        "comment": raw_column["comment"],
                        "tags": dict(raw_column["tags"]),
                    }
                    for column_name, raw_column in raw_table["columns"].items()
                ],
            }
        schemas[schema_name] = {
            "comment": raw_schema["comment"],
            "tags": dict(raw_schema["tags"]),
            "tables": tables,
        }
    return {
        "comment": catalog["comment"],
        "tags": dict(catalog["tags"]),
        "schemas": schemas,
    }


def _catalog_entry(environment, current):
    return {
        "environment": environment,
        "comment": current["comment"],
        "tags": current["tags"],
        "schemas": {
            name: {
                "comment": schema["comment"],
                "tags": schema["tags"],
                "tables": schema["tables"],
            }
            for name, schema in current["schemas"].items()
        },
    }


def _inventory(current=None, catalog_name="job_offers", environment="prod"):
    current = _empty_current() if current is None else current
    return {
        "schema_version": "1.0",
        "reference": {"catalog": catalog_name, "environment": environment},
        "catalogs": {catalog_name: _catalog_entry(environment, current)},
    }


def _env_fixture():
    prod_live = copy.deepcopy(DEFAULT_LIVE)
    prod_live["gold"]["v_ai_review_sample"] = ["offer_id", "review_status"]
    catalog, schemas = _desired_metadata(prod_live)
    schemas["gold"]["environment_exceptions"].append(
        {
            "object": "v_ai_review_sample",
            "environments": ["dev"],
            "reason": "Prod-only review view; it is not created in the dev catalog.",
        }
    )
    inventory = {
        "schema_version": "1.0",
        "reference": {"catalog": "job_offers", "environment": "prod"},
        "catalogs": {
            "job_offers": _catalog_entry("prod", _empty_current(prod_live)),
            "job_offers_dev": _catalog_entry("dev", _empty_current()),
        },
    }
    return catalog, schemas, inventory


def _write_json(path, payload):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def _write_metadata_dir(directory, catalog, schemas):
    directory.mkdir(parents=True, exist_ok=True)
    _write_json(directory / "catalog.json", catalog)
    for name, raw in schemas.items():
        _write_json(directory / f"{name}.json", raw)


def _cli_path():
    return Path(__file__).resolve().parents[1] / "catalog_metadata" / "cli.py"


# --- statement generation ------------------------------------------------


def test_ddl_generates_statements_for_all_four_levels():
    catalog, schemas = _desired_metadata()
    plan = ddl.build_plan(catalog, schemas, _inventory())
    assert plan["ok"] is True
    assert plan["errors"] == []
    assert plan["catalog"] == "job_offers"
    assert plan["environment"] == "prod"
    assert plan["changes"] == len(plan["statements"]) == 40
    assert plan["summary"] == {
        "catalog_comment": 1,
        "catalog_tags": 1,
        "schema_comment": 4,
        "schema_tags": 4,
        "table_comment": 5,
        "table_tags": 5,
        "column_comment": 10,
        "column_tags": 10,
    }
    sql = "\n".join(plan["statements"])
    assert (
        "COMMENT ON CATALOG `job_offers` IS "
        "'Central analytical catalog for Talent Market Lens job offer data.'"
    ) in sql
    assert (
        "ALTER CATALOG `job_offers` SET TAGS "
        "('domain' = 'job_offers', 'managed_by' = 'talent-market-lens')"
    ) in sql
    assert (
        "COMMENT ON SCHEMA `job_offers`.`gold` IS "
        "'Schema gold stores curated data for the job offers project.'"
    ) in sql
    assert (
        "ALTER SCHEMA `job_offers`.`gold` SET TAGS "
        "('domain' = 'job_offers', 'layer' = 'gold', 'managed_by' = 'talent-market-lens')"
    ) in sql
    assert (
        "COMMENT ON TABLE `job_offers`.`gold`.`fact_offers` IS "
        "'Table fact_offers supports business analysis for the job offers model.'"
    ) in sql
    assert (
        "ALTER TABLE `job_offers`.`gold`.`fact_offers` SET TAGS "
        "('domain' = 'job_offers', 'layer' = 'gold', 'managed_by' = 'talent-market-lens')"
    ) in sql
    assert (
        "ALTER TABLE `job_offers`.`gold`.`fact_offers` ALTER COLUMN `job_id` COMMENT "
        "'Stores the job id value for each record.'"
    ) in sql
    assert (
        "ALTER TABLE `job_offers`.`gold`.`fact_offers` ALTER COLUMN `job_id` SET TAGS "
        "('sensitivity' = 'none')"
    ) in sql


def test_ddl_never_applies_primary_or_foreign_key_constraints():
    catalog, schemas = _desired_metadata()
    schemas["gold"]["tables"]["fact_offer_skills"]["primary_key"] = ["job_id", "skill"]
    schemas["gold"]["tables"]["fact_offer_skills"]["relationships"] = [
        {"columns": ["job_id"], "references": "gold.fact_offers.job_id"}
    ]
    plan = ddl.build_plan(catalog, schemas, _inventory())
    assert plan["ok"] is True
    upper = "\n".join(plan["statements"]).upper()
    for forbidden in ("CONSTRAINT", "PRIMARY KEY", "FOREIGN KEY", "REFERENCES"):
        assert forbidden not in upper


def test_ddl_escapes_sql_literals_and_identifiers():
    assert ddl.quote_literal("O'Connell") == "'O\\'Connell'"
    assert ddl.quote_literal("a\\b") == "'a\\\\b'"
    assert ddl.quote_literal("line\nnext\tcol\rcell") == "'line\\nnext\\tcol\\rcell'"
    assert ddl.quote_literal("price in $") == "'price in \\$'"
    assert ddl.quote_identifier("plain_name") == "`plain_name`"
    assert ddl.quote_identifier("weird`name") == "`weird``name`"
    assert (
        ddl.quote_identifier("x`; DROP TABLE y; --") == "`x``; DROP TABLE y; --`"
    )
    with pytest.raises(ValueError):
        ddl.quote_identifier("bad\nname")
    with pytest.raises(ValueError):
        ddl.quote_identifier("")
    with pytest.raises(ValueError):
        ddl.quote_literal("bad\x00value")


def test_ddl_escapes_quotes_and_backslashes_in_generated_comments():
    catalog, schemas = _desired_metadata()
    catalog["comment"] = "Central catalog for Engineer's offers and C:\\data paths."
    plan = ddl.build_plan(catalog, schemas, _inventory())
    assert plan["ok"] is True
    statement = next(
        sql for sql in plan["statements"] if sql.startswith("COMMENT ON CATALOG")
    )
    assert statement == (
        "COMMENT ON CATALOG `job_offers` IS "
        "'Central catalog for Engineer\\'s offers and C:\\\\data paths.'"
    )


def test_ddl_quotes_catalog_names_with_backticks_safely():
    catalog, schemas = _desired_metadata()
    weird_catalog = "cat`name"
    inventory = _inventory()
    entry = inventory["catalogs"].pop("job_offers")
    inventory["catalogs"][weird_catalog] = entry
    inventory["reference"]["catalog"] = weird_catalog
    plan = ddl.build_plan(catalog, schemas, inventory)
    assert plan["ok"] is True
    assert plan["statements"][0].startswith("COMMENT ON CATALOG `cat``name` IS ")


# --- tags and idempotency ------------------------------------------------


def test_ddl_tags_only_sets_new_or_changed_declared_keys():
    catalog, schemas = _desired_metadata()
    current = _current_from_metadata(catalog, schemas)
    current["tags"] = {
        "domain": "job_offers",
        "managed_by": "someone-else",
        "owner": "analytics",
    }
    tables = current["schemas"]["gold"]["tables"]
    tables["fact_offers"]["tags"]["legacy"] = "keep"
    tables["fact_offer_skills"]["tags"] = {
        "layer": "gold",
        "domain": "wrong",
        "managed_by": "talent-market-lens",
        "sensitivity": "internal",
    }
    plan = ddl.build_plan(catalog, schemas, _inventory(current))
    assert plan["ok"] is True
    assert plan["changes"] == 2
    assert plan["summary"]["catalog_tags"] == 1
    assert plan["summary"]["table_tags"] == 1
    assert plan["statements"] == [
        "ALTER CATALOG `job_offers` SET TAGS ('managed_by' = 'talent-market-lens')",
        "ALTER TABLE `job_offers`.`gold`.`fact_offer_skills` SET TAGS "
        "('domain' = 'job_offers')",
    ]
    sql = "\n".join(plan["statements"])
    assert "UNSET TAGS" not in sql
    assert "owner" not in sql
    assert "legacy" not in sql
    assert "sensitivity" not in sql


def test_ddl_is_idempotent_when_desired_matches_current():
    catalog, schemas = _desired_metadata()
    current = _current_from_metadata(catalog, schemas)
    plan = ddl.build_plan(catalog, schemas, _inventory(current))
    assert plan["ok"] is True
    assert plan["errors"] == []
    assert plan["changes"] == 0
    assert plan["statements"] == []
    assert set(plan["summary"]) == set(ddl.SUMMARY_KEYS)
    assert all(value == 0 for value in plan["summary"].values())


def test_ddl_partial_changes_only_emit_changed_columns_and_tags():
    catalog, schemas = _desired_metadata()
    current = _current_from_metadata(catalog, schemas)
    columns = current["schemas"]["gold"]["tables"]["fact_offers"]["columns"]
    columns[0]["comment"] = "Old comment for the job id column."
    columns[1]["tags"] = {"sensitivity": "restricted"}
    plan = ddl.build_plan(catalog, schemas, _inventory(current))
    assert plan["ok"] is True
    assert plan["changes"] == 2
    assert plan["summary"]["column_comment"] == 1
    assert plan["summary"]["column_tags"] == 1
    assert sum(plan["summary"].values()) == 2
    assert plan["statements"] == [
        "ALTER TABLE `job_offers`.`gold`.`fact_offers` ALTER COLUMN "
        "`description_clean` SET TAGS ('sensitivity' = 'none')",
        "ALTER TABLE `job_offers`.`gold`.`fact_offers` ALTER COLUMN `job_id` "
        "COMMENT 'Stores the job id value for each record.'",
    ]


def test_ddl_view_columns_use_comment_on_column_and_set_tag_on_column():
    catalog, schemas = _desired_metadata()
    current = _empty_current()
    current["schemas"]["gold"]["tables"]["fact_offers"]["table_type"] = "VIEW"
    plan = ddl.build_plan(catalog, schemas, _inventory(current))
    assert plan["ok"] is True
    sql = "\n".join(plan["statements"])
    view_ref = "`job_offers`.`gold`.`fact_offers`"
    column_ref = f"{view_ref}.`job_id`"
    assert f"COMMENT ON TABLE {view_ref} IS " in sql
    assert f"ALTER TABLE {view_ref} SET TAGS (" in sql
    assert f"ALTER TABLE {view_ref} ALTER COLUMN" not in sql
    assert (
        f"COMMENT ON COLUMN {column_ref} IS "
        "'Stores the job id value for each record.'"
    ) in sql
    assert f"SET TAG ON COLUMN {column_ref} `sensitivity` = `none`" in sql
    other_table = "`job_offers`.`gold`.`fact_offer_skills`"
    assert (
        f"ALTER TABLE {other_table} ALTER COLUMN `job_id` COMMENT "
        "'Stores the job id value for each record.'"
    ) in sql
    assert f"ALTER TABLE {other_table} ALTER COLUMN `job_id` SET TAGS (" in sql


def test_ddl_view_column_tag_update_unsets_then_sets():
    catalog, schemas = _desired_metadata()
    current = _current_from_metadata(catalog, schemas)
    table = current["schemas"]["gold"]["tables"]["fact_offers"]
    table["table_type"] = "VIEW"
    column = table["columns"][0]
    assert column["name"] == "job_id"
    column["tags"] = {"sensitivity": "internal", "kept_by_other_team": "yes"}
    plan = ddl.build_plan(catalog, schemas, _inventory(current))
    assert plan["ok"] is True
    view_column = "`job_offers`.`gold`.`fact_offers`.`job_id`"
    statements = plan["statements"]
    unset_sql = f"UNSET TAG ON COLUMN {view_column} `sensitivity`"
    set_sql = f"SET TAG ON COLUMN {view_column} `sensitivity` = `none`"
    assert unset_sql in statements
    assert set_sql in statements
    assert statements.index(unset_sql) < statements.index(set_sql)
    assert all("kept_by_other_team" not in statement for statement in statements)


def test_ddl_view_column_identical_metadata_is_idempotent():
    catalog, schemas = _desired_metadata()
    current = _current_from_metadata(catalog, schemas)
    current["schemas"]["gold"]["tables"]["fact_offers"]["table_type"] = "VIEW"
    plan = ddl.build_plan(catalog, schemas, _inventory(current))
    assert plan["ok"] is True
    assert plan["changes"] == 0
    assert plan["statements"] == []


# --- RF-8 safety and environment exceptions ------------------------------


def test_ddl_environment_exception_skips_missing_table_in_dev():
    catalog, schemas, inventory = _env_fixture()
    dev_plan = ddl.build_plan(catalog, schemas, inventory, catalog_name="job_offers_dev")
    assert dev_plan["ok"] is True
    assert dev_plan["environment"] == "dev"
    assert dev_plan["changes"] > 0
    assert dev_plan["summary"]["table_comment"] == 5
    assert all("v_ai_review_sample" not in sql for sql in dev_plan["statements"])

    prod_plan = ddl.build_plan(catalog, schemas, inventory, catalog_name="job_offers")
    assert prod_plan["ok"] is True
    assert prod_plan["environment"] == "prod"
    assert prod_plan["summary"]["table_comment"] == 6
    assert any("v_ai_review_sample" in sql for sql in prod_plan["statements"])
    assert prod_plan["changes"] > dev_plan["changes"]


def test_ddl_missing_declared_table_in_environment_without_exception_fails():
    catalog, schemas, inventory = _env_fixture()
    without_exception = copy.deepcopy(schemas)
    without_exception["gold"]["environment_exceptions"] = []
    plan = ddl.build_plan(
        catalog, without_exception, inventory, catalog_name="job_offers_dev"
    )
    assert plan["ok"] is False
    assert plan["statements"] == []
    assert plan["changes"] == 0
    assert all(value == 0 for value in plan["summary"].values())
    assert any(
        "gold.tables.v_ai_review_sample" in error["path"]
        and "sin excepción de entorno justificada" in error["message"]
        for error in plan["errors"]
    )


def test_ddl_missing_declared_column_fails_without_statements():
    catalog, schemas = _desired_metadata()
    current = _current_from_metadata(catalog, schemas)
    table = current["schemas"]["gold"]["tables"]["fact_offers"]
    table["columns"] = [
        column for column in table["columns"] if column["name"] != "description_clean"
    ]
    plan = ddl.build_plan(catalog, schemas, _inventory(current))
    assert plan["ok"] is False
    assert plan["statements"] == []
    assert plan["changes"] == 0
    assert all(value == 0 for value in plan["summary"].values())
    assert any(
        "gold.tables.fact_offers.columns.description_clean" in error["path"]
        for error in plan["errors"]
    )


def test_ddl_missing_catalog_and_schema_fail():
    catalog, schemas = _desired_metadata()
    inventory = _inventory()
    unknown_catalog = ddl.build_plan(
        catalog, schemas, inventory, catalog_name="job_offers_dev"
    )
    assert unknown_catalog["ok"] is False
    assert unknown_catalog["statements"] == []
    assert unknown_catalog["changes"] == 0
    assert unknown_catalog["catalog"] == "job_offers_dev"
    assert any(
        "job_offers_dev" in error["message"] for error in unknown_catalog["errors"]
    )

    catalog_no_ops, schemas_no_ops = _desired_metadata()
    schemas_no_ops["ops"]["tables"] = {}
    current = _current_from_metadata(catalog_no_ops, schemas_no_ops)
    del current["schemas"]["ops"]
    plan = ddl.build_plan(catalog_no_ops, schemas_no_ops, _inventory(current))
    assert plan["ok"] is False
    assert plan["statements"] == []
    assert any(
        "esquema desconocido" in error["message"] and "ops" in error["message"]
        for error in plan["errors"]
    )


def test_ddl_invalid_metadata_returns_errors_without_statements():
    catalog, schemas = _desired_metadata()
    del catalog["tags"]["managed_by"]
    plan = ddl.build_plan(catalog, schemas, _inventory())
    assert plan["ok"] is False
    assert plan["statements"] == []
    assert plan["changes"] == 0
    assert any("managed_by" in error["message"] for error in plan["errors"])

    catalog2, schemas2 = _desired_metadata()
    schemas2["gold"]["tags"]["layer"] = "silver"
    plan2 = ddl.build_plan(catalog2, schemas2, _inventory())
    assert plan2["ok"] is False
    assert plan2["statements"] == []
    assert any("layer" in error["path"] for error in plan2["errors"])


def test_ddl_invalid_environment_exception_returns_errors_without_statements():
    catalog, schemas, inventory = _env_fixture()
    schemas["gold"]["environment_exceptions"][0]["environments"] = ["dev", "prod"]
    plan = ddl.build_plan(catalog, schemas, inventory, catalog_name="job_offers_dev")
    assert plan["ok"] is False
    assert plan["statements"] == []
    assert any(
        "no puede cubrir todos los entornos" in error["message"]
        for error in plan["errors"]
    )

    catalog2, schemas2, inventory2 = _env_fixture()
    schemas2["gold"]["environment_exceptions"].append(
        {
            "object": "ghost_table",
            "environments": ["dev"],
            "reason": "Ghost table is absent from the dev catalog.",
        }
    )
    plan2 = ddl.build_plan(catalog2, schemas2, inventory2, catalog_name="job_offers_dev")
    assert plan2["ok"] is False
    assert plan2["statements"] == []
    assert any(
        "gold.environment_exceptions[1].object" in error["path"]
        for error in plan2["errors"]
    )

    catalog3, schemas3, inventory3 = _env_fixture()
    prod_entry = copy.deepcopy(inventory3["catalogs"]["job_offers"])
    prod_entry["schemas"]["gold"]["tables"].pop("v_ai_review_sample")
    inventory3["catalogs"]["job_offers"] = prod_entry
    plan3 = ddl.build_plan(catalog3, schemas3, inventory3, catalog_name="job_offers")
    assert plan3["ok"] is False
    assert plan3["statements"] == []
    assert any(
        "v_ai_review_sample" in error["path"] or "v_ai_review_sample" in error["message"]
        for error in plan3["errors"]
    )


def test_ddl_invalid_current_state_returns_errors_without_statements():
    catalog, schemas = _desired_metadata()
    current = _current_from_metadata(catalog, schemas)
    current["schemas"]["gold"]["tables"]["fact_offers"]["comment"] = 123
    plan = ddl.build_plan(catalog, schemas, _inventory(current))
    assert plan["ok"] is False
    assert plan["statements"] == []
    assert plan["changes"] == 0
    assert all(value == 0 for value in plan["summary"].values())
    assert any(
        "comentario actual inválido" in error["message"]
        and "gold.tables.fact_offers.comment" == error["path"]
        for error in plan["errors"]
    )


# --- CLI ------------------------------------------------------------------


def test_cli_ddl_dry_run_outputs_statements_and_zero_changes(tmp_path, capsys):
    catalog, schemas = _desired_metadata()
    metadata_dir = tmp_path / "metadata"
    _write_metadata_dir(metadata_dir, catalog, schemas)
    inventory_path = tmp_path / "inventory.json"
    _write_json(inventory_path, _inventory())

    code = cli.main(
        [
            "ddl",
            "--dry-run",
            "--metadata-dir",
            str(metadata_dir),
            "--inventory",
            str(inventory_path),
        ]
    )
    captured = capsys.readouterr()
    assert code == 0
    assert "COMMENT ON CATALOG `job_offers` IS" in captured.out
    assert captured.out.strip().endswith(";")
    assert len([line for line in captured.out.splitlines() if line.strip()]) == 40
    assert "DDL calculado para job_offers (prod): 40 cambio(s), 40 sentencia(s)." in captured.err

    current = _current_from_metadata(catalog, schemas)
    _write_json(inventory_path, _inventory(current))
    code = cli.main(
        [
            "ddl",
            "--dry-run",
            "--metadata-dir",
            str(metadata_dir),
            "--inventory",
            str(inventory_path),
        ]
    )
    captured = capsys.readouterr()
    assert code == 0
    assert captured.out.strip() == "0 changes"
    assert "0 cambio(s), 0 sentencia(s)" in captured.err


def test_cli_ddl_dry_run_exit_codes_for_invalid_and_unreadable_inputs(tmp_path, capsys):
    catalog, schemas = _desired_metadata()
    metadata_dir = tmp_path / "metadata"
    _write_metadata_dir(metadata_dir, catalog, schemas)
    inventory_path = tmp_path / "inventory.json"
    _write_json(inventory_path, _inventory())

    bad_catalog = copy.deepcopy(catalog)
    del bad_catalog["tags"]["managed_by"]
    bad_dir = tmp_path / "bad-metadata"
    _write_metadata_dir(bad_dir, bad_catalog, schemas)
    code = cli.main(
        [
            "ddl",
            "--dry-run",
            "--metadata-dir",
            str(bad_dir),
            "--inventory",
            str(inventory_path),
        ]
    )
    captured = capsys.readouterr()
    assert code == 1
    assert captured.out == ""
    assert "DDL inválido" in captured.err
    assert "managed_by" in captured.err

    code = cli.main(
        [
            "ddl",
            "--dry-run",
            "--json",
            "--metadata-dir",
            str(bad_dir),
            "--inventory",
            str(inventory_path),
        ]
    )
    captured = capsys.readouterr()
    assert code == 1
    payload = json.loads(captured.out)
    assert payload["ok"] is False
    assert payload["changes"] == 0
    assert payload["statements"] == []
    assert payload["errors"]

    code = cli.main(
        [
            "ddl",
            "--dry-run",
            "--metadata-dir",
            str(tmp_path / "missing"),
            "--inventory",
            str(inventory_path),
        ]
    )
    captured = capsys.readouterr()
    assert code == 2
    assert captured.out == ""
    assert "DDL imposible" in captured.err

    broken_dir = tmp_path / "broken"
    _write_metadata_dir(broken_dir, catalog, schemas)
    (broken_dir / "gold.json").write_text("{not json", encoding="utf-8")
    code = cli.main(
        [
            "ddl",
            "--dry-run",
            "--metadata-dir",
            str(broken_dir),
            "--inventory",
            str(inventory_path),
        ]
    )
    captured = capsys.readouterr()
    assert code == 2
    assert "DDL imposible" in captured.err


def test_cli_ddl_json_output_and_catalog_selection(tmp_path, capsys):
    catalog, schemas, inventory = _env_fixture()
    metadata_dir = tmp_path / "metadata"
    _write_metadata_dir(metadata_dir, catalog, schemas)
    inventory_path = tmp_path / "inventory.json"
    _write_json(inventory_path, inventory)
    code = cli.main(
        [
            "ddl",
            "--dry-run",
            "--json",
            "--metadata-dir",
            str(metadata_dir),
            "--inventory",
            str(inventory_path),
            "--catalog",
            "job_offers_dev",
        ]
    )
    captured = capsys.readouterr()
    assert code == 0
    payload = json.loads(captured.out)
    assert payload["ok"] is True
    assert payload["catalog"] == "job_offers_dev"
    assert payload["environment"] == "dev"
    assert payload["changes"] == len(payload["statements"]) > 0
    assert payload["summary"]["table_comment"] == 5
    assert all("v_ai_review_sample" not in sql for sql in payload["statements"])


def test_cli_ddl_default_inventory_requires_dry_run_and_help_cp1252(tmp_path, capsys):
    catalog, schemas = _desired_metadata()
    metadata_dir = tmp_path / "metadata"
    _write_metadata_dir(metadata_dir, catalog, schemas)
    _write_json(metadata_dir / "inventory_reference.json", _inventory())
    code = cli.main(["ddl", "--dry-run", "--metadata-dir", str(metadata_dir)])
    captured = capsys.readouterr()
    assert code == 0
    assert "COMMENT ON CATALOG `job_offers` IS" in captured.out

    with pytest.raises(SystemExit) as excinfo:
        cli.main(["ddl", "--metadata-dir", str(metadata_dir)])
    assert excinfo.value.code == 2
    capsys.readouterr()

    env = {**os.environ, "PYTHONIOENCODING": "cp1252"}
    for args in (["--help"], ["ddl", "--help"]):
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
