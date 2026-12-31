# Verificación independiente — ampliación de alcance de la spec 017 (bloque C2 / RF-17)

- **Worktree/rama/HEAD revisados:** `talent-market-lens-017`, rama `spec/017-cv-recommender`, HEAD `20952dc` (cierre de T-12).
- **Alcance revisado:** diff sin commit de `specs/017-CV-Recommender/spec.md`, `plan.md`, `tasks.md` y `convergence.md` (4 ficheros, +335/−42). No se modificó código, `AGENTS.md`, `docs/` ni workflows. Sin red, sin CLI Databricks y sin commit.
- **Fecha:** 2026-12-31.

## Veredicto: **NO PASA**

La ampliación está bien estructurada (bloque C2 T-13–T-17 con RF-17, renumeración del cierre a T-18–T-20, tareas con objetivo/qué/por qué/comprobación/evidencia/coste/estimación, punto de parada tras T-17, dependencias y mapa actualizados). Sin embargo, hay una **contradicción aritmética en el presupuesto** que rompe el techo global ≤ 2 € y **referencias cruzadas activas obsoletas** en `spec.md`, `plan.md` y `convergence.md` tras la renumeración. Son correcciones documentales acotadas, pero deben resolverse antes del commit.

## Comandos ejecutados y resultados

| Comando | Resultado |
|---|---|
| `git status --short` | Solo 4 ficheros `M`: `specs/017-CV-Recommender/{spec,plan,tasks,convergence}.md` (antes de crear este informe). Sin cambios en código, `AGENTS.md`, `docs/`, workflows ni tareas T-01–T-12 |
| `git diff --check` | rc=0 (solo avisos de `LF will be replaced by CRLF` por `core.autocrlf`; sin errores de whitespace) |
| `python databricks_notebooks/cv_recommender/cli.py convergence --check specs/017-CV-Recommender/convergence.md` | rc=0 — `Matriz de convergencia válida: 16 RF (En curso=7, Pendiente=1, Verde=8).` (la fila RF-17 existe en la matriz pero el validador aún exige RF-1..RF-16; ver INFO) |
| `python databricks_notebooks/cv_recommender/cli.py validate --config-dir databricks_notebooks/cv_recommender` | rc=0 — `Contrato válido: schema_version=1, artifact_max_bytes=2097152, meta_max_bytes=65536, ops=ops.recommender_runs; 1 fixture(s) o artefacto(s) validado(s).` |
| `python -m pytest databricks_notebooks/tests/test_cv_recommender_contract.py -q` | rc=0 — `41 passed in 2.28s` |

## Criterio por criterio

1. **Contenido y coherencia — NO CUMPLE (parcial).**
   - Bloque **T-13–T-17** completo: cada tarea tiene objetivo, qué/por qué, comprobación, evidencia, coste y estimación (`tasks.md:463-619`). Punto de parada tras T-17 (`tasks.md:618-619,62,708`). Cierre renumerado **T-18/T-19/T-20** con evidencias `t18-docs-ci.md`/`t19-prod.md`/`t20-close.md` (`tasks.md:623-689`), mapa actualizado (`tasks.md:91-98`), dependencias completas (`tasks.md:694-707`). La nota de renumeración aclara que las menciones históricas en evidencias/historial a T-13/T-14/T-15 equivalen a T-18/T-19/T-20 (`tasks.md:33-36`, `convergence.md:41-42`).
   - **Falla:** `spec.md` no renumeró las evidencias de RF-15/RF-16 (`spec.md:317` cita `evidence/t13-docs-ci.md`; `spec.md:330` cita `evidence/t15-close.md`), en contradicción con `convergence.md:63-64` y `tasks.md:647,688`.
   - **Falla:** `plan.md:249` conserva puntos de parada «tras T-04, T-08, T-12 y T-15», en contradicción con `tasks.md:62,708-709` (T-17 y T-20).
   - **Falla:** celdas **activas** de estado de `convergence.md` (no historial) siguen apuntando a la numeración antigua de cierre: `convergence.md:49` (RF-1 «para T-13»), `:50` (RF-2 «→ T-13»), `:55` (RF-7 «→ T-07/T-08»), `:57` (RF-9 «→ T-13/T-14»), `:58` (RF-10 «→ T-14/T-15»), `:59` (RF-11 «→ T-13/T-14»), `:61` (RF-13 «→ T-14/T-15»), `:62` (RF-14 «traspaso T-13/T-14/T-15»). Al existir ahora T-13/T-14/T-15 como tareas C2 distintas, las flechas son ambiguas/erróneas (deberían apuntar a T-17/T-18/T-19/T-20 según el caso).
   - **Falla menor:** `tasks.md:127` (cuerpo histórico de T-01) sigue diciendo «vídeo/demo en T-13/T-15» mientras `tasks.md:23`, `spec.md:52` y `plan.md:337` ya dicen T-18/T-20.
2. **RF-17 — CUMPLE (con reservas de presupuesto).**
   - Redacción EARS completa en `spec.md:332-349` («Cuando se evalúe… deberá… y no deberá promover ni publicar…»), con comandos verificables previstos (eval/retrieval/site) y evidencias `t13-quality-eval.md`…`t17-gate-dev.md`.
   - Fila RF-17 en `convergence.md:65` en `Pendiente` con motivo, comandos y evidencias coherentes con `spec.md:343-349` y con el mapa `tasks.md:91-95`.
   - Coherencia con RF-5/RF-7/RF-9/RF-13/RF-15/RF-16: reutiliza los comandos/filtros de RF-5/RF-13 (`retrieval`, `site`) y los amplía; RF-15/RF-16 son los únicos con referencias obsoletas en `spec.md` (ver hallazgo).
   - Nota de registro de RF-17 en el validador presente en `tasks.md:487-490` y `convergence.md:65` («registro en el validador de convergencia en T-13»). Verificado que los identificadores citados existen: `DEFAULT_REQUIRED_RFS` en `databricks_notebooks/cv_recommender/convergence.py:7` (hoy `range(1, 17)`) y `required_rfs` en `databricks_notebooks/cv_recommender/config/contract_v1.json:231-247` (hoy hasta `RF-16`). Hoy `convergence --check` informa de 16 RF, como es esperable antes de T-13.
3. **Presupuesto — NO CUMPLE.**
   - El techo parcial del bloque C2 se declara **0,85 €** pero sus techos por tarea suman **0,90 €**: T-13 ≤0,30 € (`tasks.md:500`) + T-17 ≤0,60 € (`tasks.md:599,615`). Repetido en `tasks.md:460-461`, `plan.md:300`, `convergence.md:64` y `convergence.md:480,484,490`.
   - La tabla de techos suma 0,70 + 0,05 + 0,85 + 0,40 = 2,00 € (`tasks.md:726`, `plan.md:304`, `convergence.md:490`), pero con los techos por tarea reales sería 0,70 + 0,05 + 0,90 + 0,40 = **2,05 € > techo global ≤ 2 €**. Hay que corregir una de las cifras (T-13, T-17 o techo del bloque) para que la suma cuadre con el techo global.
   - Las estimaciones tampoco cuadran entre sí: el bloque se estima ~0,30–0,55 € (`plan.md:300`, `tasks.md:722`) mientras las tareas suman ~0,15–0,25 € (T-13, `tasks.md:501`) + ~0,25–0,50 € (T-17, `tasks.md:616`) = ~0,40–0,75 €; y el total ~1,2–1,6 € (`plan.md:304`, `tasks.md:726`) no se deriva de las cifras declaradas (con el resumen daría ~0,99–1,34 €; con las tareas ~1,09–1,54 €).
   - Consumido ~0,443 € y quedan ~1,557 € del techo (`tasks.md:41-43`): la resta 2,00 − 0,443 = 1,557 es correcta, pero depende de que el techo de C2 sea realmente 0,85 €.
   - Lo demás es coherente: gasto T-07/T-08 ~0,443 € con factura real `[NO VERIFICADO]`, runs dev C2 con petición explícita de la persona y registro en `docs/costs.md` (`plan.md:344-345`, `tasks.md:37-39,711-712`, `convergence.md:42-43`), T-19 prod con aprobación explícita (`spec.md:322-323`, `tasks.md:650-671`, `plan.md:301`). Salvedad: `spec.md` no repite la regla de petición explícita para los runs dev de C2.
4. **Alcance — CUMPLE.**
   - Solo se modificaron los 4 ficheros de `specs/017-CV-Recommender/` indicados; sin cambios en código, `AGENTS.md`, `docs/`, workflows ni en el cuerpo de T-01–T-12 (solo mapa, convenciones y renumeración del cierre).
   - Nada fuera del techo ni contra la constitución: sin servicios de pago nuevos (sin Vector Search/Serving), sin red en tareas offline, sin nuevas dependencias (stdlib/`numpy` aprobado, `pdf.js` ya vendorizado), privacidad preservada (fixture real solo agregados/perfiles estructurados pseudonimizados, sin título/empresa/URL/descripción; «nunca `description_clean`, texto libre, PII ni secretos»), «sin cajas negras» y configs versionadas con rollback a `v1`.
   - Las métricas citadas del gate (4/8, `0.771111`/`0.178286`/`0.625163`/`0.63648`) y el descarte 23/2000 por `job_id` de 9 dígitos están respaldados en `evidence/t07-publish.md:300,332-344` y `evidence/t08-monitor.md:403-413`; no son cifras inventadas.
5. **Estado del repo — CUMPLE.** Los 5 comandos pedidos salen como se espera (ver tabla). `convergence --check` rc=0 con 16 RF (RF-17 pendiente de registro en T-13), `validate` rc=0, 41 tests de contrato en verde, `git diff --check` rc=0, `git status --short` solo con los 4 ficheros de spec.

## Hallazgos

- **BLOQUEANTE — `specs/017-CV-Recommender/tasks.md:460-461,500,599,615,722,726`; `specs/017-CV-Recommender/plan.md:300,304`; `specs/017-CV-Recommender/convergence.md:42-43,64,480,484,490`** — techo parcial C2 declarado 0,85 € frente a T-13 ≤0,30 € + T-17 ≤0,60 € = 0,90 €; la suma de techos parciales sería 2,05 € y no 2,00 €, incumpliendo el techo global ≤ 2 €; además el esperado del bloque (~0,30–0,55 €) no coincide con la suma de estimaciones por tarea (~0,40–0,75 €) ni el total ~1,2–1,6 € con las cifras declaradas.
- **MAYOR — `specs/017-CV-Recommender/spec.md:317` y `spec.md:330`** — RF-15 cita `evidence/t13-docs-ci.md` y RF-16 cita `evidence/t15-close.md`; según `tasks.md:647,688` y `convergence.md:63-64` deben ser `evidence/t18-docs-ci.md` y `evidence/t20-close.md` (criterios de aceptación apuntando a evidencias de la numeración antigua y con colisión con las nuevas T-13/T-15).
- **MAYOR — `specs/017-CV-Recommender/plan.md:249`** — puntos de parada «tras T-04, T-08, T-12 y T-15»; contradice `tasks.md:62,708-709` (tras T-04, T-08, T-12, T-17 y T-20).
- **MAYOR — `specs/017-CV-Recommender/convergence.md:49,50,55,57,58,59,61,62`** — celdas activas de la matriz (no historial) con flechas a la numeración antigua de cierre (`T-13`, `T-13/T-14`, `T-14/T-15`, `T-13/T-14/T-15`, `T-07/T-08`); ahora son ambiguas porque T-13/T-14/T-15 designan tareas C2 (auditoría/corpus/ranking) y deben redirigirse a las tareas nuevas que corresponden (T-17 dev, T-18 docs/CI, T-19 prod, T-20 cierre); no basta la nota de renumeración porque estas celdas no son históricas.
- **MENOR — `specs/017-CV-Recommender/tasks.md:127`** — el cuerpo completado de T-01 sigue citando «vídeo/demo en T-13/T-15»; `tasks.md:23`, `spec.md:52` y `plan.md:337` ya lo pasaron a T-18/T-20.
- **MENOR — `specs/017-CV-Recommender/spec.md:53-64`** — no explicita que los runs de dev del bloque C2 requieren petición explícita de la persona y su registro en `docs/costs.md`; sí aparece en `plan.md:344-345`, `tasks.md:37-39,711-712` y `convergence.md:42-43`. Añadirlo en la nota de ampliación de `spec.md` cierra la coherencia entre los tres documentos.
- **MENOR — `specs/017-CV-Recommender/tasks.md:467-477,493-499`** — T-13 pide «1 run dev de auditoría» y menciona `warehouses list` `STOPPED` pero no indica el comando concreto del run ni del bundle/tarea (`only: ["Build_CV_Recommender"]` y parámetros), ni dónde se emite/recoge el informe saneado; T-17 sí lo detalla (`tasks.md:597-599`). Para un ingeniero junior conviene concretarlo como en T-17.
- **INFO — `specs/017-CV-Recommender/convergence.md:65`** — la fila RF-17 existe en la matriz pero `cli.py convergence --check` informa de `16 RF` y la ignora hasta que T-13 actualice `convergence.py`/`contract_v1.json`/tests (`tasks.md:487-490`). Es el comportamiento esperado y documentado; `--require-green` (cierre) no se ejecutó por no ser gate de esta revisión.
- **INFO — `specs/017-CV-Recommender/spec.md:343-345`** — los comandos de RF-17 usan filtros `-k` (`real or diagnostics or split or leakage`, etc.) cuyos tests se crearán en T-13–T-16; no se ejecutaron en esta revisión (RF-17 en `Pendiente`).
- **INFO — `specs/017-CV-Recommender/tasks.md:592-596`** — la regla «no rebajar umbrales cosméticamente» queda como justificación documental y tests de validación de umbrales/gate; sería bueno que `evidence/t17-gate-dev.md` incluya tabla base vs v2 para hacerla auditable.

## Cambios de los que debo enterarme

- **Colisión de numeración:** desde esta ampliación, **T-13/T-14/T-15** son tareas C2 nuevas y el cierre anterior pasa a **T-18/T-19/T-20** con evidencias `t18-docs-ci.md`/`t19-prod.md`/`t20-close.md` (`tasks.md:26-39`, `convergence.md:37-42`). Toda mención histórica en `evidence/`, `evidence.md` y el historial de `convergence.md` a T-13/T-14/T-15 debe leerse como T-18/T-19/T-20; las referencias **activas** deben corregirse (ver hallazgos).
- **Nuevo RF-17 y criterio 6 de aceptación:** se añade un séptimo criterio (el anterior 6 pasa a 7) (`spec.md:373-380`). RF-17 exige evaluación realista sin fuga, banco v2, configs versionadas con split dev/validación, paridad JS exacta y gate en dev con umbrales v2 justificados.
- **El validador de convergencia aún no exige RF-17:** `convergence.py:7` y `contract_v1.json:231-247` requieren RF-1..RF-16; T-13 los actualizará a RF-1..RF-17 y la fila RF-17 se ignorará hasta entonces (por eso `convergence --check` dice 16 RF con rc=0).
- **Contratos y ficheros nuevos previstos:** `fixtures/real_corpus/` (agregados + fixture determinista pseudonimizado, sin título/empresa/URL/descripción), nueva versión del reporte de `evaluate.py` evaluando por `retrieval.retrieve`+`ranking.rerank`, `bank_version=synthetic_cvs_v2`, `config/thresholds_v2.json` (y `publish_v2` si aplica) conservando v1 para rollback, exención acotada del escáner para `job_id` de 9 dígitos, política de selección de corpus con techo de artefacto ≤ 2 MiB, `taxonomy_version` v2 si el diagnóstico lo justifica, y regeneración de `engine.js`/`engine_config.js`, `site_golden/`/`golden.json` y fixtures de artefacto.
- **Presupuesto:** consumido ~0,443 € (T-07/T-08, factura real `[NO VERIFICADO]`), quedan ~1,557 € de 2,00 €; techos parciales 0,70 (B) + 0,05 (LLM opcional) + 0,85 (C2, con la errata aritmética señalada) + 0,40 (prod T-19) = 2,00 €; esperado ~1,2–1,6 €.
- **Dependencias/puntos de parada:** cadena T-01→…→T-20; paradas obligatorias tras T-04, T-08, T-12, **T-17** y **T-20**; runs dev C2 y prod T-19 con aprobación/petición explícita; `AGENTS.md` y prod con aprobación previa.

## Fallos y riesgos

**Hechos verificados:**
- Los 4 ficheros modificados son solo documentación de spec; el resto del repo intacto.
- Comandos de estado del repo en verde (rc=0; 41 tests de contrato; `git diff --check` rc=0).
- Cifras del gate (4/8 métricas, valores) y descarte 23/2000 respaldados en `evidence/t07-publish.md:300,332-344` y `evidence/t08-monitor.md:403-413`.
- Identificadores `DEFAULT_REQUIRED_RFS` (`convergence.py:7`) y `required_rfs` (`contract_v1.json:231-247`) existen y hoy llegan a RF-16.
- Las evidencias citadas por RF-15/RF-16 en `convergence.md` y `tasks.md` son `t18-docs-ci.md`/`t19-prod.md`/`t20-close.md`, mientras `spec.md` conserva las antiguas.

**Suposiciones / riesgos (no verificados):**
- Las estimaciones de coste de T-13 (~0,15–0,25 €) y T-17 (~0,25–0,50 €) y la duración/coste reales de los runs dev C2 son proyecciones; no se ejecutó nada ni se consultó `docs/costs.md` real.
- El presupuesto con la errata aritmética permitiría hasta 2,05 € de techos parciales si no se corrige; riesgo de superar el techo global ≤ 2 €.
- T-14/T-15/T-16 cambian taxonomía, corpus, configs y fixtures dorados: riesgo de romper hashes/EOL de fixtures (precedente documentado en T-11) y de acercarse al límite de 2 MiB del artefacto; la evidencia y los tests de T-16 deben cubrirlo.
- T-17 podría no lograr `promoted` con los candidatos v2; el plan contempla diagnosticar y corregir dentro del bloque con petición explícita y parada si se amenaza el techo, pero el coste de iteraciones adicionales no está acotado más allá de ≤ 0,60 €.
- La regla anti-maquillaje de umbrales es declarativa (revisión documental), no un test automático; conviene evidence con tabla base vs v2.

## Qué no se pudo comprobar (`[NO VERIFICADO]`)

- Ejecuciones reales de dev/prod, `databricks bundle validate/deploy/run`, `databricks warehouses list` y estado `STOPPED`: no hay red/CLI Databricks en esta revisión. La afirmación de `warehouses list STOPPED` en T-13/T-17 es un procedimiento, no un resultado.
- Coste real/factura (`docs/costs.md`, Azure/Account Console): `[NO VERIFICADO]` en los propios documentos; no se comprobó.
- Tests y comandos de RF-17 (`test_cv_recommender_eval.py -k "real or diagnostics or split or leakage"`, etc.): los tests correspondientes se crearán en T-13–T-16; no existen aún y no se ejecutaron (RF-17 en `Pendiente`). No se ejecutó `node --test` ni `test_cv_recommender_site.py` (fuera del alcance del diff de documentación).
- Suite completa `python -m pytest databricks_notebooks/tests -q`: no ejecutada (gate de spec en T-18/T-20; además hay timeout/fallos preexistentes documentados en `evidence/t10-cli.md`).
- `convergence --check --require-green`: no ejecutado (gate de cierre T-20; con RF-15/RF-16 `En curso` y RF-17 `Pendiente` daría rc=1 como es esperado).
- La afirmación «0 € en T-09–T-12» se toma de los documentos/evidencia existentes; no se auditaron los runs (no hay rastro local ejecutable en esta revisión).

## Resumen final

La ampliación de la spec 017 es completa en contenido y bien ejecutable, con RF-17 bien redactado, tareas C2 claras y cierre renumerado de forma consistente en `tasks.md`/`convergence.md`. **Veredicto: NO PASA** por: (1) **BLOQUEANTE** de presupuesto —techos por tarea 0,30 + 0,60 = 0,90 € no cuadran con el techo del bloque 0,85 € ni con el global ≤ 2 € (suma real 2,05 €), y estimaciones incoherentes—; y (2) **3 hallazgos MAYOR** de referencias activas a la numeración antigua (`spec.md:317,330`, `plan.md:249`, celdas de estado en `convergence.md:49-62`). Corregidas esas cifras y referencias (más 3 `MENOR` y 3 `INFO` recomendados), la ampliación sería apta para commit. `convergence --check` rc=0 (16 RF, RF-17 pendiente de registro en T-13), `validate` rc=0, 41 tests de contrato en verde y `git diff --check` rc=0.
## Ronda de delta

- **Fecha:** 2026-12-31.
- **Alcance:** delta de correcciones sobre `specs/017-CV-Recommender/{spec.md,plan.md,tasks.md,convergence.md}` en el worktree `talent-market-lens-017` (rama `spec/017-cv-recommender`, HEAD `20952dc`, cambios sin commit). Sin red, sin CLI Databricks y sin commit; solo lectura y comandos locales. Este informe se añade al final de `verifier-spec-expansion.md`.

### Comandos ejecutados y resultados literales

| Comando | Resultado |
|---|---|
| `git status --short` | ` M specs/017-CV-Recommender/convergence.md`, ` M specs/017-CV-Recommender/plan.md`, ` M specs/017-CV-Recommender/spec.md`, ` M specs/017-CV-Recommender/tasks.md`, `?? specs/017-CV-Recommender/verifier-spec-expansion.md` (solo los 4 ficheros de spec + este informe) |
| `git diff --stat` | `4 files changed, 360 insertions(+), 56 deletions(-)` (solo `specs/017-CV-Recommender/{convergence,plan,spec,tasks}.md`) |
| `git diff --check` | rc=0 (solo avisos `LF will be replaced by CRLF` por `core.autocrlf`; sin errores de whitespace) |
| `python databricks_notebooks/cv_recommender/cli.py convergence --check specs/017-CV-Recommender/convergence.md` | rc=0 — `Matriz de convergencia válida: 16 RF (En curso=7, Pendiente=1, Verde=8).` |
| `python databricks_notebooks/cv_recommender/cli.py validate --config-dir databricks_notebooks/cv_recommender` | rc=0 — `Contrato válido: schema_version=1, artifact_max_bytes=2097152, meta_max_bytes=65536, ops=ops.recommender_runs; 1 fixture(s) o artefacto(s) validado(s).` |
| `python -m pytest databricks_notebooks/tests/test_cv_recommender_contract.py -q` | rc=0 — `41 passed in 0.92s` |

### Comprobación de cada hallazgo anterior

1. **BLOQUEANTE de presupuesto — CORREGIDO.** Techo del bloque C2 0,85 € = T-13 ≤0,30 € + T-17 ≤0,55 € (`tasks.md:460-461,508,623`; `plan.md:300`; `convergence.md:64,480,484`). Suma de techos parciales 0,70 + 0,05 + 0,85 + 0,40 = 2,00 € (`plan.md:304`; `tasks.md:725-734`; `convergence.md:490`). Estimaciones coherentes: T-13 ~0,15–0,25 € (`tasks.md:509`) + T-17 ~0,25–0,45 € (`tasks.md:624`) = ~0,40–0,70 € (`tasks.md:730`, `plan.md:300`); total ~1,1–1,5 € = 0,443 medidos + 0,40–0,70 + 0,25–0,35 = 1,093–1,493 € (`plan.md:299-304`, `tasks.md:734`, `spec.md:59`, `convergence.md:43,491`). Consumido ~0,443 € y restante ~1,557 € = 2,00 − 0,443 (`tasks.md:41-43`) correctos.
2. **MAYOR `spec.md` RF-15/RF-16 — CORREGIDO.** RF-15 cita `evidence/t18-docs-ci.md` (`spec.md:320`) y RF-16 cita `docs/costs.md` y `evidence/t20-close.md` (`spec.md:333`), en línea con `tasks.md:655,689` y `convergence.md:63-64`.
3. **MAYOR `plan.md` puntos de parada — CORREGIDO.** `plan.md:249` dice «tras T-04, T-08, T-12, T-17 y T-20», en línea con `tasks.md:62,716-717`.
4. **MAYOR celdas activas de `convergence.md` — CORREGIDO PARCIALMENTE.** Actualizadas RF-1 (`T-18`, línea 49), RF-2 (`T-17/T-19`, línea 50), RF-5 y RF-6 (`T-13–T-17`, líneas 53-54), RF-9 (`T-18` y `T-17/T-19`, línea 57), RF-10 (`T-19/T-20`, línea 58), RF-11 (`T-17/T-19`, línea 59), RF-12 (`T-18`, línea 60), RF-13 (`T-19/T-20`, línea 61), RF-14 (`T-18/T-19/T-20`, línea 62), RF-15 (`evidence/t18-docs-ci.md`, línea 63) y RF-16 (`evidence/t19-prod.md`/`evidence/t20-close.md` y `T-17/T-19/T-20`, línea 64). **Falta** la fila RF-7 (`convergence.md:55`), que sigue con «→ T-07/T-08» para «calibración definitiva de umbrales» (ver hallazgo).
5. **MENOR `tasks.md` vídeo/demo — CORREGIDO.** `tasks.md:23,126-127` ya dicen T-18/T-20 (coherente con `spec.md:52` y `plan.md:337`).
6. **MENOR `spec.md` ampliación (petición explícita y `docs/costs.md`) — CORREGIDO.** `spec.md:60-62`: «Los runs de dev del bloque C2 (T-13 y T-17) se ejecutan con petición explícita de la persona y su coste se anota en `docs/costs.md` (factura real `[NO VERIFICADO]`)».
7. **MENOR T-13 comando y destino — CORREGIDO.** `tasks.md:476-485` concreta `databricks warehouses list --profile vs_code -o json` (`STOPPED` antes/después), `databricks bundle validate/deploy -t dev --profile vs_code`, `databricks jobs run-now --profile vs_code -o json --json @<json>` con `only: ["Build_CV_Recommender"]` (1 run, ≤0,30 €) y salida saneada en `evidence/t13-quality-eval.md` + fixture en `fixtures/real_corpus/`.
8. **INFO validador RF-17 — sin cambio, comportamiento esperado.** `convergence --check` sigue informando de 16 RF; `tasks.md:495-498` mantiene la actualización de `convergence.py`/`contract_v1.json`/tests y la fila RF-17 en T-13.

### Criterio por criterio (delta)

1. **Presupuesto — CUMPLE.** Ver punto 1 anterior: techos por tarea = techo de bloque = 0,85 €; suma de techos parciales = 2,00 € ≤ techo global; estimaciones por tarea = bloque (~0,40–0,70 €) y total (~1,1–1,5 €) coherentes con lo consumido (~0,443 €) y lo restante (~1,557 €) en `spec.md`, `plan.md`, `tasks.md` y `convergence.md` (incluido el asiento de ampliación del historial, `convergence.md:473-494`).
2. **Referencias activas — NO CUMPLE.** `spec.md`, `plan.md` y todas las celdas activas de `convergence.md` están corregidas salvo la fila RF-7 (`convergence.md:55`).
3. **MENOR — CUMPLE.** Vídeo/demo T-18/T-20 (`tasks.md:23,126-127`; `spec.md:52`; `plan.md:337`); ampliación en `spec.md:53-62` con petición explícita y registro en `docs/costs.md`; T-13 con comando concreto y destino saneado (`tasks.md:476-485`).
4. **Alcance y estado del repo — CUMPLE.** Solo se modifican los 4 ficheros indicados de `specs/017-CV-Recommender/` (más este informe); sin cambios en código, `AGENTS.md`, `docs/` ni workflows (`git status --short`, `git diff --stat`). `convergence --check` rc=0 (`16 RF`, RF-17 pendiente de registro en T-13), `validate` rc=0, 41 tests de contrato en verde, `git diff --check` rc=0.
5. **Constitución y secretos — CUMPLE.** Cambios solo documentales de spec; sin dependencias nuevas, servicios de pago ni red; privacidad preservada (fixture real solo agregados/perfiles estructurados pseudonimizados, «nunca `description_clean`, texto libre, PII ni secretos»); sin secretos, tokens ni credenciales en el diff.

### Hallazgos nuevos / residuales

- **MAYOR — `specs/017-CV-Recommender/convergence.md:55`** — la fila activa RF-7 mantiene «métricas con export real y calibración definitiva de umbrales `[NO VERIFICADO]` → T-07/T-08»; T-07/T-08 están cerradas y su gate fue rechazado (4/8), por lo que la calibración definitiva corresponde a T-17 y las métricas reales a T-13–T-17 (`tasks.md:91,95,502-507,600-624`, `spec.md:335-352`). Es la línea del MAYOR anterior que quedó sin corregir.
- **MENOR — `specs/017-CV-Recommender/convergence.md:491-492`** — el asiento de historial de la ampliación dice «Matriz: nueva fila RF-17 en `Pendiente`; RF-15/RF-16 actualizadas con las nuevas rutas de evidencia; resto sin cambio», pero el delta también actualizó las celdas activas de RF-1, RF-2, RF-9, RF-10, RF-11, RF-12, RF-13 y RF-14 (`convergence.md:49,50,57-62`); el asiento debe reflejar el estado final que se commitea.
- **INFO — `specs/017-CV-Recommender/convergence.md:52`** — la fila RF-4 mantiene `[NO VERIFICADO] → T-05/T-07` con ambas tareas ya cerradas (deuda preexistente, no introducida por este delta; no figuraba en los hallazgos previos).
- **INFO — `specs/017-CV-Recommender/tasks.md:480-481`** — `databricks jobs run-now --profile vs_code -o json --json @<json>` no explicita el `job_id`/nombre del job ni el contenido del JSON; como procedimiento previsto es suficiente, pero convendría concretarlo como en T-17 (`tasks.md:606-607`).
- **INFO — `specs/017-CV-Recommender/spec.md:298`** — el comando de RF-13 omite `or pdf` frente a `convergence.md:61` y `tasks.md:422` (preexistente, fuera del delta).

### Veredicto de la ronda de delta: **NO PASA**

El BLOQUEANTE de presupuesto, los MAYOR de `spec.md`/`plan.md` y la mayor parte de las celdas de `convergence.md` están corregidos y son aritméticamente coherentes; los 3 `MENOR` están corregidos y los comandos de estado salen en verde (`convergence --check` rc=0, `validate` rc=0, 41 passed, `git diff --check` rc=0, solo 4 ficheros de spec modificados). Queda **1 `MAYOR`** (fila RF-7 de `convergence.md:55` con flecha obsoleta `→ T-07/T-08` en la calibración definitiva de umbrales) y **1 `MENOR`** (asiento de historial `convergence.md:491-492` desactualizado). Corregidas esas dos líneas, la ampliación sería apta para commit.

## Ronda de delta final

- **Fecha:** 2026-12-31.
- **Worktree/rama/HEAD:** `talent-market-lens-017`, rama `spec/017-cv-recommender`, HEAD `20952dc` (sin commit nuevo; delta sin commit sobre `specs/017-CV-Recommender/{spec.md,plan.md,tasks.md,convergence.md}`). Sin red, sin CLI Databricks, sin commit y sin modificar c?digo; solo lectura, comandos locales y este informe.

### Comandos ejecutados y resultados literales

| Comando | Resultado |
|---|---|
| `git status --short` | ` M specs/017-CV-Recommender/convergence.md`, ` M specs/017-CV-Recommender/plan.md`, ` M specs/017-CV-Recommender/spec.md`, ` M specs/017-CV-Recommender/tasks.md`, `?? specs/017-CV-Recommender/verifier-spec-expansion.md` (solo los 4 ficheros de spec + este informe) |
| `git diff --stat` | `4 files changed, 366 insertions(+), 57 deletions(-)` (solo `specs/017-CV-Recommender/{convergence,plan,spec,tasks}.md`) |
| `git diff --name-only` | `specs/017-CV-Recommender/convergence.md`, `specs/017-CV-Recommender/plan.md`, `specs/017-CV-Recommender/spec.md`, `specs/017-CV-Recommender/tasks.md` |
| `git diff --check` | rc=0 (solo avisos `LF will be replaced by CRLF` por `core.autocrlf`; sin errores de whitespace) |
| `python databricks_notebooks/cv_recommender/cli.py convergence --check specs/017-CV-Recommender/convergence.md` | rc=0 ? `Matriz de convergencia v?lida: 16 RF (En curso=7, Pendiente=1, Verde=8).` |
| `python databricks_notebooks/cv_recommender/cli.py validate --config-dir databricks_notebooks/cv_recommender` | rc=0 ? `Contrato v?lido: schema_version=1, artifact_max_bytes=2097152, meta_max_bytes=65536, ops=ops.recommender_runs; 1 fixture(s) o artefacto(s) validado(s).` |
| `python -m pytest databricks_notebooks/tests/test_cv_recommender_contract.py -q` | rc=0 ? `41 passed in 0.94s` |

### Comprobaci?n de los 2 hallazgos de la ronda de delta anterior

1. **MAYOR `convergence.md:55` (fila activa RF-7) ? CORREGIDO.** La fila RF-7 dice ahora ?m?tricas con export real y calibraci?n definitiva de umbrales `[NO VERIFICADO]` ? T-13?T-17 (umbrales v2 en T-17); T-09: ...? (`convergence.md:55`); ya no apunta a T-07/T-08 para la calibraci?n definitiva. El estado sigue siendo `Verde` (comprobado contra `git show HEAD:specs/017-CV-Recommender/convergence.md`: etiqueta de estado id?ntica; el delta solo cambia la flecha). Coherente con `tasks.md:91,95,497-500,602-606` y `spec.md:335-352`.
2. **MENOR `convergence.md:491-495` (asiento de historial) ? CORREGIDO.** El asiento de ampliaci?n dice ahora: ?Matriz: nueva fila RF-17 en `Pendiente`; celdas activas de RF-1, RF-2, RF-5, RF-6, RF-7, RF-9 a RF-14 actualizadas para apuntar a los nuevos T-13?T-17/T-17/T-18/T-19/T-20 (sin flechas ambiguas a la numeraci?n antigua), y RF-15/RF-16 con las nuevas rutas de evidencia; estados sin cambio? (`convergence.md:491-495`). Contrastado con el diff real (`git diff` de la matriz): las celdas activas de RF-1 (`T-18`), RF-2 (`T-17/T-19`), RF-5 y RF-6 (`T-13?T-17`), RF-7 (`T-13?T-17 (umbrales v2 en T-17)`), RF-9 (`T-18` y `T-17/T-19`), RF-10 (`T-19/T-20`), RF-11 (`T-17/T-19`), RF-12 (`T-18`), RF-13 (`T-19/T-20`) y RF-14 (`T-18/T-19/T-20`) est?n actualizadas; RF-15 pasa a `evidence/t18-docs-ci.md` y RF-16 a `docs/costs.md`, `evidence/t08-monitor.md`, `evidence/t19-prod.md`, `evidence/t20-close.md`; la fila RF-17 existe como nueva en `Pendiente`. Comparando la etiqueta de estado de cada fila RF-1..RF-16 con `HEAD` mediante script local: todas las etiquetas son id?nticas (`Verde`/`En curso`/`Pendiente` sin cambio) y RF-17 es la ?nica nueva (`Pendiente`). El asiento refleja el estado final del commit.

### Comprobaci?n de los puntos del encargo

1. **Fila activa RF-7 (`convergence.md:55`):** calibraci?n definitiva y m?tricas reales apuntan a `T-13?T-17 (umbrales v2 en T-17)` y no a T-07/T-08; estado `Verde` sin cambio. **CUMPLE.**
2. **Asiento de historial de la ampliaci?n (`convergence.md:473-497`, en particular `:491-495`):** fila RF-17 nueva, celdas activas de RF-1, RF-2, RF-5, RF-6, RF-7, RF-9?RF-14 actualizadas, RF-15/RF-16 con nuevas rutas de evidencia, estados sin cambio. **CUMPLE.**
3. **`tasks.md` T-13 concreta el `job_id` del job desplegado:** `tasks.md:480-482` indica `databricks jobs run-now --profile vs_code -o json --json @<json>` ?con el `job_id` del job desplegado (`databricks bundle summary -t dev --profile vs_code`)? y `only: ["Build_CV_Recommender"]`; no inventa nombres de job. **CUMPLE.**
4. **Alcance y estado del repo:** solo se modifican los 4 ficheros de `specs/017-CV-Recommender/` (m?s este informe); sin cambios en c?digo, `AGENTS.md`, `docs/`, workflows ni otras rutas (`git status --short`, `git diff --name-only`). `convergence --check` rc=0 (`16 RF`, RF-17 pendiente de registro en T-13), `validate` rc=0, `41 passed`, `git diff --check` rc=0. **CUMPLE.**

### Hallazgos

- Sin hallazgos nuevos `BLOQUEANTE`, `MAYOR` ni `MENOR` en este delta.
- **INFO (preexistente, fuera del delta) ? `specs/017-CV-Recommender/convergence.md:52`** ? la fila RF-4 mantiene `[NO VERIFICADO] ? T-05/T-07` con ambas tareas cerradas (deuda previa ya se?alada como INFO). No bloquea.
- **INFO (preexistente, fuera del delta) ? `specs/017-CV-Recommender/spec.md:298`** ? el comando de RF-13 omite `or pdf` frente a `convergence.md:61` y `tasks.md:422`. No bloquea y no pertenece a este delta.

### Veredicto de la ronda de delta final: **PASA**

Los 2 hallazgos de la ronda de delta (1 `MAYOR` en RF-7 y 1 `MENOR` en el asiento de historial) est?n corregidos y verificados contra el contenido actual y el diff; el `BLOQUEANTE` y los hallazgos restantes de rondas anteriores ya se hab?an corregido y siguen correctos; los 4 puntos del encargo se cumplen; no hay hallazgos nuevos `BLOQUEANTE`/`MAYOR`/`MENOR`. Comandos de estado en verde: `convergence --check` rc=0 (`16 RF`, RF-17 se registra en T-13 como est? previsto), `validate` rc=0, `41 passed`, `git diff --check` rc=0 y solo los 4 ficheros de spec modificados (m?s este informe). La ampliaci?n es apta para commit. Queda `[NO VERIFICADO]` lo ya se?alado en rondas previas (runs reales dev/prod, CLI Databricks, factura real y gates de cierre), fuera del alcance de esta verificaci?n documental.
