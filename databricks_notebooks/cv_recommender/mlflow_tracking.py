"""MLflow tracking and registry adapter for the CV recommender (spec 017, T-06).

Standard library only at module level. The real Databricks MLflow client
imports ``mlflow``/``MlflowClient`` lazily inside its methods and is never
required by tests or the offline CLI. The adapter logs closed sets of params
and metrics plus canonical artifacts and registers a version with the
``challenger`` alias only (promotion to ``champion`` belongs to the gate in
T-07). When the Unity Catalog registry is unavailable, an approved versioned
local fallback stores immutable version directories with a manifest and a
``challenger`` alias pointer. Error messages are readable, typed and never
echo client exceptions, credentials, PII or absolute paths.
"""
from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping, Protocol

from cv_recommender import contract, features, schema, training

EXPERIMENT_NAME = "talent-market-lens/cv-recommender"
TRACKING_URI = "databricks"
REGISTRY_URI = "databricks-uc"
MODEL_NAME = "talent_market_lens_cv_recommender"
MODEL_SCHEMA = "ops"
DEFAULT_MODEL_CATALOG = "job_offers"
CHALLENGER_ALIAS = "challenger"
MODEL_ARTIFACT_FILENAME = "recommender.json"
EVAL_REPORT_FILENAME = "eval_report.json"
ARTIFACT_FILENAMES = (MODEL_ARTIFACT_FILENAME, EVAL_REPORT_FILENAME)
LOCAL_MODELS_DIRNAME = "models"
LOCAL_ALIASES_DIRNAME = "aliases"
MANIFEST_FILENAME = "manifest.json"

ALLOWED_TRACKING_METRIC_KEYS = frozenset(schema.EVAL_ALLOWED_METRICS) | {
    "artifact_size_bytes"
}
_REQUIRED_MANIFEST_METRIC_KEYS = schema.EVAL_REQUIRED_METRICS + (
    "determinism_ok",
    "artifact_size_bytes",
)
MANIFEST_KEYS = (
    "model_name",
    "version",
    "alias",
    "content_sha256",
    "artifact_sha256",
    "size_bytes",
    "data_date",
    "trained_at",
    "git_commit",
    "schema_version",
    "taxonomy_version",
    "features_version",
    "ranking_version",
    "thresholds_version",
    "embedding_dim",
    "seed",
    "backend",
    "bank_version",
    "metrics",
)
ALIAS_POINTER_KEYS = (
    "alias",
    "model_name",
    "version",
    "content_sha256",
    "artifact_sha256",
    "size_bytes",
    "data_date",
    "git_commit",
)

_CATALOG_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
_PATH_COMPONENT_RE = re.compile(r"^[A-Za-z0-9_][A-Za-z0-9_.-]*$")
_ALIAS_RE = re.compile(r"^[a-z][a-z0-9_]*$")


class MlflowTrackingError(ValueError):
    """Readable tracking/registry error (user-facing message in Spanish)."""


class LocalRegistryError(MlflowTrackingError):
    """Readable local fallback registry error (user-facing message in Spanish)."""


class TrackingClient(Protocol):
    """Injectable MLflow tracking/registry client interface."""

    def start_run(self, experiment_name: str) -> str: ...

    def log_params(self, run_id: str, params: Mapping[str, str]) -> None: ...

    def log_metrics(
        self, run_id: str, metrics: Mapping[str, float | int]
    ) -> None: ...

    def log_artifacts(
        self, run_id: str, artifacts: Mapping[str, bytes]
    ) -> None: ...

    def register_model_version(
        self, model_name: str, run_id: str, artifact_path: str
    ) -> str: ...

    def set_model_alias(
        self, model_name: str, alias: str, version: str
    ) -> None: ...

    def end_run(self, run_id: str) -> None: ...


@dataclass(frozen=True)
class TrackingPayload:
    """Validated params, metrics and canonical artifact bytes for one run."""

    params: dict[str, str]
    metrics: dict[str, float | int]
    artifacts: dict[str, bytes]


@dataclass(frozen=True)
class TrackingOutcome:
    """Result of logging a training run in MLflow or the local fallback."""

    backend: str
    experiment: str | None
    run_id: str | None
    model_name: str
    model_version: str
    registry_version: str
    alias: str
    params: dict[str, str]
    metrics: dict[str, float | int]
    artifact_names: tuple[str, ...]
    manifest: dict | None = None


@dataclass(frozen=True)
class LocalVersion:
    """One immutable local fallback version and its alias pointer state."""

    model_name: str
    version: str
    alias: str
    manifest: dict
    created: bool
    alias_updated: bool


# --- Names and validators --------------------------------------------------
def registered_model_name(catalog: str = DEFAULT_MODEL_CATALOG) -> str:
    """Return the three-part Unity Catalog model name (catalog parameterized)."""
    if not isinstance(catalog, str) or not _CATALOG_RE.fullmatch(catalog):
        raise MlflowTrackingError(
            "catálogo inválido: usa un identificador UC válido (letras, números o _)"
        )
    return f"{catalog}.{MODEL_SCHEMA}.{MODEL_NAME}"


def _is_safe_model_name(value: Any) -> bool:
    return (
        isinstance(value, str)
        and bool(_PATH_COMPONENT_RE.fullmatch(value))
        and ".." not in value
        and value not in (".", "..")
    )


def _validate_model_name(model_name: Any) -> str:
    if not _is_safe_model_name(model_name):
        raise LocalRegistryError("nombre de modelo inválido para el registro local")
    return model_name


def _validate_alias(alias: Any) -> str:
    if not isinstance(alias, str) or not _ALIAS_RE.fullmatch(alias):
        raise MlflowTrackingError("alias inválido")
    if alias != CHALLENGER_ALIAS:
        raise MlflowTrackingError(
            "solo se permite el alias challenger; la promoción a champion es del gate"
        )
    return alias


# --- Tracking payload ------------------------------------------------------
def _validate_canonical_artifact_bytes(name: str, raw: Any) -> bytes:
    if not isinstance(raw, (bytes, bytearray)):
        raise MlflowTrackingError(f"artefacto inválido ({name}): deben ser bytes")
    data = bytes(raw)
    if not data:
        raise MlflowTrackingError(f"artefacto inválido ({name}): está vacío")
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        raise MlflowTrackingError(
            f"artefacto inválido ({name}): no es UTF-8"
        ) from None
    try:
        parsed = contract.loads_strict(text)
    except ValueError:
        raise MlflowTrackingError(
            f"artefacto inválido ({name}): no es JSON estricto"
        ) from None
    try:
        canonical = contract.canonical_json_bytes(parsed)
    except (TypeError, ValueError):
        raise MlflowTrackingError(
            f"artefacto inválido ({name}): no es serializable"
        ) from None
    if canonical != data:
        raise MlflowTrackingError(
            f"artefacto inválido ({name}): debe estar en JSON canónico"
        )
    scan_errors = features.scan_forbidden_content(parsed)
    if scan_errors:
        raise MlflowTrackingError(
            f"artefacto con contenido prohibido ({name}): " + "; ".join(scan_errors)
        )
    return data


def build_tracking_payload(result: training.TrainingResult) -> TrackingPayload:
    """Build and scan the closed params/metrics/artifacts payload for a run."""
    if not isinstance(result, training.TrainingResult):
        raise MlflowTrackingError("resultado de entrenamiento inválido")
    if not isinstance(result.params, Mapping):
        raise MlflowTrackingError("parámetros inválidos: debe ser un objeto JSON")
    if set(result.params) != set(training.TRACKING_PARAM_KEYS):
        raise MlflowTrackingError(
            "parámetros inválidos: no coinciden con el conjunto cerrado de tracking"
        )
    params: dict[str, str] = {}
    for key in training.TRACKING_PARAM_KEYS:
        value = result.params[key]
        if (
            not isinstance(value, str)
            or not value
            or "\n" in value
            or "\r" in value
            or len(value) > 120
        ):
            raise MlflowTrackingError(f"parámetro inválido: {key}")
        params[key] = value
    param_scan = features.scan_forbidden_content(params)
    if param_scan:
        raise MlflowTrackingError(
            "parámetros con contenido prohibido: " + "; ".join(param_scan)
        )

    if not isinstance(result.report, Mapping):
        raise MlflowTrackingError("informe de evaluación inválido")
    report_errors = schema.validate_eval_report(result.report)
    if report_errors:
        raise MlflowTrackingError(
            "informe de evaluación inválido: " + "; ".join(report_errors)
        )
    report_metrics = result.report["metrics"]
    metrics: dict[str, float | int] = {}
    for key in sorted(report_metrics):
        if key not in schema.EVAL_ALLOWED_METRICS:
            raise MlflowTrackingError(f"métrica no permitida para tracking: {key}")
        value = report_metrics[key]
        if key == "determinism_ok":
            if not isinstance(value, bool):
                raise MlflowTrackingError("métrica determinism_ok inválida")
            metrics[key] = 1 if value else 0
        else:
            if not schema.is_number(value):
                raise MlflowTrackingError(f"métrica no numérica o no finita: {key}")
            metrics[key] = value
    if "determinism_ok" not in metrics:
        raise MlflowTrackingError("métrica obligatoria ausente: determinism_ok")
    artifact_bytes = _validate_canonical_artifact_bytes(
        MODEL_ARTIFACT_FILENAME, result.artifact_bytes
    )
    report_bytes = _validate_canonical_artifact_bytes(
        EVAL_REPORT_FILENAME, result.report_bytes
    )
    metrics["artifact_size_bytes"] = len(artifact_bytes)
    metrics = {key: metrics[key] for key in sorted(metrics)}
    artifacts = {
        MODEL_ARTIFACT_FILENAME: artifact_bytes,
        EVAL_REPORT_FILENAME: report_bytes,
    }
    return TrackingPayload(params=params, metrics=metrics, artifacts=artifacts)


# --- Manifest and alias pointer validation ---------------------------------
def _check_manifest_metrics(
    value: Any, size_bytes: Any, prefix: str
) -> list[str]:
    if not isinstance(value, dict):
        return [f"{prefix}: debe ser un objeto numérico"]
    errors: list[str] = []
    for key in _REQUIRED_MANIFEST_METRIC_KEYS:
        if key not in value:
            errors.append(f"{prefix}.{key}: campo obligatorio ausente")
    if not any(key in value for key in schema.EVAL_ABSTENTION_METRICS):
        errors.append(f"{prefix}: debe declarar abstention_accuracy o abstention_rate")
    for key, item in value.items():
        key_path = f"{prefix}.{key}"
        if key not in ALLOWED_TRACKING_METRIC_KEYS:
            errors.append(f"{key_path}: métrica no permitida")
        elif key == "determinism_ok":
            if isinstance(item, bool) or not schema.is_int(item) or item not in (0, 1):
                errors.append(f"{key_path}: debe ser 0 o 1")
        elif key == "artifact_size_bytes":
            if not schema.is_int(item) or item <= 0:
                errors.append(f"{key_path}: debe ser un entero > 0")
        elif not schema.is_number(item):
            errors.append(f"{key_path}: debe ser un número finito")
    if "artifact_size_bytes" in value and isinstance(size_bytes, int) and not isinstance(
        size_bytes, bool
    ):
        if value["artifact_size_bytes"] != size_bytes:
            errors.append(f"{prefix}.artifact_size_bytes: no coincide con size_bytes")
    return errors


def validate_manifest(payload: Any, source: str = MANIFEST_FILENAME) -> list[str]:
    """Validate a local registry manifest and return readable findings."""
    if not isinstance(payload, dict):
        return [f"{source}: debe ser un objeto JSON"]
    errors: list[str] = []
    for key in MANIFEST_KEYS:
        if key not in payload:
            errors.append(f"{source}.{key}: campo obligatorio ausente")
    for key in payload:
        if key not in MANIFEST_KEYS:
            errors.append(f"{source}.{key}: campo no permitido")
    if "model_name" in payload and not _is_safe_model_name(payload["model_name"]):
        errors.append(f"{source}.model_name: nombre de modelo inválido")
    if "version" in payload:
        version = payload["version"]
        if not isinstance(version, str) or not schema.MODEL_VERSION_RE.fullmatch(version):
            errors.append(f"{source}.version: formato esperado vYYYYMMDD-xxxxxxxx")
    if "alias" in payload and payload["alias"] != CHALLENGER_ALIAS:
        errors.append(f"{source}.alias: debe ser '{CHALLENGER_ALIAS}'")
    for key in ("content_sha256", "artifact_sha256"):
        if key in payload:
            errors.extend(schema.check_sha256(payload[key], f"{source}.{key}"))
    if "size_bytes" in payload:
        size = payload["size_bytes"]
        if not schema.is_int(size) or size <= 0:
            errors.append(f"{source}.size_bytes: debe ser un entero > 0")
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
    if "schema_version" in payload:
        schema_version = payload["schema_version"]
        if (
            not schema.is_int(schema_version)
            or schema_version != schema.SCHEMA_VERSION
        ):
            errors.append(
                f"{source}.schema_version: debe ser el entero {schema.SCHEMA_VERSION}"
            )
    for key in (
        "taxonomy_version",
        "features_version",
        "ranking_version",
        "thresholds_version",
        "bank_version",
    ):
        if key in payload:
            errors.extend(schema.check_string(payload[key], f"{source}.{key}"))
    if "embedding_dim" in payload:
        embedding_dim = payload["embedding_dim"]
        if not schema.is_int(embedding_dim) or embedding_dim <= 0:
            errors.append(f"{source}.embedding_dim: debe ser un entero > 0")
    if "seed" in payload and not schema.is_int(payload["seed"]):
        errors.append(f"{source}.seed: debe ser un entero")
    if "backend" in payload:
        backend = payload["backend"]
        if not isinstance(backend, str) or backend not in ("pure", "numpy"):
            errors.append(f"{source}.backend: debe ser 'pure' o 'numpy'")
    if "metrics" in payload:
        errors.extend(
            _check_manifest_metrics(
                payload["metrics"], payload.get("size_bytes"), f"{source}.metrics"
            )
        )
    scan_errors = features.scan_forbidden_content(payload)
    errors.extend(f"{source}: {error}" for error in scan_errors)
    return errors


def validate_alias_pointer(payload: Any, source: str = "alias.json") -> list[str]:
    """Validate a local alias pointer and return readable findings."""
    if not isinstance(payload, dict):
        return [f"{source}: debe ser un objeto JSON"]
    errors: list[str] = []
    for key in ALIAS_POINTER_KEYS:
        if key not in payload:
            errors.append(f"{source}.{key}: campo obligatorio ausente")
    for key in payload:
        if key not in ALIAS_POINTER_KEYS:
            errors.append(f"{source}.{key}: campo no permitido")
    if "alias" in payload and payload["alias"] != CHALLENGER_ALIAS:
        errors.append(f"{source}.alias: debe ser '{CHALLENGER_ALIAS}'")
    if "model_name" in payload and not _is_safe_model_name(payload["model_name"]):
        errors.append(f"{source}.model_name: nombre de modelo inválido")
    if "version" in payload:
        version = payload["version"]
        if not isinstance(version, str) or not schema.MODEL_VERSION_RE.fullmatch(version):
            errors.append(f"{source}.version: formato esperado vYYYYMMDD-xxxxxxxx")
    for key in ("content_sha256", "artifact_sha256"):
        if key in payload:
            errors.extend(schema.check_sha256(payload[key], f"{source}.{key}"))
    if "size_bytes" in payload:
        size = payload["size_bytes"]
        if not schema.is_int(size) or size <= 0:
            errors.append(f"{source}.size_bytes: debe ser un entero > 0")
    if "data_date" in payload:
        errors.extend(schema.check_date(payload["data_date"], f"{source}.data_date"))
    if "git_commit" in payload:
        errors.extend(
            schema.check_git_commit(payload["git_commit"], f"{source}.git_commit")
        )
    scan_errors = features.scan_forbidden_content(payload)
    errors.extend(f"{source}: {error}" for error in scan_errors)
    return errors


# --- Local fallback registry -----------------------------------------------
def _manifest_for_result(
    result: training.TrainingResult,
    payload: TrackingPayload,
    model_name: str,
    alias: str,
) -> dict:
    artifact_bytes = payload.artifacts[MODEL_ARTIFACT_FILENAME]
    lineage = result.lineage
    manifest = {
        "model_name": model_name,
        "version": result.model_version,
        "alias": alias,
        "content_sha256": result.content_sha256,
        "artifact_sha256": hashlib.sha256(artifact_bytes).hexdigest(),
        "size_bytes": len(artifact_bytes),
        "data_date": lineage["data_date"],
        "trained_at": lineage["trained_at"],
        "git_commit": lineage["git_commit"],
        "schema_version": lineage["schema_version"],
        "taxonomy_version": lineage["taxonomy_version"],
        "features_version": lineage["features_version"],
        "ranking_version": lineage["ranking_version"],
        "thresholds_version": lineage["thresholds_version"],
        "embedding_dim": lineage["embedding_dim"],
        "seed": lineage["seed"],
        "backend": lineage["backend"],
        "bank_version": result.bank_version,
        "metrics": dict(payload.metrics),
    }
    return {key: manifest[key] for key in MANIFEST_KEYS}


class LocalArtifactRegistry:
    """Versioned local fallback registry under an injected root directory.

    Layout: ``<root>/models/<model_name>/<version>/recommender.json``,
    ``eval_report.json`` and ``manifest.json``; the ``challenger`` alias points
    to the active version through ``<root>/models/<model_name>/aliases/
    challenger.json``. Versions are immutable and idempotent by content hash.
    """

    def __init__(self, root: Path | str):
        if root is None or (isinstance(root, str) and not root.strip()):
            raise LocalRegistryError("root del registro local inválido")
        try:
            self.root = Path(root)
        except TypeError:
            raise LocalRegistryError("root del registro local inválido") from None

    def _publish(
        self,
        result: training.TrainingResult,
        payload: TrackingPayload,
        model_name: str,
        alias: str,
    ) -> LocalVersion:
        manifest = _manifest_for_result(result, payload, model_name, alias)
        manifest_errors = validate_manifest(manifest)
        if manifest_errors:
            raise LocalRegistryError(
                "manifiesto local inválido: " + "; ".join(manifest_errors)
            )
        manifest_bytes = contract.canonical_json_bytes(manifest)
        model_dir = self.root / LOCAL_MODELS_DIRNAME / model_name
        version_dir = model_dir / result.model_version
        if version_dir.exists():
            if not version_dir.is_dir():
                raise LocalRegistryError(
                    f"la versión local {result.model_version} no es un directorio válido"
                )
            existing_manifest = self._load_manifest(version_dir)
            if existing_manifest["content_sha256"] != result.content_sha256:
                raise LocalRegistryError(
                    f"la versión local {result.model_version} ya existe con contenido distinto"
                )
            if existing_manifest["model_name"] != model_name:
                raise LocalRegistryError(
                    f"la versión local {result.model_version} pertenece a otro modelo"
                )
            artifact_path = version_dir / MODEL_ARTIFACT_FILENAME
            report_path = version_dir / EVAL_REPORT_FILENAME
            try:
                existing_artifact = artifact_path.read_bytes()
                existing_report = report_path.read_bytes()
            except OSError:
                raise LocalRegistryError(
                    f"la versión local {result.model_version} está incompleta"
                ) from None
            # The evaluation report is deterministic for the same artifact and
            # bank, so an existing copy must match the expected canonical bytes.
            if (
                len(existing_artifact) != existing_manifest["size_bytes"]
                or hashlib.sha256(existing_artifact).hexdigest()
                != existing_manifest["artifact_sha256"]
                or existing_report != payload.artifacts[EVAL_REPORT_FILENAME]
            ):
                raise LocalRegistryError(
                    f"la versión local {result.model_version} está corrupta"
                )
            published_manifest = existing_manifest
            created = False
        else:
            try:
                model_dir.mkdir(parents=True, exist_ok=True)
                version_dir.mkdir(parents=False, exist_ok=False)
                (version_dir / MODEL_ARTIFACT_FILENAME).write_bytes(
                    payload.artifacts[MODEL_ARTIFACT_FILENAME]
                )
                (version_dir / EVAL_REPORT_FILENAME).write_bytes(
                    payload.artifacts[EVAL_REPORT_FILENAME]
                )
                (version_dir / MANIFEST_FILENAME).write_bytes(manifest_bytes)
            except OSError:
                raise LocalRegistryError(
                    "no se pudo escribir la versión en el registro local"
                ) from None
            published_manifest = manifest
            created = True
        alias_dir = model_dir / LOCAL_ALIASES_DIRNAME
        try:
            alias_dir.mkdir(parents=True, exist_ok=True)
        except OSError:
            raise LocalRegistryError(
                "no se pudo preparar el alias del registro local"
            ) from None
        alias_payload = {
            "alias": alias,
            "model_name": model_name,
            "version": published_manifest["version"],
            "content_sha256": published_manifest["content_sha256"],
            "artifact_sha256": published_manifest["artifact_sha256"],
            "size_bytes": published_manifest["size_bytes"],
            "data_date": published_manifest["data_date"],
            "git_commit": published_manifest["git_commit"],
        }
        alias_errors = validate_alias_pointer(alias_payload)
        if alias_errors:
            raise LocalRegistryError(
                "alias local inválido: " + "; ".join(alias_errors)
            )
        alias_bytes = contract.canonical_json_bytes(alias_payload)
        alias_path = alias_dir / f"{alias}.json"
        alias_updated = False
        try:
            if not alias_path.is_file() or alias_path.read_bytes() != alias_bytes:
                alias_path.write_bytes(alias_bytes)
                alias_updated = True
        except OSError:
            raise LocalRegistryError(
                "no se pudo actualizar el alias del registro local"
            ) from None
        return LocalVersion(
            model_name=model_name,
            version=published_manifest["version"],
            alias=alias,
            manifest=published_manifest,
            created=created,
            alias_updated=alias_updated,
        )

    def _load_manifest(self, version_dir: Path) -> dict:
        path = version_dir / MANIFEST_FILENAME
        try:
            text = path.read_text(encoding="utf-8")
        except OSError:
            raise LocalRegistryError("no se pudo leer el manifiesto local") from None
        try:
            manifest = contract.loads_strict(text)
        except ValueError:
            raise LocalRegistryError("manifiesto local inválido: JSON no válido") from None
        errors = validate_manifest(manifest)
        if errors:
            raise LocalRegistryError(
                "manifiesto local inválido: " + "; ".join(errors)
            )
        return manifest

    def publish(
        self,
        result: training.TrainingResult,
        *,
        model_name: str,
        alias: str = CHALLENGER_ALIAS,
    ) -> LocalVersion:
        """Publish an immutable version and point the ``challenger`` alias to it."""
        safe_model_name = _validate_model_name(model_name)
        safe_alias = _validate_alias(alias)
        if not isinstance(result, training.TrainingResult):
            raise LocalRegistryError("resultado de entrenamiento inválido")
        payload = build_tracking_payload(result)
        return self._publish(result, payload, safe_model_name, safe_alias)

    def load_alias(
        self, model_name: str, alias: str = CHALLENGER_ALIAS
    ) -> dict:
        """Load and validate the alias pointer stored under this root."""
        safe_model_name = _validate_model_name(model_name)
        safe_alias = _validate_alias(alias)
        path = (
            self.root
            / LOCAL_MODELS_DIRNAME
            / safe_model_name
            / LOCAL_ALIASES_DIRNAME
            / f"{safe_alias}.json"
        )
        try:
            text = path.read_text(encoding="utf-8")
        except OSError:
            raise LocalRegistryError("no se pudo leer el alias local") from None
        try:
            pointer = contract.loads_strict(text)
        except ValueError:
            raise LocalRegistryError("alias local inválido: JSON no válido") from None
        errors = validate_alias_pointer(pointer)
        if errors:
            raise LocalRegistryError("alias local inválido: " + "; ".join(errors))
        return pointer

    def load_manifest(self, model_name: str, version: str) -> dict:
        """Load and validate a stored version manifest."""
        safe_model_name = _validate_model_name(model_name)
        if not isinstance(version, str) or not schema.MODEL_VERSION_RE.fullmatch(version):
            raise LocalRegistryError("versión local inválida")
        return self._load_manifest(
            self.root / LOCAL_MODELS_DIRNAME / safe_model_name / version
        )


# --- Real Databricks MLflow client (lazy imports) --------------------------
class DatabricksMlflowClient:
    """Real MLflow tracking + Unity Catalog registry client for Databricks.

    ``mlflow`` and ``MlflowClient`` are imported only inside methods at
    runtime; the tracking URI is ``databricks`` and the registry URI is
    ``databricks-uc``. Availability, permissions and the runtime client version
    remain ``[NO VERIFICADO]`` until the T-07 dev run.
    """

    def __init__(self):
        self._mlflow = None
        self._client = None

    def _load(self):
        if self._mlflow is not None and self._client is not None:
            return self._mlflow, self._client
        mlflow_module = None
        client_class = None
        imported = False
        try:
            import mlflow as mlflow_imported  # lazy: runtime only
            from mlflow.tracking import MlflowClient as client_imported
        except Exception:
            imported = False
        else:
            mlflow_module = mlflow_imported
            client_class = client_imported
            imported = True
        if not imported:
            raise MlflowTrackingError("MLflow no está disponible en este entorno")
        client_instance = None
        try:
            mlflow_module.set_tracking_uri(TRACKING_URI)
            mlflow_module.set_registry_uri(REGISTRY_URI)
            client_instance = client_class()
        except Exception:
            configured = False
        else:
            configured = client_instance is not None
        if not configured:
            raise MlflowTrackingError("no se pudo inicializar el cliente de MLflow")
        self._mlflow = mlflow_module
        self._client = client_instance
        return self._mlflow, self._client

    def start_run(self, experiment_name: str) -> str:
        mlflow, client = self._load()
        run_id = None
        try:
            experiment = client.get_experiment_by_name(experiment_name)
            if experiment is None:
                experiment_id = client.create_experiment(experiment_name)
            else:
                experiment_id = experiment.experiment_id
            run = mlflow.start_run(experiment_id=experiment_id)
            run_id = run.info.run_id
        except Exception:
            started = False
        else:
            started = isinstance(run_id, str) and bool(run_id.strip())
        if not started:
            raise MlflowTrackingError("no se pudo iniciar el run de MLflow")
        return run_id

    def _active_matches(self, mlflow, run_id: str) -> bool:
        active = mlflow.active_run()
        return active is not None and active.info.run_id == run_id

    def log_params(self, run_id: str, params: Mapping[str, str]) -> None:
        mlflow, _client = self._load()
        failed = False
        try:
            if not self._active_matches(mlflow, run_id):
                failed = True
            else:
                mlflow.log_params(
                    {str(key): str(value) for key, value in params.items()}
                )
        except Exception:
            failed = True
        if failed:
            raise MlflowTrackingError(
                "no se pudieron registrar los parámetros en MLflow"
            )

    def log_metrics(
        self, run_id: str, metrics: Mapping[str, float | int]
    ) -> None:
        mlflow, _client = self._load()
        failed = False
        try:
            if not self._active_matches(mlflow, run_id):
                failed = True
            else:
                mlflow.log_metrics(dict(metrics))
        except Exception:
            failed = True
        if failed:
            raise MlflowTrackingError("no se pudieron registrar las métricas en MLflow")

    def log_artifacts(
        self, run_id: str, artifacts: Mapping[str, bytes]
    ) -> None:
        mlflow, _client = self._load()
        failed = False
        try:
            if not self._active_matches(mlflow, run_id):
                failed = True
            else:
                for name, data in artifacts.items():
                    mlflow.log_text(data.decode("utf-8"), name)
        except Exception:
            failed = True
        if failed:
            raise MlflowTrackingError(
                "no se pudieron registrar los artefactos en MLflow"
            )

    def register_model_version(
        self, model_name: str, run_id: str, artifact_path: str
    ) -> str:
        _mlflow, client = self._load()
        version = None
        failed = False
        try:
            created = client.create_model_version(
                name=model_name,
                source=f"runs:/{run_id}/{artifact_path}",
                run_id=run_id,
            )
            version = str(created.version)
        except Exception:
            failed = True
        if failed or not version:
            raise MlflowTrackingError(
                "no se pudo registrar la versión del modelo en MLflow"
            )
        return version

    def set_model_alias(
        self, model_name: str, alias: str, version: str
    ) -> None:
        if alias != CHALLENGER_ALIAS:
            raise MlflowTrackingError(
                "solo se permite asignar el alias challenger; la promoción es del gate"
            )
        _mlflow, client = self._load()
        failed = False
        try:
            client.set_registered_model_alias(model_name, alias, version)
        except Exception:
            failed = True
        if failed:
            raise MlflowTrackingError(
                "no se pudo asignar el alias challenger en el registry"
            )

    def end_run(self, run_id: str) -> None:
        mlflow, _client = self._load()
        failed = False
        try:
            if self._active_matches(mlflow, run_id):
                mlflow.end_run()
        except Exception:
            failed = True
        if failed:
            raise MlflowTrackingError("no se pudo cerrar el run de MLflow")


# --- Adapter orchestration -------------------------------------------------
def _track_with_client(
    client: TrackingClient,
    payload: TrackingPayload,
    model_name: str,
    experiment_name: str,
) -> tuple[str, str]:
    run_id = None
    try:
        run_id = client.start_run(experiment_name)
        if not isinstance(run_id, str) or not run_id.strip():
            raise ValueError("run_id inválido")
        client.log_params(run_id, dict(payload.params))
        client.log_metrics(run_id, dict(payload.metrics))
        client.log_artifacts(
            run_id, {name: bytes(data) for name, data in payload.artifacts.items()}
        )
        version = client.register_model_version(
            model_name, run_id, MODEL_ARTIFACT_FILENAME
        )
        if isinstance(version, bool) or not isinstance(version, (str, int)):
            raise ValueError("versión inválida")
        version_text = str(version).strip()
        if not version_text or "\n" in version_text or len(version_text) > 64:
            raise ValueError("versión inválida")
        client.set_model_alias(model_name, CHALLENGER_ALIAS, version_text)
        return run_id, version_text
    finally:
        if isinstance(run_id, str) and run_id.strip():
            try:
                client.end_run(run_id)
            except Exception:
                pass


def log_training_run(
    result: training.TrainingResult,
    *,
    client: TrackingClient | None = None,
    catalog: str = DEFAULT_MODEL_CATALOG,
    fallback_registry: LocalArtifactRegistry | None = None,
    experiment_name: str = EXPERIMENT_NAME,
) -> TrackingOutcome:
    """Log a training run and register its version with the ``challenger`` alias.

    With a tracking ``client``, the sequence is create run in
    ``talent-market-lens/cv-recommender`` -> log params -> log metrics -> log
    canonical artifacts -> register version -> set alias ``challenger`` ->
    end run. If the client fails (or is omitted) and a ``fallback_registry`` is
    provided, an immutable local version with manifest and alias pointer is
    published instead; otherwise a sanitized typed error is raised. Client
    exception text is never echoed.
    """
    payload = build_tracking_payload(result)
    model_name = registered_model_name(catalog)
    if not isinstance(experiment_name, str) or not experiment_name.strip():
        raise MlflowTrackingError("experimento inválido")
    if client is not None:
        run_id = None
        registry_version = None
        try:
            run_id, registry_version = _track_with_client(
                client, payload, model_name, experiment_name
            )
        except Exception:
            run_id = None
            registry_version = None
        else:
            return TrackingOutcome(
                backend="mlflow",
                experiment=experiment_name,
                run_id=run_id,
                model_name=model_name,
                model_version=result.model_version,
                registry_version=registry_version,
                alias=CHALLENGER_ALIAS,
                params=dict(payload.params),
                metrics=dict(payload.metrics),
                artifact_names=tuple(payload.artifacts),
                manifest=None,
            )
    if fallback_registry is not None:
        local_version = None
        try:
            local_version = fallback_registry.publish(
                result, model_name=model_name, alias=CHALLENGER_ALIAS
            )
        except Exception:
            local_version = None
        if local_version is not None:
            return TrackingOutcome(
                backend="local_fallback",
                experiment=None,
                run_id=None,
                model_name=model_name,
                model_version=result.model_version,
                registry_version=local_version.version,
                alias=local_version.alias,
                params=dict(payload.params),
                metrics=dict(payload.metrics),
                artifact_names=tuple(payload.artifacts),
                manifest=local_version.manifest,
            )
        raise MlflowTrackingError(
            "no se pudo registrar el entrenamiento en MLflow ni en el respaldo local"
        )
    raise MlflowTrackingError("no se pudo registrar el entrenamiento en MLflow")
