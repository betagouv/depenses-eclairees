#!/usr/bin/env python3
"""Analyse cybersécurité par dataset (nom_poste + complement_poste)."""

from __future__ import annotations

import argparse
import logging
from pathlib import Path

import pandas as pd

from invoice_sampling.cyber import run_cyber_analysis


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Pistes cybersécurité sur un jeu filtré")
    parser.add_argument(
        "--input",
        type=Path,
        help="postes.parquet ou filtre.parquet (dossier de sortie = parent sauf --out)",
    )
    parser.add_argument("--out", type=Path, help="Dossier dataset (ex. runs/datasets/slug)")
    parser.add_argument(
        "--root",
        type=Path,
        default=Path("runs/datasets"),
        help="Avec --all : parcourir */postes.parquet sous ce dossier",
    )
    parser.add_argument("--all", action="store_true", help="Tous les datasets sous --root")
    parser.add_argument("--min-token-postes", type=int, default=20)
    parser.add_argument("-v", "--verbose", action="store_true")
    return parser.parse_args(argv)


def _run_one(path: Path, out_dir: Path, min_token_postes: int) -> dict:
    frame = pd.read_parquet(path)
    metrics = run_cyber_analysis(frame, out_dir, min_token_postes=min_token_postes)
    logging.info(
        "%s : %s postes cyber / %s factures (%s)",
        out_dir.name,
        metrics["n_postes_match"],
        metrics["n_factures_match"],
        out_dir / "05_cyber/cyber_pistes.md",
    )
    return metrics


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    logging.basicConfig(level=logging.DEBUG if args.verbose else logging.INFO, format="%(levelname)s %(message)s")

    if args.all:
        paths = sorted(args.root.glob("*/postes.parquet"))
        if not paths:
            logging.error("Aucun postes.parquet sous %s", args.root)
            return 1
        for path in paths:
            _run_one(path, path.parent, args.min_token_postes)
        return 0

    if not args.input:
        logging.error("Indiquer --input ou --all")
        return 1
    input_path = args.input
    out_dir = args.out or input_path.parent
    if input_path.name == "filtre.parquet":
        frame = pd.read_parquet(input_path)
        run_cyber_analysis(frame, out_dir, min_token_postes=args.min_token_postes)
    else:
        _run_one(input_path, out_dir, args.min_token_postes)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
