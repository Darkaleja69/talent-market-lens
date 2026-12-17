# T-02 — Retry `dev` a 4000 tokens y re-puntuación offline final (`rescore-frozen`, 2026-12-15)

> Resultado del retry de la fila truncada `dev` (`linkedin-4489695428`) con
> `max_tokens=4000` y concurrencia 1, y de la re-puntuación offline final de las
> 90 ofertas `dev` con el contrato congelado `prompt_v5` / `schema_v1` /
> `llama-3.3-70b` y los umbrales aprobados el 2026-12-15. **El truncamiento
> persiste** (`finish_reason=length` con 4000 tokens de salida, JSON inválido);
> la re-puntuación de las 90 `dev` da **`passed=true`**, pero la fila truncada
> **no se recuperó**. Este `passed=true` de `dev` **no implica que `test` pase**:
> la pasada única `test` se ejecutó el mismo 2026-12-15 y dio `passed=false` con
> 3 fallos (`evidence/t02-test.md`). Sin descripciones, títulos, empresas,
> evidencias literales ni PII: solo agregados e identificadores.

## Cabecera y ejecución

- **Fecha:** 2026-12-15 (retry con `generated_at=2026-12-15T08:51:30+00:00`;
  re-puntuación offline final posterior).
- **Retry:** 1 oferta `dev` (`linkedin-4489695428`), `prompt_v5` × `llama-3.3-70b`,
  `max_tokens=4000`, concurrencia 1, perfil `vs_code`, modo real. El retry
  sobrescribió la cruda anterior de esa fila en `runs\`; `runs\` queda con
  **90 ficheros** `v5__70b__*.json`.
- **Contrato congelado:** `prompt_v5`, `schema_v1`,
  `databricks-meta-llama-3-3-70b-instruct` (`llama-3.3-70b`), `max_tokens=4000`;
  sin cambios de umbral, prompt, esquema, modelo ni código.
- **Aprobación:** decisión explícita de la persona (2026-12-15) que congeló el
  contrato con `MAX_TOKENS=4000` y aprobó la reparación de evidencia >120 y los
  umbrales provisionales (`schema_valid_rate` ≥ 0,95).
- **Artefactos locales (fuera del repositorio):**
  `...-local-data\t02-bakeoff-v5-70b\` (`runs\` con 90 JSON crudos,
  `labels-retry-truncated.jsonl`, `retry-truncated-report.md`,
  `retry-truncated-metrics.json`, `retry-truncated.log`, `rescore-frozen.json`,
  `rescore-frozen.log`). Copia versionada saneada de la re-puntuación:
  `evidence/t02-bakeoff-v5-70b-frozen-metrics.json`.

## Comandos

Los logs no guardan `argv`; los comandos se reconstruyen de los artefactos y
del CLI (`run_bakeoff.py`, `rescore_bakeoff.py`). `<local-data>` representa la
carpeta local fuera del repositorio:

```powershell
# Retry de la fila truncada dev a 4000 tokens (concurrencia 1)
python specs/013-Governed-AI-Extraction/evidence/run_bakeoff.py `
  --labels <local-data>\t02-bakeoff-v5-70b\labels-retry-truncated.jsonl `
  --split dev --prompt v5 --model 70b `
  --max-tokens 4000 --concurrency 1 `
  --output-dir <local-data>\t02-bakeoff-v5-70b\runs `
  --report <local-data>\t02-bakeoff-v5-70b\retry-truncated-report.md `
  --metrics <local-data>\t02-bakeoff-v5-70b\retry-truncated-metrics.json

# Re-puntuación offline final de las 90 dev (sin red ni llamadas)
python specs/013-Governed-AI-Extraction/evidence/rescore_bakeoff.py `
  --prompt v5 --model 70b `
  --runs <local-data>\t02-bakeoff-v5-70b\runs `
  --labels <local-data>\t02-labels-dev.jsonl `
  --report <local-data>\t02-bakeoff-v5-70b\rescore-frozen.json
```

- La re-puntuación offline leyó los 90 JSON crudos actuales y las 90 etiquetas
  `dev`, reconstruyó las predicciones con el `usage` guardado y evaluó con
  `ai_extraction.eval.evaluate` y
  `databricks_notebooks/ai_extraction/thresholds_v1.json`: **90/90
  emparejadas, 0 ausentes, 0 ficheros con estado de error**.
- El informe de 1 muestra (`retry-truncated-report.md` / `retry-truncated-metrics.json`) es solo
  el smoke del retry; **no es** el resultado final. El resultado oficial de las
  90 `dev` es `rescore-frozen.json` (copia saneada en
  `evidence/t02-bakeoff-v5-70b-frozen-metrics.json`).

## Resultado del retry de la fila truncada `dev`

| Campo | Valor |
|---|---|
| `sample_id` | `linkedin-4489695428` |
| HTTP / `status` | 200 / `ok` |
| `error` / `fallback` | 0 / 0 |
| `latency_ms` | 89086.6 ms (≈89,1 s) |
| `usage` | 5610 entrada + 4000 salida = 9610 tokens |
| `finish_reason` | **`length`** |
| JSON / validación | **inválido** (`invalid_json: Unterminated string`) |
| 429 / reintentos | sin 429; una sola llamada |
| Coste incremental | **0.008153 €** (8.1528 €/1.000; precios de lista) |

- **El truncamiento persiste:** con `max_tokens=4000` la respuesta vuelve a
  agotar el límite (4000 tokens de salida) y el JSON queda incompleto; no se
  recupera la fila. La factura real de Databricks queda `[NO VERIFICADO]`.

## Tabla completa de métricas (`v5/70b`, 90 `dev`, `rescore-frozen`)

`n` = 90 muestras `dev`; `pred` = 90/90 emparejadas; valores extraídos 1280,
evidencia inválida 25, aceptados 1251; `evidence_check=substring`. `contract`
no tiene umbral en `thresholds_v1.json`.

| Métrica | Valor | Umbral provisional | ¿Cumple? |
|---|---:|---:|---|
| Schema válido | **96.67 %** (87/90) | ≥ 95 % | Sí |
| Evidencia válida | **98.05 %** (1255/1280) | ≥ 98 % | Sí |
| Alucinación | **1.95 %** (25/1280) | ≤ 2 % | Sí |
| Skills precisión / recall / F1 | 73.32 % / 36.69 % / **48.91 %** | F1 ≥ 45 % | Sí |
| Skills must precisión / recall / F1 | 62.33 % / 32.96 % / **43.12 %** | F1 ≥ 40 % | Sí |
| Seniority exactitud | **64.44 %** | ≥ 60 % | Sí |
| Years ±1 año | **89.13 %** | ≥ 80 % | Sí |
| Education exactitud | **84.44 %** | ≥ 80 % | Sí |
| Contract exactitud | 50.00 % | sin umbral | — |
| AI usage exactitud | **82.22 %** | ≥ 75 % | Sí |
| Salary mentioned exactitud | **91.11 %** | ≥ 85 % | Sí |
| Languages precisión / recall / F1 | 43.94 % / 52.73 % / **47.93 %** | F1 ≥ 40 % | Sí |
| Benefits precisión / recall / F1 | 62.62 % / 64.73 % / **63.66 %** | F1 ≥ 55 % | Sí |
| Cobertura (≥1 campo aceptado) | **96.67 %** | ≥ 70 % | Sí |
| Abstención | 0.00 % | — | — |
| Latencia p50 / p95 | 10015.29 / 16474.29 ms | — | — |
| Coste / 1.000 ofertas | 3.317603 € | — | — |
| **`passed`** | **`true`** | todos | **0 fallos** |

- **`passed=true` con `failures=[]`:** se cumplen los **13 umbrales en `dev`**
  con los umbrales aprobados el 2026-12-15.
- **No implica que `test` pase:** `dev` se usó para calibrar/congelar; la
  pasada única `test` (60 ofertas, mismo contrato) dio `passed=false` con 3
  fallos (`evidence_valid_rate`, `hallucination_rate`, `languages_f1`; detalle
  en `evidence/t02-test.md`). `test` no se usó para elegir ni para recalibrar.

## Diagnóstico de las 90 crudas actuales (`dev`)

- **`finish_reason`:** `stop` **89/90** y `length` **1/90** (la fila retry
  `linkedin-4489695428` truncada a 4000 tokens).
- **Schema válido 87/90 (96.67 %); 3 schema-inválidas:**
  - `linkedin-4487131048`: evidencia > 120 en `benefits[2].e`; no es subcadena
    normalizada exacta y su valor no tiene alias en la descripción, no se
    repara.
  - `linkedin-4488529527`: evidencia > 120 en `languages[0].e`; no es subcadena
    normalizada exacta y su valor no tiene alias en la descripción, no se
    repara.
  - `linkedin-4489695428`: JSON truncado (`finish_reason=length` a 4000 tokens;
    el retry no lo recuperó).
- **PII:** 0 filas con errores `pii_*` en la validación.
- **Errores agregados (90 filas):** `evidence_not_in_description` 16,
  `missing_evidence` 9, `salary_without_amount` 4, `missing_reason` 1,
  `invalid_json` 1, error de schema >120 2
  (`root.benefits[2].e: longer than 120 characters` y
  `root.languages[0].e: longer than 120 characters`; `evidence_too_long` de
  `validate.py` solo aplica a filas schema-válidas y estas dos filas son
  schema-inválidas). Los 25 valores con evidencia inválida
  = 16 + 9; los 1251 aceptados = 1280 − 25 − 4 rutas de salida sin importe (una
  de ellas con `missing_reason`).
- **Tokens y coste de las 90 crudas actuales:** 474521 entrada + 56807 salida;
  coste/1.000 **3.317603 €**. Este `cost_per_1000` refleja las 90 crudas
  actuales con la fila retry reemplazada; **el gasto incremental del retry es
  0.008153 €** (la pasada `v5/70b` anterior costó 0.296362 € y el retry añade
  0.008153 € al gasto de T-02). Factura real `[NO VERIFICADO]`.

## Coste y política

- **Acumulado de T-02:** etiquetas silver ≈1.72 € + bake-off 0.592934 € +
  `v5/70b` 0.296362 € + retry dev 0.008153 € + pasada `test` 0.203084 € =
  **≈2.82 €** de los **3.0 €** del techo de T-02 (remanente ≈0.18 €); el techo
  global de desarrollo (5 €) no se supera.
- **Política:** no se cambia nada con `test` (umbrales, prompt, esquema, modelo,
  código ni tests); el `passed=true` de `dev` no cierra T-02 ni implica que
  `test` pase; **T-02 sigue abierta (`[ ]`) y pendiente de decisión de la
  persona**, documentada sin maquillar en `evidence/t02-test.md`.

## Límites

- Factura real de Databricks `[NO VERIFICADO]`: el coste es la suma de `usage`
  con precios de lista, no la facturación real por DBU.
- Etiquetas **silver** (DeepSeek V4 Pro), no gold humano: mide concordancia con
  el etiquetador.
- El retry es **una fila** a 4000 tokens y concurrencia 1; el `passed=true` de
  `dev` es sobre 90 ofertas con una sola pasada por combinación y no sustituye
  la medición en `test`.
- La re-puntuación es offline (sin red ni llamadas nuevas) sobre las 90 crudas
  guardadas; no se re-ejecutó el bake-off completo.
- Detección fiable de nombres propios: `[NO VERIFICADO]`; no se promete.
- Sin descripciones, títulos, empresas, evidencias literales ni PII en este
  documento ni en `t02-bakeoff-v5-70b-frozen-metrics.json` (solo agregados e
  IDs). Las crudas, etiquetas y logs viven fuera del repositorio y no se
  versionan.
