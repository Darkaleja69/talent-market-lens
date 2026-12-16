# T-07 — Export de Power BI aditivo (31→50)

> **Fecha:** 2026-12-16. Rama `spec/013-governed-ai-extraction`.
> **Coste:** 0 € de desarrollo (sin red, sin clúster ni SQL warehouse).
> Refresh completo de Power BI con el warehouse `STOPPED`: **`[NO VERIFICADO]`**
> (requiere la persona y Power BI Desktop; se cierra en T-12).

## Entregable

| Fichero | Contenido |
|---|---|
| `databricks_notebooks/Prepare_PBI_Export.py` | `PBI_FACT_OFFERS_COLUMNS` pasa de **31 a 50** columnas: las 31 actuales intactas en su orden (incluida `description_clean`) + las 19 `ai_*` escalares de T-06. Las 6 tablas (`PBI_TABLES`) y `meta.json` no cambian; no se añade ningún Parquet de puentes. |
| `databricks_notebooks/tests/test_pbi_export.py` | Contrato a 50 columnas únicas; prefijo de 31 columnas sin cambios; 19 AI al final y nullables; 48 columnas físicas de gold = 48 de export sin `GeoCountry`/`GeoRegion` derivadas; `description_clean` conservada (solo el export web la excluye); 6 tablas sin puentes; test Spark de tipos/nulabilidad a 50 columnas. |
| `databricks_notebooks/report_export_build.ipynb` | Documentación de cabecera actualizada a 50 columnas (sin cambios funcionales: el notebook ya delega en `Prepare_PBI_Export`). |

## Reglas y contrato

- **Aditivo:** `PBI_FACT_OFFERS_COLUMNS[:31]` es exactamente la lista actual
  (incluida `description_clean`); `[31:]` son las 19 columnas de
  `AI_SCALAR_COLUMNS` en orden, todas nulables y escalares (`STRING`/`INT`/
  `BOOLEAN`/`DOUBLE`/`TIMESTAMP`).
- **Sin puentes ni visuales:** `PBI_TABLES` sigue siendo exactamente las 6
  tablas actuales (`fact_offers`, `fact_offer_skills`, `dim_skill_list`,
  `dim_calendar`, `dim_companies`, `dim_currency`); no se publican
  `fact_offer_skills_ai`, `fact_offer_languages`,
  `fact_offer_certifications` ni `fact_offer_benefits`.
- **Export web intacto:** `Prepare_Web_Export.WEB_FACT_COLUMNS` sigue en 20
  columnas y sin `description_clean`; `description_clean` permanece en el export
  de Power BI.
- **`meta.json` intacto:** mismas claves (`export_version`, `data_date`,
  `generated_at`, `mode: full`, `audience: pbi`, `tables`, `size_bytes`, más
  `files` y claves de run anterior que ya existían); un test puro verifica sus
  claves/valores y que no cambia el contrato.
- **Tamaño:** no se duplican textos ni se exportan arrays puente; solo se añaden
  19 columnas escalares cortas a `fact_offers`. El export local se escribe en
  los tests con nombres fijos, `meta.json` y hashes de ficheros.

## Comandos y resultados

```powershell
python -m pytest databricks_notebooks/tests/test_pbi_export.py -q
# 28 passed (tests puros + Spark locales; incluye escritura local del export)
```

- El test Spark `test_project_fact_offers_exact_50_columns_and_types` verifica
  las 50 columnas, tipos, nulabilidad de las 19 `ai_*`, `description_clean`
  presente y `skills` renderizado como texto.
- `test_write_pbi_export_fixed_files_meta_and_idempotent` y los tests de
  `meta.json`/hashes/estabilidad verifican que el export local se genera con
  los 6 Parquet de nombre fijo y `meta.json`, idempotente y con el contrato de
  columnas de 50.
- `test_public_export_contract_is_unchanged` confirma que el export web no se
  toca (20 columnas, sin `description_clean`).
- `test_report_export_keeps_six_tables_and_does_not_add_bridge_parquets`
  confirma que no se añaden Parquet de tablas puente.

## Límites y pendientes

- **Refresh completo de Power BI:** `[NO VERIFICADO]` en T-07; requiere abrir
  `Job_Offers_Dashboard.pbip`, refrescar con la SAS de solo lectura y comprobar
  que el warehouse sigue `STOPPED` sin consultas en la ventana (según
  `docs/RUNBOOK.md`). Se cierra en T-12; no se afirma que el informe funcione
  hasta entonces.
- La generación real del export en ADLS del workspace (`gold/pbi_export_dev`)
  queda `[NO VERIFICADO]` hasta el run de dev de T-08.
- El modelo semántico no añade visuales ni columnas nuevas en esta spec; las
  19 columnas están disponibles en el Parquet para cuando la persona quiera
  usarlas.
