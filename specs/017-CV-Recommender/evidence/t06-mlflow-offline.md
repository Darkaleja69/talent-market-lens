# Entrenamiento reproducible y MLflow tracking/registry offline — T-06 (spec 017)

- **Fecha:** 2026-12-27
- **Rama / worktree:** `spec/017-cv-recommender` · `talent-market-lens-017`
- **Alcance:** pipeline puro de entrenamiento en memoria (perfiles → features/
  embeddings → evaluación offline → artefacto candidato y `eval_report.json`),
  versión determinista del modelo, configuración versionada de pesos de
  ranking, adaptador MLflow/registry con interfaz inyectable, cliente real de
  Databricks con import perezoso, fallback local versionado con manifiesto y
  tests offline. Sin `publish.py`, gate, promoción/rollback, notebook, bundle,
  job ni run real (T-07/T-08).
- **Coste:** **0 €**. Solo librería estándar + `pytest` en tests; sin red, sin
  CLI de Databricks, sin SQL warehouse, sin Spark, sin run/job/deploy y sin
  `mlflow` ni `numpy` obligatorios (`numpy` solo opcional preexistente en
  `embedding.py`; el camino usado es `backend="pure"`).
- **Saneado:** sin tokens, SAS, claves, correos reales, PII, identificadores ni
  rutas absolutas. Los CV y ofertas usados son fixtures sintéticos; los tests de
  fuga usan marcadores sintéticos que no se persisten en artefactos, manifiesto,
  alias ni mensajes de error.

## 1. Fuentes y alcance

- `docs/constitution.md`: stack simple (stdlib; `pytest` solo en tests), lógica
  en módulos comprobables, tests por cambio funcional, identificadores y
  comentarios en inglés, mensajes de usuario en español.
- `specs/017-CV-Recommender/spec.md`: RF-8 (tracking de params/métricas/
  artefactos y versión registrada con alias `challenger`, con alternativa
  versionada si el registry no está disponible). RF-9/RF-10/RF-11 solo como
  contexto de lo que no se implementa aquí (T-07/T-08).
- `specs/017-CV-Recommender/plan.md`: §2.1 (rutas, `mlflow_tracking.py`), §2.2
  (contrato/artefacto), §2.5 (tracking, registry, alias y alternativa
  versionada), §6 (0 €) y §7/§8 (`[NO VERIFICADO]` de runtime).
- `specs/017-CV-Recommender/tasks.md`: bloque T-06.
- `evidence/t01-gobierno.md` §5.1/§5.2/§7: spike de `numpy`/`mlflow`/registry/
  aliases y alternativa versionada; `evidence/t04-features.md` §8–§10 y
  `evidence/t05-eval.md` §2/§7–§8: artefacto, evaluación y traspasos.
- Código reutilizado sin modificar: `schema.py`, `contract.py`, `taxonomy.py`,
  `extract.py`, `features.py`, `embedding.py`, `evaluate.py`, `cli.py`,
  `config/contract_v1.json`, `config/features_v1.json`,
  `config/thresholds_v1.json`, `fixtures/offers/synthetic_offers.json`,
  `fixtures/synthetic_cvs/` y `fixtures/valid/`.

**Restricciones respetadas:** no se modificaron `spec.md`, `plan.md`,
`tasks.md`, `convergence.md`, `evidence.md`, `AGENTS.md`, `docs/**`,
`Prepare_Gold.py`, `ai_extraction/**`, `schema.py`, `contract.py`,
`taxonomy.py`, `extract.py`, `features.py`, `embedding.py`, `evaluate.py` ni
`cli.py`; no se añadieron dependencias; no hubo `git add`, commit, push, merge
ni tag. Ficheros nuevos UTF-8 sin BOM, LF y con salto final; el artefacto
canónico y los JSON canónicos son una línea sin salto final.

## 2. Ficheros, API, configuración y versiones

| Ruta | Contenido |
|---|---|
| `databricks_notebooks/cv_recommender/training.py` | Pipeline puro stdlib: validación de `ranking_v1.json`, linaje, versión/hash deterministas, construcción de perfiles/secciones/evaluación, artefacto candidato y reporte canónicos, `TrainingResult`. |
| `databricks_notebooks/cv_recommender/config/ranking_v1.json` | Config versionada de pesos de ranking (`ranking_version="ranking_v1"`, `weights={"bm25":0.6,"vector":0.4}`), validada estrictamente. No modifica el contrato ni configs existentes. |
| `databricks_notebooks/cv_recommender/mlflow_tracking.py` | Payload de tracking cerrado y escaneado, protocolo de cliente inyectable, cliente real de Databricks con import perezoso, fallback local versionado con manifiesto/alias, orquestación `log_training_run` y errores tipados saneados. |
| `databricks_notebooks/tests/test_cv_recommender_mlflow.py` | 17 tests offline; todos los nombres incluyen `log`, `register`, `version` o `lineage` (el filtro `-k` oficial selecciona los 17). |
| `specs/017-CV-Recommender/evidence/t06-mlflow-offline.md` | Esta evidencia. |

**Constantes/versiones:** `training.RANKING_VERSION="ranking_v1"`,
`training.RANKING_CONFIG_FILENAME="ranking_v1.json"`,
`training.GATE_STATUS_CHALLENGER="challenger"`,
`training.TRACKING_PARAM_KEYS` (16 claves), `taxonomy_version="v1"`,
`features_version="v1"`, `thresholds_version="thresholds_v1"`, `schema_version=1`,
`embedding_dim=4`, `seed=42`, `scale=1000`, `k1=1.5`, `b=0.75`,
`bank_version="synthetic_cvs_v1"`. En `mlflow_tracking`:
`EXPERIMENT_NAME="talent-market-lens/cv-recommender"`,
`TRACKING_URI="databricks"`, `REGISTRY_URI="databricks-uc"`,
`MODEL_NAME="talent_market_lens_cv_recommender"`, `MODEL_SCHEMA="ops"`,
`DEFAULT_MODEL_CATALOG="job_offers"`, `CHALLENGER_ALIAS="challenger"`,
`ARTIFACT_FILENAMES=("recommender.json","eval_report.json")`,
`MANIFEST_FILENAME="manifest.json"`, `MANIFEST_KEYS` (19 claves) y
`ALIAS_POINTER_KEYS` (8 claves).

**API pública de `training.py`:**

- `TrainingError(ValueError)`: mensajes legibles en español.
- **Ranking:** `validate_ranking_config(payload, source="ranking_v1.json") -> list[str]`,
  `load_ranking_config(config_dir=None) -> dict` (JSON estricto: rechaza claves
  duplicadas y `NaN`/`Infinity`; raíz exactamente `ranking_version` y `weights`;
  `weights` exactamente `bm25` y `vector`, números finitos `>= 0`, no ambos 0),
  `get_default_ranking_config() -> dict` (copia independiente),
  `ranking_weights_from_config(config) -> dict` (`{"version":"ranking_v1",
  "bm25":0.6,"vector":0.4}`).
- **Linaje/versión:** `resolve_trained_at(data_date, trained_at=None) -> str`
  (`trained_at` inyectable; si falta se deriva `"<data_date>T00:00:00Z"`, sin
  reloj real), `compute_model_version(...) -> str`,
  `build_tracking_params(lineage) -> dict[str,str]`.
- **Contenedor:** `TrainingResult` (dataclass congelada) con `artifact`,
  `artifact_bytes`, `report`, `report_bytes`, `params`, `metrics`, `lineage`,
  `model_version`, `content_sha256`, `bank_version` y propiedad
  `artifact_size_bytes`.
- **Entrenamiento:** `train_candidate(offers, bank, taxonomy, *,
  contract_config, features_config, thresholds, ranking_config, data_date,
  git_commit, trained_at=None, backend="pure", today=None) -> TrainingResult`.
  Todas las configs, taxonomía, banco y linaje son explícitos; el núcleo no lee
  disco, reloj, red ni Spark. `today` para `contract.validate_artifact` es
  inyectable y por defecto `data_date`.

**API pública de `mlflow_tracking.py`:**

- `MlflowTrackingError(ValueError)` y `LocalRegistryError(MlflowTrackingError)`.
- `TrackingClient(Protocol)` con `start_run(experiment_name)`,
  `log_params(run_id, params)`, `log_metrics(run_id, metrics)`,
  `log_artifacts(run_id, artifacts)`,
  `register_model_version(model_name, run_id, artifact_path)`,
  `set_model_alias(model_name, alias, version)` y `end_run(run_id)`.
- `TrackingPayload`, `TrackingOutcome`, `LocalVersion`.
- `registered_model_name(catalog="job_offers") -> str` (nombre UC de tres
  partes `<catalog>.ops.talent_market_lens_cv_recommender`; catálogo validado),
  `build_tracking_payload(result) -> TrackingPayload`,
  `validate_manifest(payload, source="manifest.json") -> list[str]`,
  `validate_alias_pointer(payload, source="alias.json") -> list[str]`.
- `LocalArtifactRegistry(root)` con `publish(result, *, model_name,
  alias="challenger") -> LocalVersion`, `load_alias(model_name, alias) -> dict`
  y `load_manifest(model_name, version) -> dict`.
- `DatabricksMlflowClient()` con los métodos del protocolo (import perezoso de
  `mlflow` y `MlflowClient` dentro de `_load`, invocado solo en métodos).
- `log_training_run(result, *, client=None, catalog="job_offers",
  fallback_registry=None, experiment_name=EXPERIMENT_NAME) -> TrackingOutcome`.

## 3. Reglas exactas

### 3.1 Pipeline y evaluación

- **Entradas:** ofertas (fixture sintético de 16 ofertas o corpus inyectado),
  `SyntheticBank` cargado, `Taxonomy` explícita, configs de contrato/features/
  umbrales/ranking y metadatos de linaje `data_date` (`YYYY-MM-DD`), `git_commit`
  (hex 7–40) y `trained_at` ISO-8601 UTC inyectable.
- **Pasos en memoria:** `features.build_offer_profiles` (ordenadas por `job_id`)
  → `embedding.build_model_sections(..., backend="pure",
  ranking_weights=ranking_v1)` → artefacto provisional para evaluar con
  `evaluate.evaluate_bank(bank, artifact, tax, thresholds)` →
  `gate_metrics` = métricas numéricas del reporte sin `determinism_ok` (7 claves
  en el evaluador actual: `recall_at_10`, `precision_at_5`, `mrr`,
  `ndcg_at_10`, `skill_coverage`, `unknown_skill_rate`, `abstention_accuracy`)
  → `model_version` → artefacto final con `content_sha256` → validación
  `contract.validate_artifact` (con `raw_bytes`, `today` inyectable y límite de
  tamaño) → `features.scan_forbidden_content` sobre artefacto y reporte →
  segunda evaluación sobre el artefacto final → `schema.validate_eval_report`.
  Se comprueba que las métricas de ambas evaluaciones son idénticas.
- **Artefacto candidato:** claves exactas del allowlist de T-02
  (`schema_version`, `model_version`, `data_date`, `trained_at`, `git_commit`,
  `taxonomy_version`, `ranking_version`, `thresholds_version`, `embedding_dim`,
  `seed`, `gate_status="challenger"`, `gate_metrics`, `content_sha256`, `model`);
  sin `features_version` (va en params), sin texto libre, `description_clean`,
  PII ni `source_scraper`. `model` contiene las secciones de T-04 y
  `ranking_weights={"version":"ranking_v1","bm25":0.6,"vector":0.4}`.
- **`eval_report.json`:** `outcome.report` sin `details` (solo las claves
  obligatorias de `schema.validate_eval_report`); no contiene CV ni texto de
  banco. Serialización canónica UTF-8 (claves ordenadas, sin espacios,
  `allow_nan=False`) para ambos ficheros. Misma entrada → mismos bytes; el orden
  de las ofertas no cambia el resultado (perfiles ordenados por `job_id`).
- **Cifras del fixture de entrenamiento** (`data_date=2026-12-16`,
  `git_commit=1a2b3c4`, `trained_at=2026-12-16T02:30:00Z`, 16 ofertas):
  `model_version=v20261216-01c10dc8`,
  `content_sha256=5bd7c805050e2dc486ac27c5c7bddb2f7105db1c429ae5f5deef04b5e4112b7e`,
  artefacto **21 264 bytes** (< 2 MiB), reporte **379 bytes**, métricas línea
  base T-05 (`recall_at_10=0.983333`, `precision_at_5=0.293333`, `mrr=1.0`,
  `ndcg_at_10=0.944933`, `skill_coverage=0.880952`,
  `unknown_skill_rate=0.036364`, `abstention_accuracy=1.0`,
  `determinism_ok=true`), `passed=true`. El payload `model` es idéntico al de
  `fixtures/synthetic_cvs/artifact_fixture.json` (que conserva su propio
  `model_version`/hash de fixture).

### 3.2 Regla de `model_version`, `trained_at` y hashes

- **`model_version` = `v<YYYYMMDD de data_date>-<hash8>`**, con
  `hash8 = sha256(canonical_json(payload))[:8]` en hex minúscula y `payload`
  con exactamente estas claves: `schema_version`, `data_date`, `git_commit`,
  `taxonomy_version`, `features_version`, `ranking_version`,
  `thresholds_version`, `embedding_dim`, `seed`, `backend`, `bank_version`,
  `ranking_weights`, `model` y `gate_metrics`. `trained_at` no entra en el hash.
  Así, mismos datos/configs/linaje/métricas → misma versión; cambios de datos,
  contenido del modelo, `data_date`, commit, versiones, semilla, dimensión,
  banco o métricas de gate → versión nueva.
- **`trained_at`:** si se inyecta, se valida ISO-8601 UTC y se conserva
  (recortando espacios extremos); si es `None`, se deriva de forma fija
  `"<data_date>T00:00:00Z"`. El núcleo nunca llama al reloj.
- **`content_sha256`:** `contract.content_hash(artifact)` (SHA-256 del JSON
  canónico excluyendo `content_sha256` y `trained_at`). Cambiar solo
  `trained_at` mantiene `content_sha256` y `model_version`, pero cambia los
  bytes exactos del artefacto; la escritura versionada debe ser idempotente por
  contenido y no reescribir la versión existente.
- **`features_version`:** se registra en `params` y `lineage`; no se añade al
  artefacto (fuera del allowlist de T-02).

### 3.3 Contrato cerrado de tracking (`params`, `metrics`, `artifacts`)

- **`params` (16 claves, todos strings de una línea, ≤ 120 caracteres):**
  `data_date`, `git_commit`, `taxonomy_version`, `features_version`,
  `ranking_version`, `thresholds_version`, `model_version`, `schema_version`,
  `seed`, `embedding_dim`, `scale`, `backend`, `bank_version`, `k1`, `b`,
  `content_sha256`. Valores desde el linaje/artefacto; `content_sha256` es el
  hash canónico del artefacto. Sin secretos, PII, rutas ni valores no
  stringificables.
- **`metrics` (numéricas, sin strings):** todas las claves numéricas presentes
  en `report["metrics"]` (`recall_at_10`, `precision_at_5`, `mrr`,
  `ndcg_at_10`, `skill_coverage`, `unknown_skill_rate`, `abstention_accuracy`
  —o `abstention_rate` si el evaluador la emitiera—), `determinism_ok` codificado
  como entero **`1` = `true`, `0` = `false`**, y `artifact_size_bytes` (entero
  con el tamaño de `recommender.json`). Claves permitidas:
  `schema.EVAL_ALLOWED_METRICS ∪ {"artifact_size_bytes"}`.
- **`artifacts`:** `recommender.json` = bytes canónicos del artefacto
  candidato; `eval_report.json` = bytes canónicos del reporte de evaluación.
  Ambos se validan como JSON estricto canónico y se escanean contra la denylist;
  no se incluye `details` ni texto de CV.
- El adaptador reescanea params, artefactos y manifiesto/alias; cualquier
  hallazgo se rechaza con error saneado.

### 3.4 Adaptador MLflow, alias y fallback local

- **Secuencia del run (cliente inyectable):** `start_run(experimento)` →
  `log_params` → `log_metrics` → `log_artifacts` → `register_model_version`
  (`artifact_path="recommender.json"`) → `set_model_alias(nombre, "challenger",
  versión)` → `end_run`. El alias se valida y **solo** se asigna `challenger`;
  `champion` no se toca (la promoción es del gate de T-07).
- **Cliente real `DatabricksMlflowClient`:** `mlflow` y `MlflowClient` se
  importan únicamente dentro de `_load` (llamado por métodos en runtime); nunca
  a nivel de módulo. Configura `mlflow.set_tracking_uri("databricks")` y
  `mlflow.set_registry_uri("databricks-uc")`; reutiliza o crea el experimento
  `talent-market-lens/cv-recommender`; registra la versión con
  `MlflowClient.create_model_version` (`runs:/<run_id>/recommender.json`) y
  asigna el alias con `MlflowClient.set_registered_model_alias`. Este cliente no
  se ejecutó contra el workspace en T-06 (sin red); disponibilidad/versión de
  `mlflow` y permisos de UC quedan `[NO VERIFICADO]` hasta T-07.
- **Nombre de modelo:** `talent_market_lens_cv_recommender`; nombre UC de tres
  partes `<catalog>.ops.talent_market_lens_cv_recommender` con catálogo
  parametrizable (por defecto `job_offers`; dev usaría `job_offers_dev`). La
  ubicación exacta `<catalog>.ops.<modelo>`, permisos `CREATE MODEL`/`USE
  SCHEMA` y la versión de cliente MLflow son **propuesta provisional
  `[NO VERIFICADO]`** hasta el run real de T-07.
- **Fallback local (alternativa versionada):** `LocalArtifactRegistry(root)`
  escribe una versión inmutable en
  `<root>/models/<model_name>/<version>/recommender.json`,
  `eval_report.json` y `manifest.json` (JSON canónico), y actualiza el puntero
  `<root>/models/<model_name>/aliases/challenger.json`. El manifiesto declara 19
  claves cerradas: `model_name`, `version`, `alias` (`challenger`),
  `content_sha256`, `artifact_sha256` (SHA-256 de los bytes exactos),
  `size_bytes`, `data_date`, `trained_at`, `git_commit`, `schema_version`,
  `taxonomy_version`, `features_version`, `ranking_version`,
  `thresholds_version`, `embedding_dim`, `seed`, `backend`, `bank_version` y
  `metrics` (métricas de tracking, `determinism_ok` 1/0 y `artifact_size_bytes`
  coherente con `size_bytes`). El puntero de alias contiene 8 claves (`alias`,
  `model_name`, `version`, `content_sha256`, `artifact_sha256`, `size_bytes`,
  `data_date`, `git_commit`). Ninguno incluye rutas absolutas, secretos ni PII.
  - **Idempotencia:** misma versión/contenido (`content_sha256`) no duplica ni
    reescribe la versión existente; si el alias ya apunta a ella no reescribe el
    puntero. Contenido distinto con la misma versión se rechaza como
    inmutabilidad; contenido distinto con versión nueva crea un directorio nuevo
    y actualiza `challenger` sin tocar la versión anterior. Versión existente
    incompleta o corrupta (tamaño/SHA-256 del artefacto o bytes del reporte no
    coinciden) se rechaza con `LocalRegistryError` sin sobrescribir artefactos,
    manifiesto ni alias.
  - **Integridad del reporte:** en una versión existente, `eval_report.json`
    debe coincidir byte a byte con el reporte canónico determinista del payload
    (para el mismo artefacto y banco el reporte no cambia; no se añade ninguna
    clave al manifiesto cerrado de 19 claves); si está manipulado o vacío se
    rechaza como versión corrupta y el fichero manipulado queda intacto.
  - **Fallo del registry:** si el cliente falla (o no se pasa cliente) y hay
    `fallback_registry`, `log_training_run` publica la versión local y devuelve
    `TrackingOutcome(backend="local_fallback", manifest=...)`; si no hay
    fallback, o también falla el fallback, lanza `MlflowTrackingError` con
    mensaje genérico en español y sin encadenar el texto original (las pruebas
    inyectan credenciales/PII sintéticas en el error del cliente y comprueban
    que no aparecen en el error, outcome, manifiesto, alias ni artefactos).
  - **Desviación:** la alternativa versionada con manifiesto es la permitida
    por `plan.md` §2.5 y `evidence/t01-gobierno.md` §5.2 si el registry de UC no
    está disponible; su activación real y la desviación aprobada (si procede) se
    decidirán/registrarán en T-07 tras comprobar el registry en el run de dev.

## 4. Tests y comandos ejecutados

**Cobertura de `test_cv_recommender_mlflow.py` (17 tests, todos con una de las
subcadenas `log`, `register`, `version` o `lineage`):**

- (a) candidato válido contra el contrato y `eval_report` válido contra
  `schema.validate_eval_report`, métricas/línea base T-05, `model` igual al
  fixture, `gate_status="challenger"`, `gate_metrics` numéricas y hashes.
- (b) determinismo byte a byte de artefacto y reporte (dos ejecuciones, ofertas
  invertidas y subproceso con `PYTHONHASHSEED=1` vs `987654321`).
- (c) cliente falso recibe experimento, secuencia de llamadas, params cerrados,
  métricas (determinismo 1, `artifact_size_bytes`), artefactos canónicos sin
  `details` ni texto de CV y versión/alias.
- (d) nombre de modelo por catálogo, validaciones y alias `challenger` sin
  `champion`.
- (e) linaje (`data_date`, `trained_at` inyectado/derivado, versiones, commit,
  semilla, dimensión, escala, backend, k1/b, hashes/métricas coherentes),
  regla documentada de versión y reacción a cambios de linaje/contenido,
  validación de config de ranking y núcleo offline con disco/red bloqueados.
- (f) fallback local: layout, manifiesto cerrado, alias, idempotencia, versión
  nueva con contenido distinto, inmutabilidad/corrupción (incluido
  `eval_report.json` manipulado rechazado con `LocalRegistryError` sin
  sobrescribir ni crear/actualizar el alias), entradas inválidas y fallo del
  registry con/sin fallback.
- (g) ausencia de PII/secretos/rutas en params/métricas/artefactos/manifiesto/
  alias/mensajes de error con marcadores sintéticos y rechazo de params
  manipulados.
- (h) `mlflow`/`numpy` no obligatorios: AST de imports ejecutados en tiempo de
  importación (nivel de módulo, incluidos bloques `try`/`if` y cuerpos de
  clase, sin entrar en cuerpos de función) de `training.py` y
  `mlflow_tracking.py` sin `mlflow`, `numpy`, `pyspark`, `requests`, `urllib`,
  `http`, SDK Databricks, etc.; subproceso con
  `sys.meta_path` bloqueando `numpy`/`mlflow`; entrenamiento y cliente falso con
  `builtins.__import__` bloqueado; `DatabricksMlflowClient` sin `mlflow` lanza
  `MlflowTrackingError` saneado.
- (i) CLI existente: `validate`, `eval` y `convergence` sin cambios y sin
  `mlflow`.

**Subsanación de `verifier-T-06.md` (MENOR-1 e INFO-1):** en una versión local
existente, `LocalArtifactRegistry._publish` comprueba además que los bytes de
`eval_report.json` coincidan con los del reporte canónico determinista del
payload; si no coinciden se rechaza con `LocalRegistryError` ("... corrupta")
sin sobrescribir y sin tocar el manifiesto ni el alias. Test añadido:
`test_local_registry_version_rejects_tampered_eval_report_without_overwrite`
(manipula `eval_report.json` con `b"tampered-report"`, republica y verifica
error, contenido manipulado intacto, manifiesto/artefacto/alias sin cambios y
que un alias ausente no se crea). El chequeo AST de imports prohibidos recorre
también los imports de nivel de módulo dentro de `try`/`if` (sin entrar en
cuerpos de función, donde viven los imports perezosos de MLflow).

| Comando | Resultado literal |
|---|---|
| `python -m pytest databricks_notebooks/tests/test_cv_recommender_mlflow.py -q -k "log or register or version or lineage"` | **17 passed** (el filtro selecciona los 17 tests del fichero; `--collect-only` da 17 vs 17 del fichero completo) |
| `python -m pytest databricks_notebooks/tests/test_cv_recommender_mlflow.py -q` | **17 passed** |
| `python -m pytest databricks_notebooks/tests/test_cv_recommender_contract.py databricks_notebooks/tests/test_cv_recommender_extraction.py databricks_notebooks/tests/test_cv_recommender_features.py databricks_notebooks/tests/test_cv_recommender_eval.py -q` | **121 passed** (41 + 27 + 25 + 28) |
| `python databricks_notebooks/cv_recommender/cli.py validate --config-dir databricks_notebooks/cv_recommender` | rc=**0**; `Contrato válido: schema_version=1, artifact_max_bytes=2097152, meta_max_bytes=65536, ops=ops.recommender_runs; 1 fixture(s) o artefacto(s) validado(s).` |
| `python databricks_notebooks/cv_recommender/cli.py convergence --check specs/017-CV-Recommender/convergence.md` | rc=**0**; `Matriz de convergencia válida: 16 RF (En curso=1, Pendiente=12, Verde=3).` |
| `python databricks_notebooks/cv_recommender/cli.py eval --bank databricks_notebooks/cv_recommender/fixtures/synthetic_cvs --artifact databricks_notebooks/cv_recommender/fixtures/synthetic_cvs/artifact_fixture.json --require-thresholds` | rc=**0**; `Evaluación válida: model_version=v20261216-1a2b3c4d, data_date=2026-12-16, bank_version=synthetic_cvs_v1, thresholds_version=thresholds_v1; 30 consultas de recuperación (15 de banco + 15 holdout), 19 casos de abstención; umbrales cumplidos.` y métricas de línea base |
| `git diff --check` | rc=0, sin errores de whitespace |
| `git status --short` | solo ficheros nuevos sin seguimiento de T-06 (`config/ranking_v1.json`, `training.py`, `mlflow_tracking.py`, `test_cv_recommender_mlflow.py`, esta evidencia y `verifier-T-06.md`); sin `git add`/commit |

**Coste:** **0 €**; 0 ventanas SQL; 0 runs/jobs/deploy; sin red ni CLI de
Databricks; `numpy` local no fue necesario (backend puro) y `mlflow` no está
instalado ni se importó en los tests.

## 5. Traspasos a tareas posteriores

- **T-07 (run real de dev, gate, publicación, rollback y bundle):** ejecutar
  `DatabricksMlflowClient` real en el clúster del job (sin SQL warehouse) y
  verificar versión/disponibilidad de `mlflow`, `mlflow.log_text`,
  `MlflowClient.create_model_version`/`set_registered_model_alias`, permisos UC
  y nombre `<catalog>.ops.talent_market_lens_cv_recommender` (dev/prod);
  periodificar el catálogo en el notebook; implementar gate
  champion/challenger, `publish.py`, `meta.json` (`ModelArtifactMeta`),
  copia pública, idempotencia de publicación y rollback; registrar desviación
  aprobada si el registry no está disponible (usar `LocalArtifactRegistry`
  como alternativa versionada). `TrainingResult` ya expone artefacto/reporte
  canónicos, línea base, `metrics`, `params` y linaje; `log_training_run` ya
  acepta cliente real y fallback local. No leer `description_clean` ni usar SQL
  warehouse.
- **T-08 (monitorización/drift):** usar `result.report["metrics"]` (y
  `gate_metrics`), `params`/`lineage`, `content_sha256`/`artifact_size_bytes` y
  `outcome.backend` para la fila `ops.recommender_runs`; `details` de
  `evaluate_bank` aporta conteos/abstención/skills desconocidas/holdout si se
  necesita (sin texto de CV). Medir deriva con datos reales.
- **T-09 (retrieval/ranking/salarios/reporte):** consumir
  `config/ranking_v1.json`/`model.ranking_weights` y el artefacto del
  entrenamiento; mantener `params`/`metrics`/artefacto compatibles con este
  contrato y versionar cualquier nuevo peso/versión.
- **T-11 (página pública/paridad):** el artefacto publicado conserva la
  allowlist y `content_sha256`; `features_version` no viaja en el artefacto,
  solo en params; los fixtures sintéticos y métricas de línea base siguen siendo
  la referencia dorada.
- **T-13 (docs/CI/costs):** documentar `config/ranking_v1.json`, los comandos
  `test_cv_recommender_mlflow.py -k "log or register or version or lineage"`
  (17 tests) y la suite cv (121 + 17), el procedimiento de sonda de `mlflow`/
  registry sin SQL warehouse y la política de desviación/fallback; reflejar en
  `docs/RUNBOOK.md`/`docs/costs.md` el coste real cuando exista.

## 6. `[NO VERIFICADO]` y procedimiento (sin SQL warehouse)

| Punto `[NO VERIFICADO]` | Estado en T-06 | Cómo y cuándo se verifica |
|---|---|---|
| Versión/disponibilidad de `mlflow` y `numpy` en DBR 17.3 y métodos reales (`log_text`, `create_model_version`, alias UC) | No comprobado; solo tests offline con `mlflow` bloqueado y backend puro | Sonda en el run real de dev de T-07 en el clúster del job (sin SQL): imprimir `importlib.metadata.version("mlflow")`/`numpy` (sin secretos), crear run/versión/alias y leerlo con MLflow/REST gratuita; si falta, aplicar fallback puro/local y registrar desviación |
| Nombre/permisos del modelo en UC (`<catalog>.ops.talent_market_lens_cv_recommender`, `CREATE MODEL`/`USE SCHEMA`) | Propuesta provisional; sin ejecutar | T-07: lectura gratuita de grants/effective y run dev que registre versión/alias; comprobar con API REST/MLflow de solo lectura; no usar SQL warehouse |
| Escritura real del fallback local y manifiesto en el clúster o en Azure | Solo probado offline con `tmp_path` | T-07/T-11: ejecutar `LocalArtifactRegistry` sobre una ruta versionada acordada (`gold/recommender_model/...` o export) en el clúster del job, validar manifiesto/alias/hash y registrar evidencia; sin SQL |
| Métricas y tamaño del artefacto con el corpus real (`gold/web_export`/`pbi_export`) | Solo fixture sintético (21 264 bytes, línea base T-05) | T-07/T-11: entrenar/evaluar offline con el export real (descarga Parquet con SAS de solo lectura o notebook en clúster, nunca `description_clean` en artefacto/evidencia), medir tamaño/cobertura/métricas y revisar umbrales/presupuesto con la persona |
| Coste real del run incremental, DBU/VM y posible registry | 0 € en T-06; sin run | T-07/T-08: anotar estimado/real en `docs/costs.md`; confirmar `warehouses list` `STOPPED` antes/después (gratuito) y contrastar Azure Cost Analysis/Account Console; facturas reales `[NO VERIFICADO]` |
| Gate champion/challenger, publicación/`meta.json`, rollback y monitorización | Fuera de alcance de T-06 | T-07/T-08 con sus tests offline y run real de dev; registrar evidencia y desviaciones en `convergence.md`/`evidence/` |
