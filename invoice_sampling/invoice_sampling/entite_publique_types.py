"""Classification du type d'entité publique (regex sur libellé site normalisé)."""

from __future__ import annotations

import re
from typing import Final

from invoice_sampling.entite_publique_type_patterns import (
    ENTITE_PUBLIQUE_TYPE_PATTERN_ORDER,
    UGAP_GENERIC_FALLBACK_PATTERN,
)
from invoice_sampling.site_org import SiteOrganismeResult, extract_site_organisme
from invoice_sampling.text import strip_accents

_SPACE = re.compile(r"\s+")

LEGACY_TYPE_TO_CURRENT: Final[dict[str, str]] = {
    "POLICE": "MINISTERE_INTERIEUR",
    "AGENCE_ETAT": "OPERATEUR",
    "EDUCATION": "MINISTERE_EDUCATION",
    "JUSTICE": "MINISTERE_JUSTICE",
    "MINISTERE_AGRICULTURE": "MINISTERE_AGRI",
    "DGAC": "MINISTERE_ECOLOGIE",
    "MUSEE": "PATRIMOINE",
    "MINISTERE_OUTREMER": "MINISTERE_INTERIEUR",
    "SERVICE_MUNICIPAL": "",
    "LOGISTIQUE": "UGAP",
}

ENTITE_PUBLIQUE_TYPE_REGEX_ORDER: Final[tuple[tuple[str, re.Pattern[str]], ...]] = tuple(
    (code, re.compile(pattern)) for code, pattern in ENTITE_PUBLIQUE_TYPE_PATTERN_ORDER
)

# Un motif par code (dernière occurrence dans la liste ordonnée).
ENTITE_PUBLIQUE_TYPE_REGEX: Final[dict[str, re.Pattern[str]]] = {
    code: re.compile(pattern) for code, pattern in ENTITE_PUBLIQUE_TYPE_PATTERN_ORDER
}

ENTITE_PUBLIQUE_TYPE_PATTERNS: Final[dict[str, str]] = dict(ENTITE_PUBLIQUE_TYPE_PATTERN_ORDER)

# Compat. mine / doc : un motif par type sous forme de tuple d'un seul élément.
ENTITE_PUBLIQUE_TYPE_SYNONYMS: Final[dict[str, tuple[str, ...]]] = {
    code: (pattern,) for code, pattern in ENTITE_PUBLIQUE_TYPE_PATTERN_ORDER
}

_UGAP_GENERIC_FALLBACK = re.compile(UGAP_GENERIC_FALLBACK_PATTERN)
_CENTRE_TECHNIQUE = re.compile(r"\bcentre technique\b|\bctm\b|\bctre technique\b|\bservices techniques\b")


def _normalize_for_type(text: str) -> str:
    value = strip_accents(text.casefold())
    value = re.sub(r"[-–—]", "", value)
    value = re.sub(r"[^a-z0-9\s]", " ", value)
    return _SPACE.sub(" ", value).strip()


def _classify_label(label: str) -> str:
    for code, pattern in ENTITE_PUBLIQUE_TYPE_REGEX_ORDER:
        if pattern.search(label):
            return code
    return ""


def _ugap_generic_fallback(label: str, extracted: SiteOrganismeResult) -> bool:
    """Libellés trop génériques (ex-SERVICE_MUNICIPAL / LOGISTIQUE) → acheteur UGAP."""
    if extracted.via_ugap or extracted.intermediaire_logistique:
        return True
    if _UGAP_GENERIC_FALLBACK.search(label):
        if re.search(r"\bcentre de gestion\b", label) and re.search(
            r"\b(?:cgfp|fonction publique)\b", label
        ):
            return False
        return True
    if _CENTRE_TECHNIQUE.search(label) and "municipal" not in label:
        return True
    return False


def coerce_entite_publique_type(type_code: str) -> str:
    """Mappe les anciens codes type vers les codes courants."""
    key = (type_code or "").strip()
    return LEGACY_TYPE_TO_CURRENT.get(key, key)


def classify_entite_publique_type(site: str | None) -> str:
    """Retourne un code type ou une chaîne vide si inconnu / site invalide."""
    extracted = extract_site_organisme(site)
    if extracted.kind != "organisme":
        return ""
    label = _normalize_for_type(extracted.nom)
    if not label:
        return ""
    code = _classify_label(label)
    if code:
        return code
    if _ugap_generic_fallback(label, extracted):
        return "UGAP"
    return ""