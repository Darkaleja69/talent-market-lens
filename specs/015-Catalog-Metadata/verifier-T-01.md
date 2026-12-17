# Verificación independiente — T-01 (spec 015, catálogo de metadatos)

- **Fecha:** 2026-12-17
- **Revisor:** subagente `verifier` en contexto fresco
- **Worktree / rama:** `talent-market-lens-015` · `spec/015-catalog-metadata` (base `1c18a9a`)
- **Alcance revisado:** ficheros nuevos de T-01 en `specs/015-Catalog-Metadata/`:
  - `evidence/t01-baseline.md`
  - `evidence/t01-inventory-prod.json`
  - `evidence/t01-inventory-dev.json`
  - fila T-01 de `evidence.md` (línea 9)
- **Fuera de este veredicto:** `spec.md`, `plan.md`, `tasks.md`, `convergence.md` y `verifier-spec-01.md` (revisión de apertura por otro verificador). No hay código en el diff.
- **Restricciones respetadas:** sin red, sin comandos Databricks, sin editar archivos de la tarea; solo lectura local y creación de este informe.

## Veredicto

**APTA CON CAMBIOS** *(veredicto inicial; superado por la re-verificación al final del informe: **APTA**)*

El contenido, el saneado y la coherencia de la línea base y de los inventarios son correctos y verificables offline. Falta un entregable explícito de T-01: `databricks_notebooks/catalog_metadata/metadata/inventory_reference.json` en la ruta fija del plan. No hay ningún hallazgo `BLOQUEANTE` ni fuga de datos sensibles. Se puede cerrar T-01 tras materializar ese fichero (o registrar formalmente la desviación y ajustar las referencias de RF-2/T-02, que es la vía menos recomendable).

## Comandos ejecutados (todos locales, sin red)

- `git status --short`, `git branch --show-current`, `git log --oneline -5`, `git diff --name-only`, `git diff --cached --name-only`, `git ls-files --others --exclude-standard` → no hay cambios ni ficheros nuevos fuera de `specs/`; ningún `.py`, bundle, notebook ni `databricks_notebooks/` tocado.
- `Test-Path databricks_notebooks\catalog_metadata\metadata\inventory_reference.json` → `False`; `databricks_notebooks/catalog_metadata/` no existe.
- Scripts locales con biblioteca estándar de Python (lectura de ambos JSON y de `t01-baseline.md`):
  - inventario de claves de todos los nodos de los JSON;
  - recálculo completo de conteos (tablas, columnas, comentarios, tags, porcentajes) y comparación con los campos declarados y con `summary`;
  - comparación tabla a tabla de `t01-baseline.md` contra ambos JSON (31 filas prod y 28 dev);
  - comparación dev vs prod (objetos exclusivos, columnas/tipos/nulabilidad, orden);
  - búsqueda de duplicados de columnas y de tipos inesperados.
- Búsqueda con expresiones regulares en los dos JSON, `t01-baseline.md` y `evidence.md` de: `owner`, `created_by`, correos, tokens/SAS/secret/password/api_key/bearer, `abfss:`/`wasbs:`/`https?://`/`/mnt/`/`dbfs:`/`s3://`, IDs hex de 32+ caracteres, UUID, números de 12+ dígitos, rutas Windows/POSIX.
- `Select-String` sobre `plan.md` y `convergence.md` solo como contexto (no forman parte del veredicto).

No se ejecutó `pytest`: T-01 es un diff documental sin código ni tests asociados en `tasks.md` (su comando principal es CLI de solo lectura de Databricks + `evidence/t01-baseline.md`). No se ejecutó la CLI de Databricks por la restricción de no usar red.

## Criterios

| # | Criterio | Estado | Evidencia |
|---|---|---|---|
| 1 | Inventarios y baseline saneados: sin `owner`, `created_by`, correos, tokens, SAS, IDs de cuenta/internos ni rutas de almacenamiento | **CUMPLE** | Recorrido de claves de ambos JSON: solo existen `schema_version`, `generated_at`, `source`, `catalog{name,comment,tags,comment_present}`, `ignored_schemas[]{name,comment}`, `summary{...}`, `schemas.{bronze,silver,gold,ops}{comment,tags,table_count,column_count,tables_with_comment,columns_with_comment,tables_with_tags,columns_with_tags,table_comment_coverage_pct,column_comment_coverage_pct,tables}` y por tabla `{table_type,comment,tags,column_count,commented_columns,tagged_columns,columns[]{name,type,nullable,comment,tags}}`. Cero coincidencias en JSON de patrones de correo, SAS/token/secret, rutas (`abfss:`, `https://`, `/mnt/`, etc.), hex de 32+, UUID o dígitos de 12+. En `t01-baseline.md:8` las palabras `owner`/`created_by` aparecen solo en la frase que declara su exclusión; en `evidence.md:5` `SAS` aparece solo en la declaración de no incluir secretos. Las únicas apariciones de `token` en JSON son nombres reales de columnas `input_tokens`/`output_tokens` (`t01-inventory-prod.json:1207`, `t01-inventory-prod.json:3523` y equivalentes en dev), que son metadatos de esquema, no secretos. |
| 2 | Conteos y cobertura de comentarios coherentes con la estructura de los JSON | **CUMPLE** | Recálculo desde los JSON: prod 4+11+12+4 = **31 tablas**, 149+164+122+62 = **497 columnas**; dev 4+10+11+3 = **28 tablas**, 149+159+105+45 = **458 columnas**. Todo `table_count`, `column_count`, `commented_columns`, `tagged_columns`, `tables_with_comment`, `columns_with_comment`, `schemas_with_comment` (prod 3, dev 0) y porcentajes (0,0 %) coincide con lo calculado; `summary` coincide con la suma por esquemas. Las 31 filas de prod y 28 de dev en `t01-baseline.md:80-143` coinciden exactamente (esquema, tabla, tipo, columnas, comentario de tabla) con los JSON. Sin columnas duplicadas. Dev vs prod: 3 objetos exclusivos de prod (`silver.linkedin_companies` 5, `gold.v_ai_review_sample` 17, `ops.ai_review` 17 = 39 columnas; 497−39=458, cuadra con dev); `bronze.indeed` y `bronze.multi_site` solo difieren en orden de columnas; resto de tablas compartidas con mismos nombres/tipos/nulabilidad. Comentario de catálogo prod `Pipeline de ofertas desde scrapers` (`comment_present: true`) y dev `""` (`comment_present: false`), coherente con `t01-baseline.md:50,63,153`. Tags `{}` en todo. `t01-baseline.md:27` (59 tablas = 31+28) y la nota de crecimiento 20/365→31/497 (`t01-baseline.md:68`) son aritméticamente consistentes con `spec.md:34`. |
| 3 | La baseline documenta comandos de solo lectura, warehouse `STOPPED` antes/después y pendientes `[NO VERIFICADO]` (Account Console y spike diferido a T-08) | **CUMPLE** (con salvedades de trazabilidad) | `t01-baseline.md:12-25` lista comandos CLI de lectura (`warehouses list`, `catalogs get`, `schemas list/get`, `tables list/get`, `workspace get-status/list`); `t01-baseline.md:29-36` registra `warehouses list` = `STOPPED` antes y después y declara que no hubo SQL; `t01-baseline.md:158-162` documenta el estado de `/Workspace/.assistant_workspace_instructions.md` como `[NO VERIFICADO]` con la salida observada; `t01-baseline.md:164-169` recoge los tres pendientes de la persona (allowance/budget Account Console, partner-powered AI/privacidad, permiso del fichero) y el spike de `AGENTS.md` en `sync.paths` diferido a T-08, todos `[NO VERIFICADO]`, alineados con `tasks.md:63-68` y `spec.md:17-22,182-199`. La fila de `evidence.md:9` resume comando, resultado, identificador y coste 0 €. Salvedad: `t01-baseline.md:70` afirma que `default` no tiene tablas, pero los JSON solo registran nombre y comentario en `ignored_schemas`, sin recuento que lo respalde (ver hallazgo MENOR). |
| 4 | T-01 no hizo deploy ni SQL ni tocó código | **CUMPLE en el diff; ejecución remota [NO VERIFICADO]** | `git status`/`git diff`/`git ls-files`: solo hay cambios documentales en `specs/` (los movimientos de apertura de spec y los ficheros de evidencia de T-01); no se creó ni modificó ningún fichero en `databricks_notebooks/`, `scrapers-pipeline/`, bundle ni notebooks. La ausencia de deploy/SQL y el estado `STOPPED` se sostienen en lo que declara la evidencia (`t01-baseline.md:29-36`, `evidence.md:9`), pero no se puede comprobar de forma independiente sin red/CLI Databricks. |
| 5 | La evidencia permite construir el inventario de referencia de T-02; `inventory_reference.json` | **NO CUMPLE (parcial)** | Los dos JSON de `evidence/` contienen toda la información necesaria (catálogo, 4 esquemas, 59 tablas, 955 columnas, tipos, nulabilidad, comentarios y tags, `ignored_schemas`) para derivar el fixture de cobertura de T-02. Sin embargo, **no existe** `databricks_notebooks/catalog_metadata/metadata/inventory_reference.json`, ruta fija exigida en `tasks.md:59-62` (`plan.md:19-20`) y usada por el comando verificable de RF-2 (`spec.md:90`) y por `convergence.md`. Ver hallazgo MAYOR. |

## Hallazgos del diff

- **MAYOR** — `specs/015-Catalog-Metadata/tasks.md:59-62` (y ausencia comprobada con `Test-Path` de `databricks_notebooks/catalog_metadata/metadata/inventory_reference.json`) — T-01 pide guardar el inventario de referencia saneado en esa ruta fija del plan (`plan.md:19-20`), pero solo se guardaron `evidence/t01-inventory-prod.json` y `evidence/t01-inventory-dev.json`. La evidencia basta para materializarlo, pero tal cual falta el artefacto que consumen RF-2 (`spec.md:90`) y T-02; además el plan habla de un único `inventory_reference.json` y la evidencia tiene dos ficheros, conviene que T-02 defina la forma final sin romper la ruta.
- **MENOR** — `specs/015-Catalog-Metadata/evidence/t01-baseline.md:70` — afirma que el esquema `default` no tiene tablas, pero los JSON solo registran `ignored_schemas[].name/comment` (`t01-inventory-prod.json`, `t01-inventory-dev.json`), sin recuento ni salida de `tables list default` que lo evidencie; no verificable offline. Para la cobertura estricta de T-02 conviene respaldarlo o matizarlo.
- **INFO** — `specs/015-Catalog-Metadata/evidence/t01-baseline.md:44-50,57-63` — los comentarios de catálogo/esquemas existentes se registran literalmente en español (`Capa bronze: ...`, `Pipeline de ofertas desde scrapers`); es línea base fiel de UC, no metadata nueva, y T-04/T-05 los sustituirán por inglés según `docs/constitution.md:6`.
- **INFO** — `specs/015-Catalog-Metadata/evidence/t01-inventory-prod.json` / `t01-inventory-dev.json` — la forma es `schema_version: "1.0"`, `schemas` como diccionario por nombre y dos ficheros prod/dev; `tags: {}` porque el campo no venía en los GET (`t01-baseline.md:51,64`). T-02 debe fijar el contrato definitivo teniendo en cuenta esta forma.
- **INFO** — `specs/015-Catalog-Metadata/evidence/.gitkeep` — fichero vacío añadido en el mismo grupo; inocuo.

## Cambios de los que debo enterarme

- El inventario usa `null` para "sin comentario" y `""` para "comentario vacío": en prod `ops.comment` es `null`; en dev `bronze/silver/gold.comment` es `""` y `catalog.comment` es `""` con `comment_present: false`. Para el diff/DDL de T-03 esa distinción puede importar (tratar ambos como "sin comentario" o no).
- `ops` no tiene comentario de esquema en ninguno de los dos catálogos; prod tiene comentario en catálogo y en `bronze/silver/gold`; dev no tiene comentario de catálogo ni de esquema.
- Hay 3 objetos que solo existen en prod: `silver.linkedin_companies`, `gold.v_ai_review_sample` y `ops.ai_review` (39 columnas). T-02/T-04/T-05 deben decidir cómo los cubre el catálogo y la cobertura estricta de dev.
- El inventario registra 9 tipos de columna (se incluyen `array<string>`, `date`, `double`, `timestamp`/`timestamp_ntz`, `int` y `bigint`); no hay valores de datos ni muestras.
- `evidence.md` tiene una única fila nueva (T-01) con coste 0 €; no se tocaron `docs/costs.md` ni `AGENTS.md`, coherente con el alcance.

## Fallos verificados y suposiciones

- **Hecho verificado:** los JSON son JSON válidos, sin claves ni valores sensibles según los patrones comprobados; conteos y cobertura coinciden con la baseline; no hay cambios de código en el worktree.
- **Hecho verificado:** `databricks_notebooks/catalog_metadata/metadata/inventory_reference.json` no existe en el worktree.
- **Suposición / no comprobado:** que la ejecución real de CLI reportó exactamente los datos volcados (se asume que el implementador copió las salidas; no se puede contrastar sin red).

## No verificado (`[NO VERIFICADO]`)

- `[NO VERIFICADO]` Salidas reales de `databricks warehouses list` (`STOPPED` antes/después), `catalogs get`, `schemas list/get`, `tables list/get` y `workspace get-status/list`: requieren CLI/red y están prohibidos en esta verificación; se acepta la transcripción de la evidencia.
- `[NO VERIFICADO]` Que no se ejecutara SQL ni deploy durante T-01: solo hay constancia declarativa en `t01-baseline.md:36` y `evidence.md:9`; no hay log de CLI adjunto.
- `[NO VERIFICADO]` Que el esquema `default` esté vacío y que `ignored_schemas` sea la lista completa de esquemas auto-creados.
- `[NO VERIFICADO]` Estado real de `/Workspace/.assistant_workspace_instructions.md`: la propia baseline lo marca `[NO VERIFICADO]` (`t01-baseline.md:162`).
- `[NO VERIFICADO]` Pendientes de la persona: allowance/budget/consumo Genie Code, partner-powered AI features/privacidad y permiso del fichero de instrucciones (`t01-baseline.md:166-168`), y spike de `AGENTS.md` diferido a T-08 (`t01-baseline.md:169`).
- `[NO VERIFICADO]` Coste 0 €: coherente con un diff documental y comandos de lectura declarados, pero no medible offline.

## Re-verificación (correcciones de T-01)

- **Fecha:** 2026-12-17
- **Motivo:** el implementer corrigió los hallazgos de la primera verificación.
- **Ficheros examinados en esta ronda:** `databricks_notebooks/catalog_metadata/metadata/inventory_reference.json` (nuevo, 237 700 bytes), `databricks_notebooks/catalog_metadata/__init__.py` (nuevo, 0 bytes), `specs/015-Catalog-Metadata/evidence/t01-baseline.md` (nuevas líneas 9 y 71), `specs/015-Catalog-Metadata/evidence.md` (fila T-01, línea 9). Sin red ni CLI de Databricks; no se modificó ningún fichero de la tarea. `spec.md`, `plan.md`, `tasks.md`, `convergence.md` y `verifier-spec-01.md` siguen fuera del alcance.
- **Veredicto final:** **APTA** — sin hallazgos `BLOQUEANTE`, `MAYOR` ni `MENOR` abiertos; solo quedan INFO y `[NO VERIFICADO]` no bloqueantes.

### Comandos ejecutados en la re-verificación (locales, sin red)

- `git status --short`, `git log --oneline -3`, `git ls-files --others --exclude-standard`, `Get-ChildItem -Recurse databricks_notebooks\catalog_metadata` → solo ficheros nuevos esperados; ningún fichero versionado modificado y ningún cambio de lógica/bundle/notebooks.
- Script Python (biblioteca estándar) de comparación profunda de `inventory_reference.json` contra `evidence/t01-inventory-prod.json` y `evidence/t01-inventory-dev.json` (catálogo, `comment_present`, tags, `ignored_schemas`, esquemas, tablas, columnas, tipos, nulabilidad, comentarios, contadores y `summary`), más validación de `environment_differences` y de totales.
- Búsqueda regex de saneado en `inventory_reference.json`, `t01-baseline.md` y `evidence.md`: `owner`, `created_by`, correos, SAS/token/secret/password/api_key/bearer, rutas (`abfss:`, `wasbs:`, `https://`, `/mnt/`, `dbfs:`, `s3://`, `gs://`), hex de 32+ caracteres, UUID, secuencias de 12+ dígitos y rutas Windows/POSIX.
- `Measure-Object` sobre `databricks_notebooks/catalog_metadata/__init__.py` → 0 caracteres.

### Estado de cada hallazgo

- **MAYOR (ausencia de `inventory_reference.json`) — RESUELTO.** Existe en la ruta fija `databricks_notebooks/catalog_metadata/metadata/inventory_reference.json`; JSON válido, `provisional: true`, `schema_version: "0.1-provisional"`, `provisional_note` indica que T-02 fija el contrato definitivo y que se mantenga la ruta. `reference` = `job_offers` (prod, `role: reference`); `catalogs` contiene `job_offers` y `job_offers_dev` (dev, `role: secondary`), con `schema_version`, `generated_at`, `source`, `notes` y `environment_differences` en inglés. La comparación profunda contra ambos inventarios de evidencia no encontró diferencias: mismos comentarios/`comment_present`/tags de catálogo, mismos esquemas y tablas (31/497 en prod, 28/458 en dev), mismas columnas con `name`/`type`/`nullable`/`comment`/`tags`, mismos contadores por esquema y `summary`, `ignored_schemas` idénticos (solo nombre y comentario). `environment_differences` coincide con lo calculado: 3 objetos solo en prod (`silver.linkedin_companies` 5, `gold.v_ai_review_sample` 17, `ops.ai_review` 17), ninguno solo en dev, `same_column_names_types_and_nullability: true`, `column_order_differs` en `bronze.indeed` y `bronze.multi_site`.
- **MAYOR — saneado del nuevo JSON — RESUELTO/CUMPLE.** Cero coincidencias de los patrones de `owner`, `created_by`, correos, SAS/tokens/secretos, rutas de almacenamiento, IDs hex/UUID, números de 12+ dígitos o rutas locales. Las claves y valores pueden consultarse sin riesgo; `source` solo cita rutas relativas de `specs/015-Catalog-Metadata/evidence/`. Las únicas apariciones de `token` siguen siendo nombres reales de columnas (`input_tokens`/`output_tokens`), metadatos de esquema.
- **MENOR (`t01-baseline.md:70` afirmaba que `default` no tiene tablas sin respaldo) — RESUELTO.** Ahora `t01-baseline.md:71` dice que `ignored_schemas` registra los esquemas auto-creados solo con nombre y comentario, sin recuento de tablas en los JSON de evidencia; `notes` del fixture lo repite. Se eliminó la afirmación no respaldada.
- **INFO (comentarios existentes en español) — SE MANTIENE INFO.** Es línea base fiel de UC (`Capa bronze: ...`, `Pipeline de ofertas desde scrapers`); T-04/T-05 los sustituirán por inglés. No es defecto de T-01.
- **INFO (dos ficheros vs uno) — RESUELTO.** El fixture provisional agrupa ambos catálogos por nombre y las notas documentan que T-02 puede validar ambos o separarlos sin cambiar nombres de campo; la forma provisional queda explícita.
- **INFO (`.gitkeep` vacío) — SE MANTIENE INFO.** Inocuo.
- **Otros cambios observados:** `t01-baseline.md:9` añade la referencia al fixture provisional y `evidence.md:9` incluye `databricks_notebooks/catalog_metadata/metadata/inventory_reference.json` en el identificador; coherente con el nuevo artefacto. `databricks_notebooks/catalog_metadata/__init__.py` está vacío (0 bytes): marcador de paquete sin lógica, aceptable para T-01 y necesario para T-02; no es código de lógica.

### Alcance y cumplimiento (re-verificación)

| Criterio | Estado | Evidencia |
|---|---|---|
| Inventario de referencia en ruta fija y coherente con evidencia | **CUMPLE** | Comparación profunda sin diferencias; totales 31/497 y 28/458; `environment_differences` correcto; `provisional_note` y `notes` documentan la provisionalidad para T-02. |
| Nuevo JSON saneado | **CUMPLE** | Cero coincidencias regex en `inventory_reference.json`; recorrido de claves limitado a metadatos de catálogo/esquema/tabla/columna y estructura provisional. |
| Corrección del hallazgo MENOR | **CUMPLE** | `t01-baseline.md:71` reformulado; `notes` del fixture alineadas. |
| Sin cambios fuera de alcance | **CUMPLE** | `git status`/`ls-files`: solo ficheros nuevos `databricks_notebooks/catalog_metadata/__init__.py`, `databricks_notebooks/catalog_metadata/metadata/inventory_reference.json` y los de `specs/015-Catalog-Metadata/evidence*`; sin cambios en `databricks.yml`, notebooks, tests ni pipeline. |
| Sin red, sin SQL, sin deploy, sin código de lógica | **CUMPLE en alcance local; ejecución remota [NO VERIFICADO]** | El JSON declara derivación offline de los inventarios de T-01; `__init__.py` vacío; no hay artefactos de ejecución. El estado real de UC/warehouse no se puede comprobar offline. |

### `[NO VERIFICADO]` (se mantiene)

- `[NO VERIFICADO]` Salidas reales de la CLI de Databricks de T-01 (warehouse `STOPPED` antes/después, `catalogs/schemas/tables` GET, `workspace get-status/list`) y que no se ejecutara SQL/deploy: sin red/CLI en verificación. El fixture se ha contrastado contra los JSON de evidencia, no contra Unity Catalog en vivo.
- `[NO VERIFICADO]` Que los esquemas `default` e `information_schema` no contengan tablas objeto de cobertura: ahora se documenta explícitamente que no hay recuento en la evidencia (`t01-baseline.md:71` y `notes`), pendiente de decisión/forma definitiva en T-02.
- `[NO VERIFICADO]` Estado real de `/Workspace/.assistant_workspace_instructions.md` (`t01-baseline.md:160-163`), pendientes de la persona (allowance/budget Genie Code, partner-powered AI/privacidad, permiso del fichero) y spike de `AGENTS.md` diferido a T-08.
- `[NO VERIFICADO]` Coste 0 €: coherente con el alcance documental y de solo lectura, no medible offline.

### Veredicto final

**APTA.** Los hallazgos MAYOR y MENOR de la primera revisión están resueltos y verificados offline; no queda ningún `BLOQUEANTE` abierto. Procede commitear T-01 y continuar con T-02, que fijará la forma definitiva de `inventory_reference.json`.
