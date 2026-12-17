# Gobernanza de la extracción con IA sobre `description_clean` (spec 013)

> **Estado (2026-12-17):** implementación y comprobación real verificadas en la
> rama `spec/013-governed-ai-extraction` (HEAD `9aa4ec6` tras T-12), **pendiente
> de merge a `main`** y de publicar el dashboard desde `main`; el siguiente run
> programado (2026-12-20) sigue pendiente. La comprobación local y la verificación
> independiente están en
> [`specs/013-Governed-AI-Extraction/evidence.md`](../../specs/013-Governed-AI-Extraction/evidence.md)
> y en [`evidence/t13-docs.md`](../../specs/013-Governed-AI-Extraction/evidence/t13-docs.md);
> el procedimiento operativo está en [`docs/RUNBOOK.md`](../RUNBOOK.md) §9.9.
> La spec completa es
> [`specs/013-Governed-AI-Extraction/spec.md`](../../specs/013-Governed-AI-Extraction/spec.md).

Esta nota explica el contrato, las decisiones de modelo, prompt y coste, la
evaluación, los errores reales encontrados y el protocolo de agentes. Todas las
cifras son estimadas o medidas según se indica; las facturas reales de
Databricks y de OpenCode Go quedan `[NO VERIFICADO]`.

## 1. Contrato versionado y determinista

La extracción enriquece `description_clean` sin modificarla ni sustituir las
reglas deterministas de `Enrich_Job_Offers_Dataframes.py`.

- **Contrato activo:** `prompt_v6` (derivado de `prompt_v5`, conservado como
  candidato histórico), `schema_v1`, modelo
  `databricks-meta-llama-3-3-70b-instruct` (`llama-3.3-70b`) y
  `MAX_TOKENS=5000` (4000 de tope en `test` + 25 % de holgura), con
  `temperature=0`, JSON Schema estricto (`strict: true`, `failOnError=false`).
- **`version_id` determinista:**
  `sha256(prompt_version|schema_version|model|prompt_hash|schema_hash)[:16]`.
  Se calcula una vez por run; `ops.ai_extraction_versions` se asegura con `MERGE`
  sobre la terna para que la misma terna produzca siempre el mismo `version_id`
  y no se cree una versión por run. Un cambio de prompt, esquema o modelo con
  hash distinto inserta una versión nueva y exige una re-extracción explícita;
  nunca se sobrescribe una extracción antigua.
- **Tablas:**
  - `ops.ai_extraction_versions`: versión del contrato (`version_id` PK,
    `prompt_version`, `schema_version`, `model`, `prompt_hash`, `schema_hash`,
    `created_at`).
  - `silver.ai_description_extraction`: caché por descripción y versión, clave
    `(description_hash, version_id)` con FK a `version_id`; guarda el JSON crudo,
    el normalizado con evidencia, estado de validación, tokens y coste.
  - `silver.ai_offer_extraction`: mapa oferta→descripción, clave
    `(source_scraper, job_id)` con `description_hash`, `version_id` y marcas de
    primera/última vez vistas; misma descripción en dos ofertas = una llamada y
    dos filas de mapa.
  - `ops.ai_extraction_runs`: una fila por run (estado, conteos de ofertas y
    descripciones, cola, tokens, coste estimado, latencia p50/p95, aciertos de
    caché, `version_id` y `sample_review_count`).
  - `ops.ai_review` y vista `gold.v_ai_review_sample`: muestra determinista por
    hash para revisión humana (valor, evidencia, confianza, `review_status`,
    `review_notes`).
- **Gold:** 19 escalares `ai_*` en `gold.fact_offers` (`ai_seniority`,
  `ai_years_min`, `ai_years_max`, `ai_education_level`, `ai_education_field`,
  `ai_contract_type`, `ai_contract_schedule`, `ai_usage_type`, `ai_uses_ai`,
  `ai_salary_mentioned`, `ai_salary_raw`, `ai_salary_min`, `ai_salary_max`,
  `ai_salary_currency`, `ai_salary_period`, `ai_confidence`,
  `ai_prompt_version`, `ai_model`, `ai_extracted_at`), 4 tablas puente
  (`fact_offer_skills_ai`, `fact_offer_languages`, `fact_offer_certifications`,
  `fact_offer_benefits`) y vista `gold.v_fact_offer_skills_all` que une las
  skills regex y las de IA con columna `source`. Las ofertas sin extracción
  conservan `NULL` y su granularidad.
- **Export de Power BI:** `gold/pbi_export` conserva las 31 columnas actuales
  (incluida `description_clean`) y añade las 19 escalares `ai_*` → **50
  columnas** en `fact_offers`; sigue con **6 Parquet + `meta.json`** y no
  exporta tablas puente. El export público/web no se toca (20 columnas, sin
  `description_clean`).

Evidencias: [`evidence/t02b-contract-v6.md`](../../specs/013-Governed-AI-Extraction/evidence/t02b-contract-v6.md),
[`evidence/t03-contract.md`](../../specs/013-Governed-AI-Extraction/evidence/t03-contract.md),
[`evidence/t06-gold.md`](../../specs/013-Governed-AI-Extraction/evidence/t06-gold.md),
[`evidence/t07-export.md`](../../specs/013-Governed-AI-Extraction/evidence/t07-export.md),
[`evidence/t12-prod-run.txt`](../../specs/013-Governed-AI-Extraction/evidence/t12-prod-run.txt).

## 2. Decisión de modelo y prompt

- **Bake-off 2×2 (2026-12-14):** 90 ofertas `dev` × 2 prompts (`prompt_v1`,
  `prompt_v4`) × 2 modelos (`databricks-gpt-oss-20b`,
  `databricks-meta-llama-3-3-70b-instruct`) = 360 llamadas; 343/360 `ok`, 17
  errores (15 HTTP 429 en 20B, 2 timeout en `v1`/70B), 0 fallbacks. **Ninguna
  combinación cumplió los umbrales**; la mejor fue `v4/70b` (schema 97,8 %,
  evidencia 92,8 %). Coste medido 0,592934 € (factura real `[NO VERIFICADO]`).
- **Pasada `v5/70b` (2026-12-14):** 90/90 `ok`, 0 errores y 0 fallbacks;
  `passed=false` con 9 fallos. Tras recalibrar los umbrales provisionales con
  la línea base y el bake-off, se aprobó bajar `schema_valid_rate` de 0,99 a
  0,95; con la re-puntuación offline `rescore-fixed` se cumplían los 13
  umbrales en `dev`.
- **Congelación (2026-12-15):** `prompt_v5`, `schema_v1`, `llama-3.3-70b` y
  `MAX_TOKENS=4000`.
- **Pasada única `test` (2026-12-15):** 60 muestras, contrato congelado,
  60/60 `ok`, 0 errores, 0 fallbacks; **`passed=false`** con 3 fallos:
  `evidence_valid_rate` 97,64 % < 98 %, `hallucination_rate` 2,36 % > 2 % y
  `languages_f1` 30,00 % < 40 %; 10/13 umbrales cumplidos; `schema_valid_rate`
  95,00 % en el límite; 2 truncamientos (`finish_reason=length` a 4000 tokens).
  La persona **aceptó explícitamente estos resultados como desviación aprobada
  el 2026-12-15**: los umbrales no se cambian, `test` no se usa para ajustar ni
  se repite la pasada, y T-02 se cierra con los 3 fallos registrados sin
  maquillar.
- **T-02b (2026-12-15, 0 €):** se activa `prompt_v6` (derivado de `prompt_v5`)
  con `schema_v1`, `llama-3.3-70b` y `MAX_TOKENS=5000`. El modelo abstiene
  `contract.schedule="unknown"` si no hay declaración ni señal explícita de
  jornada y la normalización infiere `full_time` por defecto (excepción
  documentada de contrato/normalización sin evidencia para el valor por
  defecto); un `schedule` explícito (`full_time`, `part_time`, `reduced`) y un
  `contract.type` declarado siguen exigiendo evidencia válida. No se re-etiquetó
  ni se ejecutó pasada nueva con `prompt_v6`; los umbrales no cambian y la
  medición de v6 queda pendiente de aprobación y presupuesto.

Evidencias: [`evidence/t02-bakeoff.md`](../../specs/013-Governed-AI-Extraction/evidence/t02-bakeoff.md),
[`evidence/t02-bakeoff-v5.md`](../../specs/013-Governed-AI-Extraction/evidence/t02-bakeoff-v5.md),
[`evidence/t02-bakeoff-v5-frozen-dev.md`](../../specs/013-Governed-AI-Extraction/evidence/t02-bakeoff-v5-frozen-dev.md),
[`evidence/t02-test.md`](../../specs/013-Governed-AI-Extraction/evidence/t02-test.md),
[`evidence/t02-thresholds.md`](../../specs/013-Governed-AI-Extraction/evidence/t02-thresholds.md),
[`evidence/t02b-contract-v6.md`](../../specs/013-Governed-AI-Extraction/evidence/t02b-contract-v6.md).

## 3. Coste y presupuesto

- **Desarrollo:** presupuesto global **≤ 5 €**; consumido estimado **~3,62 €**
  (facturas reales `[NO VERIFICADO]`).
  - **T-02:** **≈2,82 €** dentro del techo de 3,0 € (aprobado explícitamente
    el 2026-12-14; remanente ≈0,18 €): etiquetas silver ≈1,72 € + bake-off
    0,592934 € + pasada `v5/70b` 0,296362 € + retry `dev` 0,008153 € + pasada
    única `test` 0,203084 €.
  - **T-04:** smoke real de 100 ofertas **0,045570 €** (10 descripciones únicas,
    9 `ok` + 1 `error`, 13 llamadas).
  - **T-08:** **~0,75 € estimados** (run 1 con la tarea `degraded` por parseo,
    probe de una llamada y run 2 de dev; techo 1,00 €; factura real
    `[NO VERIFICADO]`).
  - **T-01:** ~0,01 €; **T-02b, T-03, T-05, T-06, T-09, T-10, T-11, T-12 y
    T-13:** 0 € de desarrollo.
- **Producción:** techo **≤ 1 €/mes** de tokens; cap por run **0,25 €** y
  `month_to_date` leído de `ops.ai_extraction_runs` sin abrir el SQL warehouse.
  El cap efectivo es `min(0.25, 1.00 - gasto_mes)`.
  - **Run de producción manual autorizado `488862236403509` (2026-12-16):**
    317.700 tokens de entrada / 38.329 de salida (estimados por longitud porque
    `ai_query` no expone `usage`), **0,200318 € estimados**, dentro del cap de
    0,25 €; clúster ordinario de producción ~0,31 € estimados (21,015 min a
    0,0147 €/min). Facturas reales `[NO VERIFICADO]`.
  - **Ahorro y cola:** caché por contenido (`sha256` normalizado + `version_id`)
    para no pagar dos veces la misma descripción; prioridad nuevas →
    cambiadas → reintentos de `error`; lo que no cabe en el hard stop queda
    `queued` (visible, no `error`); reconciliación
    `descripciones_pendientes = ok + error + omitidas + en_cola` y
    `ofertas_pendientes = mapeadas + en_cola`.
  - **Hard stop:** el presupuesto reserva una estimación conservadora por
    intento (incluidos reintentos), liquida el coste real una sola vez por
    intento y contabiliza tokens/coste antes de parsear (JSON inválido o
    truncado conserva tokens, coste y reintentos); límite 0 bloquea
    estimaciones positivas y el cap efectivo se aplica también con estimación
    `cost_zero`.
  - **Fallback:** la clave de OpenCode Go en un secret scope solo se usaría
    como fallback con **aprobación explícita** y coste externo registrado;
    Azure OpenAI **no está aprobado**.

Evidencias: [`docs/costs.md`](../costs.md),
[`evidence/t10-cost.md`](../../specs/013-Governed-AI-Extraction/evidence/t10-cost.md),
[`evidence/t04-runner.md`](../../specs/013-Governed-AI-Extraction/evidence/t04-runner.md),
[`evidence/t08-dev-run.txt`](../../specs/013-Governed-AI-Extraction/evidence/t08-dev-run.txt),
[`evidence/t12-prod-run.txt`](../../specs/013-Governed-AI-Extraction/evidence/t12-prod-run.txt).

## 4. Evaluación

- **Gold set:** 150 ofertas (120 LinkedIn + 30 Multi-site), split **90 `dev` /
  60 `test`**, estratificado por fuente, idioma, longitud, seniority y señal de
  IA. El split `test` no se usa para elegir prompt ni modelo.
- **Etiquetas silver:** generadas por **DeepSeek V4 Pro** vía OpenCode Go
  (`providerID=opencode-go`, `id=deepseek-v4-pro`, `variant=high`), con
  `labeler="model:deepseek-v4-pro"`, `draft=true` y validación con el contrato
  v1. **No son verdad humana**: miden concordancia con el etiquetador, no
  calidad absoluta.
- **Spot-check humano:** 12 ofertas `dev` revisadas por la persona (120
  bloques): **117/120 bloques OK** y **3 `Revisar` (2,5 %)** = 2 correcciones
  de `seniority` y 1 confirmación de abstención de `contract`.
- **Calidad absoluta:** **`[NO VERIFICADO]`**. La detección fiable de nombres
  propios no se promete; queda `[NO VERIFICADO]` y cubierta por revisión humana.
- **Umbrales provisionales (`thresholds_v1.json`, 2026-12-15):**

| Métrica | Objetivo provisional |
|---|---:|
| `schema_valid_rate` | ≥ 0,95 |
| `evidence_valid_rate` | ≥ 0,98 |
| `hallucination_rate` | ≤ 0,02 |
| `skills_f1` | ≥ 0,45 |
| `skills_must_f1` | ≥ 0,40 |
| `seniority_accuracy` | ≥ 0,60 |
| `years_within_1_accuracy` | ≥ 0,80 |
| `education_accuracy` | ≥ 0,80 |
| `languages_f1` | ≥ 0,40 |
| `benefits_f1` | ≥ 0,55 |
| `ai_usage_accuracy` | ≥ 0,75 |
| `salary_accuracy` | ≥ 0,85 |
| `coverage` | ≥ 0,70 |

- **Resultados:** en `dev` (`v5/70b` re-puntuado) se cumplen 13/13
  (`schema_valid_rate` 96,67 %, evidencia 98,05 %, alucinación 1,95 %, skills
  F1 48,91 %, must F1 43,12 %, seniority 64,44 %, years 89,13 %, education
  84,44 %, languages F1 47,93 %, benefits F1 63,66 %, `ai_usage` 82,22 %,
  salary 91,11 %, cobertura 96,67 %). En `test` se cumplen 10/13 con los 3
  fallos ya registrados y aceptados como desviación aprobada el 2026-12-15.
- **Comandos:**
  `python databricks_notebooks/ai_extraction/cli.py eval --gold <gold.jsonl> --predictions <pred.jsonl> --split test --thresholds databricks_notebooks/ai_extraction/thresholds_v1.json --report <out>`
  falla si se incumple cualquier umbral; `validate --input <jsonl> --report <out>`
  comprueba evidencia/abstención/PII; `contract --check` valida contrato y
  versiones. `eval` **requiere etiquetas gold**: el lote de producción no las
  tiene, así que no se inventan métricas de calidad de producción; su calidad
  se evidencia con los estados de silver y el check del run.

Evidencias: [`evidence/t02-goldset.md`](../../specs/013-Governed-AI-Extraction/evidence/t02-goldset.md),
[`evidence/t02-silver-labels.md`](../../specs/013-Governed-AI-Extraction/evidence/t02-silver-labels.md),
[`evidence/t02-spotcheck.md`](../../specs/013-Governed-AI-Extraction/evidence/t02-spotcheck.md),
[`evidence/t02-thresholds.md`](../../specs/013-Governed-AI-Extraction/evidence/t02-thresholds.md),
[`evidence/t02-test.md`](../../specs/013-Governed-AI-Extraction/evidence/t02-test.md),
[`evidence/t12-prod-run.txt`](../../specs/013-Governed-AI-Extraction/evidence/t12-prod-run.txt).

## 5. Errores reales y aprendizajes

- **`ai_query` devuelve STRUCT:** el run 1 de dev descartó las respuestas (42
  llamadas sin extracción); corregido en `SparkAiQueryModel` (lectura robusta
  del STRUCT `response`/`error` y `schema_version` fuera del JSON Schema del
  request).
- **Cap superado por reintentos de validación:** el run de dev superó el cap
  de 0,05 € (0,0627208 €) porque los reintentos de validación no estaban
  reservados. Corregido en T-10 con `RunBudget` por intento, liquidación única,
  coste contabilizado antes de parsear, `month_to_date_eur`, límite 0 y
  conservación de tokens/coste en JSON inválido o truncado.
- **Truncamientos:** respuestas cortadas con `finish_reason=length` (4000
  tokens en `test`/dev y 5000 tokens activos); el retry de `dev` a 4000 tokens
  siguió truncando (`linkedin-4489695428`), y en `test` hubo 2 truncamientos
  (`linkedin-4304179362`, `linkedin-4486866248`).
- **Evidencia >120:** se repara solo si es subcadena normalizada exacta o tiene
  alias en la descripción; si no, se rechaza (`linkedin-4487131048`,
  `linkedin-4488529527` en dev).
- **Descripciones vacías:** 8.731 ofertas con descripción vacía quedan
  `skipped` con hash `e3b0c442…` (no se llaman al modelo).
- **Run de producción `488862236403509`:** `degraded` fail-soft con 9 errores
  de validación de 73 intentos (12,33 % < 20 %), 64 `ok`, 9 `error`, 1
  `skipped`, 31.493 en cola, reconciliación ok; gold y exports siguieron en
  verde. La muestra de revisión tiene 180 filas / 12 ofertas, 0 PII en
  contenido (el regex de teléfono da 34 falsos positivos en hashes SHA-256) y
  5 filas sin evidencia son el default `contract.schedule=full_time`. El
  estado `degraded` **no bloquea** gold ni exports.
- **PII y límites:** email/teléfono se rechazan en valores y evidencias; la
  detección fiable de nombres propios queda `[NO VERIFICADO]`.

Evidencias: [`evidence/t08-dev-run.txt`](../../specs/013-Governed-AI-Extraction/evidence/t08-dev-run.txt),
[`evidence/t03-security.md`](../../specs/013-Governed-AI-Extraction/evidence/t03-security.md),
[`evidence/t10-cost.md`](../../specs/013-Governed-AI-Extraction/evidence/t10-cost.md),
[`evidence/t12-prod-run.txt`](../../specs/013-Governed-AI-Extraction/evidence/t12-prod-run.txt).

## 6. Operación, observabilidad y protocolo

- **Job semanal:** tarea `AI_Description_Extraction` después de las 4 silvers
  (timeout 600 s) y `Gold_Complete_Catalog` con `run_if: ALL_DONE`; el job
  tiene **10 tareas**, `ai_max_workers=4` y `ai_cap_run_eur=0.25`. El run total
  del 2026-12-16 fue 21 min 0,92 s (≤ 25 min).
- **Observabilidad:** `ops.ai_extraction_runs` y el check
  `ai_extraction_status` en `Publish_Run_Summary`/`ops.run_metrics` (`ok` para
  `ok`/`degraded` dentro de cap y con reconciliación; `warning` para
  `degraded` o error rate > 20 %; falla si falta la fila, hay `error`, se
  supera el cap o la reconciliación no cuadra, sin tumbar las tareas de
  negocio).
- **Revisión humana:** `ai_review.ipynb` sobre `ops.ai_review` y
  `gold.v_ai_review_sample` (muestra determinista por hash, 12 ofertas por
  defecto en el rango 10–20).
- **CLI:** `python databricks_notebooks/ai_extraction/cli.py` con
  `contract --check`, `validate --input ... --report ...`,
  `eval --gold ... --predictions ... --split test --thresholds ... --report ...`,
  `cost --pending ... --input-tokens ... --output-tokens ... --model ...`,
  `metrics --last`,
  `convergence --check specs/013-Governed-AI-Extraction/convergence.md` y
  `docs --check`.
- **Protocolo de agentes de 7 pasos:** (1) `spec.md` con criterios EARS y
  comando verificable por RF; (2) `plan.md` con arquitectura, riesgos y
  presupuesto; (3) `tasks.md` con test/métrica por tarea; (4) `implementer`
  escribe código y tests y no verifica su propio trabajo; (5) `verifier`
  independiente en contexto fresco revisa el diff sin red ni modificar código;
  (6) `convergence.md` con la matriz RF → comando → evidencia → estado y
  `convergence --check` en 0; (7) merge humano y push. Commits atómicos por
  tarea, puntos de parada cada ~5 tareas, push de la rama sin consentimiento
  previo (si surge una duda para la persona, se pregunta y se hace el push tras
  su respuesta) y merge a `main`, tag y borrado de la rama solo con petición
  explícita de la persona.
- **Si algo falla:** los errores de fila/endpoint se aíslan (fail-soft
  `degraded`, cola visible y reintento en el siguiente run); un fallo de
  configuración sí falla la tarea de forma visible. Si falla la comprobación
  real de cierre, se corrige en la misma spec y su rama y se repite; no se abre
  una spec nueva para parchear el objetivo y no se maquilla ningún
  `[NO VERIFICADO]`.

## 7. Límites y pendientes declarados

- **Dashboard público:** pendiente de merge a `main` y de ejecutar
  `workflow_dispatch` desde `main` (la protección del entorno `github-pages`
  rechazó la rama); el sitio público sigue en `data_date=2026-12-12` y no se
  declara publicado ni actualizado. Evidencia:
  [`evidence/t12-prod-run.txt`](../../specs/013-Governed-AI-Extraction/evidence/t12-prod-run.txt).
- **Run programado 2026-12-20:** pendiente (ordinario de producción).
- **Facturas reales** (tokens, clúster, refresh y OpenCode Go): `[NO VERIFICADO]`.
- **Calidad absoluta, umbrales absolutos y nombres propios:** `[NO VERIFICADO]`
  (las etiquetas silver no son verdad humana; el spot-check de 12 está hecho).
- **`prompt_v6`:** activo sin medición nueva en el gold set ni re-etiquetado.
- **Merge/tag/borrado de rama:** solo con petición explícita de la persona; sin
  la comprobación real completa no hay tag `spec-013`.
