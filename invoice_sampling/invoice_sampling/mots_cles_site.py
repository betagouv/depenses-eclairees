"""Fréquence des mots-clés sur libellés site (normalisation UGAP + tirets)."""

from __future__ import annotations

import re
from collections import Counter
from pathlib import Path

import pandas as pd

from invoice_sampling.entite_publique_types import _normalize_for_type, classify_entite_publique_type
from invoice_sampling.site_org import extract_site_organisme

_STOP = frozenset(
    {
        "a",
        "au",
        "aux",
        "d",
        "de",
        "des",
        "du",
        "en",
        "et",
        "l",
        "la",
        "le",
        "les",
        "un",
        "une",
    }
)
_TOKEN = re.compile(r"[a-z0-9]+")


def normalize_site_keywords(raw: str) -> str:
    """Libellé site pour tokenisation : retrait UGAP (via extract), tirets, accents."""
    extracted = extract_site_organisme(raw)
    if extracted.kind != "organisme":
        return ""
    return _normalize_for_type(extracted.nom)


def tokenize_site_label(label: str) -> list[str]:
    if not label:
        return []
    return [token for token in _TOKEN.findall(label) if len(token) >= 2 and token not in _STOP and not token.isdigit()]


def _dataset_paths(root: Path, *, include_datasets: frozenset[str] | None = None) -> list[Path]:
    paths = sorted(root.glob("*/postes.parquet"))
    if include_datasets is not None:
        paths = [p for p in paths if p.parent.name in include_datasets]
    return paths


def count_mots_cles(
    root: Path,
    *,
    sans_type_only: bool = False,
    include_datasets: frozenset[str] | None = None,
) -> Counter[str]:
    counts: Counter[str] = Counter()
    for path in _dataset_paths(root, include_datasets=include_datasets):
        series = pd.read_parquet(path, columns=["site_livraison_nom_facture"])["site_livraison_nom_facture"]
        for raw in series.dropna().astype(str):
            if sans_type_only and classify_entite_publique_type(raw):
                continue
            label = normalize_site_keywords(raw)
            for token in tokenize_site_label(label):
                counts[token] += 1
    return counts


def mots_cles_dataframe(counts: Counter[str], limit: int | None = None) -> pd.DataFrame:
    items = counts.most_common(limit)
    frame = pd.DataFrame(items, columns=["mot_cle", "n_occurrences"])
    frame.insert(0, "rang", range(1, len(frame) + 1))
    return frame


def write_mots_cles_csv(
    root: Path,
    out: Path,
    *,
    sans_type_only: bool = False,
    limit: int | None = None,
    include_datasets: frozenset[str] | None = None,
) -> pd.DataFrame:
    counts = count_mots_cles(root, sans_type_only=sans_type_only, include_datasets=include_datasets)
    frame = mots_cles_dataframe(counts, limit=limit)
    out.parent.mkdir(parents=True, exist_ok=True)
    frame.to_csv(out, index=False)
    return frame
