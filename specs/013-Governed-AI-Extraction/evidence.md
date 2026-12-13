# Evidencia — extracción gobernada con IA sobre `description_clean`

> Registro único de comprobaciones de la spec 013. Una fila por comprobación:
> fecha, tarea, comando o prueba, resultado, identificador y coste. Sin tokens,
> SAS, API keys, secretos ni datos personales. Los ficheros grandes o capturas
> viven en `evidence/` y se enlazan desde aquí.

## Registro

| Fecha | Tarea | Comprobación | Resultado | ID | Coste |
|---|---|---|---|---|---|
| 2026-12-13 | — | Spec, plan y tareas creados en la rama `spec/013-governed-ai-extraction` | Abierta | — | 0 € |
| 2026-12-13 | — | Verificación independiente de la spec (ronda 1) | NO APTA: 6 bloqueantes | `verifier-spec-01.md` | 0 € |
| 2026-12-13 | — | Corrección de bloqueantes: export, caché, escalares, cola, refresh, comandos | Corregida | spec/plan/tasks v2 | 0 € |
| 2026-12-13 | T-01 | Endpoints, modelos, tokens y coste medidos con el perfil `vs_code` | OK | smoke GPT-OSS-20B/120B, Llama 8B/70B | ~0,01 € |
| 2026-12-13 | T-02 | Muestra de 150 ofertas (120 LinkedIn + 30 Multi-site), 90/60 | OK | manifiesto `t02-goldset.jsonl` | 0 € |
| 2026-12-13 | T-02 | Guía de etiquetado, cuaderno local y plan de bake-off | OK | `t02-labeling-guide.md`, `t02-bakeoff-plan.md` | 0 € |
| 2026-12-13 | — | Verificación independiente de la spec (ronda 2) | APTA CON CAMBIOS: 8 mayores | `verifier-spec-02.md` | 0 € |
| 2026-12-13 | T-03 | Contrato, normalización, evidencia, PII, coste, eval y CLI | 89 tests; `contract --check` 0 | `t03-contract.md`, `t03-security.md` | 0 € |
| 2026-12-13 | T-03 | Verificación independiente ronda 1 | NO APTA: 1 bloqueante (PII en currency) | verifier T-03 | 0 € |
| 2026-12-13 | T-03 | Corrección y verificación ronda 2 | APTA CON CAMBIOS: 0 bloqueantes; residuales R-01/R-02/R-04 | verifier T-03 | 0 € |
| 2026-12-13 | T-02 | Piloto de 3 ofertas con GPT-OSS-20B structured | v1+reparación: schema 1.0, evidencia 0.957, alucinación 0.043, skills F1 0.754 | `t02-pilot.md` | céntimos |
| 2026-12-13 | T-02 | Verificación independiente del piloto | APTA CON CAMBIOS: 0 bloqueantes; PII/coverage cerrados; 113 tests entonces (132 con T-02a) | `t02-metrics.json` | 0 € |
| 2026-12-13 | T-02a | Smoke silver de 3 ofertas `dev` con DeepSeek V4 Pro (OpenCode Go, `variant=high`) | 3/3 `ok`; intentos 1/1/2; 68 evidencias ≤120 y subcadenas; 0 PII | `t02-silver-labels.md`, `t02-silver-manifest.jsonl` | 0,019410 USD ≈ 0,018 € |
| 2026-12-13 | T-02a | Tests de IA | 132 passed (19 nuevos de etiquetado); `contract --check` 0 | `test_ai_labeling.py` | 0 € |
| 2026-12-13 | T-02a | Suite completa `databricks_notebooks/tests` | 456 passed, 5 skipped, 56m 38s (implementador); el verifier la cortó a 20 min → independiente `[NO VERIFICADO]` | `pytest databricks_notebooks/tests -q` | 0 € |
| 2026-12-13 | T-02a | Verificación independiente | APTA CON CAMBIOS: 0 bloqueantes; H-01–H-04 mayores y H-05–H-18 menores/info | `verifier-T-02a.md` | 0 € |

## T-01 — Factibilidad, corpus y línea base

- Endpoints `databricks-gpt-oss-20b`, `gpt-oss-120b`, `llama-3.1-8b`,
  `llama-3.3-70b` en `READY`; no hay DeepSeek V4.1 Flash.
- GPT-OSS-20B con JSON Schema estricto y `reasoning_effort=low`: 1.707 tokens
  de entrada + 688 de salida; sin schema inventa claves. Llama 3.3 70B es la
  referencia de calidad (~8,82 €/mes a 1.000/sem); Llama 3.1 8B no es fiable.
- Con el contrato completo, 1 €/mes cubre ~700–850 nuevas/semana; el resto
  queda en cola. Detalle en `evidence/t01-feasibility.md` y
  `evidence/t01-corpus.md`.
- Cerrada con `[NO VERIFICADO]` en la ejecución real de `ai_query`, el volumen
  de las 4 fuentes y Power BI; se cierran en T-04/T-08/T-07/T-12.

## T-02 — Gold set y bake-off

- Muestra: 150 ofertas (120 LinkedIn + 30 Multi-site), 90 `dev` / 60 `test`,
  111 EN / 39 ES; manifiesto en `evidence/t02-goldset.md` y
  `evidence/t02-goldset.jsonl` (sin textos ni PII).
- Guía de etiquetado: `evidence/t02-labeling-guide.md`.
- Cuaderno local de etiquetas: `make_labeling_worksheet.py` genera 150 filas con
  texto y pre-etiquetas; el fichero con descripciones vive fuera del repo.
- Plan del bake-off: `evidence/t02-bakeoff-plan.md` (2 prompts × 2 modelos,
  piloto de 3 y bake-off de 90, coste estimado ≈0,4 €).
- Piloto de 3 ofertas: `evidence/t02-pilot.md` y `t02-metrics.json`. v2/v3 se
  descartan; **v4 (v1 + anexo mínimo) sigue candidato** y v1 + reparación es la
  referencia (schema 1.0, evidencia 0.957, alucinación 0.043, skills F1 0.754).
- **T-02a silver:** 3 ofertas `dev` etiquetadas con DeepSeek V4 Pro vía OpenCode
  Go (`variant=high`, `labeler="model:deepseek-v4-pro"`, `draft=true`); 3/3 `ok`,
  68 evidencias válidas y sin PII de contacto. Coste 0,019410 USD ≈0,018 €.
  Manifiesto sin textos en `evidence/t02-silver-manifest.jsonl`; detalle y
  proyección (~0,8–0,9 € para 150; aprobado ~0,5 €) en
  `evidence/t02-silver-labels.md`.
- `databricks_notebooks/ai_extraction/thresholds_v1.json`, las 150 etiquetas
  silver, el spot-check humano de 12 y el bake-off completo siguen pendientes;
  T-02 no está cerrada.

## T-03 — Contrato y validación

- Paquete `databricks_notebooks/ai_extraction/`: `schema_v1.json`, `prompt_v1.md`,
  `thresholds_v1.json`, `contract.py`, `prompt.py`, `normalize.py`,
  `validate.py`, `cost.py`, `eval.py`, `governance.py` y `cli.py`.
- **89 tests puros** en el commit de T-03; **132 tests de IA** con los tests de
  T-02/T-02a (2026-12-13). `contract --check` y `convergence --check` salen 0.
- PII escaneada sobre la extracción cruda antes de normalizar; `currency` ISO
  4217; `r` en los seis bloques; `description_clean` aceptado por `validate`;
  endpoints Llama mapeados; `eval` no da evidencia/alucinación verdes sin
  descripción; JSON duplicado/`NaN`/`Infinity` rechazados.
- T-02 añade a `validate.py` la reparación de evidencia (longitud/paráfrasis):
  ventana exacta ≤120 que contiene el valor, solo desde `description_clean`,
  re-escaneada para PII; si el valor no está, se rechaza. `eval` mide evidencia
  a nivel de valor y `coverage` cuenta solo valores aceptados.
- Ver `evidence/t03-contract.md` y `evidence/t03-security.md`. Residuales
  R-01/R-02/R-04 cerrados; R-05 (tamaño) es informativo. Verificación final:
  **APTA** sin bloqueantes (`verifier-T-03.md`).

## T-04 — Runner fail-soft

- Pendiente. Ver `evidence/t04-runner.md`.

## T-05 — Caché de contenido y mapa de ofertas

- Pendiente. Ver `evidence/t05-idempotency.txt`.

## T-06 — Gold

- Pendiente. Ver `evidence/t06-gold.md`.

## T-07 — Export

- Pendiente. Ver `evidence/t07-export.md`. Incluye refresh real de Power BI o
  `[NO VERIFICADO]` si no se puede ejecutar sin la persona.

## T-08 — Job y run de dev

- Pendiente. Ver `evidence/t08-dev-run.txt`.

## T-09 — Observabilidad y revisión

- Pendiente. Ver `evidence/t09-metrics.txt` y `t09-review-sample.md`.

## T-10 — Seguridad y coste

- Pendiente. Ver `evidence/t03-security.md` y `t10-cost.md`.

## T-11 — Protocolo y convergencia

- Pendiente. Ver `convergence.md`, `verifier-T-XX.md` y
  `verifier-spec-01.md` (ronda 1 de la spec).

## T-12 — Comprobación real

- Pendiente. Ver `evidence/t12-prod-run.txt`; incluye refresh de Power BI y
  warehouse `STOPPED`.

## T-13 — Documentación

- Pendiente. Ver `evidence/t13-docs.md`.

## Coste acumulado

| Fase | Esperado | Consumido |
|---|---:|---:|
| T-01 | ≤ 0,05 € | ~0,01 € |
| T-02 | 1–2 € | 0,018 € (smoke silver; bake-off pendiente) |
| T-03–T-05 | ≤ 0,05 € | 0 € |
| T-06–T-08 | ~0,30 € | 0 € |
| T-09–T-11 | 0 € | 0 € |
| T-12 | run ordinario + tokens + refresh | 0 € |
| **Total desarrollo** | **≤ 3 €** | **~0,028 €** |
