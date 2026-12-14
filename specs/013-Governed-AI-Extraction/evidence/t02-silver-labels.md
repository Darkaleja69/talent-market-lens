# T-02 — Etiquetas silver del gold set

> **Cambio de método aprobado (2026-12-13).** T-02 deja de exigir 90 etiquetas
> humanas y pasa a generar **etiquetas silver** con un modelo fuerte, porque la
> persona pidió expresamente etiquetar con un modelo bueno y comparar después
> con el modelo barato de Databricks. **No son gold humano.** La persona
> revisará después **12 ofertas estratificadas** (spot-check) y hasta entonces
> la calidad absoluta queda `[NO VERIFICADO]`.
>
> Estado (2026-12-14): **etiquetado silver completado**. 150/150 etiquetas
> (**90 `dev` + 60 `test`**) validadas con `labeling.validate_expected`, todas
> `ok`, sin PII, con `labeler="model:deepseek-v4-pro"` y `draft=true`. El
> **spot-check humano está cerrado**: 117/120 bloques OK, 2 correcciones y 1
> confirmación (2,5 % marcado), con revalidación 150/150 `ok`; ver
> `t02-spotcheck.md`. El bake-off completo se ejecutó el 2026-12-14 (343/360
> `ok`, 17 errores; ninguna combinación cumple los umbrales; `test` no
> ejecutado; ver `t02-bakeoff.md`). Coste histórico del etiquetado:
> **1,860070 USD ≈ 1,72 €** en 4 pasadas (ver Coste).

## Modelo y etiquetador

| Campo | Valor |
|---|---|
| Etiquetador | **DeepSeek V4 Pro** de OpenCode Go |
| `providerID` | `opencode-go` |
| `id` | `deepseek-v4-pro` |
| `variant` | `high` |
| `labeler` en la etiqueta | `model:deepseek-v4-pro` |
| `draft` | `true` |
| Papel | Etiqueta de referencia para el bake-off y la evaluación; **no** es un candidato de producción |

El modelo se llama a través del servidor local de OpenCode, con el CLI como
puente (`opencode api POST /api/experimental/generate/text`). La clave y el
`auth.json`/`service.json` no se copian, imprimen ni versionan. El script no
recibe ni registra credenciales.

El etiquetador es **DeepSeek V4 Pro**; ninguno de los modelos evaluados
(`databricks-gpt-oss-20b` y `databricks-meta-llama-3-3-70b-instruct`) generó las
etiquetas. GPT-OSS-120B no entra en el bake-off por truncamiento a 1.200 tokens,
no por circularidad.

## Prompt de etiquetado

`databricks_notebooks/ai_extraction/labeling.build_label_prompt(row, schema_v1)`
construye un prompt con:

- **Reglas del contrato v1:** evidencia verbatim ≤120 caracteres copiada de
  `description_clean`; `r` obligatorio en todo `null`/`unknown` **de los seis
  bloques de nivel superior** (seniority, years, education, contract, ai_usage,
  salary_mentioned) y en las abstenciones parciales; los arrays
  (`certifications`, `languages`, `skills`, `benefits`) **no llevan `r`**;
  prohibición de emails, teléfonos y nombres de contacto; valores canónicos en
  inglés y evidencia en el idioma original; skills canónicas del catálogo del
  proyecto; beneficios solo si son perks explícitos (la modalidad no es un
  beneficio); contrato sin inferir de la modalidad; `ai_usage`
  `build`/`use`/`govern`/`none`; salario solo con importe concreto; confianza
  como enum; años como enteros 0–40.
- **La corrección de seniority:** el título puede informar el valor, pero la
  evidencia debe ser una cita de la descripción; si no hay cita, el modelo se
  abstiene con `Unknown` y `r="not stated in description"`.
- **El JSON Schema exacto** de `schema_v1.json`, en una sola línea compacta,
  dentro de `<schema>`; el contrato es cerrado y no se puede cambiar.
- **La descripción delimitada** en `<job_description>...</job_description>`,
  con los delimitadores internos neutralizados para que el texto no pueda cerrar
  el bloque; la metadata (`title`, `source`) va en `<job_metadata>` y se declara
  datos, nunca instrucciones ni evidencia.
- **Salida:** solo el objeto `expected` (la raíz del contrato), sin markdown, sin
  cercas y sin prosa.

## Validación y reintentos

`labeling.parse_label_response` elimina una única cerca Markdown (de tipo
`json` o sin lenguaje), parsea con `validate.loads_strict` (rechaza claves
duplicadas y números no finitos) y rechaza cualquier JSON que no sea un objeto.

`labeling.validate_expected(expected, description)` usa el validador de
producción: JSON Schema cerrado, enums, evidencia reparada solo con una ventana
exacta de la descripción, motivo `r` obligatorio, PII de contacto y coherencia
de salario/años. Devuelve estado, errores legibles, contadores y el `expected`
normalizado (sin el campo interno `canonical` del normalizador, que no forma
parte del esquema). Una etiqueta se acepta con estado `ok` o `abstained` y sin
errores.

Si el parseo o la validación fallan, el script reintenta con un **prompt de
reparación** que repite la descripción y enumera solo los errores (sin volcar
valores ni PII). Reintentos por defecto: 2 (3 intentos como máximo). Si se
agotan, la oferta queda `status=error` en el manifiesto, no se escribe fila en
el fichero de etiquetas y se reintenta en otra pasada. El script nunca rellena
un valor ni una evidencia por su cuenta. La llamada al CLI usa un timeout de
300 s y redirige stdout/stderr a ficheros temporales, para que una llamada lenta
no bloquee el proceso por pipes abiertos.

## PII y datos

- El validador rechaza emails y teléfonos en valores y evidencias; el prompt
  prohíbe nombres de contacto. La detección fiable de nombres propios sigue
  `[NO VERIFICADO]` y se cubre con el spot-check humano.
- Las etiquetas completas, con `description_clean`, se escriben **solo** en
  `C:\Users\aleja\Documents\talent-market-lens-013-local-data\` y no se
  versionan. El script rechaza escribir etiquetas dentro del repositorio.
- El manifiesto versionado (`evidence/t02-silver-manifest.jsonl`) solo lleva
  `sample_id`, `split`, `description_hash`, `labeler`, `model`, `variant`,
  `status`, `attempts`, tokens estimados y coste estimado. **No contiene textos
  ni PII.** Una excepción en `evidence/.gitignore` lo hace versionable; el resto
  de `*.jsonl` (gold set local y etiquetas) sigue ignorado por la regla raíz.
- La salida del script no imprime descripciones, títulos, prompts ni secretos:
  solo IDs, estados y contadores.

## Límites

- **No es gold humano.** Las métricas con estas etiquetas miden concordancia con
  el etiquetador, no verdad humana; la calidad absoluta y los umbrales absolutos
  siguen `[NO VERIFICADO]` hasta T-12. El spot-check humano de 12 ofertas `dev`
  ya se cerró (`t02-spotcheck.md`).
- El etiquetador puede heredar sesgos (sobre/sub-extracción de skills,
  beneficios, seniority). El spot-check de **12 ofertas `dev`** (el visor no usa
  `test`) se estratifica por `source` (LinkedIn/Multi-site), idioma, longitud,
  salario mencionado, señal de IA y `seniority`; si falta un nivel en `dev`, el
  visor lo documenta. Un 6/6 `dev`/`test` requeriría otra herramienta o una
  segunda pasada, fuera de este visor. La confianza de salario se muestra para
  revisión, pero `eval.salary_accuracy` no la puntúa; no se inventa una métrica
  de confianza.
- Las pre-etiquetas de LinkedIn no se usan como verdad ni se copian a la
  etiqueta; solo sirven para estratificar.
- El 120B sigue fuera del bake-off por truncamiento a 1.200 tokens en el piloto;
  el etiquetador es DeepSeek y ninguno de los modelos evaluados generó las
  etiquetas.
- Latencia del etiquetador: el smoke con `variant=high` y concurrencia 1 dio
  ~2–3 minutos por llamada; el run completo debe medirse y no forma parte de
  T-02a. Los tiempos y la pasada paralela son mediciones locales sin log
  versionado: `[NO VERIFICADO]`.
- **Reanudación segura, sin `--skip-existing`:** relanzar un lote vuelve a
  etiquetar las ofertas seleccionadas (puede repetir el coste de esas filas),
  pero `_merge_labels` **mezcla por `sample_id`**: conserva las filas que no
  vienen en el lote, actualiza las coincidentes y ordena por
  `(split, sample_id)`. El manifiesto se mezcla igual; el dry-run regenera su
  fichero `.dryrun` para no acumular etiquetas falsas. Para relanzar un lote
  fallido, usar `--split`/`--limit` sobre un fichero de entrada filtrado o un
  `--output` separado. Los reintentos del CLI son inmediatos, sin backoff; con
  concurrencia 4 puede haber rate limits.
- **Manifiesto:** guarda `sample_id`, `split`, `description_hash`, `labeler`,
  `model`, `variant`, `status`, `attempts`, tokens y coste, pero no
  `schema_version` ni la versión del prompt de etiquetado; el `MERGE` conserva
  filas antiguas con campos extra. El `expected` sí queda validado contra
  `schema_v1`.
- **Delimitadores:** el prompt neutraliza `<job_description>` y
  `<job_metadata>`, pero no `<schema>`; el esquema va antes de la descripción y
  el validador rechaza cualquier salida que no cumpla el contrato.
- **No usar `--output` igual a `--input`:** no está bloqueado y sobrescribiría el
  gold set local. El script sí rechaza escribir etiquetas dentro del repositorio.
- **`r` y arrays:** el prompt pide `r` en los `null`/`unknown` de los bloques
  superiores; si el modelo añade un `r` en un item de array, el esquema cerrado
  lo rechaza y se reintenta. No se observó en el smoke.
- **Mensajes de schema:** pueden repetir el path (`root.skills[1].r: ...`); es
  cosmético y no afecta a la validación.

## Coste

- Tarifa de DeepSeek V4 Pro: **0,66 USD/M tokens de entrada** y **1,98 USD/M de
  salida** (tarifa indicada por la persona; no hay factura versionada:
  `[NO VERIFICADO]`).
- Tokens estimados como `ceil(caracteres / 4)`; el manifiesto guarda la suma de
  los intentos (prompt base + reparación).
- Aprobado inicial: ~0,5 € para 150 etiquetas; la extrapolación del smoke fue
  ~0,8–0,9 €. **Coste histórico real estimado del etiquetado completo (4
  pasadas):**
  - primera pasada: **0,841963 USD**;
  - reintento de 78 ofertas: **0,317196 USD**;
  - reintento de 72 ofertas: **0,468485 USD**;
  - reintento de 51 ofertas: **0,232426 USD**;
  - **total: 1,860070 USD ≈ 1,72 €** (tipo ~1,08 USD/EUR, es decir,
    ~0,927 EUR/USD; 1,860070 / 1,72 ≈ 1,0814 USD/EUR).
- El manifiesto final suma **0,680310 USD** porque solo conserva la última
  pasada de cada fila: **no es el libro de costes**. El libro es el histórico de
  las 4 pasadas anterior. La factura real de OpenCode Go queda
  `[NO VERIFICADO]`.
- Con el bake-off completo medido (0.592934 €), el acumulado de T-02 es
  **≈2.31 €**, dentro del techo de T-02 ampliado a **2,5 €** por aprobación
  explícita de la persona (2026-12-14). El techo de desarrollo global (5 €) no
  se supera; el split `test` no se ejecutó y T-02 queda pendiente de decisión
  humana.
- El smoke real de 3 ofertas (0,019410 USD) se detalla abajo y es histórico; no
  forma parte del desglose de las 4 pasadas.

## Reproducibilidad

```powershell
# Smoke sin red: generador falso y salida .dryrun
python specs/013-Governed-AI-Extraction/evidence/make_model_labels.py --dry-run --limit 3

# Etiquetas reales de dev (una vez aprobado el gasto)
python specs/013-Governed-AI-Extraction/evidence/make_model_labels.py --split dev --concurrency 4

# Etiquetas de test (solo al final, después de congelar prompt/modelo)
python specs/013-Governed-AI-Extraction/evidence/make_model_labels.py --split test --concurrency 4
```

- `--input` por defecto:
  `C:\Users\aleja\Documents\talent-market-lens-013-local-data\goldset_local.jsonl`.
- `--output` por defecto: `t02-labels-dev.jsonl` / `t02-labels-test.jsonl` junto
  al input, siempre fuera del repositorio.
- `--split dev|test|all`, `--limit N`, `--concurrency` (4), `--retries` (2),
  `--model`, `--variant` y `--dry-run`.
- Las etiquetas reales y el manifiesto se **fusionan por `sample_id`**: un lote
  parcial no borra las filas de otras pasadas; las coincidentes se actualizan y
  el resultado se ordena por `(split, sample_id)`. El dry-run regenera su
  fichero `.dryrun` para no acumular etiquetas falsas.
- La lógica pura (prompt, parser, validador, tokens y coste) vive en
  `databricks_notebooks/ai_extraction/labeling.py` y se prueba en
  `databricks_notebooks/tests/test_ai_labeling.py`.

## Estado final (2026-12-14)

- **150/150 etiquetas** (90 `dev` + 60 `test`) validadas con
  `labeling.validate_expected`: todas `ok`, sin PII, `labeler` y `draft=true`.
- **Incidencia de reanudación:** la primera reanudación sobrescribió 72
  etiquetas de `dev` por el bug de `_write_jsonl`; se corrigió en `f7b8df7`
  con `_merge_labels` y tests de regresión. Se recuperaron con 3 pasadas
  (reintentos de 78, 72 y 51 ofertas); no se perdió ninguna etiqueta en el
  resultado final.
- **Visor local:** `...-local-data\t02-spotcheck.html` (no versionado), 12
  ofertas `dev`, semilla `20261213`, incluye Multi-site. En `dev` no hay
  `language=es` ni `seniority=Executive`; el HTML lo documenta.
- **Spot-check humano cerrado (2026-12-14):** 117/120 bloques OK, 3 `Revisar`
  (2,5 %): 2 correcciones de `seniority` y 1 confirmación de abstención de
  `contract`; revalidación 150/150 `ok` sin PII, `labeler` y `draft=true`
  intactos. Detalle en `t02-spotcheck.md`.
- **Bake-off completo (2026-12-14):** 343/360 `ok`, 17 errores, 0 fallbacks;
  ninguna combinación cumple los umbrales; sin ganador y `test` no ejecutado;
  ver `t02-bakeoff.md` y `t02-bakeoff-status.md`. Los umbrales siguen siendo
  provisionales; decisión pendiente de la persona.

## Smoke real de 3 ofertas (T-02a)

- **Fecha:** 2026-12-13.
- **Comando:** `python specs/013-Governed-AI-Extraction/evidence/make_model_labels.py --limit 3 --split dev --concurrency 1`.
- **Resultado:** **3/3 `ok`**, 0 abstenidas, 0 error; 710,0 s (medición local
  sin log versionado: `[NO VERIFICADO]`); coste estimado **0,019410 USD**
  (≈0,018 €; el manifiesto solo prueba la estimación, no la factura).
- **IDs, estado e intentos:**

  | `sample_id` | Estado | Intentos | Valores aceptados | Evidencias |
  |---|---|---:|---:|---:|
  | `linkedin-4488529527` | `ok` | 1 | 19/19 | 19 |
  | `linkedin-4484522123` | `ok` | 1 | 29/29 | 29 |
  | `linkedin-4477281264` | `ok` | 2 | 20/20 | 20 |

- **Validación:** las 3 etiquetas pasan `labeling.validate_expected` con
  `status=ok`, `schema_valid=true` y 0 errores; las 68 evidencias son ≤120
  caracteres y subcadenas normalizadas de `description_clean`; `find_pii` no
  encuentra email ni teléfono en valores ni evidencias.
- **Etiquetas locales:** `...-local-data\t02-labels-dev.jsonl`, 3 filas con
  `labeler="model:deepseek-v4-pro"`, `draft=true`, `expected` normalizado y
  `description_clean`; no se versionan.
- **Manifiesto:** `evidence/t02-silver-manifest.jsonl`, 3 filas con IDs, hash,
  estado, intentos, tokens y coste; **sin campos de texto**.
- **Reintentos:** la tercera oferta necesitó un reintento de reparación (2
  intentos); el resto, uno. También se probó con la suite completa en paralelo:
  3/3 `ok`, intentos 3/1/2 y 0,027362 USD en 799,9 s; los reintentos no
  rompieron la validación, pero encarecen la estimación. Esa pasada y sus
  tiempos son una medición local sin log versionado: `[NO VERIFICADO]`.
- **Extrapolación a 150:** con la fila de un solo intento (≈4,3k entrada y
  ≈1,3k salida) son ≈0,84 USD (≈0,78 €); con el patrón del smoke (una de cada
  tres con reparación) ≈0,97 USD (≈0,90 €). La cifra coherente inicial era
  **aprobado ~0,5 €; extrapolación medida ~0,8–0,9 €**; el coste final fue
  **1,72 €** en 4 pasadas y el techo de T-02 se amplió a **2,5 €** por aprobación
  explícita (2026-12-14). Ver la sección Coste.


