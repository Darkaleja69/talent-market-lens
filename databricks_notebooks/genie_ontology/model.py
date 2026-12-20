"""Contract constants for the versioned Genie ontology (spec 016).

Pure module (standard library only): no Spark, no network, no Databricks calls.
The JSON file contract and the deterministic YAML 1.1 render rules are
documented in ``README.md`` next to this file.
"""
from __future__ import annotations

import re
from typing import Dict, Tuple

SCHEMA_VERSION = 1
DEFAULT_CATALOG = "job_offers"
DEV_CATALOG = "job_offers_dev"
CATALOG_PLACEHOLDER = "${var.catalog}"

# --- Contract layout (relative to the configuration directory) -------------
METRIC_VIEWS_DIR = "metric_views"
CERTIFICATION_FILE = "certification.json"
DOMAINS_FILE = "ontology/domains.json"
PAGES_DIR = "ontology/pages"
AGENTS_DIR = "agents"
AGENT_FILE = "agents/agent.json"
AGENT_INSTRUCTIONS_FILE = "agents/instructions.md"
AGENT_SAMPLE_QUESTIONS_FILE = "agents/sample_questions.json"
AGENT_JOINS_FILE = "agents/joins.json"
BENCHMARK_QUESTIONS_FILE = "benchmark/questions.json"
BENCHMARK_PARITY_FILE = "benchmark/parity.json"

SECTION_NAMES: Tuple[str, ...] = (
    "metric_views",
    "certification",
    "domains",
    "pages",
    "agents",
    "benchmark_questions",
    "benchmark_parity",
)
SECTION_LABELS: Dict[str, str] = {
    "metric_views": METRIC_VIEWS_DIR,
    "certification": CERTIFICATION_FILE,
    "domains": DOMAINS_FILE,
    "pages": PAGES_DIR,
    "agents": AGENTS_DIR,
    "benchmark_questions": BENCHMARK_QUESTIONS_FILE,
    "benchmark_parity": BENCHMARK_PARITY_FILE,
}

# Gold metadata inventory used offline for column/table reference checks.
GOLD_METADATA_RELATIVE_PATH = (
    "catalog_metadata",
    "metadata",
    "gold.json",
)

# --- Identifiers and text limits -------------------------------------------
NAME_PATTERN = re.compile(r"^[a-z][a-z0-9_]{0,63}$")
IDENTIFIER_PATTERN = re.compile(r"^[A-Za-z_][A-Za-z0-9_]{0,127}$")
SLUG_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$")
CATALOG_PATTERN = re.compile(r"^[A-Za-z_][A-Za-z0-9_]{0,63}$")
DATE_PATTERN = re.compile(r"^\d{4}-\d{2}-\d{2}$")
OBJECT_TYPE_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$")

# (minimum characters, maximum characters) for user-facing metadata texts.
TEXT_LIMITS: Dict[str, Tuple[int, int]] = {
    "display_name": (2, 120),
    "view.comment": (10, 1000),
    "field.comment": (5, 1000),
    "expr": (1, 2000),
    "filter": (1, 2000),
    "join.on": (5, 1000),
    "synonym": (1, 255),
    "reason": (5, 500),
    "domain.description": (10, 1000),
    "page.description": (10, 1000),
    "page.body": (20, 20000),
    "agent.title": (2, 120),
    "agent.description": (10, 1000),
    "instructions": (50, 25000),
    "question.es": (5, 500),
    "question.en": (5, 500),
    "expected.unit": (1, 64),
    "expected.source": (2, 200),
    "owner": (2, 120),
    "kpi.label": (2, 200),
    "kpi.definition": (5, 2000),
    "kpi.sql": (5, 4000),
    "kpi.unit": (1, 64),
    "kpi.measured_from": (1, 200),
    "kpi.dashboard_ref": (1, 500),
    "tolerance.note": (1, 300),
    "parity.note": (1, 2000),
}
MAX_LIST_ITEMS = 50

# --- Metric views (JSON source of truth; YAML 1.1 rendered deterministically)
METRIC_VIEWS_MIN = 5
METRIC_VIEWS_MAX = 8
METRIC_VIEWS_YAML_DIR = "metric_views/yaml"
METRIC_VIEW_YAML_SUFFIX = ".yaml"
SYNONYM_LANGS: Tuple[str, ...] = ("es", "en")
MAX_SYNONYMS_TOTAL = 10
MAX_SYNONYM_CHARS = 255

METRIC_VIEW_REQUIRED_FIELDS = frozenset(
    {
        "schema_version",
        "name",
        "display_name",
        "comment",
        "synonyms",
        "source",
        "dimensions",
        "measures",
    }
)
METRIC_VIEW_OPTIONAL_FIELDS = frozenset({"joins", "filter"})
METRIC_VIEW_ALLOWED_FIELDS = METRIC_VIEW_REQUIRED_FIELDS | METRIC_VIEW_OPTIONAL_FIELDS

SOURCE_REQUIRED_FIELDS = frozenset({"table"})
SOURCE_OPTIONAL_FIELDS = frozenset({"schema"})
SOURCE_ALLOWED_FIELDS = SOURCE_REQUIRED_FIELDS | SOURCE_OPTIONAL_FIELDS

DIMENSION_REQUIRED_FIELDS = frozenset(
    {"name", "expr", "display_name", "comment", "synonyms"}
)
DIMENSION_OPTIONAL_FIELDS = frozenset({"format"})
DIMENSION_ALLOWED_FIELDS = DIMENSION_REQUIRED_FIELDS | DIMENSION_OPTIONAL_FIELDS

MEASURE_REQUIRED_FIELDS = frozenset(
    {"name", "expr", "display_name", "comment", "synonyms", "format"}
)
MEASURE_OPTIONAL_FIELDS = frozenset({"parity_kpi"})
MEASURE_ALLOWED_FIELDS = MEASURE_REQUIRED_FIELDS | MEASURE_OPTIONAL_FIELDS

JOIN_REQUIRED_FIELDS = frozenset({"name", "source", "on"})
JOIN_OPTIONAL_FIELDS = frozenset({"joins"})
JOIN_ALLOWED_FIELDS = JOIN_REQUIRED_FIELDS | JOIN_OPTIONAL_FIELDS

FORMAT_TYPES: Tuple[str, ...] = (
    "number",
    "currency",
    "percentage",
    "byte",
    "date",
    "date_time",
)
# UC YAML 1.1 requires decimal_places as an object {type: max|exact|all, places: N};
# the JSON contract keeps the integer count and the renderer emits type "max".
FORMAT_DECIMAL_PLACES_TYPE = "max"
FORMAT_DATE_DEFAULT = "year_month_day"
FORMAT_ALLOWED_FIELDS = frozenset(
    {
        "type",
        "decimal_places",
        "currency_code",
        "hide_group_separator",
        "abbreviation",
    }
)

# Dashboard measures that the metric views must cover (ids from benchmark/parity.json).
# The six salary_insights_spain_* KPIs are excluded because they are measured on
# export-only columns (GeoCountry/GeoRegion) that do not exist in gold.
REQUIRED_DASHBOARD_KPIS: Tuple[str, ...] = (
    "total_job_offers",
    "companies_hiring",
    "countries_hiring",
    "cities_hiring",
    "offers_last_30_days",
    "remote_share_pct",
    "hybrid_share_pct",
    "remote_friendly_share_pct",
    "offers_with_salary",
    "salary_disclosure_rate_pct",
    "avg_mid_salary_eur",
    "median_mid_salary_eur",
    "p25_mid_salary_eur",
    "p75_mid_salary_eur",
    "top_skill_demand",
    "top_skill_share_pct",
    "top_skill_median_salary_eur",
)

# Dimensions the metric views must expose for the benchmark filters and joins.
REQUIRED_METRIC_VIEW_DIMENSIONS: Tuple[str, ...] = (
    "country",
    "region",
    "city",
    "role_category",
    "posted_date",
    "posted_month",
    "work_mode",
    "experience_level",
    "source_scraper",
    "company_name",
    "skill",
    "skill_category",
    "uses_ai",
)

# Skills must be reachable through the gold skill tables (source or join).
REQUIRED_SKILL_TABLES: Tuple[str, ...] = ("fact_offer_skills", "dim_skill_list")
REQUIRED_SKILL_DIMENSIONS: Tuple[str, ...] = ("skill", "skill_category")

# Columns that are derived only in the Power BI export and never exist in gold.
EXPORT_ONLY_COLUMNS: Tuple[str, ...] = ("GeoCountry", "GeoRegion")

# --- Certification ---------------------------------------------------------
CERTIFICATION_TAG_KEY = "system.certification_status"
CERTIFICATION_TAG_VALUE = "certified"
CERTIFICATION_REQUIRED_FIELDS = frozenset(
    {"schema_version", "tag_key", "tag_value", "objects"}
)
CERTIFICATION_ALLOWED_FIELDS = CERTIFICATION_REQUIRED_FIELDS
CERTIFICATION_OBJECT_REQUIRED_FIELDS = frozenset({"type", "name", "reason"})
CERTIFICATION_OBJECT_ALLOWED_FIELDS = frozenset({"type", "schema", "name", "reason"})
CERTIFICATION_OBJECT_TYPES: Tuple[str, ...] = ("table", "metric_view")
ALLOWED_LAYER = "gold"
FORBIDDEN_LAYERS: Tuple[str, ...] = ("bronze", "silver", "ops")

# Object classification for the idempotent diff (plan section 4, RF-4):
# managed objects are created/updated by the job; referenced objects must exist.
MANAGED_OBJECT_KINDS: Tuple[str, ...] = ("metric_view", "domain", "page")
REFERENCED_OBJECT_KINDS: Tuple[str, ...] = ("gold_table",)

# --- Domains and Pages (Unity Catalog) -------------------------------------
DOMAINS_REQUIRED_FIELDS = frozenset({"schema_version", "domains"})
DOMAINS_ALLOWED_FIELDS = DOMAINS_REQUIRED_FIELDS
DOMAIN_REQUIRED_FIELDS = frozenset(
    {"name", "display_name", "description", "tag_key", "synonyms", "objects"}
)
DOMAIN_ALLOWED_FIELDS = DOMAIN_REQUIRED_FIELDS
DOMAIN_OBJECT_REQUIRED_FIELDS = frozenset({"type", "name"})
DOMAIN_OBJECT_ALLOWED_FIELDS = frozenset({"type", "name", "schema"})
DOMAIN_OBJECT_TYPES: Tuple[str, ...] = (
    "catalog",
    "schema",
    "table",
    "metric_view",
    "agent",
)

PAGE_REQUIRED_FIELDS = frozenset(
    {
        "schema_version",
        "name",
        "display_name",
        "description",
        "domain",
        "synonyms",
        "body",
        "state",
    }
)
PAGE_OPTIONAL_FIELDS = frozenset({"related_objects"})
PAGE_ALLOWED_FIELDS = PAGE_REQUIRED_FIELDS | PAGE_OPTIONAL_FIELDS
PAGE_STATES: Tuple[str, ...] = ("DRAFT", "PUBLISHED")
# Existing system domain managed by Databricks (T-01 baseline). Pages may belong
# to it without declaring a custom catalog domain in ontology/domains.json.
SYSTEM_DOMAIN_NAME = "General"
SYSTEM_DOMAIN_TAG_KEY = "system.general_domain"

# --- REST endpoints used by the apply wrapper (no SQL warehouse) -----------
DOMAINS_REST_PATH = "/api/2.0/domains"
PAGES_REST_PATH = "/api/2.0/knowledge/pages"

# --- Genie Agent configuration ---------------------------------------------
AGENT_REQUIRED_FIELDS = frozenset(
    {
        "schema_version",
        "name",
        "title",
        "description",
        "data_sources",
        "instructions_file",
        "sample_questions_file",
        "joins_file",
    }
)
AGENT_ALLOWED_FIELDS = AGENT_REQUIRED_FIELDS
AGENT_DATA_SOURCES_REQUIRED_FIELDS = frozenset({"tables", "metric_views"})
AGENT_DATA_SOURCES_ALLOWED_FIELDS = AGENT_DATA_SOURCES_REQUIRED_FIELDS
AGENT_MAX_OBJECTS = 50

AGENT_SAMPLE_QUESTIONS_REQUIRED_FIELDS = frozenset({"schema_version", "questions"})
AGENT_SAMPLE_QUESTIONS_ALLOWED_FIELDS = AGENT_SAMPLE_QUESTIONS_REQUIRED_FIELDS
AGENT_SAMPLE_QUESTION_FIELDS = frozenset({"es", "en"})
AGENT_SAMPLE_QUESTION_ALLOWED_FIELDS = AGENT_SAMPLE_QUESTION_FIELDS
AGENT_SAMPLE_QUESTIONS_MIN = 4

AGENT_JOINS_REQUIRED_FIELDS = frozenset({"schema_version", "joins"})
AGENT_JOINS_ALLOWED_FIELDS = AGENT_JOINS_REQUIRED_FIELDS
AGENT_JOIN_REQUIRED_FIELDS = frozenset({"name", "left", "right", "on", "cardinality"})
AGENT_JOIN_ALLOWED_FIELDS = AGENT_JOIN_REQUIRED_FIELDS
AGENT_JOIN_CARDINALITIES: Tuple[str, ...] = (
    "many_to_one",
    "one_to_many",
    "one_to_one",
    "many_to_many",
)
AGENT_JOIN_SIDE_REQUIRED_FIELDS = frozenset({"type", "name"})
AGENT_JOIN_SIDE_ALLOWED_FIELDS = AGENT_JOIN_SIDE_REQUIRED_FIELDS
AGENT_JOIN_SIDE_TYPES: Tuple[str, ...] = ("table", "metric_view")

# Serialized Genie space v2 rendered from agents/ as code (README section 6).
AGENT_SPACE_VERSION = 2
AGENT_SPACES_DIR = "agents/spaces"
AGENT_SPACE_FILE_SUFFIX = ".geniespace.json"
AGENT_ID_HEX_LENGTH = 32
AGENT_MAX_STRING_CHARS = 25000
AGENT_MAX_ARRAY_ITEMS = 10000
AGENT_JOIN_RELATIONSHIP_TYPES: Dict[str, str] = {
    "many_to_one": "FROM_RELATIONSHIP_TYPE_MANY_TO_ONE",
    "one_to_many": "FROM_RELATIONSHIP_TYPE_ONE_TO_MANY",
    "one_to_one": "FROM_RELATIONSHIP_TYPE_ONE_TO_ONE",
    "many_to_many": "FROM_RELATIONSHIP_TYPE_MANY_TO_MANY",
}

# --- Benchmark -------------------------------------------------------------
BENCHMARK_CATEGORIES: Tuple[str, ...] = (
    "routing",
    "offers_companies",
    "salary",
    "skills",
    "ai_trend",
)
BENCHMARK_MIN_QUESTIONS = 15
BENCHMARK_MAX_QUESTIONS = 20
BENCHMARK_REQUIRED_FIELDS = frozenset({"schema_version", "questions"})
BENCHMARK_ALLOWED_FIELDS = BENCHMARK_REQUIRED_FIELDS
BENCHMARK_QUESTION_REQUIRED_FIELDS = frozenset(
    {
        "id",
        "category",
        "question",
        "filters",
        "tables",
        "joins",
        "expected",
        "tolerance",
        "owner",
        "status",
    }
)
BENCHMARK_QUESTION_OPTIONAL_FIELDS = frozenset(
    {"group_by", "mandatory_example", "reference", "notes"}
)
BENCHMARK_QUESTION_ALLOWED_FIELDS = (
    BENCHMARK_QUESTION_REQUIRED_FIELDS | BENCHMARK_QUESTION_OPTIONAL_FIELDS
)
BENCHMARK_STATUSES: Tuple[str, ...] = (
    "pending",
    "green",
    "approved_deviation",
    "failed",
)
BENCHMARK_QUESTION_FIELDS = frozenset({"es", "en"})
BENCHMARK_FILTER_REQUIRED_FIELDS = frozenset({"dimension", "operator", "value"})
BENCHMARK_FILTER_ALLOWED_FIELDS = BENCHMARK_FILTER_REQUIRED_FIELDS
BENCHMARK_FILTER_OPERATORS: Tuple[str, ...] = (
    "=",
    "!=",
    "in",
    "not_in",
    "between",
    ">",
    ">=",
    "<",
    "<=",
    "contains",
)
BENCHMARK_EXPECTED_REQUIRED_FIELDS = frozenset({"value", "unit", "source"})
BENCHMARK_EXPECTED_ALLOWED_FIELDS = BENCHMARK_EXPECTED_REQUIRED_FIELDS
REQUIRED_BENCHMARK_EXAMPLES: Tuple[str, ...] = (
    "role_country_month",
    "skill_role_country",
    "company_skill",
    "ai_remote_country",
)
MANDATORY_EXAMPLE_DIMENSIONS: Dict[str, frozenset] = {
    "role_country_month": frozenset({"role_category", "country", "posted_month"}),
    "skill_role_country": frozenset({"skill", "role_category", "country"}),
    "company_skill": frozenset({"company_name", "skill"}),
    "ai_remote_country": frozenset({"uses_ai", "work_mode", "country"}),
}

# --- Dashboard parity reference --------------------------------------------
PARITY_REQUIRED_FIELDS = frozenset(
    {"schema_version", "data_date", "source", "tolerances", "kpis"}
)
PARITY_OPTIONAL_FIELDS = frozenset(
    {
        "spec",
        "owner_task",
        "source_generated_at",
        "source_table_rows",
        "export_schema_delta",
        "measurement",
        "privacy",
        "reference_lists",
        "notes",
    }
)
PARITY_ALLOWED_FIELDS = PARITY_REQUIRED_FIELDS | PARITY_OPTIONAL_FIELDS
PARITY_TOLERANCE_KEYS: Tuple[str, ...] = (
    "exact_count",
    "percentage_points",
    "eur",
    "exact_match",
)
PARITY_KPI_REQUIRED_FIELDS = frozenset(
    {
        "id",
        "label",
        "definition",
        "sql",
        "value",
        "unit",
        "tolerance",
        "measured_from",
        "data_date",
        "dashboard_ref",
    }
)
PARITY_KPI_OPTIONAL_FIELDS = frozenset(
    {
        "notes",
        "comparison",
        "source_columns",
        "source_table",
        "metric_view",
        "measure",
    }
)
PARITY_KPI_ALLOWED_FIELDS = PARITY_KPI_REQUIRED_FIELDS | PARITY_KPI_OPTIONAL_FIELDS

# --- Convergence matrix ----------------------------------------------------
REQUIRED_RFS = tuple(f"RF-{number}" for number in range(1, 15))
ALLOWED_STATES = (
    "Pendiente",
    "En curso",
    "Verde",
    "Desviación aprobada",
    "Bloqueado",
)
GREEN_STATES = ("Verde", "Desviación aprobada")
EVIDENCE_REQUIRED_STATES = ("En curso", "Verde", "Desviación aprobada")
PLACEHOLDERS = ("", "-", "—", "–")

# --- Privacy and forbidden content -----------------------------------------
# The internal cleaned offer description column is never allowed in the ontology.
FORBIDDEN_COLUMNS: Tuple[str, ...] = ("description_clean",)
FORBIDDEN_COLUMN_PATTERNS = tuple(
    (column, re.compile(r"\b" + re.escape(column) + r"\b", re.IGNORECASE))
    for column in FORBIDDEN_COLUMNS
)

_EMAIL_PATTERN = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}")
_PHONE_PATTERNS = (
    re.compile(r"\+\d{1,3}(?:[\s.\-]?\(?\d{1,4}\)?){2,5}"),
    re.compile(r"(?<![\d.])\d{3}[\s.\-]\d{3}[\s.\-]\d{3}(?![\d.])"),
    re.compile(r"(?<![\d.])\d{9}(?![\d.])"),
)
_CREDENTIAL_URL_PATTERN = re.compile(
    r"[A-Za-z][A-Za-z0-9+.\-]*://[^/\s:@]+:[^/\s@]+@"
)
_SAS_PATTERNS = (
    re.compile(r"(?i)\bsig=[A-Za-z0-9%+/=]{8,}"),
    re.compile(r"(?i)SharedAccessSignature"),
    re.compile(r"(?i)\bAccountKey\s*=\s*[A-Za-z0-9+/=]{16,}"),
    re.compile(r"(?i)DefaultEndpointsProtocol\s*="),
)
_BEARER_PATTERN = re.compile(r"(?i)\bBearer\s+[A-Za-z0-9._~+/=\-]{8,}")
_TOKEN_PATTERNS = (
    re.compile(r"\bdapi[0-9a-fA-F]{16,}\b"),
    re.compile(r"\bgh[pousr]_[A-Za-z0-9]{16,}\b"),
    re.compile(r"\bgithub_pat_[A-Za-z0-9_]{20,}\b"),
    re.compile(r"\bsk-[A-Za-z0-9_\-]{16,}\b"),
    re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
    re.compile(r"\bxox[baprs]-[A-Za-z0-9\-]{10,}\b"),
    re.compile(
        r"\beyJ[A-Za-z0-9_\-]{8,}\.[A-Za-z0-9_\-]{8,}\.[A-Za-z0-9_\-]{8,}\b"
    ),
)
_ASSIGNMENT_PATTERN = re.compile(
    r"(?i)\b(password|passwd|pwd|secret|api[_-]?key|access[_-]?key|client[_-]?secret|"
    r"auth[_-]?token|access[_-]?token|connection[_-]?string|token)\b\s*[:=]\s*[\"']?"
    r"[A-Za-z0-9/+_.\-]{8,}"
)
_UUID_PATTERN = re.compile(
    r"\b[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}\b"
)
_LONG_HEX_PATTERN = re.compile(r"\b[0-9a-fA-F]{32,}\b")

PRIVACY_RULES = (
    ("correo electrónico", (_EMAIL_PATTERN,)),
    ("teléfono", _PHONE_PATTERNS),
    ("URL con credenciales", (_CREDENTIAL_URL_PATTERN,)),
    (
        "token, clave o SAS",
        (_BEARER_PATTERN, *_SAS_PATTERNS, *_TOKEN_PATTERNS, _ASSIGNMENT_PATTERN),
    ),
    ("identificador o valor real de ejemplo", (_UUID_PATTERN, _LONG_HEX_PATTERN)),
)
