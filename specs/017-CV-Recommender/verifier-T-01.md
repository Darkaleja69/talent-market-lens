# Informe del verificador independiente — T-01 (spec 017) — re-verificación

- **Fecha:** 2026-12-26
- **Rama / worktree:** `spec/017-cv-recommender` · `talent-market-lens-017`
- **Base:** `bb000cd` (`docs(cv): apertura de la spec 017 recomendador de CV`)
- **Naturaleza de esta revisión:** segunda verificación en contexto fresco de T-01 tras corregir los hallazgos del informe anterior `verifier-T-01.md`. Sustituye a ese informe.
- **Alcance revisado (solo el diff de T-01 y su continuación documental):**
  - Modificados (`git diff`): `specs/017-CV-Recommender/spec.md`, `specs/017-CV-Recommender/plan.md`, `specs/017-CV-Recommender/tasks.md` (+201 / -126 líneas; solo hunks documentales dentro de la spec).
  - Nuevos sin seguimiento: `specs/017-CV-Recommender/evidence.md` y `specs/017-CV-Recommender/evidence/t01-gobierno.md` (690 líneas).
  - Sin modificar: `specs/017-CV-Recommender/convergence.md`, código, tests, workflows, `AGENTS.md` ni nada fuera de `specs/017-CV-Recommender/`.
- **Naturaleza de la tarea:** documental; T-01 no define test ni comando de ejecución (`tasks.md:77-114`). No hay tests que ejecutar para T-01.

## Veredicto

**PASA** — **sin BLOQUEANTE y sin MAYOR abierto.** El `MAYOR` previo (decisiones de PDF CLI v1 y `numpy` aprobado sin reflejar en `spec.md`/`plan.md`/`tasks.md`) queda **resuelto y alineado** en los tres documentos y en la evidencia. Los 2 `MENOR` previos (`% de ofertas con ≥1 skill catalogada` y refinamientos del contrato público) quedan **resueltos**. Quedan 2 `MENOR` documentales no bloqueantes (uno es traspaso al orquestador para la actualización de `convergence.md`; otro es una ambigüedad de redacción en T-10) y 4 `INFO` editoriales, ninguno impide cerrar T-01. La tarea **no se cierra con este informe**: falta la revisión de la persona y que el orquestador actualice `convergence.md` y marque T-01 (correcto: `tasks.md:77` sigue sin marcar y `convergence.md` está intacto). **Salvo la revisión de la persona y el traspaso a `convergence.md`, T-01 cumple para cerrar y commitear.** No hice commit ni modifiqué código.

## Comprobaciones ejecutadas (solo lectura local; sin red, sin Databricks, sin SQL, sin runs)

- `git status --porcelain=v1 -uall`: únicamente `M spec.md`, `M plan.md`, `M tasks.md`, `?? evidence.md`, `?? evidence/t01-gobierno.md`, `?? verifier-T-01.md` (este informe). Nada fuera de `specs/017-CV-Recommender/`.
- `git diff --stat`: 3 ficheros modificados, +201/-126. `git diff --check`: sin errores de espacios.
- Revisión completa del `git diff` de `spec.md`, `plan.md`, `tasks.md` (todos los hunks: 13 en `spec.md`, 13 en `plan.md`, 14 en `tasks.md`) y lectura completa de `evidence.md`, `evidence/t01-gobierno.md`, `convergence.md`, `docs/constitution.md` y del informe previo `verifier-T-01.md`.
- `grep` de contradicciones residuales (`fuera de v1`, `salvo aprobación`, `si se aprueba`, `condicional`, `propuestas`, `confirmar en T-01`, `numpy…solo si`) y de contrato público (`title`, `company_name`, `fact_offer_skills_ai`, `v_fact_offer_skills_all`).
- Escaneo local de PII/secretos (correos, SAS con valor, `AccountKey=`, `Bearer`, `dapi`/`dose`, claves privadas, hashes/hex largos, JWT, rutas locales) sobre los 3 modificados y los 2 nuevos: limpio. Único hit: `-----BEGIN` en `evidence/t01-gobierno.md:271`, que es un literal de la denylist documentada (no una credencial).
- `convergence.md`: sin cambios en `git status`; matriz con todas las filas en `Pendiente` (`convergence.md:35-50`).
- `tasks.md:77`: T-01 sigue `- [ ]` (sin marcar).
- No se ejecutó ningún test: T-01 es documental y no define test/comando (`tasks.md:77-114`; `evidence.md:9-10`). No se invocó red, CLI Databricks, SQL, jobs ni runs.

## Resolución de los hallazgos previos

| Hallazgo previo | Estado | Evidencia |
|---|---|---|
| `MAYOR` — PDF CLI v1 y `numpy` aprobado no estaban en `spec.md`/`plan.md`/`tasks.md` | **RESUELTO** | `spec.md:7-9,25-33,43-48,267-277,290-298,326-348,354-355,370-372`; `plan.md:57,84-111,124-132,198-217,262-264,290-316,320-321`; `tasks.md:6-24,99-109,172-182,254-259,334-344,357-362,388-412,504-521`; `evidence/t01-gobierno.md:16-19,36-40,641-654,685-689`. Sin contradicciones residuales en `spec.md`/`plan.md`/`tasks.md` (verificado con grep; solo queda la nota obsoleta de `convergence.md:25-29`, fuera del diff por instrucción, y nits INFO abajo). |
| `MENOR` — `% de ofertas con ≥1 skill catalogada` sin medir | **RESUELTO** (marcado `[NO VERIFICADO]` con cota, procedimiento y tarea) | `evidence/t01-gobierno.md:328` (fila `[NO VERIFICADO]`, cota superior 38 074 = 97,9 %), `:607-616` (explicación: 016 solo da pares; procedimiento `COUNT(DISTINCT JobID)` sobre `fact_offer_skills JOIN dim_skill_list`), `:630` (fila §7, T-04/T-05, coste 0 €, sin SQL); `tasks.md:106-109` (T-01 lo marca `[NO VERIFICADO]` si no se deduce) y `tasks.md:179-182` (T-04 mide offline el % de ofertas con ≥1 skill catalogada y cobertura salarial por segmento); `evidence.md:10`. Aritmética de la cota correcta (38 074 / 38 886 = 97,9 %). |
| `MENOR` — refinamientos del contrato (solo `fact_offer_skills`; BM25 sin `title`/`company_name`) no alineados con `plan.md` | **RESUELTO** | `plan.md:84-91` (`OfferProfile` sin `title`/`company_name` serializados; solo presentación desde el export), `plan.md:124-128` (v1 público solo `fact_offer_skills` + `dim_skill_list`; rama IA fuera del camino público v1), `plan.md:129-132` (BM25 con vocabulario cerrado de skills canónicas + `role_category`/`seniority`/`country`/`work_mode`, sin `title`/`company_name` ni texto libre); `tasks.md:173-177` (T-04 alineado); `evidence/t01-gobierno.md:120,137,675-679` coherentes. |

## Decisiones confirmadas (verificación punto por punto)

| Decisión | spec.md | plan.md | tasks.md | evidence |
|---|---|---|---|---|
| v1 página pública + CLI local | `:25-26` | `:290-297` (§7.1) | `:15-16,98-103` | `t01-gobierno.md:28` |
| LLM T-12 opcional incluido, off por defecto, solo CLI, redacción PII, citas obligatorias, abstención, cap ≤ 0,05 €/llamada + ≤ 1 €/mes compartido con 013 | `:38-42,290-298,341-345,370-372` | `:211-217,282,298-301` | `:8-10,17-19,388-412` | `t01-gobierno.md:29` |
| `numpy` aprobado (entrenamiento/features) + camino puro en stdlib de respaldo | `:27-33,326-329,352-355` | `:133-138,262,302-306,320-321` | `:19-20,101-102,172-174,254-256` | `t01-gobierno.md:30,385-403,649-654` |
| PDF: prueba por CLI en v1 → objetivo final navegador con `pdf.js` vendorizado (dependencia Python justificada/aprobada si aplica; sin CDN para el CV) | `:43-48,267-277,334-340` | `:57,196-210,264,307-310` | `:20-22,334-344,357-362` | `t01-gobierno.md:31,514-535,635-636,641-648` |
| Umbrales (`recall@10`, `precision@5`, cobertura, abstención) en T-05 tras línea base | `:49-51,211-219` | `:311-314` | `:22,195-215` | `t01-gobierno.md:32,590-597` |
| Vídeo/demo en T-13/T-15 | `:51` | `:315-316` | `:23-24` | `t01-gobierno.md:33` |
| Presupuesto ≤ 2 € / 0 ventanas SQL warehouse / warehouse `STOPPED` / 0 € serving / 0 € tokens por defecto | `:52-59` | `:270-288,292-294` | `:6-13,23-24,504-521` | `t01-gobierno.md:34,566-577` |

Registradas como «confirmadas por la persona el 2026-12-26» en `spec.md:7-9`, `tasks.md:15-24`, `plan.md:290-316` y `evidence/t01-gobierno.md:24-34`; el traspaso documental está cerrado y la evidencia lo describe en `evidence/t01-gobierno.md:36-40,641-648,685-689`.

## Criterio por criterio (T-01, `tasks.md:77-114`)

1. **Decisiones cerradas y registradas: CUMPLE.** Ver tabla anterior; las 6 decisiones y el presupuesto están en `spec.md`/`plan.md`/`tasks.md` y en `evidence/t01-gobierno.md:24-34`. La confirmación verbal de la persona en sí queda `[NO VERIFICADO]` (no imputable al diff).
2. **Modelo de amenaza y privacidad: CUMPLE.** `evidence/t01-gobierno.md:42-102` (flujo CLI/navegador en memoria, redacción antes de salida/llamada opcional, sin persistencia en repo/Delta/logs/evidencia/storage/cookies, sin red con el CV, amenazas/controles); coherente con `spec.md:34-37,89-107`.
3. **Contrato inicial de datos/artefacto con allowlist/denylist: CUMPLE.** `evidence/t01-gobierno.md:104-279` (`OfferProfile`, `CvQuery`, `Recommendation`, `EvalReport`, `ModelArtifactMeta`; separación versionado/público y hashes `:179-202`; allowlist `:204-247`; denylist `:249-279`) y alineado con `plan.md:81-118`, `spec.md:167-175`. `description_clean` fuera del camino público (`:94,116,120,249-279,675-679`).
4. **Línea base sin coste: CUMPLE.** `evidence/t01-gobierno.md:294-367` (snapshot `data_date 2026-12-16`, cifras de 016/parity, variables dev/prod, sin SQL/export descargado); el `% de ofertas con ≥1 skill catalogada` queda `[NO VERIFICADO]` con cota, procedimiento y T-04/T-05 (`:328,607-616,630`; `tasks.md:106-109,179-182`).
5. **Spikes documentales con `[NO VERIFICADO]`: CUMPLE.** `evidence/t01-gobierno.md:369-577` (DBR 17.3/`numpy`/`mlflow` `:371-403`; MLflow/UC registry `:405-441`; tarea en `elt` < 1 800 s `:443-475`; `dashboard.yml`/`EXPORT_FILES` `:477-512`; `pdf.js` `:514-535`; `ops.*` `:537-564`) y tabla de pendientes con verificación prevista `:618-637`. Sin contradicción con el repo (referencias ya cotejadas en la primera verificación y no alteradas).
6. **Línea base de evaluación: CUMPLE.** `evidence/t01-gobierno.md:579-616` (ES/EN, 95 skills/7 categorías, banco sintético y métricas previstas, `thresholds_v1.json` en T-05 sin inventar cifras, artefacto 1–2 MB / techo 2 MiB) y `spec.md:326-329,354-355,356-361`.
7. **Coste 0 € y sin red/SQL/runs/jobs en el diff: CUMPLE por construcción; ejecución `[NO VERIFICADO]`.** Diff solo documental; `evidence.md:9-10` declara método sin red/SQL/CLI y coste 0 €; no hay comandos de red ni resultados de runs. No puedo demostrar a posteriori qué comandos ejecutó el implementador (ver pendientes).
8. **Sin secretos/PII: CUMPLE.** Escaneo local limpio salvo literales de la denylist en `evidence/t01-gobierno.md:265-271` (documentación de patrones, no credenciales) y el endpoint de blob ya existente en el repo en `evidence/t01-gobierno.md:481-483` (no es secreto; ver observaciones).
9. **Alcance del diff: CUMPLE.** Solo `spec.md`, `plan.md`, `tasks.md` (modificados) y `evidence.md`, `evidence/t01-gobierno.md` (nuevos) dentro de `specs/017-CV-Recommender/`; `convergence.md` intacto; ninguna modificación de código/workflows/`AGENTS.md`. Añadir una fila nueva a `evidence.md` (`evidence.md:10`) es coherente con la convención de evidencia (`tasks.md:35-38`).
10. **Comprobación de cierre de T-01 (revisión de persona) y traspaso a `convergence.md`: PENDIENTE / `[NO VERIFICADO]`.** Correcto que `tasks.md:77` siga sin marcar y que `convergence.md` quede intacto hasta la actualización del orquestador tras este informe.

## Hallazgos del diff (severidad y evidencia)

- `MENOR` — `convergence.md:25-29` — La nota «Decisiones de arranque (propuestas, a confirmar en T-01)» mantiene `numpy solo si T-01 lo justifica y la persona lo aprueba` y «PDF en CLI fuera de v1 salvo aprobación», en contradicción con las decisiones ya confirmadas (`spec.md:27-48`). No es imputable a este diff (`convergence.md` quedó intacto por instrucción); **actualizar esa nota** en la actualización de `convergence.md` que haga el orquestador tras este informe. Responsable: orquestador (actualización de `convergence.md`).
- `MENOR` — `tasks.md:343-344` — La prueba de PDF de T-10 se condiciona con «(si se implementa la vía PDF)», cuando la decisión confirmada es «se prueba el PDF por CLI en v1» (`spec.md:43-48,267-277,334-337`; `plan.md:307-310`). Aclarar la redacción (la prueba con PDF sintético sin PII es obligatoria en la vía CLI de T-10; lo abierto es la dependencia/vía técnica en T-02/T-10). Responsable: T-02/T-10.
- `INFO` — `plan.md:85-86` — «`skills` (canónicas del puente determinista con `source`/peso si aplica)»: `fact_offer_skills` solo tiene `JobID`,`Skill` (sin `source`; `source` es de `v_fact_offer_skills_all`, fuera de v1, `evidence/t01-gobierno.md:117,120,134`). Aclarar en T-02/T-04 que el peso es opcional del modelo y que no hay columna `source` en el puente determinista.
- `INFO` — `plan.md:174-176` — «El plan de T-01 confirma API/versión y si el registry de UC está disponible»: T-01 lo dejó `[NO VERIFICADO]` y lo difirió a T-06/T-07 (`evidence/t01-gobierno.md:405-441,618-630`). Ya está acotado en `plan.md:320-324,331-332`; ajustar la frase en la próxima pasada documental.
- `INFO` — `spec.md:281` — Dice `vendoreado` frente a `vendorizado` en el resto (`spec.md:46,339`; `plan.md:205,264,309`; `tasks.md:22,360`; `evidence/t01-gobierno.md:31,71,514-524,648`). Unificar ortografía (cosmético).
- `INFO` — `spec.md:290-298` — Línea muy larga en RF-14 (`*Verificable con:*` unido al párrafo); cosmético, no afecta contenido.

## Cambios de los que debo enterarme

- **`spec.md` (modificado):** cabecera pasa de «decisiones propuestas» a «confirmadas por la persona el 2026-12-26» con v1 página+CLI, `numpy` aprobado, LLM incluido en T-12 con caps ≤ 0,05 €/llamada y ≤ 1 €/mes compartido con 013 y off por defecto, PDF CLI v1 → navegador con `pdf.js`, umbrales T-05 y vídeo T-13/T-15; RF-11 matiza que el artefacto es `recommender.json` con `meta.json` en la copia versionada; RF-12 incluye PDF probado en v1; RF-14 aprobada con caps explícitos y solo CLI; criterios 1, 3, 4 y 5 reescritos en consecuencia; `[NO VERIFICADO]` al abrir actualizado (`numpy` aprobado con fallback puro; mediciones exactas en T-04/T-05; presupuesto LLM aprobado con factura real `[NO VERIFICADO]`).
- **`plan.md` (modificado):** diagrama §2; `OfferProfile` sin `title`/`company_name` serializados y con `employment_type`/`source_scraper`; artefacto con techo duro **≤ 2 MiB (2 097 152 bytes)** y campos extra (`ranking_version`, `thresholds_version`, `embedding_dim`, `seed`, `gate_status`, `gate_metrics`, `content_sha256`); `meta.json` solo en copia versionada; §2.3 solo `fact_offer_skills` + `dim_skill_list` en v1 y BM25 sin `title`/`company_name`; §2.6 CLI con prueba PDF v1 y LLM con caps compartidos; §5 riesgos actualizados (`numpy` aprobado, PDF CLI v1); §6 presupuesto LLM confirmado; §7 decisiones confirmadas; §8 `[NO VERIFICADO]` de `numpy`.
- **`tasks.md` (modificado):** cabecera con decisiones confirmadas y presupuesto; T-01 con la alineación y el `[NO VERIFICADO]` del % de ofertas con ≥1 skill; T-04 con contrato público v1 y medición offline del % y cobertura salarial; T-07 con fallback puro si falta `numpy` separado de la alternativa MLflow; T-10 con prueba PDF v1; T-11 con `pdf.js` y validación ampliada del workflow (allowlist/denylist, hash, ≤ 2 MiB); T-12 con caps ≤ 0,05 € / ≤ 1 € mes compartido (`month_to_date_eur`).
- **`evidence.md`:** nueva fila de continuación de T-01 (`evidence.md:10`) con resultado, identificador y coste 0 €, sin PII/secretos.
- **`evidence/t01-gobierno.md`:** nota de coherencia documental (`:36-40`); §4.2 añade la fila `[NO VERIFICADO]` de ofertas con ≥1 skill (`:328`); §6 añade la explicación/procedimiento (`:607-616`); §7 añade la fila de verificación T-04/T-05 (`:630`); §8 actualiza los puntos 1, 2, 7, 8, 9 (`:641-690`). Sin cambios en el resto del contrato.
- **Pendientes `[NO VERIFICADO]` que siguen vigentes:** warehouse vivo `STOPPED`, disponibilidad de `numpy`/`mlflow` y registry UC en DBR 17.3, permisos `ops.recommender_runs`, duración real del job, `dashboard.yml`/Pages, `pdf.js` real, vía técnica PDF CLI, cobertura exacta de ofertas con ≥1 skill, tamaño real del artefacto, métricas/umbrales y facturas reales (`evidence/t01-gobierno.md:618-637`).

## Fallos y riesgos

- **Hechos verificados:** diff documental de 3 ficheros modificados (+201/-126) + 2 nuevos dentro de `specs/017-CV-Recommender/`; `convergence.md` intacto y T-01 sin marcar; MAYOR y 2 MENOR previos resueltos con evidencia; decisiones confirmadas coherentes en `spec.md`/`plan.md`/`tasks.md`; escaneo de PII/secretos sin hallazgos reales; sin cambios fuera de la spec.
- **Riesgos/suposiciones:** la confirmación real de la persona no puedo verificarla (solo que está registrada); la nota obsoleta de `convergence.md:25-29` debe corregirse en cuanto el orquestador actualice la matriz para evitar deriva documental; la ambigüedad de `tasks.md:343-344` debe cerrarse en T-02/T-10; la disponibilidad de `numpy`/`mlflow`/registry y demás pendientes siguen siendo suposiciones ya marcadas `[NO VERIFICADO]`; `requirements.txt` no declara `numpy`/`mlflow` (se decidirá en T-04/T-06).

## Qué no se pudo comprobar (`[NO VERIFICADO]`)

- `[NO VERIFICADO]` Confirmación verbal/escrita de la persona sobre las 6 decisiones y el presupuesto (la evidencia lo afirma; compruebo que está registrado y alineado).
- `[NO VERIFICADO]` Historial real de comandos: que la continuación de T-01 no usara red, CLI Databricks, SQL, jobs, runs ni deploy; el diff es documental y no deja rastro ejecutable.
- `[NO VERIFICADO]` Estado vivo del SQL warehouse `STOPPED` antes/después (no se ejecutó `databricks warehouses list`).
- `[NO VERIFICADO]` Versiones/disponibilidad reales de `numpy`/`mlflow`, registry UC/alias, permisos `ops.*`, duración real del job, `dashboard.yml`/Pages y `pdf.js` real (previstos en T-04/T-05/T-06/T-07/T-08/T-10/T-11/T-12/T-14).
- `[NO VERIFICADO]` `% exacto de ofertas con ≥1 skill catalogada` y cobertura salarial por segmento distintos de los agregados de 016 (T-04/T-05; `evidence/t01-gobierno.md:607-616,630`).

## Observaciones sin severidad

- La URL de endpoint de almacenamiento en `evidence/t01-gobierno.md:481-483` ya figura en `.github/workflows/dashboard.yml`; no es secreto ni PII (igual que en la primera verificación).
- Los literales de denylist en `evidence/t01-gobierno.md:265-271` (`sig=`, `sv=`, `sp=r`, `AccountKey=`, `Bearer `, `dapi`/`dose`, `-----BEGIN`) son documentación de patrones; pueden disparar falsos positivos en escáneres ingenuos de secretos.

## Cierre

Sin `BLOQUEANTE` ni `MAYOR` abierto. `MENOR` abiertos: 2, ambos documentales y no bloqueantes (`convergence.md:25-29` a corregir por el orquestador al actualizar la convergencia; `tasks.md:343-344` a aclarar en T-02/T-10). `INFO`: 4 editoriales. **T-01 cumple para cerrar y commitear en cuanto la persona revise las decisiones y el orquestador actualice `convergence.md` y marque T-01**, sin modificar código. No hice commit.