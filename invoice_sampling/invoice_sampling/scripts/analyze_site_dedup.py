#!/usr/bin/env python3
"""Rapport dédoublonnage libellés site (OPERATEUR + sans type)."""

from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd

from invoice_sampling.site_org import extract_site_organisme, site_text


def _dedup_report(sites: pd.Series) -> pd.DataFrame:
    rows: list[dict] = []
    for raw, n in sites.value_counts().items():
        ext = extract_site_organisme(site_text(raw))
        canon = ext.nom if ext.kind == "organisme" else site_text(raw)
        rows.append(
            {
                "libelle_brut": raw,
                "libelle_canonique": canon,
                "n_factures_brut": int(n),
            }
        )
    frame = pd.DataFrame(rows)
    agg = (
        frame.groupby("libelle_canonique", as_index=False)
        .agg(
            n_libelles_bruts=("libelle_brut", "size"),
            n_factures=("n_factures_brut", "sum"),
            exemple_brut=("libelle_brut", "first"),
        )
        .sort_values("n_factures", ascending=False)
    )
    return agg


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Analyse dédoublonnage entite_publique_site")
    parser.add_argument(
        "--parquet",
        type=Path,
        default=Path("report/analyze_entite_publique/factures_entite_publique.parquet"),
    )
    parser.add_argument(
        "--out",
        type=Path,
        default=Path("report/analyze_entite_publique/dedup_agence_etat_sans_type.csv"),
    )
    args = parser.parse_args(argv)
    df = pd.read_parquet(args.parquet, columns=["entite_publique_type", "entite_publique_site"])
    mask = df["entite_publique_type"].astype(str).str.strip().isin(["OPERATEUR", "AGENCE_ETAT", ""])
    sites = df.loc[mask, "entite_publique_site"].astype(str).str.strip()
    sites = sites[sites.ne("")]
    n_brut = sites.nunique()
    report = _dedup_report(sites)
    n_canon = len(report)
    report.insert(0, "rang", range(1, len(report) + 1))
    args.out.parent.mkdir(parents=True, exist_ok=True)
    report.to_csv(args.out, index=False)
    print(f"Libellés bruts : {n_brut} → canoniques : {n_canon} (Δ {n_brut - n_canon})")
    print(f"Écrit : {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
