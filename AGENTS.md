# AGENTS.md — Talent Market Lens

## Proyecto
Talent Market Lens es un proyecto que busca generar una plataforma analítica de ofertas de trabajo. Se ejecutan diariamente diferentes scrapers para obtener las ofertas de trabajo y se cargan esas ofertas en Databricks. Se realiza la ELT (databricks_notebooks/) y posteriormente en Power BI se genera un dashboard para analizar los datos (Job_Offers_Dashboard.pbip).

## Datos (Genie Code)
- **Catálogos:** producción `job_offers`; desarrollo `job_offers_dev` (mismo origen de metadatos vía `${var.catalog}`). Usa el catálogo del entorno del notebook abierto, no mezcles tablas de ambos y, ante duda, asume prod.
- **Enrutado:** responde con `gold` (`<catálogo>.gold.*`); en prod parte de `gold.fact_offers` (una fila por oferta, clave `job_id`). `silver` y `bronze` solo para depurar, rastrear origen o reconstruir; no son capa de KPIs.
- **Tablas preferidas:** `fact_offers` (ofertas, salarios en EUR y 19 columnas `ai_*`), `fact_offer_skills` (skills deterministas), `fact_offer_skills_ai` (skills IA con `MustHave`/`Evidence`/`Confidence`) y la vista `v_fact_offer_skills_all` (une ambas con la columna `source`: `regex`/`llm`; un mismo `JobID`+`Skill` puede repetirse, filtra por `source` o deduplica). Puentes de IA: `fact_offer_languages`, `fact_offer_certifications`, `fact_offer_benefits`. Dimensiones: `dim_calendar`, `dim_currency`, `dim_skill_list` (catálogo de categorías parcial), `companies_complete_catalog`. `ops.*` y `v_ai_review_sample` son operación/revisión; `ops.ai_review`, `v_ai_review_sample` y `silver.linkedin_companies` solo existen en prod.
- **Columnas `ai_*`:** las 19 escalares de `fact_offers` son nullables; `NULL` significa sin extracción aceptada o abstención del modelo (no es 0 ni ausencia de oferta). Excepciones: `ai_contract_schedule` infiere `full_time` si no se declara (regla `prompt_v6`); `false` en `ai_salary_mentioned`/`ai_uses_ai` es respuesta real. `ai_confidence` es la confianza mínima (`high`/`medium`/`low`) de los valores aceptados y es `NULL` si no hay extracción o hay abstención total. Contrato activo: `prompt_v6`/`schema_v1`/`llama-3.3-70b` (`ai_prompt_version`, `ai_model`). Las tablas puente de IA solo tienen filas de extracciones `ok`; `v_fact_offer_skills_all` incluye la rama `regex` aunque no haya extracción IA y la rama `llm` solo si la hay.
- **Paridad con Power BI:** el informe lee el export `gold/pbi_export` en prod (`gold/pbi_export_dev` en dev): `fact_offers` con 50 columnas (31 base + 19 `ai_*`), 6 Parquet + `meta.json`, sin tablas puente; el export público web excluye `description_clean`. Para reproducir cifras del informe usa `fact_offers` con el mismo filtro; no uses puentes ni `description_clean` salvo que se pida.
- **Frescura:** el job semanal (domingos 23:00 `Europe/Madrid`) actualiza bronze, silver, extracción IA y reconstruye gold (aunque la IA falle); el dashboard público se publica los lunes 01:00 UTC y falla sin desplegar si `meta.json.data_date` tiene más de 8 días. Es una foto del último run semanal, no tiempo real; `ops.run_metrics` guarda el cierre (frescura, pending files, estado IA).
- **Fuente de verdad y reglas:** las descripciones y tags de catálogo, esquemas, tablas y columnas viven en Unity Catalog y se aplican de forma idempotente desde `databricks_notebooks/catalog_metadata/metadata/` (`catalog.json`, `bronze.json`, `silver.json`, `gold.json`, `ops.json`) con el job `catalog_metadata` (sin schedule; deploy y ejecución manual; ver `docs/RUNBOOK.md`). Este bloque solo enruta y da reglas: no copia columnas ni sustituye UC; para el detalle consulta el comentario/tag en UC o el JSON del esquema. Contexto de fuentes y contrato de datos: `docs/DATA_SOURCES.md`; gobierno de la IA (013): `docs/ai/governance.md`.
- **Gobierno y privacidad:** `description_clean` es texto interno del posting (`sensitivity=internal`): no lo expongas en el export web/dashboard público ni lo pegues en respuestas o logs; para analítica usa `skills` y `ai_*`. Los tags `sensitivity` señalizan gobierno, no ocultan valores. No escribas secretos, SAS, tokens, correos, teléfonos, PII ni valores reales de ejemplo en comentarios, metadata ni salidas. No despiertes el SQL warehouse: usa CLI/API de solo lectura o notebooks en el clúster del job; cada despertar del warehouse 2X-Small cuesta ~0,43 € (10 min facturables).
- **Ontología de Genie (spec 016):**
  - **Métricas canónicas (metric views certificadas):** `offer_volume`, `offer_work_mode`, `offer_salary`, `offer_skills`, `offer_ai_adoption` y `offer_monthly_trend` (KPIs; detalle en gold certificado; `NULL` de IA ≠ `false`).
  - **Agente Genie:** `talent_market_lens` en dev (`job_offers_dev.gold`) y prod (`job_offers.gold`) desde `databricks_notebooks/genie_ontology/agents/`; 17 objetos (11 tablas/vistas gold certificadas + 6 metric views), ES/EN.
  - **Frescura y uso:** snapshot semanal (`data_date` de `gold/pbi_export/meta.json` y `benchmark/parity.json`); importes anuales EUR; solo gold certificado + metric views, sin texto interno ni PII; tolerancias: recuentos exactos, % ±0,1 pp, EUR ±1 €.

## Comandos
- Ejecutar el ciclo diario (igual que la tarea programada): `powershell.exe -NoProfile -ExecutionPolicy Bypass -File ".\scrapers-pipeline\run_pipeline_supervised.ps1"`. El supervisor lanza `run_scrapers_and_upload.ps1` con transcripción y, si el run no cierra con `Fin pipeline`, deja evidencia, espera de forma acotada a los wrappers de la fecha y ejecuta la recuperación; si la espera expira o la recuperación no puede ejecutarse o cerrar, el run queda `pending` para el arranque siguiente.
- Recuperación manual de un run truncado (requiere `LANDING_SAS_TOKEN` y AzCopy; no relanza scrapers):
    - En seco, sin subir ni cerrar nada: `powershell.exe -NoProfile -ExecutionPolicy Bypass -File ".\scrapers-pipeline\recover_and_upload.ps1" -Date <YYYY-MM-DD> -DryRun`
    - Real: `powershell.exe -NoProfile -ExecutionPolicy Bypass -File ".\scrapers-pipeline\recover_and_upload.ps1" -Date <YYYY-MM-DD>`
    - `-PlanJson <ruta>` recupera desde un plan ya generado (`python -m verification.recovery plan`, desde `scrapers-pipeline`); sin `-Date` ni `-PlanJson` se recorre el histórico completo (uso manual). La automatización (reconciliación al arrancar y supervisor) ya invoca el ejecutor con `-Date`.
- Estado del run y evidencia: `scrapers-pipeline/logs/run_state/<YYYY-MM-DD>.json` con `status` `pending`/`closed`. Ante un cierre anómalo el supervisor escribe `logs/run_state/<fecha>.abort.json` y la transcripción `logs/transcript-<fecha>.log`; el cierre normal queda en `logs/upload-<fecha>.log` (`Fin pipeline`). Desde la 014, el run nocturno (con `-SuspendWhenDone`, solo lo pasa la tarea programada) deja además `logs/suspend-<fecha>.json` con la decisión de despertar/suspensión; un run manual nunca suspende la máquina.
- Reparación de scrapers caídos (spec 004): comando `/repair` para el flujo completo, o la CLI desde `scrapers-pipeline/`:
    - Refresco del diagnóstico (paso 0): `python -m verification.verify_run --offline`.
    - CLI de reparaciones: `python -m repair.cli targets|brief|threshold|quality|record`.
- Bundle (Databricks Asset Bundles): `databricks bundle validate -t dev|prod --profile <perfil>`, `databricks bundle deploy -t dev|prod --profile <perfil>` y `databricks bundle summary -t <target> --profile <perfil>`. El deploy **no ejecuta** el job: solo sube ficheros y actualiza su definición.
- Job de producción y web: el job se ejecuta **los domingos a las 23:00** (`Europe/Madrid`); el dashboard público se publica **los lunes a las 01:00 UTC** (`.github/workflows/dashboard.yml`) y falla sin desplegar si `meta.json.data_date` tiene más de 8 días.
- Informe Power BI: lee `gold/pbi_export` (6 Parquet + `meta.json`; `fact_offers` con **50 columnas**: 31 actuales, incluida `description_clean`, + 19 `ai_*`; sin tablas puente) en modo Import con una **SAS de solo lectura** en las credenciales del dataset; el SQL warehouse debe estar `STOPPED`. El export lo escribe la tarea `Build_Report_Export` en la misma ejecución del job.
- Extracción IA (spec 013): tarea `AI_Description_Extraction` tras las 4 silver (timeout 600 s; `Gold_Complete_Catalog` con `run_if: ALL_DONE`; `ai_max_workers=4`, `ai_cap_run_eur=0.25`), contrato `prompt_v6`/`schema_v1`/`llama-3.3-70b` con `MAX_TOKENS=5000` y `version_id` determinista; 19 escalares `ai_*` + 4 puentes + vista `v_fact_offer_skills_all` en gold; export PBI con 50 columnas; cap 0,25 €/run y ≤ 1 €/mes, cola `queued`, fail-soft `degraded`; CLI `python databricks_notebooks/ai_extraction/cli.py` (`contract --check`, `validate`, `eval`, `cost`, `metrics --last`, `convergence --check`, `docs --check`); guía `docs/ai/governance.md` y spec `specs/013-Governed-AI-Extraction/`.
- Coste: `docs/costs.md` es el registro. Medir con Azure Cost Analysis y la Account Console (gratis); un despertar del warehouse 2X-Small cuesta ~0,43 € (10 min facturables).
- Tests: No hay tests generales. Cada scraper tiene su propio test, y los notebooks de Databricks tienen el suyo. Los `tests` de los scrapers **no se pueden lanzar en un solo comando**: cada uno es un paquete llamado `tests` y colisionan (`ModuleNotFoundError: No module named 'tests.test_browser'`). Uno por comando, desde la raíz:
    - Tests scrapers: `python -m pytest indeed_jobs_scraper/tests -q`, `python -m pytest infojobs_jobs_scraper/tests -q`, `python -m pytest linkedin_jobs_scraper/tests -q` y `python -m pytest multi_site_job_scraper/tests -q` (497 tests en total)
    - Test databricks: `python -m pytest databricks_notebooks/tests -q`
    - Pipeline, diagnóstico y reparaciones (desde la raíz del repositorio): `python -m pytest scrapers-pipeline/tests -q`

## Estilo y convenciones
- Solo biblioteca estándar (pytest únicamente para tests). Excepción aprobada:
  `pypdf` solo para extracción del PDF del CV en `databricks_notebooks/cv_recommender`
  (CLI local `cv-match`), con import perezoso.
- Los datos deben estar en inglés; mensajes de usuario en español.

## Reglas
- Lee docs/constitution.md y la spec activa antes de tocar código.
- No modifiques archivos dentro de specs/ salvo petición explícita.
- Si modificas algo importante del proyecto, que no concuerda con la spec, debes modificar la spec correspondiente.
- El job de producción lo gestiona el bundle (`edit_mode: UI_LOCKED`): no se edita en la UI. Para pausar o reanudar, se cambia `pause_status` en el target `prod` de `databricks.yml` y se despliega.
- CI del bundle: validación en PR/push (`.github/workflows/databricks-bundle-validate.yml`) y deploy de dev manual por dispatch con aprobación (`.github/workflows/databricks-bundle-deploy-dev.yml`); producción siempre manual y validada.
- Rollback de producción: procedimiento, IDs y registro en `specs/007-ELT-As-Code/cutover.md`; el job manual pausado (`704156530681034`) se conserva como vía de vuelta.
- No despertar el SQL warehouse sin avisar del coste. Cada despertar son 10 min facturables (~0,43 € en 2X-Small); para consultas ad hoc, agruparlas en una sola ventana o usar un notebook en el clúster del job.
- La SAS del informe (`PBI_EXPORT_SAS`) vive en Power BI Desktop; nunca en el repositorio, logs ni capturas.
- El informe no se valida con SQL: se valida con un refresh completo y el warehouse `STOPPED` antes y después (historial SQL sin consultas en la ventana).

## Specs gobernadas (desde la 013)
- Cada spec nace con `spec.md` (criterios EARS y comando verificable por RF),
  `plan.md` (arquitectura, riesgos y presupuesto de coste) y `tasks.md` (cada
  tarea ligada a un test o una métrica), y sigue el protocolo de 7 pasos:
  1. `spec.md`: criterios EARS y un comando verificable por requisito.
  2. `plan.md`: arquitectura, riesgos y presupuesto de coste con escenarios.
  3. `tasks.md`: cada tarea ligada a un test o una métrica, con comando,
     evidencia y presupuesto.
  4. `implementer`: escribe el código y los tests respetando la constitución y
     puede ejecutar la prueba en vivo; no verifica su propio trabajo.
  5. `verifier` independiente en contexto fresco: revisa el diff de la tarea
     contra `spec.md`, `plan.md` y `tasks.md` y emite hallazgos con severidad
     (`BLOQUEANTE`, `MAYOR`, `MENOR`) y evidencia; no modifica código ni usa
     red; solo lee, ejecuta tests locales sin red y materializa su informe
     `verifier-T-XX.md`.
  6. Convergencia: `convergence.md` de la spec mantiene la matriz
     `RF → comando → evidencia → estado` y su comando de convergencia
     declarado sale 0; la spec no se cierra hasta que todas las filas estén en
     verde o con desviación aprobada. Los RF con comprobación real pendiente
     quedan `En curso` con nota `[NO VERIFICADO]` hasta su tarea de cierre.
  7. Merge humano y push: el commit local es el checkpoint; el push de la rama
     se hace sin petición explícita previa (si durante el desarrollo surge una
     duda que deba resolver la persona, se le pregunta y, tras su respuesta y
     aplicarla, se realiza el push); el merge a `main`, el tag y el borrado de
     la rama solo se hacen con petición explícita de la persona.
- Antes de cerrar una tarea: criterios EARS en verde, tests en verde, cero
  hallazgos `BLOQUEANTE` abiertos, revisión del diff por `verifier` en contexto
  fresco y commit atómico; los hallazgos `MAYOR`/`MENOR` se corrigen o se
  registran con responsable y tarea posterior.
- Al cerrar cada grupo de tareas (~5), parar y revisar `git log -p` del grupo
  contra la spec activa; en los puntos de parada no continuar sin petición
  explícita de la persona.
- Si la comprobación real de cierre falla, se corrige dentro de la misma spec y
  su rama y se repite; no se abre una spec nueva para parchear un objetivo
  incumplido de otra.
- Las evidencias y decisiones viven en `specs/NNN-.../` (`evidence.md`,
  `evidence/`, `verifier-T-XX.md`, `convergence.md`) sin secretos ni PII; los
  costes reales no verificados se marcan `[NO VERIFICADO]`; la política de push
  (sin consentimiento previo; dudas a la persona y push tras su respuesta) y de
  merge a `main`, tag y borrado de la rama (solo con petición explícita) es la
  del paso 7.

## Commits
- Un commit atómico por tarea completada, cuando su comprobación pasa (tests en verde).
- Mensaje convencional (`feat`/`fix`/`test`/`docs`/`chore`) con la intención y la tarea (p. ej. `feat(verification): T-14 regla de progreso`).
- Si un commit necesita "y" para describirse, divídelo con `git add -p`.
- El commit local es un checkpoint; el push de la rama a `origin` se hace sin petición explícita previa (si surge una duda que deba resolver la persona, se le pregunta y se hace el push tras aplicar su respuesta). El merge a `main`, el tag y el borrado de la rama solo se hacen con petición explícita de la persona.
- Al cerrar cada grupo de tareas (~5), detente y revisa `git log -p` del grupo contra la spec activa.

## Ramas y flujo de trabajo
- Una rama por spec: `spec/<NNN>-<nombre-corto>` (p. ej. `spec/001-verify-scrapers-run`). Se crea desde `main` al iniciar la spec.
- El trabajo de cada spec se hace en un **worktree** en una carpeta hermana del clon principal (p. ej. `../talent-market-lens-006`), nunca dentro del árbol de otro worktree: así no ensucia `git status`, no choca con `specs/` ni peligra con limpiezas accidentales.
- Antes de crear una spec, comprueba en `specs/` que su número no esté ya en uso: los números de spec no se reutilizan ni se crean duplicados (si existen 001 y 002, la siguiente es 003).
- Todo el trabajo de una spec (código, tests y actualización de `specs/`) ocurre en su rama.
- `main` solo recibe merges de ramas de spec o de reparación (`repair/`); no se commitea directamente en `main`.
- El push de la rama a `origin` se hace sin petición explícita previa para respaldar y dejar historial visible; si surge una duda que deba resolver la persona, se le pregunta y se hace el push tras aplicar su respuesta. El merge a `main`, el tag y el borrado de la rama solo se hacen con petición explícita de la persona.
- Fusionar a `main` con las tareas cerradas y los tests en verde (`git switch main`, `git pull`, `git merge --no-ff spec/<...>`) es un **checkpoint**, no el cierre: la rama **no se borra y no se etiqueta** todavía.
- Una spec se **cierra** (etiquetar `git tag -a spec-NNN -m "spec NNN completada"` y borrar la rama) solo cuando su **comprobación real** funciona, no solo los tests. Si la comprobación real falla, se corrige dentro de la misma spec y su rama, y se repite.
- El worktree de la spec se elimina (`git worktree remove <ruta>`) al **cerrar** la spec (tag y borrado de rama); el merge a `main` no lo elimina, solo lleva consigo los documentos de `specs/`.
- Los defectos de implementación o de tests detectados al verificar una spec se corrigen en esa misma spec; no se abre una spec nueva para parchear el objetivo incumplido de otra.
- Cada reparación de scraper vive en su rama `repair/<fuente>-<YYYYMMDD>` (p. ej. `repair/infojobs-20261005`), creada desde `main` (mientras el proceso de la 004 no esté fusionado, desde la rama de esa spec, porque el proceso vive en ella). Su registro versionado queda en `repairs/<YYYYMMDD>-<fuente>/` (índice en `repairs/README.md`, historial en `repairs/history.json`). El push de la rama requiere la validación explícita de la persona (RF-12).

## Sesiones por tarea
- Cada tarea (`T-XX`) se ejecuta en una **sesión independiente y nueva** en el worktree de su spec, con el agente `orchestrator` y un encargo acotado (spec, `plan.md`, tarea de `tasks.md`, decisiones cerradas y enlaces a evidencia).
- **Regla dura (una tarea = una sesión):** cuando una tarea cierra (commit atómico, `tasks.md` marcada, `convergence.md` y `evidence.md` actualizados), su sesión queda **terminada** y **no se encadena otra tarea en ella**, aunque la persona pida «continúa con la siguiente tarea». Ante esa petición, el orquestador **no implementa nada más en la sesión actual**: comprueba que la tarea previa está cerrada (commit atómico, documentos actualizados y `git status` limpio en el worktree) y la dependencia/punto de parada de `tasks.md`, **crea una sesión nueva** (`opencode.session.create` con `agent: orchestrator` y el directorio del worktree) con el encargo acotado de la nueva tarea (spec, `plan.md`, bloque de `tasks.md`, decisiones cerradas, enlaces a evidencia y límites de alcance) y le pasa el control; en la sesión actual solo deja constancia del traspaso. Solo se ejecuta otra tarea en la misma sesión si la persona lo pide expresamente para **reabrir o corregir la misma tarea** (correcciones de una tarea ya abierta), nunca para iniciar una tarea distinta.
- Motivo: el contexto acumulado de la tarea cerrada (diff, hallazgos de `verifier`, decisiones de corrección) sesga la implementación y la revisión independiente de la siguiente; la sesión nueva es parte del control de calidad, no una formalidad.
- Dentro de esa sesión, `implementer` y `verifier` arrancan en contexto fresco por tarea; no se reutilizan sesiones de subagentes de tareas anteriores. Las correcciones de una misma tarea sí pueden continuar en su sesión.
- La sesión de una tarea se da por terminada al hacer su commit atómico y actualizar `convergence.md`; la siguiente tarea abre una sesión nueva.

## Al terminar cualquier tarea
- Verifica mediante los tests establecidos que no hay errores.
- Al cerrar una spec, ejecuta además su comprobación real (en la 001, la CLI contra la landing real) y registra el resultado; la spec no se cierra hasta que esa comprobación funcione.
- Si el cambio toca el job o el informe, comprobar que el warehouse sigue `STOPPED` y anotar el coste del run en `docs/costs.md`.
