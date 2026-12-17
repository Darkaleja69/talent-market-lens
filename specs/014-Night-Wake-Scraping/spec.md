# Especificación funcional: despertar nocturno del portátil para el ciclo de scrapers

## Contexto y objetivo

El ciclo diario dependía de que el portátil esté encendido a la hora del
trigger (23:00 cuando se diagnosticó esta spec; desde el 2026-12-14, a
petición, la tarea arranca a las **00:00**), cuando
la tarea programada (`Scrapers_Daily_Upload`) lanza el supervisor
(`run_pipeline_supervised.ps1`) desde `C:\Users\aleja\Documents\projects`. Hasta
ahora eso obligaba a dejar la máquina encendida toda la noche (el run de
LinkedIn puede durar 10–24 h), lo que impide usar la suspensión del equipo y
obliga a estar pendiente de él cada noche.

Diagnóstico del 2026-12-13 que habilita esta spec:

- El equipo soporta **S3** (`powercfg /a`), el estado ideal para temporizadores
  de activación.
- La tarea ya corre con `StartWhenAvailable` (recupera un arranque perdido) y su
  principal es `Interactive` (misma sesión del usuario: la detección de
  actividad con `GetLastInputInfo` es fiable).
- Falta `WakeToRun` (no despierta una máquina suspendida) y falta una forma de
  devolver la máquina al sueño al terminar.

El objetivo: **el portátil duerme, se despierta solo a las 00:00, scrapea
desatendido con la tapa cerrada y se vuelve a dormir solo al terminar**. Sin
coste (0 €/mes, ~1,5–2 €/mes de electricidad frente a la máquina encendida toda
la noche), sin migrar nada a cloud y sin exponer los scrapers a IPs de
datacenter. La IP residencial y las sesiones logueadas de Indeed/LinkedIn se
conservan intactas.

## Usuarios

- La persona que mantiene y opera el proyecto, con conocimientos de
  ingeniería de datos de nivel junior.

## Historias de usuario

- Como operador, quiero cerrar el día dejando el portátil enchufado y
  suspendido, sin ninguna acción más, y que el ciclo nocturno se ejecute solo.
- Como operador, quiero que la máquina vuelva a dormir cuando el run termina,
  para no dejarla encendida hasta la mañana.
- Como operador, quiero que el portátil se suspenda al terminar el run nocturno
  aunque ya estuviera despierto antes de empezar, siempre que yo no esté
  usándolo.
- Como operador, quiero que si estoy usando el portátil cuando termina el run,
  la máquina NO se suspenda por debajo de mí.
- Como operador, quiero que un run nocturno que no llega a despertarse (máquina
  desenchufada) se recupere igual que hoy, sin cambios.
- Como mantenedor, quiero evidencia auditable de qué decidió hacer la máquina
  cada noche (despertar, espera de red, decisión de suspensión).

## Requisitos funcionales

### RF-1 — Despertar por la tarea programada

**Criterio de aceptación (EARS):** Cuando la máquina esté suspendida (S3) a las
00:00 y enchufada a corriente, la tarea programada deberá despertarla
(`WakeToRun`) y ejecutar el supervisor exactamente igual que hoy; cuando la
máquina ya esté despierta, el comportamiento deberá ser el actual, sin ningún
cambio observable.

### RF-2 — Suspender solo al final del run nocturno despertado

**Criterio de aceptación (EARS):** Cuando el supervisor arranque con
`-SuspendWhenDone` (solo lo pasa la tarea programada) y finalice por cualquier
camino (cierre normal, run pendiente, recuperación fallida o fallo de
pre-vuelo), el sistema deberá suspender la máquina si se cumplen las dos
condiciones: (1) se pidió suspender y (2) no hay actividad física de usuario
reciente (umbral 600 s), tanto si la tarea despertó la máquina como si ya
estaba despierta antes del run. Si no se puede leer la inactividad
(`GetLastInputInfo` no disponible) y la máquina no la despertó la tarea, no se
suspenderá por seguridad. Cuando no se pida suspender (run manual), el sistema
NO deberá suspenderla.

### RF-3 — Espera de red tras el despertar

**Criterio de aceptación (EARS):** Cuando la tarea haya despertado la máquina,
el supervisor deberá esperar a que haya conectividad (sondeo TCP, máximo 90 s)
antes de lanzar el pipeline; cuando la red no se confirme dentro del máximo,
el supervisor deberá registrar el aviso y continuar sin abortar el run, porque
el pipeline ya reintenta sus subidas por su cuenta.

### RF-4 — No despertar no rompe nada

**Criterio de aceptación (EARS):** Cuando la máquina no despierte (desenchufada:
los wake timers en batería quedan deshabilitados) o arranque en Ubuntu, el run
deberá quedar pendiente y ser recuperado por la reconciliación existente al
siguiente arranque, sin ningún cambio de código.

### RF-5 — La tapa cerrada no interrumpe el run

**Criterio de aceptación (EARS):** Cuando la tapa se cierre con la máquina a
corriente durante un run, el sistema NO deberá suspenderse ni interrumpir los
scrapers (`LIDACTION` AC = "No hacer nada"); cuando esté en batería, la
política de tapa no cambiará. El botón de encendido seguirá suspendiendo la
máquina a mano (comportamiento actual, verificado).

### RF-6 — La suspensión nunca ensucia el resultado

**Criterio de aceptación (EARS):** Cuando la evaluación o la ejecución de la
suspensión falle, el supervisor deberá registrarlo como WARN/ERROR y propagar
el exit code del pipeline sin ninguna alteración.

## Diseño

Módulo nuevo `scrapers-pipeline/night_sleep.ps1` (solo biblioteca estándar,
P/Invoke sobre `powrprof.dll`/`user32.dll`):

- `Get-NightWakeContext`: lee los últimos eventos Kernel-Power 42 (sueño) /
  107 (reanudación) del registro del sistema; solo una reanudación reciente
  (< 10 min) posterior al último sueño cuenta como "despertada por la tarea".
  Cualquier otra situación se trata como "máquina despierta" (decisión
  conservadora).
- `Get-UserIdleSeconds`: segundos desde el último input físico vía
  `GetLastInputInfo`; `$null` cuando no se puede leer (la decisión lo trata
  como "inactividad desconocida" y no bloquea: la puerta 2 ya garantizó que
  el usuario no estaba al empezar).
- `Test-NightSuspendDecision`: las puertas de RF-2 (suspensión pedida,
  inactividad suficiente y cautela si la inactividad es desconocida en una
  máquina no despertada por la tarea), pura y testable offline.
- `Wait-NightNetwork` / `Test-NightTcpProbe`: espera acotada (RF-3).
- `Invoke-NightSuspend`: la llamada S3 (`SetSuspendState(false, false,
  false)`); con hibernación desactivada (T-01) no puede degradar a S4.
  La API devuelve un `BOOLEAN` de Win32 (`TRUE`/distinto de cero = éxito),
  que se declara como `bool` con `MarshalAs(UnmanagedType.Bool)`; la llamada
  bloquea mientras el equipo duerme y su resultado se registra al reanudar
  (T-09). `TMLS_DISABLE_SLEEP=1` la convierte en no-op con evidencia (tests y
  ensayos).

Integración en `run_pipeline_supervised.ps1`:

- Parámetro `-SuspendWhenDone`; los runs manuales no lo pasan y no evalúan
  nada.
- Contexto de despertar capturado al arranque (una sola consulta de eventos,
  coste cero en run manual) + espera de red si hubo despertar.
- `Invoke-NightExit -Code N`: única puerta de salida; evalúa la decisión,
  escribe la evidencia y sale. Los nueve `exit` existentes pasan por ahí.
- Evidencia `logs/suspend-<fecha>.json` (escritura atómica sin BOM, como el
  `abort.json`): `woken_by_task`, `idle_seconds`, `should_suspend`, `reason`,
  `suspended`, `simulated`, `exit_code`.

## Tareas

| Tarea | Contenido | Estado |
|---|---|---|
| T-01 | Config de energía: wake timers AC habilitados (`RTCWAKE` AC=1, DC sin cambios a propósito); `LIDACTION` **no existe** en el plan de este equipo (LG gram 13Z990: la tapa no está mapeada a ninguna acción de energía, cerrarla no interrumpe); `powercfg /h off` **innecesario**: verificado que `SetSuspendState(false,...)` entra en S3 real con hibernación habilitada, y "Doze to Hibernate" en AC ya está deshabilitado (`HIBERNATEIDLE` AC=0, DC=60 min) | Hecho el 2026-12-13 |
| T-02 | Tarea programada: `WakeToRun=true` (replicando `StartWhenAvailable`, límite 36 h, `IgnoreNew`, prioridad 7, permitir batería, principal Interactive sin cambios) y acción con `-SuspendWhenDone`. Verificado con `Get-ScheduledTask` | Hecho el 2026-12-13 |
| T-02b | Hora del trigger movida de 23:00 a **00:00** a petición (2026-12-14): `Set-ScheduledTask -Trigger (New-ScheduledTaskTrigger -Daily -At 00:00)`, sin tocar acción ni settings (WakeToRun intacto). La primera ejecución con la hora nueva es la noche del 2026-12-15 | Hecho el 2026-12-14 |
| T-03 | `night_sleep.ps1` + integración en el supervisor (RF-2, RF-3, RF-6) | Hecho el 2026-12-13 |
| T-04 | Tests: tabla de verdad pura (6 casos) + integración supervisor (4 casos, `TMLS_DISABLE_SLEEP=1`); suite completa del pipeline 1151 passed | Hecho el 2026-12-13 |
| T-05 | Prueba de humo end-to-end en el clon de producción (`-SuspendWhenDone` aceptado, contexto de despertar leído, decisión registrada, exit code intacto) + intento de despertar real: la máquina durmió en S3 pero **estaba con batería** (BatteryStatus=1), y en DC los wake timers están deshabilitados por diseño → no despertó | Hecho el 2026-12-13 |
| T-06a | Despertar con corriente verificado (2026-12-14 17:25): máquina suspendida en S3, temporizador RTC dispara y `powercfg /lastwake` acredita el despertar a nombre de la tarea de prueba (`Windows ejecutará la tarea programada 'NT TASK\TMLS_WakeTest' que solicitó la reactivación`). Nota: el despertar se adelanta hasta ~1 min al trigger; la verificación del marcador del test se hizo antes de la hora del trigger (defecto del script de prueba, no del mecanismo) | Hecho el 2026-12-14 |
| T-06b | Noche de producción con trigger a las 00:00 (2026-12-17): el equipo estaba despierto a las 00:00 (`woken_by_task=false`, el despertar programado de producción no se ejercitó; mecanismo acreditado en T-06a), el run cerró con `Fin pipeline` a las 02:51:43 y el sistema entró en S3 a las 02:51:48 (Kernel-Power 42, reanudación 07:31:17). La evidencia registró `suspended=false` por el defecto de retorno corregido en T-09 | Hecho parcialmente el 2026-12-17 |
| T-07 | Documentación: RUNBOOK §10.4, nota en `docs/costs.md`, aviso del flag en `AGENTS.md` | Hecho el 2026-12-13 |
| T-08 | Suspensión al terminar aunque la máquina ya estuviera despierta (2026-12-16): se elimina la puerta `woken_by_task`, se mantiene el umbral de inactividad de 600 s y la cautela si la inactividad es desconocida; actualizados spec, código y tests | Hecho el 2026-12-16 |
| T-09 | Corrección del retorno de `SetSuspendState` (2026-12-17): Win32 devuelve `BOOLEAN` (distinto de cero = éxito) y el P/Invoke lo declaraba `uint`, por lo que `rc=1` se registraba como fallo tras una suspensión real. Declarado `bool` con `MarshalAs(UnmanagedType.Bool)`, resultado comprobado y tests de interop/resultado añadidos | Hecho el 2026-12-17 |

## Verificación real de cierre de spec

0. **Evidencia intermedia (noche 2026-12-13 → 14, máquina despierta):** con la
   regla vigente entonces (T-08 la cambió el 2026-12-16 para suspender también
   con la máquina ya despierta si el usuario está inactivo), el
   primer run de producción con el supervisor nuevo cerró con `Fin pipeline`
   (23:00:05 → 03:53:22, `run_state` `closed`, trigger `_READY` escrito) y la
   decisión nocturna quedó registrada en `suspend-2026-12-13.json`
   (`woken_by_task=false` — máquina despierta, como se recomendó esa primera
   noche para no arriesgar el run dominical —, `should_suspend=false`,
   `idle_seconds=14323`, exit code 1 propagado intacto). La ruta "máquina
   despierta" está verificada en producción; la tarea se movió a las 00:00
   (T-02b) después de esa noche.
1. T-05 (hecho en parte): la suspensión vía `SetSuspendState` funciona (S3 real,
   eventos Kernel-Power 42/107 confirmados) y la prueba de humo del clon de
   producción pasa (flag aceptado, contexto leído, decisión en
   `suspend-<fecha>.json`, exit code intacto). El despertar programado NO se
   llegó a probar con corriente: el primer intento se hizo con la máquina a
   batería y en DC los wake timers están deshabilitados por diseño.
2. T-06a (hecho el 2026-12-14): despertar con corriente verificado — la
   máquina suspendida en S3 fue despertada por el temporizador de la tarea
   de prueba; `powercfg /lastwake` lo acredita a nombre de
   `'NT TASK\TMLS_WakeTest'`. El marcador del test no llegó a escribirse por
   un defecto del propio script de prueba (verificó 25 s antes de la hora
   del trigger y luego desregistró la tarea), no por el mecanismo.
3. T-06b (noche de producción del 2026-12-17, trigger a las 00:00): en el
   clon de producción `upload-2026-12-17.log` termina en `Fin pipeline`
   (02:51:43), `run_state/2026-12-17.json` = `closed`, y el registro del
   sistema acredita la suspensión S3 real posterior al fin (Kernel-Power 42
   a las 02:51:48, motivo `Application API`; reanudación a las 07:31:17).
   El equipo estaba despierto a las 00:00 (`woken_by_task=false`), por lo que
   el despertar por `WakeToRun` en producción no se ejercitó esa noche; su
   mecanismo está acreditado en T-06a. La evidencia
   `suspend-2026-12-17.json` registró `suspended=false` con
   `error="SetSuspendState rc=1"` por el defecto corregido en T-09; desde
   T-09 una llamada correcta registra `suspended=true` (la API devuelve
   `TRUE` y la escritura ocurre al reanudar el equipo).
4. La spec se cierra (tag `spec-014`, borrado de rama y worktree) el
   2026-12-17 con los puntos 2 y 3 cumplidos y el defecto de evidencia de
   T-09 corregido dentro de la misma spec.

## Limitaciones conocidas

- **El despertar solo funciona enchufado**: en DC los wake timers están
  deshabilitados a propósito (no despertar una máquina desenchufada evita
  drenar la batería toda la noche). La instrucción operativa es dejar el
  portátil enchufado.
- Si la máquina queda a batería y no despierta, el run queda `pending` y la
  reconciliación existente lo recupera al siguiente arranque (RF-4).
- `GetLastInputInfo` refleja la sesión interactiva; si algún día la tarea
  pasara a "ejecutar tanto si el usuario inició sesión como si no" (sesión 0),
  la puerta de inactividad dejaría de ver el input real y la suspensión sería
  posible con el usuario delante. Mitigado: el principal actual es
  `Interactive` y la puerta 2 sigue protegiendo el caso común.
- Este LG gram no expone `LIDACTION` en su plan de energía: cerrar la tapa no
  está mapeado a ninguna acción (no interrumpe el run; el botón de encendido
  sigue suspendiendo a mano). Si algún día cerrar la tapa durmiera la
  máquina, sería configuración de firmware/BIOS, no de Windows.
- La hibernación sigue activada (no se ejecutó `powercfg /h off`): verificado
  que el P/Invoke con `hibernate=false` duerme en S3 y que el "Doze to
  Hibernate" en AC está deshabilitado (`HIBERNATEIDLE` AC=0). En DC sí hay
  doze a hibernar tras 60 min, aceptable.
- Si GRUB arranca Ubuntu, la tarea no corre (tampoco corría antes); misma
  vía de recuperación.
