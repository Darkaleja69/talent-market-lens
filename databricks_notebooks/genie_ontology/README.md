# Contrato de la ontología de Genie (`databricks_notebooks/genie_ontology/`)

Esta carpeta es la **fuente única de verdad** de la ontología de Genie de la
spec 016: metric views, certificación, dominios/Pages de Unity Catalog,
configuración de los Genie Agents y benchmark. Todo el contenido está en
inglés; los mensajes de la CLI y de la validación van en español.

El módulo es **puro** (solo biblioteca estándar de Python): no usa Spark, no
llama a la red ni a Databricks. Los tests offline viven en
`databricks_notebooks/tests/test_genie_ontology_validate.py` y los fixtures en
`databricks_notebooks/tests/fixtures/genie_ontology/`.

## 1. Layout de ficheros

```text
databricks_notebooks/genie_ontology/
├── README.md                         # este contrato
├── __init__.py
├── model.py                          # constantes, límites, listas obligatorias y reglas de privacidad
├── loader.py                         # carga estricta de JSON/texto y del inventario gold offline
├── validate.py                       # validaciones offline y matriz de convergencia
├── render.py                         # render determinista del YAML 1.1 de Unity Catalog
├── ddl.py                            # plan DDL/diff idempotente (stub en T-02; real en T-04)
├── cli.py                            # CLI offline: validate, render, ddl --dry-run, convergence --check
├── metric_views/<name>.json          # 5–8 metric views (fuente de verdad editable)
├── metric_views/yaml/<name>.yaml     # YAML 1.1 versionado (artefacto derivado determinista)
├── certification.json                # tablas gold expuestas + todas las metric views a certificar
├── ontology/domains.json             # dominios de Unity Catalog
├── ontology/pages/<name>.json        # Pages de Unity Catalog
├── agents/agent.json                 # configuración única del agente (parametrizada por catálogo)
├── agents/instructions.md            # instrucciones del agente (ES/EN)
├── agents/sample_questions.json      # preguntas de ejemplo bilingües
├── agents/joins.json                 # joins declarados del agente
├── benchmark/questions.json          # benchmark de 15–20 preguntas en 5 categorías
└── benchmark/parity.json             # valores de referencia del dashboard/export por KPI
```

Los ficheros de contenido real se crean en T-03 (metric views, sus YAML
versionados y paridad), T-04 (certificación y DDL), T-06/T-08 (dominios/Pages
y agentes) y T-09 (benchmark). En T-02 esta carpeta solo contiene
`benchmark/parity.json` (medido en T-01) y los fixtures de prueba.

## 2. Decisión de formato: JSON estructurado + YAML 1.1 versionado

**Decisión (T-02, alineada con la decisión de la persona del 2026-12-17
"definición YAML versionada en el repo"):** la fuente única editable de las
metric views son los ficheros **JSON** (`metric_views/<name>.json`). El YAML
1.1 que exige Unity Catalog (`CREATE OR REPLACE VIEW ... WITH METRICS
LANGUAGE YAML AS $$ ... $$` / `ALTER VIEW ... AS $$ ... $$`) se **renderiza de
forma determinista** con `render.py` y **queda versionado en el repo** como
`metric_views/yaml/<name>.yaml`.

Reglas de sincronización (sin doble verdad):

- El JSON es la única fuente que se edita. El YAML es un artefacto derivado y
  auditable que se regenera con `cli.py render --config-dir <dir>`.
- `validate` (y `cli.py render --check`) comprueba que cada
  `metric_views/yaml/<name>.yaml` existe y coincide byte a byte con
  `render_versioned_metric_view(json)`; si falta, sobra o difiere, es error
  con indicación de regenerarlo. La comparación normaliza los finales de línea
  CRLF/LF del checkout (el render usa LF).
- El YAML versionado usa `${var.catalog}` como catálogo
  (`source: "${var.catalog}.gold.fact_offers"`), de modo que es único para dev
  y prod; el job de T-04 sustituye `${var.catalog}` por el catálogo destino (o
  re-renderiza desde el JSON con `render_metric_view(view, catalog)`). La
  sustitución de catálogo se aplica de forma determinista a `source`, `joins[].source`,
  `filter`, `dimensions[].expr`, `measures[].expr` y `joins[].on`; en las
  expresiones SQL toda referencia a tabla del catálogo debe escribirse como
  `${var.catalog}.gold.<tabla>` (p. ej. subconsultas escalares y anclas).
- No se usa PyYAML ni un parser YAML propio: los escalares de texto se emiten
  como literales JSON entre comillas dobles (subconjunto válido de YAML), con
  orden de claves e indentación fijos, sin tabuladores y con salto de línea
  final (`render_versioned_metric_view`, `render_versioned_metric_views`,
  `render_metric_view`, `render_metric_views`).

Correspondencia JSON → YAML de Unity Catalog:

| JSON (`metric_views/<name>.json`) | YAML 1.1 renderizado |
|---|---|
| `schema_version` | `version: 1.1` (constante del renderer) |
| `source: {"table": "fact_offers"}` | `source: "${var.catalog}.gold.fact_offers"` (el job sustituye `${var.catalog}`) |
| `comment`, `filter` | `comment`, `filter` (si `filter` no es `null`; `${var.catalog}` sustituido si el catálogo es concreto) |
| `joins[]` (`name`, `source`, `on`, `joins[]` anidados) | `joins:` con `name`, `source`, `on`, `joins:` (snowflake; `${var.catalog}` sustituido en `source` y en las expresiones con catálogo concreto) |
| `dimensions[]` | `fields:` (nombre preferido en la documentación de Unity Catalog; `dimensions` es equivalente) |
| `measures[]` | `measures:` |
| `display_name`, `comment`, `synonyms` (`es` + `en`), `format` | `display_name`, `comment`, `synonyms` (lista ES y luego EN, deduplicada), `format` |
| `parity_kpi` (interno) | **no** se renderiza; solo sirve para la cobertura de paridad |

`display_name` y `synonyms` de la metric view a nivel raíz son metadatos del
contrato para el agente y la documentación; el YAML de Unity Catalog solo
recibe `comment` a nivel raíz (los metadatos de agente por campo/medida sí se
renderizan). `source` y cada join deben ser de la capa `gold`.

No se permiten features que exijan DBR > 17.3: sin wildcards en
identificadores (`source.*`), sin parámetros (`:param`, `${...}` distinto del
placeholder de catálogo `${var.catalog}`), sin joins `one_to_many` (el contrato
JSON no los admite), sin LOD/`PARTITION BY`, sin ventanas (`OVER`), sin
`QUALIFY` ni relaciones entre metric views. La validación de expresiones
rechaza `OVER`, `PARTITION BY`, `QUALIFY`, parámetros y wildcards de
identificador **fuera de literales y comentarios**; `${var.catalog}` se admite
solo como prefijo de catálogo de una tabla de `gold` (`${var.catalog}.gold.<tabla>`)
y se sanea a un catálogo conocido para validar columnas. Las cadenas como
`RLIKE(location_country, '.*Spain')` o literales que contengan `OVER (...)` son
válidas.

## 3. `metric_views/<name>.json`

Campos obligatorios: `schema_version` (= 1), `name` (snake_case, debe coincidir
con el nombre del fichero), `display_name`, `comment`, `synonyms`, `source`,
`dimensions`, `measures`. Opcionales: `joins` (lista, puede faltar o ser
vacía), `filter` (expresión SQL booleana o `null`). No se admiten campos
desconocidos.

- `synonyms`: objeto con listas no vacías `es` y `en`. Cada sinónimo es texto no
  vacío (≤ 255 caracteres); máximo 10 sinónimos únicos en total ES+EN por
  campo/medida; sin duplicados dentro del mismo idioma.
- `source`: `{"table": "<tabla gold>"}`; `schema` opcional solo puede ser
  `"gold"`. La tabla debe existir en el inventario offline
  `catalog_metadata/metadata/gold.json`.
- `dimensions[]`: obligatorios `name`, `expr`, `display_name`, `comment`,
  `synonyms`; opcional `format`. `name` es un identificador snake_case único
  entre dimensiones y medidas de la misma view.
- `measures[]`: obligatorios `name`, `expr`, `display_name`, `comment`,
  `synonyms`, `format`; opcional `parity_kpi` (id de KPI de
  `benchmark/parity.json`, sin duplicados entre todas las views).
- `format`: `{"type": "number"|"currency"|"percentage"|"byte"|"date"|"date_time"}`
  y opcionales `decimal_places` (entero 0–10), `currency_code` (3 letras),
  `hide_group_separator` (bool), `abbreviation` (bool).
- `joins[]`: `name`, `source`, `on` (obligatorios) y `joins` (anidados,
  opcional). El alias `source` referencia la tabla origen de la view; cada
  `name` de join es el alias de la tabla unida (no puede repetirse ni llamarse
  `source` ni igual a la tabla origen). `on` usa SQL con esos alias (p. ej.
  `source.JobID = fact_offers.job_id`).
- Las expresiones (`expr`, `filter`, `on`) se validan contra las columnas del
  inventario gold de las tablas en scope (origen + joins). Se rechazan:
  columnas inexistentes, la columna de descripción interna prohibida por
  privacidad (`model.FORBIDDEN_COLUMNS`), `GeoCountry`/`GeoRegion` (solo
  existen en el export PBI, no en `gold.fact_offers`) y las features > DBR
  17.3 indicadas en la sección 2 (comprobadas tras quitar literales y
  comentarios SQL). Las referencias a tablas dentro de expresiones (subconsultas,
  anclas) se escriben calificadas con `${var.catalog}.gold.<tabla>`;
  `validate` rechaza las referencias a tablas del inventario gold sin
  cualificar tras `FROM`/`JOIN` (p. ej. `FROM fact_offers` o
  `JOIN dim_calendar`), respetando alias y subconsultas;
  `render_metric_view(view, catalog)` sustituye el placeholder por el catálogo
  concreto en todas las expresiones y `render --check` valida el YAML versionado
  con `${var.catalog}`.

Cobertura mínima (constantes en `model.py`):

- **5–8 metric views** (`METRIC_VIEWS_MIN`/`MAX`).
- **KPIs del dashboard** (`REQUIRED_DASHBOARD_KPIS`, 17 ids de
  `benchmark/parity.json`): cada uno debe estar referenciado por el
  `parity_kpi` de alguna medida. Se excluyen los `salary_insights_spain_*`
  porque se miden sobre columnas derivadas solo del export PBI. El resto de
  KPIs de `parity.json` que no están en la lista obligatoria (por ejemplo
  `offers_last_7_days`, `remote_offers`, `avg_min_salary_eur`, `top_skill_name`)
  pueden añadirse como medidas adicionales; T-03 confirma la cobertura final.
- **Dimensiones obligatorias** (`REQUIRED_METRIC_VIEW_DIMENSIONS`, 13):
  `country`, `region`, `city`, `role_category`, `posted_date`, `posted_month`,
  `work_mode`, `experience_level`, `source_scraper`, `company_name`, `skill`,
  `skill_category`, `uses_ai`.
- **Skills**: alguna metric view debe usar `fact_offer_skills` y
  `dim_skill_list` (como origen o join; p. ej. origen `fact_offer_skills` con
  join many-to-one a `fact_offers` y a `dim_skill_list`, compatible con DBR
  17.3) y exponer `skill` y `skill_category`.

Ejemplo mínimo de forma (valores ilustrativos, no reales):

```json
{
  "schema_version": 1,
  "name": "offer_volume",
  "display_name": "Offer volume",
  "comment": "Counts of job offers under the dashboard defaults.",
  "synonyms": {"es": ["volumen de ofertas"], "en": ["offer volume"]},
  "source": {"table": "fact_offers"},
  "filter": "COALESCE(SalaryMaxAnnual_EUR, 0) BETWEEN 0 AND 20000000",
  "dimensions": [
    {
      "name": "country",
      "expr": "location_country",
      "display_name": "Country",
      "comment": "Country of the job offer.",
      "synonyms": {"es": ["país"], "en": ["country"]}
    }
  ],
  "measures": [
    {
      "name": "total_job_offers",
      "expr": "COUNT(*)",
      "display_name": "Total job offers",
      "comment": "Total number of job offers.",
      "synonyms": {"es": ["total de ofertas"], "en": ["total job offers"]},
      "format": {"type": "number", "decimal_places": 0},
      "parity_kpi": "total_job_offers"
    }
  ]
}
```

## 4. `certification.json`

```json
{
  "schema_version": 1,
  "tag_key": "system.certification_status",
  "tag_value": "certified",
  "objects": [
    {"type": "table", "schema": "gold", "name": "fact_offers", "reason": "..."},
    {"type": "metric_view", "name": "offer_volume", "reason": "..."}
  ]
}
```

- `tag_key` debe ser `system.certification_status` y `tag_value` `certified`.
- `type` solo admite `table` (con `schema: "gold"`) o `metric_view`.
- Se rechazan `bronze`, `silver`, `ops` y tablas que no existan en gold.
- **Todas** las metric views declaradas deben figurar certificadas; una metric
  view referenciada que no esté declarada en `metric_views/*.json` es una
  referencia rota.
- Objetos gestionados vs referenciados (plan §4, RF-4): las **metric views,
  dominios y Pages** son objetos **gestionados** (si faltan en Unity Catalog,
  el diff los crea); las **tablas gold** son objetos **fuente/referenciados**
  (deben existir; si faltan, la validación falla sin cambios parciales). El
  resumen de validación y el plan `ddl --dry-run` los separan en
  `managed_objects` y `referenced_objects`.
- La certificación vive en su propio fichero (no en los JSON de la 015, cuyo
  validador no admite claves `system.*`).

## 5. `ontology/domains.json` y `ontology/pages/<name>.json`

`domains.json`:

```json
{
  "schema_version": 1,
  "domains": [
    {
      "name": "job_offers",
      "display_name": "Job Offers",
      "description": "Domain for the job offers ontology.",
      "tag_key": "job_offers_domain",
      "synonyms": {"es": ["ofertas de empleo"], "en": ["job offers"]},
      "objects": [
        {"type": "catalog", "name": "${var.catalog}"},
        {"type": "schema", "name": "gold"},
        {"type": "table", "schema": "gold", "name": "fact_offers"},
        {"type": "metric_view", "name": "offer_volume"},
        {"type": "agent", "name": "talent_market_lens"}
      ]
    }
  ]
}
```

- Objetos permitidos: `catalog` (siempre `${var.catalog}`), `schema`
  (siempre `gold`), `table` (`schema: "gold"` y tabla existente en gold),
  `metric_view` (declarada en `metric_views/*.json`), `agent` (debe coincidir
  con `agents/agent.json.name`). Cualquier referencia rota es error. El campo
  `schema` solo se admite en objetos `table` (en el resto es error).
- `name` snake_case único; `tag_key` snake_case (tag gobernado previo a crear
  el dominio); `description` no vacía; `synonyms` ES/EN no vacíos; `objects` no
  vacío.

`pages/<name>.json`: `schema_version`, `name` (coincide con el fichero),
`display_name`, `description`, `domain` (debe existir en `domains.json`),
`synonyms` ES/EN, `body` (Markdown no vacío), `state`
(`DRAFT`/`PUBLISHED`) y opcional `related_objects` (mismas reglas que los
objetos de dominio). Las Pages se guardan en JSON (no `.md` con front matter)
para no necesitar un parser YAML.

## 6. `agents/`

- `agent.json`: `schema_version`, `name`, `title`, `description`,
  `data_sources` (`tables` y `metric_views`, ambos no vacíos), y los punteros
  fijos `instructions_file: "instructions.md"`,
  `sample_questions_file: "sample_questions.json"`, `joins_file: "joins.json"`.
  - `tables`: tablas gold existentes y certificadas en `certification.json`.
  - `metric_views`: metric views declaradas en `metric_views/*.json` y
    certificadas; una metric view no declarada es referencia rota.
  - Total de objetos (`tables` + `metric_views`) ≤ 50 (límite confirmado en
    T-01; las metric views cuentan).
- `instructions.md`: texto en inglés de instrucciones del agente (≥ 50
  caracteres), sin secretos, PII ni la columna prohibida.
- `sample_questions.json`: `schema_version` y `questions` con al menos 4
  pares bilingües `{"es": "...", "en": "..."}`.
- `joins.json`: `schema_version` y `joins` con `name`, `left`, `right`
  (`{"type": "table"|"metric_view", "name": "..."}`), `on` y `cardinality`
  (`many_to_one`, `one_to_many`, `one_to_one`, `many_to_many`). Las tablas
  referenciadas deben existir en gold y las columnas de `on` deben existir en
  las tablas enlazadas cuando ambos lados son tablas gold (si un lado es una
  metric view, la comprobación de columnas se completará en T-04/T-06).

## 7. `benchmark/`

`questions.json`: `schema_version` y `questions` (15–20). Cada pregunta:

- `id` único (slug), `category` en
  `routing | offers_companies | salary | skills | ai_trend` (las 5 categorías
  deben estar representadas), `question` bilingüe `{"es", "en"}`.
- `filters`: lista de `{"dimension", "operator", "value"}`; la dimensión debe
  estar declarada en alguna metric view. Operadores: `=`, `!=`, `in`,
  `not_in`, `between`, `>`, `>=`, `<`, `<=`, `contains`.
- `tables`: lista no vacía de tablas gold existentes; `joins`: lista (puede
  estar vacía) de tablas de `tables` que participan en un cruce y deben
  aparecer en algún join declarado de las metric views.
- `group_by` (opcional): dimensiones declaradas en las metric views.
- `expected`: `{"value", "unit", "source"}`; si `source` es
  `parity.json#<kpi_id>`, el KPI debe existir en `benchmark/parity.json`.
- `tolerance` (número ≥ 0), `owner`, `status` en
  `pending | green | approved_deviation | failed`, y opcionales `reference`,
  `notes`.
- **≥ 50 %** de las preguntas deben ser complejas: 2+ filtros, un join
  (`joins` no vacío) o 2+ tablas.
- `mandatory_example` (opcional, único por valor) marca los ejemplos
  obligatorios de RF-10 y exige estas dimensiones entre `filters`+`group_by`:
  - `role_country_month`: `role_category`, `country`, `posted_month`
  - `skill_role_country`: `skill`, `role_category`, `country`
  - `company_skill`: `company_name`, `skill`
  - `ai_remote_country`: `uses_ai`, `work_mode`, `country`
  Los cuatro valores son obligatorios.

`parity.json`: `schema_version`, `data_date` (`YYYY-MM-DD`), `source`,
`tolerances` (objeto con `exact_count`, `percentage_points`, `eur` y
`exact_match`, cada uno con `absolute` ≥ 0 y `note`) y `kpis` (lista no vacía
con `id` único, `label`, `definition`, `sql`, `value` numérico finito o texto
no vacío, `unit`, `tolerance` ≥ 0, `measured_from`, `data_date` igual al del
fichero, `dashboard_ref`; opcionales `notes`, `comparison`, `source_columns`,
`source_table`, `metric_view`, `measure`). Debe contener los 17
`REQUIRED_DASHBOARD_KPIS`. Los campos opcionales `metric_view` y `measure`
referencian la metric view y medida declaradas que reproducen el KPI (ambos
`null` en los KPIs de contexto solo-export como `salary_insights_spain_*`,
que no se reproducen exactamente desde gold); si se informan, se comprueba que
la metric view existe en `metric_views/*.json` y que la medida está declarada
en ella. Los KPIs extra (p. ej. los 4 ejemplos obligatorios de RF-10 con id
`example_*`) están permitidos; `reference_lists` documenta listas de apoyo
(incluidas las de `rf10_mandatory_examples`).

## 8. Privacidad

La validación escanea todas las cadenas de los ficheros cargados (JSON y
Markdown) y rechaza sin reproducir el valor: correos, teléfonos, URLs con
credenciales, tokens/API keys/SAS, `Bearer`, asignaciones tipo `password=...`,
UUIDs, cadenas hexadecimales largas y la columna de descripción interna
prohibida (`model.FORBIDDEN_COLUMNS`). La única excepción es la explicación en
prosa de `benchmark/parity.json` en sus campos `privacy` y `notes` (documenta
por qué la columna queda fuera de los KPIs); el SQL y el resto de campos de
`parity.json` también se escanean.

## 9. Validación parcial y `--require-complete`

`validate --config-dir <dir>` valida **todas las secciones presentes** con
todas sus reglas. La sección núcleo `metric_views` es obligatoria también en
modo parcial: si falta, es error (el resto de secciones aún no creadas por
T-04/T-06/T-09 se reportan como **aviso** y no hacen fallar). Si un fichero
presente está mal formado, referencia algo inexistente o incumple una regla,
falla igualmente (código 1). Un fichero presente con JSON `null` o `{}` es una
sección **presente pero inválida** (error de forma "debe ser un objeto JSON" o
campos obligatorios ausentes), nunca se trata como ausente. Además, cada
metric view debe tener su YAML versionado sincronizado en
`metric_views/yaml/<name>.yaml`.

`validate --require-complete` (validación final; la usarán el job/DDL de T-04 y
el cierre) convierte cada sección ausente en **error**. Así el desarrollo
incremental por tareas puede validar lo presente (a partir de T-03 con las
metric views) sin falsear contenido, y la validación final no se relaja. Un
directorio sin ninguna sección reconocible siempre es error.

Códigos de salida de la CLI: `0` válido, `1` validación con errores, `2`
imposible leer/parsear (JSON inválido, fichero ausente, UTF-8 inválido,
catálogo inválido).

## 10. Comandos

```powershell
# Validación offline de un fixture completo (todas las secciones)
python databricks_notebooks/genie_ontology/cli.py validate --config-dir databricks_notebooks/tests/fixtures/genie_ontology/valid --require-complete

# Validación parcial de la carpeta real (exige metric_views; avisa del resto pendiente)
python databricks_notebooks/genie_ontology/cli.py validate --config-dir databricks_notebooks/genie_ontology

# Regenerar / comprobar los YAML versionados de metric_views/yaml/
python databricks_notebooks/genie_ontology/cli.py render --config-dir databricks_notebooks/genie_ontology
python databricks_notebooks/genie_ontology/cli.py render --check --config-dir databricks_notebooks/genie_ontology

# Plan DDL stub de T-02 (dry-run, 0 cambios; no aplica nada)
python databricks_notebooks/genie_ontology/cli.py ddl --dry-run --config-dir databricks_notebooks/tests/fixtures/genie_ontology/valid --catalog job_offers_dev

# Matriz de convergencia (y exigencia de verde en el cierre)
python databricks_notebooks/genie_ontology/cli.py convergence --check specs/016-Genie-Ontology/convergence.md
python databricks_notebooks/genie_ontology/cli.py convergence --check specs/016-Genie-Ontology/convergence.md --require-green

# Tests offline del validador
python -m pytest databricks_notebooks/tests/test_genie_ontology_validate.py -q
```

En T-02 `ddl --dry-run` es un **stub**: valida la configuración y devuelve
`changes: 0` y `statements: []` sin aplicar nada. El DDL real (metric views,
tag `system.certification_status = certified`, dominios/Pages) y el job del
bundle se implementan en T-04.

## 11. Fixtures

- `databricks_notebooks/tests/fixtures/genie_ontology/valid/`: configuración
  completa válida y sintética (5 metric views con sus 5 YAML versionados en
  `metric_views/yaml/`, certificación, dominio, Page, agente, 16 preguntas de
  benchmark, paridad de fixture). Sin PII ni valores reales.
- `.../invalid/`: una única metric view (incumple el mínimo de 5, cobertura y
  sincronización YAML) para probar el código de salida 1 de la CLI.
- `.../convergence_pending.md`: matriz con las 14 filas en `Pendiente` para
  probar `convergence --check` (0) y `--require-green` (1).
