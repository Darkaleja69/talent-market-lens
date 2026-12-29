# Verificación independiente — T-11 (spec 017)

- **Fecha:** 2026-12-29
- **Rama / base:** `spec/017-cv-recommender`, HEAD `ad6b6bc` (T-10). Cambios de T-11 sin commitear en el worktree.
- **Veredicto:** **PASA**
- **Resumen:** sin hallazgos `BLOQUEANTE` ni `MAYOR`. Hay 3 `MENOR` y varios `INFO` (abajo) que no impiden el commit de la tarea.
- **Modo:** solo lectura, sin red, sin modificar código ni tests; solo se creó este informe.

## 1. Alcance revisado

`git status --short --untracked-files=all` (25 entradas: 3 tracked modificados + 22 nuevos):

- Tracked modificados (diff completo revisado): `.github/workflows/dashboard.yml`, `docs/dashboard/README.md`, `docs/index.html`.
- Nuevos revisados: `docs/recommender/**` (`index.html`, `styles.css`, `app.js`, `data.js`, `text.js`, `engine.js`, `engine_config.js`, `parquet.js`, `pdf_text.js`, `README.md`, `tests/engine.test.mjs`, `vendor/pdfjs/{pdf.min.mjs,pdf.worker.min.mjs,LICENSE,README.md}`), `databricks_notebooks/cv_recommender/public_artifact_check.py`, `databricks_notebooks/cv_recommender/fixtures/site_golden/{generate_golden.py,golden.json,pii_sample.txt,fact_offers_fixture.parquet.b64}`, `databricks_notebooks/tests/test_cv_recommender_site.py`, `specs/017-CV-Recommender/evidence/t11-site.md`.
- Sin cambios en: `databricks_notebooks/cv_recommender/*.py` previos, `config/`, `fixtures/synthetic_cvs/`, `AGENTS.md`, `specs/` (salvo la evidencia nueva), `tasks.md`/`convergence.md`/`evidence.md`, `requirements.txt`. `docs/data/` existe local pero está gitignored y no aparece en `git status`. No hay `node_modules/`, `package.json` ni `package-lock.json`. `.gitattributes` ya versionado (T-10), sin modificar.
- HEAD sigue en `ad6b6bc` (sin commit, sin stage, sin push).

## 2. Criterios EARS y requisitos — criterio a criterio

### RF-13 — Página pública local-first y paridad con el core: **CUMPLE**

| Requisito | Evidencia |
|---|---|
| Vista estática HTML + ES modules sin build | `docs/recommender/index.html:1-81` (un solo `<script type="module" src="app.js">` en línea 11, sin import map ni CDN); `docs/recommender/app.js`, `engine.js`, `text.js`, `data.js`, `engine_config.js`, `parquet.js`, `pdf_text.js`; sin `package.json`/build. |
| Procesa texto o PDF con `pdf.js` vendorizado, sin CDN | `app.js:310-344` (textarea o `File.arrayBuffer()`); `app.js:326-329` import dinámico de `./pdf_text.js` solo para PDF; `pdf_text.js:11` import relativo `./vendor/pdfjs/pdf.min.mjs`; `pdf_text.js:123-134` worker `new URL("./vendor/pdfjs/pdf.worker.min.mjs", import.meta.url)`, `getDocument({ data, useWorkerFetch:false, isEvalSupported:false, disableFontFace:true })` sin `url:`. |
| Motor replica el core: taxonomía/alias del artefacto y `Go`/`R` sensibles a caja | `text.js:281-336` (`buildTaxonomy` desde `model.skill_vocab`/`model.skill_aliases`; formas sensibles derivadas como el core); `text.js:360-389`; test Node `engine.test.mjs:99-114` (95 skills, `caseSensitiveForms=["Go","R"]`, `go`/`r` no resuelven). |
| Redacción PII antes de extracción/salida | `text.js:189-194` (`redactPii`); `engine.js:1312-1318` (`extract`/`recommend`: `redactPii(cvText)` antes de `extractCv`); test Node `engine.test.mjs:130-157` (marcadores `[EMAIL]/[PHONE]/[URL]/[ID]`, ausencia de PII y de frase del CV en la salida). |
| Retrieval BM25+vectorial, fusión, filtros, reranking con pesos versionados | `engine.js:440-556` (vector de consulta, coseno, tokens, BM25), `engine.js:723-836` (`retrieve`, fusión `weighted_sum`/`rrf`, `min_hybrid_score`), `engine.js:594-649` (filtros `country`/`work_mode`/`seniority`/`min_salary_eur`), `engine.js:1035-1236` (`rerank`, desglose y pesos), `engine_config.js:12-55` (espejo de `config/retrieval_v1.json`, `rerank_v1.json`, `salary_v1.json`; test Node `engine.test.mjs:90-97` exige igualdad exacta). |
| Salario con abstención | `engine.js:889-928` (`ok` con `n`/cobertura/`min`/mediana/`max` o `abstained` con `no_salary_data`/`insufficient_sample` sin cifras); test Node `engine.test.mjs:305-328`; golden cubre `abstained` (`n=0` y `n=1`). |
| Top-5 con evidencia `<skill> @ cv[start:end]`, `model_version`, `data_date` | `engine.js:1026-1033` (`evidenceReference`), `engine.js:1190-1195` (`matched_skills[].cv_evidence_redacted`), `engine.js:1210-1221` (`model_version`, `data_date`); render en `app.js:126-129,203-210`; test Node `engine.test.mjs:192-196` valida el formato con regex. |
| Sin red con el CV, sin analítica de terceros, sin persistencia | Escaneo propio y tests: único `fetch(` en `data.js:22` con 3 URLs fijas `../data/{recommender.json,meta.json,fact_offers.parquet}` (`data.js:13-17`), `GET`, `credentials:"omit"`, `redirect:"error"`, sin query/body/fragmento; `app.js` sin `fetch`/`innerHTML`/`FormData`/`URLSearchParams`/`history`/`location`/`snippet`; sin `localStorage`/`sessionStorage`/`indexedDB`/`document.cookie`/`sendBeacon`/`XMLHttpRequest`/`WebSocket`/`ServiceWorker`; sin URLs externas ni dominios de analítica en el código propio; `styles.css` sin `url(` ni `@import`; sin `console.`/`debugger`/`alert(`. `test_cv_recommender_site.py:506-591` y `engine.test.mjs:330-363`; evidencia de navegador (no reproducida por el verificador, ver §7). |
| Reutiliza datos públicos del export sin romper contrato | `data.js:13-17,116-132` usa `recommender.json` (artefacto), `meta.json` y `fact_offers.parquet` (solo presentación: `title`, `company_name`, `job_url`, ubicación, fecha); `fact_offer_skills`/`dim_skill_list` no se leen en cliente porque el artefacto ya trae `skill_vocab`/`skill_aliases`/`offer_index[].skill_ids`; documentado en `docs/dashboard/README.md:149-157` y `docs/recommender/README.md:37-43`; sin cambios de columnas/ficheros del export. |
| Enlace desde `docs/index.html` | `docs/index.html:338` (`<a href="recommender/">`) y `docs/index.html:385-389` (entrada en la lista de vistas). |
| Paridad con fixtures dorados | `generate_golden.py:125-192` genera `golden.json` con el core Python (19 `.txt` + 7 PDF + 1 PII); `test_cv_recommender_site.py:359-384` regenera y compara bytes contra el versionado; `engine.test.mjs:116-198` compara extracción/informe exactos para texto/PII y extracción normalizada + informe exacto (offsets incluidos) para PDFs. |
| Workflow descarga/valida y falla sin desplegar | Ver §3. |

### RF-2 — Contrato de artefacto y datos versionado: **CUMPLE**

- `public_artifact_check.py:25-27` importa `cv_recommender.contract` (stdlib; el paquete `__init__.py` es mínimo); `public_artifact_check.py:44-115` valida: bytes no vacíos, tamaño ≤ `limits.artifact_max_bytes` (2 097 152), UTF-8 estricto, JSON estricto sin claves duplicadas/NaN (`contract.loads_strict`), objeto, `data_date` no futura, frescura ≤ 8 días, y delega en `contract.validate_artifact(artifact, config, raw_bytes=raw, today=today_date)` (`contract.py:699-777`: schema_version, `model_version` con patrón `^v\d{8}-[0-9a-f]{8}$`, allowlist top-level/model, required, denylist de claves y patrones de valor, `content_sha256` recalculado con `contract.content_hash` que excluye `content_sha256`/`trained_at`, tamaño y hashes). Recalcula además `content_sha256` (`public_artifact_check.py:107-114`, deduplicado).
- Casos manipulados verificados (comando y función): hash alterado → `content_sha256: no coincide...` rc=1; `description_clean` con valor sintético → 3 hallazgos de denylist/patrón + hash, **sin eco del valor**; JSON roto → `no es un JSON válido` rc=1; >2 MiB → `tamaño: ... 2097152 bytes` rc=1; futuro → `data_date: no puede ser posterior...`; duplicado/NaN → JSON inválido; `schema_version`/`model_version`/`data_date` de tipo erróneo → rechazados; fixture válido con `--today 2026-12-20` y 2026-12-24 (límite 8 días) → rc=0.
- RF-2 también cubierto por `test_cv_recommender_contract.py` (41 passed, regresión verde) y el contrato versionado `config/contract_v1.json` no fue modificado.
- `docs/dashboard/README.md:112-161` documenta allowlist/denylist, hash canónico, tamaño, frescura, comando de validación, enriquecido de presentación y config del motor; contrastado con `contract_v1.json:15-69` y `:105-230` (coincide).

### RF-1 — Privacidad del CV por defecto: **CUMPLE** (en la página)

- Lectura solo en memoria: `app.js:311-343` (`file.arrayBuffer()`, `TextDecoder`, textarea), sin escrituras; `cvText = null` tras recomendar (`app.js:354-357`).
- Sin envío: único `fetch` en `data.js` con URLs fijas sin parámetros ni body; `app.js` sin `fetch`/XHR/sendBeacon/WebSocket/form/query; worker de `pdf.js` por ruta relativa del mismo origen (`pdf_text.js:123-125`); sin `localStorage`/`sessionStorage`/`indexedDB`/cookies.
- Redacción antes de cualquier salida: `engine.js:1312-1318`; el informe solo tiene skills canónicas, offsets y referencias `skill @ cv[start:end]`, sin snippets (`engine.js:1190-1195,1210-1221`; `app.js:201-210`); errores con mensajes fijos en español que no reproducen texto ni nombre del CV (`app.js:360-366`, `pdf_text.js:96-99,135-168`, `text.js` errores fijos, `engine.js` solo interpola `job_id` del artefacto/rutas de artefacto).
- Escaneos propios sobre los ficheros nuevos (excluyendo vendor/pdfjs y `__pycache__`): sin rutas absolutas de Windows/Unix ni nombre de usuario local, `SharedAccessSignature`, `sig=`, `sv=`, `sp=r`, `dapi*`, `BEGIN ... PRIVATE`, `AccountKey`, `BlobEndpoint`, `Bearer`, `password=`, `api_key=`; sin rutas absolutas; evidencias sin marcadores PII. CVs solo sintéticos (`pii_sample.txt` con marcadores del banco de fixtures y dominio `example.invalid`).

### RF-15 — Calidad continua/compatibilidad (parte T-11): **CUMPLE**

- Tests nuevos offline (sin Spark, sin red, sin warehouse): `test_cv_recommender_site.py` (14, todos seleccionados por el filtro oficial) y `engine.test.mjs` (11 con `node --test`).
- Regresión de los 10 `test_cv_recommender_*.py`: **299 passed** (41 de contrato incluidos).
- Documentación: `docs/recommender/README.md` (arquitectura, contrato, privacidad, PDF, tests, límites `[NO VERIFICADO]`), `docs/dashboard/README.md` (contrato), `vendor/pdfjs/README.md` (versión/licencia/hashes).
- `AGENTS.md` intacto (`git diff --name-only AGENTS.md` vacío).

### 3. Workflow `.github/workflows/dashboard.yml` — **CUMPLE**

- `EXPORT_FILES` con `recommender.json` (línea 75); comentario de cabecera actualizado (líneas 6-13).
- Ensamblado exige `_site/recommender/index.html` (línea 96) además de index/dashboard.
- Descarga por bucle `curl --fail ...` con SAS (líneas 111-122): fichero ausente/vacío → fallo de `build`.
- Validación existente de `meta.json` intacta (líneas 134-175, `MAX_AGE_DAYS = 8`, JSON, `data_date`, futuro/antigüedad) y no se tocó el bucle de no-vacíos (127-133) ni los Parquet.
- Validación nueva antes de Pages: `python3 databricks_notebooks/cv_recommender/public_artifact_check.py "_site/data/recommender.json"` (línea 181), dentro del mismo paso con `set -euo pipefail` (126), antes de `configure-pages` (184) y `upload-pages-artifact` (187); `deploy` con `needs: build` (193); sin `continue-on-error` ni `|| true`.
- YAML parseado con `yaml.safe_load`: válido, `EXPORT_FILES` con 6 ficheros, 6 pasos en `build`, `deploy needs: build`, `continue-on-error` ausente.
- Test de contrato del workflow: `test_cv_recommender_site.py:149-189` (orden validación < configure < upload < deploy, sin máscaras, README con tokens del contrato).

### 4. Paridad, tests JS y límites de los tests — **CUMPLE** (con un `MENOR` de cobertura)

- `test_cv_recommender_site.py` (14 tests): workflow (3), validador/fixture/casos (4), PII/denylist (1), golden reproducible/spot-check core (2), allowlist/no PII (1), contrato estático JS (1), ejecución Node con skip documentado si no hay Node (1), privacidad estática + `pdf.js` vendorizado + README (2). Todos los nombres incluyen al menos una palabra clave del filtro oficial (14 passed también con `-k`).
- El test JS compara **exactamente** (`deepStrictEqual`) extracción e informe del core para los 19 `.txt` y el PII (`engine.test.mjs:116-157`), abstención sin señal (`159-169`), y los 7 PDFs (`171-198`: extracción normalizada + informe normalizado + informe completo con offsets/evidencia, regex `<skill> @ cv[start:end]`). Verifica `sha256(text)` y `sha256(redactPii(text))` contra los del core, config espejo (`90-97`), `Go`/`R` (`99-114`), Parquet de presentación con 16 ofertas (`219-251`), loader con doble de `fetch` y degradación (`253-303`), salario `ok`/abstención (`305-328`), redondeo Python (`330-337`) y guardas de privacidad (`338-362`).
- **¿Podría pasar con un motor incorrecto?** No para el camino por defecto: los golden se generan con el core Python (`generate_golden.py`, que importa `cv_recommender`), el test Python regenera y compara bytes con `golden.json` (`test_cv_recommender_site.py:359-384`) y hace spot-check directo contra `extract.extract_cv` + `report.build_report`; el test Node compara la salida completa del motor JS con esos golden (incluye skills, etiquetas/idioma/unknown_rate, top-5, puntuaciones, desglose, salario/abstención, evidencia y offsets). Los hashes de PDFs y artefacto/URLs se verifican.
- Límite detectado: los golden no ejercitan `preferences`/`filters`, la rama `rrf` ni `topK` distinto de 5 (ver hallazgo MENOR 2). Hice una comprobación ad hoc JS vs Python con 4 filtros (`country=ES`, `work_mode=Remote`, `seniority=Senior`, `min_salary_eur=50000`): **4/4 coinciden exactamente** (incluida abstención `no_candidates`), sin encontrar fallo; pero no queda cubierto en el repo.

### 5. Evidencia `evidence/t11-site.md` — **CUMPLE**

- Comandos/resultados revisados y reproducidos: `test_cv_recommender_site.py` filtrado y completo (14 passed; tiempos varían por entorno), `node --test` (tests 11 / pass 11 / fail 0 / skipped 0; duración local 1996.7932 ms vs 944.6685 ms del implementer, variación normal), `test_cv_recommender_contract.py` (41 passed), 10 `test_cv_recommender_*.py` (299 passed, 43.85s local vs 38.10s), validador `--today 2026-12-20` rc=0 y `--today 2026-12-25` rc=1 (`9 días (máximo 8)`), tamaño 21234 y texto de éxito idénticos, `git diff --check` rc=0, YAML válido con 6 pasos.
- Hashes y tamaños verificados: `golden.json` 270 367 bytes y SHA-256 `f458c7c90aed029128bb0f4932d6c77620378c0ea3d7837788354491001d3d83`; `pdf.min.mjs` 537 769 / `522ad2c8…f42`; `pdf.worker.min.mjs` 1 327 591 / `b4c8353d…7f31`; `LICENSE` 10 174 / `0d542e0c…4594`; total 1 875 534; cadena de versión `6.5.438` presente en `pdf.min.mjs`; `LICENSE` con texto Apache License 2.0; base64 → 6 946 bytes `PAR1…PAR1`.
- Matriz de 7 PDFs en la evidencia (tabla §5) coincide exactamente con `golden.json` (idioma, nº skills, abstención/motivo y top-5 por `job_id`, incluido `no_known_skills` en el PDF sin señal); `pdf_matrix` del golden coincide con la matriz de T-10.
- Límites y `[NO VERIFICADO]` honestos: artefacto real/export Spark, frescura real en fecha actual (el fixture caduca a los 8 días; `--today` inyectado), PDF cifrado/real/OCR, otros navegadores/rendimiento, despliegue real en Pages/Actions. Sin secretos, PII real ni rutas absolutas. Coste 0 € coherente con la naturaleza offline de los tests (no se ejecutó Databricks/Spark).
- Observación: la evidencia es conservadora con la paridad PDF (dice "extracción normalizada + informe normalizado"), pero el test además exige el informe completo con offsets (`engine.test.mjs:191`), lo que refuerza la afirmación.

### 6. Alcance — **CUMPLE**

- Solo T-11: 3 tracked modificados (workflow, README del dashboard, `docs/index.html`) + nuevos del ámbito; `specs/` solo añade `evidence/t11-site.md`; `tasks.md`, `convergence.md`, `evidence.md`, `spec.md`, `plan.md` intactos; `AGENTS.md` intacto; core Python previo intacto (`public_artifact_check.py` es el único `.py` nuevo en el paquete); sin `docs/data/` versionado; sin commit/push.
- Dependencia nueva: `pdf.js` 6.5.438 vendorizado (1 875 534 bytes, 3 ficheros) con `LICENSE` Apache-2.0 y `vendor/pdfjs/README.md` que documenta versión exacta, origen (`npm pack`), build legacy y hashes; sin `node_modules`/npm en el repo. Justificado en el README y aprobado por la tarea/spec (decisión 4 de T-01, plan §2.6, riesgos §5).
- Sin cambios en `requirements.txt` en T-11 (pypdf ya venía de T-10).

## 7. Comandos ejecutados y salida literal

```text
> python -m pytest databricks_notebooks/tests/test_cv_recommender_site.py -q -k "golden or parity or workflow or privacy or pdf"
..............                                                           [100%]
14 passed in 3.87s

> python -m pytest databricks_notebooks/tests/test_cv_recommender_site.py -q
..............                                                           [100%]
14 passed in 4.56s

> node --test docs/recommender/tests/engine.test.mjs
✔ engine config mirrors the versioned Python configs (5.8358ms)
✔ taxonomy is derived from the artifact and resolves Go/R case-sensitively (47.4598ms)
✔ golden parity for all synthetic text CVs matches the Python core (574.0377ms)
✔ golden parity for the synthetic PII sample and redaction before output (10.1652ms)
✔ golden parity for the no-signal cases yields explicit abstention (13.6938ms)
✔ golden parity and pdf matrix for all 7 synthetic PDFs with vendored pdf.js (682.1711ms)
✔ pdf extraction rejects invalid, empty and oversized inputs with Spanish errors (2.2294ms)
✔ presentation parquet fixture parses and enriches recommendations (18.4758ms)
✔ data loader reads fixed same-origin files and degrades presentation with a notice (15.6173ms)
✔ salary estimator reports range with n/coverage when the segment is sufficient (0.9215ms)
✔ rounding, determinism and pure module privacy guards (20.5435ms)
ℹ tests 11
ℹ suites 0
ℹ pass 11
ℹ fail 0
ℹ cancelled 0
ℹ skipped 0
ℹ todo 0
ℹ duration_ms 1996.7932
(avisos informativos de pdf.js en Node sobre @napi-rs/canvas y DOMMatrix/Path2D, solo renderizado)

> python -m pytest databricks_notebooks/tests/test_cv_recommender_contract.py -q
.........................................                                [100%]
41 passed in 1.43s

> python -m pytest databricks_notebooks/tests/test_cv_recommender_*.py -q   (los 10 ficheros)
299 passed in 43.85s

> python databricks_notebooks/cv_recommender/public_artifact_check.py .../artifact_fixture.json --today 2026-12-20
recommender.json válido: model_version=v20261216-1a2b3c4d, data_date=2026-12-16, schema_version=1, tamaño=21234 bytes.
rc=0

> python databricks_notebooks/cv_recommender/public_artifact_check.py .../artifact_fixture.json --today 2026-12-24
recommender.json válido: model_version=v20261216-1a2b3c4d, data_date=2026-12-16, schema_version=1, tamaño=21234 bytes.
rc=0

> python databricks_notebooks/cv_recommender/public_artifact_check.py .../artifact_fixture.json --today 2026-12-25
recommender.json inválido (1 hallazgo(s)); se aborta sin desplegar.
  - frescura: recommender.json está caducado: data_date=2026-12-16 tiene 9 días (máximo 8)
rc=1

> python databricks_notebooks/cv_recommender/public_artifact_check.py does-not-exist.json --today 2026-12-20
Validación imposible: no se pudo leer does-not-exist.json.
rc=2

> python databricks_notebooks/cv_recommender/public_artifact_check.py .../artifact_fixture.json   (hoy 2026-12-29)
recommender.json inválido (1 hallazgo(s)); se aborta sin desplegar.
  - frescura: recommender.json está caducado: data_date=2026-12-16 tiene 13 días (máximo 8)
rc=1

Casos manipulados (CLI, --today 2026-12-20):
  tampered.json (gate_status cambiado, hash viejo) -> content_sha256: no coincide con el hash canónico recalculado; rc=1
  forbidden.json (description_clean con valor sintético) -> 4 hallazgos (clave no permitida / denylist / internal_marker / hash); el valor NO aparece en la salida; rc=1
  broken.json ({not json) -> recommender.json no es un JSON válido; rc=1
  oversized.json (>2 097 152 bytes) -> tamaño: recommender.json supera el presupuesto de 2097152 bytes; rc=1
  --today 2026-99-99 -> rc=1, "month must be in 1..12" (ver MENOR 1)

> git log --oneline -2
ad6b6bc feat(cv): T-10 CLI match, privacidad, PDF y determinismo
3648f5d feat(cv): T-09 core de retrieval hibrido, ranking, salarios y reporte
> git branch --show-current
spec/017-cv-recommender
> git diff --check
rc=0 (sin salida)
> git status --short --untracked-files=all
M  .github/workflows/dashboard.yml
M  docs/dashboard/README.md
M  docs/index.html
?? (22 ficheros nuevos del ámbito T-11 + specs/017-CV-Recommender/evidence/t11-site.md)

YAML (.github/workflows/dashboard.yml):
YAML OK; EXPORT_FILES: fact_offers.parquet fact_offer_skills.parquet dim_skill_list.parquet dim_calendar.parquet meta.json recommender.json;
build steps: 6; deploy needs: build; continue-on-error: False

Comprobación ad hoc de filtros JS vs Python (sin modificar el repo):
PY work_mode  top [12, 06, 07, 02, 09] == JS work_mode top [12, 06, 07, 02, 09]
PY seniority  top [12, 07, 02, 09]     == JS seniority top [12, 07, 02, 09]
PY min_salary top [11, 07, 02, 01, 08] == JS min_salary top [11, 07, 02, 01, 08]
PY country    abstained/no_candidates  == JS country abstained/no_candidates
```

Regresión auxiliar fuera del ámbito (solo para descartar impacto de los ficheros nuevos en `docs/`): `python -m pytest databricks_notebooks/tests/test_catalog_metadata_docs.py -q -k docs_privacy_scan` → 1 failed preexistente en `docs/costs.md` (`identificador o valor real de ejemplo`), ya documentado en `evidence/t10-cli.md`; ese test no escanea `docs/recommender/`. No es hallazgo de T-11.

## 8. Hallazgos

```text
MENOR — databricks_notebooks/cv_recommender/public_artifact_check.py:39-41,84-86,165-186 — un `--today` inválido (p. ej. 2026-99-99) devuelve rc=1 y el mensaje en inglés "month must be in 1..12" en lugar de rc=2 con mensaje en español como documenta docs/dashboard/README.md:147-148 ("2 usage/IO"); el workflow no pasa `--today`, así que no afecta a Pages. Corrección esperada: en `main`, validar `--today` con argparse/`type` (o capturar `ValueError` de `_today_date` fuera de `validate_public_artifact`) y devolver 2 con mensaje en español.
MENOR — docs/recommender/tests/engine.test.mjs:116-198 — la paridad dorada cubre solo la consulta por defecto: no hay test versionado para `preferences`/`filters`, rama `rrf` ni `topK` distinto de 5 (la implementación existe en engine.js:594-649,788-804 y mi spot-check ad hoc de 4 filtros coincidió 4/4 con el core). Corrección esperada (seguimiento): añadir al golden un caso con filtros/preferencias (o un test Node con resultado esperado del core) para blindar esa rama.
MENOR — docs/recommender/tests/engine.test.mjs:1-363 y .github/workflows/dashboard.yml:90 — el test JS vive bajo `docs/recommender/tests/` y `cp -R docs/. _site/` lo publica en GitHub Pages; solo contiene marcadores sintéticos del banco de fixtures (dominio `example.invalid` y valores ficticios) y rutas relativas de repo, sin secretos ni PII real. Corrección esperada (si se quiere endurecer): excluir `recommender/tests/` de `_site` en el ensamblado o mover el test fuera de `docs/`.
INFO  — databricks_notebooks/cv_recommender/config/contract_v1.json:59-69 vs docs/recommender/engine.js:364-367 — `offer_index` es opcional en `model_required`; un artefacto sin `offer_index` pasaría el validador pero la página fallaría al iniciarse con error visible ("model.offer_index debe ser una lista no vacía"). Es decisión de contrato de T-02 y el validador reutiliza el contrato; opcional endurecer `model_required` en otra tarea.
INFO  — databricks_notebooks/cv_recommender/public_artifact_check.py:69-70,102-114 — duplica las comprobaciones de tamaño y `content_sha256` que ya hace `contract.validate_artifact` (contract.py:752-773); sin efecto funcional (los mensajes se deduplican), solo trabajo redundante.
INFO  — docs/recommender/data.js:13-17 y docs/dashboard/README.md:149-157 — la página usa el artefacto + `fact_offers.parquet` + `meta.json`; no lee `fact_offer_skills.parquet` ni `dim_skill_list.parquet` porque skills/categorías ya viajan en `model.skill_vocab`/`model.offer_index[].skill_ids`. Está documentado y no cambia el contrato del export; es una simplificación justificada respecto al listado de tasks.md:375-377.
INFO  — specs/017-CV-Recommender/evidence/t11-site.md:77 — la evidencia dice que para PDFs se compara "extracción normalizada + informe normalizado", pero engine.test.mjs:191 exige además el informe completo (offsets incluidos); la evidencia es conservadora respecto al test real.
```

No hay hallazgos `BLOQUEANTE` ni `MAYOR`.

## 9. Fallos y riesgos

- **Hechos verificados:** todos los tests anteriores en verde en este entorno (Python 3.11, Node v24.15.0), sin red ni Spark; hashes/tamaños de `pdf.js`, `LICENSE`, `golden.json` y del fixture Parquet coinciden con lo documentado; validador y workflow cubren JSON/versión/frescura/allowlist/denylist/hash/tamaño y abortan sin desplegar; escaneo de privacidad sin storage/red/analítica/terceros en el código propio; sin secretos, PII real ni rutas absolutas en los ficheros nuevos ni en la evidencia; sin cambios fuera de alcance; sin commit/push.
- **Riesgos residuales (no bloqueantes):** (a) paridad JS de filtros/preferencias/RRF no está en tests versionados (spot-check manual OK; ver MENOR 2); (b) `parquet.js` es un lector propio y el export real de Spark no se ha probado en local (el propio README/evidencia lo marcan `[NO VERIFICADO]` hasta T-14; degrada con aviso); (c) PDFs reales con columnas irregulares/fuentes incrustadas/OCR fuera de la paridad sintética; (d) el artefacto real publicado y el despliegue Pages no se han ejecutado (T-14); (e) `docs/recommender/tests/` se publica en `_site` (MENOR 3).
- **Suposiciones que no deben tomarse por hechas:** el proveedor/versión exacta del npm pack (no se consultó el registry por la restricción de no red) y la ejecución real en Chrome/Pages descrita en la evidencia (no reproducida por el verificador).

## 10. Qué no se pudo comprobar (`[NO VERIFICADO]`)

- `[NO VERIFICADO]` Origen exacto del paquete `pdfjs-dist@6.5.438` frente al registry npm y compatibilidad de `engines` (`>=22.13.0 || >=24`, solo en README) — sin red; se verificó versión `6.5.438` en `pdf.min.mjs`, hashes/tamaños y texto Apache-2.0 del `LICENSE`.
- `[NO VERIFICADO]` Prueba real en navegador descrita en `evidence/t11-site.md` §7 (Chrome 154 vía agent-browser, 0 peticiones de red durante el análisis, almacenamiento vacío, top-5/puntuaciones de UI, carga del PDF en UI) — no se lanzó navegador; coherencia contrastada con `golden.json` y el código (los top-5/puntuaciones citados coinciden con el core).
- `[NO VERIFICADO]` Ejecución real del workflow de GitHub Actions/Pages y CSP del sitio — solo validación estática + YAML + CLI del validador.
- `[NO VERIFICADO]` Artefacto real publicado (`promoted`, `data_date` fresco) y `fact_offers.parquet` real de Spark en `parquet.js` — no hay snapshot real local; los runs de T-07/T-08 no publicaron (gate rechazado).
- `[NO VERIFICADO]` Comprobación adicional local del implementer de `redact_pii` Python vs JS sobre 14 muestras (`t11-site.md:78`) — no está en el repo; sí está cubierta la paridad exacta de redacción sobre `pii_sample.txt` (hash del texto redactado en JS vs golden Python).
- `[NO VERIFICADO]` Aislamiento de red a nivel de sistema operativo para `node --test`: los tests no hacen peticiones externas (solo lecturas de ficheros; `fetch` está sustituido por un doble en el test del loader) y pasaron, pero no se aplicó un sandbox de red.
- `[NO VERIFICADO]` Suite completa `python -m pytest databricks_notebooks/tests -q` (gate de spec/T-13/T-15, no de T-11): no ejecutada por el timeout conocido y los 3 fallos preexistentes ajenos documentados en `evidence/t10-cli.md`; sí se ejecutó la suite del componente (10 ficheros `test_cv_recommender_*.py`, 299 passed) y la regresión de contrato.
- `[NO VERIFICADO]` Coste/factura real; coste 0 € coherente con los comandos ejecutados (sin Databricks/Spark/red).
- `[NO VERIFICADO]` `pdf.js` con PDF cifrado/real/OCR y otros navegadores/rendimiento con corpus real (la propia evidencia lo declara).

## 11. Traspasos y correcciones esperadas

- **Correcciones de esta tarea (antes o después del commit, a criterio del orquestador):** `MENOR 1` (`--today` inválido → rc=2 y mensaje ES, trivial), `MENOR 2` (añadir caso dorado con filtros/preferencias), `MENOR 3` (excluir `recommender/tests/` del `_site` o moverlo). Ninguno bloquea.
- **T-12:** sin dependencias nuevas; la página no usa LLM; los fixtures dorados no dependen de T-12.
- **T-13:** añadir a CI offline `node --test docs/recommender/tests/engine.test.mjs` (si el runner tiene Node >=22.13/24) y `test_cv_recommender_site.py`; proponer a la persona actualizar `AGENTS.md` con los comandos nuevos y la fuente de verdad de fixtures/config del motor; documentar regeneración de `golden.json` (requiere `pypdf` local para los PDFs) y mantenimiento de `pdf.js` vendorizado/config espejo. Investigar el fallo preexistente de `test_catalog_metadata_docs.py::test_docs_privacy_scan_has_no_secrets_or_pii` sobre `docs/costs.md` si sigue abierto.
- **T-14:** validar `public_artifact_check.py` en el workflow real con artefacto fresco; probar `parquet.js` contra `fact_offers.parquet` real de Spark; comprobar la página en Pages/CSP; medir rendimiento con el corpus real; registrar versión/fecha/coste.
- **T-15:** reflejar RF-13 en `convergence.md` (fuera del alcance de T-11) y revisar los `[NO VERIFICADO]`.

---

## Confirmación del delta (re-verificación independiente en contexto fresco)

- **Fecha:** 2026-12-29
- **Base:** rama `spec/017-cv-recommender`, HEAD `ad6b6bc`; T-11 sigue sin commitear en el worktree.
- **Veredicto del delta:** **PASA** — los 3 `MENOR` previos quedan cerrados; 0 `BLOQUEANTE`/`MAYOR` nuevos; 2 `INFO` nuevos; sin cambios fuera de alcance.
- **Modo:** solo lectura y tests locales sin red; no se modificó código ni tests; solo se añade esta sección (el informe previo queda intacto).

### MENOR previos — estado

| MENOR (informe previo) | Estado | Evidencia |
|---|---|---|
| 1. `--today` inválido devolvía rc=1 con mensaje en inglés | **CERRADO** | `public_artifact_check.py:32,35-49,91-94,179-184,198-200` (`_INVALID_TODAY_MESSAGE` fijo, sin interpolar el valor; `main` valida antes de leer el artefacto y devuelve 2; `validate_public_artifact` devuelve el mismo mensaje ES para llamadas directas). CLI: `--today 2026-99-99` → `Validación imposible: fecha de referencia inválida: usa el formato YYYY-MM-DD.`, rc=2; `--today not-a-date` → igual, rc=2; `--today 2026-12-20` rc=0; `--today 2026-12-25` rc=1 (`9 días (máximo 8)`). Test nuevo `test_cv_recommender_site.py:211-225` (4 entradas inválidas, stdout vacío, sin eco del valor ni `month must be`). |
| 2. Paridad dorada sin `preferences`/`filters`/`rrf`/`topK`≠5 | **CERRADO** | `generate_golden.py:55-63,136-211,253-289` (7 `scenario_cases` con `options` explícitas y llamada real al core `report.build_report(..., filters=..., top_k=..., retrieval_config=...)`); `golden.json` regenerado: **312 852 bytes**, SHA-256 `44f19b0e6a1dd1afdbc661ace5b0bc33c4d96c7c1af5612ce5fb3da4c9a72c82`; `engine.js:724,788-804,1240-1266` acepta `retrievalConfig` opcional; `engine.test.mjs:172-237` compara con `deepStrictEqual` el informe completo de los 7 escenarios y exige claves `country`/`work_mode`/`seniority`/`min_salary_eur`, `rrf`, abstención `no_candidates` y `top_k` 3/8; tests Python `test_cv_recommender_site.py:395-491` (reproducibilidad, spot-check `rrf_top3` contra el core, cobertura y conteos). |
| 3. `docs/recommender/tests/` se publicaba en Pages | **CERRADO** | `.github/workflows/dashboard.yml:91-93` (`cp -R docs/. _site/` y a continuación `rm -rf _site/recommender/tests`, antes de descargar/validar/empaquetar); test `test_cv_recommender_site.py:193-208` (orden, sin `continue-on-error`, el test JS sigue versionado, README con el comando); `docs/recommender/README.md:23,90-93` y `evidence/t11-site.md:9,41,67` coherentes; el único fichero de tests bajo `docs/recommender` es `tests/engine.test.mjs`. |

### Comprobaciones específicas del delta

- **Paridad de escenarios no vacía / sensible:** ejecuté en memoria (Node) los 7 escenarios comparando contra `golden.json`: los 7 coinciden con `deepStrictEqual`, y **0 de 7** coinciden si se ignoran las opciones (`filters`/`topK`/`retrievalConfig`/`query.preferences`). Salida literal: `scenario:preferences_location_seniority matches_golden= true ignoring_options_matches_golden= false` … `scenario:top_k_8 matches_golden= true ignoring_options_matches_golden= false`; `scenarios_where_ignoring_options_still_matches_golden 0`. La rama `rrf` produce puntuaciones distintas del `weighted_sum` (`hybrid` 0.35 vs 0.327049 en `synth-offer-12`), `filters_abstention` da `abstained=true`/`no_candidates`, y `top_k_8` devuelve 8 recomendaciones.
- **Generador determinista sin escribir el fichero versionado:** importé `generate_golden.py` y comparé `golden_bytes(build_golden())` con el `golden.json` versionado: `regen_len 312852`, `regen_sha 44f19b0e6a1dd1afdbc661ace5b0bc33c4d96c7c1af5612ce5fb3da4c9a72c82`, `match True` (sin escribir ni tocar el fichero). El test `test_golden_generator_is_reproducible_and_matches_core` hace la misma comprobación byte a byte y pasa.
- **El override no cambia el camino por defecto de la página:** `engine.js:724` y `:1240` usan `options.retrievalConfig || ENGINE_CONFIG.retrieval`; `engine_config.js:14` mantiene `retrieval_version: "retrieval_v1"` y el test Node de espejo con `config/retrieval_v1.json` pasa; `app.js:354-356` llama a `recommend(cvText, { applyUrls })` sin `retrievalConfig`. Los golden por defecto (19 `.txt` + PII + 7 PDFs, `engine.test.mjs:117-266`) siguen comparando exactos y su `report.retrieval_version` es `retrieval_v1`. La paridad previa no se rompe (12/12 Node, 17/17 sitio, 302/302 componente).
- **Workflow:** YAML válido; pasos de `build` en orden `Checkout → Ensamblar _site/ → Descargar el export → Validar el export descargado → Configurar Pages → Subir el artefacto del sitio`; `deploy needs: build`; `continue-on-error` ausente; `EXPORT_FILES` con 6 ficheros; `rm -rf _site/recommender/tests` en la línea 93, entre `cp` (91) y `test -f _site/recommender/index.html` (99).
- **Alcance:** `git status --short --untracked-files=all` = 26 entradas (3 tracked modificados + 22 nuevos de T-11 + `verifier-T-11.md`); `specs/` solo añade `evidence/t11-site.md` y este informe; `AGENTS.md` intacto (`git diff --name-only AGENTS.md` vacío); sin stage/commit (`git diff --cached --stat` vacío; HEAD `ad6b6bc`); `docs/data` ignorado por `.gitignore:33` y 0 ficheros versionados; sin secretos/rutas absolutas en lo nuevo (solo marcadores PII sintéticos `example.invalid` esperados en fixtures/tests y el comentario preexistente de formato SAS en la cabecera del workflow, sin valores reales).

### Comandos ejecutados y salida literal (delta)

```text
> python -m pytest databricks_notebooks/tests/test_cv_recommender_site.py -q -k "golden or parity or workflow or privacy or pdf"
.................                                                        [100%]
17 passed in 13.05s

> python -m pytest databricks_notebooks/tests/test_cv_recommender_site.py -q
.................                                                        [100%]
17 passed in 13.07s

> node --test docs/recommender/tests/engine.test.mjs
✔ engine config mirrors the versioned Python configs (3.187ms)
✔ taxonomy is derived from the artifact and resolves Go/R case-sensitively (23.0624ms)
✔ golden parity for all synthetic text CVs matches the Python core (220.9123ms)
✔ golden parity for the synthetic PII sample and redaction before output (3.1174ms)
✔ golden parity for the no-signal cases yields explicit abstention (3.0322ms)
✔ golden parity for preferences, filters, rrf and non-default topK scenarios (31.9774ms)
✔ golden parity and pdf matrix for all 7 synthetic PDFs with vendored pdf.js (295.8865ms)
✔ pdf extraction rejects invalid, empty and oversized inputs with Spanish errors (2.4909ms)
✔ presentation parquet fixture parses and enriches recommendations (18.4169ms)
✔ data loader reads fixed same-origin files and degrades presentation with a notice (16.6136ms)
✔ salary estimator reports range with n/coverage when the segment is sufficient (1.2882ms)
✔ rounding, determinism and pure module privacy guards (25.4751ms)
ℹ tests 12
ℹ suites 0
ℹ pass 12
ℹ fail 0
ℹ cancelled 0
ℹ skipped 0
ℹ todo 0
ℹ duration_ms 936.3305
(avisos informativos de pdf.js en Node: @napi-rs/canvas ausente y DOMMatrix/Path2D sin polyfill; solo renderizado)

> python -m pytest databricks_notebooks/tests/test_cv_recommender_contract.py -q
.........................................                                [100%]
41 passed in 3.32s

> (los 10 test_cv_recommender_*.py: $files = Get-ChildItem databricks_notebooks/tests/test_cv_recommender_*.py; python -m pytest @files -q)
302 passed in 90.08s (0:01:30)

> python databricks_notebooks/cv_recommender/public_artifact_check.py databricks_notebooks/cv_recommender/fixtures/synthetic_cvs/artifact_fixture.json --today 2026-99-99
Validación imposible: fecha de referencia inválida: usa el formato YYYY-MM-DD.
rc=2

> python databricks_notebooks/cv_recommender/public_artifact_check.py databricks_notebooks/cv_recommender/fixtures/synthetic_cvs/artifact_fixture.json --today not-a-date
Validación imposible: fecha de referencia inválida: usa el formato YYYY-MM-DD.
rc=2

> python databricks_notebooks/cv_recommender/public_artifact_check.py databricks_notebooks/cv_recommender/fixtures/synthetic_cvs/artifact_fixture.json --today 2026-12-20
recommender.json válido: model_version=v20261216-1a2b3c4d, data_date=2026-12-16, schema_version=1, tamaño=21234 bytes.
rc=0

> python databricks_notebooks/cv_recommender/public_artifact_check.py databricks_notebooks/cv_recommender/fixtures/synthetic_cvs/artifact_fixture.json --today 2026-12-25
recommender.json inválido (1 hallazgo(s)); se aborta sin desplegar.
  - frescura: recommender.json está caducado: data_date=2026-12-16 tiene 9 días (máximo 8)
rc=1

> python -c "... build_golden() + golden_bytes() vs golden.json ..."
regen_len 312852
regen_sha 44f19b0e6a1dd1afdbc661ace5b0bc33c4d96c7c1af5612ce5fb3da4c9a72c82
match True

> python -c "yaml.safe_load(.github/workflows/dashboard.yml)"
yaml_ok True
steps ['Checkout del repositorio', 'Ensamblar _site/ (docs/ + data/)', 'Descargar el export (curl + WEB_EXPORT_SAS)', 'Validar el export descargado', 'Configurar Pages', 'Subir el artefacto del sitio']
deploy_needs build
co False
export_files ['fact_offers.parquet', 'fact_offer_skills.parquet', 'dim_skill_list.parquet', 'dim_calendar.parquet', 'meta.json', 'recommender.json']

> git diff --check
rc=0 (sin salida)

> git log --oneline -1 / git branch --show-current
ad6b6bc feat(cv): T-10 CLI match, privacidad, PDF y determinismo
spec/017-cv-recommender
```

### Hallazgos nuevos del delta

```text
INFO — databricks_notebooks/cv_recommender/public_artifact_check.py:153-158 — `--max-age-days abc` devuelve rc=2 pero con el mensaje en inglés de argparse (`argument --max-age-days: invalid int value: 'abc'`); el workflow no usa esa opción y el `MENOR 1` previo solo pedía `--today`. Sin impacto funcional; traspaso opcional a T-13/T-14 si se quiere también mensaje en español en ese argumento.
INFO — databricks_notebooks/cv_recommender/fixtures/site_golden/generate_golden.py:55-63 — constante `SCENARIO_IDS` definida y no referenciada (los ids se declaran en `_scenario_specs()` y en los tests). Limpieza cosmética, sin efecto en la paridad ni en el golden.
```

No hay hallazgos `BLOQUEANTE` ni `MAYOR`. Los `INFO` del informe previo siguen vigentes sin cambios.

### Fallos, riesgos y `[NO VERIFICADO]` del delta

- **Hechos verificados:** los 3 `MENOR` están corregidos con tests que fallarían sin la corrección (el test de `--today` inválido comprueba rc=2, mensaje ES, stdout vacío y ausencia del valor; la paridad de escenarios compara el informe completo y falla si se ignoran las opciones; el test de ensamblado exige `rm -rf _site/recommender/tests` tras `cp` y antes de `upload-pages-artifact`). El override `retrievalConfig` es opt-in y no altera el camino por defecto (`retrieval_v1`). Sin cambios fuera de alcance ni artefactos huecos.
- **Riesgos residuales (no bloqueantes):** los mismos del informe previo (parquet real de Spark, PDFs reales/OCR, navegadores/rendimiento, despliegue real en Pages/CSP) y el `INFO` de `--max-age-days`.
- `[NO VERIFICADO]` Ejecución real del script `generate_golden.py` escribiendo dos veces el fichero (no se sobrescribió el versionado; se comprobó en memoria que la salida es byte a byte idéntica al `golden.json` versionado y la suite ejecuta el mismo chequeo byte a byte).
- `[NO VERIFICADO]` Ejecución real de GitHub Actions/Pages y prueba en navegador: no se ejecutaron (sin red/navegador), igual que en el informe previo; la corrección del workflow se validó de forma estática, con YAML parseado y su test.
- `[NO VERIFICADO]` Coste real; los comandos ejecutados no usan red, Spark ni warehouse (coste 0 € coherente).

### Traspasos

- **MENOR 1, 2 y 3:** cerrados; no requieren tarea posterior.
- **INFO nuevo `--max-age-days`:** traspaso opcional a T-13/T-14 (mensaje ES en argparse) y limpieza de `SCENARIO_IDS` en T-13/T-15; ninguno bloquea el commit de T-11.
- **T-12/T-13/T-14/T-15:** se mantienen los traspasos del informe previo (§11).

---

## Confirmación del delta EOL (re-verificación independiente en contexto fresco)

- **Fecha:** 2026-12-29
- **Base:** rama `spec/017-cv-recommender`, HEAD `473058a` (commit local de T-11, aún sin push); delta sin commitear sobre 5 ficheros (`.gitattributes`, `databricks_notebooks/tests/test_cv_recommender_site.py`, `specs/017-CV-Recommender/evidence/t11-site.md`, `specs/017-CV-Recommender/convergence.md`, `specs/017-CV-Recommender/evidence.md`).
- **Veredicto del delta EOL:** **PASA** — 0 `BLOQUEANTE`, 0 `MAYOR`; 1 `MENOR` documental y 1 `INFO` preexistente fuera de T-11; sin cambios fuera de alcance.
- **Modo:** solo lectura y tests locales sin red; no se modificó código ni tests; solo se añade esta sección (las secciones previas quedan intactas).

### Cobertura de `.gitattributes` frente a bytes hasheados/leídos en crudo

| Regla | Ficheros protegidos | Consumidores | Verificación |
|---|---|---|---|
| `docs/recommender/vendor/pdfjs/* -text` (`.gitattributes:7`) | `pdf.min.mjs`, `pdf.worker.min.mjs`, `LICENSE`, `README.md` | `test_cv_recommender_site.py:76-79,771-778` (SHA-256 y tamaño exactos) | `git check-attr text` → `unset` en los 4; hashes/tamaños reproducidos. |
| `databricks_notebooks/cv_recommender/fixtures/site_golden/* -text` (`.gitattributes:11`) | `golden.json`, `fact_offers_fixture.parquet.b64`, `pii_sample.txt`, `generate_golden.py` | `test_cv_recommender_site.py:466-469,477-481,603,617`; `generate_golden.py:245-250,294-304`; `engine.test.mjs:42,45,288-293` | `unset` en los 4; `golden_bytes(build_golden())` idéntico al `golden.json` versionado (312 852 bytes). |
| `databricks_notebooks/cv_recommender/fixtures/synthetic_cvs/*.txt -text` (`.gitattributes:15`) | los 19 `.txt` del banco | `test_cv_recommender_site.py:538-540`; `engine.test.mjs:119-122,192-194,302,402` (`sha256(text)` en crudo) | `unset` en los 19 (comprobado por el test vía glob y por `git check-attr` en `cv-ae-en.txt`); sin `\r`. |
| `databricks_notebooks/cv_recommender/fixtures/synthetic_cvs/*.json -text` (`.gitattributes:19`) | `artifact_fixture.json`, `apply_urls_fixture.json`, `manifest.json` | `test_cv_recommender_site.py:477-478,596,598`; `engine.test.mjs:324`; `generate_golden.py:294,300` | `unset` en los 3; `sha256` crudo coincide con `golden.json`. |
| `*.pdf binary` (`.gitattributes:2`, preexistente) | los 7 PDFs de `synthetic_cvs/pdf/` | `test_cv_recommender_site.py:583-585`; `engine.test.mjs:246-252` | `git check-attr text diff binary` → `unset/unset/set`; hash y bytes idénticos a HEAD. |
| Sin regla (correcto) | código y config: `docs/recommender/*.js`, `engine.test.mjs`, `public_artifact_check.py`, `config/*.json`, `generate_pdf_fixtures.py` | — | `text/diff/binary: unspecified`; ningún código marcado `binary`/`-diff`. `generate_golden.py` recibe `-text` por `site_golden/*`, pero `diff: unspecified` (el diff no se oculta). |

- **¿Falta alguna ruta hasheada de T-11?** No: todas las rutas que `test_cv_recommender_site.py` y `engine.test.mjs` hashean o comparan byte a byte (vendor pdf.js, `golden.json`, `.b64`, `pii_sample.txt`, los 19 `.txt`, `artifact_fixture.json`, `apply_urls_fixture.json` y PDFs) quedan cubiertas. `manifest.json` y `generate_golden.py` también quedan cubiertos por las reglas de su directorio.
- **Ayuda local sin red:** un `.gitattributes` con CRLF en un repo temporal también devuelve `text: unset` (Git tolera CRLF en `.gitattributes`), por lo que la futura conversión a CRLF del propio `.gitattributes` (no tiene `-text`) no rompe las reglas.

### El test nuevo (`test_cv_recommender_site.py:211-278`)

- Nombre `test_workflow_gitattributes_protect_hashed_fixtures_eol` incluye `workflow` (palabra clave del filtro oficial); 18/18 tests del fichero seleccionados por `-k "golden or parity or workflow or privacy or pdf"`.
- Offline: solo lee ficheros y ejecuta `git check-attr` local en subproceso; sin red. Sin `TODO`, `FIXME`, `assert True` ni `skip`.
- **Fallaría si** falta una regla requerida o no declara `-text` (`:228-230`), si una regla distinta de `*.pdf` usa `binary`/`-diff` (`:231-234`), si un fixture hasheado contiene `\r` (`:255-259`) o si `git check-attr text` no devuelve `unset` (`:263-278`). Si Git o `.git` no están disponibles, solo se omite la rama `check-attr`; el parseo de reglas y la comprobación de `\r` siguen ejecutándose. Las rutas literales requeridas hacen el test estricto (falla en cerrado si se renombra el patrón), aceptable.
- Cobertura del test: 4 ficheros vendor + 4 de `site_golden` + 3 JSON + los 19 `*.txt` (glob) + 1 PDF representativo (`*_paths`), alineada con lo hasheado.

### Bytes versionados intactos y alcance

- `git diff --stat` = solo 5 ficheros (`+123/-30`); ningún fixture ni fichero de `docs/recommender/vendor/` en el diff (`git diff --numstat -- databricks_notebooks/cv_recommender/fixtures docs/recommender/vendor` vacío).
- Comparados byte a byte `git show HEAD:<path>` frente al worktree para los 13 ficheros clave (pdf.js vendorizado, `golden.json`, `.b64`, `pii_sample.txt`, generador, 3 JSON de `synthetic_cvs`, `.txt` de muestra y PDF de muestra) y para todos los ficheros de `fixtures/` y `docs/recommender/vendor/`: **todos idénticos**, sin `\r` en HEAD ni en worktree. SHA-256: `pdf.min.mjs` `522ad2c83bc8…`, `pdf.worker.min.mjs` `b4c8353ded0d…`, `LICENSE` `0d542e0c8804…`, `golden.json` `44f19b0e6a1d…` (312 852 bytes).
- `git diff --name-only` = los 5 ficheros del delta; `git status --short --untracked-files=all` = 5 `M`; `git diff --cached --stat` vacío; `AGENTS.md`, `tasks.md`, `resources/`, T-12 no aparecían en el diff; `verifier-T-11.md` queda añadido por este anexo.
- `convergence.md` (`:53,:56,:460`, 18/303) y `evidence.md` (`:23`, 18/303 + protección EOL) coherentes con lo ejecutado; `cli.py convergence --check` → `Matriz de convergencia válida: 16 RF (En curso=6, Pendiente=2, Verde=8).` rc=0. `--require-green` da rc=1 como se espera (RF-13 `En curso` con `[NO VERIFICADO]`, gate de cierre en T-15, no de T-11).
- `evidence/t11-site.md` (§5 línea 97 y §6 líneas 106-110) coincide con lo ejecutado; escaneo propio de los 5 ficheros modificados: 0 secretos, 0 PII real, 0 rutas absolutas (solo marcadores sintéticos esperados en tests/fixtures).

### Comandos ejecutados y salida literal (delta EOL)

```text
> python -m pytest databricks_notebooks/tests/test_cv_recommender_site.py -q -k "golden or parity or workflow or privacy or pdf"
..................                                                       [100%]
18 passed in 9.07s

> python -m pytest databricks_notebooks/tests/test_cv_recommender_site.py -q
..................                                                       [100%]
18 passed in 9.52s

> node --test docs/recommender/tests/engine.test.mjs
✔ engine config mirrors the versioned Python configs (20.2422ms)
✔ taxonomy is derived from the artifact and resolves Go/R case-sensitively (85.5668ms)
✔ golden parity for all synthetic text CVs matches the Python core (793.5613ms)
✔ golden parity for the synthetic PII sample and redaction before output (12.5698ms)
✔ golden parity for the no-signal cases yields explicit abstention (9.6119ms)
✔ golden parity for preferences, filters, rrf and non-default topK scenarios (95.8222ms)
✔ golden parity and pdf matrix for all 7 synthetic PDFs with vendored pdf.js (640.6271ms)
✔ pdf extraction rejects invalid, empty and oversized inputs with Spanish errors (3.1237ms)
✔ presentation parquet fixture parses and enriches recommendations (23.481ms)
✔ data loader reads fixed same-origin files and degrades presentation with a notice (19.6526ms)
✔ salary estimator reports range with n/coverage when the segment is sufficient (1.6166ms)
✔ rounding, determinism and pure module privacy guards (25.7361ms)
ℹ tests 12
ℹ suites 0
ℹ pass 12
ℹ fail 0
ℹ cancelled 0
ℹ skipped 0
ℹ todo 0
ℹ duration_ms 2812.4592
(avisos informativos de pdf.js en Node: @napi-rs/canvas ausente y DOMMatrix/Path2D sin polyfill; solo renderizado)

> python -m pytest databricks_notebooks/tests/test_cv_recommender_contract.py -q
.........................................                                [100%]
41 passed in 1.20s

> python -m pytest databricks_notebooks/tests/test_cv_recommender_*.py -q   (los 10 ficheros)
303 passed in 35.12s

> git check-attr text -- docs/recommender/vendor/pdfjs/pdf.min.mjs databricks_notebooks/cv_recommender/fixtures/site_golden/golden.json databricks_notebooks/cv_recommender/fixtures/site_golden/fact_offers_fixture.parquet.b64 databricks_notebooks/cv_recommender/fixtures/site_golden/pii_sample.txt databricks_notebooks/cv_recommender/fixtures/synthetic_cvs/cv-ae-en.txt databricks_notebooks/cv_recommender/fixtures/synthetic_cvs/artifact_fixture.json docs/recommender/engine.js
docs/recommender/vendor/pdfjs/pdf.min.mjs: text: unset
databricks_notebooks/cv_recommender/fixtures/site_golden/golden.json: text: unset
databricks_notebooks/cv_recommender/fixtures/site_golden/fact_offers_fixture.parquet.b64: text: unset
databricks_notebooks/cv_recommender/fixtures/site_golden/pii_sample.txt: text: unset
databricks_notebooks/cv_recommender/fixtures/synthetic_cvs/cv-ae-en.txt: text: unset
databricks_notebooks/cv_recommender/fixtures/synthetic_cvs/artifact_fixture.json: text: unset
docs/recommender/engine.js: text: unspecified

> git diff --check
rc=0 (solo avisos informativos de Git en Windows "LF will be replaced by CRLF the next time Git touches it" sobre los ficheros modificados; sin errores de espacios)

> python databricks_notebooks/cv_recommender/cli.py convergence --check specs/017-CV-Recommender/convergence.md
Matriz de convergencia válida: 16 RF (En curso=6, Pendiente=2, Verde=8).
rc=0
```

### Hallazgos nuevos del delta

```text
MENOR — specs/017-CV-Recommender/evidence/t11-site.md:8 — la línea «Restricciones respetadas» afirma que no se modificaron `convergence.md`, `evidence.md` ni otras evidencias (solo se crea `t11-site.md`), pero este mismo delta modifica `convergence.md`, `evidence.md` y `evidence/t11-site.md`. Corrección esperada (1 línea, antes del commit o registrada): acotar la frase a la sesión de implementación inicial o actualizarla para reflejar la actualización de cierre/EOL. No afecta al código ni a los tests.
INFO — databricks_notebooks/cv_recommender/fixtures/valid/recommender.json:1 (y .gitattributes:19) — fuera del alcance de T-11: `test_cv_recommender_contract.py:47,163-164` compara `artifact_sha256`/`size_bytes` de `meta.json` contra el SHA-256 y tamaño crudos de `fixtures/valid/recommender.json`, que no tiene regla `-text` (`git check-attr text` → `unspecified`). Con `core.autocrlf=true` un checkout Windows limpio lo pondría en CRLF y esa aserción directa fallaría (aunque `contract.validate_pair` tolera la variante LF vía `contract.py:854-895`; comprobado en memoria: `validate_pair` con bytes CRLF → `[]`). Es preexistente desde T-02 y ajeno al delta; traspaso opcional a T-13 si se quiere ampliar `.gitattributes` con `databricks_notebooks/cv_recommender/fixtures/valid/recommender.json -text`.
```

No hay hallazgos `BLOQUEANTE` ni `MAYOR`. Los `INFO` de rondas previas siguen vigentes sin cambios.

### Fallos, riesgos y `[NO VERIFICADO]` del delta

- **Hechos verificados:** reglas `-text` aplicadas correctamente a todas las rutas hasheadas de T-11 y a ninguna de código como binaria/no-diff; fixtures y vendor idénticos a HEAD y sin `\r`; test nuevo relevante para el contrato EOL, offline y con palabra clave; 18/18 y 303/303 en verde, 12/12 Node; `convergence --check` rc=0; sin secretos/PII/rutas absolutas; sin cambios fuera de alcance.
- **Riesgos residuales (no bloqueantes):** (a) el `MENOR` documental de `t11-site.md:8`; (b) el `INFO` de `fixtures/valid/recommender.json` (preexistente, fuera de T-11); (c) los riesgos de T-11 ya registrados (artefacto real/export Spark, PDFs reales/OCR, navegadores/rendimiento, despliegue real en Pages/CSP).
- `[NO VERIFICADO]` Simulación de fallo eliminando una regla o introduciendo `\r` en un fixture: no se modificaron ficheros; el fallo se deduce de las aserciones (`test_cv_recommender_site.py:228-278`) y de `git check-attr` real.
- `[NO VERIFICADO]` Clon/checkout limpio en otro Windows con `core.autocrlf=true`: no ejecutado (requeriría clonar; sin red); se comprobó `core.autocrlf=true` (global), `git check-attr text` y `git ls-files --eol` (`i/lf w/lf attr/-text` en las rutas protegidas) y el comportamiento de Git con `.gitattributes` CRLF en un repo temporal local.
- `[NO VERIFICADO]` Red/PDF/navegador/Databricks/coste real: sin red ni Spark en esta verificación; coste 0 € coherente con los comandos ejecutados.

### Traspasos

- **Delta EOL:** apto para commit; el `MENOR` documental de `t11-site.md:8` puede corregirse en el mismo delta (1 línea) o registrarse para T-15.
- **T-13 (opcional):** añadir `fixtures/valid/recommender.json -text` si se quiere blindar `test_cv_recommender_contract.py:163-164` en checkouts Windows limpios (`INFO`).
- **T-12/T-13/T-14/T-15:** se mantienen los traspasos del informe previo (§11 y delta anterior).
