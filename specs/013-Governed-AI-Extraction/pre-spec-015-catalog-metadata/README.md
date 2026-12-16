# Pre-spec 015 — Catálogo de datos versionado para Genie Code

> **Estado:** borrador de trabajo guardado el **2026-12-16** dentro de la spec
> 013 por petición explícita de la persona.
>
> **No es una spec abierta.** No se ha creado la rama ni el worktree de la 015.
> Cuando se abra, estos documentos se moverán a
> `specs/015-<nombre>/` en su propia rama/worktree desde `main`, con la 013 ya
> fusionada. El número 015 estaba libre a la fecha de este borrador; volver a
> comprobarlo al abrirla.
>
> El trabajo de metadatos no se implementa dentro de la 013. Este borrador solo
> guarda decisiones, líneas base y diseño para no perder el contexto.

## 1. Decisiones confirmadas por la persona (2026-12-16)

| Tema | Decisión |
|---|---|
| Consumidor | **Genie Code** del workspace de Databricks. No se usan Genie Agents ahora |
| Genie Agents | Fase 2: una demostración puntual cuando el catálogo y la capa semántica estén probados. Requiere aprobación explícita y asumir el coste del SQL warehouse (~0,43 € por ventana de 10 min; `STOPPED` es la regla) |
| Aplicación de metadatos | **Job propio, separado del job semanal y sin schedule**, dentro del bundle. Idempotente y reejecutable en dev y prod; no un notebook editado en la UI |
| Idioma de los comentarios de Unity Catalog | **Inglés** para tablas y columnas. Los sinónimos ES/EN se reservan para las metric views (fase 2) |
| Alcance | Los **4 esquemas** (`bronze`, `silver`, `gold`, `ops`) en **dev y prod**. Un mismo origen versionado aplicado vía `${var.catalog}` |
| Fases | **Fase 1:** metadatos + módulo de validación + job + instrucciones para Genie Code. **Fase 2:** metric views y demo puntual de Genie Agent |
| Operación | La persona es la única usuaria y administra Azure/workspace; puede abrir el panel de Genie Code desde un notebook |

## 2. Línea base medida (2026-12-16, solo lectura, coste 0 €)

Obtenida con el perfil `vs_code` mediante `databricks` CLI (GET de metadatos;
**sin SQL, sin despertar el warehouse**):

- **Warehouse `Serverless Starter Warehouse`** (`53d8e3e91af6749c`, 2X-Small,
  auto-stop 10 min): estado **`STOPPED`** antes y después.
- **Owner y permisos:** el owner de catálogos, esquemas y tablas es la persona
  que ejecuta el job (confirmado por `docs/governance/access-matrix.md`, 012 y
  la consulta de hoy). `run_as` del job = misma identidad; no hacen falta grants
  nuevos para comentar/etiquetar. Volver a comprobarlo tras la 013.
- **Comentarios actuales en `job_offers` (prod):**
  - Catálogo: comentado (español, texto actual).
  - Esquemas `bronze`, `silver`, `gold`: comentados. `ops`: sin comentario.
  - Tablas y columnas: **0 comentarios**.
- **Cobertura actual (prod):** 20 tablas, 365 columnas, 0 comentadas.
  - `bronze`: 4 tablas, 149 columnas (`indeed`, `infojobs`, `linkedin`, `multi_site`).
  - `silver`: 9 tablas, 144 columnas (`companies_*` ×4, `linkedin_companies`,
    `offers_*` ×4).
  - `gold`: 6 tablas, 59 columnas (`companies_complete_catalog`, `dim_calendar`,
    `dim_currency`, `dim_skill_list`, `fact_offer_skills`, `fact_offers`).
  - `ops`: 1 tabla, 13 columnas (`run_metrics`).
- **Cobertura actual (dev):** 28 tablas, 458 columnas, 0 comentadas.
  - `bronze`: 4/149 · `silver`: 10/159 · `gold`: 11/105 · `ops`: 3/45.
  - La diferencia con prod viene de runs de desarrollo de la 013 y de pruebas;
    por eso la 015 debe refrescar esta línea base **después** de fusionar la 013.
- **Instrucciones de Genie Code:** no existe
  `/Workspace/.assistant_workspace_instructions.md`.
- **Sincronización del bundle:** `databricks.yml` solo sincroniza
  `databricks_notebooks`; `AGENTS.md` no está hoy en los ficheros del workspace
  que lee Genie Code.

## 3. `[NO VERIFICADO]` que hay que cerrar al abrir la 015

1. Asignación gratuita mensual de Genie Code, consumo actual y si hay
   budget/control de coste configurado (Account Console; no se ha consultado).
2. Si las *partner-powered AI features* están activadas (envío de muestras de
   datos y salidas al modelo) y política de privacidad aplicable.
3. Si la persona puede crear/editar el fichero de instrucciones de workspace
   desde la UI (es miembro de `admins`, pero no se ha probado).
4. Que añadir `AGENTS.md` (u otros ficheros) a `sync.paths` del bundle funciona
   y que Genie Code lo descubre al abrir un notebook desplegado (spike en T-01).
5. Coste real en DBU del job de metadatos (medir en el primer run y anotar en
   `docs/costs.md`); estimación inicial: céntimos, sin warehouse.
6. Efecto exacto de los `ALTER ... COMMENT` en el historial Delta/operaciones y
   comportamiento de `DESCRIBE`/`tables get` tras aplicar (T-03/T-05).
7. Disponibilidad/estado de Genie Ontology en este workspace (Public Preview;
   no necesaria para fase 1).
8. Esquema exacto de prod tras fusionar la 013 (columnas nuevas de `gold` y
   tablas de `ops`); inventario a regenerar antes de escribir contenido.

## 4. Contenido de este borrador

- [`spec-draft.md`](spec-draft.md) — borrador de `spec.md` de la 015 (objetivo,
  alcance, RFs EARS, criterios de aceptación).
- [`plan-draft.md`](plan-draft.md) — borrador técnico (fuente de verdad,
  esquema del fichero, módulo, job, flujo dev→prod, verificación, coste).
- [`tasks-draft.md`](tasks-draft.md) — desglose tentativo de tareas y evidencia.

Nada de esto vincula hasta que la persona pida abrir la 015.
