#!/usr/bin/env python3
"""CSV des mots-clés les plus fréquents sur les sites de livraison normalisés."""

from __future__ import annotations

import argparse
from pathlib import Path

from invoice_sampling.mots_cles_site import write_mots_cles_csv

DEFAULT_ROOT = Path("runs/datasets")
DEFAULT_OUT = Path("report/analyze_entite_publique/mots_cles_site.csv")
DEFAULT_OUT_SANS_TYPE = Path("report/analyze_entite_publique/mots_cles_site_sans_type.csv")


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Mots-clés site (UGAP et tirets retirés)")
    parser.add_argument("--root", type=Path, default=DEFAULT_ROOT)
    parser.add_argument("--datasets", action="append", metavar="SLUG")
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--limit", type=int, default=0, help="0 = tous les mots")
    parser.add_argument(
        "--sans-type",
        action="store_true",
        help="Uniquement les postes dont entite_publique_type serait vide",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    limit = None if args.limit <= 0 else args.limit
    out = (
        DEFAULT_OUT_SANS_TYPE
        if args.sans_type and args.out == DEFAULT_OUT
        else args.out
    )
    include = frozenset(args.datasets) if args.datasets else None
    frame = write_mots_cles_csv(
        args.root,
        out,
        sans_type_only=args.sans_type,
        limit=limit,
        include_datasets=include,
    )
    print(f"{len(frame)} mots-clés → {out}")
    if len(frame):
        print(frame.head(15).to_string(index=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
