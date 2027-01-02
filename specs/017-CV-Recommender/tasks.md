# Tareas: recomendador de CVs con RAG y MLOps

> Abierta el **2026-12-26**. Rama `spec/017-cv-recommender` (desde `main`,
> `ad70ca9`, con la 016 fusionada), worktree `talent-market-lens-017`.
>
> **Presupuesto operativo:** techo **≤ 2 €** (DBU de runs de dev/prod; **0
> ventanas de SQL warehouse**; 0 € de Vector Search, Model Serving o servicios
> de pago); **0 € de tokens** por defecto (LLM opcional incluido en T-12,
> desactivado por defecto y solo CLI, con cap ≤ 0,05 €/llamada y ≤ 1 €/mes
> compartido con la 013). Cualquier gasto adicional exige aprobación previa y
> actualizar `spec.md`, `plan.md` y `tasks.md`.
>
> **Consumido al arrancar:** 0 €, 0 runs, 0 ventanas SQL; warehouse `STOPPED`.
>
> **Decisiones confirmadas en T-01 (2026-12-26; detalle en
> `evidence/t01-gobierno.md`):** v1 página pública + CLI local; capa LLM
> opcional incluida en T-12, desactivada por defecto, solo CLI, con redacción
> previa de PII, citas obligatorias, abstención y cap ≤ 0,05 €/llamada y
> ≤ 1 €/mes compartido con la 013; embeddings con SVD/co-ocurrencia en Python
> puro y `numpy` aprobado (camino puro de respaldo); PDF: prueba por CLI en v1
> para preparar el entorno y objetivo final en navegador con `pdf.js`
> vendorizado; umbrales definitivos en T-05 tras medir la línea base;
> vídeo/demo en T-18/T-20. Presupuesto confirmado: ≤ 2 € y 0 ventanas SQL
> warehouse.
>
> **Ampliación de alcance confirmada por la persona el 2026-12-31 (cierre de
> T-12):** el primer lanzamiento debe salir con buenos resultados, así que la
> mejora y calibración del modelo se hace **dentro de la 017** y no en otra
> spec. Bloque nuevo **C2 (T-13 a T-17, RF-17):** evaluación realista sin fuga
> y auditoría del corpus real, corpus/taxonomía/banco v2, calibración
> versionada de retrieval/ranking/embeddings, paridad exacta JS y gate en verde
> en dev con umbrales v2 justificados (sin rebajarlos cosméticamente). El
> cierre se renumera **T-18 (docs/CI, antes T-13), T-19 (prod, antes T-14) y
> T-20 (convergencia, antes T-15)**; las menciones históricas en evidencias
> anteriores a esta fecha a T-13/T-14/T-15 se refieren a T-18/T-19/T-20 (y sus
> evidencias previstas pasan a `t18-docs-ci.md`/`t19-prod.md`/`t20-close.md`).
> Presupuesto global sin cambio: techo **≤ 2 €** (estimado ~1,1–1,5 €); los
> runs de dev del bloque C2 se ejecutan con petición explícita de la persona y
> se anotan en `docs/costs.md`.
>
> **Consumido al cierre de T-12 (2026-12-31):** ~0,443 € estimados (T-07/T-08;
> factura real `[NO VERIFICADO]`), 0 ventanas SQL, 0 € en T-09–T-12; quedan
> ~1,557 € del techo para T-13–T-20.

## Convención de commits y evidencia

- Un commit atómico por tarea al pasar su comprobación (p. ej.
  `docs(cv): T-01 gobierno y línea base`, `feat(cv): T-03 extracción de skills`,
  `test(cv): T-05 banco sintético y evaluación`).
- Tests nuevos en `databricks_notebooks/tests/test_cv_recommender_*.py`;
  comando de suite del componente:
  `python -m pytest databricks_notebooks/tests -q` (sin red ni SQL warehouse).
  No se crea otro paquete `tests` que colisione con los scrapers.
- Evidencia: una fila por comprobación en `evidence.md` (fecha, tarea, comando,
  resultado, identificador y coste), sin tokens, SAS, API keys, correos, IDs de
  cuenta, PII de CV ni `description_clean`; ficheros saneados en `evidence/`.
  `evidence.md` y `evidence/` se crean en T-01 (no existen al abrir).
- **Verificación por tarea:** `verifier` independiente en contexto fresco
  revisa el diff contra `spec.md`/`plan.md`/`tasks.md`, ejecuta tests locales
  sin red y materializa `verifier-T-XX.md`. El orquestador actualiza
  `convergence.md` tras el informe y solo commitea sin `BLOQUEANTE` abierto.
- **Puntos de parada:** tras **T-04**, **T-08**, **T-12**, **T-17** y **T-20**,
  para que la persona revise `git log -p` del grupo. No continuar sin petición
  explícita.
- **Push** de la rama según `AGENTS.md` (sin consentimiento previo salvo duda
  que resolver con la persona); **merge a `main`, tag y borrado de rama** solo
  con petición explícita de la persona.
- **Prod:** deploy/run de prod y cambios de permisos solo con **aprobación
  explícita** (T-19). En dev: `bundle validate/deploy/run -t dev --profile
  vs_code`; antes/después `databricks warehouses list --profile vs_code -o json`
  debe mostrar `STOPPED`.
- **Coste:** anotar cada run/gasto en `docs/costs.md` con motivo, identificador
  y coste estimado; factura real `[NO VERIFICADO]` hasta que se compruebe.

## Mapa tarea → test/métrica

| Tarea | RF | Qué demuestra (test o métrica) | Comando principal previsto |
|---|---|---|---|
| T-01 | RF-1,2,8,10,16 | Decisiones, línea base, spikes documentados y `[NO VERIFICADO]` resueltos o acotados | `evidence/t01-gobierno.md` |
| T-02 | RF-1,2,15 | Contrato/esquemas, validador de artefacto sin PII/`description_clean`, CLI `validate`/`convergence` | `pytest .../test_cv_recommender_contract.py` |
| T-03 | RF-3 | Taxonomía + extracción ES/EN con evidencia, cobertura y determinismo | `pytest .../test_cv_recommender_extraction.py` |
| T-04 | RF-4 | Perfiles de oferta sin texto interno, BM25/IDF y embeddings reproducibles | `pytest .../test_cv_recommender_features.py` |
| T-05 | RF-7 | Banco sintético, holdout, métricas y umbrales versionados | `pytest .../test_cv_recommender_eval.py` + CLI `eval` |
| T-06 | RF-8 | Adaptador MLflow/registry con dobles offline, run/versión/linaje | `pytest .../test_cv_recommender_mlflow.py` |
| T-07 | RF-2,8,9,10,16 | Gate, publicación versionada + `meta.json`, tarea bundle, fail-soft; run dev #1 | `pytest .../test_cv_recommender_publish.py` + `bundle run -t dev` |
| T-08 | RF-9,10,11,16 | `ops.recommender_runs`, drift/frescura, rollback; run dev #2 | `pytest .../test_cv_recommender_monitor.py` + `bundle run -t dev` |
| T-09 | RF-5,6,12 | Retrieval híbrido, filtros, ranking, salario con cobertura/abstención | `pytest .../test_cv_recommender_retrieval.py` |
| T-10 | RF-1,7,12,15 | CLI `cv-match`, informe, privacidad, determinismo, sin red, eval | `pytest .../test_cv_recommender_cli.py` |
| T-11 | RF-2,13 | Página cliente texto/PDF, paridad con core, workflow descarga/valida artefacto | `pytest .../test_cv_recommender_site.py` + test JS |
| T-12 | RF-14,16 | LLM opcional gobernado: redacción, citas, groundedness, cap, opt-in | `pytest .../test_cv_recommender_llm.py` |
| T-13 | RF-7,17 | Auditoría del corpus real, evaluación realista sin fuga, diagnóstico por consulta, registro de RF-17 | `pytest .../test_cv_recommender_eval.py` + `convergence --check` + 1 run dev de auditoría |
| T-14 | RF-3,4,7,17 | Escáner `job_id`, política de corpus ≤2 MiB, taxonomía/alias y banco v2 amplio (≥300 CVs variados, estilos ES/EN/bilingües, split calibración/validación/test) | `pytest .../test_cv_recommender_features.py` + `extraction` + `contract` + `eval` |
| T-15 | RF-5,6,17 | Mejora de retrieval/ranking/embeddings con configs v2 y split calibración/validación/test | `pytest .../test_cv_recommender_retrieval.py` + calibración reproducible |
| T-16 | RF-2,13,17 | Paridad exacta JS/configs v2, fixtures dorados y artefactos regenerados | `pytest .../test_cv_recommender_site.py` + `node --test` |
| T-17 | RF-7,9,11,17 | Umbrales v2 justificados, medición final con test reservado (métricas por segmento), gate `promoted` y publicación/monitorización en dev | `pytest .../test_cv_recommender_publish.py`/`monitor.py` + `bundle run -t dev` |
| T-18 | RF-15,16 | CI/docs/runbook/costs/AGENTS propuesto; tests de docs y CI | `pytest .../test_cv_recommender_docs.py` + workflows |
| T-19 | RF-9,10,11,13,16 | Promoción/validación prod con aprobación y comprobación real | `bundle deploy/run -t prod` + evidencia |
| T-20 | RF-15,16 | Convergencia `--require-green`, cierre y revisión final | CLI `convergence --check --require-green` |
| T-21 | RF-3,7,17 | Análisis de tokens desconocidos y taxonomía/alias v3 (solo cal+val): reducción de `unknown_skill_rate` sin degradar ranking, con `n` e IC bootstrap y tests offline | `pytest .../test_cv_recommender_extraction.py` + `features.py` + `eval.py` + calibración offline |
| T-22 | RF-2,7,9,11,17 | Catálogo de skills en gold alineado con taxonomía v3, holdout nuevo reservado medido una vez y decisión de umbrales v3 (run dev/publicación solo con aprobación) | `pytest .../test_cv_recommender_corpus.py` + `eval.py` + `publish.py` + `bundle validate -t dev` |

## Bloque A — Fundaciones: decidir, modelar y preparar datos (T-01 a T-04)

- [x] **T-01 — Gobierno del dato, contrato inicial, línea base y spikes (coste 0 €)**
  - **Objetivo:** cerrar las decisiones abiertas con la persona, crear
    `evidence.md` y `evidence/`, documentar el modelo de amenaza/privacidad y
    la línea base de datos/entorno antes de escribir lógica de modelo.
  - **Qué se hace y qué aprendes:**
    - **Privacidad antes de código:** escribir el flujo del CV (entrada local
      → memoria → extracción → informe), qué se redacta, qué se prohíbe
      persistir/loguear y qué claves puede contener el artefacto público
      (allowlist/denylist: nunca `description_clean`, texto libre de oferta, PII,
      tokens). *Aprendes por qué un contrato de datos/artefacto evita fugas que
      luego no se ven en los tests.*
    - **Línea base sin coste:** leer los contratos/exports existentes
      (`gold/pbi_export`/`gold/web_export` y `specs/016/evidence`/paridad, solo
      referencia y sin copiar datos sensibles) para anotar volumen orientativo
      de ofertas, skills y cobertura salarial; confirmar variables `dev`/`prod`
      del bundle. No despertar SQL warehouse.
    - **Spikes documentales/CLI:** confirmar versión de DBR y si `mlflow`/
      `numpy` vienen en el runtime (marcar `[NO VERIFICADO]` hasta el primer run
      real de T-07/T-08 si no se puede probar offline), API/alias del registry
      UC, forma de añadir una tarea al job `elt` sin pasar de 1.800 s, contrato
      de `dashboard.yml`/`EXPORT_FILES`, licencia/tamaño de `pdf.js`, permisos
      de escritura de una tabla `ops.*` desde el clúster del job.
    - **Decisiones:** las 6 decisiones de `plan.md` §7 (página + CLI, LLM
      opcional incluida, embeddings con `numpy` aprobado + Python puro, PDF CLI
      en v1 y navegador con `pdf.js`, umbrales en T-05, vídeo/demo en
      T-18/T-20) y el presupuesto ≤ 2 € / 0 ventanas SQL quedan confirmadas con
      la persona y alineadas en `spec.md`/`plan.md`/`tasks.md`.
    - **Línea base de evaluación:** porcentaje de ofertas con skills/salario,
      idiomas de CV soportados (ES/EN), tamaño estimado del vocabulario de
      skills y presupuesto de tamaño del artefacto (1–2 MB orientativo). Si el
      porcentaje exacto de ofertas con ≥1 skill catalogada no puede deducirse
      de los agregados documentados sin export local, queda `[NO VERIFICADO]`
      con procedimiento y se mide offline en T-04/T-05.
  - **Comprobación:** revisión de la persona sobre decisiones; `evidence.md` y
    `evidence/t01-gobierno.md` con línea base y `[NO VERIFICADO]` actualizado;
    sin runs ni SQL.
  - **Evidencia:** `evidence/t01-gobierno.md` (sin PII/secretos).
  - **Coste: 0 €.** **Estimación:** 2–3 h. **Diff:** documental.

- [x] **T-02 — Contrato puro, validadores de artefacto y CLI base (+ tests)**
  - **Objetivo:** crear el paquete `databricks_notebooks/cv_recommender/` con
    esquemas y validadores puros y la CLI mínima (`validate`, `convergence
    --check`), con tests offline.
  - **Qué se hace y qué aprendes:**
    - Esquemas en Python stdlib (JSON/dataclasses) para `OfferProfile`,
      `CvQuery`, `Recommendation`, `EvalReport`, `ModelArtifactMeta` y
      `meta.json`; campos obligatorios, tipos, tolerancias de nulidad y
      `schema_version`.
    - Validador del artefacto público: exige claves obligatorias, versión,
      `data_date`, hash; rechaza claves prohibidas y cadenas con apariencia de
      secreto/PII/`description_clean`; comprueba presupuesto de tamaño.
    - `cli.py` base con `validate --config-dir` y
      `convergence --check [--require-green]`; checker de la matriz
      `convergence.md` (puede reutilizar el patrón de la 016; sin dependencias
      nuevas).
    - Fixtures mínimos válidos/inválidos en
      `databricks_notebooks/cv_recommender/fixtures/` y tests
      `test_cv_recommender_contract.py`.
    - *Aprendes cómo se validan contratos de datos y por qué el validador de
      artefacto es la primera línea de defensa de privacidad y de MLflow.*
  - **Comprobación:**
    `python -m pytest databricks_notebooks/tests/test_cv_recommender_contract.py -q`
    y
    `python databricks_notebooks/cv_recommender/cli.py validate --config-dir databricks_notebooks/cv_recommender`
    (rc=0); prueba de `--require-green` con fixture no verde.
  - **Evidencia:** `evidence/t02-contract.md`. **Coste: 0 €.** **Estimación:**
    3–4 h; diff ~250–350 líneas.

- [x] **T-03 — Taxonomía de skills y extracción determinista ES/EN con evidencia**
  - **Objetivo:** normalizar el catálogo de skills y extraer skills de un CV
    con evidencia textual, en ES/EN, sin LLM.
  - **Qué se hace y qué aprendes:**
    - Construir la taxonomía canónica a partir de `dim_skill_list`/gold y un
      fichero de aliases versionado (variantes ES/EN, siglas, plurales, acentos,
      espacios/case); documentar cobertura y conflictos.
    - Implementar extracción por patrones/límites de palabra y frases
      multipalabra, con spans/evidencia; devolver skills canónicas, evidencia y
      `unknown_rate` de tokens candidatos; determinista y sin red.
    - Fixtures de CV sintéticos ES/EN (sin PII) y tests
      `test_cv_recommender_extraction.py`: alias, acentos, idioma, falsos
      positivos, evidencia, cobertura, determinismo.
    - *Aprendes por qué la calidad de la taxonomía y de la extracción condiciona
      todo el retrieval posterior y cómo evaluar la cobertura sin datos reales.*
  - **Comprobación:**
    `python -m pytest databricks_notebooks/tests/test_cv_recommender_extraction.py -q -k "extraction or taxonomy or evidence or determinism"`.
  - **Evidencia:** `evidence/t03-extraction.md`. **Coste: 0 €.** **Estimación:**
    3–4 h.

- [x] **T-04 — Perfiles de oferta, features BM25/IDF y embeddings reproducibles**
  - **Objetivo:** transformar un fixture/registro de ofertas de gold en
    perfiles y representaciones entrenables, sin `description_clean`.
  - **Qué se hace y qué aprendes:**
    - `features.py`/`embedding.py`: construir `OfferProfile` desde campos de
      gold (skills canónicas, rol, seniority, país, modalidad, salario EUR,
      fecha), tokenizar para BM25/IDF, calcular estadísticas IDF y matriz de
      co-ocurrencia skill/rol; reducir con SVD determinista (semilla y
      componentes fijados; camino puro con `math/random` de respaldo y `numpy`
      aprobado en T-01, con la misma reproducibilidad). El corpus público v1
      usa solo `fact_offer_skills` determinista + `dim_skill_list` y el
      vocabulario BM25 público excluye `title`/`company_name`/texto libre
      (skills canónicas + categóricos).
    - Config versionada de features/dimensión de embeddings; validaciones de
      cobertura y que ningún artefacto/feature contenga texto interno; medir
      offline (export descargado o Spark en job, nunca SQL warehouse) el
      porcentaje de ofertas con ≥1 skill catalogada y cobertura salarial por
      segmento si no se pudo cerrar en T-01.
    - Tests `test_cv_recommender_features.py`: forma del perfil, sin
      `description_clean`, BM25 reproducible, embeddings idénticos en dos
      ejecuciones, tamaño acotado.
    - *Aprendes a convertir un corpus estructurado en documentos indexables y
      la diferencia práctica entre señal léxica (BM25) y vectorial (SVD).*
  - **Comprobación:**
    `python -m pytest databricks_notebooks/tests/test_cv_recommender_features.py -q -k "profile or bm25 or embedding or reproducible"`.
  - **Evidencia:** `evidence/t04-features.md`. **Coste: 0 €.** **Estimación:**
    3–4 h. **Punto de parada: revisar `git log -p` del grupo T-01..T-04.**

## Bloque B — MLOps: banco, entrenamiento, gate, publicación y monitorización (T-05 a T-08)

- [x] **T-05 — Banco sintético, evaluación offline y umbrales**
  - **Objetivo:** tener una métrica reproducible de calidad de retrieval y
    fijar umbrales con la línea base.
  - **Qué se hace y qué aprendes:**
    - Generar/versionar **CVs sintéticos etiquetados** (ES/EN, roles/skills/país
      esperados, casos sin señal/OOD) y un generador de **holdout de skills**
      sobre ofertas fixture; sin PII.
    - Implementar `evaluate.py`: `recall@k`, `precision@k`, `MRR`/`nDCG@k`,
      cobertura de skills, abstención correcta y reporte JSON; comando CLI
      `eval` con salida distinta de cero si no se cumplen umbrales.
    - `config/thresholds_v1.json` con propuesta de umbrales basada en la línea
      base (documentar que no se usan para tunear el test); tests
      `test_cv_recommender_eval.py`.
    - *Aprendes a evaluar retrieval sin etiquetas humanas: qué mide cada
      métrica, por qué `precision@k` y `recall@k` responden preguntas distintas
      y por qué el análisis de errores y la abstención son parte del sistema.*
  - **Comprobación:**
    `python -m pytest databricks_notebooks/tests/test_cv_recommender_eval.py -q -k "metrics or threshold or synthetic or holdout"`
    y `python databricks_notebooks/cv_recommender/cli.py eval --bank databricks_notebooks/cv_recommender/fixtures/synthetic_cvs --artifact <fixture> --require-thresholds`
    (comando final fijado en T-02/T-05).
  - **Evidencia:** `evidence/t05-eval.md`. **Coste: 0 €.** **Estimación:** 3–4 h.

- [x] **T-06 — Entrenamiento reproducible + MLflow tracking/registry (tests offline)**
  - **Objetivo:** implementar el pipeline de entrenamiento y el adaptador de
    MLflow con trazabilidad completa, probado sin red con dobles.
  - **Qué se hace y qué aprendes:**
    - Orquestar en código puro: perfiles → features/embeddings → evaluación →
      artefacto candidato; registrar `params` (versión taxonomía, ranking,
      semilla, `data_date`, commit), `metrics` (métricas de T-05), `artifacts`
      (artefacto candidato, `eval_report.json`).
    - Adaptador MLflow/registry con interfaz inyectable (cliente real en
      Databricks; doble local en tests) para: crear run, loguear, versionar y
      aliasar `challenger`; documentar cómo se registra la versión y qué pasa si
      el registry de UC no estuviera disponible (alternativa versionada y
      desviación aprobada).
    - Tests `test_cv_recommender_mlflow.py`: run/parámetros/métricas/artefacto
      llamadas correctas, versionado/alias, linaje, ausencia de secretos.
    - *Aprendes la diferencia entre "guardar un pickle" y un modelo trazable:
      run de MLflow, versión de datos/config/código y registro reproducible.*
  - **Comprobación:**
    `python -m pytest databricks_notebooks/tests/test_cv_recommender_mlflow.py -q -k "log or register or version or lineage"`.
  - **Evidencia:** `evidence/t06-mlflow-offline.md`. **Coste: 0 €.**
    **Estimación:** 3–4 h.

- [x] **T-07 — Tarea del bundle, gate de promoción, publicación versionada y dev run #1**
  - **Objetivo:** integrar el entrenamiento en el job semanal y publicar solo
    si el candidato supera el gate; probar con un run real de dev.
  - **Qué se hace y qué aprendes:**
    - `publish.py`: comparar métricas candidato vs champion (si existe),
      aplicar umbrales y tolerancia; escribir artefacto versionado
      (`gold/recommender_model/<version>/` o ruta aprobada en T-01) +
      `meta.json` con versión/`data_date`/commit/métricas/hash; publicar copia
      compacta en `${var.export_prefix}/recommender.json`; si falla el gate o el
      entrenamiento, conservar champion y registrar motivo (fail-soft).
    - Notebook wrapper `cv_recommender_build.ipynb` (lee gold/export con Spark,
      llama al paquete puro, llama a publicación/monitorización) y recurso
      `resources/elt.job.yml` con la tarea `Build_CV_Recommender` dependiente de
      `Build_for_Web-Dashboard`/`Gold_Complete_Catalog`, en el mismo job
      cluster, timeout acotado, sin SQL warehouse; medir impacto en la duración.
    - `bundle validate -t dev` y **run real de dev #1**: entrenar, registrar en
      MLflow, publicar artefacto (si pasa gate), anotar coste en
      `docs/costs.md`; `warehouses list` `STOPPED` antes/después. Si el run
      revela que `numpy` no está disponible, aplicar el camino puro en stdlib
      documentado en T-01; si `mlflow`/registry no está, aplicar la alternativa
      versionada aprobada en T-01 y registrar desviación.
    - Tests `test_cv_recommender_publish.py`: gate a favor/en contra, fail-soft,
      idempotencia (misma entrada no crea versión nueva), `meta.json` con
      hash/frescura, tarea en bundle, sin dependencias de red.
    - *Aprendes el patrón de promoción y publicación: un modelo no llega a
      producción por "entrenar", sino por pasar un gate reproducible y dejar
      una versión/artefacto auditable.*
  - **Comprobación:**
    `python -m pytest databricks_notebooks/tests/test_cv_recommender_publish.py -q -k "gate or version or meta or rollback or fail_soft or bundle_task or idempotent"`,
    `databricks bundle validate -t dev --profile vs_code`,
    `databricks bundle run <job> -t dev --profile vs_code` (o run controlado
    equivalente) y evidencia en `evidence/t07-publish.md`.
  - **Evidencia:** `evidence/t07-publish.md`. **Coste:** 1 run de dev (techo
    parcial **0,35 €**; estimado ~0,25–0,30 €; medir y anotar).
  - **Estimación:** 4–5 h.

- [x] **T-08 — Monitorización, deriva, rollback y dev run #2**
  - **Objetivo:** hacer observable el sistema y poder volver atrás; cerrar el
    bucle MLOps con evidencia real.
  - **Qué se hace y qué aprendes:**
    - `monitor.py`: escribir fila en `ops.recommender_runs` (nombre/ruta
      definitivos en T-02) con versión, `data_date`, estado del gate, métricas,
      conteos, tasa de skills desconocidas, tamaño/hash, coste estimado y señal
      de deriva simple (variación de volumen/distribución de skills frente al
      run anterior); diseño idempotente por `run_id`/versión.
    - Rollback: función/CLI que republica una versión anterior desde la copia
      versionada (y opcionalmente aliasa champion) con test offline que simula
      una versión `v2` peor y vuelve a `v1`.
    - Documentar alertas/avisos (frescura, caída de métricas, fallo de gate) y
      qué mirar en caso de incidencia.
    - **run real de dev #2** (o reutilizar/realizar el run integrado tras
      añadir monitorización) para dejar fila en `ops.recommender_runs` y
      evidencia; `warehouses list` `STOPPED` antes/después; coste anotado.
    - Tests `test_cv_recommender_monitor.py` y ampliación de
      `test_cv_recommender_publish.py` para rollback.
    - *Aprendes qué es drift en un recomendador (cambios de datos/cobertura
      más allá de la métrica offline), cómo se registra sin instrumentación
      pesada y por qué el rollback se prueba antes de necesitarlo.*
  - **Comprobación:**
    `python -m pytest databricks_notebooks/tests/test_cv_recommender_monitor.py -q -k "ops or drift or freshness or alert"`
    y `python -m pytest databricks_notebooks/tests/test_cv_recommender_publish.py -q -k rollback`,
    evidencia del run en `evidence/t08-monitor.md`.
  - **Evidencia:** `evidence/t08-monitor.md`. **Coste:** 1 run de dev adicional
    (techo parcial **0,35 €**; acumulado bloque B ≤ 0,70 €). **Estimación:**
    3–4 h. **Punto de parada: revisar `git log -p` del grupo T-05..T-08.**

## Bloque C — Producto: CLI, página local-first y LLM opcional (T-09 a T-12)

- [x] **T-09 — Core de retrieval híbrido, ranking, salarios y reporte (puro)**
  - **Objetivo:** implementar la lógica de recomendación que consumen CLI y
    página, sin red ni Spark.
  - **Qué se hace y qué aprendes:**
    - `retrieval.py`/`ranking.py`/`salary.py`/`report.py`: vector de consulta
      desde skills del CV, similitud coseno con embeddings de skills/roles,
      BM25 sobre perfiles, fusión híbrida configurable (p. ej. RRF/suma
      normalizada), filtros de metadatos (país/modalidad/seniority/preferencias),
      reranking con pesos versionados; devolver top-k con desglose de
      puntuación, skills coincidentes/ausentes y evidencia.
    - Rango salarial en EUR solo si `n ≥ mínimo`; en otro caso abstención
      explícita; `report.py` construye el informe sin datos personales del CV.
    - Tests `test_cv_recommender_retrieval.py` con fixtures: ranking esperado,
      filtros, evidencia, abstención, determinismo; cubrir pesos config
      cambiados.
    - *Aprendes cómo se combinan dos señales de recuperación, por qué los pesos
      deben ser configuración versionada y cómo se evita inventar salarios con
      `n` insuficiente.*
  - **Comprobación:**
    `python -m pytest databricks_notebooks/tests/test_cv_recommender_retrieval.py -q -k "hybrid or filter or ranking or salary or abstain or coverage"`.
  - **Evidencia:** `evidence/t09-retrieval.md`. **Coste: 0 €.** **Estimación:**
    4–5 h.

- [x] **T-10 — CLI local `cv-match`, privacidad, determinismo y eval**
  - **Objetivo:** exponer el core en una CLI local usable y auditable.
  - **Qué se hace y qué aprendes:**
    - `cli.py` con subcomandos `match`, `eval`, `model info` (nombres finales
      T-02), entrada de CV texto/ya extraído y **prueba de PDF en v1** para
      preparar el entorno (aprobado en T-01; vía técnica/dependencia Python a
      fijar en T-02/T-10, justificada y aprobada si añade dependencia),
      `--artifact`/`--catalog`/`--json`; redacción de PII antes de cualquier
      salida; informe top-5 con versión del modelo/fecha, skills con evidencia,
      coincidentes/ausentes, salario o abstención y enlace.
    - Garantías: no escribe el CV en repo/logs, no hace red en modo
      determinista, misma entrada → mismos bytes; tests
      `test_cv_recommender_cli.py`: privacidad, no red (monkeypatch/socket),
      determinismo, formato, códigos de salida, ausencia de PII en salida y
      prueba de PDF con fixture sintético sin PII (obligatoria en v1; la vía
      técnica/dependencia Python se fija en T-02/T-10).
    - **Matriz de PDFs sintéticos (recordatorio):** ampliar los fixtures
      sintéticos sin PII a varios PDFs que cubran la mayoría de formatos
      habituales de CV (una columna, dos columnas, sidebar/timeline, tablas,
      cabecera/pie repetidos, viñetas, saltos de línea/guiñones de corte,
      acentos ES y EN, varias páginas) y verificar en tests de paridad que el
      texto extraído produce las mismas skills y etiquetas que el `.txt` de
      `fixtures/synthetic_cvs/`; documentar en `evidence/t10-cli.md` la matriz
      cubierta y los límites (p. ej. CV escaneado/OCR fuera de v1 si no se
      aprueba dependencia).
    - Ejecución local real con un CV sintético y artefacto de fixture/dev;
      guardar evidencia saneada (sin CV real).
    - *Aprendes a diseñar una CLI que trata el dato sensible por defecto y a
      probar que no "llama a casa": los tests de red y de escritura son parte
      del contrato.*
  - **Comprobación:**
    `python -m pytest databricks_notebooks/tests/test_cv_recommender_cli.py -q -k "privacy or no_network or determinism or report or cli or pdf"`.
  - **Evidencia:** `evidence/t10-cli.md`. **Coste: 0 €.** **Estimación:** 3–4 h.

- [x] **T-11 — Página pública local-first, PDF en navegador y contrato del workflow**
  - **Objetivo:** que cualquier persona pueda usar el recomendador desde el
    sitio público sin que el CV salga de su navegador.
  - **Qué se hace y qué aprendes:**
    - Vista `docs/recommender/` (HTML + JS nativo ES modules, sin build) que
      carga el artefacto publicado y el export del dashboard, procesa texto o
      PDF con `pdf.js` vendorizado (versión exacta y licencia en README;
      Apache-2.0 a confirmar en el LICENSE; objetivo final: PDF correcto en el
      navegador), ejecuta extracción/retrieval/ranking en cliente y muestra
      top-5 con evidencia, abstención salarial, versión del modelo y
      `data_date`; sin peticiones de red con el CV ni analítica de terceros.
    - Reutilizar los datos públicos ya publicados (`fact_offers`,
      `fact_offer_skills`, `dim_skill_list`, `meta.json`); si el artefacto
      necesita un campo extra, se documenta en el contrato del export.
    - Actualizar `.github/workflows/dashboard.yml` (`EXPORT_FILES` y validación
      del artefacto: JSON, versión, frescura, allowlist/denylist, hash y tamaño
      ≤ 2 MiB; fallo sin desplegar si falta/caduca) y
      `docs/dashboard/README.md` con el contrato; enlace desde `docs/index.html`
      o navegación si aplica.
    - Paridad con el core Python: generar fixtures dorados con el core y
      probar el motor JS (`node:test` si está disponible en el entorno/CI;
      documentar si no y cubrir con test estático de contrato); test Python
      `test_cv_recommender_site.py` que valide contrato del workflow, ausencia
      de CDN/analítica con el CV y claves del artefacto.
    - **PDF en navegador con la misma matriz sintética (recordatorio):**
      procesar con `pdf.js` los mismos PDFs sintéticos de formatos variados de
      T-10 y verificar paridad de skills, etiquetas y resultado frente al core
      Python; documentar en `evidence/t11-site.md` la matriz cubierta y los
      límites.
    - *Aprendes el patrón "train en batch, serve en el borde": ventajas
      (coste 0, privacidad, latencia) y límites (tamaño, sin secretos en
      cliente, sin feedback en tiempo real).*
  - **Comprobación:**
    `python -m pytest databricks_notebooks/tests/test_cv_recommender_site.py -q -k "golden or parity or workflow or privacy or pdf"`
    (+ test JS si aplica), prueba local con servidor estático y artefacto de
    dev; evidencia `evidence/t11-site.md`.
  - **Evidencia:** `evidence/t11-site.md` (captura/descripción saneada).
    **Coste: 0 €.** **Estimación:** 5–6 h.

- [x] **T-12 — Explicación LLM opcional y gobernada (aprobada en T-01)**
  - **Objetivo:** demostrar LLMOps básico sin comprometer privacidad ni coste.
    Capa aprobada con `spec.md` RF-14 (2026-12-26): incluida, desactivada por
    defecto y solo CLI.
  - **Qué se hace y qué aprendes:**
    - `llm_explain.py`: flag explícito (off por defecto), redacción previa de
      PII, prompt/schema versionados propios (patrón de la 013: contrato,
      evidencia/citas, abstención), transporte inyectable para tests offline;
      salida solo con citas a ofertas recuperadas y campos concretos; rechazo
      si el texto citado no está en las ofertas; coste estimado y cap por
      llamada **≤ 0,05 €** + cap mensual **≤ 1 €/mes compartido con la 013**
      (`month_to_date_eur` compartido); registro; sin secretos en repo; solo
      CLI.
    - Evaluación offline de groundedness/citas/abstención con dobles y
      fixtures; si se aprueba una prueba real, una sola llamada capada con coste
      anotado en `docs/costs.md` (factura real `[NO VERIFICADO]`).
    - Tests `test_cv_recommender_llm.py`: opt-in, redacción, citas válidas,
      abstención, cap, sin red.
    - *Aprendes la diferencia entre "preguntarle a un LLM" y un flujo LLM
      gobernado: contrato/prompt versionado, evidencia, cap, dobles offline y
      abstención.*
  - **Comprobación:**
    `python -m pytest databricks_notebooks/tests/test_cv_recommender_llm.py -q -k "llm or redaction or citation or groundedness or cap or opt_in"`.
  - **Evidencia:** `evidence/t12-llm.md`. **Coste:** 0 € por defecto; si se
    aprueba prueba real, ≤0,05 € (techo parcial). **Estimación:** 3–4 h.
    **Punto de parada: revisar `git log -p` del grupo T-09..T-12.**

## Bloque C2 — Calidad, evaluación y primer lanzamiento (T-13 a T-17)

> Ampliación confirmada por la persona el 2026-12-31 tras los runs reales de
> dev #1/#2 (gate rechazado en 4/8 métricas con el banco/umbrales de T-05).
> Objetivo: que el primer lanzamiento salga con resultados defendibles sin
> maquillar umbrales. RF nuevo: RF-17. Techo parcial del bloque: **0,85 €**
> (T-13 ≤0,30 €; T-17 ≤0,55 €; T-14–T-16 a 0 €). **Punto de parada tras T-17.**
> **Refinamiento (2026-12-31, petición de la persona):** la evaluación no se
> limita al banco de 19 CVs; T-14 construye un banco sintético **amplio (≥300
> CVs, objetivo ~400)** derivado de la distribución real de las ~40 000 ofertas
> de `gold`, con perfiles, idiomas y estilos de redacción variados y split
> estratificado calibración/validación/test para evitar sobreajuste.

- [x] **T-13 — Diagnóstico de calidad, evaluación realista y auditoría del corpus real**
  - **Objetivo:** explicar el fallo del gate en dev y corregir el diseño de
    evaluación antes de tocar el modelo (sin fuga ni autoengaño).
  - **Qué se hace y qué aprendes:**
    - **Auditoría del corpus real (1 run dev acotado):** extender el wrapper o
      notebook de construcción para emitir un informe saneado (agregados y
      diagnóstico; nunca `description_clean`, texto libre, PII ni secretos) con
      distribución real de `role_category`/país/seniority/modalidad, cobertura
      de skills y salario, tasa de skills desconocidas, ofertas descartadas
      (incluidas las 23/2000 por el falso positivo de `job_id` de 9 dígitos) y
      métricas por consulta de los runs #1/#2; los agregados se calculan sobre
      el **`fact_offers` completo (~40 000 ofertas del snapshot)**, no solo
      sobre la muestra de 1000/2000 que indexa el wrapper; guardar en el repo solo agregados
      y un fixture muestreado, determinista y **pseudonimizado** de perfiles
      estructurados (`fixtures/real_corpus/`: ~500–1000 perfiles reales
      estratificados por rol/país/seniority si el corpus lo permite, `job_id`
      sintético; sin título, empresa, URL ni descripción; tamaño acotado) para
      calibrar offline. **Ejecución acotada
      (petición explícita de la persona):** `databricks warehouses list
      --profile vs_code -o json` (debe estar `STOPPED`), `databricks bundle
      validate -t dev --profile vs_code`, `databricks bundle deploy -t dev
      --profile vs_code` y `databricks jobs run-now --profile vs_code -o json
      --json @<json>` con el `job_id` del job desplegado (`databricks bundle
      summary -t dev --profile vs_code`) y `only: ["Build_CV_Recommender"]`
      (1 run, ≤0,30 €);
      salida saneada en `evidence/t13-quality-eval.md` (agregados y diagnóstico,
      sin PII/texto libre/`description_clean`) y fixture en
      `fixtures/real_corpus/`; `warehouses list` `STOPPED` antes/después y 0
      ventanas SQL.
    - **Evaluación realista (`evaluate.py`, versión nueva de reporte):** quitar
      la fuga del holdout (la oferta origen no puede estar indexada en el corpus
      de evaluación o se usa separación train/eval explícita; separar ofertas
      de entrenamiento/evaluación si aplica); evaluar banco y holdout por el
      camino real `retrieval.retrieve`+`ranking.rerank` con las configs
      versionadas (hoy se evalúa con un ranker simplificado); soportar
      **fracciones/splits del banco** (calibración/validación/test), filtrado
      por segmento y **métricas por segmento** (idioma, rol, seniority, estilo)
      con `n` e **incertidumbre determinista** (bootstrap con semilla fija);
      diagnóstico por consulta (relevantes por rol/país, rank del primer
      relevante, cobertura, abstención, fallo por caso); soportar
      `years_experience`/preferencias en el banco; métricas y reporte
      versionados compatibles con lo existente y exponer en `cli.py eval` las
      opciones `--split {calibration,validation,test}` (repetible) y
      `--diagnostics` (diagnóstico por consulta/segmento), manteniendo
      `--bank/--artifact/--require-thresholds`.
    - **Registro de RF-17:** actualizar `convergence.py`
      (`DEFAULT_REQUIRED_RFS` a RF-1..RF-17), `config/contract_v1.json`
      (`required_rfs`), tests/fixtures de convergencia y la fila RF-17 de
      `convergence.md`; `cli.py convergence --check` debe informar 17 RF.
    - *Aprendes por qué un banco/holdout mal diseñado engaña y cómo se detecta
      una fuga train/eval antes de optimizar métricas.*
  - **Comprobación:**
    `python -m pytest databricks_notebooks/tests/test_cv_recommender_eval.py -q -k "real or diagnostics or split or leakage or bank"`,
    `python -m pytest databricks_notebooks/tests/test_cv_recommender_contract.py -q`,
    `python databricks_notebooks/cv_recommender/cli.py convergence --check specs/017-CV-Recommender/convergence.md`
    (17 RF), `databricks warehouses list --profile vs_code -o json`
    (`STOPPED` antes/después) y evidencia `evidence/t13-quality-eval.md` con la
    auditoría real.
  - **Evidencia:** `evidence/t13-quality-eval.md` (saneada). **Coste:** ≤0,30 €
    (1 run dev de auditoría; estimado ~0,15–0,25 €; factura real
    `[NO VERIFICADO]`; anotado en `docs/costs.md`). **Estimación:** 3–4 h.

- [x] **T-14 — Corpus, taxonomía, banco sintético v2 y escáner de `job_id`**
  - **Objetivo:** preparar datos, taxonomía y banco alineados con el corpus real
    antes de tocar retrieval/ranking.
  - **Qué se hace y qué aprendes:**
    - **Escáner `job_id`:** corregir el falso positivo de `job_id` de 9 dígitos
      que descartó 23/2000 ofertas sin debilitar el escáner de PII (exención
      acotada al campo estructurado `job_id` con patrón validado, tests de
      contrato y de privacidad que sigan rechazando teléfonos reales).
    - **Política de corpus:** definir y versionar la selección de ofertas
      (ventana de recencia/estratificación por rol/país/seniority y
      `max_offers`) para cubrir el corpus real sin superar el techo del
      artefacto **≤ 2 MiB**; implementar selección determinista e idempotente en
      el wrapper/notebook y medir el tamaño con el snapshot real o fixture.
    - **Taxonomía/alias v2 (si el diagnóstico lo justifica):** ampliar alias o
      catálogo canónico para reducir `unknown_skill_rate`/mejorar cobertura con
      tests, manteniendo versionado (`taxonomy_version`) y resolución
      determinista ES/EN.
    - **Banco sintético v2 amplio:** ruta definitiva
      `fixtures/synthetic_cvs_v2/` (generador determinista `generate_bank.py`,
      manifiesto `manifest.json` y CVs en JSONL/texto compacto; v1 se conserva
      como histórico), `bank_version=synthetic_cvs_v2` con **al menos 300 CVs
      (objetivo ~400)**, determinista y sin PII, derivado de la distribución
      real de las ~40 000 ofertas de `gold` (roles, países, seniority, skills y
      cobertura salarial del snapshot real de T-13). **Campos del manifiesto:**
      `id`, `split`, `language` (`es`/`en`/`bilingual`), `style`,
      `expected_role`, `expected_seniority`, `expected_country`,
      `expected_skills`, `expected_abstention`, `years_experience` y
      `preferences`; ampliar el validador/esquema versionado de `evaluate.py`
      para aceptar `bilingual`, `style`, splits, años/preferencias y todas las
      categorías reales de rol (si el banco usa JSONL, adaptar `load_bank`,
      `_BANK_FILE_RE` y la validación de casos tipo `BankCase`). Cubrir:
      - **Idiomas:** ES, EN y bilingües.
      - **Perfiles:** todas las categorías de rol y países observados, seniority
        Junior/Mid/Senior/Executive, años 0–15, preferencias (país, modalidad,
        salario), cambios de carrera y perfiles multirrol, perfiles con skills
        raras/desconocidas y **OOD** y **sin señal**.
      - **Estilos de redacción:** prosa, viñetas, ATS compacto con
        cabeceras/fechas, CV corto y largo, ruido/erratas/abreviaturas, skills
        en contexto negativo o no demostrado, orden y formato variables.
      - **Splits estratificados** calibración/validación/test (p. ej. 50/25/25)
        sin solapamiento de casos (IDs y semillas únicos), equilibrados por
        idioma/rol/seniority/estilo; el split `test` queda reservado e
        inalterable hasta T-17 (no se inspecciona para elegir configs).
      - Generador determinista y manifiesto versionados; tamaño del fixture
        acotado (p. ej. JSONL compacto) y medido; sin `description_clean`, texto
        libre de oferta, PII ni secretos; añadir `fixtures/synthetic_cvs_v2/*`
        (o `*.jsonl`) a `.gitattributes` con `-text` para integridad EOL.
    - **Conexión con el job/CLI (`bank_dir` y `eval_splits`):** actualizar
      `cv_recommender_build.ipynb`, `evaluate.py` y `training.py` para que el
      `bank_dir` por defecto sea `fixtures/synthetic_cvs_v2` y el job/gate
      evalúe solo `calibration`+`validation` (`eval_splits` configurable, por
      defecto sin `test`); `cli.py eval` mantiene `--bank` obligatorio, acepta
      `fixtures/synthetic_cvs_v2` y los splits `calibration`/`validation`/`test`
      (T-13), y el split `test` solo se evalúa explícitamente con
      `cli.py eval ... --split test` en T-17. Actualizar referencias, fixtures
      y tests afectados (p. ej. `artifact_fixture.json`, `test_cv_recommender_eval.py`,
      `test_cv_recommender_publish.py`/`monitor.py` si cambian defaults/rutas).
    - **Rendimiento:** medir generación/evaluación con el corpus indexado
      (objetivo: la evaluación del banco amplio no compromete el timeout de
      300 s del job; documentar tiempo y si hace falta vectorizar/cachear sin
      cambiar resultados).
    - *Aprendes a alinear el banco de evaluación con la distribución real, a
      cubrir muchos estilos de CV y a separar problemas de datos de problemas
      de ranking sin sobreajustar.*
  - **Comprobación:**
    `python -m pytest databricks_notebooks/tests/test_cv_recommender_extraction.py -q`,
    `python -m pytest databricks_notebooks/tests/test_cv_recommender_features.py -q`,
    `python -m pytest databricks_notebooks/tests/test_cv_recommender_contract.py -q`,
    `python -m pytest databricks_notebooks/tests/test_cv_recommender_eval.py -q`,
    tests de `publish`/`monitor` afectados si cambian defaults/rutas, y
    `python databricks_notebooks/cv_recommender/cli.py validate --config-dir databricks_notebooks/cv_recommender`.
  - **Evidencia:** `evidence/t14-corpus-bank.md`. **Coste: 0 €** (offline, sin
    red). **Estimación:** 4–6 h.

- [x] **T-15 — Mejora de retrieval, ranking y embeddings con split calibración/validación/test**
  - **Objetivo:** subir precision/recall/MRR/nDCG y calidad del ranking con
    configuraciones versionadas, sin cajas negras ni sobreajuste al test.
  - **Qué se hace y qué aprende:**
    - **Banco de calibración reproducible:** harness offline (`calibrate` o
      equivalente en `evaluate.py`) sobre el fixture real de T-13 y el banco v2
      amplio (≥300 CVs) con split explícito calibración/validación/test; las
      decisiones se toman en calibración/validación (con métricas por segmento
      e incertidumbre, sin mirar casos individuales del test) y el test se
      reserva para la medición final en T-17; rejilla de candidatos acotada y
      pre-registrada para limitar el sobreajuste.
    - **Candidatos versionados (`v2`):** fusión híbrida (`weighted_sum` con pesos
      calibrados frente a `rrf`), pesos BM25/vector, `skill_weighting`
      (`uniform`/IDF u otro documentado), parámetros BM25 (`k1`/`b`), dimensión/
      iteraciones de embeddings SVD (`features_v2` si aplica), pesos de reranking
      (skills/rol/seniority/ubicación/salario/frescura), bandas de seniority y
      trato de `years_experience`/preferencias; mantener configs `v1` para
      comparación/rollback y no usar servicios de pago ni cajas negras.
    - **Selección justificada:** documentar ganancia en calibración/validación
      (el split `test` se mide una sola vez en T-17 y no se usa aquí),
      robustez por segmento (idioma/rol/seniority/estilo; no empeorar segmentos
      clave), y trade-offs (tamaño del artefacto, tiempo de
      entrenamiento/evaluación, complejidad); si una mejora no generaliza o
      solo mejora en calibración, se descarta; determinismo byte a byte y
      paridad pure/numpy.
    - *Aprendes a calibrar hiperparámetros de retrieval/ranking sin mirar el
      test ni convertir el proyecto en una caja negra.*
  - **Comprobación:**
    `python -m pytest databricks_notebooks/tests/test_cv_recommender_retrieval.py -q -k "hybrid or filter or ranking or salary or abstain or coverage"`,
    `python -m pytest databricks_notebooks/tests/test_cv_recommender_features.py -q -k "profile or bm25 or embedding or reproducible"`,
    `python -m pytest databricks_notebooks/tests/test_cv_recommender_eval.py -q`
    y regeneración reproducible del informe de calibración.
  - **Evidencia:** `evidence/t15-ranking-improvement.md`. **Coste: 0 €**
    (offline). **Estimación:** 4–6 h.

- [x] **T-16 — Paridad exacta de la página pública, fixtures dorados y artefactos**
  - **Objetivo:** propagar las configs/lógica `v2` al motor JS y mantener la
    paridad exacta y el contrato público.
  - **Qué se hace y qué aprende:**
    - Actualizar `docs/recommender/engine.js`/`engine_config.js` (y módulos JS
      afectados) si cambian configs/fórmulas; regenerar `fixtures/site_golden/`
      y `golden.json` con el generador determinista, ampliando los casos
      dorados con una muestra variada del banco v2 (idiomas, estilos y
      seniority de calibración/validación; nunca casos `test`); actualizar/ampliar
      `docs/recommender/tests/engine.test.mjs` y `test_cv_recommender_site.py`
      (paridad, workflow, privacidad, integridad EOL).
    - Regenerar `fixtures/synthetic_cvs/artifact_fixture.json`/`fixtures/valid`
      y cualquier fixture con el modelo/configs `v2`; validar con
      `public_artifact_check.py`, `cli.py validate` y el límite ≤2 MiB; ajustar
      `.github/workflows/dashboard.yml` solo si cambia el contrato.
    - *Aprendes a mantener paridad Python/JS y contratos versionados cuando
      evoluciona el modelo.*
  - **Comprobación:**
    `python -m pytest databricks_notebooks/tests/test_cv_recommender_site.py -q -k "golden or parity or workflow or privacy or pdf"`,
    `node --test docs/recommender/tests/engine.test.mjs`,
    `python -m pytest databricks_notebooks/tests/test_cv_recommender_contract.py -q`
    y `python databricks_notebooks/cv_recommender/cli.py validate --config-dir databricks_notebooks/cv_recommender`.
  - **Evidencia:** `evidence/t16-parity.md`. **Coste: 0 €** (offline; sin red ni
    despliegue). **Estimación:** 3–4 h.

- [x] **T-17 — Umbrales v2, gate en verde y publicación/monitorización en dev**
  - **Objetivo:** calibrar umbrales defendibles con la evaluación realista y
    conseguir un candidato promovido y publicado en dev antes del cierre.
  - **Qué se hace y qué aprende:**
    - **Umbrales v2:** `config/thresholds_v2.json` (y `publish_v2`/referencias si
      aplica) con límites, tolerancias y baseline justificados sobre el banco v2
      amplio y las métricas realistas de T-13–T-15 (calibración/validación),
      incluyendo métricas por segmento e incertidumbre; el **split `test` se
      evalúa una sola vez** en la medición final de T-17 (sin usarlo para
      ajustar) y se reporta en la evidencia con `n`, métricas globales y por
      segmento; no se rebajan cotas para pasar el gate sin justificación
      documentada; tests de validación de umbrales y gate; actualizar
      configuración/versiones que referencien `thresholds_v1`.
    - **Runs dev acotados (con petición explícita de la persona):**
      `bundle validate/deploy -t dev --profile vs_code` y hasta 3 ejecuciones
      parciales `only: ["Build_CV_Recommender"]` (cap ≤0,55 €); `warehouses list`
      `STOPPED` antes/después, 0 ventanas SQL; verificar gate `promoted`,
      artefacto versionado + `meta.json` + copia pública, fila en
      `ops.recommender_runs`, alertas/monitorización, idempotencia y tamaño
      ≤2 MiB; los runs usan `eval_splits=["calibration","validation"]` (nunca
      `test`); si el gate falla, diagnosticar y corregir dentro del bloque sin
      rebajar umbrales cosméticamente; si se amenaza el techo de coste, parar y
      pedir aprobación.
    - **Medición final única del `test` (offline):** con el artefacto promovido,
      ejecutar una sola vez
      `python databricks_notebooks/cv_recommender/cli.py eval --bank databricks_notebooks/cv_recommender/fixtures/synthetic_cvs_v2 --artifact <artefacto promovido> --thresholds databricks_notebooks/cv_recommender/config/thresholds_v2.json --split test --diagnostics`
      y registrar en `evidence/t17-gate-dev.md` métricas globales y por segmento
      con `n` e incertidumbre determinista; no usar ese resultado para reajustar
      configs/umbrales (si el test revelase un problema, documentarlo y decidir
      el siguiente paso sin re-tuning sobre `test`).
    - Anotar coste estimado en `docs/costs.md` (factura real `[NO VERIFICADO]`)
      y *aprender a distinguir un gate calibrado de un umbral maquillado.*
  - **Comprobación:**
    `databricks bundle validate -t dev --profile vs_code`,
    `python -m pytest databricks_notebooks/tests/test_cv_recommender_publish.py -q`,
    `python -m pytest databricks_notebooks/tests/test_cv_recommender_monitor.py -q`,
    `python -m pytest databricks_notebooks/tests/test_cv_recommender_eval.py -q`,
    `databricks warehouses list --profile vs_code -o json` (`STOPPED`) y evidencia
    `evidence/t17-gate-dev.md` con gate `promoted` y fila ops.
  - **Evidencia:** `evidence/t17-gate-dev.md`. **Coste:** ≤0,55 € (hasta 3 runs
    dev acotados; estimado ~0,25–0,45 €; factura real `[NO VERIFICADO]`).
    **Estimación:** 4–6 h.
  - **Punto de parada:** revisar `git log -p` del grupo T-13..T-17 y esperar
    petición explícita antes de T-18.

## Bloque D — Cierre: CI/docs, producción y convergencia (T-18 a T-20)

- [ ] **T-18 — CI, documentación, runbook, costes y propuesta de `AGENTS.md`**
  - **Objetivo:** dejar la spec reproducible, operable y documentada; añadir la
    comprobación continua offline.
  - **Qué se hace y qué aprende:**
    - Documentación: README del módulo/CLI y de `docs/recommender/`
      (arquitectura, contrato del artefacto, decisiones/trade-offs, privacidad,
      cómo se entrena/evalúa/publica/rollback, límites conocidos);
      `docs/RUNBOOK.md` (operación, rollback, qué hacer si falla el gate o la
      frescura), `docs/dashboard/README.md` (artefacto nuevo), `docs/costs.md`
      (gasto real/estimado y `[NO VERIFICADO]`).
    - Añadir/actualizar tests de documentación y coste
      (`test_cv_recommender_docs.py`) y, si se aprueba, workflow de CI con
      tests offline (`databricks_notebooks/tests` y test JS) además de
      `bundle validate`; no usar red.
    - Propuesta de actualización de `AGENTS.md` (comandos nuevos: suite/tests,
      CLI, tarea del bundle; fuente de verdad del artefacto) para aprobación
      explícita de la persona antes de aplicarla.
    - *Aprendes que la documentación operativa (runbook/coste/rollback) es parte
      del sistema, no un extra; y a dejar un repo mantenible por otra persona.*
  - **Comprobación:**
    `python -m pytest databricks_notebooks/tests/test_cv_recommender_docs.py -q -k "docs or costs or agen"`,
    `python -m pytest databricks_notebooks/tests -q`,
    `databricks bundle validate -t dev --profile vs_code` y CI en verde si se
    añade workflow.
  - **Evidencia:** `evidence/t18-docs-ci.md`. **Coste: 0 €.** **Estimación:**
    3–4 h.

- [ ] **T-19 — Promoción/validación en prod y comprobación real (aprobación explícita)**
  - **Objetivo:** verificar el flujo completo en producción solo cuando la
    persona lo apruebe: artifact publicado, página sirviendo recomendaciones y
    monitorización/rollback demostrables.
  - **Qué se hace y qué aprende:**
    - Con aprobación explícita: `databricks bundle validate -t prod --profile
      vs_code`, deploy y run manual de prod (o run controlado) para ejecutar
      `Build_CV_Recommender`, registrar en MLflow/gate, publicar artefacto y
      fila ops; `warehouses list` `STOPPED` antes/después; coste anotado.
    - Si el workflow público está disponible: comprobar que descarga/valida el
      artefacto y que la página muestra versión/fecha; si requiere dispatch o
      deploy, hacerlo con petición explícita de la persona (no push/merge sin
      permiso).
    - Comprobación real con CV sintético: top-5 con evidencia, ausencia de PII
      en red/salida/evidencia, salario o abstención; anotar versión y fecha.
    - *Aprendes qué significa "en producción": no solo tests, sino un run real,
      artefacto servido, métrica registrada y coste conocido.*
  - **Comprobación:** run prod con aprobación, `bundle validate -t prod`,
    `warehouses list`, evidencia `evidence/t19-prod.md` y revisión de la
    persona; si no hay aprobación, tarea bloqueada y anotada (sin forzar).
  - **Evidencia:** `evidence/t19-prod.md`. **Coste:** ≤ 0,40 € (run prod;
    estimado ~0,25–0,35 €). **Estimación:** 1–2 h.

- [ ] **T-20 — Convergencia, cierre y revisión final**
  - **Objetivo:** cerrar la spec solo cuando todos los RF estén en verde o con
    desviación aprobada y la comprobación real registrada.
  - **Qué se hace y qué aprende:**
    - Actualizar `convergence.md` (matriz `RF → comando → evidencia → estado`)
      con `test_cv_recommender_docs.py -k convergence`, ejecutar
      `python databricks_notebooks/cv_recommender/cli.py convergence --check specs/017-CV-Recommender/convergence.md --require-green`,
      revisar `evidence.md`, coste real/estimado y documentos; dejar el resumen
      de cierre en `evidence/t20-close.md`.
    - Revisión final de la persona; merge/tag/borrado de rama solo con petición
      explícita.
    - *Aprendes a cerrar con evidencia y a distinguir "los tests pasan" de "el
      objetivo funciona y se puede auditar".*
  - **Comprobación:** convergencia `--require-green` rc=0, suite completa,
    evidencia revisada, `git status` limpio en el worktree.
  - **Evidencia:** `evidence/t20-close.md`. **Coste: 0 €.** **Estimación:**
    1–2 h. **Punto de parada: revisión final del grupo.**

## Bloque E — Ampliación de cobertura de vocabulario, taxonomía y catálogo (T-21 a T-22)

> **Orden explícito:** T-21 y T-22 nacen del residual aceptado de T-17
> (`unknown_skill_rate=0,080527 > 0,08` en el `test` ya medido, +0,05 pp, sin
> re-tuning sobre `test`) y de la petición de la persona del 2027-01-02.
> **T-21 depende de T-17** (puede ejecutarse tras T-17/T-18) y **T-22 depende de
> T-21 y de T-18** (y de T-19 si se hace el run dev opcional tras prod); **T-20
> cierra al final** tras T-18/T-19/T-21/T-22 y su comprobación final las
> incluye. Sin re-tuning contra el `test` ya medido en T-17: el diseño parte de
> `calibration`/`validation` y, si se quiere medir mejora, de un holdout nuevo
> reservado (T-22).

- [ ] **T-21 — Análisis de tokens desconocidos y taxonomía/alias v3 (offline, 0 €)**
  - **Objetivo:** reducir `unknown_skill_rate` atacando sus causas reales
    (ruido léxico de rol/seniority/sección/siglas vs tecnologías ausentes) sin
    tocar el split `test` ni degradar el ranking; partir solo de
    `calibration`/`validation` y del corpus real saneado.
  - **Qué se hace y qué aprende:**
    - Analizar los tokens desconocidos solo en `calibration`+`validation`
      (nunca `test`) y en el corpus real saneado (`fixtures/real_corpus/`):
      clasificar ruido vs tecnologías/skills reales por rol e idioma, usando
      como punto de partida el diagnóstico offline del Anexo A de
      `evidence/t17-gate-dev.md` (sin reutilizar los tokens de `test`).
    - Ampliar `config/taxonomy_v3.json` y `config/skill_aliases_v3.json`
      (reglas/alias deterministas ES/EN, datos en inglés, sin PII; v1/v2
      intactas y seleccionables) y valorar stopwords/reglas de ruido de
      extracción; versionar `features_v3`/`ranking_v3`/`retrieval_v3`/`rerank_v3`
      coherentes o justificar la reutilización de configs v2.
    - Pre-registrar tolerancias antes de medir: reducción de
      `unknown_skill_rate` en calibración+validación con `n` e IC bootstrap
      deterministas, sin degradar `recall_at_10`/`precision_at_5`/`mrr`/
      `ndcg_at_10`/`skill_coverage` más allá de la tolerancia pre-registrada
      (global ±0,01, segmentos ±0,03 con `n≥20`, holdout ±0,02, abstención 0,
      `determinism_ok=true`), banco v2 congelado coherente (`expected ⊆
      extracted`).
    - Tests offline nuevos (taxonomía/alias v3, rechazo de versiones
      desconocidas, extracción y medición en calibración/validación; `test`
      excluido antes de extraer/puntuar).
    - *Aprendes que la cobertura de vocabulario se mejora con diagnóstico y
      taxonomía versionada, sin re-tuning sobre el split reservado.*
  - **Comprobación:**
    `python -m pytest databricks_notebooks/tests/test_cv_recommender_extraction.py -q`,
    `python -m pytest databricks_notebooks/tests/test_cv_recommender_features.py -q`,
    `python -m pytest databricks_notebooks/tests/test_cv_recommender_eval.py -q`,
    `python databricks_notebooks/cv_recommender/cli.py validate --config-dir databricks_notebooks/cv_recommender`,
    medición reproducible en calibración+validación con `n` e IC bootstrap
    (`test_medido=false`, `excluidos=test=100`) y `git diff --check`.
  - **Evidencia:** `evidence/t21-vocab-taxonomy.md`. **Coste: 0 €** (offline;
    sin red, Databricks, Spark, SQL ni runs). **Estimación:** 3–5 h.

- [ ] **T-22 — Catálogo de skills en gold alineado, holdout nuevo y cierre de cobertura**
  - **Objetivo:** alinear el catálogo de skills de gold con la taxonomía v3,
    medir la mejora en un holdout nuevo reservado (no el `test` ya medido) y
    decidir si procede recalibrar umbrales/gate (`thresholds_v3`/`publish_v3`).
  - **Qué se hace y qué aprende:**
    - Alinear `dim_skill_list`/catálogo de gold y `catalog_metadata` (95 filas
      v1 frente a 140+ skills de taxonomía v2/v3) con la taxonomía v3 y el
      probe `skill_catalog_matches_taxonomy` del build, sin romper el contrato
      de columnas; tests offline de catálogo/metadata.
    - Generar/evaluar un holdout nuevo reservado con pre-registro (banco/seed
      congelado nuevo o split nuevo con su propio `manifest.json`/generador
      determinista; no reutilizar el `test` medido en T-17 para ajustar ni
      repetir; documentar origen, `n` e IC bootstrap) y medirlo una sola vez
      con las configs v3; comparar contra el baseline v2 en calibración+
      validación y en el holdout nuevo.
    - Decidir si procede recalibrar umbrales/gate versionados
      (`thresholds_v3`/`publish_v3`, cotas justificadas con calibración+
      validación y tolerancias sin relajar) o mantener `thresholds_v2`; si
      requiere run dev, solo con **aprobación explícita de la persona** y coste
      acotado **≤ 0,30 €/run** anotado en `docs/costs.md` con factura real
      `[NO VERIFICADO]` (y siempre dentro del techo global ≤ 2 €).
    - Actualizar docs/runbook y la propuesta de `AGENTS.md` (T-18) o dejar nota
      de traspaso si T-18 ya está cerrada; registrar decisión/evidencia en
      `convergence.md`; nunca re-tuning contra el `test` ya medido.
    - *Aprendes a cerrar un residual de cobertura con catálogo alineado,
      holdout virgen y decisión de umbrales documentada.*
  - **Comprobación:**
    `python -m pytest databricks_notebooks/tests/test_cv_recommender_corpus.py -q`,
    `python -m pytest databricks_notebooks/tests/test_cv_recommender_eval.py -q`,
    `python -m pytest databricks_notebooks/tests/test_cv_recommender_publish.py -q`,
    `python databricks_notebooks/cv_recommender/cli.py validate --config-dir databricks_notebooks/cv_recommender`,
    `python databricks_notebooks/cv_recommender/cli.py convergence --check specs/017-CV-Recommender/convergence.md`,
    medición única del holdout nuevo documentada (y
    `databricks bundle validate -t dev --profile vs_code` si hay cambios de
    bundle), `git diff --check`.
  - **Evidencia:** `evidence/t22-catalog-holdout.md`. **Coste:** 0 € offline;
    techo **≤ 0,30 €** solo si hay run dev con aprobación explícita (1 run
    parcial; factura real `[NO VERIFICADO]`). **Estimación:** 3–5 h.

## Dependencias y orden

```text
T-01 → T-02 → T-03 → T-04 → T-05 → T-06 → T-07 → T-08 → T-09 → T-10 → T-11 → T-12 → T-13 → T-14 → T-15 → T-16 → T-17 → T-18 → T-19 → T-21 → T-22 → T-20
```

Orden: T-21 depende de T-17 y puede ejecutarse tras T-17/T-18; T-22 depende de
T-21 y de T-18/T-19 según aplique; T-20 cierra al final tras T-18, T-19, T-21
y T-22.

- T-02 fija nombres definitivos de módulos, CLI y tests y actualiza
  `convergence.md`; T-03/T-04 dependen de T-02; T-05 depende de T-03/T-04;
  T-06 depende de T-04/T-05; T-07 depende de T-06; T-08 depende de T-07; T-09
  depende de T-04/T-05 (puede solaparse con T-07/T-08 en diseño, pero no se
  implementa antes del punto de parada sin petición); T-10 depende de T-09;
  T-11 depende de T-09/T-10; T-12 depende de T-10; T-13 depende de T-12 (y de
  las evidencias de los runs reales #1/#2); T-14 depende de T-13; T-15 depende
  de T-14; T-16 depende de T-15 (y de T-14 si cambian contratos/fixtures);
  T-17 depende de T-13–T-16 y de petición explícita de la persona para los
  runs dev; T-18 depende de todo lo funcional (T-01–T-17); T-19 requiere
  aprobación explícita de la persona; **T-21 depende de T-17** (diagnóstico
  de tokens/taxonomía v2 y residual aceptado de `test`) **y T-22 depende de
  T-21** (y de T-18 para catálogo/docs; de T-19 si el run dev opcional se
  hace tras prod); **T-20 es el cierre y depende de T-18, T-19, T-21 y
  T-22**.
- Puntos de parada obligatorios: tras T-04, T-08, T-12, T-17 y T-20, revisar
  `git log -p` del grupo contra `spec.md` antes de continuar.
- Cambios en `AGENTS.md` y despliegues/ejecuciones de prod: aprobación previa
  de la persona. Los runs de dev del bloque C2 (T-13 y T-17) y el run dev
  opcional de T-22 se ejecutan con petición explícita de la persona y se
  anotan en `docs/costs.md`. Merge a `main`, tag y borrado de rama: solo con
  petición explícita.

## Presupuesto acumulado

| Fase | Coste esperado | Techo |
|---|---|---|
| T-01–T-06 (desarrollo local, tests offline) | 0 € | 0 € |
| T-07–T-08 (2 runs de dev acotados) | ~0,443 € medidos (estimado) | 0,70 € |
| T-09–T-12 (CLI, web, LLM opcional) | 0 € (LLM opcional ≤ 0,05 €) | 0,05 € |
| T-13–T-17 (calidad y calibración: 1 run auditoría + hasta 3 runs gate dev) | ~0,40–0,70 € | 0,85 € |
| T-18 (docs/CI) | 0 € | 0 € |
| T-19 (run prod con aprobación) | ~0,25–0,35 € | 0,40 € |
| T-21–T-22 (taxonomía/catálogo y holdout nuevo) | 0 € offline (~0,25–0,30 € solo si hay run dev opcional con aprobación) | 0,30 € condicionado (no incrementa el techo global) |
| T-20 (cierre) | 0 € | 0 € |
| **Total** | **~1,1–1,5 €** (hasta ~1,8 € con el run dev opcional de T-22) | **≤ 2 €** (techo global; el techo parcial condicionado de T-21–T-22 ≤0,30 € solo se usa con aprobación y si el acumulado sigue ≤2 €) |

El techo operativo de esta spec es **2 €** para el conjunto; **0 ventanas de SQL
warehouse** (warehouse `STOPPED`); 0 € de Vector Search, Model Serving o
servicios de pago. Cualquier gasto se anota en `docs/costs.md` con motivo,
identificador y coste estimado; si se amenaza el techo, se para y se pide
aprobación a la persona. La base de cálculo es el clúster de job `D4ds_v4`
(~0,75 €/h) y los datos de `docs/costs.md`; las facturas reales quedan
`[NO VERIFICADO]` hasta comprobación.
