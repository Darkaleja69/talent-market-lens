# T-09 — Muestra determinista de revisión humana

> Generada desde `ops.ai_extraction_runs` (run `178250095234395`) y las
> tablas silver de ese run con `metrics.build_review_sample` (semilla
> `ai-review-v1`, tamaño por defecto 12; en el lote pequeño de T-08 solo
> había 6 descripciones `ok`, de ahí 6 ofertas). El muestreo ordena por
> `sha256(seed|source_scraper|job_id|description_hash)`, elige una oferta
> por descripción y sanea email/teléfono con `validate.redact_pii`. La
> detección fiable de nombres propios queda `[NO VERIFICADO]` y se cubre
> con esta revisión humana.

- `run_id`: `178250095234395`
- `status`: `degraded`
- `version_id`: `fc9f1338c5387b36`
- `cost_estimate_eur`: `0.06272083333333332`
- `input_tokens` / `output_tokens`: `95385` / `13364`
- `sample_review_count` (run guardado): `0` (0 porque el run de T-08 usó el notebook previo a T-09; la muestra de abajo se calculó a partir de sus tablas silver y se escribirá en `ops.ai_review` en el siguiente run/T-12)
- ofertas en la muestra: **6**; filas valor/evidencia: **83**; PII detectada: 0


## Linkedin · job `4472736271`

| Campo | Item | Valor | Evidencia | Confianza |
|---|---|---|---|---|
| seniority |  | Senior | lead projects that span quarters, breaking down complex problems into milestones that can be validated iteratively. | high |
| years |  | min=7;max=None | at least seven (7) years | high |
| skills | Python | must | 90min Product Discovery/Implementation, a collaboration exercise with our Engineer (not Leetcode style, in Python) | high |
| skills | CI/CD | must | building and operating developer platforms, CI/CD systems | high |
| skills | AI | must | AI-powered developer tools | high |
| skills | APIs | unspecified | integrating third-party services (APIs, SaaS tools, external platforms) | medium |
| benefits | health_insurance | health_insurance | 25 days of leave + local holidays | low |
| benefits | paid_leave | paid_leave | 25 days of leave + local holidays | high |
| benefits | stock_options | stock_options | equity (RSUs) | high |
| contract.type |  | permanent | full-time employment only | high |
| contract.schedule |  | full_time | full-time employment only | high |
| ai_usage.uses |  | true | AI Adoption has grown to 90%+ employees | high |
| ai_usage.type |  | use | AI Adoption has grown to 90%+ employees | high |
| salary_mentioned |  | EUR/GBP/CHF 130.000 | EUR/GBP/CHF 130.000 | high |

## Linkedin · job `4469675873`

| Campo | Item | Valor | Evidencia | Confianza |
|---|---|---|---|---|
| seniority |  | Junior | (junior) Applicatiespecialist AI | high |
| years |  | min=2;max=None | minstens 2 jaar | high |
| education.level |  | vocational | MBO+ ICT | high |
| education.field |  | ICT | MBO+ ICT | high |
| skills | Java | must | Programmeervaardigheden (o.a. Java, Python) | high |
| skills | Python | must | Programmeervaardigheden (o.a. Java, Python) | high |
| skills | Agile | must | Kennis van en ervaring met Agile werken | high |
| benefits | health_insurance | health_insurance | goede pensioenvoorziening | low |
| benefits | paid_leave | paid_leave | 25 vakantiedagen | high |
| benefits | meal_vouchers | meal_vouchers | fiscaal aantrekkelijk keuzeplan | low |
| benefits | relocation | relocation | volledige reiskostenvergoeding | low |
| benefits | remote_allowance | remote_allowance | thuiswerkvergoeding | high |
| languages | Dutch | native | Goede beheersing van Nederlands | high |
| languages | English | fluent | Goede beheersing van Nederlands en Engels | high |
| contract.type |  | permanent | 38 uur | high |
| contract.schedule |  | full_time | 38 uur | high |
| ai_usage.uses |  | true | AI-oplossingen | high |
| ai_usage.type |  | build | AI-oplossingen | high |
| salary_mentioned |  | € 3.505 tot € 5.066 | € 3.505 tot € 5.066 | high |

## Linkedin · job `4481546889`

| Campo | Item | Valor | Evidencia | Confianza |
|---|---|---|---|---|
| seniority |  | Junior | 1–3 jaar | medium |
| years |  | min=0;max=3 | 0–3 jaar | high |
| education.level |  | bachelor | WO | high |
| skills | Python | must | Python | high |
| skills | TypeScript | must | TypeScript | high |
| skills | generatieve AI | must | generatieve AI | high |
| skills | LLM's | must | LLM's | high |
| skills | API-integraties | must | API-integraties | high |
| contract.type |  | permanent | Fulltime | high |
| contract.schedule |  | full_time | Fulltime | high |
| ai_usage.uses |  | true | AI-oplossingen bouwen | high |
| ai_usage.type |  | build | AI-oplossingen bouwen | high |
| salary_mentioned |  | €3.000–€4.200 | €3.000–€4.200 | high |

## Linkedin · job `4471583568`

| Campo | Item | Valor | Evidencia | Confianza |
|---|---|---|---|---|
| seniority |  | Senior | Senior or Staff | high |
| years |  | min=7;max=None | 7+ years | high |
| skills | Python | unspecified | AI-powered developer tools | low |
| skills | AI | must | AI-driven developer tooling | high |
| skills | CI/CD | must | CI/CD systems | high |
| benefits | health_insurance | health_insurance | Equity in the form of RSUs | low |
| benefits | paid_leave | paid_leave | 25 days of annual leave | high |
| benefits | remote_allowance | remote_allowance | Remote work options available | high |
| contract.type |  | permanent | Full-time employment | high |
| contract.schedule |  | full_time | Full-time employment | high |
| ai_usage.uses |  | true | AI-powered developer tools | high |
| ai_usage.type |  | build | AI-powered developer tools | high |
| salary_mentioned |  | €130,000 / £130,000 / CHF 130,000 | €130,000 | high |

## Linkedin · job `4444893345`

| Campo | Item | Valor | Evidencia | Confianza |
|---|---|---|---|---|
| seniority |  | Intern | Afstudeerstage | high |
| education.level |  | bachelor | afstudeerder | medium |
| skills | geodata | must | geodata | high |
| skills | AI | must | AI | high |
| contract.type |  | internship | Afstudeerstage | high |
| contract.schedule |  | full_time | Afstudeerstage | high |
| ai_usage.uses |  | true | AI-technieken | high |
| ai_usage.type |  | build | AI-technieken | high |

## Linkedin · job `4474681856`

| Campo | Item | Valor | Evidencia | Confianza |
|---|---|---|---|---|
| seniority |  | Junior | Junior Analytic Consultant, der uns in Root bei der Beratung und Betreuung unserer Retail-Kunden unterstützt.​ IHRE | high |
| education.level |  | bachelor | Bachelorstudium | high |
| education.field |  | Wirtschafts- oder Sozialwissenschaften | Bachelorstudium | high |
| skills | Excel | must | spielerisch mit Excel | high |
| skills | Power Point | must | spielerisch mit Excel und Power Point | high |
| benefits | flexible_hours | flexible_hours | flexible Arbeitszeiten | high |
| benefits | health_insurance | health_insurance | Employee-Assistance-Program (EAP) | high |
| benefits | meal_vouchers | meal_vouchers | Volunteer time off | low |
| benefits | remote_allowance | remote_allowance | hybrides Arbeiten | high |
| languages | German | native | fließende Deutschkenntnisse | high |
| languages | English | intermediate | gute Englischkenntnisse | high |
| contract.type |  | permanent | unbefristeten Einstieg | high |
| contract.schedule |  | full_time | unbefristeten Einstieg | high |
| ai_usage.uses |  | true | NIQ may utilize artificial intelligence (AI) tools | high |
| ai_usage.type |  | use | NIQ may utilize artificial intelligence (AI) tools | high |
| salary_mentioned |  | 73.100 CHF und 90.900 CHF | 73.100 CHF und 90.900 CHF | high |
