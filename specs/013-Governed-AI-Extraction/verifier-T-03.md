# Verificación independiente de T-03 — núcleo de extracción IA

> Verificador en contexto fresco. Fecha: 2026-12-13. Dos rondas sobre el diff de
> T-03 (`databricks_notebooks/ai_extraction/` y tests). No modificó código ni usó
> red; ejecutó tests y CLI. Veredicto final: **APTA**.

## Ronda 1 — NO APTA

- **1 BLOQUEANTE (F-01):** un email en `salary_mentioned.currency` pasaba el
  esquema y la normalización lo sustituía antes de escanear PII; `validate`
  salía 0. Riesgo de filtración de PII a gold.
- **7 MAYOR:** abstención sin motivo en `contract`/`ai_usage`/`salary_mentioned`;
  `validate` no aceptaba `description_clean`; endpoints oficiales de Llama no
  mapeados; `eval` daba evidencia/alucinación verdes sin descripción; faltaban
  evidencias T-03; tests que fijaban umbrales provisionales y el estado
  `Pendiente` de la matriz.
- **11 MENOR:** JSON con claves duplicadas, `NaN`/`Infinity`, salario
  `mentioned=true` sin importe, comando vacío en convergencia, `schema_version`
  del prompt no comparado, fallback de skills incompleto, alias incompletos,
  metadata sin delimitar, `canonical` descartado, tamaño del diff, stub de
  `metrics --last`.

## Ronda 2 — APTA CON CAMBIOS

- F-01 a F-19 cerrados funcionalmente. **Sin `BLOQUEANTE`.**
- Residuales: R-01 (abstención parcial de `contract.schedule`, `ai_usage.uses`,
  `salary.period`), R-02 (test que fijaba `contract.MODEL` en `MODEL_PRICES`),
  R-04 (evidencia decía tres bloques con `r` en vez de seis). R-05 (tamaño,
  1.983 líneas) informativo.

## Cierre residual — APTA

- R-01: `_requires_reason` exige motivo también en abstención parcial; test con
  los tres subcampos.
- R-02: el test usa `cost.prices_for(contract.MODEL)`; robusto si T-02 elige un
  endpoint oficial de Llama.
- R-04: la evidencia de T-03 menciona los seis bloques con `r`.
- **89 tests en verde**, `contract --check` 0 y `convergence --check` 0.
- No se tocaron job, notebooks de silver/gold, `resources/`,
  `Prepare_PBI_Export.py` ni `databricks.yml`.

## Evidencia de las comprobaciones

- `specs/013-Governed-AI-Extraction/evidence/t03-contract.md`
- `specs/013-Governed-AI-Extraction/evidence/t03-security.md`
- Comando: `python -m pytest databricks_notebooks/tests/test_ai_contract.py databricks_notebooks/tests/test_ai_validation.py databricks_notebooks/tests/test_ai_security.py databricks_notebooks/tests/test_ai_cost.py databricks_notebooks/tests/test_ai_eval.py databricks_notebooks/tests/test_ai_docs.py -q`
- Comando: `python databricks_notebooks/ai_extraction/cli.py contract --check`

## Conclusión

T-03 queda lista para commit atómico. La calidad del contrato frente a ofertas
reales sigue `[NO VERIFICADO]` hasta el bake-off de T-02; la seguridad de la
entrada y la validación están cubiertas por tests puros.
