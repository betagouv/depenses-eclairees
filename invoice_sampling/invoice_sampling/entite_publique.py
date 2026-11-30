"""Champs structurés entité publique (site + localisation)."""

from __future__ import annotations

from typing import Any

import pandas as pd

from invoice_sampling.entite_publique_types import classify_entite_publique_type
from invoice_sampling.site_org import extract_site_organisme, site_text

ENTITE_PUBLIQUE_COLUMNS = (
    "entite_publique_type",
    "entite_publique_code_postal",
    "entite_publique_commune",
    "entite_publique_pays",
    "entite_publique_site",
)


def entite_publique_from_row(
    *,
    site_livraison_nom_facture: Any = "",
    site_livraison_code_postal: Any = "",
    site_livraison_commune: Any = "",
    site_livraison_pays: Any = "",
) -> dict[str, str]:
    site = site_text(site_livraison_nom_facture)
    extracted = extract_site_organisme(site)
    site_affichage = extracted.nom if extracted.kind == "organisme" else site
    return {
        "entite_publique_type": classify_entite_publique_type(site),
        "entite_publique_code_postal": site_text(site_livraison_code_postal),
        "entite_publique_commune": site_text(site_livraison_commune),
        "entite_publique_pays": site_text(site_livraison_pays),
        "entite_publique_site": site_affichage,
    }


def attach_entite_publique(frame: pd.DataFrame) -> pd.DataFrame:
    """Ajoute les colonnes entite_publique_* (recalcule le type depuis le site)."""
    out = frame.copy()
    if "site_livraison_nom_facture" in out.columns:
        raw_sites = out["site_livraison_nom_facture"].map(site_text)
    else:
        raw_sites = out.get("entite_publique_site", pd.Series("", index=out.index)).map(site_text)

    def _site_affichage(raw: str) -> str:
        extracted = extract_site_organisme(raw)
        return extracted.nom if extracted.kind == "organisme" else raw

    site_series = raw_sites.map(_site_affichage)
    out["entite_publique_site"] = site_series
    unique_raw = raw_sites.unique()
    type_by_site = {value: classify_entite_publique_type(value) for value in unique_raw}
    out["entite_publique_type"] = raw_sites.map(type_by_site).fillna("")

    def _col(source: str, fallback: str) -> pd.Series:
        if source in out.columns:
            return out[source].map(site_text)
        if fallback in out.columns:
            return out[fallback].map(site_text)
        return pd.Series("", index=out.index)

    out["entite_publique_code_postal"] = _col("site_livraison_code_postal", "entite_publique_code_postal")
    out["entite_publique_commune"] = _col("site_livraison_commune", "entite_publique_commune")
    out["entite_publique_pays"] = _col("site_livraison_pays", "entite_publique_pays")
    return out


def entite_est_exploitable_row(
    type_value: Any,
    commune: Any,
    code_postal: Any,
    site: Any,
) -> bool:
    if str(type_value).strip():
        return True
    if str(commune).strip():
        return True
    if str(code_postal).strip():
        return True
    return bool(str(site).strip())


def entite_est_exploitable(row: pd.Series | dict[str, Any]) -> bool:
    """Type reconnu, ou localisation, ou site valide non vide."""
    if isinstance(row, pd.Series):
        data = row
    else:
        data = pd.Series(row)
    return entite_est_exploitable_row(
        data.get("entite_publique_type", ""),
        data.get("entite_publique_commune", ""),
        data.get("entite_publique_code_postal", ""),
        data.get("entite_publique_site", ""),
    )


def entite_est_exploitable_series(frame: pd.DataFrame) -> pd.Series:
    return (
        frame["entite_publique_type"].astype(str).str.strip().ne("")
        | frame["entite_publique_commune"].astype(str).str.strip().ne("")
        | frame["entite_publique_code_postal"].astype(str).str.strip().ne("")
        | frame["entite_publique_site"].astype(str).str.strip().ne("")
    )
