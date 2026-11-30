"""Tirage de factures entières. Le clustering reste à la maille poste."""

from __future__ import annotations

import math
import random
from dataclasses import dataclass

import numpy as np
import pandas as pd

from invoice_sampling.config import SampleConfig

CANAL_REPRESENTATIF = "representatif"
CANAL_COUVERTURE = "couverture"
CANAL_ATYPIQUE = "atypique"
QUEUE_MAX_LABELS = 5


@dataclass
class InvoiceView:
    invoice_id: str
    siret: str
    clusters: frozenset[int]
    norms: frozenset[str]
    gap: float
    score_atypique: float
    motif_atypique: str
    cluster_atypique: int
    signal_montant_seul: bool
    n_postes: int


def _apportion(total: int, weights: dict[int, float]) -> dict[int, int]:
    if total <= 0 or not weights:
        return {key: 0 for key in weights}
    weight_sum = sum(weights.values())
    if weight_sum <= 0:
        return {key: 0 for key in weights}
    raw = {key: total * weight / weight_sum for key, weight in weights.items()}
    base = {key: int(math.floor(value)) for key, value in raw.items()}
    leftover = total - sum(base.values())
    order = sorted(weights, key=lambda key: (raw[key] - base[key], weights[key]), reverse=True)
    for key in order[:leftover]:
        base[key] += 1
    return base


def _rank_high(values: pd.Series) -> pd.Series:
    numeric = pd.to_numeric(values, errors="coerce")
    if numeric.nunique(dropna=True) <= 1:
        return pd.Series(np.nan, index=values.index)
    return numeric.rank(method="average", pct=True)


def _robust_abs_z(amounts: pd.Series) -> pd.Series:
    numeric = pd.to_numeric(amounts, errors="coerce")
    logged = np.log1p(np.abs(numeric.to_numpy(dtype=float)))
    valid = numeric.notna().to_numpy()
    result = np.full(len(numeric), np.nan)
    if valid.sum() == 0:
        return pd.Series(result, index=amounts.index)
    observed = logged[valid]
    median = float(np.median(observed))
    mad = float(np.median(np.abs(observed - median)))
    if mad == 0:
        result[valid] = 0.0
    else:
        result[valid] = np.abs(0.6745 * (observed - median) / mad)
    return pd.Series(result, index=amounts.index)


def _invoice_views(frame: pd.DataFrame, atypical: pd.DataFrame) -> list[InvoiceView]:
    label_median = (
        frame.loc[pd.to_numeric(frame["montant_ht_poste"], errors="coerce") > 0]
        .groupby("libelle_norm")["montant_ht_poste"]
        .median()
    )
    best_by_invoice: dict[str, pd.Series] = {}
    if not atypical.empty:
        for invoice_id, scored in atypical.groupby("demande_paiement_id", sort=False):
            best_by_invoice[str(invoice_id)] = scored.sort_values("score", ascending=False).iloc[0]
    views = []
    for invoice_id, group in frame.groupby("demande_paiement_id", sort=True):
        norms = frozenset(group["libelle_norm"].astype(str))
        clusters = frozenset(int(value) for value in group["cluster_id"] if int(value) >= 0)
        siret = str(group["siret_fournisseur"].iloc[0])
        frequent = group.sort_values("freq_postes", ascending=False).iloc[0]
        median = label_median.get(frequent["libelle_norm"], np.nan)
        amount = pd.to_numeric(frequent["montant_ht_poste"], errors="coerce")
        gap = float(abs(amount - median)) if pd.notna(amount) and pd.notna(median) else 0.0
        best = best_by_invoice.get(str(invoice_id))
        if best is None:
            score, motif, cluster_id, amount_only = 0.0, "", -1, False
        else:
            score = float(best["score"])
            motif = str(best["motif"])
            cluster_id = int(best["cluster_id"])
            amount_only = bool(best["signal_montant_seul"])
        views.append(
            InvoiceView(
                invoice_id=str(invoice_id),
                siret=siret,
                clusters=clusters,
                norms=norms,
                gap=gap,
                score_atypique=score,
                motif_atypique=motif,
                cluster_atypique=cluster_id,
                signal_montant_seul=amount_only,
                n_postes=int(len(group)),
            )
        )
    return views


def _atypical_postes(frame: pd.DataFrame) -> pd.DataFrame:
    work = frame.copy()
    supplier_freq = work.groupby("siret_fournisseur")["demande_paiement_id"].transform("nunique")
    pair_freq = work.groupby(["siret_fournisseur", "libelle_norm"])["demande_paiement_id"].transform("size")
    criteria = {
        "rarete_libelle": _rank_high(-work["freq_postes"].astype(float)),
        "distance_centre": _rank_high(work["distance"]),
        "rarete_fournisseur": _rank_high(-supplier_freq.astype(float)),
        "montant_inhabituel": _rank_high(_robust_abs_z(work["montant_ht_poste"])),
        "motif_rare": _rank_high(-pair_freq.astype(float)),
    }
    ranks = pd.DataFrame(criteria)
    available = ranks.notna().sum(axis=1)
    work["score"] = ranks.mean(axis=1, skipna=True).fillna(0.0)
    hot = ranks.ge(0.8)
    work["n_criteres"] = hot.sum(axis=1)
    names = list(ranks.columns)
    flags = hot.to_numpy()
    work["motif"] = [",".join(name for name, flag in zip(names, row, strict=True) if flag) for row in flags]
    amount = pd.to_numeric(work["montant_ht_poste"], errors="coerce")
    only_amount = hot["montant_inhabituel"] & (hot.sum(axis=1) == 1)
    work["signal_montant_seul"] = only_amount & amount.notna() & (amount <= 0)
    work["eligible"] = (work["n_criteres"] >= 2) & (available >= 2) & ~work["trop_court"] & ~work["vide"]
    return work.loc[work["eligible"], ["demande_paiement_id", "score", "motif", "cluster_id", "signal_montant_seul"]]


def _draw_ids(ids: list[str], n: int, seed: int) -> list[str]:
    if n <= 0 or not ids:
        return []
    take = min(n, len(ids))
    return random.Random(seed).sample(sorted(ids), take)


def _coverage_targets(frame: pd.DataFrame, n_couverture: int) -> tuple[dict[int, int], int]:
    labeled = frame.loc[frame["cluster_id"] >= 0]
    if labeled.empty or n_couverture <= 0:
        return {}, 0
    sizes = labeled.groupby("cluster_id").agg(
        n_libelles=("libelle_norm", "nunique"),
        n_postes=("demande_paiement_id", "size"),
        distance=("distance", "mean"),
    )
    main = sizes.loc[sizes["n_libelles"] >= QUEUE_MAX_LABELS]
    queue_exists = int((sizes["n_libelles"] < QUEUE_MAX_LABELS).sum()) > 0
    queue_target = min(n_couverture, int(math.floor(0.1 * n_couverture))) if queue_exists else 0
    if main.empty:
        return {}, queue_target
    q_min = 1 if len(main) <= n_couverture else 0
    remain = max(0, n_couverture - q_min * len(main))
    threshold = float(main["distance"].quantile(0.9)) if main["distance"].notna().any() else np.inf
    weights = {}
    for cluster_id, row in main.iterrows():
        weight = math.sqrt(float(row["n_postes"]))
        if pd.notna(row["distance"]) and row["distance"] >= threshold:
            weight *= 1.5
        weights[int(cluster_id)] = weight
    extra = _apportion(remain, weights)
    targets = {cluster_id: q_min + extra.get(cluster_id, 0) for cluster_id in weights}
    return targets, queue_target


def _select_coverage(
    views: dict[str, InvoiceView],
    pool: set[str],
    targets: dict[int, int],
    queue_target: int,
    n_couverture: int,
    covered_norms: set[str],
    norms_by_siret: dict[str, set[str]],
) -> list[tuple[str, str]]:
    remaining = dict(targets)
    queue_left = queue_target
    chosen: list[tuple[str, str]] = []
    exception_cap = int(math.floor(0.1 * n_couverture))
    exceptions = 0
    queue_ids = {
        invoice_id
        for invoice_id, view in views.items()
        if view.clusters and any(cluster_id not in targets for cluster_id in view.clusters)
    }
    while len(chosen) < n_couverture and pool:
        best_id = None
        best_key = None
        best_motif = CANAL_COUVERTURE
        for invoice_id in pool:
            view = views[invoice_id]
            new_norms = view.norms - covered_norms
            exception = False
            if view.norms and not new_norms:
                known = norms_by_siret.get(view.siret, set())
                if view.norms.isdisjoint(known) and exceptions < exception_cap:
                    exception = True
                else:
                    continue
            gain = sum(1 for cluster_id in view.clusters if remaining.get(cluster_id, 0) > 0)
            if queue_left > 0 and invoice_id in queue_ids:
                gain += 1
            brings_label = bool(new_norms)
            if gain <= 0 and not brings_label and not exception:
                continue
            if exception:
                motif = "diversite_fournisseur_meme_libelle"
            elif gain > 0:
                motif = "couverture_amas"
            else:
                motif = "couverture_libelle"
            key = (gain, int(brings_label), -view.gap, invoice_id)
            if best_key is None or key > best_key:
                best_key = key
                best_id = invoice_id
                best_motif = motif
        if best_id is None:
            break
        view = views[best_id]
        if best_motif == "diversite_fournisseur_meme_libelle":
            exceptions += 1
        for cluster_id in view.clusters:
            if remaining.get(cluster_id, 0) > 0:
                remaining[cluster_id] -= 1
        if queue_left > 0 and best_id in queue_ids:
            queue_left -= 1
        covered_norms.update(view.norms)
        norms_by_siret.setdefault(view.siret, set()).update(view.norms)
        pool.remove(best_id)
        chosen.append((best_id, best_motif))
    return chosen


def _extreme_clusters(frame: pd.DataFrame) -> set[int]:
    """Amas hétérogènes : distance moyenne au centre au moins au 90e percentile."""
    labeled = frame.loc[frame["cluster_id"] >= 0]
    if labeled.empty:
        return set()
    means = labeled.groupby("cluster_id")["distance"].mean()
    if not means.notna().any():
        return set()
    threshold = float(means.quantile(0.9))
    return {int(cluster_id) for cluster_id, value in means.items() if pd.notna(value) and value >= threshold}


def _select_atypical(
    views: dict[str, InvoiceView],
    pool: set[str],
    n_atypique: int,
    extreme: set[int],
) -> list[tuple[str, str]]:
    candidates = [views[invoice_id] for invoice_id in pool if views[invoice_id].score_atypique > 0]
    candidates.sort(key=lambda view: (-view.score_atypique, view.invoice_id))
    per_siret: dict[str, int] = {}
    per_cluster: dict[int, int] = {}
    amount_cap = int(math.floor(0.15 * n_atypique))
    amount_used = 0
    chosen: list[tuple[str, str]] = []
    for view in candidates:
        if len(chosen) >= n_atypique:
            break
        if per_siret.get(view.siret, 0) >= 3:
            continue
        if view.cluster_atypique in extreme and per_cluster.get(view.cluster_atypique, 0) >= 5:
            continue
        if view.signal_montant_seul:
            if amount_used >= amount_cap:
                continue
            amount_used += 1
        per_siret[view.siret] = per_siret.get(view.siret, 0) + 1
        if view.cluster_atypique >= 0:
            per_cluster[view.cluster_atypique] = per_cluster.get(view.cluster_atypique, 0) + 1
        chosen.append((view.invoice_id, view.motif_atypique or "atypique"))
    return chosen


def draw_invoices(frame: pd.DataFrame, config: SampleConfig) -> dict[str, list[tuple[str, str]]]:
    """Retourne les factures par canal, dans l'ordre de tirage. Le holdout est à part."""
    frame = frame.copy()
    frame["demande_paiement_id"] = frame["demande_paiement_id"].astype(str)
    all_ids = sorted(frame["demande_paiement_id"].unique())
    holdout = _draw_ids(all_ids, config.n_holdout, config.holdout_seed)
    holdout_set = set(holdout)
    eligible = [invoice_id for invoice_id in all_ids if invoice_id not in holdout_set]
    representatif = _draw_ids(eligible, config.n_representatif, config.seed)
    atypical = _atypical_postes(frame)
    views = {view.invoice_id: view for view in _invoice_views(frame, atypical)}
    pool = set(eligible) - set(representatif)
    covered = set()
    for invoice_id in representatif:
        covered.update(views[invoice_id].norms)
    norms_by_siret: dict[str, set[str]] = {}
    for invoice_id in representatif:
        view = views[invoice_id]
        norms_by_siret.setdefault(view.siret, set()).update(view.norms)
    targets, queue_target = _coverage_targets(frame, config.n_couverture)
    couverture = _select_coverage(views, pool, targets, queue_target, config.n_couverture, covered, norms_by_siret)
    for invoice_id, _motif in couverture:
        pool.discard(invoice_id)
    atypique = _select_atypical(views, pool, config.n_atypique, _extreme_clusters(frame))
    for invoice_id, _motif in atypique:
        pool.discard(invoice_id)
        covered.update(views[invoice_id].norms)
        norms_by_siret.setdefault(views[invoice_id].siret, set()).update(views[invoice_id].norms)
    shortfall = config.n_total - (len(representatif) + len(couverture) + len(atypique))
    if shortfall > 0:
        couverture.extend(_select_coverage(views, pool, {}, 0, shortfall, covered, norms_by_siret))
    return {
        "holdout": [(invoice_id, "holdout") for invoice_id in holdout],
        CANAL_REPRESENTATIF: [(invoice_id, "tirage_aleatoire_factures") for invoice_id in representatif],
        CANAL_COUVERTURE: couverture,
        CANAL_ATYPIQUE: atypique,
    }


def _attach_selection(
    frame: pd.DataFrame,
    chosen: dict[str, list[tuple[str, str]]],
    config: SampleConfig,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    n_eligible = frame["demande_paiement_id"].nunique() - len(chosen["holdout"])
    probability = (len(chosen[CANAL_REPRESENTATIF]) / n_eligible) if n_eligible else 0.0
    rows = []
    for canal, pairs in chosen.items():
        if canal == "holdout":
            continue
        for rank, (invoice_id, motif) in enumerate(pairs, start=1):
            proba = probability if canal == CANAL_REPRESENTATIF else None
            rows.append((invoice_id, canal, motif, rank, proba))
    selection = pd.DataFrame(rows, columns=["demande_paiement_id", "canal", "motif", "rang", "probabilite_selection"])
    if selection.empty:
        export = frame.iloc[0:0].copy()
        export["score"] = pd.Series(dtype=float)
        holdout_ids = [invoice_id for invoice_id, _motif in chosen["holdout"]]
        holdout = frame.loc[frame["demande_paiement_id"].astype(str).isin(holdout_ids)].copy()
        return export, holdout
    export = frame.merge(selection, on="demande_paiement_id", how="inner")
    scores = _atypical_scores(frame)
    if not scores.empty:
        export = export.merge(scores, on="demande_paiement_id", how="left")
        export["score"] = np.where(export["canal"] == CANAL_REPRESENTATIF, 0.0, export["score_facture"])
        export = export.drop(columns=["score_facture"])
    else:
        export["score"] = np.where(export["canal"] == CANAL_REPRESENTATIF, 0.0, np.nan)
    holdout_ids = [invoice_id for invoice_id, _motif in chosen["holdout"]]
    holdout = frame.loc[frame["demande_paiement_id"].astype(str).isin(holdout_ids)].copy()
    export["score"] = export["score"].astype(float)
    return export, holdout


def _atypical_scores(frame: pd.DataFrame) -> pd.DataFrame:
    postes = _atypical_postes(frame)
    if postes.empty:
        return pd.DataFrame(columns=["demande_paiement_id", "score_facture"])
    best = postes.groupby("demande_paiement_id", as_index=False)["score"].max()
    return best.rename(columns={"score": "score_facture"})


def select_wave(export: pd.DataFrame, n_vague: int, seed: int) -> pd.DataFrame:
    """Première vague : factures entières, mélange 40/40/20, au plus 3 par amas."""
    if export.empty or n_vague <= 0:
        return export.iloc[0:0].copy()
    quotas = {
        CANAL_REPRESENTATIF: int(round(n_vague * 0.40)),
        CANAL_COUVERTURE: int(round(n_vague * 0.40)),
        CANAL_ATYPIQUE: n_vague - int(round(n_vague * 0.40)) - int(round(n_vague * 0.40)),
    }
    taken: list[str] = []
    cluster_counts: dict[int, int] = {}
    rng = random.Random(seed)
    for canal, quota in quotas.items():
        invoices = (
            export.loc[export["canal"] == canal, ["demande_paiement_id", "rang"]]
            .drop_duplicates()
            .sort_values(["rang", "demande_paiement_id"])
        )
        ids = invoices["demande_paiement_id"].astype(str).tolist()
        rng.shuffle(ids)
        added = 0
        for invoice_id in ids:
            if added >= quota:
                break
            clusters = [
                int(value)
                for value in export.loc[export["demande_paiement_id"] == invoice_id, "cluster_id"]
                if int(value) >= 0
            ]
            if any(cluster_counts.get(cluster_id, 0) >= 3 for cluster_id in clusters):
                continue
            taken.append(invoice_id)
            added += 1
            for cluster_id in clusters:
                cluster_counts[cluster_id] = cluster_counts.get(cluster_id, 0) + 1
    wave = export.loc[export["demande_paiement_id"].astype(str).isin(taken)].copy()
    wave["vague"] = 1
    return wave


def coverage_curve(frame: pd.DataFrame, export: pd.DataFrame) -> pd.DataFrame:
    if export.empty:
        return pd.DataFrame(columns=["n_factures", "amas", "libelles"])
    order = (
        export[["demande_paiement_id", "canal", "rang"]]
        .drop_duplicates()
        .sort_values(["canal", "rang", "demande_paiement_id"])
    )
    grouped = {
        str(invoice_id): group
        for invoice_id, group in frame.groupby(frame["demande_paiement_id"].astype(str), sort=False)
    }
    seen_labels: set[str] = set()
    seen_clusters: set[int] = set()
    rows = []
    for count, invoice_id in enumerate(order["demande_paiement_id"].astype(str), start=1):
        group = grouped[invoice_id]
        seen_labels.update(group["libelle_norm"].astype(str))
        seen_clusters.update(int(value) for value in group["cluster_id"] if int(value) >= 0)
        rows.append({"n_factures": count, "amas": len(seen_clusters), "libelles": len(seen_labels)})
    return pd.DataFrame(rows)


def build_sample(frame: pd.DataFrame, config: SampleConfig) -> tuple[pd.DataFrame, pd.DataFrame, dict]:
    work = frame.copy()
    work["demande_paiement_id"] = work["demande_paiement_id"].astype(str)
    work["cluster_id"] = pd.to_numeric(work["cluster_id"], errors="coerce").fillna(-1).astype(int)
    chosen = draw_invoices(work, config)
    export, holdout = _attach_selection(work, chosen, config)
    return export, holdout, chosen


def channel_counts(export: pd.DataFrame) -> dict[str, int]:
    if export.empty:
        return {}
    return {str(canal): int(ids.nunique()) for canal, ids in export.groupby("canal")["demande_paiement_id"]}


def export_columns(frame: pd.DataFrame) -> pd.DataFrame:
    columns = [
        "demande_paiement_id",
        "id_poste",
        "libelle_poste",
        "libelle_norm",
        "libelle_tfidf",
        "freq_postes",
        "freq_factures",
        "cluster_id",
        "canal",
        "motif",
        "rang",
        "score",
        "probabilite_selection",
        "montant_ht_poste",
        "montant_ttc_facture",
        "siret_fournisseur",
        "raison_sociale_fournisseur",
        "siret_destinataire",
        "raison_sociale_destinataire",
        "date_depot",
        "site_livraison_nom_facture",
        "entite_publique_type",
        "entite_publique_code_postal",
        "entite_publique_commune",
        "entite_publique_pays",
        "entite_publique_site",
        "mode_depot",
        "code_mode",
        "cyber_brut",
        "hebergement_brut",
    ]
    present = [column for column in columns if column in frame.columns]
    return frame[present].sort_values(["canal", "rang", "demande_paiement_id", "id_poste"])
