"""Offline acceptance tests for the spec 016 video evidence (T-10, RF-13/RF-11).

Standard library + pytest only; no Spark, no network, no SQL warehouse.
The video evidence in specs/016-Genie-Ontology/evidence/t10-video.md must
contain:
- two natural English prompts (US skill pair; Spain cloud platform) that are
  not existing dashboard KPIs and cross certified gold tables (fact_offers,
  fact_offer_skills, dim_skill_list);
- an English 60-90 s script with the exact prompts and closing;
- the expected values measured against the export/Gold reference
  (Python + SQL, 113 offers; AWS, 149 offers; tolerance 0) with the sanitized
  reference SQL matching benchmark/parity.json;
- the observed values, duration, location and decision recorded after window
  SQL #3, the recording checklist and privacy checklist;
- privacy-safe content (no internal description column, PII or secrets).

The T-11/RF-12/RF-14 tests validate the offline documentation, cost and
convergence artifacts:
- docs/RUNBOOK.md §9.12 consolidated manual step after changing metric views,
  the agent, the 3 Pages or the approved domain (render, validate, bundle
  deploy dev/prod, read-only REST verification, SQL windows and budget);
- docs/DATA_SOURCES.md §5.3 source of truth for the spec 016 ontology;
- docs/costs.md spec 016 section: estimated accumulation <= 2 EUR, at most 3
  SQL windows, STOPPED before/after, 0.43 EUR per window and [NO VERIFICADO]
  invoice (valid with the current T-05..T-11 entries);
- specs/016-Genie-Ontology/convergence.md matrix with the 14 RF rows validated
  by the module checker (offline) and in green states (RF-12 approved
  deviation) with --require-green at closure.
"""
import json
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from genie_ontology import loader, model, validate  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parents[2]
REAL_CONFIG = REPO_ROOT / "databricks_notebooks" / "genie_ontology"
EVIDENCE_PATH = (
    REPO_ROOT / "specs" / "016-Genie-Ontology" / "evidence" / "t10-video.md"
)
PARITY_PATH = REAL_CONFIG / "benchmark" / "parity.json"
CERTIFICATION_PATH = REAL_CONFIG / "certification.json"
QUESTIONS_PATH = REAL_CONFIG / "benchmark" / "questions.json"
GOLD_METADATA_PATH = (
    REPO_ROOT
    / "databricks_notebooks"
    / "catalog_metadata"
    / "metadata"
    / "gold.json"
)
RUNBOOK_PATH = REPO_ROOT / "docs" / "RUNBOOK.md"
DATA_SOURCES_PATH = REPO_ROOT / "docs" / "DATA_SOURCES.md"
COSTS_PATH = REPO_ROOT / "docs" / "costs.md"
CONVERGENCE_PATH = (
    REPO_ROOT / "specs" / "016-Genie-Ontology" / "convergence.md"
)
SKILL_PAIR_REF = "video_question_skill_pair"
CLOUD_PLATFORM_REF = "video_question_cloud_platform_spain"
REQUIRED_TABLES = {"fact_offers", "fact_offer_skills", "dim_skill_list"}
PROMPT_1 = (
    "What are the most paired skills in Data Engineer offers "
    "in the United States?"
)
PROMPT_2 = (
    "For Data Engineer offers in Spain, which cloud platform "
    "is most requested?"
)
FORBIDDEN_TOKEN = "description" + "_clean"
PENDING_MARKERS = ("pendiente", "tbd", "por completar", "placeholder")
LOCAL_PATH_PATTERN = re.compile(
    r"(?i)[a-z]:\\|/" + "us" + "ers/|app" + "data"
)


def _read_evidence():
    return EVIDENCE_PATH.read_text(encoding="utf-8")


def _read_parity():
    return loader.load_json(PARITY_PATH, "referencia de paridad")


def _split_sections(text):
    sections = {}
    matches = list(re.finditer(r"(?m)^##\s+(\d+)\.\s*(.+?)\s*$", text))
    for index, match in enumerate(matches):
        end = matches[index + 1].start() if index + 1 < len(matches) else len(text)
        sections[int(match.group(1))] = text[match.end():end]
    return sections


def _fields(section_text):
    fields = {}
    for line in section_text.splitlines():
        match = re.match(r"^\s*-\s+\*\*(.+?):\*\*\s*(.+?)\s*$", line)
        if not match:
            continue
        label = match.group(1).strip().lower()
        assert label not in fields, f"campo duplicado en la evidencia: {label}"
        fields[label] = match.group(2).strip()
    return fields


def _checklist(section_text):
    items = []
    for line in section_text.splitlines():
        match = re.match(r"^\s*-\s+\[([ xX])\]\s+(.+?)\s*$", line)
        if match:
            items.append((match.group(1).lower() == "x", match.group(2).strip()))
    return items


def _code_blocks(section_text, language):
    pattern = re.compile(
        r"```" + re.escape(language) + r"\s*\n(.*?)\n```", re.DOTALL
    )
    return [match.group(1).strip() for match in pattern.finditer(section_text)]


def _strip_quotes(value):
    return value.strip().strip('"').strip()


def _is_pending(value):
    normalized = value.strip().strip("`").strip().lower().rstrip(".")
    if normalized in model.PLACEHOLDERS:
        return True
    return any(marker in normalized for marker in PENDING_MARKERS)


def _normalize_sql(sql):
    normalized = re.sub(r"\s+", " ", sql.strip())
    return normalized.replace("( ", "(").replace(" )", ")")


def _read(path):
    return Path(path).read_text(encoding="utf-8")


def _section(text, heading_pattern):
    """Return a Markdown section (heading + body) up to the next heading of the same or higher level."""
    match = re.search(heading_pattern, text, re.MULTILINE)
    assert match is not None, f"no se encontró la sección {heading_pattern}"
    heading = match.group(0)
    level = len(heading) - len(heading.lstrip("#"))
    rest = text[match.end():]
    next_heading = re.search(rf"(?m)^#{{1,{level}}}\s", rest)
    body = rest[: next_heading.start()] if next_heading else rest
    return heading + "\n" + body


def _privacy_hits(text, skip_labels=()):
    hits = []
    for label, patterns in model.PRIVACY_RULES:
        if label in skip_labels:
            continue
        if any(pattern.search(text) for pattern in patterns):
            hits.append(label)
    return hits


def test_video_evidence_has_required_sections_and_fields():
    assert EVIDENCE_PATH.is_file()
    raw = _read_evidence()
    assert raw.strip()
    sections = _split_sections(raw)
    assert set(sections) == {1, 2, 3, 4, 5, 6, 7}

    fields1 = _fields(sections[1])
    for key in (
        "pregunta 1 (en, ee. uu., par de skills)",
        "pregunta 2 (en, españa, cloud)",
        "kpi existente del informe/dashboard",
        "por qué cruza tablas",
        "tablas gold certificadas",
        "joins",
        "tolerancia y desempate",
    ):
        assert key in fields1, f"falta el campo '{key}' en la sección 1"
        assert fields1[key].strip()

    fields2 = _fields(sections[2])
    for key in ("prompt 1 (exacto)", "prompt 2 (exacto)"):
        assert key in fields2, f"falta el campo '{key}' en la sección 2"
        assert fields2[key].strip()
    assert "orden de la demo" in sections[2].lower()

    fields4 = _fields(sections[4])
    for key in (
        "valor esperado (prompt 1)",
        "valor esperado (prompt 2)",
        "respuesta esperada (prompt 1)",
        "recuento esperado (prompt 1)",
        "respuesta esperada (prompt 2)",
        "recuento esperado (prompt 2)",
        "tolerancia (prompt 1)",
        "tolerancia (prompt 2)",
        "snapshot y fuente",
        "referencia (prompt 1)",
        "referencia (prompt 2)",
    ):
        assert key in fields4, f"falta el campo '{key}' en la sección 4"
        assert fields4[key].strip()

    fields7 = _fields(sections[7])
    for key in (
        "valor observado (prompt 1)",
        "valor observado (prompt 2)",
        "duración del vídeo",
        "ubicación del vídeo (fichero o enlace)",
        "decisión de guardado fuera del repo",
        "conformidad del valor observado con la referencia",
    ):
        assert key in fields7, f"falta el campo '{key}' en la sección 7"
        assert fields7[key].strip()


def test_video_questions_are_natural_english_non_kpi_and_cross_certified_tables():
    sections = _split_sections(_read_evidence())
    fields1 = _fields(sections[1])
    question1 = _strip_quotes(fields1["pregunta 1 (en, ee. uu., par de skills)"])
    question2 = _strip_quotes(fields1["pregunta 2 (en, españa, cloud)"])
    for question in (question1, question2):
        assert question.endswith("?")
        assert all(ord(char) < 128 for char in question)
        assert re.search(r"[A-Za-z]{3,}", question)

    lower1 = question1.lower()
    assert "most paired skills" in lower1
    assert "data engineer offers" in lower1
    assert "united states" in lower1

    lower2 = question2.lower()
    assert "data engineer offers" in lower2
    assert "spain" in lower2
    assert "cloud platform" in lower2
    assert "most requested" in lower2
    assert "python" not in lower2 and "sql" not in lower2
    for platform in ("aws", "azure", "gcp"):
        assert platform not in lower2

    # Non-KPI: declared in the evidence and absent from parity KPIs, metric
    # views and benchmark questions.
    assert fields1["kpi existente del informe/dashboard"].lower().startswith("no")
    parity = _read_parity()
    for kpi in parity["kpis"]:
        text = " ".join(
            str(kpi.get(key, "")) for key in ("id", "label", "definition")
        ).lower()
        assert "cloud platform" not in text
        assert "co-occurrence" not in text
        assert "paired skills" not in text
    for view_path in sorted((REAL_CONFIG / "metric_views").glob("*.json")):
        view = json.loads(view_path.read_text(encoding="utf-8"))
        for measure in view.get("measures", []):
            expression = measure.get("expr", "").lower()
            assert not (
                "'python'" in expression and "'sql'" in expression
            ), f"{view_path.name} no debe medir co-ocurrencia Python+SQL"
            assert "cloud_platform" not in measure.get("name", "").lower()
            assert "co_occurrence" not in measure.get("name", "").lower()
        for dimension in view.get("dimensions", []):
            assert dimension.get("name", "").lower() != "cloud_platform"
    benchmark = loader.load_json(QUESTIONS_PATH, "preguntas del benchmark")
    benchmark_en = {item["question"]["en"] for item in benchmark["questions"]}
    assert question1 not in benchmark_en
    assert question2 not in benchmark_en

    # Cross-table: certified gold tables present in the inventory with the
    # columns used by the joins.
    tables = {
        chunk.strip().strip("`")
        for chunk in re.split(r"[,\n]", fields1["tablas gold certificadas"])
        if chunk.strip()
    }
    assert REQUIRED_TABLES <= tables
    assert len(tables) >= 2
    certification = json.loads(CERTIFICATION_PATH.read_text(encoding="utf-8"))
    certified = {obj["name"] for obj in certification["objects"]}
    assert tables <= certified
    inventory = json.loads(GOLD_METADATA_PATH.read_text(encoding="utf-8"))["tables"]
    assert tables <= set(inventory)
    assert {"JobID", "Skill"} <= set(inventory["fact_offer_skills"]["columns"])
    assert "SkillName" in inventory["dim_skill_list"]["columns"]
    assert {
        "job_id",
        "role_category",
        "location_country",
    } <= set(inventory["fact_offers"]["columns"])

    joins = fields1["joins"].lower()
    assert re.search(r"jobid\s*=\s*[a-z_.]*job_id", joins)
    assert re.search(r"skill\s*=\s*[a-z_.]*skillname", joins)
    assert "a.skill < b.skill" in joins
    for platform in ("aws", "azure", "gcp"):
        assert platform in joins
    assert "count(distinct" in joins


def test_video_prompts_and_script_are_english_and_fit_60_90_seconds():
    sections = _split_sections(_read_evidence())
    fields2 = _fields(sections[2])
    prompt1 = _strip_quotes(fields2["prompt 1 (exacto)"])
    prompt2 = _strip_quotes(fields2["prompt 2 (exacto)"])
    assert prompt1 == PROMPT_1
    assert prompt2 == PROMPT_2

    parity = _read_parity()
    references = parity["reference_lists"]
    assert references[SKILL_PAIR_REF]["question"]["en"] == prompt1
    assert references[CLOUD_PLATFORM_REF]["question"]["en"] == prompt2
    for prompt in (prompt1, prompt2):
        assert prompt.endswith("?")
        assert all(ord(char) < 128 for char in prompt)
        assert re.search(r"[A-Za-z]{3,}", prompt)
    assert "prompt 1" in sections[2].lower()
    assert "prompt 2" in sections[2].lower()

    script_blocks = _code_blocks(sections[3], "text")
    assert len(script_blocks) == 1
    script = script_blocks[0]
    assert all(ord(char) < 128 for char in script)
    assert "60–90 s" in sections[3] or "60-90 s" in sections[3]
    assert prompt1 in script
    assert prompt2 in script
    assert "Python" in script and "SQL" in script
    assert "one hundred and thirteen" in script.lower() or "113" in script
    assert "AWS" in script and "Azure" in script and "GCP" in script
    lower_script = script.lower()
    assert "python and sql" in lower_script
    assert "aws leads with one hundred and forty-nine" in lower_script
    assert "one hundred and thirteen" in lower_script
    assert "one hundred and thirty-nine" in lower_script
    assert "eighty-two" in lower_script
    assert "one hundred and forty-nine" in lower_script
    assert "ask for both python and sql" not in lower_script
    for english_word in ("the", "and", "offers", "skills", "thanks"):
        assert re.search(r"\b" + english_word + r"\b", lower_script)
    for spanish_word in (
        "hola",
        "gracias",
        "ofertas",
        "habilidades",
        "pregunta",
        "español",
        "cierre",
    ):
        assert not re.search(r"\b" + spanish_word + r"\b", lower_script)

    spoken = re.sub(r"\[\d+:\d+\]\s*", "", script)
    spoken = re.sub(
        r"(?m)^(?:Opening|Unity Catalog|Metric view|Prompt one|Prompt two|Closing)\.\s*",
        "",
        spoken,
    )
    words = re.findall(r"[A-Za-z]+(?:['-][A-Za-z]+)*", spoken)
    assert 150 <= len(words) <= 195


def test_video_expected_values_and_reference_sql_match_parity():
    sections = _split_sections(_read_evidence())
    fields4 = _fields(sections[4])
    parity = _read_parity()
    assert parity["data_date"] == "2026-12-16"
    references = parity["reference_lists"]
    skill_ref = references[SKILL_PAIR_REF]
    cloud_ref = references[CLOUD_PLATFORM_REF]

    assert skill_ref["top_pair"] == ["Python", "SQL"]
    assert skill_ref["offers"] == 113
    assert skill_ref["tolerance"] == 0
    assert skill_ref["data_date"] == "2026-12-16"
    assert skill_ref["measured_from"] == "gold/pbi_export"
    assert skill_ref["tables"] == [
        "fact_offers",
        "fact_offer_skills",
        "dim_skill_list",
    ]
    assert skill_ref["context_offers"]["data_engineer_united_states"] == 433
    assert skill_ref["context_offers"]["with_at_least_two_catalogued_skills"] == 170
    assert (
        skill_ref["context_offers"][
            "with_at_least_two_skills_in_fact_offers_skills_array"
        ]
        == 189
    )
    assert skill_ref["offers"] == skill_ref["catalogued_ranking"][0]["offers"]
    assert skill_ref["catalogued_ranking"][0]["pair"] == ["Python", "SQL"]
    assert skill_ref["catalogued_ranking"][1] == {
        "rank": 2,
        "pair": ["ETL", "SQL"],
        "offers": 95,
    }

    assert cloud_ref["top_platform"] == "AWS"
    assert cloud_ref["offers"] == 149
    assert cloud_ref["tolerance"] == 0
    assert cloud_ref["data_date"] == "2026-12-16"
    assert cloud_ref["measured_from"] == "gold/pbi_export"
    assert cloud_ref["tables"] == [
        "fact_offers",
        "fact_offer_skills",
        "dim_skill_list",
    ]
    assert cloud_ref["context_offers"] == {"data_engineer_spain": 1354}
    assert cloud_ref["platform_counts"] == [
        {"rank": 1, "platform": "AWS", "offers": 149},
        {"rank": 2, "platform": "Azure", "offers": 139},
        {"rank": 3, "platform": "GCP", "offers": 82},
    ]
    assert cloud_ref["other_cloud_skills"] == [
        {"platform": "Databricks", "offers": 114},
        {"platform": "Snowflake", "offers": 64},
        {"platform": "Microsoft Fabric", "offers": 28},
    ]
    assert cloud_ref["filters"] == [
        {"dimension": "role_category", "operator": "=", "value": "Data Engineer"},
        {"dimension": "country", "operator": "=", "value": "Spain"},
        {
            "dimension": "skill",
            "operator": "in",
            "value": ["AWS", "Azure", "GCP"],
        },
    ]
    assert cloud_ref["joins"] == [
        "fact_offer_skills.JobID = fact_offers.job_id",
        "fact_offer_skills.Skill = dim_skill_list.SkillName",
    ]

    expected1 = fields4["valor esperado (prompt 1)"]
    expected2 = fields4["valor esperado (prompt 2)"]
    assert re.search(r"\bPython\b", expected1)
    assert re.search(r"\bSQL\b", expected1)
    assert re.search(r"\b113\b", expected1)
    assert re.search(r"\bAWS\b", expected2)
    assert re.search(r"\b149\b", expected2)
    assert re.search(r"\b1\s?354\b", expected2)
    assert fields4["respuesta esperada (prompt 1)"].strip() == "Python + SQL"
    assert fields4["recuento esperado (prompt 1)"].strip().startswith("113")
    assert fields4["respuesta esperada (prompt 2)"].strip() == "AWS"
    assert fields4["recuento esperado (prompt 2)"].strip().startswith("149")
    assert fields4["tolerancia (prompt 1)"].startswith("0")
    assert fields4["tolerancia (prompt 2)"].startswith("0")
    assert "2026-12-16" in fields4["snapshot y fuente"]
    assert "gold/pbi_export" in fields4["snapshot y fuente"]
    assert "video_question_skill_pair" in fields4["referencia (prompt 1)"]
    assert "parity.json" in fields4["referencia (prompt 1)"]
    assert "video_question_cloud_platform_spain" in fields4["referencia (prompt 2)"]
    assert "parity.json" in fields4["referencia (prompt 2)"]

    sql_blocks = _code_blocks(sections[4], "sql")
    assert len(sql_blocks) == 2
    sql1, sql2 = sql_blocks
    assert _normalize_sql(sql1) == _normalize_sql(skill_ref["sql"])
    assert _normalize_sql(sql2) == _normalize_sql(cloud_ref["sql"])

    for sql in (sql1, sql2):
        assert "job_offers.gold.fact_offers" in sql
        assert "job_offers.gold.fact_offer_skills" in sql
        assert "job_offers.gold.dim_skill_list" in sql
        assert "job_offers_dev" not in sql
        for token in re.findall(r"(?:FROM|JOIN)\s+([A-Za-z0-9_.]+)", sql):
            if token.startswith("job_offers."):
                assert token.startswith("job_offers.gold.")

    assert re.search(r"role_category\s*=\s*'Data Engineer'", sql1)
    assert re.search(r"location_country\s*=\s*'United States'", sql1)
    assert re.search(r"a\.Skill\s*<\s*b\.Skill", sql1)
    assert re.search(r"COUNT\(DISTINCT\s+[^)]*job_id\)", sql1)
    assert re.search(
        r"ORDER BY\s+offers\s+DESC\s*,\s*skill_a\s+ASC\s*,\s*skill_b\s+ASC", sql1
    )
    assert re.search(r"LIMIT\s+1\b", sql1)

    assert re.search(r"role_category\s*=\s*'Data Engineer'", sql2)
    assert re.search(r"location_country\s*=\s*'Spain'", sql2)
    assert re.search(
        r"fs\.Skill\s+IN\s*\(\s*'AWS'\s*,\s*'Azure'\s*,\s*'GCP'\s*\)", sql2
    )
    assert re.search(r"COUNT\(DISTINCT\s+fs\.JobID\)", sql2)
    assert re.search(r"GROUP BY\s+fs\.Skill\b", sql2)
    assert re.search(
        r"ORDER BY\s+COUNT\(DISTINCT\s+fs\.JobID\)\s+DESC\s*,\s*fs\.Skill\s+ASC",
        sql2,
    )
    assert "HAVING" not in sql2
    assert "'Python'" not in sql2 and "'SQL'" not in sql2
    assert "py_sql" not in sql2
    assert "LIMIT" not in sql2

    raw = _read_evidence()
    assert "DuckDB" in raw
    for value in (
        "433",
        "189",
        "170",
        "178",
        "113",
        "95",
        "1 354",
        "149",
        "139",
        "82",
        "114",
        "64",
        "28",
    ):
        assert value in raw, f"falta la medición '{value}' en la evidencia"


def test_video_observed_values_match_expected_and_parity_reference():
    sections = _split_sections(_read_evidence())
    fields7 = _fields(sections[7])
    fields4 = _fields(sections[4])
    parity = _read_parity()
    references = parity["reference_lists"]
    skill_ref = references[SKILL_PAIR_REF]
    cloud_ref = references[CLOUD_PLATFORM_REF]

    observed1 = fields7["valor observado (prompt 1)"]
    assert not _is_pending(observed1), "valor observado (prompt 1) pendiente"
    expected1 = fields4["valor esperado (prompt 1)"]
    for skill in skill_ref["top_pair"]:
        assert re.search(r"\b" + re.escape(skill) + r"\b", observed1)
        assert re.search(r"\b" + re.escape(skill) + r"\b", expected1)
    assert re.search(r"\b" + str(skill_ref["offers"]) + r"\b", observed1)
    assert re.search(r"\b" + str(skill_ref["offers"]) + r"\b", expected1)

    observed2 = fields7["valor observado (prompt 2)"]
    assert not _is_pending(observed2), "valor observado (prompt 2) pendiente"
    expected2 = fields4["valor esperado (prompt 2)"]
    assert re.search(r"\b" + re.escape(cloud_ref["top_platform"]) + r"\b", observed2)
    assert re.search(r"\b" + re.escape(cloud_ref["top_platform"]) + r"\b", expected2)
    assert re.search(r"\b" + str(cloud_ref["offers"]) + r"\b", observed2)
    assert re.search(r"\b" + str(cloud_ref["offers"]) + r"\b", expected2)

    conformance = fields7["conformidad del valor observado con la referencia"]
    assert not _is_pending(conformance), (
        "conformidad del valor observado pendiente"
    )
    assert re.search(r"(?i)(conform|coincid|verde)", conformance)


def test_video_duration_location_and_decision_are_recorded():
    sections = _split_sections(_read_evidence())
    fields7 = _fields(sections[7])

    duration = fields7["duración del vídeo"].strip()
    assert not _is_pending(duration), "duración del vídeo pendiente"
    match = re.match(r"^\s*(\d{1,3})\s*(?:s|seg|segundos)\b", duration, re.IGNORECASE)
    assert match, "la duración debe tener el formato 'NN s'"
    seconds = int(match.group(1))
    assert 60 <= seconds <= 90

    location = fields7["ubicación del vídeo (fichero o enlace)"].strip()
    assert not _is_pending(location), "ubicación del vídeo pendiente"
    assert len(location) >= 4
    assert not LOCAL_PATH_PATTERN.search(location)
    assert FORBIDDEN_TOKEN not in location.lower()

    decision = fields7["decisión de guardado fuera del repo"].strip()
    assert not _is_pending(decision), "decisión de guardado pendiente"
    assert re.search(
        r"(?i)(fuera del repo|fuera del repositorio|outside the repo)", decision
    )


def test_video_recording_checklist_is_complete():
    sections = _split_sections(_read_evidence())
    items = _checklist(sections[6])
    assert len(items) >= 8
    assert all(checked for checked, _ in items), (
        "hay ítems de la checklist de grabación sin completar"
    )
    text = " ".join(item.lower() for _, item in items)
    for keyword in (
        "warehouse",
        "stopped",
        "prompt 1",
        "prompt 2",
        "60",
        "90",
        "fuera del repo",
        "agregad",
        "usuario",
        "duración",
        "observad",
        "conforme",
        "coste",
    ):
        assert keyword in text, f"falta '{keyword}' en la checklist de grabación"


def test_video_privacy_checklist_and_evidence_are_sanitized():
    raw = _read_evidence()
    sections = _split_sections(raw)
    items = _checklist(sections[5])
    assert len(items) >= 5
    assert all(checked for checked, _ in items), (
        "hay ítems de la checklist de privacidad sin marcar"
    )
    text = " ".join(item.lower() for _, item in items)
    for keyword in (
        "agregad",
        "datos personales",
        "columna interna",
        "token",
        "sas",
        "usuario",
        "fuera del repo",
    ):
        assert keyword in text, f"falta '{keyword}' en la checklist de privacidad"

    assert FORBIDDEN_TOKEN not in raw.lower()
    for _, pattern in model.FORBIDDEN_COLUMN_PATTERNS:
        assert not pattern.search(raw)
    for rule_label, patterns in model.PRIVACY_RULES:
        for pattern in patterns:
            assert not pattern.search(raw), f"posible {rule_label} en t10-video.md"
    assert not LOCAL_PATH_PATTERN.search(raw)

    parity = _read_parity()
    reference_text = json.dumps(
        {
            key: parity["reference_lists"][key]
            for key in (SKILL_PAIR_REF, CLOUD_PLATFORM_REF)
        },
        ensure_ascii=False,
    )
    assert FORBIDDEN_TOKEN not in reference_text.lower()
    for rule_label, patterns in model.PRIVACY_RULES:
        for pattern in patterns:
            assert not pattern.search(reference_text), (
                f"posible {rule_label} en la referencia del vídeo"
            )


def test_docs_runbook_consolidated_manual_step_tracks_changes_and_budget():
    text = _read(RUNBOOK_PATH)
    section = _section(text, r"^### 9\.12 [^\n]*$")
    marker = re.search(
        r"(?im)^\*\*Consolidated manual step[^\n]*\*\*\s*$", section
    )
    assert marker is not None, (
        "RUNBOOK §9.12 no tiene el paso manual consolidado tras cambios de "
        "metric views, agente, 3 Pages o dominio aprobado"
    )
    step = section[marker.start():]
    normalized = re.sub(r"\s+", " ", step)
    required = (
        "render",
        "validate",
        "§9.11",
        "bundle validate -t dev",
        "bundle deploy -t dev",
        "bundle validate -t prod",
        "bundle deploy -t prod",
        "cli.py ddl --dry-run",
        "0 changes",
        "3 Pages",
        "domain",
        "REST",
        "read-only",
        "SQL windows",
        "STOPPED",
        "docs/costs.md",
        "≤ 2 €",
        "3 SQL windows",
    )
    missing = [token for token in required if token not in normalized]
    assert not missing, f"faltan conceptos en el paso manual consolidado: {missing}"

    for relative in (
        "databricks_notebooks/genie_ontology/",
        "README.md",
        "docs/DATA_SOURCES.md",
    ):
        assert relative in normalized, (
            f"el paso manual consolidado debe remitir a {relative}"
        )
    for relative in (
        "databricks_notebooks/genie_ontology/README.md",
        "docs/DATA_SOURCES.md",
        "docs/costs.md",
    ):
        target = REPO_ROOT / relative
        assert target.is_file() and target.stat().st_size > 0

    # No debe adelantar datos de T-10/T-11 (ventana SQL #3, vídeo o cierre).
    for token in ("T-10", "T-11", "t10-video", "t11-close"):
        assert token not in step, (
            f"el paso manual consolidado no debe fijar datos de {token}"
        )
    assert _privacy_hits(step) == []


def test_docs_data_sources_documents_genie_ontology_source_of_truth():
    text = _read(DATA_SOURCES_PATH)
    index_52 = text.find("### 5.2 ")
    index_53 = text.find("### 5.3 ")
    index_6 = text.find("## 6. Data quality")
    assert 0 <= index_52 < index_53 < index_6, (
        "la subsección 5.3 debe estar entre 5.2 y la sección 6"
    )
    section = _section(text, r"^### 5\.3 [^\n]*\(spec 016\)[^\n]*$")
    normalized = re.sub(r"\s+", " ", section)
    required = (
        "databricks_notebooks/genie_ontology/",
        "README.md",
        "6 metric views",
        "metric_views/",
        "talent_market_lens",
        "job_offers_dev.gold",
        "job_offers.gold",
        "3 Unity Catalog Pages",
        "domain",
        "system.certification_status = certified",
        "specs/016-Genie-Ontology/",
        "docs/ai/governance.md",
    )
    missing = [token for token in required if token not in normalized]
    assert not missing, f"faltan conceptos en DATA_SOURCES §5.3: {missing}"
    assert FORBIDDEN_TOKEN not in section.lower()
    assert _privacy_hits(section) == []


def test_costs_spec_016_section_tracks_budget_windows_and_invoice():
    text = _read(COSTS_PATH)
    section = _section(text, r"^## [^\n]*Spec 016[^\n]*$")
    normalized = re.sub(r"\s+", " ", section)
    for token in (
        "2 €",
        "0,43 €",
        "STOPPED",
        "factura real",
        "[NO VERIFICADO]",
        "genie_ontology",
        "T-05",
        "T-06",
        "T-07",
        "T-09",
        "T-10",
    ):
        assert token in normalized, (
            f"falta '{token}' en la sección de coste de la Spec 016"
        )
    assert re.search(r"(?i)ventanas? SQL", normalized)
    assert re.search(
        r"(?i)3 ventanas SQL|ventanas? SQL[^.]{0,80}\b3\b", normalized
    ), "la sección debe declarar el límite de 3 ventanas SQL"

    accumulations = [
        float(value.replace(",", "."))
        for value in re.findall(
            r"~\s*(\d+(?:[.,]\d+)?)\s*€\*{0,2}\s+de\s+2\s*€", normalized
        )
    ]
    assert accumulations, "no hay acumulados estimados de la spec 016"

    windows = [int(value) for value in re.findall(r"(\d+)\s*/\s*3\b", normalized)]
    assert windows, "no se documentan ventanas SQL consumidas (n/3)"

    deviation = "Desviación aprobada" in normalized
    if deviation:
        assert 4 in windows, (
            "la desviación aprobada debe documentar la 4.ª ventana (4/3): "
            f"{windows}"
        )
        assert max(windows) <= 4, (
            f"ventanas SQL consumidas superan la desviación aprobada (4): {windows}"
        )
        assert re.search(r"2,27\s*€", normalized), (
            "la desviación aprobada debe documentar el acumulado ~2,27 €"
        )
        assert max(accumulations) <= 2.27 + 1e-6, (
            f"acumulado estimado supera la desviación aprobada (~2,27 €): "
            f"{accumulations}"
        )
    else:
        assert max(windows) <= 3, (
            f"ventanas SQL consumidas superan 3 sin Desviación aprobada: {windows}"
        )
        assert max(accumulations) <= 2.0, (
            f"acumulado estimado supera 2 € sin Desviación aprobada: {accumulations}"
        )

    hits = _privacy_hits(section)
    assert hits == [], f"posible secreto o PII en la sección de coste: {hits}"


def test_convergence_matrix_has_all_rfs_and_is_valid_offline():
    assert CONVERGENCE_PATH.is_file()
    result = validate.check_convergence(CONVERGENCE_PATH, require_green=False)
    assert result["ok"] is True, result
    assert result["rows"] == 14
    assert result["missing"] == []
    assert result["invalid"] == []
    assert set(result["by_status"]) <= set(model.ALLOWED_STATES)
    assert sum(result["by_status"].values()) == 14
    assert set(model.REQUIRED_RFS) == {f"RF-{i}" for i in range(1, 15)}
    raw = _read(CONVERGENCE_PATH)
    for rf in model.REQUIRED_RFS:
        assert re.search(rf"(?m)^\|\s*{re.escape(rf)}\s*\|", raw), (
            f"falta la fila {rf} en convergence.md"
        )

    green = validate.check_convergence(CONVERGENCE_PATH, require_green=True)
    assert green["ok"] is True, green
    assert green["rows"] == 14
    assert green["missing"] == []
    assert green["invalid"] == []
    assert set(green["by_status"]) <= set(model.GREEN_STATES)
    assert sum(green["by_status"].values()) == 14
    assert green["by_status"].get("Desviación aprobada", 0) >= 1
    assert _privacy_hits(raw) == []
