# Verificacion independiente - T-02 cierre previo a `test`

> **Fecha:** 2026-12-15. Worktree `talent-market-lens-013`, rama
> `spec/013-governed-ai-extraction`, spec activa `specs/013-Governed-AI-Extraction/`.
> **Alcance:** diff acumulado SIN COMMITEAR en `HEAD` (13 ficheros modificados +
> 1 nuevo: `specs/013-Governed-AI-Extraction/evidence/t02-thresholds.md`),
> contrastado con T-02 de `tasks.md`, la spec 013, `docs/constitution.md` y las
> decisiones aprobadas de `handoff-t02-cierre-schema095.md`.
> **Restricciones:** sin red, sin modificar codigo ni `specs/` (solo este
> informe), sin commit ni push.

## Veredicto

**APTA** - **0 BLOQUEANTE**, **0 MAYOR**, **5 MENOR**.

El diff cumple T-02 (cierre previo a la pasada `test`): contrato congelado
(`prompt_v5`/`schema_v1`/`llama-3.3-70b`/`MAX_TOKENS=4000`), reparacion de
evidencia >120 sin aceptar evidencia inventada, umbrales calibrados con
`schema_valid_rate: 0.95` (aprobacion explicita 2026-12-15), docs coherentes con
`test` no ejecutado y T-02 abierta (`[ ]`), y tests en verde. Los 5 MENOR no
impiden el commit; se detallan abajo.

## Tabla de criterios

| # | Criterio | Resultado | Severidad | Evidencia |
|---|---|---|---|---|
| 1 | Alcance del diff y constitucion | CUMPLE | - | Solo `databricks_notebooks/ai_extraction/{contract.py,thresholds_v1.json,validate.py}`, `databricks_notebooks/tests/test_ai_{contract,eval,validation}.py` y docs de `specs/013-Governed-AI-Extraction/`. Sin dependencias nuevas; logica pura en `ai_extraction` y CLI solo coordina (`cli.py:51-69`); comentarios/codigo en ingles, docs en espanol. |
| 2 | `validate.py`: reparacion de evidencia >120 | CUMPLE con observacion (H-02 MENOR) | MENOR | `validate.py:477-505,515-543`: solo repara si `evidence_norm in description_norm` (subcadena normalizada exacta) o si el valor/alias aparece en `description_norm` (`_first_value_match`, `_window_around_value`); usa exclusivamente `description` (nunca titulo/metadata); prefijo solo con `len(evidence) > max_chars and is_substring`; no-subcadena queda rechazada. Re-escaneo PII antes y despues de reparar (`validate.py:659-671`) y dentro de ventanas (`validate.py:296-314,331-333`). Tests nuevos en `test_ai_validation.py:750-870` (51 tests del fichero, ver comandos) y existentes en `test_ai_security.py:161-194`. Verificado a mano: PII introducida por ventana -> `invalid`/`pii_email`/`normalized={}`; no-subcadena >120 -> `invalid` por `longer than 120`; subcadena exacta sin alias -> recorte <=120. |
| 3 | `contract.py` congelado y `PROMPT_CANDIDATES` | CUMPLE con observacion (H-03 MENOR) | MENOR | `contract.py:13-31`: `PROMPT_VERSION="v5"`, `SCHEMA_VERSION="v1"`, `MODEL="llama-3.3-70b"`, `ENDPOINT="databricks-meta-llama-3-3-70b-instruct"`, `MAX_TOKENS=4000`, `PROMPT_PATH=prompt_v5.md`; candidatos v1..v5 conservados (`v1` apunta explicitamente a `prompt_v1.md`; `v5 == PROMPT_PATH`). `load_candidate` valida version y schema (`contract.py:118-139`) y `contract_summary` expone `max_tokens` (`contract.py:234-256`). `cli.py contract --check` rc 0 con `prompt_version=v5`, `schema_version=v1`, `model=llama-3.3-70b`, `endpoint=databricks-meta-llama-3-3-70b-instruct`, `max_tokens=4000`, `prompt_candidates=[v1..v5]`, `errors=[]`. Tests: `test_ai_contract.py:33-43,328-350,389-404`. |
| 4 | `thresholds_v1.json` valores y meta | CUMPLE con observacion (H-01/H-05 MENOR) | MENOR | `thresholds_v1.json:10-22`: 13 claves exactas y valores aprobados (`schema_valid_rate` 0.95, `evidence_valid_rate` 0.98, `hallucination_rate` 0.02, `skills_f1` 0.45, `skills_must_f1` 0.40, `seniority_accuracy` 0.60, `years_within_1_accuracy` 0.80, `education_accuracy` 0.80, `languages_f1` 0.40, `benefits_f1` 0.55, `ai_usage_accuracy` 0.75, `salary_accuracy` 0.85, `coverage` 0.70), comprobado por script 13/13. Meta (`:2-9`): `status=provisional`, `approved_at=2026-12-15`, aprobacion explicita con bajada 0.99->0.95 y `[NO VERIFICADO]` hasta T-12. `test_ai_contract.py:102-118` no fija `schema_valid_rate == 0.95` ni los 13 valores (H-01). |
| 5 | Tests del componente | CUMPLE con observacion (H-01 MENOR) | MENOR | Suite IA de 9 ficheros: `180 passed in 3.37s`. `test_ai_validation.py` solo: `51 passed in 1.05s` (coincide con `evidence.md:36`). Tests nuevos no vacios ni `assert True`; `test_ai_eval.py:88-90` pasa `thresholds={"skills_f1": 0.8}` explicito para preservar la intencion del test tras bajar `skills_f1` a 0.45. Sin `TODO`/`FIXME`/stubs nuevos. |
| 6 | Docs: coherencia, historicos, T-02 abierta y `test` no ejecutado | CUMPLE con observacion (H-04/H-05 MENOR) | MENOR | `tasks.md:93` T-02 sigue `[ ]`; `tasks.md:211-227` y `evidence.md:140-157` dicen que `test` no se ha ejecutado; `convergence.md:15,20-21` RF-1/RF-6/RF-7 siguen `En curso`; `evidence/t02-thresholds.md` refleja 2 de 4 filas originales no reparables (no subcadenas exactas), 1 JSON truncado a 2400 tokens y 2 reparadas; tabla de umbrales coincide con el JSON; `t02-bakeoff-plan.md:16-22` y `t02-prompt-v5.md:4-9` marcan el estado antiguo como historico con nota de actualizacion (no se falsean). Restos menores: `plan.md:227` (`model_v1`) y `thresholds_v1.json:6` (menciona "human spot-check/T-12" aunque el spot-check cerro el 2026-12-14). |
| 7 | PII, secretos, datos locales/crudos | CUMPLE | - | Escaneo del diff anadido: 0 rutas locales absolutas (`C:\Users`, `/Users`, `aleja`), 0 tokens/credenciales (`dapi...`, `sk-...`, `ghp_`, `AKIA`, `Bearer`), 0 telefonos; unicas coincidencias de email: `jobs@example.com` sintetico en tests (`test_ai_validation.py:861`, ya usado en `test_ai_security.py`/`test_ai_eval.py`). Sin descripciones, titulos, empresas ni evidencias literales en el diff ni en `evidence/t02-thresholds.md` (solo agregados e IDs LinkedIn ya presentes en evidencia previa). Datos locales revisados sin volcar contenido: etiquetas `expected` sin PII (0/150), `labeler="model:deepseek-v4-pro"` y `draft=true` en 150/150; las descripciones crudas locales si contienen contactos PII (3 `dev` + 5 `test`) y siguen fuera del repo. |
| 8 | `convergence.md` y coherencia con lo verificado | CUMPLE | - | `cli.py convergence --check specs/013-Governed-AI-Extraction/convergence.md` rc 0 (`rows=14`, `missing=[]`, `invalid=[]`, `by_status={En curso: 4, Verde: 1, Pendiente: 9}`). RF-6/RF-7 en `En curso`, `test` no ejecutado, absolutos `[NO VERIFICADO]` hasta T-12. Verificado offline: con el nuevo `thresholds_v1.json` el `rescore` de `v5/70b` en `dev` da `passed=true`, `failures=[]` (13/13 umbrales). |

## Hallazgos del diff

- `MENOR - databricks_notebooks/tests/test_ai_contract.py:102-118 - test_thresholds_declare_the_plan_objectives solo fija 4 de los 13 valores (skills_f1, seniority_accuracy, ai_usage_accuracy, coverage) y NO afirma schema_valid_rate == 0.95, que es el cambio aprobado clave. Si alguien revierte schema_valid_rate a 0.99 el JSON seguiria en rango y la suite seguiria pasando (no hay otro test que lo fije). Sugerencia: comparar el dict completo de 13 claves contra los valores aprobados o al menos anadir schema_valid_rate/evidence_valid_rate/hallucination_rate. El valor en el JSON es correcto (0.95).`
- `MENOR - databricks_notebooks/ai_extraction/validate.py:450-453,496,534 - al eliminar la variable allow_prefix se amplia el recorte a prefijo exacto a todos los bloques (antes solo education/salary_mentioned; seniority/years/contract/ai_usage tenian allow_prefix=False). Consecuencia verificada a mano: seniority "Senior" con evidencia >120 que es subcadena exacta de la descripcion pero que no menciona seniority (valor solo en el titulo) ahora se recorta a prefijo <=120 y la fila pasa a ok, cuando antes se rechazaba por longitud. Es coherente con la regla aprobada ("prefijo exacto si la evidencia original es subcadena normalizada exacta"), con el docstring (`:450-453`) y con el validador de subcadena existente (que ya aceptaba subcadenas cortas no relacionadas), pero conviene que la persona sea consciente del debilitamiento en seniority/title-only. No hay test directo de la rama prefijo para bloques escalares seniority/years/salary_mentioned (si para items, ai_usage y contract).`
- `MENOR - databricks_notebooks/ai_extraction/contract.py:18-19 (vs databricks_notebooks/ai_extraction/bakeoff.py:225 y specs/013-Governed-AI-Extraction/evidence/run_bakeoff.py:496-505) - MAX_TOKENS=4000 queda congelado y expuesto por contract --check, pero ningun ejecutor lo consume todavia: bakeoff.request_body y run_bakeoff.py siguen con default max_tokens=1200, --prompt both y --model both (T-04 aun no existe). La siguiente pasada test debe pasar explicitamente --prompt v5 --model 70b --max-tokens 4000 (como ya indica el handoff); no hay guarda automatica que impida ejecutar sin esos flags. No bloquea T-02 (el congelado es declarativo y esta probado), pero debe cablearse a contract.MAX_TOKENS en T-04.`
- `MENOR - specs/013-Governed-AI-Extraction/plan.md:227 - el texto vigente dice "se congela en prompt_v5, schema_v1 y model_v1 (llama-3.3-70b)": model_v1 no existe como artefacto/constante (el diff cambio prompt_v1 por prompt_v5 pero dejo model_v1). Aclarar a MODEL/llama-3.3-70b.`
- `MENOR - databricks_notebooks/ai_extraction/thresholds_v1.json:6 - la cadena _meta.approval dice "until the human spot-check/T-12" aunque el spot-check humano cerro el 2026-12-14 y el resto de docs actualizados dicen "hasta T-12" (p. ej. plan.md:243, evidence/t02-thresholds.md:44-46). No es falso (los umbrales absolutos siguen [NO VERIFICADO]) pero es redaccion residual; dejarlo en "until T-12".`

## Cumplimiento por criterio (evidencia detallada)

### 1. `validate.py` - regla de reparacion

- `EVIDENCE_MAX_CHARS = 120` (`validate.py:25`); reparacion en `repair_evidence` (`validate.py:415-543`).
- Subcadena: `is_substring = bool(evidence_norm) and evidence_norm in description_norm` (`:478` bloques, `:516` items). Si es subcadena y `len <= max_chars` no se toca (`:479-480`, `:517-518`).
- Valor/alias: `_supported_texts_for_block` / `_supported_texts_for_item` (`:351-396`) solo usan el bloque/item y la descripcion; `_first_value_match(description_norm, supported)` (`:482`, `:520`) busca el valor/alias en la descripcion; `_window_around_value` recorta siempre `description[start:end]` (`:254-314`) y exige `_fragment_supports` (`:271`). No se usa `title`, `company_name` ni metadata (esos campos ni se reciben en `validate_extraction`/`repair_evidence`).
- Prefijo: solo si `len(evidence) > max_chars and is_substring` (`:496`, `:534`), con `_prefix_window` (`:317-333`) que devuelve `None` si el fragmento tiene PII o supera 120; el fragmento es un slice literal de `description`.
- No-subcadena: si no hay match de valor/alias y no es subcadena, no se repara; queda y se rechaza (schema `maxLength` 120 o `evidence_not_in_description`). Test `test_overlong_non_substring_item_evidence_is_not_repaired_and_is_rejected` (`test_ai_validation.py:831-842`).
- PII: escaneo crudo antes de reparar (`validate.py:659-663`), escaneo tras reparar (`:665-671`) y rechazo temprano si hay `pii_*`; tests `test_overlong_exact_substring_evidence_with_pii_is_rejected` (`test_ai_validation.py:858-870`) y `test_repaired_evidence_near_an_email_is_rejected_without_serializing_it` / `...phone...` (`test_ai_security.py:161-194`). Verificado a mano: descripcion con `Python required. Contact <email> ...` + evidencia parafraseada -> `status=invalid`, `pii_email`, `normalized={}`.
- Tests nuevos (7): `test_overlong_exact_substring_items_without_alias_are_trimmed`, `...items_around_the_supported_value_are_trimmed`, `test_overlong_exact_substring_ai_usage_and_contract_without_alias_are_trimmed`, `test_overlong_exact_substring_ai_usage_around_the_value_is_trimmed`, `test_overlong_non_substring_item_evidence_is_not_repaired_and_is_rejected`, `test_overlong_exact_substring_evidence_with_pii_is_rejected` (`test_ai_validation.py:750-870`); todos con assertions reales sobre `status`, `schema_valid`, longitud <=120, presencia en descripcion y `normalized == {}` en rechazos.

### 2. `contract.py` y CLI

- Constantes en `contract.py:13-19`; rutas y candidatos en `:22-31`; `PROMPT_CANDIDATES` incluye v1..v5; `load_candidate("v1")` sigue funcionando y `v5` es el activo (`test_ai_contract.py:145-190,264-350`).
- `contract_summary` anade `"max_tokens": MAX_TOKENS` (`contract.py:244`) y `cli.py:51-69` imprime el JSON y devuelve 0; comprobado por ejecucion real (`contract --check`).
- `validate_contract()` valida existencia de artefactos, versiones de prompt/schema, campos del schema, umbrales requeridos y precio del modelo (`contract.py:163-231`); devuelve `[]`.

### 3. `thresholds_v1.json`

- 13 claves y valores comprobados uno a uno contra la lista aprobada del handoff/encargo: coinciden exactamente (script de comparacion: `thresholds_match_approved=True`, sin claves extra ni faltantes).
- `_meta`: `version=v1`, `status=provisional`, `approved_at=2026-12-15`, `approval` explicita sobre bajada 0.99->0.95, `rescore-fixed` 87/90 y `[NO VERIFICADO]` hasta T-12; `note` deja constancia de 2 de 4 filas originales no reparables y 1 truncada a 2400 tokens. Correcto en cuanto a datos; ver H-05 por redaccion del spot-check.

### 4. Docs

- `spec.md:243-260` recoge bake-off 2x2, pasada `v5/70b`, congelado y `schema_valid_rate >= 0,95`; `spec.md:291-298` coste y `test` no ejecutado; `spec.md:516-524` criterios de finalizacion actualizados.
- `plan.md`: modelo congelado Llama 3.3 70B (`:36-40`), parametros `MAX_TOKENS=4000` (`:168-177`), decision (`:226-232`), tabla de umbrales calibrada (`:243-263`), coste/hard stops (`:297-316`), `version_id` con endpoint congelado (`:381-389`), evidencia y pendientes (`:544-568`). Solo H-04 (`model_v1` en `:227`).
- `tasks.md`: T-02 sigue `[ ]` (`:93`); entregables (`:121-125`), hecho cuando (`:133-139`), evidencia y estado 2026-12-15 (`:140-227`); dependencias (`:466-467`); presupuesto (`:478`). Coherente con T-02 abierta hasta `test`.
- `evidence.md`: filas 2026-12-15 (`:35-38`) y narrativa `:140-157`; afirma `test_ai_validation.py` 51 passed (verificado: 51 passed), etiquetas locales 150/150 ok sin PII y `labeler`/`draft` intactos (verificado offline), `test` no ejecutado y T-02 abierta (`[ ]`).
- `evidence/t02-thresholds.md` (nuevo): tabla calibracion vs `thresholds_v1.json` y v5/70b (94.44 % inicial) y linea base; justificacion por metrica; nota de aprobacion 0.95; seccion de reparacion >120; constata 2 de 4 filas originales no reparables por no ser subcadenas normalizadas exactas (`linkedin-4487131048` `benefits[2]`, `linkedin-4488529527` `languages[0]`) y 1 JSON truncado a 2400 tokens (`linkedin-4489695428`, `finish_reason=length`); 2 reparadas (`linkedin-4474688606` `benefits`, `linkedin-4484203067` `benefits` + `ai_usage`); `test` no ejecutado. Todo verificado offline (ver abajo).
- Historicos: `evidence/t02-bakeoff-plan.md:16-22` y `evidence/t02-prompt-v5.md:4-9` anaden nota historica/actualizacion sin borrar el contenido 2026-12-14; `t02-bakeoff-v5.md` y `t02-bakeoff-v5-70b-metrics.json` no se tocan. No se falsean cifras historicas.
- `convergence.md`: `convergence --check` rc 0; RF-1/RF-6/RF-7 `En curso` con notas honestas (`test` no ejecutado, absolutos `[NO VERIFICADO]` hasta T-12); historial anade dos filas 2026-12-15 con resultado `En curso`, no `Verde`.

## Comandos ejecutados y resultados

1. `python -m pytest databricks_notebooks/tests/test_ai_bakeoff.py databricks_notebooks/tests/test_ai_contract.py databricks_notebooks/tests/test_ai_cost.py databricks_notebooks/tests/test_ai_docs.py databricks_notebooks/tests/test_ai_eval.py databricks_notebooks/tests/test_ai_labeling.py databricks_notebooks/tests/test_ai_security.py databricks_notebooks/tests/test_ai_spotcheck.py databricks_notebooks/tests/test_ai_validation.py -q`
   -> `180 passed in 3.37s` (rc 0).
2. `python databricks_notebooks/ai_extraction/cli.py contract --check`
   -> rc 0; `status=ok`, `prompt_version=v5`, `schema_version=v1`, `model=llama-3.3-70b`, `endpoint=databricks-meta-llama-3-3-70b-instruct`, `max_tokens=4000`, `prompt_candidates=[v1,v2,v3,v4,v5]`, `thresholds.schema_valid_rate=0.95`, `errors=[]`.
3. `python databricks_notebooks/ai_extraction/cli.py convergence --check specs/013-Governed-AI-Extraction/convergence.md`
   -> rc 0; `rows=14`, `missing=[]`, `invalid=[]`, `by_status={En curso:4, Verde:1, Pendiente:9}`, `ok=true`.
4. `git diff --check HEAD`
   -> rc 0 (solo avisos informativos de Git en Windows `LF will be replaced by CRLF`; sin errores de whitespace).
5. `git status --short`
   -> 13 ficheros `M` esperados + `?? specs/013-Governed-AI-Extraction/evidence/t02-thresholds.md`; ningun artefacto fuera de alcance (el presente informe se anade como `?? specs/013-Governed-AI-Extraction/verifier-T-02-cierre.md`).
6. `python -m pytest databricks_notebooks/tests/test_ai_validation.py -q`
   -> `51 passed in 1.05s` (confirma la cifra de `evidence.md:36`).
7. Comprobaciones offline extra (sin red, sin escribir en el repo; salida en `%TEMP%`):
   - Re-ejecucion de `specs/013-Governed-AI-Extraction/evidence/rescore_bakeoff.py --prompt v5 --model 70b` sobre los 90 crudos locales `dev` y `t02-labels-dev.jsonl` con el `thresholds_v1.json` actual: `samples=90`, `predictions_matched=90`, `predictions_missing=0`, `raw_error_files=0`, `passed=true`, `failures=[]`; metricas: schema 0.9667 (87/90), evidencia 0.9805, alucinacion 0.0195, skills F1 0.4891, must F1 0.4312, seniority 0.6444, years 0.8913, education 0.8444, contract 0.5000, ai_usage 0.8222, salary 0.9111, languages F1 0.4793, benefits F1 0.6366, cobertura 0.9667, coste/1000 3.2929 EUR. Coincide con el `rescore-fixed.json` local (que conserva `thresholds.schema_valid_rate=0.99`, `passed=false` y 1 fallo de schema, como describen los docs).
   - Recuento por fila de los 90 crudos `v5/70b` con descripcion: 87/90 schema-validas; 3 schema-invalidas = `linkedin-4487131048` (`benefits[2].e` >120), `linkedin-4488529527` (`languages[0].e` >120) y `linkedin-4489695428` (JSON truncado, `finish_reason=length`). Las 2 filas reparadas por la regla nueva (`linkedin-4474688606` `benefits[4]` y `linkedin-4484203067` `benefits[4]` + `ai_usage`; ademas `skills[11]` de esta ultima ya casaba por ventana) quedan schema-validas. Coincide exactamente con `evidence/t02-thresholds.md:110-137`.
   - Etiquetas locales (solo agregados): `t02-labels-dev.jsonl` 90 filas, 90 `ok`, 0 errores; `t02-labels-test.jsonl` 60 filas, 60 `ok`, 0 errores; splits 90 `dev` / 60 `test`; `labeler=model:deepseek-v4-pro` en 150/150; `draft=true` en 150/150; PII en `expected` 0/150 (las descripciones crudas locales contienen contactos en 3 dev + 5 test, no versionados).
   - Pruebas adversariales manuales de `validate_extraction`: PII introducida por ventana -> `invalid`/`pii_email`/`normalized={}`; evidencia >120 no-subcadena -> `invalid` (`longer than 120`); evidencia >120 subcadena exacta sin alias -> `ok` con recorte <=120; seniority con evidencia >120 subcadena sin mencionar seniority -> `ok` con prefijo (ver H-02).
   - Escaneo del diff anadido: 0 rutas locales absolutas, 0 tokens/credenciales, 0 telefonos, unico email sintetico `jobs@example.com` en tests.

## Cambios de los que debo enterarme

- **Contrato activo global cambiado:** `contract.PROMPT_VERSION` pasa de `v1` a `v5`, `PROMPT_PATH` de `prompt_v1.md` a `prompt_v5.md`, `MODEL` de `gpt-oss-20b` a `llama-3.3-70b`, `ENDPOINT` a `databricks-meta-llama-3-3-70b-instruct`, y se anade `MAX_TOKENS=4000`. Cualquier codigo que use los defaults de `contract` (o `contract.load_prompt()` sin ruta) cambia de prompt/modelo; los candidatos historicos siguen accesibles via `load_candidate`.
- **`MAX_TOKENS` es declarativo por ahora:** el runner de bake-off sigue con defaults historicos (`--prompt both`, `--model both`, `--max-tokens 1200`); la pasada `test` debe invocar explicitamente `--prompt v5 --model 70b --max-tokens 4000` (y `--split test` cuando exista el cambio de T-02 paso 4). T-04 deberia consumir `contract.MAX_TOKENS` y los defaults activos.
- **Semantica de reparacion ampliada:** se elimina `allow_prefix`; para todos los bloques e items, una evidencia >120 que sea subcadena normalizada exacta se recorta a prefijo <=120 aunque el valor/alias no aparezca en la descripcion. Sigue sin aceptarse evidencia inventada/no-subcadena; el PII se re-escanea antes y despues de reparar (y si una ventana candidata contiene PII la fila se rechaza aunque el fragmento final sea limpio).
- **Umbrales por defecto de `evaluation.evaluate`:** al cambiar `thresholds_v1.json`, cualquier llamada a `evaluate()` sin `thresholds` usa la calibracion nueva (`schema_valid_rate=0.95`, `skills_f1=0.45`, etc.); por eso `test_ai_eval.py:88-90` fija un umbral explicito para seguir probando el fallo de `skills_f1`.
- **Evidencia local no versionada:** la re-puntuacion `rescore-fixed` que sostiene el 87/90 y los 13 umbrales vive en `...-local-data/t02-bakeoff-v5-70b/rescore-fixed.json` (fuera del repo); se reprodujo offline con los crudos/etiquetas locales y el codigo actual. El informe versionado no incluye datos crudos ni PII.

## Fallos y riesgos

- **Hechos verificados:** comandos 1-6 en verde; 180 tests y 51 tests de validacion; `contract --check` y `convergence --check` rc 0; diff solo en alcance T-02; 13 umbrales exactos y `schema_valid_rate=0.95`; reparacion no acepta no-subcadenas ni introduce PII; 87/90 schema-validas en `dev` con `rescore` actual (`passed=true` con los 13 umbrales); 2 filas no reparables + 1 truncada identificadas; etiquetas 150/150 `ok` sin PII en `expected`; docs vigentes sin contradicciones con el JSON ni afirmaciones de `test` ejecutado o T-02 cerrada.
- **Riesgos / suposiciones:** (a) H-02: seniority/title-only con evidencia >120 subcadena exacta puede aceptarse por prefijo sin que el valor aparezca en la descripcion; es coherente con la regla aprobada pero es un debilitamiento respecto al codigo anterior para esos bloques; (b) H-03: nada impide ejecutar la pasada `test` con defaults antiguos (1200 tokens / prompt both) si se omiten flags; (c) H-01: un retroceso de `schema_valid_rate` a 0.99 no romperia la suite; (d) la calidad en el split `test`, la factura real de Databricks y el comportamiento del futuro runner de produccion no se pueden afirmar aqui.
- **No verificado (`[NO VERIFICADO]`):** calidad real de `prompt_v5`/`llama-3.3-70b` en el split `test` (no se ejecuto; prohibido usar red); factura real de Databricks (solo coste estimado con `usage` y precios de lista); ejecucion real contra endpoints/API; suite completa de todo `databricks_notebooks/tests` como comprobacion extra (se lanzo en segundo plano y se detuvo al no terminar en el tiempo de verificacion - progreso 56 %; no forma parte de los comandos exigidos; la suite exigida de 9 ficheros termino en verde).
## Re-verificacion de correcciones MENOR

> **Fecha:** 2026-12-15. Incremento revisado tras el veredicto APTA: solo 3
> ficheros corregidos por `implementer` (mtime 9:47:01; el resto de ficheros del
> diff conserva mtime anterior). Sin red, sin commit ni push.

**Resultado del incremento: APTA.** Los 3 MENOR asignados quedan cerrados y no
introducen nada fuera de alcance:

- **M-01 (CERRADO) - `databricks_notebooks/tests/test_ai_contract.py:102-132`:**
  `test_thresholds_declare_the_plan_objectives` define ahora `expected` con los
  13 umbrales aprobados exactos (incluye `schema_valid_rate: 0.95`), comprueba
  `len(expected) == 13`, `set(thresholds) == set(expected) | {"_meta"}` y la
  igualdad clave/valor de las 13 entradas. Cualquier valor distinto, clave extra
  o clave faltante hace fallar el test. Se mantienen las comprobaciones de
  `status == "provisional"`, `approved_at == "2026-12-15"` y `[NO VERIFICADO]`
  en `_meta.approval`.
- **M-04 (CERRADO) - `specs/013-Governed-AI-Extraction/plan.md:227-228`:**
  el texto vigente dice ahora "el resultado se congela en `prompt_v5`,
  `schema_v1` y modelo `llama-3.3-70b`"; `Select-String model_v1` sobre
  `plan.md` no devuelve coincidencias.
- **M-05 (CERRADO) - `databricks_notebooks/ai_extraction/thresholds_v1.json:6`:**
  `_meta.approval` termina ahora "absolute thresholds remain [NO VERIFICADO]
  until T-12." (sin "the human spot-check/"). Las 13 claves y sus valores siguen
  intactos (`schema_valid_rate: 0.95`); `_meta.source` conserva el simbolo de
  seccion correcto (U+00A7).
- **M-02 y M-03 (SIGUEN ABIERTOS, segun lo documentado):** M-02 (recorte a
  prefijo en bloques antes con `allow_prefix=False`, p. ej. seniority/title-only)
  y M-03 (`MAX_TOKENS` aun no consumido por `bakeoff.py`/`run_bakeoff.py`, que
  mantienen defaults historicos) no se tocaron en este incremento: `validate.py`,
  `contract.py`, `bakeoff.py` y `evidence/run_bakeoff.py` conservan su mtime
  anterior y `git diff HEAD --numstat` no cambia en ellos. Quedan como MENOR
  abiertos para T-04/decision, sin bloquear T-02.
- **Alcance:** `git status --short` identico al cierre anterior (13 `M` + `??`
  `evidence/t02-thresholds.md` + `??` este informe); `numstat` solo aumenta en
  `test_ai_contract.py` (51/19); `plan.md` y `thresholds_v1.json` cambian texto
  en la misma linea sin anadir datos. Sin PII, secretos ni rutas locales nuevas
  (el cambio del JSON solo acorta texto).

### Comandos de la re-verificacion

1. `python -m pytest databricks_notebooks/tests/test_ai_bakeoff.py databricks_notebooks/tests/test_ai_contract.py databricks_notebooks/tests/test_ai_cost.py databricks_notebooks/tests/test_ai_docs.py databricks_notebooks/tests/test_ai_eval.py databricks_notebooks/tests/test_ai_labeling.py databricks_notebooks/tests/test_ai_security.py databricks_notebooks/tests/test_ai_spotcheck.py databricks_notebooks/tests/test_ai_validation.py -q` -> `180 passed in 3.50s` (rc 0).
2. `python databricks_notebooks/ai_extraction/cli.py contract --check` -> rc 0; `status=ok`, `prompt_version=v5`, `schema_version=v1`, `model=llama-3.3-70b`, `endpoint=databricks-meta-llama-3-3-70b-instruct`, `max_tokens=4000`, `thresholds.schema_valid_rate=0.95`, `errors=[]`.
3. `python databricks_notebooks/ai_extraction/cli.py convergence --check specs/013-Governed-AI-Extraction/convergence.md` -> rc 0; `rows=14`, `missing=[]`, `invalid=[]`, `by_status={En curso: 4, Verde: 1, Pendiente: 9}`, `ok=true`.
4. `git diff --check HEAD` -> rc 0 (solo avisos CRLF de Windows); `git status --short` -> 13 modificados esperados + `??` `evidence/t02-thresholds.md` + `??` `verifier-T-02-cierre.md`.

No se re-ejecutaron las comprobaciones offline de `rescore`/etiquetas locales
porque el incremento no toca `validate.py`, `contract.py` ni los valores
numericos de umbrales; el unico cambio en `thresholds_v1.json` es la cadena de
texto de `_meta.approval`.