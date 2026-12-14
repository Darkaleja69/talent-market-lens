# T-02b — Estado del bake-off (smoke de 4 combinaciones)

> Smoke de autenticación, `response_format`, parseo y métricas. **No es el
> bake-off**: usa 1 oferta `dev` y 4 llamadas, no las 360. Sin descripciones,
> títulos, empresas ni PII; solo agregados e identificadores.

## Comando

```powershell
python specs/013-Governed-AI-Extraction/evidence/run_bakeoff.py `
  --labels C:\Users\aleja\Documents\talent-market-lens-013-local-data\t02-labels-dev.loaded-smoke.bak.jsonl `
  --limit 1 --prompt both --model both --concurrency 1 `
  --output-dir C:\Users\aleja\Documents\talent-market-lens-013-local-data\t02-bakeoff-smoke\runs `
  --report C:\Users\aleja\Documents\talent-market-lens-013-local-data\t02-bakeoff-smoke\report.md `
  --metrics C:\Users\aleja\Documents\talent-market-lens-013-local-data\t02-bakeoff-smoke\metrics.json
```

- Fecha del re-smoke final: **2026-12-13, 22:52:35–22:52:58 (Europe/Madrid)**;
  21,8 s de pared con concurrencia 1. Ejecutado con el código final del runner.
- Perfil: `vs_code`.
- Etiqueta usada: `linkedin-4488529527` (1 de las 3 del backup local del smoke;
  no se leyó el fichero que puede estar escribiéndose).
- Endpoints: `databricks-gpt-oss-20b` y
  `databricks-meta-llama-3-3-70b-instruct`.

## Resultado de las 4 llamadas

| Combinación | Estado | Latencia | Tokens entrada | Tokens salida | Coste estimado |
|---|---|---:|---:|---:|---:|
| `v1` / 20B | `ok` | 4.089 ms | 4.208 | 1.141 | 0,000590 € |
| `v1` / 70B | `ok` | 5.823 ms | 5.035 | 429 | 0,002927 € |
| `v4` / 20B | `ok` | 3.620 ms | 4.697 | 966 | 0,000573 € |
| `v4` / 70B | `ok` | 7.180 ms | 5.524 | 424 | 0,003146 € |

- **4/4 `ok`**, 0 errores, 0 fallbacks, `finish_reason=stop`.
- Validez de esquema 100 % en las 4 combinaciones.
- Evidencia: `v1/20B` 78,3 %, `v1/70B` 100 %, `v4/20B` 100 %, `v4/70B` 91,7 %
  (n=1; no concluyente; el modelo varía entre pasadas).
- Coste total del smoke: **0,007236 €** (≈0,0072 €).
- Latencia p50/p95 de cada combinación = su única llamada (n=1).

## 70B, `response_format` y `reasoning_effort`

- El 70B **aceptó `response_format` JSON Schema `strict:true`** en este smoke;
  no hizo falta el reintento sin él. El runner ya implementa el fallback por si
  un endpoint lo rechaza: reintenta sin `response_format`, valida con
  `validate.py` y deja constancia en la respuesta cruda (`fallback`).
- `reasoning_effort=low` se envía solo al 20B; el 70B no lo declara y no se le
  envía para evitar un 400 evitable.
- No se detectó truncamiento: los `finish_reason` fueron `stop`.

## Estado y qué falta para el bake-off completo

- **Etiquetas listas:** 150/150 (90 `dev` + 60 `test`) `ok` con
  `labeling.validate_expected`; el JSONL de `dev` está completo. El smoke usó
  el backup local, no el fichero activo.
- **Visor local** de 12 `dev` generado (`...-local-data\t02-spotcheck.html`,
  semilla 20261213). **Spot-check humano cerrado (2026-12-14):** 117/120 bloques
  OK, 3 `Revisar` (2,5 %) = 2 correcciones y 1 confirmación; ver
  `t02-spotcheck.md`.
- **Pendientes:** bake-off completo (360 llamadas), split `test` y congelación
  de `prompt_v1`/`schema_v1`/`model_v1` y `thresholds_v1.json`.

1. Ejecutar las **360 llamadas** (90 `dev` × 2 prompts × 2 modelos) sin `test`:

   ```powershell
   python specs/013-Governed-AI-Extraction/evidence/run_bakeoff.py `
     --prompt both --model both --concurrency 4 `
     --output-dir C:\Users\aleja\Documents\talent-market-lens-013-local-data\t02-bakeoff-full\runs `
     --report C:\Users\aleja\Documents\talent-market-lens-013-local-data\t02-bakeoff-full\report.md `
     --metrics C:\Users\aleja\Documents\talent-market-lens-013-local-data\t02-bakeoff-full\metrics.json
   ```

2. Revisar la tabla completa, los fallos de umbral y la recomendación; con 90
   muestras el runner ya recomienda la combinación viable de menor coste.
3. Decidir si se mantiene `prompt_v1`/`prompt_v4` y si el 70B entra como
   referencia o se descarta por coste; congelar `prompt_v1`, `schema_v1` y
   `model_v1` con `thresholds_v1.json`.
4. Evaluar el split `test` solo al final, sin usarlo para elegir prompt ni
   modelo.
5. Registrar el coste real en `docs/costs.md` (la factura de Databricks queda
   `[NO VERIFICADO]`; el runner solo estima con `usage` y precios de lista).

## Coste y límites

- El smoke cuesta céntimos: **0,007236 €**.
- Extrapolación con los tokens medidos: 20B ≈0,57–0,59 €/1.000 llamadas; 70B
  ≈2,93–3,15 €/1.000. Para 180 llamadas de cada modelo, el bake-off completo
  sería **≈0,65 €** con este smoke; se mantiene la estimación conservadora
  **≈0,68 €** en `docs/costs.md`, por encima de los ~0,4 € del plan pero dentro
  del techo de T-02 ampliado a **2,5 €** (aprobación explícita 2026-12-14):
  etiquetas ≈1,72 € + bake-off ≈0,68 € ≈ 2,40 €. Se revisa antes de lanzar las
  360.
- `databricks auth token --profile vs_code` devolvió rc=1 porque el perfil usa
  un PAT; el runner usa el token literal del `.databrickscfg` **sin imprimirlo**
  como fallback (las referencias `env:`/`profile:` no se resuelven) y obtiene el
  host de `auth describe`/`.databrickscfg`.
- El runner reintenta **429/5xx** con backoff acotado (1 s, 2 s) y aplica el
  fallback de capacidad por **código HTTP** (70B sin `response_format` ante
  400/404/422), sin mirar el texto libre del error. El smoke no ejercitó esos
  caminos; los tests cubren los helpers.
- Los errores y mensajes se sanean (tokens, `access_token`/`authorization`/
  `password`, emails y teléfonos) antes de escribir informe o métricas; las
  respuestas crudas se quedan en local. Al guardar las crudas se redactan **solo
  secretos** (PAT `dapi…`, `Bearer`, `Authorization`, `api-key`/`X-Api-Key`,
  tokens conocidos), **no** emails/teléfonos ni el contenido de la descripción,
  porque las crudas se usan para puntuar y validar. Las crudas locales pueden
  contener descripciones/PII de reclutadores, viven fuera del repo y no se
  incluyen en el informe ni en `metrics.json`.
- n=1: las métricas por campo no son concluyentes; `passed=False` en las 4
  combinaciones por los umbrales de exactitud con una sola muestra.
- Los artefactos crudos, el informe y las métricas viven en
  `...-local-data\t02-bakeoff-smoke\` y no se versionan.

## Bake-off completo (2026-12-14)

> Estado posterior al smoke. Sustituye a la lista de «Pendientes» de arriba en
> lo relativo al bake-off; el historial del smoke se conserva. Detalle completo
> en `t02-bakeoff.md`; métricas agregadas en `t02-metrics.json`.

- **Ejecución:** 90 `dev` × `prompt_v1`/`prompt_v4` ×
  `databricks-gpt-oss-20b`/`databricks-meta-llama-3-3-70b-instruct` = **360
  llamadas**, concurrencia 4, perfil `vs_code`, modo real, sin `test`; fecha
  2026-12-14.
- **Resultado:** **343/360 `ok` y 17 errores** (15 HTTP 429 de tokens de
  salida/minuto en GPT-OSS-20B: 5 en `v1/20b` y 10 en `v4/20b`; 2
  `TimeoutError` en `v1/70b`), **0 fallbacks**; `v4/70b` sin errores.

| Combinación | `ok`/90 | schema | evidencia | alucinación | skills F1 | must F1 | cobertura | €/1.000 | coste medido € | umbrales |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| `v1/20b` | 85 | 75.6 % | 91.2 % | 8.8 % | 23.9 % | 20.3 % | 75.6 % | 0.4893 | 0.041587 | No |
| `v1/70b` | 88 | 95.6 % | 93.6 % | 6.4 % | 31.9 % | 27.8 % | 95.6 % | 2.7741 | 0.244121 | No |
| `v4/20b` | 80 | 60.0 % | 94.7 % | 5.3 % | 20.5 % | 16.8 % | 60.0 % | 0.5086 | 0.040691 | No |
| `v4/70b` | 90 | 97.8 % | 92.8 % | 7.2 % | 28.0 % | 26.6 % | 97.8 % | 2.9615 | 0.266534 | No |

- **Decisión:** ninguna combinación cumple los umbrales provisionales (schema
  ≥ 99 %, evidencia ≥ 98 % y resto); sin ganador, `test` no ejecutado, no se
  congela `prompt_v1`/`schema_v1`/`model_v1` y `thresholds_v1.json` no cambia.
  **Pendiente de decisión humana** (reducir alcance/volumen, revisar
  prompt/esquema y reintentar, o evaluar OpenCode Go; todo con aprobación).
- **Coste:** **0.592934 €** medidos como suma de `usage` de las 343 llamadas
  `ok` (factura real `[NO VERIFICADO]`); en ese momento T-02 acumulaba
  **≈2.31 €** de los **2.5 €** aprobados entonces (remanente ≈0.19 €; ver la
  pasada `v5/70b` abajo para el estado actual, techo 3,0 € y acumulado
  ≈2.61 €). Los 17 errores no se reintentaron (coste estimado de reintento
  ~0.015 €, pendiente de decisión).

## Pasada nueva `v5/70b` (2026-12-14)

> Estado posterior al bake-off 2×2. Detalle completo en `t02-bakeoff-v5.md`;
> métricas agregadas en `t02-bakeoff-v5-70b-metrics.json`.

- **Ejecución:** `prompt_v5` × `llama-3.3-70b` sobre **90 `dev`**,
  `max_tokens=2400`, aprobación explícita de la persona (2026-12-14): primera
  tanda con concurrencia 4 → 72 `ok` + 18 HTTP 429 (10 QPS + 8 tokens de
  salida/minuto); reintento de los 18 con concurrencia 1 → 18/18 `ok`;
  **90/90 `ok`, 0 errores, 0 fallbacks**. Sin `test`.
- **Re-puntuación offline (90/90 emparejadas, 0 ausentes):** schema 94.44 %
  (85/90; 4 filas por evidencia >120 en `benefits`/`languages` y 1 JSON
  truncado por `finish_reason=length`), evidencia 98.06 %, alucinación 1.94 %,
  skills F1 47.96 %, must F1 42.84 %, seniority 63.33 %, years 84.78 %,
  education 82.22 %, contract 47.78 %, ai_usage 80.00 %, salary 88.89 %,
  languages F1 44.44 %, benefits F1 60.64 %, cobertura 94.44 %, abstención
  0.00 %, latencia p50/p95 10015/16474 ms, 3.2929 €/1.000; `passed=false` con
  **9 fallos** (pasan evidencia, alucinación, years y cobertura).
- **Decisión:** sin ganador congelado; `test` no ejecutado;
  `thresholds_v1.json` sin cambios; T-02 pendiente de decisión humana
  (recalibración de umbrales/fusión, con aprobación).
- **Coste:** **0.296362 €** medidos en `usage` (72 primeras `ok` 0.234493 € +
  18 reintentos 0.061869 €; factura real `[NO VERIFICADO]`). T-02 acumula
  **≈2.61 €** de los **3,0 €** aprobados (remanente ≈0.39 €); sumando smokes
  históricos ronda ≈2.64 €; el techo global de 5 € no se supera.
