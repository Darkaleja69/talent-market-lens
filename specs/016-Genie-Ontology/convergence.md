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
> (3) **dominio:** sigue pendiente de explicación de beneficio y aprobación; si
> no se aprueba, desviación aprobada en `convergence.md` sin bloquear las Pages
> ni el resto.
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

| RF | Criterio resumido | Comando / prueba | Evidencia | Estado | Notas |
|---|---|---|---|---|---|
| RF-1 | Fuente única versionada en `genie_ontology/` | `cli.py validate --config-dir databricks_notebooks/genie_ontology` + `pytest test_genie_ontology_validate.py -q -k load` | — | Pendiente | Contrato fijado en T-02 (`README.md`; `metric_views/*.json` fuente única + `metric_views/yaml/*.yaml` versionado y verificado en sync; validación parcial por defecto y `--require-complete` final); contenido real en T-03+ |
| RF-2 | 5–8 metric views con display_name, sinónimos ES/EN, dimensiones, medidas, filtros y joins (también para filtros/cruces del benchmark) | `pytest test_genie_ontology_validate.py -q -k "metric_view or synonyms or privacy"` + `cli.py validate` | `evidence/t03-metric-views.md` | Pendiente | T-03: 6 metric views reales + 6 YAML versionados; 17 KPIs obligatorios y 13 dimensiones cubiertos, joins de skills (`fact_offer_skills`+`dim_skill_list`) y calendario (`dim_calendar`); `python_offer_share_pct` con denominador sensible a filtros (Python) y `skill_pair_median_salary_eur` con grano par explícito; todas las referencias a tablas usan `${var.catalog}`, render sustituye catálogo y el validador rechaza tablas gold sin cualificar tras `FROM`/`JOIN`; descripción raíz de `offer_skills` actualizada; validación rc=0 y 111 tests en verde; sin verificar en UC hasta T-05 |
| RF-3 | Paridad de cifras con el dashboard/export dentro de tolerancia | `pytest test_genie_ontology_validate.py -q -k parity` + paridad en job | `evidence/t03-metric-views.md` | Pendiente | Referencias de T-01 (`parity.json`, `data_date 2026-12-16`); T-03 finaliza `parity.json` (37 KPIs con `metric_view`/`measure`, tolerancias y 4 ejemplos RF-10: 291; 36 500 EUR; Randstad; 1 con filtro temporal estructurado) y mide en local con DuckDB (share filtrado 19/291 = 6,53 %; mediana Python 75 000 EUR; Data & AI pair 83 200 vs oferta 77 286 EUR documentado); contexto global con dimensiones de país, Salary Insights fiel export-only; ancla últimas 7/30 días global del snapshot; paridad viva T-05/T-07 `[NO VERIFICADO]` |
| RF-4 | Job `genie_ontology` idempotente, fallo seguro sin cambios parciales, sin schedule, sin SQL warehouse | `bundle validate -t dev` + doble `bundle run genie_ontology -t dev` + `cli.py ddl --dry-run --catalog job_offers_dev` | — | Pendiente | Dev T-05 (2.º run 0 cambios); prod T-07 (run + `ddl --dry-run` 0 cambios); metric views y certificación por SQL en clúster, dominios/Pages por REST |
| RF-5 | Certificación `system.certification_status = certified` en gold expuestas + metric views | `pytest test_genie_ontology_ddl.py -q -k certification` + `tables get` + evidencia | — | Pendiente | T-01: política existe; permiso `ASSIGN` `[NO VERIFICADO]` (pendiente persona); validador 015 compatible sin cambios; dev T-05, prod T-07 |
| RF-6 | Genie Agent dev sobre `job_offers_dev.gold` + metric views (límite del producto confirmado en T-01: 50, las metric views cuentan), versionado o export | `pytest test_genie_ontology_agents.py -q` + export/evidencia + humo | — | Pendiente | T-01: soporte CLI/bundle (`genie_spaces` + `.geniespace.json`, `serialized_space` v2 con `metric_views`) y límite 50 confirmado (metric views cuentan); T-06 |
| RF-7 | Genie Agent prod desde el mismo origen sobre `job_offers.gold` | `pytest test_genie_ontology_agents.py -q -k prod` + export/evidencia del agente | — | Pendiente | T-08; mismo mecanismo `genie_spaces`/serialized_space v2 |
| RF-8 | **3 Pages aprobadas** declaradas y aplicadas; dominio solo si la persona aprueba su diseño tras explicarle el beneficio (si no, desviación aprobada) | `pytest test_genie_ontology_validate.py -q -k "domains or pages"` + CLI/API lectura | — | Pendiente | Decisión 2026-12-18: **3 Pages aprobadas** (contenido en `ontology/pages/*.json` antes de T-06; aplicar REST en dev T-06/prod T-08; no sustituyen joins técnicos de metric views/agente); dominio account-level pendiente de aprobación; T-01: REST disponible, sin objetos propios; escritura `[NO VERIFICADO]` hasta T-06 |
| RF-9 | Sinónimos y bilingüismo ES/EN | `pytest test_genie_ontology_validate.py -q -k synonyms` + benchmark bilingüe | `evidence/t03-metric-views.md` | Pendiente | T-03: display_name, descripción y sinónimos ES/EN no vacíos en las 6 metric views, dimensiones y medidas; benchmark bilingüe T-09 |
| RF-10 | Benchmark 15–20 preguntas en 5 categorías, bilingüe, con filtros/joins (≥ 50 % con 2+ filtros o cruces), ejemplos obligatorios y expected/tolerancia | `pytest test_genie_ontology_benchmark.py -q` + `evidence/t09-benchmark.md` | — | Pendiente | Ventana SQL #2 (T-09); ajuste de la persona 2026-12-18 |
| RF-11 | Privacidad y evidencia saneada (sin `description_clean`, PII, tokens) | `pytest test_genie_ontology_validate.py -q -k privacy` + revisión `verifier` | — | Pendiente | T-02 y todas las evidencias |
| RF-12 | Coste ≤ 2 €, máximo 3 ventanas SQL, warehouse `STOPPED`, registro en `docs/costs.md` | `warehouses list` antes/después + `pytest test_genie_ontology_docs.py -q -k costs` + `docs/costs.md` | — | Pendiente | Ventanas #1 T-06, #2 T-09, #3 T-10 |
| RF-13 | Vídeo en inglés 60–90 s con **pregunta natural no-KPI que relacione varias tablas**, aprobada por la persona, y contraste de valor esperado/observado | `pytest test_genie_ontology_docs.py -q -k video` + `evidence/t10-video.md` + referencia calculada | — | Pendiente | Decisión 2026-12-18: los 3 candidatos de T-01 quedan solo como prueba/humo; diseñar/aprobar pregunta no-KPI con cruce de tablas antes de T-10; grabación T-10 |
| RF-14 | Documentación (RUNBOOK, AGENTS.md aprobado, DATA_SOURCES, costs) y convergencia verde | `pytest test_genie_ontology_docs.py -q` + `cli.py convergence --check specs/016-Genie-Ontology/convergence.md --require-green` | — | Pendiente | T-11 |

## Historial de verificaciones

| Fecha | Alcance | Verificador | Hallazgos | Resultado | Evidencia |
|---|---|---|---|---|---|
| 2026-12-17 | Apertura spec/plan/tareas (v1) | `verifier` contexto fresco | 0 BLOQUEANTE, 5 MAYOR, 6 MENOR, 6 INFO | APTA CON CAMBIOS | `verifier-spec-01.md` |
| 2026-12-17 | Apertura spec/plan/tareas (re-verificación ronda 2) | `verifier` contexto fresco | 0 BLOQUEANTE, 0 MAYOR, 4 MENOR residuales (R-1..R-4), 1 INFO (R-5) | APTA CON CAMBIOS (residuales corregidos en apertura v2) | `verifier-spec-01.md` |
| 2026-12-18 | T-01 línea base, valores de referencia y spikes | `verifier` contexto fresco | 0 BLOQUEANTE, 1 MAYOR (M-1) y 1 MENOR (m-1) en 1.ª ronda; 0 abiertos en re-verificación (1 INFO residual R-1 sin impacto) | PASA | `verifier-T-01.md` |
| 2026-12-18 | T-02 contrato JSON + YAML versionado, validador, CLI y tests | `verifier` contexto fresco | 0 BLOQUEANTE, 0 MAYOR, 5 MENOR en 1.ª ronda; 0 abiertos en re-verificación (1 INFO residual R-1 en `render --check`) | PASA | `verifier-T-02.md` |
| 2026-12-18 | T-03 6 metric views, YAML versionado y paridad finalizada | `verifier` contexto fresco | 0 BLOQUEANTE, 3 MAYOR, 4 MENOR, 4 INFO en 1.ª ronda; 0 abiertos tras correcciones y re-verificaciones (2 residuales cerrados) | PASA | `verifier-T-03.md` |
