# T-07 — Aplicación en prod (aprobación explícita) y verificación

- **Fecha:** 2026-12-18
- **Rama / worktree:** `spec/016-genie-ontology` · `talent-market-lens-016`
- **Alcance:** `bundle validate`/`deploy`/`run` en `prod` (`job_offers`), un
  único run manual del job `genie_ontology`, verificación por CLI/API de solo
  lectura de las 6 metric views, la certificación de 17 objetos gold y la
  conservación de tags ajenos, paridad estricta, idempotencia con
  `ddl --dry-run` prod y coste. Sin SQL warehouse; sin segundo run de pago.
- **Coste:** **~0,126 € estimados** (1 run; 603,603 s × 0,75 €/h; factura real
  DBU/Azure `[NO VERIFICADO]`); **0 despertares/sesiones SQL**. Detalle en §5 y
  en `docs/costs.md`.
- **SQL warehouse:** `STOPPED` (`num_clusters=0`, `2X-Small`) antes y después de
  todas las comprobaciones; no se ejecutó SQL en el warehouse ni se despertó.

## 1. Precondiciones y despliegue prod

| Comando | Resultado |
|---|---|
| `databricks warehouses list --profile vs_code -o json` (antes) | `STOPPED`, `num_clusters=0` |
| `databricks bundle validate -t prod --profile vs_code` | **Validation OK!** (target `prod`, bundle `talent-market-lens`) |
| `databricks bundle deploy -t prod --profile vs_code` | **Deploy parcial, rc=1:** creado el job `genie_ontology` prod (`384666574116605`, sin schedule), sus permisos y 156 ficheros subidos; falló la creación de `genie_spaces.talent_market_lens` (T-08) con 403 `PERMISSION_DENIED` y mensaje de tablas metric view inexistentes (las crea el run); espacio no desplegado; sin SQL ni acciones adicionales (T-08 redesplegará). |

El job usa clúster de job single-node (`Standard_D4ds_v4`, DBR
`17.3.x-scala2.13`), `catalog: ${var.catalog}` (`job_offers`), el wrapper
`databricks_notebooks/genie_ontology_apply.ipynb` y el parámetro de job
`force_metric_view_metadata` (vacío por defecto). No usa SQL warehouse.

## 2. Run único de aplicación prod

| Campo | Valor |
|---|---|
| Comando | `databricks bundle run genie_ontology -t prod --profile vs_code` |
| Job / run / tarea | job `384666574116605` · run `233543431980875` · tarea `apply_genie_ontology` (`815851621613111`) |
| Estado | **SUCCESS** (`ONE_TIME`, `TERMINATED SUCCESS`) |
| Duración total | **603,603 s (10 min 03,6 s)** = setup 442 s + ejecución 161 s + 0 cleanup (0,603 s de diferencia de marcas) |
| Cambios aplicados | **23** = 23 sentencias SQL ejecutadas (23/23) + 0 operaciones REST (0/0) |
| Resumen del plan | `metric_view_create=6`, `certification_tag=17`, `metric_view_update=0`, `domain_create=0`, `domain_update=0`, `page_create=0`, `page_update=0` |
| Forzado de metadatos | `force_metric_view_metadata` vacío (`null` en la salida); sin forzado y sin segundo run |

Salida saneada del run (`notebook_output.result`, sin PII): `status="ok"`,
`catalog="job_offers"`, `changes=23`, `statements=23`,
`statements_executed=23`, `rest_operations=0`, `rest_operations_executed=0`,
`summary={"certification_tag":17,"domain_create":0,"domain_update":0,"metric_view_create":6,"metric_view_update":0,"page_create":0,"page_update":0}`.

- **Primera aplicación prod:** los 23 cambios son las 6 `CREATE VIEW ...
  WITH METRICS LANGUAGE YAML` de las metric views y los 17 `SET TAG ON TABLE
  ... system.certification_status = certified` (11 tablas/vistas gold de
  negocio + 6 metric views). No hubo cambios de dominio ni de Pages (`0` REST):
  ambos objetos viven a nivel de workspace/cuenta y ya existían con el mismo
  contenido tras T-06, por lo que el diff dio 0 cambios y no escribió nada;
  T-08 sigue siendo responsable de la verificación/agente de prod.
- **Wrapper/API 2.1 (workaround L-1):** el run ejecutó el wrapper desplegado
  `genie_ontology_apply.ipynb`, cuya celda de estado vivo invoca
  `GET /api/2.1/unity-catalog/tables/<catalog>.gold.<metric_view>` para las 6
  metric views antes de calcular el plan (la salida JSON del run es la del
  wrapper). En esta primera aplicación las metric views aún no existían, por
  lo que esas lecturas previas caen por diseño al fallback canónico (la API
  devuelve 404); `databricks jobs get-run-output` no expone stdout (`logs`
  vacío), así que el aviso concreto no se captura. Tras el run, la lectura API
  2.1 en prod sí se confirmó viva y completa: `columns[].metadata` con
  `display_name`, `format` y `synonyms` en todas las columnas de las 6 metric
  views y `comment` raíz presente (§3), y el `ddl --dry-run` CLI que usa esa
  misma ruta API 2.1 devuelve **0 changes**. No se ejecutó ningún run adicional
  de forzado (`[NO VERIFICADO]` el forzado en clúster, fuera del alcance de un
  único run).

## 3. Verificación por CLI/API de solo lectura

| Comprobación | Resultado |
|---|---|
| `databricks tables list job_offers gold --profile vs_code -o json` | **18** objetos en gold: 10 tablas `MANAGED` + 2 `VIEW` (`v_fact_offer_skills_all` y `v_ai_review_sample`) + **6 metric views** (`offer_ai_adoption`, `offer_monthly_trend`, `offer_salary`, `offer_skills`, `offer_volume`, `offer_work_mode`). Sin objetos en bronze/silver/ops de la ontología. |
| `databricks tables get job_offers.gold.<metric_view> --profile vs_code -o json` (las 6) | Las **6** tienen `table_type=METRIC_VIEW` y `view_definition` no vacío que empieza por `version: 1.1` con `source: job_offers.gold.fact_offers`/`fact_offer_skills` (definición canónica de Unity Catalog). |
| `databricks entity-tag-assignments list tables job_offers.gold.<objeto> --profile vs_code -o json` (los 18) | **17** objetos con `system.certification_status = certified`: las **11 tablas/vistas gold de negocio** (`companies_complete_catalog`, `dim_calendar`, `dim_currency`, `dim_skill_list`, `fact_offer_benefits`, `fact_offer_certifications`, `fact_offer_languages`, `fact_offer_skills`, `fact_offer_skills_ai`, `fact_offers`, `v_fact_offer_skills_all`) y las **6 metric views**. `v_ai_review_sample` (VIEW de operación/revisión) **no** está certificada. |
| Tags ajenos | **Preservados:** 44 tags previos en las 11 tablas/vistas de negocio (4 por objeto: `domain`, `freshness`, `layer`, `managed_by`); tags de catálogo `job_offers` y esquema `gold` presentes; las 6 metric views solo llevan el tag de certificación. **0 tags ajenos borrados.** |
| `databricks api get /api/2.1/unity-catalog/tables/job_offers.gold.<metric_view> --profile vs_code` (las 6) | Metadatos de agente vivos en las 6: columnas con `comment` + `metadata` (`display_name`, `format`, `synonyms`) y `comment` raíz presente. Recuento columnas con metadatos: `offer_ai_adoption` 18/18, `offer_monthly_trend` 11/11, `offer_salary` 22/22, `offer_skills` 16/16, `offer_volume` 18/18, `offer_work_mode` 16/16. |
| `python databricks_notebooks/genie_ontology/cli.py ddl --dry-run --config-dir databricks_notebooks/genie_ontology --catalog job_offers --profile vs_code` | **rc=0, `0 changes`** (0 sentencias SQL, 0 operaciones REST; solo lecturas CLI/REST, sin SQL warehouse; aviso esperado de `benchmark/questions.json` pendiente de T-09). |
| `databricks warehouses list --profile vs_code -o json` (después) | **`STOPPED`**, `num_clusters=0` |

## 4. Paridad estricta en prod (`job_offers`)

Referencia: `databricks_notebooks/genie_ontology/benchmark/parity.json`
(`data_date 2026-12-16`). Modo del job en prod: **`strict`** (`strict=true`);
`ok=true`, `blocking=false`, `status="ok"`.

- **Resumen:** **37** KPIs, **31 evaluados**, **31 conformes**, **0
  desviaciones**, **0 errores**, **6 omitidos** (KPIs solo-export
  `salary_insights_spain_*`).
- **31 conformes** (esperado / observado / delta calculado por el job; valores
  redondeados solo para lectura):

| KPI | Esperado | Observado | Delta |
|---|---:|---:|---:|
| `total_job_offers` | 38 886 | 38 886 | 0 |
| `companies_hiring` | 13 069 | 13 069 | 0 |
| `countries_hiring` | 8 | 8 | 0 |
| `cities_hiring` | 3 666 | 3 666 | 0 |
| `offers_last_7_days` | 1 638 | 1 638 | 0 |
| `offers_last_30_days` | 7 903 | 7 903 | 0 |
| `remote_offers` | 6 637 | 6 637 | 0 |
| `hybrid_offers` | 6 885 | 6 885 | 0 |
| `on_site_offers` | 3 433 | 3 433 | 0 |
| `remote_share_pct` | 17,0678 | 17,06783932520702 | +0,0000393 |
| `hybrid_share_pct` | 17,7056 | 17,70560098750193 | +0,0000010 |
| `on_site_share_pct` | 8,8284 | 8,8283701074937 | −0,0000299 |
| `remote_friendly_share_pct` | 34,7734 | 34,77344031270894 | +0,0000403 |
| `offers_with_salary` | 11 433 | 11 433 | 0 |
| `salary_disclosure_rate_pct` | 29,4013 | 29,40132695571671 | +0,0000270 |
| `avg_mid_salary_eur` | 78 976,02 | 78 976,02045266665 | +0,0004527 |
| `median_mid_salary_eur` | 70 250 | 70 250 | 0 |
| `p25_mid_salary_eur` | 48 073 | 48 073 | 0 |
| `p75_mid_salary_eur` | 99 259,59 | 99 259,59387368785 | +0,0038737 |
| `avg_min_salary_eur` | 66 968,75 | 66 968,7535651394 | +0,0035651 |
| `avg_max_salary_eur` | 90 983,29 | 90 983,28734019394 | −0,0026598 |
| `median_min_salary_eur` | 59 572,36 | 59 572,36276028223 | +0,0027603 |
| `median_max_salary_eur` | 80 536,91 | 80 536,91275167785 | +0,0027517 |
| `top_skill_name` | Python | Python | — |
| `top_skill_demand` | 4 635 | 4 635 | 0 |
| `top_skill_share_pct` | 11,9195 | 11,91945687393921 | −0,0000431 |
| `top_skill_median_salary_eur` | 75 000 | 75 000 | 0 |
| `example_role_country_month` | 291 | 291 | 0 |
| `example_skill_role_country` | 36 500 | 36 500 | 0 |
| `example_company_skill` | Randstad | Randstad | — |
| `example_ai_remote_country` | 1 | 1 | 0 |

- **6 omitidos (solo export):** `salary_insights_spain_total_offers`,
  `salary_insights_spain_salary_disclosure_rate_pct`,
  `salary_insights_spain_avg_mid_salary_eur`,
  `salary_insights_spain_median_mid_salary_eur`,
  `salary_insights_spain_p25_mid_salary_eur`,
  `salary_insights_spain_p75_mid_salary_eur`.
- **Conclusión de paridad:** sin discrepancias bloqueantes; todos los KPIs
  evaluados pasan dentro de las tolerancias declaradas y la paridad estricta de
  producción queda confirmada contra el snapshot `data_date 2026-12-16`.

## 5. Coste y presupuesto

| Run | Duración total | Coste estimado (0,75 €/h) |
|---|---:|---:|
| `233543431980875` (aplicación prod, SUCCESS) | 603,603 s (10 min 03,6 s) | **~0,126 €** |

- Techo parcial de T-07: **0,25 €** (~20 min equivalentes) → **no superado**
  (~0,126 €).
- **Acumulado estimado spec 016:** T-05 ~0,423 € + T-06 ~0,43 € + T-07
  ~0,126 € = **~0,98 € de 2 €** (remanente nominal ~1,02 €). Con las 2
  ventanas SQL pendientes (#2/#3, 2 × ~0,43 € = ~0,86 €), el peor caso por
  techos queda en **~1,84 €**, margen ~0,16 € (T-08 previsto a 0 €).
- **Ventanas SQL:** **1/3 consumida** (la #1 de T-06); T-07 no consumió ninguna
  (0 SQL warehouse). `docs/costs.md` actualizado con motivo, identificador,
  duración, coste estimado y `[NO VERIFICADO]` de factura real.

## 6. Hallazgos, desviaciones y pendientes

1. **Deploy prod parcial por el recurso `genie_spaces.talent_market_lens`
   (T-08):** `bundle deploy -t prod` creó el job `genie_ontology` y subió los
   ficheros, pero devolvió rc=1 al intentar crear el Genie space porque las 6
   metric views aún no existían (`403 PERMISSION_DENIED`, tablas
   `job_offers.gold.offer_*` inexistentes antes del run). No es bloqueante para
   T-07 (job desplegado y run ejecutado con éxito); **T-08 deberá redesplegar
   prod una vez creadas las metric views** y verificar el agente. No se ejecutó
   nada adicional por este fallo.
2. **Dominio y Pages prod:** el plan del run dio `domain_create/update=0` y
   `page_create/update=0` (0 REST) porque dominio/Pages viven a nivel de
   cuenta/workspace y ya coincidían con el contenido versionado (T-06). No se
   aplicó nada adicional de Pages/dominio/agente prod en T-07; T-08 conserva su
   verificación/cierre.
3. **Wrapper/API 2.1 (L-1):** wrapper desplegado y ejecutado con éxito; lectura
   API 2.1 viva de metadatos confirmada en prod tras el run (6 metric views,
   todas las columnas con `display_name`/`format`/`synonyms` y comentario raíz)
   y `ddl --dry-run` CLI con 0 changes. No hubo forzado de metadatos ni segundo
   run; el stdout del run no está expuesto por `get-run-output` (`logs` vacío).
4. **`v_ai_review_sample`:** sigue sin certificar (VIEW de operación/revisión,
   fuera de la certificación), con sus tags ajenos intactos.
5. **Comprobaciones offline (0 €, sin red):** `python -m pytest
   databricks_notebooks/tests/test_genie_ontology_validate.py
   databricks_notebooks/tests/test_genie_ontology_ddl.py
   databricks_notebooks/tests/test_genie_ontology_agents.py -q` → **170 passed**;
   `python databricks_notebooks/genie_ontology/cli.py validate --config-dir
   databricks_notebooks/genie_ontology` → rc=0 (aviso esperado de
   `benchmark/questions.json` pendiente de T-09).
6. **Pendientes:** T-08 (deploy/verificación agente y Pages/dominio prod),
   T-09 (benchmark, ventana SQL #2), T-10 (vídeo, ventana SQL #3), T-11
   (documentación/cierre); factura real DBU/Azure y Account Console
   **`[NO VERIFICADO]`**; `convergence.md` lo actualiza el orquestador tras el
   `verifier`. SQL warehouse `STOPPED` (`num_clusters=0`) al cierre.
