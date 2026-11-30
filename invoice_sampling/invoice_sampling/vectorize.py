"""TF-IDF sparse sur les libellés distincts. Jamais de matrice dense."""

from __future__ import annotations

import time
from dataclasses import dataclass

from scipy import sparse
from sklearn.feature_extraction.text import CountVectorizer, TfidfVectorizer

import numpy as np


@dataclass
class TfidfCell:
    max_features: int
    min_df: int
    n_labels: int
    vocabulary_size: int | None = None
    median_nnz: float | None = None
    p90_nnz: float | None = None
    memory_bytes: int | None = None
    seconds: float | None = None
    error: str | None = None
    matrix: sparse.csr_matrix | None = None
    vectorizer: TfidfVectorizer | None = None

    def metrics(self) -> dict:
        return {
            "max_features": self.max_features,
            "min_df": self.min_df,
            "n_labels": self.n_labels,
            "vocabulary_size": self.vocabulary_size,
            "median_nnz": self.median_nnz,
            "p90_nnz": self.p90_nnz,
            "memory_bytes": self.memory_bytes,
            "seconds": self.seconds,
            "error": self.error,
        }


def _as_csr_float32(matrix) -> sparse.csr_matrix:
    csr = matrix.tocsr()
    if csr.dtype != np.float32:
        csr = csr.astype(np.float32)
    return csr


def fit_tfidf(
    texts: list[str],
    *,
    max_features: int,
    min_df: int,
    max_df: float = 0.90,
) -> TfidfCell:
    cell = TfidfCell(max_features=max_features, min_df=min_df, n_labels=len(texts))
    if len(texts) == 0:
        cell.error = "aucun_libelle"
        return cell
    if min_df > len(texts):
        cell.error = "min_df_superieur_au_nombre_de_libelles"
        return cell
    started = time.perf_counter()
    try:
        vectorizer = TfidfVectorizer(
            ngram_range=(1, 2),
            min_df=min_df,
            max_df=max_df if len(texts) > 1 else 1.0,
            max_features=max_features,
            sublinear_tf=True,
            dtype=np.float32,
            norm="l2",
        )
        matrix = _as_csr_float32(vectorizer.fit_transform(texts))
    except ValueError as exc:
        cell.error = str(exc)
        cell.seconds = time.perf_counter() - started
        return cell
    nnz = np.diff(matrix.indptr)
    cell.vectorizer = vectorizer
    cell.matrix = matrix
    cell.vocabulary_size = int(len(vectorizer.vocabulary_))
    cell.median_nnz = float(np.median(nnz)) if len(nnz) else 0.0
    cell.p90_nnz = float(np.quantile(nnz, 0.9)) if len(nnz) else 0.0
    cell.memory_bytes = int(matrix.data.nbytes + matrix.indices.nbytes + matrix.indptr.nbytes)
    cell.seconds = time.perf_counter() - started
    return cell


def tokens_covering_postes(texts: list[str], poste_weights: np.ndarray, minimum: int = 10) -> int:
    """Nombre de tokens dont les libellés couvrent au moins `minimum` postes."""
    if len(texts) == 0:
        return 0
    counter = CountVectorizer(
        ngram_range=(1, 2),
        min_df=1,
        max_features=100_000,
        dtype=np.float32,
    )
    try:
        counts = counter.fit_transform(texts)
    except ValueError:
        return 0
    covered = np.asarray(counts.T @ poste_weights).ravel()
    return int((covered >= minimum).sum())


def neighbor_sets(matrix: sparse.csr_matrix, indices: np.ndarray, k: int = 10) -> list[set[int]]:
    """k plus proches voisins cosinus. La norme L2 rend le produit scalaire suffisant."""
    sets: list[set[int]] = []
    n = matrix.shape[0]
    k = min(k, max(0, n - 1))
    for index in indices:
        scores = np.asarray(matrix[int(index)].dot(matrix.T).todense()).ravel()
        scores[int(index)] = -np.inf
        if k == 0:
            sets.append(set())
            continue
        chosen = np.argpartition(scores, -k)[-k:]
        sets.append(set(int(item) for item in chosen))
    return sets


def mean_jaccard(left: list[set[int]], right: list[set[int]]) -> float:
    if not left:
        return 0.0
    scores = []
    for a_set, b_set in zip(left, right, strict=True):
        union = a_set | b_set
        scores.append((len(a_set & b_set) / len(union)) if union else 1.0)
    return float(np.mean(scores))
