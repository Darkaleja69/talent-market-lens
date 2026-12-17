# Roadmap

**Talent Market Lens v1 está completo y funcionando de punta a punta**: ingesta
multi-fuente, un pipeline Medallion en Databricks y un informe Power BI sobre un
esquema en estrella limpio.

La plataforma seguirá evolucionando en iteraciones pequeñas y documentadas.

## Áreas de foco

- **Madurez operativa** — carga incremental, upserts idempotentes, planificación
  y monitorización del pipeline diario.
- **Calidad de datos** — métricas por ejecución, contratos de esquema y mejores
  señales de frescura y cobertura.
- **Mayor cobertura** — nuevos portales y deduplicación entre portales.
- **Profundidad analítica** — nuevas preguntas de negocio sobre el modelo actual.
- **ML aplicado (exploración inicial)** — modelos de ranking explicables y
  reproducibles.

## Principios

- Reproducible y guiado por configuración, sin secretos en el repositorio.
- La calidad y la incertidumbre se hacen explícitas, nunca se imputan a ciegas.
- Cada iteración está documentada y es testeable.

## Iteraciones

- **IA gobernada sobre `description_clean` (spec 013)** — fusionada en `main`
  (`cc31eb1`) con el dashboard publicado el 2026-12-17 desde `main`
  (`workflow_dispatch` run `50001572731`, `data_date=2026-12-16`, `fact_offers`
  38.886): resultado único de un contrato de extracción con IA
  versionado y determinista (`prompt_v6`/`schema_v1`/`llama-3.3-70b`,
  `MAX_TOKENS=5000`, `version_id`), 19 escalares `ai_*` en `gold.fact_offers` y
  50 columnas en el export de Power BI (6 Parquet + `meta.json`, sin tablas
  puente); bake-off 2×2 y gold set `dev`/`test` con etiquetas silver y spot-check
  humano, umbrales provisionales con desviación aprobada en `test` (3 fallos
  registrados, 10/13 umbrales); coste marginal ≤ 1 €/mes (cap 0,25 €/run, cola
  visible y reconciliación); fail-soft `degraded` y revisión humana
  (`ops.ai_review`/`gold.v_ai_review_sample`, `ai_review.ipynb`). Detalle en
  [`docs/ai/governance.md`](../ai/governance.md) y evidencia en
  [`specs/013-Governed-AI-Extraction/`](../../specs/013-Governed-AI-Extraction/).
