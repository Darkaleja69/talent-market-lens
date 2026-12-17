# T-06 — 19 escalares y puentes en gold sin regresión

> **Fecha:** 2026-12-16. Rama `spec/013-governed-ai-extraction`.
> **Coste:** 0 € (sin red, sin clúster ni SQL warehouse; tests locales).
> La integración con Delta real en el workspace se valida en T-08/T-12.

## Entregable

| Fichero / objeto | Contenido |
|---|---|
| `databricks_notebooks/ai_extraction/gold.py` | Lógica de selección de la extracción por oferta, mapping de los 19 escalares, 4 tablas puente, vista `v_fact_offer_skills_all`, DDL versionado y helpers Spark perezosos. |
| `databricks_notebooks/Prepare_Gold.py` | `FACT_OFFERS_COLUMNS` pasa de 29 a **48** columnas (29 actuales + 19 `ai_*` nulables); `build_fact_offers` siempre emite las 19 columnas tipadas (`NULL` sin IA); `build_gold(..., ai_tables=...)` adjunta escalares y puentes sin cambiar granularidad. |
| `databricks_notebooks/gold_build.ipynb` | Lee las 3 tablas de IA si existen (si faltan, gold sigue con `ai_*` a `NULL` y puentes vacíos), pasa `ai_tables` a `build_gold` y crea `gold.v_fact_offer_skills_all`. |
| `databricks_notebooks/tests/test_ai_gold.py` | 15 tests puros + 3 tests Spark locales. |
| `databricks_notebooks/tests/test_pbi_export.py` | Contrato actualizado en T-06 a 48 columnas físicas de gold; el export sigue en 31 hasta T-07. |

## Reglas implementadas

- **19 escalares en `gold.fact_offers`** (todos nulables y aditivos):
  `ai_seniority`, `ai_years_min`, `ai_years_max`, `ai_education_level`,
  `ai_education_field`, `ai_contract_type`, `ai_contract_schedule`,
  `ai_usage_type`, `ai_uses_ai`, `ai_salary_mentioned`, `ai_salary_raw`,
  `ai_salary_min`, `ai_salary_max`, `ai_salary_currency`, `ai_salary_period`,
  `ai_confidence`, `ai_prompt_version`, `ai_model`, `ai_extracted_at`.
  DDL en `gold.AI_SCALAR_DDL` (tipos `STRING`/`INT`/`BOOLEAN`/`DOUBLE`/
  `TIMESTAMP`).
- **Selección:** se prefiere la extracción `ok` de la fuente ganadora
  (`source_scraper` de la oferta); si no hay, cualquier `ok` de otra fuente por
  mayor confianza y luego más reciente. Entre versiones de la misma descripción
  gana la última `ok` (con el `version_id` del mapa como desempate). Solo se
  consideran filas `status=ok` de `silver.ai_description_extraction`; `error`,
  `skipped` y `queued` no llegan a gold. Una oferta sin extracción conserva
  todas las columnas `ai_*` a `NULL` y no desaparece de `fact_offers`.
- **Metadatos:** `ai_prompt_version` y `ai_model` se leen de
  `ops.ai_extraction_versions` por la FK `version_id` (no se duplican en la
  extracción); `ai_extracted_at` sale de la extracción. Un `version_id` sin fila
  en versiones no rompe la oferta (metadatos `NULL`).
- **Valores/abstenciones:** valores `Unknown`/`unknown` de seniority, educación,
  tipo de contrato, uso de IA y periodo de salario pasan a `NULL`;
  `ai_contract_schedule` conserva el valor normalizado (`full_time` por defecto
  de T-02b); `ai_salary_mentioned` conserva el booleano del contrato (`false`
  es una respuesta real, no una ausencia de extracción).
- **`ai_confidence`:** mínimo de las confianzas de los valores aceptados
  (`high` > `medium` > `low`), `NULL` si no hay valores; el default
  `full_time` no cuenta como valor (coherente con
  `normalize.extraction_confidence`).
- **Puentes:** `gold.fact_offer_skills_ai` (`JobID`, `Skill`, `MustHave`,
  `Evidence`, `Confidence`, `PromptVersion`, `Model`, `ExtractedAt`),
  `gold.fact_offer_languages` (`JobID`, `Language`, `Level`, `Evidence`,
  `Confidence`), `gold.fact_offer_certifications` (`JobID`, `Certification`,
  `Evidence`, `Confidence`) y `gold.fact_offer_benefits` (`JobID`, `Benefit`,
  `Evidence`, `Confidence`). DDL en `gold.BRIDGE_DDL`; las tablas se escriben
  con `write_gold`.
- **Vista `gold.v_fact_offer_skills_all`:** unión de `fact_offer_skills`
  (`source='regex'`, `MustHave` nulo) y `fact_offer_skills_ai` (`source='llm'`);
  normal, no materializada (SQL en `gold.SKILLS_ALL_VIEW_SQL`).
- **Cobertura del contrato:** `gold.CONTRACT_COVERAGE` mapea cada campo de
  `contract.CONTRACT_FIELDS` a columna escalar o tabla puente; test de
  cobertura incluido.
- **Fail-soft de gold:** si las tablas de IA no existen o la tarea de IA falla,
  `gold_build.ipynb` llama a `build_gold(..., ai_tables=None)`: `fact_offers`
  mantiene las 48 columnas (19 `ai_*` a `NULL`), las cuatro puentes quedan con
  su esquema vacío y la vista se crea igualmente.

## Comandos y resultados

```powershell
python -m pytest databricks_notebooks/tests/test_ai_gold.py -q
# 18 passed (15 puros + 3 Spark locales)
```

Cobertura de los tests:

- Contrato: 19 escalares únicos y tipos/DDL; columnas de las 4 puentes y DDL;
  SQL de la vista con `regex`/`llm`, `MustHave` nulo para regex y 6 columnas;
  todo campo del esquema tiene columna o puente documentado.
- Puros: mapping completo de una extracción válida y `ai_confidence` mínimo;
  extracción abstenida conserva `full_time` por regla y `ai_salary_mentioned=false`
  con resto `NULL`; oferta sin IA todo `NULL`; dos versiones elige la última
  `ok` e ignora `error` (también con confianza distinta: gana la última `ok`);
  `extraction_json` ausente no cuenta el default `full_time` en `ai_confidence`;
  fuente ganadora preferida y fallback a otra fuente `ok`; `version_id` sin
  fila no rompe la oferta; filas de las 4 puentes, deduplicación de skills y
  normalización.
- Spark local: `build_gold` conserva la granularidad (2 ofertas de entrada → 2
  filas en `fact_offers`, incluidas la oferta sin IA), valores y metadatos de la
  oferta con IA, `NULL` en la oferta sin IA, puentes (3 skills, 1 idioma, 1
  certificación, 2 beneficios) y skills regex intactas; gold sin tablas de IA
  conserva ofertas y puentes vacías con su esquema; la vista une regex (`source
  =regex`, `MustHave` nulo) y LLM (`source=llm`).

## Límites

- La comprobación de conteos reales contra Delta en el workspace
  (`fact_offers` conserva granularidad, ofertas sin IA no desaparecen) queda
  `[NO VERIFICADO]` hasta el run de dev de T-08 y la comprobación real de
  T-12; los tests Spark locales validan la lógica sobre DataFrames.
- No se toca Power BI en T-06: el export sigue con 31 columnas hasta T-07.
- La calidad de los valores extraídos no cambia en T-06 y los umbrales
  absolutos siguen `[NO VERIFICADO]` hasta T-12.
