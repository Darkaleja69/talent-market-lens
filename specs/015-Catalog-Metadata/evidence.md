# Evidencia — spec 015 (catálogo de metadatos para Genie Code)

Registro de comprobaciones (fecha, tarea, comando o prueba, resultado,
identificador y coste), sin tokens, SAS, API keys, correos, IDs de cuenta ni
datos personales. Los ficheros saneados viven en `evidence/`.

| Fecha | Tarea | Comando o prueba | Resultado | Identificador | Coste |
|---|---|---|---|---|---|
| 2026-12-17 | T-01 | CLI solo lectura: `warehouses list` (antes/después), `catalogs get`, `schemas list`/`schemas get`, `tables list`/`tables get` de `job_offers` y `job_offers_dev`; `workspace get-status`/`workspace list`; inventario saneado y línea base en `evidence/` | Warehouse `STOPPED` antes y después. Prod: 31 tablas / 497 columnas; dev: 28 tablas / 458 columnas; 0 comentarios de tabla/columna y 0 tags en ambos. Pendientes de la persona y estado de instrucciones de workspace `[NO VERIFICADO]` | `evidence/t01-baseline.md`, `evidence/t01-inventory-prod.json`, `evidence/t01-inventory-dev.json`, `databricks_notebooks/catalog_metadata/metadata/inventory_reference.json` | 0 € |
