from pathlib import Path

import pandas as pd

from invoice_sampling.analyze_entite_publique import (
    build_factures_table,
    comptage_par_dataset,
    comptage_par_type,
    factures_avec_entite_sans_type,
    factures_sans_entite,
    write_report,
)


def _write_postes(tmp_path: Path, slug: str, rows: list[dict]) -> None:
    d = tmp_path / slug
    d.mkdir()
    pd.DataFrame(rows).to_parquet(d / "postes.parquet", index=False)


def test_rapport_mailles_facture(tmp_path: Path):
    _write_postes(
        tmp_path,
        "jeu_a",
        [
            {
                "demande_paiement_id": "F1",
                "site_livraison_nom_facture": "MAIRIE",
                "entite_publique_type": "MAIRIE",
                "entite_publique_commune": "A",
                "entite_publique_code_postal": "01000",
                "entite_publique_pays": "FR",
                "entite_publique_site": "MAIRIE",
                "montant_ht_poste": 100.0,
            },
            {
                "demande_paiement_id": "F1",
                "site_livraison_nom_facture": "MAIRIE",
                "entite_publique_type": "MAIRIE",
                "entite_publique_commune": "A",
                "entite_publique_code_postal": "01000",
                "entite_publique_pays": "FR",
                "entite_publique_site": "MAIRIE",
                "montant_ht_poste": 50.0,
            },
            {
                "demande_paiement_id": "F2",
                "montant_ht_poste": 999.0,
                "site_livraison_nom_facture": "",
                "entite_publique_type": "",
                "entite_publique_commune": "",
                "entite_publique_code_postal": "",
                "entite_publique_pays": "",
                "entite_publique_site": "",
            },
        ],
    )
    _write_postes(
        tmp_path,
        "jeu_b",
        [
            {
                "demande_paiement_id": "F1",
                "site_livraison_nom_facture": "MAIRIE",
                "entite_publique_type": "MAIRIE",
                "entite_publique_commune": "B",
                "entite_publique_code_postal": "02000",
                "entite_publique_pays": "FR",
                "entite_publique_site": "MAIRIE",
                "montant_ht_poste": 200.0,
            },
            {
                "demande_paiement_id": "F3",
                "montant_ht_poste": 300.0,
                "site_livraison_nom_facture": "CHU BREST",
                "entite_publique_type": "CENTRE_HOSPITALIER",
                "entite_publique_commune": "BREST",
                "entite_publique_code_postal": "29200",
                "entite_publique_pays": "FR",
                "entite_publique_site": "CHU BREST",
            },
            {
                "demande_paiement_id": "F4",
                "montant_ht_poste": 10.0,
                "site_livraison_nom_facture": "ORGANISME NON REPERTORIE XYZ",
                "entite_publique_type": "",
                "entite_publique_commune": "",
                "entite_publique_code_postal": "",
                "entite_publique_pays": "",
                "entite_publique_site": "MAMP",
            },
        ],
    )
    factures = build_factures_table(tmp_path)
    assert len(factures) == 5
    assert "entite_publique_type" in factures.columns

    counts = comptage_par_type(factures)
    mairie = counts.loc[counts["entite_publique_type"] == "MAIRIE"].iloc[0]
    assert int(mairie["n_factures"]) == 2
    assert float(mairie["montant_ht_poste"]) == 350.0

    sans = factures_sans_entite(factures)
    assert len(sans) == 2
    assert set(sans["demande_paiement_id"]) == {"F2", "F4"}

    sans_type = factures_avec_entite_sans_type(factures)
    assert len(sans_type) == 1
    assert sans_type.iloc[0]["demande_paiement_id"] == "F4"

    by_ds = comptage_par_dataset(factures)
    row_b = by_ds.loc[by_ds["dataset"] == "jeu_b"].iloc[0]
    assert int(row_b["n_sans_type"]) == 1

    out = tmp_path / "out"
    paths = write_report(factures, out)
    assert paths["factures"].is_file()
    loaded = pd.read_parquet(paths["factures"])
    assert "entite_publique_commune" in loaded.columns


def test_build_factures_table_include_datasets(tmp_path: Path):
    _write_postes(
        tmp_path,
        "jeu_a",
        [
            {
                "demande_paiement_id": "F1",
                "site_livraison_nom_facture": "MAIRIE",
                "entite_publique_type": "MAIRIE",
                "entite_publique_commune": "A",
                "entite_publique_code_postal": "01000",
                "entite_publique_pays": "FR",
                "entite_publique_site": "MAIRIE",
                "montant_ht_poste": 1.0,
            },
        ],
    )
    _write_postes(
        tmp_path,
        "jeu_b",
        [
            {
                "demande_paiement_id": "F2",
                "site_livraison_nom_facture": "CHU",
                "entite_publique_type": "CENTRE_HOSPITALIER",
                "entite_publique_commune": "B",
                "entite_publique_code_postal": "02000",
                "entite_publique_pays": "FR",
                "entite_publique_site": "CHU",
                "montant_ht_poste": 2.0,
            },
        ],
    )
    only_a = build_factures_table(tmp_path, include_datasets=frozenset({"jeu_a"}))
    assert len(only_a) == 1
    assert only_a.iloc[0]["dataset"] == "jeu_a"
