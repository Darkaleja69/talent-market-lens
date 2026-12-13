"""Prompt rendering for extraction contract v1.

The prompt is pure data: a system instruction plus a user template with a
delimited ``<job_description>`` block. There are no tools and no function
calling; the description can never close or reopen the delimited block.
"""
from __future__ import annotations

import re

from ai_extraction import contract

MAX_METADATA_CHARS = 200
_PLACEHOLDER_RE = re.compile(r"\{\{(\w+)\}\}")


_DELIMITERS = (
    (contract.DELIMITER_OPEN, "&lt;job_description&gt;"),
    (contract.DELIMITER_CLOSE, "&lt;/job_description&gt;"),
    (contract.METADATA_OPEN, "&lt;job_metadata&gt;"),
    (contract.METADATA_CLOSE, "&lt;/job_metadata&gt;"),
)


def _escape_delimiters(text):
    """Neutralize delimiter tags so untrusted text stays inside its block."""
    result = str(text).replace("\x00", " ")
    for tag, escaped in _DELIMITERS:
        result = result.replace(tag, escaped)
    return result


def _clean_metadata(value):
    if value is None:
        return "(not provided)"
    text = " ".join(str(value).replace("\x00", " ").split())[:MAX_METADATA_CHARS]
    return _escape_delimiters(text) or "(not provided)"


def render_user(description, title=None, company=None, source=None, prompt=None):
    """Render the user message with escaped metadata and description."""
    template = (prompt or contract.load_prompt())["user"]
    values = {
        "description": _escape_delimiters(description or ""),
        "title": _clean_metadata(title),
        "company": _clean_metadata(company),
        "source": _clean_metadata(source),
    }

    def replace(match):
        key = match.group(1)
        if key not in values:
            raise ValueError(f"unknown prompt placeholder: {key}")
        return values[key]

    return _PLACEHOLDER_RE.sub(replace, template)


def build_messages(description, title=None, company=None, source=None, prompt=None):
    """Return OpenAI-style messages (system + user) with no tool definitions."""
    prompt = prompt or contract.load_prompt()
    return [
        {"role": "system", "content": prompt["system"]},
        {
            "role": "user",
            "content": render_user(
                description,
                title=title,
                company=company,
                source=source,
                prompt=prompt,
            ),
        },
    ]
