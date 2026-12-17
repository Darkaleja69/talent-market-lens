# T-02 — Prompt candidato v4 (v1 + anexo corto)

> **Fecha:** 2026-12-13. Rama `spec/013-governed-ai-extraction`.
> **Estado:** candidato, **no activo**. `PROMPT_VERSION`, `PROMPT_PATH` y
> `MODEL` siguen en v1 / `gpt-oss-20b`. La elección es de T-02.
> **Coste:** 0 €. Sin llamadas reales, sin red, sin Spark y sin SQL.

## Por qué v4

El piloto v3 fue peor que v1 y v2:

- 1 de 3 JSON inválidos.
- `skills_f1 = 0.308`.
- `must=null` masivo.

La reescritura híbrida de v3 cambió las instrucciones de skills, que eran la
parte que mejor funcionaba en v1. v2 mejoraba evidencia/alucinación, pero perdía
skills y una fila. La hipótesis de v4 es conservar **v1 completo** (incluidas
las instrucciones de skills y el USER) y añadir solo un anexo corto con las
correcciones que el piloto demostró necesarias.

## Composición

`prompt_v4.md` es `prompt_v1.md` con:

- Cabecera `prompt_version: v4` y `schema_version: v1`.
- Reglas **1–12 idénticas** a v1.
- USER **idéntico** a v1 (mismos placeholders y delimitadores).
- Reglas **13–20** añadidas al final del SYSTEM, sin tocar las anteriores.

### Anexo 13–20

| Regla | Contenido |
|---|---|
| 13 | Evidencia solo del bloque de descripción; nunca título, empresa, fuente ni metadata. Si el valor solo está en el título (seniority), `Unknown`/null + `r="title only"`/`"not stated"`. |
| 14 | `r` también en subcampos: `contract.schedule`, `salary_mentioned.period` y `ai_usage.uses` desconocidos. |
| 15 | Años = experiencia, no duración del contrato. “6-month contract”/“6 Month Rolling Contract” no son 0 años; sin experiencia → `null`/`null` + `r`. |
| 16 | Beneficios solo explícitos; no inferir de “hybrid”, “remote”, “work-life balance”, salario, “competitive rate” ni modalidad. |
| 17 | Contrato sin inferir: `type`/`schedule` solo si se declaran; “6-month contract” puede justificar `temporary` con esa cita; “hybrid” no justifica `permanent`/`full_time`. |
| 18 | `ai_usage`: `build`/`use`/`govern`/`none`; `use` en rol de software que usa IA/ML sin construirla; no mencionado → `uses=false`, `type="unknown"`, `r="not mentioned"`. |
| 19 | Evidencia máximo 120 caracteres y ~20 palabras; si la frase es más larga, fragmento exacto más corto; nunca >120. |
| 20 | `must` mantiene la regla de v1; no convertir un requisito explícito en `null`. |

## Candidatos

`contract.py`:

```python
PROMPT_CANDIDATES = {
    "v1": PROMPT_PATH,
    "v2": PACKAGE_DIR / "prompt_v2.md",
    "v3": PACKAGE_DIR / "prompt_v3.md",
    "v4": PACKAGE_DIR / "prompt_v4.md",
}
```

`load_candidate("v4")` comprueba `prompt_version: v4` y `schema_version: v1`;
no activa nada. `contract --check` sigue validando v1.

## Reparación determinista de evidencia (longitud y paráfrasis)

El piloto v4 falló por evidencias de más de 120 caracteres y v1 seguía perdiendo
evidencia por paráfrasis (por ejemplo, una frase con “nice to have” cuando la
descripción solo dice “experience with …”). Se amplía la reparación determinista
de `validate.py` (`repair_evidence`, antes `repair_evidence_lengths`), **después
del escaneo de PII en crudo y antes de la validación de esquema**:

1. Si `e` es una subcadena normalizada de la descripción y ≤ 120 caracteres, no
   se toca.
2. Si `e` no es subcadena o supera 120 caracteres, se busca el valor soportado
   en **toda** la descripción: `name`/alias para skills, certificaciones e
   idiomas; alias del enum; valor de texto libre para educación y salario.
3. Si el valor aparece, `e` se sustituye por una ventana exacta de la
   descripción ≤ 120 que lo contiene. Fórmula:
   `start = max(0, value_start - 20)`;
   `end = min(len(description), start + 120)`; el final se recorta al espacio
   anterior si corta una palabra. Se guarda `description[start:end]` original:
   nunca se normaliza, parafrasea ni inventa.
4. Si el valor no aparece en la descripción (por ejemplo, seniority solo en el
   título), **no se repara**: se deja la evidencia original para que el
   validador la rechace. El título no se usa nunca.
5. Si es texto libre sin valor concreto y no es subcadena, se deja inválido; no
   se inventa un fragmento. Solo se usa el prefijo ≤ 120 (en límite de palabra)
   cuando la evidencia original es una subcadena real de la descripción y supera
   120 caracteres.

Orden completo: **PII en crudo → reparación de evidencia → esquema → evidencia,
motivo y PII de la salida**. No se rellena `r`, no se cambia el esquema y v4
sigue sin activarse.

Tests en `test_ai_validation.py`: paráfrasis con valor presente; evidencia de
título que no está en la descripción; valor ausente; texto libre sin valor y no
subcadena; evidencia corta válida intacta; valor al principio, en medio y al
final; alias de skill (`PowerBI` → `Power BI`) y de enum (`indefinido` →
`permanent`).

## Comandos y resultado

```powershell
python -m pytest databricks_notebooks/tests/test_ai_contract.py `
  databricks_notebooks/tests/test_ai_validation.py `
  databricks_notebooks/tests/test_ai_security.py `
  databricks_notebooks/tests/test_ai_cost.py `
  databricks_notebooks/tests/test_ai_eval.py `
  databricks_notebooks/tests/test_ai_docs.py -q
# 113 passed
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
  "prompt_candidates": ["v1", "v2", "v3", "v4"],
  "errors": []
}
```

Tests nuevos:

- `test_prompt_v4_is_a_candidate_not_active`: parseo de v4, y comprobación de
  que el SYSTEM empieza por el SYSTEM de v1 y el USER es idéntico; v1 sigue
  activo.
- `test_prompt_v4_adds_only_the_annex_rules`: presencia de las reglas 13–20
  (evidencia, `r`, años, beneficios, contrato, `ai_usage`, límite 120/20 y
  `must`).

## Ficheros

- `databricks_notebooks/ai_extraction/prompt_v4.md` (nuevo).
- `databricks_notebooks/ai_extraction/contract.py` — `v4` en
  `PROMPT_CANDIDATES`.
- `databricks_notebooks/tests/test_ai_contract.py` — tests de v4.
- Esta evidencia.

## Límites

- **Calidad real de v4:** `[NO VERIFICADO]` hasta el re-piloto en vivo; aquí no
  se llama al modelo.
- **Prompt activo:** v1. El cambio de `PROMPT_VERSION` es de T-02.
- **Sin descripciones ni PII:** no se copian textos de ofertas ni contactos.
- **Sin commit.**
