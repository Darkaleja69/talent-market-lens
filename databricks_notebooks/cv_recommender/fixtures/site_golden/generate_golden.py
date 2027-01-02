"""Deterministic golden fixtures for the public recommender JS engine (spec 017, T-11/T-16).

Standard library + the pure ``cv_recommender`` core. The PDF matrix cases use
the approved lazy ``pypdf`` extraction (``pdf_extract``) exactly like the local
CLI; the committed ``golden.json`` is checked byte-for-byte by the offline
tests. Synthetic CVs only (no real PII).

Config selection mirrors the JS engine (``docs/recommender/engine_config.js``):
the artifact ``ranking_version`` selects the versioned config pair
(``ranking_v1`` -> retrieval_v1/rerank_v1, ``ranking_v2`` ->
retrieval_v2/rerank_v2) and the core is always invoked with those explicit
configs. A small ``v1_compat_cases`` block verifies that cloning the artifact
to ``ranking_v1`` rolls the page back to v1.

The ``bank_v2_cases`` sample is taken exclusively from the frozen synthetic
bank ``calibration``/``validation`` splits. The ``test`` split is never
selected, decoded or emitted here (only the selected JSONL lines are parsed,
identified by their exact ``id`` suffix).

Run from the repository root to regenerate::

    python databricks_notebooks/cv_recommender/fixtures/site_golden/generate_golden.py
"""
from __future__ import annotations

import copy
import hashlib
import json
import sys
from pathlib import Path

PACKAGE_DIR = Path(__file__).resolve().parents[2]
NOTEBOOKS_DIR = PACKAGE_DIR.parent
if str(NOTEBOOKS_DIR) not in sys.path:
    sys.path.insert(0, str(NOTEBOOKS_DIR))

from cv_recommender import (  # noqa: E402
    contract,
    extract,
    pdf_extract,
    ranking,
    report,
    retrieval,
    taxonomy,
)

CONFIG_DIR = PACKAGE_DIR / "config"
SITE_GOLDEN_DIR = Path(__file__).resolve().parent
FIXTURES_DIR = SITE_GOLDEN_DIR.parent
BANK_DIR = FIXTURES_DIR / "synthetic_cvs"
PDF_DIR = BANK_DIR / "pdf"
BANK_V2_DIR = FIXTURES_DIR / "synthetic_cvs_v2"
BANK_V2_MANIFEST_PATH = BANK_V2_DIR / "manifest.json"
BANK_V2_CVS_PATH = BANK_V2_DIR / "cvs.jsonl"
GOLDEN_PATH = SITE_GOLDEN_DIR / "golden.json"
PII_SAMPLE_PATH = SITE_GOLDEN_DIR / "pii_sample.txt"
PRESENTATION_FIXTURE_B64 = SITE_GOLDEN_DIR / "fact_offers_fixture.parquet.b64"
ARTIFACT_PATH = BANK_DIR / "artifact_fixture.json"
APPLY_URLS_PATH = BANK_DIR / "apply_urls_fixture.json"
MANIFEST_PATH = BANK_DIR / "manifest.json"
GOLDEN_VERSION = "site_golden_v2"

RANKING_CONFIG_VERSIONS = {
    "ranking_v1": ("retrieval_v1", "rerank_v1"),
    "ranking_v2": ("retrieval_v2", "rerank_v2"),
}
BANK_V2_ALLOWED_SPLITS = ("calibration", "validation")
# Deterministic, varied sample (languages es/en/bilingual, all 10 styles,
# seniority incl. null, all 7 roles, signal/ood/no_signal) from calibration
# and validation only. Never add ids from the reserved ``test`` split.
BANK_V2_SAMPLE_IDS = (
    "cv2-0001",
    "cv2-0003",
    "cv2-0006",
    "cv2-0007",
    "cv2-0010",
    "cv2-0014",
    "cv2-0282",
    "cv2-0287",
    "cv2-0292",
    "cv2-0295",
    "cv2-0297",
    "cv2-0299",
    "cv2-0300",
)
V1_COMPAT_SOURCES = ("synthetic_cvs/cv-ae-en.txt", "synthetic_cvs/cv-de-es.txt")

PDF_MATRIX = (
    ("cv-ae-en-single-column.pdf", "cv-ae-en.txt"),
    ("cv-ml-es-two-columns.pdf", "cv-ml-es.txt"),
    ("cv-de-en-sidebar-timeline.pdf", "cv-de-en.txt"),
    ("cv-ds-ch-table.pdf", "cv-ds-ch.txt"),
    ("cv-da-es-multipage-header-footer.pdf", "cv-da-es.txt"),
    ("cv-de-es-hyphenation.pdf", "cv-de-es.txt"),
    ("cv-no-signal-en-single-column.pdf", "cv-no-signal-en.txt"),
)

SCENARIO_IDS = (
    "preferences_location_seniority",
    "preferences_min_salary",
    "filters_all",
    "preferences_filters_override",
    "filters_abstention",
    "rrf_top3",
    "rrf_v2_top3",
    "top_k_8",
)


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _read_json(path: Path):
    return contract.loads_strict(path.read_text(encoding="utf-8"))


def _configs_for_ranking_version(ranking_version: str) -> tuple[dict, dict]:
    """Load the config pair selected by an artifact ``ranking_version``."""
    if ranking_version not in RANKING_CONFIG_VERSIONS:
        raise ValueError(f"ranking_version no soportada: {ranking_version!r}")
    retrieval_version, rerank_version = RANKING_CONFIG_VERSIONS[ranking_version]
    retrieval_cfg = retrieval.load_retrieval_config(CONFIG_DIR, retrieval_version)
    rerank_cfg = ranking.load_rerank_config(CONFIG_DIR, rerank_version)
    return retrieval_cfg, rerank_cfg


def _artifact_for_ranking_version(artifact: dict, ranking_version: str) -> dict:
    """Clone the artifact metadata for the v1 rollback compatibility block."""
    clone = copy.deepcopy(artifact)
    clone["ranking_version"] = ranking_version
    clone["model"]["ranking_weights"]["version"] = ranking_version
    clone["content_sha256"] = contract.content_hash(clone)
    return clone


def normalize_report(payload: dict) -> dict:
    """Drop CV-offset-dependent evidence so PDF (pypdf vs pdf.js) can compare."""
    return {
        "report_version": payload["report_version"],
        "model_version": payload["model_version"],
        "data_date": payload["data_date"],
        "ranking_version": payload.get("ranking_version"),
        "retrieval_version": payload["retrieval_version"],
        "rerank_version": payload["rerank_version"],
        "salary_version": payload["salary_version"],
        "top_k": payload["top_k"],
        "abstained": payload["abstained"],
        "reason": payload["reason"],
        "recommendations": [
            {
                "rank": item["rank"],
                "job_id": item["job_id"],
                "score": item["score"],
                "score_breakdown": item["score_breakdown"],
                "matched_skills": [
                    {"skill": entry["skill"], "offer_field": entry["offer_field"]}
                    for entry in item["matched_skills"]
                ],
                "missing_skills": item["missing_skills"],
                "salary_range": item["salary_range"],
                "apply_url": item["apply_url"],
                "model_version": item["model_version"],
                "data_date": item["data_date"],
            }
            for item in payload["recommendations"]
        ],
        "skill_names": sorted({span["skill"] for span in payload["skill_spans"]}),
    }


def normalize_extraction(payload: dict) -> dict:
    """Offset/snippet-independent extraction view for PDF text parity."""
    return {
        "language": payload["language"],
        "skills": sorted(item["skill"] for item in payload["skills"]),
        "unknown_rate": payload["unknown_rate"],
    }


def _case_payload(
    cv_text: str,
    artifact: dict,
    apply_urls: dict,
    tax,
    retrieval_config: dict,
    rerank_config: dict,
) -> dict:
    redacted = extract.redact_pii(cv_text)
    extraction = extract.extract_cv(redacted, tax)
    payload = report.build_report(
        artifact,
        extraction.to_cv_query(),
        backend="pure",
        apply_urls=apply_urls,
        retrieval_config=retrieval_config,
        rerank_config=rerank_config,
    )
    return {
        "redacted_sha256": _sha256(redacted.encode("utf-8")),
        "extraction": extraction.to_dict(),
        "extraction_normalized": normalize_extraction(extraction.to_dict()),
        "report": payload,
        "report_normalized": normalize_report(payload),
    }


def _scenario_specs() -> list[dict]:
    retrieval_base = _read_json(CONFIG_DIR / "retrieval_v1.json")
    retrieval_rrf = copy.deepcopy(retrieval_base)
    retrieval_rrf["fusion_method"] = "rrf"
    retrieval_v2_base = _read_json(CONFIG_DIR / "retrieval_v2.json")
    retrieval_v2_rrf = copy.deepcopy(retrieval_v2_base)
    retrieval_v2_rrf["fusion_method"] = "rrf"
    return [
        {
            "case_id": "preferences_location_seniority",
            "source": "synthetic_cvs/cv-ae-en.txt",
            "preferences": {"country": "Spain", "work_mode": "Remote", "seniority": "Senior"},
            "filters": None,
            "top_k": None,
            "retrieval_config": None,
        },
        {
            "case_id": "preferences_min_salary",
            "source": "synthetic_cvs/cv-ae-en.txt",
            "preferences": {"min_salary_eur": 50000},
            "filters": None,
            "top_k": None,
            "retrieval_config": None,
        },
        {
            "case_id": "filters_all",
            "source": "synthetic_cvs/cv-ae-en.txt",
            "preferences": None,
            "filters": {
                "country": "Spain",
                "work_mode": "Hybrid",
                "seniority": "Mid-Senior",
                "min_salary_eur": 40000,
            },
            "top_k": None,
            "retrieval_config": None,
        },
        {
            "case_id": "preferences_filters_override",
            "source": "synthetic_cvs/cv-de-en.txt",
            "preferences": {
                "country": "Ireland",
                "work_mode": "Hybrid",
                "seniority": "Mid-Senior",
            },
            "filters": {"country": "Spain", "min_salary_eur": 40000},
            "top_k": None,
            "retrieval_config": None,
        },
        {
            "case_id": "filters_abstention",
            "source": "synthetic_cvs/cv-ae-en.txt",
            "preferences": None,
            "filters": {
                "country": "Spain",
                "work_mode": "On-site",
                "seniority": "Junior",
                "min_salary_eur": 50000,
            },
            "top_k": None,
            "retrieval_config": None,
        },
        {
            "case_id": "rrf_top3",
            "source": "synthetic_cvs/cv-ae-en.txt",
            "preferences": None,
            "filters": None,
            "top_k": 3,
            "retrieval_config": retrieval_rrf,
        },
        {
            "case_id": "rrf_v2_top3",
            "source": "synthetic_cvs/cv-ae-en.txt",
            "preferences": None,
            "filters": None,
            "top_k": 3,
            "retrieval_config": retrieval_v2_rrf,
        },
        {
            "case_id": "top_k_8",
            "source": "synthetic_cvs/cv-da-es.txt",
            "preferences": None,
            "filters": None,
            "top_k": 8,
            "retrieval_config": None,
        },
    ]


def _load_bank_v2_selected() -> dict[str, tuple[dict, str]]:
    """Read only the selected calibration/validation cases from the frozen bank.

    The ``test`` split is reserved for T-17: it is rejected explicitly and its
    JSONL lines are never decoded (matching is done on the exact id suffix).
    """
    manifest = _read_json(BANK_V2_MANIFEST_PATH)
    cases = {case["id"]: case for case in manifest["cases"]}
    lines = BANK_V2_CVS_PATH.read_text(encoding="utf-8").splitlines()
    selected: dict[str, tuple[dict, str]] = {}
    for case_id in BANK_V2_SAMPLE_IDS:
        case = cases.get(case_id)
        if case is None:
            raise ValueError(f"caso v2 inexistente en el manifiesto: {case_id}")
        split = case.get("split")
        if split == "test" or split not in BANK_V2_ALLOWED_SPLITS:
            raise ValueError(
                f"caso v2 no utilizable en dorados ({case_id}: split={split!r}); "
                "solo calibration/validation"
            )
        suffix = f'"id":"{case_id}"}}'
        matches = [line for line in lines if line.endswith(suffix)]
        if len(matches) != 1:
            raise ValueError(f"caso v2 ausente o duplicado en cvs.jsonl: {case_id}")
        row = contract.loads_strict(matches[0])
        if row.get("id") != case_id or not isinstance(row.get("content"), str):
            raise ValueError(f"entrada v2 incoherente en cvs.jsonl: {case_id}")
        selected[case_id] = (case, row["content"])
    languages = {case["language"] for case, _text in selected.values()}
    styles = {case["style"] for case, _text in selected.values()}
    seniorities = {case.get("expected_seniority") for case, _text in selected.values()}
    roles = {case.get("expected_role") for case, _text in selected.values()}
    kinds = {case.get("kind") for case, _text in selected.values()}
    if languages != {"en", "es", "bilingual"}:
        raise ValueError(f"muestra v2 sin cobertura de idiomas: {sorted(languages)}")
    if len(styles) != 10:
        raise ValueError(f"muestra v2 sin cobertura de estilos: {sorted(styles)}")
    if seniorities != {"Junior", "Mid", "Senior", "Executive", None}:
        raise ValueError(f"muestra v2 sin cobertura de seniority: {sorted(map(str, seniorities))}")
    if roles != {
        "Analytics Engineer",
        "Data (Other)",
        "Data Analyst & BI",
        "Data Engineer",
        "Data Scientist",
        "Machine Learning & AI",
        "Other",
        None,
    }:
        raise ValueError(f"muestra v2 sin cobertura de roles: {sorted(map(str, roles))}")
    if kinds != {"signal", "ood", "no_signal"}:
        raise ValueError(f"muestra v2 sin cobertura de tipos: {sorted(kinds)}")
    return selected


def build_golden() -> dict:
    artifact = _read_json(ARTIFACT_PATH)
    apply_urls = _read_json(APPLY_URLS_PATH)
    manifest = _read_json(MANIFEST_PATH)
    # The golden fixtures pin the legacy v1 taxonomy of the artifact fixture
    # (site_golden_v2); taxonomy v2 is covered by the core/CLI tests.
    tax = taxonomy.load_taxonomy(taxonomy_version="v1")
    ranking_version = artifact["ranking_version"]
    retrieval_cfg, rerank_cfg = _configs_for_ranking_version(ranking_version)
    if artifact["model"]["ranking_weights"].get("version") != ranking_version:
        raise ValueError("artefacto incoherente: ranking_weights.version != ranking_version")
    cases: list[dict] = []
    for case in manifest["cases"]:
        filename = case["file"]
        text = (BANK_DIR / filename).read_text(encoding="utf-8")
        entry = {
            "id": f"txt:{filename}",
            "kind": "txt",
            "source": f"synthetic_cvs/{filename}",
            "case_id": case["case_id"],
            "text_sha256": _sha256(text.encode("utf-8")),
        }
        entry.update(
            _case_payload(text, artifact, apply_urls, tax, retrieval_cfg, rerank_cfg)
        )
        cases.append(entry)
    pdf_cases: list[dict] = []
    for pdf_name, txt_name in PDF_MATRIX:
        pdf_bytes = (PDF_DIR / pdf_name).read_bytes()
        extracted_text = pdf_extract.extract_pdf_text(pdf_bytes)
        entry = {
            "id": f"pdf:{pdf_name}",
            "kind": "pdf",
            "source": f"synthetic_cvs/pdf/{pdf_name}",
            "equivalent_txt": f"synthetic_cvs/{txt_name}",
            "pdf_sha256": _sha256(pdf_bytes),
        }
        entry.update(
            _case_payload(extracted_text, artifact, apply_urls, tax, retrieval_cfg, rerank_cfg)
        )
        pdf_cases.append(entry)
    pii_text = PII_SAMPLE_PATH.read_text(encoding="utf-8")
    pii_entry = {
        "id": "pii:synthetic-sample",
        "kind": "pii",
        "source": "site_golden/pii_sample.txt",
        "text_sha256": _sha256(pii_text.encode("utf-8")),
    }
    pii_entry.update(
        _case_payload(pii_text, artifact, apply_urls, tax, retrieval_cfg, rerank_cfg)
    )
    scenario_cases: list[dict] = []
    for spec in _scenario_specs():
        cv_text = (FIXTURES_DIR / spec["source"]).read_text(encoding="utf-8")
        redacted = extract.redact_pii(cv_text)
        extraction = extract.extract_cv(redacted, tax)
        query = extraction.to_cv_query()
        if spec["preferences"] is not None:
            query = copy.deepcopy(query)
            query["preferences"] = copy.deepcopy(spec["preferences"])
        options = {
            "preferences": copy.deepcopy(spec["preferences"]),
            "filters": copy.deepcopy(spec["filters"]),
            "top_k": spec["top_k"],
            "retrieval_config": copy.deepcopy(spec["retrieval_config"]),
        }
        scenario_retrieval = (
            copy.deepcopy(spec["retrieval_config"])
            if spec["retrieval_config"] is not None
            else copy.deepcopy(retrieval_cfg)
        )
        payload = report.build_report(
            artifact,
            query,
            filters=spec["filters"],
            top_k=spec["top_k"],
            retrieval_config=scenario_retrieval,
            rerank_config=copy.deepcopy(rerank_cfg),
            apply_urls=apply_urls,
            backend="pure",
        )
        scenario_cases.append(
            {
                "id": f"scenario:{spec['case_id']}",
                "kind": "scenario",
                "case_id": spec["case_id"],
                "source": spec["source"],
                "text_sha256": _sha256(cv_text.encode("utf-8")),
                "redacted_sha256": _sha256(redacted.encode("utf-8")),
                "options": options,
                "report": payload,
                "report_normalized": normalize_report(payload),
            }
        )
    bank_v2_cases: list[dict] = []
    selected_v2 = _load_bank_v2_selected()
    for case_id in BANK_V2_SAMPLE_IDS:
        case, cv_text = selected_v2[case_id]
        entry = {
            "id": f"bank_v2:{case_id}",
            "kind": "bank_v2",
            "case_id": case_id,
            "source": f"synthetic_cvs_v2/cvs.jsonl#{case_id}",
            "split": case["split"],
            "language": case["language"],
            "style": case["style"],
            "expected_role": case.get("expected_role"),
            "expected_seniority": case.get("expected_seniority"),
            "expected_kind": case.get("kind"),
            "expected_abstention": bool(case.get("expected_abstention")),
            "text_sha256": _sha256(cv_text.encode("utf-8")),
        }
        entry.update(
            _case_payload(cv_text, artifact, apply_urls, tax, retrieval_cfg, rerank_cfg)
        )
        bank_v2_cases.append(entry)
    artifact_v1 = _artifact_for_ranking_version(artifact, "ranking_v1")
    v1_retrieval, v1_rerank = _configs_for_ranking_version("ranking_v1")
    v1_compat_cases: list[dict] = []
    for source in V1_COMPAT_SOURCES:
        cv_text = (FIXTURES_DIR / source).read_text(encoding="utf-8")
        entry = {
            "id": f"v1_compat:{Path(source).name}",
            "kind": "v1_compat",
            "source": source,
            "artifact_overrides": {
                "ranking_version": "ranking_v1",
                "model.ranking_weights.version": "ranking_v1",
            },
            "text_sha256": _sha256(cv_text.encode("utf-8")),
        }
        entry.update(
            _case_payload(cv_text, artifact_v1, apply_urls, tax, v1_retrieval, v1_rerank)
        )
        v1_compat_cases.append(entry)
    return {
        "golden_version": GOLDEN_VERSION,
        "artifact": {
            "path": "synthetic_cvs/artifact_fixture.json",
            "sha256": _sha256(ARTIFACT_PATH.read_bytes()),
            "model_version": artifact["model_version"],
            "data_date": artifact["data_date"],
            "ranking_version": ranking_version,
        },
        "config_selection": {
            "artifact_ranking_version": ranking_version,
            "retrieval_version": retrieval_cfg["retrieval_version"],
            "rerank_version": rerank_cfg["rerank_version"],
            "salary_version": "salary_v1",
        },
        "apply_urls": {
            "path": "synthetic_cvs/apply_urls_fixture.json",
            "sha256": _sha256(APPLY_URLS_PATH.read_bytes()),
        },
        "presentation_fixture": {
            "path": "site_golden/fact_offers_fixture.parquet.b64",
            "sha256": _sha256(PRESENTATION_FIXTURE_B64.read_bytes()),
        },
        "pdf_matrix": [
            {"pdf": f"synthetic_cvs/pdf/{pdf_name}", "txt": f"synthetic_cvs/{txt_name}"}
            for pdf_name, txt_name in PDF_MATRIX
        ],
        "counts": {
            "cases": len(cases),
            "pdf_cases": len(pdf_cases),
            "pii_cases": 1,
            "scenario_cases": len(scenario_cases),
            "bank_v2_cases": len(bank_v2_cases),
            "v1_compat_cases": len(v1_compat_cases),
        },
        "cases": cases,
        "pdf_cases": pdf_cases,
        "pii_case": pii_entry,
        "scenario_cases": scenario_cases,
        "bank_v2_cases": bank_v2_cases,
        "v1_compat_cases": v1_compat_cases,
    }


def golden_bytes(payload: dict) -> bytes:
    text = json.dumps(
        payload,
        sort_keys=True,
        ensure_ascii=False,
        separators=(",", ":"),
        allow_nan=False,
    )
    return (text + "\n").encode("utf-8")


def main() -> int:
    payload = build_golden()
    rendered = golden_bytes(payload)
    GOLDEN_PATH.write_bytes(rendered)
    print(
        f"golden escrito: {GOLDEN_PATH.name} ({len(rendered)} bytes; "
        f"{payload['counts']['cases']} txt + {payload['counts']['pdf_cases']} pdf + "
        f"{payload['counts']['pii_cases']} pii + "
        f"{payload['counts']['scenario_cases']} scenarios + "
        f"{payload['counts']['bank_v2_cases']} bank_v2 + "
        f"{payload['counts']['v1_compat_cases']} v1_compat)"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
