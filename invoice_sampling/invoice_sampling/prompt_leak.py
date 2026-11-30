"""Retire les prompts LLM collés aux libellés lors d'exports mal formés."""

from __future__ import annotations

import re

_PROMPT_MARKERS = (
    '[{"role": "system"',
    '[{""role"": ""system""',
    '[{role": "system"',
    '[{"role":"system"',
    "# rôle",
    "vous classez les postes d'une facture du secteur public",
    "vous classez les postes",
)

_NOM_POSTE_PIPE_TAIL = re.compile(r"\|Facture\s+montants\b", re.IGNORECASE)


def is_prompt_leak(text: str | None) -> bool:
    if not text:
        return False
    low = str(text).lower()
    return any(marker in low for marker in _PROMPT_MARKERS)


def clean_prompt_leak(text: str | None) -> str | None:
    if text is None:
        return None
    value = str(text)
    if not value.strip():
        return value
    low = value.lower()
    cut = len(value)
    for marker in _PROMPT_MARKERS:
        pos = low.find(marker)
        if pos != -1:
            cut = min(cut, pos)
    for pat in ('[{"role', '[{""role', '[{role'):
        pos = low.find(pat)
        if pos != -1:
            cut = min(cut, pos)
    if cut == len(value):
        return value
    value = value[:cut].rstrip().rstrip(";|").rstrip()
    return value


def clean_nom_poste(text: str | None) -> str | None:
    leaked = is_prompt_leak(text)
    value = clean_prompt_leak(text)
    if value is None:
        return None
    if leaked:
        match = _NOM_POSTE_PIPE_TAIL.search(value)
        if match:
            value = value[: match.start()]
    return value.strip().strip('"')


def clean_text_field(name: str, text: str | None) -> str | None:
    if name == "NOM_POSTE":
        return clean_nom_poste(text)
    return clean_prompt_leak(text)
