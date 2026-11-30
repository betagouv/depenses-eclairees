"""Agrégats facture : dataset + entité publique structurée."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

import pandas as pd
import pyarrow.parquet as pq

from invoice_sampling.entite_publique import ENTITE_PUBLIQUE_COLUMNS, attach_entite_publique
from invoice_sampling.site_livraison_localisation import enrich_postes_site_localisation

logger = logging.getLogger(__name__)

_POSTES_NAME = "postes.parquet"
# Jeux hors périmètre du rapport entité publique (ex. échantillon IA incomplet).
ANALYZE_EXCLUDED_DATASETS: frozenset[str] = frozenset({"20261012_resultatsia_lot2_perimetre1_a"})
_INVOICE_META_COLS = (
    "numero_facture",
    "date_depot",
    "raison_sociale_fournisseur",
    "montant_ttc_facture",
)
_READ_COLS = (
    "demande_paiement_id",
    "site_livraison_nom_facture",
    "montant_ht_poste",
    *_INVOICE_META_COLS,
    *ENTITE_PUBLIQUE_COLUMNS,
)


def _first_non_empty(values: pd.Series) -> str:
    for value in values:
        text = str(value).strip()
        if text and text.lower() not in {"nan", "none", "null"}:
            return text
    return ""


def _invoice_table(postes: pd.DataFrame, dataset: str) -> pd.DataFrame:
    work = postes.copy()
    missing = [c for c in _READ_COLS if c not in work.columns and c != "site_livraison_nom_facture"]
    if "demande_paiement_id" not in work.columns:
        raise ValueError("demande_paiement_id absent")
    if not set(ENTITE_PUBLIQUE_COLUMNS) <= set(work.columns):
        work = attach_entite_publique(work)

    rows: list[dict[str, Any]] = []
    for invoice_id, group in work.groupby("demande_paiement_id", sort=False):
        row = {"dataset": dataset, "demande_paiement_id": invoice_id}
        for col in ENTITE_PUBLIQUE_COLUMNS:
            row[col] = _first_non_empty(group[col]) if col in group.columns else ""
        if "montant_ht_poste" in group.columns:
            row["montant_ht_poste"] = float(
                pd.to_numeric(group["montant_ht_poste"], errors="coerce").sum(skipna=True)
            )
        else:
            row["montant_ht_poste"] = float("nan")
        if "site_livraison_nom_facture" in group.columns:
            row["site_livraison_nom_facture"] = _first_non_empty(group["site_livraison_nom_facture"])
        for col in ("numero_facture", "date_depot", "raison_sociale_fournisseur"):
            row[col] = _first_non_empty(group[col]) if col in group.columns else ""
        if "montant_ttc_facture" in group.columns:
            row["montant_ttc_facture"] = float(
                pd.to_numeric(group["montant_ttc_facture"], errors="coerce").max(skipna=True)
            )
        else:
            row["montant_ttc_facture"] = float("nan")
        rows.append(row)
    return pd.DataFrame(rows)


def load_dataset_invoices(dataset_dir: Path) -> pd.DataFrame:
    path = dataset_dir / _POSTES_NAME
    if not path.is_file():
        raise FileNotFoundError(f"{_POSTES_NAME} introuvable : {path}")
    schema_names = set(pq.read_schema(path).names)
    cols = [c for c in _READ_COLS if c in schema_names]
    if "demande_paiement_id" not in schema_names:
        raise ValueError(f"demande_paiement_id absent de {path}")
    if "demande_paiement_id" not in cols:
        cols.insert(0, "demande_paiement_id")
    postes = pd.read_parquet(path, columns=cols)
    postes = enrich_postes_site_localisation(postes, dataset_dir)
    postes = attach_entite_publique(postes)
    return _invoice_table(postes, dataset_dir.name)


def load_site_livraison_par_facture(root: Path, *, show_progress: bool = False) -> pd.DataFrame:
    """site_livraison_nom_facture agrégé à la maille facture (première valeur non vide)."""
    paths = sorted(root.glob(f"*/{_POSTES_NAME}"))
    if not paths:
        raise FileNotFoundError(f"Aucun {_POSTES_NAME} sous {root}")

    def _one(dataset_dir: Path) -> pd.DataFrame:
        path = dataset_dir / _POSTES_NAME
        schema_names = set(pq.read_schema(path).names)
        if "site_livraison_nom_facture" not in schema_names:
            return pd.DataFrame(columns=["dataset", "demande_paiement_id", "site_livraison_nom_facture"])
        postes = pd.read_parquet(path, columns=["demande_paiement_id", "site_livraison_nom_facture"])
        rows: list[dict[str, Any]] = []
        for invoice_id, group in postes.groupby("demande_paiement_id", sort=False):
            rows.append(
                {
                    "dataset": dataset_dir.name,
                    "demande_paiement_id": invoice_id,
                    "site_livraison_nom_facture": _first_non_empty(group["site_livraison_nom_facture"]),
                }
            )
        return pd.DataFrame(rows)

    if show_progress:
        from tqdm import tqdm

        parts = [_one(path.parent) for path in tqdm(paths, desc="Sites livraison", unit="jeu")]
    else:
        parts = [_one(path.parent) for path in paths]
    return pd.concat(parts, ignore_index=True)


def build_factures_table(
    root: Path,
    *,
    show_progress: bool = False,
    exclude_datasets: frozenset[str] = ANALYZE_EXCLUDED_DATASETS,
    include_datasets: frozenset[str] | None = None,
) -> pd.DataFrame:
    paths = sorted(root.glob(f"*/{_POSTES_NAME}"))
    if include_datasets is not None:
        paths = [p for p in paths if p.parent.name in include_datasets]
    if exclude_datasets:
        paths = [p for p in paths if p.parent.name not in exclude_datasets]
    if not paths:
        raise FileNotFoundError(f"Aucun {_POSTES_NAME} sous {root}")
    if show_progress:
        from tqdm import tqdm

        parts = [load_dataset_invoices(path.parent) for path in tqdm(paths, desc="Lecture postes", unit="jeu")]
    else:
        parts = [load_dataset_invoices(path.parent) for path in paths]
    out = pd.concat(parts, ignore_index=True)
    logger.info("%s datasets, %s factures (exclus : %s)", len(paths), len(out), sorted(exclude_datasets))
    return out


def comptage_par_type(factures: pd.DataFrame) -> pd.DataFrame:
    filled = factures[factures["entite_publique_type"].astype(str).str.strip().ne("")]
    has_amount = "montant_ht_poste" in filled.columns
    agg: dict[str, tuple[str, str]] = {"n_factures": ("demande_paiement_id", "size")}
    if has_amount:
        agg["montant_ht_poste"] = ("montant_ht_poste", "sum")
    table = filled.groupby("entite_publique_type", as_index=False).agg(**agg)
    if has_amount:
        total = float(table["montant_ht_poste"].sum(skipna=True))
        if total > 0:
            table["part_montant_ht"] = table["montant_ht_poste"] / total
        else:
            table["part_montant_ht"] = 0.0
    table = table.sort_values(["n_factures", "entite_publique_type"], ascending=[False, True])
    table.insert(0, "rang", range(1, len(table) + 1))
    return table


def _has_type(factures: pd.DataFrame) -> pd.Series:
    return factures["entite_publique_type"].astype(str).str.strip().ne("")


def _site_livraison_rempli(factures: pd.DataFrame) -> pd.Series:
    if "site_livraison_nom_facture" not in factures.columns:
        return pd.Series(False, index=factures.index)
    text = factures["site_livraison_nom_facture"].astype(str).str.strip()
    return ~text.str.lower().isin({"", "nan", "none", "null"})


def _categorie_bilan_flags(factures: pd.DataFrame) -> tuple[pd.Series, pd.Series, pd.Series]:
    """Trois postes exclusifs : avec type (hors UGAP), sans type (site renseigné), UGAP ou sans type sans site."""
    type_col = factures["entite_publique_type"].astype(str).str.strip()
    has_type = type_col.ne("")
    is_ugap = type_col.eq("UGAP")
    site_ok = _site_livraison_rempli(factures)
    exclu = is_ugap | (~has_type & ~site_ok)
    avec_type = has_type & ~is_ugap
    sans_type = ~has_type & site_ok
    return avec_type, sans_type, exclu


def _montant_ht_series(factures: pd.DataFrame) -> pd.Series:
    if "montant_ht_poste" not in factures.columns:
        return pd.Series(0.0, index=factures.index)
    return pd.to_numeric(factures["montant_ht_poste"], errors="coerce").fillna(0.0)


def factures_sans_entite(factures: pd.DataFrame) -> pd.DataFrame:
    """Conservé pour scripts legacy : sans type, commune ni CP (le site seul ne compte pas)."""
    has_type = _has_type(factures)
    has_commune = factures["entite_publique_commune"].astype(str).str.strip().ne("")
    has_cp = factures["entite_publique_code_postal"].astype(str).str.strip().ne("")
    mask = ~(has_type | has_commune | has_cp)
    cols = ["dataset", "demande_paiement_id", *ENTITE_PUBLIQUE_COLUMNS]
    return factures.loc[mask, cols].sort_values(["dataset", "demande_paiement_id"]).reset_index(drop=True)


def _flags(factures: pd.DataFrame) -> pd.DataFrame:
    out = factures.copy()
    avec_type, sans_type, exclu = _categorie_bilan_flags(factures)
    out["_avec_type"] = avec_type
    out["_sans_type"] = sans_type
    out["_exclu_site_vide_ou_ugap"] = exclu
    montant = _montant_ht_series(factures)
    out["_montant_ht"] = montant
    out["_montant_ht_avec_type"] = montant.where(avec_type, 0.0)
    out["_montant_ht_sans_type"] = montant.where(sans_type, 0.0)
    out["_montant_ht_exclu"] = montant.where(exclu, 0.0)
    return out


def comptage_par_dataset(factures: pd.DataFrame) -> pd.DataFrame:
    """Factures par jeu : total, avec type, sans type, montants HT."""
    work = _flags(factures)
    table = (
        work.groupby("dataset", as_index=False)
        .agg(
            n_factures=("demande_paiement_id", "size"),
            n_avec_type=("_avec_type", "sum"),
            n_sans_type=("_sans_type", "sum"),
            n_exclu_site_vide_ou_ugap=("_exclu_site_vide_ou_ugap", "sum"),
            montant_ht_poste=("_montant_ht", "sum"),
            montant_ht_avec_type=("_montant_ht_avec_type", "sum"),
            montant_ht_sans_type=("_montant_ht_sans_type", "sum"),
            montant_ht_exclu=("_montant_ht_exclu", "sum"),
        )
        .sort_values("dataset")
    )
    denom = table["n_factures"].where(table["n_factures"] > 0, 1)
    table["part_sans_type"] = table["n_sans_type"] / denom
    total_m = table["montant_ht_poste"].where(table["montant_ht_poste"] > 0, 1.0)
    table["part_montant_sans_type"] = table["montant_ht_sans_type"] / total_m
    return table


def factures_avec_entite_sans_type(factures: pd.DataFrame) -> pd.DataFrame:
    work = _flags(factures)
    cols = ["dataset", "demande_paiement_id", *ENTITE_PUBLIQUE_COLUMNS]
    return (
        work.loc[work["_sans_type"], cols]
        .sort_values(["dataset", "demande_paiement_id"])
        .reset_index(drop=True)
    )


def bilan_montant(factures: pd.DataFrame) -> dict[str, float]:
    work = _flags(factures)
    total = float(work["_montant_ht"].sum())
    m_avec = float(work["_montant_ht_avec_type"].sum())
    m_sans = float(work["_montant_ht_sans_type"].sum())
    m_exclu = float(work["_montant_ht_exclu"].sum())
    return {
        "montant_ht_poste_total": total,
        "montant_ht_avec_type": m_avec,
        "montant_ht_sans_type": m_sans,
        "montant_ht_exclu_site_vide_ou_ugap": m_exclu,
        "part_montant_avec_type": (m_avec / total) if total > 0 else 0.0,
        "part_montant_sans_type": (m_sans / total) if total > 0 else 0.0,
        "part_montant_exclu_site_vide_ou_ugap": (m_exclu / total) if total > 0 else 0.0,
    }


def factures_exclu_site_vide_ou_ugap(factures: pd.DataFrame) -> pd.DataFrame:
    work = _flags(factures)
    cols = ["dataset", "demande_paiement_id", *ENTITE_PUBLIQUE_COLUMNS]
    if "site_livraison_nom_facture" in work.columns:
        cols = [*cols, "site_livraison_nom_facture"]
    return (
        work.loc[work["_exclu_site_vide_ou_ugap"], cols]
        .sort_values(["dataset", "demande_paiement_id"])
        .reset_index(drop=True)
    )


_EXCLU_EXPORT_COLS = (
    "dataset",
    "demande_paiement_id",
    "motif_exclu",
    "montant_ht_poste",
    "site_livraison_nom_facture",
    *ENTITE_PUBLIQUE_COLUMNS,
    *_INVOICE_META_COLS,
)


def factures_exclu_enrichi(factures: pd.DataFrame) -> pd.DataFrame:
    """Factures exclues du bilan, avec motif (type UGAP ou site vide) et montants."""
    work = _flags(factures)
    ex = work.loc[work["_exclu_site_vide_ou_ugap"]].copy()
    is_ugap = ex["entite_publique_type"].astype(str).str.strip().eq("UGAP")
    ex["motif_exclu"] = "site_vide"
    ex.loc[is_ugap, "motif_exclu"] = "type_UGAP"
    cols = [c for c in _EXCLU_EXPORT_COLS if c in ex.columns]
    return ex[cols].sort_values(["motif_exclu", "dataset", "demande_paiement_id"]).reset_index(drop=True)


def write_report(factures: pd.DataFrame, out_dir: Path) -> dict[str, Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    paths = {
        "factures": out_dir / "factures_entite_publique.parquet",
        "comptage": out_dir / "comptage_entite_publique_type.csv",
        "comptage_dataset": out_dir / "comptage_entite_par_dataset.csv",
        "sans_entite": out_dir / "factures_sans_entite_publique.csv",
        "sans_type": out_dir / "factures_avec_entite_sans_type.csv",
        "exclu_site_vide_ou_ugap": out_dir / "factures_site_vide_ou_ugap.csv",
    }
    export_cols = ["dataset", "demande_paiement_id", *ENTITE_PUBLIQUE_COLUMNS]
    if "site_livraison_nom_facture" in factures.columns:
        export_cols.append("site_livraison_nom_facture")
    if "montant_ht_poste" in factures.columns:
        export_cols = ["dataset", "demande_paiement_id", "montant_ht_poste", *export_cols[2:]]
    for col in _INVOICE_META_COLS:
        if col in factures.columns and col not in export_cols:
            export_cols.append(col)
    factures[export_cols].to_parquet(paths["factures"], index=False)
    comptage_par_type(factures).to_csv(paths["comptage"], index=False)
    comptage_par_dataset(factures).to_csv(paths["comptage_dataset"], index=False)
    factures_sans_entite(factures).to_csv(paths["sans_entite"], index=False)
    factures_avec_entite_sans_type(factures).to_csv(paths["sans_type"], index=False)
    factures_exclu_site_vide_ou_ugap(factures).to_csv(paths["exclu_site_vide_ou_ugap"], index=False)
    if out_dir.name == "ugap_depot_pdf":
        paths["exclu"] = out_dir / "factures_exclu.csv"
        factures_exclu_enrichi(factures).to_csv(paths["exclu"], index=False)
    return paths


def run_report(
    root: Path,
    out_dir: Path,
    *,
    include_datasets: frozenset[str] | None = None,
    exclude_datasets: frozenset[str] = ANALYZE_EXCLUDED_DATASETS,
) -> dict[str, Any]:
    factures = build_factures_table(
        root,
        include_datasets=include_datasets,
        exclude_datasets=exclude_datasets,
    )
    paths = write_report(factures, out_dir)
    flags = _flags(factures)
    par_dataset = comptage_par_dataset(factures)
    montants = bilan_montant(factures)
    n_avec = int(flags["_avec_type"].sum())
    n_sans = int(flags["_sans_type"].sum())
    n_exclu = int(flags["_exclu_site_vide_ou_ugap"].sum())
    n_total = int(len(factures))
    is_ugap = factures["entite_publique_type"].astype(str).str.strip().eq("UGAP")
    site_vide_sans_type = (~_has_type(factures)) & (~_site_livraison_rempli(factures))
    return {
        "datasets_exclus": sorted(exclude_datasets),
        "datasets_inclus": sorted(include_datasets) if include_datasets is not None else None,
        "n_datasets": int(factures["dataset"].nunique()),
        "n_factures": n_total,
        "n_factures_avec_type": n_avec,
        "n_factures_sans_type": n_sans,
        "n_factures_exclu_site_vide_ou_ugap": n_exclu,
        "n_factures_exclu_ugap": int(is_ugap.sum()),
        "n_factures_exclu_sans_type_site_vide": int(site_vide_sans_type.sum()),
        "part_avec_type": (n_avec / n_total) if n_total else 0.0,
        "part_sans_type": (n_sans / n_total) if n_total else 0.0,
        "part_exclu_site_vide_ou_ugap": (n_exclu / n_total) if n_total else 0.0,
        "n_types_distincts": int(comptage_par_type(factures).shape[0]),
        **montants,
        "par_dataset": par_dataset.to_dict(orient="records"),
        "paths": {key: str(path) for key, path in paths.items()},
    }
