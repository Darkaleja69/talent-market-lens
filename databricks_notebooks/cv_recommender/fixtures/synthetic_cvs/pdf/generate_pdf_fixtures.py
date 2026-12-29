"""Deterministic generator for the synthetic CV PDF fixtures (spec 017, T-10).

Standard library only; writes the versioned ``cv-*.pdf`` fixtures next to this
script from the PII-free ``fixtures/synthetic_cvs/cv-*.txt`` files, covering
single column, two columns, sidebar/timeline, tables, repeated header/footer
across pages, bullets, wrapped/hyphenated lines, ES/EN accents and multi-page
layouts. Re-running it from the repository root must produce identical bytes:

    python databricks_notebooks/cv_recommender/fixtures/synthetic_cvs/pdf/generate_pdf_fixtures.py
"""
from __future__ import annotations

from pathlib import Path

PDF_DIR = Path(__file__).resolve().parent
BANK_DIR = PDF_DIR.parent
PAGE_WIDTH = 595
PAGE_HEIGHT = 842


class _Page:
    def __init__(self) -> None:
        self.ops: list[tuple] = []

    def text(self, x: float, y: float, value: str, size: int = 11) -> None:
        if value:
            self.ops.append(("text", x, y, value, size))

    def line(self, x1: float, y1: float, x2: float, y2: float, width: float = 0.5) -> None:
        self.ops.append(("line", x1, y1, x2, y2, width))

    def rect(self, x: float, y: float, width: float, height: float, *, fill: float | None = None, stroke: float | None = None) -> None:
        self.ops.append(("rect", x, y, width, height, fill, stroke))


def _pdf_string(value: str) -> bytes:
    raw = value.encode("cp1252")
    out = bytearray(b"(")
    for byte in raw:
        if byte in (0x28, 0x29, 0x5C):
            out += b"\\" + bytes([byte])
        elif byte < 32 or byte > 126:
            out += f"\\{byte:03o}".encode("ascii")
        else:
            out.append(byte)
    out += b")"
    return bytes(out)


def _content_bytes(page: _Page) -> bytes:
    content = bytearray()
    for op in page.ops:
        kind = op[0]
        if kind == "text":
            _, x, y, value, size = op
            content += f"BT /F1 {size} Tf 1 0 0 1 {x:g} {y:g} Tm ".encode("ascii")
            content += _pdf_string(value) + b" Tj ET\n"
        elif kind == "line":
            _, x1, y1, x2, y2, width = op
            content += f"{width:g} w {x1:g} {y1:g} m {x2:g} {y2:g} l S\n".encode("ascii")
        else:
            _, x, y, width, height, fill, stroke = op
            if fill is not None:
                content += f"{fill:g} g {x:g} {y:g} {width:g} {height:g} re f 0 g\n".encode("ascii")
            if stroke is not None:
                content += f"{stroke:g} w {x:g} {y:g} {width:g} {height:g} re S\n".encode("ascii")
    return bytes(content)


def build_pdf(pages: list[_Page]) -> bytes:
    objects: list[bytes] = []

    def add(obj: bytes) -> int:
        objects.append(obj)
        return len(objects)

    font_ref = add(
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>"
    )
    pages_ref = add(b"")
    page_refs: list[int] = []
    for page in pages:
        content = _content_bytes(page)
        content_ref = add(
            b"<< /Length "
            + str(len(content)).encode("ascii")
            + b" >>\nstream\n"
            + content
            + b"endstream"
        )
        page_ref = add(
            b"<< /Type /Page /Parent "
            + str(pages_ref).encode("ascii")
            + b" 0 R /MediaBox [0 0 "
            + f"{PAGE_WIDTH} {PAGE_HEIGHT}".encode("ascii")
            + b"] /Resources << /Font << /F1 "
            + str(font_ref).encode("ascii")
            + b" 0 R >> >> /Contents "
            + str(content_ref).encode("ascii")
            + b" 0 R >>"
        )
        page_refs.append(page_ref)
    objects[pages_ref - 1] = (
        b"<< /Type /Pages /Kids ["
        + b" ".join(f"{ref} 0 R".encode("ascii") for ref in page_refs)
        + b"] /Count "
        + str(len(page_refs)).encode("ascii")
        + b" >>"
    )
    catalog_ref = add(
        b"<< /Type /Catalog /Pages " + str(pages_ref).encode("ascii") + b" 0 R >>"
    )
    out = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets = [0]
    for index, obj in enumerate(objects, start=1):
        offsets.append(len(out))
        out += f"{index} 0 obj\n".encode("ascii") + obj + b"\nendobj\n"
    xref_offset = len(out)
    out += f"xref\n0 {len(objects) + 1}\n".encode("ascii")
    out += b"0000000000 65535 f \n"
    for offset in offsets[1:]:
        out += f"{offset:010d} 00000 n \n".encode("ascii")
    out += (
        b"trailer\n<< /Size "
        + str(len(objects) + 1).encode("ascii")
        + b" /Root "
        + str(catalog_ref).encode("ascii")
        + b" 0 R >>\nstartxref\n"
        + str(xref_offset).encode("ascii")
        + b"\n%%EOF\n"
    )
    return bytes(out)


def _read_lines(name: str) -> list[str]:
    text = (BANK_DIR / name).read_text(encoding="utf-8")
    return [line.strip() for line in text.splitlines() if line.strip()]


def _bullets(text: str) -> str:
    return "• " + text[2:] if text.startswith("- ") else text


def _wrap_words(text: str, width: int) -> list[str]:
    words = text.split()
    if not words:
        return []
    lines: list[str] = []
    current = words[0]
    for word in words[1:]:
        candidate = current + " " + word
        if len(candidate) <= width:
            current = candidate
        else:
            lines.append(current)
            current = word
    lines.append(current)
    return lines


def _wrap_hyphenated(text: str, width: int) -> list[str]:
    words = text.split()
    if not words:
        return []
    lines: list[str] = []
    current = ""
    for word in words:
        if not current:
            rest = word
            while len(rest) > width:
                cut = max(3, width - 1)
                lines.append(rest[:cut] + "-")
                rest = rest[cut:]
            current = rest
            continue
        candidate = current + " " + word
        if len(candidate) <= width:
            current = candidate
            continue
        remaining = width - len(current) - 1
        if len(word) > remaining + 3 and remaining >= 5 and len(word) > 6:
            cut = remaining - 1
            lines.append(current + " " + word[:cut] + "-")
            rest = word[cut:]
        else:
            lines.append(current)
            rest = word
        while len(rest) > width:
            cut = max(3, width - 1)
            lines.append(rest[:cut] + "-")
            rest = rest[cut:]
        current = rest
    if current:
        lines.append(current)
    return lines


def _layout_single_column(
    source_lines: list[str], *, header: str | None = None
) -> list[_Page]:
    page = _Page()
    pages: list[_Page] = []
    y = 785.0
    if header:
        page.text(50, y, header, 13)
        y -= 28
    for line in source_lines:
        bullet = line.startswith("- ")
        text = _bullets(line)
        chunks = _wrap_words(text, 82)
        for index, chunk in enumerate(chunks):
            if y < 60:
                pages.append(page)
                page = _Page()
                y = 785.0
            x = 62 if bullet and index > 0 else 50
            page.text(x, y, chunk)
            y -= 17
        y -= 6
    pages.append(page)
    return pages


def _layout_two_columns(source_lines: list[str]) -> list[_Page]:
    middle = (len(source_lines) + 1) // 2
    columns = [source_lines[:middle], source_lines[middle:]]
    page = _Page()
    page.line(297, 60, 297, 790)
    for column_index, lines in enumerate(columns):
        x = 40 if column_index == 0 else 312
        y = 780.0
        for line in lines:
            for chunk in _wrap_words(_bullets(line), 40):
                page.text(x, y, chunk)
                y -= 15
            y -= 6
    return [page]


def _layout_sidebar_timeline(source_lines: list[str]) -> list[_Page]:
    bullets = [line for line in source_lines if line.startswith("- ")]
    main_lines = [line for line in source_lines if not line.startswith("- ")]
    page = _Page()
    page.rect(20, 55, 150, 740, fill=0.92)
    page.line(170, 55, 170, 795)
    page.line(190, 80, 190, 760)
    page.text(30, 780, "Experience", 12)
    y = 750.0
    for index, bullet in enumerate(bullets):
        page.text(30, y, f"2024-{max(2021, 2024 - index)}", 9)
        y -= 13
        for chunk in _wrap_words(_bullets(bullet), 21):
            page.text(30, y, chunk)
            y -= 13
        y -= 8
    y = 780.0
    for line in main_lines:
        for chunk in _wrap_words(line, 58):
            page.text(205, y, chunk)
            y -= 16
        y -= 7
    return [page]


def _sections(source_lines: list[str]) -> list[tuple[str, list[str]]]:
    sections: list[tuple[str, list[str]]] = []
    for line in source_lines:
        is_heading = (
            not line.startswith("- ")
            and not line.endswith(".")
            and len(line.split()) <= 3
        )
        if is_heading:
            sections.append((line, []))
        elif not sections:
            sections.append(("Perfil", []))
            sections[-1][1].append(line)
        else:
            sections[-1][1].append(line)
    return sections


def _layout_table(source_lines: list[str]) -> list[_Page]:
    page = _Page()
    left = 40.0
    col1 = 135.0
    col2 = 380.0
    y = 790.0
    row_height = 24.0
    page.rect(left, y - row_height, col1, row_height, stroke=0.6)
    page.rect(left + col1, y - row_height, col2, row_height, stroke=0.6)
    page.text(left + 6, y - 16, "section", 10)
    page.text(left + col1 + 6, y - 16, "content", 10)
    y -= row_height
    for heading, lines in _sections(source_lines):
        content_lines: list[str] = []
        for line in lines:
            content_lines.extend(_wrap_words(_bullets(line), 58))
        if not content_lines:
            content_lines = [""]
        height = max(row_height, 15.0 * len(content_lines) + 10.0)
        page.rect(left, y - height, col1, height, stroke=0.6)
        page.rect(left + col1, y - height, col2, height, stroke=0.6)
        page.text(left + 6, y - 16, heading, 10)
        text_y = y - 16
        for content in content_lines:
            page.text(left + col1 + 6, text_y, content)
            text_y -= 15
        y -= height
    return [page]


def _layout_multipage(source_lines: list[str]) -> list[_Page]:
    middle = (len(source_lines) + 1) // 2
    halves = [source_lines[:middle], source_lines[middle:]]
    pages: list[_Page] = []
    total = len(halves)
    for page_number, lines in enumerate(halves, start=1):
        page = _Page()
        page.text(50, 810, "Currículum sintético de prueba", 12)
        y = 765.0
        for line in lines:
            for chunk in _wrap_words(_bullets(line), 80):
                page.text(50, y, chunk)
                y -= 17
            y -= 5
        page.text(50, 35, "Documento sintético sin datos personales", 9)
        page.text(50, 18, f"Página {page_number} de {total}", 9)
        pages.append(page)
    return pages


def _layout_hyphenated(source_lines: list[str]) -> list[_Page]:
    page = _Page()
    pages: list[_Page] = []
    y = 785.0
    for line in source_lines:
        for chunk in _wrap_hyphenated(_bullets(line), 17):
            if y < 60:
                pages.append(page)
                page = _Page()
                y = 785.0
            page.text(50, y, chunk)
            y -= 16
        y -= 5
    pages.append(page)
    return pages


FIXTURES = {
    "cv-ae-en-single-column.pdf": lambda: _layout_single_column(
        _read_lines("cv-ae-en.txt"), header="Résumé — synthetic profile"
    ),
    "cv-ml-es-two-columns.pdf": lambda: _layout_two_columns(
        _read_lines("cv-ml-es.txt")
    ),
    "cv-de-en-sidebar-timeline.pdf": lambda: _layout_sidebar_timeline(
        _read_lines("cv-de-en.txt")
    ),
    "cv-ds-ch-table.pdf": lambda: _layout_table(_read_lines("cv-ds-ch.txt")),
    "cv-da-es-multipage-header-footer.pdf": lambda: _layout_multipage(
        _read_lines("cv-da-es.txt")
    ),
    "cv-de-es-hyphenation.pdf": lambda: _layout_hyphenated(
        _read_lines("cv-de-es.txt")
    ),
    "cv-no-signal-en-single-column.pdf": lambda: _layout_single_column(
        _read_lines("cv-no-signal-en.txt")
    ),
}


def main() -> None:
    for filename, build_pages in FIXTURES.items():
        data = build_pdf(build_pages())
        (PDF_DIR / filename).write_bytes(data)
        print(f"{filename}: {len(data)} bytes")


if __name__ == "__main__":
    main()
