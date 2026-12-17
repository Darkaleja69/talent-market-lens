"""Offline documentation tests for spec 015 (T-08).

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
    for path in (AGENTS_PATH, DATA_SOURCES_PATH, RUNBOOK_PATH, GOVERNANCE_PATH):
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
        "0,75 €/h",
        "STOPPED",
        "0 sesiones",
        "[NO VERIFICADO]",
        "€",
    ):
        assert token in section, f"falta '{token}' en la sección de coste de la Spec 015"
    for path in (EVIDENCE_T06, EVIDENCE_T07):
        assert path.is_file() and path.stat().st_size > 0


def test_runbook_sync_paths_mention_agents_md():
    text = _read(RUNBOOK_PATH)
    match = re.search(r"(?ms)^### 9\.1 .*?(?=^### |\Z)", text)
    assert match is not None, "docs/RUNBOOK.md no tiene la sección 9.1"
    section = match.group(0)
    assert "databricks_notebooks" in section
    assert "AGENTS.md" in section
    assert "sync` is limited to `databricks_notebooks" not in section
