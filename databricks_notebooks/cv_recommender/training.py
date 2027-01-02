"""Reproducible offline training pipeline for the CV recommender (spec 017, T-06).

Pure standard library: builds the contract-shaped candidate artifact and the
schema-validated evaluation report in memory from offers, an explicit taxonomy,
versioned configs and injected lineage metadata. No disk, network, Spark,
MLflow or numpy requirement lives here; the MLflow/registry adapter and its
local fallback live in ``mlflow_tracking.py``.
"""
from __future__ import annotations

import copy
import datetime as dt
import functools
import hashlib
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping, Sequence

from cv_recommender import contract, embedding, evaluate, features, schema
from cv_recommender import taxonomy as taxonomy_module

PACKAGE_DIR = Path(__file__).resolve().parent
CONFIG_DIR = PACKAGE_DIR / "config"
# Since T-17 the default ranking config is v2 (activated with taxonomy v2).
RANKING_VERSION = "ranking_v2"
# Versioned ranking weight configs supported by the loaders; v1 stays selectable.
RANKING_VERSIONS = ("ranking_v1", "ranking_v2")
RANKING_CONFIG_FILENAME = RANKING_VERSION + ".json"
_RANKING_ROOT_KEYS = ("ranking_version", "weights")
_RANKING_WEIGHT_KEYS = ("bm25", "vector")
GATE_STATUS_CHALLENGER = "challenger"
# Closed set of MLflow tracking params (all serialized as strings).
TRACKING_PARAM_KEYS = (
    "data_date",
    "git_commit",
    "taxonomy_version",
    "features_version",
    "ranking_version",
    "thresholds_version",
    "model_version",
    "schema_version",
    "seed",
    "embedding_dim",
    "scale",
    "backend",
    "bank_version",
    "k1",
    "b",
    "content_sha256",
)


class TrainingError(ValueError):
    """Readable training/configuration error (user-facing message in Spanish)."""


# --- Ranking configuration -------------------------------------------------
def validate_ranking_config(
    payload: Any, source: str = RANKING_CONFIG_FILENAME
) -> list[str]:
    """Validate the versioned ranking weights configuration and return findings."""
    if not isinstance(payload, dict):
        return [f"{source}: debe ser un objeto JSON"]
    errors: list[str] = []
    for key in _RANKING_ROOT_KEYS:
        if key not in payload:
            errors.append(f"{source}.{key}: campo obligatorio ausente")
    for key in payload:
        if key not in _RANKING_ROOT_KEYS:
            errors.append(f"{source}.{key}: campo no permitido")
    if "ranking_version" in payload and payload["ranking_version"] not in RANKING_VERSIONS:
        errors.append(
            f"{source}.ranking_version: debe ser uno de {', '.join(RANKING_VERSIONS)}"
        )
    if "weights" in payload:
        weights = payload["weights"]
        if not isinstance(weights, dict):
            errors.append(f"{source}.weights: debe ser un objeto JSON")
        else:
            for key in _RANKING_WEIGHT_KEYS:
                if key not in weights:
                    errors.append(f"{source}.weights.{key}: campo obligatorio ausente")
            for key in weights:
                if key not in _RANKING_WEIGHT_KEYS:
                    errors.append(f"{source}.weights.{key}: campo no permitido")
            numeric: list[float] = []
            for key in _RANKING_WEIGHT_KEYS:
                if key not in weights:
                    continue
                value = weights[key]
                if not schema.is_number(value) or value < 0:
                    errors.append(
                        f"{source}.weights.{key}: debe ser un número finito >= 0"
                    )
                else:
                    numeric.append(float(value))
            if len(numeric) == len(_RANKING_WEIGHT_KEYS) and all(
                value == 0 for value in numeric
            ):
                errors.append(f"{source}.weights: al menos un peso debe ser > 0")
    return errors


def load_ranking_config(
    config_dir: Path | str | None = None, ranking_version: str = RANKING_VERSION
) -> dict:
    """Load and validate a versioned ranking config using strict JSON parsing.

    The default is ``ranking_v2.json``; ``ranking_v1`` stays selectable for
    rollback and legacy fixtures. The file must declare its own version.
    """
    if ranking_version not in RANKING_VERSIONS:
        raise TrainingError(
            "ranking_version no soportada: usa " + " o ".join(RANKING_VERSIONS)
        )
    base = Path(config_dir) if config_dir is not None else CONFIG_DIR
    path = base / f"{ranking_version}.json"
    try:
        text = path.read_text(encoding="utf-8-sig")
    except OSError as exc:
        reason = exc.strerror or "error de lectura"
        raise TrainingError(f"no se pudo leer {path.name}: {reason}") from None
    try:
        payload = contract.loads_strict(text)
    except ValueError as exc:
        raise TrainingError(f"{path.name}: JSON no válido ({exc})") from None
    errors = validate_ranking_config(payload, path.name)
    if errors:
        raise TrainingError("; ".join(errors))
    if payload["ranking_version"] != ranking_version:
        raise TrainingError(
            f"{path.name}.ranking_version: el fichero declara "
            f"'{payload['ranking_version']}' y se esperaba '{ranking_version}'"
        )
    return payload


@functools.lru_cache(maxsize=len(RANKING_VERSIONS))
def _bundled_ranking_config(ranking_version: str = RANKING_VERSION) -> dict:
    return load_ranking_config(CONFIG_DIR, ranking_version)


def get_default_ranking_config() -> dict:
    """Return an independent copy of the bundled default (v2) ranking config."""
    return copy.deepcopy(_bundled_ranking_config(RANKING_VERSION))


def get_ranking_config(ranking_version: str = RANKING_VERSION) -> dict:
    """Return an independent copy of the bundled ranking config for a version."""
    if ranking_version not in RANKING_VERSIONS:
        raise TrainingError(
            "ranking_version no soportada: usa " + " o ".join(RANKING_VERSIONS)
        )
    return copy.deepcopy(_bundled_ranking_config(ranking_version))


def ranking_weights_from_config(config: Mapping[str, Any]) -> dict:
    """Return the contract-shaped ``model.ranking_weights`` object."""
    if not isinstance(config, Mapping):
        raise TrainingError("configuración de ranking inválida: debe ser un objeto JSON")
    payload = dict(config)
    errors = validate_ranking_config(payload)
    if errors:
        raise TrainingError("; ".join(errors))
    return {
        "version": payload["ranking_version"],
        "bm25": payload["weights"]["bm25"],
        "vector": payload["weights"]["vector"],
    }


# --- Lineage and model version ---------------------------------------------
def resolve_trained_at(data_date: str, trained_at: str | None = None) -> str:
    """Validate lineage dates and derive a deterministic UTC ``trained_at``.

    When not injected, ``trained_at`` is ``<data_date>T00:00:00Z``; the real
    clock is never read in the training core.
    """
    errors = schema.check_date(data_date, "data_date")
    if errors:
        raise TrainingError("linaje inválido: " + "; ".join(errors))
    if trained_at is None:
        return f"{data_date}T00:00:00Z"
    errors = schema.check_timestamp_utc(trained_at, "trained_at")
    if errors:
        raise TrainingError("linaje inválido: " + "; ".join(errors))
    return trained_at.strip()


def compute_model_version(
    *,
    schema_version: int,
    data_date: str,
    git_commit: str,
    taxonomy_version: str,
    features_version: str,
    ranking_version: str,
    thresholds_version: str,
    embedding_dim: int,
    seed: int,
    backend: str,
    bank_version: str,
    ranking_weights: Mapping[str, Any],
    model: Mapping[str, Any],
    gate_metrics: Mapping[str, Any],
) -> str:
    """Return ``v<YYYYMMDD>-<hash8>`` from config, data, model and metrics.

    ``hash8`` is the first 8 lowercase hex chars of the SHA-256 of the canonical
    UTF-8 JSON (sorted keys, no spaces) of the mapping with exactly these keys:
    ``schema_version``, ``data_date``, ``git_commit``, ``taxonomy_version``,
    ``features_version``, ``ranking_version``, ``thresholds_version``,
    ``embedding_dim``, ``seed``, ``backend``, ``bank_version``,
    ``ranking_weights``, ``model`` and ``gate_metrics``. ``trained_at`` is not
    part of the hash (it is excluded from ``content_sha256`` as well).
    """
    errors = schema.check_date(data_date, "data_date")
    if errors:
        raise TrainingError("linaje inválido: " + "; ".join(errors))
    payload = {
        "schema_version": schema_version,
        "data_date": data_date,
        "git_commit": git_commit,
        "taxonomy_version": taxonomy_version,
        "features_version": features_version,
        "ranking_version": ranking_version,
        "thresholds_version": thresholds_version,
        "embedding_dim": embedding_dim,
        "seed": seed,
        "backend": backend,
        "bank_version": bank_version,
        "ranking_weights": ranking_weights,
        "model": model,
        "gate_metrics": gate_metrics,
    }
    try:
        digest = hashlib.sha256(contract.canonical_json_bytes(payload)).hexdigest()
    except (TypeError, ValueError):
        raise TrainingError(
            "no se pudo calcular la versión del modelo: contenido no serializable"
        ) from None
    return f"v{data_date.replace('-', '')}-{digest[:8]}"


def build_tracking_params(lineage: Mapping[str, Any]) -> dict[str, str]:
    """Serialize the closed tracking params set as single-line strings."""
    if not isinstance(lineage, Mapping):
        raise TrainingError("linaje inválido: debe ser un objeto JSON")
    params: dict[str, str] = {}
    for key in TRACKING_PARAM_KEYS:
        if key not in lineage:
            raise TrainingError(f"linaje incompleto: falta {key}")
        value = lineage[key]
        if value is None or isinstance(value, (bool, dict, list, tuple)):
            raise TrainingError(f"linaje inválido: {key} debe ser un valor escalar")
        text = str(value)
        if (
            not text.strip()
            or "\n" in text
            or "\r" in text
            or len(text) > 120
        ):
            raise TrainingError(f"linaje inválido: {key} no es una cadena de una línea válida")
        params[key] = text
    return params


# --- Calibration candidate artifact (T-15) ---------------------------------
CALIBRATION_GIT_COMMIT = "0000000"


def build_calibration_artifact(
    records: Sequence[Mapping[str, Any]],
    taxonomy: taxonomy_module.Taxonomy,
    *,
    features_config: Mapping[str, Any],
    ranking_config: Mapping[str, Any],
    thresholds_config: Mapping[str, Any],
    contract_config: Mapping[str, Any],
    bank_version: str,
    data_date: str,
    git_commit: str = CALIBRATION_GIT_COMMIT,
    backend: str = "pure",
) -> tuple[dict, bytes]:
    """Build a deterministic, contract-valid calibration candidate artifact.

    The artifact is an ephemeral calibration candidate (``gate_status``
    ``challenger``, empty ``gate_metrics``, fixed lineage commit) assembled in
    memory from the versioned configs and the corpus profiles; it is never
    evaluated for thresholds nor published. All inputs are explicit and the
    clock is never read, so equal inputs produce byte-identical artifacts.
    """
    if not isinstance(taxonomy, taxonomy_module.Taxonomy):
        raise TrainingError("taxonomía inválida: debe ser una instancia de Taxonomy")
    features_payload = dict(features_config)
    features_errors = features.validate_features_config(features_payload)
    if features_errors:
        raise TrainingError(
            "configuración de features inválida: " + "; ".join(features_errors)
        )
    ranking_payload = dict(ranking_config)
    ranking_errors = validate_ranking_config(ranking_payload)
    if ranking_errors:
        raise TrainingError(
            "configuración de ranking inválida: " + "; ".join(ranking_errors)
        )
    threshold_errors = evaluate.validate_thresholds_config(dict(thresholds_config))
    if threshold_errors:
        raise TrainingError("umbrales inválidos: " + "; ".join(threshold_errors))
    if features_payload["taxonomy_version"] != taxonomy.taxonomy_version:
        raise TrainingError(
            "configuración incoherente: taxonomy_version de features "
            f"'{features_payload['taxonomy_version']}' no coincide con la taxonomía "
            f"'{taxonomy.taxonomy_version}'"
        )
    ranking_weights = ranking_weights_from_config(ranking_payload)
    trained_at = resolve_trained_at(data_date)
    commit_errors = schema.check_git_commit(git_commit, "git_commit")
    if commit_errors:
        raise TrainingError("linaje inválido: " + "; ".join(commit_errors))
    try:
        profiles = sorted(
            features.build_offer_profiles(list(records), taxonomy),
            key=lambda profile: profile.job_id,
        )
        sections = embedding.build_model_sections(
            profiles,
            taxonomy=taxonomy,
            config=features_payload,
            backend=backend,
            ranking_weights=ranking_weights,
        )
    except features.FeaturesError as exc:
        raise TrainingError(str(exc)) from None
    model = copy.deepcopy(sections["model"])
    model_version = compute_model_version(
        schema_version=schema.SCHEMA_VERSION,
        data_date=data_date,
        git_commit=git_commit,
        taxonomy_version=taxonomy.taxonomy_version,
        features_version=sections["features_version"],
        ranking_version=ranking_payload["ranking_version"],
        thresholds_version=thresholds_config["thresholds_version"],
        embedding_dim=sections["embedding_dim"],
        seed=sections["seed"],
        backend=sections["backend"],
        bank_version=bank_version,
        ranking_weights=ranking_weights,
        model=model,
        gate_metrics={},
    )
    artifact: dict[str, Any] = {
        "schema_version": schema.SCHEMA_VERSION,
        "model_version": model_version,
        "data_date": data_date,
        "trained_at": trained_at,
        "git_commit": git_commit,
        "taxonomy_version": taxonomy.taxonomy_version,
        "ranking_version": ranking_payload["ranking_version"],
        "thresholds_version": thresholds_config["thresholds_version"],
        "embedding_dim": sections["embedding_dim"],
        "seed": sections["seed"],
        "gate_status": GATE_STATUS_CHALLENGER,
        "gate_metrics": {},
        "content_sha256": "0" * 64,
        "model": model,
    }
    artifact["content_sha256"] = contract.content_hash(artifact)
    try:
        artifact_bytes = contract.canonical_json_bytes(artifact)
    except (TypeError, ValueError):
        raise TrainingError(
            "el artefacto de calibración no es serializable como JSON"
        ) from None
    contract_payload = dict(contract_config)
    artifact_errors = contract.validate_artifact(
        artifact,
        contract_payload,
        raw_bytes=artifact_bytes,
        today=data_date,
    )
    if artifact_errors:
        raise TrainingError(
            "artefacto de calibración inválido: " + "; ".join(artifact_errors)
        )
    scan_errors = features.scan_forbidden_content(artifact, contract_payload)
    if scan_errors:
        raise TrainingError(
            "artefacto de calibración con contenido prohibido: "
            + "; ".join(scan_errors)
        )
    return artifact, artifact_bytes


# --- Training result -------------------------------------------------------
@dataclass(frozen=True)
class TrainingResult:
    """In-memory candidate artifact, evaluation report, tracking payload and lineage."""

    artifact: dict
    artifact_bytes: bytes
    report: dict
    report_bytes: bytes
    params: dict
    metrics: dict
    lineage: dict
    model_version: str
    content_sha256: str
    bank_version: str

    @property
    def artifact_size_bytes(self) -> int:
        return len(self.artifact_bytes)


# --- Inputs validation -----------------------------------------------------
def _require_mapping(value: Any, label: str) -> dict:
    if not isinstance(value, Mapping):
        raise TrainingError(f"{label} inválida: debe ser un objeto JSON")
    return dict(value)


def _validate_inputs(
    contract_config: Mapping[str, Any],
    features_config: Mapping[str, Any],
    thresholds: Mapping[str, Any],
    ranking_config: Mapping[str, Any],
    taxonomy: taxonomy_module.Taxonomy,
) -> tuple[dict, dict, dict, dict]:
    contract_payload = _require_mapping(contract_config, "configuración del contrato")
    contract_errors = contract.validate_config(contract_payload)
    if contract_errors:
        raise TrainingError(
            "configuración del contrato inválida: " + "; ".join(contract_errors)
        )
    features_payload = _require_mapping(features_config, "configuración de features")
    features_errors = features.validate_features_config(features_payload)
    if features_errors:
        raise TrainingError(
            "configuración de features inválida: " + "; ".join(features_errors)
        )
    thresholds_payload = _require_mapping(thresholds, "configuración de umbrales")
    threshold_errors = evaluate.validate_thresholds_config(thresholds_payload)
    if threshold_errors:
        raise TrainingError(
            "configuración de umbrales inválida: " + "; ".join(threshold_errors)
        )
    ranking_payload = _require_mapping(ranking_config, "configuración de ranking")
    ranking_errors = validate_ranking_config(ranking_payload)
    if ranking_errors:
        raise TrainingError(
            "configuración de ranking inválida: " + "; ".join(ranking_errors)
        )
    if not isinstance(taxonomy, taxonomy_module.Taxonomy):
        raise TrainingError("taxonomía inválida: debe ser una instancia de Taxonomy")
    if features_payload["taxonomy_version"] != taxonomy.taxonomy_version:
        raise TrainingError(
            "configuración incoherente: taxonomy_version de features "
            f"'{features_payload['taxonomy_version']}' no coincide con la taxonomía "
            f"'{taxonomy.taxonomy_version}'"
        )
    return contract_payload, features_payload, thresholds_payload, ranking_payload


def _resolve_validation_today(today: dt.date | str | None, data_date: str):
    if today is None:
        return data_date
    if isinstance(today, dt.datetime):
        return today.date()
    if isinstance(today, dt.date):
        return today
    if isinstance(today, str):
        try:
            return dt.date.fromisoformat(today)
        except ValueError:
            raise TrainingError(
                "today inválido: debe ser una fecha YYYY-MM-DD"
            ) from None
    raise TrainingError("today inválido: debe ser una fecha YYYY-MM-DD")


# --- Training pipeline -----------------------------------------------------
def _resolve_eval_splits(
    eval_splits: Sequence[str] | None,
) -> tuple[str, ...] | None:
    """Validate explicit training evaluation splits (never ``test``)."""
    if eval_splits is None:
        return None
    if isinstance(eval_splits, (str, bytes)) or not isinstance(eval_splits, Sequence):
        raise TrainingError("eval_splits inválido: debe ser una lista de splits")
    selected: list[str] = []
    for index, item in enumerate(eval_splits):
        if not isinstance(item, str) or item not in evaluate.EVAL_SPLITS:
            raise TrainingError(
                f"eval_splits[{index}]: split desconocido "
                "(usa calibration, validation o test)"
            )
        if item == "test":
            raise TrainingError(
                "eval_splits no puede incluir 'test': reservado para T-17"
            )
        if item not in selected:
            selected.append(item)
    if not selected:
        raise TrainingError("eval_splits no puede estar vacío")
    return tuple(selected)


def train_candidate(
    offers: Sequence[Mapping[str, Any] | schema.OfferProfile],
    bank: evaluate.SyntheticBank,
    taxonomy: taxonomy_module.Taxonomy,
    *,
    contract_config: Mapping[str, Any],
    features_config: Mapping[str, Any],
    thresholds: Mapping[str, Any],
    ranking_config: Mapping[str, Any],
    data_date: str,
    git_commit: str,
    trained_at: str | None = None,
    backend: str = "pure",
    today: dt.date | str | None = None,
    eval_splits: Sequence[str] | None = None,
) -> TrainingResult:
    """Build the candidate artifact and its evaluation report fully in memory.

    Steps: deterministic offer profiles -> BM25/IDF statistics, skill/role SVD
    embeddings and contract-shaped model sections -> offline evaluation against
    the synthetic bank -> candidate artifact (``gate_status="challenger"``) ->
    contract/schema/denylist validation -> canonical bytes for both artifacts.
    All configs, taxonomy, lineage and the optional validation ``today``
    (defaults to ``data_date``) are explicit inputs; no disk or clock is read.
    ``eval_splits`` defaults to ``bank.eval_splits`` (calibration + validation,
    never the reserved ``test`` split); an explicit selection that includes
    ``test`` raises :class:`TrainingError`.
    """
    if isinstance(offers, (str, bytes)) or not isinstance(offers, Sequence):
        raise TrainingError("ofertas inválidas: debe ser una lista de ofertas")
    if not isinstance(bank, evaluate.SyntheticBank):
        raise TrainingError("banco inválido: debe ser una instancia de SyntheticBank")
    resolved_eval_splits = _resolve_eval_splits(eval_splits)
    if resolved_eval_splits is None:
        bank_splits = getattr(bank, "eval_splits", evaluate.DEFAULT_EVAL_SPLITS)
        if isinstance(bank_splits, (str, bytes)) or not isinstance(
            bank_splits, (tuple, list)
        ):
            raise TrainingError("banco inválido: eval_splits debe ser una lista")
        bank_splits = tuple(bank_splits)
        if not bank_splits:
            raise TrainingError("banco inválido: eval_splits no puede estar vacío")
        if "test" in bank_splits:
            raise TrainingError(
                "el banco incluye el split 'test' en eval_splits: reservado para T-17"
            )
        if any(item not in evaluate.EVAL_SPLITS for item in bank_splits):
            raise TrainingError("banco inválido: eval_splits contiene un split desconocido")
        resolved_eval_splits = bank_splits
    contract_payload, features_payload, thresholds_payload, ranking_payload = (
        _validate_inputs(contract_config, features_config, thresholds, ranking_config, taxonomy)
    )
    resolved_trained_at = resolve_trained_at(data_date, trained_at)
    commit_errors = schema.check_git_commit(git_commit, "git_commit")
    if commit_errors:
        raise TrainingError("linaje inválido: " + "; ".join(commit_errors))
    validation_today = _resolve_validation_today(today, data_date)
    ranking_weights = ranking_weights_from_config(ranking_payload)

    try:
        profiles = sorted(
            features.build_offer_profiles(list(offers), taxonomy),
            key=lambda profile: profile.job_id,
        )
        sections = embedding.build_model_sections(
            profiles,
            taxonomy=taxonomy,
            config=features_payload,
            backend=backend,
            ranking_weights=ranking_weights,
        )
    except features.FeaturesError as exc:
        raise TrainingError(str(exc)) from None

    if sections.get("taxonomy_version") != taxonomy.taxonomy_version:
        raise TrainingError("secciones incoherentes: taxonomy_version no coincide")
    if sections.get("features_version") != features_payload["features_version"]:
        raise TrainingError("secciones incoherentes: features_version no coincide")
    features_version = sections["features_version"]
    taxonomy_version = taxonomy.taxonomy_version
    embedding_dim = sections["embedding_dim"]
    seed = sections["seed"]
    resolved_backend = sections["backend"]
    scale = features_payload["embedding"]["scale"]
    k1 = features_payload["bm25"]["k1"]
    b = features_payload["bm25"]["b"]
    ranking_version = ranking_payload["ranking_version"]
    thresholds_version = thresholds_payload["thresholds_version"]
    schema_version = schema.SCHEMA_VERSION
    model = copy.deepcopy(sections["model"])

    date_digits = data_date.replace("-", "")
    base_fields = {
        "schema_version": schema_version,
        "model_version": f"v{date_digits}-00000000",
        "data_date": data_date,
        "trained_at": resolved_trained_at,
        "git_commit": git_commit,
        "taxonomy_version": taxonomy_version,
        "ranking_version": ranking_version,
        "thresholds_version": thresholds_version,
        "embedding_dim": embedding_dim,
        "seed": seed,
        "gate_status": GATE_STATUS_CHALLENGER,
        "gate_metrics": {},
        "model": model,
    }
    provisional = dict(base_fields)
    provisional["content_sha256"] = "0" * 64
    try:
        pre_outcome = evaluate.evaluate_bank(
            bank,
            provisional,
            taxonomy,
            thresholds_payload,
            splits=resolved_eval_splits,
        )
    except evaluate.EvaluationError as exc:
        raise TrainingError(str(exc)) from None
    gate_metrics = {
        key: value
        for key, value in pre_outcome.report["metrics"].items()
        if key != "determinism_ok"
    }
    if not gate_metrics or not all(
        schema.is_number(value) for value in gate_metrics.values()
    ):
        raise TrainingError("métricas de evaluación inválidas para gate_metrics")
    gate_metrics = {key: gate_metrics[key] for key in sorted(gate_metrics)}

    model_version = compute_model_version(
        schema_version=schema_version,
        data_date=data_date,
        git_commit=git_commit,
        taxonomy_version=taxonomy_version,
        features_version=features_version,
        ranking_version=ranking_version,
        thresholds_version=thresholds_version,
        embedding_dim=embedding_dim,
        seed=seed,
        backend=resolved_backend,
        bank_version=bank.bank_version,
        ranking_weights=ranking_weights,
        model=model,
        gate_metrics=gate_metrics,
    )
    artifact = dict(base_fields)
    artifact["model_version"] = model_version
    artifact["gate_metrics"] = gate_metrics
    content_sha256 = contract.content_hash(artifact)
    artifact["content_sha256"] = content_sha256
    try:
        artifact_bytes = contract.canonical_json_bytes(artifact)
    except (TypeError, ValueError):
        raise TrainingError("el artefacto candidato no es serializable como JSON") from None

    artifact_errors = contract.validate_artifact(
        artifact,
        contract_payload,
        raw_bytes=artifact_bytes,
        today=validation_today,
    )
    if artifact_errors:
        raise TrainingError(
            "artefacto candidato inválido: " + "; ".join(artifact_errors)
        )
    scan_errors = features.scan_forbidden_content(artifact, contract_payload)
    if scan_errors:
        raise TrainingError(
            "artefacto candidato con contenido prohibido: " + "; ".join(scan_errors)
        )

    try:
        outcome = evaluate.evaluate_bank(
            bank,
            artifact,
            taxonomy,
            thresholds_payload,
            splits=resolved_eval_splits,
        )
    except evaluate.EvaluationError as exc:
        raise TrainingError(str(exc)) from None
    report = outcome.report
    report_errors = schema.validate_eval_report(report)
    if report_errors:
        raise TrainingError(
            "informe de evaluación inválido: " + "; ".join(report_errors)
        )
    if contract.canonical_json_bytes(report["metrics"]) != contract.canonical_json_bytes(
        pre_outcome.report["metrics"]
    ):
        raise TrainingError("evaluación no determinista: las métricas cambiaron entre pasadas")
    report_scan = features.scan_forbidden_content(report, contract_payload)
    if report_scan:
        raise TrainingError(
            "informe de evaluación con contenido prohibido: " + "; ".join(report_scan)
        )
    report_bytes = contract.canonical_json_bytes(report)

    lineage = {
        "schema_version": schema_version,
        "data_date": data_date,
        "trained_at": resolved_trained_at,
        "git_commit": git_commit,
        "model_version": model_version,
        "content_sha256": content_sha256,
        "taxonomy_version": taxonomy_version,
        "features_version": features_version,
        "ranking_version": ranking_version,
        "thresholds_version": thresholds_version,
        "embedding_dim": embedding_dim,
        "seed": seed,
        "scale": scale,
        "backend": resolved_backend,
        "bank_version": bank.bank_version,
        "k1": k1,
        "b": b,
        "artifact_size_bytes": len(artifact_bytes),
    }
    params = build_tracking_params(lineage)
    return TrainingResult(
        artifact=artifact,
        artifact_bytes=artifact_bytes,
        report=report,
        report_bytes=report_bytes,
        params=params,
        metrics=dict(report["metrics"]),
        lineage=lineage,
        model_version=model_version,
        content_sha256=content_sha256,
        bank_version=bank.bank_version,
    )
