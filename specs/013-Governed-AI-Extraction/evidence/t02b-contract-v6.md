# T-02b — Contrato post-T-02: `full_time` por defecto y `MAX_TOKENS=5000`

> **Decisión 2026-12-15 (aprobación explícita de la persona).** Solo desarrollo:
> **0 €**, sin red, sin llamadas reales, sin re-etiquetado y sin pasada nueva.
> T-02 sigue cerrada por aceptación explícita de sus resultados (`[x]`); esta
> tarea no reabre T-02 ni cambia umbrales.

## Cambios

- **`prompt_v6.md` (nuevo):** derivado de `prompt_v5.md`, que se conserva intacto
  como candidato histórico (`prompt_version: v6`, `schema_version: v1`). Solo
  cambian las reglas de `contract` y relacionadas:
  - `contract.type`: solo si está declarado; `unknown` con `r` si no se declara.
  - `contract.schedule`: el modelo no inventa `full_time`; `part_time`/`reduced`
    solo con declaración o señal explícita (por ejemplo "part-time", "media
    jornada", "jornada reducida", "20 horas/semana") y evidencia literal ≤120;
    `full_time` explícito con evidencia; si no hay declaración ni señal, el modelo
    devuelve **`schedule="unknown"`** sin evidencia de schedule (la normalización
    del contrato aplica `full_time` por defecto a `unknown`; `e` puede ser `null`
    si `type` también es `unknown`; si `type` se declara, `e` respalda el `type`).
    El modo de trabajo (remote/hybrid/on-site) no es señal de jornada parcial o
    reducida y no justifica `full_time` ni `part_time`.
  - Regla 14 (`r` en subcampos: `contract.type` unknown, `salary_mentioned.period`
    unknown, `ai_usage.uses` unknown; `schedule` no es disparador de `r` ni
    cuando es `unknown`), regla 17 (semántica de `contract`) y regla 23
    (autochequeo con la abstención `schedule="unknown"` sin evidencia de
    schedule). El resto de reglas de v5 no cambia.
- **`contract.py`:** `PROMPT_VERSION="v6"`, `PROMPT_PATH=prompt_v6.md`,
  `PROMPT_CANDIDATES["v6"]` (se conservan `v1`–`v5`) y `MAX_TOKENS=5000`
  (4000 visto como tope en `test` + 25 % de holgura, aprobado 2026-12-15);
  `MODEL="llama-3.3-70b"` y `SCHEMA_VERSION="v1"` sin cambios.
- **`normalize.py`:** `DEFAULT_CONTRACT_SCHEDULE="full_time"`;
  `normalize_extraction` aplica el default cuando `normalize_contract_schedule`
  devuelve `unknown` (o falta) y conserva `full_time`/`part_time`/`reduced`
  explícitos. `extraction_confidence` no cuenta el schedule por defecto como
  valor extraído (solo `type` declarado o `schedule` explícito).
- **`labeling.py`:** reglas 4 y 8 de `_SYSTEM` actualizadas a la nueva semántica
  (el etiquetador también abstiene `schedule="unknown"` si no hay declaración o
  señal; evidencia solo para valores declarados/señal; `r` cuando
  `contract.type` es `unknown`), solo para futuras generaciones; no se ha
  re-etiquetado.

## Semántica de validación (`validate.py`)

- El prompt v6 y el etiquetador devuelven `schedule="unknown"` cuando no hay
  declaración ni señal; la normalización del contrato infiere `full_time` por
  defecto. Se distingue si `contract.schedule` era `unknown` **antes** de
  normalizar (default aplicado) o si el modelo devolvió un `schedule` explícito
  (`full_time`/`part_time`/`reduced`): un valor explícito sigue exigiendo
  evidencia válida ≤120 (no se relaja RF-2).
- `contract.type="unknown"` + `schedule` `unknown` previo: se trata como
  **abstención** a efectos de evidencia y conteo (`contract` en
  `abstained_fields`, sin `missing_evidence`, no cuenta como valor extraído),
  pero exige `r` por `type` unknown (`missing_reason` si falta). El resultado
  normalizado mantiene `contract.schedule="full_time"`. Si hubiera `e` presente
  no se valida como valor, pero el escaneo PII crudo y el resto de reglas se
  mantienen.
- `contract.type` declarado + `schedule` `unknown` previo (default aplicado): el
  bloque no es abstención; exige evidencia que respalde el `type` (ausencia →
  `missing_evidence`) y `r` no es obligatorio si el `type` es conocido.
- `_requires_reason` de `contract` queda en `type == "unknown"` (el schedule ya
  nunca queda `unknown` tras normalizar). `_is_abstained` recibe el indicador de
  schedule por defecto.
- Se mantiene `test_abstained_extraction_is_abstained` (`status="abstained"`,
  `value_count=0`, 10 `abstained_fields`). `repair_evidence` sigue reparando
  schedules explícitos con alias (test nuevo con "jornada completa").

## Candidato de bake-off

- `bakeoff.PROMPT_CHOICES` incluye `"v6"`, `resolve_prompts("v6") == ["v6"]` y
  el parser de `run_bakeoff.py` acepta `--prompt v6` (usa `PROMPT_CHOICES`);
  `both` sigue siendo `["v1", "v4"]` histórico y los defaults actuales no
  cambian. `MAX_TOKENS` no se cablea en el runner (eso queda para T-04).

## Tests y resultados

- Nuevos/adaptados: `test_ai_contract.py` (v6 activo, ruta y candidato,
  `MAX_TOKENS=5000`, reglas de contrato de v6: `schedule="unknown"` si no hay
  declaración/señal y normalización `full_time` por defecto; `v5` sin cambios),
  `test_ai_validation.py` (normalización `unknown`→`full_time`,
  `part_time`/`reduced` conservados, abstención default-only con `r` sin
  evidencia, `missing_reason` si falta `r`, tipo declarado con evidencia,
  `full_time` explícito sin evidencia inválido, `part_time`/`reduced` explícitos
  con evidencia, reparación con alias, PII y ≤120), `test_ai_labeling.py`
  (regla nueva: `schedule="unknown"` si no está declarada la jornada y
  normalización `full_time` por defecto), `test_ai_bakeoff.py`
  (`resolve_prompts("v6")`, parser, carga de v6 y v5), `test_ai_eval.py` (caso
  `missing_reason` de `contract` con `type=unknown` + `schedule=full_time` +
  evidencia válida).
- Comandos ejecutados (sin red):

```
python -m pytest databricks_notebooks/tests/test_ai_bakeoff.py databricks_notebooks/tests/test_ai_contract.py databricks_notebooks/tests/test_ai_cost.py databricks_notebooks/tests/test_ai_docs.py databricks_notebooks/tests/test_ai_eval.py databricks_notebooks/tests/test_ai_labeling.py databricks_notebooks/tests/test_ai_security.py databricks_notebooks/tests/test_ai_spotcheck.py databricks_notebooks/tests/test_ai_validation.py -q
# 196 passed

python databricks_notebooks/ai_extraction/cli.py contract --check
# status ok; prompt_version v6; schema_version v1; model llama-3.3-70b;
# max_tokens 5000; prompt_candidates v1..v6; errors []; rc 0

python databricks_notebooks/ai_extraction/cli.py convergence --check specs/013-Governed-AI-Extraction/convergence.md
# ok true; 14/14 RF; rc 0
```

- `python -m pytest databricks_notebooks/tests -q`: se intentó sin completarlo
  en esta sesión por la lentitud de los tests de Spark ajenos a IA (la suite
  completa ronda ~56 min según evidencia histórica): alcanzó 54 % + 19 tests sin
  fallos y se detuvo el proceso. Ningún `test_*.py` ajeno a `test_ai_*` importa
  `ai_extraction`, por lo que el cambio solo afecta a la suite de IA, que pasa
  al 100 % (196 tests).

## Compatibilidad de etiquetas silver existentes

- No se regeneran etiquetas ni se tocan los datos locales. Las etiquetas
  existentes con `contract.schedule="unknown"` se normalizan a `full_time` al
  validarse; las abstenciones (`type="unknown"`, `schedule="unknown"`,
  `e=null`, `r` presente) siguen siendo válidas como `abstained`. Las etiquetas
  con `type` declarado y evidencia del tipo siguen siendo válidas con el
  schedule normalizado a `full_time`. Los tests de etiquetado existentes se
  mantienen en verde.

## Límites

- `prompt_v6` y el contrato v6 **no se han medido** en el gold set (`dev`/`test`);
  no hay re-etiquetado ni pasada nueva. La medición queda pendiente de
  aprobación y presupuesto, fuera de T-02b.
- `thresholds_v1.json` y `schema_v1.json` no se tocan; los umbrales provisionales
  no cambian y los absolutos siguen `[NO VERIFICADO]` hasta T-12.
- **0 €** y sin red/re-etiquetado/pasada: no hay factura ni tokens asociados.
