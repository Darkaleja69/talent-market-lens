# Plan técnico — spec 017 (recomendador de CVs con RAG y MLOps)

> Abierta el 2026-12-26. Rama `spec/017-cv-recommender`, worktree
> `talent-market-lens-017`, base `main` (`ad70ca9`, con la spec 016 fusionada).
> Las decisiones de arranque y el presupuesto están en la cabecera de
> `spec.md`; este plan y `tasks.md` los desarrollan. Los cambios de alcance o
> coste se registran en los tres documentos antes de ejecutar.

## 1. Qué problema resuelve y cómo se enfoca

El proyecto ya sabe **describir el mercado** (gold, dashboard, Genie, IA
gobernada). La 017 añade la pieza que falta para que ese conocimiento sirva a
una persona concreta: **dado un CV, recuperar y ordenar las ofertas que mejor
encajan**, con explicación y sin llevarse el CV fuera de su máquina.

Desde el punto de vista de mercado/entrevista, la spec demuestra tres familias
de habilidades que hoy no están en el repo:

1. **RAG / retrieval**: corpus de perfiles de oferta, embeddings, BM25,
   recuperación híbrida, filtros de metadatos, reranking, evaluación con
   `recall@k`/`precision@k`/`MRR`/`nDCG` y abstención.
2. **MLOps**: entrenamiento versionado como código en el job semanal, MLflow
   (tracking + registry), gate champion/challenger, publicación versionada,
   monitorización de runs/drift, rollback y CI offline.
3. **LLMOps/gobernanza (opcional)**: prompt/schema versionados, redacción de
   PII, citas/groundedness, evaluación con dobles locales y cap de coste
   reutilizando el patrón de la spec 013.

**Decisión de arquitectura clave:** el modelo se **entrena y versiona en
Databricks** (batch, job semanal, clúster de job, sin warehouse) y se **sirve
como artefacto estático pequeño** consumido por la página pública (inferencia
en el navegador) y por la CLI local. Esto da serving a **0 €**, mantiene el CV
en local y evita pagar Vector Search o Model Serving. La alternativa (endpoint
24/7) se rechaza con datos de `specs/009` (~0,75 €/h) y se documenta como
trade-off de entrevista.

No se usa LangChain/LlamaIndex ni un framework de agentes: la lógica de
recuperación/ranking es propia y comprobable, en línea con la constitución
("stack simple", lógica en módulos comprobables).

## 2. Arquitectura

```text
                   ┌──────────────────────────── Databricks (job semanal `elt`, clúster job, sin SQL warehouse) ───────────────────────────┐
                   │                                                                                                                       │
 gold.fact_*  ───► │  Build_CV_Recommender (tarea nueva tras Gold/Build_for_Web-Dashboard)                                                │
 (skills, rol,     │    1) perfiles de oferta (sin description_clean)  →  2) features: BM25/IDF + co-ocurrencia/SVD (embeddings)      │
  salario, país,   │    3) evaluación offline (banco sintético + holdout)  →  4) MLflow run + registro versión (`challenger`)          │
  modalidad...)    │    5) gate vs `champion`  →  6) publica artefacto versionado + `meta.json` + copia compacta a `export_prefix`      │
                   │    7) escribe `ops.recommender_runs` (métricas, frescura, drift, gate, coste)                                        │
                   └───────────────────────────────┬───────────────────────────────────────────────────────────────────────────────┘
                                                   │  gold/recommender_model/<version>/... + latest → export_prefix/recommender.json
                                                   ▼
                    ┌──────────────────────────────┴──────────────────────────────┐
                    │                                                             │
       Página pública (docs/recommender/, GitHub Pages)                CLI local `cv-match` (Python stdlib)
       CV texto/PDF en el navegador (pdf.js vendoreado)                 CV texto local
       skills → vector consulta → retrieval híbrido                     mismas funciones puras/artefacto
       top-5 con evidencia, salario/abstención, versión/fecha           informe JSON/texto determinista
       nunca envía el CV a la red                                       nunca persiste ni envía el CV
```

### 2.1 Ubicación de código prevista

| Ruta | Contenido |
|---|---|
| `databricks_notebooks/cv_recommender/` | Paquete puro: `schema.py`, `contract.py`, `taxonomy.py`, `extract.py`, `features.py`, `embedding.py`, `retrieval.py`, `ranking.py`, `salary.py`, `report.py`, `evaluate.py`, `mlflow_tracking.py` (adaptador con doble offline), `publish.py`, `monitor.py`, `llm_explain.py` (opcional), `cli.py`, `config/` (pesos, umbrales, alias), `fixtures/` (CV sintéticos y datos de test) |
| `databricks_notebooks/cv_recommender_build.ipynb` | Wrapper de la tarea del job: lee gold/export con Spark, llama al paquete puro, calcula y publica (similar a `genie_ontology_apply.ipynb`) |
| `resources/elt.job.yml` | Añade la tarea `Build_CV_Recommender` con `depends_on` de `Gold_Complete_Catalog`/`Build_for_Web-Dashboard`, sobre el mismo job cluster y timeout; sin SQL warehouse |
| `databricks_notebooks/tests/test_cv_recommender_*.py` | Tests offline por área (contrato, extracción, features, evaluación, mlflow, publish, monitor, retrieval, cli, site, llm, docs) |
| `docs/recommender/` | Página estática (ES/EN o ES con textos claros), `engine.js`, `pdfjs` vendoreado con licencia, `README.md` de contrato/privacidad |
| `.github/workflows/dashboard.yml` + `docs/dashboard/README.md` | Incluir `recommender.json` en `EXPORT_FILES` y validarlo (versión, frescura, no PII), documentar el contrato |
| `docs/costs.md`, `docs/RUNBOOK.md`, `docs/...` | Coste real/estimado, operación, rollback, solución de problemas |
| `specs/017-CV-Recommender/evidence*` | Evidencia sin PII/secretos |

La ruta definitiva de módulos/CLI/tests se confirma en T-02; si cambia, se
actualiza `convergence.md` manteniendo comandos equivalentes. Los tests se
ejecutan con `python -m pytest databricks_notebooks/tests -q` (convención de
las specs 013/016; sin crear otro paquete `tests` que colisione).

### 2.2 Contrato de datos y artefacto

**Perfil de oferta** (`OfferProfile`, interno, sin `description_clean`):
`job_id`, `title`, `role_category`, `seniority`, `country`, `work_mode`,
`salary_min_eur`, `salary_max_eur`, `posted_date`, `skills` (canónicas, con
`source`/peso si aplica), `company_id`/`company_name` si ya es público en el
export. El artefacto público **no** incluye texto libre ni la descripción
interna.

**Perfil de consulta** (`CvQuery`): skills detectadas con evidencia y
posición, años/experiencia si se extrae de forma determinista, preferencias
opcionales (país, modalidad, salario mínimo), idioma, versión de taxonomía.
Sin datos personales por defecto (se redactan correo/teléfono/URL/identificador
antes de cualquier salida o llamada opcional).

**Modelo público** (`recommender.json`, presupuesto orientativo ≤ 1–2 MB,
límite exacto fijado en T-01 según tamaño real y rendimiento del navegador):
`schema_version`, `model_version`, `data_date`, `trained_at`, `git_commit`,
`taxonomy_version`, `skill_vocab`/alias mínimos, embeddings por skill/rol
(cuantizados si hace falta), estadísticas BM25/IDF, pesos de ranking
versionados, métricas del gate y `sha256` del propio contenido (calculado en
`meta.json`). Prohibido: `description_clean`, texto libre de ofertas, PII,
tokens, rutas locales, secretos. La validación está en `contract.py` y en
`test_cv_recommender_contract.py`.

**Separación de artefactos:** copia versionada en
`gold/recommender_model/<version>/` (o ruta equivalente aprobada en T-01) y
copia compacta pública en `${var.export_prefix}/recommender.json` (solo la
parte necesaria para inferencia). `latest` es un puntero lógico (no se usa
como única copia); el rollback republica una versión anterior.

### 2.3 Retrieval y ranking (el corazón RAG)

1. **Preparación del corpus:** cada oferta se convierte en un perfil
   estructurado; las skills se normalizan a la taxonomía y se pondera la señal
   de las skills (`fact_offer_skills`/`fact_offer_skills_ai`, con `source`).
2. **Señal léxica:** BM25/IDF calculado sobre perfiles (tokens de skills,
   rol/título normalizado) sin dependencias.
3. **Señal semántica:** matriz de co-ocurrencia skill-oferta/rol → embeddings
   por SVD determinista (semilla fija; implementación pura prevista; `numpy`
   solo si T-01 lo justifica y la persona lo aprueba). El vector de un CV es
   la media ponderada de los vectores de sus skills; la similitud es coseno.
4. **Consulta y filtros:** skills del CV → vector; filtros duros opcionales de
   país/modalidad/seniority/preferencias; candidatos top-N.
5. **Fusión y reranking:** combinación configurable de BM25 y similitud
   vectorial (p. ej. RRF o suma ponderada normalizada) y reranking con pesos
   versionados (skills coincidentes/ausentes, rol, seniority, ubicación,
   salario si aplica, frescura). Todos los pesos viven en
   `config/ranking_v1.json`/versiones posteriores, nunca ocultos en código.
6. **Salida y abstención:** top-5 con puntuación desglosada, evidencia de cada
   skill (frase/posición del CV y campo de la oferta), skills ausentes, salario
   con `n`/cobertura o abstención; si no hay señal suficiente, se dice.

### 2.4 Evaluación offline y gate

- **Banco sintético:** CVs generados deterministamente desde perfiles de rol
  (ES/EN, con etiquetas esperadas y casos sin señal), sin PII. Se versiona en
  `fixtures/synthetic_cvs/`.
- **Holdout de skills:** se ocultan skills de una oferta y se comprueba si el
  modelo las recupera; útil sin etiquetas humanas.
- **Métricas:** `recall@k`, `precision@k`, `MRR`/`nDCG@k`, cobertura de skills,
  tasa de abstención correcta, determinismo. Umbrales en
  `config/thresholds_v1.json`: se proponen valores iniciales en T-05 tras
  medir la línea base; no se fijan a ciegas ahora.
- **Gate:** candidato debe cumplir los umbrales y no empeorar (dentro de
  tolerancia declarada) métricas del champion; si falla, no se publica y se
  registra `gate_status`. El job no se rompe por un fallo de calidad (fail-soft
  controlado).

### 2.5 MLOps: MLflow, registry, publicación, monitorización, rollback

- **MLflow Tracking:** experimento `talent-market-lens/cv-recommender` con un
  run por ejecución: `params` (`data_date`, `taxonomy_version`, `ranking_version`,
  `embedding_dim`, semilla, commit), `metrics` (evaluación, cobertura, tamaño),
  `artifacts` (artefacto/modelo y `eval_report.json`).
- **Registry:** modelo registrado en MLflow/Unity Catalog con nombre estable
  (p. ej. `talent_market_lens_cv_recommender`), versiones inmutables y alias
  `challenger` → `champion` tras el gate. El plan de T-01 confirma API/versión
  y si el registry de UC está disponible; si no, alternativa versionada con
  manifiesto y desviación aprobada.
- **Publicación:** escritura idempotente de artefacto versionado + `meta.json`
  y actualización de la copia pública en `export_prefix`; nunca sobrescribe una
  versión con contenido distinto; misma entrada → mismo hash.
- **Monitorización:** `ops.recommender_runs` (nombre definitivo en T-02) con
  una fila por run: `run_id`, `model_version`, `data_date`, `gate_status`,
  métricas, conteos, tasa de skills desconocidas, señal de deriva (variación de
  distribución de skills/volumen frente a run anterior), tamaño/hash, coste
  estimado. La página muestra `model_version`/`data_date`; el workflow falla si
  falta el artefacto o si la frescura supera el límite (como hace ahora con
  `meta.json`).
- **Rollback:** comando/CLI o script documentado que republica una versión
  anterior desde la copia versionada y actualiza el puntero; probado offline
  con fixtures y documentado en `docs/RUNBOOK.md`.
- **CI:** tests offline en `databricks_notebooks/tests`, `bundle validate` y
  (si se acepta en T-13) workflow de tests; deploy dev/prod y run prod solo con
  el procedimiento y aprobación vigentes.

### 2.6 Interfaz pública y CLI

- **CLI:** `python databricks_notebooks/cv_recommender/cli.py` con `validate`,
  `match`, `eval`, `model info`, `rollback` (nombres finales T-02). Entrada de
  CV texto/ya extraído; salida legible/JSON; sin red en modo determinista;
  tests de privacidad/determinismo.
- **Página:** `docs/recommender/index.html` + módulos ES sin build; reutiliza
  el contrato de export (`docs/dashboard/README.md`) y el artefacto
  `recommender.json`; `pdf.js` vendoreado (versión/licencia en README) para
  PDF en local; el cálculo se hace con el mismo algoritmo que el core y se
  contrasta con fixtures dorados generados por Python; no hay llamadas de red
  con el CV ni analítica de terceros. El workflow `dashboard.yml` descarga
  `recommender.json` y lo valida antes de desplegar.
- **LLM opcional:** módulo separado, flag `--explain-llm` (desactivado por
  defecto), prompt/schema versionados propios (no reutiliza literalmente el
  prompt de extracción de la 013; reutiliza su patrón de contrato, cap y
  registro), redacción previa, citas a ofertas recuperadas, abstención;
  transporte inyectable para tests offline; cap por llamada y mensual; solo
  CLI en v1.

## 3. Fases didácticas (qué aprende la persona en cada bloque)

| Bloque | Tareas | Qué se construye | Qué se aprende / se defiende en entrevista |
|---|---|---|---|
| **A. Fundaciones** | T-01–T-04 | Decisiones de gobierno/contrato, taxonomía y extracción determinista, perfiles y representaciones | Diseño de contratos y privacidad antes de código; corpus/perfil/chunking; taxonomía y evaluación de cobertura; BM25 vs embeddings; reproducibilidad |
| **B. MLOps** | T-05–T-08 | Banco sintético, métricas, entrenamiento, MLflow/registry, gate, publicación, monitorización, rollback | Evaluación de retrieval sin etiquetas humanas; experiment tracking; model registry y aliases; promoción y fail-soft; drift y operación |
| **C. Producto** | T-09–T-12 | Core de retrieval/ranking/salarios, CLI local, página pública local-first, explicación LLM opcional | RAG aplicado a recomendación; inferencia en cliente; privacidad por diseño; paridad Python/JS; LLMOps con citas/cap |
| **D. Cierre** | T-13–T-15 | CI/docs/runbook/costs, prod con aprobación, comprobación real y convergencia | Entrega reproducible; coste real; operación; cierre verificable |

Cada tarea de `tasks.md` incluye una explicación didáctica ("qué haces y por
qué") y su evidencia; el orden de bloques tiene puntos de parada para revisar
`git log -p` (tras T-04, T-08, T-12 y T-15).

## 4. Alternativas consideradas y descartadas

- **Databricks Vector Search gestionado:** encaja en el vocabulario de
  entrevista, pero cobra por DBU y añade un servicio que el proyecto no
  necesita para un corpus de este tamaño; se usa un índice estático compacto y
  se documenta la equivalencia conceptual (ANN/HNSW ↔ índice en memoria).
- **Model Serving/endpoint 24/7:** ~0,75 €/h y riesgo de factura; además
  exigiría subir el CV o exponer credenciales al cliente. Se elige artefacto
  estático + inferencia local.
- **Embeddings de un modelo gestionado:** coste por token y dependencia
  externa; primero SVD/co-ocurrencia local. Si T-01 mide que la calidad no es
  suficiente y el coste es despreciable, se propone a la persona antes de
  cambiar.
- **LangChain/LlamaIndex/agentes:** añaden dependencias y cajas negras para una
  lógica de retrieval que queremos poder explicar y testear con stdlib.
- **Guardar CVs/perfiles en Delta para "feedback":** choca con privacidad
  local-first; queda fuera de alcance. Un futuro modelo con feedback real
  necesitaría su propia spec de gobernanza.
- **RAG sobre `description_clean`:** mejor evidencia textual potencial, pero
  es texto interno, aumenta tamaño/coste y riesgo de fuga; queda como posible
  pieza interna futura, no en el export público.

## 5. Riesgos y mitigaciones

| Riesgo | Probabilidad/impacto | Mitigación |
|---|---|---|
| Fuga de PII del CV (logs, repo, navegador, evidencia) | Media / Crítico | Local-first por diseño; redacción antes de cualquier salida; tests de no persistencia/red; revisión de `verifier` centrada en privacidad; CV sintéticos en fixtures |
| Fuga de `description_clean` o texto interno en artefacto público | Media / Alto | `OfferProfile` sin ese campo; validación de claves denylist; test que escanea artefacto/JSON; export público existente como contrato |
| Catálogo de skills parcial / cobertura baja | Alta / Medio | Mostrar cobertura y tasa de desconocidas; abstención; documentar límites; normalización de alias; no inventar skills |
| Evaluación sintética sobreajustada o poco representativa | Media / Medio | Banco ES/EN con casos negativos y OOD; holdout de skills; reportar métricas y limitaciones; no usar test para tunear |
| `numpy`/`mlflow` no disponibles en DBR o tests locales | Media / Medio | T-01 spike; core puro en stdlib; adaptador MLflow inyectable; alternativa versionada documentada si registry no está |
| Tamaño del artefacto degrada la página pública | Media / Medio | Presupuesto de tamaño (1–2 MB) en T-01/T-04; cuantización/recorte de vocabulario si hace falta; medir en T-11; validación en workflow |
| PDF en navegador (rendimiento/licencia) | Baja / Medio | `pdf.js` vendoreado con versión/licencia; fallback pegar texto; medir en T-11; PDF CLI fuera de v1 sin aprobación |
| Coste de runs o LLM se dispara | Baja / Alto | Techo 2 €; 0 ventanas SQL; sin serving pagado; LLM opcional con cap y off por defecto; anotar todo en `docs/costs.md`; parar si se roza el techo |
| Job semanal roza timeout o rompe otras tareas | Media / Medio | Tarea acotada tras gold/export; timeout; fail-soft; medir tiempo en dev; no tocar tareas existentes |
| Deriva/obsolescencia del modelo | Media / Medio | Monitorización semanal, frescura en `meta.json`, gate, rollback probado; revisar en run real |
| Scope creep hacia app con backend | Media / Medio | Fuera de alcance explícito; página estática sin auth; cambios de alcance requieren persona |

## 6. Presupuesto de coste (escenarios)

Base de cálculo actual: job clásico single-node `D4ds_v4` ~0,75 €/h (~0,24 € por
run de ~19 min); despertar del SQL warehouse 2X-Small ~0,43 €; presupuesto
mensual de suscripción 15 €/mes. La 017 no necesita SQL warehouse.

| Escenario | Coste |
|---|---|
| Desarrollo offline (tests, fixtures, edición) | **0 €** (sin runs ni red) |
| Runs de dev del job/bundle (entrenamiento + publicación + monitorización) | 1–2 runs acotados: ~0,24–0,55 € (medir; techo parcial 0,80 €) |
| Run de prod con aprobación explícita (si se aprueba) | ~0,25–0,35 € (medir; techo parcial 0,40 €) |
| Serving (página pública estática + CLI local) | **0 €** (sin Vector Search, sin Model Serving, sin endpoint) |
| LLM opcional (si se aprueba T-12) | 0 € por defecto; ≤ cap por llamada (propuesto ≤0,05 €) y cap mensual compartido ≤1 €/mes de la 013; factura real `[NO VERIFICADO]` |
| **Total** | **~0,5–0,9 € esperados; techo ≤ 2 €** |

Reglas: 0 ventanas de SQL warehouse; warehouse `STOPPED` antes y después de
cualquier comprobación; todo gasto se anota en `docs/costs.md` con motivo,
identificador y coste; cualquier amenaza de superar el techo se para y se pide
aprobación a la persona; deploy/run de prod requiere aprobación explícita.

## 7. Decisiones abiertas para T-01 (confirmar con la persona)

1. **Alcance de la interfaz:** página pública en v1 (recomendado) o solo CLI y
   dejar la página para después. La spec asume página en T-11 salvo indicación
   contraria.
2. **Capa LLM opcional:** incluirla al final (T-12), off por defecto
   (recomendado) o dejarla fuera y cerrar 017 sin ella.
3. **Embeddings:** SVD/co-ocurrencia en Python puro (recomendado); si T-01
   demuestra que `numpy` es imprescindible o la calidad insuficiente, proponer
   dependencia justificada / API gestionada con coste verificado antes de
   adoptarla.
4. **PDF en CLI:** PDF solo en navegador en v1 (recomendado); añadir dependencia
   Python para PDF en CLI solo si la persona lo pide.
5. **Umbral de cierre:** valores concretos de `recall@10`, `precision@5`,
   cobertura y abstención se fijan en T-05 tras medir la línea base (no se
   inventan al abrir); la persona revisa la propuesta en el punto de parada del
   bloque B.
6. **Fecha de demo/vídeo:** si se quiere vídeo de demo para portfolio, se
   decide en T-13/T-15; no bloquea la implementación.

## 8. `[NO VERIFICADO]` técnico al abrir

- Entorno: disponibilidad/versión de `mlflow` y `numpy` en DBR 17.3 y en el
  workspace; permisos de UC Model Registry/aliases; permisos de escritura y
  DDL de `ops.recommender_runs` desde el clúster del job; longitud de
  `REFERENCE` / `RUN_ID` en el job y timeout total con la nueva tarea.
- Datos: distribución real de skills/salarios y volumen de ofertas activas;
  tamaño real del artefacto con el vocabulario de `dim_skill_list`/gold;
  cobertura de skills de CVs sintéticos frente a datos reales.
- Producto: rendimiento y tamaño de `pdf.js` en Pages; si el contrato de
  `EXPORT_FILES`/validación de `dashboard.yml` admite el archivo nuevo sin
  romper la publicación; comportamiento de GitHub Pages con el artefacto.
- Coste: precio real del run incremental del job, del registry (si aplica) y
  de una eventual llamada LLM; facturas reales `[NO VERIFICADO]`.
