# Verificación independiente — T-16 (paridad exacta de la página pública, fixtures dorados y artefactos)

- **Fecha:** 2027-01-02
- **Worktree/rama:** `talent-market-lens-017`, rama `spec/017-cv-recommender`, base `04897e3`; cambios de T-16 sin commitear (`git status --short -uall`).
- **Alcance revisado:** T-16 (`specs/017-CV-Recommender/tasks.md:639-662`), mapa tarea→RF (`tasks.md:94`), bloque C2 (`tasks.md:455-461`), dependencias (`tasks.md:792-793`), RF-2/5/6/7/13/17 (`spec.md:179-231,291-300,336-363`), `plan.md` §2.2–§2.4 (`:81-199`), decisión 7 (`:355-363`), riesgos (`:290-310`), `evidence/t15-ranking-improvement.md:225-252,611-615`, `verifier-T-15.md`, `docs/constitution.md` y `AGENTS.md`.
- **Restricciones respetadas:** solo lectura y ejecución local offline (sin red, sin Databricks CLI, sin Spark/SQL, sin warehouse); no se modificó código, configs, tests, fixtures, docs ni evidencia; solo se escribió este informe y ficheros temporales fuera del repo. No se hizo commit, staging ni push.
- **Split `test`:** no se inspeccionó el contenido de ningún caso individual del split `test`; la comprobación se hizo por código, manifiesto (solo metadatos `split`) y tests.

## Veredicto

**PASA** — 0 `BLOQUEANTE`, 0 `MAYOR`, **1 `MENOR`** (corregible en una línea o registrable antes del commit) y 3 `INFO` (más 1 residual preexistente de T-11).

Todas las comprobaciones obligatorias están en verde y las he ejecutado yo mismo: filtro oficial de sitio (`19 passed`, rc=0), `node --test` (`16/16`, rc=0), `test_cv_recommender_contract.py` (`44 passed`, rc=0), regresión uno por comando de los 12 `test_cv_recommender_*.py` (**387 passed**, rc=0 en los 12), `cli.py validate` (rc=0), `cli.py convergence --check` (rc=0, 17 RF), `public_artifact_check` sobre `artifact_fixture.json` y `fixtures/valid/recommender.json` con `--today 2026-12-20` (rc=0; sin `--today` falla por frescura como se espera), regeneración byte a byte de `golden.json` y `artifact_fixture.json` con dos semillas distintas (SHA-256 idénticos a la evidencia; árbol sin cambios) y `git diff --check` (rc=0). Alcance limpio, contrato público sin PII/texto libre, `test` intacto y matriz de convergencia sin inflar estados. El único `MENOR` es una aserción tautológica en el test Node de rollback y una frase de evidencia algo más fuerte que lo que ese assert comprueba (el orden v1↔v2 sí coincide: lo verifiqué aparte).

## Criterio por criterio (puntos 1–9)

### 1. Alcance prohibido — **CUMPLE**
- `git diff --name-only` solo devuelve 18 ficheros de T-16 (motor JS, configs espejo JS, README, test Node, generador/golden, `artifact_fixture.json`, `fixtures/valid/*`, 5 tests Python, `docs/costs.md`, `tasks.md`, `convergence.md`, `evidence.md`) y `git status -uall` añade 2 nuevos esperados (`generate_artifact_fixture.py`, `evidence/t16-parity.md`).
- Sin cambios en `AGENTS.md`, `spec.md`, `plan.md`, `resources/elt.job.yml`, `.github/workflows/dashboard.yml`, `.gitattributes`, configs `*_v1`, `fixtures/synthetic_cvs_v2/`, `fixtures/real_corpus/`. Sin `thresholds_v2`, gate, ops ni split `test` (T-17).
- Defaults Python v1 intactos: `features/retrieval/ranking/training` `get_default_*` siguen en v1 (`features.py:210`, `retrieval.py:174`, `ranking.py:230`, `training.py:142`); no se tocó el notebook ni el job; grep de `*_v2` en módulos solo aparece en loaders/validadores ya existentes de T-15.

### 2. Split `test` del banco v2 — **CUMPLE**
- `generate_golden.py:67` `BANK_V2_ALLOWED_SPLITS = ("calibration","validation")`; `:71-85` muestra fija de 13 ids; `:297-349` valida `split == "test" or split not in allowed` → error antes de decodificar, hace `contract.loads_strict` solo de la línea cuyo sufijo exacto es `"id":"<case_id>"}` (formato real de `cvs.jsonl`, comprobado: cada línea termina en `"id":"cv2-XXXX"}`) y exige cobertura de idiomas/estilos/seniority/roles/tipos.
- Manifiesto verificado: los 13 ids son 6 `calibration` (`cv2-0001,0003,0006,0007,0010,0014`) + 7 `validation` (`cv2-0282,0287,0292,0295,0297,0299,0300`); total banco 200/100/100.
- `golden.json` sin `"split":"test"` ni ids `test`; splits presentes solo `calibration`/`validation`. Tanto Node (`engine.test.mjs:322-411`) como Python (`test_cv_recommender_site.py:695-776`) contrastan `split` contra el manifiesto y prohíben `test`.

### 3. Paridad exacta Python⇄JS — **CUMPLE**
- `engine_config.js:33-116`: espejos `retrieval_v1`, `rerank_v1`, `salary_v1`, `retrieval_v2`, `rerank_v2`; `rerank_v2` con `hybrid 0.55 / skills_matched 0.18 / skills_missing -0.10 / role 0.10 / seniority 0.06 / location 0.04 / salary 0.03 / freshness 0.04` (`:81-101`) y `retrieval_v2` = valores v1 con versión v2 (`:71-79`). El test Node compara `deepStrictEqual` con los 5 JSON de `config/` y pasa (`engine.test.mjs:118-148`). `features_v2`/`ranking_v2` viven en el artefacto (`model.bm25`, `model.embeddings`, `model.ranking_weights`), comprobado en `engine.test.mjs:150-164`.
- `rrf` y `weighted_sum` implementados en `engine.js:749-868` (rama `rrf` con `rrf_k` y normalización; `weighted_sum` con componentes BM25/coseno) y cubiertos por dorados exactos (`rrf_top3` con `retrieval_v1` y `rrf_v2_top3` con `retrieval_v2`); `skill_weighting` distinto de `uniform` se rechaza (`:756-758`) antes de usar el config, y `fusion_method` desconocido también (`:752-755`); documentado en `engine_config.js:22-27`, `engine.js:203-210` y `README.md:17-18,36-40`. Sin dependencias nuevas ni cajas negras (solo stdlib/`pypdf` del core y `node:test` local).
- Paridad comprobada por ejecución real: 19 txt + 7 PDFs + PII + 8 escenarios + 13 banco v2 + 2 rollback v1 comparados byte/estructura con el core Python (deep equality de extracción e informe), y `node --test` 16/16 pass.

### 4. Selección de versión y rollback — **CUMPLE**
- `engine.js:180-198` `validateArtifactBasics` acepta solo versiones de `ENGINE_CONFIG.ranking_versions`; `:213-227` `resolveEngineConfigs` selecciona por `artifact.ranking_version` (modelo desnudo → v1; override `options.rankingVersion`; versión desconocida → error en español). `retrieve`/`rerank`/`buildReport` usan los configs seleccionados y respetan overrides explícitos (`:749-758`, `:1073-1075`, `:1274-1276`, `:1300-1311`).
- Rollback: casos `v1_compat` clonan el artefacto a `ranking_v1` y `model.ranking_weights.version=ranking_v1`; generador (`generate_golden.py:128-134,466-484`) y test Node (`engine.test.mjs:413-464`) verifican paridad exacta con v1, que `rerank_v2` cambia puntuaciones y que extracción/orden se mantienen (orden verificado aparte por mí con el core: idéntico en los 2 casos; ver MENOR-1). Test de rechazo de versión desconocida y de `idf`/`fusion_method` inválido (`engine.test.mjs:467-497`).
- Python sigue v1 por defecto y v2 explícito: `get_default_*` v1; loaders con versión explícita; `convergence`/`cli.py validate` rc=0; documentado en `README.md:33-40` y `evidence/t16-parity.md:36-69`.

### 5. Contrato público, privacidad y evidencia — **CUMPLE**
- Escaneo propio de `golden.json`, `artifact_fixture.json`, `fixtures/valid/{recommender,meta}.json`: sin claves `description_clean`/`title`/`company_name`/`job_url`, sin marcadores PII sintéticos (`alex.sample@example.invalid`, `+34 600 000 000`, `12345678Z`, `Alex Sample`, `SYNTHETIC INTERNAL TEXT`, `MUST NOT BE INDEXED`), sin emails, sin rutas absolutas ni secretos. `golden.json` conserva solo URLs `https://example.invalid/offers/...`.
- Tamaños y hashes reproducidos literalmente: `golden.json` 470 288 B SHA-256 `090df1a581674617f090620bb5fb20c54aca587984b575ccfc413b199b19dd5a`; `artifact_fixture.json` 21 234 B SHA-256 `deefbee55b235eba9fc0107db931ec43945a96c3d1ea712435b0ff473a9d994b`, `content_sha256` `8aba1020637f0569ae6d2e4a194ec7e8933a99be4f4e4a91dd129f0abdfbadd6` (coincide con `contract.content_hash`); `fixtures/valid/recommender.json` 3 201 B SHA-256 `eb1d2cff9ef66bef3cf5a5205eba41a1b2ff5d5bf9858cd0f1411b60bf3c0225`, `content_sha256` `e3382ee79fb8879d4b97141eb7dec6fbf04ac37d6cd8da1eaf298a8151d07d9a`; `meta.json` 709 B, `artifact_sha256`/`size_bytes`/`content_sha256` coherentes.
- `contract.validate_artifact` = `[]` para ambos artefactos (con `today=2026-12-20`); `contract.validate_pair` = `[]` para `fixtures/valid`; `public_artifact_check` rc=0 (21 234 B y 3 201 B, ≤ 2 MiB); sin `--today` falla rc=1 por frescura (17 días > 8), esperado y anotado en evidencia (`:159-164`).
- `evidence/t16-parity.md` saneada (sin PII, secretos, rutas absolutas ni tokens), con comandos y resultados que reproducen lo medido; el único matiz es la frase de "orden se mantienen" (MENOR-1).

### 6. Fixtures v1 y ajustes de tests — **CUMPLE**
- Diff estructural de `artifact_fixture.json` frente a `HEAD`: solo cambian `ranking_version` (`ranking_v1`→`ranking_v2`), `model.ranking_weights.version` (idem) y `content_sha256`; `model` reconstruido es idéntico en resto de claves/valores; 21 234 B (mismo tamaño), metadata sintética (`model_version`, `data_date`, `thresholds_version`, `gate_status`, `gate_metrics`) intacta. Generador nuevo determinista (`generate_artifact_fixture.py:41-65`) con `features_v2`+`ranking_v2` y backend puro.
- Ajustes mínimos y no cosméticos: `test_cv_recommender_cli.py:409` espera `ranking_v2` del fixture; `test_cv_recommender_retrieval.py:1302,1695` idem; `test_cv_recommender_mlflow.py:273-278` normaliza solo la etiqueta `ranking_weights.version` (los pesos numéricos son iguales porque `features_v2`/`ranking_v2` solo cambian la versión, comprobado); `test_cv_recommender_contract.py:1221-1232` mantiene la propiedad "el contrato no fija versiones" usando ahora una copia legacy `ranking_v1` re-firmada y añade aserción explícita de `ranking_v2`. Sin asserts eliminados ni relajados; recuentos cli 31, contract 44, mlflow 17, retrieval 39 (iguales que antes).

### 7. Calidad de tests — **CUMPLE con MENOR-1**
- `engine.test.mjs`: 16 tests reales (sin `assert True`, stubs ni `TODO`), cubren espejo v1/v2, parámetros v2 embebidos, paridad 13 casos v2 con cobertura y sin `test`, rollback v1, rechazos de versión/`idf`/`fusion_method`, override explícito, determinismo entre instancias y escaneo de privacidad del golden (`:667-685`).
- `test_cv_recommender_site.py`: 19 tests (18 previos + 1 nuevo), filtro oficial ejecuta los 19; incluye generador reproducible y spot-checks contra el core (`:492-594`), escenarios 8 (`:595-663`), banco v2 y v1 compat (`:695-776`), allowlist/privacidad (`:778-810`), EOL/`-text` (`:216-284`), workflow (`:155-214`) y paridad Node (`:835-868`). No son tautológicos salvo la aserción de orden de `engine.test.mjs:443-447` (MENOR-1).

### 8. Documentación y spec — **CUMPLE**
- `tasks.md:639` T-16 marcada `[x]`; resto de tareas T-17+ siguen `[ ]`.
- `convergence.md:63` (RF-13) y `:67` (RF-17) actualizadas con bloque T-16; RF-17 sigue `En curso` con `[NO VERIFICADO]` acotado (configs v2 activas en job, `thresholds_v2`/gate `promoted`, medición única de `test`, taxonomía v2/`unknown_skill_rate`, frescura → T-17/T-19); `convergence --check` rc=0 (`En curso=8, Pendiente=1, Verde=8`, mismos estados que antes de T-16); historial `:670` coherente.
- `docs/costs.md:788` fila T-16 con **0 €** offline y `factura real [NO VERIFICADO], no aplica`.
- `evidence.md:28` añade índice T-16 en estado "Pendiente de verificación independiente (implementador)" (correcto antes de esta verificación).

### 9. EOL/CRLF y `git diff --check` — **CUMPLE**
- `git diff --check` rc=0 (solo avisos informativos `LF will be replaced by CRLF` del repo con `core.autocrlf=true`, sin errores de espacios).
- Ficheros nuevos y modificados revisados en LF, sin `\r\n` ni BOM: `generate_artifact_fixture.py` (79 LF, 0 CRLF), `evidence/t16-parity.md` (201 LF, 0 CRLF), `generate_golden.py`, `engine.js`, `engine_config.js`, `engine.test.mjs`; test `test_workflow_gitattributes_protect_hashed_fixtures_eol` en verde (incluye `golden.json`, `artifact_fixture.json` y fixtures hasheados). Residual preexistente de T-11: `fixtures/valid/recommender.json` sin regla `-text` en `.gitattributes` (ya anotado en `evidence/t16-parity.md:199-200`; no es regresión de T-16).

## Hallazgos

| Severidad | Ubicación | Evidencia | Corrección sugerida |
|---|---|---|---|
| **MENOR-1** | `docs/recommender/tests/engine.test.mjs:443-447` (y `specs/017-CV-Recommender/evidence/t16-parity.md:55-59`) | El assert compara `result.report.recommendations.map(job_id)` con `entry.report...`, pero `result.report` ya se comprobó igual a `entry.report` en `:432`; es tautológico y no compara el orden v1 (`result`) con el v2 (`current.report`), aunque la evidencia afirma "que extracción/orden se mantienen". Verifiqué aparte con el core que el orden v1 y v2 sí coincide en los 2 casos (`cv-ae-en.txt`: `[synth-offer-12, 06, 14, 04, 11]`; `cv-de-es.txt`: `[01, 02, 14, 11, 12]`). | Comparar `result.report.recommendations.map(i => i.job_id)` con `current.report.recommendations.map(i => i.job_id)` (y mantener el `deepStrictEqual` contra el golden), o ajustar la frase de la evidencia; cambio de una línea antes del commit. |
| **INFO-1** | `docs/recommender/engine.js:193-198,213-227` | El motor valida que `ranking_version` sea conocida, pero no exige que `model.ranking_weights.version == artifact.ranking_version` (el generador sí lo exige en `generate_golden.py:359-360`). Un artefacto incoherente (p. ej. rollback manual cambiando solo `ranking_version`) se aceptaría en silencio; no afecta a los artefactos y fixtures actuales, que son coherentes. | Opcional: comprobar la coherencia de etiqueta en `validateArtifactBasics`/`modelTables` o documentar que el contrato no la exige (Python tampoco la exige). |
| **INFO-2** | `specs/017-CV-Recommender/convergence.md:67` | Doble `;` antes de `**T-16 (2027-01-02):**` (`... [NO VERIFICADO]); `; **T-16`) en la fila RF-17. | Limpieza cosmética. |
| **INFO-3** | `docs/recommender/engine.js:213-227` vs `databricks_notebooks/cv_recommender/report.py:74-164` / `cli.py` | Estado transitorio documentado: con artefacto `ranking_v2`, el motor JS usa v2 por selección del artefacto, pero el camino Python por defecto sigue en v1 (`test_cv_recommender_retrieval.py:1302-1304` reporta `ranking_version=ranking_v2` con `retrieval_v1`/`rerank_v1`). Los dorados usan configs v2 explícitos en Python, así que la paridad del core es exacta; CLI/job con el mismo artefacto v2 no coincidirán con la página hasta que T-17 active v2 en Python. | Correcto para T-16 (documentado en `README.md:33-40` y `evidence/t16-parity.md:60-65`); asegurar la activación/alineación en T-17. |

## Comandos ejecutados (offline; rc y salidas)

| Comando | Resultado literal |
|---|---|
| `python -m pytest databricks_notebooks/tests/test_cv_recommender_site.py -q -k "golden or parity or workflow or privacy or pdf"` | `19 passed in 4.99s` (rc=0) |
| `node --test docs/recommender/tests/engine.test.mjs` | `tests 16 / pass 16 / fail 0 / cancelled 0 / skipped 0 / todo 0`, `duration_ms 1455.2508` (rc=0; Node v24.15.0; avisos de `@napi-rs/canvas`/`DOMMatrix` no bloqueantes de `pdf.js`) |
| `python -m pytest databricks_notebooks/tests/test_cv_recommender_contract.py -q` | `44 passed in 1.92s` (rc=0) |
| Regresión uno por comando de los 12 `databricks_notebooks/tests/test_cv_recommender_*.py` (`python -m pytest <fichero> -q`) | cli 31, contract 44, corpus 15, eval 60, extraction 28, features 30, llm 18, mlflow 17, monitor 38, publish 48, retrieval 39, site 19 → **387 passed**; rc=0 en los 12 |
| `python databricks_notebooks/cv_recommender/cli.py validate --config-dir databricks_notebooks/cv_recommender` | `Contrato válido: schema_version=1, artifact_max_bytes=2097152, meta_max_bytes=65536, ops=ops.recommender_runs; 1 fixture(s) o artefacto(s) validado(s).` (rc=0) |
| `python databricks_notebooks/cv_recommender/cli.py convergence --check specs/017-CV-Recommender/convergence.md` | `Matriz de convergencia válida: 17 RF (En curso=8, Pendiente=1, Verde=8).` (rc=0) |
| `python -m databricks_notebooks.cv_recommender.public_artifact_check databricks_notebooks/cv_recommender/fixtures/synthetic_cvs/artifact_fixture.json --today 2026-12-20` | `recommender.json válido: model_version=v20261216-1a2b3c4d, data_date=2026-12-16, schema_version=1, tamaño=21234 bytes.` (rc=0) |
| `python -m databricks_notebooks.cv_recommender.public_artifact_check databricks_notebooks/cv_recommender/fixtures/valid/recommender.json --today 2026-12-20` | `recommender.json válido: model_version=v20261216-1a2b3c4d, data_date=2026-12-16, schema_version=1, tamaño=3201 bytes.` (rc=0) |
| `python -m databricks_notebooks.cv_recommender.public_artifact_check databricks_notebooks/cv_recommender/fixtures/valid/recommender.json` (sin `--today`, informativo) | rc=1: `frescura: recommender.json está caducado: data_date=2026-12-16 tiene 17 días (máximo 8)` (esperado con fecha real 2027-01-02; la frescura real se valida en T-17/T-19) |
| Regeneración `generate_golden.py` con `PYTHONHASHSEED=0` y `=12345` | rc=0 ambas; `golden escrito: golden.json (470288 bytes; 19 txt + 7 pdf + 1 pii + 8 scenarios + 13 bank_v2 + 2 v1_compat)`; bytes idénticos en ambas y al árbol; SHA-256 `090df1a581674617f090620bb5fb20c54aca587984b575ccfc413b199b19dd5a` |
| Regeneración `generate_artifact_fixture.py` con `PYTHONHASHSEED=0` y `=987654321` | rc=0 ambas; `artefacto fixture escrito: artifact_fixture.json (21234 bytes; ranking_version=ranking_v2)`; bytes idénticos en ambas y al árbol; SHA-256 `deefbee55b235eba9fc0107db931ec43945a96c3d1ea712435b0ff473a9d994b` |
| `contract.validate_artifact` / `contract.validate_pair` / `contract.content_hash` (script offline) | `[]` / `[]` / `True` para ambos artefactos; hashes de `meta.json` coherentes (3201 B) |
| `git diff --check` | rc=0 (solo avisos `LF will be replaced by CRLF` de stderr) |
| `git status --short -uall` | 18 modificados + 2 nuevos esperados (`generate_artifact_fixture.py`, `evidence/t16-parity.md`); tras esta verificación se añade solo este `verifier-T-16.md` |

## Cambios de los que debo enterarme

- **Selección de configs en JS:** el motor ya no usa constantes fijas `ENGINE_CONFIG.retrieval/rerank/salary`; elige `retrieval_v1+rerank_v1+salary_v1` o `retrieval_v2+rerank_v2+salary_v1` según `artifact.ranking_version`, con `model` desnudo → v1, `options.rankingVersion` como override y overrides `retrievalConfig`/`rerankConfig`/`salaryConfig` con prioridad. `ENGINE_CONFIG.expected.ranking_version` desaparece y se sustituye por `configsForRankingVersion`.
- **Rechazos explícitos nuevos en JS:** `fusion_method` distinto de `weighted_sum`/`rrf` y `skill_weighting` distinto de `uniform` (`idf` no implementado y no activo) lanzan error en español en lugar de divergir en silencio.
- **Golden v2:** `GOLDEN_VERSION` sube a `site_golden_v2`; `config_selection`, `bank_v2_cases` (13, solo `calibration`/`validation`) y `v1_compat_cases` (2) son bloques nuevos; 8 escenarios con `rrf_v2_top3`. `golden.json` v1 solo queda en el historial git (rollback: regenerar con el generador anterior).
- **Fixture de artefacto v2:** `artifact_fixture.json` y `fixtures/valid/recommender.json`/`meta.json` pasan a `ranking_v2` (mismo tamaño y metadata sintética); los tests Python que usan el fixture v2 sin configs explícitas siguen ejecutando el camino por defecto v1 (por eso `test_cv_recommender_retrieval.py` afirma `ranking_v2` + `retrieval_v1`/`rerank_v1`), y `test_cv_recommender_mlflow.py` normaliza solo la etiqueta `ranking_weights.version` al comparar con el entrenamiento v1.
- **Nuevo generador determinista** `fixtures/synthetic_cvs/generate_artifact_fixture.py` (stdlib + core, backend puro, bytes canónicos) que reconstruye el fixture desde `fixtures/offers/synthetic_offers.json` y `features_v2`+`ranking_v2`.
- **Transición a T-17 (INFO-3):** Python/CLI siguen en v1 por defecto; con un artefacto v2 la página ya usa v2 mientras la CLI todavía no. La activación de v2 en job/CLI, `thresholds_v2`, gate `promoted` y medición única de `test` quedan para T-17.

## Fallos y riesgos

**Hechos verificados**
- Todos los comandos obligatorios y la regresión de los 12 ficheros pasan (387 tests); el filtro de sitio ejecuta los 19 tests; Node 16/16.
- Reproducción literal de tamaños y SHA-256 de `golden.json`, `artifact_fixture.json`, `fixtures/valid/recommender.json` y `meta.json`; generadores idempotentes byte a byte con semillas distintas y árbol de trabajo sin cambios.
- Evidencia saneada (sin PII, secretos ni rutas absolutas); artefactos públicos sin claves prohibidas, texto libre, PII ni `test`; `public_artifact_check` y `cli.py validate` en verde.
- `tasks.md`, `convergence.md`, `evidence.md` y `docs/costs.md` coherentes; estados de convergencia sin inflar; RF-17 mantiene `[NO VERIFICADO]` acotado.

**Riesgos / suposiciones**
- `MENOR-1`: el test Node no comprueba realmente el orden v1↔v2 (tautología); el orden coincide hoy según mi comprobación con el core, pero un cambio futuro de `rerank_v2` que alterase el orden no lo detectaría ese assert.
- `INFO-1`: un artefacto incoherente entre `ranking_version` y `model.ranking_weights.version` no se rechaza en JS (tampoco en Python).
- `INFO-3`: hasta T-17, CLI Python (v1 por defecto) y página (selección por artefacto) no son paritarios operativamente con el mismo artefacto v2; la paridad exigida en T-16 (core con configs equivalentes ⇄ JS) sí está verificada.
- Los tiempos de regeneración de la evidencia (1,421/1,254 s y 0,654/0,716 s) son dependientes del host; no los re-medí con cronómetro, solo la reproducibilidad byte a byte y rc=0 (no material).

## Qué no se pudo comprobar (`[NO VERIFICADO]`)

- Tiempos exactos de regeneración de la evidencia (dependientes de host); no se re-tomaron, solo la salida byte-idéntica y rc=0.
- Activación de configs v2 en el job/CLI dev, `thresholds_v2`, gate `promoted`, ritmo/fila ops, medición única del split `test` con el artefacto promovido y taxonomía v2/`unknown_skill_rate` real → **T-17** `[NO VERIFICADO]`.
- Frescura real del artefacto de dev, artefacto real publicado, `fact_offers.parquet` real de Spark, despliegue Pages/CSP y PDFs reales → **T-19/T-20** `[NO VERIFICADO]`.
- No se probó en otro SO/Python/Node distinto del entorno local (Windows, Python 3.11.9, Node v24.15.0).
- No se inspeccionó ningún caso individual del split `test` (por regla); la garantía se basa en el filtro de código, el manifiesto y los tests.

## Residuales

- **MENOR-1** (este informe): corregir la aserción tautológica en `docs/recommender/tests/engine.test.mjs:443-447` o ajustar la frase de `evidence/t16-parity.md:55-59`; responsable: implementador/orquestador antes del commit de T-16.
- **INFO-1** y **INFO-2**: mejoras opcionales de robustez/cosmética; responsable: orquestador (pueden quedar registradas para T-17/T-18).
- **INFO-3**: activación/alineación de v2 en Python/CLI/job; responsable: T-17.
- **Residual preexistente T-11**: `.gitattributes` sin `fixtures/valid/recommender.json -text` (ya anotado en `evidence/t16-parity.md:199-200`); responsable: T-18/T-20.
## Delta final (2027-01-02) — correcciones tras `verifier-T-16.md`

- **Alcance revisado:** cambios del implementador en `docs/recommender/tests/engine.test.mjs:443-447` (MENOR-1), `specs/017-CV-Recommender/convergence.md:67` (INFO-2) y `specs/017-CV-Recommender/evidence/t16-parity.md` (§2 `:54-61`, §8 `:204-214`, INFO-1/INFO-3 como residuales). Sin cambios en código de producción, configs ni fixtures (`git status --short -uall` igual que en la ronda previa más este informe).
- **Estado de hallazgos:**
  - **MENOR-1 — CERRADO.** `engine.test.mjs:443-447` compara ahora `result.report.recommendations.map(job_id)` (v1) con `current.report.recommendations.map(job_id)` (v2) con mensaje explícito (`el orden de job_id en v1 y v2 debe coincidir`). Ya no es tautológico: `current` es una invocación independiente con `ranking_v2` (artefacto v2), mientras `result` usa el artefacto clonado a `ranking_v1`; el orden v1↔v2 se compara de verdad (coincide en los 2 casos). La evidencia §2 es coherente con el assert.
  - **INFO-2 — CERRADO.** `convergence.md:67` separa T-15 y T-16 con un único `; **T-16 (2027-01-02):**`; sin dobles signos; `convergence --check` rc=0 (17 RF, estados sin cambio).
  - **INFO-1 — REGISTRADO como residual** (responsable: orquestador; mejora futura a valorar en T-17/T-18). `evidence/t16-parity.md:204-209` documenta la decisión de contrato y que ambos artefactos actuales son coherentes.
  - **INFO-3 — REGISTRADO como residual** (responsable: orquestador / T-17). `evidence/t16-parity.md:210-214` documenta la transición y que la alineación operativa CLI/job⇄página con el mismo artefacto v2 corresponde a T-17.
  - **Residual preexistente T-11** (`fixtures/valid/recommender.json` sin `-text`): sin cambios (T-18/T-20).
- **Comandos re-ejecutados:**
  - `node --test docs/recommender/tests/engine.test.mjs` → `tests 16 / pass 16 / fail 0 / cancelled 0 / skipped 0 / todo 0`, `duration_ms 1570.1086`, rc=0.
  - `python -m pytest databricks_notebooks/tests/test_cv_recommender_site.py -q -k "golden or parity or workflow or privacy or pdf"` → `19 passed in 4.81s`, rc=0.
  - `python -m pytest databricks_notebooks/tests/test_cv_recommender_contract.py -q` → `44 passed in 1.61s`, rc=0.
  - `git diff --check` → rc=0.
  - Extra: `python databricks_notebooks/cv_recommender/cli.py convergence --check specs/017-CV-Recommender/convergence.md` → `Matriz de convergencia válida: 17 RF (En curso=8, Pendiente=1, Verde=8).`, rc=0. EOL: `engine.test.mjs` 0 CRLF / 711 LF; `evidence/t16-parity.md` 0 CRLF y sin BOM.
- **Dictamen final del delta: PASA** — 0 `BLOQUEANTE`, 0 `MAYOR`, 0 `MENOR` abiertos; INFO-1/INFO-3 registrados con responsable y tarea; INFO-2 cerrado. T-16 queda apta para commit atómico.
