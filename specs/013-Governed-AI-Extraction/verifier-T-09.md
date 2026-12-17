# Verificación independiente T-09 — Auditoría, métricas y revisión humana

**Fecha:** 2026-12-16. **Verificador:** subagente `verifier` en contexto fresco.
**Alcance:** T-09 (`metrics.py`, `validate.py`, `cli.py`,
`ai_extraction_build.ipynb`, `test_ai_metrics.py`, `Run_Metrics.py`,
`run_summary.ipynb`, `ai_review.ipynb`, `resources/elt.job.yml` hunk,
`evidence.md`/`tasks.md`/`convergence.md`, `evidence/t09-*`).

## Veredicto: APTA CON CAMBIOS (0 BLOQUEANTE de código)

## Comandos y resultados

| Comando | Resultado |
|---|---|
| `python -m pytest databricks_notebooks/tests/test_ai_metrics.py -q` | 14 passed en la verificación; 16 tras añadir cableado del notebook y CLI exit 1 |
| `python -m pytest databricks_notebooks/tests/test_run_metrics.py -q -k "run_summary or build_checks"` | 10 passed (+15 relevantes ejecutados por el verificador) |
| `python databricks_notebooks/ai_extraction/cli.py metrics --last` | exit 0; run `178250095234395`, degraded, 6 ofertas, 83 filas, check.ok=true, warning=true |
| `python ... cli.py metrics --last --cap-run-eur 0.05` | exit 1 (cap real del run superado), tras mejora de MENOR |
| `databricks bundle validate -t dev --profile vs_code` | `Validation OK!` |
| `python ... cli.py convergence --check specs/.../convergence.md` | exit 0, 14/14 RF |

## Criterios RF-10

| Criterio | Estado |
|---|---|
| Fila `ops.ai_extraction_runs` con columnas/versión/counts/tokens/coste/latencia/estado | CUMPLE (snapshot 25/25 columnas; escritura Delta real `[NO VERIFICADO]`, T-12) |
| Muestra determinista por hash | CUMPLE (recalculados 83 `sample_key`/`review_id`, 0 discrepancias) |
| Vista/tabla de revisión con valor/evidencia/confianza y review_status/notes | CUMPLE en código/tests; materialización Delta `[NO VERIFICADO]` (T-12) |
| Sin email/teléfono; nombres propios `[NO VERIFICADO]` | CUMPLE (0 hits en columnas revisables y Markdown; `redact_pii`; documentado) |
| Fallo/error rate visible en resumen sin bloquear negocio | CUMPLE en diseño/tests (`ai_extraction_status`, warning/degraded, `run_if ALL_DONE`); en vivo `[NO VERIFICADO]` (T-12) |
| Comandos verificables | CUMPLE (`test_ai_metrics`, `metrics --last`, `bundle validate`, `convergence --check`) |
| No romper spec 011 (`test_run_metrics`) | CUMPLE en superficie afectada (77 completos en evidencia del implementador; 25 relevantes re-ejecutados) |

## Hallazgos y resolución

- **BLOQUEANTE de higiene (no de código):** durante la verificación aparecieron
  cambios de T-10 en el working tree; el commit de T-09 debe hacer staging
  selectivo solo de sus rutas. **Resuelto en el commit al stagear solo T-09.**
- **MAYOR (T-12):** T-09 se cierra con `ops.ai_review`/vista pendientes de
  materialización real y muestra de 6 ofertas (<10–20). **Resuelto:** T-12
  amplía su "Hecho cuando" con verificación explícita de `ops.ai_review`,
  `gold.v_ai_review_sample`, muestra 10–20, `ai_extraction_status` en
  `ops.run_metrics` y regeneración/lectura real de `metrics --last`. La
  desviación del "Hecho cuando" de T-09 queda registrada en `tasks.md`.
- **MAYOR (reproducibilidad snapshot):** añadido
  `evidence/make_t09_snapshot.py` (lee `_delta_log` activo de los Parquet
  exportados con AzCopy, sin red ni SQL); regeneración probada -> 6 ofertas/83
  filas.
- **MAYOR (tamaño diff):** ~650–700 líneas funcionales > ~400 de la convención;
  desviación registrada en `tasks.md`/`evidence.md` y verificada sin
  `BLOQUEANTE`.
- **MENORES corregidos:** validación de forma del snapshot y costes no
  numéricos en CLI/check; aviso de discrepancia `sample_review_count` guardado
  vs muestra; `--cap-run-eur 0.05` devuelve exit 1; docstring de
  `Run_Metrics.build_checks` con el check opcional; tests de cableado del
  notebook y exit 1 de CLI; nota sobre `contract.schedule=full_time` inferido
  sin evidencia en la muestra; `verifier-T-09.md` materializado.
- **INFO:** falsos positivos de patrón de teléfono en hashes hex del JSON
  completo; 0 en texto revisable. Sin secretos en el diff.

## No verificado / riesgos para T-12

- Existencia y contenido reales de `ops.ai_review` y `gold.v_ai_review_sample`
  en Delta; `ai_extraction_status` en vivo en `Publish_Run_Summary`; muestra
  10–20 con el cap de producción.
- El snapshot es una foto del run T-08; en T-12 debe regenerarse o leerse la
  tabla real.
- La fila de `Publish_Run_Summary` exige ahora una fila de IA para el `run_id`;
  si la tarea IA falla antes de escribirla, el cierre queda en rojo (visible,
  las tareas de negocio ya han corrido).
