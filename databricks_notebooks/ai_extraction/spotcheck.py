"""Deterministic spot-check viewer for T-02 silver labels.

This module is pure: it selects a stratified sample from the ``dev`` split,
computes evidence highlight spans, renders one self-contained HTML page and
builds the review JSON contract. It never calls a model, Spark or the network.

The generated HTML contains the local job descriptions, so the caller must keep
it outside the repository. The module itself contains no descriptions or PII.
"""
from __future__ import annotations

import hashlib
import html
import json
import re
import statistics

from ai_extraction import validate

DEFAULT_SEED = 20261213
DEFAULT_SAMPLE = 12
REVIEW_STATUSES = ("OK", "Revisar")

# Field used in the contract, Spanish title shown in the viewer.
BLOCKS = (
    ("seniority", "Seniority"),
    ("years", "Años"),
    ("education", "Educación"),
    ("certifications", "Certificaciones"),
    ("languages", "Idiomas"),
    ("skills", "Skills"),
    ("benefits", "Beneficios"),
    ("contract", "Contrato"),
    ("ai_usage", "Uso de IA"),
    ("salary_mentioned", "Salario"),
)
BLOCK_FIELDS = tuple(field for field, _ in BLOCKS)
_SENIORITY_FIELDS = (
    "seniority",
    "years",
    "education",
    "contract",
    "ai_usage",
    "salary_mentioned",
)
_ARRAY_FIELDS = ("certifications", "languages", "skills", "benefits")
_PRIMARY_DIMENSIONS = ("source", "language", "length", "salary", "ai")
_DIMENSIONS = _PRIMARY_DIMENSIONS + ("seniority",)
_EXPECTED_LEVELS = {
    "source": ("LinkedIn", "Multi-site"),
    "language": ("en", "es"),
    "length": ("short", "long"),
    "salary": ("salary", "no_salary"),
    "ai": ("ai", "no_ai"),
    "seniority": ("Intern", "Junior", "Mid-Senior", "Senior", "Executive", "Unknown"),
}
_ES_MARKERS = {
    "el", "la", "los", "las", "de", "del", "que", "y", "en", "para", "con",
    "por", "una", "un", "se", "como", "más", "años", "experiencia", "puesto",
    "trabajo", "equipo", "datos", "conocimientos", "buscamos", "ofrecemos",
    "requisitos", "funciones", "será", "tendrás", "nuestro", "nuestra",
}
_EN_MARKERS = {
    "the", "and", "with", "for", "you", "we", "our", "experience", "data",
    "skills", "team", "work", "will", "have", "to", "of", "in", "a", "an",
    "is", "are", "that", "this", "job", "role", "requirements",
    "responsibilities", "benefits", "your", "about", "what",
}
_WORD_RE = re.compile(r"[a-záéíóúüñ]+", re.IGNORECASE)
_ACCENT_RE = re.compile(r"[áéíóúüñ]", re.IGNORECASE)
_SOURCE_ALIASES = {
    "linkedin": "LinkedIn",
    "multi-site": "Multi-site",
    "multisite": "Multi-site",
    "multi site": "Multi-site",
}


def _source(row):
    value = str(row.get("source") or "").strip()
    if not value:
        return "unknown"
    return _SOURCE_ALIASES.get(value.lower(), value)


def _description(row):
    return str(row.get("description_clean") or row.get("description") or "")


def _expected(row):
    value = row.get("expected")
    return value if isinstance(value, dict) else {}


def _block(expected, field):
    value = expected.get(field)
    return value if isinstance(value, dict) else {}


def detect_language(text):
    """Small deterministic ES/EN heuristic for stratification."""
    raw = str(text or "").lower()
    words = _WORD_RE.findall(raw)
    if not words:
        return "en"
    es = sum(1 for word in words if word in _ES_MARKERS)
    en = sum(1 for word in words if word in _EN_MARKERS)
    if _ACCENT_RE.search(raw):
        es += 2
    return "es" if es > en else "en"


def median_length(rows):
    lengths = sorted(len(_description(row)) for row in rows)
    if not lengths:
        return 0
    return statistics.median(lengths)


def _features(row, median):
    expected = _expected(row)
    salary = _block(expected, "salary_mentioned")
    ai_usage = _block(expected, "ai_usage")
    seniority = _block(expected, "seniority")
    length = len(_description(row))
    declared_language = str(row.get("lang") or "").lower()
    language = (
        declared_language
        if declared_language in ("en", "es")
        else detect_language(_description(row))
    )
    return {
        "source": _source(row),
        "language": language,
        "length": "short" if length <= median else "long",
        "salary": "salary" if salary.get("mentioned") is True else "no_salary",
        "ai": "ai" if ai_usage.get("uses") is True else "no_ai",
        "seniority": str(seniority.get("v") or "Unknown"),
    }


def _rank(row, seed):
    sample_id = str(row.get("sample_id") or "")
    return hashlib.sha256(f"{seed}|{sample_id}".encode("utf-8")).hexdigest()


def _level_list(levels):
    return ", ".join(sorted(levels))


def select_spotcheck(rows, sample_size=DEFAULT_SAMPLE, seed=DEFAULT_SEED):
    """Select a deterministic, stratified sample from the ``dev`` split.

    The first greedy phase covers every available level of source, language,
    length, salary and AI usage; the second covers the seniority enum values;
    the fill phase round-robins over the full strata. With 12 slots the first
    ten primary levels fit and two seniority values remain if they exist. Rows
    from ``test`` are never selected. Missing/uncovered levels are reported in
    ``notes`` instead of failing.
    """
    sample_size = max(0, int(sample_size))
    dev = [
        row
        for row in rows
        if str(row.get("split")) == "dev" and _description(row).strip()
    ]
    result = {
        "selected": [],
        "features": {},
        "population": len(dev),
        "sample_size": sample_size,
        "seed": seed,
        "strata": {},
        "missing_levels": [],
        "uncovered_levels": [],
        "notes": [],
    }
    if not dev:
        result["notes"].append("No hay ofertas dev con descripción; no se genera muestra.")
        return result

    median = median_length(dev)
    items = [(row, _features(row, median)) for row in dev]
    items.sort(key=lambda item: _rank(item[0], seed))
    present = {
        dim: sorted({features[dim] for _, features in items}) for dim in _DIMENSIONS
    }
    selected = []
    covered = {dim: set() for dim in _DIMENSIONS}
    remaining = list(items)

    # Phase 1: primary marginal levels (source, EN/ES, short/long,
    # salary/no_salary, ai/no_ai). Ties keep the hash rank order. This phase
    # guarantees Multi-site when the sample has at least the ten primary levels.
    while len(selected) < sample_size and remaining:
        best_index = None
        best_gain = 0
        for index, (_, features) in enumerate(remaining):
            gain = sum(
                1 for dim in _PRIMARY_DIMENSIONS if features[dim] not in covered[dim]
            )
            if gain > best_gain:
                best_index = index
                best_gain = gain
        if best_index is None or best_gain == 0:
            break
        row, features = remaining.pop(best_index)
        selected.append((row, features))
        for dim in _DIMENSIONS:
            covered[dim].add(features[dim])

    # Phase 2: use the remaining slots to cover distinct seniority values.
    while len(selected) < sample_size and remaining:
        best_index = None
        for index, (_, features) in enumerate(remaining):
            if features["seniority"] not in covered["seniority"]:
                best_index = index
                break
        if best_index is None:
            break
        row, features = remaining.pop(best_index)
        selected.append((row, features))
        for dim in _DIMENSIONS:
            covered[dim].add(features[dim])

    # Phase 3: fill by round-robin over the full strata, preserving rank order.
    groups = {}
    for row, features in remaining:
        key = tuple(features[dim] for dim in _DIMENSIONS)
        groups.setdefault(key, []).append((row, features))
    group_keys = sorted(groups)
    while len(selected) < sample_size and any(groups[key] for key in group_keys):
        for key in group_keys:
            if not groups[key]:
                continue
            row, features = groups[key].pop(0)
            selected.append((row, features))
            for dim in _DIMENSIONS:
                covered[dim].add(features[dim])
            if len(selected) >= sample_size:
                break

    selected.sort(key=lambda item: _rank(item[0], seed))
    result["selected"] = [row for row, _ in selected]
    result["features"] = {
        str(row.get("sample_id")): features for row, features in selected
    }
    result["strata"] = {
        "|".join(features[dim] for dim in _DIMENSIONS): 0
        for _, features in selected
    }
    for _, features in selected:
        key = "|".join(features[dim] for dim in _DIMENSIONS)
        result["strata"][key] += 1

    missing = {
        dim: [value for value in _EXPECTED_LEVELS[dim] if value not in present[dim]]
        for dim in _DIMENSIONS
    }
    uncovered = {
        dim: [value for value in present[dim] if value not in covered[dim]]
        for dim in _DIMENSIONS
    }
    result["missing_levels"] = [
        f"{dim}={value}" for dim, values in missing.items() for value in values
    ]
    result["uncovered_levels"] = [
        f"{dim}={value}" for dim, values in uncovered.items() for value in values
    ]

    result["notes"].append(
        f"Población dev: {len(dev)}; seleccionadas {len(selected)} de "
        f"{sample_size} (semilla {seed})."
    )
    if result["missing_levels"]:
        result["notes"].append(
            "Niveles ausentes en dev (ajuste documentado): "
            + _level_list(result["missing_levels"])
        )
    if result["uncovered_levels"]:
        result["notes"].append(
            "Niveles presentes no cubiertos por el tamaño de muestra: "
            + _level_list(result["uncovered_levels"])
        )
    if len(selected) < sample_size:
        result["notes"].append(
            f"Solo hay {len(selected)} ofertas elegibles para una muestra de "
            f"{sample_size}; se generan las disponibles."
        )
    return result


def expected_evidences(expected):
    """All non-empty evidence strings of an ``expected`` object."""
    evidences = []
    if not isinstance(expected, dict):
        return evidences
    for field in _SENIORITY_FIELDS:
        block = _block(expected, field)
        if isinstance(block.get("e"), str) and block["e"].strip():
            evidences.append(block["e"])
    for field in _ARRAY_FIELDS:
        items = expected.get(field)
        if not isinstance(items, list):
            continue
        for item in items:
            if isinstance(item, dict) and isinstance(item.get("e"), str):
                if item["e"].strip():
                    evidences.append(item["e"])
    return evidences


def highlight_spans(description, evidences):
    """Return merged original-text spans whose normalized text matches evidence."""
    text = str(description or "")
    if not text:
        return []
    normalized, index_map = validate._normalize_with_map(text)
    spans = []
    for evidence in evidences:
        needle = validate.normalize_text(evidence)
        if not needle:
            continue
        start = 0
        while True:
            position = normalized.find(needle, start)
            if position < 0:
                break
            original_start = index_map[position]
            original_end = index_map[position + len(needle) - 1] + 1
            spans.append((original_start, original_end))
            start = position + 1
    spans.sort()
    merged = []
    for start, end in spans:
        if merged and start <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], end))
        else:
            merged.append((start, end))
    return merged


def _escape(value):
    return html.escape("" if value is None else str(value), quote=True)


def _evidence_html(block):
    evidence = block.get("e")
    if not isinstance(evidence, str) or not evidence.strip():
        return ""
    return f'<div class="evidence">Evidencia: <q>{_escape(evidence)}</q></div>'


def _reason_html(block):
    reason = block.get("r")
    if not isinstance(reason, str) or not reason.strip():
        return ""
    return f'<div class="reason">Motivo: {_escape(reason)}</div>'


def _confidence(value):
    return _escape(value) if isinstance(value, str) and value else "—"


def _render_block_value(field, block):
    if field == "seniority":
        value = f"<strong>{_escape(block.get('v', '—'))}</strong>"
        return f"<p>{value} · confianza {_confidence(block.get('c'))}</p>"
    if field == "years":
        minimum = block.get("min")
        maximum = block.get("max")
        if minimum is None and maximum is None:
            text = "Sin mención de años"
        elif maximum is None:
            text = f"Desde {minimum} años"
        elif minimum is None:
            text = f"Hasta {maximum} años"
        else:
            text = f"{minimum}–{maximum} años"
        return f"<p>{_escape(text)} · confianza {_confidence(block.get('c'))}</p>"
    if field == "education":
        field_text = block.get("field")
        extra = f" ({_escape(field_text)})" if field_text else ""
        return (
            f"<p><strong>{_escape(block.get('level', '—'))}</strong>{extra}"
            f" · confianza {_confidence(block.get('c'))}</p>"
        )
    if field == "contract":
        return (
            f"<p>Tipo <strong>{_escape(block.get('type', '—'))}</strong> · "
            f"jornada <strong>{_escape(block.get('schedule', '—'))}</strong> · "
            f"confianza {_confidence(block.get('c'))}</p>"
        )
    if field == "ai_usage":
        uses = block.get("uses")
        uses_text = "Sí" if uses is True else "No" if uses is False else "—"
        return (
            f"<p>Usa IA: <strong>{uses_text}</strong> · tipo "
            f"<strong>{_escape(block.get('type', '—'))}</strong> · confianza "
            f"{_confidence(block.get('c'))}</p>"
        )
    if field == "salary_mentioned":
        confidence = f"confianza {_confidence(block.get('c'))}"
        if block.get("mentioned") is not True:
            return f"<p>Sin importe mencionado · {confidence}</p>"
        raw = block.get("raw")
        bits = [
            f"Importe: <strong>{_escape(raw)}</strong>" if raw else "Importe mencionado",
            f"min {_escape(block.get('min', '—'))}",
            f"max {_escape(block.get('max', '—'))}",
            f"{_escape(block.get('currency', '—'))}/{_escape(block.get('period', '—'))}",
            confidence,
        ]
        return f"<p>{' · '.join(bits)}</p>"
    return ""


def _render_array(field, items):
    if not isinstance(items, list) or not items:
        return '<p class="muted">Sin valores.</p>'
    rendered = []
    for item in items:
        if not isinstance(item, dict):
            continue
        name = _escape(item.get("name", "—"))
        extra = []
        if field == "languages":
            extra.append(f"nivel {_escape(item.get('level', '—'))}")
        if field == "skills":
            must = item.get("must")
            extra.append(
                "imprescindible" if must is True
                else "deseable" if must is False
                else "must no indicado"
            )
        confidence = f"confianza {_confidence(item.get('c'))}"
        detail = " · ".join(extra + [confidence])
        evidence = _evidence_html(item)
        rendered.append(
            f"<li><strong>{name}</strong> <span class=\"muted\">({detail})</span>"
            f"{evidence}</li>"
        )
    return f"<ul>{''.join(rendered)}</ul>"


def _render_block(field, title, expected):
    block = _block(expected, field)
    if field in _ARRAY_FIELDS:
        value_html = _render_array(field, expected.get(field))
    else:
        value_html = _render_block_value(field, block)
        value_html += _reason_html(block) + _evidence_html(block)
    return (
        f'<div class="block" data-field="{field}">'
        f"<h3>{_escape(title)}</h3>"
        f"{value_html}"
        '<div class="review">'
        f'<label>Estado <select class="status" data-field="{field}">'
        '<option value="OK">OK</option><option value="Revisar">Revisar</option>'
        "</select></label>"
        f'<label>Nota <input class="note" data-field="{field}" maxlength="200" '
        'placeholder="observación corta"></label>'
        "</div></div>"
    )


def _render_card(row):
    sample_id = str(row.get("sample_id") or "")
    expected = _expected(row)
    description = _description(row)
    spans = highlight_spans(description, expected_evidences(expected))
    parts = []
    position = 0
    for start, end in spans:
        parts.append(_escape(description[position:start]))
        parts.append(f"<mark>{_escape(description[start:end])}</mark>")
        position = end
    parts.append(_escape(description[position:]))
    description_html = "".join(parts)
    title = row.get("title") or "—"
    company = row.get("company_name") or "—"
    source = row.get("source") or "—"
    split = row.get("split") or "—"
    labeler = row.get("labeler") or "—"
    blocks = "".join(
        _render_block(field, block_title, expected)
        for field, block_title in BLOCKS
    )
    return (
        f'<article class="card" data-sample-id="{_escape(sample_id)}">'
        '<header class="card-header">'
        f'<span class="sample-id">{_escape(sample_id)}</span>'
        f"<h2>{_escape(title)}</h2>"
        f'<p class="meta">{_escape(company)} · {_escape(source)} · {_escape(split)}'
        f" · {_escape(labeler)}</p>"
        "</header>"
        f'<div class="description"><pre>{description_html}</pre></div>'
        f'<div class="blocks">{blocks}</div>'
        "</article>"
    )


def render_html(rows, notes=(), seed=DEFAULT_SEED, sample_size=DEFAULT_SAMPLE):
    """Render the complete self-contained HTML viewer (no external resources)."""
    cards = "".join(_render_card(row) for row in rows)
    note_items = "".join(f"<li>{_escape(note)}</li>" for note in notes)
    notes_html = f'<ul class="notes">{note_items}</ul>' if note_items else ""
    return f"""<!DOCTYPE html>
<html lang="es">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Spot-check T-02 — {len(rows)} ofertas</title>
<style>
:root {{ color-scheme: light dark; }}
body {{ font-family: system-ui, -apple-system, Segoe UI, sans-serif; margin: 0; padding: 24px; line-height: 1.45; }}
h1 {{ font-size: 1.45rem; margin: 0 0 8px; }}
h2 {{ font-size: 1.05rem; margin: 4px 0; }}
h3 {{ font-size: .92rem; margin: 14px 0 4px; text-transform: uppercase; letter-spacing: .04em; opacity: .75; }}
.toolbar {{ position: sticky; top: 0; z-index: 2; background: Canvas; padding: 10px 0; display: flex; gap: 10px; flex-wrap: wrap; align-items: center; border-bottom: 1px solid #8884; }}
button {{ font: inherit; padding: 8px 12px; border-radius: 8px; border: 1px solid #8888; background: #2563eb; color: white; cursor: pointer; }}
button.secondary {{ background: #334155; }}
#status {{ font-size: .9rem; opacity: .8; }}
.notes {{ font-size: .9rem; }}
.card {{ border: 1px solid #8886; border-radius: 12px; padding: 16px; margin: 18px 0; }}
.card-header {{ display: flex; gap: 10px; flex-wrap: wrap; align-items: baseline; }}
.sample-id {{ font-family: ui-monospace, SFMono-Regular, Consolas, monospace; font-size: .8rem; background: #8882; padding: 2px 6px; border-radius: 6px; }}
.meta {{ margin: 2px 0 0; font-size: .85rem; opacity: .75; }}
.description {{ max-height: 24rem; overflow: auto; border: 1px solid #8884; border-radius: 8px; padding: 10px; margin: 12px 0; background: #8881; }}
.description pre {{ margin: 0; white-space: pre-wrap; word-break: break-word; font-family: inherit; font-size: .92rem; }}
mark {{ background: #fde68a; color: #111; padding: 0 2px; border-radius: 3px; }}
.blocks {{ display: grid; gap: 4px; }}
.block {{ border-top: 1px dashed #8885; padding: 6px 0; }}
.block p {{ margin: 2px 0; }}
.evidence, .reason {{ font-size: .84rem; opacity: .8; }}
.review {{ display: flex; gap: 12px; flex-wrap: wrap; margin-top: 6px; }}
.review label {{ font-size: .85rem; display: flex; gap: 6px; align-items: center; }}
.review input {{ width: 18rem; max-width: 100%; padding: 4px 6px; }}
.muted {{ opacity: .65; }}
ul {{ margin: 4px 0; padding-left: 20px; }}
</style>
</head>
<body>
<h1>Spot-check T-02 — {len(rows)} ofertas</h1>
<p class="muted">Semilla {_escape(seed)} · muestra solicitada {_escape(sample_size)} · solo split dev · etiquetas silver con <code>draft=true</code>.</p>
{notes_html}
<div class="toolbar">
<button type="button" id="copy">Copiar revisión</button>
<button type="button" id="download" class="secondary">Descargar revisión</button>
<span id="status"></span>
</div>
{cards}
<script>
function collectReview() {{
  const entries = [];
  document.querySelectorAll('.card').forEach((card) => {{
    const sampleId = card.dataset.sampleId;
    card.querySelectorAll('.block').forEach((block) => {{
      entries.push({{
        sample_id: sampleId,
        field: block.dataset.field,
        status: block.querySelector('select').value,
        note: block.querySelector('input').value.trim(),
      }});
    }});
  }});
  return entries;
}}
function reviewJson() {{
  return JSON.stringify(collectReview(), null, 2);
}}
function setStatus(text) {{
  document.getElementById('status').textContent = text;
}}
async function copyReview() {{
  const text = reviewJson();
  try {{
    await navigator.clipboard.writeText(text);
    setStatus('Revisión copiada al portapapeles.');
  }} catch (error) {{
    const area = document.createElement('textarea');
    area.value = text;
    document.body.appendChild(area);
    area.select();
    const copied = document.execCommand('copy');
    area.remove();
    setStatus(copied ? 'Revisión copiada al portapapeles.' : 'No se pudo copiar; usa Descargar revisión.');
  }}
}}
function downloadReview() {{
  const blob = new Blob([reviewJson()], {{ type: 'application/json' }});
  const url = URL.createObjectURL(blob);
  const link = document.createElement('a');
  link.href = url;
  link.download = 't02-spotcheck-review.json';
  document.body.appendChild(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
  setStatus('Revisión descargada.');
}}
document.getElementById('copy').addEventListener('click', copyReview);
document.getElementById('download').addEventListener('click', downloadReview);
</script>
</body>
</html>
"""


def review_json(entries):
    """Validate review entries and return the JSON contract as text.

    The browser builds the same shape: ``sample_id``, ``field``, ``status`` and
    ``note``. This function is the Python-side contract used by tests.
    """
    normalized = []
    for entry in entries:
        sample_id = str(entry.get("sample_id") or "").strip()
        field = str(entry.get("field") or "").strip()
        status = str(entry.get("status") or "").strip()
        note = str(entry.get("note") or "").strip()
        if not sample_id:
            raise ValueError("review entry without sample_id")
        if field not in BLOCK_FIELDS:
            raise ValueError(f"unknown review field: {field!r}")
        if status not in REVIEW_STATUSES:
            raise ValueError(f"unknown review status: {status!r}")
        normalized.append(
            {"sample_id": sample_id, "field": field, "status": status, "note": note}
        )
    return json.dumps(normalized, ensure_ascii=False, indent=2)
