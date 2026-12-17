# T-01 — Corpus reproducible

> Comando ejecutado el **2026-12-13** sobre los datos locales de los scrapers.
> No se usó red. Las cifras alimentan el contexto de la spec y la tabla de
> coste del plan. No se incluyen descripciones, empresas ni datos personales.

## Comando

Desde la raíz del repositorio:

```powershell
python specs/013-Governed-AI-Extraction/evidence/measure_corpus.py `
  --linkedin ../projects/linkedin_jobs_scraper/data/output/jobs.csv `
  --multisite ../projects/multi_site_job_scraper/data/merged/jobs_unified.csv
```

`../projects/` es la ruta hermana del worktree; los CSV son locales y no están
versionados. El script usa solo la biblioteca estándar y no escribe ficheros.

## Salida medida

### LinkedIn

- `rows=18081`, `with_description=17052`, `unique_descriptions=14228`, `empty=1029`.
- Caracteres: **media 4.496**, mediana 4.177, p90 7.375, p95 8.461, p99 11.018,
  máximo 21.597, total 76,7 M.
- Tokens estimados (`chars/4`): **media 1.124**, total 19,2 M.
- El muestreo del gold set sanea emails/URLs y colapsa espacios; por eso su
  población única es 14.202 y no 14.228 (26 descripciones colapsadas). No es una
  contradicción: el corpus sin sanear tiene 14.228. Los teléfonos no se redactan
  en la copia local para no corromper salarios.
- Cobertura de campos: `skills` 86,1 %, `requirements` 48,9 %,
  `responsibilities` 45,2 %, `benefits` 29,7 %, `role_summary` 87,2 %.
- Nuevas descripciones únicas por semana (últimas 12 semanas medidas):
  ~500–1.000; el detalle completo lo imprime el script.

### Multi-site

- `rows=1140`, `with_description=1140`, `unique_descriptions=503`.
- Fuentes locales: `devitjobs` 73, `irishjobs` 80, `jobs_ch` 890,
  `glassdoor` 94, `stepstone_nl` 3.
- La muestra del gold set toma 30 ofertas de esta fuente.

### Distribución de la muestra del gold set

- 150 ofertas: **120 LinkedIn + 30 Multi-site**.
- Split: **90 `dev` / 60 `test`**.
- Idioma: 111 EN / 39 ES.
- Longitud: 46 cortas / 73 medias / 31 largas.
- Señal de IA: 85 con señal / 65 sin señal.
- Manifiesto sin textos ni PII: `t02-goldset.jsonl` y `t02-goldset.md`.

## Limitaciones

- Indeed e InfoJobs no tienen datos locales comparables; se añadirán en T-08
  desde Delta o se documentará la limitación.
- La heurística ES/EN y la etiqueta de seniority de LinkedIn son ruidosas; se
  usan solo para estratificar, no como verdad.
- Las cifras de longitud son del texto local de los scrapers, no de Delta; T-08
  las contrasta con las tablas reales.
