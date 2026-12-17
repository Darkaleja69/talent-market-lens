# Verificación independiente — T-02 ajuste (`ai_usage`, `prompt_v5`, `max_tokens`, re-puntuación offline)

- **Worktree:** `C:\Users\aleja\Documents\talent-market-lens-013`
- **Rama:** `spec/013-governed-ai-extraction`
- **Fecha:** 2026-12-14
- **Verificador:** subagente `verifier` en contexto fresco
- **Alcance:** diff contra `HEAD` (`f599e83`) más ficheros sin seguimiento:
  `databricks_notebooks/ai_extraction/{normalize.py,contract.py,bakeoff.py,prompt_v5.md}`,
  `databricks_notebooks/tests/test_ai_{bakeoff,contract,labeling,validation}.py`,
  `specs/013-Governed-AI-Extraction/evidence/{run_bakeoff.py,rescore_bakeoff.py,t02-bakeoff-rescore-v4.md,t02-prompt-v5.md,t02-labeling-guide.md}`
  y lectura de las etiquetas/crudos locales fuera del repositorio.
- **Condiciones:** sin red, navegador ni credenciales; solo lectura de artefactos
  locales; no se modificó código, etiquetas, `thresholds_v1.json`, `spec.md`,
  `plan.md` ni ningún fichero salvo este informe. Sin descripciones, títulos,
  empresas, evidencias literales ni PII en este informe.

## Veredicto

**APTA.** Primera ronda: **APTA CON CAMBIOS** por dos `MENOR` de cobertura de
tests (H-01 y H-02); ambos cerrados por el implementador y confirmados en
«Confirmación H-01/H-02». No hay `BLOQUEANTE`, `MAYOR` ni `MENOR` abiertos. El
diff es coherente con el alcance pedido, los **163 tests** indicados pasan
(160 en la primera ronda + 3 nuevos), `contract --check` y
`convergence --check` salen con 0, `git diff --check HEAD` sale con 0, la
corrección de `ai_usage` es la esperada, `prompt_v5` es candidato no activo y la
re-puntuación offline se reproduce exactamente (90/90, 984/43/939, evidencia
95.6 %, alucinación 4.4 %, `passed=false` con 10 incumplimientos). Quedan dos
`INFORMATIVO` (H-03 y H-04), sin acción obligatoria.

## Criterio por criterio

| # | Criterio | Resultado | Evidencia |
|---|---|---|---|
| 1 | **Alcance** | **CUMPLE** | `git status --short`: 9 modificados (`bakeoff.py`, `contract.py`, `normalize.py`, `test_ai_{bakeoff,contract,labeling,validation}.py`, `evidence/run_bakeoff.py`, `evidence/t02-labeling-guide.md`) + 4 sin seguimiento (`ai_extraction/prompt_v5.md`, `evidence/rescore_bakeoff.py`, `evidence/t02-bakeoff-rescore-v4.md`, `evidence/t02-prompt-v5.md`). `git diff --name-only HEAD -- specs/.../spec.md specs/.../plan.md databricks_notebooks/ai_extraction/thresholds_v1.json specs/.../evidence/t02-silver-manifest.jsonl` vacío; sin etiquetas, crudos, logs ni artefactos raros en el repo; `__pycache__` ignorado. Diff funcional pequeño (~20 líneas en 3 módulos de lógica + `run_bakeoff.py`). Escaneo de líneas añadidas + untracked: 0 emails, 0 teléfonos, 0 tokens/PAT/Bearer/JWT; los fixtures sintéticos con `a@b.com`/`+34 600 123 456` de los tests son preexistentes y no se añadieron aquí. |
| 2 | **Corrección `ai_usage`** | **CUMPLE** (H-01 cerrado) | `normalize.py:667-682`: con `uses=false` y `type` normalizado `unknown`, `uses_value` pasa a `None` (`:674-675`); `uses=false, type="none"` conserva `False`; `uses=true` con `build`/`use`/`govern` conserva `True` (verificado también a mano con alias `Unknown`, `n/a`, `None`, `bogus`, `none`, `None`, `ninguno`). `validate.py:563-564,576-577,684-695`: con `uses=false, type="unknown", e=null, r="not mentioned"` queda `abstained`, `errors=[]`, sin `missing_evidence`, normalizado con `uses=None`; sin `r` falla `missing_reason`; `uses=false, type="none"` exige evidencia (`missing_evidence`) y con evidencia exacta queda `ok` con `uses=False`. Tests nuevos en `test_ai_validation.py:193-263` y `test_ai_labeling.py:178-190`. Observación H-01: el test de `uses=true` solo cubre `build` (`:207-211`), no `use`/`govern` (comportamiento verificado manualmente). |
| 3 | **Prompt v5** | **CUMPLE con H-03 `INFORMATIVO`** | `contract.PROMPT_VERSION == "v1"` y `PROMPT_PATH` v1 (`contract.py:13,20`); `PROMPT_CANDIDATES` incluye v5 (`contract.py:27`). `prompt_v5.md:3-4` declara `prompt_version: v5` y `schema_version: v1`; reglas **1–17 idénticas** a `prompt_v4.md` y reglas 19–20 iguales (comparación automática de bloques: 17/17 iguales; SYSTEM v5 prefijo idéntico a v4 hasta la regla 18; USER idéntico). Regla 18 (`:68-75`) con `uses=null`, `type="unknown"`, `e=null`, `r="not mentioned"`, `uses=false` solo con `type="none"`; regla 21 (`:82-91`) skills exhaustivas, canónicas, sin soft skills, una entrada por skill, `e` exacta ≤120; regla 22 (`:92-95`) cita literal exacta ≤120 y abstención si no existe; regla 23 (`:96-100`) autocomprobación final de `e`, `r`, arrays sin `r` y sin campos extra. `load_candidate("v5")` y `bakeoff.load_prompt("v5")` funcionan y construyen mensajes con delimitadores. `bakeoff.py:15,190-195`: `PROMPT_CHOICES` incluye v5, `resolve_prompts("v5")==["v5"]` y `both` sigue `["v1","v4"]`. Tests en `test_ai_contract.py:315-369` y `test_ai_bakeoff.py:452,455-464`. |
| 4 | **`max_tokens` configurable** | **CUMPLE** (H-02 cerrado) | `bakeoff.request_body` acepta `max_tokens=1200` (`bakeoff.py:220-244`) y lo pone en el body (`:231`); test `test_ai_bakeoff.py:66-72`. `run_bakeoff.py`: `--max-tokens` default 1200 (`:505`), valida `>=1` devolviendo 2 (`:517-519`; comprobado a mano con `0` y `-5`: rc 2), lo pasa a `_call_one` (`:353,367`), a `_call_json` (`:266,291`) y al body (`:563-571`), y lo guarda en `meta`/`metrics.json` (`:478,637`) y en el informe (`:424`); test de `_call_json` (`test_ai_bakeoff.py:428-445`), parser (`:448-452`) e informe/métricas (`:270-317`). Fallback por capacidad y reintentos 429 no cambian en el diff (tests `:247-267,320-349` en verde). Observación H-02: no hay test de la rama `--max-tokens < 1` ni de la conexión `main()` → `meta`. |
| 5 | **Re-puntuación offline `v4/70b`** | **CUMPLE** | Ejecutado `rescore_bakeoff.py --prompt v4 --model 70b --report <temp>` sin red: `samples=90`, `predictions_matched=90`, `missing=0`, `raw_error_files=0`, `values_extracted=984`, `values_with_invalid_evidence=43`, `values_accepted=939`, `evidence_valid_rate=0.9563008130081301` (=941/984), `hallucination_rate=0.04369918699186992` (=43/984), `schema=0.9777777777777777`, `skills_f1=0.27961579509071505`, `skills_must_f1=0.2661654135338346`, `seniority=0.6555555555555556`, `years=0.9565217391304348`, `education=0.8333333333333334`, `contract=0.5`, `ai_usage=0.7666666666666667`, `salary=0.9444444444444444`, `languages_f1=0.5`, `benefits_f1=0.5748218527315915`, `coverage=0.9777777777777777`, `abstention=0.0`, `p50=12711.19 ms`, `p95=61208.36 ms`, `cost_per_1000=2.96149`, `passed=false` con **10** fallos (schema, evidencia, alucinación, skills, must, seniority, education, languages, benefits, ai_usage). Coincide con `evidence/t02-bakeoff-rescore-v4.md` y con la columna base de `evidence/t02-metrics.json` (90/90, 1014 valores, 73 inválidos, 939 aceptados, evidencia 0.928008, alucinación 0.071992). Reconstrucción de la normalización anterior en script temporal: **1014/73/939** y mismas métricas base; hay 30 crudos `v4/70b` con `uses=false` + `type=unknown` (más 1 ya con `uses=None`), 2 JSON inválidos, coste 0.26653426 € en 90 llamadas. Todos los demás campos de la tabla no cambian; `thresholds_v1.json` sin cambios. |
| 6 | **Etiquetas locales** | **CUMPLE** | Validación de las 150 etiquetas con `labeling.validate_expected`: **150/150 `ok`** (90 `dev` + 60 `test`), **0 errores**, **0 PII** en valores/evidencias/razones (`validate.find_pii`), `labeler="model:deepseek-v4-pro"` en 150/150, `draft=true` en 150/150; 150/150 `sample_id` presentes en `t02-silver-manifest.jsonl` y `description_hash` coincide en 150/150. SHA-256 actuales: `t02-labels-dev.jsonl` = `B7B8D91DFDD5F9306E80293B3DB18B6BFC481BC37F583E494428C9914F4AD5E4` (784367 bytes, mtime 14/12/2026 18:05:05) y `t02-labels-test.jsonl` = `00C583DE6467EB1DAFCBF576E6C99A7297A21F0782AD5E1300EF83B504FEC45B` (396762 bytes, mtime 13/12/2026 23:20:12), idénticos antes y después de ejecutar la re-puntuación (sin red) y las comprobaciones. Patrones `ai_usage` en etiquetas: `dev` 43 `(True,build)`, 12 `(True,use)`, 35 `(None,unknown)`; `test` 20 `(True,build)`, 4 `(True,use)`, 36 `(None,unknown)`; ninguna `uses=false`. `t02-silver-labels.md` y `t02-spotcheck.md` coherentes (150/150 `ok`, 0 PII, `labeler`/`draft` intactos). |
| 7 | **Documentación** | **CUMPLE con H-04 `INFORMATIVO`** | `t02-prompt-v5.md` y `t02-bakeoff-rescore-v4.md` sin descripciones, títulos, empresas, evidencias literales ni PII; sus cifras y afirmaciones coinciden con el código y los resultados reproducidos. `t02-labeling-guide.md:155-169` corregida: `uses=null`/`type="unknown"`/`e=null`/`r="not mentioned"` si no se menciona IA, `uses=false` solo con `type="none"`, y nota de compatibilidad con `normalize.py`. No hay contradicción activa: `PROMPT_VERSION=v1`, `prompt_v1.md` no prescribe `uses=false` y `labeling.py:68-73` habla de `unknown`/booleano nulo. Los candidatos históricos `prompt_v2.md`, `prompt_v3.md` y `prompt_v4.md` conservan redacción antigua `uses=false`/`type="unknown"` (v4 es la línea base del bake-off y del rescore); no son el prompt activo y v5 los reemplaza como candidato. |
| 8 | **Comandos** | **CUMPLE** | Ver sección «Resultado exacto de los comandos»: 160 tests pasados, `contract --check` rc 0 con `prompt_candidates: [v1,v2,v3,v4,v5]`, `convergence --check` rc 0 (14/14 RF), `git diff --check HEAD` rc 0 (solo avisos LF→CRLF). |

## Hallazgos del diff

| ID | Severidad | Hallazgo y evidencia | Corrección propuesta |
|---|---|---|---|
| H-01 | **MENOR (cerrado)** | `databricks_notebooks/tests/test_ai_validation.py:207-211`: el test de `normalize_extraction` con `uses=true` solo ejercita `type="build"`; el criterio 2 pedía «`uses=true` con build/use/govern conserva true» y los tests no cubren `use` ni `govern`. Comprobado a mano en script temporal que los tres conservan `True` con el código actual. | Añadir dos aserciones (o parametrizar `("build","use","govern")`) en `test_ai_usage_abstention_normalization_is_canonical`; no requiere cambio de lógica. |
| H-02 | **MENOR (cerrado)** | `specs/013-Governed-AI-Extraction/evidence/run_bakeoff.py:517-519`: la nueva rama de validación `--max-tokens < 1` no tiene test; tampoco hay test de la conexión `main()` → `_call_one`/`meta` (`:563-571,637`). Los tests existentes cubren parser default/override (`test_ai_bakeoff.py:448-452`), envío en el body (`:428-445`), `_write_report`/`_write_metrics` (`:270-317`) y fallback/429. Verificado a mano: `main(["--max-tokens","0"])` y `["--max-tokens","-5"]` devuelven rc 2. | Añadir en `test_ai_bakeoff.py` un test que ejecute `run_bakeoff.main(["--max-tokens","0"])` y espere 2 (no llega a red), y opcionalmente un dry-run de `main` con ficheros temporales fuera del repo comprobando `max_tokens` en `metrics.json` y en el informe. No requiere cambio de lógica. |
| H-03 | **INFORMATIVO** | `databricks_notebooks/tests/test_ai_contract.py:315-365`: el test de v5 comprueba que el SYSTEM empieza por el de v1 y menciona una frase de la regla 17, pero no bloquea las reglas 13–16 frente a v4; verificado independientemente con comparación de bloques (reglas 1–17 y 19–20 idénticas). | Opcional: añadir una aserción de igualdad del prefijo de `prompt_v5` con `prompt_v4` hasta la regla 18. |
| H-04 | **INFORMATIVO** | `specs/013-Governed-AI-Extraction/evidence/t02-metrics.json` es el artefacto histórico del bake-off anterior al cambio y no contiene `max_tokens`; `run_bakeoff.py:478` lo añadirá en futuras ejecuciones con fallback a 1200. No debe regenerarse el artefacto oficial por este cambio. Los candidatos históricos `prompt_v2/v3/v4.md` mantienen la redacción antigua de `ai_usage` (ver criterio 7). | Ninguna acción obligatoria; si se re-ejecuta el bake-off, el nuevo `metrics.json` llevará `max_tokens`. |

## Cambios de los que debo enterarme

- **Contrato de normalización de `ai_usage`:** cambia la semántica para toda extracción con `uses=false` y `type` normalizado `unknown`: pasa a `uses=None` (abstención) y deja de exigir evidencia; `uses=false` solo sobrevive con `type="none"`. Afecta a futuras validaciones y a la re-puntuación de respuestas crudas; no cambia etiquetas ni umbrales.
- **Nuevo candidato `prompt_v5` no activo:** `PROMPT_VERSION` sigue `v1`, `PROMPT_PATH` sigue `prompt_v1.md` y `MODEL` sigue `gpt-oss-20b`; `thresholds_v1.json`, `schema_v1.json`, `spec.md` y `plan.md` no cambian. `prompt_v5.md` es un fichero nuevo que debe entrar en el commit atómico (si falta, `load_candidate("v5")` y los tests fallan).
- **`max_tokens` configurable en el bake-off:** default 1200 conservado en `request_body`, `_call_json`, `_call_one` y CLI; el nuevo flag se propaga a la petición y queda registrado en `meta`/`metrics.json` e informe. Fallback de capacidad, 429 y reintentos no se tocan.
- **Re-puntuación offline:** la mejora de evidencia/alucinación (95.6 % / 4.4 %) no cambia el resto de métricas ni convierte a `v4/70b` en ganador: `passed=false` con 10 umbrales incumplidos; `test` no se ejecuta; no se congela prompt/modelo; el coste/latencia son los mismos.
- **Etiquetas locales:** las 150 siguen siendo silver (`labeler="model:deepseek-v4-pro"`, `draft=true`), ya usaban `uses=null` y coinciden con el manifiesto; no se tocaron durante la verificación (hashes idénticos antes/después).

## Fallos y riesgos

- **Hechos verificados:** alcance limpio y sin secretos/PII/descripciones; tests indicados 160/160; `contract --check` y `convergence --check` en 0; `git diff --check` en 0; corrección `ai_usage` en normalización y validación con sus casos límite; `prompt_v5` candidato no activo con reglas 1–17 intactas y USER idéntico; `max_tokens` propagado y validado; re-puntuación offline reproducida exactamente (incluida la reconstrucción «antes» 1014/73); 150/150 etiquetas válidas sin PII y manifiesto coherente.
- **Suposiciones/limitaciones:** no se ha ejecutado ningún bake-off nuevo con `prompt_v5` ni con `--max-tokens` distinto de 1200, así que la calidad de v5 y el efecto de ampliar `max_tokens` son `[NO VERIFICADO]`; la factura real sigue `[NO VERIFICADO]`.
- **Riesgo bajo:** H-01/H-02 son huecos de tests, no defectos funcionales; añadir esos tests es barato y deja cerrada la evidencia de aceptación. No hay riesgo de regresión observado en los tests ejecutados.

## Qué no se pudo comprobar

- `[NO VERIFICADO]` La calidad real de `prompt_v5` y el efecto de `max_tokens` mayor: requerirían llamadas reales a los endpoints (fuera de alcance, sin red y sin gasto).
- `[NO VERIFICADO]` La factura real de Databricks/OpenCode Go y los precios por DBU (sin red/credenciales).
- `[NO VERIFICADO]` Que el archivo local de etiquetas no se modificara *antes* de esta verificación: se comprobó mtime (14/12/2026 18:05:05 `dev`, 13/12/2026 23:20:12 `test`), que los hashes SHA-256 no cambiaron durante las comprobaciones y que `description_hash` coincide con el manifiesto versionado; no hay snapshot previo versionado del binario local.
- `[NO VERIFICADO]` La suite completa `python -m pytest databricks_notebooks/tests -q`: solo se ejecutaron los 8 ficheros indicados en el alcance, como pide la tarea.
- `[NO VERIFICADO]` Detección fiable de nombres propios (fuera de alcance, documentado).

## Resultado exacto de los comandos

```text
python -m pytest databricks_notebooks/tests/test_ai_contract.py databricks_notebooks/tests/test_ai_validation.py databricks_notebooks/tests/test_ai_labeling.py databricks_notebooks/tests/test_ai_eval.py databricks_notebooks/tests/test_ai_spotcheck.py databricks_notebooks/tests/test_ai_bakeoff.py databricks_notebooks/tests/test_ai_security.py databricks_notebooks/tests/test_ai_docs.py -q
........................................................................ [ 45%]
........................................................................ [ 90%]
................                                                         [100%]
160 passed in 2.16s
```

```text
python databricks_notebooks/ai_extraction/cli.py contract --check
Contrato válido: prompt v1, esquema v1, modelo gpt-oss-20b.
{ ... "prompt_version": "v1", "schema_version": "v1", "model": "gpt-oss-20b",
  "prompt_candidates": ["v1", "v2", "v3", "v4", "v5"], "errors": [] }
exit=0
```

```text
python databricks_notebooks/ai_extraction/cli.py convergence --check specs/013-Governed-AI-Extraction/convergence.md
{
  "path": "specs/013-Governed-AI-Extraction/convergence.md",
  "rows": 14,
  "missing": [],
  "invalid": [],
  "by_status": {"En curso": 4, "Verde": 1, "Pendiente": 9},
  "require_green": false,
  "ok": true
}
Convergencia completa: 14/14 RF con estado y evidencia.
exit=0
```

```text
git diff --check HEAD
exit=0
```

(Solo avisos de Git de conversión LF→CRLF en los 9 ficheros modificados; sin
errores de whitespace.)

```text
python specs/013-Governed-AI-Extraction/evidence/rescore_bakeoff.py --prompt v4 --model 70b --report <temp>
combo=v4/70b samples=90 predictions_matched=90 missing=0 raw_error_files=0
values_extracted=984 values_with_invalid_evidence=43 values_accepted=939
evidence_valid_rate=0.9563008130081301 hallucination_rate=0.04369918699186992
schema_valid_rate=0.9777777777777777 passed=false failures=10
exit=0
```

```text
Validación local de etiquetas (script de solo lectura):
manifest_rows=150 total=150 split_counts={'dev': 90, 'test': 60}
status_counts={'ok': 150} errors_total=0 pii_total=0
labeler_bad=0 draft_bad=0 missing_manifest=0 hash_mismatch=0
```

## Alcance exacto del commit atómico

El commit atómico de esta tarea debe incluir estos **14 ficheros** (9
modificados + 4 nuevos de código/evidencia + este informe del verificador):

1. `databricks_notebooks/ai_extraction/bakeoff.py` (M)
2. `databricks_notebooks/ai_extraction/contract.py` (M)
3. `databricks_notebooks/ai_extraction/normalize.py` (M)
4. `databricks_notebooks/ai_extraction/prompt_v5.md` (nuevo)
5. `databricks_notebooks/tests/test_ai_bakeoff.py` (M)
6. `databricks_notebooks/tests/test_ai_contract.py` (M)
7. `databricks_notebooks/tests/test_ai_labeling.py` (M)
8. `databricks_notebooks/tests/test_ai_validation.py` (M)
9. `specs/013-Governed-AI-Extraction/evidence/run_bakeoff.py` (M)
10. `specs/013-Governed-AI-Extraction/evidence/rescore_bakeoff.py` (nuevo)
11. `specs/013-Governed-AI-Extraction/evidence/t02-bakeoff-rescore-v4.md` (nuevo)
12. `specs/013-Governed-AI-Extraction/evidence/t02-prompt-v5.md` (nuevo)
13. `specs/013-Governed-AI-Extraction/evidence/t02-labeling-guide.md` (M)
14. `specs/013-Governed-AI-Extraction/verifier-T-02-adjust.md` (nuevo, este informe)

Si se cierran H-01/H-02 antes del commit, los cambios quedan dentro de los
ficheros 5 y 8 (misma lista). **Excluidos:** etiquetas locales y crudos fuera del
repositorio (`...-local-data\`), `rescore-v4-70b.json` local, scripts temporales
de verificación, `__pycache__`, `thresholds_v1.json`, `spec.md`, `plan.md` y
`evidence/t02-silver-manifest.jsonl` (sin cambios).

## Confirmación H-01/H-02

> Segunda ronda (2026-12-14), tras el cierre de H-01 y H-02 por el
> implementador. Solo se revisaron los cambios nuevos en
> `databricks_notebooks/tests/test_ai_validation.py` y
> `databricks_notebooks/tests/test_ai_bakeoff.py`; sin cambios de lógica,
> evidencias, umbrales, etiquetas ni `spec.md`/`plan.md`. Sin red y sin
> modificar código.

**Veredicto final: APTA.** Sin `BLOQUEANTE`, `MAYOR` ni `MENOR` abiertos.

- **H-01 cerrado:** `test_ai_validation.py:207-222` parametriza ahora
  `for usage_type in ("build", "use", "govern")` y comprueba que
  `uses=true` conserva `True` y el `type` correspondiente en los tres casos.
  El test pasa.
- **H-02 cerrado:** `test_ai_bakeoff.py:448-501` añade
  `test_script_main_rejects_non_positive_max_tokens` (parametrizado con
  `0` y `-5`, espera código 2 sin red ni autenticación) y
  `test_script_main_dry_run_records_max_tokens` (dry-run de `main` con
  ficheros temporales fuera del repo, `--max-tokens 2400`, comprueba
  `metrics.json["max_tokens"] == 2400` y `max_tokens: 2400` en el informe).
  Ambos pasan.
- **Comandos:** `python -m pytest` sobre los 8 ficheros de IA:
  **163 passed in 2.22s** (antes 160). `git diff --check HEAD`: **exit 0**
  (solo avisos LF→CRLF de Git). Sin cambios en `thresholds_v1.json`,
  `spec.md`, `plan.md`, etiquetas locales ni manifiesto.
- **Riesgo residual:** ninguno funcional; la calidad real de `prompt_v5` y la
  factura real siguen `[NO VERIFICADO]` (sin red, fuera de alcance).

### Alcance exacto del commit atómico (final, 14 ficheros)

1. `databricks_notebooks/ai_extraction/bakeoff.py` (M)
2. `databricks_notebooks/ai_extraction/contract.py` (M)
3. `databricks_notebooks/ai_extraction/normalize.py` (M)
4. `databricks_notebooks/ai_extraction/prompt_v5.md` (nuevo)
5. `databricks_notebooks/tests/test_ai_bakeoff.py` (M, incluye H-02)
6. `databricks_notebooks/tests/test_ai_contract.py` (M)
7. `databricks_notebooks/tests/test_ai_labeling.py` (M)
8. `databricks_notebooks/tests/test_ai_validation.py` (M, incluye H-01)
9. `specs/013-Governed-AI-Extraction/evidence/run_bakeoff.py` (M)
10. `specs/013-Governed-AI-Extraction/evidence/rescore_bakeoff.py` (nuevo)
11. `specs/013-Governed-AI-Extraction/evidence/t02-bakeoff-rescore-v4.md` (nuevo)
12. `specs/013-Governed-AI-Extraction/evidence/t02-prompt-v5.md` (nuevo)
13. `specs/013-Governed-AI-Extraction/evidence/t02-labeling-guide.md` (M)
14. `specs/013-Governed-AI-Extraction/verifier-T-02-adjust.md` (nuevo, este informe)

Excluidos: etiquetas y crudos locales fuera del repositorio, `rescore-v4-70b.json`
local, scripts temporales, `__pycache__`, `thresholds_v1.json`, `spec.md`,
`plan.md` y `evidence/t02-silver-manifest.jsonl` (sin cambios).

