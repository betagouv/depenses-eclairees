#!/usr/bin/env python3
"""Point d'entrée setuptools pour le rapport entité publique."""

from __future__ import annotations

import argparse
import json
import logging
from pathlib import Path

from invoice_sampling.analyze_entite_publique import run_report

DEFAULT_ROOT = Path("runs/datasets")
DEFAULT_OUT = Path("report/analyze_entite_publique")


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Analyse entite_publique à la maille facture")
    parser.add_argument("--root", type=Path, default=DEFAULT_ROOT)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument(
        "--datasets",
        action="append",
        metavar="SLUG",
        help="Limiter le rapport à un ou plusieurs dossiers sous --root (répétable)",
    )
    parser.add_argument("-v", "--verbose", action="store_true")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    logging.basicConfig(level=logging.DEBUG if args.verbose else logging.INFO, format="%(levelname)s %(message)s")
    include = frozenset(args.datasets) if args.datasets else None
    summary = run_report(args.root, args.out, include_datasets=include)
    (args.out / "metrics.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    logging.info(
        "Factures : %s | avec type (hors UGAP) : %s | sans type (site renseigné) : %s"
        " | exclu site vide / UGAP : %s | montant HT avec type %.1f%%",
        summary["n_factures"],
        summary["n_factures_avec_type"],
        summary["n_factures_sans_type"],
        summary["n_factures_exclu_site_vide_ou_ugap"],
        100.0 * summary["part_montant_avec_type"],
    )
    for name, path in summary["paths"].items():
        logging.info("%s → %s", name, path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
