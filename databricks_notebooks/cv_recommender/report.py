"""Deterministic PII-free recommendation report (spec 017, T-09).

Pure standard library and offline. Orchestrates retrieval, reranking and salary
estimation in memory and assembles a stable JSON-ready report with model/data
versions, top-k recommendations validated against ``schema.validate_recommendation``
and skill spans. No raw CV text, contact fields, timestamps, free offer text or
internal offer fields are ever included: ``matched_skills[].cv_evidence_redacted``
is a deterministic reference ``"<skill> @ cv[start:end]"`` (no snippet text),
validated against that shape and re-scanned with the contract denylist rules.
The report itself is not an artifact payload (the closed recommendation schema
requires keys such as ``apply_url`` that the artifact denylist forbids).
Serialization uses the canonical UTF-8 JSON bytes of the contract so repeated
runs are byte-equal.
"""
from __future__ import annotations

import copy
import re
from typing import Any, Mapping, Sequence

from cv_recommender import contract, features, ranking, retrieval, salary, schema

REPORT_VERSION = "report_v1"
EVIDENCE_REFERENCE_MAX_LENGTH = 120
_EVIDENCE_REFERENCE_RE = re.compile(r"^.+ @ cv\[\d+:\d+\]$")


class ReportError(ValueError):
    """Readable report/configuration error (user-facing message in Spanish)."""


def _validate_report(report: Mapping[str, Any]) -> None:
    recommendations = report.get("recommendations")
    if not isinstance(recommendations, list):
        raise ReportError("informe inválido: recommendations debe ser una lista")
    for index, record in enumerate(recommendations):
        errors = schema.validate_recommendation(record, f"recommendations[{index}]")
        if errors:
            raise ReportError("informe inválido: " + "; ".join(errors))
        matched = record.get("matched_skills", [])
        if isinstance(matched, list):
            for item_index, item in enumerate(matched):
                if not isinstance(item, Mapping):
                    continue
                reference = item.get("cv_evidence_redacted")
                if reference is None:
                    continue
                if not isinstance(reference, str):
                    raise ReportError(
                        "informe inválido: referencia de evidencia no textual en "
                        f"recommendations[{index}].matched_skills[{item_index}]"
                    )
                if len(reference) > EVIDENCE_REFERENCE_MAX_LENGTH:
                    raise ReportError(
                        "informe inválido: referencia de evidencia supera "
                        f"{EVIDENCE_REFERENCE_MAX_LENGTH} caracteres"
                    )
                if not _EVIDENCE_REFERENCE_RE.match(reference):
                    raise ReportError(
                        "informe inválido: cv_evidence_redacted debe ser una "
                        "referencia '<skill> @ cv[start:end]' sin texto del CV"
                    )
                findings = features.scan_forbidden_content([reference])
                if findings:
                    raise ReportError(
                        "informe inválido: referencia de evidencia con contenido prohibido"
                    )
    try:
        contract.canonical_json_bytes(dict(report))
    except (TypeError, ValueError):
        raise ReportError("informe inválido: no es serializable como JSON canónico") from None


def build_report(
    artifact: Mapping[str, Any],
    query: Any,
    *,
    offers: Sequence[Mapping[str, Any] | schema.OfferProfile] | None = None,
    filters: Mapping[str, Any] | None = None,
    retrieval_config: Mapping[str, Any] | None = None,
    rerank_config: Mapping[str, Any] | None = None,
    salary_config: Mapping[str, Any] | None = None,
    top_k: int | None = None,
    retrieval_top_n: int | None = None,
    backend: str = "auto",
    as_of: Any = None,
    apply_urls: Mapping[str, str] | None = None,
    model_version: str | None = None,
    data_date: str | None = None,
) -> dict:
    """Run the pure recommendation pipeline and return the validated report dict.

    ``artifact`` accepts the full contract artifact or a bare ``model`` mapping
    (in the latter case pass ``model_version``/``data_date`` explicitly). The
    report includes ``report_version``, model/data and retrieval/rerank/salary
    versions, ``top_k``, superior ``abstained``/``reason`` state, validated
    ``recommendations`` and ``skill_spans`` (skill name + CV offsets, no text).
    ``top_k`` is honoured up to the available candidates: when ``retrieval_top_n``
    is omitted it is derived as ``max(retrieval default_top_n, top_k)``; an
    explicit ``retrieval_top_n`` smaller than ``top_k`` is rejected. Fewer than
    ``top_k`` candidates can still be returned when filters/corpus are smaller.
    """
    ranking_version = (
        artifact.get("ranking_version") if isinstance(artifact, Mapping) else None
    )
    try:
        if retrieval_config is None:
            resolved_retrieval_cfg = retrieval.retrieval_config_for_ranking_version(
                ranking_version
            )
        else:
            resolved_retrieval_cfg = retrieval.resolve_retrieval_config(retrieval_config)
        if rerank_config is None:
            resolved_rerank_cfg = ranking.rerank_config_for_ranking_version(
                ranking_version
            )
        else:
            resolved_rerank_cfg = ranking.resolve_rerank_config(rerank_config)
    except (retrieval.RetrievalError, ranking.RankingError) as exc:
        raise ReportError(str(exc)) from None
    if top_k is None:
        effective_top_k = resolved_rerank_cfg["top_k"]
    else:
        if not schema.is_int(top_k) or top_k < 1:
            raise ReportError("top_k debe ser un entero >= 1")
        effective_top_k = top_k
    if retrieval_top_n is None:
        resolved_retrieval_top_n = max(
            resolved_retrieval_cfg["default_top_n"], effective_top_k
        )
    else:
        if not schema.is_int(retrieval_top_n) or retrieval_top_n < 1:
            raise ReportError("retrieval_top_n debe ser un entero >= 1")
        if retrieval_top_n < effective_top_k:
            raise ReportError(
                "retrieval_top_n debe ser >= top_k para poder devolver "
                "top_k recomendaciones"
            )
        resolved_retrieval_top_n = retrieval_top_n
    try:
        profiles = (
            retrieval.offers_from_artifact(artifact)
            if offers is None
            else retrieval.coerce_offers(offers)
        )
        retrieval_result = retrieval.retrieve(
            artifact,
            query,
            offers=profiles,
            filters=filters,
            config=resolved_retrieval_cfg,
            top_n=resolved_retrieval_top_n,
            backend=backend,
        )
        ranking_result = ranking.rerank(
            artifact,
            query,
            retrieval_result,
            offers=profiles,
            config=resolved_rerank_cfg,
            salary_config=salary_config,
            top_k=top_k,
            as_of=as_of,
            apply_urls=apply_urls,
            backend=backend,
            model_version=model_version,
            data_date=data_date,
        )
    except (retrieval.RetrievalError, ranking.RankingError, salary.SalaryError) as exc:
        raise ReportError(str(exc)) from None
    report = {
        "report_version": REPORT_VERSION,
        "model_version": ranking_result.model_version,
        "data_date": ranking_result.data_date,
        "ranking_version": ranking_result.ranking_version,
        "retrieval_version": ranking_result.retrieval_version,
        "rerank_version": ranking_result.rerank_version,
        "salary_version": ranking_result.salary_version,
        "top_k": ranking_result.top_k,
        "abstained": ranking_result.abstained,
        "reason": ranking_result.abstention_reason,
        "recommendations": [
            copy.deepcopy(item) for item in ranking_result.recommendations
        ],
        "skill_spans": [dict(item) for item in ranking_result.cv_skill_spans],
    }
    _validate_report(report)
    return report


def report_to_bytes(report: Mapping[str, Any]) -> bytes:
    """Serialize a report to canonical UTF-8 JSON bytes (sorted keys, no spaces)."""
    if not isinstance(report, Mapping):
        raise ReportError("informe inválido: debe ser un objeto JSON")
    try:
        return contract.canonical_json_bytes(dict(report))
    except (TypeError, ValueError):
        raise ReportError("informe inválido: no es serializable como JSON canónico") from None


def report_to_json(report: Mapping[str, Any]) -> str:
    """Return the canonical UTF-8 JSON text of a report without trailing newline."""
    return report_to_bytes(report).decode("utf-8")
