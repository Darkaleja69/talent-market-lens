# Verificaci?n independiente ? T-02 (cierre del spot-check humano)

- **Worktree:** `C:\Users\aleja\Documents\talent-market-lens-013`
- **Rama:** `spec/013-governed-ai-extraction`
- **Fecha:** 2026-12-14
- **Alcance:** diff contra `HEAD` + ficheros sin seguimiento; etiquetas locales `dev`/`test` (solo lectura); JSON local de revisi?n humana; `evidence/t02-spotcheck.md`, `evidence.md`, `tasks.md`, `convergence.md` y `evidence/t02-silver-labels.md`.
- **Condiciones:** sin red, navegador ni credenciales; no se modific? c?digo, etiquetas ni ning?n otro fichero; solo se a?ade este informe. No se copian descripciones, t?tulos, empresas, PII ni evidencias largas.

## Veredicto

**APTA CON CAMBIOS.** No hay `BLOQUEANTE` ni `MAYOR`. El diff es el esperado para el cierre del spot-check humano, las tres etiquetas locales est?n correctas y las 150 etiquetas revalidan `ok`. El ?nico cambio pedido es documental y `MENOR` (H-01: dos frases desactualizadas sobre el spot-check pendiente). El diff de los 5 ficheros est? listo para commit at?mico; si se aplica H-01 antes de commitear, a?adir `evidence/t02-bakeoff-status.md` y el retoque de una l?nea en `t02-silver-labels.md`.

## Criterio por criterio

| # | Criterio | Resultado | Evidencia |
|---|---|---|---|
| 1 | Diff contra `HEAD` + untracked | **CUMPLE** | 4 modificados + 1 sin seguimiento, todos bajo `specs/013-Governed-AI-Extraction/`: `convergence.md`, `evidence.md`, `evidence/t02-silver-labels.md`, `tasks.md` y `evidence/t02-spotcheck.md`. No entran etiquetas locales, manifiesto, bake-off, `thresholds_v1.json`, `spec.md`, `plan.md`, c?digo ni tests. |
| 2 | Etiquetas locales `dev` corregidas | **CUMPLE** | `linkedin-4454649500`: `expected.seniority` `v="Mid-Senior"`, `c="low"`, `r=null`, evidencia de 47 caracteres igual a la documentada y subcadena literal/normalizada de `description_clean`. `linkedin-4468148458`: `v="Senior"`, `c="medium"`, `r=null`, evidencia de 57 caracteres (guion U+2013) id?ntica a `expected.years.e`, subcadena literal/normalizada de `description_clean`. `multi-site-gd_1010337919266`: `expected.contract` sin cambios (`type="unknown"`, `schedule="unknown"`, `c="high"`, evidencia de 63 caracteres, `r` documentado). Las tres tienen nota `human spot-check 2026-12-14` en `notes`. |
| 3 | Resto de filas y split `test` | **CUMPLE** | Solo 3 filas `dev` tienen nota de spot-check; las otras 87 `dev` y las 60 `test` conservan `pending human spot-check`; ninguna fila `test` tiene nota humana. `labeler="model:deepseek-v4-pro"` y `draft=true` en 150/150; `labeled_at` m?ximo `2026-12-14T06:39:56+00:00` (ninguna fila regenerada en la ventana del spot-check). `description_hash` de las 150 coincide con el manifiesto versionado (`7063fc0`); `description_clean` y `title` coinciden con `goldset_local.jsonl` en 150/150. |
| 4 | Revalidaci?n independiente de 150 etiquetas | **CUMPLE** | `labeling.validate_expected`: 90/90 `dev` `ok` + 60/60 `test` `ok` = **150/150**, 0 errores; `validate.find_pii` sobre `expected` (valores y evidencias): 0 hallazgos; `labeler` y `draft=true` intactos en 150/150. |
| 5 | `evidence/t02-spotcheck.md` | **CUMPLE** | Documenta 12 ofertas `dev`, 120 bloques (10 campos ? 12), **117 `OK` (97,5 %)** y **3 `Revisar` (2,5 %)** = **2 correcciones y 1 confirmaci?n**; coincide con el JSON local (120 entradas, 12 `sample_id`, 10 campos cada uno, 117 `OK`/3 `Revisar`). Documenta la contradicci?n de `linkedin-4468148458` con la regla de la gu?a como correcci?n humana (`t02-spotcheck.md:55-59`) y la confirmaci?n de `multi-site-gd_1010337919266` (`:42,60-62`). Sin PII, t?tulos, empresas ni descripciones. |
| 6 | Coherencia documental | **CUMPLE con H-01 `MENOR`** | `evidence.md:31,78-83`, `tasks.md:93,137,154-160` (T-02 sigue `[ ]`, bake-off pendiente), `convergence.md:20,45` (RF-6 `En curso`, spot-check cerrado) y `t02-silver-labels.md:10-16,219-224` coherentes. `t02-bakeoff-status.md:57-61` sigue diciendo "spot-check humano pendiente" y `t02-silver-labels.md:109-111` mantiene "hasta el spot-check de 12 y T-12" (H-01). |
| 7 | Tests, convergencia y whitespace | **CUMPLE** | `pytest` (3 ficheros): **46 passed in 0.61s**. `convergence --check`: exit 0, 14/14 RF, `missing=[]`, `invalid=[]`. `git diff --check HEAD`: exit 0 (solo avisos LF?CRLF de Git, sin errores de whitespace). |
| 8 | Sin secretos, tokens ni PII en el diff/untracked | **CUMPLE** | Escaneo de l?neas a?adidas y `t02-spotcheck.md`: 0 emails, 0 tel?fonos, 0 patrones de tokens/secretos/API keys/SAS. `job_id` y `sample_id` son identificadores. Las ?nicas citas son 3 evidencias cortas (H-02, `INFORMATIVO`). |

## Hallazgos del diff

| ID | Severidad | Hallazgo y evidencia | Correcci?n propuesta |
|---|---|---|---|
| H-01 | **MENOR** | `evidence/t02-bakeoff-status.md:57-58,61` sigue diciendo "spot-check humano pendiente" y lo lista como paso 1; `evidence/t02-silver-labels.md:109-111` (secci?n L?mites) a?n dice que la calidad absoluta y los umbrales quedan `[NO VERIFICADO]` "hasta el spot-check de 12 y T-12", aunque el encabezado (`:10-16`) y `evidence.md:80-83` ya dan el spot-check por cerrado (los absolutos siguen `[NO VERIFICADO]` hasta T-12). | Actualizar ambas frases: spot-check cerrado; pendientes bake-off y T-12. No afecta a etiquetas ni tests. |
| H-02 | **INFORMATIVO** | `evidence/t02-spotcheck.md:40-42` incluye, dentro de "Acci?n aplicada", tres citas de evidencia cortas (47, 57 y 63 caracteres; ?120; sin PII, t?tulos ni empresas). El resto del documento solo usa `sample_id`, campo, estado y nota humana; `:22-24` declara "sin evidencias largas", lo que es coherente. | Ninguna acci?n obligatoria; si "sin textos" se interpreta de forma literal, describir la acci?n sin citar la evidencia. |

## Cambios de los que debo enterarme

- **Solo hay cambios en documentaci?n del repo.** Las correcciones se aplicaron en las etiquetas locales fuera del repositorio (`...-local-data\t02-labels-dev.jsonl`); `t02-labels-test.jsonl` no se toc?.
- **Tres filas `dev`:** dos correcciones de `expected.seniority` (`linkedin-4454649500` y `linkedin-4468148458`) y una confirmaci?n sin cambio de `expected.contract` (`multi-site-gd_1010337919266`); en las tres se a?adi? nota humana a `notes`.
- **Contrato de datos intacto:** `labeler`, `draft=true`, `labeled_at`, `description_clean` y el resto de bloques de `expected` no cambiaron; el manifiesto versionado no cambia y sus 150 `description_hash` siguen coincidiendo.
- **Sin cambios de c?digo, dependencias, `thresholds_v1.json`, `spec.md`, `plan.md` ni tests.** La verificaci?n del respaldo `t02-labels-dev-72.jsonl` muestra que `linkedin-4468148458` difiere de su copia previa ?nicamente en `expected.seniority` y `notes`.
- El JSON de revisi?n humana y las etiquetas con descripciones siguen fuera del repositorio.

## Fallos y riesgos

- **Hechos verificados:** alcance del diff, contenido de las 3 filas, revalidaci?n 150/150 `ok` sin PII, ausencia de m?s notas de spot-check en `dev` y en `test`, coincidencia de hashes de descripci?n con el manifiesto, los 46 tests pedidos en verde, `convergence --check` exit 0 y `git diff --check HEAD` exit 0.
- **Suposiciones/limitaciones:** no existe copia previa completa byte a byte de las 90 filas `dev`; para `linkedin-4454649500` y `multi-site-gd_1010337919266` la ausencia de otros cambios se comprob? por invariantes (`description_hash`, `description_clean`/`title` frente a `goldset_local.jsonl`, patr?n de `notes`, `labeled_at` anterior al spot-check y validaci?n completa), no por diff contra un snapshot completo. Para `linkedin-4468148458` s? hay comparaci?n directa contra `t02-labels-dev-72.jsonl`.
- **Riesgo bajo:** H-01 es una inconsistencia documental que puede confundir en el siguiente paso (bake-off); corregirla antes de cerrar el grupo.

## Qu? no se pudo comprobar

- `[NO VERIFICADO]` La factura real de OpenCode Go/Databricks (requiere red/credenciales, fuera de alcance).
- `[NO VERIFICADO]` La suite completa `databricks_notebooks/tests` (solo se ejecutaron los 3 ficheros de test indicados por el alcance de la tarea).
- `[NO VERIFICADO]` Comparaci?n byte a byte de las 90 etiquetas `dev` contra un snapshot previo completo al spot-check (inexistente localmente); cubierto con las invariantes anteriores.

## Resultado exacto de los comandos

```text
python -m pytest databricks_notebooks/tests/test_ai_labeling.py databricks_notebooks/tests/test_ai_spotcheck.py databricks_notebooks/tests/test_ai_docs.py -q
..............................................                           [100%]
46 passed in 0.61s
```

```text
python databricks_notebooks/ai_extraction/cli.py convergence --check specs/013-Governed-AI-Extraction/convergence.md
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
exit=0
```

```text
git diff --check HEAD
exit=0
```

(salida previa: 4 avisos de Git `LF will be replaced by CRLF` en los 4 ficheros modificados; sin errores de whitespace)

## Alcance exacto para el commit at?mico

Ficheros del diff/untracked (5):

- `specs/013-Governed-AI-Extraction/convergence.md` (modificado)
- `specs/013-Governed-AI-Extraction/evidence.md` (modificado)
- `specs/013-Governed-AI-Extraction/evidence/t02-silver-labels.md` (modificado)
- `specs/013-Governed-AI-Extraction/tasks.md` (modificado)
- `specs/013-Governed-AI-Extraction/evidence/t02-spotcheck.md` (nuevo, sin seguimiento)

Adem?s, este informe de verificaci?n es un fichero nuevo sin seguimiento: `specs/013-Governed-AI-Extraction/verifier-T-02-spotcheck.md`. En esta rama los informes `verifier-*.md` se versionan (p. ej. `64575b8` solo a?ade `verifier-T-02a.md`), as? que debe entrar en el commit at?mico de la tarea (6 ficheros) o en un commit documental de verificaci?n inmediatamente posterior; no debe quedar fuera del repositorio. Si se aplica H-01 antes del commit, a?adir tambi?n `specs/013-Governed-AI-Extraction/evidence/t02-bakeoff-status.md` (7 ficheros en total). **No** incluir etiquetas locales, JSON de revisi?n, manifiesto, bake-off ni `thresholds_v1.json`. No se hizo commit ni push.

## Confirmaci?n H-01/H-02

- **Fecha:** 2026-12-14.
- **Alcance:** re-revisi?n de `evidence/t02-bakeoff-status.md`, `evidence/t02-silver-labels.md` y `evidence/t02-spotcheck.md`, m?s el estado del worktree. Sin red; sin modificar c?digo ni etiquetas.
- **Veredicto:** **APTA**. No quedan `BLOQUEANTE`, `MAYOR` ni `MENOR`.

| Hallazgo | Estado | Evidencia |
|---|---|---|
| H-01 | **CERRADO** | `t02-bakeoff-status.md:57-62` da el spot-check por cerrado (117/120 OK, 3 `Revisar`, 2,5 %, 2 correcciones y 1 confirmaci?n) y deja como pendientes solo bake-off, `test` y congelaci?n; los pasos se renumeran `1..5`. `t02-bakeoff-status.md` y `t02-silver-labels.md` ya no dicen "spot-check humano pendiente" (solo queda como registro hist?rico en `verifier-T-02a.md:308`). `t02-silver-labels.md:111-112` aclara que los absolutos siguen `[NO VERIFICADO]` hasta T-12 y que el spot-check ya se cerr?. |
| H-02 | **CERRADO** | `t02-spotcheck.md:22-24` declara "sin ... evidencias literales"; las filas `:40-42` describen valor, confianza y procedencia de la evidencia sin citarla. Comprobado que las cadenas literales de evidencia/motivo de las 3 etiquetas no aparecen en el documento. Se mantienen 120 bloques, 117 OK, 3 `Revisar` (2,5 %), 2 correcciones y 1 confirmaci?n; contradicci?n con la gu?a en `:55-59` y confirmaci?n de `contract` en `:60-62`. |
| Alcance | **CUMPLE** | `git diff --name-status HEAD`: 5 documentos modificados bajo `specs/013-Governed-AI-Extraction/` (`convergence.md`, `evidence.md`, `evidence/t02-bakeoff-status.md`, `evidence/t02-silver-labels.md`, `tasks.md`); untracked: `evidence/t02-spotcheck.md` y `verifier-T-02-spotcheck.md`. Sin c?digo, etiquetas locales, manifiesto, bake-off, `thresholds_v1.json`, `spec.md` ni `plan.md`. Escaneo del diff a?adido y documentos nuevos: 0 emails, 0 tel?fonos, 0 secretos. |

### Comandos

```text
python -m pytest databricks_notebooks/tests/test_ai_labeling.py databricks_notebooks/tests/test_ai_spotcheck.py databricks_notebooks/tests/test_ai_docs.py -q
..............................................                           [100%]
46 passed in 0.80s

git diff --check HEAD
exit=0
```

(solo avisos de Git `LF will be replaced by CRLF`; sin errores de whitespace)

### Alcance exacto del commit at?mico (7 ficheros)

1. `specs/013-Governed-AI-Extraction/convergence.md` (modificado)
2. `specs/013-Governed-AI-Extraction/evidence.md` (modificado)
3. `specs/013-Governed-AI-Extraction/evidence/t02-bakeoff-status.md` (modificado)
4. `specs/013-Governed-AI-Extraction/evidence/t02-silver-labels.md` (modificado)
5. `specs/013-Governed-AI-Extraction/tasks.md` (modificado)
6. `specs/013-Governed-AI-Extraction/evidence/t02-spotcheck.md` (nuevo)
7. `specs/013-Governed-AI-Extraction/verifier-T-02-spotcheck.md` (nuevo; si el protocolo separa la verificaci?n, commit documental inmediatamente posterior)

**No incluir:** etiquetas locales, JSON de revisi?n humana, manifiesto, bake-off ni `thresholds_v1.json`. No se hizo commit ni push.
