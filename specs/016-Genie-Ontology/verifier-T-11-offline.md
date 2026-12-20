# Verificación T-11 (parte offline) — Documentación, coste y convergencia (RF-12 / RF-14)

- **Fecha:** 2026-12-19
- **Verificador:** `verifier` en contexto fresco (solo lectura local y tests/CLI offline; sin red, sin CLI Databricks, sin `bundle`, sin REST vivo, sin SQL warehouse)
- **Rama / worktree:** `spec/016-genie-ontology` · `talent-market-lens-016`
- **Alcance:** parte offline de T-11: `docs/RUNBOOK.md` (§9.12, paso manual consolidado), `docs/DATA_SOURCES.md` (§5.3) y `databricks_notebooks/tests/test_genie_ontology_docs.py` (docstring ampliado + 4 tests nuevos de docs/coste/convergencia), contra RF-12 y RF-14 de `spec.md`, `tasks.md` (T-11), `plan.md` y `docs/constitution.md`.
- **Fuera de alcance (contexto pendiente de la ventana SQL #3):** sección 7/checklist de `evidence/t10-video.md`, `benchmark/parity.json` (T-10), `convergence.md` en verde/`--require-green`, `evidence/t11-close.md`, casillas de `tasks.md` y entradas de cierre T-10/T-11 en `docs/costs.md`. No se reportan como bloqueantes de este diff.
- **Veredicto:** **PASA** — **0 BLOQUEANTE, 0 MAYOR, 0 MENOR abiertos, 4 INFO no bloqueantes**. 1.ª ronda: 5 MENOR (m-1..m-5); re-verificación (ronda 2): los 5 MENOR corregidos y confirmados, sin hallazgos nuevos. El contenido offline de T-11 es coherente con spec/plan/tasks y con el repo. La ejecución viva, el vídeo, la ventana SQL #3 y el cierre `--require-green` quedan `[NO VERIFICADO]` por diseño.

> **Nota:** el cuerpo de la ronda 1 se conserva como histórico; los 5 MENOR (m-1..m-5) quedaron corregidos y cerrados en la re-verificación (ronda 2) al final de este informe.

## Diff revisado

- **Modificados (scope):** `docs/RUNBOOK.md` (+63 líneas: paso manual consolidado en §9.12), `docs/DATA_SOURCES.md` (+19 líneas: subsección 5.3).
- **Nuevo (scope):** `databricks_notebooks/tests/test_genie_ontology_docs.py` (12 tests: 8 de vídeo T-10 + 4 de docs/coste/convergencia T-11).
- **Fuera de scope / no revisado como diff de T-11:** `databricks_notebooks/genie_ontology/benchmark/parity.json` modificado y `specs/016-Genie-Ontology/evidence/t10-video.md` sin trackear (T-10). `.opencode/skills/*` sin trackear es ajeno a la spec.
- `git diff --check` sin errores de whitespace; sin dependencias nuevas (el test solo usa `json`, `pathlib`, `re`, `sys`, pytest y el módulo puro `genie_ontology`).

## Comandos ejecutados (offline)

| Comando | Resultado |
|---|---|
| `python -m pytest databricks_notebooks/tests/test_genie_ontology_docs.py -q` | **3 failed, 9 passed** (1,84 s). Fallos esperados en `test_video_observed_values_match_expected_and_parity_reference`, `test_video_duration_location_and_decision_are_recorded` y `test_video_recording_checklist_is_complete` por campos `PENDIENTE hasta la ventana SQL #3` y checklist de grabación sin marcar de T-10 (`evidence/t10-video.md:151-170`). Los 4 tests T-11 y los 5 tests de vídeo offline en verde |
| `python -m pytest databricks_notebooks/tests/test_genie_ontology_docs.py -q -k "costs or convergence"` | **2 passed**, 10 deselected |
| `python databricks_notebooks/genie_ontology/cli.py convergence --check specs/016-Genie-Ontology/convergence.md` | **rc=0**; `Convergencia válida: 14/14 RF con comando, evidencia y estado`; `rows=14`, `missing=[]`, `invalid=[]`, `by_status={Pendiente: 2, En curso: 12}`, `require_green=false`, `ok=true` |
| `python -m pytest databricks_notebooks/tests/test_catalog_metadata_docs.py -q` | **9 passed** |
| `cli.py render --check --config-dir databricks_notebooks/genie_ontology` | rc=0; `YAML versionado sincronizado: 6 fichero(s).` |
| `cli.py agents --config-dir databricks_notebooks/genie_ontology --catalog all --check` | rc=0; `Espacios del agente sincronizados: 2 fichero(s).` |
| `cli.py validate --config-dir databricks_notebooks/genie_ontology` | rc=0; `ok=true`, `errors=[]`, `warnings=[]`; 6 metric views, 16 preguntas, 1 dominio, 3 Pages, agente `talent_market_lens` con 17 objetos |
| Escaneo local de privacidad del diff añadido de `docs/` (`model.PRIVACY_RULES`, `FORBIDDEN_COLUMN_PATTERNS`) | **0 coincidencias**; `description_clean` ausente |
| Escaneo de la sección Spec 016 completa de `docs/costs.md` con **todas** las reglas (incluida teléfono) | **0 coincidencias** (relevante para el hallazgo m-2) |
| `git diff --check` | rc=0, sin errores de whitespace |

## Criterio por criterio

| # | Criterio / RF | Resultado | Evidencia |
|---|---|---|---|
| 1 | **RF-12 (offline): presupuesto ≤ 2 €, máximo 3 ventanas SQL, `STOPPED` antes/después, registro en `docs/costs.md`** | **CUMPLE (offline)** | `docs/RUNBOOK.md:924-938` (reglas de ventanas SQL) y nuevo `docs/RUNBOOK.md:992-1000` (paso 4: render/validate/deploy/REST/`ddl --dry-run` 0 €; solo preguntas a Genie consumen ventana; `warehouses list` `STOPPED` antes, parada explícita y `STOPPED` `num_clusters=0` después; registro con motivo, identificador y coste en `docs/costs.md`; techo ≤ 2 € y ≤ 3 ventanas; parar y pedir aprobación si se agota o amenaza). `docs/costs.md:640-742`: acumulados `~0,85 €`, `~0,98 €`, `~1,41 € de 2 €`, `2/3` ventanas, `~0,43 €` por ventana, `STOPPED`, `factura real [NO VERIFICADO]`. Test `-k costs` **2 passed** (incluye `test_costs_spec_016_section_tracks_budget_windows_and_invoice`) |
| 2 | **RF-14 (offline): `docs/RUNBOOK.md` actualizado con el paso manual tras cambios de metric views/agente/3 Pages/dominio** | **CUMPLE con MENOR (m-1)** | `docs/RUNBOOK.md:940-1000`: paso consolidado dentro de §9.12 (`### 9.12` en `:784`), remite a la fuente única `databricks_notebooks/genie_ontology/`, a su `README.md` y a `docs/DATA_SOURCES.md`; comandos reales verificados contra `cli.py` (`render --config-dir`, `agents --catalog all --check`, `validate --config-dir`, `bundle validate/deploy/run`, `ddl --dry-run ... --catalog job_offers_dev --profile vs_code`); `bundle deploy` no ejecuta job/SQL; referencia 0,75 €/h en `docs/costs.md:643`; sin datos de T-10/T-11 adelantados (guard del test `:688-692`). Falta el comando de regeneración de espacios de agente (m-1) |
| 3 | **RF-14 (offline): `docs/DATA_SOURCES.md` actualizado sin contradecir ni duplicar fuentes de verdad** | **CUMPLE con MENOR (m-3)** | `docs/DATA_SOURCES.md:249-264`: §5.3 entre §5.2 (`:235`) y `## 6` (`:268`); declara fuente única `databricks_notebooks/genie_ontology/` (contrato en su `README.md`), 6 metric views JSON + YAML 1.1 (`metric_views/`), manifiesto de certificación, dominio aprobado + 3 Pages (`ontology/`), agente `talent_market_lens` sobre `job_offers_dev.gold` y `job_offers.gold` (`agents/`), benchmark, `system.certification_status = certified` y aplicación idempotente por el job sin SQL warehouse; comprobado contra repo: 6 JSON + 6 YAML, `certification.json` (11 tablas/vistas + 6 metric views), `ontology/domains.json` + 3 `ontology/pages/*.json`, `agents/agent.json` `name=talent_market_lens`, `agents/spaces/{job_offers,job_offers_dev}.geniespace.json`, `benchmark/{questions,parity}.json`; `validate` rc=0. No duplica listas. Remisión imprecisa para "column detail" (m-3) |
| 4 | **RF-14 (offline): tests nuevos de docs, coste y convergencia en `test_genie_ontology_docs.py`** | **CUMPLE con MENOR (m-2, m-4, m-5)** | 4 tests nuevos (`:637-784`) con 6/4/8/10 asserts respectivamente; no son vacíos ni tautológicos en conjunto: seleccionan la sección real por encabezado (`_section`), exigen marcador y conceptos, comprueban existencia/tamaño de destinos, ausencia de tokens T-10/T-11 en el paso, privacidad, posición de §5.3, acumulados/ventanas de coste y pasan la matriz por `validate.check_convergence`. Pasan en verde (`2 passed` en `-k "costs or convergence"`). Debilidades puntuales: skip de teléfono (m-4), regex de ventanas tautológico (m-5), docstring con `79` (m-2) |
| 5 | **RF-14 (offline): convergencia con matriz de 14 RF y comando `--check` rc=0** | **CUMPLE (offline; verde en cierre pendiente)** | `convergence.md:252-267`: 14 filas RF-1..RF-14 con comando/evidencia/estado; `cli.py convergence --check specs/016-Genie-Ontology/convergence.md` **rc=0**, `rows=14`, `missing=[]`, `invalid=[]`, `by_status={Pendiente: 2 (RF-1, RF-13), En curso: 12}`; `test_convergence_matrix_has_all_rfs_and_is_valid_offline` passed. `--require-green` queda pendiente (ventana SQL #3/cierre) y **ni los docs ni el test lo dan por hecho** (`:771` usa `require_green=False`) |
| 6 | **Coherencia con spec/plan/tasks y estado pendiente de T-10/T-11** | **CUMPLE** | T-11 (`tasks.md:477-489`) pide RUNBOOK, DATA_SOURCES, costs (cierre), ampliar test, convergencia y `evidence/t11-close.md`. Este diff cubre la parte offline documental y de tests; `docs/costs.md` y `evidence/t11-close.md` no se tocan (pendientes por diseño), `convergence.md` sigue con filas no verdes y el test lo asume; `RUNBOOK`/`DATA_SOURCES` no mencionan T-10/T-11 ni ventana #3 como hechos (solo presupuesto/reglas). `plan.md:526-536` (ventanas y coste) coincide. 3 fallos `test_video_*` = estado real de T-10 pendiente, coherente con `evidence/t10-video.md:160-170` |
| 7 | **Constitución (`docs/constitution.md`) y privacidad** | **CUMPLE** | Stack simple: sin dependencias nuevas, tests stdlib+pytest y módulo puro; lógica en el módulo `genie_ontology`, los docs solo describen operación; cambio funcional documental con tests añadidos; sin cambios de persistencia; idioma: docs en inglés (estilo del repo), identificadores en inglés y mensajes de test en español; **sin secretos, SAS, tokens, correos, teléfonos, PII ni `description_clean`** en el diff añadido (escaneo 0 coincidencias; los tests de privacidad de RUNBOOK/DATA_SOURCES/costes pasan) |
| 8 | **Alcance del diff** | **CUMPLE** | Solo `docs/RUNBOOK.md`, `docs/DATA_SOURCES.md` y el test nuevo (untracked) pertenecen a T-11; no se tocan notebooks, recursos, `AGENTS.md`, `specs/*` de estado (aparte de este informe), `docs/costs.md` ni fixture. `benchmark/parity.json` y `evidence/t10-video.md` son de T-10 y no se revisan aquí como bloqueantes |

## Hallazgos del diff

- `MENOR — databricks_notebooks/tests/test_genie_ontology_docs.py:11 —` el docstring dice `AWS, 79 offers`; `benchmark/parity.json` (`reference_lists.video_question_cloud_platform_spain.offers = 149`), `evidence/t10-video.md:58,62,129` y el propio test (`:395`, `:406`, `:435`, `:440`) usan **149** ofertas. Contradicción interna del fichero; corregir a `AWS, 149 offers`.
- `MENOR — docs/RUNBOOK.md:948-955 —` el paso 1 se titula «Render and validate offline (metric view YAML and agent spaces…)» pero solo ejecuta `render` (regenera YAML) y `agents … --catalog all --check` (valida; falla si los espacios están desincronizados y pide «regenerar con cli.py agents», `cli.py:194,212-213`), sin el comando de regeneración `cli.py agents --config-dir databricks_notebooks/genie_ontology --catalog all` que sí aparece en §9.12 (`docs/RUNBOOK.md:801-804`). Tras editar `agents/`, quien siga el paso consolidado chocará con `--check`; añadir el render de espacios antes del `--check`.
- `MENOR — docs/DATA_SOURCES.md:262-264 —` remite a «la `README.md` del módulo y la spec» para «Full lists and column detail»; `databricks_notebooks/genie_ontology/README.md` documenta layout, contrato y reglas, pero no el detalle de columnas de las 6 metric views, que vive en `metric_views/*.json`, `metric_views/yaml/*.yaml`, `certification.json`, `ontology/` y UC (igual que §5.2 remite column-level detail a UC/JSON). Matizar la remisión (p. ej. «module files/README.md and the spec»).
- `MENOR — databricks_notebooks/tests/test_genie_ontology_docs.py:765 —` el test de costes excluye la regla de privacidad de teléfono (`skip_labels=("teléfono",)`) sin necesidad actual: escaneé la sección Spec 016 completa de `docs/costs.md` con todas las reglas de `model.PRIVACY_RULES` (incluida teléfono) y da **0 coincidencias**. La excepción deja un hueco (un teléfono en futuras entradas T-10/T-11 no se detectaría); quitar el skip o acotarlo a una coincidencia benigna documentada.
- `MENOR — databricks_notebooks/tests/test_genie_ontology_docs.py:761-763 —` la regex `\b([0-3])/3\b` solo captura valores 0–3, por lo que `assert max(windows) <= 3` es tautológico y nunca puede fallar; un `4/3` erróneo convive con `1/3`/`2/3` y el test seguiría pasando. Cambiar a `(\d+)\s*/\s*3` y asertar `<= 3` (y `== 3` al cierre).
- `INFO — databricks_notebooks/tests/test_genie_ontology_docs.py:637-723 —` los tests de docs/coste son comprobaciones de tokens/subcadenas: no validan sintaxis ni orden de comandos ni contradicciones semánticas; además el docstring dice «STOPPED before/after» y el test de coste solo exige el token `STOPPED`. Cobertura razonable para offline pero limitada.
- `INFO — databricks_notebooks/tests/test_genie_ontology_docs.py:771 —` `check_convergence(..., require_green=False)` es coherente con el pendiente de la ventana SQL #3 y no da el cierre por hecho; al cerrar T-11, este test seguirá pasando con filas no verdes: el gate real de RF-14 es `cli.py convergence --check ... --require-green` (recordatorio de cierre).
- `INFO — docs/RUNBOOK.md:940 —` el título del paso consolidado no nombra la certificación (`certification.json`) como disparador, aunque el paso 2 ejecuta el job que aplica los tags y el paso 3 los verifica; opcional añadir «certification» al título o a la frase del paso 2.
- `INFO — git status —` conviven en el worktree cambios de T-10 sin commitear (`benchmark/parity.json` modificado, `evidence/t10-video.md` sin trackear), el test nuevo sin trackear (debe entrar en T-11) y `.opencode/skills/` sin trackear (ajeno). Al commitear T-11 usar rutas explícitas (no `git add .`) para no arrastrar artefactos de T-10 ni skills.

## Cambios de los que debo enterarme

- **RUNBOOK §9.12 (líneas 940-1000):** nuevo paso manual consolidado, dentro de §9.12, para cambios de metric views/agente/3 Pages/dominio: (1) render+validate offline; (2) `bundle validate/deploy` dev y prod (con aprobación explícita para prod) y `bundle run genie_ontology` del job en clúster de job (nunca SQL warehouse), con aviso de orden si se añaden/renombran metric views referenciadas por el agente (403 en el recurso space si faltan); (3) verificación read-only por REST/CLI (`get-space`, domains, pages, `tables get`, API 2.1 de metadatos/tags) y `ddl --dry-run` esperando `0 changes`; (4) reglas de ventanas SQL y presupuesto (0 € para render/validate/deploy/REST/dry-run; solo preguntas a Genie gastan ventana; techo ≤ 2 € y ≤ 3 ventanas; parar y pedir aprobación si se agota o amenaza). No introduce datos de T-10/T-11.
- **DATA_SOURCES §5.3 (líneas 249-264):** nueva subsección que declara `databricks_notebooks/genie_ontology/` como fuente única de la ontología de Genie (6 metric views JSON→YAML 1.1, certificación `system.certification_status = certified` en tablas/vistas gold expuestas + metric views, dominio aprobado y 3 Pages en `ontology/`, agente `talent_market_lens` sobre ambos catálogos en `agents/`, benchmark), aplicación idempotente por el job `genie_ontology` sin SQL warehouse, y remite a `docs/RUNBOOK.md` §9.11–9.12, al `README.md` del módulo, a la spec y a `docs/ai/governance.md`. No duplica listas ni columnas.
- **4 tests nuevos en `test_genie_ontology_docs.py` (sin trackear):** `test_docs_runbook_consolidated_manual_step_tracks_changes_and_budget` (`:637`), `test_docs_data_sources_documents_genie_ontology_source_of_truth` (`:696`), `test_costs_spec_016_section_tracks_budget_windows_and_invoice` (`:726`), `test_convergence_matrix_has_all_rfs_and_is_valid_offline` (`:769`). El docstring ampliado describe los artefactos T-11; contiene el error `AWS, 79 offers` en `:11` (m-2).
- **Compatibilidad con el cierre T-10/T-11:** los tests nuevos no fijan la ventana #3 ni el cierre como hechos; con entradas nuevas en `docs/costs.md` siguiendo el formato actual (`~X € de 2 €`, `n/3`, `[NO VERIFICADO]`, `STOPPED`), los tokens y el límite ≤ 2 € siguen siendo válidos (verificado por inspección de las regex; no ejecutado con el fichero futuro). La regla de teléfono omitida (m-4) y la regex `[0-3]/3` (m-5) son los únicos huecos de esa comprobación.
- **Sin contradicción con lo pendiente:** `convergence.md` sigue en `Pendiente: 2` / `En curso: 12`, `docs/costs.md` no tiene T-08/T-10/T-11 y `evidence/t11-close.md` no existe; docs y tests no lo contradicen.

## Fallos y riesgos

**Hechos verificados offline:**
- `test_genie_ontology_docs.py`: **3 failed, 9 passed**; los 3 fallos son exactamente los tests `test_video_*` que dependen de campos `PENDIENTE` de `evidence/t10-video.md` (`:520`, `:548`, `:571`), esperado y fuera de scope; los 4 tests T-11 y `-k "costs or convergence"` (2 passed) están en verde.
- `cli.py convergence --check` rc=0 (14/14, sin `missing`/`invalid`); `test_catalog_metadata_docs.py` 9 passed; `validate`, `render --check` y `agents --check` rc=0.
- Contenido de RUNBOOK/DATA_SOURCES verificado contra el repo (6 metric views JSON/YAML, certificación 11+6, dominio+3 Pages, agente `talent_market_lens`, 17 objetos, ambos espacios, benchmark) y contra `cli.py` (opciones `--config-dir`, `--catalog`, `--check`, `--dry-run`, `--profile`); job `genie_ontology` y recurso `genie_spaces.talent_market_lens` existen en `resources/`.
- Privacidad: 0 coincidencias de `model.PRIVACY_RULES` ni `description_clean` en el diff añadido de docs; `git diff --check` limpio; sin dependencias nuevas.
- Hallazgos MENOR m-1..m-5 reproducibles (comandos y lectura de referencias citados arriba).

**Suposiciones / riesgos no verificables offline:**
- Que los comandos del paso consolidado funcionan contra la cuenta real (`bundle validate/deploy/run`, `ddl --dry-run` con estado vivo, `get-space`, dominios/Pages, `tables get`, API 2.1, perfil `vs_code`) no se ejecutó (prohibido CLI Databricks/red en esta revisión); solo se validó su sintaxis contra `cli.py --help` y el repo.
- El paso consolidado no incluye la regeneración de `agents/spaces/*.geniespace.json` (m-1); el mensaje de error de `agents --check` guía a `cli.py agents`, pero el paso debería ser autosuficiente.
- Los tests de docs son de tokens; no detectarían una contradicción semántica en RUNBOOK/DATA_SOURCES mientras estuvieran los tokens exigidos (INFO).
- Al añadir entradas T-10/T-11 a `docs/costs.md`, la regex de ventanas `[0-3]/3` no detectaría un `4/3` (m-5) y el skip de teléfono no detectaría PII telefónica (m-4).

## Qué no se pudo comprobar (`[NO VERIFICADO]`)

- [NO VERIFICADO] Ejecución real de `databricks bundle validate/deploy/run`, `ddl --dry-run` contra estado vivo, `list-spaces`/`get-space`, `GET /api/2.0/domains`, `GET /api/2.0/knowledge/pages`, `tables get`/tags y API 2.1 descritos en el paso consolidado (sin CLI Databricks, red ni credenciales).
- [NO VERIFICADO] Ventana SQL #3, prompts en el agente prod, grabación del vídeo, valores observados, duración/ubicación/decisión y checklist de grabación de `evidence/t10-video.md` §6-§7 (3 tests de vídeo fallan por ese motivo, esperado).
- [NO VERIFICADO] Coste real facturado (DBU/Azure/Account Console), cargos de Genie Agent, cierre de `docs/costs.md` con T-10/T-11 y `evidence/t11-close.md` (pendientes por diseño hasta la otra sesión).
- [NO VERIFICADO] `cli.py convergence --check ... --require-green` en verde y estado final de `convergence.md` (hoy `Pendiente: 2`, `En curso: 12`; el test usa `require_green=False`).
- [NO VERIFICADO] Casillas de `tasks.md` de T-10/T-11, `evidence.md` y revisión final de la persona.
- [NO VERIFICADO] Que las futuras entradas T-10/T-11 en `docs/costs.md` mantengan los tokens/formato que exige `test_costs_spec_016_section_tracks_budget_windows_and_invoice` (razonado por formato actual, no ejecutado con el fichero futuro).

No se modificó código, configuración, evidencia ni tests; solo se materializó este informe.

## Re-verificación (ronda 2) — 2026-12-19

Alcance: solo los 5 MENOR (m-1..m-5) corregidos por `implementer` en `docs/RUNBOOK.md`, `docs/DATA_SOURCES.md` y `databricks_notebooks/tests/test_genie_ontology_docs.py`. Sin red, sin CLI Databricks, sin modificar código.

### Cerrados

- m-2 (docstring `79` → `149`): `databricks_notebooks/tests/test_genie_ontology_docs.py:11` ahora dice `(Python + SQL, 113 offers; AWS, 149 offers; tolerance 0)`; coincide con `benchmark/parity.json` (`reference_lists.video_question_cloud_platform_spain.offers = 149`) y con las aserciones `:395`, `:406`, `:435`, `:440`. **CERRADO**.
- m-1 (RUNBOOK espacios de agente): `docs/RUNBOOK.md:951-955` añade `python databricks_notebooks/genie_ontology/cli.py agents --config-dir databricks_notebooks/genie_ontology --catalog all` (`:953`) antes de `agents … --check` (`:954`); el paso 1 queda autocontenido y coherente con §9.12 (`:801-805`). **CERRADO**.
- m-3 (DATA_SOURCES remisión): `docs/DATA_SOURCES.md:262-266` separa «Full lists live in the module `README.md` and the spec `specs/016-Genie-Ontology/`» de «per-object and column-level detail lives in the versioned JSON/YAML under `metric_views/`, `certification.json`, `ontology/` and Unity Catalog»; ya no atribuye el detalle de columnas al README. **CERRADO**.
- m-4 (`skip_labels` de teléfono): `test_genie_ontology_docs.py:765-766` usa `_privacy_hits(section)` sin `skip_labels`; escaneo completo de la sección Spec 016 con todas las reglas de `model.PRIVACY_RULES` (incluida teléfono) = **0 coincidencias**; el test pasa. **CERRADO**.
- m-5 (regex de ventanas): `test_genie_ontology_docs.py:761-763` usa `r"(\d+)\s*/\s*3\b"` y `assert max(windows) <= 3`; captura `['1', '1', '2']` en `docs/costs.md` (dos `1/3` y un `2/3`); ya no es tautológico y detectaría un `4/3`. **CERRADO**.

### Comandos re-ejecutados (offline)

| Comando | Resultado |
|---|---|
| `python -m pytest databricks_notebooks/tests/test_genie_ontology_docs.py -q` | **3 failed, 9 passed** (1,37 s), rc=1; los 3 fallos son los mismos `test_video_*` por campos `PENDIENTE` de T-10 (`:520`, `:548`, `:571`), esperado y fuera de scope; los 4 tests T-11 en verde |
| `python -m pytest databricks_notebooks/tests/test_genie_ontology_docs.py -q -k "costs or convergence"` | **2 passed**, 10 deselected, rc=0 |
| `python -m pytest databricks_notebooks/tests/test_catalog_metadata_docs.py -q` | **9 passed**, rc=0 |
| `python databricks_notebooks/genie_ontology/cli.py convergence --check specs/016-Genie-Ontology/convergence.md` | **rc=0**; 14/14 RF, `missing=[]`, `invalid=[]`, `by_status={Pendiente: 2, En curso: 12}`, `require_green=false`, `ok=true` |
| `git diff --check` | rc=0; sin errores de whitespace (diff actual: `docs/RUNBOOK.md` +63, `docs/DATA_SOURCES.md` +19) |

### Resultado

- **0 BLOQUEANTE, 0 MAYOR, 0 MENOR abiertos; 4 INFO no bloqueantes** (los INFO de la ronda 1 se mantienen: tests de docs basados en tokens, `require_green=False` hasta el cierre, certificación no nombrada en el título del paso consolidado, artefactos de T-10 y `.opencode/skills` sin trackear).
- Siguen fuera de alcance/pendientes y sin contradicción por parte de docs/tests: T-10 en vivo (ventana SQL #3, vídeo, `evidence/t10-video.md` §6-§7), `benchmark/parity.json`, convergencia en verde/`--require-green`, entradas T-10/T-11 en `docs/costs.md`, `evidence/t11-close.md` y casillas de `tasks.md`. `[NO VERIFICADO]` sin cambios.
- No se modificó código, configuración, evidencia ni tests; solo se actualizó este informe.
