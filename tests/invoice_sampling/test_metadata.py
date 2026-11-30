from invoice_sampling.metadata import supplier_display_key, supplier_identity_counts

import pandas as pd


def test_siret_est_l_identite():
    frame = pd.DataFrame(
        {
            "siret_fournisseur": ["11111111111111", "22222222222222", "11111111111111"],
            "raison_sociale_fournisseur": ["ACME SAS", "ACME", "Acme sas"],
        }
    )
    counts = supplier_identity_counts(frame)
    assert counts["n_siret"] == 2
    assert counts["n_siret_plusieurs_noms"] == 1
    assert supplier_display_key("ACME SAS") == supplier_display_key("Acme sas")
    assert supplier_display_key("ACME SAS") == "acme"
