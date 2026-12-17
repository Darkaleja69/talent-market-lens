# T-06 — Job `catalog_metadata` del bundle y aplicación en dev (spec 015)

- **Fecha:** 2026-12-17
- **Rama:** `spec/015-catalog-metadata` (worktree `talent-market-lens-015`; sin commit en esta tarea)
- **Alcance:** notebook wrapper `catalog_metadata_apply.ipynb`, job propio `catalog_metadata` sin schedule, deploy en **dev**, aplicación real en `job_offers_dev`, doble ejecución idempotente (0 cambios), verificación CLI de solo lectura y coste.
- **Coste estimado:** **~0,37 €** (3 runs de job clásico, 29,94 min a 0,75 €/h; techo T-06+T-07 1 €; factura real DBU/Azure `[NO VERIFICADO]`). **0 sesiones SQL warehouse.**
- **SQL warehouse:** `STOPPED` (`num_clusters: 0`) antes de empezar (13:54:39 +01:00), antes del run 2 (14:15:05), antes del run 3 (14:26:03) y al terminar (14:32:27). No se usó el warehouse en ningún momento.

## Archivos

- **Nuevos:**
  - `databricks_notebooks/catalog_metadata_apply.ipynb`: wrapper de aplicación (widgets `catalog` obligatorio y `metadata_dir` con deducción desde la ruta del notebook), lectura del estado vivo con Spark SQL sobre `<catálogo>.information_schema` (`DESCRIBE CATALOG` + `schemata`/`tables`/`columns`/`*_tags`) en el clúster del job, llamada a `loader.load_raw_metadata` y `ddl.build_plan`, fallo sin ejecutar sentencias si `ok=false`, ejecución secuencial con `spark.sql`, `0 changes` si no hay cambios y resumen saneado por `dbutils.notebook.exit`.
  - `databricks_notebooks/catalog_metadata/state.py`: helpers puros (sin Spark) que generan las consultas de solo lectura y convierten las filas de `information_schema` en el inventario que espera `ddl.build_plan` (`catalogs.<cat>.environment/comment/tags/schemas...`, incluye `table_type`).
  - `resources/catalog_metadata.job.yml`: job `catalog_metadata` (`Catalog Metadata`), sin schedule, `max_concurrent_runs: 1`, timeout 1200 s, clúster de job single-node `Standard_D4ds_v4` / DBR `17.3.x-scala2.13`, tarea `apply_catalog_metadata` con `catalog: ${var.catalog}` y `metadata_dir: ${workspace.file_path}/databricks_notebooks/catalog_metadata/metadata`.
  - `databricks_notebooks/tests/test_catalog_metadata_state.py`: tests offline del módulo de estado, del wrapper ejecutado con dobles de `spark`/`dbutils` (plan real, 0 cambios, plan inválido sin DDL, widget obligatorio) y de la definición del job.
  - `specs/015-Catalog-Metadata/evidence/t06-dev-live-inventory.json`: inventario vivo saneado de `job_offers_dev` (solo nombres, tipos, nulabilidad, comentarios, tags y `table_type`; sin `owner`/`created_by`/IDs/ubicaciones).
  - `specs/015-Catalog-Metadata/evidence/t06-dev-run.md`: este informe.
- **Modificados (ajustes descubiertos en la ejecución real, mismo alcance):**
  - `databricks_notebooks/catalog_metadata/ddl.py`: para columnas de **vistas** en DBR 17.3 (`ALTER TABLE <vista> ALTER COLUMN` falla con `EXPECT_TABLE_NOT_VIEW`) se emite `COMMENT ON COLUMN <vista>.<columna> IS ...` y `SET TAG ON COLUMN <vista>.<columna> \`clave\` = \`valor\`` (con `UNSET TAG ON COLUMN` previo si la clave ya existía con otro valor, porque `SET TAG` falla si la clave existe). Comentario y tags de tabla/vista siguen con `COMMENT ON TABLE` y `ALTER TABLE ... SET TAGS` (verificados en vivo).
  - `databricks_notebooks/catalog_metadata/validate.py`: la comprobación «tabla con `environment_exception` que no existe en ningún catálogo del inventario» solo se aplica si el inventario incluye algún catálogo distinto del objetivo. El job vivo lee solo el catálogo destino (`job_offers_dev`), donde las 3 tablas solo-prod con excepción `dev` no existen por diseño; el inventario de referencia offline (dos catálogos) sigue aplicando la comprobación estricta. El rechazo de excepciones que cubren todos los entornos (`dev` y `prod`) y la cobertura estricta de tablas/columnas vivas no cambian.
  - `databricks_notebooks/tests/test_catalog_metadata_ddl.py`: 3 tests nuevos (DDL de columnas de vista, `UNSET TAG` + `SET TAG` al cambiar valor, idempotencia en vista).
  - `databricks_notebooks/tests/test_catalog_metadata_validate.py`: test nuevo de inventario vivo de un solo catálogo con `environment_exception`.
  - `docs/costs.md`: sección de la spec 015 con runs, duración y coste estimado.
  - `specs/015-Catalog-Metadata/evidence.md`: fila T-06.

## Despliegue y ejecuciones (solo dev, perfil `vs_code`, CLI v1.21.0)

```text
databricks bundle validate -t dev --profile vs_code          -> Validation OK (rc=0)
databricks bundle deploy -t dev --profile vs_code            -> rc=0
  Files: 94 uploaded, 0 deleted
  Resources: 1 created, 1 changed, 0 unchanged (Created jobs.catalog_metadata; job_id 422502207295059)
  (define job sin schedule, max_concurrent_runs=1, timeout=1200, tarea apply_catalog_metadata con
   catalog=job_offers_dev y metadata_dir=.../files/databricks_notebooks/catalog_metadata/metadata)
databricks workspace get-status <metadata_dir>/catalog.json  -> FILE (metadatos sincronizados)
```

No se tocó el job semanal `elt` ni `oneoff.job.yml`; no se desplegó ni ejecutó prod.

### Run 1 — `443701571308439` (tarea `268053528885586`): FAILED (corrección de sintaxis)

- Inicio 13:55:39 +01:00; duración total **987,476 s** (16 min 27 s): setup 382 s + ejecución 604 s; estado `INTERNAL_ERROR`/`FAILED`.
- El plan de dev era `ok=true`, **982 cambios/sentencias**. Se aplicaron **872/982** sentencias (catálogo, 4 esquemas, bronze, silver, gold y tablas `ops` pendientes) antes de fallar en la sentencia **873/982**:
  ```text
  RuntimeError: Falló la sentencia 873/982 en job_offers_dev:
  ALTER TABLE `job_offers_dev`.`gold`.`v_fact_offer_skills_all` ALTER COLUMN `Confidence` COMMENT '...'
  AnalysisException: [EXPECT_TABLE_NOT_VIEW.NO_ALTERNATIVE] 'ALTER TABLE ... ALTER COLUMN'
  expects a table but `job_offers_dev`.`gold`.`v_fact_offer_skills_all` is a view. SQLSTATE: 42809
  ```
- Causa: en DBR 17.3 `ALTER TABLE <vista> ALTER COLUMN` (comentario o `SET TAGS`) no aplica a vistas; `COMMENT ON TABLE` y `ALTER TABLE <vista> SET TAGS` de nivel tabla sí se aplicaron. Corrección en `ddl.py`/`state.py` (ver Archivos) y redeploy dev (`Files: 4 uploaded, 0 deleted; Resources: 0 changed, 3 unchanged`). La aplicación parcial previa es segura porque el diff es idempotente.
- Coste estimado: 987,476 s × 0,75 €/h = **~0,206 €**.

### Run 2 — `1077849249352528` (tarea `48781836057191`): SUCCESS

- Inicio 14:15:06 +01:00; duración total **606,907 s** (10 min 07 s): setup 442 s + ejecución 164 s; `TERMINATED`/`SUCCESS`, `rc=0`.
- Salida del notebook:
  ```json
  {"catalog": "job_offers_dev", "changes": 110, "environment": "dev", "statements": 110, "statements_executed": 110, "status": "ok", "summary": {"catalog_comment": 0, "catalog_tags": 0, "column_comment": 51, "column_tags": 51, "schema_comment": 1, "schema_tags": 1, "table_comment": 3, "table_tags": 3}}
  ```
- 110/110 sentencias restantes (12 de columnas de la vista `gold.v_fact_offer_skills_all` con `COMMENT ON COLUMN`/`SET TAG ON COLUMN` + 98 de `ops`: esquema, 3 tablas y 45 columnas). Total aplicado: 872 + 110 = **982 sentencias**.
- Coste estimado: 606,907 s × 0,75 €/h = **~0,126 €**.

### Run 3 — `240474748497327` (tarea `303440797050969`): SUCCESS, idempotencia

- Inicio 14:26:03 +01:00; duración total **202,165 s** (3 min 22 s): setup 142 s + ejecución 59 s; `TERMINATED`/`SUCCESS`, `rc=0`.
- Salida del notebook (y `jobs get-run-output`):
  ```json
  {"catalog": "job_offers_dev", "changes": 0, "environment": "dev", "statements": 0, "statements_executed": 0, "status": "ok", "summary": {"catalog_comment": 0, "catalog_tags": 0, "column_comment": 0, "column_tags": 0, "schema_comment": 0, "schema_tags": 0, "table_comment": 0, "table_tags": 0}}
  ```
- El notebook imprime `0 changes` y no ejecuta ninguna sentencia DDL.
- Coste estimado: 202,165 s × 0,75 €/h = **~0,042 €**.

## Verificación por CLI de solo lectura (sin SQL warehouse)

### Cobertura total con inventario vivo saneado

- Se construyó `evidence/t06-dev-live-inventory.json` con CLI/API de solo lectura: `catalogs get`, `schemas get` ×4, `tables list` ×4, `tables get` ×28 y `GET /api/2.1/unity-catalog/entity-tag-assignments/{tipo}/{nombre}/tags` (491 consultas de tags), sin escribir en UC ni usar el warehouse.
- Resultado: **28/28 tablas y 458/458 columnas con comentario**, **28/28 tablas y 458/458 columnas con tags**, catálogo con comentario (65 caracteres) y 2 tags, 4/4 esquemas con comentario y 3 tags cada uno (`layer`, `domain`, `managed_by`).
- Validación offline contra ese inventario vivo:
  - `python databricks_notebooks/catalog_metadata/cli.py validate --metadata-dir databricks_notebooks/catalog_metadata/metadata --inventory specs/015-Catalog-Metadata/evidence/t06-dev-live-inventory.json --catalog job_offers_dev` → **rc=0**: `ok=true`, `tables_live=28`, `columns_live=458`, `tables_described=31`, `columns_described=497`, `tables_excluded=0`, `environment_exceptions=3`, `environment_exceptions_applied=3`.
  - `python databricks_notebooks/catalog_metadata/cli.py ddl --dry-run --metadata-dir databricks_notebooks/catalog_metadata/metadata --inventory specs/015-Catalog-Metadata/evidence/t06-dev-live-inventory.json --catalog job_offers_dev --json` → **rc=0**: `ok=true`, **`changes=0`**, `statements=[]`, todos los contadores de `summary` a 0.
- Consistente con el run 3 (0 cambios leídos por el notebook vía `information_schema` del clúster del job).

### Comprobaciones representativas (`catalogs get`, `schemas get`, `tables get` + API de tags)

| Objeto | Comentario | Tags |
|---|---|---|
| Catálogo `job_offers_dev` | sí (65 car.) | `domain=job_offers`, `managed_by=talent-market-lens` |
| Esquemas `bronze` / `silver` / `gold` / `ops` | sí (160 / 143 / 106 / 120 car.) | `layer=<esquema>`, `domain=job_offers`, `managed_by=talent-market-lens` |
| `bronze.indeed` (37/37 columnas con comentario y tags) | sí (194 car.) | `layer=bronze`, `domain=job_offers`, `freshness=weekly`, `managed_by=talent-market-lens`; `job_key`: `sensitivity=none` |
| `silver.offers_indeed` (31/31) | sí (222 car.) | `layer=silver`, `domain=job_offers`, `freshness=weekly`, `managed_by=talent-market-lens`; `description_clean`: `sensitivity=internal` |
| `gold.fact_offers` (48/48) | sí (293 car.) | `layer=gold`, `domain=job_offers`, `freshness=weekly`, `managed_by=talent-market-lens`; `job_id`: `sensitivity=none`; `description_clean`: `sensitivity=internal`; `ai_confidence`: `sensitivity=internal` |
| `gold.v_fact_offer_skills_all` (VIEW; 6/6) | sí (226 car.) | `layer=gold`, `domain=job_offers`, `freshness=weekly`, `managed_by=talent-market-lens`; `Confidence`: `sensitivity=internal` (columna de vista aplicada con `COMMENT ON COLUMN`/`SET TAG ON COLUMN`) |
| `ops.ai_extraction_runs` (25/25) | sí (173 car.) | `layer=ops`, `domain=job_offers`, `freshness=weekly`, `managed_by=talent-market-lens`; `run_id` y `status`: `sensitivity=internal` |
| `ops.run_metrics` (13/13) | sí (154 car.) | `layer=ops`, `domain=job_offers`, `freshness=weekly`, `managed_by=talent-market-lens`; `run_id`: `sensitivity=internal` |

Comandos usados (solo lectura, sin tokens/SAS en la evidencia):

```text
databricks catalogs get job_offers_dev --profile vs_code -o json
databricks schemas get job_offers_dev.<bronze|silver|gold|ops> --profile vs_code -o json
databricks tables get job_offers_dev.<schema>.<tabla> --profile vs_code -o json
databricks api get /api/2.1/unity-catalog/entity-tag-assignments/<catalogs|schemas|tables|columns>/<nombre>/tags --profile vs_code
databricks warehouses list --profile vs_code -o json
```

## Tests ejecutados

- `python -m pytest databricks_notebooks/tests/test_catalog_metadata_validate.py databricks_notebooks/tests/test_catalog_metadata_ddl.py -q` → 74 passed (con los filtros documentados `-k` intactos).
- `python -m pytest databricks_notebooks/tests/test_catalog_metadata_state.py databricks_notebooks/tests/test_catalog_metadata_validate.py databricks_notebooks/tests/test_catalog_metadata_ddl.py -q` → **84 passed** (incluye 10 tests nuevos de estado/wrapper/job, 3 de DDL de vistas y 1 de validación con inventario vivo de un catálogo).
- `python databricks_notebooks/catalog_metadata/cli.py validate --metadata-dir databricks_notebooks/catalog_metadata/metadata` (prod y dev con `inventory_reference.json`) → rc=0 en ambos; `ddl --dry-run` dev → rc=0 (982 sentencias; las 12 de columnas de vista ya con `COMMENT ON COLUMN`/`SET TAG ON COLUMN`).

## Coste

| Run | Duración total | Base de cálculo | Coste estimado |
|---|---|---|---|
| `443701571308439` (fallido corregido) | 987,476 s | 0,75 €/h × duración | ~0,206 € |
| `1077849249352528` (reanudación, 110 cambios) | 606,907 s | 0,75 €/h × duración | ~0,126 € |
| `240474748497327` (idempotencia, 0 cambios) | 202,165 s | 0,75 €/h × duración | ~0,042 € |
| **Total T-06** | **1.796,548 s (29,94 min)** | ~0,75 €/h de job clásico | **~0,374 € ≈ 0,37 €** |

- Techo operativo de T-06+T-07: **1 €**; consumido en T-06: **~0,37 €**; remanente ~0,63 € para el run de prod de T-07.
- `docs/costs.md` actualizado con la sección de la spec 015.
- **`[NO VERIFICADO]`:** importe real facturado en DBU/VM/disco (Account Console/Azure Cost Analysis) y coste del run de producción de T-07 (pendiente). No se ha usado ni despertado el SQL warehouse; 0 € de SQL warehouse/tokens IA en T-06.
- **`[NO VERIFICADO]`:** suite completa de `databricks_notebooks/tests` (solo se ejecutaron los tests del componente y los de la spec 015); la validación real en prod queda para T-07.

## Alcance de `validate.py` con inventario vivo de un solo catálogo y rama `UNSET TAG ON COLUMN`

- **Alcance de `validate.py`:** el job vivo construye el inventario leyendo solo el catálogo destino (`job_offers_dev`) mediante `information_schema`. En ese caso de un solo catálogo, `validate._check_coverage` omite la comprobación «tabla declarada con `environment_exceptions` que no existe en ningún catálogo del inventario», porque no hay otro catálogo contra el que contrastarla; las 3 tablas solo-prod con excepción `dev` (`silver.linkedin_companies`, `gold.v_ai_review_sample`, `ops.ai_review`) están ausentes de `job_offers_dev` por diseño. La comprobación sigue activa offline cuando el inventario contiene varios catálogos (`inventory_reference.json`: `job_offers` y `job_offers_dev`), y no cambian el rechazo de excepciones que cubren todos los entornos (`dev` y `prod`), la exigencia de declarar el objeto en `tables` con motivo no vacío ni la cobertura estricta de tablas/columnas vivas. Tests: `test_coverage_environment_exception_validation_edge_cases` (dos catálogos, `ghost_table` rechazado) y `test_coverage_environment_exception_single_live_catalog_skips_cross_catalog_check` (un catálogo vivo, excepción aplicada).
- **`[NO VERIFICADO]` en vivo — rama de reemplazo de tag con `UNSET TAG ON COLUMN`:** el run 2 aplicó `COMMENT ON COLUMN` y `SET TAG ON COLUMN` en las 6 columnas de la vista `gold.v_fact_offer_skills_all` (por ejemplo `Confidence` con `sensitivity=internal`), partiendo de columnas de vista sin tags previos; por tanto esa sintaxis queda verificada en vivo. En cambio, el caso de reemplazar un tag ya existente (valor distinto, con `UNSET TAG ON COLUMN` seguido de `SET TAG ON COLUMN`) **no se ejercitó en vivo** en T-06: solo está cubierto por el test unitario `test_ddl_view_column_tag_update_unsets_then_sets` y queda `[NO VERIFICADO]` en UC/DBR 17.3 hasta una comprobación futura (recomendado en T-07 o en un cambio controlado de dev).

## Correcciones tras `verifier-T-06.md` (2026-12-17)

- **MAYOR resuelto (documentación):** `specs/015-Catalog-Metadata/plan.md` actualizado con la sintaxis real de columnas de vista en DBR 17.3 (`COMMENT ON COLUMN`; ``SET TAG ON COLUMN `key` = `value` ``; ``UNSET TAG ON COLUMN `key` `` previo solo al reemplazar un tag declarado existente), el motivo (`ALTER TABLE <vista> ALTER COLUMN` falla con `EXPECT_TABLE_NOT_VIEW`), la aclaración de la política de tags (se mantiene «no se emite `UNSET TAGS`» y la excepción puntual es `UNSET TAG ON COLUMN` en columnas de vista) y la nota de alcance de `validate.py` con inventario vivo de un solo catálogo.
- **INFO resuelto:** docstring de `databricks_notebooks/catalog_metadata/ddl.py` alineado con la excepción puntual de `UNSET TAG ON COLUMN` (sin cambios de lógica).
- **MENOR documentado:** esta sección añade el `[NO VERIFICADO]` explícito de la rama `UNSET TAG ON COLUMN` en vivo y el alcance de `validate.py` con inventario de un solo catálogo.
- Sin cambios de lógica adicionales, sin nuevos runs del job y sin tocar prod; tests re-ejecutados: 84 passed.
