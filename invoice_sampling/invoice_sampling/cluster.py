"""MiniBatchKMeans sur TF-IDF sparse. Les amas ne sont pas des catégories."""

from __future__ import annotations

import time
from dataclasses import dataclass

from scipy import sparse
from sklearn.cluster import MiniBatchKMeans
from sklearn.metrics import adjusted_rand_score

import numpy as np


@dataclass
class ClusterFit:
    k: int
    seed: int
    batch_size: int
    n_iter: int | None = None
    inertia: float | None = None
    seconds: float | None = None
    error: str | None = None
    labels: np.ndarray | None = None
    distances: np.ndarray | None = None
    model: MiniBatchKMeans | None = None


def init_size_for(batch_size: int, k: int, n_samples: int) -> int:
    """init_size doit dépasser n_clusters, sans dépasser le nombre de libellés."""
    size = max(3 * batch_size, 3 * k, k + 1)
    return min(size, n_samples)


def fit_kmeans(
    matrix: sparse.csr_matrix,
    *,
    k: int,
    seed: int,
    batch_size: int,
    n_init: int = 3,
) -> ClusterFit:
    fit = ClusterFit(k=k, seed=seed, batch_size=batch_size)
    n_samples = matrix.shape[0]
    if n_samples <= k:
        fit.error = f"n_samples={n_samples} < k={k}"
        return fit
    batch = max(k, min(batch_size, n_samples))
    started = time.perf_counter()
    model = MiniBatchKMeans(
        n_clusters=k,
        init="k-means++",
        n_init=n_init,
        random_state=seed,
        batch_size=batch,
        init_size=init_size_for(batch, k, n_samples),
        max_iter=100,
        tol=0.0,
        max_no_improvement=10,
        reassignment_ratio=0.01,
        compute_labels=True,
    )
    model.fit(matrix)
    labels = model.labels_.astype(np.int32)
    distances = distances_to_assigned_center(matrix, model.cluster_centers_, labels)
    fit.model = model
    fit.labels = labels
    fit.distances = distances
    fit.n_iter = int(model.n_iter_)
    fit.inertia = float(model.inertia_)
    fit.seconds = time.perf_counter() - started
    return fit


def distances_to_assigned_center(
    matrix: sparse.csr_matrix,
    centers: np.ndarray,
    labels: np.ndarray,
) -> np.ndarray:
    """Distance euclidienne au centre assigné, sans densifier la matrice."""
    x_norm = np.asarray(matrix.multiply(matrix).sum(axis=1)).ravel()
    center_norm = np.einsum("ij,ij->i", centers, centers)
    dots = np.zeros(matrix.shape[0], dtype=np.float64)
    for cluster_id in range(centers.shape[0]):
        index = np.flatnonzero(labels == cluster_id)
        if index.size == 0:
            continue
        dots[index] = np.asarray(matrix[index].dot(centers[cluster_id])).ravel()
    sq = np.maximum(x_norm + center_norm[labels] - 2.0 * dots, 0.0)
    return np.sqrt(sq)


def cluster_size_table(labels: np.ndarray, poste_weights: np.ndarray) -> list[dict]:
    rows = []
    for cluster_id in sorted(set(int(value) for value in labels)):
        mask = labels == cluster_id
        rows.append(
            {
                "cluster_id": cluster_id,
                "n_libelles": int(mask.sum()),
                "n_postes": int(poste_weights[mask].sum()),
            }
        )
    return rows


def ari_on_subsample(
    labels_a: np.ndarray,
    labels_b: np.ndarray,
    *,
    sample_size: int = 10_000,
    sample_seed: int = 42,
) -> float:
    n_samples = int(labels_a.shape[0])
    take = min(sample_size, n_samples)
    rng = np.random.default_rng(sample_seed)
    chosen = np.sort(rng.choice(n_samples, size=take, replace=False))
    return float(adjusted_rand_score(labels_a[chosen], labels_b[chosen]))


def top_terms(model: MiniBatchKMeans, names: np.ndarray, cluster_id: int, limit: int = 8) -> list[str]:
    center = model.cluster_centers_[cluster_id]
    order = np.argsort(center)[::-1][:limit]
    return [str(names[index]) for index in order if center[index] > 0]


def example_labels(
    texts: list[str],
    labels: np.ndarray,
    distances: np.ndarray,
    cluster_id: int,
    near: int = 8,
    far: int = 5,
) -> dict:
    index = np.flatnonzero(labels == cluster_id)
    if index.size == 0:
        return {"proches": [], "lointains": []}
    order = index[np.argsort(distances[index])]
    return {
        "proches": [texts[int(i)] for i in order[:near]],
        "lointains": [texts[int(i)] for i in order[::-1][:far]],
    }
