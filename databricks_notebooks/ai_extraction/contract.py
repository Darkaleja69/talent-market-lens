"""Versioned extraction contract: versions, artifacts and consistency checks.

The contract is the tuple ``(prompt_version, schema_version, model)`` plus the
normalization rules. This module only declares and loads the artifacts; it does
not call a model, Spark or the network.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

# Frozen contract: prompt v6 (T-02b, 2026-12-15), schema v1, Llama 3.3 70B.
# v6 derives from v5 (T-02, kept as a historical candidate) and only changes the
# contract.schedule default rule.
PROMPT_VERSION = "v6"
SCHEMA_VERSION = "v1"
MODEL = "llama-3.3-70b"
ENDPOINT = "databricks-meta-llama-3-3-70b-instruct"
# Frozen production/test output-token budget: 4000 (T-02 test cap) + 25 % margin.
MAX_TOKENS = 5000

PACKAGE_DIR = Path(__file__).resolve().parent
SCHEMA_PATH = PACKAGE_DIR / "schema_v1.json"
PROMPT_PATH = PACKAGE_DIR / "prompt_v6.md"
# Historical candidates kept for traceability; the active prompt is PROMPT_PATH.
PROMPT_CANDIDATES = {
    "v1": PACKAGE_DIR / "prompt_v1.md",
    "v2": PACKAGE_DIR / "prompt_v2.md",
    "v3": PACKAGE_DIR / "prompt_v3.md",
    "v4": PACKAGE_DIR / "prompt_v4.md",
    "v5": PACKAGE_DIR / "prompt_v5.md",
    "v6": PACKAGE_DIR / "prompt_v6.md",
}
THRESHOLDS_PATH = PACKAGE_DIR / "thresholds_v1.json"

CONTRACT_FIELDS = (
    "seniority",
    "years",
    "education",
    "certifications",
    "languages",
    "skills",
    "benefits",
    "contract",
    "ai_usage",
    "salary_mentioned",
)

# Provisional thresholds calibrated at T-02 (approved 2026-12-15); absolute
# thresholds remain [NO VERIFICADO] until the human spot-check/T-12.
REQUIRED_THRESHOLD_KEYS = (
    "schema_valid_rate",
    "evidence_valid_rate",
    "hallucination_rate",
    "skills_f1",
    "skills_must_f1",
    "seniority_accuracy",
    "years_within_1_accuracy",
    "education_accuracy",
    "languages_f1",
    "benefits_f1",
    "ai_usage_accuracy",
    "salary_accuracy",
    "coverage",
)

DELIMITER_OPEN = "<job_description>"
DELIMITER_CLOSE = "</job_description>"
METADATA_OPEN = "<job_metadata>"
METADATA_CLOSE = "</job_metadata>"

_PROMPT_VERSION_RE = re.compile(r"^prompt_version:\s*(\S+)\s*$", re.MULTILINE)
_SCHEMA_VERSION_RE = re.compile(r"^schema_version:\s*(\S+)\s*$", re.MULTILINE)
_SECTION_RE = re.compile(r"^##\s+([A-Za-z_]+)\s*$")


def _read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


def load_schema(path=None):
    """Load the JSON Schema of extraction contract v1."""
    return _read_json(path or SCHEMA_PATH)


def load_thresholds(path=None):
    """Load the evaluation thresholds (metadata keys start with ``_``)."""
    return _read_json(path or THRESHOLDS_PATH)


def load_prompt(path=None):
    """Load the active prompt and split it into system and user templates."""
    text = Path(path or PROMPT_PATH).read_text(encoding="utf-8-sig")
    sections = {}
    current = None
    buffer = []
    for line in text.splitlines():
        match = _SECTION_RE.match(line.strip())
        if match:
            if current is not None:
                sections[current] = "\n".join(buffer).strip()
            current = match.group(1).lower()
            buffer = []
        elif current is not None:
            buffer.append(line)
    if current is not None:
        sections[current] = "\n".join(buffer).strip()

    match = _PROMPT_VERSION_RE.search(text)
    schema_match = _SCHEMA_VERSION_RE.search(text)
    return {
        "prompt_version": match.group(1) if match else None,
        "schema_version": schema_match.group(1) if schema_match else None,
        "system": sections.get("system", ""),
        "user": sections.get("user", ""),
        "path": str(Path(path or PROMPT_PATH)),
    }


def load_candidate(version):
    """Load a prompt candidate by version without changing the active contract.

    ``PROMPT_PATH``/``PROMPT_VERSION`` point to the frozen active prompt; the
    historical candidates stay available for traceability and bake-off reruns.
    """
    try:
        path = PROMPT_CANDIDATES[version]
    except KeyError as exc:
        known = ", ".join(sorted(PROMPT_CANDIDATES))
        raise ValueError(f"unknown prompt candidate {version!r} (known: {known})") from exc
    prompt = load_prompt(path)
    if prompt["prompt_version"] != version:
        raise ValueError(
            f"prompt candidate {version!r} declares {prompt['prompt_version']!r}"
        )
    if prompt["schema_version"] != SCHEMA_VERSION:
        raise ValueError(
            f"prompt candidate {version!r} targets schema "
            f"{prompt['schema_version']!r}, expected {SCHEMA_VERSION!r}"
        )
    return prompt


def _object_errors(node, path="root"):
    """Check that every object node is closed and declares all its fields."""
    errors = []
    if isinstance(node, dict):
        if node.get("type") == "object" and "properties" in node:
            if node.get("additionalProperties") is not False:
                errors.append(f"{path}: additionalProperties must be false")
            missing = sorted(set(node["properties"]) - set(node.get("required", [])))
            extra = sorted(set(node.get("required", [])) - set(node["properties"]))
            if missing:
                errors.append(f"{path}: fields not required: {', '.join(missing)}")
            if extra:
                errors.append(f"{path}: required fields not declared: {', '.join(extra)}")
        for key, value in node.items():
            errors.extend(_object_errors(value, f"{path}.{key}"))
    elif isinstance(node, list):
        for index, value in enumerate(node):
            errors.extend(_object_errors(value, f"{path}[{index}]"))
    return errors


def validate_contract():
    """Return the list of contract inconsistencies (empty when coherent)."""
    errors = []
    for path in (SCHEMA_PATH, PROMPT_PATH, THRESHOLDS_PATH):
        if not path.is_file():
            errors.append(f"missing artifact: {path.name}")

    if not PROMPT_VERSION or not SCHEMA_VERSION or not MODEL:
        errors.append("prompt_version, schema_version and model must be declared")

    schema = None
    try:
        schema = load_schema()
    except (OSError, ValueError) as exc:
        errors.append(f"schema cannot be loaded: {exc}")

    if isinstance(schema, dict):
        if schema.get("schema_version") != SCHEMA_VERSION:
            errors.append(
                f"schema file declares {schema.get('schema_version')!r}, "
                f"expected {SCHEMA_VERSION!r}"
            )
        fields = set(schema.get("properties", {}))
        if fields != set(CONTRACT_FIELDS):
            errors.append(
                "schema fields differ from the contract: "
                f"{sorted(fields ^ set(CONTRACT_FIELDS))}"
            )
        if set(schema.get("required", [])) != set(CONTRACT_FIELDS):
            errors.append("all contract fields must be required at the root")
        errors.extend(_object_errors(schema))

    try:
        prompt = load_prompt()
        if prompt["prompt_version"] != PROMPT_VERSION:
            errors.append(
                f"prompt file declares {prompt['prompt_version']!r}, "
                f"expected {PROMPT_VERSION!r}"
            )
        if prompt["schema_version"] != SCHEMA_VERSION:
            errors.append(
                f"prompt file declares schema_version {prompt['schema_version']!r}, "
                f"expected {SCHEMA_VERSION!r}"
            )
        if not prompt["system"].strip():
            errors.append("prompt has no system section")
        if not prompt["user"].strip():
            errors.append("prompt has no user section")
        if DELIMITER_OPEN not in prompt["user"] or DELIMITER_CLOSE not in prompt["user"]:
            errors.append("prompt user template must delimit the job description")
    except (OSError, ValueError) as exc:
        errors.append(f"prompt cannot be loaded: {exc}")

    try:
        thresholds = load_thresholds()
        missing = [key for key in REQUIRED_THRESHOLD_KEYS if key not in thresholds]
        if missing:
            errors.append(f"thresholds missing keys: {', '.join(missing)}")
    except (OSError, ValueError) as exc:
        errors.append(f"thresholds cannot be loaded: {exc}")

    try:
        from ai_extraction import cost

        cost.prices_for(MODEL)
    except ValueError as exc:
        errors.append(f"model has no price: {exc}")

    return errors


def contract_summary():
    """Return the active contract as a JSON-serializable summary."""
    schema = load_schema()
    thresholds = load_thresholds()
    prompt = load_prompt()
    return {
        "prompt_version": PROMPT_VERSION,
        "schema_version": SCHEMA_VERSION,
        "model": MODEL,
        "endpoint": ENDPOINT,
        "max_tokens": MAX_TOKENS,
        "schema_path": str(SCHEMA_PATH),
        "prompt_path": str(PROMPT_PATH),
        "thresholds_path": str(THRESHOLDS_PATH),
        "contract_fields": list(CONTRACT_FIELDS),
        "schema_fields": sorted(schema.get("properties", {})),
        "prompt_sections": sorted(key for key in ("system", "user") if prompt.get(key)),
        "prompt_schema_version": prompt.get("schema_version"),
        "prompt_candidates": sorted(PROMPT_CANDIDATES),
        "thresholds": {
            key: value for key, value in thresholds.items() if not key.startswith("_")
        },
    }
