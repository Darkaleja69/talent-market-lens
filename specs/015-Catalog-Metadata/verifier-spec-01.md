# Verificación independiente de apertura — spec 015 (catálogo de metadatos versionado para Genie Code)

**Fecha:** 2026-12-17. **Verificador:** subagente `verifier` en contexto fresco.
**Rama / HEAD revisado:** `spec/015-catalog-metadata` (`HEAD` `1c18a9a`; cambios de apertura sin commitear en el working tree).
**Alcance:** diff de apertura de la 015: `specs/015-Catalog-Metadata/{spec.md,plan.md,tasks.md,convergence.md,evidence.md,evidence/.gitkeep}` y borrado/movimiento de `specs/013-Governed-AI-Extraction/pre-spec-015-catalog-metadata/`. Queda fuera: código y tests (aún no existen), otros notebooks, silvers, gold y scrapers.
**Coste de la verificación:** 0 € (sin red, sin clúster, sin SQL warehouse, sin credenciales).

## Veredicto: APTA CON CAMBIOS

0 BLOQUEANTE, 3 MAYOR, 5 MENOR, 5 INFO. El enfoque, el alcance y las decisiones confirmadas están bien reflejados, pero antes de commitear la apertura deben corregirse los 3 MAYOR (comandos verificables por RF, comando de convergencia/tests de docs sin definir y contradicción de la política de push en `tasks.md`). No hay cambios fuera de alcance ni PII/secretos.

## Comandos ejecutados

| Comando | Resultado |
|---|---|
| `git status --porcelain=v1 --untracked-files=all` / `git status --short` | Concordante: `D` README de pre-spec 013; `RM` plan-draft→plan, spec-draft→spec, tasks-draft→tasks; `??` convergence.md, evidence.md, evidence/.gitkeep. Sin archivos de código ni fuera de `specs/`. |
| `git branch --show-current` | `spec/015-catalog-metadata`. |
| `git rev-parse main HEAD` | Ambos `1c18a9ad5f73aa2cb0c1325ed3dad2060d587ba0`. |
| `git merge-base --is-ancestor 1c18a9a HEAD` | exit 0 (rama creada sobre `main` con la 013 fusionada). |
| `git worktree list` | `.../talent-market-lens-015 1c18a9a [spec/015-catalog-metadata]`, worktree hermano. |
| `git diff HEAD --name-status` / `git diff --stat` | Solo `specs/013-Governed-AI-Extraction/pre-spec-015-catalog-metadata/` (README, spec-draft, tasks-draft borrados; plan-draft→plan) y `specs/015-Catalog-Metadata/` (spec.md, tasks.md altas/modificadas; sin código). |
| `git diff --check` y `git diff --cached --check` | rc 0 en ambos (solo avisos LF→CRLF de Git; sin errores de whitespace). |
| `Get-ChildItem specs -Directory` | `001`…`015`; una sola carpeta `015-Catalog-Metadata`. |
| `git ls-tree --name-only main specs/` | `001`…`014`; `main` no tiene 015 (el número 015 es el siguiente libre y no se duplica). |
| Conteo de requisitos/tareas | `spec.md`: 13 RF; `convergence.md`: 13 filas RF; `tasks.md`: 9 tareas y 9 filas en el mapa tarea→test/métrica. |
| `rg` de secretos/PII en `specs/015-Catalog-Metadata` | Solo menciones genéricas a tokens/SAS/API keys/correos; sin valores, SAS, emails, IDs de cuenta ni el ID del warehouse del borrador antiguo. |
| `rg` de `pre-spec-015|015-Catalog|catalog_metadata` | Única referencia a la ruta borrada: `spec.md:6` (ver M-1/MENOR). |
| Lectura de `git show HEAD:specs/013-.../pre-spec-015-catalog-metadata/*` | Borradores originales cotejados con spec/plan/tasks nuevos. |

No se ejecutaron tests (no existe código aún) ni comandos `databricks` (sin red ni credenciales).

## Criterios de aceptación de la revisión

| Criterio | Estado | Evidencia |
|---|---|---|
| `spec.md` tiene criterios EARS | CUMPLE | 13 RF con formulación «deberá» (`spec.md:70-157`); 13/13 también en `convergence.md:17-29`. |
| `spec.md` tiene comando verificable por RF | PARCIAL | Comandos concretos en RF-1 (`spec.md:80-82`), RF-6 (`spec.md:113`), RF-7 (`spec.md:119-120`), RF-11 (`spec.md:143-145`); RF-2 con placeholder `<inventario>` (`spec.md:87-89`); RF-3, RF-4, RF-5, RF-8, RF-9, RF-10, RF-12 y RF-13 solo descripción textual sin comando ejecutable (`spec.md:94-157`). Ver M-1. |
| `plan.md` cubre arquitectura | CUMPLE | Fuente de verdad y esquema JSON (`plan.md:13-67`), componentes módulo/wrapper/job/instrucciones (`plan.md:69-113`), flujo y errores (`plan.md:115-130`), dev→prod (`plan.md:132-143`), verificación (`plan.md:145-158`). |
| `plan.md` cubre riesgos | CUMPLE | Tabla de 7 riesgos y mitigaciones (`plan.md:160-171`): catálogo desactualizado, historial Delta, objetos de prueba en dev, volumen/calidad, privacidad, coste y descubrimiento de `AGENTS.md`. |
| `plan.md` cubre presupuesto de coste | CUMPLE | Sección 8 (`plan.md:173-178`) y presupuesto acumulado en `tasks.md:177-188`; matiz de redacción en MENOR M-3. |
| `tasks.md` liga cada tarea a test/métrica, comando, evidencia y presupuesto | PARCIAL | 9 tareas con objetivo, comprobación, evidencia/coste (T-01 `tasks.md:45-66`, T-02 `68-80`, T-03 `82-91`, T-04 `95-105`, T-05 `107-114`, T-06 `118-128`, T-07 `130-138`, T-08 `142-153`, T-09 `155-163`); comandos vagos en T-07/T-08, `convergence --check` y «tests docs» sin definir en T-09 (`tasks.md:41,161-162`). Ver M-1, M-2 y MENOR M-4. |
| Puntos de parada | CUMPLE | Convención en `tasks.md:22-23` y marcas en T-03 (`tasks.md:90-91`), T-05 (`113-114`), T-07 (`137-138`) y T-09 (`163`); coherentes entre sí. |
| `convergence.md` mantiene matriz RF→comando→evidencia→estado e historial | PARCIAL | 13/13 filas con comando, evidencia `—`, estado `Pendiente` y notas (`convergence.md:15-29`); tabla de historial (`31-35`). Falta declarar el comando de convergencia que exige `AGENTS.md` paso 6 y algunos comandos son genéricos; fila de historial aún vacía. Ver M-2, M-5 e INFO I-5. |
| Sin contradicciones con las decisiones confirmadas (1)–(6) | CUMPLE | Nombre/rama/worktree verificados; JSON con biblioteca estándar (`spec.md:10-11`, `plan.md:21`); PK/FK solo documentadas sin constraints (`spec.md:12-13,55-56`, `plan.md:59-61`, `tasks.md:86`); cobertura estricta con exclusiones y sin `allow_unlisted` (`spec.md:14-15,84-89`, `plan.md:66-67,120-124`, `tasks.md:72-74`); spike de `AGENTS.md` en T-08 (`spec.md:16-17,182-183`, `plan.md:101-104`, `tasks.md:62-63,142-153`); Account Console como `[NO VERIFICADO]` de la persona (`spec.md:18-21,176-181`, `tasks.md:58-61`). |
| Sin contradicciones con `docs/constitution.md` | CUMPLE | Stack simple: JSON stdlib, sin dependencias nuevas (`plan.md:21`); lógica en módulo puro y wrapper que solo coordina (`plan.md:71-89`, regla 3); tests planificados en T-02/T-03 (`tasks.md:68-91`, regla 4); persistencia sin cambios de datos/Delta (regla 5); documentos en español y metadata en inglés (`plan.md:22`, regla 6). No hay código aún que evaluar contra la regla 2. |
| Sin contradicciones con `AGENTS.md` | NO CUMPLE | Contradicción de política de push en `tasks.md:174-175` frente a `tasks.md:24-27` y `AGENTS.md` (push de la rama sin consentimiento previo; merge/tag/borrado solo con petición explícita). Ver M-3. |
| Sin PII/secretos en el diff | CUMPLE | `rg` sin hallazgos de valores sensibles; solo palabras genéricas («tokens», «SAS», «correos») y el nombre de perfil `vs_code`; el ID de warehouse del README antiguo no se migró. |
| Sin cambios fuera de alcance en el working tree | CUMPLE | `git status` y `git diff HEAD --name-status`: solo `specs/015-Catalog-Metadata/` y el borrado/movimiento de `specs/013-Governed-AI-Extraction/pre-spec-015-catalog-metadata/`. |
| Número 015 es el siguiente libre y no se duplica | CUMPLE | `specs/` tiene 001–015 con una sola `015-Catalog-Metadata`; `main` solo llega a 014; sin otro `015` en `specs/013`. |
| Rama, worktree y base correctos | CUMPLE | `spec/015-catalog-metadata` en worktree `talent-market-lens-015`, `HEAD`=`main`=`1c18a9a` (con 013 fusionada). |

## Hallazgos

- **MAYOR — M-1 —** `spec.md:84-157`: solo RF-1, RF-6, RF-7 y RF-11 tienen comando ejecutable concreto; RF-2 usa placeholder `cli.py validate --inventory <inventario>` (`spec.md:87-89`) y RF-3, RF-4, RF-5, RF-8, RF-9, RF-10, RF-12 y RF-13 se quedan en «validación de …», «tests del validador», «revisión de docs» o «tests/check» sin fichero de test ni comando (`spec.md:94-101,106-107,124-126,130-131,137-138,150-151,156-157`). El propio `AGENTS.md` (protocolo, paso 1 y paso 6) exige un comando verificable por requisito, y `convergence.md:17-29` hereda la misma vaguedad. **Corrección sugerida:** fijar como provisionales los comandos exactos por RF (p. ej. `python -m pytest databricks_notebooks/tests/test_catalog_metadata_validate.py -q -k <caso>` para RF-3/4/5/8, `test_catalog_metadata_ddl.py` para RF-8, `test_catalog_metadata_docs.py` para RF-12/13, `cli.py validate --inventory databricks_notebooks/catalog_metadata/metadata/inventory_reference.json` para RF-2) manteniendo la nota de que T-02/T-06 pueden ajustar el nombre del módulo si la prueba es equivalente; reflejar los mismos comandos en `convergence.md`.
- **MAYOR — M-2 —** `tasks.md:41,161-162` cita `convergence --check` y «tests docs» para T-09, pero no existe comando, subcomando ni tarea que los defina: `plan.md:82-83` solo prevé `cli.py validate` y `ddl --dry-run`, y `convergence.md:1-14` no declara el comando de convergencia que `AGENTS.md` (paso 6) exige que salga 0. Además, RF-13 (`spec.md:156-157`) promete «tests/check de enlaces y ausencia de contradicciones» sin fichero de test asignado. **Corrección sugerida:** definir el comando exacto (p. ej. `python databricks_notebooks/catalog_metadata/cli.py convergence --check specs/015-Catalog-Metadata/convergence.md`), asignarlo a una tarea (T-02 o T-09), declararlo en la cabecera de `convergence.md` y crear/planificar el test de docs (p. ej. `databricks_notebooks/tests/test_catalog_metadata_docs.py`) con su comando.
- **MAYOR — M-3 —** `tasks.md:174-175` dice que «el push requieren aprobación explícita de la persona cuando corresponda», en contradicción con `tasks.md:24-27` y con la política vigente de `AGENTS.md` (el push de la rama se hace sin consentimiento previo; solo merge a `main`, tag y borrado de la rama requieren petición explícita). **Corrección sugerida:** dejar en `tasks.md:174-175` que solo el deploy de prod y el merge/tag/borrado requieren aprobación explícita, y que el push sigue la política vigente de `AGENTS.md`.
- **MENOR — M-1m —** `spec.md:6` remite a `specs/013-Governed-AI-Extraction/pre-spec-015-catalog-metadata/`, carpeta que este mismo cambio borra; tras el commit será una referencia muerta. **Corrección sugerida:** reformular como «sustituye al borrador movido desde … (visible en el historial Git en `1c18a9a`)» o quitar la ruta.
- **MENOR — M-2m —** el `README.md` del pre-spec se borra sin mover su contenido: la tabla de decisiones del 2026-12-16 y el desglose de línea base por capas (20/365 en prod, 28/458 en dev y detalle por esquema) solo quedan en el historial Git; `spec.md` conserva los totales y las decisiones resumidas. **Corrección sugerida:** si se considera información viva, trasladar el desglose a `evidence/t01-baseline.md` (que ya se refresca en T-01) o dejar una nota explícita de que el borrador vive solo en el historial; no es bloqueante porque T-01 regenera la línea base.
- **MENOR — M-3m —** `tasks.md:184` pone como techo de desarrollo «5 € de desarrollo no usados», mientras que los techos por fase suman 1 € (T-06–T-07) y el presupuesto superior (`tasks.md:6-9`) habla de 0 € de tokens y aprobación previa para cualquier gasto adicional. La cifra es ambigua para un implementador junior. **Corrección sugerida:** aclarar si el techo operativo es 1 € (y que los 5 € son un remanente histórico de la 013 no disponible sin aprobación) o indicar el techo real en la tabla.
- **MENOR — M-4m —** `tasks.md:55-57` permite guardar `inventory_reference.json` en `databricks_notebooks/catalog_metadata/metadata/` «o en `evidence/` si T-02 decide generarlo de otra forma», mientras que `plan.md:15-20` lo fija en el directorio de metadata como entrada de los tests offline. **Corrección sugerida:** dejar una única ruta fija (la del plan es la razonable) y quién decide en T-01/T-02.
- **MENOR — M-5m —** `tasks.md:13-27` no recoge en la convención la revisión del diff por `verifier` en contexto fresco ni el informe `verifier-T-XX.md` por tarea que exige el protocolo de `AGENTS.md` (pasos 5 y 6); `convergence.md:3-5` dice que la matriz la rellena el verificador, pero la plantilla del verificador le prohíbe modificar archivos de la tarea (solo escribe su informe). **Corrección sugerida:** añadir a la convención de `tasks.md` la revisión independiente por tarea y aclarar en `convergence.md` si la matriz/historial la actualiza el orquestador tras el informe del verificador.
- **INFO — I-1 —** staging: el índice solo contiene el borrado del `README.md` y los renames de los borradores; los cambios de contenido de `plan.md`/`spec.md`/`tasks.md` están fuera del índice y `convergence.md`, `evidence.md` y `evidence/.gitkeep` están sin trackear. Antes del commit atómico de apertura, añadir todo el conjunto; no hay archivos ajenos que excluir.
- **INFO — I-2 —** `plan.md:98` habla de «`run_as` y permisos del owner actual (`vs_code` / persona)»; `databricks.yml:46-47` define el `run_as` de `prod` como `${workspace.current_user.userName}` y `vs_code` es el perfil de la CLI, no una identidad del workspace. Conviene redactarlo como «perfil `vs_code` que autentica a la persona; `run_as` `${workspace.current_user.userName}` ya definido en prod» en T-06.
- **INFO — I-3 —** `spec.md:31-35,174-175` dice «se refresca en T-01 tras el merge de la 013», pero ese merge ya está en la base `1c18a9a`; el refresco de línea base en T-01 sigue siendo necesario y está bien declarado, solo el «tras» es impreciso.
- **INFO — I-4 —** avisos LF→CRLF de Git al leer `plan.md`/`spec.md`/`tasks.md` (configuración del repo); `git diff --check` sale 0 y no requiere acción.
- **INFO — I-5 —** la primera fila del historial de `convergence.md:35` está con `—` en resultado y evidencia; tras esta ronda debe actualizarse a `APTA CON CAMBIOS` con `verifier-spec-01.md` (la actualiza el orquestador; este verificador solo escribe su informe).

## No verificado / riesgos

- `[NO VERIFICADO]` Comportamiento funcional de RF-1 a RF-13: no existe código ni tests todavía (apertura); las 13 filas de `convergence.md` están en `Pendiente` y se verifican en T-02 a T-09.
- `[NO VERIFICADO]` Account Console: allowance/budget y consumo de Genie Code, *partner-powered AI features*/privacidad y permiso sobre `.assistant_workspace_instructions.md`; los revisa la persona (declarado en `spec.md:176-181` y `tasks.md:58-61`).
- `[NO VERIFICADO]` Línea base real de tablas/columnas y comentarios de dev y prod tras la 013 (T-01) y coste real en DBU del job (T-06/T-07).
- `[NO VERIFICADO]` Spike de `AGENTS.md` en `sync.paths` y descubrimiento por Genie Code (T-08).
- No se ejecutaron comandos de Databricks (sin red ni credenciales) ni tests (no hay código). No hay suposiciones adicionales: lo no comprobado queda marcado arriba.
---

## Re-verificación (ronda 2) — estado de hallazgos y veredicto final

**Fecha:** 2026-12-17. **Verificador:** subagente `verifier` en contexto fresco.
**Rama / HEAD revisado:** `spec/015-catalog-metadata` (`HEAD` `1c18a9a`; cambios de apertura sin commitear; `main` ha avanzado fuera de esta rama a `7e4a2ba`, fuera de alcance).
**Alcance de esta ronda:** solo `specs/015-Catalog-Metadata/{spec.md,plan.md,tasks.md,convergence.md}` y el borrado/movimiento de `specs/013-Governed-AI-Extraction/pre-spec-015-catalog-metadata/`. Los cambios paralelos de T-01 (`evidence.md`, `evidence/t01-baseline.md`, `evidence/t01-inventory-dev.json`, `evidence/t01-inventory-prod.json`) están presentes en el working tree pero **quedan fuera de alcance: no se han abierto ni se incluyen en el veredicto**.
**Coste de la verificación:** 0 € (sin red, sin clúster, sin SQL warehouse, sin credenciales).

### Veredicto final: APTA CON CAMBIOS

0 BLOQUEANTE, 0 MAYOR, 1 MENOR residual (R-1), 1 INFO (R-2). **Los 3 MAYOR y los 5 MENOR de la ronda 1 quedan CERRADOS.** Solo queda R-1 (MENOR documental: el flag `--require-green` está en `plan.md` pero no en el comando de cierre de T-09 ni en `convergence.md`/`spec.md`); no impide el commit de apertura si se corrige en los documentos o se registra con responsable en T-02/T-09.

### Comandos ejecutados (ronda 2)

| Comando | Resultado |
|---|---|
| `git status --porcelain=v1 --untracked-files=all` | Solo cambios esperados de apertura en `specs/015-Catalog-Metadata/` y pre-spec 013; además archivos de T-01 y este informe, excluidos de la revisión. Sin código tocado. |
| `git branch --show-current` / `git rev-parse main HEAD` | `spec/015-catalog-metadata`; `HEAD`=`1c18a9a` (base declarada); `main`=`7e4a2ba` (avance ajeno a esta rama). |
| `git diff HEAD --name-status -- <alcance>` | Borrado de README, spec-draft y tasks-draft del pre-spec; rename plan-draft→plan; altas/modificación de spec.md/tasks.md; sin cambios fuera del alcance. |
| `git diff --check` | rc 0 (solo avisos LF→CRLF de Git). |
| `rg -n "require-green\|convergence --check\|test_catalog_metadata_docs\|inventory_reference\|push\|5 €\|run_as" <4 docs>` | Comandos y textos corregidos localizados; `--require-green` solo aparece en `plan.md:84` (ver R-1). |
| `rg` de secretos/PII en los 4 documentos | Sin hallazgos (rc 1): sin tokens, SAS, credenciales, correos ni IDs de cuenta. |
| `rg -n "pre-spec-015" <4 docs>` | Solo `spec.md:5-7`, ahora reformulado como «borrador movido desde … (visible en el historial Git en `1c18a9a`)». |
| `git cat-file -e 1c18a9a:specs/013-.../pre-spec-015-catalog-metadata/README.md` | rc 0: el borrador sí existe en el historial referenciado. |
| Lectura de `spec.md`, `plan.md`, `tasks.md` y `convergence.md` actuales | Cotejo de los 3 MAYOR y 5 MENOR originales y de posibles regresiones. |

No se ejecutaron tests (aún no hay código) ni comandos `databricks` (sin red ni credenciales).

### Estado de los hallazgos de la ronda 1

| Hallazgo | Estado | Evidencia en ronda 2 |
|---|---|---|
| MAYOR M-1 — comandos verificables por RF | **CERRADO** | 13/13 RF con comando/test concreto en `spec.md:82-84,89-91,96-97,102-103,108-110,115-116,122-124,128-130,134-136,142-146,151-153,158-160,165-167` y en las 13 filas de `convergence.md:22-34`; RF-2 ya usa la ruta fija `.../inventory_reference.json` (`spec.md:90`); RF-6/8/10/12/13 usan `test_catalog_metadata_validate.py`, `test_catalog_metadata_ddl.py` y `test_catalog_metadata_docs.py` con `-k` concretos. La nota de `spec.md:73-76` mantiene la flexibilidad de renombrar en T-02/T-03. Matiz aceptable: RF-9 usa la abreviatura `dev|prod` (`spec.md:134`), con comandos exactos en T-06/T-07. |
| MAYOR M-2 — comando de convergencia y tests de docs sin definir | **CERRADO** | `cli.py convergence --check <ruta>` definido en `plan.md:82-85` (con `--require-green` en cierre); implementación y tests en T-02 (`tasks.md:73-85`); comando declarado en `convergence.md:13-15`; `test_catalog_metadata_docs.py` asignado a RF-10/12/13 (`spec.md:143,159,166`), T-08 (`tasks.md:162`), T-09 (`tasks.md:174-177`) y `convergence.md:31,33,34`. Residual menor sobre `--require-green` en R-1. |
| MAYOR M-3 — contradicción política de push | **CERRADO** | `tasks.md:189-191` corregido: deploy prod y merge/tag/borrado con aprobación/petición explícita; push sigue la política de `AGENTS.md` sin consentimiento previo, coherente con `tasks.md:28-31`. |
| MENOR M-1m — ruta muerta al pre-spec | **CERRADO** | `spec.md:5-7` la reformula como borrador movido y visible en el historial Git en `1c18a9a`; comprobado que el README existe en ese commit. |
| MENOR M-2m — README del pre-spec sin migrar | **CERRADO** | Mitigado en `spec.md:5-7` (historial Git) y T-01 refresca la línea base (`tasks.md:49-71`); no se requiere migrar el detalle antiguo. |
| MENOR M-3m — techo de presupuesto ambiguo | **CERRADO** | `tasks.md:195-206`: techo operativo 1 € para T-06/T-07 y nota explícita de que los 5 € de la 013 no se reutilizan sin aprobación; coherente con `tasks.md:6-9`. |
| MENOR M-4m — ruta ambigua del inventario | **CERRADO** | `tasks.md:59-62` fija `databricks_notebooks/catalog_metadata/metadata/inventory_reference.json`, igual que `plan.md:15-20`; T-02 fija su forma. |
| MENOR M-5m — convención de verificación por tarea | **CERRADO** | `tasks.md:22-25` añade verificación por `verifier` en contexto fresco, `verifier-T-XX.md` y actualización de `convergence.md` por el orquestador; `convergence.md:3-6` alineado. |
| INFO I-1 — staging | **SIN ACCIÓN (recordatorio)** | El índice sigue teniendo solo el borrado/renames del pre-spec; faltan por añadir los 4 documentos y `evidence/.gitkeep`; no añadir los archivos de T-01 al commit de apertura. |
| INFO I-2 — `run_as`/perfil | **CERRADO** | `plan.md:100-102` distingue el perfil `vs_code` (autentica a la persona) de la identidad del bundle (`${workspace.current_user.userName}` en prod). |
| INFO I-3 — redacción línea base | **CERRADO** | `spec.md:184-185` actualizado a «con la 013 ya fusionada en `main`»; queda la frase «tras el merge de la 013» en `spec.md:35` como imprecisión sin efecto. |
| INFO I-4 — avisos LF→CRLF | **SIN ACCIÓN** | `git diff --check` rc 0; solo avisos de configuración del repo. |
| INFO I-5 — fila de historial | **CERRADO** | `convergence.md:40` registra la ronda 1 (`0 BLOQUEANTE, 3 MAYOR, 5 MENOR, 5 INFO`, `APTA CON CAMBIOS`, `verifier-spec-01.md`); el orquestador añadirá la fila de esta re-verificación. |

### Hallazgos residuales de la ronda 2

- **MENOR — R-1 —** `plan.md:84` menciona `--require-green` «en cierre», pero el comando de cierre de T-09 (`tasks.md:174-177`, en particular la línea 176) y la cabecera de `convergence.md:13-15` ejecutan `convergence --check` **sin** `--require-green`; `spec.md:167` tampoco lo incluye, y la comprobación de T-02 (`tasks.md:83-85`) no pide probar el flag. Riesgo: si `--check` por defecto solo valida la matriz (necesario para que T-02 pase con filas `Pendiente`), el cierre podría salir 0 con filas sin verde. **Corrección sugerida:** usar `--require-green` en el comando de cierre de T-09 (y en la cabecera de `convergence.md` como paso de cierre), y añadir a T-02 el test/aceptación del flag. No impide el commit de apertura si se corrige o registra en T-02/T-09.
- **INFO — R-2 —** `test_catalog_metadata_docs.py` aparece en comandos de RF-10/12/13 y en las comprobaciones de T-08/T-09, pero ningún objetivo de T-08/T-09 dice explícitamente «crear/actualizar» ese fichero (T-02 solo menciona `test_catalog_metadata_validate.py`); conviene añadir esa frase en T-08 o T-09 para que un implementador junior no lo dé por existente.

### Criterios verificados (ronda 2)

| Criterio | Estado | Evidencia |
|---|---|---|
| EARS + comando verificable por RF | CUMPLE | 13/13 RF con comando/test (`spec.md:82-167`) y matriz alineada (`convergence.md:22-34`). |
| `plan.md` arquitectura, riesgos y presupuesto | CUMPLE | Sin cambios que rompan las secciones 1–8; `plan.md:82-85` añade `convergence --check`/`--require-green`; `plan.md:100-102` aclara `run_as`. |
| `tasks.md` test/métrica, comando, evidencia, presupuesto y puntos de parada | CUMPLE (R-1 MENOR en comando de cierre) | 9 tareas con evidencia/coste y puntos de parada `tasks.md:26-27,97-98,120-121,148-149,178`; presupuesto aclarado `tasks.md:195-206`. |
| `convergence.md` matriz e historial | CUMPLE (R-1 en cabecera) | 13/13 filas con comandos concretos (`convergence.md:22-34`), comando de convergencia y ownership (`3-15`), historial con ronda 1 (`40`). |
| Decisiones confirmadas (1)–(6) | CUMPLE | Sin cambios en las decisiones; naming/rama/worktree/base siguen correctos (`spec.md:3-7`, `HEAD`=`1c18a9a`). |
| Constitución y política de push de `AGENTS.md` | CUMPLE | M-3 corregido; sin dependencias nuevas; lógica en módulo puro; metadata en inglés y docs en español; sin cambios de persistencia. |
| Sin PII/secretos | CUMPLE | `rg` sin hallazgos en los 4 documentos. |
| Sin cambios fuera de alcance (en el alcance revisado) | CUMPLE | Solo se revisaron los 4 documentos y el borrado/movimiento del pre-spec; los archivos de T-01 quedan expresamente excluidos. |
| Número 015 libre y sin duplicar; rama/worktree | CUMPLE | Sin cambios: `spec/015-catalog-metadata` en worktree hermano, base `1c18a9a`; 015 único en `specs/`. |

### No verificado / riesgos (ronda 2)

- `[NO VERIFICADO]` Comportamiento funcional de RF-1 a RF-13: no hay código/tests aún; filas de `convergence.md` en `Pendiente`. Se verifica en T-02..T-09.
- `[NO VERIFICADO]` Account Console (allowance/budget Genie Code, *partner-powered AI features*/privacidad, permiso `.assistant_workspace_instructions.md`): persona; declarado en `spec.md:186-191` y `tasks.md:63-66`.
- `[NO VERIFICADO]` Línea base real post-013 y coste DBU: T-01/T-06/T-07. El contenido de los archivos de T-01 presentes en el working tree no se ha revisado por quedar fuera de alcance.
- `[NO VERIFICADO]` Spike de `AGENTS.md` en `sync.paths` y descubrimiento por Genie Code: T-08.
- No se ejecutaron tests ni comandos `databricks`; sin suposiciones adicionales.