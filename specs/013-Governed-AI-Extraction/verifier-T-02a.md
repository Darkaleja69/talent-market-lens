# Verificación independiente — T-02a (etiquetas silver)

- **Worktree:** `C:\Users\aleja\Documents\talent-market-lens-013`
- **Rama:** `spec/013-governed-ai-extraction`
- **Fecha:** 2026-12-13
- **Alcance:** diff contra `HEAD` + ficheros sin seguimiento; spec/plan/tasks; evidencia T-02; `labeling.py`; `test_ai_labeling.py`; smoke local de 3 etiquetas.
- **Sin red, sin navegador, sin credenciales y sin modificar código.**

## Veredicto

**APTA CON CAMBIOS.**

No hay `BLOQUEANTE`. La lógica pura, el prompt, el parser, la validación con el validador de producción, la estimación de coste, el manifiesto y las 3 etiquetas del smoke son correctos. El diff **no está listo para un commit atómico completo de T-02a tal como está**: quedan contradicciones documentales (`MAYOR`) y una laguna en la definición de `version_id`/T-04 que deben cerrarse antes de congelar el método. El bloque de código + tests + smoke sí está listo.

## Criterio por criterio (EARS)

| # | Criterio | Resultado | Evidencia |
|---|---|---|---|
| 1 | Etiquetas **silver** (no gold humano) con DeepSeek V4 Pro, `labeler="model:deepseek-v4-pro"`, `draft=true`, validadas con contrato v1 | **CUMPLE** | `spec.md:99-104,226-235`; `plan.md:184-193`; `tasks.md:93-112`; `t02-silver-labels.md:3-11`; smoke local |
| 2 | Spot-check humano de **12 ofertas** estratificadas (6 dev / 6 test) | **CUMPLE en documentación**; ejecución pendiente | `spec.md:230-232`; `plan.md:192-194`; `tasks.md:96-98`; `t02-silver-labels.md:103-106` |
| 3 | Bake-off **2 prompts × 2 modelos** sobre 90 `dev`: `prompt_v1`, `prompt_v4`, `databricks-gpt-oss-20b`, `databricks-meta-llama-3-3-70b-instruct` | **CUMPLE en spec/plan/tasks; PARCIAL en evidencia** | `spec.md:235-236`; `plan.md:203-210`; `tasks.md:115-121`; contradicción en `t02-bakeoff-plan.md:13-19,85-87` (H-01) |
| 4 | Umbrales provisionales en `thresholds_v1.json`; absolutos `[NO VERIFICADO]` hasta spot-check/T-12 | **CUMPLE en spec/plan/tasks; PARCIAL en evidencia** | `spec.md:240-247,489-494`; `plan.md:207-221`; `t02-bakeoff-plan.md:70` aún dice "definitivos" (H-01) |
| 5 | Coste: ~0,50 € aprobados, extrapolación 0,8–0,9 €, fuera del techo de Databricks, dentro de T-02 (1–2 €) | **CUMPLE en plan/tasks/silver; PARCIAL en spec/docs/costs** | `plan.md:188-193,299`; `tasks.md:138-141`; `t02-silver-labels.md:121-126,180-184`; H-04/H-07 |
| 6 | Cambio a `version_id` + `ops.ai_extraction_versions` en T-05/T-06, sin perder caché ni auditoría | **CUMPLE en presencia; PARCIAL en definición** | `spec.md:123-126,187-188,293-294,333-335`; `plan.md:37-41,348-357`; `tasks.md:193-210,225-231`; H-03 |
| 7 | Smoke de 3 etiquetas locales válido, evidencia subcadena, PII y manifiesto | **CUMPLE** | `t02-silver-labels.md:153-184`; validación independiente (abajo) |
| 8 | Tests del componente afectado | **CUMPLE en IA**; suite completa `[NO VERIFICADO]` | 19 tests nuevos; 132 tests de IA; suite completa agotó 20 min (H-17) |
| 9 | Sin secretos, tokens ni PII versionados | **CUMPLE** | grep del diff/untracked; manifiesto sin textos; fixtures de test sintéticos |
| 10 | Cambios limitados a lo pedido y constitución (stdlib, lógica separada, idioma, persistencia) | **CUMPLE** | `git status`; `labeling.py` puro; tests; mensajes de usuario en español |

## Hallazgos del diff

| ID | Severidad | Hallazgo y evidencia | Corrección propuesta |
|---|---|---|---|
| H-01 | **MAYOR** | `t02-bakeoff-plan.md:13-19` sigue describiendo variantes A/B/C; `:85-87` calcula 270+270 llamadas y 0,61 €; `:70` dice "umbrales definitivos". Contradice el 2×2 `v1`/`v4`, 360 llamadas, ~0,4 € y umbrales provisionales de `plan.md:203-210` y `tasks.md:115-121`. | Reescribir esas secciones con `prompt_v1`/`prompt_v4`, 180+180 llamadas, coste recalculado y umbrales provisionales/`[NO VERIFICADO]`. |
| H-02 | **MAYOR** | `tasks.md:143` dice "v2/v3/v4 se descartan"; `tasks.md:115` y `plan.md:167` usan `prompt_v4` como candidato y `contract.py:18-25` lo expone. `t02-pilot.md:132` propone v4 como acción. | Dejar "v2/v3 se descartan; v4 (v1 + anexo) es candidato" y alinear la nota del piloto. |
| H-03 | **MAYOR** | `version_id` se introduce en `spec.md:123-126,187-188` y `plan.md:348-357`, pero no se define cómo se genera/deduplica (hash determinista o unique + upsert), y T-04 (`tasks.md:161-180`) no menciona `version_id`. Riesgo: versión nueva por run, cache miss y re-extracción. | Fijar `version_id` determinista o unique `(prompt_version, schema_version, model, prompt_hash, schema_hash)` con upsert; añadir `version_id` a T-04 y a su test de idempotencia. |
| H-04 | **MAYOR** | `docs/costs.md:374-378` sigue diciendo "90 etiquetas humanas" y T-02 0 €; `evidence.md:46-52,121` dice "3 prompts × 2 modelos" y T-02 0 €; `convergence.md:20` dice "faltan 90 etiquetas humanas". El smoke gastó ~0,019410 USD (~0,018 €) y no está en el registro. | Actualizar a silver/2×2, registrar el smoke como OpenCode Go (fuera de Databricks) y corregir el estado/notas. |
| H-05 | **MENOR** | `labeling.py:46-50` dice que `r` es obligatorio "whenever a value is null or unknown", sin acotar a los seis bloques superiores. `skills[].must=null` o `languages[].level="unknown"` podrían recibir un `r` que el schema cerrado rechaza (`schema_v1.json:63-105`). | Decir "solo los seis bloques de nivel superior; los arrays no llevan `r`"; añadir test con `must=null`/`level=unknown` sin `r`. |
| H-06 | **MENOR** | `t02-labeling-guide.md:100` pide `r="level not stated"` en un item de languages y `:116` pide `canonical=false` en skills; ninguno existe en el schema cerrado. `labeling.py:180-191` ya elimina `canonical` de las etiquetas silver, pero un humano que siga la guía fallaría la validación. | Quitar `canonical=false`; aclarar que los items de array no llevan `r` y que `canonical` es interno del normalizador. |
| H-07 | **MENOR** | `spec.md:10,266` dicen ~0,50 €; `spec.md:508`, `plan.md:188,299`, `tasks.md:138-141` y `t02-silver-labels.md:121-126` hablan de 0,5–0,9 € (aprobado 0,5; extrapolación 0,8–0,9). | Unificar "aprobado ~0,5 €; extrapolación 0,8–0,9 €; dentro del techo de T-02 1–2 €". |
| H-08 | **MENOR** | `spec.md:230`, `plan.md:205`, `t02-silver-labels.md:31` y `t02-bakeoff-plan.md:6` citan `GPT-OSS-120B`/70B para la no-circularidad y omiten el 20B evaluado; el etiquetador es DeepSeek. | Simplificar: "el etiquetador es DeepSeek; ninguno de los modelos evaluados (GPT-OSS-20B, Llama 3.3 70B) generó las etiquetas". El 120B no entra por truncamiento, no por circularidad. |
| H-09 | **MENOR** | `make_model_labels.py:212-268,427-463` no salta etiquetas existentes: un reintento de las 150 vuelve a etiquetar todas y puede duplicar el coste. | Añadir `--skip-existing` o leer etiquetas/manifiesto `ok` y omitir; documentar el coste de un reintento. |
| H-10 | **MENOR** | `make_model_labels.py:219-230`: los reintentos de CLI son inmediatos, sin backoff; con concurrencia 4 y rate limits puede agotar los 3 intentos. | Backoff acotado con jitter o bajar la concurrencia por defecto; documentar. |
| H-11 | **MENOR** | `make_model_labels.py:287-325,328-341`: `_merge_manifest` conserva campos arbitrarios de filas antiguas; las etiquetas/manifiesto no guardan `schema_version` ni versión del prompt de etiquetado. | Whitelist de campos del manifiesto y añadir `schema_version`/`labeling_prompt_version` a etiqueta y manifiesto. |
| H-12 | **MENOR** | `labeling.py:129-135` y `prompt.py:17-22`: solo se neutralizan `<job_description>`/`<job_metadata>`; `<schema>`/`</schema>` no se escapan. | Escapar también los tags de schema o colocar el bloque de schema después de la descripción. |
| H-13 | **MENOR** | `make_model_labels.py:406-418`: `--output` puede ser igual a `--input` y sobrescribir el gold set local. | Rechazar `--output == --input`. |
| H-14 | **MENOR** | `labeling.py:172-177`: `_format_error` duplica el path en errores de schema (`root.skills[1].r: root.skills[1].r: field not allowed`). | No repetir el path si el mensaje ya empieza por él; test de formato. |
| H-15 | **INFORMATIVO** | `t02-silver-labels.md:111-113,155-158,176-184`: los tiempos 710/799,9 s, la pasada paralela 3/1/2 y la tarifa 0,66/1,98 no tienen artefacto versionado; el manifiesto solo prueba la pasada 1/1/2 y el coste estimado. | Marcar `[NO VERIFICADO]` o adjuntar log/fuente de la tarifa. |
| H-16 | **INFORMATIVO** | `t02-bakeoff-plan.md:40` sigue diciendo "draft o humanas"; `evidence.md:59-60` dice 113 tests (ahora 132 de IA). | Actualizar a silver y al conteo actual. |
| H-17 | **INFORMATIVO** | La suite completa `python -m pytest databricks_notebooks/tests -q` no terminó en 20 min (SIGTERM a 46 % + 27 puntos, sin resumen). Los tests de IA y el test nuevo sí pasan. | No declarar la suite completa en verde; ejecutarla con más tiempo o aislar los tests Spark. |
| H-18 | **INFORMATIVO** | El `find_pii` del proyecto marca como teléfono 9 dígitos de `job_id` y rachas de `description_hash` en el `t02-goldset.jsonl` antiguo; son identificadores/hashes, no datos de contacto. El manifiesto nuevo no tiene PII. | Ninguna acción; no confundir el falso positivo con PII. |

## Resultado exacto de los tests

- `python -m pytest databricks_notebooks/tests/test_ai_labeling.py -q`
  - **19 passed in 0.65s**.
- `python -m pytest databricks_notebooks/tests/test_ai_contract.py databricks_notebooks/tests/test_ai_validation.py databricks_notebooks/tests/test_ai_security.py databricks_notebooks/tests/test_ai_eval.py databricks_notebooks/tests/test_ai_cost.py databricks_notebooks/tests/test_ai_docs.py databricks_notebooks/tests/test_ai_labeling.py -q`
  - **132 passed in 6.70s**.
- `python -m pytest databricks_notebooks/tests -q`
  - Lanzada a las 18:45:57; **sin resumen final**. A los 20 min el proceso recibió SIGTERM con la salida en `46 %` + 27 puntos. No se puede afirmar que la suite completa esté en verde. La parte de IA afectada por T-02a sí pasó (132 tests).
- `git diff --check HEAD`
  - **exit 0** (sin errores de whitespace).
- **Artefactos huecos:** no hay `assert True`, tests vacíos, stubs, `TODO`/`FIXME`, imports inexistentes ni funciones de seguridad con retorno constante en los ficheros nuevos. El test nuevo cubre prompt, schema, delimitadores, parseo (cercas/JSON inválido), evidencia, `r`, PII y coste.

## Smoke de 3 etiquetas: validación independiente

Validé el fichero local `C:\Users\aleja\Documents\talent-market-lens-013-local-data\t02-labels-dev.jsonl` con `ai_extraction.labeling.validate_expected` y comprobaciones propias:

| `sample_id` | Estado | Intentos | Valores | Evidencias | `schema_valid` |
|---|---|---:|---:|---:|---|
| `linkedin-4488529527` | `ok` | 1 | 19/19 | 19 | true |
| `linkedin-4484522123` | `ok` | 1 | 29/29 | 29 | true |
| `linkedin-4477281264` | `ok` | 2 | 20/20 | 20 | true |

- Las 3 filas tienen `labeler="model:deepseek-v4-pro"` y `draft=true`.
- Las 68 evidencias son **≤120 caracteres** (máximo medido: 119) y **subcadenas normalizadas** de `description_clean`.
- `find_pii` no encuentra email ni teléfono en valores ni evidencias.
- El `expected` almacenado **no tiene `canonical`**; al revalidarlo sigue siendo `schema_valid=true`, `status=ok` y 0 errores.
- El `description_hash` calculado con SHA-256 coincide con las 3 filas del manifiesto.
- Estados e intentos del manifiesto coinciden con el fichero local; el coste estimado suma 0,01940994 USD (redondeado 0,019410 USD).

No copio descripciones, títulos ni evidencias al informe.

## Secretos y PII

- **No hay secretos, tokens, contraseñas, emails ni teléfonos reales** en el diff ni en los ficheros nuevos.
- `t02-silver-manifest.jsonl` solo tiene IDs, hash, `labeler`, modelo, variante, estado, intentos, tokens estimados y coste estimado; no tiene textos.
- Las descripciones y etiquetas completas viven solo en `...-local-data` (fuera del repo). `make_model_labels.py` rechaza escribir etiquetas dentro del repo (probado con `--output` apuntando al repo: exit 2 y no crea el fichero).
- El test nuevo usa email/teléfono **sintéticos** como fixtures; no son datos reales.
- La detección de nombres propios sigue `[NO VERIFICADO]`; el smoke solo prueba email/teléfono.

## Cambios de los que hay que enterarse

- `labeling.py` es un módulo **puro** dentro de `ai_extraction` (sin red/Spark); construye el prompt de etiquetado, parsea la respuesta y usa el validador de producción.
- Las etiquetas silver se guardan con el `expected` **normalizado**; el normalizador añade `canonical` a skills y `labeling.py` lo elimina antes de almacenar porque el schema v1 es cerrado.
- El validador de producción **repara evidencia** (ventana exacta ≤120) antes de aceptar; una etiqueta puede contener una cita reparada, no necesariamente el texto literal del modelo.
- El manifiesto se **fusiona por `sample_id`**; un smoke parcial no borra otras filas, pero una fila antigua con campos extra puede conservarse (H-11).
- El coste es **estimado** con `ceil(caracteres/4)` y la tarifa externa; no es coste medido de Databricks.
- La excepción `!t02-silver-manifest.jsonl` de `evidence/.gitignore` es estrecha: otros `*.jsonl` siguen ignorados (probado con `foo.jsonl` y `t02-labels-dev.jsonl`).

## Fallos y riesgos

**Verificados:**
- Las 3 etiquetas del smoke son válidas, con evidencia subcadena y sin PII de contacto.
- El manifiesto versionado no contiene textos.
- Los 19 tests nuevos y los 132 tests de IA pasan.
- El guard de escritura fuera del repo funciona; los errores de CLI (`--concurrency 0`, `--retries -1`, input inexistente, JSON inválido) devuelven exit 2 sin traza.
- `git diff --check` limpio.

**Riesgos:**
- La documentación del bake-off/costes está desalineada (H-01, H-04, H-07); el próximo implementador puede ejecutar 540 llamadas o dar los umbrales por definitivos.
- `version_id` sin regla de generación/idempotencia puede romper la caché (H-03).
- El run completo de 150 etiquetas puede duplicar coste si se reintenta sin `--skip-existing` (H-09) y puede sufrir rate limits sin backoff (H-10).
- El prompt puede inducir un `r` extra en arrays con `must=null`/`level=unknown` (H-05); el validador lo rechazaría, pero gastaría reintentos.

**Suposiciones no verificadas:** que las llamadas del smoke fueron realmente a DeepSeek V4 Pro, la tarifa de OpenCode Go, los tiempos y la pasada paralela.

## Qué no se pudo comprobar

- **Llamada real al modelo / procedencia DeepSeek:** no se usó red ni credenciales; el `labeler` es autodeclarado. `[NO VERIFICADO]`.
- **Coste real facturado por OpenCode Go:** solo estimación con tokens de caracteres y tarifa indicada. `[NO VERIFICADO]`.
- **Tiempos 710/799,9 s y pasada paralela 3/1/2:** no hay log versionado. `[NO VERIFICADO]`.
- **Suite completa de `databricks_notebooks/tests`:** no terminó en 20 min; SIGTERM sin resumen. `[NO VERIFICADO]`.
- **Nombres propios como PII:** el validador no los detecta. `[NO VERIFICADO]`.
- **Implementación de `version_id` en T-05/T-06:** aún no existe; solo se revisó la spec/tareas. `[NO VERIFICADO]`.
- **Integración Spark/Delta real:** fuera del alcance de T-02a y no verificada.

## Recomendación de commit (revisión inicial)

- **No hay `BLOQUEANTE`.**
- **No propongo el commit atómico completo de T-02a tal como está:** el bloque de código + tests + smoke está listo, pero el diff congela documentación contradictoria (H-01, H-02, H-04) y una definición incompleta de `version_id` (H-03).
- Antes de commitear: corregir H-01, H-02, H-03 y H-04 (solo docs/tasks; no requiere tocar la lógica), actualizar `docs/costs.md`/`evidence.md`/`convergence.md`, y repetir `git diff --check`. Los H-05 a H-14 pueden ir en el mismo commit documental o en un seguimiento acordado; H-09/H-10 conviene resolverlos antes de lanzar las 150.
- Si el orquestador decide separar, el commit de **código + tests + smoke** es seguro y verificable por sí solo; el commit documental debe corregir las contradicciones antes de cerrar T-02.

## Revisión de correcciones (T-02a)

> **Nota:** esta sección sustituye la recomendación de commit de la revisión inicial. El veredicto final es **APTA** y el diff completo está listo para el commit atómico.


- **Fecha:** 2026-12-13.
- **Alcance:** diff documental actualizado contra `HEAD` (10 ficheros modificados) y ficheros sin seguimiento. No se usó red ni se modificó código.
- **Lógica intacta:** `databricks_notebooks/ai_extraction/labeling.py` (17:24), `databricks_notebooks/tests/test_ai_labeling.py` (17:54), `evidence/make_model_labels.py` (18:07) y `evidence/t02-silver-manifest.jsonl` (18:40) no se tocaron; sus timestamps son anteriores a esta revisión y los tests siguen pasando.

### Veredicto final

**APTA.**

Los cuatro hallazgos `MAYOR` están cerrados y no queda ningún `BLOQUEANTE` ni `MAYOR`. El diff completo de T-02a (código + tests + smoke + documentación) está listo para un commit atómico. Los hallazgos nuevos son informativos o menores y no bloquean.

### H-01 a H-04

| ID | Estado | Evidencia |
|---|---|---|
| H-01 | **CERRADO** | `t02-bakeoff-plan.md:17-25` solo `prompt_v1`/`prompt_v4`; `:50-54` 90 `dev` × 2 × 2 = 360 llamadas y `test` 60; `:75-78` umbrales provisionales/absolutos `[NO VERIFICADO]`; `:91-98` coste 0,41 USD ≈ 0,38 € (~0,4 €); `:102-108` silver, spot-check 12 y circularidad. Ya no hay A/B/C, 270+270, 540 ni 0,61 €. |
| H-02 | **CERRADO** | `tasks.md:115-120,144-145`; `plan.md:167-171`; `spec.md:235-238`; `t02-pilot.md:93-105,126-138`; `contract.py:18-26`. v2/v3 descartados, v4 (v1 + anexo) candidato, el piloto de 3 no decide y el bake-off decide. No queda "v2/v3/v4 se descartan". |
| H-03 | **CERRADO** | `spec.md:123-130,191-194`; `plan.md:41,347-354`; `tasks.md:182-198` (T-04), `:205-226` (T-05) y `:240-248` (T-06). Fórmula `sha256(prompt_version|schema_version|model|prompt_hash|schema_hash)[:16]`, `MERGE` sobre la terna, T-04 la calcula una vez por run, T-05/T-06 la usan, `model` es el endpoint de producción y hay tests de misma terna, cambio de hash, cache hit y MERGE idempotente. |
| H-04 | **CERRADO** | `docs/costs.md:373-386`; `evidence.md:24-26,55-63,132-137`; `convergence.md:20`; `tasks.md:139-147`. Smoke 0,019410 USD ≈ 0,018 €; proyección 150 ~0,8–0,9 €; bake-off ~0,4 €; silver labels; sin "90 humanas", "3 prompts" ni T-02 a 0 €. |

### H-05 a H-17

| ID | Estado | Evidencia |
|---|---|---|
| H-05 | **CERRADO como MENOR documentado; no es MAYOR** | `labeling.py:46-50` conserva la redacción amplia, pero el schema cerrado (`schema_v1.json:63-105`) no declara `r` en arrays y el validador rechaza un `r` extra (probado con `must=null` + `r` → `invalid`); el smoke 3/3 no lo produjo. `t02-silver-labels.md:136-138` documenta el riesgo de reintento. No puede almacenar una etiqueta inválida. |
| H-06 | **CERRADO** | `t02-labeling-guide.md:100-104,118-119,184-190`: sin `r` en arrays y `canonical` interno, no en `expected`. |
| H-07 | **CERRADO** | `spec.md:10,273-274,515`; `plan.md:188,298`; `tasks.md:139-141`; `t02-silver-labels.md:149-152`: aprobado ~0,5 € y extrapolación 0,8–0,9 €. |
| H-08 | **CERRADO** | `spec.md:235-238`; `plan.md:205-207`; `t02-silver-labels.md:113-115`; `t02-bakeoff-plan.md:6-8`: etiquetador DeepSeek, ningún modelo evaluado generó las etiquetas, 120B fuera por truncamiento. |
| H-09/H-10 | **Documentados** | `t02-silver-labels.md:120-125`: sin `--skip-existing` y reintentos inmediatos; se indica cómo relanzar y el riesgo de coste/rate limit. |
| H-11 | **Documentado** | `t02-silver-labels.md:126-130`: campos del manifiesto y límite del `MERGE`. |
| H-12 | **Documentado** | `t02-silver-labels.md:131-133`: `<schema>` no se neutraliza; el esquema va antes y el validador rechaza. |
| H-13 | **Documentado** | `t02-silver-labels.md:134-135`: no usar `--output` igual a `--input`. |
| H-14 | **Documentado** | `t02-silver-labels.md:139-140`: paths duplicados en errores de schema, cosmético. |
| H-15 | **Documentado** | `t02-silver-labels.md:116-119,144-146,185-187,206-209`: tiempos, pasada paralela y tarifa marcados `[NO VERIFICADO]`. |
| H-16 | **Corregido** | `t02-bakeoff-plan.md:46` piloto de 3 silver; `evidence.md:59-71` 132 tests de IA. |
| H-17 | **Documentado** | `evidence.md:26`: 456 passed/5 skipped/56m 38s del implementador, con `[NO VERIFICADO]` independiente; el verificador la cortó a 20 min. |

H-18 (falsos positivos de `find_pii` en IDs/hashes) no requería documentación; el manifiesto nuevo sigue sin PII.

### Hallazgos nuevos

| ID | Severidad | Hallazgo y evidencia | Corrección |
|---|---|---|---|
| C-01 | **INFORMATIVO** | `t02-bakeoff-plan.md:46-49` dice "Piloto: 3 ofertas `dev` con etiquetas silver para validar el harness, el parser y las métricas". El piloto de `t02-pilot.md` es GPT-OSS con etiquetas draft y sí valida harness/métricas; el smoke T-02a usa 3 etiquetas silver pero no ejecuta `eval`. No afecta al 2×2 ni al coste. | Aclarar si el piloto del bake-off es el GPT-OSS de `t02-pilot.md` o un piloto nuevo con etiquetas silver; no bloquea. |
| C-02 | **INFORMATIVO** | `evidence.md:26` registra la suite completa del implementador (456 passed, 5 skipped, 56m 38s) pero el verificador no la pudo reproducir (corte a 20 min). Ya está marcada `[NO VERIFICADO]`. | Ninguna; mantener la marca y no usar esa fila como verde independiente. |
| C-03 | **INFORMATIVO** | `convergence.md` mantiene en el historial la ronda T-02a como `APTA CON CAMBIOS`; esta revisión final es `APTA`. `convergence --check` sale 0 (14/14 RF). | Añadir la fila de esta revisión y actualizar RF-6 al cerrar T-02; no bloquea el commit. |

### Tests y comprobaciones de esta revisión

- `python -m pytest databricks_notebooks/tests/test_ai_labeling.py databricks_notebooks/tests/test_ai_docs.py -q` → **31 passed in 1.21s**.
- `python databricks_notebooks/ai_extraction/cli.py convergence --check specs/013-Governed-AI-Extraction/convergence.md` → **`ok: true`**, 14 filas, `missing: []`, `invalid: []`, `by_status: {En curso: 4, Verde: 1, Pendiente: 9}`; "Convergencia completa: 14/14 RF con estado y evidencia."
- `git diff --check HEAD` → **exit 0**.
- Sin emails, teléfonos ni tokens/secretos nuevos en los ficheros modificados o sin seguimiento; el manifiesto no contiene textos.
- `labeling.py`, `test_ai_labeling.py`, `make_model_labels.py` y el manifiesto no se modificaron en esta corrección (timestamps y contenido).

### Commit

**Sí, el diff completo de T-02a está listo para un commit atómico.** No hay `BLOQUEANTE` ni `MAYOR`; H-01 a H-04 están cerrados, H-05 queda documentado como riesgo menor y C-01/C-02/C-03 son informativos. Si se quiere dejar la documentación impecable, C-01 se puede aclarar en el mismo commit, pero no es condición para commitear. No hice commit ni push.
## Revisión merge de etiquetas

- **Fecha:** 2026-12-13.
- **Alcance:** `specs/013-Governed-AI-Extraction/evidence/make_model_labels.py`, `databricks_notebooks/tests/test_ai_labeling.py` y `specs/013-Governed-AI-Extraction/evidence/t02-silver-labels.md`.
- **Sin red, sin modificar código y sin tocar** `t02-labels-dev-72.jsonl`, las etiquetas locales ni el manifiesto que sigue escribiendo el proceso.

### Veredicto

**APTA.**

El bug de reanudación está corregido: `_merge_labels` conserva las filas anteriores, actualiza las coincidentes, no duplica y ordena por `(split, sample_id)`. Se usa en las dos rutas reales (`--output` y ficheros por defecto); el manifiesto sigue con `_merge_manifest` y el dry-run escribe ficheros `.dryrun` frescos. No hay `BLOQUEANTE` ni `MAYOR`.

### Evidencia

- `_merge_labels` (`make_model_labels.py:314-343`) lee el JSONL existente, indexa por `str(sample_id)`, actualiza con el lote nuevo, ordena por `(str(split), str(sample_id))` y escribe el resultado. Las filas no presentes se conservan; las coincidentes se actualizan.
- `main` usa `_merge_labels` en `--output` real (`:515-518`) y en los ficheros por defecto reales (`:527-530`). El dry-run usa `_write_jsonl` (`:515-516`, `:527-528`) para no acumular etiquetas falsas.
- El manifiesto no cambia: `_merge_manifest` sigue siendo el merge por `sample_id` (`:537-540`); el test `test_merge_manifest_still_merges_and_updates` lo verifica.
- Regresión cubierta:
  - 2+1 → 3 (`test_merge_labels_keeps_previous_rows`).
  - Mismo `sample_id` → 1 actualizada (`test_merge_labels_updates_matching_sample_id`).
  - Orden por split/`sample_id` (`test_merge_labels_sorts_by_split_and_sample_id`).
  - Manifiesto (`test_merge_manifest_still_merges_and_updates`).
  - Dry-run no acumula (`test_dry_run_replaces_scratch_labels_instead_of_accumulating`).
- Documentación coherente en `t02-silver-labels.md:124-133,179-188`: reanudación segura, merge por `sample_id`, manifiesto y `.dryrun` fresco.
- **Tests:** `python -m pytest databricks_notebooks/tests/test_ai_labeling.py -q` → **24 passed in 1.37s**. Suite de IA (contrato, validación, seguridad, eval, cost, docs, labeling, spotcheck, bakeoff) → **163 passed in 5.88s**.
- `git diff --check HEAD` → **exit 0**.
- No se tocó `labeling.py` ni ninguna ruta de red; las pruebas usan `--dry-run` y fixtures sintéticos.

### Hallazgos no bloqueantes

| ID | Severidad | Hallazgo | Corrección |
|---|---|---|---|
| M-01 | **MENOR** | `_merge_labels` escribe el JSONL destino en el mismo fichero que acaba de leer (`make_model_labels.py:323-343`), sin `tempfile` + `os.replace`; una caída a mitad de escritura podría truncar. El bug lógico de sobrescritura está resuelto; esto es resistencia a interrupciones. | Escribir a un temporal en el mismo directorio y reemplazar de forma atómica. |
| M-02 | **MENOR** | No se bloquea `--output == --input`; el merge leería el gold set como si fueran etiquetas y lo reescribiría. Es un riesgo previo, no introducido por este fix. | Rechazar la igualdad de rutas en `main`. |
| I-01 | **INFORMATIVO** | El dry-run con `--output` explícito escribe fresco en esa ruta; si el usuario apunta al fichero real, lo sobrescribe. Los defaults usan `.dryrun`, como se pide. | Mantener el uso por defecto; no reutilizar el output real en dry-run. |

### Secretos/PII y manifiesto

- No hay secretos ni PII reales en el diff del fix; los tests usan descripciones y etiquetas sintéticas.
- `t02-silver-manifest.jsonl` sigue modificado por el proceso de etiquetas; **no lo he leído ni tocado** y no forma parte de este fix.
- `t02-labels-dev-72.jsonl` y las etiquetas locales no se han tocado.

### Commit atómico

**Sí, listo.** Alcance exacto del fix:

- `specs/013-Governed-AI-Extraction/evidence/make_model_labels.py`
- `databricks_notebooks/tests/test_ai_labeling.py`
- `specs/013-Governed-AI-Extraction/evidence/t02-silver-labels.md`

**Excluir:** `specs/013-Governed-AI-Extraction/evidence/t02-silver-manifest.jsonl` (proceso), `t02-labels-dev-72.jsonl` y cualquier etiqueta local, y este informe (`verifier-T-02a.md`), que es documentación de verificación.

No hice commit ni push.
## Revisión cierre de etiquetado

- **Fecha:** 2026-12-14.
- **Alcance:** diff documental de 9 ficheros: `spec.md`, `plan.md`, `tasks.md`, `docs/costs.md`, `evidence.md`, `convergence.md`, `t02-silver-labels.md`, `t02-bakeoff-plan.md` y `t02-bakeoff-status.md`.
- **Sin red, sin modificar código y sin tocar** etiquetas, manifiesto ni HTML.

### Veredicto

**APTA CON CAMBIOS.**

El contenido de fondo es coherente: techo de T-02 ampliado a 2,5 € con fecha y motivo, coste de etiquetado 1,860070 USD ≈ 1,72 €, acumulado ~2,40 €, manifiesto 0,680310 USD como última pasada y no como libro, factura `[NO VERIFICADO]`, etiquetas silver no gold humano y spot-check/bake-off pendientes. Hay dos contradicciones documentales `MAYOR` que deben corregirse antes del commit.

### Hallazgos

| ID | Severidad | Hallazgo y evidencia | Corrección |
|---|---|---|---|
| C-01 | **MAYOR** | `t02-silver-labels.md:167` dice "1,860070 USD ≈ 1,72 € (tipo ~0,927 USD/EUR)". El tipo correcto es ~1,08 USD/EUR (0,927 EUR/USD): 1,860070 / 1,72 = 1,0814 USD/EUR. `plan.md:268` ya usa 1,08 USD/EUR. Si se aplica 0,927 USD/EUR, el coste sería ~2,01 € y con el bake-off ~2,69 €, por encima del techo de 2,5 €. | Corregir a "tipo ~1,08 USD/EUR (≈0,927 EUR/USD)" o eliminar el paréntesis. |
| C-02 | **MAYOR** | `t02-bakeoff-status.md:54-55` sigue diciendo "Que terminen las 90 etiquetas silver de `dev` (el proceso local puede seguir escribiendo el JSONL...)" como paso pendiente. El contexto aprobado y el resto de documentos dicen 150/150 `ok` (90 `dev` + 60 `test`) y el visor local ya está generado. | Actualizar el paso 1: etiquetas 150/150 completas; el JSONL de `dev` está listo; el smoke usó el backup. Mantener como pendientes solo spot-check, bake-off y congelación. |
| C-03 | **MENOR** | `t02-bakeoff-plan.md:97-101` lidera con "Total ≈ 0,41 USD (≈0,38 €, ~0,4 €)" y en la misma frase añade "etiquetas ≈1,72 € + bake-off ≈0,68 € ≈ 2,40 €"; la medición T-02b (0,65–0,68 €) aparece después. Además, los rangos de medición (20B 0,51–0,58; 70B 2,94–3,17 €/1.000) no son los finales del status (0,57–0,59; 2,93–3,15). | Etiquetar 0,4 € como estimación inicial y usar 0,68 € como estimación vigente; alinear los rangos con `t02-bakeoff-status.md`. |

### Lo verificado

- **Techo 2,5 €** con aprobación explícita 2026-12-14 en `spec.md` (cabecera, RF-7 y criterios de finalización), `plan.md` (cabecera, §5.1 y tabla), `tasks.md` (T-02 y tabla de fases), `docs/costs.md`, `evidence.md`, `convergence.md`, `t02-silver-labels.md`, `t02-bakeoff-plan.md` y `t02-bakeoff-status.md`.
- **Coste de etiquetado:** 0,841963 + 0,317196 + 0,468485 + 0,232426 = **1,860070 USD**; ≈1,72 € a 1,08 USD/EUR. El manifiesto final suma **0,680310 USD** y se documenta como última pasada, no libro, en `docs/costs.md`, `plan.md`, `tasks.md`, `evidence.md` y `t02-silver-labels.md`.
- **Acumulado:** 1,72 € + bake-off ~0,68 € ≈ **2,40 €**, dentro de 2,5 € y del techo global de 5 €; factura OpenCode Go/Databricks `[NO VERIFICADO]`.
- **Calidad:** etiquetas silver, no gold humano; calidad absoluta `[NO VERIFICADO]`; spot-check humano de 12 y bake-off/umbrales pendientes; `convergence.md` mantiene RF-6 en curso y `thresholds_v1.json` provisional.
- **Diff:** solo 9 ficheros documentales; sin código, sin `t02-silver-manifest.jsonl`, sin etiquetas locales y sin HTML. `git diff --check HEAD` → **exit 0**. Sin emails, teléfonos, descripciones ni secretos en el diff.
- **Tests:** `python -m pytest databricks_notebooks/tests/test_ai_docs.py databricks_notebooks/tests/test_ai_labeling.py -q` → **36 passed in 0.67s**. `cli.py convergence --check` → `ok: true`, 14/14 RF.
- **No verificado independientemente:** 150/150 etiquetas, manifiesto 0,680310 y composición del HTML local (no se tocaron por instrucción); se aceptan el contexto aprobado y la evidencia documental.

### Commit atómico

**No listo todavía:** C-01 y C-02 son `MAYOR` y deben corregirse. Tras corregirlos (solo docs), el commit documental atómico debe incluir exactamente:

- `docs/costs.md`
- `specs/013-Governed-AI-Extraction/spec.md`
- `specs/013-Governed-AI-Extraction/plan.md`
- `specs/013-Governed-AI-Extraction/tasks.md`
- `specs/013-Governed-AI-Extraction/evidence.md`
- `specs/013-Governed-AI-Extraction/convergence.md`
- `specs/013-Governed-AI-Extraction/evidence/t02-silver-labels.md`
- `specs/013-Governed-AI-Extraction/evidence/t02-bakeoff-plan.md`
- `specs/013-Governed-AI-Extraction/evidence/t02-bakeoff-status.md`

**Excluir:** `t02-silver-manifest.jsonl`, etiquetas locales, HTML local y este informe (`verifier-T-02a.md`). No hice commit ni push.
## Confirmación C-01 a C-03

> Esta sección sustituye los hallazgos C-01/C-02/C-03 de la revisión anterior. No usé red, no modifiqué código y no toqué etiquetas, manifiesto ni HTML.

### Veredicto

**APTA.**

C-01, C-02 y C-03 están corregidos. No hay contradicciones nuevas en los 9 documentos, el techo de 2,5 € y el acumulado ~2,40 € son coherentes y el diff documental está listo para el commit atómico.

### Evidencia

- **C-01 CERRADO:** `t02-silver-labels.md:167-168` dice ahora `1,860070 USD ≈ 1,72 € (tipo ~1,08 USD/EUR, es decir, ~0,927 EUR/USD; 1,860070 / 1,72 ~ 1,0814 USD/EUR)`. No queda `0,927 USD/EUR` en los documentos del cierre; `plan.md:268` ya usaba 1,08 USD/EUR.
- **C-02 CERRADO:** `t02-bakeoff-status.md:52-61` sustituye "Que terminen las 90 etiquetas" por **150/150** (90 `dev` + 60 `test`) `ok`, JSONL de `dev` completo, visor local generado y **spot-check humano pendiente**; el bake-off de 360 sigue pendiente. No queda "faltan 90 etiquetas".
- **C-03 CERRADO:** `t02-bakeoff-plan.md:97-105` distingue **estimación inicial ~0,4 €** (0,41 USD/0,38 €) y **estimación vigente ~0,68 €**; rangos 20B **0,57–0,59 €/1.000** y 70B **2,93–3,15 €/1.000**; total T-02 ~2,40 € dentro de 2,5 €.
- **Coherencia global:** 2,5 € con aprobación explícita 2026-12-14 y ~2,40 € en `spec.md`, `plan.md`, `tasks.md`, `docs/costs.md`, `evidence.md`, `convergence.md`, `t02-silver-labels.md`, `t02-bakeoff-plan.md` y `t02-bakeoff-status.md`. No quedan referencias al techo antiguo de 1–2 € en esos documentos.
- **Coste:** 0,841963 + 0,317196 + 0,468485 + 0,232426 = **1,860070 USD**; ≈1,72 € a 1,08 USD/EUR. Manifiesto **0,680310 USD** documentado como última pasada, **no libro**; factura real `[NO VERIFICADO]`; acumulado 1,72 + 0,68 ≈ 2,40 €.
- **Calidad:** silver, no gold humano; calidad absoluta `[NO VERIFICADO]`; spot-check humano de 12 y bake-off/umbrales pendientes.
- **Tests:** `python -m pytest databricks_notebooks/tests/test_ai_docs.py databricks_notebooks/tests/test_ai_labeling.py -q` → **36 passed in 0.59s**. `cli.py convergence --check` → `ok: true`, 14/14 RF. `git diff --check HEAD` → **exit 0**.
- **Diff:** solo 9 documentos; sin código, sin `t02-silver-manifest.jsonl`, sin etiquetas locales y sin HTML. Sin emails, teléfonos, descripciones ni secretos en el diff.
- **No verificado independientemente:** 150/150 etiquetas, manifiesto 0,680310 y composición del HTML local; no se tocaron por instrucción. Se aceptan el contexto aprobado y la evidencia documental.

### Commit atómico

**Sí, listo.** Alcance exacto:

- `docs/costs.md`
- `specs/013-Governed-AI-Extraction/spec.md`
- `specs/013-Governed-AI-Extraction/plan.md`
- `specs/013-Governed-AI-Extraction/tasks.md`
- `specs/013-Governed-AI-Extraction/evidence.md`
- `specs/013-Governed-AI-Extraction/convergence.md`
- `specs/013-Governed-AI-Extraction/evidence/t02-silver-labels.md`
- `specs/013-Governed-AI-Extraction/evidence/t02-bakeoff-plan.md`
- `specs/013-Governed-AI-Extraction/evidence/t02-bakeoff-status.md`

**Excluir:** `t02-silver-manifest.jsonl`, etiquetas locales (`t02-labels-*.jsonl`), HTML local y este informe (`verifier-T-02a.md`).

No hice commit ni push.