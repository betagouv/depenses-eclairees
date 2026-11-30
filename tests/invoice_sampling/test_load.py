from pathlib import Path

from invoice_sampling.filter_source import SOURCE_TO_FIELD, detect_delimiter, filter_dataset
from invoice_sampling.load import load_csv, load_parquet
from invoice_sampling.text import fuse_libelle

HEADER = (
    "DEMANDE_PAIEMENT_ID|ID_POSTE|DATE_DEPOT|MONTANT_HT_POSTE|MONTANT_TTC_FACTURE|"
    "SIRET_FOURNISSEUR|RAISON_SOCIALE_FOURNISSEUR|SIRET_DESTINATAIRE|RAISON_SOCIALE_DESTINATAIRE|"
    "NOM_POSTE|INFORMATION_ADDITIONNELLE_POSTE|COMPLEMENT_POSTE|NOTE_POSTE|NOTE_FACTURE|"
    "SITE_LIVRAISON_NOM_FACTURE|MODE_DEPOT|LIBELLE_MODE_DEPOT|cyber|hebergement"
)


def _write(path: Path, body: str) -> None:
    path.write_bytes(("\ufeff" + body).encode("utf-8"))


def test_guillemets_internes_et_reassemblage(tmp_path: Path):
    body = "\r\n".join(
        [
            HEADER,
            (
                "468730716|2025-02-01T00:00|6|EDI|34305956400959|SFR|77605646700587|UGAP|17|"
                '"9999999999999|Appels France"||Appels France|EA|12.50|note|20.00|SITE||'
            ),
            '1|2025-03-01T00:00|6|EDI|34305956400959|SFR|77605646700587|UGAP|2|"Toner',
            'HP 305A"|info||note|9.00|fac|11.00|DEPOT||',
            "pas-une-date|EDI|6|x|123|SFR|77605646700587|UGAP|1|libelle||||||||||",
        ]
    )
    path = tmp_path / "extrait.csv"
    _write(path, body + "\r\n")
    loaded = load_csv(path)
    assert loaded.n_reassembled >= 1
    assert loaded.n_accepted == 2
    assert loaded.n_rejected == 1
    first = loaded.frame.iloc[0]
    assert first["demande_paiement_id"] == "468730716"
    assert first["date_depot"] == "2025-02-01"
    assert first["mode_depot"] == "EDI"
    assert first["siret_fournisseur"] == "34305956400959"
    assert first["id_poste"] == "17"
    assert "Appels France" in first["nom_poste"]
    assert first["montant_ht_poste"] == 12.5
    assert loaded.frame.iloc[1]["nom_poste"] == "Toner\nHP 305A"
    assert loaded.reject_examples[0]["motif"] == "date_illisible"


def test_guillemet_casse_ne_avale_pas_la_facture_suivante(tmp_path: Path):
    body = "\r\n".join(
        [
            HEADER,
            '10|2025-04-01T00:00|6|EDI|34305956400959|SFR|77605646700587|UGAP|1|Loyer|note|"texte',
            "sans fermeture",
            "20|2025-04-02T00:00|6|EDI|34305956400959|SFR|77605646700587|UGAP|1|Fibre|info||note|8.00|fac|10.00|SITE||",
        ]
    )
    path = tmp_path / "coupe.csv"
    _write(path, body + "\r\n")
    loaded = load_csv(path)
    kept = loaded.frame.set_index("demande_paiement_id")
    assert set(kept.index) == {"10", "20"}
    assert kept.loc["20", "nom_poste"] == "Fibre"


def test_filtre_retire_classement_et_garde_unite_hors_libelle(tmp_path: Path):
    header = "|".join(SOURCE_TO_FIELD) + "|prompt_envoye|cyber"
    values = {
        "DEMANDE_PAIEMENT_ID": "468730716",
        "NUMERO_FACTURE": "F-1",
        "DATE_DEPOT": "2025-02-01",
        "MODE_DEPOT": "6",
        "LIBELLE_MODE_DEPOT": "EDI",
        "SIRET_FOURNISSEUR": "34305956400959",
        "RAISON_SOCIALE_FOURNISSEUR": "SFR",
        "SIRET_DESTINATAIRE": "77605646700587",
        "RAISON_SOCIALE_DESTINATAIRE": "UGAP",
        "ID_POSTE": "17",
        "NOM_POSTE": "Appels France",
        "INFORMATION_ADDITIONNELLE_POSTE": "",
        "COMPLEMENT_POSTE": "",
        "NOTE_POSTE": "",
        "UNITE_ARTICLE_POSTE": "EA",
        "MONTANT_HT_POSTE": "12.50",
        "NOTE_FACTURE": "",
        "DEVISE_FACTURE": "EUR",
        "MONTANT_TTC_FACTURE": "15.00",
        "SITE_LIVRAISON_NOM_FACTURE": "SITE",
    }
    line = "|".join(values[name] for name in SOURCE_TO_FIELD) + "|prompt tres long|elargi"
    path = tmp_path / "complet.csv"
    _write(path, header + "\n" + line + "\n")
    out = tmp_path / "filtre.parquet"
    metrics = filter_dataset(path, out)
    loaded_frame = load_parquet(out).frame
    assert metrics["n_accepted"] == 1
    assert "prompt_envoye" in metrics["columns_dropped"]
    assert "cyber" in metrics["columns_dropped"]
    row = loaded_frame.iloc[0]
    assert row["code_mode"] == "6"
    assert row["mode_depot"] == "EDI"
    assert row["unite_article_poste"] == "EA"
    assert row["devise_facture"] == "EUR"
    assert fuse_libelle(row) == "Appels France"
    assert detect_delimiter(path) == "|"


def test_filtre_csv_virgule(tmp_path: Path):
    header = ",".join(SOURCE_TO_FIELD)
    values = {
        "DEMANDE_PAIEMENT_ID": "10",
        "NUMERO_FACTURE": "F-1",
        "DATE_DEPOT": "2025-09-23T00:00",
        "MODE_DEPOT": "8",
        "LIBELLE_MODE_DEPOT": "UPLOAD_API",
        "SIRET_FOURNISSEUR": "42498265000014",
        "RAISON_SOCIALE_FOURNISSEUR": "SCC FRANCE",
        "SIRET_DESTINATAIRE": "77605646700587",
        "RAISON_SOCIALE_DESTINATAIRE": "UGAP",
        "ID_POSTE": "2",
        "NOM_POSTE": "Sacoche",
        "INFORMATION_ADDITIONNELLE_POSTE": "",
        "COMPLEMENT_POSTE": "",
        "NOTE_POSTE": "",
        "UNITE_ARTICLE_POSTE": "EA",
        "MONTANT_HT_POSTE": "18.00",
        "NOTE_FACTURE": '"note, avec virgule"',
        "DEVISE_FACTURE": "EUR",
        "MONTANT_TTC_FACTURE": "21.60",
        "SITE_LIVRAISON_NOM_FACTURE": "MAIRIE",
    }
    line = ",".join(values[name] for name in SOURCE_TO_FIELD)
    path = tmp_path / "virgule.csv"
    _write(path, header + "\n" + line + "\n")
    assert detect_delimiter(path) == ","
    out = tmp_path / "filtre.parquet"
    metrics = filter_dataset(path, out)
    row = load_parquet(out).frame.iloc[0]
    assert row["entite_publique_type"] == "MAIRIE"
    assert row["entite_publique_site"] == "MAIRIE"
    assert metrics["delimiter"] == ","
    assert metrics["n_accepted"] == 1
    assert row["mode_depot"] == "UPLOAD_API"
    assert row["note_facture"] == "note, avec virgule"
    assert fuse_libelle(row) == "Sacoche | note, avec virgule"


def test_ligne_decalee_par_le_prompt_est_rejetee(tmp_path: Path):
    header = ";".join([*SOURCE_TO_FIELD, "prompt_envoye"])
    values = {
        "DEMANDE_PAIEMENT_ID": "10",
        "NUMERO_FACTURE": "F-1",
        "DATE_DEPOT": "2025-09-23T00:00",
        "MODE_DEPOT": "8",
        "LIBELLE_MODE_DEPOT": "UPLOAD_API",
        "SIRET_FOURNISSEUR": "42498265000014",
        "RAISON_SOCIALE_FOURNISSEUR": "SCC FRANCE",
        "SIRET_DESTINATAIRE": "77605646700587",
        "RAISON_SOCIALE_DESTINATAIRE": "UGAP",
        "ID_POSTE": "1",
        "NOM_POSTE": "Location copieur",
        "INFORMATION_ADDITIONNELLE_POSTE": "",
        "COMPLEMENT_POSTE": "",
        "NOTE_POSTE": "",
        "UNITE_ARTICLE_POSTE": "EA",
        "MONTANT_HT_POSTE": "18.00",
        "NOTE_FACTURE": "periode de maintenance",
        "DEVISE_FACTURE": "EUR",
        "MONTANT_TTC_FACTURE": "21.60",
        "SITE_LIVRAISON_NOM_FACTURE": "MAIRIE",
    }
    good = ";".join(values[name] for name in SOURCE_TO_FIELD) + ";prompt seul"
    broken_note = (
        '"periode de maintenance;6785877;EUR;39.6;Vous classez les postes '
        'd\'une facture du secteur public français"'
    )
    values["DEMANDE_PAIEMENT_ID"] = "11"
    # Le guillemet avale la fin de ligne : il manque les colonnes après la note.
    nom_index = list(SOURCE_TO_FIELD).index("NOTE_FACTURE")
    head = ";".join(values[name] for name in list(SOURCE_TO_FIELD)[:nom_index])
    broken = head + ";" + broken_note
    path = tmp_path / "decale.csv"
    _write(path, header + "\n" + good + "\n" + broken + "\n")
    out = tmp_path / "filtre.parquet"
    metrics = filter_dataset(path, out)
    frame = load_parquet(out).frame
    assert metrics["n_accepted"] == 1
    assert metrics["rejets"]["colonnes_decalees"] == 1
    assert frame.iloc[0]["nom_poste"] == "Location copieur"
    assert "classez les postes" not in fuse_libelle(frame.iloc[0]).lower()


def test_detecte_point_virgule(tmp_path: Path):
    path = tmp_path / "pointvirgule.csv"
    _write(path, "DEMANDE_PAIEMENT_ID;DATE_DEPOT\n1;2025-01-01\n")
    assert detect_delimiter(path) == ";"


def test_filter_dataset_ugap_depot_pdf_headers(tmp_path: Path):
    header = (
        "demande_paiement_id,id_poste,numero_facture,date_depot,mode_depot,libelle_mode_depot,"
        "montant_ttc_facture,siret_fournisseur,denomination_fournisseur,siret_destinataire,"
        "raison_sociale_destinataire,nom_poste,information_additionnelle_poste,complement_poste,"
        "note_poste,montant_ht_poste,note_facture,site_livraison_nom_facture,"
        "site_livraison_code_postal_facture,site_livraison_commune_facture,site_livraison_pays_facture"
    )
    line = (
        "389695530,1,FAC00000064,2025-10-06T00:00,2,DEPOT_PDF_PORTAIL,14953.24,"
        "84999794500027,POLARIA TECHNOLOGIES,77605646700587,UNION DES GROUPEMENTS D'ACHATS PUBLICS,"
        "ART00000094 -Licence annuelle chatbot,,,,12461.03,,UGAP - MAIRIE DE LYON,69001,Lyon,FR"
    )
    path = tmp_path / "ugap.csv"
    _write(path, header + "\n" + line + "\n")
    out = tmp_path / "filtre.parquet"
    metrics = filter_dataset(path, out)
    assert metrics["n_accepted"] == 1
    row = load_parquet(out).frame.iloc[0]
    assert row["raison_sociale_fournisseur"] == "POLARIA TECHNOLOGIES"
    assert row["site_livraison_code_postal"] == "69001"
    assert row["site_livraison_commune"] == "Lyon"
    assert row["entite_publique_type"] == "MAIRIE"


def test_siret_inattendu_rejete(tmp_path: Path):
    body = "\r\n".join(
        [
            HEADER,
            "9|2025-01-01T00:00|6|EDI|123|ACME|77605646700587|UGAP|1|Cable||||||||||",
        ]
    )
    path = tmp_path / "mauvais.csv"
    _write(path, body + "\r\n")
    loaded = load_csv(path)
    assert loaded.n_accepted == 0
    assert loaded.reject_examples[0]["motif"] == "siret_fournisseur_inattendu"
