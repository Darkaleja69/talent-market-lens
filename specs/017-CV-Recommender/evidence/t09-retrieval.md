# Core de retrieval híbrido, ranking, salarios y reporte — T-09 (spec 017)

- **Fecha:** 2026-12-28 (incluye correcciones tras `verifier-T-09.md`)
- **Rama / worktree:** `spec/017-cv-recommender` · `talent-market-lens-017`
- **Alcance:** lógica pura de recomendación que consumirán la CLI y la página:
  `retrieval.py` (recuperación híbrida BM25 + coseno, fusión configurable y
  filtros duros), `ranking.py` (reranking trazable con pesos versionados),
  `salary.py` (rango salarial con cobertura y abstención), `report.py` (informe
  top-k sin PII, serialización canónica), configs versionadas nuevas
  (`retrieval_v1.json`, `rerank_v1.json`, `salary_v1.json`) y tests offline.
  Sin CLI `match`, sin página/JS, sin LLM, sin cambios en contrato, artefacto,
  `ranking_v1.json`, `cli.py` ni en tareas posteriores.
- **Coste:** **0 €**. Solo librería estándar + `pytest` en tests; `numpy` local
  opcional (import perezoso dentro de función) con camino puro de respaldo; sin
  red, sin Spark, sin SQL warehouse, sin CLI Databricks, sin prod ni runs.
- **Saneado:** sin tokens, SAS, claves, rutas absolutas, correos reales, PII ni
  identificadores/hashes reales. Se usan el fixture sintético
  `fixtures/synthetic_cvs/artifact_fixture.json` (16 ofertas `synth-offer-*`),
  el banco sintético y ofertas sintéticas ya versionadas; los tests de PII usan
  marcadores inventados (`example.invalid`, `600 000 000`, `Alex Sample`) que no
  se persisten en artefactos ni evidencia.

## 1. Fuentes y alcance

- `docs/constitution.md`: stack simple (stdlib; `numpy` opcional ya aprobado),
  lógica en módulos comprobables, lógica/UI separadas, tests por cambio
  funcional, identificadores/comentarios en inglés y mensajes de usuario en
  español.
- `specs/017-CV-Recommender/spec.md`: RF-5 (retrieval híbrido y ranking
  trazable), RF-6 (salarios con cobertura y abstención), RF-7/RF-12/RF-16 como
  contexto de evaluación/CLI/presupuesto; criterio de aceptación 1 (core puro
  con tests offline y `numpy` opcional con camino puro de respaldo).
- `specs/017-CV-Recommender/plan.md` §2.1–§2.3: rutas `retrieval.py`,
  `ranking.py`, `salary.py`, `report.py`; corpus público solo desde
  `fact_offer_skills`/`offer_index`, BM25 con vocabulario cerrado (skills
  canónicas + categóricos con prefijo), vector de consulta como media de
  embeddings de skills, coseno, fusión y reranking configurables, salida top-k
  con evidencia/desglose/salario o abstención.
- `specs/017-CV-Recommender/tasks.md` bloque T-09: comprobación
  `python -m pytest databricks_notebooks/tests/test_cv_recommender_retrieval.py -q -k "hybrid or filter or ranking or salary or abstain or coverage"`,
  evidencia `evidence/t09-retrieval.md`, coste 0 €.
- Evidencias previas: `t02-contract.md` (esquema cerrado y validadores),
  `t04-features.md` (§3 tokens/BM25/SVD, fixture de 16 ofertas),
  `t05-eval.md` (§3.3 scoring acotado y traspasos a T-09),
  `t06-mlflow-offline.md` (§3.1 artefacto y `ranking_v1.json`).
- Código reutilizado sin modificar: `schema.py`, `contract.py`, `features.py`,
  `embedding.py`, `evaluate.py`, `training.py`, `extract.py`, `taxonomy.py`,
  `cli.py`, `config/ranking_v1.json` y el resto de configs/fixtures/tests
  existentes.

**Restricciones respetadas:** no se modificaron `spec.md`, `plan.md`,
`tasks.md`, `convergence.md`, `evidence.md`, `AGENTS.md`, `docs/**`,
`Prepare_Gold.py`, `ai_extraction/**`, `schema.py`, `contract.py`,
`taxonomy.py`, `extract.py`, `features.py`, `embedding.py`, `evaluate.py`,
`training.py`, `mlflow_tracking.py`, `publish.py`, `monitor.py`, `cli.py`,
`config/ranking_v1.json`, fixtures, tests previos ni el artefacto. No se
añadieron dependencias; no hubo `git add`, commit, push, merge ni tag. Todos
los ficheros nuevos son UTF-8 sin BOM, LF, sin espacios finales y con salto
final.

## 2. Ficheros, API y configuración nuevos

| Ruta | Contenido |
|---|---|
| `databricks_notebooks/cv_recommender/retrieval.py` | Recuperación híbrida pura (948 líneas): config estricta, tablas del modelo, perfiles/consulta, filtros duros, BM25 + coseno, fusión `weighted_sum`/`rrf`, abstención y `RetrievalResult`. `numpy` solo se importa dentro de `_import_numpy`/`resolve_backend`. |
| `databricks_notebooks/cv_recommender/ranking.py` | Reranking trazable (758 líneas): config estricta de pesos/bandas/frescura, componentes normalizados, referencia de evidencia sin texto libre del CV (`"<skill> @ cv[start:end]"`) y spans, `salary_range`, validación `schema.validate_recommendation` y `RankingResult`; `SalaryError` de config se envuelve en `RankingError`. `numpy` opcional vía `retrieval.resolve_backend` para coseno de rol (sin import de `numpy` en el módulo). |
| `databricks_notebooks/cv_recommender/salary.py` | Rango salarial por segmento (265 líneas): config estricta, `segment_key`, `estimate_salary_range`, cobertura `n/total`, mediana robusta y abstención sin cifras; salida validada con `schema.validate_salary_range`. |
| `databricks_notebooks/cv_recommender/report.py` | Informe determinista (190 líneas): `build_report` (honra `top_k` derivando `retrieval_top_n = max(default_top_n, top_k)` y rechazando un `retrieval_top_n < top_k` explícito), `report_to_bytes`/`report_to_json`, validación de recomendaciones y referencia de evidencia (`^.+ @ cv\[\d+:\d+\]$`), serialización canónica con `contract.canonical_json_bytes`. |
| `databricks_notebooks/cv_recommender/config/retrieval_v1.json` | `retrieval_version="retrieval_v1"`, `fusion_method="weighted_sum"`, `weights=null` (usa `model.ranking_weights`), `rrf_k=60`, `min_hybrid_score=0.005`, `default_top_n=10`, `skill_weighting="uniform"`. |
| `databricks_notebooks/cv_recommender/config/rerank_v1.json` | `rerank_version="rerank_v1"`, `top_k=5`, `neutral_component=0.5`, `freshness_half_life_days=180`, bandas de seniority (`Junior` `[0,1.5)`, `Mid-Senior` `[1.5,5)`, `Senior` `[5,10)`, `Executive` `[10,∞)`) y pesos `hybrid=0.35`, `skills_matched=0.25`, `skills_missing=-0.1`, `role=0.15`, `seniority=0.08`, `location=0.07`, `salary=0.05`, `freshness=0.05` (máximo alcanzable 1.0). |
| `databricks_notebooks/cv_recommender/config/salary_v1.json` | `salary_version="salary_v1"`, `min_offers=3`, `segment_fields=["role_category","seniority","country"]`, `round_digits=2`. |
| `databricks_notebooks/tests/test_cv_recommender_retrieval.py` | 36 tests offline; todos los nombres contienen una palabra clave lowercase oficial (`hybrid`, `filter`, `ranking`, `salary`, `abstain` o `coverage`). |
| `specs/017-CV-Recommender/evidence/t09-retrieval.md` | Esta evidencia. |

**Por qué se añaden configs nuevas y no se toca `ranking_v1.json`:** el formato
de `ranking_v1.json` está cerrado por `training.validate_ranking_config`
(raíz exacta `ranking_version`/`weights`; pesos exactos `bm25`/`vector`) y su
contenido se refleja en `model.ranking_weights` del artefacto, en los hashes del
fixture/entrenamiento y en los tests T-04..T-08 (`content_sha256`, `model_version`,
manifiestos y `gate_metrics`). Cambiar su esquema rompería el contrato firmado
y la compatibilidad del artefacto. Por eso `ranking_v1.json` sigue intacto: la
fusión de retrieval usa `model.ranking_weights` por defecto y puede
sobrescribirse con `retrieval_v1.json.weights`; el reranking tiene su propia
configuración versionada `rerank_v1.json`; el salario, `salary_v1.json`.

**API pública relevante:**

- `retrieval`: `RetrievalError`, `validate_retrieval_config`,
  `load_retrieval_config`, `get_default_retrieval_config`,
  `resolve_retrieval_config`, `resolve_artifact`, `model_tables`,
  `offers_from_artifact`, `coerce_offers`, `coerce_cv_query`,
  `build_query_vector`, `cosine_similarity`, `resolve_backend`, `RetrievalResult`,
  `retrieve(artifact, query, *, offers=None, filters=None, config=None, top_n=None, backend="auto")`.
  Acepta el artefacto completo (`artifact_fixture.json`) o el `model` desnudo;
  con `offers=None` reconstruye perfiles desde `model.offer_index` (reutiliza
  `evaluate.offer_profiles_from_artifact`); los filtros de `query.preferences`
  se combinan con `filters` (claves explícitas sobrescriben por clave).
- `ranking`: `RankingError`, `validate_rerank_config`, `load_rerank_config`,
  `get_default_rerank_config`, `resolve_rerank_config`, `RankingResult`,
  `rerank(artifact, query, retrieval_result, *, offers=None, config=None, salary_config=None, top_k=None, as_of=None, apply_urls=None, backend="auto", model_version=None, data_date=None)`.
  Consume un `RetrievalResult`; con `model` desnudo exige `model_version` y
  `data_date` explícitos; `ranking_version` sale del artefacto completo si
  existe (si no, `None`). Los errores de `salary_config` se convierten en
  `RankingError`.
- `salary`: `SalaryError`, `validate_salary_config`, `load_salary_config`,
  `get_default_salary_config`, `resolve_salary_config`, `segment_key`,
  `estimate_salary_range(offer_or_profile, offers, config=None)`.
- `report`: `ReportError`, `REPORT_VERSION="report_v1"`,
  `build_report(artifact, query, *, offers=None, filters=None, retrieval_config=None, rerank_config=None, salary_config=None, top_k=None, retrieval_top_n=None, backend="auto", as_of=None, apply_urls=None, model_version=None, data_date=None)`.
  `report_to_bytes`, `report_to_json`. Si `retrieval_top_n` no se indica, usa
  `max(default_top_n, top_k)`; un `retrieval_top_n` explícito menor que `top_k`
  se rechaza con `ReportError`; si tras filtros/corpus quedan menos candidatos,
  devuelve los disponibles (`len(recommendations) <= top_k`).

**Validación de configs:** los tres `validate_*_config` devuelven listas de
hallazgos en español, rechazan claves ausentes/extra, versiones distintas de la
única soportada y tipos/rangos inválidos (incluidos booleanos donde se espera
entero y NaN/Infinity o claves duplicadas vía `contract.loads_strict`). Los
`load_*` lanzan sus errores (`RetrievalError`/`RankingError`/`SalaryError`,
subclases de `ValueError`) y `get_default_*` devuelve copia independiente
cacheada. Cambiar pesos de config cambia puntuación/orden (probado).

## 3. Diseño de retrieval híbrido y filtros

- **Entrada y vectores:** la consulta se valida con `schema.validate_cv_query`
  y solo usa nombres canónicos exactos presentes en `model.skill_vocab`; las
  skills desconocidas se ignoran y se reportan ordenadas en
  `unknown_skills`. El vector de consulta es la media uniforme (config
  `skill_weighting="uniform"`) de las filas de `model.embeddings.skill` de las
  skills conocidas, procesadas en orden de `skill_vocab` (suma en punto flotante
  determinista). El vector de oferta es la media de los vectores de sus skills
  más el vector de su rol (`model.embeddings.role` alineado a
  `model.role_vocab`), coherente con `evaluate._rank_with_context`; skills de
  oferta fuera del vocabulario o rol ausente se omiten y un vector nulo da
  coseno 0. La similitud es el coseno acotado a `[-1, 1]` (0 si vector nulo).
- **BM25:** tokens de consulta = skills canónicas conocidas (orden de
  vocabulario) + tokens categóricos con prefijo `features.SENIORITY_TOKEN_PREFIX`,
  `COUNTRY_TOKEN_PREFIX`, `WORK_MODE_TOKEN_PREFIX` tomados de
  `query.preferences` (semilla/modalidad/seniority); documento de oferta =
  `features.offer_tokens(profile)` (skills canónicas + `role:`/`seniority:`/
  `country:`/`work_mode:`). Se puntúa con `features.bm25_score` y
  `model["bm25"]` (`idf`, `avg_len`, `k1`, `b`); nunca se leen `title`,
  `company_name`, `job_url`, `description_clean` ni `source_scraper`.
- **Fusión configurable (`retrieval_v1.json`):**
  - Componentes: `bm25_component = bm25_raw / (1 + bm25_raw)` si
    `bm25_raw > 0` (si no, `0`); `vector_component = max(0, coseno)`.
  - Pesos: `w_bm25`, `w_vector` de `model.ranking_weights` salvo que
    `retrieval_v1.json.weights` sea un objeto explícito (se valida finito,
    `>= 0`, no ambos 0).
  - `weighted_sum` (por defecto):
    `hybrid = w_bm25 * bm25_component + w_vector * vector_component`.
  - `rrf`: rankings separados 1..N solo sobre señales positivas (`bm25_raw > 0`
    y `coseno > 0`), orden descendente con desempate `job_id` ascendente;
    `hybrid = Σ w_i / (rrf_k + rank_i)` (un término ausente aporta 0);
    `rrf_k` configurable (`60` por defecto).
  - `hybrid_normalized = hybrid / escala` acotado a `[0,1]`, con
    `escala = w_bm25 + w_vector` en `weighted_sum` y
    `(w_bm25 + w_vector) / (rrf_k + 1)` en `rrf`; es el componente `hybrid`
    que consume el ranking.
  - Todos los números públicos se redondean a **6 decimales** (`round` con
    `-0.0 → 0.0`) y el orden es `(-hybrid_score, job_id)`; `top_n` sale de
    config o parámetro (`default_top_n=10`). Cada candidato expone `job_id`,
    `bm25_raw`, `bm25_component`, `bm25_rank`, `vector_similarity`,
    `vector_component`, `vector_rank`, `hybrid_score`, `hybrid_normalized`.
- **Filtros duros:** `country`, `work_mode`, `seniority` (escalares o listas
  de textos, comparación exacta; `None`/vacío = filtro ausente) y
  `min_salary_eur` (número `>= 0`, exige `salary_max_eur >= mínimo` y excluye
  ofertas sin `salary_max_eur`). Si el filtro está presente, una oferta con
  valor ausente/`None` o no coincidente se excluye. Valores de `filters`
  desconocidos o tipos inválidos lanzan `RetrievalError`. La salida incluye
  `filters_applied = {"filters": {...normalizado...}, "total_offers": N,
  "eligible_offers": M, "excluded_offers": N-M}`.
- **Abstención (sin excepción):** `abstained=True` con `candidates=()` y motivo
  determinista por precedencia: `no_known_skills` (CV vacío o solo skills
  desconocidas), `no_candidates` (corpus/filtros sin ofertas elegibles),
  `insufficient_signal` (`best_hybrid_score < min_hybrid_score`, por defecto
  `0.005`). `RetrievalResult.to_dict()` es JSON estable.
- **Ejemplo sobre el fixture:** CV sintético `cv-ae-en.txt` (9 skills:
  `SQL, Python, BigQuery, Google Cloud, Data Engineering, Tableau, Looker,
  English, Spanish`), pesos por defecto `0.6/0.4`, `backend="pure"`:
  `synth-offer-12` obtiene `bm25_raw=8.928941`,
  `bm25_component=0.899284`, `vector_similarity=0.987135`,
  `hybrid_score=0.934425`; `best_hybrid_score=0.934425`, 10 candidatos
  (`default_top_n`). Con `fusion_method="rrf"` y `rrf_k=60` el mismo top-1 da
  `hybrid_score=0.016393` y `hybrid_normalized=1.0`; con `weights` solo BM25
  (`1.0/0.0`) o solo vector (`0.0/1.0`) cambian los candidatos y sus
  puntuaciones. Un CV con solo `Java` (skill conocida sin señal en el corpus)
  se abstiene con `insufficient_signal` y `best_hybrid_score=0.0`.

## 4. Reranking trazable y pesos versionados

- **Entrada:** `RetrievalResult` + `CvQuery` + artefacto (y perfiles del corpus
  para salario); los candidatos sin oferta en el corpus lanzan `RankingError`.
  Si el retrieval se abstuvo, el ranking devuelve `abstained=True`,
  `recommendations=()` y propaga `abstention_reason` (o
  `insufficient_signal` si no había candidatos sin motivo). `top_k` sale de
  config o parámetro (5 por defecto).
- **Componentes (todos redondeados a 6 decimales y acotados a `[0,1]` antes de
  ponderar):**
  - `hybrid`: `candidate.hybrid_normalized`.
  - `skills_matched`: `|skills conocidas del CV ∩ skills de la oferta| /
    |skills conocidas del CV|`.
  - `skills_missing`: `|skills de la oferta ausentes en el CV| /
    |skills de la oferta|` (0 si la oferta no tiene skills); se pondera con
    peso **negativo** (`-0.1` por defecto), por lo que actúa como penalización.
  - `role`: `max(0, coseno(vector_consulta, embedding_rol_oferta))`; usa
    `embeddings.role` por `role_vocab` (si falta el rol o el vector es nulo,
    0).
  - `seniority`: si `query.preferences.seniority` existe se usa como etiqueta
    objetivo; si no, se deriva de `years_experience` con las bandas
    configurables de `rerank_v1.json`. Coincidencia exacta = 1; etiqueta
    adyacente en la lista de bandas = 0.5; resto (o seniority de oferta
    ausente) = 0; sin preferencia ni años = `neutral_component` (0.5).
  - `location`: media de coincidencias exactas sobre las preferencias activas
    `preferences.country` y/o `preferences.work_mode` (1 si coinciden ambas,
    0.5 si solo una, 0 si ninguna; `None` en oferta no coincide); si no hay
    preferencias = `neutral_component`.
  - `salary`: solo si `preferences.min_salary_eur` es número y la oferta tiene
    salario usable (`features._salary_usable`); componente
    `min(1, salario_efectivo / min_salary_eur)` (salario efectivo =
    `salary_max_eur` si existe, si no `salary_min_eur`; `min<=0` → 1). Si no
    aplica (sin preferencia o sin salario usable) = `neutral_component`.
  - `freshness`: si `posted_date` existe,
    `2 ** (-max(0, (as_of - posted_date).days) / freshness_half_life_days)`
    (180 días por defecto); si falta la fecha = `neutral_component`. `as_of`
    es inyectable (`fecha YYYY-MM-DD` o `date`); precedencia de fecha de
    referencia: **`as_of` explícito > `data_date` explícito > `artifact["data_date"]`**
    (probado: `data_date="2027-01-01"` cambia la frescura como `as_of`, y un
    `as_of` explícito gana al `data_date` explícito). **Nunca** se lee el reloj
    (`datetime.now`/`utcnow`/`today` prohibidos y comprobados por AST + grep).
- **Total y salida:** `contribución_i = round(peso_i * componente_i, 6)`;
  `total = round(Σ contribuciones en orden fijo, 6)`; `score = total`;
  orden `(-score, job_id)` y `rank` 1..top_k. `score_breakdown` lleva
  `version="rerank_v1"`, las 8 contribuciones numéricas y `total` (cumple
  `_validate_score_breakdown`). Cada recomendación es un `schema.Recommendation`
  con exactamente las 10 claves obligatorias y se valida en runtime y en tests
  con `schema.validate_recommendation`.
- **Evidencia por skill:** `matched_skills` contiene `{"skill",
  "offer_field":"skills"}` más `cv_evidence_redacted` opcional con una
  **plantilla determinista sin texto libre del CV**:
  `"<skill> @ cv[start:end]"` usando la primera evidencia (menor `start`, luego
  `end`) del skill en la consulta; se omite si supera 120 caracteres o contiene
  saltos de línea. El nombre de skill es canónico del vocabulario y los offsets
  son enteros; ningún fragmento/snippet del CV (ni email, teléfono, URL, nombre
  propio u otro texto) se copia jamás. `report._validate_report` exige que
  `cv_evidence_redacted` cumpla `^.+ @ cv\[\d+:\d+\]$`, ≤120 caracteres y
  pase el escáner de contenido prohibido. No se añaden campos extra al item (el
  esquema cerrado no lo permite): la posición/span del CV se preserva también
  en `RankingResult.cv_skill_spans` y en el informe top-level `skill_spans`
  como `{"skill", "start", "end"}` (sin texto del CV), ordenado por orden de
  vocabulario y posición. `missing_skills` es la lista ordenada por
  `skill_vocab` de skills de la oferta ausentes en el CV.
- **`salary_range` y `apply_url`:** cada recomendación incorpora el resultado de
  `salary.estimate_salary_range` sobre el corpus recibido. `apply_url` es
  `None` salvo que el llamador aporte un mapa `apply_urls` explícito
  `job_id -> URL` (se valida texto de una línea); nunca se inventa ni se lee de
  la oferta.
- **Ejemplo (`cv-ae-en.txt`, top-1 `synth-offer-12`):**
  `{"version":"rerank_v1","hybrid":0.327049,"skills_matched":0.166667,
  "skills_missing":0.0,"role":0.133805,"seniority":0.04,"location":0.035,
  "salary":0.025,"freshness":0.047012,"total":0.774533}`. Top-5:
  `synth-offer-12 (0.774533)`, `synth-offer-06 (0.588776)`,
  `synth-offer-14 (0.586111)`, `synth-offer-04 (0.510045)`,
  `synth-offer-11 (0.495055)`. Los componentes `seniority/location/salary`
  valen `0.5*peso` cuando no hay preferencia/años (neutro documentado).

## 5. Salario, cobertura y abstención

- **Segmento:** `segment_fields` configurable (`["role_category","seniority",
  "country"]` por defecto; permitidos `role_category`, `seniority`, `country`,
  `work_mode`, `employment_type` sin duplicados). Cada valor `None` o cadena
  vacía se normaliza a `features.UNSPECIFIED_SEGMENT` (`"unspecified"`); la
  comparación es exacta y determinista. `segment_key` expone la clave.
- **Muestra y cobertura:** `n` = ofertas del segmento con salario usable según
  `features._salary_usable` (al menos un extremo válido en `(0, 1_000_000]`,
  `min <= max`); `total` = ofertas del segmento (incluidas sin salario);
  `coverage = round(n / total, 6)` (0.0 si `total == 0`). Para cada oferta
  usable `low`/`high` usan los extremos presentes (si falta uno se refleja el
  otro) y el punto medio es `(low + high) / 2`.
- **Resultado:** si `n >= min_offers` (3 por defecto) y `n > 0` →
  `status="ok"` con `n`, `coverage`, `min_eur = round(min(low), 2)`,
  `median_eur = round(median(midpoints), 2)`, `max_eur = round(max(high), 2)`
  (`min <= median <= max` garantizado por construcción y redondeo monótono).
  Si `n < min_offers` → `status="abstained"`, `n`, `coverage`, `reason`
  (`"no_salary_data"` si `n == 0`; `"insufficient_sample"` si `0 < n < min`) y
  **sin** `min_eur`/`median_eur`/`max_eur`. Toda salida se valida con
  `schema.validate_salary_range`. Nunca se inventan cifras.
- **Fixture:** con la config por defecto los segmentos del fixture tienen como
  máximo 1 oferta con salario en su combinación rol+seniority+país, por lo que
  el resultado por defecto es abstención (`synth-offer-01`:
  `{"status":"abstained","n":1,"coverage":1.0,"reason":"insufficient_sample"}`);
  `synth-offer-06` (segmento `unspecified` sin salarios) da
  `no_salary_data` con `n=0, coverage=0.0`. Con config de prueba
  `segment_fields=["seniority"]`, el segmento `Mid-Senior` (`n=5`, `total=5`,
  cobertura `1.0`) da `{"status":"ok","n":5,"coverage":1.0,"min_eur":32000.0,
  "median_eur":52500.0,"max_eur":110000.0}`; con
  `segment_fields=["role_category"]`, `min_offers=2`, `Data Engineer` da
  `n=2, coverage=0.666667, min=45000.0, median=63750.0, max=85000.0`.

## 6. Reporte sin PII

- `build_report` ejecuta retrieval → reranking → informe en memoria y devuelve
  un dict con claves estables: `report_version="report_v1"`, `model_version`,
  `data_date`, `ranking_version`, `retrieval_version`, `rerank_version`,
  `salary_version`, `top_k`, `abstained`, `reason`,
  `recommendations` (cada una validada con `schema.validate_recommendation` y
  su `salary_range` con `schema.validate_salary_range`) y `skill_spans`
  (`skill`/`start`/`end`, sin texto). No incluye timestamp, texto libre de la
  oferta, `title`, `company_name`, `description_clean`, `source_scraper`,
  `job_url` ni datos personales del CV.
- **`top_k` coherente:** si `retrieval_top_n` se omite, `build_report` pide a
  retrieval `max(retrieval_v1.default_top_n, top_k)` para poder devolver hasta
  `top_k` recomendaciones; si `retrieval_top_n` se pasa explícito debe ser
  `>= top_k` (si no, `ReportError`) y un `top_k` o `retrieval_top_n` no entero o
  `< 1` se rechaza con `ReportError`. Si tras filtros/corpus quedan menos
  candidatos, devuelve los disponibles (`len(recommendations) <= top_k`). En el
  fixture `top_k=5` devuelve 5 y `top_k=16` devuelve 16; con filtro país
  `Spain` y `top_k=16` devuelve los 5 candidatos disponibles.
- **Sin texto libre del CV:** `cv_evidence_redacted` dentro de `matched_skills`
  es exactamente la referencia determinista `"<skill> @ cv[start:end]"` (skill
  canónico + offsets), nunca un snippet ni un fragmento del CV. Así un nombre
  propio, email, teléfono u otro dato de la misma línea que la skill no puede
  colarse en la salida. `report._validate_report` vuelve a validar el esquema,
  exige el patrón `^.+ @ cv\\[\\d+:\\d+\\]$`, longitud ≤120 y una línea, y
  escanea el valor con `features.scan_forbidden_content`; los tests incluyen un
  caso adversarial con nombre/PII en la misma línea que `Python and SQL` y otro
  con un snippet manual sin redactar, verificando que ni el nombre ni el
  contacto aparecen en `matched_skills`, `cv_evidence_redacted` ni en el JSON.
  Los tests con ofertas crudas con señuelos (`SYNTHETIC INTERNAL TEXT`,
  `title`, `company_name`, `job_url`) comprueban que no se propagan.
- Serialización: `report_to_bytes` = `report_to_json(...).encode("utf-8")` =
  `contract.canonical_json_bytes(report)` (claves ordenadas, sin espacios,
  `ensure_ascii=False`, `allow_nan=False`). Misma entrada → mismos bytes; el
  informe del fixture `cv-ae-en.txt` ocupa **4 583 bytes**.
- **Alcance del escaneo:** el informe no es el artefacto público y su esquema
  cerrado exige claves que la denylist del artefacto prohíbe (`apply_url`) y
  `cv_evidence_redacted`; por eso `features.scan_forbidden_content` no se
  aplica al informe completo, sino a cada `cv_evidence_redacted` (además del
  escaneo ya realizado al construir el artefacto/perfiles). El contenido de
  oferta nunca viaja al informe (solo `job_id`, skills y salario) y `apply_url`
  solo se copia si el llamador lo aporta explícitamente. El CV bruto tampoco se
  pasa a `build_report` (solo `CvQuery` validado); T-10 debe seguir sin
  persistir/loggear el CV bruto en CLI.

## 7. Determinismo y backend NumPy/stdlib

- Sin `datetime.now()`/`utcnow()`/`today`/`time.time` en los cuatro módulos
  (comprobado por AST y grep en tests); la fecha de referencia para frescura es
  `as_of` explícito o, si falta, `data_date` explícito o, si falta,
  `artifact["data_date"]`.
- Redondeo fijo a 6 decimales en retrieval/ranking/componentes y a 2 en EUR;
  orden de claves/vocabularios y desempate por `job_id`; sin iterar `set` sin
  ordenar en salidas; configs parseadas con `contract.loads_strict` (sin claves
  duplicadas ni NaN/Infinity).
- **Backend `pure` (stdlib) y `numpy`:** `numpy` se importa únicamente dentro
  de `retrieval._import_numpy` (llamado por `resolve_backend`), nunca a nivel de
  módulo; `ranking` reutiliza `resolve_backend`. `backend="auto"` usa `numpy` si
  está disponible y cae a `pure` si el import falla (`ImportError`); `"numpy"`
  sin `numpy` lanza error legible; `"pure"` no toca `numpy`. El cálculo puro es
  la referencia; `numpy` solo vectoriza el coseno (mismas fórmulas y redondeo).
  Tests con `pytest.importorskip("numpy")` y con `__import__` bloqueado
  comparan `to_dict()`/bytes canónicos y confirman paridad byte a byte en
  retrieval, ranking y reporte (36 tests, ninguno requiere `numpy`).
- Se comprueba repetición en proceso, orden invertido de ofertas, serialización
  canónica y subprocesos con `PYTHONHASHSEED=1` y `987654321` (mismo JSON).
- AST de imports de los 4 módulos: prohibidos `requests`, `urllib`, `http`,
  `socket`, `pyspark`, `spark`, `databricks`, `sqlalchemy`, `pyodbc`, `mlflow`,
  `subprocess`, `azure`, `boto3`, `Prepare_Gold`, `ai_extraction` (ni siquiera
  perezosos); `numpy` solo aparece como import dentro de función en
  `retrieval.py`.

## 8. Tests y comandos ejecutados

Cobertura de los 36 tests (`test_cv_recommender_retrieval.py`):

- **hybrid**: fórmula `weighted_sum` manual sobre las 16 ofertas, skills
  desconocidas ignoradas/reportadas, fusión `rrf` con `rrf_k` y rangos,
  override de pesos de config que cambia resultado, `min_hybrid_score` y
  `insufficient_signal`, abstención por skills vacías/desconocidas, config
  `retrieval` válida/inválida y carga estricta, paridad `numpy`/`pure`/`auto`,
  fallback puro con `numpy` bloqueado.
- **filter**: país/modalidad/seniority/preferencias y filtros explícitos,
  exclusión de `None`, override por clave, `min_salary_eur` con
  `salary_max_eur >= min` y exclusión sin salario, filtro sin candidatos,
  corpus vacío, tokens categóricos de preferencias en BM25, errores de
  consulta/filtro/backend/duplicados.
- **ranking**: top-5 esperado con desglose y orden, validación
  `validate_recommendation`, componentes neutros, pesos de config que cambian
  puntuación/orden, evidencia trazable por skill con referencia determinista de
  posición sin texto libre (`"<skill> @ cv[start:end]"`), `offer_field`,
  `missing_skills` deterministas, spans, componentes
  rol/seniority/location/salary/freshness con `as_of` inyectable y bandas por
  años, precedencia `as_of`/`data_date` explícito, evidencia acotada, abstención
  propagada, `top_k` configurable, `apply_url` solo si se aporta, config
  `rerank`/`salary` inválida (`SalaryError` → `RankingError`), compatibilidad
  artefacto completo vs `model` desnudo, AST offline.
- **salary / coverage**: `ok` con `n`/cobertura/mediana y límites, cobertura
  parcial `0.666667`, abstención por muestra insuficiente y sin datos sin
  cifras, segmento `unspecified`, extremos simples, `validate_salary_range`,
  config `salary` válida/inválida y carga estricta.
- **abstain**: abstención de retrieval/ranking/reporte sin excepción con
  motivos `no_known_skills`, `no_candidates`, `insufficient_signal`; reporte
  superior con `abstained`/`reason` y recomendaciones vacías; salario
  `ok`/`abstained` de extremo a extremo.
- **reporte/privacidad/determinismo**: claves y versiones estables, bytes
  canónicos repetidos, `top_k` por encima de `default_top_n` (16 devuelve 16 y
  con filtro devuelve los disponibles) y rechazo de `retrieval_top_n < top_k`,
  sin PII sembrada (incluido nombre/PII en la misma línea que la skill) ni texto
  de oferta, solo referencias `"<skill> @ cv[start:end]"`, subprocesos con
  semillas distintas y orden de ofertas invertido, `report_to_json/bytes`.

| Comando | Resultado literal |
|---|---|
| `python -m pytest databricks_notebooks/tests/test_cv_recommender_retrieval.py --collect-only -q` | `36 tests collected in 0.57s` |
| `python -m pytest databricks_notebooks/tests/test_cv_recommender_retrieval.py --collect-only -q -k "hybrid or filter or ranking or salary or abstain or coverage"` | `36 tests collected in 0.44s` |
| `python -m pytest databricks_notebooks/tests/test_cv_recommender_retrieval.py -q -k "hybrid or filter or ranking or salary or abstain or coverage"` | `36 passed in 6.06s` |
| `python -m pytest databricks_notebooks/tests/test_cv_recommender_retrieval.py -q` | `36 passed in 6.04s` |
| `python -m pytest databricks_notebooks/tests/test_cv_recommender_contract.py databricks_notebooks/tests/test_cv_recommender_extraction.py databricks_notebooks/tests/test_cv_recommender_features.py databricks_notebooks/tests/test_cv_recommender_eval.py databricks_notebooks/tests/test_cv_recommender_mlflow.py databricks_notebooks/tests/test_cv_recommender_publish.py databricks_notebooks/tests/test_cv_recommender_monitor.py databricks_notebooks/tests/test_cv_recommender_retrieval.py -q` | `259 passed in 63.73s (0:01:03)` (223 previos: 41+27+25+28+17+47+38; + 36 nuevos) |
| `python databricks_notebooks/cv_recommender/cli.py validate --config-dir databricks_notebooks/cv_recommender` | rc=**0**; `Contrato válido: schema_version=1, artifact_max_bytes=2097152, meta_max_bytes=65536, ops=ops.recommender_runs; 1 fixture(s) o artefacto(s) validado(s).` |
| `python databricks_notebooks/cv_recommender/cli.py convergence --check specs/017-CV-Recommender/convergence.md` | rc=**0**; `Matriz de convergencia válida: 16 RF (En curso=5, Pendiente=7, Verde=4).` |
| `python databricks_notebooks/cv_recommender/cli.py eval --bank databricks_notebooks/cv_recommender/fixtures/synthetic_cvs --artifact databricks_notebooks/cv_recommender/fixtures/synthetic_cvs/artifact_fixture.json --require-thresholds` | rc=**0**; `Evaluación válida: model_version=v20261216-1a2b3c4d, data_date=2026-12-16, bank_version=synthetic_cvs_v1, thresholds_version=thresholds_v1; 30 consultas de recuperación (15 de banco + 15 holdout), 19 casos de abstención; umbrales cumplidos.` y métricas de línea base (`recall_at_10=0.983333`, `precision_at_5=0.293333`, `mrr=1.0`, `ndcg_at_10=0.944933`, `skill_coverage=0.880952`, `unknown_skill_rate=0.036364`, `abstention_accuracy=1.0`, `determinism_ok=True`) |
| `git diff --check` | rc=**0**, sin salida |
| `git status --short` | solo ficheros nuevos permitidos de T-09: `config/rerank_v1.json`, `config/retrieval_v1.json`, `config/salary_v1.json`, `ranking.py`, `report.py`, `retrieval.py`, `salary.py`, `databricks_notebooks/tests/test_cv_recommender_retrieval.py` y esta evidencia, más `specs/017-CV-Recommender/verifier-T-09.md` (informe independiente, no modificado por T-09); sin modificaciones versionadas (`M`), sin `git add`/commit/push |

**Comprobación de nombres de test:** `--collect-only -q` sin filtro da
`36 tests collected`; con el filtro oficial `-k "hybrid or filter or ranking or salary or abstain or coverage"`
también `36 tests collected`, por lo que el filtro selecciona el 100 % de los
tests del fichero. La suite completa `databricks_notebooks/tests` no se relanzó
en bloque (incluye suites Spark/CRLF preexistentes ajenas a T-09 documentadas
en T-02/T-04); se ejecutaron los 8 ficheros `test_cv_recommender_*.py`
existentes juntos: `259 passed`.

**Coste:** **0 €**; 0 ventanas SQL; 0 runs/jobs/deploy; sin red ni CLI de
Databricks; `numpy` local no fue obligatorio (pruebas puras y paridad con
`pytest.importorskip`).

## 9. Guía de UI y traspasos

- **UI:** no aplica en T-09; este código es local, puro y sin red/Spark. La
  presentación (CLI y página) se implementa en T-10/T-11 y debe limitarse a
  coordinar entradas/salidas con estas funciones y el artefacto publicado.
- **T-10 (responsable: CLI `cv-match`, privacidad/PDF y `test_cv_recommender_cli.py`):**
  usar `retrieval.retrieve`, `ranking.rerank`, `salary.estimate_salary_range` y
  `report.build_report`/`report_to_json`; cargar el artefacto con
  `contract.loads_strict`; construir `CvQuery` desde
  `extract.extract_cv(...).to_cv_query()` sin persistir/loggear el CV bruto,
  aplicar `redact_pii` antes de cualquier salida y no pasar texto libre al
  informe. `report` ya no copia texto del CV: `matched_skills[].cv_evidence_redacted`
  es la referencia `"<skill> @ cv[start:end]"` y `skill_spans` guarda
  `{skill,start,end}`; mantener esa garantía en la salida textual/JSON de la
  CLI. Para PDF en v1, extraer texto y reutilizar el mismo pipeline sin escribir
  el CV en repo/logs ni llamar a la red. La validación de las configs nuevas
  (`retrieval_v1.json`/`rerank_v1.json`/`salary_v1.json`) dentro de
  `cli.py validate` queda pendiente para T-10/T-13 (i-09-4; `cli.py` no se toca
  en T-09).
- **T-11 (responsable: página pública / paridad JS / workflow):** replicar en
  JS las fórmulas exactas documentadas: medianas/round, vector de consulta
  (media uniforme en orden `skill_vocab`), coseno de oferta skills+rol, BM25
  con tokens canónicos + prefijos, fusión `weighted_sum`/`rrf` con `rrf_k` y
  redondeo a 6 decimales, filtros duros y `min_salary_eur`, componentes de
  reranking y neutral 0.5, bandas de seniority, frescura con precedencia
  `as_of > data_date explícito > data_date del artefacto`, penalización
  negativa de ausentes, desempate `job_id`, salario con `n`/cobertura/
  abstención, claves del informe (`report_version="report_v1"`) y referencia de
  evidencia `"<skill> @ cv[start:end]"` sin texto del CV. Los fixtures dorados
  pueden generarse con `report.build_report` sobre `artifact_fixture.json` y
  los CV sintéticos; el snapshot actual da 36 tests y reporte de **4 583 bytes**
  para `cv-ae-en.txt`. No usar `title`/`company_name`/`description_clean` ni
  red con el CV.
- **T-13 (responsable: docs/runbook/CI/calibración):** documentar
  `retrieval_v1.json`, `rerank_v1.json`, `salary_v1.json`, la justificación de
  no tocar `ranking_v1.json`, las fórmulas y constantes (`SCORE_DIGITS=6`,
  `COVERAGE_DIGITS=6`, `min_hybrid_score=0.005`, `min_offers=3`,
  `neutral_component=0.5`, `rrf_k=60`, `freshness_half_life_days=180`), la
  referencia sin texto del CV y la validación de configs nuevas en la CLI si se
  enlaza allí. Revisar con datos reales la calibración de pesos/umbrales/
  segmentos salariales y la coherencia del filtro `min_salary_eur` (exige
  `salary_max_eur`; i-09-3) sin tocar tests para forzar cifras; valorar
  `skill_weighting` no uniforme si producto/JS lo pide (i-09-1); documentar que
  la paridad NumPy usa `pytest.importorskip` (i-09-5). Añadir la suite
  `test_cv_recommender_retrieval.py` (36 tests, ~6 s, sin red/Spark/SQL) al CI
  offline.
- **T-14/T-15 (responsable: prod/cierre):** la comprobación real en dev/prod
  con el artefacto publicado y la facturación real siguen fuera de T-09;
  registrar en `docs/costs.md` y `evidence/t14-prod.md`/`t15-close.md` sin PII.
  La matriz `convergence.md` mantiene RF-5/RF-6 en el estado que fije el
  orquestador tras la verificación independiente; T-09 no modifica
  `convergence.md`.

## 10. `[NO VERIFICADO]`

- **Calidad/ranking con datos reales y calibración de pesos, umbrales y
  segmentos salariales:** `[NO VERIFICADO]` en T-09; solo se ha medido sobre el
  fixture sintético de 16 ofertas y el banco sintético (por ejemplo, con la
  config de salario por defecto los segmentos del fixture quedan por debajo de
  `min_offers=3` y abstienen; el camino `ok` se ejercita con config de prueba).
  Procedimiento en T-13/T-14: ejecutar el pipeline puro sobre el export real
  (`gold/web_export`, sin `description_clean`), medir cobertura/ranking,
  revisar pesos/segmentos y versionar cambios de config sin relajar tests.
- **Artefacto real publicado con este artefacto/`offer_index`:** `[NO
  VERIFICADO]` (T-07/T-08 conservaron `challenger` y el gate rechazó los runs
  reales; no hay artefacto promovido publicado). El núcleo consume el mismo
  contrato que `artifact_fixture.json` y el artefacto de entrenamiento; la
  integración con la CLI y la página se verificará en T-10/T-11/T-14.
- **Rendimiento con corpus grandes:** `[NO VERIFICADO]`; el fixture tiene 16
  ofertas y el cálculo de salario recorre el corpus por recomendación. No se
  midió latencia/memoria con decenas de miles de ofertas; T-10/T-11/T-13
  decidirán si conviene indexar/agrupar segmentos o limitar candidatos.
- **Factura real y coste de runs:** `[NO VERIFICADO]`; T-09 coste 0 € (sin
  red/Spark/SQL/runs). La factura de T-07/T-08 sigue pendiente en T-13/T-14.

## 11. Correcciones tras `verifier-T-09.md` (2026-12-28)

- **v-09-1 (MAYOR, PII en evidencia del CV) — corregido:** `ranking.py` ya no
  copia `snippet_redacted` ni ningún texto del CV; `cv_evidence_redacted` es la
  referencia determinista `"<skill> @ cv[start:end]"` (o se omite si supera 120
  chars/saltos) y `skill_spans` conserva `{skill,start,end}`.
  `report._validate_report` exige el patrón `^.+ @ cv\[\d+:\d+\]$`, ≤120, una
  línea y escáner de contenido prohibido. Se añadió el test adversarial
  `test_report_ranking_pii_inside_skill_snippet_never_leaks` (nombre/PII en la
  misma línea que la skill y snippet manual sin redactar) y se retiró la
  limitación anterior de la evidencia; la salida ya no incluye texto libre del
  CV bajo ninguna circunstancia.
- **m-09-1 (`build_report(top_k=16)` devolvía 10) — corregido:**
  `report.build_report` resuelve `retrieval_top_n = max(default_top_n, top_k)`
  cuando no se indica y rechaza con `ReportError` un `retrieval_top_n < top_k`
  explícito; test `test_report_ranking_top_k_honours_and_validates_retrieval_top_n`
  comprueba `top_k=5` → 5, `top_k=16` → 16 con el fixture, 5 con filtro `Spain`
  (`len <= top_k`) y rechazo de parámetros incoherentes.
- **m-09-2 (`SalaryError` desde `ranking.rerank`) — corregido:**
  `salary.resolve_salary_config` se envuelve en `RankingError`; test
  `test_ranking_invalid_salary_config_raises_ranking_error` cubre la API directa
  y `ReportError` en reporte.
- **m-09-3 (`import socket` sin uso) — corregido:** eliminado del test.
- **m-09-4 (recuentos/afirmaciones de evidencia) — corregido:** recuentos
  actualizados `report.py` 190 líneas, test 1 714 líneas/36 tests, 259 passed
  totales, informe 4 583 bytes; se retiró la frase de “muestra el fragmento
  redactado” y se describe la referencia sin texto del CV.
- **m-09-5 / i-09-7 (ronda de reverificación) — corregidos:** docstring de
  `retrieval.retrieve` corregido a `model.ranking_weights` plano
  `{"bm25","vector","version"}` (sin `.weights`; comportamiento sin cambios) y
  eliminado el parámetro/fixture `ae_query` no usado en
  `test_hybrid_weighted_sum_matches_documented_formula` (test 1 714 líneas).
- **i-09-2 (precedencia de fechas) — corregido:** `as_of` explícito >
  `data_date` explícito > `artifact.data_date`; test
  `test_ranking_data_date_and_as_of_precedence_for_freshness` verifica que
  `data_date` explícito gobierna la frescura y que `as_of` explícito tiene
  prioridad.
- **i-09-1/i-09-3/i-09-4/i-09-5 — documentados como traspasos:** ponderación
  uniforme v1 (T-11/T-13), coherencia filtro salario `salary_max_eur` vs salario
  usable (T-13 con datos reales), validación de configs nuevas en CLI
  (T-10/T-13; `cli.py` no tocado), paridad NumPy con `pytest.importorskip`
  (T-13). Restricciones respetadas: sin commits/push, sin tocar
  `verifier-T-09.md` ni ficheros fuera del alcance de T-09.
