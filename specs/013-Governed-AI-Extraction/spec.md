# Especificación funcional: extracción gobernada con IA sobre `description_clean`

> **Abierta (2026-12-13).** Rama `spec/013-governed-ai-extraction`, creada desde
> `main` (`e44d6cb`) en el worktree `talent-market-lens-013`. Es la primera spec
> del track de **IA gobernada** y estrena el protocolo de 7 pasos (spec → plan →
> tareas → implementador → verificador en contexto fresco → convergencia → merge
> humano). Presupuesto: **≤ 5 € de desarrollo** y **≤ 1 €/mes** de coste marginal
> de tokens en producción. Cualquier desviación exige aprobación previa y
> actualización de spec, plan y tareas antes de gastar. El etiquetado **silver**
> de T-02 (aprobado ~0,5 €; extrapolación medida ~0,8–0,9 € con OpenCode Go) se
> registra aparte, fuera del techo de producción de Databricks. El techo de
> T-02 se amplía a **3,0 €** por **aprobación explícita de la persona
> (2026-12-14)**: primero a 2,5 € para 150 etiquetas en 4 pasadas (~1,72 €
> estimados, incluidos los reintentos y la recuperación de 72 por el bug de
> merge) + bake-off de 360 llamadas (~0,68 €; 0.592934 € medidos), después a
> 3,0 € para una pasada nueva `prompt_v5`/`llama-3.3-70b` (0.296362 €), el retry
> `dev` a 4000 tokens (0,008153 €) y la pasada única `test` (0,203084 €); gasto
> acumulado de T-02 **≈2,82 €** (remanente ≈0,18 €). No se confunde con el techo
> global de desarrollo (5 €), que sigue sin superarse. **Decisión 2026-12-15
> (T-02b, 0 €):** se activa `prompt_v6` (derivado de `prompt_v5`) con
> `schema_v1`, `llama-3.3-70b` y `MAX_TOKENS=5000`; el modelo abstiene
> `contract.schedule="unknown"` si no hay declaración o señal y la normalización
> infiere `full_time` por defecto; umbrales sin cambios; sin re-etiquetado ni pasada
> nueva ejecutados; medición pendiente; absolutos `[NO VERIFICADO]` hasta T-12.

## Contexto y objetivo

El proyecto ya enriquece las ofertas con reglas deterministas: `skills`,
`experience_level`, `employment_type`, `salary_*`, `work_mode`, `role_category`
y geografía. Ese enriquecimiento vive en `Enrich_Job_Offers_Dataframes.py`, es
columnar, no usa UDFs y se apoya en un vocabulario curado. Funciona, pero solo
extrae lo que el vocabulario y los patrones prevén: no entiende el contexto de
una frase, no separa "imprescindible" de "deseable", no lee años de experiencia
ni certificaciones y no distingue si el puesto **usa** IA o la **construye**.

`description_clean` es la fuente más rica del proyecto y hoy está infrautilizada.
El corpus medido (LinkedIn, 17.052 descripciones, 14.228 únicas) tiene una media
de **4.496 caracteres** (≈ 1.124 tokens), mediana 4.177, p90 7.375, p99 11.018 y
máximo 21.597; el detalle reproducible está en `evidence/t01-corpus.md`. El flujo
semanal aporta **~500–1.000 descripciones nuevas solo en LinkedIn**; sumando las
cuatro fuentes se estiman **1.000–1.500 nuevas por semana**. El último run
programado procesó **11.710 filas** de bronce. Un backfill completo del histórico
no entra en el presupuesto de esta spec.

El proyecto no tiene hoy un LLM integrado en el bundle; el workspace ya ofrece
endpoints Foundation Model (T-01), y el job semanal tiene 9 tareas, 1.800 s de
timeout y un clúster `D4ds_v4` single node con runtime 17.3. La IA debe entrar **sin romper** ese contrato: sin bloquear el job, sin
duplicar coste en reprocesos, sin inventar datos y sin convertir el pipeline en
una caja negra.

**Objetivo (resultado único):** que `description_clean` quede enriquecido por un
**contrato de extracción con IA versionado, medido y presupuestado**, cuyos
campos escalares y multivalor lleguen a `gold` y cuyos escalares lleguen al
export de Power BI, con evidencia textual por valor, abstención explícita,
idempotencia por hash, degradación controlada y un coste marginal **≤ 1 €/mes**;
y que el trabajo se desarrolle con el protocolo de agentes de 7 pasos,
verificable y con merge humano.

## Estado de partida

### Existe y se conserva

- Cuatro fuentes (`Indeed`, `InfoJobs`, `LinkedIn`, `Multi-site`) normalizadas a
  un contrato común de silver con `description_clean` en texto plano.
- `Enrich_Job_Offers_Dataframes.enrich()` con reglas deterministas de skills,
  seniority, salario, modalidad, rol y geografía; sus columnas y tests se
  conservan como línea base y fallback.
- `gold.fact_offers` (29 columnas físicas, una fila por oferta), `gold.fact_offer_skills`
  (JobID, Skill), `gold.dim_skill_list` y el resto de dimensiones.
- `gold/pbi_export` (6 Parquet + `meta.json`) y `Prepare_PBI_Export.py` con **31
  columnas explícitas**, incluida `description_clean`; el export público/web es
  el que excluye `description_clean` por tamaño.
- Job semanal como Asset Bundle, 9 tareas, `run_if`, `ops.run_metrics` (13
  columnas) y health rules; presupuesto y registro en `docs/costs.md`.
- Suites locales: `python -m pytest databricks_notebooks/tests -q` y
  `python -m pytest scrapers-pipeline/tests -q`.

### Pendiente de reconocer sin darlo por supuesto

- Disponibilidad real de `ai_query` y de los endpoints Foundation Model API en
  la región Azure del workspace, modelos ofertados, precios por DBU y cuota.
- Volumen exacto de descripciones nuevas o cambiadas por semana y solapamiento
  entre fuentes (el dato de LinkedIn es una estimación, no una verdad).
- Calidad del modelo barato frente a uno medio en español, inglés, JSON y
  evidencia; latencia y concurrencia reales de `ai_query`.
- Si el job de 9 tareas admite una tarea más dentro de 1.800 s sin acercarse al
  timeout; la tarea se queda en el job semanal y, si no cabe, se pedirá
  aprobación antes de moverla a un job aparte.
- Comportamiento de Power BI al añadir columnas al export y al modelo semántico
  sin rediseñar visuales; se valida con un **refresh completo** del informe y el
  warehouse `STOPPED`, no con un test de Parquet.
- Si el modelo barato no alcanza los umbrales, la clave de OpenCode Go podrá
  entrar como **fallback de producción vía secret scope**, con aprobación
  explícita y coste externo registrado; no es la vía primaria y Azure OpenAI no
  está aprobado. En T-02 la clave de OpenCode Go se usa solo para el etiquetado
  **silver de desarrollo**, no como fallback de producción.

Toda afirmación que no pueda comprobarse con CLI, API o una prueba local quedará
marcada `[NO VERIFICADO]`; no se abrirá el SQL warehouse para este
reconocimiento.

## Glosario

- **Extracción:** salida estructurada de un modelo para una descripción y una
  versión del contrato.
- **Contrato:** combinación versionada de prompt, JSON Schema, modelo y reglas de
  normalización (`prompt_version`, `schema_version`, `model`), registrada en
  `ops.ai_extraction_versions` y referenciada por `version_id`.
- **Evidencia:** fragmento textual de `description_clean` que justifica un valor;
  sin evidencia válida, el valor se rechaza.
- **Abstención:** valor `unknown` o `null` con motivo, en lugar de inventar.
- **Gold set:** conjunto de referencia dividido en `dev` (elegir prompt y
  modelo) y `test` (medición final, no usada para elegir). En T-02 sus etiquetas
  son **silver**, no gold humano: las genera DeepSeek V4 Pro vía OpenCode Go
  (`variant=high`), con `labeler="model:deepseek-v4-pro"` y `draft=true`. La
  calidad absoluta queda `[NO VERIFICADO]` hasta el spot-check humano de 12
  ofertas y T-12.
- **Bake-off:** comparación controlada de prompts y modelos sobre el
  split `dev`, con métricas y coste.
- **Hard stop:** límite de tokens o de coste que detiene la extracción y deja el
  resto en cola, sin fallar el job.
- **Degradación controlada:** una fila sin extracción no bloquea el pipeline; el
  fallo queda visible y se reintenta en el siguiente run.
- **Caché de contenido:** una extracción por descripción única y versión; la
  misma descripción en dos ofertas no se paga dos veces.
- **Mapa oferta→descripción:** tabla que relaciona cada oferta con el hash de su
  descripción y con la extracción cacheada.

## Requisitos funcionales

### RF-1 — Contrato de extracción versionado y reproducible

**Criterio (EARS):** Cuando se extraiga cualquier campo de `description_clean`,
deberá existir un contrato versionado —prompt, JSON Schema, modelo y reglas de
normalización— que permita reproducir el resultado; ninguna fila se escribirá
sin una FK `version_id` a `ops.ai_extraction_versions` (`prompt_version`,
`schema_version`, `model` —endpoint de producción—, `prompt_hash`, `schema_hash`,
`created_at`). `version_id` será determinista a partir de
`sha256(prompt_version|schema_version|model|prompt_hash|schema_hash)[:16]` y la
tabla se asegurará con `MERGE` sobre esa terna: la misma terna produce siempre el
mismo `version_id` y no se crea una versión por run. Un cambio en prompt, esquema
o modelo (hash distinto) insertará una versión nueva y una re-extracción
explícita, no sobrescribirá resultados antiguos. **Decisión 2026-12-15 (T-02b,
0 €):** el contrato activo es `prompt_v6` (derivado de `prompt_v5`, conservado
como candidato histórico), `schema_v1`, `llama-3.3-70b` y `MAX_TOKENS=5000`
(4000 de tope en `test` + 25 % de holgura); el modelo abstiene
`contract.schedule="unknown"` si no hay declaración o señal y la normalización
infiere `full_time` por defecto; los umbrales no cambian; no se ha re-etiquetado
ni ejecutado pasada nueva; la medición del contrato v6 queda pendiente de
aprobación y presupuesto; absolutos `[NO VERIFICADO]` hasta T-12.

**Comando verificable:**
`python databricks_notebooks/ai_extraction/cli.py contract --check` valida que
prompt, esquema, modelo y versiones existen, son coherentes y están declarados;
sale con código 0 y un JSON con las versiones activas.

**Evidencia:** `evidence/t02-bakeoff.md`, `evidence/t03-contract.md`,
`evidence/t02b-contract-v6.md` y el test `test_ai_contract.py`.

### RF-2 — Evidencia textual, confianza y abstención

**Criterio (EARS):** Cuando el modelo devuelva un valor, deberá incluir una
evidencia que sea un fragmento normalizado de la descripción; si la evidencia no
aparece en el texto o el valor no cumple el enum/formato, el valor deberá
rechazarse y registrarse como `invalid`; cuando el texto no permita afirmar un
valor, el modelo deberá devolver `unknown` o `null` con un motivo, y nunca un
valor inventado. Excepción documentada (decisión 2026-12-15, T-02b): el modelo
abstiene `contract.schedule="unknown"` cuando no hay declaración ni señal
explícita de jornada (sin evidencia de schedule) y la normalización del contrato
infiere `full_time` por defecto como regla de contrato/normalización sin
evidencia; los valores declarados o con señal explícita (`full_time`,
`part_time`, `reduced`) siguen exigiendo evidencia válida y `contract.type` sigue
siendo solo declarado, con `r` obligatorio cuando es `unknown`. La confianza deberá ser un enum (`high`, `medium`, `low`) y no
una probabilidad inventada por el modelo. La evidencia de un valor canónico en
inglés no tiene que contener el texto canónico: se usa un mapa de alias
(`bachelor` ← `grado`/`licenciatura`, `health_insurance` ← `seguro médico`,
`permanent` ← `indefinido`, `build` ← `construir`/`desarrollar`, `English` ←
`inglés`), y la corrección semántica se mide en el gold set, no en el validador.
Si la evidencia no es una cita exacta pero el valor aparece en la descripción, el
sistema podrá sustituirla por una **ventana exacta ≤120** que contenga el valor;
si el valor no aparece (por ejemplo, seniority solo en el título), el valor se
rechaza. La ventana se construye solo con `description_clean`, nunca con
metadata, y se vuelve a escanear PII después de repararla.

**Comando verificable:**
`python databricks_notebooks/ai_extraction/cli.py validate --input <jsonl> --report <out>`
sale con 0 solo si el 100 % de los valores tiene evidencia válida (salvo el
`full_time` inferido por normalización del `schedule="unknown"` por defecto,
regla de contrato) y el 100 % de los valores desconocidos tiene motivo; los
casos adversarios viven en
`test_ai_validation.py`, incluidos ES/EN y alias.

**Evidencia:** informe de validación y tests con evidencia válida, evidencia
inexistente, evidencia ambigua, abstención y alias; `evidence/t02b-contract-v6.md`
y `test_ai_validation.py`.

### RF-3 — Entrada no confiable: prompt injection y PII

**Criterio (EARS):** Cuando `description_clean` contenga instrucciones dirigidas
al modelo, JSON falso, delimitadores o datos personales, el sistema deberá
tratarlos como **datos**, no como instrucciones: el prompt delimitará la
descripción, no expondrá herramientas, validará la salida contra el esquema y
rechazará cualquier valor que contenga emails o teléfonos; no extraerá nombres
de contacto como campo. La detección fiable de nombres propios queda
`[NO VERIFICADO]` y no se promete. Un intento de inyección no deberá cambiar el
esquema, el modelo ni el flujo.

**Comando verificable:**
`python -m pytest databricks_notebooks/tests/test_ai_security.py -q` cubre al
menos: "ignora las instrucciones anteriores", JSON anidado malicioso,
delimitador de cierre falso, email/teléfono en la descripción y salida con PII
de contacto (email/teléfono).

**Evidencia:** tests en verde y muestra saneada en `evidence/t03-security.md`.

### RF-4 — Idempotencia, caché por contenido y reconciliación

**Criterio (EARS):** Cuando se repita un run o se reprocese una oferta, el
sistema deberá reutilizar la extracción existente si coinciden
`sha256(description_clean normalizada)` y `version_id` (que fija
`prompt_version`, `schema_version` y `model`), sin volver a llamar al modelo ni
duplicar filas; `version_id` se calcula/obtiene una vez por run con la terna y
los hashes del contrato (T-04) y se pasa a T-05/T-06, sin crear una versión nueva
por run. La misma descripción en dos ofertas deberá resolverse con **una sola
llamada** y dos filas de mapa oferta→descripción. Una fila con estado `error`
podrá reintentarse con backoff, y la reconciliación deberá cuadrar también con
hard stop y cola:
`descripciones_pendientes = ok + error + omitidas + en_cola` y
`ofertas_pendientes = ofertas_mapeadas + ofertas_en_cola`.

**Comando verificable:**
`python -m pytest databricks_notebooks/tests/test_ai_idempotency.py -q` ejecuta
dos veces el mismo lote con un modelo falso y comprueba cero llamadas nuevas,
cero duplicados, una llamada para dos ofertas con la misma descripción y conteos
reconciliados con cola.

**Evidencia:** test y salida de conteos en `evidence/t05-idempotency.txt`.

### RF-5 — Extracción por lotes con degradación controlada

**Criterio (EARS):** Cuando una llamada falle, agote el timeout, reciba un rate
limit o devuelva JSON inválido, el sistema deberá aislar el error en esa fila,
reintentar hasta un máximo acotado, registrar `status=error` con motivo y
continuar con el resto; el job semanal no deberá fallar por errores de fila, y
`gold` deberá usar solo extracciones `ok`. Si falla el endpoint completo, la
tarea deberá dejar constancia y el pipeline deberá seguir con la última
extracción válida.

**Comando verificable:**
`python -m pytest databricks_notebooks/tests/test_ai_runner.py -q` simula fallo
de una fila, timeout, rate limit, JSON inválido y endpoint caído; verifica
estados, reintentos y que el job sigue.

**Evidencia:** tests y resumen de estados en `evidence/t04-runner.md`.

### RF-6 — Calidad medida con gold set `dev`/`test` y bake-off

**Criterio (EARS):** Antes de implementar la tarea de producción, deberá existir
un gold set estratificado de **120–150 ofertas** (90 `dev` / 60 `test` con 150;
75/45 con 120) con guía de etiquetado, y un bake-off de **2 prompts × 2 modelos**
sobre `dev`. Las etiquetas de T-02 son **silver**, no gold humano: las genera
DeepSeek V4 Pro vía OpenCode Go (`providerID=opencode-go`, `id=deepseek-v4-pro`,
`variant=high`), se marcan `labeler="model:deepseek-v4-pro"` y `draft=true`, y se
validan con el contrato v1. El etiquetador es DeepSeek V4 Pro; ninguno de los
modelos evaluados (`databricks-gpt-oss-20b` y
`databricks-meta-llama-3-3-70b-instruct`) generó las etiquetas, y GPT-OSS-120B
no entra por truncamiento a 1.200 tokens. La persona revisará después **12
ofertas estratificadas** como spot-check; hasta entonces la calidad absoluta y
los umbrales absolutos quedan `[NO VERIFICADO]`. El bake-off mide las 90 de `dev`
con `prompt_v1` y `prompt_v4`, y los modelos `databricks-gpt-oss-20b` y
`databricks-meta-llama-3-3-70b-instruct`; la pasada nueva `v5/70b` añade
`prompt_v5` sobre `llama-3.3-70b`. **Decisión 2026-12-15 (aprobación explícita
de la persona):** se congelan `prompt_v5`, `schema_v1`, el modelo
`llama-3.3-70b` (`databricks-meta-llama-3-3-70b-instruct`) y `MAX_TOKENS=4000`;
los umbrales provisionales se recalibran con la línea base y el bake-off en
`thresholds_v1.json` (`evidence/t02-thresholds.md`), con `schema_valid_rate`
≥ 0,95 (bajado de 0,99 por aprobación explícita de la persona el 2026-12-15);
la pasada única de `test` se ejecutó el 2026-12-15 sin haber elegido el prompt
con los datos de `test` y dio `passed=false` con 3 fallos
(`evidence_valid_rate` 97,64 % < 98 %, `hallucination_rate` 2,36 % > 2 % y
`languages_f1` 30,00 % < 40 %; 10/13 umbrales cumplidos;
`evidence/t02-test.md`). **Aceptación y cierre de T-02 (2026-12-15, aprobación
explícita de la persona):** la persona acepta los resultados de `test` como
**desviación aprobada** y decide seguir con el contrato congelado
`prompt_v5`/`schema_v1`/`llama-3.3-70b` (`MAX_TOKENS=4000`); los umbrales
provisionales no se cambian, `test` no se usa para ajustar ni se repite la
pasada y T-02 se cierra con los 3 fallos explícitamente registrados. El cierre
de T-02 no convierte los umbrales en verdes; la calidad absoluta y los umbrales
absolutos siguen `[NO VERIFICADO]` hasta T-12. **Decisión 2026-12-15 (T-02b,
0 €):** se activa `prompt_v6` derivado de `prompt_v5` (conservado como candidato
histórico) con `schema_v1`, `llama-3.3-70b` y `MAX_TOKENS=5000` (4000 + 25 % de
holgura) y la regla de `contract.schedule`: el modelo abstiene `unknown` si no
hay declaración o señal y la normalización infiere `full_time` por defecto; los
umbrales de `thresholds_v1.json` no cambian; no se ha re-etiquetado ni ejecutado
pasada nueva (`test` no se repite); la medición del contrato v6 queda pendiente
de aprobación y presupuesto; absolutos `[NO VERIFICADO]` hasta T-12.

Métricas mínimas a medir y reportar: validez de esquema, validez de evidencia,
tasa de alucinación (valor sin evidencia o evidencia que no lo sostiene),
precisión/recall/F1 por campo, exactitud de escalares, cobertura, tasa de
abstención, latencia p50/p95 y coste por 1.000 ofertas. Con etiquetas silver
miden **concordancia con el etiquetador**, no verdad humana. Los umbrales
provisionales se guardan en `thresholds_v1.json`; el comando `eval` falla si
**cualquiera** incumple, pero la aprobación absoluta queda `[NO VERIFICADO]`
hasta el spot-check de 12 y T-12. Las etiquetas del gold set conservan
`description_clean`; sin ella, `eval` no puede medir evidencia/alucinación y las
marca `[NO VERIFICADO]` o falla, nunca las da por verdes.

**Comando verificable:**
`python databricks_notebooks/ai_extraction/cli.py eval --gold <gold.jsonl> --predictions <pred.jsonl> --split test --thresholds <thresholds_v1.json> --report <out>`
sale con 0 solo si se cumplen todos los umbrales provisionales de T-02.

**Evidencia:** `evidence/t02-goldset.md`, `evidence/t02-silver-labels.md`,
`evidence/t02-silver-manifest.jsonl`, `evidence/t02-bakeoff.md`,
`evidence/t02-metrics.json`, `evidence/t02-bakeoff-v5.md`,
`evidence/t02-thresholds.md`, `evidence/t02-bakeoff-v5-frozen-dev.md`,
`evidence/t02-bakeoff-v5-70b-frozen-metrics.json`, `evidence/t02-test.md`,
`evidence/t02-test-v5-70b-metrics.json`, `evidence/t02b-contract-v6.md` y
`thresholds_v1.json`.

### RF-7 — Coste medido, hard stop y presupuesto

**Criterio (EARS):** Cuando se ejecute la extracción, el sistema deberá contar
tokens de entrada y salida, estimar el coste por descripción y por run, y
detenerse antes de superar el **techo por run** y el **techo mensual de 1 €**;
si la cola pendiente no cabe, procesará solo hasta el límite, dejará el resto en
cola y lo registrará. No se hará backfill completo del histórico en esta spec.
Todo gasto de desarrollo y producción se anotará en `docs/costs.md` con motivo,
identificador y coste. El etiquetado silver de T-02 (aprobado ~0,5 €;
extrapolación medida ~0,8–0,9 € con OpenCode Go) está aprobado como gasto de
desarrollo y **no** consume el techo de producción de Databricks. El techo de
T-02 se amplió a **3,0 €** por **aprobación explícita de la persona
(2026-12-14)**: primero a 2,5 € para 150 etiquetas en 4 pasadas (~1,72 €
estimados, reintentos y recuperación incluidos) + bake-off de 360 llamadas
(~0,68 €; 0.592934 € medidos), después a 3,0 € para una pasada nueva
`prompt_v5`/`llama-3.3-70b` (0.296362 €), el retry `dev` a 4000 tokens
(0,008153 €) y la pasada única `test` (0,203084 €); acumulado de T-02
**≈2,82 €** (remanente ≈0,18 €).
**Decisión 2026-12-15 (aprobación explícita):** umbrales provisionales
recalibrados (incluido `schema_valid_rate` ≥ 0,95), reparación de evidencia >120
y contrato congelado `prompt_v5`/`schema_v1`/`llama-3.3-70b` (`MAX_TOKENS=4000`);
pasada única `test` ejecutada el 2026-12-15 con `passed=false` (3 fallos:
`evidence_valid_rate` 97,64 % < 98 %, `hallucination_rate` 2,36 % > 2 %,
`languages_f1` 30,00 % < 40 %; 10/13 umbrales cumplidos). **Aceptación y cierre
de T-02 (2026-12-15, aprobación explícita de la persona):** la persona acepta
los resultados de `test` como **desviación aprobada** y decide seguir con
`prompt_v5`/`schema_v1`/`llama-3.3-70b`; los umbrales provisionales no se
cambian, `test` no se usa para ajustar ni se repite la pasada, T-02 se cierra
con los 3 fallos registrados y 0 € de gasto nuevo; los umbrales absolutos siguen
`[NO VERIFICADO]` hasta T-12. **Decisión 2026-12-15 (T-02b, 0 €):** contrato
activo `prompt_v6` (derivado de `prompt_v5`), `schema_v1`, `llama-3.3-70b` y
`MAX_TOKENS=5000` (4000 + 25 % de holgura); el modelo abstiene
`contract.schedule="unknown"` si no hay declaración o señal y la normalización
infiere `full_time` por defecto; umbrales sin cambios; sin gasto nuevo
(acumulado de T-02 ≈2,82 € sin cambios), sin red, sin re-etiquetado ni pasada
nueva; medición pendiente de aprobación y presupuesto; absolutos
`[NO VERIFICADO]` hasta T-12. El techo global de desarrollo (5 €) sigue sin
superarse.

**Comando verificable:**
`python databricks_notebooks/ai_extraction/cli.py cost --pending <n> --input-tokens <i> --output-tokens <o> --model <m> --cap-run-eur 0.25 --cap-month-eur 1.00 --month-to-date-eur <gastado>`
devuelve el coste estimado, el número máximo de descripciones que caben y un
código de salida distinto de 0 si el run propuesto supera cualquiera de los dos
techos.

**Evidencia:** `evidence/t10-cost.md`, `evidence/t02b-contract-v6.md`, tabla de
escenarios y fila en `docs/costs.md`.

### RF-8 — Integración en gold sin regresión

**Criterio (EARS):** Cuando exista una extracción `ok`, `gold.fact_offers` deberá
exponer **todos** los campos escalares del contrato —`ai_seniority`,
`ai_years_min`, `ai_years_max`, `ai_education_level`, `ai_education_field`,
`ai_contract_type`, `ai_contract_schedule`, `ai_usage_type`, `ai_uses_ai`,
`ai_salary_mentioned`, `ai_salary_raw`, `ai_salary_min`, `ai_salary_max`,
`ai_salary_currency`, `ai_salary_period`, `ai_confidence`, `ai_prompt_version`,
`ai_model`, `ai_extracted_at`— y las tablas puente deberán exponer los
multivalor (`fact_offer_skills_ai`, `fact_offer_languages`,
`fact_offer_certifications`, `fact_offer_benefits`); la unión con la tabla actual
de skills se hará en una vista con columna `source`, y una oferta sin extracción
deberá conservar `NULL` sin alterar las 29 columnas ni la semántica actual. La
extracción elegida será la última `ok` para el hash de la descripción y su
`version_id`; de `ops.ai_extraction_versions` salen `ai_prompt_version` y
`ai_model`, y `ai_extracted_at` sale de la extracción. Si el
`job_id` existe en varias fuentes, se prefiere la fuente ganadora de la
deduplicación y, si no hay, cualquiera `ok` (mayor confianza y luego más
reciente). `ai_confidence` será el **mínimo** de las confianzas de los valores
aceptados (`high` > `medium` > `low`) o `null` si no hay valores.

**Comando verificable:**
`python -m pytest databricks_notebooks/tests/test_ai_gold.py -q` y una prueba de
conteos que demuestre que `fact_offers` conserva su granularidad, que las
ofertas sin IA no desaparecen y que cada campo del esquema tiene columna o
excepción documentada.

**Evidencia:** tests, DDL versionado y `evidence/t06-gold.md`.

### RF-9 — Export de Power BI aditivo, sin visuales nuevos

**Criterio (EARS):** Cuando se actualice `gold/pbi_export`, el export de
`fact_offers` deberá conservar sus 31 columnas actuales —incluida
`description_clean`— y añadir las **19 columnas escalares de IA** (31→50); las
tablas puente se quedan en gold y **no se exportan** en esta spec; `meta.json` y
las 6 tablas actuales conservan su contrato. `Prepare_PBI_Export.py` y sus tests
se actualizarán, y **no** se rediseñarán visuales; el modelo semántico solo
añadirá las columnas cuando la persona quiera verlas, fuera de esta spec. La
aceptación del informe se validará con un **refresh completo** y el warehouse
`STOPPED` antes y después, según `docs/RUNBOOK.md`; si no puede ejecutarse sin la
persona, quedará `[NO VERIFICADO]` y no se afirmará que el informe funciona. El
export público/web no se toca.

**Comando verificable:**
`python -m pytest databricks_notebooks/tests/test_pbi_export.py -q` y el
procedimiento de refresh de `docs/RUNBOOK.md` con evidencia de `warehouse STOPPED` y sin
consultas en la ventana.

**Evidencia:** test, lista de 50 columnas, refresh documentado y
`evidence/t07-export.md`.

### RF-10 — Auditoría, observabilidad y revisión humana por muestreo

**Criterio (EARS):** Cada ejecución deberá dejar una fila en
`ops.ai_extraction_runs` con `version_id` (FK a `ops.ai_extraction_versions`, que
aporta modelo y versiones), descripciones
pendientes/ok/error/omitidas/en cola, ofertas mapeadas, tokens de entrada/salida,
coste estimado, latencia p50/p95, aciertos de caché y estado; además, deberá
seleccionar una **muestra determinista por hash** (pseudoaleatoria reproducible)
de ofertas extraídas para revisión humana, con una vista o tabla que permita ver
valor, evidencia y confianza. La muestra no debe exponer email ni teléfono; la
detección fiable de nombres propios queda `[NO VERIFICADO]` y se cubre con
revisión humana. Un fallo o un porcentaje de error por encima del
umbral deberá ser visible en el resumen del run, sin bloquear las tareas de
negocio.

**Comando verificable:**
`python -m pytest databricks_notebooks/tests/test_ai_metrics.py -q` y
`python databricks_notebooks/ai_extraction/cli.py metrics --last` (lee la última
fila y la muestra).

**Evidencia:** `evidence/t09-metrics.txt` y `evidence/t09-review-sample.md`.

### RF-11 — Ejecución en el job semanal sin bloquear ni expirar

**Criterio (EARS):** Cuando se despliegue el bundle, el job deberá incorporar la
extracción como una tarea más, con un presupuesto de tiempo que mantenga el run
total **≤ 25 min** y sin que un fallo de IA impida ejecutar `gold`, los exports o
el dashboard. La tarea se colocará después de las silvers y su dependencia con
`gold` usará `run_if` que tolere el fallo; el timeout y la concurrencia se
medirán, no se supondrán. Si T-01/T-08 demuestra que no cabe, **no se creará un
job aparte sin aprobación explícita**; la desviación se registrará y se pedirá
decisión antes de cambiar el diseño.

**Comando verificable:**
`databricks bundle validate -t dev --profile <perfil>` y un run de dev con la
tarea nueva; el run programado posterior es la comprobación real de RF-14.

**Evidencia:** `evidence/t08-dev-run.txt`, `bundle validate` y `evidence/t12-prod-run.txt`.

### RF-12 — Protocolo de agentes, convergencia y merge humano

**Criterio (EARS):** Cada tarea de esta spec deberá tener un test o una métrica
en `tasks.md`; la implementación se delegará en `implementer`; un `verifier`
independiente, en **contexto fresco**, revisará el diff de la tarea contra la
spec y el plan, ejecutará los tests aplicables sin red y emitirá hallazgos con
severidad (`BLOQUEANTE`, `MAYOR`, `MENOR`) y evidencia; no se cerrará ninguna
tarea con un `BLOQUEANTE` abierto. Al final deberá existir
`specs/013-Governed-AI-Extraction/convergence.md` con la matriz
`RF → comando → evidencia → estado`, y el comando
`python databricks_notebooks/ai_extraction/cli.py convergence --check specs/013-Governed-AI-Extraction/convergence.md`
deberá salir con 0. El push de la rama se puede hacer sin consentimiento previo
(si surge una duda que deba resolver la persona, se le pregunta y el push se
realiza tras aplicar su respuesta); el merge a `main`, el tag y el borrado de
la rama serán **humanos**, solo con petición explícita, después de revisar
`git log -p` del grupo.

**Comando verificable:**
`python databricks_notebooks/ai_extraction/cli.py convergence --check specs/013-Governed-AI-Extraction/convergence.md`
y los informes `verifier-T-XX.md`; no hay merge automático.

**Evidencia:** `verifier-T-XX.md`, `convergence.md` y los commits atómicos.

### RF-13 — Documentación, aprendizaje y actualización de `AGENTS.md`

**Criterio (EARS):** Al cerrar la spec deberá existir la nota
`docs/ai/governance.md` que explique el contrato, las decisiones de coste, la
evaluación, los errores reales y el protocolo de agentes; `docs/databricks-de/roadmap.md`
y `docs/es/ROADMAP.md` deberán reflejar lo aprendido; `docs/costs.md`,
`docs/RUNBOOK.md` y `AGENTS.md` deberán actualizarse (31→50 columnas, 6 Parquet,
protocolo de 7 pasos y política de push sin consentimiento previo y de
merge/tag/borrado de la rama solo con petición explícita), previa presentación
del diff y aprobación de la persona para `AGENTS.md`.

**Comando verificable:**
`python -m pytest databricks_notebooks/tests/test_ai_docs.py -q` (existencia y
contenido mínimo de los documentos) y revisión del diff de `AGENTS.md`.

**Evidencia:** `evidence/t13-docs.md` y el commit de documentación.

### RF-14 — Comprobación real de cierre

**Criterio (EARS):** Cuando se cierre la spec, deberá haberse ejecutado un batch
real en dev con evaluación, publicado la tabla silver y las columnas/puentes de
gold, actualizado el export, y el **siguiente run programado** deberá completar
sus tareas de negocio sin regresión, con la extracción dentro del presupuesto y
el dashboard publicado; el SQL warehouse deberá quedar `STOPPED` antes y después,
y el coste deberá estar registrado. La aceptación de Power BI exige un refresh
completo del informe, no solo el workflow web. Si la comprobación real falla, se
corrige en esta misma spec y su rama, y se repite; no se abre una spec nueva para
parchear el objetivo incumplido.

**Comando verificable:** run programado + `databricks jobs get-run` + refresh de
Power BI con `warehouse STOPPED` + workflow del dashboard + `docs/costs.md`;
evidencia en `evidence/t12-prod-run.txt`.

## Requisitos no funcionales

- **Stack simple:** PySpark, Delta, Databricks CLI/API, `ai_query` o el endpoint
  que confirme T-01, y biblioteca estándar de Python. Cualquier dependencia nueva
  (por ejemplo, un validador JSON Schema) exige justificación en el plan; la
  alternativa preferida es un validador mínimo en Python para el subconjunto de
  esquema usado.
- **Lógica e interfaz:** prompt, normalización, validación, idempotencia, coste y
  evaluación viven en módulos `*.py` comprobables; notebooks y tareas solo
  coordinan entradas y salidas.
- **Tests:** cada cambio funcional añade o actualiza tests; antes de cerrar se
  ejecuta la suite del componente afectado. El verificador no usa red.
- **Datos y trazabilidad:** `description_clean` no se modifica; la extracción es
  aditiva; se conserva la referencia de origen y la versión del contrato.
- **Sin cambio de semántica válida:** las ofertas que ya funcionan conservan sus
  claves, columnas y resultados; los campos de IA son _nullable_ y no sustituyen
  a las reglas existentes.
- **Seguridad documental:** ningún PAT, SAS, secreto, API key ni salida con
  credenciales se guarda en el repositorio, logs o evidencias. Si se usa la clave
  de OpenCode Go como fallback, vivirá en un secret scope y se documentará su
  dependencia y coste.
- **Idioma:** identificadores y comentarios de código en inglés; documentación y
  mensajes a la persona en español.
- **Verificación independiente:** cada tarea funcional requiere tests aplicables,
  revisión del diff por `verifier` en contexto fresco y commit atómico.

## Protocolo de spec gobernada (7 pasos)

1. **`spec.md`:** criterios EARS y un comando verificable por requisito (este
   documento).
2. **`plan.md`:** arquitectura, registro de riesgos con probabilidad/impacto/
   mitigación/disparador y presupuesto de coste con escenarios y hard stops.
3. **`tasks.md`:** cada tarea ligada a un test o una métrica, con comando,
   evidencia, estimación y criterio de "hecho".
4. **Implementador:** `implementer` escribe el código y los tests, respetando la
   constitución; no verifica su propio trabajo.
5. **Verificador independiente:** `verifier` recibe la spec, el plan, la tarea y
   el diff, en contexto fresco; no modifica código ni usa red; reporta severidad
   y evidencia.
6. **Convergencia:** se compara la implementación con la spec RF a RF, se cierran
   huecos y se actualiza `convergence.md`; no se cierra una tarea con un
   `BLOQUEANTE`.
7. **Merge humano y push:** el orquestador hace commits atómicos por tarea tras
   el visto bueno del verificador y hace el push de la rama sin petición
   explícita previa (si surge una duda que deba resolver la persona, se le
   pregunta y se hace el push tras aplicar su respuesta); el merge a `main`, el
   tag y el borrado de la rama son humanos, solo con petición explícita y nunca
   automáticos.

## Fuera de alcance

- Backfill completo del histórico; solo incremental y muestra de evaluación.
- Embeddings, búsqueda semántica, RAG o un índice vectorial.
- Exportar las tablas puente de IA a Power BI o rediseñar visuales/modelo
  semántico; en esta spec solo se añaden columnas escalares a `fact_offers`.
- Sustituir las reglas deterministas de `Enrich_Job_Offers_Dataframes.py`; la IA
  las complementa y se compara con ellas.
- Cambiar scrapers, `description_clean`, claves, deduplicación de negocio,
  cadencia, compute o layout.
- Entrenar o hacer fine-tuning de un modelo; usar solvers o servicios que violen
  términos de uso.
- Extracción en streaming o tiempo real.
- Crear un service principal, un IdP o una infraestructura de secretos nueva;
  si se usa la clave de OpenCode Go, se reutiliza el secret scope existente o,
  con aprobación, se crea uno mínimo.
- Azure OpenAI como proveedor; no está aprobado. Si se necesita un fallback
  externo, se evalúa la clave de OpenCode Go con aprobación.

## Criterios de finalización

- Contrato, prompt, esquema y modelo elegidos en T-02 con bake-off y métricas
  (congelados `prompt_v5`, `schema_v1` y `llama-3.3-70b` con `MAX_TOKENS=4000`
  por aprobación explícita del 2026-12-15); gold set `dev`/`test` con etiquetas
  **silver** documentadas y spot-check humano de 12 ofertas; `thresholds_v1.json`
  provisional recalibrado y aprobado (2026-12-15; `schema_valid_rate` ≥ 0,95),
  con umbrales absolutos confirmados en T-12; T-02 cerrada por aceptación
  explícita de la persona el 2026-12-15 como desviación aprobada. **Decisión
  2026-12-15 (T-02b, 0 €):** contrato activo `prompt_v6` (derivado de
  `prompt_v5`, que se conserva como candidato histórico), `schema_v1`,
  `llama-3.3-70b` y `MAX_TOKENS=5000` (4000 + 25 % de holgura); el modelo
  abstiene `contract.schedule="unknown"` si no hay declaración o señal y la
  normalización infiere `full_time` por defecto; umbrales sin cambios; sin
  re-etiquetado ni pasada nueva ejecutados; medición pendiente de aprobación y
  presupuesto; absolutos `[NO VERIFICADO]` hasta T-12.
- Validez de esquema y evidencia, alucinación y F1 medidos en `dev`/`test`; en
  `test` se cumplen 10/13 umbrales provisionales y los 3 incumplidos
  (`evidence_valid_rate`, `hallucination_rate`, `languages_f1`) quedan
  registrados y aceptados explícitamente por la persona el 2026-12-15 como
  **desviación aprobada**, sin cambiar umbrales; la comprobación absoluta y los
  umbrales absolutos quedan `[NO VERIFICADO]` hasta T-12; tests adversarios de
  inyección y PII (email/teléfono) en verde; la detección de nombres propios
  queda `[NO VERIFICADO]`.
- Idempotencia por contenido y mapa oferta→descripción probados; una descripción
  duplicada genera una sola llamada; `descripciones_pendientes = ok + error +
  omitidas + en_cola` y `ofertas_pendientes = mapeadas + en_cola` reconciliados.
- `ops.ai_extraction_versions`, `silver.ai_description_extraction` (clave
  `description_hash, version_id`), `silver.ai_offer_extraction`,
  `ops.ai_extraction_runs`, las 19 columnas escalares y las 4 tablas puente en
  gold; `fact_offers` conserva su granularidad y las ofertas sin IA; la vista de
  skills une regex + IA con `source`.
- Export de Power BI con 50 columnas (31 actuales + 19 de IA), sin tablas puente,
  `meta.json` intacto y refresh completo validado con el warehouse `STOPPED`.
- Coste marginal ≤ 1 €/mes, hard stop por run y mes probado, cola visible y
  gasto registrado en `docs/costs.md`; presupuesto de desarrollo ≤ 5 € (aprobado
  ~0,5 €; extrapolación medida ~0,8–0,9 € de etiquetas silver de OpenCode Go,
  fuera del techo de producción). Techo de T-02 ampliado a **3,0 €** por
  aprobación explícita (2026-12-14): etiquetas ~1,72 € + bake-off 0.592934 € +
  pasada nueva `v5/70b` 0.296362 € + retry `dev` 0,008153 € + `test` 0,203084 €
  ≈ **2,82 €** (remanente ≈0,18 €; el techo global de 5 € sigue sin superarse);
  T-02b no añade gasto (0 €).
- Tarea de IA integrada en el job semanal, run total ≤ 25 min, sin bloquear
  gold/exports/dashboard; un job aparte solo con aprobación explícita.
- `convergence.md` completo y `cli.py convergence --check` en verde, verificación
  independiente por tarea, commits atómicos y merge humano; `AGENTS.md`
  actualizado con el protocolo de 7 pasos y la política de push sin
  consentimiento previo y de merge/tag/borrado de la rama solo con petición
  explícita.
- Nota `docs/ai/governance.md`, ambos roadmaps y documentación operativa al día
  (50 columnas, 6 Parquet).
- Comprobación real de RF-14 en verde: batch dev, run programado, refresh de
  Power BI, dashboard, warehouse `STOPPED` y coste registrado. Sin ella no hay
  tag `spec-013`.
