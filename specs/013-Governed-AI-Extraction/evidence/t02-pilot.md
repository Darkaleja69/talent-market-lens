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
| `skills_must_f1` | 0.696 | Debe mejorar con prompt v2. |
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

## Acciones para T-02

1. **Prompt v2:** `r` obligatorio en cada `unknown`/`null`; evidencia exacta del
   bloque de descripción (nunca título/metadata); no inferir contrato por
   modalidad; beneficios solo si son perks explícitos; `ai_usage.uses` booleano
   y `type` con definiciones; educación con regla de mínimo/ambiguo.
2. **Eval:** `coverage` = filas con al menos un valor aceptado;
   `evidence_valid_rate` = valores con evidencia válida / valores extraídos;
   mantener `hallucination_rate` a nivel de valor. Tests con una predicción
   parcialmente inválida.
3. **Re-pilot:** 3 ofertas con prompt v2 y el eval corregido; comparar F1,
   evidencia, cobertura y coste. Si mejora, pasar a 90 `dev`.
4. **Etiquetas draft:** revisar `seniority` (solo título), educación
   “bachelor's or master's” y beneficios; anotar la ambigüedad. La decisión
   final sigue siendo humana.

## Coste

- 3 llamadas, ~11.500 tokens totales, céntimos. Sin clúster ni SQL.
