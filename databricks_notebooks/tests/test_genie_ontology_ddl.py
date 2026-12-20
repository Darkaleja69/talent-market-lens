"""Offline tests for the Genie ontology DDL/diff plan, certification, Pages REST
and job wrapper contract (spec 016, T-04).

Standard library + pytest only; no Spark, no network, no SQL warehouse. The
fixtures are synthetic and contain no real data or PII.
"""
import copy
import json
from pathlib import Path
import shutil
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from genie_ontology import cli, ddl, loader, model, parity, render, validate  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parents[2]
FIXTURES = Path(__file__).resolve().parent / "fixtures" / "genie_ontology"
VALID_FIXTURE = FIXTURES / "valid"
LIVE_FIXTURE = FIXTURES / "live" / "valid_live_state.json"
INVALID_FIXTURE = FIXTURES / "invalid"
REAL_CONFIG = REPO_ROOT / "databricks_notebooks" / "genie_ontology"
REAL_GOLD = (
    REPO_ROOT
    / "databricks_notebooks"
    / "catalog_metadata"
    / "metadata"
    / "gold.json"
)
JOB_RESOURCE = REPO_ROOT / "resources" / "genie_ontology.job.yml"
WRAPPER_NOTEBOOK = REPO_ROOT / "databricks_notebooks" / "genie_ontology_apply.ipynb"
FORBIDDEN_TOKEN = "description" + "_clean"


def _read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def _write_json(path, payload):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def _copy_valid(tmp_path):
    target = tmp_path / "config"
    shutil.copytree(VALID_FIXTURE, target)
    return target


def _mutate(config_dir, relative_path, mutator):
    path = config_dir / relative_path
    payload = _read_json(path)
    mutator(payload)
    _write_json(path, payload)


def _live_state():
    return copy.deepcopy(_read_json(LIVE_FIXTURE))


def _plan(
    config_dir=VALID_FIXTURE,
    live_state=None,
    catalog="job_offers_dev",
    require_complete=True,
    force_metric_view_metadata=None,
):
    if live_state is None:
        live_state = _live_state()
    return ddl.build_plan_from_directory(
        config_dir,
        catalog=catalog,
        live_state=live_state,
        require_complete=require_complete,
        force_metric_view_metadata=force_metric_view_metadata,
    )


def _api_like_metric_view_detail(raw):
    """Build a synthetic UC API 2.1 table payload with agent metadata."""
    columns = []
    for member in (raw.get("dimensions") or []) + (raw.get("measures") or []):
        metadata = {}
        if "display_name" in member:
            metadata["display_name"] = member["display_name"]
        if "synonyms" in member:
            metadata["synonyms"] = render.combined_synonyms(member["synonyms"])
        format_spec = member.get("format")
        if isinstance(format_spec, dict):
            format_type = format_spec.get("type")
            body = {}
            if "decimal_places" in format_spec:
                body["decimal_places"] = {
                    "type": model.FORMAT_DECIMAL_PLACES_TYPE.upper(),
                    "places": int(format_spec["decimal_places"]),
                }
            if format_type == "number":
                kind = "number_plain"
            elif format_type == "percentage":
                kind = "number_percent"
            elif format_type == "currency":
                kind = "number_currency"
                body["currency_code"] = format_spec.get("currency_code")
            elif format_type == "date":
                kind = "date"
                body["date_format"] = model.FORMAT_DATE_DEFAULT.upper()
                body["leading_zeros"] = True
            else:
                kind = str(format_type)
            metadata["format"] = {kind: body}
        columns.append(
            {
                "name": member["name"],
                "comment": member["comment"],
                "metadata": metadata,
            }
        )
    return {"comment": raw.get("comment"), "columns": columns}


def _assert_plan_error(plan, path_part=None, message_part=None):
    assert plan["ok"] is False
    assert plan["changes"] == 0
    assert plan["statements"] == []
    assert plan["rest_operations"] == []
    for error in plan["errors"]:
        path_ok = path_part is None or path_part in error["path"]
        message_ok = message_part is None or message_part in error["message"]
        if path_ok and message_ok:
            return
    raise AssertionError(
        f"no se encontró el error ({path_part!r}, {message_part!r}) en {plan['errors']}"
    )


def _page_live_from_config(page, domain_resource, name="pages/page-1"):
    return {
        "name": name,
        "domain": domain_resource,
        "display_name": page["display_name"],
        "description": page["description"],
        "body": page["body"],
        "synonyms": render.combined_synonyms(page["synonyms"]),
        "state": page["state"],
    }


# --- idempotence and managed object creation ------------------------------
def test_ddl_idempotent_zero_changes_when_live_state_matches():
    plan = _plan()
    assert plan["ok"] is True, plan["errors"]
    assert plan["dry_run"] is True
    assert plan["changes"] == 0
    assert plan["statements"] == []
    assert plan["rest_operations"] == []
    assert plan["errors"] == []
    assert plan["warnings"] == []
    assert plan["summary"] == {key: 0 for key in ddl.SUMMARY_KEYS}
    assert "metric_view:offer_volume" in plan["managed_objects"]
    assert "domain:job_offers" in plan["managed_objects"]
    assert "page:offers_overview" in plan["managed_objects"]
    assert "gold_table:fact_offers" in plan["referenced_objects"]


def test_ddl_creates_missing_managed_objects_and_certification_statements():
    live = _live_state()
    live["metric_views"] = {}
    live["pages"] = []
    live["domains"] = []
    for table in live["tables"].values():
        table["tags"].pop("system.certification_status", None)
    plan = _plan(live_state=live)
    assert plan["ok"] is True, plan["errors"]
    statements = plan["statements"]
    rest_operations = plan["rest_operations"]
    assert plan["changes"] == len(statements) + len(rest_operations) == 15
    assert plan["summary"]["metric_view_create"] == 5
    assert plan["summary"]["certification_tag"] == 8
    assert plan["summary"]["domain_create"] == 1
    assert plan["summary"]["page_create"] == 1
    creates = [stmt for stmt in statements if stmt.startswith("CREATE VIEW ")]
    assert len(creates) == 5
    for statement in creates:
        assert "job_offers_dev.gold." in statement
        assert "WITH METRICS LANGUAGE YAML AS $$version: 1.1" in statement
        assert "${" not in statement
    tags = [stmt for stmt in statements if stmt.startswith("SET TAG ON TABLE ")]
    assert len(tags) == 8
    assert (
        "SET TAG ON TABLE job_offers_dev.gold.fact_offers "
        "`system.certification_status` = `certified`"
    ) in tags
    assert (
        "SET TAG ON TABLE job_offers_dev.gold.offer_volume "
        "`system.certification_status` = `certified`"
    ) in tags
    # First the managed metric views, then their certification tags.
    first_tag_index = min(statements.index(stmt) for stmt in tags)
    last_create_index = max(statements.index(stmt) for stmt in creates)
    assert last_create_index < first_tag_index
    joined = "\n".join(statements)
    assert "UNSET" not in joined
    assert "`layer`" not in joined
    assert "`managed_by`" not in joined
    assert "`domain`" not in joined

    assert len(rest_operations) == 2
    domain_op, page_op = rest_operations
    assert domain_op["method"] == "POST"
    assert domain_op["path"] == model.DOMAINS_REST_PATH == "/api/2.0/domains"
    assert domain_op["query"] == {"domain_id": "job-offers"}
    assert domain_op["body"] == {
        "tag_key": "job_offers_domain",
        "description": "Domain for the Talent Market Lens job offers ontology and certified gold assets.",
    }
    assert page_op["method"] == "POST"
    assert page_op["path"] == "/api/2.0/knowledge/pages"
    assert page_op["body"]["domain"] == "domains/job-offers"
    assert page_op["body"]["display_name"] == "Job offers overview"
    assert page_op["body"]["state"] == "DRAFT"
    assert page_op["body"]["synonyms"] == ["resumen de ofertas", "offers overview"]
    assert "name" not in page_op["body"]


def test_ddl_missing_metric_view_with_matching_live_tags_is_created_only():
    live = _live_state()
    live["metric_views"].pop("offer_salary")
    plan = _plan(live_state=live)
    assert plan["ok"] is True, plan["errors"]
    assert plan["changes"] == 2
    assert plan["statements"][0].startswith(
        "CREATE VIEW job_offers_dev.gold.offer_salary WITH METRICS LANGUAGE YAML AS $$"
    )
    assert plan["statements"][1] == (
        "SET TAG ON TABLE job_offers_dev.gold.offer_salary "
        "`system.certification_status` = `certified`"
    )
    assert plan["summary"]["metric_view_create"] == 1
    assert plan["summary"]["certification_tag"] == 1


# --- metric view diff ------------------------------------------------------
def test_ddl_metric_view_diff_normalizes_live_yaml_and_ddl_wrapper():
    live = _live_state()
    live["metric_views"]["offer_volume"]["view_text"] = (
        live["metric_views"]["offer_volume"]["view_text"]
        .replace("\n", "\r\n")
        + "\r\n\r\n"
    )
    plan = _plan(live_state=live)
    assert plan["ok"] is True, plan["errors"]
    assert plan["changes"] == 0
    assert plan["statements"] == []

    wrapped = live["metric_views"]["offer_volume"]["view_text"]
    live["metric_views"]["offer_volume"]["view_text"] = (
        "CREATE VIEW job_offers_dev.gold.offer_volume WITH METRICS LANGUAGE YAML "
        f"AS $$ {wrapped} $$"
    )
    plan = _plan(live_state=live)
    assert plan["ok"] is True, plan["errors"]
    assert plan["changes"] == 0


def test_ddl_metric_view_diff_emits_alter_view_when_yaml_changes():
    live = _live_state()
    live["metric_views"]["offer_volume"]["view_text"] = (
        live["metric_views"]["offer_volume"]["view_text"].replace(
            "Counts of job offers", "Outdated counts of job offers"
        )
    )
    plan = _plan(live_state=live)
    assert plan["ok"] is True, plan["errors"]
    assert plan["changes"] == 1
    assert len(plan["statements"]) == 1
    statement = plan["statements"][0]
    assert statement.startswith(
        "ALTER VIEW job_offers_dev.gold.offer_volume AS $$version: 1.1"
    )
    assert "${" not in statement
    assert plan["summary"]["metric_view_update"] == 1
    assert plan["rest_operations"] == []


def test_ddl_metric_view_existing_non_metric_object_is_a_conflict():
    live = _live_state()
    live["metric_views"].pop("offer_volume")
    live["tables"]["offer_volume"] = {
        "table_type": "VIEW",
        "columns": ["country"],
        "tags": {},
    }
    plan = _plan(live_state=live)
    _assert_plan_error(plan, "gold.offer_volume", "objeto gestionado conflictivo")


# --- certification ---------------------------------------------------------
def test_certification_only_adds_missing_tag_and_preserves_foreign_tags():
    live = _live_state()
    live["tables"]["fact_offers"]["tags"]["owner_team"] = "analytics"
    live["tables"]["fact_offers"]["tags"].pop("system.certification_status")
    plan = _plan(live_state=live)
    assert plan["ok"] is True, plan["errors"]
    assert plan["changes"] == 1
    assert plan["statements"] == [
        "SET TAG ON TABLE job_offers_dev.gold.fact_offers "
        "`system.certification_status` = `certified`"
    ]
    assert plan["summary"]["certification_tag"] == 1
    assert "owner_team" not in plan["statements"][0]
    assert "UNSET" not in plan["statements"][0]


def test_certification_replaces_only_own_key_when_status_differs():
    live = _live_state()
    live["tables"]["fact_offers"]["tags"]["system.certification_status"] = "deprecated"
    live["tables"]["fact_offers"]["tags"]["layer"] = "gold"
    plan = _plan(live_state=live)
    assert plan["ok"] is True, plan["errors"]
    assert plan["changes"] == 2
    assert plan["statements"] == [
        "UNSET TAG ON TABLE job_offers_dev.gold.fact_offers `system.certification_status`",
        "SET TAG ON TABLE job_offers_dev.gold.fact_offers "
        "`system.certification_status` = `certified`",
    ]
    joined = "\n".join(plan["statements"])
    assert "`layer`" not in joined
    assert plan["summary"]["certification_tag"] == 2


def test_certification_already_complete_zero_changes_and_no_foreign_removal():
    live = _live_state()
    for table in live["tables"].values():
        table["tags"]["custom_foreign_tag"] = "keep-me"
        assert table["tags"]["system.certification_status"] == "certified"
    for view in live["metric_views"].values():
        view["tags"]["custom_foreign_tag"] = "keep-me"
        assert view["tags"]["system.certification_status"] == "certified"
    plan = _plan(live_state=live)
    assert plan["ok"] is True, plan["errors"]
    assert plan["changes"] == 0
    assert plan["statements"] == []
    assert live["tables"]["fact_offers"]["tags"]["custom_foreign_tag"] == "keep-me"


# --- broken source/referenced objects fail without statements --------------
@pytest.mark.parametrize(
    "mutation,path_part,message_part",
    [
        (lambda live: live.update({"catalog_exists": False}), "catalog", "no existe en el estado vivo"),
        (lambda live: live.update({"schema_exists": False}), "schema", "no existe en el estado vivo"),
        (
            lambda live: live["tables"].pop("dim_skill_list"),
            "gold.dim_skill_list",
            "no existe en el estado vivo",
        ),
        (
            lambda live: live["tables"]["fact_offers"]["columns"].remove("job_id"),
            "gold.fact_offers.columns",
            "no tiene en el estado vivo las columnas: job_id",
        ),
    ],
)
def test_ddl_fails_without_statements_for_missing_source_objects(
    mutation, path_part, message_part
):
    live = _live_state()
    mutation(live)
    plan = _plan(live_state=live)
    _assert_plan_error(plan, path_part, message_part)


def test_ddl_fails_without_statements_for_broken_certification_metric_view_reference(tmp_path):
    config_dir = _copy_valid(tmp_path)
    _mutate(
        config_dir,
        "certification.json",
        lambda certification: certification["objects"].append(
            {"type": "metric_view", "name": "ghost_view", "reason": "Broken reference."}
        ),
    )
    plan = _plan(config_dir=config_dir)
    _assert_plan_error(plan, "certification.json", "referencia rota: la metric view 'ghost_view'")


def test_ddl_fails_without_statements_for_broken_agent_metric_view_reference(tmp_path):
    config_dir = _copy_valid(tmp_path)
    _mutate(
        config_dir,
        "agents/agent.json",
        lambda agent: agent["data_sources"]["metric_views"].append("ghost_view"),
    )
    plan = _plan(config_dir=config_dir)
    _assert_plan_error(
        plan,
        "agents/agent.json.data_sources.metric_views",
        "referencia rota: la metric view 'ghost_view'",
    )


# --- conditional domains and Pages REST ------------------------------------
def test_ddl_domains_conditional_create_update_and_no_op_with_fixture():
    live = _live_state()
    live["domains"] = []
    plan = _plan(live_state=live)
    assert plan["ok"] is True, plan["errors"]
    assert plan["changes"] == 1
    domain_op = plan["rest_operations"][0]
    assert domain_op["method"] == "POST"
    assert domain_op["path"] == "/api/2.0/domains"
    assert domain_op["query"] == {"domain_id": "job-offers"}
    assert domain_op["body"]["tag_key"] == "job_offers_domain"
    assert ddl.domain_resource_id("job_offers") == "job-offers"
    assert ddl.domain_resource_id("job_offers_") == "job-offers"

    live = _live_state()
    live["domains"][0]["description"] = "Outdated description for the domain."
    plan = _plan(live_state=live)
    assert plan["ok"] is True, plan["errors"]
    assert plan["changes"] == 1
    update_op = plan["rest_operations"][0]
    assert update_op["method"] == "PATCH"
    assert update_op["path"] == "/api/2.0/domains/job-offers"
    assert update_op["query"] == {"update_mask": "description"}
    assert update_op["body"]["description"].startswith("Domain for the Talent Market Lens")
    assert plan["summary"]["domain_update"] == 1


def _system_domain_config(tmp_path):
    config_dir = _copy_valid(tmp_path)
    (config_dir / "ontology" / "domains.json").unlink()
    _mutate(
        config_dir,
        "ontology/pages/offers_overview.json",
        lambda page: page.update({"domain": model.SYSTEM_DOMAIN_NAME}),
    )
    return config_dir


def test_pages_use_system_general_domain_and_rest_create_update(tmp_path):
    config_dir = _system_domain_config(tmp_path)
    report = validate.validate_directory(config_dir, require_complete=True)
    assert report["ok"] is True, report["errors"]
    assert any(
        "dominio de sistema 'General'" in warning["message"]
        for warning in report["warnings"]
    )

    live = _live_state()
    live["pages"] = []
    live["domains"] = [
        {
            "name": "domains/system-general-domain",
            "tag_key": model.SYSTEM_DOMAIN_TAG_KEY,
            "description": "General domain",
        }
    ]
    plan = _plan(config_dir=config_dir, live_state=live, catalog="job_offers_dev")
    assert plan["ok"] is True, plan["errors"]
    assert plan["changes"] == 1
    assert plan["rest_operations"] == [
        {
            "method": "POST",
            "path": "/api/2.0/knowledge/pages",
            "body": {
                "domain": "domains/system-general-domain",
                "display_name": "Job offers overview",
                "description": "Overview of the certified gold tables and metric views used by the Genie agent.",
                "body": _read_json(config_dir / "ontology/pages/offers_overview.json")["body"],
                "synonyms": ["resumen de ofertas", "offers overview"],
                "state": "DRAFT",
            },
        }
    ]

    configured_page = _read_json(config_dir / "ontology/pages/offers_overview.json")
    live["pages"] = [
        _page_live_from_config(
            configured_page, "domains/system-general-domain", name="pages/page-1"
        )
    ]
    plan = _plan(config_dir=config_dir, live_state=live)
    assert plan["ok"] is True, plan["errors"]
    assert plan["changes"] == 0

    live["pages"][0]["body"] = "Outdated body."
    live["pages"][0]["state"] = "PUBLISHED"
    live["pages"][0]["synonyms"] = ["offers overview", "resumen de ofertas"]
    plan = _plan(config_dir=config_dir, live_state=live)
    assert plan["ok"] is True, plan["errors"]
    assert plan["changes"] == 1
    patch = plan["rest_operations"][0]
    assert patch["method"] == "PATCH"
    assert patch["path"] == "/api/2.0/knowledge/pages/page-1"
    assert patch["query"] == {"update_mask": "body,state"}
    assert patch["body"]["state"] == "DRAFT"
    assert patch["body"]["domain"] == "domains/system-general-domain"


def test_pages_fail_without_statements_when_system_domain_missing(tmp_path):
    config_dir = _system_domain_config(tmp_path)
    live = _live_state()
    live["domains"] = []
    live["pages"] = []
    plan = _plan(config_dir=config_dir, live_state=live)
    _assert_plan_error(
        plan,
        "ontology/pages/offers_overview.json.domain",
        "dominio de sistema 'General'",
    )


def test_ddl_fails_without_statements_when_page_domain_missing(tmp_path):
    config_dir = _copy_valid(tmp_path)
    _mutate(
        config_dir,
        "ontology/pages/offers_overview.json",
        lambda page: page.update({"domain": "ghost_domain"}),
    )
    live = _live_state()
    live["pages"] = []
    plan = _plan(config_dir=config_dir, live_state=live)
    _assert_plan_error(plan, "offers_overview.json.domain", "dominio no declarado")


# --- real repo content (certification and 3 approved Pages) ---------------
def test_real_config_certification_and_three_pages_validate():
    assert (REAL_CONFIG / model.DOMAINS_FILE).exists()
    report = validate.validate_directory(REAL_CONFIG, require_complete=False)
    assert report["ok"] is True, report["errors"]
    assert report["errors"] == []
    summary = report["summary"]
    assert set(summary["sections_present"]) == {
        "metric_views",
        "certification",
        "domains",
        "pages",
        "agents",
        "benchmark_questions",
        "benchmark_parity",
    }
    assert set(summary["sections_missing"]) == set()
    assert summary["benchmark_questions"] == 16
    assert summary["domains"] == ["job_offers"]
    assert summary["agent"] == "talent_market_lens"
    assert summary["agent_objects"] == 17
    expected_tables = sorted(
        name
        for name in _read_json(REAL_GOLD)["tables"]
        if name != "v_ai_review_sample"
    )
    assert len(expected_tables) == 11
    assert summary["certified_tables"] == expected_tables
    assert summary["certified_metric_views"] == sorted(
        [
            "offer_volume",
            "offer_work_mode",
            "offer_salary",
            "offer_skills",
            "offer_ai_adoption",
            "offer_monthly_trend",
        ]
    )
    assert summary["pages"] == sorted(
        [
            "methodology_freshness",
            "semantic_model_kpis",
            "table_relationships_recipes",
        ]
    )
    assert not any(
        "dominio de sistema 'General'" in warning["message"]
        for warning in report["warnings"]
    )
    certification = _read_json(REAL_CONFIG / model.CERTIFICATION_FILE)
    assert all(
        obj["name"] != "v_ai_review_sample" for obj in certification["objects"]
    )
    assert len(certification["objects"]) == 17
    assert all(obj["reason"].strip() for obj in certification["objects"])


def test_real_config_pages_content_is_english_published_and_private_safe():
    pages_dir = REAL_CONFIG / model.PAGES_DIR
    files = sorted(pages_dir.glob("*.json"))
    assert [path.stem for path in files] == [
        "methodology_freshness",
        "semantic_model_kpis",
        "table_relationships_recipes",
    ]
    for path in files:
        page = _read_json(path)
        assert page["name"] == path.stem
        assert page["domain"] == model.SYSTEM_DOMAIN_NAME
        assert page["state"] == "PUBLISHED"
        assert page["description"].strip()
        assert len(page["body"]) >= 20
        serialized = json.dumps(page, ensure_ascii=False)
        assert FORBIDDEN_TOKEN not in serialized
    methodology = _read_json(pages_dir / "methodology_freshness.json")
    assert "freshness" in methodology["body"].lower()
    assert "internal cleaned offer text" in methodology["body"].lower()
    assert "description" not in methodology["body"].lower()
    kpis = _read_json(pages_dir / "semantic_model_kpis.json")
    for view_name in (
        "offer_volume",
        "offer_work_mode",
        "offer_salary",
        "offer_skills",
        "offer_ai_adoption",
        "offer_monthly_trend",
    ):
        assert view_name in kpis["body"]
    recipes = _read_json(pages_dir / "table_relationships_recipes.json")
    assert "Data Engineer" in recipes["body"]
    assert "mediana salarial" in recipes["body"].lower()
    assert "ON " not in recipes["body"]  # no technical join definitions duplicated
    assert "JOIN " not in recipes["body"]


def test_real_config_plan_is_idempotent_with_matching_live_state(tmp_path):
    bundle = loader.load_config_dir(REAL_CONFIG)
    gold = loader.load_gold_metadata()
    live = {
        "catalog_exists": True,
        "schema_exists": True,
        "tables": {},
        "metric_views": {},
        "domains": [
            {
                "name": "domains/system-general-domain",
                "tag_key": model.SYSTEM_DOMAIN_TAG_KEY,
                "description": "General domain",
            },
            {
                "name": "domains/job-offers",
                "tag_key": bundle.domains["domains"][0]["tag_key"],
                "description": bundle.domains["domains"][0]["description"],
            },
        ],
        "pages": [],
    }
    for table_name in ddl.collect_referenced_gold_tables(bundle):
        live["tables"][table_name] = {
            "table_type": "MANAGED",
            "columns": list(gold["tables"][table_name]["columns"].keys()),
            "tags": {"system.certification_status": "certified"},
        }
    for name, raw in bundle.metric_views.items():
        live["metric_views"][name] = {
            "type": "METRIC_VIEW",
            "view_text": render.render_metric_view(raw, "job_offers_dev"),
            "tags": {"system.certification_status": "certified"},
        }
    for stem, page in bundle.pages.items():
        live["pages"].append(
            _page_live_from_config(
                page, "domains/system-general-domain", name=f"pages/{stem}"
            )
        )
    plan = ddl.build_plan_from_directory(
        REAL_CONFIG,
        catalog="job_offers_dev",
        live_state=live,
        require_complete=False,
    )
    assert plan["ok"] is True, plan["errors"]
    assert plan["changes"] == 0
    assert plan["statements"] == []
    assert plan["rest_operations"] == []
    assert len(plan["rest_operations"]) == 0

    # A matching live-state snapshot drives the CLI to 0 changes.
    snapshot = tmp_path / "live_state.json"
    _write_json(snapshot, live)
    assert (
        cli.main(
            [
                "ddl",
                "--dry-run",
                "--config-dir",
                str(REAL_CONFIG),
                "--catalog",
                "job_offers_dev",
                "--live-state",
                str(snapshot),
            ]
        )
        == 0
    )


# --- live-state builders (Spark rows and read-only Databricks CLI payloads) -
def test_ddl_live_state_queries_are_read_only_and_target_gold():
    queries = ddl.build_live_state_queries("job_offers_dev", ["offer_volume"])
    assert set(queries) == {
        "catalog",
        "schema",
        "tables",
        "columns",
        "table_tags",
        "metric_view:offer_volume",
    }
    assert queries["catalog"].startswith("SHOW CATALOGS LIKE ")
    assert "information_schema.tables" in queries["tables"]
    assert "table_schema = 'gold'" in queries["tables"]
    assert "DESCRIBE TABLE EXTENDED" in queries["metric_view:offer_volume"]
    assert queries["metric_view:offer_volume"].endswith("AS JSON")
    joined = "\n".join(queries.values())
    for keyword in ("INSERT ", "UPDATE ", "DELETE ", "DROP ", "CREATE ", "ALTER "):
        assert keyword not in joined.upper()
    assert "sql warehouse" not in joined.lower()
    with pytest.raises(ValueError):
        ddl.build_live_state_queries("bad-catalog", [])
    with pytest.raises(ValueError):
        ddl.build_live_state_queries("job_offers_dev", ["Bad-Name"])


def test_ddl_build_live_state_from_spark_rows_and_describe_json():
    view_text = "version: 1.1\nsource: job_offers_dev.gold.fact_offers\n"
    rows = {
        "catalog": [{"catalog": "job_offers_dev"}],
        "schema": [{"schema_name": "gold"}],
        "tables": [
            {"table_name": "fact_offers", "table_type": "MANAGED"},
            {"table_name": "offer_volume", "table_type": "METRIC_VIEW"},
        ],
        "columns": [
            {"table_name": "fact_offers", "column_name": "job_id"},
            {"table_name": "fact_offers", "column_name": "posted_date"},
        ],
        "table_tags": [
            {"table_name": "fact_offers", "tag_name": "layer", "tag_value": "gold"},
            {
                "table_name": "offer_volume",
                "tag_name": "system.certification_status",
                "tag_value": "certified",
            },
        ],
        "metric_view:offer_volume": [
            {"json": json.dumps({"type": "METRIC_VIEW", "view_text": view_text})}
        ],
    }
    domains_payload = {
        "domains": [
            {
                "name": "domains/system-general-domain",
                "tag_key": model.SYSTEM_DOMAIN_TAG_KEY,
                "description": "General domain",
            }
        ]
    }
    state = ddl.build_live_state_from_spark_rows(
        "job_offers_dev",
        rows,
        metric_view_names=["offer_volume", "missing_view"],
        domains_payload=domains_payload,
        pages_payload={},
    )
    assert state["catalog_exists"] is True
    assert state["schema_exists"] is True
    assert set(state["tables"]) == {"fact_offers"}
    assert state["tables"]["fact_offers"]["columns"] == {"job_id", "posted_date"}
    assert state["tables"]["fact_offers"]["tags"] == {"layer": "gold"}
    assert set(state["metric_views"]) == {"offer_volume"}
    assert state["metric_views"]["offer_volume"]["view_text"] == view_text
    assert state["metric_views"]["offer_volume"]["type"] == "METRIC_VIEW"
    assert state["metric_views"]["offer_volume"]["tags"] == {
        "system.certification_status": "certified"
    }
    assert state["domains"][0]["name"] == "domains/system-general-domain"
    assert state["pages"] == []

    described = ddl.parse_describe_table_json(
        [{"json": json.dumps({"type": "METRIC_VIEW", "view_text": view_text})}]
    )
    assert described == {"type": "METRIC_VIEW", "view_text": view_text}
    assert ddl.parse_describe_table_json([{"json": "not json"}]) is None


def test_ddl_build_live_state_from_spark_rows_attaches_metric_view_metadata():
    view_text = "version: 1.1\nsource: job_offers_dev.gold.fact_offers\n"
    rows = {
        "catalog": [{"catalog": "job_offers_dev"}],
        "schema": [{"schema_name": "gold"}],
        "tables": [{"table_name": "offer_volume", "table_type": "METRIC_VIEW"}],
        "columns": [],
        "table_tags": [],
        "metric_view:offer_volume": [
            {"json": json.dumps({"type": "METRIC_VIEW", "view_text": view_text})}
        ],
    }
    raw = _read_json(VALID_FIXTURE / "metric_views" / "offer_volume.json")
    detail = _api_like_metric_view_detail(raw)
    state = ddl.build_live_state_from_spark_rows(
        "job_offers_dev",
        rows,
        metric_view_names=["offer_volume"],
        metric_view_details={"offer_volume": detail},
    )
    view = state["metric_views"]["offer_volume"]
    assert view["view_text"] == view_text
    assert view["comment"] == raw["comment"]
    assert view["members"]["total_job_offers"]["display_name"] == raw["measures"][0][
        "display_name"
    ]
    assert view["members"]["total_job_offers"]["format"] == {
        "number_plain": {"decimal_places": {"type": "MAX", "places": 0}}
    }


def test_cli_fetch_live_state_reads_metric_view_metadata_api_21(monkeypatch):
    calls = []
    raw = _read_json(VALID_FIXTURE / "metric_views" / "offer_volume.json")
    detail = _api_like_metric_view_detail(raw)
    view_text = "version: 1.1\nsource: job_offers_dev.gold.fact_offers\n"

    def fake_run(args, profile=None):
        calls.append((tuple(args), profile))
        if args == ["catalogs", "get", "job_offers_dev"]:
            return {"name": "job_offers_dev"}, ""
        if args == ["schemas", "get", "job_offers_dev.gold"]:
            return {"name": "gold"}, ""
        if args == ["tables", "list", "job_offers_dev", "gold"]:
            return {
                "tables": [{"name": "offer_volume", "table_type": "METRIC_VIEW"}]
            }, ""
        if args == ["tables", "get", "job_offers_dev.gold.offer_volume"]:
            return {
                "table_type": "METRIC_VIEW",
                "view_definition": view_text,
            }, ""
        if args == [
            "api",
            "get",
            "/api/2.1/unity-catalog/tables/job_offers_dev.gold.offer_volume",
        ]:
            return detail, ""
        if args == [
            "entity-tag-assignments",
            "list",
            "tables",
            "job_offers_dev.gold.offer_volume",
        ]:
            return [
                {
                    "tag_key": "system.certification_status",
                    "tag_value": "certified",
                }
            ], ""
        if args == ["api", "get", "/api/2.0/domains"]:
            return {"domains": []}, ""
        if args == ["api", "get", "/api/2.0/knowledge/pages"]:
            return {}, ""
        raise AssertionError(args)

    monkeypatch.setattr(cli, "_run_databricks_json", fake_run)
    state = cli._fetch_live_state_from_databricks(
        "job_offers_dev", ["offer_volume"], profile="demo"
    )
    api_call = (
        "api",
        "get",
        "/api/2.1/unity-catalog/tables/job_offers_dev.gold.offer_volume",
    )
    assert api_call in [args for args, _ in calls]
    assert all(profile == "demo" for _, profile in calls)
    view = state["metric_views"]["offer_volume"]
    assert view["view_text"] == view_text
    assert view["comment"] == raw["comment"]
    assert view["members"]["total_job_offers"]["display_name"] == raw["measures"][0][
        "display_name"
    ]


def test_ddl_live_state_describe_metric_view_removes_duplicate_table_entry():
    view_text = "version: 1.1\nsource: job_offers_dev.gold.fact_offers\n"
    rows = {
        "catalog": [{"catalog": "job_offers_dev"}],
        "schema": [{"schema_name": "gold"}],
        "tables": [
            {"table_name": "fact_offers", "table_type": "MANAGED"},
            {"table_name": "offer_volume", "table_type": "VIEW"},
        ],
        "columns": [
            {"table_name": "fact_offers", "column_name": "job_id"},
        ],
        "table_tags": [
            {"table_name": "fact_offers", "tag_name": "layer", "tag_value": "gold"},
            {
                "table_name": "offer_volume",
                "tag_name": "system.certification_status",
                "tag_value": "certified",
            },
        ],
        "metric_view:offer_volume": [
            {"json": json.dumps({"type": "METRIC_VIEW", "view_text": view_text})}
        ],
    }
    state = ddl.build_live_state_from_spark_rows(
        "job_offers_dev",
        rows,
        metric_view_names=["offer_volume"],
        domains_payload={},
        pages_payload={},
    )
    assert "offer_volume" in state["metric_views"]
    assert "offer_volume" not in state["tables"]
    assert state["metric_views"]["offer_volume"]["view_text"] == view_text
    assert state["metric_views"]["offer_volume"]["type"] == "METRIC_VIEW"

    # A stale duplicate table entry in a snapshot must not trigger a conflict
    # when the metric view is present in metric_views.
    live = _live_state()
    live["tables"]["offer_volume"] = {
        "table_type": "VIEW",
        "columns": [],
        "tags": {},
    }
    plan = _plan(live_state=live)
    assert plan["ok"] is True, plan["errors"]
    assert plan["changes"] == 0

    # CLI route: tables get reports another table_type but returns metric YAML.
    payloads = {
        "catalog": {"name": "job_offers_dev"},
        "schema": {"name": "gold"},
        "tables": [
            {"name": "offer_volume", "table_type": "VIEW", "columns": []},
        ],
        "table_details": {
            "offer_volume": {
                "table_type": "VIEW",
                "view_definition": view_text,
            }
        },
        "tags": {},
        "domains": {},
        "pages": {},
    }
    cli_state = ddl.build_live_state_from_databricks_payloads(
        "job_offers_dev", payloads, metric_view_names=["offer_volume"]
    )
    assert "offer_volume" in cli_state["metric_views"]
    assert "offer_volume" not in cli_state["tables"]


def test_ddl_build_live_state_from_databricks_payloads_and_tag_parser():
    payloads = {
        "catalog": {"name": "job_offers_dev"},
        "schema": {"name": "gold"},
        "tables": [
            {
                "name": "fact_offers",
                "table_type": "MANAGED",
                "columns": [{"name": "job_id"}, {"name": "posted_date"}],
            },
            {"name": "offer_volume", "table_type": "METRIC_VIEW"},
        ],
        "table_details": {
            "offer_volume": {
                "table_type": "METRIC_VIEW",
                "view_definition": "version: 1.1\nsource: job_offers_dev.gold.fact_offers\n",
            }
        },
        "metric_view_details": {
            "offer_volume": {
                "comment": "Live comment",
                "columns": [
                    {
                        "name": "total_job_offers",
                        "comment": "Total offers",
                        "metadata": {
                            "display_name": "Total",
                            "synonyms": ["total", "ofertas"],
                            "format": {
                                "number_plain": {
                                    "decimal_places": {"type": "MAX", "places": 0}
                                }
                            },
                        },
                    }
                ],
            }
        },
        "tags": {
            "fact_offers": [
                {"tag_key": "layer", "tag_value": "gold"},
                {
                    "tag_key": "system.certification_status",
                    "tag_value": "certified",
                },
            ],
            "offer_volume": [
                {
                    "tag_key": "system.certification_status",
                    "tag_value": "certified",
                }
            ],
        },
        "domains": {
            "domains": [
                {
                    "name": "domains/system-general-domain",
                    "tag_key": model.SYSTEM_DOMAIN_TAG_KEY,
                }
            ]
        },
        "pages": {},
    }
    state = ddl.build_live_state_from_databricks_payloads(
        "job_offers_dev", payloads, metric_view_names=["offer_volume"]
    )
    assert state["catalog_exists"] is True
    assert state["schema_exists"] is True
    assert set(state["tables"]) == {"fact_offers"}
    assert state["tables"]["fact_offers"]["columns"] == {"job_id", "posted_date"}
    assert state["tables"]["fact_offers"]["tags"]["system.certification_status"] == "certified"
    assert set(state["metric_views"]) == {"offer_volume"}
    assert state["metric_views"]["offer_volume"]["tags"] == {
        "system.certification_status": "certified"
    }
    assert state["metric_views"]["offer_volume"]["comment"] == "Live comment"
    assert state["metric_views"]["offer_volume"]["members"]["total_job_offers"] == {
        "comment": "Total offers",
        "display_name": "Total",
        "synonyms": ["total", "ofertas"],
        "format": {"number_plain": {"decimal_places": {"type": "MAX", "places": 0}}},
    }
    assert state["domains"][0]["tag_key"] == model.SYSTEM_DOMAIN_TAG_KEY
    assert state["pages"] == []
    assert ddl.parse_tag_assignments(
        {"assignments": [{"key": "a", "value": "b"}]}
    ) == {"a": "b"}
    assert ddl.parse_tag_assignments({"tag_key": "a", "tag_value": "b"}) == {"a": "b"}
    assert ddl.parse_tag_assignments(None) == {}
    assert ddl.parse_domains_payload(None) == []
    assert ddl.parse_pages_payload({}) == []


# --- parity against benchmark/parity.json ----------------------------------
def _real_checks():
    bundle = loader.load_config_dir(REAL_CONFIG)
    return parity.build_parity_checks(
        bundle.metric_views, bundle.benchmark_parity, "job_offers_dev"
    )


def test_parity_builds_metric_view_queries_with_examples_and_skips_export_only():
    checks = _real_checks()
    by_id = {check["id"]: check for check in checks}
    assert len(checks) == 37
    skipped = [check for check in checks if check["sql"] is None]
    assert len(skipped) == 6
    assert all(check["skip_reason"] for check in skipped)
    assert all(
        check["id"].startswith("salary_insights_spain_") for check in skipped
    )
    total = by_id["total_job_offers"]
    assert total["sql"] == (
        "SELECT MEASURE(`total_job_offers`) AS value "
        "FROM job_offers_dev.gold.offer_volume"
    )
    example_role = by_id["example_role_country_month"]["sql"]
    assert "FROM job_offers_dev.gold.offer_volume WHERE" in example_role
    assert "`role_category` = 'Data Engineer'" in example_role
    assert "`country` = 'Spain'" in example_role
    assert "`posted_month` = '2026-11'" in example_role
    example_ai = by_id["example_ai_remote_country"]["sql"]
    assert "`uses_ai` = TRUE" in example_ai
    assert "`posted_date` BETWEEN '2026-11-17' AND '2026-12-16'" in example_ai
    company = by_id["example_company_skill"]
    assert "GROUP BY ALL" in company["sql"]
    assert "ORDER BY measure_value DESC, value ASC LIMIT 1" in company["sql"]
    top_skill_name = by_id["top_skill_name"]
    assert "SELECT value FROM (SELECT `skill` AS value" in top_skill_name["sql"]
    assert "`skill` = 'Python'" in by_id["top_skill_demand"]["sql"]
    assert "`skill` = 'Python'" in by_id["top_skill_median_salary_eur"]["sql"]


def test_parity_evaluate_reports_pass_fail_skip_and_tolerances():
    checks = _real_checks()
    actuals = {
        check["id"]: check["expected"]
        for check in checks
        if check["sql"] is not None
    }
    summary = parity.evaluate_parity(checks, actuals)
    assert summary["ok"] is True
    assert summary["count"] == 37
    assert summary["passed"] == 31
    assert summary["failed"] == 0
    assert summary["skipped"] == 6
    assert summary["errors"] == 0

    failed_actuals = dict(actuals)
    failed_actuals["total_job_offers"] = 38887
    summary = parity.evaluate_parity(checks, failed_actuals)
    assert summary["ok"] is False
    assert summary["failed"] == 1
    failed = [item for item in summary["results"] if item["status"] == "fail"]
    assert failed[0]["id"] == "total_job_offers"
    assert failed[0]["delta"] == 1.0
    string_failures = [
        item
        for item in summary["results"]
        if item["id"] == "top_skill_name"
    ]
    assert string_failures[0]["delta"] is None

    assert parity.parity_is_strict("job_offers") is True
    assert parity.parity_is_strict("job_offers_dev") is False
    assert parity.parity_is_blocking("job_offers", {"ok": False}) is True
    assert parity.parity_is_blocking("job_offers", {"ok": True}) is False
    assert parity.parity_is_blocking("job_offers_dev", {"ok": False}) is False
    assert parity.parity_is_blocking("job_offers", None) is True
    assert parity.parity_is_blocking("job_offers_dev", None) is False

    summary = parity.evaluate_parity(
        checks, actuals, execution_errors={"total_job_offers": "syntax error"}
    )
    assert summary["ok"] is False
    assert summary["errors"] == 1

    assert parity.compare_value(17.0, 17.0678, 0.1) is True
    assert parity.compare_value(17.2, 17.0678, 0.1) is False
    assert parity.compare_value(75001.0, 75000.0, 1.0) is True
    assert parity.compare_value(75002.0, 75000.0, 1.0) is False
    assert parity.compare_value("Python", "Python", 0) is True
    assert parity.compare_value("python", "Python", 0) is False
    assert parity.compare_value(True, True, 0) is True
    assert parity.compare_value(None, 1, 0) is False


def test_parity_production_without_reference_is_blocking_but_dev_is_informational():
    assert parity.parity_is_strict("job_offers") is True
    assert parity.parity_is_strict("job_offers_dev") is False
    assert parity.parity_is_strict("other_catalog") is True
    assert parity.parity_is_blocking("job_offers", None) is True
    assert parity.parity_is_blocking("other_catalog", None) is True
    assert parity.parity_is_blocking("job_offers_dev", None) is False
    assert parity.parity_is_blocking("job_offers", {"ok": False}) is True
    assert parity.parity_is_blocking("job_offers_dev", {"ok": False}) is False


# --- CLI ddl --dry-run -----------------------------------------------------
def test_cli_ddl_dry_run_with_live_state_json_returns_zero_changes(capsys):
    code = cli.main(
        [
            "ddl",
            "--dry-run",
            "--config-dir",
            str(VALID_FIXTURE),
            "--catalog",
            "job_offers_dev",
            "--live-state",
            str(LIVE_FIXTURE),
        ]
    )
    captured = capsys.readouterr()
    assert code == 0
    assert captured.out.strip() == "0 changes"
    assert "0 cambio(s)" in captured.err
    assert "stub" not in captured.err.lower()


def test_cli_ddl_dry_run_prints_sql_and_rest_operations(tmp_path, capsys):
    live = _live_state()
    live["metric_views"] = {}
    live["pages"] = []
    live["domains"] = []
    for table in live["tables"].values():
        table["tags"].pop("system.certification_status", None)
    snapshot = tmp_path / "live.json"
    _write_json(snapshot, live)
    code = cli.main(
        [
            "ddl",
            "--dry-run",
            "--config-dir",
            str(VALID_FIXTURE),
            "--catalog",
            "job_offers_dev",
            "--live-state",
            str(snapshot),
        ]
    )
    captured = capsys.readouterr()
    assert code == 0
    assert "CREATE VIEW job_offers_dev.gold." in captured.out
    assert "POST /api/2.0/domains?domain_id=job-offers" in captured.out
    assert "POST /api/2.0/knowledge/pages" in captured.out
    assert "15 cambio(s)" in captured.err


def test_cli_ddl_dry_run_json_fails_without_statements_on_broken_reference(tmp_path, capsys):
    live = _live_state()
    live["tables"].pop("fact_offer_skills")
    snapshot = tmp_path / "live.json"
    _write_json(snapshot, live)
    code = cli.main(
        [
            "ddl",
            "--dry-run",
            "--config-dir",
            str(VALID_FIXTURE),
            "--catalog",
            "job_offers_dev",
            "--live-state",
            str(snapshot),
            "--json",
        ]
    )
    captured = capsys.readouterr()
    assert code == 1
    payload = json.loads(captured.out)
    assert payload["ok"] is False
    assert payload["changes"] == 0
    assert payload["statements"] == []
    assert payload["rest_operations"] == []
    assert "DDL inválido" in captured.err
    assert "no se genera ninguna sentencia" in captured.err

    code = cli.main(
        [
            "ddl",
            "--dry-run",
            "--config-dir",
            str(VALID_FIXTURE),
            "--catalog",
            "bad-catalog",
            "--live-state",
            str(snapshot),
        ]
    )
    assert code == 2
    assert "catálogo inválido" in capsys.readouterr().err
    code = cli.main(
        [
            "ddl",
            "--dry-run",
            "--config-dir",
            str(VALID_FIXTURE),
            "--catalog",
            "job_offers_dev",
            "--live-state",
            str(tmp_path / "missing.json"),
        ]
    )
    assert code == 2
    assert "DDL imposible" in capsys.readouterr().err


def test_cli_ddl_json_output_exposes_rest_operations_and_no_stub(capsys):
    code = cli.main(
        [
            "ddl",
            "--dry-run",
            "--config-dir",
            str(VALID_FIXTURE),
            "--catalog",
            "job_offers_dev",
            "--live-state",
            str(LIVE_FIXTURE),
            "--json",
        ]
    )
    captured = capsys.readouterr()
    assert code == 0
    payload = json.loads(captured.out)
    assert payload["ok"] is True
    assert "stub" not in payload
    assert payload["changes"] == 0
    assert payload["statements"] == []
    assert payload["rest_operations"] == []
    assert "metric_view:offer_volume" in payload["managed_objects"]
    assert "gold_table:fact_offers" in payload["referenced_objects"]


def test_invalid_fixture_fails_validation_before_planning(capsys):
    code = cli.main(
        [
            "ddl",
            "--dry-run",
            "--config-dir",
            str(INVALID_FIXTURE),
            "--catalog",
            "job_offers_dev",
            "--live-state",
            str(LIVE_FIXTURE),
        ]
    )
    captured = capsys.readouterr()
    assert code == 1
    assert "DDL inválido" in captured.err


# --- job resource and wrapper notebook -------------------------------------
# --- canonical live metric view YAML and Page content ---------------------
def _demo_metric_view():
    return {
        "name": "demo",
        "comment": "Demo comment for canonical comparison.",
        "source": {"table": "fact_offers"},
        "filter": "COALESCE(SalaryMaxAnnual_EUR, 0) BETWEEN 0 AND 20000000",
        "joins": [
            {
                "name": "calendar",
                "source": {"table": "dim_calendar"},
                "on": "source.posted_date = calendar.Date",
            }
        ],
        "dimensions": [
            {
                "name": "country",
                "expr": "location_country",
                "comment": "Country of the offer.",
                "display_name": "Country",
                "synonyms": {"es": ["país"], "en": ["country"]},
            }
        ],
        "measures": [
            {
                "name": "total",
                "expr": "COUNT(*) FILTER (WHERE WorkModeBucket IN ('Remote', 'Hybrid'))",
                "comment": "Total offers in remote or hybrid mode.",
                "display_name": "Total",
                "synonyms": {"es": ["total"], "en": ["total"]},
                "format": {"type": "number", "decimal_places": 0},
            }
        ],
    }


def test_metric_view_semantic_match_accepts_canonical_live_yaml_and_detects_changes():
    view = _demo_metric_view()
    expected = render.render_metric_view(view, "job_offers_dev")
    canonical = (
        "version: 1.1\n\n"
        "source: job_offers_dev.gold.fact_offers\n\n"
        'filter: "COALESCE(SalaryMaxAnnual_EUR, 0) BETWEEN 0 AND 20000000"\n\n'
        "joins:\n"
        "  - name: calendar\n"
        "    source: job_offers_dev.gold.dim_calendar\n"
        '    "on": source.posted_date = calendar.Date\n\n'
        "dimensions:\n"
        "  - name: country\n"
        "    expr: location_country\n\n"
        "measures:\n"
        "  - name: total\n"
        '    expr: "COUNT(*) FILTER\\\n'
        "      \\ (WHERE WorkModeBucket IN ('Remote', 'Hybrid'))\"\n"
    )
    assert ddl.metric_view_definitions_match(expected, expected) is True
    assert ddl.metric_view_definitions_match(canonical, expected) is True
    assert (
        ddl.metric_view_definitions_match(
            canonical.replace("name: total", "name: renamed"), expected
        )
        is False
    )
    assert (
        ddl.metric_view_definitions_match(
            canonical.replace("version: 1.1", "version: 1.0"), expected
        )
        is False
    )
    assert (
        ddl.metric_view_definitions_match(
            canonical.replace(
                "source: job_offers_dev.gold.fact_offers",
                "source: job_offers_dev.gold.fact_offer_skills",
                1,
            ),
            expected,
        )
        is False
    )
    assert (
        ddl.metric_view_definitions_match(
            canonical.replace("BETWEEN 0 AND 20000000", "BETWEEN 0 AND 100"),
            expected,
        )
        is False
    )
    assert (
        ddl.metric_view_definitions_match(
            canonical.replace(
                "source.posted_date = calendar.Date",
                "source.posted_date = calendar.Date AND 1 = 1",
            ),
            expected,
        )
        is False
    )
    assert (
        ddl.metric_view_definitions_match(
            canonical.replace("location_country", "location_city"), expected
        )
        is False
    )
    assert (
        ddl.metric_view_definitions_match(
            canonical + '    display_name: "Wrong"\n', expected
        )
        is False
    )
    with_metadata = canonical.replace(
        "  - name: country\n    expr: location_country\n",
        '  - name: country\n    expr: location_country\n    display_name: "Country"\n'
        '    synonyms: ["country", "país"]\n',
    )
    assert ddl.metric_view_definitions_match(with_metadata, expected) is True
    assert ddl.parse_metric_view_yaml_subset(canonical)["measures"][0]["expr"] == (
        "COUNT(*) FILTER (WHERE WorkModeBucket IN ('Remote', 'Hybrid'))"
    )
    folded_plain = (
        "version: 1.1\n\n"
        "source: job_offers_dev.gold.fact_offers\n\n"
        "dimensions:\n"
        "  - name: posted_date\n"
        "    expr: posted_date\n\n"
        "measures:\n"
        "  - name: recent\n"
        "    expr: COUNT(*) FILTER (WHERE posted_date > (SELECT MAX(posted_date) "
        "FROM job_offers_dev.gold.fact_offers)\n"
        "      - INTERVAL 7 DAYS)\n"
    )
    assert ddl.parse_metric_view_yaml_subset(folded_plain)["measures"][0]["expr"] == (
        "COUNT(*) FILTER (WHERE posted_date > (SELECT MAX(posted_date) "
        "FROM job_offers_dev.gold.fact_offers) - INTERVAL 7 DAYS)"
    )


def test_ddl_plan_is_zero_changes_with_canonical_live_metric_view_yaml():
    live = _live_state()
    raw = _read_json(VALID_FIXTURE / "metric_views" / "offer_volume.json")
    parsed = ddl.parse_metric_view_yaml_subset(
        render.render_metric_view(raw, "job_offers_dev")
    )
    lines = ["version: 1.1", "", "source: " + parsed["source"], ""]
    if parsed.get("filter"):
        lines += [
            'filter: "' + str(parsed["filter"]).replace('"', '\\"') + '"',
            "",
        ]
    lines.append("dimensions:")
    for dimension in parsed["dimensions"]:
        lines.append("  - name: " + dimension["name"])
        lines.append('    expr: "' + str(dimension["expr"]).replace('"', '\\"') + '"')
    lines.append("")
    lines.append("measures:")
    for measure in parsed["measures"]:
        lines.append("  - name: " + measure["name"])
        lines.append('    expr: "' + str(measure["expr"]).replace('"', '\\"') + '"')
    live["metric_views"]["offer_volume"]["view_text"] = "\n".join(lines) + "\n"
    plan = _plan(live_state=live)
    assert plan["ok"] is True, plan["errors"]
    assert plan["changes"] == 0
    assert plan["statements"] == []


def test_ddl_detects_metric_view_metadata_changes_from_uc_api_payload():
    live = _live_state()
    for stem in sorted(live["metric_views"]):
        raw = _read_json(VALID_FIXTURE / "metric_views" / f"{stem}.json")
        metadata = ddl.metric_view_metadata_from_detail(
            _api_like_metric_view_detail(raw)
        )
        assert metadata is not None
        live["metric_views"][stem]["comment"] = metadata["comment"]
        live["metric_views"][stem]["members"] = metadata["members"]
    plan = _plan(live_state=live)
    assert plan["ok"] is True, plan["errors"]
    assert plan["changes"] == 0
    assert plan["statements"] == []

    def changed_plan(mutator):
        mutated = copy.deepcopy(live)
        mutator(mutated)
        result = _plan(live_state=mutated)
        assert result["ok"] is True, result["errors"]
        assert result["changes"] == 1
        assert len(result["statements"]) == 1
        assert result["statements"][0].startswith(
            "ALTER VIEW job_offers_dev.gold.offer_volume AS $$"
        )
        assert not any("TAG" in statement for statement in result["statements"])
        assert result["rest_operations"] == []
        return result

    changed_plan(
        lambda state: state["metric_views"]["offer_volume"]["members"][
            "total_job_offers"
        ].update({"display_name": "Wrong display name"})
    )
    changed_plan(
        lambda state: state["metric_views"]["offer_volume"]["members"][
            "total_job_offers"
        ].update({"synonyms": ["solo", "uno"]})
    )
    changed_plan(
        lambda state: state["metric_views"]["offer_volume"]["members"][
            "total_job_offers"
        ].update(
            {"format": {"number_plain": {"decimal_places": {"type": "MAX", "places": 2}}}}
        )
    )
    changed_plan(
        lambda state: state["metric_views"]["offer_volume"]["members"][
            "total_job_offers"
        ].update({"comment": "Changed member comment"})
    )

    def change_root_comment(state):
        state["metric_views"]["offer_volume"]["comment"] = "Changed root comment"

    changed_plan(change_root_comment)
    legacy = _live_state()
    assert _plan(live_state=legacy)["changes"] == 0


def test_ddl_force_metric_view_metadata_emits_alter_and_preserves_tags():
    live = _live_state()
    baseline = _plan(live_state=live)
    assert baseline["ok"] is True, baseline["errors"]
    assert baseline["changes"] == 0
    forced = _plan(live_state=live, force_metric_view_metadata="offer_volume")
    assert forced["ok"] is True, forced["errors"]
    assert forced["changes"] == 1
    assert len(forced["statements"]) == 1
    assert forced["statements"][0].startswith(
        "ALTER VIEW job_offers_dev.gold.offer_volume AS $$"
    )
    assert not any("TAG" in statement for statement in forced["statements"])
    assert forced["rest_operations"] == []
    assert forced["summary"]["metric_view_update"] == 1
    assert forced["summary"]["certification_tag"] == 0

    all_plan = _plan(live_state=live, force_metric_view_metadata="all")
    assert all_plan["ok"] is True, all_plan["errors"]
    assert all_plan["changes"] == len(live["metric_views"])
    assert all_plan["summary"]["metric_view_update"] == len(live["metric_views"])
    assert all_plan["summary"]["certification_tag"] == 0
    assert all(
        statement.startswith("ALTER VIEW job_offers_dev.gold.")
        for statement in all_plan["statements"]
    )
    assert not any("TAG" in statement for statement in all_plan["statements"])

    selected = _plan(
        live_state=live, force_metric_view_metadata=["offer_volume, offer_salary"]
    )
    assert selected["ok"] is True
    assert selected["changes"] == 2

    invalid = _plan(
        live_state=live, force_metric_view_metadata="offer_volume,missing_view"
    )
    assert invalid["ok"] is False
    assert invalid["changes"] == 0
    assert invalid["statements"] == []
    assert invalid["rest_operations"] == []
    assert any(
        "force_metric_view_metadata" in error["path"] for error in invalid["errors"]
    )
    assert any("missing_view" in error["message"] for error in invalid["errors"])


def test_cli_ddl_dry_run_force_metric_view_metadata(capsys):
    code = cli.main(
        [
            "ddl",
            "--dry-run",
            "--config-dir",
            str(VALID_FIXTURE),
            "--catalog",
            "job_offers_dev",
            "--live-state",
            str(LIVE_FIXTURE),
            "--force-metric-view-metadata",
            "offer_volume",
            "--json",
        ]
    )
    captured = capsys.readouterr()
    assert code == 0
    payload = json.loads(captured.out)
    assert payload["ok"] is True
    assert payload["changes"] == 1
    assert payload["statements"][0].startswith(
        "ALTER VIEW job_offers_dev.gold.offer_volume AS $$"
    )
    assert payload["summary"]["metric_view_update"] == 1
    assert payload["summary"]["certification_tag"] == 0
    assert "TAG" not in payload["statements"][0]

    code = cli.main(
        [
            "ddl",
            "--dry-run",
            "--config-dir",
            str(VALID_FIXTURE),
            "--catalog",
            "job_offers_dev",
            "--live-state",
            str(LIVE_FIXTURE),
            "--force-metric-view-metadata",
            "missing_view",
        ]
    )
    captured = capsys.readouterr()
    assert code == 1
    assert "DDL inválido" in captured.err
    assert "missing_view" in captured.err


def test_cli_fetches_page_details_after_listing(monkeypatch):
    calls = []
    detail_payload = {
        "name": "pages/abc",
        "display_name": "Page ABC",
        "description": "Description",
        "body": "Body",
        "synonyms": ["sinónimo"],
        "state": "DRAFT",
    }

    def fake_run(args, profile=None):
        calls.append((tuple(args), profile))
        if args == ["api", "get", "/api/2.0/knowledge/pages"]:
            return {
                "pages": [{"name": "pages/abc", "display_name": "Page ABC"}]
            }, ""
        if args == ["api", "get", "/api/2.0/knowledge/pages/abc"]:
            return detail_payload, ""
        raise AssertionError(args)

    monkeypatch.setattr(cli, "_run_databricks_json", fake_run)
    payload = cli._fetch_pages_with_details(
        {"pages": [{"name": "pages/abc", "display_name": "Page ABC"}]},
        profile="demo",
    )
    assert payload["pages"][0]["body"] == "Body"
    assert ("api", "get", "/api/2.0/knowledge/pages/abc") in [
        args for args, _ in calls
    ]
    assert all(profile == "demo" for _, profile in calls)

    calls.clear()
    partial = {
        "name": "pages/abc",
        "display_name": "Page ABC",
        "description": "Description",
        "state": "DRAFT",
    }
    payload = cli._fetch_pages_with_details({"pages": [partial]}, profile="demo")
    assert payload["pages"][0]["body"] == "Body"
    assert ("api", "get", "/api/2.0/knowledge/pages/abc") in [
        args for args, _ in calls
    ]

    calls.clear()
    assert cli._fetch_pages_with_details({"pages": [detail_payload]})["pages"] == [
        detail_payload
    ]
    assert calls == []

    monkeypatch.setattr(
        cli,
        "_run_databricks_json",
        lambda args, profile=None: (None, "not found"),
    )
    with pytest.raises(RuntimeError):
        cli._fetch_pages_with_details({"pages": [partial]}, profile="demo")


def test_genie_ontology_job_resource_is_scheduled_free_and_warehouse_free():
    text = JOB_RESOURCE.read_text(encoding="utf-8")
    assert "genie_ontology:" in text
    assert "task_key: apply_genie_ontology" in text
    assert "catalog: ${var.catalog}" in text
    assert "Standard_D4ds_v4" in text
    assert "17.3.x-scala2.13" in text
    assert "is_single_node: true" in text
    assert "notebook_path: ${workspace.file_path}/databricks_notebooks/genie_ontology_apply.ipynb" in text
    assert "force_metric_view_metadata" in text
    assert 'default: ""' in text
    lowered = text.lower()
    assert "schedule:" not in lowered
    assert "warehouse" not in lowered
    assert "sql_warehouse" not in lowered
    assert "sql_warehouse_id" not in lowered


def test_genie_ontology_wrapper_notebook_is_valid_and_uses_no_sql_warehouse():
    notebook = _read_json(WRAPPER_NOTEBOOK)
    assert notebook["nbformat"] == 4
    source = "\n".join(
        "".join(cell.get("source", []))
        for cell in notebook["cells"]
        if cell.get("cell_type") == "code"
    )
    assert "ddl.build_plan" in source
    assert "build_live_state_queries" in source
    assert "build_parity_checks" in source
    assert "evaluate_parity" in source
    assert "parity.parity_is_strict" in source
    assert "parity.parity_is_blocking" in source
    assert '"status": "parity_failed" if parity_blocking else "ok"' in source
    assert "ddl.parse_pages_payload" in source
    assert "/api/2.0/knowledge/{page_name}" in source
    assert "force_metric_view_metadata" in source
    assert "metric_view_details" in source
    assert "/api/2.1/unity-catalog/tables/" in source
    assert "0 changes" in source
    assert "spark.sql" in source
    assert "/api/2.0/knowledge/pages" in source
    assert "sql warehouse" not in source.lower()
    assert "warehouse_id" not in source
    assert "dapi" not in source
    assert "Bearer" in source  # runtime notebook context token, not a literal value
    assert "DESCRIBE TABLE EXTENDED" not in source  # query built by the pure module
