"""Governance tests: convergence matrix, RF-13 docs inventory and CLI checks.

The convergence check validates the ``RF → command → evidence → status`` matrix
structurally; T-03 does not require the rows to be green yet (that is T-11/T-12).
The docs check reports missing RF-13 documents as ``[NO VERIFICADO]``.
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from ai_extraction import cli, governance  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parents[2]
CONVERGENCE = REPO_ROOT / "specs" / "013-Governed-AI-Extraction" / "convergence.md"


def _matrix(states=None, missing=(), evidence="evidencia", command="comando"):
    states = states or {}
    lines = [
        "# Convergencia",
        "",
        "| RF | Criterio resumido | Comando / prueba | Evidencia | Estado | Notas |",
        "|---|---|---|---|---|---|",
    ]
    for number in range(1, 15):
        rf = f"RF-{number}"
        if rf in missing:
            continue
        state = states.get(rf, "Pendiente")
        lines.append(f"| {rf} | criterio | {command} | {evidence} | {state} | |")
    return "\n".join(lines) + "\n"


def test_convergence_complete_matrix_is_ok(tmp_path):
    path = tmp_path / "convergence.md"
    path.write_text(_matrix(), encoding="utf-8")
    result = governance.check_convergence(path)
    assert result["ok"] is True
    assert result["rows"] == 14
    assert result["missing"] == []
    assert result["invalid"] == []


def test_convergence_missing_row_is_detected(tmp_path):
    path = tmp_path / "convergence.md"
    path.write_text(_matrix(missing=("RF-14",)), encoding="utf-8")
    result = governance.check_convergence(path)
    assert result["ok"] is False
    assert result["missing"] == ["RF-14"]


def test_convergence_invalid_state_is_detected(tmp_path):
    path = tmp_path / "convergence.md"
    path.write_text(_matrix(states={"RF-3": "Done"}), encoding="utf-8")
    result = governance.check_convergence(path)
    assert result["ok"] is False
    assert any(problem.startswith("RF-3:") for problem in result["invalid"])


def test_convergence_missing_evidence_is_detected(tmp_path):
    path = tmp_path / "convergence.md"
    path.write_text(_matrix(evidence="-"), encoding="utf-8")
    result = governance.check_convergence(path)
    assert result["ok"] is False
    assert any("sin evidencia" in problem for problem in result["invalid"])


def test_convergence_missing_command_is_detected(tmp_path):
    path = tmp_path / "convergence.md"
    path.write_text(_matrix(command="-"), encoding="utf-8")
    result = governance.check_convergence(path)
    assert result["ok"] is False
    assert any("sin comando" in problem for problem in result["invalid"])


def test_convergence_require_green(tmp_path):
    pending = tmp_path / "pending.md"
    pending.write_text(_matrix(), encoding="utf-8")
    assert governance.check_convergence(pending, require_green=True)["ok"] is False

    green = tmp_path / "green.md"
    green.write_text(
        _matrix(states={f"RF-{number}": "Verde" for number in range(1, 15)}),
        encoding="utf-8",
    )
    assert governance.check_convergence(green, require_green=True)["ok"] is True


def test_real_convergence_matrix_has_all_rows():
    result = governance.check_convergence(CONVERGENCE)
    assert result["ok"] is True
    assert result["rows"] == 14
    assert result["missing"] == []
    assert result["invalid"] == []
    assert set(result["by_status"]) <= set(governance.ALLOWED_STATES)
    assert sum(result["by_status"].values()) == 14


def test_convergence_cli_exit_codes(tmp_path, capsys):
    complete = tmp_path / "complete.md"
    complete.write_text(_matrix(), encoding="utf-8")
    assert cli.main(["convergence", "--check", str(complete)]) == 0

    incomplete = tmp_path / "incomplete.md"
    incomplete.write_text(_matrix(missing=("RF-7",)), encoding="utf-8")
    assert cli.main(["convergence", "--check", str(incomplete)]) == 1
    capsys.readouterr()


def _write_docs(root, skip=()):
    contents = {
        "docs/ai/governance.md": "# governance\n",
        "docs/databricks-de/roadmap.md": "# roadmap\n",
        "docs/es/ROADMAP.md": "# roadmap\n",
        "docs/costs.md": "# costs\n",
        "docs/RUNBOOK.md": "# runbook\n",
        "AGENTS.md": "# agents\n",
    }
    for relative, text in contents.items():
        if relative in skip:
            continue
        target = root / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")


def test_docs_check_reports_missing_rf13_files_as_not_verified(tmp_path, capsys):
    _write_docs(tmp_path, skip=("docs/ai/governance.md",))
    result = governance.check_docs(tmp_path)
    assert result["ok"] is False
    statuses = {check["path"]: check["status"] for check in result["checks"]}
    assert statuses["docs/ai/governance.md"] == "[NO VERIFICADO]"
    assert statuses["AGENTS.md"] == "ok"
    assert cli.main(["docs", "--check", "--root", str(tmp_path)]) == 1
    capsys.readouterr()


def test_docs_check_passes_with_the_full_inventory(tmp_path, capsys):
    _write_docs(tmp_path)
    result = governance.check_docs(tmp_path)
    assert result["ok"] is True
    assert len(result["checks"]) == len(governance.DOC_PATHS)
    assert cli.main(["docs", "--check", "--root", str(tmp_path)]) == 0
    capsys.readouterr()


def test_docs_check_of_the_repository_lists_every_path():
    result = governance.check_docs()
    assert {check["path"] for check in result["checks"]} == set(governance.DOC_PATHS)
    assert all(check["status"] in ("ok", "[NO VERIFICADO]") for check in result["checks"])


def test_metrics_last_reads_the_snapshot_and_reports_missing_input(
    capsys, monkeypatch, tmp_path
):
    assert cli.main(["metrics", "--last"]) == 0
    captured = capsys.readouterr()
    parsed = json.loads(captured.out)
    assert parsed["run"]["run_id"]
    assert parsed["check"]["ok"] is True
    monkeypatch.setenv("AI_METRICS_LAST", str(tmp_path / "missing.json"))
    assert cli.main(["metrics", "--last"]) == 3
    assert "no hay snapshot" in capsys.readouterr().err.lower()
