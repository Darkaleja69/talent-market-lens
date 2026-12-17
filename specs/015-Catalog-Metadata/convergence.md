# Convergencia — catálogo de metadatos versionado para Genie Code

> Matriz de convergencia de la spec 015. El **verificador independiente**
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
> `python databricks_notebooks/catalog_metadata/cli.py convergence --check specs/015-Catalog-Metadata/convergence.md`
> debe salir 0 antes del cierre; en el cierre, con `--require-green`, todas las
> filas deben estar en `Verde` o `Desviación aprobada`.
>
> Actualizado el 2026-12-17 al abrir la spec: todas las filas parten en
> `Pendiente`.

| RF | Criterio resumido | Comando / prueba | Evidencia | Estado | Notas |
|---|---|---|---|---|---|
| RF-1 | Fuente única versionada (JSON) | `cli.py validate --metadata-dir databricks_notebooks/catalog_metadata/metadata` + `pytest test_catalog_metadata_validate.py -q -k load` | `evidence/t02-validator.md`, `verifier-T-02.md`, `evidence/t04-content-gold-ops.md`, `evidence/t05-content-silver-bronze.md`, `verifier-T-05.md` | Verde | `catalog.json` + 4 esquemas versionados; validate rc=0 prod y dev |
| RF-2 | Cobertura estricta con exclusiones justificadas | `cli.py validate --metadata-dir ... --inventory .../inventory_reference.json` + `pytest test_catalog_metadata_validate.py -q -k coverage` | `evidence/t01-baseline.md`, `evidence/t04-content-gold-ops.md`, `evidence/t05-content-silver-bronze.md`, `verifier-T-05.md` | Verde | 31/497 prod y 28/458 dev; 0 exclusiones; 3 `environment_exceptions` justificadas |
| RF-3 | Contenido de cada tabla | `pytest test_catalog_metadata_validate.py -q -k table_content` | `evidence/t02-validator.md`, `evidence/t04-content-gold-ops.md`, `evidence/t05-content-silver-bronze.md`, `verifier-T-04.md`, `verifier-T-05.md` | Verde | Contenido revisado en T-04/T-05 |
| RF-4 | Contenido de cada columna (incl. IA 013) sin PII | `pytest test_catalog_metadata_validate.py -q -k "column_content or privacy"` | `evidence/t02-validator.md`, `evidence/t04-content-gold-ops.md`, `evidence/t05-content-silver-bronze.md`, `verifier-T-04.md`, `verifier-T-05.md` | Verde | Contenido revisado en T-04/T-05; privacidad en verde |
| RF-5 | Tags y gobierno | `pytest test_catalog_metadata_validate.py -q -k tags` + `tables get` | `evidence/t02-validator.md`, `evidence/t04-content-gold-ops.md`, `evidence/t05-content-silver-bronze.md`, `evidence/t06-dev-run.md`, `evidence/t07-prod-run.md`, `verifier-T-07.md` | Verde | `tables get` dev y prod verificados; gobierno de `description_clean` aplicado |
| RF-6 | Validación offline pura + tests | `pytest test_catalog_metadata_validate.py test_catalog_metadata_ddl.py -q` | T-02/T-03: `evidence/t02-validator.md`, `evidence/t03-ddl.md`, `verifier-T-02.md`, `verifier-T-03.md`; T-04/T-05: `verifier-T-04.md`, `verifier-T-05.md`; T-06: `verifier-T-06.md` | Verde | 84 tests en verde; contenido real validado en T-04/T-05; `state.py` y wrapper con 11 tests nuevos |
| RF-7 | Job idempotente sin schedule, sin warehouse | `bundle validate` + `bundle run catalog_metadata` ×2 | `evidence/t06-dev-run.md`, `evidence/t07-prod-run.md`, `verifier-T-06.md`, `verifier-T-07.md` | Verde | Dev: run 2 aplica y run 3 `0 changes`; prod: run único SUCCESS y `ddl --dry-run` 0 changes; job sin schedule y sin SQL warehouse |
| RF-8 | Seguridad ante objeto inexistente/validación fallida | `pytest test_catalog_metadata_ddl.py -q -k "missing or invalid"` | `evidence/t03-ddl.md`, `verifier-T-03.md` | Verde | RF-8 offline cubierto; DDL real en T-06/T-07 |
| RF-9 | Mismo origen en dev y prod vía `${var.catalog}` | `bundle validate` dev/prod + runs + CLI lectura | `evidence/t06-dev-run.md`, `evidence/t07-prod-run.md` | Verde | Dev y prod aplicados desde el mismo origen (`job_offers_dev` 28/458 y `job_offers` 31/497) con 3 `environment_exceptions` |
| RF-10 | Instrucciones para Genie Code sin duplicar fuente | `pytest test_catalog_metadata_docs.py -q` + diff `AGENTS.md` + prueba acotada | `evidence/t08-genie-instructions.md`, `verifier-T-08.md`, `AGENTS.md`, `databricks.yml` | Verde | Bloque aprobado y sincronizado (`sync.paths`; `workspace get-status` = `FILE`); prueba acotada en dev con cita explícita de `AGENTS.md`; allowance/privacidad `[NO VERIFICADO]` |
| RF-11 | Verificación sin coste; warehouse `STOPPED` | `warehouses list` antes/después + CLI lectura | `evidence/t01-baseline.md`, `evidence/t06-dev-run.md`, `evidence/t07-prod-run.md`, `evidence/t08-genie-instructions.md` | Verde | Warehouse `STOPPED` antes/después en dev, prod y prueba UI; verificación CLI de lectura; 0 sesiones SQL |
| RF-12 | Coste en `docs/costs.md` y paso en RUNBOOK | `pytest test_catalog_metadata_docs.py -q -k "costs or runbook"` + evidencia runs | `docs/costs.md` (T-06/T-07/T-08/T-09), `docs/RUNBOOK.md` §9.10, `evidence/t06-dev-run.md`, `evidence/t07-prod-run.md`, `evidence/t08-genie-instructions.md`, `evidence/t09-close.md`, `verifier-T-08.md`, `verifier-T-09.md` | Verde | Coste dev ~0,37 € + prod ~0,22 € (~0,60 € de 1 €) y T-08/T-09 0 € registrados; paso manual en RUNBOOK §9.10 y filtro `-k "costs or runbook"` en verde (3 tests) |
| RF-13 | Documentación sin contradicciones | `pytest test_catalog_metadata_docs.py -q` + `cli.py convergence --check specs/015-Catalog-Metadata/convergence.md --require-green` | `AGENTS.md`, `docs/RUNBOOK.md` §9.10, `docs/DATA_SOURCES.md`, `docs/costs.md`, `evidence/t08-genie-instructions.md`, `evidence/t09-close.md`, `verifier-T-08.md`, `verifier-T-09.md` | Verde | `AGENTS.md`, RUNBOOK §9.10, DATA_SOURCES y cierre T-09 sin contradicciones; `test_catalog_metadata_docs.py` 9 en verde; convergencia `--require-green` rc=0 (13/13) |

## Historial de verificaciones

| Fecha | Alcance | Verificador | Hallazgos | Resultado | Evidencia |
|---|---|---|---|---|---|
| 2026-12-17 | Apertura spec/plan/tareas (v1) | `verifier` contexto fresco | 0 BLOQUEANTE, 3 MAYOR, 5 MENOR, 5 INFO | APTA CON CAMBIOS | `verifier-spec-01.md` |
| 2026-12-17 | Apertura spec/plan/tareas (re-verificación) | `verifier` contexto fresco | 0 BLOQUEANTE, 0 MAYOR, 1 MENOR residual, 1 INFO | APTA CON CAMBIOS | `verifier-spec-01.md` |
| 2026-12-17 | T-01 línea base | `verifier` contexto fresco | 1 MAYOR, 1 MENOR en 1ª ronda; 0 abiertos en re-verificación | APTA | `verifier-T-01.md` |
| 2026-12-17 | T-02 validador y contrato JSON | `verifier` contexto fresco | 1 MAYOR, 3 MENOR en 1ª ronda; 0 abiertos en re-verificación | APTA | `verifier-T-02.md` |
| 2026-12-17 | T-03 DDL y diff idempotente | `verifier` contexto fresco | 0 BLOQUEANTE, 0 MAYOR, 1 MENOR (saneado en cierre), 4 INFO | APTA CON CAMBIOS | `verifier-T-03.md` |
| 2026-12-17 | T-04 metadata catálogo + gold + ops | `verifier` contexto fresco | 0 BLOQUEANTE, 2 MAYOR, 4 MENOR en 1ª ronda; 0 abiertos en re-verificación | APTA | `verifier-T-04.md` |
| 2026-12-17 | T-05 metadata silver + bronze | `verifier` contexto fresco | 0 BLOQUEANTE, 2 MAYOR, 7 MENOR, 3 INFO en 1ª ronda; 0 abiertos en re-verificación | APTA | `verifier-T-05.md` |
| 2026-12-17 | T-06 job y aplicación en dev | `verifier` contexto fresco | 0 BLOQUEANTE, 1 MAYOR, 2 MENOR, 3 INFO en 1ª ronda; 0 abiertos en re-verificación | APTA | `verifier-T-06.md` |
| 2026-12-17 | T-07 aplicación en prod y verificación | `verifier` contexto fresco | 0 BLOQUEANTE, 0 MAYOR, 0 MENOR, 3 INFO | APTA | `verifier-T-07.md` |
| 2026-12-17 | T-08 instrucciones para Genie Code | `verifier` contexto fresco | 0 BLOQUEANTE, 0 MAYOR, 3 MENOR en 1ª ronda corregidos; 1 MENOR diferido a T-09; 4 INFO | APTA | `verifier-T-08.md` |
| 2026-12-17 | T-09 documentación, RUNBOOK, coste y cierre | `verifier` contexto fresco | 0 BLOQUEANTE, 1 MAYOR y 7 MENOR en 1ª ronda corregidos; 0 abiertos en re-verificación; 8 INFO | APTA | `verifier-T-09.md` |
