# =============================================================================
#  night_sleep.ps1
#  Wake/suspend support for the night scheduled run (spec 014).
#
#  The scheduled task wakes the suspended laptop at 23:00, the supervisor
#  runs the pipeline, and the machine goes back to sleep when the run ends.
#  This module keeps every decision rule pure (Test-NightSuspendDecision)
#  and the machine-touching parts thin:
#    Get-NightWakeContext  - reads the last Kernel-Power sleep(42)/resume(107)
#                           events to tell a task-woken machine from one that
#                           was already awake (log/impure).
#    Get-UserIdleSeconds  - seconds since the last physical input via
#                           GetLastInputInfo, or $null when unavailable
#                           (log/impure, best-effort).
#    Test-NightSuspendDecision - the three-gate rule (pure, offline-testable):
#                           the night flag, the wake context and the user
#                           idle time decide whether to suspend.
#    Wait-NightNetwork    - bounded wait for connectivity after a wake so the
#                           child pipeline does not start on a dead Wi-Fi.
#    Invoke-NightSuspend  - the S3 suspend itself. TMLS_DISABLE_SLEEP=1 turns
#                           it into a no-op with evidence (tests, dry runs).
#
#  Every suspend failure is reported and never blocks the supervisor exit
#  (RF-6): the exit code of the run is always the pipeline's own.
#
#  Offline: dot-sourcing this module never sleeps the machine; only an
#  explicit Invoke-NightSuspend call does (and it honours TMLS_DISABLE_SLEEP).
# =============================================================================
Set-StrictMode -Version Latest

# --- Native interop (stdlib only; compiled once per process) ------------------
function Ensure-NightNativeType {
    if ("NightSleep.Native" -as [type]) { return }
    Add-Type -TypeDefinition @"
using System;
using System.Runtime.InteropServices;
namespace NightSleep {
    public static class Native {
        [StructLayout(LayoutKind.Sequential)]
        public struct LASTINPUTINFO { public uint cbSize; public uint dwTime; }
        [DllImport("user32.dll", SetLastError = true)]
        public static extern bool GetLastInputInfo(ref LASTINPUTINFO plii);
        [DllImport("kernel32.dll", SetLastError = true)]
        public static extern uint GetTickCount();
        [DllImport("powrprof.dll", SetLastError = true)]
        [return: MarshalAs(UnmanagedType.Bool)]
        public static extern bool SetSuspendState(bool hibernate, bool forceCritical, bool disableWakeEvent);
    }
}
"@
}

# =============================================================================
#  Get-NightWakeContext
#  Was the machine suspended right before this supervisor started? Only a
#  recent resume (Kernel-Power 107) newer than the latest sleep entry (42)
#  counts as "woken by the scheduled task". Anything else (machine already
#  awake, no events readable, resume too old) is treated as a normal awake
#  run so the machine is never suspended under a working user.
#
#  Returns @{ woken_by_task; last_event_id; last_resume_at; note } (note in
#  Spanish: it reaches the user-facing log/evidence).
# =============================================================================
function Get-NightWakeContext {
    param(
        [datetime]$Now = (Get-Date),
        [int]$ResumeWindowMinutes = 10
    )
    $context = @{
        woken_by_task   = $false
        last_event_id   = $null
        last_resume_at  = $null
        note            = ""
    }
    $events = @()
    try {
        $events = @(Get-WinEvent -FilterHashtable @{
            LogName = "System"
            ProviderName = "Microsoft-Windows-Kernel-Power"
            Id = @(42, 107)
        } -MaxEvents 20 -ErrorAction Stop)
    } catch {
        $context.note = "sin eventos de energia legibles: $($_.Exception.Message)"
        return $context
    }
    if ($events.Count -eq 0) {
        $context.note = "sin eventos de energia recientes; se asume maquina despierta"
        return $context
    }
    # Get-WinEvent returns newest first.
    $latest = $events[0]
    $context.last_event_id = [int]$latest.Id
    if ($latest.Id -ne 107) {
        $context.note = "el ultimo evento de energia no es una reanudacion (id $($latest.Id)); maquina despierta"
        return $context
    }
    $context.last_resume_at = $latest.TimeCreated
    $span = $Now - $latest.TimeCreated
    if ($span.TotalMinutes -lt 0) {
        $context.note = "reanudacion con reloj anomalo (futura); se asume maquina despierta"
        return $context
    }
    if ($span.TotalMinutes -gt $ResumeWindowMinutes) {
        $context.note = ("reanudacion hace {0:N0} min, mas del limite de {1} min; maquina despierta" -f `
            [math]::Round($span.TotalMinutes), $ResumeWindowMinutes)
        return $context
    }
    $context.woken_by_task = $true
    $context.note = ("maquina despertada por la tarea (reanudacion hace {0:N0} min)" -f `
        [math]::Round($span.TotalMinutes))
    return $context
}

# =============================================================================
#  Get-UserIdleSeconds
#  Seconds since the last physical user input (mouse/keyboard) in the
#  interactive session, or $null when the value cannot be read. Best-effort
#  by design: callers treat $null as "idle unknown" and proceed.
# =============================================================================
function Get-UserIdleSeconds {
    try {
        Ensure-NightNativeType
        $info = New-Object NightSleep.Native+LASTINPUTINFO
        $info.cbSize = [System.Runtime.InteropServices.Marshal]::SizeOf($info)
        if (-not [NightSleep.Native]::GetLastInputInfo([ref]$info)) { return $null }
        $idleMs = ([NightSleep.Native]::GetTickCount() - $info.dwTime)
        if ($idleMs -lt 0) { $idleMs = 0 }
        return [int][math]::Floor($idleMs / 1000.0)
    } catch {
        return $null
    }
}

# =============================================================================
#  Test-NightSuspendDecision  (pure; offline-testable)
#  Gates of RF-2, evaluated in order:
#    1. SuspendRequested - only the scheduled task passes -SuspendWhenDone;
#       a manual run must never sleep the machine.
#    2. IdleSeconds      - no physical input within the threshold. A machine
#       already awake before the run is also suspended when the user has
#       been idle long enough; only recent activity blocks it.
#    3. Unknown idle     - when GetLastInputInfo is unavailable ($null) the
#       suspend is allowed only if the task woke the machine (proving the
#       user was not there at the start); otherwise stay conservative.
#  Returns @{ should_suspend; reason } with the reason in Spanish.
# =============================================================================
function Test-NightSuspendDecision {
    param(
        [bool]$SuspendRequested,
        [bool]$WokenByTask,
        $IdleSeconds,
        [int]$IdleThresholdSeconds = 600
    )
    if (-not $SuspendRequested) {
        return @{ should_suspend = $false; reason = "no se pidio suspender (run manual o sin -SuspendWhenDone)" }
    }
    if ($null -ne $IdleSeconds -and $IdleSeconds -lt $IdleThresholdSeconds) {
        return @{ should_suspend = $false; reason = "actividad de usuario reciente (${IdleSeconds}s < umbral ${IdleThresholdSeconds}s)" }
    }
    if ($null -eq $IdleSeconds -and -not $WokenByTask) {
        return @{ should_suspend = $false; reason = "inactividad desconocida en una maquina no despertada por la tarea; no se suspende por seguridad" }
    }
    if (-not $WokenByTask) {
        return @{ should_suspend = $true; reason = "run nocturno con maquina ya despierta y sin actividad reciente del usuario" }
    }
    return @{ should_suspend = $true; reason = "run nocturno despertado por la tarea y sin actividad reciente del usuario" }
}

# =============================================================================
#  Test-NightTcpProbe / Wait-NightNetwork
#  After an S3 wake the Wi-Fi may need a few seconds. The supervisor waits a
#  bounded time for connectivity before launching the child pipeline; the
#  wait never aborts the run (RF-3): after the cap it logs and continues,
#  because the pipeline already retries its own uploads.
# =============================================================================
function Test-NightTcpProbe {
    try {
        $client = New-Object System.Net.Sockets.TcpClient
        $iar = $client.BeginConnect("1.1.1.1", 53, $null, $null)
        $connected = $iar.AsyncWaitHandle.WaitOne(2500)
        if ($connected -and $client.Connected) { $client.Close(); return $true }
        $client.Close()
        return $false
    } catch {
        return $false
    }
}

function Wait-NightNetwork {
    param(
        [int]$TimeoutSeconds = 90,
        [int]$ProbeIntervalSeconds = 5,
        [scriptblock]$Logger
    )
    $log = if ($Logger) { $Logger } else { { param($m) Write-Host $m } }
    & $log "Esperando red tras el despertar (max ${TimeoutSeconds}s)..."
    $deadline = (Get-Date).AddSeconds($TimeoutSeconds)
    while ((Get-Date) -lt $deadline) {
        if (Test-NightTcpProbe) {
            & $log "Red disponible tras el despertar."
            return $true
        }
        Start-Sleep -Seconds $ProbeIntervalSeconds
    }
    & $log "Sin red confirmada tras ${TimeoutSeconds}s; se continua igualmente (el pipeline reintenta por su cuenta)." -Level WARN
    return $false
}

# =============================================================================
#  Invoke-NightSuspend
#  Requests an S3 suspend (hibernate=$false; T-01 disables hibernation so the
#  request cannot degrade into S4). SetSuspendState returns a Win32 BOOLEAN:
#  nonzero (TRUE) means success, zero (FALSE) means failure. The call blocks
#  while the machine sleeps and returns only after it resumes, so the result
#  is recorded after waking (T-09). TMLS_DISABLE_SLEEP=1 keeps the machine
#  awake and marks the evidence as simulated: used by tests and dry runs so
#  pytest can never sleep a developer machine. A failure is returned, never
#  thrown, so the supervisor exit code stays the pipeline's own (RF-6).
# =============================================================================
function Invoke-NightSuspend {
    param(
        [scriptblock]$Logger,
        [scriptblock]$SuspendCall
    )
    $log = if ($Logger) { $Logger } else { { param($m) Write-Host $m } }
    if ($env:TMLS_DISABLE_SLEEP -eq "1") {
        & $log "Suspension simulada (TMLS_DISABLE_SLEEP=1); la maquina NO se suspende."
        return @{ suspended = $false; simulated = $true; error = $null }
    }
    & $log "Suspendiendo la maquina (S3) al terminar el run nocturno..."
    try {
        if ($null -eq $SuspendCall) {
            Ensure-NightNativeType
            $SuspendCall = { [NightSleep.Native]::SetSuspendState($false, $false, $false) }
        }
        $succeeded = [bool](& $SuspendCall)
        if (-not $succeeded) {
            & $log "SetSuspendState devolvio false; la maquina no se ha suspendido." -Level WARN
            return @{ suspended = $false; simulated = $false; error = "SetSuspendState returned false" }
        }
        return @{ suspended = $true; simulated = $false; error = $null }
    } catch {
        & $log "No se pudo suspender la maquina: $($_.Exception.Message)" -Level ERROR
        return @{ suspended = $false; simulated = $false; error = [string]$_.Exception.Message }
    }
}
