# Banco sintético, evaluación offline y umbrales — T-05 (spec 017)

- **Fecha:** 2026-12-27
- **Rama / worktree:** `spec/017-cv-recommender` · `talent-market-lens-017`
- **Alcance:** banco sintético etiquetado ES/EN sin PII, manifiesto versionado,
  artefacto fixture de evaluación válido contra el contrato de T-02, generador
  determinista de holdout de skills, `evaluate.py` (primitivas de métricas,
  evaluación offline acotada, informe JSON válido contra `schema.validate_eval_report`,
  umbrales versionados), `config/thresholds_v1.json`, CLI `eval` y tests offline.
  Sin retrieval/ranking/salario/reporte de T-09, sin MLflow/notebook/bundle ni
  cambios en tareas posteriores.
- **Coste:** **0 €**. Solo librería estándar + `pytest` en tests (`numpy` no es
  obligatorio y se prueba con imports de `numpy` bloqueados); sin red, sin CLI
  de Databricks, sin SQL warehouse, sin runtime Spark ni jobs/runs/deploy. No se
  tocó el workspace.
- **Saneado:** sin tokens, SAS, claves, rutas absolutas, correos reales, PII ni
  identificadores/hashes reales. Los CV son 100 % sintéticos (`cv-*.txt`), sin
  nombres, empresas, contacto, URLs ni documentos; el artefacto fixture es
  sintético (`synth-offer-*`), sin `description_clean` ni texto libre.

## 1. Fuentes y alcance

- `docs/constitution.md`: stack simple (stdlib; `numpy` opcional ya aprobado en
  T-01), lógica en módulos comprobables, tests por cambio funcional,
  identificadores/comentarios en inglés y mensajes dirigidos al usuario en
  español.
- `specs/017-CV-Recommender/spec.md`: RF-7 y criterio de aceptación 1 (banco
  sintético etiquetado ES/EN sin PII con casos sin señal, evaluación offline
  reproducible con `recall@k`, `precision@k`, `MRR`/`nDCG`, cobertura y
  abstención; umbrales versionados y `eval` distinto de cero si no se cumplen).
- `specs/017-CV-Recommender/plan.md`: §2.4 (evaluación offline y gate), §2.3
  (vocabulario BM25 público cerrado y embeddings skill/rol), §5 (riesgo de
  evaluación sintética sobreajustada) y §7 decisión 5 (umbrales fijados en T-05
  tras medir la línea base).
- `specs/017-CV-Recommender/tasks.md`: bloque T-05.
- `evidence/t03-extraction.md` §7, §11–§12: definición de `unknown_rate`,
  límites de prosa natural (`Go` al inicio de frase, `R+D`/`R + D`/`R and D`,
  `Java Script`) y traspaso del banco etiquetado a `fixtures/synthetic_cvs/`.
- `evidence/t04-features.md`: `OfferProfile` de 10 campos, tokens BM25
  (skills canónicas + `role:`/`seniority:`/`country:`/`work_mode:`),
  `build_model_sections`, fixture de 16 ofertas sintéticas y artefacto canónico.
- Código existente reutilizado sin modificar: `schema.py`, `contract.py`,
  `taxonomy.py`, `extract.py`, `features.py`, `embedding.py`,
  `config/contract_v1.json`, `config/features_v1.json`,
  `fixtures/offers/synthetic_offers.json` y `fixtures/valid/recommender.json`
  (plantilla de pesos para el fixture de evaluación).

**Restricciones respetadas:** no se modificaron `tasks.md`, `convergence.md`,
`evidence.md`, `spec.md`, `plan.md`, `AGENTS.md`, `docs/**`, `schema.py`,
`contract.py`, `features.py`, `embedding.py`, `extract.py`, `taxonomy.py` ni
sus configs/tests; no se añadieron dependencias; no hubo `git add`, commit,
push, merge ni tag. Todos los ficheros nuevos son UTF-8 sin BOM, LF y con salto
final (el artefacto fixture canónico es una sola línea sin salto final). No se
usó red, CLI de Databricks, SQL warehouse ni Spark.

## 2. Ficheros, API, configuración y versiones

| Ruta | Contenido |
|---|---|
| `databricks_notebooks/cv_recommender/evaluate.py` | Paquete puro stdlib (1 362 líneas, 55 360 bytes): umbrales estrictos, banco sintético, primitivas de métricas, holdout, reconstrucción de ofertas del artefacto, scoring acotado, evaluación y reporte. |
| `databricks_notebooks/cv_recommender/config/thresholds_v1.json` | Config versionada de umbrales (829 bytes, 43 líneas): `thresholds_version="thresholds_v1"`, `metric_bounds` de 8 métricas y bloque `baseline` medido. |
| `databricks_notebooks/cv_recommender/fixtures/synthetic_cvs/manifest.json` | Manifiesto versionado del banco (7 917 bytes, 356 líneas): `bank_version="synthetic_cvs_v1"`, `holdout_seed=20261227` y 19 casos etiquetados. |
| `databricks_notebooks/cv_recommender/fixtures/synthetic_cvs/cv-*.txt` | 19 CV sintéticos ES/EN (6 324 bytes en total): 15 `signal`, 2 `ood`, 2 `no_signal`. |
| `databricks_notebooks/cv_recommender/fixtures/synthetic_cvs/artifact_fixture.json` | Artefacto fixture de evaluación canónico (21 234 bytes, 1 línea, < 2 MiB) generado desde las 16 ofertas sintéticas con T-04. |
| `databricks_notebooks/cv_recommender/cli.py` | Añade el subcomando `eval` (329 líneas en total); `validate` y `convergence` se mantienen sin cambios funcionales. |
| `databricks_notebooks/tests/test_cv_recommender_eval.py` | 28 tests offline (60 271 bytes, 1 438 líneas); todos los nombres incluyen `metrics`, `threshold`, `synthetic` o `holdout`. |
| `specs/017-CV-Recommender/evidence/t05-eval.md` | Esta evidencia. |

**Constantes/versiones:** `evaluate.THRESHOLDS_VERSION="thresholds_v1"`,
`evaluate.THRESHOLDS_CONFIG_FILENAME="thresholds_v1.json"`,
`evaluate.BANK_MANIFEST_FILENAME="manifest.json"`,
`evaluate.BANK_VERSION="synthetic_cvs_v1"`, `HOLDOUT_SEED=20261227` en el
manifiesto, `RECALL_K=10`, `PRECISION_K=5`, `NDCG_K=10`,
`REPORT_METRIC_DIGITS=6`, `SCORE_DIGITS=12`. El banco y el artefacto declaran
`taxonomy_version="v1"` y el artefacto `thresholds_version="thresholds_v1"`
(coherente con la config). El artefacto no incluye `features_version` (fuera
del allowlist de T-02).

**API pública de `evaluate.py`:**

- `EvaluationError(ValueError)` con mensajes legibles en español.
- **Umbrales:** `validate_thresholds_config(payload, source="thresholds_v1.json")
  -> list[str]`, `load_thresholds_config(config_dir=None) -> dict` (JSON
  estricto: rechaza claves duplicadas y NaN/Infinity),
  `get_default_thresholds_config() -> dict` (copia independiente del config del
  paquete), `check_thresholds(metrics, thresholds_config) -> list[str]`.
- **Banco sintético:** `BankCase`, `SyntheticBank`,
  `validate_bank_manifest(payload, source="manifest.json") -> list[str]`,
  `load_bank(bank_dir) -> SyntheticBank` (solo abre `manifest.json` y los CV
  listados; ignora cualquier otro fichero del directorio, incluido
  `artifact_fixture.json`).
- **Primitivas de métricas:** `recall_at_k(ranked_ids, relevant_ids, k)`,
  `precision_at_k(ranked_ids, relevant_ids, k)`,
  `reciprocal_rank(ranked_ids, relevant_ids)`,
  `mean_reciprocal_rank(rankings)` (alias `mrr`),
  `ndcg_at_k(ranked_ids, relevance, k)`.
- **Holdout:** `generate_skill_holdout(offers, taxonomy, seed) -> list[dict]`
  con claves `job_id`, `query_skills`, `hidden_skills`.
- **Artefacto/scoring acotado:** `offer_profiles_from_artifact(artifact) ->
  list[OfferProfile]` (ordenado por `job_id`, reconstruido desde
  `model.offer_index` + `model.skill_vocab`) y `rank_offers(artifact,
  query_skills, taxonomy) -> list[dict]` (entradas `job_id`, `score`,
  `bm25_score`, `vector_similarity`).
- **Evaluación:** `build_report(artifact=..., bank_version=...,
  thresholds_version=..., metrics=..., thresholds=None) -> dict` (valida contra
  `schema.validate_eval_report`), `evaluate_bank(bank, artifact, taxonomy,
  thresholds=None) -> EvaluationOutcome(report, details)`,
  `evaluate(bank, artifact, taxonomy, thresholds=None) -> dict` (solo el
  reporte). El núcleo recibe objetos en memoria y la taxonomía explícita; solo
  `load_bank`/`load_thresholds_config` tocan disco; no importa `numpy`, Spark,
  `ai_extraction`, `Prepare_Gold`, `embedding` ni red.

**CLI `eval`:**

```text
python databricks_notebooks/cv_recommender/cli.py eval \
  --bank <directorio del banco> --artifact <recommender.json> \
  [--thresholds <thresholds.json>] [--require-thresholds] [--report <report.json>]
```

- Sin `--thresholds` usa `config/thresholds_v1.json` del paquete.
- Valida la config del contrato, los umbrales, el banco y el artefacto contra
  `contract.validate_artifact` (incluido hash y presupuesto de tamaño) antes de
  evaluar; si `--report`, escribe el informe JSON validado contra
  `schema.validate_eval_report` (determinista, UTF-8, LF).
- Códigos de salida: **0** evaluación válida y umbrales cumplidos (o evaluación
  válida sin `--require-thresholds`, aunque los umbrales no se cumplan);
  **1** con `--require-thresholds` y umbrales no cumplidos (imprime fallos);
  **2** evaluación imposible (rutas ilegibles, JSON inválido, configuración de
  contrato/umbrales inválida, banco inválido o incoherente con la extracción,
  artefacto inválido contra el contrato, `thresholds_version` o
  `taxonomy_version` incoherentes). Mensajes de usuario en español; sin red.

## 3. Reglas exactas de evaluación

### 3.1 Relevancia

- **Casos `signal` del banco (15 consultas):** relevancia graduada por oferta:
  `2` si `offer.role_category == expected_role` y
  `offer.country == expected_country`; `1` si coincide el rol pero no el país
  (o el país no coincide); `0` en otro caso. La relevancia binaria para
  `recall`/`precision`/`MRR` es `grado > 0` (coincidencia de rol). Debe existir
  al menos una oferta relevante o la evaluación falla (`banco inválido`).
- **Holdout (15 consultas):** la única oferta relevante es la oferta origen
  (`relevance = {job_id: 1}`).
- **Conjunto de consultas de recuperación:** 15 casos `signal` + 15 consultas
  holdout = **30 consultas** con el mismo peso (media aritmética). Los casos
  `ood`/`no_signal` no entran en las métricas de recuperación (se abstienen).

### 3.2 Métricas del reporte

Todas las métricas se redondean a 6 decimales en el reporte y los umbrales se
comparan contra esos valores redondeados. Los empates de puntuación se rompen
por `job_id` ascendente; `ranked_ids` contiene las 16 ofertas ordenadas.

- `recall_at_10`: media sobre las 30 consultas de
  `|relevantes ∩ top10| / |relevantes|` (0.0 si no hay relevantes).
- `precision_at_5`: media sobre las 30 consultas de
  `|relevantes ∩ top5| / 5` (el denominador es siempre 5 aunque el ranking
  tenga menos elementos).
- `mrr`: media sobre las 30 consultas de `1 / posición` de la primera oferta
  relevante en el ranking completo (0.0 si no aparece).
- `ndcg_at_10`: media sobre las 30 consultas de `DCG@10 / IDCG@10` con
  relevancia graduada y ganancia exponencial `2**grado - 1`; `DCG@10 =
  Σ_{r=1..10} ganancia(oferta_r) / log2(r+1)`; el ranking ideal ordena las
  ofertas con grado > 0 por grado descendente y `job_id` ascendente como
  desempate determinista, truncado a 10; 0.0 si `IDCG == 0`.
- `skill_coverage`: cobertura **agrupada (micro)** de las skills de consulta
  sobre el vocabulario indexable del modelo: para cada consulta de
  recuperación (30), sus skills canónicas (extraídas para `signal`, visibles
  para holdout); numerador = suma de skills presentes en el conjunto indexable
  (`name` de `model.skill_vocab` cuyo token existe en `model.bm25.idf`);
  denominador = total de skills de consulta. Si el denominador es 0, 0.0.
  Línea base: **185 / 210 = 0.880952** (40 skills indexables en el corpus
  fixture).
- `unknown_skill_rate`: tasa **agrupada (micro)** sobre los 19 casos del banco:
  `Σ unknown_count / Σ candidate_count` de `extract_cv` (0.0 si no hay
  candidatos). Línea base: **6 / 165 = 0.036364** (solo los 2 casos OOD tienen
  desconocidos; los `signal` tienen 0 y los `no_signal` 0 candidatos).
- `abstention_accuracy`: fracción de los 19 casos del banco en que la
  abstención predicha coincide con `expect_abstention`. La predicción se
  abstiene si y solo si `extract_cv` no extrae ninguna skill canónica; por
  tanto no depende del artefacto. Línea base: **19 / 19 = 1.0** (4 abstenciones
  correctas: 2 `ood` + 2 `no_signal`; 15 `signal` no se abstienen). Se expone
  además `abstention_rate` solo en `details` (4/19 = 0.210526): el evaluador
  reporta `abstention_accuracy` en `metrics` (clave permitida por
  `schema.EVAL_ALLOWED_METRICS`) y el validador estricto de umbrales exige
  exactamente las métricas que el evaluador emite, por lo que rechaza
  `abstention_rate` con un mensaje claro.
- `determinism_ok`: se evalúa dos veces la misma entrada (banco + artefacto +
  taxonomía + umbrales) y se compara la serialización JSON canónica de métricas,
  rankings y detalles; `true` si son idénticos byte a byte. Línea base: `true`.

`details` (fuera del `EvalReport`, solo en memoria/API/tests) incluye conteos
(`cases_total=19`, `cases_signal=15`, `cases_ood=2`, `cases_no_signal=2`,
`signal_queries=15`, `holdout_queries=15`, `retrieval_queries=30`),
`abstention`, `unknown`, `skill_coverage`, registros por caso (skills
esperadas/extraídas canónicas y conteos, **nunca el texto del CV**), rankings y
métricas por consulta, resumen de holdout y `determinism`. El reporte JSON solo
contiene las claves raíz obligatorias y las 8 métricas permitidas.

### 3.3 Scoring acotado (no es T-09)

- Las ofertas se reconstruyen desde `model.offer_index` y `model.skill_vocab`:
  `skill_ids` se resuelven a nombres canónicos ordenados por id de vocabulario
  (orden de taxonomía), se validan campos con `schema.validate_offer_profile` y
  se ordenan por `job_id`; los tokens del documento se obtienen con
  `features.offer_tokens(profile)` (skills canónicas + `role:`, `seniority:`,
  `country:`, `work_mode:`), coherentes con T-04 y sin `title`,
  `company_name`, `description_clean` ni texto libre.
- **BM25:** `features.bm25_score(query_skills, offer_tokens,
  model.bm25)` con la consulta = skills extraídas/visibles; componente acotada
  `bm25 / (1 + bm25)` en `[0, 1)` (0 si BM25 = 0).
- **Vectorial:** vector de consulta = centroide de `model.embeddings.skill` de
  las skills de consulta presentes en `skill_vocab`; vector de oferta =
  centroide de los vectores de skill de la oferta más el vector de rol
  (`model.embeddings.role` en la posición de `model.role_vocab`); similitud
  coseno acotada a `[-1, 1]` y componente `max(0, coseno)`. Si un vector es
  nulo o la consulta no tiene skills en el vocabulario, componente 0.
- **Puntuación:** `w_bm25 * componente_bm25 + w_vector * componente_vector`,
  con los pesos `model.ranking_weights.bm25` y `.vector` del artefacto (fixture
  `0.6` y `0.4`; se validan finitos, >= 0 y no ambos 0). Redondeo a 12
  decimales; orden `(-score, job_id)`.
- **Queda para T-09:** `retrieval.py`/`ranking.py`/`salary.py`/`report.py`,
  fusión híbrida configurable (p. ej. RRF/suma normalizada), filtros duros de
  metadatos, `config/ranking_v1.json` y pesos de reranking completos, rango
  salarial con `n`/cobertura y abstención, informe top-5 con evidencia y enlace.
  Aquí solo existe la consulta/puntuación mínima acotada y documentada para
  poder medir y fijar umbrales sin adelantar T-09.

### 3.4 Generador de holdout de skills

- Entrada: ofertas (perfiles o registros del corpus reconstruido desde el
  artefacto; en el fixture son las 16 ofertas sintéticas), `taxonomy`
  explícita y `seed` entero >= 0. El manifiesto versiona
  `holdout_seed = 20261227`.
- Procesa las ofertas ordenadas por `job_id` (independiente del orden de
  entrada) con un `random.Random(seed)` **local** (nunca `hash()` de Python ni
  el RNG global; se comprueba en tests que el estado global no se altera y que
  el resultado no cambia tras sembrar el RNG global).
- Por cada oferta con al menos 2 skills canónicas (15 de las 16; la oferta
  `synth-offer-16` sin skills se omite): `hide_count = max(1, n // 3)` skills
  ocultas elegidas con `rng.sample` sobre la lista ordenada de skills del
  perfil; skills ocultas y visibles se devuelven en orden de taxonomía. En el
  fixture: 13 consultas ocultan 2 skills y 2 consultas (ofertas de 5 skills)
  ocultan 1 -> **15 consultas holdout, 28 skills ocultas**.
- **Expectativa principal:** la oferta origen es la única relevante y debe
  recuperarse con las skills visibles (métricas de recuperación). **Diagnóstico
  adicional (no métrica de reporte):** `hidden_skill_recovery_at_5` = fracción
  media de skills ocultas presentes en la unión de skills de las 5 primeras
  ofertas recuperadas; `origin_top_1` y `origin_in_top_10` en `details.holdout`.
  Línea base: origen en top-1 **15/15**, en top-10 **15/15**, recuperación de
  skills ocultas en top-5 **1.0**.
- Digest SHA-256 de las 15 consultas canónicas con semilla 20261227:
  `5cbe05ccdf9c6e68c37870d5c14cbd144e99bd0b2e8debbebdb5bf407113b3e1`
  (fijado en tests para detectar cambios de semilla/algoritmo; un cambio
  requiere revisar banco/umbrales).

## 4. Banco sintético y artefacto fixture

### 4.1 Banco (`fixtures/synthetic_cvs/`)

- `manifest.json`: claves raíz cerradas `bank_version` (`"synthetic_cvs_v1"`),
  `holdout_seed` (`20261227`) y `cases`; por caso claves cerradas `case_id`,
  `file`, `language`, `kind`, `expected_role`, `expected_skills`,
  `expected_country`, `expect_abstention`. Validación estricta en
  `validate_bank_manifest`: nombre de fichero relativo seguro `<nombre>.txt`
  (regex `^[a-z0-9][a-z0-9_-]*\.txt$`, rechaza rutas y traversal), idioma
  `es`/`en`, `kind` en `signal`/`ood`/`no_signal`, reglas coherentes
  (`signal` -> `expect_abstention=false`, rol en los 7 roles de fixture, país no
  nulo, skills esperadas no vacías; `ood`/`no_signal` -> abstención `true`,
  rol/país `null`, skills esperadas vacías), sin `case_id`/fichero duplicados.
  El loader solo lee los CV listados en el manifiesto (el artefacto fixture y
  cualquier fichero no listado se ignoran).
- **19 casos**: 15 `signal` (ES 7 / EN 8), 2 `ood` (ES/EN) y 2 `no_signal`
  (ES/EN); en total ES 9 / EN 10. Roles de los `signal`: Data Engineer 3,
  Analytics Engineer 2, Data Analyst & BI 2, Data (Other) 2, Data Scientist 2,
  Machine Learning & AI 2, Other 2 (cubre los 7 roles de las ofertas fixture).
  Países esperados: Spain 7, United States 3, Netherlands 2, Ireland 2,
  Switzerland 1 (cubre los 5 países no nulos de las ofertas fixture). 145
  skills canónicas esperadas en total (diversas categorías: lenguajes, cloud,
  datos/IA, BI, métodos, soft skills e idiomas).
- **Coherencia de etiquetas:** verificación determinista con `extract_cv`:
  en los 19 casos el conjunto de skills extraídas coincide exactamente con
  `expected_skills`; el idioma detectado coincide con `language`; los 15
  `signal` tienen `unknown_count=0`/`unknown_rate=0.0` y no se abstienen; los 2
  `ood` no extraen skills y tienen `unknown_count=3`/`candidate_count=3`
  (`unknown_rate=1.0`: `COBOL`, `Kafka`, `Haskell`); los 2 `no_signal` no
  extraen skills y tienen `candidate_count=0`/`unknown_rate=0.0`. El banco evita
  los límites de prosa de `evidence/t03-extraction.md` §12 (sin `Go` al inicio
  de frase, sin `R+D`/`R + D`/`R and D`, sin `Java Script`, sin nombres
  propios/empresas a media frase).
- **Sin PII:** ningún CV contiene correos, teléfonos, URLs, documentos, nombres
  ni empresas; `redact_pii(texto) == texto` en los 19 ficheros, sin `@`, sin
  `http(s)://`/`www.`, sin secuencias de 9 dígitos ni patrones de teléfono/DNI,
  sin rutas locales; el manifiesto pasa `features.scan_forbidden_content` y no
  contiene texto de CV.

### 4.2 Artefacto fixture (`fixtures/synthetic_cvs/artifact_fixture.json`)

- Generado desde `fixtures/offers/synthetic_offers.json` (16 ofertas) con
  `features.build_offer_profiles` + `embedding.build_model_sections(...,
  backend="pure", ranking_weights={"version": "ranking_v1", "bm25": 0.6,
  "vector": 0.4})` y `features.load_features_config` (BM25 `k1=1.5`, `b=0.75`;
  embeddings `dim=4`, `seed=42`, `scale=1000`).
- Metadatos: `schema_version=1`, `model_version="v20261216-1a2b3c4d"`,
  `data_date="2026-12-16"`, `trained_at="2026-12-16T02:30:00Z"`,
  `git_commit="1a2b3c4"`, `taxonomy_version="v1"`,
  `ranking_version="ranking_v1"`, `thresholds_version="thresholds_v1"`,
  `embedding_dim=4`, `seed=42`, `gate_status="challenger"`; `gate_metrics` con
  las cifras numéricas de la línea base (`recall_at_10`, `precision_at_5`,
  `mrr`, `ndcg_at_10`, `skill_coverage`, `abstention_accuracy`).
- `model`: `skill_vocab` (95 skills), `skill_aliases`, `role_vocab` (7 roles),
  `country_vocab`, `work_mode_vocab`, `seniority_vocab`, `embeddings`
  (`skill` 95×4, `role` 7×4 enteros), `bm25` (`idf`, `doc_freq`, `avg_len`,
  `k1`, `b`), `ranking_weights` y `offer_index` (16 ofertas con `job_id`,
  `role_category`, `skill_ids` y campos opcionales; sin `source_scraper`,
  `description_clean`, `title`, `company_name`, `job_url` ni texto libre).
- Archivo escrito como bytes JSON canónicos (`sort_keys`, sin espacios,
  `allow_nan=False`, una línea sin salto final): **21 234 bytes** (< 2 097 152),
  `content_sha256 =
  8dc140cd5dc368496e017641d05ace2e063d86594674f56849c37dddbadfb86f`.
  `contract.validate_artifact` devuelve `[]` (con `raw_bytes` y fecha
  2026-12-27), `features.scan_forbidden_content` devuelve `[]` y no contiene
  marcadores señuelo (`SYNTHETIC INTERNAL TEXT`, `description_clean`,
  `source_scraper`, `company_name`, `job_url`). Reconstruirlo en el test desde
  las ofertas fixture con `build_model_sections(..., backend="pure")` produce un
  `model` canónicamente idéntico y el mismo `content_sha256` (reproducible sin
  `numpy`).

## 5. Umbrales y línea base medida

`config/thresholds_v1.json` declara:

- Claves raíz cerradas: `thresholds_version` (único soportado
  `"thresholds_v1"`), `metric_bounds` y `baseline`.
- `metric_bounds` exige exactamente las 8 métricas que emite el evaluador
  (`THRESHOLD_METRIC_KEYS`): las 6 obligatorias de `EvalReport`,
  `abstention_accuracy` y `determinism_ok`; solo admite claves de
  `EVAL_ALLOWED_METRICS` y rechaza con mensaje claro cualquier métrica no
  emitida, en particular `abstention_rate` (el esquema `EvalReport` la admite
  como alternativa, pero el evaluador reporta `abstention_accuracy`). Reglas:
  métricas numéricas con `min`/`max` (nunca `equals`), números finitos en
  `[0, 1]`, `min <= max`, regla no vacía y sin claves desconocidas;
  `determinism_ok` solo admite `equals` booleano y debe exigir `true` (rechaza
  `false` por incoherente).
- `baseline`: claves cerradas `bank_version`, `model_version` (formato
  `vYYYYMMDD-xxxxxxxx`) y `metrics`; las métricas deben ser exactamente las
  mismas 8 claves emitidas que `metric_bounds` (se rechaza igualmente
  `abstention_rate` u otra no emitida), con los mismos tipos/rangos, y la línea
  base debe **cumplir** los umbrales declarados (regla de coherencia
  validada).
- Cargador estricto (`load_thresholds_config`): JSON con `loads_strict`
  (rechaza claves duplicadas y `NaN`/`Infinity`), rechaza fichero ausente, JSON
  inválido y cualquier hallazgo del validador con `EvaluationError`.

**Línea base exacta** (banco `synthetic_cvs_v1` + artefacto fixture, medida una
vez con la evaluación offline; sin tunear umbrales contra los tests):

| Métrica | Línea base medida | Conteo / detalle | Umbral v1 | Margen |
|---|---|---|---|---|
| `recall_at_10` | **0.983333** | media de 30 consultas (15 banco + 15 holdout) | `min 0.85` | -0.133333 |
| `precision_at_5` | **0.293333** | media de 30 consultas | `min 0.22` | -0.073333 |
| `mrr` | **1.0** | media de 30 consultas | `min 0.85` | -0.15 |
| `ndcg_at_10` | **0.944933** | media de 30 consultas (relevancia graduada 2/1) | `min 0.80` | -0.144933 |
| `skill_coverage` | **0.880952** | 185 / 210 skills de consulta; 40 skills indexables | `min 0.80` | -0.080952 |
| `unknown_skill_rate` | **0.036364** | 6 / 165 tokens candidatos (19 casos) | `max 0.08` | +0.043636 |
| `abstention_accuracy` | **1.0** | 19 / 19; 4 abstenciones correctas (2 OOD + 2 sin señal) | `min 0.90` | -0.10 (tolera 1 error de 19: 18/19 = 0.947 >= 0.90) |
| `determinism_ok` | **true** | 2 ejecuciones idénticas byte a byte | `equals true` | exacto |

Decisiones de umbral: los mínimos de recuperación/cobertura quedan por debajo
de la línea base con margen explícito (0.07–0.15) para no ser frágiles ante
reentrenamientos o cambios menores de corpus; `unknown_skill_rate` se limita a
`0.08` (más del doble de la línea base 0.036364); `abstention_accuracy` exige
`0.90` (la regla de abstención es determinista y la línea base es 1.0, pero se
tolera un fallo de 19 casos); `determinism_ok` exige `true` de forma exacta. La
línea base queda registrada en el propio JSON validado y el test comprueba que
la config y la medición del fixture coinciden. Cualquier cambio de banco,
artefacto o métricas debe revisar y versionar los umbrales, no relajarlos para
hacer pasar un test.

## 6. Comandos y resultados

| Comando | Resultado literal |
|---|---|
| `python -m pytest databricks_notebooks/tests/test_cv_recommender_eval.py -q -k "metrics or threshold or synthetic or holdout"` | **28 passed** (selecciona los 28 tests del fichero) |
| `python -m pytest databricks_notebooks/tests/test_cv_recommender_eval.py -q` | **28 passed** |
| `python -m pytest databricks_notebooks/tests/test_cv_recommender_contract.py databricks_notebooks/tests/test_cv_recommender_extraction.py databricks_notebooks/tests/test_cv_recommender_features.py -q` | **93 passed** (41 contract + 27 extraction + 25 features) |
| `python databricks_notebooks/cv_recommender/cli.py eval --bank databricks_notebooks/cv_recommender/fixtures/synthetic_cvs --artifact databricks_notebooks/cv_recommender/fixtures/synthetic_cvs/artifact_fixture.json --require-thresholds` | rc=**0**; imprime `Evaluación válida: ... 30 consultas de recuperación (15 de banco + 15 holdout), 19 casos de abstención; umbrales cumplidos.` y métricas de la línea base |
| `python databricks_notebooks/cv_recommender/cli.py eval ... --thresholds <umbrales endurecidos temporales: recall_at_10 y precision_at_5 min=1.0> --require-thresholds` | rc=**1**; imprime `umbrales no cumplidos (2 fallo(s)).` con `precision_at_5=0.293333 < mínimo 1` y `recall_at_10=0.983333 < mínimo 1` |
| `python databricks_notebooks/cv_recommender/cli.py validate --config-dir databricks_notebooks/cv_recommender` | rc=**0**; `Contrato válido: ... 1 fixture(s) o artefacto(s) validado(s).` |
| `python databricks_notebooks/cv_recommender/cli.py convergence --check specs/017-CV-Recommender/convergence.md` | rc=**0**; `Matriz de convergencia válida: 16 RF (En curso=1, Pendiente=13, Verde=2).` |
| `git diff --check` | rc=0, sin errores de whitespace |
| `git status --short` | solo `cli.py` modificado y los ficheros nuevos de T-05 (`evaluate.py`, `config/thresholds_v1.json`, `fixtures/synthetic_cvs/`, `test_cv_recommender_eval.py`) más esta evidencia; sin `git add`/commit |

Cobertura de los 28 tests (todos los nombres incluyen `metrics`, `threshold`,
`synthetic` o `holdout`; sin `skip`/`xfail`):

- `metrics`: primitivas con casos a mano (`recall@k`, `precision@k`,
  `reciprocal_rank`/`MRR`, `nDCG@k` binaria y graduada, casos límite y
  validación), agregación por consulta (15 banco + 15 holdout = 30), reporte
  conforme a `schema.validate_eval_report` con las 8 métricas permitidas y línea
  base, determinismo interno y entre procesos con `PYTHONHASHSEED=1` vs
  `987654321`, núcleo offline con disco/red bloqueados y CLI sin `numpy`
  (import bloqueado), chequeo AST de imports prohibidos que incluye
  `from cv_recommender import X` y submódulos anidados, ranking acotado y
  desempate por `job_id`.
- `threshold`: config v1 y línea base registrada, validación estricta de
  claves/tipos/versión/rangos/reglas incoherentes y coherencia de la línea base,
  rechazo de una métrica no emitida (`abstention_rate`) en `metric_bounds` y/o
  `baseline` (validador, `check_thresholds`, `evaluate_bank` y CLI rc=2), carga
  con JSON inválido/claves duplicadas, `check_thresholds`/`build_report` con y
  sin umbrales, `thresholds_version`/`taxonomy_version` incoherentes, CLI
  `eval` rc=0 con el fixture, rc=1 con umbrales endurecidos y con artefacto
  degradado (y 0 sin `--require-thresholds`), rc=2 en entradas imposibles
  (rutas, JSON, contrato, umbrales —incluido `abstention_rate`—, banco
  incoherente, versiones), informe `--report` validable y determinista byte a
  byte.
- `synthetic`: manifiesto y conteos (19 casos, ES/EN, 7 roles, 5 países), sin
  PII (`redact_pii` y patrones), etiquetas coherentes con `extract_cv`,
  validación del manifiesto y del loader (solo ficheros listados, ficheros
  ausentes/vacíos), abstención y `unknown_rate`, artefacto fixture válido contra
  el contrato y reproducible con T-04 (backend puro), evaluación degradada
  detectada por los umbrales.
- `holdout`: generador determinista con semilla local (mismo resultado entre
  órdenes de entrada y tras alterar el RNG global; no altera el RNG global;
  semilla distinta cambia la selección; digest fijado; validaciones de semilla,
  taxonomía, skills fuera de catálogo y duplicados), consultas del fixture
  (15, `hide_count = max(1, n // 3)`, skills en orden de taxonomía, origen
  omitido sin skills), expectativa de origen recuperado (top-1 15/15, top-10
  15/15, recuperación de skills ocultas en top-5 1.0) y agregación con el
  banco.

**Coste:** **0 €**; 0 ventanas SQL; 0 runs/jobs/deploy; warehouse no usado; sin
red.

## 7. Traspasos a tareas posteriores

- **T-06 (métricas del run/MLflow):** usar `evaluate.evaluate_bank(...).report`
  como `eval_report.json` y sus métricas para `mlflow.log_metrics`; el detalle
  (`details`) no debe loguearse con texto de CV (no lo contiene) ni añadirse al
  `EvalReport`; `build_report`/`evaluate` no tocan disco/red y aceptan objetos en
  memoria; pasar taxonomía explícita cargada una vez.
- **T-07 (artefacto real):** construir el artefacto con las claves del allowlist
  de T-02 (sin `features_version`), `taxonomy_version="v1"` (coherente con
  `taxonomy.taxonomy_version`), `thresholds_version="thresholds_v1"`,
  `ranking_weights` con `bm25`/`vector` numéricos y `offer_index` con
  `role_category` en todas las ofertas; el evaluador exige `role_category`,
  `role_vocab` que cubra los roles de las ofertas, `embeddings.skill` alineado
  con `skill_vocab` y `embeddings.role` con `role_vocab`. Si el artefacto real
  se evalúa contra este banco, revisar que cubra los 7 roles de fixture o
  versionar banco/umbrales; `numpy` en DBR 17.3 sigue `[NO VERIFICADO]` (la
  evaluación no lo necesita).
- **T-08 (monitorización/drift):** `report["metrics"]` es la fuente de métricas;
  `details` aporta conteos (`cases_*`, `retrieval_queries`, `unknown`,
  `skill_coverage`, `holdout`) para filas `ops.recommender_runs` y señales de
  deriva; la tasa de skills desconocidas del banco es `unknown_skill_rate` y
  conviene compararla con la del corpus real (fuera de T-05).
- **T-09 (retrieval/ranking/salario/reporte reales — NO implementados aquí):**
  sustituir el scoring acotado (`rank_offers`) por el núcleo híbrido
  configurable, filtros duros de país/modalidad/seniority, RRF/reranking con
  `config/ranking_v1.json`, rango salarial con cobertura/abstención e informe
  top-5. Mantener `recall_at_10`, `precision_at_5`, `mrr`, `ndcg_at_10` y la
  definición de relevancia/agregación (o versionarlas con la config); el
  evaluador de T-05 puede reutilizarse cambiando `rank_offers` por la función
  del core.
- **T-11 (paridad JS):** si la página replica métricas o el holdout, replicar
  las fórmulas (ganancia `2**grado - 1`, `log2(r+1)`, desempate por `job_id`,
  `max(0, coseno)`, `bm25/(1+bm25)`), el redondeo a 6/12 decimales y la
  selección determinista con `holdout_seed` versionado; los CV/etiquetas del
  banco sirven de fixtures dorados sin PII.
- **T-13 (docs/CI):** documentar el comando `cli.py eval`, el contrato de
  `thresholds_v1.json`, `manifest.json` y `artifact_fixture.json`, y añadir la
  suite `test_cv_recommender_eval.py` (28 tests, segundos con subprocesos) al
  CI offline; no requiere `numpy`, Spark ni red.

## 8. `[NO VERIFICADO]` y procedimiento

- **Cobertura y métricas con el export real (`gold/web_export`/`pbi_export`)
  sin SQL warehouse:** `[NO VERIFICADO]` en T-05 (solo banco sintético y
  artefacto fixture). Procedimiento: tras T-07, descargar los Parquet del export
  con la SAS de solo lectura o ejecutar el notebook en el clúster del job,
  construir el artefacto candidato y evaluarlo offline con
  `cli.py eval --bank ... --artifact <artefacto real> --require-thresholds`;
  registrar métricas, conteos y `data_date` en evidencia sin PII. No usar el SQL
  warehouse (`warehouse STOPPED` antes/después).
- **Calibración definitiva de umbrales sobre datos reales:** `[NO VERIFICADO]`;
  la línea base medida aquí es del fixture sintético y debe revisarse con el
  artefacto real y el banco versionado en T-07/T-08 sin tocar los tests para
  ajustar cifras.
- **Disponibilidad de `numpy` en DBR 17.3:** `[NO VERIFICADO]` (T-07). T-05 no
  depende de `numpy`: la evaluación y la CLI se probaron con imports de `numpy`
  bloqueados y el artefacto fixture se genera con `embedding` backend `pure`;
  si `numpy` no está en el runtime, el camino puro sigue siendo válido.
- **Gate real con champion previo y rollback:** `[NO VERIFICADO]` (T-07/T-08);
  T-05 solo fija umbrales y la evaluación que consumirá el gate.
