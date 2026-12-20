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

> **Actualización T-10/T-11 (2026-12-20) — cierre de la spec:** vídeo final
> `talent-market-lens-genie-demo-v5.mp4` (79 s, fuera del repo, no versionado)
> con prompts grabados y observados conformes con la referencia (Python + SQL,
> 113 ofertas; AWS, 149 ofertas; Azure 139, GCP 82; tolerancia 0); checklists
> de privacidad y grabación completas; ventana SQL #3 (~0,43 €) y 4.ª ventana
> (~0,43 €, Catalog Explorer sobre `offer_skills` tras 19 min de inactividad)
> **aprobada como Desviación aprobada por la persona el 2026-12-19** (4/3
> ventanas, acumulado de la spec **~2,27 € de 2 €**, techo superado ~0,27 €;
> factura real `[NO VERIFICADO]`; warehouse `STOPPED` `num_clusters=0`
> verificado tras el cierre). T-11: `docs/RUNBOOK.md` §9.12 (paso manual
> consolidado), `docs/DATA_SOURCES.md` §5.3, `docs/costs.md` (método corregido
> y entradas T-10/T-11), tests offline de documentación/coste/convergencia
> (`test_genie_ontology_docs.py`, 12 passed), `tasks.md` T-01..T-11 marcadas y
> matriz RF-1..RF-14 en `Verde` salvo RF-12 en `Desviación aprobada`;
> `convergence --check --require-green` rc=0; `validate`/`render --check`/
> `agents --check` rc=0; cierre documentado en `evidence/t11-close.md`;
> revisado en `verifier-T-10.md` (PASA) y `verifier-T-11-offline.md`
> (MENORES corregidos); pendiente `verifier-T-11.md` y revisión final de la
> persona.

| RF | Criterio resumido | Comando / prueba | Evidencia | Estado | Notas |
|---|---|---|---|---|---|
| RF-1 | Fuente única versionada en `genie_ontology/` | `cli.py validate --config-dir databricks_notebooks/genie_ontology` + `pytest test_genie_ontology_validate.py -q -k load` | `evidence/t02-validator.md`, `databricks_notebooks/genie_ontology/README.md` | Verde | Contrato y módulo puro `databricks_notebooks/genie_ontology/` (`metric_views/*.json` fuente única + YAML 1.1 versionado en `metric_views/yaml/` verificado byte a byte; `certification.json`, `ontology/`, `agents/`, `benchmark/`); `validate` rc=0 (0 errores/avisos), `render --check` rc=0 (6 YAML) y `agents --check` rc=0 (2 espacios); tests offline en verde; revisado en `verifier-T-02.md` y cierre T-11. |
| RF-2 | 5-8 metric views con display_name, sinónimos ES/EN, dimensiones, medidas, filtros y joins (también para filtros/cruces del benchmark) | `pytest test_genie_ontology_validate.py -q -k "metric_view or synonyms or privacy"` + `cli.py validate` | `evidence/t03-metric-views.md`, `evidence/t05-dev-run.md`, `evidence/t07-prod-run.md` | Verde | 6 metric views reales (`offer_volume`, `offer_work_mode`, `offer_salary`, `offer_skills`, `offer_ai_adoption`, `offer_monthly_trend`) con display_name, sinónimos ES/EN, dimensiones, medidas, filtros y joins; 17 KPIs obligatorios y 13 dimensiones cubiertos; referencias a tablas con `${var.catalog}` y validador de tablas gold cualificadas; aplicadas en dev (T-05) y prod (T-07, `METRIC_VIEW` `version: 1.1`, 6 objetos); L-1 mitigada con API REST 2.1 (`columns[].metadata`) y forzado determinista `--force-metric-view-metadata` (RUNBOOK §9.11); `validate` rc=0; revisado en `verifier-T-03.md`, `verifier-T-05.md` y `verifier-T-07.md`. |
| RF-3 | Paridad de cifras con el dashboard/export dentro de tolerancia | `pytest test_genie_ontology_validate.py -q -k parity` + paridad en job | `evidence/t03-metric-views.md`, `evidence/t05-dev-run.md`, `evidence/t07-prod-run.md`, `evidence/t09-benchmark.md` | Verde | Referencia `parity.json` con `data_date 2026-12-16`; T-03 medición local DuckDB; T-05 paridad viva dev informativa/no bloqueante (17 conformes, 14 desviaciones de snapshot dev, 6 omitidos, 0 errores); T-07 paridad estricta viva en prod OK (`mode=strict`, `ok=true`, 31/31 conformes, 0 desviaciones, 6 omitidos solo-export); T-09 benchmark 16/16 en Verde ES/EN (32/32) y T-10 observados del vídeo conformes con tolerancia 0; revisado en `verifier-T-03.md`, `verifier-T-05.md`, `verifier-T-07.md`, `verifier-T-09.md` y `verifier-T-10.md`. |
| RF-4 | Job `genie_ontology` idempotente, fallo seguro sin cambios parciales, sin schedule, sin SQL warehouse | `bundle validate -t dev` + doble `bundle run genie_ontology -t dev` + `cli.py ddl --dry-run --config-dir databricks_notebooks/genie_ontology --catalog job_offers_dev` (estado vivo solo lectura CLI/REST o `--live-state <json>`, sin SQL warehouse) | `evidence/t04-ddl.md`, `evidence/t05-dev-run.md`, `evidence/t07-prod-run.md`, `evidence/t08-prod-agent.md` | Verde | Diff/DDL/REST puro idempotente en `ddl.py`, job sin schedule ni SQL warehouse, fallo seguro sin cambios parciales; T-05 dev: deploy y doble run final SUCCESS (26 cambios y **0 changes**), `ddl --dry-run` dev 0 changes; T-07 prod: 1 run único SUCCESS (23 cambios: 6 metric views + 17 tags), `ddl --dry-run` prod 0 changes; T-08 `bundle deploy -t prod` rc=0 crea el espacio Genie; wrapper y lectura REST API 2.1 en uso; warehouse `STOPPED` antes/después en runs y ventanas; revisado en `verifier-T-04.md`, `verifier-T-05.md`, `verifier-T-07.md` y `verifier-T-08.md`. |
| RF-5 | Certificación `system.certification_status = certified` en gold expuestas + metric views | `pytest test_genie_ontology_ddl.py -q -k certification` + `tables get` + evidencia | `evidence/t04-ddl.md`, `evidence/t05-dev-run.md`, `evidence/t07-prod-run.md` | Verde | `certification.json` con 11 tablas/vistas gold de negocio (sin `v_ai_review_sample`) + 6 metric views; DDL solo añade o sustituye la clave propia sin tocar tags ajenos; dev (T-05) y prod (T-07) verificados con `system.certification_status = certified` en los 17 objetos (11 + 6), tags ajenos preservados (44 en prod) y `v_ai_review_sample` sin certificar; revisado en `verifier-T-04.md`, `verifier-T-05.md` y `verifier-T-07.md`; cierre T-11. |
| RF-6 | Genie Agent dev sobre `job_offers_dev.gold` + metric views (límite del producto confirmado en T-01: 50, las metric views cuentan), versionado o export | `pytest test_genie_ontology_agents.py -q` + export/evidencia + humo | `evidence/t06-dev-agent.md` | Verde | `agents/` versionado (instrucciones en inglés, 6 pares ES/EN, 12 joins con cardinalidad) y `serialized_space` v2 determinista para ambos catálogos; recurso `genie_spaces.talent_market_lens` desplegado en dev con 17 objetos certificados ≤ 50; export `get-space --include-serialized-space` verificado (17 identificadores `job_offers_dev.gold.*`; normalización API de `metric_views` e instrucciones); humo ES/EN en ventana SQL #1 (291, 291, 36 500 EUR, Randstad) con warehouse `STOPPED` antes/después; `test_genie_ontology_agents.py` en verde; revisado en `verifier-T-06.md`. |
| RF-7 | Genie Agent prod desde el mismo origen sobre `job_offers.gold` | `pytest test_genie_ontology_agents.py -q -k prod` + export/evidencia del agente | `evidence/t08-prod-agent.md` | Verde | T-08: `bundle deploy -t prod` rc=0 crea `genie_spaces.talent_market_lens`; agente prod verificado en solo lectura (`version=2`, 17 identificadores `job_offers.gold.*` certificados ≤ 50, 12 sample questions, 1 text instructions = `instructions.md`, 12 joins `MANY_TO_ONE`; comparación normalizada exacta con `agents/spaces/job_offers.geniespace.json`); tests `-k prod` 2 passed (`test_genie_ontology_agents.py` 18 passed); `AGENTS.md` aprobado y aplicado; benchmark (T-09) y vídeo (T-10) en prod; revisado en `verifier-T-08.md`. |
| RF-8 | **3 Pages aprobadas** y **dominio del catálogo aprobado** declarados y aplicados; si falla la escritura REST por permisos, desviación aprobada y pasos UI en RUNBOOK | `pytest test_genie_ontology_validate.py -q -k "domains or pages"` + CLI/API lectura | `evidence/t04-ddl.md`, `evidence/t05-dev-run.md`, `evidence/t06-dev-agent.md`, `evidence/t08-prod-agent.md` | Verde | 3 Pages aprobadas (`methodology_freshness`, `semantic_model_kpis`, `table_relationships_recipes`; inglés, sin PII ni columna interna, dominio de sistema `General`) y dominio del catálogo aprobado (`ontology/domains.json`, `tag_key=job_offers_domain`, `domains/job-offers` RFC-1034); T-06 dev: política de tag, dominio y 3 Pages `PUBLISHED` por REST; T-08 prod: verificación REST de solo lectura (dominio y 3 Pages `PUBLISHED` coincidentes, 0 escrituras); `ddl --dry-run` dev 0 changes; revisado en `verifier-T-04.md`, `verifier-T-06.md` y `verifier-T-08.md`. |
| RF-9 | Sinónimos y bilingüismo ES/EN | `pytest test_genie_ontology_validate.py -q -k synonyms` + benchmark bilingüe | `evidence/t03-metric-views.md`, `evidence/t06-dev-agent.md`, `evidence/t09-benchmark.md` | Verde | 6 metric views con display_name, descripción y sinónimos ES/EN; instrucciones y 6 pares ES/EN versionados; humo dev bilingüe (291 ofertas en ES y EN); benchmark prod 16 preguntas × 2 idiomas = 32 respuestas ES/EN, **16/16 en Verde en ambos idiomas (32/32)** dentro de tolerancia y mismas cifras; revisado en `verifier-T-03.md`, `verifier-T-06.md` y `verifier-T-09.md`. |
| RF-10 | Benchmark 15–20 preguntas en 5 categorías, bilingüe, con filtros/joins (≥ 50 % con 2+ filtros o cruces), ejemplos obligatorios y expected/tolerancia | `pytest test_genie_ontology_benchmark.py -q` + `evidence/t09-benchmark.md` | `evidence/t09-benchmark.md` | Verde | `benchmark/questions.json` 16 preguntas en 5 categorías, ES/EN, 11/16 (68,8 %) complejas con 2+ filtros/cruces y 4 ejemplos obligatorios RF-10; `test_genie_ontology_benchmark.py` 9 passed; ejecución prod 32/32 conforme tras 3 correcciones de instrucciones en la ventana SQL #2; `expected` trazables a `parity.json`/DuckDB local (`data_date 2026-12-16`); revisado en `verifier-T-09.md`. |
| RF-11 | Privacidad y evidencia saneada (sin columna interna de descripción, PII, tokens) | `pytest test_genie_ontology_validate.py -q -k privacy` + revisión `verifier` | `evidence/t09-benchmark.md`, `evidence/t10-video.md`, `evidence/t11-close.md` | Verde | Validador y tests de privacidad (T-02) y evidencias saneadas de T-03..T-10; benchmark (T-09) e instrucciones sin PII ni columna interna, SQL solo con agregados `job_offers.gold.*`; vídeo final v5 (T-10) con checklist de privacidad 6/6 y escaneo 0 coincidencias (79 s, prompts grabados, observados Python + SQL 113 / AWS 149; revisado en `verifier-T-10.md`); cierre T-11 con escaneo de privacidad de la evidencia sin coincidencias. |
| RF-12 | Coste ≤ 2 €, máximo 3 ventanas SQL, warehouse `STOPPED`, registro en `docs/costs.md` | `warehouses list` antes/después + `pytest test_genie_ontology_docs.py -q -k costs` + `docs/costs.md` | `evidence/t06-dev-agent.md`, `evidence/t09-benchmark.md`, `evidence/t10-video.md`, `evidence/t11-close.md`, `docs/costs.md` | Desviación aprobada | T-05 ~0,423 € (0 ventanas SQL); T-06 ventana #1 ~0,43 €; T-07 ~0,126 € (0 ventanas); T-09 ventana #2 ~0,43 €; T-10 ventana #3 (~0,43 €) + 4.ª ventana (~0,43 €, Catalog Explorer sobre `offer_skills` tras 19 min de inactividad) = T-10 ~0,86 €; total spec **~2,27 € de 2 €**, **4/3 ventanas**, techo superado en ~0,27 €; **Desviación aprobada por la persona (2026-12-19)**; warehouse `STOPPED` (`num_clusters=0`) consta antes/después de las ventanas #1–#3 y verificado tras el cierre (19/12/2026); la 4.ª ventana (09:26–09:27 UTC, Catalog Explorer sobre `offer_skills`) fue un despertar no planificado tras 19 min de inactividad, aprobado como **Desviación aprobada** (4/3 ventanas, ~2,27 € de 2 €, factura real `[NO VERIFICADO]`); 0 runs en T-06/T-08/T-09/T-10/T-11; cargos de Genie Agent `[NO VERIFICADO]`; `docs/costs.md` actualizado con T-10/T-11. |
| RF-13 | Vídeo en inglés 60–90 s con **pregunta natural no-KPI que relacione varias tablas**, aprobada por la persona, y contraste de valor esperado/observado | `pytest test_genie_ontology_docs.py -q -k video` + `evidence/t10-video.md` + referencia calculada | `evidence/t10-video.md`, `benchmark/parity.json`, `databricks_notebooks/tests/test_genie_ontology_docs.py` | Verde | Preguntas naturales no-KPI aprobadas con cruce de 3 tablas certificadas (`fact_offers`, `fact_offer_skills`, `dim_skill_list`); prompts grabados: «What are the most paired skills in Data Engineer offers in the United States?» (Python + SQL 113) y «For Data Engineer offers in Spain, which cloud platform is most requested?» (AWS 149; Azure 139, GCP 82), tolerancia 0; guion inglés de 180 palabras, **vídeo final v5 de 79 s** (60–90 s) con prompts literales y cierre; observados conformes a la referencia de `parity.json`; checklists de privacidad (6/6) y grabación (8/8) completas; `-k video` 8 tests passed; revisado en `verifier-T-10.md` (PASA); vídeo fuera del repo y no versionado. |
| RF-14 | Documentación (RUNBOOK, AGENTS.md aprobado, DATA_SOURCES, costs) y convergencia verde | `pytest test_genie_ontology_docs.py -q` + `cli.py convergence --check specs/016-Genie-Ontology/convergence.md --require-green` | `evidence/t11-close.md`, `docs/RUNBOOK.md`, `docs/DATA_SOURCES.md`, `docs/costs.md`, `evidence/t08-prod-agent.md` | Verde | `AGENTS.md` aprobado y aplicado (T-08); `docs/RUNBOOK.md` §9.12 con el paso manual consolidado (render/validate, bundle deploy/run dev/prod, verificación REST de solo lectura, ventanas SQL y presupuesto); `docs/DATA_SOURCES.md` §5.3 con la fuente única de la ontología; `docs/costs.md` con método corregido y entradas T-10/T-11; `databricks_notebooks/tests/test_genie_ontology_docs.py` cubre vídeo, documentación, coste (T-10/T-11 y Desviación aprobada) y convergencia (12 passed); `convergence --check --require-green` rc=0; `tasks.md` T-01..T-11 marcadas; cierre documentado en `evidence/t11-close.md`. |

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
| 2026-12-20 | T-10 pregunta del vídeo no-KPI con cruce de tablas, prompts/guion en inglés y vídeo final v5 | `verifier` contexto fresco | 0 BLOQUEANTE, 0 MAYOR, 0 MENOR abiertos, 5 INFO no bloqueantes (ranking sin catálogo en pantalla, ubicación del vídeo no verificable offline, párrafo de método de `docs/costs.md` heredado de T-05, cobertura por tokens de los tests de vídeo, higiene del worktree) | PASA | `verifier-T-10.md` |
| 2026-12-20 | T-11 documentación, coste, convergencia, cierre de la spec y vídeo v5 | `verifier` contexto fresco | 0 BLOQUEANTE, 0 MAYOR, 2 MENOR documentales (frase de `STOPPED` en RF-12 y atribución en `t11-close.md`) corregidos y confirmados en re-verificación; 0 BLOQUEANTE/MAYOR/MENOR abiertos; INFO residuales no bloqueantes (bookkeeping de historial/notas, higiene del worktree); offline: 12 passed docs, 183 passed suite genie, `convergence --require-green` rc=0 (13 Verde + RF-12 Desviación aprobada), `validate`/`render --check`/`agents --check` rc=0, privacidad 0 coincidencias; ejecución viva/factura real `[NO VERIFICADO]` por ser revisión offline | PASA | `verifier-T-11.md` |
