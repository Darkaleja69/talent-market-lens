r"""Generate the local spot-check viewer for T-02 silver labels.

Reads a local labels JSONL (with descriptions) and writes one self-contained
HTML page with a deterministic stratified sample of the ``dev`` split. The HTML
stays in the local data directory: it contains job descriptions and must never
be committed. No network, no model and no credentials are used.

Usage:
    python specs/013-Governed-AI-Extraction/evidence/make_spotcheck.py \
        --sample 12 --output C:\Users\aleja\Documents\talent-market-lens-013-local-data\t02-spotcheck.html
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO_ROOT / "databricks_notebooks"))

from ai_extraction import spotcheck  # noqa: E402

DEFAULT_LABELS = Path(
    r"C:\Users\aleja\Documents\talent-market-lens-013-local-data\t02-labels-dev.jsonl"
)
DEFAULT_OUTPUT = Path(
    r"C:\Users\aleja\Documents\talent-market-lens-013-local-data\t02-spotcheck.html"
)
DEFAULT_GOLDSET = Path(
    r"C:\Users\aleja\Documents\talent-market-lens-013-local-data\goldset_local.jsonl"
)


def _read_jsonl(path):
    rows = []
    with Path(path).open("r", encoding="utf-8-sig") as handle:
        for number, line in enumerate(handle, start=1):
            line = line.strip()
            if not line:
                continue
            try:
                row = json.loads(line)
            except ValueError as exc:
                raise ValueError(f"línea {number} no es JSON válido: {exc}") from exc
            if not isinstance(row, dict) or not row.get("sample_id"):
                raise ValueError(f"línea {number} no tiene sample_id")
            rows.append(row)
    return rows


def _company_map(path):
    """Optional company names by sample_id; descriptions are never kept."""
    companies = {}
    target = Path(path)
    if not target.is_file():
        return companies
    with target.open("r", encoding="utf-8-sig") as handle:
        for line in handle:
            line = line.strip()
            if not line:
                continue
            try:
                row = json.loads(line)
            except ValueError:
                continue
            if isinstance(row, dict) and row.get("sample_id"):
                companies[str(row["sample_id"])] = row.get("company_name")
    return companies


def _is_inside_repo(path):
    try:
        Path(path).resolve().relative_to(REPO_ROOT.resolve())
        return True
    except ValueError:
        return False


def build_parser():
    parser = argparse.ArgumentParser(
        description="Visor local de spot-check para las etiquetas silver T-02."
    )
    parser.add_argument("--labels", default=str(DEFAULT_LABELS), help="JSONL local de etiquetas")
    parser.add_argument("--output", default=str(DEFAULT_OUTPUT), help="HTML de salida (fuera del repo)")
    parser.add_argument("--sample", type=int, default=spotcheck.DEFAULT_SAMPLE)
    parser.add_argument("--seed", type=int, default=spotcheck.DEFAULT_SEED)
    parser.add_argument(
        "--goldset",
        default=str(DEFAULT_GOLDSET),
        help="gold set local opcional para recuperar company_name por sample_id",
    )
    return parser


def main(argv=None):
    args = build_parser().parse_args(argv)
    if args.sample < 0:
        print("--sample debe ser >= 0", file=sys.stderr)
        return 2
    output = Path(args.output)
    if _is_inside_repo(output):
        print(
            "El HTML contiene descripciones y no puede escribirse dentro del "
            f"repositorio: {output}",
            file=sys.stderr,
        )
        return 2
    try:
        rows = _read_jsonl(args.labels)
    except (OSError, ValueError) as exc:
        print(f"No se pudo leer el JSONL de etiquetas: {exc}", file=sys.stderr)
        return 2

    result = spotcheck.select_spotcheck(
        rows, sample_size=args.sample, seed=args.seed
    )
    companies = _company_map(args.goldset)
    selected = result["selected"]
    for row in selected:
        row["company_name"] = (
            row.get("company_name")
            or companies.get(str(row.get("sample_id")))
            or "—"
        )

    html = spotcheck.render_html(
        selected,
        notes=result["notes"],
        seed=args.seed,
        sample_size=args.sample,
    )
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(html, encoding="utf-8")

    print(
        f"Leídas {len(rows)} etiquetas; población dev {result['population']}; "
        f"seleccionadas {len(selected)} de {args.sample} (semilla {args.seed})."
    )
    for note in result["notes"]:
        print(f"  - {note}")
    sample_ids = [str(row.get("sample_id")) for row in selected]
    print("  sample_id: " + (", ".join(sample_ids) if sample_ids else "(ninguna)"))
    print(f"HTML: {output} ({output.stat().st_size} bytes)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
