# Tarea del bundle, gate de promoción, publicación versionada y dev run #1 — T-07 (spec 017)

- **Fecha:** 2026-12-27
- **Rama / worktree:** `spec/017-cv-recommender` · `talent-market-lens-017`
- **Alcance:** gate de promoción con tolerancia versionada, publicación
  versionada/inmutable/idempotente (`recommender.json` + `meta.json` + copia
  pública + `latest` lógico), resolución validada de campeón (INFO-2), fail-soft
  de entrenamiento/registro/gate/publicación/promoción, wrapper
  `cv_recommender_build.ipynb`, tarea `Build_CV_Recommender` en
  `resources/elt.job.yml`, tests offline y **run real de dev #1** en Databricks
  (registro MLflow/UC y gate aplicado; sin SQL warehouse). No incluye
  `monitor.py`, `ops.recommender_runs`, drift ni rollback operativo (T-08), ni
  CLI/página/LLM (T-09..T-12).
- **Coste:** **~0,315 € estimados** en el bloque T-07 (5 ejecuciones parciales
  del job dev, 1 512,621 s a ~0,75 €/h; techo parcial 0,35 € no superado;
  factura real `[NO VERIFICADO]`). **0 ventanas SQL**; warehouse `STOPPED`
  (`num_clusters=0`) antes y después; deploy dev y creación de experimento y
  contenedor de modelo: 0 €. Anotado en `docs/costs.md`.
- **Saneado:** sin tokens, SAS, claves, correos, PII, rutas locales absolutas,
  `description_clean` ni identificadores sensibles de almacenamiento. Los
  datos de oferta usados son agregados/estructurados de `gold`; el banco de CV
  es sintético. Los ids de run/experimento/modelo/versión se registran como
  identificadores operativos saneados.

## 1. Fuentes y alcance

- `docs/constitution.md`: stdlib (pytest solo en tests), lógica en módulos
  comprobables, tests por cambio funcional, identificadores y comentarios en
  inglés, mensajes al usuario en español.
- `specs/017-CV-Recommender/spec.md`: RF-2, RF-8, RF-9, RF-10, RF-16; RF-11
  solo como contexto de lo que no se adelanta (T-08).
- `specs/017-CV-Recommender/plan.md`: §2.1/§2.2 (rutas y separación de
  copias), §2.4 (gate), §2.5 (MLOps/registry/publicación/rollback), §6
  (presupuesto), §7 (decisiones de T-01), §8 (`[NO VERIFICADO]`).
- `specs/017-CV-Recommender/tasks.md`: bloque T-07.
- Evidencia previa: `evidence/t01-gobierno.md` §5.1–§5.3/§7,
  `evidence/t02-contract.md`, `evidence/t06-mlflow-offline.md`,
  `verifier-T-06.md` (INFO-2 y traspasos).
- Código existente reutilizado sin modificar: `training.py`, `mlflow_tracking.py`,
  `contract.py`, `schema.py`, `evaluate.py`, `features.py`, `taxonomy.py`,
  `config/contract_v1.json`, `config/features_v1.json`,
  `config/ranking_v1.json`, `config/thresholds_v1.json`,
  `fixtures/synthetic_cvs/` y `resources/elt.job.yml` (solo se añadió la tarea
  y la dependencia de cierre).
- Patrones seguidos: `genie_ontology_apply.ipynb` (wrapper, sonda, resumen y
  `dbutils.notebook.exit`), `web_export_build.ipynb` (lectura Gold con Spark y
  escritura al prefijo del export), `Prepare_WEB_Export` (normalización de
  `GeoCountry` replicada en el adaptador).

**Restricciones respetadas:** no se modificaron `mlflow_tracking.py`,
`training.py`, `contract.py`, `schema.py`, `evaluate.py`, `cli.py`,
`taxonomy.py`, `features.py`, `Prepare_Gold.py`, `ai_extraction/**`,
`spec.md`, `plan.md`, `tasks.md`, `convergence.md`, `evidence.md` ni
`AGENTS.md`; no se añadieron dependencias; no se tocó producción; no se hizo
commit/push/tag. El deploy y los runs fueron solo en el workspace dev.

## 2. Ficheros nuevos o modificados

| Ruta | Contenido |
|---|---|
| `databricks_notebooks/cv_recommender/publish.py` | Núcleo puro offline: config de gate, paths del contrato, almacén de ficheros inyectable, validación de `latest`, resolución validada de campeón (latest y registro local), gate con tolerancia, construcción validada de artefacto promovido/`meta.json`/`latest`, publicación inmutable/idempotente y orquestación fail-soft `build_and_publish`. |
| `databricks_notebooks/cv_recommender/config/publish_v1.json` | Configuración versionada del gate: `publish_version="publish_v1"` y dirección/tolerancia por métrica (`higher_is_better` en las seis de `min`, `lower_is_better` en `unknown_skill_rate`, `must_be_true` en `determinism_ok`; tolerancia 0,01 y 0 en determinación). |
| `databricks_notebooks/cv_recommender_build.ipynb` | Wrapper de la tarea del job: widgets/parámetros, sonda saneada, lectura Gold con Spark, adaptación de perfiles, entrenamiento, tracker/registro real MLflow con subclase de `DatabricksMlflowClient`, gate/publicación y salida JSON fail-soft con código 0. |
| `resources/elt.job.yml` | Nueva tarea `Build_CV_Recommender` en `tm-lens-job`, tras `Gold_Complete_Catalog`/`Build_for_Web-Dashboard`, `timeout_seconds: 300`, sin SQL warehouse, params `catalog`, `storage_account`, `container`, `export_prefix`, `config_dir`, `experiment_name`, `run_id`, `job_id`, `git_commit`; `Publish_Run_Summary` la añade a su `depends_on` manteniendo `run_if: ALL_DONE`. |
| `databricks_notebooks/tests/test_cv_recommender_publish.py` | 36 tests offline (28 del run inicial + 6 del delta M-1/M-2/M-3 + 2 del segundo delta D-1/D-2); todos los nombres contienen una subcadena del filtro oficial. |
| `docs/costs.md` | Anotación del coste real/estimado T-07 y del procedimiento. |
| `specs/017-CV-Recommender/evidence/t07-publish.md` | Esta evidencia. |

**API pública de `publish.py`:**

- Excepciones: `PublishError`, `PublicationConflictError`, `StorageError`,
  `ChampionError` (mensajes legibles en español, sin rutas absolutas).
- Configuración: `validate_publish_config(payload, thresholds_config=None, source=...)`,
  `load_publish_config(config_dir=None, thresholds=None)`.
- Rutas: `normalize_export_prefix`, `versioned_artifact_path`,
  `versioned_meta_path`, `public_artifact_path`, `latest_path`.
- Almacén: protocolo `PublicationStorage` (`exists`, `read_bytes`,
  `write_bytes`) y `FileSystemPublicationStorage(root)` para tests/uso local
  (nunca incluye la ruta raíz en errores).
- Puntero lógico: `validate_latest_pointer(payload, config)`,
  `build_latest(meta, config)` (12 claves cerradas: `schema_version`,
  `model_version`, `gate_status`, `content_sha256`, `artifact_sha256`,
  `size_bytes`, `data_date`, `trained_at`, `git_commit`, `taxonomy_version`,
  `ranking_version`, `thresholds_version`).
- Campeón (INFO-2): `ChampionRecord`,
  `load_champion_from_storage(storage, config, *, today=None, clock=None)`,
  `load_champion_from_local_registry(registry, model_name, config, *, alias="challenger", today=None, clock=None)`.
- Gate: `GateDecision`, `assess_gate(metrics, thresholds_config, publish_config, *, candidate_version, champion=None)`.
- Publicación: `build_published_artifact(result, config, *, today=None, clock=None)`,
  `build_meta(result, artifact, artifact_bytes, config, *, previous_version=None, today=None, clock=None)`,
  `publish_versioned(result, *, storage, config, export_prefix, previous_version=None, today=None, clock=None)`.
- Orquestación: `PublicationOutcome`, `BuildOutcome` (con `to_dict()` saneado),
  `build_and_publish(*, contract_config, features_config, thresholds, ranking_config, publish_config=None, data_date, git_commit, offers=None, bank=None, taxonomy_obj=None, trained_at=None, backend="auto", today=None, clock=None, storage=None, export_prefix=None, catalog="job_offers", experiment_name=None, trainer=None, tracker=None, champion_loader=None, promote_champion=None, now=None)`.
  `today` explícito y `clock` (reloj inyectable para frescura; si ambos se
  omiten se usa la fecha UTC real) están disponibles en las funciones de
  publicación/campeón; `now` sigue siendo el reloj de la marca `decided_at`.

El módulo no importa `mlflow`, `numpy`, `pyspark`, `requests`, `urllib`,
`socket`, `subprocess` ni SDK de Databricks (ni a nivel de módulo ni en
funciones; `training`/`mlflow_tracking` se importan de forma perezosa solo si no
se inyectan `trainer`/`tracker`). Los relojes (`now` para la decisión y
`clock`/`today` para la frescura), el almacén, el trainer, el tracker, el
cargador de campeón y el hook de promoción son inyectables.

## 3. Regla exacta del gate y tolerancia

`config/publish_v1.json` declara por métrica dirección y tolerancia; se valida
contra `thresholds_v1.json` (mismas claves que `metric_bounds` y dirección
coherente con `min`/`max`/`equals`):

| Métrica | Umbral (`thresholds_v1`) | Dirección frente al campeón | Tolerancia |
|---|---|---|---|
| `recall_at_10` | `min 0.85` | `higher_is_better` | 0,01 |
| `precision_at_5` | `min 0.22` | `higher_is_better` | 0,01 |
| `mrr` | `min 0.85` | `higher_is_better` | 0,01 |
| `ndcg_at_10` | `min 0.8` | `higher_is_better` | 0,01 |
| `skill_coverage` | `min 0.8` | `higher_is_better` | 0,01 |
| `unknown_skill_rate` | `max 0.08` | `lower_is_better` | 0,01 |
| `abstention_accuracy` | `min 0.9` | `higher_is_better` | 0,01 |
| `determinism_ok` | `equals true` | `must_be_true` | 0 |

- El candidato debe superar **todas** las reglas de `thresholds_v1` mediante
  `evaluate.check_thresholds` (`determinism_ok` obligatorio `true`; el resto
  incluye `unknown_skill_rate` con `max`).
- Si existe campeón validado, para cada métrica numérica presente en ambos:
  `candidate >= champion - tolerance` (higher) o
  `candidate <= champion + tolerance` (lower), con tolerancia **inclusiva** y
  épsilon numérico `1e-9` para absorber redondeo IEEE. Una métrica ausente en
  el campeón (p. ej. `determinism_ok` en `meta.json` numérico) no es base de
  regresión; `determinism_ok` ya es obligatorio por umbrales.
- Si falla cualquier umbral o hay regresión: `gate_status="rejected"`, no se
  publica nada (ni versión, ni `meta.json`, ni copia pública, ni `latest`), no
  se promociona `champion` y se conserva el campeón existente. La decisión
  retornada incluye `threshold_failures`, `regressions`, `reason` (recortado a
  120 caracteres en el registro de decisión para respetar el límite del
  contrato), `decided_at` (reloj inyectado), `publish_version` y
  `previous_version`.

**Semántica de `gate_status`:** `challenger` es el estado del artefacto
candidato registrado en MLflow por T-06 (antes del gate); `promoted` es el
estado del artefacto publicado tras superar el gate (y de `meta.json`/`latest`);
`rejected` es el estado de la decisión cuando el gate rechaza y no se escribe
artefacto versionado. El artefacto publicado es el candidato con
`gate_status="promoted"` y `content_sha256` recalculado con
`contract.content_hash`; `model_version` no cambia (no depende de
`gate_status`). El candidato registrado en MLflow conserva su
`content_sha256` de entrenamiento.

## 4. Publicación versionada, `meta.json`, idempotencia, INFO-2 y fail-soft

- **Rutas del contrato** (`contract_v1.json`): versión en
  `gold/recommender_model/<version>/recommender.json` y `meta.json`; copia
  pública en `<export_prefix>/recommender.json` (dev:
  `gold/web_export_dev/recommender.json`); puntero lógico en
  `gold/recommender_model/latest.json`. `meta.json` **no** se escribe junto al
  export (no colisiona con su `meta.json`).
- **`meta.json`:** claves exactas de `meta_required` + `previous_version`
  (16 claves; sin claves extra); `previous_version` es la versión campeona
  anterior o `null`. Incluye `schema_version`, `model_version`, `data_date`,
  `trained_at`, `git_commit`, versiones `taxonomy/ranking/thresholds`,
  `embedding_dim`, `seed`, `artifact_sha256` (SHA-256 de los bytes exactos),
  `content_sha256` (hash canónico del artefacto promovido), `size_bytes`,
  `gate_status="promoted"` y `metrics` (las 7 métricas numéricas del reporte;
  `determinism_ok` queda en umbrales/MLflow). Se valida con
  `contract.validate_artifact`, `contract.validate_meta`,
  `contract.validate_pair`, `schema.validate_model_artifact_meta` y
  `features.scan_forbidden_content` antes de escribir.
- **Copia pública:** bytes idénticos al `recommender.json` de la versión
  publicada (no se copia `meta.json`).
- **Idempotencia e inmutabilidad:** si la versión ya existe con el mismo
  `content_sha256` se conservan sus bytes/manifiesto y no se reescribe ni
  duplica (aunque `trained_at` difiera); `version_created`, `public_updated` y
  `latest_updated` reflejan si hubo escritura. Si la versión existe con
  `content_sha256` distinto se lanza `PublicationConflictError` sin
  sobrescribir; si está incompleta o corrupta se trata como error controlado
  (`degraded` en `build_and_publish`). Cada escritura se relee y compara byte a
  byte.
- **INFO-2:** `load_champion_from_storage` valida el puntero `latest` (claves,
  formato, hashes, tamaño, `gate_status=promoted` y `data_date` no futura
  respecto de la fecha UTC real/inyectada), exige que existan
  el artefacto y `meta.json` de la versión referida, valida el par contra el
  contrato/esquema/denylist, comprueba que
  `content_sha256`/`artifact_sha256`/`size_bytes`/`data_date`/`trained_at`/
  `git_commit`/versiones coinciden entre puntero, `meta.json` y bytes del
  artefacto, y que `meta.metrics` coincide con `artifact.gate_metrics` (ambos
  excluyen `determinism_ok`). `load_champion_from_local_registry` resuelve
  alias → manifiesto → artefacto del registro local y aplica las mismas
  comprobaciones, comparando `gate_metrics` del artefacto con las métricas del
  manifiesto sin `determinism_ok` ni `artifact_size_bytes`. Un puntero/versión
  existente pero inválido, incompleto o incoherente lanza `ChampionError` y
  `build_and_publish` degrada sin publicar (no se trata como “sin campeón”).
- **Frescura:** la única comprobación de frescura del contrato es que
  `data_date` sea válida y no futura respecto de una fecha de referencia; no
  hay antigüedad máxima ni alerta en `publish.py` (quedan en T-08). Con
  `today=None`, el núcleo resuelve la fecha UTC real (reloj inyectable
  `clock`), nunca el `data_date` del propio artefacto/puntero; el wrapper pasa
  la fecha UTC real (`today_value`) a `build_and_publish` y a la relectura del
  campeón. Una `data_date` futura se rechaza también en el camino por defecto
  (fail-soft en el wrapper). No se cambian `model_version`/`content_sha256` ni
  el contrato del artefacto.
- **Fail-soft:** `build_and_publish` envuelve configuración, resolución de
  campeón, entrenamiento, registro MLflow, gate, publicación y hook de
  promoción. Cualquier fallo devuelve `status="degraded"` con `reason` saneado
  (mensajes de dominio recortados; excepciones ajenas solo con tipo, sin texto
  original, sin PII/rutas/secretos), conserva campeón, copia pública y
  `latest`, y **no propaga la excepción**. Un `backend` de tracking distinto de
  `mlflow` (p. ej. respaldo local) se rechaza como `degraded`: el fallback no se
  activa en silencio; si MLflow/registry falla, se devuelve `degraded` para que
  el orquestador consulte a la persona. Si el hook de promoción de `champion`
  falla tras publicar, se devuelve `degraded` con `gate_status="promoted"`,
  `champion_promoted=false` y el alias `champion` queda sin tocar.

## 5. Notebook y tarea del bundle

- **Tarea** en `resources/elt.job.yml`: `Build_CV_Recommender` en el mismo
  `job_cluster_key: tm-lens-job` (sin SQL warehouse), `depends_on`
  `Gold_Complete_Catalog` y `Build_for_Web-Dashboard`, `run_if: ALL_SUCCESS`,
  `timeout_seconds: 300` (peor caso documentado 1 264 + 300 = 1 564 s <
  1 800 s del job; aviso de 1 500 s puede dispararse si supera ~236 s, es solo
  email). `Publish_Run_Summary` la incluye en `depends_on` manteniendo
  `run_if: ALL_DONE`: el cierre espera a la tarea y se ejecuta aunque falle,
  sin cambiar su contrato/timeout. No se modificó ninguna otra tarea.
- **Parámetros/widgets:** `catalog`, `storage_account`, `container`,
  `export_prefix`, `gold_schema` (defecto `gold`), `backend` (defecto `auto`),
  `max_offers` (defecto `1000`), `run_id`, `job_id`,
  `git_commit` (`${bundle.git.commit}` resuelto por el bundle a 40 hex; el run
  se hizo con HEAD `90a724823046b17133e0172b5c79707018a4f2f1` y los cambios de
  T-07 aún sin commitear), `config_dir` (`${workspace.file_path}/.../cv_recommender`
  para leer configs/banco desde workspace sin depender de `notebookPath`) y
  `experiment_name` (ruta de workspace compartida del experimento; ver §6.6).
- **Lectura Spark:** `fact_offers` (solo `job_id`, `role_category`,
  `experience_level`, `WorkModeBucket`, `location_country`, `posted_date`,
  `employment_type`, `SalaryMinAnnual_EUR`, `SalaryMaxAnnual_EUR`,
  `SalaryMidAnnual_EUR`; nunca `description_clean` ni texto libre),
  `fact_offer_skills` (`JobID`, `Skill`) y `dim_skill_list` (`SkillName`,
  `SkillCategory`). `data_date` sale de `<export_prefix>/meta.json` (fallback
  `max(posted_date)` de gold). El corpus se acota a `posted_date <= data_date`
  y los `max_offers` más recientes (`orderBy posted_date desc, job_id asc`) para
  respetar el techo de 2 MiB y el timeout de evaluación offline; se leen hasta
  `2 × max_offers` para compensar descartes. Adaptador: normaliza
  `GeoCountry` como `Prepare_Web_Export`, valida salario usable
  (`mid > 0`, `<= 1 000 000`, `min <= max`), `posted_date` ISO, `role_category`
  vacío → `Other`. Descarta ofertas cuyos campos de índice disparan el escáner
  del contrato (p. ej. `job_id` de 9 dígitos que coincide con `phone_digits`);
  se contabiliza `skipped_unsafe_offers` y se traspasa la política de contrato
  a T-13.
- **Registro MLflow real:** usa `mlflow_tracking.log_training_run` con una
  subclase fina de `DatabricksMlflowClient` en el notebook (sin editar T-06)
  que: (a) registra el run y sus artefactos raíz del contrato T-06; (b) añade
  `model/MLmodel` con firma y `model/recommender.json` para que Unity Catalog
  acepte la versión (UC exige un directorio de modelo MLflow con firma y
  `MLmodel`, no un fichero suelto); (c) registra la versión con
  `source="runs:/<run_id>/model"`; (d) asigna alias `challenger`; (e) asegura
  el contenedor del modelo registrado (`get/create_registered_model`). El
  alias `champion` solo se toca en el hook `promote_champion` tras superar el
  gate y publicar. No se pasa `fallback_registry` (queda `None`).
- **Fail-soft del notebook:** todo el flujo está dentro de funciones con
  try/except por etapa en `publish.build_and_publish`; la última celda envuelve
  la llamada completa con `try/except Exception` y **siempre** termina con
  `dbutils.notebook.exit(json.dumps(summary))` (código de salida 0). El resumen
  incluye estado, `gate_status`, motivo saneado, decisión, tracking,
  publicación, sonda y duración; nunca imprime credenciales ni PII.

## 6. Run real de dev #1

### 6.1 Procedimiento e incidencias

1. `warehouses list` antes: `Serverless Starter Warehouse`,
   `num_clusters=0`, `state=STOPPED` (0 ventanas SQL).
2. `databricks bundle validate -t dev --profile vs_code`: `Validation OK!`.
3. `databricks bundle deploy -t dev --profile vs_code`: deploy de dev (sube
   ficheros y actualiza `jobs.elt`; el plan ya mostraba además una actualización
   del `genie_spaces` existente por deriva previa del workspace; no ejecuta
   nada y cuesta 0 €). No se tocó prod.
4. Runs parciales controlados con `databricks jobs run-now --json
   '{"job_id": <job dev>, "only": ["Build_CV_Recommender"]}'` (solo la tarea,
   sin relanzar el job completo).
   - En el run parcial el arranque del clúster de job cuenta en el timeout de
     la tarea; el primer intento se agotó en setup (307 s > 300 s). Para los
     intentos parciales se subió temporalmente `timeout_seconds` a 900 en dev y
     se **restauró a 300** en `resources/elt.job.yml` y se redeployó dev al
     terminar (job dev verificado con `timeout_seconds=300`). En el job
     semanal completo el clúster ya está arrancado por las tareas previas; el
     impacto real en duración total queda `[NO VERIFICADO]` (no se lanzó el
     job completo por presupuesto).
5. El run final `1054417408508777` (tarea `781252123853112`) terminó
   `SUCCESS`; el notebook salió con código 0 y resumen JSON.
6. `warehouses list` después: `num_clusters=0`, `state=STOPPED`; 0 ventanas.

### 6.2 Sonda del clúster (saneada)

| Señal | Valor observado |
|---|---|
| `numpy` | disponible, versión `2.1.3` (backend de entrenamiento usado: `numpy`, sin fallback puro) |
| `mlflow` | disponible; `mlflow.__version__` `3.0.1`; URIs `tracking=databricks`, `registry=databricks-uc` |
| Spark | `4.0.0`; `dbutils` y `spark` disponibles |
| `data_date` | `2026-12-16` (leído de `<export_prefix>/meta.json`) |
| `fact_offers` | 38 863 ofertas en `job_offers_dev.gold` |
| `dim_skill_list` | 95 filas; coincide con la taxonomía `v1` (95 skills) |
| Corpus seleccionado | 2 000 ofertas recientes leídas; 1 000 entrenadas; 23 descartadas por el escáner (`job_id` con patrón de teléfono) |
| Longitudes | `job_id` widget 15; `run_id` job widget 15; `run_id` MLflow 32; `runs:/<run_id>/recommender.json` 55 |
| Duración | notebook 77,843 s; tarea: setup 381 s + ejecución 102 s; run total 483,724 s |

### 6.3 Registro real en MLflow y Unity Catalog

- **Experimento:** `talent-market-lens/cv-recommender` ubicado en el espacio
  compartido del workspace (`Shared` → `talent-market-lens` →
  `cv-recommender`; id de experimento `4232621197969050`). Se pasó como
  parámetro de ruta de workspace (no relativo) porque el nombre relativo de T-06
  no es válido en este workspace (error de nombre de experimento); el
  contenedor del modelo
  `job_offers_dev.ops.talent_market_lens_cv_recommender` se creó/verificó antes
  del registro (mismo usuario propietario del job; permiso de creación
  confirmado).
- **Run MLflow:** `7b87376a49f34da6a642a08c60b2dae5` (`FINISHED`).
- **Modelo/versión/alias:** `job_offers_dev.ops.talent_market_lens_cv_recommender`,
  versión **2** en estado `READY`, alias **`challenger` → 2**; alias `champion`
  **ausente**. La versión 1 fue una creación de diagnóstico (REST) borrada al
  confirmar que UC exige un directorio de modelo MLflow con firma; se descarta
  el run de diagnóstico previo para dejar el experimento limpio.
- **Artefactos del run:** `recommender.json` (186 760 bytes),
  `eval_report.json` (528 bytes) y `model/` con `MLmodel` (530 bytes) y
  `recommender.json` (186 760 bytes). La subclase del cliente registra la
  versión desde `runs:/<run_id>/model`.
- **Linaje (`params`):** `backend="numpy"`, `model_version="v20261216-e9e0a589"`,
  `content_sha256="757fc98c900dc955089b78e0b63ae7259ffebb059d262606e003f27e8e03c057"`,
  `data_date="2026-12-16"`, `git_commit="90a724823046b17133e0172b5c79707018a4f2f1"`,
  `taxonomy_version="v1"`, `ranking_version="ranking_v1"`,
  `thresholds_version="thresholds_v1"`, `features_version="v1"`,
  `schema_version="1"`, `embedding_dim="4"`, `seed="42"`, `scale="1000"`,
  `k1="1.5"`, `b="0.75"`, `bank_version="synthetic_cvs_v1"`.
- **Métricas del run:** `recall_at_10=0.771111`, `precision_at_5=0.178286`,
  `mrr=0.625163`, `ndcg_at_10=0.63648`, `skill_coverage=0.895425`,
  `unknown_skill_rate=0.036364`, `abstention_accuracy=1.0`,
  `determinism_ok=1`, `artifact_size_bytes=186760`.

### 6.4 Resultado del gate (rechazado)

- **`gate_status="rejected"`**, sin campeón previo (`champion_version=null`),
  `champion_promoted=false`.
- **Umbrales incumplidos (4):** `mrr=0.625163 < 0.85`,
  `ndcg_at_10=0.63648 < 0.8`, `precision_at_5=0.178286 < 0.22`,
  `recall_at_10=0.771111 < 0.85`. **Cumplen:** `skill_coverage`,
  `unknown_skill_rate`, `abstention_accuracy`, `determinism_ok`.
- **Regresiones frente a campeón:** ninguna (no había campeón).
- **Publicación:** no ejecutada por gate rechazado: no se escribió versión en
  `gold/recommender_model/<version>/`, ni `meta.json`, ni copia pública en
  `gold/web_export_dev/recommender.json`, ni `latest.json`; no se asignó
  `champion`. El run queda registrado en MLflow y la versión `challenger` en
  UC, tal como exige RF-8/RF-9 aun con gate rechazado.
- **Nota de saneado observada en el run:** el resumen del run (versión
  desplegada antes del último ajuste) conservó `reason` completo en el
  resultado (`gate rechazado: ...`) pero el `decision.reason` se sustituyó por
  el mensaje genérico de saneado porque la cadena unida superaba el límite de
  120 caracteres del contrato. Se corrigió en `publish.py` recortando el
  `reason` de la decisión a 120 caracteres antes del escaneo y se cubrió con el
  test `test_gate_rejected_long_reason_decision_keeps_clipped_reason`; no se
  repitió el run real por presupuesto (cambio solo de serialización de la
  decisión, no de métricas/registro/publicación).

### 6.5 Verificación de lectura posterior (sin SQL warehouse)

- `experiments search-runs`: 1 run activo, `7b87376a49f34da6a642a08c60b2dae5`
  `FINISHED`.
- `experiments list-artifacts`/API MLflow: `eval_report.json`,
  `recommender.json`; en `model/`: `model/MLmodel`, `model/recommender.json`.
- `model-versions get` (API UC): versión `2`, `status=READY`,
  `source=runs:/<run_id>/model`, `aliases=[challenger → 2]`; alias `champion`
  devuelve “does not exist”.
- `warehouses list` final: `STOPPED` (`num_clusters=0`).

### 6.6 Coste real/estimado

Tarifa de referencia del proyecto: clúster de job single-node `Standard_D4ds_v4`
~0,75 €/h. Sin SQL warehouse (0 ventanas), sin serving ni Vector Search.
Factura real DBU/Azure/Account Console `[NO VERIFICADO]`.

| Intento | Run job dev | Duración | Coste estimado |
|---|---|---:|---:|
| 1 (timeout de setup con 300 s) | 217827576234154 | 308,976 s | ~0,064 € |
| 2 (configuración/banco; `config_dir`) | 937017568694376 | 230,426 s | ~0,048 € |
| 3 (filtro de contrato en IDs) | 571243818605351 | 240,571 s | ~0,050 € |
| 4 (registro UC: modelo MLflow + experimento) | 533636382913120 | 248,924 s | ~0,052 € |
| 5 (run real final, gate rechazado) | 1054417408508777 | 483,724 s | ~0,101 € |
| **Total T-07** | | **1 512,621 s** | **~0,315 €** |

Techo parcial **0,35 € no superado** (margen ~0,035 €); no se lanzó el job
completo. Detalle en `docs/costs.md`.

### 6.7 Hallazgos de integración (saneados) y decisión para la persona

1. **Nombre de experimento:** en este workspace MLflow exige ruta absoluta de
   workspace; `talent-market-lens/cv-recommender` relativo falla. Resuelto
   desde el wrapper con el parámetro `experiment_name` (espacio compartido).
   T-06 no se modificó.
2. **Formato UC:** Unity Catalog exige que la versión registrada apunte a un
   directorio de modelo MLflow con `MLmodel` y firma. El wrapper añade
   `model/MLmodel` (firma de tipo string) y `model/recommender.json` en el run y
   registra `runs:/<run_id>/model`; se mantiene el contrato T-06 y sus
   artefactos raíz. El modelo registrado es un contenedor de artefacto
   versionado (no se sirve con Model Serving; serving = 0 €).
3. **`job_id` de 9 dígitos y escáner del contrato:** el escáner de
   `contract_v1.json` rechaza valores con patrón `phone_digits`; 23 de las
   2 000 ofertas recientes leídas tenían `job_id` de 9 dígitos (p. ej. formatos
   numéricos de 9 dígitos) y se descartaron en el adaptador. No se tocó el
   contrato; se traspasa a T-13 la decisión de eximir `job_id` del patrón de
   teléfono o documentar el descarte.
4. **Gate rechazado con datos reales:** el banco sintético/umbrales de T-05 no
   se cumplen con el corpus real (4/8 métricas por debajo). No se maquillaron
   tests ni umbrales. Calibración de umbrales/cobertura/corpus (y política de
   `offer_index`/`max_offers`) se traspasa a T-08/T-13.
5. **`config_dir` explícito:** el wrapper lee configs/banco desde el parámetro
   `config_dir` del bundle (como `genie_ontology_apply`), no desde
   `notebookPath`; `notebookPath` no resolvió una ruta legible en el clúster.
6. **Sin fallback local:** MLflow y UC funcionaron; no se activó ni necesitó el
   registro local alternativo.

## 7. Tests y comandos ejecutados (sin red)

| Comando | Resultado |
|---|---|
| `python -m pytest databricks_notebooks/tests/test_cv_recommender_publish.py -q -k "gate or version or meta or rollback or fail_soft or bundle_task or idempotent"` | **36 passed** (el filtro selecciona los 36 tests; `--collect-only` 36 vs 36 del fichero; incluye los 6 del delta M-1/M-2/M-3 y los 2 del segundo delta D-1/D-2) |
| `python -m pytest databricks_notebooks/tests/test_cv_recommender_publish.py -q` | **36 passed** |
| `python -m pytest databricks_notebooks/tests/test_cv_recommender_contract.py -q` | **41 passed** |
| `python -m pytest databricks_notebooks/tests/test_cv_recommender_extraction.py -q` | **27 passed** |
| `python -m pytest databricks_notebooks/tests/test_cv_recommender_features.py -q` | **25 passed** |
| `python -m pytest databricks_notebooks/tests/test_cv_recommender_eval.py -q` | **28 passed** |
| `python -m pytest databricks_notebooks/tests/test_cv_recommender_mlflow.py -q` | **17 passed** |
| `python databricks_notebooks/cv_recommender/cli.py validate --config-dir databricks_notebooks/cv_recommender` | rc=0; `Contrato válido: schema_version=1, artifact_max_bytes=2097152, meta_max_bytes=65536, ops=ops.recommender_runs; 1 fixture(s) o artefacto(s) validado(s).` |
| `python databricks_notebooks/cv_recommender/cli.py convergence --check specs/017-CV-Recommender/convergence.md` | rc=0; `Matriz de convergencia válida: 16 RF (En curso=2, Pendiente=11, Verde=3).` |
| `python databricks_notebooks/cv_recommender/cli.py eval --bank databricks_notebooks/cv_recommender/fixtures/synthetic_cvs --artifact databricks_notebooks/cv_recommender/fixtures/synthetic_cvs/artifact_fixture.json --require-thresholds` | rc=0; `Evaluación válida: model_version=v20261216-1a2b3c4d, data_date=2026-12-16, bank_version=synthetic_cvs_v1, thresholds_version=thresholds_v1; ... umbrales cumplidos.` |
| `databricks bundle validate -t dev --profile vs_code` | `Validation OK!` (rc=0) |
| `databricks bundle deploy -t dev --profile vs_code` | rc=0; `jobs.elt` actualizado; sin ejecución ni coste; timeout final de `Build_CV_Recommender` verificado a 300 s |
| `databricks warehouses list --profile vs_code -o json` (antes y después) | `num_clusters=0`, `state=STOPPED` |
| `databricks jobs run-now ... only Build_CV_Recommender` (run final) | `SUCCESS`; salida notebook JSON con `status=rejected`, `gate_status=rejected` |
| Lectura MLflow/UC por CLI/API (`experiments search-runs`, `list-artifacts`, `model-versions get`, alias) | run final `FINISHED`, versión `2` `READY`, alias `challenger`; `champion` ausente; artefactos `recommender.json`, `eval_report.json`, `model/MLmodel`, `model/recommender.json` |

Cobertura de `test_cv_recommender_publish.py` (36 tests): config versionada y
rechazo de direcciones/tolerancias incoherentes; gate a favor/en contra sin
campeón y con campeón (tolerancia inclusiva, borde, `unknown_skill_rate` menor
es mejor, `determinism_ok` obligatorio, métrica ausente del campeón); rutas y
validaciones de `latest`; `meta.json` con hashes/frescura/contrato/esquema y
copia pública byte a byte sin `meta.json` junto al export; recomputo de
`content_sha256` promovido; idempotencia por contenido y con `trained_at`
distinto; conflicto de versión con contenido distinto sin sobrescribir; versión
incompleta fail-soft; gate rechazado sin publicar ni tocar campeón; fail-soft
de entrenamiento, tracking, fallback local no autorizado, configuración de gate,
escritura, resolución de campeón y hook de promoción (sin propagar excepción,
motivo saneado, campeón conservado); INFO-2 en `latest` y registro local
(versión inexistente, artefacto/manifiesto/hashes manipulados y métricas
manipuladas frente a `gate_metrics`); frescura por defecto con reloj
UTC/inyectado (`data_date` futura rechazada con `today=None` y fail-soft en el
wrapper), coherencia `result.metrics`/`report.metrics`, y paso de la fecha UTC
real por el wrapper; tarea del bundle
y contrato fail-soft del notebook (sin SQL ni `description_clean`, widgets,
dependencias, timeout, `git_commit`); núcleo sin imports de red/Spark/MLflow;
ausencia de PII/secretos/rutas absolutas en artefactos/decisión/evidencia.

## 8. Cómo verlo en la UI de Databricks (para la persona)

- **Experimentos:** *Experiments* → *Shared* → `talent-market-lens` →
  `cv-recommender` → run `7b87376a49f34da6a642a08c60b2dae5` → pestañas de
  *Parameters* (backend `numpy`, `model_version`, versiones y linaje),
  *Metrics* (métricas de evaluación y tamaño) y *Artifacts*:
  `recommender.json`, `eval_report.json`, `model/MLmodel` y
  `model/recommender.json`.
- **Model Registry (Unity Catalog):** *Catalog Explorer* → catálogo
  `job_offers_dev` → esquema `ops` → *Models* →
  `talent_market_lens_cv_recommender` → versión `2` (`READY`), *Aliases*:
  `challenger` → versión 2; no hay alias `champion`.
- **Artefactos publicados:** este run fue rechazado por el gate, por lo que
  **no** hay copia versionada (`gold/recommender_model/<version>/recommender.json` +
  `meta.json`), ni puntero `gold/recommender_model/latest.json`, ni copia
  pública `gold/web_export_dev/recommender.json`. Cuando un candidato pase el
  gate, esos serán los objetos a revisar (el `meta.json` del modelo solo vive
  en la carpeta versionada; no junto al `meta.json` del export).

## 9. Traspasos

- **T-08:** `monitor.py`/`ops.recommender_runs` con `run_id`, versión,
  `data_date`, métricas, conteos, tasa de skills desconocidas, señal de deriva,
  tamaño/hash y `gate_status`; rollback operativo (republicar versión anterior)
  y ampliación de `test_cv_recommender_publish.py -k rollback`; usar el
  `decision`/`tracking` de `build_and_publish` y `load_champion_from_storage`
  (ya valida versión/artefacto). Calibración de umbrales/corpus con datos
  reales (junto con T-13).
- **T-09:** consumir el artefacto versionado/`model.offer_index` o el export;
  tener en cuenta el alcance de corpus (`max_offers`) y que el gate rechazó el
  primer candidato; `ranking_weights` y contrato intactos. **Decisión de la
  persona (2026-12-27):** usar **NumPy como backend preferente** también en
  retrieval/ranking (similitud vectorial y BM25 vectorizados) para priorizar
  rendimiento, con el camino puro stdlib solo como salvaguarda si faltara; el
  run real de T-07 ya usó NumPy 2.1.3 (`backend="auto"` → `numpy`).
- **T-10/T-11:** la copia pública `recommender.json` no existe todavía porque no
  hubo versión promovida; el contrato de `meta.json` versionado y el puntero
  `latest` están en `publish.py`/tests; el workflow de Pages deberá validar
  cuando exista una versión promovida.
- **T-13/T-14:** documentar en `docs/RUNBOOK.md` el procedimiento de publicación
  y rollback, la necesidad de `experiment_name` con ruta de workspace y el
  `model/` MLflow con firma para UC, la política de descarte de `job_id` de
  9 dígitos frente al escáner del contrato (M-5, con T-08), la subclase
  MLflow/UC fuera del notebook (M-4, con T-08/T-11), la calibración de
  umbrales y el coste; deploy/run de prod solo con aprobación explícita.
- **T-15:** matriz de convergencia y cierre; `docs/costs.md` con factura real.

## 10. `[NO VERIFICADO]` y procedimiento (sin SQL warehouse)

| Punto | Estado | Cómo se verifica sin SQL warehouse |
|---|---|---|
| Publicación real en ADLS (`dbutils.fs` escritura de versión/`meta`/copia pública/`latest`) | No ejercitada en el run #1 porque el gate rechazó; solo probada offline con almacén de ficheros temporal y lectura de `meta.json` del export vía `dbutils.fs` | Provocar un run con gate en verde (tras calibrar T-08/T-13) y verificar por lectura de artefactos/`dbutils.fs` o API de almacenamiento (sin SQL) que la versión, `meta.json`, `latest` y la copia pública son byte a byte coherentes |
| Integración del job completo (duración total con las 11 tareas, aviso 1 500 s y timeout 1 800 s) | No ejecutado (solo run parcial controlado de la tarea); en el run parcial el setup del clúster consumió 381 s | Ejecutar el job semanal dev completo cuando toque (coste ya presupuestado en T-08/T-14) y leer `jobs get-run`/`jobs get-run-output`; sin SQL |
| Coste real/factura DBU/Azure/Account Console del bloque T-07 | Estimado ~0,315 €; `[NO VERIFICADO]` en factura | Azure Cost Analysis y Account Console (gratis), como en `docs/costs.md` |
| Gates/umbrales con datos reales y `offer_index` real | Primer candidato rechazado (4 métricas); calibración pendiente | T-08/T-13 con banco/umbrales revisados y nueva evidencia de run |
| Rollback operativo | No implementado (T-08) | Tests offline y run de dev #2 según T-08 |
| Modelo registrado como modelo servible (`MLmodel` de inferencia real) | El `MLmodel` del run es un contenedor con firma para satisfacer UC; no se sirve con Model Serving (0 € por diseño); la inferencia es local con `recommender.json` | Revisar `recommendations` en el artefacto público y la CLI/página en T-09..T-11; no despertar warehouse |

## 11. Delta post-verificación (M-1/M-2/M-3)

- **Fecha:** 2026-12-27. **Coste:** **0 €**; solo validación offline, sin
  red/Spark/SQL y **sin nuevo run de dev**. Los hechos del run real (§6) no
  cambian; el código se endureció después del run y se verificó offline.
- **M-1 (frescura no vacua):** con `today=None`, el núcleo resuelve la fecha
  UTC real (`datetime.now(timezone.utc).date()`) o el reloj inyectado `clock`
  en `build_published_artifact`/`build_meta`/`publish_versioned`/
  `load_champion_from_storage`/`load_champion_from_local_registry`/
  `build_and_publish`; ya no usa el `data_date` del artefacto o puntero. El
  wrapper `cv_recommender_build.ipynb` calcula `today_value` (fecha UTC real) y
  lo pasa a `build_and_publish` y a la relectura del campeón (la sonda expone
  `today_utc`). Una `data_date` futura se rechaza también en el camino por
  defecto (fail-soft en el wrapper). No se tocan `model_version`,
  `content_sha256` ni el contrato; la antigüedad máxima/alerta de frescura
  sigue en T-08. Evidencia de frescura (§4) ajustada para no exagerar lo
  validado.
- **M-2 (coherencia de métricas del resultado):** `_validate_training_result`
  exige que `result.metrics` coincida con `result.report["metrics"]` con
  comparación sensible al tipo (bool vs numérico); si no, error controlado
  fail-soft antes del tracking/gate/publicación, conservando campeón. Test
  nuevo: `test_fail_soft_incoherent_metrics_result_preserves_champion`.
- **M-3 (coherencia de métricas del campeón):** `_champion_from_pair` exige
  `meta.metrics == artifact.gate_metrics` y `load_champion_from_local_registry`
  exige que las métricas del manifiesto (sin `determinism_ok` ni
  `artifact_size_bytes`) coincidan con `artifact.gate_metrics`; una
  manipulación lanza `ChampionError` y `build_and_publish` degrada sin
  publicar. Tests nuevos:
  `test_meta_champion_resolution_rejects_tampered_metrics` y
  `test_version_local_champion_rejects_tampered_manifest_metrics`.
- **Tests y comandos del delta:** filtro oficial **34 passed** en ese delta
  (36 tras el segundo delta; ver abajo); fichero completo **34 passed**; previos
  **138** (41 + 27 + 25 + 28 + 17); CLI `validate`/`convergence --check`/`eval
  --require-thresholds` rc=0; `git diff --check` rc=0; `git status --short`
  solo con los 7 ficheros de T-07 + `verifier-T-07.md`; sin commit. Tests
  nuevos de M-1: `test_version_default_freshness_rejects_future_data_date`,
  `test_fail_soft_future_data_date_with_injected_clock_preserves_champion` y
  `test_meta_wrapper_passes_utc_today_to_publication`.
- **Traspasos registrados (no implementados):**
  - **M-4 → T-08/T-11/T-13:** mover la subclase MLflow/UC del notebook
    (`RecommenderMlflowClient`, `model/MLmodel` con firma,
    `model/recommender.json`, registro UC desde `runs:/<run_id>/model`,
    aseguramiento del contenedor y `experiment_name` de workspace) a
    `mlflow_tracking.py` con dobles offline y tests; documentar que `model/` no
    es un pyfunc servible (sin `_load_pyfunc`) o añadir loader real si algún
    consumidor lo necesita; no se usa Model Serving.
  - **M-5 → T-13 (con T-08):** decidir la política de descarte por `job_id` de
    9 dígitos/`phone_digits` (exención de `job_id` en el contrato con
    aprobación o documentar el descarte y su pérdida de corpus) y extraer el
    adaptador de perfiles a una función testeable si se mantiene fuera del
    notebook.
- **Decisión de la persona (2026-12-27):** NumPy como camino preferente para
  entrenamiento y base vectorial/retrieval (rendimiento), con el camino puro
  stdlib solo como salvaguarda; no añade dependencias al repo (DBR 17.3 ya lo
  incluye y el wrapper usa `backend="auto"` → `numpy`). Traspaso a T-09 para
  vectorizar retrieval/ranking.

### Segundo delta (D-1/D-2/I-1)

- **Fecha:** 2026-12-27. **Coste:** **0 €**; corrección offline (sin red/Spark/
  SQL y sin nuevo run de dev). No se reescriben los hechos del run real (§6):
  el código cambió después para endurecer la coherencia de métricas y la
  frescura; los cambios se validan offline.
- **D-1 (coherencia `gate_metrics` en publicación nueva):**
  `_validate_training_result` exige además
  `_numeric_metrics_equal(artifact.gate_metrics, _numeric_report_metrics(result))`
  (mismas claves/valores numéricos, sensible a bool vs numérico; ambos excluyen
  `determinism_ok`) y `_published_pair_errors` repite la coherencia entre
  `artifact.gate_metrics` y `meta.metrics`. Un `TrainingResult` incoherente de
  un trainer inyectado falla antes del tracking/gate/publicación, devuelve
  `degraded` conservando campeón y no llama al hook de promoción. Test nuevo:
  `test_fail_soft_incoherent_gate_metrics_result_preserves_champion`.
- **D-2 (coherencia de `meta.json` en versión existente):** la rama idempotente
  de `publish_versioned` valida el par existente con `_published_pair_errors`,
  que ahora exige también `meta.metrics` coherente con
  `artifact.gate_metrics`; una versión existente con `meta.metrics` manipulado
  se rechaza con `PublicationConflictError`/fail-soft, sin sobrescribir, sin
  devolver éxito idempotente y sin recrear `latest` desde el meta manipulado.
  Test nuevo: `test_version_idempotent_rejects_tampered_existing_meta_metrics`
  (con y sin `latest`).
- **I-1 (evidencia):** lista de API pública en §2 sincronizada con los kwarg
  `today`/`clock` reales de las funciones de publicación/campeón y con `clock`
  en `build_and_publish`.
- **Tests y comandos del segundo delta:** filtro oficial **36 passed** (36/36
  `--collect-only`); fichero completo **36 passed**; previos **138** (41 + 27 +
  25 + 28 + 17); CLI `validate`/`convergence --check`/`eval
  --require-thresholds` rc=0; `git diff --check` rc=0; `git status --short`
  solo con los 7 ficheros de T-07 + `verifier-T-07.md`; sin commit. Los
  traspasos M-4 y M-5 se mantienen registrados tal cual.
