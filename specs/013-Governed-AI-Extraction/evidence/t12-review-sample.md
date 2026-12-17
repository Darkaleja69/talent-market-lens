# T-12 — Muestra determinista de revisión humana (run de producción)

> Generada desde las filas reales de `ops.ai_review` del run `488862236403509` (equivalentes a `gold.v_ai_review_sample`) con el muestreo determinista de `metrics.build_review_sample` (semilla `ai-review-v1`, tamaño por defecto 12; orden por `sha256(seed|source_scraper|job_id|description_hash)`, una oferta por descripción `ok`). La muestra real completa está en `ops.ai_review` / vista `gold.v_ai_review_sample` (180 filas); este fichero es la copia saneada para revisión humana. `validate.redact_pii` limpia emails/teléfonos; la detección fiable de nombres propios queda `[NO VERIFICADO]` y se cubre con esta revisión humana.

- `run_id`: `488862236403509`
- `status`: `degraded`
- `version_id`: `fc9f1338c5387b36`
- `cost_estimate_eur`: `0.20031805555555554`
- `input_tokens` / `output_tokens`: `317700` / `38329`
- `sample_review_count` (run guardado): `12`
- ofertas en la muestra: **12** (rango 10–20); filas valor/evidencia/confianza: **180**; PII detectada en columnas de contenido: **0**
- `review_status`: `pending` en las 180 filas; `review_notes` y `reviewed_at` son `null` (revisión humana pendiente)
- filas con `value`, `evidence` y `confidence` no nulos: **175/180**; las 5 restantes son `contract.schedule` con valor `full_time` (default de contrato T-02b) y `confidence=low` sin evidencia
- PII (`validate.find_pii`) en `value`/`evidence`/`item`/`confidence`/`field`/`review_notes`: **0**; los hashes `sample_key`/`review_id` (hex SHA-256, no son PII) pueden activar el regex de teléfono por coincidencia de 9 dígitos (falsos positivos, no se muestran)

## Linkedin · job `4492584371`

| Campo | Item | Valor | Evidencia | Confianza |
|---|---|---|---|---|
| years |  | min=3;max=5 | 3–5 years | high |
| education.level |  | bachelor | a quantitative discipline | medium |
| education.field |  | quantitative discipline | a quantitative discipline | medium |
| skills | Power BI | must | Power BI | high |
| skills | SQL | must | SQL | high |
| skills | Power Query | must | Power Query | high |
| skills | DAX | must | DAX | high |
| skills | SAP SuccessFactors | must | SAP SuccessFactors | high |
| languages | English | native | Professional working proficiency in English is a MUST | high |
| languages | Spanish | Spanish | Spanish is a PLUS | medium |
| contract.schedule |  | full_time | — (default de contrato, sin evidencia) | low |

## Linkedin · job `4491092929`

| Campo | Item | Valor | Evidencia | Confianza |
|---|---|---|---|---|
| seniority |  | Senior | aligned capability lead to scope and prioritize what gets built, and work across scientific, product, and engineering | medium |
| years |  | min=8;max=None | 8+ years | high |
| education.level |  | bachelor | Bachelor’s degree | high |
| skills | Python | must | Proficiency in Python | high |
| skills | AWS | must | AWS: S3 | high |
| skills | GCP | must | GCP: Cloud Storage | high |
| skills | Terraform | unspecified | Terraform, Ansible, CloudFormation, Helm) and CI/CD (e.g., GitHub Actions) AWS: S3 (including storage classes and | medium |
| skills | Java | unspecified | Proficiency in Python, Typescript, Java | medium |
| benefits | health_insurance | health_insurance | medical, prescription drug, dental and vision coverage | high |
| benefits | pension | pension | 401(k) plan with Pfizer Matching Contributions | high |
| benefits | paid_leave | paid_leave | paid caregiver/parental and medical leave | high |
| languages | English | fluent | Fluent in English | high |
| contract.schedule |  | full_time | permanent work authorization | low |
| salary_mentioned |  | $162,900.00 to $271,500.00 | $162,900.00 | high |

## Linkedin · job `4491920944`

| Campo | Item | Valor | Evidencia | Confianza |
|---|---|---|---|---|
| seniority |  | Junior | strong graduates | medium |
| years |  | min=2;max=None | 2+ years | medium |
| education.level |  | bachelor | computer science | medium |
| education.field |  | computer science | computer science | medium |
| skills | Python | must | Write Python | high |
| skills | LLM | must | building with LLMs | high |
| skills | LangChain | nice | LangChain | low |
| skills | LlamaIndex | nice | LlamaIndex | low |
| skills | OpenAI SDK | nice | OpenAI SDK | low |
| skills | Anthropic SDK | nice | Anthropic SDK | low |
| skills | AWS | nice | AWS | low |
| skills | Azure | nice | Azure | low |
| skills | GCP | nice | GCP | low |
| benefits | health_insurance | health_insurance | healthcare | high |
| benefits | pension | pension | pension | high |
| languages | English | fluent | fluent in English | high |
| contract.schedule |  | full_time | Hybrid working | low |
| ai_usage.uses |  | true | building with LLMs | high |
| ai_usage.type |  | build | building with LLMs | high |

## Linkedin · job `4490880091`

| Campo | Item | Valor | Evidencia | Confianza |
|---|---|---|---|---|
| seniority |  | Senior | Senior .NET Developer | high |
| years |  | min=5;max=None | Minimaal 5 jaar ervaring | high |
| education.level |  | vocational | HBO werk- en denkniveau | high |
| skills | C# | must | C# | high |
| skills | .NET | must | .NET 6 (Core) | high |
| skills | ASP.NET | must | ASP.NET MVC | high |
| skills | Web API's | must | Web API's | high |
| skills | Angular | nice | Angular | medium |
| skills | AI | must | AI-first | high |
| skills | Azure | must | Azure Cognitive Services | high |
| skills | ML.NET | must | ML.NET | high |
| skills | Python | must | Python | high |
| skills | Git | must | Git | high |
| skills | Azure DevOps | must | Azure DevOps | high |
| skills | CI/CD | must | CI/CD | high |
| skills | Automated Testing | must | Automated Testing | high |
| benefits | pension | pension | Pensioenregeling | high |
| benefits | relocation | relocation | Reiskostenvergoeding | low |
| benefits | flexible_hours | flexible_hours | Flexibele werktijden | high |
| benefits | meal_vouchers | meal_vouchers | Keuze uit verschillende hardware | low |
| benefits | training_budget | training_budget | Een ruim opleidings- en ontwikkelbudget | high |
| languages | Dutch | native | Ben jij een ervaren .NET Developer | high |
| languages | English | English | AI-first | low |
| contract.type |  | permanent | Hybride werken | medium |
| contract.schedule |  | full_time | Hybride werken | medium |
| ai_usage.uses |  | true | AI-first | high |
| ai_usage.type |  | build | AI-first | high |
| salary_mentioned |  | €6.500 bruto per maand | €6.500 bruto per maand | high |

## Linkedin · job `4491906508`

| Campo | Item | Valor | Evidencia | Confianza |
|---|---|---|---|---|
| years |  | min=4;max=6 | 4 – 6 years | high |
| education.level |  | bachelor | Bachelor's degree | high |
| skills | eLIMS | must | eLIMS system | high |
| skills | LIMS | must | LIMS and Quality system | high |
| skills | iLABS | must | iLABS | high |
| skills | cGMPs | must | cGMPs | high |
| skills | TruVault | unspecified | TruVault | medium |
| skills | COMET | unspecified | COMET | medium |
| skills | Confluence | unspecified | Confluence | medium |
| skills | q-Test | unspecified | q-Test | medium |
| languages | English | English | English | high |
| contract.type |  | temporary | temporary contract | high |
| contract.schedule |  | full_time | temporary contract | high |

## Linkedin · job `4492018226`

| Campo | Item | Valor | Evidencia | Confianza |
|---|---|---|---|---|
| skills | Python | must | Python Developer | high |
| skills | Automation Anywhere | must | Automation Anywhere automations | high |
| skills | Microsoft Graph | must | Microsoft Graph | high |
| skills | SAP | must | SAP | high |
| skills | AWS | must | microservices on AWS | high |
| languages | Python | Python | Python Developer | high |
| contract.schedule |  | full_time | Possible Relocation to Ireland | low |

## Linkedin · job `4489314438`

| Campo | Item | Valor | Evidencia | Confianza |
|---|---|---|---|---|
| seniority |  | Junior | 2 to 3 years | medium |
| years |  | min=2;max=3 | 2 to 3 years | high |
| education.level |  | master | Bachelor’s or Master’s | high |
| education.field |  | quantitative finance or economics | Bachelor’s or Master’s | high |
| certifications | CFA | CFA | working towards CFA | medium |
| certifications | CAIA | CAIA | CAIA certification / A must: 2 to 3 years’ professional experience in data science after graduation within a marketing- | medium |
| skills | Python | must | Skilled with Python | high |
| skills | SQL | must | SQL, Big Data technologies / Analytical personality with the ability to take a holistic view of both the details and | high |
| skills | Big Data technologies | must | Big Data technologies / Analytical personality with the ability to take a holistic view of both the details and the | high |
| skills | AI-assisted tools | must | Interested in using AI-assisted tools | high |
| languages | German | German | German and English | high |
| languages | English | English | German and English | high |
| contract.schedule |  | full_time | — (default de contrato, sin evidencia) | low |
| ai_usage.uses |  | true | AI-assisted tools | high |
| ai_usage.type |  | use | AI-assisted tools | high |

## Linkedin · job `4492478747`

| Campo | Item | Valor | Evidencia | Confianza |
|---|---|---|---|---|
| skills | Python | must | experience using Python | high |
| skills | Microsoft 365 | must | Build agents in Microsoft 365 | high |
| skills | GCP | must | Google Cloud and Anthropic, design agents that are safe to rely on, and help teams adopt them. YOUR TASKS You will join | high |
| skills | Anthropic | must | Anthropic, design agents that are safe to rely on, and help teams adopt them. YOUR TASKS You will join a growing AI | high |
| skills | APIs | must | APIs and system integration, and experience with Microsoft 365 and Copilot Studio, Google Cloud agent tooling, or | high |
| benefits | health_insurance | health_insurance | 25% employee discount on all Hunkemöller products | low |
| benefits | paid_leave | paid_leave | 25 days of annual leave | high |
| benefits | meal_vouchers | meal_vouchers | Travel allowance to support commuting costs | low |
| benefits | training_budget | training_budget | Access to the Hunkemöller Academy for professional development | high |
| languages | English | native | Written and verbal English communication skills | high |
| contract.type |  | permanent | hybrid work model | medium |
| contract.schedule |  | full_time | hybrid work model | medium |
| ai_usage.uses |  | true | build and run AI agents | high |
| ai_usage.type |  | build | build and run AI agents | high |

## Linkedin · job `4490692383`

| Campo | Item | Valor | Evidencia | Confianza |
|---|---|---|---|---|
| years |  | min=3;max=6 | 3 to 6 years | high |
| education.level |  | bachelor | degree in business administration | high |
| education.field |  | business administration | degree in business administration | high |
| skills | Excel | must | highly proficient in Excel | high |
| skills | PowerPoint | must | advanced PowerPoint skills | high |
| skills | AI-powered tools | must | modern AI-powered tools | high |
| skills | Power BI | nice | Experience with Power BI | medium |
| benefits | health_insurance | health_insurance | social benefits | low |
| benefits | pension | pension | pension solution | low |
| benefits | meal_vouchers | meal_vouchers | subsidized prices | low |
| benefits | other | other | mobility contribution | low |
| languages | English | fluent | communicate confidently in English | high |
| languages | German | fluent | communicate confidently in English and German | high |
| contract.type |  | permanent | part-time | high |
| contract.schedule |  | part_time | part-time | high |
| ai_usage.uses |  | true | modern AI-powered tools | high |
| ai_usage.type |  | use | modern AI-powered tools | high |

## Linkedin · job `4490108978`

| Campo | Item | Valor | Evidencia | Confianza |
|---|---|---|---|---|
| years |  | min=4;max=None | 4+ years | high |
| skills | Python | must | Python Programmer | high |
| skills | PySpark | nice | Pyspark experience preferred | medium |
| skills | Pandas | nice | Pandas experienced also considered | medium |
| skills | Tibco Spotfire | must | Tibco Spotfire or equivalent data visualization tools | high |
| skills | Databricks | nice | Databricks experience preferred | medium |
| benefits | health_insurance | health_insurance | health insurance offerings | high |
| benefits | pension | pension | retirement planning offerings | high |
| benefits | flexible_hours | flexible_hours | work life balance opportunities | medium |
| benefits | meal_vouchers | meal_vouchers | subsidized travel passes | low |
| benefits | gym | gym | discounted gym memberships | low |
| contract.schedule |  | full_time | — (default de contrato, sin evidencia) | low |

## Linkedin · job `4489730652`

| Campo | Item | Valor | Evidencia | Confianza |
|---|---|---|---|---|
| years |  | min=0;max=None | proven experience | medium |
| education.level |  | bachelor | Bachelor's Degree | high |
| skills | Machine Learning | must | machine learning engineer | high |
| skills | Deep Learning | unspecified | Deep Learning | medium |
| skills | Generative AI | unspecified | Generative AI | medium |
| skills | Large Language Models | unspecified | LLM's APIs | medium |
| skills | DevOps | unspecified | DevOps | medium |
| skills | MLOps | unspecified | MLOps | medium |
| skills | TensorFlow | unspecified | TensorFlow | medium |
| skills | PyTorch | unspecified | PyTorch | medium |
| languages | Python | Python | Python | high |
| languages | C++ | C++ | C++ | medium |
| languages | Java | Java | Java | medium |
| languages | R | R | R | medium |
| languages | SQL | SQL | SQL | medium |
| contract.schedule |  | full_time | — (default de contrato, sin evidencia) | low |
| ai_usage.uses |  | true | artificial intelligence and machine learning | high |
| ai_usage.type |  | build | artificial intelligence and machine learning | high |

## Linkedin · job `4490907515`

| Campo | Item | Valor | Evidencia | Confianza |
|---|---|---|---|---|
| skills | AI | must | AI Solution Development | high |
| skills | Cloud Computing | must | Cloud Engineering | high |
| skills | AWS | must | AWS cloud services | high |
| skills | DevOps | must | DevOps and CI/CD practices | high |
| benefits | pension | pension | pension contribution | high |
| benefits | health_insurance | health_insurance | family health insurance | high |
| benefits | meal_vouchers | meal_vouchers | great benefits package | low |
| benefits | gym | gym | access to BMS Cruiserath on-site gym | high |
| benefits | paid_leave | paid_leave | 27 days annual leave | high |
| contract.schedule |  | full_time | — (default de contrato, sin evidencia) | low |
| ai_usage.uses |  | true | AI Solution Development | high |
| ai_usage.type |  | build | AI Solution Development | high |
