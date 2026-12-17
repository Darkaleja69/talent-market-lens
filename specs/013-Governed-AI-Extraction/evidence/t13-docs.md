# T-13 — Documentación, aprendizaje y roadmap (RF-13)

- **Fecha:** 2026-12-17.
- **Rama:** `spec/013-governed-ai-extraction`.
- **HEAD:** `9aa4ec6` (`docs(ai): T-12 comprobacion real en produccion`); esta
  tarea no hace commit ni push.
- **Coste:** **0 €** (solo documentación local; sin red, sin clúster, sin SQL).
- **Sin secretos ni PII:** sin SAS, tokens, PAT, claves, emails ni teléfonos.

## Entregables

| Archivo | Contenido |
|---|---|
| `docs/ai/governance.md` (nuevo) | Nota de gobierno de la extracción con IA sobre `description_clean`: contrato versionado (`prompt_v6` derivado de `prompt_v5` histórico, `schema_v1`, `llama-3.3-70b`, `MAX_TOKENS=5000`, `version_id` determinista `sha256(prompt_version, schema_version, model, prompt_hash, schema_hash)[:16]`, tablas `ops`/`silver`/`gold`), export PBI 50 columnas (31 actuales + 19 `ai_*`, 6 Parquet + `meta.json`, sin puentes, `description_clean` conservada; web de 20 columnas); decisión de modelo y prompt (bake-off 2×2, congelación `v5`/`schema_v1`/`70b`/4000 el 2026-12-15, pasada única `test` con `passed=false` y 3 fallos aceptados como desviación aprobada, T-02b con `prompt_v6` + `MAX_TOKENS=5000` y `contract.schedule="unknown"` por el modelo con `full_time` por normalización); coste (≤5 € desarrollo, ~3,62 € consumido con desglose de T-02 ≈2,82 €, T-04 0,045570 €, T-08 ~0,75 €; producción ≤1 €/mes, cap 0,25 €/run, `month_to_date`, run `488862236403509` con 317.700/38.329 tokens y 0,200318 € estimados, clúster ~0,31 € estimado, facturas `[NO VERIFICADO]`; dedup, cola y reconciliación; fallback OpenCode Go solo con aprobación, Azure OpenAI no aprobado); evaluación (gold set 150: 120 LinkedIn + 30 Multi-site, 90 `dev`/60 `test`, silver de DeepSeek V4 Pro con `labeler="model:deepseek-v4-pro"`, `draft=true`, spot-check 12 `dev` con 117/120 bloques OK y 3 `Revisar` = 2,5 %, tabla de 13 umbrales provisionales, resultados dev/test, comandos `eval`/`validate`/`contract --check`, `eval` requiere gold y no se inventan métricas de producción); errores reales (`ai_query` STRUCT, cap superado por reintentos y corrección T-10, truncamientos `finish_reason=length`, reparación de evidencia >120, 8.731 descripciones vacías `skipped`, run `degraded` con 9 errores de 73 intentos = 12,33 %, cola 31.493, muestra 180 filas/12 ofertas, 0 PII en contenido, falsos positivos de teléfono en hashes SHA-256, 5 filas sin evidencia por `contract.schedule=full_time`); operación/observabilidad/protocolo (tarea `AI_Description_Extraction` tras las 4 silvers con timeout 600 s, `Gold_Complete_Catalog` con `run_if: ALL_DONE`, 10 tareas, params `ai_max_workers=4` y `ai_cap_run_eur=0.25`, `ops.ai_extraction_runs`, check `ai_extraction_status`, `ai_review.ipynb`, CLI y protocolo de 7 pasos/push/merge); límites y enlaces a `evidence/` y `docs/RUNBOOK.md` §9.9. |
| `docs/RUNBOOK.md` | Inglés; §9 actualizado a **10 tareas** con `AI_Description_Extraction`; §9.5 `Build_Report_Export` con **50 columnas** (31 actuales + 19 `ai_*`), 6 Parquet + `meta.json`, sin puentes, `description_clean` conservada y web de 20 columnas sin tocar; §9.8 con referencias históricas aclaradas (9 tareas en 2026-11-03/04, 10 desde la spec 013); nueva **§9.9 AI extraction (spec 013)** con contrato, tablas, fail-soft `degraded`, cap 0,25 €/run y 1 €/mes, CLI, verificación sin SQL con AzCopy/`tables get`, revisión humana y enlaces a `ai/governance.md` y `specs/013-Governed-AI-Extraction/`. |
| `docs/es/ROADMAP.md` | Sección `## Iteraciones` con la spec 013: resultado único, contrato versionado, bake-off/gold set/umbrales provisionales con desviación aprobada, coste ≤1 €/mes, fail-soft y revisión humana; enlaces a `docs/ai/governance.md` y `specs/013-Governed-AI-Extraction/`. |
| `docs/databricks-de/roadmap.md` | Entrada en el backlog de prácticas y fila en el calendario de la spec 013: contrato versionado, bake-off con split `dev`/`test`, umbrales provisionales y desviación aprobada, presupuesto/hard stop, observabilidad y revisión humana; descrita como **verificada en rama, pendiente de merge a `main` y de publicar el dashboard desde `main`** (sin afirmar dashboard publicado ni spec fusionada/etiquetada); sin reescribir historia de otras specs. |
| `docs/costs.md` | Entrada **T-13 (2026-12-17): 0 €** (solo documentación, sin red/clúster/SQL; diff de `AGENTS.md` presentado, aprobado por la persona el 2026-12-17 y aplicado en la rama); se verificó la entrada de T-12 (sin cambios) y se mantienen los `[NO VERIFICADO]` de facturas reales. |
| `specs/013-Governed-AI-Extraction/evidence.md` | Fila de registro de T-13, sección `## T-13 — Documentación` y tabla de coste acumulado con T-13 0 €; sin tocar filas históricas. |
| `specs/013-Governed-AI-Extraction/evidence/t13-docs.md` | Este informe. |
| `AGENTS.md` | **Editado el 2026-12-17** tras la aprobación explícita de la persona: diff aplicado tal cual (línea del informe Power BI con `fact_offers` de **50 columnas** y nueva línea de extracción IA de la spec 013; ver abajo). Sin commit ni push. |
| `tasks.md`, `convergence.md` | Actualizados en el cierre documental tras la verificación independiente: T-13 `[x]`, RF-13 `Verde` e historial de verificación. |

## `AGENTS.md`: diff presentado, aprobado y aplicado (2026-12-17)

La persona **aprobó explícitamente el 2026-12-17** el diff propuesto de
`AGENTS.md` para T-13; se aplicó tal cual en el worktree de la rama
`spec/013-governed-ai-extraction` (sin commit ni push). El diff consta de:

- En la línea del informe Power BI: `fact_offers` con **50 columnas
  (31 actuales, incluida `description_clean`, + 19 `ai_*`)** y sin tablas puente.
- Nueva línea de extracción IA (spec 013): `AI_Description_Extraction` tras las
  4 silver (timeout 600 s; `Gold_Complete_Catalog` con `run_if: ALL_DONE`;
  `ai_max_workers=4`, `ai_cap_run_eur=0.25`), contrato
  `prompt_v6`/`schema_v1`/`llama-3.3-70b` con `MAX_TOKENS=5000` y `version_id`
  determinista; 19 escalares `ai_*` + 4 puentes + vista `v_fact_offer_skills_all`
  en gold; export PBI con 50 columnas; cap 0,25 €/run y ≤ 1 €/mes, cola
  `queued`, fail-soft `degraded`; CLI
  `python databricks_notebooks/ai_extraction/cli.py` (`contract --check`,
  `validate`, `eval`, `cost`, `metrics --last`, `convergence --check`,
  `docs --check`); guía `docs/ai/governance.md` y spec
  `specs/013-Governed-AI-Extraction/`.

## Comprobaciones locales ejecutadas

| Comando | Resultado |
|---|---|
| `python databricks_notebooks/ai_extraction/cli.py docs --check` | **exit 0**; `ok=true`; 6/6 documentos `ok` (`docs/ai/governance.md`, `docs/databricks-de/roadmap.md`, `docs/es/ROADMAP.md`, `docs/costs.md`, `docs/RUNBOOK.md`, `AGENTS.md`). |
| `python -m pytest databricks_notebooks/tests/test_ai_docs.py -q` | **12 passed** (exit 0). |
| `python databricks_notebooks/ai_extraction/cli.py convergence --check specs/013-Governed-AI-Extraction/convergence.md` | **exit 0** (cierre); `ok=true`, 14/14 RF con comando y evidencia, sin `missing` ni `invalid`; estados: 7 `En curso`, 5 `Verde`, 2 `Desviación aprobada`, 0 `Pendiente`. |
| `git diff --check` | **exit 0** (sin errores de espacios/conflictos). |

## Límites y pendientes `[NO VERIFICADO]`

- **Dashboard público:** pendiente de merge a `main` y de `workflow_dispatch`
  desde `main` (la protección del entorno `github-pages` rechazó la rama); el
  sitio sigue en `data_date=2026-12-12` y no se declara publicado.
- **Run programado del 2026-12-20:** pendiente (ordinario de producción).
- **Facturas reales** de tokens, clúster, refresh de Power BI y OpenCode Go:
  `[NO VERIFICADO]` (solo estimaciones medidas en `usage`/longitud).
- **Calidad absoluta y detección fiable de nombres propios:** `[NO VERIFICADO]`
  (etiquetas silver no son verdad humana; spot-check de 12 hecho).
- **`prompt_v6`:** activo; sin medición nueva en el gold set ni re-etiquetado.
- **`AGENTS.md`:** diff aprobado por la persona el 2026-12-17 y aplicado en la
  rama (sin commit ni push).
- **`tasks.md` y `convergence.md`:** actualizados en el cierre documental;
  T-13 `[x]` y RF-13 en `Verde` con la fila de historial de verificación
  `verifier-T-13.md`.

## Coste

**0 €** (documentación local; sin red, sin clúster, sin SQL warehouse). Las
facturas reales de los gastos históricos de la spec siguen `[NO VERIFICADO]`.
