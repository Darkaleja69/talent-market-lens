# Especificación funcional: recomendador de CVs con RAG y MLOps (retrieval híbrido, evaluación, ciclo de vida del modelo y serving local-first)

> **Abierta el 2026-12-26.** Rama `spec/017-cv-recommender`, creada desde
> `main` (`ad70ca9`, con la spec 016 fusionada) en el worktree
> `talent-market-lens-017`.
>
> **Decisiones confirmadas por la persona el 2026-12-26** (registradas sin PII
> en `evidence/t01-gobierno.md`; cualquier cambio de alcance o criterio se
> registra en `spec.md`, `plan.md` y `tasks.md`):
> - **Resultado único:** un **recomendador de ofertas para un CV** que corre en
>   local/navegador (el CV nunca sale de la máquina), alimentado por un
>   **modelo de retrieval entrenado, evaluado, versionado y registrado** en el
>   job semanal de Databricks (MLflow + Unity Catalog), con gate de promoción,
>   monitorización y rollback.
> - **RAG como retrieval, no como chatbot:** el corpus son los **perfiles
>   estructurados de oferta** de `gold` (skills, rol, seniority, país,
>   modalidad, salario, antigüedad); la consulta es el CV (skills con
>   evidencia + preferencias). La explicación con LLM es **opcional** y solo
>   añade citas a las ofertas recuperadas; por defecto el informe es
>   determinista.
> - **Serving:** artefacto pequeño y versionado publicado junto al export web
>   (`export_prefix`), inferencia en el cliente (página pública y CLI local).
>   **No** se paga Databricks Vector Search, **no** se levanta Model Serving
>   24/7 ni endpoint y **no** se despierta el SQL warehouse.
> - **Alcance de interfaz v1:** página pública y CLI local; ambas comparten
>   la misma lógica pura y el mismo artefacto.
> - **Embeddings:** representación aprendida en el job (co-ocurrencia de
>   skills/roles + reducción SVD determinista con semilla fija y convención de
>   signo) implementada con técnicas de Python puro (stdlib) y `numpy`
>   **aprobado explícitamente** para entrenamiento/features (justificación y
>   spike en `evidence/t01-gobierno.md`); el core mantiene camino puro de
>   respaldo y su disponibilidad en DBR 17.3 queda `[NO VERIFICADO]` hasta
>   T-07. BM25/IDF determinista como señal léxica.
> - **Privacidad local-first:** el CV no se persiste en Delta, repo, logs,
>   evidencia, locales del navegador ni telemetría; el artefacto público no
>   contiene `description_clean`, texto libre de ofertas, PII ni secretos. Los
>   tests usan CV sintéticos.
> - **LLM opcional gobernado (incluido en T-12):** solo CLI, desactivado por
>   defecto con flag explícito, redacción previa de PII, citas obligatorias a
>   ofertas recuperadas, abstención si no hay evidencia, prompt y schema
>   versionados, evaluación de groundedness con dobles locales y cap de coste
>   **≤ 0,05 €/llamada** y **≤ 1 €/mes compartido con la spec 013**.
> - **PDF:** en v1 se prueba también el PDF mediante CLI para preparar el
>   entorno (vía técnica y eventual dependencia Python a fijar en T-02/T-10,
>   justificada y aprobada según la constitución); el objetivo final es que
>   funcione correctamente en el navegador con `pdf.js` vendorizado
>   (dependencia JS justificada, fijada por versión y con licencia; sin CDN
>   para el CV).
> - **Umbrales y demo:** los umbrales de evaluación (`recall@10`,
>   `precision@5`, cobertura y abstención) se fijan inicialmente en T-05 tras
>   medir la línea base y se calibran con datos reales en T-17 (ampliación
>   2026-12-31) sin rebajarlos cosméticamente; vídeo/demo se decide en T-18/T-20.
> - **Ampliación de alcance confirmada por la persona el 2026-12-31:** la spec
>   017 incluye, antes del primer lanzamiento, la **mejora y calibración del
>   modelo** (evaluación realista sin fuga, corpus/banco alineados, mejora de
>   retrieval/ranking con configs versionadas, paridad de la página y gate en
>   verde en dev con umbrales calibrados); no se crea otra spec para la primera
>   mejora. Bloque nuevo **T-13 a T-17** (RF-17), con **banco sintético amplio
>   de ≥300 CVs variados y split calibración/validación/test**, y cierre
>   renumerado **T-18 a T-20**; presupuesto global se mantiene en **≤ 2 €**
>   (estimado ~1,1–1,5 €). Los runs de dev del bloque C2 (T-13 y T-17) se
>   ejecutan con petición explícita de la persona y su coste se anota en
>   `docs/costs.md` (factura real `[NO VERIFICADO]`).
> - **Presupuesto operativo:** techo **≤ 2 €** para toda la spec (DBU de runs
>   de dev/prod; 0 € de tokens por defecto; 0 € de serving). **Máximo 0
>   ventanas de SQL warehouse**; warehouse `STOPPED` antes y después de
>   cualquier comprobación. 0 € de Vector Search, Model Serving o servicios de
>   pago.
>
> **Coste al abrir:** 0 € consumidos, 0 runs, 0 ventanas SQL; warehouse
> `STOPPED`.

## Contexto y objetivo

Talent Market Lens ya tiene: ingesta multi-fuente, pipeline medallón en
Databricks, extracción de skills determinista y gobernada con IA (spec 013),
capa semántica/Genie (spec 016), export público (`gold/web_export`, 4 Parquet +
`meta.json` consumidos por un sitio estático en GitHub Pages) y un job semanal
`elt` como Asset Bundle con clúster de job single-node (`Standard_D4ds_v4`,
DBR `17.3.x-scala2.13`, sin SQL warehouse). No existe todavía **ninguna pieza
de recomendación, embeddings, índice vectorial, MLflow ni model registry**.

El objetivo es cerrar el bucle hacia la persona: alguien sube o pega su CV en
la página pública (o lo pasa a una CLI local) y obtiene las **5 ofertas que
mejor encajan** con su perfil, con explicación trazable (skills coincidentes y
ausentes, evidencia, rango salarial con cobertura o abstención y enlace para
aplicar), **sin que su CV salga de su máquina**. Por detrás, el job semanal
**entrena una representación de las ofertas y del catálogo de skills**, evalúa
el retrieval contra un banco sintético, registra la versión en MLflow/UC, solo
publica si supera el gate, deja métricas en `ops.recommender_runs` y permite
volver a la versión anterior.

**Objetivo (resultado único):** un **recomendador de CVs con retrieval híbrido
(BM25 + embeddings de skills/roles) versionado, evaluado y registrado**, servido
como artefacto estático/local (0 € de serving, CV local-first) y publicado en el
dashboard, con gate de promoción, monitorización y rollback, demostrado con un
**banco de CV sintéticos en verde**, una **ejecución real en Databricks** y una
**página pública** que devuelve recomendaciones con evidencia sin enviar el CV
a la red.

## Fuera de alcance

- Aplicación web con backend, autenticación, base de datos de usuarios o API de
  pago.
- Persistir CVs, perfiles personales, historiales de recomendación o feedback
  de usuario en Delta, ADLS, repo, logs o navegador.
- Sustituir la capa semántica/Genie de la 016 (solo se consume `gold`/export).
- Indexar `description_clean` o publicar fragmentos de descripciones internas
  en el artefacto público.
- Fine-tuning de LLM, agentes con herramientas o chat conversacional multi-turno.
- Databricks Vector Search de pago, Model Serving 24/7, endpoints persistentes
  o servicios externos de embeddings/reranking no aprobados.
- Cambiar el modelo Gold/Power BI/Pipeline de scrapers o despertar el SQL
  warehouse; el job semanal solo añade tareas de recomendación y no modifica
  sus contratos existentes.
- Merge a `main`, tag, borrado de rama o deploy prod sin petición explícita de
  la persona (el deploy/run de prod requiere aprobación explícita, RF-16).
- Grabar el vídeo/demo final desde el orquestador: lo hace la persona si se
  incluye en el cierre.

## Historias de usuario

- Como persona candidata, quiero pegar o subir mi CV en la web pública y ver
  mis 5 mejores ofertas con skills coincidentes/ausentes y porqué, sin que mi
  CV salga de mi navegador.
- Como persona candidata, quiero usar una CLI local que dé el mismo resultado
  reproducible y que pueda apuntar a un artefacto/modelo concreto.
- Como mantenedor del proyecto, quiero que cada semana se entrene, evalúe y
  versione el modelo, y que una versión peor nunca sustituya a la publicada.
- Como revisor técnico, quiero ver en MLflow la comparación de candidatos,
  las métricas de retrieval y un linaje claro de datos, código y modelo.
- Como persona que aprende MLOps/RAG, quiero que cada tarea tenga un objetivo
  didáctico y una evidencia verificable que pueda defender en entrevista.

## Glosario (para leer la spec sin a ciegas)

- **RAG (Retrieval-Augmented Generation):** arquitectura que recupera contexto
  relevante de un corpus antes de responder o rankear. En esta spec la
  recuperación es el núcleo; la generación con LLM es opcional y anclada.
- **Corpus / perfil de oferta:** cada oferta de `gold` convertida en una unidad
  estructurada y versionada (sin `description_clean` en el artefacto público).
- **Embedding:** vector numérico que representa una skill, un rol o una oferta;
  cosas que aparecen juntas en los datos quedan cerca en el espacio.
- **BM25:** búsqueda léxica con pesos IDF; captura coincidencias exactas de
  skills/siglas.
- **Retrieval híbrido:** combina BM25 y similitud vectorial (fusión por rango,
  p. ej. RRF) y aplica filtros de metadatos y reranking configurable.
- **Evaluación de retrieval:** `recall@k`, `precision@k`, `MRR`/`nDCG`, con
  banco sintético etiquetado y holdout de skills; abstención cuando no hay señal.
- **MLflow Tracking:** registro de parámetros, métricas y artefactos de cada
  entrenamiento.
- **Model Registry / alias:** versión registrada del modelo (p. ej.
  `challenger`/`champion`) con linaje y promoción controlada.
- **Gate de promoción:** criterio automático que impide publicar una versión si
  no supera umbrales o empeora frente al champion.
- **Drift / monitorización:** señales de que datos o calidad del retrieval
  cambian con el tiempo (volumen de ofertas, skills nuevas, métricas, frescura).
- **Rollback:** volver a una versión anterior publicada sin reentrenar.
- **Abstención:** no dar un resultado/valor cuando no hay evidencia suficiente
  (p. ej. salario con `n` bajo).
- **Local-first:** el dato más sensible (el CV) se procesa en la máquina o
  navegador de la persona y no se transmite ni persiste.

## Requisitos funcionales (EARS)

Cada requisito declara un comando verificable previsto. Los nombres definitivos
de módulos, ficheros de test y subcomandos se fijan en T-02 y, si cambian, se
actualiza `convergence.md` manteniendo la prueba equivalente.

- **RF-1 — Privacidad del CV por defecto.** Cuando se invoque `cv-match` en
  modo local o se use la página pública, el sistema deberá leer el CV solo en
  memoria a partir de la ruta/fichero elegido por la persona, no escribirlo en
  el repo, Delta, logs, evidencia, almacenamiento del navegador ni enviarlo a
  la red; cualquier redacción de PII (correo, teléfono, URL, identificadores)
  ocurrirá antes de cualquier salida. *Verificable con:*
  `python -m pytest databricks_notebooks/tests/test_cv_recommender_cli.py -q -k "privacy or no_network or determinism"`
  y evidencia `evidence/t10-cli.md`.

- **RF-2 — Contrato de artefacto y datos versionado.** Cuando se genere o valide
  un artefacto del recomendador o un esquema de datos, el sistema deberá
  comprobar un contrato versionado (perfil de oferta, consulta, recomendación,
  informe de evaluación, `meta.json` del artefacto) que incluya
  `schema_version`, `model_version`, `data_date` y huella SHA-256, y deberá
  rechazar cualquier artefacto público que contenga `description_clean`, texto
  libre de oferta, PII o secretos. *Verificable con:*
  `python -m pytest databricks_notebooks/tests/test_cv_recommender_contract.py -q`
  y `python databricks_notebooks/cv_recommender/cli.py validate --config-dir databricks_notebooks/cv_recommender`.

- **RF-3 — Taxonomía y extracción determinista ES/EN con evidencia.** Cuando el
  CV esté en español o inglés, el sistema deberá normalizar alias/variantes
  contra un catálogo canónico de skills derivado de `gold`/`dim_skill_list` y
  devolver por cada skill detectada: nombre canónico, evidencia textual y
  posición, además de la tasa de skills desconocidas; deberá producir el mismo
  resultado byte a byte ante la misma entrada y no usar LLM. *Verificable con:*
  `python -m pytest databricks_notebooks/tests/test_cv_recommender_extraction.py -q -k "extraction or taxonomy or evidence or determinism"`
  y evidencia `evidence/t03-extraction.md`.

- **RF-4 — Perfiles de oferta, representación y features reproducibles.**
  Cuando se prepare el corpus de ofertas desde `gold`, el sistema deberá
  construir perfiles estructurados sin `description_clean`, calcular
  estadísticas BM25/IDF y embeddings entrenables de skills/roles (co-ocurrencia
  + SVD determinista) con una semilla y versión de configuración registradas,
  de forma reproducible en dos ejecuciones. *Verificable con:*
  `python -m pytest databricks_notebooks/tests/test_cv_recommender_features.py -q -k "profile or bm25 or embedding or reproducible"`
  y evidencia `evidence/t04-features.md`.

- **RF-5 — Retrieval híbrido y ranking trazable.** Cuando se consulte con un
  perfil de CV y filtros (país, modalidad, seniority si aplican), el sistema
  deberá recuperar y ordenar ofertas combinando señal léxica (BM25) y vectorial
  (embeddings), aplicar filtros de metadatos y un reranking con pesos
  versionados, devolviendo top-k con skills coincidentes, skills ausentes,
  evidencia de porqué y puntuación desglosada; no deberá usar cajas negras ni
  cambiar el resultado entre ejecuciones idénticas. *Verificable con:*
  `python -m pytest databricks_notebooks/tests/test_cv_recommender_retrieval.py -q -k "hybrid or filter or ranking or evidence"`.

- **RF-6 — Salarios con cobertura y abstención.** Cuando el segmento de una
  recomendación tenga suficientes ofertas con salario en EUR, el sistema deberá
  mostrar un rango salarial con `n` y cobertura; cuando `n` sea inferior al
  mínimo configurado o no haya datos salariales, deberá abstenerse
  explícitamente y no inventar cifras. *Verificable con:*
  `python -m pytest databricks_notebooks/tests/test_cv_recommender_retrieval.py -q -k "salary or abstain or coverage"`.

- **RF-7 — Evaluación offline, banco sintético y umbrales.** El repo deberá
  incluir un **banco sintético de CVs etiquetados** (sin PII, ES/EN, con
  etiquetas de rol/skills/país esperadas y casos sin señal) y una evaluación
  offline reproducible con `recall@k`, `precision@k`, `MRR`/`nDCG`, cobertura y
  abstención; los umbrales estarán en configuración versionada y el comando
  `eval` devolverá distinto de cero si no se cumplen. *Verificable con:*
  `python -m pytest databricks_notebooks/tests/test_cv_recommender_eval.py -q -k "metrics or threshold or synthetic or holdout"`
  y `python databricks_notebooks/cv_recommender/cli.py eval --bank databricks_notebooks/cv_recommender/fixtures/synthetic_cvs --artifact <ruta> --require-thresholds`
  (comando final fijado en T-02/T-05).

- **RF-8 — Entrenamiento versionado con MLflow y registro.** Cuando se ejecute
  la tarea de entrenamiento semanal, el sistema deberá registrar en MLflow
  parámetros, métricas y artefactos de la ejecución y registrar una versión del
  modelo en el registry de MLflow/Unity Catalog con alias `challenger`,
  incluyendo `data_date`, versión de taxonomía/config y commit; si el spike de
  T-01 demuestra que el entorno no permite registry, se aplicará una
  alternativa versionada equivalente con desviación aprobada documentada.
  *Verificable con:*
  `python -m pytest databricks_notebooks/tests/test_cv_recommender_mlflow.py -q -k "log or register or version or lineage"`
  y evidencia del run real en `evidence/t07-publish.md`.

- **RF-9 — Gate de promoción, publicación versionada y rollback.** Cuando una
  versión candidata supere los umbrales y no empeore las métricas del champion,
  el sistema deberá publicar el artefacto en una ruta versionada con
  `meta.json` (versión, `data_date`, commit, métricas, SHA-256) y actualizar el
  puntero `latest`; si no supera el gate o falla el entrenamiento, deberá
  mantener el champion y registrar el motivo sin romper el job. El rollback a
  una versión anterior deberá ser un comando/procedimiento probado offline.
  *Verificable con:*
  `python -m pytest databricks_notebooks/tests/test_cv_recommender_publish.py -q -k "gate or version or meta or rollback or fail_soft"`
  y evidencia `evidence/t07-publish.md`.

- **RF-10 — Tarea en el bundle sin SQL warehouse, idempotente y fail-soft.**
  Cuando se despliegue el bundle, el job semanal deberá incluir la tarea de
  entrenamiento/publicación del recomendador en el clúster de job (nunca SQL
  warehouse), tras las tareas de gold/export, con timeout acotado; una segunda
  ejecución con los mismos datos no deberá crear duplicados ni versiones
  innecesarias; un fallo de la tarea del recomendador no deberá impedir el
  cierre del job principal ni la publicación del export existente. *Verificable
  con:* `databricks bundle validate -t dev --profile vs_code`,
  `python -m pytest databricks_notebooks/tests/test_cv_recommender_publish.py -q -k "bundle_task or idempotent or fail_soft"`
  y `databricks warehouses list --profile vs_code -o json` con `STOPPED`.

- **RF-11 — Monitorización, frescura y señales de drift.** Cada ejecución de
  entrenamiento/publicación deberá escribir una fila en
  `ops.recommender_runs` (o tabla ops equivalente definida en T-02) con
  versión, `data_date`, métricas de evaluación, número de ofertas/skills,
  tasa de skills desconocidas, tamaño/hash del artefacto, estado del gate y
  señales simples de deriva (cambio de distribución de skills/volumen y
  frescura); el artefacto público (`recommender.json`, con `meta.json` en la
  copia versionada) deberá exponer versión y fecha de datos, y el sistema
  deberá marcar/avisar cuando empeore la calidad o la frescura.
  *Verificable con:*
  `python -m pytest databricks_notebooks/tests/test_cv_recommender_monitor.py -q -k "ops or drift or freshness or alert"`
  y evidencia `evidence/t08-monitor.md`.

- **RF-12 — CLI local determinista y sin red.** La CLI `cv-match` deberá leer el
  CV de una ruta local (texto/ya extraído y PDF probado en v1 para preparar el
  entorno; si requiere una dependencia Python adicional, se justifica y aprueba
  según la constitución), aplicar redacción, recuperar y puntuar ofertas con un
  artefacto dado, y emitir un informe legible y estable (JSON/texto byte a
  byte) con top-5, puntuación, skills coincidentes/ausentes, evidencia, rango
  salarial o abstención y enlace de aplicación; en modo determinista no hará
  peticiones de red y sus tests serán offline.
  *Verificable con:*
  `python -m pytest databricks_notebooks/tests/test_cv_recommender_cli.py -q -k "cli or report or determinism or no_network or privacy"`
  y ejecución local real con CV sintético registrada en `evidence/t10-cli.md`.

- **RF-13 — Página pública local-first y paridad con el core.** El dashboard
  público deberá ofrecer una vista de recomendación que procese el CV (texto o
  PDF vía `pdf.js` vendorizado) solo en el navegador, use el artefacto publicado
  y los datos del export existentes, muestre la versión/fecha del modelo y las
  recomendaciones con evidencia, no haga peticiones de red con el contenido del
  CV ni use analítica de terceros, y mantenga paridad con el core Python sobre
  fixtures dorados; el workflow de Pages deberá descargar/validar el artefacto
  y fallar sin desplegar si falta o está caducado. *Verificable con:*
  `python -m pytest databricks_notebooks/tests/test_cv_recommender_site.py -q -k "golden or parity or workflow or privacy"`,
  test JS con Node si el entorno CI lo permite, y evidencia `evidence/t11-site.md`.

- **RF-14 — Explicación LLM opcional y gobernada.** La capa opcional está
  aprobada (T-12); cuando se active explícitamente el modo LLM en CLI con un CV
  ya redactado, el sistema deberá usar un prompt/schema versionados, citar
  únicamente ofertas recuperadas y campos concretos, abstenerse si no hay
  evidencia, registrar coste estimado y respetar un cap configurable de
  **≤ 0,05 €/llamada** y **≤ 1 €/mes compartido con la spec 013**; por defecto
  estará desactivado, será solo CLI y los tests no usarán red (dobles locales). *Verificable con:*
  `python -m pytest databricks_notebooks/tests/test_cv_recommender_llm.py -q -k "llm or redaction or citation or groundedness or cap or opt_in"`
  y evidencia `evidence/t12-llm.md`.

- **RF-15 — Calidad continua, documentación y compatibilidad.** Cada cambio
  funcional deberá añadir/actualizar tests offline del componente; la suite
  `python -m pytest databricks_notebooks/tests -q` (y el test JS/CI que aplique)
  deberá pasar sin red ni SQL warehouse; se documentará arquitectura,
  decisiones, operación, coste y contrato del artefacto en el repo, y
  `AGENTS.md` solo se modificará con aprobación previa de la persona. *Verificable
  con:* `python -m pytest databricks_notebooks/tests -q`,
  `python -m pytest databricks_notebooks/tests/test_cv_recommender_docs.py -q -k "docs or costs or agen"`,
  `databricks bundle validate -t dev --profile vs_code` y evidencia
  `evidence/t18-docs-ci.md`.

- **RF-16 — Presupuesto, producción y convergencia.** El coste operativo total
  de la spec no deberá superar **2 €**; el warehouse deberá permanecer
  `STOPPED` (0 ventanas SQL); no se usará Vector Search ni Model Serving de
  pago; el deploy/run de prod solo se hará con **aprobación explícita** de la
  persona y se registrará en `docs/costs.md`; al cierre la matriz
  `RF → comando → evidencia → estado` de `convergence.md` deberá salir en
  verde (o con desviación aprobada) y la comprobación real en dev/prod deberá
  estar registrada sin PII. *Verificable con:*
  `databricks warehouses list --profile vs_code -o json`,
  `python -m pytest databricks_notebooks/tests/test_cv_recommender_docs.py -q -k "costs or convergence"`,
  `python databricks_notebooks/cv_recommender/cli.py convergence --check specs/017-CV-Recommender/convergence.md --require-green`
  y revisión de `docs/costs.md` y `evidence/t20-close.md`.

- **RF-17 — Calidad realista y calibración antes del primer lanzamiento.** Cuando
  se evalúe el recomendador, el sistema deberá hacerlo con un **banco sintético
  amplio** (al menos **300 CVs**, objetivo ~400; determinista, sin PII y derivado
  de la distribución real de las ~40 000 ofertas de `gold`: roles, países,
  seniority, skills y cobertura salarial), con idiomas ES/EN/bilingües, **estilos
  de redacción variados** (prosa, viñetas, ATS compacto, longitudes, ruido y
  erratas, abreviaturas, negaciones, cambios de carrera/multirrol), años y
  preferencias, casos OOD y sin señal, y **split estratificado
  calibración/validación/test sin solapamiento** (el test se reserva para la
  medición final y no se usa para ajustar); alineado con el corpus real (muestra
  real pseudonimizada de perfiles estructurados) y sin fuga entre entrenamiento
  y evaluación (separación o exclusión de la oferta origen en el holdout), por
  el camino real de retrieval+ranking, con diagnóstico por consulta y **métricas
  por segmento** (idioma, rol, seniority, estilo) e incertidumbre determinista.
  Deberá mejorar retrieval/ranking/embeddings con configuraciones versionadas
  validadas en calibración/validación (el job/gate usa solo calibración/validación;
  el split `test` se evalúa una sola vez en T-17 con el artefacto promovido, sin
  sobreajuste) y mantener la paridad exacta del core con la página pública y sus
  fixtures dorados; y no deberá promover ni publicar una versión cuyo gate no se
  cumpla con umbrales calibrados, versionados y justificados frente a la línea
  base de dev, sin rebajarlos cosméticamente. *Verificable con:*
  `python -m pytest databricks_notebooks/tests/test_cv_recommender_eval.py -q -k "real or diagnostics or split or leakage or bank"`,
  `python -m pytest databricks_notebooks/tests/test_cv_recommender_retrieval.py -q -k "hybrid or filter or ranking or evidence"`,
  `python -m pytest databricks_notebooks/tests/test_cv_recommender_site.py -q -k "golden or parity or workflow or privacy or pdf"`,
  `databricks warehouses list --profile vs_code -o json` (STOPPED) y evidencias
  `evidence/t13-quality-eval.md`, `evidence/t14-corpus-bank.md`,
  `evidence/t15-ranking-improvement.md`, `evidence/t16-parity.md` y
  `evidence/t17-gate-dev.md` (gate `promoted` en dev con umbrales v2 y fila ops).

## Criterios de aceptación

1. El core puro (contrato, taxonomía, extracción, features, retrieval, salarios,
   evaluación) está implementado sin dependencias no aprobadas (`numpy` aprobado
   para entrenamiento/features, con camino puro en stdlib de respaldo) y con
   tests offline en verde; existe banco sintético y umbrales versionados.
2. El job/bundle incluye la tarea del recomendador en clúster de job, sin SQL
   warehouse, idempotente y fail-soft; el run real registra MLflow + versión
   `challenger`, publica artefacto versionado + `meta.json` solo si pasa el
   gate, escribe `ops.recommender_runs` y permite rollback probado.
3. La CLI local `cv-match` devuelve top-5 con evidencia, salarios con cobertura
   o abstención, es determinista y no persiste ni filtra el CV ni llama a la red
   en modo determinista; acepta texto/ya extraído y prueba PDF en v1 (con la
   vía/dependencia aprobada).
4. La página pública recomendador procesa texto/PDF en el navegador con
   `pdf.js` vendorizado, no envía el CV a la red, muestra versión/fecha y tiene
   paridad con el core; el workflow de Pages descarga/valida el artefacto.
5. La capa LLM opcional (aprobada e incluida en T-12) está desactivada por
   defecto, solo CLI, gobernada con contrato/prompt versionado, redacción, citas
   obligatorias a ofertas recuperadas, abstención, cap ≤ 0,05 €/llamada y
   ≤ 1 €/mes compartido con la 013, y tests offline; factura real
   `[NO VERIFICADO]`.
6. El modelo del primer lanzamiento se evalúa con datos reales de forma
   realista (sin fuga, diagnóstico y banco amplio de ≥300 CVs variados y
   estratificados con split calibración/validación/test, sin sobreajuste),
   mejora con configs versionadas validadas en calibración/validación,
   mantiene paridad exacta con la página pública y supera el gate en dev con
   umbrales v2 calibrados y justificados (RF-17).
7. Coste total ≤ 2 €, warehouse `STOPPED` fuera de comprobaciones, 0 servicios
   de pago, coste real/estimado documentado en `docs/costs.md`, convergencia
   `--require-green` en verde y evidencia sin PII/secretos.

## `[NO VERIFICADO]` al abrir

- Disponibilidad y versión de `mlflow`/registry y `numpy` en el clúster de job
  DBR `17.3.x-scala2.13` y en el workspace (docs del runtime y spike real en
  T-06/T-07; `numpy` está aprobado para entrenamiento/features y, si no está
  disponible en el runtime, se usa el camino puro en stdlib).
- Volumen, distribución y cobertura reales de skills y salarios en `gold` para
  fijar presupuesto de tamaño del artefacto y de tiempo de entrenamiento
  (línea base documental en T-01 con export/paridad existentes; mediciones
  exactas offline en T-04/T-05 sin SQL warehouse y en T-07).
- Métricas alcanzables con el corpus real de `dev` y umbrales definitivos (la
  línea base inicial se mide en T-05 sobre el banco sintético; los runs reales
  #1/#2 de T-07/T-08 quedaron por debajo en 4/8 métricas, por lo que la
  evaluación realista, la mejora del modelo y la calibración de umbrales se
  abordan en el bloque T-13–T-17 / RF-17; no se inventan cifras).
- Comportamiento/permisos de escritura de `ops.recommender_runs` desde el
  clúster del job y del registry con exclusión de carreras del job semanal.
- Compatibilidad de `pdf.js` (versión, licencia y tamaño) con la CSP/import map
  del sitio y rendimiento del navegador con el artefacto real (T-11).
- Cambio exacto de contrato del workflow `dashboard.yml` (`EXPORT_FILES`,
  validación de `meta.json`) y de `Prepare_Web_Export` si hace falta publicar
  el artefacto en `export_prefix` (T-11).
- Si `export_prefix`/`gold` de dev y prod tienen los mismos campos de skills y
  salarios que los exports de referencia; presupuesto de tokens de la capa LLM
  opcional aprobado con cap ≤ 0,05 €/llamada y ≤ 1 €/mes compartido con la 013
  (factura real `[NO VERIFICADO]`, T-12).
- Coste real del run de la tarea añadida al job semanal y de los runs de
  comprobación (estimaciones basadas en `docs/costs.md`; factura real
  `[NO VERIFICADO]`).
