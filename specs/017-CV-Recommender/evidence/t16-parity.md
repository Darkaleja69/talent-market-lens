# T-16 — Paridad exacta de la página pública, fixtures dorados y artefactos

Fecha: 2027-01-02. Coste: **0 €** (trabajo offline; sin red, sin Spark/SQL,
sin Databricks CLI, sin warehouse, sin runs ni prod; 0 ventanas SQL). Sin PII,
secretos ni rutas absolutas en esta evidencia.

## 1. Alcance y ficheros

- `docs/recommender/engine_config.js`: espejo de `retrieval_v1`, `rerank_v1`,
  `salary_v1`, `retrieval_v2` y `rerank_v2`; mapa `ranking_versions` y
  `configsForRankingVersion`; selección de versión documentada.
- `docs/recommender/engine.js`: `resolveEngineConfigs` (selección por
  `ranking_version` del artefacto, v1 para modelo sin metadatos, override
  explícito), `validateArtifactBasics` acepta `ranking_v1`/`ranking_v2`,
  `retrieve`/`rerank`/`buildReport` usan los configs seleccionados (con
  overrides explícitos `retrievalConfig`/`rerankConfig`/`salaryConfig`),
  rechazo explícito de `fusion_method` desconocido y de
  `skill_weighting != "uniform"`.
- `docs/recommender/tests/engine.test.mjs`: paridad v1 y v2, muestra del banco
  v2, rollback v1, rechazos, determinismo y privacidad del golden.
- `docs/recommender/README.md`: selección/rollback, soporte del motor y
  fixtures regenerados.
- `databricks_notebooks/cv_recommender/fixtures/site_golden/generate_golden.py`
  y `golden.json` (`site_golden_v2`).
- `databricks_notebooks/cv_recommender/fixtures/synthetic_cvs/generate_artifact_fixture.py`
  (nuevo generador determinista) y `artifact_fixture.json` regenerado.
- `databricks_notebooks/cv_recommender/fixtures/valid/recommender.json` y
  `meta.json` regenerados con la versión v2.
- `databricks_notebooks/tests/test_cv_recommender_site.py` (ampliado) y ajustes
  mínimos en `test_cv_recommender_cli.py`, `test_cv_recommender_contract.py`,
  `test_cv_recommender_mlflow.py` y `test_cv_recommender_retrieval.py`.
- Sin cambios en `config/contract_v1.json`, `.github/workflows/dashboard.yml`,
  `resources/elt.job.yml`, `get_default_*` (siguen en v1),
  `thresholds_v2`/gate ni el banco v2 congelado.

## 2. Selección de versión de configs y rollback

| `ranking_version` del artefacto | retrieval | rerank | salary |
|---|---|---|---|
| `ranking_v1` | `retrieval_v1` | `rerank_v1` | `salary_v1` |
| `ranking_v2` | `retrieval_v2` | `rerank_v2` | `salary_v1` |

- **Motor JS:** `ENGINE_CONFIG` expone `retrieval_v1`/`rerank_v1`/`salary_v1`
  y `retrieval_v2`/`rerank_v2` (más alias `retrieval`/`rerank`/`salary` = v1),
  más `ranking_versions`. `resolveEngineConfigs` selecciona el juego por
  `artifact.ranking_version` cuando el artefacto es completo; un `model` sin
  metadatos mantiene el default v1; `options.rankingVersion` permite override
  explícito y los overrides `retrievalConfig`/`rerankConfig`/`salaryConfig`
  siguen ganando. `validateArtifactBasics` y `resolveEngineConfigs` rechazan
  versiones desconocidas. Los parámetros de `features_v2`/`ranking_v2` usados
  por el motor viven en el artefacto (`model.bm25`, `model.embeddings`,
  `model.ranking_weights`); `engine_config.js` solo espeja los configs que el
  motor consume como constantes (retrieval/rerank/salary).
- **Rollback:** publicar un artefacto con `ranking_version="ranking_v1"`
  devuelve la página a v1 sin tocar código. Los `v1_compat_cases` del golden
  clonan el artefacto a `ranking_v1` y comprueban paridad exacta con el core
  Python usando `retrieval_v1`/`rerank_v1`, que las puntuaciones de `rerank_v2`
  cambian y que el orden de `job_id` en v1 y v2 coincide (comprobación directa
  v1↔v2 en los 2 casos, además del `deepStrictEqual` con el golden). Los tests
  Node también verifican la selección por artefacto completo vs modelo desnudo
  vs override.
- **Camino Python:** `get_default_features/retrieval/rerank/ranking` siguen en
  v1; v2 se selecciona de forma explícita por parámetro (`load_*_config(..., "v2")`,
  `get_rank_config("ranking_v2")`) o por `--retrieval-config`/`--rerank-config`
  en CLI. El generador de dorados pasa explícitamente los configs v2
  seleccionados por la `ranking_version` del artefacto (misma regla que el
  motor JS). Los defaults del job/CLI no cambian en T-16 (activación en T-17).
- **Soporte del motor JS:** `fusion_method` `weighted_sum` y `rrf` (ambos
  cubiertos en dorados); `skill_weighting` solo `uniform` (valor activo de
  `retrieval_v2.json`); `idf` no está implementado en JS y se rechaza con
  error en vez de divergir en silencio.

## 3. Fixtures dorados (`site_golden_v2`)

- `GOLDEN_VERSION` sube a `site_golden_v2` (contrato de dorados versionado):
  añade `config_selection`, `bank_v2_cases` y `v1_compat_cases`, y amplía
  escenarios a 8 (`rrf_v2_top3` con `retrieval_v2` + `rrf`, además de
  `rrf_top3` con `retrieval_v1`). El test de sitio acepta la versión vigente
  `site_golden_v2`; el `golden.json` v1 queda en el historial git. Rollback
  del golden: regenerar con el generador de la revisión anterior.
- Conteos: 19 casos `.txt`, 7 PDFs de la matriz T-10, 1 PII sintético,
  1 caso PII, 8 escenarios, **13 casos del banco v2** y **2 casos v1 compat**.
- Muestra banco v2 (solo `calibration`/`validation`, nunca `test`):
  `cv2-0001, cv2-0003, cv2-0006, cv2-0007, cv2-0010, cv2-0014, cv2-0282,
  cv2-0287, cv2-0292, cv2-0295, cv2-0297, cv2-0299, cv2-0300` (6 calibración
  + 7 validación). Cobertura verificada por el generador y los tests: idiomas
  `es`/`en`/`bilingual`, 10 estilos (incluidos `career_change`, `multirole`,
  `negations`, `noisy`), seniority `Junior`/`Mid`/`Senior`/`Executive`/null,
  7 roles + null, tipos `signal`/`ood`/`no_signal` y abstención esperada. El
  generador rechaza cualquier id `test`, filtra por `split` permitido y solo
  decodifica las líneas JSONL seleccionadas por sufijo exacto de `id`; el test
  Node comprueba además `split` contra el manifiesto y que nunca sea `test`.
- `golden.json`: **470 288 bytes**, SHA-256
  `090df1a581674617f090620bb5fb20c54aca587984b575ccfc413b199b19dd5a`.
- Regeneración reproducible (dos ejecuciones con `PYTHONHASHSEED` distinto
  0/12345): byte a byte idénticas, **1,421 s** y **1,254 s**, mismo SHA-256.

## 4. Fixtures regenerados y ajustes mínimos de tests

- `fixtures/synthetic_cvs/artifact_fixture.json`: regenerado desde
  `fixtures/offers/synthetic_offers.json` con `features_v2` + `ranking_v2`
  (backend puro, bytes canónicos). Cambios: `ranking_version` `ranking_v1` →
  `ranking_v2` y `model.ranking_weights.version` `ranking_v1` → `ranking_v2`;
  resto de metadatos sintéticos estable (`model_version=v20261216-1a2b3c4d`,
  `data_date=2026-12-16`, `thresholds_version=thresholds_v1`, `gate_metrics`,
  etc.) y mismo tamaño **21 234 bytes** (≤ 2 MiB). `content_sha256` nuevo
  `8aba1020637f0569ae6d2e4a194ec7e8933a99be4f4e4a91dd129f0abdfbadd6`; SHA-256
  del fichero `deefbee55b235eba9fc0107db931ec43945a96c3d1ea712435b0ff473a9d994b`.
  Regeneración reproducible (semillas 0/987654321): byte a byte idéntica,
  **0,654 s** y **0,716 s**. `contract.validate_artifact` = `[]`,
  `public_artifact_check` rc=0 (con fecha de referencia inyectada
  `2026-12-20`), sin `description_clean`, texto libre, PII ni secretos.
- `fixtures/valid/recommender.json` + `meta.json`: `ranking_version` y
  `meta.ranking_version` pasan a `ranking_v2`, se añade
  `model.ranking_weights.version="ranking_v2"`, `content_sha256` nuevo
  `e3382ee79fb8879d4b97141eb7dec6fbf04ac37d6cd8da1eaf298a8151d07d9a`,
  `artifact_sha256` `eb1d2cff9ef66bef3cf5a5205eba41a1b2ff5d5bf9858cd0f1411b60bf3c0225`
  y `size_bytes=3201` (meta 709 bytes). `contract.validate_pair` = `[]` con
  fecha inyectada; `public_artifact_check` rc=0 (tamaño 3 201 bytes).
- Ajustes mínimos justificados por el cambio de versión del fixture (sin
  relajar aserciones): `test_cv_recommender_cli.py` (`model info` espera
  `ranking_version=ranking_v2`); `test_cv_recommender_retrieval.py` (dos
  expectativas de `ranking_version` del artefacto); `test_cv_recommender_mlflow.py`
  (compara el modelo de entrenamiento v1 con el fixture v2 normalizando solo la
  etiqueta `ranking_weights.version`); `test_cv_recommender_contract.py` (el
  caso de versión no fijada usa ahora una copia legacy `ranking_v1`); y
  `test_cv_recommender_site.py` (golden v2, escenarios 8, banco v2 y v1
  compat). Mismos recuentos previos en cli/contract/mlflow/retrieval; site pasa
  de 18 a 19 tests.

## 5. Tests nuevos/ampliados

- `docs/recommender/tests/engine.test.mjs` (12 → **16 tests**): espejo de
  configs v1/v2, parámetros v2 embebidos en el artefacto, paridad de la
  muestra v2 (13 casos) con cobertura y sin `test`, rollback v1, rechazo de
  versión desconocida y de `skill_weighting="idf"`/`fusion_method` inválido,
  determinismo entre instancias y escaneo de privacidad del `golden.json`.
- `databricks_notebooks/tests/test_cv_recommender_site.py` (18 → **19
  tests**): generador reproducible v2, selección v2 y casos v1 compat,
  escenarios 8, banco v2 (cobertura, splits, paridad de hashes/reportes),
  integridad EOL/LF y workflow/privacidad existentes sin cambios de contrato.

## 6. Comprobaciones literales

1. `python -m pytest databricks_notebooks/tests/test_cv_recommender_site.py -q -k "golden or parity or workflow or privacy or pdf"`
   → `19 passed in 4.95s`, rc=0.
2. `node --test docs/recommender/tests/engine.test.mjs`
   → tests 16 / pass 16 / fail 0 / skipped 0, rc=0.
3. `python -m pytest databricks_notebooks/tests/test_cv_recommender_contract.py -q`
   → `44 passed in 1.84s`, rc=0.
4. Regresión uno por comando de los 12 ficheros
   `databricks_notebooks/tests/test_cv_recommender_*.py` (cada uno con
   `python -m pytest <fichero> -q`): cli 31, contract 44, corpus 15, eval 60,
   extraction 28, features 30, llm 18, mlflow 17, monitor 38, publish 48,
   retrieval 39, site 19 → **387 passed** (386 previos + 1 nuevo de site);
   todos rc=0.
5. `python databricks_notebooks/cv_recommender/cli.py validate --config-dir databricks_notebooks/cv_recommender`
   → `Contrato válido: schema_version=1, artifact_max_bytes=2097152, meta_max_bytes=65536, ops=ops.recommender_runs; 1 fixture(s) o artefacto(s) validado(s).`, rc=0.
6. `python databricks_notebooks/cv_recommender/cli.py convergence --check specs/017-CV-Recommender/convergence.md`
   → `Matriz de convergencia válida: 17 RF (En curso=8, Pendiente=1, Verde=8).`, rc=0.
7. `python -m databricks_notebooks.cv_recommender.public_artifact_check databricks_notebooks/cv_recommender/fixtures/synthetic_cvs/artifact_fixture.json --today 2026-12-20`
   → `recommender.json válido: model_version=v20261216-1a2b3c4d, data_date=2026-12-16, schema_version=1, tamaño=21234 bytes.`, rc=0
   (≤ 2 MiB). Equivalente sobre `fixtures/valid/recommender.json`: `tamaño=3201 bytes`, rc=0.
   La fecha se inyecta porque el fixture sintético es del `2026-12-16` y a
   fecha real de ejecución supera la ventana de frescura de 8 días; la frescura
   del artefacto real se valida en T-17/T-19.
8. Regeneración reproducible (ver §3 y §4): `golden.json`
   `090df1a5…dd5a` (470 288 bytes; 1,421 s y 1,254 s) y
   `artifact_fixture.json` `deefbee5…994b` (21 234 bytes; 0,654 s y 0,716 s),
   ambas byte a byte idénticas en dos ejecuciones con semilla distinta.
9. `git diff --check` → rc=0 sin errores; `git status --short -uall` solo
   ficheros esperados de T-16.

## 7. Privacidad y contrato

- Artefacto público: 21 234 bytes (≤ 2 MiB), allowlist/denylist intactas,
  `contract.validate_artifact` y `public_artifact_check` sin hallazgos, sin
  `description_clean`, `title`/`company_name`/`job_url`, PII, secretos ni
  rutas locales. `golden.json` escaneado por Python y Node sin marcadores PII
  ni de texto interno; los fragmentos de extracción son de CVs sintéticos.
- `.github/workflows/dashboard.yml` no cambia: el contrato del artefacto y las
  rutas públicas no cambian (solo `ranking_version`/`ranking_weights.version`
  pasan a v2, que el validador ya acepta como cadena).
- Datos en inglés, mensajes de error al usuario en español; 0 dependencias
  nuevas (stdlib + `pypdf` ya aprobado para PDFs; `node --test` es local).

## 8. `[NO VERIFICADO]` y traspasos

- Configs v2 activas en el job/notebook dev (`features_v2`/`ranking_v2`/
  `retrieval_v2`/`rerank_v2`), `thresholds_v2`, gate `promoted`, fila ops y
  publicación real → **T-17** `[NO VERIFICADO]`.
- Medición única del split `test` con el artefacto promovido → **T-17**
  `[NO VERIFICADO]`.
- Taxonomía v2 activada y reducción real de `unknown_skill_rate` → **T-17**
  `[NO VERIFICADO]`.
- Frescura real y frescura/despliegue en producción (Pages/CSP, artefacto real
  publicado, `fact_offers.parquet` real de Spark, PDFs reales/OCR) →
  **T-19/T-20** `[NO VERIFICADO]`.
- CI de tests offline, runbook, `AGENTS.md` y propuesta de documentación
  operativa → **T-18** `[NO VERIFICADO]`.
- Residual preexistente: `fixtures/valid/recommender.json` sin regla `-text`
  en `.gitattributes` (INFO de T-11) sigue fuera del alcance de T-16; el
  generador de dorados usa `synthetic_cvs_v2` congelado sin tocar su banco.
- **INFO-1 (decisión de contrato documentada / residual → T-17/T-18):** el
  contrato no exige que `model.ranking_weights.version` coincida con
  `artifact.ranking_version` (ni en Python ni en JS); el generador de dorados
  sí lo comprueba en los fixtures y ambos artefactos actuales son coherentes.
  Un artefacto incoherente se aceptaría en silencio; reforzarlo en
  `validateArtifactBasics`/contrato queda como mejora opcional.
- **INFO-3 (transición → T-17):** con un artefacto `ranking_v2` el motor JS
  usa v2 por selección del artefacto y el camino Python/CLI sigue en v1 por
  defecto; los dorados usan configs v2 explícitos en Python (paridad exacta
  core⇄JS). La alineación operativa CLI/job⇄página con el mismo artefacto v2
  corresponde a T-17.
