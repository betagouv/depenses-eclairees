import json

import pandas as pd

from invoice_sampling.grist_entite_publique import (
    SITE_LIVRAISON_FIELD,
    factures_to_grist_patch_site_rows,
    factures_to_grist_patch_type_rows,
    factures_to_grist_rows,
)


def test_factures_to_grist_rows():
    factures = pd.DataFrame(
        [
            {
                "dataset": "jeu_a",
                "demande_paiement_id": "F1",
                "numero_facture": "2025-001",
                "date_depot": "2025-03-01",
                "raison_sociale_fournisseur": "ACME SAS",
                "montant_ttc_facture": 1200.5,
                "entite_publique_type": "MAIRIE",
                "entite_publique_code_postal": "75001",
                "entite_publique_commune": "Paris",
                "entite_publique_pays": "FR",
                "entite_publique_site": "MAIRIE DE PARIS",
            }
        ]
    )
    rows = factures_to_grist_rows(factures)
    assert len(rows) == 1
    row = rows[0]
    assert row["upsert_key"] == "jeu_a|F1"
    assert row["denomination_fournisseur"] == "ACME SAS"
    assert row["montant_ttc_facture"] == 1200.5
    assert row["entite_publique_type"] == "MAIRIE"


def test_factures_to_grist_rows_nan_montant_json_safe():
    factures = pd.DataFrame(
        [
            {
                "dataset": "jeu_a",
                "demande_paiement_id": "F2",
                "montant_ttc_facture": float("nan"),
                "entite_publique_type": "",
                "entite_publique_code_postal": "",
                "entite_publique_commune": "",
                "entite_publique_pays": "",
                "entite_publique_site": "",
            }
        ]
    )
    row = factures_to_grist_rows(factures)[0]
    assert row["montant_ttc_facture"] is None
    json.dumps({"records": [{"fields": row}]})


def test_factures_to_grist_patch_type_rows():
    factures = pd.DataFrame(
        [{"dataset": "jeu_a", "demande_paiement_id": "F1", "entite_publique_type": "DSAF"}]
    )
    row = factures_to_grist_patch_type_rows(factures)[0]
    assert row == {"upsert_key": "jeu_a|F1", "entite_publique_type": "DSAF"}


def test_factures_to_grist_patch_site_rows():
    factures = pd.DataFrame(
        [
            {
                "dataset": "jeu_a",
                "demande_paiement_id": "F1",
                "entite_publique_type": "VILLE",
                "entite_publique_site": "VILLE DE LYON",
                "site_livraison_nom_facture": "VILLE DE LYON - DIRECTION COMMANDE",
            }
        ]
    )
    row = factures_to_grist_patch_site_rows(factures)[0]
    assert row["upsert_key"] == "jeu_a|F1"
    assert set(row) == {"upsert_key", "entite_publique_type", "entite_publique_site", SITE_LIVRAISON_FIELD}
    assert row["entite_publique_type"] == "VILLE"
    assert row["entite_publique_site"] == "VILLE DE LYON"
    assert row[SITE_LIVRAISON_FIELD] == "VILLE DE LYON - DIRECTION COMMANDE"
