"""Graphiques d'exploration. Une figure, une question."""

from __future__ import annotations

import os
from pathlib import Path

os.environ.setdefault("MPLCONFIGDIR", str(Path.home() / ".cache" / "invoice-sampling-mpl"))

import matplotlib

matplotlib.use("Agg", force=True)

import matplotlib.pyplot as plt

import numpy as np
import pandas as pd


def _save(fig: plt.Figure, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)


def parse_quality(path: Path, metrics: dict) -> None:
    labels = ["physiques", "réassemblées", "acceptées", "rejetées"]
    values = [
        metrics["n_physical"],
        metrics["n_reassembled"],
        metrics["n_accepted"],
        metrics["n_rejected"],
    ]
    fig, axes = plt.subplots(1, 2, figsize=(10, 4))
    axes[0].bar(labels, values)
    axes[0].set_title("Lecture du CSV")
    axes[0].set_ylabel("lignes")
    widths = metrics.get("widths") or {}
    if widths:
        keys = sorted(int(key) for key in widths)
        axes[1].bar([str(key) for key in keys], [widths[str(key)] for key in keys])
    axes[1].set_title("Largeur des enregistrements parsés")
    axes[1].set_xlabel("nombre de champs")
    _save(fig, path)


def postes_par_facture(path: Path, counts: pd.Series) -> None:
    values = counts.to_numpy()
    fig, axes = plt.subplots(1, 2, figsize=(10, 4))
    axes[0].hist(values, bins=min(40, max(5, len(np.unique(values)))))
    axes[0].set_title("Postes par facture")
    axes[0].set_xlabel("postes")
    axes[0].set_ylabel("factures")
    ordered = np.sort(values)
    y = np.arange(1, len(ordered) + 1) / max(1, len(ordered))
    axes[1].plot(ordered, y)
    axes[1].set_title("Fonction de répartition")
    axes[1].set_xlabel("postes")
    axes[1].set_ylabel("part des factures")
    _save(fig, path)


def longueur_libelles(path: Path, original: pd.Series, normalized: pd.Series) -> None:
    fig, ax = plt.subplots(figsize=(8, 4))
    ax.hist(original.str.len(), bins=40, alpha=0.7, label="original")
    ax.hist(normalized.str.len(), bins=40, alpha=0.7, label="normalisé")
    ax.set_title("Longueur des libellés")
    ax.set_xlabel("caractères")
    ax.legend()
    _save(fig, path)


def cardinalite(path: Path, summary: dict) -> None:
    labels = ["exacts", "normalisés", "vides", "trop courts"]
    values = [
        summary["libelles_exacts"],
        summary["libelles_normalises"],
        summary["n_vides"],
        summary["n_trop_court"],
    ]
    fig, ax = plt.subplots(figsize=(7, 4))
    ax.bar(labels, values)
    ax.set_title("Cardinalité des libellés")
    ax.set_ylabel("effectif")
    _save(fig, path)


def rang_frequence(path: Path, by_label: pd.DataFrame) -> None:
    fig, ax = plt.subplots(figsize=(7, 4))
    if not by_label.empty:
        ordered = by_label.sort_values("postes", ascending=False)
        ranks = np.arange(1, len(ordered) + 1)
        ax.loglog(ranks, ordered["postes"].to_numpy(), label="postes")
        ax.loglog(ranks, ordered["factures"].to_numpy(), label="factures")
        ax.legend()
    ax.set_title("Rang-fréquence des libellés normalisés")
    ax.set_xlabel("rang")
    ax.set_ylabel("effectif")
    _save(fig, path)


def _lorenz(weights: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    if weights.size == 0 or weights.sum() <= 0:
        return np.array([0.0, 1.0]), np.array([0.0, 1.0])
    ordered = np.sort(weights)
    cumulative = np.cumsum(ordered) / ordered.sum()
    share = np.arange(1, len(ordered) + 1) / len(ordered)
    return np.r_[0.0, share], np.r_[0.0, cumulative]


def concentration(path: Path, by_label: pd.DataFrame) -> None:
    fig, ax = plt.subplots(figsize=(6, 5))
    x_postes, y_postes = _lorenz(by_label["postes"].to_numpy() if not by_label.empty else np.array([]))
    x_factures, y_factures = _lorenz(by_label["factures"].to_numpy() if not by_label.empty else np.array([]))
    ax.plot(x_postes, y_postes, label="postes")
    ax.plot(x_factures, y_factures, label="factures")
    ax.plot([0, 1], [0, 1], linestyle="--", linewidth=1)
    ax.set_title("Concentration des libellés")
    ax.set_xlabel("part des libellés")
    ax.set_ylabel("part de la masse")
    ax.legend()
    _save(fig, path)


def couverture_cumulative(path: Path, by_label: pd.DataFrame) -> None:
    fig, ax = plt.subplots(figsize=(7, 4))
    if not by_label.empty:
        for column, label in (("postes", "postes"), ("factures", "factures")):
            ordered = np.sort(by_label[column].to_numpy())[::-1]
            cumulative = np.cumsum(ordered) / ordered.sum()
            ax.plot(np.arange(1, len(cumulative) + 1), cumulative, label=label)
        ax.legend()
    ax.set_title("Couverture cumulative des libellés")
    ax.set_xlabel("libellés distincts")
    ax.set_ylabel("part couverte")
    _save(fig, path)


def champs_vides(path: Path, rates: dict[str, float]) -> None:
    fig, ax = plt.subplots(figsize=(9, 4))
    names = list(rates)
    ax.barh(names, [rates[name] for name in names])
    ax.set_xlim(0, 1)
    ax.set_title("Part de valeurs vides par champ")
    ax.set_xlabel("part")
    _save(fig, path)


def effet_normalisation(path: Path, counts: dict[str, int]) -> None:
    fig, ax = plt.subplots(figsize=(7, 4))
    ax.bar(list(counts), list(counts.values()))
    ax.set_title("Effet de la normalisation sur la cardinalité")
    ax.set_ylabel("libellés distincts")
    _save(fig, path)


def grille_tfidf(path: Path, cells: list[dict]) -> None:
    fig, axes = plt.subplots(2, 2, figsize=(10, 7))
    labels = [f"{cell['max_features'] // 1000}k/df{cell['min_df']}" for cell in cells]
    ok = [cell.get("error") is None for cell in cells]

    def series(key: str) -> list[float]:
        return [float(cell[key] or 0) if flag else 0 for cell, flag in zip(cells, ok, strict=True)]

    axes[0, 0].bar(labels, series("vocabulary_size"))
    axes[0, 0].set_title("Vocabulaire réel")
    axes[0, 1].bar(labels, series("median_nnz"))
    axes[0, 1].set_title("Valeurs non nulles (médiane)")
    axes[1, 0].bar(labels, [value / 1e6 for value in series("memory_bytes")])
    axes[1, 0].set_title("Mémoire sparse (Mo)")
    axes[1, 1].bar(labels, series("seconds"))
    axes[1, 1].set_title("Durée (s)")
    for ax in axes.ravel():
        ax.tick_params(axis="x", rotation=45)
    _save(fig, path)


def stabilite_voisins(path: Path, names: list[str], matrix: np.ndarray) -> None:
    fig, ax = plt.subplots(figsize=(6, 5))
    image = ax.imshow(matrix, vmin=0, vmax=1)
    ax.set_xticks(range(len(names)), names, rotation=45, ha="right")
    ax.set_yticks(range(len(names)), names)
    ax.set_title("Jaccard moyen des 10 voisins")
    fig.colorbar(image, ax=ax)
    _save(fig, path)


def tailles_amas(path: Path, tables: dict[str, list[dict]], column: str, title: str) -> None:
    fig, ax = plt.subplots(figsize=(8, 4))
    for name, rows in tables.items():
        sizes = sorted(row[column] for row in rows)
        if not sizes:
            continue
        ax.plot(np.arange(1, len(sizes) + 1), sizes, label=name)
    ax.set_yscale("log")
    ax.set_title(title)
    ax.set_xlabel("amas, du plus petit au plus grand")
    ax.set_ylabel(column)
    ax.legend()
    _save(fig, path)


def masse_cumulative(path: Path, tables: dict[str, list[dict]]) -> None:
    fig, ax = plt.subplots(figsize=(8, 4))
    for name, rows in tables.items():
        masses = sorted((row["n_postes"] for row in rows), reverse=True)
        if not masses or sum(masses) == 0:
            continue
        cumulative = np.cumsum(masses) / sum(masses)
        ax.plot(np.arange(1, len(cumulative) + 1), cumulative, label=name)
    ax.set_title("Part des postes dans les plus gros amas")
    ax.set_xlabel("amas")
    ax.set_ylabel("part cumulée des postes")
    ax.legend()
    _save(fig, path)


def stabilite_ari(path: Path, rows: list[dict]) -> None:
    fig, ax = plt.subplots(figsize=(6, 4))
    if rows:
        ax.bar([str(row["k"]) for row in rows], [row["ari"] or 0 for row in rows])
    ax.set_ylim(0, 1)
    ax.set_title("Stabilité des amas entre deux graines")
    ax.set_xlabel("K")
    ax.set_ylabel("ARI")
    _save(fig, path)


def lorenz_fournisseurs(path: Path, poste_counts: np.ndarray, facture_counts: np.ndarray) -> None:
    fig, ax = plt.subplots(figsize=(6, 5))
    x1, y1 = _lorenz(poste_counts)
    x2, y2 = _lorenz(facture_counts)
    ax.plot(x1, y1, label="postes")
    ax.plot(x2, y2, label="factures")
    ax.plot([0, 1], [0, 1], linestyle="--", linewidth=1)
    ax.set_title("Concentration par SIRET fournisseur")
    ax.set_xlabel("part des fournisseurs")
    ax.set_ylabel("part de la masse")
    ax.legend()
    _save(fig, path)


def montants(path: Path, amounts: pd.Series, n_illisible: int = 0) -> None:
    numeric = pd.to_numeric(amounts, errors="coerce")
    n_absent = int(numeric.isna().sum()) - n_illisible
    n_zero = int((numeric == 0).sum())
    n_neg = int((numeric < 0).sum())
    positive = numeric[numeric > 0]
    fig, ax = plt.subplots(figsize=(8, 4))
    if not positive.empty:
        ax.hist(np.log10(positive.to_numpy()), bins=40)
    ax.set_title(
        f"Montants HT positifs (log10) — nuls {n_zero}, négatifs {n_neg}, absents {n_absent}, illisibles {n_illisible}"
    )
    ax.set_xlabel("log10 du montant")
    ax.set_ylabel("postes")
    _save(fig, path)


def mois(path: Path, frame: pd.DataFrame) -> None:
    fig, ax = plt.subplots(figsize=(8, 4))
    if not frame.empty and "mois" in frame.columns:
        counts = frame.groupby("mois").agg(
            postes=("demande_paiement_id", "size"),
            factures=("demande_paiement_id", "nunique"),
        )
        counts = counts[counts.index.astype(str).str.startswith("2025")]
        ax.plot(counts.index.astype(str), counts["postes"], label="postes")
        ax.plot(counts.index.astype(str), counts["factures"], label="factures")
        ax.legend()
        ax.tick_params(axis="x", rotation=45)
    ax.set_title("Volume en 2025")
    _save(fig, path)


def repetitions(path: Path, part_couple: float, part_mono: float) -> None:
    fig, ax = plt.subplots(figsize=(6, 4))
    ax.bar(["couple fournisseur-libellé répété", "factures mono-libellé"], [part_couple, part_mono])
    ax.set_ylim(0, 1)
    ax.set_title("Répétitions")
    ax.set_ylabel("part")
    _save(fig, path)


def batch_sizes(path: Path, rows: list[dict]) -> None:
    fig, ax = plt.subplots(figsize=(6, 4))
    if rows:
        ax.bar([str(row["batch_size"]) for row in rows], [row.get("inertia") or 0 for row in rows])
    ax.set_title("Inertie selon la taille de lot")
    ax.set_xlabel("batch_size")
    ax.set_ylabel("inertie")
    _save(fig, path)


def couverture_tirage(path: Path, curve: pd.DataFrame) -> None:
    fig, ax = plt.subplots(figsize=(7, 4))
    if not curve.empty:
        ax.plot(curve["n_factures"], curve["amas"], label="amas")
        ax.plot(curve["n_factures"], curve["libelles"], label="libellés")
        ax.legend()
    ax.set_title("Couverture selon le nombre de factures tirées")
    ax.set_xlabel("factures")
    ax.set_ylabel("effectif distinct")
    _save(fig, path)
