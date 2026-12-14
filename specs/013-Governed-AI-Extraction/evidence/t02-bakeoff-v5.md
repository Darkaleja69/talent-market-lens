# T-02 — Pasada nueva `prompt_v5` / Llama 3.3 70B (2026-12-14)

> Resultado de la pasada nueva aprobada explícitamente por la persona el
> 2026-12-14: `prompt_v5` (candidato, no activo) sobre las **90 ofertas `dev`**
> con `databricks-meta-llama-3-3-70b-instruct` y `max_tokens=2400`, más
> reintento de los errores y re-puntuación offline con el código corregido.
> **90/90 `ok`, 0 errores, 0 fallbacks; `passed=false` con 9 umbrales
> incumplidos.** Sin ganador congelado; `test` no ejecutado;
> `thresholds_v1.json` sin cambios; T-02 pendiente de decisión. Sin
> descripciones, títulos, empresas, evidencias literales ni PII: solo agregados
> e identificadores.

## Cabecera y ejecución

- **Fecha:** 2026-12-14 (pasada 21:59 UTC; reintento 22:05 UTC; re-puntuación
  offline 22:05 UTC).
- **Muestra:** **90** ofertas del split `dev` (las 60 de `test` no se tocaron).
  Etiquetas silver (DeepSeek V4 Pro vía OpenCode Go) locales en
  `t02-labels-dev.jsonl`; el reintento usó el subconjunto local
  `labels-retry.jsonl` (18 filas `dev` con `description_clean`), ambos fuera
  del repositorio.
- **Combinación:** `prompt_v5` (candidato, no activo; `PROMPT_VERSION` sigue en
  `v1`) × `databricks-meta-llama-3-3-70b-instruct` (`70b`), `schema_version: v1`,
  `max_tokens=2400`, perfil `vs_code`, modo real (`dry_run=false`). Sin `test`.
- **Aprobación:** pasada nueva aprobada explícitamente por la persona
  (2026-12-14) tras los ajustes `ai_usage`/`prompt_v5` (commit `88a985a`,
  `verifier-T-02-adjust.md` **APTA**); amplía el techo de T-02 de 2,5 € a
  **3,0 €** (ver `docs/costs.md`).
- **Artefactos locales (fuera del repositorio):**
  `...-local-data\t02-bakeoff-v5-70b\` (`runs\` con 90 JSON crudos
  `v5__70b__*.json`, `metrics.json`, `report.md`, `retry-metrics.json`,
  `retry-report.md`, `rescore.json`, `run.log`, `retry.log`, `rescore.log`).
  Métricas agregadas versionadas: `evidence/t02-bakeoff-v5-70b-metrics.json`
  (copia de `rescore.json`, solo agregados e IDs/umbrales).

## Comandos

Los logs (`run.log`, `retry.log`, `rescore.log`) no guardan `argv`; los
comandos se reconstruyen de los artefactos y del CLI (`run_bakeoff.py`,
`rescore_bakeoff.py`):

```powershell
# Pasada inicial (90 dev, concurrencia 4)
python specs/013-Governed-AI-Extraction/evidence/run_bakeoff.py `
  --prompt v5 --model 70b --concurrency 4 --max-tokens 2400 `
  --output-dir C:\Users\aleja\Documents\talent-market-lens-013-local-data\t02-bakeoff-v5-70b\runs `
  --report C:\Users\aleja\Documents\talent-market-lens-013-local-data\t02-bakeoff-v5-70b\report.md `
  --metrics C:\Users\aleja\Documents\talent-market-lens-013-local-data\t02-bakeoff-v5-70b\metrics.json

# Reintento de los 18 errores (concurrencia 1, mismas crudas en runs)
python specs/013-Governed-AI-Extraction/evidence/run_bakeoff.py `
  --labels C:\Users\aleja\Documents\talent-market-lens-013-local-data\t02-bakeoff-v5-70b\labels-retry.jsonl `
  --prompt v5 --model 70b --concurrency 1 --max-tokens 2400 `
  --output-dir C:\Users\aleja\Documents\talent-market-lens-013-local-data\t02-bakeoff-v5-70b\runs `
  --report C:\Users\aleja\Documents\talent-market-lens-013-local-data\t02-bakeoff-v5-70b\retry-report.md `
  --metrics C:\Users\aleja\Documents\talent-market-lens-013-local-data\t02-bakeoff-v5-70b\retry-metrics.json

# Re-puntuación offline con el código corregido (sin red ni llamadas)
python specs/013-Governed-AI-Extraction/evidence/rescore_bakeoff.py `
  --prompt v5 --model 70b `
  --runs C:\Users\aleja\Documents\talent-market-lens-013-local-data\t02-bakeoff-v5-70b\runs `
  --labels C:\Users\aleja\Documents\talent-market-lens-013-local-data\t02-labels-dev.jsonl `
  --report C:\Users\aleja\Documents\talent-market-lens-013-local-data\t02-bakeoff-v5-70b\rescore.json
```

- La re-puntuación offline leyó los 90 JSON crudos (`v5__70b__*.json`) y las 90
  etiquetas `dev`, reconstruyó las predicciones con el `usage` guardado y
  evaluó con `ai_extraction.eval.evaluate` y
  `databricks_notebooks/ai_extraction/thresholds_v1.json`: **90/90
  emparejadas, 0 ausentes, 0 ficheros con estado de error**.

## Incidencias 429 y reintento

| Tanda | Concurrencia | Llamadas | `ok` | Errores | Causa |
|---|---:|---:|---:|---:|---|
| Primera pasada | 4 | 90 | 72 | 18 | HTTP 429 `REQUEST_LIMIT_EXCEEDED` en 70B: **10 QPS** + **8 tokens de salida/minuto** |
| Reintento | 1 | 18 | 18 | 0 | — |
| **Total** | — | **108** | **90** | **0** | **90/90 `ok`, 0 errores, 0 fallbacks** |

- Los 18 errores de la primera pasada quedaron listados en `metrics.json` con
  `sample_id` y mensaje saneado; no hubo `TimeoutError` ni fallbacks.
- Reintento de los 18 con concurrencia 1: **18/18 `ok`**; las crudas buenas
  sobrescribieron los 18 ficheros de error en `runs\`. Total final: **90/90
  `ok`, 0 errores, 0 fallbacks**.
- Los informes parciales (`report.md`/`metrics.json` de la primera pasada con
  72/90 emparejadas, schema 76.7 %; `retry-report.md`/`retry-metrics.json` del
  subconjunto de 18) **no son** el resultado final; el resultado oficial es la
  re-puntuación offline de las 90 (`rescore.json`).

## Tabla completa de métricas (`v5/70b`, 90 `dev`, re-puntuación offline)

`n` = 90 muestras `dev`; `pred` = 90/90 emparejadas; valores extraídos 1240,
evidencia inválida 24, aceptados 1212; `evidence_check=substring`. `contract`
no tiene umbral en `thresholds_v1.json`.

| Métrica | Valor | Umbral provisional | ¿Cumple? |
|---|---:|---:|---|
| Schema válido | **94.44 %** (85/90) | ≥ 99 % | No |
| Evidencia válida | **98.06 %** (1216/1240) | ≥ 98 % | Sí |
| Alucinación | **1.94 %** (24/1240) | ≤ 2 % | Sí |
| Skills precisión / recall / F1 | 72.91 % / 35.73 % / **47.96 %** | F1 ≥ 80 % | No |
| Skills must precisión / recall / F1 | 62.24 % / 32.66 % / **42.84 %** | F1 ≥ 75 % | No |
| Seniority exactitud | **63.33 %** | ≥ 85 % | No |
| Years ±1 año | **84.78 %** | ≥ 80 % | Sí |
| Education exactitud | **82.22 %** | ≥ 85 % | No |
| Contract exactitud | 47.78 % | sin umbral | — |
| AI usage exactitud | **80.00 %** | ≥ 85 % | No |
| Salary mentioned exactitud | **88.89 %** | ≥ 90 % | No |
| Languages precisión / recall / F1 | 41.94 % / 47.27 % / **44.44 %** | F1 ≥ 80 % | No |
| Benefits precisión / recall / F1 | 61.39 % / 59.90 % / **60.64 %** | F1 ≥ 75 % | No |
| Cobertura (≥1 campo aceptado) | **94.44 %** | ≥ 70 % | Sí |
| Abstención | 0.00 % | — | — |
| Latencia p50 / p95 | 10015 / 16474 ms | — | — |
| Coste / 1.000 ofertas | 3.2929 € | — | — |
| **`passed`** | **`false`** | todos | **9 fallos** |

### Fallos de umbral (9)

| Métrica | Valor | Umbral | Motivo |
|---|---:|---:|---|
| `schema_valid_rate` | 0.9444 | 0.99 | expected >= 0.99 |
| `skills_f1` | 0.4796 | 0.80 | expected >= 0.8 |
| `skills_must_f1` | 0.4284 | 0.75 | expected >= 0.75 |
| `seniority_accuracy` | 0.6333 | 0.85 | expected >= 0.85 |
| `education_accuracy` | 0.8222 | 0.85 | expected >= 0.85 |
| `languages_f1` | 0.4444 | 0.80 | expected >= 0.8 |
| `benefits_f1` | 0.6064 | 0.75 | expected >= 0.75 |
| `ai_usage_accuracy` | 0.8000 | 0.85 | expected >= 0.85 |
| `salary_accuracy` | 0.8889 | 0.90 | expected >= 0.9 |

Cumplen: **evidencia** (98.06 % ≥ 98 %), **alucinación** (1.94 % ≤ 2 %),
**years ±1** (84.78 % ≥ 80 %) y **cobertura** (94.44 % ≥ 70 %). `contract` no
tiene umbral.

## Diagnóstico de los 5 schema-inválidos y errores de validación agregados

- **`finish_reason`:** `stop` **89/90** y `length` **1/90** (JSON truncado a
  `max_tokens=2400`; `usage.output_tokens=2400`).
- **Schema válido 85/90 (94.44 %); 5 schema-inválidos:**
  - **4 filas por evidencia > 120 caracteres** en el esquema (`maxLength: 120`
    de `e`): 3 filas en `benefits` (3 errores de campo; una de esas filas
    también con `ai_usage.e > 120`) y 1 fila en `languages` (5 errores de campo
    > 120 en total).
  - **1 fila por JSON truncado** (`invalid_json: Unterminated string` con
    `finish_reason=length` en 2400 tokens).
  - IDs (solo identificadores): `linkedin-4474688606` (`benefits`),
    `linkedin-4484203067` (`benefits` + `ai_usage`, 2 campos > 120),
    `linkedin-4487131048` (`benefits`), `linkedin-4488529527` (`languages`),
    `linkedin-4489695428` (JSON truncado, `length`).
- **Errores sobre las 85 filas schema-válidas** (1240 valores, 24 con evidencia
  inválida = 1.94 %; 1212 aceptados):
  - `missing_evidence`: **9**
  - `evidence_not_in_description`: **15**
  - `salary_without_amount`: **4**
  - `missing_reason`: **1**
  - Los 24 valores con evidencia inválida = 9 + 15. Los 1212 aceptados =
    1240 − 24 − 4 rutas de salario sin importe (`missing_reason` cae sobre una
    de esas mismas rutas de `salary_mentioned`).

## Comparativa con `v4/70b` re-puntuado (misma muestra de 90 `dev`)

Ambos con 90/90 emparejadas y el mismo código de validación corregido; `v4/70b`
usó `max_tokens=1200` y una pasada con concurrencia 4, `v5/70b` usó
`max_tokens=2400` y una primera pasada (concurrencia 4) más reintento de 18
(concurrencia 1). Es **una sola pasada** por combinación: las diferencias
pequeñas son ruido y no deciden el contrato.

| Métrica | `v4/70b` (re-puntuado) | `v5/70b` | Cambio |
|---|---:|---:|---:|
| Schema válido | 97.8 % | 94.44 % | −3.34 pp |
| Evidencia válida | 95.6 % | **98.06 %** | +2.46 pp |
| Alucinación | 4.4 % | **1.94 %** | −2.46 pp |
| Skills F1 | 28.0 % | **47.96 %** | +19.96 pp |
| Skills must F1 | 26.6 % | **42.84 %** | +16.24 pp |
| Seniority exactitud | 65.6 % | 63.33 % | −2.22 pp |
| Years ±1 año | 95.7 % | 84.78 % | −10.87 pp |
| Education exactitud | 83.3 % | 82.22 % | −1.11 pp |
| Contract exactitud | 50.0 % | 47.78 % | −2.22 pp |
| AI usage exactitud | 76.7 % | **80.00 %** | +3.33 pp |
| Salary exactitud | 94.4 % | 88.89 % | −5.56 pp |
| Languages F1 | 50.0 % | 44.44 % | −5.56 pp |
| Benefits F1 | 57.5 % | **60.64 %** | +3.09 pp |
| Cobertura | 97.8 % | 94.44 % | −3.34 pp |
| Abstención | 0.0 % | 0.00 % | 0 pp |
| Latencia p50 / p95 | 12711 / 61208 ms | **10015 / 16474 ms** | mejor p95 |
| Coste / 1.000 ofertas | 2.9615 € | 3.2929 € | +0.3314 € |
| Coste medido (90 `ok`) | 0.266534 € | 0.296362 € | +0.029828 € |
| Umbrales incumplidos | 10 | **9** | −1 |

- Mejoras claras de `v5`: evidencia, alucinación, skills (F1 y must), `ai_usage`
  y `benefits`, y p95 de latencia. Empeoran: schema (más filas >120 y un
  truncamiento), `years`, `salary`, `languages`, `seniority`, `education`,
  `contract` y cobertura.
- `v4/70b` cumple years, salary y cobertura (no evidencia ni alucinación);
  `v5/70b` cumple evidencia, alucinación, years y cobertura. **Ninguno cumple
  los 13 umbrales** (`passed=false` en ambos).

## Coste

| Concepto | Llamadas `ok` | Coste medido € | €/1.000 |
|---|---:|---:|---:|
| Primera pasada (concurrencia 4) | 72 | 0.234493 | 3.2568 |
| Reintento (concurrencia 1) | 18 | 0.061869 | 3.4372 |
| **Total `v5/70b`** | **90** | **0.296362** | **3.2929** |

- **Coste total de la pasada `v5/70b`: 0.296362 €**, suma de `usage` de las 90
  llamadas `ok` con precios de lista (70B 0.50/1.50 USD/M; 1.08 USD/EUR). Las
  18 llamadas con error de la primera tanda no aportan `usage` facturable
  estimado. La **factura real de Databricks queda `[NO VERIFICADO]`**.
- **Acumulado de T-02:** etiquetas silver ≈1.72 € + bake-off 0.592934 € +
  `v5/70b` 0.296362 € = **≈2.61 €**, dentro del techo de T-02 ampliado a
  **3.0 €** por la aprobación explícita de la pasada nueva (2026-12-14;
  remanente ≈0.39 €). El techo global de desarrollo (5 €) no se supera.
- Nota de transparencia: sumando los smokes históricos (0.018 € de etiquetado +
  0.007236 € de bake-off + céntimos del piloto), el total ronda **≈2.64 €**,
  aún dentro del techo de 3.0 €.

## Política y estado

- **Sin ganador congelado:** `prompt_v5` es candidato **no activo**
  (`PROMPT_VERSION` sigue `v1`, `PROMPT_PATH` sigue `prompt_v1.md`, `MODEL`
  sigue `gpt-oss-20b`) y no se congela `prompt_v1`/`schema_v1`/`model_v1`.
- **`test` no ejecutado** (las 60 ofertas `test` no se usaron para elegir).
- **`thresholds_v1.json` sin cambios** (sigue provisional).
- **T-02 sigue abierta (`[ ]`)** y pendiente de decisión de la persona:
  recalibración de umbrales y/o fusión/combinación de modelos o prompts (o
  reducir alcance/volumen, o evaluar otro candidato), siempre con aprobación
  previa y actualización de `spec.md`, `plan.md` y `tasks.md`. No se maquilla
  el umbral ni se congela nada.
- Umbrales provisionales; la calidad absoluta y los umbrales absolutos siguen
  `[NO VERIFICADO]` hasta T-12 (el spot-check humano de 12 ya está cerrado; ver
  `t02-spotcheck.md`).

## Límites

- Factura real de Databricks `[NO VERIFICADO]`: el coste es la suma de `usage`
  con precios de lista, no la facturación real por DBU.
- Etiquetas **silver** (DeepSeek V4 Pro), no gold humano: mide concordancia con
  el etiquetador.
- Una sola pasada por combinación sobre 90 `dev`; `v5` usó `max_tokens=2400`
  (no `1200`), y el reintento se hizo a concurrencia 1. La concurrencia 4 de la
  primera tanda es la configurada; no hay campo auditable de concurrencia
  efectiva en `metrics.json`/crudos, queda `[NO VERIFICADO]` (como en el
  bake-off anterior).
- La re-puntuación es offline (sin red ni llamadas nuevas) sobre las crudas
  guardadas; no se re-ejecutó el bake-off.
- Detección fiable de nombres propios: `[NO VERIFICADO]`; no se promete.
- Sin descripciones, títulos, empresas, evidencias literales ni PII en este
  documento ni en `t02-bakeoff-v5-70b-metrics.json` (solo agregados e IDs). Las
  crudas, etiquetas y logs viven fuera del repositorio y no se versionan.
