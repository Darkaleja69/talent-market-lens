# Evidencia — extracción gobernada con IA sobre `description_clean`

> Registro único de comprobaciones de la spec 013. Una fila por comprobación:
> fecha, tarea, comando o prueba, resultado, identificador y coste. Sin tokens,
> SAS, API keys, secretos ni datos personales. Los ficheros grandes o capturas
> viven en `evidence/` y se enlazan desde aquí.

## Registro

| Fecha | Tarea | Comprobación | Resultado | ID | Coste |
|---|---|---|---|---|---|
| 2026-12-13 | — | Spec, plan y tareas creados en la rama `spec/013-governed-ai-extraction` | Abierta | — | 0 € |
| 2026-12-13 | — | Verificación independiente de la spec (ronda 1) | NO APTA: 6 bloqueantes | `verifier-spec-01.md` | 0 € |
| 2026-12-13 | — | Corrección de bloqueantes: export, caché, escalares, cola, refresh, comandos | Corregida | spec/plan/tasks v2 | 0 € |
| 2026-12-13 | T-01 | Endpoints, modelos, tokens y coste medidos con el perfil `vs_code` | OK | smoke GPT-OSS-20B/120B, Llama 8B/70B | ~0,01 € |
| 2026-12-13 | T-02 | Muestra de 150 ofertas (120 LinkedIn + 30 Multi-site), 90/60 | OK | manifiesto `t02-goldset.jsonl` | 0 € |
| 2026-12-13 | T-02 | Guía de etiquetado, cuaderno local y plan de bake-off | OK | `t02-labeling-guide.md`, `t02-bakeoff-plan.md` | 0 € |
| 2026-12-13 | — | Verificación independiente de la spec (ronda 2) | APTA CON CAMBIOS: 8 mayores | `verifier-spec-02.md` | 0 € |
| 2026-12-13 | T-03 | Contrato, normalización, evidencia, PII, coste, eval y CLI | 89 tests; `contract --check` 0 | `t03-contract.md`, `t03-security.md` | 0 € |
| 2026-12-13 | T-03 | Verificación independiente ronda 1 | NO APTA: 1 bloqueante (PII en currency) | verifier T-03 | 0 € |
| 2026-12-13 | T-03 | Corrección y verificación ronda 2 | APTA CON CAMBIOS: 0 bloqueantes; residuales R-01/R-02/R-04 | verifier T-03 | 0 € |
| 2026-12-13 | T-02 | Piloto de 3 ofertas con GPT-OSS-20B structured | v1+reparación: schema 1.0, evidencia 0.957, alucinación 0.043, skills F1 0.754 | `t02-pilot.md` | céntimos |
| 2026-12-13 | T-02 | Verificación independiente del piloto | APTA CON CAMBIOS: 0 bloqueantes; PII/coverage cerrados; 113 tests entonces (132 con T-02a) | `t02-pilot-metrics.json` | 0 € |
| 2026-12-13 | T-02a | Smoke silver de 3 ofertas `dev` con DeepSeek V4 Pro (OpenCode Go, `variant=high`) | 3/3 `ok`; intentos 1/1/2; 68 evidencias ≤120 y subcadenas; 0 PII | `t02-silver-labels.md`, `t02-silver-manifest.jsonl` | 0,019410 USD ≈ 0,018 € |
| 2026-12-13 | T-02a | Tests de IA | 132 passed (19 nuevos de etiquetado); `contract --check` 0 | `test_ai_labeling.py` | 0 € |
| 2026-12-13 | T-02a | Suite completa `databricks_notebooks/tests` | 456 passed, 5 skipped, 56m 38s (implementador); el verifier la cortó a 20 min → independiente `[NO VERIFICADO]` | `pytest databricks_notebooks/tests -q` | 0 € |
| 2026-12-13 | T-02a | Verificación independiente | APTA CON CAMBIOS: 0 bloqueantes; H-01–H-04 mayores y H-05–H-18 menores/info | `verifier-T-02a.md` | 0 € |
| 2026-12-14 | T-02 | Etiquetado silver final (150: 90 `dev` + 60 `test`) y validación | 150/150 `ok` con `validate_expected`; sin PII; `labeler=model:deepseek-v4-pro`; `draft=true` | `t02-silver-labels.md`, `t02-silver-manifest.jsonl` | 1,860070 USD ≈ 1,72 € (4 pasadas) |
| 2026-12-14 | T-02 | Incidencia de reanudación y recuperación | `_write_jsonl` sobrescribió 72 `dev`; corregido en `f7b8df7` con `_merge_labels` y tests; 3 pasadas de recuperación; 0 etiquetas perdidas | `t02-silver-labels.md` | incluido en el total |
| 2026-12-14 | T-02 | Visor local de spot-check (12 `dev`, semilla 20261213) | Generado; incluye Multi-site; en `dev` no hay `language=es` ni `seniority=Executive`, documentado | `...-local-data\t02-spotcheck.html` (no versionado) | 0 € |
| 2026-12-14 | T-02 | Spot-check humano de 12 ofertas `dev` (10 bloques/oferta) | 117/120 bloques OK; 3 `Revisar` (2,5 %): 2 correcciones de `seniority` y 1 confirmación de abstención de `contract`; 150/150 revalidadas `ok` sin PII | `t02-spotcheck.md` | 0 € |
| 2026-12-14 | T-02 | Bake-off completo 2×2 (90 `dev` × `prompt_v1`/`prompt_v4` × `gpt-oss-20b`/`llama-3.3-70b`, 360 llamadas, concurrencia 4) | 343/360 `ok`, 17 errores (15 HTTP 429 en 20B, 2 timeout en `v1`/70B), 0 fallbacks; ninguna combinación cumple umbrales; sin ganador; `test` no ejecutado; no se congela nada | `t02-bakeoff.md`, `t02-metrics.json` | 0.592934 € |
| 2026-12-14 | T-02 | Ajuste `ai_usage`/`prompt_v5` y re-puntuación offline de `v4/70b` | `uses=false` + `type=unknown` → abstención; `prompt_v5` candidato no activo; `v4/70b` 90/90: evidencia 95.6 %, alucinación 4.4 %, 10 fallos; `thresholds_v1.json` sin cambios; verificación APTA | `88a985a`, `verifier-T-02-adjust.md`, `t02-bakeoff-rescore-v4.md`, `t02-prompt-v5.md` | 0 € |
| 2026-12-14 | T-02 | Pasada nueva `v5/70b` (90 `dev`, `max_tokens=2400`; concurrencia 4 + reintento de 18 a concurrencia 1) | 90/90 `ok`, 0 errores, 0 fallbacks; schema 94.44 %, evidencia 98.06 %, alucinación 1.94 %, skills F1 47.96 %, must F1 42.84 %, seniority 63.33 %, years 84.78 %, education 82.22 %, contract 47.78 %, ai_usage 80.00 %, salary 88.89 %, languages F1 44.44 %, benefits F1 60.64 %, cobertura 94.44 %, abstención 0.00 %; `passed=false` con 9 fallos (pasan evidencia, alucinación, years y cobertura); sin ganador; `test` no ejecutado; `thresholds_v1.json` sin cambios; pendiente de decisión | `t02-bakeoff-v5.md`, `t02-bakeoff-v5-70b-metrics.json` | 0.296362 € (T-02 acumulado ≈2.61 € de 3.0 €) |
| 2026-12-15 | T-02 | Aprobación explícita de umbrales provisionales, reparación >120 y congelación de contrato `prompt_v5`/`schema_v1`/`llama-3.3-70b` (`MAX_TOKENS=4000`) | Umbrales recalibrados aprobados; contrato congelado; `cli.py contract --check` 0; etiquetas locales 150/150 `ok`, sin PII, `labeler`/`draft` intactos | `t02-thresholds.md`, `thresholds_v1.json`, `contract.py` | 0 € |
| 2026-12-15 | T-02 | Reparación de evidencia >120 en items y bloques + tests de regresión | `validate.repair_evidence` repara subcadena exacta >120 con ventana ≤120 o prefijo exacto; no-subcadena sigue rechazada; PII sigue rechazada; `test_ai_validation.py` 51 passed | `test_ai_validation.py` | 0 € |
| 2026-12-15 | T-02 | Re-puntuación offline `v5/70b` con código y umbrales nuevos | 90/90 emparejadas; schema 96.67 % (87/90; 2 filas >120 reparadas, 2 no-subcadena rechazadas + 1 JSON truncado), evidencia 98.05 %, alucinación 1.95 %, skills F1 48.91 %, must F1 43.12 %, seniority 64.44 %, years 89.13 %, education 84.44 %, contract 50.00 %, ai_usage 82.22 %, salary 91.11 %, languages F1 47.93 %, benefits F1 63.66 %, cobertura 96.67 %; con el umbral anterior (schema 0,99) `passed=false` con 1 fallo de schema; `test` no ejecutado | `...-local-data\t02-bakeoff-v5-70b\rescore-fixed.json`, `t02-thresholds.md` | 0 € |
| 2026-12-15 | T-02 | Aprobación explícita de `schema_valid_rate` 0,95 (bajado de 0,99) y actualización de `thresholds_v1.json` y referencias | Aprobado 0,95 por la persona el 2026-12-15; con el `rescore-fixed` de `v5/70b` en `dev` (schema 96.67 % = 87/90) se cumplen los 13 umbrales; 2 de las 4 filas originales con evidencia >120 no eran reparables (no subcadenas normalizadas exactas) y 1 era JSON truncado a 2400 tokens; `test` no ejecutado; T-02 sigue `[ ]` | `thresholds_v1.json`, `t02-thresholds.md` | 0 € |
| 2026-12-15 | T-02 | Retry de la fila truncada `dev` (`linkedin-4489695428`) a `max_tokens=4000` (concurrencia 1) y re-puntuación offline final de las 90 `dev` (`rescore-frozen`) | Retry: HTTP 200 `status=ok`, 0 fallback, `finish_reason=length` con 4000 tokens de salida (5610 entrada + 4000 salida = 9610), JSON inválido (`Unterminated string`): el truncamiento persiste; coste incremental 0,008153 €. `rescore-frozen`: 90/90 emparejadas, `passed=true`, `failures=[]`, 1280 valores (25 evidencia inválida, 1251 aceptados), schema 96,67 % (87/90; 3 inválidas: 2 evidencia >120 no reparables + 1 JSON truncado), evidencia 98,05 %, alucinación 1,95 %, skills F1 48,91 %, must F1 43,12 %, seniority 64,44 %, years 89,13 %, education 84,44 %, contract 50,00 %, ai_usage 82,22 %, salary 91,11 %, languages F1 47,93 %, benefits F1 63,66 %, cobertura 96,67 %, abstención 0,00 %, coste/1.000 3,3176 € (90 crudas actuales con fila retry) | `t02-bakeoff-v5-frozen-dev.md`, `t02-bakeoff-v5-70b-frozen-metrics.json` | 0,008153 € (T-02 acumulado ≈2,82 € de 3,0 €) |
| 2026-12-15 | T-02 | Pasada única `test` (60 ofertas, contrato congelado `prompt_v5`/`schema_v1`/`llama-3.3-70b`, `max_tokens=4000`, concurrencia 1, sin reintentos, 642,9 s) | 60/60 `ok`, 0 errores, 0 fallbacks; **`passed=false` con 3 fallos** (`evidence_valid_rate` 97,64 % < 98 %, `hallucination_rate` 2,36 % > 2 %, `languages_f1` 30,00 % < 40 %); 10/13 umbrales cumplidos; schema 95,00 % (57/60), skills F1 58,39 %, must F1 52,05 %, seniority 75,00 %, years 91,18 %, education 88,33 %, contract 41,67 %, ai_usage 83,33 %, salary 90,00 %, benefits F1 72,05 %, cobertura 95,00 %, abstención 0,00 %, p50/p95 7984,21/19930,66 ms; 2 truncamientos (`length`: `linkedin-4304179362`, `linkedin-4486866248`) + 1 evidencia >120 no reparable (`linkedin-4485483859`); 0 PII; `test` no cumple, no se cambia nada con `test`, T-02 sigue `[ ]` pendiente de decisión | `t02-test.md`, `t02-test-v5-70b-metrics.json` | 0,203084 € (T-02 acumulado ≈2,82 € de 3,0 €) |
| 2026-12-15 | T-02 | Aceptación explícita de los resultados de `test` y cierre de T-02 (aprobación explícita de la persona) | **Desviación aprobada**; la persona acepta los resultados de `test` pese a 3 fallos provisionales (`evidence_valid_rate` 97,64 % < 98 %, `hallucination_rate` 2,36 % > 2 %, `languages_f1` 30,00 % < 40 %; 10/13 umbrales cumplidos) y decide seguir con `prompt_v5`/`schema_v1`/`llama-3.3-70b`; umbrales sin cambios; `test` no se usa para ajustar ni se repite; T-02 cerrada (`[x]`); absolutos `[NO VERIFICADO]` hasta T-12 | `t02-test.md`, `t02-test-v5-70b-metrics.json` | 0 € |
| 2026-12-15 | T-02b | Contrato post-T-02: `prompt_v6` (derivado de `prompt_v5`), `contract.schedule` `full_time` por defecto y `MAX_TOKENS=5000` (solo desarrollo, sin red, sin re-etiquetado ni pasada) | `cli.py contract --check` 0 (prompt v6, max_tokens 5000, errors=[]); 196 tests de IA passed; `convergence --check` 0; `thresholds_v1.json`, `schema_v1.json` y `prompt_v5.md` intactos | `t02b-contract-v6.md` | 0 € |
| 2026-12-15 | T-04 | Runner por lotes con cliente inyectable, versión determinista, dedup, caché, reintentos, timeout y hard stop | 27 tests passed (`test_ai_runner.py`, `test_ai_idempotency.py`); 196 tests de IA; `contract --check` 0 | `t04-runner.md` | 0 € |
| 2026-12-15 | T-04 | Smoke real de 100 ofertas (10 descripciones únicas, 70B congelado, concurrencia 2) | `degraded` fail-soft: 9 `ok` + 1 `error` (`missing_evidence`), 100 ofertas mapeadas, 13 llamadas (reintentos), 72.425/8.669 tokens, p50/p95 9,2/13,7 s, reconciliación ok | `run_t04_smoke.py`, `t04-runner.md` | 0,045570 € (factura real `[NO VERIFICADO]`) |
| 2026-12-15 | T-05 | Caché de contenido, mapa de ofertas, métricas de run y MERGEs idempotentes en `storage.py`; notebook con persistencia | 15 tests passed (`test_ai_storage.py`); 238 tests de IA passed; `contract --check` 0; reconciliación con cola y `degraded` cubiertos; Spark/Delta real `[NO VERIFICADO]` | `t05-idempotency.txt` | 0 € |
| 2026-12-16 | T-06 | 19 escalares `ai_*` y 4 puentes + vista `v_fact_offer_skills_all` en gold; `fact_offers` 29→48 columnas; oferta sin IA conserva `NULL`; `ai_confidence` mínimo | 18 tests passed (`test_ai_gold.py`: 15 puros + 3 Spark locales); `pytest test_pbi_export.py` actualizado en T-06 a 48 columnas físicas (export sigue 31); 0 €; Delta real/conteos `[NO VERIFICADO]` hasta T-08/T-12 | `t06-gold.md`, `verifier-T-06.md` | 0 € |
| 2026-12-16 | T-07 | Export Power BI aditivo 31→50: 31 columnas actuales intactas (incluida `description_clean`) + 19 `ai_*` nullables; 48 físicas; 6 tablas y `meta.json`; sin puentes | 28 tests passed (`test_pbi_export.py`, puros + Spark locales, escritura local del export); export web intacto (20 columnas sin `description_clean`); verificación APTA CON CAMBIOS (`verifier-T-07.md`, 0 BLOQUEANTE); 0 €; refresh Power BI y export ADLS real `[NO VERIFICADO]` hasta T-08/T-12 | `t07-export.md`, `verifier-T-07.md` | 0 € |
| 2026-12-16 | T-08 | Tarea `AI_Description_Extraction` en el bundle (`run_if` de gold `ALL_DONE`, timeout 600 s, params `ai_max_workers=4` y `ai_cap_run_eur` default 0.25; override 0.05 en el run de dev) + run de dev | `bundle validate` 0; run 1 `259935718052639` 21 min 04 s, 10/10 tareas SUCCESS, IA `degraded` (14 error, 0 ok) por parseo de `ai_query`; gold/exports siguieron en verde (fail-soft real); corregido `SparkAiQueryModel`, probe `28497813582806` ok, run 2 `178250095234395` 12 min 45 s, 10/10 SUCCESS, IA `degraded` 6 ok + 8 error, 95.385/13.364 tokens estimados por longitud, 0,0627208 € estimados (cap 0,05 superado +0,0127 por reintentos de validación, documentado para T-10); gold 38.863 ofertas sin duplicar, 6 con `ai_*` v6/modelo, puentes 19/4/0/15, export PBI 50 columnas x 38.863 y 6 Parquet; verificado con AzCopy+pyarrow y `tables get`, warehouse `STOPPED`; verificación independiente APTA CON CAMBIOS (0 BLOQUEANTE) | `t08-dev-run.txt`, `verifier-T-08.md` | ~0,75 € estimados (factura real `[NO VERIFICADO]`) |
| 2026-12-16 | T-09 | Auditoría, muestra determinista de revisión (`ops.ai_review`/`gold.v_ai_review_sample`), check `ai_extraction_status` en `Publish_Run_Summary` y `cli.py metrics --last` | 16 tests passed (`test_ai_metrics.py`), 77 `test_run_metrics.py` passed; `cli.py metrics --last` exit 0 sobre run real `178250095234395` (6 ofertas, 83 filas, sin PII) y exit 1 con `--cap-run-eur 0.05` (cap real del run); snapshot regenerable con `evidence/make_t09_snapshot.py`; verificación APTA CON CAMBIOS (0 BLOQUEANTE de código; higiene de staging); 0 € (sin run nuevo; escritura Delta de `ops.ai_review` y muestra 10–20 verificadas en T-12) | `t09-metrics.txt`, `t09-review-sample.md`, `make_t09_snapshot.py`, `verifier-T-09.md` | 0 € |
| 2026-12-16 | T-10 | Seguridad adversaria y hard stop de coste: presupuesto por intento con reintentos y liquidación única (`RunBudget`), uso/coste contabilizado antes de parsear el contenido, `month_to_date_eur` cableado en el notebook y tests adversarios | 43 tests `test_ai_security.py`/`test_ai_cost.py` (19 + 24) + 47 runner/idempotencia/storage = 90 passed; `test_ai_docs.py` 12 passed; `month_to_date_cost` sin warehouse; `contract --check` 0; `convergence --check` 14/14 RF 0; correcciones de revisión y verificación: sin doble `settle`, tokens/coste/reintentos en JSON inválido/truncado (`finish_reason=length`), límite 0 bloquea estimaciones positivas, cap efectivo también con estimación `cost_zero`, `hard_stop`/`hard_stop_reason` en corte de reintento (`budget_exhausted`, `run_cap`/`month_cap`), precisión de límites con concurrencia y test del stub `metrics --last` actualizado al contrato real de T-09; sin BLOQUEANTE de seguridad; 0 € | `t10-cost.md`, `t03-security.md`, `verifier-T-10.md` | 0 € |
| 2026-12-16 | T-11 | Protocolo de agentes, convergencia y `AGENTS.md`: checklist y plantilla de verificador cerradas, matriz al día (14 RF e historial T-03..T-11) y `AGENTS.md` aplicado tras aprobación de la persona con política de push sin consentimiento previo y merge/tag/borrado de la rama con petición explícita | `verification-checklist.md` y `verifier-template.md` cerrados; `convergence.md` actualizado y `convergence --check` rc 0 (14/14 RF); `AGENTS.md` modificado y alineado con la política aprobada; `verifier-T-11.md` APTA CON CAMBIOS (0 BLOQUEANTE, 0 MAYOR; 1 MENOR documental e INFO corregidos en cierre); `tasks.md` T-11 `[x]`; `test_ai_docs.py` 12 passed; commit de T-11 pendiente de ejecutar por el orquestador; 0 € | `t11-protocol.md`, `verifier-T-11.md` | 0 € |
| 2026-12-16 | T-12 | Run de producción manual autorizado `488862236403509` + verificación Delta/exports sin SQL + `metrics --last` + `eval` test congelado | 10/10 tareas SUCCESS 21 min 0,92 s; IA `degraded` fail-soft 64 ok + 9 error + 1 skipped + 31.493 en cola (reconciliación ok); 317.700/38.329 tokens, 0,200318 € estimados (cap 0,25 €/run); `version_id` `fc9f1338c5387b36` determinista; `ops.ai_review` 180 filas / 12 ofertas (10–20), 0 PII en contenido, 175/180 con valor+evidencia+confianza; `gold.v_ai_review_sample` VIEW ok; `ops.run_metrics` con `checks.ai_extraction_status` ok/degraded/warning; exports PBI 38.886 x 50 y web 38.886; `metrics --last` exit 0 (12 ofertas/180 filas); `eval` 60 muestras, 10/13 umbrales, 3 fallos esperados (exit 1); refresh Power BI confirmado por la persona 2026-12-17 (warehouse STOPPED, 0 consultas en historial); dashboard publicado 2026-12-17 desde main (workflow_dispatch `50001572731` success, `data_date=2026-12-16`, `fact_offers` 38.886; la protección `github-pages` había rechazado la rama y se resolvió con el merge y dispatch desde main); merge `cc31eb1` en main; run programado 2026-12-20 pendiente ordinario; verificación independiente `verifier-T-12.md` APTA CON CAMBIOS (0 BLOQUEANTE, 0 MAYOR, 2 MENOR corregidos en cierre; 1 INFO); 28 tests; T-12 `[x]` | `t12-prod-run.txt`, `t12-review-sample.md`, `t09-last-run.json`, `verifier-T-12.md` | 0,200318 € estimados de tokens + ~0,31 € clúster ordinario de producción (facturas `[NO VERIFICADO]`); 0 € de desarrollo; refresh Power BI confirmado por la persona 2026-12-17, 0 € adicionales; dashboard publicado 2026-12-17 desde main (workflow_dispatch `50001572731`), 0 € |
| 2026-12-17 | T-13 | Cierre documental de T-13: nota de gobierno, RUNBOOK §9.9, roadmaps, costes, evidencia y `AGENTS.md` aprobado y aplicado | `docs/ai/governance.md` (contrato, decisiones, coste, evaluación, errores reales y protocolo) y `docs/RUNBOOK.md` §9.9 (inglés; 10 tareas, 50 columnas, 6 Parquet + `meta.json`, fail-soft, cap 0,25 €/run y 1 €/mes, CLI, verificación sin SQL y revisión humana); `docs/es/ROADMAP.md` y `docs/databricks-de/roadmap.md` al día (spec 013 verificada en rama, pendiente merge/dispatch; sin declarar dashboard publicado); `docs/costs.md` con T-13 0 € y T-12 verificado; `AGENTS.md` con diff presentado, aprobado por la persona el 2026-12-17 y aplicado en la rama; `cli.py docs --check` exit 0 (6/6 `ok`), `test_ai_docs.py` 12 passed, `convergence --check` exit 0 (14/14; 7 En curso, 5 Verde, 2 Desviación aprobada, 0 Pendiente), 40 enlaces relativos verificados, `git diff --check` exit 0; `verifier-T-13.md` **APTA CON CAMBIOS** (0 BLOQUEANTE, 0 MAYOR, 3 MENOR documentales corregidos en cierre; 1 INFO); `tasks.md` T-13 `[x]` y `convergence.md` RF-13 `Verde` con historial de verificación; 0 secretos/PII; 0 € | `t13-docs.md`, `verifier-T-13.md` | 0 € |

## T-01 — Factibilidad, corpus y línea base

- Endpoints `databricks-gpt-oss-20b`, `gpt-oss-120b`, `llama-3.1-8b`,
  `llama-3.3-70b` en `READY`; no hay DeepSeek V4.1 Flash.
- GPT-OSS-20B con JSON Schema estricto y `reasoning_effort=low`: 1.707 tokens
  de entrada + 688 de salida; sin schema inventa claves. Llama 3.3 70B es la
  referencia de calidad (~8,82 €/mes a 1.000/sem); Llama 3.1 8B no es fiable.
- Con el contrato completo, 1 €/mes cubre ~700–850 nuevas/semana; el resto
  queda en cola. Detalle en `evidence/t01-feasibility.md` y
  `evidence/t01-corpus.md`.
- Cerrada con `[NO VERIFICADO]` en la ejecución real de `ai_query`, el volumen
  de las 4 fuentes y Power BI; se cierran en T-04/T-08/T-07/T-12.

## T-02 — Gold set y bake-off

- Muestra: 150 ofertas (120 LinkedIn + 30 Multi-site), 90 `dev` / 60 `test`,
  111 EN / 39 ES; manifiesto en `evidence/t02-goldset.md` y
  `evidence/t02-goldset.jsonl` (sin textos ni PII).
- Guía de etiquetado: `evidence/t02-labeling-guide.md`.
- Cuaderno local de etiquetas: `make_labeling_worksheet.py` genera 150 filas con
  texto y pre-etiquetas; el fichero con descripciones vive fuera del repo.
- Plan del bake-off: `evidence/t02-bakeoff-plan.md` (2 prompts × 2 modelos,
  piloto de 3 y bake-off de 90, coste ≈0,68 € medido en el smoke T-02b; el plan
  inicial estimaba ~0,4 €).
- Piloto de 3 ofertas: `evidence/t02-pilot.md` y `t02-pilot-metrics.json`.
  v2/v3 se descartan; **v4 (v1 + anexo mínimo) fue candidato** y v1 +
  reparación es la referencia (schema 1.0, evidencia 0.957, alucinación 0.043,
  skills F1 0.754).
- **T-02 silver final (2026-12-14):** **150/150 etiquetas** (**90 `dev` + 60
  `test`**) con DeepSeek V4 Pro vía OpenCode Go (`variant=high`,
  `labeler="model:deepseek-v4-pro"`, `draft=true`); todas `ok` con
  `labeling.validate_expected`, sin PII. Manifiesto sin textos en
  `evidence/t02-silver-manifest.jsonl`; detalle en
  `evidence/t02-silver-labels.md`. Coste histórico estimado: **1,860070 USD
  ≈ 1,72 €** en 4 pasadas (el manifiesto final suma 0,680310 USD porque solo
  conserva la última pasada de cada fila; no es el libro de costes). Factura
  real de OpenCode Go `[NO VERIFICADO]`.
- **Incidencia de reanudación:** la primera reanudación sobrescribió 72
  etiquetas `dev` por `_write_jsonl`; se corrigió en `f7b8df7` con
  `_merge_labels` y tests de regresión. Se recuperaron con 3 pasadas
  (reintentos de 78, 72 y 51 ofertas); no se perdió ninguna etiqueta en el
  resultado final.
- **Visor local de spot-check:** `...-local-data\t02-spotcheck.html` (no
  versionado), 12 ofertas `dev`, semilla `20261213`, incluye Multi-site. En
  `dev` no hay `language=es` ni `seniority=Executive`; el HTML lo documenta.
- **Spot-check humano cerrado (2026-12-14):** **117/120 bloques OK**;
  **3 bloques marcados `Revisar`** (**2,5 %**) = **2 correcciones** de
  `seniority` aplicadas en las etiquetas locales y **1 confirmación** de la
  abstención de `contract` sin cambio. Revalidación posterior: 150/150 `ok`,
  0 errores, sin PII, `labeler` y `draft=true` intactos. Detalle en
  `evidence/t02-spotcheck.md`; el JSON de revisión es local y no se versiona.
- **Bake-off completo (2026-12-14):** 90 `dev` × 2 prompts (`prompt_v1`,
  `prompt_v4`) × 2 modelos (`databricks-gpt-oss-20b`,
  `databricks-meta-llama-3-3-70b-instruct`) = 360 llamadas, concurrencia 4,
  perfil `vs_code`, modo real, sin `test`. **343/360 `ok`, 17 errores** (15
  HTTP 429 de tokens de salida/minuto en 20B: 5 en `v1` y 10 en `v4`; 2
  `TimeoutError` en `v1`/70B), 0 fallbacks; `v4/70b` sin errores. **Ninguna
  combinación cumple los umbrales provisionales** (schema ≥ 99 %, evidencia
  ≥ 98 % y resto; la mejor, `v4/70b`, queda en schema 97.8 % y evidencia
  92.8 %). **Sin ganador:** no se ejecuta `test`, no se congelan
  `prompt_v1`/`schema_v1`/`model_v1` y `thresholds_v1.json` no se modifica;
  decisión pendiente de la persona (detalle y opciones en
  `evidence/t02-bakeoff.md`). **Coste medido del bake-off: 0.592934 €** (suma
  de `usage` de las 343 llamadas `ok`; factura real `[NO VERIFICADO]`).
  `thresholds_v1.json` sigue provisional y los absolutos quedan
  `[NO VERIFICADO]` hasta T-12. T-02 no está cerrada.
- **Ajuste `ai_usage`/`prompt_v5` (2026-12-14, commit `88a985a`,
  `verifier-T-02-adjust.md` APTA):** en `normalize.py`, `uses=false` con
  `type=unknown` pasa a abstención (`uses=null`); `prompt_v5` es candidato no
  activo (`PROMPT_VERSION` sigue `v1`); `max_tokens` configurable en el
  bake-off; re-puntuación offline de `v4/70b` con el código corregido (90/90:
  evidencia 95.6 %, alucinación 4.4 %, 10 fallos; `thresholds_v1.json` sin
  cambios). Detalle en `evidence/t02-bakeoff-rescore-v4.md` y
  `t02-prompt-v5.md`.
- **Pasada nueva `v5/70b` (2026-12-14, aprobación explícita de la persona):**
  `prompt_v5` × `llama-3.3-70b` sobre 90 `dev`, `max_tokens=2400`: primera
  tanda con concurrencia 4 → 72 `ok` + 18 HTTP 429 (10 QPS + 8 tokens de
  salida/minuto); reintento de los 18 con concurrencia 1 → 18/18 `ok`; total
  **90/90 `ok`, 0 errores, 0 fallbacks**. Re-puntuación offline
  (`rescore_bakeoff.py`, 90/90 emparejadas, 0 ausentes): schema 94.44 % (85/90;
  4 filas por evidencia >120 en `benefits`/`languages` y 1 JSON truncado por
  `finish_reason=length`; `stop` 89/90), evidencia 98.06 % (1240 valores, 24
  inválidos, 1212 aceptados), alucinación 1.94 %, skills F1 47.96 % (P/R
  72.91/35.73), must F1 42.84 % (62.24/32.66), seniority 63.33 %, years
  84.78 %, education 82.22 %, contract 47.78 %, ai_usage 80.00 %, salary
  88.89 %, languages F1 44.44 % (41.94/47.27), benefits F1 60.64 %
  (61.39/59.90), cobertura 94.44 %, abstención 0.00 %, latencia p50/p95
  10015/16474 ms, coste/1.000 3.2929 €; **`passed=false` con 9 fallos**
  (schema, skills, must, seniority, education, languages, benefits, ai_usage y
  salary). Pasan **evidencia, alucinación, years y cobertura**. **Sin ganador
  congelado**, `test` no ejecutado, `thresholds_v1.json` sin cambios;
  pendiente de decisión de recalibración de umbrales/fusión. Detalle en
  `evidence/t02-bakeoff-v5.md` y `t02-bakeoff-v5-70b-metrics.json`.
  **Coste medido: 0.296362 €** (72 primeras `ok` 0.234493 € + 18 reintentos
  0.061869 €; factura real `[NO VERIFICADO]`); **T-02 acumula ≈2.61 €**
  (etiquetas ≈1.72 € + bake-off 0.592934 € + v5/70b 0.296362 €) de los
  **3.0 €** del techo de T-02 ampliado por aprobación explícita (2026-12-14),
  remanente ≈0.39 €; sumando smokes históricos ronda ≈2.64 €; el techo global
  de 5 € no se supera. `thresholds_v1.json` sigue provisional y los absolutos
  quedan `[NO VERIFICADO]` hasta T-12. T-02 no está cerrada.
- **Decisión aprobada (2026-12-15, aprobación explícita de la persona):**
  umbrales provisionales recalibrados (`thresholds_v1.json`, tabla y
  justificación en `evidence/t02-thresholds.md`; **`schema_valid_rate` ≥ 0,95**
  aprobado explícitamente el 2026-12-15, bajado de 0,99), reparación de
  evidencia >120 en items y bloques (`validate.repair_evidence`), congelación de
  `prompt_v5`/`schema_v1`/`llama-3.3-70b` con `MAX_TOKENS=4000` y pasada única
  de `test` para el paso siguiente (en ese momento no ejecutada).
  Re-puntuación offline `v5/70b` con código y umbrales nuevos (`rescore-fixed`):
  **schema 96.67 % (87/90)**, evidencia 98.05 %, alucinación 1.95 %; con el
  umbral aprobado de schema 0,95 se cumplen los **13 umbrales en `dev`** (con el
  umbral anterior 0,99 el informe daba `passed=false` con 1 fallo de schema). La
  expectativa inicial de 89/90 no se cumple porque 2 de las 4 filas originales
  con evidencia >120 (`linkedin-4487131048` `benefits[2]` y
  `linkedin-4488529527` `languages[0]`) no son subcadena normalizada exacta y su
  valor no tiene alias en la descripción; conforme a la regla aprobada no se
  reparan y siguen rechazándose (la otra fila inválida es el JSON truncado
  `linkedin-4489695428`, `finish_reason=length` a 2400 tokens). En ese momento
  `test` no ejecutado; absolutos `[NO VERIFICADO]` hasta T-12.
- **Retry `dev` y re-puntuación offline final (2026-12-15):** retry de
  `linkedin-4489695428` con `max_tokens=4000` y concurrencia 1 (≈89,1 s):
  HTTP 200 `status=ok`, 0 fallback, pero `finish_reason=length` con 4000 tokens
  de salida (5610 + 4000 = 9610) y JSON inválido (`Unterminated string`):
  **el truncamiento persiste**; sin 429; coste incremental **0,008153 €**
  (factura real `[NO VERIFICADO]`). `runs\` queda con 90 crudas y se
  re-puntuaron offline (`rescore-frozen`): 90/90 emparejadas, 1280 valores
  (25 evidencia inválida, 1251 aceptados), **schema 96,67 % (87/90; 3
  schema-inválidas: `linkedin-4487131048` `benefits[2]` y
  `linkedin-4488529527` `languages[0]` >120 no reparables, y
  `linkedin-4489695428` JSON truncado a 4000 tokens)**, evidencia 98,05 %,
  alucinación 1,95 %, skills F1 48,91 % (must 43,12 %), seniority 64,44 %,
  years 89,13 %, education 84,44 %, contract 50,00 %, ai_usage 82,22 %,
  salary 91,11 %, languages F1 47,93 %, benefits F1 63,66 %, cobertura 96,67 %,
  abstención 0,00 %, p50/p95 10015,29/16474,29 ms, coste/1.000 3,3176 €
  (refleja las 90 crudas actuales con la fila retry; gasto incremental
  0,008153 €). **`passed=true` con `failures=[]` en `dev`**, que **no implica
  que `test` pase** ni recupera la fila truncada. Detalle en
  `evidence/t02-bakeoff-v5-frozen-dev.md` y
  `t02-bakeoff-v5-70b-frozen-metrics.json`.
- **Pasada única `test` (2026-12-15):** 60 ofertas, contrato congelado
  `prompt_v5`/`schema_v1`/`llama-3.3-70b` (`MAX_TOKENS=4000`), concurrencia 1,
  sin reintentos, 642,9 s: **60/60 `ok`, 0 errores, 0 fallbacks**;
  **`passed=false` con 3 fallos**: `evidence_valid_rate` 97,64 % < 98 %,
  `hallucination_rate` 2,36 % > 2 %, `languages_f1` 30,00 % < 40 %; **10/13
  umbrales cumplidos**; schema 95,00 % (57/60; 2 truncamientos `length` a 4000
  tokens: `linkedin-4304179362`, `linkedin-4486866248`; 1 evidencia >120 no
  reparable `linkedin-4485483859`), skills F1 58,39 % (must 52,05 %),
  seniority 75,00 %, years 91,18 %, education 88,33 %, contract 41,67 %,
  ai_usage 83,33 %, salary 90,00 %, benefits F1 72,05 %, cobertura 95,00 %,
  abstención 0,00 %, p50/p95 7984,21/19930,66 ms; 0 PII; coste **0,203084 €**
  (factura real `[NO VERIFICADO]`). `test` no se usa para elegir y **no se
  cambia nada con `test`**; la persona aceptó explícitamente estos resultados el
  2026-12-15 como **desviación aprobada** y T-02 se cerró (`[x]`) con el
  contrato congelado y los umbrales sin cambios (detalle en
  `evidence/t02-test.md` y la fila de cierre). Detalle en
  `evidence/t02-test.md` y `t02-test-v5-70b-metrics.json`.
- **Aceptación y cierre de T-02 (2026-12-15, aprobación explícita de la
  persona):** la persona acepta los resultados de la pasada única `test` pese a
  los 3 umbrales provisionales incumplidos (`evidence_valid_rate` 97,64 % <
  98 %, `hallucination_rate` 2,36 % > 2 %, `languages_f1` 30,00 % < 40 %;
  10/13 umbrales cumplidos; 2 truncamientos a 4000 tokens; 0 PII; 60/60 `ok`) y
  decide seguir con `prompt_v5`/`schema_v1`/`llama-3.3-70b`. Los umbrales no se
  cambian, `test` no se usa para ajustar ni se repite la pasada; T-02 se cierra
  como **desviación aprobada**, con los 3 fallos explícitamente registrados (el
  cierre no convierte los umbrales en verdes). **0 € de gasto nuevo**; acumulado
  de T-02 ≈2,82 € de 3,0 € (remanente ≈0,18 €); factura real `[NO VERIFICADO]`.
  Los umbrales absolutos siguen `[NO VERIFICADO]` hasta T-12.

## T-02b — Contrato post-T-02: `full_time` por defecto y `MAX_TOKENS=5000`

- **Decisión 2026-12-15 (aprobación explícita de la persona; coste 0 €):** solo
  desarrollo, sin gasto. Se activa `prompt_v6` (derivado de `prompt_v5`, que se
  conserva intacto como candidato histórico) con `schema_v1`,
  `llama-3.3-70b` y `MAX_TOKENS=5000` (4000 de tope en `test` + 25 % de
  holgura); el prompt v6 y el etiquetador abstienen `contract.schedule="unknown"`
  si no hay declaración ni señal y la normalización del contrato infiere
  `full_time` por defecto; `contract.type` sigue solo declarado y los valores
  explícitos (`full_time`/`part_time`/`reduced`) exigen evidencia.
  `thresholds_v1.json` y `schema_v1.json` no se tocan; no se re-etiqueta, no se
  ejecuta pasada nueva y no se cambia ningún umbral.
- **Semántica de validación:** un `schedule` explícito
  (`full_time`/`part_time`/`reduced`) exige evidencia válida; `type=unknown` con
  `schedule=unknown` previo a normalizar se trata como abstención (sin
  `missing_evidence`, no cuenta como valor extraído y exige `r` por `type`
  unknown), manteniendo `normalized.contract.schedule="full_time"`; `type`
  declarado con schedule por defecto exige evidencia del `type` y no exige `r`.
  La PII se sigue escaneando en crudo y el límite de evidencia ≤120 se mantiene;
  `repair_evidence` sigue reparando schedules explícitos con alias.
- **Tests:** `cli.py contract --check` → prompt v6, `max_tokens 5000`,
  `errors=[]`, rc 0; suite de IA (`test_ai_bakeoff`, `test_ai_contract`,
  `test_ai_cost`, `test_ai_docs`, `test_ai_eval`, `test_ai_labeling`,
  `test_ai_security`, `test_ai_spotcheck`, `test_ai_validation`) → 196 passed;
  `cli.py convergence --check` → 14/14 RF, rc 0.
- **Compatibilidad de etiquetas silver:** las etiquetas existentes no se
  regeneran; las que traen `contract.schedule=unknown` se normalizan a
  `full_time` y las abstenciones `type=unknown` + `schedule=unknown` + `e=null`
  + `r` siguen siendo válidas como abstención. Los datos locales no se tocan.
- **Límites:** `prompt_v6` no se ha medido en el gold set (ni `dev` ni `test`),
  no se ha re-etiquetado y no hay pasada nueva; la medición queda pendiente de
  aprobación y presupuesto. Umbrales sin cambios; calidad absoluta y umbrales
  absolutos `[NO VERIFICADO]` hasta T-12.

## T-03 — Contrato y validación

- Paquete `databricks_notebooks/ai_extraction/`: `schema_v1.json`, `prompt_v1.md`,
  `thresholds_v1.json`, `contract.py`, `prompt.py`, `normalize.py`,
  `validate.py`, `cost.py`, `eval.py`, `governance.py` y `cli.py`.
- **89 tests puros** en el commit de T-03; **163 tests de IA** con los tests de
  T-02/T-02a/T-02b (2026-12-14). `contract --check` y `convergence --check`
  salen 0.
- PII escaneada sobre la extracción cruda antes de normalizar; `currency` ISO
  4217; `r` en los seis bloques; `description_clean` aceptado por `validate`;
  endpoints Llama mapeados; `eval` no da evidencia/alucinación verdes sin
  descripción; JSON duplicado/`NaN`/`Infinity` rechazados.
- T-02 añade a `validate.py` la reparación de evidencia (longitud/paráfrasis):
  ventana exacta ≤120 que contiene el valor, solo desde `description_clean`,
  re-escaneada para PII; si el valor no está, se rechaza. `eval` mide evidencia
  a nivel de valor y `coverage` cuenta solo valores aceptados.
- Ver `evidence/t03-contract.md` y `evidence/t03-security.md`. Residuales
  R-01/R-02/R-04 cerrados; R-05 (tamaño) es informativo. Verificación final:
  **APTA** sin bloqueantes (`verifier-T-03.md`).

## T-04 – Runner fail-soft

- 
unner.py con cliente de modelo inyectable, lotes, concurrencia, timeout,
  reintentos con backoff, caché por (description_hash, version_id), estados
  ok/error/skipped/queued y métricas. storage.py crea
  ops.ai_extraction_versions con MERGE determinista. Notebook
  i_extraction_build.ipynb invoca el runner.
- **27 tests** (	est_ai_runner.py, 	est_ai_idempotency.py) + 196 tests de IA;
  contract --check 0. Smoke real de 100 ofertas con 10 descripciones únicas
  (70B congelado, concurrencia 2): degraded fail-soft, 9 ok + 1 error
  (missing_evidence), 100 ofertas mapeadas, 13 llamadas, 72.425/8.669 tokens,
  p50/p95 9,2/13,7 s, reconciliación ok, coste **0,045570 €** (factura real
  [NO VERIFICADO]). Detalle en evidence/t04-runner.md.
- Límite: 10 descripciones únicas reales (no 100) por el techo de 0,05 €;
  Spark/Delta real [NO VERIFICADO].

## T-05 – Caché de contenido y mapa de ofertas

- storage.py: DDL y MERGEs idempotentes de silver.ai_description_extraction
  (clave (description_hash, version_id), JSON crudo, normalizado con
  evidencia, FK 
ersion_id), silver.ai_offer_extraction (clave
  (source_scraper, job_id), 
irst_seen_at preservado) y
  ops.ai_extraction_runs; sync_extraction orquesta los 4 MERGEs.
- **15 tests** (	est_ai_storage.py) y **238 tests de IA** en verde; doble MERGE
  no duplica, versión nueva no sobrescribe la antigua, error se reintenta,
  ok no se pisa, mapa con dos ofertas por descripción, join a versión y
  reconciliación con cola. Detalle en evidence/t05-idempotency.txt.
- Límite: integración Spark/Delta real [NO VERIFICADO] en local; se cierra en
  T-08/T-12. Coste 0 €.

## T-06 — Gold

- `ai_extraction/gold.py`: selección por fuente ganadora/última `ok`, 19
  escalares nulables, 4 tablas puente (`fact_offer_skills_ai`,
  `fact_offer_languages`, `fact_offer_certifications`, `fact_offer_benefits`),
  vista `fact_offer_skills_all` (regex + llm con `source`), DDL y
  `CONTRACT_COVERAGE`.
- `Prepare_Gold.py`: `FACT_OFFERS_COLUMNS` 29→48; `build_gold(..., ai_tables=)`
  adjunta escalares sin duplicar ofertas y mantiene puentes vacíos si falta IA;
  `gold_build.ipynb` lee las 3 tablas de IA de forma opcional y crea la vista.
- **18 tests** (`test_ai_gold.py`, 15 puros + 3 Spark locales) y
  `test_pbi_export.py` actualizado a 48 columnas físicas; 0 €. Detalle en
  `evidence/t06-gold.md`. Límite: conteos Delta reales `[NO VERIFICADO]` hasta
  T-08/T-12.

## T-07 — Export

- `Prepare_PBI_Export.PBI_FACT_OFFERS_COLUMNS`: 31→50 columnas (31 actuales
  intactas en orden, incluida `description_clean`, + 19 `ai_*` escalares
  nullables); 48 físicas = 48 gold + `GeoCountry`/`GeoRegion`. `PBI_TABLES`
  sigue con las 6 tablas y `meta.json` no cambia; no se exportan tablas puente.
- **28 tests** (`test_pbi_export.py`, puros + Spark locales incluida escritura
  local del export) en verde; export web intacto (20 columnas sin
  `description_clean`); 0 €. Detalle en `evidence/t07-export.md`.
- **Pendiente `[NO VERIFICADO]`:** refresh completo de Power BI con warehouse
  `STOPPED` (T-12) y export real en ADLS del workspace (T-08); no se afirma que
  el informe funcione hasta el refresh.

## T-08 — Job y run de dev

- `resources/elt.job.yml` incorpora `AI_Description_Extraction` tras las 4
  silvers, timeout 600 s, `run_if: ALL_SUCCESS` para la tarea y
  `Gold_Complete_Catalog` con `run_if: ALL_DONE` (según plan §8.1: tolera el
  fallo de la IA, pero también hace que gold continúe si falla una silver;
  cambio de semántica documentado y a confirmar en la revisión/T-12); params
  `ai_max_workers` y `ai_cap_run_eur` (default 0.25; override 0.05 en el run
  de dev). `bundle validate -t dev` 0.
- Run 1 `259935718052639` (21 min 04 s, 10/10 SUCCESS): IA `degraded` 14
  error/0 ok; el parseo de `ai_query` descartaba la respuesta; gold/exports
  siguieron (fail-soft real). Corregido `SparkAiQueryModel` (schema_version
  fuera del request JSON Schema, lectura robusta del STRUCT response/error) +
  probe de una llamada ok.
- Run 2 `178250095234395` (12 min 45 s, 10/10 SUCCESS): IA `degraded` con
  6 ok + 8 error de validación (`seniority`/`languages` evidencia), 31.529 en
  cola; 95.385/13.364 tokens y 0,0627208 € (cap 0,05 superado en 0,0127;
  T-10 endurece hard stop con coste real). Gold: 38.863 ofertas (sin
  duplicar), 6 con `ai_*` (`prompt_v6`, modelo 70B), puentes 19 skills / 4
  languages / 0 certifications / 15 benefits, vista de skills 6 columnas.
  Export PBI: 6 Parquet, `fact_offers` 38.863 x 50 columnas, `data_date`
  2026-12-16. Verificado sin abrir warehouse (`STOPPED`): AzCopy+SAS, pyarrow
  y `tables get`; `ops.ai_extraction_runs` 2 filas, sin duplicados; silver
  15 descripciones actuales y 8745 ofertas mapeadas.
- Observación: 8731 ofertas tienen descripción vacía (skipped); se
  documenta para T-12. Coste T-08 ~0,75 € estimados (techo 1,00 €; factura
  real `[NO VERIFICADO]`). Detalle en `evidence/t08-dev-run.txt`.

## T-09 — Observabilidad y revisión

- `ai_extraction/metrics.py`: muestreo determinista por hash
  (`sha256(seed|source_scraper|job_id|description_hash)`, semilla
  `ai-review-v1`, tamaño por defecto 12, una oferta por descripción `ok`),
  redacción de email/teléfono en `validate.redact_pii`, tabla `ops.ai_review`
  (MERGE por `review_id` que conserva `review_status`/`review_notes`/
  `reviewed_at`), vista `gold.v_ai_review_sample`, `build_run_check` y
  `snapshot_payload`. Nombres propios: `[NO VERIFICADO]` (revisión humana).
- `ai_extraction_build.ipynb` construye la muestra, pasa
  `sample_review_count` a `sync_extraction` y escribe `ops.ai_review` +
  vista; `ai_review.ipynb` permite revisar valor/evidencia/confianza.
- `Run_Metrics.py`/`run_summary.ipynb`: check `ai_extraction_status` (ok para
  `ok`/`degraded`, coste dentro de cap y reconciliación; `warning` visible
  para `degraded` o error_rate > 20 %; falla si falta fila, `error`, coste
  fuera de cap o reconciliación rota) sin tumbar las tareas de negocio;
  `resources/elt.job.yml` pasa `ai_cap_run_eur` a `Publish_Run_Summary`.
- `cli.py metrics --last`: lee snapshot `{run, sample}` (por defecto
  `evidence/t09-last-run.json`, o `--input`/`AI_METRICS_LAST`) y publica run,
  check, `sample_review_count`, `sample_rows` y filas con valor/evidencia/
  confianza.
- **Tests:** 16 tests (`test_ai_metrics.py`) y 77 (`test_run_metrics.py`) en
  verde; `cli.py metrics --last` exit 0 sobre la fila real del run
  `178250095234395` y muestra determinista de 6 ofertas / 83 filas sin PII
  (`t09-last-run.json`, `t09-review-sample.md`, regenerable con
  `evidence/make_t09_snapshot.py`), y exit 1 con `--cap-run-eur 0.05`. La
  escritura real en Delta de `ops.ai_review`/vista y la muestra de 10–20
  ofertas (tamaño por defecto 12) se verifican en T-12 (T-09 coste 0 €, sin
  nuevo run de dev); DDL/MERGE/vista cubiertos por tests puros y fake Spark.
  Verificación independiente APTA CON CAMBIOS (`verifier-T-09.md`, 0
  BLOQUEANTE); desviación de tamaño del diff funcional (~650–700 líneas >
  ~400) registrada en `tasks.md`. Detalle en `evidence/t09-metrics.txt`.

## T-10 — Seguridad y coste

- `runner.py`: `RunBudget` reserva la estimación conservadora de una llamada
  por intento (incluidos reintentos), liquida el coste real **una sola vez por
  intento** (bandera `settled`; cubre excepción tras respuesta válida y
  concurrencia) y, si no cabe, deja `queued` (descripción no iniciada) o corta
  el reintento (`budget_exhausted`). El contenido se extrae sin parsear:
  `normalize_usage` (con `usage` explícito o estimación por longitud), coste y
  liquidación se calculan **antes** de `parse_content`, así que JSON
  inválido/truncado (incluido `finish_reason=length`) conserva tokens, coste y
  reintentos. `RunBudget` con límite 0 bloquea cualquier estimación positiva
  (una llamada de coste 0 puede reservarse) y el cap efectivo se aplica también
  con estimación `cost_zero`. `hard_stop`/`hard_stop_reason`
  reflejan cola y corte de reintento (`run_cap` o `month_cap`; se conserva
  `month_cap_exhausted`); `usd_per_eur` se propaga.
- `cost.py`: `month_to_date_eur` suma costes del mes UTC ignorando filas
  inválidas; `storage.month_to_date_cost` lee `ops.ai_extraction_runs` con el
  Spark del job sin SQL warehouse; `ai_extraction_build.ipynb` lo calcula y
  pasa `month_to_date_eur` al runner (cierra la desviación de T-08: reintentos
  y techo mensual).
- Tests adversarios y de coste: `43 passed` (19 `test_ai_security.py` + 24
  `test_ai_cost.py`, incluyendo JSON malicioso/claves duplicadas/NaN, campos
  extra, PII sin eco, `degraded` no rompe gold, presupuesto con reintentos que
  deja `queued`, `month_to_date`, cableado del notebook, liquidación única con
  uno y dos workers, JSON truncado con `usage` explícito y
  `finish_reason=length`, límite 0, `cost_zero` con cap efectivo y uso real, y
  corte de reintento sin cola run/mes) y
  `47 passed` en runner/idempotencia/storage (`90 passed` combinados).
  `test_ai_docs.py` `12 passed`; el test del stub `metrics --last` se actualizó
  al contrato real de T-09 (snapshot exit 0; sin snapshot exit 3), como ya
  anticipaba F-19 de T-03.
- Límites/fallback en `evidence/t10-cost.md`; nombres propios
  `[NO VERIFICADO]`; tokens/coste estimados por longitud con
  `SparkAiQueryModel` y factura real `[NO VERIFICADO]`. Informe de seguridad
  sin `BLOQUEANTE`; verificación independiente en `verifier-T-10.md`. Coste
  0 € (sin red, sin clúster, sin SQL).

## T-11 — Protocolo y convergencia

- Cerrada documentalmente (2026-12-16): `verification-checklist.md` y
  `verifier-template.md` cerrados; `convergence.md` actualizado con la matriz
  de 14 RF y el historial T-03..T-11 (`convergence --check` rc 0); `AGENTS.md`
  actualizado tras revisión y aprobación de la persona con el protocolo de
  7 pasos y la política de push sin consentimiento previo (dudas a la persona y
  push tras su respuesta) y merge a `main`, tag y borrado de la rama solo con
  petición explícita; `verifier-T-11.md` APTA CON CAMBIOS (0 BLOQUEANTE,
  0 MAYOR, 1 MENOR documental e INFO corregidos en cierre); `tasks.md` marca
  T-11 `[x]`; commit de T-11 pendiente de ejecutar por el orquestador. Detalle
  en `evidence/t11-protocol.md`. Coste 0 €.

## T-12 — Comprobación real

- **Run de producción manual autorizado (2026-12-16), `run_id` 488862236403509**
  (job `916863262593632`, trigger `ONE_TIME` como desviación autorizada por la
  persona del run programado del 2026-12-20): 10/10 tareas SUCCESS, 21 min
  0,92 s (≤ 25 min); `AI_Description_Extraction` `degraded` fail-soft: 64 ok +
  9 error + 1 skipped + 31.493 en cola (reconciliación 31.567 = 64+9+1+31.493;
  ofertas 42.251 = 8.811+33.440), 317.700/38.329 tokens, coste 0,200318 €
  estimado (cap 0,25 €/run; factura real `[NO VERIFICADO]`), `version_id`
  `fc9f1338c5387b36` (prompt v6/schema v1/70B, determinista verificado contra
  `ops.ai_extraction_versions`), latencias p50/p95 7.470/15.124 ms,
  `sample_review_count=12`.
- Verificación Delta sin SQL (AzCopy+pyarrow): `ops.ai_extraction_runs` 1 fila
  sin duplicados y reconciliación ok; `silver.ai_description_extraction` 74
  filas (64 ok / 9 error / 1 skipped) con tokens y coste que suman la fila del
  run; `silver.ai_offer_extraction` 8.811 ofertas únicas (0 duplicados por
  fuente+job_id); `ops.ai_review` 180 filas / 12 ofertas (10–20), 175/180 con
  valor+evidencia+confianza (las 5 restantes son `contract.schedule` default
  `full_time` sin evidencia), `review_status=pending`, 0 PII en columnas de
  contenido (34 falsos positivos del regex de teléfono en hashes hex);
  `gold.v_ai_review_sample` existe (VIEW, `SELECT` de 17 columnas
  `FROM job_offers.ops.ai_review`, columnas idénticas a la tabla);
  `ops.run_metrics` del run con `checks.ai_extraction_status` (ok, degraded,
  warning, coste dentro de cap, reconciliación ok) y resto de checks ok.
- Exports: `gold/pbi_export` data_date 2026-12-16, mode full, 6 Parquet;
  `fact_offers` 38.886 x 50 columnas (`description_clean` + 19 `ai_*`; 62
  ofertas con `ai_model`/`ai_prompt_version=v6`, 61 con `ai_confidence`);
  `gold/web_export` data_date 2026-12-16, 5 ficheros (4 Parquet + `meta.json`),
  `fact_offers` 38.886 x 20 sin `description_clean`.
- `make_t09_snapshot.py` regeneró `evidence/t09-last-run.json` (12 ofertas /
  180 filas, idéntico en contenido a `ops.ai_review`); `cli.py metrics --last`
  exit 0 (run 488862236403509, `sample_review_count=12`, check `ok=true`,
  `warning=true`, sin PII); muestra en `evidence/t12-review-sample.md`.
- `cli.py eval` sobre el split `test` congelado (el lote de producción no tiene
  etiquetas): 60 muestras, 10/13 umbrales, 3 fallos (`evidence_valid_rate`,
  `hallucination_rate`, `languages_f1`), exit 1 esperado; no se inventan
  métricas de calidad sobre producción.
- **Refresh completo de Power BI (2026-12-17, confirmado por la persona):**
  ejecutado por la persona con el warehouse `53d8e3e91af6749c` `STOPPED`
  (`num_clusters=0`) y 0 consultas en el historial SQL
  (`{"has_next_page": false}`), sin SQL; 0 € adicionales. Evidencia =
  confirmación de la persona + API gratis de warehouse/historial; sin captura.
- **Verificación independiente y cierre documental (2026-12-17):**
  `verifier-T-12.md` **APTA CON CAMBIOS** (0 BLOQUEANTE, 0 MAYOR, 2 MENOR
  corregidos en este cierre — recuento de ficheros del export PBI en
  `t12-prod-run.txt` y actualización de `convergence.md` —; 1 INFO); 28 tests
  (`test_ai_metrics.py` 16 + `test_ai_docs.py` 12), `metrics --last` exit 0 (12
  ofertas / 180 filas), `eval` sobre `test` congelado exit 1 esperado (10/13
  umbrales, mismos 3 fallos aceptados), sin PII ni secretos en el diff. T-12 se
  marca `[x]` con los pendientes declarados.
- **Dashboard público (2026-12-17):** publicado desde `main` tras el merge
  `cc31eb1` con `workflow_dispatch` run `50001572731` (`Dashboard (GitHub
  Pages)`, `head_branch=main`, `completed/success`, 2026-12-17T07:32:10Z;
  también existió un run previo `49994080769` success en `main`); el intento
  desde la rama `spec/013-governed-ai-extraction` había sido rechazado por la
  protección del entorno `github-pages` (solo permite `main`) y se resolvió con
  el merge y el dispatch desde `main`. Verificación pública de
  `https://darkaleja69.github.io/talent-market-lens/data/meta.json`:
  `data_date=2026-12-16`, `export_version=1`, `mode=full`,
  `generated_at=2026-12-16T22:13:22Z`,
  `previous_generated_at=2026-12-13T22:15:47Z`, `size_bytes=5376468`; 4 Parquet
  (`dim_calendar` 31.520, `dim_skill_list` 2.415, `fact_offer_skills` 549.034,
  `fact_offers` 4.793.499) + `meta.json` (5 ficheros); tablas `fact_offers`
  38.886, `fact_offer_skills` 63.657, `dim_calendar` 2.987, `dim_skill_list`
  95; el sitio ya no muestra `data_date=2026-12-12`; el contenido coincide con
  el `meta.json` del export web del run `488862236403509`
  (`Build_for_Web-Dashboard`).
- **Pendientes (no declarados verdes):** run programado del 2026-12-20
  (ordinario); facturas reales `[NO VERIFICADO]`; límites de calidad absoluta,
  detección fiable de nombres propios `[NO VERIFICADO]` (revisión humana
  pendiente: `review_status=pending` en las 180 filas de `ops.ai_review`),
  tokens/coste estimados por longitud y medición de `prompt_v6`. El dashboard
  público ya no está pendiente. Warehouse `53d8e3e91af6749c` `STOPPED` antes y
  después. Coste: 0,200318 € estimados de tokens + ~0,31 € estimados de
  clúster ordinario de producción (facturas reales `[NO VERIFICADO]`), 0 € de
  desarrollo y 0 € adicionales de refresh. Detalle en
  `evidence/t12-prod-run.txt`.

## T-13 — Documentación

- **Entregables (2026-12-17, 0 €):** `docs/ai/governance.md` (contrato
  versionado y determinista, tablas y export PBI de 50 columnas, decisión de
  modelo/prompt con bake-off y desviación aprobada, coste y hard stop,
  evaluación con 13 umbrales provisionales, errores reales, operación y
  protocolo de 7 pasos, con enlaces a `evidence/` y `docs/RUNBOOK.md`);
  `docs/RUNBOOK.md` en inglés con §9 a 10 tareas, §9.5 a 50 columnas (6 Parquet
  + `meta.json`, sin puentes, `description_clean` conservada; web de 20
  columnas) y nueva §9.9 (contrato, fail-soft `degraded`, cap 0,25 €/run y
  1 €/mes, CLI, verificación sin SQL con AzCopy/`tables get`, revisión humana y
  enlaces); `docs/es/ROADMAP.md` (sección de iteraciones con la spec 013) y
  `docs/databricks-de/roadmap.md` (backlog y calendario: verificada en rama,
  pendiente de merge y de publicar el dashboard desde `main`, sin declarar
  publicado ni etiquetado); `docs/costs.md` con T-13 0 € y T-12 verificado.
- **`AGENTS.md`:** diff de 2 líneas presentado a la persona, aprobado
  explícitamente el 2026-12-17 y aplicado en la rama (50 columnas = 31 actuales
  + 19 `ai_*`, 6 Parquet + `meta.json`; línea de extracción IA con
  `AI_Description_Extraction`, `prompt_v6`/`schema_v1`/`llama-3.3-70b`,
  `MAX_TOKENS=5000`, cap 0,25 €/run y 1 €/mes, fail-soft `degraded`, CLI y
  `docs/ai/governance.md`); sin commit ni push. `tasks.md` y `convergence.md`
  actualizados en este cierre (T-13 `[x]`, RF-13 `Verde` e historial de
  verificación).
- **Comprobaciones:** `python databricks_notebooks/ai_extraction/cli.py docs
  --check` → exit 0 (6/6 documentos `ok`); `python -m pytest
  databricks_notebooks/tests/test_ai_docs.py -q` → 12 passed; `python
  databricks_notebooks/ai_extraction/cli.py convergence --check
  specs/013-Governed-AI-Extraction/convergence.md` → exit 0 (14/14 RF,
  `ok=true`; 7 `En curso`, 5 `Verde`, 2 `Desviación aprobada`, 0 `Pendiente`);
  40 enlaces relativos verificados; `git diff --check` → exit 0.
- **Verificación independiente y cierre documental (2026-12-17):**
  `verifier-T-13.md` **APTA CON CAMBIOS** (0 BLOQUEANTE, 0 MAYOR, 3 MENOR
  documentales corregidos en este cierre — menciones obsoletas de `AGENTS.md`
  en `docs/costs.md` y `evidence.md`, y estado `Pendiente` de RF-13 / T-13 `[ ]`
  —; 1 INFO); `docs --check` exit 0 (6/6), `test_ai_docs.py` 12 passed, 40
  enlaces relativos verificados, 0 secretos/PII; T-13 se marca `[x]` y RF-13
  pasa a `Verde` con la fila de historial de verificación en `convergence.md`.
- **Límites y cierre (2026-12-17):** el merge `cc31eb1`
  (`merge: spec 013 extraccion gobernada con IA (checkpoint)`) está en `main` y
  el dashboard se publicó el 2026-12-17 desde `main` (`workflow_dispatch` run
  `50001572731` success, `data_date=2026-12-16`, `fact_offers` 38.886); el
  rechazo histórico de la rama por la protección `github-pages` quedó resuelto
  con el merge y el dispatch desde `main`. Siguen `[NO VERIFICADO]` o
  pendientes: run programado 2026-12-20 (ordinario), facturas reales
  (tokens/clúster/refresh/OpenCode Go), calidad absoluta y detección fiable de
  nombres propios; `prompt_v6` sin medición nueva. Sin secretos/PII. **Coste:
  0 €.** Detalle en `evidence/t13-docs.md`.

## Coste acumulado

| Fase | Esperado | Consumido |
|---|---:|---:|
| T-01 | ≤ 0,05 € | ~0,01 € |
| T-02 | 3,0 € (aprobado 2026-12-14) | ≈2,82 € (etiquetas ≈1,72 € + bake-off 0,592934 € + v5/70b 0,296362 € + retry dev 0,008153 € + test 0,203084 €; `test` ejecutado 2026-12-15 `passed=false` con 3 fallos; T-02 cerrada por aceptación explícita/desviación aprobada 2026-12-15; umbrales sin cambios; 0 € de gasto nuevo) |
| T-03–T-05 | ≤ 0,10 € | 0,045570 € (T-04 smoke real; factura [NO VERIFICADO]) |
| T-06-T-08 | ~0,30 € | ~0,75 € estimados (T-08; factura real `[NO VERIFICADO]`) |
| T-09-T-11 | 0 € | 0 € |
| T-12 | run ordinario + tokens + refresh | 0,200318 € estimados de tokens + ~0,31 € estimados de clúster ordinario de producción (facturas `[NO VERIFICADO]`); 0 € de desarrollo; refresh Power BI confirmado por la persona 2026-12-17, 0 € adicionales |
| T-13 | 0 € | 0 € (solo documentación, sin red/clúster/SQL; diff de `AGENTS.md` presentado, aprobado por la persona el 2026-12-17 y aplicado en la rama) |
| **Total desarrollo** | **~3,4 €** | **~3,62 €** estimados (sin smokes históricos; ~3,64 € con ellos) |

Con el bake-off completo (0,592934 €), la pasada nueva `v5/70b` (0,296362 €),
el retry de la fila truncada `dev` (0,008153 €) y la pasada única `test`
(0,203084 €) medidos, T-02 acumula **≈2,82 €** dentro del techo ampliado de
3,0 € (aprobación explícita 2026-12-14; remanente ≈0,18 €) y el total de
desarrollo ≈2,83 €, aún por debajo del techo global de 5 €. Sumando los smokes
históricos ronda ≈2,85 €. La re-puntuación offline final de `dev`
(`rescore-frozen`) da `passed=true` (13/13 umbrales) pero la fila truncada no se
recuperó; la pasada única `test` se ejecutó el 2026-12-15 con el contrato
congelado y dio **`passed=false` con 3 fallos** (`evidence_valid_rate`,
`hallucination_rate`, `languages_f1`), 2 truncamientos y 10/13 umbrales
cumplidos. No se cambia nada con `test`; los umbrales provisionales quedaron
aprobados el 2026-12-15 (incluido `schema_valid_rate` ≥ 0,95), los absolutos
siguen `[NO VERIFICADO]` hasta T-12 y **T-02 se cerró el 2026-12-15 por
aceptación explícita de la persona como desviación aprobada** (10/13 umbrales en
`test`; 3 fallos documentados; umbrales sin cambios; 0 € de gasto nuevo).
Detalle en `evidence/t02-bakeoff-v5-frozen-dev.md` y `evidence/t02-test.md`.
