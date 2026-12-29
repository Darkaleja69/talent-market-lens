# Página pública local-first, PDF en navegador y contrato del workflow — T-11 (spec 017)

- **Fecha:** 2026-12-29
- **Rama / worktree:** `spec/017-cv-recommender` · `talent-market-lens-017` (base `ad6b6bc`, T-10)
- **Alcance:** vista pública `docs/recommender/` (HTML + ES modules nativos, sin build), motor JS con paridad frente al core Python, `pdf.js` vendorizado, fixtures dorados + tests Node `node:test`, validador Python stdlib del artefacto público, integración en `.github/workflows/dashboard.yml`, enlace desde `docs/index.html`, contrato documentado en `docs/dashboard/README.md` y tests offline `test_cv_recommender_site.py`. Sin cambios en el core Python existente (`cv_recommender/*.py` previos intactos); solo se añade `public_artifact_check.py`. Sin tocar T-12 ni otras tareas.
- **Coste:** **0 €**. Sin Spark, sin SQL warehouse, sin CLI de Databricks, sin runs/deploy ni prod. Red usada solo para `npm pack pdfjs-dist@6.5.438` (paquete `pdf.js`) y para el servidor estático local `127.0.0.1` de la prueba de página. `pypdf`/PyArrow locales ya instalados se usaron solo para generar/leer fixtures sintéticos; no se añadieron dependencias al proyecto (salvo el `pdf.js` vendorizado, con su licencia).
- **Saneado:** sin PII real, secretos, tokens, SAS, correos ni rutas absolutas. CVs y ofertas sintéticos (`synth-offer-*`, URLs `example.invalid`); el caso PII sintético usa marcadores ficticios que se redactan a `[EMAIL]`, `[PHONE]`, `[URL]`, `[ID]` y no se reproduce en esta evidencia.
- **Restricciones respetadas:** en la implementación y correcciones no se modificaron `specs/.../spec.md`, `plan.md` ni otras evidencias (solo se crea/actualiza este `evidence/t11-site.md`; `tasks.md`, `convergence.md` y `evidence.md` se actualizan en el cierre del orquestador, incluido el delta EOL); no se modificó `AGENTS.md`; no hubo `git add`, commit, push, merge, tag ni deploy por parte de `implementer`.
- **Correcciones tras `verifier-T-11.md` (3 `MENOR`, sin `BLOQUEANTE`/`MAYOR`):** (1) `--today` inválido en `public_artifact_check.py` devuelve rc=2 con mensaje en español y sin eco de valores + tests CLI/directo; (2) `golden.json` amplía 7 escenarios con `preferences`/`filters` (`country`/`work_mode`/`seniority`/`min_salary_eur`), `rrf` y `top_k` no estándar (3 y 8) con abstención `no_candidates`, con paridad JS vs core y tests Python/Node; (3) el ensamblado del workflow excluye `_site/recommender/tests` (`rm -rf`) para no publicar el test JS, con test estático y documentación en `docs/recommender/README.md`.

## 1. Fuentes leídas

- `docs/constitution.md` y `AGENTS.md`.
- `specs/017-CV-Recommender/tasks.md` (bloque T-11, dependencias y puntos de parada), `spec.md` (RF-13, RF-2, RF-15, RF-1), `plan.md` (§2.1, §2.6, §5, §7 decisión 4), `evidence/t10-cli.md`, `evidence/t09-retrieval.md`, `evidence/t01-gobierno.md`, `convergence.md` (cierre T-10 y traspasos a T-11).
- Core Python replicado: `databricks_notebooks/cv_recommender/` (`taxonomy.py`, `extract.py`, `features.py`, `embedding.py`, `retrieval.py`, `ranking.py`, `salary.py`, `report.py`, `contract.py`, `schema.py`, `cli.py`, `pdf_extract.py`, `evaluate.py`), `config/*.json`, `fixtures/synthetic_cvs/` (19 `.txt`, 7 `.pdf`, `artifact_fixture.json`, `apply_urls_fixture.json`, `manifest.json`).
- Patrón estático del sitio: `docs/index.html`, `docs/dashboard/README.md`, `docs/dashboard/index.html`, `.github/workflows/dashboard.yml`.

## 2. Ficheros creados / modificados

| Ruta | Cambio |
|---|---|
| `docs/recommender/index.html`, `styles.css` | Vista pública en español, sin build, sin CDN/import map/analítica; formulario de texto y fichero (`.txt`/`.pdf`), aviso de privacidad y secciones de resultado. |
| `docs/recommender/app.js` | Controlador: lee el CV solo en memoria (`File.arrayBuffer()`/`TextDecoder` o textarea), carga `pdf.js` perezosamente solo para PDF, ejecuta el motor y renderiza con `textContent` (sin `innerHTML`, sin snippets de texto del CV). |
| `docs/recommender/text.js` | Normalización ES/EN (NFKD, diacríticos, espacios, offsets por punto de código), `redactPii` (URL, email, DNI/NIE/SSN/pasaporte, teléfonos), snippets, extracción greedy con límites de palabra, `Go`/`R` sensibles a caja, idioma y `unknown_rate`. Réplica de `taxonomy.py`/`extract.py`. |
| `docs/recommender/engine.js` | Recuperación híbrida BM25+coseno, fusión `weighted_sum`/`rrf`, filtros (`country`/`work_mode`/`seniority`/`min_salary_eur`), reranking versionado con desglose, evidencia `<skill> @ cv[start:end]`, salario con `n`/cobertura/abstención, informe `report_v1` y fachada `createRecommender`. `retrieve`/`buildReport` aceptan `retrievalConfig` opcional (usado por los tests de paridad para la rama `rrf`; la página usa `retrieval_v1`). Redondeo decimal half-even equivalente a `round()` de Python. |
| `docs/recommender/engine_config.js` | Parámetros `retrieval_v1`, `rerank_v1`, `salary_v1` espejo de `config/` (el test Node comprueba igualdad exacta con los JSON del core). |
| `docs/recommender/pdf_text.js` | Extracción PDF en memoria con `pdf.js` local: límites 5 MiB/50 páginas, cabecera/pie repetidos, números de página solo multipágina, guiones de corte, errores claros en español. |
| `docs/recommender/parquet.js` | Lector Parquet mínimo sin dependencias para la presentación de `fact_offers.parquet` (plano, SNAPPY/UNCOMPRESSED, PLAIN/RLE_DICTIONARY, opcionales, data page v1/v2, tipos del export). |
| `docs/recommender/data.js` | Carga solo ficheros fijos del mismo origen (`../data/recommender.json`, `../data/meta.json`, `../data/fact_offers.parquet`); degradación con aviso si falta el export de presentación. |
| `docs/recommender/vendor/pdfjs/` | `pdf.min.mjs`, `pdf.worker.min.mjs`, `LICENSE`, `README.md` (versión exacta, origen, licencia, tamaños y SHA-256). |
| `docs/recommender/README.md` | Arquitectura, contrato, privacidad, versión de `pdf.js`, comandos de test, exclusión de `_site/recommender/tests` en Pages y límites. |
| `docs/recommender/tests/engine.test.mjs` | 12 tests offline `node:test` de paridad dorada (texto, PII, PDF, escenarios de preferencias/filtros/`rrf`/`topK`), abstención, matriz PDF, límites PDF, Parquet, carga de datos y guardas de privacidad. |
| `databricks_notebooks/cv_recommender/public_artifact_check.py` | Validador stdlib del artefacto público (reutiliza `contract.py`/`contract_v1.json`) + CLI para el workflow; `--today` inválido devuelve rc=2 con mensaje en español sin eco. |
| `databricks_notebooks/cv_recommender/fixtures/site_golden/generate_golden.py` | Generador reproducible de fixtures dorados con el core Python (19 `.txt` + 7 PDFs + 1 PII sintético + 7 escenarios de `preferences`/`filters`/`rrf`/`top_k`). |
| `databricks_notebooks/cv_recommender/fixtures/site_golden/golden.json` | Fixtures dorados versionados (312 852 bytes; SHA-256 `44f19b0e…4c9a72c82`). |
| `databricks_notebooks/cv_recommender/fixtures/site_golden/pii_sample.txt` | CV sintético de prueba de redacción (sin PII real). |
| `databricks_notebooks/cv_recommender/fixtures/site_golden/fact_offers_fixture.parquet.b64` | Parquet sintético (base64, 9 386 bytes de texto; 6 946 bytes binarios) generado offline con PyArrow 24.0.0: 16 ofertas del fixture con `title`/`company_name`/`job_url` `example.invalid` y columnas del export. |
| `databricks_notebooks/tests/test_cv_recommender_site.py` | 18 tests offline (todos con palabra clave del filtro oficial) de workflow, validador, `--today` inválido, exclusión de tests en Pages, contrato EOL de `.gitattributes`, privacidad, PDF, golden (incluidos escenarios) y paridad Node. |
| `.gitattributes` | Reglas `-text` (sin conversión EOL en checkouts Windows con `core.autocrlf=true`) para `docs/recommender/vendor/pdfjs/*`, `databricks_notebooks/cv_recommender/fixtures/site_golden/*`, `…/fixtures/synthetic_cvs/*.txt` y `…/fixtures/synthetic_cvs/*.json`, cada una con comentario; `*.pdf binary` se mantiene y ningún `.js`/`.json` de código se marca binario. |
| `docs/index.html` | Enlace de navegación `recommender/` y entrada en la lista de vistas. |
| `docs/dashboard/README.md` | Sección `recommender.json` (allowlist/denylist, hash, tamaño ≤ 2 MiB, frescura ≤ 8 días, validación, enriquecido de presentación, degradación) y actualización del contrato de export. |
| `.github/workflows/dashboard.yml` | `EXPORT_FILES` incluye `recommender.json`; ensamblado copia `docs/`, excluye `_site/recommender/tests` (`rm -rf` con comentario) y comprueba `_site/recommender/index.html`; valida el artefacto con `public_artifact_check.py` antes de `configure-pages`/`upload-pages-artifact`; `deploy` sigue con `needs: build`. Sin cambios en la validación de `meta.json` ni en los Parquet. |
| `specs/017-CV-Recommender/evidence/t11-site.md` | Esta evidencia. |

## 3. `pdf.js` vendorizado

| Campo | Valor |
|---|---|
| Paquete / versión | `pdfjs-dist` **6.5.438** (exacta) |
| Licencia | **Apache-2.0** (`LICENSE` incluido, texto íntegro; 10 174 bytes) |
| Origen | `npm pack pdfjs-dist@6.5.438` en directorio temporal fuera del repo; sin `node_modules` ni dependencia npm en el proyecto |
| Build | `legacy` (funciona en navegadores modernos y en Node 24; el build no legacy falla en Node 24) |
| `pdf.min.mjs` | 537 769 bytes · SHA-256 `522ad2c83bc8a0010e7f0cc60d0892b77c8d2bf2c9702dc12288311d94270f42` |
| `pdf.worker.min.mjs` | 1 327 591 bytes · SHA-256 `b4c8353ded0d88d2e2009574a29eb4e0c3ff7e942ecdf51ef5f71566a9667f31` |
| `LICENSE` | 10 174 bytes · SHA-256 `0d542e0c8804e39aa7f37eb00da5a762149dc682d7829451287e11b938e94594` |
| Total vendorizado | **1 875 534 bytes** (3 ficheros) |

Integración: `pdf_text.js` importa `./vendor/pdfjs/pdf.min.mjs` por ruta relativa;
`GlobalWorkerOptions.workerSrc` apunta a
`new URL("./vendor/pdfjs/pdf.worker.min.mjs", import.meta.url)` (mismo origen);
`getDocument({ data, useWorkerFetch: false, isEvalSupported: false,
disableFontFace: true })`. Sin CDN ni `url:` remoto. `app.js` carga
`pdf_text.js` de forma perezosa solo cuando el CV es PDF.

## 4. Contrato del artefacto público y workflow

- **Validador (`public_artifact_check.py`):** stdlib + `contract.py`/`contract_v1.json`; comprueba JSON estricto UTF-8, objeto, tamaño ≤ **2 097 152 bytes**, `schema_version=1` y `model_version` `vYYYYMMDD-xxxxxxxx`, allowlist de artefacto y `model`, denylist de claves/valores (incluye `description_clean`, `title`, `company_name`, `job_url`, PII, URLs, secretos, rutas), `content_sha256` recalculado sobre el JSON canónico (sin `content_sha256`/`trained_at`), `data_date` no futura y frescura ≤ **8 días** UTC (mismo criterio que `meta.json`). Códigos: 0 válido, 1 artefacto inválido (aborta build sin desplegar), 2 uso/IO. `--today` inválido (formato no `YYYY-MM-DD` o fecha imposible) se valida en `main` antes de leer el artefacto y devuelve rc=2 con `Validación imposible: fecha de referencia inválida: usa el formato YYYY-MM-DD.` sin eco del valor; la función `validate_public_artifact` devuelve el mismo mensaje en español para llamadas directas. Mensajes en español sin eco de valores sensibles.
- **Workflow:** `EXPORT_FILES` pasa de 5 a 6 ficheros (`… meta.json recommender.json`) y se descarga a `_site/data/` con la misma SAS; el ensamblado copia `docs/`, ejecuta `rm -rf _site/recommender/tests` (los tests JS son solo del repo y no se publican en Pages) y exige `_site/recommender/index.html`; el paso «Validar el export descargado» mantiene la validación de `meta.json` y añade `python3 databricks_notebooks/cv_recommender/public_artifact_check.py "_site/data/recommender.json"` bajo `set -euo pipefail`; `configure-pages`/`upload-pages-artifact` van después y `deploy` tiene `needs: build`. Si falta, está vacío, caduca o no cumple: fallo del `build` y `deploy` no corre. `continue-on-error` ausente.
- **Export sin cambios de esquema:** no se añadieron columnas ni ficheros al export; `fact_offers_skills`/`dim_skill_list` no se usan en cliente porque el artefacto ya contiene `skill_vocab`/`skill_aliases`/`offer_index[].skill_ids`; `meta.json` y `fact_offers.parquet` se reutilizan tal cual (presentación y enlaces). Documentado en `docs/dashboard/README.md`.
- **Config del motor:** `engine_config.js` replica `retrieval_v1`, `rerank_v1` y `salary_v1`; el test Node compara con los JSON de `config/` (sin deriva).

## 5. Paridad con el core y fixtures dorados

- Generador reproducible:
  `python databricks_notebooks/cv_recommender/fixtures/site_golden/generate_golden.py`
  → `golden escrito: golden.json (312852 bytes; 19 txt + 7 pdf + 1 pii + 7 scenarios)`;
  dos ejecuciones consecutivas dan SHA-256 idéntico
  (`golden_sha256=44f19b0e6a1dd1afdbc661ace5b0bc33c4d96c7c1af5612ce5fb3da4c9a72c82`).
- Contenido: 19 casos `.txt` del banco sintético + 7 PDFs de la matriz de T-10 + 1 caso PII sintético + 7 escenarios (`scenario_cases`) con opciones explícitas; cada caso guarda `extraction` (skills con evidencia/offsets, idioma, `unknown_rate`, conteos), `report` canónico del core con `apply_urls_fixture.json` y `report_normalized` (sin offsets dependientes de la extracción) + hashes. El test Node compara extracción e informe **exactos** para los 19 `.txt` y el PII, y extracción normalizada + informe normalizado/completo para los PDFs (en la matriz actual también coincide el informe completo, offsets incluidos).
- **Escenarios de paridad (`scenario_cases`, 7):** `preferences_location_seniority` (`preferences` con `country=Spain`, `work_mode=Remote`, `seniority=Senior`), `preferences_min_salary` (`preferences.min_salary_eur=50000`), `filters_all` (`filters` con `country=Spain`, `work_mode=Hybrid`, `seniority=Mid-Senior`, `min_salary_eur=40000`), `preferences_filters_override` (`preferences` Ireland/Hybrid/Mid-Senior y `filters` que sobrescriben `country=Spain` + `min_salary_eur=40000`, con componente de ubicación 0,5), `filters_abstention` (abstención `no_candidates`), `rrf_top3` (`retrieval_config` con `fusion_method=rrf` y `top_k=3`) y `top_k_8` (`top_k=8`). El generador aplica las mismas opciones en el core (`report.build_report(..., filters=..., top_k=..., retrieval_config=...)`) y el test Node las reproduce con `buildReport(artifact, query, {applyUrls, filters, topK, retrievalConfig})`; ambos comparan el informe completo `deepStrictEqual` (incluidos desglose, salario/abstención, top-k y `apply_url`).
- Paridad verificada: mismos redondeos (half-even Python, p. ej. `0.0078125 → 0.007812` a 6 decimales, `2.675 → 2.67` a 2), mismo orden/desempates, misma resolución de skills (insensible a caja salvo `Go`/`R`, derivadas del artefacto por la ausencia de su forma normalizada en `skill_aliases`), mismos `cv_evidence_redacted`/`skill_spans`, salario/abstención y mensajes de abstención sin señal. `redact_pii` se aplica antes de extraer y antes de cualquier salida; el informe no contiene texto libre del CV. Comprobación adicional local de `redact_pii` Python vs JS sobre 14 muestras sintéticas (email, URL, teléfonos, DNI/NIE/SSN/pasaporte, `www`, `linkedin`, `mailto`, `R&D`/`Go`/`C++`/`.NET`/`CI/CD`): `samples 14 diffs 0`.
- **Matriz de 7 PDFs con `pdf.js` (legacy 6.5.438) frente al core (`pypdf`):**

| PDF sintético | `.txt` de paridad | Idioma | Skills | Abstención | Top-5 (`job_id`) | Paridad core |
|---|---|---|---:|---|---|---|
| `cv-ae-en-single-column.pdf` | `cv-ae-en.txt` | en | 9 | no | 12, 06, 14, 04, 11 | sí (skills/idioma/top-5/puntuaciones/salario/informe) |
| `cv-ml-es-two-columns.pdf` | `cv-ml-es.txt` | es | 9 | no | 10, 09, 08, 07, 01 | sí |
| `cv-de-en-sidebar-timeline.pdf` | `cv-de-en.txt` | en | 9 | no | 02, 01, 03, 14, 11 | sí |
| `cv-ds-ch-table.pdf` | `cv-ds-ch.txt` | en | 10 | no | 08, 09, 07, 10, 14 | sí |
| `cv-da-es-multipage-header-footer.pdf` | `cv-da-es.txt` | es | 11 | no | 04, 06, 05, 13, 15 | sí |
| `cv-de-es-hyphenation.pdf` | `cv-de-es.txt` | es | 11 | no | 01, 02, 14, 11, 12 | sí |
| `cv-no-signal-en-single-column.pdf` | `cv-no-signal-en.txt` | en | 0 | sí (`no_known_skills`) | — | sí |

  Cabecera/pie repetidos y numeración de página del PDF multipágina se eliminan;
  los cortes de palabra del PDF de guiones se unen (`Databricks`,
  `experiencia`); los 7 PDFs son sintéticos sin PII.
- **Integridad EOL en checkouts Windows:** con `core.autocrlf=true`, Git podría convertir a CRLF los fixtures nuevos y romper los hashes/bytes crudos de T-11. `.gitattributes` añade `-text` (sin conversión EOL; no `binary`, para que Git siga diffeando `.js`/`.json` de texto) a `docs/recommender/vendor/pdfjs/*` (hashes/tamaños de `pdf.min.mjs`, `pdf.worker.min.mjs` y `LICENSE` en tests), `databricks_notebooks/cv_recommender/fixtures/site_golden/*` (`golden.json` byte a byte, `.b64`, `pii_sample.txt`, generador), `…/fixtures/synthetic_cvs/*.txt` (`sha256(text)` en JS frente a hashes Python con `read_text`) y `…/fixtures/synthetic_cvs/*.json` (`artifact_fixture.json`/`apply_urls_fixture.json` hasheados en `golden.json`); los PDFs siguen cubiertos por `*.pdf binary`. El test `test_workflow_gitattributes_protect_hashed_fixtures_eol` parsea las reglas, comprueba ausencia de `\r` en los fixtures hasheados y (si Git está disponible) ejecuta `git check-attr text -- <rutas>` exigiendo `text: unset`. No se reescribió ningún byte versionado; como `-text` garantiza LF en clone limpio, el JS sigue leyendo bytes crudos sin normalización EOL adicional.

## 6. Comandos ejecutados y resultados literales

Entorno: Windows local, Python 3.11.9, Node v24.15.0, npm 11.12.1, Chrome 154
(vía `agent-browser 0.38.1`), sin Databricks ni red externa durante los tests.

| Comando | Resultado literal |
|---|---|
| `python -m pytest databricks_notebooks/tests/test_cv_recommender_site.py -q -k "golden or parity or workflow or privacy or pdf"` | `18 passed in 6.62s` |
| `python -m pytest databricks_notebooks/tests/test_cv_recommender_site.py -q` | `18 passed in 7.11s` |
| `node --test docs/recommender/tests/engine.test.mjs` | `tests 12`, `pass 12`, `fail 0`, `skipped 0` (`duration_ms 1684.1323`); avisos informativos de pdf.js en Node sobre `@napi-rs/canvas`/`DOMMatrix` (solo renderizado, no afectan a la extracción de texto) |
| `python -m pytest databricks_notebooks/tests/test_cv_recommender_contract.py -q` | `41 passed in 1.44s` |
| `python -m pytest` de los 10 `databricks_notebooks/tests/test_cv_recommender_*.py` | `303 passed in 42.86s` (285 previos + 18 nuevos) |
| `python databricks_notebooks/cv_recommender/public_artifact_check.py databricks_notebooks/cv_recommender/fixtures/synthetic_cvs/artifact_fixture.json --today 2026-12-20` | `recommender.json válido: model_version=v20261216-1a2b3c4d, data_date=2026-12-16, schema_version=1, tamaño=21234 bytes.` rc=0 |
| `python databricks_notebooks/cv_recommender/public_artifact_check.py … --today 2026-12-25` | `recommender.json inválido (1 hallazgo(s)); se aborta sin desplegar.` + `frescura: recommender.json está caducado: data_date=2026-12-16 tiene 9 días (máximo 8)` rc=1 |
| `python databricks_notebooks/cv_recommender/public_artifact_check.py … --today 2026-99-99` | `Validación imposible: fecha de referencia inválida: usa el formato YYYY-MM-DD.` rc=2 (stdout vacío, sin eco del valor; también rechazados `20261220`, `not-a-date`, `2026-02-30` en test) |
| `python databricks_notebooks/cv_recommender/fixtures/site_golden/generate_golden.py` | `golden escrito: golden.json (312852 bytes; 19 txt + 7 pdf + 1 pii + 7 scenarios)`; segunda ejecución con SHA-256 idéntico (`44f19b0e6a1dd1afdbc661ace5b0bc33c4d96c7c1af5612ce5fb3da4c9a72c82`) |
| `git check-attr text -- docs/recommender/vendor/pdfjs/pdf.min.mjs databricks_notebooks/cv_recommender/fixtures/site_golden/golden.json databricks_notebooks/cv_recommender/fixtures/synthetic_cvs/cv-ae-en.txt` | `…pdf.min.mjs: text: unset`, `…golden.json: text: unset`, `…cv-ae-en.txt: text: unset` |
| `git diff --check` | rc=0 (solo avisos informativos de Git en Windows `LF will be replaced by CRLF the next time Git touches it` sobre `.gitattributes`/test/evidencia; sin errores de espacios) |
| `yaml.safe_load(.github/workflows/dashboard.yml)` (comprobación local auxiliar) | YAML válido; `EXPORT_FILES` con 6 ficheros; 6 pasos en `build`; `deploy needs: build` |

Cobertura de `test_cv_recommender_site.py` (18 tests, todos seleccionados por
el filtro oficial): workflow (`EXPORT_FILES`, ensamblado de la vista,
`rm -rf _site/recommender/tests` antes de empaquetar, validador antes de
Pages/deploy, YAML y sin `continue-on-error`), contrato `.gitattributes`
(reglas `-text` obligatorias para vendor/site_golden/`*.txt`/`*.json`, sin
`binary`/`-diff` salvo `*.pdf`, ausencia de `\r` en fixtures hasheados y
`git check-attr text` = `unset` si Git está disponible), CLI del validador
(códigos 0/1/2, caducado 9 días vs límite 8, JSON roto, ausente, `--today`
inválido rc=2 en español sin eco y sin mensaje en inglés), validador
stdlib/offline (AST), casos válidos/límite 8 días/futuro/hash alterado/tamaño
>2 MiB/vacío/JSON roto/no objeto/UTF-8 inválido/`schema_version`/
`model_version`/clave obligatoria ausente, claves prohibidas
`description_clean`/`title` sin eco de valores), generador dorado reproducible
y spot-check con el core (incluido un escenario `rrf`), escenarios
`preferences`/`filters`/`rrf`/`top_k` con claves cubiertas, validación de
recomendaciones y abstención `no_candidates`, cobertura de 19 `.txt` + 7 PDF +
1 PII + no señal, allowlist del artefacto y ausencia de texto interno/PII en
fixtures, contrato estático del test JS, ejecución Node con skip documentado si
no hay Node (o versión <22.13), escaneo estático de privacidad (sin
CDN/analítica/scripts externos/`localStorage`/`sessionStorage`/`indexedDB`/
`sendBeacon`/`XMLHttpRequest`/`WebSocket`; `fetch` solo en `data.js` a 3 rutas
fijas `../data/`; `app.js` sin `fetch`/`innerHTML`/`FormData`/`URLSearchParams`/
`snippet`; redacción antes de extracción en la fachada; módulos puros sin red),
`pdf.js` vendorizado con hashes/licencia/worker local y límites, y README.

## 7. Prueba local con servidor estático (fixtures sintéticos)

Servidor: `python -m http.server 8765 --bind 127.0.0.1 --directory docs`.
Datos sintéticos colocados en `docs/data/` (gitignored, no versionados):
`recommender.json` = `artifact_fixture.json` (21 234 bytes),
`meta.json` sintético (`data_date=2026-12-16`, `mode=full`, 287 bytes),
`fact_offers.parquet` = decodificación base64 del fixture de presentación (6 946 bytes).

Se sirvieron con HTTP 200 (HEAD/GET locales): `/recommender/` (4 350 B),
`app.js`, `data.js`, `engine.js`, `engine_config.js`, `text.js`, `pdf_text.js`,
`parquet.js`, `styles.css`, `vendor/pdfjs/pdf.min.mjs` (537 769 B),
`vendor/pdfjs/pdf.worker.min.mjs` (1 327 591 B), `/data/recommender.json`
(21 234 B), `/data/meta.json` (287 B), `/data/fact_offers.parquet` (6 946 B).
Se añadió `<link rel="icon" href="data:,">` para evitar la petición por defecto
de `favicon.ico`.

Prueba real en navegador (Chrome 154 vía `agent-browser 0.38.1`, sesión local):

- **Carga inicial:** cabecera `Modelo v20261216-1a2b3c4d · datos 2026-12-16 · export 2026-12-16`; estado `Listo. Pega el texto de tu CV o elige un fichero.`; sin errores de consola; `localStorage` y `sessionStorage` vacíos (`{}`). Peticiones iniciales solo al mismo origen (documento, CSS, módulos JS, `data/recommender.json`, `data/meta.json`, `data/fact_offers.parquet`).
- **CV de texto** (`cv-ae-en.txt` sintético pegado en el textarea): tras pulsar «Analizar CV», estado `Análisis completado en tu navegador. El CV no se ha enviado ni guardado.`; resumen con `v20261216-1a2b3c4d`, `2026-12-16`, `ranking=ranking_v1 · retrieval=retrieval_v1 · rerank=rerank_v1 · salary=salary_v1`, idioma `inglés`, 9 skills (`SQL`, `Python`, `BigQuery`, `Google Cloud`, `Data Engineering`, `Tableau`, `Looker`, `English`, `Spanish`) con referencias `@ cv[start:end]`; top-5 `synth-offer-12` (0.774533), `synth-offer-06` (0.588776), `synth-offer-14` (0.586111), `synth-offer-04` (0.510045), `synth-offer-11` (0.495055), con título/empresa/enlace del Parquet sintético (`Synthetic … role`, `Example …`, `https://example.invalid/offers/…`), skills coincidentes/ausentes, desglose y abstención salarial (`no_salary_data`/`insufficient_sample` con `n`/cobertura). **Peticiones de red durante el análisis: 0** (log vacío tras limpiar antes del clic). URL sin cambios (`/recommender/`), sin almacenamiento, sin errores de consola; el texto del CV no aparece en el resultado.
- **CV PDF** (`cv-ae-en-single-column.pdf` inyectado en el `<input type=file>` como `File` en memoria): el análisis carga solo por mismo origen `pdf_text.js`, `vendor/pdfjs/pdf.min.mjs` y `vendor/pdfjs/pdf.worker.min.mjs` (worker local); mismo resultado (9 skills, mismo top-5 y puntuaciones) y 0 peticiones con datos del CV; sin errores de consola.
- **CV sin señal** (`Available immediately and open to relocation.`): estado de abstención `no se han detectado skills del catálogo en el CV`, `Sin recomendaciones (abstención)`, 0 peticiones de red.
- **Privacidad observada:** durante todo el flujo el CV no aparece en URLs, cabeceras, cuerpos de petición, almacenamiento del navegador ni consola; solo se solicitaron recursos estáticos fijos del mismo origen.
- **Nota:** la prueba de navegador se ejecutó antes de las correcciones de verificación; estas no cambian el camino por defecto de la página (el override opcional `retrievalConfig` de `engine.js` solo se usa en los tests de paridad; el validador, el ensamblado del workflow y la documentación no afectan al runtime de la vista), y la paridad por defecto queda cubierta por los tests Node/Python posteriores.

## 8. Matriz de privacidad

| Operación | Red permitida | Evidencia |
|---|---|---|
| Cargar la vista | `GET` mismo origen: HTML, CSS, módulos JS | Prueba local + escaneo estático |
| Cargar modelo/datos | `GET` fijo sin query/body a `../data/recommender.json`, `../data/meta.json`, `../data/fact_offers.parquet` (`credentials: "omit"`, `redirect: "error"`) | `data.js` (1 única llamada `fetch`) + test Node con doble de `fetch` + red del navegador |
| `pdf.js` | `GET` mismo origen de `pdf_text.js` (perezoso), `vendor/pdfjs/pdf.min.mjs` y `pdf.worker.min.mjs` | Prueba PDF en navegador; hashes vendorizados |
| Leer/procesar CV | **Ninguna**; `File.arrayBuffer()`/`TextDecoder`/textarea en memoria | Cero peticiones tras analizar texto/PDF/no señal; `app.js` sin `fetch` |
| Persistencia | **Ninguna**: sin `localStorage`, `sessionStorage`, `IndexedDB`, cookies, historial, URL ni logs | Escaneo estático + almacenamiento vacío en navegador |
| Terceros/analítica | **Ninguna**: sin CDN, import map, fuentes, píxeles ni dominios de analítica | Escaneo estático de `docs/recommender/` (código propio; `pdf.js` vendorizado excluido del escaneo de terceros pero verificado por hash y ejecución local) |
| Salida | Solo skills canónicas, offsets, referencias `skill @ cv[start:end]`, campos de oferta; `redact_pii` antes de extraer; sin snippets en la UI | Test PII Node + `app.js` sin `snippet`/`innerHTML` |

## 9. Límites y `[NO VERIFICADO]`

- **Artefacto real publicado/export real de Spark:** `[NO VERIFICADO]`. No hay snapshot real local y los runs de T-07/T-08 no publicaron (gate rechazado). La prueba usa `artifact_fixture.json` (16 ofertas, `challenger`, `data_date=2026-12-16`) y un Parquet sintético. La lectura del Parquet real de Spark se probará en T-14; el lector `parquet.js` se validó localmente con Parquet sintéticos de PyArrow 24.0.0 (v1/v2, snappy/sin compresión, con/sin diccionario, uno y varios row groups) y degrada con aviso si no puede leerlo.
- **Frescura del fixture vs fecha actual:** `data_date=2026-12-16` supera 8 días a fecha 2026-12-29; el validador se comprobó con `--today` inyectado (límite 8 días aceptado el 2026-12-24; caducado con 9 días el 2026-12-25). El workflow real con un artefacto fresco no se ha ejecutado (`[NO VERIFICADO]` hasta T-14).
- **PDF reales/OCR:** fuera de v1; solo se ha probado la matriz sintética de 7 PDFs textuales. PDF cifrado/protegido: ruta de error implementada (`PasswordException` → mensaje español) pero no probada con un PDF cifrado real en JS (`[NO VERIFICADO]`); PDF escaneado/sin texto muestra error claro; PDFs reales con fuentes incrustadas/columnas irregulares pueden reconstruir líneas distinto a `pypdf` (la paridad estricta de offsets solo está verificada en la matriz sintética; hay comparación normalizada).
- **Navegadores/rendimiento:** prueba real solo en Chrome 154 local; otros navegadores (incluido el build legacy de `pdf.js`), móvil y rendimiento con artefacto real cercano a 2 MiB y ~1 000 ofertas quedan `[NO VERIFICADO]`.
- **Despliegue real en GitHub Pages/CSP y validación del workflow en Actions:** `[NO VERIFICADO]` hasta T-14. El workflow se validó estáticamente (texto y `yaml.safe_load`) y el validador por CLI/subproceso.
- **Licencia/versión de `pdf.js`:** confirmada Apache-2.0 con `LICENSE` vendorizado y versión exacta 6.5.438; compatibilidad futura con navegadores no verificada.
- **`AGENTS.md`:** no modificado (pendiente de aprobación de la persona; propuesta en T-13: documentar `node --test docs/recommender/tests/engine.test.mjs`, `public_artifact_check.py` y la regeneración de `golden.json`).

## 10. Traspasos

- **T-12 (LLM opcional):** sin cambios; la página no usa LLM ni red con el CV; los fixtures dorados no dependen de T-12.
- **T-13 (docs/CI):** añadir a CI offline `test_cv_recommender_site.py` y `node --test docs/recommender/tests/engine.test.mjs` (si el runner tiene Node); proponer a la persona actualizar `AGENTS.md` con los comandos nuevos y la fuente de verdad de fixtures/config del motor; documentar en runbook la regeneración de `golden.json` (requiere `pypdf` local para los casos PDF) y el mantenimiento de `pdf.js` vendorizado/config espejo.
- **T-14 (prod/real):** validar `public_artifact_check.py` en el workflow real con artefacto publicado fresco, probar `parquet.js` contra el `fact_offers.parquet` real de Spark, comprobar la página en Pages/CSP y medir rendimiento con el corpus real; registrar versión/fecha y coste.
- **T-15 (cierre):** reflejar RF-13 en `convergence.md` (fuera del alcance de esta tarea) y revisar límites `[NO VERIFICADO]`.
