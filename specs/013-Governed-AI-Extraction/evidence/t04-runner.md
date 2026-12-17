# T-04 — Runner de extracción por lotes, dedup y fail-soft

> **Fecha:** 2026-12-15. Rama `spec/013-governed-ai-extraction`.
> **Coste:** **0,045570 €** medidos en `usage` durante el smoke real de 100
> ofertas (10 descripciones únicas), dentro del techo de **0,05 €** de T-04.
> Factura real de Databricks `[NO VERIFICADO]`. El resto de la tarea (código,
> tests y dobles) costó 0 € sin red ni Spark.

## Entregable

| Fichero | Contenido |
|---|---|
| `databricks_notebooks/ai_extraction/runner.py` | Runner puro con cliente de modelo inyectable, lotes, concurrencia, timeout, reintentos con backoff, caché por `(description_hash, version_id)`, estados `ok`/`error`/`skipped`/`queued`, tokens, coste, latencia p50/p95 y reconciliación. |
| `databricks_notebooks/ai_extraction/storage.py` | Parte de T-04: DDL de `ops.ai_extraction_versions`, `MERGE` sobre la terna completa (sin `WHEN MATCHED`, para conservar `created_at`), simulación pura del merge y `ensure_version`. T-05 amplía el resto de tablas. |
| `databricks_notebooks/ai_extraction_build.ipynb` | Notebook que invoca el runner sobre las 4 silver y la versión del contrato; T-08 lo conecta al bundle. |
| `databricks_notebooks/tests/test_ai_runner.py` | 19 tests puros del runner, estados, fallos, timeout, rate limit, JSON inválido, endpoint caído, lote vacío, hard stop y versión. |
| `databricks_notebooks/tests/test_ai_idempotency.py` | 8 tests puros de determinismo de versión, dedup por hash, caché por versión, reintento de `error` y conteos. |
| `specs/013-Governed-AI-Extraction/evidence/run_t04_smoke.py` | Script reproducible del smoke real (solo agregados, sin descripciones ni PII). |

## Decisiones de implementación

- **Versión una vez por run:** `prompt_hash = sha256(bytes de prompt_v6.md)`,
  `schema_hash = sha256(bytes de schema_v1.json)`,
  `version_id = sha256(prompt_version|schema_version|model|prompt_hash|schema_hash)[:16]`.
  `model` es el endpoint de producción congelado
  (`databricks-meta-llama-3-3-70b-instruct`), no el etiquetador. El runner
  construye la versión una sola vez (test con `monkeypatch` que cuenta 1
  llamada) y la pasa a todas las filas; `ensure_version_row` delega en
  `storage.ensure_version` (MERGE idempotente).
- **Hash de contenido:** `sha256(normalize_description(text))`; la
  normalización Unicode NFKC, unifica saltos de línea y colapsa espacios.
  Dos ofertas con la misma descripción normalizada comparten una llamada y
  producen dos mapas oferta→descripción.
- **Caché:** clave `(description_hash, version_id)`. Solo se reutilizan
  registros `status=ok` (incluye extracciones válidas `abstained`); un `error`
  no se cachea y se reintenta. Un `version_id` nuevo o un hash nuevo fuerza
  extracción.
- **Fail-soft:** cada fila aísla sus errores; timeout, rate limit (429),
  errores 5xx/conexión, JSON inválido o extracción inválida se reintentan hasta
  `max_retries` (2 por defecto) con backoff exponencial acotado (1 s, 2 s… tope
  8 s); un 400/401/403/404 no reintenta. El endpoint caído deja todas las filas
  en `error` y el run en `status=degraded`, sin lanzar excepción. Un error de
  configuración (oferta sin `source_scraper`/`job_id`, lote inválido, contrato
  inválido) sí falla de forma visible.
- **Estados:** `ok` (validación `ok` o `abstained`), `error` (fallo tras
  reintentos), `skipped` (descripción vacía, sin llamada), `queued` (hard stop
  de coste por run o por mes; nunca se guarda como `error`).
- **Hard stop:** antes de llamar se ejecuta `cost.estimate` con los tokens
  medios medidos en `v5/70b` (`5185` entrada / `709` salida por descripción) y
  los techos `cap_run_eur` (0,25 €) y `cap_month_eur` menos
  `month_to_date_eur` (1,00 €). Las descripciones que no caben quedan `queued`;
  además, entre lotes se comprueba el coste real acumulado para no superar el
  techo efectivo. La caché no consume presupuesto.
- **Tokens y coste:** se usan los `usage` reales del endpoint; si faltan se
  estiman con `bakeoff.normalize_usage` (caracteres/4). El coste se calcula con
  `cost.unit_cost_eur` (precios de lista 70B 0,50/1,50 USD/M, 1,08 USD/EUR).
- **Reconciliación:** `reconcile()` comprueba
  `descripciones_pendientes = ok + error + omitidas + en_cola` y
  `ofertas_pendientes = mapeadas + en_cola`; va en `summary.reconciliation`.
- **Cliente real:** `ServingEndpointModel` usa la API OpenAI-compatible
  `/serving-endpoints/<endpoint>/invocations` con `response_format` JSON
  Schema estricto, `temperature=0`, `max_tokens=contract.MAX_TOKENS` (5000) y
  `reasoning_effort` desactivado para Llama 3.3 70B (igual que el bake-off).
  No registra el token. El smoke usa el perfil local `vs_code`; el notebook de
  Databricks lo toma del contexto de la sesión (sin escribirlo en logs).

## Comandos y resultados

### Tests T-04

```powershell
python -m pytest databricks_notebooks/tests/test_ai_idempotency.py databricks_notebooks/tests/test_ai_runner.py -q
# 27 passed
```

Cubren: misma terna dos veces → mismo `version_id` y una fila; cambio de
`prompt_hash` → versión nueva y re-extracción; doble ejecución con caché → 0
llamadas nuevas; misma descripción en dos ofertas → 1 llamada y 2 mapas;
cambio de descripción → hash nuevo; fallo de fila aislado; timeout con
reintentos y backoff; 429 reintentado y acotado; JSON inválido → `error`;
abstención válida; endpoint caído → `degraded` sin excepción; lote vacío sin
llamadas; hard stop por run y por mes con cola; conteos y reconciliación;
`max_tokens=5000` y timeout pasados al cliente.

### Suite de IA y contrato

```powershell
python -m pytest databricks_notebooks/tests/test_ai_bakeoff.py databricks_notebooks/tests/test_ai_contract.py databricks_notebooks/tests/test_ai_cost.py databricks_notebooks/tests/test_ai_docs.py databricks_notebooks/tests/test_ai_eval.py databricks_notebooks/tests/test_ai_labeling.py databricks_notebooks/tests/test_ai_security.py databricks_notebooks/tests/test_ai_spotcheck.py databricks_notebooks/tests/test_ai_validation.py -q
# 196 passed

python databricks_notebooks/ai_extraction/cli.py contract --check
# Contrato válido: prompt v6, esquema v1, modelo llama-3.3-70b; errors=[]; rc 0
```

### Smoke real de 100 filas (10 descripciones únicas)

```powershell
python specs/013-Governed-AI-Extraction/evidence/run_t04_smoke.py `
  --labels <...-local-data>\t02-labels-dev.jsonl `
  --offers 100 --unique 10 --concurrency 2
```

Resultado (solo agregados; sin descripciones, empresas ni PII):

| Métrica | Valor |
|---|---:|
| Ofertas / descripciones únicas | 100 / 10 |
| `version_id` | `fc9f1338c5387b36` |
| `status` | `degraded` |
| `descriptions_ok` / `error` / `skipped` / `queued` | 9 / 1 / 0 / 0 |
| `offers_mapped` / `queued` | 100 / 0 |
| `model_calls` (incluye reintentos) | 13 |
| Tokens entrada / salida | 72.425 / 8.669 |
| Coste estimado | **0,045570 €** |
| Latencia p50 / p95 | 9.196 / 13.675 ms |
| Reconciliación | ok (descripciones y ofertas) |

- El `degraded` es comportamiento fail-soft esperado: una fila devolvió
  `invalid_extraction: contract: missing_evidence` tras los reintentos y el
  resto siguió; las 100 ofertas quedaron mapeadas y la reconciliación cuadra.
- Se usaron 10 descripciones reales repetidas en 100 ofertas para respetar el
  techo de T-04 (≤ 0,05 €); 100 descripciones únicas con 70B costarían ~0,34 €.
  El smoke valida el endpoint real, dedup, validación, reintentos, mapas y
  métricas; la medición de volumen completo queda para T-08.
- Coste medido en `usage` con precios de lista; factura real `[NO VERIFICADO]`.

## Límites

- La integración Spark real de `ensure_version` y del resto de MERGEs no se
  ejecutó en local (Spark local no arrancó en este entorno); queda cubierta por
  tests puros y `[NO VERIFICADO]` hasta T-05/T-08 en Databricks.
- `prompt_v6` no se ha medido sobre el gold set; la calidad absoluta sigue
  `[NO VERIFICADO]` hasta T-12.
- El smoke real ejecutó 10 descripciones únicas (13 llamadas con reintentos),
  no 100 descripciones únicas, por el techo de coste de la tarea.
