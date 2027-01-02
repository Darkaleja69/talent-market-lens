"""Deterministic generator for the synthetic evaluation artifact fixture (spec 017, T-16).

Rebuilds ``fixtures/synthetic_cvs/artifact_fixture.json`` from the synthetic
offers fixture with the frozen v1 taxonomy fixture and ranking_v2 weights
(``features_v1.json`` has identical bm25/embedding parameters to v2, so the
model bytes stay unchanged) while preserving the synthetic fixture metadata
(``model_version``/``data_date``/``gate_metrics`` identifiers stay stable so
existing offline tests remain comparable). The model is built with the pure
backend and canonical JSON bytes, so two runs are byte-identical and the
``content_sha256`` is reproducible without NumPy.

Run from the repository root to regenerate::

    python databricks_notebooks/cv_recommender/fixtures/synthetic_cvs/generate_artifact_fixture.py
"""
from __future__ import annotations

import sys
from pathlib import Path

PACKAGE_DIR = Path(__file__).resolve().parents[2]
NOTEBOOKS_DIR = PACKAGE_DIR.parent
if str(NOTEBOOKS_DIR) not in sys.path:
    sys.path.insert(0, str(NOTEBOOKS_DIR))

from cv_recommender import (  # noqa: E402
    contract,
    embedding,
    features,
    taxonomy,
    training,
)

FIXTURES_DIR = PACKAGE_DIR / "fixtures"
BANK_DIR = FIXTURES_DIR / "synthetic_cvs"
OFFERS_PATH = FIXTURES_DIR / "offers" / "synthetic_offers.json"
ARTIFACT_PATH = BANK_DIR / "artifact_fixture.json"
CONFIG_DIR = PACKAGE_DIR / "config"
RANKING_VERSION = "ranking_v2"


def build_artifact_payload() -> dict:
    """Build the deterministic contract artifact payload with v2 configs."""
    base = contract.loads_strict(ARTIFACT_PATH.read_text(encoding="utf-8"))
    offers = contract.loads_strict(OFFERS_PATH.read_text(encoding="utf-8"))
    # The frozen fixture keeps taxonomy v1 (its taxonomy_version metadata and
    # skill vocab); features_v1 carries the same bm25/embedding parameters.
    tax = taxonomy.load_taxonomy(CONFIG_DIR, taxonomy_version="v1")
    features_config = features.load_features_config(CONFIG_DIR, "v1")
    ranking_config = training.load_ranking_config(CONFIG_DIR, RANKING_VERSION)
    ranking_weights = training.ranking_weights_from_config(ranking_config)
    profiles = features.build_offer_profiles(offers, tax)
    sections = embedding.build_model_sections(
        profiles,
        taxonomy=tax,
        config=features_config,
        backend="pure",
        ranking_weights=ranking_weights,
    )
    artifact = dict(base)
    artifact["ranking_version"] = ranking_config["ranking_version"]
    artifact["model"] = sections["model"]
    artifact["content_sha256"] = contract.content_hash(artifact)
    return artifact


def artifact_bytes() -> bytes:
    return contract.canonical_json_bytes(build_artifact_payload())


def main() -> int:
    raw = artifact_bytes()
    ARTIFACT_PATH.write_bytes(raw)
    print(
        f"artefacto fixture escrito: {ARTIFACT_PATH.name} ({len(raw)} bytes; "
        f"ranking_version={RANKING_VERSION})"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
