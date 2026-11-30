#!/usr/bin/env python3
"""Lance la campagne d'exploration. Ne choisit pas K."""

from __future__ import annotations

import argparse
import logging
import platform
from pathlib import Path

import sklearn
from scipy import __version__ as scipy_version

import numpy
import pandas as pd

from invoice_sampling.config import DEFAULT_CSV, SampleConfig, config_hash, reduced_config, write_json
from invoice_sampling.explore import run_exploration
from invoice_sampling.load import load_csv, load_parquet


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Exploration TF-IDF des postes de facture")
    parser.add_argument("--input", type=Path, default=DEFAULT_CSV)
    parser.add_argument("--out", type=Path, default=Path("runs/explore"))
    parser.add_argument("--grid", choices=("full", "reduced"), default="full")
    parser.add_argument("-v", "--verbose", action="store_true")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    logging.basicConfig(level=logging.DEBUG if args.verbose else logging.INFO, format="%(levelname)s %(message)s")
    config = reduced_config() if args.grid == "reduced" else SampleConfig()
    loaded = load_parquet(args.input) if args.input.suffix == ".parquet" else load_csv(args.input)
    logging.info(
        "Parse : %s physiques, %s acceptés, %s rejetés",
        loaded.n_physical,
        loaded.n_accepted,
        loaded.n_rejected,
    )
    if loaded.frame.empty:
        logging.error("Aucune ligne acceptée")
        return 1
    result = run_exploration(loaded.frame, args.out, config, load_metrics=loaded.metrics())
    write_json(
        args.out / "manifest.json",
        {
            "config_hash": config_hash(config),
            "source": str(args.input),
            "source_sha256": loaded.source_sha256,
            "python": platform.python_version(),
            "numpy": numpy.__version__,
            "pandas": pd.__version__,
            "sklearn": sklearn.__version__,
            "scipy": scipy_version,
            "n_postes_acceptes": result["summary"]["n_postes"],
            "n_factures": result["summary"]["n_factures"],
        },
    )
    logging.info("Sommaire : %s", args.out / "explore.md")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
