# T-02 — Gold set (manifiesto)

> Muestra de 150 ofertas para el bake-off y la evaluación final. El manifiesto
> versionado (`t02-goldset.jsonl`) no contiene descripciones, títulos, empresas
> ni datos personales: solo identificadores, split, estrato y hash. La copia
> local con el texto vive fuera del repositorio y se usa para etiquetar y
> ejecutar el bake-off. La copia local redacta emails/URLs pero conserva
> teléfonos para no corromper salarios; no se versiona.
>
> Semilla: `20261213`. Población local: **14.202** descripciones únicas de
> LinkedIn y **503** de Multi-site (tras deduplicar por hash y fuente). El
> corpus sin sanear tiene 14.228; la diferencia de 26 es el saneado de
> emails/URLs y el colapso de espacios. La selección es estratificada por
> fuente, idioma, longitud y señal de IA; el split `test` no se usa para elegir
> prompt ni modelo. Multi-site puede incluir roles no data (seguridad, mecánica);
> el extractor es domain-agnostic y el gold set mide extracción, no el filtro de
> rol. Los 120 LinkedIn son roles data.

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
| en | 111 | 74.0 % |
| es | 39 | 26.0 % |

### Longitud

| Valor | Ofertas | % |
|---|---:|---:|
| medium | 73 | 48.7 % |
| short | 46 | 30.7 % |
| long | 31 | 20.7 % |

### Señal de IA

| Valor | Ofertas | % |
|---|---:|---:|
| ai | 85 | 56.7 % |
| no_ai | 65 | 43.3 % |

### Seniority (pre-etiqueta existente)

| Valor | Ofertas | % |
|---|---:|---:|
| unknown | 85 | 56.7 % |
| mid | 37 | 24.7 % |
| senior | 23 | 15.3 % |
| junior | 5 | 3.3 % |

## Cobertura de pre-etiquetas

- Ofertas con skills de LinkedIn: 130 / 150
- Ofertas con benefits de LinkedIn: 48 / 150
- Ofertas con `experience_level`: 122 / 150

## Uso

1. Etiquetar `dev` con la guía `t02-labeling-guide.md` y el generador silver
   `make_model_labels.py` (DeepSeek V4 Pro vía OpenCode Go, `draft=true`); la
   persona hace después un spot-check de 12 ofertas. Las pre-etiquetas de
   LinkedIn no son verdad ni se copian a la etiqueta.
2. Ejecutar el bake-off 2 prompts × 2 modelos sobre `dev` (T-03 aporta
   `cli.py eval`; T-02 congela el prompt/modelo).
3. Congelar `prompt_v1`, `schema_v1` y `model_v1`; medir una sola vez en `test`.
4. Guardar métricas en `t02-metrics.json` y la decisión en `t02-bakeoff.md`.

## Limitaciones

- El gold set local cubre LinkedIn y Multi-site; Indeed e InfoJobs se añaden en
  T-08 desde Delta o se documenta la limitación.
- La etiqueta `seniority` de LinkedIn es ruidosa (`No corresponde`,
  `Intermedio`, etc.); se usa solo para estratificar, no como verdad.
- Multi-site incluye roles no data; el extractor es domain-agnostic.
