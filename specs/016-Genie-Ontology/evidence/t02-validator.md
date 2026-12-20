# T-02 — Contrato de ontología, validador puro y CLI (+ tests)

- **Fecha:** 2026-12-18
- **Rama / worktree:** `spec/016-genie-ontology` · `talent-market-lens-016` (HEAD `f0a627d` + cambios T-02 en working tree, sin commit)
- **Alcance:** contrato de ficheros de `databricks_notebooks/genie_ontology/`, módulo puro (`model`, `loader`, `validate`, `render`, `ddl`, `cli`), fixtures válidos/inválidos, tests offline, evidencia y ajuste del contrato en `plan.md`/`convergence.md`.
- **Coste:** **0 €** — sin red, sin Spark, sin SQL warehouse, sin deploy, sin jobs, sin escrituras en Unity Catalog, sin dependencias nuevas (biblioteca estándar + pytest).

## 1. Decisiones de contrato

1. **Formato de metric views:** **JSON estructurado como fuente única
   editable** (`metric_views/<name>.json`) y **YAML 1.1 renderizado
   determinista y versionado en el repo** (`metric_views/yaml/<name>.yaml`),
   alineado con la decisión de la persona del 2026-12-17 ("definición YAML
   versionada en el repo"). No se usa PyYAML ni parser YAML propio: las cadenas
   se emiten como literales JSON entre comillas dobles (subconjunto válido de
   YAML), con orden de claves e indentación fijos. El YAML es un artefacto
   derivado auditable (sin doble verdad): `cli.py render --config-dir <dir>` lo
   regenera (y elimina YAML obsoletos) y `validate` / `render --check`
   comprueban que cada YAML existe y coincide byte a byte con
   `render_versioned_metric_view(json)` (normalizando CRLF/LF del checkout; el
   render usa LF). El YAML versionado usa `${var.catalog}` como catálogo
   (`source: "${var.catalog}.gold.fact_offers"`); el job de T-04 sustituye el
   placeholder por el catálogo destino o re-renderiza desde el JSON.
   Correspondencia: `dimensions` del JSON → `fields:` del YAML; `parity_kpi` es
   interno y no se renderiza; `display_name`/`synonyms` de la view a nivel raíz
   son metadatos del contrato (el YAML solo admite `comment` a nivel raíz).
   Sin features > DBR 17.3: la validación rechaza `OVER` (ventanas),
   `PARTITION BY` (LOD), `QUALIFY`, parámetros `:param` y `${...}`, y wildcards
   de identificador (`source.*`) **fuera de literales y comentarios SQL**; las
   cadenas como `RLIKE(location_country, '.*Spain')` o literales con `OVER (...)`
   son válidas.
2. **Layout definitivo:** `metric_views/<name>.json` + `metric_views/yaml/
   <name>.yaml`, `certification.json`, `ontology/domains.json`,
   `ontology/pages/*.json` (JSON en lugar de `.md` con front matter),
   `agents/{agent.json,instructions.md,sample_questions.json,joins.json}`,
   `benchmark/{questions.json,parity.json}`. Documentado en
   `databricks_notebooks/genie_ontology/README.md`.
3. **Validación parcial vs final:** `validate --config-dir <dir>` valida todas
   las secciones presentes con todas sus reglas; exige la sección núcleo
   `metric_views` (obligatoria desde T-03) y reporta el resto de secciones
   ausentes (certificación, dominios, Pages, agentes, benchmark) como avisos.
   `validate --require-complete` convierte cada sección ausente en error: es la
   validación final estricta (la usará el job/DDL de T-04 y el cierre). Un
   fichero presente con JSON `null` o `{}` es una sección **presente pero
   inválida** (error de forma), nunca se trata como ausente; un directorio sin
   ninguna sección es siempre error.
4. **Certificación y objetos gestionados/referenciados:** `certification.json`
   con `tag_key = system.certification_status` y `tag_value = certified`; solo
   tablas `gold` existentes en el inventario offline + todas las metric views
   declaradas; nunca `bronze`/`silver`/`ops`; una metric view referenciada no
   declarada (en certificación, agente o dominios/Pages) es referencia rota.
   `managed_objects` (metric views, dominios, Pages) vs `referenced_objects`
   (tablas gold) se exponen en el resumen de validación y en el plan
   `ddl --dry-run` (RF-4).
5. **Inventario offline de gold:** se reutiliza
   `databricks_notebooks/catalog_metadata/metadata/gold.json` (no se duplica);
   `fact_offers` tiene 48 columnas. `GeoCountry`/`GeoRegion` se rechazan como
   columnas (son derivadas solo del export PBI) y las referencias a columnas se
   validan contra tablas origen y joins declarados.
6. **Privacidad:** se escanean todas las cadenas de los ficheros cargados
   (JSON, YAML versionado y Markdown) con las reglas de la 015 (correos,
   teléfonos, URLs con credenciales, tokens/SAS/API keys, `Bearer`,
   asignaciones, UUIDs, hex largos) más la columna de descripción interna
   prohibida (`model.FORBIDDEN_COLUMNS`), sin reproducir el valor en el error.
   Única excepción documentada: la explicación en prosa de
   `benchmark/parity.json` en sus campos `privacy` y `notes` (T-01 explica por
   qué la columna queda fuera); el SQL y el resto de campos de `parity.json` se
   escanean igual.
7. **Benchmark:** 15–20 preguntas, 5 categorías (`routing`,
   `offers_companies`, `salary`, `skills`, `ai_trend`), bilingüe ES/EN,
   `expected`/`tolerance`/`owner`/`status`, `filters`/`tables`/`joins`,
   ≥ 50 % complejas (2+ filtros, join o 2+ tablas), 4 ejemplos obligatorios
   marcados con `mandatory_example` y dimensiones exigidas (`role_country_month`,
   `skill_role_country`, `company_skill`, `ai_remote_country`). Las dimensiones
   de filtros/`group_by` y las tablas de `joins` deben estar declaradas en las
   metric views; las skills exigen `fact_offer_skills` + `dim_skill_list` y
   dimensiones `skill`/`skill_category`.
8. **CLI definitiva:** `validate --config-dir [--gold-metadata] [--require-complete]`,
   `render --config-dir [--check]`, `ddl --dry-run --config-dir [--catalog]
   [--gold-metadata] [--json]` y `convergence --check <md> [--require-green]`
   (14 RF, lógica portada de la 015 sin tocar `catalog_metadata`). En T-02
   `ddl --dry-run` es un **stub** documentado que valida y devuelve
   `changes: 0`, `statements: []` sin aplicar nada; el DDL real y el job se
   implementan en T-04 (que deberá usar `require_complete=True`).
9. **Notas/limitaciones conocidas (INFO):** la cobertura obligatoria de KPIs
   son los 17 `REQUIRED_DASHBOARD_KPIS`; el resto de KPIs de `parity.json`
   pueden añadirse como medidas adicionales y T-03 confirma la lista. En
   `agents/joins.json` las columnas de `on` se validan cuando ambos lados son
   tablas gold; con metric views se completará en T-04/T-06. En objetos de
   dominio/Page el campo `schema` solo se admite en `type: "table"`.
10. **Fixtures:** `databricks_notebooks/tests/fixtures/genie_ontology/valid/`
    (configuración sintética completa: 5 metric views + 5 YAML versionados,
    certificación, dominio, Page, agente, 16 preguntas con 14 complejas/87,5 %,
    paridad de fixture), `.../invalid/` (1 metric view sin YAML; incumple
    mínimo, cobertura y sincronización) y `.../convergence_pending.md` (14 RF en
    `Pendiente`). Sin PII ni valores reales.

## 2. Validaciones implementadas

- **Forma:** claves obligatorias/permitidas y tipos en todas las secciones;
  `schema_version = 1`; JSON estricto (sin claves duplicadas ni `NaN`/`Infinity`);
  ficheros presentes con JSON `null`/`{}` son errores de forma (no ausencias).
- **Metric views:** 5–8 ficheros; nombre = fichero; `display_name`, `comment`
  y sinónimos ES/EN no vacíos en view, dimensiones y medidas; `format` de
  medida válido; `parity_kpi` único y existente en `parity.json`; cobertura de
  los 17 `REQUIRED_DASHBOARD_KPIS`; cobertura de las 13 dimensiones
  obligatorias; joins con alias únicos/reservados y columnas existentes;
  expresiones SQL sin columnas desconocidas, sin features > DBR 17.3 (`OVER`,
  `PARTITION BY`, `QUALIFY`, parámetros, wildcards de identificador fuera de
  literales), sin `GeoCountry`/`GeoRegion` y sin la columna prohibida; capa
  `gold` y tabla existente; view de skills con `fact_offer_skills` +
  `dim_skill_list`; **YAML versionado presente y sincronizado byte a byte**
  (sin huérfanos; CRLF de checkout normalizado).
- **Sinónimos:** listas `es` y `en` no vacías, sin idiomas desconocidos,
  duplicados dentro del idioma, >10 únicos en total o >255 caracteres.
- **Paridad:** forma de `parity.json` (fecha, fuente, 4 tolerancias con
  `absolute`/`note`, KPIs con `id` único, `value`, `tolerance`, `data_date`
  coherente, `dashboard_ref`, opcionales), 17 KPIs obligatorios; el
  `parity.json` real de T-01 (33 KPIs, `data_date 2026-12-16`) valida sin
  cambios y pasa el escáner de privacidad sin errores.
- **Privacidad:** reglas de la 015 + columna prohibida; sin eco de valores.
- **Certificación:** tag de sistema y valor `certified`; solo tablas `gold`
  existentes y todas las metric views declaradas; sin duplicados; referencias
  de agente a views/tablas declaradas y certificadas; recuento ≤ 50 objetos.
- **Dominios/Pages:** forma, nombres únicos, `tag_key`, sinónimos, objetos
  (`catalog` = `${var.catalog}`, `schema` = `gold`, `table` gold existente,
  `metric_view` declarada, `agent` coincidente; `schema` solo en `table`),
  Pages con dominio declarado, estado `DRAFT`/`PUBLISHED`, `body` no vacío y
  `related_objects` válidos.
- **Agentes:** `agent.json`, `instructions.md`, `sample_questions.json` (≥4
  bilingües), `joins.json` (lados table/metric_view, cardinalidad, columnas de
  `on` existentes en tablas gold) y referencias certificadas.
- **Benchmark:** 15–20 preguntas, 5 categorías, bilingüe, ids únicos,
  `filters` con operadores/dimensiones declaradas, `tables`/`joins` gold y
  cruces soportados por metric views, `group_by`, `expected` (incluida
  referencia `parity.json#kpi`), `tolerance`, `owner`, `status`, ≥50 %
  complejas y 4 ejemplos obligatorios con sus dimensiones.
- **Convergencia:** matriz 14 RF de la 016 (cabecera, filas únicas, estados,
  comando, evidencia para `En curso`/`Verde`/`Desviación aprobada`,
  `--require-green`).
- **Render:** salida determinista, catálogo sustituido (incluido
  `${var.catalog}`), `fields:`/`measures:`, joins anidados, formato,
  comillas/escapes, sinónimos ES→EN deduplicados, sin `parity_kpi`, sin
  tabuladores, catálogo inválido rechazado; `render` regenera/verifica los
  YAML versionados.

## 3. Comandos ejecutados y resultados

| Comando | Resultado |
|---|---|
| `python -m pytest databricks_notebooks/tests/test_genie_ontology_validate.py -q` | **97 passed** |
| `python -m pytest databricks_notebooks/tests/test_genie_ontology_validate.py -q -k load` | 18 passed |
| `... -k metric_view` / `-k synonyms` / `-k privacy` / `-k parity` | 31 / 5 / 5 / 11 passed |
| `... -k "domains or pages"` / `-k certification` / `-k benchmark` / `-k convergence` / `-k cli` / `-k render` | 8 / 6 / 11 / 11 / 15 / 9 passed |
| `python databricks_notebooks/genie_ontology/cli.py validate --config-dir databricks_notebooks/tests/fixtures/genie_ontology/valid --require-complete` | **rc=0**; 5 metric views, 16 preguntas, 1 dominio, 1 Page; 0 avisos |
| `python databricks_notebooks/genie_ontology/cli.py validate --config-dir databricks_notebooks/tests/fixtures/genie_ontology/invalid` | **rc=1**; 5 errores (mínimo 5–8 views, KPIs, dimensiones, join de skills y YAML versionado ausente) |
| `python databricks_notebooks/genie_ontology/cli.py validate --config-dir databricks_notebooks/genie_ontology` | **rc=1** esperado en T-02: solo existe `benchmark/parity.json` de T-01 y falta la sección núcleo `metric_views` (T-03); 1 error |
| `python databricks_notebooks/genie_ontology/cli.py validate --config-dir databricks_notebooks/genie_ontology --require-complete` | **rc=1** esperado: 6 secciones obligatorias ausentes (`metric_views`, `certification`, `domains`, `pages`, `agents`, `benchmark_questions`) |
| `python databricks_notebooks/genie_ontology/cli.py render --check --config-dir databricks_notebooks/tests/fixtures/genie_ontology/valid` | **rc=0**; `YAML versionado sincronizado: 5 fichero(s)` |
| `python databricks_notebooks/genie_ontology/cli.py ddl --dry-run --config-dir databricks_notebooks/tests/fixtures/genie_ontology/valid --catalog job_offers_dev` | **rc=0**; `0 changes`, 0 sentencias, stub T-02 sin aplicar nada |
| `python databricks_notebooks/genie_ontology/cli.py convergence --check specs/016-Genie-Ontology/convergence.md` | **rc=0**; 14/14 RF con comando, evidencia y estado |
| `python databricks_notebooks/genie_ontology/cli.py convergence --check specs/016-Genie-Ontology/convergence.md --require-green` | **rc=1** esperado: filas en `Pendiente` hasta T-11 |
| `python databricks_notebooks/genie_ontology/cli.py convergence --check databricks_notebooks/tests/fixtures/genie_ontology/convergence_pending.md --require-green` | **rc=1** esperado (fixture no verde) |
| Subconjunto offline completo de `databricks_notebooks/tests` (20 ficheros sin Spark: 13 `test_ai_*` puros, `test_bronze_summary`, 4 `test_catalog_metadata_*`, `test_enrich_pure`, `test_genie_ontology_validate`) | **490 passed** (43,51 s) |
| `python -m pytest databricks_notebooks/tests -q` | **788 passed, 5 skipped** (1672,49 s = 27:52; ejecutada antes de las correcciones de T-02; no se re-ejecutó por duración; el fichero T-02 y el subconjunto offline se re-ejecutaron después) |

## 4. `[NO VERIFICADO]`

- Ejecución real del YAML renderizado en Unity Catalog (`CREATE/ALTER VIEW ...
  WITH METRICS LANGUAGE YAML`) en el clúster del job: T-05.
- DDL real (metric views, `SET TAG ON TABLE ... system.certification_status`,
  dominios/Pages) y job `genie_ontology` del bundle: T-04/T-05/T-07 (en T-02
  `ddl --dry-run` es stub con 0 cambios).
- Contenido real de metric views y sus YAML versionados, certificación,
  dominios/Pages, agentes y benchmark: T-03/T-04/T-06/T-08/T-09 (los fixtures
  son sintéticos).
- Paridad viva contra el export/dashboard y refresco de `parity.json`: T-03 y
  T-05/T-07.
- Permisos de escritura de certificación/dominios/Pages: T-05/T-06 (heredado
  de T-01).
- `convergence --require-green` sobre la matriz real: verde solo en T-11.
- Suite completa con Spark tras las correcciones de T-02: no re-ejecutada por
  duración (~28 min); se re-ejecutó el subconjunto offline completo (20
  ficheros, 490 passed) y el fichero de tests T-02 (97 passed).
