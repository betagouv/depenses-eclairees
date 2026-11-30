#!/usr/bin/env python3
"""Recopie les colonnes libellé de filtre.parquet vers postes.parquet."""

from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd

_LABEL_COLUMNS = (
    "nom_poste",
    "information_additionnelle_poste",
    "complement_poste",
    "note_poste",
    "note_facture",
)


def sync(filtre: Path, postes: Path) -> int:
    keys = ["demande_paiement_id", "id_poste"]
    labels = pd.read_parquet(filtre, columns=[*keys, *_LABEL_COLUMNS])
    frame = pd.read_parquet(postes)
    frame = frame.drop(columns=[c for c in _LABEL_COLUMNS if c in frame.columns])
    merged = frame.merge(labels, on=keys, how="left")
    merged.to_parquet(postes, index=False)
    return len(labels)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--filtre", type=Path, required=True)
    parser.add_argument("--postes", type=Path, required=True)
    args = parser.parse_args(argv)
    n = sync(args.filtre, args.postes)
    print(f"{args.postes}: {n} libellés synchronisés depuis {args.filtre}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
