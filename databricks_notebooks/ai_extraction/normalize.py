"""Normalization rules for extraction contract v1.

Canonical values are English; evidence keeps the source language. The skill
catalogue is the one already curated by ``Enrich_Job_Offers_Dataframes`` (plus
``_EXTRA_SKILLS``); when PySpark is not installed this module falls back to a
static subset of the same vocabulary, so the pure tests run without Spark.
"""
from __future__ import annotations

import re
import unicodedata

SENIORITY_VALUES = (
    "Intern", "Junior", "Mid-Senior", "Senior", "Executive", "Unknown",
)
EDUCATION_LEVEL_VALUES = (
    "none", "high_school", "vocational", "bachelor", "master", "phd", "unknown",
)
LANGUAGE_LEVEL_VALUES = (
    "A1", "A2", "B1", "B2", "C1", "C2",
    "native", "fluent", "intermediate", "basic", "unknown",
)
BENEFIT_VALUES = (
    "health_insurance", "pension", "stock_options", "training_budget",
    "flexible_hours", "remote_allowance", "relocation", "paid_leave", "gym",
    "meal_vouchers", "other",
)
CONTRACT_TYPE_VALUES = ("permanent", "temporary", "freelance", "internship", "unknown")
CONTRACT_SCHEDULE_VALUES = ("full_time", "part_time", "reduced", "unknown")
# Contract rule (T-02b, 2026-12-15): absent schedule evidence defaults to full_time.
DEFAULT_CONTRACT_SCHEDULE = "full_time"
AI_USAGE_TYPE_VALUES = ("build", "use", "govern", "none", "unknown")
SALARY_PERIOD_VALUES = ("YEAR", "MONTH", "WEEK", "DAY", "HOUR", "unknown")
CONFIDENCE_VALUES = ("high", "medium", "low")
CONFIDENCE_RANK = {"high": 3, "medium": 2, "low": 1}

# --- Skill catalogue -------------------------------------------------------

_FALLBACK_SKILLS = [
    "Python", "SQL", "Power BI", "PowerBI", "Azure", "ETL", "Machine Learning",
    "Tableau", "AWS", "Excel", "Databricks", "GCP", "Google Cloud", "Spark",
    "Snowflake", "dbt", "Pandas", "R", "Git", "Airflow", "BigQuery", "Redshift",
    "Docker", "Kubernetes", "Terraform", "Scala", "Java", "Deep Learning",
    "Linux", "Hadoop", "Kafka", "Looker", "Power Query", "Power Automate",
    "DAX", "Matplotlib", "Scikit-learn", "Scikit learn", "TensorFlow",
    "PyTorch", "Jupyter", "SAS", "MATLAB", "NoSQL", "MongoDB", "PostgreSQL",
    "MySQL", "Oracle", "Data Factory", "SSIS", "SSRS", "Qlik", "MicroStrategy",
    "Alteryx", "Dataiku", "Fivetran", "Prefect", "Dagster",
    "Great Expectations", "MLflow", "Delta Lake", "PySpark", "NumPy", "Keras",
    "NLP", "Airbyte", "dbt Core", "Snowflake", "BigQuery", "Redshift",
    "Data Warehouse", "ETL/ELT", "Streaming", "ClickHouse", "Elasticsearch",
    "OpenAI", "LangChain", "RAG", "LLM", "GenAI", "Microsoft Fabric",
    "Statistics", "Forecasting", "Time Series", "A/B Testing",
    "Experimentation", "Data Modeling", "Data Governance", "Data Quality",
    "Data Lake", "Lakehouse", "Unity Catalog", "API", "REST", "GitHub",
    "GitLab", "Jenkins", "CI/CD", "SAP", "Salesforce", "Google Analytics",
    "Amplitude", "Mixpanel", "SharePoint", "Power Apps", "VBA", "SPSS",
    "Data Mining", "Data Visualization", "Dashboarding", "Statistical Analysis",
    "PowerPoint", "Fabric",
]
# Same canonical map as ``Enrich_Job_Offers_Dataframes.SKILLS_CANONIC``; the
# duplicated data keeps the pure fallback complete when PySpark is absent.
_FALLBACK_CANONIC = {
    "sql": "SQL", "etl": "ETL", "aws": "AWS", "gcp": "GCP", "dax": "DAX",
    "sas": "SAS", "ssis": "SSIS", "ssrs": "SSRS", "nosql": "NoSQL",
    "matlab": "MATLAB", "mongodb": "MongoDB", "postgresql": "PostgreSQL",
    "mysql": "MySQL", "bigquery": "BigQuery", "mlflow": "MLflow",
    "microstrategy": "MicroStrategy", "tensorflow": "TensorFlow",
    "pytorch": "PyTorch", "power bi": "Power BI", "powerbi": "Power BI",
    "google cloud": "GCP", "scikit learn": "Scikit-learn",
    "pyspark": "PySpark", "numpy": "NumPy", "keras": "Keras",
    "openai": "OpenAI", "langchain": "LangChain", "rag": "RAG",
    "llm": "LLM", "genai": "GenAI", "nlp": "NLP", "dbt core": "dbt",
    "etl/elt": "ETL/ELT", "data warehouse": "Data Warehouse",
    "machine learning": "Machine Learning", "deep learning": "Deep Learning",
    "airbyte": "Airbyte", "clickhouse": "ClickHouse",
    "elasticsearch": "Elasticsearch",
    "ml": "Machine Learning", "postgres": "PostgreSQL",
    "statistics": "Statistics", "forecasting": "Forecasting",
    "time series": "Time Series", "a/b testing": "A/B Testing",
    "experimentation": "Experimentation", "data modeling": "Data Modeling",
    "data governance": "Data Governance", "data quality": "Data Quality",
    "data lake": "Data Lake", "lakehouse": "Lakehouse",
    "unity catalog": "Unity Catalog", "api": "API", "rest": "REST",
    "github": "GitHub", "gitlab": "GitLab", "jenkins": "Jenkins",
    "ci/cd": "CI/CD", "sap": "SAP", "salesforce": "Salesforce",
    "google analytics": "Google Analytics", "amplitude": "Amplitude",
    "mixpanel": "Mixpanel", "sharepoint": "SharePoint",
    "power apps": "Power Apps", "vba": "VBA", "spss": "SPSS",
    "data mining": "Data Mining", "data visualization": "Data Visualization",
    "dashboarding": "Dashboarding", "statistical analysis": "Statistical Analysis",
    "powerpoint": "PowerPoint", "fabric": "Microsoft Fabric",
}
_EXTRA_SKILL_ALIASES = {
    "python3": "Python", "py": "Python", "apache spark": "Spark",
    "spark sql": "Spark", "ms excel": "Excel", "microsoft excel": "Excel",
    "microsoft sql server": "SQL", "ms sql server": "SQL",
    "power-bi": "Power BI", "scikit": "Scikit-learn", "sklearn": "Scikit-learn",
}


def _norm_key(value):
    """Lowercase, accent-free, whitespace-collapsed key for alias lookups."""
    text = unicodedata.normalize("NFKD", str(value or ""))
    text = "".join(char for char in text if not unicodedata.combining(char))
    return " ".join(text.lower().split())


def _load_skill_catalogue():
    try:  # The catalogue lives in the Spark module; import it only if possible.
        import Enrich_Job_Offers_Dataframes as enrich
    except Exception:  # pragma: no cover - no pyspark/path in a pure environment
        return list(_FALLBACK_SKILLS), dict(_FALLBACK_CANONIC)
    skills = list(getattr(enrich, "DATA_SKILLS_KEYWORDS", [])) + list(
        getattr(enrich, "_EXTRA_SKILLS", [])
    )
    canonic = dict(getattr(enrich, "SKILLS_CANONIC", {}))
    if not skills:  # pragma: no cover - defensive
        return list(_FALLBACK_SKILLS), dict(_FALLBACK_CANONIC)
    merged = dict(_FALLBACK_CANONIC)
    merged.update(canonic)
    return skills, merged


SKILL_KEYWORDS, _SKILL_CANONIC_RAW = _load_skill_catalogue()
SKILL_CANONICAL = {}
for _skill_name in SKILL_KEYWORDS:
    _key = _norm_key(_skill_name)
    SKILL_CANONICAL[_key] = _SKILL_CANONIC_RAW.get(_key, _skill_name)
for _alias, _canonical in _EXTRA_SKILL_ALIASES.items():
    SKILL_CANONICAL.setdefault(_alias, _canonical)

# --- Plain enums -----------------------------------------------------------

_SENIORITY_ALIASES = {
    "intern": "Intern", "becario": "Intern", "becaria": "Intern",
    "practicas": "Intern", "trainee": "Intern", "apprentice": "Intern",
    "junior": "Junior", "jr": "Junior", "entry level": "Junior",
    "entry": "Junior", "graduate": "Junior", "sin experiencia": "Junior",
    "mid-senior": "Mid-Senior", "mid senior": "Mid-Senior",
    "intermedio": "Mid-Senior", "associate": "Mid-Senior", "ssr": "Mid-Senior",
    "senior": "Senior", "sr": "Senior", "staff": "Senior",
    "principal": "Senior", "lead": "Senior",
    "executive": "Executive", "director": "Executive", "directora": "Executive",
    "head": "Executive", "head of": "Executive", "vp": "Executive",
    "chief": "Executive", "jefe": "Executive", "jefa": "Executive",
    "c-level": "Executive", "clevel": "Executive", "c level": "Executive",
    "unknown": "Unknown", "no corresponde": "Unknown", "n/a": "Unknown",
    "na": "Unknown", "none": "Unknown",
}

_EDUCATION_ALIASES = {
    "none": "none", "sin estudios": "none", "no education": "none",
    "high_school": "high_school", "high school": "high_school",
    "bachillerato": "high_school", "eso": "high_school",
    "secundaria": "high_school", "secondary": "high_school",
    "vocational": "vocational", "fp": "vocational",
    "formacion profesional": "vocational", "vocational training": "vocational",
    "grado superior": "vocational", "higher vocational": "vocational",
    "bachelor": "bachelor", "grado": "bachelor", "licenciatura": "bachelor",
    "degree": "bachelor", "bachelor's": "bachelor", "undergraduate": "bachelor",
    "master": "master", "master's": "master", "máster": "master",
    "mba": "master", "postgraduate": "master",
    "phd": "phd", "doctorado": "phd", "doctorate": "phd", "ph.d": "phd",
    "unknown": "unknown", "no corresponde": "unknown", "n/a": "unknown",
}

_LANGUAGE_ALIASES = {
    "english": "English", "ingles": "English", "inglés": "English",
    "spanish": "Spanish", "espanol": "Spanish", "español": "Spanish",
    "castellano": "Spanish", "french": "French", "frances": "French",
    "francés": "French", "german": "German", "aleman": "German",
    "alemán": "German", "italian": "Italian", "italiano": "Italian",
    "portuguese": "Portuguese", "portugues": "Portuguese",
    "portugués": "Portuguese", "catalan": "Catalan", "catalán": "Catalan",
    "dutch": "Dutch", "neerlandes": "Dutch", "neerlandés": "Dutch",
    "holandes": "Dutch", "basque": "Basque", "euskera": "Basque",
    "vasco": "Basque", "galician": "Galician", "gallego": "Galician",
    "chinese": "Chinese", "chino": "Chinese", "mandarin": "Chinese",
    "japanese": "Japanese", "japones": "Japanese", "japonés": "Japanese",
    "arabic": "Arabic", "arabe": "Arabic", "árabe": "Arabic",
    "russian": "Russian", "ruso": "Russian", "hindi": "Hindi",
    "polish": "Polish", "polaco": "Polish", "turkish": "Turkish",
    "turco": "Turkish", "swedish": "Swedish", "sueco": "Swedish",
}

_LANGUAGE_LEVEL_ALIASES = {
    "a1": "A1", "a2": "A2", "b1": "B1", "b2": "B2", "c1": "C1", "c2": "C2",
    "native": "native", "nativo": "native", "nativa": "native",
    "bilingue": "native", "bilingual": "native", "mother tongue": "native",
    "fluent": "fluent", "fluido": "fluent", "fluida": "fluent",
    "advanced": "fluent", "avanzado": "fluent", "avanzada": "fluent",
    "intermediate": "intermediate", "intermedio": "intermediate",
    "intermedia": "intermediate", "upper intermediate": "B2",
    "basic": "basic", "basico": "basic", "básico": "basic",
    "beginner": "basic", "elemental": "basic",
    "unknown": "unknown", "no corresponde": "unknown", "n/a": "unknown",
}

_BENEFIT_ALIASES = {
    "health_insurance": "health_insurance", "health insurance": "health_insurance",
    "seguro medico": "health_insurance", "seguro médico": "health_insurance",
    "medical insurance": "health_insurance", "sanitas": "health_insurance",
    "adelanto": "health_insurance", "adelanto de nomina": "health_insurance",
    "pension": "pension", "pension plan": "pension",
    "plan de pensiones": "pension", "plan de pension": "pension",
    "retirement plan": "pension",
    "stock_options": "stock_options", "stock options": "stock_options",
    "equity": "stock_options", "acciones": "stock_options",
    "participacion en el capital": "stock_options",
    "training_budget": "training_budget", "training budget": "training_budget",
    "formacion": "training_budget", "formación": "training_budget",
    "presupuesto de formacion": "training_budget", "training": "training_budget",
    "certificaciones pagadas": "training_budget", "paid certifications": "training_budget",
    "flexible_hours": "flexible_hours", "flexible hours": "flexible_hours",
    "horario flexible": "flexible_hours", "flexibilidad horaria": "flexible_hours",
    "remote_allowance": "remote_allowance",
    "remote work allowance": "remote_allowance", "teletrabajo": "remote_allowance",
    "ayuda al teletrabajo": "remote_allowance",
    "ayuda de teletrabajo": "remote_allowance",
    "compensacion remota": "remote_allowance",
    "compensación remota": "remote_allowance",
    "relocation": "relocation", "relocation package": "relocation",
    "reubicacion": "relocation", "reubicación": "relocation",
    "ayuda de mudanza": "relocation", "mudanza": "relocation",
    "paid_leave": "paid_leave", "paid time off": "paid_leave", "pto": "paid_leave",
    "vacaciones": "paid_leave", "dias de vacaciones": "paid_leave",
    "días libres": "paid_leave", "dias libres": "paid_leave",
    "gym": "gym", "gym membership": "gym", "gimnasio": "gym",
    "gympass": "gym", "wellhub": "gym",
    "meal_vouchers": "meal_vouchers", "meal vouchers": "meal_vouchers",
    "ticket restaurante": "meal_vouchers", "vales de comida": "meal_vouchers",
    "other": "other", "otros": "other", "otro": "other",
}

_CONTRACT_TYPE_ALIASES = {
    "permanent": "permanent", "indefinido": "permanent",
    "contrato indefinido": "permanent", "indefinite": "permanent",
    "contrato fijo": "permanent", "fijo": "permanent",
    "temporary": "temporary", "temporal": "temporary",
    "contrato temporal": "temporary", "temporary contract": "temporary",
    "contrato de duracion determinada": "temporary",
    "contrato de duración determinada": "temporary",
    "fixed-term": "temporary", "fixed term": "temporary",
    "6-month contract": "temporary", "6 month contract": "temporary",
    "6-month": "temporary", "6 month": "temporary", "6 months": "temporary",
    "6 month rolling contract": "temporary", "rolling contract": "temporary",
    "12-month contract": "temporary", "12 month contract": "temporary",
    "12 months": "temporary", "contrato de 6 meses": "temporary",
    "contrato de 12 meses": "temporary",
    "freelance": "freelance", "autonomo": "freelance", "autónomo": "freelance",
    "contractor": "freelance", "self-employed": "freelance",
    "internship": "internship", "practicas": "internship",
    "prácticas": "internship", "beca": "internship", "trainee": "internship",
    "unknown": "unknown", "no corresponde": "unknown", "n/a": "unknown",
}

_CONTRACT_SCHEDULE_ALIASES = {
    "full_time": "full_time", "full-time": "full_time", "full time": "full_time",
    "jornada completa": "full_time", "40 hours": "full_time",
    "40 horas": "full_time", "40h": "full_time",
    "part_time": "part_time", "part-time": "part_time", "part time": "part_time",
    "jornada parcial": "part_time", "media jornada": "part_time",
    "20 hours": "part_time", "20 horas": "part_time", "20h": "part_time",
    "reduced": "reduced", "jornada reducida": "reduced",
    "reduced hours": "reduced",
    "unknown": "unknown", "no corresponde": "unknown", "n/a": "unknown",
}

_AI_USAGE_ALIASES = {
    "build": "build", "construir": "build", "desarrollar": "build",
    "develop": "build", "create": "build", "crear": "build",
    "use": "use", "usar": "use", "utilizar": "use", "utiliza": "use",
    "consume": "use", "consumir": "use",
    "govern": "govern", "gobernar": "govern", "governance": "govern",
    "gobierno": "govern",
    "none": "none", "ninguno": "none", "ninguna": "none", "no": "none",
    "unknown": "unknown", "no corresponde": "unknown", "n/a": "unknown",
}

_SALARY_PERIOD_ALIASES = {
    "year": "YEAR", "yearly": "YEAR", "annual": "YEAR", "anual": "YEAR",
    "ano": "YEAR", "año": "YEAR", "yr": "YEAR",
    "month": "MONTH", "monthly": "MONTH", "mensual": "MONTH", "mes": "MONTH",
    "week": "WEEK", "weekly": "WEEK", "semanal": "WEEK", "semana": "WEEK",
    "day": "DAY", "daily": "DAY", "diario": "DAY", "dia": "DAY", "día": "DAY",
    "hour": "HOUR", "hourly": "HOUR", "hora": "HOUR",
    "unknown": "unknown", "no corresponde": "unknown", "n/a": "unknown",
}


def _pick(value, aliases, default):
    key = _norm_key(value)
    if not key:
        return default
    return aliases.get(key, default)


def _clean_text(value):
    if value is None:
        return None
    text = " ".join(str(value).replace("\x00", " ").split())
    return text or None


def normalize_seniority(value):
    return _pick(value, _SENIORITY_ALIASES, "Unknown")


def normalize_education_level(value):
    return _pick(value, _EDUCATION_ALIASES, "unknown")


def normalize_language_name(value):
    text = _clean_text(value)
    if text is None:
        return None
    key = _norm_key(text)
    return _LANGUAGE_ALIASES.get(key, text)


def normalize_language_level(value):
    return _pick(value, _LANGUAGE_LEVEL_ALIASES, "unknown")


def normalize_benefit(value):
    """Canonical benefit, or the raw text when it is not a known benefit.

    Unknown free text is never rewritten to ``other``: the evidence would not
    support that canonical value and the gold set must see the real label.
    """
    text = _clean_text(value)
    if text is None:
        return None
    key = _norm_key(text)
    return _BENEFIT_ALIASES.get(key, text)


def normalize_contract_type(value):
    return _pick(value, _CONTRACT_TYPE_ALIASES, "unknown")


def normalize_contract_schedule(value):
    return _pick(value, _CONTRACT_SCHEDULE_ALIASES, "unknown")


def normalize_ai_usage_type(value):
    return _pick(value, _AI_USAGE_ALIASES, "unknown")


def normalize_period(value):
    return _pick(value, _SALARY_PERIOD_ALIASES, "unknown")


def normalize_confidence(value):
    key = _norm_key(value)
    return key if key in CONFIDENCE_RANK else None


def normalize_skill(name):
    """Return ``{"name": canonical-or-raw, "canonical": bool}``."""
    text = _clean_text(name)
    if text is None:
        return {"name": None, "canonical": False}
    key = _norm_key(text)
    if key in SKILL_CANONICAL:
        return {"name": SKILL_CANONICAL[key], "canonical": True}
    return {"name": text, "canonical": False}


def is_known_skill(name):
    return _norm_key(name) in SKILL_CANONICAL


def aliases_for(domain, value):
    """Return the canonical value plus known aliases for evidence matching.

    ``domain`` is one of ``seniority``, ``education_level``, ``contract_type``,
    ``contract_schedule``, ``ai_usage_type``, ``salary_period``, ``benefit``,
    ``language``, ``language_level`` or ``skill``. Aliases are returned longest
    first so a match prefers the most specific form (``Power BI`` before ``BI``).
    """
    text = _clean_text(value)
    if text is None:
        return []
    key = _norm_key(text)
    if domain == "skill":
        canonical = normalize_skill(text)["name"]
        aliases = {text}
        if canonical:
            aliases.add(canonical)
        for alias, canon in SKILL_CANONICAL.items():
            if canon == canonical:
                aliases.add(alias)
        return sorted(aliases, key=lambda item: (-len(item), item))
    mapping = {
        "seniority": _SENIORITY_ALIASES,
        "education_level": _EDUCATION_ALIASES,
        "contract_type": _CONTRACT_TYPE_ALIASES,
        "contract_schedule": _CONTRACT_SCHEDULE_ALIASES,
        "ai_usage_type": _AI_USAGE_ALIASES,
        "salary_period": _SALARY_PERIOD_ALIASES,
        "benefit": _BENEFIT_ALIASES,
        "language": _LANGUAGE_ALIASES,
        "language_level": _LANGUAGE_LEVEL_ALIASES,
    }.get(domain)
    if mapping is None:
        return [text]
    canonical = mapping.get(key, text)
    aliases = {text, canonical}
    for alias, canon in mapping.items():
        if canon == canonical:
            aliases.add(alias)
    return sorted(aliases, key=lambda item: (-len(item), item))


# --- Salary ----------------------------------------------------------------

_AMOUNT_RE = re.compile(r"(\d+(?:[.,]\d+)?)\s*(k|mil)?", re.IGNORECASE)
_CURRENCY_IN_TEXT = (
    ("EUR", ("€", "eur", "euro", "euros")),
    ("USD", ("$", "usd", "dolar", "dolares", "dollar", "dollars")),
    ("GBP", ("£", "gbp", "libra", "libras", "pound", "pounds")),
)


def _parse_amount(token, suffix=None):
    text = token
    if "," in text and "." in text:
        if text.rfind(",") > text.rfind("."):
            text = text.replace(".", "").replace(",", ".")
        else:
            text = text.replace(",", "")
    elif "," in text:
        head, _, tail = text.rpartition(",")
        text = text.replace(",", "") if len(tail) == 3 else head + "." + tail
    elif "." in text:
        head, _, tail = text.rpartition(".")
        if len(tail) == 3:
            text = text.replace(".", "")
    try:
        value = float(text)
    except ValueError:
        return None
    if (suffix or "").lower() in ("k", "mil"):
        value *= 1000
    return value


def parse_amounts(text):
    """Extract the numeric amounts of a salary string (``40k-55k`` → 40000/55000)."""
    amounts = []
    for match in _AMOUNT_RE.finditer(str(text or "")):
        value = _parse_amount(match.group(1), match.group(2))
        if value is not None:
            amounts.append(value)
    return amounts


def detect_currency(value, raw=None):
    text = _norm_key(value)
    if text:
        for code, aliases in _CURRENCY_IN_TEXT:
            if text in aliases or text == code.lower():
                return code
    raw_text = _norm_key(raw)
    if raw_text:
        for code, aliases in _CURRENCY_IN_TEXT:
            for alias in aliases:
                if len(alias) == 1:
                    if alias in raw_text:
                        return code
                elif re.search(rf"\b{re.escape(alias)}", raw_text):
                    return code
    return None


def detect_period(raw):
    text = _norm_key(raw)
    if not text:
        return "unknown"
    patterns = (
        ("YEAR", ("ano", "anual", "year", "yearly", "annual", "yr")),
        ("MONTH", ("mes", "mensual", "month", "monthly")),
        ("WEEK", ("semana", "semanal", "week", "weekly")),
        ("DAY", ("dia", "diario", "day", "daily")),
        ("HOUR", ("hora", "hour", "hourly")),
    )
    for period, words in patterns:
        if any(re.search(rf"\b{re.escape(word)}\b", text) for word in words):
            return period
    return "unknown"


def _coerce_number(value):
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    amounts = parse_amounts(value)
    return amounts[0] if len(amounts) == 1 else None


def _coerce_int(value):
    number = _coerce_number(value)
    if number is None or number != int(number):
        return None
    return int(number)


def normalize_salary(block):
    block = block if isinstance(block, dict) else {}
    raw = _clean_text(block.get("raw"))
    mentioned = block.get("mentioned")
    mentioned = bool(mentioned) if isinstance(mentioned, bool) else False
    minimum = _coerce_number(block.get("min"))
    maximum = _coerce_number(block.get("max"))
    if minimum is None and maximum is None and raw:
        amounts = parse_amounts(raw)
        if len(amounts) == 1:
            minimum = maximum = amounts[0]
        elif len(amounts) >= 2:
            minimum, maximum = amounts[0], amounts[1]
    if minimum is not None and maximum is not None and minimum > maximum:
        minimum, maximum = maximum, minimum
    currency = detect_currency(block.get("currency"), raw)
    period = normalize_period(block.get("period"))
    if period == "unknown":
        period = detect_period(raw)
    return {
        "mentioned": mentioned,
        "raw": raw,
        "min": minimum,
        "max": maximum,
        "currency": currency,
        "period": period,
        "c": normalize_confidence(block.get("c")),
        "e": _clean_text(block.get("e")),
        "r": _clean_text(block.get("r")),
    }


# --- Whole extraction ------------------------------------------------------


def _dedupe(items, key_of):
    seen = set()
    result = []
    for item in items:
        key = key_of(item)
        if key in seen:
            continue
        seen.add(key)
        result.append(item)
    return result


def normalize_extraction(extraction):
    """Normalize a (possibly partial) contract without validating it.

    ``contract.schedule`` defaults to ``DEFAULT_CONTRACT_SCHEDULE`` (``full_time``)
    when the model returns ``unknown`` or omits it; explicit ``full_time``,
    ``part_time`` and ``reduced`` values are preserved.
    """
    if not isinstance(extraction, dict):
        return {}
    out = {}
    if "seniority" in extraction:
        block = extraction["seniority"] if isinstance(extraction["seniority"], dict) else {}
        out["seniority"] = {
            "v": normalize_seniority(block.get("v")),
            "c": normalize_confidence(block.get("c")),
            "e": _clean_text(block.get("e")),
            "r": _clean_text(block.get("r")),
        }
    if "years" in extraction:
        block = extraction["years"] if isinstance(extraction["years"], dict) else {}
        out["years"] = {
            "min": _coerce_int(block.get("min")),
            "max": _coerce_int(block.get("max")),
            "c": normalize_confidence(block.get("c")),
            "e": _clean_text(block.get("e")),
            "r": _clean_text(block.get("r")),
        }
    if "education" in extraction:
        block = extraction["education"] if isinstance(extraction["education"], dict) else {}
        out["education"] = {
            "level": normalize_education_level(block.get("level")),
            "field": _clean_text(block.get("field")),
            "c": normalize_confidence(block.get("c")),
            "e": _clean_text(block.get("e")),
            "r": _clean_text(block.get("r")),
        }
    if "certifications" in extraction:
        items = extraction["certifications"] if isinstance(extraction["certifications"], list) else []
        out["certifications"] = _dedupe(
            [
                {
                    "name": _clean_text(item.get("name")),
                    "c": normalize_confidence(item.get("c")),
                    "e": _clean_text(item.get("e")),
                }
                for item in items
                if isinstance(item, dict) and _clean_text(item.get("name"))
            ],
            lambda item: _norm_key(item["name"]),
        )
    if "languages" in extraction:
        items = extraction["languages"] if isinstance(extraction["languages"], list) else []
        out["languages"] = _dedupe(
            [
                {
                    "name": normalize_language_name(item.get("name")),
                    "level": normalize_language_level(item.get("level")),
                    "c": normalize_confidence(item.get("c")),
                    "e": _clean_text(item.get("e")),
                }
                for item in items
                if isinstance(item, dict) and _clean_text(item.get("name"))
            ],
            lambda item: (_norm_key(item["name"]), item["level"]),
        )
    if "skills" in extraction:
        items = extraction["skills"] if isinstance(extraction["skills"], list) else []
        skills = []
        for item in items:
            if not isinstance(item, dict) or not _clean_text(item.get("name")):
                continue
            skill = normalize_skill(item.get("name"))
            must = item.get("must")
            skills.append(
                {
                    "name": skill["name"],
                    "canonical": skill["canonical"],
                    "must": must if isinstance(must, bool) else None,
                    "c": normalize_confidence(item.get("c")),
                    "e": _clean_text(item.get("e")),
                }
            )
        # A skill repeated as required and nice-to-have stays required.
        merged = {}
        order = []
        for skill in skills:
            key = _norm_key(skill["name"])
            if key not in merged:
                merged[key] = skill
                order.append(key)
            elif skill["must"] is True:
                merged[key]["must"] = True
        out["skills"] = [merged[key] for key in order]
    if "benefits" in extraction:
        items = extraction["benefits"] if isinstance(extraction["benefits"], list) else []
        out["benefits"] = _dedupe(
            [
                {
                    "name": normalize_benefit(item.get("name")),
                    "c": normalize_confidence(item.get("c")),
                    "e": _clean_text(item.get("e")),
                }
                for item in items
                if isinstance(item, dict) and _clean_text(item.get("name"))
            ],
            lambda item: item["name"],
        )
    if "contract" in extraction:
        block = extraction["contract"] if isinstance(extraction["contract"], dict) else {}
        schedule = normalize_contract_schedule(block.get("schedule"))
        if schedule == "unknown":
            schedule = DEFAULT_CONTRACT_SCHEDULE
        out["contract"] = {
            "type": normalize_contract_type(block.get("type")),
            "schedule": schedule,
            "c": normalize_confidence(block.get("c")),
            "e": _clean_text(block.get("e")),
            "r": _clean_text(block.get("r")),
        }
    if "ai_usage" in extraction:
        block = extraction["ai_usage"] if isinstance(extraction["ai_usage"], dict) else {}
        uses = block.get("uses")
        uses_value = uses if isinstance(uses, bool) else None
        usage_type = normalize_ai_usage_type(block.get("type"))
        # Canonical abstention is uses=null with type="unknown"; uses=false is
        # reserved for an explicit type="none" statement.
        if usage_type == "unknown" and uses_value is False:
            uses_value = None
        out["ai_usage"] = {
            "uses": uses_value,
            "type": usage_type,
            "c": normalize_confidence(block.get("c")),
            "e": _clean_text(block.get("e")),
            "r": _clean_text(block.get("r")),
        }
    if "salary_mentioned" in extraction:
        out["salary_mentioned"] = normalize_salary(extraction["salary_mentioned"])
    return out


# --- Confidence aggregation ------------------------------------------------


def aggregate_confidence(values):
    """Lowest confidence of the accepted values (``null`` when there are none)."""
    ranks = [CONFIDENCE_RANK[value] for value in values if value in CONFIDENCE_RANK]
    if not ranks:
        return None
    lowest = min(ranks)
    return next(name for name, rank in CONFIDENCE_RANK.items() if rank == lowest)


def extraction_confidence(extraction):
    """``ai_confidence`` for an extraction: minimum confidence of accepted values."""
    data = normalize_extraction(extraction)
    values = []
    seniority = data.get("seniority", {})
    if seniority.get("v") not in (None, "Unknown"):
        values.append(seniority.get("c"))
    years = data.get("years", {})
    if years.get("min") is not None or years.get("max") is not None:
        values.append(years.get("c"))
    education = data.get("education", {})
    if education.get("level") not in (None, "unknown") or education.get("field"):
        values.append(education.get("c"))
    for field in ("certifications", "languages", "skills", "benefits"):
        values.extend(item.get("c") for item in data.get(field, []))
    contract = data.get("contract", {})
    raw_contract = extraction.get("contract") if isinstance(extraction, dict) else None
    raw_schedule = normalize_contract_schedule(
        raw_contract.get("schedule") if isinstance(raw_contract, dict) else None
    )
    # The default full_time schedule is not an extracted value; only a declared
    # type or an explicit schedule counts towards ai_confidence.
    if contract.get("type") not in (None, "unknown") or raw_schedule not in (
        None, "unknown",
    ):
        values.append(contract.get("c"))
    ai_usage = data.get("ai_usage", {})
    if ai_usage.get("uses") is not None or ai_usage.get("type") not in (None, "unknown"):
        values.append(ai_usage.get("c"))
    salary = data.get("salary_mentioned", {})
    if salary.get("mentioned"):
        values.append(salary.get("c"))
    return aggregate_confidence(values)
