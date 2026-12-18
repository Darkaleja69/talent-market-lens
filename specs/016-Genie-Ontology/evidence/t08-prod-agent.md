# T-08 — 3 Pages y dominio del catálogo en prod, Genie Agent prod y `AGENTS.md`

- **Fecha:** 2026-12-18
- **Rama / worktree:** `spec/016-genie-ontology` · `talent-market-lens-016`
- **Alcance:** verificación de solo lectura del dominio del catálogo aprobado
  (`ontology/domains.json`, `domains/job-offers`, `tag_key=job_offers_domain`) y
  de las **3 Pages** aprobadas (`PUBLISHED`) a nivel workspace/cuenta; cierre del
  deploy parcial de T-07 con `bundle validate -t prod` y `bundle deploy -t prod`
  **rc=0** (crea `genie_spaces.talent_market_lens`); verificación del Genie Agent
  de prod `talent_market_lens` sobre `job_offers.gold` y sus 17 objetos
  certificados; tests con `prod` en el nombre; `AGENTS.md` con la versión breve
  aprobada por la persona y aplicada (propuesta original conservada como
  histórico). Sin SQL, sin despertar el SQL warehouse y sin cambios de datos.
- **Coste:** **0 €** (0 runs de job, 0 ventanas SQL, 0 SQL warehouse; solo
  CLI/REST de lectura y deploy de bundle). Factura real DBU/Azure
  `[NO VERIFICADO]`. Acumulado estimado de la spec: **~0,98 € de 2 €**;
  ventanas SQL consumidas **1/3** (sin cambios); `docs/costs.md` no cambia.
- **SQL warehouse:** `STOPPED` (`num_clusters=0`, `2X-Small`) antes y después de
  todas las comprobaciones; 0 sesiones/ventanas SQL nuevas.

## 1. Dominio del catálogo y 3 Pages en prod (REST solo lectura, 0 €)

| Comprobación | Resultado |
|---|---|
| `databricks api get /api/2.0/domains --profile vs_code -o json` | Dominio vivo con `tag_key=job_offers_domain` (1 coincidencia): `domain_id=job-offers`, `effective_draft=false`, descripción exactamente igual a `ontology/domains.json` (`description_match=true`). Presente además el dominio de sistema `General` (`system.general_domain`). |
| `databricks api get /api/2.0/knowledge/pages --profile vs_code -o json` + detalle individual `GET /api/2.0/knowledge/pages/<id>` de las 3 | **3 Pages**, todas en el dominio de sistema `General` y en estado **`PUBLISHED`**; recuento de Pages vivas = 3. |
| Comparación con `ontology/pages/*.json` | `methodology_freshness` (`body_len=2191`), `semantic_model_kpis` (`body_len=2574`) y `table_relationships_recipes` (`body_len=3329`): `state_match=true`, `body_match=true`, `description_match=true`, `display_match=true` y `synonyms` vivos (lista combinada ES/EN ordenada) iguales como conjunto a los ES/EN versionados (`synonyms_set_match=true`) en las 3. |
| Escritura REST | **0 escrituras**: no se reaplicó nada porque el estado vivo coincide con el contenido versionado; sin cambios de objetos. |

## 2. Cierre del deploy prod (T-07 parcial → rc=0)

| Comando | Resultado |
|---|---|
| `databricks bundle validate -t prod --profile vs_code` | **Validation OK!** (rc=0; target `prod`, bundle `talent-market-lens`). |
| `databricks bundle deploy -t prod --profile vs_code` | **rc=0**. Salida exacta (saneada de rutas/usuario del workspace): `Uploading bundle files to <workspace>/.bundle/talent-market-lens/prod/files...`; `Created genie_spaces.talent_market_lens`; `Created genie_spaces.talent_market_lens.permissions`; `Files: 0 uploaded, 0 deleted`; `Resources: 2 created, 0 changed, 0 deleted, 8 unchanged`. Sin 403. No ejecutó el job, ni SQL, ni tocó `elt`. |
| `databricks bundle summary -t prod --profile vs_code` | Recurso `Genie Spaces: talent_market_lens` con nombre `Talent Market Lens` y URL del espacio prod; job `genie_ontology` existente (sin cambios) y resto de jobs del bundle (`elt`, `catalog_metadata`, `dedupe_oneoff`) intactos. |
| `databricks warehouses list --profile vs_code -o json` (antes y después) | **`STOPPED`** (`num_clusters=0`): el deploy y las lecturas no despertaron el warehouse. |

- **Nota de causa (T-07):** el 403 del deploy parcial anterior ocurría con las
  metric views aún inexistentes; una vez creadas por el run de T-07, el mismo
  deploy prod termina **rc=0** y crea el espacio y sus permisos. No se requiere
  paso manual de UI: la configuración del agente prod es **100 % como código**
  vía `resources/genie_ontology.genie_space.yml` (con `warehouse_id` y
  `parent_path` bajo el home del usuario actual fijados en el recurso y
  documentados en `docs/RUNBOOK.md` §9.12).

## 3. Genie Agent prod como código y verificación de solo lectura (0 €)

| Comprobación | Resultado |
|---|---|
| `databricks genie list-spaces --page-size 100 --profile vs_code -o json` | **2 espacios**: el nuevo de prod con título `Talent Market Lens` y descripción igual a `agents/agent.json`, y el de dev con prefijo de modo development del bundle (etiqueta de usuario **redactada**). Ambos con el `warehouse_id` existente del `Serverless Starter Warehouse`. |
| `databricks genie get-space <space-id> --include-serialized-space --profile vs_code -o json` (solo lectura) | Respuesta con `title=Talent Market Lens`, `description` igual a `agent.json`, `warehouse_id` esperado y `serialized_space` v2. `parent_path`/IDs internos de espacio y usuario **omitidos** de esta evidencia. |
| Comparación normalizada con `agents/spaces/job_offers.geniespace.json` | **`normalized expected == normalized live: true`**: la API fusiona `data_sources.metric_views` dentro de `data_sources.tables` (17 ordenados) y parte `text_instructions.content` en líneas (43 elementos que, concatenados, coinciden exactamente con `instructions.md`, 4529 caracteres); `config`, `data_sources`, `instructions` (IDs, `join_specs` y texto) y `version` idénticos al `.geniespace.json` versionado normalizado de la misma forma. |
| Objetos expuestos | **17 identificadores** `job_offers.gold.*` (≤ 50 del producto; las metric views cuentan): **11 tablas/vistas gold certificadas** (`companies_complete_catalog`, `dim_calendar`, `dim_currency`, `dim_skill_list`, `fact_offer_benefits`, `fact_offer_certifications`, `fact_offer_languages`, `fact_offer_skills`, `fact_offer_skills_ai`, `fact_offers`, `v_fact_offer_skills_all`) + **6 metric views certificadas** (`offer_ai_adoption`, `offer_monthly_trend`, `offer_salary`, `offer_skills`, `offer_volume`, `offer_work_mode`). Sin `job_offers_dev`, sin `bronze`/`silver`/`ops`, sin `v_ai_review_sample`. |
| `config.sample_questions` | **12 sample_questions** (6 pares bilingües ES/EN de `agents/sample_questions.json`), ordenados por `id` hex32 determinista. |
| `instructions` | **1 `text_instructions`** (contenido = `instructions.md`); **12 `join_specs`** con condición entre backticks y anotación `--rt=FROM_RELATIONSHIP_TYPE_MANY_TO_ONE--` (**12/12 `MANY_TO_ONE`**), lados con identificadores `job_offers.gold.*`, IDs y aliases preservados. |
| Privacidad | Escaneo de contenido del serialized live (excluyendo campos `id`): **0 coincidencias** de reglas de privacidad, sin la columna interna prohibida ni PII; `check_serialized_space` sobre el espacio renderizado contra catálogo prod: **0 errores**. |

## 4. Tests offline `-k prod` (RF-7)

- Añadidos a `databricks_notebooks/tests/test_genie_ontology_agents.py`:
  - `test_prod_agent_space_objects_are_certified_gold_without_dev_or_non_gold_layers`:
    `agents/spaces/job_offers.geniespace.json` == render prod, v2, checker contra
    catálogo esperado sin errores, 17 objetos `job_offers.gold.*` = tablas y
    metric views de `certification.json` (≤ 50), sin dev/bronze/silver/ops ni
    `v_ai_review_sample`, 12 sample questions, 1 instrucción = `instructions.md`,
    12 joins con backticks y `MANY_TO_ONE`, privacidad.
  - `test_prod_agent_space_shares_source_with_dev_except_catalog_and_matches_evidence_fields`:
    misma fuente dev/prod salvo catálogo (config/instrucciones/IDs/joins
    idénticos; identificadores reescritos solo con el prefijo de catálogo),
    recurso bundle prod con `file_path` resuelto a `${var.catalog}` y campos
    esperados de esta evidencia (`T-08`, `Talent Market Lens`,
    `job_offers.gold.*`, 17 identificadores, 12 sample_questions, 12 join_specs,
    MANY_TO_ONE, PUBLISHED, job-offers, STOPPED, rc=0, 0 €) saneados.
  - `test_serialized_space_checker_requires_quoted_join_aliases_and_expected_catalog`
    y endurecimiento acotado del checker (INFO i-3 de `verifier-T-06.md`):
    `check_serialized_space(..., expected_catalog=...)` valida catálogo esperado
    en `data_sources` y lados de `join_specs`, aliases iguales al nombre del
    objeto, referencias entre backticks sin `alias.columna` sin citar; `cli.py
    agents` pasa el catálogo destino. Tests negativos nuevos.
- Comandos y resultados (ver §6; sin red, sin CLI Databricks, sin SQL).

## 5. `AGENTS.md`: versión breve aprobada y aplicada

- La persona aprobó una **versión breve** (3 sub-bullets) el 2026-12-18 y el
  orquestador la aplicó en `AGENTS.md` como sub-bullet `Ontología de Genie
  (spec 016)` dentro de `## Datos (Genie Code)`: métricas canónicas de las 6
  metric views, agente `talent_market_lens` dev/prod (17 objetos) y
  frescura/uso/tolerancias/privacidad.
- La propuesta original detallada se conserva como histórico en
  `evidence/t08-agents-md-proposal.md`.

## 6. Comandos offline ejecutados

| Comando | Resultado |
|---|---|
| `python -m pytest databricks_notebooks/tests/test_genie_ontology_agents.py -q -k prod` | **2 passed** (los 2 tests con `prod` en el nombre: objetos/config prod, misma fuente dev/prod + evidencia; 16 deseleccionados) |
| `python -m pytest databricks_notebooks/tests/test_genie_ontology_agents.py -q` | **18 passed** |
| `python -m pytest databricks_notebooks/tests/test_genie_ontology_ddl.py -q` | **44 passed** |
| `python -m pytest databricks_notebooks/tests/test_genie_ontology_validate.py -q` | **111 passed** (total offline 18 + 44 + 111 = **173 passed**) |
| `python databricks_notebooks/genie_ontology/cli.py validate --config-dir databricks_notebooks/genie_ontology` | rc=0 (`ok=true`; única sección pendiente `benchmark_questions`, aviso esperado de T-09) |
| `python databricks_notebooks/genie_ontology/cli.py render --check --config-dir databricks_notebooks/genie_ontology` | rc=0 (6 YAML sincronizados) |
| `python databricks_notebooks/genie_ontology/cli.py agents --config-dir databricks_notebooks/genie_ontology --catalog all --check` | rc=0 (2 `.geniespace.json` sincronizados) |

## 7. `[NO VERIFICADO]` y pendientes

- Factura real DBU/Azure, Account Console y cualquier cargo propio de Genie
  Agent: **`[NO VERIFICADO]`** (0 € estimados en T-08; sin runs ni SQL).
- El contenido de `serialized_space` se verificó contra la API viva de solo
  lectura y se normalizó como en T-06; no se ejecutaron preguntas al agente prod
  en T-08 (las preguntas despiertan el warehouse y corresponden a las ventanas
  SQL #2/#3 de T-09/T-10).
- `AGENTS.md` aplicado en versión breve aprobada por la persona (ver §5);
  propuesta original en `evidence/t08-agents-md-proposal.md`.
- Pendientes: T-09 benchmark (ventana SQL #2), T-10 vídeo (ventana SQL #3),
  T-11 docs/coste/convergencia; `convergence.md` lo actualiza el orquestador tras
  el `verifier`.
