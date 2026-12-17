# Verificación independiente — T-13 (Documentación, aprendizaje y roadmap, RF-13)

- **Fecha:** 2026-12-17
- **Rama:** `spec/013-governed-ai-extraction`
- **HEAD verificado:** `9aa4ec6` (`docs(ai): T-12 comprobacion real en produccion`)
- **Verificador:** `verifier` en contexto fresco (sin red, sin SQL, sin modificar código)
- **Alcance revisado:** cambios sin commitear de `AGENTS.md`, `docs/ai/governance.md` (nuevo), `docs/RUNBOOK.md`, `docs/costs.md`, `docs/databricks-de/roadmap.md`, `docs/es/ROADMAP.md`, `specs/013-Governed-AI-Extraction/evidence.md` y `specs/013-Governed-AI-Extraction/evidence/t13-docs.md`, contrastados con `specs/013-Governed-AI-Extraction/spec.md` (RF-13 y criterios de finalización), `plan.md`, `tasks.md` (T-13) y `convergence.md`.
- **Coste de esta verificación:** 0 € (solo lectura y comandos locales).

## Veredicto

**APTA CON CAMBIOS** — **0 BLOQUEANTE, 0 MAYOR, 3 MENOR** (todos documentales, para corregir en el cierre de la tarea/spec; ninguno impide el commit de T-13). No hay cambios de código, dependencias ni esquemas; solo documentación y evidencia. `AGENTS.md` está editado en el worktree y su diff coincide con la aprobación explícita de la persona registrada en `evidence/t13-docs.md`; quedan menciones obsoletas de "`AGENTS.md` propuesto sin editar" en `docs/costs.md` y `evidence.md` que deben alinearse antes de cerrar.

## Criterio por criterio

| # | Criterio de la tarea | Resultado | Evidencia |
|---|---|---|---|
| 1 | `docs/ai/governance.md` explica contrato versionado, decisión de modelo, coste, medición, actuación si falla y protocolo de agentes | **CUMPLE** | `docs/ai/governance.md:19-67` contrato (`prompt_v6` derivado de `prompt_v5`, `schema_v1`, `llama-3.3-70b`, `MAX_TOKENS=5000`, `version_id` `sha256(...)[:16]`, tablas ops/silver/gold, 19 `ai_*`, 4 puentes, vista `v_fact_offer_skills_all`, export PBI 50 columnas / 6 Parquet + `meta.json` / web 20); `:75-107` decisión (bake-off 2×2 343/360 `ok`, `v5/70b` 90/90, congelación v5, `test` con `passed=false`, 10/13 umbrales y 3 fallos aceptados como desviación aprobada, T-02b v6/5000); `:116-153` coste (≤5 € global, ~3,62 € estimado, T-02 ≈2,82 €, T-04 0,045570 €, T-08 ~0,75 €, ≤1 €/mes, cap 0,25 €/run, run `488862236403509` 317.700/38.329 tokens / 0,200318 € estimados, facturas `[NO VERIFICADO]`, fallback OpenCode Go con aprobación y Azure OpenAI no aprobado); `:161-206` evaluación (gold 150 = 120 LinkedIn + 30 Multi-site, 90 dev / 60 test, silver DeepSeek V4 Pro `model:deepseek-v4-pro`, spot-check 117/120 bloques OK y 3 `Revisar` = 2,5 %, tabla de 13 umbrales igual a `thresholds_v1.json`, resultados dev 13/13 y test 10/13, `eval` requiere gold y no se inventan métricas de producción); `:215-243` errores reales (`ai_query` STRUCT, cap superado por reintentos, truncamientos `finish_reason=length`, evidencia >120, 8.731 vacías `skipped`, run degradado 64 ok/9 error/1 skipped/31.493 cola, 0 PII en contenido); `:250-288` operación/observabilidad/CLI/fail-soft `degraded`/cola `queued`/reintento/corregir en la misma spec/no maquillar y protocolo de 7 pasos; `:290-303` límites declarados `[NO VERIFICADO]`. |
| 2 | `docs/RUNBOOK.md` refleja 10 tareas con `AI_Description_Extraction`, export PBI 50 columnas, 6 Parquet + `meta.json`, sin puentes, `description_clean` conservada y web sin ella; §9.9 de extracción IA y referencias históricas sin reescribir | **CUMPLE** | `docs/RUNBOOK.md:192-195` job de 10 tareas con `AI_Description_Extraction`; `:267-274` §9.5 `Build_Report_Export` 50 columnas (31 existentes incluida `description_clean` + 19 `ai_*`), 6 Parquet + `meta.json`, sin puentes, web 20 columnas sin `description_clean`; `:351-352`, `:425`, `:522` y `:1080` aclaran referencias fechadas (9 tareas en 2026-11-03/04/09; 10 desde spec 013) sin reescribir hechos históricos; `:525-628` §9.9 en inglés con contrato, tablas, fail-soft, cap 0,25 €/run y 1 €/mes, CLI, verificación sin SQL (AzCopy/`tables get`/historial SQL sin consultas), revisión humana (`ops.ai_review`, `gold.v_ai_review_sample`, `ai_review.ipynb`) y enlaces a `ai/governance.md` y a la spec. Contraste con código: `resources/elt.job.yml:127-147` `AI_Description_Extraction` tras las 4 silver, timeout 600 s, params `4`/`0.25` (`:14-17`), y `:149-165` `Gold_Complete_Catalog` con dependencia y `run_if: ALL_DONE`. |
| 3 | Roadmaps reflejan la spec 013 sin declarar dashboard publicado ni merge/tag hechos | **CUMPLE** | `docs/es/ROADMAP.md:28-40` describe spec 013 "verificada en la rama ... pendiente de merge a `main` y de publicar el dashboard desde `main`" y enlaza a `docs/ai/governance.md` y a la spec; `docs/databricks-de/roadmap.md:61-74` backlog con el mismo estado y enlaces, y `:87` fila de calendario "verificada en la rama ... pendiente de merge a `main`, de publicar el dashboard desde `main` y del run programado del 2026-12-20". No afirman dashboard publicado, merge ni tag. |
| 4 | `docs/costs.md` con T-13 0 € y T-12 registrado, sin contradicciones | **CUMPLE con MENOR M-1** | `docs/costs.md:543-550` registra T-13 (2026-12-17) 0 €, solo documentación, sin red/clúster/SQL, facturas reales `[NO VERIFICADO]`; `:524-542` mantiene T-12 verificado (0,200318 € estimados de tokens + ~0,31 € estimados de clúster, refresh confirmado, dashboard post-merge pendiente). **M-1:** `docs/costs.md:547-548` conserva "`AGENTS.md` queda propuesto a la persona (sin editar) hasta su aprobación", obsoleto tras aplicarse el diff aprobado. |
| 5 | `AGENTS.md` con 50 columnas, 6 Parquet y política vigente, coherente con la aprobación y sin secretos/PII | **CUMPLE con MENOR M-2** | `AGENTS.md:18` ("6 Parquet + `meta.json`; `fact_offers` con **50 columnas**: 31 actuales, incluida `description_clean`, + 19 `ai_*`; sin tablas puente"); `AGENTS.md:19` línea de extracción IA (tarea, contrato v6/5000, 19 escalares + 4 puentes + vista, export 50, cap 0,25 €/run y ≤1 €/mes, cola `queued`, fail-soft `degraded`, CLI y enlace a `docs/ai/governance.md` y spec); `AGENTS.md:61-63`, `:80`, `:87`, `:96` política vigente (push sin consentimiento previo con dudas a la persona; merge/tag/borrado de rama solo con petición explícita). El diff de `AGENTS.md` coincide con el registrado como aprobado y aplicado en `evidence/t13-docs.md:21-42`. **M-2:** `specs/013-Governed-AI-Extraction/evidence.md:53`, `:527-533` y `:558` siguen diciendo "`AGENTS.md` propuesto sin editar / no editado ... pendiente de aprobación", en contradicción con `evidence/t13-docs.md:21-42` y con el diff real. |
| 6 | Sin secretos ni PII en el diff y docs nuevos; enlaces correctos | **CUMPLE** | Escaneo case-insensitive de `sig=`, `se=`, `sp=r`, `sv=`, `sr=c`, `SharedAccessSignature`, `AccountKey=`, `ghp_`, `github_pat_`, `Bearer ...`, `sk-...`, emails y patrones de teléfono en los 8 ficheros del alcance y en las líneas añadidas del diff: 0 coincidencias. 40 enlaces relativos comprobados en esos ficheros: 0 inexistentes (todos los `evidence/...`, `docs/ai/governance.md`, `RUNBOOK.md` y spec resuelven). |
| 7 | Comandos de comprobación locales | **CUMPLE** | Ver tabla siguiente; todos ejecutados por el verificador. |

### Comprobaciones ejecutadas (evidencia)

| Comando | Salida relevante | Resultado |
|---|---|---|
| `python -m pytest databricks_notebooks/tests/test_ai_docs.py -q` | `12 passed in 0.68s` | exit 0 |
| `python databricks_notebooks/ai_extraction/cli.py docs --check` | `ok: true`; 6/6 documentos `status: ok` (`docs/ai/governance.md`, `docs/databricks-de/roadmap.md`, `docs/es/ROADMAP.md`, `docs/costs.md`, `docs/RUNBOOK.md`, `AGENTS.md`); "Documentación de RF-13 presente." | exit 0 |
| `python databricks_notebooks/ai_extraction/cli.py convergence --check specs/013-Governed-AI-Extraction/convergence.md` | `rows: 14`, `missing: []`, `invalid: []`, `ok: true`; estados `En curso: 7`, `Verde: 4`, `Desviación aprobada: 2`, `Pendiente: 1` (RF-13) | exit 0 |
| `git diff --check` | sin errores de espacios/conflictos | exit 0 |
| `git status --short` / `git ls-files --others --exclude-standard` | Modificados solo los 6 ficheros del alcance más `docs/ai/governance.md` y `evidence/t13-docs.md` nuevos; `tasks.md` y `convergence.md` sin tocar; sin ficheros extra | OK |
| Contraste de comandos documentados con `cli.py <cmd> --help` | `eval` acepta `--gold/--predictions/--split/--thresholds/--report`; `cost` acepta `--pending/--input-tokens/--output-tokens/--model/--cap-run-eur/--cap-month-eur/--month-to-date-eur`; `validate` acepta `--input/--report`; `contract --check` existe | OK |
| Contraste factual con código (solo lectura) | `contract.py:16-21` `PROMPT_VERSION="v6"`, `SCHEMA_VERSION="v1"`, `MODEL="llama-3.3-70b"`, `MAX_TOKENS=5000`; `runner.py:226-237` `version_id = sha256(prompt_version|schema_version|model|prompt_hash|schema_hash)[:16]`; `thresholds_v1.json` coincide con la tabla de `docs/ai/governance.md:176-192`; `Prepare_PBI_Export.py:7,228` 50 columnas; `resources/elt.job.yml:14-17,127-165` params, tarea IA y `ALL_DONE` | OK |

## Hallazgos del diff

- `MENOR — docs/costs.md:547` — La entrada de T-13 afirma "`AGENTS.md` queda propuesto a la persona (sin editar) hasta su aprobación", pero `AGENTS.md` ya está editado tras la aprobación explícita del 2026-12-17 (`evidence/t13-docs.md:21-42`). Corregir el texto en el cierre (no bloquea el commit de T-13).
- `MENOR — specs/013-Governed-AI-Extraction/evidence.md:53,527-533,558` — La fila, la sección y la tabla de coste de T-13 dicen "`AGENTS.md` propuesto sin editar / no editado ... pendiente de aprobación", en contradicción con el diff real de `AGENTS.md` y con `evidence/t13-docs.md:21-42`. Alinear en el cierre.
- `MENOR — specs/013-Governed-AI-Extraction/convergence.md:33` y `specs/013-Governed-AI-Extraction/tasks.md:640` — RF-13 sigue `Pendiente` (con nota "el inventario documental reporta faltantes", ya desactualizada porque `docs --check` da 6/6 `ok`) y T-13 sigue `[ ]`. Es el estado esperado antes de este informe; actualizar matriz/estado y marcar T-13 en el cierre.
- `INFO — docs/RUNBOOK.md:351-352,425,522,1080` — Las referencias históricas a "9 tareas" se aclaran con "10 tasks since spec 013" sin reescribir los hechos fechados; el historial de 2026-11-09 (`:1080`) permanece intacto y correcto.

## Cambios de los que debo enterarme

- `AGENTS.md` está **modificado en el worktree** (diff de 2 líneas aprobadas el 2026-12-17 según `evidence/t13-docs.md`), aunque `docs/costs.md` y `evidence.md` aún lo describan como "propuesto sin editar". No hay commit ni push asociados a T-13.
- `docs/RUNBOOK.md` añade la sección §9.9 y actualiza §9 y §9.5; solo cambian recuentos documentales (9→10 tareas en el job actual, 31→50 columnas en `fact_offers` del export PBI) y se preservan las fechas históricas.
- Los valores de contrato, umbrales, 19 escalares, 4 puentes, vista, coste y run de producción coinciden con la evidencia y el código consultados; no se introducen dependencias, esquemas, contratos de datos ni cambios de lógica.
- El contrato activo `prompt_v6` sigue sin medición nueva en el gold set (declarado `[NO VERIFICADO]`); los umbrales provisionales no cambian.

## Fallos y riesgos

- **Hechos verificados:** todos los comandos locales anteriores salen 0; los enlaces resuelven; no hay secretos/PII; las cifras de la nota de gobierno coinciden con la evidencia y con el código; los roadmaps no declaran publicado el dashboard ni merge/tag realizados.
- **Riesgo residual (documental, MENOR):** las menciones obsoletas sobre `AGENTS.md` en `docs/costs.md` y `evidence.md` pueden confundir sobre si el diff aprobado se aplicó; corregir antes de cerrar la spec. Riesgo nulo de bloqueo para T-13.
- **Suposiciones:** ninguna que afecte al veredicto; los datos externos (facturas reales, dashboard público, run programado 2026-12-20, calidad absoluta y nombres propios) están correctamente marcados `[NO VERIFICADO]` y no se han asumido.

## Qué no se pudo comprobar `[NO VERIFICADO]`

- Dashboard público pendiente de merge a `main` y `workflow_dispatch` desde `main`; el sitio sigue en `data_date=2026-12-12`.
- Run programado ordinario de producción del 2026-12-20.
- Facturas reales de tokens, clúster, refresh de Power BI y OpenCode Go.
- Calidad absoluta de la extracción, umbrales absolutos y detección fiable de nombres propios (etiquetas silver no son verdad humana; spot-check de 12 hecho).
- Medición de `prompt_v6` en el gold set (activo sin pasada nueva ni re-etiquetado).
- No se usó red ni SQL ni se re-ejecutaron comprobaciones externas de T-12; se verificó la coherencia documental con la evidencia registrada (`t12-prod-run.txt`, `evidence.md`, `verifier-T-12.md`).