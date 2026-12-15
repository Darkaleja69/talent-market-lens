# Convergencia — extracción gobernada con IA sobre `description_clean`

> Matriz de convergencia de la spec 013. La rellena el **verificador
> independiente** (contexto fresco) al cerrar cada grupo; el orquestador no
> declara un RF en verde sin comando, evidencia y revisión del diff.
>
> Estados: `Pendiente`, `En curso`, `Verde`, `Desviación aprobada`, `Bloqueado`.
> Un `Bloqueado` o un hallazgo `BLOQUEANTE` impide el commit de la tarea y el
> merge. El comando
> `python databricks_notebooks/ai_extraction/cli.py convergence --check specs/013-Governed-AI-Extraction/convergence.md`
> debe salir 0 antes del cierre.

| RF | Criterio resumido | Comando / prueba | Evidencia | Estado | Notas |
|---|---|---|---|---|---|
| RF-1 | Contrato versionado y reproducible | `cli.py contract --check` | T-02/T-03; `t02-bakeoff.md`, `t03-contract.md` | En curso | T-03 tests; contrato congelado en T-02 (2026-12-15): `prompt_v5`/`schema_v1`/`llama-3.3-70b` (`MAX_TOKENS=4000`) |
| RF-2 | Evidencia, confianza, abstención y alias ES/EN | `cli.py validate ...` + tests | T-03; `t03-contract.md` | Verde | 89 tests; R-01 cerrado |
| RF-3 | Prompt injection y PII email/teléfono | `pytest test_ai_security.py` | T-03/T-10; `t03-security.md` | En curso | Nombres propios `[NO VERIFICADO]` |
| RF-4 | Caché por contenido, mapa e idempotencia | `pytest test_ai_idempotency.py` | T-04/T-05; `t05-idempotency.txt` | Pendiente | `version_id` determinista; reconciliación con cola |
| RF-5 | Degradación controlada | `pytest test_ai_runner.py` | T-04; `t04-runner.md` | Pendiente | |
| RF-6 | Gold set, bake-off y umbrales | `cli.py eval --thresholds ...` | T-02; `t02-bakeoff.md`, `t02-metrics.json`, `t02-bakeoff-rescore-v4.md`, `t02-prompt-v5.md`, `t02-bakeoff-v5.md`, `t02-bakeoff-v5-70b-metrics.json`, `t02-pilot-metrics.json`, `t02-silver-labels.md`, `t02-silver-manifest.jsonl`, `t02-spotcheck.md`, `t02-bakeoff-status.md`, `t02-thresholds.md`, `thresholds_v1.json` | En curso | 150/150 etiquetas silver (90 `dev`/60 `test`) validadas; spot-check humano cerrado (117/120 bloques OK, 2 correcciones de `seniority`, 1 confirmación de abstención de `contract`, 2,5 % marcado; `t02-spotcheck.md`); bake-off completo 2×2 ejecutado (90 `dev`, 360 llamadas, 343/360 `ok`, 17 errores: 15 HTTP 429 en 20B y 2 timeout en `v1`/70B, 0 fallbacks): ninguna combinación cumple los umbrales (mejor `v4/70b`, schema 97.8 % y evidencia 92.8 %); ajuste `ai_usage`/`prompt_v5` (`88a985a`, `verifier-T-02-adjust.md` APTA) y re-puntuación offline de `v4/70b` (evidencia 95.6 %, alucinación 4.4 %, 10 fallos); pasada nueva `v5/70b` (2026-12-14, aprobación explícita, `max_tokens=2400`): primera tanda concurrencia 4 (72 `ok` + 18 HTTP 429: 10 QPS + 8 tokens de salida/minuto) + reintento concurrencia 1 (18/18 `ok`) = **90/90 `ok`, 0 errores, 0 fallbacks**; re-puntuación offline 90/90: schema 94.44 % (85/90; 4 filas evidencia >120 + 1 JSON truncado), evidencia 98.06 %, alucinación 1.94 %, skills F1 47.96 %, must F1 42.84 %, seniority 63.33 %, years 84.78 %, education 82.22 %, contract 47.78 %, ai_usage 80.00 %, salary 88.89 %, languages F1 44.44 %, benefits F1 60.64 %, cobertura 94.44 %, abstención 0.00 %, p50/p95 10015/16474 ms; `passed=false` con 9 fallos (pasan evidencia, alucinación, years y cobertura); **decisión aprobada 2026-12-15:** umbrales provisionales recalibrados y contrato congelado `prompt_v5`/`schema_v1`/`llama-3.3-70b` (`MAX_TOKENS=4000`), reparación de evidencia >120; re-puntuación offline 90/90 con código y umbrales nuevos (`rescore-fixed`): schema 96.67 % (87/90; de las 4 filas originales con evidencia >120, 2 reparadas y 2 no reparables por no ser subcadenas normalizadas exactas + 1 JSON truncado a 2400 tokens), evidencia 98.05 %, alucinación 1.95 %, resto de umbrales cumplidos; **aprobación explícita 2026-12-15 de `schema_valid_rate` ≥ 0,95 (bajado de 0,99): con 0,95 se cumplen los 13 umbrales en `dev`**; `test` aún no ejecutado; umbrales provisionales, absolutos `[NO VERIFICADO]` hasta T-12 |
| RF-7 | Coste, hard stop run/mes y cola | `cli.py cost ...` + `docs/costs.md` | T-02/T-10; `t10-cost.md` | En curso | Coste implementado; falta prueba T-10. T-02: etiquetas 1,72 € (4 pasadas) + bake-off 0.592934 € (suma de `usage` de 343 llamadas `ok`) + pasada nueva `v5/70b` 0.296362 € (72 primeras `ok` 0.234493 € + 18 reintentos 0.061869 €; factura real `[NO VERIFICADO]`) = **≈2.61 €**, dentro del techo ampliado a **3,0 €** (aprobación explícita 2026-12-14 para la pasada nueva), remanente ≈0.39 €; sumando smokes históricos ronda ≈2.64 €; techo global de 5 € no superado; decisión aprobada 2026-12-15 (umbrales calibrados incluido `schema_valid_rate` ≥ 0,95, contrato `prompt_v5`/`llama-3.3-70b` congelado) y `test` aún no ejecutado |
| RF-8 | 19 escalares y puentes en gold sin regresión | `pytest test_ai_gold.py` + conteos | T-06; `t06-gold.md` | Pendiente | |
| RF-9 | Export 31→50, sin puentes, refresh real | `pytest test_pbi_export.py` + refresh | T-07/T-12; `t07-export.md` | Pendiente | Refresh o `[NO VERIFICADO]` |
| RF-10 | Auditoría, métricas y muestra determinista | `pytest test_ai_metrics.py` + `cli.py metrics --last` | T-09; `t09-metrics.txt` | Pendiente | |
| RF-11 | Job semanal sin bloquear ni expirar | `bundle validate` + run dev | T-08; `t08-dev-run.txt` | Pendiente | Job aparte solo con aprobación |
| RF-12 | Protocolo, convergencia y merge humano | `cli.py convergence --check ...` | T-11; `verifier-T-XX.md` | Pendiente | |
| RF-13 | Documentación y `AGENTS.md` | `pytest test_ai_docs.py` | T-13; `t13-docs.md` | Pendiente | 50 columnas, 6 Parquet |
| RF-14 | Comprobación real | Run programado + refresh Power BI + dashboard | T-12; `t12-prod-run.txt` | Pendiente | Warehouse `STOPPED` |

## Historial de verificaciones

| Fecha | Alcance | Verificador | Hallazgos | Resultado | Evidencia |
|---|---|---|---|---|---|
| 2026-12-13 | Spec/plan/tareas v1 | `verifier` contexto fresco | 6 BLOQUEANTE, 11 MAYOR, 7 MENOR | **NO APTA** | `verifier-spec-01.md` |
| 2026-12-13 | Spec/plan/tareas v2 | `verifier` contexto fresco | 0 BLOQUEANTE, 8 MAYOR, 10 MENOR | **APTA CON CAMBIOS** | `verifier-spec-02.md` |
| 2026-12-13 | Correcciones de la ronda 2 | Orquestador | 8 MAYOR y 6 MENOR cerrados | **APTA** | spec/plan/tasks v3 |
| 2026-12-13 | T-03 diff v1 | `verifier` contexto fresco | 1 BLOQUEANTE (PII en `currency`), 7 MAYOR, 11 MENOR | **NO APTA** | `t03-contract.md`, `t03-security.md` |
| 2026-12-13 | T-03 diff v2 | `verifier` contexto fresco | 0 BLOQUEANTE, 5 MENOR/INFO | **APTA CON CAMBIOS** | R-01/R-02/R-04 cerrados |
| 2026-12-13 | T-03 cierre residual | `implementer` + comprobación | 89 tests; `contract --check` 0 | **APTA** | `verifier-T-03.md` |
| 2026-12-13 | T-02 piloto v1 | `verifier` contexto fresco | 1 BLOQUEANTE (PII en evidencia reparada), 2 MAYOR | **NO APTA** | `t02-pilot.md` |
| 2026-12-13 | T-02 piloto v2 | `verifier` contexto fresco | 0 BLOQUEANTE, 2 MENOR (conteos/reproducibilidad) | **APTA CON CAMBIOS** | `t02-pilot-metrics.json` |
| 2026-12-13 | T-02 residuales documentales | Implementer + docs | 113 tests entonces; 132 con T-02a; R-01/R-02 cerrados | **APTA (piloto)** | `t02-pilot.md` |
| 2026-12-13 | T-02a silver + smoke | `verifier` contexto fresco | 0 BLOQUEANTE, 4 MAYOR (docs/`version_id`), 14 MENOR/INFO | **APTA CON CAMBIOS** | `verifier-T-02a.md` |
| 2026-12-14 | T-02 etiquetado silver final | Implementer + docs | 150/150 `ok`; incidencia de reanudación corregida (`f7b8df7`) y recuperada; coste 1,72 € | **En curso** (spot-check y bake-off pendientes) | `t02-silver-labels.md` |
| 2026-12-14 | T-02 spot-check humano | Revisión humana + implementer | 3 bloques `Revisar` de 120 (2,5 %): 2 correcciones de `seniority`, 1 confirmación de abstención de `contract`; 150/150 revalidadas `ok` sin PII | **En curso** (bake-off pendiente) | `t02-spotcheck.md` |
| 2026-12-14 | T-02 bake-off completo 2×2 | Implementer + ejecución real | 343/360 `ok`, 17 errores (15 HTTP 429 en 20B, 2 timeout en `v1`/70B), 0 fallbacks; ninguna combinación cumple umbrales | **En curso** (sin ganador; `test` no ejecutado; pendiente de decisión humana) | `t02-bakeoff.md`, `t02-metrics.json` |
| 2026-12-14 | T-02 ajuste `ai_usage`/`prompt_v5` | Implementer + `verifier` contexto fresco | 0 BLOQUEANTE; 2 MENOR cerrados; `v4/70b` re-puntuado 90/90 (evidencia 95.6 %, alucinación 4.4 %, 10 fallos) | **APTA** | `verifier-T-02-adjust.md`, `t02-bakeoff-rescore-v4.md` |
| 2026-12-14 | T-02 pasada nueva `v5/70b` | Implementer + ejecución real | 90/90 `ok` (72 + 18 reintentos), 0 errores, 0 fallbacks; `passed=false` con 9 fallos; pasan evidencia, alucinación, years y cobertura; coste 0.296362 € | **En curso** (sin ganador; `test` no ejecutado; pendiente de decisión humana) | `t02-bakeoff-v5.md`, `t02-bakeoff-v5-70b-metrics.json` |
| 2026-12-15 | T-02 umbrales, reparación >120 y congelación | Implementer (aprobación explícita de la persona) | Umbrales provisionales recalibrados y aprobados; `prompt_v5`/`schema_v1`/`llama-3.3-70b` (`MAX_TOKENS=4000`) congelados; evidencia >120 reparada para subcadena exacta; `v5/70b` rescore-fixed schema 96.67 % (87/90), 1 fallo (schema), `test` no ejecutado | **En curso** (`test` pendiente; absolutos `[NO VERIFICADO]` hasta T-12) | `t02-thresholds.md`, `test_ai_validation.py`, `test_ai_contract.py` |
| 2026-12-15 | T-02 aprobación de `schema_valid_rate` 0,95 | Implementer (aprobación explícita de la persona) | `thresholds_v1.json` con `schema_valid_rate` 0,95 (bajado de 0,99); con `rescore-fixed` `v5/70b` en `dev` (schema 96.67 % = 87/90) se cumplen los 13 umbrales; 2 de las 4 filas originales con evidencia >120 no reparables y 1 JSON truncado a 2400 tokens; `test` no ejecutado | **En curso** (`test` pendiente; absolutos `[NO VERIFICADO]` hasta T-12) | `thresholds_v1.json`, `t02-thresholds.md` |
