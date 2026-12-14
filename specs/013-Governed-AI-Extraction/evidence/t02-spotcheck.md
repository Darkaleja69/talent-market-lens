# T-02 — Spot-check humano de las etiquetas silver

> Estado (2026-12-14): **spot-check humano cerrado**. De los **120 bloques**
> revisados (10 bloques × 12 ofertas `dev`), **117 están OK** y **3 marcados
> `Revisar`** (**2,5 %**): **2 correcciones** aplicadas en las etiquetas locales
> y **1 confirmación** sin cambio. Las 150 etiquetas siguen validadas y fuera del
> repositorio. El bake-off completo 2×2 se ejecutó el 2026-12-14 (343/360
> `ok`, 17 errores; ninguna combinación cumple los umbrales; pendiente de
> decisión humana; ver `t02-bakeoff.md`).

## Contexto

- **Fecha:** 2026-12-14.
- **Muestra:** 12 ofertas del split `dev` seleccionadas con el visor local
  (`...-local-data\t02-spotcheck.html`, no versionado), semilla `20261213`.
  La selección es determinista y estratificada por `source` (LinkedIn/Multi-site),
  idioma, longitud, salario mencionado, señal de IA y `seniority`; en `dev` no hay
  `language=es` ni `seniority=Executive`, como documenta el visor.
- **Bloques revisados:** 10 campos por oferta × 12 ofertas = **120 bloques**
  (`seniority`, `years`, `education`, `certifications`, `languages`, `skills`,
  `benefits`, `contract`, `ai_usage`, `salary_mentioned`).
- **Revisión original:** el JSON de revisión humana
  `C:\Users\aleja\Downloads\t02-spotcheck-review.json` es local y **no se
  versiona**. Este documento solo resume `sample_id`, campo, estado, nota humana
  y acción aplicada, sin descripciones, títulos, empresas, PII ni evidencias
  literales.

## Resumen

| Bloques | Cantidad | Porcentaje |
|---|---:|---:|
| `OK` | 117 | 97,5 % |
| `Revisar` | 3 | 2,5 % |
| **Total** | **120** | **100 %** |

De los 3 bloques marcados `Revisar`: **2 correcciones** y **1 confirmación**.

## Bloques marcados `Revisar`

| `sample_id` | Campo | Estado humano | Nota humana | Acción aplicada |
|---|---|---|---|---|
| `linkedin-4454649500` | `seniority` | `Revisar` | `mid-senior` | **Corrección aplicada** en la etiqueta local: `seniority` `Mid-Senior`, confianza `low`, se conserva la evidencia previa (exacta y sin PII), `r=null`. |
| `linkedin-4468148458` | `seniority` | `Revisar` | `4-8 years is senior` | **Corrección aplicada** en la etiqueta local: `seniority` `Senior`, confianza `medium`, evidencia tomada del bloque `years` (subcadena exacta y sin PII; mismo guion que `expected.years.e`), `r=null`. Ver nota metodológica. |
| `multi-site-gd_1010337919266` | `contract` | `Revisar` | `permanent and contract` | **Confirmación sin cambio**: la etiqueta ya se abstiene correctamente con `type="unknown"`, `schedule="unknown"`, `c="high"`, evidencia exacta y sin PII, y motivo de abstención documentado. |

En las tres filas locales afectadas se actualizó también `notes` para dejar
constancia de la revisión humana (`human spot-check 2026-12-14: ...`), sin
cambiar `labeler` (`model:deepseek-v4-pro`), `draft` (`true`), `labeled_at`,
`description_clean` ni el resto de campos. No se tocó ninguna otra fila ni el
split `test`.

## Nota metodológica

- Las correcciones son **juicio humano del spot-check**, no salida del
  etiquetador (`model:deepseek-v4-pro`); la etiqueta silver original se generó
  por modelo y ahora incorpora la revisión humana.
- La corrección de `linkedin-4468148458` **contradice la regla de la guía de
  etiquetado** "los años por sí solos no deciden seniority"
  (`t02-labeling-guide.md`): se aplica como **corrección humana explícita** del
  spot-check, con evidencia textual de los años en la descripción, y queda
  documentada como excepción de criterio humano, no como cambio de la regla.
- La revisión de `multi-site-gd_1010337919266` confirma que la **abstención de
  `contract`** era correcta al listar el texto tanto contrato permanente como
  temporal.

## Validación posterior

- Revalidación de las **150 etiquetas** (90 `dev` + 60 `test`) con
  `labeling.validate_expected` usando la descripción local de cada fila:
  **150/150 `ok`**, **0 errores**, sin PII (`find_pii`) en valores ni evidencias.
- Las tres filas `dev` revisadas mantienen estado `ok` tras la corrección; el
  manifiesto versionado no necesita cambios (siguen `status=ok`).
- `labeler="model:deepseek-v4-pro"` y `draft=true` intactos en las 150 filas.
- Las etiquetas completas, con `description_clean`, siguen **fuera del
  repositorio** en `C:\Users\aleja\Documents\talent-market-lens-013-local-data\`
  (`t02-labels-dev.jsonl` y `t02-labels-test.jsonl`); no se copian al repo.
