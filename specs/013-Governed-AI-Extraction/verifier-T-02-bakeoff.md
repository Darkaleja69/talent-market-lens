# Verificaci?n independiente ? T-02 (bake-off completo y coste real)

- **Worktree:** `C:\Users\aleja\Documents\talent-market-lens-013`
- **Rama:** `spec/013-governed-ai-extraction`
- **Fecha:** 2026-12-14
- **Alcance:** diff contra `HEAD` + ficheros sin seguimiento tras `c7f4d44` (cierre del spot-check): `docs/costs.md`, `specs/013-Governed-AI-Extraction/{convergence.md,evidence.md,tasks.md,evidence/t02-bakeoff-status.md,evidence/t02-metrics.json,evidence/t02-silver-labels.md,evidence/t02-spotcheck.md}` y los nuevos `evidence/t02-bakeoff.md` y `evidence/t02-pilot-metrics.json`; m?tricas locales de `...-local-data\t02-bakeoff-full\` (solo lectura). No se modific? c?digo, tests, etiquetas ni ning?n fichero salvo este informe.
- **Condiciones:** sin red, navegador ni credenciales; solo lectura de artefactos locales; sin descripciones, t?tulos, empresas, evidencias literales ni PII en este informe.

## Veredicto

**APTA CON CAMBIOS.** No hay `BLOQUEANTE` ni `MAYOR`. El diff es el esperado para documentar el bake-off completo y el coste real: solo documentaci?n/evidencia bajo `specs/013-Governed-AI-Extraction/` y `docs/costs.md`, sin c?digo, tests, `thresholds_v1.json`, `spec.md`, `plan.md`, etiquetas ni ficheros crudos/logs. Los resultados, errores, m?tricas, diagn?stico y coste se reproducen contra los 360 JSON crudos y `metrics.json` locales; `t02-metrics.json` es copia byte a byte del local y `t02-pilot-metrics.json` es copia byte a byte del antiguo `t02-metrics.json` de `HEAD`. Hay dos `MENOR` documentales (H-01 cifras diagn?sticas imprecisas y H-02 frase obsoleta en `evidence.md`) y dos `INFORMATIVO`; ninguno bloquea el commit at?mico. Los tres comandos de comprobaci?n salen en verde (46 tests, convergencia 0, `git diff --check` 0).

## Criterio por criterio

| # | Criterio | Resultado | Evidencia |
|---|---|---|---|
| 1 | Alcance del diff | **CUMPLE** | `git status --short`: 8 modificados (`docs/costs.md`, `convergence.md`, `evidence.md`, `evidence/t02-bakeoff-status.md`, `evidence/t02-metrics.json`, `evidence/t02-silver-labels.md`, `evidence/t02-spotcheck.md`, `tasks.md`) + 2 sin seguimiento (`evidence/t02-bakeoff.md`, `evidence/t02-pilot-metrics.json`), todos bajo `specs/013-Governed-AI-Extraction/` y `docs/costs.md`. `git diff --name-only HEAD -- databricks_notebooks scrapers-pipeline scraper tests .github` vac?o; sin cambios en `thresholds_v1.json`, `spec.md`, `plan.md`, c?digo ni tests. `git tag --list spec-013` vac?o. No hay `runs/`, logs ni crudos en el repo (solo `__pycache__` ignorado). |
| 2 | Copias fieles de m?tricas | **CUMPLE** | SHA-256 de `evidence/t02-metrics.json` = `E74307C530DDC41F590E0E56331C04E25CAB562CD56C7820B1CAD752B1ABAE6F`, id?ntico al `...-local-data\t02-bakeoff-full\metrics.json` (22886 bytes ambos). `evidence/t02-pilot-metrics.json` (2959 bytes) es exactamente igual al blob de `HEAD:specs/013-Governed-AI-Extraction/evidence/t02-metrics.json` (comparaci?n byte a byte `True`); las referencias al piloto se actualizaron a `t02-pilot-metrics.json` en `convergence.md:20,41`, `evidence.md:23,58`, `docs/costs.md:377`. |
| 3 | Ejecuci?n y errores del bake-off | **CUMPLE** | 360 JSON crudos en `...-local-data\t02-bakeoff-full\runs`: 4 combinaciones ? 90 `sample_id` exactamente iguales al conjunto `dev` (90 filas, todas `labeler="model:deepseek-v4-pro"`, `draft=true`); ninguna predicci?n de `test`; `metrics.json` con `samples=90`, `profile="vs_code"`, `dry_run=false`, `fallbacks=[]`. Estados: v1/20b 85 ok / 5 error, v1/70b 88/2, v4/20b 80/10, v4/70b 90/0 (total 343/360 ok, 17 errores). Errores: 15 HTTP 429 `REQUEST_LIMIT_EXCEEDED` de tokens de salida/minuto en GPT-OSS-20B (5 v1 + 10 v4) y 2 `HTTP 0: conexi?n: TimeoutError` en v1/70b; 0 fallbacks. La concurrencia 4 solo est? declarada en el comando/evidencia (ver ?Qu? no se pudo comprobar?). |
| 4 | M?tricas y umbrales | **CUMPLE** | La tabla de `t02-bakeoff.md:43-48` y `t02-bakeoff-status.md:129-134` coincide con `t02-metrics.json` en las 4 combinaciones (schema 75.6/95.6/60.0/97.8 %, evidencia 91.2/93.6/94.7/92.8 %, alucinaci?n 8.8/6.4/5.3/7.2 %, skills F1 23.9/31.9/20.5/28.0 %, must F1 20.3/27.8/16.8/26.6 %, p50/p95 y ?/1.000). `passed=false` en las 4; fallos 12/10/13/10 exactos (`failures` de `t02-metrics.json` y listas de `t02-bakeoff.md:60-80`). Ninguna combinaci?n cumple schema ?99 % ni evidencia ?98 %; `thresholds_v1.json` sin cambios y con los mismos 13 umbrales activos que `results[].thresholds`. |
| 5 | Diagn?stico | **CUMPLE con H-01 `MENOR`** | `finish_reason=length` verificado en crudos: 15/85 v1/20b, 14/80 v4/20b, 0/88 v1/70b, 2/90 v4/70b (resto `stop`), coincide con `t02-bakeoff.md:111-115`. Schema inv?lido entre presentes: 17/85, 2/88, 26/80, 2/90 (verificado con `validate.validate_extraction`), coincide con `:116-119`; los inv?lidos son principalmente JSON truncado/inv?lido y violaciones `e` (maxLength 120 confirmado en `schema_v1.json`, 10 entradas a 120). Medias 70B predichas 4.69?5.31 skills y 3.88?4.05 must frente a 16.23 y 10.99 esperadas; `t02-bakeoff.md:121-125` dice ?11.1 must esperadas y precision/recall ?52?67 %/?18?21 %, lo que no cuadra exactamente con `metrics.json` (H-01). Sin textos, t?tulos, empresas ni PII en el informe ni en `t02-metrics.json`. |
| 6 | Coste medido y acumulado | **CUMPLE con H-03 `INFORMATIVO`** | Recalculado desde `usage` de los 360 crudos con precios de lista y 1,08 USD/EUR: v1/20b 301576 in + 79347 out = 0,041587 ?; v1/70b 386227 + 47025 = 0,244121 ?; v4/20b 321592 + 71448 = 0,040691 ?; v4/70b 440681 + 45011 = 0,266534 ?; **total 0,592934 ?** (unrounded 0,59293357). Coincide con tabla `:134-140`, `docs/costs.md:408-422`, `evidence.md:32,96-99,171`, `tasks.md:166-169` y `convergence.md:21`. Factura real `[NO VERIFICADO]` en todos los documentos. Acumulado T-02 ?2,31 ? (1,72 + 0,592934), remanente ?0,19 ? seg?n la convenci?n aprobada; reintento de 17 errores estimado ~0,015 ? no ejecutado. |
| 7 | Pol?tica aplicada y estado | **CUMPLE** | `t02-bakeoff.md:156-176` aplica la pol?tica del plan (eliminar schema <99 % o evidencia <98 %; si ninguna cumple, documentar y pedir decisi?n): sin ganador, `test` no ejecutado (ning?n `sample_id` test en los 360 crudos; `t02-labels-test.jsonl` con mtime 2026-12-13 23:20 y `labeled_at` m?ximo 2026-12-13T22:20:12Z, anterior al bake-off del 2026-12-14 18:17?18:37 local), sin congelar `prompt_v1`/`schema_v1`/`model_v1`, `thresholds_v1.json` sin cambios, T-02 sigue `[ ]` (`tasks.md:93`), decisi?n pendiente de la persona con 3 opciones documentadas. |
| 8 | Coherencia documental | **CUMPLE con H-02 `MENOR`** | `evidence.md` (fila del bake-off `:32`, secci?n T-02 `:85-101`, coste `:166-182`), `tasks.md:93,133-173`, `convergence.md:20-21,44-46` (RF-6/RF-7 en `En curso`, historial nuevo), `docs/costs.md:368-424` (bake-off 0,592934 ?, acumulado ?2,31 ?, remanente ?0,19 ?, sin `test`), `t02-bakeoff-status.md:115-144` (secci?n final conservando el smoke) y `t02-silver-labels.md`/`t02-spotcheck.md` sin frases obsoletas de ?bake-off pendiente?. ?nico punto obsoleto nuevo: `evidence.md:59` mantiene ?v4 ... sigue candidato? pese al ?sin ganador? posterior (H-02). |
| 9 | Seguridad documental | **CUMPLE** | Escaneo de los 10 ficheros del diff/untracked: 0 emails, 0 patrones de token/API key/SAS/JWT/Bearer/`dapi?`; sin descripciones, t?tulos, empresas ni evidencias literales. Los avisos de regex de tel?fono son fechas (`2026-12-14`), `sample_id`/`job_id` y decimales de m?tricas/latencia (falsos positivos). `t02-metrics.json` solo contiene IDs, agregados, mensajes de error saneados (2 textos distintos) y la ruta local en `labels` (patr?n ya presente en evidencias versionadas; no es secreto ni PII de contacto). |
| 10 | Tests, convergencia y whitespace | **CUMPLE** | Ver ?Resultado exacto de los comandos?: 46 passed in 0.51s; `convergence --check` exit 0 (14/14 RF, `missing=[]`, `invalid=[]`, `ok=true`); `git diff --check HEAD` exit 0 (solo avisos LF?CRLF de Git, sin errores de whitespace). |

## Hallazgos del diff

| ID | Severidad | Hallazgo y evidencia | Correcci?n propuesta |
|---|---|---|---|
| H-01 | **MENOR** | `specs/013-Governed-AI-Extraction/evidence/t02-bakeoff.md:121-125`: cifras diagn?sticas imprecisas frente a `t02-metrics.json`. (a) ??11.1 must esperadas?: la media real sobre las 90 `dev` es 10.9889 (?11.0; skills esperadas 16.2333 ?16.2, correcta). (b) ?precisi?n de skills (?52?67 %) ... recall (?18?21 %)?: en `metrics.json` la precisi?n es 43.7 % (v1/20b), 67.0 % (v1/70b), 53.0 % (v4/20b) y 63.4 % (v4/70b); el recall 16.5 %, 20.9 %, 12.7 % y 17.9 %. Para solo 70B ser?a precisi?n ?63?67 % y recall ?18?21 %; el 52 % no corresponde al 70B sino a v4/20b. | Ajustar a ??11.0? y precisar que el rango de precisi?n/recall es del 70B (?63?67 % / ?18?21 %) o dar el rango de las cuatro combinaciones (?44?67 % / ?13?21 %). No cambia tabla, umbrales ni decisi?n. |
| H-02 | **MENOR** | `specs/013-Governed-AI-Extraction/evidence.md:59`: ?**v4 (v1 + anexo m?nimo) sigue candidato**? qued? obsoleto tras el bake-off completo; el mismo documento (`:85-101`) y `tasks.md:171-173` dicen que ninguna combinaci?n cumple, no hay ganador y v4 ?fue candidato?. | Cambiar ?sigue candidato? por ?fue candidato? o ?qued? como candidato del piloto?. |
| H-03 | **INFORMATIVO** | El acumulado de T-02 **?2,31 ?** (remanente ?0,19 ?) sigue la convenci?n del techo aprobado: etiquetas finales ?1,72 ? + bake-off 0,592934 ? (`spec.md:12-15`, `t02-bakeoff.md:148-151`, `docs/costs.md:395-402`). Los smokes hist?ricos de T-02 constan aparte: etiquetas smoke 0,019410 USD ?0,018 ? y T-02b 0,007236 ? (m?s c?ntimos del piloto). Si se sumaran al acumulado, T-02 ser?a ?2,34 ? y el remanente ?0,16 ?, a?n dentro del techo de 2,5 ?. | No hay contradicci?n con la f?rmula aprobada; si se quiere una cifra de gasto total estricta, a?adir una nota con ?2,34 ? (o mantener la convenci?n actual expl?citamente). |
| H-04 | **INFORMATIVO** | `t02-bakeoff.md:21` y el comando `:26-30` declaran concurrencia 4, pero `metrics.json` no guarda ese campo y los JSON crudos tampoco; no es auditable de forma independiente como el resto (los 360 ficheros y los `sample_id` s? se verificaron). | Ninguna acci?n obligatoria; opcionalmente registrar `concurrency` en `metrics.json` del runner para futuras ejecuciones. |

## Cambios de los que debo enterarme

- **Sustituci?n del fichero de m?tricas:** el antiguo `evidence/t02-metrics.json` (piloto) se conserva byte a byte como nuevo `evidence/t02-pilot-metrics.json`; el `evidence/t02-metrics.json` versionado pasa a ser la copia exacta del `metrics.json` local del bake-off completo. Las referencias documentales al piloto ya apuntan al nuevo nombre.
- **Resultado central:** 343/360 `ok`, 17 errores (15 HTTP 429 en 20B y 2 timeouts en v1/70b), 0 fallbacks; **ninguna de las 4 combinaciones cumple** los umbrales provisionales (`v4/70b` es la mejor: schema 97.8 %, evidencia 92.8 %, skills F1 28.0 %). No se ejecut? `test`, no se congel? prompt/esquema/modelo y `thresholds_v1.json` no cambi?; T-02 sigue `[ ]` pendiente de decisi?n humana (reducir alcance/volumen, revisar prompt/esquema y reintentar, o evaluar OpenCode Go; todo con aprobaci?n).
- **Contrato de datos intacto:** sin cambios en c?digo, tests, `schema_v1.json`, `thresholds_v1.json`, `spec.md`, `plan.md`, etiquetas locales ni manifiesto; sin etiquetas ni crudos copiados al repositorio.
- **Coste:** 0,592934 ? medidos como suma de `usage` (precios de lista, 1,08 USD/EUR); la factura real de Databricks y OpenCode Go queda `[NO VERIFICADO]`. Reintento de 17 errores estimado ~0,015 ? y no ejecutado.

## Fallos y riesgos

- **Hechos verificados:** alcance del diff; copias exactas de m?tricas; 360 crudos de 90 `dev`, estados/errores/fallbacks; todas las m?tricas de la tabla y umbrales incumplidos; costes por combinaci?n y total 0,592934 ?; `finish_reason`, inv?lidos entre presentes y medias de skills (con H-01); sin secretos/PII/descripciones; tests/convergencia/whitespace en verde.
- **Suposiciones/limitaciones:** el coste es estimado con `usage` y precios de lista, no con facturaci?n real; la concurrencia 4 es declarativa; los smokes hist?ricos quedan fuera de la cifra acumulada principal (H-03); las etiquetas son silver, no gold humano (calidad absoluta `[NO VERIFICADO]`).
- **Riesgo documental bajo:** H-01 y H-02 pueden confundir la lectura del diagn?stico y el estado de v4; conviene corregirlos antes del commit o en el mismo grupo. El riesgo de negocio (ninguna combinaci?n cumple) est? correctamente documentado y requiere decisi?n humana, no un parche de m?tricas.

## Qu? no se pudo comprobar

- `[NO VERIFICADO]` La factura real de Databricks/OpenCode Go (requiere red/credenciales, fuera de alcance).
- `[NO VERIFICADO]` La concurrencia efectiva 4 de la ejecuci?n: no hay campo en `metrics.json` ni en los JSON crudos; solo consta en el comando/evidencia.
- `[NO VERIFICADO]` La suite completa `databricks_notebooks/tests` (solo se ejecutaron los 3 ficheros indicados en el alcance).
- `[NO VERIFICADO]` La calidad absoluta de las etiquetas silver y la detecci?n fiable de nombres propios (fuera del alcance de esta tarea; documentado).

## Resultado exacto de los comandos

```text
python -m pytest databricks_notebooks/tests/test_ai_labeling.py databricks_notebooks/tests/test_ai_spotcheck.py databricks_notebooks/tests/test_ai_docs.py -q
..............................................                           [100%]
46 passed in 0.51s
```

```text
python databricks_notebooks/ai_extraction/cli.py convergence --check specs/013-Governed-AI-Extraction/convergence.md
{
  "path": "specs/013-Governed-AI-Extraction/convergence.md",
  "rows": 14,
  "missing": [],
  "invalid": [],
  "by_status": {
    "En curso": 4,
    "Verde": 1,
    "Pendiente": 9
  },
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

(Solo avisos de Git de conversi?n LF?CRLF en `convergence.md`, `evidence.md`, `t02-bakeoff-status.md`, `t02-silver-labels.md`, `t02-spotcheck.md` y `tasks.md`; sin errores de whitespace.)

```text
git status --short
 M docs/costs.md
 M specs/013-Governed-AI-Extraction/convergence.md
 M specs/013-Governed-AI-Extraction/evidence.md
 M specs/013-Governed-AI-Extraction/evidence/t02-bakeoff-status.md
 M specs/013-Governed-AI-Extraction/evidence/t02-metrics.json
 M specs/013-Governed-AI-Extraction/evidence/t02-silver-labels.md
 M specs/013-Governed-AI-Extraction/evidence/t02-spotcheck.md
 M specs/013-Governed-AI-Extraction/tasks.md
?? specs/013-Governed-AI-Extraction/evidence/t02-bakeoff.md
?? specs/013-Governed-AI-Extraction/evidence/t02-pilot-metrics.json
```

(Tras crear este informe se a?ade `?? specs/013-Governed-AI-Extraction/verifier-T-02-bakeoff.md`.)

## Alcance exacto del commit at?mico

El commit at?mico de esta tarea debe incluir los **11 ficheros** siguientes (8 modificados + 2 nuevos de evidencia + este informe del verificador):

1. `docs/costs.md` (M)
2. `specs/013-Governed-AI-Extraction/convergence.md` (M)
3. `specs/013-Governed-AI-Extraction/evidence.md` (M)
4. `specs/013-Governed-AI-Extraction/tasks.md` (M)
5. `specs/013-Governed-AI-Extraction/evidence/t02-bakeoff-status.md` (M)
6. `specs/013-Governed-AI-Extraction/evidence/t02-metrics.json` (M)
7. `specs/013-Governed-AI-Extraction/evidence/t02-silver-labels.md` (M)
8. `specs/013-Governed-AI-Extraction/evidence/t02-spotcheck.md` (M)
9. `specs/013-Governed-AI-Extraction/evidence/t02-bakeoff.md` (nuevo)
10. `specs/013-Governed-AI-Extraction/evidence/t02-pilot-metrics.json` (nuevo)
11. `specs/013-Governed-AI-Extraction/verifier-T-02-bakeoff.md` (nuevo, este informe)

Si el orquestador separa los informes de verificaci?n, el commit at?mico de la tarea ser?an los ficheros 1?10 y este informe ir?a en un commit documental aparte; se recomienda incluirlo en el mismo commit at?mico, como en `c7f4d44` (`verifier-T-02-spotcheck.md`). Quedan **excluidos**: c?digo, tests, `thresholds_v1.json`, `spec.md`, `plan.md`, etiquetas locales, manifiesto, respuestas crudas, logs y cualquier fichero de `...-local-data\`.


---

## Confirmaci?n H-01/H-02/H-03/H-04

- **Fecha:** 2026-12-14
- **Alcance de la re-revisi?n:** ?nicamente los cambios posteriores en `evidence/t02-bakeoff.md`, `evidence.md` y `docs/costs.md` (m?s esta secci?n a?adida al informe). El resto del diff no cambia (mismo conjunto de ficheros y sin cambios en c?digo, tests, `thresholds_v1.json`, `spec.md`, `plan.md`, etiquetas ni crudos).
- **Veredicto de la re-revisi?n:** **APTA.** H-01 y H-02 quedan **CERRADOS**; H-03 y H-04 quedan **DOCUMENTADOS**. Sin hallazgos nuevos ni cambios fuera de alcance.

### Comprobaci?n de los cuatro puntos

| Punto | Estado | Evidencia verificada |
|---|---|---|
| H-01 ? cifras diagn?sticas | **CERRADO** | `t02-bakeoff.md:121-131` ya indica must esperadas ?**11.0** (media real sobre las 90 `dev`: **10.9889**) y desglosa las medias sobre respuestas schema-v?lidas: must esperadas **11.16** en `v1/70b` (**86** v?lidas; calculado **11.1628**) y **11.09** en `v4/70b` (**88** v?lidas; calculado **11.0909**); skills esperadas ?16.2 (16.2333 sobre 90 `dev`, 16.23 sobre los subconjuntos v?lidos). Medias predichas sobre schema-v?lidas: skills **4.6932?5.3140** (?4.7?5.3) y must **3.8750?4.0465** (?3.9?4.1). Precisi?n/recall de skills: **43.7?67.0 % / 12.7?20.9 %** en las 4 combinaciones (43.7/16.5, 67.0/20.9, 53.0/12.7, 63.4/17.9) y **63.4?67.0 % / 17.9?20.9 %** en 70B; F1 del 70B **28.0?31.9 %** y must F1 **26.6?27.8 %**. Todo cuadra con `t02-metrics.json` y las etiquetas locales `dev`. |
| H-02 ? ?sigue candidato? | **CERRADO** | `evidence.md:59` dice ahora ?**v4 (v1 + anexo m?nimo) fue candidato**?; la b?squeda de ?sigue candidato? en `evidence.md` da 0 resultados. |
| H-03 ? nota de coste | **DOCUMENTADO** | Nota de transparencia en `t02-bakeoff.md:153-161` y `docs/costs.md:402-406`: la cifra principal sigue **?2.31 ?** (etiquetas ?1.72 ? + bake-off 0.592934 ?) con remanente **?0.19 ?**; sumando smokes hist?ricos (0.018 ? + 0.007236 ? + c?ntimos del piloto) da **?2.34 ?** y remanente **?0.16 ?** (comprobado: 1.72 + 0.592934 + 0.018 + 0.007236 ? 2.33817 ? 2.34; 2.5 ? 2.34 ? 0.16), dentro del techo de 2.5 ?. No cambia la cifra principal. |
| H-04 ? concurrencia | **DOCUMENTADO** | `t02-bakeoff.md:196-198` (secci?n L?mites): la concurrencia 4 es la configurada en el comando; no hay campo auditable en `metrics.json` ni en los JSON crudos, por lo que la concurrencia efectiva queda `[NO VERIFICADO]`. Coherente con el resto del informe y sin afirmar lo no comprobado. |

### Alcance y seguridad

- **Sin cambios fuera de alcance:** solo se a?adieron textos en `evidence/t02-bakeoff.md`, `evidence.md` y `docs/costs.md`; `git diff --stat HEAD` mantiene el mismo conjunto de ficheros (8 modificados + 2 nuevos de evidencia + este informe). Sin c?digo, tests, `thresholds_v1.json`, `spec.md`, `plan.md`, etiquetas, crudos ni logs.
- **Sin PII/secretos/descripciones nuevas:** escaneo de los tres ficheros: 0 emails y 0 patrones de token/API key/SAS/JWT/Bearer; sin descripciones, t?tulos, empresas ni evidencias literales nuevas.

### Comandos exactos

```text
git diff --check HEAD
exit=0
```

(Solo avisos LF?CRLF de Git en los ficheros ya conocidos; sin errores de whitespace.)

```text
python -m pytest databricks_notebooks/tests/test_ai_labeling.py databricks_notebooks/tests/test_ai_spotcheck.py databricks_notebooks/tests/test_ai_docs.py -q
..............................................                           [100%]
46 passed in 0.58s
```

### Alcance exacto del commit at?mico

**11 ficheros** (8 modificados + 2 nuevos de evidencia + este informe actualizado):

1. `docs/costs.md` (M)
2. `specs/013-Governed-AI-Extraction/convergence.md` (M)
3. `specs/013-Governed-AI-Extraction/evidence.md` (M)
4. `specs/013-Governed-AI-Extraction/tasks.md` (M)
5. `specs/013-Governed-AI-Extraction/evidence/t02-bakeoff-status.md` (M)
6. `specs/013-Governed-AI-Extraction/evidence/t02-metrics.json` (M)
7. `specs/013-Governed-AI-Extraction/evidence/t02-silver-labels.md` (M)
8. `specs/013-Governed-AI-Extraction/evidence/t02-spotcheck.md` (M)
9. `specs/013-Governed-AI-Extraction/evidence/t02-bakeoff.md` (nuevo)
10. `specs/013-Governed-AI-Extraction/evidence/t02-pilot-metrics.json` (nuevo)
11. `specs/013-Governed-AI-Extraction/verifier-T-02-bakeoff.md` (nuevo, con esta confirmaci?n)

Si se separan los informes de verificaci?n, el commit at?mico de la tarea ser?an los ficheros 1?10 y este informe ir?a aparte; se recomienda incluirlo en el mismo commit at?mico. Excluidos: c?digo, tests, `thresholds_v1.json`, `spec.md`, `plan.md`, etiquetas locales, manifiesto, respuestas crudas, logs y `...-local-data\`.
