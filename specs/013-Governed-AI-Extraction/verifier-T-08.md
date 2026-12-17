# Verificación independiente T-08 — Tarea en el job y run de dev

**Fecha:** 2026-12-16. **Verificador:** subagente `verifier` en contexto fresco.
**Alcance:** T-08 (`runner.py` SparkAiQueryModel, `test_ai_runner.py`,
`ai_extraction_build.ipynb`, `resources/elt.job.yml`, `evidence/t08-dev-run.txt`,
`evidence.md`, `tasks.md`, `docs/costs.md`). Se ignoraron los cambios
pendientes de T-09.

## Veredicto: APTA CON CAMBIOS (0 BLOQUEANTE)

## Comandos ejecutados

| Comando | Resultado |
|---|---|
| `python -m pytest databricks_notebooks/tests/test_ai_runner.py databricks_notebooks/tests/test_ai_idempotency.py databricks_notebooks/tests/test_ai_storage.py -q` | `46 passed` (47 tras añadir el test de contrato del YAML) |
| `python databricks_notebooks/ai_extraction/cli.py contract --check` | rc 0; prompt v6, schema v1, llama-3.3-70b, max_tokens 5000, `errors: []` |
| `databricks bundle validate -t dev --profile vs_code` | `Validation OK!` |
| comprobación local de hashes/costes | `version_id=fc9f1338c5387b36`; `unit_cost_eur(95385, 13364)=0.0627208333 €`; `cost.estimate` 14 descripciones con cap 0.05 y 73 con 0.25 |

## Criterios

| Criterio T-08 / RF-11 | Estado |
|---|---|
| Tarea `AI_Description_Extraction` en el bundle, 4 silvers, timeout 600 s, params | CUMPLE |
| Gold con `run_if: ALL_DONE` | CUMPLE (documentado que también tolera fallo de silver; pendiente confirmar en revisión/T-12) |
| Cliente `ai_query` sin HTTP desde el driver | CUMPLE |
| Tests del cambio | CUMPLE |
| Run <= 25 min, 10/10 tareas SUCCESS | CUMPLE (evidencia de runs reales) |
| Gold/exports siguen si la IA falla | CUMPLE para fallo por fila (`degraded` real run 1); el caso tarea `FAILED` se cubre con el test de contrato del YAML añadido |
| Sin duplicar filas | CUMPLE (2 filas de runs, 15 descripciones actuales, 8745 mapas) |
| Verificación sin warehouse y `STOPPED` | Evidencia interna coherente; no re-ejecutado por el verificador `[NO VERIFICADO]` |
| Coste registrado y coherencia | CUMPLE tras corregir `evidence.md`, `plan.md`, `tasks.md` y `docs/costs.md` |

## Hallazgos

- **M-1 (MAYOR, corregido):** faltaba test del grafo; añadido
  `test_job_definition_wires_ai_task_and_gold_tolerates_its_failure` y
  documentado que `ALL_DONE` también continúa gold si falla una silver.
- **M-2 (MAYOR, aceptado para T-08; obligatorio en T-10):** hard stop sin
  reserva de reintentos, comprobación por lote de 50 y `month_to_date_eur` no
  cableado; el exceso 0,05->0,0627 € vino de 30 llamadas para 14 descripciones
  por reintentos de validación (tokens reales por llamada menores que la
  estimación). Documentado en `docs/costs.md` y `t08-dev-run.txt`.
- **M-3 (MAYOR, corregido):** inconsistencias documentales de cap (default 0.25
  vs override 0.05) y del coste acumulado (`evidence.md`, `plan.md`,
  `tasks.md` actualizados a ~0,75 € T-08 / ~3,62 € total).
- **M-4 (MAYOR, documentado):** el run 2 se verificó con AzCopy/pyarrow/`tables
  get`; el verificador no re-ejecutó red ni Delta.
- **MENORES corregidos:** tokens/coste son estimados por longitud (no `usage`);
  docstrings de `runner.py` actualizados (cliente de producción y timeout_s);
  invocación `run-now` y duraciones por tarea del run 1 añadidas a la
  evidencia; resto de menores (timeout por llamada, retryabilidad de errores
  de `ai_query`, comparativa de `max_workers`) trasladados a T-10/T-12.

## Riesgos para T-10/T-12

- Hard stop real con reserva de reintentos, comprobación intra-lote y
  `month_to_date_eur`; estimación de coste/tiempo con 73 descripciones y
  timeout de 600 s.
- Tokens/coste estimados por longitud; la factura real queda `[NO VERIFICADO]`.
- Verificación real en Delta/ADLS y refresh Power BI en T-12.
