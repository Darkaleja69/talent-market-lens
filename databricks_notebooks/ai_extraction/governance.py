"""Offline governance checks: convergence matrix and documentation inventory.

These checks are deterministic and read only local files. Missing documentation
is reported as ``[NO VERIFICADO]`` instead of being silently accepted.
"""
from __future__ import annotations

from pathlib import Path

REQUIRED_RFS = tuple(f"RF-{number}" for number in range(1, 15))
ALLOWED_STATES = ("Pendiente", "En curso", "Verde", "Desviación aprobada", "Bloqueado")
GREEN_STATES = ("Verde", "Desviación aprobada")

DOC_PATHS = (
    "docs/ai/governance.md",
    "docs/databricks-de/roadmap.md",
    "docs/es/ROADMAP.md",
    "docs/costs.md",
    "docs/RUNBOOK.md",
    "AGENTS.md",
)


def _cells(line):
    return [cell.strip() for cell in line.strip().strip("|").split("|")]


def _header_index(header, name):
    for index, cell in enumerate(header):
        if name in cell.lower():
            return index
    return None


def check_convergence(path, require_green=False):
    """Check that every RF-1..RF-14 has a row with status and evidence."""
    text = Path(path).read_text(encoding="utf-8-sig")
    lines = text.splitlines()

    header = None
    for line in lines:
        if line.strip().startswith("|"):
            cells = _cells(line)
            if cells and cells[0].lower() == "rf":
                header = [cell.lower() for cell in cells]
                break
    if header is None:
        return {
            "path": str(path),
            "rows": 0,
            "missing": list(REQUIRED_RFS),
            "invalid": ["no se encontró la cabecera de la matriz (columna RF)"],
            "by_status": {},
            "require_green": bool(require_green),
            "ok": False,
        }

    state_index = _header_index(header, "estado")
    evidence_index = _header_index(header, "evidencia")
    command_index = _header_index(header, "comando")
    if state_index is None or evidence_index is None or command_index is None:
        return {
            "path": str(path),
            "rows": 0,
            "missing": list(REQUIRED_RFS),
            "invalid": [
                "la matriz no declara las columnas Comando / prueba, Estado y Evidencia"
            ],
            "by_status": {},
            "require_green": bool(require_green),
            "ok": False,
        }

    rows = {}
    invalid = []
    by_status = {}
    for line in lines:
        if not line.strip().startswith("|"):
            continue
        cells = _cells(line)
        if not cells or cells[0] not in REQUIRED_RFS:
            continue
        rf = cells[0]
        if rf in rows:
            invalid.append(f"{rf}: fila duplicada")
            continue
        rows[rf] = cells
        state = cells[state_index] if state_index < len(cells) else ""
        by_status[state] = by_status.get(state, 0) + 1
        if state not in ALLOWED_STATES:
            invalid.append(f"{rf}: estado no válido ({state or 'vacío'})")
        evidence = cells[evidence_index] if evidence_index < len(cells) else ""
        if not evidence or evidence in ("-", "—"):
            invalid.append(f"{rf}: sin evidencia")
        command = cells[command_index] if command_index < len(cells) else ""
        if not command or command in ("-", "—"):
            invalid.append(f"{rf}: sin comando ni prueba")
        if require_green and state not in GREEN_STATES:
            invalid.append(f"{rf}: estado {state or 'vacío'} no es verde")

    missing = [rf for rf in REQUIRED_RFS if rf not in rows]
    return {
        "path": str(path),
        "rows": len(rows),
        "missing": missing,
        "invalid": invalid,
        "by_status": by_status,
        "require_green": bool(require_green),
        "ok": not missing and not invalid,
    }


def check_docs(root=None):
    """Check the RF-13 documentation inventory (existence and non-empty)."""
    base = Path(root) if root is not None else Path(__file__).resolve().parents[2]
    checks = []
    for relative in DOC_PATHS:
        target = base / relative
        exists = target.is_file() and target.stat().st_size > 0
        checks.append(
            {
                "path": relative,
                "size": target.stat().st_size if target.is_file() else 0,
                "status": "ok" if exists else "[NO VERIFICADO]",
            }
        )
    return {
        "root": str(base),
        "checks": checks,
        "ok": all(check["status"] == "ok" for check in checks),
    }
