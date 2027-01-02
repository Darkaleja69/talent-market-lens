"""Canonical skill taxonomy and ES/EN alias normalization (spec 017, T-03).

Pure standard library and offline. The canonical catalog is versioned: v2
(140 skills, default since T-17) extends the v1 snapshot of
``Prepare_Gold.SKILL_CATALOG`` (95 skills) and keeps v1 loadable for rollback.
The ES/EN alias maps live in ``config/skill_aliases_v1.json`` and
``config/skill_aliases_v2.json``. Alias
conflicts are rejected with a readable error; helper APIs expose conflict
detection, coverage and contract-shaped exports for the public artifact.
"""
from __future__ import annotations

import functools
import json
import re
import unicodedata
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping, Sequence

TAXONOMY_VERSION = "v2"
CONFIG_DIR = Path(__file__).resolve().parent / "config"
TAXONOMY_FILENAME = "taxonomy_v1.json"
ALIASES_FILENAME = "skill_aliases_v1.json"
# Version -> (taxonomy filename, aliases filename). Since T-17 the default
# catalog is v2 (140 skills); v1 stays loadable for rollback and legacy tests.
TAXONOMY_FILES = {
    "v1": (TAXONOMY_FILENAME, ALIASES_FILENAME),
    "v2": ("taxonomy_v2.json", "skill_aliases_v2.json"),
}
SUPPORTED_TAXONOMY_VERSIONS = tuple(TAXONOMY_FILES)
MAX_ALIAS_LENGTH = 80

_WHITESPACE_RE = re.compile(r"\s+")


class TaxonomyError(ValueError):
    """Readable taxonomy/configuration error (user-facing message in Spanish)."""


class AliasConflictError(TaxonomyError):
    """Raised when one normalized alias maps to more than one canonical skill."""


# --- Normalization ---------------------------------------------------------
def normalize_text(text: str) -> str:
    """Lowercase, strip diacritics and collapse whitespace deterministically.

    Technical symbols (``+``, ``#``, ``.``, ``/``, ``-``) are preserved so
    ``C++``, ``C#``, ``Node.js``, ``.NET`` and ``CI/CD`` stay distinct.
    """
    if not isinstance(text, str):
        raise TypeError("el texto debe ser una cadena")
    decomposed = unicodedata.normalize("NFKD", text)
    stripped = "".join(ch for ch in decomposed if not unicodedata.combining(ch))
    return _WHITESPACE_RE.sub(" ", stripped.lower()).strip()


def normalize_with_offsets(text: str) -> tuple[str, tuple[int, ...], tuple[int, ...]]:
    """Normalize ``text`` and map every normalized character to the original.

    Returns ``(normalized, starts, ends)`` where ``starts[i]`` and ``ends[i]``
    are the original half-open offsets of normalized character ``i``. Diacritic
    marks are dropped and whitespace runs collapse to one space mapped to the
    full original run, so matches on the normalized text map back to exact
    spans over the original text.
    """
    if not isinstance(text, str):
        raise TypeError("el texto debe ser una cadena")
    chars: list[str] = []
    starts: list[int] = []
    ends: list[int] = []
    for index, original_char in enumerate(text):
        decomposed = unicodedata.normalize("NFKD", original_char)
        stripped = "".join(
            ch for ch in decomposed if not unicodedata.combining(ch)
        )
        for lowered_char in stripped.lower():
            chars.append(lowered_char)
            starts.append(index)
            ends.append(index + 1)
    out_chars: list[str] = []
    out_starts: list[int] = []
    out_ends: list[int] = []
    for index, char in enumerate(chars):
        if char.isspace():
            if not out_chars:
                continue
            if out_chars[-1] == " ":
                out_ends[-1] = ends[index]
            else:
                out_chars.append(" ")
                out_starts.append(starts[index])
                out_ends.append(ends[index])
        else:
            out_chars.append(char)
            out_starts.append(starts[index])
            out_ends.append(ends[index])
    if out_chars and out_chars[-1] == " ":
        out_chars.pop()
        out_starts.pop()
        out_ends.pop()
    return "".join(out_chars), tuple(out_starts), tuple(out_ends)


# --- Strict JSON loading ---------------------------------------------------
def _reject_duplicate_keys(pairs):
    seen = set()
    for key, _ in pairs:
        if key in seen:
            raise ValueError("clave JSON duplicada")
        seen.add(key)
    return dict(pairs)


def _load_json_object(path: Path) -> dict:
    try:
        text = path.read_text(encoding="utf-8-sig")
    except OSError as exc:
        reason = exc.strerror or "error de lectura"
        raise TaxonomyError(f"no se pudo leer {path.name}: {reason}") from None
    try:
        payload = json.loads(text, object_pairs_hook=_reject_duplicate_keys)
    except json.JSONDecodeError as exc:
        raise TaxonomyError(f"{path.name}: JSON no válido ({exc.msg})") from None
    except ValueError as exc:
        raise TaxonomyError(f"{path.name}: JSON no válido ({exc})") from None
    if not isinstance(payload, dict):
        raise TaxonomyError(f"{path.name}: debe ser un objeto JSON")
    return payload


def _check_label(value: Any, label: str, max_length: int = MAX_ALIAS_LENGTH) -> str:
    if not isinstance(value, str) or not value.strip():
        raise TaxonomyError(f"{label}: debe ser una cadena no vacía")
    if "\n" in value or "\r" in value:
        raise TaxonomyError(f"{label}: no puede contener saltos de línea")
    if len(value) > max_length:
        raise TaxonomyError(f"{label}: supera {max_length} caracteres")
    return value


def _skill_pairs(skills: Sequence[Any]) -> list[tuple[str, str]]:
    pairs: list[tuple[str, str]] = []
    if isinstance(skills, (str, bytes)) or not isinstance(skills, Sequence):
        raise TaxonomyError("skills: debe ser una lista de habilidades")
    for index, item in enumerate(skills):
        if isinstance(item, Mapping):
            name = item.get("name")
            category = item.get("category")
        elif isinstance(item, (list, tuple)) and len(item) == 2:
            name, category = item
        else:
            raise TaxonomyError(f"skills[{index}]: debe declarar name y category")
        _check_label(name, f"skills[{index}].name")
        _check_label(category, f"skills[{index}].category")
        pairs.append((name, category))
    if not pairs:
        raise TaxonomyError("skills: el catálogo no puede estar vacío")
    names = [name for name, _ in pairs]
    if len(set(names)) != len(names):
        raise TaxonomyError("skills: el catálogo contiene nombres duplicados")
    return pairs


def _collect_alias_owners(
    skill_names: Sequence[str],
    aliases: Mapping[str, Sequence[str]],
    case_sensitive: Mapping[str, Sequence[str]] | None = None,
):
    """Normalize aliases and return ownership maps (no conflict error here)."""
    if not isinstance(aliases, Mapping):
        raise TaxonomyError("aliases: debe ser un objeto JSON")
    if case_sensitive is not None and not isinstance(case_sensitive, Mapping):
        raise TaxonomyError("case_sensitive: debe ser un objeto JSON")
    names = list(skill_names)
    name_set = set(names)
    unknown_keys = sorted(key for key in aliases if key not in name_set)
    if unknown_keys:
        raise TaxonomyError(
            "aliases: skill no presente en la taxonomía: " + ", ".join(unknown_keys)
        )
    owners: dict[str, set[str]] = {}
    explicit_by_skill: dict[str, set[str]] = {name: set() for name in names}
    case_forms_by_skill: dict[str, list[str]] = {name: [] for name in names}
    case_normalized: set[str] = set()
    for canonical in names:
        owners.setdefault(normalize_text(canonical), set()).add(canonical)
    for canonical, raw_aliases in aliases.items():
        if isinstance(raw_aliases, (str, bytes)) or not isinstance(raw_aliases, Sequence):
            raise TaxonomyError(f"aliases de {canonical}: debe ser una lista")
        for raw in raw_aliases:
            _check_label(raw, f"alias de {canonical}")
            normalized = normalize_text(raw)
            if not normalized:
                raise TaxonomyError(f"alias de {canonical}: queda vacío al normalizar")
            explicit_by_skill[canonical].add(normalized)
            owners.setdefault(normalized, set()).add(canonical)
    ordered_case = []
    if case_sensitive is not None:
        for canonical, raw_forms in case_sensitive.items():
            if canonical not in name_set:
                raise TaxonomyError(
                    f"case_sensitive: skill no presente en la taxonomía: {canonical}"
                )
            if isinstance(raw_forms, (str, bytes)) or not isinstance(raw_forms, Sequence):
                raise TaxonomyError(
                    f"case_sensitive de {canonical}: debe ser una lista"
                )
            for raw in raw_forms:
                _check_label(raw, f"token sensible a mayúsculas de {canonical}")
                normalized = normalize_text(raw)
                if not normalized:
                    raise TaxonomyError(
                        f"token sensible a mayúsculas de {canonical}: queda vacío"
                    )
                if raw not in case_forms_by_skill[canonical]:
                    case_forms_by_skill[canonical].append(raw)
                case_normalized.add(normalized)
                owners.setdefault(normalized, set()).add(canonical)
                ordered_case.append((raw, canonical))
    return owners, case_normalized, explicit_by_skill, case_forms_by_skill, ordered_case


def _conflict_dict(owners: Mapping[str, set[str]]) -> dict[str, list[str]]:
    return {
        alias: sorted(canonicals)
        for alias, canonicals in sorted(owners.items())
        if len(canonicals) > 1
    }


def find_alias_conflicts(
    skill_names: Sequence[str],
    aliases: Mapping[str, Sequence[str]],
    case_sensitive: Mapping[str, Sequence[str]] | None = None,
) -> dict[str, list[str]]:
    """Return ``{normalized_alias: [canonical, ...]}`` for ambiguous aliases.

    Canonical skill names participate as implicit aliases, so an explicit alias
    that equals another skill's canonical normalized name is also reported.
    """
    owners, _, _, _, _ = _collect_alias_owners(skill_names, aliases, case_sensitive)
    return _conflict_dict(owners)


# --- Taxonomy model --------------------------------------------------------
@dataclass(frozen=True)
class Skill:
    """Canonical skill entry (name and category from the catalog snapshot)."""

    name: str
    category: str


class Taxonomy:
    """Immutable canonical catalog plus normalized alias lookup tables."""

    __slots__ = (
        "taxonomy_version",
        "skills",
        "categories",
        "_alias_index",
        "_case_sensitive_normalized",
        "_case_forms_by_skill",
        "_explicit_aliases_by_skill",
        "_matchable_by_skill",
        "_match_aliases",
        "_case_sensitive_pairs",
    )

    def __init__(
        self,
        taxonomy_version: str,
        skills: tuple[Skill, ...],
        alias_index: dict[str, str],
        case_sensitive_normalized: frozenset[str],
        case_forms_by_skill: dict[str, tuple[str, ...]],
        explicit_aliases_by_skill: dict[str, tuple[str, ...]],
        matchable_by_skill: dict[str, tuple[str, ...]],
        match_aliases: tuple[tuple[str, str], ...],
        case_sensitive_pairs: tuple[tuple[str, str], ...],
    ) -> None:
        self.taxonomy_version = taxonomy_version
        self.skills = skills
        seen: list[str] = []
        for skill in skills:
            if skill.category not in seen:
                seen.append(skill.category)
        self.categories = tuple(seen)
        self._alias_index = alias_index
        self._case_sensitive_normalized = case_sensitive_normalized
        self._case_forms_by_skill = case_forms_by_skill
        self._explicit_aliases_by_skill = explicit_aliases_by_skill
        self._matchable_by_skill = matchable_by_skill
        self._match_aliases = match_aliases
        self._case_sensitive_pairs = case_sensitive_pairs

    @property
    def skill_names(self) -> tuple[str, ...]:
        return tuple(skill.name for skill in self.skills)

    def lookup(self, alias: str) -> str | None:
        """Return the canonical skill for an alias (raw or normalized)."""
        if not isinstance(alias, str):
            raise TypeError("el alias debe ser una cadena")
        return self._alias_index.get(normalize_text(alias))

    def is_case_sensitive(self, alias: str) -> bool:
        """Whether the normalized alias only matches with its exact casing."""
        return normalize_text(alias) in self._case_sensitive_normalized

    def aliases_for(self, skill: str) -> tuple[str, ...]:
        """Case-insensitive normalized aliases matchable for ``skill``."""
        return self._matchable_by_skill.get(skill, ())

    def explicit_aliases_for(self, skill: str) -> tuple[str, ...]:
        """Normalized explicit aliases configured for ``skill`` (no derived name)."""
        return self._explicit_aliases_by_skill.get(skill, ())

    def match_aliases(self) -> tuple[tuple[str, str], ...]:
        """All case-insensitive ``(alias, canonical)`` pairs, sorted."""
        return self._match_aliases

    def case_sensitive_tokens(self) -> tuple[tuple[str, str], ...]:
        """All exact-case ``(form, canonical)`` pairs, sorted."""
        return self._case_sensitive_pairs

    def case_sensitive_aliases(self) -> dict[str, list[str]]:
        """Exact-case aliases grouped by canonical skill (catalog order)."""
        result: dict[str, list[str]] = {}
        for skill in self.skills:
            forms = self._case_forms_by_skill.get(skill.name, ())
            if forms:
                result[skill.name] = list(forms)
        return result

    def skill_vocab(self) -> list[dict[str, Any]]:
        """Contract-shaped ``model.skill_vocab`` list (stable 0-based ids)."""
        return [
            {"id": index, "name": skill.name, "category": skill.category}
            for index, skill in enumerate(self.skills)
        ]

    def skill_aliases(self) -> dict[str, list[str]]:
        """Contract-shaped ``model.skill_aliases`` map (case-insensitive aliases).

        Case-sensitive tokens such as ``Go``/``R`` are not exported lowercase
        here; consumers must use :meth:`case_sensitive_aliases` for them.
        """
        return {
            skill.name: list(self._matchable_by_skill.get(skill.name, ()))
            for skill in self.skills
        }

    def coverage(self) -> dict[str, Any]:
        """Measure alias coverage and resolution over the canonical catalog."""
        with_explicit = 0
        without_explicit: list[str] = []
        resolved = 0
        for skill in self.skills:
            canonical_norm = normalize_text(skill.name)
            explicit = set(self._explicit_aliases_by_skill.get(skill.name, ()))
            explicit.discard(canonical_norm)
            if explicit:
                with_explicit += 1
            else:
                without_explicit.append(skill.name)
            if self.lookup(skill.name) == skill.name:
                resolved += 1
        return {
            "taxonomy_version": self.taxonomy_version,
            "skill_count": len(self.skills),
            "category_count": len(self.categories),
            "skills_with_explicit_alias": with_explicit,
            "skills_without_explicit_alias": len(without_explicit),
            "skills_without_explicit_alias_list": without_explicit,
            "skills_resolvable_by_canonical": resolved,
            "explicit_alias_count": sum(
                len(self._explicit_aliases_by_skill.get(skill.name, ()))
                for skill in self.skills
            ),
            "case_insensitive_alias_count": len(self._match_aliases),
            "case_sensitive_form_count": len(self._case_sensitive_pairs),
            "case_sensitive_skills": sorted(self.case_sensitive_aliases()),
        }


# --- Construction and config loading --------------------------------------
def build_taxonomy(
    taxonomy_version: str,
    skills: Sequence[Any],
    aliases: Mapping[str, Sequence[str]],
    case_sensitive: Mapping[str, Sequence[str]] | None = None,
) -> Taxonomy:
    """Validate payloads and build a :class:`Taxonomy`.

    ``aliases`` values are normalized before indexing; conflicting normalized
    aliases raise :class:`AliasConflictError` with a readable message.
    """
    _check_label(taxonomy_version, "taxonomy_version")
    pairs = _skill_pairs(skills)
    names = [name for name, _ in pairs]
    owners, case_normalized, explicit_by_skill, case_forms_by_skill, _ = (
        _collect_alias_owners(names, aliases, case_sensitive)
    )
    conflicts = _conflict_dict(owners)
    if conflicts:
        details = "; ".join(
            f"'{alias}' -> {', '.join(canonicals)}"
            for alias, canonicals in conflicts.items()
        )
        raise AliasConflictError(f"conflicto de alias normalizados: {details}")
    for canonical in names:
        for alias in explicit_by_skill[canonical]:
            if alias in case_normalized:
                raise TaxonomyError(
                    f"alias de {canonical}: '{alias}' no puede ser insensible a "
                    "mayúsculas porque coincide con un token sensible a mayúsculas"
                )
    alias_index: dict[str, str] = {}
    for alias, canonicals in owners.items():
        alias_index[alias] = next(iter(canonicals))
    skill_names = tuple(names)
    skill_objects = tuple(Skill(name, category) for name, category in pairs)
    explicit_final = {
        name: tuple(sorted(explicit_by_skill[name])) for name in skill_names
    }
    case_forms_final = {
        name: tuple(sorted(set(case_forms_by_skill[name]))) for name in skill_names
    }
    matchable: dict[str, tuple[str, ...]] = {}
    for name in skill_names:
        canonical_norm = normalize_text(name)
        entries = set(explicit_by_skill[name])
        if canonical_norm not in case_normalized:
            entries.add(canonical_norm)
        entries -= case_normalized
        matchable[name] = tuple(sorted(entries))
    match_aliases = tuple(
        sorted(
            (alias, canonical)
            for canonical in skill_names
            for alias in matchable[canonical]
        )
    )
    case_pairs = tuple(
        sorted(
            (form, canonical)
            for canonical in skill_names
            for form in case_forms_final[canonical]
        )
    )
    return Taxonomy(
        taxonomy_version=taxonomy_version,
        skills=skill_objects,
        alias_index=alias_index,
        case_sensitive_normalized=frozenset(case_normalized),
        case_forms_by_skill=case_forms_final,
        explicit_aliases_by_skill=explicit_final,
        matchable_by_skill=matchable,
        match_aliases=match_aliases,
        case_sensitive_pairs=case_pairs,
    )


def _parse_taxonomy_payload(
    payload: Mapping[str, Any], filename: str = TAXONOMY_FILENAME
):
    allowed = {"taxonomy_version", "source", "categories", "skills"}
    unknown = sorted(set(payload) - allowed)
    if unknown:
        raise TaxonomyError(
            f"{filename}: claves no permitidas: " + ", ".join(unknown)
        )
    for key in ("taxonomy_version", "source", "skills"):
        if key not in payload:
            raise TaxonomyError(f"{filename}: falta la clave obligatoria {key}")
    version = _check_label(payload["taxonomy_version"], "taxonomy_version")
    source = payload["source"]
    if not isinstance(source, Mapping) or not source:
        raise TaxonomyError(f"{filename}: source debe ser un objeto no vacío")
    for key, value in source.items():
        if not isinstance(key, str) or not isinstance(value, (str, int, float, bool)):
            raise TaxonomyError(
                f"{filename}: source solo admite claves y valores escalares"
            )
    pairs = _skill_pairs(payload["skills"])
    for index, item in enumerate(payload["skills"]):
        if isinstance(item, Mapping) and set(item) != {"name", "category"}:
            raise TaxonomyError(
                f"{filename}.skills[{index}]: solo se admiten name y category"
            )
    derived_categories: list[str] = []
    for _, category in pairs:
        if category not in derived_categories:
            derived_categories.append(category)
    if "categories" in payload:
        categories = payload["categories"]
        if not isinstance(categories, list) or not all(
            isinstance(item, str) for item in categories
        ):
            raise TaxonomyError(
                f"{filename}.categories: debe ser una lista de cadenas"
            )
        if categories != derived_categories:
            raise TaxonomyError(
                f"{filename}.categories: no coincide con las categorías de skills"
            )
    return version, pairs


def _parse_aliases_payload(
    payload: Mapping[str, Any],
    skill_names: Sequence[str],
    filename: str = ALIASES_FILENAME,
):
    allowed = {"taxonomy_version", "aliases", "case_sensitive"}
    unknown = sorted(set(payload) - allowed)
    if unknown:
        raise TaxonomyError(
            f"{filename}: claves no permitidas: " + ", ".join(unknown)
        )
    for key in ("taxonomy_version", "aliases"):
        if key not in payload:
            raise TaxonomyError(
                f"{filename}: falta la clave obligatoria {key}"
            )
    version = _check_label(payload["taxonomy_version"], "taxonomy_version")
    aliases = payload["aliases"]
    case_sensitive = payload.get("case_sensitive", {})
    if not isinstance(aliases, Mapping):
        raise TaxonomyError(f"{filename}.aliases: debe ser un objeto JSON")
    if not isinstance(case_sensitive, Mapping):
        raise TaxonomyError(
            f"{filename}.case_sensitive: debe ser un objeto JSON"
        )
    known = set(skill_names)
    for canonical, raw_aliases in aliases.items():
        if canonical not in known:
            raise TaxonomyError(
                f"{filename}: skill desconocida en aliases: {canonical}"
            )
        if not isinstance(raw_aliases, list):
            raise TaxonomyError(
                f"{filename}.aliases.{canonical}: debe ser una lista"
            )
        for raw in raw_aliases:
            _check_label(raw, f"alias de {canonical}")
            if normalize_text(raw) != raw:
                raise TaxonomyError(
                    f"{filename}: alias no normalizado en {canonical}"
                )
        if len(set(raw_aliases)) != len(raw_aliases):
            raise TaxonomyError(
                f"{filename}.aliases.{canonical}: alias duplicados"
            )
    for canonical, raw_forms in case_sensitive.items():
        if canonical not in known:
            raise TaxonomyError(
                f"{filename}: skill desconocida en case_sensitive: "
                f"{canonical}"
            )
        if not isinstance(raw_forms, list):
            raise TaxonomyError(
                f"{filename}.case_sensitive.{canonical}: debe ser una lista"
            )
        if len(set(raw_forms)) != len(raw_forms):
            raise TaxonomyError(
                f"{filename}.case_sensitive.{canonical}: duplicados"
            )
        for raw in raw_forms:
            _check_label(raw, f"token sensible a mayúsculas de {canonical}")
    return version, dict(aliases), dict(case_sensitive)


def _resolve_taxonomy_version(taxonomy_version: str | None) -> str:
    if taxonomy_version is None:
        return TAXONOMY_VERSION
    if not isinstance(taxonomy_version, str) or taxonomy_version not in TAXONOMY_FILES:
        supported = ", ".join(SUPPORTED_TAXONOMY_VERSIONS)
        raise TaxonomyError(
            f"taxonomy_version no soportada: {taxonomy_version!r} (usa {supported})"
        )
    return taxonomy_version


def load_taxonomy(
    config_dir: Path | str | None = None,
    taxonomy_version: str | None = None,
) -> Taxonomy:
    """Load and validate the versioned taxonomy and its alias files.

    ``taxonomy_version=None`` loads the default ``v2`` catalog;
    ``"v1"`` loads ``taxonomy_v1.json``/``skill_aliases_v1.json`` for rollback
    and legacy fixtures. Both use the same strict validations; unknown versions
    raise :class:`TaxonomyError`.
    """
    version = _resolve_taxonomy_version(taxonomy_version)
    taxonomy_filename, aliases_filename = TAXONOMY_FILES[version]
    base = Path(config_dir) if config_dir is not None else CONFIG_DIR
    taxonomy_payload = _load_json_object(base / taxonomy_filename)
    aliases_payload = _load_json_object(base / aliases_filename)
    payload_version, pairs = _parse_taxonomy_payload(
        taxonomy_payload, taxonomy_filename
    )
    skill_names = [name for name, _ in pairs]
    aliases_version, aliases, case_sensitive = _parse_aliases_payload(
        aliases_payload, skill_names, aliases_filename
    )
    if aliases_version != payload_version:
        raise TaxonomyError(
            f"{taxonomy_filename} y {aliases_filename} declaran versiones distintas"
        )
    if payload_version != version:
        raise TaxonomyError(
            f"{taxonomy_filename} declara taxonomy_version '{payload_version}' "
            f"pero se esperaba '{version}'"
        )
    return build_taxonomy(
        taxonomy_version=payload_version,
        skills=pairs,
        aliases=aliases,
        case_sensitive=case_sensitive,
    )


@functools.lru_cache(maxsize=len(TAXONOMY_FILES))
def _bundled_taxonomy(version: str) -> Taxonomy:
    return load_taxonomy(taxonomy_version=version)


def get_default_taxonomy(taxonomy_version: str | None = None) -> Taxonomy:
    """Load and cache the taxonomy bundled in ``config/`` (default ``v2``)."""
    return _bundled_taxonomy(_resolve_taxonomy_version(taxonomy_version))
