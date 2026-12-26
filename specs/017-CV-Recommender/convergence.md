# Convergencia — recomendador de CVs con RAG y MLOps (spec 017)

> Matriz de convergencia de la spec 017. El **verificador independiente**
> (contexto fresco) revisa cada tarea y su informe; el orquestador actualiza
> esta matriz y su historial tras el informe; no se declara un RF en verde sin
> comando, evidencia y revisión del diff.
>
> Estados: `Pendiente`, `En curso`, `Verde`, `Desviación aprobada`, `Bloqueado`.
> Un `Bloqueado` o un hallazgo `BLOQUEANTE` impide el commit de la tarea y el
> merge. Los RF con comprobación real pendiente quedan `En curso` con nota
> `[NO VERIFICADO]` hasta su tarea de cierre.
>
> **Comando de convergencia (previsto; T-02 fija la ruta definitiva y mantiene
> la prueba equivalente):**
> `python databricks_notebooks/cv_recommender/cli.py convergence --check specs/017-CV-Recommender/convergence.md`
> debe salir 0 antes del cierre; en el cierre, con `--require-green`, todas las
> filas deben estar en `Verde` o `Desviación aprobada`. T-02 actualiza los
> comandos definitivos de la matriz si cambian los nombres de módulos/CLI/tests.
>
> **Actualizado el 2026-12-26 al abrir la spec:** todas las filas parten en
> `Pendiente`. Presupuesto operativo ≤ 2 €; **0 ventanas de SQL warehouse**;
> warehouse `STOPPED`; 0 € de tokens por defecto; 0 € de serving/Vector
> Search/Model Serving de pago.
>
> **Decisiones de arranque (propuestas, a confirmar en T-01):** página pública
> en v1; LLM opcional desactivado por defecto; embeddings con SVD/co-ocurrencia
> en Python puro (`numpy` solo si T-01 lo justifica y la persona lo aprueba);
> PDF en navegador con `pdf.js` vendoreado; PDF en CLI fuera de v1 salvo
> aprobación; umbrales definitivos se fijan en T-05 tras la línea base.

## Matriz RF → comando → evidencia → estado

| RF | Comando verificable previsto | Evidencia | Estado |
|---|---|---|---|
| RF-1 Privacidad del CV | `python -m pytest databricks_notebooks/tests/test_cv_recommender_cli.py -q -k "privacy or no_network or determinism"` | `evidence/t10-cli.md` | Pendiente |
| RF-2 Contrato/artefacto | `python -m pytest databricks_notebooks/tests/test_cv_recommender_contract.py -q` + `python databricks_notebooks/cv_recommender/cli.py validate --config-dir databricks_notebooks/cv_recommender` | `evidence/t02-contract.md`, `evidence/t07-publish.md` | Pendiente |
| RF-3 Taxonomía/extracción | `python -m pytest databricks_notebooks/tests/test_cv_recommender_extraction.py -q -k "extraction or taxonomy or evidence or determinism"` | `evidence/t03-extraction.md` | Pendiente |
| RF-4 Perfiles/features | `python -m pytest databricks_notebooks/tests/test_cv_recommender_features.py -q -k "profile or bm25 or embedding or reproducible"` | `evidence/t04-features.md` | Pendiente |
| RF-5 Retrieval híbrido | `python -m pytest databricks_notebooks/tests/test_cv_recommender_retrieval.py -q -k "hybrid or filter or ranking or evidence"` | `evidence/t09-retrieval.md` | Pendiente |
| RF-6 Salario/abstención | `python -m pytest databricks_notebooks/tests/test_cv_recommender_retrieval.py -q -k "salary or abstain or coverage"` | `evidence/t09-retrieval.md` | Pendiente |
| RF-7 Evaluación/umbrales | `python -m pytest databricks_notebooks/tests/test_cv_recommender_eval.py -q -k "metrics or threshold or synthetic or holdout"` + `python databricks_notebooks/cv_recommender/cli.py eval --bank databricks_notebooks/cv_recommender/fixtures/synthetic_cvs --artifact <ruta> --require-thresholds` | `evidence/t05-eval.md` | Pendiente |
| RF-8 MLflow/registry | `python -m pytest databricks_notebooks/tests/test_cv_recommender_mlflow.py -q -k "log or register or version or lineage"` + run dev de T-07 | `evidence/t06-mlflow-offline.md`, `evidence/t07-publish.md` | Pendiente `[NO VERIFICADO]` runtime |
| RF-9 Gate/publicación/rollback | `python -m pytest databricks_notebooks/tests/test_cv_recommender_publish.py -q -k "gate or version or meta or rollback or fail_soft"` | `evidence/t07-publish.md`, `evidence/t08-monitor.md` | Pendiente |
| RF-10 Bundle/sin warehouse/fail-soft | `databricks bundle validate -t dev --profile vs_code` + `python -m pytest databricks_notebooks/tests/test_cv_recommender_publish.py -q -k "bundle_task or idempotent or fail_soft"` + `databricks warehouses list --profile vs_code -o json` | `evidence/t07-publish.md`, `evidence/t08-monitor.md` | Pendiente |
| RF-11 Monitorización/drift | `python -m pytest databricks_notebooks/tests/test_cv_recommender_monitor.py -q -k "ops or drift or freshness or alert"` | `evidence/t08-monitor.md` | Pendiente |
| RF-12 CLI determinista | `python -m pytest databricks_notebooks/tests/test_cv_recommender_cli.py -q -k "cli or report or determinism or no_network or privacy"` | `evidence/t10-cli.md` | Pendiente |
| RF-13 Página pública local-first | `python -m pytest databricks_notebooks/tests/test_cv_recommender_site.py -q -k "golden or parity or workflow or privacy"` (+ test JS si aplica) | `evidence/t11-site.md` | Pendiente |
| RF-14 LLM opcional gobernado | `python -m pytest databricks_notebooks/tests/test_cv_recommender_llm.py -q -k "llm or redaction or citation or groundedness or cap or opt_in"` | `evidence/t12-llm.md` | Pendiente |
| RF-15 Calidad/documentación/compatibilidad | `python -m pytest databricks_notebooks/tests/test_cv_recommender_docs.py -q -k "docs or costs or agen"` + `python -m pytest databricks_notebooks/tests -q` + `databricks bundle validate -t dev --profile vs_code` | `evidence/t13-docs-ci.md` | Pendiente |
| RF-16 Presupuesto/prod/convergencia | `databricks warehouses list --profile vs_code -o json` + `python -m pytest databricks_notebooks/tests/test_cv_recommender_docs.py -q -k "costs or convergence"` + `python databricks_notebooks/cv_recommender/cli.py convergence --check specs/017-CV-Recommender/convergence.md --require-green` | `docs/costs.md`, `evidence/t14-prod.md`, `evidence/t15-close.md` | Pendiente `[NO VERIFICADO]` |

## Historial

- **2026-12-26 — apertura:** rama `spec/017-cv-recommender` creada desde `main`
  (`ad70ca9`, con la 016 fusionada) en el worktree
  `talent-market-lens-017`. Documentos `spec.md`, `plan.md`, `tasks.md` y esta
  matriz creados; 15 tareas en 4 bloques con puntos de parada tras T-04, T-08,
  T-12 y T-15; presupuesto ≤ 2 €, 0 ventanas SQL. Todas las filas en
  `Pendiente`.
