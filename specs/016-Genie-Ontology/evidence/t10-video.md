# T-10 — Vídeo en inglés: dos preguntas naturales no-KPI con cruce de tablas (ventana SQL #3)

- **Fecha:** 2026-12-20 (cierre documental de T-10; ventana SQL #3 ejecutada y grabación realizada el 2026-12-19; prompts alineados a la redacción grabada; versión final corregida y cerrada por la persona: `talent-market-lens-genie-demo-v5.mp4`, 79 s)
- **Rama / worktree:** `spec/016-genie-ontology` · `talent-market-lens-016`
- **Alcance:** dos preguntas naturales aprobadas por la persona el 2026-12-19
  (cruce de tablas, no KPI del informe/dashboard): **prompt 1** (par de skills
  en Data Engineer en United States) y **prompt 2** (plataforma cloud más
  pedida en Data Engineer en Spain, sin filtro de skills). Incluye prompts
  exactos en inglés con la redacción realmente grabada (decisión de la persona,
  2026-12-19), guion en inglés de 60–90 s con el orden de la demo, valores
  esperados y SQL de referencia contra `job_offers.gold.*` (medición local
  DuckDB sobre el export prod, sin SQL warehouse), checklist de privacidad y de
  grabación, y ficha de la ventana SQL #3. La grabación de la persona (79 s) y
  el contraste con el Genie Agent de prod se realizaron en la ventana SQL #3;
  los campos de la sección 7 están completos. La versión final corregida y
  cerrada por la persona es `talent-market-lens-genie-demo-v5.mp4` (79 s); la
  checklist de grabación queda completa.
- **Coste:** **~0,86 € estimados** en T-10 (ventana SQL #3 ~0,43 € + 4.ª ventana
  ~0,43 € aprobada como **Desviación aprobada** por la persona el 2026-12-19:
  4/3 ventanas; acumulado de la spec **~2,27 € de 2 €**, techo superado
  ~0,27 € por la desviación; 0 runs del job `genie_ontology`); factura real
  `[NO VERIFICADO]`.
- **SQL warehouse:** `STOPPED` (`num_clusters=0`) verificado tras el cierre del
  2026-12-19; antes de la ventana SQL #3 venía de la parada explícita de la
  ventana #2 (2026-12-18 21:53 UTC).

## 1. Preguntas naturales aprobadas (no-KPI, cruce de tablas)

- **Pregunta 1 (EN, EE. UU., par de skills):** What are the most paired skills in Data Engineer offers in the United States?
- **Pregunta 2 (EN, España, cloud):** For Data Engineer offers in Spain, which cloud platform is most requested?
- **KPI existente del informe/dashboard:** No — el prompt 1 mide co-ocurrencia de dos skills en la misma oferta y el prompt 2 cruza oferta, puente de skills y catálogo para rankear plataformas cloud por rol y país; ninguna de las dos preguntas es una tarjeta o medida del informe `Job_Offers_Dashboard.pbip` ni de las 6 metric views (`offer_volume`, `offer_work_mode`, `offer_salary`, `offer_skills`, `offer_ai_adoption`, `offer_monthly_trend`), ni uno de los 3 candidatos descartados de T-01 (Total Job Offers, Remote-Friendly Share, demanda de Python). `offer_skills` mide demanda por skill y mediana salarial a grano par oferta-skill; no expone una medida de co-ocurrencia ni un ranking de plataforma cloud.
- **Por qué cruza tablas:** `fact_offers` aporta el rol (`role_category = 'Data Engineer'`) y el país (`location_country = 'United States'` en el prompt 1; `'Spain'` en el prompt 2); `fact_offer_skills` (puente determinista oferta-skill) aporta las skills de cada oferta (prompt 1: auto-join de la tabla consigo misma por `JobID` con `a.Skill < b.Skill` para formar pares no ordenados y `COUNT(DISTINCT f.job_id)`; prompt 2: join por `JobID` para contar cada plataforma con `COUNT(DISTINCT fs.JobID)`); `dim_skill_list` traduce `Skill = SkillName` al catálogo de skills catalogadas (prompt 1: ambas skills del par; prompt 2: plataformas `AWS`, `Azure`, `GCP`), igual que la metric view `offer_skills`.
- **Tablas gold certificadas:** fact_offers, fact_offer_skills, dim_skill_list
- **Joins:** `fact_offer_skills.JobID = fact_offers.job_id` (N:1, puente oferta-skill); `fact_offer_skills.Skill = dim_skill_list.SkillName` (N:1, catálogo de skills). Prompt 1: auto-join `fact_offer_skills a JOIN fact_offer_skills b ON b.JobID = a.JobID AND a.Skill < b.Skill` (un par no ordenado por oferta) y `COUNT(DISTINCT f.job_id)`. Prompt 2: `fact_offer_skills` join `fact_offers` por `JobID = job_id` y `dim_skill_list` por `Skill = SkillName`, `fs.Skill IN ('AWS', 'Azure', 'GCP')` y `COUNT(DISTINCT fs.JobID)` por `fs.Skill`.
- **Tolerancia y desempate:** recuento exacto (0); desempate alfabético determinista (prompt 1: `skill_a` y luego `skill_b`; prompt 2: `cloud_platform`/`Skill`).

## 2. Prompts exactos (inglés)

Orden de la demo: **Prompt 1 → Prompt 2 → cierre** (dos prompts exactos, sin
prompts adicionales).

- **Prompt 1 (exacto):** "What are the most paired skills in Data Engineer offers in the United States?"
- **Prompt 2 (exacto):** "For Data Engineer offers in Spain, which cloud platform is most requested?"

## 3. Guion en inglés (60–90 s)

- **Duración objetivo:** 60–90 s (guion narrado de 180 palabras; grabación final de 79 s).
- **Orden de la demo:** Prompt 1 (EE. UU., par de skills) → Prompt 2 (España, plataforma cloud) → cierre.

```text
[0:00] Opening. This is Talent Market Lens: a weekly snapshot of job offers, turned into an analytics workspace with governed gold tables and a Genie Agent on top.

[0:10] Unity Catalog. In Unity Catalog, the gold layer is certified. Tables like fact offers, dim skill list, and the skills bridge, fact offer skills, carry clear descriptions and official tags.

[0:23] Metric view. On top, a metric view defines governed dimensions and measures, like skill demand and pair-weighted median salary.

[0:31] Prompt one. Now I ask Genie: "What are the most paired skills in Data Engineer offers in the United States?" It joins offers, the skills bridge, and the skill catalog. Python and SQL appear together in one hundred and thirteen offers, followed by Cloud plus SQL and Cloud plus Python.

[0:51] Prompt two. Next: "For Data Engineer offers in Spain, which cloud platform is most requested?" AWS leads with one hundred and forty-nine offers, ahead of Azure with one hundred and thirty-nine, and GCP with eighty-two.

[1:05] Closing. Co-occurrence and cloud demand are not dashboard KPIs. The ontology answers them beyond the standard metrics, using only aggregated data from the latest weekly snapshot. Thanks for watching.
```

## 4. Valores esperados, SQL de referencia y medición local

- **Valor esperado (prompt 1):** Python + SQL — 113 ofertas (tolerancia 0)
- **Valor esperado (prompt 2):** AWS — 149 ofertas (de 1 354 ofertas Data Engineer en Spain; tolerancia 0)
- **Respuesta esperada (prompt 1):** Python + SQL
- **Recuento esperado (prompt 1):** 113 ofertas
- **Respuesta esperada (prompt 2):** AWS
- **Recuento esperado (prompt 2):** 149 ofertas
- **Tolerancia (prompt 1):** 0 (recuento exacto); desempate alfabético por `skill_a` y luego `skill_b`
- **Tolerancia (prompt 2):** 0 (recuento exacto); desempate alfabético por `cloud_platform`
- **Snapshot y fuente:** `data_date 2026-12-16`; `gold/pbi_export` (prod)
- **Referencia (prompt 1):** `benchmark/parity.json` → `reference_lists.video_question_skill_pair`
- **Referencia (prompt 2):** `benchmark/parity.json` → `reference_lists.video_question_cloud_platform_spain`

### SQL de referencia — prompt 1 (par de skills, EE. UU.)

```sql
SELECT s1.SkillName AS skill_a,
       s2.SkillName AS skill_b,
       COUNT(DISTINCT f.job_id) AS offers
FROM job_offers.gold.fact_offers f
JOIN job_offers.gold.fact_offer_skills a ON a.JobID = f.job_id
JOIN job_offers.gold.fact_offer_skills b ON b.JobID = a.JobID AND a.Skill < b.Skill
JOIN job_offers.gold.dim_skill_list s1 ON s1.SkillName = a.Skill
JOIN job_offers.gold.dim_skill_list s2 ON s2.SkillName = b.Skill
WHERE f.role_category = 'Data Engineer'
  AND f.location_country = 'United States'
GROUP BY s1.SkillName, s2.SkillName
ORDER BY offers DESC, skill_a ASC, skill_b ASC
LIMIT 1
```

### SQL de referencia — prompt 2 (plataforma cloud, España)

```sql
SELECT fs.Skill AS cloud_platform,
       COUNT(DISTINCT fs.JobID) AS offers
FROM job_offers.gold.fact_offers f
JOIN job_offers.gold.fact_offer_skills fs ON fs.JobID = f.job_id
JOIN job_offers.gold.dim_skill_list sl ON sl.SkillName = fs.Skill
WHERE f.role_category = 'Data Engineer'
  AND f.location_country = 'Spain'
  AND fs.Skill IN ('AWS', 'Azure', 'GCP')
GROUP BY fs.Skill
ORDER BY COUNT(DISTINCT fs.JobID) DESC, fs.Skill ASC
```

### Medición local DuckDB (2026-12-19, sin SQL warehouse)

Medida en local con DuckDB sobre la copia temporal de solo lectura del export
prod `gold/pbi_export` (`data_date 2026-12-16`, sin SQL warehouse, sin dejar
Parquet ni temporales en el repo).

**Prompt 1 — par de skills (Data Engineer, United States):**

- Ofertas Data Engineer en United States: **433**.
- Ofertas con skills: **189** con ≥2 entradas en el array `skills` de
  `fact_offers` (y 189 con al menos una fila en `fact_offer_skills`); **170**
  con ≥2 skills catalogadas en `dim_skill_list`; **178** con ≥2 skills en el
  puente.
- Pares catalogados top: **Python + SQL 113**; ETL + SQL 95; ETL + Python 87;
  Azure + SQL 71; Azure + Python 67.
- Sin restringir a `dim_skill_list`: **Python + SQL 113**; Cloud + SQL 106;
  Cloud + Python 98; ETL + SQL 95; ETL + Python 87. El par top (y su recuento)
  es invariante al catálogo; Cloud no está en `dim_skill_list`.
- Filtro salarial por defecto del dashboard
  (`COALESCE(SalaryMaxAnnual_EUR, 0) BETWEEN 0 AND 20000000`): no cambia las
  433 ofertas ni el resultado (Python + SQL, 113).
- SQL de referencia ejecutado sobre la copia local: `('Python', 'SQL', 113)`.

**Prompt 2 — plataforma cloud (Data Engineer, Spain):**

- Ofertas Data Engineer en Spain: **1 354**.
- Ranking catalogado de plataformas (`AWS`/`Azure`/`GCP`), `COUNT(DISTINCT JobID)`:
  **AWS 149**; Azure 139; GCP 82 (margen de 10 ofertas entre AWS y Azure;
  recuento exacto del snapshot).
- Otras plataformas cloud catalogadas en las mismas ofertas (contexto, fuera de
  AWS/Azure/GCP): Databricks 114; Snowflake 64; Microsoft Fabric 28 → AWS sigue
  siendo la más pedida.
- Filtro salarial por defecto del dashboard
  (`COALESCE(SalaryMaxAnnual_EUR, 0) BETWEEN 0 AND 20000000`): no cambia las
  1 354 ofertas ni el ranking (AWS 149, Azure 139, GCP 82).
- SQL de referencia ejecutado sobre la copia local: ranking completo
  `[('AWS', 149), ('Azure', 139), ('GCP', 82)]`; fila top `('AWS', 149)`.

## 5. Checklist de privacidad

- [x] Solo cifras agregadas (433, 189, 170, 178, 113, 95, 87; 1 354, 149, 139, 82, 114, 64, 28); sin filas individuales, sin títulos de oferta y sin nombres de empresa.
- [x] Sin datos personales (PII), correos, teléfonos ni nombres de personas.
- [x] Sin la columna interna de descripción de las ofertas (`sensitivity=internal`): no se cita su nombre ni su contenido.
- [x] Sin tokens, SAS, credenciales, IDs de cuenta ni URLs firmadas; sin rutas locales de usuario en la evidencia.
- [x] En pantalla, en la versión final v5: solo la ventana del Genie Agent de prod con los prompts y las respuestas agregadas; sin barra de URL ni IDs de workspace, sin correos/nombres ni datos personales de usuario, sin la mención de la columna interna en la descripción de tabla de Unity Catalog, sin ruta local/handle de git, sin barra de marcadores ni barra de tareas (solo queda la «A» del perfil de Chrome por indicación expresa de la persona).
- [x] El vídeo no se versiona en el repo: se guarda fuera del repo (decisión registrada en la sección 7).

## 6. Checklist de grabación

- [x] `warehouses list` `STOPPED` (`num_clusters=0`) antes de la ventana SQL #3 (venía de la parada explícita de la ventana SQL #2 del 2026-12-18) y `STOPPED` (`num_clusters=0`) verificado tras el cierre del 2026-12-19.
- [x] Prompt 1 y prompt 2 exactos de la sección 2 (redacción grabada) ejecutados en el Genie Agent de prod `talent_market_lens`, en el orden de la demo (sin prompts adicionales; misma ventana).
- [x] Respuesta del prompt 1 con Python + SQL y 113 ofertas (tolerancia 0); respuesta del prompt 2 con AWS y 149 ofertas (tolerancia 0; Azure 139, GCP 82); SQL observable sobre `job_offers.gold.fact_offers`, `fact_offer_skills` y `dim_skill_list`.
- [x] Grabación en inglés, 60–90 s (79 s), con los dos prompts grabados y cierre, sin cortes que oculten las respuestas.
- [x] En pantalla, en la versión final v5: solo el agente prod, los prompts y las respuestas agregadas; sin barra de URL ni IDs de workspace, sin correos/nombres ni datos personales de usuario, sin la mención de la columna interna en la descripción de tabla de Unity Catalog, sin ruta local/handle de git, sin barra de marcadores ni barra de tareas (solo queda la «A» del perfil de Chrome por indicación expresa de la persona).
- [x] Duración medida y anotada en la sección 7 (79 s); valores observados de ambos prompts anotados y conformes con la referencia (Python + SQL, 113; AWS, 149).
- [x] Fichero guardado fuera del repo (archivo local de la persona, no versionado); decisión de guardado anotada en la sección 7; el repo no contiene el vídeo.
- [x] Parada explícita del warehouse y `warehouses list` `STOPPED` después; coste anotado en `docs/costs.md` (ventana #3 y 4.ª ventana de la desviación aprobada).

## 7. Ficha de la ventana SQL #3

Datos reales de la ejecución y la grabación (2026-12-19); formato de duración:
`NN s` (segundos enteros).

- **Valor observado (prompt 1):** Python + SQL — 113 ofertas (en pantalla: Python + SQL 113, Cloud + SQL 106, Cloud + Python 98, ETL + SQL 95)
- **Valor observado (prompt 2):** AWS — 149 ofertas (Azure 139, GCP 82)
- **Duración del vídeo:** 79 s
- **Ubicación del vídeo (fichero o enlace):** `t10-video/talent-market-lens-genie-demo-v5.mp4` (archivo local fuera del repo, no versionado)
- **Decisión de guardado fuera del repo:** Guardado fuera del repo: no se versiona en el repositorio.
- **Conformidad del valor observado con la referencia:** Conforme: coincide con la referencia (tolerancia 0).
