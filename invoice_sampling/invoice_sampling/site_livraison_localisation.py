"""Localisation site de livraison (CP, commune, pays) à la maille facture."""

from __future__ import annotations

import csv
import json
import logging
from pathlib import Path
from typing import Any

import pandas as pd

from invoice_sampling.filter_source import OPTIONAL_SITE_SOURCES, canonicalize_header_row, detect_delimiter
from invoice_sampling.site_org import site_text

logger = logging.getLogger(__name__)

_SITE_FIELDS = ("site_livraison_code_postal", "site_livraison_commune", "site_livraison_pays")


def _first_non_blank(values: pd.Series) -> str:
    for value in values:
        text = site_text(value)
        if text:
            return text
    return ""


def resolve_dataset_source_csv(dataset_dir: Path) -> Path | None:
    meta = dataset_dir / "filtre.filter.json"
    if not meta.is_file():
        return None
    try:
        payload = json.loads(meta.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    source = payload.get("source")
    if not source:
        return None
    path = Path(str(source))
    if not path.is_absolute():
        path = (dataset_dir / path).resolve()
    return path if path.is_file() else None


def _header_map(header: list[str]) -> dict[str, str | None]:
    """Nom logique du champ → libellé de colonne tel qu'il apparaît dans le fichier."""
    canonical = canonicalize_header_row(header)
    if "DEMANDE_PAIEMENT_ID" not in canonical:
        return {}
    out: dict[str, str | None] = {
        "demande_paiement_id": header[canonical.index("DEMANDE_PAIEMENT_ID")]
    }
    for field, aliases in OPTIONAL_SITE_SOURCES.items():
        col: str | None = None
        for index, name in enumerate(canonical):
            if name in aliases:
                col = header[index]
                break
        out[field] = col
    return out


def invoice_site_localisation_from_csv(
    source: Path,
    *,
    delimiter: str | None = None,
) -> pd.DataFrame | None:
    """Agrège CP / commune / pays par demande_paiement_id depuis le CSV DATA360."""
    separator = delimiter or detect_delimiter(source)
    csv.field_size_limit(50_000_000)
    with source.open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.reader(handle, delimiter=separator, quotechar='"')
        header = next(reader)
    mapping = _header_map(header)
    if not mapping.get("demande_paiement_id"):
        return None
    usecols = [name for name in mapping.values() if name]
    if len(usecols) < 2:
        return None

    raw = pd.read_csv(source, sep=separator, usecols=usecols, dtype=str, encoding="utf-8-sig")
    rename = {source_name: field for field, source_name in mapping.items() if source_name}
    work = raw.rename(columns=rename)
    for field in _SITE_FIELDS:
        if field not in work.columns:
            work[field] = ""
        work[field] = work[field].map(site_text)

    table = (
        work.groupby("demande_paiement_id", sort=False)
        .agg(
            site_livraison_code_postal=("site_livraison_code_postal", _first_non_blank),
            site_livraison_commune=("site_livraison_commune", _first_non_blank),
            site_livraison_pays=("site_livraison_pays", _first_non_blank),
        )
        .reset_index()
    )
    return table


def load_invoice_site_localisation(dataset_dir: Path) -> pd.DataFrame | None:
    source = resolve_dataset_source_csv(dataset_dir)
    if source is None:
        return None
    table = invoice_site_localisation_from_csv(source)
    if table is None:
        logger.warning("Localisation site introuvable dans %s", source)
        return None
    filled = (
        table["site_livraison_code_postal"].astype(str).str.len()
        + table["site_livraison_commune"].astype(str).str.len()
        + table["site_livraison_pays"].astype(str).str.len()
    ).gt(0).sum()
    logger.info(
        "Localisation site %s : %s factures (%s avec au moins un champ)",
        dataset_dir.name,
        len(table),
        int(filled),
    )
    return table


def merge_site_localisation_postes(postes: pd.DataFrame, loc: pd.DataFrame) -> pd.DataFrame:
    """Jointure postes × localisation facture ; ne remplace pas une valeur déjà renseignée."""
    if "demande_paiement_id" not in postes.columns:
        return postes
    out = postes.merge(loc, on="demande_paiement_id", how="left", suffixes=("", "_facture"))
    for field in _SITE_FIELDS:
        facture_col = f"{field}_facture"
        if facture_col not in out.columns:
            continue
        if field in out.columns:
            current = out[field].map(site_text)
            out[field] = current.where(current.astype(str).str.len().gt(0), out[facture_col].map(site_text))
        else:
            out[field] = out[facture_col].map(site_text)
        out = out.drop(columns=[facture_col])
    return out


def enrich_postes_site_localisation(postes: pd.DataFrame, dataset_dir: Path) -> pd.DataFrame:
    loc = load_invoice_site_localisation(dataset_dir)
    if loc is None:
        return postes
    return merge_site_localisation_postes(postes, loc)
