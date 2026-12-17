# Tareas: extracción gobernada con IA sobre `description_clean`

> Abierto el **2026-12-13**. Rama `spec/013-governed-ai-extraction` (desde
> `main`, `e44d6cb`), worktree `talent-market-lens-013`.
>
> **Presupuesto:** ≤ **5 € de desarrollo** y ≤ **1 €/mes** de tokens en
> producción. El run programado de cierre es ordinario de producción y se imputa
> aparte. Cualquier gasto adicional exige aprobación previa y actualizar
> `spec.md`, `plan.md` y `tasks.md`.
>
> **Consumido al arrancar:** ~0,01 € (smoke de T-01), 0 runs, 0 sesiones SQL.
>
> **Correcciones de la primera verificación incorporadas:** `description_clean`
> se conserva en el export de Power BI (solo el export web lo excluye); la caché
> es por hash de contenido y el mapa oferta→descripción es una tabla aparte; los
> 19 escalares del contrato llegan a gold; la reconciliación incluye `queued`;
> Power BI se valida con refresh real; `eval` y `cost` verifican todos los
> umbrales y techos; Azure OpenAI no está aprobado.

## Convención de commits y evidencia

- Un commit atómico por tarea al pasar su comprobación
  (p. ej. `feat(ai): T-05 caché de contenido y mapa de ofertas`).
- Suites: `python -m pytest databricks_notebooks/tests -q` y, si se toca el
  pipeline local, `python -m pytest scrapers-pipeline/tests -q`.
- Evidencia: una fila por comprobación en `evidence.md` (fecha, tarea, comando,
  resultado, identificador y coste), sin tokens, SAS, API keys ni datos
  sensibles.
- **Parar tras T-02, T-05, T-08 y T-13** para que la persona revise `git log -p`
  del grupo. No continuar sin petición explícita.
- Diff funcional previsto ≤ ~400 líneas por tarea; si se supera, se divide antes
  de continuar (tests y documentación no cuentan como lógica).
- El push de la rama se hace sin consentimiento previo (si surge una duda que
  deba resolver la persona, se le pregunta y se hace el push tras aplicar su
  respuesta); el merge a `main`, el tag y el borrado de la rama solo se hacen
  con petición explícita de la persona. El tag `spec-013` solo llega después de
  la comprobación real de T-12.

## Mapa tarea → test/métrica

| Tarea | RF | Test o métrica | Comando principal |
|---|---|---|---|
| T-01 | RF-1, RF-7, RF-11 | Endpoints, precios, corpus, volumen y coste medidos | CLI/API + `evidence/t01-corpus.md` |
| T-02 | RF-6, RF-7 | F1/exactitud/evidencia/coste del bake-off; `thresholds_v1.json` | `cli.py eval --thresholds ...` |
| T-02b | RF-1, RF-2 | Tests de `prompt_v6`, `full_time` por defecto, `MAX_TOKENS=5000`, validación y candidato bakeoff (2026-12-15; no confundir con el smoke histórico T-02b del bake-off, 2026-12-13) | `pytest test_ai_contract.py test_ai_validation.py test_ai_bakeoff.py` + `cli.py contract --check` |
| T-03 | RF-1, RF-2, RF-3 | Tests de contrato, alias ES/EN, evidencia y PII email/teléfono | `pytest test_ai_contract.py test_ai_validation.py test_ai_security.py` |
| T-04 | RF-4, RF-5 | Tests de idempotencia, dedup, reintentos, timeout y endpoint caído | `pytest test_ai_idempotency.py test_ai_runner.py` |
| T-05 | RF-4, RF-10 | MERGE por hash + mapa; reconciliación con cola | `pytest test_ai_storage.py` |
| T-06 | RF-8 | 19 escalares; granularidad; ofertas sin IA; puentes; confianza | `pytest test_ai_gold.py` |
| T-07 | RF-9 | 31→50 columnas; contrato de las 6 tablas; refresh real | `pytest test_pbi_export.py` + refresh |
| T-08 | RF-11 | `bundle validate`; duración ≤ 25 min; gold sigue si IA falla | `databricks bundle validate` + run dev |
| T-09 | RF-10 | Fila en `ops.ai_extraction_runs`; muestra determinista | `pytest test_ai_metrics.py` + `cli.py metrics --last` |
| T-10 | RF-3, RF-7 | Tests adversarios; hard stop run/mes; PII | `pytest test_ai_security.py test_ai_cost.py` |
| T-11 | RF-12 | `convergence.md`; `convergence --check`; `AGENTS.md` aplicado; checklist y plantilla | `cli.py convergence --check ...` |
| T-12 | RF-14 | Run programado; refresh Power BI; warehouse `STOPPED`; coste | `jobs get-run` + refresh |
| T-13 | RF-13 | Nota, roadmaps, RUNBOOK y `AGENTS.md` actualizados | `pytest test_ai_docs.py` |

## 1. Factibilidad y contrato

- [x] **T-01 — Factibilidad, corpus y línea base (coste ≤ 0,05 €)**
  - **Objetivo:** sustituir supuestos por datos comprobados antes de escribir
    código: endpoints, precios, corpus, volumen, límite de tiempo y coste real
    del modelo barato. Sin clúster ni SQL warehouse.
  - **Comprobaciones:**
    - `databricks serving-endpoints list` y una llamada mínima al endpoint
      `databricks-gpt-oss-20b` con una descripción sintética (1 fila, sin PII)
      para confirmar sintaxis, `response_format`, `max_tokens` y latencia.
    - Modelos disponibles y precio de lista **por token** en la región Azure;
      comparar GPT-OSS-20B, Llama 3.3 70B y Llama 3.1 8B. La tarifa DBU real
      queda `[NO VERIFICADO]`. Confirmar que DeepSeek no está.
    - Corpus reproducible: `evidence/t01-corpus.md` con el comando y la salida de
      longitudes, únicas y cobertura de campos. No se presenta una cifra sin
      script.
    - Volumen real de descripciones nuevas/cambiadas por semana en las 4 fuentes
      (bronce/silver por CLI o metadatos; sin abrir el warehouse).
    - Tiempo de una llamada y estimación de 100 filas con concurrencia 8; la
      medición real de 100 filas se hace en T-04. Estimar el run total y si cabe
      en 1.800 s.
    - Comprobar si el export de Power BI acepta columnas nuevas: test local de
      contrato y, si es posible, refresh real; si no, `[NO VERIFICADO]` (se
      cierra en T-07/T-12).
    - Si `ai_query` no está disponible, comprobar la clave de OpenCode Go y el
      secret scope; no crear credenciales sin aprobación. **Azure OpenAI no está
      aprobado.**
  - **Preguntas guía:** ¿qué modelo barato pasa una prueba de humo? ¿cuánto cuesta
    una llamada real? ¿cuántas descripciones nuevas hay de verdad? ¿la IA cabe en
    el job o hay que pedir aprobación para separarla?
  - **Hecho cuando:** `evidence/t01-feasibility.md` y `t01-corpus.md` recogen
    endpoints, modelos, precios, corpus, latencia, límite de tiempo y decisión
    de ejecución; los desconocidos (`ai_query` real, volumen de 4 fuentes,
    Power BI, DBU) quedan `[NO VERIFICADO]` y se cierran en T-04/T-08/T-07/T-12;
    no se ha implementado nada.
  - **Evidencia:** salidas saneadas de CLI/API y fila en `evidence.md`.
    **Coste: ≤ 0,05 € (sin clúster ni SQL).**
  - **Estimación:** 3–4 h; diff documental ~150–250 líneas.

- [x] **T-02 — Gold set, etiquetas silver y bake-off**
  - **Objetivo:** elegir prompt, modelo y umbrales con datos, no con intuición, y
    evitar overfitting con un split `dev`/`test`. Las etiquetas son **silver**
    (modelo fuerte), no gold humano; la persona hará un spot-check de 12 y hasta
    entonces la calidad absoluta queda `[NO VERIFICADO]`.
  - **Entregable:**
    - 150 ofertas: **120 LinkedIn + 30 Multi-site**, split **90 `dev` / 60
      `test`**, estratificadas por idioma, longitud, seniority y señal de IA.
      `responsibilities` solo contexto; las pre-etiquetas de LinkedIn no son
      verdad ni se copian a la etiqueta.
    - Etiquetas silver generadas por **DeepSeek V4 Pro** vía OpenCode Go
      (`providerID=opencode-go`, `id=deepseek-v4-pro`, `variant=high`) desde
      `description_clean`, con `labeling.build_label_prompt`,
      `labeler="model:deepseek-v4-pro"` y `draft=true`; validadas con el contrato
      v1 (`labeling.validate_expected`, el mismo validador que `cli.py validate`)
      y reintento de reparación acotado.
    - `evidence/t02-goldset.md` y manifiesto sin textos ni PII; copia local con
      descripciones fuera del repo; `evidence/t02-silver-labels.md` con método,
      prompt, validación, PII, límites y coste; `evidence/t02-silver-manifest.jsonl`
      solo con IDs, hash, estado, intentos y tokens estimados.
    - `evidence/t02-labeling-guide.md` con definiciones, must/nice, evidencia,
      alias, niveles de idioma, salario y abstención.
    - **2 prompts × 2 modelos** sobre `dev`: `prompt_v1` y `prompt_v4` con
      `databricks-gpt-oss-20b` y `databricks-meta-llama-3-3-70b-instruct`;
      120B no entra por truncamiento a 1.200 tokens (no por circularidad). El
      etiquetador es DeepSeek V4 Pro y ningún modelo evaluado generó las
      etiquetas. Tabla de validez de esquema, evidencia, alucinación, P/R/F1,
      exactitud, cobertura, abstención, latencia y coste.
    - `thresholds_v1.json` con **todos** los umbrales (incluido
      `schema_valid_rate` ≥ 0,95 por aprobación explícita 2026-12-15); decisión
      congelada `prompt_v5`, `schema_v1`, modelo `llama-3.3-70b`
      (`databricks-meta-llama-3-3-70b-instruct`) y `MAX_TOKENS=4000`
      (aprobación explícita 2026-12-15; `evidence/t02-thresholds.md`).
  - **Comprobación:** `python -m pytest
    databricks_notebooks/tests/test_ai_labeling.py -q` cubre prompt, parser,
    validador, evidencia, `r`, PII y coste; `cli.py eval --gold <dev> --thresholds
    databricks_notebooks/ai_extraction/thresholds_v1.json` reproduce la tabla
    del bake-off; `test` solo se usa para el informe final, no para elegir.
    **T-03 se implementa antes de ejecutar este bake-off** porque aporta
    `cli.py eval`, `eval.py` y `thresholds_v1.json`.
  - **Hecho cuando:** la combinación elegida cumple los umbrales provisionales o
    se ha aprobado el escalado a Llama 3.3 70B/OpenCode Go, o la persona acepta
    explícitamente los resultados de `test` como desviación aprobada
    (2026-12-15); la calidad absoluta queda `[NO VERIFICADO]` hasta el
    spot-check de 12 y T-12; el coste del etiquetado, del bake-off y de la
    pasada nueva `v5/70b` está registrado; el techo de T-02 (3,0 €) está
    aprobado explícitamente; `prompt_v5`, `schema_v1`, `llama-3.3-70b`
    (`MAX_TOKENS=4000`) y `thresholds_v1.json` están versionados y congelados
    por aprobación explícita (2026-12-15).
  - **Evidencia:** `t02-goldset.md`, `t02-labeling-guide.md`,
    `t02-silver-labels.md`, `t02-silver-manifest.jsonl`, `t02-spotcheck.md`,
    `t02-bakeoff-status.md`, `t02-bakeoff.md`, `t02-bakeoff-rescore-v4.md`,
    `t02-prompt-v5.md`, `t02-bakeoff-v5.md`,
    `t02-bakeoff-v5-70b-metrics.json`, `t02-thresholds.md`, `t02-pilot.md`,
    `t02-prompt-v2/v3/v4.md`, `t02-metrics.json`, `make_model_labels.py`,
    `t02-bakeoff-v5-frozen-dev.md`, `t02-bakeoff-v5-70b-frozen-metrics.json`,
    `t02-test.md`, `t02-test-v5-70b-metrics.json`,
    `databricks_notebooks/ai_extraction/thresholds_v1.json`; visor local
    `...-local-data\t02-spotcheck.html` (no versionado).
    **Estado 2026-12-14:** **150/150 etiquetas silver** (90 `dev` + 60 `test`)
    validadas con `labeling.validate_expected`, todas `ok`, sin PII,
    `labeler="model:deepseek-v4-pro"`, `draft=true`. Visor local de 12 `dev`
    generado (semilla 20261213, incluye Multi-site; en `dev` no hay
    `language=es` ni `seniority=Executive`, documentado). Incidencia: la primera
    reanudación sobrescribió 72 etiquetas `dev` por `_write_jsonl`; corregido en
    `f7b8df7` con `_merge_labels` y tests, recuperadas en 3 pasadas, sin pérdida
    final. **Coste:** histórico estimado **1,860070 USD ≈ 1,72 €** en 4 pasadas
    (0,841963 + 0,317196 + 0,468485 + 0,232426); el manifiesto final suma
    0,680310 USD porque solo conserva la última pasada de cada fila (no es el
    libro de costes); factura real `[NO VERIFICADO]`. El smoke previo de 3
    ofertas (0,019410 USD) y el smoke del bake-off (0,007236 €) son históricos.
    **Spot-check humano cerrado (2026-12-14):** **117/120 bloques OK**,
    **3 `Revisar`** (**2,5 %**) = **2 correcciones** de `seniority` aplicadas en
    las etiquetas locales (revalidadas 150/150 `ok`, sin PII, `labeler` y
    `draft=true` intactos) y **1 confirmación** de abstención de `contract`;
    detalle en `t02-spotcheck.md`. **Bake-off completo ejecutado
    (2026-12-14):** 360 llamadas (90 `dev` × `prompt_v1`/`prompt_v4` ×
    `gpt-oss-20b`/`llama-3.3-70b`, concurrencia 4, perfil `vs_code`, modo real,
    sin `test`): **343/360 `ok`, 17 errores** (15 HTTP 429 en 20B, 2 timeout en
    `v1`/70B), 0 fallbacks; **ninguna combinación cumple los umbrales** (la
    mejor, `v4/70b`, schema 97.8 % y evidencia 92.8 %). **`test` no ejecutado**,
    sin ganador; la congelación de `prompt_v1`/`schema_v1`/`model_v1` y
    `thresholds_v1.json` queda **pendiente de decisión humana**; T-02 sigue
    abierta. **Coste del bake-off:** 0.592934 € medidos en `usage` (factura real
    `[NO VERIFICADO]`). Piloto de 3 ofertas: v1+reparación da schema 1.0,
    evidencia 0.957, alucinación 0.043 y skills F1 0.754; v2/v3 se descartan;
    v4 (v1 + anexo mínimo) fue candidato.

    **Ajuste `ai_usage`/`prompt_v5` (commit `88a985a`, `verifier-T-02-adjust.md`
    APTA):** normalización de `ai_usage` corregida (`uses=false` + `type=unknown`
    → abstención) y `prompt_v5` candidato no activo; re-puntuación offline de
    `v4/70b` con el código corregido (90/90, evidencia 95.6 %, alucinación
    4.4 %, 10 fallos; `t02-bakeoff-rescore-v4.md`).

    **Pasada nueva `v5/70b` (2026-12-14, aprobación explícita de la persona,
    `max_tokens=2400`):** 90 `dev`, `prompt_v5` × `llama-3.3-70b`. Primera
    tanda con concurrencia 4: 72 `ok` + 18 HTTP 429 (10 QPS + 8 tokens de
    salida/minuto); reintento de los 18 con concurrencia 1: 18/18 `ok`; total
    **90/90 `ok`, 0 errores, 0 fallbacks**. Re-puntuación offline
    (`rescore_bakeoff.py`, 90/90 emparejadas, 0 ausentes; copia en
    `t02-bakeoff-v5-70b-metrics.json`): schema 94.44 % (85/90; 4 filas por
    evidencia >120 en `benefits`/`languages` y 1 JSON truncado por
    `finish_reason=length`), evidencia 98.06 %, alucinación 1.94 %, skills F1
    47.96 % (P/R 72.91/35.73), must F1 42.84 % (62.24/32.66), seniority
    63.33 %, years 84.78 %, education 82.22 %, contract 47.78 %, ai_usage
    80.00 %, salary 88.89 %, languages F1 44.44 % (41.94/47.27), benefits F1
    60.64 % (61.39/59.90), cobertura 94.44 %, abstención 0.00 %, latencia
    p50/p95 10015/16474 ms, coste/1.000 3.2929 €; **`passed=false` con 9
    fallos** (schema, skills, must, seniority, education, languages, benefits,
    ai_usage y salary). Pasan **evidencia, alucinación, years y cobertura**.
    **Sin ganador congelado**, `test` no ejecutado, `thresholds_v1.json` sin
    cambios; pendiente de decisión de recalibración de umbrales/fusión.
    Detalle en `t02-bakeoff-v5.md`.

    **Coste:** la pasada `v5/70b` costó 0.296362 € medidos en `usage` (factura
    real `[NO VERIFICADO]`): 72 primeras `ok` 0.234493 € + 18 reintentos
    0.061869 €. **T-02 acumulaba ≈2.61 €** (etiquetas ≈1.72 € + bake-off
    0.592934 € + v5/70b 0.296362 €) antes del retry y de `test`, dentro de los
    **3,0 €** del techo de T-02 ampliado por **aprobación explícita de la
    persona (2026-12-14)**; sumando smokes históricos rondaba ≈2.64 €; el techo
    global de desarrollo de 5 € no se supera.

    **Decisión y congelación (2026-12-15, aprobación explícita de la persona):**
    se aprueban los umbrales provisionales recalibrados
    (`thresholds_v1.json`; tabla y justificación en `evidence/t02-thresholds.md`),
    incluida la bajada de `schema_valid_rate` de 0,99 a **0,95** aprobada
    explícitamente el 2026-12-15, la reparación de evidencia >120 en items y
    bloques (`validate.repair_evidence`), la congelación de
    `prompt_v5`/`schema_v1`/`llama-3.3-70b` (`MAX_TOKENS=4000`) y la ejecución
    de la pasada única de `test` (pendiente para el siguiente paso; no ejecutada
    en esta tarea). Re-puntuación offline de `v5/70b` con el código nuevo y los
    umbrales aprobados (`rescore-fixed`): **schema 96.67 % (87/90; de las 4
    filas originales con evidencia >120, 2 se reparan y 2 no son reparables por
    no ser subcadenas normalizadas exactas; 1 fila es JSON truncado a 2400
    tokens), evidencia 98.05 %, alucinación 1.95 %; con schema ≥ 0,95 se
    cumplen los 13 umbrales en `dev`** (con el umbral anterior 0,99 el informe
    daba `passed=false` con 1 fallo de schema). Etiquetas locales revalidadas
    150/150 `ok`, sin PII, `labeler`/`draft` intactos. La pasada `test` se
    ejecutó después el 2026-12-15 (ver abajo) y su resultado se cerró por
    aceptación explícita de la persona el 2026-12-15 (ver «Aceptación y cierre
    de T-02»).

    **Retry `dev`, `rescore-frozen` y pasada única `test` (2026-12-15):** retry
    de la fila truncada `dev` `linkedin-4489695428` con `max_tokens=4000` y
    concurrencia 1 (~89,1 s): HTTP 200 `status=ok`, 0 fallback, pero
    `finish_reason=length` con 4000 tokens de salida (5610 entrada + 4000 salida
    = 9610) y JSON inválido (`Unterminated string`): **el truncamiento
    persiste**; sin 429; coste incremental **0,008153 €** (factura real
    `[NO VERIFICADO]`). Re-puntuación offline final de las 90 `dev`
    (`rescore-frozen`): 90/90 emparejadas, 1280 valores (25 evidencia inválida,
    1251 aceptados), **schema 96,67 % (87/90; 3 inválidas: 2 evidencia >120 no
    reparables `linkedin-4487131048` `benefits[2]` y `linkedin-4488529527`
    `languages[0]` + 1 JSON truncado `linkedin-4489695428` a 4000 tokens)**,
    evidencia 98,05 %, alucinación 1,95 %, skills F1 48,91 % (must 43,12 %),
    seniority 64,44 %, years 89,13 %, education 84,44 %, contract 50,00 %,
    ai_usage 82,22 %, salary 91,11 %, languages F1 47,93 %, benefits F1 63,66 %,
    cobertura 96,67 %, abstención 0,00 %, p50/p95 10015,29/16474,29 ms,
    coste/1.000 3,3176 € (refleja las 90 crudas actuales con la fila retry; el
    gasto incremental del retry es 0,008153 €); **`passed=true` con los 13
    umbrales en `dev`**, que no implica que `test` pase ni recupera la fila
    truncada. **Pasada única `test`** (60 ofertas, contrato congelado
    `prompt_v5`/`schema_v1`/`llama-3.3-70b`, `max_tokens=4000`, concurrencia 1,
    sin reintentos, 642,9 s): **60/60 `ok`, 0 errores, 0 fallbacks**;
    **`passed=false` con 3 fallos**: `evidence_valid_rate` 97,64 % < 98 %,
    `hallucination_rate` 2,36 % > 2 %, `languages_f1` 30,00 % < 40 %; **10/13
    umbrales cumplidos**; schema 95,00 % (57/60, cumple en el límite), 2
    truncamientos (`length` a 4000 tokens: `linkedin-4304179362`,
    `linkedin-4486866248`) y 1 evidencia >120 no reparable
    (`linkedin-4485483859`); 0 PII; coste **0,203084 €** (factura real
    `[NO VERIFICADO]`). Detalle en `t02-bakeoff-v5-frozen-dev.md`,
    `t02-bakeoff-v5-70b-frozen-metrics.json`, `t02-test.md` y
    `t02-test-v5-70b-metrics.json`. **Coste acumulado T-02 ≈2,82 €**
    (etiquetas ≈1,72 € + bake-off 0,592934 € + v5/70b 0,296362 € + retry
    0,008153 € + test 0,203084 €) de los **3,0 €** del techo, remanente ≈0,18 €
    (smokes históricos ≈2,85 €); el techo global de 5 € no se supera. **T-02 se
    cierra por aceptación explícita de la persona (ver abajo); no se cambia nada
    con `test` ni se maquilla el resultado.**

    **Aceptación y cierre de T-02 (2026-12-15, aprobación explícita de la
    persona):** la persona acepta los resultados de la pasada única `test` pese
    a los 3 umbrales provisionales incumplidos (`evidence_valid_rate` 97,64 % <
    98 %, `hallucination_rate` 2,36 % > 2 % y `languages_f1` 30,00 % < 40 %;
    10/13 umbrales cumplidos, `schema_valid_rate` 95,00 % en el límite; 2
    truncamientos a 4000 tokens y 1 evidencia >120 no reparable; 0 PII; 60/60
    `ok`; coste 0,203084 €) y decide seguir con el contrato congelado
    `prompt_v5`/`schema_v1`/`llama-3.3-70b`. Los umbrales provisionales **no se
    cambian**; `test` no se usa para ajustar y no se repite la pasada. T-02 se
    cierra como **desviación aprobada**, con los 3 fallos explícitamente
    registrados sin maquillar; el cierre no convierte los umbrales en verdes.
    Coste acumulado de T-02 **≈2,82 €** de los **3,0 €** del techo (remanente
    ≈0,18 €). Los umbrales absolutos siguen `[NO VERIFICADO]` hasta T-12. Un
    eventual ajuste posterior del contrato se tramitará como tarea aparte
    (T-02b), fuera de este cierre.
  - **Estimación:** 4–6 h de implementación y ejecución, más el spot-check humano
    de 12 ofertas; diff ~300–450 líneas. **Punto de parada y revisión del grupo.**

- [x] **T-02b — Contrato post-T-02: `full_time` por defecto y `MAX_TOKENS=5000` (coste 0 €)** (2026-12-15; no confundir con el smoke histórico T-02b del bake-off, 2026-12-13)
  - **Objetivo:** adecuar el contrato congelado tras el cierre de T-02 (solo
    desarrollo, sin gasto): inferir `contract.schedule = "full_time"` por defecto
    cuando no hay declaración ni señal explícita de jornada parcial/reducida;
    mantener `contract.type` solo declarado; activar `prompt_v6` (derivado de
    `prompt_v5`, que se conserva como candidato histórico) y `MAX_TOKENS=5000`
    (4000 de tope en `test` + 25 % de holgura, aprobado 2026-12-15). No se
    re-etiqueta, no se ejecuta pasada nueva y no se cambian umbrales.
  - **Entregable:**
    - `prompt_v6.md` (v5 con `prompt_version: v6`/`schema_version: v1` y solo los
      cambios de `contract`: `type` solo declarado; `schedule="unknown"` si no
      hay declaración ni señal (la normalización aplica `full_time` por
      defecto), `part_time`/`reduced`/`full_time` explícitos con evidencia ≤120;
      reglas 14, 17 y 23 coherentes).
    - `contract.py`: `PROMPT_VERSION="v6"`, `PROMPT_PATH=prompt_v6.md`,
      `PROMPT_CANDIDATES["v6"]`, `MAX_TOKENS=5000`; `prompt_v5` intacto como
      candidato histórico.
    - `normalize.py`: default `full_time` al normalizar `contract.schedule`
      (`unknown` → `full_time`; `part_time`/`reduced` explícitos se conservan) y
      `ai_confidence` no cuenta el default como valor.
    - `validate.py`: un `schedule` explícito (`full_time`/`part_time`/`reduced`)
      sigue exigiendo evidencia; `type=unknown` + schedule `unknown` previo a
      normalizar se trata como abstención (sin `missing_evidence`, no cuenta como
      valor, exige `r` por `type` unknown); `type` declarado + schedule por
      defecto exige evidencia del `type` y no exige `r`; PII cruda y ≤120
      intactos; `repair_evidence` sigue reparando schedules explícitos con alias.
    - `labeling.py`: reglas 4 y 8 del prompt del etiquetador actualizadas a la
      nueva semántica (solo para futuras generaciones; no se re-etiqueta).
    - `bakeoff.py`: `PROMPT_CHOICES` y `resolve_prompts` aceptan `v6`; `both`
      sigue siendo `v1`/`v4` histórico; `MAX_TOKENS` no se cablea en el runner.
  - **Tests:** `test_ai_contract.py` (v6 activo, v5 histórico sin cambios,
    reglas de contrato), `test_ai_validation.py` (normalización, abstención
    default-only con `r`, `type` declarado con evidencia, `part_time`/`reduced`
    explícitos con evidencia, `full_time` explícito sin evidencia inválido,
    reparación con alias, PII y ≤120), `test_ai_labeling.py` (regla nueva),
    `test_ai_bakeoff.py` (`resolve_prompts("v6")`, parser, carga de v6 y v5) y
    `test_ai_eval.py` (caso `missing_reason` de `contract`).
  - **Comando:** `python -m pytest databricks_notebooks/tests/test_ai_bakeoff.py
    databricks_notebooks/tests/test_ai_contract.py databricks_notebooks/tests/test_ai_cost.py
    databricks_notebooks/tests/test_ai_docs.py databricks_notebooks/tests/test_ai_eval.py
    databricks_notebooks/tests/test_ai_labeling.py databricks_notebooks/tests/test_ai_security.py
    databricks_notebooks/tests/test_ai_spotcheck.py databricks_notebooks/tests/test_ai_validation.py -q`
    y `python databricks_notebooks/ai_extraction/cli.py contract --check`.
  - **Hecho cuando:** el contrato reporta `prompt v6`, `max_tokens 5000`,
    `errors=[]`, los tests pasan y `evidence/t02b-contract-v6.md` registra la
    decisión, los cambios, la semántica de validación, los resultados y los
    límites; `thresholds_v1.json`, `schema_v1.json`, `prompt_v5.md` y los datos
    locales no se tocan; coste 0 € sin red ni re-etiquetado.
  - **Evidencia:** `evidence/t02b-contract-v6.md`, `verifier-T-02b.md` y fila en `evidence.md`.
    **Coste: 0 €.**
  - **Cierre:** Cerrada con verificación independiente **APTA** (`verifier-T-02b.md`; 0 BLOQUEANTE), 196 tests de IA en verde, `contract --check` rc 0 (prompt v6, max_tokens 5000), 0 €.
  - **Estimación:** 2–3 h; diff funcional ~80–120 líneas más tests y docs.
    La medición/re-etiquetado con `prompt_v6` queda pendiente de aprobación y
    presupuesto (no se ejecuta en T-02b).

## 2. Núcleo de extracción

- [x] **T-03 — Contrato, prompt, normalización y validación puros**
  - **Objetivo:** implementar la lógica comprobable sin Spark ni red: construir
    el prompt, validar el JSON, normalizar enums/skills, comprobar evidencia con
    alias ES/EN y rechazar PII de contacto (email/teléfono).
  - **Entregable:** paquete `databricks_notebooks/ai_extraction/` con
    `contract.py`, `prompt.py`, `normalize.py`, `validate.py`, `schema_v1.json`,
    `prompt_v1.md`, `thresholds_v1.json` y `cli.py` (`contract`, `validate`,
    `eval`, `cost`, `metrics`, `convergence`, `docs`).
  - **Tests:** contrato coherente; enums; skills conocidas/desconocidas; years
    `min/max`; evidencia válida/inexistente/ambigua; alias ES/EN; PII
    email/teléfono; JSON inválido; campos extra; abstención con motivo;
    normalización de idiomas y beneficios; `ai_confidence` mínimo.
  - **Comando:** `python -m pytest databricks_notebooks/tests/test_ai_contract.py databricks_notebooks/tests/test_ai_validation.py databricks_notebooks/tests/test_ai_security.py -q`
  - **Hecho cuando:** los tests pasan, el contrato se valida con
    `cli.py contract --check` y no hay dependencias nuevas sin justificar.
  - **Evidencia:** `evidence/t03-contract.md`, `evidence/t03-security.md`,
    `verifier-T-03.md`. **Coste: 0 €.** Cerrada con 89 tests y verificación
    independiente **APTA** (commit `02621e2`).
  - **Estimación:** 5–7 h; diff ~350–450 líneas (se puede dividir en T-03a
    contrato/normalización y T-03b validación/seguridad si supera 400).

- [ ] **T-04 — Runner de extracción por lotes, dedup y fail-soft**
  - **Objetivo:** ejecutar el contrato sobre un DataFrame, deduplicar
    descripciones por hash, calcular/obtener la versión una vez por run, aislar
    errores por fila, reintentar con backoff, medir latencia y no bloquear el job.
  - **Entregable:** `runner.py` con una interfaz inyectable del modelo (real o
    falso); lotes, concurrencia, timeout, reintentos, estados
    `ok/error/skipped/queued`, tokens y coste; una llamada para dos ofertas con
    la misma descripción; notebook/tarea que lo invoca. El runner calcula
    `prompt_hash = sha256(bytes del prompt)`, `schema_hash = sha256(bytes del
    esquema)` y `version_id =
    sha256(prompt_version|schema_version|model|prompt_hash|schema_hash)[:16]`
    **una vez por run**, asegura la fila en `ops.ai_extraction_versions` con
    `MERGE` y pasa el `version_id` a T-05/T-06. `model` es el endpoint de
    producción congelado (`databricks-meta-llama-3-3-70b-instruct`), no el
    etiquetador.
  - **Tests:** doble ejecución sin llamadas nuevas; misma terna dos veces →
    mismo `version_id` y sin duplicados en `ops.ai_extraction_versions`; cambiar
    `prompt_hash` → `version_id` nuevo y re-extracción; rerun con la misma
    versión → cache hit; misma descripción en dos `job_id` → una llamada y dos
    mapas; fallo de una fila; timeout; rate limit; JSON inválido; endpoint caído;
    lote vacío; hard stop con cola; conteos.
  - **Comando:** `python -m pytest databricks_notebooks/tests/test_ai_idempotency.py databricks_notebooks/tests/test_ai_runner.py -q`
  - **Hecho cuando:** los tests pasan con un modelo falso, el `version_id` es
    determinista y una prueba de humo real de 100 filas devuelve estados y
    métricas coherentes.
  - **Evidencia:** `evidence/t04-runner.md`. **Coste: ≤ 0,05 €.**
  - **Estimación:** 5–7 h; diff ~300–400 líneas.

- [ ] **T-05 — Caché de contenido, mapa de ofertas y métricas de ejecución**
  - **Objetivo:** persistir extracciones y mapas sin duplicar ni re-cobrar, con la
    versión del contrato en una sola FK.
  - **Entregable:** DDL de `ops.ai_extraction_versions` (`version_id` PK,
    `prompt_version`, `schema_version`, `model`, `prompt_hash`, `schema_hash`,
    `created_at`); `version_id` determinista
    `sha256(prompt_version|schema_version|model|prompt_hash|schema_hash)[:16]`
    y `MERGE` sobre esa terna para no duplicar ni crear una versión por run;
    `silver.ai_description_extraction` con clave `(description_hash, version_id)`
    y FK a `version_id`; `silver.ai_offer_extraction` con clave
    `(source_scraper, job_id)` y columnas `description_hash` y `version_id`;
    `ops.ai_extraction_runs` con `version_id`; MERGEs idempotentes; estados y
    conteos; tests puros y, si hay entorno, test Spark.
  - **Tests:** doble MERGE no duplica; la misma terna dos veces → mismo
    `version_id`, una fila y sin duplicados; cambiar `prompt_hash` → versión
    nueva y fila nueva sin sobrescribir la antigua; rerun con la misma versión →
    cache hit; misma descripción en dos ofertas → una fila de extracción y dos
    de mapa; cambia la descripción → fila nueva; el join a `version_id` recupera
    prompt/esquema/modelo; `error` se reintenta; reconciliación
    `descripciones_pendientes = ok + error + omitidas + en_cola` y
    `ofertas_pendientes = mapeadas + en_cola`.
  - **Comando:** `python -m pytest databricks_notebooks/tests/test_ai_storage.py -q`
  - **Hecho cuando:** los MERGE son idempotentes, el `version_id` es
    determinista, los conteos cuadran con cola y la tabla conserva el JSON crudo,
    la evidencia y el `version_id`. Si Spark no está disponible, los tests puros
    cubren clave/reconciliación y el test de integración queda `[NO VERIFICADO]`.
  - **Evidencia:** `evidence/t05-idempotency.txt`. **Coste: 0 €.**
  - **Estimación:** 4–6 h; diff ~250–350 líneas. **Punto de parada y revisión
    del grupo.**

## 3. Integración en gold y BI

- [x] **T-06 — 19 escalares y puentes en gold sin regresión**
  - **Objetivo:** llevar la última extracción `ok` a `gold.fact_offers` y a las
    tablas puente, sin cambiar la granularidad ni la semántica actual.
  - **Entregable:** DDL de las 19 columnas `ai_*`; `fact_offer_skills_ai`,
    `fact_offer_languages`, `fact_offer_certifications`, `fact_offer_benefits`;
    vista `v_fact_offer_skills_all`; join por el mapa oferta→hash y
    `version_id` a `ops.ai_extraction_versions`; regla de elección de la última
    extracción y `ai_confidence` mínimo. `ai_prompt_version` y `ai_model` se
    leen de la versión, no se duplican en la extracción.
  - **Tests:** oferta sin IA conserva `NULL` y sigue en `fact_offers`; oferta con
    dos versiones elige la última `ok`; rerun con la misma `version_id` reutiliza
    la extracción (cache hit) sin duplicar gold; skills regex + IA se unen con
    `source`; no se duplican ofertas; `ai_confidence` es el mínimo; un
    `version_id` sin fila no rompe la oferta; cada campo del esquema tiene
    columna o excepción documentada.
  - **Comando:** `python -m pytest databricks_notebooks/tests/test_ai_gold.py -q`
    y `python -m pytest databricks_notebooks/tests -q`.
  - **Hecho cuando:** la suite completa pasa y una consulta de conteos demuestra
    que `fact_offers` conserva su granularidad y que las ofertas sin IA no
    desaparecen.
  - **Evidencia:** `evidence/t06-gold.md`. **Coste: 0 €.**
  - **Cierre:** Re-verificación independiente **APTA CON CAMBIOS** (`verifier-T-06.md`; 0 BLOQUEANTE; B-1/B-2/M-1/M-3 cerrados y M-2 corregido en este cierre), 18 tests (`test_ai_gold.py`: 15 puros + 3 Spark), 48 columnas físicas en `gold.fact_offers` (29 + 19 `ai_*`), 4 puentes + vista `v_fact_offer_skills_all`, coste 0 €. Conteos reales en Delta quedan `[NO VERIFICADO]` hasta T-08/T-12.
  - **Estimación:** 5–7 h; diff ~300–400 líneas.

- [x] **T-07 — Export de Power BI aditivo (31→50)**
  - **Objetivo:** incluir las 19 columnas escalares en `gold/pbi_export` sin
    tocar las 31 actuales, sin tablas puente y sin visuales.
  - **Entregable:** `PBI_FACT_OFFERS_COLUMNS` y tests actualizados a 50 columnas;
    `description_clean` se conserva; las 6 tablas y `meta.json` intactos; no se
    añaden Parquet de puentes.
  - **Tests:** las 31 columnas actuales siguen; las 19 nuevas aparecen; el
    export no elimina `description_clean` (el export web sí lo excluye); el
    tamaño no se dispara.
  - **Comando:** `python -m pytest databricks_notebooks/tests/test_pbi_export.py -q`
  - **Hecho cuando:** el test pasa, el export local se genera y la persona puede
    hacer un **refresh completo** con el warehouse `STOPPED`; si no se puede
    ejecutar sin ella, queda `[NO VERIFICADO]` y no se afirma que el informe
    funciona.
  - **Evidencia:** `evidence/t07-export.md`. **Coste: 0 € + refresh ordinario.**
  - **Cierre:** Verificación independiente **APTA CON CAMBIOS** (`verifier-T-07.md`; 0 BLOQUEANTE; M-1/M-2 corregidos), 50 columnas únicas (31 actuales intactas + 19 `ai_*` nullables), 48 físicas = 48 gold + `GeoCountry`/`GeoRegion`, 6 tablas y `meta.json` intactos, sin puentes, `description_clean` conservada, coste 0 €. Refresh completo de Power BI y export ADLS real quedan `[NO VERIFICADO]` hasta T-08/T-12.
  - **Estimación:** 3–5 h; diff ~200–300 líneas.

- [x] **T-08 — Tarea en el job y run de dev**
  - **Objetivo:** integrar la extracción en el bundle con el grafo y el timeout
    correctos, y medir el run real.
  - **Entregable:** `resources/elt.job.yml` con `AI_Description_Extraction`,
    dependencias, `run_if`, timeout y parámetros; `bundle validate` en dev; run
    de dev con lote pequeño; medición de duración y coste.
  - **Tests/métricas:** `bundle validate` 0; run ≤ 25 min; gold y exports siguen
    si la IA falla (simulación); la tarea no duplica filas; coste del run.
  - **Restricción:** si no cabe, **no se crea un job aparte sin aprobación**; se
    registra la desviación y se pide decisión.
  - **Comando:** `databricks bundle validate -t dev --profile <perfil>` y
    `databricks jobs run-now ...` (run autorizado).
  - **Hecho cuando:** el run de dev cierra con las tareas de negocio en verde, la
    IA dentro del presupuesto y el grafo tolera su fallo; se registra el coste.
  - **Evidencia:** `evidence/t08-dev-run.txt`. **Coste: ~0,75 € estimados**
    (run 1 degradado por parseo de `ai_query` + corrección + probe + run 2
    corregido; factura real `[NO VERIFICADO]`). **Cierre 2026-12-16:** `bundle
    validate` 0; run 2 `178250095234395` 12 min 45 s y 10/10 tareas SUCCESS
    (IA `degraded` 6 ok + 8 error de validación, 95.385/13.364 tokens,
    0,0627208 €, cap 0,05 superado en 0,0127 documentado para T-10); gold y
    exports verdes sin abrir el warehouse (`STOPPED`), 38.863 ofertas sin
    duplicar, 6 con IA, puentes y export PBI 50 columnas verificados por
    AzCopy+pyarrow; 8731 ofertas con descripción vacía (skipped) documentadas
    para T-12.
  - **Estimación:** 4–6 h; diff ~150–250 líneas. **Punto de parada y revisión
    del grupo.**

## 4. Endurecimiento y observabilidad

- [x] **T-09 — Auditoría, métricas y revisión humana**
  - **Objetivo:** hacer visible lo que hizo la IA y permitir una revisión humana
    pequeña por run.
  - **Entregable:** escritura de `ops.ai_extraction_runs` con `version_id`,
    ofertas, descripciones, cola, tokens, coste y latencia; check en
    `Publish_Run_Summary`; vista `gold.v_ai_review_sample` (muestra determinista
    por hash) y tabla `ops.ai_review`; documentación de la revisión.
  - **Tests:** una fila por run; tokens/coste/latencia; `degraded` visible; la
    muestra es determinista y no expone email/teléfono; los nombres propios
    quedan a revisión humana (`[NO VERIFICADO]`).
  - **Comando:** `python -m pytest databricks_notebooks/tests/test_ai_metrics.py -q`
    y `python databricks_notebooks/ai_extraction/cli.py metrics --last`
  - **Hecho cuando:** la métrica se escribe, el check se ve en el resumen y la
    persona puede revisar 10–20 ofertas con evidencia.
  - **Evidencia:** `evidence/t09-metrics.txt`, `t09-review-sample.md`.
    **Coste: 0 €.**
  - **Cierre 2026-12-16:** `metrics.py` (muestra determinista, redacción PII,
    `ops.ai_review`/`gold.v_ai_review_sample`, `build_run_check`),
    `ai_review.ipynb`, check `ai_extraction_status` en `Run_Metrics`/
    `run_summary` con `ai_cap_run_eur` cableado desde el job, y
    `cli.py metrics --last`; 14 tests `test_ai_metrics.py` + 77
    `test_run_metrics.py` en verde; CLI exit 0 sobre run real con 6 ofertas/
    83 filas sin PII; snapshot `t09-last-run.json` y muestra
    `t09-review-sample.md` y script reproducible `make_t09_snapshot.py`;
    escritura Delta de `ops.ai_review` y muestra 10–20 en T-12. **Desviación
    registrada:** diff funcional ~650–700 líneas (> ~400 de la convención)
    aceptado para no fragmentar T-09; verificación APTA CON CAMBIOS (0
    BLOQUEANTE de código; solo higiene de staging).
  - **Estimación:** 3–5 h; diff ~200–300 líneas (real ~650–700, desviación
    registrada).

- [x] **T-10 — Seguridad, adversarios y hard stop de coste**
  - **Objetivo:** demostrar que la descripción no puede cambiar el contrato y que
    el coste no se desborda.
  - **Entregable:** tests adversarios de inyección, delimitadores, JSON malicioso,
    PII email/teléfono y salida con campos extra; prueba del hard stop por run y
    por mes con `month_to_date`; documentación de límites y fallback. La
    detección de nombres propios queda `[NO VERIFICADO]`.
  - **Tests:** inyección no altera esquema; PII se rechaza; coste > techo de run
    o de mes detiene y deja `queued`; un `degraded` no rompe gold; la
    reconciliación con cola cuadra.
  - **Comando:** `python -m pytest databricks_notebooks/tests/test_ai_security.py databricks_notebooks/tests/test_ai_cost.py -q`
  - **Hecho cuando:** los tests pasan y el informe de seguridad no tiene
    `BLOQUEANTE`.
  - **Evidencia:** `evidence/t03-security.md`, `t10-cost.md`. **Coste: 0 €.**
  - **Cierre 2026-12-16 (correcciones de revisión):** `RunBudget` en
    `runner.py` reserva por intento (reintentos incluidos), liquida exactamente
    una vez por intento (sin doble `settle`; cubre excepción tras respuesta
    válida y concurrencia) y deja `queued`/corta con `budget_exhausted`; el uso
    se normaliza y el coste se liquida antes de `parse_content`, de modo que
    JSON inválido/truncado (incluido `finish_reason=length`) conserva tokens,
    coste y reintentos; límite 0 bloquea estimaciones positivas (coste 0 puede
    reservarse) y el cap efectivo se aplica también con estimación `cost_zero`;
    `hard_stop`/`hard_stop_reason` reflejan también el corte de
    reintento (`run_cap`/`month_cap`, se conserva `month_cap_exhausted`);
    `cost.month_to_date_eur` + `storage.month_to_date_cost` leen
    `ops.ai_extraction_runs` sin warehouse y el notebook pasa
    `month_to_date_eur`; tests adversarios y de coste ampliados (43 = 19
    security + 24 cost; + 47 runner/idempotencia/storage = 90 passed;
    `test_ai_docs.py` 12 passed con el test del stub `metrics --last`
    actualizado al contrato real de T-09); `contract --check` 0;
    `convergence --check` 14/14 RF 0; sin BLOQUEANTE de seguridad; coste 0 €.
    Límites y fallback en `t10-cost.md`/`t03-security.md`; factura real
    `[NO VERIFICADO]` hasta T-12.
  - **Estimación:** 4–6 h; diff ~200–300 líneas.

- [x] **T-11 — Protocolo de agentes, convergencia y `AGENTS.md`**
  - **Objetivo:** dejar el método reproducible para las specs siguientes.
  - **Entregable:** `convergence.md` con la matriz RF → comando → evidencia →
    estado; `cli.py convergence --check`; checklist de verificación; `AGENTS.md`
    con el protocolo de 7 pasos y la política de push sin consentimiento previo
    y de merge/tag/borrado de la rama solo con petición explícita; plantilla de
    informe `verifier-T-XX.md`.
  - **Comprobación:** `python databricks_notebooks/ai_extraction/cli.py
    convergence --check specs/013-Governed-AI-Extraction/convergence.md` sale 0;
    todas las RF tienen comando y evidencia; el diff de `AGENTS.md` se presenta
    antes de aplicarlo.
  - **Hecho cuando:** el protocolo está escrito, aprobado y aplicado en
    `AGENTS.md`; la matriz de convergencia está al día.
  - **Evidencia:** `convergence.md`, `verifier-T-XX.md`, commit de `AGENTS.md`.
    **Coste: 0 €.**
  - **Cierre 2026-12-16:** protocolo de 7 pasos y política de push/merge
    aplicada en `AGENTS.md` tras revisión y aprobación de la persona (ajuste:
    push sin consentimiento previo, preguntando dudas a la persona y haciendo el
    push tras aplicar su respuesta; merge a `main`, tag y borrado de la rama
    solo con petición explícita); `convergence.md` al día (14/14 RF,
    `convergence --check` rc 0) e historial con `verifier-T-11.md`;
    `verification-checklist.md`, `verifier-template.md` y `verifier-T-11.md`
    cerrados (0 BLOQUEANTE; 1 MENOR documental e INFO corregidos en cierre);
    `convergence --check` rc 0 y `test_ai_docs.py` 12 passed; evidencia en
    `t11-protocol.md`; coste 0 €; commit de T-11 pendiente de ejecutar por el
    orquestador.
  - **Estimación:** 3–4 h; diff documental ~200–300 líneas.

## 5. Cierre

- [x] **T-12 — Comprobación real y cierre**
  - **Objetivo:** demostrar que la extracción funciona en el run programado y no
    rompe nada.
  - **Comprobaciones:** run programado con la tarea; `cli.py eval` sobre el lote
    real con `databricks_notebooks/ai_extraction/thresholds_v1.json`; tareas de
    negocio en verde; `ops.ai_extraction_runs` con `status=ok` o `degraded`
    justificado; reconciliación con cola; **verificar en Delta `ops.ai_review`
    y `gold.v_ai_review_sample` (existencia, contenido, valor/evidencia/
    confianza, muestra de 10–20 ofertas) y que `Publish_Run_Summary` escriba
    `ai_extraction_status` en `ops.run_metrics`/su salida; regenerar
    `evidence/t09-last-run.json` con `make_t09_snapshot.py` o leer la tabla
    real para `cli.py metrics --last`**; **refresh completo de Power BI** con 50
    columnas y warehouse `STOPPED` antes y después; dashboard web publicado con
    `data_date` esperada; coste registrado; sin regresión de conteos.
  - **Comando:** `databricks jobs get-run <id>` + `cli.py eval ...` + refresh de
    Power BI + workflow del dashboard + `docs/costs.md`.
  - **Hecho cuando:** la comprobación real está en verde y la persona aprueba el
    merge; si falla, se corrige en esta spec y se repite.
  - **Evidencia:** `evidence/t12-prod-run.txt`. **Coste: run ordinario de
    producción + tokens ≤ 1 €/mes + refresh ordinario.**
  - **Cierre 2026-12-17:** run de producción manual autorizado `488862236403509`
    SUCCESS 10/10 tareas en 21 min 0,92 s; IA `degraded` fail-soft 64 ok / 9
    error / 1 skipped / 31.493 en cola con reconciliación ok; 0,200318 €
    estimados dentro del cap de 0,25 € (factura `[NO VERIFICADO]`);
    verificación Delta de `ops.ai_review`/`gold.v_ai_review_sample` (180 filas /
    12 ofertas, 0 PII), `ops.run_metrics` con `ai_extraction_status`, exports
    PBI 38.886 x 50, `metrics --last` exit 0 y `eval` sobre `test` congelado
    exit 1 esperado (los mismos 3 fallos aceptados). Refresh completo de Power
    BI confirmado por la persona el 2026-12-17 con warehouse `STOPPED` y 0
    consultas en el historial SQL. **Quedan pendientes** el run programado del
    2026-12-20 (ordinario) y el dashboard público, que se publica post-merge:
    el `workflow_dispatch` desde la rama fue rechazado por la protección
    `github-pages` (solo permite `main`) y, según instrucción de la persona
    (2026-12-17), se hará merge a `main` y se despachará desde `main` tras el
    merge; no se declara publicado. Verificación independiente
    `verifier-T-12.md` **APTA CON CAMBIOS** (0 BLOQUEANTE, 0 MAYOR, 2 MENOR
    corregidos en este cierre; 1 INFO). Evidencia `t12-prod-run.txt`,
    `t12-review-sample.md` y `t09-last-run.json`. Coste T-12: 0,200318 €
    estimados de tokens + ~0,31 € estimados de clúster ordinario de producción
    (facturas `[NO VERIFICADO]`), 0 € de desarrollo.
  - **Estimación:** 2–3 h; diff ~100–200 líneas.

- [x] **T-13 — Documentación, aprendizaje y roadmap**
  - **Objetivo:** que otra persona pueda mantener y repetir el proceso.
  - **Entregable:** `docs/ai/governance.md` con contrato, coste, evaluación,
    errores reales y protocolo; actualización de `docs/databricks-de/roadmap.md`
    y `docs/es/ROADMAP.md`; `docs/costs.md`, `docs/RUNBOOK.md` y `AGENTS.md` con
    **50 columnas, 6 Parquet** y la política vigente (push sin consentimiento
    previo; merge/tag/borrado de la rama solo con petición explícita); enlaces a
    evidencias.
  - **Comprobación:** `python -m pytest databricks_notebooks/tests/test_ai_docs.py -q`
    y revisión del diff; la nota explica por qué se eligió el modelo, cuánto
    cuesta, cómo se mide y qué se haría si falla; no hay secretos ni PII.
  - **Hecho cuando:** la documentación está publicada y enlazada desde la spec.
  - **Evidencia:** `evidence/t13-docs.md`. **Coste: 0 €.**
  - **Cierre 2026-12-17:** entregables `docs/ai/governance.md`,
    `docs/databricks-de/roadmap.md`, `docs/es/ROADMAP.md`, `docs/RUNBOOK.md`
    (50 columnas, 6 Parquet + `meta.json` y 10 tareas), `docs/costs.md`
    (T-13 0 €), `AGENTS.md` (diff presentado, aprobado por la persona el
    2026-12-17 y aplicado en la rama) y `evidence/t13-docs.md`; comprobaciones
    `cli.py docs --check` exit 0 (6/6), `test_ai_docs.py` 12 passed y
    `convergence --check` exit 0 (14/14; RF-13 `Verde`); 40 enlaces relativos
    verificados y 0 secretos/PII; verificación independiente
    `verifier-T-13.md` **APTA CON CAMBIOS** (0 BLOQUEANTE, 0 MAYOR, 3 MENOR
    documentales corregidos en este cierre; 1 INFO). **Coste: 0 €.** Quedan
    pendientes `[NO VERIFICADO]` el dashboard público post-merge + dispatch, el
    run programado del 2026-12-20, las facturas reales, la calidad absoluta y
    nombres propios, y la medición de `prompt_v6`.
  - **Estimación:** 3–4 h; diff documental ~250–350 líneas. **Punto de parada y
    revisión final del grupo.**

## 6. Dependencias y orden

```
T-01 ─> T-03 ─> T-02 ─> T-02b ─> T-04 ─> T-05 ─> T-06 ─> T-07 ─> T-08 ─> T-09 ─> T-10 ─> T-11 ─> T-12 ─> T-13
```

- **T-03 se implementa antes de ejecutar T-02** porque aporta `cli.py eval`,
  `eval.py` y `thresholds_v1.json`; el bake-off de T-02 usa ese núcleo.
- **T-02 está cerrada** (`[x]`, aceptación explícita de la persona el
  2026-12-15 como desviación aprobada): congeló `prompt_v5`, `schema_v1` y
  `llama-3.3-70b` (`MAX_TOKENS=4000`).
- **T-02b va antes de T-04** (decisión 2026-12-15, 0 €): activa `prompt_v6`
  derivado de `prompt_v5` (histórico), `MAX_TOKENS=5000` y la regla de
  `contract.schedule`: el modelo abstiene `unknown` si no hay declaración/señal
  y la normalización infiere `full_time` por defecto; el contrato debe estar
  estable antes de implementar el runner. La medición/re-etiquetado con v6 queda pendiente de aprobación y
  presupuesto.
- T-04/T-05 pueden ir en paralelo si el contrato está estable, pero se commitean
  por separado.
- T-06/T-07 dependen de T-05; T-08 de T-06/T-07.
- T-12 no se ejecuta hasta que T-11 esté cerrada y la persona lo autorice.

## 7. Presupuesto acumulado

| Fase | Coste esperado | Techo |
|---|---:|---:|
| T-01 | ~0,01 € | 0,05 € |
| T-02 | ~2,82 € (etiquetas 1,72 € + bake-off 0.592934 € + v5/70b 0.296362 € + retry 0.008153 € + test 0.203084 €; cerrada por aceptación explícita/desviación aprobada 2026-12-15) | 3,00 € (aprobado 2026-12-14) |
| T-02b | 0 € (solo desarrollo: sin red, sin re-etiquetado ni pasada) | 0 € |
| T-03–T-05 | ≤ 0,05 € | 0,10 € |
| T-06–T-08 | ~0,30 € | 1,00 € (consumido ~0,75 € estimados en T-08; factura real `[NO VERIFICADO]`) |
| T-09–T-11 | 0 € | 0 € |
| T-12 | run ordinario + tokens + refresh | 1 €/mes |
| **Desarrollo** | **~3,6 € previsto; ~4,05 € con T-08 real** | **5 € (consumido ~3,62 € estimados a cierre T-08)** |

Si el bake-off o el run de dev superan el techo, se para y se aprueba antes de
seguir. Todo gasto se anota en `docs/costs.md` con motivo, identificador y coste.
