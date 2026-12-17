# T-02 — Re-puntuación offline de `v4/70b` tras corregir `ai_usage`

> **Fecha:** 2026-12-14. Sin red, sin llamadas reales y sin tocar las etiquetas
> locales. Re-puntuación de las respuestas crudas ya guardadas del bake-off
> (`v4/70b`, 90 ofertas `dev`) con la normalización corregida de `ai_usage`.
> Solo agregados: sin descripciones, títulos, empresas, evidencias literales ni
> PII. `thresholds_v1.json` no cambia.

## Comando

```powershell
python specs/013-Governed-AI-Extraction/evidence/rescore_bakeoff.py `
  --prompt v4 --model 70b
```

- **Entrada:** respuestas crudas locales
  `...-local-data\t02-bakeoff-full\runs\v4__70b__*.json` (90 ficheros `ok`) y
  etiquetas locales `t02-labels-dev.jsonl` (90 `dev`), ambas fuera del
  repositorio.
- **Reconstrucción:** `rescore_bakeoff.py` lee el contenido de la respuesta y
  reutiliza el `usage` guardado (tokens, modelo, latencia) para construir las
  predicciones; evalúa con `ai_extraction.eval.evaluate` sobre `dev` y
  `databricks_notebooks/ai_extraction/thresholds_v1.json`.
- **Predicciones:** 90/90 emparejadas, 0 ausentes, 0 ficheros con estado de
  error. El informe local completo queda en
  `...-local-data\t02-bakeoff-full\rescore-v4-70b.json`.

## Corrección aplicada

En `normalize.py`, si `ai_usage.type` normalizado es `unknown` y
`ai_usage.uses is False`, `uses` se normaliza a `None`. El canónico para IA no
mencionada es `uses=null`, `type="unknown"`, `e=null`, `r` no vacío; `uses=false`
solo se mantiene con `type="none"` (ausencia explícita de IA) y `uses=true` con
`build`/`use`/`govern`.

- **Antes:** las 30 respuestas `v4/70b` con `uses=false`, `type="unknown"` se
  trataban como valor no abstenido; el validador les exigía evidencia
  (`missing_evidence`) y las contaba como valores inválidos.
- **Después:** esas 30 se tratan como abstención (`uses=null`), sin exigir
  evidencia; los valores extraídos bajan de 1014 a 984, los inválidos de 73 a
  43 y los aceptados se mantienen en 939.
- La exactitud de `ai_usage` no cambia porque las etiquetas silver tienen
  `uses=null` y `eval` solo compara `type` cuando `uses` esperado es `null`; el
  tipo predicho ya era `unknown`. La mejora se concentra en evidencia y
  alucinación.

## Métricas antes / después (`v4/70b`, 90 `dev`)

La columna **Antes** es la de `evidence/t02-metrics.json` (bake-off oficial);
se reprodujo con la normalización anterior (mismos 1014 valores y 73 inválidos).
La columna **Después** es la re-puntuación offline con el código corregido.

| Métrica | Antes | Después | Cambio |
|---|---:|---:|---:|
| Schema válido | 97.8 % | 97.8 % | 0.0 pp |
| Evidencia válida | 92.8 % | **95.6 %** | +2.8 pp |
| Alucinación | 7.2 % | **4.4 %** | −2.8 pp |
| Skills F1 | 28.0 % | 28.0 % | 0.0 pp |
| Skills must-have F1 | 26.6 % | 26.6 % | 0.0 pp |
| Seniority exactitud | 65.6 % | 65.6 % | 0.0 pp |
| Years ±1 año | 95.7 % | 95.7 % | 0.0 pp |
| Education exactitud | 83.3 % | 83.3 % | 0.0 pp |
| Contract exactitud | 50.0 % | 50.0 % | 0.0 pp |
| AI usage exactitud | 76.7 % | 76.7 % | 0.0 pp |
| Salary exactitud | 94.4 % | 94.4 % | 0.0 pp |
| Languages F1 | 50.0 % | 50.0 % | 0.0 pp |
| Benefits F1 | 57.5 % | 57.5 % | 0.0 pp |
| Cobertura | 97.8 % | 97.8 % | 0.0 pp |
| Abstención | 0.0 % | 0.0 % | 0.0 pp |

Valores extraídos: **1014 → 984**; valores con evidencia inválida: **73 → 43**;
valores aceptados: **939 → 939**. Latencia p50/p95 (12711 / 61208 ms) y coste
medido (2.9615 €/1.000; 0.266534 € en 90 llamadas) no cambian.

Cifras exactas medidas: `evidence_valid_rate = 941/984 = 0.9563008130081301`;
`hallucination_rate = 43/984 = 0.04369918699186992`.

## ¿Cumple los umbrales?

**No.** `passed=false`; sigue sin cumplir **10** umbrales provisionales:
schema 97.8 % (<99), evidencia 95.6 % (<98), alucinación 4.4 % (>2), skills F1
28.0 % (<80), must F1 26.6 % (<75), seniority 65.6 % (<85), education 83.3 %
(<85), languages 50.0 % (<80), benefits 57.5 % (<75) y ai_usage 76.7 % (<85).
Cumple years ±1 95.7 % (≥80), salary 94.4 % (≥90) y cobertura 97.8 % (≥70);
`contract` no tiene umbral. La corrección acerca evidencia y alucinación, pero
no convierte a `v4/70b` en ganador ni justifica congelar el contrato.

## Límites

- Sin red y sin llamadas: no se ha re-ejecutado el bake-off; solo se re-puntuaron
  las respuestas crudas existentes.
- Las etiquetas son silver (DeepSeek V4 Pro), no gold humano; mide concordancia
  con el etiquetador.
- Las 2 respuestas con JSON inválido que reducen `schema_valid_rate` a 97.8 %
  siguen siendo inválidas; no se reintentaron.
- El coste es el estimado con `usage` y precios de lista; la factura real de
  Databricks sigue `[NO VERIFICADO]`.
- No se han re-etiquetado las 150 ofertas silver (las 90 `dev` y las 60 `test`
  ya usaban `uses=null`; revalidadas 150/150 `ok`, sin PII, sin cambios).
- Sin descripciones, títulos, empresas, evidencias literales ni PII.
