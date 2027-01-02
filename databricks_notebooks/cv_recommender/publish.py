"""Promotion gate and immutable publication for the CV recommender (spec 017, T-07).

Pure standard library and offline core: no network, Spark, SQL, Databricks CLI
or MLflow import lives at module level. The promotion gate compares candidate
metrics against the versioned thresholds (default ``config/thresholds_v2.json``,
legacy ``config/thresholds_v1.json``) and, when a champion exists, against the
champion metrics with the paired tolerance rule (``config/publish_v2.json`` /
``config/publish_v1.json``). Metrics with a ``min``
bound are higher-is-better, metrics with a ``max`` bound are lower-is-better
(``unknown_skill_rate``) and ``determinism_ok`` is mandatory true; the tolerance
is inclusive (``candidate >= champion - tolerance`` for higher-is-better and
``candidate <= champion + tolerance`` for lower-is-better, with a 1e-9
numerical epsilon to absorb IEEE rounding). A metric absent from the champion
(older metadata) is not a regression basis.

A candidate that passes the gate is published as an immutable versioned copy at
``gold/recommender_model/<version>/recommender.json`` plus ``meta.json`` (the
closed allowlist of ``contract_v1.json`` with hashes, freshness and metrics),
with a byte-identical public copy at ``${var.export_prefix}/recommender.json``
and a logical ``gold/recommender_model/latest.json`` pointer. The published
artifact is the candidate model with ``gate_status="promoted"`` and its
``content_sha256`` recomputed with ``contract.content_hash``; its
``model_version`` does not change because ``gate_status`` is not part of the
version hash. Never overwrite an existing version with different content
(``PublicationConflictError``); the same content is idempotent (existing bytes
are kept, no duplicate version is created) even when ``trained_at`` differs.
Rejected candidates and failures keep the champion and never update the public
copy or ``latest``. ``meta.json`` is never written next to the export.

Resolution of a champion (``load_champion_from_storage`` /
``load_champion_from_local_registry``) validates the referenced version, its
artifact/meta (or manifest), the ``content_sha256``, ``artifact_sha256`` and
``size_bytes`` cross-checks and the metric coherence between ``meta.metrics``
(or manifest metrics) and ``artifact.gate_metrics`` so an alias/pointer cannot
silently refer to a missing, corrupted or inconsistent version (verifier
INFO-2 / M-3). ``build_and_publish`` wraps training, tracking, gate,
publication and champion promotion fail-soft: it never propagates those
failures, returns ``degraded``/``rejected`` with a sanitized reason and
preserves the champion. Clock and storage are injectable.

Freshness: the contract rejects a ``data_date`` in the future relative to the
reference date. When ``today`` is omitted, the core resolves the real UTC date
(or the injected ``clock``), never the artifact's own ``data_date``; the
notebook wrapper passes the real UTC date explicitly (verifier M-1). Maximum
data age and freshness alerts remain in T-08. ``_validate_training_result``
also requires ``result.metrics`` to match ``result.report["metrics"]`` so the
gate and the published ``meta.json`` can never use different metrics (M-2).
"""
from __future__ import annotations

import copy
import datetime as dt
import hashlib
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Mapping, Protocol, Sequence

from cv_recommender import contract, evaluate, features, schema

PACKAGE_DIR = Path(__file__).resolve().parent
CONFIG_DIR = PACKAGE_DIR / "config"
# Since T-17 the default publication gate config is publish_v2 (paired with
# thresholds_v2); publish_v1 stays loadable for rollback and legacy tests.
PUBLISH_VERSION = "publish_v2"
PUBLISH_VERSIONS = ("publish_v1", "publish_v2")
PUBLISH_CONFIG_FILENAMES = {
    "publish_v1": "publish_v1.json",
    "publish_v2": "publish_v2.json",
}
PUBLISH_CONFIG_FILENAME = PUBLISH_CONFIG_FILENAMES[PUBLISH_VERSION]
THRESHOLDS_PUBLISH_VERSIONS = {
    "thresholds_v1": "publish_v1",
    "thresholds_v2": "publish_v2",
}
GATE_STATUS_PROMOTED = "promoted"
GATE_STATUS_REJECTED = "rejected"
GATE_STATUS_CHALLENGER = "challenger"
MODEL_FILENAME = "recommender.json"
META_FILENAME = "meta.json"
LATEST_FILENAME = "latest.json"
VERSION_TOKEN = "<version>"
EXPORT_PREFIX_TOKEN = "${var.export_prefix}"
PUBLISH_DIRECTIONS = ("higher_is_better", "lower_is_better", "must_be_true")
LATEST_KEYS = (
    "schema_version",
    "model_version",
    "gate_status",
    "content_sha256",
    "artifact_sha256",
    "size_bytes",
    "data_date",
    "trained_at",
    "git_commit",
    "taxonomy_version",
    "ranking_version",
    "thresholds_version",
)
_OUTCOME_STATUSES = ("published", "rejected", "degraded")
_LOCAL_MODELS_DIRNAME = "models"
_METRIC_EPSILON = 1e-9
_PATH_SEGMENT_RE = re.compile(r"^[A-Za-z0-9_][A-Za-z0-9_.-]*$")


class PublishError(ValueError):
    """Readable publication/gate error (user-facing message in Spanish)."""


class PublicationConflictError(PublishError):
    """Existing immutable version with different content or corrupt state."""


class StorageError(PublishError):
    """Readable storage adapter error (never echoes absolute paths)."""


class ChampionError(PublishError):
    """Invalid or corrupted champion pointer/version reference."""


class PublicationStorage(Protocol):
    """Injectable byte storage keyed by relative logical paths."""

    def exists(self, path: str) -> bool: ...

    def read_bytes(self, path: str) -> bytes: ...

    def write_bytes(self, path: str, data: bytes) -> None: ...


@dataclass(frozen=True)
class ChampionRecord:
    """Validated champion version used as the gate baseline."""

    version: str
    artifact: dict
    artifact_bytes: bytes
    meta: dict
    metrics: dict
    content_sha256: str
    artifact_sha256: str
    size_bytes: int
    data_date: str
    source: str = "latest"


@dataclass(frozen=True)
class GateDecision:
    """Promotion gate result and readable reasons."""

    passed: bool
    gate_status: str
    threshold_failures: tuple[str, ...]
    regressions: tuple[str, ...]
    champion_version: str | None
    candidate_version: str
    compared_metrics: tuple[str, ...]

    def to_dict(self) -> dict:
        return {
            "passed": self.passed,
            "gate_status": self.gate_status,
            "threshold_failures": list(self.threshold_failures),
            "regressions": list(self.regressions),
            "champion_version": self.champion_version,
            "candidate_version": self.candidate_version,
            "compared_metrics": list(self.compared_metrics),
        }


@dataclass(frozen=True)
class PublicationOutcome:
    """Immutable publication result (versioned, public copy and latest)."""

    model_version: str
    gate_status: str
    previous_version: str | None
    content_sha256: str
    artifact_sha256: str
    size_bytes: int
    version_created: bool
    public_updated: bool
    latest_updated: bool
    versioned_artifact_path: str
    versioned_meta_path: str
    public_artifact_path: str
    latest_path: str

    def to_dict(self) -> dict:
        return {
            "model_version": self.model_version,
            "gate_status": self.gate_status,
            "previous_version": self.previous_version,
            "content_sha256": self.content_sha256,
            "artifact_sha256": self.artifact_sha256,
            "size_bytes": self.size_bytes,
            "version_created": self.version_created,
            "public_updated": self.public_updated,
            "latest_updated": self.latest_updated,
            "versioned_artifact_path": self.versioned_artifact_path,
            "versioned_meta_path": self.versioned_meta_path,
            "public_artifact_path": self.public_artifact_path,
            "latest_path": self.latest_path,
        }


@dataclass(frozen=True)
class RollbackOutcome:
    """Result of republicating a versioned artifact as the public champion."""

    model_version: str
    gate_status: str
    previous_version: str | None
    content_sha256: str
    artifact_sha256: str
    size_bytes: int
    data_date: str
    public_updated: bool
    latest_updated: bool
    latest_recreated: bool
    alias_requested: bool
    alias_updated: bool
    alias_error: str | None
    versioned_artifact_path: str
    versioned_meta_path: str
    public_artifact_path: str
    latest_path: str

    def to_dict(self) -> dict:
        return {
            "model_version": self.model_version,
            "gate_status": self.gate_status,
            "previous_version": self.previous_version,
            "content_sha256": self.content_sha256,
            "artifact_sha256": self.artifact_sha256,
            "size_bytes": self.size_bytes,
            "data_date": self.data_date,
            "public_updated": self.public_updated,
            "latest_updated": self.latest_updated,
            "latest_recreated": self.latest_recreated,
            "alias_requested": self.alias_requested,
            "alias_updated": self.alias_updated,
            "alias_error": self.alias_error,
            "versioned_artifact_path": self.versioned_artifact_path,
            "versioned_meta_path": self.versioned_meta_path,
            "public_artifact_path": self.public_artifact_path,
            "latest_path": self.latest_path,
        }


@dataclass(frozen=True)
class BuildOutcome:
    """Fail-soft outcome of one training + tracking + gate + publication run."""

    status: str
    gate_status: str | None
    model_version: str | None
    reason: str | None
    decision: dict
    tracking: dict | None
    publication: dict | None
    champion_version: str | None
    champion_promoted: bool

    def to_dict(self) -> dict:
        return {
            "status": self.status,
            "gate_status": self.gate_status,
            "model_version": self.model_version,
            "reason": self.reason,
            "decision": copy.deepcopy(self.decision),
            "tracking": copy.deepcopy(self.tracking),
            "publication": copy.deepcopy(self.publication),
            "champion_version": self.champion_version,
            "champion_promoted": self.champion_promoted,
        }


# --- Configuration ---------------------------------------------------------
def _format_number(value: float) -> str:
    text = f"{float(value):.6f}".rstrip("0").rstrip(".")
    return text or "0"


def _clip_text(value: Any, limit: int = 120) -> str:
    text = " ".join(str(value).split())
    if len(text) <= limit:
        return text
    return text[: limit - 3].rstrip() + "..."


def _coerce_today(value: Any) -> dt.date:
    if isinstance(value, dt.datetime):
        if value.tzinfo is not None:
            value = value.astimezone(dt.timezone.utc)
        return value.date()
    if isinstance(value, dt.date):
        return value
    if isinstance(value, str):
        try:
            return dt.date.fromisoformat(value.strip())
        except ValueError:
            raise PublishError("today inválido: debe ser una fecha YYYY-MM-DD") from None
    raise PublishError("today inválido: debe ser una fecha YYYY-MM-DD")


def _utc_today() -> dt.date:
    return dt.datetime.now(dt.timezone.utc).date()


def _resolve_today(
    today: dt.date | dt.datetime | str | None = None,
    clock: Callable[[], Any] | None = None,
) -> dt.date:
    """Resolve the freshness reference date without vacuous defaults.

    An explicit ``today`` wins; otherwise the injected ``clock`` (or the real
    UTC date when no clock is injected) is used instead of the artifact's own
    ``data_date``. This keeps the "data_date must not be in the future" check
    active on the default path. Maximum-age warnings remain in T-08.
    """
    if today is not None:
        return _coerce_today(today)
    if clock is None:
        return _utc_today()
    try:
        value = clock()
    except Exception:
        raise PublishError("no se pudo resolver la fecha actual del reloj") from None
    return _coerce_today(value)


def _metrics_mapping_equal(left: Any, right: Any) -> bool:
    """Compare metric mappings with type-aware equality (bool vs numeric)."""
    if not isinstance(left, Mapping) or not isinstance(right, Mapping):
        return False
    if set(left) != set(right):
        return False
    for key in left:
        first = left[key]
        second = right[key]
        if isinstance(first, bool) or isinstance(second, bool):
            if type(first) is not type(second):
                return False
            if first != second:
                return False
            continue
        if schema.is_number(first) and schema.is_number(second):
            if float(first) != float(second):
                return False
            continue
        if first != second:
            return False
    return True


def _numeric_metrics_equal(left: Any, right: Any) -> bool:
    """Compare closed numeric metric mappings (gate_metrics/meta metrics)."""
    if not isinstance(left, Mapping) or not isinstance(right, Mapping):
        return False
    if set(left) != set(right):
        return False
    for key in left:
        first = left[key]
        second = right[key]
        if isinstance(first, bool) or isinstance(second, bool):
            return False
        if not schema.is_number(first) or not schema.is_number(second):
            return False
        if float(first) != float(second):
            return False
    return True


def _artifact_limit(config: Mapping[str, Any]) -> int:
    limits = config.get("limits") if isinstance(config, Mapping) else None
    if isinstance(limits, Mapping):
        value = limits.get("artifact_max_bytes")
        if schema.is_int(value) and value > 0:
            return value
    return 2_097_152


def _validate_comparison_rule(
    metric: str,
    rule: Any,
    thresholds_config: Mapping[str, Any],
    prefix: str,
) -> list[str]:
    if not isinstance(rule, dict):
        return [f"{prefix}: debe ser un objeto JSON"]
    errors: list[str] = []
    for key in ("direction", "tolerance"):
        if key not in rule:
            errors.append(f"{prefix}.{key}: campo obligatorio ausente")
    for key in rule:
        if key not in ("direction", "tolerance"):
            errors.append(f"{prefix}.{key}: campo no permitido")
    direction = rule.get("direction")
    if "direction" in rule and direction not in PUBLISH_DIRECTIONS:
        errors.append(
            f"{prefix}.direction: debe ser higher_is_better, lower_is_better o must_be_true"
        )
    tolerance = rule.get("tolerance")
    if "tolerance" in rule and (
        not schema.is_number(tolerance) or tolerance < 0 or tolerance > 1
    ):
        errors.append(f"{prefix}.tolerance: debe ser un número finito entre 0 y 1")
    threshold_rule = (
        thresholds_config.get("metric_bounds", {}).get(metric)
        if isinstance(thresholds_config, Mapping)
        else None
    )
    if not isinstance(threshold_rule, Mapping):
        return errors
    if metric == "determinism_ok" or "equals" in threshold_rule:
        if direction != "must_be_true":
            errors.append(f"{prefix}.direction: debe ser must_be_true para {metric}")
        if schema.is_number(tolerance) and tolerance != 0:
            errors.append(f"{prefix}.tolerance: debe ser 0 para {metric}")
        return errors
    has_min = "min" in threshold_rule
    has_max = "max" in threshold_rule
    expected = None
    if has_min and not has_max:
        expected = "higher_is_better"
    elif has_max and not has_min:
        expected = "lower_is_better"
    if expected is not None and direction != expected:
        errors.append(
            f"{prefix}.direction: debe ser {expected} según metric_bounds de {metric}"
        )
    if direction == "must_be_true":
        errors.append(f"{prefix}.direction: must_be_true solo se admite para determinism_ok")
    return errors


def validate_publish_config(
    payload: Any,
    thresholds_config: Mapping[str, Any] | None = None,
    source: str = PUBLISH_CONFIG_FILENAME,
) -> list[str]:
    """Validate the versioned publication gate configuration."""
    if not isinstance(payload, dict):
        return [f"{source}: debe ser un objeto JSON"]
    thresholds = (
        thresholds_config
        if thresholds_config is not None
        else evaluate.get_default_thresholds_config()
    )
    threshold_errors = evaluate.validate_thresholds_config(thresholds)
    if threshold_errors:
        return [f"{source}: umbrales inválidos: " + "; ".join(threshold_errors)]
    errors: list[str] = []
    for key in ("publish_version", "champion_comparison"):
        if key not in payload:
            errors.append(f"{source}.{key}: campo obligatorio ausente")
    for key in payload:
        if key not in ("publish_version", "champion_comparison"):
            errors.append(f"{source}.{key}: campo no permitido")
    publish_version = payload.get("publish_version")
    if "publish_version" in payload and publish_version not in PUBLISH_VERSIONS:
        errors.append(
            f"{source}.publish_version: versión no soportada "
            f"(usa {', '.join(PUBLISH_VERSIONS)})"
        )
    elif "publish_version" in payload:
        thresholds_version = thresholds.get("thresholds_version")
        expected_publish = THRESHOLDS_PUBLISH_VERSIONS.get(thresholds_version)
        if expected_publish is not None and publish_version != expected_publish:
            errors.append(
                f"{source}.publish_version: debe ser '{expected_publish}' para "
                f"'{thresholds_version}'"
            )
    comparison = payload.get("champion_comparison")
    expected_metrics = set(thresholds["metric_bounds"])
    if "champion_comparison" in payload:
        if not isinstance(comparison, dict):
            errors.append(f"{source}.champion_comparison: debe ser un objeto JSON")
        else:
            for metric in sorted(expected_metrics):
                if metric not in comparison:
                    errors.append(
                        f"{source}.champion_comparison.{metric}: campo obligatorio ausente"
                    )
            for metric in comparison:
                if metric not in expected_metrics:
                    errors.append(
                        f"{source}.champion_comparison.{metric}: métrica no permitida"
                    )
                else:
                    errors.extend(
                        _validate_comparison_rule(
                            metric,
                            comparison[metric],
                            thresholds,
                            f"{source}.champion_comparison.{metric}",
                        )
                    )
    if not errors:
        scan_errors = features.scan_forbidden_content(payload)
        errors.extend(f"{source}: {error}" for error in scan_errors)
    return errors


def load_publish_config(
    config_dir: Path | str | None = None,
    thresholds: Mapping[str, Any] | None = None,
    publish_version: str | None = None,
) -> dict:
    """Load and validate a versioned publish config using strict JSON.

    When ``publish_version`` is omitted, a valid ``thresholds`` config selects
    its paired publish version (v1/v1, v2/v2); otherwise the bundled default
    (``publish_v2``) is used. Unknown versions are rejected.
    """
    if publish_version is None:
        thresholds_version = (
            thresholds.get("thresholds_version")
            if isinstance(thresholds, Mapping)
            else None
        )
        publish_version = THRESHOLDS_PUBLISH_VERSIONS.get(
            thresholds_version, PUBLISH_VERSION
        )
    if publish_version not in PUBLISH_VERSIONS:
        raise PublishError(
            "publish_version no soportada: usa " + " o ".join(PUBLISH_VERSIONS)
        )
    base = Path(config_dir) if config_dir is not None else CONFIG_DIR
    filename = PUBLISH_CONFIG_FILENAMES[publish_version]
    path = base / filename
    try:
        text = path.read_text(encoding="utf-8-sig")
    except OSError as exc:
        reason = exc.strerror or "error de lectura"
        raise PublishError(f"no se pudo leer {filename}: {reason}") from None
    try:
        payload = contract.loads_strict(text)
    except ValueError:
        raise PublishError(f"{filename}: JSON no válido") from None
    errors = validate_publish_config(payload, thresholds, filename)
    if errors:
        raise PublishError("; ".join(errors))
    if payload.get("publish_version") != publish_version:
        raise PublishError(
            f"{filename}.publish_version: el fichero declara "
            f"'{payload.get('publish_version')}' y se esperaba '{publish_version}'"
        )
    return payload


# --- Paths and storage -----------------------------------------------------
def _validate_relative_path(path: Any, label: str = "ruta") -> str:
    if not isinstance(path, str) or not path.strip():
        raise PublishError(f"{label} inválida")
    if (
        path.startswith("/")
        or "\\" in path
        or ":" in path
        or "\n" in path
        or "\r" in path
        or path != path.strip()
    ):
        raise PublishError(f"{label} inválida")
    segments = path.split("/")
    if any(
        not segment
        or segment in (".", "..")
        or ".." in segment
        or not _PATH_SEGMENT_RE.fullmatch(segment)
        for segment in segments
    ):
        raise PublishError(f"{label} inválida")
    return path


def _validate_version(version: Any, config: Mapping[str, Any]) -> str:
    pattern = (
        config.get("model_version_pattern", schema.MODEL_VERSION_RE.pattern)
        if isinstance(config, Mapping)
        else schema.MODEL_VERSION_RE.pattern
    )
    if not isinstance(version, str) or not re.fullmatch(str(pattern), version):
        raise PublishError("versión de modelo inválida")
    return version


def normalize_export_prefix(export_prefix: Any) -> str:
    """Validate and normalize the export prefix (relative path)."""
    if not isinstance(export_prefix, str) or not export_prefix.strip():
        raise PublishError("export_prefix inválido")
    value = export_prefix.strip()
    return _validate_relative_path(value, "export_prefix")


def _substitute(template: Any, replacements: Mapping[str, str], label: str) -> str:
    if not isinstance(template, str) or not template:
        raise PublishError(f"configuración de publicación inválida: {label}")
    result = template
    for token, value in replacements.items():
        if token not in result:
            raise PublishError(
                f"configuración de publicación inválida: {label} no contiene {token}"
            )
        result = result.replace(token, value)
    if "<" in result or ">" in result or "$" in result or "{" in result:
        raise PublishError(
            f"configuración de publicación inválida: {label} tiene marcadores sin sustituir"
        )
    return _validate_relative_path(result, label)


def versioned_artifact_path(config: Mapping[str, Any], version: str) -> str:
    _validate_version(version, config)
    return _substitute(
        config.get("versioned_artifact_path"),
        {VERSION_TOKEN: version},
        "versioned_artifact_path",
    )


def versioned_meta_path(config: Mapping[str, Any], version: str) -> str:
    _validate_version(version, config)
    return _substitute(
        config.get("versioned_meta_path"),
        {VERSION_TOKEN: version},
        "versioned_meta_path",
    )


def public_artifact_path(config: Mapping[str, Any], export_prefix: str) -> str:
    prefix = normalize_export_prefix(export_prefix)
    return _substitute(
        config.get("public_artifact_path"),
        {EXPORT_PREFIX_TOKEN: prefix},
        "public_artifact_path",
    )


def latest_path(config: Mapping[str, Any]) -> str:
    template = config.get("versioned_artifact_path") if isinstance(config, Mapping) else None
    if not isinstance(template, str) or VERSION_TOKEN not in template:
        raise PublishError(
            "configuración de publicación inválida: versioned_artifact_path"
        )
    prefix = template.split(VERSION_TOKEN, 1)[0].strip("/")
    prefix = _validate_relative_path(prefix, "versioned_artifact_path")
    return f"{prefix}/{LATEST_FILENAME}"


class FileSystemPublicationStorage:
    """Local-directory storage for offline tests and local runs.

    Error messages never include the root path or absolute paths.
    """

    def __init__(self, root: Path | str):
        if root is None or (isinstance(root, str) and not root.strip()):
            raise StorageError("directorio de publicación inválido")
        try:
            self.root = Path(root)
        except TypeError:
            raise StorageError("directorio de publicación inválido") from None

    def _resolve(self, path: str) -> Path:
        relative = _validate_relative_path(path, "ruta de publicación")
        return self.root.joinpath(*relative.split("/"))

    def exists(self, path: str) -> bool:
        try:
            return self._resolve(path).is_file()
        except OSError:
            return False

    def read_bytes(self, path: str) -> bytes:
        target = self._resolve(path)
        try:
            return target.read_bytes()
        except OSError:
            raise StorageError(f"no se pudo leer {path}") from None

    def write_bytes(self, path: str, data: bytes) -> None:
        target = self._resolve(path)
        if not isinstance(data, (bytes, bytearray)):
            raise StorageError(f"datos inválidos para {path}")
        try:
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(bytes(data))
        except OSError:
            raise StorageError(f"no se pudo escribir {path}") from None


# --- Latest pointer --------------------------------------------------------
def validate_latest_pointer(
    payload: Any, config: Mapping[str, Any], source: str = LATEST_FILENAME
) -> list[str]:
    """Validate the logical ``latest.json`` pointer and return findings."""
    if not isinstance(payload, dict):
        return [f"{source}: debe ser un objeto JSON"]
    errors: list[str] = []
    for key in LATEST_KEYS:
        if key not in payload:
            errors.append(f"{source}.{key}: campo obligatorio ausente")
    for key in payload:
        if key not in LATEST_KEYS:
            errors.append(f"{source}.{key}: campo no permitido")
    if "schema_version" in payload:
        if (
            not schema.is_int(payload["schema_version"])
            or payload["schema_version"] != schema.SCHEMA_VERSION
        ):
            errors.append(f"{source}.schema_version: debe ser el entero {schema.SCHEMA_VERSION}")
    if "model_version" in payload:
        try:
            _validate_version(payload["model_version"], config)
        except PublishError:
            errors.append(f"{source}.model_version: formato esperado vYYYYMMDD-xxxxxxxx")
    if "gate_status" in payload and payload["gate_status"] != GATE_STATUS_PROMOTED:
        errors.append(f"{source}.gate_status: debe ser '{GATE_STATUS_PROMOTED}'")
    for key in ("content_sha256", "artifact_sha256"):
        if key in payload:
            errors.extend(schema.check_sha256(payload[key], f"{source}.{key}"))
    if "size_bytes" in payload:
        size = payload["size_bytes"]
        if not schema.is_int(size) or size <= 0:
            errors.append(f"{source}.size_bytes: debe ser un entero > 0")
        else:
            limit = _artifact_limit(config)
            if size > limit:
                errors.append(f"{source}.size_bytes: supera el presupuesto del artefacto")
    if "data_date" in payload:
        errors.extend(schema.check_date(payload["data_date"], f"{source}.data_date"))
    if "trained_at" in payload:
        errors.extend(
            schema.check_timestamp_utc(payload["trained_at"], f"{source}.trained_at")
        )
    if "git_commit" in payload:
        errors.extend(
            schema.check_git_commit(payload["git_commit"], f"{source}.git_commit")
        )
    for key in ("taxonomy_version", "ranking_version", "thresholds_version"):
        if key in payload:
            errors.extend(schema.check_string(payload[key], f"{source}.{key}"))
    scan_errors = features.scan_forbidden_content(payload)
    errors.extend(f"{source}: {error}" for error in scan_errors)
    return errors


def build_latest(meta: Mapping[str, Any], config: Mapping[str, Any]) -> dict:
    """Build and validate the logical latest pointer from ``meta``."""
    if not isinstance(meta, Mapping):
        raise PublishError("meta inválido para el puntero latest")
    payload = {key: meta.get(key) for key in LATEST_KEYS}
    errors = validate_latest_pointer(payload, config)
    if errors:
        raise PublishError("puntero latest inválido: " + "; ".join(errors))
    return payload


# --- Champion resolution (validated, INFO-2) -------------------------------
def _parse_json_bytes(data: bytes, label: str) -> Any:
    try:
        text = bytes(data).decode("utf-8")
    except (TypeError, UnicodeError):
        raise PublishError(f"{label}: no es UTF-8 válido") from None
    try:
        return contract.loads_strict(text)
    except ValueError:
        raise PublishError(f"{label}: JSON no válido") from None


def _published_pair_errors(
    artifact: Any,
    meta: Any,
    artifact_bytes: bytes,
    config: Mapping[str, Any],
    today: dt.date | dt.datetime | str | None,
) -> list[str]:
    errors = contract.validate_pair(artifact, meta, artifact_bytes, config, today=today)
    errors.extend(schema.validate_model_artifact_meta(meta))
    errors.extend(features.scan_forbidden_content(meta))
    if isinstance(artifact, dict) and isinstance(meta, dict):
        if not _numeric_metrics_equal(artifact.get("gate_metrics"), meta.get("metrics")):
            errors.append(
                "coherencia: metrics de meta.json no coincide con gate_metrics del artefacto"
            )
    if not errors and isinstance(artifact, dict) and isinstance(meta, dict):
        if artifact.get("gate_status") != GATE_STATUS_PROMOTED:
            errors.append(
                "artifact.gate_status: una versión publicada debe estar promovida"
            )
        elif meta.get("gate_status") != GATE_STATUS_PROMOTED:
            errors.append("meta.gate_status: una versión publicada debe estar promovida")
        elif artifact.get("gate_status") != meta.get("gate_status"):
            errors.append(
                "coherencia: gate_status del artefacto y de meta.json no coincide"
            )
    return errors


def _format_validation_errors(prefix: str, errors: Sequence[str]) -> str:
    shown = [error for error in list(errors)[:6] if isinstance(error, str)]
    return prefix + (": " + "; ".join(shown) if shown else "")


def _champion_from_pair(
    version: str,
    artifact: Any,
    meta: Any,
    artifact_bytes: bytes,
    config: Mapping[str, Any],
    *,
    today: dt.date | dt.datetime | str | None,
    source: str,
    label: str = "versión campeona inválida",
) -> ChampionRecord:
    errors = _published_pair_errors(artifact, meta, artifact_bytes, config, today)
    if errors:
        raise ChampionError(_format_validation_errors(label, errors))
    assert isinstance(artifact, dict) and isinstance(meta, dict)
    if artifact.get("model_version") != version or meta.get("model_version") != version:
        raise ChampionError(f"{label}: model_version no coincide con la versión")
    artifact_hash = hashlib.sha256(artifact_bytes).hexdigest()
    if meta.get("content_sha256") != artifact.get("content_sha256"):
        raise ChampionError(f"{label}: content_sha256 incoherente")
    if meta.get("artifact_sha256") != artifact_hash:
        raise ChampionError(f"{label}: artifact_sha256 incoherente")
    if meta.get("size_bytes") != len(artifact_bytes):
        raise ChampionError(f"{label}: size_bytes incoherente")
    metrics = meta.get("metrics")
    if not isinstance(metrics, dict) or not metrics:
        raise ChampionError(f"{label}: metrics ausente")
    gate_metrics = artifact.get("gate_metrics")
    if not _numeric_metrics_equal(gate_metrics, metrics):
        raise ChampionError(
            f"{label}: metrics de meta.json no coincide con gate_metrics"
        )
    return ChampionRecord(
        version=version,
        artifact=artifact,
        artifact_bytes=bytes(artifact_bytes),
        meta=meta,
        metrics=dict(metrics),
        content_sha256=meta["content_sha256"],
        artifact_sha256=meta["artifact_sha256"],
        size_bytes=meta["size_bytes"],
        data_date=meta["data_date"],
        source=source,
    )


def load_champion_from_storage(
    storage: PublicationStorage,
    config: Mapping[str, Any],
    *,
    today: dt.date | dt.datetime | str | None = None,
    clock: Callable[[], Any] | None = None,
) -> ChampionRecord | None:
    """Resolve ``latest.json`` to a validated champion version (or ``None``).

    A missing ``latest.json`` means there is no champion. If the pointer exists
    but its version, artifact or meta is missing, invalid or incoherent
    (``content_sha256``/``artifact_sha256``/``size_bytes``/freshness/metrics),
    a ``ChampionError`` is raised instead of treating the champion as absent.
    Freshness uses the real/indicated/injected UTC date, never the pointer's
    own ``data_date``.
    """
    latest_rel = latest_path(config)
    if not storage.exists(latest_rel):
        return None
    pointer = _parse_json_bytes(storage.read_bytes(latest_rel), LATEST_FILENAME)
    pointer_errors = validate_latest_pointer(pointer, config)
    if pointer_errors:
        raise ChampionError(
            _format_validation_errors("puntero latest inválido", pointer_errors)
        )
    version = pointer["model_version"]
    artifact_rel = versioned_artifact_path(config, version)
    meta_rel = versioned_meta_path(config, version)
    if not storage.exists(artifact_rel) or not storage.exists(meta_rel):
        raise ChampionError(
            "la versión referida por latest no existe o está incompleta"
        )
    artifact_bytes = storage.read_bytes(artifact_rel)
    meta_bytes = storage.read_bytes(meta_rel)
    artifact = _parse_json_bytes(artifact_bytes, MODEL_FILENAME)
    meta = _parse_json_bytes(meta_bytes, META_FILENAME)
    resolved_today = _resolve_today(today, clock)
    record = _champion_from_pair(
        version,
        artifact,
        meta,
        artifact_bytes,
        config,
        today=resolved_today,
        source="latest",
    )
    for key in (
        "content_sha256",
        "artifact_sha256",
        "size_bytes",
        "data_date",
        "trained_at",
        "git_commit",
        "schema_version",
        "taxonomy_version",
        "ranking_version",
        "thresholds_version",
        "gate_status",
    ):
        if pointer.get(key) != meta.get(key):
            raise ChampionError(
                f"el puntero latest no coincide con la versión publicada ({key})"
            )
    return record


def load_champion_from_local_registry(
    registry: Any,
    model_name: str,
    config: Mapping[str, Any],
    *,
    alias: str = GATE_STATUS_CHALLENGER,
    today: dt.date | dt.datetime | str | None = None,
    clock: Callable[[], Any] | None = None,
) -> ChampionRecord:
    """Resolve a local fallback alias to a validated version (INFO-2).

    Uses the ``LocalArtifactRegistry`` public API (``load_alias`` /
    ``load_manifest``) and then verifies the referenced artifact exists and
    that ``content_sha256``, ``artifact_sha256``, ``size_bytes``, version,
    freshness and manifest metrics agree with the pointer, manifest and
    artifact ``gate_metrics``.
    """
    try:
        pointer = registry.load_alias(model_name, alias)
        version = pointer["version"]
        manifest = registry.load_manifest(model_name, version)
    except Exception:
        raise ChampionError("no se pudo resolver el alias local del registro") from None
    try:
        _validate_version(version, config)
        artifact_path = (
            Path(registry.root)
            / _LOCAL_MODELS_DIRNAME
            / model_name
            / version
            / MODEL_FILENAME
        )
        artifact_bytes = artifact_path.read_bytes()
    except (OSError, PublishError):
        raise ChampionError("la versión referida por el alias local no existe") from None
    artifact = _parse_json_bytes(artifact_bytes, MODEL_FILENAME)
    if not isinstance(artifact, dict) or not isinstance(manifest, dict):
        raise ChampionError("versión local inválida")
    resolved_today = _resolve_today(today, clock)
    errors = contract.validate_artifact(
        artifact, config, raw_bytes=artifact_bytes, today=resolved_today
    )
    errors.extend(features.scan_forbidden_content(artifact))
    if errors:
        raise ChampionError(_format_validation_errors("versión local inválida", errors))
    artifact_hash = hashlib.sha256(artifact_bytes).hexdigest()
    checks = (
        (
            "model_version",
            artifact.get("model_version") == version
            and manifest.get("version") == version
            and pointer.get("version") == version,
        ),
        (
            "content_sha256",
            artifact.get("content_sha256")
            == manifest.get("content_sha256")
            == pointer.get("content_sha256"),
        ),
        (
            "artifact_sha256",
            artifact_hash
            == manifest.get("artifact_sha256")
            == pointer.get("artifact_sha256"),
        ),
        (
            "size_bytes",
            len(artifact_bytes)
            == manifest.get("size_bytes")
            == pointer.get("size_bytes"),
        ),
        (
            "data_date",
            artifact.get("data_date")
            == manifest.get("data_date")
            == pointer.get("data_date"),
        ),
        (
            "git_commit",
            artifact.get("git_commit")
            == manifest.get("git_commit")
            == pointer.get("git_commit"),
        ),
    )
    for label, ok in checks:
        if not ok:
            raise ChampionError(
                f"la versión del alias local no coincide con su manifiesto ({label})"
            )
    metrics = manifest.get("metrics")
    if not isinstance(metrics, dict) or not metrics:
        raise ChampionError("versión local inválida: metrics ausente")
    manifest_gate_metrics = {
        key: value
        for key, value in metrics.items()
        if key not in ("determinism_ok", "artifact_size_bytes")
    }
    if not _numeric_metrics_equal(artifact.get("gate_metrics"), manifest_gate_metrics):
        raise ChampionError(
            "versión local inválida: metrics del manifiesto no coincide con gate_metrics"
        )
    return ChampionRecord(
        version=version,
        artifact=artifact,
        artifact_bytes=bytes(artifact_bytes),
        meta=manifest,
        metrics=dict(metrics),
        content_sha256=manifest["content_sha256"],
        artifact_sha256=manifest["artifact_sha256"],
        size_bytes=manifest["size_bytes"],
        data_date=manifest["data_date"],
        source="local_alias",
    )


# --- Gate ------------------------------------------------------------------
def assess_gate(
    metrics: Mapping[str, Any],
    thresholds_config: Mapping[str, Any],
    publish_config: Mapping[str, Any],
    *,
    candidate_version: str,
    champion: ChampionRecord | None = None,
) -> GateDecision:
    """Apply versioned thresholds and the champion comparison tolerance rule."""
    thresholds_errors = evaluate.validate_thresholds_config(thresholds_config)
    if thresholds_errors:
        raise PublishError("umbrales inválidos: " + "; ".join(thresholds_errors))
    publish_errors = validate_publish_config(publish_config, thresholds_config)
    if publish_errors:
        raise PublishError("configuración de publicación inválida: " + "; ".join(publish_errors))
    if not isinstance(metrics, Mapping):
        raise PublishError("métricas del candidato inválidas: debe ser un objeto JSON")
    try:
        threshold_failures = evaluate.check_thresholds(metrics, thresholds_config)
    except evaluate.EvaluationError as exc:
        raise PublishError(str(exc)) from None
    comparison = publish_config["champion_comparison"]
    champion_metrics = champion.metrics if champion is not None else {}
    regressions: list[str] = []
    compared: list[str] = []
    for metric in sorted(comparison):
        rule = comparison[metric]
        direction = rule["direction"]
        tolerance = float(rule["tolerance"])
        if metric not in metrics:
            # Thresholds already declare the candidate metric as missing.
            continue
        candidate_value = metrics[metric]
        if direction == "must_be_true":
            # Mandatory via thresholds equals true; champion comparison does
            # not apply to this gate condition.
            if candidate_value not in (True, 1):
                regressions.append(f"{metric}: debe ser true")
            continue
        if not isinstance(champion_metrics, Mapping) or metric not in champion_metrics:
            # A metric absent from older champion metadata is not a regression.
            continue
        if champion is None:
            continue
        champion_value = champion_metrics[metric]
        if not schema.is_number(candidate_value) or not schema.is_number(champion_value):
            regressions.append(f"{metric}: valor no numérico o no finito")
            continue
        compared.append(metric)
        candidate_number = float(candidate_value)
        champion_number = float(champion_value)
        if direction == "higher_is_better":
            if candidate_number < champion_number - tolerance - _METRIC_EPSILON:
                regressions.append(
                    f"{metric}: candidato {_format_number(candidate_number)} < "
                    f"campeón {_format_number(champion_number)} - "
                    f"tolerancia {_format_number(tolerance)}"
                )
        elif direction == "lower_is_better":
            if candidate_number > champion_number + tolerance + _METRIC_EPSILON:
                regressions.append(
                    f"{metric}: candidato {_format_number(candidate_number)} > "
                    f"campeón {_format_number(champion_number)} + "
                    f"tolerancia {_format_number(tolerance)}"
                )
        else:
            raise PublishError(f"dirección de comparación no soportada: {metric}")
    passed = not threshold_failures and not regressions
    return GateDecision(
        passed=passed,
        gate_status=GATE_STATUS_PROMOTED if passed else GATE_STATUS_REJECTED,
        threshold_failures=tuple(threshold_failures),
        regressions=tuple(regressions),
        champion_version=champion.version if champion is not None else None,
        candidate_version=candidate_version,
        compared_metrics=tuple(compared),
    )


# --- Immutable publication -------------------------------------------------
def _validate_training_result(result: Any) -> None:
    for attribute in (
        "artifact",
        "artifact_bytes",
        "report",
        "metrics",
        "model_version",
        "content_sha256",
    ):
        if not hasattr(result, attribute):
            raise PublishError("resultado de entrenamiento inválido")
    if (
        not isinstance(result.artifact, Mapping)
        or not isinstance(result.report, Mapping)
        or not isinstance(result.metrics, Mapping)
    ):
        raise PublishError("resultado de entrenamiento inválido")
    if not isinstance(result.artifact_bytes, (bytes, bytearray)):
        raise PublishError("resultado de entrenamiento inválido: artefacto no binario")
    report_errors = schema.validate_eval_report(result.report)
    if report_errors:
        raise PublishError(
            "informe de evaluación inválido: " + "; ".join(report_errors[:6])
        )
    if not _metrics_mapping_equal(
        dict(result.metrics), result.report.get("metrics")
    ):
        raise PublishError(
            "resultado de entrenamiento incoherente: metrics no coincide con el informe de evaluación"
        )
    report_numeric_metrics = _numeric_report_metrics(result)
    if not _numeric_metrics_equal(
        result.artifact.get("gate_metrics"), report_numeric_metrics
    ):
        raise PublishError(
            "resultado de entrenamiento incoherente: gate_metrics no coincide con las métricas numéricas del informe"
        )
    expected_hash = contract.content_hash(dict(result.artifact))
    if result.content_sha256 != expected_hash:
        raise PublishError("artefacto candidato inválido: content_sha256 incoherente")
    if result.report.get("model_version") != result.model_version:
        raise PublishError("informe de evaluación incoherente con la versión del modelo")
    if result.artifact.get("model_version") != result.model_version:
        raise PublishError("artefacto candidato incoherente con la versión del modelo")


def build_published_artifact(
    result: Any,
    config: Mapping[str, Any],
    *,
    today: dt.date | dt.datetime | str | None = None,
    clock: Callable[[], Any] | None = None,
) -> tuple[dict, bytes]:
    """Return the promoted artifact (``gate_status="promoted"``) and its bytes.

    Freshness uses the real/injected UTC date when ``today`` is omitted so a
    future ``data_date`` is rejected on the default path; maximum-age alerts
    belong to T-08. ``model_version``/``content_sha256`` semantics are not
    changed by the freshness check.
    """
    _validate_training_result(result)
    resolved_today = _resolve_today(today, clock)
    published = copy.deepcopy(dict(result.artifact))
    published["gate_status"] = GATE_STATUS_PROMOTED
    published["content_sha256"] = contract.content_hash(published)
    try:
        artifact_bytes = contract.canonical_json_bytes(published)
    except (TypeError, ValueError):
        raise PublishError("el artefacto promovido no es serializable como JSON") from None
    errors = contract.validate_artifact(
        published, config, raw_bytes=artifact_bytes, today=resolved_today
    )
    errors.extend(features.scan_forbidden_content(published))
    if errors:
        raise PublishError(
            _format_validation_errors("artefacto promovido inválido", errors)
        )
    return published, artifact_bytes


def _numeric_report_metrics(result: Any) -> dict:
    report = result.report
    report_errors = schema.validate_eval_report(report)
    if report_errors:
        raise PublishError("informe de evaluación inválido: " + "; ".join(report_errors[:6]))
    raw_metrics = report.get("metrics")
    if not isinstance(raw_metrics, Mapping):
        raise PublishError("métricas del informe inválidas")
    metrics: dict[str, float] = {}
    for key in sorted(raw_metrics):
        value = raw_metrics[key]
        if key == "determinism_ok":
            continue
        if not schema.is_number(value):
            raise PublishError(f"métrica no numérica en el informe: {key}")
        metrics[key] = value
    if not metrics:
        raise PublishError("el informe no declara métricas numéricas")
    return metrics


def build_meta(
    result: Any,
    artifact: Mapping[str, Any],
    artifact_bytes: bytes,
    config: Mapping[str, Any],
    *,
    previous_version: str | None = None,
    today: dt.date | dt.datetime | str | None = None,
    clock: Callable[[], Any] | None = None,
) -> dict:
    """Build and validate ``meta.json`` for a promoted artifact."""
    _validate_training_result(result)
    if previous_version is not None:
        _validate_version(previous_version, config)
    resolved_today = _resolve_today(today, clock)
    meta = {
        "schema_version": artifact.get("schema_version"),
        "model_version": artifact.get("model_version"),
        "data_date": artifact.get("data_date"),
        "trained_at": artifact.get("trained_at"),
        "git_commit": artifact.get("git_commit"),
        "taxonomy_version": artifact.get("taxonomy_version"),
        "ranking_version": artifact.get("ranking_version"),
        "thresholds_version": artifact.get("thresholds_version"),
        "embedding_dim": artifact.get("embedding_dim"),
        "seed": artifact.get("seed"),
        "artifact_sha256": hashlib.sha256(artifact_bytes).hexdigest(),
        "content_sha256": artifact.get("content_sha256"),
        "size_bytes": len(artifact_bytes),
        "gate_status": GATE_STATUS_PROMOTED,
        "metrics": _numeric_report_metrics(result),
        "previous_version": previous_version,
    }
    errors = contract.validate_pair(
        dict(artifact), meta, artifact_bytes, config, today=resolved_today
    )
    errors.extend(schema.validate_model_artifact_meta(meta))
    errors.extend(features.scan_forbidden_content(meta))
    if errors:
        raise PublishError(_format_validation_errors("meta.json inválido", errors))
    return meta


def _write_verified(storage: PublicationStorage, path: str, data: bytes) -> None:
    try:
        storage.write_bytes(path, data)
        written = storage.read_bytes(path)
    except PublishError:
        raise
    except Exception:
        raise StorageError(f"no se pudo escribir {path}") from None
    if bytes(written) != bytes(data):
        raise StorageError(f"la escritura de {path} no coincide con los bytes esperados")


def publish_versioned(
    result: Any,
    *,
    storage: PublicationStorage,
    config: Mapping[str, Any],
    export_prefix: str,
    previous_version: str | None = None,
    today: dt.date | dt.datetime | str | None = None,
    clock: Callable[[], Any] | None = None,
) -> PublicationOutcome:
    """Publish the promoted artifact, its meta, the public copy and ``latest``.

    Idempotent by content: if the version already exists with the same
    ``content_sha256``, existing bytes are kept (even if only ``trained_at``
    differs) and no duplicate is created. A different ``content_sha256`` for
    the same version raises ``PublicationConflictError`` without overwriting.
    Freshness resolves ``today=None`` through the real/injected UTC clock, not
    through the artifact ``data_date``.
    """
    _validate_training_result(result)
    version = _validate_version(result.model_version, config)
    resolved_today = _resolve_today(today, clock)
    published_artifact, published_bytes = build_published_artifact(
        result, config, today=resolved_today
    )
    meta = build_meta(
        result,
        published_artifact,
        published_bytes,
        config,
        previous_version=previous_version,
        today=resolved_today,
    )
    artifact_rel = versioned_artifact_path(config, version)
    meta_rel = versioned_meta_path(config, version)
    public_rel = public_artifact_path(config, export_prefix)
    latest_rel = latest_path(config)

    artifact_exists = storage.exists(artifact_rel)
    meta_exists = storage.exists(meta_rel)
    if artifact_exists != meta_exists:
        raise PublicationConflictError(
            f"la versión {version} está incompleta en la publicación"
        )
    if artifact_exists:
        existing_artifact_bytes = storage.read_bytes(artifact_rel)
        existing_meta_bytes = storage.read_bytes(meta_rel)
        existing_artifact = _parse_json_bytes(existing_artifact_bytes, MODEL_FILENAME)
        existing_meta = _parse_json_bytes(existing_meta_bytes, META_FILENAME)
        errors = _published_pair_errors(
            existing_artifact, existing_meta, existing_artifact_bytes, config, resolved_today
        )
        if errors:
            raise PublicationConflictError(
                _format_validation_errors(
                    f"la versión {version} existente está corrupta o incompleta", errors
                )
            )
        if existing_artifact.get("model_version") != version:
            raise PublicationConflictError(
                f"la versión {version} existente declara otra versión"
            )
        if existing_artifact.get("content_sha256") != published_artifact["content_sha256"]:
            raise PublicationConflictError(
                f"la versión {version} ya existe con contenido distinto"
            )
        final_artifact_bytes = bytes(existing_artifact_bytes)
        final_meta = dict(existing_meta)
        version_created = False
    else:
        errors = _published_pair_errors(
            published_artifact, meta, published_bytes, config, resolved_today
        )
        if errors:
            raise PublishError(_format_validation_errors("publicación inválida", errors))
        _write_verified(storage, artifact_rel, published_bytes)
        _write_verified(storage, meta_rel, contract.canonical_json_bytes(meta))
        final_artifact_bytes = published_bytes
        final_meta = meta
        version_created = True

    if storage.exists(public_rel) and bytes(storage.read_bytes(public_rel)) == final_artifact_bytes:
        public_updated = False
    else:
        _write_verified(storage, public_rel, final_artifact_bytes)
        public_updated = True

    latest_payload = build_latest(final_meta, config)
    latest_bytes = contract.canonical_json_bytes(latest_payload)
    if storage.exists(latest_rel) and bytes(storage.read_bytes(latest_rel)) == latest_bytes:
        latest_updated = False
    else:
        _write_verified(storage, latest_rel, latest_bytes)
        latest_updated = True

    return PublicationOutcome(
        model_version=version,
        gate_status=final_meta["gate_status"],
        previous_version=final_meta.get("previous_version"),
        content_sha256=final_meta["content_sha256"],
        artifact_sha256=final_meta["artifact_sha256"],
        size_bytes=final_meta["size_bytes"],
        version_created=version_created,
        public_updated=public_updated,
        latest_updated=latest_updated,
        versioned_artifact_path=artifact_rel,
        versioned_meta_path=meta_rel,
        public_artifact_path=public_rel,
        latest_path=latest_rel,
    )


# --- Rollback --------------------------------------------------------------
def _registry_field(item: Any, name: str) -> Any:
    if isinstance(item, Mapping):
        return item.get(name)
    return getattr(item, name, None)


def _registry_run_params(client: Any, run_id: str) -> Mapping[str, Any]:
    run = client.get_run(run_id)
    data = _registry_field(run, "data")
    params = _registry_field(data, "params") if data is not None else None
    return params if isinstance(params, Mapping) else {}


def resolve_registry_version(
    model_version: Any,
    *,
    list_versions: Callable[[], Sequence[Any]],
    get_run_params: Callable[[str], Mapping[str, Any]],
) -> str:
    """Resolve the numeric registry version registered for ``model_version``.

    Artifact ``model_version`` values (``vYYYYMMDD-xxxxxxxx``) are semantic
    hashes while MLflow/UC model aliases operate on the numeric registry
    version (``"3"``, ``"4"``...). The resolver walks the registered model
    versions, reads the ``model_version`` param of each version's run and
    returns the unique numeric registry version. Any missing, ambiguous or
    non-numeric match raises a controlled ``PublishError`` so the alias is
    never moved to an arbitrary version.
    """
    if not isinstance(model_version, str) or not model_version.strip():
        raise PublishError("model_version inválida para resolver la versión del registro")
    target = model_version.strip()
    try:
        versions = list_versions()
    except Exception:
        raise PublishError("no se pudieron listar las versiones del registro") from None
    if versions is None:
        versions = ()
    matches: list[str] = []
    for item in versions:
        raw_version = _registry_field(item, "version")
        if raw_version is None or isinstance(raw_version, bool):
            raise PublishError("versión del registro inválida")
        registry_version = str(raw_version).strip()
        if not registry_version.isdigit():
            raise PublishError("versión del registro no numérica")
        run_id = _registry_field(item, "run_id")
        if run_id is None or not str(run_id).strip():
            continue
        try:
            params = get_run_params(str(run_id).strip())
        except Exception:
            raise PublishError(
                "no se pudieron leer los parámetros del run registrado"
            ) from None
        if not isinstance(params, Mapping):
            continue
        candidate = params.get("model_version")
        if isinstance(candidate, str) and candidate.strip() == target:
            matches.append(registry_version)
    if not matches:
        raise PublishError("no hay versión del registro para el model_version indicado")
    if len(matches) > 1:
        raise PublishError(
            "más de una versión del registro coincide con el model_version indicado"
        )
    return matches[0]


def build_champion_alias_setter(
    client: Any,
    model_name: str,
    *,
    alias: str = "champion",
) -> Callable[[str], str]:
    """Build an alias setter resolving the artifact ``model_version`` to the
    numeric registry version before calling ``set_registered_model_alias``."""

    def _set_alias(model_version: str) -> str:
        registry_version = resolve_registry_version(
            model_version,
            list_versions=lambda: client.search_model_versions(
                "name='%s'" % model_name
            ),
            get_run_params=lambda run_id: _registry_run_params(client, run_id),
        )
        client.set_registered_model_alias(model_name, alias, registry_version)
        return registry_version

    return _set_alias


def _rollback_restore_state(
    storage: PublicationStorage,
    path: str,
    previous_bytes: bytes | None,
    *,
    existed: bool,
    label: str,
) -> str:
    """Best-effort restore of one publication file; returns a safe status note."""
    try:
        current_exists = bool(storage.exists(path))
        current_bytes = bytes(storage.read_bytes(path)) if current_exists else None
    except Exception:
        current_exists = None
        current_bytes = None
    if previous_bytes is None:
        if not existed:
            if current_exists:
                return f"{label}: no existía antes y el almacén no permite eliminarlo"
            return f"{label}: sin cambios (no existía)"
        return f"{label}: sin copia previa recuperable"
    if current_bytes == previous_bytes:
        return f"{label}: conservado el contenido previo"
    try:
        _write_verified(storage, path, previous_bytes)
    except Exception as exc:
        return f"{label}: restauración fallida ({type(exc).__name__})"
    return f"{label}: restaurada"


def rollback_to_version(
    version: str,
    *,
    storage: PublicationStorage,
    config: Mapping[str, Any],
    export_prefix: str,
    today: dt.date | dt.datetime | str | None = None,
    clock: Callable[[], Any] | None = None,
    alias_setter: Callable[[str], Any] | None = None,
) -> RollbackOutcome:
    """Republish a versioned copy as the public champion (offline, idempotent).

    Reads ``gold/recommender_model/<version>/recommender.json`` and ``meta.json``
    from the injected storage, validates the pair with the same contract/schema/
    denylist/hash/metric-coherence rules used for champion resolution, writes the
    byte-identical public copy at ``${var.export_prefix}/recommender.json`` and
    updates the logical ``latest.json`` pointer. Other versions and the
    versioned files of the target version are never modified. A missing
    ``latest.json`` is restored from the versioned ``meta.json`` (verifier I-4).
    Both previous public and ``latest`` bytes are kept before writing; if the
    ``latest`` update fails after the public write, a best-effort restore puts
    the previous state back and a controlled ``StorageError`` reports the
    outcome (verifier m-08-1).
    The optional ``alias_setter(model_version)`` callable receives the artifact
    version after a verified write; cluster callers must map it to the numeric
    registry version (``build_champion_alias_setter``) and any alias failure is
    reported in ``alias_error`` (sanitized) without failing the rollback.
    Freshness uses the real/injected UTC date.
    """
    if storage is None:
        raise PublishError("almacén de publicación no configurado")
    if not isinstance(config, Mapping):
        raise PublishError("configuración del contrato inválida")
    target_version = _validate_version(version, config)
    resolved_today = _resolve_today(today, clock)
    artifact_rel = versioned_artifact_path(config, target_version)
    meta_rel = versioned_meta_path(config, target_version)
    public_rel = public_artifact_path(config, export_prefix)
    latest_rel = latest_path(config)
    artifact_exists = storage.exists(artifact_rel)
    meta_exists = storage.exists(meta_rel)
    if not artifact_exists and not meta_exists:
        raise PublishError(f"la versión {target_version} no existe en la publicación")
    if artifact_exists != meta_exists:
        raise PublicationConflictError(
            f"la versión {target_version} está incompleta en la publicación"
        )
    try:
        artifact_bytes = bytes(storage.read_bytes(artifact_rel))
        meta_bytes = bytes(storage.read_bytes(meta_rel))
    except PublishError:
        raise
    except Exception:
        raise StorageError(
            f"no se pudo leer la versión {target_version} de la publicación"
        ) from None
    artifact = _parse_json_bytes(artifact_bytes, MODEL_FILENAME)
    meta = _parse_json_bytes(meta_bytes, META_FILENAME)
    try:
        record = _champion_from_pair(
            target_version,
            artifact,
            meta,
            artifact_bytes,
            config,
            today=resolved_today,
            source="rollback",
            label="versión publicada inválida",
        )
    except ChampionError as exc:
        raise PublicationConflictError(str(exc)) from None

    latest_payload = build_latest(record.meta, config)
    latest_bytes = contract.canonical_json_bytes(latest_payload)

    public_existed = storage.exists(public_rel)
    previous_public_bytes: bytes | None = None
    if public_existed:
        try:
            previous_public_bytes = bytes(storage.read_bytes(public_rel))
        except PublishError:
            raise
        except Exception:
            raise StorageError(
                f"no se pudo leer la copia pública previa de la versión {target_version}"
            ) from None

    latest_existed = storage.exists(latest_rel)
    previous_latest_bytes: bytes | None = None
    previous_latest_version: str | None = None
    if latest_existed:
        try:
            previous_latest_bytes = bytes(storage.read_bytes(latest_rel))
            pointer = _parse_json_bytes(previous_latest_bytes, LATEST_FILENAME)
            if isinstance(pointer, dict) and isinstance(pointer.get("model_version"), str):
                previous_latest_version = pointer["model_version"]
        except Exception:
            previous_latest_version = None

    if public_existed and previous_public_bytes == artifact_bytes:
        public_updated = False
    else:
        _write_verified(storage, public_rel, artifact_bytes)
        public_updated = True

    if latest_existed and previous_latest_bytes == latest_bytes:
        latest_updated = False
    else:
        try:
            _write_verified(storage, latest_rel, latest_bytes)
        except PublishError:
            notes = []
            if public_updated:
                notes.append(
                    _rollback_restore_state(
                        storage,
                        public_rel,
                        previous_public_bytes,
                        existed=public_existed,
                        label="copia pública",
                    )
                )
            notes.append(
                _rollback_restore_state(
                    storage,
                    latest_rel,
                    previous_latest_bytes,
                    existed=latest_existed,
                    label="latest",
                )
            )
            detail = "; ".join(notes) if notes else "sin cambios"
            raise StorageError(
                "fallo al actualizar latest tras escribir la copia pública; "
                f"estado: {detail}"
            ) from None
        latest_updated = True

    alias_requested = alias_setter is not None
    alias_updated = False
    alias_error: str | None = None
    if alias_requested:
        try:
            alias_setter(target_version)
            alias_updated = True
        except Exception as exc:
            alias_error = _safe_reason(exc, "alias champion")
    return RollbackOutcome(
        model_version=record.version,
        gate_status=record.meta["gate_status"],
        previous_version=previous_latest_version,
        content_sha256=record.content_sha256,
        artifact_sha256=record.artifact_sha256,
        size_bytes=record.size_bytes,
        data_date=record.data_date,
        public_updated=public_updated,
        latest_updated=latest_updated,
        latest_recreated=not latest_existed,
        alias_requested=alias_requested,
        alias_updated=alias_updated,
        alias_error=alias_error,
        versioned_artifact_path=artifact_rel,
        versioned_meta_path=meta_rel,
        public_artifact_path=public_rel,
        latest_path=latest_rel,
    )


# --- Fail-soft orchestration -----------------------------------------------
def _utc_now() -> str:
    return (
        dt.datetime.now(dt.timezone.utc)
        .replace(microsecond=0)
        .strftime("%Y-%m-%dT%H:%M:%SZ")
    )


def _decision_timestamp(now: Callable[[], str] | None) -> str:
    if now is None:
        return _utc_now()
    try:
        value = now()
    except Exception:
        return "unknown"
    text = str(value).strip().replace("\n", " ").replace("\r", " ")
    return text[:64] or "unknown"


def _safe_reason(exc: BaseException, stage: str) -> str:
    module = type(exc).__module__ or ""
    if module.startswith("cv_recommender.") and isinstance(exc, ValueError):
        detail = _clip_text(str(exc), 240)
        if detail:
            scan_config = None
            try:
                base_config = contract.load_config(PACKAGE_DIR)
            except Exception:
                base_config = None
            if isinstance(base_config, Mapping):
                scan_config = copy.deepcopy(dict(base_config))
                limits = scan_config.get("limits")
                if not isinstance(limits, Mapping):
                    limits = {}
                scan_config["limits"] = {**dict(limits), "max_text_length": 240}
            if not features.scan_forbidden_content({"reason": detail}, scan_config):
                return detail
    return f"error en {stage} ({type(exc).__name__})"


def _tracking_summary(outcome: Any) -> dict:
    registry_version = getattr(outcome, "registry_version", None)
    params = getattr(outcome, "params", None)
    runtime_backend = params.get("backend") if isinstance(params, Mapping) else None
    return {
        "backend": getattr(outcome, "backend", None),
        "experiment": getattr(outcome, "experiment", None),
        "run_id": getattr(outcome, "run_id", None),
        "model_name": getattr(outcome, "model_name", None),
        "model_version": getattr(outcome, "model_version", None),
        "registry_version": (
            None if registry_version is None else str(registry_version)
        ),
        "alias": getattr(outcome, "alias", None),
        "artifact_names": list(getattr(outcome, "artifact_names", ()) or ()),
        "runtime_backend": runtime_backend,
    }


def _default_trainer(*args: Any, **kwargs: Any) -> Any:
    from cv_recommender import training  # lazy: keeps import-time deps stdlib-only

    return training.train_candidate(*args, **kwargs)


def _default_tracker(
    result: Any,
    *,
    catalog: str,
    experiment_name: str | None,
) -> Any:
    from cv_recommender import mlflow_tracking  # lazy: no mlflow import until runtime

    client = mlflow_tracking.DatabricksMlflowClient()
    kwargs = {"client": client, "catalog": catalog, "fallback_registry": None}
    if experiment_name:
        kwargs["experiment_name"] = experiment_name
    return mlflow_tracking.log_training_run(result, **kwargs)


def build_and_publish(
    *,
    contract_config: Mapping[str, Any],
    features_config: Mapping[str, Any],
    thresholds: Mapping[str, Any],
    ranking_config: Mapping[str, Any],
    publish_config: Mapping[str, Any] | None = None,
    data_date: str,
    git_commit: str,
    offers: Sequence[Mapping[str, Any]] | None = None,
    bank: Any = None,
    taxonomy_obj: Any = None,
    trained_at: str | None = None,
    backend: str = "auto",
    today: dt.date | dt.datetime | str | None = None,
    clock: Callable[[], Any] | None = None,
    storage: PublicationStorage | None = None,
    export_prefix: str | None = None,
    catalog: str = "job_offers",
    experiment_name: str | None = None,
    eval_splits: Sequence[str] | None = None,
    trainer: Callable[..., Any] | None = None,
    tracker: Callable[..., Any] | None = None,
    champion_loader: Callable[[], ChampionRecord | None] | None = None,
    promote_champion: Callable[[str, str], None] | None = None,
    now: Callable[[], str] | None = None,
) -> BuildOutcome:
    """Train, track, gate and publish with fail-soft error containment.

    Every stage is wrapped: failures return a ``degraded`` (or ``rejected``
    for gate failures) outcome with a sanitized reason, never propagate an
    exception and leave the champion, public copy and ``latest`` untouched.
    The default tracker uses the real MLflow client without local fallback;
    if MLflow/registry is unavailable the outcome is ``degraded`` so the
    orchestrator can decide before any approved fallback is enabled.
    Freshness resolves ``today=None`` through the injected ``clock`` or the
    real UTC date (never the artifact's own ``data_date``) and passes the
    resolved date to training, champion validation and publication.
    """
    decided_at = _decision_timestamp(now)
    thresholds_version = (
        thresholds.get("thresholds_version") if isinstance(thresholds, Mapping) else None
    )
    initial_publish_version = THRESHOLDS_PUBLISH_VERSIONS.get(
        thresholds_version, PUBLISH_VERSION
    )
    state: dict[str, Any] = {
        "champion_version": None,
        "model_version": None,
        "tracking": None,
        "publish_version": initial_publish_version,
    }

    def _decision(
        status: str,
        gate_status: str | None,
        *,
        candidate_version: str | None = None,
        previous_version: str | None = None,
        threshold_failures: Sequence[str] = (),
        regressions: Sequence[str] = (),
        reason: str | None = None,
    ) -> dict:
        payload = {
            "status": status,
            "gate_status": gate_status,
            "model_version": candidate_version,
            "previous_version": previous_version,
            "threshold_failures": [
                _clip_text(item) for item in threshold_failures
            ],
            "regressions": [_clip_text(item) for item in regressions],
            "reason": None if reason is None else _clip_text(reason),
            "decided_at": decided_at,
            "publish_version": state["publish_version"],
        }
        scan_errors = features.scan_forbidden_content(payload)
        if scan_errors:
            payload["reason"] = "motivo saneado por contenido no permitido"
            payload["threshold_failures"] = []
            payload["regressions"] = []
        return payload

    def _outcome(
        status: str,
        gate_status: str | None,
        *,
        model_version: str | None = None,
        reason: str | None = None,
        decision: dict,
        tracking: dict | None = None,
        publication: dict | None = None,
        champion_version: str | None = None,
        champion_promoted: bool = False,
    ) -> BuildOutcome:
        if status not in _OUTCOME_STATUSES:
            status = "degraded"
        return BuildOutcome(
            status=status,
            gate_status=gate_status,
            model_version=model_version if model_version is not None else state["model_version"],
            reason=reason,
            decision=decision,
            tracking=tracking if tracking is not None else state["tracking"],
            publication=publication,
            champion_version=(
                champion_version if champion_version is not None else state["champion_version"]
            ),
            champion_promoted=champion_promoted,
        )

    def _degraded(stage: str, exc: BaseException, *, publication: dict | None = None) -> BuildOutcome:
        reason = _safe_reason(exc, stage)
        decision = _decision(
            "degraded",
            None,
            candidate_version=state["model_version"],
            previous_version=state["champion_version"],
            reason=reason,
        )
        return _outcome(
            "degraded",
            None,
            model_version=state["model_version"],
            reason=reason,
            decision=decision,
            publication=publication,
        )

    # 1. Configuration and champion resolution.
    try:
        if not isinstance(thresholds, Mapping):
            raise PublishError("umbrales inválidos")
        thresholds_errors = evaluate.validate_thresholds_config(dict(thresholds))
        if thresholds_errors:
            raise PublishError("umbrales inválidos: " + "; ".join(thresholds_errors))
        contract_cfg = dict(contract_config) if isinstance(contract_config, Mapping) else None
        if contract_cfg is None:
            raise PublishError("configuración del contrato inválida")
        contract_errors = contract.validate_config(contract_cfg)
        if contract_errors:
            raise PublishError(
                "configuración del contrato inválida: " + "; ".join(contract_errors)
            )
        gate_config = (
            dict(publish_config)
            if publish_config is not None
            else load_publish_config(thresholds=thresholds)
        )
        publish_errors = validate_publish_config(gate_config, thresholds)
        if publish_errors:
            raise PublishError(
                "configuración de publicación inválida: " + "; ".join(publish_errors)
            )
        state["publish_version"] = gate_config["publish_version"]
        if storage is None:
            raise PublishError("almacén de publicación no configurado")
        if export_prefix is None:
            raise PublishError("export_prefix no configurado")
        public_artifact_path(contract_cfg, export_prefix)
        resolved_today = _resolve_today(today, clock)
    except Exception as exc:
        return _degraded("configuración de publicación", exc)

    try:
        if champion_loader is None:
            champion = load_champion_from_storage(
                storage, contract_cfg, today=resolved_today
            )
        else:
            champion = champion_loader()
        if champion is not None and not isinstance(champion, ChampionRecord):
            raise ChampionError("registro campeón inválido")
    except Exception as exc:
        return _degraded("resolución del campeón", exc)
    state["champion_version"] = champion.version if champion is not None else None

    # 2. Training.
    try:
        resolved_trainer = trainer if trainer is not None else _default_trainer
        trainer_kwargs: dict[str, Any] = {
            "contract_config": contract_config,
            "features_config": features_config,
            "thresholds": thresholds,
            "ranking_config": ranking_config,
            "data_date": data_date,
            "git_commit": git_commit,
            "trained_at": trained_at,
            "backend": backend,
            "today": resolved_today,
        }
        if eval_splits is not None:
            trainer_kwargs["eval_splits"] = eval_splits
        result = resolved_trainer(
            offers,
            bank,
            taxonomy_obj,
            **trainer_kwargs,
        )
        _validate_training_result(result)
    except Exception as exc:
        return _degraded("entrenamiento", exc)
    state["model_version"] = result.model_version

    # 3. MLflow tracking + challenger alias (local fallback is not activated).
    try:
        resolved_tracker = tracker if tracker is not None else _default_tracker
        tracking_outcome = resolved_tracker(
            result, catalog=catalog, experiment_name=experiment_name
        )
        summary = _tracking_summary(tracking_outcome)
        if summary.get("backend") != "mlflow":
            raise PublishError(
                "el registro en MLflow no está disponible y el respaldo local no está autorizado"
            )
        if not summary.get("model_name") or not summary.get("registry_version"):
            raise PublishError("resultado de registro en MLflow inválido")
        state["tracking"] = summary
    except Exception as exc:
        return _degraded("registro en MLflow", exc)

    # 4. Promotion gate.
    try:
        decision = assess_gate(
            result.metrics,
            thresholds,
            gate_config,
            candidate_version=result.model_version,
            champion=champion,
        )
    except Exception as exc:
        return _degraded("gate de promoción", exc)
    previous_version = (
        champion.version
        if champion is not None and champion.version != result.model_version
        else None
    )
    if not decision.passed:
        failures = list(decision.threshold_failures) + list(decision.regressions)
        reason = "gate rechazado: " + "; ".join(failures[:5]) if failures else "gate rechazado"
        decision_payload = _decision(
            "rejected",
            GATE_STATUS_REJECTED,
            candidate_version=result.model_version,
            previous_version=state["champion_version"],
            threshold_failures=decision.threshold_failures,
            regressions=decision.regressions,
            reason=reason,
        )
        return _outcome(
            "rejected",
            GATE_STATUS_REJECTED,
            model_version=result.model_version,
            reason=reason,
            decision=decision_payload,
            publication=None,
            champion_promoted=False,
        )

    # 5. Immutable publication (version + meta + public copy + latest).
    try:
        publication = publish_versioned(
            result,
            storage=storage,
            config=contract_cfg,
            export_prefix=export_prefix,
            previous_version=previous_version,
            today=resolved_today,
        )
    except Exception as exc:
        return _degraded("publicación versionada", exc)
    published_decision = _decision(
        "published",
        GATE_STATUS_PROMOTED,
        candidate_version=result.model_version,
        previous_version=publication.previous_version,
        threshold_failures=decision.threshold_failures,
        regressions=decision.regressions,
        reason=None,
    )

    # 6. Champion promotion hook (MLflow registry alias in the wrapper).
    if promote_champion is not None:
        try:
            promote_champion(state["tracking"]["model_name"], state["tracking"]["registry_version"])
        except Exception as exc:
            reason = _safe_reason(exc, "promoción de champion")
            degraded_decision = _decision(
                "degraded",
                GATE_STATUS_PROMOTED,
                candidate_version=result.model_version,
                previous_version=publication.previous_version,
                threshold_failures=decision.threshold_failures,
                regressions=decision.regressions,
                reason=reason,
            )
            degraded_decision["promotion_error"] = reason
            return _outcome(
                "degraded",
                GATE_STATUS_PROMOTED,
                model_version=result.model_version,
                reason=reason,
                decision=degraded_decision,
                publication=publication.to_dict(),
                champion_promoted=False,
            )
        return _outcome(
            "published",
            GATE_STATUS_PROMOTED,
            model_version=result.model_version,
            reason=None,
            decision=published_decision,
            publication=publication.to_dict(),
            champion_promoted=True,
        )
    return _outcome(
        "published",
        GATE_STATUS_PROMOTED,
        model_version=result.model_version,
        reason=None,
        decision=published_decision,
        publication=publication.to_dict(),
        champion_promoted=False,
    )
