"""Deterministic golden fixtures for the public recommender JS engine (spec 017, T-11).

Standard library + the pure ``cv_recommender`` core. The PDF matrix cases use
the approved lazy ``pypdf`` extraction (``pdf_extract``) exactly like the local
CLI; the committed ``golden.json`` is checked byte-for-byte by the offline
tests. Synthetic CVs only (no real PII).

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
    report,
    taxonomy,
)

SITE_GOLDEN_DIR = Path(__file__).resolve().parent
FIXTURES_DIR = SITE_GOLDEN_DIR.parent
BANK_DIR = FIXTURES_DIR / "synthetic_cvs"
PDF_DIR = BANK_DIR / "pdf"
GOLDEN_PATH = SITE_GOLDEN_DIR / "golden.json"
PII_SAMPLE_PATH = SITE_GOLDEN_DIR / "pii_sample.txt"
PRESENTATION_FIXTURE_B64 = SITE_GOLDEN_DIR / "fact_offers_fixture.parquet.b64"
ARTIFACT_PATH = BANK_DIR / "artifact_fixture.json"
APPLY_URLS_PATH = BANK_DIR / "apply_urls_fixture.json"
MANIFEST_PATH = BANK_DIR / "manifest.json"
GOLDEN_VERSION = "site_golden_v1"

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
    "top_k_8",
)


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _read_json(path: Path):
    return contract.loads_strict(path.read_text(encoding="utf-8"))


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


def _case_payload(cv_text: str, artifact: dict, apply_urls: dict, tax) -> dict:
    redacted = extract.redact_pii(cv_text)
    extraction = extract.extract_cv(redacted, tax)
    payload = report.build_report(
        artifact,
        extraction.to_cv_query(),
        backend="pure",
        apply_urls=apply_urls,
    )
    return {
        "redacted_sha256": _sha256(redacted.encode("utf-8")),
        "extraction": extraction.to_dict(),
        "extraction_normalized": normalize_extraction(extraction.to_dict()),
        "report": payload,
        "report_normalized": normalize_report(payload),
    }


def _scenario_specs() -> list[dict]:
    retrieval_base = _read_json(PACKAGE_DIR / "config" / "retrieval_v1.json")
    retrieval_rrf = copy.deepcopy(retrieval_base)
    retrieval_rrf["fusion_method"] = "rrf"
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
            "case_id": "top_k_8",
            "source": "synthetic_cvs/cv-da-es.txt",
            "preferences": None,
            "filters": None,
            "top_k": 8,
            "retrieval_config": None,
        },
    ]


def build_golden() -> dict:
    artifact = _read_json(ARTIFACT_PATH)
    apply_urls = _read_json(APPLY_URLS_PATH)
    manifest = _read_json(MANIFEST_PATH)
    tax = taxonomy.load_taxonomy()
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
        entry.update(_case_payload(text, artifact, apply_urls, tax))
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
        entry.update(_case_payload(extracted_text, artifact, apply_urls, tax))
        pdf_cases.append(entry)
    pii_text = PII_SAMPLE_PATH.read_text(encoding="utf-8")
    pii_entry = {
        "id": "pii:synthetic-sample",
        "kind": "pii",
        "source": "site_golden/pii_sample.txt",
        "text_sha256": _sha256(pii_text.encode("utf-8")),
    }
    pii_entry.update(_case_payload(pii_text, artifact, apply_urls, tax))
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
        payload = report.build_report(
            artifact,
            query,
            filters=spec["filters"],
            top_k=spec["top_k"],
            retrieval_config=spec["retrieval_config"],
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
    return {
        "golden_version": GOLDEN_VERSION,
        "artifact": {
            "path": "synthetic_cvs/artifact_fixture.json",
            "sha256": _sha256(ARTIFACT_PATH.read_bytes()),
            "model_version": artifact["model_version"],
            "data_date": artifact["data_date"],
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
        },
        "cases": cases,
        "pdf_cases": pdf_cases,
        "pii_case": pii_entry,
        "scenario_cases": scenario_cases,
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
        f"{payload['counts']['scenario_cases']} scenarios)"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
