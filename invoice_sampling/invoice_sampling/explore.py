"""Campagne d'exploration. Aucun K n'est déclaré gagnant ici."""

from __future__ import annotations

import logging
import math
from collections import Counter
from pathlib import Path

import numpy as np
import pandas as pd

from invoice_sampling import figures
from invoice_sampling.cluster import (
    ClusterFit,
    ari_on_subsample,
    cluster_size_table,
    distances_to_assigned_center,
    example_labels,
    fit_kmeans,
    top_terms,
)
from invoice_sampling.config import SampleConfig, config_hash, config_to_dict, write_json
from invoice_sampling.metadata import supplier_identity_counts
from invoice_sampling.stats_labels import collapsed_examples, empty_field_rates, label_summary, prepare_frame
from invoice_sampling.text import normalize_light
from invoice_sampling.vectorize import fit_tfidf, mean_jaccard, neighbor_sets, tokens_covering_postes

logger = logging.getLogger(__name__)

# Au-delà de ce nombre de libellés distincts, l'ajustement se fait sur un sous-ensemble stratifié.
_FIT_CAP = 400_000
_FIT_SIZE = 200_000


def _experience(out_dir: Path, name: str) -> Path:
    path = out_dir / name
    path.mkdir(parents=True, exist_ok=True)
    (path / "figures").mkdir(exist_ok=True)
    return path


def _write_top_labels(path: Path, by_label: pd.DataFrame, *, n_postes: int, n_factures: int, limit: int = 1000) -> None:
    ranked = by_label.sort_values(
        ["postes", "factures", "libelle_norm"],
        ascending=[False, False, True],
    ).head(limit)
    table = ranked.rename(columns={"postes": "n_postes", "factures": "n_factures"}).copy()
    table.insert(0, "rang", range(1, len(table) + 1))
    table["part_postes"] = table["n_postes"] / n_postes if n_postes else 0.0
    table["part_postes_cumulee"] = table["part_postes"].cumsum()
    table["part_factures"] = table["n_factures"] / n_factures if n_factures else 0.0
    table.to_csv(path, index=False)


# Mots grammaticaux, après suppression des accents. Pas les mots de métier.
_STOPWORDS = frozenset(
    {
        "afin",
        "ainsi",
        "alors",
        "apres",
        "au",
        "aucun",
        "aucune",
        "aujourd",
        "aussi",
        "aux",
        "avant",
        "avec",
        "car",
        "ce",
        "ceci",
        "cela",
        "ces",
        "cet",
        "cette",
        "chez",
        "comme",
        "contre",
        "dans",
        "de",
        "depuis",
        "des",
        "donc",
        "dont",
        "du",
        "durant",
        "elle",
        "elles",
        "en",
        "entre",
        "et",
        "eux",
        "hors",
        "ici",
        "il",
        "ils",
        "je",
        "la",
        "le",
        "les",
        "leur",
        "leurs",
        "lorsque",
        "lui",
        "ma",
        "mais",
        "malgre",
        "me",
        "mes",
        "moi",
        "mon",
        "ne",
        "ni",
        "nos",
        "notre",
        "nous",
        "on",
        "ou",
        "par",
        "parmi",
        "pas",
        "pendant",
        "pour",
        "pres",
        "quand",
        "que",
        "qui",
        "quoi",
        "sans",
        "sauf",
        "se",
        "ses",
        "si",
        "soi",
        "son",
        "sous",
        "sur",
        "ta",
        "te",
        "tes",
        "toi",
        "ton",
        "tous",
        "tout",
        "toute",
        "toutes",
        "tu",
        "un",
        "une",
        "vers",
        "vos",
        "votre",
        "vous",
    }
)


def _keep_token(token: str) -> bool:
    """Écarte un nombre, une lettre seule ou un mot grammatical. zc5 et nb restent."""
    return len(token) > 1 and not token.isdigit() and token not in _STOPWORDS


def write_top_tokens(frame: pd.DataFrame, path: Path, *, min_occurrences: int = 50) -> None:
    """Tokens présents au moins min_occurrences fois, classés par nombre de postes."""
    if "libelle_tfidf" not in frame.columns or frame.empty:
        path.parent.mkdir(parents=True, exist_ok=True)
        pd.DataFrame(columns=["rang", "token", "n_postes", "part_postes", "n_libelles", "part_libelles", "idf"]).to_csv(
            path, index=False
        )
        return
    counts = frame["libelle_tfidf"].fillna("").astype(str).value_counts()
    n_postes = int(counts.sum())
    n_labels = int(counts.index[counts.index != ""].size)
    postes: Counter[str] = Counter()
    labels: Counter[str] = Counter()
    for text, n in counts.items():
        if not text:
            continue
        for token in set(text.split()):
            if not _keep_token(token):
                continue
            postes[token] += int(n)
            labels[token] += 1
    ranked = [
        token
        for token in sorted(postes, key=lambda token: (-postes[token], -labels[token], token))
        if postes[token] >= min_occurrences
    ]
    rows = []
    for rank, token in enumerate(ranked, start=1):
        n_token_labels = labels[token]
        idf = math.log((n_labels + 1) / (n_token_labels + 1)) + 1 if n_labels else 0.0
        rows.append(
            {
                "rang": rank,
                "token": token,
                "n_postes": postes[token],
                "part_postes": postes[token] / n_postes if n_postes else 0.0,
                "n_libelles": n_token_labels,
                "part_libelles": n_token_labels / n_labels if n_labels else 0.0,
                "idf": idf,
            }
        )
    path.parent.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(rows).to_csv(path, index=False)


def _distinct(frame: pd.DataFrame) -> pd.DataFrame:
    part = frame.loc[frame["vectorisable"]]
    if part.empty:
        return pd.DataFrame(columns=["libelle_tfidf", "libelle_norm", "freq_postes"])
    return (
        part.groupby("libelle_tfidf", as_index=False)
        .agg(libelle_norm=("libelle_norm", "first"), freq_postes=("demande_paiement_id", "size"))
        .sort_values("libelle_tfidf")
        .reset_index(drop=True)
    )


def _panel(weights: np.ndarray, seed: int, size: int = 60) -> np.ndarray:
    order = np.argsort(weights)
    if order.size == 0:
        return order
    buckets = np.array_split(order, 3)
    rng = np.random.default_rng(seed)
    picked: list[int] = []
    quota = max(1, size // 3)
    for bucket in buckets:
        if bucket.size == 0:
            continue
        take = min(quota, bucket.size)
        picked.extend(int(value) for value in rng.choice(bucket, size=take, replace=False))
    return np.array(sorted(set(picked)), dtype=int)


def _section(title: str, question: str, effectif: str, limite: str, figure: str) -> str:
    return "\n".join(
        [
            f"## {title}",
            "",
            f"Question : {question}",
            "",
            f"Effectif : {effectif}",
            "",
            f"Limite : {limite}",
            "",
            f"![{title}]({figure})",
            "",
        ]
    )


def annotate_clusters(frame: pd.DataFrame, config: SampleConfig) -> pd.DataFrame:
    """Vectorise puis affecte un amas. Les postes non vectorisables restent à -1."""
    out = frame.copy()
    table = _distinct(out)
    out["cluster_id"] = -1
    out["distance"] = np.nan
    if table.empty:
        return out
    cell = fit_tfidf(
        table["libelle_tfidf"].tolist(),
        max_features=config.max_features,
        min_df=config.min_df,
        max_df=config.max_df,
    )
    if cell.matrix is None or cell.error:
        logger.warning("Vectorisation impossible : %s", cell.error)
        return out
    fit = fit_kmeans(
        cell.matrix,
        k=min(config.k, cell.matrix.shape[0]),
        seed=config.seed,
        batch_size=config.batch_size,
        n_init=config.n_init,
    )
    if fit.labels is None or fit.distances is None:
        logger.warning("Clustering impossible : %s", fit.error)
        return out
    by_text = dict(zip(table["libelle_tfidf"], fit.labels, strict=True))
    by_distance = dict(zip(table["libelle_tfidf"], fit.distances, strict=True))
    vectorisable = out["vectorisable"].to_numpy()
    out.loc[vectorisable, "cluster_id"] = out.loc[vectorisable, "libelle_tfidf"].map(by_text).fillna(-1).astype(int)
    out.loc[vectorisable, "distance"] = out.loc[vectorisable, "libelle_tfidf"].map(by_distance)
    return out


def run_exploration(
    frame: pd.DataFrame,
    out_dir: Path,
    config: SampleConfig,
    load_metrics: dict | None = None,
) -> dict:
    out_dir.mkdir(parents=True, exist_ok=True)
    prepared = prepare_frame(frame, min_chars=config.min_label_chars)
    prepared.to_parquet(out_dir / "postes.parquet", index=False)
    sections: list[str] = [
        "# Exploration des postes de facture",
        "",
        "Les amas décrivent des proximités de libellés. Ce ne sont pas des catégories de dépenses.",
        "",
        "Aucune cellule de la grille n'est déclarée gagnante dans ce sommaire.",
        "",
    ]
    summary = label_summary(prepared)
    by_label = (
        prepared.groupby("libelle_norm", dropna=False)
        .agg(postes=("demande_paiement_id", "size"), factures=("demande_paiement_id", "nunique"))
        .reset_index()
    )

    parse_dir = _experience(out_dir, "00_parse")
    parse_metrics = load_metrics or {
        "n_physical": int(len(prepared)),
        "n_reassembled": 0,
        "n_accepted": int(len(prepared)),
        "n_rejected": 0,
        "widths": {},
        "question": "Combien de lignes deviennent un poste fiable ?",
        "limite": "Jeu déjà accepté : pas de rejet de parse à rejouer.",
    }
    write_json(parse_dir / "metrics.json", parse_metrics)
    write_json(parse_dir / "config.json", config_to_dict(config))
    figures.parse_quality(parse_dir / "figures" / "00_qualite_parse.png", parse_metrics)
    sections.append(
        _section(
            "Qualité du parse",
            parse_metrics["question"],
            f"{parse_metrics['n_accepted']} postes acceptés, {parse_metrics['n_rejected']} lignes rejetées.",
            parse_metrics["limite"],
            "00_parse/figures/00_qualite_parse.png",
        )
    )

    size_dir = _experience(out_dir, "01_taille")
    rates = empty_field_rates(prepared)
    light = prepared["libelle_poste"].map(normalize_light)
    norm_counts = {
        "exacts": int(prepared["libelle_poste"].nunique()),
        "legers": int(light.nunique()),
        "dedupliques": int(prepared["libelle_norm"].nunique()),
    }
    size_metrics = {
        **summary,
        "taux_vides": rates,
        "cardinalite_normalisation": norm_counts,
        "exemples_fusionnes": collapsed_examples(prepared),
        "config_hash": config_hash(config),
    }
    write_json(size_dir / "metrics.json", size_metrics)
    write_json(size_dir / "config.json", config_to_dict(config))
    _write_top_labels(
        size_dir / "top1000_libelles.csv",
        by_label,
        n_postes=int(summary["n_postes"]),
        n_factures=int(summary["n_factures"]),
    )
    write_top_tokens(prepared, out_dir / f"{out_dir.name}_1000_tokens.csv")
    figure_dir = size_dir / "figures"
    postes = prepared.groupby("demande_paiement_id").size()
    figures.postes_par_facture(figure_dir / "01_postes_par_facture.png", postes)
    figures.longueur_libelles(
        figure_dir / "02_longueur_libelles.png",
        prepared["libelle_poste"],
        prepared["libelle_norm"],
    )
    figures.cardinalite(figure_dir / "03_cardinalite.png", summary)
    figures.rang_frequence(figure_dir / "04_rang_frequence.png", by_label)
    figures.concentration(figure_dir / "05_concentration_libelles.png", by_label)
    figures.couverture_cumulative(figure_dir / "06_couverture_cumulative.png", by_label)
    figures.champs_vides(figure_dir / "07_champs_vides.png", rates)
    figures.effet_normalisation(figure_dir / "08_effet_normalisation.png", norm_counts)
    sections.append(
        _section(
            "Taille du corpus",
            summary["question"],
            (
                f"{summary['n_postes']} postes, {summary['n_factures']} factures, "
                f"{summary['libelles_normalises']} libellés normalisés."
            ),
            summary["limite"],
            "01_taille/figures/05_concentration_libelles.png",
        )
    )
    sections.append(
        _section(
            "Effet de la normalisation",
            "Le masquage des dates et des références réduit-il la cardinalité sans tout confondre ?",
            str(norm_counts),
            "Une baisse de cardinalité ne prouve pas que les libellés fusionnés sont le même achat.",
            "01_taille/figures/08_effet_normalisation.png",
        )
    )

    table = _distinct(prepared)
    texts = table["libelle_tfidf"].tolist()
    weights = table["freq_postes"].to_numpy(dtype=float) if not table.empty else np.array([])
    tfidf_dir = _experience(out_dir, "02_tfidf")
    cells = []
    kept = []
    for max_features in config.vocab_grid:
        for min_df in config.min_df_grid:
            logger.info("TF-IDF max_features=%s min_df=%s", max_features, min_df)
            cell = fit_tfidf(texts, max_features=max_features, min_df=min_df, max_df=config.max_df)
            cells.append(cell.metrics())
            kept.append(cell)
    token_mass = tokens_covering_postes(texts, weights) if len(texts) else 0
    names = [
        f"{cell.max_features // 1000}k/df{cell.min_df}"
        if cell.max_features >= 1000
        else f"{cell.max_features}/df{cell.min_df}"
        for cell in kept
    ]
    panel = _panel(weights, config.seed) if len(texts) else np.array([], dtype=int)
    neighbor_cache = []
    for cell in kept:
        if cell.matrix is None or panel.size == 0:
            neighbor_cache.append(None)
        else:
            neighbor_cache.append(neighbor_sets(cell.matrix, panel, k=min(10, max(0, cell.matrix.shape[0] - 1))))
    jaccard = np.eye(len(kept))
    for i, left in enumerate(neighbor_cache):
        for j in range(i + 1, len(kept)):
            right = neighbor_cache[j]
            score = mean_jaccard(left, right) if left is not None and right is not None else 0.0
            jaccard[i, j] = jaccard[j, i] = score
    figures.grille_tfidf(tfidf_dir / "figures" / "10_grille_tfidf.png", cells)
    figures.stabilite_voisins(tfidf_dir / "figures" / "11_stabilite_voisins.png", names, jaccard)
    tfidf_metrics = {
        "cells": cells,
        "voisins": names,
        "jaccard": [[round(float(value), 4) for value in row] for row in jaccard],
        "tokens_couvrant_au_moins_10_postes": token_mass,
        "question": "Comment la taille du vocabulaire et min_df changent-ils la matrice sparse ?",
        "limite": (
            "min_df compte des libellés distincts, pas des postes. "
            "Un token très répété dans un seul libellé peut disparaître."
        ),
        "config_hash": config_hash(config),
    }
    write_json(tfidf_dir / "metrics.json", tfidf_metrics)
    write_json(tfidf_dir / "config.json", config_to_dict(config))
    sections.append(
        _section(
            "Grille TF-IDF",
            tfidf_metrics["question"],
            f"{len(texts)} libellés distincts vectorisables. Tokens couvrant au moins 10 postes : {token_mass}.",
            tfidf_metrics["limite"],
            "02_tfidf/figures/10_grille_tfidf.png",
        )
    )

    cluster_dir = _experience(out_dir, "03_cluster")
    reference = _reference_cell(kept, config)
    cluster_metrics: dict = {
        "espace": None,
        "fits": [],
        "ari": [],
        "batch": [],
        "question": "Comment K change-t-il la taille et la stabilité des amas ?",
        "limite": "Un amas lisible n'est pas une catégorie de dépense. La silhouette n'est pas le critère de choix.",
        "config_hash": config_hash(config),
    }
    tables_for_plot: dict[str, list[dict]] = {}
    examples: list[str] = [
        "# Exemples d'amas",
        "",
        "Ces listes servent à lire les groupes. Elles ne nomment pas des catégories.",
        "",
    ]
    if reference is None or reference.matrix is None:
        cluster_metrics["espace"] = "vectorisation de référence indisponible"
    else:
        cluster_metrics["espace"] = {
            "max_features": reference.max_features,
            "min_df": reference.min_df,
            "n_labels": reference.n_labels,
        }
        matrix = reference.matrix
        batch_rows = _batch_comparison(matrix, config)
        cluster_metrics["batch"] = batch_rows
        figures.batch_sizes(cluster_dir / "figures" / "25_batch_size.png", batch_rows)
        by_k: dict[int, list[ClusterFit]] = {}
        for k in config.k_grid:
            by_k[k] = []
            for seed in config.cluster_seeds:
                logger.info("KMeans k=%s seed=%s", k, seed)
                fit = _fit_corpus(
                    matrix,
                    weights,
                    k=k,
                    seed=seed,
                    batch_size=config.batch_size,
                    n_init=config.n_init,
                )
                by_k[k].append(fit)
                cluster_metrics["fits"].append(
                    {
                        "k": k,
                        "seed": seed,
                        "n_iter": fit.n_iter,
                        "inertia": fit.inertia,
                        "seconds": fit.seconds,
                        "error": fit.error,
                    }
                )
            usable = [fit for fit in by_k[k] if fit.labels is not None]
            if len(usable) >= 2:
                score = ari_on_subsample(usable[0].labels, usable[1].labels, sample_seed=config.seed)
                cluster_metrics["ari"].append({"k": k, "ari": score})
            if usable:
                first = usable[0]
                table_rows = cluster_size_table(first.labels, weights)
                tables_for_plot[f"K={k}"] = table_rows
                term_names = (
                    np.asarray(reference.vectorizer.get_feature_names_out())
                    if reference.vectorizer is not None
                    else None
                )
                _append_examples(examples, first, texts, table_rows, term_names)
        figures.tailles_amas(
            cluster_dir / "figures" / "20_taille_amas_libelles.png",
            tables_for_plot,
            "n_libelles",
            "Taille des amas en libellés distincts",
        )
        figures.tailles_amas(
            cluster_dir / "figures" / "21_taille_amas_postes.png",
            tables_for_plot,
            "n_postes",
            "Taille des amas en postes",
        )
        figures.masse_cumulative(cluster_dir / "figures" / "22_masse_cumulative.png", tables_for_plot)
        figures.stabilite_ari(cluster_dir / "figures" / "23_stabilite_ari.png", cluster_metrics["ari"])
        (cluster_dir / "24_exemples_amas.md").write_text("\n".join(examples), encoding="utf-8")
    for cell in kept:
        cell.matrix = None
        cell.vectorizer = None
    write_json(cluster_dir / "metrics.json", cluster_metrics)
    write_json(cluster_dir / "config.json", config_to_dict(config))
    sections.append(
        _section(
            "Grille de clustering",
            cluster_metrics["question"],
            f"Espace de référence : {cluster_metrics['espace']}.",
            cluster_metrics["limite"],
            "03_cluster/figures/22_masse_cumulative.png",
        )
    )

    meta_dir = _experience(out_dir, "04_meta")
    identity = supplier_identity_counts(prepared)
    poste_counts = prepared.groupby("siret_fournisseur").size().to_numpy()
    facture_counts = prepared.groupby("siret_fournisseur")["demande_paiement_id"].nunique().to_numpy()
    pair = prepared.groupby(["siret_fournisseur", "libelle_norm"]).size().rename("pair_n")
    paired = prepared.join(pair, on=["siret_fournisseur", "libelle_norm"])
    part_couple = float((paired["pair_n"] > 1).mean()) if len(paired) else 0.0
    mono = prepared.groupby("demande_paiement_id")["libelle_norm"].nunique()
    part_mono = float((mono == 1).mean()) if len(mono) else 0.0
    amounts = pd.to_numeric(prepared["montant_ht_poste"], errors="coerce")
    n_illisible = int(prepared["montant_ht_illisible"].sum()) if "montant_ht_illisible" in prepared else 0
    meta_metrics = {
        "fournisseurs": identity,
        "montants": {
            "nuls": int((amounts == 0).sum()),
            "negatifs": int((amounts < 0).sum()),
            "absents": int(amounts.isna().sum()) - n_illisible,
            "illisibles": n_illisible,
        },
        "hors_2025": int(prepared["annee_hors_2025"].sum()) if "annee_hors_2025" in prepared else 0,
        "part_couples_repetes": part_couple,
        "part_factures_mono_libelle": part_mono,
        "question": "Comment varient fournisseurs, montants et mois, sans entrer dans le TF-IDF ?",
        "limite": (
            "Un fournisseur n'est pas une catégorie. L'année observée ne suffit pas à une tendance pluriannuelle."
        ),
    }
    write_json(meta_dir / "metrics.json", meta_metrics)
    write_json(meta_dir / "config.json", config_to_dict(config))
    figures.lorenz_fournisseurs(meta_dir / "figures" / "30_fournisseurs_lorenz.png", poste_counts, facture_counts)
    figures.montants(meta_dir / "figures" / "31_montants.png", prepared["montant_ht_poste"], n_illisible=n_illisible)
    figures.mois(meta_dir / "figures" / "32_mois_2025.png", prepared)
    figures.repetitions(meta_dir / "figures" / "33_repetitions.png", part_couple, part_mono)
    sections.append(
        _section(
            "Métadonnées",
            meta_metrics["question"],
            f"{identity['n_siret']} SIRET fournisseurs.",
            meta_metrics["limite"],
            "04_meta/figures/30_fournisseurs_lorenz.png",
        )
    )
    (out_dir / "explore.md").write_text("\n".join(sections), encoding="utf-8")
    return {"summary": summary, "tfidf": tfidf_metrics, "cluster": cluster_metrics, "meta": meta_metrics}


def _reference_cell(cells, config: SampleConfig):
    for cell in cells:
        if cell.max_features == config.max_features and cell.min_df == config.min_df and cell.matrix is not None:
            return cell
    for cell in cells:
        if cell.matrix is not None:
            return cell
    return None


def _stratified_indices(weights: np.ndarray, size: int, seed: int) -> np.ndarray:
    n_samples = int(weights.shape[0])
    if size >= n_samples:
        return np.arange(n_samples)
    order = np.argsort(weights)
    buckets = [bucket for bucket in np.array_split(order, 10) if bucket.size]
    rng = np.random.default_rng(seed)
    quota = size // len(buckets)
    picked: list[int] = []
    for bucket in buckets:
        take = min(int(bucket.size), quota)
        if take:
            picked.extend(int(value) for value in rng.choice(bucket, size=take, replace=False))
    short = size - len(picked)
    if short > 0:
        leftover = np.setdiff1d(np.arange(n_samples), np.array(picked, dtype=int), assume_unique=False)
        extra = min(short, int(leftover.size))
        if extra:
            picked.extend(int(value) for value in rng.choice(leftover, size=extra, replace=False))
    return np.sort(np.array(picked, dtype=int))


def _fit_corpus(matrix, weights: np.ndarray, *, k: int, seed: int, batch_size: int, n_init: int) -> ClusterFit:
    """Ajuste sur tous les libellés, ou sur 200 000 stratifiés puis prédit si le corpus dépasse 400 000."""
    if matrix.shape[0] <= _FIT_CAP:
        return fit_kmeans(matrix, k=k, seed=seed, batch_size=batch_size, n_init=n_init)
    chosen = _stratified_indices(weights, _FIT_SIZE, seed)
    fit = fit_kmeans(matrix[chosen], k=k, seed=seed, batch_size=batch_size, n_init=n_init)
    if fit.model is None or fit.model.cluster_centers_ is None:
        return fit
    labels = fit.model.predict(matrix).astype(np.int32)
    fit.labels = labels
    fit.distances = distances_to_assigned_center(matrix, fit.model.cluster_centers_, labels)
    return fit


def _batch_comparison(matrix, config: SampleConfig) -> list[dict]:
    n_samples = matrix.shape[0]
    k = min(config.k_grid[0], n_samples) if config.k_grid else 0
    if k < 2:
        return []
    take = min(n_samples, 4000)
    rng = np.random.default_rng(config.seed)
    chosen = np.sort(rng.choice(n_samples, size=take, replace=False))
    subset = matrix[chosen]
    rows = []
    for batch_size in config.batch_grid:
        fit = fit_kmeans(
            subset,
            k=min(k, subset.shape[0]),
            seed=config.seed,
            batch_size=batch_size,
            n_init=config.n_init,
        )
        rows.append(
            {
                "batch_size": batch_size,
                "inertia": fit.inertia,
                "n_iter": fit.n_iter,
                "seconds": fit.seconds,
                "error": fit.error,
            }
        )
    return rows


def _append_examples(
    lines: list[str],
    fit: ClusterFit,
    texts: list[str],
    table_rows: list[dict],
    term_names: np.ndarray | None,
) -> None:
    if fit.model is None or fit.labels is None or fit.distances is None:
        return
    if term_names is None:
        term_names = np.array([str(index) for index in range(fit.model.cluster_centers_.shape[1])])
    ordered = sorted(table_rows, key=lambda row: row["n_libelles"])
    if not ordered:
        return
    picks = [ordered[0], ordered[len(ordered) // 2], ordered[-1]]
    lines.append(f"## K = {fit.k}, graine {fit.seed}")
    lines.append("")
    for row in picks:
        cluster_id = int(row["cluster_id"])
        examples = example_labels(texts, fit.labels, fit.distances, cluster_id)
        terms = top_terms(fit.model, term_names, cluster_id)
        lines.append(f"### Amas {cluster_id} ({row['n_libelles']} libellés, {row['n_postes']} postes)")
        lines.append("")
        lines.append("Termes de plus forte coordonnée : " + ", ".join(terms))
        lines.append("")
        lines.append("Proches :")
        for text in examples["proches"]:
            lines.append(f"- {text}")
        lines.append("")
        lines.append("Lointains :")
        for text in examples["lointains"]:
            lines.append(f"- {text}")
        lines.append("")
