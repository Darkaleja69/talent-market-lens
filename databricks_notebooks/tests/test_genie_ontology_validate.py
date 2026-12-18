"""Offline tests for the Genie ontology contract and validator (spec 016, T-02).

Standard library + pytest only; no Spark, no network. Fixtures are synthetic
and contain no real data or PII. Test names follow the ``-k`` filters documented
in specs/016-Genie-Ontology/spec.md and convergence.md: load, metric_view,
synonyms, privacy, parity, domains/pages, certification, benchmark, convergence
and cli.
"""
import copy
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from genie_ontology import cli, ddl, loader, model, render, validate  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parents[2]
FIXTURES = Path(__file__).resolve().parent / "fixtures" / "genie_ontology"
VALID_FIXTURE = FIXTURES / "valid"
INVALID_FIXTURE = FIXTURES / "invalid"
LIVE_FIXTURE = FIXTURES / "live" / "valid_live_state.json"
PENDING_CONVERGENCE = FIXTURES / "convergence_pending.md"
REAL_CONFIG = REPO_ROOT / "databricks_notebooks" / "genie_ontology"
REAL_PARITY = REAL_CONFIG / "benchmark" / "parity.json"
REAL_VIEWS_DIR = REAL_CONFIG / "metric_views"
REAL_VIEW_NAMES = {
    "offer_volume",
    "offer_work_mode",
    "offer_salary",
    "offer_skills",
    "offer_ai_adoption",
    "offer_monthly_trend",
}
REAL_MANDATORY_EXAMPLE_IDS = {
    "role_country_month": "example_role_country_month",
    "skill_role_country": "example_skill_role_country",
    "company_skill": "example_company_skill",
    "ai_remote_country": "example_ai_remote_country",
}
REAL_GOLD = (
    REPO_ROOT
    / "databricks_notebooks"
    / "catalog_metadata"
    / "metadata"
    / "gold.json"
)
SPEC_CONVERGENCE = REPO_ROOT / "specs" / "016-Genie-Ontology" / "convergence.md"
FORBIDDEN_TOKEN = "description" + "_clean"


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


def _copy_valid(tmp_path):
    target = tmp_path / "config"
    shutil.copytree(VALID_FIXTURE, target)
    return target


def _read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def _write_json(path, payload):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def _mutate(config_dir, relative_path, mutator):
    path = config_dir / relative_path
    payload = _read_json(path)
    mutator(payload)
    _write_json(path, payload)


def _validate(config_dir, require_complete=True):
    return validate.validate_directory(config_dir, require_complete=require_complete)


def _sync_yaml(config_dir):
    """Regenerate the versioned YAML artifacts after mutating a valid fixture."""
    bundle = loader.load_config_dir(config_dir)
    for stem, raw in bundle.metric_views.items():
        text = render.render_versioned_metric_view(raw)
        target = (
            config_dir
            / model.METRIC_VIEWS_YAML_DIR
            / f"{stem}{model.METRIC_VIEW_YAML_SUFFIX}"
        )
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(text.encode("utf-8"))


def _copy_metric_views(config_dir):
    (config_dir / "metric_views").mkdir(parents=True, exist_ok=True)
    for path in (VALID_FIXTURE / "metric_views").glob("*.json"):
        shutil.copy(path, config_dir / "metric_views" / path.name)
    shutil.copytree(
        VALID_FIXTURE / "metric_views" / "yaml",
        config_dir / "metric_views" / "yaml",
    )


def _valid_views(config_dir):
    return {
        path.stem: _read_json(path)
        for path in sorted((config_dir / "metric_views").glob("*.json"))
    }


# --- load ------------------------------------------------------------------
def test_load_strict_json_rejects_duplicate_keys_and_non_finite_values():
    with pytest.raises(ValueError):
        loader.loads_strict('{"a": 1, "a": 2}')
    with pytest.raises(ValueError):
        loader.loads_strict('{"a": NaN}')
    with pytest.raises(ValueError):
        loader.loads_strict('{"a": Infinity}')
    assert loader.loads_strict('{"a": 1}') == {"a": 1}


def test_load_config_dir_reads_valid_fixture_sections():
    bundle = loader.load_config_dir(VALID_FIXTURE)
    assert bundle.missing_sections == ()
    assert set(bundle.present_sections) == set(model.SECTION_NAMES)
    assert len(bundle.metric_views) == 5
    assert len(bundle.metric_view_yamls) == 5
    assert "metric_views/yaml/offer_volume.yaml" in bundle.files
    assert bundle.certification is not None
    assert bundle.domains is not None
    assert len(bundle.pages) == 1
    assert bundle.agent is not None
    assert bundle.agent_instructions is not None
    assert bundle.agent_sample_questions is not None
    assert bundle.agent_joins is not None
    assert bundle.benchmark_questions is not None
    assert bundle.benchmark_parity is not None
    assert "benchmark/parity.json" in bundle.files
    assert "agents/instructions.md" in bundle.files


def test_load_config_dir_records_missing_sections(tmp_path):
    config_dir = tmp_path / "config"
    config_dir.mkdir()
    (config_dir / "benchmark").mkdir()
    shutil.copy(VALID_FIXTURE / "benchmark" / "parity.json", config_dir / "benchmark" / "parity.json")
    bundle = loader.load_config_dir(config_dir)
    assert bundle.present_sections == ("benchmark_parity",)
    assert set(bundle.missing_sections) == set(model.SECTION_NAMES) - {"benchmark_parity"}


def test_load_config_dir_rejects_missing_dir_and_invalid_json(tmp_path):
    with pytest.raises(loader.LoadError):
        loader.load_config_dir(tmp_path / "missing")
    config_dir = _copy_valid(tmp_path)
    (config_dir / "certification.json").write_text("{not json", encoding="utf-8")
    with pytest.raises(loader.LoadError):
        loader.load_config_dir(config_dir)
    config_dir = _copy_valid(tmp_path / "other")
    (config_dir / "metric_views" / "offer_volume.json").write_text(
        '{"schema_version": 1, "schema_version": 1}', encoding="utf-8"
    )
    with pytest.raises(loader.LoadError):
        loader.load_config_dir(config_dir)


def test_load_config_dir_rejects_non_json_files_in_json_dirs(tmp_path):
    config_dir = _copy_valid(tmp_path)
    (config_dir / "metric_views" / "legacy.yaml").write_text("version: 1.1\n", encoding="utf-8")
    with pytest.raises(loader.LoadError):
        loader.load_config_dir(config_dir)
    config_dir = _copy_valid(tmp_path / "pages")
    (config_dir / "ontology" / "pages" / "notes.md").write_text("# notes\n", encoding="utf-8")
    with pytest.raises(loader.LoadError):
        loader.load_config_dir(config_dir)


def test_load_gold_metadata_reference_has_48_fact_offers_columns_without_export_only_columns():
    gold = loader.load_gold_metadata(REAL_GOLD)
    columns = gold["tables"]["fact_offers"]["columns"]
    assert len(columns) == 48
    assert "description" + "_clean" in columns
    assert "GeoCountry" not in columns
    assert "GeoRegion" not in columns
    inventory = validate.build_gold_inventory(gold)
    assert "job_id" in inventory["fact_offers"]
    assert "skillname" in inventory["dim_skill_list"]
    assert "jobid" in inventory["fact_offer_skills"]


def test_load_gold_metadata_rejects_malformed_shape(tmp_path):
    bad = tmp_path / "gold.json"
    _write_json(bad, {"tables": {}})
    with pytest.raises(loader.LoadError):
        loader.load_gold_metadata(bad)
    _write_json(bad, {"tables": {"fact_offers": {"columns": {}}}})
    with pytest.raises(loader.LoadError):
        loader.load_gold_metadata(bad)
    bad.write_text("{not json", encoding="utf-8")
    with pytest.raises(loader.LoadError):
        loader.load_gold_metadata(bad)


def test_load_rejects_invalid_utf8_json_file(tmp_path):
    config_dir = _copy_valid(tmp_path)
    (config_dir / "certification.json").write_bytes(b"\xff\xfe not utf8")
    with pytest.raises(loader.LoadError):
        loader.load_config_dir(config_dir)


def test_load_repo_config_dir_partial_validation_uses_real_parity(tmp_path):
    config_dir = tmp_path / "config"
    (config_dir / "benchmark").mkdir(parents=True)
    shutil.copy(REAL_PARITY, config_dir / "benchmark" / "parity.json")
    report = validate.validate_directory(config_dir, require_complete=False)
    assert report["ok"] is False
    assert report["summary"]["sections_present"] == ["benchmark_parity"]
    assert report["summary"]["parity_data_date"] == "2026-12-16"
    assert report["summary"]["parity_kpis"] == 37
    assert report["errors"]
    assert all(error["path"] == "metric_views" for error in report["errors"])
    assert any("sección núcleo 'metric_views'" in error["message"] for error in report["errors"])
    assert any("benchmark_parity" in warning["message"] or "pendiente" in warning["message"] for warning in report["warnings"])

    real = validate.validate_directory(REAL_CONFIG, require_complete=False)
    assert real["ok"] is True, real["errors"]
    assert real["summary"]["sections_present"] == [
        "metric_views",
        "certification",
        "domains",
        "pages",
        "agents",
        "benchmark_questions",
        "benchmark_parity",
    ]
    assert real["summary"]["sections_missing"] == []
    assert "benchmark_questions" in real["summary"]["sections_present"]
    assert "benchmark_parity" in real["summary"]["sections_present"]
    assert real["summary"]["benchmark_questions"] == 16
    assert real["summary"]["parity_data_date"] == "2026-12-16"
    assert real["summary"]["parity_kpis"] == 37
    assert real["summary"]["metric_views"] == 6
    assert real["summary"]["required_dashboard_kpis_covered"] == sorted(
        model.REQUIRED_DASHBOARD_KPIS
    )
    assert set(real["summary"]["metric_view_yaml_files"]) == set(
        real["summary"]["metric_view_names"]
    )
    assert not any(
        error["path"] == "metric_views"
        and "sección núcleo 'metric_views'" in error["message"]
        for error in real["errors"]
    )


def test_load_present_null_section_is_invalid_not_missing(tmp_path):
    config_dir = tmp_path / "config"
    (config_dir / "benchmark").mkdir(parents=True)
    _copy_metric_views(config_dir)
    shutil.copy(VALID_FIXTURE / "benchmark" / "parity.json", config_dir / "benchmark" / "parity.json")
    (config_dir / "certification.json").write_text("null", encoding="utf-8")
    report = validate.validate_directory(config_dir, require_complete=False)
    assert report["ok"] is False
    _assert_error(report, "certification.json", "debe ser un objeto JSON")
    assert "certification" in report["summary"]["sections_present"]
    assert "certification" not in report["summary"]["sections_missing"]
    complete = validate.validate_directory(config_dir, require_complete=True)
    _assert_error(complete, "certification.json", "debe ser un objeto JSON")
    assert not any(
        error["path"] == "certification.json"
        and "falta la sección obligatoria" in error["message"]
        for error in complete["errors"]
    )
    (config_dir / "certification.json").write_text("{}", encoding="utf-8")
    report = validate.validate_directory(config_dir, require_complete=False)
    _assert_error(report, "certification.json", "falta el campo obligatorio 'schema_version'")
    _assert_error(report, "certification.json", "falta el campo obligatorio 'objects'")


@pytest.mark.parametrize(
    "relative_path,label",
    [
        ("certification.json", "certification.json"),
        ("ontology/domains.json", "ontology/domains.json"),
        ("ontology/pages/offers_overview.json", "ontology/pages/offers_overview.json"),
        ("agents/agent.json", "agents/agent.json"),
        ("benchmark/questions.json", "benchmark/questions.json"),
        ("benchmark/parity.json", "benchmark/parity.json"),
    ],
)
def test_load_present_null_json_file_is_reported_as_shape_error(tmp_path, relative_path, label):
    config_dir = _copy_valid(tmp_path)
    (config_dir / relative_path).write_text("null", encoding="utf-8")
    report = validate.validate_directory(config_dir, require_complete=False)
    assert report["ok"] is False
    _assert_error(report, label, "debe ser un objeto JSON")


def test_load_present_null_metric_view_is_invalid(tmp_path):
    config_dir = _copy_valid(tmp_path)
    (config_dir / "metric_views" / "offer_volume.json").write_text("null", encoding="utf-8")
    report = _validate(config_dir)
    _assert_error(report, "metric_views/offer_volume.json", "debe ser un objeto JSON")


# --- metric views ----------------------------------------------------------
def test_metric_view_valid_fixture_passes_complete_validation():
    report = _validate(VALID_FIXTURE)
    assert report["ok"] is True, report["errors"]
    assert report["errors"] == []
    assert report["warnings"] == []
    summary = report["summary"]
    assert summary["metric_views"] == 5
    assert set(summary["required_dashboard_kpis_covered"]) == set(
        model.REQUIRED_DASHBOARD_KPIS
    )
    assert set(model.REQUIRED_METRIC_VIEW_DIMENSIONS) <= set(summary["dimensions"])
    assert summary["benchmark_questions"] == 16
    assert summary["benchmark_complex"] == 14
    assert summary["benchmark_complex_pct"] == 87.5
    assert set(summary["benchmark_categories"]) == set(model.BENCHMARK_CATEGORIES)
    assert set(summary["benchmark_mandatory_examples"]) == set(
        model.REQUIRED_BENCHMARK_EXAMPLES
    )


def test_metric_view_count_bounds(tmp_path):
    config_dir = _copy_valid(tmp_path)
    for name in ("offer_salary", "offer_skills", "offer_ai_adoption"):
        (config_dir / "metric_views" / f"{name}.json").unlink()
    report = _validate(config_dir)
    _assert_error(report, "metric_views", "entre 5 y 8 metric views")

    config_dir = _copy_valid(tmp_path / "too_many")
    template = _read_json(config_dir / "metric_views" / "offer_work_mode.json")
    for index in range(1, 5):
        clone = copy.deepcopy(template)
        clone["name"] = f"offer_extra_{index}"
        for measure in clone["measures"]:
            measure.pop("parity_kpi", None)
        _write_json(config_dir / "metric_views" / f"offer_extra_{index}.json", clone)
    report = _validate(config_dir)
    _assert_error(report, "metric_views", "entre 5 y 8 metric views")


def test_metric_view_required_fields_and_unknown_fields(tmp_path):
    config_dir = _copy_valid(tmp_path)
    _mutate(
        config_dir,
        "metric_views/offer_volume.json",
        lambda view: view.update({"extra": True}),
    )
    report = _validate(config_dir)
    _assert_error(report, "metric_views/offer_volume.json", "campo desconocido: 'extra'")

    config_dir = _copy_valid(tmp_path / "missing")
    _mutate(
        config_dir,
        "metric_views/offer_volume.json",
        lambda view: view.pop("measures"),
    )
    report = _validate(config_dir)
    _assert_error(report, "metric_views/offer_volume.json", "falta el campo obligatorio 'measures'")

    config_dir = _copy_valid(tmp_path / "name")
    _mutate(
        config_dir,
        "metric_views/offer_volume.json",
        lambda view: view.update({"name": "other_name"}),
    )
    report = _validate(config_dir)
    _assert_error(report, "metric_views/offer_volume.json.name", "debe coincidir con el nombre del fichero")


def test_metric_view_display_name_comment_and_synonyms_required(tmp_path):
    config_dir = _copy_valid(tmp_path)
    def mutate(view):
        view["display_name"] = ""
        view["comment"] = ""
        view["dimensions"][0]["display_name"] = ""
        view["dimensions"][0]["comment"] = ""
        view["dimensions"][0]["synonyms"] = {"es": [], "en": []}
        view["measures"][0].pop("synonyms")
    _mutate(config_dir, "metric_views/offer_volume.json", mutate)
    report = _validate(config_dir)
    _assert_error(report, "metric_views/offer_volume.json.display_name", "no puede estar vacío")
    _assert_error(report, "metric_views/offer_volume.json.comment", "no puede estar vacío")
    _assert_error(report, "metric_views/offer_volume.json.dimensions[0].display_name", "no puede estar vacío")
    _assert_error(report, "metric_views/offer_volume.json.dimensions[0].comment", "no puede estar vacío")
    _assert_error(report, "metric_views/offer_volume.json.dimensions[0].synonyms.es", "lista no vacía")
    _assert_error(report, "metric_views/offer_volume.json.measures[0]", "falta el campo obligatorio 'synonyms'")


def test_metric_view_measure_requires_format_and_valid_format(tmp_path):
    config_dir = _copy_valid(tmp_path)
    _mutate(
        config_dir,
        "metric_views/offer_volume.json",
        lambda view: view["measures"][0].pop("format"),
    )
    report = _validate(config_dir)
    _assert_error(report, "measures[0]", "falta el campo obligatorio 'format'")

    config_dir = _copy_valid(tmp_path / "bad_format")
    def mutate(view):
        view["measures"][0]["format"] = {
            "type": "money",
            "decimal_places": 12,
            "unknown": True,
        }
    _mutate(config_dir, "metric_views/offer_volume.json", mutate)
    report = _validate(config_dir)
    _assert_error(report, "measures[0].format.type", "tipo de formato no válido")
    _assert_error(report, "measures[0].format.decimal_places", "entero entre 0 y 10")
    _assert_error(report, "measures[0].format", "campo de formato desconocido")


def test_metric_view_references_existing_gold_columns(tmp_path):
    config_dir = _copy_valid(tmp_path)
    _mutate(
        config_dir,
        "metric_views/offer_volume.json",
        lambda view: view["dimensions"][0].update({"expr": "not_a_gold_column"}),
    )
    report = _validate(config_dir)
    _assert_error(report, "dimensions[0].expr", "columna desconocida")

    config_dir = _copy_valid(tmp_path / "qualified")
    _mutate(
        config_dir,
        "metric_views/offer_salary.json",
        lambda view: view["measures"][0].update(
            {"expr": "COUNT(*) FILTER (WHERE fact_offers.not_a_column > 0)"}
        ),
    )
    report = _validate(config_dir)
    _assert_error(report, "measures[0].expr", "no existe en gold.fact_offers")


def test_metric_view_rejects_unknown_column_and_export_only_columns(tmp_path):
    config_dir = _copy_valid(tmp_path)
    _mutate(
        config_dir,
        "metric_views/offer_volume.json",
        lambda view: view["dimensions"][0].update({"expr": "GeoCountry"}),
    )
    report = _validate(config_dir)
    _assert_error(report, "dimensions[0].expr", "derivada solo del export PBI")

    config_dir = _copy_valid(tmp_path / "region")
    _mutate(
        config_dir,
        "metric_views/offer_volume.json",
        lambda view: view["dimensions"][0].update({"expr": "fact_offers.GeoRegion"}),
    )
    report = _validate(config_dir)
    _assert_error(report, "dimensions[0].expr", "derivada solo del export PBI")

    config_dir = _copy_valid(tmp_path / "forbidden")
    _mutate(
        config_dir,
        "metric_views/offer_volume.json",
        lambda view: view["dimensions"][0].update({"expr": FORBIDDEN_TOKEN}),
    )
    report = _validate(config_dir)
    _assert_error(report, "dimensions[0].expr", "prohibida por privacidad")


def test_metric_view_rejects_non_gold_source_and_unknown_table(tmp_path):
    config_dir = _copy_valid(tmp_path)
    _mutate(
        config_dir,
        "metric_views/offer_volume.json",
        lambda view: view["source"].update({"schema": "silver"}),
    )
    report = _validate(config_dir)
    _assert_error(report, "offer_volume.json.source.schema", "no se permiten tablas de 'silver'")

    config_dir = _copy_valid(tmp_path / "unknown")
    _mutate(
        config_dir,
        "metric_views/offer_volume.json",
        lambda view: view["source"].update({"table": "missing_table"}),
    )
    report = _validate(config_dir)
    _assert_error(report, "offer_volume.json.source.table", "no existe en gold")


def test_metric_view_validates_joins_and_aliases(tmp_path):
    config_dir = _copy_valid(tmp_path)
    def mutate(view):
        view["joins"][0]["on"] = "source.JobID = fact_offers.not_a_column"
    _mutate(config_dir, "metric_views/offer_skills.json", mutate)
    report = _validate(config_dir)
    _assert_error(report, "joins[0].on", "no existe en gold.fact_offers")

    config_dir = _copy_valid(tmp_path / "alias")
    def mutate_alias(view):
        view["joins"][0]["name"] = "source"
    _mutate(config_dir, "metric_views/offer_skills.json", mutate_alias)
    report = _validate(config_dir)
    _assert_error(report, "joins[0].name", "duplicado o reservado")

    config_dir = _copy_valid(tmp_path / "unknown_alias")
    def mutate_expr(view):
        view["dimensions"][0]["expr"] = "ghost_alias.SkillName"
    _mutate(config_dir, "metric_views/offer_skills.json", mutate_expr)
    report = _validate(config_dir)
    _assert_error(report, "dimensions[0].expr", "alias no declarado")


def test_metric_view_rejects_wildcards(tmp_path):
    config_dir = _copy_valid(tmp_path)
    _mutate(
        config_dir,
        "metric_views/offer_volume.json",
        lambda view: view["dimensions"][0].update({"expr": "source.*"}),
    )
    report = _validate(config_dir)
    _assert_error(report, "dimensions[0].expr", "wildcard en identificadores")


def test_metric_view_rejects_features_above_dbr_17_3(tmp_path):
    cases = [
        ("SUM(SalaryMidAnnual_EUR) OVER (PARTITION BY role_category)", "ventana"),
        ("SUM(SalaryMidAnnual_EUR) OVER (ORDER BY role_category)", "ventana"),
        ("COUNT(*) QUALIFY COUNT(*) > 0", "QUALIFY"),
        ("AVG(SalaryMidAnnual_EUR) PARTITION BY role_category", "PARTITION BY"),
        ("SUM(SalaryMidAnnual_EUR) / :discount", "parámetro con nombre"),
        ("SUM(SalaryMidAnnual_EUR) / ${discount}", "parámetro o variable"),
        ("COUNT(source.*)", "wildcard en identificadores"),
    ]
    for index, (expression, expected_message) in enumerate(cases):
        config_dir = _copy_valid(tmp_path / f"case{index}")
        _mutate(
            config_dir,
            "metric_views/offer_salary.json",
            lambda view, expression=expression: view["measures"][0].update(
                {"expr": expression}
            ),
        )
        report = _validate(config_dir)
        _assert_error(report, "measures[0].expr", expected_message)
        assert any(
            "DBR > 17.3" in error["message"]
            for error in report["errors"]
            if "measures[0].expr" in error["path"]
        )


def test_metric_view_regex_and_literals_with_dot_star_or_over_are_valid(tmp_path):
    config_dir = _copy_valid(tmp_path)
    _mutate(
        config_dir,
        "metric_views/offer_volume.json",
        lambda view: view["dimensions"][0].update(
            {"expr": "RLIKE(location_country, '.*Spain')"}
        ),
    )
    _sync_yaml(config_dir)
    report = _validate(config_dir)
    assert report["ok"] is True, report["errors"]

    config_dir = _copy_valid(tmp_path / "literal")
    _mutate(
        config_dir,
        "metric_views/offer_volume.json",
        lambda view: view["dimensions"][0].update(
            {
                "expr": (
                    "CASE WHEN location_country = 'OVER (PARTITION BY x) :param ${x}' "
                    "THEN location_country ELSE location_city END"
                )
            }
        ),
    )
    _sync_yaml(config_dir)
    report = _validate(config_dir)
    assert report["ok"] is True, report["errors"]


def test_metric_view_requires_dashboard_kpi_coverage(tmp_path):
    config_dir = _copy_valid(tmp_path)
    _mutate(
        config_dir,
        "metric_views/offer_volume.json",
        lambda view: view["measures"][0].pop("parity_kpi"),
    )
    report = _validate(config_dir)
    _assert_error(report, "metric_views.measures.parity_kpi", "total_job_offers")


def test_metric_view_requires_agent_dimensions_and_skill_join(tmp_path):
    config_dir = _copy_valid(tmp_path)
    def remove_city(view):
        view["dimensions"] = [d for d in view["dimensions"] if d["name"] != "city"]
    _mutate(config_dir, "metric_views/offer_volume.json", remove_city)
    report = _validate(config_dir)
    _assert_error(report, "metric_views.dimensions", "city")

    config_dir = _copy_valid(tmp_path / "skills")
    def remove_skill_catalog(view):
        view["joins"] = [j for j in view["joins"] if j["name"] != "skill_catalog"]
    _mutate(config_dir, "metric_views/offer_skills.json", remove_skill_catalog)
    report = _validate(config_dir)
    _assert_error(report, "metric_views", "fact_offer_skills y dim_skill_list")


def test_metric_view_parity_kpi_must_exist_in_parity_reference(tmp_path):
    config_dir = _copy_valid(tmp_path)
    _mutate(
        config_dir,
        "metric_views/offer_volume.json",
        lambda view: view["measures"][0].update({"parity_kpi": "ghost_kpi"}),
    )
    report = _validate(config_dir)
    _assert_error(report, "measures[0].parity_kpi", "no existe en benchmark/parity.json")


def test_metric_view_duplicate_names_and_member_names(tmp_path):
    config_dir = _copy_valid(tmp_path)
    def duplicate_member(view):
        clone = copy.deepcopy(view["dimensions"][0])
        clone["expr"] = "location_city"
        view["dimensions"].append(clone)
    _mutate(config_dir, "metric_views/offer_volume.json", duplicate_member)
    report = _validate(config_dir)
    _assert_error(report, "dimensions", "nombre duplicado entre dimensiones y medidas")


def test_metric_view_render_is_deterministic_and_uses_fields():
    views = list(_valid_views(VALID_FIXTURE).values())
    first = render.render_metric_views(views, catalog="job_offers_dev")
    second = render.render_metric_views(views, catalog="job_offers_dev")
    assert first == second
    assert list(first) == sorted(first)
    assert set(first) == {
        "offer_volume",
        "offer_work_mode",
        "offer_salary",
        "offer_skills",
        "offer_ai_adoption",
    }
    text = first["offer_volume"]
    assert text.startswith("version: 1.1\n")
    assert 'source: "job_offers_dev.gold.fact_offers"' in text
    assert "dimensions:\n" in text
    assert "measures:\n" in text
    assert "\t" not in text
    assert text.endswith("\n")
    assert "parity_kpi" not in text
    assert "joins:" not in text


def test_metric_view_render_substitutes_catalog_and_renders_nested_joins_and_format():
    view = {
        "name": "demo",
        "comment": "Demo view",
        "source": {"table": "fact_offers"},
        "joins": [
            {
                "name": "offer_skills",
                "source": {"table": "fact_offer_skills"},
                "on": "source.job_id = offer_skills.JobID",
                "joins": [
                    {
                        "name": "skill_catalog",
                        "source": {"table": "dim_skill_list"},
                        "on": "offer_skills.Skill = skill_catalog.SkillName",
                    }
                ],
            }
        ],
        "dimensions": [
            {
                "name": "skill",
                "expr": "skill_catalog.SkillName",
                "comment": "Skill name",
                "display_name": "Skill",
                "synonyms": {"es": ["habilidad"], "en": ["skill"]},
            }
        ],
        "measures": [
            {
                "name": "skill_demand",
                "expr": "COUNT(*)",
                "comment": "Skill demand",
                "display_name": "Skill demand",
                "synonyms": {"es": ["demanda"], "en": ["demand"]},
                "format": {"type": "number", "decimal_places": 0, "abbreviation": True},
                "parity_kpi": "top_skill_demand",
            }
        ],
    }
    text = render.render_metric_view(view, catalog="job_offers_dev")
    assert 'source: "job_offers_dev.gold.fact_offers"' in text
    assert 'source: "job_offers_dev.gold.fact_offer_skills"' in text
    assert 'source: "job_offers_dev.gold.dim_skill_list"' in text
    assert "    joins:\n      - name: \"skill_catalog\"" in text
    assert 'format:\n      type: "number"\n      decimal_places:\n        type: "max"\n        places: 0\n      abbreviation: true' in text
    assert "filter:" not in text
    assert "parity_kpi" not in text


def test_metric_view_render_quotes_strings_and_dedups_synonyms():
    view = {
        "name": "demo",
        "comment": 'He said: "hello" # not a comment',
        "source": {"table": "fact_offers"},
        "dimensions": [
            {
                "name": "country",
                "expr": "location_country",
                "comment": "Line 1\nLine 2",
                "display_name": "Country",
                "synonyms": {"es": ["país", "España"], "en": ["country", "España"]},
            }
        ],
        "measures": [
            {
                "name": "total",
                "expr": "COUNT(*)",
                "comment": "Total offers",
                "display_name": "Total",
                "synonyms": {"es": ["total"], "en": ["total count"]},
                "format": {"type": "currency", "currency_code": "EUR", "decimal_places": 2},
            }
        ],
    }
    text = render.render_metric_view(view)
    assert 'comment: "He said: \\"hello\\" # not a comment"' in text
    assert 'comment: "Line 1\\nLine 2"' in text
    assert 'synonyms: ["país", "España", "country"]' in text
    assert 'format:\n      type: "currency"\n      decimal_places:\n        type: "max"\n        places: 2\n      currency_code: "EUR"' in text


def test_metric_view_render_rejects_invalid_catalog():
    view = {
        "name": "demo",
        "comment": "Demo view",
        "source": {"table": "fact_offers"},
        "dimensions": [],
        "measures": [],
    }
    with pytest.raises(ValueError):
        render.render_metric_view(view, catalog="bad-catalog")
    with pytest.raises(ValueError):
        render.render_metric_view(view, catalog="")


def test_metric_view_render_accepts_catalog_placeholder():
    view = {
        "name": "demo",
        "comment": "Demo view",
        "source": {"table": "fact_offers"},
        "dimensions": [],
        "measures": [],
    }
    text = render.render_versioned_metric_view(view)
    assert 'source: "${var.catalog}.gold.fact_offers"' in text
    assert text == render.render_metric_view(view, catalog=model.CATALOG_PLACEHOLDER)


def test_metric_view_yaml_artifacts_match_render_byte_for_byte():
    views = _valid_views(VALID_FIXTURE)
    assert len(views) == 5
    for stem, raw in views.items():
        expected = render.render_versioned_metric_view(raw)
        artifact = VALID_FIXTURE / "metric_views" / "yaml" / f"{stem}.yaml"
        assert artifact.is_file(), f"falta el YAML versionado de {stem}"
        assert artifact.read_bytes().decode("utf-8") == expected
        assert "${var.catalog}" in expected


def test_metric_view_yaml_sync_rejects_missing_outdated_orphan_and_accepts_crlf(tmp_path):
    config_dir = _copy_valid(tmp_path / "missing")
    (config_dir / "metric_views" / "yaml" / "offer_volume.yaml").unlink()
    report = _validate(config_dir)
    _assert_error(report, "metric_views/yaml/offer_volume.yaml", "falta el YAML versionado")

    config_dir = _copy_valid(tmp_path / "outdated")
    path = config_dir / "metric_views" / "yaml" / "offer_volume.yaml"
    path.write_text(path.read_text(encoding="utf-8") + "# stale\n", encoding="utf-8")
    report = _validate(config_dir)
    _assert_error(report, "metric_views/yaml/offer_volume.yaml", "no coincide con el render")

    config_dir = _copy_valid(tmp_path / "orphan")
    (config_dir / "metric_views" / "yaml" / "ghost.yaml").write_text(
        "version: 1.1\n", encoding="utf-8"
    )
    report = _validate(config_dir)
    _assert_error(report, "metric_views/yaml/ghost.yaml", "YAML versionado sin JSON fuente")

    config_dir = _copy_valid(tmp_path / "crlf")
    path = config_dir / "metric_views" / "yaml" / "offer_volume.yaml"
    text = path.read_bytes().decode("utf-8").replace("\n", "\r\n")
    path.write_bytes(text.encode("utf-8"))
    report = _validate(config_dir)
    assert report["ok"] is True, report["errors"]


def test_cli_render_regenerates_and_checks_yaml(tmp_path, capsys):
    config_dir = _copy_valid(tmp_path)
    _mutate(
        config_dir,
        "metric_views/offer_volume.json",
        lambda view: view.update({"comment": "Updated offer volume comment."}),
    )
    report = _validate(config_dir)
    _assert_error(report, "metric_views/yaml/offer_volume.yaml", "no coincide con el render")
    assert cli.main(["render", "--check", "--config-dir", str(config_dir)]) == 1
    captured = capsys.readouterr()
    assert "desincronizado" in captured.err
    assert cli.main(["render", "--config-dir", str(config_dir)]) == 0
    captured = capsys.readouterr()
    assert "regenerado" in captured.err
    yaml_text = (
        config_dir / "metric_views" / "yaml" / "offer_volume.yaml"
    ).read_text(encoding="utf-8")
    assert 'comment: "Updated offer volume comment."' in yaml_text
    assert "${var.catalog}" in yaml_text
    assert cli.main(["render", "--check", "--config-dir", str(config_dir)]) == 0
    capsys.readouterr()
    report = _validate(config_dir)
    assert report["ok"] is True, report["errors"]
    stale = config_dir / "metric_views" / "yaml" / "ghost.yaml"
    stale.write_text("version: 1.1\n", encoding="utf-8")
    assert cli.main(["render", "--config-dir", str(config_dir)]) == 0
    capsys.readouterr()
    assert not stale.exists()
    assert cli.main(["render", "--check", "--config-dir", str(config_dir)]) == 0
    capsys.readouterr()


def test_cli_render_errors_without_views_missing_dir_and_malformed_view(tmp_path, capsys):
    empty = tmp_path / "empty"
    empty.mkdir()
    assert cli.main(["render", "--config-dir", str(empty)]) == 1
    assert "No hay metric views" in capsys.readouterr().err
    assert cli.main(["render", "--config-dir", str(tmp_path / "missing")]) == 2
    assert "Render imposible" in capsys.readouterr().err
    config_dir = _copy_valid(tmp_path / "bad")
    (config_dir / "metric_views" / "offer_volume.json").write_text("null", encoding="utf-8")
    assert cli.main(["render", "--config-dir", str(config_dir)]) == 1
    assert "No se pudo renderizar" in capsys.readouterr().err


def test_metric_view_render_omits_empty_joins_and_filter():
    view = {
        "name": "demo",
        "comment": "Demo view",
        "source": {"table": "fact_offers"},
        "joins": [],
        "filter": None,
        "dimensions": [
            {
                "name": "country",
                "expr": "location_country",
                "comment": "Country",
                "display_name": "Country",
                "synonyms": {"es": ["país"], "en": ["country"]},
            }
        ],
        "measures": [
            {
                "name": "total",
                "expr": "COUNT(*)",
                "comment": "Total offers",
                "display_name": "Total",
                "synonyms": {"es": ["total"], "en": ["total"]},
                "format": {"type": "number", "decimal_places": 0},
            }
        ],
    }
    text = render.render_metric_view(view)
    assert "joins:" not in text
    assert "filter:" not in text


# --- synonyms --------------------------------------------------------------
def test_synonyms_require_non_empty_es_and_en(tmp_path):
    config_dir = _copy_valid(tmp_path)
    _mutate(
        config_dir,
        "metric_views/offer_volume.json",
        lambda view: view["dimensions"][0].update({"synonyms": {"es": [], "en": ["country"]}}),
    )
    report = _validate(config_dir)
    _assert_error(report, "dimensions[0].synonyms.es", "lista no vacía")

    config_dir = _copy_valid(tmp_path / "missing_lang")
    _mutate(
        config_dir,
        "metric_views/offer_volume.json",
        lambda view: view["measures"][0].update({"synonyms": {"es": ["total"]}}),
    )
    report = _validate(config_dir)
    _assert_error(report, "measures[0].synonyms.en", "lista no vacía")

    config_dir = _copy_valid(tmp_path / "unknown_lang")
    _mutate(
        config_dir,
        "metric_views/offer_volume.json",
        lambda view: view["synonyms"].update({"fr": ["offre"]}),
    )
    report = _validate(config_dir)
    _assert_error(report, "offer_volume.json.synonyms.fr", "idioma desconocido")


def test_synonyms_reject_duplicates_too_many_and_too_long(tmp_path):
    config_dir = _copy_valid(tmp_path)
    _mutate(
        config_dir,
        "metric_views/offer_volume.json",
        lambda view: view["dimensions"][0].update({"synonyms": {"es": ["país", "País"], "en": ["country"]}}),
    )
    report = _validate(config_dir)
    _assert_error(report, "dimensions[0].synonyms.es[1]", "duplicado")

    config_dir = _copy_valid(tmp_path / "too_many")
    _mutate(
        config_dir,
        "metric_views/offer_volume.json",
        lambda view: view["dimensions"][0].update(
            {"synonyms": {"es": [f"sinonimo{i}" for i in range(6)], "en": [f"synonym{i}" for i in range(5)]}}
        ),
    )
    report = _validate(config_dir)
    _assert_error(report, "dimensions[0].synonyms", "demasiados sinónimos")

    config_dir = _copy_valid(tmp_path / "too_long")
    _mutate(
        config_dir,
        "metric_views/offer_volume.json",
        lambda view: view["dimensions"][0].update({"synonyms": {"es": ["x" * 256], "en": ["country"]}}),
    )
    report = _validate(config_dir)
    _assert_error(report, "dimensions[0].synonyms.es[0]", "demasiado largo")


def test_synonyms_valid_bilingual_metadata_passes(tmp_path):
    config_dir = _copy_valid(tmp_path)
    def mutate(view):
        view["dimensions"][0]["synonyms"] = {
            "es": ["país", "nación"],
            "en": ["country", "nation"],
        }
    _mutate(config_dir, "metric_views/offer_volume.json", mutate)
    _sync_yaml(config_dir)
    report = _validate(config_dir)
    assert report["ok"] is True, report["errors"]


# --- privacy ---------------------------------------------------------------
def test_privacy_detects_secrets_pii_and_forbidden_column_without_echo(tmp_path):
    email = "analyst" + "@" + "example.com"
    phone = "+34 " + "600 123 456"
    credential_url = "https://" + "user:" + "pass1234" + "@example.org/path"
    sas_url = "https://acct.blob.core.windows.net/c?sv=2022-01-01&" + "sig=" + "AbCdEf123456"
    bearer = "Authorization: Bearer " + "A1b2C3d4E5f6G7h8"
    databricks_token = "dapi" + "0123456789abcdef0123456789abcdef"
    assignment = "password=" + "hunter2pass"
    sample_uuid = "123e4567" + "-e89b-12d3-a456-426614174000"
    long_hex = "0123456789abcdef" * 3
    payloads = [
        email,
        phone,
        credential_url,
        sas_url,
        bearer,
        databricks_token,
        assignment,
        sample_uuid,
        long_hex,
        FORBIDDEN_TOKEN,
    ]
    for index, payload in enumerate(payloads):
        config_dir = _copy_valid(tmp_path / f"case{index}")
        _mutate(
            config_dir,
            "metric_views/offer_volume.json",
            lambda view, payload=payload: view.update(
                {"comment": "Example value that must be rejected " + payload}
            ),
        )
        report = _validate(config_dir)
        _assert_error(report, "offer_volume.json.comment", "no permitido")
        assert all(payload not in error["message"] for error in report["errors"])


def test_privacy_scans_pages_agents_and_benchmark_texts(tmp_path):
    email = "person" + "@" + "example.org"
    config_dir = _copy_valid(tmp_path)
    _mutate(
        config_dir,
        "ontology/pages/offers_overview.json",
        lambda page: page.update({"body": page["body"] + "\nContact " + email + "\n"}),
    )
    _mutate(
        config_dir,
        "benchmark/questions.json",
        lambda payload: payload["questions"][0]["question"].update({"en": "Contact " + email}),
    )
    report = _validate(config_dir)
    _assert_error(report, "ontology/pages/offers_overview.json.body", "no permitido")
    _assert_error(report, "benchmark/questions.json.questions[0].question.en", "no permitido")

    config_dir = _copy_valid(tmp_path / "instructions")
    instructions = config_dir / "agents" / "instructions.md"
    instructions.write_text(
        instructions.read_text(encoding="utf-8") + "\nNever use " + FORBIDDEN_TOKEN + ".\n",
        encoding="utf-8",
    )
    report = _validate(config_dir)
    _assert_error(report, "agents/instructions.md", "no permitido")


def test_privacy_allows_clean_technical_metadata(tmp_path):
    config_dir = _copy_valid(tmp_path)
    _mutate(
        config_dir,
        "ontology/pages/offers_overview.json",
        lambda page: page.update(
            {
                "body": page["body"]
                + "\nFreshness: weekly snapshot. Tolerances: counts exact, percentages +/-0.1 pp, EUR +/-1 EUR.\n"
            }
        ),
    )
    report = _validate(config_dir)
    assert report["ok"] is True, report["errors"]


def test_privacy_parity_notes_may_explain_forbidden_column_but_not_sql(tmp_path):
    config_dir = _copy_valid(tmp_path)
    _mutate(
        config_dir,
        "benchmark/parity.json",
        lambda parity: parity["notes"].append(
            "The internal column " + FORBIDDEN_TOKEN + " is excluded from all KPIs."
        ),
    )
    report = _validate(config_dir)
    assert report["ok"] is True, report["errors"]

    config_dir = _copy_valid(tmp_path / "sql")
    _mutate(
        config_dir,
        "benchmark/parity.json",
        lambda parity: parity["kpis"][0].update(
            {"sql": "SELECT COUNT(" + FORBIDDEN_TOKEN + ") FROM job_offers.gold.fact_offers"}
        ),
    )
    report = _validate(config_dir)
    _assert_error(report, "benchmark/parity.json.kpis[0].sql", "no permitido")


# --- parity ----------------------------------------------------------------
def test_parity_fixture_is_valid():
    parity = _read_json(VALID_FIXTURE / "benchmark" / "parity.json")
    errors = []
    info = validate.validate_parity(parity, errors)
    assert errors == []
    assert info["kpi_count"] == 18
    assert info["data_date"] == "2026-12-16"
    assert set(model.REQUIRED_DASHBOARD_KPIS) <= info["kpi_ids"]


def test_parity_repo_reference_is_valid():
    parity = loader.load_json(REAL_PARITY, "referencia de paridad")
    errors = []
    info = validate.validate_parity(parity, errors)
    assert errors == []
    assert info["data_date"] == "2026-12-16"
    assert info["kpi_count"] == 37
    assert set(model.REQUIRED_DASHBOARD_KPIS) <= info["kpi_ids"]


def test_parity_repo_reference_passes_privacy_scanner_without_errors():
    parity = loader.load_json(REAL_PARITY, "referencia de paridad")
    privacy_errors = []
    validate.check_privacy({"benchmark/parity.json": parity}, privacy_errors)
    assert privacy_errors == []
    shape_errors = []
    validate.validate_parity(parity, shape_errors)
    assert shape_errors == []


def test_parity_requires_reference_kpis_and_unique_ids(tmp_path):
    config_dir = _copy_valid(tmp_path)
    _mutate(
        config_dir,
        "benchmark/parity.json",
        lambda parity: parity["kpis"].pop(0),
    )
    report = _validate(config_dir)
    _assert_error(report, "benchmark/parity.json.kpis", "faltan KPIs de referencia obligatorios")

    config_dir = _copy_valid(tmp_path / "duplicate")
    def duplicate_kpi(parity):
        clone = copy.deepcopy(parity["kpis"][0])
        parity["kpis"].append(clone)
    _mutate(config_dir, "benchmark/parity.json", duplicate_kpi)
    report = _validate(config_dir)
    _assert_error(report, "benchmark/parity.json.kpis", "KPI duplicado")


def test_parity_validates_dates_tolerances_and_values(tmp_path):
    config_dir = _copy_valid(tmp_path)
    def mutate(parity):
        parity["tolerances"].pop("eur")
        parity["kpis"][0]["value"] = True
        parity["kpis"][1]["data_date"] = "2026-12-15"
        parity["kpis"][2]["tolerance"] = -1
        parity["kpis"][3].pop("dashboard_ref")
    _mutate(config_dir, "benchmark/parity.json", mutate)
    report = _validate(config_dir)
    _assert_error(report, "benchmark/parity.json.tolerances.eur", "falta la tolerancia")
    _assert_error(report, "kpis[0].value", "número finito o texto no vacío")
    _assert_error(report, "kpis[1].data_date", "debe coincidir con data_date")
    _assert_error(report, "kpis[2].tolerance", "mayor o igual que 0")
    _assert_error(report, "kpis[3]", "falta el campo obligatorio 'dashboard_ref'")

    config_dir = _copy_valid(tmp_path / "date")
    _mutate(
        config_dir,
        "benchmark/parity.json",
        lambda parity: parity.update({"data_date": "16-12-2026"}),
    )
    report = _validate(config_dir)
    _assert_error(report, "benchmark/parity.json.data_date", "YYYY-MM-DD")


def test_parity_missing_section_is_warning_partial_and_error_complete(tmp_path):
    config_dir = tmp_path / "config"
    _copy_metric_views(config_dir)
    partial = validate.validate_directory(config_dir, require_complete=False)
    assert partial["ok"] is True, partial["errors"]
    assert any("benchmark_parity" in warning["message"] for warning in partial["warnings"])
    assert any("parity.json" in warning["message"] for warning in partial["warnings"])
    complete = validate.validate_directory(config_dir, require_complete=True)
    assert complete["ok"] is False
    _assert_error(complete, "benchmark/parity.json", "falta la sección obligatoria 'benchmark_parity'")


# --- domains and pages -----------------------------------------------------
def test_domains_and_pages_valid_fixture():
    report = _validate(VALID_FIXTURE)
    assert report["ok"] is True, report["errors"]
    assert report["summary"]["domains"] == ["job_offers"]
    assert report["summary"]["pages"] == ["offers_overview"]


def test_domains_reject_invalid_shape_objects_and_layers(tmp_path):
    config_dir = _copy_valid(tmp_path)
    def mutate(domains):
        domain = domains["domains"][0]
        domain["objects"][0]["name"] = "job_offers"
        domain["objects"][1]["name"] = "bronze"
        domain["objects"][2]["schema"] = "silver"
        domain["objects"].append({"type": "column", "name": "job_id"})
        domain["tag_key"] = "Bad-Key"
        domain["description"] = ""
    _mutate(config_dir, "ontology/domains.json", mutate)
    report = _validate(config_dir)
    _assert_error(report, "domains[0].objects[0].name", "debe declararse como '${var.catalog}'")
    _assert_error(report, "domains[0].objects[1].name", "no se expone el esquema 'bronze'")
    _assert_error(report, "domains[0].objects[2].schema", "no se expone la capa 'silver'")
    _assert_error(report, "domains[0].objects[6].type", "tipo de objeto no válido")
    _assert_error(report, "domains[0].tag_key", "tag_key inválido")
    _assert_error(report, "domains[0].description", "no puede estar vacío")


def test_domains_reject_broken_metric_view_and_agent_references(tmp_path):
    config_dir = _copy_valid(tmp_path)
    def mutate(domains):
        domains["domains"][0]["objects"].append({"type": "metric_view", "name": "ghost_view"})
        domains["domains"][0]["objects"].append({"type": "agent", "name": "other_agent"})
        domains["domains"][0]["objects"].append({"type": "table", "schema": "gold", "name": "missing_table"})
    _mutate(config_dir, "ontology/domains.json", mutate)
    report = _validate(config_dir)
    _assert_error(report, "domains[0].objects", "referencia rota: la metric view 'ghost_view'")
    _assert_error(report, "domains[0].objects", "no coincide con el agente declarado")
    _assert_error(report, "domains[0].objects", "objeto fuente/referenciado ausente")

    config_dir = _copy_valid(tmp_path / "no_agent")
    shutil.rmtree(config_dir / "agents")
    report = _validate(config_dir, require_complete=False)
    _assert_error(report, "domains[0].objects", "agents/agent.json (sección ausente)")


def test_domains_reject_schema_field_outside_tables(tmp_path):
    config_dir = _copy_valid(tmp_path)
    def mutate(domains):
        domains["domains"][0]["objects"].append(
            {"type": "schema", "name": "gold", "schema": "bronze"}
        )
        domains["domains"][0]["objects"].append(
            {"type": "metric_view", "name": "offer_volume", "schema": "gold"}
        )
    _mutate(config_dir, "ontology/domains.json", mutate)
    report = _validate(config_dir)
    _assert_error(report, "domains[0].objects[6].schema", "solo permitido en objetos de tipo 'table'")
    _assert_error(report, "domains[0].objects[7].schema", "solo permitido en objetos de tipo 'table'")


def test_pages_require_declared_domain_and_valid_fields(tmp_path):
    config_dir = _copy_valid(tmp_path)
    def mutate(page):
        page["domain"] = "unknown_domain"
        page["state"] = "ARCHIVED"
        page["body"] = ""
        page["name"] = "different_name"
        page["related_objects"].append({"type": "table", "schema": "gold", "name": "missing_table"})
    _mutate(config_dir, "ontology/pages/offers_overview.json", mutate)
    report = _validate(config_dir)
    _assert_error(report, "pages/offers_overview.json.domain", "dominio no declarado")
    _assert_error(report, "pages/offers_overview.json.state", "estado no válido")
    _assert_error(report, "pages/offers_overview.json.body", "no puede estar vacío")
    _assert_error(report, "pages/offers_overview.json.name", "debe coincidir con el nombre del fichero")
    _assert_error(report, "related_objects[2]", "objeto fuente/referenciado ausente")

    config_dir = _copy_valid(tmp_path / "no_domains")
    (config_dir / "ontology" / "domains.json").unlink()
    report = _validate(config_dir, require_complete=False)
    _assert_error(report, "pages/offers_overview.json.domain", "falta ontology/domains.json")


# --- certification ---------------------------------------------------------
def test_certification_valid_fixture_and_summary_classification():
    report = _validate(VALID_FIXTURE)
    assert report["ok"] is True, report["errors"]
    summary = report["summary"]
    assert summary["certified_tables"] == ["dim_skill_list", "fact_offer_skills", "fact_offers"]
    assert summary["certified_metric_views"] == sorted(
        ["offer_volume", "offer_work_mode", "offer_salary", "offer_skills", "offer_ai_adoption"]
    )
    assert "metric_view:offer_volume" in summary["managed_objects"]
    assert "domain:job_offers" in summary["managed_objects"]
    assert "page:offers_overview" in summary["managed_objects"]
    assert "gold_table:fact_offers" in summary["referenced_objects"]


def test_certification_requires_system_tag_and_valid_objects(tmp_path):
    config_dir = _copy_valid(tmp_path)
    def mutate(certification):
        certification["tag_key"] = "my_tag"
        certification["tag_value"] = "approved"
        certification["objects"].append({"type": "schema", "name": "gold", "reason": "Not certifiable."})
        certification["objects"].append({"type": "table", "schema": "gold", "name": "fact_offers", "reason": "Duplicate object."})
    _mutate(config_dir, "certification.json", mutate)
    report = _validate(config_dir)
    _assert_error(report, "certification.json.tag_key", "system.certification_status")
    _assert_error(report, "certification.json.tag_value", "certified")
    _assert_error(report, "objects[8].type", "tipo de objeto no certificable")
    _assert_error(report, "objects[9]", "objeto duplicado")


def test_certification_rejects_forbidden_layers_and_unknown_gold_tables(tmp_path):
    config_dir = _copy_valid(tmp_path)
    def mutate(certification):
        certification["objects"][0]["schema"] = "silver"
        certification["objects"][1]["name"] = "missing_table"
    _mutate(config_dir, "certification.json", mutate)
    report = _validate(config_dir)
    _assert_error(report, "objects[0].schema", "no se certifican tablas de 'silver'")
    _assert_error(report, "objects[1].name", "objeto fuente/referenciado ausente")


def test_certification_rejects_undeclared_and_uncertified_metric_views(tmp_path):
    config_dir = _copy_valid(tmp_path)
    def mutate(certification):
        certification["objects"] = [
            obj for obj in certification["objects"]
            if not (obj["type"] == "metric_view" and obj["name"] == "offer_salary")
        ]
        certification["objects"].append(
            {"type": "metric_view", "name": "ghost_view", "reason": "Broken reference."}
        )
    _mutate(config_dir, "certification.json", mutate)
    report = _validate(config_dir)
    _assert_error(report, "certification.json.objects", "referencia rota: la metric view 'ghost_view'")
    _assert_error(report, "certification.json.objects", "faltan: offer_salary")


def test_certification_rejects_broken_metric_view_reference_from_agent(tmp_path):
    config_dir = _copy_valid(tmp_path)
    _mutate(
        config_dir,
        "agents/agent.json",
        lambda agent: agent["data_sources"]["metric_views"].append("ghost_view"),
    )
    report = _validate(config_dir)
    _assert_error(report, "agents/agent.json.data_sources.metric_views", "referencia rota: la metric view 'ghost_view'")

    config_dir = _copy_valid(tmp_path / "uncertified")
    _mutate(
        config_dir,
        "agents/agent.json",
        lambda agent: agent["data_sources"]["metric_views"].append("offer_salary"),
    )
    report = _validate(config_dir)
    _assert_error(report, "agents/agent.json.data_sources.metric_views", "metric view duplicada")


# --- benchmark -------------------------------------------------------------
def test_benchmark_valid_fixture_covers_categories_complexity_and_examples():
    questions = _read_json(VALID_FIXTURE / "benchmark" / "questions.json")
    errors, warnings = [], []
    gold = loader.load_gold_metadata(REAL_GOLD)
    bundle = loader.load_config_dir(VALID_FIXTURE)
    inventory = validate.build_gold_inventory(gold)
    views = {
        "names": [],
        "names_set": {"offer_volume", "offer_work_mode", "offer_salary", "offer_skills", "offer_ai_adoption"},
        "dimensions": set(model.REQUIRED_METRIC_VIEW_DIMENSIONS),
        "measures": set(),
        "parity_kpis": {},
        "parity_kpi_paths": {},
        "source_tables": set(),
        "join_tables": set(),
        "joined_tables": {"fact_offers", "fact_offer_skills", "dim_skill_list"},
        "views": {},
        "duplicate_parity_kpis": set(),
    }
    parity_info = validate.validate_parity(bundle.benchmark_parity, errors)
    info = validate.validate_benchmark(
        questions, parity_info, True, True, views, inventory, errors, warnings
    )
    assert errors == []
    assert info["total"] == 16
    assert info["complex"] >= 8
    assert info["complex_pct"] >= 50.0
    assert set(info["categories"]) == set(model.BENCHMARK_CATEGORIES)
    assert set(info["mandatory_examples"]) == set(model.REQUIRED_BENCHMARK_EXAMPLES)
    assert info["statuses"] == {"pending": 16}


def test_benchmark_count_and_category_coverage(tmp_path):
    config_dir = _copy_valid(tmp_path)
    def drop_two(payload):
        payload["questions"] = payload["questions"][:-2]
    _mutate(config_dir, "benchmark/questions.json", drop_two)
    report = _validate(config_dir)
    _assert_error(report, "benchmark/questions.json.questions", "entre 15 y 20 preguntas")

    config_dir = _copy_valid(tmp_path / "too_many")
    def add_clones(payload):
        base = copy.deepcopy(payload["questions"][4])
        for index in range(5):
            clone = copy.deepcopy(base)
            clone["id"] = f"QX{index}"
            payload["questions"].append(clone)
    _mutate(config_dir, "benchmark/questions.json", add_clones)
    report = _validate(config_dir)
    _assert_error(report, "benchmark/questions.json.questions", "entre 15 y 20 preguntas")

    config_dir = _copy_valid(tmp_path / "category")
    def remove_category(payload):
        for question in payload["questions"]:
            if question["category"] == "ai_trend":
                question["category"] = "routing"
    _mutate(config_dir, "benchmark/questions.json", remove_category)
    report = _validate(config_dir)
    _assert_error(report, "benchmark/questions.json.questions", "faltan categorías del benchmark: ai_trend")


def test_benchmark_requires_half_complex_questions(tmp_path):
    config_dir = _copy_valid(tmp_path)
    def simplify(payload):
        for question in payload["questions"][4:]:
            if "mandatory_example" in question:
                continue
            question["filters"] = [{"dimension": "country", "operator": "=", "value": "Spain"}]
            question["tables"] = ["fact_offers"]
            question["joins"] = []
            question.pop("group_by", None)
    _mutate(config_dir, "benchmark/questions.json", simplify)
    report = _validate(config_dir)
    _assert_error(report, "benchmark/questions.json.questions", "al menos el 50 %")


def test_benchmark_requires_mandatory_examples_and_dimensions(tmp_path):
    config_dir = _copy_valid(tmp_path)
    _mutate(
        config_dir,
        "benchmark/questions.json",
        lambda payload: payload["questions"][3].pop("mandatory_example"),
    )
    report = _validate(config_dir)
    _assert_error(report, "benchmark/questions.json.questions", "ai_remote_country")

    config_dir = _copy_valid(tmp_path / "dimensions")
    def break_example(payload):
        question = payload["questions"][2]
        question["filters"] = [
            f for f in question["filters"] if f["dimension"] != "skill"
        ]
        question.pop("group_by", None)
    _mutate(config_dir, "benchmark/questions.json", break_example)
    report = _validate(config_dir)
    _assert_error(report, "questions[2].mandatory_example", "company_name, skill")

    config_dir = _copy_valid(tmp_path / "unknown_example")
    _mutate(
        config_dir,
        "benchmark/questions.json",
        lambda payload: payload["questions"][0].update({"mandatory_example": "bogus"}),
    )
    report = _validate(config_dir)
    _assert_error(report, "questions[0].mandatory_example", "ejemplo obligatorio desconocido")


def test_benchmark_validates_questions_bilingual_expected_tolerance_owner_status(tmp_path):
    config_dir = _copy_valid(tmp_path)
    def mutate(payload):
        question = payload["questions"][4]
        question["question"].pop("en")
        question["expected"]["value"] = ""
        question["tolerance"] = -1
        question["owner"] = ""
        question["status"] = "done"
    _mutate(config_dir, "benchmark/questions.json", mutate)
    report = _validate(config_dir)
    _assert_error(report, "questions[4].question", "falta el campo obligatorio 'en'")
    _assert_error(report, "questions[4].expected.value", "número finito o texto no vacío")
    _assert_error(report, "questions[4].tolerance", "mayor o igual que 0")
    _assert_error(report, "questions[4].owner", "no puede estar vacío")
    _assert_error(report, "questions[4].status", "estado no válido")


def test_benchmark_validates_filters_tables_and_joins_against_metric_views(tmp_path):
    config_dir = _copy_valid(tmp_path)
    def mutate(payload):
        payload["questions"][4]["filters"] = [
            {"dimension": "ghost_dimension", "operator": "=", "value": "x"}
        ]
        payload["questions"][4]["tables"] = ["missing_table"]
        payload["questions"][5]["joins"] = ["fact_offer_skills"]
    _mutate(config_dir, "benchmark/questions.json", mutate)
    report = _validate(config_dir)
    _assert_error(report, "questions[4].filters[0].dimension", "dimensión no declarada")
    _assert_error(report, "questions[4].tables[0]", "tabla gold desconocida")
    _assert_error(report, "questions[5].joins[0]", "debe figurar también en tables")

    config_dir = _copy_valid(tmp_path / "cross")
    def unsupported_join(payload):
        payload["questions"][4]["tables"].append("companies_complete_catalog")
        payload["questions"][4]["joins"] = ["companies_complete_catalog"]
    _mutate(config_dir, "benchmark/questions.json", unsupported_join)
    report = _validate(config_dir)
    _assert_error(report, "questions[4].joins[0]", "cruce no soportado por las metric views")


def test_benchmark_requires_metric_views_section(tmp_path):
    config_dir = tmp_path / "config"
    (config_dir / "benchmark").mkdir(parents=True)
    shutil.copy(VALID_FIXTURE / "benchmark" / "questions.json", config_dir / "benchmark" / "questions.json")
    shutil.copy(VALID_FIXTURE / "benchmark" / "parity.json", config_dir / "benchmark" / "parity.json")
    report = validate.validate_directory(config_dir, require_complete=False)
    _assert_error(report, "benchmark/questions.json", "no hay metric views declaradas")


def test_benchmark_parity_source_reference_must_exist(tmp_path):
    config_dir = _copy_valid(tmp_path)
    _mutate(
        config_dir,
        "benchmark/questions.json",
        lambda payload: payload["questions"][4]["expected"].update(
            {"source": "parity.json#ghost_kpi"}
        ),
    )
    report = _validate(config_dir)
    _assert_error(report, "questions[4].expected.source", "KPI inexistente en benchmark/parity.json")


# --- convergence -----------------------------------------------------------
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
    for number in range(1, 15):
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
    assert result["rows"] == 14
    assert result["missing"] == []
    assert result["invalid"] == []
    assert result["by_status"] == {"Pendiente": 14}


def test_convergence_missing_row_is_detected(tmp_path):
    path = _write_matrix(tmp_path, missing=("RF-14",))
    result = validate.check_convergence(path)
    assert result["ok"] is False
    assert result["missing"] == ["RF-14"]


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
        for number in range(1, 15)
    }
    green_evidences = {f"RF-{number}": "evidence.md" for number in range(1, 15)}
    green = _write_matrix(
        tmp_path,
        name="green.md",
        states=green_states,
        evidences=green_evidences,
    )
    assert validate.check_convergence(green, require_green=True)["ok"] is True


def test_convergence_without_header_is_invalid(tmp_path):
    path = tmp_path / "empty.md"
    path.write_text("# Sin tabla\n", encoding="utf-8")
    result = validate.check_convergence(path)
    assert result["ok"] is False
    assert result["missing"] == list(validate.model.REQUIRED_RFS)
    assert any("cabecera" in problem for problem in result["invalid"])


def test_convergence_real_spec_matrix_has_all_rows():
    result = validate.check_convergence(SPEC_CONVERGENCE)
    assert result["ok"] is True
    assert result["rows"] == 14
    assert result["missing"] == []
    assert result["invalid"] == []
    assert set(result["by_status"]) <= set(model.ALLOWED_STATES)
    assert sum(result["by_status"].values()) == 14


def test_convergence_pending_fixture_require_green_fails():
    result = validate.check_convergence(PENDING_CONVERGENCE)
    assert result["ok"] is True
    assert validate.check_convergence(PENDING_CONVERGENCE, require_green=True)["ok"] is False


def test_convergence_cli_exit_codes(tmp_path, capsys):
    pending = _write_matrix(tmp_path, name="pending.md")
    assert cli.main(["convergence", "--check", str(pending)]) == 0
    capsys.readouterr()
    assert cli.main(["convergence", "--check", str(pending), "--require-green"]) == 1
    capsys.readouterr()
    assert cli.main(["convergence", "--check", str(PENDING_CONVERGENCE), "--require-green"]) == 1
    capsys.readouterr()
    assert cli.main(["convergence", "--check", str(SPEC_CONVERGENCE)]) == 0
    capsys.readouterr()
    assert cli.main(["convergence", "--check", str(tmp_path / "missing.md")]) == 2
    capsys.readouterr()


# --- CLI -------------------------------------------------------------------
def test_cli_validate_passes_with_valid_fixture(capsys):
    code = cli.main(
        ["validate", "--config-dir", str(VALID_FIXTURE), "--require-complete"]
    )
    captured = capsys.readouterr()
    assert code == 0
    payload = json.loads(captured.out)
    assert payload["ok"] is True
    assert payload["summary"]["metric_views"] == 5
    assert "Ontología válida" in captured.err


def test_cli_validate_fails_with_invalid_fixture(capsys):
    code = cli.main(["validate", "--config-dir", str(INVALID_FIXTURE)])
    captured = capsys.readouterr()
    assert code == 1
    payload = json.loads(captured.out)
    assert payload["ok"] is False
    assert "Ontología inválida" in captured.err
    assert "metric_views" in captured.err


def test_cli_validate_partial_and_require_complete(tmp_path, capsys):
    config_dir = tmp_path / "config"
    (config_dir / "benchmark").mkdir(parents=True)
    shutil.copy(VALID_FIXTURE / "benchmark" / "parity.json", config_dir / "benchmark" / "parity.json")
    _copy_metric_views(config_dir)
    code = cli.main(["validate", "--config-dir", str(config_dir)])
    captured = capsys.readouterr()
    assert code == 0
    payload = json.loads(captured.out)
    assert payload["ok"] is True
    assert payload["warnings"]
    assert "aviso" in captured.err
    code = cli.main(
        ["validate", "--config-dir", str(config_dir), "--require-complete"]
    )
    captured = capsys.readouterr()
    assert code == 1
    payload = json.loads(captured.out)
    assert payload["ok"] is False
    assert "falta la sección obligatoria" in captured.err


def test_cli_validate_partial_requires_metric_views_core_section(tmp_path, capsys):
    config_dir = tmp_path / "config"
    (config_dir / "benchmark").mkdir(parents=True)
    shutil.copy(VALID_FIXTURE / "benchmark" / "parity.json", config_dir / "benchmark" / "parity.json")
    code = cli.main(["validate", "--config-dir", str(config_dir)])
    captured = capsys.readouterr()
    assert code == 1
    payload = json.loads(captured.out)
    assert payload["ok"] is False
    assert "sección núcleo 'metric_views'" in captured.err


def test_cli_validate_reports_load_errors_with_exit_code_2(tmp_path, capsys):
    assert cli.main(["validate", "--config-dir", str(tmp_path / "missing")]) == 2
    assert "Validación imposible" in capsys.readouterr().err

    config_dir = _copy_valid(tmp_path)
    (config_dir / "certification.json").write_text("{not json", encoding="utf-8")
    assert cli.main(["validate", "--config-dir", str(config_dir)]) == 2
    assert "Validación imposible" in capsys.readouterr().err


def test_cli_ddl_dry_run_returns_zero_changes_with_live_state(capsys):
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
    assert "stub" not in captured.err.lower()
    assert "0 cambio(s)" in captured.err


def test_cli_ddl_json_and_invalid_catalog(tmp_path, capsys):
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
    assert payload["catalog"] == "job_offers_dev"
    assert "metric_view:offer_volume" in payload["managed_objects"]
    assert "gold_table:fact_offers" in payload["referenced_objects"]

    assert (
        cli.main(
            [
                "ddl",
                "--dry-run",
                "--config-dir",
                str(VALID_FIXTURE),
                "--catalog",
                "bad-catalog",
                "--live-state",
                str(LIVE_FIXTURE),
            ]
        )
        == 2
    )
    assert "catálogo inválido" in capsys.readouterr().err


def test_cli_ddl_fails_with_invalid_fixture_and_missing_dir(tmp_path, capsys):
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

    code = cli.main(
        [
            "ddl",
            "--dry-run",
            "--config-dir",
            str(tmp_path / "missing"),
            "--catalog",
            "job_offers_dev",
            "--live-state",
            str(LIVE_FIXTURE),
        ]
    )
    assert code == 2
    assert "DDL imposible" in capsys.readouterr().err


def test_cli_ddl_plan_function_returns_plan_for_valid_fixture():
    plan = ddl.build_plan_from_directory(
        VALID_FIXTURE, catalog="job_offers_dev", live_state=LIVE_FIXTURE
    )
    assert plan["ok"] is True
    assert "stub" not in plan
    assert plan["dry_run"] is True
    assert plan["changes"] == 0
    assert plan["statements"] == []
    assert plan["rest_operations"] == []
    with pytest.raises(ValueError):
        ddl.build_plan_from_directory(VALID_FIXTURE, catalog="bad catalog")


def _cli_path():
    return REAL_CONFIG / "cli.py"


def test_cli_runs_as_script_from_repo_root():
    completed = subprocess.run(
        [
            sys.executable,
            str(_cli_path()),
            "validate",
            "--config-dir",
            str(VALID_FIXTURE),
            "--require-complete",
        ],
        cwd=REPO_ROOT,
        capture_output=True,
    )
    assert completed.returncode == 0, completed.stderr.decode("utf-8", errors="replace")
    payload = json.loads(completed.stdout.decode("utf-8"))
    assert payload["ok"] is True

    completed = subprocess.run(
        [sys.executable, str(_cli_path()), "validate", "--config-dir", str(INVALID_FIXTURE)],
        cwd=REPO_ROOT,
        capture_output=True,
    )
    assert completed.returncode == 1


def test_cli_validate_invalid_utf8_returns_exit_code_2_without_traceback(tmp_path):
    config_dir = _copy_valid(tmp_path)
    (config_dir / "certification.json").write_bytes(b"\xff\xfe not utf8")
    env = {**os.environ, "PYTHONIOENCODING": "cp1252"}
    completed = subprocess.run(
        [
            sys.executable,
            str(_cli_path()),
            "validate",
            "--config-dir",
            str(config_dir),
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
    for args in (["--help"], ["validate", "--help"], ["ddl", "--help"], ["convergence", "--help"]):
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


# --- T-03 real metric views and parity reference ---------------------------
def _real_views():
    return {
        path.stem: _read_json(path)
        for path in sorted(REAL_VIEWS_DIR.glob("*.json"))
    }


def test_metric_views_repo_real_config_is_valid_and_covers_dashboard_kpis():
    report = validate.validate_directory(REAL_CONFIG, require_complete=False)
    assert report["ok"] is True, report["errors"]
    assert report["errors"] == []
    summary = report["summary"]
    assert set(summary["metric_view_names"]) == REAL_VIEW_NAMES
    assert summary["metric_views"] == len(REAL_VIEW_NAMES)
    assert 5 <= summary["metric_views"] <= 8
    assert set(model.REQUIRED_METRIC_VIEW_DIMENSIONS) <= set(summary["dimensions"])
    assert summary["required_dashboard_kpis_covered"] == sorted(
        model.REQUIRED_DASHBOARD_KPIS
    )
    assert summary["parity_kpis"] == 37
    assert summary["parity_data_date"] == "2026-12-16"
    assert summary["sections_missing"] == []
    assert summary["benchmark_questions"] == 16
    assert summary["benchmark_complex_pct"] >= 50.0
    assert summary["domains"] == ["job_offers"]
    assert summary["agent"] == "talent_market_lens"
    assert summary["agent_objects"] == 17
    assert summary["pages"] == sorted(
        [
            "methodology_freshness",
            "semantic_model_kpis",
            "table_relationships_recipes",
        ]
    )
    assert summary["certified_metric_views"] == sorted(REAL_VIEW_NAMES)
    assert not any(
        "sección 'domains' opcional" in warning["message"]
        for warning in report["warnings"]
    )
    assert report["warnings"] == []


def test_metric_views_repo_synonyms_display_names_and_format_are_complete():
    views = _real_views()
    assert set(views) == REAL_VIEW_NAMES
    for name, view in views.items():
        assert view["name"] == name
        assert view["display_name"].strip()
        assert view["comment"].strip()
        for lang in model.SYNONYM_LANGS:
            assert view["synonyms"][lang]
            assert all(item.strip() for item in view["synonyms"][lang])
        assert view["dimensions"]
        assert view["measures"]
        for kind in ("dimensions", "measures"):
            for member in view[kind]:
                for field_name in ("display_name", "comment"):
                    assert member[field_name].strip(), (name, kind, member["name"])
                for lang in model.SYNONYM_LANGS:
                    values = member["synonyms"][lang]
                    assert values, (name, member["name"], lang)
                    assert all(value.strip() for value in values)
                total = {
                    item.strip().casefold()
                    for lang in model.SYNONYM_LANGS
                    for item in member["synonyms"][lang]
                }
                assert len(total) <= model.MAX_SYNONYMS_TOTAL
                if kind == "measures":
                    assert member["format"]["type"] in model.FORMAT_TYPES


def test_metric_views_repo_skills_and_calendar_joins_use_gold_tables():
    views = _real_views()
    skills = views["offer_skills"]
    assert skills["source"] == {"table": "fact_offer_skills"}
    joins = {join["name"]: join for join in skills["joins"]}
    assert set(joins) == {"offers", "skill_catalog"}
    assert joins["offers"]["source"] == {"table": "fact_offers"}
    assert joins["skill_catalog"]["source"] == {"table": "dim_skill_list"}
    assert "source.JobID" in joins["offers"]["on"]
    assert "offers.job_id" in joins["offers"]["on"]
    assert "source.Skill" in joins["skill_catalog"]["on"]
    assert "skill_catalog.SkillName" in joins["skill_catalog"]["on"]
    dims = {dim["name"]: dim for dim in skills["dimensions"]}
    assert {"skill", "skill_category"} <= set(dims)
    assert "skill_catalog.SkillName" in dims["skill"]["expr"]
    assert "skill_catalog.SkillCategory" in dims["skill_category"]["expr"]
    required_across_views = set(model.REQUIRED_METRIC_VIEW_DIMENSIONS)
    all_dim_names = {
        dim["name"] for view in views.values() for dim in view["dimensions"]
    }
    assert required_across_views <= all_dim_names

    monthly = views["offer_monthly_trend"]
    assert monthly["source"] == {"table": "fact_offers"}
    monthly_joins = {join["name"]: join for join in monthly["joins"]}
    assert monthly_joins["calendar"]["source"] == {"table": "dim_calendar"}
    assert monthly_joins["calendar"]["on"] == "source.posted_date = calendar.Date"
    assert "calendar.YearMonth" in {
        dim["expr"] for dim in monthly["dimensions"] if dim["name"] == "posted_month"
    }

    # No export-only columns or forbidden internal column in any SQL expression.
    gold = loader.load_gold_metadata(REAL_GOLD)
    inventory = validate.build_gold_inventory(gold)
    for view in views.values():
        assert view["source"]["table"] in inventory
        for join in view.get("joins") or []:
            assert join["source"]["table"] in inventory
        sql_parts = [view.get("filter") or ""]
        sql_parts.extend(m["expr"] for m in view["dimensions"])
        sql_parts.extend(m["expr"] for m in view["measures"])
        sql_parts.extend(join["on"] for join in view.get("joins") or [])
        for expression in sql_parts:
            assert "GeoCountry" not in expression
            assert "GeoRegion" not in expression
            assert FORBIDDEN_TOKEN not in expression


def test_metric_views_repo_versioned_yaml_is_synced_byte_for_byte():
    bundle = loader.load_config_dir(REAL_CONFIG)
    assert set(bundle.metric_views) == REAL_VIEW_NAMES
    assert set(bundle.metric_view_yamls) == REAL_VIEW_NAMES
    for stem, raw in bundle.metric_views.items():
        expected = render.render_versioned_metric_view(raw)
        assert render.normalize_yaml_text(bundle.metric_view_yamls[stem]) == expected
        assert "${var.catalog}.gold." in expected
        assert "dimensions:" in expected
        assert "measures:" in expected
        assert "parity_kpi" not in expected
    completed = subprocess.run(
        [
            sys.executable,
            str(_cli_path()),
            "render",
            "--check",
            "--config-dir",
            str(REAL_CONFIG),
        ],
        cwd=REPO_ROOT,
        capture_output=True,
    )
    assert completed.returncode == 0, completed.stderr.decode("utf-8", errors="replace")
    assert "6 fichero(s)" in completed.stderr.decode("utf-8", errors="replace")


def test_metric_views_and_parity_repo_pass_privacy_scanner_without_errors():
    bundle = loader.load_config_dir(REAL_CONFIG)
    errors = []
    validate.check_privacy(bundle.files, errors)
    assert errors == []
    for stem, view in bundle.metric_views.items():
        serialized = json.dumps(view, ensure_ascii=False)
        assert FORBIDDEN_TOKEN not in serialized, stem
        assert FORBIDDEN_TOKEN not in bundle.metric_view_yamls[stem], stem


def test_parity_repo_kpi_metric_view_references_resolve_to_declared_measures():
    views = _real_views()
    parity = loader.load_json(REAL_PARITY, "referencia de paridad")
    assert len(parity["kpis"]) == 37
    kpis = {kpi["id"]: kpi for kpi in parity["kpis"]}
    for kpi_id, kpi in kpis.items():
        assert "metric_view" in kpi, kpi_id
        assert "measure" in kpi, kpi_id
        view_name = kpi["metric_view"]
        measure_name = kpi["measure"]
        if view_name is None:
            assert measure_name is None, kpi_id
            assert kpi_id.startswith("salary_insights_spain_"), kpi_id
            continue
        assert view_name in views, kpi_id
        measures = {m["name"] for m in views[view_name]["measures"]}
        assert measure_name in measures, kpi_id
    for required in model.REQUIRED_DASHBOARD_KPIS:
        assert kpis[required]["metric_view"] is not None, required
        assert kpis[required]["measure"] is not None, required
    for example_id in REAL_MANDATORY_EXAMPLE_IDS.values():
        assert kpis[example_id]["metric_view"] is not None
        assert kpis[example_id]["measure"] is not None
    assert kpis["top_skill_name"]["metric_view"] == "offer_skills"
    assert kpis["top_skill_share_pct"]["metric_view"] == "offer_volume"
    assert kpis["top_skill_share_pct"]["measure"] == "python_offer_share_pct"
    assert kpis["top_skill_median_salary_eur"]["metric_view"] == "offer_skills"
    assert kpis["top_skill_median_salary_eur"]["measure"] == "skill_pair_median_salary_eur"


def test_parity_repo_rf10_mandatory_examples_have_expected_values_and_filters():
    parity = loader.load_json(REAL_PARITY, "referencia de paridad")
    kpis = {kpi["id"]: kpi for kpi in parity["kpis"]}
    expected = {
        "example_role_country_month": (291, "offers", 0),
        "example_skill_role_country": (36500.0, "EUR", 1.0),
        "example_company_skill": ("Randstad", "company", 0),
        "example_ai_remote_country": (1, "offers", 0),
    }
    for kpi_id, (value, unit, tolerance) in expected.items():
        kpi = kpis[kpi_id]
        assert kpi["value"] == value
        assert kpi["unit"] == unit
        assert kpi["tolerance"] == tolerance
        assert kpi["data_date"] == "2026-12-16"
        assert kpi["measured_from"] == "gold/pbi_export"
        assert kpi["sql"].strip()
        assert kpi["definition"].strip()
        assert kpi["dashboard_ref"].strip()
        assert kpi["metric_view"] in REAL_VIEW_NAMES

    items = parity["reference_lists"]["rf10_mandatory_examples"]["items"]
    assert len(items) == 4
    by_mandatory = {item["mandatory_example"]: item for item in items}
    assert set(by_mandatory) == set(REAL_MANDATORY_EXAMPLE_IDS)
    for mandatory, item in by_mandatory.items():
        assert item["id"] == REAL_MANDATORY_EXAMPLE_IDS[mandatory]
        assert item["parity_kpi_ref"] == f"parity.json#{item['id']}"
        assert item["filters"]
        assert isinstance(item["tables"], list) and item["tables"]
        assert isinstance(item["joins"], list)
        assert item["question"]["es"].strip()
        assert item["question"]["en"].strip()
        assert item["sql"].strip()
        assert item["metric_view"] in REAL_VIEW_NAMES
        dims = {f["dimension"] for f in item["filters"]}
        dims.update(item.get("group_by", []))
        assert set(model.MANDATORY_EXAMPLE_DIMENSIONS[mandatory]) <= dims
    assert "posted_date" in {
        f["dimension"] for f in by_mandatory["ai_remote_country"]["filters"]
    }
    temporal = [
        f for f in by_mandatory["ai_remote_country"]["filters"]
        if f["dimension"] == "posted_date"
    ]
    assert temporal == [
        {
            "dimension": "posted_date",
            "operator": "between",
            "value": ["2026-11-17", "2026-12-16"],
        }
    ]
    alternative = by_mandatory["ai_remote_country"]["alternatives"][0]
    assert alternative["value"] == 2
    assert any(
        f["dimension"] == "posted_month" and f["value"] == "2026-11"
        for f in alternative["filters"]
    )
    assert "last 30 days" in by_mandatory["ai_remote_country"]["definition"]
    assert kpis["example_ai_remote_country"]["value"] == 1


def test_parity_metric_view_reference_fields_validate_against_declared_views(tmp_path):
    config_dir = _copy_valid(tmp_path / "unknown_view")
    def bad_view(parity):
        parity["kpis"][0]["metric_view"] = "ghost_view"
        parity["kpis"][0]["measure"] = "total_job_offers"
    _mutate(config_dir, "benchmark/parity.json", bad_view)
    report = _validate(config_dir)
    _assert_error(
        report,
        "benchmark/parity.json.kpis[0].metric_view",
        "metric view no declarada",
    )

    config_dir = _copy_valid(tmp_path / "unknown_measure")
    def bad_measure(parity):
        parity["kpis"][0]["metric_view"] = "offer_volume"
        parity["kpis"][0]["measure"] = "ghost_measure"
    _mutate(config_dir, "benchmark/parity.json", bad_measure)
    report = _validate(config_dir)
    _assert_error(
        report,
        "benchmark/parity.json.kpis[0].measure",
        "no está declarada en la metric view",
    )

    config_dir = _copy_valid(tmp_path / "measure_without_view")
    def measure_without_view(parity):
        parity["kpis"][0]["metric_view"] = None
        parity["kpis"][0]["measure"] = "total_job_offers"
    _mutate(config_dir, "benchmark/parity.json", measure_without_view)
    report = _validate(config_dir)
    _assert_error(report, "benchmark/parity.json.kpis[0].measure", "requiere 'metric_view'")

    config_dir = _copy_valid(tmp_path / "valid_refs")
    def valid_refs(parity):
        parity["kpis"][0]["metric_view"] = "offer_volume"
        parity["kpis"][0]["measure"] = "total_job_offers"
    _mutate(config_dir, "benchmark/parity.json", valid_refs)
    report = _validate(config_dir)
    assert report["ok"] is True, report["errors"]


def _real_matching_live_state():
    bundle = loader.load_config_dir(REAL_CONFIG)
    gold = loader.load_gold_metadata(REAL_GOLD)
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
            {
                "name": f"pages/{stem}",
                "domain": "domains/system-general-domain",
                "display_name": page["display_name"],
                "description": page["description"],
                "body": page["body"],
                "synonyms": render.combined_synonyms(page["synonyms"]),
                "state": page["state"],
            }
        )
    return live


def test_cli_validate_render_and_ddl_on_real_repo_config(tmp_path):
    validate_completed = subprocess.run(
        [
            sys.executable,
            str(_cli_path()),
            "validate",
            "--config-dir",
            str(REAL_CONFIG),
        ],
        cwd=REPO_ROOT,
        capture_output=True,
    )
    assert validate_completed.returncode == 0, validate_completed.stderr.decode(
        "utf-8", errors="replace"
    )
    try:
        stdout_text = validate_completed.stdout.decode("utf-8")
    except UnicodeDecodeError:
        stdout_text = validate_completed.stdout.decode("cp1252", errors="replace")
    payload = json.loads(stdout_text)
    assert payload["ok"] is True
    assert payload["summary"]["metric_views"] == 6
    assert payload["summary"]["parity_kpis"] == 37
    assert payload["summary"]["required_dashboard_kpis_covered"] == sorted(
        model.REQUIRED_DASHBOARD_KPIS
    )
    assert len(payload["summary"]["pages"]) == 3
    assert len(payload["summary"]["certified_tables"]) == 11

    live_path = tmp_path / "live_state.json"
    live_path.write_text(
        json.dumps(_real_matching_live_state(), ensure_ascii=False), encoding="utf-8"
    )
    ddl_completed = subprocess.run(
        [
            sys.executable,
            str(_cli_path()),
            "ddl",
            "--dry-run",
            "--config-dir",
            str(REAL_CONFIG),
            "--catalog",
            "job_offers_dev",
            "--live-state",
            str(live_path),
        ],
        cwd=REPO_ROOT,
        capture_output=True,
    )
    assert ddl_completed.returncode == 0, ddl_completed.stderr.decode(
        "utf-8", errors="replace"
    )
    assert ddl_completed.stdout.decode("utf-8").strip() == "0 changes"
    ddl_stderr = ddl_completed.stderr.decode("utf-8", errors="replace")
    assert "stub" not in ddl_stderr.lower()
    assert "0 cambio(s)" in ddl_stderr


def _render_sql_lines(yaml_text):
    """Extract rendered SQL expressions/filters/join conditions from a YAML artifact."""
    sql_lines = []
    for line in yaml_text.splitlines():
        stripped = line.strip()
        for prefix in ("expr: ", "filter: ", '"on": '):
            if stripped.startswith(prefix):
                value = stripped[len(prefix):].strip()
                if value.startswith('"') and value.endswith('"'):
                    sql_lines.append(json.loads(value))
                else:
                    sql_lines.append(value)
    return sql_lines


def test_metric_view_render_substitutes_catalog_in_sources_filters_exprs_and_on():
    view = {
        "schema_version": 1,
        "name": "demo_catalog",
        "display_name": "Demo catalog",
        "comment": "Demo view for catalog placeholder substitution tests.",
        "synonyms": {"es": ["prueba"], "en": ["test"]},
        "source": {"table": "fact_offers"},
        "filter": (
            "COALESCE(SalaryMaxAnnual_EUR, 0) BETWEEN 0 AND "
            "(SELECT MAX(SalaryMaxAnnual_EUR) FROM ${var.catalog}.gold.fact_offers)"
        ),
        "joins": [
            {
                "name": "calendar",
                "source": {"table": "dim_calendar"},
                "on": (
                    "source.posted_date = calendar.Date AND EXISTS "
                    "(SELECT 1 FROM ${var.catalog}.gold.dim_calendar)"
                ),
            }
        ],
        "dimensions": [
            {"name": "posted_date", "expr": "posted_date", "display_name": "Posting date",
             "comment": "Posting date of the offer.", "synonyms": {"es": ["fecha"], "en": ["date"]}}
        ],
        "measures": [
            {
                "name": "recent_offers",
                "expr": (
                    "COUNT(*) FILTER (WHERE posted_date > (SELECT MAX(posted_date) "
                    "FROM ${var.catalog}.gold.fact_offers) - INTERVAL 7 DAYS)"
                ),
                "display_name": "Recent offers",
                "comment": "Recent offers using the global snapshot anchor.",
                "synonyms": {"es": ["ofertas recientes"], "en": ["recent offers"]},
                "format": {"type": "number", "decimal_places": 0},
            }
        ],
    }
    versioned = render.render_versioned_metric_view(view)
    assert 'source: "${var.catalog}.gold.fact_offers"' in versioned
    versioned_sql = _render_sql_lines(versioned)
    assert any("FROM ${var.catalog}.gold.fact_offers" in sql for sql in versioned_sql)
    assert any("FROM ${var.catalog}.gold.dim_calendar" in sql for sql in versioned_sql)
    assert versioned.count("${var.catalog}.gold.") >= 4

    dev = render.render_metric_view(view, "job_offers_dev")
    assert "${" not in dev
    assert 'source: "job_offers_dev.gold.fact_offers"' in dev
    assert 'source: "job_offers_dev.gold.dim_calendar"' in dev
    sql_lines = _render_sql_lines(dev)
    assert any("FROM job_offers_dev.gold.fact_offers" in sql for sql in sql_lines)
    assert any("FROM job_offers_dev.gold.dim_calendar" in sql for sql in sql_lines)
    for sql in sql_lines:
        assert not re.search(
            r"\bFROM\s+(?!job_offers_dev\.gold\.)[A-Za-z_][A-Za-z0-9_.]*", sql
        ), sql


def test_metric_views_repo_render_for_dev_qualifies_all_table_references():
    views = _real_views()
    for stem, raw in views.items():
        versioned = render.render_versioned_metric_view(raw)
        dev = render.render_metric_view(raw, "job_offers_dev")
        assert "${" not in dev, stem
        assert "job_offers.gold" not in dev, stem
        assert "job_offers_dev.gold." in dev, stem
        source_lines = [
            line.strip() for line in dev.splitlines()
            if line.strip().startswith("source: ")
        ]
        assert source_lines, stem
        for line in source_lines:
            value = json.loads(line.split(":", 1)[1].strip())
            assert value.startswith("job_offers_dev.gold."), (stem, value)
        for sql in _render_sql_lines(dev):
            for match in re.finditer(
                r"\b(?:FROM|JOIN)\s+([A-Za-z_][A-Za-z0-9_.]*)", sql
            ):
                target = match.group(1)
                assert not target.startswith("${"), (stem, target)
                assert target.startswith("job_offers_dev.gold."), (stem, target)
            assert not re.search(
                r"\bFROM\s+(fact_offers|fact_offer_skills|dim_skill_list|dim_calendar|companies_complete_catalog)\b",
                sql,
            ), (stem, sql)
        for sql in _render_sql_lines(versioned):
            for match in re.finditer(
                r"\b(?:FROM|JOIN)\s+(\$\{[^}]+\}\.[A-Za-z0-9_.]+|[A-Za-z_][A-Za-z0-9_.]*)",
                sql,
            ):
                assert match.group(1).startswith("${var.catalog}.gold."), (stem, sql)

    volume_yaml = (REAL_VIEWS_DIR / "yaml" / "offer_volume.yaml").read_text(encoding="utf-8")
    assert volume_yaml.count("FROM ${var.catalog}.gold.fact_offers") == 2
    assert not re.search(r"\bFROM\s+fact_offers\b", volume_yaml)
    volume_dev = render.render_metric_view(_real_views()["offer_volume"], "job_offers_dev")
    assert volume_dev.count("FROM job_offers_dev.gold.fact_offers") == 2


def test_metric_view_validator_allows_catalog_placeholder_and_rejects_other_variables(tmp_path):
    replacement = (
        "COUNT(*) FILTER (WHERE posted_date > "
        "(SELECT MAX(posted_date) FROM ${var.catalog}.gold.fact_offers) - INTERVAL 7 DAYS)"
    )
    config_dir = _copy_valid(tmp_path / "ok")
    _mutate(
        config_dir,
        "metric_views/offer_salary.json",
        lambda view: view["measures"][0].update({"expr": replacement}),
    )
    _sync_yaml(config_dir)
    report = _validate(config_dir)
    assert report["ok"] is True, report["errors"]

    for index, expression in enumerate(
        (
            "COUNT(*) FILTER (WHERE posted_date > (SELECT MAX(posted_date) FROM ${var.other}.gold.fact_offers))",
            "COUNT(*) FILTER (WHERE posted_date > (SELECT MAX(posted_date) FROM ${var.catalog}.bronze.fact_offers))",
        )
    ):
        config_dir = _copy_valid(tmp_path / f"bad{index}")
        _mutate(
            config_dir,
            "metric_views/offer_salary.json",
            lambda view, expression=expression: view["measures"][0].update({"expr": expression}),
        )
        _sync_yaml(config_dir)
        report = _validate(config_dir)
        assert report["ok"] is False


def test_metric_view_validator_rejects_unqualified_gold_tables_after_from_join(tmp_path):
    cases = [
        (
            "COUNT(*) FILTER (WHERE posted_date > (SELECT MAX(posted_date) FROM fact_offers) - INTERVAL 7 DAYS)",
            "FROM fact_offers",
        ),
        ("SUM((SELECT COUNT(*) FROM fact_offers))", "subconsulta SUM"),
        (
            "COUNT(*) FILTER (WHERE EXISTS (SELECT 1 FROM ${var.catalog}.gold.fact_offers JOIN dim_calendar ON TRUE))",
            "JOIN dim_calendar",
        ),
        (
            "COUNT(*) FILTER (WHERE EXISTS (SELECT 1 FROM job_offers.gold.fact_offers))",
            "catálogo hardcodeado",
        ),
    ]
    for index, (expression, label) in enumerate(cases):
        config_dir = _copy_valid(tmp_path / f"bad{index}")
        _mutate(
            config_dir,
            "metric_views/offer_volume.json",
            lambda view, expression=expression: view["measures"][0].update({"expr": expression}),
            )
        _sync_yaml(config_dir)
        report = _validate(config_dir)
        _assert_error(report, "measures[0].expr", "sin cualificar")

    config_dir = _copy_valid(tmp_path / "alias")
    def rename_alias(view):
        for join in view["joins"]:
            if join["name"] == "fact_offers":
                join["name"] = "offers"
                join["on"] = join["on"].replace("fact_offers.", "offers.")
        for member in view["dimensions"] + view["measures"]:
            member["expr"] = member["expr"].replace("fact_offers.", "offers.")
    _mutate(config_dir, "metric_views/offer_skills.json", rename_alias)
    _sync_yaml(config_dir)
    report = _validate(config_dir)
    assert report["ok"] is True, report["errors"]


def test_metric_views_repo_skill_share_and_pair_median_semantics_are_explicit():
    views = _real_views()
    volume = views["offer_volume"]
    volume_measures = {m["name"]: m for m in volume["measures"]}
    assert "python_offer_share_pct" in volume_measures
    share = volume_measures["python_offer_share_pct"]
    assert "array_contains(skills, 'Python')" in share["expr"]
    assert "NULLIF(COUNT(*), 0)" in share["expr"]
    assert "SELECT COUNT(*)" not in share["expr"]
    assert share["parity_kpi"] == "top_skill_share_pct"
    assert "filter context" in share["comment"]
    assert "Python-specific" in share["comment"]

    skills = views["offer_skills"]
    assert "share" not in skills["comment"].lower()
    assert "pair-grain" in skills["comment"]
    skill_measures = {m["name"]: m for m in skills["measures"]}
    assert "skill_share_pct" not in skill_measures
    assert "skill_median_salary_eur" not in skill_measures
    assert "skill_pair_median_salary_eur" in skill_measures
    median = skill_measures["skill_pair_median_salary_eur"]
    assert "pair grain" in median["comment"]
    assert "single skill" in median["comment"]
    assert median["parity_kpi"] == "top_skill_median_salary_eur"
    assert "filter" not in skills

    parity = loader.load_json(REAL_PARITY, "referencia de paridad")
    kpis = {kpi["id"]: kpi for kpi in parity["kpis"]}
    assert kpis["top_skill_share_pct"]["metric_view"] == "offer_volume"
    assert kpis["top_skill_share_pct"]["measure"] == "python_offer_share_pct"
    assert "19/291" in kpis["top_skill_share_pct"]["notes"]
    assert kpis["top_skill_median_salary_eur"]["measure"] == "skill_pair_median_salary_eur"
    assert "pair" in kpis["top_skill_median_salary_eur"]["notes"]
    assert kpis["example_skill_role_country"]["measure"] == "skill_pair_median_salary_eur"

    last7 = volume_measures["offers_last_7_days"]
    last30 = volume_measures["offers_last_30_days"]
    assert "${var.catalog}.gold.fact_offers" in last7["expr"]
    assert "${var.catalog}.gold.fact_offers" in last30["expr"]
    assert "global maximum" in last7["comment"]
    assert "global maximum" in last30["comment"]
    assert "not recomputed" in last7["comment"]
    assert "global snapshot anchor" in kpis["offers_last_7_days"]["notes"]
    assert "global snapshot anchor" in kpis["offers_last_30_days"]["notes"]
