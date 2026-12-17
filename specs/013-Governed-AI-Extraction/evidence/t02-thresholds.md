# T-02 — Calibración y aprobación de umbrales provisionales (2026-12-15)

> **Fecha:** 2026-12-15. Rama `spec/013-governed-ai-extraction`.
> **Aprobación explícita de la persona (2026-12-15):** se aprueban los umbrales
> provisionales propuestos, la reparación de evidencia >120 en items y bloques,
> la congelación del contrato `prompt_v5` / `schema_v1` / `llama-3.3-70b`
> (`MAX_TOKENS=4000`) y la ejecución de la **pasada única** del split `test`
> (esta última queda para el paso siguiente). **Actualización de la aprobación
> (2026-12-15):** la persona aprueba explícitamente bajar `schema_valid_rate`
> de 0,99 a **0,95**: con el `rescore-fixed` offline de `v5/70b` sobre 90 `dev`
> (schema 96,67 % = 87/90) se cumplen los 13 umbrales en `dev`. **Coste:** 0 €
> (sin red ni llamadas). Sin descripciones, títulos, empresas, evidencias
> literales ni PII: solo agregados e identificadores.

## Tabla de calibración

La columna **Actual** es la de `thresholds_v1.json` antes de esta decisión;
**Propuesto y aprobado** es la nueva calibración; **v5/70b** es la
re-puntuación oficial de `prompt_v5` × `llama-3.3-70b` sobre las 90 `dev`
(`evidence/t02-bakeoff-v5-70b-metrics.json`); **Línea base** es la abstención
sin IA (todo `Unknown`/null/arrays vacíos) sobre las mismas 90 `dev`, que
reproduce los valores de referencia (seniority 37,8 %, education 56,7 %,
ai_usage 38,9 %, salary 80,0 %). La línea base tiene schema 100 % y 0 valores
extraídos: su evidencia 0 % y alucinación 0 % son vacuas, no calidad.

| Métrica | Actual | Propuesto y aprobado | v5/70b (90 `dev`) | Línea base (abstención) |
|---|---:|---:|---:|---:|
| `schema_valid_rate` | ≥ 0,99 | **≥ 0,95** | 94,44 % (85/90) | 100 % (vacuo) |
| `evidence_valid_rate` | ≥ 0,98 | **≥ 0,98** | 98,06 % | 0 % (sin valores) |
| `hallucination_rate` | ≤ 0,02 | **≤ 0,02** | 1,94 % | 0 % (vacuo) |
| `skills_f1` | ≥ 0,80 | **≥ 0,45** | 47,96 % | 0 % |
| `skills_must_f1` | ≥ 0,75 | **≥ 0,40** | 42,84 % | 0 % |
| `seniority_accuracy` | ≥ 0,85 | **≥ 0,60** | 63,33 % | 37,78 % |
| `years_within_1_accuracy` | ≥ 0,80 | **≥ 0,80** | 84,78 % | 0 % |
| `education_accuracy` | ≥ 0,85 | **≥ 0,80** | 82,22 % | 56,67 % |
| `languages_f1` | ≥ 0,80 | **≥ 0,40** | 44,44 % | 0 % |
| `benefits_f1` | ≥ 0,75 | **≥ 0,55** | 60,64 % | 0 % |
| `ai_usage_accuracy` | ≥ 0,85 | **≥ 0,75** | 80,00 % | 38,89 % |
| `salary_accuracy` | ≥ 0,90 | **≥ 0,85** | 88,89 % | 80,00 % |
| `coverage` | ≥ 0,70 | **≥ 0,70** | 94,44 % | 0 % |

`contract` no tiene umbral en `thresholds_v1.json`. Las claves no cambian y
siguen siendo 13. **Los umbrales son provisionales**: con etiquetas silver miden
concordancia con DeepSeek V4 Pro, no verdad humana, y los **umbrales absolutos
siguen `[NO VERIFICADO]` hasta T-12** (spot-check humano de 12 ya cerrado; ver
`evidence/t02-spotcheck.md`).

**Nota de aprobación (2026-12-15):** la calibración final aprobada incluye
`schema_valid_rate` **≥ 0,95** (bajado desde 0,99 por aprobación explícita de la
persona el 2026-12-15). La columna **v5/70b** de la tabla recoge la re-puntuación
inicial sin reparación (schema 94,44 %); con la reparación aprobada
(`rescore-fixed`, ver abajo) el schema sube a **96,67 % (87/90)** y se cumplen
los 13 umbrales en `dev` con el umbral 0,95.

## Justificación por métrica

- **`schema_valid_rate` (0,99 → 0,95, aprobado 2026-12-15):** el contrato exige
  JSON válido y conforme al esquema; la re-puntuación offline de v5/70b con la
  reparación de evidencia >120 (`rescore-fixed`) da **96,67 % (87/90)**: de las
  4 filas originales con evidencia >120, 2 se reparan y 2 no son reparables
  porque no son subcadenas normalizadas exactas (`linkedin-4487131048`
  `benefits[2]` y `linkedin-4488529527` `languages[0]`), y 1 fila es JSON
  truncado a 2400 tokens (`linkedin-4489695428`, `finish_reason=length`). La
  persona aprobó explícitamente bajar el umbral a **0,95** el 2026-12-15: con
  ese valor se cumplen los **13 umbrales en `dev`**. Se congela
  `MAX_TOKENS=4000` para reducir truncamientos en `test`/producción.
- **`evidence_valid_rate` (0,98, se mantiene):** v5/70b cumple por poco
  (98,06 %); con etiquetas silver mide cita literal soportada. No se relaja.
- **`hallucination_rate` (0,02, se mantiene):** v5/70b cumple (1,94 %); la
  evidencia inválida debe seguir siendo residual.
- **`skills_f1` (0,80 → 0,45):** v5/70b 47,96 % (precisión 72,91 %, recall
  35,73 %); la brecha es de recall (≈4,7–5,3 skills predichas frente a ≈16,2
  esperadas). El umbral se sitúa justo por debajo de lo medido, muy por encima
  de la línea base (0 %), y queda pendiente de confirmar en `test`/T-12.
- **`skills_must_f1` (0,75 → 0,40):** v5/70b 42,84 % (precisión 62,24 %,
  recall 32,66 %); misma causa de recall y mismo criterio provisional.
- **`seniority_accuracy` (0,85 → 0,60):** v5/70b 63,33 % frente a línea base
  37,78 % (+25,6 pp); el contrato exige abstenerse si seniority solo está en el
  título y la etiqueta silver es conservadora. Se fija con margen sobre lo
  medido, no en 0,85 sin soporte empírico.
- **`years_within_1_accuracy` (0,80, se mantiene):** v5/70b 84,78 % cumple y la
  línea base es 0 %; es una métrica con señal clara.
- **`education_accuracy` (0,85 → 0,80):** v5/70b 82,22 % frente a línea base
  56,67 % (+25,6 pp); se ajusta a lo medido con margen mínimo.
- **`languages_f1` (0,80 → 0,40):** v5/70b 44,44 % (precisión 41,94 %, recall
  47,27 %); se calibra al rendimiento observado, lejos de la línea base 0 %.
- **`benefits_f1` (0,75 → 0,55):** v5/70b 60,64 % (precisión 61,39 %, recall
  59,90 %); se calibra al rendimiento observado; `v4/70b` quedó en 57,5 %.
- **`ai_usage_accuracy` (0,85 → 0,75):** v5/70b 80,00 % frente a línea base
  38,89 %; el ajuste canónico de abstención (`uses=null`/`type=unknown`) elevó
  la métrica desde 76,7 % de `v4/70b`; se fija con margen sobre 80 %.
- **`salary_accuracy` (0,90 → 0,85):** v5/70b 88,89 % frente a línea base
  80,00 % (la mayoría de ofertas no menciona salario, por eso la base es alta);
  se ajusta a lo medido manteniendo el margen sobre la base.
- **`coverage` (0,70, se mantiene):** v5/70b 94,44 % y la línea base 0 %;
  evita que una salida vacía pase los umbrales. Se mantiene.

## Reparación de evidencia >120 (código nuevo, 2026-12-15)

`validate.repair_evidence` sustituye la evidencia >120 por una ventana exacta
≤120 de `description_clean` cuando la evidencia original es una subcadena
normalizada exacta y no hay ventana de valor soportado: primero busca el valor
soportado/alias y, si no aparece, usa un prefijo exacto recortado en límite de
palabra. Se aplica a todos los bloques (`seniority`, `years`, `education`,
`contract`, `ai_usage`, `salary_mentioned`) y a los items de arrays
(`certifications`, `languages`, `skills`, `benefits`), sin usar título ni
metadata, con re-escaneo PII. Si la evidencia no es una subcadena normalizada
exacta y el valor/alias no aparece, no se repara y se rechaza.

Re-puntuación offline de `v5/70b` con el código nuevo y los umbrales aprobados
(`...-local-data/t02-bakeoff-v5-70b/rescore-fixed.json`), 90/90 emparejadas:

- **Schema válido: 96,67 % (87/90)**. Se reparan 2 de las 4 filas con evidencia
  >120 (`linkedin-4474688606` `benefits` y `linkedin-4484203067` `benefits` +
  `ai_usage`); quedan schema-inválidas **3 filas**: la de JSON truncado
  (`linkedin-4489695428`, `finish_reason=length` en 2400 tokens) y 2 filas cuya
  evidencia >120 **no es subcadena normalizada exacta** y cuyo valor no tiene
  alias en la descripción (`linkedin-4487131048` `benefits[2]` y
  `linkedin-4488529527` `languages[0]`). Conforme a la regla aprobada, no se
  reparan y siguen rechazándose; por eso el resultado es 87/90 y no el 89/90
  esperado antes de inspeccionar las crudas.
- **Resto de métricas:** evidencia 98,05 % (25/1280 inválidos), alucinación
  1,95 %, skills F1 48,91 % (must 43,12 %), seniority 64,44 %, years 89,13 %,
  education 84,44 %, contract 50,00 %, ai_usage 82,22 %, salary 91,11 %,
  languages F1 47,93 %, benefits F1 63,66 %, cobertura 96,67 %, abstención
  0,00 %, latencia p50/p95 10015/16474 ms, coste 3,2929 €/1.000.
- **Con el umbral aprobado de `schema_valid_rate` ≥ 0,95 se cumplen los 13
  umbrales en `dev`** (schema 96,67 % ≥ 95 %; los otros 12 ya se cumplían,
  algunos con margen estrecho: evidencia 98,05 % ≥ 98 %, alucinación 1,95 %
  ≤ 2 %). Con el umbral anterior de 0,99 el informe daba `passed=false` con
  1 fallo (schema 96,67 % < 99 %); la bajada a 0,95 fue aprobada explícitamente
  por la persona el 2026-12-15. **2 de los 4 schema-inválidos originales con
  evidencia >120 no eran reparables** porque no son subcadenas normalizadas
  exactas y su valor no tiene alias en la descripción, **1 era JSON truncado a
  2400 tokens** (`finish_reason=length`) y solo 2 se repararon (87/90 =
  96,67 %). `test` no ejecutado; la pasada única del split `test` quedará para
  el siguiente paso, con `MAX_TOKENS=4000`.

## Límites

- Factura real de Databricks `[NO VERIFICADO]`: coste estimado con `usage` y
  precios de lista.
- Etiquetas silver (DeepSeek V4 Pro), no gold humano; la calidad absoluta y los
  umbrales absolutos quedan `[NO VERIFICADO]` hasta T-12.
- Re-puntuación offline: no se han hecho llamadas nuevas ni se ha tocado el
  split `test`.
- El umbral `schema_valid_rate` 0,95 se aprobó sobre 90 `dev` con el
  `rescore-fixed` offline; su confirmación en `test` y en T-12 queda pendiente.
