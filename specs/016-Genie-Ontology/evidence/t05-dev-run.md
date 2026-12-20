# T-05 — Aplicación dev, paridad y certificación

- **Fecha:** 2026-12-18
- **Rama / worktree:** `spec/016-genie-ontology` · `talent-market-lens-016`
- **Alcance:** `bundle validate`/`deploy`/`run` en `dev` (`job_offers_dev`), doble ejecución del job `genie_ontology` (aplicación e idempotencia), verificación por CLI/API de solo lectura de las 6 metric views, la certificación de 17 objetos y la conservación de tags ajenos, paridad calculada en el job, coste y estado del SQL warehouse.
- **Coste:** **~0,42 € estimados** (4 runs cortos del job; base 0,75 €/h; factura real DBU/Azure `[NO VERIFICADO]`); **0 despertares/sesiones de SQL warehouse**. Detalle en la sección 5 y en `docs/costs.md`.
- **SQL warehouse:** `STOPPED` (`num_clusters=0`, `2X-Small`) antes y después; no se ejecutó SQL en el warehouse ni se despertó.

## 1. Precondiciones y despliegue

| Comando | Resultado |
|---|---|
| `databricks warehouses list --profile vs_code -o json` (antes) | `STOPPED`, `num_clusters=0` |
| `databricks bundle validate -t dev --profile vs_code` | **Validation OK!** (target `dev`, bundle `talent-market-lens`) |
| `databricks bundle deploy -t dev --profile vs_code` | OK: job `genie_ontology` creado en dev (id `400799043323929`, sin schedule); 147 ficheros subidos y 1 recurso creado en el primer deploy; los redeploys posteriores subieron solo los ficheros modificados y dejaron 4 recursos sin cambios. Sin ejecución de jobs ni SQL. |

El job usa clúster de job single-node (`Standard_D4ds_v4`, DBR `17.3.x-scala2.13`), `catalog: ${var.catalog}` (`job_offers_dev`) y el wrapper `databricks_notebooks/genie_ontology_apply.ipynb`; no usa SQL warehouse.

## 2. Ejecuciones del job (dos aplicaciones con bugs de runtime corregidos + doble run final)

| Run (job run id) | Estado | Duración total (setup + ejecución) | Cambios | Nota |
|---|---|---|---|---|
| `431452146551150` | FAILED (`INTERNAL_ERROR`) | 516,275 s (442 s + 73 s) | 0 aplicados | Sentencia 1/23 falló: `METRIC_VIEW_INVALID_VIEW_DEFINITION` porque DBR 17.3 exige `decimal_places` como objeto `{type, places}` y el renderer emitía un entero. |
| `566544192380002` | FAILED (`INTERNAL_ERROR`) | 443,563 s (382 s + 60 s) | 0 aplicados | Sentencia 1/23 falló: DBR 17.3 no reconoce la clave `fields` en el YAML de metric views (solo `dimensions`; propiedades conocidas: `measures`, `version`, `joins`, `source`, `dimensions`, `comment`, `filter`, `materialization`). |
| `164448514095775` | **SUCCESS** | 573,592 s (443 s + 130 s) | **26 aplicados** (23 SQL + 3 REST) | **Aplicación dev:** 6 `CREATE VIEW ... WITH METRICS LANGUAGE YAML`, 17 `SET TAG ON TABLE ... system.certification_status = certified` (11 tablas/vistas gold + 6 metric views), 3 `POST /api/2.0/knowledge/pages` (Pages `DRAFT` en dominio de sistema `General`). Resumen del plan: `metric_view_create=6`, `certification_tag=17`, `page_create=3`, resto 0. |
| `1007405122570682` | **SUCCESS** | 496,799 s (382 s + 114 s) | **0** | **Idempotencia:** `status=ok`, `changes=0`, 0 sentencias ejecutadas, 0 operaciones REST ejecutadas; resumen del plan todo a 0. Es el segundo run consecutivo con el código corregido. |

- Salida saneada del run de aplicación (`164448514095775`, tarea `978054969560376`, `notebook_output.result`): `status="ok"`, `catalog="job_offers_dev"`, `changes=26`, `statements=23`, `statements_executed=23`, `rest_operations=3`, `rest_operations_executed=3`, `summary={"certification_tag":17,"domain_create":0,"domain_update":0,"metric_view_create":6,"metric_view_update":0,"page_create":3,"page_update":0}`.
- Salida saneada del run de idempotencia (`1007405122570682`, tarea `306229847590260`): `status="ok"`, `catalog="job_offers_dev"`, `changes=0`, `statements_executed=0`, `rest_operations_executed=0`, `summary` con los 7 contadores a 0.
- No se registraron errores de ejecución en las 31 consultas de paridad (`errors=0`): las 6 metric views son consultables con `MEASURE(...)` en el clúster del job.

## 3. Correcciones de runtime aplicadas en la rama (con tests offline)

1. **Formato YAML 1.1 de DBR 17.3 (`render.py`, `model.py`, YAML regenerados):**
   - `format.decimal_places` se renderiza como objeto `{type: "max", places: N}` (el entero plano provoca `METRIC_VIEW_INVALID_VIEW_DEFINITION` en DBR 17.3).
   - La lista de campos se renderiza como `dimensions:` (DBR 17.3 rechaza `fields`; el JSON fuente sigue usando `dimensions`).
   - Las claves `"on":` de los joins se entrecomillan para que YAML 1.1 no las interprete como booleano.
   - Para `format.type: "date"` se añaden `date_format: "year_month_day"` y `leading_zeros: true` (valores documentados para DBR 17.3).
2. **Idempotencia con la definición viva canónica (`ddl.py`):** la lectura REST `tables get` devuelve `view_definition` re-serializado (líneas en blanco, escalares sin comillas, expresiones largas plegadas) y sin los metadatos de agente (`comment` de campos, `display_name`, `synonyms`, `format`); la exposición de esos metadatos en Spark `DESCRIBE TABLE EXTENDED ... AS JSON` queda `[NO VERIFICADO]`. Se añade un parser YAML 1.1 de subconjunto (solo biblioteca estándar) y `metric_view_definitions_match`: compara el texto normalizado si coincide y, si no, compara `version`/`source`/`filter`/`joins`/`dimensions`/`measures` (`name` y `expr`) y los metadatos que el texto vivo exponga. Un cambio en la parte ejecutable sigue emitiendo `ALTER VIEW`; en el snapshot sin metadatos, un cambio solo de metadatos no visible en la definición canónica devolvía 0 changes y no emitía `ALTER VIEW` (**limitación inicial L-1/M-1**, después mitigada en §9 con la API REST 2.1 y el forzado explícito `--force-metric-view-metadata`/`force_metric_view_metadata`; documentada en `genie_ontology/README.md`, `convergence.md` RF-2/RF-4 y `docs/RUNBOOK.md` §9.11).
3. **Pages (`cli.py`, `genie_ontology_apply.ipynb`):** `GET /api/2.0/knowledge/pages` solo devuelve el resumen (sin `description`/`body`/`synonyms`); el lector CLI y el wrapper completan cada Page con `GET /api/2.0/knowledge/pages/<id>` antes de calcular el diff. Sin esto el segundo run habría emitido `PATCH` en las 3 Pages.
4. **Paridad en dev vs prod (`parity.py`, wrapper):** `parity_is_strict(catalog)` considera estricto cualquier catálogo distinto de `job_offers_dev` (producción y otros; usa `model.DEV_CATALOG`); `parity_is_blocking` hace fallar el job en esos catálogos si la paridad no es conforme **o si falta el resumen/referencia (`summary is None`, p. ej. sin `benchmark/parity.json`)**. En `job_offers_dev` la paridad contra la referencia prod (`benchmark/parity.json`, `data_date 2026-12-16`) es informativa/no bloqueante y registra el delta (`actual - expected`) por KPI en la salida y en el resumen del run; la paridad estricta/bloqueante se mantiene para producción.
5. **Tests offline actualizados:** `python -m pytest databricks_notebooks/tests/test_genie_ontology_ddl.py -q` → **39 passed**; `python -m pytest databricks_notebooks/tests/test_genie_ontology_validate.py -q` → **111 passed**. `cli.py validate --config-dir databricks_notebooks/genie_ontology` rc=0; `cli.py render --check --config-dir databricks_notebooks/genie_ontology` rc=0 (`6 fichero(s)`); `cli.py convergence --check specs/016-Genie-Ontology/convergence.md` rc=0. Fixtures YAML y `live/valid_live_state.json` regenerados; notebook con 6 celdas de código y sintaxis `ast.parse` OK.

## 4. Paridad calculada en el job (dev contra referencia prod)

Referencia: `databricks_notebooks/genie_ontology/benchmark/parity.json` (`data_date 2026-12-16`, export prod). Modo en el job de dev: `informational_dev` (`strict=false`, `blocking=false`); `ok=false` por las diferencias de snapshot dev/prod, sin bloquear.

- Resumen (idéntico en el run de aplicación y en el de idempotencia): **37** KPIs, **31** evaluados, **17** conformes, **14** con desviación, **6** omitidos (export-only `salary_insights_spain_*`), **0** errores.
- **17 conformes:** `companies_hiring`, `countries_hiring`, `offers_last_7_days`, `offers_last_30_days`, `remote_share_pct`, `hybrid_share_pct`, `on_site_share_pct`, `remote_friendly_share_pct`, `salary_disclosure_rate_pct`, `avg_min_salary_eur`, `top_skill_name`, `top_skill_demand`, `top_skill_share_pct`, `top_skill_median_salary_eur`, `example_role_country_month`, `example_skill_role_country`, `example_company_skill`.
- **14 con desviación (delta = observado dev − esperado prod):**

| KPI | Esperado (prod) | Observado (dev) | Delta |
|---|---:|---:|---:|
| `total_job_offers` | 38 886 | 38 863 | −23 |
| `cities_hiring` | 3 666 | 3 652 | −14 |
| `remote_offers` | 6 637 | 6 631 | −6 |
| `hybrid_offers` | 6 885 | 6 887 | +2 |
| `on_site_offers` | 3 433 | 3 434 | +1 |
| `offers_with_salary` | 11 433 | 11 432 | −1 |
| `avg_mid_salary_eur` | 78 976,02 | 78 977,4236 | +1,4036 |
| `median_mid_salary_eur` | 70 250 | 70 231 | −19 |
| `p25_mid_salary_eur` | 48 073 | 48 094,9795 | +21,9795 |
| `p75_mid_salary_eur` | 99 259,59 | 99 268,3058 | +8,7158 |
| `avg_max_salary_eur` | 90 983,29 | 90 985,5749 | +2,2850 |
| `median_min_salary_eur` | 59 572,36 | 59 562,4677 | −9,8923 |
| `median_max_salary_eur` | 80 536,91 | 80 525,7271 | −11,1829 |
| `example_ai_remote_country` | 1 | 0 | −1 |

Las cifras observadas de dev coinciden con las diferencias documentadas en T-01 (`fact_offers` dev 38 863 vs prod 38 886; cobertura IA dev menor). No se modifica `benchmark/parity.json` ni se relaja la paridad de producción: en `job_offers` el job seguirá fallando si algún KPI no está dentro de tolerancia (T-07).

## 5. Verificación por CLI/API de solo lectura tras la aplicación

| Comando | Resultado |
|---|---|
| `databricks tables list job_offers_dev gold --profile vs_code -o json` | **17** objetos: **11** tablas/vistas gold + **6** metric views. Sin objetos en otras capas. |
| `databricks tables get job_offers_dev.gold.<objeto> --profile vs_code -o json` (los 17) | 11 tablas/vistas con tipos `MANAGED`/`VIEW`; 6 metric views con `table_type=METRIC_VIEW` y `view_definition` no vacío que empieza por `version: 1.1` (longitudes 837–3 552 caracteres; definición canónica de UC). |
| `databricks entity-tag-assignments list tables job_offers_dev.gold.<objeto> --profile vs_code -o json` (los 17) | `system.certification_status=certified` en las **11 tablas/vistas gold** expuestas (`companies_complete_catalog`, `dim_calendar`, `dim_currency`, `dim_skill_list`, `fact_offer_benefits`, `fact_offer_certifications`, `fact_offer_languages`, `fact_offer_skills`, `fact_offer_skills_ai`, `fact_offers`, `v_fact_offer_skills_all`) y en las **6 metric views** (`offer_ai_adoption`, `offer_monthly_trend`, `offer_salary`, `offer_skills`, `offer_volume`, `offer_work_mode`). `v_ai_review_sample` no existe en dev y no se certifica. |
| `databricks entity-tag-assignments list catalogs job_offers_dev` y `... schemas job_offers_dev.gold` | Tags previos de catálogo y esquema **preservados**; los tags previos de las 11 tablas/vistas (`domain`, `freshness`, `layer`, `managed_by`) **preservados**; las metric views solo llevan el tag de certificación. **0 tags ajenos borrados.** |
| `databricks api get /api/2.0/knowledge/pages --profile vs_code` | **3 Pages** creadas en dominio de sistema `General`: `Methodology and data freshness`, `Semantic model and KPIs`, `Table relationships and question recipes`, estado `DRAFT`; contenido completo (descripción, cuerpo y sinónimos) verificado por `GET` individual y por el plan a 0 cambios. |
| `python databricks_notebooks/genie_ontology/cli.py ddl --dry-run --config-dir databricks_notebooks/genie_ontology --catalog job_offers_dev --profile vs_code` | **rc=0, `0 changes`** (0 sentencias, 0 operaciones REST; solo lecturas CLI REST; sin SQL warehouse). |
| `databricks warehouses list --profile vs_code -o json` (después) | `STOPPED`, `num_clusters=0` |

## 6. Coste y presupuesto

| Run | Duración total | Coste estimado (0,75 €/h) |
|---|---:|---:|
| `431452146551150` (fallido por `decimal_places`) | 516,275 s | ~0,108 € |
| `566544192380002` (fallido por `fields`) | 443,563 s | ~0,092 € |
| `164448514095775` (aplicación dev) | 573,592 s | ~0,119 € |
| `1007405122570682` (idempotencia, 0 cambios) | 496,799 s | ~0,103 € |
| **Total T-05** | **2 030,229 s (33,84 min)** | **~0,423 € ≈ 0,42 €** |

- El techo parcial de T-05 era **0,40 €** (32 min equivalentes); se supera **marginalmente en ~0,02 €** (~+0,023 €) por los dos runs fallidos con incompatibilidades reales de DBR 17.3 detectadas y corregidas en la misma rama. Con el acumulado de T-05 (~0,423 €), el techo de T-07 (0,25 €) y las 3 ventanas SQL presupuestadas (3 × ~0,43 € = ~1,29 €), el peor caso por techos suma **~1,963 € de 2 €: margen real ~0,037 €, no holgado**. La superación del techo parcial y los 4 runs (frente a 2–3 previstos) requieren **aprobación explícita de la persona antes de T-06** (`tasks.md`).
- `docs/costs.md` actualizado con motivo, identificador de run y coste estimado; factura real DBU/Azure **`[NO VERIFICADO]`** (método: duración × 0,75 €/h). 0 ventanas/sesiones SQL y 0 € de tokens de IA; sin cargos propios de Genie Agent observados (aún no hay agente creado).

## 7. `[NO VERIFICADO]` / pendiente

- Paridad estricta en producción (`job_offers`), run único de `genie_ontology` en prod, `ddl --dry-run` prod a 0 cambios y certificación en prod: **T-07** (requiere aprobación explícita).
- Verificación de las 3 Pages en dev, Genie Agent de dev, humo ES/EN (ventana SQL #1) y posible dominio aprobado: **T-06**.
- La omisión de metadatos de agente observada corresponde a la lectura REST `tables get` (`view_definition`); la exposición en Spark `DESCRIBE TABLE EXTENDED ... AS JSON` no se inspeccionó explícitamente y queda `[NO VERIFICADO]`. El wrapper es idempotente con la definición canónica y compara los metadatos si están presentes. En el snapshot sin metadatos, un cambio solo de `display_name`/`synonyms`/`format`/comentarios de campo no visible en la definición canónica devolvía 0 changes y no emitía `ALTER VIEW` (**limitación inicial L-1/M-1**, mitigada en §9 mediante la API REST 2.1 y el forzado determinista; registrada en `convergence.md` RF-2/RF-4 con responsable persona/orquestador y seguimiento T-06/T-09); vía principal en `docs/RUNBOOK.md` §9.11.
- En producción (cualquier catálogo distinto de `job_offers_dev`) la paridad es estricta y bloqueante también si falta `benchmark/parity.json` (m-2); en dev sigue informativa. El margen global por techos es ~0,037 € (1,963 € de 2 €), no holgado; se requiere aprobación de la persona antes de T-06 por el exceso de T-05 y los 4 runs.
- Factura real de DBU/VM/Azure y cargos del producto Genie Agent: **`[NO VERIFICADO]`**.

## 8. Ronda de correcciones de verificación T-05 (2026-12-18, coste 0 €)

- **M-1 (MAYOR):** limitación inicial L-1 de metadatos de agente no visibles en la definición canónica viva registrada en `convergence.md` RF-2/RF-4 con responsable (persona/orquestador) y seguimiento T-06/T-09; procedimiento manual seguro añadido en `docs/RUNBOOK.md` §9.11 (forzar `ALTER VIEW ... AS $$...$$` desde el JSON/YAML versionado en clúster de job o, con aprobación y coste/ventana ~0,43 €, en SQL; nunca en silencio ni prometiendo detección automática). Esta limitación inicial queda sustituida por el workaround de §9 (API REST 2.1 + forzado determinista).
- **m-1:** `genie_ontology/README.md` corregido: la paridad hace fallar el job en producción (`job_offers` y cualquier catálogo distinto de `job_offers_dev`); en dev es informativa.
- **m-2:** `parity_is_strict` usa `model.DEV_CATALOG` (estricto para cualquier otro catálogo) y `parity_is_blocking` bloquea en producción también si falta el resumen/referencia (`summary is None`); wrapper con `status="parity_failed" if parity_blocking else "ok"` y mensaje «no conforme o ausente»; test offline nuevo del caso prod sin paridad y dev informativa.
- **m-3:** corregida la redacción del coste/margen global en `docs/costs.md`, esta evidencia y `plan.md`: margen real ~0,037 € (~1,963 € de 2 € por techos), no holgado; aprobación explícita de la persona antes de T-06; T-06 incluido en pendientes.
- **INFO:** `convergence.md` RF-2 actualizado (6 metric views creadas/verificadas en dev; L-1; prod `[NO VERIFICADO]`); matiz REST vs Spark aclarado en esta evidencia; tests negativos de comparación (`version`/`source`/`filter`/`joins.on`), plan extremo a extremo con YAML canónico y `_fetch_pages_with_details` endurecido (exige detalle si falta cualquiera de `description`/`body`/`synonyms`/`state`; falla ante 404/error en vez de descartar la Page o caer al resumen). Tests offline: **39 + 111 passed**; `validate`, `render --check` y `convergence --check` rc=0. Sin red, sin CLI Databricks y sin SQL warehouse (coste 0 €).
- **Ronda 2 (m-4/i-5):** comando PowerShell de `docs/RUNBOOK.md` §9.11 corregido para no expandir `$$` (usa `chr(36) * 2` en Python y pasa el catálogo como argumento); validado con `python -c` sin ejecutar SQL (`job_offers_dev`: salida `ALTER VIEW job_offers_dev.gold.offer_volume AS $$version: 1.1...$$;`, 2 pares `$$`). Frases de esta evidencia (sección 3.4) y `plan.md` actualizadas: paridad estricta/bloqueante para cualquier catálogo distinto de `job_offers_dev` y también bloqueante si falta `benchmark/parity.json`. `pytest test_genie_ontology_ddl.py -q` → **39 passed**; sin red/CLI/SQL (coste 0 €).

## 9. Workaround L-1 exigido por la persona antes de T-06 (2026-12-18, coste 0 €)

- **Investigación viva (solo lectura, perfil `vs_code`, sin SQL warehouse):**
  - `databricks tables get job_offers_dev.gold.<metric_view> --profile vs_code -o json` devuelve `view_definition` canónico sin `comment` de campos, `display_name`, `synonyms` ni `format`; los comentarios de tabla/columna sí están, y `columns[].type_json` solo añade `metric_view.expr`, `metric_view.type` y `comment`.
  - `databricks api get /api/2.1/unity-catalog/tables/job_offers_dev.gold.<metric_view> --profile vs_code` sí expone en solo lectura `columns[].metadata` con `display_name`, `synonyms` y `format` (además de `comment` de tabla/columna). Los valores observados en las 6 metric views de dev coinciden con `metric_views/*.json` (`number_plain`/`number_percent`/`number_currency`/`date`, sinónimos y nombres). Es la fuente viva usada por el CLI y el wrapper.
  - `SHOW CREATE TABLE` (documentación) devuelve la definición original con comentarios; su ejemplo no muestra `display_name`/`synonyms`/`format` y no se ejecutó SQL para probarlo (`[NO VERIFICADO]`); no es necesario con la API 2.1.
- **Implementación:** `ddl.metric_view_metadata_matches` compara `comment` raíz y por campo, `display_name`, `synonyms` y `format` normalizado; el CLI (`_fetch_live_state_from_databricks`) y el wrapper (GET REST `/api/2.1/unity-catalog/tables/...` por metric view; si falla avisa y cae a la definición canónica) alimentan el estado vivo con esos metadatos y emiten `ALTER VIEW ... AS $$...$$` cuando cambian. Forzado determinista: `cli.py ddl --dry-run --force-metric-view-metadata <nombres|all>` y parámetro de job/wrapper `force_metric_view_metadata` (default vacío, widget en el notebook y `resources/genie_ontology.job.yml`); emite `ALTER VIEW` para las indicadas aunque la definición canónica coincida, sin tocar tags ajenos ni REST; un nombre desconocido devuelve `ok=false`, `changes=0` y sin sentencias. Sin forzar, la idempotencia sigue en 0 changes. Documentado en `README.md`, `docs/RUNBOOK.md` §9.11 (vía principal por clúster de job, sin SQL manual ni warehouse) y `convergence.md` RF-2/RF-4 (L-1 mitigada).
- **Verificación offline y solo lectura:** `cli.py ddl --dry-run --config-dir databricks_notebooks/genie_ontology --catalog job_offers_dev --profile vs_code --json` (lee la API 2.1 real) → rc=0, **0 changes**; con `--force-metric-view-metadata offer_volume` → rc=0, **1 change** (`ALTER VIEW job_offers_dev.gold.offer_volume AS $$...`), `metric_view_update=1`, `certification_tag=0`, 0 REST; dry-run sin aplicar nada. Tests offline: **44 passed** (`test_genie_ontology_ddl.py`) + **111 passed** (`test_genie_ontology_validate.py`); `validate`, `render --check` y `convergence --check` rc=0; notebook con 6 celdas de código válidas. Sin deploy, runs, SQL ni REST de escritura; coste 0 €.
- **`[NO VERIFICADO]` / coste si se quiere prueba viva:** ejecución real del wrapper en el clúster del job con la llamada REST API 2.1 (misma ruta verificada vía CLI/perfil, con token de contexto del notebook) y aplicación efectiva del forzado en un run: `[NO VERIFICADO]`. Si se quisiera validar con un run corto de dev de `genie_ontology` (clúster single-node, sin SQL warehouse), coste estimado ~0,10 € (≈7–9 min × 0,75 €/h; factura real `[NO VERIFICADO]`), requiere aprobación presupuestaria; T-06/T-07 lo ejercitarán. La ventana SQL #1 de humo del agente de T-06 (~0,43 €) queda aprobada por la persona, que también aprueba el dominio del catálogo para T-06 (no implementado aún).

## 10. Correcciones del addendum L-1: dominio aprobado y INFO (2026-12-18, coste 0 €)

- **m-5 (MENOR, sincronización del dominio aprobado):** la persona aprobó el dominio del catálogo el 2026-12-18; sincronizado en `spec.md` (decisión, RF-4, RF-8, criterios), `plan.md` (decisiones, dominios, secuencia y riesgos), `tasks.md` (mapa T-06/T-08, pendientes T-01, T-04/T-06/T-08/T-11 y dependencias), `README.md` (§1 layout, §5 dominio aprobado + Pages en `General`, §9 validación y §11 dominios) y `convergence.md` (RF-8 y notas históricas). El dominio se declara/implementa en `ontology/domains.json` y se aplica en dev (T-06) y prod (T-08) junto con las 3 Pages; deja de figurar como pendiente/condicional/desviación por defecto; si la escritura REST fallara por permisos o disponibilidad, desviación aprobada y pasos UI en `docs/RUNBOOK.md` sin bloquear Pages ni el resto (RF-8). No se implementa el dominio en esta ronda (corresponde a T-06).
- **INFO:** frases históricas «no emite `ALTER VIEW`» anotadas como limitación inicial L-1 mitigada en §9; typo «read read-only» corregido en el Markdown del notebook; tests nuevos del bucle CLI `_fetch_live_state_from_databricks` con API 2.1 sintética (`columns[].metadata`) y del builder Spark `build_live_state_from_spark_rows(..., metric_view_details=...)`.
- **Verificación:** tests **44 passed** (`test_genie_ontology_ddl.py`) + **111 passed** (`test_genie_ontology_validate.py`); `cli.py validate` rc=0; `cli.py render --check` rc=0; `cli.py convergence --check` rc=0; notebook 6 celdas de código válidas. Sin red, sin CLI Databricks y sin SQL warehouse; coste 0 €.
