# T-02 — Guía de etiquetado del gold set

> Guía para etiquetar las 150 ofertas del gold set (90 `dev`, 60 `test`). El
> objetivo es que dos pasadas produzcan el mismo resultado y que cada valor tenga
> evidencia. No se etiqueta mirando la salida del modelo: primero el texto, luego
> la etiqueta. Las pre-etiquetas de LinkedIn (`skills`, `benefits`,
> `experience_level`) son pistas, no verdad.

## Flujo

1. Lee `title` + `description_clean` completos. No uses la empresa para inferir
   el rol.
2. Rellena `expected` con el contrato v1. Si un campo no se puede afirmar, usa
   `null`/`unknown` y escribe el motivo en `r`.
3. Toda evidencia es una cita exacta de la descripción, ≤120 caracteres, sin
   puntos suspensivos ni paráfrasis. Si la cita contiene un email o un teléfono,
   elige otra o descarta el valor.
4. Etiqueta primero `dev`; `test` se etiqueta al final y no se usa para elegir
   prompt/modelo.
5. Revisa una segunda pasada el 20 % de las ofertas (18 de 90) para detectar
   inconsistencias. Si hay duda, abstente antes que inventar.

## Contrato de salida

```json
{
  "sample_id": "linkedin-123",
  "split": "dev",
  "description_clean": "<texto completo de la oferta>",
  "expected": {
    "seniority": {"v": "Senior", "c": "high", "e": "Senior Data Engineer", "r": null},
    "years": {"min": 5, "max": null, "c": "high", "e": "5+ years of experience", "r": null},
    "education": {"level": "bachelor", "field": "Computer Science", "c": "high", "e": "bachelor's degree in Computer Science", "r": null},
    "certifications": [],
    "languages": [{"name": "English", "level": "C1", "c": "high", "e": "English (C1)"}],
    "skills": [{"name": "Python", "must": true, "c": "high", "e": "Python is required"}],
    "benefits": [],
    "contract": {"type": "permanent", "schedule": "full_time", "c": "high", "e": "permanent full-time contract"},
    "ai_usage": {"uses": true, "type": "build", "c": "high", "e": "build LLM-based extraction pipelines"},
    "salary_mentioned": {"mentioned": true, "raw": "50,000 - 65,000 EUR per year", "min": 50000, "max": 65000, "currency": "EUR", "period": "YEAR", "c": "high", "e": "Salary: 50,000 - 65,000 EUR per year"}
  }
}
```

## Campo a campo

### Seniority

| Señal | Valor |
|---|---|
| `Intern`, `Prácticas`, `Trainee` | `Intern` |
| `Junior`, `Graduate`, `Entry` | `Junior` |
| `Mid-Senior`, `Intermedio`, `Associate` | `Mid-Senior` |
| `Senior` | `Senior` |
| `Lead`, `Staff`, `Principal` | `Senior` (no hay `Lead` en el enum) |
| `Head`, `Director`, `VP`, `C-level` | `Executive` |
| Sin señal en el texto de la descripción | `Unknown` + `r="not stated in description"` |

Los años por sí solos **no** deciden el seniority: "5+ years" en un título
`Data Engineer` no lo convierte en `Senior`; usa el título y el contexto para
elegir el valor. Pero **la evidencia debe ser una cita exacta de
`description_clean`**: el título puede informar el valor, no justificarlo. Si el
seniority solo aparece en el título y no hay cita en la descripción, la etiqueta
se abstiene con `Unknown` y `r="not stated in description"`. No se usa el título
ni la metadata como evidencia.

### Years

- "5+ years" / "at least 5 years" → `min=5`, `max=null`.
- "3-5 years" / "entre 3 y 5 años" → `min=3`, `max=5`.
- "2 years of experience in X" → `min=2`, `max=null`.
- Sin mención de años → `min=null`, `max=null`, `r="not stated"`.
- No infieras años por el seniority.

### Education

- `bachelor` ← `grado`, `licenciatura`, `bachelor's`, `BSc`, `BA`.
- `master` ← `máster`, `master's`, `MSc`, `MBA`.
- `phd` ← `doctorado`, `PhD`, `doctorate`.
- `vocational` ← `FP`, `formación profesional`, `grado superior`.
- `high_school` ← `bachillerato`, `high school`, `ESO`.
- `none` solo si el texto dice explícitamente que no se requiere titulación.
- Si no se menciona titulación → `unknown`, `r="not stated"`.
- `field` en inglés y sin inventar: "Computer Science", "Data Engineering",
  "Mathematics"; si el texto es ambiguo, `null`.

### Certifications

- Incluye certificaciones nombradas, aunque sean "deseables".
- `name` canónico si lo conoces (`AWS Certified Data Engineer`, `Azure Data
  Engineer Associate`, `Power BI Data Analyst`); si no, el nombre crudo.
- No conviertas un curso genérico en certificación.
- La evidencia debe contener el nombre o una variante inequívoca.

### Languages

- `English C1` → `English`, `C1`.
- `Fluent in English` → `English`, `fluent`.
- `Native Spanish` → `Spanish`, `native`.
- `Spanish is a plus` → `Spanish`, `unknown`, `c="low"`. El nivel `unknown` ya
  expresa la abstención; los items de array **no llevan `r`**.
- `Intermediate English` → `English`, `intermediate`.
- No inventes niveles: si solo dice "English", usa `unknown`; no añadas `r` en
  un item de array.

### Skills

- Extrae skills técnicas y de datos que el puesto pida o use. Incluye
  herramientas, lenguajes, plataformas y métodos concretos.
- `must=true` si el texto lo presenta como requisito ("required", "must have",
  "imprescindible", "necesario", "you will use daily").
- `must=false` si es "nice to have", "deseable", "plus", "valorable",
  "experiencia previa valorable".
- `must=null` si no se puede afirmar (aparece en una lista sin contexto).
- Canoniza con el catálogo del proyecto (`Python`, `SQL`, `Spark`, `dbt`,
  `Azure Databricks`, `Delta Lake`, `Airflow`, `Power BI`, `Machine Learning`,
  `LLM`, `RAG`, `Docker`, `Kubernetes`, `Terraform`, `AWS`, `Azure`, `GCP`...).
- Si la skill no está en el catálogo, usa el nombre crudo. `canonical` es un
  campo interno del normalizador: **no lo escribas en `expected`**.
- No extraigas "Data Quality" como skill si solo es una responsabilidad vaga;
  sí `Data Quality` si se nombra como práctica/herramienta.
- No extraigas "comunicación", "trabajo en equipo" ni soft skills como skills
  técnicas; quedan fuera del catálogo v1.
- Evidencia: la frase que contiene la skill y el contexto de obligatoriedad.

### Benefits

- `health_insurance` ← `seguro médico`, `health insurance`, `sanitas`, `adelanto`.
- `pension` ← `plan de pensiones`, `pension plan`.
- `stock_options` ← `acciones`, `stock options`, `equity`.
- `training_budget` ← `presupuesto de formación`, `training budget`,
  `certificaciones pagadas`.
- `flexible_hours` ← `horario flexible`, `flexible hours`.
- `remote_allowance` ← `ayuda de teletrabajo`, `home office allowance`,
  `compensación remota`. **No** es lo mismo que "remote-friendly".
- `relocation` ← `relocation`, `ayuda de mudanza`.
- `paid_leave` ← `vacaciones`, `días libres`, `paid time off`.
- `gym` ← `gimnasio`, `gympass`, `wellhub`.
- `meal_vouchers` ← `ticket restaurante`, `meal vouchers`.
- `other` para beneficios claros que no encajan.
- No extraigas la modalidad de trabajo (remoto/híbrido/presencial) como
  beneficio; ya está en `work_mode`.

### Contract

- `permanent` ← `indefinido`, `permanent`, `contrato fijo`.
- `temporary` ← `temporal`, `6 months`, `contrato de duración determinada`.
- `freelance` ← `freelance`, `autónomo`, `contractor`.
- `internship` ← `prácticas`, `internship`, `beca`.
- `full_time` ← `jornada completa`, `full-time`, `40 hours`.
- `part_time` ← `media jornada`, `part-time`, `20 hours`.
- `reduced` ← `jornada reducida`.
- Si no se dice → `unknown`.

### AI usage

- `uses=true`, `type=build` si el puesto construye/entrena/despliega modelos,
  pipelines de IA, RAG, agentes o evaluación de modelos.
- `uses=true`, `type=use` si el puesto usa herramientas de IA/LLM para su trabajo
  (por ejemplo, automatizar informes con Copilot) sin construirlas.
- `uses=true`, `type=govern` si el puesto gobierna, audita o asegura IA.
- `uses=false`, `type=none` si el texto dice explícitamente que no hay IA.
- Si no se menciona la IA: `uses=null`, `type="unknown"`, `e=null`,
  `r="not mentioned"`. No infieras por la empresa.
- `uses=false` solo se usa con `type="none"` (ausencia explícita de IA). Nota
  de compatibilidad: `uses=false` con `type="unknown"` se normaliza a
  `uses=null` en `normalize.py` para tratarlo como abstención.
- Una mención genérica a "AI" en la descripción de la empresa no basta; busca
  responsabilidades o requisitos del rol.

### Salary mentioned

- `mentioned=true` solo si hay una cifra o rango concreto.
- "50,000 - 65,000 EUR per year" → min 50000, max 65000, EUR, YEAR.
- "40k" → 40000, max null, EUR, YEAR (si el contexto es anual).
- "30 €/hora" → 30, null, EUR, HOUR.
- "2.500 €/mes" → 2500, null, EUR, MONTH.
- "Competitive salary" / "salario según valía" → `mentioned=false`,
  `r="no amount"`. No inventes una cifra.
- No sustituyas el salario estructurado; este campo solo recoge lo que dice el
  texto.

## Abstención y confianza

- `c="high"` si el texto lo dice de forma explícita y sin ambigüedad.
- `c="medium"` si se deduce del contexto con una frase clara.
- `c="low"` si es ambiguo; si el campo es importante, abstente.
- `null`/`unknown` de los **seis bloques de nivel superior** siempre lleva `r`
  con el motivo: `not stated`, `ambiguous`, `no amount`,
  `not stated in description`, `company description only`.
- Los **items de array** (`certifications`, `languages`, `skills`, `benefits`)
  **no llevan `r`**; su abstención se expresa con `unknown`/`null` o dejando el
  array vacío. `canonical` es interno del normalizador y tampoco va en
  `expected`.
- Nunca inventes un valor para "completar" la oferta.

## PII

- No extraigas emails, teléfonos ni nombres de contacto.
- Si la evidencia contiene un email/teléfono, elige otra cita o descarta el
  valor. La detección fiable de nombres propios no está implementada
  (`[NO VERIFICADO]`).
- La copia local del gold set puede contener teléfonos/emails de reclutadores;
  **no se versiona**. No los copies a la etiqueta ni a la evidencia.
- La redacción automática de teléfonos se retiró del muestreo porque corrompía
  salarios (`CHF110,[PHONE],000`); solo se redactan emails y URLs. El prompt y
  el validador rechazan emails/teléfonos en la **salida**, no en la entrada.

## Registro

- Un JSONL por split: `t02-labels-dev.jsonl` y `t02-labels-test.jsonl`, con
  `sample_id`, `split`, `description_clean`, `expected` y
  `labeler`/`labeled_at` opcionales. **La descripción es obligatoria**: sin ella
  `eval` no puede medir evidencia/alucinación y falla o las marca
  `[NO VERIFICADO]`.
- No se versionan las descripciones completas en el repositorio; el manifiesto
  (`t02-goldset.jsonl`) solo lleva IDs, hash, split y estrato.
- Al terminar, ejecuta `cli.py eval --gold <labels> --predictions <pred> --split
  test --thresholds thresholds_v1.json` y guarda el informe.
