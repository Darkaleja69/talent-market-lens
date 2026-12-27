# Gobierno, contrato inicial, línea base y spikes — T-01 (spec 017)

- **Fecha:** 2026-12-26
- **Rama / worktree:** `spec/017-cv-recommender` · `talent-market-lens-017`
  (base `bb000cd`, apertura de la spec sobre `main` `ad70ca9`)
- **Alcance:** cerrar las decisiones abiertas con la persona; documentar modelo
  de amenaza/privacidad y contrato inicial de datos y artefacto; línea base sin
  coste de `gold/pbi_export` / `gold/web_export` y de la spec 016; baseline de
  evaluación (idiomas ES/EN, vocabulario, tamaño del artefacto); spikes
  documentales de entorno, registry, bundle, workflow, `pdf.js` y `ops.*`.
- **Método y coste:** **0 €**. Solo lectura local de documentación y ficheros
  del repositorio; **sin red, sin CLI de Databricks, sin SQL, sin jobs, sin
  runs, sin deploy**. No se ejecutó nada contra el workspace y no se comprobó
  en vivo el estado del SQL warehouse (por construcción, 0 ventanas SQL y
  0 € en esta tarea).
- **Diff:** `evidence.md`, `evidence/t01-gobierno.md` y (en la continuación de
  corrección de `verifier-T-01`, 2026-12-26) la alineación documental de
  `spec.md`, `plan.md` y `tasks.md` con las decisiones confirmadas.
  `convergence.md` queda intacto.
- **Saneado:** sin tokens, SAS, API keys, correos, IDs de cuenta, PII de CV,
  `description_clean` ni datos de ejemplo reales. Las cifras son agregados
  públicos ya documentados en la spec 016.

## 1. Decisiones cerradas con la persona (2026-12-26)

| # | Decisión | Valor confirmado | Efecto en la implementación |
|---|---|---|---|
| 1 | Alcance de interfaz v1 | **Página pública + CLI local** | `docs/recommender/` (T-11) y `cv-match` (T-10); misma lógica pura y mismo artefacto para ambas. |
| 2 | Capa LLM opcional (T-12) | **Incluirla; desactivada por defecto; solo CLI**; redacción previa de PII; citas obligatorias a ofertas recuperadas; abstención si no hay evidencia; cap por llamada **≤ 0,05 €** y **cap mensual compartido ≤ 1 €/mes** con la spec 013 | Flag explícito `--explain-llm` (off por defecto); prompt/schema versionados; transporte inyectable para tests offline; contabilidad del gasto compartida con el libro de `ops.ai_extraction_runs` de la 013 (`month_to_date_eur`) para que 013 + 017 no superen 1 €/mes de tokens; sin LLM en la página. |
| 3 | Representación de embeddings | **Se permite `numpy` (aprobado)**, además de técnicas de Python puro (SVD/co-ocurrencia) | Justificación técnica en §5.1; spike de disponibilidad en runtime en §5.1 y §7; el core mantiene camino puro en stdlib y el adaptador no depende de `numpy` para CLI/navegador. |
| 4 | PDF | **Probar PDF por CLI en v1** para preparar el entorno y después en navegador con `pdf.js` vendorizado; **objetivo final: que funcione correctamente en el navegador** | T-10/T-11; la vía técnica de PDF en CLI (dependencia Python con justificación o extracción vía `pdf.js`/Node) queda como punto abierto en §8; el navegador usa `pdf.js` local, sin CDN. |
| 5 | Umbrales de evaluación | **`recall@10`, `precision@5`, cobertura y abstención se fijan en T-05** tras medir la línea base | No se inventan cifras en T-01; `config/thresholds_v1.json` y `eval --require-thresholds` en T-05; revisión de la persona en el punto de parada del bloque B. |
| 6 | Vídeo/demo | **Se decide en T-13/T-15** | No bloquea la implementación; no se graba ni se prepara en T-01. |
| — | Presupuesto operativo | **Techo ≤ 2 €** para toda la spec; **0 ventanas de SQL warehouse**; warehouse `STOPPED` antes y después de cualquier comprobación; **0 € de serving** (sin Vector Search ni Model Serving de pago); **0 € de tokens** por defecto | Cualquier gasto se anota en `docs/costs.md` cuando exista (T-07/T-08/T-14/T-13); deploy/run de prod requiere aprobación explícita (T-14). |

> Nota de coherencia documental (actualizada el 2026-12-26 tras
> `verifier-T-01`): la decisión 4 amplía el borrador inicial («PDF en CLI fuera
> de v1 salvo aprobación»). Esa aprobación y la de `numpy` ya están alineadas
> en `spec.md`, `plan.md` y `tasks.md`; la vía técnica concreta de PDF en CLI
> sigue como punto abierto en §8 para T-02/T-10.

## 2. Modelo de amenaza y privacidad (CV local-first)

### 2.1 Flujo del CV y reglas de privacidad

**CLI (`cv-match`, T-10):**

1. La persona indica una ruta local o pega texto; el fichero se lee **en
   memoria** (sin copiarlo al repo, a un directorio temporal ni a Delta/ADLS).
2. Se redactan en memoria los datos personales identificables (correo,
   teléfono, URL, identificadores como DNI/NIE/pasaporte/SSN, perfiles
   personales) **antes de cualquier salida o llamada opcional**.
3. Se extraen skills con evidencia y posición sobre el texto redactado; se
   construye `CvQuery` en memoria.
4. Retrieval/ranking determinista contra el artefacto y el export público; se
   emite el informe por stdout (JSON o texto estable) con skills coincidentes y
   ausentes, evidencia de porqué, salario con `n`/cobertura o abstención y
   enlace a la oferta.
5. El CV y el `CvQuery` se descartan al terminar; **no** se escriben en repo,
   Delta, ADLS, logs, evidencia, ficheros temporales, variables de entorno ni
   almacenamiento del navegador. Los errores y trazas no reproducen el texto
   del CV.
6. En modo determinista no hay peticiones de red. La capa LLM opcional (T-12)
   solo se activa con flag explícito, por CLI, y envía únicamente la consulta ya
   redactada y campos públicos de las ofertas recuperadas; nunca el CV crudo ni
   `description_clean`.

**Página pública (`docs/recommender/`, T-11):**

1. El texto o el PDF se leen en el navegador; el PDF se procesa en memoria con
   `pdf.js` **vendorizado** en el propio sitio (misma origen, sin CDN para el
   CV).
2. Extracción, retrieval, ranking e informe ocurren en el cliente con el mismo
   algoritmo que el core Python y el artefacto publicado.
3. No hay peticiones de red con contenido del CV (ni en URL, hash, query
   string, encabezados, cuerpo, WebSocket ni baliza), ni analítica/telemetría
   de terceros, ni `localStorage`/`sessionStorage`/`IndexedDB`/cookies para el
   CV. Las únicas descargas son los activos estáticos del sitio y los datos
   públicos del export/artefacto, sin carga útil del CV.
4. La evidencia mostrada se limita a fragmentos cortos redactados y posición;
   no se muestra ni persiste el CV completo.

**Límites fuera de alcance:** no se protege frente a una máquina, sistema
operativo, navegador o extensión comprometidos; no hay backend, autenticación
ni cuentas; no se persiste feedback ni historial (fuera de alcance de la spec).

### 2.2 Amenazas y controles

| Amenaza | Riesgo | Control de diseño | Comprobación prevista |
|---|---|---|---|
| Fuga del CV a logs, errores, evidencia o repo | Crítico | Lectura solo en memoria; sin `print`/logging del texto; errores genéricos; redacción previa a cualquier salida; fixtures sintéticos | Tests de privacidad y ausencia de PII; escaneo de evidencia; revisión de `verifier` |
| Persistencia en el navegador | Alto | Sin storage/cookies/URL; estado solo en memoria JS; sin analítica | Test estático/JS de la página (T-11) |
| Salida de red con el CV (CLI o página) | Crítico | Modo determinista sin red; tests con socket/monkeypatch; página solo descarga activos y datos públicos; LLM solo opt-in CLI con redactado | `test_cv_recommender_cli.py -k "privacy or no_network"`, test de página (T-11) |
| `description_clean` o texto interno de oferta en el artefacto público | Alto | `OfferProfile` sin ese campo; allowlist de claves; denylist; `title`/`company_name`/`job_url` no viven en el artefacto (se toman del export público); escaneo de cadenas | Validador de contrato y tests (T-02); auditoría del artefacto (T-04/T-07/T-11) |
| Evidencia de IA (`fact_offer_skills_ai.Evidence`) en el artefacto | Alto | Rama IA fuera del camino público v1; `Evidence` en denylist; el corpus público usa el puente determinista | Validador T-02; revisión T-04 |
| PII de CV real en fixtures, tests o evidencia | Crítico | CV sintéticos y datos agregados; sin ejemplos reales; redacción antes de salida | Tests y escaneo de `evidence/`; revisión `verifier` |
| PII/tokens/secretos/rutas en el artefacto | Alto | Allowlist cerrada; denylist de claves; patrones de secreto/PII/rutas/URL; límite de longitud y texto de una línea en vocabulario | Validador T-02; workflow T-11 |
| Capa LLM filtra el CV, alucina citas o se dispara de coste | Crítico / Alto | Off por defecto; solo CLI; redacción previa; citas verificadas contra ofertas recuperadas; abstención; cap por llamada y mensual compartido; transporte inyectable | Tests T-12 con dobles locales; revisión de `usage`/cap |
| `pdf.js` desde CDN o sin licencia | Medio | Vendorizado en `docs/recommender/` con versión exacta y licencia; sin CDN para el documento | Test de página y revisión T-11 |
| Artefacto manipulado o mezcla de versiones | Medio | Versión inmutable + `content_sha256`/`artifact_sha256`; gate; puntero `latest`; workflow valida hash y frescura | Tests T-02/T-07; workflow T-11 |
| Artefacto demasiado grande degrada la página | Medio | Techo 2 MiB, medición real, cuantización/recorte si hace falta; datos de oferta desde el export | Validador T-02; medición T-04/T-11 |
| Prompt injection desde CV u oferta en la capa LLM | Medio | Solo salida estructurada con citas a campos concretos; sin herramientas; abstención; validación estricta | Tests T-12 |

## 3. Contrato inicial de datos y artefacto

### 3.1 Fuentes de entrada y perfiles

La fuente de verdad para la inferencia pública (página y CLI) es el export
público `gold/web_export` (`gold/web_export_dev` en dev), que contiene 4 Parquet
+ `meta.json` y excluye `description_clean`. El pipeline interno lee `gold` con
Spark; si lee `gold/pbi_export`, **no** debe volcar ni copiar la columna
`description_clean` a ningún perfil, feature, artefacto o evidencia.

| Fuente / tabla | Columnas usadas por 017 | Público | Notas |
|---|---|---|---|
| `fact_offers` | `job_id`, `role_category`, `experience_level`, `location_country`/`GeoCountry`, `WorkModeBucket`, `SalaryMinAnnual_EUR`, `SalaryMaxAnnual_EUR`, `posted_date`, `employment_type`, `job_url` (solo presentación), `title`/`company_name` (solo presentación) | Sí en `web_export` (20 columnas) | `description_clean` y texto interno excluidos; `job_url`/`title`/`company_name` se muestran desde el export, no se copian al artefacto. `pbi_export` (50 columnas) es interno y no se usa como fuente del artefacto público. `source_scraper` sigue en `fact_offers`/gold/ELT/export como clave de deduplicación y columna pública de `web_export` (filtro/dimensión de origen), pero desde 2026-12-27 queda fuera del `OfferProfile` de 017 por decisión de la persona. |
| `fact_offer_skills` | `JobID`, `Skill` | Sí en `web_export` | Puente determinista; en el snapshot son pares `JobID+Skill` únicos. |
| `dim_skill_list` | `SkillName`, `SkillCategory` | Sí en `web_export` | Catálogo canónico parcial (95 skills en el snapshot). |
| `meta.json` del export | `data_date`, `generated_at`, `export_version`, `mode`, `tables`, `files` | Sí | Frescura y contrato del export; `mode` debe ser `full`. |
| `v_fact_offer_skills_all` / `fact_offer_skills_ai` | `Skill` con `source` | No en `web_export` | **v1 público usa solo `fact_offer_skills`** (paridad página/CLI y cobertura IA baja en el snapshot; fijado en `plan.md` §2.3). Incluir la rama IA exigiría cambio de contrato del export y aprobación (T-04+). |
| `ops.*` | `ops.recommender_runs` (nombre provisional) | No | Solo monitorización operativa; nunca features ni artefacto. |

**`OfferProfile` (interno; serialización solo con campos permitidos):**

| Campo | Tipo | Obligatorio | Origen / regla |
|---|---|---|---|
| `job_id` | string | Sí | `fact_offers.job_id` |
| `role_category` | string categórico | Sí | `fact_offers.role_category` (valores del dominio observado; `Other`/nulos permitidos) |
| `seniority` | string categórico o `null` | No | `fact_offers.experience_level`; nulo si `Unknown`/vacío; nunca inventar |
| `country` | string categórico o `null` | No | `GeoCountry` del export (= normalización de `location_country`); `(Not specified)` tratado como nulo de filtro |
| `work_mode` | string categórico o `null` | No | `fact_offers.WorkModeBucket`; nulo si no está clasificado |
| `salary_min_eur`, `salary_max_eur` | número o `null` | No | `SalaryMinAnnual_EUR`/`SalaryMaxAnnual_EUR`; solo válidos si `SalaryMidAnnual_EUR > 0`, `<= 1 000 000` y `min <= max` (regla del dashboard) |
| `posted_date` | fecha `YYYY-MM-DD` o `null` | No | `fact_offers.posted_date` |
| `skills` | lista de ids/nombres canónicos | Sí (puede vacía) | `fact_offer_skills.Skill` restringido a `dim_skill_list.SkillName`; sin texto libre |
| `employment_type` | string o `null` | No | `fact_offers.employment_type` |
| `title`, `company_name` | — | No | Solo presentación desde el export público; **prohibido serializarlos en el artefacto público**; no se usan para BM25/IDF público en v1 (vocabulario BM25 público cerrado = skills canónicas + `role_category`/`seniority`/`country`/`work_mode`; alineado con `plan.md` §2.2–§2.3). |

> **Corrección de alcance (2026-12-27):** `source_scraper` queda fuera de
> `OfferProfile` y de `model.offer_index` (y de la allowlist del contrato) por
> decisión de la persona: no es propio de la oferta. Sigue en
> `fact_offers`/gold/ELT/export como clave de deduplicación y columna de
> presentación; el recomendador lo ignora si aparece en un registro de entrada.

**`CvQuery` (en memoria; nunca se persiste):**

| Campo | Tipo | Notas |
|---|---|---|
| `language` | `"es"` \| `"en"` \| `null` | Detección determinista o declarada; baseline ES/EN |
| `skills` | lista de `{skill, evidence}` | `skill` canónico; `evidence` = `{start, end, snippet_redacted}` (posición y fragmento corto redactado; sin PII) |
| `years_experience` | número o `null` | Opcional, extracción determinista; si no hay señal, `null` |
| `preferences` | objeto opcional | `{country?, work_mode?, seniority?, min_salary_eur?}`; filtros duros solo si la persona los pide |
| `taxonomy_version` | string | Versión de taxonomía usada por la extracción |

**`Recommendation` (salida de retrieval/ranking; JSON/texto estable):**

| Campo | Tipo | Notas |
|---|---|---|
| `rank` | entero ≥ 1 | Top-k (objetivo top-5) |
| `job_id` | string | Clave contra el export público para título/empresa/enlace |
| `score` | número | Puntuación final versionada |
| `score_breakdown` | objeto | `{bm25, vector, fusion, rerank, ...}` con pesos/versión |
| `matched_skills` | lista | `{skill, cv_evidence_redacted?, offer_field}`; `offer_field` = campo público (`skills`, `role_category`, ...) |
| `missing_skills` | lista | Skills relevantes del CV/rol ausentes en la oferta |
| `salary_range` | objeto | `{status: "ok" \| "abstained", n, coverage, min_eur?, max_eur?, median_eur?, reason?}`; abstención explícita si `n < mínimo` o sin datos |
| `apply_url` | string o `null` | Desde `web_export.fact_offers.job_url`; nunca del artefacto |
| `model_version`, `data_date` | string | Trazabilidad del artefacto |

**`EvalReport` (offline, banco sintético):**

Campos: `schema_version`, `model_version`, `data_date`, `bank_version`,
`thresholds_version`, `metrics` (`recall_at_10`, `precision_at_5`, `mrr`,
`ndcg_at_10`, `skill_coverage`, `unknown_skill_rate`, `abstention_accuracy` o
`abstention_rate`, `determinism_ok`), `passed` (bool), `failures` (lista de
ids de umbral). Sin CV reales ni texto de CV; solo ids sintéticos y agregados.

**`ModelArtifactMeta` (`meta.json` versionado):**

`schema_version`, `model_version`, `data_date`, `trained_at`, `git_commit`,
`taxonomy_version`, `ranking_version`, `thresholds_version`, `embedding_dim`,
`seed`, `artifact_sha256` (SHA-256 de los bytes exactos de `recommender.json`),
`content_sha256`, `size_bytes`, `gate_status`, `metrics` (resumen de
evaluación), `previous_version` (opcional). Sin campos de texto libre.

### 3.2 Separación de artefactos, versión y hash

- **Copia versionada:** `gold/recommender_model/<version>/recommender.json` +
  `meta.json` (ruta provisional; T-02/T-07 confirman). Una versión es inmutable:
  nunca se sobrescribe con contenido distinto; el puntero `latest` es lógico
  (no es la única copia) y el rollback republica los bytes de una versión
  anterior (T-08).
- **Copia pública:** `${var.export_prefix}/recommender.json` (dev
  `gold/web_export_dev/recommender.json`; prod `gold/web_export/recommender.json`),
  byte a byte igual al `recommender.json` de la versión publicada. No se publica
  `meta.json` del artefacto junto al export para no colisionar con el `meta.json`
  del export; la metadata esencial y el hash van dentro de `recommender.json`.
- **Hash:** `content_sha256` = SHA-256 del JSON canónico UTF-8 (claves
  ordenadas, sin espacios) del artefacto excluyendo `content_sha256` y
  `trained_at` (metadato de ejecución). La idempotencia compara
  `content_sha256`: misma entrada (mismos datos, versiones, configuración,
  semilla y commit) → mismo hash → no se crea versión nueva y no se reescribe
  la existente; la hora del nuevo run queda en `ops.recommender_runs`/MLflow.
  `artifact_sha256` (en `meta.json`) cubre los bytes exactos publicados.
- **Presupuesto de tamaño:** `recommender.json` **≤ 2 MiB (2 097 152 bytes)**
  como techo duro del validador (T-02) y objetivo operativo **1–2 MB**;
  `meta.json` ≤ 64 KiB. Si el payload real se acerca al techo, T-04/T-11
  recortan vocabulario/cuantizan o mueven datos de presentación al export; un
  cambio de techo exige aprobación y queda en evidencia.

### 3.3 Allowlist del artefacto público (`recommender.json`)

Validación **allowlist primero**: solo se admiten las claves de esta tabla (y
las subclaves declaradas); cualquier clave desconocida se rechaza.

| Clave | Tipo | Obligatoria | Contenido permitido |
|---|---|---|---|
| `schema_version` | entero | Sí | Versión del contrato del artefacto (inicial `1`); cambio incompatible la incrementa |
| `model_version` | string | Sí | Identificador de versión inmutable (p. ej. `vYYYYMMDD-<hash8>`; formato final T-02) |
| `data_date` | string `YYYY-MM-DD` | Sí | Fecha de los datos del snapshot |
| `trained_at` | string ISO-8601 UTC | Sí | Momento del entrenamiento; excluido del hash de contenido |
| `git_commit` | string hex (7–40) | Sí | Commit del código que entrenó |
| `taxonomy_version` | string | Sí | Versión de taxonomía/aliases |
| `ranking_version` | string | Sí | Versión de pesos/reranking |
| `thresholds_version` | string | Sí | Versión de umbrales de evaluación/gate |
| `embedding_dim` | entero > 0 | Sí | Dimensión de embeddings |
| `seed` | entero | Sí | Semilla determinista |
| `gate_status` | enum (`promoted`, `challenger`, `rejected`) | Sí | Estado del gate |
| `gate_metrics` | objeto numérico | Sí | Métricas agregadas de evaluación (solo números) |
| `content_sha256` | string hex 64 | Sí | Hash canónico definido en §3.2 |
| `model` | objeto | Sí | Payload de inferencia con las subclaves de abajo |

Subclaves permitidas dentro de `model` (todas solo con vocabulario cerrado,
categóricos, números o ids; nunca texto libre):

- `skill_vocab`: lista de `{id, name, category}` — `name`/`category` desde
  `dim_skill_list` (catálogo canónico); `name` de una línea, ≤ 80 caracteres.
- `skill_aliases`: mapa `canonical_name → [alias, ...]` — alias ES/EN
  normalizados, una línea, ≤ 80 caracteres, sin PII; tamaño acotado.
- `role_vocab`, `country_vocab`, `work_mode_vocab`, `seniority_vocab`: listas de
  etiquetas categóricas cerradas (valores públicos del export; sin texto libre).
- `embeddings`: `{skill: [[int, ...], ...], role: [[int, ...], ...]}` — vectores
  numéricos (cuantizados si aplica); sin strings.
- `bm25`: objeto numérico indexado por tokens del vocabulario canónico
  (`idf`, `doc_freq`, `avg_len`, `k1`, `b`); los términos son skills canónicas
  y etiquetas categóricas, no palabras de títulos/descripciones.
- `ranking_weights`: objeto numérico versionado (pesos y parámetros de fusión).
- `offer_index` (opcional, solo si cabe en el presupuesto): lista/estructura
  compacta por oferta con **solo** `job_id`, categóricos (`role_category`,
  `seniority`, `country`, `work_mode`, `employment_type`),
  `salary_min_eur`/`salary_max_eur`, `posted_date`, `skill_ids`. **Prohibido**
  cualquier campo de presentación o texto libre (`title`, `company_name`,
  `job_url`, etc.), que se leen del export público. T-04/T-11 deciden si se
  incluye o si el ranking se calcula sobre el export. (`source_scraper` queda
  fuera de esta allowlist desde 2026-12-27; ver nota en §3.1.)

### 3.4 Denylist y escaneo de contenido del artefacto

Además de rechazar cualquier clave no incluida en la allowlist de §3.3 (para
`recommender.json`) o en los campos de `ModelArtifactMeta` de §3.1 (para
`meta.json`), el validador (T-02) rechaza expresamente en ambos (en cualquier
nivel):

- **Claves prohibidas** (normalizadas a minúsculas, en cualquier nivel):
  `description_clean`, cualquier clave que empiece por `description` o
  `raw_description`, `raw_text`, `text`, `evidence`, `must_have_evidence`,
  `ai_evidence`, `ai_raw`, `prompt`, `prompt_text`, `response`, `raw_payload`,
  `title`, `company_name`, `job_url`, `apply_url`, `url`, `uri`, `link`,
  `email`, `e_mail`, `phone`, `telephone`, `mobile`, `address`, `postal_code`,
  `dni`, `nie`, `passport`, `ssn`, `candidate`, `cv`, `cv_text`, `resume`,
  `token`, `api_key`, `access_key`, `secret`, `password`, `credential`,
  `signature`, `sas`, `local_path`, `file_path`, `abs_path`, `owner`,
  `created_by`, `updated_by`.
- **Valores de texto:** se rechaza cualquier cadena con saltos de línea, con
  longitud > 120 caracteres (los vocabularios/aliases tienen ≤ 80), o con
  forma de PII/secreto/ruta/URL: correo, teléfono, `http://`, `https://`,
  `file://`, `abfss://`, rutas `C:\` o `/Users/`, `sig=`, `sv=`, `sp=r`,
  `SharedAccessSignature`, `AccountKey=`, `BlobEndpoint=`, `Bearer `,
  `dapi`/`dose` como prefijo de token, `-----BEGIN` o clave privada.
- **Claves de contenido interno:** se rechaza cualquier clave o valor que
  contenga el marcador `description_clean` o evidencia textual de IA.
- **Coherencia:** `content_sha256` debe coincidir con el hash recalculado y el
  tamaño de bytes con el presupuesto; `data_date` con formato y no futura; la
  versión debe ser consistente entre `recommender.json` y `meta.json`.
- **Sin falsos positivos en valores legítimos:** el escaneo de valores se
  aplica solo a cadenas de campos permitidos (nunca a números/vectores), y los
  nombres de skills del catálogo (p. ej. nombres de tecnologías) son válidos.

### 3.5 Salida/abstención y determinismo

- El informe incluye `model_version`/`data_date`, skills coincidentes/ausentes,
  evidencia de porqué, rango salarial con `n` y cobertura o **abstención
  explícita** (`status="abstained"`, `reason`, `n`, mínimo configurado) cuando
  `n < mínimo` o no hay salario; nunca se inventan cifras.
- Salida determinista byte a byte: orden fijo de claves, precisión/redondeo
  configurados, sin timestamps volátiles en el informe (la versión/fecha de
  datos son las del artefacto); misma entrada + mismo artefacto → mismos bytes.
- Filtros y nulos: `seniority`, `country`, `work_mode` y salario pueden ser
  nulos (ver §4); los filtros son opcionales y no deben excluir en silencio
  ofertas sin ese campo (regla concreta en T-09).

## 4. Línea base sin coste (snapshot documentado `data_date 2026-12-16`)

**Fuente:** evidencia de la spec 016 (`evidence/t01-baseline.md`,
`evidence.md`) y `benchmark/parity.json`, medidos localmente sobre
`gold/pbi_export` (prod) con DuckDB/pandas; delta dev documentado en la misma
evidencia. **No se consultó SQL ni el warehouse en T-01**; las cifras de
`gold/web_export` se toman de su contrato (`docs/dashboard/README.md`,
`Prepare_Web_Export.py`) y de la spec 016, no de un export descargado en esta
tarea. Las cifras son agregados públicos y orientativos: el job semanal las
actualiza.

### 4.1 Contratos de export existentes

| Export | Contenido | Columnas `fact_offers` | `description_clean` | Uso en 017 |
|---|---|---|---|---|
| `gold/pbi_export` (dev `gold/pbi_export_dev`) | 6 Parquet + `meta.json` | 50 (31 base + 19 `ai_*`; incluye `GeoCountry`/`GeoRegion`) | **Sí** (interno; no usar en el artefacto público ni copiar a evidencia) | Solo referencia de línea base; el pipeline 017 lee `gold` o `web_export` |
| `gold/web_export` (dev `gold/web_export_dev`) | 4 Parquet (`fact_offers`, `fact_offer_skills`, `dim_skill_list`, `dim_calendar`) + `meta.json` | 20 | **No** | **Fuente pública de 017** (página + CLI); `mode: full` (~3 MB < 25 MiB), `export_version: 1`, `meta.json` con `data_date` y hashes |

`Prepare_Web_Export.write_web_export` solo reemplaza sus 4 Parquet y
`meta.json`; no borra el directorio, por lo que `recommender.json` puede
convivir en `${var.export_prefix}` (a confirmar en ejecución real, T-07/T-11).
Variables del bundle: dev `catalog=job_offers_dev`,
`export_prefix=gold/web_export_dev`, `pbi_export_prefix=gold/pbi_export_dev`;
prod `catalog=job_offers`, `export_prefix=gold/web_export`,
`pbi_export_prefix=gold/pbi_export`; `job_name` dev/prod distinto; mismo
workspace y clúster de job `tm-lens-job`.

### 4.2 Volumen y cobertura (snapshot 2026-12-16)

| Métrica | Prod `job_offers` | Dev `job_offers_dev` | Fuente |
|---|---:|---:|---|
| `fact_offers` (ofertas) | 38 886 | 38 863 | 016 `t01-baseline` / `parity.json` |
| `fact_offer_skills` (pares `JobID+Skill` únicos) | 63 657 | 63 664 | ídem |
| Pares con skill catalogada (`dim_skill_list`) | 38 074 (59,8 % de los pares; media 0,98 pares catalogados/oferta) | — | derivado de 016 (`38 074/63 657`) |
| **Ofertas con ≥1 skill catalogada** | **`[NO VERIFICADO]`** (cota superior 38 074 = 97,9 % de 38 886; no deducible de 016) | **`[NO VERIFICADO]`** | 016 solo publica pares (`63 657`/`38 074`), no `COUNT(DISTINCT JobID)`; procedimiento en §7 (T-04/T-05) |
| `dim_skill_list` (skills canónicas, catálogo parcial) | 95 | 95 | 016 |
| Categorías de skill | 7 | — | 016 (Programming Languages, Cloud & DevOps, Data & AI, BI & Analytics, ERP & Platforms, Frameworks & Web, Methods & Practices) |
| Ofertas con salario usable (`SalaryMidAnnual_EUR > 0`, `<= 1 000 000`, `min <= max`) | 11 433 (**29,40 %**) | 11 432 (29,42 %) | 016 / dashboard |
| `salary_quality`: ok / missing / unknown_period / invalid / outlier_review | 11 637 / 23 091 / 3 978 / 143 / 37 | — | 016 |
| Ofertas España (fiel pbip `Salary Insights`: 5 países + `GeoCountry=Spain`) | 9 891; con salario 1 701 (**17,20 %**) | 9 891; 1 701; 17,20 % | 016 |
| Ofertas `location_country='Spain'` (sin filtro de página) | 10 973; con salario 1 736 (15,82 %) | 10 973 (aprox.) | 016 |
| Ofertas con extracción IA `prompt_v6` | 62 (36 `ai_uses_ai=true`, 26 `NULL`) | 6 | 016 (`NULL` ≠ `false`) |
| `ai_confidence` prod | medium 29, low 28, high 4 | — | 016 |

**Distribuciones relevantes para filtros y abstención (prod):**

- **Roles (`role_category`):** Other 17 434 (44,83 %), Data Analyst & BI 7 099
  (18,26 %), Machine Learning & AI 5 332 (13,71 %), Data Engineer 4 140
  (10,65 %), Data (Other) 2 813 (7,23 %), Data Scientist 1 714 (4,41 %),
  Analytics Engineer 354 (0,91 %).
- **Experiencia:** Unknown 23 496 (60,4 %), Mid-Senior 6 137, Senior 5 295,
  Junior 1 727, Intern 1 150, Executive 1 081 → solo ~39,6 % tiene seniority
  conocida (15 390 de 38 886); el filtro de seniority debe ser opcional.
- **Modalidad (`WorkModeBucket`):** Remote 6 637 (17,07 %), Hybrid 6 885
  (17,71 %), On-site 3 433 (8,83 %); resto ~21 931 (56,4 %) sin bucket
  clasificado (derivado aritmético).
- **Países (`GeoCountry`):** Spain 10 973, Ireland 7 802, Netherlands 7 543,
  Switzerland 6 116, United States 5 738, `(Not specified)` 507, Europe 205,
  Austria 1, Germany 1.
- **Top skills por demanda (pares catalogados):** Python 4 635 (11,92 % de
  38 886), SQL 4 210 (10,83 %), Azure 2 583 (6,64 %), Excel 2 211 (5,69 %),
  Power BI 2 138 (5,50 %), AWS 1 946, CI/CD 1 927, Machine Learning 1 639,
  ETL 1 218, R 1 196.
- **Fuentes (`source_scraper`):** Linkedin 15 360, glassdoor 7 819, jobs_ch
  3 985, Indeed 3 720, infojobs 3 650, nvb 2 066, irishjobs 1 912,
  stepstone_nl 190, devitjobs 184. *(Contexto histórico del snapshot; desde
  2026-12-27 `source_scraper` queda fuera del `OfferProfile` por decisión de la
  persona y sigue en `fact_offers`/gold/ELT/export.)*

**Lectura para 017:** hay volumen suficiente (~38,9k ofertas, ~64k pares
skill), pero el catálogo de skills es parcial (95 skills), la cobertura salarial
global es 29,4 % (17,2 % en el corte España fiel) y seniority/modalidad tienen
muchos nulos; por eso la abstención salarial, la tasa de skills desconocidas y
los filtros opcionales son requisitos de producto, no extras. La cobertura IA es
mínima en el snapshot (62 ofertas prod), lo que respalda usar el puente
determinista `fact_offer_skills` en el camino público v1.

## 5. Spikes documentales/CLI (sin ejecutar runs, jobs ni SQL; coste 0 €)

### 5.1 DBR 17.3, `numpy` y `mlflow` en runtime

- **Verificado en repo:** `resources/elt.job.yml` define el clúster de job
  single-node `Standard_D4ds_v4` con `spark_version: 17.3.x-scala2.13`,
  `kind: CLASSIC_PREVIEW`, `runtime_engine: STANDARD`,
  `data_security_mode: DATA_SECURITY_MODE_DEDICATED`, `is_single_node: true`,
  `spark_conf: spark.sql.shuffle.partitions: "8"`, sin init scripts. La spec
  016 usó este mismo clúster (DBR 17.3) para trabajos Python/Spark y documentó
  sus particularidades de YAML 1.1; no hubo quejas de runtime Python en esa
  evidencia. `requirements.txt` solo declara `pyspark>=3.5` y `pytest>=8.0`
  para local; **no** declara `numpy` ni `mlflow`.
- **Entorno local (solo informativo, no prueba del runtime de Databricks):**
  Python 3.11.9, `numpy` 1.26.4 disponible, `mlflow` no instalado, Node
  v24.15.0 disponible. No se invocó red ni CLI de Databricks.
- **Decisión de `numpy` (aprobada por la persona):** se permite para el
  entrenamiento/features (SVD determinista de la matriz de co-ocurrencia
  skill/rol, cuantización y operaciones vectoriales del job) porque
  `numpy.linalg.svd` es estable y rápida frente a una implementación Jacobi/
  power-iteration en Python puro, y reduce código y riesgo de errores numéricos;
  el resultado se hace determinista fijando semilla y convención de signo de
  los componentes. El core mantiene un camino Python puro (stdlib) como
  fallback y para tests/portabilidad; la CLI y la página no requieren `numpy`
  (trabajan sobre vectores del artefacto). Si T-04 añade `numpy` a
  `requirements.txt` para reproducibilidad local, lo justifica en su evidencia;
  no se añade en T-01.
- **`[NO VERIFICADO]`:** versión/disponibilidad real de `numpy` y `mlflow` en
  DBR 17.3 y en el clúster del job. **Cómo se verifica:** en el primer run de
  dev de T-07 (o sonda mínima en el clúster de job, sin SQL warehouse) una
  celda/tarea imprime `importlib.metadata.version("numpy")`,
  `mlflow.__version__`, `mlflow.get_tracking_uri()` y
  `mlflow.get_registry_uri()` (sin secretos); si faltan, se aplica el fallback
  puro y/o el registro alternativo de §5.2 y se registra la desviación. Coste
  del run: dentro del techo de T-07.

### 5.2 MLflow Tracking y registry de Unity Catalog

- **Verificado en repo:** la spec 011 documenta que el catálogo `system` tiene
  los esquemas `mlflow`, `serving`, `sharing`, `information_schema`, etc.
  (evidencia 2026-11-01); no hay en el repo experimentos, runs, modelos
  registrados ni evidencia de uso de MLflow. La spec 017 (RF-8/RF-9) exige
  tracking + versión registrada con alias `challenger`/`champion` y permite una
  alternativa versionada equivalente con desviación aprobada si el registry no
  está disponible.
- **Diseño previsto (a confirmar en T-06/T-07):** `mlflow.set_tracking_uri
  ("databricks")` y `mlflow.set_registry_uri("databricks-uc")`; experimento
  `talent-market-lens/cv-recommender` con un run por ejecución (`params`,
  `metrics`, `artifacts`); modelo con nombre estable (propuesta:
  `talent_market_lens_cv_recommender`) registrado en un esquema UC de tres
  partes (propuesta provisional `<catalog>.ops.<modelo>`, a fijar en T-06/T-07);
  `MlflowClient` para crear versión y asignar alias `challenger`; promoción a
  `champion` solo tras el gate. El adaptador `mlflow_tracking.py` tendrá doble
  offline para tests sin red; la CLI `model info`/`rollback` leerá el manifiesto
  local.
- **Permisos y versión:** `docs/RUNBOOK.md` §11.1 documenta que la identidad
  `run_as` del job es owner de `job_offers`/`job_offers_dev` a nivel catálogo,
  esquemas y tablas (y admin del workspace); en UC registry se espera permiso
  `CREATE MODEL`/`USE SCHEMA` en el esquema del modelo, pero **no está
  verificado** con el perfil de solo lectura ni se ha creado ningún modelo.
  `mlflow`/registry/aliases requieren una versión del cliente MLflow del
  runtime que los soporte (`[NO VERIFICADO]` en DBR 17.3; ver §5.1).
- **Alternativa si falla:** artefacto versionado inmutable en
  `gold/recommender_model/<version>/` con `recommender.json` + `meta.json`
  (versión, `data_date`, commit, métricas, hashes), puntero `latest` lógico y
  fila en `ops.recommender_runs`; desviación aprobada documentada en
  `convergence.md`/evidencia (la decide el orquestador/persona). No se usa para
  evitar `mlflow` si está disponible.
- **Cómo se verifica:** T-06 tests offline del adaptador; T-07 run real de dev
  en el clúster del job (sin SQL warehouse): crear run/versión/alias y leerlo
  de vuelta con el cliente MLflow o la API REST gratuita
  (`GET /api/2.0/mlflow/registered-models/get?name=...`); anotar resultado y
  coste en `evidence/t07-publish.md` y `docs/costs.md`.

### 5.3 Añadir una tarea al job `elt` sin pasar de 1.800 s

- **Verificado en repo (`resources/elt.job.yml`):** el job `elt` tiene
  `timeout_seconds: 1800` a nivel de job, regla de salud
  `RUN_DURATION_SECONDS > 1500` (aviso, no fallo), `max_concurrent_runs: 1`,
  `queue.enabled: true`, 10 tareas actuales sobre el mismo `job_cluster_key:
  tm-lens-job`, y `Publish_Run_Summary` con `run_if: ALL_DONE` que depende de
  Bronze_Ingestion, las 4 Silver, Gold_Complete_Catalog, Build_for_Web-Dashboard
  y Build_Report_Export. `Build_for_Web-Dashboard` y `Build_Report_Export`
  dependen de `Gold_Complete_Catalog`; no usan SQL warehouse.
- **Duración observada (documentada en `docs/costs.md`/specs 010–016):** runs
  de 8–9 tareas: 808–985 s (010), 576–922 s (011), 606,9–1 079,2 s (015),
  573,6 s (016 T-05); con la tarea de IA (10 tareas): 1 264 s (21 min 04 s, dev
  T-08 run 1), 765 s (dev run 2) y **1 260,92 s (21 min 0,92 s, prod T-12 de
  013)**. Con ~1 264 s de peor caso documentado quedan **~536 s** hasta 1 800 s
  y ~236 s hasta el aviso de 1 500 s.
- **Restricción propuesta (T-07 la fija):** tarea nueva `Build_CV_Recommender`
  en el mismo clúster de job, después de `Gold_Complete_Catalog` /
  `Build_for_Web-Dashboard`, `timeout_seconds` acotado (propuesta inicial
  ≤ 300 s; objetivo medido ≤ 236 s si se quiere evitar el aviso de 1 500 s),
  sin SQL warehouse, wrapper con fail-soft controlado (captura de excepciones y
  salida `degraded` que no tumbe el job ni la publicación del export). No se
  modifican las tareas existentes, sus `run_if` ni sus timeouts; la relación de
  `Publish_Run_Summary` con la nueva tarea (orden de cierre) se decide en T-07
  sin cambiar su contrato. Cálculo de peor caso secuencial:
  1 264 + 300 = 1 564 s < 1 800 s (el aviso de 1 500 s podría dispararse si la
  tarea supera ~236 s; es un email, no un fallo). Medir la duración real en T-07
  y ajustar el timeout si hace falta.
- **`[NO VERIFICADO]`:** validación del bundle y duración real de la tarea
  añadida (y si permanece por debajo de 1 800 s / aviso de 1 500 s). **Cómo se
  verifica:** `databricks bundle validate -t dev --profile vs_code`, run de dev
  de T-07 con `bundle run` (o equivalente) y duración de tarea/run desde la API
  de runs; `warehouses list` `STOPPED` antes/después; sin SQL.

### 5.4 Contrato de `dashboard.yml` / `EXPORT_FILES`

- **Verificado en repo (`.github/workflows/dashboard.yml`,
  `docs/dashboard/README.md`):**
  - `EXPORT_BASE_URL =
    https://joboffershns.blob.core.windows.net/landing/gold/web_export`
    (prefijo prod; dev tiene su propio prefijo).
  - `EXPORT_FILES = fact_offers.parquet fact_offer_skills.parquet
    dim_skill_list.parquet dim_calendar.parquet meta.json` (5 ficheros fijos).
  - El workflow ensambla `_site/` copiando `docs/` y vaciando `_site/data`;
    descarga cada fichero con `curl --fail` y `WEB_EXPORT_SAS` (SAS de solo
    lectura por prefijo, secreto nunca impreso); valida que cada fichero no esté
    vacío, que `meta.json` sea JSON con `data_date` válido y con antigüedad
    ≤ 8 días (`MAX_AGE_DAYS = 8`); si falla algo, el `deploy` no se ejecuta (no
    hay despliegue parcial). Comprueba `_site/index.html` y
    `_site/dashboard/index.html`.
  - `meta.json` del export incluye `export_version`, `data_date`,
    `generated_at`, `mode`, `tables`, `sources`, `size_bytes`, `files`
    (nombre/tamaño/SHA-256) y `previous_files`/`previous_generated_at`.
  - `Prepare_Web_Export.write_web_export` escribe solo sus 4 Parquet y
    `meta.json` con nombres fijos; no borra otros ficheros del prefijo.
- **Cambio previsto para T-11 (no ejecutado en T-01):** añadir
  `recommender.json` a `EXPORT_FILES`; validar que no esté vacío, que sea JSON
  con `schema_version`/`model_version`/`data_date` (frescura ≤ 8 días, misma
  regla que el export), allowlist/denylist de §3.3/§3.4, `content_sha256`,
  tamaño ≤ 2 MiB y coherencia con `meta.json`; comprobar
  `_site/recommender/index.html`; actualizar `docs/dashboard/README.md` con el
  contrato del artefacto. El mismo secreto `WEB_EXPORT_SAS` (lectura del
  prefijo) cubre el fichero nuevo si se publica en `${var.export_prefix}`, sin
  secreto adicional. Si falta o caduca el artefacto, el build falla y no se
  despliega; el sitio anterior permanece.
- **`[NO VERIFICADO]`:** ejecución real del workflow con el fichero nuevo en
  GitHub Pages y permisos del SAS en el prefijo. **Cómo se verifica:** test
  offline del contrato del workflow en `test_cv_recommender_site.py` (T-11) y
  `workflow_dispatch`/comprobación de Pages en T-11/T-14 (con aprobación
  explícita si toca deploy); sin SQL warehouse.

### 5.5 `pdf.js` vendorizado

- **Decisión:** el navegador procesa PDF en memoria con `pdf.js` **vendorizado**
  en `docs/recommender/` (misma origen, sin CDN para el PDF), con versión exacta
  fijada en el README y su fichero `LICENSE`; fallback a pegar texto. No se usa
  para el CV ninguna librería de terceros cargada dinámicamente desde CDN.
- **Licencia y tamaño:** `pdf.js` es de Mozilla Foundation con licencia
  **Apache-2.0** (confirmar el `LICENSE` del paquete al vendorizar en T-11).
  El tamaño exacto del build portable (JS + worker, cmaps/fuentes opcionales) y
  su rendimiento en móvil/escritorio **`[NO VERIFICADO]`** sin descargar el
  paquete en T-01; se medirá en T-11 (bytes del directorio vendorizado, carga
  diferida solo al elegir PDF, tiempo de extracción con un PDF sintético).
- **Compatibilidad:** la página pública es HTML + ES modules sin build; el
  `import map`/CSP actual del dashboard usa CDN fijado para DuckDB-WASM/Arrow/
  ECharts; la página de recomendación importará `pdf.js` desde ruta local
  relativa y su worker desde la misma origen, y T-11 documentará CSP/import map
  y rutas. La prueba de paridad y el test estático de la página comprobarán que
  no hay CDN/analítica con el CV.
- **PDF en CLI (decisión 4):** se probará PDF por CLI en v1 para preparar el
  entorno; la vía técnica (dependencia Python que habría que justificar y
  aprobar, o extracción con `pdf.js`/Node) queda abierta para T-02/T-10; el
  objetivo final es el navegador. Ver §8.

### 5.6 Permisos y escritura de `ops.*`

- **Verificado en repo:** el esquema `ops` está declarado en
  `databricks_notebooks/catalog_metadata/metadata/ops.json` y sus tablas se
  crean fuera de los módulos (schema creado por CLI/API, p. ej.
  `Run_Metrics.py` hace `CREATE TABLE IF NOT EXISTS <catalog>.ops.run_metrics
  ... USING DELTA` y `MERGE` desde el clúster del job; la spec 013 escribe
  `ops.ai_extraction_runs`/`ops.ai_review` de forma análoga). El job corre con
  la identidad `run_as` que, según `docs/RUNBOOK.md` §11.1, es owner de
  `job_offers`/`job_offers_dev` (catálogo, esquemas y tablas) y admin del
  workspace; el mínimo privilegio de una tarea que escribe en `ops` sería
  `SELECT`, `MODIFY` sobre la tabla y `CREATE TABLE` en el esquema si no está
  pre-creada. La 015/016 usan el clúster del job para metadata/operaciones, sin
  SQL warehouse.
- **Diseño previsto (T-02/T-08):** `ops.recommender_runs` (nombre provisional)
  con una fila por run/versión (clave idempotente `run_id`/`model_version`),
  `MERGE` desde el clúster del job, fail-soft (un fallo de escritura de
  monitorización no debe romper la publicación del artefacto ni el job). La
  tabla y sus columnas se declararán en `ops.json`/inventario de metadata en la
  tarea correspondiente (T-02/T-08/T-13) para mantener la fuente de verdad de
  UC.
- **`[NO VERIFICADO]`:** permisos reales de `CREATE TABLE`/`MODIFY` de la
  identidad del job en `ops` y escritura real de `ops.recommender_runs` (y su
  inclusión en `catalog_metadata`). **Cómo se verifica:** lectura gratuita con
  `databricks grants get`/`get-effective` (CLI/API, sin SQL) y run de dev de
  T-07/T-08 que haga el `MERGE` en el clúster del job; comprobar la fila con
  `tables`/lectura Delta o `databricks` API de solo lectura, sin despertar el
  SQL warehouse.

### 5.7 Coste y estado del warehouse en T-01

- **Hecho:** T-01 solo leyó ficheros locales; **0 €**, 0 runs, 0 jobs, 0 deploy,
  0 ventanas SQL. No se invocó el CLI de Databricks ni la red, por lo que el
  estado vivo del warehouse no se comprobó en esta tarea; al abrir la spec
  consta `STOPPED` y 0 € consumidos (cabecera de `spec.md`/`tasks.md`).
- **`[NO VERIFICADO]`:** estado vivo `STOPPED` (`num_clusters=0`) antes/después
  de las tareas con ejecución. **Cómo se verifica:**
  `databricks warehouses list --profile vs_code -o json` en T-07/T-08/T-14
  (y cuando aplique en T-02/T-11 si se usara CLI por cualquier motivo), sin SQL;
  registrar en `docs/costs.md` cuando exista gasto real/estimado (T-07/T-08/
  T-14/T-13). Facturas reales DBU/Azure/Account Console: `[NO VERIFICADO]`.

## 6. Línea base de evaluación y presupuesto del artefacto

- **Idiomas:** **ES y EN** en extracción y banco sintético; misma taxonomía
  canónica y alias/variantes ES/EN; extracción determinista sin LLM; casos de
  CV sin señal/OOD y tasa de skills desconocidas.
- **Vocabulario:** 95 skills canónicas de `dim_skill_list` en el snapshot (7
  categorías), 7 valores de `role_category`, 6 de experiencia (Unknown +
  5 niveles), 4 estados de modalidad (Remote/Hybrid/On-site/sin clasificar),
  países observados (8 + `(Not specified)`). El catálogo es parcial: T-03
  añade un fichero versionado de alias ES/EN y mide cobertura/conflictos; no se
  inventan skills fuera del catálogo.
- **Banco sintético y métricas (T-05):** CVs sintéticos etiquetados ES/EN
  (rol/skills/país esperados, casos sin señal/OOD, sin PII) y holdout de skills;
  métricas `recall@10`, `precision@5`, `MRR`, `nDCG@10`, cobertura de skills,
  tasa de desconocidas, abstención correcta (salario y sin señal) y
  determinismo; `config/thresholds_v1.json` con umbrales fijados en T-05 tras
  medir la línea base, revisados por la persona en el punto de parada del
  bloque B; `eval --require-thresholds` sale distinto de cero si no se cumplen.
  En T-01 **no se fija ninguna cifra de umbral**.
- **Tamaño del artefacto público:** objetivo **1–2 MB**; techo duro **2 MiB**
  (2 097 152 bytes) para `recommender.json`, validado por T-02 y medido en
  T-04/T-11. Estimación orientativa: 95 skills × dimensión 24–32 en enteros
  cuantizados ≈ pocos KB; alias ES/EN (cientos de cadenas) ≈ decenas de KB; el
  riesgo de tamaño es incluir un índice por oferta (38 886 ofertas): se prefiere
  artefacto solo de modelo/vocabulario y leer las ofertas del export público;
  si se incluye `offer_index`, debe caber en el techo y contener solo ids/
  categóricos/números/fechas/skill ids (§3.3). Cualquier ajuste del techo se
  documenta y requiere aprobación.
- **Cobertura de ofertas con ≥1 skill catalogada:** **`[NO VERIFICADO]`** en
  T-01. Los agregados documentados de la spec 016 solo dan pares
  (`63 657` totales; `38 074` catalogados = 59,8 % de los pares) y la media
  `0,98` pares catalogados/oferta; no permiten deducir cuántas ofertas distintas
  tienen al menos una skill catalogada (cota superior: 38 074 ofertas = 97,9 %,
  si cada par catalogado estuviera en una oferta distinta; la cota inferior no
  es deducible). No hay export Parquet en el repo (`docs/data/` está ignorado)
  y T-01 prohíbe red y SQL; se medirá en T-04/T-05 offline sobre el export o en
  el clúster del job (sin SQL warehouse) con
  `COUNT(DISTINCT JobID)` sobre `fact_offer_skills` unido a `dim_skill_list`.

## 7. `[NO VERIFICADO]` y verificación prevista

| Punto `[NO VERIFICADO]` | Estado en T-01 | Cómo y cuándo se verifica (coste) |
|---|---|---|
| Warehouse `STOPPED` / 0 ventanas SQL antes y después | No comprobado en vivo (sin CLI/red); 0 SQL por construcción | `databricks warehouses list --profile vs_code -o json` en T-07/T-08/T-14 (gratis, CLI de solo lectura) |
| Disponibilidad/versión de `numpy` y `mlflow` y registry UC/alias en DBR 17.3 | No verificado; solo local (`numpy` 1.26.4, sin `mlflow`) y repo | Sonda en el primer run de dev de T-07 (o tarea de comprobación en clúster de job, sin SQL): versiones, `get_registry_uri`, crear/leer versión y alias; si falta, fallback aprobado y desviación en `convergence.md` |
| Ubicación/permisos del modelo registrado en UC (`<catalog>.ops.<modelo>`) | Propuesta provisional; no verificado | T-06 tests offline; T-07 run dev + lectura REST/MLflow gratuita + `grants`/`get-effective` de solo lectura |
| Permisos de escritura y DDL de `ops.recommender_runs` desde el clúster del job y cobertura en `catalog_metadata` | No verificado; hay precedente de `ops.run_metrics`/`ops.ai_extraction_runs` con `CREATE TABLE`/`MERGE` y `run_as` owner | T-07/T-08 run dev con `MERGE` en clúster; lectura API/CLI gratuita; declarar la tabla en `ops.json`/inventario en T-02/T-08/T-13 |
| Duración real de `Build_CV_Recommender` y que el job `elt` no supere 1 800 s (aviso 1 500 s) | No verificado; peor caso documentado ~1 264 s y cálculo 1 264 + 300 = 1 564 s | T-07: `bundle validate -t dev`, run dev, duración de tarea/run vía API de runs; ajustar timeout si procede |
| `bundle validate` / `bundle deploy` / `bundle run` de la tarea nueva y fail-soft real | No ejecutado | T-07 con perfil `vs_code`; sin SQL; `warehouses list` `STOPPED`; evidencia `evidence/t07-publish.md` |
| Workflow `dashboard.yml` con `recommender.json` en `EXPORT_FILES`, validación y Pages | No ejecutado; contrato estático verificado en repo | T-11 test offline del workflow + `workflow_dispatch`/Pages en T-11/T-14 (aprobación si toca deploy) |
| `pdf.js` versión exacta, licencia (Apache-2.0 a confirmar en LICENSE), tamaño, CSP/import map y rendimiento | No descargado; licencia conocida | T-11: vendorizar con `LICENSE`, medir bytes y tiempo con PDF sintético, test estático/paridad |
| Cobertura exacta de ofertas con ≥1 skill catalogada y cobertura salarial por rol/país/modalidad | **`[NO VERIFICADO]`**: los agregados de 016 solo dan pares (63 657 / 38 074 catalogados) y no `COUNT(DISTINCT JobID)`; no hay export Parquet en el repo y T-01 no usa red/SQL | T-04/T-05: cálculo offline con DuckDB/pyarrow sobre el snapshot de `gold/web_export` o Spark en el clúster del job (sin SQL warehouse): `COUNT(DISTINCT fs.JobID)` sobre `fact_offer_skills fs JOIN dim_skill_list s ON s.SkillName = fs.Skill` (o equivalente DataFrame) y cobertura salarial por segmento; coste 0 € |
| Tamaño real del artefacto con la codificación elegida frente a 1–2 MB / 2 MiB | No medido | T-04 (fixture/export) y T-11 (navegador); validador T-02 aplica el techo |
| Métricas alcanzables y umbrales definitivos (`recall@10`, `precision@5`, cobertura, abstención) | No fijados a propósito | T-05 tras medir banco sintético/holdout; revisión de la persona en el punto de parada del bloque B |
| Factura real de DBU/VM/disco de los runs de dev/prod y coste del run incremental | No verificado; se estima por duración (0,75 €/h de referencia en `docs/costs.md`) | Anotar estimado en `docs/costs.md` en T-07/T-08/T-14; contraste posterior en Azure Cost Analysis/Account Console `[NO VERIFICADO]` |
| Presupuesto/factura real de la capa LLM opcional T-12 y cap mensual compartido 013+017 ≤ 1 €/mes | No verificado; off por defecto (0 €) | T-12: contabilidad con `usage`/estimación, cap ≤ 0,05 €/llamada y ≤ 1 €/mes compartido; factura real `[NO VERIFICADO]` en `docs/costs.md` |
| Vía técnica de PDF por CLI v1 (dependencia Python o `pdf.js`/Node) y comportamiento con PDF reales | Decisión de producto confirmada; vía técnica abierta | T-02/T-10: definir y justificar dependencia si la hay; probar con PDF sintético; objetivo final navegador T-11 |
| PDF con `pdf.js` en el navegador (texto extraíble, rendimiento, fallback) | No probado | T-11 con PDF sintético y medición; paridad con core Python |
| Node/CI para tests JS de paridad | Local Node v24.15.0 disponible; runner de CI no comprobado | T-11/T-13: test JS con `node:test` si el entorno/CI lo permite; si no, documentar y cubrir con test estático de contrato |

## 8. Hallazgos abiertos y traspaso a las siguientes tareas

1. **PDF en CLI v1:** la persona aprobó probar PDF por CLI en v1 para preparar
   el entorno; la redacción de `spec.md` (cabecera, RF-12 y criterio 3),
   `plan.md` (§2.6, §5 y §7) y `tasks.md` (T-10) ya refleja esta decisión
   (continuación de T-01, 2026-12-26). T-02/T-10 deciden la vía técnica: si se
   añade una dependencia Python de PDF, requiere justificación documentada y
   aprobación (constitución, stack simple); alternativa sin dependencia Python
   sería extraer con `pdf.js`/Node o aceptar texto ya extraído. El objetivo
   final es el navegador con `pdf.js` vendorizado (T-11).
2. **`numpy`:** aprobado explícitamente como dependencia del entrenamiento/
   features (SVD/cuantización) con camino puro en stdlib; ya alineado en
   `spec.md`/`plan.md`/`tasks.md`. T-04 decide si lo declara en
   `requirements.txt` para reproducibilidad local y documenta la justificación
   y la reproducibilidad (semilla + convención de signo). Su disponibilidad en
   DBR 17.3 se confirma en T-07; si no está, se usa el camino puro.
3. **MLflow/UC registry:** confirmar en T-06/T-07 la versión de `mlflow` del
   runtime, que `set_registry_uri("databricks-uc")` y alias funcionan, el
   esquema UC del modelo y los permisos (`CREATE MODEL`/`USE SCHEMA`). Si no,
   preparar la alternativa versionada ya definida en el plan y registrar la
   desviación aprobada en `convergence.md`.
4. **`ops.recommender_runs`:** nombre y columnas definitivas en T-02/T-08;
   añadirla a `catalog_metadata/metadata/ops.json`/inventario cuando exista;
   escribirla con `MERGE` idempotente desde el clúster del job y fail-soft;
   verificar permisos con lectura API/CLI y run dev (sin SQL warehouse).
5. **Job `elt`:** la tarea `Build_CV_Recommender` debe ir tras
   `Gold_Complete_Catalog`/`Build_for_Web-Dashboard`, en el mismo clúster,
   `timeout_seconds` acotado (propuesta ≤ 300 s), wrap fail-soft y sin tocar
   las tareas existentes; T-07 decide la dependencia de `Publish_Run_Summary`
   para ordenar el cierre sin alterar contratos y mide el impacto en duración
   (peor caso documentado ~1 264 s; techo 1 800 s, aviso 1 500 s).
6. **Workflow y export:** T-11 añade `recommender.json` a `EXPORT_FILES` y lo
   valida (presencia, JSON, versión, frescura ≤ 8 días, allowlist/denylist,
   hash, tamaño ≤ 2 MiB); el mismo SAS de lectura del prefijo sirve.
   `Prepare_Web_Export.write_web_export` no borra ficheros ajenos (verificado en
   código); confirmar en el run real y actualizar `docs/dashboard/README.md`.
7. **Fuente pública v1:** `web_export` determinista (`fact_offer_skills` +
   `dim_skill_list`, 20 columnas) para paridad página/CLI; `pbi_export` y
   `description_clean` quedan fuera del camino público y de la evidencia. La
   rama IA de skills (`v_fact_offer_skills_all`) requeriría cambio de contrato
   de export y aprobación; no está en v1.
8. **Mediciones pendientes de T-04/T-05 (sin SQL):** % de ofertas con ≥1 skill
   catalogada, distribución de cobertura salarial por segmento (rol/país/
   modalidad), tasa de skills desconocidas en CVs sintéticos y tamaño real del
   artefacto; usar export descargado o Spark en job, nunca despertar el
   warehouse.
9. **Estado de tareas:** `tasks.md` T-01 sigue sin marcar; en la continuación
   de T-01 (2026-12-26) se actualizaron `spec.md`, `plan.md` y `tasks.md` para
   alinear las decisiones confirmadas y este contrato, y se corrigieron los
   `MENOR` de `verifier-T-01.md`; `convergence.md` queda intacto. La
   comprobación real y la nueva verificación quedan pendientes del orquestador
   y de la persona.
