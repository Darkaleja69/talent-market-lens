# T-11 — Documentación, tests, convergencia y cierre (parte documental/offline)

- **Fecha:** 2026-12-20
- **Rama / worktree:** `spec/016-genie-ontology` · `talent-market-lens-016`
- **Alcance:** cierre documental y offline de T-11: actualización de
  `docs/RUNBOOK.md` (§9.12, paso manual consolidado), `docs/DATA_SOURCES.md`
  (§5.3), `docs/costs.md` (método corregido y entradas T-10/T-11),
  `databricks_notebooks/tests/test_genie_ontology_docs.py` (tests de
  documentación, coste y convergencia con `--require-green`),
  `specs/016-Genie-Ontology/convergence.md` (RF-1..RF-14 en verde salvo RF-12
  en `Desviación aprobada`), `tasks.md` (T-01..T-11 marcadas), `evidence.md` y
  esta evidencia. Sin red, sin CLI de Databricks, sin despertar el SQL
  warehouse y sin deploy.
- **Coste:** **0 €** en T-11 (sin runs ni ventanas SQL; factura real
  `[NO VERIFICADO]`). **Cierre acumulado de la spec 016:** **~2,27 € de 2 €**
  con **Desviación aprobada** de la persona (2026-12-19): **4/3 ventanas SQL**
  (T-06 #1, T-09 #2, T-10 #3 y la 4.ª ventana de T-10), techo superado en
  ~0,27 €; factura real DBU/Azure y Account Console **`[NO VERIFICADO]`**.
- **SQL warehouse:** `STOPPED` (`num_clusters=0`) verificado tras el cierre
  (2026-12-19); no se despertó en esta ronda.

## 1. Cambios documentales de T-11

- **`docs/RUNBOOK.md` (§9.12):** paso manual consolidado tras cambios de
  metric views, agente, 3 Pages o dominio aprobado: render+validate offline
  (con `cli.py agents`), `bundle validate`/`deploy`/`run` dev y prod con
  aprobación explícita, verificación REST/CLI de solo lectura y
  `ddl --dry-run` (`0 changes`), más reglas de ventanas SQL y presupuesto
  (≤ 2 €, máximo 3 ventanas, `STOPPED` antes/después y registro en
  `docs/costs.md`). No duplica fuentes de verdad.
- **`docs/DATA_SOURCES.md` (§5.3):** fuente única de la ontología en
  `databricks_notebooks/genie_ontology/` (6 metric views JSON/YAML 1.1,
  certificación, dominio aprobado y 3 Pages, agente `talent_market_lens` en
  dev/prod, benchmark) y `system.certification_status = certified`; remite al
  `README.md` del módulo, a la spec 016 y a `docs/ai/governance.md`.
- **`docs/costs.md` (Spec 016):** método corregido (T-05: 0 SQL warehouse; 4
  ventanas SQL de la spec, con la 4.ª como Desviación aprobada) y entradas
  T-10 y T-11; cierre acumulado ~2,27 € de 2 € con Desviación aprobada.
- **`databricks_notebooks/tests/test_genie_ontology_docs.py`:** 8 tests de
  vídeo (T-10) + 4 tests de documentación, coste y convergencia (T-11); el
  test de convergencia valida también `require_green=True` y la presencia de
  `Desviación aprobada`; 12 passed.
- **`specs/016-Genie-Ontology/convergence.md`:** matriz RF-1..RF-14 con
  evidencia y estado de cierre (13 `Verde` y RF-12 `Desviación aprobada`),
  párrafo de actualización T-10/T-11 y fila de verificación de T-10 en el
  historial.
- **`specs/016-Genie-Ontology/tasks.md`:** T-01..T-11 marcadas `[x]`.

## 2. Comandos y resultados (offline)

| Comando | Resultado |
|---|---|
| `python -m pytest databricks_notebooks/tests/test_genie_ontology_docs.py -q` | **12 passed** (0,53 s) |
| `python -m pytest databricks_notebooks/tests/test_genie_ontology_docs.py -q -k "costs or convergence"` | **2 passed**, 10 deselected (0,46 s) |
| `python databricks_notebooks/genie_ontology/cli.py convergence --check specs/016-Genie-Ontology/convergence.md` | **rc=0**; `Convergencia válida: 14/14 RF con comando, evidencia y estado`; `rows=14`, `missing=[]`, `invalid=[]`, `by_status={Verde: 13, Desviación aprobada: 1}`, `require_green=false`, `ok=true` |
| `python databricks_notebooks/genie_ontology/cli.py convergence --check specs/016-Genie-Ontology/convergence.md --require-green` | **rc=0**; `rows=14`, `missing=[]`, `invalid=[]`, `by_status={Verde: 13, Desviación aprobada: 1}`, `require_green=true`, `ok=true` |
| `python databricks_notebooks/genie_ontology/cli.py validate --config-dir databricks_notebooks/genie_ontology` | **rc=0**; `ok=true`, `errors=[]`, `warnings=[]`, `pendientes: ninguna`; 6 metric views, 16 preguntas, 1 dominio, 3 Pages, agente `talent_market_lens` con 17 objetos, 37 KPIs de paridad (`data_date 2026-12-16`) |
| `python databricks_notebooks/genie_ontology/cli.py render --check --config-dir databricks_notebooks/genie_ontology` | **rc=0**; `YAML versionado sincronizado: 6 fichero(s).` |
| `python databricks_notebooks/genie_ontology/cli.py agents --config-dir databricks_notebooks/genie_ontology --catalog all --check` | **rc=0**; `Espacios del agente sincronizados: 2 fichero(s).` |
| `python -m pytest databricks_notebooks/tests/test_genie_ontology_validate.py databricks_notebooks/tests/test_genie_ontology_ddl.py databricks_notebooks/tests/test_genie_ontology_agents.py databricks_notebooks/tests/test_genie_ontology_benchmark.py -q` | **183 passed** (40,27 s) |
| `python -m pytest databricks_notebooks/tests/test_catalog_metadata_docs.py -q` | **9 passed** (0,46 s) |
| `git diff --check` | **rc=0**, sin errores de whitespace |
| Escaneo local de privacidad (`model.PRIVACY_RULES`, `LOCAL_PATH_PATTERN`) de `convergence.md`, `evidence.md`, `tasks.md`, `evidence/t11-close.md` y `evidence/t10-video.md` | **0 coincidencias**; `FORBIDDEN_COLUMN_PATTERNS` 0 coincidencias en `convergence.md`, `evidence/t11-close.md` y `evidence/t10-video.md` (en `tasks.md:23` la mención preexistente está en la convención de evidencia); `docs/costs.md` limpio en la sección Spec 016 (el skip de teléfono de expresiones aritméticas históricas es el de `test_catalog_metadata_docs.py`) |

## 3. Cierre de la spec y revisión

- **RF-1..RF-14:** 13 filas en `Verde` y RF-12 en `Desviación aprobada`
  (aprobada por la persona el 2026-12-19: 4/3 ventanas y acumulado ~2,27 € >
  techo de 2 €; factura real `[NO VERIFICADO]`).
- **Evidencia relacionada:** `verifier-T-10.md` (PASA; 0 BLOQUEANTE/MAYOR/MENOR;
  5 INFO), `verifier-T-11-offline.md` (PASA CON CAMBIOS: 5 MENOR corregidos en
  esta ronda), `evidence/t10-video.md` (vídeo final v5, 79 s, prompts grabados,
  observados Python + SQL 113 / AWS 149, checklists completas).
- **Revisión:** `verifier-T-11.md` en contexto fresco (PASA; 0 BLOQUEANTE,
  0 MAYOR, 2 MENOR documentales corregidos y confirmados en re-verificación;
  INFO residuales no bloqueantes) y revisión final de la persona (petición de
  cierre de la spec el 2026-12-20).
