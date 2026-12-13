# T-02 — Gold set (manifiesto)

> Muestra de 150 ofertas para el bake-off y la evaluación final. El manifiesto
> versionado (`t02-goldset.jsonl`) no contiene descripciones, títulos, empresas
> ni datos personales: solo identificadores, split, estrato y hash. La copia
> local con el texto vive fuera del repositorio y se usa para etiquetar y
> ejecutar el bake-off.
>
> Semilla: `20261213`. Población local: 14.198 descripciones únicas de LinkedIn
> y 503 de Multi-site (tras deduplicar por hash y fuente). La diferencia con las
> 14.228 del corpus sin sanear es el saneado de URLs/email/teléfono y el colapso
> de espacios (30 descripciones). La selección es estratificada por fuente,
> idioma, longitud y señal de IA; el split `test` no se usa para elegir prompt ni
> modelo.

## Distribución

### Split

| Valor | Ofertas | % |
|---|---:|---:|
| dev | 90 | 60.0 % |
| test | 60 | 40.0 % |

### Fuente

| Valor | Ofertas | % |
|---|---:|---:|
| LinkedIn | 120 | 80.0 % |
| Multi-site | 30 | 20.0 % |

### Idioma (heurística ES/EN)

| Valor | Ofertas | % |
|---|---:|---:|
| en | 107 | 71.3 % |
| es | 43 | 28.7 % |

### Longitud

| Valor | Ofertas | % |
|---|---:|---:|
| medium | 75 | 50.0 % |
| short | 45 | 30.0 % |
| long | 30 | 20.0 % |

### Señal de IA

| Valor | Ofertas | % |
|---|---:|---:|
| ai | 86 | 57.3 % |
| no_ai | 64 | 42.7 % |

### Seniority (pre-etiqueta existente)

| Valor | Ofertas | % |
|---|---:|---:|
| unknown | 80 | 53.3 % |
| mid | 36 | 24.0 % |
| senior | 28 | 18.7 % |
| junior | 6 | 4.0 % |

## Cobertura de pre-etiquetas

- Ofertas con skills de LinkedIn: 116 / 150
- Ofertas con benefits de LinkedIn: 44 / 150
- Ofertas con `experience_level`: 124 / 150

## Uso

1. Etiquetar `dev` con la guía `t02-labeling-guide.md` (el humano corrige las
   pre-etiquetas; no ve la salida del modelo).
2. Ejecutar el bake-off 2–3 prompts × 2–3 modelos sobre `dev`.
3. Congelar `prompt_v1`, `schema_v1` y `model_v1`; medir una sola vez en `test`.
4. Guardar métricas en `t02-metrics.json` y la decisión en `t02-bakeoff.md`.

## Limitaciones

- El gold set local cubre LinkedIn y Multi-site; Indeed e InfoJobs se añaden en
  T-08 desde Delta o se documenta la limitación.
- La etiqueta `seniority` de LinkedIn es ruidosa (`No corresponde`,
  `Intermedio`, etc.); se usa solo para estratificar, no como verdad.
