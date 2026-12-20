# Tareas: ontología de Genie (certificación, metric views y agentes)

> Abierto el **2026-12-17**. Rama `spec/016-genie-ontology` (desde `main`,
> `84118d3`, con la 015 fusionada), worktree `talent-market-lens-016`.
>
> **Presupuesto operativo:** techo **2 €** (DBU de jobs + ventanas de SQL
> warehouse, máximo 3 despertares); **0 € de tokens de IA**. Cualquier gasto
> adicional exige aprobación previa y actualizar `spec.md`, `plan.md` y
> `tasks.md`.
>
> **Consumido al arrancar:** 0 €, 0 runs, 0 ventanas SQL, 0 sesiones SQL;
> warehouse `STOPPED`.

## Convención de commits y evidencia

- Un commit atómico por tarea al pasar su comprobación
  (p. ej. `docs(genie): T-01 línea base`, `feat(genie): T-02 validador`).
- Suites: `python -m pytest databricks_notebooks/tests -q` y, si se toca el
  pipeline local, `python -m pytest scrapers-pipeline/tests -q`. Tests nuevos
  de esta spec: `test_genie_ontology_*.py` en `databricks_notebooks/tests/`.
- Evidencia: una fila por comprobación en `evidence.md` (fecha, tarea, comando,
  resultado, identificador y coste), sin tokens, SAS, API keys, correos, IDs de
  cuenta ni `description_clean`; ficheros saneados en `evidence/`.
- **Verificación por tarea:** cada tarea la revisa el subagente `verifier` en
  contexto fresco (diff contra `spec.md`/`plan.md`/`tasks.md`, tests locales
  sin red) y materializa `verifier-T-XX.md`; el orquestador actualiza
  `convergence.md` tras el informe y solo commitea sin `BLOQUEANTE` abierto.
- **Parar tras T-03, T-06, T-09 y T-11** para que la persona revise
  `git log -p` del grupo. No continuar sin petición explícita.
- El push de la rama se hace sin consentimiento previo (si surge una duda que
  deba resolver la persona, se le pregunta y se hace el push tras aplicar su
  respuesta); el merge a `main`, el tag y el borrado de la rama solo se hacen
  con petición explícita de la persona.
- **Ventanas SQL:** solo T-06 (ventana #1), T-09 (ventana #2) y T-10 (ventana
  #3); `databricks warehouses list --profile vs_code -o json` → `STOPPED` antes
  y después de cada una; anotar coste en `docs/costs.md`. No despertar el
  warehouse fuera de esas ventanas ni para consultas ad hoc.
- En dev: `databricks bundle validate -t dev --profile vs_code`, deploy y run
  con `--profile vs_code`; en prod, deploy y run solo con **aprobación
  explícita** de la persona (T-07).

## Mapa tarea → test/métrica

| Tarea | RF | Test o métrica | Comando principal |
|---|---|---|---|
| T-01 | RF-3, RF-5, RF-6, RF-8, RF-9, RF-13 (insumos) | Línea base gold dev/prod, medidas/filtros pbip, 3 candidatos de dato (luego descartados para el vídeo; solo prueba/humo), spikes | CLI lectura + `evidence/t01-baseline.md` |
| T-02 | RF-1, RF-2, RF-6, RF-8, RF-9, RF-11 | Tests de forma, contenido, sinónimos ES/EN, privacidad y cobertura | `pytest test_genie_ontology_validate.py` + `cli.py validate` |
| T-03 | RF-2, RF-3, RF-9 | Paridad de fixture y contenido de 5–8 metric views con dimensiones/joins para filtros y cruces | `pytest ... -k "metric_view or parity or synonyms"` + evidencia |
| T-04 | RF-1, RF-4, RF-5, RF-8 | Tests de diff/DDL idempotente, certificación, errores; job en bundle | `pytest test_genie_ontology_ddl.py` + `bundle validate -t dev` |
| T-05 | RF-3, RF-4, RF-5 | Doble run dev (0 cambios), paridad en job, tags certificados; warehouse `STOPPED` | `bundle run genie_ontology -t dev` ×2 + CLI lectura |
| T-06 | RF-6, RF-8, RF-9, RF-11, RF-12 | Agente dev configurado/versionado, **3 Pages aprobadas** y **dominio del catálogo aprobado** en dev + humo ES/EN en ventana #1 | `pytest test_genie_ontology_agents.py` + ventana SQL #1 |
| T-07 | RF-3, RF-4, RF-5, RF-12 | Aplicación prod con aprobación, paridad, idempotencia, coste | `bundle validate/deploy/run -t prod` + CLI lectura |
| T-08 | RF-7, RF-8, RF-11, RF-14 | Agente prod, **3 Pages aprobadas** y **dominio del catálogo aprobado** en prod; `AGENTS.md` aprobado | `pytest test_genie_ontology_agents.py -q -k prod` + export/evidencia |
| T-09 | RF-9, RF-10, RF-11, RF-12 | Benchmark 15–20 preguntas ES/EN en prod (ventana #2), ≥ 50 % con 2+ filtros o cruces entre tablas; correcciones | `pytest test_genie_ontology_benchmark.py` + `evidence/t09-benchmark.md` |
| T-10 | RF-11, RF-12, RF-13 | Guion en inglés, pregunta natural no-KPI con cruce de tablas elegida por la persona, valor esperado y grabación (ventana #3); los 3 candidatos de T-01 no valen para el vídeo | `pytest test_genie_ontology_docs.py -q -k video` + `evidence/t10-video.md` |
| T-11 | RF-12, RF-14 | RUNBOOK, coste, docs, tests docs, convergencia | `pytest test_genie_ontology_docs.py` + `cli.py convergence --check --require-green` |

## 1. Investigación, diseño y contenido

- [x] **T-01 — Investigación, línea base y spikes (coste 0 €)**
  - **Objetivo:** refrescar la línea base real y resolver los `[NO VERIFICADO]`
    de la spec antes de diseñar el contrato; crear `evidence.md` y `evidence/`
    (no existen al abrir).
  - **Comprobaciones (solo lecturas CLI/API, sin SQL):**
    - `databricks warehouses list --profile vs_code -o json` → `STOPPED`.
    - Inventario de `gold` en `job_offers` y `job_offers_dev` (tablas, columnas,
      comments y tags actuales, incluido `system.certification_status` si
      aparece), por CLI de solo lectura (`tables list`/`tables get`/`schemas
      get`/`catalogs get`).
    - Inventario de medidas, dimensiones y filtros de
      `Job_Offers_Dashboard.pbip` y valores de referencia del export
      `gold/pbi_export` (y `gold/pbi_export_dev`) para los KPIs candidatos;
      documentar definiciones y filtros (sin volcar datos sensibles) y crear
      `benchmark/parity.json` con esos valores medidos (lo finaliza T-03 al
      fijar las medidas).
    - **3 candidatos de dato concreto para el vídeo** (estables, presentes en el
      dashboard público y contrastables), con su valor exacto y su definición
      SQL/filtro. **Decisión 2026-12-18: quedan descartados para el vídeo** (solo
      prueba/humo); el vídeo usará una pregunta natural no-KPI que cruce tablas,
      a diseñar y aprobar por la persona antes de T-10.
    - Spike permiso `ASSIGN` sobre el tag gobernado
      `system.certification_status` y vía de asignación (SQL/API/UI).
    - Spike sintaxis/versión de metric views (`CREATE VIEW … WITH METRICS
      LANGUAGE YAML` y metadatos de agente: display name, sinónimos ES/EN,
      formato) y si el clúster de job/DBR 17.3 las soporta (sin ejecutar SQL en
      warehouse; si hace falta prueba, se hará en T-05).
    - Spike API/CLI/bundle para crear/actualizar/exportar Genie Agents como
      código y límite de 50 objetos (si alguna fuente lo desmiente, anotarlo).
    - Spike disponibilidad, sintaxis y permisos de dominios y Pages de Unity
      Catalog en el workspace.
    - Comprobar si el validador de la 015 admite tags `system.*` o requiere
      extensión (análisis offline previo: `catalog_metadata/model.py` no admite
      `system.*`; la certificación va en `certification.json` con el job
      `genie_ontology` y no necesita extender el validador de la 015).
    - Pendientes de la persona: permiso `ASSIGN`/administración si falta; diseñar
      y aprobar la pregunta natural no-KPI con cruce de tablas para el vídeo
      (los 3 candidatos de T-01 no son válidos para el vídeo); **3 Pages
      aprobadas el 2026-12-18** (diseño antes de T-06, aplicación dev T-06/prod
      T-08) y **dominio del catálogo aprobado el 2026-12-18** (se declara en
      `ontology/domains.json` y se aplica dev T-06/prod T-08; permisos de
      escritura REST `[NO VERIFICADO]` hasta T-06).
  - **Entregable:** `evidence.md` y `evidence/` (crear; no existen al abrir),
    `evidence/t01-baseline.md` (fila T-01), `benchmark/parity.json` con los
    valores de referencia medidos del export, y ajustes documentados en
    `plan.md`/`convergence.md` si los spikes cambian el diseño.
  - **Coste: 0 €.** **Estimación:** 2–3 h.

- [x] **T-02 — Contrato de ontología, validador puro y CLI (+ tests)**
  - **Objetivo:** fijar el contrato de ficheros de
    `databricks_notebooks/genie_ontology/` (metric views, certificación,
    dominios/Pages, agentes, benchmark), e implementar el módulo puro
    (`model`/`loader`/`validate`/`cli.py`) con `validate`, `ddl --dry-run` vacío
    y `convergence --check`, con tests offline (biblioteca estándar + pytest).
  - **Validaciones mínimas:** forma del fichero; 5–8 metric views; cobertura de
    las medidas del dashboard acordadas; `display_name`, descripción y sinónimos
    ES/EN no vacíos; referencias a columnas existentes en gold; ausencia de
    secretos/PII/valores reales de ejemplo; coherencia de certificación (solo
    gold y metric views); benchmark con categorías/ES-EN/`expected`/`tolerance`
    y metadatos `filters`/`tables`/`joins` (≥ 50 % de preguntas con 2+ filtros
    o cruces entre tablas); dimensiones/joins de las metric views suficientes
    para esos filtros y cruces; dominios/Pages bien formados.
    `convergence --check [--require-green]` valida la matriz de
    `convergence.md` como en la 015.
  - **Decisión del contrato YAML/JSON:** si el YAML de Unity Catalog no se
    valida con biblioteca estándar, se opta por JSON estructurado + render YAML
    determinista (justificado en el plan); sin dependencias nuevas.
  - **Comprobación:** `python -m pytest databricks_notebooks/tests/test_genie_ontology_validate.py -q`,
    `python databricks_notebooks/genie_ontology/cli.py validate --config-dir databricks_notebooks/genie_ontology`
    con fixtures válidos/inválidos,
    `python databricks_notebooks/genie_ontology/cli.py convergence --check specs/016-Genie-Ontology/convergence.md`
    y prueba de `--require-green` con fixture no verde.
  - **Evidencia:** `evidence/t02-validator.md`. **Coste: 0 €.**
  - **Estimación:** 2–3 h; diff ~250–350 líneas.

- [x] **T-03 — Contenido de metric views espejo del dashboard**
  - **Objetivo:** redactar en inglés las **5–8 metric views** sobre
    `gold.fact_offers` (y dimensiones/joins estrictamente necesarios) que
    reflejen los KPIs principales del dashboard (p. ej. ofertas totales,
    empresas, ofertas con salario/calidad de salario, salario mediano/medio,
    top skills, adopción de IA, evolución mensual), con `display_name`,
    sinónimos ES/EN, formato, dimensiones, medidas y filtros. Deben exponer las
    dimensiones y joins necesarios para las preguntas con filtros/cruces de
    RF-10: país/región/ciudad, `role_category`, `posted_date`/`PostedYearMonth`,
    `WorkModeBucket`, experiencia, fuente, empresa y skills (vía
    `fact_offer_skills`/`dim_skill_list`), con joins declarados y compatibles
    con DBR 17.3/YAML 1.1. Finalizar `benchmark/parity.json` (creado en T-01)
    con los valores de referencia del dashboard/export y la tolerancia
    declarada, incluidos los valores esperados de los ejemplos de filtro/cruce.
  - **Comprobación:**
    `python -m pytest databricks_notebooks/tests/test_genie_ontology_validate.py -q -k "metric_view or synonyms or parity"`
    y `cli.py validate --config-dir databricks_notebooks/genie_ontology` rc=0;
    revisión cruzada con las definiciones del pbip/pbi_export documentadas en
    T-01.
  - **Evidencia:** `evidence/t03-metric-views.md`. **Coste: 0 €.** (La paridad
    real contra datos vivos se comprueba en el job de T-05/T-07.)
  - **Estimación:** 2–3 h. **Punto de parada: revisar `git log -p` del grupo
    T-01..T-03.**

## 2. Aplicación dev y agente dev

- [x] **T-04 — Generador de DDL/aplicación, certificación y job del bundle**
  - **Objetivo:** implementar el diff/DDL idempotente (metric views, tag
    `system.certification_status = certified`, **3 Pages aprobadas** declaradas
    en `ontology/pages/*.json` y aplicables por REST `/api/2.0/knowledge/pages`;
    dominio del catálogo aprobado (decisión 2026-12-18), declarado en
    `ontology/domains.json`; sin borrar tags ajenos;
    distinguir objetos gestionados ausentes que se crean —metric views, Pages y
    dominio aprobado— de objetos fuente/referenciados
    ausentes —catálogo, esquema, tabla/columna de gold declarada, metric view
    referenciada por certificación o agente que no esté declarada en la
    configuración (referencia rota)— que hacen fallar sin aplicación parcial), el
    wrapper `genie_ontology_apply.ipynb` (lee estado vivo en
    clúster de job y calcula paridad), el recurso
    `resources/genie_ontology.job.yml` (sin schedule, clúster de job
    single-node, sin SQL warehouse) y crear
    `databricks_notebooks/tests/test_genie_ontology_ddl.py` con los tests
    offline (incluidos los dos casos de error anteriores).
  - **Comprobación:** `python -m pytest databricks_notebooks/tests/test_genie_ontology_ddl.py -q`
    y `databricks bundle validate -t dev --profile vs_code`.
  - **Evidencia:** `evidence/t04-ddl.md`. **Coste: 0 €** (sin runs todavía).
  - **Estimación:** 3–4 h; diff ~300–400 líneas.

- [x] **T-05 — Aplicación dev, paridad y certificación (coste DBU del job)**
  - **Objetivo:** deploy dev, doble `bundle run genie_ontology -t dev --profile vs_code`
    (segundo con 0 cambios), verificar por CLI/API de solo lectura las metric
    views en `job_offers_dev.gold` y `system.certification_status = certified`
    en las tablas gold expuestas y en las metric views; registrar la paridad
    calculada en el job y anotar coste en `docs/costs.md`; warehouse `STOPPED`
    antes y después.
  - **Comprobación:** `bundle run genie_ontology -t dev` ×2,
    `python databricks_notebooks/genie_ontology/cli.py ddl --dry-run --config-dir databricks_notebooks/genie_ontology --catalog job_offers_dev`
    0 cambios (lee el estado vivo en solo lectura con el CLI de Databricks o con
    `--live-state <json>`, sin SQL warehouse), `databricks tables get … --profile vs_code -o json`,
    `databricks warehouses list --profile vs_code -o json`; evidencia en
    `evidence/t05-dev-run.md`.
  - **Coste:** DBU de 2–3 runs cortos del job (base 0,75 €/h; medir; techo
    parcial **0,40 €**).
  - **Estimación:** 1–2 h.
  - **Resultado T-05 (2026-12-18, evidencia en `evidence/t05-dev-run.md`):**
    `bundle validate`/`deploy` dev OK (job `400799043323929`); **4 runs**:
    2 fallidos por incompatibilidades de YAML DBR 17.3 corregidas con tests
    (`decimal_places` objeto `{type, places}`, `dimensions` en vez de
    `fields`, `"on"` entrecomillado, `date_format`/`leading_zeros`; YAML y
    fixtures regenerados), aplicación SUCCESS con **26 cambios** (6 metric
    views, 17 tags de certificación, 3 Pages `DRAFT`) e idempotencia SUCCESS
    con **0 changes**; `cli.py ddl --dry-run ... --catalog job_offers_dev`
    **0 changes**; verificación viva: 17 objetos gold (11 tablas/vistas + 6
    metric views), `system.certification_status = certified` en los 17, tags
    ajenos preservados; paridad del job dev informativa/no bloqueante contra
    la referencia prod (31 evaluados, 17 conformes, 14 desviaciones de
    snapshot dev, 6 omitidos, 0 errores; estricta solo en `job_offers`);
    tests offline **44 passed** (`test_genie_ontology_ddl.py`) + **111
    passed** (`test_genie_ontology_validate.py`); warehouse `STOPPED`
    antes/después. Coste estimado **~0,42 €** (33,84 min × 0,75 €/h; techo
    parcial 0,40 € superado marginalmente ~0,02 € por los 2 runs fallidos;
    factura real `[NO VERIFICADO]`); anotado en `docs/costs.md`. Pendiente
    de T-06/T-07: agente dev y humo (ventana SQL #1), publicación/dominio,
    aplicación prod y paridad estricta. **Workaround L-1 exigido por la
    persona (2026-12-18, coste 0 €):** metadatos de agente leídos de la API
    REST 2.1 de Unity Catalog y comparados por el diff; forzado determinista
    `--force-metric-view-metadata`/`force_metric_view_metadata` documentado en
    `README.md` y `RUNBOOK.md` §9.11 (ver `evidence/t05-dev-run.md` §9).

- [x] **T-06 — 3 Pages y dominio del catálogo aprobado dev y Genie Agent dev + humo (ventana SQL #1)**
  - **Objetivo:** aplicar y verificar las **3 Pages aprobadas** ya
    versionadas en T-04 (`ontology/pages/*.json`: metodología/frescura; modelo
    semántico/KPIs; relaciones entre tablas y recetas ES/EN; sin PII ni la
    columna interna prohibida; dominio de sistema `General`, estado vigente
    `PUBLISHED` tras confirmar permisos de publicación en T-06; el objetivo
    inicial partía de `DRAFT`) por REST en dev
    (`/api/2.0/knowledge/pages`), y el **dominio del catálogo aprobado**
    (declarado/implementado en `ontology/domains.json`, con su tag gobernado
    y aplicado por REST `/api/2.0/domains`; verificado en dev);
    si falla la escritura REST de Pages o del dominio por permisos o
    disponibilidad, documentar desviación aprobada y pasos UI en RUNBOOK sin
    bloquear el resto; crear el Genie Agent de dev (config versionada en `agents/` o
    export saneado + pasos UI) sobre `job_offers_dev.gold` y metric views
    certificadas con instrucciones, ejemplos, joins y sinónimos; las
    instrucciones y preguntas de ejemplo deben incluir filtros combinados y
    cruces entre tablas (rol+país+mes, skill+rol+país, empresa+skill); primer
    humo en **ES y EN** con pocas preguntas (incluida al menos una con filtros
    y/o cruce) en la **ventana #1** (agrupar y cerrar el warehouse al
    terminar), comprobando que responde con cifras coherentes; tests de
    configuración del agente (`test_genie_ontology_agents.py`).
  - **Comprobación:** `python -m pytest databricks_notebooks/tests/test_genie_ontology_agents.py -q`,
    export/evidencia del agente, `warehouses list` antes/después y anotación de
    coste en `docs/costs.md`; evidencia en `evidence/t06-dev-agent.md`.
  - **Coste:** ventana SQL #1 (~0,43 €); techo parcial acumulado hasta aquí
    **≤ 0,83 €** (T-05 ≤ 0,40 € + T-06 ~0,43 €).
  - **Estimación:** 2–3 h. **Punto de parada: revisar `git log -p` del grupo
    T-04..T-06.**
  - **Resultado T-06 (2026-12-18, evidencia en `evidence/t06-dev-agent.md`):**
    `agents/` versionado (`agent.json` 17 objetos certificados = 11 tablas
    gold + 6 metric views; `instructions.md` en inglés con enrutado/frescura/
    ES-EN/filtros-cruces/privacidad; 6 pares ES/EN; 12 joins con cardinalidad
    y columnas gold) y `serialized_space` v2 determinista en
    `agents/spaces/{job_offers_dev,job_offers}.geniespace.json` (`agent_space.py`
    + `cli.py agents --check` rc=0); recurso bundle
    `resources/genie_ontology.genie_space.yml` (`genie_spaces.talent_market_lens`)
    desplegado en dev (Created; 21 ficheros; sin ejecutar job ni SQL); export
    `get-space --include-serialized-space` verificado (17 identificadores
    `job_offers_dev.gold.*`; la API normaliza `metric_views` dentro de
    `tables` y el texto en líneas, preservando IDs, joins y preguntas).
    Dominio `ontology/domains.json` aplicado: política de tag gobernado
    `job_offers_domain` + dominio `domains/job-offers` (`domain_id` RFC-1034;
    `ddl.domain_resource_id` + tests); 3 Pages verificadas por `GET` detalle y
    publicadas (`PUBLISHED`) por REST (permisos confirmados); `ddl --dry-run`
    dev **0 changes**. Humo ventana SQL #1: 4 preguntas ES/EN agrupadas
    (~14:42:57–14:45:25 UTC; `warehouses list` `STOPPED` antes; parada
    explícita y `STOPPED` después): 291 ofertas (ES y EN), 36 500 EUR
    (skill+rol+país+mes) y Randstad (empresa+skill), conformes con la
    referencia dev de T-05. Coste T-06 **~0,43 €** estimados (factura real
    `[NO VERIFICADO]`; 1/3 ventanas; acumulado ~0,85 € de 2 €), anotado en
    `docs/costs.md`. Tests offline **15 + 44 + 111 = 170 passed**; `validate`,
    `render --check`, `agents --check` y `convergence --check` rc=0. Pendiente
    `verifier`, prod T-07/T-08, benchmark T-09, vídeo T-10 y factura real.

## 3. Prod, agente prod y benchmark

- [x] **T-07 — Aplicación en prod (aprobación explícita) y verificación**
  - **Objetivo:** con aprobación explícita de la persona, `bundle validate -t prod`,
    deploy prod y ejecución manual de `genie_ontology`; verificar metric views,
    certificación y paridad en `job_offers`;
    `python databricks_notebooks/genie_ontology/cli.py ddl --dry-run --config-dir databricks_notebooks/genie_ontology --catalog job_offers`
    con 0 cambios (solo lectura CLI/REST o `--live-state <json>`, sin SQL
    warehouse; sin segundo run de pago en prod; idempotencia de dev en T-05);
    warehouse `STOPPED`; coste anotado.
  - **Comprobación:** `databricks bundle validate -t prod --profile vs_code`,
    `databricks bundle deploy -t prod --profile vs_code`,
    `databricks bundle run genie_ontology -t prod --profile vs_code`,
    CLI de solo lectura de tags/objetos y `warehouses list`;
    `evidence/t07-prod-run.md`.
  - **Coste:** DBU de 1 run de prod (base 0,75 €/h; medir; techo parcial
    **0,25 €**; techo acumulado hasta aquí ≤ 1,08 €).
  - **Estimación:** 1–2 h.
  - **Resultado T-07 (2026-12-18, evidencia en `evidence/t07-prod-run.md`):**
    aprobación explícita de la persona; `bundle validate -t prod` OK;
    `bundle deploy -t prod` **parcial rc=1**: creó el job `genie_ontology` prod
    (id `384666574116605`, sin schedule, clúster single-node) y permisos y subió
    156 ficheros, pero falló al crear `genie_spaces.talent_market_lens` (T-08)
    con 403 y mensaje de tablas metric view inexistentes (aún no creadas; sin
    SQL ni acciones extra; T-08 redesplegará). **1 run manual**
    `233543431980875` (tarea
    `815851621613111`) **SUCCESS** en **603,603 s (10 min 03,6 s)** (setup 442 s
    + ejecución 161 s): **23 cambios reales** = 6 metric views (`CREATE VIEW ...
    WITH METRICS LANGUAGE YAML`) + 17 tags de certificación (11 tablas/vistas
    gold de negocio + 6 metric views), 23/23 SQL y 0 REST; dominio/Pages a 0
    (ya coincidían a nivel workspace/cuenta desde T-06; no se aplicó nada de
    Pages/dominio/agente prod en T-07). Wrapper/API 2.1 desplegado y ejecutado
    (metadatos leídos por API 2.1 en el wrapper; las views aún no existían al
    crear → fallback canónico; stdout no expuesto; API 2.1 viva confirmada
    post-run por GET directo y `ddl --dry-run` CLI). **Paridad estricta OK:**
    `mode=strict`, `strict=true`, `ok=true`, `blocking=false`; 37 KPIs, **31
    evaluados, 31 conformes, 0 desviaciones, 6 omitidos solo-export, 0
    errores** (`data_date 2026-12-16`). Verificación viva: 18 objetos en
    `job_offers.gold` (10 tablas, 2 vistas, 6 metric views `METRIC_VIEW` con
    `version: 1.1`), **17 certificados** (`system.certification_status =
    certified`), `v_ai_review_sample` sin certificar, **44 tags ajenos
    preservados** y tags de catálogo/esquema intactos; API 2.1 devuelve
    `display_name`/`format`/`synonyms` y comentarios en todas las columnas de
    las 6 metric views; `cli.py ddl --dry-run ... --catalog job_offers
    --profile vs_code` **rc=0, 0 changes** (0 SQL/REST; aviso
    `benchmark/questions.json` T-09). Tests offline **170 passed**
    (`test_genie_ontology_validate.py` + `test_genie_ontology_ddl.py` +
    `test_genie_ontology_agents.py`); `cli.py validate` rc=0. Warehouse
    `STOPPED` (`num_clusters=0`) antes y después; 0 SQL. Coste **~0,126 €
    estimados** (603,603 s × 0,75 €/h; techo parcial 0,25 € no superado;
    acumulado spec ~0,98 € de 2 €; peor caso con 2 ventanas pendientes ~1,84 €;
    factura real `[NO VERIFICADO]`), anotado en `docs/costs.md`. Pendiente
    `verifier`, T-08 (redespliegue del Genie space prod y verificación),
    T-09/T-10/T-11.

- [x] **T-08 — 3 Pages y dominio del catálogo aprobado prod, Genie Agent prod y `AGENTS.md`**
  - **Objetivo:** aplicar/verificar las **3 Pages aprobadas** y el **dominio
    del catálogo aprobado** (declarado en `ontology/domains.json`) en prod por REST
    (mismo contenido versionado que dev; si falla la escritura REST, desviación
    aprobada y pasos UI en RUNBOOK sin bloquear Pages ni dominio); crear/alinear el
    Genie Agent de prod desde el mismo origen sobre `job_offers.gold` y metric
    views certificadas (≤ límite del producto confirmado en T-01: 50, las
    metric views cuentan), con instrucciones/ejemplos/joins para filtros y
    cruces entre tablas; proponer a la persona el diff de `AGENTS.md` (bloque
    breve: métricas canónicas, agente, frescura y reglas) y aplicarlo tras
    aprobación; actualizar
    `docs/RUNBOOK.md` con el paso manual si la configuración no es 100 % como
    código; añadir a `databricks_notebooks/tests/test_genie_ontology_agents.py`
    el test `-k prod` (RF-7) que valida configuración/objetos del agente de prod
    y los campos de la evidencia.
  - **Comprobación:** `python -m pytest databricks_notebooks/tests/test_genie_ontology_agents.py -q -k prod`,
    `databricks bundle deploy -t prod --profile vs_code` **rc=0** (cerrar el
    deploy parcial de T-07 creando `genie_spaces.talent_market_lens` con las 6
    metric views ya existentes; registrar la salida exacta y, si reaparece 403,
    tratarlo como permisos), evidencia del agente (export/API/UI saneada), diff
    aprobado de `AGENTS.md`, recuento de objetos ≤ límite confirmado;
    `evidence/t08-prod-agent.md`.
  - **Coste: 0 €** (sin SQL; configuración por API/CLI/UI). **Estimación:** 2–3 h.
  - **Resultado T-08 (2026-12-18, evidencia en `evidence/t08-prod-agent.md`):**
    dominio `job_offers_domain` (`domain_id=job-offers`, descripción coincidente)
    y **3 Pages `PUBLISHED`** verificados en prod por REST de solo lectura contra
    `ontology/{domains.json,pages/*.json}` (0 escrituras; contenido, estado,
    display y sinónimos ES/EN como conjunto coinciden). **Cierre del deploy
    parcial de T-07:** `bundle validate -t prod` OK y `bundle deploy -t prod`
    **rc=0** (`Created genie_spaces.talent_market_lens` y `.permissions`,
    `Files: 0 uploaded, 0 deleted`, `Resources: 2 created, 0 changed, 0 deleted,
    8 unchanged`), sin 403, sin ejecutar job/SQL ni tocar `elt`; warehouse
    `STOPPED` antes/después. **Agente prod** `talent_market_lens` verificado por
    `genie list-spaces` (2 espacios: prod y dev) y `get-space
    --include-serialized-space`: `version=2`, título/descripción de
    `agent.json`, **17 identificadores `job_offers.gold.*`** certificados (11
    tablas/vistas + 6 metric views, ≤ 50; sin dev/bronze/silver/ops ni
    `v_ai_review_sample`), **12 `sample_questions`**, 1 `text_instructions`
    (43 líneas concatenadas = `instructions.md`, 4529 caracteres) y **12
    `join_specs`** con backticks y `MANY_TO_ONE`; comparación normalizada con
    `agents/spaces/job_offers.geniespace.json` **exacta**. Tests: `-k prod`
    **2 passed**, `test_genie_ontology_agents.py` **18 passed**,
    `test_genie_ontology_ddl.py` **44 passed**, `test_genie_ontology_validate.py`
    **111 passed** (total **173 passed**); checker `serialized_space` endurecido
    acotado (`expected_catalog`, backticks/alias de joins) con tests negativos;
    `validate`, `render --check` y `agents --check` rc=0. `AGENTS.md`: **versión
    breve aprobada por la persona y aplicada** (documento aprobado el 2026-12-18;
    propuesta original conservada en `evidence/t08-agents-md-proposal.md`);
    `docs/RUNBOOK.md` §9.12 actualizado con el redeploy prod y la verificación.
    **Coste 0 €**
    (0 runs, 0 ventanas SQL; ventanas consumidas **1/3** sin cambios; acumulado
    estimado **~0,98 €** de 2 €; factura real `[NO VERIFICADO]`); `docs/costs.md`
    sin cambios. Pendiente `verifier`; T-09 benchmark (ventana SQL #2), T-10
    vídeo (ventana SQL #3), T-11 cierre.

- [x] **T-09 — Benchmark de aceptación en prod (ventana SQL #2)**
  - **Objetivo:** fijar el benchmark de **15–20 preguntas en 5 categorías**
    (enrutado, ofertas/empresas, salario, skills, IA/tendencia), bilingüe ES/EN,
    con `expected`, fuente de referencia, `filters`/`tables`/`joins` y
    tolerancia; **al menos la mitad (≥ 8–10)** deben combinar 2+ filtros o un
    join entre tablas e incluir los ejemplos obligatorios de RF-10 (Data
    Engineer en España en noviembre de 2026; mediana salarial de Data Engineer
    en España con Python en noviembre de 2026; empresa con más ofertas de Data
    Analyst en Países Bajos con SQL; ofertas de IA en remoto en España el último
    mes); crear
    `databricks_notebooks/tests/test_genie_ontology_benchmark.py` (estructura,
    cobertura de 5 categorías, bilingüe, cobertura de filtros/cruces ≥ 50 % y
    ejemplos, `expected`/tolerancia, privacidad);
    ejecutarlo contra el agente de prod en la **ventana #2**; si alguna pregunta
    falla, corregir instrucciones/metric views/agente y repetir dentro de la
    misma ventana; si se agota, parar y pedir aprobación; registrar por pregunta
    el resultado saneado y el SQL/razonamiento observado; cerrar warehouse;
    anotar coste.
  - **Comprobación:** `python -m pytest databricks_notebooks/tests/test_genie_ontology_benchmark.py -q`,
    `evidence/t09-benchmark.md` con todas las preguntas en Verde (o desviación
    aprobada por la persona) y `warehouses list` antes/después.
  - **Coste:** ventana SQL #2 (~0,43 €; techo parcial acumulado ≤ 1,51 €).
  - **Estimación:** 2–3 h. **Punto de parada: revisar `git log -p` del grupo
    T-07..T-09.**
  - **Resultado T-09 (2026-12-18, evidencia en `evidence/t09-benchmark.md`):**
    `benchmark/questions.json` con **16 preguntas** en las 5 categorías
    (`routing` 3, `offers_companies` 4, `salary` 4, `skills` 3, `ai_trend` 2),
    bilingües ES/EN, **11/16 complejas (68,8 %)** por 2+ filtros/cruces y los 4
    ejemplos obligatorios RF-10 con sus dimensiones; valores `expected`
    trazables desde `parity.json` (KPIs y `example_*`) o mediciones locales
    DuckDB sobre `gold/pbi_export` prod (`data_date 2026-12-16`), con SQL de
    referencia saneada en `reference`/`notes`; sin PII ni columna interna.
    `test_genie_ontology_benchmark.py` (**9 passed**) cubre estructura/count,
    categorías, bilingüe, ≥50 % complejas, ejemplos y dimensiones, fuentes,
    tablas/metric views existentes, estados y privacidad; tests previos de
    config real ajustados mínimamente a la presencia de `benchmark_questions`
    (**agents 19 + validate 111 + ddl 44; total 183 passed**).
    **Ventana SQL #2:** `warehouses list` `STOPPED` (`num_clusters=0`) a las
    21:48:28 UTC; **32 preguntas ES/EN** lanzadas con `genie
    start-conversation` al agente prod `talent_market_lens` (primera 21:48:36
    UTC y tanda paralela 21:49:24–21:50:49 UTC): 29/32 conformes en el primer
    intento y 3 fallos diagnosticados (`Q06 ES` 0 vs 79 por filtrar
    `country ILIKE '%Países Bajos%'`; `Q07 ES` 3 804 vs 884 por omitir el
    filtro `country='Spain'`; `Q15 EN` 2 vs 1 por `add_months` en vez de
    ventana rodante de 30 días). **Corrección 0 €** en
    `agents/instructions.md` (valores canónicos en inglés de país/rol y no
    omitir filtros; `companies_hiring` con `country`+`posted_month`; «último
    mes» = `posted_date > MAX(posted_date) - INTERVAL 30 DAYS`, sin
    `add_months`), regeneración de los 2 `.geniespace.json` con `cli.py agents`
    y `bundle deploy -t prod` rc=0 a las 21:52:31 UTC (0 jobs, 0 SQL; y
    `bundle deploy -t dev` rc=0 a las 21:59:01 UTC, 0 jobs, 0 SQL, para
    mantener dev/prod desde el mismo origen; verificación de solo lectura: el
    `text_instructions` vivo concatena `instructions.md`, 5 613 caracteres, en
    ambos espacios); reintento
    de las 3 preguntas en la misma ventana → conformes. **Resultado final
    16/16 en Verde en ES y EN (32/32)**, solo con `job_offers.gold.*` y metric
    views certificadas, sin bronze/silver/ops, filas individuales, PII ni
    texto interno; parada explícita 21:53:23 UTC y `STOPPED` (`num_clusters=0`)
    confirmado 21:53:30/21:53:35 UTC (~4 min 47 s activos; mínimo facturable
    10 min). Coste **~0,43 € estimados** (ventana #2; 2/3 ventanas consumidas;
    acumulado spec **~1,41 € de 2 €**; factura real `[NO VERIFICADO]`),
    anotado en `docs/costs.md`. `validate`, `agents --check` y `convergence
    --check` rc=0. Pendiente `verifier`, T-10 (ventana #3) y T-11.

## 4. Vídeo y cierre

- [x] **T-10 — Pregunta del vídeo (no-KPI, cruce de tablas), guion en inglés y grabación (ventana SQL #3)**
  - **Objetivo:** con una **pregunta natural aprobada por la persona que
    obligue a relacionar varias tablas y que no sea un KPI existente del
    informe/dashboard** (los 3 candidatos de T-01 quedan solo como prueba/humo),
    preparar el **guion en inglés de 60–90 s** (prompts exactos, valor esperado
    calculado contra export/Gold y contrastado con la referencia registrada,
    orden de la demo, checklist de privacidad y de grabación); crear
    en `databricks_notebooks/tests/test_genie_ontology_docs.py` el test
    `-k video` (RF-13: campos de `evidence/t10-video.md`, pregunta no-KPI con
    cruce de tablas y coincidencia del valor observado con la referencia);
    en la **ventana #3**, ejecutar el/los prompt(s) en el agente de prod y que
    la persona grabe la pantalla; registrar en evidencia el enlace/ubicación
    del fichero, duración, prompts, valor esperado/observado y conformidad, sin
    PII; si la persona decide guardar el vídeo fuera del repo, anotar la
    decisión.
  - **Comprobación:** `python -m pytest databricks_notebooks/tests/test_genie_ontology_docs.py -q -k video`,
    revisión de `evidence/t10-video.md` y de la lista de comprobación; contraste
    del valor con la referencia calculada (y `benchmark/parity.json` si
    aplica); `warehouses list` antes/después; coste anotado en `docs/costs.md`.
  - **Coste:** ventana SQL #3 (~0,43 €; techo parcial acumulado **≤ 1,94 €**,
    sin margen para ventanas extra sin aprobación).
  - **Estimación:** 1–2 h.

- [x] **T-11 — Documentación, coste, convergencia y cierre**
  - **Objetivo:** actualizar `docs/RUNBOOK.md` (paso manual tras cambio de
    metric views/agente/3 Pages y dominio aprobado; operativa de ventanas SQL y presupuesto),
    `docs/DATA_SOURCES.md` (o documento equivalente), `docs/costs.md` con el
    cierre real y `[NO VERIFICADO]` de factura; ampliar
    `databricks_notebooks/tests/test_genie_ontology_docs.py` (creado en T-10 si
    no existe) con los tests de documentación, coste y convergencia; cerrar
    `convergence.md` con la matriz `RF → comando → evidencia → estado` y la
    comprobación real; revisión final de la persona.
  - **Comprobación:** `python -m pytest databricks_notebooks/tests/test_genie_ontology_docs.py -q`,
    `python databricks_notebooks/genie_ontology/cli.py convergence --check specs/016-Genie-Ontology/convergence.md --require-green`
    y evidencia de cierre; `evidence/t11-close.md`.
  - **Coste: 0 €.** **Punto de parada: revisión final del grupo.**

## Dependencias y orden

```
T-01 → T-02 → T-03 → T-04 → T-05 → T-06 → T-07 → T-08 → T-09 → T-10 → T-11
```

- T-02 puede empezar tras T-01; T-03 y T-04 dependen de T-02.
- T-05 depende de T-03/T-04; T-06 de T-05 (y de los spikes de T-01);
  T-07 de T-06; T-08 de T-07; T-09 de T-08; T-10 de T-09 (y del diseño y
  aprobación de la pregunta natural no-KPI con cruce de tablas por la persona);
  T-11 de todo.
- T-07 (deploy y run prod) y la pregunta/dato del vídeo requieren
  aprobación/petición explícita de la persona (las **3 Pages y el dominio del
  catálogo ya están aprobados** el 2026-12-18; se implementan en T-06/T-08);
  el merge a `main`, el tag y el borrado de la rama también (el push de la rama
  sigue la política vigente de `AGENTS.md`).

## Presupuesto acumulado

| Fase | Coste esperado | Techo |
|---|---|---|
| T-01–T-04 | 0 € (desarrollo local y CLI de lectura; sin runs ni SQL) | 0 € |
| T-05–T-08 | DBU dev ≤ 0,40 € + DBU prod ≤ 0,25 € + ventana SQL #1 (~0,43 €) | 1,08 € |
| T-09–T-10 | ventana SQL #2 benchmark + #3 grabación (2 × ~0,43 €) | 0,86 € |
| T-11 | 0 € | 0 € |
| **Total** | **~1,4–1,6 €** | **≤ 2 € (1,94 € de techo)** |

El techo operativo de esta spec es **2 €** para el conjunto (jobs + SQL
warehouse) y **máximo 3 ventanas SQL**; la base de cálculo es 0,75 €/h de
clúster clásico y ~0,43 € por despertar del warehouse. Cualquier cargo propio
observado de Genie Agent cuenta contra el techo y se registra en
`docs/costs.md`. Si un run o ventana supera lo previsto, se amenaza el techo o
se agotan las ventanas antes de cerrar, se para y se pide aprobación a la
persona antes de seguir. Todo gasto se anota en `docs/costs.md` con motivo,
identificador y coste.
