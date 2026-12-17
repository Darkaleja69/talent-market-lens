# Plan técnico — spec 016 (ontología de Genie: certificación, metric views y agentes)

> Abierto el 2026-12-17. Rama `spec/016-genie-ontology`, worktree
> `talent-market-lens-016`, base `main` (`84118d3`, con la 015 fusionada).
> Decisiones de alcance y presupuesto confirmadas por la persona el 2026-12-17
> (ver cabecera de `spec.md`).

## 1. Arquitectura en una frase

Ficheros versionados en `databricks_notebooks/genie_ontology/` (metric views
YAML, certificación, dominios/Pages, configuración de agentes y benchmark) →
módulo puro que valida y genera el diff/DDL y la configuración del agente → job
propio del bundle (`genie_ontology`, clúster de job, sin SQL warehouse) →
Unity Catalog + Genie Agents (dev y prod) → benchmark y vídeo contra el
dashboard.

## 2. Fuentes de verdad y layout provisional

Ruta base: `databricks_notebooks/genie_ontology/` (T-02 fija el contrato y
puede ajustar nombres de fichero manteniendo esta estructura).

- `metric_views/*.yaml` (o JSON estructurado que genere el YAML determinista si
  T-02 descarta validar YAML con la biblioteca estándar): definición de cada
  metric view para Unity Catalog, con metadatos de agente (`display_name`,
  sinónimos ES/EN, formato), dimensiones, medidas, filtros y joins.
- `certification.json`: lista de objetos a certificar con
  `system.certification_status = certified` (tablas gold expuestas + todas las
  metric views), con motivo; validada contra el inventario vivo de gold y contra
  las metric views declaradas. Vive en su propio fichero (no en los JSON de la
  015: `ALLOWED_TAG_KEYS` no admite `system.*`) y la aplica el job
  `genie_ontology`; el DDL de la 015 no emite `UNSET TAGS`, por lo que no borra
  la certificación. Se confirma en T-01/T-02.
- `ontology/domains.json` y `ontology/pages/*.md` (o estructura equivalente):
  dominios y Pages de Unity Catalog del catálogo, esquemas, tablas gold
  expuestas y agente.
- `agents/{agent.json,instructions.md,sample_questions.json,joins.json}`:
  configuración única parametrizada por `${var.catalog}`; `agents/export/` para
  el export saneado del agente si la API no permite versionar la creación.
- `benchmark/questions.json`: 15–20 preguntas en 5 categorías, bilingüe ES/EN,
  con `expected` (valor y fuente: export/SQL/referencia), `tolerance`, `owner`
  y estado; `benchmark/parity.json`: valores de referencia del dashboard por
  KPI; lo crea T-01 con los valores medidos del export y lo finaliza T-03 al
  fijar las medidas, para la paridad de RF-3.
- `inventory_reference.json` o reutilización del de la 015 si hiciera falta
  (preferible reutilizar el de `catalog_metadata/metadata/` y leer gold desde
  allí).
- Contenido en inglés; sin datos reales, PII ni secretos. **Sin dependencias
  nuevas** (biblioteca estándar; pytest solo para tests; `AGENTS.md`): no se
  añade PyYAML ni ninguna librería. T-02 elige entre un parser mínimo de YAML
  con biblioteca estándar o guardar la definición estructurada en JSON y
  renderizar el YAML de Unity Catalog de forma determinista con una plantilla
  testeada; en ese segundo caso, el YAML renderizado se versiona también en el
  repo (o se confirma con la persona) para que la definición aplicada sea
  auditable.

## 3. Componentes

1. **Módulo puro `databricks_notebooks/genie_ontology/`** (`model.py`,
   `loader.py`, `validate.py`, `render.py`/`ddl.py`, `cli.py`):
   - Valida forma, cobertura de KPIs del dashboard, sinónimos ES/EN no vacíos,
     referencias a columnas de `gold.fact_offers` (y dimensiones usadas si las
     hay), ausencia de secretos/PII/valores reales y coherencia del benchmark.
   - Genera el diff/DDL idempotente (metric views, tag de certificación,
     dominios/Pages si aplica) y la configuración del agente; `--dry-run` no
     aplica nada y devuelve 0 cambios cuando converge.
   - Subcomandos previstos: `validate`, `ddl --dry-run`, `convergence --check`,
     `parity` (cálculo/contraste), `agents` (render/export/sync si la API lo
     permite). T-02 fija la CLI definitiva y actualiza `convergence.md`.
   - Tests offline con pytest y fixtures; sin Spark ni red en el módulo puro.
2. **Wrapper de ejecución** (`databricks_notebooks/genie_ontology_apply.ipynb`):
   - Lee el estado actual en el clúster del job (Spark SQL/API de solo
     lectura), llama al módulo y ejecuta solo cambios; calcula la paridad de
     KPIs contra `benchmark/parity.json` y la registra en la salida del run.
   - Si T-01 confirma que la creación de metric views no es posible desde Spark
     SQL del clúster, se evalúa la alternativa (API/SQL Statement Execution
     prohibido por coste; CLI/API REST desde el clúster o desde el orquestador)
     y se documenta en `plan.md` antes de T-04.
3. **Job del bundle `resources/genie_ontology.job.yml`**:
   - Job independiente, **sin schedule**, clave `genie_ontology`; una tarea
     `apply_genie_ontology` con `catalog: ${var.catalog}`; clúster de job
     single-node equivalente al del proyecto (`Standard_D4ds_v4`/DBR 17.3.x,
     `is_single_node: true`); sin tocar `elt`.
   - `run_as`: se reutiliza el `run_as` ya definido en prod
     (`${workspace.current_user.userName}`); la CLI y el deploy usan el perfil
     `vs_code`, que autentica a la persona.
4. **Genie Agents** (`prod` y `dev`):
   - Spike T-01: confirmar si existe API/CLI/bundle para crear/actualizar/
     exportar agentes; si existe, un subcomando/notebook de soporte crea o
     sincroniza el agente desde `agents/` (mismo origen, `${var.catalog}`).
   - Si no existe, configuración manual documentada en el RUNBOOK + export JSON
     saneado en `agents/export/` (sin PII/tokens) como respaldo versionado.
   - Objetos permitidos: tablas de `gold` expuestas + metric views (límite del
     producto asumido 50 objetos, se confirma en T-01; no bronze/silver/ops; no
     `description_clean` en contexto de agente).
   - Contenido: instrucciones (enrutado a metric views/tables, frescura, reglas
     de privacidad, uso de ES/EN), preguntas de ejemplo, joins declarados con
     cardinalidad, sinónimos ES/EN en las metric views.
5. **Dominios y Pages de Unity Catalog**:
   - Spike T-01 de disponibilidad/sintaxis/permisos; declaración versionada en
     `ontology/`; aplicación idempotente desde el job si es posible; si no,
     desviación aprobada por la persona documentada en `convergence.md` y pasos
     manuales en RUNBOOK.
6. **Benchmark y vídeo**:
   - `benchmark/questions.json` + ejecución contra el agente de prod en ventanas
     SQL acotadas; evidencia saneada por pregunta (pregunta, SQL/lógica usada,
     valor esperado, valor obtenido, tolerancia, resultado).
   - Vídeo: guion en inglés de 60–90 s, dato concreto elegido por la persona
     (3 candidatos de T-01), prompts exactos, valor esperado, checklist de
     grabación y evidencia de la grabación.

## 4. Flujo de aplicación y política de errores

1. Cargar y validar la configuración localmente; si falla, no aplicar nada.
2. Calcular diff deseado vs actual (metric views, certificación, dominios/Pages);
   si no hay cambios, terminar con `0 changes`.
3. Aplicar solo lo validado. Distinguir objetos **fuente/referenciados** de
   objetos **gestionados**: si falta un objeto fuente o referenciado (catálogo,
   esquema, tabla o columna de `gold` declarada, metric view referenciada por la
   certificación o por el agente que no esté declarada en la configuración
   —referencia rota—) o falla la validación, fallar sin cambios parciales y
   mostrar el error; los objetos gestionados ausentes (metric views, dominios,
   Pages) se crean en el diff (los Genie Agents se configuran aparte en
   T-06/T-08, por API/CLI/bundle o UI/export).
4. Idempotencia: en dev el segundo run termina con `0 changes`; en prod, tras
   el run, `ddl --dry-run` devuelve 0 cambios. Los tags de certificación no
   borran tags ajenos.
5. Registrar contadores en la salida del run sin datos sensibles.

## 5. Flujo dev → prod, ventanas de coste y operativa

1. T-01 (solo lecturas CLI/API; warehouse `STOPPED`): línea base de gold en dev
   y prod, medidas/filtros del pbip y valores de referencia del export, 3
   candidatos de dato para el vídeo, y spikes (permiso `ASSIGN`, metric views,
   API de Genie Agents, dominios/Pages, soporte de `system.*` en el validador
   015).
2. T-02 a T-04: módulo puro, contenido de metric views y DDL/job con tests
   offline (0 €).
3. T-05/T-06 (dev): `bundle validate -t dev`, deploy dev, doble `bundle run
   genie_ontology -t dev`; paridad en el job; **ventana SQL #1** para el humo
   acotado del agente de dev (en ES y EN, pocas preguntas) y cierre inmediato
   del warehouse; dominios/Pages y agente dev.
4. T-07/T-08 (prod, con aprobación explícita de la persona): deploy prod y run
   del job; verificación de metric views, certificación y paridad; agente de
   prod y `AGENTS.md` (propuesta previa a la persona).
5. T-09 (prod): **ventana SQL #2** para el benchmark completo de 15–20
   preguntas; si alguna falla, corregir instrucciones/metric views/agente y
   repetir dentro de la misma ventana o, si se agota, parar y pedir aprobación.
6. T-10: **ventana SQL #3** para el contraste del dato del vídeo y la
   grabación por la persona (en inglés, 60–90 s); si la persona puede grabar en
   la misma ventana que el benchmark, mejor; si no, es la tercera y última
   ventana sin nueva aprobación.
7. T-11: RUNBOOK, `docs/costs.md`, docs, convergencia y cierre.

Cada ventana SQL empieza con `databricks warehouses list --profile vs_code -o
json` → `STOPPED` y termina igual; se anota en `docs/costs.md` (~0,43 € por
despertar del 2X-Small = 10 min facturables).

## 6. Verificación y evidencia

- Tests offline: `python -m pytest databricks_notebooks/tests/test_genie_ontology_validate.py databricks_notebooks/tests/test_genie_ontology_ddl.py databricks_notebooks/tests/test_genie_ontology_agents.py databricks_notebooks/tests/test_genie_ontology_benchmark.py databricks_notebooks/tests/test_genie_ontology_docs.py -q`
  (puede ejecutarse con `-k` por área; sin red).
- Verificación del `verifier` en contexto fresco por tarea (diff contra
  `spec.md`/`plan.md`/`tasks.md`, tests locales sin red, `verifier-T-XX.md`);
  el `verifier` no usa red ni modifica código.
- Verificación de Unity Catalog por CLI/API de solo lectura: `databricks
  tables get` / `tables list` (comentarios y tags, incluido
  `system.certification_status`), `databricks schemas get`, `databricks
  catalogs get`, y para el agente el export/CLI disponible (o evidencia de UI
  saneada si no hay API).
- Paridad: el job compara cada medida con `benchmark/parity.json` (valores de
  referencia del dashboard/export); los resultados se registran en la evidencia
  sin PII.
- Benchmark: una fila por pregunta con resultado y valor obtenido (saneado);
  `evidence/t09-benchmark.md`.
- Vídeo: `evidence/t10-video.md` con guion, prompts, valor esperado, valor
  observado, duración y ubicación del fichero/enlace; sin PII.
- Evidencia saneada en `specs/016-Genie-Ontology/evidence/`; sin tokens, SAS,
  correos, IDs de cuenta ni `description_clean`.
- `python databricks_notebooks/genie_ontology/cli.py convergence --check
  specs/016-Genie-Ontology/convergence.md --require-green` en el cierre.

## 7. Riesgos y mitigaciones

| Riesgo | Mitigación |
|---|---|
| Falta permiso `ASSIGN` sobre `system.certification_status` | Spike T-01 con lectura de permisos/API; si falta, bloqueo y aviso a la persona (no sustituir por tag propio sin aprobación) |
| Sintaxis/versión de metric views o ejecución no soportada en el workspace | Spike T-01 (docs/CLI/API de solo lectura y prueba mínima en clúster de job en T-05); alternativa documentada antes de T-04 |
| API/CLI/bundle sin soporte para versionar Genie Agents | Fallback aprobado: export saneado + configuración UI documentada en RUNBOOK; mantener la fuente versionada en `agents/` |
| Dominios/Pages no disponibles o sin permisos en el workspace | Desviación aprobada por la persona, documentada en `convergence.md`; no bloquea el resto si el agente y las metric views cumplen |
| Límite de 50 objetos por agente | Solo gold expuestas + metric views (≤ ~20 objetos previstos); validación de recuento en tests y evidencia |
| Paridad dashboard ≠ metric views por filtros/redondeo | Inventario de medidas/filtros en T-01; fixture de referencia con tolerancias declaradas; discrepancia = fallo bloqueante hasta resolver |
| No determinismo de Genie en el benchmark | Preguntas con gramática y entidades claras, tolerancias declaradas, reintento documentado dentro de la ventana; registrar siempre el resultado |
| Coste cerca del techo: 3 ventanas (1,29 €) + DBU ≤ 0,65 € = 1,94 € de 2 € | Máximo 3 despertares sin aprobación y techos parciales por run (dev ≤ 0,40 €, prod ≤ 0,25 €); agrupar benchmark y grabación si es posible (ahorra 0,43 €); `STOPPED` antes/después; parar y pedir aprobación si se agota el techo o se amenaza con superarlo, incluido cualquier cargo propio observado de Genie Agent |
| Privacidad en demo pública | Solo cifras agregadas del dashboard público; sin `description_clean`, PII, correos ni IDs; grabar sin mostrar la barra de usuario/URL con datos sensibles; revisión del `verifier` |
| Dev/prod mezclados en las respuestas | Un agente por catálogo desde el mismo origen parametrizado; baseline de inventario por catálogo; el benchmark y el vídeo usan solo prod |
| Deriva de esquema en gold | Validación contra inventario vivo en el job; tests de cobertura con fixture; corregir en la 016 si detecta error de metadata de la 015 |
| YAML de metric views no validable con biblioteca estándar | T-02 decide: parser mínimo testeado o JSON estructurado + render YAML determinista; sin dependencias nuevas (constitución, regla 1) |

## 8. Coste estimado y presupuesto

Base de cálculo: 0,75 €/h de clúster clásico; en la 015 los runs midieron
~0,042–0,225 € según duración; el warehouse 2X-Small cuesta ~0,43 € por
despertar (10 min facturables).

- **Tokens de IA:** 0 €.
- **DBU de clúster de job** (clúster de job single-node, sin SQL warehouse):
  - T-05 dev: doble run de `genie_ontology` (y un tercero solo si hiciera falta)
    → techo parcial **0,40 €** (≤ 32 min equivalentes a 0,75 €/h).
  - T-07 prod: un run de `genie_ontology` + `ddl --dry-run` (sin segundo run de
    pago) → techo parcial **0,25 €** (~20 min equivalentes).
  - Total DBU: techo ≤ **0,65 €**; estimación esperada ~0,10–0,35 €
    (orientativa, basada en los runs de la 015 de 0,042–0,225 € según duración;
    el techo de 0,65 € es el que acota el presupuesto).
- **Ventanas SQL warehouse:** máximo **3** × ~0,43 € = **1,29 €**:
  - Ventana #1 (T-06): humo acotado del agente de dev (ES/EN).
  - Ventana #2 (T-09): benchmark de 15–20 preguntas en prod (y correcciones
    dentro de la misma ventana).
  - Ventana #3 (T-10): contraste del dato del vídeo y grabación (si no se pudo
    agrupar con la #2; agruparlas ahorra 0,43 €).
- **Techo total operativo:** **≤ 2 €** (0,65 € DBU + 1,29 € SQL = **1,94 €** de
  techo; estimación esperada ~1,4–1,6 €). No hay margen para un run o una
  ventana extra sin aprobación: si se agotan las ventanas, se amenaza el techo o
  aparece un cargo no previsto, se para y se pide aprobación explícita a la
  persona. Todo gasto se anota en `docs/costs.md` con motivo, identificador y
  coste; la factura real/Azure queda `[NO VERIFICADO]` hasta que exista.
- **Genie Agent:** `[NO VERIFICADO]` si el producto tiene algún cargo propio
  distinto del SQL warehouse; cualquier cargo observado se anota en
  `docs/costs.md` y **cuenta contra el techo de 2 €** (si lo amenaza, parar y
  avisar a la persona). En cada ventana se registra lo observado.

## 9. Fases futuras (fuera de esta spec)

- Fuentes de conocimiento externas (Power BI/pbip como knowledge source), si la
  persona lo pide más adelante.
- Publicación/difusión del vídeo y del proyecto (LinkedIn/GitHub) fuera del
  repo; la spec solo deja el guion y la evidencia.
- Ampliación de metric views a más KPIs o a silver/bronze si alguna vez se
  necesita (con nueva aprobación).
