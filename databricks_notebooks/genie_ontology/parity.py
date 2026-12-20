"""Dashboard parity checks between metric views and benchmark/parity.json.

Pure module (standard library only): no Spark, no network, no Databricks calls.
It builds the read-only metric-view queries the job wrapper runs on the job
cluster and evaluates the observed values against the versioned dashboard
reference with the declared tolerances. Results contain aggregated values only
(no PII, no internal description text).
"""
from __future__ import annotations

import json
import math
from typing import Any, Dict, Iterable, List, Optional

from genie_ontology import model

SKIP_WITHOUT_METRIC_VIEW = "sin referencia a metric view (contexto solo export o no disponible)"
SKIP_UNKNOWN_VIEW = "metric view no declarada"
SKIP_UNKNOWN_MEASURE = "medida no declarada en la metric view"
SKIP_UNSUPPORTED_CONTEXT = "contexto de agrupación no soportado por la paridad"


def _quote_identifier(name: str) -> str:
    if not isinstance(name, str) or not name:
        raise ValueError("identificador vacío")
    return "`" + name.replace("`", "``") + "`"


def _quote_literal(value: str) -> str:
    return "'" + str(value).replace("'", "''") + "'"


def _literal(value) -> str:
    if isinstance(value, bool):
        return "TRUE" if value else "FALSE"
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return json.dumps(value)
    if value is None:
        return "NULL"
    return _quote_literal(str(value))


def _filter_sql(filter_spec: dict) -> str:
    if not isinstance(filter_spec, dict):
        raise ValueError("filtro de paridad inválido")
    dimension = filter_spec.get("dimension")
    operator = filter_spec.get("operator")
    value = filter_spec.get("value")
    if not isinstance(dimension, str) or not model.NAME_PATTERN.match(dimension):
        raise ValueError(f"dimensión de filtro inválida: {dimension!r}")
    column = _quote_identifier(dimension)
    if operator == "=":
        return f"{column} = {_literal(value)}"
    if operator == "!=":
        return f"{column} <> {_literal(value)}"
    if operator in ("in", "not_in"):
        if not isinstance(value, list) or not value:
            raise ValueError(f"filtro '{operator}' requiere una lista no vacía")
        keyword = "IN" if operator == "in" else "NOT IN"
        return f"{column} {keyword} ({', '.join(_literal(item) for item in value)})"
    if operator == "between":
        if not isinstance(value, list) or len(value) != 2:
            raise ValueError("filtro 'between' requiere dos valores")
        return f"{column} BETWEEN {_literal(value[0])} AND {_literal(value[1])}"
    if operator in (">", ">=", "<", "<="):
        return f"{column} {operator} {_literal(value)}"
    if operator == "contains":
        return f"{column} LIKE {_literal('%' + str(value) + '%')}"
    raise ValueError(f"operador de filtro no soportado: {operator!r}")


def _parity_contexts(parity_payload: dict) -> Dict[str, dict]:
    contexts: Dict[str, dict] = {}
    if not isinstance(parity_payload, dict):
        return contexts
    reference_lists = parity_payload.get("reference_lists")
    if isinstance(reference_lists, dict):
        examples = reference_lists.get("rf10_mandatory_examples")
        if isinstance(examples, dict):
            for item in examples.get("items", []) or []:
                if not isinstance(item, dict) or not isinstance(item.get("id"), str):
                    continue
                contexts[item["id"]] = {
                    "filters": item.get("filters") or [],
                    "group_by": item.get("group_by") or [],
                }
    top_skill_value = None
    for kpi in parity_payload.get("kpis", []) or []:
        if (
            isinstance(kpi, dict)
            and kpi.get("id") == "top_skill_name"
            and isinstance(kpi.get("value"), str)
        ):
            top_skill_value = kpi["value"]
            break
    if top_skill_value:
        contexts["top_skill_name"] = {"filters": [], "group_by": ["skill"]}
        for kpi_id in ("top_skill_demand", "top_skill_median_salary_eur"):
            contexts[kpi_id] = {
                "filters": [
                    {"dimension": "skill", "operator": "=", "value": top_skill_value}
                ],
                "group_by": [],
            }
    return contexts


def build_parity_checks(views: Dict[str, dict], parity_payload: dict, catalog: str) -> List[dict]:
    """Build one parity check per KPI with its read-only metric-view query."""
    if not isinstance(catalog, str) or not model.CATALOG_PATTERN.match(catalog):
        raise ValueError(f"catálogo inválido: {catalog!r}")
    if not isinstance(parity_payload, dict):
        raise ValueError("referencia de paridad inválida")
    contexts = _parity_contexts(parity_payload)
    checks: List[dict] = []
    for kpi in parity_payload.get("kpis", []) or []:
        if not isinstance(kpi, dict):
            continue
        kpi_id = kpi.get("id")
        view_name = kpi.get("metric_view")
        measure_name = kpi.get("measure")
        check = {
            "id": kpi_id,
            "label": kpi.get("label"),
            "metric_view": view_name,
            "measure": measure_name,
            "expected": kpi.get("value"),
            "unit": kpi.get("unit"),
            "tolerance": kpi.get("tolerance", 0),
            "sql": None,
            "skip_reason": None,
        }
        if not isinstance(view_name, str) or not isinstance(measure_name, str):
            check["skip_reason"] = SKIP_WITHOUT_METRIC_VIEW
            checks.append(check)
            continue
        view = views.get(view_name) if isinstance(views, dict) else None
        if not isinstance(view, dict):
            check["skip_reason"] = SKIP_UNKNOWN_VIEW
            checks.append(check)
            continue
        declared_measures = {
            measure.get("name")
            for measure in view.get("measures", []) or []
            if isinstance(measure, dict)
        }
        if measure_name not in declared_measures:
            check["skip_reason"] = SKIP_UNKNOWN_MEASURE
            checks.append(check)
            continue
        context = contexts.get(kpi_id, {"filters": [], "group_by": []})
        try:
            where_parts = [_filter_sql(item) for item in context.get("filters", [])]
        except ValueError:
            check["skip_reason"] = SKIP_UNSUPPORTED_CONTEXT
            checks.append(check)
            continue
        where_sql = f" WHERE {' AND '.join(where_parts)}" if where_parts else ""
        full_name = f"{catalog}.{model.ALLOWED_LAYER}.{view_name}"
        measure_ref = f"MEASURE({_quote_identifier(measure_name)})"
        group_by = context.get("group_by") or []
        if group_by:
            if len(group_by) != 1 or not isinstance(group_by[0], str):
                check["skip_reason"] = SKIP_UNSUPPORTED_CONTEXT
                checks.append(check)
                continue
            dimension = _quote_identifier(group_by[0])
            check["sql"] = (
                f"SELECT value FROM (SELECT {dimension} AS value, {measure_ref} AS measure_value "
                f"FROM {full_name}{where_sql} GROUP BY ALL) "
                "ORDER BY measure_value DESC, value ASC LIMIT 1"
            )
        else:
            check["sql"] = f"SELECT {measure_ref} AS value FROM {full_name}{where_sql}"
        checks.append(check)
    return checks


def _json_safe(value):
    if value is None or isinstance(value, (str, int, bool)):
        return value
    if isinstance(value, float):
        return value if math.isfinite(value) else str(value)
    try:
        number = float(value)
    except (TypeError, ValueError):
        return str(value)
    return number if math.isfinite(number) else str(value)


def parity_is_strict(catalog: str) -> bool:
    """Every catalog except the dev catalog enforces blocking dashboard parity."""
    return catalog != model.DEV_CATALOG


def parity_is_blocking(catalog: str, summary: Optional[dict]) -> bool:
    """Return True when parity must fail the apply job.

    Only the dev catalog is informational; any other catalog (production) is
    blocking on non-conforming parity and also when the reference is missing
    (``summary is None``), so a missing ``benchmark/parity.json`` never passes
    silently in production.
    """
    if not parity_is_strict(catalog):
        return False
    if summary is None:
        return True
    return not bool(summary.get("ok"))


def _numeric_delta(actual, expected) -> Optional[float]:
    if isinstance(actual, bool) or isinstance(expected, bool):
        return None
    if actual is None or expected is None:
        return None
    try:
        actual_number = float(actual)
        expected_number = float(expected)
    except (TypeError, ValueError):
        return None
    if not (math.isfinite(actual_number) and math.isfinite(expected_number)):
        return None
    return actual_number - expected_number


def compare_value(actual, expected, tolerance) -> bool:
    """Compare one observed metric-view value with its expected reference."""
    if expected is None:
        return False
    if isinstance(expected, bool):
        if isinstance(actual, bool):
            return actual is expected
        return str(actual).strip().lower() == str(expected).lower()
    if isinstance(expected, str):
        return actual is not None and str(actual).strip() == expected.strip()
    try:
        actual_number = float(actual)
        expected_number = float(expected)
        tolerance_number = float(tolerance or 0)
    except (TypeError, ValueError):
        return False
    if not (
        math.isfinite(actual_number)
        and math.isfinite(expected_number)
        and math.isfinite(tolerance_number)
    ):
        return False
    return abs(actual_number - expected_number) <= tolerance_number + 1e-9


def evaluate_parity(
    checks: Iterable[dict],
    actuals: Dict[str, Any],
    execution_errors: Optional[Dict[str, str]] = None,
) -> dict:
    """Compare observed values against the reference and return a safe summary."""
    actuals = actuals or {}
    execution_errors = execution_errors or {}
    results = []
    passed = failed = skipped = errored = 0
    for check in checks:
        kpi_id = check.get("id")
        base = {
            "id": kpi_id,
            "metric_view": check.get("metric_view"),
            "measure": check.get("measure"),
            "expected": _json_safe(check.get("expected")),
            "tolerance": check.get("tolerance"),
        }
        if check.get("sql") is None:
            skipped += 1
            results.append(
                {
                    **base,
                    "actual": None,
                    "status": "skip",
                    "skip_reason": check.get("skip_reason"),
                }
            )
            continue
        if isinstance(kpi_id, str) and kpi_id in execution_errors:
            errored += 1
            results.append(
                {
                    **base,
                    "actual": None,
                    "status": "error",
                    "error": str(execution_errors[kpi_id])[:200],
                }
            )
            continue
        actual = actuals.get(kpi_id)
        delta = _numeric_delta(actual, check.get("expected"))
        if compare_value(actual, check.get("expected"), check.get("tolerance")):
            passed += 1
            status = "pass"
        else:
            failed += 1
            status = "fail"
        results.append(
            {
                **base,
                "actual": _json_safe(actual),
                "delta": _json_safe(delta),
                "status": status,
            }
        )
    evaluated = passed + failed + errored
    return {
        "ok": failed == 0 and errored == 0,
        "count": len(results),
        "evaluated": evaluated,
        "passed": passed,
        "failed": failed,
        "skipped": skipped,
        "errors": errored,
        "results": results,
    }
