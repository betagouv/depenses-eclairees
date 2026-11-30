"""Détection et extraction du nom d'organisme depuis site_livraison_nom_facture."""

from __future__ import annotations

import json
import re
import unicodedata
from dataclasses import dataclass
from typing import Any, Iterable, Literal

from invoice_sampling.site_display_harmonize import finalize_organisme_display, harmonize_organisme_display
from invoice_sampling.site_entite_canon import canonical_organisme_nom
from invoice_sampling.text import strip_accents

SiteOrganismeKind = Literal["empty", "invalid", "organisme"]

_MISSING = {"", "nan", "none", "null", "<na>"}
_SPACE = re.compile(r"\s+")

# Fuites LLM / export (très rares sur le champ site).
_JSON_HINT = re.compile(r'^\s*\{\s*"portee"\s*:')
_MD_LEAK = re.compile(r"\\n|`cyber`|duree_(?:totale|classification)_s", re.I)

# Préfixe acheteur UGAP (formes observées sur les jeux locaux).
_UGAP_PREFIX = re.compile(
    r"^(?P<ugap>ugap)\s*"
    r"(?:"
    r"[-–—_,]\s*"  # UGAP - MAIRIE, UGAP_MAIRIE, UGAP, MAIRIE …
    r"|(?P<space>\s+(?!c/o\b)(?!co\b))"  # UGAP NORMANDIE (pas UGAP c/o …)
    r")",
    re.I,
)
_UGAP_CO = re.compile(r"^ugap\s*(?:c/o|co)\s+", re.I)

# Nom entre crochets en tête : [SIAE - …] contact …
_BRACKET_HEAD = re.compile(r"^\[(?P<inner>[^\]]{2,200})\]")

# Bruit terminal fréquent (libellés tronqués catalogue).
_TRUNC_TAIL = re.compile(r"\s[-–—]\s*IMPUT\w*$", re.I)

# Téléphones / contacts en fin de libellé.
_PHONE_TAIL = re.compile(r"\s+\d{9,}(?:\s+ET\s+.*)?$", re.I)


@dataclass(frozen=True)
class SiteOrganismeResult:
    """Résultat pour une valeur site (ou agrégat facture)."""

    kind: SiteOrganismeKind
    brut: str
    nom: str
    cle: str
    via_ugap: bool
    intermediaire_logistique: bool


def _piece(value: Any) -> str:
    if value is None:
        return ""
    text = unicodedata.normalize("NFKC", str(value)).strip()
    return "" if text.lower() in _MISSING else text


def organisme_key(nom: str) -> str:
    """Clé de regroupement (comme fournisseur_affichage, sans SIRET)."""
    if not nom:
        return ""
    value = strip_accents(nom.casefold())
    value = re.sub(r"[^a-z0-9\s]", " ", value)
    return _SPACE.sub(" ", value).strip()


def _is_invalid_garbage(text: str) -> bool:
    if len(text) > 500:
        return True
    if _JSON_HINT.search(text):
        return True
    if _MD_LEAK.search(text):
        return True
    if text.startswith("{") and "portee" in text[:300]:
        return True
    try:
        if text.startswith("{") and isinstance(json.loads(text), dict):
            return True
    except (json.JSONDecodeError, ValueError):
        pass
    return False


def _strip_ugap(body: str) -> tuple[str, bool, bool]:
    """Retourne (nom, via_ugap, intermediaire_logistique)."""
    via = False
    logistic = False
    rest = body
    co = _UGAP_CO.match(rest)
    if co:
        via = True
        logistic = True
        rest = rest[co.end() :].strip()
        return rest, via, logistic
    m = _UGAP_PREFIX.match(rest)
    if m:
        via = True
        rest = rest[m.end() :].strip()
    return rest, via, logistic


def cleaned_site_body(raw: Any) -> tuple[str, str, bool, bool] | None:
    """Retourne (brut, corps nettoyé, via_ugap, intermédiaire) ou None si vide/invalide."""
    brut = _piece(raw)
    if not brut or _is_invalid_garbage(brut):
        return None
    body = _SPACE.sub(" ", brut).strip()
    m = _BRACKET_HEAD.match(body)
    if m:
        body = m.group("inner").strip()
    body = _TRUNC_TAIL.sub("", body)
    body = _PHONE_TAIL.sub("", body).strip()
    body, via_ugap, logistic = _strip_ugap(body)
    body = body.strip(" -–—,")
    if not body or len(body) < 2:
        return None
    return brut, _SPACE.sub(" ", body).strip(), via_ugap, logistic


def organisme_nom_from_body(body: str, *, use_display_ref: bool = True) -> str:
    nom = canonical_organisme_nom(body)
    if use_display_ref:
        return finalize_organisme_display(nom)
    return harmonize_organisme_display(nom)


def extract_site_organisme(raw: Any) -> SiteOrganismeResult:
    """Détecte vide / invalide / organisme et extrait un nom exploitable."""
    empty = SiteOrganismeResult("empty", "", "", "", False, False)
    cleaned = cleaned_site_body(raw)
    if cleaned is None:
        brut = _piece(raw)
        if not brut:
            return empty
        return SiteOrganismeResult("invalid", brut, "", "", False, False)

    brut, body, via_ugap, logistic = cleaned
    nom = organisme_nom_from_body(body, use_display_ref=True)
    cle = organisme_key(nom)
    if not cle or cle in {"dp1", "dp 1"}:
        # Codes internes UGAP : garder le nom affiché mais clé explicite.
        cle = organisme_key(nom) or organisme_key(brut)

    return SiteOrganismeResult("organisme", brut, nom, cle, via_ugap, logistic)


def facture_site_organisme(values: Iterable[Any]) -> SiteOrganismeResult:
    """Une facture : première valeur site non vide, avec détection conflit implicite (première gagne)."""
    for value in values:
        result = extract_site_organisme(value)
        if result.kind != "empty":
            return result
    return extract_site_organisme("")


def site_text(value: Any) -> str:
    """Texte site tel qu'enregistré (NFKC, trim ; vide si placeholder)."""
    return _piece(value)
