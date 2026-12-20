# T-09 — Benchmark bilingüe en el Genie Agent de prod (ventana SQL #2)

- **Fecha:** 2026-12-18
- **Rama / worktree:** `spec/016-genie-ontology` · `talent-market-lens-016`
- **Alcance:** `benchmark/questions.json` con **16 preguntas** en las 5 categorías
  (3 `routing`, 4 `offers_companies`, 4 `salary`, 3 `skills`, 2 `ai_trend`),
  bilingües ES/EN, con `filters`/`tables`/`joins`/`group_by`, `expected`
  trazable, `tolerance`, `owner` y `status`; **11/16 complejas (68,8 %)** por
  2+ filtros, joins o 2+ tablas; los 4 ejemplos obligatorios de RF-10. Tests
  offline `test_genie_ontology_benchmark.py`; ejecución del benchmark completo
  ES/EN contra el agente prod `talent_market_lens` en la **ventana SQL #2**,
  con corrección de instrucciones del agente y reintento dentro de la misma
  ventana; verificación de solo lectura y coste.
- **Coste:** **~0,43 € estimados** por la ventana SQL #2 (ventana facturable
  estándar de 10 min del 2X-Small; factura real DBU/Azure y Account Console
  `[NO VERIFICADO]`); 0 runs del job `genie_ontology`, 0 jobs de pago; el
  re-deploy de la configuración del agente en prod coste 0 €. Detalle en
  `docs/costs.md`.
- **SQL warehouse:** `STOPPED` (`num_clusters=0`) antes de la ventana y
  `STOPPED` (`num_clusters=0`) tras la parada explícita; 2/3 ventanas de las 3
  presupuestadas consumidas.

## 1. Benchmark versionado (`benchmark/questions.json`)

- 16 preguntas `Q01`–`Q16`; `schema_version: 1`; todas `status: green` tras la
  ejecución. `owner: spec-016`.
- **Cobertura de categorías:** `routing` 3 (Q01–Q03), `offers_companies` 4
  (Q04–Q07), `salary` 4 (Q08–Q11), `skills` 3 (Q12–Q14), `ai_trend` 2
  (Q15–Q16).
- **Complejidad:** 11/16 (68,8 %) cumplen `len(filters) >= 2` o `joins >= 1` o
  `tables >= 2` (Q04–Q10, Q12–Q15); 5 simples (Q01, Q02, Q03, Q11, Q16).
- **Ejemplos obligatorios RF-10 (con dimensiones exigidas):**
  - `Q04` `role_country_month` (`role_category`, `country`, `posted_month`) →
    291 ofertas, `parity.json#example_role_country_month`.
  - `Q08` `skill_role_country` (`skill`, `role_category`, `country`,
    `posted_month`) → 36 500 EUR, `parity.json#example_skill_role_country`.
  - `Q05` `company_skill` (`company_name` vía `group_by`, `skill`) → Randstad,
    `parity.json#example_company_skill`.
  - `Q15` `ai_remote_country` (`uses_ai`, `work_mode`, `country`,
    `posted_date between 2026-11-17..2026-12-16`) → 1 oferta,
    `parity.json#example_ai_remote_country`.
- **Referencias y privacidad:** los valores `expected` salen de
  `benchmark/parity.json` (KPIs y `reference_lists.rf10_mandatory_examples`) o
  de mediciones locales en DuckDB sobre `gold/pbi_export` prod
  (`data_date 2026-12-16`, sin SQL warehouse), con la SQL de referencia
  saneada en `reference`/`notes`; sin datos personales, sin la columna interna
  prohibida y con el único nombre de empresa pública (`Randstad`) como valor
  esperado del ejemplo obligatorio `company_skill`.
  - Valores adicionales medidos sobre el mismo snapshot (DuckDB local):
    ofertas en España 10 973; Data Scientist en Países Bajos nov-2026 79;
    empresas distintas contratando en España nov-2026 884; mediana salarial
    Data Engineer España nov-2026 34 500 EUR; salario medio de Data Engineer
    remoto en España 38 767,22 EUR (58 ofertas con salario válido); tasa de
    transparencia salarial en España 15,8207 pp; ofertas que mencionan Python
    en España nov-2026 62; mediana salarial SQL en Países Bajos 63 000 EUR;
    ofertas publicadas en noviembre de 2026 8 228.
- Preguntas (ES / EN):
  - Q01 routing: ¿Cuántas ofertas de empleo hay en total? / How many job offers
    are there in total?
  - Q02 routing: ¿Qué porcentaje de ofertas son favorables al trabajo en
    remoto (remotas o híbridas)? / What percentage of offers are remote-friendly
    (remote or hybrid)?
  - Q03 routing: ¿Cuántas ofertas de empleo hay en España? / How many job
    offers are there in Spain?
  - Q04 offers_companies (obligatoria): ¿Cuántas ofertas de Data Engineer hay en
    España en noviembre de 2026? / How many Data Engineer offers are there in
    Spain in November 2026?
  - Q05 offers_companies (obligatoria): ¿Qué empresa tiene más ofertas de Data
    Analyst en Países Bajos con SQL? / Which company has the most Data Analyst
    offers in the Netherlands with SQL?
  - Q06 offers_companies: ¿Cuántas ofertas de Data Scientist hay en Países Bajos
    en noviembre de 2026? / How many Data Scientist offers are there in the
    Netherlands in November 2026?
  - Q07 offers_companies: ¿Cuántas empresas distintas contratan en España en
    noviembre de 2026? / How many distinct companies are hiring in Spain in
    November 2026?
  - Q08 salary (obligatoria): ¿Cuál es la mediana salarial de Data Engineer en
    España con Python en noviembre de 2026? / What is the median salary for Data
    Engineer in Spain with Python in November 2026?
  - Q09 salary: ¿Cuál es la mediana salarial de Data Engineer en España en
    noviembre de 2026? / What is the median salary for Data Engineer in Spain in
    November 2026?
  - Q10 salary: ¿Cuál es el salario medio de las ofertas remotas de Data
    Engineer en España? / What is the average salary for remote Data Engineer
    offers in Spain?
  - Q11 salary: ¿Cuál es la tasa de transparencia salarial en España? / What is
    the salary disclosure rate in Spain?
  - Q12 skills: ¿Cuántas ofertas en España en noviembre de 2026 mencionan la
    habilidad Python? / How many offers in Spain in November 2026 mention the
    Python skill?
  - Q13 skills: ¿Cuál es la mediana salarial de las ofertas que requieren SQL
    en Países Bajos? / What is the median salary for offers requiring SQL in the
    Netherlands?
  - Q14 skills: ¿Cuál es la habilidad más demandada en el snapshot? / Which
    skill is the most in demand in the snapshot?
  - Q15 ai_trend (obligatoria): ¿Cuántas ofertas de IA en remoto hay en España
    en el último mes? / How many remote AI offers are there in Spain in the last
    month?
  - Q16 ai_trend: ¿Cuántas ofertas se publicaron en noviembre de 2026? / How
    many offers were posted in November 2026?

## 2. Ventana SQL #2 y correcciones dentro de la ventana

| Momento (UTC, 2026-12-18) | Acción | Resultado |
|---|---|---|
| 21:48:28 | `databricks warehouses list --profile vs_code -o json` | `STOPPED` (`num_clusters=0`) |
| 21:48:36 | Primera pregunta `Q01 ES` (`databricks genie start-conversation` al espacio prod `talent_market_lens`; `status=COMPLETED`, 34,3 s) | despierta el warehouse; 38 886 ofertas (OK) |
| 21:49:24–21:50:49 | Resto de preguntas ES/EN en paralelo (8 workers; 31 preguntas; 14–26 s cada una; todas `rc=0`, `status=COMPLETED`) | 28/31 OK; fallan `Q06 ES`, `Q07 ES`, `Q15 EN` (abajo) |
| 21:52:31 | Corrección de instrucciones del agente prod (deploy del recurso `genie_spaces.talent_market_lens`, 0 SQL, 0 jobs) | `bundle deploy -t prod` rc=0 (`Updated genie_spaces.talent_market_lens`) |
| 21:52:39–21:53:13 | Reintento de `Q06 ES`, `Q07 ES`, `Q15 EN` en la misma ventana | las 3 respuestas conformes |
| 21:53:23 | `databricks warehouses stop <warehouse>` | rc=0 |
| 21:53:30 / 21:53:35 | `databricks warehouses list --profile vs_code -o json` | `STOPPED` (`num_clusters=0`) |

- **Duración activa:** ~4 min 47 s (21:48:36–21:53:23 UTC); se imputa la
  ventana mínima facturable de 10 min del warehouse 2X-Small (**~0,43 €**;
  factura real `[NO VERIFICADO]`). 0 runs del job `genie_ontology`, 0 cargos
  propios de Genie Agent observados (`[NO VERIFICADO]` en facturación).
- **Corrección aplicada (coste 0 €):** en `agents/instructions.md` se fijaron
  (1) los valores canónicos en inglés de países/roles y la traducción desde
  español antes de filtrar (`España` → `Spain`, `Países Bajos` → `Netherlands`,
  `Data Analyst` → `Data Analyst & BI`), la prohibición de filtrar `country`
  con un nombre en español y la obligación de no omitir el filtro de país
  (incluido `offer_volume.companies_hiring` con `country` + `posted_month`), y
  (2) la semántica de «último mes» como ventana rodante de 30 días anclada en
  `MAX(posted_date)` con `posted_date > MAX(posted_date) - INTERVAL 30 DAYS`
  (nunca `add_months` ni contar desde 2026-11-16). Se regeneraron
  `agents/spaces/{job_offers,job_offers_dev}.geniespace.json` con `cli.py
  agents --catalog all`, `cli.py validate` rc=0 y se desplegó la configuración
  del agente prod con `bundle deploy -t prod` (sin job ni SQL; warehouse ya
  dentro de la misma ventana). Para mantener dev y prod desde el mismo origen,
  se desplegó también `bundle deploy -t dev` rc=0 a las 21:59:01 UTC (0 jobs,
  0 SQL; `Updated genie_spaces.talent_market_lens`; warehouse `STOPPED`,
  `num_clusters=0`). Verificación de solo lectura posterior: el contenido de
  `text_instructions` concatena exactamente `instructions.md` (5 613
  caracteres) en ambos espacios. Test offline nuevo en
  `test_genie_ontology_agents.py` que fija estas instrucciones.

### Fallos del primer intento y reintento (misma ventana)

| Pregunta | Primer intento (observado) | Causa | Reintento (observado) | Estado final |
|---|---|---|---|---|
| `Q06 ES` | SQL `offer_volume` con `country ILIKE '%Países Bajos%'` → **0** ofertas | valor de país en español no canónico | SQL con `country = 'Netherlands' AND role_category = 'Data Scientist' AND posted_month = '2026-11'` → **79** ofertas | Verde |
| `Q07 ES` | SQL `offer_volume` con solo `posted_month = '2026-11'` → **3 804** empresas | omitió el filtro `country = 'Spain'` | SQL con `country = 'Spain' AND posted_month = '2026-11'` → **884** empresas | Verde |
| `Q15 EN` | SQL `offer_ai_adoption` con `posted_date BETWEEN add_months(MAX(posted_date), -1) AND MAX(posted_date)` → **2** ofertas | «last month» interpretado como ventana de mes calendario | SQL con `posted_date > MAX(posted_date) - INTERVAL 30 DAYS` (+ `country='Spain'`, `work_mode='Remote'`, `uses_ai=true`) → **1** oferta | Verde |

## 3. Resultado por pregunta (ES y EN, valores agregados saneados)

| # | Categoría | Compleja | Esperado (tolerancia) | Observado ES | Observado EN | SQL/lógica observada (saneada) | Estado ES/EN |
|---|---|---|---|---|---|---|---|
| Q01 | routing | No | 38 886 offers (0) | 38 886 | 38 886 | `offer_volume.total_job_offers`, `GROUP BY ALL` | Verde / Verde |
| Q02 | routing | No | 34,7734 pp (±0,1) | 34,8 % | 34,8 % | `offer_work_mode.remote_friendly_share_pct` | Verde / Verde |
| Q03 | routing | No (1 filtro) | 10 973 offers (0) | 10 973 | 10 973 | `offer_volume.total_job_offers` con `country ILIKE '%Spain%'` | Verde / Verde |
| Q04 | offers_companies | Sí (3 filtros) | 291 offers (0) | 291 | 291 | `offer_volume.total_job_offers` con `role_category = 'Data Engineer'`, `country = 'Spain'`, `posted_month = '2026-11'` | Verde / Verde |
| Q05 | offers_companies | Sí (3 filtros, joins `fact_offer_skills`+`dim_skill_list`, `group_by company_name`) | Randstad (0) | Randstad (11 ofertas) | Randstad (11 ofertas) | `offer_skills.skill_demand` agrupado por `company_name` con `role_category ILIKE '%Data Analyst%'`/`'%Data Analyst & BI%'`, `country ILIKE '%Netherlands%'`, `skill ILIKE '%SQL%'`, top por `RANK()` y desempate por nombre | Verde / Verde |
| Q06 | offers_companies | Sí (3 filtros) | 79 offers (0) | 79 (reintento) | 79 | `offer_volume.total_job_offers` con `country = 'Netherlands'`, `role_category = 'Data Scientist'`, `posted_month = '2026-11'` | Verde / Verde |
| Q07 | offers_companies | Sí (2 filtros) | 884 companies (0) | 884 (reintento) | 884 | `offer_volume.companies_hiring` con `country = 'Spain'` / `ILIKE '%Spain%'` y `posted_month = '2026-11'` | Verde / Verde |
| Q08 | salary | Sí (4 filtros, joins `fact_offer_skills`+`dim_skill_list`) | 36 500 EUR (±1) | 36 500 EUR (7 ofertas con salario) | EUR 36,500 | `offer_skills.skill_pair_median_salary_eur` + `offers_by_skill_with_salary` con `skill ILIKE '%Python%'`, `role_category ILIKE '%Data Engineer%'`, `country ILIKE '%Spain%'`, `posted_month = '2026-11'` | Verde / Verde |
| Q09 | salary | Sí (3 filtros) | 34 500 EUR (±1) | 34 500 EUR | EUR 34,500 | `offer_salary.median_mid_salary_eur` con `role_category = 'Data Engineer'`, `country = 'Spain'`/`ILIKE '%Spain%'`, `posted_month = '2026-11'` | Verde / Verde |
| Q10 | salary | Sí (3 filtros) | 38 767,22 EUR (±1) | 38 767,22 EUR (58 con salario) | EUR 38,767.22 | `offer_salary.avg_mid_salary_eur` con `role_category = 'Data Engineer'`/`ILIKE`, `country ILIKE '%Spain%'`, `work_mode ILIKE '%Remote%'` | Verde / Verde |
| Q11 | salary | No (1 filtro) | 15,8207 pp (±0,1) | 15,8 % | 15,8 % | `offer_salary.salary_disclosure_rate_pct` con `country ILIKE '%Spain%'` | Verde / Verde |
| Q12 | skills | Sí (3 filtros, joins `fact_offer_skills`+`dim_skill_list`) | 62 offers (0) | 62 | 62 | `offer_skills.skill_demand` con `skill = 'Python'`/`ILIKE '%Python%'`, `country = 'Spain'`/`ILIKE '%Spain%'`, `posted_month = '2026-11'` | Verde / Verde |
| Q13 | skills | Sí (2 filtros, joins `fact_offer_skills`+`dim_skill_list`) | 63 000 EUR (±1) | 63 000 EUR (787 con salario) | EUR 63,000 | `offer_skills.skill_pair_median_salary_eur` + `offers_by_skill_with_salary` con `skill = 'SQL'`/`ILIKE '%SQL%'` y `country = 'Netherlands'`/`ILIKE '%Netherlands%'` | Verde / Verde |
| Q14 | skills | Sí (2 tablas, join `dim_skill_list`, `group_by skill`) | Python (0) | Python (demanda 4 635) | Python (demanda 4 635) | `offer_skills.skill_demand` agrupado por `skill` con `skill IS NOT NULL`, top por `RANK()` y desempate por `skill` | Verde / Verde |
| Q15 | ai_trend | Sí (4 filtros, ejemplo obligatorio) | 1 offer (0) | 1 (muestra gobernada 6) | 1 (reintento; muestra 1 en ventana) | ES: ventana rodante 30 días (`posted_date BETWEEN date_sub(MAX(posted_date), 29) AND MAX(posted_date)`) con `country='Spain'`, `work_mode='Remote'`, `uses_ai=true`; EN corregido: `posted_date > MAX(posted_date) - INTERVAL 30 DAYS` sobre `offer_ai_adoption` (`ai_uses_ai_offers`, `ai_extracted_offers`); `NULL` ≠ `false` | Verde / Verde |
| Q16 | ai_trend | No (1 filtro) | 8 228 offers (0) | 8 228 | 8 228 | ES `offer_volume.total_job_offers` con `posted_month = '2026-11'`; EN `offer_monthly_trend.offers_posted` con `posted_month = '2026-11'` | Verde / Verde |

- **Resultado final:** **16/16 preguntas en Verde en ES y EN** (32/32
  respuestas `COMPLETED` y conformes dentro de la tolerancia declarada; 29
  primeras respuestas conformes + 3 reintentos conformes tras la corrección).
  Todas las consultas observadas usaron exclusivamente `job_offers.gold.*` y
  las metric views certificadas (`offer_volume`, `offer_work_mode`,
  `offer_salary`, `offer_skills`, `offer_ai_adoption`,
  `offer_monthly_trend`); sin `bronze`/`silver`/`ops`, sin
  `job_offers_dev`, sin filas individuales, sin la columna interna prohibida
  y sin PII. Los valores devueltos son agregados; el único nombre de empresa
  es `Randstad` (valor esperado RF-10 `company_skill`).

## 4. Tests offline y comprobaciones

| Comando | Resultado |
|---|---|
| `python -m pytest databricks_notebooks/tests/test_genie_ontology_benchmark.py -q` | **9 passed** (estructura y 15–20, 5 categorías, bilingüe ES/EN, ≥50 % complejas, 4 ejemplos obligatorios y dimensiones, fuentes trazables, tablas/metric views existentes, estados verdes, privacidad) |
| `python -m pytest databricks_notebooks/tests/test_genie_ontology_agents.py -q` | **19 passed** (incluye el test nuevo de valores canónicos y ventana rodante de 30 días) |
| `python -m pytest databricks_notebooks/tests/test_genie_ontology_validate.py -q` | **111 passed** (ajustes mínimos en tests que asumían `benchmark_questions` ausente) |
| `python -m pytest databricks_notebooks/tests/test_genie_ontology_ddl.py -q` | **44 passed** (ajuste mínimo de secciones presentes en la config real) |
| `python databricks_notebooks/genie_ontology/cli.py validate --config-dir databricks_notebooks/genie_ontology` | **rc=0** (`ok=true`, 16 preguntas, 6 metric views, 37 KPIs de paridad, 0 errores, 0 avisos) |
| `python databricks_notebooks/genie_ontology/cli.py agents --config-dir databricks_notebooks/genie_ontology --catalog all` y `--check` | **rc=0** (2 `.geniespace.json` sincronizados) |
| `python databricks_notebooks/genie_ontology/cli.py convergence --check specs/016-Genie-Ontology/convergence.md` | **rc=0** (matriz leída; `--require-green` pendiente de T-10/T-11) |
| `databricks bundle deploy -t prod --profile vs_code` (solo actualización del espacio tras la corrección) | **rc=0** (`Updated genie_spaces.talent_market_lens`; 0 jobs, 0 SQL) |
| `databricks bundle deploy -t dev --profile vs_code` (alinear dev desde el mismo origen, 0 €) | **rc=0** (`Updated genie_spaces.talent_market_lens`; 0 jobs, 0 SQL; warehouse sigue `STOPPED`, `num_clusters=0`) |
| `databricks genie list-spaces` + `get-space --include-serialized-space` (solo lectura) | `text_instructions` concatenado == `instructions.md` (5 613 caracteres) en prod y dev |

- Cambios de ficheros: nuevo
  `databricks_notebooks/genie_ontology/benchmark/questions.json` y
  `databricks_notebooks/tests/test_genie_ontology_benchmark.py`; actualizados
  `agents/instructions.md` y `agents/spaces/{job_offers,job_offers_dev}.geniespace.json`
  (corrección de instrucciones), tests mínimos de config real en
  `test_genie_ontology_validate.py`, `test_genie_ontology_ddl.py` y
  `test_genie_ontology_agents.py`; evidencia y `docs/costs.md`.

## 5. `[NO VERIFICADO]` y pendientes

- Factura real DBU/Azure, Account Console y cargos propios de Genie Agent:
  **`[NO VERIFICADO]`** (imputado ~0,43 € por la ventana mínima de 10 min del
  2X-Small; 0 cargos observados en la sesión).
- El benchmark se ejecutó sobre el snapshot `data_date 2026-12-16`; si el job
  semanal refresca el snapshot, las referencias deberán refrescarse/contrastarse
  contra el nuevo `data_date` antes de reutilizar el benchmark.
- Pendientes de la spec: `verifier` independiente de T-09, **T-10** (pregunta
  no-KPI del vídeo y grabación en ventana SQL #3) y **T-11** (documentación,
  coste real, convergencia y cierre). `convergence.md` y `plan.md` los actualiza
  el orquestador tras el `verifier`.
