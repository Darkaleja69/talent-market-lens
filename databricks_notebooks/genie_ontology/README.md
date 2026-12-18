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
├── ddl.py                            # diff/DDL idempotente puro + lectores puros del estado vivo
├── parity.py                         # consultas y evaluación de paridad contra benchmark/parity.json
├── agent_space.py                    # generador determinista del serialized_space v2 y su validación
├── cli.py                            # CLI: validate, render, agents, ddl --dry-run, convergence --check
├── metric_views/<name>.json          # 5–8 metric views (fuente de verdad editable)
├── metric_views/yaml/<name>.yaml     # YAML 1.1 versionado (artefacto derivado determinista)
├── certification.json                # tablas gold expuestas + todas las metric views a certificar
├── ontology/domains.json             # dominio del catálogo aprobado (2026-12-18; aplicado en dev T-06)
├── ontology/pages/<name>.json        # 3 Pages aprobadas de Unity Catalog (dominio General)
├── agents/agent.json                 # configuración única del agente (parametrizada por catálogo)
├── agents/instructions.md            # instrucciones del agente (inglés; uso ES/EN)
├── agents/sample_questions.json      # preguntas de ejemplo bilingües
├── agents/joins.json                 # joins declarados del agente
├── agents/spaces/<catalog>.geniespace.json  # serialized_space v2 renderizado (job_offers_dev, job_offers)
├── benchmark/questions.json          # benchmark de 15–20 preguntas en 5 categorías
└── benchmark/parity.json             # valores de referencia del dashboard/export por KPI
```

El wrapper de aplicación es `databricks_notebooks/genie_ontology_apply.ipynb` y
su job del bundle `resources/genie_ontology.job.yml` (clave `genie_ontology`,
sin schedule, clúster de job single-node, sin SQL warehouse).

Contenido real por tarea: T-03 (metric views, YAML versionados y paridad),
T-04 (certificación, DDL/REST, 3 Pages y job), T-06/T-08 (agentes, 3 Pages y
dominio del catálogo aprobado en dev/prod) y T-09 (benchmark).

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
| `joins[]` (`name`, `source`, `on`, `joins[]` anidados) | `joins:` con `name`, `source`, `"on":` (clave entrecomillada para que YAML 1.1 no la interprete como booleano), `joins:` (snowflake; `${var.catalog}` sustituido en `source` y en las expresiones con catálogo concreto) |
| `dimensions[]` | `dimensions:` (DBR 17.3 solo reconoce `dimensions` en el YAML de metric views; el alias `fields` de documentación posterior provoca `METRIC_VIEW_INVALID_VIEW_DEFINITION`, comprobado en T-05) |
| `measures[]` | `measures:` |
| `display_name`, `comment`, `synonyms` (`es` + `en`), `format` | `display_name`, `comment`, `synonyms` (lista ES y luego EN, deduplicada), `format` |
| `parity_kpi` (interno) | **no** se renderiza; solo sirve para la cobertura de paridad |

`display_name` y `synonyms` de la metric view a nivel raíz son metadatos del
contrato para el agente y la documentación; el YAML de Unity Catalog solo
recibe `comment` a nivel raíz (los metadatos de agente por campo/medida sí se
renderizan). `source` y cada join deben ser de la capa `gold`. El `format` JSON
guarda `decimal_places` como entero 0–10; el renderer emite el objeto que exige
el YAML 1.1 de Unity Catalog (`decimal_places: {type: "max", places: N}`),
porque DBR 17.3 rechaza el entero plano con `METRIC_VIEW_INVALID_VIEW_DEFINITION`
(T-05); para `type: "date"` añade `date_format: "year_month_day"` y
`leading_zeros: true`.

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
`display_name`, `description`, `domain`, `synonyms` ES/EN, `body` (Markdown no
vacío), `state` (`DRAFT`/`PUBLISHED`) y opcional `related_objects` (mismas
reglas que los objetos de dominio). Las Pages se guardan en JSON (no `.md` con
front matter) para no necesitar un parser YAML.

**Dominio del catálogo aprobado (decisión de la persona 2026-12-18) y dominio
de sistema `General`:** el dominio del catálogo está **aprobado**; se
declara/implementa en `ontology/domains.json` y se aplica en dev (T-06) y prod
(T-08) junto con las 3 Pages aprobadas, manteniendo la coherencia con ellas. Las
3 Pages versionadas usan el dominio de sistema ya existente `General`
(`system.general_domain`, T-01) y por eso `domain` puede ser `"General"` sin
que exista `ontology/domains.json`. Si `domain` es otro valor, debe existir en
`ontology/domains.json` (referencia rota en caso contrario). Mientras no exista
`ontology/domains.json` y todas las Pages usen `General`, `validate
--require-complete` trata `domains` como opcional (aviso, no error); cuando el
dominio aprobado se declare en `ontology/domains.json`, la sección se valida y
pasa a ser exigida por `--require-complete`. Si la escritura REST del dominio o
de las Pages fallara por permisos o disponibilidad, se documentará desviación
aprobada y pasos UI en `docs/RUNBOOK.md` sin bloquear Pages ni el resto
(RF-8). En T-06 se confirmaron los permisos de publicación en dev: las 3 Pages
quedaron en `PUBLISHED` por REST (`PATCH` de `state`) y ese es su estado
versionado actual; `DRAFT` sigue permitido por el contrato para borradores.
El dominio declarado (`name: job_offers`, `tag_key: job_offers_domain`) exige
una política de tag gobernado previa (p. ej. `job_offers_domain`) y se crea por
REST con un `domain_id` RFC-1034 derivado del `name` (minúsculas, dígitos y
guiones: `job-offers`), por lo que el recurso vivo es `domains/<id>` y el diff
lo resuelve por `tag_key`; `display_name`/sinónimos/objetos del dominio son
contrato/UI (la API de dominios no los expone por REST, T-01).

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
- **Render como código (`agent_space.py` + `cli.py agents`):** los 4 ficheros
  anteriores son la fuente única; `cli.py agents --config-dir <dir> --catalog
  <catalog|all>` renderiza de forma determinista `agents/spaces/<catalog>.geniespace.json`
  (objeto JSON de `serialized_space` v2; `--check` verifica sincronización como
  `render --check`). Reglas del render:
  - `data_sources.tables` y `data_sources.metric_views` con `identifier`
    `<catalog>.gold.<name>` (solo gold; el catálogo se resuelve desde el
    parámetro `--catalog`, nunca se escribe en `agents/`), ordenados por
    `identifier`.
  - `config.sample_questions`: una entrada por idioma (`es` y `en`) de cada par
    de `sample_questions.json`, ordenadas por `id`.
  - `instructions.text_instructions`: 1 elemento con el contenido de
    `instructions.md` (≤ 25 000 caracteres).
  - `instructions.join_specs`: un elemento por join con `left`/`right`
    (`identifier` `<catalog>.gold.<name>` y `alias` = nombre de la tabla/vista)
    y `sql` de exactamente 2 elementos: condición con aliases entre backticks
    (p. ej. `` `fact_offer_skills`.`JobID` = `fact_offers`.`job_id` ``) y
    `--rt=FROM_RELATIONSHIP_TYPE_<CARDINALIDAD>--`.
  - IDs hex de 32 caracteres en minúscula deterministas
    (`sha256("<agente>:<tipo>:<clave>")[:32]`), únicos dentro de cada espacio y
    estables entre catálogos; arrays ordenados por `id`/`identifier`; límites
    de 25 000 caracteres por cadena y 10 000 elementos por array; ≤ 50 objetos
    (`tables` + `metric_views`). Sin `description_clean` ni PII (la validación
    del espacio escanea el contenido salvo los campos `id`).
- **Bundle como código:** `resources/genie_ontology.genie_space.yml` declara
  `resources.genie_spaces.talent_market_lens` con el título/descripción de
  `agent.json`, `warehouse_id` del `Serverless Starter Warehouse`,
  `parent_path` bajo `${workspace.current_user.userName}` y
  `file_path: ../databricks_notebooks/genie_ontology/agents/spaces/${var.catalog}.geniespace.json`.
  `databricks bundle deploy -t dev|prod` crea o actualiza el espacio (no
  ejecuta el job ni SQL ni despierta el warehouse; solo lo asocia). En modo
  development el bundle prefija el título con su etiqueta de usuario; en prod
  usa el título versionado. La exportación viva (`databricks genie get-space
  <id> --include-serialized-space`) normaliza `data_sources.metric_views` a
  `data_sources.tables` (los 17 identificadores ordenados) y parte
  `text_instructions.content` en líneas, preservando IDs, joins y preguntas
  (verificado en dev, T-06); la fuente de verdad sigue siendo `agents/`.
  Fallback manual/UI solo si el bundle no pudiera aplicarse: `docs/RUNBOOK.md`
  §9.12.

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

`validate --require-complete` (validación final; la usará el cierre) convierte
cada sección ausente en **error**, con la única excepción explícita de
`domains` mientras no exista `ontology/domains.json` y todas las Pages
presentes usen el dominio de sistema `General` (el dominio del catálogo está
aprobado y se implementa en T-06): en ese caso queda como aviso.
Así el desarrollo incremental por tareas puede validar lo presente (a partir de
T-03 con las metric views) sin falsear contenido, y la validación final no se
relaja. Un directorio sin ninguna sección reconocible siempre es error.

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

# Regenerar / comprobar los espacios de agente (.geniespace.json) versionados
python databricks_notebooks/genie_ontology/cli.py agents --config-dir databricks_notebooks/genie_ontology --catalog all
python databricks_notebooks/genie_ontology/cli.py agents --config-dir databricks_notebooks/genie_ontology --catalog all --check

# Plan DDL/REST dry-run contra un snapshot del estado vivo (offline, sin red)
python databricks_notebooks/genie_ontology/cli.py ddl --dry-run --config-dir databricks_notebooks/tests/fixtures/genie_ontology/valid --catalog job_offers_dev --live-state databricks_notebooks/tests/fixtures/genie_ontology/live/valid_live_state.json

# Plan DDL/REST dry-run contra el estado vivo real (solo lecturas CLI/REST, sin SQL warehouse)
python databricks_notebooks/genie_ontology/cli.py ddl --dry-run --config-dir databricks_notebooks/genie_ontology --catalog job_offers_dev [--profile vs_code]

# Forzado determinista de ALTER VIEW para metadatos de agente (all o nombres separados por comas)
python databricks_notebooks/genie_ontology/cli.py ddl --dry-run --config-dir databricks_notebooks/genie_ontology --catalog job_offers_dev --force-metric-view-metadata offer_volume [--profile vs_code]

# Matriz de convergencia (y exigencia de verde en el cierre)
python databricks_notebooks/genie_ontology/cli.py convergence --check specs/016-Genie-Ontology/convergence.md
python databricks_notebooks/genie_ontology/cli.py convergence --check specs/016-Genie-Ontology/convergence.md --require-green

# Tests offline de validador, DDL/REST y agente/dominio/serialized_space
python -m pytest databricks_notebooks/tests/test_genie_ontology_validate.py -q
python -m pytest databricks_notebooks/tests/test_genie_ontology_ddl.py -q
python -m pytest databricks_notebooks/tests/test_genie_ontology_agents.py -q
```

`ddl --dry-run` calcula el diff real y **no aplica nada**: sin `--live-state`
lee el estado vivo en solo lectura con el CLI de Databricks (resuelve el perfil
si hay uno válido o usa `--profile`; comandos REST `catalogs/schemas/tables
get`, `tables list`, `entity-tag-assignments list`, `GET
/api/2.1/unity-catalog/tables/<full_name>` para metadatos de agente de las
metric views y `api get` de dominios y Pages; nunca SQL warehouse). Con
`--live-state <json>` usa un snapshot JSON (offline, el que usan los tests y el
que puede producirse desde el clúster). Devuelve `0 changes` cuando el estado
vivo ya coincide. `--force-metric-view-metadata <nombres|all>` fuerza
`ALTER VIEW ... AS $$...$$` para las metric views indicadas aunque la
definición canónica coincida; un nombre no declarado falla con `ok=false`,
`changes=0` y sin sentencias.

## 11. Plan DDL/REST idempotente y wrapper (T-04)

El módulo puro `ddl.py` recibe la configuración cargada, el inventario gold
offline y un snapshot del estado vivo normalizado (`normalize_live_state`):

```json
{
  "catalog_exists": true,
  "schema_exists": true,
  "tables": {"fact_offers": {"table_type": "MANAGED", "columns": ["job_id"], "tags": {"system.certification_status": "certified"}}},
  "metric_views": {"offer_volume": {"type": "METRIC_VIEW", "view_text": "version: 1.1\n...", "tags": {}, "comment": "...", "members": {"total_job_offers": {"comment": "...", "display_name": "...", "synonyms": ["..."], "format": {"number_plain": {"decimal_places": {"type": "MAX", "places": 0}}}}}}},
  "domains": [{"name": "domains/system-general-domain", "tag_key": "system.general_domain", "description": "..."}],
  "pages": [{"name": "pages/<id>", "domain": "domains/system-general-domain", "display_name": "...", "description": "...", "body": "...", "synonyms": [], "state": "DRAFT"}]
}
```

`columns` admite lista de nombres/objetos `{name}` o diccionario; `tags` es un
mapa clave/valor (los tags ajenos se conservan siempre). En `metric_views`,
`comment` y `members` (por campo/medida: `comment`, `display_name`, `synonyms`,
`format`) son opcionales: cuando el snapshot vivo los incluye se comparan con
la configuración; si faltan (snapshot antiguo o sin API 2.1) se compara solo la
definición canónica. El plan devuelve:
`ok`, `changes`, `statements` (SQL en orden de ejecución),
`rest_operations` (operaciones REST que ejecuta el wrapper), `managed_objects`
(`metric_view:*`, `domain:*`, `page:*`), `referenced_objects`
(`gold_table:*`, `system_domain:General`), `summary`, `errors` y `warnings`.
`changes = len(statements) + len(rest_operations)`.

- **Metric views (gestionadas):** YAML renderizado determinista con el catálogo
  concreto (`render.render_metric_view(view, catalog)`, sin `${var.catalog}`).
  Si la metric view falta: `CREATE VIEW <catalog>.gold.<name> WITH METRICS
  LANGUAGE YAML AS $$<yaml>$$`. Si existe con definición viva distinta (se
  normalizan CRLF/LF, espacios exteriores y se acepta el YAML encerrado en
  DDL `... AS $$...$$`): `ALTER VIEW <catalog>.gold.<name> AS $$<yaml>$$`. Si
  coincide: 0 sentencias. Un objeto existente con el mismo nombre que no sea
  metric view es conflicto (falla). La definición viva que devuelve Unity
  Catalog se re-serializa (líneas en blanco, escalares sin comillas, cadenas
  largas plegadas) y `tables get` omite en `view_definition` los metadatos de
  agente; el diff compara primero el texto normalizado y, si difiere, parsea
  ambos YAML con un subconjunto 1.1 propio (sin dependencias) y compara la
  definición ejecutable (`version`, `source`, `filter`, `joins`,
  `dimensions`/`measures` con `name` y `expr`). Los metadatos de agente
  (`comment` de campos, `display_name`, `synonyms`, `format`) y el `comment`
  raíz se leen en solo lectura de `/api/2.1/unity-catalog/tables/<full_name>`
  (`columns[].metadata` y comentarios; verificado en dev T-05) tanto en el CLI
  como en el wrapper, y el diff emite `ALTER VIEW` si difieren. Si el snapshot
  vivo no trae metadatos (p. ej. `--live-state` antiguo) o se quiere forzar el
  cambio de forma determinista, `--force-metric-view-metadata <nombres|all>` /
  el parámetro de job `force_metric_view_metadata` emiten `ALTER VIEW` para las
  metric views indicadas aunque la definición canónica coincida; sin forzado
  la segunda ejecución sigue dando `0 changes` y no se tocan tags ajenos. El
  procedimiento operativo está en `docs/RUNBOOK.md` §9.11.
- **Certificación:** solo se emite `SET TAG ON TABLE <catalog>.gold.<name>
  \`system.certification_status\` = \`certified\`` en tablas gold expuestas y
  metric views cuyo tag falte; si el mismo tag existe con otro valor se emite
  `UNSET TAG` + `SET TAG` solo para nuestra clave. Nunca se borran ni
  modifican tags ajenos.
- **Dominios (gestionados):** el dominio del catálogo está aprobado (decisión
  2026-12-18) y se declara en `ontology/domains.json` (se implementa en dev
  T-06 y prod T-08 junto con las 3 Pages). Si `ontology/domains.json` existe,
  por cada dominio se busca el dominio vivo por `tag_key`: si falta,
  `POST /api/2.0/domains?domain_id=<domain-id>` con `tag_key` y `description`,
  donde `<domain-id>` es el `name` declarado pasado a RFC-1034 (guiones en vez
  de guiones bajos: `job_offers` → `job-offers`); si existe con otra
  descripción, `PATCH /api/2.0/domains/<id>` con `update_mask=description`
  (el recurso vivo se resuelve por `tag_key`, su `name` puede ser
  `domains/<domain-id>`). El resto de campos del dominio (display name,
  sinónimos, objetos) son contrato/alcance y no se aplican por REST (T-01:
  limitaciones de la API); el dominio de sistema `General` no se crea ni
  modifica. Si la escritura REST fallara por permisos o disponibilidad, se
  documentará desviación aprobada y pasos UI en `docs/RUNBOOK.md` (RF-8).
- **Pages (gestionadas, 3 aprobadas):** se resuelve el recurso de dominio
  (`domains/<domain_id>` para dominio declarado o el `name` vivo del dominio
  `system.general_domain` para `General`). La lista
  `GET /api/2.0/knowledge/pages` solo trae el resumen; el lector CLI y el
  wrapper completan cada Page con `GET /api/2.0/knowledge/pages/<id>` para
  comparar `description`, `body`, `synonyms` y `state`. Si la Page no existe (emparejada por
  dominio + `display_name`): `POST /api/2.0/knowledge/pages` con `domain`,
  `display_name`, `description`, `body`, `synonyms` (ES+EN deduplicados) y
  `state`. Si existe y difiere: `PATCH /api/2.0/knowledge/<pages/id>` con
  `update_mask` de los campos cambiados (`description`, `body`, `synonyms`,
  `state`). El nombre de recurso `pages/<id>` lo asigna Unity Catalog.
- **Objetos fuente/referenciados ausentes:** si faltan el catálogo, el esquema
  `gold`, una tabla gold declarada (en metric views, certificación, dominios,
  Pages, agente o benchmark), una columna del inventario gold en la tabla viva
  o una metric view referenciada por certificación/agente no declarada en
  `metric_views/*.json`, o el dominio de sistema `General` cuando una Page lo
  usa, el plan devuelve `ok=false`, `changes=0`, `statements=[]`,
  `rest_operations=[]` y errores; no se aplica nada. Los objetos gestionados
  ausentes sí se crean en el diff.
- **Paridad en dev vs prod:** en producción (cualquier catálogo distinto de
  `job_offers_dev`, en particular `job_offers`) la paridad es estricta y hace
  fallar el job si algún KPI difiere o si falta `benchmark/parity.json`; en
  `job_offers_dev` se calcula contra la misma referencia de prod
  (`benchmark/parity.json`, `data_date 2026-12-16`) en modo informativo/no
  bloqueante y se registra el delta observado (`actual - expected`) por KPI,
  porque dev no es el snapshot de producción (T-05).
- **Wrapper `databricks_notebooks/genie_ontology_apply.ipynb`:** lee el estado
  vivo en el clúster del job con Spark SQL de solo lectura
  (`ddl.build_live_state_queries`: `SHOW CATALOGS/SCHEMAS`,
  `information_schema.tables/columns/table_tags` y `DESCRIBE TABLE EXTENDED ...
  AS JSON` para las metric views declaradas) más `GET` REST de dominios,
  Pages y metadatos de agente de las metric views (`/api/2.1/unity-catalog/
  tables/<full_name>`) con el token de contexto del notebook (nunca SQL
  warehouse). El widget/parámetro `force_metric_view_metadata` (vacío por
  defecto; `all` o nombres separados por comas) se pasa a `ddl.build_plan`.
  Valida y calcula el plan; si falla la validación o falta un objeto fuente,
  falla sin ejecutar nada. Aplica primero las sentencias SQL y después las operaciones
  REST, imprime el resumen sin PII y calcula la paridad de las medidas contra
  `benchmark/parity.json` (`parity.py`, consultas `MEASURE(...)` sobre las
  metric views, con filtros estructurados de los ejemplos RF-10 y del top
  skill; los KPIs solo-export `salary_insights_spain_*` se omiten) con las
  tolerancias declaradas. En producción (`job_offers` y cualquier catálogo
  distinto de `job_offers_dev`) si la paridad no es conforme o falta
  `benchmark/parity.json`, el job falla tras registrar el resumen; en
  `job_offers_dev` la paridad es informativa y no bloquea (T-05).
- **Job del bundle:** `resources/genie_ontology.job.yml`, clave
  `genie_ontology`, sin schedule, parámetro de job `force_metric_view_metadata`
  (default `""`, reenviado a la tarea), tarea `apply_genie_ontology` con
  `catalog: ${var.catalog}` y `config_dir`, clúster de job single-node
  (`Standard_D4ds_v4`, DBR `17.3.x-scala2.13`, `is_single_node: true`), sin SQL
  warehouse y sin tocar el job `elt`.
- **Genie Agent (bundle):** `resources/genie_ontology.genie_space.yml`, clave
  `talent_market_lens`; `bundle deploy -t dev|prod` crea/actualiza el Genie
  space desde `agents/spaces/${var.catalog}.geniespace.json` (`file_path`);
  no ejecuta el job, no ejecuta SQL ni despierta el warehouse (solo asocia el
  `warehouse_id`). El agente no forma parte del plan DDL/REST del wrapper; se
  gestiona con `cli.py agents` + `bundle deploy`. Verificación de solo lectura:
  `databricks genie list-spaces` y `get-space <id> --include-serialized-space`.
  Procedimiento, coste de las preguntas (ventanas SQL) y fallback manual/UI en
  `docs/RUNBOOK.md` §9.12.

Validación/ejecución manual del job: `databricks bundle validate -t dev
--profile vs_code`, `databricks bundle deploy -t dev --profile vs_code`,
`databricks bundle run genie_ontology -t dev --profile vs_code` (T-05; no se
ejecuta desde T-04).

## 12. Fixtures

- `databricks_notebooks/tests/fixtures/genie_ontology/valid/`: configuración
  completa válida y sintética (5 metric views con sus 5 YAML versionados en
  `metric_views/yaml/`, certificación, dominio, Page, agente, 16 preguntas de
  benchmark, paridad de fixture). Sin PII ni valores reales.
- `.../invalid/`: una única metric view (incumple el mínimo de 5, cobertura y
  sincronización YAML) para probar el código de salida 1 de la CLI.
- `.../live/valid_live_state.json`: snapshot sintético del estado vivo que
  coincide con el fixture `valid/` (tablas gold, metric views con su YAML
  renderizado para `job_offers_dev`, dominio declarado `job_offers` con
  recurso vivo `domains/job-offers` y Page existente) para probar la
  idempotencia (0 cambios) del diff DDL/REST.
- `.../convergence_pending.md`: matriz con las 14 filas en `Pendiente` para
  probar `convergence --check` (0) y `--require-green` (1).

Tests offline: `databricks_notebooks/tests/test_genie_ontology_validate.py`
(contrato/CLI), `databricks_notebooks/tests/test_genie_ontology_ddl.py`
(diff/DDL, certificación, dominios/Pages, referencias rotas, paridad, job) y
`databricks_notebooks/tests/test_genie_ontology_agents.py` (agente, dominio,
privacidad, `serialized_space` v2, `.geniespace.json` y recurso bundle).
