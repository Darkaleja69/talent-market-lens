# T-03 — Generador de DDL y diff idempotente (spec 015)

- **Fecha:** 2026-12-17
- **Rama / worktree:** `spec/015-catalog-metadata` · `talent-market-lens-015` (HEAD `68a80e7`)
- **Coste:** 0 € (solo ejecución local; sin red, sin Spark, sin CLI de Databricks, sin SQL warehouse)
- **Alcance:** `ddl.py` puro (biblioteca estándar) y subcomando `cli.py ddl --dry-run` con tests offline.

## Archivos

- Nuevos:
  - `databricks_notebooks/catalog_metadata/ddl.py`: `quote_identifier`, `quote_literal`, `build_plan`, `build_plan_from_directory` y generación de sentencias para catálogo, esquema, tabla y columna.
  - `databricks_notebooks/tests/test_catalog_metadata_ddl.py`: 19 tests offline con pytest y biblioteca estándar, sin Spark ni red; fixtures sintéticos.
  - `specs/015-Catalog-Metadata/evidence/t03-ddl.md`: este informe.
- Modificados:
  - `databricks_notebooks/catalog_metadata/cli.py`: subcomando `ddl --dry-run` con `--metadata-dir`, `--inventory` (por defecto `<metadata-dir>/inventory_reference.json`), `--catalog` y `--json`; docstring de uso.
  - `databricks_notebooks/catalog_metadata/__init__.py`: docstring del paquete.
  - `specs/015-Catalog-Metadata/plan.md`: §3 con la sintaxis SQL exacta, política de tags y CLI `ddl --dry-run`.
  - `specs/015-Catalog-Metadata/evidence.md`: fila de T-03.
- Sin cambios: `specs/015-Catalog-Metadata/tasks.md` (T-03 no marcada), `metadata/` (sin contenido real nuevo), `validate.py`, `loader.py`, `model.py`, `databricks.yml`, notebooks y bundle.

## Decisiones de sintaxis SQL (DBR 17.3)

Sintaxis contrastada con la documentación de Databricks SQL el 2026-12-17
(páginas *COMMENT ON*, *ALTER TABLE*, *ALTER TABLE … COLUMN clause*,
*ALTER CATALOG*, *ALTER SCHEMA*, *STRING type* y *Names*). La ejecución real
contra Unity Catalog queda `[NO VERIFICADO]` hasta T-06.

| Nivel | Comentario | Tags |
|---|---|---|
| Catálogo | `COMMENT ON CATALOG <cat> IS '...'` | `ALTER CATALOG <cat> SET TAGS ('k' = 'v', ...)` |
| Esquema | `COMMENT ON SCHEMA <cat>.<schema> IS '...'` | `ALTER SCHEMA <cat>.<schema> SET TAGS (...)` |
| Tabla | `COMMENT ON TABLE <cat>.<schema>.<tabla> IS '...'` | `ALTER TABLE <cat>.<schema>.<tabla> SET TAGS (...)` |
| Columna | `ALTER TABLE <cat>.<schema>.<tabla> ALTER COLUMN <col> COMMENT '...'` | `ALTER TABLE <cat>.<schema>.<tabla> ALTER COLUMN <col> SET TAGS (...)` |

- **Tabla:** no se usa `ALTER TABLE ... COMMENT` porque la referencia de ALTER
  TABLE de DBR 17.3 no documenta una cláusula de comentario a nivel de tabla
  (solo `ALTER COLUMN ... COMMENT`); la forma documentada para el comentario de
  tabla es `COMMENT ON TABLE relation_name IS '...'`.
- **Columna:** `ALTER TABLE ... ALTER COLUMN ... COMMENT` está documentado en
  la cláusula COLUMN (válido en DBR 17.3, y disponible antes que
  `COMMENT ON COLUMN`, que requiere DBR 16.1+).
- **PK/FK:** `primary_key` y `relationships` son informativas; no se genera
  ningún `ADD CONSTRAINT`, `PRIMARY KEY` ni `FOREIGN KEY` (test explícito).
- **Identificadores:** siempre entre backticks, cada componente por separado
  (`<cat>.<schema>.<tabla>`), con backtick interno duplicado (`` ` `` → ``` `` ```);
  se rechazan vacíos y caracteres de control. Un nombre de catálogo con
  backticks/símbolos se cita como un único identificador (test de inyección).
- **Literales:** comillas simples con escapes documentados de Databricks:
  `\` → `\\`, `'` → `\'`, salto de línea → `\n`, retorno → `\r`, tabulador →
  `\t`, `$` → `\$` (protege frente a sustitución de widgets en notebooks; el
  parser SQL convierte `\$` en `$`). Se rechazan caracteres de control
  restantes (`< 32` y `DEL`). Los valores de tags se citan con el mismo
  `quote_literal`.
- **Tags:** el diff compara el diccionario deseado con el actual y emite
  `SET TAGS` solo con las claves declaradas ausentes o con valor distinto
  (orden alfabético para salida determinista). No se emite `UNSET TAGS`: los
  tags presentes no declarados en la metadata no se tocan (tags ajenos
  intactos). Consecuencia documentada: si una clave declarada se retira de la
  metadata, su tag previo en UC no se borra en la fase 1 (UC soporta
  `UNSET TAGS`, pero se deja fuera por seguridad y para no borrar tags de
  otros equipos); el siguiente run sigue siendo idempotente (0 cambios).
- **Comentarios:** comparación exacta deseado vs actual (`null` y `""` cuentan
  como ausentes); solo se emite la sentencia si el texto difiere. No se
  re-comenta lo igual.
- **Idempotencia:** deseado == actual en los 4 niveles → `ok=true`,
  `statements=[]`, `changes=0`; la CLI imprime `0 changes` y sale 0.

## Seguridad RF-8

Antes de generar cualquier sentencia, `build_plan` ejecuta
`validate.validate_metadata` completa (forma, privacidad, cobertura estricta,
tags, PK/FK informativas y `environment_exceptions`) y comprueba que el
catálogo y los 4 esquemas existen en el inventario del entorno objetivo. Si
cualquier comprobación falla —metadata inválida, catálogo desconocido, esquema
desconocido, tabla declarada ausente sin `environment_exception` aplicable,
columna declarada ausente, estado actual malformado— devuelve `ok=false`,
`statements=[]` y `changes=0`, sin aplicación parcial. Una
`environment_exception` válida para el entorno (p. ej. `["dev"]` en una tabla
solo presente en prod) permite omitir esa tabla en el DDL de dev y se sigue
aplicando en prod; una excepción que cubra todos los entornos, referencie una
tabla no declarada o no cubra el entorno destino falla.

## CLI `ddl --dry-run`

- `python databricks_notebooks/catalog_metadata/cli.py ddl --dry-run --metadata-dir <dir> [--inventory <json>] [--catalog <nombre>] [--json]`
- `--dry-run` es obligatorio (la CLI es offline y nunca aplica cambios).
- Códigos de salida: `0` sin errores (incluido `0 changes`), `1` errores de
  validación/seguridad (sin sentencias), `2` error de lectura/JSON/UTF-8.
- Salida por defecto: una sentencia SQL por línea terminada en `;` (o
  `0 changes`), resumen en español por `stderr`. Con `--json`: informe
  estructurado (`ok`, `catalog`, `environment`, `changes`, `statements`,
  `errors`, `summary`) por `stdout`; en error sin `--json`, `stdout` vacío y
  errores en `stderr`.
- `changes` = número de sentencias generadas; `summary` desglosa
  `catalog_comment`, `catalog_tags`, `schema_comment`, `schema_tags`,
  `table_comment`, `table_tags`, `column_comment`, `column_tags`.

## Comprobaciones ejecutadas

- `python -m pytest databricks_notebooks/tests/test_catalog_metadata_ddl.py databricks_notebooks/tests/test_catalog_metadata_validate.py -q`
  → **70 passed** (19 nuevos + 51 previos; `validate` sin regresiones).
- Filtro RF-8: `python -m pytest databricks_notebooks/tests/test_catalog_metadata_ddl.py -q -k "missing or invalid"`
  → **8 passed, 11 deselected** (tabla/columna/catálogo/esquema ausentes,
  `environment_exception` válida e inválida, metadata inválida y estado actual
  inválido).
- Resto: `python -m pytest databricks_notebooks/tests/test_catalog_metadata_ddl.py -q -k "not missing and not invalid"`
  → **11 passed, 8 deselected** (4 niveles, escape, tags, idempotencia,
  cambios parciales, PK/FK, CLI).
- Fixture sintético temporal fuera del repo (`<tmp>/t03-fixture`):
  - `cli.py ddl --dry-run --metadata-dir .../valid --inventory .../inventory-empty.json`
    → **rc=0**, 40 sentencias (3 primeras: `COMMENT ON CATALOG ...`,
    `ALTER CATALOG ... SET TAGS ...`, `COMMENT ON SCHEMA ...`), resumen
    `DDL calculado para job_offers (prod): 40 cambio(s), 40 sentencia(s).`
  - mismo comando con inventario igual al estado deseado → **rc=0**, salida
    `0 changes`, resumen `0 cambio(s), 0 sentencia(s)`.
  - mismo comando con metadata inválida (falta `managed_by` en tags de
    catálogo) → **rc=1**, sin sentencias, error
    `catalog.tags: falta el tag obligatorio 'managed_by'`; con `--json`
    devuelve `ok=false`, `changes=0`, `statements=[]`.
  - directorio inexistente → **rc=2**, `DDL imposible`.
  - `cli.py validate` con el fixture válido → **rc=0**; con el inválido →
    **rc=1** (sin cambios en el comportamiento previo).
- `cli.py ddl --help` y `cli.py --help` con `PYTHONIOENCODING=cp1252` →
  **rc=0** sin `Traceback` (test en subproceso).

## No verificado / fuera de alcance

- `[NO VERIFICADO]` Ejecución real de las 8 formas de sentencia contra Unity
  Catalog en DBR 17.3 (clúster de job, permisos `MODIFY` en tabla,
  `MANAGE` en catálogo/esquema y `APPLY TAG`, comportamiento en vistas como
  `v_ai_review_sample`): lo valida T-06 en dev con el wrapper del notebook
  (`spark.sql`).
- `[NO VERIFICADO]` Comportamiento real de `DESCRIBE`/`tables get`/`schemas
  get`/`catalogs get` y `SHOW TAGS` al construir el estado actual con la forma
  del inventario (comentarios `null`/`""` y tags) y efecto exacto en el
  historial Delta; T-06/T-07.
- `[NO VERIFICADO]` Lectura del estado actual desde el catálogo vivo en T-06:
  el módulo puro consume la forma del inventario (`comment`/`tags` por nivel);
  el wrapper del notebook debe mapear la salida real de UC a esa forma.
- `[NO VERIFICADO]` Escapado de backticks internos en identificadores contra
  un clúster real (convención de Spark SQL); los nombres reales del proyecto
  cumplen `model.NAME_PATTERN` y no contienen backticks. Queda cubierto por
  tests unitarios de `quote_identifier`.
- `[NO VERIFICADO]` `cli.py ddl --dry-run --metadata-dir databricks_notebooks/catalog_metadata/metadata`
  contra el contenido real: los ficheros `catalog.json` y de esquemas aún no
  existen (se redactan en T-04/T-05); hoy devolvería rc=2. Los tests usan
  fixtures sintéticos.
- `[NO VERIFICADO]` Suite completa de los 620 tests existentes: no lanzada en
  esta tarea (estimada ~47 min); solo se ejecutaron los tests de
  `catalog_metadata` (validate + ddl).
- Coste real: 0 € (solo ejecución local sin red, Spark, CLI de Databricks ni
  SQL warehouse; el warehouse permanece `STOPPED`).
