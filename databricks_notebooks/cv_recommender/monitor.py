"""Monitoring row, drift signal and alerts for the CV recommender (T-08).

Pure standard library and offline core: no network, Spark, SQL, Databricks CLI
or MLflow import lives at module level. This module builds and validates one
row of the operational table declared in ``config/contract_v1.json``
(``ops.recommender_runs``) per training/publication execution: version,
``data_date``, gate status and sanitized reason, evaluation metrics, offer and
skill counts, unknown-skill rate, artifact size/hashes, estimated cost and a
simple drift signal against the previous run.

Drift is computed with versioned thresholds (``config/monitor_v1.json``):
volume change (relative delta of indexed offers) and skill distribution change
(total variation distance between normalized skill-count vectors aligned by
taxonomy skill id). The first run without a previous row is an explicit
baseline with no drift.

Alerts are compact, sorted codes evaluated with an injectable reference date
(``today`` or ``clock``): gate rejection, degraded run, determinism failure,
stale data (``data_date`` older than the configured maximum age), metric
regressions against the previous row beyond the versioned tolerance and
threshold failures when a thresholds config is supplied.

The row is idempotent by ``run_id``: helpers decide whether a row already
exists and select the previous row from a list of dicts or a JSON payload.
Every value is validated against a closed allowlist and scanned with the
contract denylist; reasons are sanitized and clipped.
"""
from __future__ import annotations

import copy
import datetime as dt
import hashlib
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Mapping, Sequence

from cv_recommender import contract, evaluate, features, schema

PACKAGE_DIR = Path(__file__).resolve().parent
CONFIG_DIR = PACKAGE_DIR / "config"
MONITOR_VERSION = "monitor_v1"
MONITOR_CONFIG_FILENAME = "monitor_v1.json"
DEFAULT_OPS_TABLE = "ops.recommender_runs"
METRIC_COLUMNS = (
    "recall_at_10",
    "precision_at_5",
    "mrr",
    "ndcg_at_10",
    "skill_coverage",
    "unknown_skill_rate",
    "abstention_accuracy",
)
METRIC_KEYS = METRIC_COLUMNS + ("determinism_ok",)
COUNT_COLUMNS = (
    "offers_total",
    "offers_corpus",
    "offers_indexed",
    "offers_skipped",
    "skills_taxonomy",
    "skills_indexed",
)
RUN_STATUSES = ("published", "rejected", "degraded")
OPS_GATE_STATUSES = ("promoted", "rejected", "challenger", "degraded")
DRIFT_LEVELS = ("none", "warning", "high")
ALERT_LEVELS = ("none", "warning", "critical")
CRITICAL_ALERTS = frozenset({"gate_rejected", "run_degraded", "determinism_failed"})
_LEVEL_ORDER = {"none": 0, "warning": 1, "high": 2}
_DEFAULT_DIRECTIONS = {
    "abstention_accuracy": "higher_is_better",
    "determinism_ok": "must_be_true",
    "mrr": "higher_is_better",
    "ndcg_at_10": "higher_is_better",
    "precision_at_5": "higher_is_better",
    "recall_at_10": "higher_is_better",
    "skill_coverage": "higher_is_better",
    "unknown_skill_rate": "lower_is_better",
}
_IDENTIFIER_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
_QUALIFIED_TABLE_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*\.[A-Za-z_][A-Za-z0-9_]*$")
_ALERT_RE = re.compile(r"^[a-z][a-z0-9_]*(?::[A-Za-z0-9_.-]+)?$")
_MONITOR_VERSION_RE = re.compile(r"^monitor_v\d+$")
_METRIC_EPSILON = 1e-9
_MAX_TEXT_LENGTH = 120
_TOP_LEVEL_KEYS = (
    "monitor_version",
    "ops_table",
    "freshness",
    "drift",
    "metric_drops",
    "cost",
    "limits",
)


class MonitorError(ValueError):
    """Readable monitoring error (user-facing message in Spanish)."""


@dataclass(frozen=True)
class MonitorColumn:
    """One logical column of ``ops.recommender_runs``."""

    name: str
    logical_type: str
    nullable: bool


OPS_COLUMNS: tuple[MonitorColumn, ...] = (
    MonitorColumn("monitor_version", "string", False),
    MonitorColumn("run_id", "string", False),
    MonitorColumn("recorded_at", "string", False),
    MonitorColumn("run_status", "string", False),
    MonitorColumn("model_version", "string", True),
    MonitorColumn("data_date", "string", False),
    MonitorColumn("gate_status", "string", False),
    MonitorColumn("gate_reason", "string", True),
    MonitorColumn("recall_at_10", "double", True),
    MonitorColumn("precision_at_5", "double", True),
    MonitorColumn("mrr", "double", True),
    MonitorColumn("ndcg_at_10", "double", True),
    MonitorColumn("skill_coverage", "double", True),
    MonitorColumn("unknown_skill_rate", "double", True),
    MonitorColumn("abstention_accuracy", "double", True),
    MonitorColumn("determinism_ok", "boolean", True),
    MonitorColumn("offers_total", "long", True),
    MonitorColumn("offers_corpus", "long", True),
    MonitorColumn("offers_indexed", "long", True),
    MonitorColumn("offers_skipped", "long", True),
    MonitorColumn("skills_taxonomy", "long", True),
    MonitorColumn("skills_indexed", "long", True),
    MonitorColumn("size_bytes", "long", True),
    MonitorColumn("artifact_sha256", "string", True),
    MonitorColumn("content_sha256", "string", True),
    MonitorColumn("duration_seconds", "double", True),
    MonitorColumn("estimated_cost_eur", "double", True),
    MonitorColumn("backend", "string", True),
    MonitorColumn("training_backend", "string", True),
    MonitorColumn("taxonomy_version", "string", True),
    MonitorColumn("thresholds_version", "string", True),
    MonitorColumn("bank_version", "string", True),
    MonitorColumn("data_age_days", "long", False),
    MonitorColumn("previous_run_id", "string", True),
    MonitorColumn("volume_delta_ratio", "double", True),
    MonitorColumn("skill_distribution_tv", "double", True),
    MonitorColumn("drift_detected", "boolean", False),
    MonitorColumn("drift_level", "string", False),
    MonitorColumn("drift_detail", "string", False),
    MonitorColumn("alert_level", "string", False),
    MonitorColumn("alerts", "array<string>", False),
    MonitorColumn("skill_distribution", "array<long>", True),
)
OPS_COLUMN_NAMES: tuple[str, ...] = tuple(column.name for column in OPS_COLUMNS)


# --- Helpers ---------------------------------------------------------------
def _clip_text(value: Any, limit: int = _MAX_TEXT_LENGTH) -> str:
    text = " ".join(str(value).split())
    if len(text) <= limit:
        return text
    return text[: limit - 3].rstrip() + "..."


def _coerce_date(value: Any, label: str = "today") -> dt.date:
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
            raise MonitorError(f"{label} inválido: debe ser una fecha YYYY-MM-DD") from None
    raise MonitorError(f"{label} inválido: debe ser una fecha YYYY-MM-DD")


def _resolve_today(
    today: dt.date | dt.datetime | str | None = None,
    clock: Callable[[], Any] | None = None,
) -> dt.date:
    if today is not None:
        return _coerce_date(today)
    if clock is None:
        return dt.datetime.now(dt.timezone.utc).date()
    try:
        value = clock()
    except Exception:
        raise MonitorError("clock inválido: no se pudo obtener la fecha") from None
    return _coerce_date(value, "clock")


def sanitize_reason(
    value: Any, limit: int = _MAX_TEXT_LENGTH
) -> str | None:
    """Return a single-line, clipped and denylist-safe reason (or ``None``)."""
    if value is None:
        return None
    text = " ".join(str(value).split())
    if not text:
        return None
    text = _clip_text(text, limit)
    if features.scan_forbidden_content({"reason": text}):
        return "motivo saneado por contenido no permitido"
    return text


def _format_number(value: Any) -> str:
    if value is None:
        return "nd"
    text = f"{float(value):.6f}".rstrip("0").rstrip(".")
    return text or "0"


def estimate_cost_eur(
    duration_seconds: Any, config: Mapping[str, Any] | None = None
) -> float | None:
    """Estimate run cost from duration and the versioned hourly cluster rate."""
    if duration_seconds is None:
        return None
    if not schema.is_number(duration_seconds) or duration_seconds < 0:
        raise MonitorError("duration_seconds inválido: debe ser un número finito >= 0")
    cfg = _resolve_config(config)
    cost_cfg = cfg.get("cost") if isinstance(cfg, Mapping) else None
    rate = cost_cfg.get("cluster_hourly_rate_eur") if isinstance(cost_cfg, Mapping) else None
    if not schema.is_number(rate) or rate <= 0:
        raise MonitorError("configuración de monitor inválida: cost.cluster_hourly_rate_eur")
    return round(float(duration_seconds) * float(rate) / 3600.0, 6)


# --- Configuration ---------------------------------------------------------
def _validate_threshold_pair(value: Any, path: str, *, maximum: float | None = None) -> list[str]:
    errors: list[str] = []
    if not isinstance(value, dict):
        return [f"{path}: debe ser un objeto JSON"]
    allowed = {"warning", "high"}
    for key in ("warning", "high"):
        if key not in value:
            errors.append(f"{path}.{key}: campo obligatorio ausente")
    for key in value:
        if key not in allowed:
            errors.append(f"{path}.{key}: campo no permitido")
    numbers: dict[str, float] = {}
    for key in ("warning", "high"):
        if key not in value:
            continue
        item = value[key]
        if not schema.is_number(item) or item <= 0:
            errors.append(f"{path}.{key}: debe ser un número finito > 0")
            continue
        if maximum is not None and item > maximum:
            errors.append(f"{path}.{key}: no puede superar {maximum}")
        numbers[key] = float(item)
    if len(numbers) == 2 and not numbers["warning"] < numbers["high"]:
        errors.append(f"{path}: warning debe ser menor que high")
    return errors


def validate_monitor_config(
    payload: Any,
    source: str = MONITOR_CONFIG_FILENAME,
    contract_config: Mapping[str, Any] | None = None,
) -> list[str]:
    """Validate the versioned monitoring configuration."""
    if not isinstance(payload, dict):
        return [f"{source}: debe ser un objeto JSON"]
    errors: list[str] = []
    for key in _TOP_LEVEL_KEYS:
        if key not in payload:
            errors.append(f"{source}.{key}: campo obligatorio ausente")
    for key in payload:
        if key not in _TOP_LEVEL_KEYS:
            errors.append(f"{source}.{key}: campo no permitido")
    version = payload.get("monitor_version")
    if "monitor_version" in payload and (
        not isinstance(version, str) or not _MONITOR_VERSION_RE.match(version)
    ):
        errors.append(f"{source}.monitor_version: formato esperado monitor_vN")
    ops_table = payload.get("ops_table")
    if "ops_table" in payload:
        if not isinstance(ops_table, str) or not _QUALIFIED_TABLE_RE.match(ops_table):
            errors.append(f"{source}.ops_table: debe ser una tabla cualificada esquema.tabla")
        elif (
            isinstance(contract_config, Mapping)
            and isinstance(contract_config.get("ops_table"), str)
            and ops_table != contract_config["ops_table"]
        ):
            errors.append(
                f"{source}.ops_table: debe coincidir con contract_v1.json "
                f"({contract_config['ops_table']})"
            )
    freshness = payload.get("freshness")
    if "freshness" in payload:
        if not isinstance(freshness, dict):
            errors.append(f"{source}.freshness: debe ser un objeto JSON")
        else:
            for key in ("max_data_age_days",):
                if key not in freshness:
                    errors.append(f"{source}.freshness.{key}: campo obligatorio ausente")
            for key in freshness:
                if key != "max_data_age_days":
                    errors.append(f"{source}.freshness.{key}: campo no permitido")
            if "max_data_age_days" in freshness:
                value = freshness["max_data_age_days"]
                if not schema.is_int(value) or value < 0 or value > 3650:
                    errors.append(
                        f"{source}.freshness.max_data_age_days: debe ser un entero entre 0 y 3650"
                    )
    drift = payload.get("drift")
    if "drift" in payload:
        if not isinstance(drift, dict):
            errors.append(f"{source}.drift: debe ser un objeto JSON")
        else:
            for key in ("volume_delta_ratio", "skill_distribution_tv"):
                if key not in drift:
                    errors.append(f"{source}.drift.{key}: campo obligatorio ausente")
            for key in drift:
                if key not in ("volume_delta_ratio", "skill_distribution_tv"):
                    errors.append(f"{source}.drift.{key}: campo no permitido")
            if "volume_delta_ratio" in drift:
                errors.extend(
                    _validate_threshold_pair(
                        drift["volume_delta_ratio"], f"{source}.drift.volume_delta_ratio"
                    )
                )
            if "skill_distribution_tv" in drift:
                errors.extend(
                    _validate_threshold_pair(
                        drift["skill_distribution_tv"],
                        f"{source}.drift.skill_distribution_tv",
                        maximum=1.0,
                    )
                )
    drops = payload.get("metric_drops")
    if "metric_drops" in payload:
        if not isinstance(drops, dict):
            errors.append(f"{source}.metric_drops: debe ser un objeto JSON")
        else:
            for metric in METRIC_KEYS:
                if metric not in drops:
                    errors.append(f"{source}.metric_drops.{metric}: campo obligatorio ausente")
            for metric in drops:
                if metric not in METRIC_KEYS:
                    errors.append(f"{source}.metric_drops.{metric}: métrica no permitida")
                else:
                    rule = drops[metric]
                    path = f"{source}.metric_drops.{metric}"
                    if not isinstance(rule, dict):
                        errors.append(f"{path}: debe ser un objeto JSON")
                        continue
                    for key in ("direction", "tolerance"):
                        if key not in rule:
                            errors.append(f"{path}.{key}: campo obligatorio ausente")
                    for key in rule:
                        if key not in ("direction", "tolerance"):
                            errors.append(f"{path}.{key}: campo no permitido")
                    if "direction" in rule and rule["direction"] != _DEFAULT_DIRECTIONS[metric]:
                        errors.append(
                            f"{path}.direction: debe ser {_DEFAULT_DIRECTIONS[metric]}"
                        )
                    if "tolerance" in rule and (
                        not schema.is_number(rule["tolerance"])
                        or rule["tolerance"] < 0
                        or rule["tolerance"] > 1
                    ):
                        errors.append(f"{path}.tolerance: debe ser un número entre 0 y 1")
                    if (
                        metric == "determinism_ok"
                        and "tolerance" in rule
                        and schema.is_number(rule["tolerance"])
                        and rule["tolerance"] != 0
                    ):
                        errors.append(f"{path}.tolerance: debe ser 0 para determinism_ok")
    cost = payload.get("cost")
    if "cost" in payload:
        if not isinstance(cost, dict):
            errors.append(f"{source}.cost: debe ser un objeto JSON")
        else:
            for key in ("cluster_hourly_rate_eur",):
                if key not in cost:
                    errors.append(f"{source}.cost.{key}: campo obligatorio ausente")
            for key in cost:
                if key != "cluster_hourly_rate_eur":
                    errors.append(f"{source}.cost.{key}: campo no permitido")
            if "cluster_hourly_rate_eur" in cost:
                rate = cost["cluster_hourly_rate_eur"]
                if not schema.is_number(rate) or rate <= 0 or rate > 100:
                    errors.append(
                        f"{source}.cost.cluster_hourly_rate_eur: debe ser un número entre 0 y 100"
                    )
    limits = payload.get("limits")
    if "limits" in payload:
        if not isinstance(limits, dict):
            errors.append(f"{source}.limits: debe ser un objeto JSON")
        else:
            for key in ("max_text_length",):
                if key not in limits:
                    errors.append(f"{source}.limits.{key}: campo obligatorio ausente")
            for key in limits:
                if key != "max_text_length":
                    errors.append(f"{source}.limits.{key}: campo no permitido")
            if "max_text_length" in limits:
                limit = limits["max_text_length"]
                if not schema.is_int(limit) or limit < 1 or limit > _MAX_TEXT_LENGTH:
                    errors.append(
                        f"{source}.limits.max_text_length: debe ser un entero entre 1 y "
                        f"{_MAX_TEXT_LENGTH}"
                    )
    errors.extend(
        f"{source}: {error}" for error in features.scan_forbidden_content(payload)
    )
    return errors


def load_monitor_config(
    config_dir: Path | str | None = None,
    contract_config: Mapping[str, Any] | None = None,
) -> dict:
    """Load and validate ``monitor_v1.json`` using strict JSON parsing."""
    base = Path(config_dir) if config_dir is not None else CONFIG_DIR
    path = base / MONITOR_CONFIG_FILENAME
    try:
        text = path.read_text(encoding="utf-8-sig")
    except OSError as exc:
        reason = exc.strerror or "error de lectura"
        raise MonitorError(
            f"no se pudo leer {MONITOR_CONFIG_FILENAME}: {reason}"
        ) from None
    try:
        payload = contract.loads_strict(text)
    except ValueError:
        raise MonitorError(f"{MONITOR_CONFIG_FILENAME}: JSON no válido") from None
    errors = validate_monitor_config(payload, MONITOR_CONFIG_FILENAME, contract_config)
    if errors:
        raise MonitorError("; ".join(errors))
    return payload


def _bundled_monitor_config() -> dict:
    return load_monitor_config(CONFIG_DIR)


def get_default_monitor_config() -> dict:
    """Return an independent copy of the bundled monitoring configuration."""
    return copy.deepcopy(_bundled_monitor_config())


def _resolve_config(config: Mapping[str, Any] | None) -> dict:
    if config is None:
        return get_default_monitor_config()
    if not isinstance(config, Mapping):
        raise MonitorError("configuración de monitor inválida: debe ser un objeto JSON")
    errors = validate_monitor_config(dict(config))
    if errors:
        raise MonitorError("; ".join(errors))
    return dict(config)


def _text_limit(config: Mapping[str, Any]) -> int:
    limits = config.get("limits") if isinstance(config, Mapping) else None
    value = limits.get("max_text_length") if isinstance(limits, Mapping) else None
    if schema.is_int(value) and 1 <= value <= _MAX_TEXT_LENGTH:
        return int(value)
    return _MAX_TEXT_LENGTH


# --- Table and logical schema helpers --------------------------------------
def ops_table_name(
    catalog: Any,
    contract_config: Mapping[str, Any] | None = None,
    config: Mapping[str, Any] | None = None,
) -> str:
    """Return the fully qualified ops table name (``<catalog>.<ops_table>``)."""
    if not isinstance(catalog, str) or not _IDENTIFIER_RE.match(catalog):
        raise MonitorError("catálogo inválido para la tabla ops")
    ops_table = DEFAULT_OPS_TABLE
    if isinstance(contract_config, Mapping) and "ops_table" in contract_config:
        ops_table = contract_config.get("ops_table")
    if not isinstance(ops_table, str) or not _QUALIFIED_TABLE_RE.match(ops_table):
        raise MonitorError("tabla ops inválida en la configuración del contrato")
    if config is not None:
        configured = config.get("ops_table") if isinstance(config, Mapping) else None
        if configured != ops_table:
            raise MonitorError(
                "configuración de monitor incoherente: ops_table no coincide con el contrato"
            )
    return f"{catalog}.{ops_table}"


def ops_column_specs() -> list[tuple[str, str, bool]]:
    """Return the ordered ``(name, logical_type, nullable)`` schema."""
    return [(column.name, column.logical_type, column.nullable) for column in OPS_COLUMNS]


def ops_column_names() -> tuple[str, ...]:
    """Return the closed ordered allowlist of column names."""
    return OPS_COLUMN_NAMES


# --- Previous-row helpers (idempotency and drift baseline) -----------------
def parse_ops_rows(payload: Any) -> list[dict]:
    """Parse rows from a list/tuple of dicts, JSON text/bytes or a single dict."""
    if payload is None:
        return []
    if isinstance(payload, (bytes, bytearray)):
        try:
            payload = bytes(payload).decode("utf-8")
        except UnicodeError:
            raise MonitorError("filas ops inválidas: no es UTF-8 válido") from None
    if isinstance(payload, str):
        try:
            payload = contract.loads_strict(payload)
        except ValueError:
            raise MonitorError("filas ops inválidas: JSON no válido") from None
    if isinstance(payload, Mapping):
        payload = [payload]
    if isinstance(payload, (str, bytes, bytearray)) or not isinstance(payload, Sequence):
        raise MonitorError("filas ops inválidas: se esperaba una lista de objetos")
    rows: list[dict] = []
    for index, item in enumerate(payload):
        if not isinstance(item, Mapping):
            raise MonitorError(
                f"filas ops inválidas: el elemento {index} no es un objeto JSON"
            )
        rows.append(dict(item))
    return rows


def existing_run_ids(payload: Any) -> set[str]:
    """Return the set of non-empty ``run_id`` values present in ``payload``."""
    run_ids: set[str] = set()
    for row in parse_ops_rows(payload):
        run_id = row.get("run_id")
        if isinstance(run_id, str) and run_id.strip():
            run_ids.add(run_id)
    return run_ids


def is_duplicate_run(payload: Any, run_id: Any) -> bool:
    """Tell whether ``run_id`` already has a row in the ops payload."""
    if not isinstance(run_id, str) or not run_id.strip():
        raise MonitorError("run_id inválido: debe ser una cadena no vacía")
    return run_id in existing_run_ids(payload)


def select_previous_row(
    payload: Any, current_run_id: str | None = None
) -> dict | None:
    """Select the most recent row whose ``run_id`` differs from the current one."""
    rows = parse_ops_rows(payload)
    candidates = [
        row
        for row in rows
        if isinstance(row.get("run_id"), str)
        and row["run_id"].strip()
        and row["run_id"] != current_run_id
    ]
    if not candidates:
        return None

    def _sort_key(row: Mapping[str, Any]) -> tuple[str, str]:
        recorded = row.get("recorded_at")
        return (
            recorded if isinstance(recorded, str) else "",
            str(row.get("run_id")),
        )

    return dict(max(candidates, key=_sort_key))


# --- Skill distribution and drift ------------------------------------------
def _skill_vocab_ids(artifact: Any) -> dict[str, int]:
    if not isinstance(artifact, Mapping):
        return {}
    model = artifact.get("model")
    if not isinstance(model, Mapping):
        return {}
    vocab = model.get("skill_vocab")
    if not isinstance(vocab, Sequence) or isinstance(vocab, (str, bytes)):
        return {}
    mapping: dict[str, int] = {}
    for entry in vocab:
        if not isinstance(entry, Mapping):
            continue
        name = entry.get("name")
        skill_id = entry.get("id")
        if isinstance(name, str) and name and schema.is_int(skill_id) and skill_id >= 0:
            mapping[name] = int(skill_id)
    return mapping


def _counts_to_vector(counts: Mapping[int, int]) -> list[int]:
    if not counts:
        return []
    length = max(counts) + 1
    vector = [0] * length
    for skill_id, count in counts.items():
        vector[skill_id] = int(count)
    return vector


def skill_distribution_from_offers(offers: Any, artifact: Any) -> list[int] | None:
    """Normalized-on-read skill count vector (aligned by taxonomy skill id)."""
    if offers is None or isinstance(offers, (str, bytes, bytearray)):
        return None
    if not isinstance(offers, Sequence):
        return None
    name_to_id = _skill_vocab_ids(artifact)
    if not name_to_id:
        return None
    counts: dict[int, int] = {}
    for offer in offers:
        if not isinstance(offer, Mapping):
            continue
        skills = offer.get("skills")
        if not isinstance(skills, Sequence) or isinstance(skills, (str, bytes)):
            continue
        seen: set[int] = set()
        for skill in skills:
            if not isinstance(skill, str):
                continue
            skill_id = name_to_id.get(skill)
            if skill_id is not None:
                seen.add(int(skill_id))
        for skill_id in sorted(seen):
            counts[skill_id] = counts.get(skill_id, 0) + 1
    if not counts:
        max_id = max(name_to_id.values())
        return [0] * (max_id + 1)
    return _counts_to_vector(counts)


def skill_distribution_from_artifact(artifact: Any) -> list[int] | None:
    """Skill count vector derived from ``model.offer_index`` when present."""
    if not isinstance(artifact, Mapping):
        return None
    model = artifact.get("model")
    if not isinstance(model, Mapping):
        return None
    index = model.get("offer_index")
    if not isinstance(index, Sequence) or isinstance(index, (str, bytes)):
        return None
    counts: dict[int, int] = {}
    for item in index:
        if not isinstance(item, Mapping):
            continue
        skill_ids = item.get("skill_ids")
        if not isinstance(skill_ids, Sequence) or isinstance(skill_ids, (str, bytes)):
            continue
        seen = {
            int(skill_id)
            for skill_id in skill_ids
            if schema.is_int(skill_id) and skill_id >= 0
        }
        for skill_id in sorted(seen):
            counts[skill_id] = counts.get(skill_id, 0) + 1
    if not counts:
        return None
    return _counts_to_vector(counts)


def normalize_distribution(values: Any) -> list[float] | None:
    """Validate non-negative counts and normalize them to sum 1."""
    if values is None:
        return None
    if isinstance(values, (str, bytes, bytearray)) or not isinstance(values, Sequence):
        raise MonitorError("distribución de skills inválida: debe ser una lista de enteros")
    counts: list[float] = []
    for index, item in enumerate(values):
        if not schema.is_int(item) or item < 0:
            raise MonitorError(
                f"distribución de skills inválida: el elemento {index} debe ser un entero >= 0"
            )
        counts.append(float(item))
    total = sum(counts)
    if total <= 0:
        return None
    return [value / total for value in counts]


def total_variation_distance(previous: Any, current: Any) -> float | None:
    """Total variation distance between two count vectors (0..1, ``None`` if absent)."""
    left = normalize_distribution(previous)
    right = normalize_distribution(current)
    if left is None or right is None:
        return None
    length = max(len(left), len(right))
    left = left + [0.0] * (length - len(left))
    right = right + [0.0] * (length - len(right))
    distance = 0.5 * sum(abs(a - b) for a, b in zip(left, right))
    distance = min(1.0, max(0.0, distance))
    return round(distance, 6)


def volume_delta_ratio(previous: Any, current: Any) -> float | None:
    """Relative change of indexed offers ``(current - previous) / previous``."""
    if previous is None or current is None:
        return None
    if not schema.is_int(previous) or previous < 0:
        return None
    if not schema.is_int(current) or current < 0:
        return None
    if previous == 0:
        return 0.0 if current == 0 else None
    return round((current - previous) / previous, 6)


def _level_for(value: float | None, rule: Mapping[str, Any]) -> str:
    if value is None:
        return "none"
    if value >= float(rule["high"]):
        return "high"
    if value >= float(rule["warning"]):
        return "warning"
    return "none"


def evaluate_drift(
    current: Mapping[str, Any],
    previous: Mapping[str, Any] | None,
    config: Mapping[str, Any] | None = None,
) -> dict:
    """Compute the simple drift signal of the current run against the previous row."""
    cfg = _resolve_config(config)
    limit = _text_limit(cfg)
    drift_cfg = cfg["drift"]
    if previous is None:
        return {
            "previous_run_id": None,
            "volume_delta_ratio": None,
            "skill_distribution_tv": None,
            "drift_detected": False,
            "drift_level": "none",
            "drift_detail": "sin run anterior (baseline)",
        }
    if not isinstance(previous, Mapping):
        raise MonitorError("fila previa inválida: debe ser un objeto JSON")
    prev_indexed = previous.get("offers_indexed")
    curr_indexed = current.get("offers_indexed")
    volume = volume_delta_ratio(prev_indexed, curr_indexed)
    skill_tv = total_variation_distance(
        previous.get("skill_distribution"), current.get("skill_distribution")
    )
    volume_level = _level_for(
        abs(volume) if volume is not None else None, drift_cfg["volume_delta_ratio"]
    )
    skill_level = _level_for(skill_tv, drift_cfg["skill_distribution_tv"])
    level = max(
        (volume_level, skill_level),
        key=lambda item: _LEVEL_ORDER[item],
    )
    detail = _clip_text(
        f"volume_delta={_format_number(volume)}; skill_tv={_format_number(skill_tv)}",
        limit,
    )
    previous_run_id = previous.get("run_id")
    return {
        "previous_run_id": previous_run_id if isinstance(previous_run_id, str) else None,
        "volume_delta_ratio": volume,
        "skill_distribution_tv": skill_tv,
        "drift_detected": level != "none",
        "drift_level": level,
        "drift_detail": detail,
    }


# --- Alerts ----------------------------------------------------------------
def alert_level_for(alerts: Sequence[str]) -> str:
    """Derive the aggregate alert level from sorted alert codes."""
    if any(code in CRITICAL_ALERTS for code in alerts):
        return "critical"
    if alerts:
        return "warning"
    return "none"


def _metric_from_failure(failure: str) -> str:
    return failure.split("=", 1)[0].split(":", 1)[0].strip()


def _has_complete_metrics(row: Mapping[str, Any]) -> bool:
    if not isinstance(row.get("determinism_ok"), bool):
        return False
    return all(schema.is_number(row.get(metric)) for metric in METRIC_COLUMNS)


def _compute_alerts(
    row: Mapping[str, Any],
    previous_row: Mapping[str, Any] | None,
    config: Mapping[str, Any],
    *,
    thresholds: Mapping[str, Any] | None,
    age_days: int,
) -> list[str]:
    alerts: set[str] = set()
    if row.get("gate_status") == "rejected":
        alerts.add("gate_rejected")
    if row.get("run_status") == "degraded":
        alerts.add("run_degraded")
    if row.get("determinism_ok") is False:
        alerts.add("determinism_failed")
    if age_days > int(config["freshness"]["max_data_age_days"]):
        alerts.add("freshness_stale")
    if isinstance(previous_row, Mapping):
        for metric in METRIC_COLUMNS:
            rule = config["metric_drops"][metric]
            current_value = row.get(metric)
            previous_value = previous_row.get(metric)
            if not schema.is_number(current_value) or not schema.is_number(previous_value):
                continue
            tolerance = float(rule["tolerance"])
            if rule["direction"] == "higher_is_better":
                regressed = (float(previous_value) - float(current_value)) > tolerance + _METRIC_EPSILON
            else:
                regressed = (float(current_value) - float(previous_value)) > tolerance + _METRIC_EPSILON
            if regressed:
                alerts.add(f"metric_regression:{metric}")
    if thresholds is not None and _has_complete_metrics(row):
        payload = {metric: row.get(metric) for metric in METRIC_COLUMNS}
        payload["determinism_ok"] = bool(row.get("determinism_ok"))
        try:
            failures = evaluate.check_thresholds(payload, thresholds)
        except evaluate.EvaluationError as exc:
            raise MonitorError(f"umbrales inválidos para alertas: {exc}") from None
        for failure in failures:
            metric = _metric_from_failure(failure)
            if metric in METRIC_KEYS:
                alerts.add(f"threshold_failed:{metric}")
    return sorted(alerts)


def evaluate_alerts(
    row: Mapping[str, Any],
    previous_row: Mapping[str, Any] | None = None,
    config: Mapping[str, Any] | None = None,
    *,
    thresholds: Mapping[str, Any] | None = None,
    today: dt.date | dt.datetime | str | None = None,
    clock: Callable[[], Any] | None = None,
) -> dict:
    """Evaluate freshness, metric-drop, threshold and gate alerts for a row."""
    if not isinstance(row, Mapping):
        raise MonitorError("fila ops inválida: debe ser un objeto JSON")
    cfg = _resolve_config(config)
    resolved_today = _resolve_today(today, clock)
    data_date = row.get("data_date")
    date_errors = schema.check_date(data_date, "data_date")
    if date_errors:
        raise MonitorError("; ".join(date_errors))
    age_days = (resolved_today - dt.date.fromisoformat(data_date)).days
    if age_days < 0:
        raise MonitorError("data_date futura respecto de today")
    alerts = _compute_alerts(
        row, previous_row, cfg, thresholds=thresholds, age_days=age_days
    )
    return {
        "alerts": alerts,
        "alert_level": alert_level_for(alerts),
        "data_age_days": age_days,
    }


# --- Row building and validation -------------------------------------------
def _optional_text(value: Any, label: str, limit: int) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str):
        raise MonitorError(f"{label}: debe ser una cadena o null")
    text = " ".join(value.split())
    if not text:
        return None
    if len(text) > limit:
        raise MonitorError(f"{label}: supera {limit} caracteres")
    if features.scan_forbidden_content({label: text}):
        raise MonitorError(f"{label}: contiene contenido no permitido")
    return text


def _validate_count_map(counts: Any) -> dict[str, int | None]:
    result: dict[str, int | None] = {column: None for column in COUNT_COLUMNS}
    if counts is None:
        return result
    if not isinstance(counts, Mapping):
        raise MonitorError("counts inválido: debe ser un objeto JSON")
    unknown = sorted(set(counts) - set(COUNT_COLUMNS))
    if unknown:
        raise MonitorError(f"counts inválido: campo no permitido ({unknown[0]})")
    for key, value in counts.items():
        if value is None:
            continue
        if not schema.is_int(value) or value < 0:
            raise MonitorError(f"counts.{key}: debe ser un entero >= 0")
        result[key] = int(value)
    return result


def _extract_metrics(metrics: Any) -> dict[str, Any]:
    result: dict[str, Any] = {column: None for column in METRIC_COLUMNS}
    result["determinism_ok"] = None
    if metrics is None:
        return result
    if not isinstance(metrics, Mapping):
        raise MonitorError("metrics inválido: debe ser un objeto JSON")
    unknown = sorted(set(metrics) - set(METRIC_KEYS))
    if unknown:
        raise MonitorError(f"metrics inválido: métrica no permitida ({unknown[0]})")
    for key, value in metrics.items():
        if key == "determinism_ok":
            if value is None:
                continue
            if not isinstance(value, bool):
                raise MonitorError("metrics.determinism_ok: debe ser booleano")
            result[key] = value
            continue
        if value is None:
            continue
        if not schema.is_number(value) or value < 0 or value > 1:
            raise MonitorError(f"metrics.{key}: debe ser un número finito entre 0 y 1")
        result[key] = float(value)
    return result


def _model_version_pattern(contract_config: Mapping[str, Any] | None) -> str:
    if isinstance(contract_config, Mapping):
        pattern = contract_config.get("model_version_pattern")
        if isinstance(pattern, str) and pattern:
            return pattern
    return schema.MODEL_VERSION_RE.pattern


def _valid_model_version(
    value: Any,
    contract_config: Mapping[str, Any] | None,
    label: str = "model_version",
) -> list[str]:
    if value is None:
        return []
    if not isinstance(value, str) or not re.fullmatch(
        _model_version_pattern(contract_config), value
    ):
        return [f"{label}: formato esperado vYYYYMMDD-xxxxxxxx"]
    return []


def _distribution_from_artifact_or_offers(
    artifact: Any,
    artifact_bytes: Any,
    offers: Any,
    skill_distribution: Any,
) -> tuple[list[int] | None, str | None, int | None, int | None]:
    if artifact is not None and not isinstance(artifact, Mapping):
        raise MonitorError("artifact inválido: debe ser un objeto JSON")
    if artifact_bytes is not None and not isinstance(artifact_bytes, (bytes, bytearray)):
        raise MonitorError("artifact_bytes inválido: deben ser bytes")
    content_sha256 = None
    if isinstance(artifact, Mapping) and artifact.get("content_sha256") is not None:
        content_sha = artifact.get("content_sha256")
        errors = schema.check_sha256(content_sha, "artifact.content_sha256")
        if errors:
            raise MonitorError("; ".join(errors))
        content_sha256 = content_sha
    size_bytes = None
    artifact_sha256 = None
    if artifact_bytes is not None:
        size_bytes = len(bytes(artifact_bytes))
        artifact_sha256 = hashlib.sha256(bytes(artifact_bytes)).hexdigest()
    if skill_distribution is not None:
        normalize_distribution(skill_distribution)
        distribution = list(skill_distribution)
    elif offers is not None and isinstance(artifact, Mapping):
        distribution = skill_distribution_from_offers(offers, artifact)
    elif isinstance(artifact, Mapping):
        distribution = skill_distribution_from_artifact(artifact)
    else:
        distribution = None
    return distribution, content_sha256, size_bytes, artifact_sha256


def build_operations_row(
    *,
    run_id: Any,
    recorded_at: Any,
    run_status: Any,
    model_version: Any,
    data_date: Any,
    gate_status: Any,
    gate_reason: Any = None,
    metrics: Any = None,
    counts: Any = None,
    artifact: Any = None,
    artifact_bytes: Any = None,
    offers: Any = None,
    skill_distribution: Any = None,
    duration_seconds: Any = None,
    backend: Any = None,
    training_backend: Any = None,
    taxonomy_version: Any = None,
    thresholds_version: Any = None,
    bank_version: Any = None,
    previous_row: Mapping[str, Any] | None = None,
    thresholds: Mapping[str, Any] | None = None,
    config: Mapping[str, Any] | None = None,
    today: dt.date | dt.datetime | str | None = None,
    clock: Callable[[], Any] | None = None,
) -> dict:
    """Build and validate one ``ops.recommender_runs`` row."""
    cfg = _resolve_config(config)
    limit = _text_limit(cfg)
    if not isinstance(run_id, str) or not run_id.strip() or len(run_id) > limit:
        raise MonitorError("run_id inválido: debe ser una cadena no vacía")
    if "\n" in run_id or "\r" in run_id:
        raise MonitorError("run_id inválido: no puede contener saltos de línea")
    if not isinstance(recorded_at, str):
        raise MonitorError("recorded_at inválido: debe ser una marca temporal ISO-8601 UTC")
    timestamp_errors = schema.check_timestamp_utc(recorded_at, "recorded_at")
    if timestamp_errors:
        raise MonitorError("; ".join(timestamp_errors))
    if run_status not in RUN_STATUSES:
        raise MonitorError(f"run_status inválido: debe ser uno de {', '.join(RUN_STATUSES)}")
    if gate_status not in OPS_GATE_STATUSES:
        raise MonitorError(
            f"gate_status inválido: debe ser uno de {', '.join(OPS_GATE_STATUSES)}"
        )
    date_errors = schema.check_date(data_date, "data_date")
    if date_errors:
        raise MonitorError("; ".join(date_errors))
    resolved_today = _resolve_today(today, clock)
    age_days = (resolved_today - dt.date.fromisoformat(data_date)).days
    if age_days < 0:
        raise MonitorError("data_date futura respecto de today")
    resolved_version = model_version
    if isinstance(artifact, Mapping) and artifact.get("model_version") is not None:
        artifact_version = artifact.get("model_version")
        if resolved_version is None:
            resolved_version = artifact_version
        elif resolved_version != artifact_version:
            raise MonitorError("artefacto incoherente: model_version no coincide con la fila")
    version_errors = _valid_model_version(resolved_version, None)
    if version_errors:
        raise MonitorError("; ".join(version_errors))
    metric_values = _extract_metrics(metrics)
    count_values = _validate_count_map(counts)
    distribution, content_sha256, size_bytes, artifact_sha256 = (
        _distribution_from_artifact_or_offers(
            artifact, artifact_bytes, offers, skill_distribution
        )
    )
    if count_values.get("skills_indexed") is None and distribution is not None:
        count_values["skills_indexed"] = sum(1 for value in distribution if value > 0)
    duration_value = None
    if duration_seconds is not None:
        if not schema.is_number(duration_seconds) or duration_seconds < 0:
            raise MonitorError("duration_seconds inválido: debe ser un número finito >= 0")
        duration_value = float(duration_seconds)
    estimated_cost = estimate_cost_eur(duration_value, cfg)
    reason = sanitize_reason(gate_reason, limit)
    lineage = {
        "backend": _optional_text(backend, "backend", limit),
        "training_backend": _optional_text(training_backend, "training_backend", limit),
        "taxonomy_version": _optional_text(taxonomy_version, "taxonomy_version", limit),
        "thresholds_version": _optional_text(
            thresholds_version, "thresholds_version", limit
        ),
        "bank_version": _optional_text(bank_version, "bank_version", limit),
    }
    current = {
        "monitor_version": cfg["monitor_version"],
        "run_id": run_id.strip(),
        "recorded_at": recorded_at,
        "run_status": run_status,
        "model_version": resolved_version,
        "data_date": data_date,
        "gate_status": gate_status,
        "gate_reason": reason,
        **metric_values,
        **count_values,
        "size_bytes": size_bytes,
        "artifact_sha256": artifact_sha256,
        "content_sha256": content_sha256,
        "duration_seconds": duration_value,
        "estimated_cost_eur": estimated_cost,
        **lineage,
        "data_age_days": age_days,
        "skill_distribution": distribution,
    }
    drift = evaluate_drift(current, previous_row, cfg)
    current.update(drift)
    alerts = _compute_alerts(
        current, previous_row, cfg, thresholds=thresholds, age_days=age_days
    )
    current["alerts"] = alerts
    current["alert_level"] = alert_level_for(alerts)
    row = {name: current.get(name) for name in OPS_COLUMN_NAMES}
    row_errors = validate_operations_row(row, cfg)
    if row_errors:
        raise MonitorError("fila ops inválida: " + "; ".join(row_errors[:6]))
    return row


def validate_operations_row(
    row: Any,
    config: Mapping[str, Any] | None = None,
    contract_config: Mapping[str, Any] | None = None,
) -> list[str]:
    """Validate one ops row against the closed allowlist and invariants."""
    cfg = config if isinstance(config, Mapping) else get_default_monitor_config()
    limit = _text_limit(cfg)
    errors = schema.check_object(row, "", OPS_COLUMN_NAMES)
    if not isinstance(row, dict):
        return errors
    if "monitor_version" in row:
        value = row["monitor_version"]
        if not isinstance(value, str) or not _MONITOR_VERSION_RE.match(value):
            errors.append("monitor_version: formato esperado monitor_vN")
        elif value != cfg.get("monitor_version"):
            errors.append("monitor_version: no coincide con la configuración")
    if "run_id" in row:
        errors.extend(
            schema.check_single_line(
                row["run_id"], "run_id", non_empty=True, max_length=limit
            )
        )
    if "recorded_at" in row:
        errors.extend(schema.check_timestamp_utc(row["recorded_at"], "recorded_at"))
    if "run_status" in row and row["run_status"] not in RUN_STATUSES:
        errors.append("run_status: estado no permitido")
    if "model_version" in row:
        errors.extend(_valid_model_version(row["model_version"], contract_config))
    if "data_date" in row:
        errors.extend(schema.check_date(row["data_date"], "data_date"))
    if "gate_status" in row and row["gate_status"] not in OPS_GATE_STATUSES:
        errors.append("gate_status: estado no permitido")
    if "gate_reason" in row:
        errors.extend(
            schema.check_single_line(
                row["gate_reason"],
                "gate_reason",
                nullable=True,
                max_length=limit,
            )
        )
    for column in METRIC_COLUMNS:
        if column in row:
            errors.extend(
                schema.check_number(
                    row[column], column, nullable=True, minimum=0, maximum=1
                )
            )
    if "determinism_ok" in row and row["determinism_ok"] is not None:
        errors.extend(schema.check_bool(row["determinism_ok"], "determinism_ok"))
    for column in COUNT_COLUMNS:
        if column in row and row[column] is not None:
            value = row[column]
            if not schema.is_int(value) or value < 0:
                errors.append(f"{column}: debe ser un entero >= 0")
    if "size_bytes" in row and row["size_bytes"] is not None:
        value = row["size_bytes"]
        if not schema.is_int(value) or value <= 0:
            errors.append("size_bytes: debe ser un entero > 0")
    for column in ("artifact_sha256", "content_sha256"):
        if column in row and row[column] is not None:
            errors.extend(schema.check_sha256(row[column], column))
    for column in ("duration_seconds", "estimated_cost_eur"):
        if column in row:
            errors.extend(
                schema.check_number(row[column], column, nullable=True, minimum=0)
            )
    for column in (
        "backend",
        "training_backend",
        "taxonomy_version",
        "thresholds_version",
        "bank_version",
        "previous_run_id",
    ):
        if column in row:
            errors.extend(
                schema.check_single_line(
                    row[column], column, nullable=True, max_length=limit
                )
            )
    if "data_age_days" in row:
        value = row["data_age_days"]
        if not schema.is_int(value) or value < 0:
            errors.append("data_age_days: debe ser un entero >= 0")
    if "volume_delta_ratio" in row:
        errors.extend(
            schema.check_number(row["volume_delta_ratio"], "volume_delta_ratio", nullable=True)
        )
    if "skill_distribution_tv" in row:
        errors.extend(
            schema.check_number(
                row["skill_distribution_tv"],
                "skill_distribution_tv",
                nullable=True,
                minimum=0,
                maximum=1,
            )
        )
    if "drift_detected" in row:
        errors.extend(schema.check_bool(row["drift_detected"], "drift_detected"))
    if "drift_level" in row and row["drift_level"] not in DRIFT_LEVELS:
        errors.append("drift_level: nivel no permitido")
    if "drift_detail" in row:
        errors.extend(
            schema.check_single_line(
                row["drift_detail"], "drift_detail", max_length=limit
            )
        )
    if "drift_detected" in row and "drift_level" in row:
        if isinstance(row["drift_detected"], bool) and row["drift_level"] in DRIFT_LEVELS:
            if row["drift_detected"] != (row["drift_level"] != "none"):
                errors.append("drift_detected: incoherente con drift_level")
    alerts = row.get("alerts")
    if "alerts" in row:
        if not isinstance(alerts, list):
            errors.append("alerts: debe ser una lista de códigos")
        else:
            seen: set[str] = set()
            all_strings = True
            for index, code in enumerate(alerts):
                if not isinstance(code, str) or not _ALERT_RE.match(code):
                    errors.append(f"alerts[{index}]: código de alerta inválido")
                    all_strings = False
                    continue
                if len(code) > limit:
                    errors.append(f"alerts[{index}]: supera {limit} caracteres")
                if code in seen:
                    errors.append(f"alerts[{index}]: código duplicado")
                seen.add(code)
            if all_strings and alerts != sorted(alerts):
                errors.append("alerts: los códigos deben estar ordenados")
    if "alert_level" in row and row["alert_level"] not in ALERT_LEVELS:
        errors.append("alert_level: nivel no permitido")
    if isinstance(alerts, list) and row.get("alert_level") in ALERT_LEVELS:
        if all(isinstance(code, str) for code in alerts):
            if row["alert_level"] != alert_level_for(alerts):
                errors.append("alert_level: incoherente con alerts")
    distribution = row.get("skill_distribution")
    if "skill_distribution" in row and distribution is not None:
        if isinstance(distribution, (str, bytes, bytearray)) or not isinstance(
            distribution, list
        ):
            errors.append("skill_distribution: debe ser una lista de enteros >= 0")
        else:
            for index, item in enumerate(distribution):
                if not schema.is_int(item) or item < 0:
                    errors.append(
                        f"skill_distribution[{index}]: debe ser un entero >= 0"
                    )
    if row.get("run_status") == "published" and row.get("gate_status") != "promoted":
        errors.append("run_status: published requiere gate_status promoted")
    if row.get("run_status") == "published":
        for column in ("model_version", "size_bytes", "artifact_sha256", "content_sha256"):
            if row.get(column) is None:
                errors.append(f"{column}: obligatorio en una fila published")
    if row.get("run_status") == "rejected" and row.get("gate_status") != "rejected":
        errors.append("run_status: rejected requiere gate_status rejected")
    if row.get("determinism_ok") is False and "determinism_failed" not in (
        alerts if isinstance(alerts, list) else []
    ):
        errors.append("alerts: determinism_ok=false requiere determinism_failed")
    errors.extend(
        f"ops.recommender_runs: {error}" for error in features.scan_forbidden_content(row)
    )
    return errors


# --- Readback verification -------------------------------------------------
def _values_equal(left: Any, right: Any) -> bool:
    if left is None or right is None:
        return left is None and right is None
    if isinstance(left, bool) or isinstance(right, bool):
        return (
            isinstance(left, bool)
            and isinstance(right, bool)
            and left == right
        )
    if schema.is_number(left) and schema.is_number(right):
        return abs(float(left) - float(right)) <= _METRIC_EPSILON
    if isinstance(left, (list, tuple)) and isinstance(right, (list, tuple)):
        return len(left) == len(right) and all(
            _values_equal(a, b) for a, b in zip(left, right)
        )
    return left == right


def check_readback(
    expected_row: Mapping[str, Any],
    readback_rows: Any,
    config: Mapping[str, Any] | None = None,
) -> dict:
    """Compare the row written with the rows read back for the same ``run_id``."""
    if not isinstance(expected_row, Mapping):
        raise MonitorError("fila esperada inválida: debe ser un objeto JSON")
    if config is not None:
        _resolve_config(config)
    rows = parse_ops_rows(readback_rows)
    run_id = expected_row.get("run_id")
    matches = [row for row in rows if row.get("run_id") == run_id]
    mismatched: list[str] = []
    if len(matches) == 1:
        for column in OPS_COLUMN_NAMES:
            if not _values_equal(expected_row.get(column), matches[0].get(column)):
                mismatched.append(column)
    return {
        "ok": len(matches) == 1 and not mismatched,
        "rows_for_run": len(matches),
        "mismatched_columns": mismatched,
    }


def canonical_ops_json(row: Mapping[str, Any]) -> bytes:
    """Return the canonical JSON bytes of an ops row (fails if not serializable)."""
    if not isinstance(row, Mapping):
        raise MonitorError("fila ops inválida: debe ser un objeto JSON")
    try:
        return contract.canonical_json_bytes(dict(row))
    except (TypeError, ValueError):
        raise MonitorError("fila ops no serializable como JSON canónico") from None
