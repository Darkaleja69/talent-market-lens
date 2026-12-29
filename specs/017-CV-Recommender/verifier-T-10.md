# Verificación independiente — T-10 (spec 017)

- **Fecha:** 2026-12-29
- **Rama / worktree:** `spec/017-cv-recommender` · `talent-market-lens-017` (HEAD `3648f5d`, cambios de T-10 sin commitear)
- **Tarea:** T-10 — CLI local `cv-match`, privacidad, determinismo y eval (`specs/017-CV-Recommender/tasks.md:330-362`)
- **Alcance revisado:** diff completo de T-10 (`git status`, `git diff` de `AGENTS.md`, `requirements.txt` y `cli.py`) y ficheros nuevos sin trackear: `pdf_extract.py`, 7 PDFs sintéticos + generador, `apply_urls_fixture.json`, `test_cv_recommender_cli.py` y `evidence/t10-cli.md`.
- **Reglas respetadas:** no modifiqué código ni ejecuté red; solo lectura, comandos locales offline, sonda de casos límite en `%TEMP%\t10_verify` (fuera del repo) y este informe. No hice commit.

## Veredicto

**PASA** — sin `BLOQUEANTE` ni `MAYOR` abiertos. La tarea cumple los criterios aplicables de RF-1, RF-7, RF-12 y RF-15 en local/offline, los tests de la tarea pasan (23/23; 282/282 en los 9 ficheros `test_cv_recommender_*.py`) y el alcance del diff es correcto.

Quedan **4 `MENOR`** y **3 `INFO`** abiertos (ninguno bloquea el commit desde mi punto de vista; ver §4). T-10 sigue sin marcar en `tasks.md` y `convergence.md`, correcto: el orquestador debe actualizar la matriz tras la revisión de la persona. La suite completa `databricks_notebooks/tests` **no se ejecutó** (>30 min); los 3 fallos que cita el implementador se comprobaron y son preexistentes/ajenos a T-10 (§3).

## 1. Diff y alcance

`git status --porcelain=v1 -uall`:

```text
 M AGENTS.md
 M databricks_notebooks/cv_recommender/cli.py
 M requirements.txt
?? databricks_notebooks/cv_recommender/fixtures/synthetic_cvs/apply_urls_fixture.json
?? databricks_notebooks/cv_recommender/fixtures/synthetic_cvs/pdf/cv-ae-en-single-column.pdf
?? databricks_notebooks/cv_recommender/fixtures/synthetic_cvs/pdf/cv-da-es-multipage-header-footer.pdf
?? databricks_notebooks/cv_recommender/fixtures/synthetic_cvs/pdf/cv-de-en-sidebar-timeline.pdf
?? databricks_notebooks/cv_recommender/fixtures/synthetic_cvs/pdf/cv-de-es-hyphenation.pdf
?? databricks_notebooks/cv_recommender/fixtures/synthetic_cvs/pdf/cv-ds-ch-table.pdf
?? databricks_notebooks/cv_recommender/fixtures/synthetic_cvs/pdf/cv-ml-es-two-columns.pdf
?? databricks_notebooks/cv_recommender/fixtures/synthetic_cvs/pdf/cv-no-signal-en-single-column.pdf
?? databricks_notebooks/cv_recommender/fixtures/synthetic_cvs/pdf/generate_pdf_fixtures.py
?? databricks_notebooks/cv_recommender/pdf_extract.py
?? databricks_notebooks/tests/test_cv_recommender_cli.py
?? specs/017-CV-Recommender/evidence/t10-cli.md
```

`git diff --numstat`: `AGENTS.md` 3/1, `cli.py` 405/2, `requirements.txt` 5/0. `git diff --check`: rc=0 (solo el aviso informativo de CRLF de Git en Windows). El diff de `cli.py` solo añade código (además del docstring y el import ampliado); `_convergence`, `_eval` y `_rollback` no cambian. No se tocaron `report.py`, `retrieval.py`, `ranking.py`, `salary.py`, `extract.py`, el contrato/artefacto, el notebook del job, `databricks.yml`, `docs/**` ni `specs/017-CV-Recommender/{spec.md,plan.md,tasks.md,convergence.md,evidence.md}`.

| Ruta | Valoración |
|---|---|
| `AGENTS.md:41-43` | Excepción `pypdf` documentada; cambio autorizado expresamente según la decisión cerrada y justificado en `evidence/t10-cli.md:45-66`. |
| `requirements.txt:18-22` | `pypdf>=6.0` con comentario de excepción; sin otras dependencias nuevas. |
| `databricks_notebooks/cv_recommender/cli.py` | Subcomandos `match` y `model info`, ampliación de `validate` para las configs de T-09 y parser; sin regresión en comandos existentes. |
| `databricks_notebooks/cv_recommender/pdf_extract.py` | Módulo nuevo, stdlib en nivel superior, `pypdf` solo dentro de `_load_reader` (import perezoso). |
| `databricks_notebooks/cv_recommender/fixtures/synthetic_cvs/pdf/*` | Generador stdlib determinista + 7 PDFs sintéticos (661–2152 bytes) acordes a la matriz pedida. |
| `databricks_notebooks/cv_recommender/fixtures/synthetic_cvs/apply_urls_fixture.json` | Mapa sintético `synth-offer-* -> https://example.invalid/offers/...`; sin PII. |
| `databricks_notebooks/tests/test_cv_recommender_cli.py` | 23 tests offline; los 23 nombres contienen palabra clave del filtro oficial (comprobado con AST). |
| `specs/017-CV-Recommender/evidence/t10-cli.md` | Evidencia saneada: sin PII real, secretos, tokens ni rutas absolutas. |

**Escaneo de PII/secretos:** en líneas añadidas del diff y en ficheros nuevos solo aparecen marcadores sintéticos de test (`example.invalid`, DNI/teléfono/nombre inventados, `synth-offer-*`); 0 correos reales, tokens, SAS, `sig=`, `sv=`, `dapi…` o rutas absolutas en la evidencia. `test_cv_recommender_cli.py` usa fixtures sintéticos.

**Notebook del job:** `databricks_notebooks/cv_recommender_build.ipynb:240-251` importa `contract, evaluate, features, mlflow_tracking, monitor, publish, schema, taxonomy, training`; no importa `cli` ni `pdf_extract`, por lo que el import perezoso de `pypdf` no afecta al job.

## 2. Criterios EARS aplicables

| Criterio | Resultado | Evidencia |
|---|---|---|
| **RF-1** Privacidad del CV por defecto | **CUMPLE** (local/offline) | `cli.py:326-349` lee el CV a bytes en memoria y `cli.py:483-488` aplica `extract.redact_pii` inmediatamente tras obtener el texto y antes de cualquier salida; `del cv_text`/`del redacted_text` posteriores; `report.build_report` recibe solo el `CvQuery` validado (`cli.py:515-528`). Los errores de lectura/PDF no reproducen ruta ni contenido (`cli.py:328-346`, `pdf_extract.py:94-141`). Tests `privacy`/`no_network`/`determinism`: `9 passed, 14 deselected`; `test_privacy_redaction_happens_before_extraction_and_output` verifica el orden `redact -> extract` con espías y la ausencia de marcadores en stdout/stderr; `test_privacy_no_cv_persistence_or_temp_files` bloquea `Path.write_text/bytes` y `tempfile.*` y comprueba snapshots; `test_privacy_pdf_pii_redacted_and_not_echoed` cubre PDF con PII; sonda propia con ruta inexistente/directorio/vacío: rc=2, `out=0`, sin ruta en stderr. |
| **RF-7** Evaluación offline, banco sintético y umbrales | **CUMPLE** (regresión de T-10) | `cli.py eval --bank ... --artifact ... --require-thresholds` → rc=0, `Evaluación válida ... umbrales cumplidos`; `test_cli_eval_regression_with_fixture_artifact` en verde; `test_cv_recommender_eval.py -q -k "metrics or threshold or synthetic or holdout"` → `28 passed`. |
| **RF-12** CLI local determinista y sin red | **CUMPLE** con reservas `MENOR-1`, `MENOR-4` | Subcomandos `match`, `eval` y `model info` (`cli.py:740-789`); entrada texto UTF-8 (con/sin BOM) y PDF; `--artifact`, `--apply-urls`, `--top-k` (1..50) y `--json`; sin `--catalog` (ver `MENOR-4`). Informe top-5 por defecto con `model_version`/`data_date`/versiones, `skill_spans`, skills coincidentes con `offer_field` + referencia `<skill> @ cv[start:end]`, skills ausentes, desglose, salario `ok` (min/max/mediana/`n`/cobertura) o abstención con motivo/`n`/cobertura, y enlace (`apply_url` o `no disponible`); abstención sin señal rc=0. Códigos 0/1/2 coherentes con T-02. Determinismo: JSON y texto idénticos en dos ejecuciones y entre procesos con `PYTHONHASHSEED=1` y `987654321` (con `PYTHONUTF8=1`/`PYTHONIOENCODING=utf-8`); JSON CLI == `report.report_to_json` del core. Sin red: `socket.socket/create_connection/getaddrinfo` bloqueados en `match` texto/PDF y `model info`; import prohibido (`numpy`, red, `mlflow`) en `match` texto; AST de `cli.py`/`pdf_extract.py` sin módulos de red/proceso y `pypdf` solo anidado. `test_cli_match_json_report_matches_core_and_apply_urls`, `..._human_report_...`, `..._abstains_...`, `..._exit_codes_...`, `test_determinism_*`, `test_no_network_*` en verde. |
| **RF-15** Calidad continua, documentación y compatibilidad | **CUMPLE en lo que corresponde a T-10**; cierre en T-13 | 23 tests nuevos offline en verde; 282/282 en los 9 `test_cv_recommender_*.py`; evidencia `t10-cli.md` completa con matriz PDF, límites y `[NO VERIFICADO]`; `AGENTS.md` solo se modificó con la aprobación registrada para `pypdf`; sin secretos/PII. La suite completa `databricks_notebooks/tests` no se completó por timeout (`[NO VERIFICADO]`, §3); `test_cv_recommender_docs.py` corresponde a T-13 y aún no existe. |
| **Constitución** | **CUMPLE** | Stack simple: única dependencia nueva `pypdf`, aprobada y justificada (`evidence/t10-cli.md:45-89`, `requirements.txt:18-22`, `AGENTS.md:41-43`), import perezoso; lógica en módulos puros y CLI solo coordina (`cli.py:455-612` llama a `extract`/`report`/`contract`/`taxonomy`); tests añadidos; sin persistencia del CV ni del disco local como copia canónica; identificadores/comentarios del código nuevo en inglés y mensajes de usuario en español (los `print` y `ValueError`/`PdfExtractError` en español). |

## 3. Comandos ejecutados y resultados literales

```text
python -m pytest databricks_notebooks/tests/test_cv_recommender_cli.py -q -k "privacy or no_network or determinism or report or cli or pdf"
....................... [100%]
23 passed in 6.32s
```

```text
python -m pytest databricks_notebooks/tests/test_cv_recommender_cli.py -q
....................... [100%]
23 passed in 6.61s
```

```text
python -m pytest databricks_notebooks/tests/test_cv_recommender_cli.py -q -k "cli or report or determinism or no_network or privacy"
....................... [100%]
23 passed in 7.32s
```

```text
python -m pytest databricks_notebooks/tests/test_cv_recommender_cli.py -q -k "privacy or no_network or determinism"
.........                                                                [100%]
9 passed, 14 deselected in 4.53s
```

```text
python -m pytest databricks_notebooks/tests/test_cv_recommender_eval.py -q -k "metrics or threshold or synthetic or holdout"
............................                                             [100%]
28 passed in 7.27s
```

```text
python -m pytest databricks_notebooks/tests/test_cv_recommender_{contract,extraction,features,eval,mlflow,monitor,publish,retrieval}.py -q
259 passed in 37.62s

python -m pytest databricks_notebooks/tests/test_cv_recommender_*.py -q (9 ficheros juntos)
282 passed in 44.79s
```

```text
python databricks_notebooks/cv_recommender/cli.py validate --config-dir databricks_notebooks/cv_recommender
Contrato válido: schema_version=1, artifact_max_bytes=2097152, meta_max_bytes=65536, ops=ops.recommender_runs; 1 fixture(s) o artefacto(s) validado(s).
rc=0

python databricks_notebooks/cv_recommender/cli.py eval --bank databricks_notebooks/cv_recommender/fixtures/synthetic_cvs --artifact databricks_notebooks/cv_recommender/fixtures/synthetic_cvs/artifact_fixture.json --require-thresholds
Evaluación válida: model_version=v20261216-1a2b3c4d, data_date=2026-12-16, bank_version=synthetic_cvs_v1, thresholds_version=thresholds_v1; 30 consultas de recuperación (15 de banco + 15 holdout), 19 casos de abstención; umbrales cumplidos.
Métricas: abstention_accuracy=1.0, determinism_ok=True, mrr=1.0, ndcg_at_10=0.944933, precision_at_5=0.293333, recall_at_10=0.983333, skill_coverage=0.880952, unknown_skill_rate=0.036364
rc=0

python databricks_notebooks/cv_recommender/cli.py convergence --check specs/017-CV-Recommender/convergence.md
Matriz de convergencia válida: 16 RF (En curso=5, Pendiente=5, Verde=6).
rc=0
```

Reproducción de la evidencia CLI (fixture sintético, sin red):
- `model info --artifact ...`: salida idéntica a `evidence/t10-cli.md:271-287` (mismos 15 campos y valores), rc=0.
- `match --cv cv-ae-en.txt --apply-urls apply_urls_fixture.json --json`: `4800` bytes, SHA-256 `e7300a3169982983a6a49e5a8ad6d3d8984a192f71f351f1730e5dc904c90971` — **coincide** con `evidence/t10-cli.md:350-351`.
- `match --cv pdf/cv-ae-en-single-column.pdf --json`: `4591` bytes, SHA-256 `6a933434359359e0f1e3e8d0d454670620eba620b34d5d8dd851f5d047cd5620` — **coincide** con `evidence/t10-cli.md:367-368`.
- `match` texto legible (misma orden): con `PYTHONUTF8=1`/`PYTHONIOENCODING=utf-8` → `3275` bytes, SHA-256 `42c71aa0f83a9d05c48e34844154c3b72d870a7a7cbb2ce210e20c2c68ccf895`, **coincide** con `evidence/t10-cli.md:337`; **con el entorno Windows por defecto (stdout en pipe, cp1252)** → `3268` bytes, SHA-256 `b8230bb8135912f1f706bea0eaefff4bb160b9d8a0ad4ffe9a6c2ad905a46531` (bytes no UTF-8: `0x97` por el guion largo y `0xf3` por las `ó`). Ver `MENOR-1`.
- Determinismo JSON entre procesos (`PYTHONHASHSEED=1` vs `987654321`, texto): `equal True`, `4585` bytes (incluye CRLF final; canonical 4583 + salto Windows), coincide con `evidence/t10-cli.md:374-378`. Sin `--apply-urls`.
- Entorno: Python `3.11.9`, `pypdf 6.19.0` (coincide con `evidence/t10-cli.md:258`).

Fallos preexistentes alegados (comprobados en los ficheros concretos, sin ejecutar la suite completa):

```text
python -m pytest databricks_notebooks/tests/test_genie_ontology_validate.py -q
FAILED ...::test_metric_view_yaml_artifacts_match_render_byte_for_byte
FAILED ...::test_metric_view_yaml_sync_rejects_missing_outdated_orphan_and_accepts_crlf
2 failed, 109 passed in 38.11s

python -m pytest databricks_notebooks/tests/test_catalog_metadata_docs.py -q
FAILED ...::test_docs_privacy_scan_has_no_secrets_or_pii
1 failed, 8 passed in 0.87s
```

Clasificación: **preexistentes y ajenos a T-10**. `test_genie_ontology_validate.py` y `test_catalog_metadata_docs.py` no están en el diff de T-10; `docs/costs.md` está limpio en `git status` y su último cambio es `58f78c9` (T-08, 2026-12-28), anterior a T-10; `test_genie_ontology_validate.py` no se toca desde `fb3fe0e` (2026-12-20). El fallo de `costs.md` es el patrón de privacidad sobre texto añadido en T-08 y los 2 de Genie son el desajuste CRLF ya conocido en Windows (T-04/T-02).

## 4. Hallazgos

- `MENOR` — `databricks_notebooks/cv_recommender/cli.py:533-536,606-611` (y `_format_value:366-373`) — La salida se emite con `print()` y la codificación de `sys.stdout` depende del entorno: en Windows redirigido (pipe) la salida legible contiene bytes cp1252 (`0x97`, `0xf3`), no UTF-8, y un `--apply-urls` con un carácter fuera de cp1252 (probe con `\u03b1` en `synth-offer-12`) provoca `UnicodeEncodeError` no capturado con traceback y rc=1 (el mismo caso con `PYTHONUTF8=1` da rc=0). Los tests de subproceso (`test_cv_recommender_cli.py:730-733`) fuerzan `PYTHONUTF8=1` y `PYTHONIOENCODING=utf-8`, por lo que no cubren el entorno por defecto; los hashes de `evidence/t10-cli.md:337` reproducen solo con UTF-8 forzado (sin él: 3268 bytes `b8230bb8…`). Recomendación: emitir UTF-8 de forma explícita (`sys.stdout.reconfigure(encoding="utf-8")` o `sys.stdout.buffer.write(report_to_bytes(...) + b"\n")` en `--json`), capturar `UnicodeEncodeError` con un error legible y añadir test de salida no ASCII sin forzar `PYTHONUTF8`.
- `MENOR` — `databricks_notebooks/cv_recommender/cli.py:336-339` — `looks_like_pdf` busca `%PDF-` en cualquier parte de los primeros 1024 bytes aunque el fichero sea `.txt`, y `_read_cv_text` lo trata como PDF. Probe: un `mention.txt` con `note: this mentions %PDF- in text and Python SQL Spark` devuelve rc=2 `no se pudo leer el PDF` en vez de procesarse como texto. Recomendación: confiar en el sufijo `.pdf` o exigir cabecera al inicio (`data.lstrip().startswith(b"%PDF-")`) y añadir test del caso.
- `MENOR` — `databricks_notebooks/cv_recommender/pdf_extract.py:22-25,87` — `_PAGE_NUMBER_RE` descarta cualquier línea que sea solo un número en las 2 primeras/últimas líneas, incluso en PDF de una página: probe con PDF de 1 página que tiene `2024` en cabecera extrajo `'Python SQL Spark'` (se perdió `2024`). No afecta a skills pero sí a contenido/paridad con `.txt`. Recomendación: aplicar stripping de números de página solo en multipágina o exigir forma `Página/Page N de/of M` y no números aislados; cubrir con test.
- `MENOR` — `specs/017-CV-Recommender/tasks.md:337` frente a `databricks_notebooks/cv_recommender/cli.py:740-789` y `specs/017-CV-Recommender/evidence/t10-cli.md:117-121` — La tarea menciona `--artifact`/`--catalog`/`--json`, pero `match`/`model info` no tienen `--catalog`; la evidencia lo justifica (CLI local sin SQL/Spark; el enlace va por `--apply-urls` porque el artefacto no puede contener URLs) y RF-12/plan §2.6 no lo exigen. No hay defecto funcional hoy; actualizar la redacción de `tasks.md`/`convergence.md` en la pasada documental (T-13) o valorar añadir el flag si se espera leer un artefacto desde catálogo.
- `INFO` — `specs/017-CV-Recommender/spec.md:267-277` / `AGENTS.md:41-43` frente a `cli.py:740-769` — RF-12 y el texto de contextos hablan de la CLI `cv-match`, pero el nombre real fijado en T-02 es el subcomando `cli.py match` (no hay entrypoint `cv-match`); alinear la nomenclatura en T-13.
- `INFO` — `databricks_notebooks/tests/test_cv_recommender_cli.py:312-315` — `bad_artifact` se crea y nunca se usa; limpiar. Además hay ramas sin test: PDF cifrado (código en `pdf_extract.py:112-115`), PDF de >50 páginas (verifiqué a mano que da rc=2 `el PDF supera el límite de 50 páginas`), y el test de no persistencia solo bloquea `Path.write_text/bytes`/`tempfile` (no `open()`); el AST offline solo inspecciona `cli.py`/`pdf_extract.py`, no los módulos core importados (revisé que `retrieval.py:526` importa `numpy` dentro de función y `ranking/salary/report` no lo importan en nivel superior).
- `INFO` — `databricks_notebooks/cv_recommender/pdf_extract.py:26-28,135` — La unión de guiones (`_HYPHEN_BREAK_RE`) también uniría compuestos legítimos partidos al final de línea (p. ej. `full-\ntime` → `fulltime`) y cruza límites de página; es una heurística v1 documentada como límite (`evidence/t10-cli.md:80-84,198-200`) pero sin test negativo. Aceptable para v1; conviene documentarlo en T-13.

## 5. Evidencia `t10-cli.md`: claims contra realidad

| Claim de la evidencia | Comprobación |
|---|---|
| `23 passed` en el filtro oficial y en el fichero completo (`:213-214`) | **Cumple**: 23 passed en ambos; 0 deselected (todos los nombres llevan palabra clave). |
| `282 passed` en los 9 ficheros `test_cv_recommender_*.py` (`:215`) | **Cumple**: 282 passed (44.79s; el tiempo 26.25s no es reproducible aquí, no es un requisito). |
| Suite completa `databricks_notebooks/tests`: 3 fallos preexistentes (`:216`) | **Parcialmente verificado**: no ejecuté la suite completa (>30 min) → `[NO VERIFICADO]` el recuento 1080/1190; sí verifiqué que los 3 fallos existen en los ficheros nombrados y que esos ficheros/`docs/costs.md` no se tocaron en T-10. |
| `validate --config-dir` rc=0 (`:217`) | **Cumple**: salida y rc=0 idénticos. |
| `git diff --check` rc=0 (`:218`) | **Cumple**: rc=0 (solo aviso CRLF). |
| `model info` (`:271-289`) | **Cumple**: salida de 15 campos idéntica, rc=0. |
| `match` texto legible: 3275 bytes SHA `42c71aa0…` (`:337`) | **Cumple solo con stdout UTF-8** (`PYTHONUTF8=1`/`PYTHONIOENCODING=utf-8`); con el entorno Windows por defecto fueron 3268 bytes SHA `b8230bb8…` (cp1252). La evidencia no indica el encoding usado → `MENOR-1`. |
| `match` texto JSON: 4800 bytes SHA `e7300a31…` (`:350-351`) | **Cumple** exactamente. |
| `match` PDF JSON: 4591 bytes SHA `6a933434…` (`:367-368`) | **Cumple** exactamente. |
| Determinismo entre procesos `PYTHONHASHSEED=1`/`987654321` (`:374-378`) | **Cumple**: salidas idénticas; JSON 4585 bytes con salto Windows. |
| Entorno Python 3.11.9 / pypdf 6.19.0 (`:258`) | **Cumple** en esta máquina; la historia de que `pypdf` ya estaba instalado/no se descargó nada es `[NO VERIFICADO]`. |
| Sin PII/secretos/rutas absolutas en evidencia (`:15-18`) | **Cumple** tras escaneo de `t10-cli.md` y ficheros nuevos. |
| Sin cambios fuera de T-10 (`:19-22`) | **Cumple**: `git status` y `git diff` solo muestran los ficheros de §1; `tasks.md` sigue sin marcar. |

## 6. Cambios de los que debo enterarme (no obvios en el diff)

- **`validate` cambia de comportamiento:** ahora, si existe al menos uno de `config/{retrieval_v1,rerank_v1,salary_v1}.json` en el directorio de config, exige los tres y los valida (`cli.py:43-67,92-101`); un JSON ilegible devuelve rc=2, hallazgos/ausencia rc=1. Un directorio T-02 parcial sin esos ficheros mantiene el comportamiento anterior. Queda cubierto por `test_cli_validate_checks_new_recommender_configs`.
- **`match` lee el CV antes de validar el artefacto** (`cli.py:483-504`): el CV se lee y redacta en memoria primero; si el artefacto falla, no se ha persistido ni impreso nada del CV. El texto bruto se descarta con `del` antes de extraer (no es una garantía de borrado seguro de memoria, pero no sale del proceso).
- **`apply_url` no vive en el artefacto** (denylist del contrato): se aporta con `--apply-urls` (JSON `job_id -> URL`, texto de una línea); sin él, `apply_url=null` y el texto muestra `enlace: no disponible`. No se inventan enlaces.
- **Códigos de salida y abstención:** 0 también cuando hay abstención sin señal (`abstained=true`, `recommendations=[]`, `reason`); 1 cuando el artefacto es legible pero incumple el contrato (`match`/`model info`); 2 para uso/IO/JSON/UTF-8/PDF/config. `--top-k` admite 1..50; por defecto 5 de `rerank_v1.json`.
- **PDF v1:** límites 5 MiB y 50 páginas; sin OCR (PDF escaneado ⇒ error legible); PDF cifrado/protegido rechazado; limpieza heurística de cabecera/pie (2 primeras/últimas líneas repetidas en ≥2 páginas) y números de página; unión de guiones de corte. `pypdf` se importa solo dentro de `_load_reader` (`pdf_extract.py:42-52`); el notebook del job no importa `cli`/`pdf_extract`, así que el job no requiere `pypdf` (runtime Databricks `[NO VERIFICADO]`).
- **Fixtures PDF reproducibles:** el generador `generate_pdf_fixtures.py` (stdlib) regenera los 7 PDFs byte a byte desde los `.txt` sintéticos; test lo comprueba. Si se cambian los `.txt`, hay que regenerar los PDFs.
- **Privacidad de `match`:** la salida nunca copia texto libre del CV (solo skills canónicas, offsets y `<skill> @ cv[start:end]`); `extract.redact_pii` cubre correo/teléfono/URL/identificadores, no nombres propios, pero los nombres tampoco llegan a la salida (test `privacy`).
- **Dependencia nueva:** `pypdf>=6.0` en `requirements.txt` + excepción en `AGENTS.md`; el comentario de `requirements.txt` está en español como el resto del fichero.

## 7. Fallos y riesgos

**Hechos verificados:** tests de T-10 y de los 9 ficheros `cv_recommender` en verde; orden redacción→extracción; sin escrituras de CV ni `tempfile` durante `match`; sin red con socket/import bloqueados; determinismo byte a byte en el mismo entorno y entre procesos (con UTF-8); JSON CLI idéntico al core; top-5 y abstención correctos; códigos de salida; PDF de la matriz con paridad de skills/idioma/top-5 y bytes deterministas; fixtures/evidencia sin PII ni secretos; fallos ajenos de `docs/costs.md`/Genie confirmados y preexistentes.

**Suposiciones / riesgos:** (1) la codificación de stdout en Windows por defecto no emite UTF-8 y un valor no cp1252 en `--apply-urls` rompe el comando con traceback (`MENOR-1`); (2) las heurísticas de PDF pueden falsear contenido en cabeceras numéricas o palabras con guion (`MENOR-3`, `INFO-3`), y el sniff `%PDF-` puede confundir texto con PDF (`MENOR-2`); (3) no hay test de PDF cifrado ni de tiempo/memoria con PDFs/corpus grandes o bomba de descompresión; (4) `pypdf` no está instalado en el runtime de Databricks pero no se necesita para el job según el código del notebook; (5) el artefacto real publicado/prod y la factura no se prueban aquí (`[NO VERIFICADO]`).

## 8. Qué no se pudo comprobar (`[NO VERIFICADO]`)

- `[NO VERIFICADO]` Suite completa `python -m pytest databricks_notebooks/tests -q` (timeout >30 min en el entorno; solo se ejecutaron los ficheros de T-10, los 8 hermanos `cv_recommender` y los 2 ficheros con los fallos que cita la evidencia). El recuento 1080/1190 de la evidencia no se verificó.
- `[NO VERIFICADO]` `pypdf` en el runtime de Databricks (solo se comprobó que el notebook del job no importa `cli.py`/`pdf_extract.py`); instalación/descarga histórica de `pypdf` (solo se comprobó la versión local 6.19.0).
- `[NO VERIFICADO]` PDFs reales, escaneados/OCR, columnas irregulares, fuentes incrustadas, PDF cifrado (código presente sin test) y calidad de extracción más allá de la matriz sintética.
- `[NO VERIFICADO]` Rendimiento/latencia con PDFs grandes o corpus reales (solo 16 ofertas y PDFs de 661–2152 bytes).
- `[NO VERIFICADO]` Artefacto real promovido/publicado, flujo prod y factura real (T-14/T-15); coste 0 € de T-10 no es auditable históricamente (los tests no usan red ni Spark/SQL).
- `[NO VERIFICADO]` Confirmación verbal de la persona sobre la aprobación de `pypdf` (se toma como decisión cerrada registrada en la evidencia de T-10; el alcance autorizado de `AGENTS.md`/`requirements.txt` se comprobó limitado a la nota de excepción).
- `[NO VERIFICADO]` `python -m pytest databricks_notebooks/tests/test_cv_recommender_docs.py -q -k "docs or costs or agen"` (el fichero pertenece a T-13 y no existe todavía); `databricks bundle validate` no aplica a este cambio (no se tocó bundle/job) y no se ejecutó.

## 9. Traspasos y recomendaciones para el implementador / orquestador

1. Corregir `MENOR-1`: salida UTF-8 explícita (o escritura a `sys.stdout.buffer`) para `--json` y texto, captura de `UnicodeEncodeError` y test de subproceso sin `PYTHONUTF8=1` con `--apply-urls` no ASCII; documentar el encoding en `evidence/t10-cli.md`.
2. Corregir `MENOR-2` (`%PDF-` solo al inicio o por sufijo) y `MENOR-3` (no borrar números aislados en PDF de una página / restringir a formas de página); añadir tests.
3. Alinear la documentación de `--catalog` (`tasks.md:337`) y la nomenclatura `cv-match`/`match` en T-13; dejar constancia en `convergence.md` del estado de T-10 y de los `MENOR`/`INFO` abiertos.
4. Añadir tests de `pdf_extract` para PDF cifrado y >50 páginas (la rama >50 páginas se verificó a mano: rc=2 correcto) y reforzar el test de no persistencia si se quiere cubrir `open()`/otros directorios temporales.
5. No hay `BLOQUEANTE`/`MAYOR`: la tarea puede cerrarse y commitearse cuando la persona revise la evidencia y el orquestador actualice `tasks.md`/`convergence.md` (no lo hice yo).
## Ronda de corrección (2026-12-29)

- **Alcance revisado:** corrección de los 3 `MENOR` previos (salida UTF-8 en Windows redirigido, `looks_like_pdf`/`.txt` siempre texto, `_PAGE_NUMBER_RE` solo multipágina), limpieza de `bad_artifact` en tests y actualización de `evidence/t10-cli.md`. Ficheros revisados: `databricks_notebooks/cv_recommender/cli.py`, `databricks_notebooks/cv_recommender/pdf_extract.py`, `databricks_notebooks/tests/test_cv_recommender_cli.py` y `specs/017-CV-Recommender/evidence/t10-cli.md`. Sin cambios de código fuera de lo pedido; `git status --short` mantiene los mismos ficheros de T-10 y `specs/017-CV-Recommender/{spec.md,plan.md,tasks.md,convergence.md,evidence.md}` siguen sin tocar. No usé red, no modifiqué código y no hice commit.
- **Veredicto:** **PASA**. Los 3 `MENOR` quedan resueltos con test de regresión y sin regresiones observadas (determinismo, privacidad, sin red, sin persistencia del CV y códigos de salida intactos). Sin `BLOQUEANTE`, `MAYOR` ni `MENOR` nuevos. El cuarto `MENOR` (`--catalog` frente a `tasks.md`) y los `INFO` previos siguen registrados para T-13; solo añado un `INFO` residual de la heurística de páginas.

### Correcciones comprobadas

1. **MENOR-1 (UTF-8 en Windows redirigido) — RESUELTO.** `cli.py:822-831,834-836` añade `_configure_utf8_streams()` y lo ejecuta al inicio de `main`, reconfigurando `sys.stdout`/`sys.stderr` a UTF-8 (`errors="backslashreplace"`). Test `test_cli_utf8_output_redirected_without_forced_env_subprocess` (`test_cv_recommender_cli.py:766-815`) lanza un subproceso sin `PYTHONUTF8`/`PYTHONIOENCODING`/`PYTHONLEGACYWINDOWSSTDIO`, con `α` en `--apply-urls`, y verifica rc=0, stderr vacío, bytes UTF-8, `—`, `abstención`, determinismo y JSON con `/α`. Comprobación independiente con el entorno por defecto: salida legible `3275` bytes SHA-256 `42c71aa0f83a9d05c48e34844154c3b72d870a7a7cbb2ce210e20c2c68ccf895` (coincide con `evidence/t10-cli.md:353`), JSON `4800` bytes SHA-256 `e7300a3169982983a6a49e5a8ad6d3d8984a192f71f351f1730e5dc904c90971`, PDF JSON `4591` bytes SHA-256 `6a933434359359e0f1e3e8d0d454670620eba620b34d5d8dd851f5d047cd5620`; con URL `α` en texto y JSON: rc=0, stderr 0 bytes, UTF-8 válido, sin bytes cp1252 (`0x97`, `0xf3`), mismo resultado en dos ejecuciones.
2. **MENOR-2 (`%PDF-` en `.txt`) — RESUELTO.** `pdf_extract.py:35-42` elimina BOM/espacios iniciales y exige `%PDF-` al inicio (primeros 1024 bytes); `cli.py:336-339` hace que un `.txt` sea siempre texto y solo aplica el sniff si el sufijo no es `.txt`. Test `test_cli_text_file_mentioning_pdf_header_is_processed_as_text` (`test_cv_recommender_cli.py:1033-1063`) cubre `.txt` que menciona `%PDF-`, `.txt` que empieza por `%PDF-` y BOM+espacios+`%PDF-`. Sonda independiente: `looks_like_pdf(b"note: this mentions %PDF- in text") -> False`, `looks_like_pdf(BOM + espacios + b"%PDF-1.4") -> True`, `looks_like_pdf(b"1 %PDF-1.4") -> False`. `test_privacy_errors_do_not_leak_cv_path_or_content` sigue en verde.
3. **MENOR-3 (números de página en PDF de una página) — RESUELTO.** `pdf_extract.py:84,91-93` solo elimina líneas de número de página cuando `len(pages_lines) > 1`; `_PAGE_NUMBER_RE` (`pdf_extract.py:22-25`) reconoce `Página/Page/pág. N de/of M`, `N / M` y número aislado. Test `test_pdf_single_page_keeps_isolated_numbers_and_multipage_strips_them` (`test_cv_recommender_cli.py:1009-1030`) verifica que una página conserva `2024` y dos páginas eliminan `1`/`2`. Sonda independiente: extracción de una página `'2024\nPython SQL Spark'`; de dos páginas `'Python SQL Spark\nExcel Tableau Power BI'`; la regex casa `Página 1 de 2`, `pág. 3`, `Page 2 of 9`, `12 / 30` y no casa `2024-01` ni `1.2`. La matriz PDF, cabecera/pie y guiones sigue en verde.
4. **INFO-2 (`bad_artifact`) — RESUELTO.** Ya no existe la variable sin uso en `test_cv_recommender_cli.py` (comprobado con búsqueda literal: ausente); el resto de `test_cli_match_exit_codes_for_input_and_validation_errors` (`:305-395`) conserva sus casos y pasa.
5. **MENOR-4 (`--catalog`) e INFO previos — SIN CAMBIOS.** `cli.py:740-769` sigue sin `--catalog`; `tasks.md:337` y `convergence.md` no aparecen modificados en `git status`; la evidencia actualiza la justificación (`evidence/t10-cli.md:117-123`). INFO-1 (`cv-match` vs `match`) e INFO-3 (unión de guiones/compuestos) siguen documentados para T-13.
6. **INFO nuevo (residual, no bloqueante):** `pdf_extract.py:22-25,84,91-93` — en PDF multipágina una línea aislada de 4 dígitos tipo año (`2024`) situada en las 2 primeras/últimas líneas seguiría tratándose como número de página; es la alternativa «solo multipágina» recomendada en la ronda previa y no afecta a la matriz sintética; queda como límite heurístico v1 (`evidence/t10-cli.md:80-84`).

### Evidencia de tests y comprobaciones

```text
python -m pytest databricks_notebooks/tests/test_cv_recommender_cli.py -q -k "privacy or no_network or determinism or report or cli or pdf"
26 passed in 7.02s

python -m pytest databricks_notebooks/tests/test_cv_recommender_cli.py -q
26 passed in 7.03s

python -m pytest databricks_notebooks/tests/test_cv_recommender_contract.py databricks_notebooks/tests/test_cv_recommender_eval.py databricks_notebooks/tests/test_cv_recommender_extraction.py databricks_notebooks/tests/test_cv_recommender_features.py databricks_notebooks/tests/test_cv_recommender_mlflow.py databricks_notebooks/tests/test_cv_recommender_monitor.py databricks_notebooks/tests/test_cv_recommender_publish.py databricks_notebooks/tests/test_cv_recommender_retrieval.py -q
259 passed in 24.64s

python databricks_notebooks/cv_recommender/cli.py validate --config-dir databricks_notebooks/cv_recommender
Contrato válido: schema_version=1, artifact_max_bytes=2097152, meta_max_bytes=65536, ops=ops.recommender_runs; 1 fixture(s) o artefacto(s) validado(s).
rc=0

git diff --check
rc=0 (solo aviso informativo de CRLF de Git en Windows)
```

Sonda independiente (entorno Windows por defecto sin `PYTHONUTF8`/`PYTHONIOENCODING`/`PYTHONLEGACYWINDOWSSTDIO`):

```text
human_apply rc=0 bytes=3275 sha256=42c71aa0f83a9d05c48e34844154c3b72d870a7a7cbb2ce210e20c2c68ccf895 err_bytes=0
json_apply rc=0 bytes=4800 sha256=e7300a3169982983a6a49e5a8ad6d3d8984a192f71f351f1730e5dc904c90971 err_bytes=0
pdf_json rc=0 bytes=4591 sha256=6a933434359359e0f1e3e8d0d454670620eba620b34d5d8dd851f5d047cd5620 err_bytes=0
human_nonascii rc=0 out_bytes=3182 err_bytes=0 (dos ejecuciones idénticas; UTF-8 con α, —, abstención)
json_nonascii rc=0 out_bytes=4674 err_bytes=0 (dos ejecuciones idénticas; apply_url termina en /α)
single_text='2024\nPython SQL Spark'
multi_text='Python SQL Spark\nExcel Tableau Power BI'
```

`evidence/t10-cli.md` queda coherente con los resultados: 26 tests (coincide con las 26 funciones `test_*` del fichero), 285 = 259 hermanos + 26 de T-10, salida UTF-8 por defecto y hashes de §6.2/§6.3 reproducidos sin variables de entorno forzadas. Sigue **`[NO VERIFICADO]`** la suite completa `databricks_notebooks/tests` (timeout ya indicado en la ronda previa) y `test_cv_recommender_docs.py` (T-13 aún no existe). Sin secretos, PII real ni rutas absolutas nuevas en el diff revisado.