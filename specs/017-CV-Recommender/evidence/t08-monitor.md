# Monitorización, deriva, rollback y dev run #2 — T-08 (spec 017)

- **Fecha:** 2026-12-28
- **Rama / worktree:** `spec/017-cv-recommender` · `talent-market-lens-017`
- **Alcance:** núcleo puro `monitor.py` + `config/monitor_v1.json` (fila
  `ops.recommender_runs` con allowlist cerrada, saneado, idempotencia por
  `run_id`, señal de deriva volumen/distribución de skills y alertas de
  frescura/calidad/gate), rollback operativo en `publish.py` + subcomando CLI
  `rollback`, integración en `cv_recommender_build.ipynb` con la Spark DataFrame
  API (sin SQL warehouse ni `%sql`), fallo de monitorización fail-soft y **run
  real de dev #2** para dejar una fila real en
  `job_offers_dev.ops.recommender_runs`. No incluye CLI/página/LLM (T-09..T-12),
  extracción del cliente MLflow/UC fuera del notebook ni calibración de
  umbrales/contrato (traspasos a T-13/T-14).
- **Coste:** **~0,128 € estimados** en el run real de dev #2 (1 ejecución
  parcial, 616,643 s a ~0,75 €/h; techo parcial 0,35 € no superado; acumulado
  bloque B T-07 ~0,315 € + T-08 ~0,128 € ≈ 0,443 € ≤ 0,70 €). **0 ventanas
  SQL**; warehouse `STOPPED` (`num_clusters=0`) antes y después; solo dev,
  perfil `vs_code`; nada de prod. Factura real DBU/Azure/Account Console
  `[NO VERIFICADO]`. Anotado en `docs/costs.md`. Las correcciones posteriores
  al informe del verificador (fix-pass T-08, §9.1) no añadieron ejecuciones ni
  coste (**delta 0 €**; sin red, CLI Databricks, Spark, SQL ni warehouse);
  `docs/costs.md` queda sin cambio adicional.
- **Saneado:** sin tokens, SAS, claves, correos, PII, rutas locales/workspace
  absolutas, `description_clean` ni identificadores sensibles de almacenamiento.
  Los ids de run/tarea/MLflow/versión se registran como identificadores
  operativos saneados.

## 1. Fuentes y alcance

- `docs/constitution.md`: stdlib (pytest solo en tests), lógica en módulos
  comprobables, tests por cambio funcional, identificadores y comentarios en
  inglés, mensajes al usuario en español, sin PII/secretos/rutas absolutas.
- `specs/017-CV-Recommender/spec.md`: RF-2, RF-8, RF-9, RF-10, RF-11 y RF-16.
- `specs/017-CV-Recommender/plan.md`: §2.1/§2.2 (rutas y artefacto), §2.4
  (gate), §2.5 (MLOps: monitorización, rollback), §3/§5/§6 (presupuesto), §7
  (decisiones).
- `specs/017-CV-Recommender/tasks.md`: bloque T-08.
- Evidencia previa: `evidence/t02-contract.md` (tabla `ops.recommender_runs`,
  rutas versioned/latest/public), `evidence/t05-eval.md` (umbrales/banco),
  `evidence/t07-publish.md` (API, publicación, run #1, traspasos),
  `verifier-T-07.md` (M-1..M-5, I-1, I-3, I-4, I-6, I-7, I-9, D-1/D-2).
- Código reutilizado sin modificar: `contract.py`, `schema.py`, `features.py`,
  `evaluate.py`, `training.py`, `mlflow_tracking.py`, `taxonomy.py`,
  `config/{contract_v1,publish_v1,thresholds_v1,ranking_v1,features_v1}.json`,
  `fixtures/synthetic_cvs/`, `fixtures/offers/`,
  `resources/elt.job.yml` (sin cambios permanentes en T-08).

**Restricciones respetadas:** no se modificaron `spec.md`, `plan.md`,
`tasks.md`, `convergence.md`, `evidence.md`, `AGENTS.md`, `Prepare_Gold.py`,
`ai_extraction/**`, `mlflow_tracking.py`, `training.py`, `contract.py`,
`schema.py`, `evaluate.py`, `taxonomy.py` ni `features.py`; no se añadieron
dependencias; no se tocó producción; no se hizo commit ni push.

## 2. Ficheros nuevos o modificados

| Ruta | Contenido |
|---|---|
| `databricks_notebooks/cv_recommender/monitor.py` | Núcleo puro stdlib offline (sin red/Spark/SQL/MLflow/numpy): configuración versionada, nombre cualificado de tabla, esquema lógico ordenado (`MonitorColumn`, 42 columnas), helpers de fila previa/idempotencia (`parse_ops_rows`, `existing_run_ids`, `is_duplicate_run`, `select_previous_row`), distribución de skills y distancia total variation, deriva, alertas, construcción/validación de fila, coste estimado, JSON canónico y verificación de lectura de vuelta. |
| `databricks_notebooks/cv_recommender/config/monitor_v1.json` | Configuración versionada `monitor_v1`: `ops_table="ops.recommender_runs"`, frescura (`max_data_age_days=8`), umbrales de deriva (`volume_delta_ratio` warning 0,25 / high 0,5; `skill_distribution_tv` warning 0,15 / high 0,3), tolerancias de caída de métricas (0,01; `determinism_ok` obligatorio true con 0), tarifa de coste del clúster (0,75 €/h) y límite de texto (120). |
| `databricks_notebooks/cv_recommender/publish.py` | Extensión mínima para rollback: `RollbackOutcome`, `rollback_to_version(...)` (valida el par versionado con la misma coherencia que el campeón, exige `artifact.gate_status` y `meta.gate_status` promovidos, escribe copia pública byte a byte, repone/actualiza `latest` con mejor esfuerzo atómico y error controlado si falla la segunda escritura, alias opcional fail-soft con `alias_error` saneado), parámetro `label` en `_champion_from_pair`, y resolución pura `resolve_registry_version(...)` + `build_champion_alias_setter(...)` para mapear `model_version` a la versión numérica del registro antes de `set_registered_model_alias`. |
| `databricks_notebooks/cv_recommender/cli.py` | Subcomando `rollback` (`--version`, `--storage-root`, `--config-dir`, `--export-prefix`, `--json`) con códigos 0 éxito, 1 rechazo/error controlado, 2 uso/entrada inválida; `validate`/`convergence`/`eval` intactos. |
| `databricks_notebooks/cv_recommender_build.ipynb` | Tras `build_and_publish`: captura del `TrainingResult` vía wrapper de `trainer`, construcción de la fila con `monitor.py`, lectura de filas previas con Spark, escritura con Spark DataFrame API (`createDataFrame` + `insertInto`/`saveAsTable`, sin `spark.sql` ni `%sql`), lectura de vuelta, `summary["monitor"]` fail-soft. El bloque de monitorización se refactoriza en `_write_monitor_row`/`_degraded_final`, de modo que los caminos degradados con datos mínimos (catálogo, Spark, configuración y `data_date` válido) también intentan escribir fila ops. Widget opcional `rollback_version` para republicar en el clúster con `rollback_to_version` y alias `champion` resuelto a la versión numérica del registro con `publish.build_champion_alias_setter`. |
| `databricks_notebooks/tests/test_cv_recommender_monitor.py` | 38 tests offline; todos los nombres contienen `ops`, `drift`, `freshness` o `alert`. |
| `databricks_notebooks/tests/test_cv_recommender_publish.py` | Ampliado con 11 tests de rollback (nombres con `rollback`); los 36 tests previos siguen en verde (47 en total). |
| `docs/costs.md` | Anotación del coste estimado del run de dev #2 y del acumulado del bloque B. |
| `specs/017-CV-Recommender/evidence/t08-monitor.md` | Esta evidencia. |

**API pública añadida:**

- `monitor.py`: `MonitorError`, `MonitorColumn`, `OPS_COLUMNS`,
  `OPS_COLUMN_NAMES`, `validate_monitor_config`, `load_monitor_config`,
  `get_default_monitor_config`, `ops_table_name`, `ops_column_specs`,
  `ops_column_names`, `sanitize_reason`, `estimate_cost_eur`,
  `parse_ops_rows`, `existing_run_ids`, `is_duplicate_run`,
  `select_previous_row`, `skill_distribution_from_offers`,
  `skill_distribution_from_artifact`, `normalize_distribution`,
  `total_variation_distance`, `volume_delta_ratio`, `evaluate_drift`,
  `alert_level_for`, `evaluate_alerts`, `build_operations_row`,
  `validate_operations_row`, `check_readback`, `canonical_ops_json`.
- `publish.py`: `RollbackOutcome` (con `to_dict()`), `rollback_to_version(version,
  *, storage, config, export_prefix, today=None, clock=None, alias_setter=None)`,
  `resolve_registry_version(model_version, *, list_versions, get_run_params)` y
  `build_champion_alias_setter(client, model_name, *, alias="champion")`.
- CLI: `python databricks_notebooks/cv_recommender/cli.py rollback --version <v>
  --storage-root <dir> --config-dir <dir> --export-prefix <prefix> [--json]`.

**Imports del núcleo:** `monitor.py` solo importa `__future__`, `copy`,
`datetime`, `hashlib`, `re`, `dataclasses`, `pathlib`, `typing` y
`cv_recommender` (`contract`, `evaluate`, `features`, `schema`); `publish.py`
mantiene los mismos imports de módulo que T-07 (solo añade la función de
rollback). Sin red, Spark, SQL, Databricks CLI, MLflow ni numpy.

## 3. Fila `ops.recommender_runs`: esquema, allowlist y saneado

Tabla `<catalog>.ops.recommender_runs` (nombre fijado en `contract_v1.json`).
Esquema lógico cerrado y ordenado (`monitor.ops_column_specs()`):

| # | Columna | Tipo lógico | Nulo | Descripción |
|---|---|---|---|---|
| 1 | `monitor_version` | string | no | `monitor_v1` |
| 2 | `run_id` | string | no | Id operativo del run (job run id; fallback MLflow run id/versión) |
| 3 | `recorded_at` | string | no | Marca UTC ISO-8601 de la escritura |
| 4 | `run_status` | string | no | `published` / `rejected` / `degraded` |
| 5 | `model_version` | string | sí | `vYYYYMMDD-xxxxxxxx` (nulo si el entrenamiento no llegó a producir versión) |
| 6 | `data_date` | string | no | Fecha de datos `YYYY-MM-DD` |
| 7 | `gate_status` | string | no | `promoted` / `rejected` / `challenger` / `degraded` |
| 8 | `gate_reason` | string | sí | Motivo saneado y recortado a 120 caracteres |
| 9–15 | `recall_at_10`, `precision_at_5`, `mrr`, `ndcg_at_10`, `skill_coverage`, `unknown_skill_rate`, `abstention_accuracy` | double | sí | Métricas de evaluación en `[0,1]` |
| 16 | `determinism_ok` | boolean | sí | Determinismo del evaluador |
| 17 | `offers_total` | long | sí | Ofertas totales en gold |
| 18 | `offers_corpus` | long | sí | Ofertas candidatas leídas (hasta `2 × max_offers`) |
| 19 | `offers_indexed` | long | sí | Ofertas entrenadas/indexadas |
| 20 | `offers_skipped` | long | sí | Ofertas descartadas por el escáner del contrato (p. ej. `job_id` con patrón de teléfono; M-5) |
| 21 | `skills_taxonomy` | long | sí | Skills de la taxonomía (`v1`: 95) |
| 22 | `skills_indexed` | long | sí | Skills distintas con presencia en el corpus indexado |
| 23 | `size_bytes` | long | sí | Tamaño exacto del artefacto en bytes |
| 24 | `artifact_sha256` | string | sí | SHA-256 de los bytes exactos del artefacto |
| 25 | `content_sha256` | string | sí | Hash canónico del artefacto (`contract.content_hash`) |
| 26 | `duration_seconds` | double | sí | Duración medida por el wrapper antes de monitorizar |
| 27 | `estimated_cost_eur` | double | sí | `duration_seconds × tarifa / 3600` (tarifa versionada 0,75 €/h) |
| 28 | `backend` | string | sí | Backend de tracking (`mlflow`) |
| 29 | `training_backend` | string | sí | Backend de entrenamiento (`numpy`/`pure`) |
| 30 | `taxonomy_version` | string | sí | Versión de taxonomía |
| 31 | `thresholds_version` | string | sí | Versión de umbrales |
| 32 | `bank_version` | string | sí | Versión del banco sintético |
| 33 | `data_age_days` | long | no | `today - data_date` en días (reloj inyectable; fecha futura rechazada) |
| 34 | `previous_run_id` | string | sí | `run_id` del run anterior usado como referencia de deriva |
| 35 | `volume_delta_ratio` | double | sí | `(offers_indexed_actual - anterior) / anterior` (nulo si no comparable) |
| 36 | `skill_distribution_tv` | double | sí | Distancia total variation `∈ [0,1]` entre distribuciones de skills normalizadas |
| 37 | `drift_detected` | boolean | no | `drift_level != "none"` |
| 38 | `drift_level` | string | no | `none` / `warning` / `high` |
| 39 | `drift_detail` | string | no | Detalle compacto (`volume_delta=…; skill_tv=…` o `sin run anterior (baseline)`) |
| 40 | `alert_level` | string | no | `none` / `warning` / `critical` |
| 41 | `alerts` | array&lt;string&gt; | no | Códigos ordenados y únicos (ver §5) |
| 42 | `skill_distribution` | array&lt;long&gt; | sí | Vector de conteos por `skill_id` de la taxonomía (base de la deriva del siguiente run) |

- **Allowlist cerrada:** `validate_operations_row` exige exactamente las 42
  claves (`schema.check_object`); cualquier clave extra se rechaza (incluidas
  claves de la denylist como `description_clean`, `email`, `token`, `owner`,
  `cv_text`, etc.). Además pasa `features.scan_forbidden_content` sobre la fila
  completa (claves y valores: email, teléfonos, URLs, rutas Windows o rutas
  bajo directorios de usuario, SAS/tokens/Bearer/claves privadas, marcadores
  internos).
- **Saneado:** `gate_reason` se colapsa a una línea, se recorta a 120 caracteres
  (`...`) y, si dispara el escáner del contrato, se sustituye por
  `motivo saneado por contenido no permitido`. Las cadenas de linaje
  (`backend`, `taxonomy_version`, etc.) se validan y rechazan si contienen
  contenido prohibido. Las métricas se limitan a `[0,1]`; los conteos a enteros
  `>= 0`; los hashes a SHA-256 hex de 64; `model_version` al patrón versionado.
- **Invariantes:** `published` exige `gate_status="promoted"` y versión/hashes/
  tamaño no nulos; `rejected` exige `gate_status="rejected"`; `degraded` admite
  versión/artefacto nulos; `alerts` ordenados, únicos, con códigos
  `^[a-z][a-z0-9_]*(?::[A-Za-z0-9_.-]+)?$` y `alert_level` coherente con
  `alerts`; `determinism_ok=false` exige `determinism_failed`; `drift_detected`
  coherente con `drift_level`. `validate_operations_row` comprueba tipos antes
  de ordenar: una lista `alerts` mixta o con elementos no textuales devuelve
  hallazgos de validación controlados (sin `TypeError`).
- **JSON canónico:** `canonical_ops_json(row)` usa
  `contract.canonical_json_bytes` (claves ordenadas, sin NaN); la fila es
  serializable y determinista para los mismos datos.

## 4. Señal de deriva y coste estimado

- **Referencia:** `select_previous_row(filas, current_run_id)` elige la fila con
  `recorded_at` (y `run_id` como desempate) más reciente cuyo `run_id` difiere
  del actual. Sin fila previa: `drift_detected=false`, `drift_level="none"`,
  `drift_detail="sin run anterior (baseline)"`, ratios nulos y
  `previous_run_id=null` (estado explícito de primer run).
- **Volumen:** `volume_delta_ratio = (offers_indexed_actual - offers_indexed_previo) / offers_indexed_previo`
  (redondeo a 6 decimales; si el previo es 0: 0,0 si ambos son 0, nulo si no es
  comparable). Se compara `|ratio|` con los umbrales versionados: `≥ 0,25`
  warning, `≥ 0,50` high (inclusivo).
- **Distribución de skills:** vector de conteos por `skill_id` de la taxonomía
  (`model.skill_vocab` del artefacto) calculado sobre las ofertas indexadas
  (`skill_distribution_from_offers`, deduplicando skills por oferta) o sobre
  `model.offer_index` si no se pasan ofertas (`skill_distribution_from_artifact`).
  Se normaliza a masa 1 (se rellena con ceros hasta la longitud máxima) y se
  calcula la distancia total variation `0,5 × Σ|p_i − q_i| ∈ [0,1]`; umbrales
  versionados: `≥ 0,15` warning, `≥ 0,30` high. Si falta distribución en algún
  lado, `skill_distribution_tv=null`.
- **Nivel global:** el máximo de volumen y skills (`high > warning > none`); el
  vector de distribución se guarda en la fila para poder comparar el run
  siguiente aunque el gate rechace y no exista versión publicada.
- **Coste:** `estimated_cost_eur = round(duration_seconds × cluster_hourly_rate_eur / 3600, 6)`
  con la tarifa versionada `0,75 €/h` del clúster de job single-node
  `Standard_D4ds_v4` de referencia del proyecto; sin SQL warehouse, serving ni
  Vector Search. `duration_seconds` es la duración del build medido por el
  wrapper (la sobrecarga de monitorización es de segundos y está dentro del
  margen; se estima con la duración previa a la monitorización).

## 5. Alertas y qué mirar en caso de incidencia

Códigos ordenados y únicos en `alerts` (nivel `critical` si aparece alguno
crítico; si no, `warning`; vacío `none`):

| Código | Nivel | Condición | Qué mirar |
|---|---|---|---|
| `gate_rejected` | critical | `gate_status="rejected"` | Motivo en `gate_reason`/decisión y métricas frente a `thresholds_v1`; no se publica ni se mueve `champion`; revisar calibración/banco (T-13) |
| `run_degraded` | critical | `run_status="degraded"` | Fase degradada en el motivo saneado (`tracking`, `publicación`, `configuración`…); revisar MLflow/UC o almacén |
| `determinism_failed` | critical | `determinism_ok=false` | Reproducibilidad del evaluador/entrenamiento; no promover |
| `freshness_stale` | warning | `data_age_days > 8` (config) | Antigüedad de `data_date` frente a la fecha UTC; revisar el job semanal/export (el workflow público falla también con > 8 días) |
| `metric_regression:<métrica>` | warning | Empeoramiento frente al run anterior por encima de la tolerancia 0,01 (`higher_is_better` salvo `unknown_skill_rate` `lower_is_better`; épsilon 1e-9) | Diferencia de métrica y cambios de corpus/skills; el gate ya bloquea regresiones frente al campeón publicado, esta alerta cubre también runs rechazados |
| `threshold_failed:<métrica>` | warning (dentro de fila no rechazada) | Falla un umbral de `thresholds_v1` cuando la fila tiene las 8 métricas | Igual que `gate_rejected`; se calcula solo con métricas completas (una fila degradada sin métricas no dispara alertas de umbral) |

- La frescura usa `today` explícito o `clock` inyectable (fecha UTC real por
  defecto en producción; los tests siempre inyectan reloj). Una `data_date`
  futura respecto de `today` es un error controlado de validación.
- `alert_level` se valida contra `alerts`; en caso de incidencia, consultar la
  última fila de `ops.recommender_runs` (orden por `recorded_at`), el motivo
  saneado y el resumen del run del job (`summary["monitor"]`).

## 6. Rollback

- **Función:** `publish.rollback_to_version(version, *, storage, config,
  export_prefix, today=None, clock=None, alias_setter=None)` lee
  `gold/recommender_model/<version>/recommender.json` y `meta.json` del almacén
  inyectado, valida el par con `_champion_from_pair` (contrato, esquema,
  denylist, `artifact.gate_status` y `meta.gate_status` ambos `"promoted"` y
  coherentes, hashes `content_sha256`/`artifact_sha256`, `size_bytes`, versión y
  coherencia `meta.metrics == artifact.gate_metrics` — reutiliza la resolución
  validada INFO-2/M-3/D-2), escribe `${export_prefix}/recommender.json`
  **byte a byte igual** al artefacto versionado con relectura verificada
  (`_write_verified`) y actualiza `latest.json` con `build_latest(meta, config)`.
  No modifica ninguna versión versionada ni el `meta.json`; no escribe
  `meta.json` junto al export.
- **Atomicidad de mejor esfuerzo:** antes de escribir guarda los bytes previos
  de la copia pública y de `latest` (y el `model_version` previo de `latest`
  para `previous_version`); calcula `latest` antes de tocar la copia pública.
  Si la escritura verificada de `latest` falla tras escribir la copia pública,
  restaura la copia pública previa (y `latest` si quedó modificado o no era
  recuperable) y lanza un `StorageError` controlado que indica el estado
  (`copia pública: restaurada` / `latest: conservado el contenido previo`), sin
  rutas ni datos sensibles; si la propia restauración falla, el error lo
  documenta (`restauración fallida (<Tipo>)`). No hay mezcla silenciosa: el
  fallo siempre se propaga como error controlado con el estado resultante.
- **Idempotencia:** si la copia pública y `latest` ya coinciden byte a byte,
  `public_updated=false`/`latest_updated=false` y no reescribe; si no, escribe
  y reporta `true`. Si `latest.json` falta (I-4: “latest ausente = sin
  campeón”), se repone desde el `meta.json` versionado (`latest_recreated=true`)
  y la copia pública ausente también se recrea. Si `latest` apuntaba a otra
  versión, `previous_version` informa de la versión previa.
- **Errores controlados:** versión inexistente o incompleta
  (`PublishError`/`PublicationConflictError`), par corrupto/incoherente
  (`PublicationConflictError`: hash/tamaño/métricas/versión/`gate_status` del
  artefacto o de `meta`), fallo de lectura/escritura/relectura
  (`StorageError`/`PublishError`, incluido el estado parcial restaurado); nunca
  sobrescribe versiones ni mueve `latest`/copia pública si la validación falla.
- **Alias `champion` opcional y resolución de versión (M-08-1):**
  `alias_setter(model_version)` se invoca tras verificar la escritura con el
  `model_version` del artefacto (`vYYYYMMDD-xxxxxxxx`). El helper puro
  `publish.resolve_registry_version(model_version, *, list_versions,
  get_run_params)` recorre las versiones del modelo registrado, lee el
  parámetro `model_version` del run de cada versión y devuelve la **versión
  numérica** única del registry (`"3"`, `"4"`, ...); `publish.build_champion_alias_setter(client,
  model_name)` compone ese resolvedor con `set_registered_model_alias(model_name,
  "champion", <versión numérica>)`. Sin coincidencia, con más de una
  coincidencia o con versión no numérica lanza `PublishError` controlado y el
  alias no se mueve. En el clúster el wrapper del notebook inyecta
  `publish.build_champion_alias_setter(MlflowClient(), model_name)`; en CLI
  offline se usa `None` (`alias_requested=false`). Cualquier fallo del setter
  se amortigua en fail-soft (`alias_requested=true`, `alias_updated=false`,
  `alias_error` saneado con `_safe_reason` + escáner del contrato, sin correos,
  rutas ni secretos). El movimiento real del alias en UC durante un rollback no
  se ha ejercitado en vuelo (`[NO VERIFICADO]`, §12).
- **Prueba offline v2→v1 (v2 peor):** `test_rollback_republishes_v1_bytes_latest_and_keeps_v2_versioned`
  publica `v1` y `v2` con métricas peores en `v2` (`recall_at_10` y `mrr` de
  `0.5`), ejecuta rollback a `v1`, comprueba copia pública byte a byte,
  `latest`, `v2` intacta, idempotencia y campeón resuelto. El resto de tests de
  rollback (11 en total) cubren versión ausente/incompleta, corrupción, métricas
  manipuladas, `gate_status` no promovido en `meta` o en el artefacto,
  restauración del estado previo si falla `latest` (y documentación si la
  restauración también falla), resolución de la versión numérica del registro
  con doble offline (y fail-soft sin mover alias si no hay coincidencia), alias
  opcional con éxito/fallo saneado (incluida excepción `PublishError` con
  correo/ruta sintéticos) y CLI con códigos 0/1/2.
- **CLI offline:**
  `python databricks_notebooks/cv_recommender/cli.py rollback --version <v>
  --storage-root <dir local> --config-dir databricks_notebooks/cv_recommender
  --export-prefix gold/web_export_dev [--json]` (0 éxito, 1 rechazo/error
  controlado, 2 uso/entrada inválida).
- **Procedimiento en clúster/ADLS sin SQL warehouse:** el notebook
  `cv_recommender_build.ipynb` tiene un widget opcional `rollback_version`
  (vacío por defecto; el build normal no cambia). Si se informa, el wrapper
  llama a `publish.rollback_to_version(rollback_version, storage=
  DbutilsPublicationStorage sobre dbutils.fs, config=contract_v1,
  export_prefix, today=<UTC real>, alias_setter=<cliente UC real que asigna
  champion>)` antes de leer gold, devuelve un resumen JSON
  `{"status":"rollback"|"degraded","mode":"rollback","rollback":{...}}` y sale
  con código 0; el job no usa SQL warehouse. Se invoca con un run parcial de la
  tarea `Build_CV_Recommender` pasando `notebook_params.rollback_version=<v>`
  (misma ruta `dbutils.fs` y mismo `rollback_to_version` que la CLI; si se usa
  el job semanal completo no se informa el widget). Para ADLS local/CLI se puede
  espejar la carpeta versionada y el prefijo público a un directorio y ejecutar
  la CLI offline.

## 7. Wrapper, job y fail-soft

- **Captura de métricas:** el wrapper envuelve `training.train_candidate` en un
  `trainer` fino que guarda el `TrainingResult` en memoria (`captured_result`)
  para construir la fila con `report["metrics"]`, `lineage`, artefacto y bytes;
  `publish.build_and_publish` no cambia de firma ni de comportamiento.
- **Escritura con Spark DataFrame API (sin SQL):** si la tabla
  `<catalog>.ops.recommender_runs` existe (`spark.catalog.tableExists`), se leen
  sus filas con `spark.table(...).collect()` para idempotencia
  (`is_duplicate_run`) y fila previa (`select_previous_row`), se construye la
  fila validada con `monitor.build_operations_row`, se convierte a `StructType`
  a partir de `monitor.ops_column_specs()` (mapa de tipos lógicos a tipos Spark)
  y se escribe: `saveAsTable` en modo append si la tabla no existe (la crea
  idempotentemente con el esquema lógico) o `insertInto` si ya existe. Después
  se relee con `spark.table(ops_table).where(F.col("run_id") == ...)` y se
  verifica con `monitor.check_readback` (1 fila y columnas coincidentes).
- **Idempotencia por `run_id`:** si el `run_id` ya tiene fila, no se escribe y
  `summary["monitor"]` reporta `status="duplicate"`, `duplicate=true`,
  `row_written=false`.
- **Fail-soft:** todo el bloque de monitorización (`_write_monitor_row`) está
  dentro de `try/except`; un fallo de monitorización (config, tabla, escritura,
  lectura) deja
  `summary["monitor"]={"status":"degraded","row_written":false,"reason":<saneado>}`
  y el notebook sigue saliendo con `dbutils.notebook.exit(json.dumps(summary))`
  (código 0). Un gate rechazado o un build degradado escriben fila
  (métricas/artefacto nulos si no hubo entrenamiento; `run_status="degraded"` y
  `gate_status="degraded"` en los caminos degradados; motivo saneado).
- **Caminos degradados y fila ops (m-08-5):** el wrapper resuelve `data_date`
  antes de cargar el banco y define `_degraded_final(reason)` como salida de
  los caminos degradados: construye el resumen degradado y llama a
  `_write_monitor_row`, que aplica idempotencia por `run_id`, validación
  `monitor.build_operations_row` y fail-soft. Así escriben (o intentan escribir,
  si Spark/UC falla) fila en `ops.recommender_runs` los degradados de:
  parámetros `storage_account`/`container`/`export_prefix`/`git_commit`
  ausentes o inválidos, `max_offers`/`backend`/`export_prefix` inválidos, carga
  de configuración restante, banco sintético, lectura de gold, sin ofertas
  elegibles y sin ofertas compatibles con el contrato. **Sin datos mínimos no
  hay fila**: los caminos previos sin directorio de paquete, sin `catalog`
  (no hay nombre de tabla), fallo de importación de `cv_recommender`, sin
  sesión de Spark, `pyspark` no disponible, fallo al cargar `contract_v1` o sin
  un `data_date` válido resoluble (export `meta.json` y gold) devuelven
  `_degraded` sin fila, porque `monitor.build_operations_row` exige
  `data_date` válido y sesión Spark para escribir. La rama de rollback
  (`rollback_version`) no escribe fila ops: devuelve su resumen
  `{"status":"rollback"|"degraded","mode":"rollback","rollback":{...}}` y su
  auditoría queda en el JSON de salida; cablearla a ops queda como traspaso a
  T-13 si se desea.
- **Resumen:** se añade la clave `summary["monitor"]` (status, table, run_id,
  row_written, duplicate, drift, alerts, alert_level, readback, reason); no se
  rompe ninguna clave previa del resumen T-07.
- **Job/bundle:** `resources/elt.job.yml` no necesita cambios permanentes: la
  tarea `Build_CV_Recommender` mantiene `timeout_seconds: 300`, dependencias
  `Gold_Complete_Catalog`/`Build_for_Web-Dashboard`, `Publish_Run_Summary`
  `ALL_DONE` y job 1800 s. La monitorización añade unos segundos (lectura de
  una tabla ops pequeña, una fila y relectura) dentro del margen del notebook
  (~78 s en el run #1) frente a 300 s/1800 s; en el run #2 la ejecución de la
  tarea fue de 174 s (notebook 118,188 s) frente a 102 s/77,8 s del run #1
  (+~40 s de notebook, dentro de 300 s con margen de 126 s; en el job semanal
  el clúster ya está caliente por las tareas previas; impacto en el job
  completo `[NO VERIFICADO]`). Para el run parcial controlado se subió
  temporalmente el timeout a
  900 s en dev (igual que T-07, por el arranque del clúster en run parcial) y se
  restauró a 300 s y se redeployó dev al terminar.

## 8. Run real de dev #2

### 8.1 Pre-checks y procedimiento

- **Fecha UTC:** 2026-12-28 (run iniciado 11:42:43Z, terminado 11:53:00Z).
- **`warehouses list` antes:** `Serverless Starter Warehouse`, `state=STOPPED`,
  `num_clusters=0` (0 ventanas SQL). `ops` tenía `ai_extraction_runs`,
  `ai_extraction_versions` y `run_metrics`; `recommender_runs` no existía.
- **`databricks bundle validate -t dev --profile vs_code`:** `Validation OK!`
  (rc=0).
- **Deploy dev:** `databricks bundle deploy -t dev --profile vs_code` →
  `Updated jobs.elt`, `Files: 7 uploaded` (solo dev, sin prod; 0 €; no ejecuta
  el job). Para el run parcial se subió temporalmente `timeout_seconds` de
  `Build_CV_Recommender` a 900 s en dev (el arranque del clúster consume ~442 s
  en run parcial, igual que en T-07) y se restauró a 300 s con redeploy dev al
  terminar; `bundle summary` posterior confirma
  `Build_CV_Recommender.timeout_seconds=300` y job `timeout_seconds=1800`.
- **Ejecución controlada:** `databricks jobs run-now --profile vs_code -o json
  --json @<json>` con `{"job_id": 320947022571947, "only":
  ["Build_CV_Recommender"]}`: **1 ejecución parcial** (resto de tareas
  `SKIPPED`/`DISABLED`). Run del job `490782787207524`, tarea
  `389110871649080`, `SUCCESS`; duración del run `616,643 s` = setup `442 s` +
  ejecución `174 s`; notebook `118,188 s`; salida del notebook código 0 con
  resumen JSON (`dbutils.notebook.exit`). No hizo falta una segunda ejecución.
- **`warehouses list` después:** `state=STOPPED`, `num_clusters=0` (0 ventanas
  SQL). Deploy/redeploy, lecturas de metadatos UC y API MLflow: 0 €.

### 8.2 Resultado del run (saneado)

- **Sonda:** `numpy` 2.1.3 (backend efectivo `numpy`), `mlflow` 3.0.1, Spark
  4.0.0; `data_date=2026-12-16`, `today_utc=2026-12-28`; `fact_offers` 38 863
  ofertas; `dim_skill_list` 95 = taxonomía `v1`; 2 000 ofertas candidatas
  leídas, 1 000 indexadas, 23 descartadas por el escáner del contrato
  (`offers_skipped=23`); `taxonomy_skill_count=95`.
- **MLflow/UC:** experimento compartido `talent-market-lens/cv-recommender`,
  run `b742090aef4b4976ad2f5ab604291e76` `FINISHED`; modelo
  `job_offers_dev.ops.talent_market_lens_cv_recommender`, versión **3**
  `READY`, alias `challenger`, `model_version=v20261216-d25f82ea`,
  `git_commit=e1ecc4a2e8ee107651f51c5f3e5dc1c5a1cf0caa` (HEAD del bundle con los
  cambios de T-08 aún sin commitear), backend `numpy`, artefacto 186 760 bytes;
  `model/MLmodel` + `model/recommender.json` en `runs:/b742.../model`
  (`register_source=runs_model_dir`); alias `champion` sin tocar.
- **Métricas (API MLflow `runs/get`, sin SQL):** `recall_at_10=0.771111`,
  `precision_at_5=0.178286`, `mrr=0.625163`, `ndcg_at_10=0.63648`,
  `skill_coverage=0.895425`, `unknown_skill_rate=0.036364`,
  `abstention_accuracy=1.0`, `determinism_ok=1`, `artifact_size_bytes=186760`;
  `params`: `backend=numpy`, `model_version=v20261216-d25f82ea`,
  `data_date=2026-12-16`, `taxonomy_version=v1`,
  `thresholds_version=thresholds_v1`, `bank_version=synthetic_cvs_v1`.
- **Gate:** `gate_status=rejected` (sin campeón previo, `regressions=[]`), 4
  umbrales incumplidos: `mrr=0.625163 < 0.85`,
  `ndcg_at_10=0.63648 < 0.8`, `precision_at_5=0.178286 < 0.22`,
  `recall_at_10=0.771111 < 0.85`; sin publicación, sin versión versionada, sin
  `latest`, sin copia pública y sin `champion`. No se maquillaron umbrales ni
  banco (calibración en T-13).
- **Fila ops escrita y verificada (`summary["monitor"]`):** `status=ok`,
  `table=job_offers_dev.ops.recommender_runs`, `run_id=490782787207524`,
  `row_written=true`, `duplicate=false`,
  `readback={"ok":true,"rows_for_run":1,"mismatched_columns":[]}`;
  `alert_level=critical`; `alerts=["freshness_stale","gate_rejected",
  "threshold_failed:mrr","threshold_failed:ndcg_at_10",
  "threshold_failed:precision_at_5","threshold_failed:recall_at_10"]`; deriva
  de primer run `drift_detected=false`, `drift_level="none"`,
  `drift_detail="sin run anterior (baseline)"`, `previous_run_id=null`,
  `volume_delta_ratio=null`, `skill_distribution_tv=null`; `data_age_days=12`;
  coste de fila estimado `0,024623 €` (duración de build 118,188 s × 0,75 €/h).
  `gate_reason` es el motivo del gate recortado a 120 caracteres; sin texto
  libre ni PII.
- **Metadatos UC (`databricks tables get job_offers_dev.ops.recommender_runs`,
  sin warehouse):** tabla `MANAGED`/`DELTA` con **42 columnas** en el orden del
  esquema lógico (`run_id` string; `alerts` `array<string>`;
  `skill_distribution` `array<bigint>`; `estimated_cost_eur` double;
  `data_age_days` bigint), `updated_at=2026-12-28T11:52:50Z`. La escritura usó
  la creación idempotente (`saveAsTable`) al no existir la tabla; la rama
  `insertInto` sobre tabla existente queda cubierta por tests estáticos y
  pendiente de un segundo run con la tabla ya creada
  (`[NO VERIFICADO]` en vuelo real). El notebook no usó `spark.sql` ni `%sql`.
- **Idempotencia:** no hubo duplicado (`duplicate=false`); un rerun con el mismo
  `run_id` reportaría `status=duplicate` sin escribir (cubierto por tests y por
  la rama del wrapper).

### 8.3 Coste real/estimado

| Concepto | Valor |
|---|---:|
| Run parcial dev de T-08 (único) | `490782787207524` |
| Duración total del run | 616,643 s (setup 442 s + ejecución 174 s) |
| Coste estimado (0,75 €/h) | **~0,128 €** (0,128467 €) |
| Coste de fila (build 118,188 s) | 0,024623 € |
| Acumulado bloque B (T-07 ~0,315 € + T-08 ~0,128 €) | **~0,443 € ≤ 0,70 €** |
| Ventanas SQL / warehouse | 0 / `STOPPED` antes y después |
| Correcciones fix-pass T-08 (§9.1) | delta **0 €** (sin ejecuciones, red, CLI Databricks, Spark ni SQL) |
| Factura real DBU/Azure/Account Console | `[NO VERIFICADO]` |

## 9. Comandos y resultados literales

| Comando | Resultado |
|---|---|
| `python -m pytest databricks_notebooks/tests/test_cv_recommender_monitor.py -q -k "ops or drift or freshness or alert"` | **38 passed** (selecciona 38/38 del fichero) |
| `python -m pytest databricks_notebooks/tests/test_cv_recommender_monitor.py -q` | **38 passed** |
| `python -m pytest databricks_notebooks/tests/test_cv_recommender_publish.py -q -k rollback` | **11 passed**, 36 deselected |
| `python -m pytest databricks_notebooks/tests/test_cv_recommender_publish.py -q` | **47 passed** (36 previos + 11 de rollback) |
| `python -m pytest databricks_notebooks/tests/test_cv_recommender_publish.py -q -k "gate or version or meta or rollback or fail_soft or bundle_task or idempotent"` | **47 passed** (el filtro oficial T-07 selecciona los 47) |
| `python -m pytest databricks_notebooks/tests/test_cv_recommender_publish.py -q -k "gate or version or meta or rollback or fail_soft"` | **46 passed**, 1 deselected |
| `python -m pytest databricks_notebooks/tests/test_cv_recommender_contract.py -q` | **41 passed** |
| `python -m pytest databricks_notebooks/tests/test_cv_recommender_extraction.py -q` | **27 passed** |
| `python -m pytest databricks_notebooks/tests/test_cv_recommender_features.py -q` | **25 passed** |
| `python -m pytest databricks_notebooks/tests/test_cv_recommender_eval.py -q` | **28 passed** |
| `python -m pytest databricks_notebooks/tests/test_cv_recommender_mlflow.py -q` | **17 passed** (138 previos en total) |
| `python databricks_notebooks/cv_recommender/cli.py validate --config-dir databricks_notebooks/cv_recommender` | rc=0; `Contrato válido: schema_version=1, artifact_max_bytes=2097152, meta_max_bytes=65536, ops=ops.recommender_runs; 1 fixture(s) o artefacto(s) validado(s).` |
| `python databricks_notebooks/cv_recommender/cli.py convergence --check specs/017-CV-Recommender/convergence.md` | rc=0; `Matriz de convergencia válida: 16 RF (En curso=4, Pendiente=8, Verde=4).` |
| `python databricks_notebooks/cv_recommender/cli.py eval --bank databricks_notebooks/cv_recommender/fixtures/synthetic_cvs --artifact databricks_notebooks/cv_recommender/fixtures/synthetic_cvs/artifact_fixture.json --require-thresholds` | rc=0; `Evaluación válida: model_version=v20261216-1a2b3c4d, data_date=2026-12-16, bank_version=synthetic_cvs_v1, thresholds_version=thresholds_v1; 30 consultas de recuperación (15 de banco + 15 holdout), 19 casos de abstención; umbrales cumplidos.` + 8 métricas |
| `databricks bundle validate -t dev --profile vs_code` | `Validation OK!` (rc=0) |
| `databricks warehouses list --profile vs_code -o json` (antes y después) | `num_clusters=0`, `state=STOPPED` (0 ventanas SQL) |
| `git diff --check` | rc=0 |
| `databricks jobs run-now --profile vs_code -o json --json @<json>` con `only: ["Build_CV_Recommender"]` | `SUCCESS`; run `490782787207524`, tarea `389110871649080`, setup 442 s + ejecución 174 s = run 616,643 s; resumen JSON con `status=rejected`, `gate_status=rejected`, `model_version=v20261216-d25f82ea`, `monitor.status=ok`, `monitor.row_written=true`, `monitor.duplicate=false`, `monitor.readback.ok=true` |
| Lectura del resultado (`jobs get-run-output` del task run) y metadatos UC (`tables get job_offers_dev.ops.recommender_runs`), `runs/get` MLflow, `model-versions` UC | resumen JSON con `monitor.alerts` (6, críticas), deriva baseline, `data_age_days=12`; tabla `MANAGED`/`DELTA` de 42 columnas; run MLflow `FINISHED`; versión `3` `READY`; `champion` sin tocar |
| `databricks bundle deploy -t dev --profile vs_code` (run con timeout temporal 900 s y redeploy final con 300 s) | rc=0; `Updated jobs.elt`; `bundle summary` final: `Build_CV_Recommender.timeout_seconds=300`, job 1800 s |

Cobertura de `test_cv_recommender_monitor.py` (38 tests): configuración
versionada y rechazo de valores/extra; esquema lógico cerrado de 42 columnas y
nombre cualificado; construcción/validación de fila con métricas, conteos,
hashes, coste, frescura y JSON canónico; rechazo de claves extra/denylist y
valores sensibles (email, URL, ruta de usuario, SAS, Bearer, token, etc.);
saneado/truncado de `gate_reason`; idempotencia y detección de duplicados desde
dicts y JSON; selección de fila previa; deriva baseline/estable/volumen
warning-high/skills TV warning-high, TV normalizada con padding y bordes;
umbrales de deriva desde configuración; frescura fresca/límite 8 días/9 días,
reloj inyectable y fecha futura rechazada; gate rechazado y run degradado
críticos; regresión de métricas frente al run anterior con tolerancia
inclusiva/épsilon y `unknown_skill_rate` menor-es-mejor; `determinism_ok`
crítico; alertas de umbral con `thresholds_v1`; consistencia/orden de códigos y
validación de `alerts` mixtas/no textuales sin `TypeError`; test directo de
`evaluate_alerts` (frescura, regresión, reloj inyectable y fecha futura);
coste estimado; verificación de lectura de vuelta; distribución de skills desde
ofertas y artefacto; fila degradada sin artefacto; AST sin red/Spark/SQL/MLflow;
comprobaciones estáticas del notebook (Spark DataFrame API, sin `spark.sql` ni
`%sql` ni texto interno, fail-soft, `dbutils.notebook.exit`, widget de rollback,
`_write_monitor_row`/`_degraded_final`, resolución numérica del alias y salidas
degradadas con fila ops) y escaneo de la evidencia sin secretos/rutas absolutas.
Sin `skip`/`xfail`.

Cobertura de rollback en `test_cv_recommender_publish.py` (11 tests): v2→v1 con
`v2` peor (`recall_at_10` y `mrr` de `0.5`), copia pública byte a byte, `latest`
y `v2` intacta; idempotencia; versión ausente/incompleta; versión corrupta,
métricas manipuladas y `gate_status` no promovido en `meta` o en el artefacto
sin tocar copia pública/`latest`; reposición de `latest` y copia pública
ausentes (I-4); restauración del estado previo al fallar la escritura de
`latest` (y documentación de la restauración fallida); resolución pura de la
versión numérica del registry y fail-soft sin mover alias si no hay
coincidencia; alias opcional con éxito y fallo saneado/fail-soft (incluida
excepción `PublishError` con correo/ruta sintéticos); CLI offline con códigos
0/1/2, `--json`, errores de configuración/prefijo y smoke de `validate`;
corrupción por CLI rc=1 sin cambios. Sin `skip`/`xfail`.

### 9.1 Correcciones del informe del verificador (fix-pass T-08)

Delta sin coste adicional (delta 0 €; sin red, CLI Databricks, Spark, SQL ni
warehouse). No se tocaron `spec.md`, `plan.md`, `tasks.md`, `convergence.md`,
`evidence.md`, `AGENTS.md`, `resources/elt.job.yml`, `mlflow_tracking.py` ni
configs previas; `docs/costs.md` sin cambio adicional.

| ID | Corrección aplicada | Tests / evidencia |
|---|---|---|
| **M-08-1** | Resolución de la versión numérica del registry antes del alias: helpers puros `publish.resolve_registry_version(model_version, *, list_versions, get_run_params)` y `publish.build_champion_alias_setter(client, model_name)`. Recorren `search_model_versions` del modelo registrado, leen el parámetro `model_version` del run de cada versión y devuelven la versión numérica única (`"3"`, `"4"`, ...) antes de `set_registered_model_alias(model_name, "champion", <numérica>)`. Sin coincidencia, ambiguo o no numérico → `PublishError` controlado; el rollback lo amortigua en fail-soft (`alias_updated=false`, `alias_error` saneado) y no mueve alias. El wrapper del notebook usa `publish.build_champion_alias_setter(MlflowClient(), model_name)` en `_rollback_alias`. | `test_rollback_alias_setter_resolves_registry_version_and_fail_soft` (doble de registry con `search_model_versions`/`get_run`, alias recibe `"3"` numérico; sin coincidencia no llama a `set_registered_model_alias`); estáticas del notebook (`publish.build_champion_alias_setter(`, sin `set_registered_model_alias` en `_rollback_alias`). Movimiento real del alias en UC `[NO VERIFICADO]` (§12). |
| **m-08-1** | Rollback con mejor esfuerzo atómico: guarda bytes previos de copia pública y `latest`, calcula `latest` antes de escribir; si falla la escritura verificada de `latest`, restaura la copia pública previa y `latest` si quedó modificado y lanza `StorageError` controlado con el estado (`copia pública: restaurada`, `latest: conservado el contenido previo` o `restauración fallida (<Tipo>)`). Sin mezcla silenciosa. | `test_rollback_restores_previous_state_when_latest_write_fails` (almacén falso que falla al escribir `latest`: estado restaurado y error saneado; variante que corrompe y falla también al restaurar: documentado en el error). |
| **m-08-2** | `alias_error` pasa por `_safe_reason`, que acota a 240 caracteres y aplica el escáner del contrato (patrones de correo/ruta/URL/SAS/Bearer/tokens y límite ampliado a 240); si hay contenido prohibido devuelve mensaje genérico `error en alias champion (<Tipo>)`. | `test_rollback_alias_error_is_sanitized_for_cv_recommender_exception` (`PublishError` con correo y ruta sintéticos → `alias_error == "error en alias champion (PublishError)"`, sin marcadores en `to_dict()`). |
| **m-08-3** | `_published_pair_errors` exige `artifact.gate_status == "promoted"` y `meta.gate_status == "promoted"` (coherentes) además de hashes/métricas; un artefacto republicable con `gate_status="challenger"` se rechaza aunque sus hashes se recalcularan. | `test_rollback_rejects_artifact_gate_status_not_promoted` (`PublicationConflictError` con `artifact.gate_status`, copia pública/`latest`/v2 intactas). |
| **m-08-4** | `validate_operations_row` comprueba que todos los códigos de `alerts` son textuales antes de comparar con `sorted(alerts)`; listas mixtas devuelven hallazgos en vez de `TypeError`. | `test_ops_row_validation_mixed_alert_codes_returns_errors_not_type_error` (`[123, "gate_rejected"]`, `["gate_rejected", null]`, `[{"a": 1}, "x"]`, `[true, "gate_rejected"]`). |
| **m-08-5** | Wrapper refactorizado: `data_date` se resuelve antes del banco; `_write_monitor_row` encapsula la fila ops fail-soft/idempotente y `_degraded_final` la invoca en los caminos degradados con datos mínimos (widgets `storage_account`/`container`/`export_prefix`/`git_commit`, `max_offers`/`backend`/`export_prefix`, configuración restante, banco, gold, sin ofertas, sin registros compatibles) con `run_status="degraded"` y `gate_status="degraded"`. Sin datos mínimos (sin paquete, sin `catalog`, fallo de import, sin Spark, `pyspark` no disponible, fallo de `contract_v1` o sin `data_date` válido) se devuelve `_degraded` sin fila (documentado en §7). La salida final JSON se mantiene con código 0. La rama de rollback no escribe fila ops (auditoría en el JSON de salida; traspaso a T-13 si se desea). | Estáticas nuevas `test_ops_notebook_degraded_paths_attempt_monitor_row_and_resolve_alias_numeric` y checks adicionales en `test_ops_notebook_writes_spark_dataframe_without_sql_and_is_fail_soft`; `compile()` de las 4 celdas y ausencia de `spark.sql`/`%sql`/`today=None`/`description_clean`. Ejecución real de caminos degradados no ejercitada (`[NO VERIFICADO]`, §12). |
| **i-08-1** | Eliminada la variable muerta `errors` de `build_operations_row`; `recorded_at` se valida de forma temprana con `MonitorError` controlado. | Tests de fila existentes en verde; `test_ops_row_rejects_missing_extra_keys_and_bad_types` cubre errores de validación. |
| **i-08-2** | Test directo de la API pública `evaluate_alerts`. | `test_alert_evaluate_alerts_direct_freshness_regression_and_future`. |
| **i-08-3** | El fixture v2→v1 simula realmente métricas peores en v2 (`recall_at_10=0.5`, `mrr=0.5`) y el test afirma que v2 es peor que v1 en `meta.metrics`. | `_publish_v1_and_v2` + `test_rollback_republishes_v1_bytes_latest_and_keeps_v2_versioned`. |
| **i-08-4** | Traspasos T-07: M-4/M-5 a T-13; I-3 (política de fallback local) se mantiene explícitamente como traspaso a T-13 sin cambio de política en T-08; I-4 resuelto y probado. | §10. |
| **i-08-5/i-08-6** | `[NO VERIFICADO]` se mantienen la rama `insertInto`/tabla de tres partes y el segundo run con idempotencia real/deriva no-baseline; la rama de rollback del notebook no escribe fila ops y se documenta en §7 y §10. | §7, §10 y §12. |

## 10. Decisiones M-4/M-5 y traspasos

- **M-4 → T-13 (con aviso a T-11):** se mantiene la subclase
  `RecommenderMlflowClient` en el notebook para no arriesgar el flujo real
  MLflow/UC ya probado en T-07 durante el único run de T-08; su extracción a
  `mlflow_tracking.py` con dobles offline y tests, y la aclaración de que
  `model/MLmodel` es un contenedor declarativo con firma y no un pyfunc servible
  (sin `_load_pyfunc`, sin Model Serving), pasan a T-13. Justificación: cambio
  de alcance T-06/notebook con pruebas reales adicionales no presupuestadas;
  T-08 prioriza monitorización/rollback y el run #2.
- **M-5 → T-13 (con T-08):** la fila de monitorización hace visible la pérdida
  de corpus (`offers_skipped`, p. ej. 23 ofertas descartadas por `job_id` de 9
  dígitos en el run #1) y `offers_corpus`/`offers_indexed`; la decisión de
  eximir `job_id` de `phone_digits` en el contrato (requiere aprobación) o
  documentar el descarte, y extraer el adaptador de perfiles a función
  testeable, pasan a T-13. No se cambia el contrato en T-08.
- **I-4 resuelto:** el rollback repone `latest.json` ausente desde la versión
  versionada (documentado y probado offline).
- **Coherencia M-3/D-2/INFO-2 en rollback:** se reutiliza
  `_champion_from_pair`/`_published_pair_errors`; un par con `meta.metrics`
  manipulado, hashes/tamaño incoherentes o `gate_status` distinto de `promoted`
  (en `meta` o en el artefacto, m-08-3) se rechaza sin tocar copia pública ni
  `latest`.
- **I-3 sin cambio de política en T-08:** la política de fallback local no se
  modifica; se mantiene como traspaso explícito a T-13, donde se decidirá y
  documentará (hoy el fallback local no está autorizado en el flujo MLflow).
- **Rama de rollback y fila ops:** el rollback (widget `rollback_version`) no
  escribe fila en `ops.recommender_runs`; su auditoría queda en el resumen JSON
  de salida (`status`, `mode`, `rollback.model_version`, `previous_version`,
  `alias_*`). Si se quiere auditar también en ops, pasa a T-13.
- **Traspasos:**
  - **T-09:** consumir el artefacto publicado/`offer_index`; el run #2 sigue sin
    versión publicada si el gate rechaza (ver §8); `ranking_weights` y contrato
    intactos; `skill_distribution` de la fila ops puede servir de referencia de
    cobertura.
  - **T-11/T-10:** la copia pública `recommender.json` sigue sin existir si el
    gate rechaza; el contrato de `meta.json` versionado, `latest` y rollback ya
    está probado offline; el workflow de Pages deberá validar frescura cuando
    exista versión promovida.
  - **T-13:** documentar en `docs/RUNBOOK.md` el procedimiento de rollback
    (CLI offline y widget `rollback_version` en el clúster), la tabla
    `ops.recommender_runs` y sus alertas/deriva, la declaración de la tabla en
    `catalog_metadata`/`ops.json`, M-4/M-5, I-3 (política de fallback local),
    I-1 (`max_offers`/cobertura por entorno) y la calibración de
    umbrales/banco con datos reales. Incluye los hallazgos residuales de la
    re-verificación: `m-08-6` (si falla la escritura parcial de la propia copia
    pública, restaurar desde el snapshot o documentar el reintento idempotente;
    hoy el error no informa del estado), `i-08-7` (mensaje cosmético),
    `i-08-8` (rama `elif` inalcanzable), `i-08-9` (matizar en evidencia/runbook
    que un degradado tras fallo del hook `promote_champion` conserva
    `gate_status=promoted` con alerta `run_degraded`) e `i-08-10`
    (`_valid_model_version` con `contract_config`).
  - **T-14:** `experiment_name` compartido dev/prod (I-7) y deploy/run de prod
    solo con aprobación explícita; comprobar `warehouse STOPPED`.
  - **T-15:** matriz de convergencia y cierre; factura real en `docs/costs.md`.

## 11. Cómo verlo en la UI de Databricks (para la persona)

- **Tabla ops:** *Catalog Explorer* → catálogo `job_offers_dev` → esquema
  `ops` → tabla `recommender_runs` → pestaña *Sample Data*/*Columns* (42
  columnas del esquema lógico). La última fila del run #2 se identifica por
  `run_id`/`recorded_at`, con `gate_status`, `gate_reason`, métricas, conteos,
  `unknown_skill_rate`, `estimated_cost_eur`, `drift_*` y `alerts`; no requiere
  SQL warehouse para inspeccionar metadatos/columnas.
- **Experiments:** *Experiments* → *Shared* → `talent-market-lens` →
  `cv-recommender` → run del job #2 en *Parameters*/*Metrics*/*Artifacts*.
- **Model Registry (Unity Catalog):** *Catalog Explorer* → `job_offers_dev` →
  `ops` → *Models* → `talent_market_lens_cv_recommender` → versión/alias
  `challenger` (y `champion` solo si el gate publicó).
- **Artefactos:** si el gate rechazó el candidato no hay versión versionada,
  `latest` ni copia pública; si hubiera versión promovida, revisar
  `gold/recommender_model/<version>/recommender.json` + `meta.json`,
  `gold/recommender_model/latest.json` y `${export_prefix}/recommender.json`.

## 12. `[NO VERIFICADO]` y procedimiento (sin SQL warehouse)

| Punto | Estado | Cómo se verifica sin SQL warehouse |
|---|---|---|
| Publicación real en ADLS (`dbutils.fs` de versión/`meta.json`/copia pública/`latest`) | No ejercitada si el gate rechaza el run #2; probada offline con almacén local byte a byte | Provocar un run con gate en verde (calibración T-13) y verificar con `dbutils.fs`/lectura de artefactos y `latest` que copia pública y versión son byte a byte iguales |
| Rollback real en ADLS desde el clúster | No ejecutado (no hay versión publicada que restaurar si el gate rechaza); probado offline v2→v1 y CLI; la resolución numérica del alias está probada con doble offline, no en UC real | Tras existir al menos dos versiones publicadas, ejecutar run parcial con `notebook_params.rollback_version=<v>` y verificar resumen `status=rollback`, copia pública byte a byte y `latest`; o espejar a local y usar la CLI |
| Alias `champion` real en UC durante rollback (M-08-1) | `[NO VERIFICADO]` en vuelo real: en dev no hay versión promovida/publicada para ejecutar un rollback real; la resolución `model_version`→versión numérica del registry y el fail-soft sin mover alias están probados offline con doble de `MlflowClient` (`search_model_versions`/`get_run`) | Tras la calibración T-13 existir al menos dos versiones publicadas; ejecutar rollback real con `notebook_params.rollback_version=<v>` y comprobar en UC (`model-versions`/alias) que `champion` apunta a la versión numérica cuyo run declara el `model_version` republicado, y que un `model_version` sin versión no mueve el alias (`alias_updated=false`, `alias_error` saneado) |
| Escritura/lectura real de `ops.recommender_runs` con Spark y permisos DDL | Verificada en el run #2: `summary["monitor"].readback.ok=true` (1 fila, 0 columnas discrepantes) y `tables get` confirma `MANAGED`/`DELTA` con 42 columnas (sin warehouse); rama `insertInto` sobre tabla existente, `spark.catalog.tableExists` con nombre de tres partes y segundo run con idempotencia/deriva no-baseline no ejercitados en vuelo real (`[NO VERIFICADO]`) | Repetir un run parcial dev (presupuesto T-13/T-14) y verificar `duplicate`/append y `readback`; si falla el DDL, revisar permisos del propietario del job |
| Caminos degradados tempranos con fila ops (m-08-5) en vuelo real | `[NO VERIFICADO]` en vuelo: el run #2 completó entrenamiento y gate rechazado; los caminos degradados tempranos están cubiertos por tests estáticos/offline | Repetir un run parcial dev con un parámetro ausente/inválido (p. ej. sin `git_commit`) y verificar `summary["monitor"].row_written=true` con `run_status="degraded"`/`gate_status="degraded"` y `readback.ok=true`; sin parámetros mínimos (sin `catalog` o sin `data_date`) no hay fila |
| Duración del job completo de 11 tareas y aviso 1500 s/timeout 1800 s | No ejecutado (solo run parcial controlado) | Ejecutar el job semanal dev completo cuando toque (presupuesto T-14) y leer `jobs get-run`/`get-run-output`; sin SQL |
| Factura real DBU/Azure/Account Console del bloque B | Estimado ~0,443 € acumulado (T-07 ~0,315 € + T-08 ~0,128 €); `[NO VERIFICADO]` en factura | Azure Cost Analysis y Account Console (gratis), como en `docs/costs.md` |
| Calibración de umbrales/banco/cobertura con datos reales | El gate puede seguir rechazando (no se maquillan umbrales); calibración en T-13 | Repetir run dev tras T-13 con banco/umbrales revisados y nueva evidencia |
| Modelo registrado como pyfunc servible | `model/MLmodel` es contenedor declarativo con firma para UC; no se sirve con Model Serving (0 € por diseño) | M-4 en T-13; revisar `recommendations` en artefacto público y CLI/página en T-09..T-11 |
