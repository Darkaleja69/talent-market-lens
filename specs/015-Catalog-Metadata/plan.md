# Plan técnico — spec 015 (catálogo de metadatos para Genie Code)

> Abierto el 2026-12-17. Rama `spec/015-catalog-metadata`, worktree
> `talent-market-lens-015`, base `main` (`1c18a9a`). Sustituye a
> `plan-draft.md` con las decisiones confirmadas por la persona.

## 1. Arquitectura en una frase

Un fichero de metadatos JSON en el repo → módulo puro que valida y genera el
diff/DDL → notebook/tarea del job propio del bundle → Unity Catalog (dev y
prod), con verificación por CLI de solo lectura y sin SQL warehouse.

## 2. Fuente de verdad

- Ruta: `databricks_notebooks/catalog_metadata/metadata/` con:
  - `catalog.json` para el comentario y tags del catálogo.
  - `bronze.json`, `silver.json`, `gold.json`, `ops.json` (un fichero por
    esquema).
  - `inventory_reference.json` (snapshot de referencia para tests offline; se
    regenera en T-01/T-04/T-05 si el esquema cambia).
- Formato: **JSON** (biblioteca estándar; sin PyYAML ni dependencias nuevas).
- Contenido en inglés. Sin datos reales, PII ni secretos.
- Una sola fuente: la UI se usa para mirar; si alguien edita a mano, el
  siguiente run lo sobrescribe.

### Esquema orientativo (JSON)

```json
{
  "schema": "gold",
  "comment": "Business-ready (gold) tables for the job offers model.",
  "tags": {"layer": "gold", "domain": "job_offers"},
  "exclusions": [
    {"object": "some_test_table", "reason": "Temporary 013 test object"}
  ],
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
- Las relaciones/PK/FK son **informativas** y se quedan documentadas en el
  fichero; no se aplican como `ADD CONSTRAINT` en la fase 1 (decisión de la
  persona, 2026-12-17).
- `sensitivity`/`pii` en tags: los tags de UC son texto plano y visibles; no
  poner valores sensibles; sirven para señalizar gobierno, no para ocultar.
- Etiquetas base: `layer`, `domain`, `sensitivity`, `freshness`,
  `managed_by=talent-market-lens` (ajustar en T-02).
- Las excepciones de cobertura (`exclusions`) exigen objeto y motivo no vacíos;
  la política es estricta en dev y prod (sin modo `allow_unlisted`).

## 3. Componentes

1. **Módulo puro `databricks_notebooks/catalog_metadata/`**
   - `__init__.py`, `model.py` / `loader.py`: leer y validar forma del JSON.
   - `validate.py`: cobertura estricta contra el inventario de referencia (o el
     inventario vivo), textos no vacíos, longitudes razonables, ausencia de
     secretos/PII, sin columnas duplicadas, excepciones justificadas, avisos
     claros.
   - `ddl.py`: calcula diff deseado vs actual y genera sentencias idempotentes:
     - `COMMENT ON CATALOG ...` / `COMMENT ON SCHEMA ...`
     - `ALTER TABLE ... COMMENT ...` (o `COMMENT ON TABLE`)
     - `ALTER TABLE ... ALTER COLUMN ... COMMENT ...`
     - `ALTER TABLE ... SET TAGS (...)` y tags de columna/esquema/catálogo
   - `cli.py`: `validate`, `ddl --dry-run` y
     `convergence --check <ruta-a-convergence.md>` (valida la matriz
     RF→comando→evidencia→estado y, en cierre, `--require-green`); los
     subcomandos se concretan en T-02/T-03 y se usan en T-06/T-07/T-09.
   - Tests offline con pytest y fixtures; sin Spark ni red en el módulo puro.
2. **Wrapper de ejecución** (notebook del bundle, p. ej.
   `databricks_notebooks/catalog_metadata_apply.ipynb`)
   - Obtiene el estado actual (DESCRIBE/Spark SQL en el clúster del job), llama
     al módulo y ejecuta solo los cambios. La lógica de negocio vive en el
     módulo (constitución, regla 3).
3. **Job del bundle `resources/catalog_metadata.job.yml`**
   - Job independiente, **sin schedule**, clave `catalog_metadata`, nombre
     p. ej. `Catalog Metadata`.
   - Una tarea `apply_catalog_metadata` con `catalog: ${var.catalog}` y ruta a
     los metadatos sincronizados.
   - Clúster de job single-node equivalente al del proyecto (`Standard_D4ds_v4`,
     DBR 17.3.x-scala2.13, `is_single_node: true`); runtime con capacidad
     `COMMENT`/`SET TAGS`.
   - `run_as`: se reutiliza la identidad configurada en el bundle (en `prod`,
     `${workspace.current_user.userName}`; el perfil `vs_code` autentica a la
     persona). Sin grants nuevos previsibles.
   - No toca el job semanal `elt`.
4. **Instrucciones para Genie Code**
   - Sincronizar `AGENTS.md` (y, si aplica, `databricks_notebooks/AGENTS.md`)
     añadiéndolo a `sync.paths` del bundle; verificar que Genie Code lo
     descubre desde un notebook del bundle (**T-08**, decisión 2026-12-17).
   - Añadir al `AGENTS.md` un bloque breve orientado a datos: qué catálogo es
     prod vs dev, enrutado de preguntas (gold para analítica, silver/bronze
     solo depuración, export PBI para paridad con el informe), reglas de
     frescura y enlaces a la fuente de verdad.
   - Opcional: instrucciones de workspace si la persona (admin) quiere
     crearlas/editarlas en la UI; su contenido debe vivir también en el repo
     para no perderlo.
   - Recordar que Genie Code no busca proactivamente detalles referenciados:
     poner en `AGENTS.md` lo esencial, no solo punteros.

## 4. Flujo de aplicación y política de errores

1. Cargar y validar la metadata localmente contra la lista de objetos vivos
   (inventario de tablas/columnas del catálogo destino).
2. Calcular diff deseado vs actual; si no hay cambios, terminar con "0 changes".
3. Aplicar primero lo validado; si un objeto declarado no existe o faltan
   columnas o hay objetos vivos sin describir ni excluir:
   - prod y dev: fallar la validación y no aplicar cambios (política estricta
     con exclusiones explícitas y justificadas);
   - modo `allow_unlisted` descartado (decisión 2026-12-17).
4. Registrar contadores (tablas/columnas comentadas/etiquetadas, omitidas,
   errores) en la salida del run; no anotar datos sensibles.
5. Idempotencia: el segundo run debe terminar con 0 cambios.

Coste: solo DBU del clúster del job unos minutos; sin SQL warehouse. Anotar en
`docs/costs.md` el primer run real.

## 5. Flujo dev → prod y operativa

1. Abrir spec 015 con la 013 fusionada; refrescar la línea base (inventario de
   tablas/columnas de dev y prod) en T-01.
2. Implementar módulo + tests + contenido (T-02 a T-05).
3. `databricks bundle validate -t dev --profile vs_code`, deploy dev y
   `databricks bundle run catalog_metadata -t dev --profile vs_code` (nombre
   exacto del recurso a fijar en T-06).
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
- Comentario/tags de esquema/catálogo:
  `databricks schemas get <catalog>.<schema> -p vs_code -o json` y
  `databricks catalogs get <catalog> -p vs_code -o json`.
- Prueba de Genie Code: pregunta acotada en un notebook (anotar allowance/uso
  antes y después si la Account Console lo permite; no pegar IDs/tokens).
- Evidencia saneada en `specs/015-Catalog-Metadata/evidence/`; sin salida con
  correos, IDs de cuenta ni tokens.

## 7. Riesgos y mitigaciones

| Riesgo | Mitigación |
|---|---|
| Catálogo desactualizado tras cambios de esquema | RUNBOOK con paso manual; test de cobertura contra inventario; incluir en checklist de release de cada spec que toque tablas |
| `ALTER` frecuentes ensucian historial Delta/operaciones | Aplicar solo diffs; no ejecutar el job si no hay cambios |
| Dev tiene objetos extra de pruebas de 013 | Exclusiones explícitas y justificadas; refresco de línea base en T-01 antes de redactar |
| Contenido de 365+ columnas: volumen y calidad | Redacción por capas, revisable, sin inventar; apoyarse en contratos/código y salida de `DESCRIBE`; validación de no vacío/no PII |
| Privacidad: Genie Code puede enviar muestras/salidas | No poner datos reales/PII en comentarios; revisar ajustes de privacidad y allowance (persona, T-01/T-08) |
| Coste de Genie Code | Budget/alcance del workspace; preguntas de prueba mínimas; anotar uso |
| Duplicar la fuente de verdad | UC manda para descripciones; el repo es el origen que las aplica; `AGENTS.md` solo enruta y da reglas, no copia columnas |
| `AGENTS.md` no se descubre en workspace | Spike T-08: probar sync paths y jerarquía de descubrimiento; plan B: instrucciones de workspace administradas desde el repo con procedimiento |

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
