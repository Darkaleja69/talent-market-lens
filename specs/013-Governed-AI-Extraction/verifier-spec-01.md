# Verificación de la spec 013 — ronda 1

> Verificador independiente en contexto fresco. Fecha: 2026-12-13. No modificó
> ficheros ni usó red. Veredicto: **NO APTA** (6 BLOQUEANTE, 11 MAYOR, 7 MENOR).
> Esta ronda revisó la versión 1 de `spec.md`, `plan.md` y `tasks.md`.

## Bloqueantes y resolución aplicada

| ID | Hallazgo | Resolución |
|---|---|---|
| B-01 | `description_clean` sí está en el export de Power BI; el que lo excluye es el export web. T-07 pedía lo contrario y habría roto un test existente. | Corregido en spec, plan y tareas: el export PBI conserva las 31 columnas, incluida `description_clean`; el web sigue excluyéndolo. |
| B-02 | La clave de caché no incluía `job_id`, pero el `MERGE` sí; la misma descripción en dos ofertas se pagaba dos veces. | Separadas `silver.ai_description_extraction` (hash+versión) y `silver.ai_offer_extraction` (mapa oferta→hash). Test de una llamada para dos ofertas. |
| B-03 | Varios escalares del contrato (`education.field`, `contract.*`, `ai_usage.type`, detalle de salario) no llegaban a gold; `ai_confidence` no tenía regla. | Añadidas las 19 columnas escalares a `fact_offers`; `ai_confidence` = mínimo de confianzas aceptadas; test de cobertura campo→columna. |
| B-04 | La reconciliación no cuadraba con el hard stop porque faltaba `queued`. | Ecuaciones `descripciones_pendientes = ok + error + omitidas + en_cola` y `ofertas_pendientes = mapeadas + en_cola`; test con cola. |
| B-05 | Un test de Parquet no valida Power BI; `AGENTS.md` exige refresh completo y warehouse `STOPPED`. | RF-9/T-07/T-12 exigen refresh real; si no se puede ejecutar sin la persona, queda `[NO VERIFICADO]`. |
| B-06 | `eval` solo comprobaba 3 umbrales y `cost` un único techo. | `thresholds_v1.json` con todas las métricas; `eval` falla si cualquiera incumple; `cost` con `--cap-run-eur`, `--cap-month-eur` y `--month-to-date-eur`. |

## Mayores y resolución aplicada

| ID | Hallazgo | Resolución |
|---|---|---|
| M-01 | Azure OpenAI no estaba aprobado. | Eliminado del plan; solo OpenCode Go como fallback aprobado. |
| M-02 | Job aparte sin aprobación. | La tarea se queda en el job semanal; separarla exige aprobación explícita. |
| M-03 | Reducir campos sin aprobación. | Orden de escalado: GPT-OSS-20B → Llama 3.3 70B → OpenCode Go con aprobación; reducir campos exige aprobación. |
| M-04 | Tablas puente en el modelo de Power BI más allá de columnas. | Las 4 puentes se quedan en gold y no se exportan en esta spec; el export solo añade 19 escalares. |
| M-05 | Evidencia canónica en inglés vs texto en español. | Mapa de alias ES/EN y validación de subcadena + enum, sin exigir el texto canónico; tests ES/EN. |
| M-06 | Detección fiable de nombres propios sin método. | Solo se promete rechazar email/teléfono; los nombres quedan `[NO VERIFICADO]`. |
| M-07 | Cifras del corpus sin comando/evidencia. | Añadido `evidence/t01-corpus.md` con script y salida; T-01 lo exige. |
| M-08 | T-01 “sin gastar” pero con llamada real. | T-01 pasa a coste ≤0,05 €, sin clúster ni SQL; la llamada es al serving endpoint. |
| M-09 | Comprobaciones genéricas sin comando. | Añadidos `cli.py metrics --last`, `cli.py convergence --check`, `test_ai_docs.py` y tests concretos. |
| M-10 | `ai_confidence` sin regla. | Regla del mínimo; test en T-03/T-06. |
| M-11 | Tests Spark opcionales dejaban RF-4 sin verificar. | Tests puros de clave/reconciliación + test Spark opcional con `[NO VERIFICADO]` explícito. |

## Menores y resolución aplicada

| ID | Hallazgo | Resolución |
|---|---|---|
| N-01 | Nombres de evidencia desalineados. | Normalizados: `t03-contract.md`, `t04-runner.md`, `t10-cost.md`, `t01-corpus.md`. |
| N-02 | Dos presupuestos distintos. | Unificado: T-01 ~0,01 €, T-02 1–2 €, T-04 0,05 €, T-08 0,30 €, SQL opcional 0,43 €, total ≤3 €. |
| N-03 | `AGENTS.md`/`RUNBOOK` hablan de 6 Parquet/31 columnas. | T-13 actualiza a 6 Parquet/50 columnas; las puentes no se exportan. |
| N-04 | Ruta de la nota y roadmap sin fijar. | Fijados `docs/ai/governance.md`, `docs/databricks-de/roadmap.md` y `docs/es/ROADMAP.md`. |
| N-05 | Push “con frecuencia” vs “solo con petición”. | La propuesta de `AGENTS.md` fija push/merge/tag solo con petición explícita. |
| N-06 | Llama 3.1 8B sin escenario y muestra “aleatoria”. | Añadido escenario de coste; la muestra es determinista por hash. |
| N-07 | `responsibilities` como pre-etiqueta aunque está fuera de alcance. | Se mantiene solo como contexto; no se extrae ni se persiste. |

## Estado

Corregido en la versión 2 de `spec.md`, `plan.md` y `tasks.md`. Pendiente la
ronda 2 de verificación independiente sobre esta versión. No se inicia la
implementación de T-02/T-03 hasta que la ronda 2 no tenga `BLOQUEANTE`.
