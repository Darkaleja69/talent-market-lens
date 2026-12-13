# Verificación independiente — Herramientas T-02b (visor y runner)

- **Worktree:** `C:\Users\aleja\Documents\talent-market-lens-013`
- **Rama:** `spec/013-governed-ai-extraction`
- **Fecha:** 2026-12-13
- **Alcance:** `spotcheck.py`, `make_spotcheck.py`, `test_ai_spotcheck.py`, HTML local `t02-spotcheck-dry.html`, `bakeoff.py`, `run_bakeoff.py`, `test_ai_bakeoff.py` y `t02-bakeoff-status.md`.
- **Sin red, sin credenciales y sin modificar código.** No se lanzó ni interrumpió el proceso de etiquetado; el smoke usó el backup local y yo solo leí artefactos.

## Veredicto

**APTA CON CAMBIOS.**

No hay `BLOQUEANTE`. El HTML está correctamente escapado y es autocontenido; el selector es determinista y solo usa `dev`; el runner construye el cuerpo REST correcto, parsea `usage`, agrega con `eval` y el smoke de 4 llamadas es plausible (4/4 `ok`, 0,007550 €). Quedan dos `MAYOR` antes de commitear: la muestra del visor no cubre los estratos de `source`/`seniority` documentados, y el informe del runner puede incluir mensajes de error con PII o secretos porque `_sanitize` no los elimina.

## Tabla de hallazgos

| ID | Severidad | Hallazgo y evidencia | Corrección |
|---|---|---|---|
| V-01 | **MAYOR** | El visor usa `language/length/salary/ai` (`spotcheck.py:47,104-120`) pero la evidencia documenta `fuente/idioma/longitud/IA` (`t02-silver-labels.md:108-109`) y el plan añade `source/seniority` (`plan.md:177-178`); el test solo tiene `source="LinkedIn"` (`test_ai_spotcheck.py:59-83`). | Añadir `source` y `seniority` a `_DIMENSIONS`/`_features` y al test, o actualizar la evidencia y documentar los niveles no cubiertos. |
| V-02 | **MAYOR** | `_sanitize` (`run_bakeoff.py:48,58-60`) no redacta JSON `access_token` ni emails/teléfonos; `_write_report` (`:421-425`) y `_write_metrics` (`:446-463`) vuelcan errores. El smoke tiene 0 errores, pero el informe afirma "sin PII". | Sanitizar con `validate.find_pii`/redacción o limitar el error a código HTTP/`error_code`; test con `access_token`, email y teléfono sintéticos. |
| V-03 | **MENOR** | Artefactos smoke de 19:03; `run_bakeoff.py` de 20:05 y `bakeoff.py`/`test_ai_bakeoff.py` de 19:59: no se demuestra que el smoke sea del código final. | Re-smoke de 4 llamadas (~0,008 €) o registrar hash/commit usado; no repetir las 360. |
| V-04 | **MENOR** | El fallback del 70B solo se activa si el 400/404/422 contiene `response_format`/`json_schema` (`run_bakeoff.py:292-309`); un 400 genérico no reintenta (queda error, no silencio). | Reintentar sin `response_format` ante cualquier 400/422 del 70B o documentar la heurística; test. |
| V-05 | **MENOR** | El PAT de `.databrickscfg` se usa literal (`run_bakeoff.py:112-124,159-189`); una referencia `env:`/`profile:` o un token caducado daría 401/403, registrado como error (no silencio). | Resolver referencias o documentar que solo admite PAT literal; no imprimir el token. |
| V-06 | **MENOR** | No hay retry/backoff para 429/5xx (`run_bakeoff.py:292-311`); con 360 llamadas y concurrencia 4 puede quedar un run incompleto. | Backoff acotado para 429/5xx; test. |
| V-07 | **MENOR** | `docs/costs.md:385-388` sigue con ~0,4 €; el smoke mide 0,007550 € y extrapola ~0,68 €. El status lo documenta, pero el registro central no. | Añadir smoke y proyección en `docs/costs.md`, como desarrollo y factura `[NO VERIFICADO]`, no producción. |
| V-08 | **MENOR** | El bloque de salario no muestra la confianza `c` (`spotcheck.py:366-376`); el spot-check revisa valor, evidencia y confianza. | Mostrar `confianza` en salario; test. |
| V-09 | **MENOR** | `t02-silver-labels.md:108-109` dice 6 `dev`/6 `test`, pero el visor es solo `dev` (`spotcheck.py:141-145`). | Actualizar la evidencia o documentar que el 6/6 se hace con otra herramienta. |
| V-10 | **MENOR** | El informe no marca `--dry-run`; las métricas sí (`run_bakeoff.py:401-443`). | Incluir `dry_run` en cabecera/tabla o en el nombre. |
| V-11 | **MENOR** | Faltan tests de `_call_json`/fallback, `_sanitize`, `_auth_host`/`_auth_token`, `_write_report`/`_write_metrics`, filtro `dev` y `source`/`seniority`. | Añadir tests de esas ramas y de la estratificación acordada. |

No hay `BLOQUEANTE`.

## Tests ejecutados

- `python -m pytest databricks_notebooks/tests/test_ai_spotcheck.py databricks_notebooks/tests/test_ai_bakeoff.py -q`
  - **14 passed in 1.12s** (8 de spot-check y 6 de bake-off).
- `python -m pytest databricks_notebooks/tests/test_ai_contract.py databricks_notebooks/tests/test_ai_validation.py databricks_notebooks/tests/test_ai_security.py databricks_notebooks/tests/test_ai_eval.py databricks_notebooks/tests/test_ai_cost.py databricks_notebooks/tests/test_ai_docs.py databricks_notebooks/tests/test_ai_labeling.py databricks_notebooks/tests/test_ai_spotcheck.py databricks_notebooks/tests/test_ai_bakeoff.py -q`
  - **146 passed in 5.18s**.
- `git diff --check HEAD` → **exit 0**.
- No se ejecutó la suite completa de `databricks_notebooks/tests` (no la pedía esta revisión y el componente afectado es la suite de IA).

## Visor de spot-check

**Lo verificado**
- `select_spotcheck` filtra `split == "dev"`, ignora filas sin descripción y nunca selecciona `test` (`test_selection_never_uses_test_split`).
- Es determinista con la semilla: mismo `seed` y mismos datos producen la misma lista (`test_selection_is_deterministic_with_same_seed`); el rank es `sha256(seed|sample_id)`.
- Con 12 solicitudes y una población suficiente devuelve 12; con menos filas devuelve las disponibles y añade una nota (`test_fewer_rows_than_sample_returns_available_and_warns`).
- Documenta niveles ausentes y no cubiertos; el test cubre el caso de una sola oferta (`test_missing_levels_are_documented`).
- El HTML es autocontenido: CSS/JS inline, un único `<script>` inline, sin `<link>`, `<img>`, `<iframe>`, `fetch`, `XMLHttpRequest` ni URLs externas. El HTML local tiene 3 tarjetas, 30 bloques, 46 `<mark>` y ningún tag dentro de `<pre>` salvo `<mark>`.
- Escape correcto: `html.escape(..., quote=True)` en descripción, título, empresa, fuente, labeler, `sample_id`, evidencias, motivos, notas, valores y arrays. El test introduce `<script>alert(1)</script>` y comprueba que se renderiza como `&lt;script&gt;` y que no aparece un `<script>` de descripción.
- Las evidencias se resaltan dentro de `<pre>` sin romper el HTML; `highlight_spans` normaliza acentos/caso y fusiona solapamientos (`test_highlight_spans_matches_case_accents_and_overlaps`).
- El JSON de revisión es un array de `{sample_id, field, status, note}`; `review_json` valida campo y estado y el test comprueba el JSON y los estados inválidos.
- `make_spotcheck.py` rechaza escribir el HTML dentro del repositorio. Lo probé con `--output` apuntando al repo: exit 2 y el fichero no se crea. La salida por defecto es `...-local-data/t02-spotcheck.html`, fuera del repo.
- El HTML local `t02-spotcheck-dry.html` vive fuera del repositorio y no está en `git status`; no se versionan descripciones.

**Hallazgos**
- **V-01 (MAYOR):** la selección usa `language`, `length`, `salary` y `ai` (`spotcheck.py:47,104-120`), pero la evidencia del spot-check documenta `fuente, idioma, longitud y señal de IA` (`t02-silver-labels.md:108-109`) y el plan añade `source` y `seniority` (`plan.md:177-178`). La población de test tiene `source="LinkedIn"` para todas las filas (`test_ai_spotcheck.py:59-83`), así que no se prueba Multi-site ni seniority. Una muestra de 12 dev puede no cubrir las 30 ofertas Multi-site ni los niveles de seniority que más riesgo tienen. Corrección: añadir `source` y `seniority` a `_DIMENSIONS`/`_features` y a la población de test, o actualizar explícitamente la evidencia para aceptar la estratificación alternativa; con 12 filas, documentar los niveles no cubiertos.
- **V-08 (MENOR):** el bloque de salario no muestra la confianza `c` (`spotcheck.py:366-376`), mientras que seniority, years, education, contract y ai_usage sí la muestran. El spot-check revisa valor, evidencia y confianza (`t02-silver-labels.md:108-109`). Corrección: añadir `confianza {c}` al bloque de salario y un test.
- **V-09 (MENOR):** `t02-silver-labels.md:108-109` dice que el spot-check es 6 `dev` / 6 `test`, pero el visor selecciona solo `dev` (`spotcheck.py:141-145`) y el usuario pidió solo `dev`. No es un fallo del visor, pero la evidencia queda desalineada; actualizarla o documentar que el 6/6 se hará con otra herramienta.

## Runner del bake-off

**Lo verificado**
- `bakeoff.request_body` genera `messages`, `temperature=0`, `max_tokens=1200`, `response_format` JSON Schema `type=json_schema`, `strict=true` y `reasoning_effort=low` solo cuando se pide (`test_request_body_has_strict_schema_without_secrets`). El 20B lo pide; el 70B no (`bakeoff.py:17-32`).
- `parse_response`/`parse_content` extraen `content`, `usage` y `finish_reason`, toleran una cerca Markdown y rechazan JSON no objeto o vacío (`test_parse_response_and_content_valid_and_invalid`).
- `prediction_from_response` conserva `content` como extracción; si es inválido, `eval` lo marca, no lo maquilla. `usage` usa `prompt_tokens`/`completion_tokens` o `input_tokens`/`output_tokens`, con estimación `chars/4` si faltan.
- `evaluate_combinations` llama a `eval.evaluate(..., split="dev", thresholds=...)`, añade `combo` y no toca `test` (`bakeoff.py:218-231`; `run_bakeoff._read_labels` filtra `dev`).
- La recomendación exige `min_samples=10`; con 1 muestra devuelve "insuficiente" y no recomienda (`bakeoff.py:234-263`; el report local lo confirma).
- El coste se calcula con `cost.py`/`eval`; el smoke local suma 0,007550 € y la extrapolación 360 llamadas ≈0,68 €. Está documentado en `t02-bakeoff-status.md:71-77` como desarrollo, no producción; la factura real queda `[NO VERIFICADO]`.
- El body no incluye Authorization/token; `run_bakeoff._invoke` añade el token solo en la cabecera de la petición y nunca lo imprime. `.databrickscfg` del perfil `vs_code` tiene host y token, pero no está en el repo; no aparecen patrones `dapi`/`Bearer`/`access_token` en el informe, métricas, status o respuestas crudas del smoke.
- El smoke local confirma la tabla de `t02-bakeoff-status.md`: `metrics.json` tiene 4 resultados `ok`, `errors: []`, `fallbacks: []`, `predictions_matched: 1` en cada combo; los `finish_reason` de los 4 raw son `stop`; las cifras de tokens y coste cuadran. **4/4 `ok` y 0,0076 € son plausibles**.

**Hallazgos**
- **V-02 (MAYOR):** el informe y las métricas pueden incluir PII o secretos en mensajes de error. `_sanitize` (`run_bakeoff.py:48,58-60`) redacta `dapi...`, `Bearer ...` y `token=...`, pero **no** redacta `{"access_token": "..."}` (JSON) ni emails/teléfonos; `_write_report` vuelca las incidencias (`:421-425`) y `_write_metrics` los errores (`:446-463`). El smoke tiene `errors: []`, así que no se observó fuga, pero el informe afirma "Sin descripciones ni PII" y un 400/500 podría romper esa promesa. Corrección: sanear con `validate.find_pii`/redacción de valores, o limitar el error a código HTTP/`error_code` sin mensaje libre; añadir test con `access_token`, email y teléfono sintéticos.
- **V-03 (MENOR):** los artefactos del smoke (`metrics.json`, `report.md` y los 4 raw) son de las 19:03, mientras que `run_bakeoff.py` es de las 20:05 y `bakeoff.py`/`test_ai_bakeoff.py` de las 19:59; no se puede demostrar que el smoke se ejecutara con el código final. La tabla es plausible y coincide con el formato actual, pero la evidencia end-to-end está desfasada. Corrección: re-smoke de 4 llamadas (~0,008 €) o registrar el hash/commit usado; no hace falta repetir las 360.
- **V-04 (MENOR):** el fallback del 70B solo se activa si el 400/404/422 contiene `response_format` o `json_schema` en el mensaje (`run_bakeoff.py:292-309`). Un 400 genérico no reintenta; no falla en silencio porque queda como error en el informe y el proceso devuelve 1, pero el fallback no está garantizado. Corrección: para el 70B, reintentar sin `response_format` ante cualquier 400/422 de esa llamada (o documentar la heurística) y añadir un test.
- **V-05 (MENOR):** el fallback de token por PAT funciona en este perfil, pero `_databricks_config_token` devuelve el valor literal del `.databrickscfg` (`run_bakeoff.py:112-124,159-189`); si el token es una referencia `env:`/`profile:` o está caducado, la petición fallará con 401/403 y quedará como error (no en silencio), pero no hay resolución ni aviso específico. Corrección: resolver referencias o documentar que solo admite PAT literal; mantener el token fuera de logs.
- **V-06 (MENOR):** no hay reintento/backoff para 429 o 5xx; `_call_json` solo trata 400/404/422 de capacidad y el resto lo convierte en error (`run_bakeoff.py:292-311`). Con 360 llamadas y concurrencia 4 es un riesgo de run incompleto. Corrección: backoff acotado para 429/5xx y prueba; el smoke 4/4 no lo ejercita.
- **V-07 (MENOR):** `docs/costs.md:385-388` sigue diciendo ~0,4 € para el bake-off; el smoke extrapola ~0,68 € y 0,007550 € de smoke. El status lo documenta como desarrollo y dentro de T-02 (1–2 €), pero el registro central no se ha actualizado. Corrección: añadir el smoke y la proyección de 360 en `docs/costs.md`, marcando la factura real `[NO VERIFICADO]` y que no es producción.
- **V-10 (MENOR):** el informe no indica si la ejecución fue `--dry-run`; las métricas sí (`dry_run`) y el report no (`run_bakeoff.py:401-443`). Un informe dry-run con métricas perfectas podría confundirse con uno real. Corrección: incluir `dry_run` en cabecera/tabla o en el nombre del fichero.
- **V-11 (MENOR):** la cobertura de tests es buena para la lógica pura, pero no hay test de `run_bakeoff._call_json` (fallback), `_sanitize`, `_auth_host`/`_auth_token`, `_write_report`/`_write_metrics` ni del filtro `dev`; y `test_ai_spotcheck` no prueba `source`/`seniority`. Corrección: añadir tests de esas ramas y de la estratificación acordada.

## Smoke de 4 combinaciones

Contrastado con los artefactos locales de `...-local-data/t02-bakeoff-smoke` y con el código:

| Comprobación | Resultado |
|---|---|
| 4 combinaciones `v1/v4 × 20B/70B`, 1 oferta `dev` | 4 raw, todos `status: ok` |
| `errors` / `fallbacks` | `[]` / `[]` |
| `finish_reason` | `stop` en los 4 |
| Tokens y coste de la tabla | Coinciden con `metrics.json`; suma 0,007550 € |
| 70B y `response_format` | Aceptado; `fallback` vacío |
| `reasoning_effort` | Solo 20B |
| `test` | No usado: `_read_labels` filtra `dev` y el comando usa `--limit 1` |
| 360 llamadas | ~0,68 € según los tokens medidos; por encima de ~0,4 € del plan y dentro de T-02 (1–2 €) |

**No repetí las llamadas.** El smoke es plausible y coincide con el código en formato, pero los artefactos son de las 19:03 y `run_bakeoff.py`/`bakeoff.py`/`test_ai_bakeoff.py` tienen timestamps de 19:59–20:05; no puedo demostrar que el smoke se ejecutara con la versión final del runner. Recomiendo un re-smoke de 4 llamadas (~0,008 €) o registrar el hash/commit usado; no hace falta repetir las 360.

## Secretos y PII

- **No hay emails, teléfonos, tokens ni claves en el status, el informe del smoke ni `metrics.json`.** El status menciona la palabra "token" solo para explicar el fallback PAT; no contiene el valor.
- `.databrickscfg` (fuera del repo) tiene el perfil `vs_code` con `host` y `token`; el runner lo lee y no lo imprime. No hay valores de token en los artefactos de smoke; el código contiene la clave `access_token` solo para parsear la respuesta de `databricks auth token`, sin valor. No hay `dapi`/`Bearer` en los artefactos.
- Las respuestas crudas del smoke y el HTML local contienen descripciones/evidencias y pueden contener PII de reclutadores; viven en `...-local-data` y no se versionan. No copio su contenido.
- El código del runner **sí** puede volcar mensajes de error no saneados (V-02): la afirmación "sin PII" del informe es correcta para este smoke (0 errores), pero no está garantizada para el run de 360.

## Listo para commit atómico

- **Visor: NO listo tal cual.** El HTML y el selector son seguros y deterministas, pero V-01 (source/seniority) y V-08/V-09 (confianza de salario y 6/6) deben corregirse o documentarse. Tras añadir fuente/seniority y la confianza de salario, el visor puede commitearse por separado.
- **Runner: NO listo tal cual.** La lógica pura y el smoke son buenos, pero V-02 (PII/secretos en errores) es un requisito de privacidad; además V-03 (smoke desfasado), V-04/V-06 (fallback/429) y V-07 (coste central) deben cerrarse. Tras sanear errores, añadir tests y re-ejecutar el smoke de 4 llamadas, el runner puede commitearse por separado.
- **Ninguno de los dos está listo para commit atómico en este estado.** No hice commit ni push.

## No verificado

- Llamada real a los endpoints con el código final del runner (el smoke es de una versión anterior por timestamps). `[NO VERIFICADO]`.
- Factura real de Databricks: solo estimación con `usage` y precios de lista. `[NO VERIFICADO]`.
- Comportamiento de un 429/5xx o de un fallback genérico del 70B en el run de 360; no se repitieron llamadas.
- Cobertura real de Multi-site/seniority en la muestra de 12: el código actual no los estratifica.
- Detección de nombres propios como PII: sigue `[NO VERIFICADO]`.
## Revisión de correcciones (T-02b herramientas)

- **Fecha:** 2026-12-13.
- **Alcance:** diff actualizado de `spotcheck.py`, `bakeoff.py`, sus runners/tests y documentación de T-02b.
- **Sin red, sin credenciales y sin modificar código.** No se lanzó ni interrumpió el proceso de etiquetas; solo se leyeron artefactos y se ejecutaron tests locales.

### Veredicto final

**APTA CON CAMBIOS.**

V-01 y V-03 a V-10 están cerrados. **V-02 no está cerrado** (`MAYOR`): `sanitize_text` no redacta el PAT real de `.databrickscfg` (38 caracteres, prefijo `dapi`) porque `_LONG_SECRET_RE` exige 40, ni claves `api-key`/`X-Api-Key`; además `_save_raw` escribe la respuesta del modelo (`response`) sin sanear. V-11 queda parcial por esos huecos.

**El visor está listo para commit atómico; el runner no.**

### Tabla V-01 a V-11

| ID | Estado | Evidencia |
|---|---|---|
| V-01 | **CERRADO** | `spotcheck.py:47-56,120-139,192-224` estratifica por `source`, idioma, longitud, salario, IA y `seniority`; `_PRIMARY_DIMENSIONS` cubre las 10 primeras y la fase 2 usa los 2 huecos restantes para seniority. Tests `test_selection_covers_all_available_levels` y `test_selection_covers_multi_site_and_distinct_seniority` pasan; `t02-silver-labels.md:108-115` y `plan.md:195-200` documentan 12 `dev`, source/seniority y 6/6 fuera del visor. Solo `dev`. |
| V-02 | **NO CERRADO** | `bakeoff.sanitize_text` (`bakeoff.py:56-92`) cubre JSON `access_token`/`authorization`, `Bearer`, `token=`, emails, teléfonos y cadenas de 40+; **no** cubre un PAT `dapi` de 38 (el `.databrickscfg` real tiene 38 y prefijo `dapi`; `_LONG_SECRET_RE` exige 40), ni `api-key`/`X-Api-Key`. `_save_raw` (`run_bakeoff.py:322-344`) escribe `response` sin sanear. |
| V-03 | **CERRADO** | Smoke final re-ejecutado: `metrics.json`/`report.md`/4 raw de 22:38; 4/4 `ok`, 0 errores, 0 fallbacks, `finish_reason=stop`, coste 0,007371 €; `run_bakeoff.py` de 22:37 y `status` de 22:38. `docs/costs.md` recoge 0,007371 € y ~0,68 € para 360. |
| V-04 | **CERRADO** | `fallback_flags` (`bakeoff.py:103-128`) decide por código HTTP: 70B sin `response_format` ante 400/404/422; 400/422 quita `reasoning_effort` si se pidió; test `test_capability_fallback_and_retry_helpers` y `test_script_call_json_falls_back_by_capability`. |
| V-05 | **CERRADO** | `is_literal_token` (`bakeoff.py:95-100`), `_databricks_config_token` (`run_bakeoff.py:110-123`) rechaza `env:`/`profile:` y documenta el PAT literal; tests `test_is_literal_token_and_sanitize` y `test_auth_token_prefers_command_and_falls_back`; status 81-84. |
| V-06 | **CERRADO** | `should_retry_status`/`retry_delay` (`bakeoff.py:131-138`) y `_invoke` (`run_bakeoff.py:211-244`) reintentan 429/500/502/503/504 con 1 s/2 s; test `test_script_invoke_retries_429`; status 85-88. |
| V-07 | **CERRADO** | `docs/costs.md:385-397` incluye T-02b 0,007371 € y 0,68 €; `plan.md:298-300` y `tasks.md:140-142` usan 0,65–0,68 € y total ~1,45–1,6 €; no producción; factura `[NO VERIFICADO]`. |
| V-08 | **CERRADO** | `spotcheck.py:402-414` muestra `confianza` en salario (incluido `mentioned=false`); test `test_salary_block_shows_confidence`. |
| V-09 | **CERRADO** | `t02-silver-labels.md:108-115` y `plan.md:195-200` hablan de 12 `dev`, source/seniority; el 6/6 `dev`/`test` se declara fuera del visor. |
| V-10 | **CERRADO** | `_write_report` (`run_bakeoff.py:408-417`) añade `modo: real`/`dry-run`; test `test_script_report_marks_dry_run_and_metrics`. |
| V-11 | **PARCIAL** | Se añadieron tests de source/seniority, salario, sanitize, fallback, retry, auth, `dev` y report; faltan casos del PAT real de 38, `api-key`/`X-Api-Key` y `response` cruda, que son los huecos de V-02. |

### Nueva evidencia de V-02

- El token real de `.databrickscfg` (perfil `vs_code`) mide **38 caracteres** y empieza por `dapi`; no lo copio. `bakeoff.sanitize_text("dapi" + "a"*32)` lo deja intacto (36 caracteres), y el test actual usa `"A"*50`, que sí pasa el umbral de 40. Corrección: añadir `dapi[0-9a-fA-F]{8,}` (o bajar el umbral a 32) y un test con la forma real sintética.
- `api-key: ...` y `X-Api-Key: ...` no están en `_JSON_SENSITIVE_RE`/`_ASSIGN_SENSITIVE_RE` (`bakeoff.py:58-65`) y no se redactan. Corrección: incluir `api-key`, `x-api-key` y variantes.
- `_raw_record`/`_save_raw` (`run_bakeoff.py:322-344`) escriben `response` sin sanear; las respuestas del modelo pueden contener evidencia con PII y el checklist pide sanear también las respuestas crudas. Están en local y no se versionan, pero la exigencia literal no se cumple. Corrección: sanear recursivamente los strings de `response` (o documentar la excepción local de forma explícita y limitar permisos).

### Tests ejecutados

- `python -m pytest databricks_notebooks/tests/test_ai_spotcheck.py databricks_notebooks/tests/test_ai_bakeoff.py -q` → **24 passed in 4.44s**.
- Suite de IA (contrato, validación, seguridad, eval, cost, docs, labeling, spotcheck, bakeoff) → **156 passed in 6.75s**.
- `git diff --check HEAD` → **exit 0**.
- No se ejecutó la suite completa de `databricks_notebooks/tests` (no la pedía esta revisión).

### Secretos y PII

- El smoke final, el status, el informe y `metrics.json` no contienen emails, teléfonos ni tokens. `.databrickscfg` tiene el PAT fuera del repo y el runner no lo imprime ni lo serializa en el flujo normal.
- El PAT real no se redacta si apareciera suelto en un error (V-02); es el hueco de seguridad pendiente.
- Las respuestas crudas del smoke y el HTML local contienen descripciones/evidencias y pueden contener PII de reclutadores; viven en `...-local-data` y no se versionan. No copio su contenido.
- Los tests usan PII y secretos sintéticos; no son datos reales.

### Diff y proceso de etiquetas

- `git status` muestra `t02-silver-manifest.jsonl` modificado (150 filas, 90 `dev`/60 `test`, 72 `ok`/78 `error` a las 21:28) por el proceso de etiquetas, no por las herramientas T-02b. **No debe incluirse en los commits de T-02b**; su estado y sus errores son de T-02 y deben revisarse aparte. No se interrumpió el proceso.
- `labeling.py` y `make_model_labels.py` no se han tocado en esta corrección. El HTML local `t02-spotcheck-dry.html` es de las 19:39 y no refleja el código final de las 22:29 (source/seniority/salario); si se usa como evidencia visual, regenerarlo; no bloquea el commit del visor.

### Commit atómico por separado

- **Visor: SÍ listo** para commit atómico. Alcance exacto:
  - `databricks_notebooks/ai_extraction/spotcheck.py`
  - `specs/013-Governed-AI-Extraction/evidence/make_spotcheck.py`
  - `databricks_notebooks/tests/test_ai_spotcheck.py`
  - `specs/013-Governed-AI-Extraction/evidence/t02-silver-labels.md` (sección de spot-check)
  - `specs/013-Governed-AI-Extraction/plan.md` y `tasks.md` (hunks de spot-check; usar `git add -p` si comparten fichero con el runner)
  - Excluir `t02-silver-manifest.jsonl`, `bakeoff`/`run_bakeoff`, `t02-bakeoff-status.md`, `docs/costs.md` y este informe.
- **Runner: NO listo** hasta cerrar V-02. Alcance cuando se corrija:
  - `databricks_notebooks/ai_extraction/bakeoff.py`
  - `specs/013-Governed-AI-Extraction/evidence/run_bakeoff.py`
  - `databricks_notebooks/tests/test_ai_bakeoff.py`
  - `specs/013-Governed-AI-Extraction/evidence/t02-bakeoff-status.md`
  - `specs/013-Governed-AI-Extraction/evidence/t02-bakeoff-plan.md`
  - `docs/costs.md`
  - `specs/013-Governed-AI-Extraction/plan.md` y `tasks.md` (hunks de coste del bake-off)
  - Excluir `t02-silver-manifest.jsonl`, los ficheros del visor y este informe.
- **No hay BLOQUEANTE**; V-02 es `MAYOR` y bloquea el commit del runner, no el del visor. No hice commit ni push.
## Confirmación V-02 (runner)

> Esta sección sustituye el estado V-02/V-11 de la revisión anterior. No usé red, no modifiqué código y no leí ni toqué el JSONL/manifiesto que sigue generando el proceso de etiquetas.

### Veredicto final

**APTA.**

V-02 queda cerrado. El runner está listo para un commit atómico propio, con el alcance que se detalla abajo. V-01 a V-11 están cerrados; no hay `BLOQUEANTE` ni `MAYOR`.

### V-02: evidencia

- `bakeoff.redact_secrets` (`bakeoff.py:89-104`) incorpora `_DAPI_RE` (`dapi` + 8+), `_TOKEN_PREFIX_RE` y `_JWT_RE`; `sanitize_text` (`:124-141`) sigue redactando emails, teléfonos y cadenas largas. El PAT real de `.databrickscfg` mide 38 caracteres y empieza por `dapi`; el patrón `dapi` lo cubre y el test `test_sanitize_text_redacts_pat_and_api_keys_but_preserves_pii_in_raw` usa exactamente `dapi` + 34.
- `api-key`, `X-Api-Key` y `apiKey` están en `_JSON_SENSITIVE_RE`/`_ASSIGN_SENSITIVE_RE` y en `_SENSITIVE_KEYS` (`bakeoff.py:58-86`); el test cubre las tres formas.
- `redact_secrets_in_object` (`bakeoff.py:107-121`) redacta solo claves/secretos, no PII; `_save_raw` (`run_bakeoff.py:336-347`) lo aplica a `response`. El test `test_save_raw_redacts_secrets_but_keeps_scoring_text` confirma que conserva texto, email y teléfono, y redacta PAT, `api-key`, `access_token` y `X-Api-Key`.
- `status` documenta que las crudas locales pueden contener descripciones/PII, que se quedan fuera del repo y que solo se redactan secretos (`t02-bakeoff-status.md:89-96`). No hay secretos en el informe, las métricas ni el status; las crudas del smoke no contienen patrones de secreto.
- El token no se imprime ni se serializa en el flujo normal; la única ruta de error usa `sanitize_text`, que ahora cubre el PAT real.

### V-03 a V-11

| ID | Estado | Evidencia |
|---|---|---|
| V-01 | **CERRADO** | Visor source/seniority, tests y documentación (commit `57dd7c7`). |
| V-02 | **CERRADO** | `redact_secrets`/`redact_secrets_in_object`, tests de PAT 38, `api-key`/`X-Api-Key`/`apiKey` y crudas; status. |
| V-03 | **CERRADO** | Smoke final 22:52: 4/4 `ok`, 0 errores/fallbacks, `finish_reason=stop`, **0,007236 €**; `metrics.json`/`report.md` de 22:52:58; código final 22:49–22:52. |
| V-04 | **CERRADO** | Fallback 70B por código/capacidad; tests. |
| V-05 | **CERRADO** | PAT literal, `env:`/`profile:` no resueltos y documentados; tests. |
| V-06 | **CERRADO** | Reintentos 429/5xx con backoff; test. |
| V-07 | **CERRADO** | `docs/costs.md` con 0,007236 € y ~0,68 €; plan/tareas 0,65–0,68 €; no producción; factura `[NO VERIFICADO]`. |
| V-08 | **CERRADO** | Confianza de salario visible; test. |
| V-09 | **CERRADO** | Doc 12 `dev`/source/seniority y 6/6 fuera del visor. |
| V-10 | **CERRADO** | Informe marca `real`/`dry-run`; test. |
| V-11 | **CERRADO** | Tests de PAT 38, api-keys, crudas, source/seniority, salario y runner. |

### Tests y smoke

- `python -m pytest databricks_notebooks/tests/test_ai_bakeoff.py databricks_notebooks/tests/test_ai_spotcheck.py -q` → **26 passed in 0.83s**.
- Suite de IA (contrato, validación, seguridad, eval, cost, docs, labeling, spotcheck, bakeoff) → **158 passed in 3.53s**.
- `git diff --check HEAD` → **exit 0**.
- Smoke final contrastado con `...-local-data/t02-bakeoff-smoke`: 4/4 `ok`, `errors: []`, `fallbacks: []`, `finish_reason=stop`; coste 0,007236 €; 20B ~0,57–0,59 €/1.000 y 70B ~2,93–3,15 €/1.000; 360 ≈0,65 € y 0,68 € conservador. Coincide con `t02-bakeoff-status.md` y `docs/costs.md`.
- No se ejecutó la suite completa de `databricks_notebooks/tests`; no era el alcance de esta revisión.

### Secretos/PII y ficheros de etiquetas

- Informe, métricas, status y crudas del smoke: sin emails, teléfonos ni tokens; las crudas locales pueden contener PII de reclutadores y no se versionan.
- `labeling.py` y `make_model_labels.py` no se han tocado. `t02-silver-manifest.jsonl` sigue modificado por el proceso de etiquetas: **no lo he leído ni tocado y no debe entrar en este commit**.
- El HTML local puede estar desfasado respecto al código final del visor; no es parte del runner ni del commit.

### Commit atómico del runner

**Sí, listo.** Alcance exacto:

- `databricks_notebooks/ai_extraction/bakeoff.py`
- `databricks_notebooks/tests/test_ai_bakeoff.py`
- `specs/013-Governed-AI-Extraction/evidence/run_bakeoff.py`
- `specs/013-Governed-AI-Extraction/evidence/t02-bakeoff-status.md`
- `specs/013-Governed-AI-Extraction/evidence/t02-bakeoff-plan.md`
- `docs/costs.md` (filas T-02b/T-02 bake-off)
- `specs/013-Governed-AI-Extraction/plan.md` y `tasks.md`: **solo los hunks de coste del bake-off**.
- **Excluir:** `t02-silver-manifest.jsonl`, las etiquetas locales, `t02-silver-labels.md`, los hunks de spot-check de `plan.md`/`tasks.md`, el visor ya commitado (`57dd7c7`) y este informe.

Los hunks documentales:
- `docs/costs.md` y `t02-bakeoff-plan.md`: **sí** pueden ir en el commit del runner; son su coste/medición.
- `plan.md`/`tasks.md`: **solo los hunks de coste del bake-off**; los de spot-check deben ir con el visor o en un commit documental aparte (`git add -p`).
- `t02-silver-labels.md`: **no**; es documentación del visor (source/seniority/salario) y debe ir con el visor o en su propio commit documental.
- `verifier-T-02b-tools.md`: fuera del commit del runner; es el informe de verificación.

No hice commit ni push.