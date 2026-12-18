# Línea base, inventario y spikes — T-01 (spec 016)

- **Fecha:** 2026-12-18
- **Rama / worktree:** `spec/016-genie-ontology` · `talent-market-lens-016` (base `1b64403`)
- **Perfil CLI:** `vs_code` (Databricks CLI v1.21.0)
- **Alcance:** línea base de `gold` en `job_offers` (prod) y `job_offers_dev` (dev); inventario del informe `Job_Offers_Dashboard.pbip` y del export `gold/pbi_export` (prod) y `gold/pbi_export_dev` (dev); 3 candidatos de dato para el vídeo; spikes de certificación, metric views, Genie Agents como código, dominios/Pages y compatibilidad del validador de la 015.
- **Coste:** **0 €** — solo lecturas CLI/API (`databricks ... --profile vs_code -o json`) y lectura local de los Parquet del export ya descargados en el directorio temporal; sin SQL en el warehouse, sin despertar el SQL warehouse, sin jobs, sin deploy, sin escrituras en Unity Catalog y sin dependencias nuevas.
- **Inventarios saneados:** `evidence/t01-inventory-prod.json` y `evidence/t01-inventory-dev.json` (solo nombres de objetos/columnas, tipos, nulabilidad, comentarios y tags; sin `owner`, `created_by`/`updated_by`, correos, IDs internos ni ubicaciones de almacenamiento).
- **Referencias medidas:** `databricks_notebooks/genie_ontology/benchmark/parity.json` (creado en T-01 con 33 KPIs y distribuciones de apoyo; lo finaliza T-03).

## 1. Estado del SQL warehouse

| Momento | Comando | Estado | Sesiones SQL |
|---|---|---|---|
| Antes de la investigación | `databricks warehouses list --profile vs_code -o json` | `STOPPED` (`num_clusters=0`) | 0 |
| Después de todas las lecturas | `databricks warehouses list --profile vs_code -o json` | `STOPPED` (`num_clusters=0`) | 0 |

- Único warehouse: `Serverless Starter Warehouse` (`2X-Small`, `PRO`), `STOPPED` antes y después.
- No se ejecutó SQL, ni se lanzaron jobs, ni se hizo deploy. El export PBI se leyó localmente desde el directorio temporal (sin subir ni escribir datos en el repo).
- **Coste:** 0 € (0 ventanas SQL, 0 runs, 0 tokens de IA).

## 2. Comandos ejecutados (solo lectura)

```text
databricks warehouses list --profile vs_code -o json                     # antes y después
databricks catalogs get job_offers --profile vs_code -o json
databricks catalogs get job_offers_dev --profile vs_code -o json
databricks schemas get job_offers.gold --profile vs_code -o json
databricks schemas get job_offers_dev.gold --profile vs_code -o json
databricks tables list job_offers gold --profile vs_code -o json
databricks tables list job_offers_dev gold --profile vs_code -o json
databricks entity-tag-assignments list catalogs job_offers --profile vs_code -o json
databricks entity-tag-assignments list schemas job_offers.gold --profile vs_code -o json
databricks entity-tag-assignments list tables <catalog>.gold.<table> --profile vs_code -o json
databricks entity-tag-assignments list columns <catalog>.gold.<table>.<column> --profile vs_code -o json
databricks tag-policies list-tag-policies --profile vs_code -o json
databricks tag-policies get-tag-policy system.certification_status --profile vs_code -o json
databricks genie list-spaces --profile vs_code -o json
databricks genie get-space|create-space|update-space --help
databricks bundle schema
databricks bundle generate genie-space --help
databricks domains list-domains --profile vs_code -o json
databricks api get "/api/2.0/domains" --profile vs_code
databricks api get "/api/2.0/knowledge/pages" --profile vs_code
databricks api get "/api/2.0/genie/agents?page_size=5" --profile vs_code
databricks current-user me --profile vs_code -o json                   # solo membresía de grupos, sin PII en evidencia
```

Además, análisis local offline con Python/duckdb/pandas sobre los Parquet del export temporal (`pbi_export`, `pbi_export_dev`) y sobre los TMDL/PBIR del pbip; sin llamadas de red ni credenciales.

## 3. Inventario saneado de `gold` (prod y dev)

### 3.1 Resumen

| Catálogo | Entorno | Esquema | Tablas | Vistas | Columnas | Tablas con comentario | Columnas con comentario | Tablas con tags | Columnas con tags | `system.certification_status` |
|---|---|---|---|---|---|---|---|---|---|---|
| `job_offers` | prod | `gold` | 12 | 2 | 122 | 12/12 | 122/122 | 12/12 | 122/122 | ausente (0 tablas, 0 columnas) |
| `job_offers_dev` | dev | `gold` | 11 | 1 | 105 | 11/11 | 105/105 | 11/11 | 105/105 | ausente (0 tablas, 0 columnas) |

- **Comentario de catálogo (ambos):** `Central analytical catalog for Talent Market Lens job offer data.`
- **Tags de catálogo (ambos):** `domain=job_offers`, `managed_by=talent-market-lens`.
- **Comentario y tags de `gold` (ambos):** comentario de la 015; `domain=job_offers`, `layer=gold`, `managed_by=talent-market-lens`.
- **Tags actuales en tablas/columnas:** solo los de la 015 (`layer`, `domain`, `managed_by`, `freshness` en tablas; `sensitivity` en columnas). Ningún tag `system.*` en ningún objeto; sin tags ajenos.

### 3.2 Verificación de la metadata de la 015 aplicada

Comparación offline de los inventarios vivos saneados contra `databricks_notebooks/catalog_metadata/metadata/{catalog,gold}.json`:

- **Prod (`job_offers`):** **0 diferencias** — catálogo, esquema `gold`, 12 tablas y 122 columnas coinciden exactamente en comentario y tags.
- **Dev (`job_offers_dev`):** **0 diferencias** salvo la ausencia esperada de `v_ai_review_sample`, declarada en `environment_exceptions` de `gold.json` para `dev` (`11` tablas / `105` columnas vivas). El resto de 11 tablas y 105 columnas coinciden en comentario y tags; catálogo y esquema también.
- **Certificación:** no existe ningún tag `system.certification_status` en catálogo, esquema, tablas/vistas ni columnas de `gold` en prod ni dev (pendiente de T-05/T-07).

### 3.3 Tablas y vistas de `gold`

Prod (`job_offers.gold`, 12 objetos, 122 columnas):

| Tabla / vista | Tipo | Columnas | Comentario | Tags |
|---|---|---|---|---|
| `companies_complete_catalog` | MANAGED | 7 | sí | `domain=job_offers`, `freshness=weekly`, `layer=gold`, `managed_by=talent-market-lens` |
| `dim_calendar` | MANAGED | 14 | sí | `domain=job_offers`, `freshness=weekly`, `layer=gold`, `managed_by=talent-market-lens` |
| `dim_currency` | MANAGED | 5 | sí | `domain=job_offers`, `freshness=static`, `layer=gold`, `managed_by=talent-market-lens` |
| `dim_skill_list` | MANAGED | 2 | sí | `domain=job_offers`, `freshness=static`, `layer=gold`, `managed_by=talent-market-lens` |
| `fact_offer_benefits` | MANAGED | 4 | sí | `domain=job_offers`, `freshness=weekly`, `layer=gold`, `managed_by=talent-market-lens` |
| `fact_offer_certifications` | MANAGED | 4 | sí | `domain=job_offers`, `freshness=weekly`, `layer=gold`, `managed_by=talent-market-lens` |
| `fact_offer_languages` | MANAGED | 5 | sí | `domain=job_offers`, `freshness=weekly`, `layer=gold`, `managed_by=talent-market-lens` |
| `fact_offer_skills` | MANAGED | 2 | sí | `domain=job_offers`, `freshness=weekly`, `layer=gold`, `managed_by=talent-market-lens` |
| `fact_offer_skills_ai` | MANAGED | 8 | sí | `domain=job_offers`, `freshness=weekly`, `layer=gold`, `managed_by=talent-market-lens` |
| `fact_offers` | MANAGED | 48 | sí | `domain=job_offers`, `freshness=weekly`, `layer=gold`, `managed_by=talent-market-lens` |
| `v_ai_review_sample` | VIEW | 17 | sí | `domain=job_offers`, `freshness=weekly`, `layer=gold`, `managed_by=talent-market-lens` |
| `v_fact_offer_skills_all` | VIEW | 6 | sí | `domain=job_offers`, `freshness=weekly`, `layer=gold`, `managed_by=talent-market-lens` |

Dev (`job_offers_dev.gold`, 11 objetos, 105 columnas): mismas 11 tablas/vistas que prod **sin** `v_ai_review_sample`; mismos tipos, comentarios y tags; `fact_offers` 48 columnas, `v_fact_offer_skills_all` 6 columnas (VIEW).

- El detalle completo de columnas (nombre, tipo, nulabilidad, comentario y tags) está en `evidence/t01-inventory-prod.json` y `evidence/t01-inventory-dev.json`.
- `fact_offers` no incluye `description_clean` en esta evidencia (solo su nombre/tipo/comentario/tags en el inventario saneado; ningún valor ni muestra de datos).

## 4. Inventario del informe `Job_Offers_Dashboard.pbip`

### 4.1 Modelo semántico (TMDL)

- **Tablas (18):** `Fact_Offers` (32 columnas: 31 base con `sourceColumn` —incluida `description_clean`— + `MapKey` calculada), `Fact_OfferSkills` (2), `Dim_Companies` (7), `Dim_Calendar` (14), `Dim_Currency` (5), `Dim_SkillList` (2), `Dim_Geo` (4, tabla calculada con 72 filas país/región/ciudad), `Dim_Country` (1, calculada), `Dim_EuropeCountries` (1, calculada), `Dim_RegionMap` (3), `Dim_Geo_Coords` (4), `MapFeature` (6), `MapFeatureBridge` (2), `Last_Update` (1, `FixedUtcNow()`), `Salary Min` (what-if, `GENERATESERIES(0, 200000, 1000)`), `Salary Max` (what-if, `GENERATESERIES(0, 2000000, 1000)`), `Geo Selection` (2, tabla calculada de selección→país) y `Metrics` (56 medidas). **Total 58 medidas** (56 en `Metrics` + `Valor de Salary Min` + `Valor de Salary Max`).
- **Columnas `ai_*`:** el export `fact_offers.parquet` tiene 50 columnas (31 base + 19 `ai_*`), pero el modelo semántico del pbip **no referencia ninguna columna `ai_*`** (31 columnas base en `Fact_Offers.tmdl` + `MapKey` calculada). Por tanto el dashboard no define KPIs de IA; las preguntas de benchmark de la categoría IA/tendencia deben calcularse directamente sobre `fact_offers.ai_*`/`ai_usage_type` del export, no por paridad con una medida del pbip.
- **Relaciones principales:** `Fact_Offers.company_name` → `Dim_Companies.company_name`; `Fact_OfferSkills.JobID` → `Fact_Offers.job_id`; `Fact_OfferSkills.Skill` → `Dim_SkillList.SkillName`; `Fact_Offers.GeoRegion` → `Dim_Geo.Region`; `Fact_Offers.GeoCountry` → `Dim_Country.Country`; `Geo Selection.Country` ↔ `Dim_Country.Country` (bidireccional); `Fact_Offers.posted_date` → `Dim_Calendar.Date`; `MapFeature.MapKey` ↔ `MapFeatureBridge.MapKey` y `MapFeatureBridge.job_id` ↔ `Fact_Offers.job_id` (bidireccional); `Fact_OfferSkills` → `Fact_Offers`/`Dim_SkillList` (filtro de skills).
- **What-if de salario:** `Salary Min` por defecto `0` (tabla 0..200 000, paso 1 000); `Salary Max` por defecto `20 000 000` en `Total Job Offers` (tabla 0..2 000 000, paso 1 000; el rango por defecto incluye todas las ofertas del export porque ninguna supera 20 M). No filtran `Fact_Offers` por sí mismos: solo se aplican dentro de las medidas que usan `SELECTEDVALUE('Salary Min'[Salary Min])`/`'Salary Max'[Salary Max]`.
- **Tabla `Geo Selection`:** selecciones `Europe` (países europeos + `Europe`), `Spain`, `Ireland`, `Netherlands`, `Switzerland`, `United States`; `Europe` incluye los países europeos y `GeoCountry='Europe'`.

### 4.2 Medidas (58)

- **Panorama/ofertas:** `Total Job Offers`, `Companies Hiring`, `Countries Hiring`, `Cities Hiring`, `Offers Last 7 Days`, `Offers Last 30 Days`, `Last Posting Date`, `Remote Offers`, `Hybrid Offers`, `Remote Share`, `Hybrid Share`, `On-site Share`, `Remote-Friendly Share`, `Share of Offers`.
- **Salario:** `Offers With Salary`, `Salary Disclosure Rate`, `Avg Min Salary EUR`, `Avg Max Salary EUR`, `Avg Mid Salary EUR`, `Median Min Salary EUR`, `Median Max Salary EUR`, `Median Mid Salary EUR`, `P25 Mid Salary EUR`, `P75 Mid Salary EUR`.
- **Skills:** `Skill Demand`, `Skill Share`, `Skill Median Salary EUR`, `Offers By Skill With Salary`.
- **Moneda, texto de filtros y mapa:** `Selected Currency Code`, `Selected Currency Rate`, `Selected Country`, `Show Offer`, `Selected Filters Text`, `Selected Filters Text Salary_Insights`, `Last Update Time`, `Countries Hiring Text`, `FilterText País`, `FilterText Región`, `FilterText Rol`, `FilterText Experiencia`, `FilterText Modalidad`, `FilterText Empleo`, `FilterText Empresa`, `FilterText Skill`, `FilterText Source`, `FilterText Salario Min`, `FilterText Salario Max`, `FilterText Geo`, `FilterText Ciudad`, `Geo - Unmapped Regions`, `Geo - Unmapped Countries`, `Geo - Coverage %`, `Geo - Country Offers`, `Geo - Map Value`, `Geo - Map Color`, `Geo - Show Map Feature`.
- **What-if:** `Valor de Salary Min` (`SELECTEDVALUE('Salary Min'[Salary Min])`), `Valor de Salary Max` (`SELECTEDVALUE('Salary Max'[Salary Max], 200000)`).

### 4.3 Definiciones DAX exactas de los KPIs candidatos

```dax
// Metrics.tmdl — Total Job Offers
Total Job Offers =
    VAR MinSeleccionado = SELECTEDVALUE('Salary Min'[Salary Min], 0)
    VAR MaxSeleccionado = SELECTEDVALUE('Salary Max'[Salary Max], 20000000)
    RETURN
        CALCULATE(
            COUNTROWS(Fact_Offers),
            FILTER(Fact_Offers,
                Fact_Offers[SalaryMaxAnnual_EUR] >= MinSeleccionado
                && Fact_Offers[SalaryMaxAnnual_EUR] <= MaxSeleccionado)
        )

// Companies Hiring (actualizada en 757afad: excluye nombres solo numéricos)
Companies Hiring =
    VAR ValidCompanies =
        FILTER(
            VALUES('Fact_Offers'[company_name]),
            VAR t = TRIM('Fact_Offers'[company_name])
            RETURN t <> "" && (ISERROR(VALUE(SUBSTITUTE(t, ".", ","))) || CONTAINSSTRING(t, " "))
        )
    RETURN COUNTROWS(ValidCompanies)

Countries Hiring = CALCULATE(DISTINCTCOUNT('Fact_Offers'[location_country]), TRIM('Fact_Offers'[location_country]) <> "")
Cities Hiring    = CALCULATE(DISTINCTCOUNT('Fact_Offers'[location_city]), TRIM('Fact_Offers'[location_city]) <> "")

// Offers Last 7/30 Days: ancla sin el what-if de salario
Offers Last 7 Days =
    VAR LastValid = CALCULATE(MAX('Fact_Offers'[posted_date]))
    RETURN CALCULATE([Total Job Offers], 'Fact_Offers'[posted_date] > LastValid - 7)
Offers Last 30 Days =
    VAR LastValid = CALCULATE(MAX('Fact_Offers'[posted_date]))
    RETURN CALCULATE([Total Job Offers], 'Fact_Offers'[posted_date] > LastValid - 30)

Remote Offers = CALCULATE([Total Job Offers], 'Fact_Offers'[WorkModeBucket] = "Remote")
Hybrid Offers = CALCULATE([Total Job Offers], 'Fact_Offers'[WorkModeBucket] = "Hybrid")
Remote Share  = DIVIDE([Remote Offers], [Total Job Offers])
Hybrid Share  = DIVIDE([Hybrid Offers], [Total Job Offers])
On-site Share = DIVIDE(CALCULATE([Total Job Offers], 'Fact_Offers'[WorkModeBucket] = "On-site"), [Total Job Offers])
Remote-Friendly Share = DIVIDE([Remote Offers] + [Hybrid Offers], [Total Job Offers])

Offers With Salary =
    CALCULATE([Total Job Offers],
        'Fact_Offers'[SalaryMidAnnual_EUR] > 0,
        'Fact_Offers'[SalaryMidAnnual_EUR] <= 1000000,
        'Fact_Offers'[SalaryMinAnnual_EUR] <= 'Fact_Offers'[SalaryMaxAnnual_EUR])
Salary Disclosure Rate = DIVIDE([Offers With Salary], [Total Job Offers])

Avg Mid Salary EUR =
    CALCULATE(AVERAGE('Fact_Offers'[SalaryMidAnnual_EUR]),
        'Fact_Offers'[SalaryMidAnnual_EUR] > 0, 'Fact_Offers'[SalaryMidAnnual_EUR] <= 1000000,
        'Fact_Offers'[SalaryMinAnnual_EUR] <= 'Fact_Offers'[SalaryMaxAnnual_EUR])
Median Mid Salary EUR =
    CALCULATE(MEDIAN('Fact_Offers'[SalaryMidAnnual_EUR]),
        'Fact_Offers'[SalaryMidAnnual_EUR] > 0, 'Fact_Offers'[SalaryMidAnnual_EUR] <= 1000000,
        'Fact_Offers'[SalaryMinAnnual_EUR] <= 'Fact_Offers'[SalaryMaxAnnual_EUR])
P25 Mid Salary EUR =
    CALCULATE(PERCENTILE.INC('Fact_Offers'[SalaryMidAnnual_EUR], 0.25),
        'Fact_Offers'[SalaryMidAnnual_EUR] > 0, 'Fact_Offers'[SalaryMidAnnual_EUR] <= 1000000,
        'Fact_Offers'[SalaryMinAnnual_EUR] <= 'Fact_Offers'[SalaryMaxAnnual_EUR])
P75 Mid Salary EUR =
    CALCULATE(PERCENTILE.INC('Fact_Offers'[SalaryMidAnnual_EUR], 0.75),
        'Fact_Offers'[SalaryMidAnnual_EUR] > 0, 'Fact_Offers'[SalaryMidAnnual_EUR] <= 1000000,
        'Fact_Offers'[SalaryMinAnnual_EUR] <= 'Fact_Offers'[SalaryMaxAnnual_EUR])

// Avg/Median Min y Max usan además:
//   'Fact_Offers'[SalaryMinAnnual_EUR] > 0 && <= 1000000
//   'Fact_Offers'[SalaryMaxAnnual_EUR] > 0 && <= 1000000
//   SalaryMinAnnual_EUR <= SalaryMaxAnnual_EUR

Skill Demand = CALCULATE(COUNTROWS('Fact_OfferSkills'), 'Dim_SkillList')
Skill Share  = DIVIDE([Skill Demand], CALCULATE([Total Job Offers], ALLSELECTED('Fact_Offers'), ALL('Dim_SkillList')))
Skill Median Salary EUR =
    CALCULATE(MEDIAN('Fact_Offers'[SalaryMidAnnual_EUR]),
        'Fact_OfferSkills', 'Dim_SkillList',
        'Fact_Offers'[SalaryMidAnnual_EUR] > 0, 'Fact_Offers'[SalaryMidAnnual_EUR] <= 1000000,
        'Fact_Offers'[SalaryMinAnnual_EUR] <= 'Fact_Offers'[SalaryMaxAnnual_EUR])
Offers By Skill With Salary =
    CALCULATE([Skill Demand],
        'Fact_Offers'[SalaryMidAnnual_EUR] > 0, 'Fact_Offers'[SalaryMidAnnual_EUR] <= 1000000,
        'Fact_Offers'[SalaryMinAnnual_EUR] <= 'Fact_Offers'[SalaryMaxAnnual_EUR])

// Show Offer (medida auxiliar usada como filtro Advanced sin condición serializada)
Show Offer =
    VAR MinSeleccionado = SELECTEDVALUE('Salary Min'[Salary Min], 0)
    VAR MaxSeleccionado = SELECTEDVALUE('Salary Max'[Salary Max], 999999)
    VAR MinOferta = MAX(Fact_Offers[SalaryMinAnnual_EUR])
    VAR MaxOferta = MAX(Fact_Offers[SalaryMaxAnnual_EUR])
    RETURN IF(MinOferta > 0 && MaxOferta > 0 && MinOferta <= MaxOferta && MaxOferta <= 1000000
              && MaxOferta >= MinSeleccionado && MinOferta <= MaxSeleccionado, 1, 0)
```

Notas de fidelidad (documentadas en `docs/dashboard/queries.js` y adoptadas para las referencias):
- DAX trata `BLANK` como 0 en comparaciones numéricas; el port público usa `COALESCE(..., 0)`.
- La colación `es-ES` del motor tabular es insensible a mayúsculas: el port público usa `LOWER(TRIM(...))` para `DISTINCTCOUNT` (no replica plegado de acentos). `Companies Hiring` además excluye nombres solo numéricos (`ISERROR(VALUE(SUBSTITUTE(t,".",",")))`); en el snapshot actual hay 31 nombres numéricos (520 filas).
- `DIVIDE(a, b)` se corresponde con `a * 1.0 / NULLIF(b, 0)`.
- PBIR no serializa la condición de algunos filtros `Advanced` sobre medidas: `Show Offer` en la tarjeta `Total Job Offers` de Market Pulse y los dos filtros de `Top Paying Skills` en Salary Insights (y `Geo - Show Map Feature` del mapa). El port público verificado contra capturas usa la definición de la medida sin condición efectiva para `Show Offer` (Total Job Offers = todas las ofertas bajo el rango de salario) y `Skill Demand >= 5` + mediana no nula para `Top Paying Skills`; T-03 lo documentará en las metric views/instrucciones.
- `Salary Insights` tiene contexto por defecto en el pbip: filtro de página `Dim_Geo[Country] IN (Ireland, Netherlands, Spain, Switzerland, United States)` (aplica por la relación `Fact_Offers.GeoRegion -> Dim_Geo.Region`) y el slicer avanzado `Geo Selection` con selección `Spain` (aplica `GeoCountry = 'Spain'` vía `Dim_Country`). El dashboard web público no aplica ese filtro de página y por defecto muestra todos los países.

### 4.4 Páginas del informe (5 páginas, 186 visuales)

| Página | Visuales | Contenido principal | Filtros / estado por defecto |
|---|---|---|---|
| **Market Pulse** | 46 | Tarjetas: Total Job Offers (etiqueta `Unique Job Postings`), Salary Disclosure Rate, Companies Hiring, Remote-Friendly Share, Selected Filters Text. Gráficos: Job Postings by Month (lineChart; `posted_date` diario, `Total Job Offers`), Top Companies (TopN 10, `company_name`), Top Roles (TopN 10, `role_category`), Experience Level (donut), tabla `Highest paid postings — Last 7 days` (título, empresa, país, `SalaryMidAnnual_EUR`, `posted_date`; sin volcar filas). | Tarjeta Total Job Offers con filtro `Show Offer` Advanced sin condición serializada; lineChart con `RelativeDate` `posted_date` en `(Now - 6 meses, Now]` y `posted_date_source = 'posted'`; tabla de 7 días con `RelativeDate` y `Show Offer`. Slicers (sin selección por defecto): Salary Min/Max, geografía (`Dim_Geo` Country/Region/City), `source_scraper`, `Dim_Companies.company_name`, `WorkModeBucket`, `experience_level`, `role_category`, `Dim_SkillList.SkillName`. |
| **Roles & Skills** | 40 | Scatter `Which skills combine market demand and high salary?` (`SkillName`, `SkillCategory`, `Skill Demand`, `Skill Share`, `Skill Median Salary EUR`); donut `Skill Demand by Category` (`SkillCategory`, `Skill Demand`); tabla `Skills Benchmark` (`SkillName`, `SkillCategory`, `Offers By Skill With Salary`, `Skill Demand`, `Skill Share`, `Skill Median Salary EUR`); barras `Median Salary by Skill Category` (`SkillCategory`, `Skill Median Salary EUR`). | Slicers (sin selección por defecto): Salary Min/Max, `role_category`, `experience_level`, `WorkModeBucket`, `Dim_Companies.company_name`, `Dim_SkillList.SkillName`, `source_scraper`, geografía. |
| **Salary Insights** | 47 | Tarjetas: Avg Mid Salary EUR, Median Mid Salary EUR, P25 Mid Salary EUR, P75 Mid Salary EUR, Salary Disclosure Rate, Selected Filters Text Salary_Insights. Gráficos: Avg Salary by Role Category (TopN 10, `Avg Mid Salary EUR`), Avg Salary by Work Mode (`Avg Mid Salary EUR`), tabla Top Paying Skills (`SkillName`, `Skill Median Salary EUR`, `Skill Demand`; TopN 15 + 2 filtros Advanced sin condición serializada), shapeMap `Geo - Map Value` por `MapFeature.MapKey` con `Geo - Show Map Feature`. | **Filtro de página** `Dim_Geo.Country IN (Ireland, Netherlands, Spain, Switzerland, United States)`. **Slicer avanzado `Geo Selection`** con selección por defecto `Spain` (`objects.general.filter` en `slicer_geo_.../visual.json`). Resto de slicers (Salary Min/Max, rol, experiencia, modalidad, empresa, skill, source, región) sin selección. |
| **Opportunity Explorer** | 37 | Tabla de ofertas individuales (título, empresa, país, ciudad, `WorkModeBucket`, `Median Min Salary EUR`, `posted_date`, `source_scraper`, `role_category`); tarjeta Selected Filters Text; sin tarjetas KPI. | Slicers (sin selección): Salary Min/Max, `role_category`, `experience_level`, `WorkModeBucket`, `Dim_Companies.company_name`, `Dim_SkillList.SkillName`, `source_scraper`, geografía. Las filas individuales no se reproducen en evidencia (privacidad). |
| **About & Methodology** | 16 | Tarjetas: Job Offers (`Total Job Offers`), Companies (`Companies Hiring`), Countries (`Countries Hiring`), Last 30 Days (`Offers Last 30 Days`), % with Salary (`Salary Disclosure Rate`), Remote-Friendly (`Remote-Friendly Share`). Gráficos: Job offers by source (`source_scraper`, `Total Job Offers`), Salary data quality (`salary_quality`), Posting date provenance (`posted_date_source`); tabla `Coverage & data quality by source` (`source_scraper`, `Total Job Offers`, `Companies Hiring`, `Salary Disclosure Rate`). Textos de metodología: normalización salarial anual (hora ×2080, día ×260, semana ×52, mes ×12), snapshot BCE `2026-09-04` en `Dim_Currency`, `salary_quality` (`ok`/`missing`/`unknown_period`/`invalid`/`outlier_review`), experiencia/modalidad clasificadas desde título y descripción, huecos marcados sin imputar. | Slicer de `source_scraper` (sin selección por defecto). |

No hay filtros a nivel de informe (`report.json` sin `filterConfig`). En total: 46 + 40 + 47 + 37 + 16 = **186 visuales**, coherente con el inventario del orquestador. Los nombres de empresas, títulos de ofertas y valores individuales no se vuelcan en la evidencia.

## 5. Valores de referencia medidos del export `gold/pbi_export` (prod)

- **Fuente:** `gold/pbi_export` (copia local temporal de solo lectura; 6 Parquet + `meta.json`), `data_date = 2026-12-16`, `generated_at = 2026-12-16T22:13:24Z`, `export_version = 1`, `mode = full`; filas: `fact_offers = 38 886`, `fact_offer_skills = 63 657`, `dim_skill_list = 95`, `dim_calendar = 2 987`, `dim_companies = 13 071`, `dim_currency = 19`.
- **Método:** cálculo local con duckdb/pandas replicando las medidas DAX de `Metrics.tmdl` y el port SQL verificado de `docs/dashboard/queries.js` (mismas definiciones y filtros; sin SQL warehouse). Detalle por KPI, `sql`, tolerancia y distribuciones de apoyo en `databricks_notebooks/genie_ontology/benchmark/parity.json`.

### 5.1 Contexto global (sin filtros; rango salarial what-if por defecto)

| KPI | Valor | Definición / filtro |
|---|---|---|
| Total Job Offers | **38 886** | `COUNT(*)` de `fact_offers` con `COALESCE(SalaryMaxAnnual_EUR,0) BETWEEN 0 AND 20000000` (ninguna oferta queda fuera del rango por defecto) |
| Companies Hiring | **13 069** | nombres distintos no vacíos excluyendo nombres solo numéricos (31 nombres / 520 filas excluidas; 13 100 distintos no vacíos antes de excluir) |
| Countries Hiring | **8** | `DISTINCTCOUNT(location_country)` sin vacíos |
| Cities Hiring | **3 666** | `DISTINCTCOUNT(LOWER(TRIM(location_city)))`; con mayúsculas exactas serían 3 676 (colación es-ES ≈ insensible a mayúsculas) |
| Offers Last 7 Days | **1 638** | `Total Job Offers` con `posted_date > MAX(posted_date) - 7 días` (`LastValid = 2026-12-16`) |
| Offers Last 30 Days | **7 903** | `Total Job Offers` con `posted_date > MAX(posted_date) - 30 días` |
| Remote Offers | **6 637** | `WorkModeBucket = 'Remote'` (17,0678 % = 17,1 %) |
| Hybrid Offers | **6 885** | `WorkModeBucket = 'Hybrid'` (17,7056 % = 17,7 %) |
| On-site Offers | **3 433** | `WorkModeBucket = 'On-site'` (8,8284 % = 8,8 %) |
| Remote-Friendly Share | **34,7734 %** (34,8 %) | `(Remote + Hybrid) / Total` = 13 522 / 38 886 |
| Offers With Salary | **11 433** | `Total Job Offers` con `SalaryMidAnnual_EUR > 0`, `<= 1 000 000`, `min <= max` |
| Salary Disclosure Rate | **29,4013 %** (29,4 %) | `Offers With Salary / Total Job Offers` |
| Avg Mid Salary EUR | **78 976,02 €** | `AVERAGE(SalaryMidAnnual_EUR)` con filtro de calidad mid (sin what-if de salario) |
| Median Mid Salary EUR | **70 250,00 €** | `MEDIAN(SalaryMidAnnual_EUR)` mismo filtro |
| P25 Mid Salary EUR | **48 073,00 €** | `PERCENTILE.INC(..., 0.25)` |
| P75 Mid Salary EUR | **99 259,59 €** | `PERCENTILE.INC(..., 0.75)` |
| Avg Min / Avg Max Salary EUR | **66 968,75 € / 90 983,29 €** | filtro de calidad min y max ambos en (0; 1 000 000] y `min <= max` |
| Median Min / Median Max Salary EUR | **59 572,36 € / 80 536,91 €** | mismo filtro |

### 5.2 Contexto por defecto de la página Salary Insights (pbip)

Filtro de página `Dim_Geo[Country] IN (5 países)` + `Geo Selection = Spain` (faithful; `GeoCountry='Spain'` y `GeoRegion` en las regiones de `Dim_Geo` de esos 5 países):

| KPI | Faithful pbip | Aproximación solo `GeoCountry='Spain'` |
|---|---|---|
| Total Job Offers | **9 891** | 10 973 |
| Offers With Salary | **1 701** | 1 736 |
| Salary Disclosure Rate | **17,20 %** | 15,82 % |
| Avg Mid Salary EUR | **33 275,47 €** | 33 453,54 € |
| Median Mid Salary EUR | **30 500,00 €** | 30 500,00 € |
| P25 / P75 Mid Salary EUR | **22 500,00 € / 39 500,00 €** | 22 500,00 € / 39 500,00 € |

El dashboard web público (`docs/dashboard`, por defecto todos los países) muestra los valores globales de 5.1; el pbip muestra los de 5.2 en Salary Insights. T-03 debe fijar qué contexto exponen las metric views (se propone exponer medidas globales con dimensión de país y documentar el contexto por defecto de cada página).

**Delta de esquema Gold vs export:** `job_offers.gold.fact_offers` tiene 48 columnas; `gold/pbi_export.fact_offers.parquet` tiene 50 (las mismas 48 + `GeoCountry` y `GeoRegion`, derivadas en `Prepare_PBI_Export.py`). `GeoCountry`/`GeoRegion` no existen en la tabla Gold: los valores de 5.2 y las distribuciones por `GeoCountry` se miden sobre el snapshot del export `gold/pbi_export` (en `parity.json`, `source_table = gold/pbi_export/fact_offers.parquet`, con la lista explícita de las 72 regiones de `Dim_Geo` usada en el filtro de página). El resto de KPIs usa columnas presentes en ambos esquemas.

### 5.3 Skills, roles, experiencia, fuentes y calidad (contexto global)

- **Top skills por `Skill Demand`** (`COUNTROWS(Fact_OfferSkills)` con skills del catálogo; puente con 63 657 filas = 63 657 pares `JobID+Skill` distintos, 38 074 filas con skill catalogada): Python **4 635** (11,92 %), SQL **4 210** (10,83 %), Azure **2 583** (6,64 %), Excel **2 211** (5,69 %), Power BI **2 138** (5,50 %), AWS 1 946, CI/CD 1 927, Machine Learning 1 639, ETL 1 218, R 1 196.
- **Demanda por categoría de skill** (pares oferta-skill del catálogo, `COUNTROWS(Fact_OfferSkills)` por `SkillCategory`): Programming Languages 11 427 (30,01 %), Cloud & DevOps 10 836 (28,46 %), Data & AI 8 803 (23,12 %), BI & Analytics 5 550 (14,58 %), ERP & Platforms 1 451 (3,81 %), Frameworks & Web 6 (0,02 %), Methods & Practices 1 (0,003 %).
- **Skill Median Salary EUR (top por mediana)**: PyTorch **109 447,60 €** (174 ofertas con salario), NLP 107 554,64 €, TensorFlow 107 554,64 €, Deep Learning 100 886,25 €, Statistics 89 556,87 €; Python 75 000,00 €. Mediana por categoría: Data & AI 77 286 €, Cloud & DevOps 73 278 €, Programming Languages 71 472 €, BI & Analytics 63 444 €, Frameworks & Web 61 000 €, Methods & Practices 60 942 €, ERP & Platforms 53 000 €.
- **Roles (`role_category`, Total Job Offers):** Other 17 434 (44,83 %), Data Analyst & BI 7 099 (18,26 %), Machine Learning & AI 5 332 (13,71 %), Data Engineer 4 140 (10,65 %), Data (Other) 2 813 (7,23 %), Data Scientist 1 714 (4,41 %), Analytics Engineer 354 (0,91 %).
- **Experiencia:** Unknown 23 496, Mid-Senior 6 137, Senior 5 295, Junior 1 727, Intern 1 150, Executive 1 081.
- **Fuentes (`source_scraper`):** Linkedin 15 360, glassdoor 7 819, jobs_ch 3 985, Indeed 3 720, infojobs 3 650, nvb 2 066, irishjobs 1 912, stepstone_nl 190, devitjobs 184.
- **`salary_quality`:** missing 23 091, ok 11 637, unknown_period 3 978, invalid 143, outlier_review 37.
- **`posted_date_source`:** posted 34 730, scraped 4 156.
- **`GeoCountry`:** Spain 10 973, Ireland 7 802, Netherlands 7 543, Switzerland 6 116, United States 5 738, `(Not specified)` 507, Europe 205, Austria 1, Germany 1 (suma = 38 886).
- **Cobertura IA en el export (observación para T-09):** solo **62** ofertas en prod tienen `ai_prompt_version = v6` (extraídas el 2026-12-16; `ai_uses_ai = true` en 36, `NULL` en 38 850; `ai_confidence`: medium 29, low 28, high 4); en dev hay 6 ofertas extraídas. El pbip no mide columnas `ai_*`. Las preguntas de benchmark de IA/tendencia deben formularse con cuidado (NULL = sin extracción/abstención, no `false`).

### 5.4 Diferencia con dev (`gold/pbi_export_dev`)

`data_date = 2026-12-16`, `generated_at = 2026-12-16T18:28:23Z`; `fact_offers = 38 863` (23 menos), `fact_offer_skills = 63 664` (+7), `dim_skill_list = 95`. Valores clave: Total 38 863; Companies Hiring 13 069 (igual); Countries 8; Cities 3 652; Last 7/30 días 1 638 / 7 903 (iguales); Remote/Hybrid/On-site 6 631 / 6 887 / 3 434; Remote-Friendly 34,78 %; Offers With Salary 11 432; Salary Disclosure Rate 29,42 %; Avg Mid 78 977,42 €; Median Mid 70 231 €; P25 48 094,98 €; P75 99 268,31 €; Salary Insights Spain (faithful) 9 891 / 1 701 / 17,20 % / 33 275,47 € / 30 500 € / 22 500 € / 39 500 € (iguales); top skill Python 4 635 (igual), SQL 4 211. Dev sirve para ensayar el agente; la paridad de referencia es prod.

## 6. 3 candidatos de dato concreto para el vídeo

> **Decisión posterior de la persona (2026-12-18):** estos 3 candidatos
> **quedan descartados como dato del vídeo**; pueden usarse solo como prueba o
> humo. El vídeo debe mostrar una pregunta natural que **relacione varias
> tablas** y que **no sea un KPI existente del informe/dashboard**, a diseñar y
> aprobar antes de T-10 (ver `spec.md` RF-13, `tasks.md` T-10 y
> `convergence.md`).

Valores medidos en el snapshot prod `data_date 2026-12-16`; todos están presentes en el dashboard público y en el pbip, son agregados sin PII y contrastables. **Todos cambian con el job semanal**: en T-10 (ventana #3) hay que re-medir el valor contra el dashboard/export del momento y actualizar `benchmark/parity.json` antes de grabar (si no, el valor esperado quedaría desfasado).

| # | Candidato | Valor exacto (data_date 2026-12-16) | Definición SQL / filtro | Dónde se ve | Por qué es estable |
|---|---|---|---|---|---|
| **C1** | **Total Job Offers** (Unique Job Postings) | **38 886 ofertas** | `SELECT COUNT(*) FROM job_offers.gold.fact_offers WHERE COALESCE(SalaryMaxAnnual_EUR,0) BETWEEN 0 AND 20000000` (DAX `Total Job Offers`, what-if por defecto 0..20 000 000) | Market Pulse (tarjeta) y About & Methodology (`Job Offers`); dashboard web público (Market Pulse) | Recuento exacto y sin ambigüedad de filtro; DAX y export coinciden; el what-if por defecto incluye todas las ofertas. Cambia solo con la carga semanal (re-medir en T-10). |
| **C2** | **Remote-Friendly Share** | **34,77 %** (34,8 %; 13 522 de 38 886 = Remote 6 637 + Hybrid 6 885) | `100.0 * COUNT(*) FILTER (WHERE WorkModeBucket IN ('Remote','Hybrid')) / COUNT(*)` sobre `fact_offers` con `COALESCE(SalaryMaxAnnual_EUR,0) BETWEEN 0 AND 20000000` (DAX `Remote-Friendly Share`) | Market Pulse y About & Methodology (`Remote-Friendly`); dashboard web público | Porcentaje global sin filtro de página ni de país; definición única en ambos dashboards; tolerancia ±0,1 pp; deriva semanal pequeña. |
| **C3** | **Skill más demandada: Python** | **4 635 ofertas** (11,92 % de 38 886; mediana salarial de Python 75 000 €) | `SELECT COUNT(*) FROM fact_offer_skills fs JOIN dim_skill_list s ON s.SkillName = fs.Skill WHERE s.SkillName = 'Python'` (DAX `Skill Demand`; el puente no tiene pares `JobID+Skill` duplicados) | Roles & Skills: tabla `Skills Benchmark` (demanda y cuota) y scatter; dashboard web público (Roles & Skills) | Skill de catálogo estable; Python lidera con 425 ofertas de margen sobre SQL (4 210), por lo que el ranking no es frágil; recuento exacto y sin nombres de empresas ni títulos. |

Alternativas medidas por si la persona prefiere otro enfoque: `Companies Hiring` = 13 069; `Salary Disclosure Rate` global = 29,40 % (11 433 / 38 886); `Median Mid Salary EUR` global = 70 250 € (ojo: en el pbip la página Salary Insights está filtrada por defecto a España y muestra 30 500 €; el dashboard web muestra el global). Los prompts sugeridos (ES/EN) y el guion se preparan en T-10.

## 7. Resultados de los spikes

### 7.1 (a) Permiso `ASSIGN` y vía de asignación de `system.certification_status`

- **Verificado (lectura CLI):** el tag gobernado de sistema `system.certification_status` existe en el account: `tag-policies list-tag-policies --profile vs_code -o json` lo devuelve y `tag-policies get-tag-policy system.certification_status` confirma valores permitidos `certified` y `deprecated` y descripción de calidad/ciclo de vida. (No se registran IDs de política/account.)
- **Requisitos documentados (docs oficiales `manage-permissions`, `certify-deprecate-data`, `database-objects/tags`):** para asignar un tag gobernado se necesita `APPLY TAG` sobre el objeto (o ser owner) + `USE SCHEMA` + `USE CATALOG`, y además permiso `ASSIGN` (o `MANAGE`) sobre la política del tag. Los account admins tienen `CREATE`, `MANAGE` y `ASSIGN` a nivel de account por defecto; los workspace admins tienen `CREATE` por defecto (puede revocarse), pero **no** `ASSIGN` automáticamente. `databricks entity-tag-assignments create --help` lo corrobora. La asignación puede hacerse por **UI** (Catalog Explorer → Assign certification) o por **SQL**:
  ```sql
  SET TAG ON TABLE <catalog>.<schema>.<tabla_o_vista> `system.certification_status` = `certified`;
  ```
  (`SET TAG` aplica a DBR 16.1+; el clúster de job es 17.3.x; `SET TAG` falla si la clave ya existe, por lo que el diff idempotente debe consultar antes `information_schema.table_tags`/`column_tags`). También existe la API de asignación de tags (`entity-tag-assignments`), usada por la 015 para tags no gobernados; para tags de sistema requiere el mismo `ASSIGN`.
- **Estado del permiso:** el usuario del perfil pertenece directamente al grupo `admins` del workspace (`current-user me`; sin incluir correo ni nombre en evidencia). Ser account admin no es verificable con el perfil de workspace: la consulta de permisos de tag policies vive en la **Account Access Control Proxy API** (`GET /api/2.0/preview/accounts/access-control/rule-sets` con `name=accounts/<ACCOUNT_ID>/tagPolicies/<TAG_POLICY_ID>/ruleSets/default`, CLI `databricks account access-control get-rule-set`), que requiere perfil de account/account id; no se usó ni se expuso. **`ASSIGN` queda `[NO VERIFICADO]`**.
- **Pendiente para la persona:** confirmar si el usuario es account admin o, si no, conceder `ASSIGN` sobre `system.certification_status` al usuario/grupo en **Catalog → Govern → Governed Tags → system.certification_status → Permissions** (o aportar perfil de account para comprobarlo). Si falta, RF-5 se bloquea y se avisa según la spec; no se sustituye por un tag propio sin aprobación.
- **Vía propuesta para T-04/T-05:** el job `genie_ontology` lee tags vivos con Spark SQL (`information_schema.table_tags`/`column_tags`, patrón ya usado por `catalog_metadata/state.py`) y aplica solo lo que falta con `SET TAG ON TABLE <relación>` poniendo la clave `system.certification_status` y el valor `certified` entre backticks (como en el ejemplo SQL anterior), en el clúster (sin SQL warehouse); la sintaxis exacta sobre una **metric view** (`TABLE` vs `VIEW`) y la ejecución real quedan `[NO VERIFICADO]` hasta T-05. No se asigna nada en T-01.

### 7.2 (b) Metric views: sintaxis, versión y soporte

- **Sintaxis verificada en docs oficiales (create / yaml-reference / manage):**
  - Crear/reemplazar: `CREATE OR REPLACE VIEW <catalog>.<schema>.<nombre> WITH METRICS LANGUAGE YAML AS $$ <YAML> $$`; actualizar: `ALTER VIEW <catalog>.<schema>.<nombre> AS $$ <YAML completo> $$` (reemplazo total del YAML).
  - YAML `version: 1.1`: `source` (tabla/vista/métrica/consulta con nombre de 3 partes), `comment`, `filter`, `joins` (many-to-one; snowflake anidado), `fields`/`dimensions`, `measures` con funciones de agregación y `FILTER (WHERE ...)`; metadatos de agente por campo/medida: `display_name`, `comment`, `synonyms` (máx. 10 por campo/medida, 255 caracteres cada uno), `format` (`number`/`currency`/`percentage`/`byte`/`date`/`date_time` con `decimal_places`, `currency_code`, `hide_group_separator`, `abbreviation`, etc.).
  - Permisos de creación: `SELECT` en el origen, `CREATE TABLE` + `USE SCHEMA` en el esquema destino, `USE CATALOG`, y compute DBR 17.3+.
- **Compatibilidad de versión:** metric views introducidas en DBR **16.4+**; metadatos de agente (`display_name`, sinónimos, formato), joins snowflake y materialización requieren DBR **17.3** + YAML **1.1** (tabla oficial de feature availability). El clúster de job del proyecto (`resources/*.job.yml`) es `17.3.x-scala2.13` (single-node `Standard_D4ds_v4`), por lo que **por documentación es compatible**. Funciones que requieren >17.3 y que T-03 debe evitar: wildcards (18.2), parámetros (18.2), joins one-to-many (18.1), `offset`/`inclusive`/`exclusive` en ventanas (18.1), LOD/`partition` y relaciones entre metric views / user joins (19), `refresh_policy` de materialización (18 LTS), nombres derivados (19). La ejecución real de `CREATE/ALTER VIEW ... WITH METRICS` en el clúster del job queda **`[NO VERIFICADO]`** hasta T-05 (prohibido ejecutar SQL en T-01).
- **Lectura/diff de definiciones vivas (docs):** `DESCRIBE TABLE EXTENDED <full_name> AS JSON` devuelve `type=METRIC_VIEW`, `language=YAML`, `view_text` con el YAML completo y columnas con `is_measure` (DBR 16.2+); `SHOW CREATE TABLE <full_name>` devuelve `CREATE VIEW ... WITH METRICS LANGUAGE YAML AS ...`. Las metric views no saldrían en `SHOW VIEWS`; su visibilidad exacta en `information_schema.tables` (table_type `METRIC_VIEW`) queda `[NO VERIFICADO]` hasta T-05. Esto permite diff idempotente sin SQL warehouse en T-04.
- **Uso desde Genie Agent:** `serialized_space.data_sources.metric_views` admite metric views con `identifier` de 3 partes; los sinónimos/display names de sus metadatos se importan automáticamente en Genie (docs `agent-metadata`). Certificación: `system.certification_status` está soportado en metric views según la lista oficial de objetos certificables.

### 7.3 (c) Genie Agents como código y límite de objetos

- **CLI v1.21.0 y API REST:** `databricks genie list-spaces` devolvió `{}` (no hay espacios/agentes). Comandos disponibles: `get-space SPACE_ID --include-serialized-space`, `create-space WAREHOUSE_ID SERIALIZED_SPACE [--title --description --parent-path --json]`, `update-space SPACE_ID [--serialized-space --warehouse-id --title --description --etag --parent-path --json]`, `trash-space`. REST equivalente `GET/POST /api/2.0/genie/spaces`, `GET/PATCH/DELETE /api/2.0/genie/spaces/{space_id}` (GA). `GET /api/2.0/genie/agents?page_size=5` devolvió `{}`.
- **Bundle como código:** `databricks bundle schema` (v1.21.0) incluye el recurso `resources.genie_spaces.<key>` con `warehouse_id` (obligatorio), `title`, `description`, `parent_path`, `serialized_space` o `file_path` (`.geniespace.json`, con precedencia), `permissions` y `lifecycle`; requiere el motor **direct** (por defecto en CLI ≥1.20; el proyecto ya está en direct porque Terraform se eliminó en 1.20). Export/round-trip: `databricks bundle generate genie-space --existing-id <id> --key <key>` y `get-space --include-serialized-space`. La documentación de recursos incluye el ejemplo con `bundle.engine: direct` y `.geniespace.json`.
- **`serialized_space` versión 2 (esquema verificado en docs `conversation-api`):**
  - `config.sample_questions[]` (`id` + `question` array de strings).
  - `data_sources.tables[]` y `data_sources.metric_views[]` (misma forma: `identifier` de 3 partes, `description` array, `column_configs[]` con `column_name`, `description`, `synonyms`, `enable_format_assistance`, `enable_entity_matching`, `exclude`). **Las metric views se declaran en `data_sources.metric_views` y están soportadas.**
  - `instructions.text_instructions[]` (máx. **1** elemento; `id`, `content` array), `example_question_sqls[]` (`question`, `sql`, opcionales `parameters`, `usage_guidance`), `sql_functions[]`, `join_specs[]` (`left`/`right` con `identifier`+`alias`; `sql` con exactamente 2 elementos: condición con alias entre backticks y anotación `--rt=FROM_RELATIONSHIP_TYPE_MANY_TO_ONE--`), `sql_snippets.{filters,expressions,measures}[]` (`id`, `sql`, `alias` en measures/expressions, `display_name`, `synonyms`, `instruction`).
  - `benchmarks.questions[]` (`id`, `question`, `answer` con `format: SQL` y `content`).
  - Reglas: IDs hex de 32 caracteres en minúscula y únicos; arrays pre-ordenados por `id`/`identifier`; strings ≤ 25 000 caracteres; arrays ≤ 10 000 elementos; identificadores de 3 partes; SQL de snippets no vacío; `text_instructions` máx. 1; JSON serializado como string en la API (límite de tamaño 3,5 MB según fuente secundaria, no crítico).
- **API estructurada nueva:** `/api/2.0/genie/agents` + recurso bundle `genie_agents` (definición `definition` sin escape) requieren CLI **≥ 1.29.0** (instalada 1.21.0) y su `definition.resources` documentada lista `tables`, `volumes`, `mcp_connections`, `sql_functions` **sin `metric_views`**; por tanto para el agente basado en metric views se usa `genie_spaces` + `serialized_space` v2.
- **Límite de objetos — confirmado:** la página oficial de *Resource limits* (actualizada 2026-12-15) dice **Genie Agents — Tables, views, or metric views per space — 50 — Genie Agent — Fixed: No** (ampliable); la guía de buenas prácticas confirma "up to 50 tables, views, or metric views". **Las metric views cuentan** dentro de esos 50 objetos. Límites relacionados: 200 000 conversaciones/agente, 10 000 mensajes/conversación, 100 instrucciones/espacio, 1 `text_instruction`; una fuente no oficial (skill de GitHub) menciona 30 tablas, pero la doc oficial vigente fija 50. El plan previsto (≤ 12 tablas/vistas gold expuestas + 5–8 metric views ≈ 20 objetos) queda holgadamente dentro del límite.
- **Requisitos/coste:** crear/actualizar requiere entitlement Databricks SQL, `CAN USE` en warehouse pro/serverless, `SELECT` en los objetos, `CAN EDIT` para actualizar; el workspace tiene `Serverless Starter Warehouse` (2X-Small, PRO) y el usuario es admin (creación real **`[NO VERIFICADO]`** hasta T-06). Crear/actualizar/exportar el agente no ejecuta consultas (coste 0 €); preguntar a Genie ejecuta SQL en el warehouse y despierta el warehouse (cuenta en las ventanas SQL #1–#3).
- **Conclusión:** la configuración del agente **sí puede versionarse como código** (`.geniespace.json` generado desde `agents/` por catálogo + recurso `genie_spaces` o CLI `genie create-space/update-space`, con export de respaldo vía `get-space --include-serialized-space`/`bundle generate genie-space`); no hace falta el fallback de configuración manual UI, aunque se documentará el paso manual en RUNBOOK.

### 7.4 (d) Dominios y Pages de Unity Catalog

- **Dominios:** API REST `GET/POST /api/2.0/domains` y `GET/PATCH/DELETE /api/2.0/{name=domains/*}` (Public Preview); CLI `databricks domains list-domains|create-domain|update-domain|delete-domain` (Beta). `list-domains` y `GET /api/2.0/domains` devuelven **solo** el dominio gestionado por Databricks `General` (`tag_key = system.general_domain`, `effective_draft = false`); **no hay dominios propios** en el account. Crear un dominio exige `tag_key` de una **política de tag gobernado existente** (`tag_key` inmutable): T-06 debe crear antes un tag gobernado (`tag-policies create-tag-policy` o SQL `CREATE GOVERNED TAG`) y luego el dominio. Permisos: `MANAGE DISCOVER` a nivel account (account admins y workspace admins lo tienen por defecto) o `MANAGE DOMAIN`; el usuario está en `admins` del workspace, pero la escritura real queda **`[NO VERIFICADO]`** hasta T-06. Los dominios son **account-level** (afectan a todo el account, no a un workspace); la API/Terraform no soportan display names ni subdominios (estos solo por UI de Manage Discover).
- **Pages:** API REST GA `/api/2.0/knowledge/pages` (`GET` list, `POST` create con `request_id` opcional idempotente, `GET`/`PATCH` con `update_mask`/`DELETE`). `GET /api/2.0/knowledge/pages` devolvió `{}` (**no hay Pages**). Campos: `domain` (`domains/{id}`, obligatorio), `display_name` (obligatorio), `body` Markdown, `synonyms` (≤ 50), `description`, `state` (`DRAFT`/`PUBLISHED`), `owner_ids`. Publicar requiere Page Manager o Domain Admin; crear borrador propio no. Una Page pertenece a un dominio, así que T-06 necesita primero dominio. Certificación de Page: por UI de curator (`system.certification_status`); vía API no verificada. Restricción de compliance profile no verificada (no bloquea).
- **Conclusión:** dominios y Pages **están disponibles** por REST API en el workspace (lecturas OK; sin objetos propios aún); la aplicación idempotente requiere crear tag gobernado + dominio + Pages por REST/CLI y comprobar permisos de escritura en T-06. Si la escritura fallara, se documenta la desviación aprobada en `convergence.md`/RUNBOOK. Por ser account-level, conviene que la persona confirme el alcance antes de T-06 (anotado en pendientes).

### 7.5 (e) Compatibilidad del validador de la 015 con tags `system.*`

Análisis offline de `databricks_notebooks/catalog_metadata/{model,validate,ddl}.py`:

- `model.ALLOWED_TAG_KEYS = ("layer", "domain", "sensitivity", "freshness", "managed_by")`: **no** admite `system.*` en los JSON de la 015. `validate._check_tags` rechaza cualquier clave deseada fuera de `ALLOWED_TAG_KEYS` ("tag desconocido"). No procede añadir `system.certification_status` a `catalog.json`/`gold.json`.
- `validate.validate_metadata` valida la metadata deseada y la cobertura de nombres de tablas/columnas del inventario; **no** valida las claves de los tags vivos del inventario, por lo que un tag de sistema añadido en vivo no rompe `validate` ni `ddl --dry-run`.
- `ddl._changed_tags` emite `SET TAGS` solo para claves declaradas cuyo valor cambia; no emite `UNSET TAGS`/`UNSET TAG ON TABLE` para tags no declarados (la única excepción es `UNSET TAG ON COLUMN` + `SET TAG ON COLUMN` inmediatamente antes de reemplazar un tag **declarado** en una columna de vista). Por tanto el DDL de la 015 **no borra** la certificación de sistema.
- `ddl._is_view` ya reconoce `METRIC_VIEW` como vista (aunque la 015 no declara metric views).
- **Conclusión:** confirmado que la certificación debe vivir en un `certification.json` propio y aplicarse con el job `genie_ontology`; **no se extiende el validador de la 015**. El patrón de lectura de estado vivo de `catalog_metadata/state.py` (`information_schema.table_tags`/`column_tags` en el clúster del job) es reutilizable por `genie_ontology` para el diff idempotente.

## 8. Pendientes para la persona y decisiones propuestas para T-02

### Pendientes para la persona

- [ ] **Permiso `ASSIGN` sobre `system.certification_status`** (`[NO VERIFICADO]`): confirmar si el usuario es account admin o conceder `ASSIGN` al usuario/grupo en Catalog → Govern → Governed Tags → system.certification_status → Permissions (o aportar perfil de account para consultar el rule set). Sin `ASSIGN`, RF-5 se bloquea.
- [x] ~~**Elegir el dato concreto del vídeo** entre los 3 candidatos de la sección 6~~ — **descartado por decisión de la persona (2026-12-18):** los 3 candidatos solo valen como prueba/humo; el vídeo usará una pregunta natural no-KPI que relacione varias tablas, a diseñar y aprobar antes de T-10.
- [x] **Pages aprobadas (decisión 2026-12-18):** se incluirán **3 Pages** de Unity Catalog en el proyecto para demostrar más contexto (documentación/contexto de negocio y recetas para usuarios; no sustituyen las relaciones técnicas de metric views/joins del agente); contenido a cerrar en `ontology/pages/*.json` antes de T-06 y aplicación REST en dev (T-06) y prod (T-08), coste 0 €; permisos de escritura `[NO VERIFICADO]` hasta T-06.
- [ ] **Dominio:** sigue pendiente de explicar su beneficio y obtener aprobación de la persona (decisión 2026-12-18): es account-level y requiere crear antes un tag gobernado propio; si no se aprueba o falla la escritura, desviación aprobada en `convergence.md` sin bloquear las Pages.
- [x] ~~**Estrategia de vigencia de `parity.json`**~~: `parity.json` queda finalizado en T-03 con `data_date: 2026-12-16`; el contraste/refresco contra el export del mismo `data_date` antes de T-05/T-07/T-09/T-10 se mantiene como riesgo/regla del plan.
- [ ] **`[NO VERIFICADO]`** factura real DBU/Azure, allowance/consumo/facturación de Genie Agent (0 cargos en T-01) y política de privacidad de Genie/partner-powered AI (heredados de 015).

### Decisiones propuestas para T-02 (y T-03/T-04)

1. **Formato de configuración:** JSON estructurado como fuente de verdad + render determinista de YAML 1.1 para metric views (sin PyYAML ni dependencias nuevas); versionar/validar el YAML renderizado; usar `fields` (o `dimensions`, ambos aceptados) y evitar features > DBR 17.3 (sin wildcards, parámetros, one-to-many, LOD, `offset`/modificadores de ventana ni relaciones).
2. **Layout de `genie_ontology/`:** `metric_views/`, `certification.json`, `ontology/{domains,pages}`, `agents/` (fuente única parametrizada por `${var.catalog}` + `.geniespace.json` renderizado por entorno), `benchmark/{parity.json,questions.json}`, módulo puro + CLI (`validate`, `ddl --dry-run`, `convergence`, `parity`, `agents`).
3. **Certificación:** `certification.json` con tablas gold expuestas + todas las metric views; aplicar con `SET TAG ON TABLE ...` (clave `system.certification_status` y valor `certified` entre backticks) en el job (clúster, DBR 17.3) tras diff con `information_schema.table_tags`; validar sintaxis sobre metric view en T-05; bloqueo si falta `ASSIGN`.
4. **Metric views:** 5–8 views sobre `gold.fact_offers` (+ `fact_offer_skills`/`dim_skill_list` como joins/dimensiones si T-03 lo necesita) con metadatos de agente bilingües ES/EN; leer definición viva con `DESCRIBE TABLE EXTENDED ... AS JSON` (`view_text`) o `SHOW CREATE TABLE` para diff idempotente; sin SQL warehouse. Decidir en T-03 el contexto de Salary Insights (pbip España + filtro 5 países vs global del dashboard web) y documentar la aproximación.
5. **Genie Agent como código:** `resources.genie_spaces.<dev|prod>` con `warehouse_id` del warehouse existente (2X-Small, sin despertarlo al desplegar), `file_path` a `.geniespace.json` renderizado (serialized_space v2 con `data_sources.metric_views` + `tables`, `text_instructions`, `example_question_sqls`, `join_specs`, `sql_snippets`, `sample_questions`; IDs hex 32 y arrays ordenados); alternativa/complemento CLI `genie create-space/update-space` y export con `get-space --include-serialized-space`/`bundle generate genie-space`. Mantener `agents/export/` solo como evidencia/respaldo.
6. **Dominios/Pages:** aplicar por REST API (`/api/2.0/domains` y `/api/2.0/knowledge/pages`) desde CLI/orquestador o desde el wrapper del job si el token de contexto lo permite; crear primero tag gobernado + dominio; si la escritura no está permitida, desviación aprobada y pasos UI en RUNBOOK.
7. **Benchmark IA/tendencia:** el pbip no mide `ai_*` y la cobertura IA del export es baja (62 ofertas prod / 6 dev al 2026-12-16); formular las preguntas de IA con definiciones explícitas sobre `fact_offers.ai_*` (`NULL` ≠ `false`) y calcular el esperado directamente del export, no de una medida del dashboard.
8. **Paridad:** `parity.json` incluye `data_date`, `sql`/filtros, valor, unidad y tolerancia; el contraste debe usar el mismo snapshot o refrescar la referencia; los valores de T-01 son la línea base (`data_date 2026-12-16`).

## 9. Privacidad

- Esta evidencia y `benchmark/parity.json` no contienen secretos, SAS, tokens, correos, `owner`, `created_by`/`updated_by`, IDs internos, ubicaciones de almacenamiento ni valores de `description_clean`.
- Los inventarios saneados no incluyen filas de datos ni nombres de empresas/títulos de ofertas; las referencias del benchmark son agregados del dashboard público.
- Escaneo local de patrones de privacidad (correo, UUID/hex largo, tokens/SAS, teléfono, URL con credenciales) sobre `evidence/t01-inventory-*.json`, esta evidencia y `benchmark/parity.json`: 0 coincidencias.
