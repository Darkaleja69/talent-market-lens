# Verificación independiente T-10 — Seguridad, adversarios y hard stop de coste

**Fecha:** 2026-12-16. **Verificador:** subagente `verifier` en contexto fresco.
**Rama:** `spec/013-governed-ai-extraction` (`HEAD` `c11365a`, T-09; T-10 en working tree).
**Coste de la verificación:** 0 € (sin red, sin clúster, sin SQL warehouse, sin credenciales).
**Estado:** verificación inicial **APTA CON CAMBIOS** (0 `BLOQUEANTE`, 0 `MAYOR`, 4 `MENOR`) + re-verificación de cierre de los 4 `MENOR` → **APTA**.

## Veredicto: APTA (0 BLOQUEANTE, 0 MAYOR, 0 MENOR abiertos; 4 MENOR iniciales CERRADOS)

Los criterios EARS de RF-3 y RF-7 y el entregable de T-10 se cumplen. Las
correcciones de la revisión previa (doble `settle`, JSON inválido/truncado,
límite 0, `hard_stop` en corte de reintento y evidencias) siguen verificadas y
los 4 `MENOR` de la verificación inicial quedan cerrados en el working tree con
tests en verde. No hay `BLOQUEANTE` ni `MAYOR`; no procede devolver a
`implementer`.

## Alcance

Revisado el diff real de T-10 contra `HEAD` (`git diff HEAD`; 11 archivos
modificados y `evidence/t10-cost.md` sin trackear) y, en particular, los cambios
residuales de cierre:

- Código: `databricks_notebooks/ai_extraction/{cost.py,runner.py,storage.py}` y
  `databricks_notebooks/ai_extraction_build.ipynb`. Residual M-1:
  `runner.py:737-739` (`RunBudget(effective_cap, call_estimate)` siempre) y
  `runner.py:808-811` (cola por `spent >= effective_cap` sin excepción
  `cost_zero`).
- Tests: `databricks_notebooks/tests/{test_ai_cost.py,test_ai_security.py,test_ai_docs.py}`.
  Residual M-1: test nuevo
  `test_cost_zero_estimate_still_enforces_cap_when_model_returns_real_usage`
  (`test_ai_cost.py:183-261`); `test_ai_cost.py` pasa de 23 a 24 tests y
  `test_ai_security.py` sigue con 19.
- Spec/evidencia: `specs/013-Governed-AI-Extraction/{tasks.md,convergence.md,evidence.md,evidence/t03-security.md,evidence/t10-cost.md}`.
  Residual M-2/M-3/M-4: `tasks.md:556-557`, `t03-security.md:108-114`,
  `t10-cost.md:85-102,132-147`, con recuentos coherentes en `evidence.md:50,394-426`
  y `convergence.md:17,21`.

**Fuera de alcance (T-11), excluido del commit de T-10:**
`specs/013-Governed-AI-Extraction/verification-checklist.md` y
`specs/013-Governed-AI-Extraction/verifier-template.md` son borradores sin
trackear de T-11. Comprobado que no están en el diff ni en el índice
(`git diff --cached --stat` vacío), no los referencia ningún archivo de T-10 y
`git diff --name-only HEAD` no los incluye. El commit de T-10 debe hacerse con
staging selectivo (nunca `git add -A`).

## Comandos ejecutados y resultados (re-verificación de cierre)

| Comando | Resultado |
|---|---|
| `python -m pytest databricks_notebooks/tests/test_ai_security.py databricks_notebooks/tests/test_ai_cost.py -q` | **43 passed** en 2,10 s (19 security + 24 cost) |
| `python -m pytest databricks_notebooks/tests/test_ai_runner.py databricks_notebooks/tests/test_ai_idempotency.py databricks_notebooks/tests/test_ai_storage.py -q` | **47 passed** en 2,90 s (43 + 47 = 90 passed) |
| `python -m pytest databricks_notebooks/tests/test_ai_docs.py -q` | **12 passed** en 1,80 s |
| `python databricks_notebooks/ai_extraction/cli.py convergence --check specs/013-Governed-AI-Extraction/convergence.md` | exit 0; `rows=14`, `missing=[]`, `invalid=[]`, `ok=true`, 14/14 RF |
| `git diff --check HEAD` | exit 0; sin errores de espacios/conflictos; solo avisos LF→CRLF de Git |

En la verificación inicial los recuentos eran 42 (19 security + 23 cost) y 47
(89 combinados); el cierre añade el test `cost_zero` y los recuentos finales
son 43 (19 + 24) y 90 combinados. `contract --check` ya quedó en verde (exit 0;
prompt v6, schema v1, `llama-3.3-70b`, `max_tokens` 5000, `errors=[]`) y no ha
cambiado el contrato en el residual. Sondeos previos sin red (RunBudget límite 0,
`month_to_date_eur`, CLI `cost` run/mes con exit 1) siguen vigentes; el código
de `cost.py`/`storage.py`/notebook no cambia en el residual.

## Cierre de los 4 MENOR de la verificación inicial

| Hallazgo inicial | Estado | Evidencia de cierre |
|---|---|---|
| M-1 — `runner.py:737-738` dejaba `RunBudget` ilimitado con `reason="cost_zero"` | **CERRADO** | `runner.py:737-739` crea siempre `RunBudget(effective_cap, call_estimate)` (comentario de intención incluido); `runner.py:808-811` ya no excluye `cost_zero` de la cola por `spent >= effective_cap`. Test `test_ai_cost.py:183-261`: con estimaciones 0/0 y `usage` 0/0 hace 3 llamadas, 3 `ok`, 0 `queued`, coste 0, `hard_stop=false`, `hard_stop_reason="cost_zero"`; con `usage` real 1000/1000 y cap 0,0005 € hace **1 llamada**, 1 `ok`, 2 descripciones/2 ofertas en cola, coste > cap, `hard_stop=true`, `hard_stop_reason="run_cap"` y reconciliación `ok=true`. 43 passed. |
| M-2 — `tasks.md:556-557` encadenaba mal la aritmética 42/47/89 | **CERRADO** | `tasks.md:556-557`: `43 = 19 security + 24 cost; + 47 runner/idempotencia/storage = 90 passed`. Coherente con `evidence.md:50,415-422`, `convergence.md:17,21`, `t03-security.md:108` y `t10-cost.md:82,94,107,112`. |
| M-3 — `t03-security.md:112` atribuía `redact_pii` a los tests de T-10 | **CERRADO** | `t03-security.md:108-114`: 43 passed (19 security + 24 cost) y aclara que la muestra sin contactos vía `redact_pii` se prueba en T-09 (`test_ai_metrics.py`), fuera de los 43/90 re-ejecutados en T-10. Ya no la atribuye a `test_ai_security.py`/`test_ai_cost.py`. |
| M-4 — `t10-cost.md:112-116` documentaba el sobrepaso solo como llamada individual y omitía OpenCode Go | **CERRADO** | `t10-cost.md:85-102,132-147`: con `max_workers>1` puede haber hasta `max_workers` llamadas en vuelo; sobrepaso por reserva de varias a la vez (hasta `in-flight × (coste real − reserva)`); el hard stop detiene las siguientes y deja `queued` pero no recupera el exceso en vuelo; verificación en T-12 con cap real 0,25 € y techo mensual 1,00 €; fallback alternativo OpenCode Go en secret scope solo con aprobación explícita y coste registrado (plan §8.3). |

Los 4 `MENOR` quedan **CERRADOS**. No hay nuevos `MENOR`, `MAYOR` ni
`BLOQUEANTE` en el residual.

## Correcciones de la revisión previa (siguen verificadas)

| Hallazgo previo | Estado | Evidencia |
|---|---|---|
| MAYOR 1 — doble `settle` en `RunBudget` si salta una excepción tras liquidar | **CUMPLE** | `runner.py:449-476` (`settled` por intento; `settle` antes de `parse_content`/`validate_extraction`), `runner.py:504-521`; tests `test_ai_cost.py:264-317` (un worker) y `320-378` (dos workers concurrentes); 43 passed. |
| MAYOR 2 — JSON inválido/truncado perdía `usage` y no descontaba tokens/coste/reintentos | **CUMPLE** | `runner.py:334-343,461-477` (uso/coste/liquidación antes de `parse_content`); tests `test_ai_cost.py:381-430`, `433-470`, `472-529`; 43 passed. |
| MENOR a — límite 0 se comportaba como ilimitado | **CUMPLE** | `runner.py:367-381`; `test_ai_cost.py:172-180`; sondeo directo. |
| MENOR b — `hard_stop=False` cuando el cap solo cortaba un reintento | **CUMPLE** | `runner.py:566-571,866-874,894-897`; tests `test_ai_cost.py:531-587` y `589-636`; `test_ai_runner.py:458-495` conserva `month_cap_exhausted`. |
| `test_ai_docs.py`: actualización del stub `metrics --last` | **LEGÍTIMO, sin debilitar criterios** | `test_ai_docs.py:155-165` verifica el contrato real de T-09 (snapshot exit 0; `AI_METRICS_LAST` inexistente exit 3); F-19 de `t03-contract.md:52` ya lo anticipaba; los tests de convergencia y de inventario documental de RF-13 no se tocan (12 passed). |

## Criterios EARS / tarea

| Criterio | Estado | Evidencia |
|---|---|---|
| **RF-3:** instrucciones, JSON falso, delimitadores o datos personales en `description_clean` se tratan como datos; prompt delimita, sin herramientas, valida esquema y rechaza email/teléfono; no extrae nombres de contacto | **CUMPLE** | `test_ai_security.py` 19 tests en verde (inyección, delimitadores, metadatos, PII en valores/evidencia/moneda/raw, reparación junto a PII, campos extra, claves duplicadas/NaN/Infinity); `evidence/t03-security.md:9-44,105-127`; nombres propios `[NO VERIFICADO]` documentado. |
| **RF-3:** un intento de inyección no cambia esquema, modelo ni flujo | **CUMPLE** | `test_ai_security.py:24-35` (solo `system`+`user`, system prompt idéntico, 1 delimitador), `206-212` (campo extra rechazado), `223-240` (`schema["properties"] == CONTRACT_FIELDS`, `admin` fuera). |
| **RF-3 comando:** `pytest test_ai_security.py -q` | **CUMPLE** | 19 passed (incluido en los 43 combinados). |
| **RF-7:** contar tokens entrada/salida, estimar coste por descripción y por run | **CUMPLE** | `runner.py:461-473,875-901`; `cost.py:58-67,114-170`; `test_ai_cost.py:21-119,381-470`; CLI `cost` probado (0/1). |
| **RF-7:** detenerse antes de superar techo por run y techo mensual de 1 €; si la cola no cabe, procesar hasta el límite, dejar el resto en cola y registrarlo | **CUMPLE (con límite residual de llamadas en vuelo documentado)** | `cost.estimate` (`cost.py:114-170`), `RunBudget` con cap efectivo también en `cost_zero` (`runner.py:356-394,737-739,808-811`), `run_extraction` (`730-830,867-897`), `month_to_date_eur` (`cost.py:70-111`), `storage.py:658-674`, notebook celda 4; tests `test_ai_cost.py:72-180,183-261,472-636`, `test_ai_runner.py:458-495`; sondeos CLI exit 1 run/mes. |
| **RF-7:** no backfill completo | **CUMPLE** | Sin cambios de alcance/backfill en el diff. |
| **RF-7:** gasto de desarrollo/producción anotado en `docs/costs.md` | **CUMPLE** | T-10 coste 0 €: sección Spec 013 de `docs/costs.md` ("T-09..T-11: 0 €"); `t10-cost.md:4`, `evidence.md:50`. |
| **T-10:** tests adversarios de inyección, delimitadores, JSON malicioso, PII email/teléfono y campos extra | **CUMPLE** | 43 passed (19 security + 24 cost); `evidence/t03-security.md:105-127`, `t10-cost.md:45-62`. |
| **T-10:** prueba hard stop por run y por mes con `month_to_date`; `cost_zero` con cap efectivo | **CUMPLE** | `test_ai_cost.py:72-180,183-261,472-636`; `test_ai_runner.py:458-495`; `test_ai_cost.py:664-675` cableado del notebook; 43 passed. |
| **T-10:** un `degraded` no rompe gold; reconciliación con cola cuadra | **CUMPLE** | `test_ai_cost.py:638-661` (`gold.offer_ai_row` todo `None`); reconciliación `ok=true` en tests de run/budget; `runner.py:574-591`. |
| **T-10:** documentación de límites y fallback; nombres propios `[NO VERIFICADO]` | **CUMPLE** | `t10-cost.md:131-152` (límites con concurrencia, T-12, fallback `SparkAiQueryModel`/`ServingEndpointModel`, OpenCode Go con aprobación, sin Azure OpenAI); `t03-security.md:87-127`; nombres propios `[NO VERIFICADO]`. |
| **T-10:** informe de seguridad sin `BLOQUEANTE` y coste 0 € | **CUMPLE** | Este informe no contiene `BLOQUEANTE`; ejecuciones sin red/clúster/SQL; 0 €. |
| **Constitución / alcance:** solo biblioteca estándar, lógica en módulos, notebook solo coordina, sin secretos/PII, comentarios/identificadores en inglés, docs en español | **CUMPLE** | Imports nuevos solo `datetime`/`threading`; lógica en `runner.py`/`cost.py`/`storage.py`; sin secretos ni PII real en el diff (solo fixture sintético ya versionado); código en inglés, evidencia/tareas en español. |
| **Higiene de staging:** borradores de T-11 excluidos | **CUMPLE** | `verification-checklist.md` y `verifier-template.md` siguen sin trackear, fuera del diff y con `git diff --cached` vacío; no referenciados por T-10. |

## Hallazgos

- **BLOQUEANTE:** ninguno.
- **MAYOR:** ninguno.
- **MENOR abiertos:** ninguno. Los 4 `MENOR` iniciales (M-1 a M-4) están **CERRADOS** con la evidencia de la tabla anterior.
- `INFO` — `databricks_notebooks/tests/test_ai_docs.py:155-165` — la primera llamada a `metrics --last` no aísla `AI_METRICS_LAST` y depende del snapshot versionado `evidence/t09-last-run.json`; pasa en entorno limpio y en el repo actual, pero un `AI_METRICS_LAST` heredado del host podría hacerla fallar. No bloquea T-10.
- `INFO` — el escaneo del diff no encuentra PAT/SAS/tokens/API keys ni PII real; solo el fixture sintético de email ya versionado y datos sintéticos de evidencia.
- `INFO` — `git diff --check HEAD` solo emite avisos de conversión LF→CRLF; sin errores reales.
- `INFO` — `test_ai_docs.py` actualizado al contrato real de T-09 (F-19): legítimo y no debilita RF-13.

## No verificado y riesgos

- `[NO VERIFICADO]` `databricks bundle validate -t dev --profile vs_code`: requiere CLI autenticada/red; no ejecutado por el verificador. La evidencia del implementador (`t10-cost.md:124-126`) lo declara `Validation OK!` de la implementación inicial; T-10 no toca `resources/elt.job.yml` y el residual no toca el bundle. Se confirma en T-12/deploy.
- `[NO VERIFICADO]` factura real y tokens reales de `ai_query`: `SparkAiQueryModel` estima tokens por longitud (`t10-cost.md:139-140`); factura real pendiente hasta T-12.
- `[NO VERIFICADO]` comportamiento real en Delta de `storage.month_to_date_cost` (`row.asDict(recursive=True)`, tipos `DOUBLE`/`TIMESTAMP`, tabla ausente→0.0) y del hard stop mensual con datos reales de `ops.ai_extraction_runs`; el test usa Spark falso. Riesgo residual: `cost._as_utc` (`cost.py:70-84`) trata como UTC un `TIMESTAMP` naive de Spark; si la sesión usara otra zona horaria, un run cerca del cambio de mes podría clasificarse en otro mes. Confirmar en T-12.
- `[NO VERIFICADO]` resistencia semántica total del LLM a prompt injection y detección de nombres propios: documentado en `t03-security.md:120-125` y `t10-cost.md:149-152`; cubierto por revisión humana (T-09/T-12).
- `[NO VERIFICADO]` sobrepaso real del techo por variabilidad de uso por llamada y concurrencia: reserva media 5185/709 tokens (~0,0034 €); con hasta `max_workers` llamadas en vuelo el exceso puede afectar a varias a la vez (documentado en `t10-cost.md:132-140`); verificar en T-12 con cap real 0,25 € y techo mensual 1,00 €.
- `[NO VERIFICADO]` suite completa `databricks_notebooks/tests`: fuera del alcance de la tarea; solo se ejecutaron los tests aplicables indicados.

## Veredicto final

**APTA (0 BLOQUEANTE, 0 MAYOR, 0 MENOR abiertos).** T-10 cumple RF-3 y RF-7 y el contrato de tarea; las correcciones de la revisión previa siguen verificadas y los 4 `MENOR` de la verificación inicial quedan **CERRADOS** con tests en verde (43 + 47 = 90 passed; `test_ai_docs.py` 12 passed; `convergence --check` 14/14, exit 0; `git diff --check` exit 0). No procede devolver a `implementer`. Para el commit de T-10, hacer staging selectivo y excluir los borradores de T-11 `verification-checklist.md` y `verifier-template.md`.