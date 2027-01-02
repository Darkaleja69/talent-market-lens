# T-14 — Corpus, taxonomía, banco sintético v2 y escáner de `job_id` (evidencia)

- **Fecha:** 2027-01-02 (incluye correcciones de la 1.ª ronda de verificación
  `verifier-T-14.md`, veredicto NO PASA: 0 `BLOQUEANTE`, 1 `MAYOR`, 4 `MENOR`
  corregidos en la misma tarea T-14 y mismo worktree).
- **Alcance:** tareas T-14 a–f de `specs/017-CV-Recommender/tasks.md` (spec 017,
  RF-17). Sin tocar `specs/.../spec.md`, `plan.md`, `tasks.md`, `evidence.md`,
  `verifier-T-14.md`, `resources/elt.job.yml`, `docs/recommender/`,
  `.github/workflows/`, `AGENTS.md`, configs v1 ni fixtures v1/real_corpus.
- **Coste:** **0 €** (offline; sin red, sin Spark/SQL, sin Databricks CLI, sin
  SQL warehouse, sin runs de dev/prod; 0 ventanas SQL; factura real no aplica
  `[NO VERIFICADO]`).
- **Restricciones respetadas:** solo biblioteca estándar (pytest en tests);
  sin dependencias nuevas; datos en inglés e identificadores/comentarios en
  inglés, mensajes al usuario en español; sin PII, secretos ni rutas absolutas
  en código, configs, fixtures, evidencia ni logs.

## 1. Decisiones y cambios por bloque

### a) Escáner `job_id` de 9 dígitos (exención acotada, config-driven)

- `config/contract_v1.json` añade
  `"field_value_exemptions": {"job_id": ["phone_digits"]}`.
- `contract.validate_config` la valida de forma estricta: objeto JSON; claves
  = campos de una **allowlist explícita (solo `job_id`)** — cualquier otro
  campo (`phone`, `other_id`, `Job_ID`…) invalida la config —; valores = listas
  no vacías de nombres de patrón existentes en `value_patterns` y solo del
  patrón eximible `phone_digits` (un patrón desconocido o no eximible como
  `email` invalida la config; ausencia de la clave es válida y no exime nada).
- `contract.field_value_exemptions` / `contract.value_pattern_exempt` (usados
  por `contract._scan_document` y `features.scan_forbidden_content`) aplican la
  exención **solo** si se cumplen las tres condiciones: clave del objeto
  exactamente `job_id` (a cualquier profundidad del payload), patrón
  `phone_digits` y valor completo `^\d{9}$`.
- `extract.py` (`_PHONE_DIGITS_RE`, `redact_pii`) **no** se exenta: un teléfono
  real de 9 dígitos en un CV sigue redactado como `[PHONE]`.
- Tests en `test_cv_recommender_features.py`
  (`test_profile_scanner_exempts_only_nine_digit_job_id`), `test_cv_recommender_contract.py`
  (`test_field_value_exemptions_allow_only_numeric_job_id_and_stay_bounded`,
  con `offer_index` de artefacto con `job_id` numérico de 9 dígitos aceptado y
  configs con campos `phone`/`other_id`/`Job_ID` rechazadas) y
  `test_cv_recommender_extraction.py`
  (`test_extraction_still_redacts_real_phones_and_ignores_job_id_exemption`):
  un `job_id` de exactamente 9 dígitos queda limpio; `phone`/`note` con ese
  mismo valor se rechazan; `job_id` con forma de email, teléfono internacional,
  teléfono agrupado, URL o 9 dígitos seguidos de otro carácter se rechaza; otro
  campo con 9 dígitos se rechaza (casos sintéticos en los tests).

### b) Política de corpus versionada

- Nuevo `databricks_notebooks/cv_recommender/config/corpus_policy_v1.json`:

  | Clave | Valor | Razón |
  |---|---|---|
  | `corpus_policy_version` | `corpus_policy_v1` | versión explícita |
  | `window_days` | `180` | ventana de recencia de 6 meses, alineada con `freshness_half_life_days: 180` de `rerank_v1.json`; `posted_date ∈ [data_date − 180 d, data_date]` |
  | `max_offers` | `1000` | tamaño de muestra por defecto (mismo default que el widget `max_offers`) |
  | `stratify_by` | `role_category, country, seniority` | estratos reales de la auditoría T-13 |
  | `candidate_multiplier` | `4` | el notebook lee hasta `max_offers × 4` candidatos antes de estratificar |
  | `salary_plausibility` | `min_annual_eur=10000`, `max_annual_eur=1000000` | suelo de plausibilidad: el mínimo global de la auditoría T-13 fue 1,50 €/año de punto medio (en el fixture real_corpus equivale a los extremos 1.0–2.0; además hay 8400 y 9900) y cualquier salario anual real de jornada completa lo supera; techo = `schema.MAX_SALARY_EUR` |
  | `artifact_max_bytes` | `2097152` | techo del contrato (2 MiB), validado como ≤ 2 097 152 |

- Nuevo módulo puro stdlib `databricks_notebooks/cv_recommender/corpus_policy.py`:
  `load_corpus_policy(config_dir=None)`, `validate_corpus_policy(payload)`
  (allowlist exacta, tipos y rangos; JSON estricto sin claves duplicadas),
  `apply_salary_plausibility(min_eur, max_eur, policy)` (fuera de rango o
  incompleto ⇒ `(None, None)`; la oferta **no** se descarta) y
  `select_offers(records, policy, data_date, max_offers=None)`:
  filtro de recencia por `posted_date`, exclusión de fechas inválidas/ausentes y
  `job_id` duplicados, orden por digest SHA-256 estable de `job_id`, round-robin
  entre estratos ordenados hasta `max_offers`, salida ordenada por el mismo
  digest; determinista, independiente del orden de entrada e idempotente; sin
  reloj ni aleatoriedad.
- `cv_recommender_build.ipynb`: `records` se construye con
  `corpus_policy.apply_salary_plausibility` (en lugar de `_valid_salary`, que se
  conserva solo para la auditoría T-13), lee
  `limit(max_offers * candidate_multiplier)` candidatos y aplica
  `corpus_policy.select_offers(candidates, policy, data_date, max_offers=max_offers)`;
  el widget `max_offers` mantiene default 1000 y el contrato de salida del
  notebook queda intacto. La conexión del notebook (bank_dir v2, widget y
  rechazo de `test`, `corpus_policy.*`, `candidate_multiplier` y propagación de
  `eval_splits`) queda fijada por el test AST
  `test_real_notebook_bank_v2_eval_splits_and_corpus_policy_structure`.
- Aplicado al fixture real pseudonimizado `fixtures/real_corpus/profiles.jsonl`
  (211 perfiles con salario): el suelo convierte exactamente **3** salarios a
  `None` (extremos `1.0–2.0` — punto medio 1,5, equivalente al mínimo global
  T-13 de 1,50 €/año —, `8400–8400` y `9900–9900`) y conserva el resto dentro
  de `[10 000, 1 000 000]` (17 500–462 054,72).
- Tests en `databricks_notebooks/tests/test_cv_recommender_corpus.py`:
  config válida/inválida (allowlist, tipos, rangos, duplicados, JSON roto,
  fichero ausente), suelo salarial, recencia, determinismo/idempotencia,
  estratificación con `max_offers` pequeño, `artifact_max_bytes ≤ 2 MiB`.

### c) Taxonomía/alias v2 (versionada, sin activar por defecto)

- Nuevos ficheros `config/taxonomy_v2.json` y `config/skill_aliases_v2.json`
  (`taxonomy_version: "v2"`); **no se tocan** `taxonomy_v1.json` ni
  `skill_aliases_v1.json`.
- `taxonomy_v2.json`: conserva las **95 skills de v1** con los mismos nombres y
  categorías (primeras 95 en el mismo orden) y añade **45 skills canónicas** de
  mercado de datos en las 9 categorías existentes (total **140**): `Bash`,
  `FastAPI`, `Streamlit`, `Git`, `Azure DevOps`, `AWS Lambda`, `Amazon S3`,
  `Datadog`, `Prometheus`, `Grafana`, `dbt`, `Apache Kafka`, `PySpark`,
  `Azure Data Factory`, `Azure Synapse`, `AWS Glue`, `Amazon Redshift`,
  `PostgreSQL`, `MySQL`, `SQL Server`, `MongoDB`, `NoSQL`, `Elasticsearch`,
  `Redis`, `MLflow`, `Scikit-learn`, `XGBoost`, `LangChain`, `RAG`,
  `Prompt Engineering`, `MLOps`, `Data Modeling`, `Data Warehousing`,
  `Data Quality`, `Data Governance`, `Hugging Face`, `Vector Databases`,
  `Apache Flink`, `Apache Hive`, `Delta Lake`, `Qlik`, `Alteryx`,
  `MicroStrategy`, `SSIS`, `Power Query`. Procedencia declarada en `source`:
  curación offline documentada (la lista real de skills desconocidas más
  frecuentes no está disponible offline; **la reducción real de
  `unknown_skill_rate` es `[NO VERIFICADO]` hasta T-17**).
- `skill_aliases_v2.json`: alias ES/EN deterministas para las 140 canónicas
  (incluye el nombre canónico normalizado en cada lista; **541 alias
  explícitos**, `Go`/`R` siguen sensibles a mayúsculas); añade
  sinónimos/abreviaturas/variantes ES/EN, abreviaturas de uso común (`ml` →
  Machine Learning, `dl` → Deep Learning, `bi`/`business intelligence` →
  Power BI, `k8s` → Kubernetes, `powerbi` → Power BI, `js` → JavaScript, `ts`
  → TypeScript, `sklearn` → Scikit-learn, `postgres` → PostgreSQL, `nlp` →
  NLP, `etl` → ETL) y erratas documentadas (`phyton`/`javascrpt`/`kubernetess`
  → Python/JavaScript/Kubernetes, etc.). **0 conflictos de alias** (verificado
  con `find_alias_conflicts`; `pyspark` se reasigna a la nueva canónica
  `PySpark` y se retira del alias de `Spark`).
- `taxonomy.py`: `load_taxonomy(config_dir=None, taxonomy_version=None)` y
  `get_default_taxonomy(taxonomy_version=None)`; `None` mantiene v1
  (`TAXONOMY_VERSION="v1"`), `"v2"` carga los ficheros v2 con las mismas
  validaciones estrictas y rechaza versiones desconocidas. **v2 no se activa
  por defecto** en notebook/job (`features_v1` fija `taxonomy_version: "v1"`;
  la activación con `features_v2`/calibración corresponde a T-15/T-17).
- `cli.py validate` sigue validando v1 y valida además `taxonomy_v2.json` +
  `skill_aliases_v2.json` y `corpus_policy_v1.json` si están presentes.
- Medición offline de cobertura (test
  `test_taxonomy_v2_extracts_more_occurrences_on_bank_v2_texts`): sobre los 400
  CVs sintéticos v2, v1 reconoce **3 694** ocurrencias (skills distintas por
  CV; 10 529 menciones) y v2 **4 284** (+590, +15,97 %; 11 462 menciones,
  +933); v2 detecta **44 skills adicionales** que v1 no reconoce en esos CVs:
  **38 canónicas nuevas del catálogo v2** + **6 nombres de v1** recuperados
  solo por alias/erratas de v2 (`Python`, `JavaScript`, `Kubernetes` por
  erratas; `Machine Learning`, `Deep Learning`, `Power BI` por `ml`/`dl`/`bi`).
- Tests nuevos en `test_cv_recommender_corpus.py`:
  `test_taxonomy_v2_is_versioned_and_v1_stays_unchanged`,
  `test_taxonomy_v2_es_en_aliases_are_deterministic_and_conflict_free`
  (incluye `ml`/`dl`/`bi`/`business intelligence`),
  `test_taxonomy_v2_extracts_more_occurrences_on_bank_v2_texts`; y validación
  de v2/política en `test_cv_recommender_cli.py`.

### d) Banco sintético v2 (`fixtures/synthetic_cvs_v2/`)

- Nuevos `generate_bank.py` (stdlib puro, determinista, sin reloj ni red;
  `generator_version="synthetic_cvs_v2_generator_v2"`), `manifest.json` y
  `cvs.jsonl`; v1 en `fixtures/synthetic_cvs/` intacto.
- **Derivación de la distribución real** (`../real_corpus/profiles.jsonl`, 600
  perfiles, y su `manifest.json`, rutas relativas al propio script):
  - roles: cuotas reales exactas (350 casos señal): Data Analyst & BI 64,
    Data (Other) 64, Other 56, Data Engineer 51, Machine Learning & AI 49,
    Data Scientist 42, Analytics Engineer 24 (todas a < 1 de la cuota real);
  - países: 5 observados sin `Europe`/`(Not specified)` (Netherlands 81,
    Spain 78, United States 68, Ireland 68, Switzerland 55; cuotas reales
    131/126/108/111/88 sobre 564);
  - seniority: `Mid-Senior→Mid`, `Intern→Junior`, `Unknown` descartado
    (Junior 120, Senior 87, Mid 81, Executive 62; cuotas reales 158/115/108/82
    sobre 463);
  - skills por rol: frecuencias de skills observadas en el fixture real para
    cada rol (selección determinista ponderada sin reemplazo, 6–10 skills por
    CV + English/Spanish; los perfiles multirrol mezclan skills del rol
    primario y del secundario);
  - cobertura salarial real (211/600 = 35,17 %): 129/350 preferencias
    `min_salary_eur` (más `country` 210, `work_mode` 150, `seniority` 65);
  - idiomas (140 `es`, 140 `en`, 120 `bilingual`), 10 estilos, negaciones,
    abreviaturas y orden variable son objetivos fijos documentados (no son
    campos estructurados del corpus real).
- **Volumen y splits:** **400 CVs** (≥300): `calibration` 200, `validation`
  100, `test` 100 (~50/25/25), sin solapamiento de ids ni textos; `test` queda
  reservado (no se inspecciona para elegir configs).
- **Cobertura:** 350 `signal` + 24 `ood` + 26 `no_signal` (12,5 % con
  `expected_abstention: true`); 7 roles reales; 5 países; seniority
  Junior/Mid/Senior/Executive; años 0–15 (todos los enteros); preferencias
  `country`/`work_mode`/`min_salary_eur`/`seniority`; 10 estilos documentados:
  `prose` (39), `bullets` (44), `ats_compact` (44), `short` (38), `long` (44),
  `noisy` (41), `negations` (35), `mixed` (44), `career_change` (36),
  `multirole` (35). `career_change`/`multirole`/`negations` solo etiquetan
  casos `signal` (repartidos en los tres splits: career 18/9/9, multirole
  17/9/9, negations 17/9/9); cada split contiene los 10 estilos, los 3
  idiomas, los 7 roles, las 4 seniority, los 5 países y los 3 tipos.
  - **Cambio de carrera (`career_change`, 36 CVs):** trayectoria previa en
    docente de matemáticas, enfermería de urgencias, analista financiero,
    marketing digital, laboratorio químico o música (años previos + frase de
    transición al sector de datos en ES/EN/bilingüe) + skills del rol objetivo.
  - **Multirrol (`multirole`, 35 CVs):** doble perfil (p. ej. Data Engineer +
    Data Scientist, Data Analyst & BI + Analytics Engineer), cabecera con los
    dos roles y skills mezcladas de las distribuciones de ambos roles;
    `expected_role` es el rol primario.
  - **Abreviaturas:** 12 superficies (`k8s`, `powerbi`, `PowerBI`, `js`, `ts`,
    `sklearn`, `postgres`, `ml`, `dl`, `nlp`, `bi`, `etl`) en **271 CVs / 700
    ocurrencias** (calibración 131, validación 68, test 72; 12/12 superficies
    usadas), todas resueltas por alias v2 y reconocidas por `extract_cv` v2
    (test por caso y por abreviatura).
  - **Negaciones sobre skills v1:** 35 CVs `negations` con 2 skills canónicas v1
    en contexto negativo por CV (`No he usado …`, `Sin experiencia en …`,
    `No he trabajado con …` y equivalentes EN) elegidas de 12 skills v1
    (`Power BI`, `Spark`, `Docker`, `Tableau`, `SQL`, `Python`, `Excel`, `AWS`,
    `Kubernetes`, `Airflow`, `Snowflake`, `TensorFlow`); al ser extracción
    léxica v1, esas skills entran en `expected_skills` (etiquetas coherentes
    con el extractor activo) y los tests comprueban la frase negativa y la
    intersección con `V1_NEGATED_SKILLS`.
  - **Orden y formato variables:** 4 esquemas deterministas de orden
    (`alpha`, `reverse`, `category`, `role_priority`) y columnas ATS
    (`SKILLS | a | b | …` / `HABILIDADES | …`); **311 CVs señal** con orden de
    primera aparición de skills distinto del alfabético (calibración 158,
    validación 76, test 77; umbral de test ≥150 y ≥20 por split), y ≥20 casos
    ATS en formato de columnas.
- **Etiquetas y taxonomía declarada:** `expected_skills` es la extracción
  canónica **v1** (ordenada); el manifiesto declara
  **`taxonomy_version: "v1"`**, la taxonomía con la que se etiquetan las
  expectativas y que usa el job mientras v2 no se active (decisión alineada
  tras la 1.ª verificación). `taxonomy_v2` sigue disponible y opt-in para
  T-15/T-17; el test de evaluación usa la taxonomía declarada sin error.
- **Formato:** `manifest.json` allowlist exacta (`bank_version:
  synthetic_cvs_v2`, `holdout_seed: 20270102`, `cases`, `eval_splits:
  ["calibration","validation"]`, `relevance_rule: "skills_role_bounded_v1"`,
  `taxonomy_version: "v1"`, `cvs_file: "cvs.jsonl"`,
  `generator_version: "synthetic_cvs_v2_generator_v2"`, `split_counts`); campos
  por caso `id`, `split`, `language`, `style`, `kind`,
  `expected_role`, `expected_seniority`, `expected_country`,
  `expected_skills`, `expected_abstention`, `years_experience`, `preferences`;
  `cvs.jsonl` compacto canónico (`{"content":...,"id":...}` ordenado por `id`,
  LF, una línea por CV). `manifest.json` (JSON canónico compacto, claves
  ordenadas, LF): **154 080 bytes**, SHA-256
  `dea25166…c05c5426`;
  `cvs.jsonl`: **231 312 bytes**, SHA-256
  `5e18067c…fecad24`;
  total **385 392 bytes** (< 600–800 KB). Sin timestamps.
- **Privacidad:** nombres genéricos `Candidate NNN`/`Candidato/a NNN`, solo
  país/seniority/rol genéricos, sin emails, teléfonos, URLs, rutas,
  `description_clean` ni texto libre de oferta. Test: escaneo con
  `features.scan_forbidden_content` del manifiesto y **todas las líneas de los
  400 CVs** (máximo 110 caracteres por línea, ≤120) sin hallazgos;
  `redact_pii(text) == text` en todos; sin arrobas, esquemas de URL, prefijo
  web, 9 dígitos, teléfonos agrupados, DNI ni rutas (comprobado en el test,
  sin valores reales).
- **Determinismo:** re-ejecutar `generate_bank.py` dos veces produce ficheros
  byte-idénticos (mismos SHA-256); test
  `test_bank_v2_generator_is_byte_deterministic_and_small` regenera en temporal
  y compara bytes con el fixture versionado.
- **Git:** `.gitattributes` añade
  `databricks_notebooks/cv_recommender/fixtures/synthetic_cvs_v2/* -text`;
  `.gitignore` añade la excepción
  `!databricks_notebooks/cv_recommender/fixtures/synthetic_cvs_v2/cvs.jsonl`
  tras `*.jsonl`. Verificado: `git check-ignore -q -- <ruta>` → rc=1,
  `git status --short -uall` lista `manifest.json`, `cvs.jsonl` y
  `generate_bank.py`, `git add --dry-run .../synthetic_cvs_v2` añade los tres;
  test `test_bank_v2_fixture_is_not_git_ignored`.

### e) Evaluación/esquema: `bilingual`, JSONL, allowlist, `eval_splits`, relevancia acotada

- `evaluate.py`: `BANK_LANGUAGES = ("es", "en", "bilingual")`; un caso
  `bilingual` conserva `language="bilingual"` en el segmento/reporte pero la
  `language` de la query de ranking se resuelve a `None` (`schema.LANGUAGES`
  sigue `es`/`en` para `CvQuery`).
- Manifiesto: requeridos `bank_version`, `holdout_seed`, `cases`; opcionales
  permitidos `eval_splits`, `relevance_rule`, `taxonomy_version`, `cvs_file`,
  `generator_version`, `split_counts`; desconocidos ⇒ error. **`eval_splits`
  del manifiesto es una lista no vacía sin duplicados y subconjunto NO VACÍO de
  `("calibration", "validation")`; si incluye `"test"` ⇒ error de validación
  con mensaje claro en español** (`el split 'test' está reservado y no puede
  incluirse en eval_splits (solo se evalúa con --split test explícito)`).
  `evaluate_bank` sin `splits` también rechaza un `SyntheticBank` cuyo
  `eval_splits` contenga `test`; `SyntheticBank.eval_splits` por defecto es
  `DEFAULT_EVAL_SPLITS = ("calibration", "validation")`. El `--split test`
  explícito de la CLI sigue funcionando. `SyntheticBank` añade también
  `relevance_rule`.
- Casos v2: además de v1 acepta `id` (alias de `case_id`), `expected_abstention`
  (alias de `expect_abstention`), `style`, `split`, `years_experience`,
  `preferences`, `kind` opcional (derivado: `signal` si `expected_abstention` es
  `false`; `ood` si es `true`; el generador lo declara explícito) y `file`
  opcional cuando el manifiesto declara `cvs_file: "cvs.jsonl"` (loader lee el
  JSONL como mapa `id → content`). `_BANK_FILE_RE` acepta `.txt` y `.jsonl`
  (nombre relativo seguro, sin rutas). v1 (`case_id` + `file` `.txt`) sigue
  cargando sin cambios.
- `evaluate_bank(..., splits=None)` ⇒ usa `bank.eval_splits` (calibración +
  validación; nunca `test` implícito). `splits` explícito sigue funcionando
  (incluido `--split test`).
- `training.train_candidate(..., eval_splits=None)` ⇒ usa `bank.eval_splits`;
  `eval_splits` explícito con `"test"` (o un banco con `"test"` en su
  `eval_splits`) ⇒ `TrainingError`; se propaga a `evaluate_bank`.
  `publish.build_and_publish` acepta `eval_splits` opcional retrocompatible y
  solo lo pasa al `trainer` cuando se indica.
- Notebook: `bank_dir = fixtures/synthetic_cvs_v2`; widget `eval_splits`
  default `"calibration,validation"` (rechaza `test`/desconocidos/vacío ⇒
  `_degraded`), propagado al entrenamiento/gate; test AST estructural
  `test_real_notebook_bank_v2_eval_splits_and_corpus_policy_structure` en
  `test_cv_recommender_eval.py`.
- `cli.py eval`: `--bank` obligatorio igual; `--split` explícito/repetible; sin
  `--split` evalúa `bank.eval_splits`; `--split test` solo explícito; ayuda y
  docstring actualizados.
- **Relevancia juzgada acotada** (`relevance_rule: "skills_role_bounded_v1"` en
  el manifiesto v2; v1 sin clave ⇒ regla actual sin cambios): oferta relevante
  si `role_category == expected_role` y comparte ≥1 skill con `expected_skills`
  (si `expected_skills` está vacío, cae a la regla de rol); grado 2 si además
  casa país esperado o comparte ≥2 skills esperadas; grado 1 en otro caso;
  conjunto acotado de forma determinista por `(grado desc, job_id)` hasta
  `RELEVANCE_MAX = 20`.
- **Índice pequeño:** si un caso `signal` no tiene ofertas elegibles/relevantes
  se omite (no rompe la evaluación), se cuenta en
  `details["skipped_no_relevant"] = {"bank": n, "holdout": m}` y se excluye de
  denominadores; solo es error si no queda ninguna consulta evaluable.
- Tests nuevos/actualizados en `test_cv_recommender_eval.py`: manifiesto/
  allowlist/`eval_splits` (incluidos rechazos de `test` y mensaje)/JSONL
  (`test_eval_bank_manifest_allowlist_eval_splits_and_jsonl_loader`),
  `bilingual` (`test_eval_bilingual_case_keeps_segment_and_ranks_without_language`),
  relevancia acotada y regla v1 intacta
  (`test_eval_relevance_rule_is_bounded_and_v1_rule_unchanged`), omisión por
  índice pequeño y reserva de `test` en training/evaluación
  (`test_eval_small_index_skips_no_relevant_and_training_reserves_test`),
  test AST del notebook y test de igualdad de la caché de salario
  (`test_bank_salary_cache_preserves_ranking_results_and_salary_ranges`); en
  `test_eval_bank_manifest_rejects_null_or_empty_case_id_and_id` (regresión:
  `case_id`/`id` nulos o vacíos se rechazan), `test_cv_recommender_publish.py`
  (`test_meta_eval_splits_forwarded_to_trainer_and_test_rejected`) y
  `test_cv_recommender_cli.py`
  (`test_cli_eval_default_splits_help_and_v2_bank`,
  `test_cli_validate_checks_v2_configs_and_corpus_policy`).
- **Efecto honesto en el fixture v1:** con el nuevo default
  calibración+validación (13 casos: 10 señal, 1 OOD, 2 sin señal), las métricas
  deterministas son `recall_at_10=0,95`, `precision_at_5=0,42`, `mrr=1,0`,
  `ndcg_at_10=0,862836`, `skill_coverage=0,783505`,
  `unknown_skill_rate=0,029126`, `abstention_accuracy=1,0`,
  `determinism_ok=true`, y los umbrales `thresholds_v1` no se cumplen
  únicamente en `skill_coverage=0,783505 < mínimo 0,8` (no se tocaron
  umbrales; la calibración v2 es T-17). Se actualizaron las expectativas de
  `test_cv_recommender_eval.py`, la constante `EVAL_V2_METRICS` de
  `test_cv_recommender_mlflow.py` (y su `passed=False` honesto), el fixture de
  `test_cv_recommender_publish.py` (banco v1 con todos los casos en
  `calibration` para conservar la línea base que pasa umbrales en los tests de
  gate/publicación; la selección de splits se prueba en eval/corpus) y los
  tests de CLI que necesitaban selección explícita de los tres splits.

### f) Rendimiento (medido offline, sin red) y optimización sin cambios de resultados

- Artefacto offline de **600 perfiles** construido en memoria/temporal desde
  `fixtures/real_corpus/profiles.jsonl` con `training.train_candidate`,
  `features_v1`/`ranking_v1`/`thresholds_v1`/`contract_v1` (backend `pure`,
  `eval_splits=["validation"]`, banco v1): **107 830 bytes**,
  `model_version=v20261216-6ec808e3`; construcción ~11,35 s en la medición
  inicial (16,05 s re-medida por el verifier; variación de host); guardado
  solo en temporal fuera del repo. Los cambios de texto del banco v2 no
  alteran este artefacto.
- **Optimización (sin cambiar resultados):** el perfilado mostró que
  `salary.estimate_salary_range` reescaneaba los 600 perfiles en cada una de
  las ~50 recomendaciones por consulta (~70 s de ~114 s en validación real).
  Se añadió `salary.build_salary_cache(offers, config)` y un kwarg opcional
  `salary_cache` en `salary.estimate_salary_range` y `ranking.rerank`; el
  contexto de evaluación precomputa la caché del corpus completo y una por
  índice de holdout (leave-one-out). Test de igualdad
  `test_bank_salary_cache_preserves_ranking_results_and_salary_ranges` compara
  rangos salariales directos vs cacheados (incluido subconjunto y caché vacía)
  y `ranking.rerank` con/sin caché byte a byte; las métricas y golden de
  `evaluate.py` no cambian.
- `evaluate.evaluate_bank` con el banco v2 regenerado (dos pasadas de
  determinismo, `diagnostics=True`, tras la optimización):

  | Artefacto | Splits | Casos | Casos señal | Consultas banco / holdout / total | Omitidos banco | Tiempo | ms/consulta |
  |---|---|---:|---:|---|---:|---:|---:|
  | fixture 16 ofertas | validation | 100 | 87 | 30 / 9 / 39 | 57 | 7,476 s | 191,7 |
  | fixture 16 ofertas | calibration+validation | 300 | 262 | 100 / 12 / 112 | 162 | 13,076 s | 116,8 |
  | offline 600 perfiles | validation | 100 | 87 | 72 / 17 / 89 | 15 | 23,900 s | 268,5 |
  | offline 600 perfiles | calibration+validation | 300 | 262 | 235 / 27 / 262 | 27 | 52,359 s | 199,8 |

- `cli.py eval` con el banco v2 (`--split` explícito, rc=0 en todos):
  - fixture 16 ofertas, `--split validation --diagnostics`: **8,164 s**;
  - fixture 16 ofertas, `--split calibration --split validation`: **14,342 s**;
  - offline 600 perfiles, `--split validation`: **24,818 s**;
  - offline 600 perfiles, `--split calibration --split validation`: **53,567 s**.
- **Nota de variabilidad de host:** los tiempos varían ±~2× según carga/máquina
  (el verifier observó hasta 78 s con el banco anterior y en esta máquina se
  llegó a ver 165 s antes de la caché de salario; los conteos, bytes y
  `model_version` fueron idénticos). Con la optimización, el peor caso medido
  aquí es **53,6 s** (~18 % del timeout de 300 s; con ×2 de variabilidad
  ~107 s, holgado). El tiempo total del **notebook completo dentro del job
  real** (Spark + MLflow + auditoría + banco v2) es `[NO VERIFICADO]` hasta
  T-17/T-19; no se tocó `resources/elt.job.yml` ni resultados/métricas.
- Test ligero y no frágil:
  `test_bank_v2_validation_split_evaluates_with_fixture_artifact` evalúa el
  split `validation` (100 casos; 87 señal; 30 consultas de banco, 9 de holdout;
  57 casos omitidos sin relevantes; 39 consultas totales) contra el artefacto
  fixture, valida el esquema y exige un límite amplio de 60 s.
- Métricas v2 de validación con el artefacto fixture (deterministas tras la
  regeneración): `mrr=0,705`, `ndcg_at_10=0,772656`, `precision_at_5=0,226667`,
  `recall_at_10=1,0`, `skill_coverage=0,819315`,
  `unknown_skill_rate=0,168627`, `abstention_accuracy=1,0`,
  `determinism_ok=true` (sin `--require-thresholds`; los umbrales v1 no se
  tocan y la calibración es T-17).

## 2. Comandos ejecutados y resultados literales

Todos desde la raíz del repositorio (worktree `talent-market-lens-017`), sin
red, sin Spark/SQL ni warehouse.

| Comando | Resultado |
|---|---|
| `python -m pytest databricks_notebooks/tests/test_cv_recommender_eval.py -q -k "real or diagnostics or split or leakage or bank"` | `30 passed, 23 deselected in 37.15s` (rc=0) |
| `python -m pytest databricks_notebooks/tests/test_cv_recommender_eval.py -q` | `53 passed in 78.54s` (rc=0) |
| `python -m pytest databricks_notebooks/tests/test_cv_recommender_corpus.py -q` | `15 passed in 46.96s` (rc=0) |
| `python -m pytest databricks_notebooks/tests/test_cv_recommender_extraction.py -q` | `28 passed in 2.29s` (rc=0) |
| `python -m pytest databricks_notebooks/tests/test_cv_recommender_features.py -q` | `26 passed in 3.51s` (rc=0) |
| `python -m pytest databricks_notebooks/tests/test_cv_recommender_contract.py -q` | `43 passed in 7.86s` (rc=0) |
| `python -m pytest databricks_notebooks/tests/test_cv_recommender_cli.py -q` | `28 passed in 56.73s` (rc=0) |
| `python -m pytest databricks_notebooks/tests/test_cv_recommender_publish.py -q` | `48 passed in 53.88s` (rc=0) |
| `python -m pytest databricks_notebooks/tests/test_cv_recommender_monitor.py -q` | `38 passed in 2.07s` (rc=0) |
| `python -m pytest databricks_notebooks/tests/test_cv_recommender_mlflow.py -q` | `17 passed in 50.56s` (rc=0) |
| `python -m pytest databricks_notebooks/tests/test_cv_recommender_retrieval.py -q` | `36 passed in 3.17s` (rc=0) |
| `python -m pytest databricks_notebooks/tests/test_cv_recommender_site.py -q` | `18 passed in 6.51s` (rc=0) |
| `python -m pytest databricks_notebooks/tests/test_cv_recommender_llm.py -q` | `18 passed in 3.62s` (rc=0) |
| `python databricks_notebooks/cv_recommender/cli.py validate --config-dir databricks_notebooks/cv_recommender` | `Contrato válido: schema_version=1, artifact_max_bytes=2097152, meta_max_bytes=65536, ops=ops.recommender_runs; 1 fixture(s) o artefacto(s) validado(s).` (rc=0) |
| `python databricks_notebooks/cv_recommender/cli.py convergence --check specs/017-CV-Recommender/convergence.md` | `Matriz de convergencia válida: 17 RF (En curso=8, Pendiente=1, Verde=8).` (rc=0) |
| `python databricks_notebooks/cv_recommender/cli.py eval --bank databricks_notebooks/cv_recommender/fixtures/synthetic_cvs_v2 --artifact databricks_notebooks/cv_recommender/fixtures/synthetic_cvs/artifact_fixture.json --split validation --diagnostics` | rc=0; `bank_version=synthetic_cvs_v2`; `Selección: splits=validation`; `Holdout sin fuga ... consultas=9/15`; `Diagnóstico: consultas=39, banco=30, holdout=9, fallidas=17`; métricas v2 de validación arriba |
| `python databricks_notebooks/cv_recommender/fixtures/synthetic_cvs_v2/generate_bank.py` (dos veces) | `{"cases": 400, "cvs_bytes": 231312, "manifest_bytes": 154080, ...}` las dos veces; `same=True`; SHA-256 `manifest=dea25166…c05c5426`, `cvs=5e18067c…fecad24` |
| `git check-ignore -q -- databricks_notebooks/cv_recommender/fixtures/synthetic_cvs_v2/cvs.jsonl` | rc=1 (no ignorado) |
| `git status --short -uall` | lista `manifest.json`, `cvs.jsonl` y `generate_bank.py` (más el resto de cambios de la tarea) y `evidence/t14-corpus-bank.md` |
| `git add --dry-run databricks_notebooks/cv_recommender/fixtures/synthetic_cvs_v2` | añade los tres ficheros del banco |
| `git diff --check` | rc=0 (sin errores; solo avisos `LF will be replaced by CRLF` del repo con `core.autocrlf=true`) |
| `git diff --stat` | solo ficheros permitidos de la tarea |

Total de la regresión de los 12 ficheros `test_cv_recommender_*.py`: **368
passed** (eval 53 + corpus 15 + extraction 28 + features 26 + contract 43 +
cli 28 + publish 48 + monitor 38 + mlflow 17 + retrieval 36 + site 18 +
llm 18).

## 3. Correcciones de la 1.ª ronda de verificación (`verifier-T-14.md`)

- **MAYOR F1 (cobertura del banco v2):** añadidos `career_change` (36),
  `multirole` (35), abreviaturas (271 CVs / 700 ocurrencias, 12 superficies
  resueltas por v2), negaciones sobre 12 skills v1 (35 CVs) y orden/formato
  variables (311 CVs con orden no alfabético, columnas ATS); regenerado el
  banco (nuevos tamaños/hashes), actualizados manifiesto (`split_counts`
  200/100/100), evidencia y tests de cobertura y reparto por split; corregida
  la afirmación errónea sobre cambio de carrera/multirrol.
- **MENOR F2/regresión de identificadores (2.ª ronda):** `case_id`/`id` nulos o
  vacíos vuelven a ser error de manifiesto (`check_single_line`); test de
  regresión añadido. Fila RF-17 de `convergence.md` con una única cifra de
  estilos (10).
- **MENOR F2 (`eval_splits` con `test`):** validación de manifiesto restringida
  a `("calibration","validation")` con error claro; `evaluate_bank` sin splits
  rechaza bancos con `test`; tests de manifiesto y de evaluación; `--split
  test` explícito sigue funcionando.
- **MENOR F3 (`taxonomy_version`):** manifiesto v2 declara
  `taxonomy_version: "v1"` (etiquetas y job); test evalúa con la taxonomía
  declarada sin error; activación de v2 sigue `[NO VERIFICADO]` → T-15/T-17.
- **MENOR F4 (allowlist de campo eximido):** `field_value_exemptions` solo
  admite `job_id`; cualquier otro campo (`phone`, `other_id`, `Job_ID`)
  invalida la config y nunca exime; tests en contract/features.
- **MENOR F6 (test estructural del notebook):** nuevo test AST que fija
  `bank_dir`, widget/default y rechazo de `test`, llamadas a `corpus_policy`,
  límite con `candidate_multiplier` y propagación de `eval_splits` a
  `build_and_publish`.
- **INFO:** nota de variabilidad de tiempos ±~2× y `[NO VERIFICADO]` del
  notebook completo en job; aclaración de las 44 skills adicionales v2 (38
  nuevas + 6 de v1) y del mínimo 1,50 vs 1.0–2.0 del fixture.

## 4. `[NO VERIFICADO]` y traspasos

- **Banco v2 en el job real / calibración / umbrales v2 / gate `promoted` en
  dev:** el banco v2 se valida y mide offline con artefactos fixture y un
  artefacto temporal de 600 perfiles; el run real de dev con el corpus gold, el
  gate con umbrales v2 justificados y la medición única del split `test` son
  T-15–T-17 (`[NO VERIFICADO]`).
- **Reducción real de `unknown_skill_rate`:** la tasa real sobre ofertas y CVs
  reales con taxonomía v2 no se puede medir offline (solo se midió el aumento
  de ocurrencias reconocidas sobre el banco sintético v2: +590 ocurrencias,
  +15,97 %); la mejora real de `unknown_skill_rate` es `[NO VERIFICADO]` hasta
  T-17.
- **Taxonomía v2 activada en producción:** v2 queda versionada y validada pero
  no activada (`features_v1`/notebook usan v1 y el banco declara
  `taxonomy_version: "v1"`; la activación corresponde a T-15/T-17).
- **Paridad JS con el banco v2 / umbrales v2 y tiempo total del notebook en el
  job real (timeout 300 s):** T-15/T-16/T-17/T-19 (`[NO VERIFICADO]`).
- **Coste real:** 0 € (trabajo offline; sin runs, sin red, sin SQL warehouse;
  factura real no aplica). `docs/costs.md` anota la línea de T-14 con 0 €.
- **Verificación independiente:** `verifier-T-14.md` — 1.ª ronda NO PASA
  (0 `BLOQUEANTE`, 1 `MAYOR`, 4 `MENOR`, corregidos en T-14); 2.ª ronda en
  contexto fresco PASA con 2 `MENOR`; delta de la 2.ª corrección PASA con 0
  `BLOQUEANTE`/`MAYOR`/`MENOR` abiertos (solo `INFO`). T-14 cerrada con commit
  atómico.
