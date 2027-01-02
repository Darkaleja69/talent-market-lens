# T-17 — Umbrales v2, gate en verde, publicación real en dev y medición única del split `test`

- **Fecha:** 2027-01-02.
- **Alcance:** tarea T-17 de `specs/017-CV-Recommender/tasks.md` (spec 017, RF-7, RF-9, RF-11, RF-17): phase 1 offline (umbrales/gate v2, activación v2 de configs/taxonomía/defaults/CLI/notebook, tests) y phase 2 con runs dev acotados, medición única de `test` y registro documental. Sin cambios en `resources/elt.job.yml` (neto), `spec.md`, `plan.md`, `AGENTS.md`, `docs/recommender/` salvo `engine.js`/`engine_config.js`/`engine.test.mjs` necesarios para aceptar `taxonomy_version="v2"` e INFO-1, fixtures de datos (`fixtures/synthetic_cvs_v2/`, `fixtures/real_corpus/`, `fixtures/valid/`) ni configs v1. Sin prod (`-t prod`).
- **Autorización de gasto:** la persona autorizó explícitamente los runs dev el **2027-01-02**: «Sí, autorizo los runs dev»; estimación **~0,25–0,45 €**, techo de la tarea **≤0,55 €**, hasta **3 ejecuciones parciales** `only: ["Build_CV_Recommender"]`; factura real **`[NO VERIFICADO]`**.
- **Coste estimado fase 2 (dev):** 2 ejecuciones parciales (run 1 `766737102778230`: 578,253 s; run 2 `990020623304069`: 542,823 s) = 1 121,076 s × 0,75 €/h = **~0,234 €** (`~0,1205 €` + `~0,1131 €`), ≤ 0,55 €; deploy/validación/lecturas de metadatos: 0 €; 0 ventanas SQL warehouse; `warehouses list` `STOPPED` (`num_clusters=0`) antes y después; sin Vector Search ni Model Serving; factura real DBU/Azure/Account Console **`[NO VERIFICADO]`**. Fase 1 offline: 0 €. Acumulado bloque C2 T-13 (~0,226 €) + T-17 (~0,234 €) ≈ **~0,460 € ≤ 0,85 €**.
- **Saneado:** sin tokens, SAS, credenciales, correos, PII, rutas locales/workspace absolutas, `description_clean` ni texto libre de ofertas. Los hashes, versiones, IDs operativos de runs y rutas relativas del almacén se registran saneados.

## 1. Autorización y presupuesto

- Autorización explícita de la persona (2027-01-02) para runs dev acotados: estimado ~0,25–0,45 €, techo ≤0,55 €, hasta 3 ejecuciones parciales de `Build_CV_Recommender`.
- Presupuesto del bloque C2: techo parcial T-17 **≤0,55 €**; techo global de la spec ≤2 €.
- Consumo real de la tarea: **2 de 3** ejecuciones parciales autorizadas; coste estimado **~0,234 €** (margen ~0,316 €); ninguna ejecución adicional.

## 2. Phase 1 offline: umbrales/gate v2 y activación v2

### 2.1 Cambios de configuración y versiones

- Nuevos `config/thresholds_v2.json` y `config/publish_v2.json`. Validadores `evaluate.validate_thresholds_config` y `publish.validate_publish_config` aceptan `v1`/`v2` y rechazan `v3`/desconocidas; `publish` exige emparejamiento `thresholds_v1↔publish_v1` y `thresholds_v2↔publish_v2`. Default tras T-17: **`thresholds_v2`/`publish_v2`**; v1 sigue legible/seleccionable para rollback y tests.
- `thresholds_v2.json` exige baseline con procedencia explícita: `bank_version=synthetic_cvs_v2`, `taxonomy_version=v2`, `splits=["calibration","validation"]` (rechaza `test`), `configs=features_v2/ranking_v2/retrieval_v2/rerank_v2`; las métricas del baseline deben cumplir las cotas.
- `publish_v2.json`: tolerancias 0,01 en métricas numéricas y 0 en `determinism_ok` (igual que v1, sin relajar), direcciones coherentes con `metric_bounds` (`higher_is_better` en 6, `lower_is_better` en `unknown_skill_rate`, `must_be_true` en determinismo).
- Activación v2 en defaults/camino dev/CLI: `taxonomy.TAXONOMY_VERSION="v2"`, `features.FEATURES_VERSION="v2"` (`features_v2.json` pasa a `taxonomy_version="v2"` y `validate_features_config` exige `features_v1↔taxonomy v1`, `features_v2↔taxonomy v2`), `retrieval_v2`/`rerank_v2`/`ranking_v2`, `evaluate.THRESHOLDS_VERSION="thresholds_v2"`, `publish.PUBLISH_VERSION="publish_v2"`; notebook `cv_recommender_build.ipynb` carga explícitamente `features_v2`, `thresholds_v2`, `ranking_v2`, `publish_v2` y taxonomía `v2`.
- Alineación operativa CLI/job⇄página (INFO-3): `cli.py eval`/`match`, `report.build_report` y `evaluate.rank_query` seleccionan `retrieval_v2`/`rerank_v2`/`salary_v1` cuando `artifact.ranking_version="ranking_v2"` y `retrieval_v1`/`rerank_v1` cuando `ranking_v1`; taxonomía por `artifact.taxonomy_version` (v2 por defecto). `evaluate.calibrate` fija v1 (grid T-15) y reproduce el informe de selección byte a byte: 104 613 bytes, SHA-256 `4375f2233cac017990d3694a509e8d089fcb272129069faff3b6366ea30add5b` = `report_sha256` de `calibration_selection_v2.json` (**True**; `test` excluido sin medir, `excluidos=test=100`).
- INFO-1 resuelta: contrato Python (`contract.validate_artifact`) y motor JS (`validateArtifactBasics`) rechazan `model.ranking_weights.version != artifact.ranking_version`. El motor JS acepta `taxonomy_version` v1/v2 (antes solo v1, necesario para el artefacto promovido v2) y rechaza versiones desconocidas; `node --test` 16/16.
- Banco v2 congelado y etiquetas v1: `evaluate` admite, cuando la taxonomía activa (v2) difiere de la declarada por el banco (`v1`), que la extracción v2 añada skills canónicas extra, pero mantiene error si falta alguna skill esperada. `fixtures/synthetic_cvs_v2/` (datos) y `fixtures/real_corpus/` sin cambios; generadores congelados fijados a v1 para conservar bytes (`generate_golden.py`, `generate_artifact_fixture.py`, `generate_bank.py` solo script).
- Tests: 398 passed en los 12 `test_cv_recommender_*.py` (387 previos + 11 nuevos); ajustes mínimos fijando v1 donde el fixture histórico lo requiere, sin relajar rechazos de versiones desconocidas (`v3`/`thresholds_v3`/`publish_v3`).

### 2.2 Baseline y mediciones offline (calibration/validation, nunca `test`)

**Artefacto de referencia del baseline:** artefacto efímero de calibración (`training.build_calibration_artifact`, backend puro) sobre `fixtures/real_corpus/profiles.jsonl` (600 perfiles, `data_date=2026-12-16`), `features_v2`+`ranking_v2`+`thresholds_v2`+taxonomía `v2`, `bank_version=synthetic_cvs_v2`: `model_version=v20261216-7a75e8ec`, 114 415 bytes. Evaluado en `calibration`+`validation` (300 casos; 235 consultas de banco con señal; 100 casos `test` reservados, no medidos). Métricas idénticas a `thresholds_v2.json.baseline.metrics` y `passed=true`.

| Split | n casos / consultas | recall@10 [IC 95 %] | precision@5 [IC 95 %] | MRR [IC 95 %] | nDCG@10 [IC 95 %] | skill_coverage | unknown_skill_rate | abstention |
|---|---:|---|---|---|---|---:|---:|---:|
| calibration | 200 / 163 | 0,432426 [0,377117,0,492897] | 0,283436 [0,250307,0,317791] | 0,473594 [0,420543,0,526962] | 0,373397 [0,334808,0,409929] | 0,734653 (1484/2020) | 0,062929 (174/2765) | 1,0 |
| validation | 100 / 72 | 0,439487 [0,346563,0,526299] | 0,297222 [0,252778,0,350000] | 0,585324 [0,497179,0,663892] | 0,417811 [0,354508,0,474965] | 0,718962 (637/886) | 0,071895 (99/1377) | 1,0 |
| calibration+validation | 300 / 235 | 0,434589 [0,389322,0,483807] | 0,287660 [0,265532,0,314894] | 0,507826 [0,467387,0,553029] | 0,387005 [0,355388,0,420587] | 0,729869 (2121/2906) | 0,065910 (273/4142) | 1,0 |

Holdout (cal+val): consultas 27/40, `recall_at_10=0,021687`, `precision_at_5=0,237037`, `mrr=0,361156`, `ndcg_at_10=0,206366`, `hidden_skill_recovery_at_5=0,333333`, `leakage_free=true`, `origin_excluded=true`.

**Segmentos (calibration+validation, n e IC bootstrap determinista 95 %, 1000 réplicas):**

| Campo | Valor | n | recall@10 [IC] | precision@5 [IC] | MRR [IC] | nDCG@10 [IC] |
|---|---|---:|---|---|---|---|
| language | bilingual | 70 | 0,362954 [0,283707,0,444653] | 0,242857 [0,194286,0,294286] | 0,486463 [0,394537,0,574054] | 0,342225 [0,279291,0,402035] |
| language | en | 80 | 0,496508 [0,417320,0,585006] | 0,310000 [0,262500,0,355000] | 0,511409 [0,443359,0,582822] | 0,412222 [0,364760,0,464028] |
| language | es | 85 | 0,435306 [0,354617,0,516365] | 0,303529 [0,261176,0,345882] | 0,522046 [0,448958,0,592608] | 0,400149 [0,347554,0,448441] |
| role | Analytics Engineer | 14 | 0,312956 [0,179685,0,486766] | 0,228571 [0,100000,0,371429] | 0,433310 [0,236858,0,633395] | 0,272076 [0,179137,0,365901] |
| role | Data (Other) | 45 | 0,375059 [0,277531,0,474747] | 0,284444 [0,226667,0,342222] | 0,455317 [0,370106,0,542989] | 0,340922 [0,281232,0,405779] |
| role | Data Analyst & BI | 42 | 0,425124 [0,313855,0,544929] | 0,319048 [0,252381,0,390476] | 0,484195 [0,397546,0,582608] | 0,394295 [0,332030,0,455645] |
| role | Data Engineer | 38 | 0,543392 [0,419990,0,665479] | 0,342105 [0,284211,0,405263] | 0,649355 [0,543447,0,751780] | 0,505644 [0,440514,0,570631] |
| role | Data Scientist | 27 | 0,534941 [0,389922,0,674553] | 0,318519 [0,244444,0,392593] | 0,563624 [0,427469,0,694444] | 0,432244 [0,340256,0,520717] |
| role | Machine Learning & AI | 37 | 0,458371 [0,340272,0,573072] | 0,329730 [0,264865,0,394595] | 0,576341 [0,466023,0,688202] | 0,413445 [0,338583,0,485616] |
| role | Other | 32 | 0,342566 [0,219800,0,479825] | 0,137500 [0,087500,0,200000] | 0,350915 [0,232342,0,484135] | 0,282896 [0,183003,0,398080] |
| seniority | Executive | 42 | 0,519053 [0,389669,0,636243] | 0,300000 [0,233333,0,366667] | 0,526287 [0,426282,0,624303] | 0,447844 [0,370651,0,526979] |
| seniority | Junior | 76 | 0,408041 [0,331941,0,496147] | 0,323684 [0,278947,0,368421] | 0,539376 [0,467543,0,614699] | 0,401046 [0,344601,0,457054] |
| seniority | Mid | 52 | 0,340086 [0,249772,0,442333] | 0,192308 [0,142308,0,246154] | 0,395329 [0,307221,0,479862] | 0,287000 [0,225667,0,358968] |
| seniority | Senior | 65 | 0,486656 [0,397411,0,575259] | 0,313846 [0,261538,0,366154] | 0,549005 [0,466819,0,630348] | 0,411281 [0,355936,0,464227] |
| style | ats_compact | 27 | 0,455897 [0,302497,0,605086] | 0,281481 [0,207407,0,362963] | 0,468659 [0,357997,0,578535] | 0,380070 [0,297530,0,473998] |
| style | bullets | 22 | 0,217695 [0,121603,0,326121] | 0,109091 [0,054545,0,172727] | 0,364863 [0,226132,0,530125] | 0,212605 [0,122048,0,312873] |
| style | career_change | 22 | 0,471444 [0,298138,0,647715] | 0,309091 [0,209091,0,418182] | 0,497066 [0,359915,0,640931] | 0,420136 [0,307648,0,523485] |
| style | long | 25 | 0,517779 [0,365523,0,666104] | 0,352000 [0,280000,0,432000] | 0,644214 [0,515881,0,788000] | 0,505302 [0,406404,0,610433] |
| style | mixed | 21 | 0,322059 [0,198846,0,464096] | 0,257143 [0,180952,0,352381] | 0,408954 [0,298677,0,525397] | 0,305280 [0,212203,0,403181] |
| style | multirole | 26 | 0,544094 [0,394490,0,704488] | 0,284615 [0,207692,0,369231] | 0,406563 [0,313767,0,514469] | 0,382798 [0,301909,0,456492] |
| style | negations | 24 | 0,407465 [0,263484,0,551852] | 0,333333 [0,241667,0,433333] | 0,543849 [0,417063,0,692361] | 0,385340 [0,304245,0,477511] |
| style | noisy | 23 | 0,532573 [0,366075,0,684961] | 0,304348 [0,217391,0,391304] | 0,604037 [0,458333,0,756211] | 0,449745 [0,346644,0,548509] |
| style | prose | 25 | 0,474218 [0,340954,0,620697] | 0,312000 [0,240000,0,384000] | 0,616543 [0,476964,0,756667] | 0,442581 [0,354886,0,528924] |
| style | short | 20 | 0,346010 [0,222904,0,493485] | 0,320000 [0,240000,0,400000] | 0,505000 [0,381667,0,632500] | 0,355549 [0,256081,0,458647] |

Peor segmento con n≥20: calibración `role=Other` (n=22) recall 0,2486 / nDCG 0,2203; validación `seniority=Senior` (n=22) recall 0,3922, `seniority=Mid` (n=20) MRR 0,4536 / nDCG 0,3524.

**Cotas y justificación (no cosmética):**

| Métrica | Baseline cal+val (IC 95 %) | Cota v2 | v1 | Justificación |
|---|---|---|---|---|
| `recall_at_10` | 0,434589 [0,389322,0,483807] | min 0,25 | 0,85 | Banco v2 realista (relevancia acotada a 20 ofertas y textos variados); el 0,85 de v1 venía de un fixture de 16 ofertas. Sensibilidad a corpus dev de 1000 ofertas vs 600 perfiles (relevantes escalados al tope 20 con mismos aciertos) ≈0,28; la cota queda por debajo y muy por encima del 0,050 de T-13. |
| `precision_at_5` | 0,287660 [0,265532,0,314894] | min 0,22 | 0,22 | Se mantiene la cota v1: ~7 pp bajo el límite inferior del IC y ~4 pp bajo la media. |
| `mrr` | 0,507826 [0,467387,0,553029] | min 0,40 | 0,85 | El 0,85 de v1 no es alcanzable con el banco v2; 0,40 queda 0,067 bajo el IC inferior. |
| `ndcg_at_10` | 0,387005 [0,355388,0,420587] | min 0,25 | 0,80 | Igual que recall: ideal acotado y sensibilidad por tamaño de corpus ~0,25; muy por encima del 0,203 de T-13. |
| `skill_coverage` | 0,729869 (cal 0,7347 / val 0,7190) | min 0,60 | 0,80 | Baja respecto a v1 por cambio de taxonomía/banco: v2 extrae 2906 skills (vs 2489 con v1) sobre ofertas del fixture `real_corpus` congeladas con vocabulario v1 (solo 40 indexables); cobertura 2121/2906. 0,60 da margen 0,12–0,13 sobre ambos splits; en dev con `fact_offer_skills` real puede subir (no verificable offline). |
| `unknown_skill_rate` | 0,065910 (273/4142) | max 0,08 | 0,08 | No se rebaja: se mantiene el 0,08 de v1; con taxonomía v1 la tasa era 0,157977 (609/3855), así que exige taxonomía v2 activa. |
| `abstention_accuracy` | 1,0 (300/300) | min 0,90 | 0,90 | Sin cambio; permite hasta 30 errores de abstención sobre 300. |
| `determinism_ok` | true | equals true | true | Obligatorio. |

**Hallazgo material de la taxonomía v2 (mismos configs v2, `real_corpus`, cal+val):** v1→v2 reduce `unknown_skill_rate` 0,157977→0,065910 (−58,3 %), sube `recall_at_10` 0,431861→0,434589 y `precision_at_5` 0,284255→0,287660, y baja `mrr` 0,527377→0,507826 (−0,0195), `ndcg_at_10` 0,392672→0,387005 (−0,0057) y `skill_coverage` 0,814785→0,729869 (−0,0849). La caída de cobertura es por diseño del fixture congelado (skills de oferta solo v1) y motiva la cota 0,60; el run dev real confirmó cobertura 0,7812 (por encima del baseline offline) al indexar skills v2 de `fact_offer_skills`. Se documenta y no se maquilla.

## 3. Phase 2: runs dev acotados y publicación real

### 3.1 Procedimiento y comandos literales

1. `databricks warehouses list --profile vs_code -o json` (antes): `Serverless Starter Warehouse`, `state=STOPPED`, `num_clusters=0`.
2. `databricks bundle validate -t dev --profile vs_code` → `Validation OK!` (rc=0).
3. `databricks bundle deploy -t dev --profile vs_code` → `Updated jobs.elt` (`Files: 50 uploaded`, `Resources: 0 created, 1 changed, 0 deleted, 4 unchanged`, rc=0; job dev `elt` `320947022571947`, `Build_CV_Recommender.timeout_seconds=300`).
4. Para los runs parciales (el arranque del clúster de job consume ~380–412 s y cuenta en el timeout de la tarea), se subió temporalmente `timeout_seconds` de `Build_CV_Recommender` a 900 s en dev y se redeployó (mismo patrón documentado en T-07/T-08/T-13); al terminar se restauró a 300 s y se redeployó dev con verificación `jobs get` → `timeout_seconds=300` (job 1800 s). **`resources/elt.job.yml` sin cambio neto en el repo** (`git diff` vacío).
5. Run 1: `databricks jobs run-now --profile vs_code -o json --json @run.json` con `{"job_id": 320947022571947, "only": ["Build_CV_Recommender"]}`.
6. Run 2 (idempotencia real): mismo comando con `--no-wait`.
7. Verificación: `databricks jobs get-run <job_run_id> -o json`, `databricks jobs get-run-output <task_run_id> -o json`, `databricks experiments get-run <mlflow_run_id> -o json`, `databricks experiments list-artifacts --run-id <mlflow_run_id> -o json`, `databricks tables get job_offers_dev.ops.recommender_runs --profile vs_code -o json`.
8. Descarga saneada del artefacto promovido, `meta.json`, copia pública y `latest` desde el almacén con `azcopy` usando el SAS de entorno (sin exponer el token; URLs y credenciales no se registran) a un directorio temporal local; hashes/tamaños verificados contra la publicación y `read_back`.
9. `python databricks_notebooks/cv_recommender/cli.py validate --config-dir databricks_notebooks/cv_recommender --artifact <promoted_recommender.json> --meta <meta.json>` → `Contrato válido: schema_version=1, artifact_max_bytes=2097152, meta_max_bytes=65536, ops=ops.recommender_runs; 1 fixture(s) o artefacto(s) validado(s).` (rc=0).
10. `python -m databricks_notebooks.cv_recommender.public_artifact_check <promoted_recommender.json> --today 2026-12-20` → `recommender.json válido: model_version=v20261216-dbb00ff0, data_date=2026-12-16, schema_version=1, tamaño=203854 bytes.` (rc=0; fecha inyectada). Con fecha real `--today 2027-01-02` → rc=1, `frescura: ... data_date=2026-12-16 tiene 17 días (máximo 8)` (esperado: snapshot `data_date` 2026-12-16; coincide con la alerta `freshness_stale`; la frescura real corresponde a T-19/T-20).
11. `databricks warehouses list --profile vs_code -o json` (después): `Serverless Starter Warehouse`, `state=STOPPED`, `num_clusters=0` (0 ventanas SQL; los runs usaron solo el clúster de job `tm-lens-job`).

### 3.2 Run 1 — gate `promoted` y publicación real

- **Job run / tarea:** job run `766737102778230`, tarea `Build_CV_Recommender` `313362540046627`, `SUCCESS`; 578,253 s = setup 412 s + ejecución 165 s; notebook `118,388 s`; `git_commit` registrado `6023764e64b502c721dd22bcf04af2cee6e834ba` (HEAD al desplegar; cambios T-17 aún sin commitear); `selected_offers=1000`; `data_date=2026-12-16`; `probe`: `taxonomy_version=v2`, `taxonomy_skill_count=140`, `backend=numpy` 2.1.3, `mlflow` 3.0.1, Spark 4.0.0.
- **Decisión/gate:** `status=published`, `gate_status=promoted`, `threshold_failures=[]`, `regressions=[]`, `reason=null`, `publish_version=publish_v2`, `decided_at=2027-01-02T17:32:25Z`, `previous_version=null`, `champion_promoted=true`.
- **Métricas del run (calibration+validation, nunca `test`):** `recall_at_10=0,460366`, `precision_at_5=0,272131`, `mrr=0,559709`, `ndcg_at_10=0,425466`, `skill_coverage=0,781194`, `unknown_skill_rate=0,065910`, `abstention_accuracy=1,0`, `determinism_ok=true` (todas cumplen `thresholds_v2`: recall ≥0,25, precision ≥0,22, MRR ≥0,40, nDCG ≥0,25, coverage ≥0,60, unknown ≤0,08, abstention ≥0,9, determinism true; también superan el baseline offline `v20261216-7a75e8ec`).
- **MLflow:** experimento `/Shared/talent-market-lens/cv-recommender` (id `4232621197969050`), run `77c1dd6850d24a5ba95ce98967ad6924` `FINISHED`; modelo `job_offers_dev.ops.talent_market_lens_cv_recommender`, versión `5` `READY`, alias `challenger`; `registry_version=5`; `params`: `features_version=v2`, `ranking_version=ranking_v2`, `taxonomy_version=v2`, `thresholds_version=thresholds_v2`, `bank_version=synthetic_cvs_v2`, `model_version=v20261216-dbb00ff0`, `content_sha256=fc5fd11b…f9efb0c395e6bbc35f3a52e5fa11da5` (candidato); `metrics`: las 8 anteriores + `artifact_size_bytes=203856`.
- **Artefacto promovido:** `model_version=v20261216-dbb00ff0`; `taxonomy_version=v2`; `ranking_version=ranking_v2`; `thresholds_version=thresholds_v2`; `model.ranking_weights.version=ranking_v2`; `embedding_dim=4`, `seed=42`; `offer_index=1000`, `skill_vocab=140`; `gate_status=promoted`; `gate_metrics` = métricas numéricas del run; `content_sha256=4ffd771e105bf25c4fb4cf87ea42646b8036c5d2e30973bf47f6566a19fd2eec`; tamaño **203 854 bytes** (≤2 MiB); SHA-256 de bytes **`1b576f3839c1f944f3980a73c40540cd0a52f0d9736746a0b24d85b1a12d42c8`**. `contract.validate_artifact`/`cli.py validate` rc=0.
- **Rutas relativas publicadas:** versionado `gold/recommender_model/v20261216-dbb00ff0/recommender.json`; meta `gold/recommender_model/v20261216-dbb00ff0/meta.json` (712 bytes, SHA-256 `2caba765dd841ed4086045907619afc117c4d38f75086dba6da9e66ed76d7bf5`; 16 claves, `taxonomy_version=v2`, `ranking_version=ranking_v2`, `thresholds_version=thresholds_v2`, `gate_status=promoted`, `artifact_sha256`/`content_sha256`/`size_bytes` coherentes, `metrics` = 7 numéricas del run, `previous_version=null`); copia pública `gold/web_export_dev/recommender.json` **byte a byte idéntica** al versionado (mismo SHA-256 203 854 bytes; `public_matches_version=true`); puntero `gold/recommender_model/latest.json` (480 bytes, SHA-256 `d13a926d…6cf4c3b2a141`, apunta a `v20261216-dbb00ff0`, `gate_status=promoted`, `thresholds_version=thresholds_v2`).
- **Fila ops:** `job_offers_dev.ops.recommender_runs` (tabla `MANAGED`/`DELTA`, 42 columnas; `tables get` ok); resumen del notebook: `monitor.status=ok`, `row_written=true`, `duplicate=false`, `readback.ok=true` (`rows_for_run=1`, `mismatched_columns=[]`), `run_id=766737102778230`, `alert_level=warning`, `alerts=["freshness_stale","metric_regression:precision_at_5","metric_regression:unknown_skill_rate"]`; `drift.detected=true`, `drift.level=warning`, `previous_run_id=455698797338541` (run T-13), `volume_delta_ratio=0.0`, `skill_distribution_tv=0.175483` (`detail=volume_delta=0; skill_tv=0.175483`). `freshness_stale` es esperado (data_date 2026-12-16 frente a 2027-01-02, `data_age_days=17 > 8`; no bloquea el gate); las dos `metric_regression` son la comparación con la fila previa de T-13 (precision 0,36→0,2721; unknown 0,0364→0,0659 por taxonomía v2/banco v2), no frente al campeón (no había campeón); `gate_rejected` y `threshold_failed:*` ausentes. Deriva por distribución de skills warning frente al corpus previo de T-13 (cambios de taxonomía/corpus), volumen sin cambio.
- **Coste run 1:** 578,253 s × 0,75 €/h = **~0,1205 €** (factura real `[NO VERIFICADO]`); coste de fila estimado con duración del build 118,388 s ≈ 0,0247 €.

### 3.3 Run 2 — idempotencia real y segunda fila ops

- **Job run / tarea:** job run `990020623304069`, tarea `158193359850162`, `SUCCESS`; 542,823 s = setup 381 s + ejecución 161 s; notebook `111,603 s`; mismos 1000 ofertas y `data_date=2026-12-16`.
- **Gate/decisión:** `status=published`, `gate_status=promoted`, `threshold_failures=[]`, `regressions=[]`, `publish_version=publish_v2`, `model_version=v20261216-dbb00ff0` (idéntico al run 1), comparado contra campeón `v20261216-dbb00ff0` con tolerancias `publish_v2` (sin regresiones); `champion_version=v20261216-dbb00ff0`, `champion_promoted=true`.
- **Idempotencia de publicación:** `version_created=false`, `public_updated=false`, `latest_updated=false`; `artifact_sha256`/`content_sha256`/`size_bytes` idénticos (1b576f… / 4ffd77… / 203 854); `read_back.public_matches_version=true`. No se creó versión ni se reescribieron copia pública/latest; `MLflow` creó run `4f1551fcf18b4c27a90cd9e8a57b5ef1` y versión `6` con alias `challenger` (mismo contenido/modelo); `meta.json` conserva `previous_version=null` de la versión ya existente.
- **Fila ops (run 2):** `monitor.status=ok`, `row_written=true`, `duplicate=false`, `readback.ok=true` (`rows_for_run=1`), `run_id=990020623304069`, `alert_level=warning`, `alerts=["freshness_stale"]`; `drift.detected=false`, `drift.level=none`, `previous_run_id=766737102778230`, `volume_delta_ratio=0.0`, `skill_distribution_tv=0.0`; `freshness_stale` esperado (17 días > 8); sin regresiones ni alertas de umbral/gate. Confirma deriva no-baseline real y escritura de segunda fila sin duplicar la primera.
- **Coste run 2:** 542,823 s × 0,75 €/h = **~0,1131 €** (factura real `[NO VERIFICADO]`); coste de fila estimado con build 111,603 s ≈ 0,0233 €.

### 3.4 Coste y warehouse

- Coste estimado dev total T-17: (578,253 + 542,823) s × 0,75 €/h = **~0,2336 €** (≈ **0,234 €**), techo ≤0,55 € no superado (margen ~0,316 €); 2 de 3 runs autorizados; factura real `[NO VERIFICADO]`.
- Deploy/validación/lecturas de metadatos/descarga: 0 €. `warehouses list` antes y después: `Serverless Starter Warehouse`, `STOPPED`, `num_clusters=0`; 0 ventanas SQL; sin prod.

## 4. Medición única del split `test` (offline, una sola vez)

- **Artefacto medido:** copia promovida descargada del almacén, SHA-256 `1b576f3839c1f944f3980a73c40540cd0a52f0d9736746a0b24d85b1a12d42c8`, 203 854 bytes (= `meta.json.artifact_sha256` / `size_bytes` / copia pública; `model_version=v20261216-dbb00ff0`).
- **Comando literal (única ejecución):**
  `python databricks_notebooks/cv_recommender/cli.py eval --bank databricks_notebooks/cv_recommender/fixtures/synthetic_cvs_v2 --artifact <ruta al artefacto promovido> --thresholds databricks_notebooks/cv_recommender/config/thresholds_v2.json --split test --diagnostics`
  Resultado: `Evaluación válida: model_version=v20261216-dbb00ff0, data_date=2026-12-16, bank_version=synthetic_cvs_v2, thresholds_version=thresholds_v2, evaluation_version=eval_v2; umbrales no cumplidos (1 fallo(s)).` (rc=0; sin `--require-thresholds`, tal cual el comando oficial).
- **Umbrales:** `unknown_skill_rate=0,080527 > máximo 0,08` (exceso 0,000527, ~0,05 pp); las otras 7 métricas cumplen (`abstention_accuracy=1,0`, `determinism_ok=True`, `mrr=0,48145`, `ndcg_at_10=0,333761`, `precision_at_5=0,272727`, `recall_at_10=0,376094`, `skill_coverage=0,79`). **No se reajustaron configs ni umbrales con este resultado**; `test` medido una sola vez. El exceso mínimo en `unknown_skill_rate` (calibración+validación 0,065910; dev 0,065910) es una observación del split reservado para decisión de la persona (no se hace re-tuning sobre `test`).
- **Consultas:** 74 (66 de banco con señal + 8 holdout); holdout `recall_at_10=0,041813`, `precision_at_5=0,2`, `mrr=0,485862`, `ndcg_at_10=0,156278`, `hidden_skill_recovery_at_5=0,5`, `consultas=8/40`, `descartadas_sin_relevantes=0`, `abstenciones=0`; diagnóstico `consultas=74, banco=66, holdout=8, fallidas=51` (motivos agregados en la salida del comando; sin PII).
- **Segmentos `test` (n e IC bootstrap determinista 95 %; global recall@10=0,376094, precision@5=0,272727, MRR=0,48145, nDCG@10=0,333761):**

| Campo | Valor | n | recall@10 [IC] | precision@5 [IC] | MRR [IC] | nDCG@10 [IC] |
|---|---|---:|---|---|---|---|
| language | bilingual | 23 | 0,369991 [0,268769,0,479679] | 0,321739 [0,243478,0,400000] | 0,450803 [0,325079,0,590737] | 0,338953 [0,256413,0,432080] |
| language | en | 24 | 0,381105 [0,267311,0,511503] | 0,258333 [0,183333,0,341667] | 0,492659 [0,346184,0,645486] | 0,322110 [0,222179,0,432922] |
| language | es | 19 | 0,377151 [0,251859,0,520614] | 0,231579 [0,136842,0,326316] | 0,504391 [0,336685,0,674441] | 0,342193 [0,240619,0,458896] |
| role | Analytics Engineer | 5 | 0,250000 [0,050000,0,450000] | 0,200000 [0,040000,0,360000] | 0,248926 [0,096052,0,400000] | 0,193636 [0,047082,0,340190] |
| role | Data (Other) | 13 | 0,314049 [0,177685,0,455424] | 0,261538 [0,153846,0,369231] | 0,480983 [0,289744,0,691880] | 0,278289 [0,157303,0,406776] |
| role | Data Analyst & BI | 11 | 0,410281 [0,225000,0,583333] | 0,272727 [0,145455,0,400000] | 0,597186 [0,366234,0,818182] | 0,405452 [0,267289,0,546547] |
| role | Data Engineer | 12 | 0,372625 [0,208874,0,561177] | 0,283333 [0,183333,0,383333] | 0,454861 [0,279167,0,652778] | 0,313736 [0,200586,0,438867] |
| role | Data Scientist | 7 | 0,430556 [0,144841,0,746032] | 0,171429 [0,057143,0,285714] | 0,391100 [0,133220,0,676190] | 0,306570 [0,114453,0,544236] |
| role | Machine Learning & AI | 11 | 0,439845 [0,332468,0,553860] | 0,418182 [0,309091,0,527273] | 0,593939 [0,418182,0,780303] | 0,457255 [0,342439,0,564463] |
| role | Other | 7 | 0,378968 [0,188492,0,625000] | 0,200000 [0,057143,0,342857] | 0,425699 [0,160393,0,691837] | 0,291670 [0,148588,0,426072] |
| seniority | Executive | 14 | 0,366171 [0,252480,0,466071] | 0,385714 [0,271429,0,500000] | 0,566667 [0,378571,0,746429] | 0,401006 [0,278838,0,504562] |
| seniority | Junior | 18 | 0,398104 [0,259568,0,548567] | 0,244444 [0,144444,0,344444] | 0,530497 [0,350808,0,717931] | 0,361204 [0,256662,0,473260] |
| seniority | Mid | 18 | 0,341671 [0,213845,0,479237] | 0,255556 [0,177778,0,344444] | 0,386276 [0,261239,0,530093] | 0,273510 [0,184198,0,371072] |
| seniority | Senior | 16 | 0,398741 [0,235298,0,582216] | 0,225000 [0,125000,0,312500] | 0,458780 [0,277711,0,655062] | 0,311831 [0,191098,0,446104] |
| style | ats_compact | 7 | 0,522506 [0,423696,0,635884] | 0,400000 [0,285714,0,514286] | 0,821429 [0,607143,1,000000] | 0,541732 [0,419779,0,660836] |
| style | bullets | 8 | 0,414311 [0,265501,0,619792] | 0,375000 [0,225000,0,525000] | 0,484375 [0,281250,0,718750] | 0,379160 [0,257305,0,491489] |
| style | career_change | 9 | 0,372936 [0,200096,0,580247] | 0,311111 [0,200000,0,422222] | 0,462963 [0,264815,0,688889] | 0,325927 [0,192024,0,470931] |
| style | long | 8 | 0,434028 [0,300694,0,588194] | 0,350000 [0,250000,0,475000] | 0,566667 [0,341667,0,812500] | 0,429858 [0,300520,0,559126] |
| style | mixed | 5 | 0,216667 [0,050000,0,400000] | 0,160000 [0,040000,0,280000] | 0,282259 [0,096052,0,466667] | 0,186190 [0,047082,0,316627] |
| style | multirole | 5 | 0,260000 [0,040000,0,640000] | 0,120000 [0,000000,0,280000] | 0,363810 [0,099048,0,706667] | 0,243161 [0,091546,0,431548] |
| style | negations | 6 | 0,335648 [0,074074,0,666667] | 0,133333 [0,033333,0,266667] | 0,289617 [0,079321,0,583870] | 0,202245 [0,071004,0,325892] |
| style | noisy | 6 | 0,345085 [0,120726,0,625000] | 0,266667 [0,133333,0,400000] | 0,608796 [0,289352,0,916667] | 0,344118 [0,107978,0,622970] |
| style | prose | 5 | 0,375000 [0,133333,0,700000] | 0,160000 [0,000000,0,400000] | 0,295979 [0,079365,0,648571] | 0,233529 [0,082317,0,394614] |
| style | short | 7 | 0,382684 [0,156494,0,654762] | 0,285714 [0,142857,0,457143] | 0,478571 [0,238095,0,738095] | 0,319720 [0,150552,0,516135] |

- **Lectura:** el split reservado confirma la tendencia de calibración/validación (7/8 métricas dentro de `thresholds_v2`, `abstention_accuracy=1,0`, `determinism_ok=true`, `skill_coverage=0,79`, `recall@10=0,376`, `MRR=0,481`, `nDCG@10=0,334`); `unknown_skill_rate` queda 0,000527 por encima de 0,08 (exceso ~0,05 pp). **Decisión de la persona (2027-01-02):** acepta el margen de `unknown_skill_rate` (`0,080527 > 0,08`, +0,05 pp, sin re-tuning sobre `test`) como **desviación/residual documentado** y pide añadir 1–2 tareas al final de la spec (bloque T-21–T-22) para ampliar taxonomía/cobertura de vocabulario y catálogo, sin reajustar contra `test`. No se reajustan configs ni umbrales con este resultado y no se repitió la medición.

## 5. Comprobaciones finales

- `python databricks_notebooks/cv_recommender/cli.py validate --config-dir databricks_notebooks/cv_recommender` → `Contrato válido: schema_version=1, artifact_max_bytes=2097152, meta_max_bytes=65536, ops=ops.recommender_runs; 1 fixture(s) o artefacto(s) validado(s).` (rc=0).
- `python databricks_notebooks/cv_recommender/cli.py convergence --check specs/017-CV-Recommender/convergence.md` → `Matriz de convergencia válida: 17 RF (En curso=6, Pendiente=1, Verde=10).` (rc=0; estados actualizados en `convergence.md`: RF-7 `Verde`, RF-9 y RF-11 `Verde`, RF-17 `En curso` con `[NO VERIFICADO]` acotado).
- `python -m pytest databricks_notebooks/tests/test_cv_recommender_publish.py -q` → **51 passed**; `test_cv_recommender_monitor.py -q` → **39 passed**; `test_cv_recommender_eval.py -q` → **64 passed**; `test_cv_recommender_cli.py -q` → **34 passed**; `test_cv_recommender_site.py -q -k "golden or parity or workflow or privacy or pdf"` → **19 passed**; regresión previa de los 12 `test_cv_recommender_*.py` → **398 passed**; `node --test docs/recommender/tests/engine.test.mjs` → **16 pass / 0 fail** (rc=0). Notebook `cv_recommender_build.ipynb` válido como JSON (`json.loads`, 5 celdas) tras corregir el encabezado.
- `databricks bundle validate -t dev --profile vs_code` → `Validation OK!` (rc=0; `resources/elt.job.yml` restaurado a `timeout_seconds: 300`).
- `databricks warehouses list --profile vs_code -o json` (después) → `Serverless Starter Warehouse`, `STOPPED`, `num_clusters=0`.
- `git diff --check` → rc=0; `git status --short -uall` → solo ficheros esperados de T-17 y `specs/`/`docs/costs.md` (sin `AGENTS.md`, `spec.md`, `plan.md`, `resources/elt.job.yml`, fixtures de datos ni configs v1). `specs/017-CV-Recommender/convergence.md` y `evidence.md` en UTF-8 sin BOM, EOL LF y 0 ocurrencias de signos de interrogación corruptos.
- `python databricks_notebooks/cv_recommender/cli.py calibrate --config-dir databricks_notebooks/cv_recommender --output <tmp>/calibration_report_t17_check.json` → `Calibración válida: grid=calibration_grid_v2b, candidatos=6, splits=calibration+validation, test_medido=false, excluidos=test=100; seleccionado=rerank_hybrid_55 ...`; 104 613 bytes, SHA-256 `4375f223…add5b` = `report_sha256` de la selección (rc=0).

## 6. Residuales y traspasos

- **`test` y `unknown_skill_rate` (2027-01-02) — aceptado como desviación documentada:** medición única con exceso de 0,000527 (0,080527 > 0,08, ~0,05 pp); la persona acepta el margen como residual/desviación documentado y pide añadir 1–2 tareas al final de la spec (T-21–T-22: ampliar taxonomía/alias y cobertura de catálogo sin re-tuning contra `test`); no se reajustan configs/umbrales con `test` y `test` no se vuelve a medir. Responsable: persona/orquestador; diseño en T-21 (solo `calibration`/`validation` + holdout nuevo en T-22).
- **Frescura real y `freshness_stale`:** `data_date=2026-12-16` con fecha 2027-01-02 (17 días > 8) produce `freshness_stale` warning en ambas filas ops y `public_artifact_check` rc=1 sin `--today` (esperado); la frescura real del workflow/Pages y la publicación pública se validan en T-19/T-20 `[NO VERIFICADO]` (responsable: T-19/T-20).
- **Prod:** deploy/run de producción con aprobación explícita, verificación real de alias `champion`/rollback en ADLS/UC y publicación pública → T-19 `[NO VERIFICADO]`.
- **Job completo:** duración total del job semanal con las 11 tareas (solo se ejecutó la tarea parcial) → T-19/T-20 `[NO VERIFICADO]`.
- **Documentación/CI y `AGENTS.md`:** T-18 (README/runbook/costes/CI offline; propuesta de `AGENTS.md` con aprobación) → `[NO VERIFICADO]`; el `docs/recommender/README.md` conserva una frase de transición de defaults v1 que se actualizará en T-18. `[MENOR-3]` de `verifier-T-17.md` ya corregido en T-17 (encabezado del notebook, `evaluate.py:8`, `ranking.py:5`).
- **`probe.skill_catalog_matches_taxonomy=false`:** `dim_skill_list` de gold tiene 95 filas (v1) frente a 140 skills de la taxonomía v2; no bloquea el run (artifact `skill_vocab=140`, cobertura 0,7812); alinear catálogo de gold/UC y taxonomía v3 → **T-21/T-22** (responsable: implementador/orquestador; observación sin acción en T-17).
- **`git_commit` del artefacto:** `6023764e…` (HEAD al desplegar, con cambios T-17 sin commitear); tras el commit atómico de T-17 quedará registrado el commit nuevo en el siguiente run/artefacto; no afecta a la validez del artefacto publicado.
- **Factura real:** coste real DBU/Azure/Account Console `[NO VERIFICADO]`; anotado el estimado (~0,234 €) en `docs/costs.md`.
- **`[INFO-1]` de `verifier-T-17.md` — corregido en T-17:** `publish.build_and_publish` inicializa `state["publish_version"]` desde `thresholds["thresholds_version"]` (`THRESHOLDS_PUBLISH_VERSIONS`, fallback `PUBLISH_VERSION`), de modo que el camino `degraded` por config de publicación inválida con umbrales v1 reporta `publish_v1`; cubierto por aserción en `test_fail_soft_gate_config_error_degrades_before_training` (`test_cv_recommender_publish.py`).
- **`[INFO-2]` de `verifier-T-17.md` — registrado sin cambio:** cotas v2 conservadoras pero no cosméticas (justificadas por cambio de banco v2 realista, IC bootstrap y sensibilidad a corpus dev de 1000 ofertas en §2.2; `precision_at_5`, `unknown_skill_rate`, `abstention_accuracy` y `determinism_ok` no se rebajan). Valorar endurecer `coverage`/`recall`/`nDCG` cuando el corpus del job sea el de referencia → **T-21/T-22** si la calibración v3 lo justifica (responsable: orquestador/persona).
- **`[INFO-3]` de `verifier-T-17.md` — registrado sin cambio de código:** `evaluate._selection_config_errors` ignora `taxonomy_version` solo en `features`; queda acotado porque `features.validate_features_config` (`features_v1↔taxonomy v1`, `features_v2↔taxonomy v2`) y `embedding._check_taxonomy_coherence` rechazan la incoherencia en `cli.py validate`/loaders; opcional añadir test que tampere `taxonomy_version` en `features_v2.json` y espere fallo → **T-18/T-20** (responsable: implementador).
- **`[INFO-4]` de `verifier-T-17.md` — registrado sin cambio:** debilitamientos mínimos ya justificados por el cambio de defaults (`test_cv_recommender_llm.py:810` ancla dinámica `str(rec0["score"])`; `test_cv_recommender_extraction.py:999-1000` comparación de `skill_names` con taxonomía v2 por defecto, anclas v1 cubiertas con `tax` v1).
- **`[INFO-5]` de `verifier-T-17.md` — registrado sin cambio:** compatibilidad banco v2 congelado (`taxonomy_version="v1"`) + taxonomía activa v2 por superconjunto `expected ⊆ extracted` (dirección segura, error si falta esperada; `abstention_accuracy=1,0` y test específico).
- **`[MENOR-2]` de `verifier-T-17.md` — paridad dorada JS con taxonomía v2:** no existe caso dorado/paridad JS end-to-end con artefacto `taxonomy_version="v2"`; lo verificado es paridad exacta core⇄página con configs v2 sobre dorados (taxonomía de fixtures v1) y que el motor JS acepta/valida `taxonomy_version="v2"` en `validateArtifactBasics` derivando `skill_vocab`/`skill_aliases` del artefacto (sin 95/140 fijos); añadir caso dorado/paridad JS con taxonomía v2 → **T-18** (responsable: implementador; offline, factible).

- **`[INFO-6]` e `[INFO-7]` de `verifier-T-17.md` (revisión delta) — registrados:** (INFO-6) el Anexo A.2 lista tokens de `test` solo como diagnóstico; para evitar fuga indirecta, T-21 debe justificar y pre-registrar cada alias/stopword/regla **solo** con `calibration`+`validation` y `real_corpus` (sin citar ni usar los tokens de `test` como motivación) antes de medir (responsable: implementador; T-21/T-22). (INFO-7) el techo parcial condicionado de T-21–T-22 (≤0,30 €/run solo con aprobación) consume margen del techo global **≤2 €**, que prevalece sobre la suma aritmética de techos parciales; el run dev opcional solo se hace con aprobación explícita y si el acumulado sigue ≤2 € (responsable: orquestador/persona).

## Anexo A — Tokens técnicos desconocidos (diagnóstico offline)

- **Fecha:** 2027-01-02. **Alcance:** diagnóstico offline (sin red, sin Databricks, sin Spark/SQL, sin runs ni coste, 0 €); no ejecuta `cli.py eval --split test` ni repite la medición de `test`; lee `fixtures/synthetic_cvs_v2/cvs.jsonl` (banco v2 congelado, datos sintéticos sin PII) con la taxonomía v2 + alias v2 activas (`config/taxonomy_v2.json`/`config/skill_aliases_v2.json`) y los splits del manifiesto (`evaluate.assign_bank_splits`: `split` explícito del manifiesto; 200 calibración, 100 validación, 100 test).
- **Método y unidad:** reproduce exactamente `extract.py:_unknown_stats` (`_CANDIDATE_TOKEN_RE`, normalización `taxonomy.normalize_text` sin acentos y en minúsculas, `_CANDIDATE_STOPWORDS`, redacciones, cobertura por skills seleccionadas y `_looks_technical`) y la agregación de `evaluate.py:2007-2013` (`sum(record["unknown_count"])` / `sum(record["candidate_count"])` sobre los CVs seleccionados). `_unknown_stats` cuenta **conjuntos por CV** (`unknown_count = len(unknowns)`, `candidate_count = len(candidates)`), así que la columna **CVs** = número de CVs del split en que el token aparece en el conjunto de desconocidos y su suma es exactamente `sum(unknown_count)`; **apariciones** = eventos de detección aceptados (informativa, no entra en la métrica).
- **Cuadre:**
  - `calibration` + `validation` (300 CVs): `unknown_count=273`, `candidate_count=4142`, tasa `273/4142 = 0,065910` (coincide con `thresholds_v2.baseline.metrics.unknown_skill_rate` y con la medición dev cal+val `0,065910`); suma de CVs de la tabla = 273; apariciones = 292.
  - `test` (100 CVs): `unknown_count=110`, `candidate_count=1366`, tasa `110/1366 = 0,080527` (coincide con la medición única de `test` `0,080527`, mismos criterios de agregación); suma de CVs = 110; apariciones = 114.
- **Tokens únicos:** 25 en `calibration`+`validation` y 21 en `test`. Como ambos son < 30, la lista completa ordenada por frecuencia (CVs desc, apariciones desc, token asc) **es** el Top 30.

### A.1 `calibration` + `validation` (300 CVs; 273 desconocidos / 4142 candidatos = 0,065910; 25 únicos)

| # | Token normalizado | CVs | Apariciones | Lectura |
|---:|---|---:|---:|---|
| 1 | `ai` | 36 | 36 | Ruido/dominio: sigla en titular («AI and ML specialist»); no mapea a alias de skill |
| 2 | `junior` | 34 | 34 | Ruido: seniority en titular (no está en stopwords) |
| 3 | `responsable` | 19 | 19 | Ruido: rol/título |
| 4 | `mid` | 18 | 36 | Ruido: seniority en titular (2 apariciones en algunos CVs) |
| 5 | `analyst` | 18 | 18 | Ruido: rol/título |
| 6 | `summary` | 18 | 18 | Ruido: sección del CV |
| 7 | `ia` | 17 | 17 | Ruido/dominio: sigla en titular («Especialista en modelos de IA») |
| 8 | `ingeniero` | 15 | 16 | Ruido: rol/título |
| 9 | `analista` | 13 | 13 | Ruido: rol/título |
| 10 | `analytics` | 13 | 13 | Ruido: rol/título («Analytics engineer») |
| 11 | `resumen` | 9 | 9 | Ruido: sección del CV |
| 12 | `cobol` | 8 | 8 | Tecnología legada no incluida en taxonomía v2 (perfiles `career_change`/OOD) |
| 13 | `especialista` | 8 | 8 | Ruido: rol/título |
| 14 | `matlab` | 8 | 8 | Tecnología real no incluida en taxonomía v2 (perfiles `career_change`/OOD) |
| 15 | `delphi` | 6 | 6 | Tecnología legada no incluida en taxonomía v2 (perfiles `career_change`/OOD) |
| 16 | `pascal` | 5 | 5 | Tecnología legada no incluida en taxonomía v2 (perfiles `career_change`/OOD) |
| 17 | `ada` | 4 | 4 | Tecnología legada no incluida en taxonomía v2 (perfiles `career_change`/OOD) |
| 18 | `autocad` | 4 | 4 | Tecnología real no incluida en taxonomía v2 (perfiles `career_change`/OOD) |
| 19 | `perl` | 4 | 4 | Tecnología legada no incluida en taxonomía v2 (perfiles `career_change`/OOD) |
| 20 | `fortran` | 3 | 3 | Tecnología legada no incluida en taxonomía v2 (perfiles `career_change`/OOD) |
| 21 | `lisp` | 3 | 3 | Tecnología legada no incluida en taxonomía v2 (perfiles `career_change`/OOD) |
| 22 | `prolog` | 3 | 3 | Tecnología legada no incluida en taxonomía v2 (perfiles `career_change`/OOD) |
| 23 | `rpg` | 3 | 3 | Tecnología legada no incluida en taxonomía v2 (perfiles `career_change`/OOD) |
| 24 | `cientifico` | 2 | 2 | Ruido: rol/título («Cientifico de datos») |
| 25 | `haskell` | 2 | 2 | Tecnología legada no incluida en taxonomía v2 (perfiles `career_change`/OOD) |

**Lectura (cal+val):** 220/273 desconocidos (80,6 %) son ruido léxico de rol/seniority/sección/siglas (`ai`, `ia`, `junior`, `mid`, `analyst`, `summary`, `ingeniero`, `analista`, `analytics`, `resumen`, `responsable`, `especialista`, `cientifico`), y 53/273 (19,4 %) son tecnologías reales o legadas ausentes de la taxonomía (`cobol`, `matlab`, `delphi`, `pascal`, `ada`, `autocad`, `perl`, `fortran`, `lisp`, `prolog`, `rpg`, `haskell`) que aparecen en perfiles `career_change`/OOD con formación no técnica (no relevantes por diseño). Las skills esperadas de los CVs con señal quedan cubiertas (`expected ⊆ extracted`); los desconocidos son tokens fuera de la taxonomía.

### A.2 `test` (100 CVs; 110 desconocidos / 1366 candidatos = 0,080527; 21 únicos)

| # | Token normalizado | CVs | Apariciones | Lectura |
|---:|---|---:|---:|---|
| 1 | `ingeniero` | 17 | 17 | Ruido: rol/título |
| 2 | `analista` | 16 | 16 | Ruido: rol/título |
| 3 | `ai` | 12 | 12 | Ruido/dominio: sigla en titular |
| 4 | `ia` | 10 | 10 | Ruido/dominio: sigla en titular |
| 5 | `resumen` | 9 | 9 | Ruido: sección del CV |
| 6 | `especialista` | 8 | 8 | Ruido: rol/título |
| 7 | `mid` | 5 | 9 | Ruido: seniority en titular |
| 8 | `executive` | 4 | 4 | Ruido: seniority en titular |
| 9 | `junior` | 4 | 4 | Ruido: seniority en titular |
| 10 | `senior` | 4 | 4 | Ruido: seniority en titular |
| 11 | `cobol` | 3 | 3 | Tecnología legada no incluida en taxonomía v2 |
| 12 | `delphi` | 3 | 3 | Tecnología legada no incluida en taxonomía v2 |
| 13 | `matlab` | 3 | 3 | Tecnología real no incluida en taxonomía v2 |
| 14 | `rpg` | 3 | 3 | Tecnología legada no incluida en taxonomía v2 |
| 15 | `ada` | 2 | 2 | Tecnología legada no incluida en taxonomía v2 |
| 16 | `pascal` | 2 | 2 | Tecnología legada no incluida en taxonomía v2 |
| 17 | `analytics` | 1 | 1 | Ruido: rol/título |
| 18 | `cientifico` | 1 | 1 | Ruido: rol/título |
| 19 | `fortran` | 1 | 1 | Tecnología legada no incluida en taxonomía v2 |
| 20 | `perl` | 1 | 1 | Tecnología legada no incluida en taxonomía v2 |
| 21 | `responsable` | 1 | 1 | Ruido: rol/título |

**Lectura (test):** 92/110 (83,6 %) ruido y 18/110 (16,4 %) tecnologías ausentes; mismo patrón que cal+val.

> **Nota de uso:** los tokens de `test` se listan **solo como diagnóstico informativo**. Si se quiere mantener `test` como split reservado, **no** deben usarse para ajustar/ampliar la taxonomía ni fijar umbrales; el diseño de T-21/T-22 debe partir de `calibration`/`validation` (y de un holdout nuevo si se quiere medir mejora). Cualquier cambio de taxonomía/alias v3 se justificará con calibración/validación y se medirá una sola vez en el holdout nuevo (T-22), nunca reajustando contra el `test` ya medido.
