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

| RF | Criterio resumido | Comando / prueba | Evidencia | Estado | Notas |
|---|---|---|---|---|---|
| RF-1 | Fuente única versionada en `genie_ontology/` | `cli.py validate --config-dir databricks_notebooks/genie_ontology` + `pytest test_genie_ontology_validate.py -q -k load` | — | Pendiente | Ruta/formato definitivos en T-02 |
| RF-2 | 5–8 metric views con display_name, sinónimos ES/EN, dimensiones, medidas, filtros y joins | `pytest test_genie_ontology_validate.py -q -k "metric_view or synonyms or privacy"` + `cli.py validate` | — | Pendiente | Contenido en T-03 |
| RF-3 | Paridad de cifras con el dashboard/export dentro de tolerancia | `pytest test_genie_ontology_validate.py -q -k parity` + paridad en job | — | Pendiente | Referencias de T-01; paridad viva T-05/T-07 |
| RF-4 | Job `genie_ontology` idempotente, fallo seguro sin cambios parciales, sin schedule, sin SQL warehouse | `bundle validate -t dev` + doble `bundle run genie_ontology -t dev` + `cli.py ddl --dry-run --catalog job_offers_dev` | — | Pendiente | Dev T-05 (2.º run 0 cambios); prod T-07 (run + `ddl --dry-run` 0 cambios) |
| RF-5 | Certificación `system.certification_status = certified` en gold expuestas + metric views | `pytest test_genie_ontology_ddl.py -q -k certification` + `tables get` + evidencia | — | Pendiente | Permiso `ASSIGN` en T-01; dev T-05, prod T-07 |
| RF-6 | Genie Agent dev sobre `job_offers_dev.gold` + metric views (≤ límite del producto, asumido 50; confirmar en T-01), versionado o export | `pytest test_genie_ontology_agents.py -q` + export/evidencia + humo | — | Pendiente | Spike API en T-01; T-06 |
| RF-7 | Genie Agent prod desde el mismo origen sobre `job_offers.gold` | `pytest test_genie_ontology_agents.py -q -k prod` + export/evidencia del agente | — | Pendiente | T-08 |
| RF-8 | Dominios y Pages de UC declarados y aplicados (o desviación aprobada) | `pytest test_genie_ontology_validate.py -q -k "domains or pages"` + CLI/API lectura | — | Pendiente | Spike T-01; dev T-06, prod T-08 |
| RF-9 | Sinónimos y bilingüismo ES/EN | `pytest test_genie_ontology_validate.py -q -k synonyms` + benchmark bilingüe | — | Pendiente | T-03 y T-09 |
| RF-10 | Benchmark 15–20 preguntas en 5 categorías, bilingüe, con expected/tolerancia | `pytest test_genie_ontology_benchmark.py -q` + `evidence/t09-benchmark.md` | — | Pendiente | Ventana SQL #2 (T-09) |
| RF-11 | Privacidad y evidencia saneada (sin `description_clean`, PII, tokens) | `pytest test_genie_ontology_validate.py -q -k privacy` + revisión `verifier` | — | Pendiente | T-02 y todas las evidencias |
| RF-12 | Coste ≤ 2 €, máximo 3 ventanas SQL, warehouse `STOPPED`, registro en `docs/costs.md` | `warehouses list` antes/después + `pytest test_genie_ontology_docs.py -q -k costs` + `docs/costs.md` | — | Pendiente | Ventanas #1 T-06, #2 T-09, #3 T-10 |
| RF-13 | Vídeo en inglés 60–90 s con dato concreto del dashboard elegido por la persona y contraste de valor | `pytest test_genie_ontology_docs.py -q -k video` + `evidence/t10-video.md` + contraste con dashboard/paridad | — | Pendiente | Dato elegido tras T-01; grabación T-10 |
| RF-14 | Documentación (RUNBOOK, AGENTS.md aprobado, DATA_SOURCES, costs) y convergencia verde | `pytest test_genie_ontology_docs.py -q` + `cli.py convergence --check specs/016-Genie-Ontology/convergence.md --require-green` | — | Pendiente | T-11 |

## Historial de verificaciones

| Fecha | Alcance | Verificador | Hallazgos | Resultado | Evidencia |
|---|---|---|---|---|---|
| 2026-12-17 | Apertura spec/plan/tareas (v1) | `verifier` contexto fresco | 0 BLOQUEANTE, 5 MAYOR, 6 MENOR, 6 INFO | APTA CON CAMBIOS | `verifier-spec-01.md` |
| 2026-12-17 | Apertura spec/plan/tareas (re-verificación ronda 2) | `verifier` contexto fresco | 0 BLOQUEANTE, 0 MAYOR, 4 MENOR residuales (R-1..R-4), 1 INFO (R-5) | APTA CON CAMBIOS (residuales corregidos en apertura v2) | `verifier-spec-01.md` |
