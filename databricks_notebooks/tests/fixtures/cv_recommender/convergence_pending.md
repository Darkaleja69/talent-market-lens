# Convergencia (fixture no verde para --require-green)

| RF | Comando verificable previsto | Evidencia | Estado |
|---|---|---|---|
| RF-1 | `python -m pytest databricks_notebooks/tests/test_cv_recommender_cli.py -q` | `evidence/t10-cli.md` | Pendiente |
| RF-2 | `python -m pytest databricks_notebooks/tests/test_cv_recommender_contract.py -q` | `evidence/t02-contract.md` | Pendiente |
| RF-3 | `python -m pytest databricks_notebooks/tests/test_cv_recommender_extraction.py -q` | `evidence/t03-extraction.md` | Pendiente |
| RF-4 | `python -m pytest databricks_notebooks/tests/test_cv_recommender_features.py -q` | `evidence/t04-features.md` | Pendiente |
| RF-5 | `python -m pytest databricks_notebooks/tests/test_cv_recommender_retrieval.py -q` | `evidence/t09-retrieval.md` | Pendiente |
| RF-6 | `python -m pytest databricks_notebooks/tests/test_cv_recommender_retrieval.py -q -k salary` | `evidence/t09-retrieval.md` | Pendiente |
| RF-7 | `python -m pytest databricks_notebooks/tests/test_cv_recommender_eval.py -q` | `evidence/t05-eval.md` | Pendiente |
| RF-8 | `python -m pytest databricks_notebooks/tests/test_cv_recommender_mlflow.py -q` | `evidence/t06-mlflow-offline.md` | Pendiente `[NO VERIFICADO]` runtime |
| RF-9 | `python -m pytest databricks_notebooks/tests/test_cv_recommender_publish.py -q` | `evidence/t07-publish.md` | Pendiente |
| RF-10 | `databricks bundle validate -t dev --profile vs_code` | `evidence/t07-publish.md` | Pendiente |
| RF-11 | `python -m pytest databricks_notebooks/tests/test_cv_recommender_monitor.py -q` | `evidence/t08-monitor.md` | Pendiente |
| RF-12 | `python -m pytest databricks_notebooks/tests/test_cv_recommender_cli.py -q` | `evidence/t10-cli.md` | Pendiente |
| RF-13 | `python -m pytest databricks_notebooks/tests/test_cv_recommender_site.py -q` | `evidence/t11-site.md` | Pendiente |
| RF-14 | `python -m pytest databricks_notebooks/tests/test_cv_recommender_llm.py -q` | `evidence/t12-llm.md` | Pendiente |
| RF-15 | `python -m pytest databricks_notebooks/tests -q` | `evidence/t13-docs-ci.md` | Pendiente |
| RF-16 | `databricks warehouses list --profile vs_code -o json` | `evidence/t14-prod.md` | Pendiente |
| RF-17 | `python -m pytest databricks_notebooks/tests/test_cv_recommender_eval.py -q -k "real or diagnostics or split or leakage or bank"` | `evidence/t13-quality-eval.md` | Pendiente |
