# T-07 — Aplicación en prod y verificación (spec 015)

- **Fecha:** 2026-12-17
- **Rama:** `spec/015-catalog-metadata` (worktree `talent-market-lens-015`, HEAD `0ee059f` con T-06 cerrada; sin commit en esta tarea)
- **Aprobación:** aprobación explícita de la persona para el deploy en prod y el run manual del job `catalog_metadata` sobre `job_offers`.
- **Alcance:** job propio `catalog_metadata` en prod (clúster de job single-node `Standard_D4ds_v4` / DBR `17.3.x-scala2.13`, sin schedule), verificación CLI/API de solo lectura de `job_offers`, inventario vivo prod saneado, validación/diff offline (idempotencia sin segundo run pagado) y coste. **No** se ejecutó el job semanal `elt` ni scrapers ni pipeline de datos; no se modificó código, tests, `spec.md`/`plan.md`/`tasks.md`/`convergence.md` ni los JSON de metadata.
- **Coste estimado T-07:** **~0,225 € ≈ 0,22 €** (run prod de 17 min 59 s a 0,75 €/h). **Acumulado T-06+T-07: ~0,60 € de 1 € de techo** (remanente ~0,40 €). Factura real DBU/Azure **`[NO VERIFICADO]`**.
- **SQL warehouse:** `STOPPED` (`num_clusters: 0`) antes de validar (14:56:17), antes del run (14:57:44), tras el run (15:15:57) y al cerrar (15:18:08). **0 sesiones SQL**; no se usó ni despertó el warehouse.

## Archivos

- Nuevos:
  - `specs/015-Catalog-Metadata/evidence/t07-prod-live-inventory.json`: inventario vivo prod saneado (solo nombres, tipos, nulabilidad, comentarios, tags y `table_type`; sin `owner`/`created_by`/IDs/ubicaciones/correos).
  - `specs/015-Catalog-Metadata/evidence/t07-prod-run.md`: este informe.
- Modificados:
  - `docs/costs.md`: sección de la spec 015 ampliada con el run de producción, coste estimado y acumulado T-06+T-07 frente al techo de 1 €.
  - `specs/015-Catalog-Metadata/evidence.md`: fila T-07.
- Sin cambios en `spec.md`, `plan.md`, `tasks.md`, `convergence.md`, código, tests ni JSON de `databricks_notebooks/catalog_metadata/metadata/`.

## Comandos y resultados (perfil `vs_code`, CLI v1.21.0)

```text
databricks warehouses list --profile vs_code -o json      -> STOPPED, num_clusters=0 (14:56:17 +01:00)
databricks bundle validate -t prod --profile vs_code      -> Validation OK! (rc=0, 14:57:11)
databricks bundle deploy -t prod --profile vs_code        -> rc=0 (14:57:18–14:57:30)
  Files: 94 uploaded, 0 deleted
  Resources: 2 created, 0 changed, 0 deleted, 4 unchanged
  Created jobs.catalog_metadata (job_id 264370933419799) y jobs.catalog_metadata.permissions
```

- Job prod `264370933419799` (`Catalog Metadata`): sin `schedule`, `max_concurrent_runs=1`, timeout 1200 s, tarea `apply_catalog_metadata` (`run_if=ALL_SUCCESS`, timeout 1200 s), `catalog=job_offers`, `metadata_dir` bajo `.../prod/files/databricks_notebooks/catalog_metadata/metadata`, clúster `tm-lens-catalog-metadata` (`Standard_D4ds_v4`, `17.3.x-scala2.13`, `is_single_node: true`, `DATA_SECURITY_MODE_DEDICATED`, `runtime_engine: STANDARD`, `kind: CLASSIC_PREVIEW`, `project=talent-market-lens`). El deploy no ejecuta el job; `elt`/`oneoff` quedaron sin cambios (4 recursos unchanged) y no se lanzó `elt`.

### Run manual de prod — `641644177354150` (tarea `38232469078925`)

- Inicio 14:57:44 +01:00; fin 15:15:43 +01:00; estado **`TERMINATED`/`SUCCESS`** (`rc=0`).
- Duración total **1.079,188 s (17 min 59 s)**: setup 382 s + ejecución 696 s.
- Salida del notebook (`jobs get-run-output`):
  ```json
  {"catalog": "job_offers", "changes": 1066, "environment": "prod", "statements": 1066, "statements_executed": 1066, "status": "ok", "summary": {"catalog_comment": 1, "catalog_tags": 1, "column_comment": 497, "column_tags": 497, "schema_comment": 4, "schema_tags": 4, "table_comment": 31, "table_tags": 31}}
  ```
- **1066/1066 sentencias aplicadas** en `job_offers`: catálogo (1 comentario + 1 tags), 4 esquemas (4 comentarios + 4 tags), 31 tablas/vistas (31 comentarios + 31 tags) y 497 columnas (497 comentarios + 497 tags). Sin errores.

## Verificación CLI/API de solo lectura de `job_offers` (sin SQL warehouse)

### Cobertura total con inventario vivo saneado

- Construido `evidence/t07-prod-live-inventory.json` con CLI/API de solo lectura: `catalogs get`, `schemas get` ×4, `tables list` ×4, `tables get` ×31 y `GET /api/2.1/unity-catalog/entity-tag-assignments/{tipo}/{nombre}/tags` (533 consultas de tags), sin escrituras en UC.
- Resultado:
  - Catálogo `job_offers`: comentario de 65 caracteres y 2 tags (`domain=job_offers`, `managed_by=talent-market-lens`).
  - 4 esquemas con comentario y 3 tags cada uno (`layer`, `domain`, `managed_by`): `bronze` 4 tablas / 149 columnas; `silver` 11 / 164; `gold` 12 / 122; `ops` 4 / 62. Comentarios de 160 / 143 / 106 / 120 caracteres.
  - **31/31 tablas y 497/497 columnas con comentario**, **31/31 tablas y 497/497 columnas con tags**; 0 exclusiones.
- Validación offline contra el inventario vivo prod:
  - `python databricks_notebooks/catalog_metadata/cli.py validate --metadata-dir databricks_notebooks/catalog_metadata/metadata --inventory specs/015-Catalog-Metadata/evidence/t07-prod-live-inventory.json --catalog job_offers` → **rc=0**; `ok=true`, `tables_live=31`, `columns_live=497`, `tables_described=31`, `columns_described=497`, `tables_excluded=0`, `environment_exceptions=3`, `environment_exceptions_applied=0`.
  - `python databricks_notebooks/catalog_metadata/cli.py ddl --dry-run --metadata-dir databricks_notebooks/catalog_metadata/metadata --inventory specs/015-Catalog-Metadata/evidence/t07-prod-live-inventory.json --catalog job_offers --json` → **rc=0**; `ok=true`, **`changes=0`**, `statements=[]`, `summary` con todos los contadores a 0 (idempotencia en prod verificada offline, sin segundo run pagado).

### Muestras representativas (`catalogs get`, `schemas get`, `tables get` + API de tags)

| Objeto | Comentario | Tags |
|---|---|---|
| Catálogo `job_offers` | sí (65 car.) | `domain=job_offers`, `managed_by=talent-market-lens` |
| Esquemas `bronze` / `silver` / `gold` / `ops` | sí (160 / 143 / 106 / 120 car.) | `layer=<esquema>`, `domain=job_offers`, `managed_by=talent-market-lens` |
| `bronze.indeed` (37/37 columnas con comentario y tags) | sí (194 car.) | `layer=bronze`, `domain=job_offers`, `freshness=weekly`, `managed_by=talent-market-lens`; `job_key`: `sensitivity=none` |
| `silver.linkedin_companies` (solo prod; 5/5) | sí (180 car.) | `layer=silver`, `domain=job_offers`, `freshness=static`, `managed_by=talent-market-lens`; `company_name`: `sensitivity=none` |
| `silver.offers_indeed` (31/31) | sí (222 car.) | `layer=silver`, `domain=job_offers`, `freshness=weekly`, `managed_by=talent-market-lens`; `description_clean`: `sensitivity=internal` |
| `gold.fact_offers` (48/48) | sí (293 car.) | `layer=gold`, `domain=job_offers`, `freshness=weekly`, `managed_by=talent-market-lens`; `job_id`: `sensitivity=none`; `description_clean`, `ai_confidence`, `ai_salary_min`: `sensitivity=internal` |
| `gold.v_fact_offer_skills_all` (VIEW; 6/6) | sí (226 car.) | `layer=gold`, `domain=job_offers`, `freshness=weekly`, `managed_by=talent-market-lens`; `Confidence`: `sensitivity=internal`; `JobID`: `sensitivity=none` |
| `gold.v_ai_review_sample` (VIEW solo prod; 17/17) | sí (190 car.) | `layer=gold`, `domain=job_offers`, `freshness=weekly`, `managed_by=talent-market-lens`; `review_status`: `sensitivity=internal` |
| `ops.ai_review` (solo prod; 17/17) | sí (213 car.) | `layer=ops`, `domain=job_offers`, `freshness=weekly`, `managed_by=talent-market-lens`; `review_id`, `sample_key`, `run_id`, `source_scraper`, `job_id`: `sensitivity=internal` |
| `ops.ai_extraction_runs` (25/25) | sí (173 car.) | `layer=ops`, `domain=job_offers`, `freshness=weekly`, `managed_by=talent-market-lens`; `run_id` y `status`: `sensitivity=internal` |

Comandos usados (solo lectura, sin tokens/SAS en la evidencia):

```text
databricks catalogs get job_offers --profile vs_code -o json
databricks schemas get job_offers.<bronze|silver|gold|ops> --profile vs_code -o json
databricks tables get job_offers.<schema>.<tabla> --profile vs_code -o json
databricks api get /api/2.1/unity-catalog/entity-tag-assignments/<catalogs|schemas|tables|columns>/<nombre>/tags --profile vs_code
databricks warehouses list --profile vs_code -o json
```

## Coste

| Run / bloque | Duración | Base de cálculo | Coste estimado |
|---|---|---|---|
| T-06 (dev, 3 runs: `443701571308439`, `1077849249352528`, `240474748497327`) | 1.796,548 s (29,94 min) | 0,75 €/h | ~0,374 € |
| **T-07 run prod `641644177354150`** | **1.079,188 s (17 min 59 s)** | 0,75 €/h | **~0,225 €** |
| **Acumulado T-06 + T-07** | **2.875,736 s (47,93 min)** | 0,75 €/h | **~0,599 € ≈ 0,60 €** |

- Techo operativo de T-06+T-07: **1 €**; consumido **~0,60 €**; remanente **~0,40 €**.
- `docs/costs.md` actualizado con T-07 y el acumulado.
- **`[NO VERIFICADO]`:** importe real facturado en DBU/VM/disco (Account Console/Azure Cost Analysis); el coste es la estimación por duración con la referencia de 0,75 €/h de jobs clásicos.
- **`[NO VERIFICADO]`:** suite completa de `databricks_notebooks/tests` (no se ejecutaron tests en T-07; T-06 dejó 84 passed del componente).
- **`[NO VERIFICADO]` en vivo:** rama de reemplazo de tag con `UNSET TAG ON COLUMN` en columna de vista; prod partió de columnas sin tags previos, por lo que `COMMENT ON COLUMN` y `SET TAG ON COLUMN` sí se aplicaron en vivo (31/31 tablas y 497/497 columnas con comentario/tags) pero el reemplazo con `UNSET TAG` previo sigue cubierto solo por test unitario.
- Idempotencia en prod: comprobada con `ddl --dry-run` offline contra el inventario vivo (`0 changes`) y precedente de dev (run 3 `0 changes`); no se ejecutó un segundo run de prod pagado.
