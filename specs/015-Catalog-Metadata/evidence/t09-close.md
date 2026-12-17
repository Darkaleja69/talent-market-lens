# T-09 — Documentación, RUNBOOK, coste y cierre (spec 015)

- **Fecha:** 2026-12-17
- **Rama / worktree:** `spec/015-catalog-metadata` · `talent-market-lens-015`
- **Alcance:** documentación de cierre de la spec 015 (RUNBOOK, `docs/DATA_SOURCES.md`, `docs/costs.md`), ampliación de tests offline de documentación, convergencia `RF → comando → evidencia → estado` y cierre documental. Sin red durante la implementación, sin jobs, sin SQL y sin deploy; sin cambios en `AGENTS.md` (ya aprobado en T-08). Verificación en vivo del orquestador con CLI de solo lectura el 2026-12-17 a las 23:06:30 +01:00 (`warehouses list` → 1 warehouse `STOPPED`, `num_clusters=0`).
- **Coste:** **0 €** (desarrollo offline, documentación y tests locales; sin jobs ni SQL; el SQL warehouse se verificó `STOPPED` en T-09 por CLI de solo lectura, 0 sesiones SQL). Factura real DBU/Azure de T-06/T-07 sigue `[NO VERIFICADO]`; acumulado estimado T-06+T-07 ~0,60 € de 1 € (remanente ~0,40 €); T-08+T-09 0 €.

## Archivos nuevos y modificados

- **Modificado `docs/RUNBOOK.md`:**
  - `§6` (Tests): añadido el comando de comprobación offline de documentación de la spec 015 y la referencia a `§9.10`.
  - Nueva subsección `### 9.10 Catalog metadata and Genie Code instructions (spec 015)` con el paso manual tras cambio de esquema/descripciones/tags: fuente de verdad en `databricks_notebooks/catalog_metadata/metadata/` (5 JSON, UI sobrescrita por el siguiente run, cambios por PR), validación offline (`validate` y `ddl --dry-run`), alta/baja de tablas o columnas vivas y actualización de `inventory_reference.json`, flujo dev (`bundle validate/deploy/run catalog_metadata -t dev`), job propio sin schedule y clúster de job sin SQL warehouse, idempotencia `0 changes`, verificación CLI de solo lectura (`catalogs/schemas/tables get` + tags API, `warehouses list` `STOPPED`), coste en `docs/costs.md`, flujo prod con `-t prod` y aprobación explícita sin tocar el job semanal `elt`, fallo sin cambios parciales (RF-8), `AGENTS.md` en `sync.paths` sin duplicar metadata de UC, enlaces a `docs/DATA_SOURCES.md`, `docs/ai/governance.md` y `specs/015-Catalog-Metadata/evidence/`. Precisado que el `ddl --dry-run` offline sin `--inventory` compara contra `inventory_reference.json` (línea base sin comentarios/tags) y muestra el DDL deseado (1066 sentencias en prod), no una prueba de idempotencia; el segundo run usa `information_schema` y no ejecuta sentencias DDL.
- **Modificado `docs/DATA_SOURCES.md`:**
  - `§1`: viñetas de extracción IA (spec 013) y de metadatos de catálogo (spec 015).
  - `§5`: tabla de gold ampliada con las tablas puente de IA (`fact_offer_skills_ai`, `fact_offer_languages`, `fact_offer_certifications`, `fact_offer_benefits`) y las vistas `v_fact_offer_skills_all` y `v_ai_review_sample`; `fact_offers` con 19 `ai_*` nulables.
  - `§5.1`: tablas `silver.ai_*`/`ops.ai_*`, columnas `ai_*`/abstención/`ai_confidence`, nombres de contrato `prompt_v6`/`schema_v1`/`llama-3.3-70b` aclarados frente a los literales almacenados (`v6`, `v1`, endpoint `databricks-meta-llama-3-3-70b-instruct`), y exports (`gold/pbi_export`: 50 columnas en `fact_offers` con `description_clean` + 19 `ai_*`, 6 Parquet + `meta.json`, sin puentes; web export excluye `description_clean`).
  - `§5.2`: fuente de verdad versionada de comentarios/tags en `databricks_notebooks/catalog_metadata/metadata/`, job `catalog_metadata` (sin schedule, manual, `docs/RUNBOOK.md` §9.10), UC con los comentarios/tags aplicados y detalle de columnas sin duplicar en el documento; `AGENTS.md` solo enruta reglas para Genie Code.
- **Modificado `docs/costs.md`:** añadidos T-08 y T-09 con **0 €**, allowance/consumo de Genie Code y privacidad `[NO VERIFICADO]`, `STOPPED` sin SQL, verificación en vivo del warehouse en T-09 (23:06:30 +01:00, 1 warehouse `STOPPED`, `num_clusters=0`, CLI solo lectura), y acumulado de la spec 015 (~0,60 € estimados de 1 €; factura real `[NO VERIFICADO]`). Cifras históricas intactas.
- **Modificado `databricks_notebooks/tests/test_catalog_metadata_docs.py`:**
  - 3 tests nuevos: `test_runbook_documents_catalog_metadata_manual_step`, `test_data_sources_md_coherent_with_catalog_metadata` y `test_docs_evidence_and_closure_links_exist`.
  - El filtro `-k "costs or runbook"` selecciona exactamente 3 tests: `test_costs_record_spec_015_job_in_docs_costs_md`, `test_runbook_sync_paths_mention_agents_md` y `test_runbook_documents_catalog_metadata_manual_step` (3 passed, 6 deselected); `test_data_sources_md_coherent_with_catalog_metadata` no se selecciona.
  - Ampliado `test_costs_record_spec_015_job_in_docs_costs_md` con T-08/T-09, `Genie Code`, `allowance`, `privacidad`, `factura`, `~0,60 €`, `1 €`, `0 €` y existencia de `EVIDENCE_T08`/`EVIDENCE_T09`.
  - Endurecido `test_runbook_documents_catalog_metadata_manual_step`: liga la idempotencia/`0 changes` a `bundle run` o a `--inventory` vivo y rechaza que el `ddl --dry-run` offline por defecto devuelva `0 changes`.
  - Ampliado el escaneo de privacidad a `evidence/t09-close.md`, `evidence.md` y `convergence.md` (solo se mantiene la exclusión documentada de la regla de teléfono en `docs/costs.md`).
  - `test_data_sources_md_coherent_with_catalog_metadata` contrasta también las tablas `silver.*`/`ops.*` contra `silver.json`/`ops.json` (incluidas las declaradas con excepción de entorno), además de `gold.*`.
- **Modificado `specs/015-Catalog-Metadata/convergence.md`:** filas RF-12 y RF-13 actualizadas a `Verde` con comando, evidencia y notas; resto de filas sin cambios; sin fila nueva de historial (la añadirá el orquestador tras la verificación).
- **Modificado `specs/015-Catalog-Metadata/evidence.md`:** fila T-09.
- **Nuevo `specs/015-Catalog-Metadata/evidence/t09-close.md`:** esta evidencia.
- **No modificados:** `AGENTS.md`, `specs/015-Catalog-Metadata/tasks.md`, `specs/015-Catalog-Metadata/verifier-T-08.md`, `specs/015-Catalog-Metadata/verifier-T-09.md`, `spec.md`, `plan.md`.

## Tests y comprobaciones locales ejecutados

| Comando | Resultado |
|---|---|
| `python -m pytest databricks_notebooks/tests/test_catalog_metadata_docs.py -q` | **9 passed** |
| `python -m pytest databricks_notebooks/tests/test_catalog_metadata_docs.py -q -k "costs or runbook"` | **3 passed, 6 deselected** |
| `python -m pytest databricks_notebooks/tests/test_catalog_metadata_state.py databricks_notebooks/tests/test_catalog_metadata_validate.py databricks_notebooks/tests/test_catalog_metadata_ddl.py databricks_notebooks/tests/test_catalog_metadata_docs.py -q` | **93 passed** |
| `python databricks_notebooks/catalog_metadata/cli.py convergence --check specs/015-Catalog-Metadata/convergence.md --require-green` | **rc=0**; `ok=true`, 13 filas, 13 en `Verde`, `missing=[]`, `invalid=[]` |
| `databricks warehouses list --profile vs_code -o json` (orquestador, 2026-12-17 23:06:30 +01:00) | **1 warehouse, `STOPPED`, `num_clusters=0`**; CLI de solo lectura, 0 € y 0 SQL |
| Escaneo local de privacidad sobre documentación/evidencia/tests/convergencia modificados | **0 coincidencias** (sin secretos, PII, correos, usuarios reales, IDs de cuenta, tokens ni SAS) |

- Los tests son offline (biblioteca estándar + pytest, sin PyYAML, sin Spark, sin red, sin subprocess de Databricks).
- `convergence --check ... --require-green` es offline y valida la matriz `RF → comando → evidencia → estado`; todas las filas quedan en `Verde` o `Desviación aprobada`.

## Comprobación real de cierre

- **T-06/T-07 (aplicación en UC, ya documentados):** job `catalog_metadata` aplicado en `job_offers_dev` (28/28 tablas, 458/458 columnas, idempotencia `0 changes` en el tercer run) y en `job_offers` prod (31/31 tablas, 497/497 columnas, `validate`/`ddl --dry-run` 0 changes); evidencia en `specs/015-Catalog-Metadata/evidence/t06-dev-run.md` y `t07-prod-run.md`; warehouse `STOPPED` antes y después; coste estimado ~0,60 € de 1 €.
- **T-08 (Genie Code, ya documentado):** descubrimiento de `AGENTS.md` observado en dev con cita explícita de Genie Code; prueba UI sin SQL y warehouse `STOPPED`; evidencia en `specs/015-Catalog-Metadata/evidence/t08-genie-instructions.md`.
- **T-09:** sin nuevo gasto ni ejecución de jobs/SQL/deploy (documentación, tests offline y convergencia local); verificación en vivo del orquestador con CLI de solo lectura el 2026-12-17 a las 23:06:30 +01:00: 1 warehouse, `STOPPED`, `num_clusters=0`; 0 sesiones SQL; coste 0 €. Sin secretos/PII en la evidencia.
- **Cierre de la spec:** no se ejecutó merge a `main`, tag ni borrado de rama; quedan pendientes de petición explícita de la persona. T-09 no hace commit ni push (lo gestiona el orquestador).

## Pendientes `[NO VERIFICADO]`

- `[NO VERIFICADO]` Factura real DBU/Azure de T-06/T-07 (estimado ~0,60 € de 1 €; Account Console/Azure sin conciliación real).
- `[NO VERIFICADO]` Allowance/budget/consumo de Genie Code, política de privacidad/partner-powered AI features y uso real de Genie Code en la prueba UI (Account Console sin dashboard de billing visible; no se inventan cifras).
- `[NO VERIFICADO]` Suite completa de `databricks_notebooks/tests`: en T-09 solo se ejecutaron los módulos de la 015 (`state`, `validate`, `ddl`, `docs`: 93 passed).
- `[NO VERIFICADO]` Rama `UNSET TAG ON COLUMN` en vivo: cubierta solo por test unitario (no se ejecutó en vivo).
- `[NO VERIFICADO]` Las comprobaciones en vivo de T-06/T-07/T-08 (`bundle validate/deploy/run`, `workspace get-status`, respuestas/cita de Genie Code) son evidencia reportada por el implementador/persona, no re-ejecutada en T-09; el estado del SQL warehouse sí se verificó en vivo en T-09 por CLI de solo lectura (`STOPPED`, `num_clusters=0`, 23:06:30 +01:00).

## Correcciones tras la verificación (`verifier-T-09.md`)

- **MAYOR-1:** corregido `docs/RUNBOOK.md` §9.10: el `ddl --dry-run` offline sin `--inventory` compara contra `inventory_reference.json` (línea base sin comentarios/tags) y muestra el DDL deseado (1066 sentencias en prod), no es una prueba de idempotencia; `0 changes` se comprueba con el segundo `bundle run catalog_metadata` o con `--inventory` vivo saneado (`evidence/t06-dev-run.md`/`t07-prod-run.md`).
- **MENOR-2:** `docs/RUNBOOK.md` §9.10 precisa que el segundo run ejecuta «no DDL statements» (sigue leyendo `information_schema`).
- **MENOR-1:** corregida en esta evidencia qué selecciona `-k "costs or runbook"` (3 tests; `test_data_sources_md_coherent_with_catalog_metadata` no se selecciona).
- **MENOR-3:** registrada la verificación en vivo del orquestador (`databricks warehouses list --profile vs_code -o json`, 2026-12-17 23:06:30 +01:00 → 1 warehouse `STOPPED`, `num_clusters=0`, 0 €; 0 sesiones SQL) en `docs/costs.md` y esta evidencia.
- **MENOR-4:** endurecido `test_runbook_documents_catalog_metadata_manual_step` para exigir la idempotencia ligada a `bundle run`/`--inventory` y rechazar que el `ddl --dry-run` offline por defecto devuelva `0 changes`.
- **MENOR-5:** test de costes ampliado con acumulado `~0,60 €`/techo `1 €`, `privacidad`, `factura` real/`[NO VERIFICADO]`, y `EVIDENCE_T08`/`EVIDENCE_T09`; token redundante `€` eliminado.
- **MENOR-6:** escaneo de privacidad del test ampliado a `evidence/t09-close.md`, `evidence.md` y `convergence.md` (solo se mantiene la exclusión documentada de la regla de teléfono en `docs/costs.md`).
- **MENOR-7:** test de `DATA_SOURCES` contrasta también tablas `silver.*`/`ops.*` contra `silver.json`/`ops.json` (incluidas las declaradas con excepción de entorno).
- **INFO-1/2/3:** docstring del test actualizado a T-08/T-09; en `docs/DATA_SOURCES.md` §5.1 se aclaran nombres de contrato vs literales almacenados (`v6`/`v1` y endpoint `databricks-meta-llama-3-3-70b-instruct`); RUNBOOK §9.10 incluye el comando de tags API.
- **Tests finales:** `pytest test_catalog_metadata_docs.py -q` → **9 passed**; `-k "costs or runbook"` → **3 passed, 6 deselected**; regresión 015 (state + validate + ddl + docs) → **93 passed**; `convergence --require-green` → **rc=0 (13/13 Verde)**; escaneo de privacidad → **0 coincidencias**.
