T-10 - Seguridad, adversarios y hard stop de coste (RF-3, RF-7)
Fecha: 2026-12-16
Rama: spec/013-governed-ai-extraction
Coste: 0 EUR (sin red, sin clúster, sin SQL warehouse)

ENTREGABLE
- databricks_notebooks/ai_extraction/runner.py:
  * RunBudget: presupuesto thread-safe por run. Cada intento (incluidos los
    reintentos por evidencia/validación/429/timeout) reserva la estimación
    conservadora de una llamada antes de ejecutarse; al terminar se liquida el
    coste real EXACTAMENTE una vez y se libera la reserva (bandera `settled`
    por intento, también cubierta con dos workers concurrentes). Si no hay
    presupuesto para reservar, una descripción aún no iniciada devuelve estado
    queued (no llama al modelo) y un reintento se corta como error
    budget_exhausted; el resto del lote queda queued. Un límite 0 bloquea
    cualquier reserva con estimación positiva y permite una llamada de coste 0.
    `usd_per_eur` se propaga a unit_cost_eur.
  * El contenido de la respuesta se extrae sin parsearlo: `_extract_response`
    devuelve content, usage y finish_reason; `bakeoff.normalize_usage`
    (usage explícito o estimación por longitud) y el cálculo/liquidación del
    coste ocurren ANTES de `bakeoff.parse_content`. Así JSON inválido/truncado
    (incluido `finish_reason=length`) conserva tokens, coste, intentos y
    reintentos; un intento inválido o truncado consume presupuesto.
  * hard_stop/hard_stop_reason consideran también la cola generada por el
    presupuesto tras estimar y el corte de reintento por `budget_exhausted`
    (run_cap o month_cap según el techo efectivo; se conserva
    `month_cap_exhausted`).
  * La reconciliación con cola sigue cuadrando
    (descripciones_pendientes = ok + error + omitidas + en_cola;
    ofertas_pendientes = mapeadas + en_cola).
- databricks_notebooks/ai_extraction/cost.py:
  * month_to_date_eur(runs, now, month_of): suma cost_estimate_eur de las filas
    de ops.ai_extraction_runs iniciadas en el mismo mes UTC; ignora fechas
    inválidas, costes negativos/no numéricos/booleanos y filas no dict.
- databricks_notebooks/ai_extraction/storage.py:
  * month_to_date_cost(spark, catalog, schema, now): lee
    ops.ai_extraction_runs con el DataFrame/Spark del job (sin SQL warehouse) y
    delega en cost.month_to_date_eur; tabla ausente = 0.0.
- databricks_notebooks/ai_extraction_build.ipynb: calcula month_to_date_eur
  con storage.month_to_date_cost y lo pasa a runner.run_extraction; lo incluye
  en el resumen de salida.
- Tests T-10:
  * test_ai_security.py (19 tests): inyección en descripción/metadatos,
    delimitadores falsos, JSON malicioso (claves duplicadas, NaN/Infinity),
    campos extra rechazados, PII email/teléfono en valores/evidencia/moneda/raw
    sin eco, reparación junto a PII, muestra saneada, nombres propios
    [NO VERIFICADO].
  * test_ai_cost.py (24 tests): precios, tokens chars/4, hard stop por run/mes
    agotado, coste cero, month_to_date_eur (filtro mes/valores inválidos),
    month_to_date_cost con Spark falso sin warehouse, presupuesto con reintentos
    que corta llamadas y deja queued, degraded no rompe gold, cableado del
    notebook, CLI cost exit codes, RunBudget con límite 0, liquidación única
    tras excepción de validación (un worker y dos workers concurrentes),
    JSON malicioso/truncado con usage explícito alto (tokens/coste en error,
    reintentos y corte por presupuesto/cola), finish_reason=length con
    contenido truncado, hard_stop en corte de reintento sin cola (run_cap y
    month_cap) y estimación `cost_zero` con cap efectivo cuando el modelo
    devuelve uso real (cola + coste cero preservado).
  * test_ai_docs.py (12 tests): se actualizó el test histórico del stub
    `metrics --last` (esperaba exit 3/"not_implemented" de T-03, F-19) al
    contrato real de T-09: exit 0 con snapshot por defecto y exit 3 si falta
    el snapshot (`Pendiente`), sin rebajar el criterio de la spec.

CORRECCIONES DE LA REVISIÓN DE T-10
- MAYOR 1 (doble settle): cada intento usa `settled` y liquida una sola vez;
  si `validate.validate_extraction` lanza tras obtener respuesta válida, el
  coste se suma una sola vez y `reserved_eur` vuelve a 0 sin liberar reservas
  de otros hilos. Tests directo y con dos workers (`spent_eur` = suma exacta de
  llamadas, `reserved_eur` = 0).
- MAYOR 2 (JSON inválido/truncado pierde usage): el uso/coste se calcula y
  liquida antes de parsear el contenido, dentro del flujo de error/reintento;
  la fila error conserva attempts, input_tokens/output_tokens y
  cost_estimate_eur > 0. Tests con usage explícito (5000/4000 y 100000/100000),
  finish_reason=length, reintentos agotados y corte por presupuesto con cola.
- MENOR a (límite 0): RunBudget(0, estimación > 0) no reserva; RunBudget(0, 0)
  sí reserva y liquida 0; semántica documentada en el docstring y test directo.
- MENOR b (hard_stop con corte de reintento): una sola descripción cuyo
  reintento se corta por `budget_exhausted` queda error sin `queued` y el
  resumen marca hard_stop=True con motivo run_cap o month_cap; se conserva
  month_cap_exhausted cuando el agota el mes antes de empezar.
- MENOR c (evidencias): `en_queued` corregido a `en_cola`, recuentos reales
  (43 + 47 = 90, test_ai_docs 12), frase obsoleta de RF-7 en convergence.md
  corregida y test del stub metrics --last alineado con T-09.

CIERRE DE MENORES DEL VERIFICADOR (verifier-T-10.md, APTA CON CAMBIOS)
- M-1 (cost_zero ilimitado): `run_extraction` crea siempre
  `RunBudget(effective_cap, call_estimate)`, también cuando `cost.estimate`
  devuelve `reason="cost_zero"`; las llamadas con uso real 0 siguen pasando y
  mantienen `hard_stop_reason="cost_zero"`, mientras que si el modelo devuelve
  usage real el cap corta las llamadas posteriores y deja `queued`. Test
  `test_cost_zero_estimate_still_enforces_cap_when_model_returns_real_usage`
  con `input_tokens_estimate=output_tokens_estimate=0` (ambos casos).
- M-2 (aritmética en tasks.md): redactado como
  `43 = 19 security + 24 cost; + 47 runner/idempotencia/storage = 90 passed`.
- M-3 (atribución de redact_pii): `t03-security.md` ya no atribuye la muestra
  sin contactos vía `redact_pii` a los 43 tests de T-10; se indica que está en
  `test_ai_metrics.py` (T-09), fuera de los 43/90 re-ejecutados.
- M-4 (límites con concurrencia): precisado que con `max_workers>1` puede haber
  hasta `max_workers` llamadas en vuelo y el sobrepaso por reserva puede ser de
  varias a la vez (hasta `in-flight × (coste real − reserva)`); se verificará
  en T-12 con cap real 0,25 € y techo mensual 1,00 €. Se recuerda el fallback
  vía OpenCode Go en secret scope solo con aprobación explícita (spec/plan).

COMANDOS Y RESULTADOS
python -m pytest databricks_notebooks/tests/test_ai_security.py \
  databricks_notebooks/tests/test_ai_cost.py -q
-> 43 passed

python -m pytest databricks_notebooks/tests/test_ai_runner.py \
  databricks_notebooks/tests/test_ai_idempotency.py \
  databricks_notebooks/tests/test_ai_storage.py -q
-> 47 passed (en conjunto con los anteriores: 90 passed)

python -m pytest databricks_notebooks/tests/test_ai_docs.py -q
-> 12 passed

python databricks_notebooks/ai_extraction/cli.py contract --check
-> rc 0: prompt v6, esquema v1, modelo llama-3.3-70b, max_tokens 5000, errors=[]

python databricks_notebooks/ai_extraction/cli.py convergence --check \
  specs/013-Governed-AI-Extraction/convergence.md
-> rc 0: 14/14 RF con estado y evidencia (ok=true)

databricks bundle validate -t dev --profile vs_code
-> Validation OK! (ejecutado en la implementación inicial de T-10; las
correcciones de revisión no modifican el bundle ni el notebook)

python -c "import json; json.load(open('databricks_notebooks/ai_extraction_build.ipynb', encoding='utf-8'))"
-> notebook JSON valido

LIMITES Y FALLBACK
- El hard stop reserva una estimación fija por llamada (5185/709 tokens, ~0.0034
  EUR en 70B). Una llamada cuyo uso real supere la reserva puede sobrepasar el
  techo, y con `max_workers>1` puede haber hasta `max_workers` llamadas en
  vuelo: el sobrepaso por reserva puede afectar a varias a la vez (hasta
  `in-flight × (coste real − reserva)`). El hard stop detiene las llamadas
  siguientes y deja `queued`, pero no recupera el exceso de las ya en vuelo;
  se verificará en T-12 con el cap real de producción de 0,25 € y el techo
  mensual de 1,00 €. Los tokens/coste con SparkAiQueryModel son estimados por
  longitud (ai_query no expone usage): factura real [NO VERIFICADO].
- La tarea IA usa fail-soft: errores de fila/validación -> status=degraded y
  gold sigue con valores NULL/last ok; un degraded no rompe gold (test).
- Fallback: SparkAiQueryModel (ai_query en el job, sin HTTP desde el driver) y
  ServingEndpointModel (REST OpenAI-compatible para smoke local); no se activa
  Azure OpenAI sin aprobación. El fallback alternativo con la clave de OpenCode
  Go en secret scope (plan §8.3) requiere aprobación explícita y coste
  registrado. El modelo real puede fallar por fila; la tarea no se cae por
  ello.
- Nombres propios: detección fiable [NO VERIFICADO], cubierta por revisión
  humana (T-09/T-12). Teléfonos con formatos atípicos y resistencia semántica
  total del LLM quedan documentados como límites; mitigación con prompt,
  esquema estricto, validación de evidencia/PII y muestreo.
- Cierre de la desviación de T-08 (cap 0.05->0.0627 EUR): los reintentos ya
  consumen presupuesto reservado y month_to_date_eur está cableado en el
  notebook; en T-12 se verificará con el cap real de producción (0.25) y el
  techo mensual (1.00). Factura real [NO VERIFICADO].
- Verificación independiente `verifier-T-10.md`: **APTA CON CAMBIOS** (0
  BLOQUEANTE, 0 MAYOR, 4 MENOR); los 4 MENOR quedan cerrados en este cierre.
- Informe de seguridad (t03-security.md actualizado con T-10): sin BLOQUEANTE.
