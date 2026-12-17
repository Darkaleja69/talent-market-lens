# T-02 — Piloto de 3 ofertas (2026-12-13)

> Primer piloto end-to-end del contrato v1 con **GPT-OSS-20B**, structured
> outputs (`response_format` JSON Schema estricto) y `reasoning_effort=low`.
> Etiquetas **draft** del orquestador (`labeler=assistant-draft`), no humanas.
> El piloto valida el harness; no decide umbrales finales.

## Setup

- 3 ofertas `dev` de LinkedIn, 2.030–2.360 caracteres, inglés.
- Llamadas REST directas (el CLI de Databricks rechaza `response_format`).
- Tokens por llamada: 3.632, 3.914 y 3.926; latencia 3,1–5,5 s.
- Predicciones validadas con `ai_extraction.validate` y evaluadas con
  `ai_extraction.eval` y un `pilot-thresholds.json` de 3 muestras.

## Métricas baseline (antes de corregir prompt/eval)

| Métrica | Valor | Lectura |
|---|---:|---|
| `schema_valid_rate` | 1.00 | El modelo cumple el JSON Schema. |
| `evidence_valid_rate` (fila) | 0.00 | Ninguna fila queda 100 % limpia; el motivo suele ser `r` ausente. |
| `hallucination_rate` | 0.149 | 14,9 % de valores aceptados sin evidencia válida. |
| `skills_f1` | 0.754 | Base razonable; el modelo añade sinónimos y variantes. |
| `skills_must_f1` | 0.696 | Debe mejorar en el bake-off (v1/v4). |
| `coverage` (fila) | 0.00 | El `eval` solo cuenta filas `status=ok`; una abstención sin `r` invalida la fila. |
| `education_accuracy` | 0.00 | Etiqueta draft `bachelor` vs modelo `unknown` en “bachelor's or master's”. |
| `ai_usage_accuracy` | 0.00 | El modelo duda (`uses=null`/`unknown`) en roles claramente GenAI. |

## Hallazgos

1. **`r` ausente en abreviaciones.** El modelo devuelve `r=null` en
   `seniority/years/education/contract/ai_usage/salary` cuando no hay dato; el
   validador exige motivo. Es un fallo de prompt, no de esquema. Todas las filas
   quedan `invalid` por este motivo.
2. **Evidencia desde el título.** En una oferta el modelo cita “Senior Software
   Engineer” (título, no descripción) para `seniority`; el validador lo rechaza.
   El prompt debe exigir cita exacta del bloque `<job_description>` y, si el
   seniority solo está en el título, abstenerse con motivo.
3. **Sobre-extracción de beneficios.** “Work-life balance” → `flexible_hours` y
   “competitive daily rate” → `paid_leave`; “Hybrid working” →
   `remote_allowance`. El prompt debe limitar beneficios a perks explícitos.
4. **Sobre-extracción de contrato.** “Hybrid working” → `permanent/full_time`.
   El prompt debe usar `unknown` con motivo si el tipo/jornada no se declara.
5. **`ai_usage` ambiguo.** En un rol que construye RAG/LLM el modelo devuelve
   `uses=null`/`type=none`; en un rol con afinidad ML devuelve `unknown`. El
   prompt debe definir `build/use/govern` con ejemplos y exigir `uses` booleano.
6. **Educación ambigua.** “bachelor's or master's degree” no es un nivel único;
   el modelo elige `unknown`. La guía debe fijar la regla (mínimo `bachelor` o
   `unknown`) y la etiqueta draft debe aplicarla.
7. **Métricas del eval demasiado estrictas.** `coverage` cuenta solo filas
   `status=ok` (debería contar filas con al menos un valor aceptado) y
   `evidence_valid_rate` es a nivel de fila (debería ser a nivel de valor:
   valores con evidencia válida / valores extraídos). Con 1 fallo por fila, el
   piloto da 0 % aunque haya 12–19 valores válidos.

## Comparación sin reparación (histórico; el eval actual siempre repara)

| Métrica | v1 | v2 | v3 | v4 |
|---|---:|---:|---:|---:|
| `schema_valid_rate` | **1.000** | 0.667 | 0.333 | 0.333 |
| `evidence_valid_rate` (valor) | 0.851 | 0.917 | 1.000* | 0.933 |
| `hallucination_rate` | 0.149 | 0.083 | 0.000* | 0.067 |
| `skills_f1` | **0.754** | 0.391 | 0.308 | 0.316 |
| `skills_must_f1` | **0.696** | 0.474 | 0.083 | 0.387 |
| `coverage` | **1.000** | 0.667 | 0.333 | 0.333 |
| Tokens por llamada | 3.6–3.9k | 4.6–5.1k | 4.8–5.4k | 4.2–4.8k |

\* Sin reparación, v3 solo tiene 1/3 predicciones válidas; las métricas de
evidencia/alucinación se calculan sobre esa fila y no son comparables. v3
devolvió un JSON no objeto en una oferta. v4 (v1 + anexo) tampoco supera a v1
sin reparación: el modelo sigue devolviendo evidencias >120 en 2/3 filas.

## Comparación con reparación de evidencia

| Métrica | v1 | v2 | v3 | v4 |
|---|---:|---:|---:|---:|
| `schema_valid_rate` | **1.000** | 1.000 | 0.667 | 0.667 |
| `evidence_valid_rate` (valor) | 0.957 | 0.925 | **1.000** | 0.933 |
| `hallucination_rate` | 0.043 | 0.075 | **0.000** | 0.067 |
| `skills_f1` | **0.754** | 0.593 | 0.583 | 0.609 |
| `skills_must_f1` | **0.696** | 0.537 | 0.160 | 0.529 |
| `coverage` | **1.000** | 1.000 | 0.667 | 0.667 |

La reparación sustituye evidencias largas o parafraseadas por una ventana exacta
≤120 que contiene el valor, solo si el valor aparece en la descripción. No usa
el título, no rellena `r` y no inventa; la ventana se re-escanea para PII. Con
reparación, v1 es el mejor en skills, must y cobertura; v2 se acerca en
evidencia; v3/v4 siguen peor en esquema y must. Los 2 valores de v1 que aún
fallan son candidatos a evidencia solo de título o etiquetas draft.

## Decisión del piloto

- **v1 + reparación de evidencia es el mejor candidato del piloto:** schema 1.0,
  evidencia 0.957, alucinación 0.043, skills F1 0.754, must 0.696, cobertura
  1.0. Está cerca de los umbrales de evidencia/alucinación sin tocar el prompt.
- v2/v3 no superan a v1 en el piloto; **v4 (v1 + anexo mínimo) sigue
  candidato** y se decide en el bake-off de 90. Las reescrituras largas degradan
  JSON y skills.
- La reparación determinista (longitud + paráfrasis) se queda; no cambia el
  prompt activo ni rellena `r` por defecto. El prompt activo sigue siendo v1
  hasta el bake-off.
- La elección final de prompt/modelo/umbrales requiere las 90 etiquetas
  **silver** de `dev` (T-02a, no gold humano; ver `t02-silver-labels.md`); el
  piloto de 3 ofertas no es suficiente. Con el gold silver se decidirá si v1 o
  v4 basta o si hace falta un ajuste de esquema (`r` no nulo) o un modelo más
  caro.

Lectura: v2 mejora evidencia/alucinación y los motivos `r`, pero **pierde
esquema y skills**. La causa principal es que v2 extrae solo la línea
“Mandatory Skills” y no recorre toda la descripción; además una fila queda
schema-invalid por evidencias de más de 120 caracteres, y confunde años de
experiencia con duración del contrato. v2 no es el ganador; por eso el candidato
es **v4** (v1 + anexo mínimo), no v3.

## Acciones para T-02

1. **Prompt v4 (v1 + anexo mínimo):** conservar las instrucciones de skills de
   v1 (funcionan) y añadir solo: evidencia únicamente del bloque de descripción
   (nunca título/metadata), `r` también en `contract.schedule`/`salary.period`/
   `ai_usage.uses`, años = experiencia (no duración del contrato), beneficios
   solo perks explícitos, contrato sin inferir de la modalidad, `ai_usage`
   `build/use/govern/none`, y límite de 120 caracteres/~20 palabras. No
   reescribir el resto: v2/v3 demuestran que las reescrituras largas degradan
   JSON y skills.
2. **Eval:** `coverage` = filas con al menos un valor aceptado;
   `evidence_valid_rate` = valores con evidencia válida / valores extraídos;
   mantener `hallucination_rate` a nivel de valor. Tests con una predicción
   parcialmente inválida.
3. **Re-pilot:** 3 ofertas con `prompt_v4` (v1 + anexo mínimo) y el eval
   corregido; comparar F1, evidencia, cobertura y coste. Si mejora, pasar a 90
   `dev`. El piloto de 3 no decide prompt ni modelo.
4. **Etiquetas:** el gold set es **silver** (DeepSeek V4 Pro vía OpenCode Go,
   `draft=true`), no humano; la persona hará un spot-check de 12 ofertas.
   Revisar `seniority` (solo título), educación “bachelor's or master's” y
   beneficios; la calidad absoluta queda `[NO VERIFICADO]` hasta el spot-check y
   T-12.

## Coste

- 3 llamadas, ~11.500 tokens totales, céntimos. Sin clúster ni SQL.
