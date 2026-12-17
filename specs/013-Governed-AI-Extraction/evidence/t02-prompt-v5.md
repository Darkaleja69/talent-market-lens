# T-02 — Prompt candidato v5

> **Fecha:** 2026-12-14. Rama `spec/013-governed-ai-extraction`.
> **Estado (histórico, 2026-12-14):** candidato, **no activo**. `PROMPT_VERSION`
> sigue en `v1`, `PROMPT_PATH` en `prompt_v1.md` y `MODEL` en `gpt-oss-20b`; la
> elección es de T-02. `schema_version: v1`.
> **Actualización 2026-12-15 (aprobación explícita):** `prompt_v5` queda
> congelado como prompt activo con `schema_v1` y `llama-3.3-70b`
> (`MAX_TOKENS=4000`); ver `t02-thresholds.md`.
> **Coste:** 0 €. Sin llamadas reales, sin red y sin Spark.

## Motivo

El bake-off completo de `v4/70b` (ver `t02-bakeoff.md` y
`t02-bakeoff-rescore-v4.md`) deja tres huecos claros:

- **Abstención de `ai_usage`:** las respuestas usaban `uses=false` con
  `type="unknown"`, que el validador anterior contaba como valor sin evidencia;
  el canónico es `uses=null`, `type="unknown"`, `e=null`, `r="not mentioned"`.
- **Recall de skills:** el modelo extrae ~4.7–5.3 skills frente a ~16.2
  esperadas; gran parte del F1 bajo (28.0 %) es recall, no precisión.
- **Evidencia y truncamiento:** `max_tokens=1200` truncó 2 respuestas de
  `v4/70b`, y las evidencias deben ser citas exactas ≤120 caracteres; se añaden
  reglas explícitas de cita y autocomprobación final.

## Cambios respecto a v4

`prompt_v5.md` parte de `prompt_v4.md`: cabecera `prompt_version: v5`,
`schema_version: v1`, reglas 1–17 idénticas (incluida la regla 17 de contrato:
solo lo declarado, sin inferir de full-time/hybrid, `permanent`/`indefinido`
solo con evidencia y `unknown` si no se dice) y USER idéntico.

| Regla | Cambio |
|---|---|
| 18 | `ai_usage`: si la IA se menciona, `uses=true` con `build`/`use`/`govern`; si no se menciona, `uses=null`, `type="unknown"`, `e=null`, `r="not mentioned"`; `uses=false` solo con `type="none"` y mención explícita de que no hay IA. |
| 21 | **Skills exhaustivas:** listar TODAS las skills técnicas, herramientas, lenguajes, frameworks, plataformas, librerías, métodos y prácticas de datos mencionadas explícitamente en cualquier parte de la descripción (requisitos, responsabilidades, nice-to-have), no solo las principales; una entrada por skill distinta; nombres canónicos del catálogo si se conocen; `must` según la regla 8; excluir soft skills; cada item con `e` exacta ≤120 caracteres. |
| 22 | **Evidencia reforzada:** cada `e` debe ser una cita literal exacta de la descripción ≤120 caracteres; en listas, citar el fragmento exacto que contiene el nombre de la skill; si no hay cita exacta que sostenga el valor, abstenerse de ese item/valor. |
| 23 | **Autocomprobación final:** todas las `e` son subcadenas exactas ≤120; todo bloque no abstendido tiene `e`; todo bloque `null`/`unknown` (y subcampos unknown de `contract`, `salary_mentioned` o `ai_usage`) tiene `r`; los arrays no llevan `r`; no hay campos extra. |

## Integración

- `contract.PROMPT_CANDIDATES["v5"] = PACKAGE_DIR / "prompt_v5.md"`;
  `load_candidate("v5")` valida `prompt_version: v5` y `schema_version: v1`.
- `bakeoff.PROMPT_CHOICES = ("v1", "v4", "v5", "both")` y
  `resolve_prompts("v5") == ["v5"]`; `both` mantiene su significado histórico
  `v1` + `v4`.
- `run_bakeoff.py` acepta `--max-tokens` (default 1200) y lo pasa a
  `bakeoff.request_body(..., max_tokens=...)`; el valor se guarda en `meta` y en
  `metrics.json`. No cambia la semántica de fallback/429/reintentos.
- Tests nuevos en `test_ai_contract.py`, `test_ai_bakeoff.py`,
  `test_ai_validation.py` y `test_ai_labeling.py`.

## Límites

- **Calidad de v5:** `[NO VERIFICADO]` hasta un bake-off real con aprobación de
  gasto; aquí no se llama al modelo ni se modifica el presupuesto de T-02.
- **Prompt activo:** v1. `contract.py` no activa v5.
- **Umbrales:** `thresholds_v1.json` no cambia.
- Sin descripciones, títulos, empresas, evidencias literales ni PII.
