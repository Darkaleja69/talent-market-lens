# Verificación — T-02 cierre por aceptación explícita (2026-12-15)

- **Worktree:** `C:\Users\aleja\Documents\talent-market-lens-013`
- **Rama:** `spec/013-governed-ai-extraction`
- **HEAD:** `cbdef42` (diff documental sin commitear sobre HEAD)
- **Fecha de verificación:** 2026-12-15
- **Alcance:** `git diff HEAD` (6 ficheros: `docs/costs.md` y `specs/013-Governed-AI-Extraction/{tasks,spec,plan,evidence,convergence}.md`)

## Veredicto: **APTA**

El diff registra de forma fiel y coherente la decisión explícita de la persona
(2026-12-15): acepta los resultados de la pasada única `test` (`passed=false`,
10/13 umbrales) como **desviación aprobada**, cierra T-02 con el contrato
congelado `prompt_v5`/`schema_v1`/`llama-3.3-70b` (`MAX_TOKENS=4000`), no cambia
umbrales ni repite `test`, y no implementa el ajuste posterior (`full_time` +
`MAX_TOKENS=5000`). Sin código, tests, prompt, schema ni `thresholds_v1.json`
tocados; sin secretos, PII ni rutas locales en el diff.

## Criterios

| # | Criterio | Severidad implícita | Resultado | Evidencia |
|---|---|---|---|---|
| 1 | T-02 queda `- [x]` en `tasks.md` con registro explícito de la aceptación | BLOQUEANTE | Cumple | `tasks.md:93` (`- [x] **T-02 ...**`); `tasks.md:271-285` («Aceptación y cierre de T-02 (2026-12-15, aprobación explícita de la persona)»); `tasks.md:231-233` |
| 2 | Los 3 fallos se registran sin maquillar y no se afirma que los umbrales se cumplan | BLOQUEANTE | Cumple | `tasks.md:272-281` (`evidence_valid_rate` 97,64 % < 98 %, `hallucination_rate` 2,36 % > 2 %, `languages_f1` 30,00 % < 40 %; 10/13; «el cierre no convierte los umbrales en verdes»); `spec.md:259-268`; `spec.md:315-320`; `evidence.md:41,198-206`; `docs/costs.md:484-491`; `convergence.md:52` |
| 3 | Umbrales provisionales sin cambios (no se recalibran ni se declaran verdes) | BLOQUEANTE | Cumple | `git status --short`: `thresholds_v1.json` sin modificar; `cli.py contract --check` muestra `schema_valid_rate 0.95`, `evidence_valid_rate 0.98`, `hallucination_rate 0.02`, `languages_f1 0.4`; `tasks.md:278-279`; `spec.md:264-265` |
| 4 | `test` no se reutiliza para ajustar ni se repite; contrato congelado `prompt_v5`/`schema_v1`/`llama-3.3-70b` | BLOQUEANTE | Cumple | `tasks.md:277-280`; `spec.md:263-266,316-320`; `plan.md:232-238,578-586`; `evidence.md:41,198-206`; `cli.py contract --check`: `prompt_version=v5`, `schema_version=v1`, `model=llama-3.3-70b`, `max_tokens=4000` |
| 5 | Coste: ≈2,82 € de 3,0 € (remanente ≈0,18 €), 0 € de gasto nuevo, factura real `[NO VERIFICADO]` | MAYOR | Cumple | `tasks.md:264-267,282-283`; `docs/costs.md:470-493`; `spec.md:303-309,320`; `evidence.md:278`; aritmética verificada: 1,72 + 0,592934 + 0,296362 + 0,008153 + 0,203084 = 2,820533 € |
| 6 | Absolutos y calidad absoluta `[NO VERIFICADO]` hasta T-12 | MAYOR | Cumple | `tasks.md:283`; `spec.md:267-268,276,320-321,548-556`; `plan.md:236-238,583-586`; `evidence.md:41,206-207`; `docs/costs.md:490-492`; `convergence.md:20,52` |
| 7 | `convergence.md`: RF-6 usa estado válido `Desviación aprobada`; resto coherente | BLOQUEANTE | Cumple | `convergence.md:20` (RF-6 `Desviación aprobada`), `:21` (RF-7 `En curso` con cierre registrado), `:52` (fila de cierre `Desviación aprobada`); `cli.py convergence --check` → `ok=true`, `invalid=[]`, `by_status["Desviación aprobada"]=1`; estado definido en `databricks_notebooks/ai_extraction/governance.py:11` |
| 8 | `spec.md`, `plan.md`, `evidence.md`, `docs/costs.md` coherentes con el cierre, sin contradicciones vigentes ni falseo de histórico | MAYOR | Cumple | `spec.md:261-268,310-322,544-556`; `plan.md:232-238,337,578-586`; `evidence.md:41,190-207,278,294-300`; `docs/costs.md:470-493`; las menciones «pendiente de decisión» que quedan en `tasks.md:175,204` y `evidence.md:134,142` están dentro de párrafos históricos fechados (2026-12-14/15, antes del cierre) y supersedidas por el registro de cierre; no son estado vigente |
| 9 | Un ajuste posterior (`full_time` por defecto + `MAX_TOKENS=5000`) queda fuera de este diff | BLOQUEANTE | Cumple | `git diff HEAD -- databricks_notebooks`: 0 líneas; búsqueda `full_time|5000` en el diff: 0 coincidencias; `contract --check` reporta `max_tokens: 4000`; `tasks.md:284-285` lo remite a T-02b fuera del cierre |
| 10 | No se toca código, tests, prompt, schema ni `thresholds_v1.json`; solo documentación de la spec y `docs/costs.md` | BLOQUEANTE | Cumple | `git status --short` y `git diff HEAD --name-only`: solo `docs/costs.md` + 5 `.md` de `specs/013-Governed-AI-Extraction/`; sin ficheros sin trackear (`git ls-files --others --exclude-standard` vacío) |
| 11 | Sin PII, rutas locales ni secretos en el diff | BLOQUEANTE | Cumple | Búsqueda en `git diff HEAD` de `C:\Users`, `aleja`, `sk-`, `dapi`, `ghp_`, `AKIA`, `BEGIN RSA/OPENSSH`, `api_key`, `password`: 0 coincidencias; los únicos identificadores son IDs de oferta tipo `linkedin-########`, ya presentes en el historial |
| 12 | Constitución: stack simple (sin dependencias nuevas), spec/código coherentes, idioma español en documentación de usuario, política de tests | MAYOR | Cumple | Sin cambios de dependencias ni código; 185 tests del componente en verde; documentación en español con identificadores en inglés (`docs/constitution.md:3-8`) |

## Hallazgos del diff

- `INFO — specs/013-Governed-AI-Extraction/evidence/t02-test.md:7-8,158 —` el artefacto de evidencia (no modificado por este diff) sigue diciendo «T-02 no se cierra y queda pendiente de decisión». Es un documento histórico de la pasada `test`; los documentos operativos (`tasks.md`, `spec.md`, `plan.md`, `evidence.md`, `convergence.md`, `docs/costs.md`) ya reflejan el cierre y remiten a `t02-test.md` solo por las métricas. No bloquea; si se quiere evitar confusión futura, valorar añadir una nota de «cerrada por desviación aprobada 2026-12-15» en una tarea documental aparte.
- `INFO — specs/013-Governed-AI-Extraction/tasks.md:175,204; specs/013-Governed-AI-Extraction/evidence.md:134,142 —` menciones a «pendiente de decisión» dentro de bloques históricos fechados (pasada v5/70b del 2026-12-14 y rescore-fixed del 2026-12-15), supersedidas por los párrafos posteriores de decisión y cierre. No son contradicciones vigentes ni falsean el histórico.
- `INFO — specs/013-Governed-AI-Extraction/spec.md:283 —` «`eval` sale con 0 solo si se cumplen todos los umbrales provisionales» describe el comportamiento del CLI (sin cambios) y es coherente con aceptar `passed=false` por desviación aprobada sin tocar umbrales ni código.
- `INFO — specs/013-Governed-AI-Extraction/convergence.md:15 —` (no modificado) RF-2 sigue `Verde` y el resto de RF ajenos a T-02 no se tocan; la única fila de estado de T-02 (RF-6) pasa a `Desviación aprobada`. Correcto.
- `INFO — git diff --check HEAD —` solo avisos de fin de línea LF→CRLF (índice LF, working copy CRLF); sin errores de espacios en blanco (rc 0).

## Cambios de los que conviene enterarse

- El estado de RF-6 pasa de `En curso` a `Desviación aprobada` y se añade fila de histórico en `convergence.md:52`; `docs/costs.md` añade una entrada de 0 € de gasto nuevo y mantiene el acumulado ≈2,82 € de 3,0 €.
- La definición de «Hecho cuando» de T-02 (`tasks.md:133-141`) amplía la condición de cierre con «o la persona acepta explícitamente los resultados de `test` como desviación aprobada (2026-12-15)».
- La tabla de presupuesto de `tasks.md:536` y `plan.md:337` y la tabla de costes de `evidence.md:278` marcan T-02 como cerrada por aceptación explícita; no se alteran importes.
- El diff no modifica el contrato de datos, esquemas, dependencias ni código.

## Fallos y riesgos

- **Hechos verificados:** todos los comandos ejecutados en verde (ver abajo); T-02 `[x]` con aceptación explícita y los 3 fallos sin maquillar; umbrales, prompt, schema y modelo sin cambios; 0 € de gasto nuevo y acumulado ≈2,82 € de 3,0 €; absolutos `[NO VERIFICADO]` hasta T-12; `convergence --check` acepta `Desviación aprobada`; ajuste `full_time`/`MAX_TOKENS=5000` no presente.
- **Suposiciones:** ninguna relevante. La cifra ≈2,82 € se comprueba por suma de los importes documentados; las facturas reales siguen marcadas `[NO VERIFICADO]` en los documentos, como corresponde.
- **Riesgo menor:** un lector que abra directamente `evidence/t02-test.md` o los párrafos históricos de `tasks.md`/`evidence.md` podría ver el estado anterior; está fechado y supersedido, no contradice el cierre.

## Comandos ejecutados y resultados

1. `python -m pytest databricks_notebooks/tests/test_ai_bakeoff.py databricks_notebooks/tests/test_ai_contract.py databricks_notebooks/tests/test_ai_cost.py databricks_notebooks/tests/test_ai_docs.py databricks_notebooks/tests/test_ai_eval.py databricks_notebooks/tests/test_ai_labeling.py databricks_notebooks/tests/test_ai_security.py databricks_notebooks/tests/test_ai_spotcheck.py databricks_notebooks/tests/test_ai_validation.py -q`
   → **185 passed in 3.92s** (rc 0).
2. `python databricks_notebooks/ai_extraction/cli.py contract --check`
   → **rc 0**: «Contrato válido: prompt v5, esquema v1, modelo llama-3.3-70b.»; `max_tokens=4000`; `thresholds.schema_valid_rate=0.95`, `evidence_valid_rate=0.98`, `hallucination_rate=0.02`, `languages_f1=0.4`; `errors=[]`.
3. `python databricks_notebooks/ai_extraction/cli.py convergence --check specs/013-Governed-AI-Extraction/convergence.md`
   → **rc 0**: `rows=14`, `missing=[]`, `invalid=[]`, `ok=true`, `by_status={"En curso":3,"Verde":1,"Pendiente":9,"Desviación aprobada":1}`; «Convergencia completa: 14/14 RF con estado y evidencia.»
4. `git diff --check HEAD`
   → **rc 0** (solo avisos LF/CRLF de Git, sin errores de whitespace).
5. `git status --short`
   → solo los 6 ficheros documentales modificados esperados: `docs/costs.md`, `specs/013-Governed-AI-Extraction/{tasks,spec,plan,evidence,convergence}.md`; sin untracked ni cambios en `databricks_notebooks/`.
6. `git diff HEAD --name-only` y `git diff HEAD -- databricks_notebooks`
   → exactamente los 6 `.md`; 0 líneas en `databricks_notebooks`.
7. Búsqueda en `git diff HEAD` de secretos/PII/rutas locales y de `full_time`/`5000`
   → 0 coincidencias.

## No verificado

- `[NO VERIFICADO]` Facturas reales de OpenCode Go/Databricks y calidad absoluta de las extracciones: por diseño quedan pendientes de T-12 y así se documenta; no se ha ejecutado nada con red ni credenciales.
