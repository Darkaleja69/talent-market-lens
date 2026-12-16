# Borrador de especificación: catálogo de datos versionado para Genie Code

> Borrador de trabajo (2026-12-16) para la futura **spec 015**. No abierta.
> Idioma de los documentos del proyecto: español. Identificadores y comentarios
> de metadatos en Unity Catalog: inglés (decisión confirmada).

## Contexto y objetivo

Genie Code (workspace de Databricks) usa como contexto los nombres, esquemas,
descripciones y comentarios de Unity Catalog, además del código abierto y las
instrucciones del workspace. Hoy el catálogo del proyecto tiene **0 comentarios
en tablas y columnas** (365 columnas en prod, 458 en dev; línea base en
`README.md`), `ops` ni siquiera tiene comentario de esquema, `AGENTS.md` no está
en el workspace que lee Genie Code y no hay instrucciones de workspace.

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

## Requisitos funcionales (propuesta EARS)

- **RF-1 — Fuente única versionada.** El catálogo vivirá en ficheros del repo
  (propuesta: JSON o TOML; sin dependencias nuevas) y será la única fuente de
  verdad de comentarios/etiquetas. Los cambios se revisan por PR.
- **RF-2 — Cobertura.** El catálogo describirá catálogo(s), los 4 esquemas, todas
  las tablas y todas las columnas de `job_offers` y `job_offers_dev`, con
  excepciones explícitas y justificadas.
- **RF-3 — Contenido de cada tabla.** Incluirá propósito, grano ("una fila por…"),
  claves y relaciones (informativas), casos de uso ("úsala para / no la uses
  para"), frescura/cadencia, caveats y si procede calidad conocida. En inglés.
- **RF-4 — Contenido de cada columna.** Incluirá descripción en inglés (unidad,
  nulabilidad, valores permitidos si aplican, procedencia). En columnas de IA de
  la 013: contrato, confianza/abstención. Sin PII ni valores reales de ejemplo.
- **RF-5 — Etiquetas y gobierno.** Aplicará tags de UC (p. ej. capa, dominio,
  sensibilidad/PII) y documentará qué tablas/columnas no deben usarse o
  exponerse (p. ej. `description_clean` no va al export web; SAS nunca).
- **RF-6 — Validación offline.** Un módulo puro y tests (biblioteca estándar,
  pytest) validarán esquema del fichero, cobertura frente a un inventario de
  referencia, textos no vacíos, ausencia de secretos/PII y generación de DDL.
- **RF-7 — Job de aplicación.** Cuando se ejecute el job de metadatos, este
  aplicará comentarios (catálogo/esquema/tabla/columna) y tags a
  `${var.catalog}`, de forma **idempotente** y aplicando solo lo que cambie.
  Será un job propio del bundle, sin schedule, con clúster de job (nunca SQL
  warehouse).
- **RF-8 — Seguridad de ejecución.** Si el catálogo declara un objeto que no
  existe o la validación falla, el job no aplicará cambios de ese objeto y
  mostrará el error; no bloqueará el job semanal (no forma parte de él).
- **RF-9 — Entornos.** El mismo origen se aplicará en dev y prod mediante el
  target del bundle y `${var.catalog}`; dev se ejecutará y verificará antes.
- **RF-10 — Instrucciones para Genie Code.** El repo aportará instrucciones
  concisas para Genie Code (vía `AGENTS.md` sincronizado al workspace y/o
  instrucciones de workspace) con enrutado de preguntas, tablas preferidas y
  reglas de uso; sin duplicar la metadata de UC como fuente de verdad.
- **RF-11 — Verificación sin coste.** La verificación se hará por CLI/API de
  solo lectura y/o job cluster; el warehouse permanecerá `STOPPED` antes y
  después. Evidencia en `evidence/`, sin tokens/SAS/datos sensibles.
- **RF-12 — Coste y operación.** El primer run medirá y registrará en
  `docs/costs.md` el coste del job. El RUNBOOK tendrá el paso manual "tras un
  cambio de esquema o de descripciones, desplegar y ejecutar el job de
  metadatos".
- **RF-13 — Documentación.** `AGENTS.md` (propuesta de cambio), RUNBOOK y
  `docs/DATA_SOURCES.md` (o el documento que se elija como resumen para
  personas) se actualizarán sin contradecir la spec; no habrá dos fuentes de
  verdad.

## Fase 2 (no se implementa en la 015 sin nueva aprobación)

- Metric views con metadatos de agente (display name, sinónimos ES/EN, formato)
  para los KPIs principales.
- Configuración y demo puntual de un Genie Agent/Space para preguntas en
  lenguaje natural, con presupuesto y orden explícita; el warehouse se
  despertará solo durante la demo (~0,43 € por ventana de 10 min) y se
  registrará el coste.

## Criterios de aceptación (borrador)

1. Existe el catálogo versionado y los tests offline pasan.
2. El job se ejecuta en dev y en prod con éxito e idempotencia comprobada
   (segunda ejecución: 0 cambios).
3. La cobertura de comentarios en las 4 capas es 100 % (o excepciones
   declaradas), verificada por CLI de solo lectura.
4. El SQL warehouse sigue `STOPPED`.
5. Genie Code responde usando el catálogo en una comprobación acotada (sin
   afirmares sobre coste no medido; registrar allowance/uso).
6. RUNBOOK y coste documentados; enlaces a evidencia saneada.

## `[NO VERIFICADO]` de diseño

- Política exacta de cobertura estricta en dev si conviven objetos de prueba de
  la 013 (definir en T-01/T-02).
- Coste real del job y tamaño de clúster.
- Si se incluyen PK/FK informativas en la primera aplicación o solo en una
  segunda pasada.
