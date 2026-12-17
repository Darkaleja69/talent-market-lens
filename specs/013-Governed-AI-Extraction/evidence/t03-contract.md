# T-03 — Contrato, prompt, normalización y validación (evidencia)

> **Fecha:** 2026-12-13. Rama `spec/013-governed-ai-extraction`.
> **Coste:** 0 € — sin red, sin sesión de Spark, sin SQL warehouse y sin
> credenciales. Los tests usan un modelo falso (T-04) y fixtures sintéticas.
>
> **Estado:** T-02 sigue en curso. `thresholds_v1.json` contiene los objetivos
> **provisionales** del plan §5.3; el bake-off puede cambiar los valores, no las
> claves. El modelo activo es el primario del plan (`gpt-oss-20b`); T-02 puede
> sustituirlo actualizando `contract.MODEL` y el contrato completo.

## Entregable

| Fichero | Contenido |
|---|---|
| `databricks_notebooks/ai_extraction/__init__.py` | Paquete puro y documentado. |
| `databricks_notebooks/ai_extraction/schema_v1.json` | JSON Schema estricto del contrato v1: 10 campos, objetos cerrados, todos los campos requeridos, enums del plan §4.2. |
| `databricks_notebooks/ai_extraction/prompt_v1.md` | System prompt con reglas de evidencia, abstención, inglés canónico, PII y "la descripción es datos"; user template con bloque delimitado. |
| `databricks_notebooks/ai_extraction/contract.py` | Versiones, rutas, carga/validación de artefactos y `contract_summary()`. |
| `databricks_notebooks/ai_extraction/prompt.py` | `build_messages()` con delimitadores escapados y sin herramientas. |
| `databricks_notebooks/ai_extraction/normalize.py` | Enums, skills (catálogo de `Enrich_Job_Offers_Dataframes` + fallback estático), idiomas, beneficios, contrato, uso de IA, salario y `ai_confidence`. |
| `databricks_notebooks/ai_extraction/validate.py` | Validador del subconjunto de JSON Schema, evidencia, PII email/teléfono y estados `ok`/`invalid`/`abstained`. |
| `databricks_notebooks/ai_extraction/cost.py` | Precios por millón de tokens, estimación por caracteres/4 y hard stop por run y por mes. |
| `databricks_notebooks/ai_extraction/eval.py` | Métricas deterministas, comparación con umbrales y modo de evidencia `substring`/`structural`. |
| `databricks_notebooks/ai_extraction/thresholds_v1.json` | Umbrales provisionales del plan §5.3 con claves estables. |
| `databricks_notebooks/ai_extraction/cli.py` | `contract`, `validate`, `eval`, `cost`, `convergence`, `docs` y el stub honesto `metrics`. |
| `databricks_notebooks/ai_extraction/governance.py` | Comprobación de la matriz de convergencia y del inventario documental de RF-13. |
| `databricks_notebooks/tests/test_ai_{contract,validation,security,cost,eval,docs}.py` | 89 tests puros en el commit de T-03; 113 con los tests de T-02 (2026-12-13). |
| `databricks_notebooks/tests/_ai_fixtures.py` | Fixture sintética compartida (sin PII). |

## Correcciones de la verificación independiente (ronda 1)

| Hallazgo | Corrección |
|---|---|
| **F-01** PII en `currency` | La PII se escanea sobre la extracción **cruda** antes de normalizar; un email en `currency` y un teléfono en `currency`/`raw` fallan. El esquema añade `pattern: "^[A-Z]{3}$"` (ISO 4217) a `currency`. Regresión en `test_ai_security.py`. |
| **F-02** abstención sin motivo | `contract`, `ai_usage` y `salary_mentioned` tienen `r` en `schema_v1.json`; el validador exige motivo cuando el bloque se abstiene y cuando hay una abstención parcial (`contract.type`/`schedule`, `ai_usage.type`/`uses`, `salary_mentioned.period`). Normalizador, validador y fixtures actualizados. **R-01** cierra el residual de los subcampos desconocidos. |
| **F-03** `description_clean` | `validate --input` acepta `description` o `description_clean`; test de CLI. |
| **F-04** endpoints Llama | `cost.model_key` mapea `databricks-meta-llama-3-3-70b-instruct` → `llama-3.3-70b` y `databricks-meta-llama-3-1-8b-instruct` → `llama-3.1-8b`; `contract --check` valida el modelo por precio con esos nombres. |
| **F-05** evidencia sin descripción | En modo `structural`/`partial`, `evidence_valid_rate` y `hallucination_rate` son `null`, se listan en `unverified_metrics` y fallan si sus umbrales están activos; el CLI imprime `[NO VERIFICADO]`. |
| **F-06** evidencia | Este documento y `t03-security.md` existen con comandos, salida y resultado. No se modifica `evidence.md` (documento existente de la spec). |
| **F-07** umbrales provisionales | El test de contrato ya no fija valores ni `status=provisional`: valida claves, rangos 0–1 y versión de metadatos. |
| **F-08** matriz real | El test real valida 14 filas, sin duplicados, estados permitidos y suma 14; no exige `Pendiente`. |
| **F-09** claves duplicadas | `validate.loads_strict` rechaza claves JSON duplicadas; test. |
| **F-10** `NaN`/`Infinity` | `parse_constant` los rechaza y `validate_schema` exige números finitos; tests con `NaN`, `Infinity` y `float('nan')`. |
| **F-11** salario sin importe | `mentioned=true` exige importe parseable en `raw` o `min`/`max`; "Competitive salary" es abstención (`mentioned=false` + motivo); `mentioned=false` con importe es error. |
| **F-12** comando de convergencia | `convergence --check` exige la columna "Comando / prueba" no vacía; test sintético. |
| **F-13** `schema_version` del prompt | `load_prompt` extrae `schema_version` y `validate_contract` la compara con `SCHEMA_VERSION`; test con prompt temporal. |
| **F-14** catálogo fallback | El fallback estático se completa con el catálogo curado de `Enrich_Job_Offers_Dataframes` (Qlik, Airbyte, Microsoft Fabric, Lakehouse, Forecasting, etc.); test que fuerza el fallback vía `sys.modules` y compara con el catálogo real. |
| **F-15** alias de la guía | Añadidos `grado superior`, `contrato fijo`, `contrato de duración determinada`, `40 hours`, `20 hours`, `sanitas`, `adelanto`, `certificaciones pagadas`, `ayuda de teletrabajo`, `compensación remota`, `ayuda de mudanza`, `días libres`, `gympass`, `wellhub`, `C-level`; tests. |
| **F-17** metadatos | El prompt declara que los metadatos son datos, los envuelve en `<job_metadata>` y escapa ambos bloques; test adversario con instrucciones en `title`/`company`. |
| **F-18** `canonical` y beneficios | `normalize_extraction` conserva `canonical` en skills (fuera del esquema del modelo); un beneficio desconocido conserva el texto crudo en vez de convertirse en `other` sin evidencia. Tests. |
| **F-19** `metrics --last` | Sigue siendo un stub honesto de T-09 (exit 3); el test se actualizará en T-09. |

**Ronda 2:** R-01 (motivo en abstenciones parciales de `contract.schedule`, `ai_usage.uses` y `salary_mentioned.period`), R-02 (`test_ai_contract` valida el modelo con `cost.prices_for`, no con una clave fija) y R-04 (muestra abstenida con motivo en los seis bloques) corregidos.

## Comandos y resultados

### Suite de T-03

```powershell
python -m pytest databricks_notebooks/tests/test_ai_contract.py `
  databricks_notebooks/tests/test_ai_validation.py `
  databricks_notebooks/tests/test_ai_security.py `
  databricks_notebooks/tests/test_ai_cost.py `
  databricks_notebooks/tests/test_ai_eval.py `
  databricks_notebooks/tests/test_ai_docs.py -q
```

Resultado: **89 passed** en el commit de T-03. Con los tests de T-02, la suite
actual da **113 passed**. Sin `skip`, sin red y sin Spark session. El import de
`normalize` reutiliza el catálogo de `Enrich_Job_Offers_Dataframes` cuando
PySpark está instalado; en un entorno puro cae al catálogo estático completo
(verificado con un test que fuerza el fallback).

### Contrato

```powershell
python databricks_notebooks/ai_extraction/cli.py contract --check
```

Código de salida **0**. JSON (resumido):

```json
{
  "status": "ok",
  "prompt_version": "v1",
  "schema_version": "v1",
  "model": "gpt-oss-20b",
  "endpoint": "databricks-gpt-oss-20b",
  "contract_fields": ["seniority", "years", "education", "certifications",
                      "languages", "skills", "benefits", "contract",
                      "ai_usage", "salary_mentioned"],
  "prompt_sections": ["system", "user"],
  "prompt_schema_version": "v1",
  "thresholds": {"schema_valid_rate": 0.99, "evidence_valid_rate": 0.98,
                 "hallucination_rate": 0.02, "skills_f1": 0.80,
                 "skills_must_f1": 0.75, "seniority_accuracy": 0.85,
                 "years_within_1_accuracy": 0.80, "education_accuracy": 0.85,
                 "languages_f1": 0.80, "benefits_f1": 0.75,
                 "ai_usage_accuracy": 0.85, "salary_accuracy": 0.90,
                 "coverage": 0.70},
  "errors": []
}
```

`validate_contract()` comprueba: existencia de los tres artefactos, versión del
esquema, los 10 campos (conjunto y `required`), que todo objeto declare
`additionalProperties: false` y requiera todas sus propiedades, secciones y
delimitadores del prompt, las 13 claves de umbrales y que el modelo tenga
precio declarado.

### Convergencia

```powershell
python databricks_notebooks/ai_extraction/cli.py convergence --check `
  specs/013-Governed-AI-Extraction/convergence.md
```

Código de salida **0**. Resultado: `rows=14`, `missing=[]`, `invalid=[]`,
`by_status={"Pendiente": 14}`. Es el resultado **esperado en T-03**: la matriz
existe y tiene estado y evidencia; los estados pasan a verde en T-11/T-12. La
opción `--require-green` queda disponible para el cierre.

### Validación de una muestra sintética

```powershell
python databricks_notebooks/ai_extraction/cli.py validate `
  --input <tmp>/t03_validate_input.jsonl --report <tmp>/t03_validate_report.json
```

Resultado: **exit 1**, `1 ok`, `1 abstenida`, `1 inválida`; `1/26` valores sin
evidencia válida. La fila inválida es una evidencia de años que no aparece en la
descripción (`evidence_not_in_description`). La fila abstenida lleva motivo en
los **seis** bloques: `seniority`, `years`, `education`, `contract`, `ai_usage`
y `salary_mentioned`; los arrays quedan vacíos. La muestra no contiene PII.

### Coste

```powershell
python databricks_notebooks/ai_extraction/cli.py cost --pending 500 `
  --input-tokens 2300 --output-tokens 700 --model gpt-oss-20b `
  --cap-run-eur 0.25 --cap-month-eur 1.00 --month-to-date-eur 0.90
```

Resultado: **exit 1** (hard stop esperado). Coste unitario `0,0003435 €`,
coste estimado `0,1718 €`, caben **291** descripciones, `209` en cola,
`reason=month_cap`. Con `month_to_date_eur=0` caben 500 y el run queda dentro
del techo de 0,25 €. Los precios y los techos son los del plan §6.

### Documentación RF-13

```powershell
python databricks_notebooks/ai_extraction/cli.py docs --check
```

Resultado esperado en T-03: **exit 1** y `[NO VERIFICADO]` para
`docs/ai/governance.md`, que se crea en T-13. El resto de rutas
(`docs/databricks-de/roadmap.md`, `docs/es/ROADMAP.md`, `docs/costs.md`,
`docs/RUNBOOK.md`, `AGENTS.md`) existen y se informan como `ok`. El comando no
falla por un documento pendiente: lo marca y devuelve 1 para que el cierre no lo
pueda declarar verde por accidente.

## Decisiones de diseño

1. **Contrato declarativo.** `PROMPT_VERSION="v1"`, `SCHEMA_VERSION="v1"` y
   `MODEL="gpt-oss-20b"` viven en `contract.py`; el esquema y el prompt se
   cargan de ficheros versionados. `contract --check` los cruza y falla si
   divergen. Cambiar cualquiera exige una versión nueva y re-extracción (RF-1);
   nada sobrescribe resultados antiguos.
2. **Salida estricta.** El esquema es cerrado en todos los objetos
   (`additionalProperties: false`) y todos los campos son requeridos. Los
   campos opcionales usan `["tipo","null"]`; los enums incluyen su valor de
   abstención (`Unknown`/`unknown`) y `salary_mentioned.mentioned` es booleano.
   Las claves cortas (`v`, `c`, `e`, `r`, `must`) reducen tokens de salida.
3. **Evidencia.** El esquema limita la evidencia a 120 caracteres, pero la
   comprobación de subcadena la hace el validador (normaliza espacios,
   mayúsculas y acentos). No se exige que el valor canónico inglés aparezca en
   la evidencia: los alias ES/EN se aplican en la normalización y la corrección
   semántica se mide en el gold set. Una evidencia ambigua que es subcadena del
   texto pasa la comprobación estructural; la ambigüedad se resuelve en T-02.
4. **Abstención.** Los seis objetos del contrato llevan `r` (motivo). El
   validador exige motivo cuando el bloque se abstiene (`v=Unknown`,
   `min`/`max` nulos, `level=unknown` sin `field`, `contract.type` y
   `schedule` desconocidos, `ai_usage.type=unknown` sin `uses`,
   `salary_mentioned.mentioned=false` sin importe) y también en una abstención
   parcial: `contract.type`/`schedule` desconocidos, `ai_usage.type=unknown` o
   `uses=null`, `salary_mentioned.period=unknown`. Corrige los residuales R-01
   de la verificación.
5. **Skills y normalización.** El catálogo es el de
   `Enrich_Job_Offers_Dataframes` (`DATA_SKILLS_KEYWORDS` + `_EXTRA_SKILLS` +
   `SKILLS_CANONIC`); el fallback estático contiene el mismo vocabulario
   completo (Qlik, Airbyte, Microsoft Fabric, Lakehouse, Forecasting, etc.) y
   hay un test que fuerza el fallback y lo compara con el catálogo real. Una
   skill conocida se devuelve canónica (`powerbi` → `Power BI`); una
   desconocida conserva el nombre crudo. El flag `canonical` se conserva en el
   objeto normalizado para uso downstream, **no** es una clave del esquema del
   modelo. Los arrays se deduplican y, si una skill aparece como deseable y como
   imprescindible, gana `must=true`. Un beneficio desconocido conserva el texto
   crudo: nunca se convierte en `other` sin evidencia.
6. **`ai_confidence`.** Es el mínimo de las confianzas de los valores aceptados
   (`high` > `medium` > `low`) y `null` si no hay ninguno. Un valor abstenido no
   cuenta; una skill deseable sí cuenta como valor aceptado.
7. **PII y nombres propios.** La PII se escanea sobre la extracción **cruda**
   antes de normalizar (F-01): un email o teléfono en `currency`, `raw` o
   cualquier otro valor se rechaza aunque la normalización lo fuera a borrar. El
   esquema exige `currency` ISO 4217 (`^[A-Z]{3}$`). Los reportes no repiten el
   valor infractor (el error de enum tampoco imprime el valor, para no filtrar
   PII a un log). La detección fiable de **nombres propios** no está
   implementada y queda `[NO VERIFICADO]`; no se promete en la documentación ni
   en los tests.
8. **Evaluación determinista.** `eval` micro-promedia P/R/F1 por campo y calcula
   exactitudes escalares con reglas explícitas en el docstring del módulo. La
   evidencia se comprueba contra `description`/`description_clean` solo si el
   gold la incluye; si no, el informe declara `evidence_check="structural"` (o
   `partial`), deja `evidence_valid_rate` y `hallucination_rate` en `null`, los
   lista en `unverified_metrics` y **falla** si sus umbrales están activos
   (F-05). Las predicciones ausentes cuentan como inválidas y sin valores.
   Cualquier clave de umbral desconocida o métrica no calculada **falla**, no
   pasa en silencio.
9. **Coste.** El coste unitario se calcula con tokens medidos o estimados
   (`ceil(chars/4)`), precios por millón y `usd_per_eur=1.08`; el máximo de
   descripciones es `min(pending, floor(min(cap_run, cap_mes - gasto_mes) /
   coste_unitario))`. El motivo distingue `run_cap`, `month_cap`,
   `month_cap_exhausted` y `cost_zero`. `model_key` acepta los endpoints
   oficiales de Llama (`databricks-meta-llama-3-3-70b-instruct` →
   `llama-3.3-70b` y `...-3-1-8b-instruct` → `llama-3.1-8b`), así que
   `contract --check` sigue funcionando si T-02 elige Llama (F-04).
10. **Convergencia y docs.** `convergence --check` valida estructura (14 filas,
    columnas Comando, Estado y Evidencia, estados permitidos, sin duplicados) y
    `--require-green` se reserva para el cierre. `docs --check` usa
    `docs/RUNBOOK.md`, que es la ruta real del repositorio, y marca los ausentes
    con `[NO VERIFICADO]`.
11. **Sin dependencias nuevas.** Solo biblioteca estándar; `pytest` únicamente
    en tests. No se usa `jsonschema`, `pydantic`, `openai` ni Spark en T-03.
12. **JSON estricto.** `loads_strict` rechaza claves duplicadas y literales
    `NaN`/`Infinity`; `validate_schema` exige números finitos (F-09/F-10).
13. **Salario mencionado.** `mentioned=true` exige un importe numérico
    parseable en `raw` o `min`/`max`; "Competitive salary" se abstiene con
    `mentioned=false` y motivo. `mentioned=false` con importe es un error
    (F-11).
14. **Metadatos como datos.** `title`, `company` y `source` se limpian,
    truncan y escapan dentro de `<job_metadata>`; el prompt declara que son
    datos, nunca instrucciones (F-17).

## Límites y `[NO VERIFICADO]`

- **Llamada real al modelo:** no se hace en T-03. La interfaz será inyectable en
  T-04; aquí solo se construye el prompt y se valida una salida.
- **Nombres propios en la salida:** `[NO VERIFICADO]`. No hay detección fiable;
  el contrato no tiene campo de nombres de contacto.
- **Teléfonos con formatos exóticos:** se detectan formatos internacionales con
  `+`, grupos 3-3-3 y 9 dígitos contiguos; un número con separadores de miles
  atípicos podría escapar. Es una limitación documentada, no una garantía.
- **Umbrales:** provisionales hasta T-02; `thresholds_v1.json` puede cambiar de
  valores sin cambiar de claves.
- **`metrics --last`:** stub honesto que devuelve 3 y remite a T-09.
- **`docs --check`:** devuelve 1 mientras falte `docs/ai/governance.md` (T-13).
- **Modelo:** `gpt-oss-20b` es el primario del plan; si T-02 elige otro, se
  actualiza `contract.MODEL` y se re-ejecuta `contract --check`.
