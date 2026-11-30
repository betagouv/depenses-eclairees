#!/usr/bin/env python3
"""Tirage de factures. Refuse de partir sans note de choix."""

from __future__ import annotations

import argparse
import json
import logging
from pathlib import Path

import pandas as pd

from invoice_sampling import figures
from invoice_sampling.config import SampleConfig, write_json
from invoice_sampling.explore import annotate_clusters
from invoice_sampling.sample import build_sample, channel_counts, coverage_curve, export_columns, select_wave

CHOICE_MARKER = "## Note de choix"


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Tirage de factures entières après exploration")
    parser.add_argument("--postes", type=Path, default=Path("runs/explore/postes.parquet"))
    parser.add_argument("--choix", type=Path, default=Path("runs/explore/choix.json"))
    parser.add_argument("--explore-md", type=Path, default=Path("runs/explore/explore.md"))
    parser.add_argument("--out", type=Path, default=Path("runs/sample"))
    parser.add_argument("-v", "--verbose", action="store_true")
    return parser.parse_args(argv)


def _config_from_choice(path: Path, explore_md: Path) -> SampleConfig:
    if not path.is_file():
        raise FileNotFoundError(f"Note de choix absente : {path}")
    text = explore_md.read_text(encoding="utf-8") if explore_md.is_file() else ""
    if CHOICE_MARKER not in text:
        raise RuntimeError("explore.md ne contient pas de note de choix. Le tirage ne part pas.")
    payload = json.loads(path.read_text(encoding="utf-8"))
    return SampleConfig(
        seed=int(payload.get("seed", 42)),
        holdout_seed=int(payload.get("holdout_seed", 20261013)),
        n_representatif=int(payload.get("n_representatif", 750)),
        n_couverture=int(payload.get("n_couverture", 525)),
        n_atypique=int(payload.get("n_atypique", 225)),
        n_holdout=int(payload.get("n_holdout", 2000)),
        n_vague=int(payload.get("n_vague", 250)),
        max_features=int(payload["max_features"]),
        min_df=int(payload["min_df"]),
        k=int(payload["k"]),
        batch_size=int(payload.get("batch_size", 4096)),
        n_init=int(payload.get("n_init", 3)),
    )


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    logging.basicConfig(level=logging.DEBUG if args.verbose else logging.INFO, format="%(levelname)s %(message)s")
    config = _config_from_choice(args.choix, args.explore_md)
    frame = pd.read_parquet(args.postes)
    logging.info("Affectation des amas K=%s, vocabulaire=%s", config.k, config.max_features)
    annotated = annotate_clusters(frame, config)
    export, holdout, _chosen = build_sample(annotated, config)
    args.out.mkdir(parents=True, exist_ok=True)
    table = export_columns(export)
    table.to_csv(args.out / "sample.csv", index=False)
    holdout.to_parquet(args.out / "test_pool.parquet", index=False)
    wave = select_wave(export, config.n_vague, config.seed)
    if not wave.empty:
        export_columns(wave).to_csv(args.out / "vague1.csv", index=False)
    curve = coverage_curve(annotated, export)
    curve.to_csv(args.out / "couverture.csv", index=False)
    figures.couverture_tirage(args.out / "figures" / "40_couverture_echantillon.png", curve)
    counts = channel_counts(export)
    n_postes = int(len(table))
    n_factures = int(table["demande_paiement_id"].nunique()) if not table.empty else 0
    report = [
        "# Tirage de factures",
        "",
        "Le canal représentatif porte sur des factures, pas sur des postes.",
        "Les amas ne sont pas des catégories de dépenses.",
        "",
        f"- Factures tirées : **{n_factures}**",
        f"- Postes à annoter : **{n_postes}**",
        f"- Canaux : {counts}",
        f"- Holdout : **{holdout['demande_paiement_id'].nunique() if not holdout.empty else 0}** factures",
        f"- Vague 1 : **{wave['demande_paiement_id'].nunique() if not wave.empty else 0}** factures",
        "",
        "La probabilité de sélection n'est renseignée que pour le canal représentatif.",
        "",
        (
            "Si un canal n'atteint pas son quota, les places restantes complètent la couverture. "
            "Le plafond de 3 factures atypiques par SIRET et celui de 3 factures de la vague 1 "
            "par amas touché peuvent laisser ces quotas en dessous de la cible."
        ),
        "",
    ]
    (args.out / "report.md").write_text("\n".join(report), encoding="utf-8")
    write_json(args.out / "metrics.json", {"n_factures": n_factures, "n_postes": n_postes, "canaux": counts})
    logging.info("Export : %s factures, %s postes", n_factures, n_postes)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
