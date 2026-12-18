# Propuesta de diff para `AGENTS.md` (T-08, spec 016) — aplicada en versión breve

- **Estado:** aprobada por la persona el 2026-12-18 y **aplicada** en versión
  breve (3 sub-bullets: métricas canónicas, agente, frescura/uso) como
  sub-bullet de `## Datos (Genie Code)`; este documento conserva la propuesta
  original como histórico. `AGENTS.md` contiene la versión breve aprobada.
- **Ubicación propuesta:** nueva subsección dentro de `## Datos (Genie Code)`,
  justo después del bloque de gobierno y privacidad y antes de `## Comandos`
  (línea 15 de `AGENTS.md`, tras la línea en blanco).
- **Contenido:** métricas canónicas de las 6 metric views, agente
  `talent_market_lens` (dev/prod desde el mismo origen), frescura `data_date` y
  unidades anuales EUR, y reglas de uso (solo gold certificado + metric views,
  ES/EN, sin la columna interna de descripción).

## Diff exacto propuesto

```diff
--- a/AGENTS.md
+++ b/AGENTS.md
@@ -15,2 +15,8 @@
 
+### Ontología de Genie (spec 016)
+- **Métricas canónicas (metric views certificadas):** `offer_volume` (total de ofertas, empresas, países, ciudades, últimas 7/30 días y cuota de ofertas con Python), `offer_work_mode` (remoto/híbrido/presencial y cuota remote-friendly), `offer_salary` (ofertas con salario válido, tasa de divulgación, salario medio/mediano/P25/P75 anual EUR), `offer_skills` (demanda por skill, ofertas por skill con salario y mediana salarial a grano par con su caveat), `offer_ai_adoption` (cobertura de extracción IA y uso de IA; `NULL` ≠ `false`) y `offer_monthly_trend` (volumen mensual y tendencia remote-friendly). Úsalas para KPIs; el detalle sale de tablas gold certificadas.
+- **Agente Genie:** `talent_market_lens` (título `Talent Market Lens`) en dev sobre `job_offers_dev.gold` y en prod sobre `job_offers.gold`, ambos desde el mismo origen versionado `databricks_notebooks/genie_ontology/agents/` (instrucciones EN, 12 preguntas de ejemplo ES/EN, 12 joins `MANY_TO_ONE`); solo expone 17 objetos: las 11 tablas/vistas gold certificadas + las 6 metric views.
+- **Frescura y unidades:** snapshot semanal; `data_date` de `gold/pbi_export/meta.json` (y `benchmark/parity.json`) es la fecha de corte; las medidas de últimos 7/30 días usan el ancla global del snapshot, no la fecha actual. Importes anuales en EUR; tolerancias: recuentos exactos, porcentajes ±0,1 pp, EUR ±1 €.
+- **Uso y privacidad:** responde en ES o EN (idioma de la pregunta) usando sinónimos ES/EN y solo tablas gold certificadas + metric views (nunca bronze/silver/ops, `v_ai_review_sample`, filas individuales, PII ni la columna interna de descripción `sensitivity=internal`; no la pegues en respuestas ni logs).
+
 ## Comandos
```

## Notas para la aplicación posterior

- Aplicar el bloque sin tocar el resto de `AGENTS.md`; las secciones existentes
  (`Datos (Genie Code)`, `Gobierno y privacidad`, `Comandos`, `Reglas`, etc.) se
  mantienen.
- Si la persona prefiere otro idioma o un bloque más corto, ajustar el texto
  manteniendo: las 6 metric views canónicas, `talent_market_lens` dev/prod,
  frescura `data_date`/anual EUR, solo gold certificado + metric views y ES/EN.
- No incluye secretos, tokens, correos, IDs ni la columna interna literal; el
  contenido es documentación operativa para agentes de código/Genie Code.
