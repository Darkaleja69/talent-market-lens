# Explicación LLM opcional y gobernada — T-12 (spec 017)

- **Fecha:** 2026-12-31
- **Rama / worktree:** `spec/017-cv-recommender` · `talent-market-lens-017`
- **Alcance:** capa opcional de explicación con LLM gobernado, solo CLI
  (`--explain-llm`, desactivada por defecto): contrato/prompt/schema versionados
  propios, redacción previa de PII, citas verificables a ofertas recuperadas,
  abstención, rechazo de salidas no soportadas, cap por llamada ≤ 0,05 € y cap
  mensual ≤ 1 €/mes compartido con la 013, registro JSON y ledger local de
  coste. Tests offline `test_cv_recommender_llm.py`. Incluye las correcciones
  de `verifier-T-12.md` (MENOR-1, MENOR-2 e INFO-1..INFO-4; ver §8). Sin
  cambios en `specs/` salvo esta evidencia, ni en `docs/recommender/`,
  workflow, job/bundle, `AGENTS.md` o tareas T-13+.
- **Coste:** **0 €**. Sin red, sin Spark, sin SQL warehouse, sin CLI de
  Databricks, sin llamada real a ningún modelo, sin runs/deploy ni prod. La
  ejecución local con transporte falso se hizo en memoria y con ledger en
  temporal.
- **Saneado:** sin PII real, tokens, claves, SAS, correos, rutas absolutas ni
  identificadores reales. Se usan fixtures sintéticos (`synth-offer-*`),
  marcadores inventados solo dentro de tests y nombres de variables de entorno
  (nunca valores). El transporte HTTP real lee endpoint y clave de entorno y no
  los imprime en errores, `repr` ni evidencia.
- **Restricciones respetadas:** no hubo `git add`, commit, push, merge ni tag;
  no se modificaron `spec.md`, `plan.md`, `tasks.md`, `convergence.md`,
  `evidence.md` ni `docs/**`; no se añadieron dependencias nuevas.

## 1. Fuentes y alcance

- `docs/constitution.md`: stack simple, lógica en módulos comprobables, CLI solo
  coordina, tests por cambio funcional, comentarios/identificadores en inglés y
  mensajes de usuario en español.
- `spec.md` RF-14 (capa LLM opcional aprobada; prompt/schema versionados; citas
  solo a ofertas recuperadas y campos concretos; abstención; coste estimado;
  cap ≤ 0,05 €/llamada y ≤ 1 €/mes compartido con 013; off por defecto; solo
  CLI; tests sin red), RF-1 (privacidad del CV), RF-12 (CLI determinista) y
  RF-15 (suite offline).
- `plan.md` §2.6 (flag `--explain-llm`, módulo separado, patrón de la 013,
  transporte inyectable, cap y contabilidad compartida), §5 (riesgo de fuga y
  de coste), §6 (coste 0 € por defecto; 013+017 ≤ 1 €/mes), §7 decisión 2.
- `tasks.md` T-12 y traspasos de T-10/T-01: partir de la `CvQuery` ya redactada,
  no reenviar el CV bruto, no reutilizar literalmente el prompt de la 013, no
  usar SQL warehouse en la CLI.
- Evidencias previas: `evidence/t10-cli.md` §3/§7/§8 (flujo CLI, privacidad,
  determinismo, traspaso T-12), `evidence/t01-gobierno.md` §1 decisión 2 y §3
  (modelo de amenaza, allowlist/denylist, contabilidad compartida
  `month_to_date_eur`), `evidence/t09-retrieval.md` (informe `report_v1` sin
  texto libre del CV).
- Patrón de la 013 (`databricks_notebooks/ai_extraction/`): contrato/prompt/
  schema versionados con hashes y `version_id` determinista, abstención,
  validación estricta, transporte inyectable y cap por llamada/mes reutilizando
  `ai_extraction.cost` (`MODEL_PRICES`, `DEFAULT_USD_PER_EUR=1.08`,
  `DEFAULT_CAP_MONTH_EUR=1.00`, `estimate_tokens`, `unit_cost_eur`,
  `month_to_date_eur`). No se reutiliza el prompt de extracción.

## 2. Ficheros y decisiones de diseño

| Ruta | Cambio |
|---|---|
| `databricks_notebooks/cv_recommender/llm_explain.py` | Módulo nuevo (stdlib + `cv_recommender.contract`/`schema`/`features`/`extract` + `ai_extraction.cost`): contrato, prompt, validación de salida, citas, abstención/rechazo, coste/cap, ledger y transporte inyectable. |
| `databricks_notebooks/cv_recommender/config/llm_contract_v1.json` | Contrato versionado: `contract_version=llm_explain_v1`, `prompt_version=llm_prompt_v1`, `schema_version=v1`, `model=llama-3.3-70b`, límites, caps, nombres de variables de entorno y hashes de prompt/schema. |
| `databricks_notebooks/cv_recommender/config/llm_prompt_v1.md` | Prompt propio (secciones `system`/`user`, delimitadores `<output_schema>`, `<cv_query>`, `<offers>` y marcadores de versión). |
| `databricks_notebooks/cv_recommender/config/llm_schema_v1.json` | JSON Schema reducido de la salida (`status`, `reason`, `claims[{job_id, field, quote}]`, cerrado). |
| `databricks_notebooks/cv_recommender/cli.py` | Flag `--explain-llm` en `match` (off por defecto; ayuda y docstring actualizados), import perezoso del módulo solo con el flag, transporte/ledger resueltos al activarlo, anexo de `explanation` + `explanation_version` al JSON o bloque legible al texto, aviso en stderr si falla la escritura del ledger tras la llamada; `validate` valida también los tres ficheros LLM si están presentes. Sin el flag no cambia ninguna salida. |
| `databricks_notebooks/tests/test_cv_recommender_llm.py` | 18 tests offline (todos los nombres con palabra clave del filtro oficial). |
| `specs/017-CV-Recommender/evidence/t12-llm.md` | Esta evidencia. |

### 2.1 Contrato, prompt, schema y `version_id`

- `contract_version=llm_explain_v1`, `prompt_version=llm_prompt_v1`,
  `schema_version=v1`, `model=llama-3.3-70b` (con precio en
  `ai_extraction.cost.MODEL_PRICES`), `max_tokens=400`, `timeout_s=20`,
  `max_claims=3`, `cap_call_eur=0.05`, `cap_month_eur=1.0`,
  `usd_per_eur=1.08`, `ledger_source=cv_recommender`.
- Hashes SHA-256 del texto normalizado (EOL `\n`, UTF-8) declarados en
  `llm_contract_v1.json` y verificados en cada carga/validación:
  - `prompt_hash`: `9652058455d59b8bdc293cab1417f58e6b7680e2438d111a8a2952cc0fbaf826`
  - `schema_hash`: `aa82c120c93bd7b75057d30a23e3c842c78ea0bb38a0ac7e4f7a65a84790e4ae`
- `version_id` determinista (mismo algoritmo que la 013:
  `sha256(prompt_version|schema_version|model|prompt_hash|schema_hash)[:16]`):
  **`9a8400873f9838d0`**. No depende de la hora ni de la entrada.
- Validación de contrato (`validate_llm_contract` / `load_llm_contract`):
  claves cerradas, versiones, modelo con precio, tipos/rangos de límites,
  `cap_call_eur ∈ (0, 0.05]`, `cap_month_eur ∈ (0, 1.0]`, nombres de entorno
  con formato de variable, hashes recalculados, secciones/marcadores/delimitadores
  del prompt, `schema_version` y forma completa del `output_schema`: objeto
  cerrado, campos obligatorios, `status` string con enum `ok`/`abstained`,
  `reason` string|null con `minLength`/`maxLength`/patrón que rechaza saltos de
  línea, `claims` array con `minItems`/`maxItems` = `max_claims`, `job_id`
  string con `minLength`/`maxLength`/patrón que rechaza espacios y saltos de
  línea, `field` string con enum de campos citables y `quote` string con
  `minLength`/`maxLength`/patrón que rechaza saltos de línea. Además, la
  validación de salida está blindada en tiempo de ejecución: un schema o una
  salida malformados devuelven `invalid_output` controlado; además, los
  `required`/`enum` con elementos no textuales (p. ej. listas) se rechazan con
  hallazgo de contrato y las lecturas no UTF-8 de contrato/prompt/schema se
  convierten en `LlmContractError` (ver §9). JSON ilegible/inválido →
  `LlmContractError`; hallazgos semánticos → `validate` rc=1. `validate` del
  paquete real sigue imprimiendo el mismo resumen y rc=0.

### 2.2 Flag, transporte y variables de entorno

- `--explain-llm` en `cli.py match` (off por defecto). Sin el flag no se importa
  `llm_explain` (test con `__import__` bloqueado y test AST), no se lee/crea
  ledger y la salida es idéntica byte a byte a T-10 (ver §5).
- Con el flag, la CLI resuelve transporte y ruta de ledger antes de procesar el
  CV. Sin configuración de transporte devuelve mensaje claro en español y
  **rc=2** sin tocar la red ni escribir ledger:
  - `CV_RECOMMENDER_LLM_ENDPOINT` (URL HTTP del endpoint compatible)
  - `CV_RECOMMENDER_LLM_API_KEY` (clave `Bearer`; solo en entorno)
  - `CV_RECOMMENDER_LLM_LEDGER` (opcional; ruta del ledger JSON)
- Transporte inyectable: callable
  `transport(messages, *, schema, max_tokens, timeout_s)` que devuelve texto JSON
  o `{content, usage}` (o payload OpenAI-compatible con `choices`). El
  transporte HTTP real (`_HttpTransport`) importa `urllib` de forma perezosa
  dentro de la llamada, no aparece en imports de nivel superior, no se usa en
  tests y sus errores no reproducen endpoint, clave ni contenido.
- Ruta de ledger por defecto: `~/.talent-market-lens/llm_ledger.json` (perfil
  de la persona, fuera del repo); configurable por parámetro
  (`ledger_path`) o variable de entorno `CV_RECOMMENDER_LLM_LEDGER`. En tests
  siempre se usa `tmp_path`.

### 2.3 Redacción y construcción del prompt

- El prompt se construye solo desde (a) la `CvQuery` ya redactada: `language`,
  nombres canónicos de `skills` (sin `snippet_redacted` ni offsets ni texto del
  CV), `years_experience`, `preferences` y `taxonomy_version`; y (b) campos
  concretos de las ofertas recuperadas (`report.recommendations` del top-k):
  `job_id`, `rank`, `matched_skills`, `missing_skills`, `salary_range` (`ok` o
  `abstained` con motivo/`n`/cobertura), `score` y, del `offer_index` del
  artefacto validado, `role_category`, `seniority`, `country`, `work_mode`,
  `employment_type`. Nunca se envían el CV bruto, `description_clean`, texto
  libre de oferta, URLs, `apply_url`, PII ni secretos.
- Cada valor textual se limpia (espacios colapsados, una línea, recorte a 120
  caracteres), pasa por `extract.redact_pii` y el conjunto se escanea con
  `features.scan_forbidden_content` antes de serializar el prompt. Si el
  escaneo detecta claves/valores prohibidos se abstiene sin llamar
  (`prompt_not_safe`). Los bloques se serializan como JSON canónico y se
  escapan los delimitadores `<...>` para evitar cierre de bloque (prompt
  injection).

### 2.4 Salida grounded, citas, abstención y rechazo

- Schema de salida del modelo: `{status: "ok"|"abstained", reason: str|null,
  claims: [{job_id, field, quote}]}` (máximo 3 citas, claves cerradas).
- Campos citables (`ALLOWED_CLAIM_FIELDS`): `matched_skills`,
  `missing_skills`, `salary_range`, `score`, `role_category`, `seniority`,
  `country`, `work_mode`, `employment_type`. El prompt muestra a las ofertas
  recuperadas con `quotable_fields` (texto canónico exacto por campo).
- Validación de cada cita: `job_id` debe ser una oferta recuperada del top-k;
  `field` debe existir con valor en esa oferta; `quote` (1–120 caracteres, una
  línea) debe ser subcadena exacta **o normalizada** (sin acentos, minúsculas,
  espacios colapsados) del valor canónico de ese campo. Cualquier fallo produce
  `status="rejected"` con motivo (`offer_not_retrieved`, `field_not_allowed`,
  `citation_not_grounded`, `invalid_output`) y `citations=[]`; el texto
  ofensivo no se muestra ni se registra.
- Escaneo de la salida del modelo antes de aceptarla: `features.scan_forbidden_content`
  (claves/valores prohibidos, longitudes, PII/secretos/rutas/URLs) y
  `extract.redact_pii` (si cambiara cualquier texto → `forbidden_content`).
  JSON inválido, claves extra, tipos/enums erróneos, `reason` no nulo en `ok`,
  `claims` vacío en `ok` o con `claims` en `abstained` → `rejected`
  (`invalid_output`/`forbidden_content`).
- Abstención explícita sin llamada (`called=false`, coste 0, sin ledger):
  `retrieval_abstained` (informe abstenido), `no_recommendations`,
  `no_cv_skills`, `insufficient_evidence` (sin campos citables),
  `prompt_not_safe`. Denegación por cap antes del transporte:
  `cap_call_exceeded`, `cap_month_exhausted` (`called=false`, coste 0, sin
  escritura en ledger). Con llamada: respuesta vacía → `abstained`
  (`empty_response`), error de transporte → `abstained` (`transport_error`,
  sin eco del error), abstención válida del modelo → `abstained` con motivo
  `model_abstained: <motivo del modelo>` (motivo ya validado/saneado, una línea
  y recortado a ≤120 caracteres; si no hay texto queda `model_abstained`).
- Registro de cada llamada real (JSON canónico): `explanation_version`,
  `status` (`ok`/`abstained`/`rejected`), `reason`, `called`, `citations`,
  `model`, `prompt_version`, `schema_version`, `version_id`, `prompt_hash`,
  `schema_hash`, `input_tokens`, `output_tokens`, `cost_estimate_eur`,
  `ledger_status` (`not_called`/`recorded`/`write_failed`) y `generated_at`
  (hora UTC inyectable con `now_fn`). Sin PII, secretos ni rutas. En CLI
  `--json` se añaden `explanation` y la clave superior versionada
  `explanation_version` al informe (`report_v1` intacto); en texto se añade el
  bloque `Explicación LLM (opcional): ...` en español. Si la llamada se
  completó y falla la escritura del ledger, la explicación se devuelve igual
  (rc=0), el coste queda en el registro (`cost_estimate_eur`, tokens) con
  `ledger_status="write_failed"` y la CLI emite un aviso en español por stderr
  con el coste estimado; no se pierde ni oculta el resultado pagado.

### 2.5 Cap, coste y contabilidad compartida con la 013

- Reutiliza `ai_extraction.cost` (mismas constantes y funciones): precios por
  modelo, `DEFAULT_USD_PER_EUR=1.08`, `estimate_tokens` (≈4 caracteres/token),
  `unit_cost_eur` y `month_to_date_eur` (suma por mes UTC).
- Antes de llamar: `input_tokens` estimado sobre el prompt renderizado y
  `output_tokens = max_tokens` (400) → `estimated_cost`. Si
  `estimated_cost > cap_call_eur` (0,05 €) → `cap_call_exceeded`; si
  `month_to_date_eur(entries, now) + estimated_cost > cap_month_eur` (1,00 €) →
  `cap_month_exhausted`. En ambos casos no se invoca el transporte ni se
  escribe ledger. Coste estimado típico con 5 ofertas: ~0,00058 €/llamada.
- Coste real de una llamada: si el transporte devuelve `usage`
  (`input_tokens`/`output_tokens` o `prompt_tokens`/`completion_tokens`), se
  usan los tokens medidos; si no, se estiman por longitud de prompt/respuesta.
  Error de transporte: se registra el coste estimado de prompt (sin output).
- **Ledger local JSON** (escritura canónica, claves ordenadas, UTF-8):
  `{ledger_version: 1, entries: [{source, started_at, cost_estimate_eur,
  contract_version, prompt_version, schema_version, model, version_id,
  status, reason?, citations_count, input_tokens, output_tokens}]}`. Ruta
  configurable (ver §2.2); por defecto fuera del repo. Un ledger ausente es
  vacío; corrupto o con formato inválido falla cerrado antes de llamar
  (`LlmLedgerError`, CLI rc=2, sin llamada). Si la escritura falla después de
  una llamada pagada, no se lanza error hacia la CLI: el resultado incluye
  `ledger_status="write_failed"` y el coste, y la CLI avisa por stderr con
  rc=0 (el coste no queda persistido en el ledger hasta que el destino sea
  escribible; queda constancia en la salida/registro de la llamada).
- **Contabilidad compartida con la 013:** la CLI no usa Spark ni SQL warehouse;
  el ledger local admite entradas con `source: "ai_extraction"` además de
  `"cv_recommender"` y `month_to_date_eur` suma todas las fuentes del mismo mes
  UTC con la función compartida `ai_extraction.cost.month_to_date_eur`. Las
  filas de `ops.ai_extraction_runs` de la 013 tienen la misma semántica de
  coste/fecha (`started_at`, `cost_estimate_eur`), por lo que pueden trasladarse
  al ledger (o compartir el mismo fichero) sin cambiar la regla: 013 + 017 no
  superan 1 €/mes. Esta integración con la tabla real no se ejecuta desde la
  CLI (sin warehouse); queda como traspaso operativo/documental a T-13/T-14
  (`[NO VERIFICADO]` la factura real). Residual operativo `MENOR` de
  `verifier-T-12.md`: definir en T-13 responsable y procedimiento para volcar
  las filas de `ops.ai_extraction_runs` (`started_at`, `cost_estimate_eur`,
  `source: ai_extraction`) al ledger local o justificar una desviación
  aprobada; sin este paso el límite combinado 013+017 depende de sincronización
  manual.

## 3. Flujo CLI y ejemplo con transporte falso (sin red)

```text
python databricks_notebooks/cv_recommender/cli.py match \
  --cv <cv.txt|cv.pdf> --artifact <recommender.json> \
  [--apply-urls <json>] [--top-k N] [--json] [--explain-llm]
```

- Sin `--explain-llm`: flujo y salida de T-10 sin cambios.
- Con `--explain-llm`: `--json` añade la clave `explanation` y la clave
  superior versionada `explanation_version=llm_explain_v1`; sin `--json` añade
  el bloque legible `Explicación LLM (opcional): estado=...; version_id=...;
  modelo=...; coste_estimado_eur=...; llamada=...` y, si es válida, una línea
  por cita `job_id · campo: "cita"`. Abstención/rechazo muestran su motivo sin
  eco de contenido no confiable. Si falla la escritura del ledger tras una
  llamada, se muestra igualmente la explicación (rc=0) con un aviso en stderr
  que incluye el coste estimado.
- Códigos: `0` éxito (incluida abstención, rechazo registrado de la salida del
  modelo y fallo de escritura del ledger tras llamada; el informe de
  recomendaciones y el coste quedan visibles); `2` uso/IO, configuración de
  transporte ausente, contrato LLM inválido o ledger corrupto antes de llamar.
- Ejemplo local ejecutado con transporte falso inyectado y ledger temporal
  (fixture sintético `cv-ae-en.txt`, `artifact_fixture.json`,
  `apply_urls_fixture.json`); cola literal del bloque añadido:

```text
Explicación LLM (opcional): estado=válida; version_id=9a8400873f9838d0; modelo=llama-3.3-70b; prompt_version=llm_prompt_v1; schema_version=v1; coste_estimado_eur=0.00057639; llamada=sí
  - synth-offer-12 · matched_skills: "Python"
rc 0
ledger {"entries":[{"citations_count":1,"contract_version":"llm_explain_v1","cost_estimate_eur":0.00057639,"input_tokens":1155,"model":"llama-3.3-70b","output_tokens":30,"prompt_version":"llm_prompt_v1","schema_version":"v1","source":"cv_recommender","started_at":"2026-12-31T09:23:48Z","status":"ok","version_id":"9a8400873f9838d0"}],"ledger_version":1}
```

## 4. Tests nuevos (`test_cv_recommender_llm.py`)

Todos los nombres contienen palabra clave oficial (`llm`, `redaction`,
`citation`, `groundedness`, `cap`, `opt_in`); el filtro oficial selecciona
18/18. Cobertura:

- **opt_in / CLI:** flag apagado por defecto, salida JSON idéntica al informe
  canónico del core (sin `explanation` ni `explanation_version`) y texto sin
  bloque LLM, import de `llm_explain` bloqueado sin flag; flag sin
  transporte/config → rc=2, mensaje en español, sin red, sin ledger;
  resolución de transporte sin eco de endpoint/clave; CLI end-to-end con
  transporte falso (ok con `explanation_version` superior, rechazo, abstención
  del modelo con motivo conservado, abstención del retrieval sin llamada);
  ledger corrupto → rc=2 sin llamada.
- **redaction:** prompt sin PII del CV (correo, teléfono, URL, DNI, nombre,
  frase marcadora), sin `description_clean`/texto libre/URLs/`snippet_redacted`;
  `extract.redact_pii(prompt) == prompt`; solo `CvQuery` (skills canónicas,
  idioma, años, preferencias, versión) y campos concretos de ofertas; una skill
  con correo se redacta a `[EMAIL]`.
- **citation / groundedness:** citas válidas exactas y normalizadas
  (`google cloud`, `Python, SQL`, `score`, `no_salary_data`), coste/tokens
  medidos y estimados, registro y ledger; rechazo por cita no soportada, oferta
  no recuperada (`synth-offer-01`), campo ausente en la oferta
  (`synth-offer-14.seniority`), `ok` sin citas, `reason` no nulo, `abstained`
  con citas, claves extra, exceso de citas, JSON inválido, clave
  `description_clean`, correo/URL en cita o motivo y 4 citas (límite 3); no eco
  del texto rechazado.
- **abstención:** retrieval abstenido (CV sin señal), sin recomendaciones, sin
  skills de CV, campos vacíos (`insufficient_evidence`), prompt no seguro
  (`SharedAccessSignature` → `prompt_not_safe`), respuesta vacía
  (`empty_response`), error de transporte (`transport_error`, sin eco),
  abstención válida del modelo (`model_abstained: <motivo>`, conservando el
  motivo saneado en registro y ledger).
- **cap:** límites del contrato (≤0,05 €/llamada, ≤1 €/mes), cap por llamada
  con config temporal (0,000001 €) deniega antes del transporte sin ledger,
  configuración inválida (`cap_call_eur=0.2`, `cap_month_eur=2.0`) detectada;
  cap mensual compartido con una entrada previa `ai_extraction` (0,9999 € y
  1,0 €) que agota el mes; entrada de mes anterior ignorada; llamada permitida
  cuando el mes previo está agotado pero el actual está libre; ledger canónico
  con fuentes y `month_to_date_eur` compartido.
- **contrato/versionado:** hashes y `version_id` deterministas, prompt
  determinista byte a byte entre dos llamadas, `validate` CLI rc=0 con config
  válida, rc=1 ante cap/hash/missing file, rc=2 ante JSON roto; ruta por
  defecto del ledger fuera del repo. Validación endurecida del schema de
  salida: `job_id` vacío/sin patrón, `quote` sin patrón, `status` sin tipo y
  `claims` sin `minItems` (con `schema_hash` recalculado) devuelven hallazgos y
  `LlmContractError`; ante un schema malformado que escapara a la validación o
  una salida con `job_id`/`field`/`quote` no textuales, `claims` no lista o
  `status` inválido, `explain_report` rechaza con `invalid_output` controlado
  sin excepción no capturada. `required`/`enum` con listas no hashables (raíz,
  `status` o `field`, ítems de `claims`) devuelven hallazgo y `LlmContractError`
  sin `TypeError`, y `cli.py validate` sale rc=1 limpio sin traceback.
  Ficheros de contrato/prompt/schema o ledger con bytes no UTF-8 se convierten
  en `LlmContractError`/`LlmLedgerError` (CLI rc=2 controlado, sin traceback).
- **ledger no escribible:** si la llamada se completa y la escritura del ledger
  falla (padre no escribible), se devuelve `status="ok"` con citas, coste y
  `ledger_status="write_failed"`; el texto indica `registro_ledger=fallido` y
  la CLI devuelve rc=0, muestra el JSON/explicación y avisa por stderr con el
  coste estimado, sin rutas ni PII.
- **privacidad/no red:** registro, texto y ledger sin PII, secretos ni rutas;
  `scan_forbidden_content(record)==[]`; `redact_pii` idempotente sobre JSON y
  ledger; AST de `llm_explain.py` sin imports de red en nivel superior y
  `urllib` solo perezoso; subproceso de import no carga `socket` ni
  `urllib.request`; `cli.py` no importa `llm_explain` en nivel superior.

## 5. Comprobaciones ejecutadas (literales)

| Comprobación | Resultado literal |
|---|---|
| `python -m pytest databricks_notebooks/tests/test_cv_recommender_llm.py -q -k "llm or redaction or citation or groundedness or cap or opt_in"` | `18 passed in 9.19s` (rc=0; 18/18 seleccionados) |
| `python -m pytest databricks_notebooks/tests/test_cv_recommender_llm.py -q` | `18 passed in 8.58s` |
| `python -m pytest databricks_notebooks/tests/test_cv_recommender_cli.py -q` | `26 passed in 8.08s` |
| Regresión de los 11 ficheros `databricks_notebooks/tests/test_cv_recommender_*.py` (uno por comando) | `cli 26` (7.68s), `contract 41` (1.91s), `eval 28` (6.10s), `extraction 27` (1.45s), `features 25` (2.07s), `llm 18` (6.35s), `mlflow 17` (11.89s), `monitor 38` (1.06s), `publish 47` (15.98s), `retrieval 36` (2.97s), `site 18` (8.33s) → **321 passed** (303 previos + 18 nuevos) |
| `python databricks_notebooks/cv_recommender/cli.py validate --config-dir databricks_notebooks/cv_recommender` | `Contrato válido: schema_version=1, artifact_max_bytes=2097152, meta_max_bytes=65536, ops=ops.recommender_runs; 1 fixture(s) o artefacto(s) validado(s).` rc=0 |
| `match` sin flag (texto, fixture sintético + `apply_urls_fixture.json`) | rc=0; stdout **3275 bytes**; SHA-256 `42c71aa0f83a9d05c48e34844154c3b72d870a7a7cbb2ce210e20c2c68ccf895` (idéntico a T-10); stderr 0 |
| `match --json` sin flag (mismo fixture) | rc=0; stdout **4800 bytes**; SHA-256 `e7300a3169982983a6a49e5a8ad6d3d8984a192f71f351f1730e5dc904c90971` (idéntico a T-10); stderr 0 |
| Sonda del caso MENOR-1 (schema temporal con `job_id: {}` y `schema_hash` recalculado) | `validate_llm_contract` devuelve hallazgos `job_id.type`/`job_id.minLength`/`job_id.maxLength`/`job_id.pattern` (antes `[]`); `load_llm_contract` lanza `LlmContractError` |
| Sonda de no hashables (`required`/`enum` con listas y `schema_hash` recalculado) | hallazgo de contrato + `LlmContractError`; `cli.py validate` rc=1 con `Contrato inválido` y sin traceback (`test_llm_contract_rejects_non_hashable_required_and_enum_without_traceback`) |
| Sonda no UTF-8 (ledger y contrato/prompt/schema) | `LlmLedgerError`/`LlmContractError`; `match --explain-llm` y `validate` rc=2 con mensaje en español y sin traceback ni rutas (`test_llm_non_utf8_ledger_and_contract_files_fail_controlled`) |
| `git diff --check` | rc=0 (solo aviso informativo de CRLF de Git en Windows) |
| `git status --short` | esperados: `M cli.py`, nuevos `config/llm_contract_v1.json`, `config/llm_prompt_v1.md`, `config/llm_schema_v1.json`, `llm_explain.py`, `tests/test_cv_recommender_llm.py` y esta evidencia; `verifier-T-12.md` es el informe del verificador (no tocado) |

## 6. `[NO VERIFICADO]` y límites

- **Llamada real a un LLM:** **no realizada** (sin aprobación explícita ni
  credenciales; coste 0 €). Todo el flujo se verificó con dobles locales y
  fixtures; la factura real y la latencia real son `[NO VERIFICADO]`.
- **Endpoint HTTP real (`_HttpTransport`):** implementado con `urllib` perezoso
  y variables de entorno; no se ha invocado contra ningún servicio; formato
  exacto de `response_format`/`usage` del proveedor `[NO VERIFICADO]`.
- **Integración automática con `ops.ai_extraction_runs` (residual `MENOR` de
  `verifier-T-12.md`):** la CLI no usa Spark ni SQL warehouse; el ledger local
  acepta filas con la misma semántica (`started_at`, `cost_estimate_eur`,
  `source: ai_extraction`) y `month_to_date_eur` compartido, pero la
  exportación/importación real de la tabla 013 al ledger no se ejecutó
  (`[NO VERIFICADO]`). La contabilidad combinada 013+017 ≤ 1 €/mes depende de
  mantener esas entradas al día; traspasado a T-13/T-14 (responsable y
  procedimiento o desviación aprobada). No se implementa Spark/red en T-12.
- **Ledger no escribible tras llamada:** la explicación y su coste se conservan
  en la salida/registro, pero el coste no queda persistido para futuras
  llamadas mientras el ledger siga sin poder escribirse (la siguiente llamada
  podría no contarlo en el cap mensual hasta restaurar la escritura); se avisa
  por stderr con el coste estimado.
- **Estimación de tokens:** ≈4 caracteres/token; solo se usan tokens medidos si
  el transporte devuelve `usage` (`[NO VERIFICADO]` con endpoint real).
- **Prompt injection y calidad lingüística:** mitigada con salida JSON cerrada,
  citas verificadas contra campos concretos, límites y abstención; no se ha
  evaluado con un modelo real ni con intentos adversariales reales
  (`[NO VERIFICADO]`). Los mensajes de abstención/rechazo usan códigos en
  inglés (datos) con etiquetas en español en la UI; no se conserva texto libre
  del modelo.
- **Calidad de las explicaciones:** al ser solo citas literales verificadas, la
  explicación es trazable pero no es prosa libre; cualquier enriquecimiento
  futuro requeriría nueva validación de groundedness.

## 7. Traspasos

- **T-13 (docs/CI):** documentar en README/docs del recomendador y runbook:
  flag `--explain-llm` (off por defecto, solo CLI), variables
  `CV_RECOMMENDER_LLM_ENDPOINT`/`CV_RECOMMENDER_LLM_API_KEY`/
  `CV_RECOMMENDER_LLM_LEDGER`, ledger por defecto en el perfil, contrato/prompt/
  schema `llm_*_v1`, `version_id`, códigos de estado/motivo (incluido
  `model_abstained: <motivo>`), `ledger_status`, formato extendido de
  `--json` con `explanation` + `explanation_version`, aviso/rc=0 si falla la
  escritura del ledger tras llamada, cap ≤0,05 €/llamada y ≤1 €/mes compartido
  con la 013, y que `validate` ya valida los ficheros LLM si existen (la ayuda y
  el docstring de `match` ya se actualizaron en T-12). Añadir
  `test_cv_recommender_llm.py` (18 tests) a CI offline (sin red) y reflejar en
  `docs/costs.md` que por defecto el coste LLM es 0 € y la factura real queda
  `[NO VERIFICADO]`. **Residual `MENOR` asignado a T-13/T-14:** definir
  responsable y procedimiento para volcar/sincronizar `ops.ai_extraction_runs`
  (`started_at`, `cost_estimate_eur`, `source: ai_extraction`) al ledger local
  o documentar una desviación aprobada; sin Spark/red en la CLI.
- **T-14 (prod/aprobación):** si la persona aprueba una prueba real acotada,
  configurar endpoint/clave solo por entorno (nunca repo/logs/evidencia), hacer
  como máximo una llamada con CV sintético y ledger temporal o controlado,
  anotar coste estimado/real en `docs/costs.md` y añadir a la evidencia sin
  secretos ni PII; verificar que `ops.ai_extraction_runs`/ledger compartido no
  supera 1 €/mes.
- **T-15 (convergencia):** RF-14 queda cubierto por
  `pytest databricks_notebooks/tests/test_cv_recommender_llm.py -q -k "llm or redaction or citation or groundedness or cap or opt_in"`
  (18 passed) y esta evidencia; la llamada real opcional sigue `[NO
  VERIFICADO]` por decisión de coste/credenciales (off por defecto, 0 €).

## 8. Correcciones tras `verifier-T-12.md`

- **MENOR-1 (validación de schema/salida):** `_output_schema_errors` ahora
  valida todos los subschemas de `output_schema` (`status.type`/enum,
  `reason` string|null con longitudes y patrón sin saltos de línea, `claims`
  `minItems`/`maxItems`, `job_id` string con longitudes y patrón sin
  espacios/saltos, `field` string con enum de campos citables, `quote` string
  con longitudes y patrón sin saltos). `_validate_instance` tolera nodos de
  schema malformados y la validación de salida en `explain_report` captura
  cualquier fallo (`invalid_output`), además de comprobar tipos (`claims` lista,
  `claim` objeto, `job_id`/`field`/`quote` cadenas, `status` válido) antes de
  usar `job_id` como clave. Probado con el caso del verificador (`job_id: {}` +
  `schema_hash` recalculado → hallazgos y `LlmContractError`) y con salidas
  malformadas con la validación de schema desactivada en el test (rechazo
  controlado `invalid_output`, sin excepción).
- **MENOR-2 (ledger no escribible tras llamada):** `finish` registra
  `ledger_status` (`not_called`/`recorded`/`write_failed`); si falla la
  escritura tras una llamada pagada no se lanza error: se devuelve la
  explicación/estado con coste y `ledger_status="write_failed"`, y la CLI
  devuelve rc=0, imprime la salida normal y añade un aviso en stderr con el
  coste estimado (`ledger_warning_text`). Probado con padre de ledger no
  escribible tanto en `explain_report` como en `cli.main`.
- **INFO-1:** docstring y ayuda de `match` en `cli.py` mencionan
  `--explain-llm` y matizan «determinista y sin red salvo `--explain-llm`
  explícito».
- **INFO-2:** la abstención del modelo conserva el motivo textual saneado:
  `model_abstained: <motivo>` (≤120 caracteres, una línea), en registro, texto
  y ledger.
- **INFO-3:** `--explain-llm --json` añade la clave superior versionada
  `explanation_version=llm_explain_v1` junto a `explanation`.
- **INFO-4:** el marcador sintético de clave en el test se renombró a una forma
  que no parece un token real (`invented-marker-for-repr-check`).
- **Residual `MENOR` de sincronización con `ops.ai_extraction_runs`:** sin
  cambios de código (sin Spark/red en la CLI); documentado como traspaso a
  T-13/T-14 en §2.5, §6 y §7.

## 9. Correcciones tras la ronda de delta de `verifier-T-12.md` (2 `MENOR` nuevos)

- **MENOR no hashables en `output_schema`:** `_output_schema_errors` usa ahora
  `_string_list_set` para `required` de la raíz, `enum` de `status`,
  `required` de los ítems de `claims` y `enum` de `field`: si no son listas de
  cadenas (p. ej. contienen listas como `"required": ["status", ["reason"],
  "claims"]`) devuelven hallazgo de contrato (`required`/`status`/`items`/
  `field`, sin `TypeError`). `validate_llm_contract` devuelve hallazgos,
  `load_llm_contract` y `explain_report(..., config_dir=...)` lanzan
  `LlmContractError` controlado, y `cli.py validate --config-dir <tmp>` sale
  con rc=1 (`Contrato inválido`) sin traceback. Test:
  `test_llm_contract_rejects_non_hashable_required_and_enum_without_traceback`
  (4 mutaciones con `schema_hash` recalculado, directo + CLI + `explain_report`).
- **MENOR de ficheros no UTF-8:** `_read_normalized_text` captura
  `UnicodeDecodeError` y lo convierte en `LlmContractError`
  (`<fichero>: no es UTF-8 válido`, sin ruta ni contenido); `load_ledger`
  captura `UnicodeDecodeError` y lo convierte en `LlmLedgerError`
  (`el registro de coste LLM no es UTF-8 válido`). Así `validate` y
  `match --explain-llm` fallan de forma controlada con rc=2, mensaje en
  español, sin traceback y sin rutas absolutas, sin llamada al transporte
  cuando el ledger es ilegible. Test:
  `test_llm_non_utf8_ledger_and_contract_files_fail_controlled` (ledger no
  UTF-8 directo + CLI `match`; contrato, prompt y schema no UTF-8 directo +
  CLI `validate`).
- **Matiz de §2.1 actualizado:** la frase «nunca una excepción no capturada»
  aplica a salidas malformadas y a los bordes de contrato no hashables/no
  UTF-8 corregidos en §8/§9; el comportamiento queda cubierto por los tests y
  por `validate`/`match` con rc controlado.
- **Comprobaciones de cierre de esta ronda:** filtro oficial
  `18 passed in 9.19s`; fichero completo `18 passed in 8.58s`;
  `test_cv_recommender_cli.py` `26 passed in 8.08s`; regresión de los 11
  ficheros `test_cv_recommender_*.py` → **321 passed** (303 previos + 18
  nuevos); `validate` rc=0; `match` sin flag con hashes idénticos a T-10
  (texto 3275 bytes `42c71aa0...c895`, JSON 4800 bytes `e7300a31...0971`);
  `git diff --check` rc=0 y `git status --short` solo con los ficheros
  esperados más `verifier-T-12.md` (informe del verificador no tocado).
