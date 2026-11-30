#!/usr/bin/env python3
"""Export maille facture entité publique → Grist DATA360 (table EntitePublique)."""

from __future__ import annotations

import argparse
import logging
import os
from pathlib import Path

from tqdm import tqdm

from invoice_sampling.analyze_entite_publique import build_factures_table
from invoice_sampling.entite_publique import attach_entite_publique
from invoice_sampling.grist_entite_publique import (
    PATCH_SITE_FIELD_IDS,
    PATCH_TYPE_FIELD_IDS,
    TABLE_ID,
    export_entite_publique_grist,
    factures_to_grist_patch_site_rows,
    factures_to_grist_patch_type_rows,
    factures_to_grist_rows,
    patch_entite_publique_sites_grist,
    patch_entite_publique_type_grist,
)


def _load_dotenv() -> None:
    env_path = Path(".env")
    if not env_path.is_file():
        return
    for line in env_path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=f"Export vers Grist DATA360 ({TABLE_ID})")
    parser.add_argument("--root", type=Path, default=Path("runs/datasets"))
    parser.add_argument(
        "--parquet",
        type=Path,
        default=None,
        help="Factures pré-calculées (sinon lecture postes sous --root)",
    )
    parser.add_argument(
        "--patch-sites-only",
        action="store_true",
        help="PATCH Grist : entite_publique_type, entite_publique_site, Site_livraison uniquement",
    )
    parser.add_argument(
        "--patch-type-only",
        action="store_true",
        help="PATCH Grist : entite_publique_type uniquement (lignes existantes)",
    )
    parser.add_argument(
        "--recompute-entite",
        action="store_true",
        help="Recalcule type/site depuis site_livraison_nom_facture avant export",
    )
    parser.add_argument("--load-dotenv", action="store_true")
    parser.add_argument("--dry-run", action="store_true", help="Construit les lignes sans appeler Grist")
    parser.add_argument("--no-purge", action="store_true", help="Ne supprime pas les lignes obsolètes")
    parser.add_argument("--no-progress", action="store_true", help="Désactive les barres de progression")
    parser.add_argument("-v", "--verbose", action="store_true")
    return parser.parse_args(argv)


def _load_factures(args: argparse.Namespace) -> "pd.DataFrame":
    import pandas as pd

    from invoice_sampling.analyze_entite_publique import build_factures_table, load_site_livraison_par_facture

    _invoice_cols = ("numero_facture", "date_depot", "raison_sociale_fournisseur", "montant_ttc_facture")
    if args.parquet is not None:
        factures = pd.read_parquet(args.parquet)
        missing_invoice = [c for c in _invoice_cols if c not in factures.columns]
        if missing_invoice:
            refreshed = build_factures_table(args.root, show_progress=not args.no_progress)
            factures = factures.merge(
                refreshed[["dataset", "demande_paiement_id", *missing_invoice]],
                on=["dataset", "demande_paiement_id"],
                how="left",
            )
        if "site_livraison_nom_facture" not in factures.columns:
            sites = load_site_livraison_par_facture(args.root)
            factures = factures.merge(sites, on=["dataset", "demande_paiement_id"], how="left")
    else:
        factures = build_factures_table(args.root, show_progress=not args.no_progress)
    if args.recompute_entite or args.patch_sites_only or args.patch_type_only:
        if args.parquet is None or args.patch_type_only:
            # Parquet rapport peut être stale : recalculer le type depuis les postes.
            factures = build_factures_table(args.root, show_progress=not args.no_progress)
        factures = attach_entite_publique(factures)
    if args.patch_sites_only and "site_livraison_nom_facture" not in factures.columns:
        raise SystemExit("site_livraison_nom_facture requis pour --patch-sites-only")
    return factures


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    logging.basicConfig(level=logging.DEBUG if args.verbose else logging.INFO, format="%(levelname)s %(message)s")
    if args.load_dotenv:
        _load_dotenv()

    show_progress = not args.no_progress
    factures = _load_factures(args)

    if args.patch_type_only and args.patch_sites_only:
        raise SystemExit("--patch-type-only et --patch-sites-only sont exclusifs")
    if args.patch_type_only:
        row_builder = factures_to_grist_patch_type_rows
    elif args.patch_sites_only:
        row_builder = factures_to_grist_patch_site_rows
    else:
        row_builder = factures_to_grist_rows
    with tqdm(total=1, desc="Préparation lignes Grist", disable=not show_progress, bar_format="{desc}…") as bar:
        rows = row_builder(factures)
        bar.update(1)
    logging.info("%s factures → %s lignes Grist", len(factures), len(rows))
    if args.dry_run:
        if rows:
            sample = rows[0]
            if args.patch_type_only:
                keys = list(PATCH_TYPE_FIELD_IDS | {"upsert_key"})
            elif args.patch_sites_only:
                keys = list(PATCH_SITE_FIELD_IDS | {"upsert_key"})
            else:
                keys = list(sample)[:6]
            logging.info("Exemple : %s", {k: sample[k] for k in keys if k in sample})
        return 0

    if args.patch_type_only:
        stats = patch_entite_publique_type_grist(factures, show_progress=show_progress)
        logging.info(
            "Grist %s (patch type) : updated=%s skipped_missing=%s",
            TABLE_ID,
            stats.get("updated", 0),
            stats.get("skipped_missing", 0),
        )
    elif args.patch_sites_only:
        stats = patch_entite_publique_sites_grist(factures, show_progress=show_progress)
        logging.info(
            "Grist %s (patch sites) : updated=%s skipped_missing=%s",
            TABLE_ID,
            stats.get("updated", 0),
            stats.get("skipped_missing", 0),
        )
    else:
        stats = export_entite_publique_grist(
            factures,
            purge=not args.no_purge,
            show_progress=show_progress,
        )
        logging.info(
            "Grist %s : inserted=%s updated=%s purged=%s",
            TABLE_ID,
            stats.get("inserted", 0),
            stats.get("updated", 0),
            stats.get("purged", 0),
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
