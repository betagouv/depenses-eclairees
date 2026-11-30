#!/usr/bin/env python3
"""Écrit le fichier filtré. Une seule lecture du CSV complet."""

from __future__ import annotations

import argparse
import logging
from pathlib import Path

from invoice_sampling.filter_source import filter_dataset

DEFAULT_SOURCE = Path("/Users/dinum-304747/Documents/data/data360/20261008Resultat_dataset2.csv")
DEFAULT_OUT = Path("/Users/dinum-304747/Documents/data/data360/20261008Resultat_dataset2_filtre.parquet")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Retire les colonnes de classement et réécrit le corpus")
    parser.add_argument("--input", type=Path, default=DEFAULT_SOURCE)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    filter_dataset(args.input, args.out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
