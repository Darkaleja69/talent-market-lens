# T-04 — Generador de DDL/aplicación, certificación y job del bundle

- **Fecha:** 2026-12-18
- **Rama / worktree:** `spec/016-genie-ontology` · `talent-market-lens-016` (base `d8677f6`; cambios T-04 en working tree, sin commit)
- **Alcance:** diff/DDL/REST idempotente real en el módulo puro, certificación, 3 Pages aprobadas, wrapper `genie_ontology_apply.ipynb`, job `resources/genie_ontology.job.yml`, paridad en el job, tests offline y resolución de la CLI `ddl --dry-run`.
- **Coste:** **0 €** — sin SQL warehouse, sin jobs, sin deploy, sin escrituras en Unity Catalog, sin dependencias nuevas (biblioteca estándar + pytest). Solo se ejecutaron lecturas CLI/REST de solo lectura para comprobar el comando `ddl --dry-run` y `bundle validate -t dev`; warehouse `STOPPED` antes y después.

## 1. Decisiones de diseño (T-04)

1. **Plan DDL/REST puro (`ddl.py`):** `build_plan` / `build_plan_from_directory`
   reciben la configuración cargada, el inventario gold offline y un snapshot
   del estado vivo normalizado (`normalize_live_state`). El plan devuelve
   `ok`, `changes`, `statements` (SQL), `rest_operations`, `managed_objects`,
   `referenced_objects`, `summary`, `errors` y `warnings`; nunca aplica cambios.
   - **Metric views:** YAML renderizado al catálogo concreto sin
     `${var.catalog}`; si falta se emite `CREATE VIEW
     <catálogo>.gold.<nombre> WITH METRICS LANGUAGE YAML AS $$<yaml>$$`; si
     existe con definición viva distinta (se normalizan CRLF/LF, espacios
     exteriores y se acepta YAML envuelto en DDL `... AS $$...$$` o
     `SHOW CREATE`) se emite `ALTER VIEW <catálogo>.gold.<nombre> AS
     $$<yaml>$$`; si coincide, 0 sentencias. Un objeto vivo con el mismo nombre
     que no sea metric view es conflicto y falla el plan.
   - **Certificación:** `SET TAG ON TABLE <catálogo>.gold.<nombre>
     \`system.certification_status\` = \`certified\`` solo cuando el tag falta
     (en tablas gold expuestas y metric views); si nuestra clave existe con otro
     valor se emite `UNSET TAG` + `SET TAG` solo para esa clave. No se emite
     ningún `UNSET`/`SET` sobre tags ajenos (probado con tags extranjeros en
     tablas y metric views).
   - **Objetos gestionados vs fuente/referenciados:** las metric views
     ausentes, las Pages ausentes y el dominio declarado ausente (si se aprueba
     `ontology/domains.json`) se crean en el diff; si faltan el catálogo, el
     esquema `gold`, una tabla gold declarada, una columna del inventario gold
     en la tabla viva, el dominio de sistema `General` usado por una Page o una
     metric view referenciada por certificación/agente no declarada en
     `metric_views/*.json`, el plan devuelve `ok=false`, `changes=0`,
     `statements=[]` y `rest_operations=[]` (sin cambios parciales).
   - **Dominios condicionales:** soporte con `ontology/domains.json` de fixture
     (`POST /api/2.0/domains?domain_id=<name>`, `PATCH
     /api/2.0/domains/<id>` con `update_mask=description`); el dominio de
     sistema `General` no se crea ni se modifica. En el repo real **no existe**
     `ontology/domains.json` (dominio de catálogo pendiente de aprobación,
     decisión 2026-12-18).
   - **Pages por REST:** emparejamiento por dominio + `display_name`; creación
     `POST /api/2.0/knowledge/pages`; actualización `PATCH
     /api/2.0/knowledge/pages/<id>` con `update_mask` de los campos cambiados
     (`description`, `body`, `synonyms`, `state`). El nombre `pages/<id>` lo
     asigna Unity Catalog. Operaciones REST expuestas en `rest_operations` con
     `method`, `path`, `body` y `query` opcional.
2. **Pages y dominio de sistema `General`:** las 3 Pages aprobadas se versionan
   en `databricks_notebooks/genie_ontology/ontology/pages/`:
   `methodology_freshness` (metodología y frescura), `semantic_model_kpis`
   (modelo semántico y KPIs) y `table_relationships_recipes` (relaciones entre
   tablas y recetas ES/EN con filtros y cruces). Contenido en inglés, sin PII
   ni la columna interna prohibida, sin duplicar definiciones técnicas de joins
   del agente. Como el dominio propio del catálogo no está aprobado, usan el
   dominio de sistema existente `General` (`system.general_domain`, T-01) y
   estado `DRAFT` (publicar exige permisos de Page Manager/Domain Admin,
   `[NO VERIFICADO]` hasta T-06). Cambio mínimo de contrato: `validate.py`
   admite `domain: "General"` sin `ontology/domains.json` y
   `validate --require-complete` trata la sección `domains` como opcional
   (aviso) mientras todas las Pages usen `General`; con un dominio propio,
   `domains.json` sigue siendo obligatorio. Documentado en README/plan/tests.
3. **Certificación real (`certification.json`):** 11 tablas/vistas gold de
   negocio (todas las de `gold` salvo `v_ai_review_sample`, de
   operación/revisión) + las 6 metric views (17 objetos), cada uno con motivo.
4. **Wrapper (`databricks_notebooks/genie_ontology_apply.ipynb`):**
   - Lee el estado vivo en el clúster del job con Spark SQL de solo lectura
     (`ddl.build_live_state_queries`: `SHOW CATALOGS/SCHEMAS`,
     `information_schema.tables/columns/table_tags` y `DESCRIBE TABLE EXTENDED
     <catálogo>.gold.<metric_view> AS JSON`) y con `GET` REST de dominios y
     Pages usando el token de contexto del notebook (nunca SQL warehouse).
   - Llama a `ddl.build_plan`; si falla la validación o falta un objeto
     fuente/referenciado, imprime los errores y falla sin ejecutar sentencias
     ni operaciones REST. Si `changes == 0` imprime `0 changes`; si no, aplica
     primero las sentencias SQL y después las operaciones REST.
   - Calcula la paridad de las medidas contra `benchmark/parity.json` con
     `parity.py`: consultas `SELECT MEASURE(\`medida\`) FROM
     <catálogo>.gold.<metric_view>` para KPIs globales y con filtros
     estructurados para los 4 ejemplos RF-10 y el top skill (`skill='Python'`
     a partir de `top_skill_name`); omite los 6 KPIs solo-export
     `salary_insights_spain_*`; aplica las tolerancias declaradas. Imprime el
     resumen saneado (IDs/estado/valores agregados, sin PII) y falla tras
     registrar el resumen si la paridad no es conforme.
5. **Resolución de la CLI `ddl --dry-run`:** deja de ser stub. Sin
   `--live-state <json>` lee el estado vivo en solo lectura con el CLI de
   Databricks (REST: `catalogs/schemas/tables get`, `tables list`,
   `entity-tag-assignments list tables`, `api get /api/2.0/domains` y
   `/api/2.0/knowledge/pages`; nunca SQL warehouse; resuelve el perfil único
   válido, `DATABRICKS_CONFIG_PROFILE`/`DATABRICKS_PROFILE` o `--profile`). Con
   `--live-state <json>` es completamente offline (tests y reproducible). El
   comando de RF-4 sigue siendo válido sin cambiar `spec.md`; se actualizaron
   `tasks.md` (T-05/T-07 con `--config-dir`) y `convergence.md` manteniendo la
   prueba equivalente. Si `tables get` no devolviera `view_definition` para una
   metric view en Databricks, se usará `--live-state` con el snapshot leído en
   el clúster (pendiente de comprobar en T-05).
6. **Job del bundle (`resources/genie_ontology.job.yml`):** job
   `genie_ontology`, sin schedule, tarea `apply_genie_ontology` con
   `catalog: ${var.catalog}` y `config_dir`, clúster de job single-node
   (`Standard_D4ds_v4`, DBR `17.3.x-scala2.13`, `is_single_node: true`), sin
   SQL warehouse y sin tocar `elt`.

## 2. Ficheros creados / modificados (T-04)

- Nuevos:
  - `databricks_notebooks/genie_ontology/parity.py`
  - `databricks_notebooks/genie_ontology/certification.json`
  - `databricks_notebooks/genie_ontology/ontology/pages/methodology_freshness.json`
  - `databricks_notebooks/genie_ontology/ontology/pages/semantic_model_kpis.json`
  - `databricks_notebooks/genie_ontology/ontology/pages/table_relationships_recipes.json`
  - `databricks_notebooks/genie_ontology_apply.ipynb`
  - `resources/genie_ontology.job.yml`
  - `databricks_notebooks/tests/test_genie_ontology_ddl.py`
  - `databricks_notebooks/tests/fixtures/genie_ontology/live/valid_live_state.json`
  - `specs/016-Genie-Ontology/evidence/t04-ddl.md`
- Modificados:
  - `databricks_notebooks/genie_ontology/ddl.py` (diff/DDL/REST real, lectores
    puros de estado vivo Spark/CLI, clasificación gestionados/referenciados)
  - `databricks_notebooks/genie_ontology/cli.py` (`ddl --dry-run` con estado
    vivo de solo lectura CLI/REST o `--live-state`, salida SQL + REST, sin stub)
  - `databricks_notebooks/genie_ontology/model.py` (constantes del dominio de
    sistema `General` y rutas REST)
  - `databricks_notebooks/genie_ontology/validate.py` (Pages en dominio
    `General` sin `domains.json`; `domains` opcional en `--require-complete`
    cuando todas las Pages usan `General`)
  - `databricks_notebooks/genie_ontology/README.md` (contrato definitivo, DDL,
    Pages/dominio, wrapper, job, comandos y fixtures)
  - `databricks_notebooks/tests/test_genie_ontology_validate.py` (tests T-02
    actualizados al DDL real; expectativas de secciones reales; helper de
    snapshot vivo para el comando real)
  - `specs/016-Genie-Ontology/{plan.md,tasks.md,convergence.md,evidence.md}`
- Sin cambios: `spec.md`, dependencias, `elt`, `catalog_metadata/` y datos de
  catálogo reales. No se creó `ontology/domains.json`.

## 3. Comandos ejecutados y resultados

| Comando | Resultado |
|---|---|
| `python -m pytest databricks_notebooks/tests/test_genie_ontology_ddl.py -q` | **35 passed** |
| `python -m pytest databricks_notebooks/tests/test_genie_ontology_validate.py -q` | **111 passed** |
| `python -m pytest databricks_notebooks/tests/test_genie_ontology_validate.py -q -k "domains or pages or load"` | **24 passed**, 87 deselected |
| `python databricks_notebooks/genie_ontology/cli.py validate --config-dir databricks_notebooks/genie_ontology` | **rc=0**; `ok=true`, 6 metric views, 3 Pages, 37 KPIs de paridad; secciones presentes `metric_views`, `certification`, `pages`, `benchmark_parity`; avisos de `domains` opcional (Pages en `General`), `agents` y `benchmark_questions` pendientes |
| `python databricks_notebooks/genie_ontology/cli.py render --check --config-dir databricks_notebooks/genie_ontology` | **rc=0**; `YAML versionado sincronizado: 6 fichero(s)` |
| `databricks bundle validate -t dev --profile vs_code` | **Validation OK!** (bundle `talent-market-lens`, target `dev`; sin deploy) |
| `databricks warehouses list --profile vs_code -o json` (antes y después) | **`STOPPED`** (`num_clusters=0`) en ambos momentos; sin SQL ni despertares |
| `python databricks_notebooks/genie_ontology/cli.py ddl --dry-run --config-dir databricks_notebooks/genie_ontology --catalog job_offers_dev --json` (solo lectura CLI/REST, sin aplicar) | rc=0; plan válido para dev sin cambios aplicados: 26 cambios previstos (6 metric views a crear, 17 tags de certificación, 3 Pages a crear), 0 errores; confirma la lectura viva de catálogo/esquema/tablas/columnas/tags/dominio `General`/Pages sin SQL warehouse |
| Comprobación de sintaxis de las celdas de código de `genie_ontology_apply.ipynb` con Python `ast.parse` | OK (7 celdas en total: 6 celdas de código + 1 Markdown; sin ejecutar en Spark) |

## 3.b Correcciones de verificación T-04 (m-1, m-2)

- **m-1:** `build_live_state_from_spark_rows` retira el nombre de `tables` si
  `DESCRIBE TABLE EXTENDED ... AS JSON` confirma `type=METRIC_VIEW` aunque
  `information_schema.tables` lo reportara con otro `table_type`; la ruta CLI
  hace lo análogo cuando `tables get` devuelve una definición YAML de metric
  view con `table_type` distinto, y el plan no marca conflicto si el nombre
  también está en `metric_views`. Test offline nuevo:
  `test_ddl_live_state_describe_metric_view_removes_duplicate_table_entry`
  (builder Spark, plan sin falso conflicto y builder CLI).
- **m-2:** evidencia corregida a 7 celdas totales del notebook (6 de código + 1
  Markdown), sintaxis OK con `ast.parse`.
- Re-ejecución tras las correcciones: `test_genie_ontology_ddl.py` **35 passed**
  y `test_genie_ontology_validate.py` **111 passed**.

## 4. `[NO VERIFICADO]`

- Ejecución real en Unity Catalog/DBR 17.3 de `CREATE VIEW ... WITH METRICS
  LANGUAGE YAML`, `ALTER VIEW ... AS $$...$$` y del YAML de las 6 metric views:
  **T-05**.
- Sintaxis real de `SET TAG ON TABLE` sobre metric views y visibilidad de sus
  tags en `information_schema.table_tags` (y lectura de `view_definition` de
  metric views por REST `tables get`): **T-05**.
- Permiso `ASSIGN` sobre `system.certification_status` (heredado de T-01) y
  ejecución real del wrapper/job: **T-05/T-07**.
- Escritura REST de Pages (`POST/PATCH /api/2.0/knowledge/pages`) con el token
  del job y permisos de publicación (`DRAFT` → `PUBLISHED`): **T-06/T-08**.
- Paridad viva del job contra `benchmark/parity.json` (el `data_date` del
  snapshot vivo debe coincidir o refrescarse antes de T-05/T-07/T-10) y
  sintaxis real de las consultas `MEASURE(...)` sobre metric views: **T-05/T-07**.
- Contenido de `AGENTS.md`, RUNBOOK, `docs/costs.md` y cierre de convergencia:
  **T-11**.
