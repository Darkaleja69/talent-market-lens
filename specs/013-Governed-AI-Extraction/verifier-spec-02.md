# Verificación de la spec 013 — ronda 2

> Verificador independiente en contexto fresco. Fecha: 2026-12-13. Revisión
> documental, sin red ni tests. Veredicto: **APTA CON CAMBIOS**; **sin
> `BLOQUEANTE`**. La versión revisada es la v2 (spec/plan/tareas con las
> correcciones de la ronda 1).

## Mayores y resolución aplicada

| ID | Hallazgo | Resolución |
|---|---|---|
| M-01 | T-02 necesitaba `cli.py eval`, que se entregaba en T-03 (posterior). | Orden de ejecución **T-01 → T-03 → T-02**; T-03 aporta `eval.py`, `cli.py eval` y `thresholds_v1.json`; T-02 congela el prompt/modelo. |
| M-02 | El comando del corpus apuntaba a `../linkedin_jobs_scraper/...`, ruta inexistente. | Corregido a `../projects/...` y documentado que los CSV son locales y no están versionados. |
| M-03 | El coste de Llama 3.3 70B (4,17 €/mes) no cuadraba con 2.300+700 tokens. | Recalculado: **8,82 €/mes** a 1.000/semana; Llama 3.1 8B **2,65 €/mes**; texto “~6× más caro”. |
| M-04 | Se mezclaba DBU (~0,07 USD) con precio por token. | Separado: precios de lista **por token**; tarifa DBU real `[NO VERIFICADO]`. |
| M-05 | Volumen de 4 fuentes atribuido a T-01, pero pendiente de T-04/T-08. | Corregido: T-01 mide LinkedIn/local; T-04/T-08 confirman bronce/silver. §14 actualizada con estado real. |
| M-06 | 14.228 únicas en el corpus vs 14.198 en el gold set. | Corregido el muestreo (la redacción de teléfonos corrompía salarios); ahora son 14.202 y 26 colapsadas por saneado de emails/URLs y espacios. Explicado en `t02-goldset.md`. |
| M-07 | T-09 prometía “no PII” pero solo se valida email/teléfono. | Cambiado a “no expone email/teléfono”; nombres propios `[NO VERIFICADO]` y revisión humana. |
| M-08 | No había fila de la 013 en `docs/costs.md`. | Añadida la fila T-01 (~0,01 €) y las previsiones T-02/T-08/T-12. |

## Menores y resolución aplicada

| ID | Hallazgo | Resolución |
|---|---|---|
| N-01 | T-01 aparecía `OK` en evidencia pero `[ ]` en tareas; “ningún endpoint configurado”. | T-01 marcada `[x]` con `[NO VERIFICADO]` en `ai_query` real, volumen y Power BI; contexto corregido: el workspace ya ofrece endpoints. |
| N-02 | `RUNBOOK.md` en la raíz; el real es `docs/RUNBOOK.md`. | Corregido en spec, plan y tareas. |
| N-03 | “ni el modelo semántico” vs “añadir columnas después”. | Matizado: no se rediseñan visuales; las columnas del modelo se añaden fuera de esta spec. |
| N-04 | RF-14 pide evaluación en el batch dev; T-12 no la incluía. | Añadido `cli.py eval` con `thresholds_v1.json` a T-12. |
| N-05 | “No crear infraestructura de secretos” vs “crear uno mínimo”. | Matizado: reutilizar el existente o, con aprobación, uno mínimo. |
| N-06 | Ruta única de `thresholds_v1.json`. | Fijada en `databricks_notebooks/ai_extraction/thresholds_v1.json`. |

## Comprobaciones A–H

- A. **PASS** — 14 RF con EARS y comando/prueba; el orden T-02/T-03 queda resuelto.
- B. **PASS** — cada tarea tiene test/métrica y comando; T-02 usa el `eval` de T-03.
- C. **PASS** — 15 riesgos con P/I/mitigación/disparador; presupuesto y hard stops.
- D. **PASS** — cifras de coste corregidas; 14.228/14.198 explicadas; 19 escalares, 31→50 columnas y split 90/60 coherentes.
- E. **PASS** — `ai_query` real, volumen y Power BI quedan condicionados; no se promete detección de nombres.
- F. **PASS** — sin PAT/SAS/API keys/PII en los documentos; aviso de rotación del PAT.
- G. **PASS** — protocolo de 7 pasos en RF-12, plan §11 y T-11; push/merge/tag humano.
- H. **PASS** — no contradice la constitución ni `AGENTS.md`.

## Estado

Correcciones aplicadas. La spec queda **APTA** para iniciar la implementación
con las tareas en el orden T-01 → T-03 → T-02 → T-04…T-13. La siguiente
verificación será sobre el diff de T-03 (código y tests), no sobre la spec.
