"""Fusion et normalisation non destructive des libellés de poste."""

from __future__ import annotations

import re
import unicodedata
from typing import Any

TEXT_FIELDS = (
    "nom_poste",
    "information_additionnelle_poste",
    "complement_poste",
    "note_poste",
    "note_facture",
)

_UUID_RE = re.compile(
    r"\b[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\b",
    re.IGNORECASE,
)
_DATE_RE = re.compile(
    r"\b(?:\d{4}-\d{2}-\d{2}(?:t\d{2}:\d{2}(?::\d{2})?)?|\d{1,2}[/.-]\d{1,2}[/.-]\d{2,4})\b",
    re.IGNORECASE,
)
_REF_RE = re.compile(
    r"\b(?:factures?|fac|refs?|no|n°)\s*[:\-]?\s*[a-z0-9][a-z0-9/\-]{2,}",
    re.IGNORECASE,
)
# Cinq chiffres d'affilée, même collés à des lettres : c1006525005, fclkt250045992.
# 305a, 365 et 500m n'ont pas cinq chiffres et restent.
_CODE_RE = re.compile(r"\b[a-z0-9]*\d{5,}[a-z0-9]*\b")
# Année 1 / trimestre 3 : le rang dans le contrat, pas le libellé de la prestation.
_PERIOD_INDEX_RE = re.compile(r"\b(?:annee|trimestre|semestre)\s*:?\s*\d+\b")
# « du 12.10.24 » ou « du 12.10.24 au 11.01.25 », une fois les dates remplacées.
_DATE_RANGE_RE = re.compile(r"\bdu\s*:?\s*DATE(?:\s+au\s*:?\s*DATE)?\b")
_PUNCT_RE = re.compile(r"[^a-z0-9\s]+")
_SPACE_RE = re.compile(r"\s+")
_MISSING = {"", "nan", "none", "null", "<na>"}


def _piece(value: Any) -> str:
    if value is None:
        return ""
    text = str(value).strip()
    if text.lower() in _MISSING:
        return ""
    return text


def fuse_libelle(row: dict[str, Any]) -> str:
    """Libellé original. Le site et le mode de dépôt n'y entrent pas."""
    parts = [_piece(row.get(field)) for field in TEXT_FIELDS]
    return " | ".join(part for part in parts if part)


def strip_accents(text: str) -> str:
    normalized = unicodedata.normalize("NFKD", text)
    return "".join(char for char in normalized if not unicodedata.combining(char))


def _base(text: str) -> str:
    value = unicodedata.normalize("NFKC", text)
    value = strip_accents(value.casefold())
    value = _UUID_RE.sub(" UUID ", value)
    value = _DATE_RE.sub(" DATE ", value)
    return value


def _mask_period(value: str) -> str:
    """Retire le rang de période et la fourchette de dates. Le nom de la prestation reste."""
    value = _PERIOD_INDEX_RE.sub(" ", value)
    value = _DATE_RANGE_RE.sub(" ", value)
    return value


def _finish(value: str) -> str:
    value = _PUNCT_RE.sub(" ", value)
    return _SPACE_RE.sub(" ", value).strip()


def normalize_light(text: str) -> str:
    """Casse, accents, espaces et ponctuation, sans masquage des dates ni des références."""
    if not text:
        return ""
    value = unicodedata.normalize("NFKC", text)
    return _finish(strip_accents(value.casefold()))


def normalize_tfidf(text: str) -> str:
    """Texte vectorisé : dates, UUID et identifiants à longue suite de chiffres masqués."""
    if not text:
        return ""
    value = _CODE_RE.sub(" NUM ", _base(text))
    return _finish(_mask_period(value))


def normalize_dedup(text: str) -> str:
    """Clé de déduplication : masque en plus les références de facture."""
    if not text:
        return ""
    value = _REF_RE.sub(" REF ", _base(text))
    value = _CODE_RE.sub(" NUM ", value)
    return _finish(_mask_period(value))


def alphanumeric_count(text: str) -> int:
    return sum(char.isalnum() for char in text)


def is_too_short(libelle_norm: str, min_chars: int = 3) -> bool:
    return alphanumeric_count(libelle_norm) < min_chars
