# T-02 — Prompt candidato v3 (híbrido v1 + v2)

> **Fecha:** 2026-12-13. Rama `spec/013-governed-ai-extraction`.
> **Estado:** candidato, **no activo**. `PROMPT_VERSION`, `PROMPT_PATH` y
> `MODEL` siguen en v1 / `gpt-oss-20b`. La elección la hará T-02 tras el
> re-piloto.
> **Coste:** 0 €. Sin llamadas reales, sin red, sin Spark y sin SQL.

## Por qué v2 no gana

Re-piloto de 3 ofertas con gold draft corregido y `eval` a nivel de valor:

| Métrica | v1 | v2 |
|---|---:|---:|
| `schema_valid_rate` | 1.000 | 0.667 |
| `evidence_valid_rate` | 0.851 | 0.917 |
| `hallucination_rate` | 0.149 | 0.083 |
| `skills_f1` | 0.754 | 0.391 |
| `skills_must_f1` | 0.696 | 0.474 |
| `coverage` | 1.000 | 0.667 |

v2 mejora evidencia/alucinación, pero pierde skills y una fila completa. Causas
observadas:

1. **Skills incompletas:** v2 se queda en la línea “Mandatory Skills” y no
   recorre el cuerpo; se pierden Python, SQL, Airflow, FastAPI, RAG, LLM,
   LangGraph y LangChain.
2. **Una fila schema-invalid** por evidencias de más de 120 caracteres.
3. **Años confundidos con duración de contrato:** “6 Month Rolling Contract”
   tratado como años de experiencia.
4. **`contract.type=temporary` sin evidencia:** el `r` no sustituye la evidencia
   de un valor conocido.
5. **`ai_usage`:** falla en el rol GenAI (`uses=false`/`unknown`) y en el rol de
   software con afinidad ML (`build` en vez de `use`).
6. **Beneficios:** `remote_allowance` inferido de “Hybrid working”.

## Diseño de v3

Base de v1 para skills + reglas de v2 que funcionaron + correcciones puntuales.

| Tema | v3 |
|---|---|
| Skills | Recorre **toda** la descripción: responsabilidades, “what you will do”, requisitos, “nice to have” y tag lists. Una línea “Mandatory Skills” no basta. Extrae herramientas/lenguajes/métodos concretos; `must` por contexto (`required`/`imprescindible` vs `nice`/`plus`/`valorable`). |
| Evidencia | Cita exacta del bloque de descripción, 1–120 caracteres y ~20 palabras; si la frase es más larga, un fragmento exacto más corto. Nunca título, empresa, fuente ni metadata. |
| `r` | Obligatorio en todo `Unknown`/`null` de los seis bloques y en `contract.schedule`, `salary_mentioned.period` y `ai_usage.uses`. |
| Contrato | `type`/`schedule` solo si se declaran. “Hybrid”, “on-site”, “remote” no son contrato. “6-month contract” puede justificar `temporary`, pero la evidencia debe citar esa duración; `r` no sustituye la evidencia. Si `schedule` no se declara: `unknown` + `r`. |
| Años | Solo experiencia profesional; “6-month contract”/“6 Month Rolling Contract” no son años. Sin mención: `min=null`, `max=null`, `r="not stated"`. |
| Beneficios | Solo perks explícitos; nada de “work-life balance”, salario, “competitive rate” ni modalidad. |
| `ai_usage` | `build` si construye/entrena/despliega IA/ML/LLM/RAG/agentes; `use` si usa IA/ML en un rol de software sin construirla; `govern` si gobierna/audita; `none` solo explícito; si no se menciona: `uses=false`, `type="unknown"`, `r`. |
| Educación | “Bachelor's or master's” → `bachelor` como mínimo con evidencia; ambiguo de verdad → `unknown` + `r`. |
| Resto | PII, no tools, JSON único, delimitadores `<job_description>`/`<job_metadata>` y metadata como datos. |

## Candidatos

`contract.py`:

```python
PROMPT_CANDIDATES = {
    "v1": PROMPT_PATH,
    "v2": PACKAGE_DIR / "prompt_v2.md",
    "v3": PACKAGE_DIR / "prompt_v3.md",
}
```

`load_candidate("v3")` carga el fichero, comprueba `prompt_version: v3` y
`schema_version: v1`, secciones y delimitadores. `PROMPT_VERSION` sigue siendo
`v1`; `contract --check` valida únicamente el contrato activo v1.

## Comandos y resultado

```powershell
python -m pytest databricks_notebooks/tests/test_ai_contract.py `
  databricks_notebooks/tests/test_ai_validation.py `
  databricks_notebooks/tests/test_ai_security.py `
  databricks_notebooks/tests/test_ai_cost.py `
  databricks_notebooks/tests/test_ai_eval.py `
  databricks_notebooks/tests/test_ai_docs.py -q
# 94 passed
```

```powershell
python databricks_notebooks/ai_extraction/cli.py contract --check
```

Exit **0**; resumen:

```json
{
  "status": "ok",
  "prompt_version": "v1",
  "schema_version": "v1",
  "model": "gpt-oss-20b",
  "prompt_schema_version": "v1",
  "prompt_candidates": ["v1", "v2", "v3"],
  "errors": []
}
```

Tests nuevos:

- `test_prompt_v3_is_a_candidate_not_active`: parseo de secciones y versiones,
  delimitadores, `build_messages` con v3, v1 sigue activo y `load_candidate`
  falla para una versión inexistente.
- `test_prompt_v3_declares_the_hybrid_rules`: cobertura de toda la descripción,
  “Mandatory Skills”, herramientas del ejemplo, `must`, `r`, evidencia ≤120/20
  palabras, título/metadata excluidos, contrato/duración, beneficios,
  `ai_usage`, educación y años.

## Ficheros

- `databricks_notebooks/ai_extraction/prompt_v3.md` (nuevo).
- `databricks_notebooks/ai_extraction/contract.py` — `v3` en
  `PROMPT_CANDIDATES`.
- `databricks_notebooks/tests/test_ai_contract.py` — tests de v3.
- Esta evidencia.

## Límites

- **Calidad real de v3:** `[NO VERIFICADO]` hasta el re-piloto en vivo; aquí no
  se llama al modelo.
- **Prompt activo:** v1. El cambio de `PROMPT_VERSION` es de T-02.
- **Sin descripciones ni PII:** no se copian textos de ofertas ni contactos.
- **Sin commit.**
