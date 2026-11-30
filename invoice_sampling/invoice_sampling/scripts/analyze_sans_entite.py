#!/usr/bin/env python3
"""Analyse des factures sans entité exploitable + libellés site sans type."""

from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path

import pandas as pd

from invoice_sampling.entite_publique_types import classify_entite_publique_type
from invoice_sampling.site_org import extract_site_organisme, site_text

DEFAULT_ROOT = Path("runs/datasets")
DEFAULT_REPORT = Path("report/analyze_entite_publique")


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Analyse factures sans entité publique")
    parser.add_argument("--root", type=Path, default=DEFAULT_ROOT)
    parser.add_argument("--report", type=Path, default=DEFAULT_REPORT)
    parser.add_argument("--out", type=Path, default=None, help="JSON de synthèse (défaut: report/analyse_sans_entite.json)")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    out_path = args.out or (args.report / "analyse_sans_entite.json")

    sans_path = args.report / "factures_sans_entite_publique.csv"
    keys: set[tuple[str, str]] = set()
    if sans_path.is_file():
        sans = pd.read_csv(sans_path)
        keys = set(zip(sans["dataset"].astype(str), sans["demande_paiement_id"].astype(str)))

    empty_site = 0
    invalid_site = 0
    for p in args.root.glob("*/postes.parquet"):
        ds = p.parent.name
        inv = (
            pd.read_parquet(p, columns=["demande_paiement_id", "site_livraison_nom_facture"])
            .groupby("demande_paiement_id", as_index=False)["site_livraison_nom_facture"]
            .first()
        )
        for row in inv.itertuples(index=False):
            if (ds, str(row.demande_paiement_id)) not in keys:
                continue
            ex = extract_site_organisme(row.site_livraison_nom_facture)
            if ex.kind == "invalid":
                invalid_site += 1
            else:
                empty_site += 1

    unmatched = Counter()
    matched = 0
    organisme = 0
    for p in args.root.glob("*/postes.parquet"):
        series = pd.read_parquet(p, columns=["site_livraison_nom_facture"])["site_livraison_nom_facture"]
        for value in series.dropna().astype(str).unique():
            if extract_site_organisme(value).kind != "organisme":
                continue
            organisme += 1
            if classify_entite_publique_type(value):
                matched += 1
            else:
                unmatched[extract_site_organisme(value).nom[:100]] += 1

    summary = {
        "n_factures_sans_entite": len(keys),
        "sans_entite_site_vide_ou_absent": empty_site,
        "sans_entite_site_invalide": invalid_site,
        "libelles_site_organisme_distincts": organisme,
        "libelles_avec_type": matched,
        "libelles_sans_type": organisme - matched,
        "top_sans_type": [{"libelle": label, "n_jeux": n} for label, n in unmatched.most_common(40)],
        "note": (
            "factures_sans_entite = site vide. Pour les libellés organisme sans type, "
            "voir libelles_sans_type.csv (mine_sans_type.py) et ENTITE_PUBLIQUE_TYPE_SYNONYMS."
        ),
    }
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps(summary, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
