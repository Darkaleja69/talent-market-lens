"""Tests for the night wake/suspend support (spec 014; RF-2/RF-3/RF-6).

Offline and side-effect free by design:

* ``Test-NightSuspendDecision`` is pure, so its truth table is exercised by
  dot-sourcing ``night_sleep.ps1`` and feeding synthetic inputs. No machine
  state is involved.
* The supervisor integration tests always run with ``TMLS_DISABLE_SLEEP=1``
  so ``Invoke-NightSuspend`` can only record a simulated decision: pytest
  can never suspend the developer machine, whatever the real wake context
  happens to be.
* Assertions on the supervisor never depend on the machine's actual wake
  state (only on the decision being recorded with valid fields), so the
  suite is deterministic on any machine.

No Azure, SAS, ``config.ps1`` or azcopy is involved.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest

PIPELINE_DIR = Path(__file__).resolve().parents[1]
SUPERVISOR = PIPELINE_DIR / "run_pipeline_supervised.ps1"
NIGHT_SLEEP = PIPELINE_DIR / "night_sleep.ps1"
POWERSHELL = shutil.which("powershell.exe")
RUN_DATE = "2026-10-01"

TRUNCATED_LOG = (
    f"00:00:04  [INFO]  ====  Inicio pipeline scrapers  ({RUN_DATE}) ====\n"
    "00:00:05  [INFO]  Lanzando 4 scrapers en paralelo...\n"
)
NORMAL_LOG = TRUNCATED_LOG + (
    "04:50:00  [INFO]  ====  Fin pipeline. Fallos: 0  Duracion: 100s ====\n"
)


def _require_powershell() -> str:
    if POWERSHELL is None:
        pytest.fail(
            "powershell.exe no esta disponible; no se pueden probar los modulos ps1."
        )
    return POWERSHELL


# --------------------------------------------------------------------------
# Pure decision truth table (night_sleep.ps1)
# --------------------------------------------------------------------------


def _run_decision(
    *,
    suspend_requested: bool,
    woken_by_task: bool,
    idle_seconds: int | None,
) -> dict:
    ps = _require_powershell()
    idle_literal = "ConvertFrom-Json 'null'" if idle_seconds is None else str(idle_seconds)
    command = (
        f". '{NIGHT_SLEEP}'; "
        "$d = Test-NightSuspendDecision "
        f"-SuspendRequested ${'true' if suspend_requested else 'false'} "
        f"-WokenByTask ${'true' if woken_by_task else 'false'} "
        f"-IdleSeconds ({idle_literal}); "
        "$d | ConvertTo-Json -Compress"
    )
    completed = subprocess.run(
        [ps, "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", command],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=120,
    )
    assert completed.returncode == 0, completed.stdout + completed.stderr
    return json.loads(completed.stdout)


def test_decision_manual_run_never_suspends():
    payload = _run_decision(
        suspend_requested=False, woken_by_task=True, idle_seconds=3600
    )
    assert payload["should_suspend"] is False
    assert "no se pidio" in payload["reason"]


def test_decision_awake_machine_idle_suspends():
    payload = _run_decision(
        suspend_requested=True, woken_by_task=False, idle_seconds=3600
    )
    assert payload["should_suspend"] is True
    assert "ya despierta" in payload["reason"]


def test_decision_awake_machine_recent_activity_blocks_suspend():
    payload = _run_decision(
        suspend_requested=True, woken_by_task=False, idle_seconds=60
    )
    assert payload["should_suspend"] is False
    assert "actividad" in payload["reason"]


def test_decision_awake_machine_idle_unknown_stays_awake():
    payload = _run_decision(
        suspend_requested=True, woken_by_task=False, idle_seconds=None
    )
    assert payload["should_suspend"] is False
    assert "desconocida" in payload["reason"]


def test_decision_recent_user_activity_blocks_suspend():
    payload = _run_decision(
        suspend_requested=True, woken_by_task=True, idle_seconds=60
    )
    assert payload["should_suspend"] is False
    assert "actividad" in payload["reason"]


def test_decision_zero_idle_blocks_suspend():
    payload = _run_decision(
        suspend_requested=True, woken_by_task=True, idle_seconds=0
    )
    assert payload["should_suspend"] is False


def test_decision_woken_idle_machine_suspends():
    payload = _run_decision(
        suspend_requested=True, woken_by_task=True, idle_seconds=3600
    )
    assert payload["should_suspend"] is True
    assert "despertado por la tarea" in payload["reason"]


def test_decision_idle_unknown_still_suspends():
    # GetLastInputInfo unavailable ($null): gate 2 already proves the user
    # was not there when the task woke the machine, so the suspend proceeds.
    payload = _run_decision(
        suspend_requested=True, woken_by_task=True, idle_seconds=None
    )
    assert payload["should_suspend"] is True


# --------------------------------------------------------------------------
# Suspend call outcome (night_sleep.ps1 Invoke-NightSuspend; both states are
# injected so no test can ever touch the machine's real power state)
# --------------------------------------------------------------------------


def _run_invoke_suspend(suspend_call: str) -> dict:
    ps = _require_powershell()
    command = (
        f". '{NIGHT_SLEEP}'; "
        f"$r = Invoke-NightSuspend -Logger {{ param($m) }} -SuspendCall {{ {suspend_call} }}; "
        "$r | ConvertTo-Json -Compress"
    )
    env = dict(os.environ)
    env.pop("TMLS_DISABLE_SLEEP", None)
    completed = subprocess.run(
        [ps, "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", command],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=120,
        env=env,
    )
    assert completed.returncode == 0, completed.stdout + completed.stderr
    return json.loads(completed.stdout)


def test_set_suspend_state_interop_uses_win32_boolean():
    # SetSuspendState returns a BOOLEAN (TRUE/nonzero = success). Reading it
    # as a uint inverted the meaning of 1 and recorded a real suspend as a
    # failure (T-09).
    ps = _require_powershell()
    command = (
        f". '{NIGHT_SLEEP}'; Ensure-NightNativeType; "
        "[NightSleep.Native].GetMethod('SetSuspendState').ReturnType.FullName"
    )
    completed = subprocess.run(
        [ps, "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", command],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=120,
    )
    assert completed.returncode == 0, completed.stdout + completed.stderr
    assert completed.stdout.strip() == "System.Boolean"


def test_suspend_true_result_is_recorded_as_suspended():
    payload = _run_invoke_suspend("$true")
    assert payload["suspended"] is True
    assert payload["simulated"] is False
    assert payload["error"] is None


def test_suspend_false_result_is_recorded_as_failure():
    payload = _run_invoke_suspend("$false")
    assert payload["suspended"] is False
    assert payload["simulated"] is False
    assert "SetSuspendState" in payload["error"]


# --------------------------------------------------------------------------
# Supervisor integration (run_pipeline_supervised.ps1 -SuspendWhenDone)
# --------------------------------------------------------------------------


def _write_fake_recovery(tmp_path: Path, marker: Path) -> Path:
    path = tmp_path / "fake_recovery.ps1"
    path.write_text(
        "param([string]$Date)\n"
        f"[System.IO.File]::WriteAllText('{marker}', $Date)\n"
        "exit 0\n",
        encoding="utf-8",
    )
    return path


def _write_log_child(
    tmp_path: Path, log_dir: Path, log_text: str, exit_code: int
) -> Path:
    log_path = log_dir / f"upload-{RUN_DATE}.log"
    body = "\n".join(
        [
            "$ErrorActionPreference = 'Continue'",
            "Write-Output 'salida del hijo'",
            f"New-Item -ItemType Directory -Force -Path '{log_dir}' | Out-Null",
            f"[System.IO.File]::WriteAllText('{log_path}', '{log_text}')",
            f"exit {exit_code}",
            "",
        ]
    )
    child = tmp_path / "fake_pipeline.ps1"
    child.write_text(body, encoding="utf-8")
    return child


def _run_supervisor(
    tmp_path: Path,
    child: Path,
    log_dir: Path,
    *,
    suspend_when_done: bool,
):
    """Run the supervisor with the night flag under the simulated-sleep env.

    ``TMLS_DISABLE_SLEEP=1`` makes ``Invoke-NightSuspend`` a recorded no-op,
    so these tests are safe on any machine.
    """
    state_dir = tmp_path / "state"
    recovery = _write_fake_recovery(tmp_path, tmp_path / "recovery_called.txt")
    args = [
        _require_powershell(),
        "-NoProfile",
        "-ExecutionPolicy",
        "Bypass",
        "-File",
        str(SUPERVISOR),
        "-RunDate",
        RUN_DATE,
        "-PipelineScript",
        str(child),
        "-LogDir",
        str(log_dir),
        "-StateDir",
        str(state_dir),
        "-ProjectsRoot",
        str(tmp_path / "projects"),
        "-RecoveryScript",
        str(recovery),
        "-WaitHours",
        "0",
    ]
    if suspend_when_done:
        args.append("-SuspendWhenDone")
    env = dict(os.environ)
    env["TMLS_DISABLE_SLEEP"] = "1"
    completed = subprocess.run(
        args,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=600,
        env=env,
    )
    return completed, state_dir


def _read_suspend_evidence(log_dir: Path) -> dict:
    path = log_dir / f"suspend-{RUN_DATE}.json"
    assert path.is_file(), f"no se escribio la evidencia de suspension {path}"
    assert not path.read_bytes().startswith(b"\xef\xbb\xbf"), "evidencia con BOM"
    return json.loads(path.read_text(encoding="utf-8"))


def test_manual_run_writes_no_suspend_evidence(tmp_path):
    # Without -SuspendWhenDone nothing is evaluated or recorded (RF-2 gate 1).
    log_dir = tmp_path / "logs"
    child = _write_log_child(tmp_path, log_dir, NORMAL_LOG, exit_code=0)

    completed, _ = _run_supervisor(
        tmp_path, child, log_dir, suspend_when_done=False
    )

    assert completed.returncode == 0, completed.stdout + completed.stderr
    assert not (log_dir / f"suspend-{RUN_DATE}.json").exists()
    assert "Run nocturno" not in completed.stdout


def test_scheduled_flag_records_suspend_evidence(tmp_path):
    # The decision is recorded with its inputs whatever the machine state is;
    # with the sleep simulated, nothing was really suspended.
    log_dir = tmp_path / "logs"
    child = _write_log_child(tmp_path, log_dir, NORMAL_LOG, exit_code=0)

    completed, _ = _run_supervisor(
        tmp_path, child, log_dir, suspend_when_done=True
    )

    assert completed.returncode == 0, completed.stdout + completed.stderr
    assert "Run nocturno" in completed.stdout
    assert "Decision de suspension" in completed.stdout
    payload = _read_suspend_evidence(log_dir)
    assert payload["run_date"] == RUN_DATE
    assert payload["suspend_requested"] is True
    assert isinstance(payload["woken_by_task"], bool)
    assert isinstance(payload["should_suspend"], bool)
    assert payload["wake_note"]
    assert payload["reason"]
    # TMLS_DISABLE_SLEEP=1: the machine was never suspended. When the gates
    # decided to suspend, the action must have been the simulated no-op.
    assert payload["suspended"] is False
    if payload["should_suspend"]:
        assert payload["simulated"] is True
    assert payload["exit_code"] == 0
    # The night run must not fabricate an anomaly: no abort evidence.
    assert not (tmp_path / "state" / f"{RUN_DATE}.abort.json").exists()


def test_scheduled_flag_keeps_child_exit_code(tmp_path):
    # A failed child exit code propagates untouched through the night gate.
    log_dir = tmp_path / "logs"
    child = _write_log_child(tmp_path, log_dir, NORMAL_LOG, exit_code=3)

    completed, _ = _run_supervisor(
        tmp_path, child, log_dir, suspend_when_done=True
    )

    assert completed.returncode == 3, completed.stdout + completed.stderr
    payload = _read_suspend_evidence(log_dir)
    assert payload["exit_code"] == 3


def test_scheduled_flag_covers_preflight_failure(tmp_path):
    # The machine was woken for nothing: the decision is still recorded and
    # the pre-flight exit code (2) reaches the task scheduler.
    log_dir = tmp_path / "logs"
    missing = tmp_path / "no_existe.ps1"

    completed, _ = _run_supervisor(
        tmp_path, missing, log_dir, suspend_when_done=True
    )

    assert completed.returncode == 2, completed.stdout + completed.stderr
    assert "no existe" in completed.stdout
    payload = _read_suspend_evidence(log_dir)
    assert payload["exit_code"] == 2
