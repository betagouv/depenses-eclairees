#!/usr/bin/env python3
"""Synthèse macro Excel : une ligne par dataset, un fichier dans runs/reports."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import pandas as pd
from openpyxl.styles import Alignment

_OUT = Path("runs/reports/synthese_analyses.xlsx")


def _read_json(path: Path) -> dict:
    if not path.is_file():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


def _label_share(path: Path, rank: int) -> float | None:
    """Part des postes couverte par les `rank` libellés normalisés les plus fréquents."""
    if not path.is_file():
        return None
    frame = pd.read_csv(path, usecols=["rang", "part_postes_cumulee"])
    if frame.empty:
        return None
    hit = frame.loc[frame["rang"] == rank, "part_postes_cumulee"]
    if not hit.empty:
        return float(hit.iloc[0])
    if int(frame["rang"].max()) < rank:
        return float(frame["part_postes_cumulee"].iloc[-1])
    return None


def _n_tokens(dataset_dir: Path, slug: str) -> int | None:
    files = list(dataset_dir.glob(f"{slug}_1000_tokens.csv"))
    if not files:
        return None
    return int(len(pd.read_csv(files[0], usecols=["token"])))


def _row_for_dataset(dataset_dir: Path) -> dict:
    slug = dataset_dir.name
    filtre = _read_json(dataset_dir / "filtre.filter.json")
    taille = _read_json(dataset_dir / "01_taille/metrics.json")
    choix = _read_json(dataset_dir / "choix.json")
    cyber = _read_json(dataset_dir / "05_cyber/metrics.json")
    confusion = _read_json(dataset_dir / "05_cyber/confusion_matrices.json")
    llm = cyber.get("llm_compare") or {}

    lignes = taille.get("n_postes") or filtre.get("n_accepted")
    factures = taille.get("n_factures") or cyber.get("n_factures")
    llm_postes = llm.get("n_postes_llm_cyber", confusion.get("n_postes_llm_cyber"))
    strict_postes = cyber.get("n_postes_strict")
    elargi_postes = cyber.get("n_postes_match")

    def _part(count: int | None) -> float | None:
        if count is None or not lignes:
            return None
        return float(count) / float(lignes)

    labels = dataset_dir / "01_taille/top1000_libelles.csv"
    return {
        "dataset": slug,
        "lignes": lignes,
        "factures": factures,
        "libelles_distincts": taille.get("libelles_normalises"),
        "part_top_100_libelles": _label_share(labels, 100),
        "part_top_1000_libelles": _label_share(labels, 1000),
        "tokens_au_moins_50_postes": _n_tokens(dataset_dir, slug),
        "vocabulaire_tfidf": choix.get("vocabulaire_effectif"),
        "cyber_strict_postes": strict_postes,
        "cyber_strict_factures": cyber.get("n_factures_strict"),
        "part_postes_cyber_strict": _part(strict_postes),
        "cyber_elargi_postes": elargi_postes,
        "cyber_elargi_factures": cyber.get("n_factures_match"),
        "part_postes_cyber_elargi": _part(elargi_postes),
        "cyber_llm_postes": llm_postes,
        "part_postes_cyber_llm": _part(llm_postes),
    }


def build_synthese(datasets_root: Path) -> pd.DataFrame:
    rows = [
        _row_for_dataset(path)
        for path in sorted(datasets_root.glob("*/"))
        if (path / "01_taille/metrics.json").is_file()
    ]
    return pd.DataFrame(rows)


def _legende() -> pd.DataFrame:
    return pd.DataFrame(
        [
            ("lignes", "Postes retenus pour l'analyse (après filtre date / SIRET)."),
            ("factures", "Factures distinctes parmi ces postes."),
            ("libelles_distincts", "Libellés normalisés distincts (fusion des champs texte)."),
            ("part_top_100_libelles", "Part des postes portée par les 100 libellés les plus fréquents."),
            ("part_top_1000_libelles", "Part des postes portée par les 1 000 libellés les plus fréquents. Si le dataset en a moins, part de tous les libellés classés."),
            (
                "tokens_au_moins_50_postes",
                "Nombre de tokens de la liste exportée : un token compte s'il apparaît sur au moins 50 postes "
                "(hors nombres, lettres seules et mots grammaticaux). Ce n'est pas une part des lignes.",
            ),
            (
                "vocabulaire_tfidf",
                "Taille du vocabulaire retenu pour le clustering TF-IDF (choix.json). "
                "Autre comptage que la liste de tokens : ne pas en faire un pourcentage des postes.",
            ),
            (
                "cyber_strict_postes",
                "Postes dont le libellé (nom + complément) contient un produit ou une activité cyber explicite. "
                "Sous-ensemble de l'élargi.",
            ),
            ("cyber_strict_factures", "Factures ayant au moins un poste strict."),
            ("part_postes_cyber_strict", "Postes stricts / lignes du dataset."),
            (
                "cyber_elargi_postes",
                "Postes stricts, plus hébergement dédié sécurisé, catalogue CDS et sécurisation de lien. "
                "L'élargi contient le strict : ne pas additionner les deux colonnes.",
            ),
            ("cyber_elargi_factures", "Factures ayant au moins un poste élargi."),
            ("part_postes_cyber_elargi", "Postes élargis / lignes du dataset."),
            ("cyber_llm_postes", "Postes tagués cyber dans le CSV amont (champ cyber). Indication, pas une vérité terrain."),
            ("part_postes_cyber_llm", "Postes tagués cyber par l'amont / lignes du dataset."),
        ],
        columns=["colonne", "description"],
    )


def _notes() -> pd.DataFrame:
    return pd.DataFrame(
        [
            (
                "Tokens",
                "Deux effectifs, pas une part des lignes. "
                "« tokens_au_moins_50_postes » compte les mots conservés dans la liste "
                "(présents sur au moins 50 postes, après retrait des nombres, lettres et mots grammaticaux). "
                "« vocabulaire_tfidf » est le nombre de termes gardés pour le clustering. "
                "Un token de la liste n'est pas forcément dans ce vocabulaire, et l'inverse non plus.",
            ),
            (
                "Cyber strict",
                "Motifs produit ou activité explicites : anti-DDoS, firewall / UTM / WAF, antivirus, "
                "EDR / XDR / MDR, SIEM, pentest, SOC / CERT, IAM / MFA / PKI, chiffrement, audit sécurité, "
                "libellé « cybersécurité », éditeurs de sécurité (Fortinet, CrowdStrike, etc.).",
            ),
            (
                "Cyber élargi",
                "Le strict, plus trois motifs d'infrastructure ou de télécom : hébergement dédié sécurisé, "
                "catalogue CDS (Capgemini) et sécurisation de lien opérateur. "
                "Ces trois motifs gonflent les volumes et les montants sans être de la cybersécurité produit. "
                "L'élargi inclut déjà tous les postes stricts : les deux colonnes ne s'additionnent pas.",
            ),
            (
                "Cyber LLM",
                "Champ cyber du CSV produit en amont. Ce n'est pas une évaluation du regex : "
                "les deux lectures peuvent diverger.",
            ),
        ],
        columns=["sujet", "note"],
    )


def write_excel(frame: pd.DataFrame, destination: Path) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    percent = {
        "part_top_100_libelles",
        "part_top_1000_libelles",
        "part_postes_cyber_strict",
        "part_postes_cyber_elargi",
        "part_postes_cyber_llm",
    }
    with pd.ExcelWriter(destination, engine="openpyxl") as writer:
        frame.to_excel(writer, sheet_name="macro", index=False)
        _legende().to_excel(writer, sheet_name="legende", index=False)
        _notes().to_excel(writer, sheet_name="notes", index=False)
        sheet = writer.sheets["macro"]
        sheet.freeze_panes = "B2"
        for column in sheet.columns:
            letter = column[0].column_letter
            width = max(len(str(cell.value or "")) for cell in column)
            sheet.column_dimensions[letter].width = min(width + 2, 32)
            header = column[0].value
            if header in percent:
                for cell in column[1:]:
                    cell.number_format = "0.0%"
        for name, width_b in (("legende", 110), ("notes", 120)):
            extra = writer.sheets[name]
            extra.column_dimensions["A"].width = 28
            extra.column_dimensions["B"].width = width_b
            for row in extra.iter_rows(min_row=2, max_col=2):
                row[1].alignment = Alignment(wrap_text=True, vertical="top")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Excel macro, une ligne par dataset")
    parser.add_argument("--datasets-root", type=Path, default=Path("runs/datasets"))
    parser.add_argument("--out", type=Path, default=_OUT)
    args = parser.parse_args(argv)
    frame = build_synthese(args.datasets_root)
    if frame.empty:
        raise SystemExit(f"Aucun dataset sous {args.datasets_root}")
    write_excel(frame, args.out)
    print(args.out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
