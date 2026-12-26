"""Deterministic ES/EN CV skill extraction with redacted evidence (spec 017, T-03).

Pure standard library, offline and LLM-free. Extraction matches normalized
ES/EN aliases on the original text with word boundaries and greedy
longest-span coverage, then returns canonical skills with exact spans and
short single-line snippets redacted for PII. ``redact_pii`` is deterministic
and reusable; ``unknown_rate`` measures technical-looking tokens not covered
by the taxonomy.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from cv_recommender.taxonomy import (
    Taxonomy,
    get_default_taxonomy,
    normalize_text,
    normalize_with_offsets,
)

SNIPPET_MAX_LENGTH = 120
LANGUAGE_CODES = ("es", "en")

# --- PII redaction ---------------------------------------------------------
_MARKERS = {
    "URL": "[URL]",
    "EMAIL": "[EMAIL]",
    "ID": "[ID]",
    "PHONE": "[PHONE]",
}
_EMAIL_RE = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}")
_URL_RE = re.compile(
    r"(?i)(?:"
    r"\b(?:https?|ftp)://[^\s<>()\[\]{}\"']+"
    r"|\bwww\.[^\s<>()\[\]{}\"']+"
    r"|\b(?:www\.)?(?:linkedin|github|gitlab)\.com/[^\s<>()\[\]{}\"']+"
    r"|\bmailto:[^\s<>()\[\]{}\"']+"
    r")"
)
_DNI_RE = re.compile(r"(?<![A-Za-z0-9])\d{8}[A-Za-z](?![A-Za-z0-9])")
_NIE_RE = re.compile(r"(?<![A-Za-z0-9])[XYZxyz]\d{7}[A-Za-z](?![A-Za-z0-9])")
_SSN_RE = re.compile(r"(?<!\d)\d{3}-\d{2}-\d{4}(?!\d)")
_PASSPORT_RE = re.compile(r"(?<![A-Za-z0-9])[A-Za-z]{1,2}\d{7,8}(?![A-Za-z0-9])")
_PHONE_INTL_RE = re.compile(
    r"(?<![\w+])\+\d{1,3}(?:[\s.\-]?\(?\d{1,4}\)?){1,5}(?!\d)"
)
_PHONE_GROUPED_RE = re.compile(
    r"(?<![\d.])\d{3}[\s.\-]\d{3}[\s.\-]\d{3}(?!\d)"
)
_PHONE_DIGITS_RE = re.compile(r"(?<![\d.])\d{9}(?!\d)")

_REDACTION_PATTERNS = (
    ("URL", _URL_RE),
    ("EMAIL", _EMAIL_RE),
    ("ID", _DNI_RE),
    ("ID", _NIE_RE),
    ("ID", _SSN_RE),
    ("ID", _PASSPORT_RE),
    ("PHONE", _PHONE_INTL_RE),
    ("PHONE", _PHONE_GROUPED_RE),
    ("PHONE", _PHONE_DIGITS_RE),
)

_SNIPPET_TOKEN_RE = re.compile(r"\S+")


def _overlaps(start: int, end: int, spans) -> bool:
    return any(start < span_end and span_start < end for span_start, span_end, _ in spans)


def _find_redaction_spans(text: str) -> list[tuple[int, int, str]]:
    """Find non-overlapping PII spans in priority order (URL, EMAIL, ID, PHONE)."""
    spans: list[tuple[int, int, str]] = []
    for marker_key, pattern in _REDACTION_PATTERNS:
        for match in pattern.finditer(text):
            start, end = match.span()
            if marker_key == "URL":
                trimmed = match.group(0).rstrip(".,;:!?")
                end = start + len(trimmed)
            if end <= start:
                continue
            if _overlaps(start, end, spans):
                continue
            spans.append((start, end, _MARKERS[marker_key]))
    spans.sort(key=lambda item: (item[0], item[1], item[2]))
    return spans


def _redacted_document(text: str, spans) -> str:
    if not spans:
        return text
    parts: list[str] = []
    position = 0
    for start, end, marker in spans:
        parts.append(text[position:start])
        parts.append(marker)
        position = end
    parts.append(text[position:])
    return "".join(parts)


def redact_pii(text: str) -> str:
    """Replace emails, URLs, identifiers and phones with explicit markers."""
    if not isinstance(text, str):
        raise TypeError("el texto debe ser una cadena")
    spans = _find_redaction_spans(text)
    return _redacted_document(text, spans)


def _redacted_position(position: int, spans) -> int:
    delta = 0
    for start, end, marker in spans:
        if end <= position:
            delta += len(marker) - (end - start)
        else:
            break
    return position + delta


# --- Snippets --------------------------------------------------------------
def _build_snippet(
    redacted_text: str,
    match_start: int,
    match_end: int,
    max_length: int = SNIPPET_MAX_LENGTH,
) -> str:
    """Build a one-line <=120 char snippet of whole whitespace tokens.

    Working on the already redacted text and on full tokens keeps PII markers
    intact even when they are adjacent to the matched skill.
    """
    tokens = list(_SNIPPET_TOKEN_RE.finditer(redacted_text))
    if not tokens:
        return ""
    first = None
    last = None
    for index, token in enumerate(tokens):
        if token.end() > match_start and token.start() < match_end:
            if first is None:
                first = index
            last = index
    if first is None:
        return " ".join(redacted_text[match_start:match_end].split())[:max_length]
    lo, hi = first, last
    current = " ".join(tokens[i].group(0) for i in range(lo, hi + 1))
    if len(current) > max_length:
        return " ".join(redacted_text[match_start:match_end].split())[:max_length]
    while True:
        expanded = False
        if lo > 0:
            candidate = tokens[lo - 1].group(0) + " " + current
            if len(candidate) <= max_length:
                lo -= 1
                current = candidate
                expanded = True
        if hi + 1 < len(tokens):
            candidate = current + " " + tokens[hi + 1].group(0)
            if len(candidate) <= max_length:
                hi += 1
                current = candidate
                expanded = True
        if not expanded:
            break
    return current


# --- Extraction ------------------------------------------------------------
@dataclass(frozen=True)
class ExtractedSkill:
    """A canonical skill with its primary evidence span and matched alias."""

    skill: str
    start: int
    end: int
    snippet_redacted: str
    matched_text: str
    normalized: str
    mentions: int = 1

    @property
    def evidence(self) -> dict[str, Any]:
        return {
            "start": self.start,
            "end": self.end,
            "snippet_redacted": self.snippet_redacted,
        }

    def to_dict(self) -> dict[str, Any]:
        return {
            "skill": self.skill,
            "evidence": self.evidence,
            "matched_text": self.matched_text,
            "normalized": self.normalized,
            "mentions": self.mentions,
        }


@dataclass(frozen=True)
class ExtractionResult:
    """Deterministic extraction result in memory (never persisted)."""

    skills: tuple[ExtractedSkill, ...]
    language: str | None
    taxonomy_version: str
    unknown_rate: float
    candidate_count: int
    unknown_count: int

    @property
    def skill_names(self) -> tuple[str, ...]:
        return tuple(item.skill for item in self.skills)

    def to_cv_query(self) -> dict[str, Any]:
        """Return the exact closed dict accepted by ``schema.validate_cv_query``."""
        return {
            "language": self.language,
            "skills": [
                {"skill": item.skill, "evidence": item.evidence}
                for item in self.skills
            ],
            "years_experience": None,
            "preferences": None,
            "taxonomy_version": self.taxonomy_version,
        }

    def to_dict(self) -> dict[str, Any]:
        return {
            "skills": [item.to_dict() for item in self.skills],
            "language": self.language,
            "taxonomy_version": self.taxonomy_version,
            "unknown_rate": self.unknown_rate,
            "candidate_count": self.candidate_count,
            "unknown_count": self.unknown_count,
        }


@dataclass(frozen=True)
class _Candidate:
    start: int
    end: int
    canonical: str
    alias: str
    matched_text: str


def _alias_pattern(alias: str) -> re.Pattern[str]:
    """Compile a word-bounded pattern for a normalized alias."""
    if alias[-1].isalnum() or alias[-1] == "_":
        end_boundary = r"(?![\w])"
    else:
        # Symbol-ending aliases (C++, C#) may be followed by version digits.
        end_boundary = r"(?![^\W\d])"
    return re.compile(r"(?<![\w])" + re.escape(alias) + end_boundary)


def _case_pattern(form: str) -> re.Pattern[str]:
    if form[-1].isalnum() or form[-1] == "_":
        end_boundary = r"(?![\w])"
    else:
        end_boundary = r"(?![^\W\d])"
    return re.compile(r"(?<![\w])" + re.escape(form) + end_boundary)


def _case_context_ok(text: str, start: int, end: int, form: str) -> bool:
    """Reject single-letter case-sensitive tokens glued to an ampersand (R&D)."""
    if len(form) != 1:
        return True
    left = start - 1
    while left >= 0 and text[left].isspace():
        left -= 1
    right = end
    while right < len(text) and text[right].isspace():
        right += 1
    if left >= 0 and text[left] == "&":
        return False
    if right < len(text) and text[right] == "&":
        return False
    return True


def _collect_candidates(
    original: str, taxonomy: Taxonomy, redaction_spans
) -> list[_Candidate]:
    normalized, starts, ends = normalize_with_offsets(original)
    candidates: list[_Candidate] = []
    for alias, canonical in taxonomy.match_aliases():
        if alias not in normalized:
            continue
        pattern = _alias_pattern(alias)
        for match in pattern.finditer(normalized):
            norm_start, norm_end = match.span()
            orig_start = starts[norm_start]
            orig_end = ends[norm_end - 1]
            if _overlaps(orig_start, orig_end, redaction_spans):
                continue
            candidates.append(
                _Candidate(
                    start=orig_start,
                    end=orig_end,
                    canonical=canonical,
                    alias=alias,
                    matched_text=original[orig_start:orig_end],
                )
            )
    for form, canonical in taxonomy.case_sensitive_tokens():
        pattern = _case_pattern(form)
        for match in pattern.finditer(original):
            orig_start, orig_end = match.span()
            if not _case_context_ok(original, orig_start, orig_end, form):
                continue
            if _overlaps(orig_start, orig_end, redaction_spans):
                continue
            candidates.append(
                _Candidate(
                    start=orig_start,
                    end=orig_end,
                    canonical=canonical,
                    alias=normalize_text(form),
                    matched_text=original[orig_start:orig_end],
                )
            )
    return candidates


def _select_candidates(candidates: list[_Candidate]) -> list[_Candidate]:
    """Greedy coverage: longest span, earliest start, then canonical/alias."""
    ordered = sorted(
        candidates,
        key=lambda item: (
            -(item.end - item.start),
            item.start,
            item.canonical,
            item.alias,
        ),
    )
    selected: list[_Candidate] = []
    for candidate in ordered:
        if any(
            candidate.start < chosen.end and chosen.start < candidate.end
            for chosen in selected
        ):
            continue
        selected.append(candidate)
    selected.sort(key=lambda item: (item.start, item.end, item.canonical, item.alias))
    return selected


def _dedupe_skill(
    selected: list[_Candidate], redacted_text: str, redaction_spans
) -> tuple[ExtractedSkill, ...]:
    by_skill: dict[str, list[_Candidate]] = {}
    for candidate in selected:
        by_skill.setdefault(candidate.canonical, []).append(candidate)
    extracted: list[ExtractedSkill] = []
    for canonical, occurrences in by_skill.items():
        first = occurrences[0]
        redacted_start = _redacted_position(first.start, redaction_spans)
        redacted_end = _redacted_position(first.end, redaction_spans)
        snippet = _build_snippet(redacted_text, redacted_start, redacted_end)
        extracted.append(
            ExtractedSkill(
                skill=canonical,
                start=first.start,
                end=first.end,
                snippet_redacted=snippet,
                matched_text=first.matched_text,
                normalized=first.alias,
                mentions=len(occurrences),
            )
        )
    extracted.sort(key=lambda item: (item.start, item.skill))
    return tuple(extracted)


# --- Deterministic ES/EN language detection --------------------------------
_ES_LANGUAGE_RAW = set(
    """
    a al algo algun alguna algunas alguno algunos ante antes aqui asi aun aunque
    cada como con contra cual cuales cuando de del desde donde durante e el ella
    ellas ellos en entre era eran es esa esas ese eso esos esta estas este esto
    estos fue fueron ha han hasta hay la las le les lo los mas me mi mis mucho
    muy no nos o os otra otras otro otros para pero poco por porque que quien
    quienes se sea sean segun ser si sin sobre son su sus tambien tan tanto te
    tiene tienen todo todos tu tus un una unas uno unos y ya
    experiencia experiencias laboral profesional formacion educativo educacion
    habilidades conocimientos idiomas nivel anos ano meses empresa empresas puesto
    proyectos responsabilidades logros herramientas tecnologias datos analisis
    desarrollo gestion trabajo equipo
    """.split()
)
_EN_LANGUAGE_RAW = set(
    """
    a about above after again against all am an and any are as at be because
    been before being below between both but by can could did do does doing down
    during each few for from further had has have having he her here hers herself
    him himself his how i if in into is it its itself just me more most my myself
    no nor not now of off on once only or other our ours ourselves out over own
    same she should so some such than that the their theirs them themselves then
    there these they this those through to too under until up very was we were
    what when where which while who whom why will with would you your yours
    yourself yourselves
    experience experiences professional summary profile skills education
    language languages data analysis development management team teams project
    projects responsibilities achievements tools technologies company role degree
    years year months month built designed applied managed collaboration
    """.split()
)
_LANGUAGE_SHARED = _ES_LANGUAGE_RAW & _EN_LANGUAGE_RAW
_ES_LANGUAGE_STOPWORDS = frozenset(_ES_LANGUAGE_RAW - _LANGUAGE_SHARED)
_EN_LANGUAGE_STOPWORDS = frozenset(_EN_LANGUAGE_RAW - _LANGUAGE_SHARED)
_LANGUAGE_WORD_RE = re.compile(r"[a-z]+")


def _detect_language_from_redacted(redacted_text: str) -> str | None:
    normalized = normalize_text(redacted_text)
    words = _LANGUAGE_WORD_RE.findall(normalized)
    es_score = sum(1 for word in words if word in _ES_LANGUAGE_STOPWORDS)
    en_score = sum(1 for word in words if word in _EN_LANGUAGE_STOPWORDS)
    lowered = redacted_text.lower()
    es_score += lowered.count("ñ") + lowered.count("¿") + lowered.count("¡")
    if es_score > en_score:
        return "es"
    if en_score > es_score:
        return "en"
    return None


def detect_language(text: str) -> str | None:
    """Detect ``es``/``en`` by stopword counts plus Spanish ``ñ``/``¿``/``¡``.

    Ties (including texts with no signal) return ``None``.
    """
    if not isinstance(text, str):
        raise TypeError("el texto debe ser una cadena")
    return _detect_language_from_redacted(redact_pii(text))


# --- Unknown technical tokens ----------------------------------------------
_CANDIDATE_TOKEN_RE = re.compile(r"[^\W_][\w+#./\-]*")
_CANDIDATE_STOPWORDS = frozenset(
    """
    de la el los las un una y e o u en por para con sin del al se su sus mi mis
    tu tus que como mas muy pero porque cuando donde entre desde hasta sobre
    tambien ya ni si no the and for with of to in on at by or an as is are it
    if this that these those from not but all any can has have was were will
    your you we our their his her its they them who how why when where which
    what then than also more most each other some such about over under into
    via per using used use work working years year months month nivel level
    advanced avanzado native nativo intermediate intermedio basico basic fluent
    alto high medio medium bajo low grado degree ingenieria engineering ciencia
    science analisis analysis desarrollo development gestion management equipo
    team trabajo liderazgo leadership comunicacion communication resolucion
    problemas problem solving proyectos proyecto project perfil profile sintetico
    synthetic profesional professional ocupacion occupation objetivo objective
    formacion academica academic meritos honors referencias references
    disponibilidad availability inmediata immediate movilidad mobility
    geografica geographic datos data experiencia experience educacion education
    habilidades skills idiomas languages contacto contact nombre name direccion
    address puesto cargo empresa company logros achievements certificaciones
    certifications herramientas tools tecnologias technologies otros other
    curriculum vitae cv email mail telefono phone mobile tel fax nif dni nie
    ssn id ids url www http https ok e.g i.e etc vs ie eg p.ej pej
    es en fr de it pt nl ca eu gl es/en en/es
    """.split()
)


def _is_initial_context(text: str, start: int) -> bool:
    """True when a TitleCase token starts a line, bullet item or sentence."""
    line_start = text.rfind("\n", 0, start) + 1
    prefix = text[line_start:start]
    stripped = prefix.strip()
    if not stripped:
        return True
    if stripped.endswith((".", "!", "?", ":", ";")):
        return True
    if len(stripped) == 1 and stripped in "-*•·>–—":
        return True
    return False


def _looks_technical(token: str, text: str, start: int) -> bool:
    if not any(ch.isalpha() for ch in token):
        return False
    if "+" in token or "#" in token:
        return True
    if "." in token:
        parts = token.split(".")
        if len(parts) >= 2 and all(len(part) >= 2 for part in parts):
            return True
    if "/" in token:
        parts = token.split("/")
        if len(parts) >= 2 and all(len(part) >= 2 for part in parts):
            return True
    for index in range(1, len(token)):
        if token[index].isupper() and token[index - 1].islower():
            return True
    if 2 <= len(token) <= 8 and all(
        ch.isupper() or ch.isdigit() for ch in token
    ):
        if sum(1 for ch in token if ch.isupper()) >= 2:
            return True
    if (
        token[0].isupper()
        and token.isalpha()
        and all(not ch.isupper() for ch in token[1:])
        and not _is_initial_context(text, start)
    ):
        return True
    return False


def _unknown_stats(
    text: str, selected: list[_Candidate], redaction_spans
) -> tuple[float, int, int]:
    candidates: set[str] = set()
    unknowns: set[str] = set()
    for match in _CANDIDATE_TOKEN_RE.finditer(text):
        start, end = match.span()
        token = match.group(0).rstrip(".,;:!?/_-")
        if not token:
            continue
        end = start + len(token)
        normalized = normalize_text(token)
        if not normalized or normalized in _CANDIDATE_STOPWORDS:
            continue
        if _overlaps(start, end, redaction_spans):
            continue
        covered = any(
            start < chosen.end and chosen.start < end for chosen in selected
        )
        if covered:
            candidates.add(normalized)
            continue
        if len(token) < 2:
            continue
        if not _looks_technical(token, text, start):
            continue
        candidates.add(normalized)
        unknowns.add(normalized)
    if not candidates:
        return 0.0, 0, 0
    return len(unknowns) / len(candidates), len(candidates), len(unknowns)


# --- Public extraction API -------------------------------------------------
def extract_cv(
    text: str,
    taxonomy: Taxonomy | None = None,
    language: str | None = None,
) -> ExtractionResult:
    """Extract canonical skills, evidence, language and unknown rate from a CV.

    ``taxonomy`` defaults to the cached package config; pass an explicit
    instance to avoid config loading. ``language`` overrides detection and
    must be ``"es"`` or ``"en"``. No disk or network access happens here once
    the taxonomy object exists.
    """
    if not isinstance(text, str):
        raise TypeError("el texto debe ser una cadena")
    if taxonomy is None:
        taxonomy = get_default_taxonomy()
    if not isinstance(taxonomy, Taxonomy):
        raise TypeError("el parámetro taxonomy debe ser una instancia de Taxonomy")
    if language is not None and language not in LANGUAGE_CODES:
        raise ValueError("language debe ser 'es', 'en' o null")
    redaction_spans = _find_redaction_spans(text)
    redacted_text = _redacted_document(text, redaction_spans)
    candidates = _collect_candidates(text, taxonomy, redaction_spans)
    selected = _select_candidates(candidates)
    skills = _dedupe_skill(selected, redacted_text, redaction_spans)
    detected_language = (
        language
        if language is not None
        else _detect_language_from_redacted(redacted_text)
    )
    unknown_rate, candidate_count, unknown_count = _unknown_stats(
        text, selected, redaction_spans
    )
    return ExtractionResult(
        skills=skills,
        language=detected_language,
        taxonomy_version=taxonomy.taxonomy_version,
        unknown_rate=unknown_rate,
        candidate_count=candidate_count,
        unknown_count=unknown_count,
    )
