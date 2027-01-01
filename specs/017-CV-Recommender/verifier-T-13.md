# Verificación independiente — T-13 (spec 017)

- **Tarea:** T-13 — Diagnóstico de calidad, evaluación realista y auditoría del corpus real.
- **Spec:** `specs/017-CV-Recommender/` (RF-17, RF-5, RF-7, RF-9, RF-12, RF-16).
- **Worktree / rama / HEAD:** `talent-market-lens-017`, `spec/017-cv-recommender`, `03abcd7` + cambios sin commitear.
- **Verificador:** agente `verifier` independiente, contexto fresco, sin red, sin modificar código ni hacer commit/push.
- **Fecha:** 2027-01-01.

## Veredicto final (ronda 2)

**PASA** — los 6 hallazgos de la ronda 1 están cerrados y el delta se ha re-verificado en contexto local. **Procede el commit atómico de T-13** (con el estado actual del árbol, incluidos `profiles.jsonl`, `manifest.json`, `.gitignore` y `corpus_audit.py`; sin nuevos runs de Databricks). Detalle en la sección «Ronda 2 — re-verificación del delta» al final.

## Veredicto ronda 1 (histórico)

**NO PASA** — no procedía el commit atómico tal como estaba el árbol en la ronda 1.

Bloqueante principal: el fixture requerido `databricks_notebooks/cv_recommender/fixtures/real_corpus/profiles.jsonl` está **ignorado por Git** (`.gitignore:36` `*.jsonl`). Un `git add` normal no lo incluiría, `manifest.json` quedaría versionado apuntando a un fichero ausente y `test_real_corpus_fixture_is_pseudonymized_and_scans_clean` fallaría en un checkout limpio. Corregido ese punto (y el hallazgo MAYOR de evidencia/tests), el resto de la tarea es coherente y los tests pasan.

## Alcance verificado

Se revisó únicamente el diff de T-13 y sus ficheros nuevos:

- Modificados: `.gitattributes`, `databricks_notebooks/cv_recommender/{cli.py,config/contract_v1.json,convergence.py,evaluate.py,retrieval.py,schema.py}`, `databricks_notebooks/cv_recommender_build.ipynb`, `databricks_notebooks/tests/{fixtures/cv_recommender/convergence_green.md,fixtures/cv_recommender/convergence_pending.md,test_cv_recommender_contract.py,test_cv_recommender_eval.py,test_cv_recommender_mlflow.py}`, `docs/costs.md`, `specs/017-CV-Recommender/{tasks.md,convergence.md,evidence.md}`.
- Nuevos (sin trackear): `databricks_notebooks/cv_recommender/corpus_audit.py`, `databricks_notebooks/cv_recommender/fixtures/real_corpus/manifest.json` (y `profiles.jsonl`, **ignorado**), `specs/017-CV-Recommender/evidence/t13-quality-eval.md`.

## Comandos ejecutados y resultado

| Comando | Resultado |
|---|---|
| `python -m pytest databricks_notebooks/tests/test_cv_recommender_eval.py -q -k "real or diagnostics or split or leakage or bank"` | **23 passed, 20 deselected** (21,94 s), rc=0. Coincide con la evidencia. |
| `python -m pytest databricks_notebooks/tests/test_cv_recommender_eval.py -q` | **43 passed** (48,27 s), rc=0. |
| `python -m pytest databricks_notebooks/tests/test_cv_recommender_contract.py -q` | **42 passed** (1,69 s), rc=0. |
| Regresión 11 `test_cv_recommender_*.py`, uno por comando | **337 passed**: cli 26, contract 42, extraction 27, features 25, llm 18, mlflow 17, monitor 38, publish 47, retrieval 36, site 18, eval 43. Coincide con la cifra reportada (321 previos + 16). |
| `python databricks_notebooks/cv_recommender/cli.py validate --config-dir databricks_notebooks/cv_recommender` | rc=0; `Contrato válido: schema_version=1, artifact_max_bytes=2097152, meta_max_bytes=65536, ops=ops.recommender_runs; 1 fixture(s) o artefacto(s) validado(s).` |
| `python databricks_notebooks/cv_recommender/cli.py convergence --check specs/017-CV-Recommender/convergence.md` | rc=0; `Matriz de convergencia válida: 17 RF (En curso=8, Pendiente=1, Verde=8).` |
| `python databricks_notebooks/cv_recommender/cli.py eval --bank databricks_notebooks/cv_recommender/fixtures/synthetic_cvs --artifact databricks_notebooks/cv_recommender/fixtures/synthetic_cvs/artifact_fixture.json --split validation --diagnostics` | rc=0; salida literal idéntica a la sección 7 de `evidence/t13-quality-eval.md` (`evaluation_version=eval_v2`, 14 consultas = 5 banco + 9 holdout, métricas, holdout sin fuga, diagnóstico y segmentos con IC, 4 fallos por consulta). |
| `git diff --check` | rc=0, sin errores de espacios. |
| `git status --short` / `git diff --name-only` | Solo los ficheros esperados; no aparecen `spec.md`, `plan.md`, `docs/recommender/`, workflows, `AGENTS.md` ni `resources/elt.job.yml`. Bajo `config/` solo cambia `contract_v1.json`. No existe `fixtures/synthetic_cvs_v2`. |
| `git add --dry-run -- databricks_notebooks/cv_recommender/fixtures/real_corpus/ ...` | Solo lista `corpus_audit.py`, `manifest.json` y `evidence/t13-quality-eval.md`; **no lista `profiles.jsonl`**. |
| `git check-ignore -v .../real_corpus/profiles.jsonl` / `git status --ignored` | `.gitignore:36:*.jsonl`; estado `!! .../profiles.jsonl`. |

Comprobaciones de datos y saneado (locales, lectura):

- `manifest.json`: 4 048 bytes; `profiles.jsonl`: 131 991 bytes, 600 perfiles, SHA-256 `0A4149DC…D47AA2` = `0a4149dc7b16b11e019c429f2d1885318c7504910d4ceec48b5b040df1d47aa2` del manifiesto; `profiles_bytes` y `profiles` coherentes.
- Campos de los 600 perfiles = allowlist exacta (`country`, `job_id`, `role_category`, `salary_max_eur`, `salary_min_eur`, `seniority`, `skills`, `work_mode`); ids `real-0001`…`real-0600`; sin títulos, empresa, URL, descripción ni texto libre.
- `features.scan_forbidden_content` sobre el manifiesto y sobre **los 600 perfiles** completos: `[]` en ambos. Sin `@`, URLs, rutas absolutas, `abfss://`, tokens ni `description_clean` en evidencia nueva, fixture, `corpus_audit.py` ni en el notebook.
- Agregados de la evidencia internamente coherentes: 38 863 ofertas (sumas de rol/país/seniority/modalidad = 38 863), 38 071/63 664 catalogados → tasa desconocidas 0,402001; 11 432/38 863 = 0,294162; 23/1 024 = 0,022461; 23/2 000 = 0,011500; distribución del fixture suma 600 en los 4 campos; 211/600 = 0,351667.
- Coste aritméticamente consistente: 511,099 + 575,371 = 1 086,470 s × 0,75 €/h ≈ 0,2263 € ≤ 0,30 € (techo T-13) y ≤ 0,85 € (bloque C2).

## Revisión del diff y criterios

### 1. Auditoría del corpus real — CUMPLE salvo versionado del fixture (BLOQUEANTE)

- `evidence/t13-quality-eval.md` contiene comandos y resultados, agregados sobre `fact_offers` completo (no solo la muestra 1000/2000), distribuciones, cobertura de skills/salario, tasa de skills desconocidas, descartes incluidos los 23/2000 por `job_id` de 9 dígitos, diagnóstico de runs #1/#2 (con `[NO VERIFICADO]` donde no hay dato persistido), coste anotado en `docs/costs.md:785`, límites y traspasos a T-14–T-18.
- `corpus_audit.py` es stdlib, offline; `build_audit_report` solo agrega contadores/etiquetas saneadas; `sample_real_profiles`/`build_fixture` deterministas, estratificados por `(role_category, country, seniority)`, ids sintéticos y sin id original; `profiles_to_jsonl` canónico LF.
- `manifest.json` y `profiles.jsonl` cumplen tamaño (~132 KB < 500 KB), 600 perfiles (500–1000), hash y allowlist. **Pero `profiles.jsonl` no se versiona** (hallazgo B-1).
- Warehouses `STOPPED` antes/después, 0 ventanas SQL, sin prod y factura real: **[NO VERIFICADO]** (requiere red/credenciales; no ejecutado).

### 2. Eval v2 — CUMPLE

- Fuga del holdout: `evaluate.py:1337-1742` excluye el origen del índice (`index = profiles != origin`) y `test_eval_leakage_holdout_origin_is_never_indexed` (`test_cv_recommender_eval.py:1573`) demuestra que con el origen indexado queda 1.º y excluido nunca aparece; además `origin_in_ranking is False` en todos los registros. Métricas de holdout separadas en `holdout_metrics` y no mezcladas con las métricas del gate.
- Camino real: `rank_query` (`evaluate.py:1086`) y `_evaluate_once` usan `retrieval.retrieve` + `ranking.rerank` con `resolve_retrieval_config`/`resolve_rerank_config`/`resolve_salary_config` y `backend="pure"`; test comparativo exacto contra la llamada directa (`test_cv_recommender_eval.py:1864`). No queda el ranker simplificado (`rank_offers`/`_ModelContext` ausentes; test lo comprueba).
- Splits: `assign_bank_splits` (`evaluate.py:709`) determinista por digest SHA-256, estratificado por `signal`/`negative`, sin solapamiento (cada `case_id` → un split), respeta `split` explícito del manifest; `assign_holdout_split` determinista; 7/6/6 y 5/5/5 de señal; filtro `--split` repetible.
- Segmentos/bootstrap: `bootstrap_ci` (`evaluate.py:760`) con RNG local sembrado (`BOOTSTRAP_SEED` + etiqueta), 1000 réplicas, IC 95 %, determinista; `segment_metrics` por `language`/`role`/`seniority`/`style` con `n`; validado por esquema.
- Diagnóstico: bloque `diagnostics` con `queries`, `failure_counts`, `relevant_total`, `relevant_by_role` (grade1/grade2), `relevant_by_country`, `first_relevant_rank`, cobertura, abstención y `failure_reason`; CLI `--diagnostics` lo resume; sin `--diagnostics` el reporte no lo incluye.
- Banco: campos opcionales `split`, `style`, `expected_seniority`, `years_experience`, `preferences` validados y llevados a la `CvQuery` real; `retrieval.eligible_offers` aplica los mismos filtros duros. Tests específicos presentes.
- Compatibilidad: `build_report` mantiene las 8 claves v1; claves opcionales `evaluation_version`/`holdout_metrics`/`segment_metrics`/`diagnostics` validadas en `schema.py`; `test_eval_real_report_v1_compatibility_and_optional_blocks` cubre ambos caminos.
- CLI: `--split` (append), `--segment` (extra coherente con el filtrado por segmento pedido), `--diagnostics`; se mantienen `--bank/--artifact/--require-thresholds/--report/--thresholds`.
- **Actualización de los 28 tests v1:** legítima y no debilitante. Los cambios sustituyen las expectativas del evaluador antiguo (métricas con holdout mezclado y fuga) por valores deterministas de `eval_v2` fijados con `pytest.approx(..., abs=1e-6)` (`EVAL_V2_METRICS`/`EVAL_V2_HOLDOUT_METRICS`), y endurecen la parte de fuga: eliminan las aserciones que premiaban el auto-ranking del origen y añaden `origin_excluded`, `origin_in_ranking is False`, separación de métricas y `test_eval_leakage_*`. `test_threshold_cli_eval_returns_one_when_thresholds_fail` y `test_thresholds_*` siguen verificando umbrales y rc. `test_cv_recommender_eval.py:1235` sigue bloqueando disco/red/import de numpy. No se eliminaron tests ni se relajaron umbrales.
- No se tocaron `thresholds_v1.json`, `retrieval_v1.json`, `rerank_v1.json`, `ranking_v1.json`, `salary_v1.json` ni `fixtures/synthetic_cvs/` (git diff vacío; umbrales leídos = los de T-05). No existe banco v2. Los 15 tests nuevos son offline y tienen palabra clave del filtro oficial (o `holdout`, del filtro RF-7).

### 3. Registro RF-17 — CUMPLE

- `convergence.py:7` `DEFAULT_REQUIRED_RFS = range(1, 18)`.
- `config/contract_v1.json:247` añade `RF-17` a `required_rfs`.
- Fixtures de convergencia con fila RF-17; `test_cv_recommender_contract.py:941` comprueba la obligatoriedad y detección de ausencia de RF-17; tests de contadores actualizados a 17.
- `cli.py convergence --check` rc=0 e informa de **17 RF**; `cli.py validate` rc=0.

### 4. Evidencia, límites y alcance — CUMPLE salvo hallazgos documentados

- En `specs/` solo se modifican `tasks.md` (T-13 marcada `[x]`), `convergence.md` (RF-7 actualizado, RF-17 en `En curso` con `[NO VERIFICADO]`), `evidence.md` y `evidence/t13-quality-eval.md` (nuevo).
- No se tocan `spec.md`, `plan.md`, `docs/recommender/`, workflows, `AGENTS.md` ni `resources/elt.job.yml`.
- `.gitattributes:23` añade `real_corpus/* -text` (correcto para preservar bytes/hash en Windows, aunque hoy solo protegería `manifest.json` al estar `profiles.jsonl` ignorado).
- Notebook `cv_recommender_build.ipynb`: el flujo de entrenamiento/gate/publicación/ops no cambia; `max_offers` por defecto sigue en 1000; la auditoría lee el snapshot estructurado completo (`fact_offers`/`fact_offer_skills`, sin `description_clean`), es fail-soft, escribe en `gold/cv_recommender_audit/<data_date>/` y en `summary.audit`; el `print` final omite `audit.files` y `dbutils.notebook.exit` los conserva. El cuerpo de `_trainer` (`cv_recommender_build.ipynb:936-939`) tiene 2 asignaciones + `return` y los helpers de auditoría están fuera; sin `spark.sql(`/`%sql` en las celdas de código.
- Tests 11 ficheros `test_cv_recommender_*.py` en verde (337) y `git diff --check` rc=0.

## Hallazgos del diff

- **BLOQUEANTE — `databricks_notebooks/cv_recommender/fixtures/real_corpus/profiles.jsonl` (ignorado por `.gitignore:36`) —** `git check-ignore -v` devuelve `.gitignore:36:*.jsonl`; `git status --short --ignored` lo muestra como `!!`; `git add --dry-run -- .../real_corpus/` solo añade `manifest.json`. El test `test_cv_recommender_eval.py:2432` hace `(directory / manifest["profiles_file"]).read_bytes()` (con `manifest.json:172` `"profiles_file": "profiles.jsonl"`), así que en un clon limpio fallará con fichero inexistente y el fixture exigido por T-13 no quedará versionado. **Acción:** añadir excepción en `.gitignore` (p. ej. `!databricks_notebooks/cv_recommender/fixtures/real_corpus/profiles.jsonl`) o usar `git add -f`, y verificar con `git ls-files`/`git status` que `profiles.jsonl` entra en el commit atómico con sus 131 991 bytes y hash `0a4149dc…`.
- **MAYOR — `specs/017-CV-Recommender/evidence/t13-quality-eval.md:266-267`, `evidence.md:25`, `convergence.md:541` —** la evidencia y la matriz afirman que el bug de `_trainer` se corrigió «con test de estructura del notebook (AST: cuerpo de `_trainer` = 2 asignaciones + `return`; helpers al nivel de `_run_build`; …)». Ese test **no existe** en `databricks_notebooks/tests/` (no hay ningún test que parsee el AST del notebook; `test_cv_recommender_publish.py:1342-1369` y `test_cv_recommender_monitor.py:1143-1234` solo comprueban strings/compilación de celdas y ya existían). El arreglo del notebook es correcto hoy (verificado por inspección en `cv_recommender_build.ipynb:936-939` y helpers posteriores), pero la salvaguarda declarada contra la regresión que costó el run 1 no está. **Acción:** añadir el test AST o corregir la afirmación en evidencia/convergencia.
- **MENOR — `databricks_notebooks/cv_recommender/corpus_audit.py:337` —** `_sanitize_run` sanea el `run_id` de MLflow con `safe_label`, que descarta cadenas con 9+ dígitos consecutivos; el `run_id` de `ops_runs` sí usa `_safe_identifier` (`:358-359`). Un `run_id` de MLflow con una racha de 9 dígitos se perdería pese a existir `_safe_identifier`; unificar y cubrir ambos casos en el test.
- **MENOR — `databricks_notebooks/cv_recommender/evaluate.py:1646-1647` y `:1718-1719` —** `leakage_free` y `origin_excluded` se emiten como constantes `True` en `holdout_metrics`; la exclusión real es estructural y el test sí verifica `origin_in_ranking is False`, pero el reporte no podría reflejar una regresión futura. Calcularlos a partir de `holdout_records`.
- **MENOR — `databricks_notebooks/tests/test_cv_recommender_eval.py:2458` —** el test de privacidad del fixture escanea con `scan_forbidden_content` solo los primeros 25 perfiles; verifiqué manualmente los 600 (0 hallazgos), pero conviene escanear todos (coste despreciable).
- **INFO — `specs/017-CV-Recommender/evidence/t13-quality-eval.md:7,21` —** se anuncia «1 run dev acotado» y la tabla §4.1 registra 2 ejecuciones parciales (run 1 degradado por bug, run 2 real); el total ~0,226 € sí queda dentro del techo de 0,30 € y está documentado, pero conviene ajustar la redacción.
- **INFO — `specs/017-CV-Recommender/evidence.md:25` —** la fila de evidencia declara «**PASA** (pendiente de verificación independiente del `verifier`)» antes de esta verificación; debería actualizarse al resultado real tras corregir los hallazgos.

## Cambios de los que debo enterarme

- **Cambio de semántica de las métricas del gate:** en `eval_v2` las métricas etiquetadas (`metrics`) se calculan solo sobre consultas de banco con señal y el holdout deja de mezclarse; los valores del fixture cambian (recall 0,983333→0,966667, nDCG 0,944933→0,896947, skill_coverage 0,880952→0,827586, etc.). `thresholds_v1` y su línea base T-05 quedan congelados (sin tocar), por lo que futuros gates compararán contra una línea base antigua; la calibración v2 es T-17.
- **Reporte JSON de evaluación:** nuevas claves opcionales (`evaluation_version`, `holdout_metrics`, `segment_metrics`, `diagnostics`) admitidas por `schema.validate_eval_report`; `training`/MLflow registran el reporte con ellas (ya adaptado `test_cv_recommender_mlflow.py`). `diagnostics` no se emite sin flag para no engordar MLflow/ops.
- **`generate_skill_holdout` ahora acota a `HOLDOUT_MAX_QUERIES = 40`** (`max_queries`): en el fixture (15) no cambia; en corpora grandes limita el número de consultas (motivo de timeout/coste).
- **Banco v1:** el manifest no se modifica; los splits se derivan de forma determinista (estratificación solo por `signal`/`negative` en v1) y `seniority`/`style` quedan como `unspecified` hasta T-14. El gate/`training.train_candidate` sigue usando todo el banco por defecto; `eval_splits` y el test reservado son T-14/T-17.
- **Nueva API pública** `retrieval.eligible_offers(...)` (mismos filtros duros que `retrieve`) usada para calcular relevancia sobre el corpus elegible.
- **Notebook:** nuevo widget `audit_dir` y `summary.audit`; `dbutils.notebook.exit` incluye `audit.files` (contenido de `audit.json`/`manifest.json`/`profiles.jsonl`, sin PII verificada) mientras el `print` lo omite; la ruta DBFS por defecto falla de forma silenciosa si el root DBFS está deshabilitado y solo queda la copia ADLS (`summary.audit.paths`). La auditoría lee todo `fact_offers`/`fact_offer_skills` en el driver (coste/tiempo dentro del run observado).
- **`.gitattributes`:** `real_corpus/* -text` para evitar conversión EOL; solo tendrá efecto sobre `profiles.jsonl` cuando se versione.

## Fallos y riesgos

**Hechos verificados:**
- Todo el bloque de tests indicado ejecutado localmente en verde (filtro 23/20, eval 43, contract 42, 11 ficheros 337, validate/convergence/eval CLI rc=0, `git diff --check` rc=0).
- `profiles.jsonl` está ignorado por Git y no entraría en un `git add` normal (BLOQUEANTE).
- El test de estructura del notebook afirmado en la evidencia no existe (MAYOR).
- No hay cambios en `thresholds_v1`/configs de retrieval/ranking/salary ni banco v2; no hay cambios fuera de alcance en `spec.md`/`plan.md`/`docs/recommender`/workflows/`AGENTS.md`/`resources/elt.job.yml`.
- El fixture real tiene 600 perfiles, 131 991 bytes, hash correcto, campos allowlist y escaneo limpio en los 600; la evidencia nueva no contiene secretos, PII, rutas absolutas ni texto libre.

**Suposiciones / riesgos:**
- Si se commitea tal cual, el fallo del fixture aparecerá en CI/otro checkout aunque en este worktree los tests pasen (el fichero existe localmente pero no está trackeado).
- Sin el test AST prometido, el bug de anidado/sombreado en `_trainer` puede reaparecer sin aviso.
- El reporte `holdout_metrics` con `segments` filtrado declara `queries_total=15` y `queries=0` (holdout excluido a propósito); es coherente con los tests/evidencia pero puede confundir si se lee aislado.

## Qué no se pudo comprobar (`[NO VERIFICADO]`)

- Todo lo relativo a los runs reales de dev y a Databricks (no se usó red ni credenciales): runs `657660271139074` / `455698797338541`, duraciones, `timeout_seconds` temporal 900 restaurado a 300, gate `rejected`, versión MLflow `4` / modelo UC / alias `challenger`, fila en `ops.recommender_runs`, `warehouses list` `STOPPED` antes/después, 0 ventanas SQL, ausencia de prod, 171 550 caracteres del `get-run-output`, y la factura real (~0,226 € es estimación aritmética). Queda como evidencia declarada por el implementador en `evidence/t13-quality-eval.md` y `docs/costs.md`, no verificada independientemente.
- Los agregados reales sobre `fact_offers` (38 863 ofertas, 63 664 pares, 0,402001, 0,294162, 23/1 024, etc.): solo se comprobó coherencia interna y con el fixture versionado; no hay acceso offline al snapshot.
- `test_cv_recommender_*` de otros componentes/suite completa `databricks_notebooks/tests` y workflows CI: fuera del alcance de la tarea; no ejecutados.

## Residuales aceptados (con responsable/tarea)

- Separación train/eval de ofertas (evaluación transductiva sobre el mismo snapshot) y relevancia juzgada acotada: declarado `[NO VERIFICADO]` → **T-14/T-17** (responsable: implementer de T-14/T-17).
- Banco v2 ≥300 CVs, taxonomía/alias v2, política de corpus, escáner `job_id` 9 dígitos, suelo salarial, configs v2 y umbrales v2: fuera de alcance de T-13 → **T-14/T-15/T-17**.
- Métricas de holdout sin fuga del run real y diagnóstico por consulta de runs #1/#2: no persistidos/descargados (`[NO VERIFICADO]`) → **T-17/T-18**.
- Menciones de `docs/RUNBOOK.md` sobre root DBFS deshabilitado y `gold/cv_recommender_audit/`: → **T-18**.

---

## Ronda 2 — re-verificación del delta (2027-01-01)

Re-verificación independiente en contexto fresco sobre el mismo worktree/rama/HEAD `03abcd7` (sin commit, sin nuevos runs de Databricks, sin red). Alcance: solo el delta de correcciones declaradas.

### Comandos ejecutados y resultado

| Comando | Resultado |
|---|---|
| `git check-ignore -q databricks_notebooks/cv_recommender/fixtures/real_corpus/profiles.jsonl` | **rc=1** (ya no está ignorado); `manifest.json` también rc=1. |
| `git status --short -uall` | Lista `?? databricks_notebooks/cv_recommender/fixtures/real_corpus/manifest.json` y `?? .../profiles.jsonl` (además de `corpus_audit.py`, evidencia y este informe). Sin ficheros fuera de alcance. |
| `git ls-files --others --exclude-standard` | Incluye `manifest.json` y `profiles.jsonl`. |
| `git add --dry-run -- .gitignore databricks_notebooks/cv_recommender/fixtures/real_corpus/` | Añadiría `.gitignore`, `manifest.json` y `profiles.jsonl`. |
| `git check-attr text -- .../profiles.jsonl .../manifest.json` | `text: unset` en ambos (`real_corpus/* -text` efectivo). |
| `python -m pytest databricks_notebooks/tests/test_cv_recommender_eval.py -q -k "real or diagnostics or split or leakage or bank"` | **26 passed, 20 deselected** (11,65 s), rc=0. Coincide con la evidencia. |
| `python -m pytest databricks_notebooks/tests/test_cv_recommender_eval.py -q` | **46 passed** (24,34 s), rc=0. |
| `python -m pytest databricks_notebooks/tests/test_cv_recommender_contract.py -q` | **42 passed** (1,43 s), rc=0. |
| Regresión 11 `test_cv_recommender_*.py`, uno por comando | **340 passed**: cli 26, contract 42, extraction 27, features 25, llm 18, mlflow 17, monitor 38, publish 47, retrieval 36, site 18, eval 46. Coincide con la evidencia (321 previos + 19). |
| `python databricks_notebooks/cv_recommender/cli.py validate --config-dir databricks_notebooks/cv_recommender` | rc=0; `Contrato válido: schema_version=1, artifact_max_bytes=2097152, meta_max_bytes=65536, ops=ops.recommender_runs; 1 fixture(s) o artefacto(s) validado(s).` |
| `python databricks_notebooks/cv_recommender/cli.py convergence --check specs/017-CV-Recommender/convergence.md` | rc=0; `Matriz de convergencia válida: 17 RF (En curso=8, Pendiente=1, Verde=8).` |
| `python databricks_notebooks/cv_recommender/cli.py eval --bank .../fixtures/synthetic_cvs --artifact .../artifact_fixture.json --split validation --diagnostics` | rc=0; salida literal idéntica a la sección 7 de la evidencia (`eval_v2`, 14 consultas, holdout sin fuga, diagnóstico y segmentos con IC). |
| `git diff --check` | rc=0. |
| Comprobación de privacidad/secretos/rutas absolutas | Evidencia nueva, `convergence.md`, `evidence.md`, `.gitignore`, `docs/costs.md`, `corpus_audit.py` y `evaluate.py`: 0 hallazgos. En `test_cv_recommender_eval.py` solo aparecen cadenas sintéticas de test ya existentes (`C:\`, `/Users/`, `user@example.invalid`). Fixture: 600 perfiles, 131 991 bytes, SHA-256 coincide con el manifiesto. Sin cambios en `config/` salvo `contract_v1.json`, sin `synthetic_cvs_v2`, sin `spec.md`/`plan.md`/`docs/recommender/`/workflows/`AGENTS.md`/`resources/elt.job.yml`. |

### Hallazgos cerrados

- **B-1 (BLOQUEANTE) — CERRADO.** `.gitignore:37-39` añade `!databricks_notebooks/cv_recommender/fixtures/real_corpus/profiles.jsonl` después de `*.jsonl`. Verificado con `git check-ignore -q` (rc=1), `git status --short -uall`, `git ls-files --others --exclude-standard` y `git add --dry-run` (ambos ficheros entran en el commit). El guard `test_real_corpus_fixture_is_not_git_ignored` (`test_cv_recommender_eval.py:2483`) comprueba la regla y su orden, `git check-ignore -q` rc=1 y que el fichero esté trackeado **o** listado como no ignorado; probado además en un repo temporal que, tras commitear el fichero, `git check-ignore -q` sigue devolviendo 1 y `git ls-files --error-unmatch` rc=0, por lo que el guard es robusto antes y después del commit (y se degrada con elegancia si no hay `.git`).
- **M-1 (MAYOR) — CERRADO.** Existe el test AST real `test_real_notebook_trainer_isolation_and_audit_helpers_structure` (`test_cv_recommender_eval.py:2529`). No es tautológico: compila las celdas, prohíbe `spark.sql(`/`%sql`/`description_clean`/`today=None`, localiza `_run_build` en el AST y exige que `_trainer` tenga exactamente `Assign/Assign/Return` con llamada a `training.train_candidate`, captura en `captured_result["result"]` y `return result`, sin funciones/clases anidadas; exige que los 5 helpers de auditoría sean hermanos de `_trainer` sin anidado; que `_run_corpus_audit` asigne `audit_summary` y no `result` y lo devuelva; que `_write_audit_files` devuelva una tupla de 2; que `summary["audit"]` se asigne una sola vez con `_run_corpus_audit()`; y que la última celda imprima sin `files` y haga `dbutils.notebook.exit` con el resumen completo. Las cifras actualizadas en evidencia (`46` eval, `340` regresión, `26` filtro oficial) coinciden con la ejecución real.
- **m-1 (MENOR) — CERRADO.** `corpus_audit.py:337` usa `_safe_identifier` para el `run_id` de MLflow; el test del auditor añade `prior_runs` con racha larga de dígitos (`202612310000123456789`), con espacios (`bad id with spaces`) y comprueba sus valores (`test_cv_recommender_eval.py`, bloque `test_real_corpus_audit_builder_is_sanitized_and_deterministic`).
- **m-2 (MENOR) — CERRADO.** `evaluate.py:1589` registra `origin_excluded = origin not in index_ids` por consulta y `:1641-1657` deriva `origin_excluded`/`leakage_free` de `holdout_records` (también en `details["holdout"]`, `:1728-1729`). `test_eval_leakage_flags_are_derived_from_holdout_records` (`test_cv_recommender_eval.py:2643`) simula con `monkeypatch` un ranker que devuelve el origen y verifica `leakage_free=False` y `origin_in_ranking=True`. Puntos ciegos revisados: con holdout vacío (filtro de segmento o split sin consultas de holdout) `all([])`/`not any([])` dan ambos flags `True` de forma vacua; es **aceptable** porque no hay consultas evaluadas (`queries=0`, `queries_selected=0`), el comentario del código y `evidence/t13-quality-eval.md` §3.2 lo declaran y el esquema exige booleano; la exclusión real del índice y del ranking está cubierta por `test_eval_leakage_holdout_origin_is_never_indexed` y `origin_in_ranking`.
- **m-3 (MENOR) — CERRADO.** El test del fixture escanea ahora los 600 perfiles completos con `features.scan_forbidden_content({"profiles": profiles}, ...)` (`test_cv_recommender_eval.py:2475`), además del manifiesto.
- **i-1/i-2 (INFO) — CERRADOS.** `evidence/t13-quality-eval.md:7-9,26` redacta «1 run dev acotado … 2 ejecuciones parciales» (run 1 degradado + run 2 real; ~0,226 € ≤ 0,30 €); `evidence.md:25` ya no declara «PASA» antes de verificar (indica «Pendiente de re-verificación independiente») y `convergence.md` documenta la ronda 1 y las correcciones.

### Hallazgos abiertos

Sin hallazgos `BLOQUEANTE`/`MAYOR`/`MENOR` abiertos. Observaciones no bloqueantes:

- **INFO (trámite documental antes del commit)** — `specs/017-CV-Recommender/evidence.md:25` y el historial de `convergence.md:526-529` mantienen la nota «Pendiente de re-verificación independiente»/«pendiente de re-verificación»; tras esta ronda 2 procede actualizarlas a `PASA`/ronda 2 superada en el commit de cierre (no afecta al código ni a los tests).
- **INFO** — `convergence.md:67` sigue resumiendo «1 run dev acotado» en la fila RF-17 sin el matiz «(2 ejecuciones parciales)»; la evidencia y el historial lo detallan y el coste queda dentro del techo. Aceptable.

### Veredicto de la ronda 2

**PASA.** El `BLOQUEANTE` y el `MAYOR` están corregidos y verificados; los 3 `MENOR` y los 2 `INFO` también. Todos los tests requeridos pasan (26/20, 46, 42, 340, `validate`/`convergence`/`eval` rc=0, `git diff --check` rc=0), el fixture entra en el commit y no hay secretos/PII/rutas absolutas en los cambios. **Procede el commit atómico de T-13** (sin nuevos runs de Databricks), actualizando antes la nota de re-verificación en `evidence.md`/`convergence.md`.

### No verificado en la ronda 2

Igual que en la ronda 1: lo relativo a Databricks/runs reales, `warehouses list`, ventanas SQL, gate real y factura real sigue `[NO VERIFICADO]` (sin red ni credenciales; no hubo nuevos runs). Los agregados reales sobre `fact_offers` solo se comprobaron por coherencia interna.

