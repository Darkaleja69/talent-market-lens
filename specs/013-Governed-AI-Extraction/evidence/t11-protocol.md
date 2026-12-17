T-11 — Protocolo de agentes, convergencia y AGENTS.md (RF-12)
Fecha: 2026-12-16
Rama: spec/013-governed-ai-extraction (HEAD 4b23170, T-10)
Coste: 0 € (sin red, sin clúster, sin SQL warehouse, sin credenciales)

ESTADO
T-11 cerrada documentalmente y marcada `[x]` en `tasks.md`. `AGENTS.md` queda
aplicado en el working tree tras revisión y aprobación de la persona, con el
ajuste explícito de política: el push de commits/rama se puede hacer sin su
consentimiento previo (si surge una duda que deba resolver la persona, se le
pregunta y el push se realiza tras aplicar su respuesta); el merge a `main`, el
tag y el borrado de la rama al cerrar la spec solo con petición explícita de la
persona. El commit de T-11 queda pendiente de ejecutar por el orquestador (no se
afirma hash de commit); en esta ronda no se hizo staging, commit, push, merge ni
tag. Verificación independiente `verifier-T-11.md`: **APTA CON CAMBIOS**
(0 BLOQUEANTE, 0 MAYOR, 1 MENOR documental y 3 INFO); el MENOR y los INFO
accionables quedan corregidos en este cierre; no hay re-verificación posterior
al cierre documental.

ENTREGABLES
- `AGENTS.md` (aplicado): nueva sección `## Specs gobernadas (desde la 013)` con
  el protocolo de 7 pasos; `implementer` escribe código/tests y puede ejecutar
  la prueba en vivo; `verifier` en contexto fresco no modifica código ni usa
  red y materializa `verifier-T-XX.md`; convergencia con `convergence.md` y su
  comando declarado saliendo 0; RF con comprobación real pendiente en `En curso`
  con `[NO VERIFICADO]` hasta su tarea de cierre; paso 7: commit local es el
  checkpoint, push sin petición explícita previa (dudas a la persona y push tras
  su respuesta) y merge a `main`, tag y borrado de la rama solo con petición
  explícita; paradas de grupo con `git log -p`; corrección en la misma spec si
  falla la comprobación real. Reconciliadas las dos frases de `## Commits` y
  `## Ramas y flujo de trabajo` que decían que se subía/hacía push con
  frecuencia. La propuesta temporal se actualizó para reflejar el diff final
  aplicado (ya no se comprueba con `git apply --check` porque está aplicado).
- `verification-checklist.md` (cerrado): protocolo de 7 pasos, lógica en módulos
  y tests con caso de borde, sin secretos/PII, evidencia con `[NO VERIFICADO]`,
  verificación independiente con severidades y 0 `BLOQUEANTE` abierto, staging
  selectivo excluyendo borradores y cambios de otras tareas, paradas de grupo,
  push sin consentimiento previo (dudas a la persona y push tras su respuesta),
  merge a `main`/tag/borrado de la rama solo con petición explícita, y
  comprobación real antes de cerrar spec corrigiendo en la misma spec si falla.
- `verifier-template.md` (cerrado): plantilla `verifier-T-XX.md` con fecha,
  rama/HEAD y alcance incluido/excluido (borradores ajenos), coste 0 €,
  veredicto `APTA`/`APTA CON CAMBIOS`/`NO APTA`, comandos, criterios EARS,
  severidades y re-verificación, `[NO VERIFICADO]`, reglas del verificador y
  ruta parametrizada `specs/NNN-.../verifier-T-XX.md` (spec 013 incluida).
- `convergence.md` (al día):
  * RF-12 queda `En curso` con nota: T-11 cerrada documentalmente, `AGENTS.md`
    aplicado con la política aprobada, `convergence --check` 14/14 rc 0,
    `verifier-T-11.md` APTA CON CAMBIOS con MENOR/INFO corregidos, `tasks.md`
    T-11 `[x]`; quedan pendientes el commit de T-11 y, al cierre de la spec,
    merge a `main`, tag y borrado de la rama solo con petición explícita. Se
    mantiene `En curso` (no `Verde`) porque RF-12 incluye el merge humano/tag de
    cierre, que siguen pendientes de petición explícita y de T-12.
  * Historial añade la fila de T-11 con `verifier-T-11.md` (APTA CON CAMBIOS,
    0 BLOQUEANTE, 0 MAYOR, 1 MENOR documental y 2 INFO; corregidos en cierre;
    sin re-verificación posterior al cierre documental).
  * Corregida la atribución de `M-2` de T-08 en RF-11 y en la fila histórica de
    T-08: su lógica quedó cubierta por T-10 (`verifier-T-10.md`) y la
    comprobación real de cap/techo mensual sigue `[NO VERIFICADO]` hasta T-12.
  * Política de push/merge actualizada en RF-12 y RF-13.
- `tasks.md`: T-11 marcada `[x]` con **Cierre 2026-12-16** (protocolo y política
  aplicados en `AGENTS.md` tras aprobación de la persona con el ajuste de push
  sin consentimiento previo y merge/tag/borrado con petición explícita;
  convergencia al día; checklist, plantilla y `verifier-T-11.md`; coste 0 €;
  commit de T-11 pendiente de ejecutar por el orquestador); convención inicial y
  T-13 actualizadas a la política vigente; sin hash de commit inventado.
- `evidence.md`: fila y sección de T-11 actualizadas a la aplicación de
  `AGENTS.md` tras aprobación, con seguimiento que cita `verifier-T-11.md`; las
  filas históricas no se reescriben.
- `spec.md` y `plan.md`: RF-12, RF-13, protocolo de 7 pasos, criterios de
  finalización, §11 y §11.1 alineados con la política vigente; §11.1 refleja el
  texto aplicado en `AGENTS.md`.

CORRECCIONES DE `verifier-T-11.md`
- MENOR (atribución de M-2 de T-08): corregido en `convergence.md` (RF-11 y
  fila histórica de T-08) y en este documento; la lógica de hard stop/reintentos
  y `month_to_date` quedó cubierta por T-10 (`verifier-T-10.md`) y la
  comprobación real de cap/techo mensual sigue `[NO VERIFICADO]` hasta T-12.
- INFO (checklist): `verification-checklist.md` generaliza “excluir borradores
  de T-11” a “excluir borradores y cambios de otras tareas”.
- INFO (plantilla): `verifier-template.md` parametriza la ruta a
  `specs/NNN-.../verifier-T-XX.md` (con la 013 como ejemplo).
- `verifier-T-11.md` y los informes históricos de verificación no se modifican.

COMANDOS Y RESULTADOS
python databricks_notebooks/ai_extraction/cli.py convergence --check \
  specs/013-Governed-AI-Extraction/convergence.md
-> rc 0; rows=14; missing=[]; invalid=[]; by_status={"En curso": 9,
   "Verde": 2, "Desviación aprobada": 1, "Pendiente": 2}; ok=true;
   "Convergencia completa: 14/14 RF con estado y evidencia."

python -m pytest databricks_notebooks/tests/test_ai_docs.py -q
-> 12 passed in 1.82s

git diff --check
-> sin errores de whitespace (solo avisos LF→CRLF de Git en convergence.md,
   plan.md y spec.md)

git status --short
-> M AGENTS.md
   M specs/013-Governed-AI-Extraction/convergence.md
   M specs/013-Governed-AI-Extraction/evidence.md
   M specs/013-Governed-AI-Extraction/plan.md
   M specs/013-Governed-AI-Extraction/spec.md
   M specs/013-Governed-AI-Extraction/tasks.md
   ?? specs/013-Governed-AI-Extraction/evidence/t11-protocol.md
   ?? specs/013-Governed-AI-Extraction/verification-checklist.md
   ?? specs/013-Governed-AI-Extraction/verifier-T-11.md
   ?? specs/013-Governed-AI-Extraction/verifier-template.md

git diff --stat
-> AGENTS.md                                       | 46 +++++++++++++++++-
   specs/013-Governed-AI-Extraction/convergence.md | 46 +++++++++++-------
   specs/013-Governed-AI-Extraction/evidence.md    | 13 ++++-
   specs/013-Governed-AI-Extraction/plan.md        | 63 ++++++++++++++++++-------
   specs/013-Governed-AI-Extraction/spec.md        | 25 +++++++----
   specs/013-Governed-AI-Extraction/tasks.md       | 32 +++++++++----
   6 files changed, 170 insertions(+), 55 deletions(-)
   (los tres borradores de T-11 y `verifier-T-11.md` son nuevos sin trackear y
   entran en el staging selectivo del commit de T-11)

LIMITES
- El commit de T-11, y en su momento el push de la rama, los ejecuta el
  orquestador; el merge a `main`, el tag `spec-013` y el borrado de la rama
  siguen pendientes de petición explícita de la persona y, el tag, de la
  comprobación real de T-12.
- `verifier-T-11.md` es APTA CON CAMBIOS; el MENOR y los INFO quedan corregidos
  en este cierre sin re-verificación independiente posterior (documentado).
- No consta informe independiente propio de T-04/T-05; las comprobaciones reales
  pendientes siguen `[NO VERIFICADO]` hasta T-12/T-13.
