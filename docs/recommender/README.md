# Recomendador de CV público (`docs/recommender/`)

Vista estática del sitio de Talent Market Lens (spec 017, T-11): procesa un CV
pegado o un PDF **solo en el navegador** y devuelve top-5 de ofertas con
evidencia, skills ausentes, desglose de puntuación, salario con `n`/cobertura o
abstención, `model_version` y `data_date`. Sin build, sin backend y sin
analítica de terceros: HTML + ES modules nativos.

## Ficheros

| Ruta | Contenido |
|---|---|
| `index.html` | Formulario (texto o `.txt`/`.pdf`), aviso de privacidad, resultados. Sin scripts externos ni import map. |
| `styles.css` | Estilos con la paleta del sitio. |
| `app.js` | Controlador de la UI: lee el CV en memoria, orquesta extracción/recomendación y renderiza con `textContent` (nunca `innerHTML` ni snippets de texto del CV). Carga `pdf.js` de forma perezosa solo si el CV es PDF. |
| `text.js` | Normalización ES/EN, `redactPii`, extracción determinista de skills con offsets, idioma y tasa de desconocidas. Réplica de `taxonomy.py`/`extract.py`. |
| `engine.js` | Recuperación híbrida BM25+coseno (`weighted_sum` y `rrf`; `skill_weighting` solo `uniform`, `idf` opcional no activo se rechaza), reranking versionado (`rerank_v1`/`rerank_v2`), salario con abstención e informe. Réplica de `retrieval.py`/`ranking.py`/`salary.py`/`report.py`, con redondeo decimal half-even como Python `round`. |
| `engine_config.js` | Parámetros versionados `retrieval_v1`/`rerank_v1`/`salary_v1` y `retrieval_v2`/`rerank_v2`, espejo de `databricks_notebooks/cv_recommender/config/`. El artefacto selecciona el juego por su `ranking_version` (`ranking_v1` → v1, `ranking_v2` → v2; un artefacto v1 antiguo hace rollback a v1 sin tocar código). El test Node comprueba igualdad con los JSON del core. |
| `pdf_text.js` | Extracción de texto PDF en memoria con el `pdf.js` vendorizado y las reglas de limpieza de `pdf_extract.py` (límites 5 MiB/50 páginas, cabeceras/pies repetidos, números de página solo multipágina, guiones de corte). |
| `parquet.js` | Lector Parquet mínimo sin dependencias para la presentación de `fact_offers.parquet` (SNAPPY/UNCOMPRESSED, PLAIN/RLE_DICTIONARY, columnas opcionales, data page v1/v2, tipos del export). Si no puede leer el export, la vista degrada con aviso. |
| `data.js` | Carga exclusivamente ficheros fijos del mismo origen (`../data/recommender.json`, `../data/meta.json`, `../data/fact_offers.parquet`). |
| `vendor/pdfjs/` | `pdf.js` 6.5.438 (build legacy, Apache-2.0): `pdf.min.mjs`, `pdf.worker.min.mjs` y `LICENSE`; versión, tamaños y hashes en `vendor/pdfjs/README.md`. |
| `tests/engine.test.mjs` | Tests offline `node:test` de paridad con los fixtures dorados (incluidos preferencias/filtros, `rrf` y `topK` no estándar), matriz de 7 PDFs, privacidad estática y Parquet. El workflow excluye `_site/recommender/tests` antes de empaquetar, así que los tests no se publican en Pages. |

## Datos y contrato

- **Artefacto (`../data/recommender.json`):** artefacto público versionado
  (`schema_version=1`, `model_version`, `data_date`, `content_sha256`,
  `model.skill_vocab`, `model.skill_aliases`, `model.embeddings`,
  `model.bm25`, `model.ranking_weights`, `model.offer_index`). Contrato
  completo y allowlist/denylist en
  `databricks_notebooks/cv_recommender/config/contract_v1.json` y
  `docs/dashboard/README.md`. El motor funciona **solo** con este artefacto:
  la taxonomía y los alias se reconstruyen de `skill_vocab`/`skill_aliases`
  (las formas sensibles a caja `Go`/`R` se derivan como en el core) y los
  perfiles de oferta de `offer_index`. El motor selecciona la versión de
  configs (`retrieval_v1`/`rerank_v1` o `retrieval_v2`/`rerank_v2`) según
  `ranking_version` del artefacto; `features_v2`/`ranking_v2` viven en el
  propio artefacto (`model.bm25`, `model.embeddings`, `model.ranking_weights`).
  El camino Python mantiene `get_default_*` en v1 y selecciona v2 de forma
  explícita por parámetro/CLI; la página replica el contrato del artefacto.
- **Export (`../data/`):** `meta.json` aporta la fecha del export; 
  `fact_offers.parquet` aporta solo presentación (`title`, `company_name`,
  `job_url` y pistas de ubicación/fecha) y los enlaces de aplicación. Si falta
  o no se puede leer, se muestra un aviso y las recomendaciones siguen
  funcionando con los campos del artefacto (`apply_url=null`). No se modifica
  el contrato del export; `fact_offer_skills`/`dim_skill_list` no se necesitan
  en cliente porque el artefacto ya incluye skills canónicas y categorías.
- **Workflow:** `.github/workflows/dashboard.yml` añade `recommender.json` a
  `EXPORT_FILES`, comprueba `_site/recommender/index.html` y valida el
  artefacto con `public_artifact_check.py` (JSON estricto, versión, frescura
  ≤ 8 días, allowlist/denylist, `content_sha256` recalculado y tamaño
  ≤ 2 MiB) antes de configurar/desplegar Pages; si falla, no despliega.

## Privacidad (matriz de red y almacenamiento)

| Operación | ¿Red? | Detalle |
|---|---|---|
| Cargar la página y el modelo | Sí, mismo origen | `GET` fijo a `../data/recommender.json`, `../data/meta.json`, `../data/fact_offers.parquet` (sin query, sin body, sin cookies: `credentials: "omit"`). |
| Cargar `pdf.js` al analizar un PDF | Sí, mismo origen | `import("./pdf_text.js")` → `vendor/pdfjs/pdf.min.mjs` y worker `vendor/pdfjs/pdf.worker.min.mjs`; sin CDN. |
| Leer el CV (texto pegado o fichero) | **No** | `File.arrayBuffer()` y `TextDecoder` en memoria; nunca se pasa a `fetch`, `XMLHttpRequest`, `sendBeacon`, `WebSocket`, URL, formulario ni worker remoto. |
| Procesar el CV | **No** | Extracción, redacción, recuperación, ranking y salario en el hilo de la página (o worker local de pdf.js). |
| Almacenar el CV | **No** | Sin `localStorage`, `sessionStorage`, `IndexedDB`, cookies, historial ni logs; los resultados no muestran texto libre del CV (solo skills canónicas, offsets `cv[start:end]` y campos de oferta). |
| Terceros/analítica | **No** | Sin scripts externos, fuentes, píxeles, telemetría ni analítica. |

`redact_pii` se aplica antes de extraer y de cualquier salida (correo,
teléfono, URL, DNI/NIE/SSN/pasaporte → `[EMAIL]`, `[PHONE]`, `[URL]`, `[ID]`).
Los errores son mensajes en español y no reproducen el contenido ni el nombre
del CV.

## PDF en el navegador

- `pdf.js` **6.5.438** build legacy vendorizado (Apache-2.0, LICENSE incluido;
  ver `vendor/pdfjs/README.md`). Motivo del build legacy: funciona igual en
  navegadores modernos y en Node 24 para los tests de paridad.
- Límites y limpieza equivalentes a la CLI: 5 MiB, 50 páginas, rechazo de PDF
  vacío/cifrado/sin texto (OCR no soportado en v1), extracción de líneas por
  `getTextContent()` + `hasEOL`, limpieza de cabecera/pie repetidos (2
  primeras/últimas líneas presentes en ≥ 2 páginas), números de página solo
  en PDF multipágina, unión de cortes `letra-\nletra` y eliminación de guion
  blando.
- La matriz sintética de 7 PDFs de T-10 (`fixtures/synthetic_cvs/pdf/`) se
  procesa con `pdf.js` en los tests y se contrasta con los fixtures dorados
  del core Python.

## Tests y comprobación local

Desde la raíz del repositorio:

```text
node --test docs/recommender/tests/engine.test.mjs
python -m pytest databricks_notebooks/tests/test_cv_recommender_site.py -q -k "golden or parity or workflow or privacy or pdf"
```

Los tests JS viven en `docs/recommender/tests/` (solo en el repo); el paso de
ensamblado de `.github/workflows/dashboard.yml` ejecuta
`rm -rf _site/recommender/tests` antes de empaquetar, de modo que el directorio
de tests no se publica en GitHub Pages.

Requiere un Node compatible con `pdf.js` 6.5.438 (probado con Node 24;
`engines` del paquete: `>=22.13.0 || >=24`). El test Node comprueba:
configuración espejo (v1 y v2), taxonomía desde el artefacto
(`Go`/`R` sensibles a caja), paridad exacta de extracción e informe para los 19
CV sintéticos `.txt`, caso sintético de PII, abstención sin señal, matriz de 7
PDFs con `pdf.js` y paridad normalizada (skills/idioma/top-5/puntuaciones/
salario/abstención), muestra variada del banco v2 (13 casos de
`calibration`/`validation`, nunca `test`), rollback `ranking_v1`, rechazo de
versiones no soportadas y de `skill_weighting="idf"`, lectura del fixture
Parquet de presentación, límites de PDF, redondeo y ausencia de APIs de
red/almacenamiento en los módulos puros.
Si Node no está disponible en un entorno, el test Python lo marca como
`skip` documentado y mantiene las comprobaciones estáticas de contrato.

Prueba local con servidor estático (datos sintéticos en `docs/data/`, que está
gitignored):

```text
python -m http.server 8000 --directory docs
# http://localhost:8000/recommender/
```

## Fixtures dorados

- Generador: `databricks_notebooks/cv_recommender/fixtures/site_golden/generate_golden.py`
  (stdlib + core Python; los casos PDF usan `pdf_extract` con `pypdf` como la
  CLI). Selecciona los configs v2 de forma explícita según la
  `ranking_version` del artefacto (equivalente al motor JS). Regenerar con:
  `python databricks_notebooks/cv_recommender/fixtures/site_golden/generate_golden.py`.
- Artefacto fixture: `fixtures/synthetic_cvs/artifact_fixture.json` se
  regenera con
  `python databricks_notebooks/cv_recommender/fixtures/synthetic_cvs/generate_artifact_fixture.py`
  (`features_v2` + `ranking_v2`, misma metadata sintética `2026-12-16`).
- Salida versionada (`site_golden_v2`): `golden.json` (19 CV `.txt`, 7 PDFs de
  la matriz de T-10, 1 caso PII sintético, 8 escenarios de
  `preferences`/`filters`/`rrf`/`top_k` no estándar con abstención
  `no_candidates`, 13 casos variados del banco v2 de `calibration`/`validation`
  —nunca `test`— y 2 casos de rollback `ranking_v1`), con `extraction`,
  `report` canónicos del core, `report_normalized` (sin offsets dependientes de
  la extracción PDF) y hashes.
- `fact_offers_fixture.parquet.b64` es un Parquet sintético (PyArrow, 16
  ofertas del fixture) con `title`/`company_name`/`job_url` `example.invalid`
  para probar el enriquecido de presentación; no contiene datos reales.

## Límites conocidos (`[NO VERIFICADO]` donde aplica)

- PDF escaneado/solo imagen requiere OCR: fuera de v1 (error claro).
- PDF reales con columnas irregulares, fuentes incrustadas o texto dividido en
  muchos spans pueden producir una reconstrucción de líneas distinta a
  `pypdf`; la paridad exacta de offsets solo está verificada en la matriz
  sintética (skills, idioma, top-5, puntuaciones y salario sí se contrastan).
- El lector Parquet cubre el esquema plano del export (`fact_offers`) con
  SNAPPY/UNCOMPRESSED y PLAIN/RLE_DICTIONARY; una variación de codificación o
  un esquema anidado degrada con aviso a presentación solo del artefacto.
  Solo se ha probado con Parquet sintéticos (PyArrow v1/v2, con/sin
  diccionario, uno y varios row groups); el export real de Spark no se ha
  podido probar en local (`[NO VERIFICADO]` hasta T-14).
- Corpus grande: el artefacto está limitado a 2 MiB; el rendimiento con 1 000
  ofertas reales en el navegador no se ha medido (`[NO VERIFICADO]`).
- Despliegue real en GitHub Pages y CSP del sitio: `[NO VERIFICADO]` hasta
  T-14; la vista no usa CDN ni scripts externos.
