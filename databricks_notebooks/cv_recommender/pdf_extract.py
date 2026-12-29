"""In-memory PDF text extraction for the local CV recommender CLI (spec 017, T-10).

The only non-standard dependency of the recommender is ``pypdf`` (approved
explicitly for v1 PDF text extraction). It is imported lazily inside
``extract_pdf_text`` so importing this module (or the package/notebook) never
requires ``pypdf`` and text-only paths keep working without it. Input bytes are
processed only in memory (no disk writes, no network) and error messages never
echo PDF content. v1 limits are documented here: no OCR for scanned/image-only
PDFs, encrypted PDFs are rejected, up to 5 MiB and 50 pages; repeated page
furniture (headers/footers/page numbers) is stripped and hyphenated line breaks
at end of line are joined back so extracted text matches the original words.
"""
from __future__ import annotations

import io
import re
from collections import Counter

PDF_MAX_BYTES = 5 * 1024 * 1024
PDF_MAX_PAGES = 50
_HEADER_FOOTER_ZONE_LINES = 2
_PAGE_NUMBER_RE = re.compile(
    r"^(?:(?:p[aá]g(?:ina)?|page)\.?\s*)?\d+(?:\s*(?:/|de|of)\s*\d+)?$",
    re.IGNORECASE,
)
_HYPHEN_BREAK_RE = re.compile(
    r"(?<=[^\W\d_])[-\u2010\u2011][ \t]*\n[ \t]*(?=[^\W\d_])"
)


class PdfExtractError(ValueError):
    """Readable PDF extraction error (user-facing message in Spanish)."""


def looks_like_pdf(data: bytes) -> bool:
    """Return True when the bytes start with a PDF header (optional BOM/whitespace)."""
    if not isinstance(data, (bytes, bytearray)):
        return False
    raw = bytes(data[:1024])
    if raw.startswith(b"\xef\xbb\xbf"):
        raw = raw[3:]
    return raw.lstrip(b" \t\r\n").startswith(b"%PDF-")


def _load_reader(data: bytes):
    try:
        from pypdf import PdfReader
    except ImportError:
        raise PdfExtractError(
            "falta la dependencia pypdf para leer PDF (instala requirements.txt)"
        ) from None
    try:
        return PdfReader(io.BytesIO(data))
    except Exception:
        raise PdfExtractError("no se pudo leer el PDF") from None


def _clean_lines(raw: str) -> list[str]:
    normalized = (
        raw.replace("\r\n", "\n").replace("\r", "\n").replace("\u00ad", "")
    )
    lines: list[str] = []
    for line in normalized.split("\n"):
        cleaned = " ".join(line.split())
        if cleaned:
            lines.append(cleaned)
    return lines


def _zone_indices(lines: list[str]) -> set[int]:
    zone = _HEADER_FOOTER_ZONE_LINES
    indices = set(range(min(zone, len(lines))))
    indices.update(range(max(0, len(lines) - zone), len(lines)))
    return indices


def _strip_page_furniture(pages_lines: list[list[str]]) -> list[list[str]]:
    zones = [_zone_indices(lines) for lines in pages_lines]
    counts: Counter[str] = Counter()
    for lines, indices in zip(pages_lines, zones):
        keys = {" ".join(lines[index].lower().split()) for index in indices}
        counts.update(keys)
    repeated = {key for key, count in counts.items() if count >= 2}
    strip_page_numbers = len(pages_lines) > 1
    kept_pages: list[list[str]] = []
    for lines, indices in zip(pages_lines, zones):
        kept: list[str] = []
        for index, line in enumerate(lines):
            if index in indices:
                key = " ".join(line.lower().split())
                if key in repeated or (
                    strip_page_numbers and _PAGE_NUMBER_RE.match(line)
                ):
                    continue
            kept.append(line)
        kept_pages.append(kept)
    return kept_pages


def extract_pdf_text(data: bytes) -> str:
    """Extract cleaned plain text from PDF bytes in memory.

    Raises ``PdfExtractError`` with a Spanish message for invalid, encrypted,
    oversized or text-less PDFs (scanned/OCR PDFs are out of v1).
    """
    if not isinstance(data, (bytes, bytearray)):
        raise TypeError("los datos del PDF deben ser bytes")
    raw = bytes(data)
    if not raw:
        raise PdfExtractError("el PDF está vacío")
    if len(raw) > PDF_MAX_BYTES:
        raise PdfExtractError(
            f"el PDF supera el límite de {PDF_MAX_BYTES // (1024 * 1024)} MiB"
        )
    if not looks_like_pdf(raw):
        raise PdfExtractError("el fichero no es un PDF válido")
    reader = _load_reader(raw)
    if getattr(reader, "is_encrypted", False):
        raise PdfExtractError(
            "los PDF cifrados o protegidos con contraseña no están soportados"
        )
    try:
        page_count = len(reader.pages)
    except Exception:
        raise PdfExtractError("no se pudo leer el PDF") from None
    if page_count <= 0:
        raise PdfExtractError("el PDF no contiene páginas")
    if page_count > PDF_MAX_PAGES:
        raise PdfExtractError(
            f"el PDF supera el límite de {PDF_MAX_PAGES} páginas"
        )
    pages_lines: list[list[str]] = []
    for page in reader.pages:
        try:
            extracted = page.extract_text() or ""
        except Exception:
            raise PdfExtractError("no se pudo extraer el texto del PDF") from None
        pages_lines.append(_clean_lines(extracted))
    pages_lines = _strip_page_furniture(pages_lines)
    text = "\n".join(line for lines in pages_lines for line in lines)
    text = _HYPHEN_BREAK_RE.sub("", text).strip()
    if not text:
        raise PdfExtractError(
            "el PDF no contiene texto extraíble; los PDF escaneados (OCR) "
            "no están soportados en v1"
        )
    return text
