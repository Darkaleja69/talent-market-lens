# Data sources and input/output contract

Reference document for the sources feeding the Medallion pipeline. It is aligned
with the **current versions** of the notebooks in `databricks_notebooks/` (not
with older repository documentation).

---

## 1. Overview

```
Local scraper (PC)            ADLS Gen2            Delta (Unity Catalog)
─────────────────             ─────────            ─────────────────────
indeed_jobs_scraper      ─┐
linkedin_jobs_scraper    ─┤   landing/<source>/    bronze.<source>
infojobs_jobs_scraper    ─┼─▶  (*.parquet)      ─▶  (Auto Loader,
multi_site_job_scraper   ─┘                         append + mergeSchema)
                                                    │
                                                    ▼
                                              silver.offers_<source>
                                              silver.companies_<source>
                                              (enrich + normalize + dedup)
                                                    │
                                                    ▼
                                              gold.fact_offers
                                              gold.fact_offer_skills
                                              gold.dim_currency
                                              gold.dim_skill_list
                                              gold.dim_calendar
                                              gold.companies_complete_catalog
```

- **One Bronze table per source** (`job_offers.bronze.{source}`), incremental
  ingestion with Auto Loader (`cloudFiles`), Parquet input, Delta output,
  `mergeSchema` and `trigger(availableNow=True)`.
- **One Silver notebook per source** (`silver_<source>.ipynb`) that
  normalizes, enriches and de-duplicates. It writes `silver.offers_<source>` and
  `silver.companies_<source>`.
- A single **Gold notebook** (`gold_build.ipynb`) that
  unions the four Silver tables with `unionByName(allowMissingColumns=True)`,
  de-duplicates and builds the Gold tables.
- **AI extraction (spec 013):** the `AI_Description_Extraction` task writes the
  silver AI cache/map and the ops AI tables; Gold adds 19 nullable `ai_*`
  columns to `fact_offers`, four AI bridge tables and the view
  `v_fact_offer_skills_all` (§5).
- **Catalog metadata (spec 015):** Unity Catalog comments and tags are applied
  idempotently from the versioned JSON in
  `databricks_notebooks/catalog_metadata/metadata/` by the separate
  `catalog_metadata` job (no schedule, manual; `docs/RUNBOOK.md` §9.10);
  column-level detail lives in Unity Catalog and the JSON metadata (see §5.2).

---

## 2. Implemented sources

| # | Source | Local scraper | Bronze | Silver | Focus country | Format |
|---|--------|---------------|--------|--------|---------------|--------|
| 1 | Indeed | `indeed_jobs_scraper/` | `bronze.indeed` | `offers_indeed`, `companies_indeed` | ES | Parquet |
| 2 | LinkedIn | `linkedin_jobs_scraper/` | `bronze.linkedin` | `offers_linkedin`, `companies_linkedin` | Multi | Parquet |
| 3 | InfoJobs | `infojobs_jobs_scraper/` | `bronze.infojobs` | `offers_infojobs`, `companies_infojobs` | ES | Parquet |
| 4 | Multi-site | `multi_site_job_scraper/` | `bronze.multi_site` | `offers_multi_site`, `companies_multi_site` | IE / NL / CH / US | Parquet |

**Multi-site** aggregates six portals into a single `jobs_unified.parquet` file:
`irishjobs`, `stepstone_nl`, `devitjobs`, `nvb`, `jobs_ch` and `glassdoor`.

> Status: all **four sources are implemented** in Bronze and Silver.

---

## 3. Common Silver contract (target schema)

Every source is projected onto the same common schema before enrichment:

| Column | Type | Description |
|---|---|---|
| `job_id` | string | Unique offer identifier. |
| `job_url` | string | URL of the original posting. |
| `title` | string | Job title. |
| `company_name` | string | Company (Title Case + canonical name). |
| `location_city` | string | City (normalized to the canonical `Dim_Geo` name). |
| `location_region` | string | Region / community / state. |
| `location_country` | string | Country normalized to canonical English. |
| `posted_date` | date | Posting date (`posted_datetime`, relative, or `scraped_at`). |
| `work_mode` | string | Work mode (`Remote` / `Hybrid` / `On-site` / empty). |
| `is_salary_available` | boolean | `True` if `salary_raw` is not empty. |
| `salary_currency` | string | ISO currency (`EUR`, `USD`, ...). |
| `salary_min` / `salary_max` | double | Original salary range (if any). |
| `salary_period` | string | Original period; in Silver it is replaced by the normalized `YEAR/MONTH/WEEK`. |
| `salary_raw` | string | Raw salary text. |
| `experience_level` | string | Inferred seniority (title → description). |
| `description_clean` | string | Plain-text description. |
| `skills` | string/array | Detected skills (canonical catalog). |
| `source_scraper` | string | Origin (`Indeed`, `Linkedin`, ...). |
| `search_role` | string | Scraper search keyword. |
| `scraped_at` | timestamp | Scrape timestamp (dropped from the Silver output). |
| `_ingest_date` | date | Bronze ingest date (dropped from the Silver output). |

The enrichment (additional columns) comes from
`Enrich_Job_Offers_Dataframes.enrich()` and adds, among others: `role_category`,
`employment_type`, `salary_min_annual`, `salary_max_annual`, `salary_quality`,
`salary_period_norm`, `work_mode_norm`, `salary_source`, `work_mode_source`,
`experience_level_source`, `skills_source`, `posted_date_raw`,
`posted_date_source`.

### Column differences between Silver tables

Not every source keeps the same columns at the end (documented as-is;
`unionByName(allowMissingColumns=True)` tolerates it):

- **Indeed**: drops `salary_min` and `salary_max` (keeps only the computed annual
  salary).
- **LinkedIn / InfoJobs / Multi-site**: keep `salary_min` and `salary_max`.

---

## 4. Bronze → Silver column mapping per source

### 4.1 Indeed

| Bronze | Silver |
|---|---|
| `job_key` | `job_id` |
| `viewjob_url` | `job_url` |
| `company` | `company_name` |
| `city` | `location_city` |
| `state` | `location_region` |
| `country` | `location_country` |
| `description_text` | `description_clean` |
| `salary_text` | `salary_raw` |
| `salary_type` | `salary_period` |
| `workplace_type` | `work_mode` |
| `search_term` | `search_role` |
| `ingest_date` | `_ingest_date` |

Fixed: `salary_currency = "EUR"`, `source_scraper = "Indeed"`.

### 4.2 InfoJobs

| Bronze | Silver |
|---|---|
| `id_oferta` | `job_id` |
| `url_oferta` | `job_url` |
| `titulo` | `title` |
| `empresa` | `company_name` |
| `ciudad` | `location_city` |
| `provincia` | `location_region` |
| `pais` | `location_country` |
| `fecha_publicacion` | `posted_date` |
| `modalidad` | `work_mode` |
| `moneda` | `salary_currency` |
| `salario_min` / `salario_max` | `salary_min` / `salary_max` |
| `salario_raw` | `salary_raw` |
| `periodo` | `salary_period` |
| `descripcion_snippet` | `description_clean` |
| `jornada` | `employment_type` |
| `fecha_scraped` | `scraped_at` |
| `fuente` | `source_scraper` |
| `keyword_buscada` | `search_role` |

It also applies `normalize_location_codes()`: ISO region/province codes (`MD`,
`CT`, ...) and country codes (`ES`, `IE`, ...) are converted to readable names.

### 4.3 LinkedIn

| Bronze | Silver |
|---|---|
| `description_full` | `description_clean` |
| `posted_datetime` / `posted_relative` | `posted_date` (relative, computed from `scraped_at`) |

It keeps `company_size`, `company_industry`, `company_description` in
`companies_linkedin`. It is the only source with structured `skills` at origin.

### 4.4 Multi-site

| Bronze | Silver |
|---|---|
| `description_full` / `description_snippet` | `description_clean` |
| `site` | `source_scraper` |
| `salary_disclosed` | `is_salary_available` |
| `posted_relative` | `posted_date` (relative, computed from `scraped_at`) |

> **`description_full` and `description_snippet` are the same field** under
> different names depending on the platform/portal. The Silver layer normalizes
> both to `description_clean`; the diagnostic contract accepts either one
> (prefers `description_full` and falls back to `description_snippet`).

---

## 5. Gold tables

| Table | Content | Built by |
|---|---|---|
| `gold.fact_offers` | Unified offers with EUR salary, `WorkModeBucket`, `PostedYearMonth`, `IsValidPostingDate`, role, seniority and skills, plus 19 nullable `ai_*` scalar columns from spec 013. | `Prepare_Gold.build_fact_offers()` + spec 013 AI join |
| `gold.fact_offer_skills` | One row per offer + skill (bridge, deterministic non-AI branch). | `build_fact_offer_skills()` |
| `gold.fact_offer_skills_ai` | One row per offer + AI-extracted skill (bridge with must-have, evidence, confidence and contract metadata). | Gold AI build (spec 013) |
| `gold.fact_offer_languages` | One row per offer + AI-extracted language (bridge with level, evidence, confidence and contract metadata). | Gold AI build (spec 013) |
| `gold.fact_offer_certifications` | One row per offer + AI-extracted certification (bridge with evidence, confidence and contract metadata). | Gold AI build (spec 013) |
| `gold.fact_offer_benefits` | One row per offer + AI-extracted benefit (bridge with evidence, confidence and contract metadata). | Gold AI build (spec 013) |
| `gold.v_fact_offer_skills_all` | View unifying `fact_offer_skills` (`source = regex`) and `fact_offer_skills_ai` (`source = llm`); filter or deduplicate by `source`. | View over gold (spec 013) |
| `gold.v_ai_review_sample` | Deterministic human-review sample view over `ops.ai_review` (prod only; declared as dev metadata exception). | AI task / gold view (spec 013) |
| `gold.dim_currency` | Currencies + `UnitsPerEUR` (snapshot `FX_SNAPSHOT_DATE = 2026-09-04`). | `dim_currency()` |
| `gold.dim_skill_list` | Catalog `SkillName` + `SkillCategory`. | `dim_skill_list()` |
| `gold.dim_calendar` | Daily calendar with localized labels. | `dim_calendar()` |
| `gold.companies_complete_catalog` | Companies from the 4 sources, de-duplicated. | Gold notebook (final cell). |

> The **map** (`GeoCountry`, `GeoRegion`, `Dim_Geo`, `Dim_RegionMap`,
> coordinates, TopoJSON) is maintained in Power BI and is **not** generated in
> Gold.

### 5.1 AI extraction tables and exports (spec 013)

- **Silver/ops tables:** `silver.ai_description_extraction` (content-addressed
  extraction cache per description hash and contract version),
  `silver.ai_offer_extraction` (offer-to-description map),
  `ops.ai_extraction_versions` (active contract names `prompt_v6`,
  `schema_v1`, `llama-3.3-70b`; stored column literals are `v6`, `v1` and the
  endpoint `databricks-meta-llama-3-3-70b-instruct`), `ops.ai_extraction_runs`
  (one row per run: state, queue, token and cost estimates, latency) and
  `ops.ai_review` (human-review sample, prod catalog; absent from the dev
  metadata snapshot).
- **Gold:** 19 nullable `ai_*` scalar columns in `gold.fact_offers`, the four
  AI bridge tables (`fact_offer_skills_ai`, `fact_offer_languages`,
  `fact_offer_certifications`, `fact_offer_benefits`) and the view
  `gold.v_fact_offer_skills_all`. `NULL` in `ai_*` means no accepted extraction
  or model abstention (not zero); `ai_confidence` is `NULL` without extraction
  or on full abstention. Details and contract governance:
  [`docs/ai/governance.md`](ai/governance.md).
- **Exports:** `gold/pbi_export` (dev `gold/pbi_export_dev`) has 6 Parquet
  files + `meta.json` and projects `fact_offers` with 50 columns (31 current
  columns, including `description_clean`, plus 19 `ai_*`); the AI bridge tables
  are not exported. The public web export (`gold/web_export`, dev
  `gold/web_export_dev`) keeps 20 columns and excludes `description_clean`
  (internal).

### 5.2 Catalog metadata source of truth (spec 015)

The comments and tags of Unity Catalog objects (catalog, `bronze`/`silver`/`gold`/`ops`
schemas, tables, views and columns in `job_offers` and `job_offers_dev`) are
versioned in `databricks_notebooks/catalog_metadata/metadata/` (`catalog.json`,
`bronze.json`, `silver.json`, `gold.json`, `ops.json`). That directory is the
single source of truth; changes are reviewed by PR and applied idempotently by
the separate `catalog_metadata` bundle job (no schedule, manual deploy and run;
see `docs/RUNBOOK.md` §9.10). Unity Catalog holds the applied comments and tags
per layer; column-level detail lives in Unity Catalog and the JSON metadata and
is not duplicated in this document. `AGENTS.md` is synchronized with the bundle
for Genie Code and only routes questions and usage rules; it does not replace
Unity Catalog metadata.

### 5.3 Genie ontology: metric views, certification, agent and Pages (spec 016)

The single source of truth for the Genie ontology is
`databricks_notebooks/genie_ontology/` (contract in its `README.md`):
6 metric views versioned as JSON (`metric_views/*.json`, rendered
deterministically to YAML 1.1 under `metric_views/yaml/`), the certification
manifest for the exposed gold objects and metric views, the approved catalog
domain and 3 Unity Catalog Pages (`ontology/`), the Genie Agent configuration
and deterministic spaces (`agents/`, agent `talent_market_lens` over
`job_offers_dev.gold` and `job_offers.gold`), and the benchmark. Certification
is applied as `system.certification_status = certified` on the exposed gold
tables/views and the metric views; the `genie_ontology` bundle job applies
metric views, certification, domain and Pages idempotently without waking the
SQL warehouse (see `docs/RUNBOOK.md` §9.11–9.12). Full lists live in the module
`README.md` and the spec `specs/016-Genie-Ontology/`; per-object and
column-level detail lives in the versioned JSON/YAML under `metric_views/`,
`certification.json`, `ontology/` and Unity Catalog; AI contract governance
remains in [`docs/ai/governance.md`](ai/governance.md).

---

## 6. Data quality

Quality is handled explicitly through flags, so downstream consumers always know
the provenance and reliability of each field:

- **Salaries** — every value is classified by `salary_quality` (`ok` / `missing` /
  `unknown_period` / `outlier_review` / `invalid`) and converted to annual EUR
  only when the period is known.
- **Dates** — the origin of each posting date is kept in `posted_date_source`
  (`posted` / `scraped`) and the original value in `posted_date_raw`.
- **Geography** — normalized against canonical catalogs for the supported
  countries.
- **Currency** — converted through a versioned FX snapshot in `dim_currency`.
- **Skills** — matched against a canonical catalog, consistent across sources.

## 7. Data contract: field validity rules

Validity is evaluated per offer and per canonical field before computing
completeness. Every value is classified into exactly one of three states:

- **valid** — present and compliant with the rule below;
- **absent** — the offer genuinely does not publish the data (`None`, blank
  text or an empty collection). This is **not** a contract violation; it is
  counted as missing.
- **invalid** — present but not compliant. It is **not** counted as valid and
  reduces the completeness of that field.

The rules reuse the structural validators in
`scrapers-pipeline/coherence.py`. **No minimum text length is required for any
field.**

| Canonical field | Required | Valid | Absent | Invalid |
|---|---|---|---|---|
| `title` | yes | Non-empty text that is not a URL. | `None`, `""`, whitespace. | A URL; any non-text/impossible value. |
| `company` | yes | Non-empty text that is not a URL and not a rating, e.g. `ACME Corp`. | `None`, `""`, whitespace. | A URL (e.g. a Glassdoor link) or a rating such as `4,5` / `4.0`. |
| `description` | yes | Non-empty text that is not a URL. | `None`, `""`, whitespace. | A URL. |
| `salary` | no | A number, a numeric string, or salary text carrying an amount (a digit or a currency symbol), e.g. `30000`, `"40.000-55.000 EUR"`. | `None`, `""`, whitespace, `NaN`. | Non-numeric text with no amount, e.g. `"competitive"`. |
| `skills` | no | A list with at least one non-empty skill, or pipe/comma separated text with at least one real skill, e.g. `["Python","SQL"]`, `"Python|SQL"`. | `None`, `""`, `[]`. | A present value with no real skill, e.g. `"||"`, `[""," "]`. |
| `work_mode` | no | Any accepted variant normalized to `Remote`, `Hybrid` or `On-site` (case- and accent-insensitive; see table below). | `None`, `""`, whitespace. | A present value with no recognizable mode, e.g. `Flexible`, `Mixto`. |
| `location` | no | Non-empty location text (city/region/country), not a URL. | `None`, `""`, whitespace. | A URL. |
| `posted_date` | no | A parseable date/datetime, e.g. `2026-09-26`, `2026-09-26T08:30:00Z`. | `None`, `""`, whitespace. | Text that cannot be parsed as a date. |
| `id` (deduplication key) | no | A short identifier in the source format (`job_key`, `job_id` or `id_oferta`). | `None`, `""`, whitespace. | Values outside the allowed identifier format/length. |

### Work mode variants and canonical normalization

`work_mode` is matched case- and accent-insensitively (surrounding whitespace is
ignored) and normalized to the canonical value exposed by
`field_contract.normalize_work_mode()`:

| Accepted variants | Canonical value |
|---|---|
| `remote`, `remoto`, `en remoto`, `a distancia`, `teletrabajo` | `Remote` |
| `hybrid`, `hibrido`, `híbrido` | `Hybrid` |
| `on-site`, `onsite`, `presencial` | `On-site` |

These come from the real origin values: LinkedIn and InfoJobs emit Spanish
modes (`Remoto`, `Hibrido`, `Presencial`, `Teletrabajo`, ...), while Multi-site
and the Silver layer use the canonical English values.

Notes:

- `title`, `company` and `description` are mandatory: their target
  completeness is 100 % (RF-4).
- The deduplication key of each source is `job_key` (Indeed), `job_id`
  (LinkedIn and each Multi-site portal) or `id_oferta` (InfoJobs); see
  `scrapers-pipeline/verification/sources.py`.
- Salary absence in a real posting counts as **absent**, never as a scraper
  fault (spec edge case).

## 8. Extending the sources

Adding a new portal means creating a Silver notebook that reuses
`Enrich_Job_Offers_Dataframes.enrich()` and writes the common schema from §3.
