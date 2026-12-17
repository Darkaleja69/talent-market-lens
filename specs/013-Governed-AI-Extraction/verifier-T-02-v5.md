# Verificación independiente — T-02 pasada `prompt_v5`/`llama-3.3-70b` (2026-12-14)

> Verificador independiente en contexto fresco, sin red ni credenciales, sin
> modificar código. Alcance: diff actual contra `HEAD` (`88a985a`) y artefactos
> locales de `...-local-data\t02-bakeoff-v5-70b\`.

## Veredicto

**APTA CON CAMBIOS.** Sin `BLOQUEANTE` ni `MAYOR`. Hay **1 `MENOR` documental**
(H-01: la hora UTC de la re-puntuación offline está mal: 23:05 UTC → debe ser
22:05 UTC / 23:05 Europe/Madrid), de corrección trivial en
`evidence/t02-bakeoff-v5.md:15-16`. Con esa corrección, el diff queda **APTA**.
Los 2 `INFO` (H-02 y H-03) no exigen acción. Todos los comandos pedidos pasan y
las cifras, métricas y coste se reproducen exactamente desde los 90 crudos y
las 90 etiquetas `dev` locales.

## Criterio por criterio

| # | Criterio | Resultado | Evidencia |
|---|---|---|---|
| 1 | **Alcance** | **CUMPLE** | `git status --short` (antes de este informe): 7 modificados (`docs/costs.md`, `spec.md`, `plan.md`, `tasks.md`, `convergence.md`, `evidence.md`, `evidence/t02-bakeoff-status.md`) + 2 sin seguimiento (`evidence/t02-bakeoff-v5.md`, `evidence/t02-bakeoff-v5-70b-metrics.json`). Sin código, tests, etiquetas (`spec-013` no existe; últimos tags `spec-011`, `spec-012`), sin cambios en `databricks_notebooks/` ni en `thresholds_v1.json` (`git diff HEAD -- databricks_notebooks/ai_extraction/thresholds_v1.json` vacío), sin crudos/logs versionados. Escaneo regex de emails, teléfonos, `dapi…`, `Bearer`, `access_token`/`api_key`/`secret`/`password`/`sas_token` y URLs en los 9 documentos: **limpio**; solo aparecen 5 IDs de muestra de LinkedIn, todos presentes en los crudos `dev`. |
| 2 | **Cifras y coherencia** | **CUMPLE con H-01 `MENOR`** | **Crudos:** 90 ficheros `v5__70b__*.json`, 90 `status=ok`, 90 `prompt=v5`, 90 `model=70b`, 90 `fallback` vacío, 90 IDs únicos = las 90 etiquetas `dev` (0 IDs de `test`); `finish_reason`: `stop` 89 / `length` 1 (`linkedin-4489695428`, `usage.output_tokens=2400`, `status=ok`). **Schema:** 85/90 (94.44 %) válidas; 5 inválidas = 4 filas con evidencia >120 (`linkedin-4474688606` `benefits`, `linkedin-4484203067` `benefits` + `ai_usage`, `linkedin-4487131048` `benefits`, `linkedin-4488529527` `languages`; 5 errores de campo >120) + 1 JSON truncado (`invalid_json: Unterminated string`, `length`). **Valores (85 filas válidas):** 1240 extraídos, 24 con evidencia inválida, 1212 aceptados; errores: `evidence_not_in_description` 15, `missing_evidence` 9, `salary_without_amount` 4, `missing_reason` 1. **Métricas:** `rescore.json` local y `evidence/t02-bakeoff-v5-70b-metrics.json` son idénticos byte a byte (SHA-256 `73B809F0…ACF23`); re-ejecutar `rescore_bakeoff.py --prompt v5 --model 70b` con las 90 etiquetas `dev` y los 90 crudos reprodujo un informe con el mismo hash exacto. Coinciden todas las cifras (schema 94.44 %, evidencia 98.06 %, alucinación 1.94 %, skills P/R/F1 72.91/35.73/47.96 %, must 62.24/32.66/42.84 %, seniority 63.33 %, years 84.78 %, education 82.22 %, contract 47.78 %, ai_usage 80.00 %, salary 88.89 %, languages 41.94/47.27/44.44 %, benefits 61.39/59.90/60.64 %, cobertura 94.44 %, abstención 0.00 %, p50/p95 10015.2875/16474.2947 ms — percentil nearest de `eval._percentile`, 3.2929 €/1.000), `passed=false` con los 9 fallos listados y pasan evidencia, alucinación, years y cobertura (`contract` sin umbral). **429:** `metrics.json` de la primera pasada registra 18 errores: 10 `Exceeded workspace QPS rate limit` + 8 `Exceeded workspace output tokens per minute rate limit`, 0 fallbacks; `retry-metrics.json` 18/18 `ok`, 0 errores. **Coste:** calculado desde `usage` de los 90 crudos con precios de lista 70B 0.50/1.50 USD/M y 1.08 USD/EUR: total **0.296362 €** (3.2929 €/1.000); primera pasada 72 `ok` **0.234493 €** (3.2568 €/1.000) + reintento 18 **0.061869 €** (3.4372 €/1.000). Factura real `[NO VERIFICADO]` en todos los documentos. Acumulado T-02: 1.72 + 0.592934 + 0.296362 = 2.609296 ≈ **2.61 €** < techo 3.0 € (aprobación explícita 2026-12-14), remanente ≈0.39 €; smokes históricos ≈2.64 €; techo global 5 € no superado. `test` no ejecutado: 0 IDs `test` en crudos, `rescore` solo sobre `dev`, sin artefactos `v5/70b` fuera de `runs\`. **H-01:** `generated_at` 21:59:31Z (primera pasada) y 22:05:01Z (reintento) coinciden, pero `rescore.json`/`rescore.log` tienen mtime **22:05:27Z** (23:05 Europe/Madrid), no 23:05 UTC como dice la cabecera. |
| 3 | **Documentación** | **CUMPLE con H-01 `MENOR`** | `spec.md`, `plan.md`, `tasks.md`, `evidence.md`, `convergence.md` (RF-6/RF-7 `En curso`, historial actualizado), `docs/costs.md` y `t02-bakeoff-status.md` son coherentes en: techo T-02 3.0 € (aprobación explícita 2026-12-14), acumulado ≈2.61 €, remanente ≈0.39 €, smokes ≈2.64 €, global 5 € no superado, `test` no ejecutado, `thresholds_v1.json` sin cambios, sin ganador congelado, `prompt_v5` candidato no activo (`PROMPT_VERSION="v1"`, `PROMPT_PATH=prompt_v1.md`, `MODEL="gpt-oss-20b"` verificados en `contract.py`), T-02 sigue `[ ]` (`tasks.md:93`) pendiente de decisión/recalibración, sin cambiar umbrales. Las referencias históricas a 2.5 €/2.31 € están marcadas como estado anterior. Sin contradicciones de método. H-02: la notación «10 QPS + 8 tokens de salida/minuto» coincide con los **conteos de errores** (10 por límite de QPS + 8 por límite de tokens de salida/minuto), no con valores de límite; redacción mejorable. |
| 4 | **Comandos** | **CUMPLE** | Ver salida exacta abajo: `47 passed in 0.73s`; `convergence --check` rc=0 con 14/14 RF; `git diff --check HEAD` rc=0 (solo avisos LF→CRLF de Git). |

### Salidas exactas de comandos

```text
$ python -m pytest databricks_notebooks/tests/test_ai_labeling.py databricks_notebooks/tests/test_ai_spotcheck.py databricks_notebooks/tests/test_ai_docs.py -q
...............................................                          [100%]
47 passed in 0.73s

$ python databricks_notebooks/ai_extraction/cli.py convergence --check specs/013-Governed-AI-Extraction/convergence.md
{
  "path": "specs/013-Governed-AI-Extraction/convergence.md",
  "rows": 14,
  "missing": [],
  "invalid": [],
  "by_status": {
    "En curso": 4,
    "Verde": 1,
    "Pendiente": 9
  },
  "require_green": false,
  "ok": true
}
Convergencia completa: 14/14 RF con estado y evidencia.
rc=0

$ git diff --check HEAD
rc=0 (solo avisos de Git sobre LF→CRLF en la copia de trabajo; sin errores de espacios)

# Comprobación adicional (offline, sin red)
$ python specs/013-Governed-AI-Extraction/evidence/rescore_bakeoff.py --prompt v5 --model 70b --runs <local>\t02-bakeoff-v5-70b\runs --labels <local>\t02-labels-dev.jsonl --report <temp>\rescore-v5-check.json
hashes equal: True
73B809F0EFCBCE1C70C76E1C1217033A364B932D6E5FC94C0399CD48DF7ACF23
```

## Hallazgos del diff

| ID | Severidad | Ubicación | Evidencia | Acción |
|---|---|---|---|---|
| H-01 | **MENOR** | `specs/013-Governed-AI-Extraction/evidence/t02-bakeoff-v5.md:15-16` | Dice «re-puntuación offline **23:05 UTC**»; el mtime UTC de `rescore.json` y `rescore.log` es **2026-12-14T22:05:27Z** (23:05 Europe/Madrid; el reintento terminó 22:05:01Z). La hora 23:05 UTC es futura respecto al reloj verificado. | Corregir a «22:05 UTC» o «23:05 Europe/Madrid»; no afecta a métricas ni coste. |
| H-02 | **INFO** | `t02-bakeoff-v5.md:76`, `t02-bakeoff-status.md:155-156`, `tasks.md:181`, `evidence.md:112-113`, `convergence.md:20`, `docs/costs.md:434-435` | «10 QPS + 8 tokens de salida/minuto» puede leerse como valores de límite; `metrics.json` demuestra que son conteos: 10 errores por `Exceeded workspace QPS rate limit` + 8 por `Exceeded workspace output tokens per minute rate limit`. | Opcional al tocar el texto: «10 errores por límite de QPS + 8 por límite de tokens de salida/minuto». |
| H-03 | **INFO** | `specs/013-Governed-AI-Extraction/evidence/t02-bakeoff-v5.md:12-16` | La cabecera no cita `max_tokens=2400` en el campo Fecha pero sí en el cuerpo; los logs locales están en UTF-16 y no guardan `argv`, como ya advierte el documento (`:38-40`). | Sin acción; documentado y no altera la reproducibilidad de la re-puntuación. |

Sin otros hallazgos en el diff: no hay `TODO`/`FIXME`, stubs, tests vacíos, secretos, PII, descripciones, títulos, empresas ni evidencias literales en los 7 archivos modificados ni en los 2 nuevos.

## Cambios de los que debo enterarme

- **Sin cambios funcionales:** no se toca código, tests, `thresholds_v1.json` ni etiquetas; el contrato activo sigue siendo `prompt_v1`/`schema_v1`/`gpt-oss-20b` y `prompt_v5` sigue candidato no activo. `prompt_v5.md`, `rescore_bakeoff.py`, `t02-prompt-v5.md`, `t02-bakeoff-rescore-v4.md` y `verifier-T-02-adjust.md` ya venían del commit `88a985a`, no de este diff.
- **Dos ficheros nuevos sin seguimiento que deben entrar en el commit atómico:** `evidence/t02-bakeoff-v5.md` y `evidence/t02-bakeoff-v5-70b-metrics.json`. Este último es una copia exacta de `rescore.json` (incluye `thresholds`, `failures` y `passed`; solo agregados e IDs/umbrales, sin PII).
- **Presupuesto:** el techo de T-02 pasa de 2.5 € a 3.0 € por la aprobación explícita (2026-12-14) de la pasada nueva; gasto acumulado de T-02 ≈2.61 € (remanente ≈0.39 €), smokes históricos ≈2.64 €; techo global de desarrollo de 5 € intacto. El coste de la pasada es suma de `usage` con precios de lista, no factura real.
- **`test` sigue sin usarse** (no hay artefactos `v5/70b` para `test` y la re-puntuación es `split=dev`); no se congela ganador ni umbrales.
- **La re-puntuación es offline** (sin red ni llamadas): reproduce las métricas desde los crudos y `usage` guardados; no sustituye a una ejecución nueva del modelo.

## Fallos y riesgos

- **Hechos verificados:** alcance documental limpio; reproducibilidad exacta del `rescore`; 90/90 `ok`; desglose de 5 schema-inválidos y 24 valores inválidos; desglose de 429 (10 QPS-limit + 8 output-token-limit); coste 0.296362 € (72+18); umbrales sin cambios; documentación coherente salvo H-01; tests/convergence/diff en verde.
- **Suposiciones/limitaciones (no verificadas):**
  - Factura real de Databricks `[NO VERIFICADO]`: solo se comprueba la estimación con `usage` y precios de lista.
  - Concurrencia efectiva 4 en la primera tanda `[NO VERIFICADO]`: no hay campo auditable en `metrics.json`/crudos (el documento ya lo declara en Límites).
  - Aprobación explícita de la persona del techo 3.0 €: consta en spec/plan/tasks/costs/evidencia; no es auditable sin la persona.
  - No se ejecutaron llamadas de red: no se puede auditar del lado del proveedor que no existieran otras llamadas ni demostrar por logs del proveedor que `test` no se tocó; la evidencia local (90 crudos `dev`, 0 `test`) es consistente.
  - Calidad absoluta y umbrales absolutos `[NO VERIFICADO]` hasta T-12; etiquetas silver (concordancia con el etiquetador, no verdad humana).
- **Riesgo residual:** una sola pasada de 90 `dev`; las diferencias pequeñas frente a `v4/70b` son ruido y ningún combo cumple los 13 umbrales; H-01 es solo fecha/hora.

## Alcance exacto del commit atómico

Incluir este informe en el mismo commit documental (misma convención que `verifier-T-02-adjust.md` en `88a985a`); si se corrige H-01 antes del commit, `t02-bakeoff-v5.md` se actualiza en la misma lista:

1. `docs/costs.md` (M)
2. `specs/013-Governed-AI-Extraction/spec.md` (M)
3. `specs/013-Governed-AI-Extraction/plan.md` (M)
4. `specs/013-Governed-AI-Extraction/tasks.md` (M)
5. `specs/013-Governed-AI-Extraction/convergence.md` (M)
6. `specs/013-Governed-AI-Extraction/evidence.md` (M)
7. `specs/013-Governed-AI-Extraction/evidence/t02-bakeoff-status.md` (M)
8. `specs/013-Governed-AI-Extraction/evidence/t02-bakeoff-v5.md` (nuevo; corregir H-01)
9. `specs/013-Governed-AI-Extraction/evidence/t02-bakeoff-v5-70b-metrics.json` (nuevo)
10. `specs/013-Governed-AI-Extraction/verifier-T-02-v5.md` (nuevo, este informe)

**Excluidos:** `databricks_notebooks/**` (sin cambios), `thresholds_v1.json` (sin cambios), `specs/013-Governed-AI-Extraction/evidence/rescore_bakeoff.py` y `t02-prompt-v5.md`/`t02-bakeoff-rescore-v4.md`/`verifier-T-02-adjust.md` (ya en `88a985a`), etiquetas y crudos locales (`...-local-data\t02-*`, `labels-retry.jsonl`, `rescore.json`, logs), `__pycache__/` y `.pytest_cache/` (ignorados), fichero temporal de verificación en `%TEMP%`, sin etiquetas nuevas (`spec-013` no creado) y sin commit/push/merge.

## Confirmación H-01

> Segunda ronda (2026-12-14), tras la corrección de H-01 en
> `specs/013-Governed-AI-Extraction/evidence/t02-bakeoff-v5.md`. Sin cambios de
> código, red ni credenciales.

**Veredicto final: APTA.** Sin `BLOQUEANTE`, `MAYOR` ni `MENOR` abiertos.

- **H-01 cerrado:** `evidence/t02-bakeoff-v5.md:15-16` dice ahora «re-puntuación
  offline **22:05 UTC**», coherente con el mtime UTC de `rescore.json` y
  `rescore.log` (`2026-12-14T22:05:27Z`) y con el reintento (`22:05:01Z`). El
  resto del fichero no cambió y el alcance sigue siendo documental.
- **Comprobación:** `git diff --check HEAD` sale **rc=0** (solo avisos de Git
  LF→CRLF en la copia de trabajo; sin errores de espacios). `git status --short`:
  7 modificados + 3 sin seguimiento (los dos artefactos de evidencia y este
  informe). H-02 y H-03 siguen `INFO` sin acción obligatoria.

### Alcance exacto del commit atómico (final, 10 ficheros)

1. `docs/costs.md` (M)
2. `specs/013-Governed-AI-Extraction/spec.md` (M)
3. `specs/013-Governed-AI-Extraction/plan.md` (M)
4. `specs/013-Governed-AI-Extraction/tasks.md` (M)
5. `specs/013-Governed-AI-Extraction/convergence.md` (M)
6. `specs/013-Governed-AI-Extraction/evidence.md` (M)
7. `specs/013-Governed-AI-Extraction/evidence/t02-bakeoff-status.md` (M)
8. `specs/013-Governed-AI-Extraction/evidence/t02-bakeoff-v5.md` (nuevo, con H-01 corregido)
9. `specs/013-Governed-AI-Extraction/evidence/t02-bakeoff-v5-70b-metrics.json` (nuevo)
10. `specs/013-Governed-AI-Extraction/verifier-T-02-v5.md` (nuevo, este informe)

**Excluidos:** `databricks_notebooks/**`, `thresholds_v1.json`, etiquetas y
crudos/logs locales (`...-local-data\`), `__pycache__/`, `.pytest_cache/`,
`rescore_bakeoff.py`/`t02-prompt-v5.md`/`t02-bakeoff-rescore-v4.md`/
`verifier-T-02-adjust.md` (ya en `88a985a`), sin etiquetas nuevas (`spec-013`
no creado) y sin commit/push/merge.