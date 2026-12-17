# T-02 — Pasada única `test` (2026-12-15)

> Resultado de la pasada única del split `test` con el contrato congelado
> `prompt_v5` / `schema_v1` / `llama-3.3-70b` (`MAX_TOKENS=4000`), aprobada
> explícitamente por la persona el 2026-12-15. **60/60 `ok`, 0 errores, 0
> fallbacks, sin reintentos; `passed=false` con 3 umbrales incumplidos.**
> `test` no se usa para elegir; no se cambia nada con él; **T-02 no se cierra y
> queda pendiente de decisión de la persona**. Sin descripciones, títulos,
> empresas, evidencias literales ni PII: solo agregados e identificadores.

## Cabecera y ejecución

- **Fecha:** 2026-12-15, inicio 09:57:57 y fin 10:08:46 (+01:00):
  **648,5 s de pared** entre `run-start.txt` (09:57:57) y
  `metrics.json.generated_at` (10:08:46 +01:00); el runner reporta **642,9 s**
  medidos desde después de autenticar (`run.log`).
- **Muestra:** **60** ofertas del split `test` (las 90 de `dev` no se
  re-evaluaron en esta pasada). Etiquetas silver (DeepSeek V4 Pro vía OpenCode
  Go) locales en `...-local-data\t02-labels-test.jsonl`, fuera del repositorio.
- **Contrato congelado:** `prompt_v5`, `schema_v1`,
  `databricks-meta-llama-3-3-70b-instruct` (`llama-3.3-70b`), `max_tokens=4000`,
  concurrencia 1, perfil `vs_code`, modo real (`dry_run=false`). Sin cambios de
  umbral (`thresholds_v1.json` es el aprobado el 2026-12-15, con
  `schema_valid_rate` ≥ 0,95), prompt, esquema, modelo ni código; sin reintentos.
- **Aprobación:** pasada única aprobada explícitamente por la persona el
  2026-12-15 junto con los umbrales provisionales, la reparación de evidencia
  >120 y la congelación del contrato; `test` no se usó para elegir prompt,
  modelo ni umbrales.
- **Artefactos locales (fuera del repositorio):**
  `...-local-data\t02-test-v5-70b\` (`runs\` con 60 JSON crudos
  `v5__70b__*.json`, `metrics.json`, `report.md`, `run-start.txt`, `run.log`).
  Métricas agregadas versionadas: `evidence/t02-test-v5-70b-metrics.json`
  (copia saneada de `metrics.json`, solo agregados e IDs/umbrales; sin
  `generated_at`, `labels`, rutas locales ni errores con contenido).
- **Crudos:** 60 ficheros `v5__70b__*.json`, `ok=60`, `error=0`, `fallback=0`.

## Comandos

El log (`run.log`) no guarda `argv`; el comando se reconstruye de los artefactos
y del CLI (`run_bakeoff.py`). `<local-data>` representa la carpeta local fuera
del repositorio:

```powershell
python specs/013-Governed-AI-Extraction/evidence/run_bakeoff.py `
  --labels <local-data>\t02-labels-test.jsonl `
  --split test --prompt v5 --model 70b `
  --max-tokens 4000 --concurrency 1 `
  --output-dir <local-data>\t02-test-v5-70b\runs `
  --report <local-data>\t02-test-v5-70b\report.md `
  --metrics <local-data>\t02-test-v5-70b\metrics.json
```

- La pasada escribió 60 crudos y evaluó con `ai_extraction.eval.evaluate` y
  `databricks_notebooks/ai_extraction/thresholds_v1.json`: **60/60 emparejadas,
  0 `missing`, 0 `unmatched`, 0 `duplicated_ids`**.
- **Valores:** 806 extraídos, 19 con evidencia inválida (2,3573 %), 785
  aceptados. `evidence_check=substring`.
- Diagnóstico de crudos (lectura offline, sin red): `finish_reason` `stop`
  **58/60** y `length` **2/60**; 0 filas con PII; 57/60 schema-válidas y 3
  schema-inválidas; estado de `validate.validate_extraction`:
  `ok=37`, `abstained=0`, `invalid=23` (las 3 schema-inválidas más 20 filas
  schema-válidas con algún valor rechazado).

## Tabla completa de métricas (`v5/70b`, 60 `test`)

`n` = 60 muestras `test`; `pred` = 60/60 emparejadas; valores extraídos 806,
evidencia inválida 19, aceptados 785; `evidence_check=substring`. `contract` no
tiene umbral en `thresholds_v1.json`.

| Métrica | Valor | Umbral provisional | ¿Cumple? |
|---|---:|---:|---|
| Schema válido | **95.00 %** (57/60) | ≥ 95 % | Sí (en el límite) |
| Evidencia válida | **97.64 %** (787/806) | ≥ 98 % | **No** |
| Alucinación | **2.36 %** (19/806) | ≤ 2 % | **No** |
| Skills precisión / recall / F1 | 76.99 % / 47.03 % / **58.39 %** | F1 ≥ 45 % | Sí |
| Skills must precisión / recall / F1 | 66.47 % / 42.77 % / **52.05 %** | F1 ≥ 40 % | Sí |
| Seniority exactitud | **75.00 %** | ≥ 60 % | Sí |
| Years ±1 año | **91.18 %** | ≥ 80 % | Sí |
| Education exactitud | **88.33 %** | ≥ 80 % | Sí |
| Contract exactitud | 41.67 % | sin umbral | — |
| AI usage exactitud | **83.33 %** | ≥ 75 % | Sí |
| Salary mentioned exactitud | **90.00 %** | ≥ 85 % | Sí |
| Languages precisión / recall / F1 | 28.57 % / 31.58 % / **30.00 %** | F1 ≥ 40 % | **No** |
| Benefits precisión / recall / F1 | 72.79 % / 71.33 % / **72.05 %** | F1 ≥ 55 % | Sí |
| Cobertura (≥1 campo aceptado) | **95.00 %** | ≥ 70 % | Sí |
| Abstención | 0.00 % | — | — |
| Latencia p50 / p95 | 7984.21 / 19930.66 ms | — | — |
| Coste / 1.000 ofertas | 3.384730 € | — | — |
| **`passed`** | **`false`** | todos | **3 fallos** |

### Fallos de umbral (3)

| Métrica | Valor | Umbral | Motivo |
|---|---:|---:|---|
| `evidence_valid_rate` | 0.9764 | 0.98 | expected >= 0.98 |
| `hallucination_rate` | 0.0236 | 0.02 | expected <= 0.02 |
| `languages_f1` | 0.3000 | 0.40 | expected >= 0.4 |

Cumplen **10 de 13** umbrales; incumplen **3** (`evidence_valid_rate`,
`hallucination_rate`, `languages_f1`). `schema_valid_rate` cumple **en el
límite** (95,00 % = 57/60 frente a ≥ 95 %). `contract` no tiene umbral.

## Diagnóstico de crudos y errores de validación agregados

- **`finish_reason`:** `stop` **58/60** y `length` **2/60** (JSON truncado a
  `max_tokens=4000`).
- **Schema válido 57/60 (95,00 %); 3 schema-inválidas:**
  - `linkedin-4304179362` (`finish_reason=length`, 4000 tokens de salida; JSON
    truncado, `invalid_json: Unterminated string`).
  - `linkedin-4486866248` (`finish_reason=length`, 4000 tokens de salida; JSON
    truncado, `invalid_json: Expecting value`).
  - `linkedin-4485483859` (`finish_reason=stop`; evidencia > 120 caracteres en
    `languages[1].e`, no reparable porque no es subcadena normalizada exacta ni
    su valor tiene alias en la descripción).
- **PII:** 0 filas con errores `pii_*` en la validación.
- **Errores agregados sobre las 60 filas:**
  - `evidence_not_in_description`: **12**
  - `missing_evidence`: **7**
  - `invalid_json`: **2** (las 2 filas truncadas)
  - error de schema `root.languages[1].e: longer than 120 characters`: **1**
    (`linkedin-4485483859`, >120 no reparable; `evidence_too_long` de
    `validate.py` solo aplica a filas schema-válidas y esta fila es
    schema-inválida)
  - `salary_without_amount`: **1** (ruta `salary_mentioned` de
    `linkedin-4456786856`)
  - `missing_reason`: **1** (ruta `contract` de `multi-site-108420367`)
  - Los 19 valores con evidencia inválida = 12 + 7. Los 785 valores aceptados =
    806 − 19 con evidencia inválida − 1 ruta de salario sin importe − 1 ruta con
    motivo ausente.
- **Estado de validación:** `ok=37`, `abstained=0`, `invalid=23` (3
  schema-inválidas + 20 schema-válidas con al menos un valor rechazado).

## Coste

| Concepto | Llamadas `ok` | Tokens entrada | Tokens salida | Coste medido € | €/1.000 |
|---|---:|---:|---:|---:|---:|
| Pasada única `test` (`v5/70b`) | 60 | 311098 | 42521 | **0.203084** | **3.384730** |

- **Coste de la pasada `test`: 0.203084 €**, suma de `usage` de las 60
  llamadas `ok` con precios de lista (70B 0.50/1.50 USD/M; 1.08 USD/EUR). La
  **factura real de Databricks queda `[NO VERIFICADO]`**.
- **Acumulado de T-02:** etiquetas silver ≈1.72 € + bake-off 0.592934 € +
  `v5/70b` 0.296362 € + retry de la fila truncada `dev` 0.008153 € + pasada
  `test` 0.203084 € = **≈2.82 €** de los **3.0 €** del techo de T-02 (remanente
  ≈0.18 €). El techo global de desarrollo (5 €) no se supera.
- Nota de transparencia: sumando los smokes históricos (0.018 € de etiquetado +
  0.007236 € de bake-off + céntimos del piloto), el total ronda **≈2.85 €**, aún
  dentro del techo de 3.0 €.

## Política y estado

- **`test` no cumple 3 umbrales:** `evidence_valid_rate` 97,64 % < 98 %,
  `hallucination_rate` 2,36 % > 2 % y `languages_f1` 30,00 % < 40 %;
  `passed=false` y el informe no recomienda combinación.
- **No se cambia nada con `test`:** ni umbrales (`thresholds_v1.json` sin
  cambios), ni prompt (`prompt_v5`), ni esquema (`schema_v1`), ni modelo
  (`llama-3.3-70b`), ni código. `test` no se usa para elegir.
- **T-02 no se cierra (`[ ]`):** sigue pendiente de decisión de la persona; no
  se maquilla el resultado.
- Direcciones posibles, **sin decidir ninguna**:
  1. **Recalibrar umbrales:** no está permitido con `test`; requiere nueva
     aprobación explícita y justificación; si se cambiara el contrato o las
     etiquetas haría falta re-etiquetar o una nueva pasada con coste.
  2. **Abstenerse / mantener los umbrales actuales:** documentar que el contrato
     congelado no cumple en `test` y no escalar a producción; T-02 queda
     abierta.
  3. **Nueva versión de prompt y/o modelo** (o combinación/re-etiquetado): con
     nueva aprobación explícita, presupuesto y nueva medición; no se toca el
     contrato congelado sin aprobación.
- Umbrales provisionales: con etiquetas silver miden concordancia con el
  etiquetador, no verdad humana; la calidad absoluta y los umbrales absolutos
  siguen `[NO VERIFICADO]` hasta T-12.

## Límites

- Factura real de Databricks `[NO VERIFICADO]`: el coste es la suma de `usage`
  con precios de lista, no la facturación real por DBU.
- Etiquetas **silver** (DeepSeek V4 Pro), no gold humano: mide concordancia con
  el etiquetador.
- Muestra de **60** ofertas `test` y **una sola pasada**, concurrencia 1 y sin
  reintentos; no se ejecutó una segunda pasada para reducir ruido.
- `test` no se usó para elegir prompt, modelo ni umbrales.
- Detección fiable de nombres propios: `[NO VERIFICADO]`; no se promete.
- Sin descripciones, títulos, empresas, evidencias literales ni PII en este
  documento ni en `t02-test-v5-70b-metrics.json` (solo agregados e IDs). Las
  crudas, etiquetas y logs viven fuera del repositorio y no se versionan.
