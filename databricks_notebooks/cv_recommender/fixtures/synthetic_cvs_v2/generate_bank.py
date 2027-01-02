"""Deterministic synthetic CV bank v2 generator (spec 017, T-14).

Pure standard library, offline, no clock and no network. Re-running the script
rewrites ``manifest.json`` and ``cvs.jsonl`` byte-identically (canonical JSON,
no timestamps). Distribution reference: the pseudonymized real-corpus fixture
in ``../real_corpus/profiles.jsonl`` and its ``manifest.json``:

* role, country, seniority and per-role skill frequencies come from the 600
  real structured profiles (``Mid-Senior`` -> ``Mid``, ``Intern`` -> ``Junior``
  and ``Unknown`` dropped; country uses the five observed countries without
  ``Europe`` / ``(Not specified)``);
* languages (ES/EN/bilingual), styles and abstention cases are not structured
  fields of the real corpus, so fixed documented targets are used; the real
  salary coverage (35.17 %) is mirrored as the share of CVs that declare a
  ``min_salary_eur`` preference;
* every CV is synthetic, generic and PII-free (no e-mail, phone, URL, path,
  company or address; only generic ``Candidate NNN`` labels).

Texts are rendered in ten documented styles (prose, bullets, ats_compact,
short, long, noisy, negations, mixed, career_change, multirole) with
ES/EN/bilingual variants, some out-of-catalog market skills (dbt, Kafka,
PostgreSQL...), abbreviations (k8s, powerbi, sklearn, postgres, ml, dl, nlp,
etl...), v1 canonical skills in negative context (negations), varied skill
ordering/format (alphabetical, reverse, category order, role-priority order;
ATS columns) and career-change / multirole trajectories. ``expected_skills``
is the canonical v1 extraction of the rendered text and the manifest declares
``taxonomy_version: "v1"`` (the taxonomy active in the job while v2 stays
opt-in until T-15/T-17), so the bank stays valid under the declared taxonomy
while the v2 extraction finds more occurrences (validated offline, see
evidence).
"""
from __future__ import annotations

import collections
import hashlib
import json
import math
import sys
import textwrap
from pathlib import Path

SCRIPT_PATH = Path(__file__).resolve()
OUTPUT_DIR = SCRIPT_PATH.parent
REAL_CORPUS_DIR = SCRIPT_PATH.parents[1] / "real_corpus"
PACKAGE_DIR = SCRIPT_PATH.parents[2]
NOTEBOOKS_DIR = SCRIPT_PATH.parents[3]
if str(NOTEBOOKS_DIR) not in sys.path:
    sys.path.insert(0, str(NOTEBOOKS_DIR))

from cv_recommender import extract, taxonomy  # noqa: E402

BANK_VERSION = "synthetic_cvs_v2"
GENERATOR_VERSION = "synthetic_cvs_v2_generator_v2"
HOLDOUT_SEED = 20270102
CVS_FILE = "cvs.jsonl"
# ``expected_skills`` are canonical labels under the active v1 taxonomy (the
# job keeps taxonomy_version="v1" until features_v2/calibration activates v2);
# the manifest field declares the taxonomy that labels/expectations use.
TAXONOMY_VERSION = "v1"
RELEVANCE_RULE = "skills_role_bounded_v1"
EVAL_SPLITS = ["calibration", "validation"]
SPLIT_SIZES = {"calibration": 200, "validation": 100, "test": 100}
SPLIT_NEGATIVES = {
    "calibration": {"ood": 12, "no_signal": 13},
    "validation": {"ood": 6, "no_signal": 7},
    "test": {"ood": 6, "no_signal": 6},
}
SPLIT_LANGUAGES = {
    "calibration": {"es": 70, "en": 70, "bilingual": 60},
    "validation": {"es": 35, "en": 35, "bilingual": 30},
    "test": {"es": 35, "en": 35, "bilingual": 30},
}
BASE_STYLES = (
    "prose",
    "bullets",
    "ats_compact",
    "short",
    "long",
    "noisy",
    "negations",
    "mixed",
)
SPECIAL_STYLES = ("career_change", "multirole")
STYLES = BASE_STYLES + SPECIAL_STYLES
NEGATIVE_STYLES = ("prose", "bullets", "ats_compact", "short", "long", "noisy", "mixed")
ORDER_SCHEMES = ("alpha", "reverse", "category", "role_priority")
SENIORITY_MAP = {
    "Senior": "Senior",
    "Mid-Senior": "Mid",
    "Junior": "Junior",
    "Intern": "Junior",
    "Executive": "Executive",
}
SENIORITY_BANDS = {
    "Junior": (0, 2),
    "Mid": (2, 5),
    "Senior": (5, 10),
    "Executive": (10, 15),
}
WORK_MODES = ("Remote", "Hybrid", "On-site")
SALARY_LEVELS = (35000, 45000, 60000, 75000, 90000)
ES_SURFACES = {
    "Machine Learning": "aprendizaje automatico",
    "Deep Learning": "aprendizaje profundo",
    "NLP": "procesamiento del lenguaje natural",
    "Statistics": "estadistica",
    "English": "ingles",
    "Spanish": "espanol",
}
# Market skills present in taxonomy v2 only; their surfaces do not collide with
# v1 aliases so v1 extraction ignores them while v2 extraction recognizes them.
V2_ONLY_EXTRAS = (
    "dbt",
    "Apache Kafka",
    "Amazon Redshift",
    "PostgreSQL",
    "MySQL",
    "MongoDB",
    "NoSQL",
    "Elasticsearch",
    "Redis",
    "MLflow",
    "Scikit-learn",
    "XGBoost",
    "LangChain",
    "RAG",
    "Prompt Engineering",
    "MLOps",
    "Data Modeling",
    "Data Warehousing",
    "Data Quality",
    "Data Governance",
    "Hugging Face",
    "Vector Databases",
    "Apache Flink",
    "Apache Hive",
    "Delta Lake",
    "Qlik",
    "Alteryx",
    "MicroStrategy",
    "SSIS",
    "Power Query",
    "Datadog",
    "Prometheus",
    "Grafana",
    "FastAPI",
    "Streamlit",
    "Git",
    "Bash",
    "Amazon S3",
)
UNKNOWN_TOOLS = (
    "COBOL",
    "Fortran",
    "Ada",
    "RPG",
    "Haskell",
    "Pascal",
    "Lisp",
    "Prolog",
    "Delphi",
    "Perl",
    "AutoCAD",
    "MATLAB",
)
TYPO_SKILLS = ("phyton", "javascrpt", "kubernetess")
# Abbreviations rendered in a broad subset of CVs; every surface resolves in
# taxonomy v2 (checked by the tests and by the generator import of the v2
# aliases via the tests). Some also resolve in v1, others are v2-only.
ABBREVIATIONS = (
    ("k8s", "Kubernetes"),
    ("powerbi", "Power BI"),
    ("PowerBI", "Power BI"),
    ("js", "JavaScript"),
    ("ts", "TypeScript"),
    ("sklearn", "Scikit-learn"),
    ("postgres", "PostgreSQL"),
    ("ml", "Machine Learning"),
    ("dl", "Deep Learning"),
    ("nlp", "NLP"),
    ("bi", "Power BI"),
    ("etl", "ETL"),
)
V1_NEGATED_SKILLS = (
    "Power BI",
    "Spark",
    "Docker",
    "Tableau",
    "SQL",
    "Python",
    "Excel",
    "AWS",
    "Kubernetes",
    "Airflow",
    "Snowflake",
    "TensorFlow",
)
CAREER_BACKGROUNDS = (
    ("docente de matematicas en secundaria", "secondary school maths teacher"),
    ("enfermera de urgencias", "emergency nurse"),
    ("analista financiero en banca", "financial analyst in banking"),
    ("responsable de marketing digital", "digital marketing manager"),
    ("tecnico de laboratorio quimico", "chemical laboratory technician"),
    ("profesor de musica", "music teacher"),
)
ROLE_HEADINGS = {
    "Analytics Engineer": ("Ingeniero de analitica", "Analytics engineer"),
    "Data (Other)": ("Especialista de datos", "Data specialist"),
    "Data Analyst & BI": ("Analista de datos y BI", "Data and BI analyst"),
    "Data Engineer": ("Ingeniero de plataforma de datos", "Data platform engineer"),
    "Data Scientist": ("Cientifico de datos", "Data scientist"),
    "Machine Learning & AI": (
        "Especialista en modelos de IA",
        "AI and ML specialist",
    ),
    "Other": ("Responsable de proyectos de datos", "Data projects lead"),
}
OOD_DOMAINS = {
    "es": (
        ("enfermeria hospitalaria", "planificacion de turnos", "diplomatura en enfermeria"),
        ("gestion hotelera", "coordinacion de reservas", "titulo de hosteleria"),
        ("derecho mercantil", "revision de contratos", "licenciatura en derecho"),
        ("arquitectura sostenible", "visitas de obra", "arquitectura tecnica"),
        ("educacion primaria", "preparacion de clases", "magisterio"),
        ("logistica portuaria", "control de manifiestos", "ciclo de transporte"),
    ),
    "en": (
        ("hospital nursing", "patient scheduling", "nursing degree"),
        ("hotel management", "reservations coordination", "hospitality diploma"),
        ("corporate law", "contract review", "law degree"),
        ("sustainable architecture", "site surveys", "architecture degree"),
        ("primary education", "lesson planning", "teaching certificate"),
        ("port logistics", "cargo manifests", "transport diploma"),
    ),
}
NO_SIGNAL_TEXTS = {
    "es": (
        "Disponibilidad inmediata para incorporacion y movilidad geografica.",
        "Incorporacion inmediata y flexibilidad horaria.",
        "Disponibilidad para viajar y cambiar de residencia.",
    ),
    "en": (
        "Available immediately for relocation and flexible working hours.",
        "Immediate start with availability to travel.",
        "Flexible schedule and open to relocation.",
    ),
}


class GeneratorError(ValueError):
    """Deterministic generator invariant failure (user-facing message)."""


def _hash_int(*parts: object) -> int:
    payload = "|".join(str(part) for part in parts).encode("utf-8")
    return int.from_bytes(hashlib.sha256(payload).digest()[:8], "big")


def _unit(*parts: object) -> float:
    return _hash_int(*parts) / float(1 << 64)


def _weighted_ranking(scores: list[tuple[str, float]], *parts: object) -> list[str]:
    """Deterministic weighted order via exponential keys (no randomness)."""
    keyed = []
    for value, weight in scores:
        if weight <= 0:
            continue
        u = _unit("weighted", *parts, value)
        u = min(max(u, 1e-12), 1.0 - 1e-12)
        keyed.append((-math.log(u) / float(weight), value))
    keyed.sort(key=lambda item: (item[0], item[1]))
    return [value for _key, value in keyed]


def _largest_remainder(total: int, weights: dict[str, float]) -> dict[str, int]:
    """Deterministic integer allocation proportional to ``weights``."""
    keys = sorted(weights)
    share_total = sum(weights[key] for key in keys)
    if share_total <= 0:
        raise GeneratorError("distribucion sin pesos positivos")
    raw = {key: total * weights[key] / share_total for key in keys}
    counts = {key: int(math.floor(raw[key])) for key in keys}
    remainder = total - sum(counts.values())
    order = sorted(
        keys,
        key=lambda key: (
            -(raw[key] - counts[key]),
            -weights[key],
            key,
        ),
    )
    for key in order[:remainder]:
        counts[key] += 1
    return counts


def _load_real_corpus(source_dir: Path) -> tuple[list[dict], dict]:
    manifest_path = source_dir / "manifest.json"
    profiles_path = source_dir / "profiles.jsonl"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    profiles = [
        json.loads(line)
        for line in profiles_path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    if not profiles:
        raise GeneratorError("el fixture real_corpus no contiene perfiles")
    return profiles, manifest


def _distribution_weights(profiles: list[dict]) -> dict:
    roles = collections.Counter(profile["role_category"] for profile in profiles)
    countries = collections.Counter(
        profile["country"]
        for profile in profiles
        if profile["country"] not in ("Europe", "(Not specified)")
    )
    seniorities = collections.Counter(
        mapped
        for mapped in (
            SENIORITY_MAP.get(profile["seniority"]) for profile in profiles
        )
        if mapped
    )
    skills_by_role: dict[str, collections.Counter] = collections.defaultdict(
        collections.Counter
    )
    for profile in profiles:
        for skill in profile["skills"]:
            skills_by_role[profile["role_category"]][skill] += 1
    with_salary = sum(
        1
        for profile in profiles
        if profile["salary_min_eur"] is not None
        and profile["salary_max_eur"] is not None
    )
    return {
        "roles": dict(roles),
        "countries": dict(countries),
        "seniorities": dict(seniorities),
        "skills_by_role": {
            role: dict(counter) for role, counter in skills_by_role.items()
        },
        "salary_coverage": with_salary / float(len(profiles)),
    }


def _shuffled_counts(items: list[str], *parts: object) -> list[str]:
    """Deterministically order a multiset using stable SHA-256 digests."""
    return sorted(
        items,
        key=lambda value: (_hash_int("order", *parts, value), value),
    )


def _multiset(counts: dict[str, int]) -> list[str]:
    values: list[str] = []
    for key in sorted(counts):
        values.extend([key] * counts[key])
    return values


def _pick_skills(
    role: str,
    count: int,
    skills_by_role: dict[str, dict[str, int]],
    *parts: object,
) -> list[str]:
    role_counts = skills_by_role.get(role) or {}
    ranked = _weighted_ranking(
        [(skill, float(weight)) for skill, weight in sorted(role_counts.items())],
        *parts,
    )
    if len(ranked) < count:
        for skill in sorted(role_counts):
            if skill not in ranked:
                ranked.append(skill)
    return ranked[:count]


def _skill_surface(skill: str, language: str) -> str:
    if language == "es":
        return ES_SURFACES.get(skill, skill)
    return skill


def _join_skills(skills: list[str], language: str) -> str:
    surfaces = [_skill_surface(skill, language) for skill in skills]
    if not surfaces:
        return ""
    if language == "es":
        if len(surfaces) == 1:
            return surfaces[0]
        return ", ".join(surfaces[:-1]) + " y " + surfaces[-1]
    if len(surfaces) == 1:
        return surfaces[0]
    return ", ".join(surfaces[:-1]) + " and " + surfaces[-1]


def _language_line(language: str, include_spanish: bool) -> str:
    if language == "es":
        return "Idiomas: espanol nativo, ingles avanzado."
    if include_spanish:
        return "Languages: English fluent, Spanish intermediate."
    return "Languages: English fluent."


def _render_single(
    *,
    language: str,
    style: str,
    role: str,
    seniority: str,
    years: int,
    skills: list[str],
    extras: list[str],
    negated_v1: list[str],
    typo_skill: str | None,
    abbreviations: list[str],
    career_background: tuple[str, str] | None,
    career_years: int,
    secondary_role: str | None,
    candidate_number: int,
    include_spanish: bool,
) -> str:
    heading = ROLE_HEADINGS[role][0 if language == "es" else 1]
    name = (
        f"Candidato/a {candidate_number:03d}"
        if language == "es"
        else f"Candidate {candidate_number:03d}"
    )
    skill_text = _join_skills(skills, language)
    extra_text = _join_skills(extras, language)
    negated_surfaces = [_skill_surface(skill, language) for skill in negated_v1]
    if language == "es":
        negations = []
        for index, surface in enumerate(negated_surfaces):
            if index == 0:
                negations.append(f"No he usado {surface} en produccion.")
            elif index == 1:
                negations.append(f"Sin experiencia en {surface}.")
            else:
                negations.append(f"No he trabajado con {surface}.")
        summary = f"Perfil con experiencia practica en {skill_text}."
        experience = (
            f"Mas de {years} anos trabajando en proyectos de datos y equipos "
            "multidisciplinares."
        )
        bullets = [
            f"- Uso de {skill_text} en entornos de produccion.",
            f"- Colaboracion con equipos tecnicos durante {years} anos.",
        ]
        extras_line = (
            f"Herramientas de mercado: {extra_text}." if extra_text else ""
        )
        negation_line = " ".join(negations)
        typo_line = (
            f"Tambien he trabajado con {typo_skill}." if typo_skill else ""
        )
        abbreviation_line = (
            "Abreviaturas tecnicas: " + ", ".join(abbreviations) + "."
            if abbreviations
            else ""
        )
        career_line = ""
        if career_background is not None:
            career_line = (
                f"Trayectoria previa: {career_years} anos como "
                f"{career_background[0]}. En transicion profesional hacia el "
                "sector de datos."
            )
        languages = _language_line(language, include_spanish)
        headers = {
            "summary": "Resumen",
            "experience": "Experiencia",
            "skills": "Habilidades",
            "languages": "Idiomas",
            "projects": "Proyectos",
            "education": "Formacion",
        }
    else:
        negations = []
        for index, surface in enumerate(negated_surfaces):
            if index == 0:
                negations.append(f"I have not used {surface} in production.")
            elif index == 1:
                negations.append(f"No experience with {surface}.")
            else:
                negations.append(f"I have not worked with {surface}.")
        summary = f"Profile with hands-on experience in {skill_text}."
        experience = (
            f"Over {years} years working on data projects with "
            "cross-functional teams."
        )
        bullets = [
            f"- Production use of {skill_text}.",
            f"- Technical collaboration over {years} years.",
        ]
        extras_line = f"Market tooling: {extra_text}." if extra_text else ""
        negation_line = " ".join(negations)
        typo_line = (
            f"I have also worked with {typo_skill}." if typo_skill else ""
        )
        abbreviation_line = (
            "Technical abbreviations: " + ", ".join(abbreviations) + "."
            if abbreviations
            else ""
        )
        career_line = ""
        if career_background is not None:
            career_line = (
                f"Previous career: {career_years} years as "
                f"{career_background[1]}. Career transition into data."
            )
        languages = _language_line(language, include_spanish)
        headers = {
            "summary": "Summary",
            "experience": "Experience",
            "skills": "Skills",
            "languages": "Languages",
            "projects": "Projects",
            "education": "Education",
        }
    extra_parts = [
        part
        for part in (
            extras_line,
            negation_line,
            typo_line,
            abbreviation_line,
        )
        if part
    ]
    extra_block = "\n".join(extra_parts)
    if style in ("prose", "career_change"):
        lines = [
            name,
            heading if style == "prose" else f"{seniority} | {heading}",
            "",
        ]
        if style == "career_change" and career_line:
            lines.extend([career_line, ""])
        lines.extend([summary, experience])
        if extra_block:
            lines.extend(["", extra_block])
        lines.extend(["", languages])
        return "\n".join(lines)
    if style == "multirole" and secondary_role is not None:
        secondary_heading = ROLE_HEADINGS[secondary_role][
            0 if language == "es" else 1
        ]
        title = (
            f"{heading} y {secondary_heading} (perfil multirrol)"
            if language == "es"
            else f"{heading} and {secondary_heading} (multirole profile)"
        )
        lines = [
            name,
            f"{seniority} | {title}",
            "",
            summary,
            bullets[0],
            f"{headers['skills']}: {skill_text}",
            languages,
        ]
        if extra_block:
            lines.extend(["", extra_block])
        return "\n".join(lines)
    if style == "bullets":
        lines = [
            name,
            f"{seniority} | {heading}",
            "",
            headers["experience"],
            bullets[0],
            bullets[1],
            f"- {skill_text}",
        ]
        if extra_block:
            lines.extend(["", extra_block])
        lines.extend(["", headers["languages"], languages])
        return "\n".join(lines)
    if style == "ats_compact":
        end_year = 2024
        start_year = end_year - max(1, years)
        skill_columns = " | ".join(
            _skill_surface(skill, language) for skill in skills
        )
        lines = [
            name.upper(),
            f"{headers['summary'].upper()} | {heading.upper()}",
            summary,
            f"{headers['experience'].upper()} | {start_year} - {end_year}",
            experience,
            f"{headers['skills'].upper()} | {skill_columns}",
            f"{headers['languages'].upper()} | {languages}",
        ]
        if extra_block:
            lines.append(extra_block)
        return "\n".join(lines)
    if style == "short":
        lines = [name, f"{heading} ({seniority}, {years} years)", summary, languages]
        if extra_block:
            lines.append(extra_block)
        return "\n".join(lines)
    if style == "long":
        lines = [
            name,
            heading,
            "",
            headers["summary"],
            summary,
            experience,
            "",
            headers["experience"],
            bullets[0],
            bullets[1],
            f"- {skill_text}",
            "",
            headers["projects"],
            f"- {headers['skills']}: {skill_text}",
            f"- {headers['languages']}: {languages}",
        ]
        if extra_block:
            lines.append(extra_block)
        lines.extend(
            [
                "",
                headers["education"],
                "Formacion tecnica continua en proyectos de datos."
                if language == "es"
                else "Continuous technical training in data projects.",
            ]
        )
        return "\n".join(lines)
    if style == "noisy":
        lines = [
            name,
            f"{heading}  ",
            "",
            summary.replace(".", "..", 1),
            f"Experiencia previa: {experience}",
            f"Herramientas: {skill_text}",
            languages,
        ]
        if extra_block:
            lines.append(extra_block)
        return "\n".join(lines)
    if style == "negations":
        lines = [
            name,
            heading,
            "",
            f"{headers['skills']}: {skill_text}",
            bullets[0],
            f"- {headers['languages']}: {languages}",
        ]
        if extra_block:
            lines.append(extra_block)
        return "\n".join(lines)
    if style == "mixed":
        lines = [
            name,
            f"{heading} - {seniority}",
            "",
            summary,
            bullets[0],
            f"{headers['skills']}: {skill_text}",
            languages,
        ]
        if extra_block:
            lines.append(extra_block)
        return "\n".join(lines)
    raise GeneratorError(f"estilo no soportado: {style}")


def _render_text(
    *,
    language: str,
    style: str,
    role: str,
    seniority: str,
    years: int,
    skills: list[str],
    extras: list[str],
    negated_v1: list[str],
    typo_skill: str | None,
    abbreviations: list[str],
    career_background: tuple[str, str] | None,
    career_years: int,
    secondary_role: str | None,
    candidate_number: int,
    include_spanish: bool,
) -> str:
    if language == "bilingual":
        es_text = _render_single(
            language="es",
            style=style,
            role=role,
            seniority=seniority,
            years=years,
            skills=skills,
            extras=extras,
            negated_v1=negated_v1,
            typo_skill=typo_skill,
            abbreviations=abbreviations,
            career_background=career_background,
            career_years=career_years,
            secondary_role=secondary_role,
            candidate_number=candidate_number,
            include_spanish=include_spanish,
        )
        en_text = _render_single(
            language="en",
            style=style,
            role=role,
            seniority=seniority,
            years=years,
            skills=skills,
            extras=extras,
            negated_v1=negated_v1,
            typo_skill=typo_skill,
            abbreviations=abbreviations,
            career_background=career_background,
            career_years=career_years,
            secondary_role=secondary_role,
            candidate_number=candidate_number,
            include_spanish=include_spanish,
        )
        return es_text + "\n\n" + en_text
    return _render_single(
        language=language,
        style=style,
        role=role,
        seniority=seniority,
        years=years,
        skills=skills,
        extras=extras,
        negated_v1=negated_v1,
        typo_skill=typo_skill,
        abbreviations=abbreviations,
        career_background=career_background,
        career_years=career_years,
        secondary_role=secondary_role,
        candidate_number=candidate_number,
        include_spanish=include_spanish,
    )


def _render_negative(
    *,
    language: str,
    kind: str,
    style: str,
    candidate_number: int,
    index: int,
) -> str:
    if kind == "no_signal":
        if language == "bilingual":
            es_text = NO_SIGNAL_TEXTS["es"][index % len(NO_SIGNAL_TEXTS["es"])]
            en_text = NO_SIGNAL_TEXTS["en"][index % len(NO_SIGNAL_TEXTS["en"])]
            return f"Candidate {candidate_number:03d}\n\n{es_text}\n\n{en_text}"
        text = NO_SIGNAL_TEXTS[language][index % len(NO_SIGNAL_TEXTS[language])]
        name = (
            f"Candidato/a {candidate_number:03d}"
            if language == "es"
            else f"Candidate {candidate_number:03d}"
        )
        return f"{name}\n\n{text}"
    tools = [
        UNKNOWN_TOOLS[_hash_int("ood-tool", index, position) % len(UNKNOWN_TOOLS)]
        for position in range(4)
    ]
    unique_tools: list[str] = []
    for tool in tools:
        if tool not in unique_tools:
            unique_tools.append(tool)
    domains = OOD_DOMAINS["es" if language == "bilingual" else language]
    domain, task, degree = domains[index % len(domains)]
    years = 2 + index % 12
    tool_text = ", ".join(unique_tools)
    if language == "es":
        return (
            f"Candidato/a {candidate_number:03d}\n\n"
            f"Perfil profesional: {years} anos de experiencia en {domain}. "
            f"Responsabilidades: {task}. Formacion: {degree}. "
            f"Herramientas: {tool_text}."
        )
    if language == "en":
        return (
            f"Candidate {candidate_number:03d}\n\n"
            f"Professional background: {years} years in {domain}. "
            f"Responsibilities: {task}. Education: {degree}. "
            f"Tools: {tool_text}."
        )
    en_domain, en_task, en_degree = OOD_DOMAINS["en"][index % len(OOD_DOMAINS["en"])]
    return (
        f"Candidate {candidate_number:03d}\n\n"
        f"Perfil profesional: {years} anos de experiencia en {domain}. "
        f"Responsabilidades: {task}. Formacion: {degree}. "
        f"Herramientas: {tool_text}.\n\n"
        f"Professional background: {years} years in {en_domain}. "
        f"Responsibilities: {en_task}. Education: {en_degree}."
    )


def _candidate_slots(split: str, weight_info: dict) -> list[dict]:
    size = SPLIT_SIZES[split]
    negatives = SPLIT_NEGATIVES[split]
    negative_total = sum(negatives.values())
    signal_total = size - negative_total
    language_totals = SPLIT_LANGUAGES[split]
    negative_languages = _largest_remainder(
        negative_total,
        {lang: float(count) for lang, count in language_totals.items()},
    )
    signal_languages = {
        lang: language_totals[lang] - negative_languages[lang]
        for lang in language_totals
    }
    role_counts = _largest_remainder(
        signal_total, {role: float(count) for role, count in weight_info["roles"].items()}
    )
    seniority_counts = _largest_remainder(
        signal_total,
        {
            level: float(count)
            for level, count in weight_info["seniorities"].items()
        },
    )
    country_counts = _largest_remainder(
        signal_total,
        {
            country: float(count)
            for country, count in weight_info["countries"].items()
        },
    )
    role_list = _shuffled_counts(_multiset(role_counts), "role", split)
    seniority_list = _shuffled_counts(
        _multiset(seniority_counts), "seniority", split
    )
    country_list = _shuffled_counts(_multiset(country_counts), "country", split)
    language_list = _shuffled_counts(
        _multiset(signal_languages), "signal-language", split
    )
    style_counts_signal = _largest_remainder(
        signal_total, {style: 1.0 for style in STYLES}
    )
    style_list_signal = _shuffled_counts(
        _multiset(style_counts_signal), "style-signal", split
    )
    style_counts_negative = _largest_remainder(
        negative_total, {style: 1.0 for style in NEGATIVE_STYLES}
    )
    style_list_negative = _shuffled_counts(
        _multiset(style_counts_negative), "style-negative", split
    )
    slots: list[dict] = []
    for index in range(signal_total):
        slots.append(
            {
                "kind": "signal",
                "language": language_list[index],
                "role": role_list[index],
                "seniority": seniority_list[index],
                "country": country_list[index],
                "slot_index": index,
                "style": style_list_signal[index],
            }
        )
    kind_list: list[str] = []
    for kind in ("ood", "no_signal"):
        kind_list.extend([kind] * negatives[kind])
    kind_list = _shuffled_counts(kind_list, "negative-kind", split)
    negative_language_list = _shuffled_counts(
        _multiset(negative_languages), "negative-language", split
    )
    for index in range(negative_total):
        slots.append(
            {
                "kind": kind_list[index],
                "language": negative_language_list[index],
                "role": None,
                "seniority": None,
                "country": None,
                "slot_index": signal_total + index,
                "style": style_list_negative[index],
            }
        )
    # Deterministic mixed order so ids are not grouped by role/kind.
    slots.sort(
        key=lambda slot: (
            _hash_int("slot-order", split, slot["slot_index"]),
            slot["slot_index"],
        )
    )
    return slots


def _wrap_text(text: str, width: int = 110) -> str:
    """Wrap every paragraph to single-line values <= 120 chars (scanner-safe)."""
    output: list[str] = []
    for line in text.split("\n"):
        if not line.strip():
            output.append("")
            continue
        if len(line) <= width:
            output.append(line)
            continue
        output.extend(
            textwrap.wrap(
                line,
                width=width,
                break_long_words=False,
                break_on_hyphens=False,
            )
        )
    return "\n".join(output)


def _skills_for_case(
    role: str,
    weight_info: dict,
    *parts: object,
    language: str,
    secondary_role: str | None = None,
) -> list[str]:
    count = 6 + int(_hash_int("skill-count", *parts) % 5)
    if secondary_role is not None:
        primary_count = max(3, count // 2)
        secondary_count = max(3, count - primary_count)
        primary = _pick_skills(
            role,
            primary_count,
            weight_info["skills_by_role"],
            "pick-primary",
            *parts,
        )
        secondary = _pick_skills(
            secondary_role,
            secondary_count,
            weight_info["skills_by_role"],
            "pick-secondary",
            *parts,
        )
        picked: list[str] = []
        for skill in primary + secondary:
            if skill not in picked:
                picked.append(skill)
    else:
        picked = _pick_skills(
            role, count, weight_info["skills_by_role"], "pick", *parts
        )
    if language in ("es", "bilingual"):
        if "Spanish" not in picked:
            picked.append("Spanish")
    if "English" not in picked:
        picked.append("English")
    return picked


def _display_skills(
    skills: list[str],
    scheme: str,
    category_index: dict[str, int],
) -> list[str]:
    if scheme == "alpha":
        return sorted(skills)
    if scheme == "reverse":
        return sorted(skills, reverse=True)
    if scheme == "category":
        return sorted(
            skills,
            key=lambda skill: (category_index.get(skill, 999), skill),
        )
    if scheme == "role_priority":
        return list(skills)
    raise GeneratorError(f"orden de skills no soportado: {scheme}")


def _preferences_for_signal(
    *parts: object,
    expected_country: str,
    expected_seniority: str,
    countries: list[str],
) -> dict:
    selector = int(_hash_int("pref", *parts) % 5)
    if selector == 0:
        return {"country": expected_country}
    if selector == 1:
        return {"work_mode": WORK_MODES[int(_hash_int("pref-wm", *parts)) % 3]}
    if selector == 2:
        return {
            "min_salary_eur": SALARY_LEVELS[
                int(_hash_int("pref-salary", *parts)) % len(SALARY_LEVELS)
            ]
        }
    if selector == 3:
        other = countries[
            int(_hash_int("pref-country", *parts)) % len(countries)
        ]
        return {
            "country": other if other != expected_country else expected_country,
            "work_mode": WORK_MODES[int(_hash_int("pref-wm2", *parts)) % 3],
        }
    return {
        "country": expected_country,
        "seniority": (
            expected_seniority
            if int(_hash_int("pref-sen", *parts)) % 2 == 0
            else "Senior"
        ),
        "min_salary_eur": SALARY_LEVELS[
            int(_hash_int("pref-salary2", *parts)) % len(SALARY_LEVELS)
        ],
    }


def build_bank(
    real_corpus_dir: Path | str | None = None,
) -> tuple[dict, bytes]:
    """Return ``(manifest, cvs_jsonl_bytes)`` without writing any file."""
    source_dir = (
        Path(real_corpus_dir) if real_corpus_dir is not None else REAL_CORPUS_DIR
    )
    profiles, _real_manifest = _load_real_corpus(source_dir)
    weight_info = _distribution_weights(profiles)
    tax = taxonomy.load_taxonomy(PACKAGE_DIR / "config", taxonomy_version="v1")
    countries = sorted(weight_info["countries"])
    category_index = {
        category: index for index, category in enumerate(tax.categories)
    }
    category_index = {
        skill.name: category_index[skill.category] for skill in tax.skills
    }
    all_cases: list[dict] = []
    contents: dict[str, str] = {}
    case_number = 0
    for split in ("calibration", "validation", "test"):
        slots = _candidate_slots(split, weight_info)
        for slot in slots:
            case_number += 1
            case_id = f"cv2-{case_number:04d}"
            style = slot["style"]
            language = slot["language"]
            kind = slot["kind"]
            if kind == "signal":
                role = slot["role"]
                seniority = slot["seniority"]
                low, high = SENIORITY_BANDS[seniority]
                years = low + int(
                    _hash_int("years", split, slot["slot_index"])
                    % (high - low + 1)
                )
                secondary_role = None
                if style == "multirole":
                    partners = [
                        candidate
                        for candidate in (
                            "Data Scientist",
                            "Analytics Engineer",
                            "Data Analyst & BI",
                            "Data Engineer",
                            "Machine Learning & AI",
                            "Data (Other)",
                            "Other",
                        )
                        if candidate != role
                    ]
                    secondary_role = partners[
                        _hash_int("secondary-role", split, slot["slot_index"])
                        % len(partners)
                    ]
                career_background = None
                career_years = 0
                if style == "career_change":
                    career_background = CAREER_BACKGROUNDS[
                        _hash_int("career-bg", split, slot["slot_index"])
                        % len(CAREER_BACKGROUNDS)
                    ]
                    career_years = 2 + (
                        _hash_int("career-years", split, slot["slot_index"]) % 10
                    )
                picked_skills = _skills_for_case(
                    role,
                    weight_info,
                    split,
                    slot["slot_index"],
                    language=language,
                    secondary_role=secondary_role,
                )
                order_scheme = ORDER_SCHEMES[
                    _hash_int("skill-order", split, slot["slot_index"])
                    % len(ORDER_SCHEMES)
                ]
                skills = _display_skills(
                    picked_skills, order_scheme, category_index
                )
                extras: list[str] = []
                if int(_hash_int("extras?", split, slot["slot_index"])) % 2 == 0:
                    first = V2_ONLY_EXTRAS[
                        _hash_int("extra1", split, slot["slot_index"])
                        % len(V2_ONLY_EXTRAS)
                    ]
                    second = V2_ONLY_EXTRAS[
                        _hash_int("extra2", split, slot["slot_index"])
                        % len(V2_ONLY_EXTRAS)
                    ]
                    extras.append(first)
                    if second != first:
                        extras.append(second)
                abbreviations: list[str] = []
                if int(_hash_int("abbreviations?", split, slot["slot_index"])) % 4 != 0:
                    first_index = (
                        _hash_int("abbr1", split, slot["slot_index"])
                        % len(ABBREVIATIONS)
                    )
                    offset = 1 + (
                        _hash_int("abbr2", split, slot["slot_index"])
                        % (len(ABBREVIATIONS) - 1)
                    )
                    second_index = (first_index + offset) % len(ABBREVIATIONS)
                    abbreviations = [
                        ABBREVIATIONS[first_index][0],
                        ABBREVIATIONS[second_index][0],
                    ]
                negated_v1: list[str] = []
                if style == "negations":
                    negated_v1 = sorted(
                        V1_NEGATED_SKILLS,
                        key=lambda skill: _hash_int(
                            "negated", split, slot["slot_index"], skill
                        ),
                    )[:2]
                typo_skill = None
                if style == "noisy":
                    typo_skill = TYPO_SKILLS[
                        _hash_int("typo", split, slot["slot_index"])
                        % len(TYPO_SKILLS)
                    ]
                include_spanish = (
                    language in ("es", "bilingual")
                    or int(_hash_int("spanish?", split, slot["slot_index"])) % 2
                    == 0
                )
                text = _render_text(
                    language=language,
                    style=style,
                    role=role,
                    seniority=seniority,
                    years=years,
                    skills=skills,
                    extras=extras,
                    negated_v1=negated_v1,
                    typo_skill=typo_skill,
                    abbreviations=abbreviations,
                    career_background=career_background,
                    career_years=career_years,
                    secondary_role=secondary_role,
                    candidate_number=case_number,
                    include_spanish=include_spanish,
                )
                extraction = extract.extract_cv(text, tax)
                expected_skills = sorted(extraction.skill_names)
                if not expected_skills:
                    raise GeneratorError(
                        f"{case_id}: un caso signal no extrae skills"
                    )
                preferences = _preferences_for_signal(
                    split,
                    slot["slot_index"],
                    expected_country=slot["country"],
                    expected_seniority=seniority,
                    countries=countries,
                )
                case = {
                    "id": case_id,
                    "split": split,
                    "language": language,
                    "style": style,
                    "kind": "signal",
                    "expected_role": role,
                    "expected_seniority": seniority,
                    "expected_country": slot["country"],
                    "expected_skills": expected_skills,
                    "expected_abstention": False,
                    "years_experience": years,
                    "preferences": preferences,
                }
            else:
                text = _render_negative(
                    language=language,
                    kind=kind,
                    style=style,
                    candidate_number=case_number,
                    index=slot["slot_index"],
                )
                extraction = extract.extract_cv(text, tax)
                if extraction.skill_names:
                    raise GeneratorError(
                        f"{case_id}: un caso {kind} extrae skills: "
                        f"{extraction.skill_names}"
                    )
                case = {
                    "id": case_id,
                    "split": split,
                    "language": language,
                    "style": style,
                    "kind": kind,
                    "expected_role": None,
                    "expected_seniority": None,
                    "expected_country": None,
                    "expected_skills": [],
                    "expected_abstention": True,
                    "years_experience": None,
                    "preferences": None,
                }
            all_cases.append(case)
            contents[case_id] = _wrap_text(text)
    all_cases.sort(key=lambda case: case["id"])
    if len(all_cases) != sum(SPLIT_SIZES.values()):
        raise GeneratorError("numero de casos inesperado")
    if len(contents) != len(all_cases):
        raise GeneratorError("ids duplicados en el banco")
    if len(set(contents.values())) != len(contents):
        raise GeneratorError("textos duplicados en el banco")
    split_counts = {
        split: sum(1 for case in all_cases if case["split"] == split)
        for split in ("calibration", "validation", "test")
    }
    manifest = {
        "bank_version": BANK_VERSION,
        "holdout_seed": HOLDOUT_SEED,
        "cases": all_cases,
        "eval_splits": list(EVAL_SPLITS),
        "relevance_rule": RELEVANCE_RULE,
        "taxonomy_version": TAXONOMY_VERSION,
        "cvs_file": CVS_FILE,
        "generator_version": GENERATOR_VERSION,
        "split_counts": split_counts,
    }
    jsonl_lines = [
        json.dumps(
            {"id": case["id"], "content": contents[case["id"]]},
            sort_keys=True,
            ensure_ascii=False,
            separators=(",", ":"),
            allow_nan=False,
        )
        for case in all_cases
    ]
    cvs_bytes = ("\n".join(jsonl_lines) + "\n").encode("utf-8")
    return manifest, cvs_bytes


def write_bank(
    output_dir: Path | str | None = None,
    real_corpus_dir: Path | str | None = None,
) -> dict:
    """Write ``manifest.json`` and ``cvs.jsonl`` deterministically."""
    target = Path(output_dir) if output_dir is not None else OUTPUT_DIR
    target.mkdir(parents=True, exist_ok=True)
    manifest, cvs_bytes = build_bank(real_corpus_dir=real_corpus_dir)
    manifest_bytes = (
        json.dumps(
            manifest,
            sort_keys=True,
            ensure_ascii=False,
            separators=(",", ":"),
            allow_nan=False,
        )
        + "\n"
    ).encode("utf-8")
    (target / "manifest.json").write_bytes(manifest_bytes)
    (target / CVS_FILE).write_bytes(cvs_bytes)
    return {
        "cases": len(manifest["cases"]),
        "manifest_bytes": len(manifest_bytes),
        "cvs_bytes": len(cvs_bytes),
        "split_counts": manifest["split_counts"],
    }


def main() -> int:
    summary = write_bank()
    print(json.dumps(summary, sort_keys=True, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
