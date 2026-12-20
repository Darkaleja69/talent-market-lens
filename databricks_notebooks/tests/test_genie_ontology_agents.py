"""Offline tests for the versioned Genie Agent configuration (agents/),
catalog domain declaration, bundle resource and deterministic serialized_space
v2 rendering (spec 016, T-06).

Standard library + pytest only; no Spark, no network, no SQL warehouse. The
repository configuration is real versioned content with no PII or secrets.
"""
import copy
import json
from pathlib import Path
import re
import shutil
import sys
import unicodedata

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from genie_ontology import agent_space, cli, loader, model, validate  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parents[2]
REAL_CONFIG = REPO_ROOT / "databricks_notebooks" / "genie_ontology"
VALID_FIXTURE = Path(__file__).resolve().parent / "fixtures" / "genie_ontology" / "valid"
AGENT_RESOURCE = REPO_ROOT / "resources" / "genie_ontology.genie_space.yml"
CATALOGS = (model.DEV_CATALOG, model.DEFAULT_CATALOG)
FORBIDDEN_TOKEN = "description" + "_clean"
HEX32_PATTERN = re.compile(r"^[0-9a-f]{32}$")


def _read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def _fold(text):
    """Lowercase ASCII-folded text for keyword assertions."""
    normalized = unicodedata.normalize("NFKD", str(text))
    stripped = "".join(char for char in normalized if not unicodedata.combining(char))
    return stripped.casefold()


def _real_bundle():
    return loader.load_config_dir(REAL_CONFIG)


def _space(catalog):
    return agent_space.build_space_from_bundle(_real_bundle(), catalog)


def _agent_files():
    agents = REAL_CONFIG / model.AGENTS_DIR
    return {
        "agent.json": _read_json(agents / "agent.json"),
        "joins.json": _read_json(agents / "joins.json"),
        "sample_questions.json": _read_json(agents / "sample_questions.json"),
        "instructions": (agents / "instructions.md").read_text(encoding="utf-8"),
    }


def _privacy_matches(text):
    matches = []
    for rule_label, patterns in model.PRIVACY_RULES:
        if any(pattern.search(text) for pattern in patterns):
            matches.append(rule_label)
    return matches


def _all_instruction_ids(space):
    instructions = space["instructions"]
    ids = [entry["id"] for entry in instructions.get("text_instructions", [])]
    for collection in ("example_question_sqls", "sql_functions", "join_specs"):
        ids.extend(entry["id"] for entry in instructions.get(collection, []))
    snippets = instructions.get("sql_snippets") or {}
    for kind in ("filters", "expressions", "measures"):
        ids.extend(entry["id"] for entry in snippets.get(kind, []))
    return ids


# --- agent configuration contract ------------------------------------------
def test_repo_agent_config_validates_and_uses_only_certified_gold_objects():
    report = validate.validate_directory(REAL_CONFIG, require_complete=False)
    assert report["ok"] is True, report["errors"]
    summary = report["summary"]
    assert "agents" in summary["sections_present"]
    assert "domains" in summary["sections_present"]
    assert summary["agent"] == "talent_market_lens"
    assert summary["agent_objects"] == 17
    assert summary["agent_objects"] <= model.AGENT_MAX_OBJECTS

    agent = _agent_files()["agent.json"]
    certification = _read_json(REAL_CONFIG / model.CERTIFICATION_FILE)
    certified_tables = sorted(
        obj["name"] for obj in certification["objects"] if obj["type"] == "table"
    )
    certified_views = sorted(
        obj["name"] for obj in certification["objects"] if obj["type"] == "metric_view"
    )
    declared_tables = agent["data_sources"]["tables"]
    declared_views = agent["data_sources"]["metric_views"]
    assert declared_tables == sorted(certified_tables)
    assert declared_views == sorted(certified_views)
    assert len(declared_tables) == 11
    assert len(declared_views) == 6
    assert "v_ai_review_sample" not in declared_tables
    assert len(set(declared_tables)) == len(declared_tables)
    assert len(set(declared_views)) == len(declared_views)
    for layer in model.FORBIDDEN_LAYERS:
        assert layer not in declared_tables
    assert agent["instructions_file"] == "instructions.md"
    assert agent["sample_questions_file"] == "sample_questions.json"
    assert agent["joins_file"] == "joins.json"
    assert agent["name"] == "talent_market_lens"
    assert agent["title"].strip()
    assert len(agent["description"]) >= 10


def test_agent_instructions_cover_routing_freshness_bilingual_filters_and_privacy():
    text = _agent_files()["instructions"]
    folded = _fold(text)
    assert len(text.strip()) >= 50
    assert len(text.strip()) <= model.AGENT_MAX_STRING_CHARS
    for keyword in ("the", "and", "answer", "snapshot", "filter"):
        assert re.search(r"\b" + keyword + r"\b", folded)

    # Routing to the certified metric views and gold tables.
    for view_name in _agent_files()["agent.json"]["data_sources"]["metric_views"]:
        assert view_name in text
    for table_name in ("fact_offers", "fact_offer_skills", "dim_skill_list", "dim_calendar"):
        assert table_name in text

    # Freshness, ES/EN usage, combined filters and cross-table recipes.
    assert "data_date" in text
    assert "spanish" in folded and "english" in folded
    assert "combine" in folded
    for dimension in (
        "role_category",
        "country",
        "posted_month",
        "skill",
        "company_name",
        "work_mode",
        "uses_ai",
    ):
        assert dimension in text
    assert "data engineer" in folded
    assert "python" in folded
    assert "sql" in folded
    assert "pair-grain" in folded
    assert "null" in folded and "never false" in folded
    assert "tolerance" in folded

    # Privacy: no forbidden column literal, no secrets/PII patterns.
    assert FORBIDDEN_TOKEN not in folded
    assert _privacy_matches(text) == []
    for name in model.FORBIDDEN_COLUMNS:
        assert not re.search(r"\b" + re.escape(name) + r"\b", text, re.IGNORECASE)


def test_agent_instructions_pin_canonical_country_values_and_rolling_last_month():
    text = _agent_files()["instructions"]
    folded = _fold(text)
    for canonical in ("`netherlands`", "`spain`", "data analyst & bi"):
        assert canonical in folded
    assert "never drop the country filter" in folded
    assert "never filter the `country` dimension with a spanish display name" in folded
    assert "posted_date > max(posted_date) - interval 30 days" in folded
    assert "never use `add_months`" in folded


def test_agent_sample_questions_are_bilingual_pairs_with_filter_and_cross_recipes():
    payload = _agent_files()["sample_questions.json"]
    questions = payload["questions"]
    assert len(questions) >= model.AGENT_SAMPLE_QUESTIONS_MIN
    assert len(questions) <= model.MAX_LIST_ITEMS
    folded_pairs = []
    for index, pair in enumerate(questions):
        assert set(pair) == {"es", "en"}
        for lang in model.SYNONYM_LANGS:
            text = pair[lang]
            assert 5 <= len(text.strip()) <= 500
            assert _privacy_matches(text) == []
            assert FORBIDDEN_TOKEN not in _fold(text)
        folded_pairs.append((_fold(pair["es"]), _fold(pair["en"])))
    assert len({pair for pair in folded_pairs}) == len(folded_pairs)

    def _has_pair(es_tokens, en_tokens):
        for es_text, en_text in folded_pairs:
            if all(token in es_text for token in es_tokens) and all(
                token in en_text for token in en_tokens
            ):
                return True
        return False

    # Role + country + month filter recipe.
    assert _has_pair(
        ["data engineer", "espana", "noviembre de 2026"],
        ["data engineer", "spain", "november 2026"],
    )
    # Skill + role + country (+ month) filter recipe.
    assert _has_pair(
        ["data engineer", "espana", "python"],
        ["data engineer", "spain", "python"],
    )
    # Company + skill cross-table recipe.
    assert _has_pair(
        ["empresa", "data analyst", "paises bajos", "sql"],
        ["company", "data analyst", "netherlands", "sql"],
    )
    # AI + remote + country recipe.
    assert _has_pair(
        ["ia", "remoto", "espana"],
        ["ai", "remote", "spain"],
    )
    # Every pair is translated: shared key entities appear in both languages.
    shared_tokens = (
        ("data engineer", "data engineer"),
        ("python", "python"),
        ("sql", "sql"),
        ("data analyst", "data analyst"),
    )
    for es_text, en_text in folded_pairs:
        if any(es_token in es_text for es_token, _ in shared_tokens):
            for es_token, en_token in shared_tokens:
                if es_token in es_text:
                    assert en_token in en_text


def test_agent_joins_declare_cardinality_and_existing_gold_columns():
    payload = _agent_files()["joins.json"]
    joins = payload["joins"]
    gold = loader.load_gold_metadata()
    inventory = {
        table: {column.lower() for column in data["columns"]}
        for table, data in gold["tables"].items()
    }
    agent = _agent_files()["agent.json"]
    declared = set(agent["data_sources"]["tables"]) | set(
        agent["data_sources"]["metric_views"]
    )
    assert joins
    names = set()
    for join in joins:
        assert set(join) == {
            "name",
            "left",
            "right",
            "on",
            "cardinality",
        }
        assert model.NAME_PATTERN.match(join["name"])
        assert join["name"] not in names
        names.add(join["name"])
        assert join["cardinality"] in model.AGENT_JOIN_CARDINALITIES
        assert join["cardinality"] in model.AGENT_JOIN_RELATIONSHIP_TYPES
        sides = {}
        for side_name in ("left", "right"):
            side = join[side_name]
            assert set(side) == {"type", "name"}
            assert side["type"] in model.AGENT_JOIN_SIDE_TYPES
            assert side["name"] in inventory
            assert side["name"] in declared
            sides[side["name"]] = side["name"]
        # Every alias.column reference in the condition must exist in gold.
        matches = list(
            re.finditer(
                r"([A-Za-z_][A-Za-z0-9_]*)\.([A-Za-z_][A-Za-z0-9_]*)",
                join["on"],
            )
        )
        assert matches
        referenced_aliases = set()
        for match in matches:
            alias, column = match.group(1), match.group(2)
            assert alias in sides
            referenced_aliases.add(alias)
            assert column.lower() in inventory[sides[alias]], (join["name"], column)
        assert referenced_aliases == set(sides)

    pairs = {
        (join["left"]["name"], join["right"]["name"], join["on"])
        for join in joins
    }
    assert (
        "fact_offer_skills",
        "fact_offers",
        "fact_offer_skills.JobID = fact_offers.job_id",
    ) in pairs
    assert (
        "fact_offer_skills",
        "dim_skill_list",
        "fact_offer_skills.Skill = dim_skill_list.SkillName",
    ) in pairs
    assert (
        "fact_offers",
        "dim_calendar",
        "fact_offers.posted_date = dim_calendar.Date",
    ) in pairs
    assert (
        "fact_offers",
        "companies_complete_catalog",
        "fact_offers.company_name = companies_complete_catalog.company_name",
    ) in pairs
    assert any(
        join["left"]["name"] == "fact_offer_skills_ai"
        and join["right"]["name"] == "fact_offers"
        for join in joins
    )
    assert any(
        join["left"]["name"] == "v_fact_offer_skills_all"
        and join["right"]["name"] == "dim_skill_list"
        for join in joins
    )


def test_domain_declaration_matches_certified_assets_and_agent():
    domains = _read_json(REAL_CONFIG / model.DOMAINS_FILE)
    assert domains["schema_version"] == model.SCHEMA_VERSION
    assert len(domains["domains"]) == 1
    domain = domains["domains"][0]
    assert domain["name"] == "job_offers"
    assert model.NAME_PATTERN.match(domain["tag_key"])
    assert domain["tag_key"] == "job_offers_domain"
    assert len(domain["description"].strip()) >= 10
    assert set(domain["synonyms"]) == set(model.SYNONYM_LANGS)
    assert all(domain["synonyms"][lang] for lang in model.SYNONYM_LANGS)
    objects = domain["objects"]
    catalog_objects = [obj for obj in objects if obj["type"] == "catalog"]
    assert catalog_objects == [
        {"type": "catalog", "name": model.CATALOG_PLACEHOLDER}
    ]
    assert [obj for obj in objects if obj["type"] == "schema"] == [
        {"type": "schema", "name": model.ALLOWED_LAYER}
    ]
    agent = _read_json(REAL_CONFIG / model.AGENT_FILE)
    agent_objects = [obj for obj in objects if obj["type"] == "agent"]
    assert agent_objects == [{"type": "agent", "name": agent["name"]}]
    certification = _read_json(REAL_CONFIG / model.CERTIFICATION_FILE)
    certified_tables = sorted(
        obj["name"] for obj in certification["objects"] if obj["type"] == "table"
    )
    certified_views = sorted(
        obj["name"] for obj in certification["objects"] if obj["type"] == "metric_view"
    )
    table_objects = sorted(
        obj["name"] for obj in objects if obj["type"] == "table"
    )
    view_objects = sorted(
        obj["name"] for obj in objects if obj["type"] == "metric_view"
    )
    assert table_objects == certified_tables
    assert view_objects == certified_views
    assert "v_ai_review_sample" not in table_objects
    for obj in objects:
        assert obj["type"] in model.DOMAIN_OBJECT_TYPES
        if obj["type"] == "table":
            assert obj["schema"] == model.ALLOWED_LAYER
        else:
            assert "schema" not in obj
        assert FORBIDDEN_TOKEN not in _fold(json.dumps(obj))
    report = validate.validate_directory(REAL_CONFIG, require_complete=False)
    assert report["summary"]["domains"] == ["job_offers"]
    assert report["summary"]["managed_objects"].count("domain:job_offers") == 1


def test_agent_files_and_domain_pass_privacy_scan():
    bundle = _real_bundle()
    scanned = {
        label: payload
        for label, payload in bundle.files.items()
        if label.startswith(model.AGENTS_DIR + "/") or label == model.DOMAINS_FILE
    }
    assert {
        "agents/agent.json",
        "agents/instructions.md",
        "agents/sample_questions.json",
        "agents/joins.json",
        "ontology/domains.json",
    } <= set(scanned)
    errors = []
    validate.check_privacy(scanned, errors)
    assert errors == []
    raw = "\n".join(
        payload if isinstance(payload, str) else json.dumps(payload, ensure_ascii=False)
        for payload in scanned.values()
    )
    assert FORBIDDEN_TOKEN not in _fold(raw)
    assert _privacy_matches(raw) == []


# --- serialized_space v2 generation ----------------------------------------
def test_serialized_space_v2_is_deterministic_with_ids_sorting_and_limits():
    bundle = _real_bundle()
    for catalog in CATALOGS:
        space = agent_space.build_serialized_space(
            bundle.agent,
            bundle.agent_instructions,
            bundle.agent_sample_questions,
            bundle.agent_joins,
            catalog,
        )
        again = agent_space.build_space_from_bundle(_real_bundle(), catalog)
        assert space == again
        assert agent_space.check_serialized_space(space) == []
        assert space["version"] == model.AGENT_SPACE_VERSION == 2
        assert agent_space.render_serialized_space(space) == (
            agent_space.render_serialized_space(again)
        )
        rendered = agent_space.render_serialized_space(space)
        assert rendered.endswith("\n")
        assert json.loads(rendered) == space
        compact = agent_space.serialized_space_json(space)
        assert json.loads(compact) == space
        assert "\n" not in compact

        tables = space["data_sources"]["tables"]
        metric_views = space["data_sources"]["metric_views"]
        assert len(tables) == 11
        assert len(metric_views) == 6
        assert len(tables) + len(metric_views) == 17 <= model.AGENT_MAX_OBJECTS
        for entries in (tables, metric_views):
            identifiers = [entry["identifier"] for entry in entries]
            assert identifiers == sorted(identifiers)
            assert len(set(identifiers)) == len(identifiers)
            for identifier in identifiers:
                parts = identifier.split(".")
                assert len(parts) == 3
                assert parts[0] == catalog
                assert parts[1] == "gold"
                assert parts[2]
                assert parts[2] not in ("v_ai_review_sample",)
            assert all(
                part not in ("bronze", "silver", "ops")
                for identifier in identifiers
                for part in identifier.split(".")
            )

        sample_questions = space["config"]["sample_questions"]
        assert len(sample_questions) == (
            2 * len(bundle.agent_sample_questions["questions"])
        )
        assert len(sample_questions) >= 2 * model.AGENT_SAMPLE_QUESTIONS_MIN
        sample_ids = [entry["id"] for entry in sample_questions]
        assert sample_ids == sorted(sample_ids)
        assert len(set(sample_ids)) == len(sample_ids)
        assert all(HEX32_PATTERN.match(entry_id) for entry_id in sample_ids)
        for entry in sample_questions:
            assert set(entry) == {"id", "question"}
            assert isinstance(entry["question"], list) and entry["question"]
            assert all(isinstance(item, str) and item.strip() for item in entry["question"])
        all_question_text = {entry["question"][0] for entry in sample_questions}
        for pair in bundle.agent_sample_questions["questions"]:
            assert pair["es"].strip() in all_question_text
            assert pair["en"].strip() in all_question_text

        text_instructions = space["instructions"]["text_instructions"]
        assert len(text_instructions) == 1
        assert HEX32_PATTERN.match(text_instructions[0]["id"])
        assert text_instructions[0]["content"] == [bundle.agent_instructions.strip()]

        join_specs = space["instructions"]["join_specs"]
        assert len(join_specs) == len(bundle.agent_joins["joins"])
        join_ids = [entry["id"] for entry in join_specs]
        assert join_ids == sorted(join_ids)
        assert len(set(join_ids)) == len(join_ids)
        assert all(HEX32_PATTERN.match(entry_id) for entry_id in join_ids)
        cardinalities = [
            join["cardinality"] for join in bundle.agent_joins["joins"]
        ]
        expected_annotations = {
            "--rt=" + model.AGENT_JOIN_RELATIONSHIP_TYPES[cardinality] + "--"
            for cardinality in cardinalities
        }
        for spec in join_specs:
            assert set(spec) == {"id", "left", "right", "sql"}
            for side_name in ("left", "right"):
                side = spec[side_name]
                assert set(side) == {"identifier", "alias"}
                assert side["identifier"].startswith(f"{catalog}.gold.")
                assert side["alias"] == side["identifier"].split(".")[-1]
            assert isinstance(spec["sql"], list) and len(spec["sql"]) == 2
            assert "`." in spec["sql"][0]
            assert "` = `" in spec["sql"][0]
            assert spec["sql"][1] in expected_annotations
            assert re.fullmatch(
                r"--rt=FROM_RELATIONSHIP_TYPE_"
                r"(MANY_TO_ONE|ONE_TO_MANY|ONE_TO_ONE|MANY_TO_MANY)--",
                spec["sql"][1],
            )
        assert {spec["sql"][1] for spec in join_specs} == expected_annotations
        instruction_ids = _all_instruction_ids(space)
        assert len(set(instruction_ids)) == len(instruction_ids)
        assert all(HEX32_PATTERN.match(entry_id) for entry_id in instruction_ids)
        assert set(sample_ids).isdisjoint(set(instruction_ids))
        assert set(join_ids) <= set(instruction_ids)


def test_serialized_space_for_both_catalogs_share_source_and_only_resolve_catalog():
    dev_space = _space(model.DEV_CATALOG)
    prod_space = _space(model.DEFAULT_CATALOG)
    assert dev_space["config"] == prod_space["config"]
    assert (
        dev_space["instructions"]["text_instructions"]
        == prod_space["instructions"]["text_instructions"]
    )

    def _rewritten(entries, source_catalog, target_catalog):
        prefix = source_catalog + ".gold."
        return [
            {"identifier": target_catalog + ".gold." + entry["identifier"][len(prefix):]}
            for entry in entries
        ]

    assert dev_space["data_sources"]["tables"] == _rewritten(
        prod_space["data_sources"]["tables"], model.DEFAULT_CATALOG, model.DEV_CATALOG
    )
    assert dev_space["data_sources"]["metric_views"] == _rewritten(
        prod_space["data_sources"]["metric_views"],
        model.DEFAULT_CATALOG,
        model.DEV_CATALOG,
    )
    assert len(dev_space["instructions"]["join_specs"]) == len(
        prod_space["instructions"]["join_specs"]
    )
    for dev_spec, prod_spec in zip(
        dev_space["instructions"]["join_specs"],
        prod_space["instructions"]["join_specs"],
    ):
        assert dev_spec["id"] == prod_spec["id"]
        assert dev_spec["sql"] == prod_spec["sql"]
        for side_name in ("left", "right"):
            assert dev_spec[side_name]["alias"] == prod_spec[side_name]["alias"]
            alias = dev_spec[side_name]["alias"]
            assert dev_spec[side_name]["identifier"] == (
                f"{model.DEV_CATALOG}.gold.{alias}"
            )
            assert prod_spec[side_name]["identifier"] == (
                f"{model.DEFAULT_CATALOG}.gold.{alias}"
            )
    for entry in dev_space["data_sources"]["tables"] + dev_space["data_sources"]["metric_views"]:
        assert entry["identifier"].split(".")[0] == model.DEV_CATALOG
    for entry in prod_space["data_sources"]["tables"] + prod_space["data_sources"]["metric_views"]:
        assert entry["identifier"].split(".")[0] == model.DEFAULT_CATALOG
    for spec in prod_space["instructions"]["join_specs"]:
        assert spec["left"]["identifier"].startswith(model.DEFAULT_CATALOG + ".gold.")
        assert spec["right"]["identifier"].startswith(model.DEFAULT_CATALOG + ".gold.")
    # Deterministic IDs depend on the configuration, not on the environment.
    assert [entry["id"] for entry in dev_space["config"]["sample_questions"]] == [
        entry["id"] for entry in prod_space["config"]["sample_questions"]
    ]
    assert [entry["id"] for entry in dev_space["instructions"]["join_specs"]] == [
        entry["id"] for entry in prod_space["instructions"]["join_specs"]
    ]
    assert dev_space["instructions"]["text_instructions"][0]["id"] == (
        prod_space["instructions"]["text_instructions"][0]["id"]
    )


def test_serialized_space_checker_rejects_invalid_shape_ids_sorting_and_privacy():
    base = _space(model.DEV_CATALOG)

    space = copy.deepcopy(base)
    space["version"] = 1
    assert any("version" in error for error in agent_space.check_serialized_space(space))

    space = copy.deepcopy(base)
    space["config"]["sample_questions"][0]["id"] = "ABC"
    space["config"]["sample_questions"][1]["id"] = space["config"]["sample_questions"][0]["id"]
    errors = agent_space.check_serialized_space(space)
    assert any("id" in error for error in errors)

    space = copy.deepcopy(base)
    space["data_sources"]["tables"] = list(reversed(space["data_sources"]["tables"]))
    errors = agent_space.check_serialized_space(space)
    assert any("ordenados" in error for error in errors)

    space = copy.deepcopy(base)
    space["data_sources"]["tables"].append(
        {"identifier": f"{model.DEV_CATALOG}.bronze.fact_offers"}
    )
    space["data_sources"]["tables"].sort(key=lambda item: item["identifier"])
    errors = agent_space.check_serialized_space(space)
    assert any("capa" in error for error in errors)

    space = copy.deepcopy(base)
    space["data_sources"]["tables"] = [
        {"identifier": f"{model.DEV_CATALOG}.gold.extra_{index:03d}"}
        for index in range(model.AGENT_MAX_OBJECTS + 1)
    ]
    errors = agent_space.check_serialized_space(space)
    assert any("límite del producto" in error for error in errors)

    space = copy.deepcopy(base)
    space["instructions"]["join_specs"][0]["sql"] = ["`a`.`b` = `c`.`d`"]
    errors = agent_space.check_serialized_space(space)
    assert any("exactamente 2 elementos" in error for error in errors)

    space = copy.deepcopy(base)
    space["instructions"]["join_specs"][0]["sql"][1] = "--rt=WRONG--"
    errors = agent_space.check_serialized_space(space)
    assert any("FROM_RELATIONSHIP_TYPE" in error for error in errors)

    space = copy.deepcopy(base)
    extra = copy.deepcopy(space["instructions"]["text_instructions"][0])
    extra["id"] = "0123456789abcdef0123456789abcdef"
    space["instructions"]["text_instructions"].append(extra)
    space["instructions"]["text_instructions"].sort(key=lambda item: item["id"])
    errors = agent_space.check_serialized_space(space)
    assert any("como máximo" in error for error in errors)

    space = copy.deepcopy(base)
    space["instructions"]["text_instructions"][0]["content"] = [
        "Contact the team at someone@example.com about the " + FORBIDDEN_TOKEN
    ]
    errors = agent_space.check_serialized_space(space)
    assert any("privacidad" in error for error in errors)
    assert all("someone@example.com" not in error for error in errors)
    assert all(FORBIDDEN_TOKEN not in error for error in errors)


def test_serialized_space_checker_returns_validation_errors_for_non_list_collections():
    base = _space(model.DEV_CATALOG)

    join_specs_scalar = copy.deepcopy(base)
    join_specs_scalar["instructions"]["join_specs"] = 5

    benchmarks_scalar = copy.deepcopy(base)
    benchmarks_scalar["benchmarks"] = {"questions": 5}

    sample_questions_scalar = copy.deepcopy(base)
    sample_questions_scalar["config"]["sample_questions"] = 5

    text_instructions_scalar = copy.deepcopy(base)
    text_instructions_scalar["instructions"]["text_instructions"] = 5

    sql_snippets_scalar = copy.deepcopy(base)
    sql_snippets_scalar["instructions"]["sql_snippets"] = {"filters": 5}

    data_sources_scalar = copy.deepcopy(base)
    data_sources_scalar["data_sources"] = {"tables": 5, "metric_views": "not-a-list"}

    cases = [
        (join_specs_scalar, "instructions.join_specs: debe ser una lista"),
        (benchmarks_scalar, "benchmarks.questions: debe ser una lista"),
        (sample_questions_scalar, "config.sample_questions: debe ser una lista"),
        (text_instructions_scalar, "instructions.text_instructions: debe ser una lista"),
        (sql_snippets_scalar, "instructions.sql_snippets.filters: debe ser una lista"),
        (data_sources_scalar, "data_sources.tables: debe ser una lista no vacía"),
        (data_sources_scalar, "data_sources.metric_views: debe ser una lista no vacía"),
    ]
    for space, expected in cases:
        errors = agent_space.check_serialized_space(space)
        assert any(expected in error for error in errors), (expected, errors)


def test_quote_join_condition_backticks_aliases_and_rejects_unknown_aliases():
    assert agent_space.quote_join_condition(
        "fact_offer_skills.JobID = fact_offers.job_id",
        "fact_offer_skills",
        "fact_offers",
    ) == "`fact_offer_skills`.`JobID` = `fact_offers`.`job_id`"
    with pytest.raises(ValueError):
        agent_space.quote_join_condition(
            "ghost.JobID = fact_offers.job_id",
            "fact_offer_skills",
            "fact_offers",
        )
    with pytest.raises(ValueError):
        agent_space.quote_join_condition(
            "fact_offers.job_id = fact_offers.job_id",
            "fact_offer_skills",
            "fact_offers",
        )
    with pytest.raises(ValueError):
        agent_space.quote_join_condition("fact_offers.job_id", "", "fact_offers")


def test_generator_works_on_valid_fixture_without_network():
    bundle = loader.load_config_dir(VALID_FIXTURE)
    space = agent_space.build_space_from_bundle(bundle, model.DEV_CATALOG)
    assert agent_space.check_serialized_space(space) == []
    assert space["version"] == 2
    assert len(space["data_sources"]["tables"]) == 3
    assert len(space["data_sources"]["metric_views"]) == 5
    assert len(space["config"]["sample_questions"]) == 8


# --- versioned artifacts, CLI and bundle resource --------------------------
def test_versioned_geniespace_files_are_synced_and_cli_agents_checks_them(tmp_path, capsys):
    for catalog in CATALOGS:
        target = agent_space.space_file_path(REAL_CONFIG, catalog)
        assert target.is_file()
        assert target.name == f"{catalog}.geniespace.json"
        expected = agent_space.render_serialized_space(_space(catalog))
        existing = target.read_text(encoding="utf-8")
        assert agent_space.normalize_space_text(existing) == expected
        assert json.loads(existing) == _space(catalog)
        assert model.AGENT_SPACES_DIR in str(target.parent).replace("\\", "/")

    assert (
        cli.main(
            [
                "agents",
                "--config-dir",
                str(REAL_CONFIG),
                "--catalog",
                "all",
                "--check",
            ]
        )
        == 0
    )
    for catalog in CATALOGS:
        assert (
            cli.main(
                [
                    "agents",
                    "--config-dir",
                    str(REAL_CONFIG),
                    "--catalog",
                    catalog,
                    "--check",
                ]
            )
            == 0
        )
    capsys.readouterr()

    config_dir = tmp_path / "config"
    shutil.copytree(REAL_CONFIG, config_dir)
    spaces_dir = config_dir / model.AGENT_SPACES_DIR
    shutil.rmtree(spaces_dir)
    assert (
        cli.main(
            [
                "agents",
                "--config-dir",
                str(config_dir),
                "--catalog",
                "all",
            ]
        )
        == 0
    )
    regenerated = {}
    for catalog in CATALOGS:
        target = agent_space.space_file_path(config_dir, catalog)
        assert target.is_file()
        regenerated[catalog] = target.read_text(encoding="utf-8")
        assert regenerated[catalog] == agent_space.normalize_space_text(
            agent_space.render_serialized_space(_space(catalog))
        )
    assert (
        cli.main(
            [
                "agents",
                "--config-dir",
                str(config_dir),
                "--catalog",
                "all",
                "--check",
            ]
        )
        == 0
    )

    target = agent_space.space_file_path(config_dir, model.DEV_CATALOG)
    target.write_text(regenerated[model.DEV_CATALOG] + " ", encoding="utf-8")
    assert (
        cli.main(
            [
                "agents",
                "--config-dir",
                str(config_dir),
                "--catalog",
                model.DEV_CATALOG,
                "--check",
            ]
        )
        == 1
    )
    target.unlink()
    assert (
        cli.main(
            [
                "agents",
                "--config-dir",
                str(config_dir),
                "--catalog",
                model.DEV_CATALOG,
                "--check",
            ]
        )
        == 1
    )
    assert (
        cli.main(
            [
                "agents",
                "--config-dir",
                str(config_dir),
                "--catalog",
                "bad-catalog",
            ]
        )
        == 2
    )


def test_genie_space_bundle_resource_is_versioned_as_code():
    text = AGENT_RESOURCE.read_text(encoding="utf-8")
    agent = _agent_files()["agent.json"]
    assert "genie_spaces:" in text
    assert "talent_market_lens:" in text
    assert f"title: {agent['title']}" in text
    assert f"description: {agent['description']}" in text
    assert re.search(r"warehouse_id:\s*[0-9a-f]{16}\b", text)
    assert "parent_path: /Workspace/Users/${workspace.current_user.userName}" in text
    assert (
        "file_path: ../databricks_notebooks/genie_ontology/agents/spaces/"
        "${var.catalog}.geniespace.json"
    ) in text
    assert "serialized_space:" not in text
    lowered = text.lower()
    assert "password" not in lowered
    assert "token" not in lowered
    assert "secret" not in lowered
    assert "schedule" not in lowered
    assert _privacy_matches(text) == []
    assert FORBIDDEN_TOKEN not in _fold(text)

    file_path_line = next(
        line for line in text.splitlines() if line.strip().startswith("file_path:")
    )
    template = file_path_line.split("file_path:", 1)[1].strip()
    for catalog in CATALOGS:
        relative = template.replace("${var.catalog}", catalog)
        resolved = (AGENT_RESOURCE.parent / relative).resolve()
        assert resolved == agent_space.space_file_path(REAL_CONFIG, catalog).resolve()
        assert resolved.is_file()


def test_real_config_sections_do_not_include_unexpected_legacy_warnings():
    report = validate.validate_directory(REAL_CONFIG, require_complete=False)
    assert report["ok"] is True, report["errors"]
    assert report["summary"]["sections_missing"] == []
    assert report["warnings"] == []
    assert report["summary"]["agent_objects"] <= model.AGENT_MAX_OBJECTS


def test_serialized_space_checker_requires_quoted_join_aliases_and_expected_catalog():
    base = _space(model.DEFAULT_CATALOG)
    assert (
        agent_space.check_serialized_space(
            base, expected_catalog=model.DEFAULT_CATALOG
        )
        == []
    )

    errors = agent_space.check_serialized_space(
        base, expected_catalog=model.DEV_CATALOG
    )
    assert any("catálogo del identificador" in error for error in errors)

    space = copy.deepcopy(base)
    space["instructions"]["join_specs"][0]["sql"][0] = (
        "fact_offer_skills.JobID = fact_offers.job_id"
    )
    errors = agent_space.check_serialized_space(space)
    assert any("backticks" in error for error in errors)

    space = copy.deepcopy(base)
    space["instructions"]["join_specs"][0]["left"]["alias"] = "wrong_alias"
    errors = agent_space.check_serialized_space(space)
    assert any("alias" in error for error in errors)


def test_prod_agent_space_objects_are_certified_gold_without_dev_or_non_gold_layers():
    prod_space = _space(model.DEFAULT_CATALOG)
    prod_path = agent_space.space_file_path(REAL_CONFIG, model.DEFAULT_CATALOG)
    assert prod_path.name == "job_offers.geniespace.json"
    versioned = _read_json(prod_path)
    assert versioned == prod_space
    assert (
        agent_space.check_serialized_space(
            versioned, expected_catalog=model.DEFAULT_CATALOG
        )
        == []
    )

    tables = [entry["identifier"] for entry in versioned["data_sources"]["tables"]]
    metric_views = [
        entry["identifier"] for entry in versioned["data_sources"]["metric_views"]
    ]
    identifiers = tables + metric_views
    assert len(tables) == 11
    assert len(metric_views) == 6
    assert len(identifiers) == 17 <= model.AGENT_MAX_OBJECTS
    assert tables == sorted(tables)
    assert metric_views == sorted(metric_views)
    assert all(identifier.startswith("job_offers.gold.") for identifier in identifiers)
    assert all(
        part not in model.FORBIDDEN_LAYERS
        for identifier in identifiers
        for part in identifier.split(".")
    )
    assert all("job_offers_dev" not in identifier for identifier in identifiers)
    assert all("v_ai_review_sample" not in identifier for identifier in identifiers)

    certification = _read_json(REAL_CONFIG / model.CERTIFICATION_FILE)
    expected_tables = sorted(
        obj["name"] for obj in certification["objects"] if obj["type"] == "table"
    )
    expected_views = sorted(
        obj["name"] for obj in certification["objects"] if obj["type"] == "metric_view"
    )
    assert sorted(identifier.split(".")[-1] for identifier in tables) == expected_tables
    assert (
        sorted(identifier.split(".")[-1] for identifier in metric_views)
        == expected_views
    )

    assert versioned["version"] == model.AGENT_SPACE_VERSION
    assert len(versioned["config"]["sample_questions"]) == 12
    text_instructions = versioned["instructions"]["text_instructions"]
    assert len(text_instructions) == 1
    assert text_instructions[0]["content"] == [
        _agent_files()["instructions"].strip()
    ]
    join_specs = versioned["instructions"]["join_specs"]
    assert len(join_specs) == 12
    for spec in join_specs:
        assert "`." in spec["sql"][0]
        assert spec["sql"][1] == "--rt=FROM_RELATIONSHIP_TYPE_MANY_TO_ONE--"
        for side_name in ("left", "right"):
            assert spec[side_name]["identifier"].startswith("job_offers.gold.")

    serialized = json.dumps(versioned, ensure_ascii=False)
    assert FORBIDDEN_TOKEN not in _fold(serialized)
    content = "\n".join(
        text for _, text in agent_space._iter_content_strings(versioned, "")
    )
    assert _privacy_matches(content) == []


def test_prod_agent_space_shares_source_with_dev_except_catalog_and_matches_evidence_fields():
    dev_space = _space(model.DEV_CATALOG)
    prod_space = _space(model.DEFAULT_CATALOG)

    assert prod_space["version"] == dev_space["version"] == model.AGENT_SPACE_VERSION
    assert prod_space["config"] == dev_space["config"]
    assert (
        prod_space["instructions"]["text_instructions"]
        == dev_space["instructions"]["text_instructions"]
    )
    dev_specs = dev_space["instructions"]["join_specs"]
    prod_specs = prod_space["instructions"]["join_specs"]
    assert len(dev_specs) == len(prod_specs) == 12
    for dev_spec, prod_spec in zip(dev_specs, prod_specs):
        assert dev_spec["id"] == prod_spec["id"]
        assert dev_spec["sql"] == prod_spec["sql"]
        for side_name in ("left", "right"):
            assert dev_spec[side_name]["alias"] == prod_spec[side_name]["alias"]
            alias = dev_spec[side_name]["alias"]
            assert dev_spec[side_name]["identifier"] == f"{model.DEV_CATALOG}.gold.{alias}"
            assert prod_spec[side_name]["identifier"] == f"{model.DEFAULT_CATALOG}.gold.{alias}"

    def _without_catalog(entries, catalog):
        prefix = catalog + ".gold."
        assert all(entry["identifier"].startswith(prefix) for entry in entries)
        return [entry["identifier"][len(prefix):] for entry in entries]

    assert _without_catalog(
        prod_space["data_sources"]["tables"], model.DEFAULT_CATALOG
    ) == _without_catalog(dev_space["data_sources"]["tables"], model.DEV_CATALOG)
    assert _without_catalog(
        prod_space["data_sources"]["metric_views"], model.DEFAULT_CATALOG
    ) == _without_catalog(
        dev_space["data_sources"]["metric_views"], model.DEV_CATALOG
    )

    for spec in prod_space["instructions"]["join_specs"]:
        for side_name in ("left", "right"):
            assert spec[side_name]["identifier"].startswith("job_offers.gold.")

    resource = AGENT_RESOURCE.read_text(encoding="utf-8")
    assert "talent_market_lens:" in resource
    assert "file_path: ../databricks_notebooks/genie_ontology/agents/spaces/${var.catalog}.geniespace.json" in resource

    evidence_path = (
        REPO_ROOT
        / "specs"
        / "016-Genie-Ontology"
        / "evidence"
        / "t08-prod-agent.md"
    )
    assert evidence_path.is_file()
    evidence = evidence_path.read_text(encoding="utf-8")
    folded = _fold(evidence)
    for expected in (
        "t-08",
        "talent market lens",
        "job_offers.gold.*",
        "17 identificadores",
        "12 sample_questions",
        "12 join_specs",
        "many_to_one",
        "published",
        "job-offers",
        "stopped",
        "rc=0",
        "0 €",
    ):
        assert expected in folded, expected
    assert FORBIDDEN_TOKEN not in folded
    assert _privacy_matches(evidence) == []
