"""Offline tests for the live state helpers and apply wrapper (spec 015, T-06).

Standard library + pytest only; no Spark, no network and no Databricks calls.
The fake Spark/Dbutils objects return synthetic rows and the notebook code is
executed locally with those fakes.
"""
import json
from pathlib import Path
import sys

import pytest

ROOT = Path(__file__).resolve().parents[2]
DATABRICKS_DIR = ROOT / "databricks_notebooks"
NOTEBOOK = DATABRICKS_DIR / "catalog_metadata_apply.ipynb"
JOB_FILE = ROOT / "resources" / "catalog_metadata.job.yml"
METADATA_DIR = DATABRICKS_DIR / "catalog_metadata" / "metadata"
sys.path.insert(0, str(DATABRICKS_DIR))

from catalog_metadata import ddl, state  # noqa: E402


class _Row:
    def __init__(self, data):
        self._data = dict(data)

    def asDict(self, recursive=False):
        return dict(self._data)


class _Result:
    def __init__(self, rows):
        self._rows = rows

    def collect(self):
        return list(self._rows)


class _FakeSpark:
    def __init__(self, responses):
        self._responses = dict(responses)
        self.calls = []
        self.ddl = []

    def sql(self, statement):
        self.calls.append(statement)
        if statement in self._responses:
            return _Result(self._responses[statement])
        self.ddl.append(statement)
        return _Result([])


class _Widgets:
    def __init__(self, values):
        self._values = dict(values)

    def text(self, name, default=""):
        self._values.setdefault(name, default)

    def get(self, name):
        return self._values.get(name, "")


class _Notebook:
    def __init__(self):
        self.exited = None

    def exit(self, value):
        self.exited = value

    def getContext(self):
        raise RuntimeError("no notebook context in offline tests")


class _Dbutils:
    def __init__(self, values):
        self.widgets = _Widgets(values)
        self.notebook = _Notebook()


def _row_list(rows):
    return [_Row(row) for row in rows]


def _responses_from_entry(entry, catalog, omit_table=None):
    queries = state.build_queries(catalog)
    schemas_rows = []
    tables_rows = []
    columns_rows = []
    schema_tags_rows = []
    table_tags_rows = []
    column_tags_rows = []
    catalog_tags_rows = [
        {"tag_name": key, "tag_value": value}
        for key, value in (entry.get("tags") or {}).items()
    ]
    schemas = entry.get("schemas") or {}
    schemas_rows = [
        {"schema_name": name, "comment": schema.get("comment")}
        for name, schema in schemas.items()
    ]
    for schema_name, schema in schemas.items():
        for key, value in (schema.get("tags") or {}).items():
            schema_tags_rows.append(
                {"schema_name": schema_name, "tag_name": key, "tag_value": value}
            )
        for table_name, table in (schema.get("tables") or {}).items():
            if omit_table == (schema_name, table_name):
                continue
            tables_rows.append(
                {
                    "table_schema": schema_name,
                    "table_name": table_name,
                    "table_type": table.get("table_type"),
                    "comment": table.get("comment"),
                }
            )
            for key, value in (table.get("tags") or {}).items():
                table_tags_rows.append(
                    {
                        "schema_name": schema_name,
                        "table_name": table_name,
                        "tag_name": key,
                        "tag_value": value,
                    }
                )
            for column in table.get("columns") or []:
                column_name = column["name"]
                nullable = column.get("nullable")
                columns_rows.append(
                    {
                        "table_schema": schema_name,
                        "table_name": table_name,
                        "column_name": column_name,
                        "full_data_type": column.get("type"),
                        "is_nullable": None if nullable is None else ("YES" if nullable else "NO"),
                        "comment": column.get("comment"),
                    }
                )
                for key, value in (column.get("tags") or {}).items():
                    column_tags_rows.append(
                        {
                            "schema_name": schema_name,
                            "table_name": table_name,
                            "column_name": column_name,
                            "tag_name": key,
                            "tag_value": value,
                        }
                    )
    describe = [
        {"info_name": "Catalog Name", "info_value": catalog},
        {"info_name": "Comment", "info_value": entry.get("comment")},
    ]
    return {
        queries["describe_catalog"]: _row_list(describe),
        queries["schemas"]: _row_list(schemas_rows),
        queries["tables"]: _row_list(tables_rows),
        queries["columns"]: _row_list(columns_rows),
        queries["catalog_tags"]: _row_list(catalog_tags_rows),
        queries["schema_tags"]: _row_list(schema_tags_rows),
        queries["table_tags"]: _row_list(table_tags_rows),
        queries["column_tags"]: _row_list(column_tags_rows),
    }


def _notebook_code():
    notebook = json.loads(NOTEBOOK.read_text(encoding="utf-8"))
    return "\n\n".join(
        "".join(cell["source"]) for cell in notebook["cells"] if cell["cell_type"] == "code"
    )


def _run_notebook(values, responses):
    dbutils = _Dbutils(values)
    spark = _FakeSpark(responses)
    namespace = {"dbutils": dbutils, "spark": spark, "__name__": "__main__"}
    exec(compile(_notebook_code(), str(NOTEBOOK), "exec"), namespace)
    return dbutils, spark


def _write_metadata_dir(directory):
    catalog = {
        "comment": "Catalog comment for the offline test suite.",
        "tags": {"domain": "job_offers", "managed_by": "talent-market-lens"},
    }
    (directory / "catalog.json").write_text(json.dumps(catalog), encoding="utf-8")
    for schema_name in ("bronze", "silver", "gold", "ops"):
        schema = {
            "schema": schema_name,
            "comment": f"Schema {schema_name} stores offline test data for the suite.",
            "tags": {
                "layer": schema_name,
                "domain": "job_offers",
                "managed_by": "talent-market-lens",
            },
            "exclusions": [],
            "environment_exceptions": [],
            "tables": {
                "sample_table": {
                    "comment": "Sample table used by the offline test suite.",
                    "grain": "One row per sample record of the offline test suite.",
                    "use_when": ["running offline tests"],
                    "avoid_when": ["answering production questions"],
                    "freshness": "Updated daily by the offline test suite.",
                    "caveats": [],
                    "tags": {
                        "layer": schema_name,
                        "domain": "job_offers",
                        "managed_by": "talent-market-lens",
                    },
                    "columns": {
                        "sample_id": {
                            "comment": "Identifier of the sample record.",
                            "tags": {"sensitivity": "none"},
                        }
                    },
                }
            },
        }
        (directory / f"{schema_name}.json").write_text(
            json.dumps(schema), encoding="utf-8"
        )


def _entry_from_metadata_dir(directory, catalog="job_offers_dev"):
    catalog_raw = json.loads((directory / "catalog.json").read_text(encoding="utf-8"))
    entry = {
        "comment": catalog_raw["comment"],
        "tags": catalog_raw["tags"],
        "schemas": {},
    }
    for schema_name in ("bronze", "silver", "gold", "ops"):
        raw = json.loads((directory / f"{schema_name}.json").read_text(encoding="utf-8"))
        schemas_entry = {
            "comment": raw["comment"],
            "tags": raw["tags"],
            "tables": {},
        }
        for table_name, table in raw["tables"].items():
            schemas_entry["tables"][table_name] = {
                "comment": table["comment"],
                "tags": table["tags"],
                "columns": [
                    {
                        "name": column_name,
                        "type": "string",
                        "nullable": True,
                        "comment": column["comment"],
                        "tags": column["tags"],
                    }
                    for column_name, column in table["columns"].items()
                ],
            }
        entry["schemas"][schema_name] = schemas_entry
    return entry


def test_infer_environment_suffix():
    assert state.infer_environment("job_offers_dev") == "dev"
    assert state.infer_environment("job_offers") == "prod"
    assert state.infer_environment("other_catalog") == "prod"
    with pytest.raises(ValueError):
        state.infer_environment("")
    with pytest.raises(ValueError):
        state.infer_environment("bad-name")


def test_build_queries_reads_information_schema_not_warehouse():
    queries = state.build_queries("job_offers_dev")
    assert set(queries) == {
        "describe_catalog",
        "schemas",
        "tables",
        "columns",
        "catalog_tags",
        "schema_tags",
        "table_tags",
        "column_tags",
    }
    assert queries["describe_catalog"] == "DESCRIBE CATALOG `job_offers_dev`"
    joined = " ".join(queries.values())
    assert "`job_offers_dev`.information_schema" in joined
    assert "warehouse" not in joined.lower()
    assert "http" not in joined.lower()
    for key in ("schemas", "tables", "columns", "schema_tags", "table_tags", "column_tags"):
        assert "'bronze', 'silver', 'gold', 'ops'" in queries[key]
    with pytest.raises(ValueError):
        state.build_queries("bad catalog")
    with pytest.raises(ValueError):
        state.build_queries("x`; DROP CATALOG y")


def test_parse_catalog_comment_variants():
    rows = [
        {"info_name": "Catalog Name", "info_value": "job_offers_dev"},
        {"info_name": "Comment", "info_value": "Catalog comment."},
    ]
    assert state.parse_catalog_comment(rows) == "Catalog comment."
    assert state.parse_catalog_comment([{"INFO_NAME": "comment", "INFO_VALUE": None}]) is None
    assert state.parse_catalog_comment([("Comment", "Tuple comment.")]) == "Tuple comment."
    assert state.parse_catalog_comment([{"info_name": "Owner", "info_value": "x"}]) is None


def test_build_inventory_shape_and_missing_schema_not_invented():
    schemas = [
        {"schema_name": "bronze", "comment": None},
        {"schema_name": "silver", "comment": "Silver comment."},
        {"schema_name": "gold", "comment": ""},
        {"schema_name": "ops", "comment": None},
    ]
    tables = [
        {"table_schema": "gold", "table_name": "fact_offers", "table_type": "MANAGED", "comment": None},
        {"table_schema": "default", "table_name": "ignored", "table_type": "MANAGED", "comment": None},
    ]
    columns = [
        {
            "table_schema": "gold",
            "table_name": "fact_offers",
            "column_name": "job_id",
            "full_data_type": "string",
            "is_nullable": "NO",
            "comment": None,
        },
        {
            "table_schema": "gold",
            "table_name": "fact_offers",
            "column_name": "salary_min",
            "full_data_type": "decimal(10,2)",
            "is_nullable": "YES",
            "comment": "Minimum salary.",
        },
    ]
    tags = [
        {"schema_name": "gold", "tag_name": "layer", "tag_value": "gold"},
        {"table_name": "fact_offers", "schema_name": "gold", "tag_name": "domain", "tag_value": "job_offers"},
        {
            "schema_name": "gold",
            "table_name": "fact_offers",
            "column_name": "job_id",
            "tag_name": "sensitivity",
            "tag_value": "none",
        },
    ]
    inventory = state.build_inventory(
        "job_offers_dev",
        "dev",
        None,
        schemas,
        tables,
        columns,
        catalog_tags=[{"tag_name": "domain", "tag_value": "job_offers"}],
        schema_tags=tags[:1],
        table_tags=tags[1:2],
        column_tags=tags[2:],
    )
    catalog_entry = inventory["catalogs"]["job_offers_dev"]
    assert inventory["reference"] == {"catalog": "job_offers_dev"}
    assert catalog_entry["environment"] == "dev"
    assert catalog_entry["tags"] == {"domain": "job_offers"}
    assert set(catalog_entry["schemas"]) == {"bronze", "silver", "gold", "ops"}
    assert "default" not in catalog_entry["schemas"]
    gold = catalog_entry["schemas"]["gold"]
    assert gold["comment"] == ""
    assert gold["tags"] == {"layer": "gold"}
    table = gold["tables"]["fact_offers"]
    assert table["table_type"] == "MANAGED"
    assert table["tags"] == {"domain": "job_offers"}
    assert [column["name"] for column in table["columns"]] == ["job_id", "salary_min"]
    assert table["columns"][0]["nullable"] is False
    assert table["columns"][0]["tags"] == {"sensitivity": "none"}
    assert table["columns"][1]["nullable"] is True
    assert table["columns"][1]["comment"] == "Minimum salary."

    missing_schema_inventory = state.build_inventory(
        "job_offers_dev", "dev", None, schemas[:3], tables, columns
    )
    assert "ops" not in missing_schema_inventory["catalogs"]["job_offers_dev"]["schemas"]
    with pytest.raises(ValueError):
        state.build_inventory("job_offers_dev", "staging", None, [], [], [])


def test_notebook_applies_reference_plan_with_fake_spark(capsys):
    inventory = json.loads(
        (METADATA_DIR / "inventory_reference.json").read_text(encoding="utf-8")
    )
    expected = ddl.build_plan_from_directory(
        METADATA_DIR,
        inventory_path=METADATA_DIR / "inventory_reference.json",
        catalog_name="job_offers_dev",
    )
    assert expected["ok"] and expected["changes"] > 0
    responses = _responses_from_entry(
        inventory["catalogs"]["job_offers_dev"], "job_offers_dev"
    )
    dbutils, spark = _run_notebook(
        {"catalog": "job_offers_dev", "metadata_dir": str(METADATA_DIR)}, responses
    )
    payload = json.loads(dbutils.notebook.exited)
    assert payload["status"] == "ok"
    assert payload["catalog"] == "job_offers_dev"
    assert payload["environment"] == "dev"
    assert payload["changes"] == expected["changes"]
    assert payload["statements"] == expected["changes"]
    assert payload["statements_executed"] == expected["changes"]
    assert payload["summary"] == expected["summary"]
    assert spark.ddl == expected["statements"]
    assert "0 changes" not in capsys.readouterr().out


def test_notebook_zero_changes_skips_spark_sql(tmp_path, capsys):
    _write_metadata_dir(tmp_path)
    entry = _entry_from_metadata_dir(tmp_path)
    responses = _responses_from_entry(entry, "job_offers_dev")
    dbutils, spark = _run_notebook(
        {"catalog": "job_offers_dev", "metadata_dir": str(tmp_path)}, responses
    )
    payload = json.loads(dbutils.notebook.exited)
    assert payload["changes"] == 0
    assert payload["statements"] == 0
    assert payload["statements_executed"] == 0
    assert spark.ddl == []
    assert len(spark.calls) == 8
    assert "0 changes" in capsys.readouterr().out


def test_notebook_invalid_plan_fails_without_executing_ddl(capsys):
    inventory = json.loads(
        (METADATA_DIR / "inventory_reference.json").read_text(encoding="utf-8")
    )
    responses = _responses_from_entry(
        inventory["catalogs"]["job_offers_dev"],
        "job_offers_dev",
        omit_table=("gold", "fact_offers"),
    )
    dbutils = _Dbutils(
        {"catalog": "job_offers_dev", "metadata_dir": str(METADATA_DIR)}
    )
    spark = _FakeSpark(responses)
    namespace = {"dbutils": dbutils, "spark": spark, "__name__": "__main__"}
    code = compile(_notebook_code(), str(NOTEBOOK), "exec")
    with pytest.raises(RuntimeError, match="no se ejecutó ninguna sentencia"):
        exec(code, namespace)
    assert spark.ddl == []
    assert len(spark.calls) == 8
    assert dbutils.notebook.exited is None
    output = capsys.readouterr().out
    assert "Metadatos inválidos" in output
    assert "fact_offers" in output


def test_notebook_requires_catalog_widget():
    with pytest.raises(ValueError, match="catalog"):
        _run_notebook({"catalog": "", "metadata_dir": str(METADATA_DIR)}, {})


def test_notebook_structure_and_default_safety():
    notebook = json.loads(NOTEBOOK.read_text(encoding="utf-8"))
    source = "\n".join(
        "".join(cell["source"]) for cell in notebook["cells"] if cell["cell_type"] == "code"
    )
    assert 'dbutils.widgets.text("catalog", "")' in source
    assert 'dbutils.widgets.text("metadata_dir", "")' in source
    assert "loader.load_raw_metadata(METADATA_DIR)" in source
    assert "ddl.build_plan(catalog_raw, schema_raws, inventory, catalog_name=CATALOG)" in source
    assert "spark.sql(statement)" in source
    assert 'raise RuntimeError' in source
    assert '"0 changes"' in source
    assert "dbutils.notebook.exit(json.dumps(summary" in source
    assert "warehouse" not in source.lower()
    assert "requests" not in source


def test_catalog_metadata_job_definition():
    text = JOB_FILE.read_text(encoding="utf-8")
    assert "catalog_metadata:" in text
    assert "name: Catalog Metadata" in text
    assert "schedule:" not in text
    assert "max_concurrent_runs: 1" in text
    assert "task_key: apply_catalog_metadata" in text
    assert "notebook_path: ${workspace.file_path}/databricks_notebooks/catalog_metadata_apply.ipynb" in text
    assert "catalog: ${var.catalog}" in text
    assert "metadata_dir: ${workspace.file_path}/databricks_notebooks/catalog_metadata/metadata" in text
    assert "source: WORKSPACE" in text
    assert "run_if: ALL_SUCCESS" in text
    assert "job_cluster_key: tm-lens-catalog-metadata" in text
    assert 'node_type_id: Standard_D4ds_v4' in text
    assert "spark_version: 17.3.x-scala2.13" in text
    assert "is_single_node: true" in text
    assert "data_security_mode: DATA_SECURITY_MODE_DEDICATED" in text
    assert "runtime_engine: STANDARD" in text
    assert "kind: CLASSIC_PREVIEW" in text
    assert '"project": "talent-market-lens"' in text
    assert "timeout_seconds: 1200" in text
