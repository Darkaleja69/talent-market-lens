# Tareas: catálogo de metadatos versionado para Genie Code

> Abierto el **2026-12-17**. Rama `spec/015-catalog-metadata` (desde `main`,
> `1c18a9a`), worktree `talent-market-lens-015`.
>
> **Presupuesto:** 0 € de tokens de IA. DBU del clúster del job de metadatos
> por ejecución (céntimos esperados; medir en T-06/T-07 y anotar en
> `docs/costs.md`). Cualquier gasto adicional exige aprobación previa y
> actualizar `spec.md`, `plan.md` y `tasks.md`.
>
> **Consumido al arrancar:** 0 €, 0 runs, 0 sesiones SQL; warehouse `STOPPED`.

## Convención de commits y evidencia

- Un commit atómico por tarea al pasar su comprobación
  (p. ej. `docs(catalog): T-01 linea base`, `feat(catalog): T-02 validador`).
- Suites: `python -m pytest databricks_notebooks/tests -q` y, si se toca el
  pipeline local, `python -m pytest scrapers-pipeline/tests -q`.
- Evidencia: una fila por comprobación en `evidence.md` (fecha, tarea, comando,
  resultado, identificador y coste), sin tokens, SAS, API keys ni datos
  sensibles; ficheros saneados en `evidence/`.
- **Verificación por tarea:** cada tarea la revisa el subagente `verifier` en
  contexto fresco (diff contra `spec.md`/`plan.md`/`tasks.md`, tests locales
  sin red) y materializa `verifier-T-XX.md`; el orquestador actualiza
  `convergence.md` tras el informe y solo commitea sin `BLOQUEANTE` abierto.
- **Parar tras T-03, T-05, T-07 y T-09** para que la persona revise `git log -p`
  del grupo. No continuar sin petición explícita.
- El push de la rama se hace sin consentimiento previo (si surge una duda que
  deba resolver la persona, se le pregunta y se hace el push tras aplicar su
  respuesta); el merge a `main`, el tag y el borrado de la rama solo se hacen
  con petición explícita de la persona.

## Mapa tarea → test/métrica

| Tarea | RF | Test o métrica | Comando principal |
|---|---|---|---|
| T-01 | RF-2, RF-11 | Inventario y línea base de dev/prod; pendientes de la persona | CLI solo lectura + `evidence/t01-baseline.md` |
| T-02 | RF-1, RF-3, RF-4, RF-5, RF-6 | Tests de forma, cobertura, contenido, secretos/PII y exclusiones | `pytest test_catalog_metadata_validate.py` + `cli.py validate` |
| T-03 | RF-6, RF-7, RF-8 | Tests de diff y DDL idempotente; objetos inexistentes | `pytest test_catalog_metadata_ddl.py` |
| T-04 | RF-2, RF-3, RF-4, RF-5 | Cobertura y contenido de catálogo + `gold` + `ops` | `cli.py validate --inventory ...` |
| T-05 | RF-2, RF-3, RF-4, RF-5 | Cobertura y contenido de `silver` + `bronze` | `cli.py validate --inventory ...` |
| T-06 | RF-7, RF-9, RF-11, RF-12 | `bundle validate`; doble run dev (0 cambios); warehouse `STOPPED`; coste | `databricks bundle validate/run` + CLI lectura |
| T-07 | RF-7, RF-9, RF-11, RF-12 | Aplicación en prod verificada; idempotencia; coste | CLI lectura + run prod |
| T-08 | RF-10, RF-13 | `AGENTS.md` aprobado y sincronizado; prueba acotada Genie Code | diff + workspace + prueba |
| T-09 | RF-12, RF-13 | RUNBOOK, `docs/costs.md`, `docs/DATA_SOURCES.md`, convergencia | `pytest test_catalog_metadata_docs.py` + `cli.py convergence --check` |

## 1. Investigación, diseño y módulo puro

- [x] **T-01 — Investigación y línea base (coste 0 €)**
  - **Objetivo:** refrescar la línea base real tras fusionar la 013 y dejar
    registrados los pendientes que dependen de la persona.
  - **Comprobaciones (solo lecturas CLI, sin SQL):**
    - `databricks warehouses list --profile vs_code -o json` → `STOPPED`.
    - Inventario de tablas y columnas de `job_offers` y `job_offers_dev`
      (`catalogs get`, `schemas get`, `tables list`, `tables get`), con
      comentarios actuales de catálogo/esquema/tabla/columna y tags.
    - Estado de `/Workspace/.assistant_workspace_instructions.md` si es
      consultable por CLI/API de solo lectura.
    - Guardar el inventario de referencia saneado en
      `databricks_notebooks/catalog_metadata/metadata/inventory_reference.json`
      (ruta fija del plan; T-02 fija su forma definitiva como fixture de
      cobertura).
  - **Pendientes `[NO VERIFICADO]` que aporta la persona:**
    - Allowance/budget y consumo actual de Genie Code (Account Console).
    - *Partner-powered AI features* y política de privacidad.
    - Permiso para crear/editar `.assistant_workspace_instructions.md`.
  - **Diferido a T-08 (decisión 2026-12-17):** spike de `AGENTS.md` en
    `sync.paths` y descubrimiento por Genie Code.
  - **Entregable:** `evidence/t01-baseline.md`, inventario y fila en
    `evidence.md`; sin tokens, SAS, correos ni IDs de cuenta.
  - **Cierre 2026-12-17:** línea base refrescada: prod 31 tablas / 497
    columnas y dev 28 / 458, 0 comentarios de tabla/columna y 0 tags en ambos,
    warehouse `STOPPED` antes y después; `inventory_reference.json` provisional
    creado; pendientes de la persona y spike de `AGENTS.md` (T-08) documentados
    como `[NO VERIFICADO]`. Verificación `verifier-T-01.md` **APTA** (0
    BLOQUEANTE; MAYOR/MENOR de la 1ª ronda corregidos).
  - **Estimación:** 1 h; diff documental.

- [x] **T-02 — Diseño del fichero de metadata y validador puro (+ tests)**
  - **Objetivo:** definir el contrato JSON definitivo (campos, tags base,
    exclusiones justificadas) e implementar `model.py`/`loader.py`/`validate.py`,
    `cli.py validate` y `cli.py convergence --check` con tests.
  - **Validaciones mínimas:** forma del fichero; cobertura estricta frente al
    inventario (objetos y columnas vivas descritos o excluidos con motivo);
    textos no vacíos y longitudes razonables; ausencia de secretos/PII/valores
    reales de ejemplo; sin columnas duplicadas; tags válidos; PK/FK
    informativas bien formadas. `convergence --check` valida la matriz
    `RF → comando → evidencia → estado` de `convergence.md` (y `--require-green`
    exige que todas las filas estén en `Verde`/`Desviación aprobada`).
  - **Comprobación:** `python -m pytest databricks_notebooks/tests/test_catalog_metadata_validate.py -q`,
    `cli.py validate` con fixtures válidos/inválidos,
    `cli.py convergence --check specs/015-Catalog-Metadata/convergence.md` y
    prueba del flag `--require-green` con fixture no verde.
  - **Evidencia:** `evidence/t02-validator.md`. **Coste: 0 €.**
  - **Cierre 2026-12-17:** contrato JSON definitivo (tags, PK/FK informativas,
    `exclusions` y `environment_exceptions` justificadas para los 3 objetos
    solo-prod), módulo puro `model`/`loader`/`validate`/`cli` (validate rc
    0/1/2 y `convergence --check --require-green`), 51 tests offline en verde y
    filtros `-k` documentados. Verificación `verifier-T-02.md` **APTA** tras
    corregir MAYOR de UTF-8 inválido y 3 MENOR.
  - **Estimación:** 2–3 h; diff ~250–350 líneas.

- [x] **T-03 — Generador de DDL y diff idempotente (+ tests)**
  - **Objetivo:** implementar `ddl.py` y CLI (`ddl --dry-run`): diff deseado vs
    actual de comentarios/tags (catálogo, esquema, tabla, columna) y generación
    de sentencias idempotentes; modo de error si un objeto declarado no existe
    o falta una columna (RF-8); PK/FK no se aplican.
  - **Comprobación:** `python -m pytest databricks_notebooks/tests/test_catalog_metadata_ddl.py -q`,
    incluida idempotencia (segundo diff vacío) y casos de error.
  - **Evidencia:** `evidence/t03-ddl.md`. **Coste: 0 €.**
  - **Cierre 2026-12-17:** `ddl.py` puro con diff idempotente de comentarios y
    tags en catálogo/esquema/tabla/columna, escapado SQL, PK/FK solo
    documentadas, política de tags sin borrado de ajenos y RF-8 sin aplicación
    parcial; CLI `ddl --dry-run` (`--metadata-dir`, `--inventory`, `--catalog`,
    `--json`); 19 tests nuevos, 70 passing junto a `validate`. Verificación
    `verifier-T-03.md` **APTA CON CAMBIOS** (0 BLOQUEANTE; MENOR de ruta local
    en evidencia saneado en cierre). Mantiene pendiente `[NO VERIFICADO]` la
    ejecución real en UC/DBR 17.3 (T-06/T-07).
  - **Estimación:** 2–3 h; diff ~200–300 líneas. **Punto de parada: revisar
    `git log -p` del grupo T-01..T-03.**

## 2. Contenido de metadata

- [x] **T-04 — Contenido de metadata: catálogo + `gold` + `ops`**
  - **Objetivo:** redactar en inglés el comentario/tags de catálogo, esquemas y
    las tablas/columnas de `gold` y `ops` (propósito, grano, claves/relaciones
    informativas, casos de uso, frescura, caveats, calidad conocida; columnas
    de IA de la 013 con contrato, confianza/abstención; gobierno de
    `description_clean`), sin PII ni datos reales.
  - **Comprobación:** `cli.py validate --inventory ...` con cobertura de gold y
    ops sin errores ni exclusiones injustificadas; revisión contra `DESCRIBE`/
    contratos/código.
  - **Evidencia:** `evidence/t04-content-gold-ops.md`. **Coste: 0 €.**
  - **Cierre 2026-12-17:** `catalog.json`, `gold.json` (12 tablas/122 columnas
    prod; 11/105 dev) y `ops.json` (4/62 prod; 3/45 dev) redactados en inglés
    con tags, `sensitivity`, PK/FK informativas, contrato/confianza IA 013,
    gobierno de `description_clean` y `environment_exceptions` para
    `v_ai_review_sample` y `ai_review` (ausentes en el snapshot dev de T-01).
    Validación aislada offline rc=0 en prod y dev (cobertura gold/ops completa,
    0 exclusiones, 2 excepciones aplicadas en dev); 70 tests en verde.
    Verificación `verifier-T-04.md` **APTA** tras corregir 2 MAYOR (origen de
    skills y propósito de `dim_skill_list`) y 4 MENOR. Pendientes `[NO
    VERIFICADO]` la validación con los 4 esquemas reales (T-05) y la
    aplicación en UC (T-06/T-07).
  - **Estimación:** 2–3 h.

- [x] **T-05 — Contenido de metadata: `silver` + `bronze`**
  - **Objetivo:** redactar en inglés las tablas/columnas de `silver` y `bronze`
    (ofertas, empresas y crudo), sin PII.
  - **Comprobación:** `cli.py validate --inventory ...` con cobertura completa
    de los 4 esquemas (0 errores; excepciones solo si están justificadas).
  - **Evidencia:** `evidence/t05-content-silver-bronze.md`. **Coste: 0 €.**
  - **Cierre 2026-12-17:** `bronze.json` (4 tablas/149 columnas prod y dev) y
    `silver.json` (11/164 prod; 10/159 dev) redactados en inglés con tags,
    `sensitivity`, PK/FK informativas, tablas AI de silver y
    `environment_exceptions` para `linkedin_companies` (ausente en el snapshot
    dev de T-01). Validación completa de los 4 esquemas rc=0 en prod (31/497,
    0 exclusiones, 3 excepciones aplicadas 0) y dev (28/458, descritas 31/497,
    3 excepciones aplicadas); DDL en seco rc=0 (prod 1066; dev 982); 70 tests
    en verde. Verificación `verifier-T-05.md` **APTA** tras corregir 2 MAYOR
    (skills/seniority de `offers_multi_site` y `description_clean` de
    `fact_offers` en `gold.json`, T-04), 7 MENOR y 3 INFO. Pendientes
    `[NO VERIFICADO]` la aplicación en UC (T-06/T-07), datos vivos y la suite
    completa del repositorio.
  - **Estimación:** 2–3 h. **Punto de parada: revisar `git log -p` del grupo
    T-04..T-05.**

## 3. Aplicación en dev y prod

- [x] **T-06 — Job `catalog_metadata` del bundle + aplicación en dev**
  - **Objetivo:** añadir `resources/catalog_metadata.job.yml` (sin schedule,
    tarea, clúster de job) y el wrapper de aplicación; validar/deploy dev,
    ejecutar dos veces (idempotencia: segunda 0 cambios), verificar por CLI de
    solo lectura y anotar coste en `docs/costs.md`; comprobar warehouse
    `STOPPED` antes y después.
  - **Comprobación:** `databricks bundle validate -t dev --profile vs_code`,
    doble `databricks bundle run catalog_metadata -t dev --profile vs_code` y
    evidencia CLI de comentarios/tags; `evidence/t06-dev-run.md`.
  - **Coste:** DBU del primer y segundo run (medir; estimación céntimos).
  - **Cierre 2026-12-17:** job `catalog_metadata` sin schedule con clúster de
    job single-node (`Standard_D4ds_v4`/DBR 17.3), wrapper
    `catalog_metadata_apply.ipynb` y `state.py` (lectura del estado vivo por
    Spark SQL sin warehouse). `bundle validate -t dev` OK y deploy dev rc=0;
    run 1 `443701571308439` FAILED (987 s; 872/982 sentencias y fallo
    `EXPECT_TABLE_NOT_VIEW` en columna de vista), corregido `ddl.py` para
    columnas de vista (`COMMENT ON COLUMN`/`SET TAG ON COLUMN` con
    `UNSET TAG ON COLUMN` al reemplazar tag declarado) y ajustado
    `validate.py` para inventario vivo de un solo catálogo; run 2
    `1077849249352528` SUCCESS (607 s; 110/110 restantes) y run 3
    `240474748497327` SUCCESS (202 s; **0 changes**, idempotente). Verificación
    CLI: 28/28 tablas y 458/458 columnas con comentario y tags, catálogo y 4
    esquemas con comentario/tags; `validate` contra inventario vivo rc=0 y
    `ddl --dry-run` 0 cambios. Warehouse `STOPPED` antes/después; coste
    estimado ~0,37 € (3 runs, 29,94 min a ~0,75 €/h; remanente ~0,63 € para
    T-07). 84 tests en verde. Verificación `verifier-T-06.md` **APTA** tras
    actualizar `plan.md` y docstring. Pendientes `[NO VERIFICADO]` factura
    real, `UNSET TAG ON COLUMN` en vivo, suite completa y prod (T-07).
  - **Estimación:** 2–3 h.

- [x] **T-07 — Aplicación en prod y verificación**
  - **Objetivo:** deploy prod con aprobación de la persona y ejecución manual
    del job; verificación por CLI de solo lectura de catálogo, esquemas, tablas
    y columnas; idempotencia; evidencia; warehouse `STOPPED` y coste anotado.
  - **Comprobación:** `databricks bundle validate -t prod --profile vs_code`,
    `databricks bundle deploy -t prod --profile vs_code` (con aprobación
    explícita de la persona), `databricks bundle run catalog_metadata -t prod --profile vs_code`,
    `databricks tables get` / `schemas get` / `catalogs get` y
    `databricks warehouses list --profile vs_code -o json`; evidencia en
    `evidence/t07-prod-run.md`.
  - **Coste:** DBU del run de prod (medir).
  - **Cierre 2026-12-17:** con aprobación explícita de la persona,
    `bundle validate -t prod` OK y `bundle deploy -t prod` rc=0 (job
    `catalog_metadata` prod sin schedule; `elt`/`oneoff` intactos y no
    ejecutados). Run manual `641644177354150` **SUCCESS** (1.079,188 s =
    17 min 59 s; 1066/1066 sentencias: catálogo 1/1, esquemas 4/4, tablas
    31/31, columnas 497/497). Verificación CLI/API de solo lectura: inventario
    vivo prod saneado 31/31 tablas y 497/497 columnas con comentario y tags
    (bronze 4/149, silver 11/164, gold 12/122, ops 4/62), catálogo y 4
    esquemas correctos; `cli.py validate` contra inventario vivo rc=0
    (`tables_live=31`, `columns_live=497`, `tables_excluded=0`,
    `environment_exceptions=3`, `applied=0`) y `cli.py ddl --dry-run`
    **0 changes** (idempotencia sin segundo run pagado). Warehouse `STOPPED`
    (`num_clusters=0`) antes y después; 0 sesiones SQL. Coste estimado T-07
    ~0,22 €; acumulado T-06+T-07 ~0,60 € de 1 € (remanente ~0,40 €).
    Verificación `verifier-T-07.md` **APTA** (0 BLOQUEANTE/MAYOR/MENOR).
    Pendientes `[NO VERIFICADO]` factura real DBU/Azure, `UNSET TAG ON COLUMN`
    en vivo y suite completa.
  - **Estimación:** 1–2 h. **Punto de parada: revisar `git log -p` del grupo
    T-06..T-07.**

## 4. Instrucciones y cierre

- [x] **T-08 — Instrucciones para Genie Code**
  - **Objetivo:** proponer a la persona el diff de `AGENTS.md` (bloque breve
    orientado a datos: prod vs dev, enrutado, frescura, reglas y enlaces a la
    fuente de verdad) y aplicarlo tras aprobación; añadir `AGENTS.md` (y lo que
    corresponda) a `sync.paths` y bloquear en dev (spike) que Genie Code lo
    descubre; si aplica, instrucciones de workspace versionadas en el repo;
    prueba acotada con Genie Code registrando allowance/uso si está disponible.
  - **Comprobación:** `databricks bundle validate -t dev --profile vs_code`,
    `databricks workspace get-status <ruta> --profile vs_code -o json` para el
    fichero sincronizado, `python -m pytest databricks_notebooks/tests/test_catalog_metadata_docs.py -q`
    (T-08 crea/actualiza este test si toca docs) y evidencia de la prueba acotada;
    `evidence/t08-genie-instructions.md`.
  - **Coste:** 0 € (Genie Code usa allowance; registrar lo observado).
  - **Cierre 2026-12-17:** bloque `## Datos (Genie Code)` propuesto,
    aprobado por la persona y aplicado en `AGENTS.md` (sin
    `.assistant_workspace_instructions.md`: decisión de solo `AGENTS.md`);
    `AGENTS.md` añadido a `sync.paths` y frase de `docs/RUNBOOK.md` §9.1
    corregida; `test_catalog_metadata_docs.py` con 6 tests offline nuevos
    (84 de regresión en verde) y filtros `-k "costs or runbook"` (2 passed).
    `bundle validate -t dev` OK, deploy dev rc=0 (3 ficheros, 0 recursos
    cambiados) y `workspace get-status` del `AGENTS.md` sincronizado = `FILE`;
    warehouse `STOPPED` antes y después (0 €, sin jobs ni SQL). Prueba acotada
    de Genie Code ejecutada por la persona en dev: respuestas conformes al
    bloque (enrutado a `gold.fact_offers`, `ai_confidence NULL`, fuente de
    verdad JSON y job `catalog_metadata`, cadencia) y cita explícita de
    `AGENTS.md` → descubrimiento observado. Genie Code habilitado; allowance/
    consumo, privacidad y uso real de Genie Code `[NO VERIFICADO]`; carpeta
    `.assistant` sin `.assistant_workspace_instructions.md`. Verificación
    `verifier-T-08.md` **APTA** (0 BLOQUEANTE/MAYOR/MENOR abiertos; 3 MENOR
    corregidos y 1 MENOR —sección RUNBOOK de `catalog_metadata`— diferido a
    T-09).
  - **Estimación:** 2–3 h.

- [x] **T-09 — Documentación, RUNBOOK, coste y cierre**
  - **Objetivo:** actualizar `docs/RUNBOOK.md` (paso manual tras cambio de
    esquema/descripciones), `docs/DATA_SOURCES.md` (o equivalente),
    `docs/costs.md`, `AGENTS.md` si se aprueba; crear
    `databricks_notebooks/tests/test_catalog_metadata_docs.py` si aún no existe;
    cerrar `convergence.md` con matriz RF → comando → evidencia → estado y
    comprobación real; cierre de la spec.
  - **Comprobación:** `python -m pytest databricks_notebooks/tests/test_catalog_metadata_docs.py -q`
    (enlaces, coste, RUNBOOK y ausencia de contradicciones),
    `python databricks_notebooks/catalog_metadata/cli.py convergence --check specs/015-Catalog-Metadata/convergence.md --require-green`
    y evidencia de cierre; `evidence/t09-close.md`.
  - **Coste: 0 €.** **Punto de parada: revisión final del grupo.**
  - **Cierre 2026-12-17:** `docs/RUNBOOK.md` §9.10 (paso manual tras cambio de
    esquema/descripciones/tags: validación offline, dev/prod con aprobación,
    job `catalog_metadata` sin schedule, `0 changes` del segundo run o
    `ddl --dry-run --inventory` vivo, verificación CLI de lectura, `STOPPED`,
    sin tocar `elt`, RF-8) y §6 con tests de docs; `docs/DATA_SOURCES.md`
    actualizado con 013/015 sin duplicar metadata UC; `docs/costs.md` con
    T-08/T-09 0 €, allowance/privacidad `[NO VERIFICADO]`, acumulado ~0,60 €
    de 1 € y factura real `[NO VERIFICADO]`; `test_catalog_metadata_docs.py`
    ampliado a 9 tests (3 seleccionados por `-k "costs or runbook"`; 93 en la
    regresión de la 015); warehouse `STOPPED` verificado en vivo el
    2026-12-17 23:06:30 +01:00 (CLI de lectura, `num_clusters=0`, 0 €);
    `convergence.md` con 13/13 RF en `Verde` y
    `cli.py convergence --check ... --require-green` rc=0; evidencia
    `evidence/t09-close.md`. Verificación `verifier-T-09.md` **APTA** tras
    corregir 1 MAYOR y 7 MENOR (0 abiertos; M-4 de T-08 resuelto). Pendientes
    `[NO VERIFICADO]` factura real DBU/Azure, allowance/uso/privacidad de
    Genie Code, suite completa de `databricks_notebooks/tests` y rama
    `UNSET TAG ON COLUMN` en vivo. Merge a `main`, tag y borrado de la rama
    pendientes de petición explícita de la persona.

## Dependencias y orden

```
T-01 → T-02 → T-03 → T-04 → T-05 → T-06 → T-07 → T-08 → T-09
```

- T-02 puede empezar tras T-01; T-03 depende de T-02.
- T-04 y T-05 dependen de T-02/T-03 (validador y forma del fichero).
- T-06 depende de T-05; T-07 de T-06; T-08 de T-06/T-07; T-09 de todo.
- T-07 (deploy prod) y el merge a `main`, tag y borrado de la rama requieren
  aprobación/petición explícita de la persona; el push de la rama sigue la
  política vigente de `AGENTS.md` (sin consentimiento previo).

## Presupuesto acumulado

| Fase | Coste esperado | Techo |
|---|---|---|
| T-01–T-05 | 0 € (solo desarrollo local y CLI de lectura) | 0 € |
| T-06–T-07 | DBU de 3 runs cortos (1 dev + idempotencia + 1 prod); estimación céntimos | 1 € |
| T-08–T-09 | 0 € (allowance Genie Code registrado aparte si aplica) | 0 € |
| **Desarrollo** | **~0 € en tokens** | **1 € operativo para el job** |

El techo operativo de esta spec es **1 €** para los runs de T-06/T-07 (los
5 € de techo de desarrollo de la 013 no se reutilizan sin aprobación explícita
de la persona). Si un run supera el techo o aparece un gasto no previsto, se
para y se aprueba antes de seguir. Todo gasto se anota en `docs/costs.md` con
motivo, identificador y coste.
