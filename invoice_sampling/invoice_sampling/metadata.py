"""Métadonnées hors vecteur TF-IDF : fournisseur, montant, calendrier."""

from __future__ import annotations

import re
import unicodedata

import numpy as np
import pandas as pd

from invoice_sampling.text import strip_accents

_TRAILING_LEGAL = re.compile(r"(?:\s+(?:sasu|sas|sarl|eurl|sa|sci|scop))+$")
_SPACE = re.compile(r"\s+")


def supplier_display_key(name: str | None) -> str:
    """Clé d'affichage. L'identité reste le SIRET, jamais cette clé."""
    if name is None or (isinstance(name, float) and np.isnan(name)):
        return ""
    value = unicodedata.normalize("NFKC", str(name)).casefold()
    value = strip_accents(value)
    value = re.sub(r"[^a-z0-9\s]", " ", value)
    value = _SPACE.sub(" ", value).strip()
    value = _TRAILING_LEGAL.sub("", value).strip()
    return value


def attach_metadata(frame: pd.DataFrame) -> pd.DataFrame:
    out = frame.copy()
    out["fournisseur_affichage"] = out["raison_sociale_fournisseur"].map(supplier_display_key)
    dates = pd.to_datetime(out["date_depot"], errors="coerce")
    out["mois"] = dates.dt.to_period("M").astype(str)
    out["mois"] = out["mois"].where(dates.notna(), "")
    return out


def supplier_identity_counts(frame: pd.DataFrame) -> dict[str, int]:
    """Un SIRET = un fournisseur, quelles que soient les variantes de nom."""
    grouped = frame.groupby("siret_fournisseur")["raison_sociale_fournisseur"].nunique()
    return {
        "n_siret": int(grouped.shape[0]),
        "n_siret_plusieurs_noms": int((grouped > 1).sum()),
    }
