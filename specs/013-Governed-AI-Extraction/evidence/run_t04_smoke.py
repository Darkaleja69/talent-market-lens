"""T-04 real smoke over 100 offers with 10 unique descriptions (cap <= 0.05 EUR).

Usage:
    python specs/013-Governed-AI-Extraction/evidence/run_t04_smoke.py \
        --labels <local-labels.jsonl> --offers 100 --unique 10

It prints only aggregate metrics (no descriptions or PII). The 100 offers reuse
10 real descriptions so the frozen Llama 3.3 70B endpoint stays under the T-04
cost ceiling while exercising deduplication, validation and offer maps.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "databricks_notebooks"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import run_bakeoff  # noqa: E402
from ai_extraction import runner  # noqa: E402


def _unique_descriptions(path, limit):
    seen = set()
    descriptions = []
    with Path(path).open("r", encoding="utf-8-sig") as handle:
        for line in handle:
            line = line.strip()
            if not line:
                continue
            row = json.loads(line)
            text = row.get("description_clean") or row.get("description") or ""
            text = str(text).strip()
            if not text or len(text) < 200:
                continue
            digest = runner.description_hash(text)
            if digest in seen:
                continue
            seen.add(digest)
            descriptions.append(
                {
                    "description_clean": text,
                    "title": row.get("title"),
                    "company_name": row.get("company_name"),
                }
            )
            if len(descriptions) >= limit:
                break
    if len(descriptions) < limit:
        raise ValueError(f"only {len(descriptions)} unique descriptions in {path}")
    return descriptions


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("--labels", required=True)
    parser.add_argument("--profile", default=run_bakeoff.DEFAULT_PROFILE)
    parser.add_argument("--offers", type=int, default=100)
    parser.add_argument("--unique", type=int, default=10)
    parser.add_argument("--concurrency", type=int, default=2)
    args = parser.parse_args(argv)

    seeds = _unique_descriptions(args.labels, args.unique)
    offers = []
    for index in range(args.offers):
        seed = seeds[index % len(seeds)]
        offers.append(
            {
                "source_scraper": "linkedin" if index % 3 else "multi_site",
                "job_id": f"smoke-{index:03d}",
                "description_clean": seed["description_clean"],
                "title": seed.get("title"),
                "company_name": seed.get("company_name"),
            }
        )
    host = run_bakeoff._auth_host(args.profile)
    token = run_bakeoff._auth_token(args.profile)
    client = runner.ServingEndpointModel(host, token)
    result = runner.run_extraction(
        offers,
        client,
        max_workers=args.concurrency,
        batch_size=args.offers,
    )
    summary = result["summary"]
    payload = {
        "offers": len(offers),
        "unique_descriptions": len(seeds),
        "version_id": summary["version_id"],
        "status": summary["status"],
        "descriptions_pending": summary["descriptions_pending"],
        "descriptions_ok": summary["descriptions_ok"],
        "descriptions_error": summary["descriptions_error"],
        "descriptions_skipped": summary["descriptions_skipped"],
        "descriptions_queued": summary["descriptions_queued"],
        "offers_pending": summary["offers_pending"],
        "offers_mapped": summary["offers_mapped"],
        "offers_queued": summary["offers_queued"],
        "cache_hits": summary["cache_hits"],
        "model_calls": summary["model_calls"],
        "input_tokens": summary["input_tokens"],
        "output_tokens": summary["output_tokens"],
        "cost_estimate_eur": summary["cost_estimate_eur"],
        "latency_p50_ms": summary["latency_p50_ms"],
        "latency_p95_ms": summary["latency_p95_ms"],
        "hard_stop": summary["hard_stop"],
        "reconciliation": summary["reconciliation"],
        "errors": summary["error_summary"],
    }
    print(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True))
    return 0 if summary["status"] in ("ok", "degraded") else 1


if __name__ == "__main__":
    raise SystemExit(main())
