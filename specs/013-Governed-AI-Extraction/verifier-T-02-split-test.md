# Verificación T-02 — soporte de split `test` en el runner

- **Fecha:** 2026-12-15
- **Rama:** `spec/013-governed-ai-extraction`
- **HEAD revisado:** `3778713` (diff sin commitear, 3 ficheros)
- **Veredicto:** **APTA**

No se ha modificado código ni datos locales; solo se ha escrito este informe.
No se ha ejecutado la pasada real `test` (requiere red/credenciales y es el paso 5
del handoff), por lo que sus resultados reales quedan `[NO VERIFICADO]`.

## Criterios

| # | Criterio | Severidad si falla | Resultado | Evidencia |
|---|---|---|---|---|
| 1 | `--split {dev,test}` con default `dev` en el runner | BLOQUEANTE | Cumple | `specs/013-Governed-AI-Extraction/evidence/run_bakeoff.py:498-503` (choices `dev`/`test`, default `dev`); `run_bakeoff.py --help` muestra `--split {dev,test}`; `test_script_parser_accepts_split` (`databricks_notebooks/tests/test_ai_bakeoff.py:552-560`) |
| 2 | `_read_labels(path, split="dev")` filtra por el split pedido y falla con error claro si no hay filas | BLOQUEANTE | Cumple | `run_bakeoff.py:61`, `run_bakeoff.py:75-77`; `test_script_read_labels_filters_requested_split` (`test_ai_bakeoff.py:273-300`) cubre default `dev`, `dev`, `test` y error `split=test` |
| 3 | `evaluate_combinations(..., split="dev")` propaga `split` a `eval.evaluate` y conserva el default `dev` retrocompatible | BLOQUEANTE | Cumple | `databricks_notebooks/ai_extraction/bakeoff.py:353`, `bakeoff.py:360`; test `test_evaluate_combinations_defaults_to_dev_and_accepts_split` (`test_ai_bakeoff.py:168-190`); única llamada en el repo es el runner (`run_bakeoff.py:616-621`) |
| 4 | `split` registrado en `meta`, `metrics.json` e informe | BLOQUEANTE | Cumple | `meta["split"] = args.split` (`run_bakeoff.py:648`); informe usa `meta.get("split", "dev")` (`run_bakeoff.py:417`, `:423`); metrics usa `meta.get("split", "dev")` (`run_bakeoff.py:479`); test `test_script_report_and_metrics_include_split` (`test_ai_bakeoff.py:376-413`, incluye legacy sin `split`) |
| 5 | Aislamiento `dev`/`test`: no se filtra `test` en evaluación `dev` ni viceversa | BLOQUEANTE | Cumple | El runner filtra filas antes de llamar (`run_bakeoff.py:537`) y `eval.evaluate` vuelve a filtrar el gold por split (`databricks_notebooks/ai_extraction/eval.py:135-138`); dry-run offline con JSONL mixto: `--split test` solo generó `v5__70b__syn-test-1.json` y metrics `split=test`, `samples=1`, `predictions_matched=1`; sin `--split` (default `dev`) solo `syn-dev-1`, `split=dev`, `samples=1`, `predictions_matched=1` |
| 6 | Cambios limitados a lo pedido; sin tocar `thresholds_v1.json`, `contract.py`, `validate.py` ni defaults previos del runner | BLOQUEANTE | Cumple | `git status --short`: solo 3 ficheros modificados (`bakeoff.py`, `run_bakeoff.py`, `test_ai_bakeoff.py`), sin untracked; diff vacío para `thresholds_v1.json`, `contract.py`, `validate.py`; defaults `--prompt both`, `--model both`, `--max-tokens 1200`, `--concurrency 4`, `--limit None`, rutas locales y `--profile vs_code` intactos (`run_bakeoff.py:504-513`); único cambio de ayuda es `--labels` (`run_bakeoff.py:497`) |
| 7 | Tests nuevos completos, deterministas, sin red y con datos sintéticos | BLOQUEANTE | Cumple | Cinco tests nuevos (`test_ai_bakeoff.py:168`, `:273`, `:376`, `:552`, `:609`); usan `DESCRIPTION`/`valid_extraction()` sintéticos de `_ai_fixtures.py`, `tmp_path` y `--dry-run` (no autentican ni llaman a red); parser, `_read_labels`, meta/informe/metrics con split y legacy, default de `evaluate_combinations` y dry-run E2E con `--split test` sin PII real |
| 8 | Sin PII, datos locales ni secretos en el diff | BLOQUEANTE | Cumple | Diff solo contiene lógica y tests; ninguna descripción/oferta real, token, PAT ni credencial; las únicas rutas locales del runner son preexistentes y no se añaden al diff |
| 9 | Estilo/convenciones del repo | MENOR | Cumple con observación | Biblioteca estándar y pytest; mensajes de usuario en español; el informe de límites mantiene texto fijo sobre `90 dev` (ver hallazgos) |

## Hallazgos

- `MENOR — specs/013-Governed-AI-Extraction/evidence/run_bakeoff.py:453 — El texto fijo de la sección Límites dice "el bake-off completo usa 90 dev" también en informes de split test; es cosmético y no afecta al encabezado, que sí muestra el split correcto (`run_bakeoff.py:423`).`
- `INFO — databricks_notebooks/tests/test_ai_bakeoff.py:407 — El test comprueba que no aparezca "ofertas dev" en el informe test; la cadena aislada "dev" sí sigue apareciendo en la sección Límites del informe. No invalida el criterio.`
- `INFO — specs/013-Governed-AI-Extraction/evidence/run_bakeoff.py:497 — El default de --labels sigue siendo t02-labels-dev.jsonl; ejecutar --split test sin --labels falla con rc=2 y mensaje explícito "el JSONL no trae ofertas con split=dev" (si el fichero por defecto solo tiene dev). El handoff ya indica pasar --labels ...t02-labels-test.jsonl; sin acción requerida.`

## Comandos y resultados

1. Suite IA (9 ficheros):
   `python -m pytest databricks_notebooks/tests/test_ai_bakeoff.py databricks_notebooks/tests/test_ai_contract.py databricks_notebooks/tests/test_ai_cost.py databricks_notebooks/tests/test_ai_docs.py databricks_notebooks/tests/test_ai_eval.py databricks_notebooks/tests/test_ai_labeling.py databricks_notebooks/tests/test_ai_security.py databricks_notebooks/tests/test_ai_spotcheck.py databricks_notebooks/tests/test_ai_validation.py -q`
   → **185 passed in 3.63s** (5 tests nuevos respecto a los 180 previos).
2. `python specs/013-Governed-AI-Extraction/evidence/run_bakeoff.py --help`
   → rc 0; aparece `--split {dev,test}` y defaults de opciones sin cambios.
3. `python databricks_notebooks/ai_extraction/cli.py contract --check`
   → rc 0; `prompt_version=v5`, `schema_version=v1`, `model=llama-3.3-70b`, `max_tokens=4000`, `thresholds.schema_valid_rate=0.95`, `errors=[]`.
4. `git diff --check HEAD` → rc 0 (sin errores de whitespace; avisos LF/CRLF de Git por autocrlf).
5. `git status --short` → solo `M databricks_notebooks/ai_extraction/bakeoff.py`, `M databricks_notebooks/tests/test_ai_bakeoff.py`, `M specs/013-Governed-AI-Extraction/evidence/run_bakeoff.py`; sin ficheros nuevos ni untracked.
6. Dry-run offline propio en `C:\Users\aleja\AppData\Local\Temp\opencode\verifier-t02-split` con JSONL sintético (1 `dev` + 1 `test`), sin tocar `...-local-data`:
   - `--split test --prompt v5 --model 70b --limit 1 --concurrency 1 --dry-run` → rc 0; solo `v5__70b__syn-test-1.json`; metrics `split=test`, `samples=1`, `results[0].split=test`, `results[0].samples=1`, `predictions_matched=1`; informe dice `**1** ofertas test`.
   - sin `--split` (default `dev`) mismo JSONL → rc 0; solo `syn-dev-1`; metrics `split=dev`, `samples=1`, `results[0].split=dev`.
   - JSONL solo `test` con default `dev` → rc 2, mensaje `el JSONL no trae ofertas con split=dev`; no se generan métricas.

## Cambios de los que enterarse

- `evaluate_combinations` mantiene default `dev` (a diferencia de `eval.evaluate`, cuyo default es `test`), preservando el histórico del bake-off; cualquier llamador futuro que quiera evaluar `test` debe pasar `split="test"` explícitamente.
- El runner filtra por split en `_read_labels` antes de aplicar `--limit`, por lo que `--limit 1` selecciona la primera oferta del split pedido, no del fichero completo.
- El split también viaja en cada resultado de `eval.evaluate` (`results[*].split`), visible en `metrics.json`.

## No verificado

- `[NO VERIFICADO]` Pasada real de `test` contra los endpoints de Databricks con `t02-labels-test.jsonl` (60 ofertas): requiere red y credenciales; corresponde al paso 5 del handoff. Los tests y el dry-run cubren el flujo offline.
- `[NO VERIFICADO]` Coste/factura real de la pasada `test`; fuera del alcance de este diff.
