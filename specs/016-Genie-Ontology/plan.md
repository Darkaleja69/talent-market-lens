# Plan técnico — spec 016 (ontología de Genie: certificación, metric views y agentes)

> Abierto el 2026-12-17. Rama `spec/016-genie-ontology`, worktree
> `talent-market-lens-016`, base `main` (`84118d3`, con la 015 fusionada).
> Decisiones de alcance y presupuesto confirmadas por la persona el 2026-12-17
> (ver cabecera de `spec.md`).
>
> **Decisiones de la persona (2026-12-18):** (1) los 3 candidatos de dato de
> T-01 (Total Job Offers, Remote-Friendly Share, demanda de Python) **no son
> válidos para el vídeo**; quedan como prueba/humo y el vídeo usará una
> **pregunta natural no-KPI que relacione varias tablas**, a diseñar y aprobar
> antes de T-10; (2) **Pages: se incluirán 3 Pages** de Unity Catalog en el
> proyecto para demostrar más contexto (documentación/contexto de negocio y
> recetas para usuarios; no sustituyen las relaciones técnicas de metric
> views/joins del agente); se diseñan antes de T-06 y se aplican en dev (T-06)
> y prod (T-08), coste 0 €; (3) **Dominio del catálogo: APROBADO por la persona
> (decisión 2026-12-18, revisada tras el workaround L-1):** se declara/implementa
> en `ontology/domains.json` y se aplica en dev (T-06) y prod (T-08) junto con
> las 3 Pages, coste 0 €; si la escritura REST fallara por permisos o
> disponibilidad, desviación aprobada y pasos UI en `docs/RUNBOOK.md` sin
> bloquear las Pages ni el resto (RF-8).
>
> **Actualización T-01 (2026-12-18) tras los spikes (evidencia en
> `evidence/t01-baseline.md`):**
> - **Genie Agent como código confirmado:** CLI v1.21.0 soporta
>   `databricks genie create-space/update-space/get-space
>   --include-serialized-space/trash-space` y el bundle soporta
>   `resources.genie_spaces` (`file_path` `.geniespace.json` con
>   `serialized_space` v2, que incluye `data_sources.metric_views` y
>   `data_sources.tables`) con el motor direct (por defecto en CLI ≥ 1.20); la
>   exportación se hace con `get-space --include-serialized-space` o
>   `bundle generate genie-space`. La API estructurada `/api/2.0/genie/agents`
>   (`genie_agents`) exige CLI ≥ 1.29 y no lista `metric_views` en su
>   `definition`, por lo que no se usa. Límite confirmado en docs oficiales:
>   **50** objetos por agente (tablas, vistas o metric views combinadas; no
>   fijo, ampliable) y las metric views **sí cuentan**.
> - **Metric views confirmadas por documentación para DBR 17.3 + YAML 1.1**
>   (`CREATE OR REPLACE VIEW ... WITH METRICS LANGUAGE YAML AS $$...$$`,
>   `ALTER VIEW ... AS $$...$$`, metadatos de agente `display_name`, sinónimos
>   ES/EN y formato). La definición viva se lee con
>   `DESCRIBE TABLE EXTENDED ... AS JSON` (`view_text`, `type=METRIC_VIEW`) o
>   `SHOW CREATE TABLE`; T-03 evitará features que exigen > 17.3 (wildcards,
>   parámetros, joins one-to-many, LOD, `offset`/modificadores de ventana,
>   relaciones). La ejecución real en el clúster del job queda
>   `[NO VERIFICADO]` hasta T-05.
> - **Certificación:** la política `system.certification_status` existe
>   (`certified`/`deprecated`); se asigna por SQL `SET TAG ON TABLE ...` con la
>   clave `system.certification_status` y el valor `certified` entre backticks
>   (DBR 16.1+) o API `entity-tag-assignments`. El permiso `ASSIGN` del perfil
>   queda `[NO VERIFICADO]` (pendiente de la persona). El validador/DDL de la
>   015 no admite `system.*` en su JSON deseado y nunca borra tags ajenos:
>   `certification.json` separado confirmado.
> - **Dominios y Pages disponibles por REST** (`/api/2.0/domains` y
>   `/api/2.0/knowledge/pages`; `pages` GA); no hay dominios/Pages propios
>   (solo el dominio de sistema `General`). Crear dominio exige antes un tag
>   gobernado y es account-level; permisos de escritura `[NO VERIFICADO]`
>   hasta T-06.
> - **Dashboard sin KPIs de IA:** el modelo semántico no referencia columnas
>   `ai_*` y la cobertura IA del export es baja (62 ofertas prod / 6 dev al
>   2026-12-16); el benchmark de IA/tendencia se define sobre
>   `fact_offers.ai_*` con esperado calculado del export. `parity.json` lleva
>   `data_date` (2026-12-16) y deberá refrescarse/medirse contra el mismo
>   snapshot antes de T-05/T-07/T-10.
>
> **Actualización T-02 (2026-12-18) — contrato definitivo (detalle en
> `databricks_notebooks/genie_ontology/README.md` y
> `evidence/t02-validator.md`):** la fuente única editable de las metric views
> es JSON estructurado (`metric_views/*.json`); `render.py` genera el YAML 1.1
> de Unity Catalog de forma determinista y el YAML **queda versionado en el
> repo** como `metric_views/yaml/<name>.yaml` (decisión de la persona del
> 2026-12-17: "definición YAML versionada en el repo"), con catálogo
> `${var.catalog}`; `cli.py render` lo regenera y `validate`/`render --check`
> verifican la sincronización byte a byte (sin PyYAML ni dependencias nuevas).
> Las Pages viven en `ontology/pages/*.json`. La CLI definitiva es
> `validate --config-dir [--require-complete]`, `render --config-dir
> [--check]`, `ddl --dry-run --config-dir [--catalog]` (stub con 0 cambios en
> T-02; DDL real en T-04) y `convergence --check [--require-green]`;
> `validate` valida lo presente y avisa de secciones pendientes, mientras
> `--require-complete` exige todas las secciones (validación final). En modo
> parcial `metric_views` es obligatoria (el resto de secciones ausentes son
> avisos); un fichero presente con JSON `null`/`{}` es inválido, no ausente. Los
> fixtures están en `databricks_notebooks/tests/fixtures/genie_ontology/`.
>
> **Actualización T-03 (2026-12-18) — contenido real de metric views y paridad
> (detalle en `evidence/t03-metric-views.md`; correcciones de verificación
> aplicadas):** 6 metric views sobre `gold`
> (`offer_volume`, `offer_work_mode`, `offer_salary`, `offer_skills`,
> `offer_ai_adoption`, `offer_monthly_trend`) con su YAML 1.1 versionado; cubren
> los 17 KPIs obligatorios, las 13 dimensiones obligatorias y los cruces de
> skills (`fact_offer_skills` + `dim_skill_list`) y calendario (`dim_calendar`).
> Contexto por defecto: global del dashboard con dimensiones país/región/ciudad
> (excepción `offer_skills`, sin filtro raíz salarial porque sus medidas DAX no
> aplican el what-if); geografía con
> `location_country`/`location_region`/`location_city` de gold
> (`GeoCountry`/`GeoRegion` solo existen en el export; el filtro fiel de Salary
> Insights, 9 891 ofertas, no es reproducible sin `GeoRegion`: los 6 KPIs
> `salary_insights_spain_*` quedan como referencia export-only con
> `metric_view`/`measure` null, frente a la aproximación país 10 973). Se
> amplía mínimamente el contrato de `parity.json` con los campos opcionales
> `metric_view`/`measure` (validados contra las views/medidas declaradas) y se
> añaden los 4 `example_*` de RF-10 a `kpis[]` y a
> `reference_lists.rf10_mandatory_examples`: Data Engineer España nov-2026 291;
> mediana salarial Data Engineer España con Python nov-2026 36 500 EUR; empresa
> top Data Analyst & BI Países Bajos con SQL Randstad; IA remoto España último
> mes (30 días, filtro estructurado `posted_date between 2026-11-17..2026-12-16`)
> 1 oferta (alternativa mes natural 2026-11: 2). Semántica de skills corregida:
> se retira `skill_share_pct` (denominador global fijo) y se usa
> `offer_volume.python_offer_share_pct` a grano oferta con denominador sensible
> a filtros (global 4 635/38 886 = 11,92 %; corte Data Engineer España nov-2026
> 19/291 = 6,53 %; específica de Python); la mediana de skills se renombra
> `offer_skills.skill_pair_median_salary_eur` (grano par oferta-skill: coincide
> con el dashboard con una sola skill —Python 75 000 EUR, ejemplo 36 500 EUR— y
> difiere en categorías multi-skill —Data & AI 83 200 vs 77 286 EUR a grano
> oferta—, limitación documentada). Todas las referencias a tablas en
> expresiones usan `${var.catalog}.gold.<tabla>` y `render.py` sustituye el
> placeholder en `source`/`join.source`/`filter`/`expr`/`on` con catálogo
> concreto (probado con `job_offers_dev`) y el validador rechaza tablas gold
> sin cualificar tras `FROM`/`JOIN` (p. ej. `FROM fact_offers`); el ancla de
> `offers_last_7_days`/`offers_last_30_days` es el máximo global del snapshot
> (no se recalcula por filtros, documentado). Cobertura IA del snapshot:
> 62 extraídas / 36 `ai_uses_ai=true` / 26 NULL (`NULL` ≠ `false`); medidas sin
> `parity_kpi` (IA, tendencia mensual, ofertas por skill con salario) quedan
> fuera de la paridad automática. Coste 0 € (medición local con DuckDB sobre el
> export; ejecución real y paridad viva `[NO VERIFICADO]` hasta T-05/T-07).

> **Actualización T-04 (2026-12-18) — DDL/REST idempotente, certificación,
> 3 Pages y job (detalle en `evidence/t04-ddl.md`):** `ddl.py` implementa el
> diff real puro (sin Spark ni red): metric views con YAML renderizado al
> catálogo concreto (`CREATE VIEW ... WITH METRICS LANGUAGE YAML` si falta,
> `ALTER VIEW ... AS $$...$$` si difiere normalizando CRLF/LF y DDL `$$...$$`,
> 0 si coincide); certificación `system.certification_status = certified` solo
> para tags ausentes o sustituyendo únicamente nuestra clave (nunca tags
> ajenos); dominios gestionados desde `ontology/domains.json` (dominio del
> catálogo aprobado) y Pages por REST; distinción estricta entre objetos
> gestionados ausentes (se crean:
> metric views, Pages y dominio aprobado) y fuente/referenciados ausentes
> (catálogo, esquema, tabla/columna gold declarada, metric view referenciada no
> declarada, dominio de sistema `General`) que hacen fallar el plan con 0
> sentencias y 0 operaciones REST. **Pages/dominio:** las 3 Pages aprobadas
> (`methodology_freshness`, `semantic_model_kpis`,
> `table_relationships_recipes`) se versionan en `ontology/pages/*.json` con
> `domain: "General"` (dominio de sistema `system.general_domain` ya existente,
> T-01); su estado vigente es `PUBLISHED` tras confirmarse en T-06 los permisos
> de publicación (en T-04 partían como `DRAFT`); el dominio del catálogo está
> aprobado (decisión 2026-12-18) y se implementa en `ontology/domains.json`
> aplicándose en dev (T-06, `domains/job-offers`) y prod (T-08). El contrato
> admite `General` sin `domains.json` y `validate --require-complete` trata
> `domains` como opcional mientras todas las Pages usen `General` (aviso; si
> alguna usa un dominio propio, `domains.json` sigue siendo obligatorio). **Certificación
> real:** `certification.json` con las 11 tablas/vistas gold de negocio (sin
> `v_ai_review_sample`, de operación/revisión) + las 6 metric views. **CLI
> `ddl --dry-run`:** deja de ser stub; sin `--live-state <json>` lee el estado
> vivo en solo lectura con el CLI de Databricks (REST de catálogos, esquemas,
> tablas/columnas/tags, dominios y Pages; nunca SQL warehouse; resuelve el
> perfil único o `--profile`), y con `--live-state <json>` es offline; el
> comando de RF-4 sigue siendo válido. **Wrapper y job:**
> `databricks_notebooks/genie_ontology_apply.ipynb` lee el estado vivo en el
> clúster (`ddl.build_live_state_queries` con `information_schema` y
> `DESCRIBE TABLE EXTENDED ... AS JSON`) y aplica SQL y luego REST; calcula y
> registra la paridad contra `benchmark/parity.json` con `parity.py`
> (`MEASURE(...)` sobre metric views, filtros de los 4 ejemplos RF-10 y top
> skill; omite los 6 KPIs solo-export); si la paridad no es conforme falla
> tras imprimir el resumen. `resources/genie_ontology.job.yml` define el job
> `genie_ontology` sin schedule, tarea `apply_genie_ontology` con
> `catalog: ${var.catalog}`, clúster de job single-node (`Standard_D4ds_v4`,
> DBR `17.3.x-scala2.13`, `is_single_node: true`), sin SQL warehouse y sin
> tocar `elt`. Tests offline nuevos en
> `databricks_notebooks/tests/test_genie_ontology_ddl.py` (35 en T-04; 44
> tras los tests de T-05) y fixture
> `fixtures/genie_ontology/live/valid_live_state.json`;
> `test_genie_ontology_validate.py` actualizado (111). `validate` real rc=0
> (secciones presentes `metric_views`, `certification`, `pages`,
> `benchmark_parity`; pendientes `domains`, `agents`, `benchmark_questions` —
> `domains` quedó aprobado el 2026-12-18 y se implementa en T-06—),
> `render --check` rc=0 y `bundle validate -t dev` OK; coste 0 €; ejecución
> real en UC, sintaxis de `SET TAG` sobre metric views, REST de Pages y
> lectura REST de `view_definition` de metric views `[NO VERIFICADO]` hasta
> T-05/T-06.
>
> **Actualización T-05 (2026-12-18) — aplicación dev, idempotencia y paridad
> (detalle en `evidence/t05-dev-run.md`):** deploy dev del job `genie_ontology`
> (id `400799043323929`) y doble run final SUCCESS: el de aplicación aplica
> **26 cambios** (6 metric views, 17 tags `system.certification_status =
> certified`, 3 Pages `DRAFT`) y el de idempotencia termina con **0 changes**;
> `ddl --dry-run` dev por CLI REST da **0 changes** y el warehouse queda
> `STOPPED` antes y después. La ejecución real en UC/DBR 17.3 encontró dos
> incompatibilidades de esquema YAML corregidas en la rama con tests: (1)
> `format.decimal_places` debe ser objeto `{type: "max", places: N}` (no
> entero plano) y (2) DBR 17.3 solo admite `dimensions` (no `fields`); además
> se entrecomilla `"on"` en joins y los campos `date` llevan
> `date_format: "year_month_day"`/`leading_zeros: true`; YAML versionados y
> fixtures regenerados. La definición viva canónica de UC re-serializa el YAML
> y `view_definition` omite metadatos de agente; el diff incorpora un parser
> YAML 1.1 de subconjunto (`ddl.metric_view_definitions_match`) que compara la
> definición ejecutable y, mediante la lectura REST 2.1 de Unity Catalog
> (`/api/2.1/unity-catalog/tables/<full_name>`: `columns[].metadata` con
> `display_name`/`synonyms`/`format` y comentarios, verificado en dev), compara
> también los metadatos y emite `ALTER VIEW` si cambian. Además existe forzado
> determinista `--force-metric-view-metadata <nombres|all>` y parámetro de
> job/wrapper `force_metric_view_metadata` (default vacío; sin él idempotencia
> 0 changes; nombres desconocidos fallan sin aplicar); **L-1 queda mitigada**
> (workaround exigido por la persona, `docs/RUNBOOK.md` §9.11). Las
> Pages se leen por `GET /api/2.0/knowledge/pages/<id>` porque la lista omite
> contenido. **Paridad en dev:** el job la calcula en modo informativo/no
> bloqueante contra la referencia prod (`benchmark/parity.json`,
> `data_date 2026-12-16`) y registra el delta por KPI; la paridad
> estricta/bloqueante (`parity_is_strict` / `parity_is_blocking`) aplica a
> cualquier catálogo distinto de `job_offers_dev` (producción y otros) y
> también bloquea si falta `benchmark/parity.json`; en `job_offers_dev` sigue
> siendo informativa. Resultado dev: 31 evaluados, 17 conformes, 14
> desviaciones de snapshot dev (Δ −23 ofertas totales etc., tabla en la
> evidencia), 6 omitidos export-only, 0 errores. **Verificación CLI/API
> (0 €):** 17 objetos gold (11 tablas/vistas + 6 metric views `METRIC_VIEW`),
> certificación en los 17, tags previos de catálogo/esquema/tablas
> preservados, 3 Pages `DRAFT` en `General`. **Coste:** 4 runs (2 fallidos por
> los bugs anteriores, 1 aplicación, 1 idempotencia), 33,84 min × 0,75 €/h =
> **~0,42 € estimados**, ~0,02 € por encima del techo parcial de 0,40 € por
> los dos runs fallidos (factura real `[NO VERIFICADO]`; margen real por
> techos ~0,037 €: ~1,963 € de 2 €, no holgado; el exceso y los 4 runs frente
> a 2–3 previstos requieren aprobación explícita de la persona antes de T-06).
> `[NO VERIFICADO]` hasta T-07: paridad estricta y aplicación en prod; hasta
> T-06: verificación/publicación de Pages, agente dev y humo. **L-1 (M-1)
> mitigada** (workaround exigido por la persona antes de T-06): metadatos de
> agente leídos de API REST 2.1 y comparados por el diff (emiten `ALTER VIEW`),
> forzado determinista `--force-metric-view-metadata`/`force_metric_view_metadata`
> sin SQL warehouse (procedimiento principal en `docs/RUNBOOK.md` §9.11);
> responsable persona/orquestador y seguimiento T-06/T-09; ejecución real del
> wrapper con la llamada API 2.1 `[NO VERIFICADO]` hasta próximo run. En prod
> la paridad es estricta y bloqueante también si falta `benchmark/parity.json`;
> tests 44 + 111.
>
> **Actualización T-06 (2026-12-18) — agente dev, dominio/Pages y humo
> (detalle en `evidence/t06-dev-agent.md`):** el Genie Agent se versiona en
> `agents/` (instrucciones en inglés con enrutado, frescura, ES/EN, filtros y
> cruces, privacidad; 6 pares bilingües; 12 joins con cardinalidad y columnas
> gold; 11 tablas gold certificadas + 6 metric views = 17 ≤ 50) y se renderiza
> de forma determinista a `agents/spaces/<catalog>.geniespace.json`
> (`agent_space.py` + `cli.py agents`; `serialized_space` v2 con IDs hex32
> deterministas, arrays ordenados, `text_instructions` único, `join_specs` con
> backticks y `--rt=FROM_RELATIONSHIP_TYPE_...--`; dev y prod solo difieren en
> el catálogo). El recurso bundle `resources/genie_ontology.genie_space.yml`
> (`resources.genie_spaces.talent_market_lens`, `file_path` con
> `${var.catalog}`) se desplegó en dev sin ejecutar el job ni SQL; la
> exportación viva normaliza `metric_views` dentro de `data_sources.tables`
> (17 ordenados) y parte las instrucciones en líneas, preservando IDs, joins y
> preguntas. El dominio aprobado se aplica desde `ontology/domains.json` con
> política de tag gobernado `job_offers_domain` y `domain_id` RFC-1034
> derivado (`job_offers` → `job-offers`; `ddl.domain_resource_id` + tests);
> las 3 Pages se verificaron por `GET` detalle y se **publicaron** por REST
> (`PUBLISHED`; permisos confirmados). Humo en la ventana SQL #1 (4 preguntas
> ES/EN en una ventana; warehouse `STOPPED` antes y tras parada explícita):
> 291 ofertas (ES y EN), 36 500 EUR y Randstad, conformes con la referencia
> dev de T-05. Coste ~0,43 € estimados (`[NO VERIFICADO]` factura real;
> acumulado ~0,85 € de 2 €; 1/3 ventanas). Tests 111 + 44 + 15 = **170
> passed**; `validate`, `render --check`, `agents --check`,
> `ddl --dry-run` dev **0 changes** y `bundle validate -t dev` OK. Pendiente
> `verifier`, prod (T-07/T-08), benchmark (T-09), vídeo (T-10) y ejecución del
> wrapper/API 2.1 en un run `[NO VERIFICADO]` hasta T-07.
>
> **Actualización T-07 (2026-12-18) — aplicación prod y paridad estricta
> (detalle en `evidence/t07-prod-run.md`):** con aprobación explícita de la
> persona, `bundle validate -t prod` OK y `bundle deploy -t prod` **parcial
> (rc=1)**: creó el job `genie_ontology` prod (id `384666574116605`, sin
> schedule, clúster de job single-node), sus permisos y subió 156 ficheros,
> pero el recurso `genie_spaces.talent_market_lens` (T-08) falló con 403
> `PERMISSION_DENIED` y mensaje de tablas metric view inexistentes (las 6
> metric views aún no se habían creado); espacio no desplegado; no se ejecutó
> nada adicional ni SQL y **T-08 deberá redesplegar prod** tras existir las
> views. **1 run manual** (`233543431980875`, tarea `815851621613111`)
> **SUCCESS** en **603,603 s (10 min 03,6 s)** (setup 442 s + ejecución 161 s)
> con **23 cambios reales** (6 `CREATE VIEW ... WITH METRICS LANGUAGE YAML` +
> 17 `SET TAG` de certificación; 23/23 SQL, 0 REST): dominio y Pages quedaron a
> 0 cambios porque ya coincidían a nivel workspace/cuenta desde T-06 (no se
> aplicó Pages/dominio/agente prod en T-07). El wrapper/API 2.1 (L-1) está
> desplegado y ejecutado; las lecturas previas a la creación caen al fallback
> canónico por inexistencia, sin stdout expuesto por `get-run-output`; la API
> 2.1 viva se confirma post-run (metadatos `display_name`/`format`/`synonyms` y
> comentarios en todas las columnas de las 6 metric views) y `cli.py ddl
> --dry-run ... --catalog job_offers` da **0 changes** (rc=0, sin SQL
> warehouse). **Paridad estricta OK** (`mode=strict`, `strict=true`, `ok=true`,
> `blocking=false`): 37 KPIs, **31 evaluados, 31 conformes, 0 desviaciones, 6
> omitidos solo-export, 0 errores** (`data_date 2026-12-16`). Verificación viva:
> 18 objetos en `job_offers.gold` (10 tablas, 2 vistas, 6 `METRIC_VIEW` con
> `version: 1.1`), **17 certificados** (11 tablas/vistas + 6 metric views),
> `v_ai_review_sample` sin certificar, **44 tags ajenos preservados** y tags de
> catálogo/esquema intactos. Warehouse **`STOPPED`** antes y después (0 SQL,
> 1/3 ventanas SQL). Coste **~0,126 € estimados** (603,603 s × 0,75 €/h; techo
> parcial 0,25 € no superado; acumulado spec ~0,98 € de 2 €; peor caso con 2
> ventanas pendientes ~1,84 €; factura real `[NO VERIFICADO]`); tests offline
> **170 passed**; `cli.py validate` rc=0. `[NO VERIFICADO]` hasta T-08: Genie
> space prod y verificación de agente/Pages/dominio; hasta T-09/T-10:
> benchmark y vídeo.

> **Actualización T-08 (2026-12-18) — Pages/dominio prod, agente prod y
> `AGENTS.md` aplicado (versión breve aprobada; detalle en
> `evidence/t08-prod-agent.md`):** REST de
> solo lectura en prod confirma el dominio `job_offers_domain`/`domains/job-offers`
> (descripción y `effective_draft=false` coincidentes) y las **3 Pages
> `PUBLISHED`** en dominio de sistema `General` (contenido, estado, display y
> sinónimos ES/EN como conjunto iguales a `ontology/{domains.json,pages/*.json}`;
> 0 escrituras REST). **Cierre del deploy parcial de T-07:** `bundle validate -t
> prod` OK y `bundle deploy -t prod` **rc=0** (`Created
> genie_spaces.talent_market_lens` + `.permissions`, `Files: 0 uploaded, 0
> deleted`, `Resources: 2 created, 0 changed, 0 deleted, 8 unchanged`), sin 403
> y sin ejecutar job ni SQL ni tocar `elt`; warehouse `STOPPED` antes/después.
> **Agente prod** `talent_market_lens` verificado con `genie list-spaces` y
> `get-space --include-serialized-space`: `version=2`, título/descripción de
> `agent.json`, **17 identificadores `job_offers.gold.*`** (11 tablas/vistas
> certificadas + 6 metric views certificadas, ≤ 50; sin dev/bronze/silver/ops ni
> `v_ai_review_sample`), 12 `sample_questions`, 1 `text_instructions` y 12
> `join_specs` con backticks y `MANY_TO_ONE`; comparación normalizada contra
> `agents/spaces/job_offers.geniespace.json` exacta. Tests nuevos `-k prod` y
> endurecimiento acotado del checker `serialized_space` (`expected_catalog`,
> backticks/alias en joins): `-k prod` 2 passed, `test_genie_ontology_agents.py`
> 18 passed, `test_genie_ontology_ddl.py` 44 passed y
> `test_genie_ontology_validate.py` 111 passed (**173 passed**);
> `validate`/`render --check`/`agents --check` rc=0. `AGENTS.md`: **versión
> breve aprobada por la persona y aplicada** (3 sub-bullets; propuesta original
> en `evidence/t08-agents-md-proposal.md` como histórico);
> `docs/RUNBOOK.md` §9.12 actualizado con el redeploy prod y la
> verificación. **Coste 0 €** (0 runs, 0 ventanas SQL; ventanas 1/3 sin cambios;
> acumulado estimado ~0,98 € de 2 €; factura real `[NO VERIFICADO]`);
> `docs/costs.md` sin cambios. Pendiente `verifier`, benchmark/ventana #2
> (T-09), vídeo/ventana #3 (T-10) y cierre (T-11).

## 1. Arquitectura en una frase

Ficheros versionados en `databricks_notebooks/genie_ontology/` (metric views
JSON y su YAML versionado, certificación, dominios/Pages, configuración de
agentes y benchmark) →
módulo puro que valida y genera el diff/DDL y la configuración del agente → job
propio del bundle (`genie_ontology`, clúster de job, sin SQL warehouse) →
Unity Catalog + Genie Agents (dev y prod) → benchmark y vídeo contra el
dashboard.

## 2. Fuentes de verdad y layout provisional

Ruta base: `databricks_notebooks/genie_ontology/` (T-02 fija el contrato y
puede ajustar nombres de fichero manteniendo esta estructura).

- `metric_views/*.json`: fuente única editable en JSON estructurado de cada
  metric view para Unity Catalog, con metadatos de agente (`display_name`,
  sinónimos ES/EN, formato), dimensiones (`dimensions` → `fields` en YAML),
  medidas, filtros y joins. `render.py` genera el YAML 1.1 determinista, que se
  versiona en `metric_views/yaml/*.yaml` (con `${var.catalog}`) como artefacto
  auditable; `cli.py render` lo regenera y `validate` comprueba que coincide
  byte a byte con el render (sin doble verdad).
- `certification.json`: lista de objetos a certificar con
  `system.certification_status = certified` (tablas gold expuestas + todas las
  metric views), con motivo; validada contra el inventario vivo de gold y contra
  las metric views declaradas. Vive en su propio fichero (no en los JSON de la
  015: `ALLOWED_TAG_KEYS` no admite `system.*`) y la aplica el job
  `genie_ontology`; el DDL de la 015 no emite `UNSET TAGS`, por lo que no borra
  la certificación. **Confirmado en T-01 (análisis offline de
  `model.py`/`validate.py`/`ddl.py`):** `validate` no comprueba tags vivos y
  `ddl` solo escribe claves declaradas, sin `UNSET TAGS` (salvo reemplazo de
  una clave declarada en columna de vista); la asignación se hará con
  `SET TAG ON TABLE ...` (clave `system.certification_status` y valor
  `certified` entre backticks) en el clúster (DBR 16.1+) o API
  `entity-tag-assignments`, condicionada a `ASSIGN` (`[NO VERIFICADO]`,
  pendiente de la persona).
- `ontology/domains.json` y `ontology/pages/*.json`: dominios y Pages de Unity
  Catalog del catálogo, esquemas, tablas gold expuestas y agente (JSON sin
  front matter Markdown; contrato en `genie_ontology/README.md`).
- `agents/{agent.json,instructions.md,sample_questions.json,joins.json}`:
  configuración única parametrizada por `${var.catalog}`; `agents/export/` para
  el export saneado del agente si la API no permite versionar la creación.
- `benchmark/questions.json`: 15–20 preguntas en 5 categorías, bilingüe ES/EN,
  con `filters`/`tables`/`joins`, `expected` (valor y fuente:
  export/SQL/referencia), `tolerance`, `owner` y estado; al menos la mitad
  (≥ 8–10) con 2+ filtros o cruce de tablas (p. ej. rol + país + mes; skill +
  rol + país; empresa + skill) y los ejemplos obligatorios de RF-10;
  `benchmark/parity.json`: valores de referencia del dashboard por KPI; lo crea
  T-01 con los valores medidos del export y lo finaliza T-03 al fijar las
  medidas, para la paridad de RF-3.
- `inventory_reference.json` o reutilización del de la 015 si hiciera falta
  (preferible reutilizar el de `catalog_metadata/metadata/` y leer gold desde
  allí).
- Contenido en inglés; sin datos reales, PII ni secretos. **Sin dependencias
  nuevas** (biblioteca estándar; pytest solo para tests; `AGENTS.md`): no se
  añade PyYAML ni ninguna librería. **Decidido en T-02:** definición
  estructurada en JSON como fuente única editable + render determinista del
  YAML de Unity Catalog, que queda versionado en el repo
  (`metric_views/yaml/*.yaml`) y verificado en sincronización.

## 3. Componentes

1. **Módulo puro `databricks_notebooks/genie_ontology/`** (`model.py`,
   `loader.py`, `validate.py`, `render.py`/`ddl.py`, `cli.py`):
   - Valida forma, cobertura de KPIs del dashboard, sinónimos ES/EN no vacíos,
     referencias a columnas de `gold.fact_offers` (y dimensiones usadas si las
     hay), ausencia de secretos/PII/valores reales y coherencia del benchmark.
   - Genera el diff/DDL idempotente (metric views, tag de certificación,
     dominios/Pages si aplica) y la configuración del agente; `--dry-run` no
     aplica nada y devuelve 0 cambios cuando converge.
   - Subcomandos: `validate --config-dir [--require-complete]`, `render
     --config-dir [--check]`, `ddl --dry-run --config-dir [--catalog]` y
     `convergence --check [--require-green]` (fijados en T-02; `parity` y
     `agents` se añadirán si T-04/T-06 los necesitan). `validate` sin
     `--require-complete` valida lo presente y avisa de secciones pendientes;
     `--require-complete` es la validación final estricta.
   - Tests offline con pytest y fixtures; sin Spark ni red en el módulo puro.
2. **Wrapper de ejecución** (`databricks_notebooks/genie_ontology_apply.ipynb`):
   - Lee el estado actual en el clúster del job (Spark SQL/API de solo
     lectura), llama al módulo y ejecuta solo cambios; calcula la paridad de
     KPIs contra `benchmark/parity.json` y la registra en la salida del run.
   - Si T-01 confirma que la creación de metric views no es posible desde Spark
     SQL del clúster, se evalúa la alternativa (API/SQL Statement Execution
     prohibido por coste; CLI/API REST desde el clúster o desde el orquestador)
     y se documenta en `plan.md` antes de T-04.
   - **T-01 (docs oficiales):** el clúster de job (DBR `17.3.x-scala2.13`)
     soporta `CREATE OR REPLACE VIEW ... WITH METRICS LANGUAGE YAML AS $$...$$`
     y `ALTER VIEW ... AS $$...$$` con metadatos de agente YAML 1.1 (DBR 16.4+
     para metric views, 17.3 para metadatos de agente). El diff idempotente lee
     la definición viva con `DESCRIBE TABLE EXTENDED ... AS JSON` (`view_text`,
     `type=METRIC_VIEW`, `language=YAML`) o `SHOW CREATE TABLE`. La ejecución
     real en el clúster queda `[NO VERIFICADO]` hasta T-05. Los dominios/Pages
     no tienen DDL SQL: se aplican por REST (`/api/2.0/domains`,
     `/api/2.0/knowledge/pages`) desde el wrapper del job (token de contexto) o
     desde el orquestador/CLI, con desviación documentada si no hay permiso.
3. **Job del bundle `resources/genie_ontology.job.yml`**:
   - Job independiente, **sin schedule**, clave `genie_ontology`; una tarea
     `apply_genie_ontology` con `catalog: ${var.catalog}`; clúster de job
     single-node equivalente al del proyecto (`Standard_D4ds_v4`/DBR 17.3.x,
     `is_single_node: true`); sin tocar `elt`.
   - `run_as`: se reutiliza el `run_as` ya definido en prod
     (`${workspace.current_user.userName}`); la CLI y el deploy usan el perfil
     `vs_code`, que autentica a la persona.
4. **Genie Agents** (`prod` y `dev`):
   - **Spike T-01 confirmado:** existe API/CLI/bundle para crear, actualizar y
     exportar agentes. Vía recomendada: recurso del bundle
     `resources.genie_spaces.<dev|prod>` (`warehouse_id`, `title`,
     `description`, `parent_path`, `file_path` a `.geniespace.json` generado
     desde `agents/` con `${var.catalog}` ya resuelto, `permissions`) o CLI
     `databricks genie create-space/update-space`; `serialized_space` v2 con
     `config.sample_questions`, `data_sources.tables` + `data_sources.metric_views`,
     `instructions` (`text_instructions` máx. 1, `example_question_sqls`,
     `join_specs` con anotación de cardinalidad, `sql_snippets`) y
     `benchmarks.questions`; IDs hex de 32 y listas ordenadas. Exportación:
     `get-space --include-serialized-space` o `bundle generate genie-space`.
     La API estructurada `/api/2.0/genie/agents` (`genie_agents`) exige CLI
     ≥ 1.29 y no lista `metric_views`; no se usa. El fallback de configuración
     manual UI en RUNBOOK solo aplica si la creación fallara en T-06.
   - Objetos permitidos: tablas de `gold` expuestas + metric views (**límite
     confirmado en docs oficiales en T-01: 50 objetos por agente contando
     tablas, vistas y metric views; no fijo/ampliable**; no bronze/silver/ops;
     no `description_clean` en contexto de agente). Crear/desplegar el agente
     no ejecuta SQL (0 €); las preguntas despiertan el warehouse y cuentan en
     las ventanas SQL.
   - Contenido: instrucciones (enrutado a metric views/tables, frescura, reglas
     de privacidad, uso de ES/EN), preguntas de ejemplo, joins declarados con
     cardinalidad, sinónimos ES/EN en las metric views.
5. **Dominios y Pages de Unity Catalog**:
   - Spike T-01: REST disponible (`/api/2.0/domains`, `/api/2.0/knowledge/pages`
     GA; CLI `domains` beta); solo existe el dominio de sistema `General` y 0
     Pages propias. Crear dominio exige antes un tag gobernado (`tag-policies
     create-tag-policy`/`CREATE GOVERNED TAG`) y es account-level; permisos de
     escritura `[NO VERIFICADO]` hasta T-06. Declaración versionada en
     `ontology/`; aplicación idempotente por REST (wrapper del job u
     orquestador/CLI); si no hay permiso o el workspace no lo permite,
     desviación aprobada por la persona documentada en `convergence.md` y pasos
     manuales en RUNBOOK.
   - **3 Pages aprobadas (decisión 2026-12-18):** se versionan en
     `ontology/pages/*.json` y se aplican por `/api/2.0/knowledge/pages`. Propuesta
     de contenido (a cerrar en el diseño antes de T-06, corto y sin duplicar
     `docs/`): (1) metodología y frescura (snapshot semanal, `data_date`,
     privacidad y límites); (2) modelo semántico y KPIs (metric views y tablas
     gold certificadas, caveats de salario/IA); (3) relaciones entre tablas y
     recetas de preguntas ES/EN con filtros y cruces (joins en prosa/ejemplos;
     la definición técnica sigue en metric views/joins del agente). Coste 0 €,
     sin PII/`description_clean`; si falla la escritura REST, desviación
     aprobada y pasos UI en RUNBOOK.
   - **Dominio del catálogo (APROBADO por la persona el 2026-12-18):** se
     declara/implementa en `ontology/domains.json` y se aplica en dev (T-06) y
     prod (T-08) junto con las 3 Pages, sin bloqueo por aprobación; si la
     escritura REST fallara por permisos o disponibilidad, `docs/RUNBOOK.md`
     recoge pasos UI y desviación aprobada en `convergence.md` (RF-8) sin
     bloquear las Pages ni el resto de la spec.
6. **Benchmark y vídeo**:
   - `benchmark/questions.json` + ejecución contra el agente de prod en ventanas
     SQL acotadas; evidencia saneada por pregunta (pregunta, SQL/lógica usada,
     valor esperado, valor obtenido, tolerancia, resultado).
   - Vídeo: guion en inglés de 60–90 s, **pregunta natural no-KPI aprobada por
     la persona que relacione varias tablas** (los 3 candidatos de T-01 solo
     son prueba/humo), prompts exactos, valor esperado calculado contra
     export/Gold, checklist de grabación y evidencia de la grabación.

## 4. Flujo de aplicación y política de errores

1. Cargar y validar la configuración localmente; si falla, no aplicar nada.
2. Calcular diff deseado vs actual (metric views, certificación, dominios/Pages);
   si no hay cambios, terminar con `0 changes`.
3. Aplicar solo lo validado. Distinguir objetos **fuente/referenciados** de
   objetos **gestionados**: si falta un objeto fuente o referenciado (catálogo,
   esquema, tabla o columna de `gold` declarada, metric view referenciada por la
   certificación o por el agente que no esté declarada en la configuración
   —referencia rota—) o falla la validación, fallar sin cambios parciales y
   mostrar el error; los objetos gestionados ausentes (metric views, dominios,
   Pages) se crean en el diff (los Genie Agents se configuran aparte en
   T-06/T-08, por API/CLI/bundle o UI/export).
4. Idempotencia: en dev el segundo run termina con `0 changes`; en prod, tras
   el run, `ddl --dry-run` devuelve 0 cambios. Los tags de certificación no
   borran tags ajenos.
5. Registrar contadores en la salida del run sin datos sensibles.

## 5. Flujo dev → prod, ventanas de coste y operativa

1. T-01 (solo lecturas CLI/API; warehouse `STOPPED`): línea base de gold en dev
   y prod, medidas/filtros del pbip y valores de referencia del export, 3
   candidatos de dato para el vídeo, y spikes (permiso `ASSIGN`, metric views,
   API de Genie Agents, dominios/Pages, soporte de `system.*` en el validador
   015).
2. T-02 a T-04: módulo puro, contenido de metric views y DDL/job con tests
   offline (0 €).
3. T-05/T-06 (dev): `bundle validate -t dev`, deploy dev, doble `bundle run
   genie_ontology -t dev`; paridad en el job; **ventana SQL #1** para el humo
   acotado del agente de dev (en ES y EN, pocas preguntas) y cierre inmediato
   del warehouse; 3 Pages aprobadas y dominio del catálogo aprobado (T-06) y
   agente dev.
4. T-07/T-08 (prod, con aprobación explícita de la persona): deploy prod y run
   del job; verificación de metric views, certificación y paridad; agente de
   prod y `AGENTS.md` (propuesta previa a la persona).
5. T-09 (prod): **ventana SQL #2** para el benchmark completo de 15–20
   preguntas; si alguna falla, corregir instrucciones/metric views/agente y
   repetir dentro de la misma ventana o, si se agota, parar y pedir aprobación.
6. T-10: **ventana SQL #3** para el contraste de la pregunta natural no-KPI
   con cruce de tablas y la grabación por la persona (en inglés, 60–90 s;
   antes de T-10 hay que diseñar y aprobar la pregunta; los 3 candidatos de
   T-01 no sirven para el vídeo); si la persona puede grabar en la misma
   ventana que el benchmark, mejor; si no, es la tercera y última ventana sin
   nueva aprobación.
7. T-11: RUNBOOK, `docs/costs.md`, docs, convergencia y cierre.

Cada ventana SQL empieza con `databricks warehouses list --profile vs_code -o
json` → `STOPPED` y termina igual; se anota en `docs/costs.md` (~0,43 € por
despertar del 2X-Small = 10 min facturables).

## 6. Verificación y evidencia

- Tests offline: `python -m pytest databricks_notebooks/tests/test_genie_ontology_validate.py databricks_notebooks/tests/test_genie_ontology_ddl.py databricks_notebooks/tests/test_genie_ontology_agents.py databricks_notebooks/tests/test_genie_ontology_benchmark.py databricks_notebooks/tests/test_genie_ontology_docs.py -q`
  (puede ejecutarse con `-k` por área; sin red).
- Verificación del `verifier` en contexto fresco por tarea (diff contra
  `spec.md`/`plan.md`/`tasks.md`, tests locales sin red, `verifier-T-XX.md`);
  el `verifier` no usa red ni modifica código.
- Verificación de Unity Catalog por CLI/API de solo lectura: `databricks
  tables get` / `tables list` (comentarios y tags, incluido
  `system.certification_status`), `databricks schemas get`, `databricks
  catalogs get`, y para el agente el export/CLI disponible (o evidencia de UI
  saneada si no hay API).
- Paridad: el job compara cada medida con `benchmark/parity.json` (valores de
  referencia del dashboard/export, `data_date 2026-12-16` en T-01); los
  resultados se registran en la evidencia sin PII. El contraste exige el mismo
  `data_date` del snapshot o refrescar la referencia desde el export vigente
  antes de T-05/T-07/T-10.
- Benchmark: una fila por pregunta con filtros/joins aplicados, resultado y
  valor obtenido (saneado); ≥ 50 % de preguntas con 2+ filtros o cruce entre
  tablas; `evidence/t09-benchmark.md`.
- Vídeo: `evidence/t10-video.md` con guion, pregunta natural no-KPI con cruce
  de tablas y su cálculo/referencia, prompts, valor esperado, valor observado,
  duración y ubicación del fichero/enlace; sin PII.
- Evidencia saneada en `specs/016-Genie-Ontology/evidence/`; sin tokens, SAS,
  correos, IDs de cuenta ni `description_clean`.
- `python databricks_notebooks/genie_ontology/cli.py convergence --check
  specs/016-Genie-Ontology/convergence.md --require-green` en el cierre.

## 7. Riesgos y mitigaciones

| Riesgo | Mitigación |
|---|---|
| Falta permiso `ASSIGN` sobre `system.certification_status` | Spike T-01: la política existe (`certified`/`deprecated`), pero `ASSIGN` es `[NO VERIFICADO]` (el perfil es workspace admin, no consta account admin; permisos en Account Access Control Proxy/UI); si falta, bloqueo y aviso a la persona (no sustituir por tag propio sin aprobación) |
| Sintaxis/versión de metric views o ejecución no soportada en el workspace | Spike T-01: docs confirman DBR 17.3 + YAML 1.1 para creación y metadatos de agente (clúster del job en 17.3); evitar features >17.3; prueba mínima en clúster de job en T-05 (`[NO VERIFICADO]` hasta entonces) |
| API/CLI/bundle sin soporte para versionar Genie Agents | Confirmado en T-01: sí hay soporte (`resources.genie_spaces` + `.geniespace.json` serialized_space v2 con metric_views, o CLI `genie`); fallback UI solo si T-06 falla |
| Pages/dominios no disponibles o sin permisos en el workspace | Decisión 2026-12-18: **3 Pages aprobadas** y **dominio del catálogo aprobado** (se declara en `ontology/domains.json` y aplica en dev T-06/prod T-08); T-01: REST disponible y sin objetos propios; permisos/escritura REST `[NO VERIFICADO]` hasta T-06; si falla la escritura REST de Pages o dominio, desviación aprobada en `convergence.md` y pasos UI en RUNBOOK sin bloquear el resto |
| Límite de objetos por agente | Confirmado en docs oficiales (T-01): 50 objetos por agente (tablas, vistas o metric views; no fijo/ampliable) y las metric views cuentan; solo gold expuestas + metric views (≤ ~20 previstos), validación de recuento en tests y evidencia |
| Paridad dashboard ≠ metric views por filtros/redondeo | Inventario de medidas/filtros en T-01; `benchmark/parity.json` con `data_date` 2026-12-16 y tolerancias declaradas; refrescar/medir contra el mismo snapshot antes de T-05/T-07/T-10; discrepancia = fallo bloqueante hasta resolver |
| Deriva semanal del snapshot frente a `parity.json` | `parity.json` registra `data_date`; T-03/T-04 definen el refresco/contraste contra el mismo `data_date` (o fallo explícito si no coincide) y T-10 re-mide la pregunta del vídeo y su valor esperado antes de grabar |
| KPIs de IA ausentes en el dashboard | T-01: el pbip no referencia `ai_*` y la cobertura IA del export es baja (62 prod / 6 dev al 2026-12-16); las preguntas de IA/tendencia del benchmark se definen sobre `fact_offers.ai_*` con `NULL` ≠ `false` y esperado calculado del export |
| No determinismo de Genie en el benchmark | Preguntas con gramática y entidades claras, tolerancias declaradas, reintento documentado dentro de la ventana; registrar siempre el resultado |
| Coste cerca del techo: 3 ventanas (1,29 €) + DBU ≤ 0,65 € = 1,94 € de 2 € | Máximo 3 despertares sin aprobación y techos parciales por run (dev ≤ 0,40 €, prod ≤ 0,25 €); agrupar benchmark y grabación si es posible (ahorra 0,43 €); `STOPPED` antes/después; parar y pedir aprobación si se agota el techo o se amenaza con superarlo, incluido cualquier cargo propio observado de Genie Agent |
| Privacidad en demo pública | Solo cifras agregadas del dashboard público; sin `description_clean`, PII, correos ni IDs; grabar sin mostrar la barra de usuario/URL con datos sensibles; revisión del `verifier` |
| Dev/prod mezclados en las respuestas | Un agente por catálogo desde el mismo origen parametrizado; baseline de inventario por catálogo; el benchmark y el vídeo usan solo prod |
| Deriva de esquema en gold | Validación contra inventario vivo en el job; tests de cobertura con fixture; corregir en la 016 si detecta error de metadata de la 015 |
| YAML de metric views no validable con biblioteca estándar | T-02 decide: parser mínimo testeado o JSON estructurado + render YAML determinista; sin dependencias nuevas (constitución, regla 1) |

## 8. Coste estimado y presupuesto

Base de cálculo: 0,75 €/h de clúster clásico; en la 015 los runs midieron
~0,042–0,225 € según duración; el warehouse 2X-Small cuesta ~0,43 € por
despertar (10 min facturables).

- **Tokens de IA:** 0 €.
- **DBU de clúster de job** (clúster de job single-node, sin SQL warehouse):
  - T-05 dev: doble run de `genie_ontology` (y un tercero solo si hiciera falta)
    → techo parcial **0,40 €** (≤ 32 min equivalentes a 0,75 €/h).
  - T-07 prod: un run de `genie_ontology` + `ddl --dry-run` (sin segundo run de
    pago) → techo parcial **0,25 €** (~20 min equivalentes).
  - Total DBU: techo ≤ **0,65 €**; estimación esperada ~0,10–0,35 €
    (orientativa, basada en los runs de la 015 de 0,042–0,225 € según duración;
    el techo de 0,65 € es el que acota el presupuesto).
- **Ventanas SQL warehouse:** máximo **3** × ~0,43 € = **1,29 €**:
  - Ventana #1 (T-06): humo acotado del agente de dev (ES/EN).
  - Ventana #2 (T-09): benchmark de 15–20 preguntas en prod (y correcciones
    dentro de la misma ventana).
  - Ventana #3 (T-10): contraste del dato del vídeo y grabación (si no se pudo
    agrupar con la #2; agruparlas ahorra 0,43 €).
- **Techo total operativo:** **≤ 2 €** (0,65 € DBU + 1,29 € SQL = **1,94 €** de
  techo; estimación esperada ~1,4–1,6 €). No hay margen para un run o una
  ventana extra sin aprobación: si se agotan las ventanas, se amenaza el techo o
  aparece un cargo no previsto, se para y se pide aprobación explícita a la
  persona. Todo gasto se anota en `docs/costs.md` con motivo, identificador y
  coste; la factura real/Azure queda `[NO VERIFICADO]` hasta que exista.
- **Genie Agent:** `[NO VERIFICADO]` si el producto tiene algún cargo propio
  distinto del SQL warehouse; cualquier cargo observado se anota en
  `docs/costs.md` y **cuenta contra el techo de 2 €** (si lo amenaza, parar y
  avisar a la persona). En cada ventana se registra lo observado.

## 9. Fases futuras (fuera de esta spec)

- Fuentes de conocimiento externas (Power BI/pbip como knowledge source), si la
  persona lo pide más adelante.
- Publicación/difusión del vídeo y del proyecto (LinkedIn/GitHub) fuera del
  repo; la spec solo deja el guion y la evidencia.
- Ampliación de metric views a más KPIs o a silver/bronze si alguna vez se
  necesita (con nueva aprobación).
