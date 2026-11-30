#!/usr/bin/env python3
"""Construit organisme_display_by_key.json (libellé préféré par clé organisme)."""

from __future__ import annotations

import argparse
import json
from collections import defaultdict
from pathlib import Path

import pandas as pd

from invoice_sampling.site_display_harmonize import _REF_FILENAME
from invoice_sampling.site_org import cleaned_site_body, organisme_key, organisme_nom_from_body


def build_ref(parquet: Path, min_variants: int = 2) -> dict[str, str]:
    df = pd.read_parquet(parquet, columns=["entite_publique_site"])
    sites = df["entite_publique_site"].astype(str).str.strip()
    sites = sites[sites.ne("") & sites.ne("nan")]
    by_key: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))
    for raw in sites.unique():
        cleaned = cleaned_site_body(raw)
        if cleaned is None:
            continue
        _, body, _, _ = cleaned
        nom = organisme_nom_from_body(body, use_display_ref=False)
        if not nom:
            continue
        key = organisme_key(nom)
        if not key:
            continue
        by_key[key][nom] += 1
    ref: dict[str, str] = {}
    for key, counts in by_key.items():
        if len(counts) < min_variants:
            continue
        best = max(counts.items(), key=lambda x: x[1])[0]
        ref[key] = best
    return ref


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Génère le référentiel d'affichage par clé organisme")
    parser.add_argument(
        "--parquet",
        type=Path,
        default=Path("report/analyze_entite_publique/factures_entite_publique.parquet"),
    )
    parser.add_argument(
        "--out",
        type=Path,
        default=Path(__file__).resolve().parents[1] / "data" / _REF_FILENAME,
    )
    args = parser.parse_args(argv)
    ref = build_ref(args.parquet)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(ref, ensure_ascii=False, indent=0, sort_keys=True), encoding="utf-8")
    print(f"Clés avec variantes harmonisées : {len(ref)}")
    print(f"Écrit : {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
