# T-02 — Plan del bake-off

> Diseño de la comparación de prompts y modelos sobre el split `dev` (90
> ofertas). El objetivo es elegir la combinación con mejor coste-calidad que
> cumpla `thresholds_v1.json`; `test` (60) solo se usa para el informe final.

## Variantes de prompt

| ID | Descripción | Coste relative |
|---|---|---|
| A | Cero ejemplos: system con reglas + JSON Schema estricto; user con `<job_description>` | Bajo |
| B | Un ejemplo español y otro inglés (few-shot), mismo schema | Medio (más tokens) |
| C | Como A, pero pidiendo "extrae y verifica la evidencia antes de responder"; salida solo JSON | Bajo-medio |

Todas usan `temperature=0`, `max_tokens=1200`, `response_format` JSON Schema
`strict: true`, `failOnError=false` y `reasoning_effort=low` si `ai_query` lo
admite. La diferencia es el prompt, no el contrato.

## Modelos

| Modelo | Rol | Precio (USD/M) |
|---|---|---|
| `databricks-gpt-oss-20b` | Primario; coste | 0,07 / 0,30 |
| `databricks-meta-llama-3-3-70b-instruct` | Referencia de calidad | 0,50 / 1,50 |
| `databricks-gpt-oss-120b` | Opcional; se truncó a 1.200 tokens | 0,15 / 0,60 |

No se usa DeepSeek (no está en el workspace) ni Azure OpenAI (no aprobado). La
clave de OpenCode Go solo entra si GPT-OSS-20B y Llama 3.3 70B no cumplen y la
persona lo aprueba.

## Muestra y ejecución

1. **Piloto:** 10 ofertas `dev` etiquetadas (draft o humanas) para validar el
   harness, el parser y las métricas. Las etiquetas conservan
   `description_clean`; sin ella `eval` no mide evidencia/alucinación y falla o
   las marca `[NO VERIFICADO]`. No decide nada.
2. **Bake-off:** 90 `dev` × 3 prompts × 2 modelos = 540 llamadas. Si el coste
   estimado supera 1 €, se recorta a 2 prompts o a 45 ofertas y se documenta.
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

`databricks_notebooks/ai_extraction/thresholds_v1.json` contiene los mínimos;
`eval` falla si cualquiera no se cumple. Los umbrales definitivos se aprueban en T-02 tras ver el bake-off; los
provisionales están en el plan §5.3.

## Decisión

1. Eliminar combinaciones con validez de esquema < 99 % o evidencia < 98 %.
2. Entre las que cumplan el resto de umbrales, elegir la de menor coste.
3. Si GPT-OSS-20B no cumple y Llama 3.3 70B sí, se escala a Llama 3.3 70B y se
   reestima el cupo mensual (probablemente ~€8,8/mes a 1.000/semana, fuera del
   techo); en ese caso se para y se pide decisión antes de producción.
4. Si ninguno cumple, no se maquilla: se documenta y se decide entre reducir
   alcance/volumen (con aprobación) o usar OpenCode Go (con aprobación).

## Coste estimado del bake-off

- GPT-OSS-20B: 270 llamadas × (2.300 in × 0,07 + 700 out × 0,30) / 1M ≈ 0,10 €.
- Llama 3.3 70B: 270 llamadas × (2.300 in × 0,50 + 500 out × 1,50) / 1M ≈ 0,51 €.
- Total ≈ 0,61 €, dentro de los 1–2 € presupuestados. El piloto añade céntimos.

## Riesgos

- **Etiquetas draft:** si el gold set se pre-etiqueta con un modelo, la
  evaluación es provisional. Se marca `draft=true` y la decisión final espera
  revisión humana; el bake-off solo valida el harness.
- **Circularidad:** no se etiqueta con el mismo modelo que se evalúa; si se
  pre-etiqueta, se usa un modelo distinto y se documenta.
- **Sobreajuste:** `test` no se toca hasta congelar la combinación.
- **Coste:** si el piloto revela más tokens de los medidos, se recorta la muestra
  antes de gastar.
