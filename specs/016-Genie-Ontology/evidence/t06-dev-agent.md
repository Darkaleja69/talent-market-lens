# T-06 — Genie Agent dev, dominio del catálogo, 3 Pages y humo ES/EN

- **Fecha:** 2026-12-18
- **Rama / worktree:** `spec/016-genie-ontology` · `talent-market-lens-016`
- **Alcance:** configuración versionada del Genie Agent en `agents/` y su
  `serialized_space` v2 determinista (`agents/spaces/<catalog>.geniespace.json`);
  recurso bundle `resources/genie_ontology.genie_space.yml`; dominio del
  catálogo aprobado en `ontology/domains.json` (tag gobernado previo);
  verificación y publicación de las 3 Pages aprobadas; humo ES/EN en la
  **ventana SQL #1**; verificación de solo lectura y coste.
- **Coste:** **~0,43 € estimados** por la ventana SQL #1 (factura real
  DBU/Azure `[NO VERIFICADO]`); 0 runs del job `genie_ontology`, 0 € de
  deploy/REST. Detalle en `docs/costs.md`.
- **SQL warehouse:** `STOPPED` (`num_clusters=0`) antes de la ventana y
  `STOPPED` (`num_clusters=0`) tras la parada explícita; 1 ventana de las 3
  presupuestadas consumida.

## 1. Configuración versionada y tests offline

- `databricks_notebooks/genie_ontology/agents/`:
  - `agent.json`: `name = talent_market_lens`, `title = Talent Market Lens`,
    descripción en inglés y `data_sources` con las **11 tablas/vistas gold de
    negocio certificadas** (sin `v_ai_review_sample`) y las **6 metric views
    certificadas**: **17 objetos** (≤ 50 del producto).
  - `instructions.md`: inglés (≥ 50 caracteres), enrutado a las 6 metric views
    y tablas gold certificadas (`fact_offers`, `fact_offer_skills`,
    `dim_skill_list`, `dim_calendar`, `companies_complete_catalog`,
    `dim_currency` y puentes gold), frescura `data_date`/snapshot y ancla
    global, uso ES/EN, filtros combinados y recetas de cruce (rol+país+mes,
    skill+rol+país+salario, empresa+skill, IA+remoto+país), semántica
    `NULL` ≠ `false` de IA, privacidad (solo gold certificado, sin texto
    interno ni filas individuales) y tolerancias.
  - `sample_questions.json`: **6 pares bilingües ES/EN** (≥ 4), incluidos los
    cuatro ejemplos de filtros/cruces y preguntas de enrutado/tendencia.
  - `joins.json`: **12 joins** declarados con cardinalidad (`many_to_one`) y
    columnas existentes en gold: `fact_offer_skills`→`fact_offers`/`dim_skill_list`,
    `fact_offer_skills_ai`→`fact_offers`/`dim_skill_list`,
    `v_fact_offer_skills_all`→`fact_offers`/`dim_skill_list`,
    `fact_offer_benefits`/`fact_offer_certifications`/`fact_offer_languages`→`fact_offers`,
    `fact_offers`→`dim_calendar`/`companies_complete_catalog`/`dim_currency`.
- `ontology/domains.json`: dominio `job_offers` (`tag_key: job_offers_domain`)
  con catálogo `${var.catalog}`, esquema `gold`, las 11 tablas gold expuestas,
  las 6 metric views y el agente `talent_market_lens`.
- `agent_space.py` + `cli.py agents`: render determinista del `serialized_space`
  v2 (`agents/spaces/job_offers_dev.geniespace.json` y
  `agents/spaces/job_offers.geniespace.json`) con IDs hex32 deterministas
  (`sha256`[:32]), arrays ordenados, identificadores `<catalog>.gold.<nombre>`,
  `text_instructions` (1), `config.sample_questions` (12 = 6 pares × ES/EN),
  `join_specs` (12) con aliases entre backticks y anotación
  `--rt=FROM_RELATIONSHIP_TYPE_MANY_TO_ONE--`, límites de 25 000 caracteres/
  10 000 elementos y privacidad.
- `resources/genie_ontology.genie_space.yml`: recurso
  `resources.genie_spaces.talent_market_lens` con título/descripción de
  `agent.json`, `warehouse_id` del `Serverless Starter Warehouse`,
  `parent_path` bajo `${workspace.current_user.userName}` y
  `file_path: ../databricks_notebooks/genie_ontology/agents/spaces/${var.catalog}.geniespace.json`.
- Tests nuevos `databricks_notebooks/tests/test_genie_ontology_agents.py`
  (**15 passed**): forma y certificación (17 ≤ 50, sin `v_ai_review_sample` ni
  bronze/silver/ops), instrucciones en inglés con enrutado/frescura/ES-EN/
  filtros/privacidad, pares bilingües con recetas de filtros y cruces, joins
  con cardinalidad y columnas gold existentes, dominio coherente con activos
  certificados y agente, escaneo de privacidad, determinismo y límites del
  `serialized_space` v2, igualdad dev/prod salvo resolución de catálogo (mismos
  IDs y SQL; preparado para el `-k prod` de T-08), rechazo de IDs/orden/
  límites/privacidad inválidos, sincronización de `.geniespace.json` y CLI
  `agents --check`, y recurso bundle como código.
- Tests existentes actualizados para reflejar `domains`/`agents` presentes,
  dominio creado con `domain_id` RFC-1034 (`job-offers`) y Pages `PUBLISHED`
  en dev: `test_genie_ontology_validate.py` **111 passed**,
  `test_genie_ontology_ddl.py` **44 passed**; total **170 passed**.
- Comandos offline: `cli.py validate --config-dir databricks_notebooks/genie_ontology`
  rc=0 (aviso de `benchmark/questions.json` pendiente de T-09);
  `cli.py render --check` rc=0 (6 YAML sincronizados);
  `cli.py agents --config-dir databricks_notebooks/genie_ontology --catalog all --check`
  rc=0 (2 `.geniespace.json` sincronizados); `cli.py convergence --check
  specs/016-Genie-Ontology/convergence.md` rc=0.

## 2. Dominio del catálogo y Pages en dev (0 €, REST/CLI)

| Comprobación | Resultado |
|---|---|
| `databricks warehouses list --profile vs_code -o json` (antes) | `STOPPED` (`num_clusters=0`) |
| `tag-policies list-tag-policies` | No existía `job_offers_domain` (solo políticas de sistema/clase) |
| `tag-policies create-tag-policy job_offers_domain --description ...` | **rc=0**: política de tag gobernado creada (id de política omitido) |
| `domains create-domain job_offers_domain --domain-id job-offers --description ...` | **rc=0**: dominio `domains/job-offers`, `tag_key=job_offers_domain`, `effective_draft=false`, descripción igual a `ontology/domains.json`. La API exige `domain_id` RFC-1034 (guiones; `job_offers` se rechaza con guion bajo), por lo que `ddl.domain_resource_id` deriva `job-offers` y el diff resuelve el dominio vivo por `tag_key` |
| `GET /api/2.0/domains` | `domains/job-offers` (`job_offers_domain`, descripción coincidente) y el dominio de sistema `General` (`system.general_domain`); sin IDs de cuenta en evidencia. `display_name`/sinónimos/objetos son contrato/UI (la API no los expone, T-01) |
| `GET /api/2.0/knowledge/pages` + detalle de las 3 Pages | 3 Pages en el dominio de sistema `General`: `Methodology and data freshness`, `Semantic model and KPIs`, `Table relationships and question recipes`; `body`, `description`, `synonyms` y `display_name` coinciden exactamente con `ontology/pages/*.json` (`body_match/desc_match/synonyms_match/display_match = true`) |
| Publicación de Pages | Permisos confirmados: `PATCH /api/2.0/knowledge/pages/<id>?update_mask=state` con `state=PUBLISHED` rc=0 en las 3; `GET` detalle confirma `state=PUBLISHED` y contenido intacto; `ontology/pages/*.json` actualizado a `PUBLISHED` |
| `cli.py ddl --dry-run --config-dir databricks_notebooks/genie_ontology --catalog job_offers_dev --profile vs_code` | **rc=0, `0 changes`** (0 sentencias SQL, 0 REST; solo lecturas CLI/REST, sin SQL warehouse; aviso de sección `benchmark_questions` pendiente) |

## 3. Genie Agent dev como código y verificación (0 €, sin SQL)

| Comprobación | Resultado |
|---|---|
| `databricks bundle validate -t dev --profile vs_code` | **Validation OK!** (rc=0) |
| `databricks bundle deploy -t dev --profile vs_code` | **rc=0**: `Created genie_spaces.talent_market_lens`; 21 ficheros subidos; recursos: 1 creado, 1 actualizado (job `genie_ontology`, solo definición: recoge el parámetro `force_metric_view_metadata` y el wrapper del workaround L-1 que quedaron pendientes de deploy en T-05), 3 sin cambios. Sin ejecución de jobs ni SQL. |
| `databricks genie list-spaces --profile vs_code -o json` | 1 espacio; título con prefijo de modo development del bundle (contiene etiqueta de usuario; **redactado**), descripción igual a `agent.json`, `warehouse_id` del `Serverless Starter Warehouse` |
| `databricks genie get-space <space-id> --include-serialized-space` (solo lectura) | Export saneado (sin `parent_path`/usuario/IDs): `version=2`; **17 identificadores** `job_offers_dev.gold.*` (las 11 tablas/vistas y las 6 metric views, ordenados); `config.sample_questions` 12; `instructions.text_instructions` 1 (contenido = `instructions.md`); `instructions.join_specs` 12 (condiciones con backticks, anotación `MANY_TO_ONE`, aliases y IDs preservados). La API normaliza al exportar: `data_sources.metric_views` vuelve dentro de `data_sources.tables` (17 ordenados) y parte el texto de instrucciones en líneas; comparado con el `.geniespace.json` versionado normalizado de la misma forma, **coincide exactamente** (`live matches normalized expected: true`; IDs de sample questions, instrucción de texto y joins idénticos) |
| `databricks warehouses list --profile vs_code -o json` (tras deploy) | `STOPPED` (`num_clusters=0`): deploy/lecturas no despertaron el warehouse |

- **Export saneado del agente dev (sin IDs internos, `parent_path` ni etiqueta de
  usuario):** `serialized_space` con `version=2`; 17 identificadores
  `job_offers_dev.gold.*` ordenados: las 11 tablas/vistas
  (`companies_complete_catalog`, `dim_calendar`, `dim_currency`,
  `dim_skill_list`, `fact_offer_benefits`, `fact_offer_certifications`,
  `fact_offer_languages`, `fact_offer_skills`, `fact_offer_skills_ai`,
  `fact_offers`, `v_fact_offer_skills_all`) y las 6 metric views
  (`offer_ai_adoption`, `offer_monthly_trend`, `offer_salary`, `offer_skills`,
  `offer_volume`, `offer_work_mode`); 12 `sample_questions`; 1
  `text_instructions` con el contenido íntegro de `instructions.md`; 12
  `join_specs` (12 condiciones con backticks y 12 anotaciones
  `--rt=FROM_RELATIONSHIP_TYPE_MANY_TO_ONE--`).

## 4. Humo ES/EN en la ventana SQL #1

- **Ventana:** única ventana de T-06, iniciada con `warehouses list` →
  `STOPPED` (`num_clusters=0`) a las ~14:42:57 UTC del 2026-12-18; 4 preguntas
  agrupadas (`start-conversation`, `status=COMPLETED`, 1 fila por respuesta)
  entre ~14:42:57 y ~14:45:00 UTC; parada explícita con
  `databricks warehouses stop` a las 14:45:25 UTC y `warehouses list` →
  **`STOPPED` (`num_clusters=0`)** a las 14:45:28 UTC. Coste imputado:
  ventana estándar de 10 min del 2X-Small **~0,43 €** (factura real
  `[NO VERIFICADO]`).
- **Referencias dev:** valores esperados del snapshot dev documentados en T-05
  (paridad del job dev conforme a la referencia prod `benchmark/parity.json`,
  `data_date 2026-12-16`): `example_role_country_month = 291` ofertas,
  `example_skill_role_country = 36 500 EUR`, `example_company_skill = Randstad`.
- **Preguntas y respuestas (agregadas, sin PII):**

| # | Idioma | Pregunta | SQL/lógica observada (sanitizada) | Respuesta agregada | Esperado dev | Coherencia |
|---|---|---|---|---|---|---|
| 1 | ES | ¿Cuántas ofertas de Data Engineer hay en España en noviembre de 2026? | `SELECT MEASURE(offers_posted) FROM job_offers_dev.gold.offer_monthly_trend WHERE role_category = 'Data Engineer' AND country ILIKE '%Spain%' AND posted_month = '2026-11' GROUP BY ALL` | **291 ofertas** | 291 (`example_role_country_month`) | **OK** (exacto) |
| 2 | EN | How many Data Engineer offers are there in Spain in November 2026? | Misma consulta que #1 (`offer_monthly_trend`, `role_category = 'Data Engineer'`, `country ILIKE '%Spain%'`, `posted_month = '2026-11'`) | **291 offers** | 291 | **OK** (exacto, mismo resultado ES/EN) |
| 3 | ES | ¿Cuál es la mediana salarial de Data Engineer en España con Python en noviembre de 2026? | `SELECT MEASURE(skill_pair_median_salary_eur), MEASURE(offers_by_skill_with_salary) FROM job_offers_dev.gold.offer_skills WHERE skill ILIKE '%Python%' AND role_category ILIKE '%Data Engineer%' AND country ILIKE '%Spain%' AND posted_month = '2026-11' GROUP BY ALL` | **36 500 EUR** (7 ofertas con salario) | 36 500 EUR (`example_skill_role_country`) | **OK** (exacto; cruce skill+rol+país+mes sobre `offer_skills`) |
| 4 | EN | Which company has the most Data Analyst offers in the Netherlands with SQL? | CTE `ranked_companies` sobre `job_offers_dev.gold.offer_skills` con `skill ILIKE '%SQL%'`, `role_category ILIKE '%Data Analyst & BI%'`, `country ILIKE '%Netherlands%'`, `GROUP BY company_name`, `RANK() OVER (ORDER BY MEASURE(skill_demand) DESC)`, top 1 | **Randstad** (skill demand 11) | Randstad (`example_company_skill`) | **OK** (coincide; cruce empresa+skill+rol+país) |

- Las cuatro respuestas usaron exclusivamente `job_offers_dev.gold.*` y las
  metric views certificadas (`offer_monthly_trend`, `offer_skills`); no
  aparecieron tablas bronze/silver/ops, filas individuales, datos personales
  ni la columna interna prohibida. La API expuso el SQL ejecutado y las
  respuestas agregadas; no se guardaron IDs de conversación/mensaje/statement.

## 5. Coste y presupuesto

- **T-06:** ventana SQL #1 **~0,43 €** estimados (factura real DBU/Azure y
  Account Console `[NO VERIFICADO]`); 0 runs del job `genie_ontology` (0 DBU
  de jobs); tag policy, dominio, Pages y deploy del recurso bundle a coste
  **0 €**. 0 cargos propios de Genie Agent observados (`[NO VERIFICADO]` en
  facturación). Anotado en `docs/costs.md`.
- **Acumulado estimado de la spec 016:** T-05 ~0,42 € + T-06 ~0,43 € =
  **~0,85 €** de 2 €; ventanas SQL consumidas 1/3. Pendientes T-07 (techo
  0,25 €) y ventanas #2/#3 (2 × ~0,43 €): peor caso por techos ~1,963 € de
  2 € (margen ~0,037 €, no holgado).

## 6. `[NO VERIFICADO]` y pendientes

- Factura real DBU/Azure, Account Console y facturación/consumo del producto
  Genie Agent: `[NO VERIFICADO]`.
- Aplicación en producción (T-07 con aprobación explícita): deploy/run del
  job, paridad estricta y `ddl --dry-run` prod a 0 cambios: pendiente.
- Genie Agent de prod (mismo origen `agents/` con `--catalog job_offers`),
  verificación de sus objetos y `-k prod` en tests (T-08): pendiente en T-06;
  los tests renderizan ambos catálogos en bucle y comprueban que solo cambia el
  catálogo, y T-08 añade los tests con `prod` en el nombre (ver
  `evidence/t08-prod-agent.md`).
- Benchmark bilingüe de 15–20 preguntas en prod (T-09, ventana SQL #2) y
  pregunta no-KPI del vídeo/grabación (T-10, ventana SQL #3): pendientes.
- Ejecución real de un run del job `genie_ontology` con el wrapper/API 2.1
  (workaround L-1) tras los cambios de T-06: no se ejecutó ningún run en
  T-06 (0 DBU); queda `[NO VERIFICADO]` hasta T-07.

## 7. Corrección de verificación T-06 (2026-12-18, coste 0 €)

- **MENOR (robustez del checker):** `agent_space.check_serialized_space`
  lanzaba `TypeError` si `instructions.join_specs` o `benchmarks.questions`
  eran escalares no iterables (p. ej. `5`) en lugar de devolver errores de
  validación. Corregido con guardas `isinstance(..., list)` antes de iterar
  ambas colecciones (el resto de colecciones no lista ya devolvían error de
  forma); test offline nuevo
  `test_serialized_space_checker_returns_validation_errors_for_non_list_collections`
  cubre `join_specs`, `benchmarks.questions`, `config.sample_questions`,
  `instructions.text_instructions`, `sql_snippets.filters` y
  `data_sources.{tables,metric_views}`. Comandos: `pytest
  databricks_notebooks/tests/test_genie_ontology_agents.py -q` → **15 passed**;
  `pytest databricks_notebooks/tests/test_genie_ontology_validate.py -q` →
  **111 passed**; `cli.py agents --config-dir databricks_notebooks/genie_ontology
  --catalog all --check` rc=0. Sin red, sin CLI Databricks, sin SQL; coste 0 €.
- **INFO (referencias históricas):** actualizadas en `plan.md` y `tasks.md`
  las menciones a Pages `DRAFT`/`[NO VERIFICADO] hasta T-06` al estado vigente
  `PUBLISHED` tras confirmarse la publicación en dev.
