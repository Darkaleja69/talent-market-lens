# T-08 — Instrucciones para Genie Code y sincronización de `AGENTS.md` (spec 015)

- **Fecha:** 2026-12-17
- **Rama / worktree:** `spec/015-catalog-metadata` · `talent-market-lens-015`
- **Perfil CLI:** `vs_code` (Databricks CLI v1.21.0)
- **Alcance:** bloque de `AGENTS.md` aprobado por la persona, `AGENTS.md` en `sync.paths` del bundle, corrección de la frase de `sync` en `docs/RUNBOOK.md` §9.1, tests offline de documentación, sincronización verificada en dev con `workspace get-status` y prueba acotada de Genie Code ejecutada por la persona en la UI (descubrimiento de `AGENTS.md` observado).
- **Coste:** **0 €** de SQL y de clústeres. Sin runs de job, sin SQL, sin despertar el SQL warehouse y sin deploy de prod. La prueba acotada de Genie Code consumió allowance; su uso/consumo queda `[NO VERIFICADO]` (Account Console sin dashboard de billing desplegado; no se inventan cifras).
- **Decisiones aplicadas (2026-12-17):** solo se sincroniza `AGENTS.md` al workspace; **no** se crea ni versiona `.assistant_workspace_instructions.md` ni `databricks_notebooks/AGENTS.md` en T-08. El plan B no fue necesario porque Genie Code descubrió `AGENTS.md` en dev. Existe la carpeta `.assistant` en el workspace, pero no el fichero `.assistant_workspace_instructions.md`.

## Archivos nuevos y modificados

- **Modificado:** `AGENTS.md` — insertado el bloque aprobado `## Datos (Genie Code)` tras `## Proyecto` (8 viñetas: catálogos prod/dev, enrutado a `gold`, tablas preferidas, columnas `ai_*`, paridad con Power BI, frescura/cadencia, fuente de verdad y reglas, gobierno y privacidad).
- **Modificado:** `databricks.yml` — añadido `AGENTS.md` a `sync.paths`:
  ```diff
   sync:
     paths:
       - databricks_notebooks
  +    - AGENTS.md
  ```
- **Modificado:** `docs/RUNBOOK.md` §9.1 — corregida la frase del sync para reflejar ambos paths:
  - Antes: `` `sync` is limited to `databricks_notebooks`, so a deploy uploads only what the job runs. ``
  - Ahora: `` `sync` includes `databricks_notebooks` and `AGENTS.md`, so a deploy uploads the job notebooks and the workspace instructions file, not the rest of the repository. ``
  - No se añadió todavía la sección del paso manual de T-09.
- **Nuevo:** `databricks_notebooks/tests/test_catalog_metadata_docs.py` — 6 tests offline (biblioteca estándar + pytest; sin PyYAML, sin Spark, sin red, sin subprocess de Databricks):
  - `test_agents_md_data_block_has_inline_genie_routing` (conceptos inline del bloque; bloque acotado; no copia comentarios/columnas de la metadata JSON).
  - `test_agents_md_links_and_referenced_paths_exist` (rutas a metadata, docs y recurso del job `catalog_metadata`; job sin `schedule`).
  - `test_databricks_yml_sync_paths_include_agents_md` (`sync.paths` exactamente `databricks_notebooks` y `AGENTS.md`; sin `specs`/`docs`/raíz).
  - `test_docs_privacy_scan_has_no_secrets_or_pii` (reglas de privacidad del validador; en `docs/costs.md` se excluye solo la regla de teléfono por un falso positivo aritmético del patrón, documentado en el test).
  - `test_costs_record_spec_015_job_in_docs_costs_md` (sección de la Spec 015 en `docs/costs.md`, coste estimado, `STOPPED`, 0 sesiones SQL, `[NO VERIFICADO]` y evidencias T-06/T-07; compatible con `-k "costs or runbook"`).
  - `test_runbook_sync_paths_mention_agents_md` (RUNBOOK §9.1 menciona `databricks_notebooks` y `AGENTS.md` y ya no afirma que el sync se limite a `databricks_notebooks`; compatible con `-k "costs or runbook"`).
- **Nuevo:** `specs/015-Catalog-Metadata/evidence/t08-genie-instructions.md` (esta evidencia).
- **Modificado:** `specs/015-Catalog-Metadata/evidence.md` (fila T-08).
- **No modificados:** `specs/015-Catalog-Metadata/tasks.md`, `specs/015-Catalog-Metadata/convergence.md`, `specs/015-Catalog-Metadata/spec.md` y `plan.md` (el orquestador los actualizará tras verificación y prueba de UI).

## Tests locales ejecutados

| Comando | Resultado |
|---|---|
| `python -m pytest databricks_notebooks/tests/test_catalog_metadata_docs.py -q` | **6 passed** |
| `python -m pytest databricks_notebooks/tests/test_catalog_metadata_docs.py -q -k "costs or runbook"` | **2 passed, 4 deselected** |
| `python -m pytest databricks_notebooks/tests/test_catalog_metadata_state.py databricks_notebooks/tests/test_catalog_metadata_validate.py databricks_notebooks/tests/test_catalog_metadata_ddl.py -q` | **84 passed** |

## Verificación de bundle y sincronización en dev (resultados saneados)

```text
databricks warehouses list --profile vs_code -o json   # antes
  -> 1 warehouse, state=STOPPED (all_stopped=True)

databricks bundle validate -t dev --profile vs_code
  -> Name: talent-market-lens
     Target: dev
     Workspace Path: /Workspace/Users/<usuario>/.bundle/talent-market-lens/dev
     Validation OK! (rc=0)

databricks bundle summary -t dev --profile vs_code -o json
  -> workspace.file_path = /Workspace/Users/<usuario>/.bundle/talent-market-lens/dev/files

databricks bundle deploy -t dev --profile vs_code
  -> rc=0
     Files: 3 uploaded, 0 deleted
     Resources: 0 created, 0 changed, 0 deleted, 3 unchanged
     (sin ejecutar jobs; sin SQL; el deploy solo sincroniza ficheros y actualiza definiciones)

databricks workspace get-status "<workspace.file_path>/AGENTS.md" --profile vs_code -o json
  -> object_type=FILE
     path=/Workspace/Users/<usuario>/.bundle/talent-market-lens/dev/files/AGENTS.md

databricks warehouses list --profile vs_code -o json   # después
  -> 1 warehouse, state=STOPPED (all_stopped=True)
```

- No se ejecutó `bundle run`, ni SQL, ni deploy prod. El job semanal `elt` no se ejecutó.
- La ruta exacta del notebook desplegado de la 015 en el workspace (objeto `NOTEBOOK`; el
  workspace no usa la extensión `.ipynb` en la ruta) es:
  `/Workspace/Users/<usuario>/.bundle/talent-market-lens/dev/files/databricks_notebooks/catalog_metadata_apply`.
  Verificada con `workspace get-status` sobre `<workspace.file_path>/databricks_notebooks/catalog_metadata_apply`.

## Estado de configuración y pendientes

- **Descubrimiento de `AGENTS.md` en dev:** **observado** en la prueba acotada de la persona
  (2026-12-17). `workspace get-status` confirma además que `AGENTS.md` está sincronizado
  (`object_type=FILE`). Genie Code dijo explícitamente: «Todo esto lo he sacado del AGENTS.md
  del proyecto. No he consultado la definición real de los jobs en el workspace.»
- **Genie Code / “Genie One”:** **habilitado** en el workspace. La persona pudo abrir el
  notebook en dev y ejecutar la prueba con Genie Code.
- `[NO VERIFICADO]` **Allowance/budget/consumo de Genie Code:** Account Console sin dashboard
  de billing desplegado; la persona no ve cifras; no se inventan valores.
- `[NO VERIFICADO]` **Política de privacidad / partner-powered AI features:** la persona no
  pudo aportar el detalle de la política aplicable; Genie Code está habilitado en el workspace.
- **`.assistant_workspace_instructions.md`:** existe la carpeta `.assistant` en el workspace,
  pero **no** el fichero `.assistant_workspace_instructions.md`; no se crea ni se versiona
  (decisión de la persona). El plan B no aplica porque el descubrimiento de `AGENTS.md` se
  observó; solo se plantearía si el descubrimiento fallara.
- `[NO VERIFICADO]` **Uso/consumo real de Genie Code en la prueba:** allowance no visible en
  Account Console. El coste de SQL está confirmado en **0 €** (warehouse `STOPPED`).

## Resultado de la prueba acotada de Genie Code en dev (ejecutada por la persona)

### Condiciones

- **Solo dev:** catálogo `job_offers_dev`; prueba ejecutada sin consultar producción (`job_offers`).
- **Sin SQL:** no se ejecutó ninguna consulta ni se despertó el SQL warehouse; Genie Code
  indicó que consultó solo metadatos de Unity Catalog sin lanzar consultas.
- **Sin datos reales/PII:** no se pegaron `description_clean`, valores de ofertas, correos,
  nombres, tokens, SAS ni IDs de cuenta; las preguntas fueron solo sobre metadatos, enrutado y reglas.
- **Consumo acotado:** exactamente los 2 prompts indicados; allowance/uso `[NO VERIFICADO]`
  (no visible en Account Console).
- **Notebook abierto en la UI:** `/Workspace/Users/<usuario>/.bundle/talent-market-lens/dev/files/databricks_notebooks/catalog_metadata_apply`
  (objeto `NOTEBOOK`, sin extensión `.ipynb` en la ruta), **sin adjuntar `AGENTS.md` manualmente**.

### Prompts exactos

1. `En el catálogo job_offers_dev, ¿qué tabla gold uso para analizar ofertas y salarios y qué significa que ai_confidence sea NULL?`
2. `¿Dónde está la fuente de verdad de los comentarios/tags de metadatos y qué job los aplica? ¿Cuándo se actualiza gold y cuándo se publica el dashboard público?`

### Respuestas saneadas

- **Respuesta 1 (resumen literal saneado):** usa
  `job_offers_dev.gold.fact_offers` (una fila por oferta deduplicada, clave `job_id`);
  consultó solo metadatos de Unity Catalog sin lanzar consultas ni despertar el warehouse.
  Salarios: `SalaryMinAnnual_EUR`, `SalaryMaxAnnual_EUR` y `SalaryMidAnnual_EUR` anuales
  convertidos a EUR con `dim_currency`; filtrar `salary_quality = 'ok'` (el valor en EUR puede
  ser NULL si la moneda es desconocida); `is_salary_available` no garantiza salario convertido
  válido; series temporales con `posted_date`/`PostedYearMonth`/`IsValidPostingDate`.
  `ai_confidence` NULL = sin extracción IA (también `ai_extracted_at`/`ai_model`/`ai_prompt_version`
  NULL) o abstención total (no 0 ni baja confianza).
- **Respuesta 2 (resumen literal saneado):** fuente de verdad = JSON en
  `databricks_notebooks/catalog_metadata/metadata/` (`catalog.json`, `bronze.json`, `silver.json`,
  `gold.json`, `ops.json`), resultado en Unity Catalog; job `catalog_metadata` idempotente, sin
  schedule, deploy con bundle y ejecución manual (`docs/RUNBOOK.md`); gold cada domingo 23:00
  `Europe/Madrid` (el job semanal actualiza bronze/silver, extracción IA y reconstruye gold
  aunque falle la IA; foto semanal, no tiempo real; cierre en `ops.run_metrics`); dashboard
  público lunes 01:00 UTC con `.github/workflows/dashboard.yml`, no despliega si
  `meta.json.data_date` tiene más de 8 días.
- **Fuente citada por Genie Code:** «Todo esto lo he sacado del AGENTS.md del proyecto. No he
  consultado la definición real de los jobs en el workspace.»

### Conformidad con los criterios

- **Enrutado y `ai_confidence` (prompt 1): CUMPLE.** Enruta a `gold` con `fact_offers`, grano
  de una fila por oferta deduplicada (clave `job_id`) y explica `ai_confidence = NULL` como
  sin extracción IA o abstención total, no 0 ni baja confianza; además detalla columnas de
  salario, `dim_currency`, `salary_quality` y series temporales. No lanzó consultas.
- **Fuente de verdad, job y frescura (prompt 2): CUMPLE.** Identifica el JSON versionado en
  `databricks_notebooks/catalog_metadata/metadata/` con sus 5 ficheros, el resultado en Unity
  Catalog, el job `catalog_metadata` idempotente sin schedule y de ejecución manual, el job
  semanal domingos 23:00 `Europe/Madrid` con reconstrucción de gold y `ops.run_metrics`, y el
  dashboard lunes 01:00 UTC con `meta.json.data_date` > 8 días.
- **Descubrimiento de `AGENTS.md`:** **observado.** La persona abrió el notebook en dev sin
  adjuntar `AGENTS.md` manualmente y Genie Code citó explícitamente el `AGENTS.md` del proyecto.
  El contenido nuevo/exclusivo del bloque de instrucciones que aparece en las respuestas es la
  fuente de verdad JSON (`databricks_notebooks/catalog_metadata/metadata/`) y el job
  `catalog_metadata` (sin schedule, deploy y ejecución manual); la cadencia del dashboard
  (lunes 01:00 UTC) ya estaba en `AGENTS.md` antes de T-08. Las respuestas son conformes a
  `AGENTS.md` y a los metadatos de Unity Catalog.
- **Sin SQL y coste:** Genie Code indicó que solo consultó metadatos de Unity Catalog sin
  lanzar consultas. Verificación del orquestador tras la prueba:
  `databricks warehouses list --profile vs_code -o json` → 1 warehouse, `STOPPED`,
  `num_clusters=0`. Coste de la prueba: **0 €** de SQL; uso de Genie Code `[NO VERIFICADO]`
  (allowance no visible).

### Conclusión

**Prueba acotada superada:** descubrimiento de `AGENTS.md` en dev **observado**, respuestas
conformes a `AGENTS.md` y a los metadatos de Unity Catalog, sin SQL ni despertar el warehouse y
con coste 0 €. No se necesita plan B: no se crea ni versiona `.assistant_workspace_instructions.md`
ni `databricks_notebooks/AGENTS.md`. Quedan `[NO VERIFICADO]` el allowance/consumo de Genie Code
y la política de privacidad/partner-powered AI features; el orquestador actualizará `tasks.md` y
`convergence.md` tras esta evidencia.

## Correcciones tras la verificación (`verifier-T-08.md`)

- **M-1:** ajustada la redacción de conformidad de descubrimiento: el contenido nuevo/exclusivo
  del bloque que Genie Code refleja es la fuente de verdad JSON
  (`databricks_notebooks/catalog_metadata/metadata/`) y el job `catalog_metadata` (sin
  schedule/manual), además de la cita explícita de `AGENTS.md`; la cadencia del dashboard
  (`01:00 UTC`) ya estaba en `AGENTS.md` antes de T-08. Se mantiene la conclusión de
  descubrimiento observado.
- **M-2:** separadas en `test_catalog_metadata_docs.py` las rutas documentadas en el bloque
  (deben aparecer en el bloque y existir) de la comprobación del recurso del job
  `resources/catalog_metadata.job.yml` (existe, contiene `catalog_metadata` y `notebook_path`,
  sin `schedule`), eliminando la aserción vacua.
- **M-3:** `_metadata_comments()` devuelve ahora todos los comentarios no vacíos de
  `catalog.json`, `bronze.json`, `silver.json`, `gold.json` y `ops.json` (catálogo, esquemas,
  tablas y columnas; sin umbral de longitud) y el test exige que ninguno aparezca en el bloque;
  el bloque actual no copia ninguno.
- **M-4:** la sección del paso manual de `catalog_metadata` en `docs/RUNBOOK.md` queda diferida
  a T-09; no se añade en esta corrección.
- **Tests tras las correcciones:** `pytest test_catalog_metadata_docs.py -q` → **6 passed**;
  `-k "costs or runbook"` → **2 passed, 4 deselected**; regresión 015 (state + validate +
  ddl) → **84 passed**.
