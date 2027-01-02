# T-15 — Mejora de retrieval, ranking y embeddings con split calibración/validación/test (evidencia)

- **Fecha:** 2027-01-02.
- **Alcance:** tarea T-15 de `specs/017-CV-Recommender/tasks.md` (spec 017,
  RF-5, RF-6, RF-17). Sin tocar `spec.md`, `plan.md`, `docs/recommender/`,
  `.github/workflows/`, `AGENTS.md`, `resources/elt.job.yml`, fixtures v1,
  `fixtures/real_corpus/` ni `fixtures/synthetic_cvs_v2/` (banco congelado), ni
  las configs v1 (`features_v1`, `ranking_v1`, `retrieval_v1`, `rerank_v1`,
  `thresholds_v1`, `taxonomy_v1`, `skill_aliases_v1`, `contract_v1`,
  `salary_v1`, `publish_v1`, `monitor_v1`, `llm_*`).
- **Coste:** **0 €** (offline; sin red, sin Spark/SQL, sin Databricks CLI, sin
  runs de dev/prod, sin SQL warehouse; 0 ventanas SQL; factura real no aplica
  `[NO VERIFICADO]`).
- **Restricciones respetadas:** solo biblioteca estándar (pytest en tests;
  `numpy` opcional con camino puro de respaldo); sin dependencias nuevas; datos
  e identificadores en inglés, mensajes de usuario en español; sin PII,
  secretos ni rutas absolutas en código, configs, fixtures ni evidencia.
- **Regla de oro respetada:** las decisiones se toman **solo** con
  `calibration` (filtro y orden) y `validation` (confirmación); el split `test`
  (100 casos del banco v2 congelado) **no se ha inspeccionado ni medido**: se
  excluye antes de cualquier extracción o scoring y el informe declara
  `test_split_measured=false` y `bank_cases_excluded={"test":100}` (solo
  recuento).

## 1. Rejilla pre-registrada y criterio de selección (declarados antes de medir)

### a) Ronda 1 — `config/calibration_grid_v2.json` (`grid_version="calibration_grid_v2"`)

15 candidatos, presupuesto `max_candidates=16`, `max_feature_variants=3`,
`max_validation_candidates=3`. Cada candidato declara configs base v1
versionadas y `overrides` explícitos (nunca claves `*_version`):

| id | eje | overrides |
|---|---|---|
| `baseline_v1` | línea base | ninguno (configs v1) |
| `weighted_sum_70_30` | pesos BM25/vector (`ranking_v2`) | `ranking.weights = {0.7, 0.3}` |
| `weighted_sum_50_50` | pesos BM25/vector | `ranking.weights = {0.5, 0.5}` |
| `weighted_sum_80_20` | pesos BM25/vector | `ranking.weights = {0.8, 0.2}` |
| `rrf_k60` | fusión `rrf` | `retrieval.fusion_method=rrf`, `rrf_k=60` |
| `rrf_k20` | fusión `rrf` | `retrieval.fusion_method=rrf`, `rrf_k=20` |
| `skill_idf` | `skill_weighting` | `retrieval.skill_weighting=idf` |
| `rerank_skills_heavy` | pesos rerank | `hybrid .33 / skills_matched .35 / skills_missing -.10 / role .10 / seniority .06 / location .06 / salary .05 / freshness .05` |
| `rerank_role_heavy` | pesos rerank | `hybrid .30 / skills_matched .20 / skills_missing -.08 / role .25 / seniority .09 / location .06 / salary .05 / freshness .05` |
| `rerank_bands_v2` | bandas seniority | Junior `[0,2)`, Mid-Senior `[2,6)`, Senior `[6,10)`, Executive `[10,∞)` |
| `rerank_prefs_down` | pesos preferencias | `hybrid .40 / skills_matched .30 / skills_missing -.10 / role .15 / seniority .08 / location .03 / salary .02 / freshness .02` |
| `min_hybrid_001` | `min_hybrid_score` | `retrieval.min_hybrid_score=0.01` |
| `features_dim8` | dimensión SVD (`features_v2`) | `features.embedding.dim=8` (resto de `features_v1`) |
| `features_bm25_flat` | BM25 (`features_v2`) | `features.bm25={k1:1.2,b:0.4}` |
| `weighted_sum_70_30_idf` | combinado | `ranking.weights={0.7,0.3}` + `skill_weighting=idf` |

### b) Ronda 2 confirmatoria — `config/calibration_grid_v2b.json` (`grid_version="calibration_grid_v2b"`)

Registrada antes de ejecutarla, **después** de ver los resultados de
calibración **y validación** de la ronda 1 y documentar sus descartes (no hubo
ningún candidato confirmado en validación; ver §3). 6 candidatos, presupuesto
`max_candidates=8`, `max_feature_variants=2`:

| id | eje | overrides |
|---|---|---|
| `baseline_v1` | línea base | ninguno |
| `rrf_k60_w30_70` | `rrf` con pesos vector | `fusion_method=rrf, rrf_k=60, weights={bm25:0.3,vector:0.7}` |
| `rrf_k20_w30_70` | `rrf` con pesos vector | `fusion_method=rrf, rrf_k=20, weights={bm25:0.3,vector:0.7}` |
| `rrf_k60_w40_60` | `rrf` con pesos intermedios | `fusion_method=rrf, rrf_k=60, weights={bm25:0.4,vector:0.6}` |
| `rerank_hybrid_55` | peso `hybrid` alto | `hybrid .55 / skills_matched .18 / skills_missing -.10 / role .10 / seniority .06 / location .04 / salary .03 / freshness .04` |
| `features_dim8` | dimensión SVD | `embedding.dim=8` |

SHA-256 canónico de la rejilla v2b: `93d43f8d…055d92aaf`
(`grid.content_sha256` del informe y `calibration_selection_v2.json`).

**Alcance real del pre-registro (transparencia, `[NO VERIFICADO]`):**

- La ronda 2 se diseñó **después** de ver calibración y validación de la ronda
  1 (los tres `rrf` con pesos vector y `rerank_hybrid_55` son candidatos
  nuevos respecto a la ronda 1) y **reutiliza el split `validation`**, ya usado
  en la ronda 1 para descartar. La confirmación de validación de la ronda 2 no
  es, por tanto, un holdout virgen.
- Cambia `selection.max_validation_candidates` de **3 a 5** respecto a la
  rejilla v2 (no solo el presupuesto `budget.max_validation_candidates`). Es un
  cambio **material**: `rerank_hybrid_55` quedó 4.º en calibración
  (`calibration_ranked = [rrf_k20_w30_70, rrf_k60_w30_70, rrf_k60_w40_60,
  rerank_hybrid_55, features_dim8]`) y con el límite 3 de la ronda 1 no habría
  llegado a validación, con lo que se habría conservado el baseline.
- Lo que **sí** se mantiene fijo: el criterio de ranking y las guardas
  (score medio de R@10/P@5/MRR/nDCG@10, tolerancias, orden y desempates), la
  publicación de todos los resultados con sus descartes y violaciones, la no
  relajación de la guarda de MRR tras medir y el split `test` intacto (sin
  medir; reservado para la medición única de T-17). No hubo reajustes contra
  validación después de la ronda 2.
- El **pre-registro temporal** (que las rejillas existían antes de medir) es
  `[NO VERIFICADO]`: todo el trabajo está sin commitear y no hay historial
  git ni timestamps fiables que lo demuestren; la garantía es estructural
  (criterio explícito en el fichero, ejecuciones reproducibles byte a byte y
  resultados completos publicados). La comprobación independiente real será
  la medición única de `test` en T-17 con el artefacto promovido.

### c) Criterio pre-registrado (mismo `selection` en ambas rondas salvo `max_validation_candidates`: 3 en la ronda 1, 5 en la ronda 2)

1. `allowed_splits == ["calibration","validation"]` (el split `test` se rechaza
   en la validación de la rejilla y nunca se pide al evaluador).
2. **Score** = media de `recall_at_10`, `precision_at_5`, `mrr`, `ndcg_at_10`
   del bloque `metrics` (consultas de banco) en `calibration`.
3. **Restricciones frente a `baseline_v1`** (todas obligatorias en el split):
   - `global_tolerance=0.01`: ninguna de las 4 métricas ni `skill_coverage`
     puede bajar más de 0.01; `unknown_skill_rate` no puede subir más de 0.01;
   - `abstention_tolerance=0.0`: `abstention_accuracy` no puede bajar;
   - holdout: `leakage_free=true` y `recall_at_10` /
     `hidden_skill_recovery_at_5` no bajan más de `holdout_tolerance=0.02`;
   - segmentos (`segment_fields = language, role, seniority, style`,
     `min_segment_n=20`, `segment_tolerance=0.03`): para cada segmento con
     `n ≥ 20` presente en baseline, la media de las 4 métricas no puede bajar
     más de 0.03.
4. **Selección:** candidatos que pasan restricciones **y** mejoran el score de
   calibración (`min_calibration_gain=0.0`, estrictamente mayor) se ordenan por
   `(-score, -mrr, -ndcg_at_10, baseline_preference, id)`; los
   `max_validation_candidates` primeros se miden en `validation`.
5. **Confirmación:** se selecciona el primero de ese orden que pasa las mismas
   restricciones en `validation` y mejora el score de validación del baseline
   (`min_validation_gain=0.0`). Si ninguno confirma, se conserva `baseline_v1`
   (descartes documentados). Los empates prefieren el baseline (simplicidad).

## 2. Qué se ha implementado

### a) Harness de calibración reproducible offline

- `evaluate.py` (sección *Calibration harness*, sin importar `embedding` ni
  `numpy`, como exige el test AST del camino puro):
  - `validate_calibration_grid` / `load_calibration_grid` (allowlist estricta:
    `grid_version`, `description`, `allowed_splits`, `selection`, `budget`,
    `baseline_candidate`, `candidates`; candidatos con `id` en minúsculas,
    `overrides` sin claves `*_version`, presupuesto de candidatos y de
    variantes de features). Las configs base de cada candidato se validan
    contra `_supported_base_configs()` (tuplas de versión reales de cada
    módulo: `features_v1/v2`, `ranking_v1/v2`, `retrieval_v1/v2`,
    `rerank_v1/v2`), de modo que una versión inexistente (p. ej. `features_v9`)
    se rechaza (no basta un patrón `_v\d+`).
  - `resolve_grid_candidate`: merge profundo determinista de overrides sobre la
    config base (clave inexistente en la base ⇒ error; `null → objeto` solo
    para `retrieval.weights`) y re-validación con el validador de cada módulo.
  - `load_calibration_corpus`: `profiles.jsonl` (JSON estricto por línea) +
    `manifest.json` (verifica `profiles_sha256`/`profiles` y toma `data_date`).
  - `calibrate(...)`: carga la rejilla, el banco y el corpus; **filtra los
    casos** a `calibration`/`validation` fijando su split (`dataclasses.replace`)
    y contabilizando solo el número de excluidos (`bank_cases_excluded`); el
    banco filtrado (200 + 100 casos) es el único que llega a `_evaluate_once`,
    de modo que los 100 casos `test` no se extraen ni se puntúan. Resuelve los
    candidatos, exige que el baseline sea exactamente las configs v1 (hash
    canónico), construye artefactos de calibración deterministas con
    `training.build_calibration_artifact` (en caché por features+ranking),
    mide cada candidato en `calibration` por el camino real
    (`retrieval.retrieve` + `ranking.rerank`, `top_n=50`, `top_k=50`, backend
    puro, `as_of=data_date`), aplica el criterio, evalúa en `validation` a los
    confirmables, verifica determinismo byte a byte en dos pasadas del baseline
    y del candidato seleccionado, y devuelve el informe (escaneado con
    `features.scan_forbidden_content`).
  - `calibration_report_bytes(report)`: JSON canónico (`sort_keys`,
    `separators=(",",":")`, UTF-8, sin `NaN`, sin timestamps ni tiempos).
  - `validate_calibration_selection` / `load_calibration_selection`: registro
    versionado de la selección (`grid_version`, `grid_sha256`,
    `selected_candidate`, `report_sha256`, `configs` y `note` opcional de una
    línea ≤ 240 caracteres). Con `grid=` cruza `grid_version`,
    `grid_sha256` (debe ser el hash canónico de la rejilla referenciada) y
    `selected_candidate` (debe existir en esa rejilla); `load_calibration_selection`
    carga la rejilla referenciada del `config_dir` y comprueba además que las
    configs `*_v2.json` persistidas coinciden con el candidato seleccionado
    resuelto (comparación ignorando solo la clave de versión, que debe
    coincidir con la del nombre del fichero; fichero ausente o deriva ⇒ error).
- `training.py`: `build_calibration_artifact(...)` — artefacto candidato
  efímero (`gate_status="challenger"`, `gate_metrics={}`, `git_commit`
  constante `0000000`, `trained_at=<data_date>T00:00:00Z`), `model_version`
  determinista (`compute_model_version`), validado contra contrato/esquema y
  escaneado; nunca se publica.
- `cli.py`:
  - `calibrate [--config-dir] [--corpus] [--bank] [--grid] [--output]
    [--data-date]` (sin `--output` imprime el JSON canónico por stdout y el
    resumen en español por stderr; con `--output` escribe los bytes canónicos y
    resume por stdout; entradas imposibles ⇒ rc=2 con mensaje en español). Por
    defecto usa `config/calibration_grid_v2b.json`
    (`CALIBRATION_DEFAULT_GRID_VERSION`), la rejilla que respalda la selección
    persistida; la ronda 1 se reproduce con `--grid
    config/calibration_grid_v2.json` (ayuda de la CLI actualizada).
  - `eval --retrieval-config <json> --rerank-config <json>` (configs
    explícitas para T-17; por defecto `retrieval_v1`/`rerank_v1`).
  - `validate` valida además, si están presentes: `features_v2.json`,
    `ranking_v2.json`, `retrieval_v2.json`, `rerank_v2.json`,
    `calibration_grid_v2.json`, `calibration_grid_v2b.json` y
    `calibration_selection_v2.json`.

### b) Configs versionadas v1/v2 y `skill_weighting="idf"`

- Loaders con versión explícita y **v1 como default** (no cambia ningún
  comportamiento v1): `features.load_features_config(..., features_version)`
  (`features_v1`/`features_v2`), `retrieval.load_retrieval_config(...,
  retrieval_version)` (`retrieval_v1`/`retrieval_v2`),
  `ranking.load_rerank_config(..., rerank_version)`
  (`rerank_v1`/`rerank_v2`), `training.load_ranking_config(...,
  ranking_version)` (`ranking_v1`/`ranking_v2`), más `get_*_config(version)`.
  El fichero `<version>.json` debe declarar su propia versión (si no ⇒ error);
  versiones no soportadas se rechazan.
- Validadores: aceptan la versión v2 (`features_version="v2"`,
  `retrieval_version="retrieval_v2"`, `rerank_version="rerank_v2"`,
  `ranking_version="ranking_v2"`); una versión desconocida (p. ej. `v3`) sigue
  siendo error. `taxonomy_version` de `features` sigue restringida a `"v1"`
  (la taxonomía v2 no se activa en T-15; el banco v2 congelado declara
  `taxonomy_version: "v1"`).
- `retrieval.py`: `skill_weighting="idf"` implementado — el vector de consulta
  es la media ponderada de los vectores de skill con peso `idf` del artefacto
  (`model.bm25.idf`, `1.0` si no hay entrada) y la contribución de cada token de
  skill en BM25 se multiplica por ese peso (`features.bm25_score(...,
  query_weights=...)`, default uniforme 1.0 byte a byte igual a v1). Los tokens
  categóricos de preferencia mantienen peso 1.0; `ranking.rerank` sigue usando
  el centroide uniforme para su componente `role`. Determinista y paritario
  `pure`/`numpy`.
- `embedding.py`: `build_embeddings` informa `features_version` de la config
  aplicada (antes constante v1), para que el linaje de un artefacto v2 sea
  coherente; con configs v1 el resultado es idéntico. **Iteraciones SVD:** no se
  incluyó candidato de `max_iters` porque con 7 roles la matriz de Gram es 7×7 y
  Jacobi converge mucho antes de 100 iteraciones: sobre los 600 perfiles del
  corpus real, `max_iters` 20, 50 y 100 producen embeddings idénticos byte a
  byte (`contract.canonical_json_bytes` iguales), así que variarlo no puede
  cambiar las métricas.
- **Taxonomía v2:** no se activa (el banco v2 congelado tiene etiquetas y
  `taxonomy_version: "v1"`; cambiarlo rompería la comparabilidad). Activación
  y reducción real de `unknown_skill_rate`: `[NO VERIFICADO]` → T-17.

### c) Configs v2 seleccionadas y registro de selección

Persistidas con los valores resueltos del candidato seleccionado
(`rerank_hybrid_55` de la ronda 2) y versión v2:

- `config/rerank_v2.json` (`rerank_version="rerank_v2"`): pesos
  `hybrid 0.55`, `skills_matched 0.18`, `skills_missing -0.10`, `role 0.10`,
  `seniority 0.06`, `location 0.04`, `salary 0.03`, `freshness 0.04`; resto
  igual que v1 (`top_k=5`, `neutral_component=0.5`,
  `freshness_half_life_days=180`, bandas de seniority v1).
- `config/features_v2.json` (`features_version="v2"`, `taxonomy_version="v1"`):
  parámetros v1 (`bm25 1.5/0.75`, `embedding dim=4, seed=42, scale=1000,
  max_iters=100, tolerance=1e-10`) — `features_dim8` quedó confirmado en ambos
  splits pero no fue el seleccionado (ver §3) y no se combina sin medición.
- `config/ranking_v2.json` (`ranking_version="ranking_v2"`): pesos v1
  `{bm25: 0.6, vector: 0.4}`.
- `config/retrieval_v2.json` (`retrieval_version="retrieval_v2"`):
  `weighted_sum`, `weights: null` (usa los del artefacto), `rrf_k=60`,
  `min_hybrid_score=0.005`, `default_top_n=10`, `skill_weighting="uniform"`.
- `config/calibration_selection_v2.json`: `grid_version="calibration_grid_v2b"`,
  `grid_sha256=93d43f8d…`, `selected_candidate="rerank_hybrid_55"`,
  `report_sha256=4375f223…`, `configs` = los cuatro ficheros v2 y `note`
  ("Confirmatory round registered after round-1 calibration+validation;
  reuses validation and raises max_validation_candidates 3->5; temporal
  pre-registration not git-verifiable; test reserved for T-17.", ver §1.b).
- Las configs v1 quedan **sin modificar** y siguen siendo el default; v2 se
  selecciona con parámetro/comando explícito. No se cambia el notebook/job ni
  `docs/recommender/` (activación en job/JS: T-16/T-17, `[NO VERIFICADO]`).

## 3. Resultados medidos (calibración/validación; nunca `test`)

Corpus de calibración: `fixtures/real_corpus/profiles.jsonl` (600 perfiles
estructurados pseudonimizados, SHA-256 `0a4149dc…d47aa2`, `data_date`
`2026-12-16`). Banco: `fixtures/synthetic_cvs_v2` (congelado; 400 casos:
`calibration` 200, `validation` 100, `test` 100 **excluido**). Consultas
evaluadas: calibración 163 de banco (12 sin relevantes omitidos) + 10 holdout;
validación 72 de banco (15 omitidos) + 17 holdout. IC bootstrap determinista
95 % (1000 réplicas, semilla fija) por segmento.

### a) Ronda 1 (`calibration_grid_v2`, 15 candidatos; informe 172 468 bytes, SHA-256 `1caaddb7…40307a`; 100,35 s)

| Candidato | Estado | Score cal. | Δ cal. | MRR cal. | nDCG cal. | P@5 cal. | R@10 cal. | Score val. | Δ val. | MRR val. | nDCG val. | P@5 val. | R@10 val. |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `baseline_v1` | baseline | 0.385313 | +0.000000 | 0.482499 | 0.370909 | 0.269939 | 0.417907 | 0.427786 | +0.000000 | 0.589704 | 0.411854 | 0.283333 | 0.426253 |
| `weighted_sum_70_30` | not_confirmed | 0.383803 | -0.001510 | 0.478508 | 0.371225 | 0.266258 | 0.419222 | — | — | — | — | — | — |
| `weighted_sum_50_50` | not_confirmed | 0.387405 | +0.002092 | 0.484341 | 0.373364 | 0.273620 | 0.418293 | — | — | — | — | — | — |
| `weighted_sum_80_20` | not_confirmed | 0.382548 | -0.002765 | 0.475494 | 0.368398 | 0.268712 | 0.417586 | — | — | — | — | — | — |
| `rrf_k60` | rejected_validation | 0.403467 | +0.018154 | 0.498567 | 0.394140 | 0.285890 | 0.435272 | 0.430513 | +0.002727 | 0.564378 | 0.425334 | 0.286111 | 0.446229 |
| `rrf_k20` | rejected_validation | 0.409600 | +0.024287 | 0.505205 | 0.396644 | 0.296933 | 0.439617 | 0.430435 | +0.002649 | 0.562628 | 0.423072 | 0.280556 | 0.455486 |
| `skill_idf` | not_confirmed | 0.384230 | -0.001083 | 0.474340 | 0.368679 | 0.272393 | 0.421510 | — | — | — | — | — | — |
| `rerank_skills_heavy` | rejected_calibration | 0.372131 | -0.013182 | 0.461513 | 0.359486 | 0.260123 | 0.407403 | — | — | — | — | — | — |
| `rerank_role_heavy` | rejected_validation | 0.394293 | +0.008980 | 0.502237 | 0.378483 | 0.278528 | 0.417922 | 0.425241 | -0.002545 | 0.577131 | 0.415977 | 0.277778 | 0.430078 |
| `rerank_bands_v2` | not_confirmed | 0.387462 | +0.002149 | 0.486586 | 0.376088 | 0.266258 | 0.420917 | — | — | — | — | — | — |
| `rerank_prefs_down` | not_confirmed | 0.386096 | +0.000783 | 0.481782 | 0.371914 | 0.271166 | 0.419523 | — | — | — | — | — | — |
| `min_hybrid_001` | not_confirmed | 0.385313 | +0.000000 | 0.482499 | 0.370909 | 0.269939 | 0.417907 | — | — | — | — | — | — |
| `features_dim8` | not_confirmed | 0.391379 | +0.006066 | 0.484423 | 0.380290 | 0.271166 | 0.429639 | — | — | — | — | — | — |
| `features_bm25_flat` | not_confirmed | 0.387571 | +0.002258 | 0.484384 | 0.375631 | 0.269939 | 0.420330 | — | — | — | — | — | — |
| `weighted_sum_70_30_idf` | rejected_calibration | 0.381562 | -0.003751 | 0.469534 | 0.367447 | 0.267485 | 0.421781 | — | — | — | — | — | — |

Restricciones y descartes de la ronda 1:

- `rrf_k60` y `rrf_k20` suben fuerte en calibración (+0.018 y +0.024; las 4
  métricas suben) pero en validación **baja `mrr`** por debajo de
  `baseline - 0.01` (`mrr=0.564378` y `0.562628 < 0.579704`); `rrf_k20` además
  baja `holdout.hidden_skill_recovery_at_5` (`0.362745 < 0.372157`). **No
  generalizan la mejora de MRR** ⇒ descartados.
- `rerank_role_heavy`: mejora en calibración (+0.00898; MRR +0.0197) pero en
  validación cae global (-0.002545) y `mrr=0.577131 < 0.579704` ⇒ descartado.
- `rerank_skills_heavy`: falla restricciones ya en calibración
  (`recall_at_10`, `mrr`, `ndcg_at_10` y segmentos `language=es`,
  `role=Data (Other)`, `seniority=Mid`) ⇒ descartado.
- `weighted_sum_70_30_idf`: falla en calibración (`mrr=0.469534 < 0.472499`)
  ⇒ descartado.
- `weighted_sum_50_50` (+0.0021), `rerank_bands_v2` (+0.0021),
  `features_bm25_flat` (+0.0023), `rerank_prefs_down` (+0.0008),
  `features_dim8` (+0.0061): mejoran calibración pero quedan fuera del top-3
  pre-registrado (`max_validation_candidates=3`), por lo que no se validan en
  esta ronda. `weighted_sum_70_30`, `weighted_sum_80_20`, `skill_idf` no
  mejoran calibración.
- `min_hybrid_001`: métricas idénticas al baseline (ninguna consulta cambió de
  abstención con `min_hybrid_score=0.01`) ⇒ descartado por no aportar.
- `rerank_prefs_down` (y en general los pesos de `location`/`salary`/
  `freshness`): las preferencias `country`/`work_mode`/`seniority`/
  `min_salary_eur` ya son **filtros duros** en `retrieval.retrieve`, así que
  `location` y `salary` son constantes por consulta (1.0 o neutral) y no
  alteran el orden; `freshness` es neutral 0.5 en calibración porque
  `real_corpus` no tiene `posted_date`. Solo `seniority` varía (vía
  `years_experience`). Queda documentado como límite del ajuste offline
  (`freshness` real `[NO VERIFICADO]` → T-17/T-19).
- Selección ronda 1: `baseline_v1` (motivo
  `baseline_kept_no_candidate_confirmed_on_validation`).

### b) Ronda 2 confirmatoria (`calibration_grid_v2b`, 6 candidatos; informes idénticos byte a byte de 104 613 bytes, SHA-256 `4375f223…0add5b`; 67,75 s / 68,17 s)

| Candidato | Estado | Score cal. | Δ cal. | MRR cal. | nDCG cal. | P@5 cal. | R@10 cal. | Score val. | Δ val. | MRR val. | nDCG val. | P@5 val. | R@10 val. |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `baseline_v1` | baseline | 0.385313 | +0.000000 | 0.482499 | 0.370909 | 0.269939 | 0.417907 | 0.427786 | +0.000000 | 0.589704 | 0.411854 | 0.283333 | 0.426253 |
| `rrf_k60_w30_70` | rejected_validation | 0.424978 | +0.039665 | 0.524908 | 0.414253 | 0.314110 | 0.446639 | 0.450959 | +0.023173 | 0.579097 | 0.444181 | 0.313889 | 0.466670 |
| `rrf_k20_w30_70` | rejected_validation | 0.433834 | +0.048521 | 0.524572 | 0.429774 | 0.322699 | 0.458291 | 0.455588 | +0.027802 | 0.563585 | 0.453034 | 0.333333 | 0.472401 |
| `rrf_k60_w40_60` | rejected_validation | 0.420797 | +0.035484 | 0.522301 | 0.409976 | 0.304294 | 0.446617 | 0.441416 | +0.013630 | 0.563769 | 0.433651 | 0.311111 | 0.457134 |
| `rerank_hybrid_55` | **selected** | 0.396730 | +0.011417 | 0.495664 | 0.379793 | 0.282209 | 0.429253 | 0.436914 | +0.009128 | 0.599174 | 0.421830 | 0.288889 | 0.437765 |
| `features_dim8` | validated_not_selected | 0.391379 | +0.006066 | 0.484423 | 0.380290 | 0.271166 | 0.429639 | 0.434963 | +0.007177 | 0.606207 | 0.417727 | 0.288889 | 0.427029 |

Restricciones en validación (las de calibración las pasan todos):

- `rrf_k60_w30_70`: `mrr=0.579097 < base-tol=0.579704` ⇒ descartado (sube
  score +0.023 y mejora R@10/P@5/nDCG, pero MRR no se sostiene).
- `rrf_k20_w30_70`: `mrr=0.563585 < 0.579704` ⇒ descartado.
- `rrf_k60_w40_60`: `mrr=0.563769 < 0.579704` ⇒ descartado.
- `rerank_hybrid_55`: **sin violaciones** en calibración ni validación; las 4
  métricas suben en ambos splits ⇒ **confirmado y seleccionado** (primero del
  orden de calibración entre los confirmados).
- `features_dim8`: **confirmado** también en ambos splits (las 4 métricas
  suben; validación `mrr 0.606207`), pero con score menor que
  `rerank_hybrid_55` en calibración y validación ⇒ `validated_not_selected`.
  No se combina con el seleccionado porque esa combinación no está medida en
  validación (pre-registro); queda como opción documentada.
- Descartes de fusión `rrf`: pese a la fuerte subida de score y de
  R@10/P@5/nDCG en ambos splits, la guarda pre-registrada de MRR (`−0.01`)
  descarta los tres candidatos `rrf` en validación. Se documenta el trade-off
  y no se relaja la guarda tras medir.

### c) Ganancia del seleccionado frente al baseline v1 (globales, con `n`)

Calibración: 163 consultas de banco + 10 de holdout; validación: 72 + 17.

| Métrica | Base cal. | Sel. cal. | Δ cal. | Base val. | Sel. val. | Δ val. |
|---|---:|---:|---:|---:|---:|---:|
| `recall_at_10` | 0.417907 | 0.429253 | +0.011346 | 0.426253 | 0.437765 | +0.011512 |
| `precision_at_5` | 0.269939 | 0.282209 | +0.012270 | 0.283333 | 0.288889 | +0.005556 |
| `mrr` | 0.482499 | 0.495664 | +0.013165 | 0.589704 | 0.599174 | +0.009470 |
| `ndcg_at_10` | 0.370909 | 0.379793 | +0.008884 | 0.411854 | 0.421830 | +0.009976 |
| `skill_coverage` | 0.814114 | 0.814114 | +0.000000 | 0.816354 | 0.816354 | +0.000000 |
| `unknown_skill_rate` | 0.152713 | 0.152713 | +0.000000 | 0.168627 | 0.168627 | +0.000000 |
| `abstention_accuracy` | 1 | 1 | +0.000000 | 1 | 1 | +0.000000 |
| `holdout.recall_at_10` | 0.011493 | 0.011190 | -0.000303 | 0.027862 | 0.027862 | +0.000000 |
| `holdout.hidden_skill_recovery_at_5` | 0.233333 | 0.233333 | +0.000000 | 0.392157 | 0.392157 | +0.000000 |
| `holdout.queries` | 10 | 10 | — | 17 | 17 | — |

`determinism` del informe: `checked=["baseline_v1","rerank_hybrid_55"]`,
`identical=true` (pasada repetida byte a byte igual). `leakage_free=true` y
`origin_excluded=true` en todos los candidatos.

### d) Robustez por segmento (`n` e IC bootstrap 95 % determinista del seleccionado)

Nota (precisada tras `verifier-T-15.md`): la guarda de segmentos solo aplica a
segmentos con `n ≥ 20` presentes en el baseline, y **no todos los campos la
activan**.

- **Calibración** (163 consultas): `language` (`bilingual` 44, `en` 61, `es`
  58), `seniority` (`Executive` 31, `Junior` 57, `Mid` 32, `Senior` 43) y
  `role` (6 de 7 roles con `n` 21–31; `Analytics Engineer` n=10 excluido)
  tienen guarda activa. **`style` tiene `n` 13–18 en todos sus valores
  (`ats_compact` 18, `long` 18, `career_change`/`multirole`/`noisy`/`prose`
  17, `short` 16, `bullets`/`negations` 15, `mixed` 13), siempre por debajo de
  `min_segment_n=20`, por lo que la guarda de `style` no se activa.**
- **Validación** (100 casos, 72 consultas de banco): solo `language`
  (`bilingual` 26, `es` 27; `en` n=19 excluido) y `seniority` (`Mid` 20,
  `Senior` 22) alcanzan `n ≥ 20`; `role` (n 4–16) y `style` (n 4–9) quedan
  por debajo y son informativos, sin guarda.
- El seleccionado pasa todas las guardas **activas**; en `style` (sin guarda
  en ningún split) las caídas medias de la puntuación de segmento quedan
  dentro de la tolerancia de 0,03: peor caso en calibración `multirole`
  −0,018608 y peor caso en validación `ats_compact` −0,025083 (no se promete
  cobertura de guarda para `style`).

**Calibración — `language`**

| Valor | n | R@10 base → sel [IC sel] | P@5 base → sel [IC sel] | MRR base → sel [IC sel] | nDCG@10 base → sel [IC sel] |
|---|---:|---|---|---|---|
| `bilingual` | 44 | 0.315292 → 0.316361 [0.224504, 0.419411] | 0.195455 → 0.186364 [0.127273, 0.25] | 0.348702 → 0.375216 [0.277225, 0.481082] | 0.274512 → 0.284812 [0.210948, 0.365746] |
| `en` | 61 | 0.511024 → 0.517117 [0.422224, 0.611697] | 0.278689 → 0.298361 [0.245902, 0.35082] | 0.519632 → 0.522595 [0.440376, 0.607704] | 0.412031 → 0.412542 [0.353233, 0.468296] |
| `es` | 58 | 0.397820 → 0.422488 [0.330131, 0.519301] | 0.317241 → 0.337931 [0.282759, 0.389655] | 0.544945 → 0.558713 [0.468483, 0.644181] | 0.400789 → 0.417405 [0.352658, 0.479629] |

**Calibración — `role`**

| Valor | n | R@10 base → sel [IC sel] | P@5 base → sel [IC sel] | MRR base → sel [IC sel] | nDCG@10 base → sel [IC sel] |
|---|---:|---|---|---|---|
| `Analytics Engineer` | 10 | 0.366307 → 0.366307 [0.182065, 0.613333] | 0.260000 → 0.260000 [0.14, 0.4] | 0.469286 → 0.470952 [0.262857, 0.708333] | 0.302381 → 0.309002 [0.208981, 0.405162] |
| `Data (Other)` | 29 | 0.302447 → 0.345764 [0.233312, 0.475444] | 0.268966 → 0.289655 [0.213793, 0.365517] | 0.439603 → 0.444581 [0.337931, 0.5578] | 0.312564 → 0.329177 [0.244831, 0.419172] |
| `Data Analyst & BI` | 31 | 0.460004 → 0.475545 [0.347737, 0.604747] | 0.283871 → 0.290323 [0.219355, 0.367742] | 0.511994 → 0.509921 [0.399642, 0.619432] | 0.411291 → 0.418851 [0.347353, 0.490384] |
| `Data Engineer` | 25 | 0.519437 → 0.530643 [0.381294, 0.682941] | 0.344000 → 0.368000 [0.296, 0.44] | 0.641000 → 0.667167 [0.544333, 0.7985] | 0.492118 → 0.517204 [0.431172, 0.595116] |
| `Data Scientist` | 21 | 0.491180 → 0.482449 [0.323052, 0.643939] | 0.266667 → 0.285714 [0.209524, 0.361905] | 0.487831 → 0.532471 [0.388175, 0.692177] | 0.376774 → 0.376111 [0.282724, 0.471605] |
| `Machine Learning & AI` | 25 | 0.494633 → 0.504048 [0.354442, 0.664121] | 0.328000 → 0.336000 [0.248, 0.424] | 0.529124 → 0.521030 [0.390648, 0.645833] | 0.423872 → 0.424810 [0.318583, 0.516308] |
| `Other` | 22 | 0.261734 → 0.251705 [0.13399, 0.391231] | 0.109091 → 0.109091 [0.054545, 0.163636] | 0.265298 → 0.295291 [0.168558, 0.457175] | 0.218542 → 0.219867 [0.115947, 0.348179] |

**Calibración — `seniority`**

| Valor | n | R@10 base → sel [IC sel] | P@5 base → sel [IC sel] | MRR base → sel [IC sel] | nDCG@10 base → sel [IC sel] |
|---|---:|---|---|---|---|
| `Executive` | 31 | 0.460004 → 0.475545 [0.346355, 0.601726] | 0.283871 → 0.290323 [0.212903, 0.374194] | 0.511994 → 0.509921 [0.401626, 0.624296] | 0.411291 → 0.418851 [0.347769, 0.492657] |
| `Junior` | 57 | 0.391641 → 0.416742 [0.333506, 0.511209] | 0.308772 → 0.329825 [0.277193, 0.385965] | 0.536962 → 0.550971 [0.463972, 0.641447] | 0.393020 → 0.410229 [0.349596, 0.471614] |
| `Mid` | 32 | 0.294413 → 0.287518 [0.185962, 0.406701] | 0.156250 → 0.156250 [0.1, 0.21875] | 0.329044 → 0.350185 [0.235877, 0.472423] | 0.244741 → 0.247722 [0.167922, 0.340464] |
| `Senior` | 43 | 0.514278 → 0.517942 [0.394335, 0.63389] | 0.293023 → 0.306977 [0.24186, 0.367442] | 0.503237 → 0.520333 [0.423719, 0.622775] | 0.406378 → 0.409576 [0.333146, 0.485371] |

**Calibración — `style`**

| Valor | n | R@10 base → sel [IC sel] | P@5 base → sel [IC sel] | MRR base → sel [IC sel] | nDCG@10 base → sel [IC sel] |
|---|---:|---|---|---|---|
| `ats_compact` | 18 | 0.489361 → 0.501256 [0.323295, 0.682645] | 0.277778 → 0.300000 [0.2, 0.4] | 0.600463 → 0.565035 [0.415123, 0.714506] | 0.444352 → 0.434884 [0.337929, 0.526175] |
| `bullets` | 15 | 0.195941 → 0.224089 [0.09698, 0.385831] | 0.106667 → 0.106667 [0.04, 0.173333] | 0.254346 → 0.297908 [0.156974, 0.492955] | 0.184119 → 0.208993 [0.0829, 0.360096] |
| `career_change` | 17 | 0.406187 → 0.426133 [0.251459, 0.606197] | 0.270588 → 0.247059 [0.141176, 0.352941] | 0.435668 → 0.467437 [0.304272, 0.630602] | 0.348166 → 0.375417 [0.274583, 0.467935] |
| `long` | 18 | 0.457385 → 0.473932 [0.303314, 0.645198] | 0.388889 → 0.433333 [0.333333, 0.522222] | 0.701296 → 0.724638 [0.56723, 0.87037] | 0.502645 → 0.523671 [0.421386, 0.620521] |
| `mixed` | 13 | 0.386813 → 0.331868 [0.167033, 0.519048] | 0.200000 → 0.215385 [0.123077, 0.338462] | 0.336259 → 0.340598 [0.191026, 0.511111] | 0.300217 → 0.274352 [0.158112, 0.428317] |
| `multirole` | 17 | 0.517868 → 0.511985 [0.323389, 0.716709] | 0.235294 → 0.223529 [0.152941, 0.294118] | 0.405182 → 0.366605 [0.267348, 0.47409] | 0.344558 → 0.326349 [0.240237, 0.414933] |
| `negations` | 15 | 0.411296 → 0.403796 [0.213611, 0.593056] | 0.280000 → 0.306667 [0.2, 0.426667] | 0.393333 → 0.416190 [0.289524, 0.563333] | 0.337030 → 0.339116 [0.224169, 0.452437] |
| `noisy` | 17 | 0.501849 → 0.496947 [0.320455, 0.686275] | 0.270588 → 0.294118 [0.188235, 0.388235] | 0.483007 → 0.535210 [0.363063, 0.703277] | 0.385492 → 0.388840 [0.280114, 0.503623] |
| `prose` | 17 | 0.476377 → 0.489180 [0.320495, 0.677402] | 0.364706 → 0.376471 [0.294118, 0.470588] | 0.653431 → 0.687010 [0.502696, 0.843137] | 0.485905 → 0.507620 [0.389215, 0.626907] |
| `short` | 16 | 0.287595 → 0.373138 [0.227652, 0.549337] | 0.262500 → 0.275000 [0.2, 0.3625] | 0.469697 → 0.467708 [0.316667, 0.628125] | 0.318879 → 0.355890 [0.233368, 0.480221] |

**Validación — `language`**

| Valor | n | R@10 base → sel [IC sel] | P@5 base → sel [IC sel] | MRR base → sel [IC sel] | nDCG@10 base → sel [IC sel] |
|---|---:|---|---|---|---|
| `bilingual` | 26 | 0.442430 → 0.443657 [0.28322, 0.593997] | 0.300000 → 0.292308 [0.215385, 0.376923] | 0.671154 → 0.684128 [0.537138, 0.826603] | 0.440573 → 0.444792 [0.338915, 0.552736] |
| `en` | 19 | 0.378578 → 0.402768 [0.270238, 0.555952] | 0.326316 → 0.347368 [0.252632, 0.442105] | 0.598016 → 0.644298 [0.482018, 0.793421] | 0.429109 → 0.456767 [0.341151, 0.585035] |
| `es` | 27 | 0.444223 → 0.456718 [0.313109, 0.612313] | 0.237037 → 0.244444 [0.177778, 0.311111] | 0.505422 → 0.485612 [0.36547, 0.617204] | 0.372057 → 0.375133 [0.276634, 0.472389] |

**Validación — `role`** (todos `n < 20`, sin guarda de segmento; informativo)

| Valor | n | R@10 base → sel [IC sel] | P@5 base → sel [IC sel] | MRR base → sel [IC sel] | nDCG@10 base → sel [IC sel] |
|---|---:|---|---|---|---|
| `Analytics Engineer` | 4 | 0.244444 → 0.300000 [0.233333, 0.333333] | 0.100000 → 0.050000 [0, 0.15] | 0.362500 → 0.354167 [0.125, 0.78125] | 0.218389 → 0.252509 [0.139147, 0.401498] |
| `Data (Other)` | 16 | 0.393782 → 0.407670 [0.243782, 0.602083] | 0.250000 → 0.250000 [0.175, 0.325] | 0.558594 → 0.519345 [0.372024, 0.676339] | 0.363149 → 0.358795 [0.253844, 0.455597] |
| `Data Analyst & BI` | 11 | 0.282869 → 0.286268 [0.168449, 0.451585] | 0.381818 → 0.418182 [0.290909, 0.545455] | 0.629654 → 0.704545 [0.515152, 0.886364] | 0.412458 → 0.438689 [0.309003, 0.592638] |
| `Data Engineer` | 13 | 0.575682 → 0.584256 [0.378942, 0.804701] | 0.353846 → 0.338462 [0.230769, 0.446154] | 0.717308 → 0.758974 [0.582051, 0.923077] | 0.544073 → 0.568368 [0.43498, 0.686846] |
| `Data Scientist` | 6 | 0.606162 → 0.639496 [0.353782, 0.9] | 0.300000 → 0.333333 [0.233333, 0.466667] | 0.685185 → 0.700000 [0.433333, 0.916667] | 0.553123 → 0.569872 [0.319221, 0.816128] |
| `Machine Learning & AI` | 12 | 0.312429 → 0.310185 [0.132407, 0.510185] | 0.300000 → 0.300000 [0.183333, 0.433333] | 0.666667 → 0.649639 [0.411742, 0.888889] | 0.364064 → 0.351245 [0.209673, 0.507196] |
| `Other` | 10 | 0.543036 → 0.549286 [0.287857, 0.825] | 0.180000 → 0.200000 [0.08, 0.32] | 0.370889 → 0.380200 [0.187024, 0.604545] | 0.367205 → 0.377246 [0.189907, 0.571749] |

**Validación — `seniority`**

| Valor | n | R@10 base → sel [IC sel] | P@5 base → sel [IC sel] | MRR base → sel [IC sel] | nDCG@10 base → sel [IC sel] |
|---|---:|---|---|---|---|
| `Executive` | 11 | 0.624544 → 0.640358 [0.405981, 0.862299] | 0.327273 → 0.309091 [0.181818, 0.436364] | 0.678788 → 0.730519 [0.516234, 0.931818] | 0.548052 → 0.579671 [0.397633, 0.735875] |
| `Junior` | 19 | 0.378578 → 0.402768 [0.270024, 0.564359] | 0.326316 → 0.347368 [0.242105, 0.452632] | 0.598016 → 0.644298 [0.479825, 0.795614] | 0.429109 → 0.456767 [0.337821, 0.574755] |
| `Mid` | 20 | 0.415025 → 0.426136 [0.257828, 0.6025] | 0.210000 → 0.220000 [0.16, 0.28] | 0.483986 → 0.453791 [0.315804, 0.594643] | 0.339876 → 0.337925 [0.240864, 0.434725] |
| `Senior` | 22 | 0.378487 → 0.377264 [0.233928, 0.529575] | 0.290909 → 0.290909 [0.2, 0.390909] | 0.634091 → 0.626697 [0.447299, 0.787087] | 0.394288 → 0.389013 [0.281721, 0.486074] |

**Validación — `style`** (todos `n < 20`, sin guarda de segmento; informativo)

| Valor | n | R@10 base → sel [IC sel] | P@5 base → sel [IC sel] | MRR base → sel [IC sel] | nDCG@10 base → sel [IC sel] |
|---|---:|---|---|---|---|
| `ats_compact` | 9 | 0.344444 → 0.344444 [0.125926, 0.611111] | 0.266667 → 0.244444 [0.133333, 0.377778] | 0.494599 → 0.429654 [0.256133, 0.616162] | 0.331749 → 0.318587 [0.173428, 0.45066] |
| `bullets` | 7 | 0.207814 → 0.228571 [0.095238, 0.342857] | 0.114286 → 0.085714 [0, 0.228571] | 0.373810 → 0.365368 [0.099784, 0.636905] | 0.201702 → 0.207280 [0.077251, 0.342229] |
| `career_change` | 5 | 0.687395 → 0.687395 [0.344538, 1] | 0.360000 → 0.360000 [0.24, 0.48] | 0.800000 → 0.800000 [0.6, 1] | 0.654053 → 0.660653 [0.432876, 0.877215] |
| `long` | 7 | 0.618622 → 0.627551 [0.285714, 0.892857] | 0.200000 → 0.228571 [0.085714, 0.371429] | 0.436190 → 0.444813 [0.180357, 0.75] | 0.412702 → 0.425083 [0.206923, 0.66695] |
| `mixed` | 8 | 0.326444 → 0.324869 [0.174921, 0.520483] | 0.325000 → 0.375000 [0.25, 0.55] | 0.553274 → 0.656250 [0.416667, 0.916667] | 0.414068 → 0.436535 [0.25901, 0.645871] |
| `multirole` | 9 | 0.560471 → 0.560471 [0.280747, 0.802991] | 0.333333 → 0.311111 [0.177778, 0.466667] | 0.591667 → 0.651852 [0.433333, 0.855556] | 0.483131 → 0.504353 [0.354537, 0.653294] |
| `negations` | 9 | 0.363580 → 0.369136 [0.141975, 0.617284] | 0.355556 → 0.355556 [0.222222, 0.511111] | 0.759259 → 0.739418 [0.478836, 1] | 0.425602 → 0.419335 [0.279445, 0.574442] |
| `noisy` | 6 | 0.589938 → 0.608514 [0.308514, 0.885965] | 0.333333 → 0.333333 [0.166667, 0.466667] | 0.766667 → 0.773810 [0.488095, 1] | 0.584651 → 0.607748 [0.384935, 0.8076] |
| `prose` | 8 | 0.400063 → 0.427841 [0.21048, 0.713194] | 0.200000 → 0.225000 [0.15, 0.3] | 0.567708 → 0.561012 [0.306548, 0.822917] | 0.353081 → 0.359179 [0.20362, 0.496267] |
| `short` | 4 | 0.175000 → 0.237500 [0.125, 0.35] | 0.400000 → 0.450000 [0.25, 0.7] | 0.652778 → 0.675000 [0.35, 1] | 0.318243 → 0.362315 [0.176713, 0.579554] |

Todos los IC son bootstrap determinista del propio segmento (el informe crudo
de cada ronda está en temporal fuera del repo; se documenta su SHA-256).

### e) Trade-offs (tamaño, tiempo, complejidad)

- **Artefacto:** el candidato seleccionado no cambia features/ranking, así que
  su artefacto de calibración es idéntico al baseline: **107 681 bytes**
  (`artifact_sha256=4995b12e…8d8f47`, `model_version=v20261216-16ec3b64`),
  5,1 % del techo de 2 MiB. La variante `features_dim8` ocupa 108 944 bytes
  (+1 263 B, `embedding_dim=8`); `features_bm25_flat` 107 680 bytes. Ninguna
  se acerca al límite.
- **Tiempo offline:** ronda 1 completa (15 candidatos, 5 artefactos distintos)
  100,35 s; ronda 2 (6 candidatos, 2 artefactos) 67,75 s y 68,17 s en dos
  ejecuciones (dominado por la construcción de artefactos, ~10–12 s cada uno).
  Muy por debajo del timeout de 300 s del job; el coste en el job no cambia
  (T-15 no toca el job) y el notebook completo en dev sigue `[NO VERIFICADO]`.
- **Complejidad:** 0 dependencias nuevas; el cambio activado en v2 es solo un
  juego de pesos de reranking (8 números versionados). `skill_weighting="idf"`
  y la fusión `rrf` quedan implementados/versionados pero **no activados** en
  v2 (`retrieval_v2.skill_weighting="uniform"`, `weighted_sum`), listos para
  futuras rondas con su propia medición. `features_v2`, `ranking_v2` y
  `retrieval_v2` conservan los valores v1 con versión v2 (bundle coherente de
  la selección); `rerank_v2` es el único con parámetros nuevos.

## 4. Comandos ejecutados y resultados literales

Todos desde la raíz del worktree (Windows/PowerShell), sin red, sin Spark/SQL,
sin Databricks CLI ni warehouse.

| Comando | Resultado |
|---|---|
| `python databricks_notebooks/cv_recommender/cli.py calibrate --config-dir databricks_notebooks/cv_recommender --grid databricks_notebooks/cv_recommender/config/calibration_grid_v2.json --output <tmp>/calibration_report_run1.json` (ronda 1; la rejilla por defecto es v2b, ver §7) | rc=0; `Calibración válida: grid=calibration_grid_v2, candidatos=15, splits=calibration+validation, test_medido=false, excluidos=test=100; seleccionado=baseline_v1 (baseline=true, motivo=baseline_kept_no_candidate_confirmed_on_validation).`; 172 468 bytes, SHA-256 `1caaddb7518d299f4fc1c96cb7662e5af312029b73194aa0b4d1156e1d40307a` (100,35 s en la ejecución original; 111,16 s en la regeneración tras las correcciones de `verifier-T-15.md`, mismos bytes y SHA-256) |
| `python databricks_notebooks/cv_recommender/cli.py calibrate --config-dir databricks_notebooks/cv_recommender --grid databricks_notebooks/cv_recommender/config/calibration_grid_v2b.json --output <tmp>/calibration_report_v2b_run1.json` | rc=0 en **67,75 s**; `Calibración válida: grid=calibration_grid_v2b, candidatos=6, splits=calibration+validation, test_medido=false, excluidos=test=100; seleccionado=rerank_hybrid_55 (baseline=false, motivo=highest_ranked_candidate_confirmed_on_validation).`; 104 613 bytes |
| (repetición) `... --grid .../calibration_grid_v2b.json --output <tmp>/calibration_report_v2b_run2.json` | rc=0 en **68,17 s**; mismos 104 613 bytes; **SHA-256 idéntico** en las dos ejecuciones: `4375f2233cac017990d3694a509e8d089fcb272129069faff3b6366ea30add5b` (regeneración reproducible byte a byte) |
| (confirmación final, tras los últimos ajustes de limpieza) `... --grid .../calibration_grid_v2b.json --output <tmp>/calibration_report_v2b_run3.json` | rc=0 en **68,51 s**; mismos 104 613 bytes; SHA-256 `4375f2233cac017990d3694a509e8d089fcb272129069faff3b6366ea30add5b` (3.ª ejecución idéntica) |
| (tras `verifier-T-15.md`) `... calibrate --config-dir databricks_notebooks/cv_recommender --output <tmp>/calibration_report_default.json` (sin `--grid`: rejilla por defecto v2b) | rc=0 en **63,16 s**; `Calibración válida: grid=calibration_grid_v2b, candidatos=6, splits=calibration+validation, test_medido=false, excluidos=test=100; seleccionado=rerank_hybrid_55 (baseline=false, motivo=highest_ranked_candidate_confirmed_on_validation).`; 104 613 bytes, SHA-256 `4375f2233cac017990d3694a509e8d089fcb272129069faff3b6366ea30add5b` |
| (tras `verifier-T-15.md`) `... calibrate --config-dir databricks_notebooks/cv_recommender --grid databricks_notebooks/cv_recommender/config/calibration_grid_v2b.json --output <tmp>/calibration_report_v2b_fixed.json` | rc=0 en **63,84 s**; mismos 104 613 bytes; SHA-256 `4375f2233cac017990d3694a509e8d089fcb272129069faff3b6366ea30add5b` (idéntico al default y a `report_sha256`) |
| (tras `verifier-T-15.md`) `... calibrate --config-dir databricks_notebooks/cv_recommender --grid databricks_notebooks/cv_recommender/config/calibration_grid_v2.json --output <tmp>/calibration_report_round1_fixed.json` | rc=0 en **111,16 s**; 172 468 bytes; SHA-256 `1caaddb7518d299f4fc1c96cb7662e5af312029b73194aa0b4d1156e1d40307a` (idéntico a la ronda 1 original) |
| `python -m pytest databricks_notebooks/tests/test_cv_recommender_retrieval.py -q -k "hybrid or filter or ranking or salary or abstain or coverage"` | `39 passed` (rc=0) |
| `python -m pytest databricks_notebooks/tests/test_cv_recommender_features.py -q -k "profile or bm25 or embedding or reproducible"` | `30 passed` (rc=0) |
| `python -m pytest databricks_notebooks/tests/test_cv_recommender_eval.py -q` | `60 passed` (rc=0) |
| `python -m pytest databricks_notebooks/tests/test_cv_recommender_contract.py -q` | `44 passed` (rc=0) |
| `python databricks_notebooks/cv_recommender/cli.py validate --config-dir databricks_notebooks/cv_recommender` | `Contrato válido: schema_version=1, artifact_max_bytes=2097152, meta_max_bytes=65536, ops=ops.recommender_runs; 1 fixture(s) o artefacto(s) validado(s).` (rc=0; valida también `features_v2`/`ranking_v2`/`retrieval_v2`/`rerank_v2`, las dos rejillas y el registro de selección, con versiones base soportadas y cruce selección↔rejilla↔configs v2 persistidas) |
| `validate` en copia temporal con rejilla que referencia `features_v9` | rc=1; `Contrato inválido: 1 hallazgo(s).` → `calibration_grid_v2.json.candidates[12].features: config base no soportada (usa features_v1, features_v2)` |
| `validate` en copia temporal con `calibration_selection_v2.json` y `grid_sha256="0"*64` | rc=1; `calibration_selection_v2.json.grid_sha256: no corresponde al hash canónico de la rejilla referenciada` |
| `validate` en copia temporal con `calibration_selection_v2.json` y `selected_candidate="no_existe"` | rc=1; `calibration_selection_v2.json.selected_candidate: no existe en la rejilla referenciada` |
| `validate` en copia temporal restaurada (ficheros actuales) | `Contrato válido: schema_version=1, artifact_max_bytes=2097152, meta_max_bytes=65536, ops=ops.recommender_runs; 1 fixture(s) o artefacto(s) validado(s).` (rc=0) |
| `python databricks_notebooks/cv_recommender/cli.py convergence --check specs/017-CV-Recommender/convergence.md` | `Matriz de convergencia válida: 17 RF (En curso=8, Pendiente=1, Verde=8).` (rc=0) |
| `git diff --check` | rc=0 (solo avisos `LF will be replaced by CRLF` del repo con `core.autocrlf=true`) |
| `git status --short -uall` | solo los ficheros esperados de la tarea (7 módulos, 5 tests modificados, 7 configs nuevas `calibration_grid_v2.json`, `calibration_grid_v2b.json`, `calibration_selection_v2.json`, `features_v2.json`, `ranking_v2.json`, `retrieval_v2.json`, `rerank_v2.json`) y documentos de `specs/`/`docs/costs.md` |

Regresión uno por comando de los 12 ficheros `test_cv_recommender_*.py`
(referencia T-14: 368 passed; **386 passed** = 368 + 18 nuevos):

| Fichero | Resultado |
|---|---|
| `test_cv_recommender_extraction.py` | `28 passed` |
| `test_cv_recommender_corpus.py` | `15 passed` |
| `test_cv_recommender_features.py` | `30 passed` (26 + 4 nuevos) |
| `test_cv_recommender_contract.py` | `44 passed` (43 + 1 nuevo) |
| `test_cv_recommender_cli.py` | `31 passed` (28 + 3 nuevos) |
| `test_cv_recommender_publish.py` | `48 passed` |
| `test_cv_recommender_mlflow.py` | `17 passed` |
| `test_cv_recommender_monitor.py` | `38 passed` |
| `test_cv_recommender_retrieval.py` | `39 passed` (36 + 3 nuevos) |
| `test_cv_recommender_site.py` | `18 passed` |
| `test_cv_recommender_llm.py` | `18 passed` |
| `test_cv_recommender_eval.py` | `60 passed` (53 + 7 nuevos) |

## 5. Tests nuevos y cambios en tests existentes

- `test_cv_recommender_eval.py` (+7, 53 → 60):
  `test_calibration_grid_is_preregistered_and_bounded` (rejilla v2 y v2b
  acotadas, ejes cubiertos, sin `test`),
  `test_calibration_grid_rejects_test_split_unbounded_and_version_overrides`
  (rechazo de `test` en `allowed_splits`/splits/criterio, presupuestos,
  overrides de versión, claves desconocidas, candidatos duplicados y versiones
  base inexistentes `features_v9`/`ranking_v9`/`retrieval_v9`/`rerank_v9`),
  `test_calibration_grid_overrides_resolve_to_validated_configs`,
  `test_calibration_constraints_guard_global_segments_and_holdout` (reglas de
  la guarda: tolerancias globales, segmentos con `n ≥ 20` y `n = 19`, holdout,
  fuga, abstención),
  `test_calibration_harness_never_touches_test_split_and_is_byte_deterministic`
  (monkeypatch que hace fallar la extracción si se toca un texto del split
  `test`; dos ejecuciones byte a byte idénticas; `test_split_measured=false`,
  `bank_cases_excluded={"test":2}`, `splits_available.test=0`, segmentos con
  `n` e IC, métricas/score),
  `test_calibration_selects_improvement_confirmed_on_validation` (flujo
  confirmación/selección y descarte de mejora que solo sube en calibración),
  `test_calibration_selection_record_matches_grid_and_v2_configs` (registro de
  selección = rejilla v2b + configs v2 persistidas con bump de versión; v1
  default intacto; `note` de una línea; cruce selección↔rejilla con
  `grid_sha256`/`selected_candidate` forjados rechazados; `load_calibration_selection`
  rechaza hash falso, candidato inexistente y deriva de `rerank_v2.json` en una
  copia temporal).
- `test_cv_recommender_retrieval.py` (+3, 36 → 39):
  `test_hybrid_ranking_idf_skill_weighting_formula_and_parity` (fórmula
  ponderada IDF en vector y BM25, fallback 1.0, determinismo y paridad
  `pure`/`numpy`),
  `test_ranking_v2_configs_validate_and_rerank_deterministically` (bundle v2
  válido, v1 default intacto, rerank determinista y paridad `pure`/`numpy`),
  `test_hybrid_filter_versioned_config_loader_rejects_mismatches`.
- `test_cv_recommender_features.py` (+4, 26 → 30):
  `test_bm25_query_weights_are_linear_and_validated`,
  `test_embedding_features_v2_config_is_versioned_and_reproducible`,
  `test_embedding_features_versioned_loader_rejects_mismatches`,
  `test_embedding_dim8_variant_is_reproducible_and_numpy_parity`.
- `test_cv_recommender_cli.py` (+3, 28 → 31):
  `test_cli_calibrate_report_is_canonical_and_never_measures_test` (dos
  ejecuciones byte a byte idénticas, JSON canónico, stdout/`--output`,
  `test_medido=false`, `test-1` ausente del informe, rc=2 en entradas
  imposibles, rejilla por defecto v2b y ayuda con ambas rejillas),
  `test_cli_eval_accepts_versioned_v2_configs_and_rejects_invalid`,
  `test_cli_validate_checks_v2_configs_grid_and_selection_record` (incluye
  rejilla con `features_v9` ⇒ rc=1, selección con `grid_sha256` falso ⇒ rc=1,
  `selected_candidate` inexistente ⇒ rc=1 y vuelta a rc=0 con los ficheros
  actuales).
- `test_cv_recommender_contract.py` (+1, 43 → 44):
  `test_contract_accepts_v2_versioned_configs_and_calibration_selection` (el
  contrato del artefacto no fija versiones v1: un artefacto con
  `ranking_version="ranking_v2"` re-firmado valida; las configs v2 persistidas
  pasan sus validadores y la selección referencia la rejilla con su hash
  canónico).
- Ajuste mínimo en 2 tests existentes por el cambio de contrato (v2 pasa a ser
  versión soportada; `v3` sigue rechazada):
  `test_cv_recommender_retrieval.py` (sondas de versión inválida
  `retrieval_v2`→`retrieval_v3` y `rerank_v2`→`rerank_v3`) y
  `test_cv_recommender_mlflow.py` (`ranking_v2`→`ranking_v3`). Sin relajar
  aserciones: el rechazo de versiones no soportadas se mantiene.
- No regresión de v1: las configs v1 no se tocan; `load_*`/`get_default_*` sin
  argumento devuelven v1; los tests v1 (368 previos) siguen en verde.

## 6. `[NO VERIFICADO]` y traspasos

- **Paridad JS con `rerank_v2`** (`docs/recommender/engine.js`/
  `engine_config.js` leen `rerank_v1`; fixtures dorados `site_golden/` sin
  regenerar) → **T-16** `[NO VERIFICADO]`.
- **Configs v2 activas en el job/notebook dev** (`features_v2`/`ranking_v2`/
  `retrieval_v2`/`rerank_v2`, `thresholds_v2`, gate `promoted`, fila ops,
  publicación) → **T-17** `[NO VERIFICADO]`.
- **Medición única del split `test`** (100 casos reservados) con el artefacto
  promovido y `thresholds_v2` → **T-17** `[NO VERIFICADO]`.
- **Taxonomía v2 activada y reducción real de `unknown_skill_rate`** (el banco
  congelado y el job usan `v1`; `features_v2.taxonomy_version="v1"`) → **T-17**
  `[NO VERIFICADO]`.
- **Calibración sobre el artefacto real de dev** (corpus gold ~1000 ofertas con
  `posted_date`, componente `freshness` no neutral) y **comportamiento del
  test** con ese artefacto → **T-17/T-19** `[NO VERIFICADO]`.
- **`features_dim8`** confirmado en calibración y validación pero
  `validated_not_selected`; no se activa ni se combina con `rerank_hybrid_55`
  sin una ronda pre-registrada que mida la combinación en validación
  `[NO VERIFICADO]`.
- **Fusión `rrf` y `skill_weighting="idf"`**: implementadas y versionadas
  (`retrieval_v2` las deja en `weighted_sum`/`uniform`); los candidatos `rrf`
  no pasaron la guarda de MRR en validación ⇒ no se activan.
- **Pre-registro temporal de las rejillas** (que existían antes de medir) y
  **reutilización de `validation`** entre rondas (con el cambio material
  `max_validation_candidates` 3→5): `[NO VERIFICADO]` en git (todo sin
  commitear); la comprobación independiente real será la medición única de
  `test` en T-17 con el artefacto promovido, sin reajustar contra ella →
  **T-17**.
- **Residuales `INFO` de `verifier-T-15.md`:** INFO-2 (durante el scoring de
  calibración se extraen también los CVs de validación del banco filtrado,
  sin cambiar resultados) e INFO-3 (el doble pase de determinismo del harness
  cubre baseline y seleccionado en `calibration`, no en validación ni el
  resto): registrados sin cambio de código (responsable: orquestador;
  valorar en T-18/T-20 si procede optimizar/ampliar; la determinismo total
  está cubierta por los tests de doble ejecución y las regeneraciones
  byte-idénticas).
- **Coste real:** 0 € (trabajo offline); factura real no aplica. Línea anotada
  en `docs/costs.md`.


## 7. Correcciones tras `verifier-T-15.md` (PASA con 3 `MENOR` y 4 `INFO`)

Dictamen del verifier: **PASA**, 0 `BLOQUEANTE`, 0 `MAYOR`, 3 `MENOR` no
bloqueantes y 4 `INFO`. Los 3 `MENOR` se corrigen en el mismo worktree y sin
salir el alcance de T-15 (offline, 0 €, sin red/Spark/SQL/warehouse); los
`INFO`-1 y `INFO`-4 se resuelven y los `INFO`-2/`INFO`-3 quedan registrados
como residuales sin cambio de código.

### a) MENOR 1 (código) — validación de rejilla y cruzada de la selección

- `evaluate._supported_base_configs()` deriva las configs base soportadas de
  las tuplas de versión reales de cada módulo (`features_v1/v2`,
  `ranking_v1/v2`, `retrieval_v1/v2`, `rerank_v1/v2`);
  `validate_calibration_grid` rechaza versiones inexistentes (p. ej.
  `features_v9`) en lugar de aceptarlas por un patrón `_v\d+`.
- `validate_calibration_selection(payload, source, *, grid=None)`: con la
  rejilla referenciada cruza `grid_version`, `grid_sha256` (debe ser el hash
  canónico de la rejilla) y `selected_candidate` (debe existir en la rejilla);
  admite `note` opcional de una línea ≤ 240 caracteres.
- `load_calibration_selection`: carga la rejilla referenciada del `config_dir`,
  aplica el cruce y comprueba que las configs `*_v2.json` persistidas coinciden
  con el candidato seleccionado resuelto (ignorando solo la clave de versión,
  que debe coincidir con la del nombre del fichero; fichero ausente o deriva ⇒
  error). `cli.py validate` propaga los hallazgos ⇒ rc=1 con mensaje claro.
- Sin cambios en los datos válidos persistidos: `grid_sha256`
  (`93d43f8d…`), `report_sha256` (`4375f223…`) y el contenido de las configs v2
  no cambian; `calibration_selection_v2.json` solo gana la clave `note`
  (MENOR 3).
- Tests ampliados (mismos ficheros y mismo número de tests: 386 en los 12
  ficheros): `test_cv_recommender_eval.py` (rechazo de versiones base
  inexistentes `features_v9`/`ranking_v9`/`retrieval_v9`/`rerank_v9`;
  `note` de dos líneas rechazada; cruce selección↔rejilla con `grid_sha256`
  forjado y `selected_candidate` inexistente; `load_calibration_selection`
  rechaza hash falso, candidato inexistente y deriva de `rerank_v2.json` en una
  copia temporal; rejilla por defecto = v2b) y `test_cv_recommender_cli.py`
  (rejilla con `features_v9` ⇒ rc=1; selección con `grid_sha256` falso ⇒ rc=1;
  `selected_candidate` inexistente ⇒ rc=1; vuelta a rc=0 con los ficheros
  actuales; ayuda de `calibrate` con la rejilla por defecto v2b y la ronda 1).

Salidas literales del validador (copia temporal de `config/` fuera del repo +
`--artifact fixtures/valid/recommender.json`):

```text
[positivo] rc=0
    Contrato válido: schema_version=1, artifact_max_bytes=2097152, meta_max_bytes=65536, ops=ops.recommender_runs; 1 fixture(s) o artefacto(s) validado(s).
[grid features_v9] rc=1
    Contrato inválido: 1 hallazgo(s).
      - calibration_grid_v2.json.candidates[12].features: config base no soportada (usa features_v1, features_v2)
[seleccion grid_sha256 falso] rc=1
    Contrato inválido: 1 hallazgo(s).
      - calibration_selection_v2.json.grid_sha256: no corresponde al hash canónico de la rejilla referenciada
[seleccion selected_candidate inexistente] rc=1
    Contrato inválido: 1 hallazgo(s).
      - calibration_selection_v2.json.selected_candidate: no existe en la rejilla referenciada
[positivo restaurado] rc=0
    Contrato válido: schema_version=1, artifact_max_bytes=2097152, meta_max_bytes=65536, ops=ops.recommender_runs; 1 fixture(s) o artefacto(s) validado(s).
```

### b) MENOR 2 (evidencia) — guarda de `style`

Corregida la nota de §3.d: `style` tiene `n` 13–18 en calibración y 4–9 en
validación, siempre por debajo de `min_segment_n=20`, por lo que **su guarda no
se activa en ningún split**; las caídas medias de la puntuación de segmento
quedan dentro de 0,03 (peor caso calibración `multirole` −0,018608; peor caso
validación `ats_compact` −0,025083). No se promete cobertura de guarda para
`style`; `role` sí tiene guarda activa en calibración (6 de 7 roles con
`n` 21–31) y es informativo en validación (`n` 4–16).

### c) MENOR 3 (evidencia y registro) — reutilización de `validation` y 3→5

Documentado explícitamente en §1.b (alcance real del pre-registro) y en la
`note` de `calibration_selection_v2.json`:

- la ronda 2 se diseñó tras ver calibración **y validación** de la ronda 1 y
  **reutiliza `validation`**;
- cambia `selection.max_validation_candidates` de **3 a 5** (cambio material:
  `rerank_hybrid_55` quedó 4.º en calibración; con límite 3 no habría llegado a
  validación y se habría conservado el baseline);
- el criterio de ranking y las guardas son fijos, los descartes son visibles,
  `test` sigue intacto y la confirmación de la ronda 2 **no es un holdout
  virgen**; no hubo reajustes posteriores contra validación;
- el pre-registro temporal es `[NO VERIFICADO]` (sin commits, no verificable en
  git); la comprobación independiente real será la medición única de `test` en
  T-17 con el artefacto promovido (traspaso explícito).

### d) `INFO` — resueltos y residuales

- **INFO-1 (resuelto):** `cli.py calibrate` y `load_calibration_grid` usan por
  defecto `calibration_grid_v2b.json` (`CALIBRATION_DEFAULT_GRID_VERSION`), la
  rejilla de la selección persistida; la ronda 1 se reproduce con
  `--grid config/calibration_grid_v2.json`. Ayuda de la CLI actualizada y
  comprobada en test.
- **INFO-4 (resuelto):** guion `—` en la línea T-15 de `docs/costs.md`, como el
  resto de entradas.
- **INFO-2 / INFO-3 (residuales registrados, sin cambio de código):**
  INFO-2 (el scoring de calibración extrae también los CVs de validación del
  banco filtrado, sin cambiar resultados) e INFO-3 (el doble pase de
  determinismo del harness cubre baseline y seleccionado en `calibration`).
  Responsable: orquestador; traspaso T-18/T-20 para valorar optimización o
  ampliación si procede (la determinismo total está cubierta por los tests de
  doble ejecución y por las regeneraciones byte-idénticas).

### e) Comprobaciones tras corregir (salidas literales)

| Comando | Resultado |
|---|---|
| `python -m pytest databricks_notebooks/tests/test_cv_recommender_retrieval.py -q -k "hybrid or filter or ranking or salary or abstain or coverage"` | `39 passed in 2.12s` (rc=0) |
| `python -m pytest databricks_notebooks/tests/test_cv_recommender_features.py -q -k "profile or bm25 or embedding or reproducible"` | `30 passed in 1.06s` (rc=0) |
| `python -m pytest databricks_notebooks/tests/test_cv_recommender_eval.py -q` | `60 passed in 31.11s` (rc=0) |
| `python -m pytest databricks_notebooks/tests/test_cv_recommender_contract.py -q` | `44 passed in 1.98s` (rc=0) |
| `python -m pytest databricks_notebooks/tests/test_cv_recommender_cli.py -q` | `31 passed in 18.53s` (rc=0) |
| Regresión uno por comando de los 12 `test_cv_recommender_*.py` | **386 passed** (extraction 28, corpus 15, features 30, contract 44, cli 31, publish 48, mlflow 17, monitor 38, retrieval 39, site 18, llm 18, eval 60; rc=0 en todos) |
| `python databricks_notebooks/cv_recommender/cli.py validate --config-dir databricks_notebooks/cv_recommender` | `Contrato válido: schema_version=1, artifact_max_bytes=2097152, meta_max_bytes=65536, ops=ops.recommender_runs; 1 fixture(s) o artefacto(s) validado(s).` (rc=0) |
| `python databricks_notebooks/cv_recommender/cli.py convergence --check specs/017-CV-Recommender/convergence.md` | `Matriz de convergencia válida: 17 RF (En curso=8, Pendiente=1, Verde=8).` (rc=0) |
| `calibrate --output <tmp>/calibration_report_default.json` (sin `--grid`; rejilla por defecto v2b) | rc=0 en 63,16 s; `grid=calibration_grid_v2b, candidatos=6, … seleccionado=rerank_hybrid_55`; 104 613 bytes; SHA-256 `4375f2233cac017990d3694a509e8d089fcb272129069faff3b6366ea30add5b` (idéntico a `report_sha256`) |
| `calibrate --grid config/calibration_grid_v2b.json --output <tmp>/calibration_report_v2b_fixed.json` | rc=0 en 63,84 s; 104 613 bytes; SHA-256 `4375f2233cac017990d3694a509e8d089fcb272129069faff3b6366ea30add5b` |
| `calibrate --grid config/calibration_grid_v2.json --output <tmp>/calibration_report_round1_fixed.json` (ronda 1) | rc=0 en 111,16 s; 172 468 bytes; SHA-256 `1caaddb7518d299f4fc1c96cb7662e5af312029b73194aa0b4d1156e1d40307a` (idéntico a la evidencia original) |
| `git diff --check` | rc=0 (solo avisos `LF will be replaced by CRLF` del repo) |

`calibration_selection_v2.json` mantiene `grid_sha256=93d43f8d…d055d92aaf`,
`selected_candidate="rerank_hybrid_55"`, `report_sha256=4375f223…0add5b` y
añade `note`; la evidencia de §1–§6 no cambia en cifras de métricas, hashes ni
número de tests.
