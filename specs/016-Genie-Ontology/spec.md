# Especificación funcional: ontología de Genie (certificación, metric views y agentes)

> **Abierta el 2026-12-17.** Rama `spec/016-genie-ontology`, creada desde `main`
> (`84118d3`, con la spec 015 fusionada) en el worktree
> `talent-market-lens-016`.
>
> **Decisiones confirmadas por la persona (2026-12-17):**
> - **Alcance:** Genie Agents en **prod y dev**, solo capa **gold** (tablas gold
>   expuestas + metric views; sin bronze/silver/ops). El agente de prod es el de
>   la demo; el de dev sirve para ensayar sobre `job_offers_dev`.
> - **Certificación:** tag gobernado oficial
>   `system.certification_status = certified` en **tablas gold expuestas y metric
>   views** (el permiso `ASSIGN` sobre el tag se comprueba en T-01).
> - **Metric views:** **espejo del dashboard** (`Job_Offers_Dashboard.pbip` /
>   `gold/pbi_export`), 5–8 KPIs con paridad de cifras sobre `fact_offers` con
>   los mismos filtros; definición YAML versionada en el repo.
> - **Entorno:** instrucciones del agente, sinónimos ES/EN, display names,
>   preguntas de ejemplo y joins declarados **+ dominios y Pages de Unity
>   Catalog**. Sin fuentes de conocimiento externas (Power BI/knowledge
>   sources).
> - **Configuración como código:** spike en T-01 de API/CLI/bundle para
>   versionar el Genie Agent; si se puede, se versiona en el repo; si no, export
>   saneado + pasos de UI en el RUNBOOK.
> - **Benchmark:** 15–20 preguntas en 5 categorías (enrutado, ofertas/empresas,
>   salario, skills, IA/tendencia), con respuesta esperada contrastada contra
>   export/SQL.
> - **Benchmark con filtros y cruces (2026-12-18):** las preguntas no serán
>   KPI directos; **al menos la mitad (≥ 8–10)** combinarán **2+ filtros** o un
>   **join entre tablas** (p. ej. ofertas de Data Engineer en España en
>   noviembre de 2026; mediana salarial de Data Engineer en España con Python en
>   noviembre de 2026; empresa con más ofertas de Data Analyst en Países Bajos
>   con SQL; ofertas de IA en remoto en España el último mes). Las metric views
>   y la configuración del agente expondrán las dimensiones y joins necesarios.
> - **Vídeo:** en **inglés**, 60–90 s, lo graba la persona; la spec entrega
>   guion, prompts, valor esperado y checklist.
> - **Vídeo con cruce de tablas y pregunta no-KPI (decisión 2026-12-18):** las 3
>   preguntas/datos candidatos de T-01 (Total Job Offers, Remote-Friendly Share,
>   demanda de Python) **no son válidos para el vídeo**; pueden usarse como
>   prueba/humo, pero la pregunta del vídeo debe ser una pregunta natural que
>   cualquier persona haría, que obligue al agente a **relacionar datos de
>   varias tablas** y que **no sea un KPI existente del informe/dashboard**; su
>   diseño y valor esperado se cierran antes de T-10.
> - **Pages aprobadas (decisión 2026-12-18):** se incluirán **3 Pages** de
>   Unity Catalog en el proyecto para demostrar más contexto (documentación y
>   contexto de negocio/recetas para usuarios; no sustituyen la definición
>   técnica de relaciones, que vive en metric views/joins del agente). Su
>   contenido se diseña y versiona en `ontology/pages/*.json` antes de T-06 y
>   se aplica por REST en dev (T-06) y prod (T-08), coste 0 €.
> - **Dominio del catálogo (decisión de la persona 2026-12-18: APROBADO):** el
>   dominio del catálogo se declara/implementa en `ontology/domains.json` y se
>   aplica en dev (T-06) y prod (T-08), junto con las 3 Pages aprobadas,
>   coste 0 €. Si la escritura REST fallara por permisos o disponibilidad, se
>   documentará desviación aprobada y pasos UI en `docs/RUNBOOK.md` sin
>   bloquear las Pages ni el resto de la spec (RF-8).
> - **Presupuesto operativo:** techo **≤ 2 €** (DBU de jobs + ventanas de SQL
>   warehouse, máximo 3 despertares); 0 € de tokens de IA.
>
> **Coste al abrir:** 0 € consumidos, 0 runs, 0 ventanas SQL; warehouse
> `STOPPED`.

## Contexto y objetivo

Tras la spec 015, Unity Catalog tiene comentarios y tags en catálogo, esquemas,
tablas y columnas de `job_offers` y `job_offers_dev`, y `AGENTS.md` está
sincronizado en el workspace; Genie Code responde sobre **metadatos** y enruta
consultas. Falta la capa que necesita **Genie Agent** (analista de datos en
lenguaje natural, antes Genie Spaces) para responder preguntas de negocio con
cifras: qué tablas están **certificadas**, qué métricas existen y qué significan
(**metric views**), qué instrucciones, sinónimos, ejemplos y relaciones usar
(instrucciones del agente, display names, sinónimos ES/EN, joins), y qué
lenguaje de dominio tiene el catálogo (dominios y Pages de Unity Catalog).

El dashboard de referencia es `Job_Offers_Dashboard.pbip` (Power BI, modo
Import) sobre el export `gold/pbi_export` (`fact_offers` con 50 columnas, sin
tablas puente; `gold/pbi_export_dev` en dev). El resultado final de la spec es
una prueba pública del proyecto entero: un **vídeo en inglés** en el que la
persona pregunta a Genie una pregunta natural que **relaciona varias tablas**
(no un KPI ya existente del informe) y la respuesta coincide con el valor
esperado calculado contra el export/Gold.

**Objetivo (resultado único):** una **ontología de Genie versionada en Git y
aplicada de forma idempotente a Unity Catalog** (metric views YAML en gold,
certificación oficial de tablas gold y metric views, dominios y Pages) más
Genie Agents alineados en prod y dev (instrucciones, sinónimos ES/EN, ejemplos
y joins) que responden un **benchmark de 15–20 preguntas de negocio** con cifras
conformes al dashboard/export, demostrado con un **vídeo en inglés** de 60–90 s
con una pregunta natural que cruza tablas y un valor esperado contrastado.

## Fuera de alcance

- Incluir tablas de `bronze`, `silver` u `ops` en los agentes o certificarlas.
- Cambiar datos, tablas, vistas existentes o esquemas del modelo; solo se añaden
  objetos nuevos (metric views, tags de certificación, dominios/Pages, agentes).
- Editar descripciones/tags de la 015 a mano en Catalog Explorer como fuente de
  verdad; si la 016 detecta un error de metadata, se corrige en su JSON y se
  aplica con el job de la 015 dentro de esta rama.
- Fuentes de conocimiento externas (Power BI, archivos, knowledge sources).
- Tocar el job semanal `elt`, los scrapers o la extracción IA.
- Grabar el vídeo desde el orquestador: lo graba la persona.
- Publicar el vídeo o fusionar a `main` (tag/borrado de rama) sin petición
  explícita de la persona; el push de la rama sigue la política de `AGENTS.md`.
- Solucionadores de CAPTCHA, servicios de pago o verificación de identidad.

## Historias de usuario

- Como persona, quiero preguntar a Genie Agent en español y en inglés por los
  KPIs del dashboard y obtener la misma cifra que en Power BI, para demostrarlo
  en un vídeo público.
- Como mantenedora, quiero cambiar una metric view o una instrucción en un PR y
  aplicarla con un job repetible, sin tocar la UI ni despertar el warehouse.
- Como analista nueva, quiero saber qué tablas están certificadas, qué métricas
  son canónicas y con qué relaciones se unen, sin abrir cinco notebooks.

## Requisitos funcionales (EARS)

Cada requisito incluye el comando o prueba verificable que se usará en
`convergence.md`. Los comandos son los previstos al abrir la spec; T-02 fija el
nombre final del módulo, de los tests y de los subcomandos y, si cambian,
actualiza `convergence.md` manteniendo la prueba equivalente.

- **RF-1 — Fuente única versionada.** Cuando se defina o cambie una metric
  view, la lista de objetos certificados, un dominio, una Page o la
  configuración de un agente, el sistema deberá tomarlo de ficheros versionados
  en `databricks_notebooks/genie_ontology/` (ruta y formato definitivos en
  T-02), que serán la única fuente de verdad; los cambios se revisan por PR.
  *Verificable con:*
  `python databricks_notebooks/genie_ontology/cli.py validate --config-dir databricks_notebooks/genie_ontology`
  y `python -m pytest databricks_notebooks/tests/test_genie_ontology_validate.py -q -k load`.

- **RF-2 — Metric views con metadatos de agente.** El repo deberá declarar
  **5–8 metric views** sobre `gold` que cubran los KPIs principales del
  dashboard, cada una con descripción, `display_name`, sinónimos ES/EN,
  formato, dimensiones, medidas, filtros y joins necesarios —incluidas las
  dimensiones y joins que exigen los filtros y cruces del benchmark (país,
  región, ciudad, `role_category`, `posted_date`/`PostedYearMonth`,
  `WorkModeBucket`, experiencia, fuente, empresa y skills vía
  `fact_offer_skills`/`dim_skill_list`)—; identificadores en inglés, sin
  secretos ni PII ni valores reales de ejemplo. *Verificable con:*
  `python -m pytest databricks_notebooks/tests/test_genie_ontology_validate.py -q -k "metric_view or synonyms or privacy"`
  y `python databricks_notebooks/genie_ontology/cli.py validate --config-dir databricks_notebooks/genie_ontology`.

- **RF-3 — Paridad con el dashboard.** Cuando se consulten las medidas de las
  metric views, sus cifras deberán reproducir las del dashboard
  (`Job_Offers_Dashboard.pbip` / `gold/pbi_export`) sobre `fact_offers` con los
  mismos filtros, dentro de la tolerancia declarada (recuentos exactos,
  porcentajes ±0,1 pp, importes en EUR ±1 € por redondeo). La verificación se
  hace en el clúster del job (sin SQL warehouse) y queda registrada. *Verificable
  con:* `python -m pytest databricks_notebooks/tests/test_genie_ontology_validate.py -q -k parity`
  y evidencia de paridad en `evidence/t03-metric-views.md`,
  `evidence/t05-dev-run.md` y `evidence/t07-prod-run.md`.

- **RF-4 — Aplicación idempotente sin SQL warehouse.** El sistema deberá aplicar
  metric views, certificación, **3 Pages aprobadas** y el **dominio del
  catálogo aprobado** (declarado en `ontology/domains.json`) a `${var.catalog}`
  desde el mismo origen, mediante un job
  propio del bundle `genie_ontology` sin schedule y con clúster de job (nunca
  SQL warehouse), aplicando solo lo que cambie. Los objetos gestionados
  ausentes (metric views, Pages y dominio) se crearán en el diff
  (los Genie Agents se configuran aparte en T-06/T-08); si la validación falla o falta un objeto fuente o referenciado
  (catálogo, esquema, tabla o columna de `gold` declarada, metric view
  referenciada por la certificación o por el agente que no esté declarada en la
  configuración —referencia rota—), el job fallará sin aplicar cambios
  parciales. En dev, la segunda
  ejecución debe terminar con **0 cambios**; en prod, tras el run, el
  `ddl --dry-run` debe devolver 0 cambios. *Verificable con:*
  `databricks bundle validate -t dev --profile vs_code`,
  doble `databricks bundle run genie_ontology -t dev --profile vs_code` y
  `python databricks_notebooks/genie_ontology/cli.py ddl --dry-run --config-dir databricks_notebooks/genie_ontology --catalog job_offers_dev`.

- **RF-5 — Certificación oficial.** Las tablas de `gold` expuestas a los
  agentes y **todas** las metric views deberán llevar el tag gobernado
  `system.certification_status = certified` en dev y prod; `bronze`, `silver` y
  `ops` no se certifican. Si en T-01 se confirma que falta permiso `ASSIGN`
  sobre el tag gobernado, la tarea se bloquea y se avisa a la persona (no se
  sustituye por un tag propio sin aprobación). *Verificable con:*
  `databricks tables get <catalog>.gold.<table> --profile vs_code -o json`,
  `python -m pytest databricks_notebooks/tests/test_genie_ontology_ddl.py -q -k certification`
  y evidencia en `evidence/t05-dev-run.md` y `evidence/t07-prod-run.md`.

- **RF-6 — Genie Agent de dev.** El sistema deberá configurar un Genie Agent
  sobre `job_offers_dev.gold` y sus metric views certificadas (hasta el límite
  del producto, asumido 50 objetos y confirmado en T-01) con instrucciones,
  preguntas de ejemplo, joins
  declarados y sinónimos ES/EN; la configuración se versionará en el repo si el
  spike de T-01 lo permite y, si no, se guardará un export saneado más los pasos
  de UI en el RUNBOOK. *Verificable con:*
  `python -m pytest databricks_notebooks/tests/test_genie_ontology_agents.py -q`,
  export/evidencia del agente y humo acotado en `evidence/t06-dev-agent.md`.

- **RF-7 — Genie Agent de prod.** El agente de prod deberá construirse desde el
  mismo origen que el de dev sobre `job_offers.gold` y sus metric views
  certificadas, y será el usado por el benchmark y el vídeo. *Verificable con:*
  `python -m pytest databricks_notebooks/tests/test_genie_ontology_agents.py -q -k prod`
  y export/evidencia de objetos del agente (solo gold certificadas + metric
  views, ≤ límite confirmado en T-01, instrucciones/ejemplos/joins) en
  `evidence/t08-prod-agent.md`.

- **RF-8 — Dominios y Pages de Unity Catalog.** El repo deberá declarar
  **3 Pages** de Unity Catalog del proyecto (aprobadas por la persona el
  2026-12-18; documentación/contexto de negocio y recetas para usuarios; no
  sustituyen la definición técnica de relaciones en metric views/joins) y el
  **dominio del catálogo** (catálogo, esquemas, tablas gold expuestas y agente),
  **aprobado por la persona el 2026-12-18**, declarado/implementado en
  `ontology/domains.json` y aplicado en dev (T-06) y prod (T-08); Pages y
  dominio se aplicarán de forma idempotente si el
  workspace y los permisos lo permiten. Si la escritura REST del dominio o de
  las Pages fallara por permisos o disponibilidad, se documentará la
  desviación aprobada por la persona en `convergence.md` y pasos UI en
  `docs/RUNBOOK.md` sin bloquear las
  Pages ni el resto de la spec. *Verificable con:*
  `python -m pytest databricks_notebooks/tests/test_genie_ontology_validate.py -q -k "domains or pages"`,
  CLI/API de solo lectura y evidencia en `evidence/t01-baseline.md`,
  `evidence/t06-dev-agent.md` y `evidence/t08-prod-agent.md`.

- **RF-9 — Sinónimos y bilingüismo ES/EN.** Las preguntas en español e inglés
  sobre una misma métrica deberán resolverse a la misma metric view/tabla y
  producir las mismas cifras; los sinónimos ES/EN y display names estarán
  declarados en las metric views o en las instrucciones del agente.
  *Verificable con:*
  `python -m pytest databricks_notebooks/tests/test_genie_ontology_validate.py -q -k synonyms`
  y el benchmark bilingüe de `evidence/t09-benchmark.md`.

- **RF-10 — Benchmark de aceptación.** El repo deberá contener un benchmark de
  **15–20 preguntas** en 5 categorías (enrutado, ofertas/empresas, salario,
  skills, IA/tendencia), cada una en ES y EN o par bilingüe equivalente, con
  respuesta esperada calculada contra el export/SQL/referencia, tolerancia y
  criterio de aprobado. **Al menos la mitad (≥ 8–10)** deberá combinar **2+
  filtros** o un **join entre tablas** (`fact_offers` con
  `fact_offer_skills`/`dim_skill_list`, `companies_complete_catalog`,
  `dim_calendar`), con ejemplos obligatorios: total de ofertas de Data Engineer
  en España en noviembre de 2026; mediana salarial de Data Engineer en España
  con Python en noviembre de 2026; empresa con más ofertas de Data Analyst en
  Países Bajos con SQL; ofertas de IA en remoto en España el último mes. Cada
  pregunta declarará sus `filters`, `tables`/`joins`, `expected` y `tolerance`;
  se ejecutará contra el agente de prod y cada pregunta quedará en Verde o con
  desviación aprobada por la persona. *Verificable con:*
  `python -m pytest databricks_notebooks/tests/test_genie_ontology_benchmark.py -q`
  y evidencia saneada en `evidence/t09-benchmark.md`.

- **RF-11 — Privacidad y evidencia.** Ninguna configuración, evidencia, captura
  ni salida de benchmark deberá contener `description_clean`, datos personales,
  correos, teléfonos, tokens, SAS ni IDs de cuenta; el vídeo solo mostrará
  cifras agregadas del dashboard público. *Verificable con:*
  `python -m pytest databricks_notebooks/tests/test_genie_ontology_validate.py -q -k privacy`
  y revisión del `verifier` sobre la evidencia.

- **RF-12 — Coste y ventanas SQL.** El coste operativo total de la spec no
  deberá superar **2 €** (DBU de jobs + ventanas de SQL warehouse, máximo **3
  despertares**); el warehouse deberá estar `STOPPED` antes y después de cada
  ventana; cada gasto se anotará en `docs/costs.md` con motivo, identificador y
  coste; cualquier cargo observado propio de Genie Agent distinto del SQL
  warehouse se anotará también y contará contra el techo de 2 €; si el techo o
  las ventanas se agotan o se amenaza el techo, se para y se pide aprobación a
  la persona. *Verificable con:*
  `databricks warehouses list --profile vs_code -o json` antes y después,
  `python -m pytest databricks_notebooks/tests/test_genie_ontology_docs.py -q -k costs`
  y revisión de `docs/costs.md`.

- **RF-13 — Vídeo en inglés.** La spec deberá entregar el guion en inglés
  (60–90 s), una **pregunta natural que relacione varias tablas y que no sea
  un KPI existente del informe/dashboard** (elegida por la persona; los 3
  candidatos de T-01 quedan solo como prueba/humo), los prompts exactos, el
  valor esperado calculado contra export/Gold, el checklist de grabación y la
  evidencia de la grabación realizada por la persona (enlace o ruta, duración,
  prompts y valor observado, sin PII); el valor de la respuesta de Genie de
  prod deberá coincidir con ese valor esperado/referencia. *Verificable con:*
  `python -m pytest databricks_notebooks/tests/test_genie_ontology_docs.py -q -k video`
  (valida los campos de `evidence/t10-video.md`: guion en inglés, prompts,
  duración 60–90 s, pregunta no-KPI con cruce de tablas, valor esperado y
  observado, ubicación y checklist, y que el valor observado coincide con la
  referencia calculada registrada en la evidencia y en `benchmark/parity.json`
  si aplica) y revisión de la grabación por la persona.

- **RF-14 — Documentación y cierre.** `docs/RUNBOOK.md` (paso manual tras
  cambios de metric views/agente), `AGENTS.md` (propuesta a la persona antes de
  aplicarla), `docs/DATA_SOURCES.md` y `docs/costs.md` se actualizarán sin
  contradecir la spec ni crear dos fuentes de verdad; se añadirá
  `databricks_notebooks/tests/test_genie_ontology_docs.py` y la convergencia
  saldrá en verde. *Verificable con:*
  `python -m pytest databricks_notebooks/tests/test_genie_ontology_docs.py -q`
  y
  `python databricks_notebooks/genie_ontology/cli.py convergence --check specs/016-Genie-Ontology/convergence.md --require-green`.

## Criterios de aceptación

1. Existe la ontología versionada (metric views, certificación, **3 Pages** y
   dominio aprobado del catálogo, instrucciones/ejemplos/joins del agente,
   benchmark) y los tests offline pasan.
2. El job `genie_ontology` se aplica en dev y en prod con éxito e idempotencia
   comprobada (dev: segunda ejecución con 0 cambios; prod: run + `ddl --dry-run`
   con 0 cambios), falla sin cambios parciales si falta un objeto
   fuente/referenciado o la validación falla, y sin despertar el SQL warehouse.
3. Las metric views reproduyen las cifras del dashboard dentro de la tolerancia
   declarada y las tablas gold expuestas + metric views están certificadas con
   `system.certification_status = certified`.
4. Los Genie Agents de dev y prod existen, están alineados desde el mismo
   origen y usan solo objetos `gold` certificados y metric views (≤ límite del
   producto, asumido 50 y confirmado en T-01).
5. El benchmark de 15–20 preguntas queda en Verde (o con desviación aprobada
   por la persona), en ES y EN, con al menos la mitad de las preguntas con 2+
   filtros o cruces entre tablas y los ejemplos obligatorios de RF-10.
6. El vídeo en inglés de 60–90 s está grabado por la persona y la respuesta de
   Genie coincide con el valor esperado de una pregunta natural que cruza
   tablas y no es un KPI del dashboard; evidencia registrada sin PII.
7. Coste total ≤ 2 €, warehouse `STOPPED` fuera de ventanas, RUNBOOK/coste/docs
   actualizados y convergencia `--require-green` en verde.

## `[NO VERIFICADO]` al abrir

- Permiso `ASSIGN` sobre el tag gobernado `system.certification_status` y si el
  workspace permite asignarlo por SQL/API o solo desde UI (spike T-01).
- Sintaxis, versión y soporte en el workspace de las metric views de Unity
  Catalog (`CREATE VIEW … WITH METRICS LANGUAGE YAML` y metadatos de agente
  `display_name`/sinónimos/formato); soporte de ejecución desde clúster de job
  y desde Genie Agent (spike T-01).
- Soporte de API/CLI/bundle para crear, actualizar y exportar Genie Agents como
  código (spike T-01).
- Disponibilidad, sintaxis y permisos de **dominios** y **Pages** de Unity
  Catalog en este workspace (spike T-01).
- Compatibilidad del validador de la 015 con tags `system.*`: el análisis
  offline inicial (`catalog_metadata/model.py`: `ALLOWED_TAG_KEYS` no admite
  `system.*`) indica que la certificación debe vivir en `certification.json`
  aplicada por el job `genie_ontology`, sin extender el validador de la 015; el
  DDL de la 015 no emite `UNSET TAGS` y no borra tags ajenos. Se confirma en
  T-01/T-02.
- Lista exacta de medidas y filtros del informe `Job_Offers_Dashboard.pbip` y
  valores de referencia del export `gold/pbi_export` (se inventarían en T-01).
- Candidatos de dato concreto para el vídeo y sus valores exactos (T-01;
  **descartados para el vídeo** por decisión del 2026-12-18: solo prueba/humo;
  nueva pregunta natural no-KPI con cruce de tablas por diseñar antes de T-10).
- Si el fichero de vídeo se versiona en el repo, se guarda en almacenamiento
  externo o solo se enlaza (decisión de la persona en T-10).
- Coste real por run del job `genie_ontology` y por ventana de SQL warehouse;
  facturación/allowance de Genie Agent (medir en cada ventana y anotar).
- Límite efectivo de objetos por Genie Agent (se asume 50) y si las metric
  views cuentan como objetos.
