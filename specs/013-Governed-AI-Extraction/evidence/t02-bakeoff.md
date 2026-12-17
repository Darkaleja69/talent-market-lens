# T-02 — Bake-off completo (2026-12-14)

> Resultado oficial del bake-off 2 prompts × 2 modelos sobre las 90 ofertas
> `dev` (360 llamadas). **343/360 `ok`, 17 errores, 0 fallbacks; ninguna
> combinación cumple los umbrales provisionales.** Sin ganador; el split `test`
> no se ejecutó; no se congeló prompt, esquema ni modelo; `thresholds_v1.json`
> no cambió; T-02 queda pendiente de decisión humana. Sin descripciones,
> títulos, empresas, evidencias literales ni PII: solo agregados e
> identificadores.

## Cabecera y ejecución

- **Fecha:** 2026-12-14 (informe generado a las 17:37:22 UTC; 18:37
  Europe/Madrid).
- **Muestra:** **90** ofertas del split `dev` (las 60 de `test` no se tocaron).
  Etiquetas silver (DeepSeek V4 Pro vía OpenCode Go) en el fichero local
  `t02-labels-dev.jsonl`, fuera del repositorio.
- **Combinaciones:** 2 prompts (`prompt_v1`, `prompt_v4`) × 2 modelos
  (`databricks-gpt-oss-20b`, `databricks-meta-llama-3-3-70b-instruct`) =
  **360 llamadas**.
- **Concurrencia:** 4 (configurada en el comando; la concurrencia efectiva
  queda `[NO VERIFICADO]`, ver Límites); **perfil:** `vs_code`; **modo:** real
  (`dry_run=false`); **fallbacks:** 0; **split `test`:** no ejecutado.
- **Comando:**

  ```powershell
  python specs/013-Governed-AI-Extraction/evidence/run_bakeoff.py `
    --prompt both --model both --concurrency 4 `
    --output-dir C:\Users\aleja\Documents\talent-market-lens-013-local-data\t02-bakeoff-full\runs `
    --report C:\Users\aleja\Documents\talent-market-lens-013-local-data\t02-bakeoff-full\report.md `
    --metrics C:\Users\aleja\Documents\talent-market-lens-013-local-data\t02-bakeoff-full\metrics.json
  ```

- **Artefactos:** métricas agregadas en `evidence/t02-metrics.json` (copia del
  `metrics.json` local, sin descripciones ni PII); respuestas crudas y logs en
  `...-local-data\t02-bakeoff-full\` (fuera del repositorio).

## Tabla completa por combinación

Los porcentajes y exactitudes los calcula `eval` sobre las **90** muestras `dev`;
las predicciones ausentes por error cuentan como inválidas (ver más abajo).
`contract` no tiene umbral en `thresholds_v1.json`.

| Combinación | n | pred | schema | evidencia | alucinación | skills F1 | must F1 | seniority | years ±1 | education | contract | ai_usage | salary | languages | benefits | cobertura | abstención | p50 ms | p95 ms | €/1.000 | coste medido € | umbrales |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| `v1/20b` | 90 | 85 | 75.6 % | 91.2 % | 8.8 % | 23.9 % | 20.3 % | 52.2 % | 69.6 % | 62.2 % | 32.2 % | 14.4 % | 74.4 % | 54.4 % | 56.0 % | 75.6 % | 0.0 % | 3428 | 5474 | 0.4893 | 0.041587 | No (12) |
| `v1/70b` | 90 | 88 | 95.6 % | 93.6 % | 6.4 % | 31.9 % | 27.8 % | 63.3 % | 93.5 % | 71.1 % | 17.8 % | 73.3 % | 91.1 % | 60.7 % | 56.8 % | 95.6 % | 0.0 % | 13830 | 60324 | 2.7741 | 0.244121 | No (10) |
| `v4/20b` | 90 | 80 | 60.0 % | 94.7 % | 5.3 % | 20.5 % | 16.8 % | 40.0 % | 50.0 % | 42.2 % | 48.9 % | 51.1 % | 58.9 % | 63.8 % | 48.6 % | 60.0 % | 0.0 % | 3295 | 4306 | 0.5086 | 0.040691 | No (13) |
| `v4/70b` | 90 | 90 | 97.8 % | 92.8 % | 7.2 % | 28.0 % | 26.6 % | 65.6 % | 95.7 % | 83.3 % | 50.0 % | 76.7 % | 94.4 % | 50.0 % | 57.5 % | 97.8 % | 0.0 % | 12711 | 61208 | 2.9615 | 0.266534 | No (10) |

`pred` = `predictions_matched` (respuestas `ok` presentes); `n` = 90 muestras
`dev`. `coste medido` = suma de `usage` de las llamadas `ok` de la combinación.

### Umbrales provisionales incumplidos

Umbrales de `thresholds_v1.json` (provisionales): schema ≥ 99 %, evidencia
≥ 98 %, alucinación ≤ 2 %, skills F1 ≥ 80 %, must F1 ≥ 75 %, seniority ≥ 85 %,
years ±1 ≥ 80 %, education ≥ 85 %, languages F1 ≥ 80 %, benefits F1 ≥ 75 %,
ai_usage ≥ 85 %, salary ≥ 90 %, cobertura ≥ 70 %.

- **`v1/20b` (12 incumplidos):** schema 75.6 % (<99), evidencia 91.2 % (<98),
  alucinación 8.8 % (>2), skills F1 23.9 % (<80), must F1 20.3 % (<75),
  seniority 52.2 % (<85), years ±1 69.6 % (<80), education 62.2 % (<85),
  languages 54.4 % (<80), benefits 56.0 % (<75), ai_usage 14.4 % (<85),
  salary 74.4 % (<90). Cumple cobertura 75.6 % (≥70); `contract` no tiene
  umbral.
- **`v1/70b` (10 incumplidos):** schema 95.6 % (<99), evidencia 93.6 % (<98),
  alucinación 6.4 % (>2), skills F1 31.9 % (<80), must F1 27.8 % (<75),
  seniority 63.3 % (<85), education 71.1 % (<85), languages 60.7 % (<80),
  benefits 56.8 % (<75), ai_usage 73.3 % (<85). Cumple years ±1 93.5 % (≥80),
  salary 91.1 % (≥90) y cobertura 95.6 % (≥70); `contract` no tiene umbral.
- **`v4/20b` (13 incumplidos):** schema 60.0 % (<99), evidencia 94.7 % (<98),
  alucinación 5.3 % (>2), skills F1 20.5 % (<80), must F1 16.8 % (<75),
  seniority 40.0 % (<85), years ±1 50.0 % (<80), education 42.2 % (<85),
  languages 63.8 % (<80), benefits 48.6 % (<75), ai_usage 51.1 % (<85),
  salary 58.9 % (<90), cobertura 60.0 % (<70); `contract` no tiene umbral.
- **`v4/70b` (10 incumplidos):** schema 97.8 % (<99), evidencia 92.8 % (<98),
  alucinación 7.2 % (>2), skills F1 28.0 % (<80), must F1 26.6 % (<75),
  seniority 65.6 % (<85), education 83.3 % (<85), languages 50.0 % (<80),
  benefits 57.5 % (<75), ai_usage 76.7 % (<85). Cumple years ±1 95.7 % (≥80),
  salary 94.4 % (≥90) y cobertura 97.8 % (≥70); `contract` no tiene umbral.

## Ejecución: 343/360 `ok` y 17 errores

| Combinación | Llamadas | `ok` | Errores | Causa de los errores |
|---|---:|---:|---:|---|
| `v1/20b` | 90 | 85 | 5 | HTTP 429 `REQUEST_LIMIT_EXCEEDED`: límite de tokens de salida/minuto de `databricks-gpt-oss-20b` |
| `v1/70b` | 90 | 88 | 2 | HTTP 0: conexión: `TimeoutError` |
| `v4/20b` | 90 | 80 | 10 | HTTP 429 `REQUEST_LIMIT_EXCEEDED`: límite de tokens de salida/minuto de `databricks-gpt-oss-20b` |
| `v4/70b` | 90 | 90 | 0 | — |
| **Total** | **360** | **343** | **17** | |

- **17 errores** en total: **15 HTTP 429** de tokens de salida/minuto en
  `databricks-gpt-oss-20b` (5 en `v1/20b`, 10 en `v4/20b`) y **2
  `TimeoutError`** de conexión en `v1/70b`. `v4/70b` no tuvo errores.
- **0 fallbacks:** el 70B aceptó `response_format` JSON Schema en todas sus
  llamadas `ok` (no se activó el reintento sin `response_format`).
- Los 17 errores están en `t02-metrics.json` con `sample_id` y un mensaje
  saneado; no se reintentaron (ver decisión y coste).
- **Predicciones ausentes = inválidas en `eval`:** el bake-off evalúa las 90
  muestras `dev`; solo las llamadas `ok` aportan predicción. Las ausentes
  (`predictions_missing`: 5, 2, 10 y 0) se cuentan como `missing_prediction`:
  fila schema-inválida, sin valores aceptados y sin cobertura. Por eso
  `schema_valid_rate` = (respuestas presentes con schema válido) / 90:
  - `v1/20b`: 68 válidas de 90 (75.6 %); entre las 85 presentes, 17 inválidas.
  - `v1/70b`: 86 válidas de 90 (95.6 %); entre las 88 presentes, 2 inválidas.
  - `v4/20b`: 54 válidas de 90 (60.0 %); entre las 80 presentes, 26 inválidas.
  - `v4/70b`: 88 válidas de 90 (97.8 %); entre las 90 presentes, 2 inválidas.

## Diagnóstico por modelo

- **Truncamiento a 1.200 tokens (`max_tokens=1200`):** `finish_reason=length`
  en **15/85** respuestas `ok` de `v1/20b`, **14/80** de `v4/20b`, **0/88** de
  `v1/70b` y **2/90** de `v4/70b` (el resto son `stop`). El 20B agota a menudo
  el límite de salida (razonamiento + JSON), lo que deja JSON truncado o
  inválido y evidencias que superan los 120 caracteres.
- **Respuestas schema-inválidas entre las presentes:** **17/85** en `v1/20b`,
  **2/88** en `v1/70b`, **26/80** en `v4/20b` y **2/90** en `v4/70b`. Las
  causas principales son evidencias de más de 120 caracteres (el esquema fija
  `maxLength: 120` para `e`) y JSON truncado o inválido.
- **Brecha de recall de skills:** el 70B termina con `stop` casi siempre, pero
  extrae muchas menos skills que la etiqueta silver: de media **≈4.7–5.3
  skills** predichas frente a **≈16.2** esperadas, y **≈3.9–4.1 must** frente a
  **≈11.0** esperadas (medias sobre las respuestas schema-válidas del 70B y
  las 90 `dev`; must esperadas por combinación: **11.16** en `v1/70b` y
  **11.09** en `v4/70b`). En las cuatro combinaciones la precisión de skills
  es **43.7–67.0 %** (70B: **63.4–67.0 %**) y el recall **12.7–20.9 %**
  (70B: **17.9–20.9 %**). La precisión es mucho mayor que el recall, lo que
  explica el F1 bajo del 70B (skills F1 28.0–31.9 %; must F1 26.6–27.8 %)
  junto con errores de `missing_evidence`/`evidence_not_in_description` en
  bloques escalares.
- **Lectura:** `v4/70b` es el mejor en schema (97.8 %), cobertura (97.8 %),
  years, salary y education, pero sigue lejos de los umbrales de schema
  (≥99 %) y evidencia (≥98 %), y el resto de campos también queda por debajo.
  El 20B es ~5–6× más barato pero no llega en schema, truncamiento ni calidad.

## Coste medido

| Combinación | Llamadas `ok` | Coste medido € | €/1.000 ofertas |
|---|---:|---:|---:|
| `v1/20b` | 85 | 0.041587 | 0.4893 |
| `v1/70b` | 88 | 0.244121 | 2.7741 |
| `v4/20b` | 80 | 0.040691 | 0.5086 |
| `v4/70b` | 90 | 0.266534 | 2.9615 |
| **Total** | **343** | **0.592934** | — |

- **Coste medido del bake-off completo: 0.592934 €** (≈0.593 €), suma de
  `usage` (tokens de entrada/salida) de las **343 llamadas `ok`** con precios de
  lista (GPT-OSS-20B 0.07/0.30 USD/M; Llama 3.3 70B 0.50/1.50 USD/M; 1.08
  USD/EUR). Las 17 llamadas con error no tienen `usage` facturable estimado.
  La **factura real de Databricks queda `[NO VERIFICADO]`**.
- Queda por debajo de la estimación conservadora del smoke T-02b (~0.68 €).
- **Acumulado de T-02:** etiquetas silver ~1.72 € (histórico 1,860070 USD en 4
  pasadas) + bake-off 0.592934 € = **≈2.31 €** de los **2.5 €** aprobados;
  remanente **≈0.19 €**. Los costes históricos del piloto (céntimos) y del
  smoke T-02b (0.007236 €) son de céntimos y constan en `docs/costs.md`.
  Nota de transparencia: la cifra principal de ≈2.31 € sigue la convención
  aprobada (etiquetas finales ≈1.72 € + bake-off 0.592934 €); si se suman los
  smokes históricos (0.018 € de etiquetado + 0.007236 € de bake-off + céntimos
  del piloto), el total ronda **≈2.34 €** con remanente **≈0.16 €**, aún dentro
  del techo de 2.5 €.
- **Reintento de los 17 errores:** coste estimado **~0.015 €** (15 llamadas
  20B + 2 llamadas 70B). **No se ejecuta ahora:** el mejor combo (`v4/70b`) no
  tuvo errores y aun así no cumple; queda a decisión.

## Política aplicada y decisión pendiente

Política del `t02-bakeoff-plan.md`: eliminar combinaciones con schema < 99 % o
evidencia < 98 %; entre las que cumplan el resto de umbrales, elegir la de menor
coste; si ninguna cumple, documentarlo y pedir decisión.

- **Ninguna combinación cumple** schema ≥ 99 % ni evidencia ≥ 98 % (ni el resto
  de umbrales). Las cuatro quedan eliminadas por la política.
- **No se recomienda ninguna combinación y no hay ganador.**
- **No se ejecuta el split `test`** (60 ofertas sin usar para elegir).
- **No se congela** `prompt_v1`, `schema_v1` ni `model_v1`.
- **`thresholds_v1.json` no se modifica** (sigue provisional).
- **T-02 sigue abierta (`[ ]`)** y **la decisión queda pendiente de la
  persona**; cualquier alternativa exige aprobación previa:
  1. **Reducir alcance o volumen** (con aprobación explícita y actualización de
     `spec.md`, `plan.md` y `tasks.md`; no se reduce sin aprobación).
  2. **Revisar prompt/esquema y reintentar** (con aprobación; el remanente de
     T-02 es ≈0.19 € y cualquier gasto adicional requiere aprobación).
  3. **Evaluar OpenCode Go** como candidato/fallback de producción (con
     aprobación explícita, coste externo registrado; Azure OpenAI no está
     aprobado).

## Límites

- La factura real de Databricks es `[NO VERIFICADO]`; el coste es estimado con
  `usage` y precios de lista, no con la facturación real por DBU.
- Las etiquetas son **silver** (DeepSeek V4 Pro), no gold humano: las métricas
  miden concordancia con el etiquetador. La calidad absoluta y los umbrales
  absolutos siguen `[NO VERIFICADO]` hasta T-12 (el spot-check humano de 12 ya
  está cerrado; ver `t02-spotcheck.md`).
- La **concurrencia 4** es la configurada en el comando; no hay un campo
  auditable en `metrics.json` ni en los JSON crudos, por lo que la concurrencia
  efectiva queda `[NO VERIFICADO]`.
- Resultados de una sola ejecución sobre 90 `dev` con concurrencia 4; los
  errores 429 y los timeouts reducen la tasa de schema al contar las
  predicciones ausentes como inválidas. Los 17 errores no se reintentaron.
- Detección fiable de nombres propios: `[NO VERIFICADO]`; no se promete.
- Sin descripciones, títulos, empresas, evidencias literales ni PII: solo
  agregados e identificadores. Las respuestas crudas y las etiquetas locales con
  descripciones viven fuera del repositorio y no se versionan.
