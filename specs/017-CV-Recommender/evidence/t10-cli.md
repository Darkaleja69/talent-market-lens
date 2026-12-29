# CLI local `cv-match`, privacidad, determinismo y PDF — T-10 (spec 017)

- **Fecha:** 2026-12-29
- **Rama / worktree:** `spec/017-cv-recommender` · `talent-market-lens-017`
- **Alcance:** subcomandos `match` y `model info` en `cli.py`, extracción PDF
  en memoria con `pypdf` (`pdf_extract.py`), validación de las configs nuevas
  (`retrieval_v1.json`, `rerank_v1.json`, `salary_v1.json`) en `validate`,
  fixtures sintéticos PDF sin PII con generador reproducible y tests offline
  `test_cv_recommender_cli.py`. Sin cambios en `eval`, `rollback`,
  `convergence`, `report.py`, `retrieval.py`, `ranking.py`, `salary.py`,
  `extract.py`, el contrato/artefacto, el job de prod ni T-11/T-12.
- **Coste:** **0 €**. Sin red, sin Spark, sin SQL warehouse, sin CLI de
  Databricks, sin runs/deploy ni prod. `pypdf` ya estaba instalado en local
  (6.19.0); no se descargó nada durante la tarea.
- **Saneado:** sin PII real, tokens, SAS, rutas absolutas, correos ni
  identificadores reales. Se usan fixtures sintéticos (`synth-offer-*`), URLs
  `example.invalid` y marcadores inventados solo dentro de tests (no
  persistidos en evidencia).
- **Restricciones respetadas:** no se modificaron `specs/.../spec.md`,
  `plan.md`, `tasks.md`, `convergence.md`, `evidence.md` ni `docs/**`; no se
  añadieron dependencias fuera de la aprobada; no hubo `git add`, commit,
  push, merge ni tag.

## 1. Fuentes y alcance

- `docs/constitution.md`: stack simple con justificación documentada de
  dependencias nuevas, lógica en módulos comprobables, interfaz solo coordina,
  tests por cambio funcional, comentarios/identificadores en inglés y mensajes
  de usuario en español.
- `specs/017-CV-Recommender/spec.md`: RF-1 (privacidad del CV), RF-7 (eval y
  banco sintético, ya en verde en T-05), RF-12 (CLI local determinista y sin
  red) y RF-15 (calidad continua y compatibilidad). Criterio de aceptación 3
  (CLI con top-5, evidencia, salario/abstención y enlace).
- `specs/017-CV-Recommender/plan.md` §2.6 (CLI `match`, `eval`, `model info`,
  `rollback`; texto/PDF; salida legible/JSON; sin red) y decisión 4 de T-01
  (PDF por CLI en v1; dependencia Python justificada y aprobada).
- `specs/017-CV-Recommender/tasks.md` bloque T-10 y traspasos de T-09
  (`convergence.md` 448-451): CLI `match`/JSON determinista, no persistir CV
  bruto, validación de configs nuevas en `validate`.
- Evidencias previas: `t02-contract.md` (nombres definitivos y códigos),
  `t03-extraction.md` (`redact_pii` antes de salida), `t09-retrieval.md`
  (`report.build_report`/`report_to_json`, referencia de evidencia sin texto
  libre del CV, 36 tests y traspasos).

## 2. Decisión de PDF en v1: `pypdf` (aprobación explícita)

- **Aprobación:** la persona usuaria aprobó explícitamente para T-10 usar
  **`pypdf` como dependencia Python**, solo para extracción de texto de PDF del
  CV en la CLI local, como **excepción a "solo biblioteca estándar"**
  (decisión cerrada del encargo de T-10, 2026-12-29; alineada con la decisión
  4 de `plan.md` §7 y la aprobación de PDF en v1 de T-01).
- **Justificación técnica:** `pypdf` es Python puro, sin binarios nativos, sin
  servicios externos y sin red; extrae texto de PDFs textuales (incluidos
  acentos ES/EN vía WinAnsi), opera sobre `bytes` en memoria y encaja con el
  objetivo de no añadir backend ni `pdf.js`/Node en la CLI (`pdf.js` sigue
  siendo la vía del navegador en T-11). Versión local usada: **6.19.0**;
  requisito añadido `pypdf>=6.0` en `requirements.txt`.
- **Import perezoso y Databricks:** `pypdf` se importa únicamente dentro de
  `pdf_extract._load_reader` (no en el nivel superior del módulo). El job
  `Build_CV_Recommender` (`cv_recommender_build.ipynb`) no importa `cli.py` ni
  `pdf_extract.py`; la ruta sin PDF (texto y pipeline del job) no necesita
  `pypdf`. No se tocó el job ni `databricks.yml`.
- **Cambios mínimos autorizados:** `requirements.txt` añade `pypdf>=6.0` con
  comentario de excepción; `AGENTS.md` añade una línea en "Estilo y
  convenciones" anotando la excepción y su alcance (`cv-match`, import
  perezoso).
- **Módulo:** `databricks_notebooks/cv_recommender/pdf_extract.py` (nuevo;
  `extract.py` queda intacto y sigue siendo solo stdlib, preservando su test
  AST de T-03). API: `looks_like_pdf(bytes) -> bool`,
  `extract_pdf_text(bytes) -> str`, `PdfExtractError(ValueError)`.
- **Límites documentados en v1:**
  - PDF escaneado/solo imagen (sin capa de texto) → error claro en español que
    indica que OCR no está soportado en v1; sin red ni OCR.
  - PDF cifrado/protegido con contraseña → error claro; no se intenta romper.
  - Tamaño máximo **5 MiB** y **50 páginas** (`PDF_MAX_BYTES`,
    `PDF_MAX_PAGES`); se rechaza antes de procesar.
  - Extracción en modo texto plano (`extract_text()`): no reconstruye orden
    visual complejo de columnas; la matriz sintética cubre los formatos
    habituales pedidos.
  - Se eliminan cabeceras/pies repetidos en las 2 primeras/últimas líneas de
    cada página (si aparecen en ≥ 2 páginas) y números de página solo en PDF
    multipágina (un PDF de una página conserva números aislados como `2024`);
    se unen cortes de palabra con guión (`letra-\nletra`) y guion blando.
  - Los bytes se procesan solo en memoria (`BytesIO`); sin escrituras ni red;
    los errores no reproducen contenido del PDF ni su ruta.
- **Nota de privacidad:** `extract.redact_pii` redacta correo, teléfono, URL e
  identificadores (DNI/NIE/SSN/pasaporte), no nombres propios (alcance T-03);
  el informe de `match` nunca copia texto libre del CV (solo skills canónicas,
  offsets y referencias `"<skill> @ cv[start:end]"`), por lo que un nombre en
  el CV tampoco llega a stdout/stderr.

## 3. CLI `match` y `model info`

### 3.1 Ficheros tocados

| Ruta | Cambio |
|---|---|
| `databricks_notebooks/cv_recommender/cli.py` | Añade `match` y `model info`; amplía `validate` para validar `retrieval_v1.json`/`rerank_v1.json`/`salary_v1.json` cuando existan en el directorio de config (si uno existe se exigen los tres; un paquete parcial sin ellos mantiene el comportamiento T-02). `eval`, `convergence`, `validate` de contrato y `rollback` conservan su comportamiento. |
| `databricks_notebooks/cv_recommender/pdf_extract.py` | Extracción de texto PDF en memoria con `pypdf` perezoso, límites y limpieza de cabecera/pie/guiones (ver §2). |
| `databricks_notebooks/cv_recommender/fixtures/synthetic_cvs/pdf/generate_pdf_fixtures.py` | Generador reproducible (stdlib) de la matriz de PDFs sintéticos sin PII. |
| `databricks_notebooks/cv_recommender/fixtures/synthetic_cvs/pdf/cv-*.pdf` | 7 PDFs sintéticos versionados (matriz §4). |
| `databricks_notebooks/cv_recommender/fixtures/synthetic_cvs/apply_urls_fixture.json` | Mapa sintético `job_id -> URL` (`https://example.invalid/offers/...`) para el enlace de aplicación en la ejecución local; no vive en el artefacto (denylist). |
| `databricks_notebooks/tests/test_cv_recommender_cli.py` | 26 tests offline de CLI, informe, privacidad, no red, determinismo y PDF; todos con palabra clave del filtro oficial. |
| `requirements.txt` | `pypdf>=6.0` con comentario de excepción aprobada. |
| `AGENTS.md` | Nota mínima de la excepción `pypdf` en "Estilo y convenciones". |
| `specs/017-CV-Recommender/evidence/t10-cli.md` | Esta evidencia. |

### 3.2 Entrada, flags y flujo

```text
python databricks_notebooks/cv_recommender/cli.py match \
  --cv <cv.txt|cv.pdf> --artifact <recommender.json> \
  [--apply-urls <json>] [--top-k N] [--json]
python databricks_notebooks/cv_recommender/cli.py model info \
  --artifact <recommender.json> [--meta <meta.json>] [--json]
```

- `--cv` admite ruta local de texto (`.txt`, UTF-8 con/sin BOM) o PDF
  (sufijo `.pdf`; o cabecera `%PDF-` al inicio tras BOM/espacios si no es
  `.txt`; un `.txt` que mencione `%PDF-` se procesa como texto); también se
  acepta la ruta como argumento posicional. **No se añade `--catalog`**: la
  CLI es local y recibe el artefacto por `--artifact`; no hay SQL warehouse ni
  Spark (si aplica en el futuro, sería otra tarea).
- `--artifact` es obligatorio y se valida completo contra
  `config/contract_v1.json` (`contract.validate_artifact`, `today=None`); un
  artefacto legible que incumple el contrato devuelve rc=1 con hallazgos sin
  eco de valores sensibles; JSON ilegible/ausente devuelve rc=2.
- `--apply-urls` es opcional: JSON `job_id -> URL` de una línea; se pasa como
  `apply_urls` a `report.build_report` (el artefacto no puede contener URLs
  por la denylist del contrato). Si se omite, `apply_url` es `null` y el texto
  muestra `enlace: no disponible` (no se inventan enlaces).
- `--top-k` opcional (1..50; por defecto `top_k=5` de `rerank_v1.json`).
- **Salida UTF-8:** `main` reconfigura `sys.stdout`/`sys.stderr` a UTF-8
  (`errors="backslashreplace"`) al arrancar, de modo que la salida legible y
  JSON es UTF-8 también en Windows redirigido (sin `PYTHONUTF8` ni
  `PYTHONIOENCODING`, sin bytes cp1252 y sin `UnicodeEncodeError` por
  caracteres no representables).
- `--json` emite el informe validado `report_v1` como JSON canónico
  (`report.report_to_json`, que usa `report.report_to_bytes` /
  `contract.canonical_json_bytes`: claves ordenadas, sin espacios, UTF-8, sin
  `NaN`) más salto de línea. Sin `--json`, la salida legible `_format_match_report`
  incluye versión/fecha, referencias de skills del CV, top-5 con `job_id`,
  `score`, `skills coincidentes` con `offer_field` y referencia
  `"<skill> @ cv[start:end]"`, `skills ausentes`, `desglose` de puntuación
  ordenado, salario (`ok` con min/max/mediana/`n`/cobertura o abstención con
  motivo/`n`/cobertura) y `enlace` (`apply_url`).
- **Flujo y privacidad:** lee bytes/ruta local en memoria → extrae texto
  (PDF o UTF-8) → aplica `extract.redact_pii` inmediatamente y descarta el
  texto bruto → carga/valida artefacto → carga taxonomía cacheada →
  `extract.extract_cv(texto_redactado, taxonomía).to_cv_query()` → valida
  `CvQuery` con `schema.validate_cv_query` → `report.build_report(...,
  backend="pure", top_k=..., apply_urls=...)` → imprime. No escribe ficheros,
  no usa `tempfile`, no registra logs, no lee el reloj (`as_of` cae a
  `data_date` del artefacto), no usa `numpy` (`backend="pure"` garantiza el
  camino puro) y no toca la red.
- **Abstención:** un CV sin señal devuelve rc=0 con `abstained=true`,
  `recommendations=[]`, `reason` y salida legible de abstención (la abstención
  es un resultado válido, no un error de entrada).
- **Códigos de salida:** `0` éxito (incluida abstención); `1` artefacto
  legible rechazado por el contrato en `match`/`model info`, o hallazgos de
  validación en `validate`; `2` uso/IO/parseo/config/UTF-8/PDF/límites
  (`argparse` también devuelve 2). Coherente con la convención 0/1/2 de T-02.
- **`model info`:** valida el artefacto (o el par `--artifact`+`--meta` con
  `contract.validate_pair`) y muestra versión, `data_date`, `gate_status`,
  versiones de taxonomía/ranking/umbrales, dimensión/seed, commit, hash de
  contenido, tamaños de vocabularios y ofertas indexadas; `--json` usa JSON
  canónico. No muestra rutas.
- **`validate`:** además del contrato, valida `retrieval_v1.json`,
  `rerank_v1.json` y `salary_v1.json` con sus validadores versionados de T-09
  (claves/versiones/rangos); un JSON ilegible de esas configs devuelve rc=2 y
  hallazgos/ausencia rc=1.

## 4. Matriz de PDFs sintéticos y paridad

Generador reproducible (stdlib, sin PII; escribe bytes deterministas):

```text
python databricks_notebooks/cv_recommender/fixtures/synthetic_cvs/pdf/generate_pdf_fixtures.py
```

Regeneración comprobada: 7/7 ficheros con hash idéntico antes/después
(`regeneration_identical=True`). Cada PDF se genera desde su `.txt` de
`fixtures/synthetic_cvs/` y se compara con `extract.extract_cv` (skills,
idioma, `unknown_rate`) y con `report.build_report` (top-5, puntuaciones,
abstención) usando el artefacto fixture; además se contrasta con
`manifest.json` (`expected_skills`, `language`, `expect_abstention`).

| PDF sintético | `.txt` de paridad | Formato cubierto | Idioma | Skills | Skills/idioma/unknown iguales | Abstención igual | Top-5 igual | Puntuaciones iguales |
|---|---|---|---:|---:|---|---|---|---|
| `cv-ae-en-single-column.pdf` | `cv-ae-en.txt` | una columna, viñetas `•`, acento EN (`Résumé —`) | en | 9 | sí | sí | sí | sí |
| `cv-ml-es-two-columns.pdf` | `cv-ml-es.txt` | dos columnas, acentos ES | es | 9 | sí | sí | sí | sí |
| `cv-de-en-sidebar-timeline.pdf` | `cv-de-en.txt` | sidebar + timeline | en | 9 | sí | sí | sí | sí |
| `cv-ds-ch-table.pdf` | `cv-ds-ch.txt` | tabla con celdas y rejilla | en | 10 | sí | sí | sí | sí |
| `cv-da-es-multipage-header-footer.pdf` | `cv-da-es.txt` | 2 páginas, cabecera/pie repetidos, números de página, acentos ES | es | 11 | sí | sí | sí | sí |
| `cv-de-es-hyphenation.pdf` | `cv-de-es.txt` | líneas partidas y palabras cortadas con guión (`Data-\nbricks`, `experi-\nencia`), acentos ES | es | 11 | sí | sí | sí | sí |
| `cv-no-signal-en-single-column.pdf` | `cv-no-signal-en.txt` | una columna sin señal (abstención) | en | 0 | sí | sí | sí | sí |

Comprobaciones específicas de extracción (tests `pdf`):

- **Cabecera/pie repetidos:** el PDF multipágina contiene
  `Currículum sintético de prueba`,
  `Documento sintético sin datos personales` y `Página 1 de 2`/`Página 2 de 2`;
  el texto extraído limpio no contiene ninguno y conserva todo el contenido
  (incluida `comunicación y gestión de stakeholders` y la línea de idiomas).
- **Guiones de corte:** la extracción cruda de `pypdf` del PDF de guiones
  contiene un corte `letra-\nletra`; el texto limpio contiene `Databricks` y
  `experiencia` completos y ningún corte residual.
- **Detección PDF y números de página:** `looks_like_pdf` exige `%PDF-` al
  inicio (tras BOM/espacios) y un `.txt` nunca se trata como PDF; los números
  aislados de cabecera/pie solo se eliminan en PDF multipágina (`2024` se
  conserva en uno de una página).
- **Sin PII:** `redact_pii(texto_extraído) == texto_extraído`, sin `@`, URLs
  ni secuencias de 9 dígitos en los 7 PDFs.
- **Determinismo del generador:** cada PDF versionado coincide byte a byte con
  `build_pdf(FIXTURES[filename]())`.

Todos los PDFs son pequeños (661–2152 bytes) y se versionan en
`databricks_notebooks/cv_recommender/fixtures/synthetic_cvs/pdf/`.

## 5. Tests y comprobaciones ejecutadas

| Comprobación | Resultado literal |
|---|---|
| `python -m pytest databricks_notebooks/tests/test_cv_recommender_cli.py -q -k "privacy or no_network or determinism or report or cli or pdf"` | `26 passed` (0 deselected; todos los tests tienen palabra clave oficial) |
| `python -m pytest databricks_notebooks/tests/test_cv_recommender_cli.py -q` | `26 passed` |
| Suite de los 9 ficheros `databricks_notebooks/tests/test_cv_recommender_*.py` juntos | `285 passed in 58.20s` (259 previos + 26 nuevos) |
| `python -m pytest databricks_notebooks/tests -q` | **No completado por timeout del entorno (30 min):** alcanzó 90% (`1080/1190` tests: `1073 passed`, `4 skipped`, `3 failed`). Los 3 fallos son **preexistentes y ajenos a T-10**, en ficheros no modificados: `test_catalog_metadata_docs.py::test_docs_privacy_scan_has_no_secrets_or_pii` (falla sobre `docs/costs.md`, último cambio en T-08, por identificadores/hex de sus registros de runs; `git status` de `docs/costs.md` limpio) y los 2 tests CRLF ya anotados en T-04 de `test_genie_ontology_validate.py` (`test_metric_view_yaml_artifacts_match_render_byte_for_byte`, `test_metric_view_yaml_sync_rejects_missing_outdated_orphan_and_accepts_crlf`). Los 4 ficheros Spark pesados restantes tras el 90% (`test_web_export.py`, `test_upsert_job_offers.py`, `test_silver_incremental.py`, `test_streaming_lab.py`) se lanzaron aparte y también agotaron 20 min al 52%; no se observó ningún fallo en esa fracción ejecutada. La suite completa del componente afectado (`test_cv_recommender_*.py`) sí termina en verde: 285 passed. |
| `python databricks_notebooks/cv_recommender/cli.py validate --config-dir databricks_notebooks/cv_recommender` | `Contrato válido: schema_version=1, artifact_max_bytes=2097152, meta_max_bytes=65536, ops=ops.recommender_runs; 1 fixture(s) o artefacto(s) validado(s).` rc=0 |
| `git diff --check` | rc=0 (solo aviso informativo de CRLF de Git en Windows) |

Cobertura de los tests nuevos (`test_cv_recommender_cli.py`):

- **`cli`:** JSON canónico igual a `report.build_report` con `--apply-urls`;
  salida legible con secciones RF-12; abstención sin señal; `--top-k` válido e
  inválido; argumento posicional; códigos 1/2 y errores de entrada
  (inexistente, vacío, UTF-8 inválido, artefacto ilegible/inválido, mapa de
  enlaces inválido, falta ruta); `model info` con/sin `--meta`, JSON/texto y
  errores; `validate` valida las tres configs nuevas (válidas, inválida,
  JSON roto, fichero ausente y paquete parcial T-02); regresión de
  `eval --require-thresholds` rc=0.
- **`report`:** formato texto de salario `ok` (rango, mediana, `n`,
  cobertura) con config de salario de prueba, además de los campos JSON y
  referencias de evidencia por recomendación.
- **`privacy`:** orden `redact_pii` → `extract_cv` con spy (sin email,
  teléfono, URL ni DNI en el texto extraído; marcadores `[EMAIL]`, `[PHONE]`,
  `[URL]`, `[ID]`); sin PII ni frase marcadora del CV en stdout/stderr;
  enlaces de aplicación no redactados; sin escrituras (`Path.write_text/bytes`
  y `tempfile.mkstemp/NamedTemporaryFile` bloqueados y snapshots de
  `tmp_path`/paquete iguales); errores sin ruta ni contenido del CV; PDF con
  PII redactada y skills extraídas.
- **`no_network`:** `socket.socket`/`create_connection`/`getaddrinfo`
  bloqueados en `match` de texto y PDF y en `model info`; `__import__`
  bloqueado para `numpy`/`socket`/`urllib`/`requests`/`httpx`/`aiohttp`/
  `mlflow` en texto; AST de `cli.py` y `pdf_extract.py` (solo stdlib +
  `cv_recommender` en nivel superior; `pypdf` solo dentro de función; sin
  módulos de red/proceso/MLflow/Spark).
- **`determinism`:** misma entrada (texto JSON, texto legible, PDF JSON) →
  mismos bytes; subproceso con `PYTHONHASHSEED=1` y `987654321` → bytes
  idénticos en texto y JSON, JSON igual al informe canónico del core; salida
  UTF-8 estable en subproceso con el entorno Windows por defecto (sin
  `PYTHONUTF8`/`PYTHONIOENCODING`) con `—` y URL no ASCII (`α`), y JSON con la
  URL no ASCII intacta.
- **`pdf`:** matriz de paridad completa; CLI PDF vs CLI texto por fixture
  (recomendaciones normalizadas sin offsets iguales, mismas skills y
  `abstained`/`reason`); cabecera/pie y guiones; PDFs sin PII y bytes iguales
  al generador; `.txt` que menciona `%PDF-` procesado como texto; PDF de una
  página conserva números aislados (`2024`) y multipágina elimina números de
  página; errores claros de PDF en blanco/escaneado (OCR),
  no-PDF, vacío, roto y tamaño excesivo; falta de `pypdf` reportada con error
  claro.

## 6. Ejecución local real (fixtures sintéticos, sin PII)

Entorno: local Windows, Python 3.11.9, `pypdf` 6.19.0, sin red ni Databricks.
Artefacto: `databricks_notebooks/cv_recommender/fixtures/synthetic_cvs/artifact_fixture.json`
(`model_version=v20261216-1a2b3c4d`, `data_date=2026-12-16`,
`gate_status=challenger`, 16 ofertas sintéticas).

### 6.1 `model info`

```text
python databricks_notebooks/cv_recommender/cli.py model info \
  --artifact databricks_notebooks/cv_recommender/fixtures/synthetic_cvs/artifact_fixture.json
```

```text
Información del modelo:
  content_sha256=8dc140cd5dc368496e017641d05ace2e063d86594674f56849c37dddbadfb86f
  data_date=2026-12-16
  embedding_dim=4
  gate_status=challenger
  git_commit=1a2b3c4
  meta_validated=false
  model_version=v20261216-1a2b3c4d
  offers_indexed=16
  ranking_version=ranking_v1
  role_vocab_size=7
  seed=42
  skill_vocab_size=95
  taxonomy_version=v1
  thresholds_version=thresholds_v1
  trained_at=2026-12-16T02:30:00Z
```

rc=0.

### 6.2 `match` de texto (salida legible, con enlaces sintéticos)

```text
python databricks_notebooks/cv_recommender/cli.py match \
  --cv databricks_notebooks/cv_recommender/fixtures/synthetic_cvs/cv-ae-en.txt \
  --artifact databricks_notebooks/cv_recommender/fixtures/synthetic_cvs/artifact_fixture.json \
  --apply-urls databricks_notebooks/cv_recommender/fixtures/synthetic_cvs/apply_urls_fixture.json
```

```text
Informe cv-match
model_version=v20261216-1a2b3c4d; data_date=2026-12-16; report_version=report_v1; top_k=5; ranking_version=ranking_v1; retrieval_version=retrieval_v1; rerank_version=rerank_v1; salary_version=salary_v1
estado: recomendaciones; recomendaciones=5; motivo=—
skills del CV (referencias): Python@cv[65:71]; SQL@cv[60:63]; Google Cloud@cv[86:98]; Data Engineering@cv[100:116]; BigQuery@cv[73:81]; Tableau@cv[147:154]; Looker@cv[159:165]; English@cv[376:383]; Spanish@cv[392:399]
#1 job_id=synth-offer-12 score=0.774533
  skills coincidentes: Python (skills, Python @ cv[65:71]); SQL (skills, SQL @ cv[60:63]); Google Cloud (skills, Google Cloud @ cv[86:98]); Data Engineering (skills, Data Engineering @ cv[100:116]); BigQuery (skills, BigQuery @ cv[73:81]); Tableau (skills, Tableau @ cv[147:154])
  skills ausentes: ninguna
  desglose: freshness=0.047012; hybrid=0.327049; location=0.035; role=0.133805; salary=0.025; seniority=0.04; skills_matched=0.166667; skills_missing=0.0; total=0.774533; version=rerank_v1
  salario: abstención (motivo=no_salary_data, n=0, cobertura=0.0)
  enlace: https://example.invalid/offers/synth-offer-12
#2 job_id=synth-offer-06 score=0.588776
  skills coincidentes: SQL (skills, SQL @ cv[60:63]); Tableau (skills, Tableau @ cv[147:154]); English (skills, English @ cv[376:383])
  skills ausentes: R; Statistics; Excel
  desglose: freshness=0.049236; hybrid=0.287547; location=0.035; role=0.11866; salary=0.025; seniority=0.04; skills_matched=0.083333; skills_missing=-0.05; total=0.588776; version=rerank_v1
  salario: abstención (motivo=no_salary_data, n=0, cobertura=0.0)
  enlace: https://example.invalid/offers/synth-offer-06
#3 job_id=synth-offer-14 score=0.586111
  skills coincidentes: Python (skills, Python @ cv[65:71]); SQL (skills, SQL @ cv[60:63]); Data Engineering (skills, Data Engineering @ cv[100:116])
  skills ausentes: Azure; Pandas; Agile
  desglose: freshness=0.025; hybrid=0.291824; location=0.035; role=0.135954; salary=0.025; seniority=0.04; skills_matched=0.083333; skills_missing=-0.05; total=0.586111; version=rerank_v1
  salario: abstención (motivo=no_salary_data, n=0, cobertura=0.0)
  enlace: https://example.invalid/offers/synth-offer-14
#4 job_id=synth-offer-04 score=0.510045
  skills coincidentes: SQL (skills, SQL @ cv[60:63]); Tableau (skills, Tableau @ cv[147:154])
  skills ausentes: Power BI; Excel; DAX; Communication
  desglose: freshness=0.045586; hybrid=0.25691; location=0.035; role=0.11866; salary=0.025; seniority=0.04; skills_matched=0.055556; skills_missing=-0.066667; total=0.510045; version=rerank_v1
  salario: abstención (motivo=insufficient_sample, n=1, cobertura=1.0)
  enlace: https://example.invalid/offers/synth-offer-04
#5 job_id=synth-offer-11 score=0.495055
  skills coincidentes: Python (skills, Python @ cv[65:71]); SQL (skills, SQL @ cv[60:63])
  skills ausentes: GitLab; Spark; Snowflake; ETL; Power BI
  desglose: freshness=0.047376; hybrid=0.229747; location=0.035; role=0.133805; salary=0.025; seniority=0.04; skills_matched=0.055556; skills_missing=-0.071429; total=0.495055; version=rerank_v1
  salario: abstención (motivo=insufficient_sample, n=1, cobertura=1.0)
  enlace: https://example.invalid/offers/synth-offer-11
```

rc=0; stdout 3275 bytes (SHA-256 `42c71aa0f83a9d05c48e34844154c3b72d870a7a7cbb2ce210e20c2c68ccf895`),
stderr 0 bytes. La salida es UTF-8 también en Windows redirigido sin
`PYTHONUTF8`/`PYTHONIOENCODING` (la CLI reconfigura stdout/stderr a UTF-8);
los hashes de §6.2 y §6.3 se reproducen con el entorno por defecto. Sin CV
real ni datos personales: el informe solo contiene skills canónicas, offsets
y el resumen de ofertas sintéticas.

### 6.3 `match` JSON canónico y de PDF

```text
python databricks_notebooks/cv_recommender/cli.py match \
  --cv databricks_notebooks/cv_recommender/fixtures/synthetic_cvs/cv-ae-en.txt \
  --artifact databricks_notebooks/cv_recommender/fixtures/synthetic_cvs/artifact_fixture.json \
  --apply-urls databricks_notebooks/cv_recommender/fixtures/synthetic_cvs/apply_urls_fixture.json --json
```

rc=0; stdout 4800 bytes (SHA-256
`e7300a3169982983a6a49e5a8ad6d3d8984a192f71f351f1730e5dc904c90971`),
stderr 0 bytes. Campos clave: `model_version=v20261216-1a2b3c4d`,
`data_date=2026-12-16`, `report_version=report_v1`, `top_k=5`,
`abstained=false`, `reason=null`; top-5:
`synth-offer-12` (0.774533), `synth-offer-06` (0.588776),
`synth-offer-14` (0.586111), `synth-offer-04` (0.510045),
`synth-offer-11` (0.495055), todos con `salary_range.status=abstained`
(en el fixture de 16 ofertas los segmentos no llegan a `min_offers=3`) y
`apply_url` sintético `https://example.invalid/offers/<job_id>`.

```text
python databricks_notebooks/cv_recommender/cli.py match \
  --cv databricks_notebooks/cv_recommender/fixtures/synthetic_cvs/pdf/cv-ae-en-single-column.pdf \
  --artifact databricks_notebooks/cv_recommender/fixtures/synthetic_cvs/artifact_fixture.json --json
```

rc=0; stdout 4591 bytes (SHA-256
`6a933434359359e0f1e3e8d0d454670620eba620b34d5d8dd851f5d047cd5620`),
stderr 0 bytes; `abstained=false` y mismo top-5 de job_id
(`synth-offer-12`, `06`, `14`, `04`, `11`) que el `.txt` (los offsets de
evidencia difieren por el texto extraído del PDF; puntuaciones y orden
coinciden, ver test de paridad CLI).

Determinismo entre procesos con `PYTHONHASHSEED=1` y `987654321` sobre el
mismo CV/artefacto: salida JSON byte a byte idéntica (`hashseed_bytes_equal=True`);
sin `--apply-urls` el JSON canónico mide 4583 bytes (coincide con el informe
`report_v1` de T-09) y la salida de la CLI 4585 bytes con el salto de línea de
Windows.

## 7. `[NO VERIFICADO]` y límites

- **`pypdf` en el runtime de Databricks:** `[NO VERIFICADO]`; no hace falta
  para el job `Build_CV_Recommender` (no importa `cli.py`/`pdf_extract.py`) y
  la CLI local lo requiere instalado (`pip install -r requirements.txt`); el
  import es perezoso y su ausencia da error claro.
- **PDF reales/escaneados/OCR:** fuera de v1; solo se ha probado la matriz
  sintética de PDFs textuales. PDFs reales con columnas irregulares, tablas
  anidadas, fuentes incrustadas o imagen requieren OCR o `pdf.js` (T-11) y no
  se han verificado; los límites de tamaño/páginas y la limpieza de
  cabecera/pie (heurística de 2 líneas) pueden requerir ajuste con PDFs
  reales.
- **Artefacto real publicado y prod:** `[NO VERIFICADO]`; la ejecución real
  usa el artefacto fixture (`challenger`, 16 ofertas). La comprobación con el
  artefacto promovido/publicado y la factura real quedan en T-14/T-15.
- **Rendimiento con PDFs grandes o corpus grandes:** `[NO VERIFICADO]`;
  límites de 5 MiB/50 páginas y prueba con 16 ofertas.
- **Calidad de extracción de PDFs reales:** `[NO VERIFICADO]` más allá de la
  paridad de skills/idioma/top-5 de la matriz sintética.

## 8. Traspasos

- **T-11 (página pública):** reutilizar los mismos 7 PDFs sintéticos y la
  matriz de paridad para `pdf.js` vendorizado; la paridad de skills/idioma y
  top-5 frente al core Python está fijada en
  `test_cv_recommender_cli.py` y los PDFs son byte-deterministas desde
  `generate_pdf_fixtures.py`. `apply_url` se sigue tomando del export público
  (no del artefacto).
- **T-12 (LLM opcional):** partir de la consulta ya redactada; no reenviar el
  CV bruto; el informe no contiene texto libre del CV.
- **T-13 (docs/CI):** documentar `match`, `model info`, la excepción `pypdf`,
  la validación de las tres configs en `validate` y añadir
  `test_cv_recommender_cli.py` a CI offline; revisar el test de dependencias.
- **T-14/T-15:** ejecución con artefacto real publicado, coste/factura y
  convergencia final.

- **Integridad de la matriz PDF en checkouts Windows:** los 7 PDFs sintéticos son ASCII con LF y sin bytes NUL, por lo que Git con core.autocrlf=true los trataría como texto; .gitattributes (*.pdf binary) desactiva la conversión para que los offsets del xref y los hashes de la matriz no cambien al clonar o cambiar de rama.
