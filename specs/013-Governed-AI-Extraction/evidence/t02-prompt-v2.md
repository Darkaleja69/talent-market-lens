# T-02 — Prompt candidato v2 y corrección del eval

> **Fecha:** 2026-12-13. Rama `spec/013-governed-ai-extraction`.
> **Estado:** candidato, **no activo**. `PROMPT_VERSION`, `MODEL` y
> `PROMPT_PATH` siguen apuntando a v1. El re-piloto en vivo lo ejecutará el
> orquestador.
> **Coste:** 0 €. Sin llamadas reales al modelo, sin red, sin Spark y sin SQL.

## Contexto: qué falló en el piloto v1

El piloto de 3 ofertas (`t02-pilot.md`) dejó siete hallazgos. Los que esta
tarea ataca directamente:

1. El modelo devolvía `r=null` en bloques abstenidos; el validador invalidaba
   todas las filas.
2. Una evidencia de seniority citaba el título, no la descripción.
3. Beneficios inferidos de “work-life balance” y “competitive daily rate”.
4. Contrato inferido de “hybrid working”.
5. `ai_usage` ambiguo (`uses=null`, `type=none`/`unknown`).
6. Educación “bachelor's or master's” resuelta como `unknown`.
7. `eval` demasiado estricto: `coverage` y `evidence_valid_rate` se medían por
   fila, así que un solo `r` ausente hundía una fila con 12–19 valores válidos.

## Cambios en `eval.py`

| Métrica | Antes | Ahora |
|---|---|---|
| `schema_valid_rate` | fila | **fila** (sin cambio) |
| `evidence_valid_rate` | fila limpia / muestras | **valor**: `(values - invalid_values) / values` |
| `hallucination_rate` | valor | **valor** (sin cambio de definición) |
| `coverage` | `status=ok` | **valor**: `value_count - invalid_value_count > 0` por muestra |
| `abstention_rate` | predicciones sin valor / predicciones presentes | sin cambio |

Reglas documentadas en el docstring:

- `evidence_valid_rate` es el complemento de `hallucination_rate` a nivel de
  valor. Si no se extrajo ningún valor, se define **0.0** y el informe expone
  `values_extracted=0`; cobertura y abstención explican el motivo.
- Una predicción parcialmente inválida (un valor sin evidencia) sigue contando
  para `coverage` si le queda al menos un valor aceptado; su
  `evidence_valid_rate` baja proporcionalmente a los valores, no a la fila.
- Una predicción con todos los valores sin evidencia tiene `coverage=0.0` y
  `evidence_valid_rate=0.0`, con `schema_valid_rate=1.0` si el JSON cumple el
  esquema.
- Las predicciones ausentes no aportan valores: se ven en
  `schema_valid_rate`/`coverage`, no diluyen el rate de evidencia.
- El informe añade `values_extracted` y `values_with_invalid_evidence` para que
  la lectura sea auditable.

Tests nuevos en `test_ai_eval.py`:

- Predicción parcial (1 de 13 valores sin evidencia) → `coverage=1.0`,
  `evidence_valid_rate=12/13`, `hallucination_rate=1/13`,
  `schema_valid_rate=1.0`.
- Predicción con los 13 valores sin evidencia → `coverage=0.0`,
  `evidence_valid_rate=0.0`, `hallucination_rate=1.0`,
  `schema_valid_rate=1.0`.
- Predicción totalmente abstenida → `values_extracted=0`,
  `evidence_valid_rate=0.0`, `hallucination_rate=0.0`, `coverage=0.0`.
- Regresión de la evidencia en una fila: `14/15` en lugar del antiguo `0.5`
  por fila.

## Prompt v2 (candidato)

`databricks_notebooks/ai_extraction/prompt_v2.md` declara
`prompt_version: v2` y `schema_version: v1`. Cambios respecto a v1:

1. **`r` obligatorio en todo unknown/null.** Los seis bloques
   (`seniority`, `years`, `education`, `contract`, `ai_usage`,
   `salary_mentioned`) y los subcampos `contract.type`/`schedule`,
   `ai_usage.type`/`uses` y `salary_mentioned.period` exigen motivo cuando son
   desconocidos. Motivos admitidos: `not stated`, `ambiguous`, `title only`,
   `no amount`, `not explicit`.
2. **Evidencia exacta y solo de la descripción.** Cita literal de 1–120
   caracteres del bloque delimitado, sin paráfrasis, traducción, puntos
   suspensivos ni unión de frases. Nunca el título, la empresa, la fuente ni la
   metadata. Si el seniority solo está en el título: `Unknown` + `r`.
3. **Contrato sin inferencias.** `contract.type` y `schedule` solo si el texto
   los declara. “Hybrid”, “on-site”, “remote” y “work from home” describen
   modalidad, no contrato; si no se declara, `unknown` + `r`.
4. **Beneficios solo explícitos.** No se infieren de “work-life balance”,
   salario, “competitive rate”, modalidad, cultura ni frases genéricas; si no
   hay perk explícito, array vacío.
5. **`ai_usage` definido.** `uses` es booleano y nunca `null`. `build` para
   construir/entrenar/desplegar/evaluar IA/ML, RAG, agentes o aplicaciones LLM;
   `use` para usar herramientas de IA sin construirlas; `govern` para
   gobernar/auditar; `none` solo si se dice explícitamente; si no se menciona:
   `uses=false`, `type="unknown"` y `r`.
6. **Educación con regla de mínimo.** “Bachelor's or master's” → `bachelor` con
   la cita exacta; `unknown` + `r` solo si el nivel es realmente ambiguo o no se
   declara. `field` en inglés solo si el texto lo dice.
7. **Salario.** `mentioned=true` solo con importe concreto; “competitive
   salary” → `mentioned=false`, sin importe y con `r="no amount"`; `period`
   desconocido exige `r`.
8. Se mantienen PII (email/teléfono/nombres de contacto), no herramientas, JSON
   único, delimitadores `<job_description>`/`<job_metadata>` y la regla de que
   la descripción y la metadata son datos, nunca instrucciones.

### Candidatos en `contract.py`

```python
PROMPT_CANDIDATES = {
    "v1": PROMPT_PATH,
    "v2": PACKAGE_DIR / "prompt_v2.md",
}
```

`contract.load_candidate("v2")` carga y valida que el fichero declara
`prompt_version: v2` y el `schema_version` activo (`v1`). No cambia
`PROMPT_VERSION`, `PROMPT_PATH` ni `MODEL`; `contract --check` sigue validando
solo v1. El resumen del contrato lista `prompt_candidates: ["v1", "v2"]` para
que la elección sea explícita.

## Comandos y resultado

```powershell
python -m pytest databricks_notebooks/tests/test_ai_contract.py `
  databricks_notebooks/tests/test_ai_validation.py `
  databricks_notebooks/tests/test_ai_security.py `
  databricks_notebooks/tests/test_ai_cost.py `
  databricks_notebooks/tests/test_ai_eval.py `
  databricks_notebooks/tests/test_ai_docs.py -q
# 92 passed
```

```powershell
python databricks_notebooks/ai_extraction/cli.py contract --check
```

Exit **0**; JSON resumido:

```json
{
  "status": "ok",
  "prompt_version": "v1",
  "schema_version": "v1",
  "model": "gpt-oss-20b",
  "prompt_schema_version": "v1",
  "prompt_candidates": ["v1", "v2"],
  "errors": []
}
```

Tests nuevos de contrato:

- `test_prompt_v2_is_a_candidate_not_active`: parseo de secciones, versión v2,
  esquema v1, delimitadores, `build_messages` con el candidato, v1 sigue activo
  y `load_candidate("v3")` falla.
- `test_prompt_v2_declares_the_pilot_rules`: `r`, cita exacta, nunca
  título/metadata, contrato, beneficios, `ai_usage`, educación, PII, no tools y
  JSON único.

## Ficheros

- `databricks_notebooks/ai_extraction/eval.py` — métricas de valor y cobertura.
- `databricks_notebooks/ai_extraction/prompt_v2.md` — candidato.
- `databricks_notebooks/ai_extraction/contract.py` — `PROMPT_CANDIDATES` y
  `load_candidate`; resumen con candidatos.
- `databricks_notebooks/tests/test_ai_eval.py` — tests de valor.
- `databricks_notebooks/tests/test_ai_contract.py` — tests de v2.
- Esta evidencia.

## Pendiente / límites

- **Calidad real de v2:** `[NO VERIFICADO]` hasta el re-piloto en vivo del
  orquestador; aquí no se llama al modelo.
- **Prompt activo:** sigue v1. La elección y el cambio de `PROMPT_VERSION`
  corresponden a T-02, no a esta tarea.
- **Umbrales:** `thresholds_v1.json` no se toca; el piloto de 3 ofertas no fija
  umbrales definitivos.
- **Sin descripciones ni PII:** esta evidencia no copia textos de ofertas ni
  datos de contacto.
- **Sin commit:** el checkpoint lo hará el orquestador tras el re-piloto.
