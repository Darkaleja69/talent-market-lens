# T-01 — Factibilidad, precios y línea base (2026-12-13)

> Reconocimiento sin modificar el pipeline. Perfil CLI `vs_code`, workspace
> `adb-7405619889654446.6.azuredatabricks.net`, runtime del job 17.3.
> Coste de las pruebas: céntimos (unas pocas llamadas de humo). No se incluye
> ningún token, PAT, SAS ni dato personal.

## 1. Endpoints disponibles

`databricks serving-endpoints list --profile vs_code` devuelve, entre otros,
todos en `READY`:

| Endpoint | Tarea | Modelo servido |
|---|---|---|
| `databricks-gpt-oss-20b` | `llm/v1/chat` | `system.ai.gpt-oss-20b` |
| `databricks-gpt-oss-120b` | `llm/v1/chat` | `system.ai.gpt-oss-120b` |
| `databricks-meta-llama-3-1-8b-instruct` | `llm/v1/chat` | `system.ai.meta_llama_v3_1_8b_instruct` |
| `databricks-meta-llama-3-3-70b-instruct` | `llm/v1/chat` | `system.ai.llama_v3_3_70b_instruct` |
| `databricks-qwen35-122b-a10b` | `llm/v1/chat` | `system.ai.databricks-qwen35-122b-a10b` |
| `databricks-gemma-3-12b` | `llm/v1/chat` | `system.ai.gemma-3-12b-it` |
| `databricks-llama-4-maverick` | `llm/v1/chat` | `system.ai.llama-4-maverick` |
| `databricks-claude-haiku-5-5` / `sonnet-5` / `opus-5` | `llm/v1/chat` | Claude |
| `databricks-gte-large-en`, `databricks-qwen3-embedding-0-6b` | `llm/v1/embeddings` | embeddings |

**No hay DeepSeek V4.1 Flash** en este workspace. La vía barata es GPT-OSS-20B;
el modelo medio de referencia es GPT-OSS-120B o Llama 3.3 70B.

## 2. Pruebas de humo (descripción sintética, sin PII)

| Modelo | Configuración | Prompt tok | Completion tok | Latencia | Resultado |
|---|---|---:|---:|---:|---|
| GPT-OSS-20B | por defecto, sin schema | 733 | 1.372 | 5,17 s | JSON válido, pero `must` todo `true` y `ai_usage.type=use` incorrecto |
| GPT-OSS-20B | `reasoning_effort=low`, sin schema | 346 | 510 | n/d | JSON con claves inventadas: **no usable** |
| GPT-OSS-20B | `reasoning_effort=low` + JSON Schema estricto | 1.707 | 688 | n/d | JSON válido, `years.max=null`, must/nice casi correcto, `ai_usage.type` aún erróneo |
| GPT-OSS-120B | `max_tokens=1200` | 733 | 1.200 | 5,61 s | **Truncado** en el primer campo; necesita más de 1.200 |
| Llama 3.3 70B | sin schema, `max_tokens=900` | 678 | 467 | 5,90 s | JSON válido y buena calidad; `must=false` en prompt engineering |
| Llama 3.1 8B | sin schema, `max_tokens=900` | 658 | 578 | 2,93 s | **Claves duplicadas** (`skills`, `benefits`): JSON inválido para parser estricto |

Lectura: el modelo barato **necesita structured outputs**; sin schema, o con
`reasoning_effort=low` sin schema, inventa claves. Con JSON Schema estricto
cumple el contrato y reduce completion a ~688 tokens. GPT-OSS-120B necesita
más presupuesto de salida y no es competitivo en coste. Llama 3.1 8B no es
fiable para JSON; Llama 3.3 70B sí, pero es ~6× más caro.

## 3. Coste medido y cobertura del techo

Supuesto medido: GPT-OSS-20B structured + `reasoning_effort=low`.
Para una descripción media real (4.496 caracteres ≈ 1.124 tokens), estimación
de **~2.300 tokens de entrada** (descripción + schema/reglas) y **~700 de
salida** por oferta. Precios de lista **por token**: $0,07/M entrada y $0,30/M
salida. La tarifa DBU real de la región queda `[NO VERIFICADO]`; T-01 no la
confirma.

| Nuevas/semana | Coste/mes sin caching | Coste/mes con caching del schema |
|---:|---:|---:|
| 500 | ~0,74 € | ~0,60 € |
| 800 | ~1,18 € | ~0,96 € |
| 1.000 | ~1,48 € | ~1,20 € |
| 1.500 | ~2,22 € | ~1,80 € |

**Conclusión:** el techo de 1 €/mes cubre **~700–850 descripciones nuevas por
semana** con el contrato completo; un schema más lean y el caching pueden
acercarlo a ~1.000. Si el volumen real es 1.000–1.500/semana, el hard stop
dejará cola visible. Para cobertura completa habría que subir el techo a
~1,5–2 €/mes; se propone mantener 1 €/mes (decisión del usuario) y medir el
schema lean en T-02. No se cambia el techo sin aprobación.

Comparativa a 1.000/semana con 2.300 in + 700 out: Llama 3.3 70B ~8,82 €/mes;
Llama 3.1 8B ~2,65 €/mes pero JSON no fiable. GPT-OSS-20B (~1,48 €/mes) es la
mejor relación coste/calidad.

## 4. `ai_query` y structured outputs

La documentación de Databricks confirma:

- `ai_query` requiere DBR 15.4+ (el job usa 17.3) y no está disponible en SQL
  Classic; el job usa clúster clásico, no SQL warehouse.
- `responseFormat` acepta `json_schema` con `strict: true`; `ai_query` puede
  devolver el JSON parseado.
- `failOnError => false` permite aislar errores por fila en lugar de tumbar la
  consulta.
- `modelParameters => named_struct('max_tokens', ..., 'temperature', ...)`.
- `reasoning_effort` funciona en la API REST (probado); el CLI v1.21 lo rechaza
  como campo desconocido. En `ai_query` se probará dentro de `modelParameters`
  en T-04; si no se admite, se usará el valor por defecto o el runner REST.
- `ai_query` no está disponible en SQL Classic; el job usa un clúster clásico,
  así que no hay bloqueo.

## 5. Volumen y corpus

- LinkedIn: 17.052 descripciones con texto, 14.228 únicas; media 4.496
  caracteres, mediana 4.177, p90 7.375, p99 11.018, máximo 21.597.
- Nuevas únicas/semana en LinkedIn: ~500–1.000 (medido sobre `scraped_at`).
- Multi-site local: 1.140 filas en `data/merged/jobs_unified.csv` (devitjobs,
  irishjobs, jobs_ch, glassdoor, stepstone_nl).
- Estimación 4 fuentes: 1.000–1.500 nuevas/semana; confirmar en T-04/T-08 con
  los conteos reales de bronce/silver.
- Cobertura de campos en LinkedIn: `skills` 86 %, `requirements` 49 %,
  `responsibilities` 45 %, `benefits` 30 %, `role_summary` 87 %.

## 6. Decisiones de T-01

1. **Modelo primario:** `databricks-gpt-oss-20b` con JSON Schema estricto y
   `reasoning_effort=low` si `ai_query` lo admite; si no, valor por defecto.
2. **Fallback:** `databricks-meta-llama-3-3-70b-instruct` para el bake-off y
   para filas de baja confianza si el presupuesto lo permite; no para el
   volumen completo.
3. **Descartados para producción:** GPT-OSS-120B (truncado/caro), Llama 3.1 8B
   (JSON inválido), DeepSeek (no disponible).
4. **Structured outputs obligatorios** en producción; sin schema, el modelo
   inventa claves.
5. **Techo:** se mantiene 1 €/mes; el cupo semanal se fija en T-02 con el
   schema lean. Si no cabe el volumen, se deja cola visible y se propone subir
   a ~2 €/mes al volver la persona.
6. **Clave de OpenCode Go:** no necesaria; solo fallback si T-02 demuestra que
   GPT-OSS-20B no alcanza los umbrales y se aprueba.

## 7. Pendiente / `[NO VERIFICADO]`

- Soporte exacto de `reasoning_effort` en `ai_query` (T-04).
- Volumen real de las 4 fuentes y su solapamiento (T-04/T-08).
- Tiempo de la tarea de IA con 100–1.000 filas y concurrencia 8 (T-04/T-08).
- Aceptación de columnas nuevas por Power BI sin rediseñar visuals (T-07).
- Precio real por DBU en la región Azure y descuentos (Account Console).

## 8. Nota de seguridad

Durante el reconocimiento, `databricks auth env` imprimió el PAT en la salida
de la sesión. **No se ha copiado a ningún fichero, evidencia o commit.** Al
volver la persona, conviene **rotar el PAT** del perfil `vs_code` y volver a
autenticar el CLI. Las pruebas de API usaron variables de entorno del proceso,
nunca un fichero.
