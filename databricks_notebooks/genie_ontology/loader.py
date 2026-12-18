"""Strict loading for the versioned Genie ontology configuration.

Pure module (standard library only): no Spark, no network, no Databricks calls.
Duplicate JSON keys and non-finite numbers are rejected before validation.
Missing sections are recorded (not raised) so partial validation can report
which parts of the contract are still pending; unreadable or malformed JSON
raises :class:`LoadError`.
"""
from __future__ import annotations

from dataclasses import dataclass, field
import json
from pathlib import Path
from typing import Any, Dict, Optional, Tuple

from genie_ontology import model


class LoadError(Exception):
    """Raised when a configuration file cannot be read or parsed."""


def _reject_duplicate_keys(pairs):
    seen = set()
    for key, _ in pairs:
        if key in seen:
            raise ValueError(f"clave JSON duplicada: {key!r}")
        seen.add(key)
    return dict(pairs)


def _reject_constant(value):
    raise ValueError(f"valor no finito no permitido: {value}")


def loads_strict(text):
    """Parse JSON rejecting duplicate keys and ``NaN``/``Infinity`` literals."""
    return json.loads(
        text,
        object_pairs_hook=_reject_duplicate_keys,
        parse_constant=_reject_constant,
    )


def load_json(path, label="JSON"):
    """Read a UTF-8 JSON file strictly; raise :class:`LoadError` on any problem."""
    target = Path(path)
    try:
        text = target.read_text(encoding="utf-8-sig")
    except OSError as exc:
        raise LoadError(f"no se pudo leer {label} '{target}': {exc}") from exc
    except UnicodeError as exc:
        raise LoadError(f"{label} no es UTF-8 válido ('{target}'): {exc}") from exc
    try:
        return loads_strict(text)
    except ValueError as exc:
        raise LoadError(f"{label} no es JSON válido ('{target}'): {exc}") from exc


def load_text(path, label="texto"):
    """Read a UTF-8 text file; raise :class:`LoadError` on any problem."""
    target = Path(path)
    try:
        return target.read_text(encoding="utf-8-sig")
    except OSError as exc:
        raise LoadError(f"no se pudo leer {label} '{target}': {exc}") from exc
    except UnicodeError as exc:
        raise LoadError(f"{label} no es UTF-8 válido ('{target}'): {exc}") from exc


def default_gold_metadata_path():
    """Return the offline gold metadata inventory shipped with spec 015."""
    return (
        Path(__file__).resolve().parents[1]
        / model.GOLD_METADATA_RELATIVE_PATH[0]
        / model.GOLD_METADATA_RELATIVE_PATH[1]
        / model.GOLD_METADATA_RELATIVE_PATH[2]
    )


def validate_gold_metadata(payload, source="gold metadata"):
    """Check the essential gold metadata shape used for reference validation."""
    if not isinstance(payload, dict):
        raise LoadError(f"{source} inválido: debe ser un objeto JSON")
    tables = payload.get("tables")
    if not isinstance(tables, dict) or not tables:
        raise LoadError(f"{source} inválido: falta el objeto 'tables' con tablas gold")
    for table_name, table in tables.items():
        base = f"tables.{table_name}"
        if not isinstance(table_name, str) or not table_name.strip():
            raise LoadError(f"{source} inválido en 'tables': nombre de tabla vacío")
        if not isinstance(table, dict):
            raise LoadError(f"{source} inválido en '{base}': debe ser un objeto JSON")
        columns = table.get("columns")
        if not isinstance(columns, dict) or not columns:
            raise LoadError(
                f"{source} inválido en '{base}.columns': debe ser un objeto de columnas"
            )
        for column_name in columns:
            if not isinstance(column_name, str) or not column_name.strip():
                raise LoadError(
                    f"{source} inválido en '{base}.columns': nombre de columna vacío"
                )
    return payload


def load_gold_metadata(path=None):
    """Load and shape-check the offline gold metadata inventory."""
    target = Path(path) if path else default_gold_metadata_path()
    payload = load_json(target, "metadatos gold")
    return validate_gold_metadata(payload, source=str(target))


@dataclass
class ConfigBundle:
    """Raw sections loaded from a configuration directory."""

    config_dir: Path
    metric_views: Dict[str, Any] = field(default_factory=dict)
    metric_view_files: Dict[str, str] = field(default_factory=dict)
    metric_view_yamls: Dict[str, str] = field(default_factory=dict)
    metric_view_yaml_files: Dict[str, str] = field(default_factory=dict)
    certification: Optional[Any] = None
    domains: Optional[Any] = None
    pages: Dict[str, Any] = field(default_factory=dict)
    page_files: Dict[str, str] = field(default_factory=dict)
    agent: Optional[Any] = None
    agent_instructions: Optional[str] = None
    agent_sample_questions: Optional[Any] = None
    agent_joins: Optional[Any] = None
    benchmark_questions: Optional[Any] = None
    benchmark_parity: Optional[Any] = None
    files: Dict[str, Any] = field(default_factory=dict)
    present_sections: Tuple[str, ...] = ()
    missing_sections: Tuple[str, ...] = ()

    def has_section(self, name: str) -> bool:
        return name in self.present_sections


def _load_json_dir(directory: Path, label: str, allowed_suffix=".json", skip_dirs=()):
    """Load every allowed file in a directory, sorted by filename."""
    loaded: Dict[str, Any] = {}
    files: Dict[str, str] = {}
    if not directory.is_dir():
        return loaded, files
    entries = sorted(directory.iterdir(), key=lambda item: item.name)
    for entry in entries:
        if entry.is_dir():
            if entry.name in skip_dirs:
                continue
            raise LoadError(f"{label} no admite subdirectorios: '{entry}'")
        if entry.suffix.lower() != allowed_suffix:
            raise LoadError(
                f"{label} solo admite ficheros {allowed_suffix}: '{entry.name}'"
            )
        loaded[entry.stem] = load_json(entry, f"{label} '{entry.name}'")
        files[entry.stem] = f"{label}/{entry.name}"
    return loaded, files


def _load_text_dir(directory: Path, label: str, allowed_suffix=".yaml"):
    """Load every allowed text file in a directory, sorted by filename."""
    loaded: Dict[str, str] = {}
    files: Dict[str, str] = {}
    if not directory.is_dir():
        return loaded, files
    entries = sorted(directory.iterdir(), key=lambda item: item.name)
    for entry in entries:
        if entry.is_dir():
            raise LoadError(f"{label} no admite subdirectorios: '{entry}'")
        if entry.suffix.lower() != allowed_suffix:
            raise LoadError(
                f"{label} solo admite ficheros {allowed_suffix}: '{entry.name}'"
            )
        loaded[entry.stem] = load_text(entry, f"{label} '{entry.name}'")
        files[entry.stem] = f"{label}/{entry.name}"
    return loaded, files


def load_config_dir(config_dir):
    """Load every present contract section from ``config_dir``.

    Missing section files are recorded in ``missing_sections`` instead of
    raising, so validation can report partial state. A file that exists but
    parses to a non-object (for example JSON ``null``) is still recorded as
    present; shape validation reports it as invalid. Malformed JSON or
    unreadable files raise :class:`LoadError`.
    """
    base = Path(config_dir)
    if not base.is_dir():
        raise LoadError(f"no existe el directorio de configuración: '{base}'")

    bundle = ConfigBundle(config_dir=base)
    present = set()

    views_dir = base / model.METRIC_VIEWS_DIR
    yaml_subdir = Path(model.METRIC_VIEWS_YAML_DIR).name
    bundle.metric_views, bundle.metric_view_files = _load_json_dir(
        views_dir, model.METRIC_VIEWS_DIR, skip_dirs=(yaml_subdir,)
    )
    for stem, label in bundle.metric_view_files.items():
        bundle.files[label] = bundle.metric_views[stem]
    yaml_dir = base / model.METRIC_VIEWS_YAML_DIR
    bundle.metric_view_yamls, bundle.metric_view_yaml_files = _load_text_dir(
        yaml_dir, model.METRIC_VIEWS_YAML_DIR, model.METRIC_VIEW_YAML_SUFFIX
    )
    for stem, label in bundle.metric_view_yaml_files.items():
        bundle.files[label] = bundle.metric_view_yamls[stem]
    if bundle.metric_views or bundle.metric_view_yamls:
        present.add("metric_views")

    cert_path = base / model.CERTIFICATION_FILE
    if cert_path.is_file():
        bundle.certification = load_json(cert_path, "certificación")
        bundle.files[model.CERTIFICATION_FILE] = bundle.certification
        present.add("certification")

    domains_path = base / model.DOMAINS_FILE
    if domains_path.is_file():
        bundle.domains = load_json(domains_path, "dominios")
        bundle.files[model.DOMAINS_FILE] = bundle.domains
        present.add("domains")

    pages_dir = base / model.PAGES_DIR
    bundle.pages, bundle.page_files = _load_json_dir(pages_dir, model.PAGES_DIR)
    for stem, label in bundle.page_files.items():
        bundle.files[label] = bundle.pages[stem]
    if bundle.pages:
        present.add("pages")

    agent_path = base / model.AGENT_FILE
    if agent_path.is_file():
        bundle.agent = load_json(agent_path, "configuración del agente")
        bundle.files[model.AGENT_FILE] = bundle.agent
        present.add("agents")
        raw_agent = bundle.agent if isinstance(bundle.agent, dict) else {}
        agents_dir = base / model.AGENTS_DIR

        def _agent_relative(name):
            """Return a plain file name inside agents/ (reject path traversal)."""
            if not isinstance(name, str) or not name or Path(name).name != name:
                return None
            return name

        instructions_name = _agent_relative(
            raw_agent.get("instructions_file", "instructions.md")
        )
        sample_name = _agent_relative(
            raw_agent.get("sample_questions_file", "sample_questions.json")
        )
        joins_name = _agent_relative(raw_agent.get("joins_file", "joins.json"))
        if instructions_name:
            candidate = agents_dir / instructions_name
            if candidate.is_file():
                bundle.agent_instructions = load_text(candidate, "instrucciones del agente")
                bundle.files[f"{model.AGENTS_DIR}/{instructions_name}"] = (
                    bundle.agent_instructions
                )
        if sample_name:
            candidate = agents_dir / sample_name
            if candidate.is_file():
                bundle.agent_sample_questions = load_json(
                    candidate, "preguntas de ejemplo del agente"
                )
                bundle.files[f"{model.AGENTS_DIR}/{sample_name}"] = (
                    bundle.agent_sample_questions
                )
        if joins_name:
            candidate = agents_dir / joins_name
            if candidate.is_file():
                bundle.agent_joins = load_json(candidate, "joins del agente")
                bundle.files[f"{model.AGENTS_DIR}/{joins_name}"] = bundle.agent_joins

    questions_path = base / model.BENCHMARK_QUESTIONS_FILE
    if questions_path.is_file():
        bundle.benchmark_questions = load_json(questions_path, "preguntas del benchmark")
        bundle.files[model.BENCHMARK_QUESTIONS_FILE] = bundle.benchmark_questions
        present.add("benchmark_questions")

    parity_path = base / model.BENCHMARK_PARITY_FILE
    if parity_path.is_file():
        bundle.benchmark_parity = load_json(parity_path, "referencia de paridad")
        bundle.files[model.BENCHMARK_PARITY_FILE] = bundle.benchmark_parity
        present.add("benchmark_parity")

    bundle.present_sections = tuple(
        name for name in model.SECTION_NAMES if name in present
    )
    bundle.missing_sections = tuple(
        name for name in model.SECTION_NAMES if name not in present
    )
    return bundle
