"""Offline documentation tests for spec 015 (T-08/T-09).

Standard library + pytest only; no Spark, no network, no Databricks calls.
The tests read repository files and reuse the privacy rules of the metadata
validator. Test names follow the ``-k "costs or runbook"`` filter documented
in specs/015-Catalog-Metadata/spec.md and tasks.md.
"""
from __future__ import annotations

import json
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from catalog_metadata import validate  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parents[2]
AGENTS_PATH = REPO_ROOT / "AGENTS.md"
DATABRICKS_YML = REPO_ROOT / "databricks.yml"
RUNBOOK_PATH = REPO_ROOT / "docs" / "RUNBOOK.md"
DATA_SOURCES_PATH = REPO_ROOT / "docs" / "DATA_SOURCES.md"
COSTS_PATH = REPO_ROOT / "docs" / "costs.md"
GOVERNANCE_PATH = REPO_ROOT / "docs" / "ai" / "governance.md"
METADATA_DIR = REPO_ROOT / "databricks_notebooks" / "catalog_metadata" / "metadata"
JOB_RESOURCE = REPO_ROOT / "resources" / "catalog_metadata.job.yml"
EVIDENCE_T06 = (
    REPO_ROOT / "specs" / "015-Catalog-Metadata" / "evidence" / "t06-dev-run.md"
)
EVIDENCE_T07 = (
    REPO_ROOT / "specs" / "015-Catalog-Metadata" / "evidence" / "t07-prod-run.md"
)
EVIDENCE_T08 = (
    REPO_ROOT / "specs" / "015-Catalog-Metadata" / "evidence" / "t08-genie-instructions.md"
)
EVIDENCE_T09 = (
    REPO_ROOT / "specs" / "015-Catalog-Metadata" / "evidence" / "t09-close.md"
)
EVIDENCE_INDEX = REPO_ROOT / "specs" / "015-Catalog-Metadata" / "evidence.md"
CONVERGENCE_PATH = REPO_ROOT / "specs" / "015-Catalog-Metadata" / "convergence.md"


def _read(path):
    return Path(path).read_text(encoding="utf-8")


def _agents_data_block():
    text = _read(AGENTS_PATH)
    match = re.search(
        r"(?ms)^## Datos \(Genie Code\)\s*$.*?(?=^## |\Z)",
        text,
    )
    assert match is not None, "falta la sección ## Datos (Genie Code) en AGENTS.md"
    return match.group(0).strip()


def _metadata_comments():
    """Return every non-empty comment in catalog.json and the four schema files."""
    comments = []
    for filename in ("catalog.json", "bronze.json", "silver.json", "gold.json", "ops.json"):
        data = json.loads(_read(METADATA_DIR / filename))
        if isinstance(data, dict) and isinstance(data.get("comment"), str):
            comments.append(data["comment"])
        tables = data.get("tables", {})
        if not isinstance(tables, dict):
            continue
        for table in tables.values():
            if isinstance(table.get("comment"), str):
                comments.append(table["comment"])
            columns = table.get("columns", {})
            if not isinstance(columns, dict):
                continue
            for column in columns.values():
                if isinstance(column.get("comment"), str):
                    comments.append(column["comment"])
    return [comment.strip() for comment in comments if comment.strip()]


def _sync_paths():
    lines = _read(DATABRICKS_YML).splitlines()
    sync_index = None
    for index, line in enumerate(lines):
        if line.rstrip() == "sync:":
            sync_index = index
            break
    assert sync_index is not None, "databricks.yml no declara el bloque sync"
    paths = []
    in_paths = False
    paths_indent = None
    for line in lines[sync_index + 1 :]:
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        indent = len(line) - len(line.lstrip(" "))
        stripped = line.strip()
        if indent == 0:
            break
        if stripped == "paths:":
            in_paths = True
            paths_indent = indent
            continue
        if in_paths:
            if indent <= paths_indent and not stripped.startswith("- "):
                break
            match = re.match(r"^-\s+(.+?)\s*$", stripped)
            if match:
                paths.append(match.group(1).strip("'\""))
    return paths


def _privacy_hits(text, skip_labels=()):
    hits = []
    for label, patterns in validate.PRIVACY_RULES:
        if label in skip_labels:
            continue
        if any(pattern.search(text) for pattern in patterns):
            hits.append(label)
    return hits


def test_agents_md_data_block_has_inline_genie_routing():
    block = _agents_data_block()
    expected = (
        "job_offers",
        "job_offers_dev",
        "gold",
        "fact_offers",
        "fact_offer_skills",
        "fact_offer_skills_ai",
        "v_fact_offer_skills_all",
        "source",
        "regex",
        "llm",
        "silver",
        "bronze",
        "gold/pbi_export",
        "gold/pbi_export_dev",
        "50 columnas",
        "description_clean",
        "sensitivity",
        "ai_*",
        "ai_confidence",
        "NULL",
        "abstención",
        "prompt_v6",
        "schema_v1",
        "llama-3.3-70b",
        "Europe/Madrid",
        "23:00",
        "01:00 UTC",
        "8 días",
        "databricks_notebooks/catalog_metadata/metadata/",
        "catalog_metadata",
        "docs/DATA_SOURCES.md",
        "docs/RUNBOOK.md",
        "docs/ai/governance.md",
        "SQL warehouse",
        "0,43 €",
    )
    missing = [token for token in expected if token not in block]
    assert not missing, f"faltan conceptos en el bloque de Genie Code: {missing}"

    # The block routes and gives rules; it must stay brief and must not copy
    # the Unity Catalog metadata (comments or column listings).
    assert len(block) <= 6500
    assert '"columns"' not in block
    assert '"grain"' not in block
    assert '"comment"' not in block
    metadata_comments = _metadata_comments()
    assert metadata_comments, "no se encontraron comentarios de metadata para comprobar"
    for comment in metadata_comments:
        assert comment not in block, "el bloque de AGENTS.md copia un comentario de la metadata"


def test_agents_md_links_and_referenced_paths_exist():
    block = _agents_data_block()
    documented_paths = (
        "databricks_notebooks/catalog_metadata/metadata/",
        "docs/DATA_SOURCES.md",
        "docs/RUNBOOK.md",
        "docs/ai/governance.md",
    )
    for relative in documented_paths:
        assert relative in block, f"la ruta documentada no aparece en el bloque: {relative}"
        target = REPO_ROOT / relative.rstrip("/")
        assert target.exists(), f"no existe la ruta referenciada: {relative}"
        if target.is_file():
            assert target.stat().st_size > 0
    for filename in ("catalog.json", "bronze.json", "silver.json", "gold.json", "ops.json"):
        target = METADATA_DIR / filename
        assert target.is_file(), f"falta el fichero de metadatos: {filename}"
        assert target.stat().st_size > 0
        assert filename in block
    assert JOB_RESOURCE.is_file() and JOB_RESOURCE.stat().st_size > 0
    job_text = _read(JOB_RESOURCE)
    assert re.search(r"^\s*catalog_metadata\s*:\s*$", job_text, re.MULTILINE)
    assert re.search(r"^\s*notebook_path\s*:", job_text, re.MULTILINE)
    assert not re.search(r"^\s*schedule\s*:", job_text, re.MULTILINE)
    assert "job `catalog_metadata`" in block


def test_databricks_yml_sync_paths_include_agents_md():
    paths = _sync_paths()
    assert set(paths) == {"databricks_notebooks", "AGENTS.md"}
    for forbidden in (".", "./", "*", "specs", "docs"):
        assert forbidden not in paths
    assert not any(
        path.startswith(("specs", "docs", "/")) for path in paths
    ), f"sync.paths no debe ampliarse a directorios no aprobados: {paths}"


def test_docs_privacy_scan_has_no_secrets_or_pii():
    for path in (
        AGENTS_PATH,
        DATA_SOURCES_PATH,
        RUNBOOK_PATH,
        GOVERNANCE_PATH,
        EVIDENCE_T09,
        EVIDENCE_INDEX,
        CONVERGENCE_PATH,
    ):
        hits = _privacy_hits(_read(path))
        assert hits == [], f"posible secreto o PII en {path.name}: {hits}"

    # docs/costs.md contains arithmetic expressions (a number plus another
    # number) that the phone pattern of validate._PHONE_PATTERNS flags as a
    # false positive. The email, URL, SAS/token and identifier rules still apply.
    hits = _privacy_hits(_read(COSTS_PATH), skip_labels=("teléfono",))
    assert hits == [], f"posible secreto o PII en {COSTS_PATH.name}: {hits}"


def test_costs_record_spec_015_job_in_docs_costs_md():
    text = _read(COSTS_PATH)
    match = re.search(r"(?ms)^## .*Spec 015.*?(?=^## |\Z)", text)
    assert match is not None, "docs/costs.md no tiene la sección de la Spec 015"
    section = match.group(0)
    for token in (
        "catalog_metadata",
        "T-06",
        "T-07",
        "T-08",
        "T-09",
        "Genie Code",
        "allowance",
        "privacidad",
        "factura",
        "~0,60 €",
        "1 €",
        "0 €",
        "0,75 €/h",
        "STOPPED",
        "0 sesiones",
        "[NO VERIFICADO]",
    ):
        assert token in section, f"falta '{token}' en la sección de coste de la Spec 015"
    for path in (EVIDENCE_T06, EVIDENCE_T07, EVIDENCE_T08, EVIDENCE_T09):
        assert path.is_file() and path.stat().st_size > 0


def test_runbook_sync_paths_mention_agents_md():
    text = _read(RUNBOOK_PATH)
    match = re.search(r"(?ms)^### 9\.1 .*?(?=^### |\Z)", text)
    assert match is not None, "docs/RUNBOOK.md no tiene la sección 9.1"
    section = match.group(0)
    assert "databricks_notebooks" in section
    assert "AGENTS.md" in section
    assert "sync` is limited to `databricks_notebooks" not in section


def test_runbook_documents_catalog_metadata_manual_step():
    text = _read(RUNBOOK_PATH)
    match = re.search(r"(?ms)^### 9\.10 .*?(?=^### |^## |\Z)", text)
    assert match is not None, "docs/RUNBOOK.md no tiene la sección 9.10 de catalog_metadata"
    section = match.group(0)
    normalized = re.sub(r"\s+", " ", section)
    required = (
        "databricks_notebooks/catalog_metadata/metadata/",
        "catalog.json",
        "bronze.json",
        "silver.json",
        "gold.json",
        "ops.json",
        "overwritten",
        "PR",
        "validate --metadata-dir",
        "ddl --dry-run",
        "--inventory",
        "inventory_reference.json",
        "bundle validate",
        "bundle deploy",
        "bundle run catalog_metadata",
        "-t dev",
        "-t prod",
        "no schedule",
        "job cluster",
        "SQL warehouse",
        "0 changes",
        "no DDL statements",
        "catalogs get",
        "schemas get",
        "tables get",
        "tags",
        "warehouses list",
        "STOPPED",
        "docs/costs.md",
        "specs/015-Catalog-Metadata/evidence/",
        "AGENTS.md",
        "sync.paths",
        "docs/DATA_SOURCES.md",
        "docs/ai/governance.md",
        "explicit approval",
        "applies no changes",
        "RF-8",
    )
    missing = [token for token in required if token not in normalized]
    assert not missing, f"faltan conceptos en RUNBOOK §9.10: {missing}"
    assert "executes no statements" not in normalized
    sentences = re.split(r"(?<=[.!?])\s+", normalized)
    idempotency_sentences = [
        sentence for sentence in sentences if re.search(r"(?i)idempoten", sentence)
    ]
    assert idempotency_sentences, "RUNBOOK §9.10 debe documentar la idempotencia"
    assert any(
        "0 changes" in sentence
        and ("bundle run" in sentence or "--inventory" in sentence)
        for sentence in idempotency_sentences
    ), "la idempotencia/0 changes debe ligarse a bundle run o a --inventory vivo"
    for sentence in sentences:
        if "ddl --dry-run" in sentence and "0 changes" in sentence:
            assert "--inventory" in sentence, (
                "RUNBOOK §9.10 no debe atribuir 0 changes al ddl --dry-run offline por defecto"
            )
            assert "live" in sentence.lower() or "inventory" in sentence.lower()


def test_data_sources_md_coherent_with_catalog_metadata():
    text = _read(DATA_SOURCES_PATH)
    normalized = re.sub(r"\s+", " ", text)
    required = (
        "databricks_notebooks/catalog_metadata/metadata/",
        "catalog.json",
        "bronze.json",
        "silver.json",
        "gold.json",
        "ops.json",
        "catalog_metadata",
        "docs/RUNBOOK.md",
        "docs/ai/governance.md",
        "silver.ai_description_extraction",
        "silver.ai_offer_extraction",
        "ops.ai_extraction_versions",
        "ops.ai_extraction_runs",
        "ops.ai_review",
        "fact_offer_skills_ai",
        "fact_offer_languages",
        "fact_offer_certifications",
        "fact_offer_benefits",
        "v_fact_offer_skills_all",
        "v_ai_review_sample",
        "gold/pbi_export",
        "50 columns",
        "19 `ai_*`",
        "description_clean",
        "6 Parquet",
        "meta.json",
        "web export",
        "excludes",
    )
    missing = [token for token in required if token not in normalized]
    assert not missing, f"faltan conceptos en docs/DATA_SOURCES.md: {missing}"
    # Declared tables include environment exceptions (for example, ops.ai_review
    # is declared for dev); wildcard placeholders such as silver.offers_<source>
    # are not literal table names and are skipped by the lookahead.
    expected_by_schema = {
        "gold": {
            "fact_offers",
            "fact_offer_skills",
            "fact_offer_skills_ai",
            "fact_offer_languages",
            "fact_offer_certifications",
            "fact_offer_benefits",
            "v_fact_offer_skills_all",
            "v_ai_review_sample",
            "dim_currency",
            "dim_skill_list",
            "dim_calendar",
            "companies_complete_catalog",
        },
        "silver": {"ai_description_extraction", "ai_offer_extraction"},
        "ops": {"ai_extraction_versions", "ai_extraction_runs", "ai_review"},
    }
    for schema_name, filename in (
        ("gold", "gold.json"),
        ("silver", "silver.json"),
        ("ops", "ops.json"),
    ):
        schema_path = METADATA_DIR / filename
        declared = set(json.loads(_read(schema_path)).get("tables", {}).keys())
        mentioned = {
            table
            for table in re.findall(
                rf"\b{schema_name}\.([a-z_][a-z0-9_]*)(?![A-Za-z0-9_<])",
                text,
            )
            if table != "json"
        }
        assert mentioned, f"docs/DATA_SOURCES.md no menciona tablas {schema_name}.*"
        unknown = sorted(mentioned - declared)
        assert not unknown, (
            f"docs/DATA_SOURCES.md menciona tablas {schema_name} inexistentes en "
            f"{filename}: {unknown}"
        )
        assert expected_by_schema[schema_name] <= mentioned
    for comment in _metadata_comments():
        assert comment not in text, "docs/DATA_SOURCES.md duplica un comentario de la metadata"


def test_docs_evidence_and_closure_links_exist():
    for path in (
        EVIDENCE_T08,
        EVIDENCE_T09,
        EVIDENCE_INDEX,
        CONVERGENCE_PATH,
        RUNBOOK_PATH,
        DATA_SOURCES_PATH,
        COSTS_PATH,
    ):
        assert path.is_file() and path.stat().st_size > 0
    index = _read(EVIDENCE_INDEX)
    assert re.search(r"^\|\s*2026-12-17\s*\|\s*T-08\s*\|", index, re.MULTILINE)
    assert re.search(r"^\|\s*2026-12-17\s*\|\s*T-09\s*\|", index, re.MULTILINE)
    assert "evidence/t08-genie-instructions.md" in index
    assert "evidence/t09-close.md" in index
    close = _read(EVIDENCE_T09)
    for reference in (
        "t06-dev-run.md",
        "t07-prod-run.md",
        "t08-genie-instructions.md",
        "t09-close.md",
        "docs/RUNBOOK.md",
        "docs/DATA_SOURCES.md",
        "docs/costs.md",
        "convergence.md",
    ):
        assert reference in close, f"falta la referencia '{reference}' en t09-close.md"
    for evidence_name in (
        "t06-dev-run.md",
        "t07-prod-run.md",
        "t08-genie-instructions.md",
        "t09-close.md",
    ):
        assert (EVIDENCE_T09.parent / evidence_name).is_file()
    result = validate.check_convergence(CONVERGENCE_PATH, require_green=True)
    assert result["ok"] is True
    assert result["rows"] == 13
    assert result["missing"] == []
    assert result["invalid"] == []
    assert set(result["by_status"]) <= set(validate.GREEN_STATES)
