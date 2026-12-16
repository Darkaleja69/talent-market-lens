# Borrador de plan técnico — spec 015 (catálogo de metadatos para Genie Code)

> Borrador de trabajo (2026-12-16). No vinculante hasta abrir la 015.

## 1. Arquitectura en una frase

Un fichero de metadatos en el repo → módulo puro que valida y genera DDL →
notebook/tarea del job propio del bundle → Unity Catalog (dev y prod), con
verificación por CLI de solo lectura y sin SQL warehouse.

## 2. Fuente de verdad

- Ruta propuesta: `databricks_notebooks/catalog_metadata/metadata/` con un
  fichero por esquema (`bronze.json`, `silver.json`, `gold.json`, `ops.json`) y
  un `catalog.json` para el comentario de catálogo. Va dentro de
  `databricks_notebooks` para que el `sync.paths` actual del bundle ya lo lleve
  al workspace sin cambios extra.
- Formato: **JSON** (biblioteca estándar; sin PyYAML ni dependencias nuevas).
  Alternativa TOML con `tomllib` (solo lectura) si el equipo prefiere
  comentarios; decidir en T-01.
- Contenido en inglés. Sin datos reales, PII ni secretos.
- Una sola fuente: la UI se usa para mirar; si alguien edita a mano, el
  siguiente run lo sobrescribe.

### Esquema orientativo (JSON)

```json
{
  "schema": "gold",
  "comment": "Business-ready (gold) tables for the job offers model.",
  "tables": {
    "fact_offers": {
      "comment": "One row per job offer...",
      "grain": "one row per offer (JobID)",
      "use_when": ["market questions", "salary analysis"],
      "avoid_when": ["raw debugging (use bronze/silver)"],
      "freshness": "updated by the weekly job (Sun 23:00 Europe/Madrid)",
      "caveats": ["..."],
      "tags": {"layer": "gold", "domain": "job_offers"},
      "primary_key": ["JobID"],
      "relationships": [
        {"columns": ["JobID"], "references": "gold.fact_offer_skills.JobID"}
      ],
      "columns": {
        "JobID": {"comment": "Unique offer identifier.", "tags": {"sensitivity": "none"}},
        "description_clean": {"comment": "Cleaned plain-text description...", "tags": {"sensitivity": "internal"}}
      }
    }
  }
}
```

Notas:
- Las relaciones/PK/FK de UC son informativas (no se hacen cumplir); se
  aplicarán como `ADD CONSTRAINT ... PRIMARY KEY/FOREIGN KEY` si se decide, y
  si no, al menos quedan documentadas en el fichero.
- `sensitivity`/`pii` en tags: los tags de UC son texto plano y visibles, no
  poner valores sensibles; sirven para señalizar gobierno, no para ocultar.
- Etiquetas sugeridas (ajustar en T-02): `layer`, `domain`, `sensitivity`,
  `freshness`, `managed_by=talent-market-lens`.

## 3. Componentes

1. **Módulo puro `databricks_notebooks/catalog_metadata/`**
   - `model.py`/`loader.py`: leer y validar forma del JSON.
   - `validate.py`: cobertura contra inventario de referencia, textos no
     vacíos, longitudes razonables, sin secretos/PII, sin columnas duplicadas,
     avisos claros.
   - `ddl.py`: generar sentencias idempotentes y **diff** contra el estado
     actual (comentarios/tags):
     - `COMMENT ON CATALOG ...` / `COMMENT ON SCHEMA ...`
     - `ALTER TABLE ... COMMENT ...` (o `COMMENT ON TABLE`)
     - `ALTER TABLE ... ALTER COLUMN ... COMMENT '...'` (se pueden agrupar
       varias columnas o una por sentencia según sintaxis; confirmar en T-01)
     - `ALTER TABLE ... SET TAGS (...)` / columna
     - PK/FK informativas si se aprueban
   - Tests offline con pytest y fixtures; sin Spark ni red en el módulo puro.
2. **Wrapper de ejecución** (notebook o script invocado por tarea del job)
   - Obtiene el estado actual (DESCRIBE/Spark SQL en el clúster del job),
     llama al módulo y ejecuta solo los cambios. Todo lo de negocio en el
     módulo (constitución, regla 3).
3. **Job del bundle `resources/catalog_metadata.job.yml`**
   - Job independiente, **sin schedule**, nombre p. ej. `Catalog Metadata`.
   - Una tarea `apply_catalog_metadata` con `catalog: ${var.catalog}` y ruta a
     los metadatos sincronizados.
   - Clúster de job single-node equivalente al del proyecto (elegir tamaño en
     T-01); runtime con capacidad `COMMENT`/`SET TAGS` (16+).
   - `run_as` y permisos del owner actual (`vs_code` / persona); sin grants
     nuevos previsibles.
   - No toca el job semanal `elt`.
4. **Instrucciones para Genie Code**
   - Sincronizar `AGENTS.md` (y, si aplica, `databricks_notebooks/AGENTS.md`)
     añadiéndolo a `sync.paths` del bundle; verificar que Genie Code lo
     descubre desde un notebook del bundle (spike T-01).
   - Añadir al `AGENTS.md` un bloque breve orientado a datos: qué catálogo es
     prod vs dev, enrutado de preguntas (gold para analítica,
     silver/bronze solo depuración, export PBI para paridad con el informe),
     reglas de frescura y enlaces a la fuente de verdad.
   - Opcional: instrucciones de workspace si la persona (admin) quiere
     crear/editarlas en la UI; su contenido debe vivir también en el repo para
     no perderlo.
   - Recordar que Genie Code no busca proactivamente detalles referenciados:
     poner en `AGENTS.md` lo esencial, no solo punteros.

## 4. Flujo de aplicación y política de errores

1. Cargar y validar la metadata localmente contra la lista de objetos vivos
   (inventario de tablas/columnas del catálogo destino).
2. Calcular diff deseado vs actual; si no hay cambios, terminar con "0 changes".
3. Aplicar primero lo validado; si un objeto declarado no existe o faltan
   columnas:
   - prod: fallar la validación y no aplicar cambios;
   - dev: decidir en T-02 si se permite un modo `allow_unlisted` para objetos
     extra de pruebas de la 013 o si se exige cobertura exacta tras el merge.
4. Registrar contadores (tablas/columnas comentadas/etiquetadas, omitidas,
   errores) en la salida del run; no anotar datos sensibles.
5. Idempotencia: el segundo run debe terminar con 0 cambios.

Coste: solo DBU del clúster del job unos minutos; sin SQL warehouse. Anotar en
`docs/costs.md` el primer run real.

## 5. Flujo dev → prod y operativa

1. Abrir spec 015 con la 013 ya fusionada; refrescar la línea base (inventario
   de tablas/columnas de dev y prod).
2. Implementar módulo + tests + contenido.
3. `databricks bundle validate -t dev --profile vs_code`, deploy dev y
   `databricks bundle run catalog_metadata -t dev --profile vs_code` (nombre
   exacto del recurso a fijar en el plan definitivo).
4. Verificar con CLI de solo lectura y, si toca, con Genie Code en dev.
5. PR/revisión; deploy prod con aprobación y ejecutar el job de prod; verificar
   lo mismo en `job_offers`.
6. Documentar en RUNBOOK el paso manual tras cambios de esquema/descripciones.

## 6. Verificación y evidencia (sin SQL, sin despertar el warehouse)

- Estado del warehouse antes y después:
  `databricks warehouses list --profile vs_code -o json` → `STOPPED`.
- Comentarios de tablas/columnas:
  `databricks tables get <catalog>.<schema>.<table> --profile vs_code -o json`
  o `databricks tables list <catalog> <schema> --profile vs_code -o json`.
- Comentario de esquema/catálogo:
  `databricks schemas get <catalog>.<schema> -p vs_code -o json` y
  `databricks catalogs get <catalog> -p vs_code -o json`.
- Prueba de Genie Code: pregunta acotada en un notebook (anotar allowance/uso
  antes y después si la Account Console lo permite; no pegar IDs/tokens).
- Evidencia saneada en `specs/015-.../evidence/`; sin salida con correos,
  IDs de cuenta ni tokens.

## 7. Riesgos y mitigaciones

| Riesgo | Mitigación |
|---|---|
| Catálogo desactualizado tras cambios de esquema | RUNBOOK con paso manual; test de cobertura contra inventario; incluir en checklist de release de cada spec que toque tablas |
| `ALTER` frecuentes ensucian historial Delta/operaciones | Aplicar solo diffs; no ejecutar el job si no hay cambios |
| Dev tiene objetos extra de pruebas de 013 | Política de cobertura explícita y refresco post-013 antes de redactar |
| Contenido de 365+ columnas: volumen y calidad | Redacción por capas, revisable, sin inventar; apoyarse en contratos/código y salida de `DESCRIBE`; validación de no vacío/no PII |
| Privacidad: Genie Code puede enviar muestras/salidas | No poner datos reales/PII en comentarios; revisar ajustes de privacidad y allowance (T-01) |
| Coste de Genie Code | Budget/alcance del workspace; preguntas de prueba mínimas; anotar uso |
| Duplicar la fuente de verdad | UC manda para descripciones; el repo es el origen que las aplica; `AGENTS.md` solo enruta y da reglas, no copia columnas |
| `AGENTS.md` no se descubre en workspace | Spike T-01: probar sync paths y jerarquía de descubrimiento; plan B: instrucciones de workspace administradas desde el repo con procedimiento |

## 8. Coste estimado

- Coste monetario de la fase 1: 0 € de tokens de IA; DBU del clúster del job
  de metadatos por ejecución (medir y registrar en `docs/costs.md`).
- Cero SQL warehouse. Si se usa Genie Code, consumirá allowance/uso de Genie
  Code (medir en Account Console; `[NO VERIFICADO]` importe hoy).

## 9. Fase 2 (solo esquema, no se implementa en 015)

- Metric views sobre `gold` para los KPIs principales, con display names,
  sinónimos ES/EN y formato (YAML 1.1/DBR 17.3+ para agent metadata).
- Un Genie Agent/Space de demostración sobre las vistas/gold; recordar límite
  de tablas y coste del warehouse (~0,43 €/despertar); aprobación previa.
