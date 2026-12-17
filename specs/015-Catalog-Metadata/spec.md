# Especificación funcional: catálogo de metadatos versionado para Genie Code

> **Abierta el 2026-12-17.** Rama `spec/015-catalog-metadata`, creada desde
> `main` (`1c18a9a`, con la spec 013 fusionada) en el worktree
> `talent-market-lens-015`. Sustituye al borrador movido desde
> `specs/013-Governed-AI-Extraction/pre-spec-015-catalog-metadata/` (visible en
> el historial Git en `1c18a9a`).
>
> **Decisiones confirmadas por la persona (2026-12-17):**
> - Nombre de la spec: `specs/015-Catalog-Metadata/`.
> - Formato del catálogo: **JSON** con biblioteca estándar (sin dependencias
>   nuevas).
> - Claves/relaciones (PK/FK) **solo documentadas en el fichero**; no se aplican
>   constraints en Unity Catalog en la fase 1.
> - Cobertura estricta en dev y prod con **exclusiones explícitas y
>   justificadas** en el propio catálogo (sin modo `allow_unlisted`).
> - El spike de sincronización de `AGENTS.md` con el bundle se hace en **T-08**,
>   no en T-01.
> - Los puntos de Account Console (allowance/budget de Genie Code,
>   *partner-powered AI features*, privacidad y permisos para
>   `.assistant_workspace_instructions.md`) los revisa la persona y se quedan
>   `[NO VERIFICADO]` hasta que aporte los datos.
>
> **Coste:** 0 € de tokens de IA en fase 1. Solo DBU del clúster del job de
> metadatos por ejecución (se medirá y anotará en `docs/costs.md`); SQL
> warehouse siempre `STOPPED`.

## Contexto y objetivo

Genie Code (workspace de Databricks) usa como contexto los nombres, esquemas,
descripciones y comentarios de Unity Catalog, además del código abierto y las
instrucciones del workspace. Al abrir la spec, el catálogo del proyecto tiene
**0 comentarios en tablas y columnas** (línea base inicial medida el
2026-12-16: 20 tablas / 365 columnas en prod y 28 tablas / 458 columnas en dev;
se refresca en T-01 tras el merge de la 013), `ops` ni siquiera tiene comentario
de esquema, `AGENTS.md` no está en el workspace que lee Genie Code y no hay
instrucciones de workspace.

La persona quiere que la IA reconozca qué datos usar ante consultas de negocio,
con contexto completo del proyecto, sin despertar el SQL warehouse y sin
depender de ediciones manuales en Catalog Explorer.

**Objetivo (resultado único):** un **catálogo de metadatos versionado en Git y
aplicado de forma idempotente a Unity Catalog** (dev y prod, esquemas `bronze`,
`silver`, `gold` y `ops`) mediante un job propio del bundle, con todo el
contexto de tablas y columnas (estructura, semántica, operación y gobierno) y
con las instrucciones necesarias para que Genie Code las use; verificable sin
SQL warehouse y sin coste de tokens.

## Fuera de alcance (fase 1)

- Genie Agents/Spaces y el SQL warehouse: no se usan ni se despiertan.
- Metric views y sinónimos ES/EN: fase 2, con aprobación y presupuesto de
  warehouse aparte.
- Modificación de datos, reescritura de tablas o cambios de esquema.
- Aplicar constraints PK/FK en Unity Catalog (solo quedan documentadas en el
  fichero de metadatos).
- Editar comentarios a mano en Catalog Explorer como fuente de verdad.
- Mezclar este trabajo en el job semanal (`elt`).
- Poner PII, secretos, tokens, SAS ni muestras de datos reales en la metadata.

## Historias de usuario

- Como persona, quiero preguntar a Genie Code por los datos del proyecto y que
  sepa qué tabla usar, qué significa cada columna y qué limitaciones tiene.
- Como mantenedora, quiero cambiar una descripción en un PR y aplicarla con un
  job repetible, sin tocar la UI ni el job semanal.
- Como recién llegada, quiero que el catálogo explique grano, claves, frescura y
  reglas de uso sin abrir cinco notebooks.

## Requisitos funcionales (EARS)

Cada requisito incluye el comando o prueba verificable que se usará en
`convergence.md`. Los comandos son los previstos al abrir la spec; T-02/T-03
fijan el nombre final de los tests y del módulo y, si cambian, actualizan
`convergence.md` manteniendo la prueba equivalente.

- **RF-1 — Fuente única versionada.** Cuando se cambie un comentario o una
  etiqueta, el sistema deberá tomarlo de los ficheros JSON versionados en
  `databricks_notebooks/catalog_metadata/metadata/` (catálogo y un fichero por
  esquema), que serán la única fuente de verdad; los cambios se revisan por PR.
  *Verificable con:*
  `python databricks_notebooks/catalog_metadata/cli.py validate --metadata-dir databricks_notebooks/catalog_metadata/metadata`
  y `python -m pytest databricks_notebooks/tests/test_catalog_metadata_validate.py -q -k load`.

- **RF-2 — Cobertura.** El catálogo deberá describir el catálogo, los 4
  esquemas, todas las tablas y todas las columnas vivas de `job_offers` y
  `job_offers_dev`, con excepciones explícitas y justificadas declaradas en el
  propio catálogo. *Verificable con:*
  `python databricks_notebooks/catalog_metadata/cli.py validate --metadata-dir databricks_notebooks/catalog_metadata/metadata --inventory databricks_notebooks/catalog_metadata/metadata/inventory_reference.json`
  y `python -m pytest databricks_notebooks/tests/test_catalog_metadata_validate.py -q -k coverage`.

- **RF-3 — Contenido de cada tabla.** El catálogo deberá incluir, para cada
  tabla, propósito, grano ("one row per…"), claves y relaciones informativas,
  casos de uso ("use when / avoid when"), frescura/cadencia, caveats y, si
  procede, calidad conocida, en inglés. *Verificable con:*
  `python -m pytest databricks_notebooks/tests/test_catalog_metadata_validate.py -q -k table_content`.

- **RF-4 — Contenido de cada columna.** El catálogo deberá incluir una
  descripción en inglés por columna (unidad, nulabilidad, valores permitidos si
  aplican, procedencia) y, en las columnas de IA de la 013, contrato,
  confianza/abstención; sin PII ni valores reales de ejemplo. *Verificable con:*
  `python -m pytest databricks_notebooks/tests/test_catalog_metadata_validate.py -q -k "column_content or privacy"`.

- **RF-5 — Etiquetas y gobierno.** El catálogo deberá declarar etiquetas de UC
  (capa, dominio, sensibilidad/PII, `managed_by=talent-market-lens`, etc.) y
  documentar qué tablas/columnas no deben usarse o exponerse (p. ej.
  `description_clean` no va al export web; SAS nunca). *Verificable con:*
  `python -m pytest databricks_notebooks/tests/test_catalog_metadata_validate.py -q -k tags`
  y, tras el job, `databricks tables get <catalog>.<schema>.<table> --profile vs_code -o json`.

- **RF-6 — Validación offline.** El sistema deberá ofrecer un módulo puro con
  tests (biblioteca estándar y pytest) que valide esquema del fichero, cobertura
  frente al inventario de referencia, textos no vacíos y longitudes razonables,
  ausencia de secretos/PII, columnas duplicadas y generación de DDL. *Verificable
  con:* `python -m pytest databricks_notebooks/tests/test_catalog_metadata_validate.py databricks_notebooks/tests/test_catalog_metadata_ddl.py -q`.

- **RF-7 — Job de aplicación.** Cuando se ejecute el job de metadatos, este
  deberá aplicar comentarios (catálogo, esquema, tabla y columna) y tags a
  `${var.catalog}` de forma idempotente, aplicando solo lo que cambie. Será un
  job propio del bundle, sin schedule, con clúster de job (nunca SQL warehouse).
  *Verificable con:* `databricks bundle validate -t dev --profile vs_code`,
  `databricks bundle run catalog_metadata -t dev --profile vs_code` dos veces
  (segunda con 0 cambios) y evidencia `evidence/t06-dev-run.md`.

- **RF-8 — Seguridad de ejecución.** Si el catálogo declara un objeto que no
  existe o la validación falla, el job deberá no aplicar cambios y mostrar el
  error; no bloqueará el job semanal porque no forma parte de él. *Verificable
  con:* `python -m pytest databricks_notebooks/tests/test_catalog_metadata_ddl.py -q -k "missing or invalid"`
  y evidencia del modo de error en `evidence/t03-ddl.md`.

- **RF-9 — Entornos.** El mismo origen deberá aplicarse en dev y prod mediante
  el target del bundle y `${var.catalog}`; dev se ejecutará y verificará antes
  que prod. Los objetos que solo existen en prod (3 tras T-01) se declararán
  con `environment_exceptions` justificadas en el JSON de su esquema, sin
  duplicar el origen. *Verificable con:* `databricks bundle validate -t dev|prod --profile vs_code`,
  ejecuciones documentadas en `evidence/t06-dev-run.md` y
  `evidence/t07-prod-run.md`, y verificación CLI de ambos catálogos.

- **RF-10 — Instrucciones para Genie Code.** El repo deberá aportar
  instrucciones concisas para Genie Code (vía `AGENTS.md` sincronizado al
  workspace y/o instrucciones de workspace versionadas) con enrutado de
  preguntas, tablas preferidas y reglas de uso, sin duplicar la metadata de UC
  como fuente de verdad. *Verificable con:*
  `python -m pytest databricks_notebooks/tests/test_catalog_metadata_docs.py -q`,
  diff aprobado de `AGENTS.md`, comprobación del fichero en el workspace
  (`databricks workspace get-status <ruta> --profile vs_code -o json`) y prueba
  acotada de Genie Code en `evidence/t08-genie-instructions.md`.

- **RF-11 — Verificación sin coste.** La verificación se deberá hacer por
  CLI/API de solo lectura y/o job cluster; el SQL warehouse deberá permanecer
  `STOPPED` antes y después. La evidencia queda en `evidence/`, sin
  tokens/SAS/datos sensibles. *Verificable con:*
  `databricks warehouses list --profile vs_code -o json` antes y después, y
  `tables get` / `schemas get` / `catalogs get` documentados en evidencia.

- **RF-12 — Coste y operación.** El primer run deberá medir y registrar en
  `docs/costs.md` el coste del job, y el RUNBOOK tendrá el paso manual "tras un
  cambio de esquema o de descripciones, desplegar y ejecutar el job de
  metadatos". *Verificable con:*
  `python -m pytest databricks_notebooks/tests/test_catalog_metadata_docs.py -q -k "costs or runbook"`
  y revisión de `docs/costs.md`, `docs/RUNBOOK.md` y evidencia T-06/T-07.

- **RF-13 — Documentación.** `AGENTS.md` (propuesta de cambio a la persona
  antes de aplicarla), RUNBOOK y `docs/DATA_SOURCES.md` (o el documento que se
  elija) se actualizarán sin contradecir la spec y sin crear dos fuentes de
  verdad. *Verificable con:*
  `python -m pytest databricks_notebooks/tests/test_catalog_metadata_docs.py -q`
  y `python databricks_notebooks/catalog_metadata/cli.py convergence --check specs/015-Catalog-Metadata/convergence.md --require-green`.

## Criterios de aceptación

1. Existe el catálogo versionado y los tests offline pasan.
2. El job se ejecuta en dev y en prod con éxito e idempotencia comprobada
   (segunda ejecución: 0 cambios).
3. La cobertura de comentarios en las 4 capas es 100 % (o excepciones
   declaradas), verificada por CLI de solo lectura.
4. El SQL warehouse sigue `STOPPED`.
5. Genie Code responde usando el catálogo en una comprobación acotada (sin
   afirmaciones sobre coste no medido; registrar allowance/uso si está
   disponible).
6. RUNBOOK y coste documentados; enlaces a evidencia saneada.

## `[NO VERIFICADO]` al abrir

- Línea base real de tablas/columnas y comentarios de dev y prod con la 013 ya
  fusionada en `main` (se refresca en T-01).
- Asignación gratuita mensual de Genie Code, consumo actual y budget/control de
  coste en Account Console (lo revisa la persona).
- Si las *partner-powered AI features* están activadas y política de privacidad
  aplicable (lo revisa la persona).
- Si la persona puede crear/editar `.assistant_workspace_instructions.md` desde
  la UI (lo revisa la persona).
- Que añadir `AGENTS.md` a `sync.paths` del bundle funciona y que Genie Code lo
  descubre al abrir un notebook desplegado (spike en T-08).
- Coste real en DBU del job de metadatos (se mide en T-06/T-07 y se anota en
  `docs/costs.md`).
- Efecto exacto de los `ALTER ... COMMENT`/`SET TAGS` en el historial Delta y
  comportamiento de `DESCRIBE`/`tables get` tras aplicar.
- Disponibilidad/estado de Genie Ontology en este workspace (no necesaria para
  fase 1).

## Fase 2 (no se implementa en la 015 sin nueva aprobación)

- Metric views con metadatos de agente (display name, sinónimos ES/EN, formato)
  para los KPIs principales.
- Configuración y demo puntual de un Genie Agent/Space para preguntas en
  lenguaje natural, con presupuesto y orden explícita; el warehouse se
  despertará solo durante la demo (~0,43 € por ventana de 10 min) y se
  registrará el coste.
