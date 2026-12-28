# Informe del verificador independiente — T-09 (spec 017) — ronda final

- **Tarea:** T-09 — Core de retrieval híbrido, ranking, salarios y reporte (puro).
- **Spec:** `specs/017-CV-Recommender/spec.md` (RF-5, RF-6, RF-7, RF-12, RF-16; criterio de aceptación 1).
- **Fecha:** 2026-12-28.
- **Rama / worktree:** `spec/017-cv-recommender` / worktree de la spec 017.
- **Commit base:** `58f78c9` (T-08 cerrada). T-09 sin commitear: 9 ficheros nuevos de T-09 + este informe.
- **Ronda:** final (reverificación acotada tras las dos correcciones cosméticas de `implementer`: docstring de `retrieval.retrieve` y eliminación del fixture `ae_query` en `test_hybrid_weighted_sum_matches_documented_formula`; sin cambios de comportamiento).
- **Naturaleza:** verificación independiente en contexto fresco, solo lectura y comandos locales sin red. No se modificó código, configs, tests, fixtures ni docs; sin `git add`/commit/push/merge/tag; sin Spark, sin SQL, sin CLI Databricks, sin prod. El único fichero escrito dentro del repositorio es este informe (`specs/017-CV-Recommender/verifier-T-09.md`).
- **Fuentes:** informe previo `verifier-T-09.md`, `evidence/t09-retrieval.md` (actualizada), `retrieval.py` (docstring de `retrieve`), `test_cv_recommender_retrieval.py` (fixture y test), `spec.md`, `docs/constitution.md`.

## Veredicto final

**`[PASA]` (2026-12-28, ronda final)** — **0 `BLOQUEANTE`, 0 `MAYOR`, 0 `MENOR`, 0 `INFO` abiertos** en el alcance de T-09.

Las dos correcciones pendientes de la ronda anterior están aplicadas y verificadas:

- **m-09-5 (`MENOR`, documental) — cerrado:** `retrieval.py:790-791` dice ahora ``Default weights are ``model.ranking_weights`` (flat ``{"bm25","vector","version"}``; override via config ``weights``).`` Coincide con el objeto real que lee `model_tables` (`retrieval.py:333-367`, plano con `bm25`/`vector`/`version`). `rg "ranking_weights\.weights"` sobre `cv_recommender/`, el test y la evidencia: 0 coincidencias (rc=1).
- **i-09-7 (`INFO`) — cerrado:** `test_cv_recommender_retrieval.py:252` es ahora `def test_hybrid_weighted_sum_matches_documented_formula(artifact, offers):`; no queda `del ae_query` (0 coincidencias, rc=1). El fixture `ae_query` (`test_cv_recommender_retrieval.py:86-88`) sigue definido y lo usan el resto de tests. Fichero en **1 714 líneas** (antes 1 715); evidencia actualizada en `evidence/t09-retrieval.md:536,539-543` (cita `1 714`, no `1715`).

Los 5 hallazgos accionables previos (v-09-1, m-09-1..m-09-4) e i-09-2 siguen cerrados sin cambios de comportamiento: el test completo (36/36) y la regresión (259/259) pasan. Los `INFO` i-09-1/i-09-3/i-09-4/i-09-5 quedan documentados como traspasos en la evidencia; i-09-6 (`convergence.md` pendiente de actualizar por el orquestador) sigue fuera del alcance de T-09 y correctamente sin tocar.

## Comandos ejecutados y resultados literales

| Comando | Resultado |
|---|---|
| `git status --short` | rc=0; solo 10 entradas `??`: `databricks_notebooks/cv_recommender/config/rerank_v1.json`, `.../config/retrieval_v1.json`, `.../config/salary_v1.json`, `.../ranking.py`, `.../report.py`, `.../retrieval.py`, `.../salary.py`, `databricks_notebooks/tests/test_cv_recommender_retrieval.py`, `specs/017-CV-Recommender/evidence/t09-retrieval.md`, `specs/017-CV-Recommender/verifier-T-09.md`; 0 entradas `M`/`D`/`R`; nada de T-10..T-15 |
| `git diff --check` | rc=0, sin salida (sin cambios versionados ni staged) |
| `git rev-parse --short HEAD` / `git branch --show-current` | `58f78c9` / `spec/017-cv-recommender` |
| `rg -n "ranking_weights\.weights"` en `cv_recommender/`, test y evidencia | 0 coincidencias (rc=1) |
| `rg -n "del ae_query"` en el test | 0 coincidencias (rc=1); `ae_query` solo como fixture (`:86`) y usos legítimos en otros tests |
| Líneas por fichero | `retrieval.py` 948, `ranking.py` 758, `salary.py` 265, `report.py` 190, `test_cv_recommender_retrieval.py` 1714; evidencia cita `1 714` (`:536`, `:543`) y no cita `1715` |
| `python -m pytest databricks_notebooks/tests/test_cv_recommender_retrieval.py --collect-only -q` | rc=0; `36 tests collected in 0.42s` |
| `python -m pytest databricks_notebooks/tests/test_cv_recommender_retrieval.py --collect-only -q -k "hybrid or filter or ranking or salary or abstain or coverage"` | rc=0; `36 tests collected in 0.47s` (mismo recuento: 36) |
| `python -m pytest databricks_notebooks/tests/test_cv_recommender_retrieval.py -q -k "hybrid or filter or ranking or salary or abstain or coverage"` | rc=0; `36 passed in 6.19s` |
| `python -m pytest databricks_notebooks/tests/test_cv_recommender_retrieval.py -q` | rc=0; `36 passed in 5.36s` |
| Regresión 8 ficheros `test_cv_recommender_{contract,eval,extraction,features,mlflow,monitor,publish,retrieval}.py -q` | rc=0; `259 passed in 60.01s (0:01:00)` |
| `python databricks_notebooks/cv_recommender/cli.py validate --config-dir databricks_notebooks/cv_recommender` | rc=0; `Contrato válido: schema_version=1, artifact_max_bytes=2097152, meta_max_bytes=65536, ops=ops.recommender_runs; 1 fixture(s) o artefacto(s) validado(s).` |
| `python databricks_notebooks/cv_recommender/cli.py convergence --check specs/017-CV-Recommender/convergence.md` | rc=0; `Matriz de convergencia válida: 16 RF (En curso=5, Pendiente=7, Verde=4).` |
| `python databricks_notebooks/cv_recommender/cli.py eval --bank databricks_notebooks/cv_recommender/fixtures/synthetic_cvs --artifact databricks_notebooks/cv_recommender/fixtures/synthetic_cvs/artifact_fixture.json --require-thresholds` | rc=0; `Evaluación válida: model_version=v20261216-1a2b3c4d, data_date=2026-12-16, bank_version=synthetic_cvs_v1, thresholds_version=thresholds_v1; 30 consultas de recuperación (15 de banco + 15 holdout), 19 casos de abstención; umbrales cumplidos.`; `Métricas: abstention_accuracy=1.0, determinism_ok=True, mrr=1.0, ndcg_at_10=0.944933, precision_at_5=0.293333, recall_at_10=0.983333, skill_coverage=0.880952, unknown_skill_rate=0.036364` |

Nota: la consola local mostró los acentos de la salida CLI con codificación de consola (mojibake); el contenido UTF-8 y los rc=0 son los literales anteriores. Los tiempos de pytest varían entre ejecuciones (esperable).

## Estado de hallazgos

| ID | Severidad | Estado | Evidencia |
|---|---|---|---|
| v-09-1 | `MAYOR` | **Cerrado** (ronda previa; re-verificado) | `ranking.py:269-281,707`; `report.py:25,32-71`; test adversarial `test_cv_recommender_retrieval.py:1476`; incluido en 36/36 passed |
| m-09-1 | `MENOR` | **Cerrado** (ronda previa) | `report.py:108-126`; test `test_cv_recommender_retrieval.py:1527`; 36/36 passed |
| m-09-2 | `MENOR` | **Cerrado** (ronda previa) | `ranking.py:526-528,727`; test `test_cv_recommender_retrieval.py:883`; 36/36 passed |
| m-09-3 | `MENOR` | **Cerrado** (ronda previa) | sin `import socket` en el test; 36/36 passed |
| m-09-4 | `MENOR` | **Cerrado** (ronda previa) | evidencia coherente con recuentos actuales: 36/259 tests, `report.py` 190 líneas, test 1 714 líneas, informe 4 583 bytes |
| m-09-5 | `MENOR` | **Cerrado** (esta ronda) | `retrieval.py:790-791` docstring corregido a `model.ranking_weights` plano `{"bm25","vector","version"}`, alineado con `model_tables` (`retrieval.py:333-367`); 0 coincidencias de `ranking_weights.weights`; 36/36 passed |
| i-09-1, i-09-3, i-09-4, i-09-5 | `INFO` | **Cerrados como traspaso documentado** (no son defectos de T-09) | `evidence/t09-retrieval.md:549-554`; T-10/T-11/T-13 |
| i-09-2 | `INFO` | **Cerrado** (ronda previa) | `ranking.py:548-551`; test `test_cv_recommender_retrieval.py:906`; 36/36 passed |
| i-09-6 | `INFO` | **Pendiente del orquestador** (no tocado por T-09) | `convergence.md` RF-5/RF-6 sin actualizar; T-09 no debía modificarlo. Recuentos: 36 tests; filtro T-09 36 passed; filtro RF-5 31 passed/5 deselected; filtro RF-6 12 passed/24 deselected; regresión 259 passed |
| i-09-7 | `INFO` | **Cerrado** (esta ronda) | `test_cv_recommender_retrieval.py:252` sin `ae_query`; sin `del ae_query`; 36/36 passed; test 1 714 líneas |

**Confirmación explícita: 0 `BLOQUEANTE`, 0 `MAYOR`, 0 `MENOR`, 0 `INFO` abiertos** en el alcance de T-09 (i-09-6 es una acción de documentación del orquestador en `convergence.md`, fuera del alcance de T-09 y registrada como traspaso).

## Revisión de fondo (RF de T-09)

| Requisito | Resultado | Evidencia |
|---|---|---|
| **RF-5** retrieval híbrido BM25+vectores, fusión configurable (`weighted_sum`/`rrf`), filtros duros, top-N, reranking con pesos versionados y desglose válido, skills coincidentes/ausentes, evidencia trazable sin texto libre ni PII, cambio de pesos cambia resultado, abstención y determinismo | **CUMPLE** | `retrieval.py:766-948` (docstring `retrieval.py:776-800` alineado con el código), `ranking.py:489-758`, `report.py`; 36/36 tests (filtro oficial 36/36); sin cambios de comportamiento en esta ronda |
| **RF-6** salario EUR con `n`/cobertura si `n>=mínimo`, abstención sin cifras si insuficiente/sin datos, validación `validate_salary_range`, config versionada (`salary_v1.json`) | **CUMPLE** | `salary.py:39-80,197-265`; tests `test_salary_*` dentro de 36/36; CLI `eval --require-thresholds` rc=0 |
| **RF-7** evaluación offline con umbrales | **CUMPLE (regresión)** | `test_cv_recommender_eval.py` dentro de 259 passed; CLI `eval ... --require-thresholds` rc=0 con métricas `mrr=1.0, ndcg_at_10=0.944933, ...` |
| **RF-12** CLI determinista sin red | **NO APLICA AÚN (T-10); base lista** | No existe subcomando `match` ni `test_cv_recommender_cli.py`; base `report.build_report`/`report_to_json` (190 líneas) sin cambios en la ronda |
| **RF-16** presupuesto/prod/convergencia | **CUMPLE en local; remoto `[NO VERIFICADO]`** | Coste 0 € (sin red/Spark/SQL/CLI Databricks/prod); `cli.py convergence --check` rc=0 (`16 RF: En curso=5, Pendiente=7, Verde=4`) |
| Criterio de aceptación 1 (core puro offline) | **CUMPLE** | 36 tests del fichero + 259 passed en los 8 ficheros `test_cv_recommender_*.py`; alcance exacto (9 ficheros nuevos de T-09 + informe) |
| Constitución (#1 stack simple, #2 spec/código, #3 lógica/interfaz, #4 tests, #5/#6 persistencia e idioma, privacidad) | **CUMPLE** | Sin dependencias nuevas ni cambios funcionales en esta ronda; sin persistencia; sin secretos/PII; documentos de spec sin tocar |

## Confirmación de alcance y restricciones

- `git status --short`: exactamente los 9 ficheros nuevos de T-09 (`config/rerank_v1.json`, `config/retrieval_v1.json`, `config/salary_v1.json`, `ranking.py`, `report.py`, `retrieval.py`, `salary.py`, `tests/test_cv_recommender_retrieval.py`, `evidence/t09-retrieval.md`) + este informe `verifier-T-09.md`; 0 modificaciones versionadas; sin ficheros de T-10..T-15.
- `git diff --check` rc=0; HEAD `58f78c9`; rama `spec/017-cv-recommender`.
- Esta ronda solo verificó los dos cambios cosméticos (docstring en `retrieval.py:790-791` y test `test_cv_recommender_retrieval.py:252`); el comportamiento no cambió y se confirmó con 36/36 + 259/259.
- No se ejecutó `git add`, commit, push, merge ni tag; no se ejecutó red, Spark, SQL warehouse, CLI Databricks ni prod; el único fichero escrito es este informe.

## `[NO VERIFICADO]` y fuera de alcance

- `[NO VERIFICADO]` **calidad/ranking/calibración y cobertura salarial con datos reales** (solo fixture sintético y banco sintético): T-13/T-14.
- `[NO VERIFICADO]` **suite completa `databricks_notebooks/tests`**: solo se ejecutaron los 8 ficheros `test_cv_recommender_*.py` (259 passed); el resto queda fuera del alcance de la tarea.
- `[NO VERIFICADO]` **integración T-10/T-11/T-14** (CLI `match`, PDF, página pública, JS, workflow, LLM opcional, prod, run real) y rendimiento con corpus grandes.
- `[NO VERIFICADO]` **coste/factura real**: T-09 coste 0 €; 0 ventanas SQL; sin CLI Databricks.
- **Fuera de alcance:** T-10..T-15; actualización de `convergence.md` (orquestador); revisión de código ajeno al diff.

## Conclusión

**`[PASA]`** — T-09 queda verificada en su ronda final: 0 `BLOQUEANTE`, 0 `MAYOR`, 0 `MENOR`, 0 `INFO` abiertos en el alcance de T-09; todas las correcciones previas cerradas y verificadas; alcance exacto y sin cambios de comportamiento.