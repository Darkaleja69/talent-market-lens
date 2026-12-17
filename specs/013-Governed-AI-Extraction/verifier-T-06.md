# Verificación independiente — T-06 (19 escalares y puentes en gold)

**Fecha:** 2026-12-16
**Rama:** `spec/013-governed-ai-extraction` (worktree `talent-market-lens-013`)
**Alcance:** `git diff HEAD` + nuevos `databricks_notebooks/ai_extraction/gold.py`, `databricks_notebooks/tests/test_ai_gold.py`, `specs/013-Governed-AI-Extraction/evidence/t06-gold.md`.
**Spec:** `specs/013-Governed-AI-Extraction/spec.md` (RF-8), `plan.md` (§9), `tasks.md` (T-06), `docs/constitution.md`.

## Veredicto: NO APTA

Hay **2 BLOQUEANTE**: (1) una regresión en un test existente rompe el gate de suite completa de T-06 y (2) la regla de selección no garantiza la «última `ok`» cuando las versiones tienen confianza distinta (y el `version_id` del mapa solo desempata al final). El resto de criterios se cumple y no hay secretos ni PII en el diff.

## Criterios

| # | Criterio | Resultado | Evidencia |
|---|---|---|---|
| 1 | 19 escalares `ai_*` nulables en `gold.fact_offers` (29→48), DDL/tipos, sin duplicar ofertas, oferta sin IA con `NULL` y sigue en `fact_offers` | **CUMPLE** | `gold.py:29-85` (19 columnas, tipos, `AI_SCALAR_DDL`); `Prepare_Gold.py:125-161` (`FACT_OFFERS_COLUMNS` 29+19=48), `311-344` (rellena 19 con `NULL` tipado), `371-416`, `419-425`; `gold_build.ipynb:164-177`; tests puros `test_ai_gold.py:91-109,157-245` y Spark `514-558` (lógica revisada; Spark no relanzado por coste, según informe del implementador ya en verde). `attach_scalars` (`gold.py:933-938`) hace left join sobre clave única `(source_scraper, job_id)` y `_selection_frame` particiona por esa clave (`gold.py:707-721`), luego no multiplica filas; la oferta sin extracción conserva fila con 19 `NULL`. |
| 2 | 4 puentes con columnas del plan y vista `v_fact_offer_skills_all` (regex + llm, `source`, `MustHave` nulo regex); cobertura del esquema | **CUMPLE** | Columnas exactas al plan §9.2: `gold.py:87-149`; SQL de vista `gold.py:151-167` y `448-451` (`'regex' AS source`, `CAST(NULL AS BOOLEAN) AS MustHave`, `'llm' AS source`); `create_skills_all_view` `gold.py:955-963`; `CONTRACT_COVERAGE` `gold.py:171-189` cubre los 10 `CONTRACT_FIELDS` (test `test_ai_gold.py:144-149`). Vista Spark solo probada con temp view (`test_ai_gold.py:561-581`); creación real en Delta queda `[NO VERIFICADO]`. |
| 3 | Selección: fuente ganadora preferida; fallback cualquier `ok` por confianza y luego más reciente; última `ok` para hash/version; solo `status=ok`; `version_id` sin fila no rompe; confianza mínima y `full_time` por defecto no cuenta; `ai_prompt_version`/`ai_model` desde versions; `ai_extracted_at` desde extracción | **NO CUMPLE (parcial)** | Pasan: fuente ganadora y fallback (`gold.py:707-716`, `334-344`; test `test_ai_gold.py:277-317`), filtro `status=ok` (`gold.py:303,655`), `version_id` sin fila (`gold.py:722-729`, `345-358`; test `320-330`), confianza mínima (`normalize.py:701-742`, `gold.py:581-638`; tests `157-218`), metadatos de versión (`gold.py:345-358,788-790`), `ai_extracted_at` (`gold.py:790`). **Falla** «última `ok`» cuando dos versiones `ok` del mismo hash tienen confianza distinta: ver hallazgo B-2. |
| 4 | Fail-soft de gold si faltan tablas IA | **CUMPLE** | `gold_build.ipynb:169-177` usa `load_ai_inputs` (`gold.py:941-952`, devuelve `None` si falta cualquiera de las 3 tablas), `Prepare_Gold.py:384-397` deja puentes vacíos tipados (`gold.py:877-917`) y `fact_offers` con 19 `NULL`; la vista se crea igualmente. Test Spark `test_ai_gold.py:548-558`. Runtime Delta real `[NO VERIFICADO]`. |
| 5 | Tests | **NO CUMPLE (gate)** | Parte pura `test_ai_gold.py`: **13 passed, 3 deselected** (0,52 s). `test_pbi_export.py` (5 tests puros seleccionados): **5 passed** (0,79 s). Los 3 Spark de `test_ai_gold.py` no se relanzaron (lógica revisada; informe del implementador: verdes). **Regresión**: `test_integration_spark.py::test_build_gold_tablas` falla al añadirse 4 puentes a `build_gold` (hallazgo B-1). Conteos en Delta real: `[NO VERIFICADO]` hasta T-08/T-12 (documentado). |
| 6 | Sin PII/secretos/rutas locales; constitución (stdlib, lógica en módulo, idioma) | **CUMPLE con observación** | Sin tokens/SAS/API keys/PII/rutas locales en el diff revisado (`git grep`/`Select-String` sobre nuevos ficheros y diff). Solo stdlib + PySpark existente con import perezoso; lógica en `ai_extraction/gold.py`, notebook solo coordina. Única observación de idioma: comentario nuevo en español en `Prepare_Gold.py:130` (constitución §6 pide comentarios en inglés; el fichero ya era en español); MERENOR. |

## Hallazgos

- **BLOQUEANTE B-1 — `databricks_notebooks/tests/test_integration_spark.py:339-340` — regresión de suite.** El test espera `set(tables) == {"fact_offers", "fact_offer_skills", "dim_currency", "dim_skill_list", "dim_calendar"}` tras `g.build_gold(spark, offers)`. Ahora `Prepare_Gold.py:394-396` llama a `empty_bridge_tables(spark)` cuando `ai_tables=None` y `408-416` hace `tables.update(bridge_tables)`, devolviendo **9 claves** (las 5 + 4 puentes). `pyspark` está instalado (los Spark de `test_ai_gold.py` no se saltan) y este test no tiene `skipif`, por lo que `python -m pytest databricks_notebooks/tests -q` falla. No se ejecutó para no relanzar Spark; el fallo es determinista por igualdad de conjuntos. Actualizar el test (o la expectativa) forma parte de T-06 «sin regresión».
- **BLOQUEANTE B-2 — `databricks_notebooks/ai_extraction/gold.py:334-344` y `707-716` — no elige la última `ok` si la confianza difiere.** El orden pone `confidence_rank` antes que `extracted_at` y deja `version_match` (el `version_id` del mapa) como desempate final, tanto en puro como en Spark. Reproducción pura: descripción `h1`, mapa apunta a `v-new`, `v-old` (v5, Senior, confianza `medium`) en T0 y `v-new` (v6, Executive, confianza `low` por una skill) en T0+1h → `select_offer_extraction` elige `v-old` (`prompt v5`, `Senior`, `ai_confidence=medium`) en vez de la última `ok` (`v6`). Viola RF-8 («la última `ok` para el hash de la descripción y su `version_id`») y el objetivo de test de T-06 («oferta con dos versiones elige la última `ok`»). El test existente `test_ai_gold.py:248-274` no lo detecta porque ambas versiones tienen la misma confianza (`medium`). Arreglo sugerido: priorizar recencia (o restringir por `hash` + `version_id` del mapa) antes que confianza para versiones del mismo hash; reservar confianza→recencia para el fallback entre fuentes/hashes, y añadir test con confianzas distintas.
- **MENOR M-1 — `gold.py:380` + `normalize.py:726-735` vs `gold.py:675-678` — divergencia puro/Spark de `ai_confidence` si falta `extraction_json`.** Si una fila `ok` tuviera `extraction_json` nulo y solo `normalized_json` (con `contract.schedule="full_time"` por defecto y `type="unknown"`), `offer_ai_row` re-normaliza el normalizado y `extraction_confidence` cuenta `contract.c` como si el schedule fuera explícito (repro: `ai_confidence="low"` con fixture abstenido), mientras que Spark mira `get_json_object(extraction_json, "$.contract.schedule")` → `NULL` y no cuenta (daría `NULL`). En el runner normal las filas `ok` escriben ambos JSON (`runner.py:326-327`), así que es un caso latente/defensivo; conviene alinear el fallback puro y cubrirlo con test.
- **MENOR M-2 — `specs/013-Governed-AI-Extraction/evidence.md:46` y `tasks.md:449` — conteo de tests y cierre prematuro.** Dicen «14 tests (`test_ai_gold.py`: 11 puros + 3 Spark)», pero el fichero tiene **16** (13 puros + 3 Spark; `--collect-only` → `16 tests collected`; ejecución pura → `13 passed, 3 deselected`); `evidence/t06-gold.md:14,67-70` sí dice 13+3=16. Además `tasks.md:449` marca `[x]`, «Cierre: Cerrada con verificación independiente APTA (`verifier-T-06.md`; 0 BLOQUEANTE)» y cita `verifier-T-06.md` cuando aún no existía al iniciar la verificación. Corregir conteos y redactar el cierre tras la verificación real.
- **MENOR M-3 — `databricks_notebooks/Prepare_Gold.py:130` — comentario nuevo en español.** «Las 19 columnas ai_* son aditivas y nullable (spec 013, T-06).» La constitución §6 pide comentarios en inglés (los mensajes al usuario pueden ir en español; el del notebook es correcto). Traducir el comentario.
- **INFO I-1 — `gold.py:82-149` — DDL versionado no aplicado en runtime.** `AI_SCALAR_DDL` y `BRIDGE_DDL` son documentales; las tablas se crean/sobrescriben con `write_gold` (`Prepare_Gold.py:419-425`, `overwriteSchema=true`). Los tipos del DataFrame sí se validan en los Spark locales; si se espera usar el DDL como migración real, indicarlo.
- **INFO I-2 — `gold.py:920-924` — doble cómputo de la selección.** `_select_scalars` y `_bridge_frames` derivan de `best` sin cache; Spark recalculará el join/ventana dos veces (una para escalares y otra para puentes). Solo rendimiento; valorar `persist()` en T-08 si la duración aprieta.
- **INFO I-3 — `gold.py:941-963` — integración Delta/Unity Catalog no verificada.** `spark.catalog.tableExists` con nombre de 3 niveles, `CREATE OR REPLACE VIEW` y permisos/`overwriteSchema` en el workspace quedan `[NO VERIFICADO]` (correctamente declarado en evidencia hasta T-08/T-12).

## Evidencia ejecutada

```text
python -m pytest databricks_notebooks/tests/test_ai_gold.py -q -k "not spark_build_gold and not spark_gold_without and not spark_skills_all"
13 passed, 3 deselected in 0.52s

python -m pytest databricks_notebooks/tests/test_pbi_export.py::test_fact_offers_contract_has_31_unique_columns ... (5 tests puros)
5 passed in 0.79s

python -m pytest databricks_notebooks/tests/test_pbi_export.py -q -k "not project_fact_offers_exact or contract_has_31 or physical_columns"
26 passed, 1 deselected in 503.39s (0:08:23) [incluye los tests Spark de test_pbi_export; eligió 26 de 27]

python -c "import json; json.load(open('databricks_notebooks/gold_build.ipynb', encoding='utf-8')); print('notebook json OK')"
notebook json OK

git diff HEAD --check
(sin salida: sin whitespace errors)

Repro puro B-2 (repro_t06b.py):
map=v-new -> selected version: v-old prompt: v5 seniority: Senior confidence: medium

Repro puro M-1 (repro_t06.py):
NULL-EXTRACTION-JSON CASE: confidence= low schedule= full_time
```

## Cambios de los que enterarse

- `FACT_OFFERS_COLUMNS` pasa de 29 a 48 columnas físicas y `fact_offers` se sobrescribe con `overwriteSchema=true`: cualquier consumidor que asuma 29 columnas (test de integración, más allá del export de Power BI que se actualiza en T-07) debe revisarse. `test_pbi_export.py` actualizado en T-06 a 48 físicas manteniendo el export en 31 hasta T-07.
- `build_gold` ahora devuelve siempre 9 tablas (5 actuales + 4 puentes), incluso sin IA; además `gold_build.ipynb` crea `gold.v_fact_offer_skills_all` en cada ejecución.
- `select_offer_extraction`/ventana Spark dan a `version_id` del mapa y `extracted_at` menor prioridad que `ai_confidence`; corregir B-2 cambia qué versión/proveedor gana en ofertas con versiones `ok` de confianza distinta.
- `ai_contract_schedule` conserva `full_time` por defecto aunque la extracción abstenida; `ai_confidence` no cuenta ese default (regla T-02b) — verificado en puro y revisado en Spark.

## No verificado

- Ejecución de los 3 tests Spark de `test_ai_gold.py` y de la suite completa `databricks_notebooks/tests`: no relanzados por coste/tiempo de Spark; el fallo de `test_integration_spark.py::test_build_gold_tablas` se determinó por inspección estática.
- Conteos reales en Delta (`fact_offers` conserva granularidad, ofertas sin IA no desaparecen), creación real de vista/tablas puente en Unity Catalog, `tableExists` con nombre de 3 niveles y refresh de Power BI: `[NO VERIFICADO]` hasta T-08/T-12.

---

## Re-verificación (2026-12-16) — tras correcciones

**Veredicto final: APTA CON CAMBIOS** (0 BLOQUEANTE, 0 MAYOR; queda abierto 1 MENOR documental: M-2). Se ejecutó la parte pura de `test_ai_gold.py` y se revisó el diff actualizado; no se relanzó Spark.

### Estado de los hallazgos

| Hallazgo | Estado | Evidencia |
|---|---|---|
| **B-1** regresión suite `test_build_gold_tablas` | **CERRADO** | `databricks_notebooks/tests/test_integration_spark.py:339-348` espera ahora las 9 tablas (5 + 4 puentes) y comprueba `count() == 0` en las 4 puentes; coincide con `Prepare_Gold.py:394-396,408-416`. Fallo determinista corregido (no relanzado Spark). |
| **B-2** no elegía la última `ok` con confianza distinta | **CERRADO** | Puro `gold.py:339-400`: clave `(source_match, fallback_confidence_rank, extracted_at, version_match, confidence_rank, version_id, description_hash)` con `fallback_confidence_rank=0` si `source_match`; Spark `gold.py:749-779` replica el mismo orden (`_fallback_confidence_rank` y ventana). Repro con `v-old`/`v-new` y mapa `v-old` o `v-new` → elige `v-new` (`Executive`, `v6`, `ai_confidence=low`, `11:00`), y el fallback entre fuentes sigue eligiendo por confianza (`Senior`/`medium`). Test nuevo `test_ai_gold.py:277-305`. |
| **M-1** `ai_confidence` con `extraction_json` ausente | **CERRADO** | Helpers `gold.py:275-332` (`_confidence_from_normalized`/`_candidate_confidence`) y `offer_ai_row` pasa `normalized` (`gold.py:436`); el default `full_time` no cuenta si `extraction_json` falta. Test nuevo `test_ai_gold.py:308-321`. Repro: `M-1 conf: None schedule: full_time`. Coherente con Spark `gold.py:731-734,662-669` (raw_schedule nulo → no cuenta el default). |
| **M-2** conteos de tests y cierre prematuro | **ABIERTO (MENOR)** | No reflejado en los ficheros: `evidence.md:46` y `:312` siguen diciendo «14 tests (11 puros + 3 Spark)»; `tasks.md:449` sigue diciendo «14 tests (11 puros + 3 Spark)» y mantiene «Cierre: Cerrada con verificación independiente APTA … 0 BLOQUEANTE»; `evidence/t06-gold.md:14` sigue diciendo «13 tests puros + 3 tests Spark locales» aunque `:69` ya dice «18 passed (15 puros + 3 Spark locales)». Real: `--collect-only` → **18 tests** (15 puros + 3 Spark); parte pura → **15 passed, 3 deselected**. |
| **M-3** comentario en español | **CERRADO** | `Prepare_Gold.py:130`: «The 19 ai_* columns are additive and nullable (spec 013, T-06).» en inglés. |
| **I-1/I-2/I-3** | Sin cambios | INFO / `[NO VERIFICADO]` (DDL documental, doble cómputo, Delta/Unity Catalog y conteos reales hasta T-08/T-12). |

### Criterios tras correcciones

- Criterio 1 (19 escalares, 29→48, NULL sin IA, sin duplicar): **CUMPLE** (sin cambios en esa parte).
- Criterio 2 (4 puentes + vista + cobertura): **CUMPLE** (sin cambios).
- Criterio 3 (selección): **CUMPLE** — B-2 y M-1 corregidos y cubiertos por tests puros; fallback por confianza→recencia preservado.
- Criterio 4 (fail-soft): **CUMPLE**.
- Criterio 5 (tests): **CUMPLE en lo ejecutado** — parte pura `15 passed, 3 deselected` (0,35 s); B-1 corregido de forma determinista (`test_integration_spark.py:339-348`). Suite completa/Spark y Delta real no relanzados (`[NO VERIFICADO]`).
- Criterio 6 (sin PII/secretos; constitución): **CUMPLE** — sin secretos/PII/rutas locales en el diff actualizado; M-3 corregido; solo stdlib + imports perezosos de PySpark.

### Comandos y resultados de esta ronda

```text
python -m pytest databricks_notebooks/tests/test_ai_gold.py -q -k "not spark_build_gold and not spark_gold_without and not spark_skills_all"
15 passed, 3 deselected in 0.35s

python -m pytest databricks_notebooks/tests/test_ai_gold.py -q --collect-only
18 tests collected in 0.29s

git diff HEAD --check
(sin salida)

Repro puro:
B-2 map v-old -> seniority Executive prompt v6 conf low at 2026-12-15 11:00:00+00:00
B-2 map v-new -> seniority Executive prompt v6 conf low at 2026-12-15 11:00:00+00:00
fallback (confidence then recency) -> Senior medium
M-1 conf: None schedule: full_time
```

### Pendiente para cerrar T-06

- **M-2 (MENOR, documental)**: actualizar a «18 tests (15 puros + 3 Spark)» en `evidence.md:46,312`, `tasks.md:449` y `evidence/t06-gold.md:14`; y redactar el cierre de `tasks.md` tras la verificación (sin afirmar APTA/0 BLOQUEANTE antes de tiempo). No hay BLOQUEANTE ni MAYOR nuevos.
- Siguen `[NO VERIFICADO]` los 3 tests Spark de `test_ai_gold.py`, `test_integration_spark.py` ejecutado, la suite completa y los conteos reales en Delta (T-08/T-12).