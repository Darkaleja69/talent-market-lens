"""Offline checker for the RF -> command -> evidence -> status convergence matrix."""
from __future__ import annotations

import re
from pathlib import Path

DEFAULT_REQUIRED_RFS = tuple(f"RF-{number}" for number in range(1, 18))
ALLOWED_STATES = ("Pendiente", "En curso", "Verde", "Desviación aprobada", "Bloqueado")
GREEN_STATES = ("Verde", "Desviación aprobada")
EVIDENCE_REQUIRED_STATES = ("En curso", "Verde", "Desviación aprobada")
PLACEHOLDERS = ("", "-", "—", "–")
_STATE_BOUNDARY = " \t`([{—–-:;,."


def _cells(line):
    return [cell.strip() for cell in line.strip().strip("|").split("|")]


def _header_index(header, name):
    for index, cell in enumerate(header):
        if name in cell.lower():
            return index
    return None


def _rf_index(header):
    for index, cell in enumerate(header):
        normalized = cell.strip().strip("*`_ ").lower()
        if normalized == "rf":
            return index
    return _header_index(header, "rf")


def _parse_state(cell):
    """Extract a known state; trailing notes (e.g. [NO VERIFICADO]) are allowed."""
    text = " ".join(str(cell or "").strip().split())
    for state in sorted(ALLOWED_STATES, key=len, reverse=True):
        if text == state:
            return state
        if (
            text.startswith(state)
            and len(text) > len(state)
            and text[len(state)] in _STATE_BOUNDARY
        ):
            return state
    return text


def _is_placeholder(value):
    text = str(value or "").strip().strip("`").strip()
    return text in PLACEHOLDERS


def check_convergence(path, require_green=False, required_rfs=None):
    """Validate the RF -> command -> evidence -> status matrix of convergence.md."""
    required = tuple(required_rfs) if required_rfs is not None else DEFAULT_REQUIRED_RFS
    text = Path(path).read_text(encoding="utf-8-sig")
    lines = text.splitlines()

    header = None
    for line in lines:
        if not line.strip().startswith("|"):
            continue
        cells = _cells(line)
        if any(cell.strip().strip("*`_ ").lower() == "rf" for cell in cells):
            header = [cell.lower() for cell in cells]
            break
    if header is None:
        return {
            "path": str(path),
            "rows": 0,
            "missing": list(required),
            "invalid": ["no se encontró la cabecera de la matriz (columna RF)"],
            "by_status": {},
            "require_green": bool(require_green),
            "ok": False,
        }

    rf_index = _rf_index(header)
    state_index = _header_index(header, "estado")
    evidence_index = _header_index(header, "evidencia")
    command_index = _header_index(header, "comando")
    if (
        rf_index is None
        or state_index is None
        or evidence_index is None
        or command_index is None
    ):
        return {
            "path": str(path),
            "rows": 0,
            "missing": list(required),
            "invalid": [
                "la matriz no declara las columnas RF, Comando, Evidencia y Estado"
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
        rf = None
        if rf_index < len(cells):
            candidate = cells[rf_index].strip().strip("`*_ ")
            match = re.match(r"^(RF-\d+)\b", candidate)
            if match:
                rf = match.group(1)
        if rf is None or rf not in required:
            continue
        if rf in rows:
            invalid.append(f"{rf}: fila duplicada")
            continue
        rows[rf] = cells
        raw_state = cells[state_index] if state_index < len(cells) else ""
        state = _parse_state(raw_state)
        key = state if state in ALLOWED_STATES else (raw_state or "vacío")
        by_status[key] = by_status.get(key, 0) + 1
        if state not in ALLOWED_STATES:
            invalid.append(f"{rf}: estado no válido ({raw_state or 'vacío'})")
        evidence = cells[evidence_index] if evidence_index < len(cells) else ""
        if state in EVIDENCE_REQUIRED_STATES and _is_placeholder(evidence):
            invalid.append(f"{rf}: sin evidencia para el estado {state}")
        command = cells[command_index] if command_index < len(cells) else ""
        if _is_placeholder(command):
            invalid.append(f"{rf}: sin comando ni prueba")
        if require_green and state not in GREEN_STATES:
            invalid.append(f"{rf}: estado {state or 'vacío'} no es verde")

    missing = [rf for rf in required if rf not in rows]
    return {
        "path": str(path),
        "rows": len(rows),
        "missing": missing,
        "invalid": invalid,
        "by_status": by_status,
        "require_green": bool(require_green),
        "ok": not missing and not invalid,
    }
