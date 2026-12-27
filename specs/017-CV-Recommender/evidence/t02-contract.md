# Contrato puro, validadores de artefacto y CLI base — T-02 (spec 017)

- **Fecha:** 2026-12-26 (incluye correcciones tras `verifier-T-02.md`)
- **Rama / worktree:** `spec/017-cv-recommender` · `talent-market-lens-017`
- **Alcance:** paquete `databricks_notebooks/cv_recommender/` (esquemas,
  contrato/validadores puros, checker de convergencia y CLI base), configuración
  versionada `contract_v1.json`, fixtures válidos/inválidos sintéticos, fixtures
  de convergencia y tests offline `test_cv_recommender_contract.py`.
- **Coste:** **0 €**. Solo librería estándar + `pytest` en tests; sin red, sin
  CLI de Databricks, sin SQL, sin runs/jobs, sin deploy y sin tocar el
  warehouse. No se ejecutó ningún comando contra el workspace.
- **Saneado:** sin PII, correos, teléfonos, tokens, SAS, API keys ni datos reales
  de `description_clean`. Los fixtures son sintéticos (`job-0001`, `job-0002`,
  dominio `.invalid`, teléfono inexistente `000000000`); los literales de
  patrones de denylist en tests se construyen por concatenación. Los fixtures
  inválidos solo usan la clave prohibida `description_clean` con un texto
  sintético como ejemplo de rechazo.

## 1. Ficheros creados

| Ruta | Contenido |
|---|---|
| `databricks_notebooks/cv_recommender/__init__.py` | Docstring del paquete puro. |
| `databricks_notebooks/cv_recommender/schema.py` | Esquemas puros stdlib (dataclasses + validadores que devuelven lista de errores) para `OfferProfile` (sin `description_clean` ni texto libre; nulables permitidos), `CvQuery` (skills con evidencia/posición y preferencias opcionales), `Recommendation` (incl. abstención salarial sin cifras), `EvalReport` y `ModelArtifactMeta` (`meta.json`; `metrics` estrictamente numérico). |
| `databricks_notebooks/cv_recommender/contract.py` | Carga estricta de JSON/config (`utf-8-sig`, sin claves duplicadas ni `NaN`/`Infinity`), `validate_config`, `validate_artifact(artifact, config, raw_bytes=None, today=None, meta=None)`, `validate_meta(meta, config, today=None, raw_bytes=None)`, `validate_pair`, hash canónico `content_sha256`, presupuesto de tamaño, allowlist, denylist de claves y escaneo de claves/valores sin eco de valores sensibles, tolerancia CRLF del checkout. |
| `databricks_notebooks/cv_recommender/convergence.py` | Checker offline de la matriz `RF → comando → evidencia → estado` (`check_convergence(path, require_green=False, required_rfs=None)`), estados con nota (`Pendiente \`[NO VERIFICADO]\` runtime` → `Pendiente`), duplicados/faltantes/placeholders/evidencia por estado. |
| `databricks_notebooks/cv_recommender/cli.py` | CLI base: `validate --config-dir <dir> [--artifact <json>] [--meta <json>]` y `convergence --check <md> [--require-green] [--config-dir <dir>]`; `main(argv=None)` y rc 0/1/2; `convergence --config-dir` valida la config y devuelve rc=2 legible si es inválida/ilegible; sin red ni escrituras. |
| `databricks_notebooks/cv_recommender/config/contract_v1.json` | Config versionada del contrato (límites, patrón de `model_version`, allowlists de artefacto/model/meta, denylist de claves/prefijos, exenciones de claves de vocabulario, patrones de valores con `numeric_only`, nombres y rutas fijados en T-02, RF requeridos). |
| `databricks_notebooks/cv_recommender/fixtures/valid/recommender.json` + `meta.json` | Fixture válido sintético pequeño (`data_date=2026-12-16`, `model_version=v20261216-1a2b3c4d`, `embedding_dim=4`): hashes y tamaño coherentes; `meta.json` en LF y `metrics` numérico. |
| `databricks_notebooks/cv_recommender/fixtures/invalid/{artifact_forbidden_key,artifact_unknown_key,meta_incoherent}.json` | Fixtures inválidos pequeños persistidos: clave prohibida, clave desconocida y `meta.json` con `artifact_sha256` incoherente. |
| `databricks_notebooks/tests/test_cv_recommender_contract.py` | 41 tests offline del contrato, esquemas, convergencia y CLI (41 desde la corrección de alcance del 2026-12-27: test de rechazo de `source_scraper` en `model.offer_index`). |
| `databricks_notebooks/tests/fixtures/cv_recommender/convergence_pending.md` + `convergence_green.md` | Matrices de convergencia para probar `--require-green` (no verde y verde/desviación aprobada). |
| `specs/017-CV-Recommender/evidence/t02-contract.md` | Esta evidencia. |

## 2. Decisiones y nombres definitivos fijados en T-02

- **Paquete y módulos creados:** `databricks_notebooks/cv_recommender/` con
  `schema.py`, `contract.py`, `convergence.py`, `cli.py`,
  `config/contract_v1.json`, `fixtures/valid/` y `fixtures/invalid/`. Tests en
  `databricks_notebooks/tests/test_cv_recommender_contract.py` (un solo paquete
  `tests`, sin colisión con scrapers).
- **Nombres definitivos del resto del paquete (tareas posteriores):**
  submódulos `taxonomy.py`, `extract.py`, `features.py`, `embedding.py`,
  `retrieval.py`, `ranking.py`, `salary.py`, `report.py`, `evaluate.py`,
  `mlflow_tracking.py`, `publish.py`, `monitor.py` y `llm_explain.py` dentro de
  `databricks_notebooks/cv_recommender/`; configuración versionada en
  `config/` (`contract_v1.json` y versiones posteriores de
  `ranking_v1.json`, `thresholds_v1.json` y aliases/taxonomía); banco sintético
  en `fixtures/synthetic_cvs/` para T-05. No se implementan en T-02.
- **CLI:** `python databricks_notebooks/cv_recommender/cli.py validate
  --config-dir <dir> [--artifact <json>] [--meta <json>]` y
  `... convergence --check <convergence.md> [--require-green] [--config-dir <dir>]`.
  Subcomandos definitivos previstos para tareas posteriores: `match`, `eval`,
  `model info` y `rollback` (además de `validate` y `convergence`). Códigos:
  `0` correcto, `1` hallazgos/contrato o matriz inválida/no verde (y config
  parseable pero inválida en `validate`, que la reporta como hallazgos), `2`
  error de uso o fichero/config ilegible o no parseable; en
  `convergence --config-dir`, config ilegible o inválida devuelve `2`.
- **Versiones:** `schema_version` inicial **`1`** (entero, congelado en
  `contract_v1.json` y en los esquemas); `model_version` con formato
  **`^v\d{8}-[0-9a-f]{8}$`** (p. ej. `v20261216-1a2b3c4d`; el sufijo de 8 hex
  lo derivará la publicación de T-04/T-07 a partir del contenido/commit).
- **Hashes:** `content_sha256` = SHA-256 del JSON canónico UTF-8 (`sort_keys`,
  separadores `,`/`:`, `ensure_ascii=False`) del artefacto excluyendo
  `content_sha256` y `trained_at`; `artifact_sha256` = SHA-256 de los bytes
  exactos publicados de `recommender.json`; ambos hex de 64 en minúsculas.
  **Tolerancia CRLF de checkout (M-3):** sin `.gitattributes`, en un checkout
  con `core.autocrlf=true` los bytes crudos pueden venir con `\r\n`; la
  coherencia de `artifact_sha256`/`size_bytes` acepta los bytes exactos o su
  variante normalizada `\r\n` → `\n`, exigiendo que hash y tamaño correspondan
  a la misma variante (documentado en comentario inglés en `contract.py`).
- **Presupuesto de tamaño:** techo duro `recommender.json` **2 097 152 bytes
  (2 MiB)** y `meta.json` **65 536 bytes (64 KiB)**; etiquetas de vocabulario
  ≤ 80 caracteres y texto escaneado (claves y valores) ≤ 120 caracteres. Se
  comprueban sobre los bytes exactos si se pasan (`raw_bytes`) o sobre la
  serialización canónica.
- **Allowlist/denylist:** allowlist cerrada de 14 claves de artefacto, 10
  subclaves de `model` (`offer_index` opcional; las otras 9 obligatorias) y 16
  claves de `meta.json` (`previous_version` opcional); denylist de claves
  normalizadas a minúsculas en cualquier nivel (incluye prefijos `description`
  y `raw_description`, `title`, `company_name`, `job_url`, `email`, `sas`,
  `token`, `must_have_evidence`, `ai_evidence`, etc.) y patrones de valores
  (correo, teléfono, `http://`, `https://`, `file://`, `abfss://`, `C:\`,
  `/Users/`, `sig=`, `sv=`, `sp=r`, `SharedAccessSignature`, `AccountKey=`,
  `BlobEndpoint=`, `Bearer `, prefijo `dapi`/`dose`, `-----BEGIN`, marcador
  interno `description_clean`/evidencia IA), más saltos de línea y longitud.
  Los errores describen ruta y tipo de hallazgo sin repetir valores sensibles.
  - **Precisión de teléfono (B-1/N-1):** `phone_digits` conserva sus límites
    `(?<![\d.])\d{9}(?![\d.])` para detectar teléfonos incluso pegados a letras
    (`cita600123123`), y los patrones telefónicos llevan `numeric_only: true`:
    no se aplican a campos hex declarados (`content_sha256`,
    `artifact_sha256`, `git_commit`) cuyo valor sea hex de 7–64; un teléfono en
    un campo de texto permitido (p. ej. `skill_aliases`) sigue rechazándose y
    un hash con racha de 9 dígitos sigue aceptándose.
  - **Escaneo de claves (M-2):** todas las claves de ambos documentos se
    escanean con las mismas reglas de longitud, saltos de línea y patrones que
    los valores, además de la denylist de nombres; el marcador interno se
    rechaza en cualquier posición (`x_description_clean` incluido). Todos los
    valores de texto se escanean en cualquier nivel; `gate_metrics` y
    `metrics` de `meta.json` deben ser objetos estrictamente numéricos y
    `embeddings` solo enteros, sin cadenas.
  - **Excepción de claves de vocabulario (M-1):** en mapas indexados por
    vocabulario canónico (`model.skill_aliases`, `model.bm25.idf`,
    `model.bm25.doc_freq`), una clave que coincide exactamente (sensible a
    mayúsculas) con un `name` de `model.skill_vocab` se admite si su minúscula
    está en `vocabulary_key_exemptions` (`["sas"]`, respaldado por
    `t01-gobierno.md` §3.4 «sin falsos positivos: los nombres de skills del
    catálogo son válidos»); el resto de la denylist (`description_clean`,
    `email`, `token`…) sigue prohibido como clave en cualquier sitio y `SAS`
    fuera de esos mapas se rechaza por allowlist/denylist.
- **Tabla ops:** nombre definitivo **`ops.recommender_runs`** (fijado en
  `contract_v1.json`). Las columnas definitivas y su declaración en
  `catalog_metadata`/inventario se difieren a T-08/T-13 (fuera del alcance de
  T-02).
- **Rutas de artefacto:** copia versionada
  **`gold/recommender_model/<version>/recommender.json`** y **`meta.json`**;
  copia pública **`${var.export_prefix}/recommender.json`** (dev
  `gold/web_export_dev/recommender.json`, prod `gold/web_export/recommender.json`),
  byte a byte igual a la versión publicada; `latest` es puntero lógico; no se
  publica `meta.json` del artefacto junto al `meta.json` del export.
- **Convergencia:** RF requeridos `RF-1`..`RF-16` configurables en
  `contract_v1.json` (`required_rfs`); estados `Pendiente`, `En curso`, `Verde`,
  `Desviación aprobada`, `Bloqueado`; evidencia obligatoria para `En curso`,
  `Verde` y `Desviación aprobada`; sin `--require-green` una fila `Pendiente`
  válida deja la matriz en `ok=True`; `--require-green` exige `Verde` o
  `Desviación aprobada`. Parsea tal cual `specs/017-CV-Recommender/convergence.md`
  (incluida la celda `Pendiente \`[NO VERIFICADO]\` runtime`). Con
  `--config-dir`, la config se carga y valida; si es ilegible o inválida se
  devuelve rc=2 con mensaje legible (M-3 menor).

## 3. Correcciones tras `verifier-T-02.md` (2026-12-26)

- **B-1/N-1:** patrón `phone_digits` restaurado a
  `(?<![\d.])\d{9}(?![\d.])` con `numeric_only` y exclusión de patrones
  numéricos en campos hex declarados; tests de regresión con hash canónico
  conteniendo `961663779` (sonda `seed=9`), `artifact_sha256` con racha de
  dígitos, `git_commit` de 9 dígitos y teléfono rechazado en `skill_aliases`
  (incluidos `cita600123123` e `id600123123`).
- **M-1:** exención de claves exactas de `model.skill_vocab` en mapas de
  vocabulario vía `vocabulary_key_exemptions: ["sas"]`; tests de `SAS` en
  `skill_aliases`/`bm25.idf`/`bm25.doc_freq` y rechazo de
  `description_clean`/`email`/`token` como clave y de `SAS` a nivel superior.
- **M-2:** escaneo de todas las claves y valores de texto; validación estricta
  de `gate_metrics`/`metrics` numéricos y `embeddings` enteros; tests de
  claves con correo/URL/longitud/salto de línea/marcador y tipos no numéricos.
- **M-3:** tolerancia CRLF coherente hash/tamaño en `contract.py`; test de
  bytes CRLF (par y CLI `validate --config-dir`) y de byte alterado que falla.
- **MENOR 1:** fixtures inválidos persistidos en `fixtures/invalid/` y test de
  rechazo (incl. CLI `--artifact`).
- **MENOR 2:** nombres definitivos futuros de módulos, subcomandos CLI,
  `config/` y `fixtures/synthetic_cvs/` documentados arriba.
- **MENOR 3:** `convergence --config-dir` valida la config y devuelve rc=2
  legible si es inválida o ilegible; `validate` devuelve rc=1 si la config es
  parseable pero inválida (la reporta como hallazgos) y rc=2 si no puede
  leerla/parsearla; test con config inválida, JSON malformado y directorio
  ausente en `convergence --config-dir`.

## 4. Decisiones abiertas / traspaso

- **PDF por CLI:** la vía técnica **no se decide en T-02** y **no se añade
  ninguna dependencia** (constitución: stack simple). Queda diferida a T-10,
  justificada/aprobada si implicara dependencia Python; el objetivo final sigue
  siendo el navegador con `pdf.js` vendorizado (T-11).
- **Umbrales de evaluación:** siguen sin cifras en T-02; se fijan en T-05 tras
  la línea base (`config/thresholds_v1.json`).
- **Payload del modelo:** la allowlist fija subclaves y tipos; `offer_index` es
  opcional y puede omitirse si el artefacto supera el presupuesto (T-04/T-11).
- **Columnas de `ops.recommender_runs`:** nombre de tabla fijado; columnas,
  `MERGE` fail-soft y declaración en metadata se implementan/verifican en
  T-08/T-13 (no se editó `catalog_metadata` en T-02).
- Siguen `[NO VERIFICADO]` los spikes de entorno/registry/permisos de T-06/T-07
  y la factura real; T-02 es 0 € y offline.

## 5. Comandos ejecutados y resultados

| Comando | Resultado |
|---|---|
| `python -m pytest databricks_notebooks/tests/test_cv_recommender_contract.py -q` | **41 passed** (40 tras correcciones de `verifier-T-02` + 1 de la retirada de `source_scraper`, 2026-12-27) |
| `python databricks_notebooks/cv_recommender/cli.py validate --config-dir databricks_notebooks/cv_recommender` | **rc=0** (config válida + 1 fixture válido) |
| `python databricks_notebooks/cv_recommender/cli.py convergence --check specs/017-CV-Recommender/convergence.md` | **rc=0** (`16 RF`, `Pendiente=16`) |
| `python databricks_notebooks/cv_recommender/cli.py convergence --check specs/017-CV-Recommender/convergence.md --require-green` | **rc=1 esperado** (16 hallazgos: estado `Pendiente` no es verde) |
| `python databricks_notebooks/cv_recommender/cli.py convergence --check databricks_notebooks/tests/fixtures/cv_recommender/convergence_green.md --require-green` | **rc=0** (`Verde=14`, `Desviación aprobada=2`) |
| `python databricks_notebooks/cv_recommender/cli.py convergence --check databricks_notebooks/tests/fixtures/cv_recommender/convergence_pending.md --require-green` | **rc=1 esperado** |
| `python -m pytest databricks_notebooks/tests -q` (antes de las correcciones; no reejecutada por ~55 min) | **926 passed, 5 skipped, 10 failed** (3281,60 s). Fallos ajenos a T-02 y de entorno/plataforma: 8 por `SocketTimeoutException: Timed out while waiting for the Python worker to connect back` en tests Spark existentes (`test_ai_gold` ×3, `test_data_quality` ×2, `test_dedup_job_offers` ×3) y 2 por CRLF/LF de YAML versionados en Windows (`test_genie_ontology_validate.py`). Las correcciones solo tocan `cv_recommender` y su test. |

- **Restricciones respetadas:** no se modificó ningún fichero fuera de
  `databricks_notebooks/cv_recommender/`,
  `databricks_notebooks/tests/test_cv_recommender_contract.py`,
  `databricks_notebooks/tests/fixtures/cv_recommender/` y
  `specs/017-CV-Recommender/evidence/t02-contract.md`; no se tocaron
  `.gitattributes`, `spec.md`, `plan.md`, `tasks.md`, `convergence.md` ni
  `evidence.md`; no se hicieron `git add` ni commit; sin red, sin CLI de
  Databricks, sin SQL y sin jobs/runs.
- **Corrección de alcance (2026-12-27):** por decisión de la persona,
  `source_scraper` sale del recomendador: fuera de `OFFER_PROFILE_OPTIONAL`/
  `OfferProfile`, de `OFFER_INDEX_ALLOWED` (el contrato lo rechaza como
  subclave no permitida en `model.offer_index`) y del fixture válido; sus
  hashes y tamaño (`content_sha256`, `artifact_sha256`, `size_bytes=3 170`) se
  recalcularon. `test_cv_recommender_contract.py` pasa a 41 tests. No cambia
  `contract_v1.json` ni el resto del contrato.
