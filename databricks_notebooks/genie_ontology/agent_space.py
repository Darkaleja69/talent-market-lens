"""Deterministic Genie Agent ``serialized_space`` v2 builder (spec 016).

Pure module (standard library only): no Spark, no network, no Databricks calls.
The versioned files under ``agents/`` are the single source of truth; this
module renders the Genie space v2 JSON object (``.geniespace.json``) for a
target catalog with deterministic 32-character lowercase hex IDs, pre-sorted
arrays and the product validation limits documented in ``README.md``.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import re
from typing import Any, Dict, Iterable, List

from genie_ontology import model

_HEX32_PATTERN = re.compile(r"^[0-9a-f]{32}$")
_RELATIONSHIP_PATTERN = re.compile(
    r"^--rt=FROM_RELATIONSHIP_TYPE_"
    r"(MANY_TO_ONE|ONE_TO_MANY|ONE_TO_ONE|MANY_TO_MANY)--$"
)
_JOIN_CONDITION_PATTERN = re.compile(
    r"(?<![A-Za-z0-9_`])([A-Za-z_][A-Za-z0-9_]*)\.([A-Za-z_][A-Za-z0-9_]*)"
)


def normalize_space_text(text: str) -> str:
    """Normalize line endings so CRLF/LF checkouts compare identically."""
    return (
        str(text)
        .replace("\r\n", "\n")
        .replace("\r", "\n")
    )


def stable_id(seed: str) -> str:
    """Return a deterministic 32-character lowercase hex ID for ``seed``."""
    digest = hashlib.sha256(str(seed).encode("utf-8")).hexdigest()
    return digest[: model.AGENT_ID_HEX_LENGTH]


def space_file_path(config_dir, catalog: str) -> Path:
    """Return the versioned ``.geniespace.json`` path for ``catalog``."""
    validate_catalog_name(catalog)
    return (
        Path(config_dir)
        / model.AGENT_SPACES_DIR
        / f"{catalog}{model.AGENT_SPACE_FILE_SUFFIX}"
    )


def validate_catalog_name(catalog) -> str:
    if not isinstance(catalog, str) or not model.CATALOG_PATTERN.match(catalog):
        raise ValueError(f"catálogo inválido: {catalog!r}")
    return catalog


def _object_identifier(catalog: str, name: str) -> str:
    return f"{catalog}.{model.ALLOWED_LAYER}.{name}"


def quote_join_condition(on_expression: str, left_alias: str, right_alias: str) -> str:
    """Quote ``alias.column`` references with backticks as join specs require."""
    if not isinstance(on_expression, str) or not on_expression.strip():
        raise ValueError("el join debe declarar una condición 'on' no vacía")
    aliases = (left_alias, right_alias)
    seen = set()

    def _replace(match):
        alias = match.group(1)
        if alias not in aliases:
            raise ValueError(
                f"la condición del join referencia un alias no declarado: '{alias}'"
            )
        seen.add(alias)
        return f"`{alias}`.`{match.group(2)}`"

    quoted = _JOIN_CONDITION_PATTERN.sub(_replace, on_expression.strip())
    missing = sorted({alias for alias in aliases if alias not in seen})
    if missing:
        raise ValueError(
            "la condición del join no referencia los alias: " + ", ".join(missing)
        )
    return quoted


def _relationship_annotation(cardinality) -> str:
    relationship = model.AGENT_JOIN_RELATIONSHIP_TYPES.get(cardinality)
    if relationship is None:
        raise ValueError(f"cardinalidad de join no válida: '{cardinality}'")
    return f"--rt={relationship}--"


def _data_source_entries(catalog: str, names: Iterable[str]) -> List[dict]:
    identifiers = sorted(
        {_object_identifier(catalog, name) for name in names if isinstance(name, str) and name}
    )
    return [{"identifier": identifier} for identifier in identifiers]


def _text_elements(text: str) -> List[str]:
    if not isinstance(text, str) or not text.strip():
        raise ValueError("las instrucciones del agente no pueden estar vacías")
    content = text.strip()
    if len(content) > model.AGENT_MAX_STRING_CHARS:
        raise ValueError(
            "las instrucciones del agente superan el límite de "
            f"{model.AGENT_MAX_STRING_CHARS} caracteres por elemento"
        )
    return [content]


def build_serialized_space(
    agent: dict,
    instructions: str,
    sample_questions: dict,
    joins: dict,
    catalog: str,
) -> dict:
    """Build the Genie space v2 object from the loaded ``agents/`` sections."""
    validate_catalog_name(catalog)
    if not isinstance(agent, dict):
        raise ValueError("configuración del agente inválida o ausente")
    agent_name = agent.get("name")
    if not isinstance(agent_name, str) or not agent_name:
        raise ValueError("la configuración del agente no declara un nombre válido")
    data_sources = agent.get("data_sources")
    if not isinstance(data_sources, dict):
        raise ValueError("la configuración del agente no declara data_sources")
    tables = data_sources.get("tables")
    metric_views = data_sources.get("metric_views")
    if not isinstance(tables, list) or not tables:
        raise ValueError("el agente debe declarar al menos una tabla gold")
    if not isinstance(metric_views, list) or not metric_views:
        raise ValueError("el agente debe declarar al menos una metric view")
    if not isinstance(sample_questions, dict) or not isinstance(
        sample_questions.get("questions"), list
    ):
        raise ValueError("las preguntas de ejemplo del agente no son válidas")
    if not isinstance(joins, dict) or not isinstance(joins.get("joins"), list):
        raise ValueError("los joins del agente no son válidos")

    sample_entries = []
    for index, question in enumerate(sample_questions["questions"]):
        if not isinstance(question, dict):
            raise ValueError("pregunta de ejemplo del agente inválida")
        for lang in model.SYNONYM_LANGS:
            text = question.get(lang)
            if not isinstance(text, str) or not text.strip():
                raise ValueError(
                    f"la pregunta de ejemplo {index} no tiene texto en '{lang}'"
                )
            sample_entries.append(
                {
                    "id": stable_id(
                        f"{agent_name}:sample_question:{index}:{lang}"
                    ),
                    "question": [text.strip()],
                }
            )
    sample_entries.sort(key=lambda item: item["id"])

    join_specs = []
    for join in joins["joins"]:
        if not isinstance(join, dict):
            raise ValueError("join del agente inválido")
        join_name = join.get("name")
        if not isinstance(join_name, str) or not join_name:
            raise ValueError("join del agente sin nombre")
        sides = {}
        for side_name in ("left", "right"):
            side = join.get(side_name)
            if not isinstance(side, dict):
                raise ValueError(f"join '{join_name}' sin lado '{side_name}'")
            side_type = side.get("type")
            object_name = side.get("name")
            if side_type not in model.AGENT_JOIN_SIDE_TYPES:
                raise ValueError(
                    f"join '{join_name}' con tipo de objeto no válido: '{side_type}'"
                )
            if not isinstance(object_name, str) or not object_name:
                raise ValueError(f"join '{join_name}' sin nombre en '{side_name}'")
            sides[side_name] = (object_name, _object_identifier(catalog, object_name))
        left_alias, left_identifier = sides["left"]
        right_alias, right_identifier = sides["right"]
        condition = quote_join_condition(join.get("on"), left_alias, right_alias)
        join_specs.append(
            {
                "id": stable_id(f"{agent_name}:join:{join_name}"),
                "left": {"identifier": left_identifier, "alias": left_alias},
                "right": {"identifier": right_identifier, "alias": right_alias},
                "sql": [condition, _relationship_annotation(join.get("cardinality"))],
            }
        )
    join_specs.sort(key=lambda item: item["id"])

    return {
        "version": model.AGENT_SPACE_VERSION,
        "config": {"sample_questions": sample_entries},
        "data_sources": {
            "tables": _data_source_entries(catalog, tables),
            "metric_views": _data_source_entries(catalog, metric_views),
        },
        "instructions": {
            "text_instructions": [
                {
                    "id": stable_id(f"{agent_name}:text_instructions"),
                    "content": _text_elements(instructions),
                }
            ],
            "join_specs": join_specs,
        },
    }


def build_space_from_bundle(bundle, catalog: str) -> dict:
    """Build the serialized space from a loaded configuration bundle."""
    return build_serialized_space(
        bundle.agent,
        bundle.agent_instructions,
        bundle.agent_sample_questions,
        bundle.agent_joins,
        catalog,
    )


def serialized_space_json(space: dict) -> str:
    """Compact JSON string used as the API ``serialized_space`` value."""
    return json.dumps(
        space,
        ensure_ascii=False,
        separators=(",", ":"),
        sort_keys=True,
    )


def render_serialized_space(space: dict) -> str:
    """Deterministic pretty JSON text (LF, sorted keys, final newline)."""
    return (
        json.dumps(space, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
    )


def _iter_content_strings(value: Any, path: str, skip_keys=("id",)):
    if isinstance(value, str):
        yield path, value
    elif isinstance(value, dict):
        for key, item in value.items():
            child_path = f"{path}.{key}" if path else str(key)
            if key in skip_keys:
                continue
            if isinstance(key, str):
                yield f"{child_path}.<key>", key
            yield from _iter_content_strings(item, child_path, skip_keys=skip_keys)
    elif isinstance(value, list):
        for index, item in enumerate(value):
            yield from _iter_content_strings(
                item, f"{path}[{index}]", skip_keys=skip_keys
            )


def _check_limits(value: Any, path: str, errors: List[str]) -> None:
    if isinstance(value, str):
        if len(value) > model.AGENT_MAX_STRING_CHARS:
            errors.append(
                f"{path}: texto de {len(value)} caracteres supera el límite de "
                f"{model.AGENT_MAX_STRING_CHARS}"
            )
        return
    if isinstance(value, list):
        if len(value) > model.AGENT_MAX_ARRAY_ITEMS:
            errors.append(
                f"{path}: lista de {len(value)} elementos supera el límite de "
                f"{model.AGENT_MAX_ARRAY_ITEMS}"
            )
        for index, item in enumerate(value):
            _check_limits(item, f"{path}[{index}]", errors)
        return
    if isinstance(value, dict):
        for key, item in value.items():
            _check_limits(item, f"{path}.{key}" if path else str(key), errors)


def _check_identifier(
    identifier,
    path: str,
    errors: List[str],
    expected_catalog: str = None,
) -> bool:
    if not isinstance(identifier, str) or not identifier.strip():
        errors.append(f"{path}: identificador vacío")
        return False
    parts = identifier.split(".")
    if len(parts) != 3 or not all(part.strip() for part in parts):
        errors.append(f"{path}: el identificador debe tener tres niveles")
        return False
    if parts[1] != model.ALLOWED_LAYER:
        errors.append(
            f"{path}: solo se admite la capa '{model.ALLOWED_LAYER}' en el identificador"
        )
        return False
    if expected_catalog is not None and parts[0] != expected_catalog:
        errors.append(
            f"{path}: el catálogo del identificador debe ser '{expected_catalog}'"
        )
        return False
    return True


def _check_id_entry_ids(entries, path: str, errors: List[str]) -> List[str]:
    ids = []
    if not isinstance(entries, list):
        errors.append(f"{path}: debe ser una lista")
        return ids
    for index, entry in enumerate(entries):
        entry_path = f"{path}[{index}]"
        if not isinstance(entry, dict):
            errors.append(f"{entry_path}: debe ser un objeto")
            continue
        entry_id = entry.get("id")
        if not isinstance(entry_id, str) or not _HEX32_PATTERN.match(entry_id):
            errors.append(
                f"{entry_path}.id: debe ser un identificador hexadecimal de "
                f"{model.AGENT_ID_HEX_LENGTH} caracteres en minúscula"
            )
            continue
        ids.append(entry_id)
    if ids != sorted(ids):
        errors.append(f"{path}: los elementos deben estar ordenados por 'id'")
    if len(set(ids)) != len(ids):
        errors.append(f"{path}: identificadores duplicados")
    return ids


def check_serialized_space(space: dict, expected_catalog: str = None) -> List[str]:
    """Return validation errors for a serialized Genie space v2 object."""
    errors: List[str] = []
    if not isinstance(space, dict):
        return ["el espacio del agente debe ser un objeto JSON"]
    if space.get("version") != model.AGENT_SPACE_VERSION:
        errors.append(
            f"version: debe ser el entero {model.AGENT_SPACE_VERSION}"
        )
    _check_limits(space, "", errors)
    unknown = sorted(
        set(space) - {"version", "config", "data_sources", "instructions", "benchmarks"}
    )
    if unknown:
        errors.append("campos desconocidos: " + ", ".join(unknown))

    data_sources = space.get("data_sources")
    total_objects = 0
    if not isinstance(data_sources, dict):
        errors.append("data_sources: debe ser un objeto")
    else:
        for kind in ("tables", "metric_views"):
            entries = data_sources.get(kind)
            path = f"data_sources.{kind}"
            if not isinstance(entries, list) or not entries:
                errors.append(f"{path}: debe ser una lista no vacía")
                continue
            identifiers = []
            for index, entry in enumerate(entries):
                entry_path = f"{path}[{index}]"
                if not isinstance(entry, dict):
                    errors.append(f"{entry_path}: debe ser un objeto")
                    continue
                identifier = entry.get("identifier")
                if _check_identifier(
                    identifier,
                    f"{entry_path}.identifier",
                    errors,
                    expected_catalog=expected_catalog,
                ):
                    identifiers.append(identifier)
            if identifiers != sorted(identifiers):
                errors.append(f"{path}: los elementos deben estar ordenados por 'identifier'")
            if len(set(identifiers)) != len(identifiers):
                errors.append(f"{path}: identificadores duplicados")
            total_objects += len(entries)
    if total_objects > model.AGENT_MAX_OBJECTS:
        errors.append(
            f"data_sources: {total_objects} objetos superan el límite del producto "
            f"de {model.AGENT_MAX_OBJECTS}"
        )

    question_ids: List[str] = []
    config = space.get("config")
    if not isinstance(config, dict):
        errors.append("config: debe ser un objeto")
    else:
        sample_questions = config.get("sample_questions")
        path = "config.sample_questions"
        question_ids = _check_id_entry_ids(sample_questions, path, errors)
        if isinstance(sample_questions, list):
            if len(sample_questions) < model.AGENT_SAMPLE_QUESTIONS_MIN * len(
                model.SYNONYM_LANGS
            ):
                errors.append(
                    f"{path}: debe incluir al menos "
                    f"{model.AGENT_SAMPLE_QUESTIONS_MIN} preguntas bilingües"
                )
            for index, entry in enumerate(sample_questions):
                entry_path = f"{path}[{index}]"
                if not isinstance(entry, dict):
                    continue
                question = entry.get("question")
                if (
                    not isinstance(question, list)
                    or not question
                    or not all(isinstance(item, str) and item.strip() for item in question)
                ):
                    errors.append(
                        f"{entry_path}.question: debe ser una lista no vacía de texto"
                    )

    instruction_ids: List[str] = []
    instructions = space.get("instructions")
    if not isinstance(instructions, dict):
        errors.append("instructions: debe ser un objeto")
    else:
        text_instructions = instructions.get("text_instructions")
        text_path = "instructions.text_instructions"
        text_ids = _check_id_entry_ids(text_instructions, text_path, errors)
        instruction_ids.extend(text_ids)
        if not isinstance(text_instructions, list) or not text_instructions:
            errors.append(f"{text_path}: debe declarar exactamente 1 instrucción de texto")
        elif len(text_instructions) > 1:
            errors.append(f"{text_path}: como máximo se admite 1 instrucción de texto")
        if isinstance(text_instructions, list):
            for index, entry in enumerate(text_instructions):
                content = entry.get("content") if isinstance(entry, dict) else None
                if (
                    not isinstance(content, list)
                    or not content
                    or not all(isinstance(item, str) and item.strip() for item in content)
                ):
                    errors.append(
                        f"{text_path}[{index}].content: debe ser una lista no vacía de texto"
                    )

        for collection_name in (
            "example_question_sqls",
            "sql_functions",
        ):
            if collection_name in instructions:
                instruction_ids.extend(
                    _check_id_entry_ids(
                        instructions[collection_name],
                        f"instructions.{collection_name}",
                        errors,
                    )
                )

        join_specs = instructions.get("join_specs")
        if join_specs is not None:
            join_ids = _check_id_entry_ids(
                join_specs, "instructions.join_specs", errors
            )
            instruction_ids.extend(join_ids)
            if isinstance(join_specs, list):
                for index, join in enumerate(join_specs):
                    join_path = f"instructions.join_specs[{index}]"
                    if not isinstance(join, dict):
                        continue
                    for side_name in ("left", "right"):
                        side = join.get(side_name)
                        if not isinstance(side, dict):
                            errors.append(f"{join_path}.{side_name}: debe ser un objeto")
                            continue
                        identifier_ok = _check_identifier(
                            side.get("identifier"),
                            f"{join_path}.{side_name}.identifier",
                            errors,
                            expected_catalog=expected_catalog,
                        )
                        alias = side.get("alias")
                        if not isinstance(alias, str) or not alias.strip():
                            errors.append(
                                f"{join_path}.{side_name}.alias: no puede estar vacío"
                            )
                        elif identifier_ok and alias != side["identifier"].split(".")[-1]:
                            errors.append(
                                f"{join_path}.{side_name}.alias: debe ser el nombre "
                                "del objeto identificado"
                            )
                    sql = join.get("sql")
                    if not isinstance(sql, list) or len(sql) != 2:
                        errors.append(
                            f"{join_path}.sql: debe tener exactamente 2 elementos"
                        )
                    else:
                        if not isinstance(sql[0], str) or not sql[0].strip():
                            errors.append(f"{join_path}.sql[0]: condición de join vacía")
                        else:
                            left = join.get("left") if isinstance(join.get("left"), dict) else {}
                            right = join.get("right") if isinstance(join.get("right"), dict) else {}
                            aliases = [
                                side.get("alias")
                                for side in (left, right)
                                if isinstance(side, dict)
                            ]
                            if not all(
                                isinstance(alias, str)
                                and alias
                                and f"`{alias}`." in sql[0]
                                for alias in aliases
                            ) or len(aliases) != 2:
                                errors.append(
                                    f"{join_path}.sql[0]: la condición debe citar "
                                    "ambos alias entre backticks (`alias.column`)"
                                )
                            if _JOIN_CONDITION_PATTERN.search(sql[0]):
                                errors.append(
                                    f"{join_path}.sql[0]: referencia alias.columna "
                                    "sin backticks"
                                )
                        if not isinstance(sql[1], str) or not _RELATIONSHIP_PATTERN.match(
                            sql[1]
                        ):
                            errors.append(
                                f"{join_path}.sql[1]: debe ser la anotación "
                                "--rt=FROM_RELATIONSHIP_TYPE_<CARDINALIDAD>--"
                            )

        snippets = instructions.get("sql_snippets")
        if snippets is not None:
            if not isinstance(snippets, dict):
                errors.append("instructions.sql_snippets: debe ser un objeto")
            else:
                for kind in ("filters", "expressions", "measures"):
                    if kind in snippets:
                        instruction_ids.extend(
                            _check_id_entry_ids(
                                snippets[kind],
                                f"instructions.sql_snippets.{kind}",
                                errors,
                            )
                        )

    if len(set(instruction_ids)) != len(instruction_ids):
        errors.append("instructions: identificadores duplicados entre colecciones")

    benchmarks = space.get("benchmarks")
    benchmark_ids: List[str] = []
    if benchmarks is not None:
        if not isinstance(benchmarks, dict):
            errors.append("benchmarks: debe ser un objeto")
        else:
            questions = benchmarks.get("questions")
            benchmark_ids = _check_id_entry_ids(
                questions, "benchmarks.questions", errors
            )
            if isinstance(questions, list):
                for index, entry in enumerate(questions):
                    path = f"benchmarks.questions[{index}]"
                    if not isinstance(entry, dict):
                        continue
                    question = entry.get("question")
                    if (
                        not isinstance(question, list)
                        or not question
                        or not all(
                            isinstance(item, str) and item.strip() for item in question
                        )
                    ):
                        errors.append(
                            f"{path}.question: debe ser una lista no vacía de texto"
                        )
                    answers = entry.get("answer")
                    if (
                        not isinstance(answers, list)
                        or len(answers) != 1
                        or not isinstance(answers[0], dict)
                        or answers[0].get("format") != "SQL"
                        or not isinstance(answers[0].get("content"), list)
                        or not answers[0]["content"]
                    ):
                        errors.append(
                            f"{path}.answer: debe declarar exactamente una respuesta SQL"
                        )
    if set(question_ids) & set(benchmark_ids):
        errors.append("config.sample_questions y benchmarks.questions comparten identificadores")

    for path, text in _iter_content_strings(space, ""):
        for rule_label, patterns in model.PRIVACY_RULES:
            if any(pattern.search(text) for pattern in patterns):
                errors.append(
                    f"{path}: contenido no permitido: posible {rule_label} (privacidad)"
                )
                break
        for _, pattern in model.FORBIDDEN_COLUMN_PATTERNS:
            if pattern.search(text):
                errors.append(
                    f"{path}: contenido no permitido: columna prohibida por privacidad"
                )
                break
    return errors
