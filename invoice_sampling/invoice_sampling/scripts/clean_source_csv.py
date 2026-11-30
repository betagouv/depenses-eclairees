#!/usr/bin/env python3
"""Nettoie les colonnes texte d'un CSV source (prompt LLM, NOM_POSTE fusionné)."""

from __future__ import annotations

import argparse
import csv
import logging
import shutil
from pathlib import Path

from invoice_sampling.filter_source import SOURCE_TO_FIELD, detect_delimiter
from invoice_sampling.prompt_leak import clean_text_field, is_prompt_leak

_TEXT_SOURCE_COLUMNS = (
    "NOM_POSTE",
    "INFORMATION_ADDITIONNELLE_POSTE",
    "COMPLEMENT_POSTE",
    "NOTE_POSTE",
    "NOTE_FACTURE",
)


def clean_csv(source: Path, destination: Path | None = None) -> dict[str, int]:
    out = destination or source
    tmp = out.with_suffix(out.suffix + ".cleaning")
    sep = detect_delimiter(source)
    csv.field_size_limit(50_000_000)
    stats = {"rows_read": 0, "rows_touched": 0, "cells_cleaned": 0}

    with source.open(encoding="utf-8-sig", newline="") as handle_in, tmp.open(
        "w", encoding="utf-8", newline=""
    ) as handle_out:
        reader = csv.reader(handle_in, delimiter=sep, quotechar='"')
        writer = csv.writer(
            handle_out,
            delimiter=sep,
            quotechar='"',
            quoting=csv.QUOTE_MINIMAL,
            lineterminator="\n",
        )
        header = next(reader)
        writer.writerow(header)
        indexes = {name: header.index(name) for name in _TEXT_SOURCE_COLUMNS if name in header}
        for fields in reader:
            stats["rows_read"] += 1
            touched = False
            if len(fields) == len(header):
                for name, index in indexes.items():
                    before = fields[index]
                    after = clean_text_field(name, before)
                    if after != before:
                        fields[index] = after or ""
                        stats["cells_cleaned"] += 1
                        touched = True
            else:
                for index, before in enumerate(fields):
                    if not is_prompt_leak(before):
                        continue
                    after = clean_text_field("NOM_POSTE", before)
                    if after != before:
                        fields[index] = after or ""
                        stats["cells_cleaned"] += 1
                        touched = True
            if touched:
                stats["rows_touched"] += 1
            writer.writerow(fields)

    if out == source:
        backup = source.with_suffix(source.suffix + ".bak")
        shutil.copy2(source, backup)
    tmp.replace(out)
    return stats


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Retire les prompts LLM des CSV sources")
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--output", type=Path, help="Par défaut : réécrit --input (avec .bak)")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    stats = clean_csv(args.input, args.output)
    logging.info(
        "Nettoyé %s : %s lignes touchées, %s cellules (%s lues)",
        args.input,
        stats["rows_touched"],
        stats["cells_cleaned"],
        stats["rows_read"],
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
