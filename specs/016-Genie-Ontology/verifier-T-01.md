# Verificación independiente — T-01 (spec 016)

- **Fecha:** 2026-12-18
- **Rama / worktree:** `spec/016-genie-ontology` · `talent-market-lens-016` (base `1b64403`)
- **Alcance revisado:** entregables de T-01 sin commitear (`specs/016-Genie-Ontology/evidence.md`, `evidence/t01-baseline.md`, `evidence/t01-inventory-prod.json`, `evidence/t01-inventory-dev.json`, `databricks_notebooks/genie_ontology/benchmark/parity.json`, y ajustes en `specs/016-Genie-Ontology/{plan,convergence}.md`).
- **Modo:** solo lectura local y ejecución de comprobaciones offline (Python + DuckDB/pandas sobre los Parquet temporales del export, sin red, sin CLI `databricks`, sin SQL warehouse ni jobs). No se modificó código ni evidencia; este informe es el único fichero creado.

## Veredicto

**Veredicto: PASA** — 0 `BLOQUEANTE`, 1 `MAYOR` (M-1), 1 `MENOR` (m-1), 2 `INFO` (i-1, i-2). Los valores, el alcance del diff, la privacidad y el saneado cumplen en lo verificable offline; M-1 debe corregirse o registrarse como acción de T-03 antes de diseñar las metric views sobre `gold`.

## Criterio por criterio

| # | Criterio | Estado | Evidencia |
|---|---|---|---|
| 1 | Diff limitado a los entregables de T-01; sin cambios en `spec.md`/`tasks.md`, código, dependencias ni otros ficheros | **CUMPLE** | `git status --porcelain=v1 --untracked-files=all`: solo `M specs/016-Genie-Ontology/{convergence,plan}.md` y 5 ficheros nuevos esperados (`evidence.md`, `evidence/t01-baseline.md`, `evidence/t01-inventory-{prod,dev}.json`, `databricks_notebooks/genie_ontology/benchmark/parity.json`). No hay `.parquet` en el repo ni scripts temporales versionados; no hay cambios de dependencias. |
| 2 | `evidence.md` contiene fila T-01 con fecha, comando/resultado, identificador y coste 0 € | **CUMPLE** | `specs/016-Genie-Ontology/evidence.md:7-9`: fecha `2026-12-18`, tarea `T-01`, comandos/resultados, identificador con las rutas de evidencia, coste `0 €`. |
| 3 | `evidence/t01-baseline.md` contiene fecha, comandos, resultado, identificador y coste 0 € | **CUMPLE** | `t01-baseline.md:1-9` (fecha, rama/worktree/base, coste 0 €), sección 2 (`:22-49`) con comandos, secciones 3–8 con resultados e identificadores de ficheros. |
| 4 | Warehouse `STOPPED` antes y después; 0 SQL/jobs/deploy; coste 0 € | **NO VERIFICABLE offline** (evidencia coherente; `[NO VERIFICADO]`) | `t01-baseline.md:11-20` declara `STOPPED (num_clusters=0)` antes y después. No se ejecutó `databricks warehouses list` (sin red/CLI) ni se puede comprobar la facturación real. |
| 5 | Inventario saneado de `gold` prod y dev; sin `owner`, `created_by`, ubicaciones ni IDs internos | **CUMPLE** (valores vivos `[NO VERIFICADO]`) | JSON válidos: prod `job_offers` 12 objetos (2 `VIEW`), 122 columnas; dev `job_offers_dev` 11 objetos (1 `VIEW`), 105 columnas, única diferencia `v_ai_review_sample` (excepción de entorno de la 015). Comparación offline contra `databricks_notebooks/catalog_metadata/metadata/{catalog,gold}.json`: 0 diferencias (dev salvo la ausencia esperada). Claves únicas: `table_type`, `comment`, `tags`, `columns` con `name/type/nullable/comment/tags`; sin claves prohibidas. `t01-baseline.md:51-95`; `t01-inventory-prod.json:589` (`fact_offers`); `t01-inventory-prod.json:825` (metadato de `description_clean`, sin valores). |
| 6 | Inventario de medidas/dimensiones/filtros del `Job_Offers_Dashboard.pbip` | **CUMPLE** (auditoría visual exhaustiva no realizada; `[NO VERIFICADO]` lo no comprobado) | `t01-baseline.md:97-226`. Revisado offline contra TMDL/PBIR: 18 tablas, `Fact_Offers` 32 columnas (31 `sourceColumn` + `MapKey`, sin `ai_*`), `Metrics` 56 medidas + 2 what-if = 58; 5 páginas con 46/40/47/37/16 = 186 visuales; página `Salary Insights` con filtro `Dim_Geo.Country IN` 5 países y slicer `Geo Selection` con `Spain` seleccionado; `Market Pulse` con `RelativeDate`/`posted_date_source`/`Show Offer`. `report.json` sin `filterConfig`. No se re-auditaron todos los filtros visual a visual. |
| 7 | Inventario de valores de referencia del export y `benchmark/parity.json`: JSON válido, determinista, en inglés, `data_date`, fuente, definición/filtro y tolerancia por KPI | **CUMPLE en valores/estructura; M-1 en SQL de 6 KPIs** | `parity.json` es JSON válido, 33 KPIs con IDs únicos y todos los campos (sin `NaN`/vacíos), `data_date=2026-12-16`, `source=gold/pbi_export`, `source_table_rows` coincide con `meta.json`, sin caracteres no ASCII ni textos en español; tolerancias coherentes (conteos 0, porcentajes 0.1 pp, EUR 1.0). Recalculados de forma independiente desde los Parquet temporales: **33/33 valores de KPI coinciden** (p. ej. Total Job Offers 38 886; Companies Hiring 13 069; Remote-Friendly Share 34.7734 %; Offers With Salary 11 433; Salary Disclosure Rate 29.4013 %; Avg Mid 78 976.02 €; Median Mid 70 250.00 €; Python 4 635; y los 6 `salary_insights_spain_*` fieles 9 891 / 17.1975 % / 33 275.47 € / 30 500 € / 22 500 € / 39 500 €, reproducidos con las regiones de `Dim_Geo.tmdl`). Listas de apoyo y valores dev (`:284-286`) también coinciden. **M-1:** el campo `sql` de 6 KPIs referencia columnas ausentes en `gold.fact_offers`. |
| 8 | 3 candidatos de dato para el vídeo con valor y definición | **CUMPLE** | `t01-baseline.md:288-298`: C1 Total Job Offers 38 886, C2 Remote-Friendly Share 34,77 % (13 522/38 886), C3 Python 4 635 (11,92 %; mediana 75 000 €), cada uno con SQL/filtro, ubicación y estabilidad. Valores verificados contra el export. |
| 9 | 5 spikes con distinción clara verificado vs `[NO VERIFICADO]` | **CUMPLE documentalmente** (`[NO VERIFICADO]` las fuentes vivas/docs) | `t01-baseline.md:300-353`: (a) `system.certification_status`/`ASSIGN`; (b) metric views DBR 17.3 + YAML 1.1; (c) Genie Agent como código y límite 50; (d) dominios/Pages; (e) compatibilidad validador 015. (e) verificada offline en código: `catalog_metadata/model.py:18-24` no admite `system.*`, `validate.py:110-127` solo valida tags deseados, `ddl.py:135-139,182-186,320-332` no emite `UNSET TAGS` para claves no declaradas y reconoce `METRIC_VIEW`. El resto (permisos, CLI/REST, docs oficiales) queda `[NO VERIFICADO]` por la restricción offline. |
| 10 | Pendientes para la persona | **CUMPLE** | `t01-baseline.md:355-363`: permiso `ASSIGN`, elección del dato del vídeo, alcance account-level de dominios/Pages, estrategia de vigencia de `parity.json` y facturación/privacidad `[NO VERIFICADO]`. |
| 11 | Privacidad y saneado (sin secretos, tokens, SAS, correos, `owner`, `created_by`, IDs internos, URLs con credenciales, `description_clean`/PII) | **CUMPLE** (sin valores sensibles; ver i-1) | Escaneo regex offline sobre los 5 ficheros: 0 correos, URLs, UUID/hex largos, `dapi*`, `sig=`, `Bearer`, `abfss/wasbs/s3`, teléfonos ni claves. Los inventarios no tienen claves `owner`/`created_by`/`updated_by`/`storage_*`/IDs; solo metadatos de esquema y comentarios de la 015. Las apariciones de `description_clean`/`owner` son identificadores de columna o texto de aviso, nunca valores (i-1). |
| 12 | Sin dependencias nuevas, scripts temporales ni datos crudos/Parquet en el repo | **CUMPLE** | `git status --porcelain=v1 --untracked-files=all` sin esos ficheros; `Get-ChildItem -Recurse -Filter *.parquet` en el worktree: 0 resultados; único contenido nuevo bajo `databricks_notebooks/genie_ontology/` es `benchmark/parity.json`. |
| 13 | Ajustes de `plan.md`/`convergence.md` coherentes con los spikes y sin tocar `spec.md`/`tasks.md` | **CUMPLE** | `git diff` de `plan.md` y `convergence.md`: notas T-01 coherentes con `t01-baseline.md`; estados de `convergence.md` siguen en `Pendiente`; `spec.md`/`tasks.md` sin modificar. |

## Hallazgos del diff

| ID | Severidad | Archivo:línea | Evidencia |
|---|---|---|---|
| M-1 | **MAYOR** | `databricks_notebooks/genie_ontology/benchmark/parity.json:321,334,347,360,373,386` | El campo `sql` de los 6 KPIs `salary_insights_spain_*` consulta `job_offers.gold.fact_offers` usando `GeoCountry` y `GeoRegion`, columnas que **no existen** en `gold.fact_offers` (48 columnas en `t01-baseline.md:88` / `t01-inventory-prod.json:589`; el export tiene 50 = 31 base + 19 `ai_*`, `t01-baseline.md:102`, y `Prepare_PBI_Export.py:242,263,271` añade `GeoCountry`/`GeoRegion` solo en el export; `test_pbi_export.py:149-154`). Además el SQL deja el placeholder `<Dim_Geo regions of the 5 page-filter countries>`. Los valores medidos son correctos y coinciden, pero T-03/T-04 no pueden copiar esas columnas a metric views sobre `gold`; hay que documentar el delta de esquema (derivadas solo en export/pbip) y corregir/aclarar la definición SQL (o marcarla como export-only) antes de T-03. |
| m-1 | **MENOR** | `specs/016-Genie-Ontology/evidence/t01-baseline.md:281` | La distribución `GeoCountry` enumera 8 valores y omite `Germany 1` (suma 38 885, no 38 886); `parity.json:909-913` sí incluye `Germany: 1`. Completar la lista en la evidencia. |
| i-1 | **INFO** | `specs/016-Genie-Ontology/evidence/t01-baseline.md:95,101,378`; `parity.json:4,17,919`; `t01-inventory-prod.json:825,837` | Apariciones literales de `description_clean` y de la cadena `owner` (`owner_task`, avisos de saneado) solo como nombres de columna/claves o disclaimers; no hay valores de `description_clean`, PII ni `owner` personal. Si un test futuro busca la subcadena literal en evidencias, ajustar el texto; no es fuga de datos. |
| i-2 | **INFO** | `databricks_notebooks/genie_ontology/benchmark/parity.json:533-545` | `highest_median_salary_skills` empata `NLP` (103 ofertas) y `TensorFlow` (145) en mediana 107 554.64 € con orden NLP→TensorFlow; el desempate no está declarado. El fichero actual es válido/determinista como dato estático, pero conviene fijar un tie-breaker si se regenera. |

## Cambios de los que debo enterarme

- **Delta de esquema `gold.fact_offers` vs export/PBIP (M-1):** `gold.fact_offers` tiene 48 columnas (29 base + 19 `ai_*`); el PBIP/export tiene 50 (31 base + 19 `ai_*`) porque `Prepare_PBI_Export.py` deriva `GeoCountry` y `GeoRegion`. Cualquier filtro de geografía del pbip/export (contexto `Salary Insights` de España + 5 países) no se puede aplicar tal cual sobre `gold.fact_offers` sin derivar/replicar esas columnas en el job/metric view. `t01-baseline.md` documenta ambos recuentos por separado pero no explicita el delta; `parity.json` escribe SQL como si vivieran en `gold`.
- **El dashboard no mide IA:** `Fact_Offers.tmdl` no referencia ninguna `ai_*`; el benchmark de IA/tendencia se calculará sobre `fact_offers.ai_*` del export con `NULL` distinto de `false` (cobertura 62 prod / 6 dev al 2026-12-16, verificada).
- **Doble contexto de `Salary Insights`:** pbip fiel (filtro de página de 5 países + `Geo Selection = Spain`: 9 891 ofertas etc.) frente al global del dashboard web (38 886 etc.); los valores de ambos contextos están medidos y verificados; T-03 debe decidir qué contexto exponen las metric views.
- **Snapshot `data_date = 2026-12-16`:** `parity.json` es una foto del export; el job semanal cambia los datos y el plan ya exige refrescar/verificar contra el mismo `data_date` antes de T-05/T-07/T-09/T-10.
- **Genie Agent como código:** el plan/evidencia adoptan `resources.genie_spaces` + `.geniespace.json` (`serialized_space` v2 con `data_sources.metric_views`), descartando la API estructurada `/api/2.0/genie/agents` por requerir CLI ≥1.29 y no listar `metric_views`; límite 50 confirmado solo por docs oficiales (`[NO VERIFICADO]` offline).
- **Validador 015:** no se extiende; la certificación `system.*` vive en un `certification.json` separado y el DDL 015 no borra tags ajenos (verificado en código offline).
- **Sin dependencias nuevas ni datos crudos:** no se añadió nada al repo fuera de los entregables; los Parquet usados para medir quedaron solo en el directorio temporal.

## Fallos y riesgos

- **Hecho verificado:** todos los valores numéricos de los 33 KPIs y de las listas de apoyo de `parity.json` reproducen el export `gold/pbi_export` (y los valores dev documentados en `t01-baseline.md:284-286`); los inventarios y la comparación con la metadata 015 son coherentes; los 6 SQL geo de M-1 no son ejecutables contra `gold.fact_offers`.
- **Riesgo derivado de M-1:** si T-03/T-04 diseñan las metric views o el diff copiando el `sql` de `parity.json`, fallarán al buscar `GeoCountry`/`GeoRegion` en `gold.fact_offers` (o no podrán reproducir el contexto fiel de `Salary Insights` sin derivar las columnas); corregir/registrar en T-03 antes de fijar el contrato.
- **Riesgo de deriva:** `parity.json` caduca con el job semanal; el plan ya lo advierte y exige re-medición contra el mismo `data_date` antes de las verificaciones vivas.
- **Suposiciones no verificadas offline:** estado vivo del warehouse, permisos `ASSIGN`/escritura, respuestas CLI/REST y afirmaciones de documentación oficial (ver siguiente sección). La evidencia las marca correctamente como `[NO VERIFICADO]`; no se asumen como ciertas.

## Comandos y lecturas ejecutadas (sin red)

- `git status --porcelain=v1 --untracked-files=all`, `git diff --stat`, `git diff` de `specs/016-Genie-Ontology/{plan,convergence}.md`, `git ls-files`, `git diff --check` y listado de `.parquet` en el worktree.
- Lectura de `spec.md`, `plan.md`, `tasks.md`, `convergence.md`, `evidence.md`, `t01-baseline.md`, ambos inventarios y `parity.json`.
- Scripts Python locales (temporales fuera del repo) con `json`/`re`/`duckdb`/`pandas` sobre `C:\Users\aleja\AppData\Local\Temp\opencode\pbi_export` y `...\pbi_export_dev`: validez y estructura JSON; recálculo independiente de los 33 KPIs, listas de apoyo, valores dev, cobertura IA; reproducción fiel de `Salary Insights` con las regiones de `Dim_Geo.tmdl`; comparación del inventario contra la metadata 015; comprobación de columnas/medidas/páginas/visuales/filtros del PBIP; escaneo de secretos/PII/IDs.
- Comprobación de afirmaciones offline del spike 015 en `databricks_notebooks/catalog_metadata/{model,validate,ddl,state}.py`.
- **No se ejecutó `pytest`:** T-01 no tiene tests ni cambios de código asociados; no se ejecutó la suite completa (fuera de alcance).

## No verificado (`[NO VERIFICADO]`)

- Estado vivo de `databricks warehouses list` antes/después (`STOPPED`, `num_clusters=0`), ausencia de SQL/jobs/deploy y coste real 0 € (facturación DBU/Azure/Genie).
- Inventarios y ausencia de tags `system.certification_status` en Unity Catalog en vivo; estado real de `ASSIGN` sobre `system.certification_status`, existencia/valores de la política, grupo `admins` del usuario y permisos de escritura en account.
- Salidas CLI/REST vivas: `databricks genie list-spaces`, `bundle schema`/`bundle generate genie-space`, `domains list-domains`/`/api/2.0/domains`, `/api/2.0/knowledge/pages`, `/api/2.0/genie/agents`, versión `v1.21.0` del CLI.
- Afirmaciones de documentación oficial: sintaxis/soporte DBR 17.3 + YAML 1.1 de metric views, `serialized_space` v2, límite de 50 objetos incluyendo metric views, requisito CLI ≥1.29 de la API estructurada, disponibilidad GA de dominios/Pages y requisitos de permisos/tag policies.
- Auditoría exhaustiva de los 186 visuales/filtros del PBIP (solo comprobados recuentos, página/filtros principales y selección por defecto de `Salary Insights`); ejecución real de `SET TAG`/metric views/Genie Agent (T-05/T-06/T-07).

---

## Re-verificación

- **Fecha:** 2026-12-18
- **Alcance:** solo los arreglos de M-1 (`databricks_notebooks/genie_ontology/benchmark/parity.json`) y m-1 (`specs/016-Genie-Ontology/evidence/t01-baseline.md`), más la comprobación de que no hay cambios fuera de T-01 y de que el resto de entregables/valores sigue íntegro. Contexto fresco, lecturas y ejecuciones locales sin red ni CLI `databricks`.

### Estado de los hallazgos

| ID | Estado | Verificación |
|---|---|---|
| M-1 | **CORREGIDO** | `parity.json` es JSON válido (33 KPIs, IDs únicos, campos completos). Los 6 KPIs `salary_insights_spain_*` usan `FROM export.fact_offers` (sin `job_offers.gold.fact_offers`), incluyen `source_table = gold/pbi_export/fact_offers.parquet` y `source_columns = ["GeoCountry", "GeoRegion"]`, y su `GeoRegion IN (...)` contiene exactamente las 72 regiones únicas de los 5 países de `Dim_Geo.tmdl` (comparada contra el TMDL; coincidencia de conjunto exacta y sin duplicados). El bloque `export_schema_delta` (`gold_fact_offers_columns: 48`, `export_fact_offers_columns: 50`, `export_only_columns: [GeoCountry, GeoRegion]`) y la nota final documentan el delta; ya no hay placeholders `<...>` (solo operadores SQL `<=`). Ejecutados los 6 SQL contra el Parquet export sustituyendo `export.fact_offers` por `read_parquet(...)`: todos los resultados coinciden dentro de la tolerancia declarada (p. ej. total 9 891; disclosure 17.19745 % vs 17.1975; avg 33 275.4668 € vs 33 275.47 € ≤ 1 €; mediana/P25/P75 30 500 / 22 500 / 39 500). |
| m-1 | **CORREGIDO** | `t01-baseline.md:283`: la distribución `GeoCountry` incluye `Germany 1` y suma **38 886** (10 973+7 802+7 543+6 116+5 738+507+205+1+1); coincide con `parity.json` (`reference_lists.offers_by_geo_country` suma 38 886). Añadida la nota de delta de esquema Gold vs export en `t01-baseline.md:271`. |
| R-1 | **INFO** (residual) | `t01-baseline.md:271`: la ruta aparece como `gold/pbi_export.fact_offers.parquet` (punto en vez de `/`); en el resto del fichero y en `parity.json` es `gold/pbi_export/fact_offers.parquet`. Es una errata documental sin impacto en valores ni SQL. |

### Comprobaciones realizadas

- `git status --porcelain=v1 --untracked-files=all`: mismos 7 ficheros de T-01 del informe inicial (más este informe); sin archivos extra, sin `.parquet` en el repo y sin cambios en `spec.md`/`tasks.md`. Los SHA-256 de `t01-inventory-prod.json` (`4B71B56D…`) y `t01-inventory-dev.json` (`4D70E530…`) no cambiaron respecto a la primera verificación.
- `json.loads` + comprobaciones de estructura sobre `parity.json`: 33/33 valores de KPI idénticos a los medidos en la primera verificación y a la recalculación independiente; `source_table_rows` y `data_date` sin cambios; `reference_lists` de skills y geo coherentes (suma 38 886).
- Escaneo regex de privacidad sobre `parity.json`, `t01-baseline.md`, `evidence.md`, inventarios y `plan.md`/`convergence.md`: 0 correos, URLs, UUID/hex largos, `dapi*`, `sig=`, `Bearer`, `abfss/wasbs/s3`, teléfonos ni credenciales; sin PII nueva.
- Ejecución offline con DuckDB sobre `C:\Users\aleja\AppData\Local\Temp\opencode\pbi_export` para los 6 SQL modificados y comparación con los valores de `parity.json`.

### Veredicto final

**Veredicto: PASA** — M-1 y m-1 **corregidos**; 0 `BLOQUEANTE`, 0 `MAYOR`, 0 `MENOR`, 1 `INFO` residual (R-1, errata de ruta en `t01-baseline.md:271`). Se mantienen como `[NO VERIFICADO]` las afirmaciones vivas/docs ya señaladas en el informe inicial (warehouse, permisos, CLI/REST y documentación oficial).
