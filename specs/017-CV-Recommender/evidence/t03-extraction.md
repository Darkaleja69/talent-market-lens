# Taxonomía de skills y extracción determinista ES/EN con evidencia — T-03 (spec 017)

- **Fecha:** 2026-12-26
- **Rama / worktree:** `spec/017-cv-recommender` · `talent-market-lens-017`
- **Alcance:** taxonomía canónica versionada de las 95 skills del catálogo,
  alias ES/EN normalizados, extracción determinista con evidencia y spans
  exactos, redacción de PII, tasa de skills desconocidas y detección de idioma
  ES/EN; fixtures sintéticos y tests offline. Sin retrieval, ranking, features,
  evaluación, CLI ni cambios en tareas posteriores.
- **Coste:** **0 €**. Solo librería estándar + `pytest` en tests; sin red, sin
  LLM, sin Spark, sin CLI de Databricks, sin SQL, sin jobs/runs, sin deploy y
  sin tocar el warehouse. No se ejecutó nada contra el workspace.
- **Saneado:** sin tokens, SAS, API keys, rutas absolutas, correos reales ni
  datos personales. Los fixtures usan contactos sintéticos (dominio reservado
  `.invalid`, teléfono y documento de ceros) y no contienen nombres ni empresas
  reales. No se usó texto interno de ofertas ni datos reales.

## 1. Ficheros creados

| Ruta | Contenido |
|---|---|
| `databricks_notebooks/cv_recommender/config/taxonomy_v1.json` | `taxonomy_version` `"v1"`, procedencia (`databricks_notebooks/Prepare_Gold.py:SKILL_CATALOG`, snapshot `2026-12-16`), 9 categorías y las 95 skills `{name, category}` exactas del catálogo. |
| `databricks_notebooks/cv_recommender/config/skill_aliases_v1.json` | `taxonomy_version` `"v1"`, aliases ES/EN normalizados por skill canónica (claves de las 95 skills) y mapa `case_sensitive` con las grafías exactas de `Go` y `R`. |
| `databricks_notebooks/cv_recommender/taxonomy.py` | Paquete puro stdlib: normalización determinista con offsets, carga estricta (`utf-8-sig`, sin claves duplicadas), detección de conflictos, `lookup`, cobertura, alias sensibles a mayúsculas y exportación con forma de contrato (`skill_vocab`/`skill_aliases`). |
| `databricks_notebooks/cv_recommender/extract.py` | Paquete puro stdlib: `redact_pii`, `detect_language`, `extract_cv`, resultado con skills/evidencia/idioma/`unknown_rate` y `to_cv_query()` válido contra `schema.validate_cv_query`. |
| `databricks_notebooks/cv_recommender/fixtures/cvs/synthetic_cv_es.txt` | CV sintético ES con skills conocidas, contactos sintéticos y `unknown_rate` 0.0. |
| `databricks_notebooks/cv_recommender/fixtures/cvs/synthetic_cv_en.txt` | CV sintético EN equivalente, con contactos sintéticos y `unknown_rate` 0.0. |
| `databricks_notebooks/cv_recommender/fixtures/cvs/synthetic_cv_ood.txt` | CV sintético ES con tokens OOD (`COBOL`, `Kafka`, `Haskell`) para `unknown_rate > 0`. |
| `databricks_notebooks/cv_recommender/fixtures/cvs/synthetic_cv_no_signal.txt` | Texto ES sin skills ni tokens candidatos (`unknown_rate` 0.0, `candidate_count` 0). |
| `databricks_notebooks/tests/test_cv_recommender_extraction.py` | 27 tests offline; todos los nombres incluyen `extraction`, `taxonomy`, `evidence` o `determinism` para el filtro oficial. |
| `specs/017-CV-Recommender/evidence/t03-extraction.md` | Esta evidencia. |

**Restricciones respetadas:** no se modificaron `tasks.md`, `convergence.md`,
`evidence.md`, `spec.md`, `plan.md`, `AGENTS.md`, `Prepare_Gold.py`,
`ai_extraction/*`, `contract.py`, `schema.py`, `cli.py` ni `contract_v1.json`;
no se hizo `git add` ni commit. Todos los ficheros nuevos están en UTF-8 sin
BOM y LF.

## 2. Fuente del catálogo y matiz 95 skills / 9 categorías

- **Fuente offline canónica:** `databricks_notebooks/Prepare_Gold.py`
  (`SKILL_CATALOG`, líneas 61–113), copia exacta verificada programáticamente
  en test (AST de `Prepare_Gold.py` comparado par a par con el JSON). El
  snapshot documentado es `data_date 2026-12-16`. No hay copia local de
  `dim_skill_list`; `SKILL_CATALOG` es la fuente canónica offline y no se
  inventó ni recortó ninguna skill.
- **Conteo verificado:** **95 skills únicas** y **9 categorías reales**:
  `Programming Languages` 15, `Frameworks & Web` 15, `Cloud & DevOps` 15,
  `Data & AI` 19, `BI & Analytics` 5, `ERP & Platforms` 5,
  `Methods & Practices` 7, `Soft Skills` 7, `Languages` 7. Los nombres
  técnicos con símbolos (`C#`, `C++`, `Node.js`, `.NET`, `REST APIs`, `CI/CD`,
  `Power BI`, `SAS`...) se conservan literalmente.
- **Matiz respecto a T-01 (sin editar `t01-gobierno.md`):** T-01 dice «7
  categorías» porque solo 7 tenían pares en el snapshot de la spec 016; la
  taxonomía de T-03 usa las **95 skills / 9 categorías reales** del catálogo
  (`Soft Skills` y `Languages` también existen como categorías del catálogo)
  sin inventar ni recortar skills.
- **Aliases:** `skill_aliases_v1.json` contiene aliases ES/EN normalizados
  (variantes de idioma, siglas, plurales, acentos eliminados, espacios/case
  colapsados y frases multipalabra). Los alias no incluyen el nombre canónico
  normalizado; este se añade siempre en la carga salvo para los tokens
  sensibles a mayúsculas `Go`/`R` (ver §5).

## 3. Nombres y versión fijados; API pública

- **Versión:** `taxonomy_version = "v1"` (constante
  `taxonomy.TAXONOMY_VERSION` y valor de los dos JSON). Es el valor que
  `extract_cv(...).to_cv_query()` pone en `CvQuery.taxonomy_version`.
- **Config:** `databricks_notebooks/cv_recommender/config/taxonomy_v1.json` y
  `skill_aliases_v1.json` (7 621 y 8 880 bytes; muy por debajo del presupuesto
  del artefacto).
- **`taxonomy.py`:**
  - Errores: `TaxonomyError(ValueError)` y `AliasConflictError(TaxonomyError)`.
  - Normalización: `normalize_text(text)` y
    `normalize_with_offsets(text) -> (normalized, starts, ends)`.
  - Carga/construcción: `load_taxonomy(config_dir=None)` (lectura explícita),
    `get_default_taxonomy()` (caché `lru_cache` del config del paquete),
    `build_taxonomy(taxonomy_version, skills, aliases, case_sensitive=None)`.
  - Conflictos: `find_alias_conflicts(skill_names, aliases, case_sensitive=None)`
    devuelve `{alias_normalizado: [canónicas]}`.
  - `Taxonomy`: `taxonomy_version`, `skills` (dataclass `Skill(name, category)`),
    `categories`, `skill_names`, `lookup(alias)` (normaliza la entrada y
    devuelve canónica o `None`), `is_case_sensitive(alias)`,
    `aliases_for(skill)`, `explicit_aliases_for(skill)`, `match_aliases()`,
    `case_sensitive_tokens()`, `case_sensitive_aliases()`, `skill_vocab()`,
    `skill_aliases()`, `coverage()`.
- **`extract.py`:**
  - `redact_pii(text) -> str` (marcadores `[EMAIL]`, `[PHONE]`, `[URL]`,
    `[ID]`, determinista y reutilizable).
  - `detect_language(text) -> "es" | "en" | None`.
  - `extract_cv(text, taxonomy=None, language=None) -> ExtractionResult`.
  - `ExtractionResult` (dataclass frozen): `skills` (tupla de `ExtractedSkill`),
    `language`, `taxonomy_version`, `unknown_rate`, `candidate_count`,
    `unknown_count`, `skill_names`, `to_cv_query()`, `to_dict()`.
  - `ExtractedSkill` (dataclass frozen): `skill`, `start`, `end`,
    `snippet_redacted`, `matched_text`, `normalized`, `mentions`, propiedad
    `evidence -> {"start", "end", "snippet_redacted"}`, `to_dict()`.
  - `SNIPPET_MAX_LENGTH = 120`.

## 4. Normalización determinista

- `NFKD` + eliminación de marcas combinantes (diacríticos) + minúsculas +
  colapso de cualquier racha de espacios (incluidos saltos de línea y tabuladores)
  a un único espacio + `strip`.
- Se conservan los símbolos técnicos (`+`, `#`, `.`, `/`, `-`): `C++` → `c++`,
  `C#` → `c#`, `Node.js` → `node.js`, `.NET` → `.net`, `CI/CD` → `ci/cd`.
- `normalize_with_offsets` construye el texto normalizado junto con el offset
  original de inicio/fin de cada carácter normalizado (una marca diacrítica
  eliminada o una racha de espacios se mapea a su span original completo), de
  modo que todo match sobre el texto normalizado se traduce a un span exacto
  sobre el texto original recibido en memoria.
- Todos los alias de `skill_aliases_v1.json` están ya normalizados; el cargador
  rechaza un alias no normalizado, vacío, con salto de línea o de más de 80
  caracteres. El JSON se lee con `utf-8-sig` y se rechazan claves duplicadas y
  valores no JSON.

## 5. Matching, límites, frases, case-sensitivity y solapamientos

- **Recolección de candidatos:** se buscan todos los alias normalizados
  (insensibles a mayúsculas) sobre el texto normalizado y las formas sensibles a
  mayúsculas sobre el texto original. Límites de palabra con lookarounds
  (`(?<![\w])` al inicio; `(?![\w])` al final para alias terminados en
  letra/dígito; `(?![^\W\d])` para alias terminados en símbolo como `C++`/`C#`,
  que admiten dígitos de versión como `C++17` pero no letras). Las frases
  multipalabra usan el espacio normalizado (`gestión   de   proyectos` →
  `gestion de proyectos`; `Machine\nLearning` cruza saltos de línea).
- **Cobertura greedy:** todos los candidatos se ordenan por
  `(-longitud_span_original, inicio, canónica, alias)` y se acepta el primero
  que no solapa con ninguno ya aceptado; un span solapado se descarta. El orden
  es totalmente determinista. Después se ordenan por posición.
- **Tokens sensibles a mayúsculas (`Go`, `R`):** el mapa `case_sensitive` fija
  las grafías exactas `Go` y `R`. Solo se extraen con esa grafía exacta en el
  texto original; `go` y `r` en minúscula no extraen. Sus alias explícitos
  (`golang`, `go language`, `lenguaje go`; `r language`, `lenguaje r`,
  `r programming`, `programacion en r`) sí son insensibles a mayúsculas. Para
  `R` se rechaza además el contexto adyacente a `&` (`R&D`, `R & D`) para no
  confundir I+D. En `skill_aliases()` exportado no se incluye `go`/`r` en
  minúscula; las formas exactas se exponen en `case_sensitive_aliases()`.
  `lookup("go")`/`lookup("Go")` resuelven a `Go` (índice normalizado), pero
  `extract_cv` aplica la regla de mayúsculas.
- **Falsos positivos cubiertos por tests:** `R` no sale de `React`, `R&D` ni
  `I+D`; `Go` no sale de `Google` ni de `go` minúscula; `Java` no sale de
  `JavaScript`; no existe la skill `C` y no se extrae de `C++`/`CI/CD`/`C#`;
  `Excel` no sale de `Excelente`; `React Native` gana a `React` y no se
  devuelven ambas para la misma frase (sí ambas si hay menciones separadas);
  `Machine Learning` y `Deep Learning` se extraen como frases; `CI/CD` se
  reconoce tal cual y con variantes (`CI / CD`, `ci-cd`, integración/entrega
  continua, continuous integration/delivery/deployment); `NoSQL`, `MySQL` y
  `PostgreSQL` no generan `SQL`; `REST` aislado no genera `REST APIs`;
  `Microsoft Excel` sí extrae `Excel`; `React.js`/`Vue.js`/`Next.js` funcionan
  por alias más largos.
- **Conflictos de alias:** los nombres canónicos normalizados participan como
  alias implícitos; las formas `case_sensitive` normalizadas y los alias
  explícitos también. Si un alias normalizado apunta a más de una canónica, el
  cargador lanza `AliasConflictError` con mensaje legible en español (alias y
  canónicas) y `find_alias_conflicts` permite listarlos en tests. Variantes
  repetidas dentro de la misma canónica se deduplican con conjuntos; el JSON no
  admite alias duplicados en una lista. Un alias explícito que coincide con un
  token sensible a mayúsculas se rechaza (`TaxonomyError`). El config
  versionado no tiene conflictos (test); en particular `gcp` resuelve a `GCP`
  (canónica existente) y `google cloud platform` a `Google Cloud`, sin cruzar
  alias entre ambas porque el catálogo las lista como skills separadas.
- **Deduplicación y orden:** por skill canónica se conserva la **primera
  mención** como evidencia principal (`start`, `end`, `matched_text`,
  `normalized`), se cuenta `mentions` con todas las apariciones no solapadas y
  la salida se ordena por `(start, skill)`; sin duplicados por skill canónica.
- **Snippet:** se construye sobre el texto ya redactado, con tokens completos
  separados por espacios (nunca parte un marcador de PII), incluyendo el/los
  token(s) del match y ampliando alternando izquierda/derecha mientras quepa
  en **≤120 caracteres**; se colapsa a una sola línea. `evidence.start/end`
  son siempre offsets exactos sobre el texto original recibido.

## 6. Redacción de PII

- `redact_pii` y la construcción de snippets son deterministas, en memoria y
  sin dependencias de `contract.py`. Marcadores: `[EMAIL]`, `[PHONE]`, `[URL]`,
  `[ID]`.
- Patrones y prioridad (gana el primero no solapado): URL (`http://`,
  `https://`, `ftp://`, `www.`, dominios de perfil `linkedin.com/`,
  `github.com/`, `gitlab.com/`, `mailto:`), email, identificadores (DNI
  8 dígitos + letra, NIE X/Y/Z + 7 dígitos + letra, SSN, pasaporte), teléfonos
  (internacional con prefijo `+`, agrupado 3-3-3 y racha de 9 dígitos).
- No redacta años/fechas, decimales, versiones ni símbolos técnicos (`Node.js`,
  `C++`, `C#`, `.NET`, `CI/CD`, fechas ISO, horas). Se prueba que no hay falsos
  positivos en texto técnico.
- Los matches de skills que caen dentro de un span de PII (p. ej. una skill en
  un correo o URL) se descartan; los snippets usan el texto redactado completo,
  de modo que una PII pegada al fragmento queda como marcador entero (nunca se
  corta ni se filtra texto crudo). `extract_cv` no imprime ni registra el texto
  y no devuelve el CV completo.

## 7. `unknown_rate`: definición exacta

- **Token candidato:** se tokeniza el texto original con
  `[^\W_][\w+#./\-]*` y se recortan signos finales (`.,;:!?/_-`). Se ignoran
  tokens vacíos, tokens dentro de spans de PII, stopwords ES/EN y de cabeceras /
  contacto / verbos comunes (conjunto `_CANDIDATE_STOPWORDS`) y números sin
  letras. Un token cubierto por cualquier match conocido aceptado cuenta como
  **candidato conocido** en el denominador (si no es stopword/PII); un token no
  cubierto cuenta como candidato solo si tiene al menos 2 caracteres y forma
  técnica:
  - contiene `+` o `#`;
  - contiene `.` o `/` con todos los segmentos de longitud ≥2;
  - CamelCase/PascalCase con mayúscula interna precedida de minúscula;
  - todo mayúsculas/dígitos de longitud 2–8 con al menos 2 mayúsculas;
  - TitleCase alfabético que **no** es inicial de frase/línea (se excluyen
    inicio de texto/línea, tras `.!?:;` y tras viñeta).
- **Conteos y tasa:** se deduplican por token normalizado (sinónimo de
  minúsculas/sin diacríticos). `candidate_count` = tokens candidatos únicos;
  `unknown_count` = tokens candidatos únicos con al menos una aparición no
  cubierta; `unknown_rate = unknown_count / candidate_count` (sin redondeo);
  si `candidate_count == 0`, `unknown_rate = 0.0`. Con `Kafka` repetido cuenta
  una vez; una skill desconocida escrita en minúsculas o como TitleCase al
  inicio de línea/viñeta no se cuenta (límite documentado).
- **Mediciones:** CV ES sintético `unknown_rate = 0.0` (0 desconocidos / 33
  candidatos); CV EN `0.0` (0 / 31); CV OOD `0.6` (3 desconocidos: `COBOL`,
  `Kafka`, `Haskell` / 5 candidatos); texto sin señal `0.0` (0 / 0). Sonda
  `"Experiencia en Python, SQL y COBOL."` → 1 / 3 ≈ 0.3333.

## 8. Detección de idioma determinista

- Se redacta la PII y se normaliza el texto; se cuentan ocurrencias de palabras
  en conjuntos disjuntos de stopwords ES y EN (se elimina la intersección, p.
  ej. `a`/`no`), más 1 por cada `ñ`, `¿` o `¡` en el texto original en
  minúsculas como señal ES. Si `es_score > en_score` → `"es"`; si
  `en_score > es_score` → `"en"`; empate (incluido 0–0 o texto vacío) → `None`.
- `extract_cv` admite `language` explícito (`"es"`/`"en"`); otro valor lanza
  `ValueError` legible. El resultado es válido para `schema.CvQuery.language`
  (`"es"`, `"en"` o `null`). No se usa biblioteca externa ni red.

## 9. Cobertura medida y exportación para el artefacto

- **95/95** skills resolubles por su nombre canónico (`lookup(name) == name`);
  **94/95** tienen al menos un alias explícito distinto del nombre canónico
  normalizado. La única sin alias explícito es **GCP** (solo se resuelve por su
  nombre canónico y por el índice normalizado; se documenta la duplicidad
  conceptual con `Google Cloud` en el catálogo).
- **258** alias explícitos configurados; **351** alias insensibles a mayúsculas
  exportables (93 nombres canónicos normalizados —los 95 menos `Go`/`R`— + 258
  explícitos); **2** formas sensibles a mayúsculas (`Go`, `R`). `coverage()`
  devuelve estos conteos y la lista de skills sin alias explícito (`["GCP"]`).
- `skill_vocab()` devuelve 95 entradas `{id: 0..94, name, category}` en orden
  de catálogo; `skill_aliases()` devuelve un mapa de las 95 canónicas a listas
  ordenadas de alias normalizados sin `go`/`r`; `case_sensitive_aliases()`
  devuelve `{"Go": ["Go"], "R": ["R"]}`. Se probó que estas exportaciones
  insertadas en el artefacto fixture válido de T-02 pasan
  `contract.validate_artifact` (allowlist, límites de 80/120, escaneo de
  PII/secretos, presupuesto de tamaño y hash) y que todos los alias cumplen
  ≤80, una línea y forma normalizada.

## 10. Tests y comandos ejecutados

Tests en `databricks_notebooks/tests/test_cv_recommender_extraction.py`
(27 tests, sin `skip`/`xfail`/`assert True`, stdlib + pytest, sin Spark/red):
catálogo exacto y conteos 95/9, versión `"v1"`, reglas y forma de artefacto de
alias, cobertura, conflictos (`find_alias_conflicts`, carga con error y JSON
duplicado/no normalizado), normalización y offsets, tabla de lookup ES/EN y
case-sensitive, extracción ES/EN/OOD/sin señal, `unknown_rate`, idioma y
override, variantes de alias (acentos, siglas, plurales, case/espacios,
frases), falsos positivos, reglas `Go`/`R`, spans exactos, snippets ≤120 de una
línea y redacción de PII, dedup/orden, `to_cv_query()` contra
`schema.validate_cv_query`, determinismo byte a byte y ausencia de disco/red/
imports de red/LLM en extracción.

| Comando | Resultado literal |
|---|---|
| `python -m pytest databricks_notebooks/tests/test_cv_recommender_extraction.py -q -k "extraction or taxonomy or evidence or determinism"` | **27 passed** |
| `python -m pytest databricks_notebooks/tests/test_cv_recommender_extraction.py -q` | **27 passed** |
| `python -m pytest databricks_notebooks/tests/test_cv_recommender_contract.py -q` | **40 passed** |
| `git diff --check` | rc=0, sin salida |
| `git status --short` | solo los ficheros nuevos de T-03 y esta evidencia (sin `M`/`A` versionados; sin `git add`/commit) |

**Coste:** **0 €**; 0 ventanas SQL; 0 runs/jobs/deploy; warehouse no usado.

## 11. Traspasos a tareas posteriores

- **T-04 (features/artefacto):** usar `taxonomy.load_taxonomy()` /
  `get_default_taxonomy()`, `skill_vocab()` (ids 0..94 deterministas) y
  `skill_aliases()`; las formas `case_sensitive_aliases()` (`Go`/`R`) quedan
  expuestas aparte. El `model` allowlist de T-02 no tiene clave dedicada para
  sensibilidad a mayúsculas: T-04 (o T-11) debe decidir cómo preservar esa
  regla en el artefacto/consumidor sin cambiar el contrato en T-03. Alinear
  `taxonomy_version` del artefacto/meta con `"v1"` (el fixture de T-02 usa un
  placeholder `taxonomy_v1` que no se tocó aquí). Tamaño de config/alias muy
  inferior al presupuesto de 2 MiB.
- **T-05 (banco sintético/evaluación):** reutilizar `extract_cv`,
  `to_cv_query()` y `unknown_rate` (con `candidate_count`/`unknown_count`).
  Los CV sintéticos de `fixtures/cvs/` son fixtures de extracción, no el banco
  etiquetado de `fixtures/synthetic_cvs/`. Para medir `unknown_rate` en el
  banco, evitar nombres propios/empresas a media frase (TitleCase) y OOD en
  minúscula; los tokens OOD en mayúsculas (p. ej. `COBOL`) o TitleCase a media
  frase sí cuentan. Evitar además en el banco las formas de prosa natural de
  §12 (`Go` capitalizado al inicio de frase, `R+D`/`R + D`/`R and D`,
  `Java Script`): son límites conocidos que el banco no debe tomar como
  extracciones esperadas. Umbrales siguen sin fijarse (T-05).
- **T-07 (publicación/MLflow):** registrar `taxonomy_version="v1"` en
  artefacto/meta/params y la procedencia del catálogo; no cambia el hash de
  contenido ni el contrato de T-02.
- **T-10 (CLI `cv-match`):** llamar a `redact_pii` antes de cualquier salida o
  llamada opcional; usar `extract_cv` con taxonomía explícita o cacheada (tras
  la primera carga no hay disco/red); no loguear/imprimir el CV; el informe
  solo debe mostrar evidencia redactada ≤120; `to_cv_query()` ya valida contra
  el esquema cerrado; `years_experience` y `preferences` quedan `null` en T-03.
  Tener en cuenta los límites de prosa natural de §12 (`Go` al inicio de
  frase, `R+D`/`R + D`/`R and D`, `Java Script`) para no prometer su extracción
  y abordarlos solo si la persona lo pide.
- **T-11 (página pública/paridad JS):** replicar normalización (NFKD sin
  diacríticos, minúsculas, colapso de espacios, símbolos conservados), límites
  de palabra, greedy longest-first, regla exacta `Go`/`R` y guarda `R` junto a
  `&`, redacción de PII/marcadores, snippet por tokens ≤120, dedup/orden y
  detección de idioma; contrastar con fixtures dorados generados por Python.
  El artefacto exportado `skill_vocab`/`skill_aliases` no incluye `go`/`r`
  minúsculas; la regla de mayúsculas debe viajar o codificarse de forma
  explícita en T-04/T-11. Replicar o abordar de forma explícita (sin
  divergencia silenciosa con Python) los límites de prosa natural de §12:
  `Go` capitalizado al inicio de frase, `R+D`/`R + D`/`R and D` y
  `Java Script`.
- **T-12 (LLM opcional):** solo consulta/evidencia ya redactada; nunca el CV
  crudo ni tokens desconocidos sin redactar (no se exponen tokens crudos en
  `ExtractionResult`).
- **T-13 (docs/CI):** documentar taxonomía/alias y su procedencia; tests sin
  red/Spark ya listos para la suite.

## 12. Límites conocidos y decisiones abiertas

- **Catálogo parcial:** 95 skills del snapshot offline; skills OOD como
  `COBOL`, `Kafka` o `Haskell` no existen en el catálogo (se miden como
  desconocidas, no se inventan). No se consultó `dim_skill_list` en vivo.
- **GCP vs Google Cloud:** el catálogo las lista por separado; `gcp` resuelve
  `GCP` y `google cloud platform` resuelve `Google Cloud`; no se cruzan alias
  para evitar conflicto. `GCP` queda sin alias explícito (solo canónico).
- **Homógrafos naturales:** nombres canónicos como `Excel`, `Spring`, `Swift`
  o `Rust` pueden aparecer como palabras comunes en inglés/ES si cumplen
  límites de palabra; no se añadió regla de mayúsculas para ellos (solo
  `Go`/`R`). `js`/`ts` son siglas técnicas de dos letras admitidas como alias
  (pueden coincidir con extensiones de fichero, que son la misma tecnología);
  `REST` aislado y `bases de datos`/`proyectos` genéricos no se añadieron para
  evitar falsos positivos masivos.
- **Regla exact-case/alias en prosa natural (límites conocidos):**
  - `Go` capitalizado al inicio de una frase inglesa (p. ej. «Go to market…»,
    «Go to the team…») coincide con la grafía exacta `Go` y **sí extrae**
    `Go` como falso positivo; en cambio `go` en minúscula no extrae nada
    porque no es un match sensible a mayúsculas. La regla exact-case no
    distingue inicio de frase de mención técnica.
  - `R` solo está protegida junto a `&` adyacente (`R&D`, `R & D`); `R+D`,
    `R + D` y `R and D` extraen `R` (falso positivo de prosa/I+D).
  - `Java Script` escrito separado no coincide con `JavaScript` y puede
    extraer `Java`.
  - Estos límites se traspasan a **T-05** (banco sintético), **T-10** (CLI) y
    **T-11** (paridad JS) para que el banco y la página no dependan de esas
    formas o se aborden si la persona lo pide.
- **`unknown_rate` heurístico:** cuenta tokens únicos normalizados, no
  ocurrencias; no hace stemming; ignora OOD en minúscula y TitleCase al inicio
  de frase/línea/viñeta; puede contar acrónimos o nombres propios técnicos no
  incluidos en la taxonomía; excluye stopwords/números/PII; los tokens
  cubiertos por skills conocidas cuentan en el denominador. No sustituye una
  evaluación semántica del banco (T-05).
- **Idioma:** heurística de stopwords + `ñ`/`¿`/`¡`; textos muy cortos o sin
  señal pueden devolver `None`; empates devuelven `None` por diseño.
- **PII:** patrones razonables para correo, URL/perfiles, teléfonos ES/
  internacionales, DNI/NIE/SSN/pasaporte; no es un DLP completo (PII ofuscada o
  formatos atípicos podrían escapar). La redacción se aplica a snippets y
  salidas; el texto original se usa en memoria para spans exactos y nunca se
  persiste ni se imprime.
- **Evidencia de una línea:** el snippet es una ventana por tokens alrededor del
  match (no una oración semántica); puede incluir tokens vecinos ya redactados.
- **Sin extracción de años/preferencias:** `years_experience` y `preferences`
  van a `null` en `to_cv_query()`; no se inventan. No se implementan
  retrieval/ranking/features/evaluación/CLI (fuera de alcance de T-03).
- **Sin cambios de contrato:** `contract.py`/`schema.py`/`contract_v1.json` y
  la allowlist del artefacto quedan como en T-02; la representación de
  `case_sensitive` en el artefacto público queda como traspaso explícito a
  T-04/T-11.
