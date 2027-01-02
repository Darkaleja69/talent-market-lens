"""Offline tests for the public recommender site, workflow contract and golden parity (spec 017, T-11).

Standard library + pytest only. No Spark, no network, no SQL warehouse, no
Databricks CLI. Every test name includes one of the official lowercase ``-k``
keywords: golden, parity, workflow, privacy or pdf.
"""
from __future__ import annotations

import ast
import base64
import copy
import hashlib
import importlib.util
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from cv_recommender import (  # noqa: E402
    contract,
    extract,
    public_artifact_check,
    ranking,
    report,
    retrieval,
    schema,
    taxonomy,
)

REPO_ROOT = Path(__file__).resolve().parents[2]
NOTEBOOKS_DIR = REPO_ROOT / "databricks_notebooks"
PACKAGE_DIR = NOTEBOOKS_DIR / "cv_recommender"
CONFIG_DIR = PACKAGE_DIR / "config"
FIXTURES_DIR = PACKAGE_DIR / "fixtures"
BANK_DIR = FIXTURES_DIR / "synthetic_cvs"
BANK_V2_DIR = FIXTURES_DIR / "synthetic_cvs_v2"
BANK_V2_CVS_PATH = BANK_V2_DIR / "cvs.jsonl"
BANK_V2_MANIFEST_PATH = BANK_V2_DIR / "manifest.json"
PDF_DIR = BANK_DIR / "pdf"
ARTIFACT_PATH = BANK_DIR / "artifact_fixture.json"
APPLY_URLS_PATH = BANK_DIR / "apply_urls_fixture.json"
SITE_GOLDEN_DIR = FIXTURES_DIR / "site_golden"
GOLDEN_PATH = SITE_GOLDEN_DIR / "golden.json"
GOLDEN_GENERATOR_PATH = SITE_GOLDEN_DIR / "generate_golden.py"
PII_SAMPLE_PATH = SITE_GOLDEN_DIR / "pii_sample.txt"
PRESENTATION_B64_PATH = SITE_GOLDEN_DIR / "fact_offers_fixture.parquet.b64"
VALIDATOR_PATH = PACKAGE_DIR / "public_artifact_check.py"
WORKFLOW_PATH = REPO_ROOT / ".github" / "workflows" / "dashboard.yml"
SITE_DIR = REPO_ROOT / "docs" / "recommender"
JS_TEST_PATH = SITE_DIR / "tests" / "engine.test.mjs"
DASHBOARD_README = REPO_ROOT / "docs" / "dashboard" / "README.md"
SITE_README = SITE_DIR / "README.md"

PDF_MATRIX = [
    ("cv-ae-en-single-column.pdf", "cv-ae-en.txt"),
    ("cv-ml-es-two-columns.pdf", "cv-ml-es.txt"),
    ("cv-de-en-sidebar-timeline.pdf", "cv-de-en.txt"),
    ("cv-ds-ch-table.pdf", "cv-ds-ch.txt"),
    ("cv-da-es-multipage-header-footer.pdf", "cv-da-es.txt"),
    ("cv-de-es-hyphenation.pdf", "cv-de-es.txt"),
    ("cv-no-signal-en-single-column.pdf", "cv-no-signal-en.txt"),
]

CODE_FILES = (
    "index.html",
    "styles.css",
    "app.js",
    "data.js",
    "text.js",
    "engine.js",
    "engine_config.js",
    "parquet.js",
    "pdf_text.js",
)
VENDOR_FILES = {
    "pdf.min.mjs": ("522ad2c83bc8a0010e7f0cc60d0892b77c8d2bf2c9702dc12288311d94270f42", 537769),
    "pdf.worker.min.mjs": ("b4c8353ded0d88d2e2009574a29eb4e0c3ff7e942ecdf51ef5f71566a9667f31", 1327591),
    "LICENSE": ("0d542e0c8804e39aa7f37eb00da5a762149dc682d7829451287e11b938e94594", 10174),
}


def _load_json(path):
    return contract.loads_strict(Path(path).read_text(encoding="utf-8"))


def _artifact():
    return _load_json(ARTIFACT_PATH)


def _golden():
    return _load_json(GOLDEN_PATH)


def _golden_generator():
    spec = importlib.util.spec_from_file_location(
        "cv_site_golden_generator", GOLDEN_GENERATOR_PATH
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _artifact_bytes_with_changed(payload: dict) -> bytes:
    candidate = copy.deepcopy(payload)
    candidate["content_sha256"] = contract.content_hash(candidate)
    return json.dumps(candidate, ensure_ascii=False).encode("utf-8")


def _run_validator_cli(*args, timeout=60):
    env = dict(__import__("os").environ)
    env["PYTHONUTF8"] = "1"
    env["PYTHONIOENCODING"] = "utf-8"
    return subprocess.run(
        [sys.executable, str(VALIDATOR_PATH), *[str(item) for item in args]],
        cwd=str(REPO_ROOT),
        env=env,
        capture_output=True,
        timeout=timeout,
    )


def _top_level_imports(tree):
    imports = set()
    for node in tree.body:
        if isinstance(node, ast.Import):
            imports.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            imports.add(node.module.split(".")[0])
    return imports


def _nested_imports(tree):
    imports = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            for child in ast.walk(node):
                if isinstance(child, ast.Import):
                    imports.update(alias.name.split(".")[0] for alias in child.names)
                elif isinstance(child, ast.ImportFrom) and child.module:
                    imports.add(child.module.split(".")[0])
    return imports


# --- Workflow ---------------------------------------------------------------
def test_workflow_downloads_and_validates_recommender_before_deploy():
    workflow = WORKFLOW_PATH.read_text(encoding="utf-8")
    match = re.search(r"^\s*EXPORT_FILES:\s*(.+)$", workflow, re.MULTILINE)
    assert match is not None
    files = match.group(1).split()
    assert files == [
        "fact_offers.parquet",
        "fact_offer_skills.parquet",
        "dim_skill_list.parquet",
        "dim_calendar.parquet",
        "meta.json",
        "recommender.json",
    ]
    assert "test -f _site/recommender/index.html" in workflow
    assert "public_artifact_check.py" in workflow
    assert '"_site/data/recommender.json"' in workflow
    assert "set -euo pipefail" in workflow
    assert "continue-on-error" not in workflow
    # Existing meta.json validation and download logic stay intact.
    assert "MAX_AGE_DAYS = 8" in workflow
    assert 'with open("_site/data/meta.json", encoding="utf-8") as handle:' in workflow
    assert "for file in \"${files[@]}\"; do" in workflow
    # Validation runs before packaging and before the deploy job.
    index_validation = workflow.index(
        'python3 databricks_notebooks/cv_recommender/public_artifact_check.py "_site/data/recommender.json"'
    )
    index_configure = workflow.index("uses: actions/configure-pages@v5")
    index_upload = workflow.index("uses: actions/upload-pages-artifact@v3")
    index_deploy = workflow.index("\n  deploy:\n")
    assert index_validation < index_configure < index_upload < index_deploy
    deploy_block = workflow[index_deploy:]
    assert "needs: build" in deploy_block
    # The validation step itself is fail-fast (no masking, no || true).
    validation_step = workflow[workflow.index("Validar el export descargado"):workflow.index("Configurar Pages")]
    assert "public_artifact_check.py" in validation_step
    assert "|| true" not in validation_step
    assert "set -euo pipefail" in validation_step
    # README documents the new artifact contract.
    readme = DASHBOARD_README.read_text(encoding="utf-8")
    for token in ("recommender.json", "2 MiB", "content_sha256", "8 days", "public_artifact_check.py"):
        assert token in readme, token


def test_workflow_site_assembly_excludes_recommender_tests_from_pages():
    workflow = WORKFLOW_PATH.read_text(encoding="utf-8")
    start = workflow.index("- name: Ensamblar _site/ (docs/ + data/)")
    end = workflow.index("- name: Descargar el export (curl + WEB_EXPORT_SAS)")
    assemble = workflow[start:end]
    assert "cp -R docs/. _site/" in assemble
    assert "rm -rf _site/recommender/tests" in assemble
    assert assemble.index("cp -R docs/. _site/") < assemble.index("rm -rf _site/recommender/tests")
    assert "continue-on-error" not in assemble
    assert workflow.index("rm -rf _site/recommender/tests") < workflow.index(
        "uses: actions/upload-pages-artifact@v3"
    )
    assert JS_TEST_PATH.is_file(), "el test JS debe seguir versionado en el repo"
    readme = SITE_README.read_text(encoding="utf-8")
    assert "rm -rf _site/recommender/tests" in readme
    assert "no se publica en GitHub Pages" in readme or "no se publican en Pages" in readme


def test_workflow_gitattributes_protect_hashed_fixtures_eol():
    attributes_path = REPO_ROOT / ".gitattributes"
    assert attributes_path.is_file()
    lines = attributes_path.read_text(encoding="utf-8").splitlines()
    rules = {}
    for line in lines:
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        parts = stripped.split()
        rules[parts[0]] = set(parts[1:])
    required_rules = (
        "docs/recommender/vendor/pdfjs/*",
        "databricks_notebooks/cv_recommender/fixtures/site_golden/*",
        "databricks_notebooks/cv_recommender/fixtures/synthetic_cvs/*.txt",
        "databricks_notebooks/cv_recommender/fixtures/synthetic_cvs/*.json",
    )
    for pattern in required_rules:
        assert pattern in rules, f"falta la regla {pattern} en .gitattributes"
        assert "-text" in rules[pattern], f"{pattern} debe declarar -text"
    assert "binary" in rules.get("*.pdf", set())
    for pattern, attrs in rules.items():
        if pattern != "*.pdf":
            assert "binary" not in attrs and "-diff" not in attrs, pattern
    assert any(line.strip().startswith("#") for line in lines)

    text_paths = [
        "docs/recommender/vendor/pdfjs/pdf.min.mjs",
        "docs/recommender/vendor/pdfjs/pdf.worker.min.mjs",
        "docs/recommender/vendor/pdfjs/LICENSE",
        "docs/recommender/vendor/pdfjs/README.md",
        "databricks_notebooks/cv_recommender/fixtures/site_golden/golden.json",
        "databricks_notebooks/cv_recommender/fixtures/site_golden/fact_offers_fixture.parquet.b64",
        "databricks_notebooks/cv_recommender/fixtures/site_golden/pii_sample.txt",
        "databricks_notebooks/cv_recommender/fixtures/site_golden/generate_golden.py",
        "databricks_notebooks/cv_recommender/fixtures/synthetic_cvs/artifact_fixture.json",
        "databricks_notebooks/cv_recommender/fixtures/synthetic_cvs/apply_urls_fixture.json",
        "databricks_notebooks/cv_recommender/fixtures/synthetic_cvs/manifest.json",
    ]
    for path in sorted(BANK_DIR.glob("*.txt")):
        text_paths.append(path.relative_to(REPO_ROOT).as_posix())
    attr_paths = text_paths + [
        "databricks_notebooks/cv_recommender/fixtures/synthetic_cvs/pdf/cv-ae-en-single-column.pdf"
    ]
    for relative in text_paths:
        path = REPO_ROOT / relative
        assert path.is_file(), relative
        data = path.read_bytes()
        assert b"\r" not in data, f"EOL CR inesperado en fixture hasheado: {relative}"
    for relative in attr_paths:
        assert (REPO_ROOT / relative).is_file(), relative

    git = shutil.which("git")
    if git and (REPO_ROOT / ".git").exists():
        completed = subprocess.run(
            [git, "check-attr", "text", "--", *attr_paths],
            cwd=str(REPO_ROOT),
            capture_output=True,
            timeout=30,
        )
        assert completed.returncode == 0, completed.stderr
        output_lines = [
            line for line in completed.stdout.decode("utf-8", errors="replace").splitlines()
            if line.strip()
        ]
        assert len(output_lines) == len(attr_paths), output_lines
        for line in output_lines:
            assert line.endswith(": unset"), f"sin -text en .gitattributes: {line}"


def test_workflow_public_artifact_checker_invalid_today_returns_rc2():
    for bad_today in ("2026-99-99", "20261220", "not-a-date", "2026-02-30"):
        completed = _run_validator_cli(ARTIFACT_PATH, "--today", bad_today)
        assert completed.returncode == 2, (bad_today, completed.stderr)
        assert completed.stdout == b""
        err = completed.stderr.decode("utf-8")
        assert "Validación imposible" in err
        assert "YYYY-MM-DD" in err
        assert "month must be" not in err.lower()
        assert bad_today not in err
    direct = public_artifact_check.validate_public_artifact(
        ARTIFACT_PATH.read_bytes(), today="2026-99-99"
    )
    assert direct == ["fecha de referencia inválida: usa el formato YYYY-MM-DD"]
    assert all("month must be" not in item.lower() for item in direct)


def test_workflow_public_artifact_checker_cli_exit_codes(tmp_path):
    valid = _run_validator_cli(ARTIFACT_PATH, "--today", "2026-12-24")
    assert valid.returncode == 0, valid.stderr
    assert "recommender.json válido" in valid.stdout.decode("utf-8")
    assert "v20261216-1a2b3c4d" in valid.stdout.decode("utf-8")

    stale = _run_validator_cli(ARTIFACT_PATH, "--today", "2026-12-25")
    assert stale.returncode == 1
    stale_err = stale.stderr.decode("utf-8")
    assert "caducado" in stale_err
    assert "9 días" in stale_err
    assert "se aborta sin desplegar" in stale_err

    broken = tmp_path / "broken.json"
    broken.write_text("{not json", encoding="utf-8")
    broken_result = _run_validator_cli(broken, "--today", "2026-12-20")
    assert broken_result.returncode == 1
    assert "JSON válido" in broken_result.stderr.decode("utf-8")

    missing = _run_validator_cli(tmp_path / "missing.json")
    assert missing.returncode == 2
    assert "Validación imposible" in missing.stderr.decode("utf-8")


def test_workflow_public_artifact_checker_is_stdlib_offline():
    source = VALIDATOR_PATH.read_text(encoding="utf-8")
    tree = ast.parse(source)
    allowed = {"__future__", "argparse", "datetime", "re", "sys", "pathlib", "cv_recommender"}
    forbidden = {
        "socket",
        "urllib",
        "http",
        "requests",
        "httpx",
        "aiohttp",
        "subprocess",
        "mlflow",
        "pyspark",
        "numpy",
    }
    top = _top_level_imports(tree)
    assert top <= allowed, top - allowed
    assert top.isdisjoint(forbidden)
    assert _nested_imports(tree).isdisjoint(forbidden)


# --- Public artifact checker ------------------------------------------------
def test_golden_public_artifact_checker_accepts_fixture_artifact():
    raw = ARTIFACT_PATH.read_bytes()
    assert public_artifact_check.validate_public_artifact(
        raw, today="2026-12-20"
    ) == []
    assert public_artifact_check.validate_public_artifact(
        raw, today="2026-12-16"
    ) == []
    # Freshness boundary: 8 days is accepted, 9 days is stale.
    assert public_artifact_check.validate_public_artifact(
        raw, today="2026-12-24"
    ) == []
    stale = public_artifact_check.validate_public_artifact(raw, today="2026-12-25")
    assert any("caducado" in item and "9 días" in item for item in stale), stale
    future = public_artifact_check.validate_public_artifact(raw, today="2026-12-15")
    assert any("posterior" in item for item in future), future
    assert public_artifact_check.check_artifact_file(
        ARTIFACT_PATH, today="2026-12-20"
    ) == []


def test_golden_public_artifact_checker_rejects_stale_tampered_oversized_broken_and_versions():
    raw = ARTIFACT_PATH.read_bytes()
    artifact = _artifact()

    tampered = copy.deepcopy(artifact)
    tampered["gate_status"] = "promoted"
    errors = public_artifact_check.validate_public_artifact(
        json.dumps(tampered, ensure_ascii=False).encode("utf-8"), today="2026-12-20"
    )
    assert any("content_sha256" in item for item in errors), errors

    modified_hash = copy.deepcopy(artifact)
    modified_hash["content_sha256"] = "0" * 64
    errors = public_artifact_check.validate_public_artifact(
        json.dumps(modified_hash, ensure_ascii=False).encode("utf-8"),
        today="2026-12-20",
    )
    assert any("content_sha256" in item for item in errors), errors

    oversized = raw + b" " * (2_097_153 - len(raw) + 1)
    assert len(oversized) > 2_097_152
    errors = public_artifact_check.validate_public_artifact(
        oversized, today="2026-12-20"
    )
    assert any("tamaño" in item and "2097152" in item for item in errors), errors

    assert public_artifact_check.validate_public_artifact(
        b"", today="2026-12-20"
    ) == ["recommender.json está vacío"]
    broken = public_artifact_check.validate_public_artifact(
        b"{not json", today="2026-12-20"
    )
    assert broken == ["recommender.json no es un JSON válido"]
    array = public_artifact_check.validate_public_artifact(
        b"[]", today="2026-12-20"
    )
    assert array == ["recommender.json: debe ser un objeto JSON"]
    bad_utf8 = public_artifact_check.validate_public_artifact(
        b"\xff\xfe{}", today="2026-12-20"
    )
    assert bad_utf8 == ["recommender.json no está en UTF-8 válido"]

    bad_schema = copy.deepcopy(artifact)
    bad_schema["schema_version"] = 2
    errors = public_artifact_check.validate_public_artifact(
        _artifact_bytes_with_changed(bad_schema), today="2026-12-20"
    )
    assert any("schema_version" in item for item in errors), errors

    bad_model_version = copy.deepcopy(artifact)
    bad_model_version["model_version"] = "20261216-deadbeef"
    errors = public_artifact_check.validate_public_artifact(
        _artifact_bytes_with_changed(bad_model_version), today="2026-12-20"
    )
    assert any("model_version" in item for item in errors), errors

    missing_key = copy.deepcopy(artifact)
    del missing_key["gate_metrics"]
    errors = public_artifact_check.validate_public_artifact(
        _artifact_bytes_with_changed(missing_key), today="2026-12-20"
    )
    assert any("gate_metrics" in item and "obligatoria" in item for item in errors), errors


def test_privacy_public_artifact_checker_rejects_forbidden_keys_without_echo():
    artifact = _artifact()
    with_secret = copy.deepcopy(artifact)
    with_secret["description_clean"] = "SECRET-SYNTHETIC-VALUE-123"
    raw = json.dumps(with_secret, ensure_ascii=False).encode("utf-8")
    errors = public_artifact_check.validate_public_artifact(raw, today="2026-12-20")
    joined = " ".join(errors)
    assert "description_clean" in joined
    assert "clave no permitida" in joined or "denylist" in joined
    assert "SECRET-SYNTHETIC-VALUE-123" not in joined

    nested = copy.deepcopy(artifact)
    nested["model"]["offer_index"][0]["title"] = "Synthetic forbidden title"
    raw = json.dumps(nested, ensure_ascii=False).encode("utf-8")
    errors = public_artifact_check.validate_public_artifact(raw, today="2026-12-20")
    joined = " ".join(errors)
    assert "title" in joined
    assert "clave no permitida" in joined or "denylist" in joined
    assert "Synthetic forbidden title" not in joined

    forbidden_value = copy.deepcopy(artifact)
    # Valid artifact rebuilt with a forbidden internal marker in a model vocab
    # value must be rejected by the contract value patterns (without echoing
    # the offending value).
    forbidden_value["model"]["role_vocab"] = list(forbidden_value["model"]["role_vocab"])
    forbidden_value["model"]["role_vocab"][0] = "description_clean"
    raw = json.dumps(forbidden_value, ensure_ascii=False).encode("utf-8")
    errors = public_artifact_check.validate_public_artifact(raw, today="2026-12-20")
    joined = " ".join(errors)
    assert "patrón prohibido" in joined, errors
    assert "model.role_vocab[0]" in joined
    assert "Synthetic forbidden title" not in joined


# --- Golden fixtures --------------------------------------------------------
def _v2_configs():
    return (
        retrieval.load_retrieval_config(CONFIG_DIR, "retrieval_v2"),
        ranking.load_rerank_config(CONFIG_DIR, "rerank_v2"),
    )


def _v1_configs():
    return (
        retrieval.load_retrieval_config(CONFIG_DIR, "retrieval_v1"),
        ranking.load_rerank_config(CONFIG_DIR, "rerank_v1"),
    )


def _bank_v2_text(case_id):
    suffix = f'"id":"{case_id}"}}'
    lines = BANK_V2_CVS_PATH.read_text(encoding="utf-8").splitlines()
    matches = [line for line in lines if line.endswith(suffix)]
    assert len(matches) == 1, case_id
    return contract.loads_strict(matches[0])["content"]


def test_golden_generator_is_reproducible_and_matches_core():
    committed = GOLDEN_PATH.read_bytes()
    generator = _golden_generator()
    payload = generator.build_golden()
    assert generator.golden_bytes(payload) == committed
    assert payload["golden_version"] == "site_golden_v2"
    assert payload["counts"] == {
        "cases": 19,
        "pdf_cases": 7,
        "pii_cases": 1,
        "scenario_cases": 8,
        "bank_v2_cases": 13,
        "v1_compat_cases": 2,
    }
    assert payload["artifact"]["sha256"] == _sha256(ARTIFACT_PATH.read_bytes())
    assert payload["artifact"]["ranking_version"] == "ranking_v2"
    assert payload["config_selection"] == {
        "artifact_ranking_version": "ranking_v2",
        "retrieval_version": "retrieval_v2",
        "rerank_version": "rerank_v2",
        "salary_version": "salary_v1",
    }
    assert payload["apply_urls"]["sha256"] == _sha256(APPLY_URLS_PATH.read_bytes())
    assert payload["presentation_fixture"]["sha256"] == _sha256(
        PRESENTATION_B64_PATH.read_bytes()
    )
    retrieval_v2, rerank_v2 = _v2_configs()
    # Spot-check one text case against a direct core call with explicit v2 configs.
    entry = next(item for item in payload["cases"] if item["source"].endswith("cv-ae-en.txt"))
    text = (BANK_DIR / "cv-ae-en.txt").read_text(encoding="utf-8")
    extraction = extract.extract_cv(
        extract.redact_pii(text), taxonomy.load_taxonomy(taxonomy_version="v1")
    )
    expected_report = report.build_report(
        _artifact(),
        extraction.to_cv_query(),
        backend="pure",
        apply_urls=_load_json(APPLY_URLS_PATH),
        retrieval_config=retrieval_v2,
        rerank_config=rerank_v2,
    )
    assert entry["extraction"] == extraction.to_dict()
    assert entry["report"] == expected_report
    assert entry["report"]["ranking_version"] == "ranking_v2"
    assert entry["report"]["retrieval_version"] == "retrieval_v2"
    assert entry["report"]["rerank_version"] == "rerank_v2"
    # Scenario spot-check: rrf + non-default top_k built directly with the core.
    scenario = next(
        item for item in payload["scenario_cases"] if item["id"] == "scenario:rrf_top3"
    )
    query = extraction.to_cv_query()
    rebuilt = report.build_report(
        _artifact(),
        query,
        top_k=scenario["options"]["top_k"],
        retrieval_config=scenario["options"]["retrieval_config"],
        rerank_config=rerank_v2,
        apply_urls=_load_json(APPLY_URLS_PATH),
        backend="pure",
    )
    assert scenario["report"] == rebuilt
    # Bank v2 sample spot-check and v1 rollback spot-check.
    bank_entry = next(
        item for item in payload["bank_v2_cases"] if item["case_id"] == "cv2-0001"
    )
    bank_text = _bank_v2_text("cv2-0001")
    bank_extraction = extract.extract_cv(
        extract.redact_pii(bank_text), taxonomy.load_taxonomy(taxonomy_version="v1")
    )
    bank_report = report.build_report(
        _artifact(),
        bank_extraction.to_cv_query(),
        backend="pure",
        apply_urls=_load_json(APPLY_URLS_PATH),
        retrieval_config=retrieval_v2,
        rerank_config=rerank_v2,
    )
    assert bank_entry["text_sha256"] == _sha256(bank_text.encode("utf-8"))
    assert bank_entry["report"] == bank_report
    v1_retrieval, v1_rerank = _v1_configs()
    v1_entry = next(
        item
        for item in payload["v1_compat_cases"]
        if item["source"].endswith("cv-ae-en.txt")
    )
    compat_artifact = copy.deepcopy(_artifact())
    compat_artifact["ranking_version"] = "ranking_v1"
    compat_artifact["model"]["ranking_weights"]["version"] = "ranking_v1"
    compat_artifact["content_sha256"] = contract.content_hash(compat_artifact)
    compat_report = report.build_report(
        compat_artifact,
        extraction.to_cv_query(),
        backend="pure",
        apply_urls=_load_json(APPLY_URLS_PATH),
        retrieval_config=v1_retrieval,
        rerank_config=v1_rerank,
    )
    assert v1_entry["report"] == compat_report
    assert v1_entry["report"]["ranking_version"] == "ranking_v1"
    assert v1_entry["report"]["retrieval_version"] == "retrieval_v1"
    assert v1_entry["report"]["rerank_version"] == "rerank_v1"


def test_golden_scenarios_cover_preferences_filters_rrf_and_topk():
    golden = _golden()
    scenarios = golden["scenario_cases"]
    assert len(scenarios) == 8
    by_id = {item["id"]: item for item in scenarios}
    expected_ids = {
        "scenario:preferences_location_seniority",
        "scenario:preferences_min_salary",
        "scenario:filters_all",
        "scenario:preferences_filters_override",
        "scenario:filters_abstention",
        "scenario:rrf_top3",
        "scenario:rrf_v2_top3",
        "scenario:top_k_8",
    }
    assert expected_ids == set(by_id)
    preference_keys = set()
    filter_keys = set()
    for entry in scenarios:
        assert entry["kind"] == "scenario"
        assert set(entry["options"]) == {
            "preferences",
            "filters",
            "top_k",
            "retrieval_config",
        }
        assert (FIXTURES_DIR / entry["source"]).is_file()
        assert entry["text_sha256"] == _sha256(
            (FIXTURES_DIR / entry["source"]).read_bytes()
        )
        assert entry["report"]["model_version"] == "v20261216-1a2b3c4d"
        assert entry["report"]["data_date"] == "2026-12-16"
        assert entry["report_normalized"]["abstained"] == entry["report"]["abstained"]
        for record in entry["report"]["recommendations"]:
            assert schema.validate_recommendation(record) == []
        options = entry["options"]
        if options["preferences"] is not None:
            preference_keys.update(options["preferences"])
        if options["filters"] is not None:
            filter_keys.update(options["filters"])
        if options["top_k"] is not None:
            assert entry["report"]["top_k"] == options["top_k"]
    expected_keys = {"country", "work_mode", "seniority", "min_salary_eur"}
    assert preference_keys == expected_keys
    assert filter_keys == expected_keys
    assert by_id["scenario:rrf_top3"]["options"]["retrieval_config"]["fusion_method"] == "rrf"
    assert by_id["scenario:rrf_top3"]["options"]["retrieval_config"]["retrieval_version"] == "retrieval_v1"
    assert by_id["scenario:rrf_v2_top3"]["options"]["retrieval_config"]["fusion_method"] == "rrf"
    assert by_id["scenario:rrf_v2_top3"]["options"]["retrieval_config"]["retrieval_version"] == "retrieval_v2"
    assert by_id["scenario:rrf_top3"]["options"]["top_k"] == 3
    assert by_id["scenario:rrf_v2_top3"]["options"]["top_k"] == 3
    assert by_id["scenario:top_k_8"]["options"]["top_k"] == 8
    assert by_id["scenario:filters_abstention"]["report"]["abstained"] is True
    assert by_id["scenario:filters_abstention"]["report"]["reason"] == "no_candidates"
    assert by_id["scenario:preferences_filters_override"]["report"]["abstained"] is False
    for entry in scenarios:
        report_payload = entry["report"]
        assert report_payload["ranking_version"] == "ranking_v2"
        assert report_payload["rerank_version"] == "rerank_v2"
        expected_retrieval = (
            entry["options"]["retrieval_config"]["retrieval_version"]
            if entry["options"]["retrieval_config"] is not None
            else "retrieval_v2"
        )
        assert report_payload["retrieval_version"] == expected_retrieval
        for record in report_payload["recommendations"]:
            assert record["score_breakdown"]["version"] == "rerank_v2"


def test_golden_fixtures_cover_txt_pdf_matrix_and_no_signal_pdf():
    golden = _golden()
    fixture_root = FIXTURES_DIR
    assert len(golden["cases"]) == 19
    assert len(golden["pdf_cases"]) == 7
    expected_matrix = {(f"synthetic_cvs/pdf/{pdf}", f"synthetic_cvs/{txt}") for pdf, txt in PDF_MATRIX}
    actual_matrix = {(item["pdf"], item["txt"]) for item in golden["pdf_matrix"]}
    assert actual_matrix == expected_matrix
    for item in golden["pdf_matrix"]:
        assert (fixture_root / item["pdf"]).is_file()
        assert (fixture_root / item["txt"]).is_file()
    for entry in golden["cases"] + golden["pdf_cases"] + [golden["pii_case"]]:
        assert entry["source"]
        assert (fixture_root / entry["source"]).is_file()
        assert entry["extraction"]["taxonomy_version"] == "v1"
        assert entry["report"]["model_version"] == "v20261216-1a2b3c4d"
        assert entry["report"]["data_date"] == "2026-12-16"
        assert entry["report"]["report_version"] == "report_v1"
        assert entry["report"]["ranking_version"] == "ranking_v2"
        assert entry["report"]["retrieval_version"] == "retrieval_v2"
        assert entry["report"]["rerank_version"] == "rerank_v2"
        assert entry["report_normalized"]["abstained"] == entry["report"]["abstained"]
    for entry in golden["pdf_cases"]:
        assert entry["equivalent_txt"]
        assert entry["pdf_sha256"] == _sha256((fixture_root / entry["source"]).read_bytes())
        if entry["source"].endswith("cv-no-signal-en-single-column.pdf"):
            assert entry["report"]["abstained"] is True
            assert entry["report"]["recommendations"] == []
    assert any(entry["report"]["abstained"] for entry in golden["cases"])


def test_golden_bank_v2_sample_and_v1_compat_cover_rollback_and_no_test_split():
    golden = _golden()
    manifest = _load_json(BANK_V2_MANIFEST_PATH)
    manifest_by_id = {case["id"]: case for case in manifest["cases"]}
    bank_cases = golden["bank_v2_cases"]
    assert len(bank_cases) == 13
    assert golden["counts"]["bank_v2_cases"] == 13
    languages, styles, seniorities, roles, kinds = set(), set(), set(), set(), set()
    for entry in bank_cases:
        assert entry["kind"] == "bank_v2"
        assert entry["split"] in ("calibration", "validation")
        assert entry["split"] != "test"
        case = manifest_by_id[entry["case_id"]]
        assert case["split"] == entry["split"]
        assert case["split"] in ("calibration", "validation")
        assert entry["source"] == f"synthetic_cvs_v2/cvs.jsonl#{entry['case_id']}"
        text = _bank_v2_text(entry["case_id"])
        assert entry["text_sha256"] == _sha256(text.encode("utf-8"))
        assert entry["redacted_sha256"] == _sha256(
            extract.redact_pii(text).encode("utf-8")
        )
        assert entry["language"] == case["language"]
        assert entry["style"] == case["style"]
        assert entry["expected_role"] == case.get("expected_role")
        assert entry["expected_seniority"] == case.get("expected_seniority")
        assert entry["expected_kind"] == case["kind"]
        report_payload = entry["report"]
        assert report_payload["ranking_version"] == "ranking_v2"
        assert report_payload["retrieval_version"] == "retrieval_v2"
        assert report_payload["rerank_version"] == "rerank_v2"
        assert report_payload["abstained"] is entry["expected_abstention"]
        for record in report_payload["recommendations"]:
            assert schema.validate_recommendation(record) == []
            assert record["score_breakdown"]["version"] == "rerank_v2"
        assert "snippet" not in json.dumps(report_payload, ensure_ascii=False)
        languages.add(entry["language"])
        styles.add(entry["style"])
        seniorities.add(entry["expected_seniority"])
        roles.add(entry["expected_role"])
        kinds.add(entry["expected_kind"])
    assert languages == {"es", "en", "bilingual"}
    assert styles == {
        "ats_compact",
        "bullets",
        "career_change",
        "long",
        "mixed",
        "negations",
        "multirole",
        "noisy",
        "prose",
        "short",
    }
    assert seniorities == {"Junior", "Mid", "Senior", "Executive", None}
    assert roles == {
        "Analytics Engineer",
        "Data (Other)",
        "Data Analyst & BI",
        "Data Engineer",
        "Data Scientist",
        "Machine Learning & AI",
        "Other",
        None,
    }
    assert kinds == {"signal", "ood", "no_signal"}
    assert any(entry["report"]["abstained"] for entry in bank_cases)
    v1_cases = golden["v1_compat_cases"]
    assert len(v1_cases) == 2
    assert golden["counts"]["v1_compat_cases"] == 2
    for entry in v1_cases:
        assert entry["kind"] == "v1_compat"
        assert entry["artifact_overrides"] == {
            "ranking_version": "ranking_v1",
            "model.ranking_weights.version": "ranking_v1",
        }
        report_payload = entry["report"]
        assert report_payload["ranking_version"] == "ranking_v1"
        assert report_payload["retrieval_version"] == "retrieval_v1"
        assert report_payload["rerank_version"] == "rerank_v1"
        for record in report_payload["recommendations"]:
            assert record["score_breakdown"]["version"] == "rerank_v1"


def test_golden_fixtures_keep_artifact_allowlist_and_no_internal_or_real_pii():
    artifact = _artifact()
    config = contract.load_config(PACKAGE_DIR)
    assert contract.validate_artifact(
        artifact, config, raw_bytes=ARTIFACT_PATH.read_bytes(), today="2026-12-20"
    ) == []
    assert len(ARTIFACT_PATH.read_bytes()) <= 2_097_152
    assert artifact["ranking_version"] == "ranking_v2"
    assert artifact["model"]["ranking_weights"]["version"] == "ranking_v2"
    expected_keys = set(contract.OFFER_INDEX_ALLOWED)
    for item in artifact["model"]["offer_index"]:
        assert set(item) <= expected_keys
        assert "title" not in item and "company_name" not in item and "job_url" not in item
    golden_text = GOLDEN_PATH.read_text(encoding="utf-8")
    assert "description_clean" not in golden_text
    assert "SYNTHETIC INTERNAL" not in golden_text
    assert "MUST NOT BE INDEXED" not in golden_text
    for raw_pii in (
        "alex.sample@example.invalid",
        "+34 600 000 000",
        "12345678Z",
        "Alex Sample",
    ):
        assert raw_pii not in golden_text
    urls = re.findall(r"https?://[^\s\"'<>]+", golden_text)
    assert urls, "los informes deben conservar el enlace sintético de aplicación"
    assert all(url.startswith("https://example.invalid/offers/") for url in urls)
    presentation = base64.b64decode(PRESENTATION_B64_PATH.read_text(encoding="utf-8"))
    assert presentation.startswith(b"PAR1")
    assert presentation.endswith(b"PAR1")
    assert b"MUST NOT BE INDEXED" not in presentation
    assert b"description_clean" not in presentation


def test_golden_js_test_contract_static_without_node():
    assert SITE_README.is_file() and SITE_README.stat().st_size > 0
    for filename in CODE_FILES:
        path = SITE_DIR / filename
        assert path.is_file() and path.stat().st_size > 0, filename
    js_test = JS_TEST_PATH.read_text(encoding="utf-8")
    for token in (
        "golden.json",
        "pdf_text.js",
        "extractPdfText",
        "parquet.js",
        "parseParquet",
        "artifact_fixture.json",
        "apply_urls_fixture.json",
        "node:test",
    ):
        assert token in js_test, token
    assert "node --test docs/recommender/tests/engine.test.mjs" in SITE_README.read_text(
        encoding="utf-8"
    )
    assert "site_golden" in SITE_README.read_text(encoding="utf-8")


def test_parity_js_engine_matches_golden_fixtures_with_node():
    node = shutil.which("node")
    if not node:
        pytest.skip(
            "Node no está disponible en este entorno; se mantienen las comprobaciones "
            "estáticas de contrato y los fixtures dorados (test_golden_js_test_contract_static_without_node)."
        )
    version_result = subprocess.run(
        [node, "--version"], capture_output=True, timeout=15
    )
    version_text = version_result.stdout.decode("utf-8", errors="replace").strip()
    version_match = re.match(r"^v(\d+)\.(\d+)", version_text)
    if not version_match:
        pytest.skip(f"versión de Node no reconocida ({version_text!r}); test JS no ejecutado.")
    node_major, node_minor = int(version_match.group(1)), int(version_match.group(2))
    if node_major < 22 or (node_major == 22 and node_minor < 13):
        pytest.skip(
            f"Node {version_text} no cumple el requisito de pdf.js 6.5.438 (>=22.13/24); "
            "se mantiene la comprobación estática de contrato."
        )
    env = dict(__import__("os").environ)
    env.pop("NODE_OPTIONS", None)
    completed = subprocess.run(
        [node, "--test", str(JS_TEST_PATH)],
        cwd=str(REPO_ROOT),
        env=env,
        capture_output=True,
        timeout=240,
    )
    stdout = completed.stdout.decode("utf-8", errors="replace")
    stderr = completed.stderr.decode("utf-8", errors="replace")
    assert completed.returncode == 0, f"node --test falló\nSTDOUT:\n{stdout}\nSTDERR:\n{stderr}"
    assert "# pass" in stdout or "pass " in stdout


# --- Privacy static scans ---------------------------------------------------
def test_privacy_site_has_no_cdn_analytics_external_scripts_or_storage():
    sources = {name: (SITE_DIR / name).read_text(encoding="utf-8") for name in CODE_FILES}
    combined = "\n".join(sources.values())
    for token in (
        "localStorage",
        "sessionStorage",
        "indexedDB",
        "document.cookie",
        "sendBeacon",
        "XMLHttpRequest",
        "WebSocket",
        "ServiceWorker",
    ):
        assert token not in combined, token
    analytics = (
        "google-analytics",
        "googletagmanager",
        "gtag(",
        "posthog",
        "plausible",
        "mixpanel",
        "segment.io",
        "sentry",
        "matomo",
        "hotjar",
        "facebook.net",
        "analytics.js",
        "amplitude",
    )
    lowered = combined.lower()
    for token in analytics:
        assert token not in lowered, token
    assert not re.search(r"https?://", combined), "referencia externa en el código de la vista"
    assert "cdn." not in lowered and "unpkg" not in lowered and "cdnjs" not in lowered
    assert "importmap" not in combined.lower()

    html = sources["index.html"]
    assert html.count("<script") == 1
    assert re.search(r'<script\s+type="module"\s+src="app\.js"></script>', html)
    assert "<iframe" not in html
    assert re.search(r'<link\s+rel="stylesheet"\s+href="styles\.css">', html)
    assert "http://" not in html and "https://" not in html

    for name, source in sources.items():
        if name.endswith(".js"):
            for match in re.finditer(r"""(?:from|import\()\s*["']([^"']+)["']""", source):
                specifier = match.group(1)
                assert specifier.startswith("./") or specifier.startswith("../"), (name, specifier)
    # app.js never performs network requests itself and never renders raw HTML.
    app = sources["app.js"]
    assert "fetch(" not in app
    assert "innerHTML" not in app
    assert "outerHTML" not in app
    assert "FormData" not in app
    assert "URLSearchParams" not in app
    assert "history.pushState" not in app
    assert "location.href" not in app
    assert "snippet" not in app
    assert "arrayBuffer" in app and "TextDecoder" in app
    assert "recommend(" in app
    assert 'import("./pdf_text.js")' in app

    # data.js only fetches the three fixed same-origin data files.
    data = sources["data.js"]
    assert data.count("fetch(") == 1
    urls = set(re.findall(r'new URL\("([^"]+)", import\.meta\.url\)', data))
    assert urls == {
        "../data/recommender.json",
        "../data/meta.json",
        "../data/fact_offers.parquet",
    }
    assert "method: \"GET\"" in data
    assert 'credentials: "omit"' in data
    assert "redirect: \"error\"" in data
    assert "searchParams" not in data
    assert "method: \"POST\"" not in data

    # Pure modules have no network/storage APIs.
    for name in ("text.js", "engine.js", "engine_config.js", "parquet.js", "pdf_text.js"):
        source = sources[name]
        for token in ("fetch(", "XMLHttpRequest", "sendBeacon", "WebSocket", "localStorage"):
            assert token not in source, (name, token)
    # Redaction happens before extraction in the public facade.
    engine = sources["engine.js"]
    facade = engine[engine.index("export function createRecommender"):]
    assert facade.index("redactPii(cvText)") < facade.index("extractCv(redacted, taxonomy)")


def test_privacy_pdfjs_is_vendored_local_with_license_and_no_cdn():
    vendor_dir = SITE_DIR / "vendor" / "pdfjs"
    for filename, (expected_hash, expected_size) in VENDOR_FILES.items():
        path = vendor_dir / filename
        assert path.is_file(), filename
        data = path.read_bytes()
        assert len(data) == expected_size, filename
        assert _sha256(data) == expected_hash, filename
    license_text = (vendor_dir / "LICENSE").read_text(encoding="utf-8")
    assert "Apache License" in license_text and "Version 2.0" in license_text
    vendor_readme = (vendor_dir / "README.md").read_text(encoding="utf-8")
    assert "6.5.438" in vendor_readme and "Apache-2.0" in vendor_readme
    assert "npm pack pdfjs-dist@6.5.438" in vendor_readme

    pdf_source = (SITE_DIR / "pdf_text.js").read_text(encoding="utf-8")
    assert 'from "./vendor/pdfjs/pdf.min.mjs"' in pdf_source
    assert 'new URL("./vendor/pdfjs/pdf.worker.min.mjs", import.meta.url)' in pdf_source
    assert "useWorkerFetch: false" in pdf_source
    assert "isEvalSupported: false" in pdf_source
    assert "disableFontFace: true" in pdf_source
    document_call = pdf_source[pdf_source.index("getDocument({"):pdf_source.index("});", pdf_source.index("getDocument({")) + 3]
    assert "data" in document_call
    assert "url:" not in document_call
    assert "http" not in document_call.lower()
    for forbidden in ("cdn.jsdelivr", "unpkg.com", "cdnjs", "googleapis"):
        assert forbidden not in pdf_source.lower()
    # Sizes and limits mirrored from the CLI v1 rules.
    assert "PDF_MAX_BYTES = 5 * 1024 * 1024" in pdf_source
    assert "PDF_MAX_PAGES = 50" in pdf_source
    assert "PAGE_NUMBER_RE" in pdf_source
    assert "stripPageFurniture" in pdf_source
    assert "HYPHEN_BREAK_RE" in pdf_source


def test_privacy_site_docs_mention_network_matrix_and_limits():
    readme = SITE_README.read_text(encoding="utf-8")
    for token in (
        "solo en el navegador",
        "pdf.js",
        "6.5.438",
        "Apache-2.0",
        "localStorage",
        "credentials",
        "node --test docs/recommender/tests/engine.test.mjs",
        "[NO VERIFICADO]",
        "NO VERIFICADO",
    ):
        assert token.lower() in readme.lower(), token
