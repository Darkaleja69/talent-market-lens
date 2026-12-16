# Borrador de tareas — spec 015 (catálogo de metadatos para Genie Code)

> Borrador de trabajo (2026-12-16). Las tareas definitivas se redactarán en
> `tasks.md` de la 015 al abrirla, con estimación y evidencia por fila. No es
> una lista cerrada.

## Orden previo (fuera de la 015)

- Fusionar la 013 a `main` (o alcanzar su checkpoint con el esquema estable) y
  confirmar que los esquemas de dev y prod no van a cambiar durante la 015.
- Comprobar que el número 015 sigue libre.
- Abrir `spec/015-<nombre-corto>` desde `main` en worktree
  `../talent-market-lens-015`.

## Tareas tentativas

- **T-01 — Investigación y spike (coste ~0 €)**
  - Refrescar la línea base de tablas/columnas de `job_offers` y
    `job_offers_dev` y comentarios actuales por CLI de solo lectura.
  - Confirmar allowance/budget de Genie Code y ajustes de privacidad.
  - Spike: añadir `AGENTS.md` a `sync.paths` (en dev) y comprobar que Genie
    Code lo descubre al abrir un notebook desplegado; comprobar también el
    estado de `.assistant_workspace_instructions.md`.
  - Confirmar sintaxis DDL (comentarios en lote, `SET TAGS`, PK/FK
    informativas) y que el job puede ejecutarla con `run_as` actual.
  - Evidencia en `evidence/` (saneada), sin warehouse.

- **T-02 — Diseño del fichero de metadata y validador puro (+ tests)**
  - Formato JSON/TOML y esquema de campos; validación de forma, textos,
    secretos/PII, duplicados.
  - Inventario de referencia para cobertura; política de objetos extra en dev.
  - Tests con pytest y biblioteca estándar.

- **T-03 — Generador de DDL y diff idempotente (+ tests)**
  - Construcción de sentencias y cálculo de cambios deseados vs actuales.
  - Pruebas de idempotencia con fixtures; sin Spark.

- **T-04 — Contenido de metadata: catálogo + `gold` + `ops`**
  - Comentario de catálogo, esquemas, tablas y columnas; grano, claves,
    frescura, casos de uso, caveats, tags de gobierno; columnas de IA de la 013.
  - Revisión contra `DESCRIBE`, contratos y código; sin datos reales.

- **T-05 — Contenido de metadata: `silver` + `bronze`**
  - Tablas/columnas de ofertas, empresas y crudo; en inglés, sin PII.

- **T-06 — Job `catalog_metadata` del bundle + aplicación en dev**
  - `resources/catalog_metadata.job.yml` sin schedule, tarea y clúster.
  - Validar/deploy dev, ejecutar dos veces (idempotencia), verificar por CLI y
    anotar coste en `docs/costs.md`; comprobar warehouse `STOPPED`.

- **T-07 — Aplicación en prod y verificación**
  - Deploy prod con aprobación y ejecución manual del job; verificación por
    CLI de solo lectura; evidencia; warehouse `STOPPED`.

- **T-08 — Instrucciones para Genie Code**
  - Bloque de datos en `AGENTS.md` (propuesta de cambio a la persona antes de
    tocar `AGENTS.md` según reglas) + sync al workspace; verificación acotada
    con Genie Code; `AGENTS.md`/documentación sin duplicar la fuente de verdad.

- **T-09 — Documentación, RUNBOOK y cierre**
  - RUNBOOK (paso manual tras cambios de esquema), `docs/DATA_SOURCES.md` o
    equivalente, `docs/costs.md`, actualización de AGENTS si se aprueba;
    comprobación real y cierre.

## Evidencia mínima por tarea

- Comando exacto y resultado saneado (sin correos, IDs de cuenta, tokens, SAS
  ni datos personales).
- En T-06/T-07: salida del job, segundos/DBU si se pueden medir, diff aplicado,
  comprobación de idempotencia y estado del warehouse.
- En T-08: pregunta acotada a Genie Code y respuesta resumida (sin pegar datos
  sensibles) más uso/allowance observado si está disponible.
