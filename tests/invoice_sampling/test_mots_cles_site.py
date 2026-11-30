from invoice_sampling.mots_cles_site import count_mots_cles, normalize_site_keywords, tokenize_site_label


def test_normalisation_ugap_et_tirets():
    label = normalize_site_keywords("UGAP - AP-HP LARIBOISIERE")
    assert "ugap" not in label.split()
    assert "aphp" in label or "lariboisiere" in label


def test_tokenize():
    assert "mairie" in tokenize_site_label("mairie de lyon")


def test_count(tmp_path):
    import pandas as pd

    d = tmp_path / "jeu"
    d.mkdir()
    pd.DataFrame(
        {
            "site_livraison_nom_facture": [
                "MAIRIE DE LYON",
                "UGAP - MAIRIE DE LYON",
                "PORT DE MARSEILLE",
            ]
        }
    ).to_parquet(d / "postes.parquet", index=False)
    counts = count_mots_cles(tmp_path)
    assert counts["mairie"] >= 2
    assert counts["port"] >= 1
