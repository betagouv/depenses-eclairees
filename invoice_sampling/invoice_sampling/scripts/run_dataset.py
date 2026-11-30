#!/usr/bin/env python3
"""Filtre un CSV puis lance son exploration dans un dossier dédié."""

from __future__ import annotations

import argparse
import logging
from pathlib import Path

from invoice_sampling.filter_source import filter_dataset
from invoice_sampling.scripts.run_explore import main as explore_main

DEFAULT_ROOT = Path("runs/datasets")


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Analyse isolée d'un dataset de factures")
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--name", required=True, help="Nom du dossier d'analyse, sans fusion avec les autres")
    parser.add_argument("--root", type=Path, default=DEFAULT_ROOT)
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    out = args.root / args.name
    parquet = out / "filtre.parquet"
    filter_dataset(args.input, parquet)
    return explore_main(["--input", str(parquet), "--out", str(out)])


if __name__ == "__main__":
    raise SystemExit(main())
