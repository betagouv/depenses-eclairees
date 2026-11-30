#!/usr/bin/env python3
"""Libellés site organisme sans type : fréquence postes pour enrichir les synonymes."""

from __future__ import annotations

import argparse
from collections import Counter
from pathlib import Path

import pandas as pd

from invoice_sampling.analyze_entite_publique import ANALYZE_EXCLUDED_DATASETS, load_dataset_invoices
from invoice_sampling.entite_publique import entite_est_exploitable_series
from invoice_sampling.entite_publique_types import classify_entite_publique_type
from invoice_sampling.site_org import extract_site_organisme

DEFAULT_ROOT = Path("runs/datasets")
DEFAULT_OUT = Path("report/analyze_entite_publique/libelles_sans_type.csv")
DEFAULT_PROPOSITIONS = Path("report/analyze_entite_publique/propositions_sans_type.csv")


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Exporte les libellés site sans entite_publique_type")
    parser.add_argument("--root", type=Path, default=DEFAULT_ROOT)
    parser.add_argument("--datasets", action="append", metavar="SLUG")
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument(
        "--propositions",
        type=Path,
        default=None,
        help=f"Export CSV restant sans type (maille facture, défaut: {DEFAULT_PROPOSITIONS})",
    )
    parser.add_argument("--limit", type=int, default=500)
    return parser.parse_args(argv)


def _load_factures_sans_type(
    root: Path,
    *,
    include_datasets: frozenset[str] | None = None,
) -> pd.DataFrame:
    dirs = sorted(root.iterdir())
    if include_datasets is not None:
        dirs = [d for d in dirs if d.name in include_datasets]
    parts = [
        load_dataset_invoices(d)
        for d in dirs
        if (d / "postes.parquet").is_file() and d.name not in ANALYZE_EXCLUDED_DATASETS
    ]
    if not parts:
        raise FileNotFoundError(f"Aucun postes.parquet sous {root}")
    factures = pd.concat(parts, ignore_index=True)
    exploit = entite_est_exploitable_series(factures)
    return factures[exploit & factures["entite_publique_type"].astype(str).str.strip().eq("")]


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    include = frozenset(args.datasets) if args.datasets else None
    counts: dict[str, int] = {}
    for path in args.root.glob("*/postes.parquet"):
        if path.parent.name in ANALYZE_EXCLUDED_DATASETS:
            continue
        if include is not None and path.parent.name not in include:
            continue
        series = pd.read_parquet(path, columns=["site_livraison_nom_facture"])["site_livraison_nom_facture"]
        for raw in series.dropna().astype(str):
            extracted = extract_site_organisme(raw)
            if extracted.kind != "organisme":
                continue
            if classify_entite_publique_type(raw):
                continue
            label = extracted.nom
            counts[label] = counts.get(label, 0) + 1

    rows = sorted(counts.items(), key=lambda item: (-item[1], item[0]))[: args.limit]
    frame = pd.DataFrame(rows, columns=["libelle_site", "n_postes"])
    frame.insert(0, "rang", range(1, len(frame) + 1))
    args.out.parent.mkdir(parents=True, exist_ok=True)
    frame.to_csv(args.out, index=False)
    print(f"{len(counts)} libellés distincts sans type → top {len(frame)} dans {args.out}")

    propositions_path = args.propositions if args.propositions is not None else DEFAULT_PROPOSITIONS
    try:
        sans = _load_factures_sans_type(args.root, include_datasets=include)
        site_counts: Counter[str] = Counter()
        for raw in sans["site_livraison_nom_facture"].astype(str):
            if classify_entite_publique_type(raw):
                continue
            ext = extract_site_organisme(raw)
            if ext.kind == "organisme" and ext.nom:
                site_counts[ext.nom] += 1
        prop_rows = [
            {"libelle_site": lab, "n_factures": n, "entite_publique_type": ""}
            for lab, n in site_counts.most_common(args.limit)
        ]
        prop = pd.DataFrame(prop_rows)
        prop.insert(0, "rang", range(1, len(prop) + 1))
        propositions_path.parent.mkdir(parents=True, exist_ok=True)
        prop.to_csv(propositions_path, index=False)
        print(
            f"{len(site_counts)} libellés facture encore sans type → top {len(prop)} dans {propositions_path}"
        )
    except FileNotFoundError as exc:
        print(f"propositions ignorées: {exc}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())