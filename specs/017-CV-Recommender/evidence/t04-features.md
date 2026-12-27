# Perfiles de oferta, features BM25/IDF y embeddings reproducibles — T-04 (spec 017)

- **Fecha:** 2026-12-27
- **Rama / worktree:** `spec/017-cv-recommender` · `talent-market-lens-017`
- **Alcance:** perfiles de oferta estructurados sin texto interno, configuración
  versionada de features, tokenización determinista, estadísticas BM25/IDF,
  matriz de co-ocurrencia skill/rol, SVD determinista con camino puro stdlib y
  `numpy` opcional, índice de ofertas conforme al contrato, métricas offline de
  cobertura y escáner de contenido prohibido; fixture sintético y tests offline.
  Sin retrieval, ranking, salario, evaluación, CLI `match`, notebook, bundle ni
  cambios en tareas posteriores.
- **Coste:** **0 €**. Solo librería estándar + `pytest` en tests y `numpy` local
  opcional (sin declararlo como dependencia); sin red, sin CLI de Databricks,
  sin SQL warehouse, sin runtime Spark ni jobs/runs/deploy. No se tocó el
  workspace.
- **Saneado:** sin tokens, SAS, claves, rutas absolutas, correos reales, PII ni
  identificadores/hashes reales. El fixture es 100 % sintético (`synth-offer-*`)
  y sus señuelos usan texto inequívoco `SYNTHETIC ... MUST NOT BE INDEXED`. No
  se usó texto interno de ofertas reales.

## 1. Fuentes y alcance

- `docs/constitution.md`: stack simple (stdlib; `numpy` aprobado en T-01 como
  opcional para features/entrenamiento con respaldo puro), lógica en módulos
  comprobables, tests por cambio funcional, identificadores/docstrings/comentarios
  en inglés y mensajes dirigidos al usuario en español.
- `specs/017-CV-Recommender/spec.md`: RF-4 y criterios de aceptación 1 (core puro
  con tests offline; `numpy` con camino puro de respaldo).
- `specs/017-CV-Recommender/plan.md`: §2.1 (rutas), §2.2 (artefacto y perfiles),
  §2.3 (retrieval: vocabulario BM25 público cerrado y SVD skill/rol), §7 decisión
  3 (`numpy` opcional) y §8 (`[NO VERIFICADO]` de disponibilidad en DBR 17.3).
- `specs/017-CV-Recommender/tasks.md`: bloque T-04.
- `evidence/t01-gobierno.md`: §3.1 `OfferProfile`, §3.3 allowlist, §4.2 línea
  base, §6 presupuesto (≤ 2 MiB) y §7/§8 traspasos.
- `evidence/t03-extraction.md`: §11–§12 (traspasos de taxonomía/alias).
- `verifier-T-03.md`: INFO-1 (`case_sensitive` fuera del allowlist de T-02),
  INFO-2 (no usar `lookup()` aislado para `Go`/`R`) e INFO-4
  (`taxonomy_version="v1"`).
- Código existente reutilizado sin modificar: `schema.py`, `contract.py`,
  `taxonomy.py`, `extract.py`, `config/contract_v1.json`,
  `config/taxonomy_v1.json`, `config/skill_aliases_v1.json` y
  `fixtures/valid/recommender.json`.

**Restricciones respetadas en la implementación inicial de T-04:** no se
modificaron `tasks.md`, `convergence.md`, `evidence.md`, `spec.md`, `plan.md`,
`AGENTS.md`, `docs/**`, `schema.py`, `contract.py`, `taxonomy.py`,
`extract.py`, sus configs ni sus tests; no se añadieron dependencias; no hubo
`git add`, commit, push, merge ni tag. Todos los ficheros nuevos son UTF-8 sin
BOM, LF y con salto final. En la corrección de alcance del 2026-12-27 (§9) se
retiró `source_scraper` del recomendador y, por decisión de la persona, se
tocaron `schema.py`, `contract.py`, `features.py`, fixtures y tests, además de
la documentación `plan.md` (§2.2), `evidence/t01-gobierno.md`,
`evidence/t02-contract.md` y esta evidencia (`evidence/t04-features.md`); el
resto de restricciones se mantiene (sin cambios en `tasks.md`,
`convergence.md`, `evidence.md`, `spec.md`, `AGENTS.md`, `docs/**`,
`taxonomy.py`, `extract.py`, `contract_v1.json` ni `features_v1.json`; sin
dependencias nuevas ni `git add`/commit/push/merge/tag). En la corrección de
diseño del 2026-12-27 (§10) solo se tocaron `features.py`,
`test_cv_recommender_features.py` y esta evidencia; el resto de restricciones
se mantiene.

## 2. Ficheros, API, configuración y versiones

| Ruta | Contenido |
|---|---|
| `databricks_notebooks/cv_recommender/config/features_v1.json` | Config versionada (221 bytes): `features_version="v1"`, `taxonomy_version="v1"`, `bm25={"k1":1.5,"b":0.75}`, `embedding={"dim":4,"seed":42,"scale":1000,"max_iters":100,"tolerance":1e-10}`. |
| `databricks_notebooks/cv_recommender/features.py` | Paquete puro stdlib (797 líneas): carga/validación estricta de config, construcción de `OfferProfile` (resolución de skills canónicas insensible a caja salvo `Go`/`R`, §3.1), tokenización, BM25/IDF, `bm25_score`, co-ocurrencia skill/rol, `offer_index`, cobertura offline y escáner de contenido prohibido. |
| `databricks_notebooks/cv_recommender/embedding.py` | Paquete puro stdlib con `numpy` opcional (442 líneas): Jacobi determinista con semilla, SVD truncada, convención de signo, cuantización entera, `fit_svd`, `build_embeddings` y `build_model_sections`. |
| `databricks_notebooks/cv_recommender/fixtures/offers/synthetic_offers.json` | 16 ofertas sintéticas tipo gold/fixture (9 790 bytes) con las 7 categorías de rol, `Go`/`R`, seniority/país/modalidad/salario/fecha variables y señuelos internos. |
| `databricks_notebooks/tests/test_cv_recommender_features.py` | 25 tests offline (1 041 líneas); todos los nombres incluyen `profile`, `bm25`, `embedding` o `reproducible`. |
| `specs/017-CV-Recommender/evidence/t04-features.md` | Esta evidencia. |

**Constantes/versiones:** `features.FEATURES_VERSION="v1"`,
`features.FEATURES_CONFIG_FILENAME="features_v1.json"`,
`features.MAX_VOCAB_LABEL_LENGTH=80` (alineado con
`contract_v1.json.limits.max_vocab_label_length`), `taxonomy.TAXONOMY_VERSION
="v1"` (sin duplicar la fuente: el loader exige que coincida con la taxonomía).
`embedding.SUPPORTED_BACKENDS=("pure","numpy","auto")`; `numpy` se importa en
un `try/except` opcional y nunca es obligatorio.

**API pública de `features.py`:**

- `FeaturesError(ValueError)`.
- `validate_features_config(payload, source="features_v1.json") -> list[str]`,
  `load_features_config(config_dir=None) -> dict` (JSON estricto: sin claves
  duplicadas ni NaN/Infinity; rechaza claves desconocidas y tipos inválidos) y
  `get_default_features_config() -> dict` (caché del config del paquete con
  copia independiente).
- `build_offer_profile(record, taxonomy=None) -> schema.OfferProfile` y
  `build_offer_profiles(records, taxonomy=None) -> list[OfferProfile]`.
- `offer_tokens(profile) -> list[str]` y
  `tokenize_profiles(profiles, taxonomy=None) -> list[list[str]]`.
- `bm25_stats(items, config=None, taxonomy=None) -> dict` y
  `bm25_score(query_tokens, document_tokens, stats) -> float`.
- `skill_role_cooccurrence(profiles, taxonomy=None, role_vocab=None) -> dict`
  (`{"skills", "roles", "matrix"}`).
- `build_offer_index(profiles, taxonomy=None) -> list[dict]`.
- `measure_coverage(items, taxonomy=None) -> dict`.
- `scan_forbidden_content(payload, config=None) -> list[str]` y
  `assert_no_internal_text(payload, config=None) -> None`.

**API pública de `embedding.py`:**

- `fit_svd(cooccurrence, config=None, backend="pure") -> dict` con
  `skill`, `role` (`list[list[int]]`), `singular_values`, `embedding_dim`,
  `seed`, `scale` y `backend`.
- `build_embeddings(profiles, taxonomy=None, config=None, backend="pure") ->
  dict` con `features_version`, `taxonomy_version`, `embedding_dim`, `seed`,
  `scale`, `backend`, `role_vocab`, `singular_values` y
  `embeddings={"skill": [...], "role": [...]}`.
- `build_model_sections(profiles, taxonomy=None, config=None, backend="pure",
  ranking_weights=None) -> dict` con metadatos (`features_version`,
  `taxonomy_version`, `embedding_dim`, `seed`, `backend`) y `model` con
  `skill_vocab`, `skill_aliases`, `role_vocab`, `country_vocab`,
  `work_mode_vocab`, `seniority_vocab`, `embeddings`, `bm25`, `offer_index` y
  `ranking_weights` opcional; ejecuta el escáner antes de devolver.

**Reglas de validación del config:** claves de primer nivel exactamente
`features_version`, `taxonomy_version`, `bm25`, `embedding`; `features_version
== "v1"`; `taxonomy_version == "v1"`; `bm25` exactamente `k1` (número finito
> 0) y `b` (número finito en `[0, 1]`); `embedding` exactamente `dim` (entero >
0), `seed` (entero), `scale` (entero > 0), `max_iters` (entero > 0) y
`tolerance` (número finito > 0). Cualquier clave extra, ausente o de tipo
inválido (incluidos booleanos donde se espera entero) lanza `FeaturesError`
(subclase de `ValueError`) con mensaje legible en español.

## 3. Reglas deterministas

### 3.1 Perfiles de oferta

- Solo se leen `job_id`, `role_category`, `skills`, `seniority`, `country`,
  `work_mode`, `salary_min_eur`, `salary_max_eur`, `posted_date` y
  `employment_type`. `description_clean`, `title`, `company_name`, `job_url`,
  `source_scraper` (procedencia de la oferta, retirada del recomendador el
  2026-12-27) y cualquier otra clave del registro se ignoran (nunca se copian ni
  se tokenizan).
- `skills`: cada valor bruto se resuelve al nombre canónico de la taxonomía:
  1) si coincide **exactamente** con un nombre de `taxonomy.skill_names`, se
  acepta tal cual (así `Go`/`R` exigen su caja exacta y el resto de canónicos
  también se aceptan); 2) si no, se compara **sin distinguir mayúsculas**
  (`str.casefold()`) contra los nombres canónicos no sensibles a caja
  (`not taxonomy.is_case_sensitive(name)`: todos menos `Go`/`R` en la taxonomía
  v1) y se mapea al canónico (`python`→`Python`, `sql`→`SQL`, `power bi`→
  `Power BI`); 3) en otro caso se descarta (skill no catalogada: `go`, `r`,
  `GO`, `SAS`, `COBOL`, `powerbi`, etc.). La salida son nombres canónicos
  deduplicados (`python` y `Python` → un solo `Python`) y en orden de la
  taxonomía (mismo orden que `skill_vocab`). No se aceptan alias arbitrarios ni
  se usa `lookup()` aislado; el mapa `casefold` conserva el primer canónico en
  orden de taxonomía si hubiera colisión (en v1 no hay colisiones).
- Etiquetas opcionales: se recorta espacio y `""`, `Unknown`, `(Not specified)`,
  `none`, `null` (sin distinguir mayúsculas) se normalizan a `null`; el resto se
  conserva tal cual. `role_category` y `job_id` son obligatorios no vacíos.
- Salario y fecha: validación vía `schema.validate_offer_profile` (nullable,
  `0 <= salario <= 1_000_000`, `min <= max`, fecha ISO `YYYY-MM-DD` válida).
  Cualquier perfil inválido lanza `FeaturesError` con los errores del esquema.
- Construcción de perfiles y serialización solo con los 10 campos de
  `OfferProfile`; sin claves extra.

### 3.2 Tokenización (vocabulario BM25 público cerrado)

- Documento de cada oferta (orden fijo): skills canónicas del perfil (ya
  resueltas según §3.1) en orden de taxonomía (token = nombre canónico exacto,
  p. ej. `Python`, `Go`, `R`, `Power BI`) y después tokens categóricos con
  prefijo y `:` (nunca `=`, para no
  colisionar con parámetros SAS ni claves prohibidas):
  - `role:<role_category>` (siempre, obligatorio);
  - `seniority:<valor>` si no es `null`;
  - `country:<valor>` si no es `null`;
  - `work_mode:<valor>` si no es `null`.
- Deduplicación por documento; sin `title`/`company_name`/`job_url`/texto
  libre. Cada token debe ser texto no vacío, de una línea y ≤ 80 caracteres
  (límite del contrato); si un valor categórico real lo incumpliera se lanza
  `FeaturesError` en vez de truncarlo en silencio.
- Los prefijos evitan colisiones entre campos (p. ej. `role:Remote` vs
  `work_mode:Remote`) y ningún token generado coincide con claves prohibidas ni
  patrones del contrato. `SAS` no está en el catálogo de 95 skills del snapshot
  (sí está `SAP`, usado en el fixture); la exención `vocabulary_key_exemptions=
  ["sas"]` se prueba añadiendo `SAS` a `skill_vocab`/`skill_aliases`/`bm25`
  sobre el artefacto ensamblado (sigue pasando el contrato).

### 3.3 BM25/IDF

- `bm25_stats` acepta documentos de tokens o perfiles/registros (misma ruta de
  tokenización). `N` = número de documentos; `doc_freq[token]` = documentos que
  contienen el token (entero ≥ 1, solo tokens con `df >= 1`); `idf[token] =
  ln(1 + (N - df + 0.5) / (df + 0.5))` (forma Okapi positiva); `avg_len` =
  media de longitudes de documento (incluye documentos vacíos); `k1=1.5` y
  `b=0.75` de `features_v1.json`. Claves de `idf`/`doc_freq` ordenadas
  lexicográficamente. Corpus vacío: mapas vacíos, `avg_len=0.0` (sin división
  por cero).
- `bm25_score` = suma sobre los tokens de consulta de `idf * (tf*(k1+1)) /
  (tf + k1*(1 - b + b*dl/avg_len))`; términos ausentes del vocabulario o `tf=0`
  aportan 0; consulta/documento vacío o `avg_len<=0` devuelven `0.0`.
- Determinista: mismos documentos → mismas claves/valores; sin red, disco ni
  estado global.

### 3.4 Co-ocurrencia skill/rol

- `skill_role_cooccurrence`: filas = las 95 skills en orden `skill_vocab()`
  (todas, aunque tengan fila de ceros); columnas = valores únicos ordenados de
  `role_category` del corpus o `role_vocab` explícito (lista sin duplicados).
  Cada oferta suma 1 por cada skill canónica distinta en su rol (sin doble
  conteo por duplicados); perfiles de manual con skills fuera de catálogo se
  ignoran en la matriz. Orden de perfiles irrelevante para el resultado.

### 3.5 SVD, semilla, signo y cuantización

- Sobre la matriz de co-ocurrencia `M` (skills × roles): camino **puro**
  (referencia canónica) calcula la matriz de Gram del lado menor (`MᵀM` si
  `roles <= skills`, si no `MMᵀ`) y aplica **Jacobi simétrico cíclico
  determinista** con `max_iters=100` y `tolerance=1e-10`; `random.Random(seed)`
  fija el orden de rotaciones de cada barrido (semilla registrada en config,
  payload y artefacto, elimina ambigüedad en subespacios degenerados).
  Autovalores ordenados desc. (empate → índice original); `σ = sqrt(λ)`;
  componentes con `λ <= tolerance` se tratan como nulas y se rellenan con
  ceros si hay menos componentes que `dim`. Vectores LSA: skill `= u·σ`, rol
  `= v·σ` (mismo espacio).
- **Convención de signo:** para cada par singular `(u, v)`, el componente de
  mayor valor absoluto de `u` (lado skills; empate → primer índice) se hace
  positivo y se aplica el mismo signo a `v`; vector nulo → todo ceros. Esto
  elimina la ambigüedad ± del SVD y mantiene coherente el par skill/rol.
- **Cuantización:** entero con redondeo determinista **half-away-from-zero** a
  escala `scale=1000` (`floor(x*scale+0.5)` si `x>=0`; `-floor(-x*scale+0.5)`
  si `x<0`; nunca `-0`). Enteros JSON finitos, dimensión exacta `dim=4`.
- **Backend `numpy` opcional:** `np.linalg.svd(M, full_matrices=False)` con la
  misma convención de signo, mismo corte (`σ² <= tolerance`) y misma
  cuantización; `backend="auto"` usa `numpy` si está importado y `pure` si no;
  `backend="numpy"` sin `numpy` lanza `FeaturesError`; `backend="pure"` no toca
  `numpy`. En el fixture sintético ambos caminos producen **vectores enteros
  idénticos** (comprobado en test; `pytest.importorskip("numpy")`).
- **Disponibilidad local:** Python 3.11.9, `pytest` y `numpy` 1.26.4 locales
  disponibles; `numpy` **no** se añade a `requirements.txt` (opcional). Su
  disponibilidad/versión en el clúster de job DBR `17.3.x-scala2.13` sigue
  **`[NO VERIFICADO]`** hasta T-07; si no está, el camino puro es el respaldo
  aprobado.
- **Valores justificados (`features_v1.json`):** `k1=1.5` y `b=0.75` son los
  valores estándar de Okapi BM25; `dim=4` coincide con el fixture/contrato de
  T-02, cubre con holgura los 7 roles del snapshot y mantiene diminuto el
  artefacto (95×4 + 7×4 enteros); `seed=42` coincide con la semilla del meta de
  T-02 y hace reproducible el orden de rotaciones; `scale=1000` da precisión de
  milésimas con enteros compactos; `max_iters=100` y `tolerance=1e-10` acotan
  la convergencia de Jacobi y el corte de componentes nulas (el fixture
  converge en pocos barridos y sus 4 valores singulares son claramente > 0).

### 3.6 Índice de ofertas, cobertura y escáner

- `build_offer_index`: lista ordenada por `job_id` (duplicados lanzan
  `FeaturesError`), con `job_id`, campos permitidos no nulos (`role_category`,
  `seniority`, `country`, `work_mode`, `employment_type`,
  `salary_min_eur`, `salary_max_eur`, `posted_date`) y `skill_ids` (ids enteros
  de `skill_vocab`, ordenados; lista vacía si no hay skills). Los campos
  opcionales nulos se omiten; nunca copia texto interno ni presentación.
  `source_scraper` no está en el perfil ni en la allowlist de `offer_index`
  (retirado el 2026-12-27; el contrato lo rechaza como subclave no permitida).
- `measure_coverage`: total de ofertas, ofertas con ≥ 1 skill catalogada, tasa,
  entradas de skill únicas por oferta (total y catalogadas) y su tasa, ofertas
  con salario usable y tasa, y desglose por `role_category`, `seniority` y
  `country` (nulos → `"unspecified"`). Salario usable = existe al menos un
  extremo y el punto medio de los extremos presentes está en `(0, 1_000_000]`
  con `min <= max` (espeja la regla `SalaryMidAnnual_EUR > 0` del dashboard).
  Resultado JSON serializable, determinista y sin PII.
- `scan_forbidden_content`/`assert_no_internal_text`: reutiliza en solo lectura
  `contract.load_config()` (`forbidden_keys`, `forbidden_key_prefixes`,
  `vocabulary_key_exemptions`, `limits.max_text_length`, `value_patterns`) y
  recorre claves y valores de cualquier nivel como el contrato (claves/valores
  de una línea, ≤ 120, patrones PII/secretos/marcador interno; `numeric_only`
  exento en campos hex declarados; `SAS` solo permitido como clave en mapas de
  vocabulario si está declarado en `skill_vocab`). Se aplica en
  `build_model_sections`; los tests lo aplican también a perfiles, tokens,
  `offer_index` y cobertura.

## 4. Decisiones y desviaciones

- **Mensajes de error de la API en español** (identificadores, docstrings y
  comentarios en inglés): se sigue la constitución y la convención ya fijada en
  `schema.py`/`taxonomy.py`/`extract.py` y exigida por `verifier-T-03.md`
  (MENOR-1). No se añaden mensajes de usuario en inglés.
- **`SAS` no existe en el catálogo de 95 skills del snapshot** (solo `SAP`). No
  se modificó la taxonomía de T-03; el fixture usa `SAP` y la exención `sas` del
  contrato se cubre con un artefacto extendido en test (añadiendo `SAS` a
  `skill_vocab`, `skill_aliases`, `bm25.idf` y `bm25.doc_freq`), que valida con
  `validate_artifact == []`, y con un payload del escáner que declara `SAS` en
  `skill_vocab`.
- **`case_sensitive` (`Go`/`R`) sigue fuera del allowlist de T-02** (INFO-1):
  no se toca el contrato; los perfiles resuelven las variantes de caja al
  canónico y solo `Go`/`R` exigen su grafía exacta (§3.1), los tokens usan el
  nombre canónico y el traspaso a consumidor/página queda para T-09/T-11.
- **`taxonomy_version="v1"`** en payloads, artefacto ensamblado y meta de test
  (INFO-4); `fixtures/valid/recommender.json`/`meta.json` de T-02 no se tocan.
- **`features_version` no está en el allowlist del artefacto de T-02:** se
  expone en `features_v1.json`, en `build_embeddings`/`build_model_sections` y
  en los parámetros de entrenamiento (T-07); añadirlo al artefacto público
  requeriría cambio de contrato aprobado (no se hace aquí).
- **`offer_index` opcional y compacto:** nulos omitidos, orden `job_id`,
  `skill_ids` ordenados; en el fixture ocupa 3 599 bytes. En corpus real (decenas
  de miles de ofertas) puede acercarse al techo de 2 MiB: T-07/T-11 decidirán
  incluirlo completo, recortarlo o calcular el ranking sobre el export.
- **Escáner algo más flexible en rutas:** además de
  `model.skill_aliases`/`model.bm25.idf`/`model.bm25.doc_freq` del contrato,
  acepta las rutas sin prefijo `model.` para poder escanear secciones sueltas;
  fuera de esos mapas de vocabulario `SAS` sigue siendo clave prohibida.
- **Sin dependencias nuevas ni cambios en `requirements.txt`:** `numpy` solo se
  usa si está importado y se pide explícitamente o con `auto`.

## 5. Cobertura medida offline y `[NO VERIFICADO]` real

### 5.1 Fixture sintético (`fixtures/offers/synthetic_offers.json`)

- **Ofertas:** 16 perfiles válidos (`schema.validate_offer_profile == []` en
  todos), 7 categorías de rol cubiertas (Analytics Engineer 2, Data (Other) 2,
  Data Analyst & BI 3, Data Engineer 3, Data Scientist 2, Machine Learning & AI
  2, Other 2); `Go` en 1 oferta, `R` en 2, `Power BI`/`Python`/`SQL` con
  solapamiento; 1 oferta sin skills (`synth-offer-16`); 93 entradas de skill
  únicas en total (40 skills canónicas distintas usadas).
- **Cobertura de skills (offline sobre fixture):** ofertas con ≥ 1 skill
  catalogada = **15/16 = 0,9375 (93,75 %)**; entradas de skill = 93, catalogadas
  = 93, **tasa de cobertura = 1,0** (el fixture usa solo skills canónicas; el
  test de skills desconocidas con `COBOL` mide 2/4 = 0,5 y ofertas con catálogo
  1/3 ≈ 0,3333). `skill_entries` cuenta skills únicas por oferta.
- **Cobertura salarial (offline sobre fixture):** ofertas con salario usable =
  **10/16 = 0,625 (62,5 %)**; por rol: Analytics Engineer 1/2 (50 %), Data
  (Other) 1/2 (50 %), Data Analyst & BI 2/3 (66,67 %), Data Engineer 2/3
  (66,67 %), Data Scientist 2/2 (100 %), Machine Learning & AI 1/2 (50 %), Other
  1/2 (50 %); por seniority: Executive 1/1 (100 %), Junior 1/3 (33,33 %),
  Mid-Senior 5/5 (100 %), Senior 3/4 (75 %), unspecified 0/3 (0 %); por país:
  Ireland 1/2 (50 %), Netherlands 1/2 (50 %), Spain 4/5 (80 %), Switzerland 1/1
  (100 %), United States 3/3 (100 %), unspecified 0/3 (0 %).
- **Tokens/BM25:** 149 menciones de token en 16 documentos, `avg_len = 9,3125`,
  vocabulario cerrado de 59 tokens (40 skills canónicas usadas + 19 categóricos:
  7 roles, 4 seniority, 5 países, 3 modalidades); `doc_freq` p. ej. `Python` 10,
  `SQL` 11, `Azure` 3, `Go` 1, `R` 2, `role:Other` 2, `work_mode:Hybrid` 6.
- **Co-ocurrencia/SVD:** matriz 95×7 (7 roles ordenados), 93 co-ocurrencias
  totales; `singular_values` top-4 ≈ `[8,247323, 5,108990, 4,885125,
  2,986028]`; `embeddings.skill` 95×4 y `embeddings.role` 7×4 enteros; camino
  puro y `numpy` idénticos en el fixture.
- **Artefacto ensamblado de prueba (fixture):** `validate_artifact == []` con
  `contract.load_config()` y `today=2026-12-26`; tamaño JSON canónico **21 163
  bytes** (< 2 MiB y < 100 000 bytes asertados; secciones: `model` 20 706,
  `offer_index` 3 599, `skill_vocab` 5 311, `skill_aliases` 6 912, `bm25` 2 898,
  `embeddings` 1 518, vocabularios categóricos 328). El artefacto no contiene
  claves/valores prohibidos ni texto señuelo.

### 5.2 `[NO VERIFICADO]` sobre datos reales

- **Estado:** `[NO VERIFICADO]` la cobertura real de ofertas con ≥ 1 skill
  catalogada, la cobertura salarial real por segmento y `COUNT(DISTINCT JobID)`
  en `gold/web_export` (prod/dev), porque no hay export Parquet en el repo, no
  se usa red/CLI de Databricks/SQL warehouse/Spark runtime en T-04 y T-01 solo
  documentó pares (`63 657`/`38 074` catalogados) y una cota superior del 97,9 %.
- **Procedimiento (coste 0 €, sin SQL warehouse):**
  1. **Export descargado (offline):** sobre los Parquet de `gold/web_export`
     (`fact_offers`, `fact_offer_skills`, `dim_skill_list`; 20 columnas, sin
     `description_clean`), con DuckDB/pyarrow locales o Python puro: total de
     ofertas (`COUNT(DISTINCT job_id)`), ofertas con ≥ 1 skill catalogada
     (`COUNT(DISTINCT fs.JobID)` sobre `fact_offer_skills fs` unido a
     `dim_skill_list s` por `s.SkillName = fs.Skill`), % sobre el total,
     entradas catalogadas/totales, salario usable (`SalaryMidAnnual_EUR > 0`,
     `<= 1_000_000`, `min <= max`) global y por `role_category`/
     `experience_level`/`GeoCountry`; agregados sin texto interno ni PII. El
     mismo agregado se obtiene pasando los registros simulados por
     `features.measure_coverage`.
  2. **Clúster del job (T-07):** notebook/tarea `Build_CV_Recommender` leyendo
     `gold/web_export` con DataFrames de Spark y calculando las mismas métricas
     agregadas; nunca `gold/pbi_export` ni `description_clean`; sin SQL
     warehouse ni CLI de Databricks en T-04. Registrar en evidencia de T-07 y
     ajustar umbrales/presupuesto con T-05/T-11.

## 6. Comandos ejecutados y resultados

| Comando | Resultado |
|---|---|
| `python -m pytest databricks_notebooks/tests/test_cv_recommender_features.py -q -k "profile or bm25 or embedding or reproducible"` | **24 passed** |
| `python -m pytest databricks_notebooks/tests/test_cv_recommender_features.py -q` | **24 passed** |
| `python -m pytest databricks_notebooks/tests/test_cv_recommender_contract.py databricks_notebooks/tests/test_cv_recommender_extraction.py -q` | **68 passed** (contract 41 tras la retirada de `source_scraper`, extraction 27) |
| Sonda entre procesos con `PYTHONHASHSEED=0/12345/999` sobre `build_model_sections` (fixture) | JSON canónico idéntico en los 3 casos (20 809 bytes) |
| `python -m pytest databricks_notebooks/tests -q` | **No completado en tiempo razonable:** tras ~40 min avanzaba por 783/999 pruebas, retenido en tests Spark preexistentes (`test_integration_spark.py`/`test_pbi_export.py`, ajenos a T-04); 2 fallos observados en `test_genie_ontology_validate.py::test_metric_view_yaml_artifacts_match_render_byte_for_byte` y `test_metric_view_yaml_sync_rejects_missing_outdated_orphan_and_accepts_crlf` (reproducidos en aislamiento: CRLF del checkout en los YAML versionados, preexistentes y ajenos a T-04). Las 92 pruebas de `cv_recommender` (contract 41, extraction 27, features 24) pasan. |
| `git diff --check` | rc=0, sin salida |
| `git status --short` | Solo ficheros nuevos sin seguimiento de T-04 (`config/features_v1.json`, `embedding.py`, `features.py`, `fixtures/offers/`, `tests/test_cv_recommender_features.py`) y esta evidencia; sin `M`/`A`/`D` versionados, sin `git add`/commit. (Estado del cierre original de T-04; la corrección de alcance del 2026-12-27 se detalla en §9.) |

**Coste:** **0 €**; 0 ventanas SQL; 0 runs/jobs/deploy; warehouse no usado; sin
red ni CLI de Databricks.

## 7. Coste

**0 €.** No hubo red, CLI de Databricks, SQL warehouse, Spark runtime, runs,
jobs ni deploy. `numpy` local ya estaba disponible y no se añadió como
dependencia.

## 8. Traspasos a tareas posteriores

- **T-05 (banco/evaluación/umbrales):** usar `features.tokenize_profiles`,
  `bm25_stats`, `skill_role_cooccurrence`, `build_embeddings` y
  `measure_coverage` como línea base del banco sintético/holdout; fijar
  umbrales tras medir; el fixture de `fixtures/offers/` no es el banco
  etiquetado de `fixtures/synthetic_cvs/`; evitar en el banco las formas de
  prosa de `evidence/t03-extraction.md` §12; medir cobertura real con el
  procedimiento de §5.2.
- **T-07 (entrenamiento/MLflow/publicación):** confirmar disponibilidad de
  `numpy` en DBR 17.3 y elegir backend (`auto`/`pure`/`numpy`), registrar como
  params `features_version="v1"`, `taxonomy_version="v1"`, `seed=42`,
  `embedding_dim=4`, `scale=1000`, `max_tokens`/backend; medir cobertura real y
  tamaño del artefacto con el corpus real (decidir si `offer_index` cabe en
  2 MiB o se calcula sobre el export); no tocar el SQL warehouse; alinear meta
  con `taxonomy_version="v1"` (INFO-4).
- **T-08 (monitorización):** publicar en `ops.recommender_runs`/métricas las
  cifras de `measure_coverage` (cobertura de skills, cobertura salarial por
  segmento, ofertas sin skills), tamaño del artefacto, vocabulario BM25 (59 en
  fixture), backend y versión de features; definir alertas de drift con datos
  reales.
- **T-09 (retrieval/ranking/salario):** consumir `model.bm25` (`idf`,
  `doc_freq`, `avg_len`, `k1`, `b`), `model.embeddings` (skill alineado a
  `skill_vocab`; rol alineado a `role_vocab`), `model.offer_index` y los
  vocabularios; replicar en la consulta el mismo vocabulario de tokens
  (skills canónicas + prefijos `role:`/`seniority:`/`country:`/`work_mode:`);
  usar `k1`/`b` de config y `ranking_weights` versionados (no hardcodear);
  filtros opcionales con nulos sin excluir en silencio; salario con `n` y
  cobertura o abstención; no leer `description_clean`/texto libre.
- **T-11 (página pública/paridad JS/workflow):** publicar las secciones
  generadas sin `features_version` en el artefacto (allowlist T-02); replicar
  tokenización con prefijos y la resolución de skills de §3.1 (canónicas por
  `casefold` salvo `Go`/`R`, sensibles a caja; sin `case_sensitive` en el
  allowlist: codificarla explícitamente o proponer cambio de contrato aprobado);
  mantener la exención `SAS` solo en mapas de vocabulario; vigilar
  el tamaño (~21,2 KB canónicos en fixture, 21 163 bytes; el corpus real con
  `offer_index` puede crecer); validar `taxonomy_version="v1"`.
- **T-13 (docs/CI):** documentar `config/features_v1.json` (versión, semilla,
  dimensión, escala, k1/b, tolerancia), convenciones de tokenización/prefijos,
  cuantización/signo, `numpy` opcional con fallback puro, procedimiento de
  cobertura sin SQL warehouse y comandos de test de T-04.
- **Punto de parada del grupo T-01..T-04 (`tasks.md` §T-04):** T-04 cierra el
  grupo T-01..T-04; antes de continuar con T-05 hay que revisar `git log -p`
  del grupo contra la spec activa y no iniciar T-05 sin petición explícita de
  la persona.

## 9. Corrección de alcance (2026-12-27): retirada de `source_scraper`

- **Decisión de la persona:** `source_scraper` (sitio/scraper de origen) no es
  propio de la oferta y sale del recomendador completo: `OfferProfile`,
  `model.offer_index`, allowlist del contrato, `features.py`, fixtures
  sintéticos y tests. Sigue en `fact_offers`/`Prepare_Gold.py`/ELT/export/Power
  BI y `ai_extraction/**` como clave de deduplicación y columna de presentación;
  no se tocaron esos componentes.
- **Cambios:** `schema.py` (sin `source_scraper` en `OFFER_PROFILE_OPTIONAL`,
  validación, dataclass `OfferProfile` ni `to_dict()`), `contract.py` (fuera de
  `OFFER_INDEX_ALLOWED` y de `_check_offer_index`: pasa a ser subclave no
  permitida), `features.py` (no se lee ni copia; 778 líneas),
  `fixtures/offers/synthetic_offers.json` (16 líneas retiradas; 9 790 bytes),
  `fixtures/valid/recommender.json` y `meta.json` (sin `source_scraper` en las
  dos entradas de `offer_index`; `content_sha256`, `artifact_sha256` y
  `size_bytes` recalculados: 3 170 bytes) y tests
  `test_cv_recommender_contract.py` (41 tests; nuevo
  `test_artifact_offer_index_rejects_source_scraper` y rechazo en el esquema)
  y `test_cv_recommender_features.py` (24 tests, 993 líneas; el perfil expone
  10 campos y un registro con `source_scraper` como señuelo no lo propaga a
  perfil, tokens, `offer_index` ni secciones del modelo).
- **Documentación actualizada:** `plan.md` §2.2 (sin `source_scraper` en
  `OfferProfile`), `evidence/t01-gobierno.md` (§3.1, §3.3, §4.2 y notas de
  corrección), `evidence/t02-contract.md` (41 tests, fixture re-firmado y nota
  de corrección) y esta evidencia (`evidence/t04-features.md`).
- **Cifras actualizadas:** artefacto canónico del fixture **21 163 bytes**,
  `model` 20 706, `offer_index` 3 599; sonda entre procesos (3 semillas) JSON
  canónico idéntico de 20 809 bytes. BM25/SVD/cobertura **no cambian** (149
  tokens, `avg_len=9,3125`, 59 tokens de vocabulario, 15/16 ofertas con ≥1
  skill catalogada, 93/93 entradas catalogadas, 10/16 con salario usable;
  `singular_values` top-4 ≈ `[8,247323, 5,108990, 4,885125, 2,986028]`).
- **Comprobaciones (2026-12-27, coste 0 €, sin red/SQL/Spark):**
  `test_cv_recommender_features.py -k "profile or bm25 or embedding or reproducible"` → **24 passed**;
  `test_cv_recommender_features.py -q` → **24 passed**;
  `test_cv_recommender_contract.py` → **41 passed**;
  `test_cv_recommender_extraction.py` → **27 passed**;
  tres ficheros juntos → **92 passed**;
  `cli.py validate --config-dir databricks_notebooks/cv_recommender` → **rc=0**;
  `cli.py convergence --check specs/017-CV-Recommender/convergence.md` → **rc=0**;
  `git diff --check` → **rc=0**. Evidencia saneada: sin PII, secretos, rutas
  absolutas ni `description_clean` real.

## 10. Corrección de diseño (2026-12-27): resolución de skills insensible a mayúsculas salvo `Go`/`R`

- **Decisión de la persona:** en el perfil de oferta estructurado
  (`build_offer_profile`), resolver los nombres de skill sin distinguir
  mayúsculas/minúsculas contra el catálogo canónico, salvo las skills declaradas
  sensibles a mayúsculas (`Go`/`R`), que exigen su caja exacta.
- **Regla cerrada:** para cada valor bruto de `skills`: 1) si coincide
  exactamente con un nombre de `taxonomy.skill_names`, se acepta tal cual (así
  `Go`/`R` exactos se aceptan y el resto de canónicos también); 2) si no, se
  compara con `str.casefold()` contra los nombres canónicos no sensibles a caja
  (`not taxonomy.is_case_sensitive(name)`, es decir, todos menos `Go`/`R` en la
  taxonomía v1) y se mapea al canónico (`python`→`Python`, `sql`→`SQL`,
  `power bi`→`Power BI`); 3) en otro caso se descarta (`go`, `r`, `GO`, `SAS`,
  `COBOL`, `powerbi`, etc.). Salida: nombres canónicos deduplicados en orden de
  taxonomía (`skill_vocab`). No se aceptan alias arbitrarios ni se usa
  `lookup()` aislado. El mapa `casefold` conserva el primer canónico en orden de
  taxonomía si hubiera colisión (en v1 no hay colisiones; comprobado: 95 skills,
  únicas sensibles a caja `Go`/`R`).
- **Ficheros tocados:** `databricks_notebooks/cv_recommender/features.py`
  (`build_offer_profile` y docstring; 797 líneas),
  `databricks_notebooks/tests/test_cv_recommender_features.py` (25 tests,
  1 041 líneas: `test_offer_profile_resolves_skill_case_and_preserves_case_sensitive`
  sustituye al test de pertenencia exacta y se añade
  `test_offer_profile_resolved_skills_propagate_to_tokens_index_and_sections`,
  que comprueba tokens canónicos, `skill_ids` de `offer_index` y secciones del
  modelo) y esta evidencia. Sin cambios en `schema.py`, `contract.py`,
  `taxonomy.py`, `extract.py`, `embedding.py`, `cli.py`, configs, fixtures ni el
  resto de tests/specs.
- **Cifras:** el fixture sintético ya usa nombres canónicos, por lo que
  BM25/SVD/cobertura y artefacto **no cambian**: 149 tokens, `avg_len=9,3125`, 59
  tokens de vocabulario, `doc_freq` (`Python` 10, `SQL` 11, `Azure` 3, `Go` 1,
  `R` 2, `role:Other` 2, `work_mode:Hybrid` 6), 93 co-ocurrencias,
  `singular_values` top-4 ≈ `[8,247323, 5,108990, 4,885125, 2,986028]`; cobertura
  15/16 ofertas con ≥ 1 skill catalogada, 93/93 entradas catalogadas, 10/16 con
  salario usable; artefacto canónico del fixture **21 163 bytes** (`model`
  20 706, `offer_index` 3 599), `validate_artifact == []`.
- **Comprobaciones (2026-12-27, coste 0 €, sin red/SQL/Spark):**
  `test_cv_recommender_features.py -q -k "profile or bm25 or embedding or reproducible"` → **25 passed** (rc=0);
  `test_cv_recommender_features.py -q` → **25 passed** (rc=0);
  `test_cv_recommender_contract.py` + `test_cv_recommender_extraction.py` +
  `test_cv_recommender_features.py` → **93 passed** (rc=0);
  `git diff --check` → **rc=0**. Evidencia saneada: sin PII, secretos, rutas
  absolutas ni `description_clean` real.
