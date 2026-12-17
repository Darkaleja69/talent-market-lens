# T-02 — Plan del bake-off

> **Actualización T-02a (2026-12-13):** el gold set se etiqueta con **DeepSeek V4
> Pro** vía OpenCode Go (`variant=high`, `labeler="model:deepseek-v4-pro"`,
> `draft=true`), no con etiquetas humanas. Los modelos evaluados son los de
> Databricks: `databricks-gpt-oss-20b` y `databricks-meta-llama-3-3-70b-instruct`.
> El etiquetador no es candidato y ninguno de los modelos evaluados generó las
> etiquetas. GPT-OSS-120B no entra por truncamiento a 1.200 tokens, no por
> circularidad. Ver `t02-silver-labels.md`.
>
> Diseño de la comparación sobre el split `dev` (90 ofertas). El objetivo es
> elegir la combinación con mejor coste-calidad que cumpla los umbrales
> **provisionales** de `thresholds_v1.json`; los absolutos quedan
> `[NO VERIFICADO]` hasta el spot-check humano de 12 y T-12. `test` (60) solo se
> usa para el informe final.
>
> **Nota histórica (actualizada 2026-12-15):** este documento conserva el diseño
> y los umbrales iniciales del bake-off. La decisión final (aprobación explícita
> de la persona, 2026-12-15) congela `prompt_v5`/`schema_v1`/`llama-3.3-70b`
> con `MAX_TOKENS=4000` y recalibra los umbrales provisionales; ver
> `t02-thresholds.md` y `plan.md` §5.3. Las menciones a `prompt_v1` y a los
> umbrales iniciales son históricas del bake-off.

## Prompts candidatos

| ID | Descripción | Coste relativo |
|---|---|---|
| `prompt_v1` | Base: system con reglas + JSON Schema estricto; user con `<job_description>`; cero ejemplos | Bajo |
| `prompt_v4` | `prompt_v1` + anexo mínimo del piloto: evidencia solo de la descripción, `r` completo, años = experiencia, beneficios explícitos, contrato sin inferir de la modalidad, `ai_usage` definido y límite de 120 caracteres | Bajo-medio |

`v2` y `v3` se descartan por el piloto; `v4` (v1 + anexo mínimo) sigue siendo
candidato en el bake-off de 90. El piloto de 3 ofertas no decide; el bake-off sí.

Todos usan `temperature=0`, `max_tokens=1200`, `response_format` JSON Schema
`strict: true`, `failOnError=false` y `reasoning_effort=low` si `ai_query` lo
admite. La diferencia es el prompt, no el contrato.

## Modelos

| Modelo | Rol | Precio (USD/M) |
|---|---|---|
| `databricks-gpt-oss-20b` | Primario; coste | 0,07 / 0,30 |
| `databricks-meta-llama-3-3-70b-instruct` | Referencia de calidad | 0,50 / 1,50 |
| `databricks-gpt-oss-120b` | No evaluado; se truncó a 1.200 tokens | 0,15 / 0,60 |

DeepSeek no está en el workspace de Databricks: se usa **solo como etiquetador
silver** a través de OpenCode Go, nunca como modelo evaluado. Azure OpenAI no
está aprobado. La clave de OpenCode Go como **fallback de producción** solo entra
si GPT-OSS-20B y Llama 3.3 70B no cumplen y la persona lo aprueba.

## Muestra y ejecución

1. **Piloto:** 3 ofertas `dev` con etiquetas silver para validar el harness, el
   parser y las métricas. Las etiquetas conservan `description_clean`; sin ella
   `eval` no mide evidencia/alucinación y falla o las marca `[NO VERIFICADO]`.
   No decide prompt ni modelo.
2. **Bake-off:** 90 `dev` × 2 prompts (`prompt_v1`, `prompt_v4`) × 2 modelos =
   **360 llamadas**. Si el coste estimado supera 1 €, se recorta la muestra y se
   documenta.
3. **Test:** una sola pasada de la combinación elegida sobre 60 `test`, después
   de congelar `prompt_v1`, `schema_v1` y `model_v1`. No se usa para elegir.
4. **Evidencia:** `t02-bakeoff.md` con la tabla por combinación y la decisión;
   `t02-metrics.json` con las métricas crudas.

## Métricas

Las define `databricks_notebooks/ai_extraction/eval.py`:

- Validez de esquema: JSON parsea y cumple el schema.
- Validez de evidencia: cada valor no nulo tiene evidencia subcadena de la
  descripción, ≤120 caracteres.
- Alucinación: valores sin evidencia válida / valores extraídos.
- Skills: P/R/F1 por conjunto, y must-have F1.
- Seniority, education, contract y AI usage: exactitud.
- Years: exactitud o ±1 año.
- Languages y benefits: F1 por conjunto (nombre+nivel / nombre).
- Salary: exactitud de `mentioned`, y min/max/currency/period si aplica.
- Cobertura: ofertas con ≥1 campo no nulo.
- Abstención: campos `null`/`unknown` con motivo / campos totales.
- Latencia p50/p95 y coste por 1.000 ofertas.

`databricks_notebooks/ai_extraction/thresholds_v1.json` contiene los mínimos
**provisionales**; `eval` falla si cualquiera no se cumple. Los umbrales
absolutos se confirman con el spot-check humano de 12 y T-12 y hasta entonces
quedan `[NO VERIFICADO]`.

## Decisión

1. Eliminar combinaciones con validez de esquema < 99 % o evidencia < 98 %.
2. Entre las que cumplan el resto de umbrales provisionales, elegir la de menor
   coste.
3. Si GPT-OSS-20B no cumple y Llama 3.3 70B sí, se escala a Llama 3.3 70B y se
   reestima el cupo mensual (probablemente ~€8,8/mes a 1.000/semana, fuera del
   techo); en ese caso se para y se pide decisión antes de producción.
4. Si ninguno cumple, no se maquilla: se documenta y se decide entre reducir
   alcance/volumen (con aprobación) o usar OpenCode Go (con aprobación).

## Coste estimado del bake-off

- GPT-OSS-20B: 180 llamadas × (2.300 in × 0,07 + 700 out × 0,30) / 1M ≈ 0,07 USD
  (≈ 0,06 €).
- Llama 3.3 70B: 180 llamadas × (2.300 in × 0,50 + 500 out × 1,50) / 1M ≈ 0,34 USD
  (≈ 0,32 €).
- **Estimación inicial (plan):** total ≈ 0,41 USD (≈ 0,38 €, redondeado
  **~0,4 €**). El piloto añade céntimos.
- **Estimación vigente (medición T-02b):** el smoke real de 4 llamadas proyecta
  **~0,65–0,68 €** para las 360; se adopta **~0,68 €** como estimación
  conservadora. Rangos medidos: 20B **0,57–0,59 €/1.000**; 70B
  **2,93–3,15 €/1.000**. Con las etiquetas (≈1,72 €), el total de T-02 sería
  ≈2,40 €, dentro del techo ampliado a **2,5 €** (aprobación explícita
  2026-12-14). Se revisa antes de lanzar el bake-off completo.

## Riesgos

- **Etiquetas silver:** el gold set se etiqueta con un modelo fuerte, no con
  humanos. Se marca `draft=true`; la persona revisa 12 ofertas estratificadas y
  hasta entonces la calidad absoluta y los umbrales absolutos quedan
  `[NO VERIFICADO]`. El bake-off solo valida el harness y la comparación.
- **Circularidad:** el etiquetador es DeepSeek V4 Pro y no es un modelo
  evaluado; ninguno de los modelos evaluados (GPT-OSS-20B, Llama 3.3 70B) generó
  las etiquetas. GPT-OSS-120B queda fuera por truncamiento a 1.200 tokens.
- **Sobreajuste:** `test` no se toca hasta congelar la combinación.
- **Coste:** si el piloto revela más tokens de los medidos, se recorta la muestra
  antes de gastar.
