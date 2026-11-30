from pathlib import Path

import pandas as pd

from invoice_sampling.site_livraison_localisation import (
    invoice_site_localisation_from_csv,
    merge_site_localisation_postes,
)


def test_invoice_site_localisation_from_csv(tmp_path: Path):
    csv_path = tmp_path / "jeu.csv"
    csv_path.write_text(
        "DEMANDE_PAIEMENT_ID;SITE_LIVRAISON_CODE POSTAL_FACTURE;SITE_LIVRAISON_COMMUNE_FACTURE;SITE_LIVRAISON_PAYS_FACTURE\n"
        "F1;75001;Paris;FR\n"
        "F1;75001;Paris;FR\n"
        "F2;13001;;FR\n",
        encoding="utf-8",
    )
    loc = invoice_site_localisation_from_csv(csv_path, delimiter=";")
    assert loc is not None
    assert len(loc) == 2
    row_f1 = loc.loc[loc["demande_paiement_id"] == "F1"].iloc[0]
    assert row_f1["site_livraison_code_postal"] == "75001"
    assert row_f1["site_livraison_commune"] == "Paris"


def test_invoice_site_localisation_snake_case_header(tmp_path: Path):
    csv_path = tmp_path / "ugap.csv"
    csv_path.write_text(
        "demande_paiement_id,site_livraison_code_postal_facture,site_livraison_commune_facture,site_livraison_pays_facture\n"
        "F1,75001,Paris,FR\n",
        encoding="utf-8",
    )
    loc = invoice_site_localisation_from_csv(csv_path, delimiter=",")
    assert loc is not None
    assert loc.iloc[0]["site_livraison_commune"] == "Paris"


def test_merge_site_localisation_postes():
    postes = pd.DataFrame(
        {
            "demande_paiement_id": ["F1", "F1"],
            "site_livraison_nom_facture": ["MAIRIE", "MAIRIE"],
        }
    )
    loc = pd.DataFrame(
        [
            {
                "demande_paiement_id": "F1",
                "site_livraison_code_postal": "75001",
                "site_livraison_commune": "Paris",
                "site_livraison_pays": "FR",
            }
        ]
    )
    merged = merge_site_localisation_postes(postes, loc)
    assert merged.iloc[0]["site_livraison_commune"] == "Paris"
