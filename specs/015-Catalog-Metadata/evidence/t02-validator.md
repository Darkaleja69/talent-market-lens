# T-02 — Contrato JSON y validador puro (spec 015)

- **Fecha:** 2026-12-17
- **Rama / worktree:** `spec/015-catalog-metadata` · `talent-market-lens-015` (base `fa0ee2d`)
- **Coste:** 0 € (solo ejecución local; sin red, sin Spark en los tests nuevos, sin CLI de Databricks, sin SQL warehouse)
- **Alcance:** contrato JSON definitivo, módulo puro `databricks_notebooks/catalog_metadata/` y tests offline.

## Archivos

- Nuevos:
  - `databricks_notebooks/catalog_metadata/model.py`: constantes del contrato, dataclasses y `build_model`.
  - `databricks_notebooks/catalog_metadata/loader.py`: carga JSON estricta (rechaza claves duplicadas y `NaN`/`Infinity`), carga de `catalog.json` + los 4 esquemas y validación de forma del inventario de referencia.
  - `databricks_notebooks/catalog_metadata/validate.py`: validación de forma, cobertura estricta, textos, tags, privacidad, PK/FK informativas y matriz de convergencia.
  - `databricks_notebooks/catalog_metadata/cli.py`: subcomandos `validate` y `convergence --check`.
  - `databricks_notebooks/tests/test_catalog_metadata_validate.py`: 51 tests offline con pytest y biblioteca estándar, sin Spark ni red.
- Modificados:
  - `databricks_notebooks/catalog_metadata/__init__.py`: docstring del paquete.
  - `specs/015-Catalog-Metadata/plan.md`: §2 con el contrato JSON definitivo (campos, tags, excepciones por entorno, inventario) y §3 con los subcomandos/CLI y códigos de salida.
  - `specs/015-Catalog-Metadata/spec.md`: RF-9 menciona `environment_exceptions` para los objetos solo presentes en prod.
- Sin cambios: `tasks.md` (T-02 no marcada), `metadata/inventory_reference.json` (se adopta su forma como v1), contenido real de metadata (pendiente de T-04/T-05), `databricks.yml`, notebooks y bundle.

## Decisiones del contrato

- **Formato:** JSON con biblioteca estándar; sin dependencias nuevas. `catalog.json` (comentario y tags del catálogo, sin nombre fijo de catálogo para aplicarse a `${var.catalog}`) y `bronze.json`/`silver.json`/`gold.json`/`ops.json` (un fichero por esquema).
- **Validación estricta de forma:** campos desconocidos, claves JSON duplicadas (también en columnas), columnas duplicadas sin distinguir mayúsculas y tablas duplicadas sin distinguir mayúsculas fallan. Textos en inglés, no vacíos, con longitudes acotadas (`model.TEXT_LIMITS`); `grain` debe empezar por `One row per…`. La comprobación de inglés es heurística (exige letras ASCII `[A-Za-z]`); la calidad lingüística real se revisa en T-04/T-05.
- **Tags:** claves permitidas `layer`, `domain`, `sensitivity`, `freshness`, `managed_by`.
  - Obligatorios: catálogo `domain` + `managed_by`; esquema y tabla `layer` (= nombre del esquema) + `domain` + `managed_by`; columna `sensitivity`.
  - Opcionales válidos en cualquier nivel: el resto de claves permitidas con valor válido.
  - Valores: `layer` ∈ {bronze, silver, gold, ops}; `domain` `[a-z][a-z0-9_]*`; `sensitivity` ∈ {none, internal, confidential, restricted}; `freshness` ∈ {daily, weekly, monthly, manual, static}; `managed_by` = `talent-market-lens`.
- **Tablas y columnas:** tabla exige `comment`, `grain`, `use_when`, `avoid_when`, `freshness`, `caveats`, `tags`, `columns`; opcionales `primary_key`, `relationships`, `known_quality`. Columna exige `comment` y `tags`; opcionales `unit`, `allowed_values`, `provenance`, `contract`, `confidence` (p. ej. contrato y confianza/abstención en columnas de IA de la 013).
- **PK/FK informativas:** `primary_key` es una lista de columnas declaradas de la tabla; cada relación es `{"columns": [...], "references": "<schema>.<table>.<column>"}` y la tabla/columna destino debe existir en la metadata. No se genera ni aplica `ADD CONSTRAINT`; quedan solo documentadas (decisión de la persona, 2026-12-17).
- **Cobertura estricta:** contra el inventario elegido (`--catalog`; por defecto `reference.catalog`), toda tabla y columna viva debe estar descrita o, si es tabla, en `exclusions` con `object` y `reason` no vacíos. Excluir un objeto inexistente, describirlo y excluirlo a la vez, o declarar una tabla/columna que no existe en el inventario falla (salvo la excepción de entorno).
- **Diferencia dev/prod (mecanismo explícito):** campo `environment_exceptions` en el fichero de esquema:
  `{"object": "<tabla>", "environments": ["dev"], "reason": "..."}`.
  El objeto debe estar declarado en `tables` del mismo fichero y el motivo no vacío. Si el entorno del catálogo validado está en `environments`, la tabla declarada puede estar ausente sin fallar y la excepción se cuenta en el resumen (`environment_exceptions_applied`). Los 3 objetos solo presentes en prod (`silver.linkedin_companies`, `gold.v_ai_review_sample`, `ops.ai_review`) se declararán con excepción para `dev` en su fichero de esquema en T-04/T-05, con motivo; el mismo JSON sirve para prod y dev. Una tabla declarada ausente sin excepción en ese entorno falla (RF-8). Una excepción no puede cubrir todos los entornos permitidos (`dev` y `prod`) ni amparar una tabla ausente en todos los catálogos del inventario.
- **Inventario de referencia:** se mantiene la forma del fixture de T-01 (`reference.catalog`, `catalogs.<nombre>.environment`, `schemas.<esquema>.tables.<tabla>.columns[].name`); el validador comprueba su estructura esencial y que `reference.catalog` exista en `catalogs`.
- **Privacidad:** se escanean todos los textos de la metadata (comentarios, grano, casos de uso, frescura, caveats, motivos, tags) buscando correos, teléfonos, URLs con credenciales, tokens/SAS/Bearer/claves asignadas, UUID y hex largos (posibles valores reales de ejemplo). El mensaje de error no reproduce el valor detectado. Los tests construyen los patrones en tiempo de ejecución para no dejar literales sensibles en el repositorio.
- **CLI:** `validate --metadata-dir <dir> [--inventory <json>] [--catalog <nombre>]` (inventario por defecto `<metadata-dir>/inventory_reference.json`) devuelve 0 válido, 1 errores de validación, 2 error de lectura/JSON/UTF-8/inventario; imprime JSON y errores claros en español. Un fichero con UTF-8 inválido se captura en `loader.load_json` como `LoadError` (sin traceback). La ayuda y los mensajes evitan Unicode fuera de cp1252 (flechas ASCII `->`) y la CLI reconfigura `stdout`/`stderr` con `errors="replace"` para no romper en consolas estrechas. `convergence --check <convergence.md> [--require-green]` valida 13 filas RF-1..RF-13, estados permitidos (`Pendiente`, `En curso`, `Verde`, `Desviación aprobada`, `Bloqueado`), comando/prueba siempre no vacío, evidencia obligatoria para `En curso`/`Verde`/`Desviación aprobada` (en `Pendiente`/`Bloqueado` se admite `—`) y `--require-green` exige todas las filas en `Verde` o `Desviación aprobada`; salida 0/1/2.

## Comprobaciones ejecutadas (tras correcciones de verificación)

- `python -m pytest databricks_notebooks/tests/test_catalog_metadata_validate.py -q`
  → **51 passed**.
- Filtros `-k` documentados en `spec.md`/`convergence.md`:
  - `-k load` → 10 passed (41 deselected).
  - `-k coverage` → 12 passed (39 deselected).
  - `-k table_content` → 3 passed (48 deselected).
  - `-k "column_content or privacy"` → 6 passed (45 deselected).
  - `-k tags` → 3 passed (48 deselected).
- `cli.py validate` con fixtures sintéticos válidos (directorio temporal fuera del repo, 4 esquemas + `catalog.json` + inventario) → **rc=0**, resumen `job_offers (prod)`: 5 tablas / 10 columnas descritas y vivas, 0 errores.
- `cli.py validate` con fixture inválido (sin `ops.run_metrics` y sin exclusión) → **rc=1**, error `ops.tables.run_metrics: tabla viva sin describir ni excluir en job_offers (prod)`.
- `cli.py validate` con `gold.json` de bytes UTF-8 inválidos (`\xff\xfe...`) → **rc=2**, mensaje en español `Validación imposible: metadatos del esquema gold no es UTF-8 válido ...`, sin traceback y sin JSON de informe (reproducido por subproceso y por comando directo).
- `cli.py --help`, `cli.py validate --help` y `cli.py convergence --help` con pipe/redirección y `PYTHONIOENCODING=cp1252` → **rc=0**, ayuda en español sin `UnicodeEncodeError` (flechas ASCII `->`).
- `cli.py convergence --check specs/015-Catalog-Metadata/convergence.md` → **rc=0**, matriz estructuralmente válida (13/13 filas, todas `Pendiente`; el placeholder `—` de evidencia se admite en `Pendiente`).
- `cli.py convergence --check specs/015-Catalog-Metadata/convergence.md --require-green` → **rc=1**, las 13 filas reportadas como `estado Pendiente no es verde` (comportamiento esperado al no estar cerrada la matriz).
- `python -m pytest databricks_notebooks/tests -q` (suite existente de 620 tests, lanzada antes de añadir el fichero nuevo) → `[NO VERIFICADO]` como verificación concluyente: se lanzó localmente (~47 min) y no dejó fallos registrados en `.pytest_cache/v/cache/lastfailed` (`{}`), pero el resumen `-q` no se conservó (la tubería solo capturó líneas de parada de Spark), por lo que no se cita como ejecución completa reproducible. Los 51 tests nuevos sí se ejecutaron y pasaron por separado.

## Correcciones tras la verificación T-02 (2026-12-17)

- **MAYOR corregido — UTF-8 inválido:** `loader.load_json` captura `UnicodeError` además de `OSError` y lo convierte en `LoadError`; `cli.py validate` devuelve rc=2 con mensaje en español sin traceback. Tests nuevos: `test_load_rejects_invalid_utf8_json_file` y `test_cli_validate_invalid_utf8_returns_exit_code_2_without_traceback` (subproceso con `PYTHONIOENCODING=cp1252`).
- **MENOR corregido — `--help` en cp1252:** la ayuda de `convergence` usa `->` en vez de `→` y `cli.main` reconfigura `stdout`/`stderr` con `errors="replace"`. Test nuevo: `test_cli_help_works_with_cp1252_pipe` (`--help`, `validate --help`, `convergence --help` en subproceso cp1252); comprobación manual con pipe/redirección rc=0.
- **MENOR corregido — `environment_exceptions`:** se rechaza una excepción cuyos `environments` cubran todos los entornos permitidos (`dev` y `prod`) y también una excepción que ampare una tabla ausente en todos los catálogos del inventario. Test nuevo: `test_coverage_environment_exception_validation_edge_cases` (cubre ambos entornos, entorno duplicado y tabla fantasma ausente en todos los catálogos).
- **Evidencia:** pendientes marcados con `[NO VERIFICADO]` y suite de 620 sin afirmar como verificada; `plan.md` aclara que el snippet JSON es un extracto parcial y recoge la restricción de `environment_exceptions`.

## No verificado / fuera de alcance

- `[NO VERIFICADO]` Contenido real de metadata (`catalog.json`, `bronze.json`, `silver.json`, `gold.json`, `ops.json`) y cobertura real de 31/497 (prod) y 28/458 (dev): lo redactan T-04/T-05; `cli.py validate` contra el directorio real devuelve rc 2 por ausencia de ficheros. El test de carga sí valida la forma y los totales del `inventory_reference.json` real.
- `[NO VERIFICADO]` Coste real 0 € como gasto externo: coherente con alcance local sin red, CLI de Databricks, SQL ni Spark, no medible como gasto; no se tocó el SQL warehouse, el bundle ni el job semanal.
- `[NO VERIFICADO]` Casos reales de `environment_exceptions` para los 3 objetos solo presentes en prod (`silver.linkedin_companies`, `gold.v_ai_review_sample`, `ops.ai_review`): se aplicarán al redactar T-04/T-05; el mecanismo queda implementado y probado con fixtures.
- `[NO VERIFICADO]` Precisión/exhaustividad de la detección de PII/secretos y de la comprobación heurística de inglés: son comprobaciones por patrones (pueden tener falsos negativos, p. ej. nombres propios, secretos de formato arbitrario o texto en español); la revisión de contenido de T-04/T-05 cubre la calidad lingüística.
- `[NO VERIFICADO]` La suite completa de los 620 tests existentes como ejecución concluyente: lanzada localmente sin fallos registrados en la caché, pero sin resumen `-q` conservado.
