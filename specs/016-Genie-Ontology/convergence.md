# Convergencia — ontología de Genie (certificación, metric views y agentes)

> Matriz de convergencia de la spec 016. El **verificador independiente**
> (contexto fresco) revisa cada tarea y su informe; el orquestador actualiza
> esta matriz y su historial tras el informe; no se declara un RF en verde sin
> comando, evidencia y revisión del diff.
>
> Estados: `Pendiente`, `En curso`, `Verde`, `Desviación aprobada`, `Bloqueado`.
> Un `Bloqueado` o un hallazgo `BLOQUEANTE` impide el commit de la tarea y el
> merge. Los RF con comprobación real pendiente quedan `En curso` con nota
> `[NO VERIFICADO]` hasta su tarea de cierre.
>
> **Comando de convergencia:**
> `python databricks_notebooks/genie_ontology/cli.py convergence --check specs/016-Genie-Ontology/convergence.md`
> debe salir 0 antes del cierre; en el cierre, con `--require-green`, todas las
> filas deben estar en `Verde` o `Desviación aprobada`. La ruta del módulo y de
> los comandos es provisional: T-02 fija la definitiva y actualiza esta matriz
> manteniendo la prueba equivalente.
>
> Actualizado el 2026-12-17 al abrir la spec: todas las filas parten en
> `Pendiente`. Presupuesto operativo ≤ 2 €; máximo 3 ventanas SQL; warehouse
> `STOPPED`.
>
> **Actualización T-01 (2026-12-18) tras spikes (detalle en
> `evidence/t01-baseline.md`):** `parity.json` medido con `data_date
> 2026-12-16`; la política `system.certification_status` existe
> (`certified`/`deprecated`) pero `ASSIGN` queda `[NO VERIFICADO]` (pendiente
> de la persona); metric views compatibles por docs con DBR 17.3 + YAML 1.1
> (ejecución `[NO VERIFICADO]` hasta T-05); Genie Agent versionable como
> código con `resources.genie_spaces`/`genie` CLI y `serialized_space` v2 con
> `data_sources.metric_views`, límite confirmado de 50 objetos incluyendo
> metric views; dominios/Pages disponibles por REST (`/api/2.0/domains`,
> `/api/2.0/knowledge/pages`) sin objetos propios aún (escritura `[NO
> VERIFICADO]` hasta T-06); validador/DDL de la 015 compatible sin cambios
> (certificación en `certification.json`); el pbip no mide `ai_*` (benchmark
> IA sobre el export).
>
> **Ajuste de la persona (2026-12-18):** el benchmark exige preguntas con
> filtros y cruces entre tablas (≥ 50 % con 2+ filtros o join; ejemplos
> obligatorios rol+país+mes, skill+rol+país, empresa+skill e IA+remoto+país);
> reflejado en RF-2, RF-10, T-03 y T-09.
>
> **Decisiones de la persona (2026-12-18, tarde):** (1) **vídeo (RF-13):** los 3
> candidatos de T-01 (Total Job Offers, Remote-Friendly Share, demanda de
> Python) quedan **descartados para el vídeo** y solo valen como prueba/humo;
> el vídeo usará una **pregunta natural no-KPI que relacione varias tablas**,
> a diseñar y aprobar antes de T-10; (2) **Pages (RF-8): aprobadas 3 Pages**
> para demostrar más contexto (documentación/contexto de negocio y recetas para
> usuarios; las relaciones técnicas siguen en metric views/joins del agente);
> se diseñan antes de T-06 y se aplican en dev (T-06) y prod (T-08), coste 0 €;
> (3) **dominio:** **aprobado por la persona el 2026-12-18** (actualización
> posterior; se declara/implementa en `ontology/domains.json` y se aplica en
> dev T-06 y prod T-08; si la escritura REST fallara por permisos, desviación
> aprobada y pasos UI en RUNBOOK sin bloquear las Pages ni el resto).
>
> **Actualización T-02 (2026-12-18) — contrato y CLI definitivos:** módulo puro
> `databricks_notebooks/genie_ontology/` (`model`, `loader`, `validate`,
> `render`, `ddl`, `cli`); contrato en `genie_ontology/README.md`
> (`metric_views/*.json` como fuente única editable + YAML 1.1 renderizado y
> versionado en `metric_views/yaml/*.yaml` con `${var.catalog}`, regenerado con
> `cli.py render` y verificado en `validate`; `certification.json`,
> `ontology/domains.json`, `ontology/pages/*.json`, `agents/`,
> `benchmark/{questions,parity}.json`); fixtures en
> `databricks_notebooks/tests/fixtures/genie_ontology/` y tests en
> `databricks_notebooks/tests/test_genie_ontology_validate.py`. `validate`
> exige `metric_views` y valida lo presente avisando de las demás secciones
> pendientes; `--require-complete` exige todas las secciones (validación
> final). Un fichero presente con JSON `null`/`{}` es inválido, no ausente.
> `ddl --dry-run` es stub con 0
> cambios hasta T-04. Los comandos de la matriz no cambian; el contenido real
> de las secciones lo completan T-03/T-04/T-06/T-09.
>
> **Actualización T-04 (2026-12-18) — DDL/REST idempotente, certificación,
> 3 Pages y job (detalle en `evidence/t04-ddl.md`):** `ddl.py` implementa el
> diff real puro (metric views `CREATE/ALTER VIEW ... WITH METRICS LANGUAGE
> YAML` comparando YAML normalizado; certificación solo añadiendo el tag que
> falta o sustituyendo solo `system.certification_status`, sin tocar tags
> ajenos; dominios gestionados (dominio del catálogo aprobado el 2026-12-18;
> se implementa en T-06) y Pages por REST; fallo sin sentencias ni
> operaciones REST si falta un objeto fuente/referenciado). `certification.json`
> real con 11 objetos gold de negocio (sin `v_ai_review_sample`) + 6 metric
> views; 3 Pages aprobadas en `ontology/pages/*.json` (inglés, sin PII ni
> columna interna prohibida) con dominio de sistema `General`
> (`system.general_domain`) y estado `DRAFT` (publicar requiere permisos
> `[NO VERIFICADO]`); en T-04 no se crea aún `ontology/domains.json` ni se
> aplica dominio de catálogo (el dominio fue **aprobado el 2026-12-18** y se
> implementará en T-06/T-08, RF-8); `validate --require-complete` admite
> `domains` como opcional mientras las Pages usen `General`. `cli.py ddl
> --dry-run` deja de ser stub: lee el estado vivo en solo lectura con el CLI de
> Databricks (REST, sin SQL warehouse) o con `--live-state <json>`; el comando
> de la matriz sigue siendo válido. Wrapper `genie_ontology_apply.ipynb` y job
> `resources/genie_ontology.job.yml` (sin schedule, clúster de job single-node,
> sin SQL warehouse); el wrapper lee estado vivo en clúster, aplica solo
> cambios y calcula paridad con `parity.py` contra `benchmark/parity.json`.
> `validate` real rc=0, `render --check` rc=0, `bundle validate -t dev` OK,
> `pytest test_genie_ontology_ddl.py` 35 passed y
> `test_genie_ontology_validate.py` 111 passed; coste 0 €; ejecución real UC,
> permisos REST y paridad viva `[NO VERIFICADO]` hasta T-05/T-06/T-07.
>
> **Actualización T-05 (2026-12-18) — aplicación dev e idempotencia (detalle en
> `evidence/t05-dev-run.md`):** deploy dev del job `genie_ontology`; dos runs
> previos fallidos por incompatibilidades reales de YAML DBR 17.3 corregidas en
> la rama (`decimal_places` como objeto `{type, places}`, `dimensions` en vez
> de `fields`, `"on"` entrecomillado, `date_format`/`leading_zeros`), run de
> aplicación SUCCESS con 26 cambios (6 metric views, 17 tags
> `system.certification_status = certified`, 3 Pages `DRAFT`) y run de
> idempotencia SUCCESS con **0 changes**. Paridad del job en dev informativa/no
> bloqueante contra la referencia prod (`benchmark/parity.json`, `data_date
> 2026-12-16`): 31 evaluados, 17 conformes, 14 desviaciones de snapshot dev
> (delta −23 ofertas totales; tabla en la evidencia), 6 omitidos export-only,
> 0 errores; en prod (`job_offers`) la paridad sigue siendo estricta.
> Definición viva canónica de UC comparada con un parser YAML 1.1 de
> subconjunto y detalle de Pages leído por `GET` individual. Verificación
> CLI/API: 17 objetos gold (11 tablas/vistas + 6 metric views), certificación
> en los 17, tags ajenos preservados, 3 Pages `DRAFT` en dominio `General`,
> `ddl --dry-run` dev **0 changes**, warehouse `STOPPED` antes/después. Tests
> offline 44 + 111 passed. Coste estimado **~0,42 €** (4 runs, 33,84 min ×
> 0,75 €/h; techo parcial 0,40 € superado marginalmente ~0,02 € por los 2 runs
> fallidos; factura real `[NO VERIFICADO]`), anotado en `docs/costs.md`.
> Pendiente de T-06/T-07: agente dev y humo, verificación/publicación de
> Pages/dominio y aplicación prod/paridad estricta.
>
> **Corrección de verificación T-05 (M-1/m-1/m-2/m-3/i-2/i-3/i-4,
> 2026-12-18) — limitación inicial L-1, mitigada después:** se registró la
> **limitación L-1** de metadatos de agente no visibles en la definición
> canónica viva (REST `tables get`) en RF-2/RF-4: en el snapshot sin metadatos,
> un cambio solo de `display_name`/`synonyms`/`format`/comentarios de campo
> devolvía 0 changes y no emitía `ALTER VIEW`; responsable: persona
> (aceptación) y orquestador; seguimiento en T-06/T-09 (ajustes de metadatos
> del agente), con procedimiento manual seguro en `docs/RUNBOOK.md` §9.11
> (T-11) y confirmación de exposición en `DESCRIBE` Spark `[NO VERIFICADO]`.
> Esta limitación fue sustituida por el workaround aprobado del párrafo
> siguiente (API REST 2.1 + forzado determinista).
> En producción la paridad es estricta y bloqueante para cualquier catálogo
> distinto de `job_offers_dev`, también si falta `benchmark/parity.json`
> (m-2); en dev sigue informativa. Margen real del techo global por techos:
> ~0,423 € (T-05) + 0,25 € (T-07) + 1,29 € (3 ventanas SQL) = ~1,963 € de 2 €
> (margen ~0,037 €, no holgado); la superación del techo parcial de T-05 y los
> 4 runs (2–3 previstos) requieren aprobación explícita de la persona antes
> de T-06. Tests offline actualizados: 44 + 111 passed.
>
> **Workaround L-1 exigido por la persona y aprobado para T-06 (2026-12-18):**
> la persona exige un workaround fiable para cambios solo de metadatos; sin
> coste, sin deploy/run/SQL y sin escrituras: (1) la API REST 2.1 de Unity
> Catalog (`GET /api/2.1/unity-catalog/tables/<full_name>`) expone en solo
> lectura `columns[].metadata` (`display_name`, `synonyms`, `format`) y los
> comentarios (verificado en dev con el perfil `vs_code`; `tables get` no los
> expone en `view_definition`); el CLI y el wrapper la leen para comparar
> metadatos y emitir `ALTER VIEW` cuando cambian; (2) forzado determinista
> `cli.py ddl --dry-run --force-metric-view-metadata <nombres|all>` y parámetro
> de job/wrapper `force_metric_view_metadata` (default vacío; sin él la
> idempotencia sigue en 0 changes; nombres desconocidos fallan sin aplicar);
> (3) procedimiento operativo en `docs/RUNBOOK.md` §9.11 como vía principal por
> clúster de job, sin SQL manual ni SQL warehouse; tests offline 44 + 111.
> **L-1 queda mitigada con forzado explícito** y seguimiento T-06/T-09; la
> ejecución real del wrapper con la llamada API 2.1 queda `[NO VERIFICADO]`
> hasta el próximo run. La persona también aprueba continuar con T-06 (ventana
> SQL #1) y el dominio del catálogo (se implementará en T-06).
>
> **Actualización T-06 (2026-12-18) — agente dev, dominio/Pages y humo
> (detalle en `evidence/t06-dev-agent.md`):** configuración del agente
> versionada en `agents/` y `serialized_space` v2 determinista en
> `agents/spaces/{job_offers_dev,job_offers}.geniespace.json` (`cli.py agents`);
> recurso bundle `resources/genie_ontology.genie_space.yml`
> (`resources.genie_spaces.talent_market_lens`) desplegado en dev (17 objetos
> gold certificados = 11 tablas + 6 metric views, ≤ 50; deploy sin SQL ni job).
> Dominio del catálogo: política de tag gobernado `job_offers_domain` y
> dominio `domains/job-offers` creados por CLI/REST (el `domain_id` exige
> RFC-1034: `job_offers` → `job-offers`; `ddl.domain_resource_id` + tests);
> 3 Pages verificadas por `GET` detalle y **publicadas** (`PUBLISHED`) por
> REST. Humo en la ventana SQL #1 (4 preguntas ES/EN en una ventana;
> warehouse `STOPPED` antes y tras parada explícita): 291 ofertas (ES y EN),
> 36 500 EUR (cruce skill+rol+país+mes) y Randstad (empresa+skill), coherentes
> con la referencia dev de T-05. Coste ~0,43 € estimados (`[NO VERIFICADO]`
> factura real; acumulado estimado ~0,85 € de 2 €; ventanas 1/3); tests
> offline 111 + 44 + 15 = **170 passed**; `validate`/`render --check`/
> `agents --check`/`ddl --dry-run` dev `0 changes`/`bundle validate -t dev`
> OK. Sin marcar en verde antes de la revisión del `verifier`; prod, `-k prod`,
> benchmark y vídeo quedan en T-07/T-08/T-09/T-10; factura real y ejecución
> del wrapper/API 2.1 en un run `[NO VERIFICADO]` hasta T-07.
>
> **Actualización T-07 (2026-12-18) — aplicación prod y verificación (detalle en
> `evidence/t07-prod-run.md`, revisión en `verifier-T-07.md`, veredicto PASA)**:
> aprobación explícita de la persona; `bundle validate -t prod` OK;
> `bundle deploy -t prod` **parcial rc=1** (creó el job `genie_ontology` prod id
> `384666574116605` sin schedule/clúster single-node y subió 156 ficheros; falló
> al crear `genie_spaces.talent_market_lens` con 403 y mensaje de metric views
> inexistentes; sin SQL ni acciones extra; T-08 redespliega y registra rc=0);
> **1 run único** `233543431980875` **SUCCESS** en 603,603 s (setup 442 s +
> ejecución 161 s): **23 cambios** = 6 metric views (`METRIC_VIEW` `version:
> 1.1`) + 17 tags `system.certification_status = certified` (11 tablas/vistas + 6
> metric views; `v_ai_review_sample` sin certificar), 44 tags ajenos preservados,
> 0 REST (Pages/dominio ya coincidían). **Paridad estricta OK:** 37 KPIs, 31
> evaluados, 31 conformes, 0 desviaciones, 6 omitidos solo-export, 0 errores
> (`data_date 2026-12-16`). API 2.1 con metadatos vivos en las 6 metric views;
> wrapper/API 2.1 ejecutado en el run (pre-creación fallback canónico, stdout no
> expuesto). `ddl --dry-run` prod **rc=0, 0 changes**. Tests offline 170 passed;
> warehouse `STOPPED` antes/después; 0 ventanas SQL (1/3); coste **~0,126 €**
> estimados (603,603 s × 0,75 €/h, techo 0,25 € no superado; acumulado ~0,98 €
> de 2 €; peor caso con 2 ventanas ~1,84 €; factura real `[NO VERIFICADO]`).
> MENOR de verificación trasladado a T-08: su Comprobación exige `bundle deploy
> -t prod` rc=0 y registrar la salida exacta del redespliegue. Pendientes T-08
> (genie space prod, `-k prod`, `AGENTS.md`), T-09, T-10, T-11.
>
> **Actualización T-08 (2026-12-18) — Pages/dominio prod, agente prod y `AGENTS.md`
> (detalle en `evidence/t08-prod-agent.md`, revisión en `verifier-T-08.md`):**
> REST de solo lectura en prod confirma dominio `job_offers_domain`/`domains/job-offers`
> y **3 Pages `PUBLISHED`** con contenido/estado/display/sinónimos coincidentes
> (0 escrituras). **Deploy prod cierra el parcial de T-07 con rc=0** (`Created
> genie_spaces.talent_market_lens` y `.permissions`; 2 creados, 0 cambiados, 8 sin
> cambios), sin 403 ni job/SQL y sin tocar `elt`; warehouse `STOPPED` antes/después.
> **Agente prod** `talent_market_lens`: `version=2`, 17 identificadores
> `job_offers.gold.*` certificados (11 tablas/vistas + 6 metric views, ≤ 50),
> 12 sample questions, 1 text instructions (= `instructions.md`, 4529 caracteres),
> 12 joins `MANY_TO_ONE`; comparación normalizada con
> `agents/spaces/job_offers.geniespace.json` exacta. Tests `-k prod` **2 passed**,
> `test_genie_ontology_agents.py` **18 passed**, `ddl` 44, `validate` 111 (**173
> passed**); checker `serialized_space` endurecido acotado (`expected_catalog`,
> backticks/alias). **`AGENTS.md`: versión breve aprobada por la persona (2026-12-18)
> y aplicada** (3 sub-bullets; propuesta original en
> `evidence/t08-agents-md-proposal.md` como histórico); `docs/RUNBOOK.md` §9.12
> actualizado. **Coste 0 €** (0 runs, 0 ventanas SQL; 1/3 sin cambios; acumulado
> ~0,98 € de 2 €; factura real `[NO VERIFICADO]`). Revisión: 1.ª ronda PASA CON
> CAMBIOS (M-1 contradicción documental sobre el estado de `AGENTS.md`, corregida
> en evidencia/`evidence.md`/`plan.md`); 0 BLOQUEANTE/MAYOR/MENOR abiertos tras
> cierre. Pendientes T-09, T-10, T-11.
>
> **Actualización T-09 (2026-12-18) — benchmark bilingüe en prod, ventana SQL #2
> (detalle en `evidence/t09-benchmark.md`, revisión en `verifier-T-09.md`):**
> `benchmark/questions.json` con **16 preguntas** en las 5 categorías (`routing`
> 3, `offers_companies` 4, `salary` 4, `skills` 3, `ai_trend` 2), bilingües
> ES/EN, **11/16 complejas (68,8 %)** y los 4 ejemplos obligatorios RF-10;
> `expected` trazables desde `parity.json` o DuckDB local sobre
> `gold/pbi_export` prod (`data_date 2026-12-16`), sin PII ni columna interna.
> `test_genie_ontology_benchmark.py` **9 passed**; tests previos ajustados
> mínimamente (**183 passed**: 9 + 19 + 111 + 44). **Ventana SQL #2:** warehouse
> `STOPPED` antes (21:48:28 UTC); 32 respuestas ES/EN (`start-conversation`,
> `COMPLETED`), 29/32 conformes en la primera pasada y 3 fallos corregidos
> dentro de la ventana (Q06 ES Países Bajos, Q07 ES filtro España, Q15 EN
> ventana de 30 días) con ajustes en `agents/instructions.md` (país/rol canónico
> en inglés, no omitir filtros, `posted_date > MAX(posted_date) - INTERVAL 30
> DAYS`), regeneración determinista de ambos `.geniespace.json` y `bundle
> deploy -t prod` rc=0 (también dev para misma fuente; 0 jobs/SQL); reintento
> 21:52:39–21:53:13 UTC → **16/16 preguntas en Verde en ES y EN (32/32)**.
> Parada explícita y `STOPPED` confirmado; actividad ~4 min 47 s; coste
> **~0,43 € estimados** (ventana mínima; factura real `[NO VERIFICADO]`),
> ventanas **2/3**, acumulado **~1,41 € de 2 €**; anotado en `docs/costs.md`.
> `cli.py validate` rc=0 (0 errores/avisos), `render`/`agents`/`convergence`
> `--check` rc=0; `AGENTS.md`/`RUNBOOK.md` sin cambios (propuestas para T-11).
> Pendientes T-10 (ventana SQL #3) y T-11 (cierre/documentación).

| RF | Criterio resumido | Comando / prueba | Evidencia | Estado | Notas |
|---|---|---|---|---|---|
| RF-1 | Fuente única versionada en `genie_ontology/` | `cli.py validate --config-dir databricks_notebooks/genie_ontology` + `pytest test_genie_ontology_validate.py -q -k load` | — | Pendiente | Contrato fijado en T-02 (`README.md`; `metric_views/*.json` fuente única + `metric_views/yaml/*.yaml` versionado y verificado en sync; validación parcial por defecto y `--require-complete` final); contenido real en T-03+ |
| RF-2 | 5-8 metric views con display_name, sinónimos ES/EN, dimensiones, medidas, filtros y joins (también para filtros/cruces del benchmark) | `pytest test_genie_ontology_validate.py -q -k "metric_view or synonyms or privacy"` + `cli.py validate` | `evidence/t03-metric-views.md`, `evidence/t05-dev-run.md` | En curso | T-03: 6 metric views reales + 6 YAML versionados; 17 KPIs obligatorios y 13 dimensiones cubiertos, joins de skills (`fact_offer_skills`+`dim_skill_list`) y calendario (`dim_calendar`); `python_offer_share_pct` con denominador sensible a filtros (Python) y `skill_pair_median_salary_eur` con grano par explícito; todas las referencias a tablas usan `${var.catalog}`, render sustituye catálogo y el validador rechaza tablas gold sin cualificar tras `FROM`/`JOIN`; descripción raíz de `offer_skills` actualizada; validación rc=0 y 111 tests en verde; **T-05**: 6 metric views creadas y verificadas en dev (`METRIC_VIEW`, definición `version: 1.1`); **L-1 mitigada (2026-12-18)**: API REST 2.1 expone `columns[].metadata` (`display_name`/`synonyms`/`format`) y comentarios; el diff emite `ALTER VIEW` si cambian, y existe forzado determinista `--force-metric-view-metadata`/`force_metric_view_metadata`; responsable persona/orquestador, seguimiento T-06/T-09; RUNBOOK §9.11; exposición Spark `[NO VERIFICADO]`); prod `[NO VERIFICADO]` hasta T-07 |
| RF-3 | Paridad de cifras con el dashboard/export dentro de tolerancia | `pytest test_genie_ontology_validate.py -q -k parity` + paridad en job | `evidence/t03-metric-views.md`, `evidence/t05-dev-run.md` | En curso | Referencias de T-01 (`parity.json`, `data_date 2026-12-16`); T-03 finaliza `parity.json` y mide en local con DuckDB; **T-05** paridad viva en el job dev contra la referencia prod en modo informativo/no bloqueante (31 evaluados, 17 conformes, 14 desviaciones de snapshot dev con delta −23 ofertas totales etc. — deltas en `evidence/t05-dev-run.md`; 6 omitidos export-only; 0 errores); **T-07**: paridad estricta viva en prod OK (`mode=strict`, `ok=true`, 31/31 conformes, 0 desviaciones, 6 omitidos solo-export, `data_date 2026-12-16`, revisado en `verifier-T-07.md`); pendiente refresco/contraste en T-09/T-10 si deriva el snapshot |
| RF-4 | Job `genie_ontology` idempotente, fallo seguro sin cambios parciales, sin schedule, sin SQL warehouse | `bundle validate -t dev` + doble `bundle run genie_ontology -t dev` + `cli.py ddl --dry-run --config-dir databricks_notebooks/genie_ontology --catalog job_offers_dev` (estado vivo solo lectura CLI/REST o `--live-state <json>`, sin SQL warehouse) | `evidence/t04-ddl.md`, `evidence/t05-dev-run.md` | En curso | T-04: diff/DDL/REST puro real en `ddl.py`, wrapper y job sin schedule ni warehouse; tests offline 37 passed y `bundle validate -t dev` OK; falla sin sentencias/operaciones REST si falta objeto fuente/referenciado; **T-05**: deploy dev y doble run final SUCCESS (26 cambios y **0 changes**), `ddl --dry-run` dev **0 changes** rc=0, sin SQL warehouse, warehouse `STOPPED`; **L-1 (M-1) mitigada (2026-12-18)**: API REST 2.1 expone metadatos de agente (`columns[].metadata` + comentarios) y el diff emite `ALTER VIEW` si cambian; forzado determinista explícito `--force-metric-view-metadata`/`force_metric_view_metadata` sin SQL warehouse (RUNBOOK §9.11; responsable persona/orquestador; T-06/T-09; vía principal por clúster de job; ejecución real del wrapper con API 2.1 `[NO VERIFICADO]` hasta próximo run); en prod la paridad bloquea también si falta `benchmark/parity.json` (m-2); **T-07**: `bundle validate -t prod` OK, `bundle deploy -t prod` parcial rc=1 (job prod creado; `genie_spaces` falló con 403 por metric views inexistentes, T-08 redespliega), 1 run único SUCCESS con 23 cambios (6 metric views + 17 tags, 0 REST), `ddl --dry-run` prod **0 changes**, warehouse `STOPPED` antes/después, 0 ventanas SQL; wrapper/API 2.1 ejecutado en el run (post-creación verificado por GET API 2.1); pendiente T-08 |
| RF-5 | Certificación `system.certification_status = certified` en gold expuestas + metric views | `pytest test_genie_ontology_ddl.py -q -k certification` + `tables get` + evidencia | `evidence/t04-ddl.md`, `evidence/t05-dev-run.md` | En curso | T-04: `certification.json` con 11 tablas/vistas gold de negocio (sin `v_ai_review_sample`) + 6 metric views; DDL solo añade el tag ausente o sustituye solo nuestra clave, sin tocar tags ajenos; **T-05**: aplicado y verificado en dev `system.certification_status = certified` en los 11 objetos gold y las 6 metric views (17), tags ajenos preservados; **T-07**: aplicado y verificado en prod `job_offers.gold` (17/18 objetos certificados; `v_ai_review_sample` sin certificar; 44 tags ajenos preservados, 0 borrados) y tags de catálogo/esquema intactos (revisado en `verifier-T-07.md`); cierre en T-11 |
| RF-6 | Genie Agent dev sobre `job_offers_dev.gold` + metric views (límite del producto confirmado en T-01: 50, las metric views cuentan), versionado o export | `pytest test_genie_ontology_agents.py -q` + export/evidencia + humo | `evidence/t06-dev-agent.md` | En curso | **T-06**: `agents/` versionado (instrucciones inglés con enrutado/frescura/ES-EN/filtros/cruces/privacidad; 6 pares ES/EN; 12 joins con cardinalidad y columnas gold) + `serialized_space` v2 determinista `agents/spaces/{job_offers_dev,job_offers}.geniespace.json` (`cli.py agents --check` rc=0); recurso bundle `genie_spaces.talent_market_lens` desplegado en dev (17 objetos = 11 tablas gold + 6 metric views certificadas, ≤ 50; deploy sin SQL); export `get-space --include-serialized-space` verificado (17 identificadores `job_offers_dev.gold.*`; la API normaliza `metric_views` dentro de `tables` y parte instrucciones en líneas, IDs/joins/preguntas preservados); humo ES/EN en ventana SQL #1 con 4 preguntas correctas (291, 291, 36 500 EUR, Randstad) y warehouse `STOPPED` antes/después; tests `test_genie_ontology_agents.py` 15 passed. Verificado por `verifier-T-06.md` (PASA); prod/`-k prod` en T-08 |
| RF-7 | Genie Agent prod desde el mismo origen sobre `job_offers.gold` | `pytest test_genie_ontology_agents.py -q -k prod` + export/evidencia del agente | `evidence/t08-prod-agent.md` | En curso | **T-08**: `bundle deploy -t prod` rc=0 crea `genie_spaces.talent_market_lens`; agente prod verificado en solo lectura (`version=2`, 17 identificadores `job_offers.gold.*` certificados ≤ 50, 12 sample questions, 1 text instructions = `instructions.md`, 12 joins `MANY_TO_ONE`; comparación normalizada exacta con `agents/spaces/job_offers.geniespace.json`); tests `-k prod` **2 passed** (`test_genie_ontology_agents.py` 18 passed); coste 0 €; revisado en `verifier-T-08.md` (M-1 documental corregido); pendiente benchmark/vídeo T-09/T-10 y cierre T-11 |
| RF-8 | **3 Pages aprobadas** y **dominio del catálogo aprobado** declarados y aplicados; si falla la escritura REST por permisos, desviación aprobada y pasos UI en RUNBOOK | `pytest test_genie_ontology_validate.py -q -k "domains or pages"` + CLI/API lectura | `evidence/t04-ddl.md`, `evidence/t05-dev-run.md`, `evidence/t06-dev-agent.md` | En curso | Decisión de la persona 2026-12-18: **3 Pages aprobadas** versionadas en T-04 (`methodology_freshness`, `semantic_model_kpis`, `table_relationships_recipes`; inglés, sin PII ni columna interna prohibida; dominio de sistema `General`) y **dominio del catálogo aprobado** en `ontology/domains.json` (dev T-06, prod T-08). **T-06**: política de tag gobernado `job_offers_domain` creada; dominio creado por REST como `domains/job-offers` (`tag_key=job_offers_domain`, `domain_id` RFC-1034 con guiones: `ddl.domain_resource_id` + tests; la API rechaza `job_offers` con guion bajo) y verificado por `GET /api/2.0/domains`; 3 Pages verificadas por `GET` detalle (contenido exacto al JSON) y **publicadas** por REST (`PATCH state` → `PUBLISHED`; permisos confirmados; `ontology/pages/*.json` actualizado a `PUBLISHED`); `ddl --dry-run` dev rc=0 **0 changes**; **T-08**: verificado en prod por REST de solo lectura (dominio `domains/job-offers` coincidente; 3 Pages `PUBLISHED` con contenido/estado/display/sinónimos coincidentes; 0 escrituras; revisado en `verifier-T-08.md`); cierre en T-11 |
| RF-9 | Sinónimos y bilingüismo ES/EN | `pytest test_genie_ontology_validate.py -q -k synonyms` + benchmark bilingüe | `evidence/t03-metric-views.md`, `evidence/t06-dev-agent.md`, `evidence/t09-benchmark.md` | En curso | T-03: display_name, descripción y sinónimos ES/EN no vacíos en las 6 metric views, dimensiones y medidas; **T-06**: instrucciones y 6 pares de preguntas ES/EN versionados; humo bilingüe contra el agente dev: misma pregunta ES/EN (Data Engineer, España, nov-2026) → mismo SQL/misma metric view y **291** ofertas en ambos idiomas; **T-09**: benchmark completo de 16 preguntas en prod con 32 respuestas ES/EN y **16/16 en Verde en ambos idiomas (32/32)** dentro de tolerancia, mismas cifras por pregunta en ES y EN; revisado en `verifier-T-09.md`; cierre en T-11 |
| RF-10 | Benchmark 15–20 preguntas en 5 categorías, bilingüe, con filtros/joins (≥ 50 % con 2+ filtros o cruces), ejemplos obligatorios y expected/tolerancia | `pytest test_genie_ontology_benchmark.py -q` + `evidence/t09-benchmark.md` | `evidence/t09-benchmark.md` | En curso | **T-09 (ventana SQL #2):** `benchmark/questions.json` con 16 preguntas en 5 categorías, ES/EN, **11/16 (68,8 %) complejas** y 4 ejemplos RF-10 con dimensiones; `test_genie_ontology_benchmark.py` **9 passed**; ejecución prod 32/32 conforme tras 3 correcciones de instrucciones dentro de la ventana (reintento 21:52:39–21:53:13 UTC); `expected` trazables a `parity.json`/DuckDB local (`data_date 2026-12-16`); revisado en `verifier-T-09.md` (0 BLOQUEANTE/MAYOR/MENOR); cierre en T-11 |
| RF-11 | Privacidad y evidencia saneada (sin `description_clean`, PII, tokens) | `pytest test_genie_ontology_validate.py -q -k privacy` + revisión `verifier` | `evidence/t09-benchmark.md` | En curso | T-02 (validador y tests de privacidad) y evidencias saneadas de T-03..T-08; **T-09**: `questions.json`, instrucciones y `evidence/t09-benchmark.md` sin PII, sin `description_clean`, SQL/razonamiento saneado solo con agregados de `job_offers.gold.*`; escaneo del diff por `verifier-T-09.md` con 0 coincidencias; pendiente cierre en T-11 |
| RF-12 | Coste ≤ 2 €, máximo 3 ventanas SQL, warehouse `STOPPED`, registro en `docs/costs.md` | `warehouses list` antes/después + `pytest test_genie_ontology_docs.py -q -k costs` + `docs/costs.md` | `evidence/t06-dev-agent.md`, `evidence/t09-benchmark.md`, `docs/costs.md` | En curso | **T-06**: ventana SQL #1 consumida (1/3): `warehouses list` `STOPPED` antes, 4 preguntas ES/EN agrupadas (~14:42:57–14:45:25 UTC), parada explícita (`warehouses stop`) y `STOPPED` (`num_clusters=0`) confirmado; ~0,43 € estimados (factura real `[NO VERIFICADO]`), anotado en `docs/costs.md`; 0 runs de job y 0 € de deploy/REST; **T-07**: 1 run prod único 603,603 s ≈ **0,126 €** estimados (techo 0,25 € no superado; factura real `[NO VERIFICADO]`), warehouse `STOPPED` antes/después, 0 ventanas SQL (1/3), acumulado estimado **~0,98 €** de 2 € y peor caso con las 2 ventanas pendientes ~1,84 €; anotado en `docs/costs.md`; **T-09**: ventana SQL #2 consumida (2/3), `warehouses list` `STOPPED` antes (21:48:28 UTC) y tras parada explícita (`num_clusters=0`), actividad ~4 min 47 s, **~0,43 € estimados** (ventana mínima; factura real `[NO VERIFICADO]`), acumulado **~1,41 € de 2 €**, peor caso con ventana #3 ~1,84 €; anotado en `docs/costs.md`; pendientes ventana #3 (T-10) y `test_genie_ontology_docs.py -k costs` en T-11 |
| RF-13 | Vídeo en inglés 60–90 s con **pregunta natural no-KPI que relacione varias tablas**, aprobada por la persona, y contraste de valor esperado/observado | `pytest test_genie_ontology_docs.py -q -k video` + `evidence/t10-video.md` + referencia calculada | — | Pendiente | Decisión 2026-12-18: los 3 candidatos de T-01 quedan solo como prueba/humo; diseñar/aprobar pregunta no-KPI con cruce de tablas antes de T-10; grabación T-10 |
| RF-14 | Documentación (RUNBOOK, AGENTS.md aprobado, DATA_SOURCES, costs) y convergencia verde | `pytest test_genie_ontology_docs.py -q` + `cli.py convergence --check specs/016-Genie-Ontology/convergence.md --require-green` | `evidence/t08-prod-agent.md` | En curso | **T-08**: `AGENTS.md` versión breve aprobada por la persona y aplicada (3 sub-bullets: métricas canónicas, agente, frescura/uso); `docs/RUNBOOK.md` §9.12 actualizado con redeploy prod/verificación; pendiente T-11 (DATA_SOURCES, docs tests, cierre de convergencia) |

## Historial de verificaciones

| Fecha | Alcance | Verificador | Hallazgos | Resultado | Evidencia |
|---|---|---|---|---|---|
| 2026-12-17 | Apertura spec/plan/tareas (v1) | `verifier` contexto fresco | 0 BLOQUEANTE, 5 MAYOR, 6 MENOR, 6 INFO | APTA CON CAMBIOS | `verifier-spec-01.md` |
| 2026-12-17 | Apertura spec/plan/tareas (re-verificación ronda 2) | `verifier` contexto fresco | 0 BLOQUEANTE, 0 MAYOR, 4 MENOR residuales (R-1..R-4), 1 INFO (R-5) | APTA CON CAMBIOS (residuales corregidos en apertura v2) | `verifier-spec-01.md` |
| 2026-12-18 | T-01 línea base, valores de referencia y spikes | `verifier` contexto fresco | 0 BLOQUEANTE, 1 MAYOR (M-1) y 1 MENOR (m-1) en 1.ª ronda; 0 abiertos en re-verificación (1 INFO residual R-1 sin impacto) | PASA | `verifier-T-01.md` |
| 2026-12-18 | T-02 contrato JSON + YAML versionado, validador, CLI y tests | `verifier` contexto fresco | 0 BLOQUEANTE, 0 MAYOR, 5 MENOR en 1.ª ronda; 0 abiertos en re-verificación (1 INFO residual R-1 en `render --check`) | PASA | `verifier-T-02.md` |
| 2026-12-18 | T-03 6 metric views, YAML versionado y paridad finalizada | `verifier` contexto fresco | 0 BLOQUEANTE, 3 MAYOR, 4 MENOR, 4 INFO en 1.ª ronda; 0 abiertos tras correcciones y re-verificaciones (2 residuales cerrados) | PASA | `verifier-T-03.md` |
| 2026-12-18 | T-04 DDL/REST idempotente, certificación, 3 Pages y job | `verifier` contexto fresco | 0 BLOQUEANTE, 0 MAYOR, 2 MENOR en 1.ª ronda; re-verificación: m-1/m-2 corregidos y 1 MENOR residual (m-3 recuento de tests, corregido por el orquestador); 0 BLOQUEANTE/MAYOR abiertos | PASA CON CAMBIOS (menores cerrados) | `verifier-T-04.md` |
| 2026-12-18 | T-05 deploy/run dev, paridad, certificación y coste | `verifier` contexto fresco | 1.ª ronda: 0 BLOQUEANTE, 1 MAYOR (M-1 limitación metadatos L-1), 3 MENOR (m-1..m-3), 4 INFO; re-verificación: M-1/m-1/m-2/m-3 cerrados, 1 MENOR nuevo (m-4 escaping RUNBOOK) corregido y confirmado; 0 BLOQUEANTE/MAYOR/MENOR abiertos (1 INFO residual no bloqueante) | PASA (aprobación de persona pendiente por exceso techo parcial T-05 antes de T-06) | `verifier-T-05.md` |
| 2026-12-18 | T-06 agente dev, dominio/Pages y humo ventana SQL #1 | `verifier` contexto fresco | 1.ª ronda: 0 BLOQUEANTE, 0 MAYOR, 1 MENOR (`TypeError` en `check_serialized_space` con escalares no lista), 4 INFO; cierre: MENOR corregido con guardas + test (15 passed) y confirmado; 0 BLOQUEANTE/MAYOR/MENOR abiertos (INFO `-k prod` pendiente T-08) | PASA | `verifier-T-06.md` |
| 2026-12-18 | T-07 aplicación prod, paridad estricta, certificación y coste | `verifier` contexto fresco | 0 BLOQUEANTE, 0 MAYOR, 2 MENOR (trasladados a T-08: exigir `bundle deploy -t prod` rc=0 en su Comprobación y registrar la salida exacta del redespliegue; incorporados a `tasks.md` y `convergence.md`), 4 INFO (aclaración `blocking=false`, ámbito de 44 tags ajenos, actualización de convergencia, checkboxes); 170 passed offline; 0 pendientes abiertos | PASA | `verifier-T-07.md` |
| 2026-12-18 | T-08 Pages/dominio prod, Genie Agent prod, `-k prod`, `AGENTS.md` y checker | `verifier` contexto fresco | 1.ª ronda: 0 BLOQUEANTE, 1 MAYOR (M-1 contradicción documental sobre estado de `AGENTS.md`), 0 MENOR, 4 INFO; cierre: M-1 corregido en evidencia/`evidence.md`/`plan.md`, `convergence.md` actualizada, `-k prod` 2 passed y 173 offline; 0 BLOQUEANTE/MAYOR/MENOR abiertos (4 INFO residuales) | PASA | `verifier-T-08.md` |
| 2026-12-18 | T-09 benchmark bilingüe en prod, ventana SQL #2 e instrucciones | `verifier` contexto fresco | 0 BLOQUEANTE, 0 MAYOR, 0 MENOR, 4 INFO no bloqueantes; offline: 9 passed benchmark + 174 previos = 183, `validate`/`render --check`/`agents --check`/`convergence --check` rc=0, 16 preguntas (11/16 complejas), privacidad 0 coincidencias; ejecución viva/costes reales `[NO VERIFICADO]` por ser revisión offline | PASA | `verifier-T-09.md` |
