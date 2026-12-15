# Verificación T-02 — retry `dev`, `rescore-frozen` y pasada única `test`

- **Fecha:** 2026-12-15
- **Rama:** `spec/013-governed-ai-extraction`
- **HEAD revisado:** `c0ebc69` (diff sin commitear: 6 modificados + 4 sin trackear)
- **Veredicto:** **APTA** (sin `BLOQUEANTE`; 3 hallazgos `MENOR`)
- **Alcance:** revisión documental/offline sin red. No se modificó código, tests,
  `specs/` ni datos locales; solo se escribe este informe. Los crudos y etiquetas
  locales se leyeron sin imprimir textos de ofertas ni PII.

## Criterios

| # | Criterio | Severidad si falla | Resultado | Evidencia |
|---|---|---|---|---|
| 1 | `test` documentado como `passed=false` con sus 3 fallos exactos y 10/13 umbrales, sin maquillar | BLOQUEANTE | Cumple | `evidence/t02-test.md:6`, `:69-98`; `evidence.md:40`, `:180-193`; `convergence.md:20`, `:51`; `docs/costs.md:464-476` |
| 2 | Cifras de `test` exactas frente a los 60 crudos y `metrics.json`: 60/60 `ok`, 0 errores/fallbacks; 58 `stop`/2 `length`; 806/19/785; schema 57/60; evidencia 97,6427 %; alucinación 2,3573 %; languages F1 0,30; tokens 311098+42521; coste 0,203084 €/3,384730 €/1000; 0 PII; 3 schema-inválidas con IDs y errores; 37 `ok`/0 `abstained`/23 `invalid`; errores agregados 12/7/2/1/1/1 | BLOQUEANTE | Cumple | Recomputado desde `...\t02-test-v5-70b\runs` (60) y `metrics.json`; contrastado con `evidence/t02-test.md:13`, `:50-59`, `:63-98`, `:102-125`, `:129-142` y `evidence/t02-test-v5-70b-metrics.json` |
| 3 | `rescore-frozen` de `dev` (`passed=true`, 13/13) NO se presenta como cierre de T-02 ni recupera la fila truncada; se aclara que 2 de las 4 filas originales >120 no eran reparables y que el truncamiento persiste a 4000 tokens | BLOQUEANTE | Cumple | `evidence/t02-bakeoff-v5-frozen-dev.md:3-12`, `:69-85`, `:114-119`, `:125-144`, `:152-155`; `evidence.md:39`, `:163-179`; `convergence.md:51`; `docs/costs.md:449-463`; `tasks.md:232-266`, `:93` |
| 4 | Cifras de `dev`/retry exactas frente a los 90 crudos y `rescore-frozen.json`: 90/90 `ok`; 89 `stop`/1 `length`; 1280/25/1251; schema 87/90; evidencia 98,046875 %; alucinación 1,953125 %; 3 schema-inválidas con IDs; errores 16/9/4/1/1/2; tokens 474521+56807; 3,317603 €/1000; retry 5610+4000=9610, 89086,6 ms, 0,008153 €/8,1528 €/1000, `Unterminated string` | BLOQUEANTE | Cumple | Recomputado desde `...\t02-bakeoff-v5-70b\runs` (90), `rescore-frozen.json`, `retry-truncated-metrics.json`, `retry-truncated.log`, `retry.log`; contrastado con `evidence/t02-bakeoff-v5-frozen-dev.md:69-144` y `evidence/t02-bakeoff-v5-70b-frozen-metrics.json` |
| 5 | Costes y acumulado coherentes: 1,72 + 0,592934 + 0,296362 + 0,008153 + 0,203084 = 2,820533 ≈ 2,82 €; remanente ≈0,18 € de 3,0 €; smokes ≈2,85 €; total desarrollo ≈2,83 €; factura real `[NO VERIFICADO]`; histórico de `docs/costs.md` intacto | BLOQUEANTE | Cumple | Cálculo exacto reproducido; `docs/costs.md:449-484` (solo añade 3 viñetas; sin borrados); `evidence.md:264-283`; `spec.md:12-19`, `:296-306`, `:551-556`; `plan.md:27-34`, `:198-207`, `:331-338`; `tasks.md:205-211`, `:517-522` |
| 6 | No se tocan umbrales/prompt/modelo/código/tests para aprobar `test`; cambios limitados a la documentación de la tarea | BLOQUEANTE | Cumple | `git diff --name-only HEAD`: solo 6 `.md`; `git status --short`: solo esos 6 + 4 nuevos en `specs/.../evidence/`; `thresholds_v1.json` sin cambios (`git diff HEAD` vacío); `cli.py contract --check` rc 0 (`prompt_version=v5`, `schema_version=v1`, `model=llama-3.3-70b`, `max_tokens=4000`, `schema_valid_rate=0.95`) |
| 7 | T-02 sigue `[ ]`; `convergence.md` no marca RF-6/RF-7 como `Verde`; la CLI valida el formato | BLOQUEANTE | Cumple | `tasks.md:93` `- [ ] **T-02 ...**`; `convergence.md:20` RF-6 `En curso`, `:21` RF-7 `En curso`; `cli.py convergence --check` rc 0 (`rows=14`, `missing=[]`, `invalid=[]`, `ok=true`, `by_status`: `En curso 4`, `Verde 1` [solo RF-2], `Pendiente 9`) |
| 8 | JSON nuevos saneados: copias fieles de la fuente, solo agregados/umbrales/failures; sin `generated_at`, `labels`, rutas locales, textos, evidencias literales, PII ni errores con contenido | BLOQUEANTE | Cumple | `t02-test-v5-70b-metrics.json` == `metrics.json["results"][0]` exacto (mismas claves, mismos valores); `t02-bakeoff-v5-70b-frozen-metrics.json` == `rescore-frozen.json` exacto; 13 umbrales == `thresholds_v1.json` sin `_meta`; escaneo sin `C:\Users`, `aleja`, emails, tokens `sk-`/`dapi`, claves `generated_at`/`labels`, `TODO`/`FIXME` |
| 9 | Sin crudos, logs, etiquetas locales, PII ni credenciales en el diff; sin cambios de código fuera de lo documentado | BLOQUEANTE | Cumple | `git status --short` (6 M + 4 ??); escaneo de los 10 ficheros del diff sin hallazgos; `__pycache__` ignorados no entran en el diff |
| 10 | Coherencia entre `docs/costs.md`, `spec.md`, `plan.md`, `evidence.md`, `tasks.md`, `convergence.md`; solo cifras/estado, sin cambiar método | BLOQUEANTE | Cumple con observaciones `MENOR` | Cifras cruzadas coinciden en todos los ficheros; diffs de `spec.md`/`plan.md` solo actualizan coste, estado, evidencia y decisión (sin cambiar método). Ver hallazgos 1-3 |
| 11 | Limpieza del diff | BLOQUEANTE | Cumple | `git diff --check HEAD` rc 0 (solo avisos LF→CRLF de Git por `autocrlf`); JSON válidos y con salto de línea final |
| 12 | Suite IA del componente en verde y CLI de contrato/convergencia | BLOQUEANTE | Cumple | `pytest` (9 ficheros): **185 passed in 3.69s**; `contract --check` rc 0; `convergence --check` rc 0 |

## Hallazgos

- `MENOR — specs/013-Governed-AI-Extraction/evidence/t02-test.md:13 — Dice "09:57:57 → 10:08:46 (+01:00); duración total 642,9 s"; la diferencia entre `run-start.txt` (2026-12-15T09:57:57.5219206+01:00) y `metrics.json.generated_at` (2026-12-15T09:08:46+00:00 = 10:08:46+01:00) es 648,5 s. Los 642,9 s son la duración medida por el runner desde después de autenticar (`run_bakeoff.py:563`, `:661`; `run.log:68`). Sugerencia: "inicio 09:57:57; duración medida 642,9 s".`
- `MENOR — specs/013-Governed-AI-Extraction/evidence/t02-bakeoff-v5-frozen-dev.md:64 — Cita "`retry-truncated-report.md` / `metrics.json`", pero el JSON del retry es `retry-truncated-metrics.json`; el `metrics.json` de esa carpeta corresponde a la pasada de 90 `dev` (el propio doc usa el nombre correcto en `:30-31` y `:48-49`).`
- `MENOR — specs/013-Governed-AI-Extraction/evidence/t02-test.md:117` y `evidence/t02-bakeoff-v5-frozen-dev.md:137 — Llaman `evidence_too_long` a los errores de las filas schema-inválidas por maxLength; el error real emitido en esas filas es `root.<campo>.e: longer than 120 characters` (`validate.py:674-677`; `evidence_too_long` de `validate.py:591` solo aplica a filas schema-válidas). Los conteos (1 en `test`, 2 en `dev`) sí son correctos.`
- `INFO — specs/013-Governed-AI-Extraction/evidence/t02-test-v5-70b-metrics.json:77-79 — Incluye `prompt`, `model`, `combo` (presentes en `metrics.json.results[0]`), ausentes en el JSON histórico `t02-bakeoff-v5-70b-metrics.json`; son metadatos inocuos y sin PII.`
- `INFO — specs/013-Governed-AI-Extraction/evidence/t02-bakeoff-v5-frozen-dev.md:16 — "re-puntuación offline final posterior" no tiene timestamp en `rescore-frozen.json`/`.log`; el contenido (coste 3,3176 €/1000 y truncamiento a 4000 tokens) confirma que es posterior al retry y a `rescore-fixed`.`

## Reproducción de cifras (offline, script temporal fuera del repo)

### `test` (60 crudos `...\t02-test-v5-70b\runs` + `t02-labels-test.jsonl`)

- 60 ficheros `v5__70b__*.json`; `status=ok` 60, `error=None` 60, `fallback=""` 60; 60/60 emparejadas, 0 `missing`, 0 `unmatched`, 0 duplicadas.
- `finish_reason`: `stop` 58, `length` 2.
- Tokens: 311098 entrada + 42521 salida = 353619. Coste: **0,2030837963 €**; **3,3847299383 €/1000**.
- Valores: 806 extraídos, 19 con evidencia inválida, 785 aceptados; `evidence_check=substring`.
- Schema válido: 57/60 = **0,95**; evidencia válida 787/806 = **0,9764267990**; alucinación 19/806 = **0,0235732010**; languages F1 = **0,30**.
- `passed=false`, `failures` exactamente 3 (`evidence_valid_rate` 0,9764 < 0,98; `hallucination_rate` 0,0236 > 0,02; `languages_f1` 0,30 < 0,40); 10/13 umbrales cumplidos; `schema_valid_rate` cumple en el límite.
- 3 schema-inválidas:
  - `linkedin-4304179362`: `length`, 4000 tokens de salida (6010+4000), JSON inválido `Unterminated string starting at line 1 column 13990`.
  - `linkedin-4486866248`: `length`, 4000 tokens de salida (5630+4000), JSON inválido `Expecting value line 1 column 11680`.
  - `linkedin-4485483859`: `stop`, `root.languages[1].e: longer than 120 characters` (252 caracteres); no es subcadena normalizada de la descripción ni su `name`/`level` aparecen en ella.
- Errores agregados: `evidence_not_in_description` 12, `missing_evidence` 7, `invalid_json` 2, evidencia >120 1, `salary_without_amount` 1 (`linkedin-4456786856`, ruta `salary_mentioned`), `missing_reason` 1 (`multi-site-108420367`, ruta `contract`); 0 errores `pii_*`.
- Estado de validación: `ok=37`, `abstained=0`, `invalid=23` (3 schema-inválidas + 20 schema-válidas con algún valor rechazado).
- Métricas completas recomputadas coinciden exactamente con `metrics.json["results"][0]` y con la copia versionada; p50/p95 7984,2101/19930,6571 ms; coste/1000 3,384730 €.

### `dev` + retry (`...\t02-bakeoff-v5-70b\runs` + `t02-labels-dev.jsonl`)

- 90 ficheros; `status=ok` 90, 0 errores, 0 fallbacks; 90/90 emparejadas; `finish_reason`: `stop` 89, `length` 1.
- Tokens de las 90 crudas actuales: 474521 entrada + 56807 salida = 531328. Suma de coste de las 90 crudas actuales: 0,2985842593 € (3,3176028807 €/1000); `rescore-frozen.json` reproduce exactamente `passed=true`, `failures=[]`.
- Valores: 1280 extraídos, 25 con evidencia inválida, 1251 aceptados; evidencia válida 1255/1280 = **0,98046875**; alucinación 25/1280 = **0,01953125**; schema 87/90 = **0,9666666667**.
- 3 schema-inválidas:
  - `linkedin-4487131048`: `stop`, `root.benefits[2].e: longer than 120 characters` (133), no subcadena normalizada y `flexible_hours` no aparece en la descripción.
  - `linkedin-4488529527`: `stop`, `root.languages[0].e: longer than 120 characters` (191), no subcadena normalizada y `English`/`unknown` no aparecen en la descripción.
  - `linkedin-4489695428`: `length`, 4000 tokens de salida (5610+4000), JSON inválido `Unterminated string starting at line 1 column 509`.
- Errores agregados: `evidence_not_in_description` 16, `missing_evidence` 9, `salary_without_amount` 4, `missing_reason` 1 (en una de las 4 rutas de salario), `invalid_json` 1, evidencia >120 2; 0 `pii_*`; 1251 = 1280 − 25 − 4.
- Retry (`v5__70b__linkedin-4489695428.json`): `status=ok`, `fallback=""`, `error=None`, `latency_ms=89086,589`, `usage=5610+4000=9610` (coincide con `response.usage.total_tokens=9610`), `finish_reason=length`; coste exacto **0,0081527778 €** (8,1527778 €/1000); JSON inválido `Unterminated string`. `retry.log` muestra la pasada previa con 5610+2400 para esa fila, coherente con que el retry sobrescribió la cruda y `runs` quedó con 90 ficheros.
- Nota contable verificada: el gasto incremental del retry es 0,008153 € (coste de la llamada), y el acumulado usa 0,296362 + 0,008153; el `3,3176 €/1000` de las 90 crudas actuales refleja que la fila antigua (≈0,00593 €) fue reemplazada. Los docs lo explican y no mezclan ambas cifras.

### Acumulado y smokes

- 1,72 + 0,592934 + 0,296362 + 0,008153 + 0,203084 = **2,820533 ≈ 2,82 €**; remanente 3,0 − 2,820533 = **0,179467 ≈ 0,18 €**; con smokes 0,018 + 0,007236 + céntimos del piloto = 2,845769 ≈ **2,85 €**; total desarrollo ≈0,01 + 2,82 = **2,83 €**. Todo dentro del techo de T-02 (3,0 €) y del global (5 €).
- Precios comprobados en `databricks_notebooks/ai_extraction/cost.py:16,20`: 70B 0.50/1.50 USD/M y 1.08 USD/EUR; la factura real sigue `[NO VERIFICADO]`.

### JSON nuevos y saneamiento

- `evidence/t02-test-v5-70b-metrics.json` (2375 bytes): mismas claves y valores que `metrics.json["results"][0]`; sin `generated_at`, `labels`, `prompts`, `models`, `profile`, `max_tokens`, `dry_run`, `errors`, `fallbacks`; incluye `thresholds` (13 claves con los valores de `thresholds_v1.json`), `failures` (3) y `passed=false`.
- `evidence/t02-bakeoff-v5-70b-frozen-metrics.json` (1919 bytes): idéntico byte a byte en contenido JSON a `rescore-frozen.json`; mismas claves que el `evidence/t02-bakeoff-v5-70b-metrics.json` histórico (15 claves, sin `prompt`/`model`/`combo`).
- Escaneo de los 10 ficheros del diff: sin rutas `C:\Users`, sin `aleja`, sin emails, sin tokens/credenciales, sin `TODO`/`FIXME`; las apariciones de `generated_at`/`labels` son prosa explicando que se omiten. No hay descripciones, títulos, empresas, evidencias literales ni PII; solo IDs de oferta y agregados.

## Cambios de los que enterarse

- El JSON saneado de `test` añade `prompt`, `model` y `combo` respecto al JSON histórico de `dev`; son metadatos sin riesgo.
- En `dev`, el coste/1.000 versionado (3,3176 €) no es el gasto acumulado de las 90 llamadas: la cruda de `linkedin-4489695428` se sobrescribió y el acumulado suma 0,296362 € (pasada original) + 0,008153 € (retry). No hay doble conteo en los docs.
- `schema_valid_rate` en `test` es 0,95 exacto (57/60): pasa solo en el límite con el umbral ≥0,95; los 3 fallos son `evidence_valid_rate`, `hallucination_rate` y `languages_f1`.
- `evidence.md` retoca dos frases históricas de la entrada de congelación para cambiar "`test` pendiente/no ejecutado" por "en ese momento no ejecutada"; el significado histórico se conserva.
- `tasks.md`/`plan.md` suben el total de desarrollo esperado de ~3,4 € a ~3,6 €; el consumido según `evidence.md` es ~2,83 € (esperado vs consumido, coherente).
- La pasada `test` real no se re-ejecutó (sin red); la verificación es de artefactos locales y recomputación offline.

## Fallos y riesgos

- **Hechos verificados:** todas las cifras núcleo de `test` y `dev`/retry reproducen exactamente desde los crudos y las etiquetas locales; `test` queda `passed=false` sin maquillar; T-02 sigue abierta; no hay cambios de código, tests, umbrales, prompt ni modelo; los JSON son copias fieles y saneadas; tests y CLIs en verde; sin secretos ni PII en el diff.
- **Riesgos:** ninguno bloqueante. Los 3 hallazgos `MENOR` son imprecisiones de redacción/etiquetado de errores y una referencia de nombre de fichero; conviene corregirlos antes del commit si se quiere máxima exactitud, pero no alteran ninguna afirmación de resultado, coste ni estado.
- No se detecta contradicción entre documentos ni presentación del `passed=true` de `dev` como cierre de T-02.

## No verificado

- `[NO VERIFICADO]` Factura real de Databricks/OpenCode Go (requiere consola de facturación; sin red). Los costes son suma de `usage` con precios de lista.
- `[NO VERIFICADO]` La ejecución real contra los endpoints (no se repitieron llamadas; sin red/credenciales). Los artefactos crudos, logs y métricas son consistentes entre sí, pero su origen remoto no se revalida aquí.
- `[NO VERIFICADO]` Auditoría manual de PII dentro de los 150 crudos/etiquetas locales (no se imprimieron textos); se verificó que `validate.validate_extraction` no emite errores `pii_*` y que los ficheros versionados no contienen PII ni textos.
- `[NO VERIFICADO]` Calidad absoluta/umbrales absolutos y detección fiable de nombres propios (ya marcados en los docs como `[NO VERIFICADO]` hasta T-12).

## Comandos y resultados

1. Suite IA (9 ficheros):
   `python -m pytest databricks_notebooks/tests/test_ai_bakeoff.py databricks_notebooks/tests/test_ai_contract.py databricks_notebooks/tests/test_ai_cost.py databricks_notebooks/tests/test_ai_docs.py databricks_notebooks/tests/test_ai_eval.py databricks_notebooks/tests/test_ai_labeling.py databricks_notebooks/tests/test_ai_security.py databricks_notebooks/tests/test_ai_spotcheck.py databricks_notebooks/tests/test_ai_validation.py -q`
   → **185 passed in 3.69s**.
2. `python databricks_notebooks/ai_extraction/cli.py contract --check`
   → rc 0; `prompt_version=v5`, `schema_version=v1`, `model=llama-3.3-70b`, `endpoint=databricks-meta-llama-3-3-70b-instruct`, `max_tokens=4000`, `thresholds.schema_valid_rate=0.95`, `thresholds` coincidentes con `thresholds_v1.json`, `errors=[]`.
3. `python databricks_notebooks/ai_extraction/cli.py convergence --check specs/013-Governed-AI-Extraction/convergence.md`
   → rc 0; `rows=14`, `missing=[]`, `invalid=[]`, `ok=true`, `by_status: {"En curso": 4, "Verde": 1, "Pendiente": 9}`; "Convergencia completa: 14/14 RF con estado y evidencia."
4. `git diff --check HEAD`
   → rc 0; sin errores de whitespace (solo avisos LF/CRLF de Git).
5. `git status --short`
   → `M docs/costs.md`; `M specs/013-Governed-AI-Extraction/{convergence,evidence,plan,spec,tasks}.md`; `?? specs/013-Governed-AI-Extraction/evidence/t02-bakeoff-v5-70b-frozen-metrics.json`, `t02-bakeoff-v5-frozen-dev.md`, `t02-test-v5-70b-metrics.json`, `t02-test.md`. Sin cambios de código/tests/umbrales.
6. Recomputación offline propia (script temporal en `%TEMP%`, sin tocar el repo ni `local-data`) sobre 60 crudos `test` y 90 crudos `dev` + etiquetas locales:
   → reprodujo exactamente métricas, fallos, `passed`, conteos, tokens, costes, IDs schema-inválidos, errores agregados, PII=0 y retry; resultado reflejado en las tablas de este informe.
7. Comparación de JSON versionados frente a fuentes locales:
   → `t02-test-v5-70b-metrics.json == metrics.json["results"][0]` (True); `t02-bakeoff-v5-70b-frozen-metrics.json == rescore-frozen.json` (True); umbrales == `thresholds_v1.json` sin `_meta` (True).
## Re-verificación (correcciones de los 3 `MENOR`)

- **Fecha:** 2026-12-15 (posterior a este informe). Sin red, sin commit/push.
- **Alcance:** `git status --short` y timestamps confirman que solo se modificaron
  `evidence/t02-test.md` (9792 → 10125 bytes, mtime 10:30:38) y
  `evidence/t02-bakeoff-v5-frozen-dev.md` (9351 → 9593 bytes, mtime 10:30:38);
  el resto de docs del diff mantiene su mtime anterior y los dos JSON nuevos
  conservan exactamente sus bytes (2375 y 1919). Sin cambios de código, tests,
  umbrales, prompt ni modelo.
- **MENOR 1 (duración `test`):** corregido en `evidence/t02-test.md:13-16`:
  distingue **648,5 s de pared** entre `run-start.txt` (09:57:57) y
  `metrics.json.generated_at` (10:08:46 +01:00; diferencia exacta 648,478 s) de
  los **642,9 s** reportados por el runner (`run.log`, medidos desde después de
  autenticar; `run_bakeoff.py:563,661`). Exacto.
- **MENOR 2 (nombre del JSON del retry):** corregido en
  `evidence/t02-bakeoff-v5-frozen-dev.md:64`: ahora cita
  `retry-truncated-report.md` / `retry-truncated-metrics.json` (fichero existente
  en `...\t02-bakeoff-v5-70b\`). Exacto.
- **MENOR 3 (etiqueta `evidence_too_long`):** corregido en
  `evidence/t02-test.md:120-123` (error de schema
  `root.languages[1].e: longer than 120 characters`: 1) y
  `evidence/t02-bakeoff-v5-frozen-dev.md:135-143` (errores de schema >120: 2 en
  `root.benefits[2].e` y `root.languages[0].e`), con la aclaración de que
  `evidence_too_long` (`validate.py:591`) solo aplica a filas schema-válidas y
  estas son schema-inválidas. Conteos 1 y 2 intactos y verificados frente a los
  crudos. Exacto.
- **Comprobación adicional:** los 4 ficheros nuevos no tienen trailing
  whitespace, tabuladores, rutas locales, PII ni secretos; los JSON no han
  cambiado. Las menciones "642,9 s" que quedan en `docs/costs.md:467`,
  `evidence.md:182` y `tasks.md:252` no contradicen la corrección: citan la
  duración reportada por el runner, no el intervalo de pared.
- **Comandos:**
  - `python -m pytest databricks_notebooks/tests/test_ai_docs.py -q` → **12 passed in 0.72s** (rc 0).
  - `python databricks_notebooks/ai_extraction/cli.py convergence --check specs/013-Governed-AI-Extraction/convergence.md` → rc 0; `rows=14`, `missing=[]`, `invalid=[]`, `ok=true`, `En curso 4 / Verde 1 / Pendiente 9`.
  - `git diff --check HEAD` → rc 0 (solo avisos LF/CRLF de Git).
- **Veredicto actualizado:** **APTA**, sin `BLOQUEANTE` ni `MAYOR`; los 3
  hallazgos `MENOR` quedan cerrados (permanecen solo los 2 `INFO`).