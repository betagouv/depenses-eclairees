"""Cardinalités et fréquences des libellés, à la maille poste."""

from __future__ import annotations

from typing import Any

import pandas as pd

from invoice_sampling.metadata import attach_metadata
from invoice_sampling.entite_publique import attach_entite_publique
from invoice_sampling.text import fuse_libelle, is_too_short, normalize_dedup, normalize_tfidf


def _fuse_row(row: pd.Series) -> str:
    return fuse_libelle(row.to_dict())


def prepare_frame(frame: pd.DataFrame, min_chars: int = 3) -> pd.DataFrame:
    out = attach_entite_publique(attach_metadata(frame))
    out["libelle_poste"] = out.apply(_fuse_row, axis=1)
    out["libelle_norm"] = out["libelle_poste"].map(normalize_dedup)
    out["libelle_tfidf"] = out["libelle_poste"].map(normalize_tfidf)
    out["vide"] = out["libelle_poste"].eq("")
    out["trop_court"] = out["libelle_norm"].map(lambda text: is_too_short(text, min_chars))
    out["vectorisable"] = ~out["vide"] & ~out["trop_court"] & out["libelle_tfidf"].ne("")
    freq = (
        out.groupby("libelle_norm", dropna=False)
        .agg(
            freq_postes=("demande_paiement_id", "size"),
            freq_factures=("demande_paiement_id", "nunique"),
        )
        .reset_index()
    )
    out = out.drop(columns=[col for col in ("freq_postes", "freq_factures") if col in out.columns])
    out = out.merge(freq, on="libelle_norm", how="left")
    return out


def label_summary(frame: pd.DataFrame) -> dict[str, Any]:
    n_postes = int(len(frame))
    n_factures = int(frame["demande_paiement_id"].nunique())
    exact = int(frame["libelle_poste"].nunique())
    normalized = int(frame["libelle_norm"].nunique())
    n_vides = int(frame["vide"].sum())
    n_courts = int(frame["trop_court"].sum())
    by_label = (
        frame.groupby("libelle_norm", dropna=False)
        .agg(postes=("demande_paiement_id", "size"), factures=("demande_paiement_id", "nunique"))
        .sort_values("postes", ascending=False)
    )
    postes = by_label["postes"].to_numpy()
    total = float(postes.sum()) if len(postes) else 0.0

    def share(fraction: float) -> float:
        if total <= 0 or len(postes) == 0:
            return 0.0
        cutoff = max(1, int(round(len(postes) * fraction)))
        return float(postes[:cutoff].sum() / total)

    def labels_for_mass(mass: float, column: str) -> int:
        if by_label.empty:
            return 0
        ordered = by_label.sort_values(column, ascending=False)
        cumulative = ordered[column].cumsum() / ordered[column].sum()
        return int((cumulative < mass).sum() + 1)

    quantiles = {}
    if len(postes):
        series = pd.Series(postes)
        for name, q in (("p50", 0.5), ("p90", 0.9), ("p99", 0.99)):
            quantiles[name] = float(series.quantile(q))
    return {
        "n_postes": n_postes,
        "n_factures": n_factures,
        "libelles_exacts": exact,
        "libelles_normalises": normalized,
        "proportion_vides": (n_vides / n_postes) if n_postes else 0.0,
        "n_vides": n_vides,
        "n_trop_court": n_courts,
        "n_vectorisables": int(frame["vectorisable"].sum()),
        "part_postes_top_1pct_libelles": share(0.01),
        "part_postes_top_10pct_libelles": share(0.10),
        "quantiles_frequence_postes": quantiles,
        "libelles_pour_50pct_postes": labels_for_mass(0.50, "postes"),
        "libelles_pour_80pct_postes": labels_for_mass(0.80, "postes"),
        "libelles_pour_95pct_postes": labels_for_mass(0.95, "postes"),
        "libelles_pour_50pct_factures": labels_for_mass(0.50, "factures"),
        "libelles_pour_80pct_factures": labels_for_mass(0.80, "factures"),
        "libelles_pour_95pct_factures": labels_for_mass(0.95, "factures"),
        "question": "Quelle est la taille et la concentration des libellés de postes ?",
        "limite": "La concentration des libellés n'est pas la concentration des catégories de dépenses.",
    }


def empty_field_rates(frame: pd.DataFrame) -> dict[str, float]:
    fields = [
        "nom_poste",
        "information_additionnelle_poste",
        "complement_poste",
        "note_poste",
        "note_facture",
        "site_livraison_nom_facture",
        "mode_depot",
    ]
    rates = {}
    n = max(1, len(frame))
    for name in fields:
        if name not in frame.columns:
            continue
        empty = frame[name].fillna("").astype(str).str.strip().eq("")
        rates[name] = float(empty.sum() / n)
    return rates


def collapsed_examples(frame: pd.DataFrame, limit: int = 12) -> list[dict[str, Any]]:
    """Originaux distincts qui partagent un libellé normalisé."""
    grouped = frame.groupby("libelle_norm")["libelle_poste"].agg(lambda values: sorted(set(values)))
    rows = []
    for norm, originals in grouped.items():
        if norm == "" or len(originals) < 2:
            continue
        rows.append({"libelle_norm": norm, "originaux": originals[:4], "n_originaux": len(originals)})
        if len(rows) >= limit:
            break
    return rows
