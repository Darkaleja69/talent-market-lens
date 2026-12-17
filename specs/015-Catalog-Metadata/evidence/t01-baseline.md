# Línea base de Unity Catalog — T-01 (spec 015)

- **Fecha:** 2026-12-17
- **Rama / worktree:** `spec/015-catalog-metadata` · `talent-market-lens-015`
- **Perfil CLI:** `vs_code` (Databricks CLI v1.21.0)
- **Alcance:** catálogos `job_offers` (prod) y `job_offers_dev` (dev), esquemas `bronze`, `silver`, `gold` y `ops`.
- **Coste:** 0 € (solo CLI de lectura; sin SQL, sin despertar el SQL warehouse, sin clústeres, sin deploy ni bundle).
- **Inventarios saneados:** `evidence/t01-inventory-prod.json` y `evidence/t01-inventory-dev.json` (solo nombres de objetos/columnas, tipos, nulabilidad, comentarios y tags; sin `owner`, `created_by`, correos, IDs internos ni ubicaciones de almacenamiento).
- **Fixture de cobertura provisional:** `databricks_notebooks/catalog_metadata/metadata/inventory_reference.json` (derivado offline de los dos inventarios anteriores; `job_offers` prod como referencia y `job_offers_dev` dev como secundario; T-02 fija la forma definitiva).

## Comandos ejecutados (solo lectura)

```text
databricks warehouses list --profile vs_code -o json
databricks catalogs get job_offers --profile vs_code -o json
databricks catalogs get job_offers_dev --profile vs_code -o json
databricks schemas list job_offers --profile vs_code -o json
databricks schemas list job_offers_dev --profile vs_code -o json
databricks schemas get job_offers.<bronze|silver|gold|ops> --profile vs_code -o json
databricks schemas get job_offers_dev.<bronze|silver|gold|ops> --profile vs_code -o json
databricks tables list <catalog> <bronze|silver|gold|ops> --profile vs_code -o json
databricks tables list <catalog> default --profile vs_code -o json
databricks tables get <catalog>.<schema>.<table> --profile vs_code -o json
databricks workspace get-status /Workspace/.assistant_workspace_instructions.md --profile vs_code -o json
databricks workspace list /Workspace --profile vs_code -o json
```

`tables get` se ejecutó para las 59 tablas/vistas de los 4 esquemas (31 en prod + 28 en dev).

## Estado del SQL warehouse

| Momento | Comando | Estado |
|---|---|---|
| Antes de la investigación | `databricks warehouses list --profile vs_code -o json` | `STOPPED` |
| Después de todas las lecturas | `databricks warehouses list --profile vs_code -o json` | `STOPPED` |

No se ejecutó ninguna consulta SQL ni ninguna acción que despierte el warehouse.

## Resumen por esquema

### Prod — `job_offers`

| Esquema | Comentario de esquema | Tags | Tablas | Columnas | Tablas comentadas | Columnas comentadas | Cobertura comentarios (tablas / columnas) |
|---|---|---|---|---|---|---|---|
| `bronze` | `Capa bronze: una tabla Delta por scraper` | ninguno | 4 | 149 | 0 | 0 | 0,0 % / 0,0 % |
| `silver` | `Capa silver: ofertas unificadas y deduplicadas` | ninguno | 11 | 164 | 0 | 0 | 0,0 % / 0,0 % |
| `gold` | `Capa gold: agregados y KPIs` | ninguno | 12 | 122 | 0 | 0 | 0,0 % / 0,0 % |
| `ops` | (sin comentario) | ninguno | 4 | 62 | 0 | 0 | 0,0 % / 0,0 % |
| **Total** | — | — | **31** | **497** | **0** | **0** | **0,0 % / 0,0 %** |

- **Comentario de catálogo:** `Pipeline de ofertas desde scrapers` · **tags:** ninguno.
- **Tags en tablas/columnas:** ninguno. El campo `tags` no aparece en las respuestas GET; se registra `{}`.

### Dev — `job_offers_dev`

| Esquema | Comentario de esquema | Tags | Tablas | Columnas | Tablas comentadas | Columnas comentadas | Cobertura comentarios (tablas / columnas) |
|---|---|---|---|---|---|---|---|
| `bronze` | `""` (vacío) | ninguno | 4 | 149 | 0 | 0 | 0,0 % / 0,0 % |
| `silver` | `""` (vacío) | ninguno | 10 | 159 | 0 | 0 | 0,0 % / 0,0 % |
| `gold` | `""` (vacío) | ninguno | 11 | 105 | 0 | 0 | 0,0 % / 0,0 % |
| `ops` | (sin comentario) | ninguno | 3 | 45 | 0 | 0 | 0,0 % / 0,0 % |
| **Total** | — | — | **28** | **458** | **0** | **0** | **0,0 % / 0,0 %** |

- **Comentario de catálogo:** `""` (vacío) · **tags:** ninguno.
- **Tags en tablas/columnas:** ninguno. El campo `tags` no aparece en las respuestas GET; se registra `{}`.

### Notas de comparación con la línea base inicial de la spec

- Prod crece de 20 tablas / 365 columnas (línea base inicial del 2026-12-16) a **31 tablas / 497 columnas**; el incremento de 11 tablas y 132 columnas es coherente con la spec 013 ya fusionada.
- Dev se mantiene en **28 tablas / 458 columnas**.
- En ambos catálogos existen además los esquemas auto-creados `default` e `information_schema`, fuera del alcance de los 4 esquemas de datos. Se registran en `ignored_schemas` del inventario solo con su nombre y comentario (sin recuento de tablas en los JSON de evidencia).

## Lista de tablas por esquema

Todas las tablas y vistas tienen **0 columnas comentadas** y **ningún tag** en ambos catálogos.

### Prod — `job_offers`

| Esquema | Tabla / vista | Tipo | Columnas | ¿Comentario de tabla? |
|---|---|---|---|---|
| `bronze` | `indeed` | MANAGED | 37 | No |
| `bronze` | `infojobs` | MANAGED | 28 | No |
| `bronze` | `linkedin` | MANAGED | 38 | No |
| `bronze` | `multi_site` | MANAGED | 46 | No |
| `silver` | `ai_description_extraction` | MANAGED | 14 | No |
| `silver` | `ai_offer_extraction` | MANAGED | 6 | No |
| `silver` | `companies_indeed` | MANAGED | 3 | No |
| `silver` | `companies_infojobs` | MANAGED | 1 | No |
| `silver` | `companies_linkedin` | MANAGED | 4 | No |
| `silver` | `companies_multi_site` | MANAGED | 1 | No |
| `silver` | `linkedin_companies` | MANAGED | 5 | No |
| `silver` | `offers_indeed` | MANAGED | 31 | No |
| `silver` | `offers_infojobs` | MANAGED | 33 | No |
| `silver` | `offers_linkedin` | MANAGED | 33 | No |
| `silver` | `offers_multi_site` | MANAGED | 33 | No |
| `gold` | `companies_complete_catalog` | MANAGED | 7 | No |
| `gold` | `dim_calendar` | MANAGED | 14 | No |
| `gold` | `dim_currency` | MANAGED | 5 | No |
| `gold` | `dim_skill_list` | MANAGED | 2 | No |
| `gold` | `fact_offer_benefits` | MANAGED | 4 | No |
| `gold` | `fact_offer_certifications` | MANAGED | 4 | No |
| `gold` | `fact_offer_languages` | MANAGED | 5 | No |
| `gold` | `fact_offer_skills` | MANAGED | 2 | No |
| `gold` | `fact_offer_skills_ai` | MANAGED | 8 | No |
| `gold` | `fact_offers` | MANAGED | 48 | No |
| `gold` | `v_ai_review_sample` | VIEW | 17 | No |
| `gold` | `v_fact_offer_skills_all` | VIEW | 6 | No |
| `ops` | `ai_extraction_runs` | MANAGED | 25 | No |
| `ops` | `ai_extraction_versions` | MANAGED | 7 | No |
| `ops` | `ai_review` | MANAGED | 17 | No |
| `ops` | `run_metrics` | MANAGED | 13 | No |

### Dev — `job_offers_dev`

| Esquema | Tabla / vista | Tipo | Columnas | ¿Comentario de tabla? |
|---|---|---|---|---|
| `bronze` | `indeed` | MANAGED | 37 | No |
| `bronze` | `infojobs` | MANAGED | 28 | No |
| `bronze` | `linkedin` | MANAGED | 38 | No |
| `bronze` | `multi_site` | MANAGED | 46 | No |
| `silver` | `ai_description_extraction` | MANAGED | 14 | No |
| `silver` | `ai_offer_extraction` | MANAGED | 6 | No |
| `silver` | `companies_indeed` | MANAGED | 3 | No |
| `silver` | `companies_infojobs` | MANAGED | 1 | No |
| `silver` | `companies_linkedin` | MANAGED | 4 | No |
| `silver` | `companies_multi_site` | MANAGED | 1 | No |
| `silver` | `offers_indeed` | MANAGED | 31 | No |
| `silver` | `offers_infojobs` | MANAGED | 33 | No |
| `silver` | `offers_linkedin` | MANAGED | 33 | No |
| `silver` | `offers_multi_site` | MANAGED | 33 | No |
| `gold` | `companies_complete_catalog` | MANAGED | 7 | No |
| `gold` | `dim_calendar` | MANAGED | 14 | No |
| `gold` | `dim_currency` | MANAGED | 5 | No |
| `gold` | `dim_skill_list` | MANAGED | 2 | No |
| `gold` | `fact_offer_benefits` | MANAGED | 4 | No |
| `gold` | `fact_offer_certifications` | MANAGED | 4 | No |
| `gold` | `fact_offer_languages` | MANAGED | 5 | No |
| `gold` | `fact_offer_skills` | MANAGED | 2 | No |
| `gold` | `fact_offer_skills_ai` | MANAGED | 8 | No |
| `gold` | `fact_offers` | MANAGED | 48 | No |
| `gold` | `v_fact_offer_skills_all` | VIEW | 6 | No |
| `ops` | `ai_extraction_runs` | MANAGED | 25 | No |
| `ops` | `ai_extraction_versions` | MANAGED | 7 | No |
| `ops` | `run_metrics` | MANAGED | 13 | No |

## Diferencias dev vs prod

- **Objetos solo en prod (3; 39 columnas en total):**
  - `silver.linkedin_companies` (MANAGED, 5 columnas)
  - `gold.v_ai_review_sample` (VIEW, 17 columnas)
  - `ops.ai_review` (MANAGED, 17 columnas)
- **Objetos solo en dev:** ninguno.
- **Tablas compartidas:** mismo conjunto de nombres de columna, tipos y nulabilidad. Solo cambia el orden físico de columnas en `bronze.indeed` y `bronze.multi_site` (mismas columnas y tipos en distinto orden).
- **Comentarios de catálogo:** prod tiene `Pipeline de ofertas desde scrapers`; dev tiene `""` (vacío).
- **Comentarios de esquema:** en prod `bronze`, `silver` y `gold` tienen comentario descriptivo; en dev esos tres esquemas tienen `""` (vacío). `ops` no tiene comentario en ninguno de los dos.
- **Comentarios de tabla/columna:** 0 en ambos catálogos.
- **Tags:** ninguno en ninguno de los dos catálogos (catálogo, esquemas, tablas, columnas).

## Estado de `/Workspace/.assistant_workspace_instructions.md`

- `databricks workspace get-status /Workspace/.assistant_workspace_instructions.md --profile vs_code -o json` → código de salida 1: `Path (/Workspace/.assistant_workspace_instructions.md) doesn't exist.`
- `databricks workspace list /Workspace --profile vs_code -o json` → 3 entradas en la raíz del workspace; ninguna es `.assistant_workspace_instructions.md`.
- **Estado:** `[NO VERIFICADO]` — la CLI de solo lectura no encuentra el fichero (o no lo expone); con estos comandos no se puede distinguir si realmente no existe o si la API/CLI no muestra ese fichero oculto. No se crea ni se modifica nada. Lo confirma la persona en la UI (ver pendientes).

## Pendientes `[NO VERIFICADO]` (los aporta la persona)

- `[NO VERIFICADO]` **Allowance/budget y consumo actual de Genie Code** en Account Console (asignación gratuita mensual, consumo y control de coste).
- `[NO VERIFICADO]` **Partner-powered AI features y privacidad:** si están activadas en el workspace y qué política de privacidad aplica.
- `[NO VERIFICADO]` **Permiso para crear/editar `/Workspace/.assistant_workspace_instructions.md`** desde la UI y confirmación de si el fichero existe en el workspace.
- `[NO VERIFICADO]` **Diferido a T-08 (decisión de la persona, 2026-12-17):** spike de `AGENTS.md` en `sync.paths` del bundle y comprobación de que Genie Code lo descubre al abrir un notebook desplegado. No se ejecutó en T-01.
