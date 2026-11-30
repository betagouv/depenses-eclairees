"""Harmonisation d'affichage du nom d'organisme (même clé → même libellé)."""

from __future__ import annotations

import json
import re
from functools import lru_cache
from importlib import resources
from pathlib import Path

from invoice_sampling.text import strip_accents

_SPACE = re.compile(r"\s+")
_AP_HP = re.compile(r"^(?:AP\s*-?\s*HP)(?:\s*[-–—]\s*|\s+)", re.I)
_AP_HP_DASH = re.compile(r"^AP-HP\s*[-–—]\s*", re.I)
_CCAS = re.compile(r"^CCAS\s*[-–—]\s*", re.I)
_ELISION = re.compile(r"\b([LDQU])\s+'?\s*(?=[IOUEÀÂÄÉÈÊËÎÏÔÙÛÜAH])", re.I)
_BDF_BANQUE = re.compile(r"^bdf\s+banque\s+de\s+france\b", re.I)

_REF_FILENAME = "organisme_display_by_key.json"


def harmonize_organisme_display(nom: str) -> str:
    """Règles déterministes (ponctuation, AP-HP, apostrophes, accents en MAJUSCULES)."""
    if not nom or not str(nom).strip():
        return ""
    s = _SPACE.sub(" ", str(nom).strip()).rstrip(" .,;/")
    s = _AP_HP.sub("AP-HP - ", s)
    s = _AP_HP_DASH.sub("AP-HP - ", s)
    s = _CCAS.sub("CCAS ", s)
    s = _ELISION.sub(
        lambda m: f"{m.group(1).upper()}'",
        s,
    )
    cf = strip_accents(s.casefold())
    if _BDF_BANQUE.search(cf):
        s = "BANQUE DE FRANCE"
    elif _looks_mostly_uppercase(s):
        s = strip_accents(s)
    s = _normalize_hyphens(s)
    return _SPACE.sub(" ", s).strip()


def _looks_mostly_uppercase(text: str) -> bool:
    letters = [c for c in text if c.isalpha()]
    if len(letters) < 4:
        return False
    upper = sum(1 for c in letters if c.isupper())
    return upper / len(letters) >= 0.55


def _normalize_hyphens(text: str) -> str:
    """Unifie tirets (sauf bloc AP-HP déjà formaté)."""
    if text.startswith("AP-HP"):
        return text
    return re.sub(r"[-–—]", " ", text)


@lru_cache(maxsize=1)
def _load_display_ref() -> dict[str, str]:
    try:
        ref = resources.files("invoice_sampling.data").joinpath(_REF_FILENAME)
        if ref.is_file():
            data = json.loads(ref.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                return {str(k): str(v) for k, v in data.items()}
    except (FileNotFoundError, OSError, json.JSONDecodeError, TypeError, AttributeError):
        pass
    fallback = Path(__file__).resolve().parent / "data" / _REF_FILENAME
    if fallback.is_file():
        data = json.loads(fallback.read_text(encoding="utf-8"))
        if isinstance(data, dict):
            return {str(k): str(v) for k, v in data.items()}
    return {}


def finalize_organisme_display(nom: str, cle: str = "") -> str:
    """Harmonise puis applique le libellé de référence pour la clé, si connu."""
    display = harmonize_organisme_display(nom)
    if not display:
        return display
    ref = _load_display_ref()
    if not cle:
        from invoice_sampling.site_org import organisme_key

        cle = organisme_key(display)
    if cle and cle in ref:
        return ref[cle]
    return display
