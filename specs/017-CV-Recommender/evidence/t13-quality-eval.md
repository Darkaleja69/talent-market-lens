# Evaluación realista, auditoría del corpus real y registro de RF-17 — T-13 (spec 017)

- **Fecha:** 2027-01-01 (ampliación del bloque C2 aprobada por la persona el
  2026-12-31).
- **Rama / worktree:** `spec/017-cv-recommender` · `talent-market-lens-017`
  (HEAD de partida `03abcd7`).
- **Alcance:** auditoría saneada del corpus real en **1 run dev acotado** de
  `Build_CV_Recommender` (petición explícita de la persona; techo 0,30 €):
  **2 ejecuciones parciales** dentro del techo — run 1 `657660271139074`
  degradado por un bug de anidado/variable sombreada en `_trainer` (corregido
  en la misma tarea) y run real 2 `455698797338541` — con agregados calculados
  sobre el `fact_offers` completo y fixture `fixtures/real_corpus/`
  pseudonimizado; evaluación realista
  (`evaluación_version="eval_v2"`: camino real `retrieval.retrieve` +
  `ranking.rerank`, holdout sin fuga, splits calibración/validación/test,
  métricas por segmento con bootstrap determinista, diagnóstico por consulta,
  `years_experience`/preferencias en el banco, CLI `--split`/`--segment`/
  `--diagnostics`) y registro de **RF-17** en `convergence.py`,
  `config/contract_v1.json`, tests/fixtures de convergencia y `convergence.md`.
- **Fuera de alcance (T-14–T-17):** banco sintético v2 (≥300 CVs,
  `fixtures/synthetic_cvs_v2/`), taxonomía/alias v2, corrección del falso
  positivo de `job_id` de 9 dígitos, política de corpus (`max_offers`/ventana),
  configs `v2` de retrieval/ranking/embeddings, calibración de umbrales `v2`,
  paridad JS de la página y gate `promoted` en dev.
- **Coste:** **~0,00 € en desarrollo offline** + **el run dev acotado** de
  auditoría (2 ejecuciones parciales: 511,099 s + 575,371 s = 1 086,470 s →
  **~0,226 €** estimados ≤ 0,30 €; factura real `[NO VERIFICADO]`, anotado en
  `docs/costs.md`). **0 ventanas SQL**; warehouse `STOPPED` antes/después; sin
  prod; sin Vector Search ni Model Serving.
- **Saneado:** sin tokens, SAS, claves, correos, PII, rutas locales absolutas,
  `description_clean` ni texto libre de ofertas. Los agregados son recuentos y
  tasas; el fixture usa `job_id` sintéticos (`real-0001`…) y solo campos
  estructurados.

## 1. Fuentes y alcance

- `docs/constitution.md`: stdlib (pytest solo en tests), lógica en módulos
  comprobables, tests por cambio funcional, identificadores y comentarios en
  inglés, mensajes al usuario en español.
- `specs/017-CV-Recommender/spec.md`: RF-17 (y RF-5/RF-7/RF-9/RF-12/RF-16 como
  contexto de la evaluación y del presupuesto).
- `specs/017-CV-Recommender/plan.md`: §2.4 (evaluación offline y gate), §2.6
  (interfaz pública y CLI), §5/§6 (riesgos y presupuesto), §7 decisión 7
  (ampliación de alcance del 2026-12-31).
- `specs/017-CV-Recommender/tasks.md`: bloque T-13 (líneas ~468–528).
- Evidencia previa: `evidence/t07-publish.md` (run dev #1, gate rechazado),
  `evidence/t08-monitor.md` (run dev #2, `ops.recommender_runs`),
  `evidence/t01-gobierno.md` (presupuesto y decisiones).
- Código leído/reutilizado sin cambios: `retrieval.py`, `ranking.py`,
  `salary.py`, `training.py`, `mlflow_tracking.py`, `monitor.py`, `publish.py`,
  `features.py`, `contract.py`, `extract.py`, `taxonomy.py`; configs
  `contract_v1.json`, `retrieval_v1.json`, `rerank_v1.json`, `ranking_v1.json`,
  `salary_v1.json`, `thresholds_v1.json`, `publish_v1.json`, `monitor_v1.json`
  (solo se añadió `RF-17` a `required_rfs` en `contract_v1.json`).

**Restricciones respetadas:** no se modificaron `thresholds_v1.json`,
`retrieval_v1.json`, `rerank_v1.json`, `ranking_v1.json`, `salary_v1.json`,
`publish_v1.json`, `monitor_v1.json`, `fixtures/synthetic_cvs/` (manifest y
artefacto de fixture intactos), `docs/recommender/`, `.github/workflows/`,
`AGENTS.md`, `spec.md`, `plan.md`, `training.py`, `publish.py`,
`mlflow_tracking.py`, `monitor.py`, `features.py`, `contract.py`, `extract.py`,
`taxonomy.py`, `embedding.py`, `salary.py`, `report.py`, `llm_explain.py`; no
se añadieron dependencias; no se tocó producción; no se hizo commit ni push.

## 2. Ficheros nuevos o modificados

| Ruta | Contenido |
|---|---|
| `databricks_notebooks/cv_recommender/evaluate.py` | Evaluación `eval_v2`: contexto de scoring real (`retrieval.retrieve`+`ranking.rerank`+`salary`, configs `resolve_*` versionadas, `backend="pure"`), `rank_query`, holdout con exclusión explícita de la oferta origen (leave-one-out) y relevancia por skills ocultas, splits deterministas y estratificados (`assign_bank_splits`, `assign_holdout_split`), `bootstrap_ci` determinista, métricas por segmento, diagnóstico por consulta, campos opcionales del banco (`split`, `style`, `expected_seniority`, `years_experience`, `preferences`), `generate_skill_holdout(..., max_queries=…)`, reporte compatible (claves v1 + `evaluation_version`/`holdout_metrics`/`segment_metrics`/`diagnostics`). Se retiró el ranker simplificado (`_ModelContext`/`rank_offers`). |
| `databricks_notebooks/cv_recommender/schema.py` | Validación del reporte ampliada: claves opcionales `evaluation_version`, `holdout_metrics`, `segment_metrics`, `diagnostics` con validadores propios; el reporte v1 de 8 claves sigue validando. |
| `databricks_notebooks/cv_recommender/cli.py` | `eval` con `--split {calibration,validation,test}` repetible, `--segment CAMPO=VALOR` repetible y `--diagnostics`; salida con `evaluation_version`, `Selección`, holdout sin fuga, resumen de diagnóstico, segmentos con IC y fallos por consulta; `--bank/--artifact/--require-thresholds/--report/--thresholds` intactos. |
| `databricks_notebooks/cv_recommender/retrieval.py` | Nueva función pública `eligible_offers(offers, preferences=…, filters=…)` (mismos filtros duros que `retrieve`) para calcular relevancia sobre el corpus elegible. Sin cambios de comportamiento en `retrieve`. |
| `databricks_notebooks/cv_recommender/corpus_audit.py` | **Nuevo** módulo puro: `build_audit_report` (agregados saneados del corpus: distribuciones, cobertura de skills/salario, tasa de skills desconocidas, descartes de la muestra, runs previos), `sample_real_profiles`/`build_fixture` (fixture estratificado determinista y pseudonimizado), `profiles_to_jsonl`, `safe_label`/`_safe_identifier` (mismo saneado de identificadores operativos para `run_id` de MLflow y de `ops.recommender_runs`). |
| `databricks_notebooks/cv_recommender/convergence.py` | `DEFAULT_REQUIRED_RFS` pasa a `RF-1..RF-17` (`range(1, 18)`). |
| `databricks_notebooks/cv_recommender/config/contract_v1.json` | `RF-17` añadido a `required_rfs`. |
| `databricks_notebooks/cv_recommender_build.ipynb` | Widget `audit_dir` (por defecto `dbfs:/tmp/cv_recommender_audit`), lectura del snapshot estructurado completo (`fact_offers`/`fact_offer_skills`, nunca texto libre), auditoría + fixture fail-soft (`_run_corpus_audit`), escritura de `audit.json`/`manifest.json`/`profiles.jsonl` en la ruta DBFS y en `gold/cv_recommender_audit/<data_date>/`, contador `sample_rows_scanned` y `summary["audit"]`. El flujo de entrenamiento/gate/publicación/ops no cambia. |
| `databricks_notebooks/cv_recommender/fixtures/real_corpus/` | **Nuevo** fixture versionado: `manifest.json` + `profiles.jsonl` (perfiles estructurados reales pseudonimizados). `profiles.jsonl` queda exceptuado de la regla global `*.jsonl` en `.gitignore` y ambos ficheros llevan `-text` en `.gitattributes`. |
| `.gitignore` / `.gitattributes` | Excepción explícita `!databricks_notebooks/cv_recommender/fixtures/real_corpus/profiles.jsonl` (tras `*.jsonl`) para versionar el fixture, y `real_corpus/* -text` para conservar bytes/hash en checkouts Windows. |
| `databricks_notebooks/tests/test_cv_recommender_eval.py` | 46 tests (28 v1 actualizados a `eval_v2` + 18 nuevos T-13 con palabra clave del filtro oficial). |
| `databricks_notebooks/tests/test_cv_recommender_contract.py` | `required_rfs`/`_matrix`/test de convergencia a 17 RF y nuevo caso que detecta la falta de `RF-17`. |
| `databricks_notebooks/tests/fixtures/cv_recommender/convergence_{pending,green}.md` | Fila `RF-17` añadida (17 filas). |
| `databricks_notebooks/tests/test_cv_recommender_mlflow.py` | Expectativa de métricas del fixture y de claves opcionales del reporte actualizadas a `eval_v2`. |
| `docs/costs.md` | Anotación del coste del run de T-13 (estimado; factura real `[NO VERIFICADO]`). |
| `specs/017-CV-Recommender/{tasks.md,convergence.md,evidence.md,evidence/t13-quality-eval.md}` | Cierre documental de T-13. |

## 3. Diseño de la evaluación `eval_v2`

### 3.1 Camino real de scoring

- El evaluador ya no usa el ranker simplificado (`_rank_with_context`/
  `rank_offers`, retirado): cada consulta se puntúa con
  `retrieval.retrieve(...)` + `ranking.rerank(...)` sobre el artefacto, con las
  configs versionadas resueltas por `retrieval.resolve_retrieval_config`,
  `ranking.resolve_rerank_config` y `salary.resolve_salary_config`
  (`retrieval_v1`/`rerank_v1`/`salary_v1` por defecto) y `backend="pure"`
  (offline, sin `numpy`, determinista byte a byte).
- `as_of` del rerank es `artifact.data_date` (reloj nunca leído): la componente
  `freshness` es determinista.
- Profundidad acotada para corpus grandes: `EVAL_RETRIEVAL_TOP_N = 50`
  candidatos y `EVAL_RERANK_TOP_K = 50` recomendaciones por consulta
  (`recall@10`, `precision@5` y `nDCG@10` son exactos sobre esa profundidad;
  `MRR` es exacto hasta el rango 50; en el fixture de 16 ofertas es la
  ordenación completa).
- `rank_query(artifact, query, taxonomy, offers=…, …)` expone el camino real
  (usado por los tests y por la evaluación) y devuelve `ranked_job_ids`,
  abstención y metadatos de versión; no devuelve texto libre.

### 3.2 Sin fuga en el holdout (leave-one-out)

- El diseño anterior puntuaba la oferta origen dentro de su propio índice: la
  oferta oculta skills de sí misma y se autoevaluaba; con el camino real el
  origen queda siempre en el rango 1 (15/15 en el fixture), lo que hacía la
  métrica vacua.
- Ahora **la oferta origen nunca está indexada**: cada consulta de holdout se
  ejecuta con `offers = profile_index − {origen}` (exclusión explícita en
  `_evaluate_once`, verificada por test: el origen no aparece en
  `ranked_job_ids` y `set(ranked) == corpus − {origen}`).
- Relevancia sin etiquetas humanas: grado 2 para ofertas (≠ origen) que contienen
  todas las skills ocultas y grado 1 si contienen alguna; las consultas sin
  ninguna oferta relevante se descartan (contadas y con motivo en el
  diagnóstico). `hidden_skill_recovery_at_5` mide la fracción de skills ocultas
  presentes en las skills de las 5 primeras ofertas (≠ origen).
- Las métricas de holdout se reportan **separadas** en `holdout_metrics` (no se
  mezclan con las métricas etiquetadas del banco que usan los umbrales).
- `leakage_free` y `origin_excluded` **se derivan de los registros reales de la
  evaluación** (nunca constantes): `origin_excluded` es verdadero solo si la
  oferta origen queda fuera de cada índice (`origin not in index_ids`) y
  `leakage_free` exige además que ninguna consulta la tenga en su ranking
  (`origin_in_ranking`); con filtro de segmento que excluye el holdout ambos son
  vacíamente verdaderos. Un test simula una regresión del ranker que devuelve el
  origen en el ranking y comprueba que `leakage_free` pasa a `false`
  (`test_eval_leakage_flags_are_derived_from_holdout_records`).
- Límite residual declarado: el artefacto se entrena con el mismo snapshot de
  ofertas que se usa como índice de evaluación (evaluación transductiva); la
  separación train/eval de ofertas y la política de corpus se abordan en T-14
  (corpus/taxonomía/banco v2 con `fixtures/real_corpus/` como referencia).

### 3.3 Splits calibración / validación / test

- `assign_bank_splits(cases, seed=SPLIT_SEED)`:
  - si el manifest trae `split` explícito (campo opcional admitido para bancos
    v2), ese valor manda;
  - si no, derivación determinista y **estratificada**: dos estratos
    (`signal` y `negative` = ood + no_signal), orden por digest SHA-256 estable
    de `case_id` y reparto round-robin sobre los tres splits con rotación
    determinista por estrato (los casos negativos se reparten aunque el banco
    sea pequeño).
  - Fixture v1 (19 casos): `calibration=7` (5 señal + 2 negativos),
    `validation=6` (5 + 1), `test=6` (5 + 1); sin solapamiento y sin casos sin
    asignar.
- `assign_holdout_split(job_id)`: split determinista por digest del `job_id`
  origen (15 consultas → 3/9/3 en el fixture).
- `evaluate_bank(..., splits=[...])`: por defecto (None) todos; la CLI acepta
  `--split` repetible. Con filtro de splits, las métricas y el holdout se
  restringen a la selección.
- El manifest v1 **no se modifica**; la derivación de splits es estable entre
  procesos (`PYTHONHASHSEED` distinto → misma salida).
- **Decisión de puerta:** el gate y `training.train_candidate` siguen usando el
  banco completo por defecto (no se cambió `training.py`); la configuración
  `eval_splits` (calibración/validación para el job y test reservado) es parte
  del banco v2 y se traspasa a T-14/T-17, como prevé el plan §2.4.

### 3.4 Métricas por segmento e incertidumbre determinista

- `segment_metrics` (clave nueva del reporte) agrupa las consultas de banco con
  señal por `language`, `role` (`expected_role`), `seniority`
  (`expected_seniority` o `unspecified`) y `style` (`style` o `unspecified`).
- Cada segmento declara `n` y, por métrica (`recall_at_10`, `precision_at_5`,
  `mrr`, `ndcg_at_10`), `{value, ci_low, ci_high}`: media y **IC bootstrap 95%**
  determinista (`bootstrap_ci`, 1000 réplicas, `random.Random` local sembrado
  con `BOOTSTRAP_SEED` + etiqueta del segmento/métrica, percentiles por rango
  más cercano; nunca el RNG global).
- En el banco v1 `seniority` y `style` aparecen como `unspecified` (no hay
  etiquetas); el banco v2 (T-14) las rellenará.
- Filtro por segmento (`segments={campo: valor}` / `--segment campo=valor`):
  admite `language`, `role`, `seniority`, `style`, `country` y `kind`; cuando
  hay filtro de segmento el holdout se excluye (no tiene atributos de caso) y
  las métricas del reporte se calculan solo sobre el banco filtrado. Una
  selección sin consultas de señal se rechaza con error explícito.

### 3.5 Diagnóstico por consulta

- `diagnostics=True` (CLI `--diagnostics`) añade al reporte el bloque
  `diagnostics`: `queries_total`, `bank_queries`, `holdout_queries`,
  `failed_queries`, `failure_counts` y `queries[]`.
- Cada consulta: `query_id`, `source` (`bank`/`holdout`), `split`, `segment`,
  `skills`, `query_skill_coverage` (`covered`/`total`/`rate` sobre las skills
  indexables del artefacto), `relevant_total`, `relevant_by_role`
  (`grade1`/`grade2`), `relevant_by_country` (`same_country`/`other_countries`),
  `first_relevant_rank`, `abstained`/`abstention_reason`, `metrics` y
  `failure_reason` (`null` si la primera relevante es el rango 1;
  `abstained:<motivo>`, `no_relevant_offers`, `relevant_not_ranked` o
  `first_relevant_rank:<r>` en otro caso).
- El mismo bloque se expone en la salida de la CLI (resumen de fallos,
  segmentos con IC y una línea por consulta fallida) y en el JSON de
  `--report`. Sin `--diagnostics` el reporte no incluye `diagnostics` (se
  mantiene pequeño para MLflow/ops).

### 3.6 Compatibilidad versionada

- El reporte conserva las 8 claves v1 (`schema_version`, `model_version`,
  `data_date`, `bank_version`, `thresholds_version`, `metrics`, `passed`,
  `failures`) y las métricas `EVAL_REQUIRED_METRICS` +
  `abstention_accuracy`/`determinism_ok`; `build_report` sin bloques nuevos
  sigue produciendo el informe v1 de 8 claves y `schema.validate_eval_report`
  lo acepta.
- Claves nuevas **opcionales** y validadas: `evaluation_version="eval_v2"`,
  `holdout_metrics`, `segment_metrics`, `diagnostics`.
- En `eval_v2` las métricas etiquetadas del reporte (`metrics`) se calculan
  **solo sobre las consultas de banco con señal** (el holdout deja de
  mezclarse) y `skill_coverage` sobre las skills de esas consultas; `abstention_accuracy`
  y `unknown_skill_rate` sobre los casos de banco seleccionados.
- `thresholds_v1.json` (umbrales y baseline T-05) y el artefacto de fixture
  (`artifact_fixture.json`, con su `gate_metrics` T-05) **no se tocan**; los
  tests v1 que fijaban las métricas calculadas por el evaluador se actualizan a
  los valores deterministas de `eval_v2` (documentados en
  `EVAL_V2_METRICS`/`EVAL_V2_HOLDOUT_METRICS`).
- Cambio de semántica documentado: `determinism_ok` sigue comparando dos
  ejecuciones canónicas idénticas del evaluador (rankings, métricas,
  segmentos y diagnóstico).

### 3.7 Banco: campos opcionales nuevos

- El validador del manifest admite (opcionales, sin romper bancos v1):
  `split` (`calibration`/`validation`/`test`), `style` (texto de una línea,
  ≤40), `expected_seniority` (texto o `null`), `years_experience` (número
  0–80 o `null`) y `preferences` (objeto cerrado con `country`, `work_mode`,
  `seniority`, `min_salary_eur`).
- `years_experience` y `preferences` viajan en la `CvQuery` hacia el camino
  real: las preferencias aplican filtros duros (`retrieval.eligible_offers`,
  la relevancia se calcula sobre el corpus elegible) y componentes de rerank
  (seniority/location/salary); los años alimentan la banda de seniority.
- `language="bilingual"` y las categorías de rol reales del corpus se
  traspasan a T-14 (ampliación del validador/esquema y banco v2).

## 4. Auditoría del corpus real (run dev acotado)

### 4.1 Procedimiento, ventana y coste

1. `databricks warehouses list --profile vs_code -o json` (antes):
   `Serverless Starter Warehouse`, `state=STOPPED`, `num_clusters=0`.
2. `databricks bundle validate -t dev --profile vs_code`: `Validation OK!`.
3. `databricks bundle deploy -t dev --profile vs_code`: `Updated jobs.elt`
   (47 ficheros; `Resources: 0 created, 1 changed, 0 deleted, 4 unchanged`).
4. `databricks bundle summary -t dev --profile vs_code -o json`: job `elt` dev
   `320947022571947` (`[dev …] Git Based ELT Dev`).
5. `timeout_seconds` temporal de `Build_CV_Recommender` a `900` en dev (el
   arranque del clúster de job consume ~380–415 s en runs parciales) con
   `bundle validate`/`bundle deploy`; restaurado a `300` y redeploy verificado
   (`jobs get 320947022571947` → `timeout_seconds: 300`).
6. `databricks jobs run-now --profile vs_code -o json --json @run.json` con
   `{"job_id": 320947022571947, "only": ["Build_CV_Recommender"]}` (2 runs; ver
   §4.2).
7. `databricks jobs get-run <run_id> -o json` y
   `databricks jobs get-run-output <task_run_id> -o json` para estado, duración
   y resumen de salida del notebook (sin SQL).
8. `databricks warehouses list --profile vs_code -o json` (después):
   `state=STOPPED`, `num_clusters=0`; **0 ventanas SQL** en toda la tarea.
9. Lectura de verificación sin SQL: `databricks experiments search-runs`
   (experimento `talent-market-lens/cv-recommender`), `databricks
   registered-models get` y `databricks jobs get`.

| Run | Job run | Tarea | Estado | Duración (job) | Setup / ejecución tarea | Notebook | Coste estimado |
|---|---|---|---|---:|---:|---:|---:|
| 1 (diagnóstico) | `657660271139074` | `435455704300678` | `SUCCESS` del job; notebook `degraded` | 511,099 s | 382 s / 128 s | 81,850 s | ~0,106 € |
| 2 (real) | `455698797338541` | `366440449881296` | `SUCCESS`; gate `rejected` | 575,371 s | 413 s / 161 s | 112,992 s | ~0,120 € |
| **Total T-13** | | | | **1 086,470 s** | | | **~0,226 €** |

Techo parcial T-13 **0,30 € no superado** (margen ~0,074 €); acumulado del bloque
C2 ~0,226 € ≤ 0,85 €; factura real `[NO VERIFICADO]`; anotado en
`docs/costs.md`. Sin prod, sin Vector Search ni Model Serving; deploy,
validación, `bundle summary` y lecturas de metadatos: 0 €.

**Incidencia del run 1 (bug de código, corregido):** el notebook degradó en el
registro MLflow (`reason="resultado de entrenamiento inválido"`,
`tracking=null`, `model_version=null`) porque el bloque de auditoría quedó
anidado dentro de `_trainer` y su variable local `result` sombreaba la del
`TrainingResult` (`_trainer` devolvía el resumen de auditoría en vez del
resultado de entrenamiento). Corregido en el mismo T-13: funciones de auditoría
fuera de `_trainer` (tras su `return result`), variable `audit_summary` y test
de estructura del notebook (AST: cuerpo de `_trainer` = 2 asignaciones +
`return`; helpers al nivel de `_run_build`; sin `spark.sql(`/`%sql`/
`description_clean`/`today=None`). El run 1 dejó fila `degraded` en
`ops.recommender_runs` y su auditoría se generó correctamente. El run 2 (mismo
día) es el run real de T-13.

### 4.2 Mecanismo de salida y descarga del informe y del fixture

- **Copia durable privada** (misma cuenta de almacenamiento del export, sin SAS
  ni credenciales en el repo): el notebook escribe con el almacén ya existente
  (`DbutilsPublicationStorage` sobre `dbutils.fs`) en
  `gold/cv_recommender_audit/<data_date>/audit.json`,
  `manifest.json` y `profiles.jsonl` (rutas registradas en `summary.audit.paths`).
- **Copia en la salida del notebook** (para descargar sin credenciales ni SQL):
  los tres artefactos saneados viajan en `summary.audit.files` del valor de
  `dbutils.notebook.exit` y se recuperan con
  `databricks jobs get-run-output <task_run_id> -o json` (en el run 2:
  171 550 caracteres, `truncated` ausente). El `print` final del notebook omite
  `audit.files` para no volcar el fixture a stdout.
- **Ruta DBFS:** se intentó también `dbfs:/tmp/cv_recommender_audit/<data_date>/`,
  pero el workspace tiene **el root DBFS público deshabilitado**
  (`databricks fs ls dbfs:/tmp/...` → `Public DBFS root is disabled`), así que
  solo se escribió la copia de ADLS (`summary.audit.paths` lista únicamente las
  3 rutas relativas de ADLS). Queda documentado para T-14/T-18.
- El fixture final versionado en el repo
  (`databricks_notebooks/cv_recommender/fixtures/real_corpus/`) se copió byte a
  byte desde `audit.files` (`profiles.jsonl` 131 991 bytes, SHA-256
  `0a4149dc7b16b11e019c429f2d1885318c7504910d4ceec48b5b040df1d47aa2`, idéntico
  en los runs 1 y 2 → generación determinista).

### 4.3 Agregados saneados sobre el `fact_offers` completo (snapshot `data_date 2026-12-16`)

Catálogo `job_offers_dev`; **38 863 ofertas** (todas con `posted_date` y todas
con `posted_date <= data_date`); **63 664 pares oferta-skill** en
`fact_offer_skills`. Solo columnas estructuradas; nunca `description_clean`,
título, empresa, URL ni texto libre.

**Distribución real de `role_category`**

| Rol | Ofertas | % |
|---|---:|---:|
| Other | 17 427 | 44,84 |
| Data Analyst & BI | 7 096 | 18,26 |
| Machine Learning & AI | 5 327 | 13,71 |
| Data Engineer | 4 137 | 10,65 |
| Data (Other) | 2 812 | 7,24 |
| Data Scientist | 1 711 | 4,40 |
| Analytics Engineer | 353 | 0,91 |

**País** (`location_country` normalizado como en el adaptador): Spain 10 976
(28,24 %), Ireland 7 810 (20,10 %), Netherlands 7 541 (19,40 %), Switzerland
6 106 (15,71 %), United States 5 717 (14,71 %), `(Not specified)` 507 (1,30 %),
Europe 204 (0,52 %), Austria 1, Germany 1 (9 valores distintos).

**Seniority** (`experience_level`): Unknown 23 475 (60,40 %), Mid-Senior 6 139
(15,80 %), Senior 5 294 (13,62 %), Junior 1 726 (4,44 %), Intern 1 149 (2,96 %),
Executive 1 080 (2,78 %).

**Modalidad** (`WorkModeBucket`): `(Not specified)` 21 911 (56,38 %), Hybrid
6 887 (17,72 %), Remote 6 631 (17,06 %), On-site 3 434 (8,84 %).

**Cobertura de skills y tasa de skills desconocidas**

| Señal | Valor |
|---|---:|
| Pares oferta-skill totales | 63 664 |
| Pares con skill de la taxonomía `v1` (95 skills) | 38 071 |
| Tasa de skills desconocidas (`1 − catalogados/total`) | **0,402001 (40,20 %)** |
| Ofertas con ≥1 skill catalogada | 11 078 (**28,51 %**) |
| Ofertas con ≥1 skill no catalogada | 17 465 |
| Skills de la taxonomía observadas en el corpus | 47 de 95 |

**Cobertura salarial (salario EUR usable: `mid ∈ (0, 10⁶]`, `0 ≤ min ≤ max`)**

| Señal | Valor |
|---|---:|
| Ofertas con salario usable | 11 432 |
| Cobertura | **0,294162 (29,42 %)** |
| Mediana del punto medio (EUR) | 70 231,00 |
| Mínimo / máximo del punto medio (EUR) | 1,50 / 832 000,00 |

Cobertura por rol: Data Analyst & BI 2 771/7 096 (39,05 %), Data (Other) 913/2 812
(32,47 %), Other 5 108/17 427 (29,31 %), Data Scientist 450/1 711 (26,30 %),
Data Engineer 944/4 137 (22,82 %), Machine Learning & AI 1 176/5 327 (22,08 %),
Analytics Engineer 70/353 (19,83 %). El mínimo de 1,50 €/año indica que el
adaptador acepta salarios implausibles (traspaso a T-14: suelo de plausibilidad).

**Descartes de la muestra de entrenamiento (2 000 → 1 000)**

| Señal | Valor |
|---|---:|
| Ofertas leídas (candidatas) | 2 000 |
| Filas examinadas hasta completar la muestra | 1 024 |
| Indexadas | 1 000 |
| Descartadas por el escáner del contrato (`job_id` de 9 dígitos / patrón teléfono) | **23** |
| Tasa sobre examinadas | 0,022461 (2,25 %) |
| Tasa sobre leídas | 0,011500 (1,15 %) |

### 4.4 Runs previos y diagnóstico (de `ops.recommender_runs` y MLflow)

`prior_runs` (MLflow, experimento `talent-market-lens/cv-recommender`,
`FINISHED`, métricas agregadas) — el modelo no registra diagnóstico por consulta
en MLflow/ops, así que el diagnóstico por consulta de los runs #1/#2 **no está
disponible** (`[NO VERIFICADO]`) y se usa lo registrado en la evidencia
(`t07-publish.md`, `t08-monitor.md`); el diagnóstico por consulta se expone
desde T-13 con `cli.py eval --diagnostics`:

| Run MLflow | `model_version` | Evaluación | recall@10 | precision@5 | MRR | nDCG@10 | cobertura | desconocidas | abstención | determinismo |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---|
| `7b87376a49f34da6a642a08c60b2dae5` (T-07 #1) | `v20261216-e9e0a589` | `eval_v1` (mezcla banco+holdout con fuga) | 0,771111 | 0,178286 | 0,625163 | 0,636480 | 0,895425 | 0,036364 | 1,0 | sí |
| `b742090aef4b4976ad2f5ab604291e76` (T-08 #2) | `v20261216-d25f82ea` | `eval_v1` | 0,771111 | 0,178286 | 0,625163 | 0,636480 | 0,895425 | 0,036364 | 1,0 | sí |
| `03f91a18de534564bbaa92f54b5c9e05` (T-13, run real) | `v20261216-c0df61e1` | `eval_v2` (camino real, banco solo, sin fuga) | 0,050024 | 0,360000 | 0,546455 | 0,202904 | 0,558621 | 0,036364 | 1,0 | sí |

Filas de `ops.recommender_runs` leídas por la auditoría: la de T-08
(`run_id` de job `490782787207524`, `v20261216-d25f82ea`, `rejected`,
`offers_indexed=1000`, `offers_skipped=23`, `duration_seconds=118,188`,
`estimated_cost_eur=0,024623`) y la del run 1 de T-13 (`run_id` de job
`657660271139074`, `v20261216-c0df61e1`, `degraded`, `duration_seconds=81,850`,
`estimated_cost_eur=0,017052`). Nota de saneado: el `audit.json` del run se
generó antes del arreglo `_safe_identifier` y las filas `ops_runs` salieron con
`run_id` vacío (el saneado de etiquetas redactaba cadenas de 9+ dígitos); el
arreglo está en `corpus_audit.py` con test (`_safe_identifier` conserva
identificadores operativos numéricos) y no se relanzó por coste; los `run_id`
reales se leen de la API de jobs (`jobs list-runs`).

**Diagnóstico del rechazo del gate (T-13, `eval_v2`, 1 000 ofertas reales +
banco v1):** fallan 4/8 métricas (`mrr=0,546455 < 0,85`, `ndcg_at_10=0,202904 <
0,8`, `recall_at_10=0,050024 < 0,85`, `skill_coverage=0,558621 < 0,8`); pasan
`precision_at_5=0,36`, `unknown_skill_rate=0,036364`, `abstention_accuracy=1,0`
y `determinism_ok`; el gate se rechaza sin publicar y sin tocar umbrales.
Causas estructurales que la auditoría y `eval_v2` dejan medibles:

1. **Definición de «relevante» dependiente del tamaño del corpus:** con 1 000
   ofertas indexadas, «todas las ofertas del rol esperado» son decenas de
   ofertas (la distribución real de roles del corpus da ~10–18 % por rol
   técnico), de modo que `recall@10 ≈ aciertos/|relevantes|` tiene un techo
   estructural de ~10/|relevantes| (~0,07 para ~140 relevantes) y `nDCG@10` se
   calcula contra una ideal con decenas de ítems. T-14/T-15 deben definir una
   relevancia juzgada acotada (por skills esperadas/rol/país y grados) en el
   banco v2.
2. **Cobertura de skills de la taxonomía v1 en el corpus real:** solo el 28,5 %
   de las ofertas tiene ≥1 skill catalogada, el 40,2 % de los pares son skills
   fuera de la taxonomía y solo se observan 47/95 skills; el banco v1 usa
   skills que no están en el índice real (cobertura del banco 0,558621, frente a
   0,895425 cuando se mezclaba con el holdout). Justifica taxonomía/alias v2 y
   banco v2 alineados al corpus (T-14).
3. **Escaneo del contrato:** 23/1 024 (2,25 %) ofertas descartadas por el falso
   positivo de `job_id` de 9 dígitos (`phone_digits`), pérdida de corpus que T-14
   corrige con exención acotada al campo estructurado `job_id`.
4. **Señales de calidad del corpus:** 44,8 % de ofertas en rol `Other`, 60,4 %
   de seniority `Unknown`, 56,4 % de modalidad sin especificar, 29,4 % de
   cobertura salarial (con mínimos implausibles), 2/3 de las ofertas sin skills
   catalogadas: el corpus real es más ruidoso que el banco v1 y el banco v2 debe
   derivarse de esta distribución (T-14).

## 5. Fixture `fixtures/real_corpus/` (pseudonimizado)

- **Ficheros:** `databricks_notebooks/cv_recommender/fixtures/real_corpus/manifest.json`
  (4 048 bytes) y `profiles.jsonl` (131 991 bytes, 600 perfiles, una línea JSON
  canónica por perfil, LF, `-text` en `.gitattributes` para conservar el hash en
  checkouts Windows). `profiles.jsonl` casa con la regla global `*.jsonl` de
  `.gitignore`, así que se añadió la excepción explícita
  `!databricks_notebooks/cv_recommender/fixtures/real_corpus/profiles.jsonl`
  justo después de `*.jsonl`; `git check-ignore -q -- <ruta>` devuelve 1 (no
  ignorado), `git ls-files --others --exclude-standard` lo lista y
  `git add --dry-run databricks_notebooks/cv_recommender/fixtures/real_corpus`
  añade `manifest.json` y `profiles.jsonl`. El test
  `test_real_corpus_fixture_is_not_git_ignored` guarda la excepción y el estado
  no ignorado (sin red; solo git local si está disponible).
- **Manifiesto:** `corpus_version="real_corpus_v1"`, `generated_at`
  `2027-01-01T12:45:05Z`, `data_date` `2026-12-16`, procedencia (snapshot gold
  estructurado del entorno), privacidad/licencia (pseudonimizado, fixture
  interno derivado de metadatos públicos de ofertas), `fields` (allowlist
  exacta), `profiles=600`, `profiles_bytes=131 991`, `profiles_sha256`
  `0a4149dc7b16b11e019c429f2d1885318c7504910d4ceec48b5b040df1d47aa2`,
  `max_profiles=600`, `max_bytes=500 000`, `trimmed_by_size=0`,
  `strata_fields=[role_category, country, seniority]`, `strata=204`,
  `candidates=11 078`, `skipped_no_catalogued_skills=27 785`,
  `skipped_duplicate_ids=0`, cobertura salarial del fixture 211/600 (35,17 %) y
  distribuciones del fixture (rol, país, seniority, modalidad).
- **Campos permitidos (únicos):** `job_id` sintético (`real-0001`…`real-0600`),
  `role_category`, `skills` (canónicas de la taxonomía, en orden de taxonomía,
  máx. 12, ≥1), `seniority`, `country`, `work_mode`, `salary_min_eur`,
  `salary_max_eur`. **Sin** título, empresa, URL, descripción, idioma,
  `years_experience` ni fecha (no existen como campos estructurados de la oferta;
  idioma/años se traspasan al banco v2). El `job_id` original **nunca** sale del
  muestreador (no se guarda el mapeo).
- **Muestreo determinista y estratificado** (`corpus_audit.sample_real_profiles`):
  candidatos con ≥1 skill catalogada ordenados por digest SHA-256 estable de
  `job_id` (nunca por recencia), agrupados por estrato
  `(role_category, country, seniority)` (204 estratos) y seleccionados
  round-robin entre estratos hasta 600; reordenación final por el mismo digest y
  asignación de ids `real-0001`…; recorte determinista por tamaño si se supera
  `max_bytes`. Cobertura del fixture: los 7 roles, 7 países, 6 seniority, 4
  modalidades, 40 skills distintas, 211 perfiles con salario.
- **Saneado:** `features.scan_forbidden_content` sin hallazgos sobre el
  manifiesto y **los 600 perfiles completos** (el test escanea todos, no una
  muestra); etiquetas con 9+ dígitos, `@`, URLs o rutas se sustituyen
  (`safe_label`), mientras los identificadores operativos (`run_id` de MLflow y
  de `ops.recommender_runs`) comparten el mismo `_safe_identifier` (conserva
  cadenas numéricas largas y descarta cualquier otro carácter); test de
  integridad (allowlist, ids sintéticos ordenados, hash, tamaño, distribuciones
  coherentes y sin texto libre).
- **Uso previsto:** calibración offline de retrieval/ranking/evaluación en T-14
  y T-15 sin red ni clúster; ningún test necesita red.

## 6. Tests y comandos ejecutados

| Comando | Resultado |
|---|---|
| `python -m pytest databricks_notebooks/tests/test_cv_recommender_eval.py -q -k "real or diagnostics or split or leakage or bank"` | **26 passed, 20 deselected** (rc=0; 18 tests nuevos T-13 + 8 v1 con «bank»/«real» en el nombre) |
| `python -m pytest databricks_notebooks/tests/test_cv_recommender_eval.py -q` | **46 passed** (rc=0; 28 previos actualizados a `eval_v2` + 18 nuevos) |
| `python -m pytest databricks_notebooks/tests/test_cv_recommender_contract.py -q` | **42 passed** (rc=0; 41 previos + `test_convergence_requires_rf17_and_detects_missing_rf17`) |
| Regresión de los 11 `test_cv_recommender_*.py` (uno por comando) | **340 passed** (cli 26, contract 42, extraction 27, features 25, llm 18, mlflow 17, monitor 38, publish 47, retrieval 36, site 18, eval 46); referencia previa 321 (19 nuevos: 18 de eval + 1 de contract) |
| `python databricks_notebooks/cv_recommender/cli.py validate --config-dir databricks_notebooks/cv_recommender` | rc=0; `Contrato válido: schema_version=1, artifact_max_bytes=2097152, meta_max_bytes=65536, ops=ops.recommender_runs; 1 fixture(s) o artefacto(s) validado(s).` |
| `python databricks_notebooks/cv_recommender/cli.py convergence --check specs/017-CV-Recommender/convergence.md` | rc=0; `Matriz de convergencia válida: 17 RF (En curso=8, Pendiente=1, Verde=8).` |
| `python databricks_notebooks/cv_recommender/cli.py eval --bank databricks_notebooks/cv_recommender/fixtures/synthetic_cvs --artifact databricks_notebooks/cv_recommender/fixtures/synthetic_cvs/artifact_fixture.json --split validation --diagnostics` | rc=0; `evaluation_version=eval_v2`, 14 consultas (5 banco + 9 holdout), métricas del split, holdout sin fuga y diagnóstico con fallos por consulta (ver §7) |
| `databricks warehouses list --profile vs_code -o json` (antes y después de los 2 runs) | `Serverless Starter Warehouse`, `state=STOPPED`, `num_clusters=0` |
| `databricks bundle validate -t dev --profile vs_code` | `Validation OK!` (rc=0) |
| `databricks bundle deploy -t dev --profile vs_code` | `Updated jobs.elt`; `timeout_seconds=300` restaurado y verificado con `jobs get` |
| `databricks jobs run-now … only ["Build_CV_Recommender"]` (2 runs) | `SUCCESS`; run 2 con `status=rejected`, `gate_status=rejected` |
| `databricks experiments search-runs` / `registered-models get` / `jobs get-run` / `jobs get-run-output` | run MLflow `03f91a18de534564bbaa92f54b5c9e05` `FINISHED` con métricas `eval_v2`, modelo UC `job_offers_dev.ops.talent_market_lens_cv_recommender` actualizado, resumen del notebook recuperado (171 550 caracteres) |
| `git diff --check` / `git status --short` | rc=0; solo los ficheros esperados de T-13 |

Cobertura de los 18 tests nuevos de T-13 (todos offline, sin red ni `numpy`
obligatorio): fuga del holdout (`test_eval_leakage_holdout_origin_is_never_indexed`,
demuestra que con el origen indexado rankea 1.º y que excluido nunca aparece);
splits deterministas y estratificados
(`test_eval_split_assignment_is_deterministic_and_stratified`), filtro de splits
y reporte (`test_eval_split_filter_changes_query_set_and_report`), filtro de
segmento (`test_eval_segment_filter_narrows_bank_cases_and_drops_holdout`), métricas
por segmento con `n` e IC bootstrap determinista
(`test_eval_diagnostics_segment_metrics_n_and_deterministic_bootstrap`), diagnóstico
por consulta y bloque del reporte
(`test_eval_diagnostics_block_per_query_and_report`), camino real
retrieval+ranking y preferencias/años
(`test_eval_uses_real_retrieval_ranking_path`,
`test_eval_case_years_and_preferences_reach_the_real_path`), campos opcionales
del banco (`test_eval_bank_manifest_optional_t13_fields`), holdout acotado
(`test_eval_holdout_generator_is_bounded_for_large_corpora`), compatibilidad v1
y bloques opcionales (`test_eval_real_report_v1_compatibility_and_optional_blocks`),
CLI `--split`/`--segment`/`--diagnostics` y errores
(`test_cli_eval_split_and_diagnostics_options`,
`test_cli_eval_split_thresholds_and_errors`), auditor del corpus real
(`test_real_corpus_audit_builder_is_sanitized_and_deterministic`, que cubre
también el saneado de `run_id` de MLflow y de ops), fixture versionado
(`test_real_corpus_fixture_is_pseudonymized_and_scans_clean`, con escaneo de
privacidad de los 600 perfiles), fixture no ignorado por git
(`test_real_corpus_fixture_is_not_git_ignored`), estructura AST del notebook
(`test_real_notebook_trainer_isolation_and_audit_helpers_structure`: cuerpo de
`_trainer` = 2 asignaciones + `return`, helpers de auditoría al nivel de
`_run_build`, `_run_corpus_audit` sin variables llamadas `result`, `summary`
como único destino de la auditoría y `audit.files` solo en el exit) y
derivación de los indicadores de fuga
(`test_eval_leakage_flags_are_derived_from_holdout_records`).

## 7. Salida literal de la evaluación de ejemplo (`--split validation --diagnostics`)

```
Evaluación válida: model_version=v20261216-1a2b3c4d, data_date=2026-12-16, bank_version=synthetic_cvs_v1, thresholds_version=thresholds_v1, evaluation_version=eval_v2; 14 consultas de recuperación (5 de banco + 9 holdout), 6 casos de abstención; umbrales cumplidos.
Métricas: abstention_accuracy=1.0, determinism_ok=True, mrr=1.0, ndcg_at_10=0.800571, precision_at_5=0.52, recall_at_10=0.9, skill_coverage=0.88, unknown_skill_rate=0.0
Selección: splits=validation
Holdout sin fuga (leave-one-out): consultas=8/15, descartadas_sin_relevantes=1, abstenciones=0, recall_at_10=0.790705, precision_at_5=0.525, mrr=0.760417, ndcg_at_10=0.68295, hidden_skill_recovery_at_5=0.875
Diagnóstico: consultas=14, banco=5, holdout=9, fallidas=4; motivos=first_relevant_rank:2=1, first_relevant_rank:3=1, first_relevant_rank:4=1, no_relevant_offers=1
Segmento language: en(n=4): mrr=1.000000 [1.000000,1.000000], ndcg_at_10=0.762854 [0.456559,1.000000], precision_at_5=0.500000 [0.300000,0.600000], recall_at_10=0.875000 [0.625000,1.000000]; es(n=1): mrr=1.000000 [1.000000,1.000000], ndcg_at_10=0.951443 [0.951443,0.951443], precision_at_5=0.600000 [0.600000,0.600000], recall_at_10=1.000000 [1.000000,1.000000]
Segmento role: Data (Other)(n=1): mrr=1.000000 [1.000000,1.000000], ndcg_at_10=0.275412 [0.275412,0.275412], precision_at_5=0.200000 [0.200000,0.200000], recall_at_10=0.500000 [0.500000,0.500000]; Data Analyst & BI(n=2): mrr=1.000000 [1.000000,1.000000], ndcg_at_10=0.863723 [0.776003,0.951443], precision_at_5=0.600000 [0.600000,0.600000], recall_at_10=1.000000 [1.000000,1.000000]; Data Engineer(n=2): mrr=1.000000 [1.000000,1.000000], ndcg_at_10=1.000000 [1.000000,1.000000], precision_at_5=0.600000 [0.600000,0.600000], recall_at_10=1.000000 [1.000000,1.000000]
Segmento seniority: unspecified(n=5): mrr=1.000000 [1.000000,1.000000], ndcg_at_10=0.800571 [0.520447,0.990289], precision_at_5=0.520000 [0.360000,0.600000], recall_at_10=0.900000 [0.700000,1.000000]
Segmento style: unspecified(n=5): mrr=1.000000 [1.000000,1.000000], ndcg_at_10=0.800571 [0.520447,0.990289], precision_at_5=0.520000 [0.360000,0.600000], recall_at_10=0.900000 [0.700000,1.000000]
  fallo holdout:synth-offer-11: first_relevant_rank:3 (split=validation, primera_relevante=3, relevantes=1, cobertura=1.0)
  fallo holdout:synth-offer-13: first_relevant_rank:2 (split=validation, primera_relevante=2, relevantes=3, cobertura=1.0)
  fallo holdout:synth-offer-14: first_relevant_rank:4 (split=validation, primera_relevante=4, relevantes=2, cobertura=1.0)
  fallo holdout:synth-offer-15: no_relevant_offers (split=validation, primera_relevante=None, relevantes=0, cobertura=1.0)
```

Valores deterministas de referencia del fixture v1 (`eval_v2`, todas las
consultas): `metrics` = `recall_at_10=0,966667`, `precision_at_5=0,413333`,
`mrr=1,0`, `ndcg_at_10=0,896947`, `skill_coverage=0,827586` (120/145),
`unknown_skill_rate=0,036364` (6/165), `abstention_accuracy=1,0`,
`determinism_ok=true`; `holdout_metrics` = `queries=14/15` (1 descartada sin
relevantes), `recall_at_10=0,801832`, `precision_at_5=0,514286`,
`mrr=0,716667`, `ndcg_at_10=0,660778`,
`hidden_skill_recovery_at_5=0,857143`, `leakage_free=true`,
`origin_excluded=true`, `ranking_depth=50`. Por split: calibración `7 casos`
(5 señal + 2 negativos; `skill_coverage=0,680851` → por debajo del umbral 0,80,
señal honesta de que los splits no se ajustan), validación `6` (5 + 1) y test
`6` (5 + 1). El manifiesto v1, `thresholds_v1.json` y el artefacto de fixture
no se modificaron.

## 8. Matriz, traspasos, verificación y `[NO VERIFICADO]`

- **Verificación independiente:** 1.ª ronda (`verifier-T-13.md`, contexto
  fresco): **NO PASA** con 1 `BLOQUEANTE` (`profiles.jsonl` ignorado por
  `.gitignore:36`), 1 `MAYOR` (faltaba el test de estructura del notebook que la
  evidencia daba por añadido), 3 `MENOR` (`_sanitize_run` con `safe_label` en el
  `run_id` de MLflow; `leakage_free`/`origin_excluded` como constantes; escaneo
  de privacidad del fixture sobre 25 de 600 perfiles) y 2 `INFO` (redacción de
  las 2 ejecuciones parciales; «PASA» prematuro en `evidence.md`). Correcciones
  aplicadas el 2027-01-01: excepción explícita en `.gitignore` + test
  `test_real_corpus_fixture_is_not_git_ignored`; test real
  `test_real_notebook_trainer_isolation_and_audit_helpers_structure` (AST del
  notebook); `_sanitize_run` con `_safe_identifier` + casos de `run_id` en el
  test del auditor; `leakage_free`/`origin_excluded` derivados de los registros
  + test de regresión simulado; escaneo de los 600 perfiles; redacción de las 2
  ejecuciones parciales y estado pendiente de re-verificación en
  `evidence.md`/`convergence.md`. **Pendiente de re-verificación independiente**
  (sin commit hasta entonces).
- **Convergencia:** `convergence.py` (`DEFAULT_REQUIRED_RFS = RF-1..RF-17`),
  `contract_v1.json` (`required_rfs` con `RF-17`), fixtures de convergencia y
  tests actualizados; `cli.py convergence --check specs/017-CV-Recommender/convergence.md`
  → rc=0 con **17 RF**. En `convergence.md`: RF-7 actualizado (nota T-13,
  sigue `Verde`), RF-17 pasa de `Pendiente` a `En curso` con `[NO VERIFICADO]`
  acotado (banco v2, configs v2/calibración, paridad JS y gate `promoted` → T-14–T-17).
- **Traspasos a T-14:** corregir el falso positivo de `job_id` de 9 dígitos
  (23/1 024 descartes, 2,25 %); política de corpus (`max_offers`, ventana,
  ≤ 2 MiB); taxonomía/alias v2 (solo 47/95 skills observadas, 40,2 % de pares
  fuera de taxonomía, 28,5 % de ofertas con ≥1 skill catalogada); suelo de
  plausibilidad salarial (mínimo observado 1,50 €/año; cobertura 29,4 %); banco
  v2 ≥300 CVs derivado de la distribución real (`fixtures/real_corpus/` como
  referencia; `language="bilingual"`, `style`, `split`, `expected_seniority`,
  `years_experience`, `preferences` ya admitidos por el validador de `eval_v2`),
  con `eval_splits` para que el job/gate use calibración/validación y reserve
  `test`; definir relevancia juzgada acotada (el «rol esperado» sobre 1 000
  ofertas hace estructuralmente inviable `recall@10`/`nDCG@10`).
- **Traspasos a T-15:** calibrar retrieval/ranking/embeddings con configs `v2`
  sobre calibración/validación; diagnóstico por consulta ya disponible
  (`--diagnostics`) y `real_corpus` para calibrar offline.
- **Traspasos a T-16/T-17:** paridad JS con la nueva evaluación no aplica (la
  página no evalúa); recalibrar umbrales `v2` justificados frente a la línea
  base de dev (run `v20261216-c0df61e1`, `eval_v2`), medir `test` una sola vez y
  cerrar con gate `promoted` en dev; descargar `eval_report.json` del run para
  añadir `holdout_metrics` reales a la evidencia.
- **Traspasos a T-18:** documentar en `docs/RUNBOOK.md` la ruta del root DBFS
  deshabilitada y el mecanismo `gold/cv_recommender_audit/<data_date>/` +
  `jobs get-run-output`; `job_id` de 9 dígitos; política de auditoría.
- **`[NO VERIFICADO]`:** factura real DBU/Azure/Account Console (`~0,226 €`
  estimados); métricas de holdout sin fuga del run real (viajan en
  `eval_report.json` del run MLflow `03f91a18de534564bbaa92f54b5c9e05`, no
  descargado por no haber comando de descarga de artefactos en la CLI);
  diagnóstico por consulta de los runs #1/#2 (no persistido); efecto de la
  relevancia juzgada acotada y de las configs `v2` (T-14/T-15/T-17); semántica
  de `language="bilingual"` y categorías de rol reales del corpus (T-14);
  separación train/eval de ofertas (evaluación transductiva sobre el mismo
  snapshot: `[NO VERIFICADO]` hasta T-14/T-17).
