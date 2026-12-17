# Verificación independiente — T-07 (Export de Power BI aditivo, 31→50)

**Fecha:** 2026-12-16
**Rama:** `spec/013-governed-ai-extraction` (worktree `talent-market-lens-013`)
**Alcance:** `git diff HEAD` (3 ficheros modificados) + `specs/013-Governed-AI-Extraction/evidence/t07-export.md` (nuevo, sin trackear). No se ha lanzado la suite completa ni tests Spark (por instrucción; había una ejecución local de `test_pbi_export.py` en curso del implementador).
**Spec:** `specs/013-Governed-AI-Extraction/spec.md` (RF-9), `plan.md` (§9.3), `tasks.md` (T-07), `docs/constitution.md`.

## Veredicto: APTA CON CAMBIOS

**0 BLOQUEANTE**, 0 MAYOR, 2 MENOR documentales/estilo y 3 INFO. El contrato de export cumple RF-9 y el plan §9.3: 31 columnas actuales intactas en orden + 19 `ai_*` nulables, 48 físicas = 48 Gold + `GeoCountry`/`GeoRegion`, 6 tablas y `meta.json` sin cambios, sin puentes, export web intacto (20 columnas sin `description_clean`). Los 14 tests puros seleccionados pasan. La ejecución Spark local completa y el refresh real de Power BI quedan `[NO VERIFICADO]`.

## Criterios

| # | Criterio | Resultado | Evidencia |
|---|---|---|---|
| 1 | Export aditivo 31→50: `PBI_FACT_OFFERS_COLUMNS` conserva exactamente las 31 columnas actuales en orden (incluida `description_clean`) y añade las 19 `ai_*` nullables de `gold.AI_SCALAR_COLUMNS`; 48 físicas = 48 Gold (29+19) + `GeoCountry`/`GeoRegion` | **CUMPLE** | `databricks_notebooks/Prepare_PBI_Export.py:55-107`; comprobación independiente contra `git show HEAD:databricks_notebooks/Prepare_PBI_Export.py`: `old count 31`, `prefix 31 identical to HEAD: True`, `tail equals AI_SCALAR_COLUMNS: True`, `total: 50 unique: 50`, `description_clean in PBI: True`; `physical count: 48 set==gold: True` contra `Prepare_Gold.py:131-161` y `ai_extraction/gold.py:29-71`. `project_fact_offers` (`Prepare_PBI_Export.py:227-273`) exige las 48 físicas y selecciona las 50 en orden. Test `test_pbi_export.py:137-154` (`14 passed`). |
| 2 | Las 6 tablas (`PBI_TABLES`) y `meta.json` intactos; no se añaden Parquet de puentes; export web sigue en 20 columnas sin `description_clean` | **CUMPLE** | `Prepare_PBI_Export.py:152-159` (`PBI_TABLES` sin diff respecto a HEAD), `build_meta`/`meta_json` (`190-212`) y `write_pbi_export` (`350-424`) sin cambios en el diff; el diff solo toca la lista de columnas, el docstring de `project_fact_offers` y la cabecera del notebook. `Prepare_Web_Export.py:64-85`: `web count: 20 desc in web: False`; `test_pbi_export.py:166-199`. |
| 3 | Tests actualizados y coherentes: contrato 50, prefijo 31, `description_clean` conservada, tipos/nulabilidad Spark, escritura local idempotente/meta/hashes; sin regresión en tests no-Spark | **CUMPLE** | Puros seleccionados: `14 passed, 14 deselected`; `28 tests collected`. `EXPECTED_FACT_COLUMNS` (`test_pbi_export.py:48-99`) replica las 50; `test_fact_offers_contract_has_50_unique_columns` (`137-144`); físicas (`147-154`); `description_clean` (`157-163`); 6 tablas sin puentes (`166-173`); dims (`176-187`); web (`190-199`). Spark revisado por lectura: schema con tipos AI alineados a `AI_SCALAR_TYPES` (`279-301`), test de proyección 50 columnas/tipos/nulabilidad (`519-541`), test de escritura local (`677-720`) y hashes/estabilidad (`722-857`) sin cambios en el diff y compatibles con la proyección de 50 (ver INFO I-2). |
| 4 | Sin secretos/PII/rutas locales; constitución (stdlib, lógica en módulo, idioma) | **CUMPLE con observación** | Diff revisado con búsqueda de `sas|token|secret|password|api_key|C:\|Users\|/home/`: única coincidencia es la prosa «SAS de solo lectura» en `evidence/t07-export.md:60`, sin credencial. Sin rutas locales ni PII. Solo stdlib + `Prepare_Web_Export` + PySpark perezoso; el notebook solo documenta y delega en `Prepare_PBI_Export`. Comentarios nuevos en inglés (`Prepare_PBI_Export.py:51-54,87`; `test_pbi_export.py:141,143,161`). Observaciones MENOR M-1/M-2. |

## Hallazgos

- **MENOR M-1 — `databricks_notebooks/tests/test_pbi_export.py:30-31` — import duplicado introducido por el diff.** `from ai_extraction import gold as ai_gold  # noqa: E402` aparece dos veces seguidas; eliminar una línea (no rompe pytest, pero es ruido y podría disparar F811 si se pasa linter).
- **MENOR M-2 — `databricks_notebooks/tests/test_pbi_export.py:3` (y comentario `:45`) — documentación desactualizada.** El docstring del módulo sigue diciendo «31 columns of `fact_offers`» y el comentario de `EXPECTED_FACT_COLUMNS` cita solo «spec 009, T-02 inventory»; actualizar a 50 (31 actuales + 19 `ai_*` de spec 013).
- **INFO I-1 — `specs/013-Governed-AI-Extraction/evidence/t07-export.md:41-43` — claim de ejecución completa no reproducido.** La evidencia afirma `28 passed (tests puros + Spark locales; incluye escritura local del export)`; esta verificación solo ejecutó los 14 tests puros seleccionados y `--collect-only` (28 tests). La ejecución Spark local estaba en curso por el implementador: confirmar el resultado real antes del commit y no dar por cerrado el claim hasta entonces.
- **INFO I-2 — `databricks_notebooks/tests/test_pbi_export.py:441-443` — nulabilidad->string en el fallback local de escritura.** El fixture sintético deja las 19 `ai_*` en `NULL` y `_write_parquet` local convierte a `string` toda columna íntegramente nula; el Parquet local se escribe con las `ai_*` como string y los tests de escritura solo comprueban nombres/recuento/hashes, no tipos tras el roundtrip. No afecta a producción (el writer real conserva tipos) y los tipos se validan en la proyección (`519-541`); si se quiere cubrir el roundtrip tipado, añadir una fila con valores IA no nulos al fixture.
- **INFO I-3 — `databricks_notebooks/tests/test_pbi_export.py:526-539` — cobertura de tipos Spark parcial.** El test Spark comprueba `dtypes` de 5 de las 19 `ai_*` (`ai_seniority`, `ai_years_min`, `ai_uses_ai`, `ai_salary_min`, `ai_extracted_at`) y nulabilidad de las 19; el resto cae en el `StringType` por defecto de `_GOLD_TYPES`. Los 19 tipos de `_GOLD_TYPES` (`279-296`) coinciden con `AI_SCALAR_TYPES` (`ai_extraction/gold.py:51-71`) por lectura; opcionalmente comparar los 19 dtypes contra `AI_SCALAR_TYPES` en el test.

## Cambios de los que enterarse

- **Contrato físico de entrada a `project_fact_offers`:** pasa a exigir las 48 columnas físicas de Gold (antes 29). Un Gold pre-T-06 (29 columnas) hará fallar la proyección con `ValueError` (fail-fast) al no encontrar las 19 `ai_*`.
- **Salida del export:** `fact_offers.parquet` y las 6 tablas se mantienen, pero `fact_offers.parquet` pasa de 31 a 50 columnas; las 19 nuevas se añaden al final (sin reordenar ni quitar `description_clean`). `PBI_EXPORT_VERSION` sigue en 1 y `meta.json` no cambia de claves/valores (mismo contrato).
- **Notebook `report_export_build.ipynb`:** solo cambia texto de la celda markdown de cabecera (`:82-84`); JSON válido (6 celdas, 0 outputs), sin cambio funcional.
- **Tests de escritura locales:** al ampliarse el contrato a 50, los tests locales existentes (idempotencia, `meta.json`, hashes, estabilidad byte a byte) ahora escriben 50 columnas; el fallback de Windows convierte las 19 `ai_*` nulas a string en el Parquet local (INFO I-2), por lo que la estabilidad de bytes sigue comparando entradas equivalentes.
- **`meta.json`:** no se toca `build_meta`/`meta_json`/`write_pbi_export`; los tests puros de `meta`/`export_dest`/`public_export`/`dimension_contracts` siguen en verde.

## Fallos y riesgos

- **Hechos verificados:** 14/14 tests puros seleccionados en verde (`14 passed, 14 deselected in 51.54s`); 28 tests existen (`--collect-only`); notebook JSON válido; `git diff HEAD --check` sin errores de whitespace; sin secretos/PII/rutas locales en el diff ni en la evidencia; el diff solo modifica los 3 ficheros del alcance y añade `evidence/t07-export.md` (sin cambios en `specs/` versionado).
- **Sin BLOQUEANTE ni MAYOR.** Los dos MENOR son de limpieza documental/estilo y no bloquean la funcionalidad.
- **Riesgo a vigilar:** la evidencia declara `28 passed` de la ejecución completa en local antes de que esta verificación independiente la haya reproducido; si esa ejecución falla o el número no coincide, corregir la evidencia antes del commit (INFO I-1).
- **Riesgo de entorno local:** el fallback de escritura en Windows altera tipos de columnas totalmente nulas en el Parquet de prueba; no invalida los tests actuales pero no demuestra el roundtrip tipado de las 19 `ai_*` (INFO I-2).

## No verificado

- **Tests Spark de `test_pbi_export.py` (15 tests, incluida la escritura local):** `[NO VERIFICADO]` por esta verificación; no relanzados por instrucción (ejecución local en curso del implementador) y revisados solo por lectura.
- **Suite completa `databricks_notebooks/tests`:** `[NO VERIFICADO]` (no es gate de tarea; gate de spec).
- **Refresh real de Power BI con warehouse `STOPPED` antes y después, sin consultas en la ventana:** `[NO VERIFICADO]`; requiere la persona/Power BI Desktop y se cierra en T-12 según `spec.md` RF-9 y `evidence/t07-export.md:59-63`. La evidencia no afirma que el informe funcione.
- **Generación real del export en ADLS (`gold/pbi_export_dev`) y conteos/columnas en Delta:** `[NO VERIFICADO]` hasta el run de dev de T-08 (`evidence/t07-export.md:64-65`).

## Evidencia ejecutada

```text
python -m pytest databricks_notebooks/tests/test_pbi_export.py -q -k "50_unique or physical_columns or internal_columns or bridge_parquets or dimension_contracts or public_export or export_dest or build_meta or meta_json or report_module"
14 passed, 14 deselected in 51.54s

python -m pytest databricks_notebooks/tests/test_pbi_export.py -q --collect-only
28 tests collected in 0.52s

python (comprobación de contrato contra HEAD y Gold/Web):
notebook json OK; cells: 6 outputs: 0
old count 31
prefix 31 identical to HEAD: True
tail equals AI_SCALAR_COLUMNS: True
total: 50 unique: 50
description_clean in PBI: True
gold FACT count: 48 tail AI: True
physical count: 48 set==gold: True
web count: 20 desc in web: False
PBI_TABLES: ('fact_offers', 'fact_offer_skills', 'dim_skill_list', 'dim_calendar', 'dim_companies', 'dim_currency')

git diff HEAD --check
(sin salida)
```
