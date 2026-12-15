# Verificaci?n ? T-02b contrato post-T-02 (`prompt_v6`, `schedule=full_time` por defecto, `MAX_TOKENS=5000`)

- **Worktree:** `talent-market-lens-013` (se omiten rutas locales en este informe)
- **Rama:** `spec/013-governed-ai-extraction`
- **HEAD:** `ac9b4c5` (diff sin commitear sobre HEAD; 16 ficheros modificados y 2 nuevos)
- **Fecha de verificaci?n:** 2026-12-15
- **Alcance:** `git diff HEAD` de c?digo, tests, `docs/costs.md`, `specs/013-Governed-AI-Extraction/` y ficheros nuevos `prompt_v6.md` y `evidence/t02b-contract-v6.md`.
- **Sin red, sin credenciales, sin commit ni push.** Solo lectura y ejecuci?n offline de tests/validaci?n.

## Veredicto: **APTA**

No hay `BLOQUEANTE` ni `MAYOR`. El diff implementa exactamente la decisi?n del 2026-12-15 (0 ?, solo desarrollo):
`prompt_v6` derivado de `prompt_v5` (que permanece intacto), `contract.schedule="unknown"` cuando no hay
declaraci?n/se?al con normalizaci?n a `full_time`, `contract.type` solo declarado con `r` si es `unknown`,
evidencia obligatoria para schedules expl?citos, `MAX_TOKENS=5000`, candidato `v6` en bake-off y tests
correspondientes. La validaci?n offline de las etiquetas silver locales sigue dando **150/150 `ok`** y las
110 etiquetas con `schedule="unknown"` normalizan a `full_time` sin romper `type`, evidencia ni `r`.
Quedan 3 `MENOR` y 2 `INFO` documentales/de cobertura de tests que no impiden el commit.

## Criterios

| # | Criterio | Severidad | Resultado | Evidencia |
|---|---|---|---|---|
| 1 | `prompt_v6.md` es derivado de `prompt_v5.md`; v5 se conserva intacto; solo cambian cabecera y reglas 14, 17 y 23; regla de contrato coherente con el validador | BLOQUEANTE | Cumple | `databricks_notebooks/ai_extraction/prompt_v6.md:1-4,55-59,66-80,109-115`; `git diff --no-index prompt_v5.md prompt_v6.md` muestra solo esos cambios; `prompt_v5.md` sin cambios y SHA-256 `812278fa?f50ec` igual a HEAD; `test_ai_contract.py:343-428` |
| 2 | `contract.py`: v6 activo, `PROMPT_PATH=prompt_v6.md`, `PROMPT_CANDIDATES["v6"]`, v1?v5 hist?ricos, `MAX_TOKENS=5000`; `contract --check` rc 0 y `errors=[]`; `MAX_TOKENS` no se cablea en el runner | BLOQUEANTE | Cumple | `contract.py:13-34`; `cli.py contract --check` ? `prompt_version=v6`, `max_tokens=5000`, `errors=[]`, rc 0; `bakeoff.py:15,190-195`, `evidence/run_bakeoff.py:504`, `bakeoff.py:220-231` (`max_tokens=1200`), `evidence/run_bakeoff.py:266`; `test_ai_contract.py:37-44,467-482`; `test_ai_bakeoff.py:544-550,673-695` |
| 3 | Normalizaci?n: `unknown`/omisi?n ? `full_time` **solo** en `contract.schedule`; expl?citos `full_time`/`part_time`/`reduced` se conservan; no cambia otras normalizaciones; `extraction_confidence` no cuenta el default | BLOQUEANTE | Cumple | `normalize.py:30-31,558-564,665-676`; `normalize.py:710-735`; `test_ai_validation.py:206-221`; comprobaci?n manual: `confidence default-only=None`, tipo declarado o schedule expl?cito s? cuentan confianza |
| 4 | Validaci?n RF-2: default-only (`type=unknown` + `schedule=unknown` previo) es abstenci?n con `r`, sin `missing_evidence`, no cuenta valor y normaliza `full_time`; falta `r` ? `missing_reason`; `type` declarado + schedule default exige evidencia (sin `e` ? `missing_evidence`); schedules expl?citos exigen evidencia ?120; PII cruda y reparaci?n intactas; sin bypass por `e=null` | BLOQUEANTE | Cumple | `validate.py:13-19,563-575,583-588,596-608,639-651,695-724`; `test_ai_validation.py:195-204,224-333,779-795`; comprobaci?n manual (abajo): type unknown/schedule unknown/e null/r ? `abstained`, 0 valores, schedule normalizado `full_time`; type unknown/schedule unknown/e null/r null ? `invalid missing_reason`; type permanent/schedule unknown/e null ? `invalid missing_evidence`; `part_time` y `full_time` y `reduced` e null ? `invalid missing_evidence`; PII en `e` ? `invalid pii_email`; evidencia >120 ? rechazo de esquema |
| 5 | Compatibilidad con etiquetas silver locales: `labeling.validate_expected` 150/150 `ok`; `schedule=unknown` normaliza a `full_time`; `contract.type`/evidencia/`r` no se rompen; sin mostrar contenido ni PII | BLOQUEANTE | Cumple | Validaci?n offline de solo lectura sobre `t02-labels-dev.jsonl` y `t02-labels-test.jsonl`: **90/90 + 60/60 `ok`, 0 errores**; 71+39=110 filas con `schedule=unknown` ? 110 con `full_time`; `type_unknown` 59+28=87 con `contract` en `abstained_fields` y `r` presente; `type_declared` 12+11=23 con evidencia presente y fila `ok`; sin PII ni textos volcados |
| 6 | `labeling.py`: reglas 4 y 8 actualizadas a la nueva sem?ntica, solo para futuras generaciones; no se re-etiqueta | MAYOR | Cumple | `labeling.py:46-51,66-76`; `test_ai_labeling.py:71-90`; `evidence/t02b-contract-v6.md:37-41,111-119`; sin cambios en etiquetas locales |
| 7 | `bakeoff.py`: acepta `v6` en `PROMPT_CHOICES`/`resolve_prompts`/parser; `both` sigue `v1`/`v4`; defaults hist?ricos intactos | MAYOR | Cumple | `bakeoff.py:15,190-195`; `evidence/run_bakeoff.py:504`; `test_ai_bakeoff.py:544-550,673-695` |
| 8 | Tests a?adidos/adaptados cubren default, type unknown/declarado, schedules expl?citos con/sin evidencia, `r`, normalizaci?n, prompt v6, candidato v6, v5 intacto, labeling, eval; deterministas, sin red ni PII real | MAYOR | Cumple (con `MENOR` de cobertura) | Suite de 9 ficheros `test_ai_*`: **196 passed in 3.55s**; `test_ai_validation.py:195-333,779-795`; `test_ai_contract.py:343-428`; `test_ai_labeling.py:71-90`; `test_ai_eval.py:268-287`; `test_ai_bakeoff.py:544-550,673-695`; ver hallazgo MENOR-2 |
| 9 | Docs/spec coherentes: `spec.md`, `plan.md`, `tasks.md`, `evidence.md`, `convergence.md`, `docs/costs.md`, `evidence/t02b-contract-v6.md`; T-02 sigue `[x]` y T-02b `[ ]`; 0 ?; v6 no medido ni re-etiquetado, pendiente de presupuesto; umbrales/schema/prompt_v5 intactos; sin contradicciones vigentes | MAYOR | Cumple (con `MENOR` de nomenclatura) | `tasks.md:94,290,579-586`; `spec.md:20-24,143-151,164-175,289-294,350-356,585-590`; `plan.md:34-38,46,138-151,187-195,265-270,309-313,348-352,361-365,380`; `evidence.md:42,211-243`; `convergence.md:15,16,20,53`; `docs/costs.md:494-501`; `evidence/t02b-contract-v6.md:1-6,111-128`; `git diff HEAD -- thresholds_v1.json schema_v1.json prompt_v5.md` vac?o; `contract --check` umbrales sin cambios; ver hallazgo MENOR-3 |
| 10 | Alcance limpio: solo ficheros de T-02b; sin datos locales, secretos, PII ni rutas locales en el diff | BLOQUEANTE | Cumple | `git status --short`: 16 modificados esperados + `prompt_v6.md` y `evidence/t02b-contract-v6.md`; sin `thresholds_v1.json`, `schema_v1.json`, `prompt_v5.md` ni evidencias hist?ricas; `git diff --check HEAD` rc 0; escaneo de l?neas a?adidas/ficheros nuevos: 0 rutas absolutas, 0 emails, 0 tel?fonos, 0 prefijos de secreto/JWT |
| 11 | Constituci?n: stack simple (sin dependencias nuevas), l?gica en m?dulos puros, tests actualizados, spec/c?digo juntos, idioma | MAYOR | Cumple | `docs/constitution.md:3-8`; no hay dependencias nuevas; l?gica en `normalize.py`/`validate.py`/`bakeoff.py`/`labeling.py`; 196 tests; documentaci?n en espa?ol con identificadores en ingl?s |

## Hallazgos del diff

- `MENOR ? databricks_notebooks/tests/test_ai_contract.py:354-357 ?` el test de v5 intacto fija el SHA-256 de los bytes crudos de `prompt_v5.md`; con `core.autocrlf=true` (activo aqu?, sin `.gitattributes`) un checkout futuro con CRLF har?a fallar el test aunque el contenido no cambie. Sugerencia: normalizar `\r\n` antes de hashear o comprobar contenido/reglas.
- `MENOR ? databricks_notebooks/tests/test_ai_validation.py:318-333 ?` `test_contract_explicit_schedule_without_evidence_is_invalid` recorre solo `full_time`, y `part_time` sin evidencia se comprueba en otro test; `reduced` sin evidencia no tiene aserci?n directa (la rama gen?rica s? lo rechaza; comprobaci?n manual: `invalid missing_evidence`). Sugerencia: incluir los tres schedules expl?citos en el bucle.
- `MENOR ? docs/costs.md:411; specs/013-Governed-AI-Extraction/evidence.md:66,251; specs/013-Governed-AI-Extraction/plan.md:276 ?` la etiqueta ?T-02b? ya se us? el 2026-12-13 para el smoke/herramientas del bake-off y ahora se reutiliza para el contrato post-T-02 del 2026-12-15; las menciones hist?ricas son correctas por fecha pero pueden confundirse con la tarea nueva. Sugerencia: desambiguar las menciones antiguas (?T-02b herramientas/smoke?) en una tarea documental posterior.
- `INFO ? databricks_notebooks/ai_extraction/validate.py:596-608 ?` el validador comprueba que la evidencia existe, mide ?120 y es subcadena normalizada de la descripci?n, pero no verifica soporte sem?ntico por alias (comprobado: `type=permanent`, `schedule=unknown`, `e="nice office"` subcadena de la descripci?n se acepta `ok`). Es el comportamiento estructural preexistente (ver `test_ai_validation.py:106-112`) y no una regresi?n de T-02b; el prompt v6 pide expl?citamente una cita que respalde el valor.
- `INFO ? git diff --check HEAD ?` solo emite avisos LF?CRLF de Git; rc 0, sin errores de whitespace.

## Cambios de los que conviene enterarse

- **La normalizaci?n cambia el resultado de re-puntuaciones offline antiguas:** `normalize_extraction` aplica `full_time` a todo `contract.schedule="unknown"`, tambi?n al normalizar `expected` y `predicted` en `eval.py:188,272-283`. Re-ejecutar hoy `rescore_bakeoff.py` sobre predicciones/etiquetas `v5` no reproduce necesariamente las m?tricas hist?ricas congeladas; es esperado y T-02b no afirma medici?n nueva de v6.
- **Sem?ntica fina de validaci?n:** con `type=unknown` + `schedule=unknown` el bloque cuenta como abstenci?n (no suma valor) pero exige `r` por `type`; si `e` est? presente en ese caso no se valida como valor, aunque s? se escanea PII cruda y se mantiene el l?mite de 120 del esquema. Con `type` declarado + `schedule=unknown` el contrato s? cuenta como valor y exige evidencia; `r` no es obligatorio. `e=null` no es bypass en ning?n caso con valor declarado.
- **Prompt/etiquetador:** las reglas 14, 17 y 23 de v6 eliminan `contract.schedule` como disparador de `r`, a?aden `contract.type unknown` como disparador y describen la abstenci?n `schedule="unknown"` sin evidencia de schedule; `contract.type` sigue solo declarado. El etiquetador cambia reglas 4 y 8 solo para futuras generaciones; las 150 etiquetas existentes no se regeneran.
- **`MAX_TOKENS=5000` es declarativo:** `contract --check` lo expone y `contract.py` lo declara, pero `bakeoff.request_body`/`run_bakeoff.py` mantienen `max_tokens=1200` por defecto y `--prompt both`/`--model both` hist?ricos; el cableado al runner queda para T-04.
- **Datos locales:** validaci?n offline de solo lectura; no se modific? ning?n fichero de `...-local-data` ni se volc? texto/PII.

## Fallos y riesgos

- **Hechos verificados:** 196 tests de IA en verde; `contract --check` rc 0 con v6/5000/errors=[]; `convergence --check` rc 0 (14/14 RF); `git diff --check` rc 0; `thresholds_v1.json`, `schema_v1.json` y `prompt_v5.md` sin cambios; etiquetas locales 150/150 `ok` y 110 schedules `unknown` normalizados a `full_time`; T-02 `[x]` y T-02b `[ ]`; sin secretos/PII/rutas locales en el diff.
- **Suposiciones:** ninguna relevante sobre el c?digo; la calidad real del prompt v6 y su coste no se pueden inferir sin llamada real (por dise?o, fuera de T-02b).
- **Riesgos:** (1) el lock SHA de `prompt_v5.md` es sensible a finales de l?nea; (2) el validador no exige soporte sem?ntico de evidencia, solo subcadena (limitaci?n preexistente); (3) la nomenclatura hist?rica T-02b tools/smoke puede confundirse con la nueva T-02b contrato; (4) cualquier re-puntuaci?n con el c?digo actual cambia la sem?ntica de `contract` respecto a las m?tricas hist?ricas congeladas.

## Comandos ejecutados y resultados

1. `python -m pytest databricks_notebooks/tests/test_ai_bakeoff.py databricks_notebooks/tests/test_ai_contract.py databricks_notebooks/tests/test_ai_cost.py databricks_notebooks/tests/test_ai_docs.py databricks_notebooks/tests/test_ai_eval.py databricks_notebooks/tests/test_ai_labeling.py databricks_notebooks/tests/test_ai_security.py databricks_notebooks/tests/test_ai_spotcheck.py databricks_notebooks/tests/test_ai_validation.py -q`
   ? **196 passed in 3.55s** (rc 0).
2. `python databricks_notebooks/ai_extraction/cli.py contract --check`
   ? **rc 0**: `status=ok`, `prompt_version=v6`, `schema_version=v1`, `model=llama-3.3-70b`, `max_tokens=5000`, `prompt_candidates=[v1,v2,v3,v4,v5,v6]`, `errors=[]`; umbrales sin cambios (`schema_valid_rate 0.95`, `evidence_valid_rate 0.98`, `hallucination_rate 0.02`, `languages_f1 0.4`).
3. `python databricks_notebooks/ai_extraction/cli.py convergence --check specs/013-Governed-AI-Extraction/convergence.md`
   ? **rc 0**: `rows=14`, `missing=[]`, `invalid=[]`, `ok=true`, `by_status={"En curso":3,"Verde":1,"Pendiente":9,"Desviaci?n aprobada":1}`.
4. `git diff --check HEAD` ? **rc 0** (solo avisos LF/CRLF de Git).
5. `git status --short` ? 16 ficheros modificados esperados (`bakeoff.py`, `contract.py`, `labeling.py`, `normalize.py`, `validate.py`, 5 tests, `docs/costs.md`, `spec.md`, `plan.md`, `tasks.md`, `evidence.md`, `convergence.md`) + `?? databricks_notebooks/ai_extraction/prompt_v6.md` + `?? specs/013-Governed-AI-Extraction/evidence/t02b-contract-v6.md`; sin datos locales ni ficheros fuera de alcance.
6. Comprobaci?n offline de solo lectura de `labeling.validate_expected` sobre `t02-labels-dev.jsonl` (90) y `t02-labels-test.jsonl` (60):
   - `dev`: `{'ok': 90}`, 0 errores; `schedule` crudo `unknown` 71, `full_time` 16, `part_time` 2, `reduced` 1; normalizado `full_time` 87, `part_time` 2, `reduced` 1; de los 71 `unknown`: 59 `type=unknown` (todos `abstained_fields` con `contract`, `r` presente) y 12 `type` declarado (todos con evidencia y fila `ok`), 71/71 a `full_time`.
   - `test`: `{'ok': 60}`, 0 errores; `schedule` crudo `unknown` 39, `full_time` 21; normalizado `full_time` 60; de los 39 `unknown`: 28 `type=unknown` (todos `abstained_fields` con `contract`, `r` presente) y 11 `type` declarado (todos con evidencia y fila `ok`), 39/39 a `full_time`.
   - Total **150/150 `ok`**, 0 errores; sin volcar textos ni PII.
7. Comprobaciones manuales de `validate.validate_extraction` (descripci?n sint?tica `Permanent role.` / `Jornada reducida.`):
   - `type=unknown`, `schedule=unknown`, `e=null`, `r="not stated"` ? `status=abstained`, `errors=[]`, `value_count=0`, `accepted=0`, `abstained_fields` incluye `contract`, `normalized.contract.schedule="full_time"`.
   - mismo caso con `r=null` ? `status=invalid`, error `('contract','missing_reason')`.
   - `type=permanent`, `schedule=unknown`, `e="Permanent role"`, `r=null` ? `status=ok`, `accepted=1`, `normalized.contract.schedule="full_time"`.
   - `type=permanent`, `schedule=unknown`, `e=null`, `r=null` ? `status=invalid`, error `('contract','missing_evidence')`.
   - `schedule=full_time`, `e=null` ? `status=invalid`, `('contract','missing_evidence')`; `schedule=part_time`, `e=null` ? igual; `type=unknown`, `schedule=reduced`, `e=null`, `r` presente ? `invalid missing_evidence`.
   - `type=unknown`, `schedule=unknown`, `e` con un email sint?tico ? `status=invalid`, `('root.contract.e','pii_email')`.
   - `type=unknown`, `schedule=unknown`, `e` de 130 caracteres ? rechazo de esquema (l?mite ?120 intacto).
   - `type=unknown`, `schedule=unknown`, `e="nice office"` (subcadena) ? `abstained`, `errors=[]`, `value_count=0` (no se valida como valor; PII ya escaneada).
8. `python -m pytest databricks_notebooks/tests/test_ai_gold.py` ? **no ejecutado: el fichero no existe** (RF-8/T-06 pendiente); no hay otros `test_*.py` ajenos a `test_ai_*` que importen `ai_extraction`.

## No verificado

- `[NO VERIFICADO]` Calidad real, tasa de alucinaci?n y coste de `prompt_v6`/contrato v6 en el gold set (`dev`/`test`): no hay llamadas reales ni re-etiquetado por instrucci?n; queda pendiente de aprobaci?n y presupuesto, como documentan `evidence/t02b-contract-v6.md:121-128` y `spec.md`.
- `[NO VERIFICADO]` Suite completa de `databricks_notebooks/tests` (Spark u otros componentes lentos, ~56 min hist?ricos): solo se ejecut? la suite de IA afectada; se verific? por b?squeda que ning?n `test_*.py` no-IA importa `ai_extraction`.
- `[NO VERIFICADO]` Facturas reales de datos/OpenCode Go; por dise?o son `[NO VERIFICADO]` hasta T-12.
- No se hizo commit ni push; T-02b permanece `[ ]` hasta el commit at?mico correspondiente.

## Re-verificaci?n de correcciones (2026-12-15)

Se revisan las correcciones anunciadas por el implementador tras la primera verificaci?n. Sin red, sin commit ni push, sin modificar c?digo.

### Alcance de la correcci?n
- **Solo 3 ficheros** cambian respecto a la revisi?n anterior: `databricks_notebooks/tests/test_ai_contract.py` (`98 ? 100` l?neas de diff), `databricks_notebooks/tests/test_ai_validation.py` (`166 ? 182`) y `specs/013-Governed-AI-Extraction/tasks.md` (mismo n?mero de l?neas de diff; solo nota de desambiguaci?n en la fila del mapa y en el t?tulo de T-02b). El resto de `git diff HEAD` conserva exactamente el contenido revisado; `git status --short` mantiene los mismos 16 modificados + `prompt_v6.md`, `evidence/t02b-contract-v6.md` y este informe.

### Correcciones verificadas
| Hallazgo previo | Correcci?n comprobada | Estado |
|---|---|---|
| `MENOR` lock SHA de `prompt_v5.md` sensible a LF/CRLF | `test_ai_contract.py:353-359` hashea el contenido UTF-8 con finales de l?nea normalizados a `\n` (`read_text` + `replace("\r\n","\n")`/`replace("\r","\n")`); hash LF y simulaci?n CRLF dan `812278fa?f50ec`; test en verde. | **CERRADO** |
| `MENOR` `reduced` expl?cito sin evidencia sin aserci?n directa | `test_ai_validation.py:318-349`: tras el bucle de `full_time` (319-333), a?ade `for schedule in ("part_time", "reduced")` con `type=unknown`, `e=None`, `r` presente y exige `status="invalid"` y `('contract','missing_evidence')`; test en verde. | **CERRADO** |
| `MENOR` colisi?n de nombre T-02b (tools/smoke 2026-12-13 vs contrato 2026-12-15) | `tasks.md:42` (fila del mapa) y `tasks.md:290` (t?tulo de T-02b) a?aden ?(2026-12-15; no confundir con el smoke hist?rico T-02b del bake-off, 2026-12-13)?; menciones hist?ricas intactas; T-02 sigue `[x]` (`tasks.md:94`) y T-02b `[ ]` (`tasks.md:290`). | **CERRADO** |

No aparecen hallazgos nuevos `BLOQUEANTE` ni `MAYOR`; permanecen solo los `INFO` previos (el validador comprueba subcadena/?120 pero no soporte sem?ntico por alias, comportamiento preexistente; avisos LF/CRLF de `git diff --check`).

### Comandos ejecutados y resultados
1. `python -m pytest databricks_notebooks/tests/test_ai_bakeoff.py databricks_notebooks/tests/test_ai_contract.py databricks_notebooks/tests/test_ai_cost.py databricks_notebooks/tests/test_ai_docs.py databricks_notebooks/tests/test_ai_eval.py databricks_notebooks/tests/test_ai_labeling.py databricks_notebooks/tests/test_ai_security.py databricks_notebooks/tests/test_ai_spotcheck.py databricks_notebooks/tests/test_ai_validation.py -q` ? **196 passed in 3.68s** (rc 0).
2. `python databricks_notebooks/ai_extraction/cli.py contract --check` ? **rc 0**; `prompt_version=v6`, `max_tokens=5000`, `errors=[]`, umbrales sin cambios.
3. `python databricks_notebooks/ai_extraction/cli.py convergence --check specs/013-Governed-AI-Extraction/convergence.md` ? **rc 0**; `rows=14`, `missing=[]`, `invalid=[]`, `ok=true`.
4. `git diff --check HEAD` ? **rc 0** (solo avisos LF/CRLF de Git).

### Veredicto tras re-verificaci?n: **APTA** (sin `BLOQUEANTE`)

Los 3 `MENOR` quedan cerrados y las correcciones son correctas. T-02b sigue `[ ]` hasta el commit at?mico; no se hizo commit ni push.
