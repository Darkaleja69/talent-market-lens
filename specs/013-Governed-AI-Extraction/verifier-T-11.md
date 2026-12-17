# Verificación independiente T-11 — Protocolo de agentes, convergencia y `AGENTS.md`

**Fecha:** 2026-12-16. **Verificador:** subagente `verifier` en contexto fresco.
**Rama / HEAD revisado:** `spec/013-governed-ai-extraction` (`HEAD` `4b23170`, T-10; T-11 documental en working tree, sin staging ni commit).
**Alcance:** diff de T-11 únicamente:
- modificados `specs/013-Governed-AI-Extraction/{convergence.md,evidence.md,tasks.md}`;
- nuevos `specs/013-Governed-AI-Extraction/{verification-checklist.md,verifier-template.md,evidence/t11-protocol.md}`;
- propuesta externa `C:\Users\aleja\AppData\Local\Temp\opencode\t11-agents-proposed.diff` (leída y comprobada con `git apply --check`; no aplicada);
- `AGENTS.md` actual comprobado sin diff (`git diff -- AGENTS.md` vacío).

**Fuera de alcance:** código y tests de tareas anteriores (no se ejecutaron más tests que el de documentación solicitado), otros informes `verifier-T-XX.md`, evidencia histórica y secretos/credenciales. No se usó red, clúster, SQL warehouse ni credenciales.
**Coste de la verificación:** 0 €.

## Veredicto del alcance revisado: APTA CON CAMBIOS (0 BLOQUEANTE, 0 MAYOR, 1 MENOR documental)

Los entregables documentales de T-11 son coherentes con RF-12/RF-13, la matriz de convergencia tiene las 14 filas completas y honestas, y la propuesta de `AGENTS.md` es aplicable limpia y cumple el protocolo de 7 pasos y la política de push/merge/tag solo con petición explícita. El único `MENOR` es de precisión documental y no bloquea la aprobación ni la aplicación de `AGENTS.md`.

**T-11 no se considera cerrada (`[ ]`)**: su criterio "Hecho cuando" exige que el protocolo esté aprobado y aplicado en `AGENTS.md`, y aún faltan (1) la aprobación explícita de la persona, (2) aplicar `AGENTS.md`, (3) el commit atómico de T-11 y (4) actualizar el seguimiento documental con este informe y el commit de `AGENTS.md`.

## Comandos ejecutados y resultados

| Comando | Resultado |
|---|---|
| `python databricks_notebooks/ai_extraction/cli.py convergence --check specs/013-Governed-AI-Extraction/convergence.md` | RC 0; `rows=14`, `missing=[]`, `invalid=[]`, `by_status={"En curso": 9, "Verde": 2, "Desviación aprobada": 1, "Pendiente": 2}`, `require_green=false`, `ok=true`; salida "Convergencia completa: 14/14 RF con estado y evidencia." |
| `python -m pytest databricks_notebooks/tests/test_ai_docs.py -q` | RC 0; `12 passed in 0.72s` (primera ejecución de esta verificación: `12 passed in 1.19s`) |
| `git diff --check` | RC 0; solo aviso LF→CRLF de Git sobre `convergence.md`; sin errores de whitespace |
| `git status --short` | `M` en `convergence.md`, `evidence.md`, `tasks.md`; `??` en `evidence/t11-protocol.md`, `verification-checklist.md`, `verifier-template.md` (salida antes de materializar este informe; después aparece `?? specs/013-Governed-AI-Extraction/verifier-T-11.md` como era esperado) |
| `git diff -- AGENTS.md` | vacío (`LEN=0`); `AGENTS.md` no está modificado |
| `git apply --check C:\Users\aleja\AppData\Local\Temp\opencode\t11-agents-proposed.diff` | RC 0; también RC 0 con `--whitespace=error-all`; `git apply --stat`: `AGENTS.md | 41 +++...`, 39 inserciones y 2 eliminaciones |

## Criterios EARS / tarea

| Criterio | Estado | Evidencia |
|---|---|---|
| **RF-12:** `convergence.md` con matriz `RF → comando → evidencia → estado` de 14 RF, al día y honesta; comando `cli.py convergence --check ...` sale 0 | **CUMPLE** (con 1 MENOR documental en atribución) | `convergence.md:17-32` (14 filas; comandos y evidencias reales; RF-2/RF-3 `Verde` solo con informes independientes existentes; RF-6 `Desviación aprobada`; RF-1/RF-4/RF-5/RF-7..RF-12 `En curso`; RF-13/RF-14 `Pendiente` con `[NO VERIFICADO]` hasta T-13/T-12); `convergence.md:21-23,30`; comando RC 0 14/14. Ver MENOR-1. |
| **RF-12:** no declarar `Verde` sin comando, evidencia y revisión independiente; T-04/T-05 sin informe independiente propio no se declaran verdes; sin fechas/resultados inventados | **CUMPLE** | `convergence.md:22-23` mantienen T-04/T-05 `En curso` y citan evidencias `t04-runner.md`/`t05-idempotency.txt`; fila de historial `convergence.md:58` registra explícitamente `verifier-T-04.md`/`verifier-T-05.md` ausentes (confirmado: no existen en el repositorio; `tasks.md:368,396` siguen `[ ]`). Historial T-03..T-10 contrastado con los informes: `convergence.md:41-43,58-64`; fechas/veredictos/cuentas coinciden con `verifier-T-03.md`, `verifier-T-06.md`, `verifier-T-07.md`, `verifier-T-08.md`, `verifier-T-09.md`, `verifier-T-10.md` (salvo la precisión MENOR-1). |
| **RF-12:** `verification-checklist.md` completo (7 pasos, contexto fresco, severidades, sin red/cambios de código, solo informe, evidencia, staging selectivo, paradas, push/merge/tag solo con petición explícita) | **CUMPLE** | `verification-checklist.md:1-6` (protocolo de 7 pasos), `:8-12` (spec/tareas/constitución/presupuesto/staging), `:13-20` (implementer), `:21-25` (evidencia sin secretos/PII y `[NO VERIFICADO]`), `:26-37` (verifier en contexto fresco, no modifica código, solo escribe `verifier-T-XX.md`, sin red, severidades, `BLOQUEANTE` abierto impide cierre), `:38-43` (convergencia y `--require-green`; `governance.py:12` acepta `Verde` y `Desviación aprobada`), `:44-51` (staging selectivo, `git log -p`, paradas T-02/T-05/T-08/T-13, push/merge/tag solo con petición, merge no borra rama/etiqueta), `:52-58` (comprobación real y cierre solo con petición). |
| **RF-12 / T-11:** `verifier-template.md` completo (fecha, rama/HEAD, alcance, coste 0 €, veredicto, comandos, criterios EARS, severidades y reglas del verificador) | **CUMPLE** | `verifier-template.md:8-16` (cabecera y coste 0 €), `:17-33` (veredicto, comandos, criterios), `:35-46` (severidades y re-verificación), `:48-50` (`[NO VERIFICADO]` con tarea que cierra), `:52-65` (contexto fresco, no modifica código, solo escribe informe, sin red/warehouse/credenciales, no declara Verde sin comando/evidencia/diff, staging selectivo, no inventa datos). |
| **T-11:** `evidence/t11-protocol.md`, fila/sección T-11 de `evidence.md` y nota de `tasks.md` no afirman que `AGENTS.md` esté aplicado ni marcan T-11 `[x]` antes de tiempo; sin secretos/PII | **CUMPLE** | `evidence/t11-protocol.md:6-10` (T-11 en curso, `AGENTS.md` NO aplicado, `verifier-T-11.md` pendiente en esa redacción), `:60-71` (propuesta no aplicada, `git diff -- AGENTS.md` vacío, `tasks.md` T-11 `[ ]`), `:101-109`; `evidence.md:51,433-442`; `tasks.md:565-587` (`[ ]` en `:565`, nota en `:579-586`). Escaneo de nuevos documentos: solo menciones en prosa a "secretos/PII/tokens/API keys"; sin token, SAS, email, teléfono ni ruta local real. |
| **T-11:** propuesta de diff de `AGENTS.md` aplicable sobre el actual, genérica para futuras specs, con protocolo de 7 pasos y política push/merge/tag solo con petición explícita, reconciliando frases conflictivas de push frecuente y sin cambios innecesarios | **CUMPLE** | `t11-agents-proposed.diff:1-62`; `git apply --check ... RC=0` y `--whitespace=error-all RC=0`; `git apply --stat`: 1 fichero, 39 inserciones, 2 eliminaciones; nueva sección `t11-agents-proposed.diff:8-43` con los 7 pasos (`:11-29`), cierre de tarea/paradas/evidencia (`:30-43`) y política explícita de push/merge/tag (`:28-29,42-43`); reconcilia las dos frases de `AGENTS.md:44,53` en `t11-agents-proposed.diff:50,59`; no introduce rutas ni `T-12` específicos de la 013 (solo "desde la 013" como en `plan.md:558-563` y ejemplos genéricos `specs/NNN-...`/`verifier-T-XX.md`); sin secretos/PII. |
| **Constitución y alcance:** solo cambios documentales de la tarea; sin código fuente ni tests tocados; sin secretos/PII; idioma de documentación en español | **CUMPLE** | `git status --short` y `git diff --name-status`: solo 3 modificados y 3 nuevos bajo `specs/013-Governed-AI-Extraction/`; ningún archivo de código, test, bundle o `AGENTS.md` modificado; `git diff -- AGENTS.md` vacío. |
| **Verificación sin red y bajo coste:** ejecutar solo tests/CLI locales aplicables y documentar `[NO VERIFICADO]` | **CUMPLE** | Comandos de la tabla anterior; ninguno usa red, clúster ni SQL; coste 0 €; riesgos y pendientes en la sección siguiente. |

## Hallazgos

- **BLOQUEANTE:** ninguno.
- **MAYOR:** ninguno.
- **MENOR — `convergence.md:29,62` y `evidence/t11-protocol.md:54-55` — atribución de cierre de M-2 de T-08.** Dicen que `M-2` de T-08 quedó "cerrado en `verifier-T-10.md`". `verifier-T-10.md` no menciona T-08/M-2 (sus `M-1`..`M-4` son los de T-10, `verifier-T-10.md:64-74`) y mantiene la comprobación real de cap/techo mensual `[NO VERIFICADO]` hasta T-12 (`verifier-T-10.md:115-122`). Lo verificado en T-10 es la lógica que cubre la desviación (`RunBudget` con reintentos, `month_to_date_eur` cableado), no la prueba real. Corrección sugerida: "cubierto por la verificación de T-10 (`verifier-T-10.md`) y comprobación real pendiente en T-12"; la fila RF-11 ya mantiene `[NO VERIFICADO]` hasta T-12, así que no cambia el estado de la matriz ni bloquea.
- **INFO — `verification-checklist.md:45-47`:** el ejemplo "excluir borradores de T-11" es correcto para los commits de tareas anteriores, pero puede confundirse al commitear la propia T-11. Si se reutiliza en futuras specs, conviene generalizarlo a "borradores de otras tareas"; no requiere cambio para esta spec.
- **INFO — `verifier-template.md:3-5`:** la ruta `specs/013-Governed-AI-Extraction/verifier-T-XX.md` es correcta para la 013; si se usa como plantilla de futuras specs, parametrizar `specs/NNN-...`.
- **INFO — `git diff --check`:** solo avisa de conversión LF→CRLF en `convergence.md`; no hay errores de espacios ni conflictos.

## Cambios de los que conviene enterarse

- T-11 solo modifica documentación bajo `specs/013-Governed-AI-Extraction/`; no cambia código, tests, `resources/` ni el bundle. No hay staging ni commit hechos.
- `convergence.md` pasa a tener 14 filas con 2 `Verde` (RF-2, RF-3), 1 `Desviación aprobada` (RF-6), 9 `En curso` (RF-1, RF-4, RF-5, RF-7..RF-12) y 2 `Pendiente` (RF-13, RF-14). T-04/T-05 no se declaran verdes: se registra que faltan `verifier-T-04.md`/`verifier-T-05.md`.
- La propuesta de `AGENTS.md` no está aplicada ni versionada; vive fuera del repositorio. Al aplicarse añadirá la sección `## Specs gobernadas (desde la 013)` y sustituirá las dos frases que recomendaban `git push` frecuente (`AGENTS.md:44,53`) por la política de push/merge/tag solo con petición explícita.
- Tras materializar este informe, las menciones a `verifier-T-11.md (no creado)` en `convergence.md:30`, `evidence.md:51,441-442`, `tasks.md:586` y `evidence/t11-protocol.md:9-10,68-71` quedan desactualizadas hasta el cierre de T-11; deben actualizarse junto con el commit de `AGENTS.md`.

## Condiciones para cerrar T-11 (no bloquean este veredicto del alcance revisado)

1. Presentar `t11-agents-proposed.diff` a la persona y obtener su aprobación explícita antes de aplicarlo (requisito de `spec.md` RF-13 y de la instrucción de T-11).
2. Aplicar el diff, comprobar que `git diff -- AGENTS.md` coincide con la propuesta y hacer un commit atómico con staging selectivo de T-11 (`AGENTS.md`, `convergence.md`, `evidence.md`, `tasks.md`, `verification-checklist.md`, `verifier-template.md`, `evidence/t11-protocol.md`, `verifier-T-11.md`), sin `git add -A` si hay cambios ajenos.
3. Corregir el `MENOR` de atribución de M-2 en `convergence.md`/`t11-protocol.md`; actualizar `tasks.md` (T-11 `[x]` y cierre con `verifier-T-11.md` y el commit de `AGENTS.md`), `convergence.md` (RF-12 al día), `evidence.md` y `t11-protocol.md`; volver a ejecutar `convergence --check` y `test_ai_docs.py`.
4. No hacer push, merge a `main` ni tag sin petición explícita de la persona; el tag `spec-013` solo tras la comprobación real de T-12.

## No verificado / riesgos

- `[NO VERIFICADO]` `AGENTS.md` aplicado y aprobado: por diseño esta ronda no lo modifica; T-11 no cumple aún su "Hecho cuando" hasta que la persona apruebe/aplique el diff.
- `[NO VERIFICADO]` commit y staging de T-11: no existen todavía; solo se revisó el working tree y el fichero temporal externo.
- `[NO VERIFICADO]` `verifier-T-04.md` y `verifier-T-05.md`: no existen informes independientes dedicados; `convergence.md` lo declara y no los da por verdes. La comprobación real de T-12/T-13 sigue pendiente.
- `[NO VERIFICADO]` suite completa `databricks_notebooks/tests` y tests de tareas previas: no re-ejecutados por el alcance de esta verificación; solo se ejecutaron `test_ai_docs.py` (12 passed) y `cli.py convergence --check` (RC 0). Los resultados históricos se contrastaron con los informes, no se reprodujeron.
- `[NO VERIFICADO]` aplicación/renderizado del diff de `AGENTS.md` más allá de `git apply --check` / `--whitespace=error-all`; no se aplicó ni se comprobó en otro clon.
- Hechos verificados: sin secretos/PII en los ficheros nuevos ni en la propuesta (solo prosa sobre la política); `git diff -- AGENTS.md` vacío; `git apply --check` RC 0; `git diff --check` RC 0; `convergence --check` 14/14 RC 0; `test_ai_docs.py` 12 passed.

---

## Re-verificación (2026-12-16) — cierre documental y política aprobada

**Alcance:** diff residual respecto a la verificación anterior, en el working tree de `C:\Users\aleja\Documents\talent-market-lens-013` (rama `spec/013-governed-ai-extraction`, `HEAD` `4b23170`; sin commit ni push):
- `AGENTS.md` aplicado con el diff aprobado y el ajuste de política (sección `## Specs gobernadas (desde la 013)`, protocolo de 7 pasos, paso 7 y frases de `## Commits`/`## Ramas y flujo de trabajo` con push sin consentimiento previo y merge a `main`/tag/borrado de la rama solo con petición explícita);
- `specs/013-Governed-AI-Extraction/{spec.md,plan.md,tasks.md,convergence.md,evidence.md}` actualizados a la política y al cierre documental de T-11; `verification-checklist.md`, `verifier-template.md` y `evidence/t11-protocol.md` corregidos;
- **fuera de alcance:** código y tests (sin cambios), informes históricos `verifier-T-*.md` (sin modificaciones) y ejecuciones con red/clúster/SQL (no realizadas). No se modificó ningún archivo salvo este informe por el verificador.

### Veredicto final: **APTA** (0 BLOQUEANTE, 0 MAYOR, 0 MENOR abiertos; 1 MENOR documental y 2 INFO accionables CERRADOS)

T-11 queda **APTA** y pendiente únicamente del commit atómico de T-11 y del push de la rama (sin consentimiento previo según la política vigente). El merge a `main`, el tag `spec-013` y el borrado de la rama quedan para el cierre de la spec con petición explícita de la persona; el tag, además, tras la comprobación real de T-12.

### Comandos ejecutados y resultados (re-verificación)

| Comando | Resultado |
|---|---|
| `python databricks_notebooks/ai_extraction/cli.py convergence --check specs/013-Governed-AI-Extraction/convergence.md` | RC 0; `rows=14`, `missing=[]`, `invalid=[]`, `by_status={"En curso": 9, "Verde": 2, "Desviación aprobada": 1, "Pendiente": 2}`, `ok=true`; `Convergencia completa: 14/14 RF con estado y evidencia.` |
| `python -m pytest databricks_notebooks/tests/test_ai_docs.py -q` | RC 0; `12 passed in 1.73s` |
| `git diff --check` | RC 0; solo avisos LF→CRLF de Git en `convergence.md`, `plan.md` y `spec.md`; sin errores de whitespace |
| `git status --short` | `M AGENTS.md`; `M` en `convergence.md`, `evidence.md`, `plan.md`, `spec.md`, `tasks.md`; `??` en `evidence/t11-protocol.md`, `verification-checklist.md`, `verifier-T-11.md`, `verifier-template.md` (antes de actualizar este informe; después solo cambia su contenido, no la lista) |
| `git diff --stat` | `6 files changed, 170 insertions(+), 55 deletions(-)`: `AGENTS.md` 46 (+), `convergence.md` 46, `evidence.md` 13, `plan.md` 63, `spec.md` 25, `tasks.md` 32 (avisos LF→CRLF de Git; los 4 nuevos de T-11 son untracked y entran en el staging selectivo) |

### Criterios de re-verificación

| Criterio | Estado | Evidencia |
|---|---|---|
| `AGENTS.md` aplicado exactamente con la política aprobada: sección `## Specs gobernadas (desde la 013)`, 7 pasos, paso 7 y frases de `## Commits`/`## Ramas` coherentes (push sin consentimiento previo, dudas a la persona + push tras respuesta, merge a `main`/tag/borrado de la rama solo con petición explícita), resto intacto | **CUMPLE** | `AGENTS.md:40-79` (sección y 7 pasos), `:60-64` (paso 7), `:86` (`## Commits`) y `:95` (`## Ramas y flujo de trabajo`); `git diff -- AGENTS.md` muestra solo la nueva sección y las dos sustituciones de las frases de push frecuente, sin cambios fuera de ellas; no queda la recomendación de push frecuente; `git diff --check` RC 0. |
| Spec/plan/tasks/convergence/evidence/checklist/template actualizados a la política nueva, sin reescribir informes históricos ni inventar resultados; `tasks.md` T-11 `[x]` con cierre honesto; RF-12 coherente | **CUMPLE** | `spec.md:470-473,489-490,557-561,629-630`; `plan.md:551-555,561-607` (bloque §11.1 idéntico al contenido aplicado en `AGENTS.md`); `tasks.md:33-37,568-593` (`[x]` en `:568`, commit pendiente en `:592-593`); `convergence.md:30-31,65` (RF-12 `En curso` justificado: commit de T-11 y merge/tag/borrado al cierre con petición explícita; RF-13 `Pendiente` hasta T-13); `evidence.md:51,435-444`; `verification-checklist.md:46,49-54,59-61`; `verifier-template.md:3-5`; `evidence/t11-protocol.md:7-18,54-78,122-130`; `git diff --name-status` solo muestra los 6 archivos indicados y ningún `verifier-T-*.md` histórico modificado. |
| MENOR cerrado: `convergence.md` y `evidence/t11-protocol.md` ya no atribuyen el cierre de `M-2` de T-08 a `verifier-T-10.md`; dicen que la lógica quedó cubierta por T-10 y la comprobación real sigue `[NO VERIFICADO]` hasta T-12 | **CERRADO / CUMPLE** | `convergence.md:29` (RF-11: "su lógica quedó cubierta por T-10 (`verifier-T-10.md`), con comprobación real de cap/techo mensual `[NO VERIFICADO]` hasta T-12") y `:62` (fila histórica T-08 con la misma formulación); `evidence/t11-protocol.md:57-59,75-78`; no queda la frase "cerrado en `verifier-T-10.md`". |
| INFO accionables corregidos: checklist sin ejemplo "borradores de T-11"; plantilla parametrizada (`specs/NNN-...`) si aplica | **CERRADOS / CUMPLE** | `verification-checklist.md:45-47` ahora dice "excluir borradores y cambios de otras tareas" (sin "borradores de T-11"); `verifier-template.md:3-5` usa `specs/NNN-.../verifier-T-XX.md` con la 013 como ejemplo. `git diff --check` mantiene solo el aviso LF→CRLF no accionable. |
| Sin secretos/PII; sin cambios de código fuera de `AGENTS.md`/specs; alcance acotado | **CUMPLE** | `git status --short` y `git diff --name-status`: solo `AGENTS.md` y 5 documentos de `specs/013-Governed-AI-Extraction/` modificados, más 4 documentos nuevos de T-11; ningún archivo de código, tests, bundle ni `resources/`; escaneo de líneas añadidas/ficheros nuevos sin credenciales, emails ni teléfonos (solo identificadores de run/job ya existentes). |

### Hallazgos

- **BLOQUEANTE:** ninguno.
- **MAYOR:** ninguno.
- **MENOR:** ninguno abierto; el `MENOR` de atribución de `M-2` de T-08 está **CERRADO** con la evidencia de la tabla anterior.
- **INFO:** los dos `INFO` accionables (ejemplo de borradores en checklist y ruta de plantilla) están **CERRADOS**; el aviso LF→CRLF de `git diff --check` sigue siendo no accionable.
- **INFO (no bloqueante) — `evidence/t11-protocol.md:55`:** resume la fila de T-11 como "2 INFO" mientras `convergence.md:65` registra 3 INFO (2 accionables y el aviso LF→CRLF sin acción). Es una diferencia de recuento documental sin efecto en criterios.
- **INFO (no bloqueante) — `plan.md:563`:** la expresión "(commit de T-11)" describe el commit que incluirá el cambio; el commit todavía no existe, como indican honestamente `tasks.md:592`, `evidence.md:443` y `evidence/t11-protocol.md:13`.
- **INFO (no bloqueante) — `convergence.md:65` y `evidence/t11-protocol.md:17-18,55-56,127-128`:** dicen "sin re-verificación posterior al cierre documental"; esa afirmación reflejaba el estado previo y queda superada por esta re-verificación final **APTA** registrada en este informe. Si se actualiza el historial en el commit, puede indicarse "re-verificación final APTA (`verifier-T-11.md`)"; no requiere cambio de código y no impide el cierre.

### No verificado / pendientes

- `[NO VERIFICADO]` commit atómico de T-11 y push de la rama: no ejecutados en esta re-verificación; los realiza el orquestador. El push puede hacerse sin consentimiento previo según la política aprobada.
- `[NO VERIFICADO]` merge a `main`, tag `spec-013` y borrado de la rama: pendientes de petición explícita de la persona al cierre de la spec; el tag, además, tras la comprobación real de T-12.
- `[NO VERIFICADO]` suite completa y tests de tareas anteriores: no re-ejecutados en esta ronda; solo `test_ai_docs.py` (12 passed) y `cli.py convergence --check` (14/14, RC 0).
- `[NO VERIFICADO]` aplicación en remoto del diff de `AGENTS.md`: solo se verificó el working tree local; sin red, clúster ni SQL, coste 0 €. Hechos verificados: `AGENTS.md` aplicado localmente con la política aprobada; `git diff -- AGENTS.md` contiene solo la nueva sección y las dos frases de política; `verifier-T-11.md` actualizado únicamente por el verificador.