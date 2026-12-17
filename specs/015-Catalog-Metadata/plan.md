# Plan técnico — spec 015 (catálogo de metadatos para Genie Code)

> Abierto el 2026-12-17. Rama `spec/015-catalog-metadata`, worktree
> `talent-market-lens-015`, base `main` (`1c18a9a`). Sustituye a
> `plan-draft.md` con las decisiones confirmadas por la persona.

## 1. Arquitectura en una frase

Un fichero de metadatos JSON en el repo → módulo puro que valida y genera el
diff/DDL → notebook/tarea del job propio del bundle → Unity Catalog (dev y
prod), con verificación por CLI de solo lectura y sin SQL warehouse.

## 2. Fuente de verdad

- Ruta: `databricks_notebooks/catalog_metadata/metadata/` con:
  - `catalog.json` para el comentario y tags del catálogo.
  - `bronze.json`, `silver.json`, `gold.json`, `ops.json` (un fichero por
    esquema).
  - `inventory_reference.json` (snapshot de referencia para tests offline; se
    regenera en T-01/T-04/T-05 si el esquema cambia).
- Formato: **JSON** (biblioteca estándar; sin PyYAML ni dependencias nuevas).
- Contenido en inglés. Sin datos reales, PII ni secretos.
- Una sola fuente: la UI se usa para mirar; si alguien edita a mano, el
  siguiente run lo sobrescribe.

### Contrato JSON definitivo (fijado en T-02)

`catalog.json`:

```json
{
  "comment": "Central analytical catalog for Talent Market Lens job offer data.",
  "tags": {"domain": "job_offers", "managed_by": "talent-market-lens"}
}
```

`<esquema>.json` (`bronze.json`, `silver.json`, `gold.json`, `ops.json`):

```json
{
  "schema": "gold",
  "comment": "Business-ready (gold) tables for the job offers model.",
  "tags": {"layer": "gold", "domain": "job_offers", "managed_by": "talent-market-lens"},
  "exclusions": [
    {"object": "some_test_table", "reason": "Temporary 013 test object"}
  ],
  "environment_exceptions": [
    {"object": "v_ai_review_sample", "environments": ["dev"],
     "reason": "Prod-only view; it is not created in the dev catalog."}
  ],
  "tables": {
    "fact_offers": {
      "comment": "One row per job offer...",
      "grain": "One row per offer (JobID)",
      "use_when": ["market questions", "salary analysis"],
      "avoid_when": ["raw debugging (use bronze/silver)"],
      "freshness": "updated by the weekly job (Sun 23:00 Europe/Madrid)",
      "caveats": ["..."],
      "known_quality": "Optional known quality note.",
      "tags": {"layer": "gold", "domain": "job_offers", "managed_by": "talent-market-lens"},
      "primary_key": ["JobID"],
      "relationships": [
        {"columns": ["JobID"], "references": "gold.fact_offer_skills.JobID"}
      ],
      "columns": {
        "JobID": {"comment": "Unique offer identifier.", "tags": {"sensitivity": "none"}},
        "description_clean": {"comment": "Cleaned plain-text description...", "tags": {"sensitivity": "internal"}}
      }
    }
  }
}
```

El snippet es un extracto parcial: la tabla referenciada
`gold.fact_offer_skills` debe declararse también en la metadata real (el
validador exige que toda tabla/columna referenciada exista en el fichero).

Campos y reglas (validados por `catalog_metadata/validate.py`; campos
desconocidos, claves JSON duplicadas y columnas duplicadas sin distinguir
mayúsculas fallan):

- `catalog.json`: obligatorios `comment` y `tags`. No fija nombre de catálogo:
  se aplica a `${var.catalog}`.
- `<esquema>.json`: obligatorios `schema` (= nombre del fichero), `comment`,
  `tags` y `tables`; opcionales `exclusions` y `environment_exceptions` (listas
  vacías por defecto). `exclusions` exige `object` y `reason` no vacíos para
  tablas vivas que no se describen; excluir un objeto inexistente o describirlo
  y excluirlo a la vez es error.
- Tabla: obligatorios `comment`, `grain` (empieza por `One row per…`),
  `use_when`, `avoid_when`, `freshness`, `caveats`, `tags` y `columns`;
  opcionales `primary_key`, `relationships` y `known_quality`. `primary_key` es
  una lista de columnas declaradas; cada relación es
  `{"columns": [...], "references": "<schema>.<table>.<column>"}` y la
  tabla/columna destino debe existir en la metadata. PK/FK son **informativas**
  y se quedan documentadas en el fichero; no se aplican como `ADD CONSTRAINT`
  en la fase 1 (decisión de la persona, 2026-12-17).
- Columna: obligatorios `comment` y `tags`; opcionales `unit`, `allowed_values`,
  `provenance`, `contract` y `confidence` (p. ej. en las columnas de IA de la
  013: contrato y confianza/abstención).
- Tags: claves permitidas `layer`, `domain`, `sensitivity`, `freshness`,
  `managed_by`. Obligatorios por nivel: catálogo `domain` + `managed_by`;
  esquema y tabla `layer` (= nombre del esquema) + `domain` + `managed_by`;
  columna `sensitivity`. Valores: `layer` ∈ {bronze, silver, gold, ops};
  `domain` `[a-z][a-z0-9_]*`; `sensitivity` ∈ {none, internal, confidential,
  restricted}; `freshness` ∈ {daily, weekly, monthly, manual, static};
  `managed_by` = `talent-market-lens`. Son texto plano visible en UC: señalizan
  gobierno, no ocultan valores sensibles.
- Textos en inglés, no vacíos y con longitudes acotadas (`model.TEXT_LIMITS`);
  sin secretos, PII, tokens, SAS, correos, teléfonos, URLs con credenciales ni
  valores reales de ejemplo.
- **Excepciones por entorno:** el mismo origen JSON se valida contra
  `job_offers` (prod) y `job_offers_dev` (dev). `environment_exceptions` declara
  `{"object": "<tabla>", "environments": ["dev"], "reason": "..."}` para que una
  tabla declarada pueda estar ausente en el entorno indicado sin fallar; el
  objeto debe estar declarado en `tables` del fichero y el motivo no vacío. Los
  3 objetos solo presentes en prod (`silver.linkedin_companies`,
  `gold.v_ai_review_sample`, `ops.ai_review`) se declararán así en su fichero
  de esquema (T-04/T-05), registrando el motivo. Una tabla declarada ausente sin
  excepción para ese entorno sigue siendo error (RF-8). Una excepción no puede
  cubrir todos los entornos permitidos (`dev` y `prod`) ni amparar una tabla que
  no existe en ningún catálogo del inventario.
  - **Alcance en la aplicación viva (T-06):** con un inventario vivo de un solo
    catálogo (el job lee únicamente el catálogo destino con
    `information_schema`), se omite la comprobación «tabla de
    `environment_exceptions` ausente en todos los catálogos del inventario»,
    porque no hay otro catálogo en el inventario con el que contrastar (en dev
    las 3 tablas solo-prod con excepción `dev` no existen por diseño). Esa
    comprobación sigue activa offline cuando el inventario contiene varios
    catálogos (fixture de referencia/CLI); el rechazo de excepciones que
    cubren todos los entornos y la cobertura estricta de tablas/columnas vivas
    no cambian.
- **Inventario de referencia:** se mantiene la forma del fixture de T-01
  (`reference.catalog`, `catalogs.<nombre>.environment`,
  `schemas.<esquema>.tables.<tabla>.columns[].name`); `--catalog` elige el
  catálogo a validar (por defecto, `reference.catalog`). La cobertura es
  estricta en dev y prod (sin modo `allow_unlisted`): toda tabla/columna viva
  debe estar descrita o excluida con motivo, y una tabla/columna declarada que
  no exista en el inventario falla salvo excepción de entorno justificada.

## 3. Componentes

1. **Módulo puro `databricks_notebooks/catalog_metadata/`**
   - `__init__.py`, `model.py` / `loader.py`: leer y validar forma del JSON.
   - `validate.py`: cobertura estricta contra el inventario de referencia (o el
     inventario vivo), textos no vacíos, longitudes razonables, ausencia de
     secretos/PII, sin columnas duplicadas, excepciones justificadas, avisos
     claros.
   - `ddl.py`: calcula diff deseado (metadata) vs actual (inventario del
     catálogo/entorno elegido) y genera sentencias SQL idempotentes (solo lo
     que cambia; si no hay cambios, lista vacía y contador 0). Sintaxis de
     Databricks contrastada con la documentación el 2026-12-17 para DBR 17.3 y
     ejecutada en dev en T-06 (la rama de reemplazo con `UNSET TAG ON COLUMN`
     en columna de vista solo tiene test unitario y queda `[NO VERIFICADO]` en
     vivo):
     - Catálogo: `COMMENT ON CATALOG <cat> IS '...'` y
       `ALTER CATALOG <cat> SET TAGS ('k' = 'v', ...)`.
     - Esquema: `COMMENT ON SCHEMA <cat>.<schema> IS '...'` y
       `ALTER SCHEMA <cat>.<schema> SET TAGS (...)`.
     - Tabla: `COMMENT ON TABLE <cat>.<schema>.<tabla> IS '...'` (el
       `ALTER TABLE ... COMMENT` de tabla no está documentado en DBR 17.3) y
       `ALTER TABLE <cat>.<schema>.<tabla> SET TAGS (...)`; en vistas,
       `COMMENT ON TABLE <cat>.<schema>.<vista>` y
       `ALTER TABLE <cat>.<schema>.<vista> SET TAGS (...)` funcionan igual.
     - Columna de tabla: `ALTER TABLE <cat>.<schema>.<tabla> ALTER COLUMN <col> COMMENT '...'`
       y `ALTER TABLE <cat>.<schema>.<tabla> ALTER COLUMN <col> SET TAGS (...)`.
     - Columna de vista (DBR 17.3 rechaza `ALTER TABLE <vista> ALTER COLUMN`
       con `EXPECT_TABLE_NOT_VIEW`): ``COMMENT ON COLUMN <cat>.<schema>.<vista>.<col> IS '...'``
       y ``SET TAG ON COLUMN <cat>.<schema>.<vista>.<col> `key` = `value` ``;
       si una clave declarada ya existe con un valor distinto, se emite antes
       ``UNSET TAG ON COLUMN <cat>.<schema>.<vista>.<col> `key` ``, porque
       `SET TAG ON COLUMN` falla si la clave ya está asignada.
     - Identificadores entre backticks (backtick interno duplicado); literales
       con comillas simples escapando `\`, `'`, `\n`, `\r`, `\t` y `$`; se
       rechazan caracteres de control.
     - Tags: solo se emite `SET TAGS` (o `SET TAG ON COLUMN` en columna de
       vista) con las claves declaradas ausentes o con valor distinto; no se
       emite `UNSET TAGS` ni se borran tags presentes no declarados (tags ajenos
       intactos; si se retira una clave de la metadata, su tag previo en UC no
       se elimina en la fase 1). La única excepción puntual es
       ``UNSET TAG ON COLUMN ... `key` `` antes de ``SET TAG ON COLUMN ... `key` = `value` ``
       al reemplazar un tag declarado ya existente en una columna de vista.
       PK/FK no se aplican.
     - Antes de generar el diff ejecuta la validación completa (forma,
       privacidad, cobertura estricta y excepciones de entorno) y exige que el
       catálogo y los 4 esquemas existan en el inventario actual; cualquier
       error devuelve `ok=false`, lista de sentencias vacía y 0 cambios (sin
       aplicación parcial).
   - `cli.py`: T-02 fija `validate --metadata-dir <dir> [--inventory <json>]
     [--catalog <nombre>]` (por defecto usa
     `<metadata-dir>/inventory_reference.json` y el catálogo de referencia;
     salida 0 válido, 1 errores de validación, 2 error de lectura/JSON) y
     `convergence --check <convergence.md> [--require-green]` (13 filas
     RF-1..RF-13; comando siempre obligatorio, evidencia obligatoria en
     `En curso`/`Verde`/`Desviación aprobada`; `--require-green` exige todas
     las filas en `Verde` o `Desviación aprobada`). T-03 añade
     `ddl --dry-run --metadata-dir <dir> [--inventory <json>] [--catalog <nombre>] [--json]`
     (salida 0 sin errores —incluido `0 changes`—, 1 errores de validación y
     2 error de lectura; por defecto imprime las sentencias SQL y `0 changes`,
     con `--json` el informe estructurado; la CLI es offline y `--dry-run` es
     obligatorio). Los subcomandos se usan en T-06/T-07/T-09.
   - Tests offline con pytest y fixtures; sin Spark ni red en el módulo puro.
2. **Wrapper de ejecución** (notebook del bundle, p. ej.
   `databricks_notebooks/catalog_metadata_apply.ipynb`)
   - Obtiene el estado actual (DESCRIBE/Spark SQL en el clúster del job), llama
     al módulo y ejecuta solo los cambios. La lógica de negocio vive en el
     módulo (constitución, regla 3).
3. **Job del bundle `resources/catalog_metadata.job.yml`**
   - Job independiente, **sin schedule**, clave `catalog_metadata`, nombre
     p. ej. `Catalog Metadata`.
   - Una tarea `apply_catalog_metadata` con `catalog: ${var.catalog}` y ruta a
     los metadatos sincronizados.
   - Clúster de job single-node equivalente al del proyecto (`Standard_D4ds_v4`,
     DBR 17.3.x-scala2.13, `is_single_node: true`); runtime con capacidad
     `COMMENT`/`SET TAGS`.
   - `run_as`: se reutiliza la identidad configurada en el bundle (en `prod`,
     `${workspace.current_user.userName}`; el perfil `vs_code` autentica a la
     persona). Sin grants nuevos previsibles.
   - No toca el job semanal `elt`.
4. **Instrucciones para Genie Code**
   - Sincronizar `AGENTS.md` (y, si aplica, `databricks_notebooks/AGENTS.md`)
     añadiéndolo a `sync.paths` del bundle; verificar que Genie Code lo
     descubre desde un notebook del bundle (**T-08**, decisión 2026-12-17).
   - Añadir al `AGENTS.md` un bloque breve orientado a datos: qué catálogo es
     prod vs dev, enrutado de preguntas (gold para analítica, silver/bronze
     solo depuración, export PBI para paridad con el informe), reglas de
     frescura y enlaces a la fuente de verdad.
   - Opcional: instrucciones de workspace si la persona (admin) quiere
     crearlas/editarlas en la UI; su contenido debe vivir también en el repo
     para no perderlo.
   - Recordar que Genie Code no busca proactivamente detalles referenciados:
     poner en `AGENTS.md` lo esencial, no solo punteros.

## 4. Flujo de aplicación y política de errores

1. Cargar y validar la metadata localmente contra la lista de objetos vivos
   (inventario de tablas/columnas del catálogo destino).
2. Calcular diff deseado vs actual; si no hay cambios, terminar con "0 changes".
3. Aplicar primero lo validado; si un objeto declarado no existe o faltan
   columnas o hay objetos vivos sin describir ni excluir:
   - prod y dev: fallar la validación y no aplicar cambios (política estricta
     con exclusiones explícitas y justificadas);
   - modo `allow_unlisted` descartado (decisión 2026-12-17).
4. Registrar contadores (tablas/columnas comentadas/etiquetadas, omitidas,
   errores) en la salida del run; no anotar datos sensibles.
5. Idempotencia: el segundo run debe terminar con 0 cambios.

Coste: solo DBU del clúster del job unos minutos; sin SQL warehouse. Anotar en
`docs/costs.md` el primer run real.

## 5. Flujo dev → prod y operativa

1. Abrir spec 015 con la 013 fusionada; refrescar la línea base (inventario de
   tablas/columnas de dev y prod) en T-01.
2. Implementar módulo + tests + contenido (T-02 a T-05).
3. `databricks bundle validate -t dev --profile vs_code`, deploy dev y
   `databricks bundle run catalog_metadata -t dev --profile vs_code` (nombre
   exacto del recurso a fijar en T-06).
4. Verificar con CLI de solo lectura y, si toca, con Genie Code en dev.
5. PR/revisión; deploy prod con aprobación y ejecutar el job de prod; verificar
   lo mismo en `job_offers`.
6. Documentar en RUNBOOK el paso manual tras cambios de esquema/descripciones.

## 6. Verificación y evidencia (sin SQL, sin despertar el warehouse)

- Estado del warehouse antes y después:
  `databricks warehouses list --profile vs_code -o json` → `STOPPED`.
- Comentarios de tablas/columnas:
  `databricks tables get <catalog>.<schema>.<table> --profile vs_code -o json`
  o `databricks tables list <catalog> <schema> --profile vs_code -o json`.
- Comentario/tags de esquema/catálogo:
  `databricks schemas get <catalog>.<schema> -p vs_code -o json` y
  `databricks catalogs get <catalog> -p vs_code -o json`.
- Prueba de Genie Code: pregunta acotada en un notebook (anotar allowance/uso
  antes y después si la Account Console lo permite; no pegar IDs/tokens).
- Evidencia saneada en `specs/015-Catalog-Metadata/evidence/`; sin salida con
  correos, IDs de cuenta ni tokens.

## 7. Riesgos y mitigaciones

| Riesgo | Mitigación |
|---|---|
| Catálogo desactualizado tras cambios de esquema | RUNBOOK con paso manual; test de cobertura contra inventario; incluir en checklist de release de cada spec que toque tablas |
| `ALTER` frecuentes ensucian historial Delta/operaciones | Aplicar solo diffs; no ejecutar el job si no hay cambios |
| Dev tiene objetos extra de pruebas de 013 | Exclusiones explícitas y justificadas; refresco de línea base en T-01 antes de redactar |
| Contenido de 365+ columnas: volumen y calidad | Redacción por capas, revisable, sin inventar; apoyarse en contratos/código y salida de `DESCRIBE`; validación de no vacío/no PII |
| Privacidad: Genie Code puede enviar muestras/salidas | No poner datos reales/PII en comentarios; revisar ajustes de privacidad y allowance (persona, T-01/T-08) |
| Coste de Genie Code | Budget/alcance del workspace; preguntas de prueba mínimas; anotar uso |
| Duplicar la fuente de verdad | UC manda para descripciones; el repo es el origen que las aplica; `AGENTS.md` solo enruta y da reglas, no copia columnas |
| `AGENTS.md` no se descubre en workspace | Spike T-08: probar sync paths y jerarquía de descubrimiento; plan B: instrucciones de workspace administradas desde el repo con procedimiento |

## 8. Coste estimado

- Coste monetario de la fase 1: 0 € de tokens de IA; DBU del clúster del job
  de metadatos por ejecución (medir y registrar en `docs/costs.md`).
- Cero SQL warehouse. Si se usa Genie Code, consumirá allowance/uso de Genie
  Code (medir en Account Console; `[NO VERIFICADO]` importe hoy).

## 9. Fase 2 (solo esquema, no se implementa en 015)

- Metric views sobre `gold` para los KPIs principales, con display names,
  sinónimos ES/EN y formato (YAML 1.1/DBR 17.3+ para agent metadata).
- Un Genie Agent/Space de demostración sobre las vistas/gold; recordar límite
  de tablas y coste del warehouse (~0,43 €/despertar); aprobación previa.
