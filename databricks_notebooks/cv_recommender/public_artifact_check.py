"""Validation of the public ``recommender.json`` artifact for the Pages workflow (spec 017, T-11).

Standard library only and offline. Reuses the versioned contract
(``contract.py`` / ``config/contract_v1.json``) to verify: strict JSON, the
``schema_version``/``model_version`` expected by the contract, the artifact
allowlist and forbidden-key/value denylists, ``content_sha256`` recomputed from
the canonical payload, the 2 MiB size budget and a ``data_date`` freshness of
at most 8 days (same criterion as the export ``meta.json``).

CLI (used by ``.github/workflows/dashboard.yml`` before deploying Pages)::

    python3 databricks_notebooks/cv_recommender/public_artifact_check.py _site/data/recommender.json

Exit codes: 0 valid, 1 invalid artifact (must fail the build without deploy),
2 usage/IO error. Error messages are in Spanish and never echo artifact values
that could be sensitive.
"""
from __future__ import annotations

import argparse
import datetime as dt
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from cv_recommender import contract  # noqa: E402

MAX_AGE_DAYS = 8
_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_INVALID_TODAY_MESSAGE = "fecha de referencia inválida: usa el formato YYYY-MM-DD"


def _today_date(today) -> dt.date:
    if today is None:
        return dt.datetime.now(dt.timezone.utc).date()
    if isinstance(today, dt.datetime):
        return today.date()
    if isinstance(today, dt.date):
        return today
    if isinstance(today, str):
        if not _DATE_RE.match(today):
            raise ValueError(_INVALID_TODAY_MESSAGE)
        try:
            return dt.date.fromisoformat(today)
        except ValueError:
            raise ValueError(_INVALID_TODAY_MESSAGE) from None
    raise ValueError(_INVALID_TODAY_MESSAGE)


def validate_public_artifact(
    raw_bytes,
    *,
    config_dir=None,
    today=None,
    max_age_days: int = MAX_AGE_DAYS,
) -> list[str]:
    """Return the list of findings for a public recommender artifact (empty if valid)."""
    if not isinstance(raw_bytes, (bytes, bytearray)):
        return ["el artefacto debe ser bytes"]
    raw = bytes(raw_bytes)
    if not raw:
        return ["recommender.json está vacío"]
    base = config_dir if config_dir is not None else contract.DEFAULT_CONFIG_DIR
    try:
        config = contract.load_config(base)
    except (OSError, ValueError) as exc:
        return [f"no se pudo leer la configuración del contrato: {exc}"]
    config_errors = contract.validate_config(config)
    if config_errors:
        return [f"config/contract_v1.json: {error}" for error in config_errors]
    limits = config.get("limits") if isinstance(config.get("limits"), dict) else {}
    limit = limits.get("artifact_max_bytes")
    if not isinstance(limit, int) or isinstance(limit, bool) or limit <= 0:
        limit = 2_097_152
    if len(raw) > limit:
        return [f"tamaño: recommender.json supera el presupuesto de {limit} bytes"]
    if max_age_days < 0:
        return ["max_age_days debe ser >= 0"]
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        return ["recommender.json no está en UTF-8 válido"]
    try:
        artifact = contract.loads_strict(text)
    except ValueError:
        return ["recommender.json no es un JSON válido"]
    if not isinstance(artifact, dict):
        return ["recommender.json: debe ser un objeto JSON"]
    try:
        today_date = _today_date(today)
    except ValueError as exc:
        return [str(exc)]

    errors: list[str] = []
    raw_date = artifact.get("data_date")
    if isinstance(raw_date, str):
        try:
            data_date = dt.date.fromisoformat(raw_date)
        except ValueError:
            data_date = None
        if data_date is not None:
            age_days = (today_date - data_date).days
            if age_days > max_age_days:
                errors.append(
                    f"frescura: recommender.json está caducado: data_date={raw_date} "
                    f"tiene {age_days} días (máximo {max_age_days})"
                )
    errors.extend(
        contract.validate_artifact(
            artifact, config, raw_bytes=raw, today=today_date
        )
    )
    try:
        expected_hash = contract.content_hash(artifact)
    except (TypeError, ValueError):
        expected_hash = None
    if expected_hash is not None and artifact.get("content_sha256") != expected_hash:
        message = "content_sha256: no coincide con el hash canónico recalculado"
        if message not in errors:
            errors.append(message)
    return errors


def check_artifact_file(
    path,
    *,
    config_dir=None,
    today=None,
    max_age_days: int = MAX_AGE_DAYS,
) -> list[str]:
    """Read ``path`` as bytes and return the artifact findings (IO errors propagate)."""
    raw = Path(path).read_bytes()
    return validate_public_artifact(
        raw, config_dir=config_dir, today=today, max_age_days=max_age_days
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Valida recommender.json antes de desplegar GitHub Pages (spec 017)."
    )
    parser.add_argument("artifact", help="ruta de recommender.json a validar")
    parser.add_argument(
        "--config-dir",
        help="directorio del paquete cv_recommender con config/contract_v1.json",
    )
    parser.add_argument(
        "--today",
        help="fecha de referencia YYYY-MM-DD (por defecto hoy UTC)",
    )
    parser.add_argument(
        "--max-age-days",
        type=int,
        default=MAX_AGE_DAYS,
        help="antigüedad máxima permitida de data_date en días (por defecto 8)",
    )
    return parser


def _configure_utf8_streams() -> None:
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is None:
            continue
        try:
            reconfigure(encoding="utf-8", errors="backslashreplace")
        except (AttributeError, OSError, ValueError):
            pass


def main(argv=None) -> int:
    _configure_utf8_streams()
    args = build_parser().parse_args(argv)
    if args.max_age_days < 0:
        print("Validación imposible: --max-age-days debe ser >= 0.", file=sys.stderr)
        return 2
    if args.today is not None:
        try:
            _today_date(args.today)
        except ValueError as exc:
            print(f"Validación imposible: {exc}.", file=sys.stderr)
            return 2
    path = Path(args.artifact)
    try:
        raw = path.read_bytes()
    except OSError:
        print(f"Validación imposible: no se pudo leer {path.name}.", file=sys.stderr)
        return 2
    try:
        errors = validate_public_artifact(
            raw,
            config_dir=args.config_dir,
            today=args.today,
            max_age_days=args.max_age_days,
        )
    except ValueError as exc:
        print(f"Validación imposible: {exc}", file=sys.stderr)
        return 2
    if errors:
        print(
            f"recommender.json inválido ({len(errors)} hallazgo(s)); se aborta sin desplegar.",
            file=sys.stderr,
        )
        for finding in errors:
            print(f"  - {finding}", file=sys.stderr)
        return 1
    try:
        artifact = contract.loads_strict(raw.decode("utf-8-sig"))
    except (UnicodeDecodeError, ValueError):
        artifact = {}
    model_version = artifact.get("model_version")
    data_date = artifact.get("data_date")
    schema_version = artifact.get("schema_version")
    print(
        "recommender.json válido: "
        f"model_version={model_version}, data_date={data_date}, "
        f"schema_version={schema_version}, tamaño={len(raw)} bytes."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
