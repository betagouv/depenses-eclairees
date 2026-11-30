import json

import pandas as pd

from invoice_sampling.site_org import extract_site_organisme, facture_site_organisme, organisme_key
from invoice_sampling.stats_labels import prepare_frame


def test_vide():
    r = extract_site_organisme("")
    assert r.kind == "empty"
    assert r.nom == ""


def test_mairie_simple():
    r = extract_site_organisme("  MAIRIE  ")
    assert r.kind == "organisme"
    assert r.nom == "MAIRIE"
    assert r.via_ugap is False
    assert organisme_key("MAIRIE") == "mairie"


def test_ugap_prefix_tiret():
    r = extract_site_organisme("UGAP - MAIRIE DE BOIS GUILLAUME")
    assert r.kind == "organisme"
    assert r.nom == "MAIRIE DE BOIS GUILLAUME"
    assert r.via_ugap is True


def test_ugap_prefix_underscore_et_virgule():
    r = extract_site_organisme("UGAP_MAIRIE DE RENNES")
    assert r.nom == "MAIRIE DE RENNES"
    assert r.via_ugap is True
    r = extract_site_organisme("UGAP, OFB_SD12")
    assert r.nom == "OFFICE FRANCAIS DE LA BIODIVERSITE"
    assert r.via_ugap is True


def test_ugap_seul():
    r = extract_site_organisme("UGAP")
    assert r.kind == "organisme"
    assert r.nom == "UGAP"
    assert r.via_ugap is False


def test_ugap_co_logistique():
    r = extract_site_organisme("UGAP c/o VIAPOSTE - LOG'ISSIMO")
    assert r.kind == "organisme"
    assert r.intermediaire_logistique is True
    assert r.via_ugap is True
    assert "VIAPOSTE" in r.nom


def test_crochets_contact():
    raw = "[SIAE - AIA DE CLERMONT] STEPHANE 0473424474"
    r = extract_site_organisme(raw)
    assert r.kind == "organisme"
    assert "CLERMONT" in r.nom
    assert "0473" not in r.nom


def test_json_invalide():
    payload = json.dumps({"portee": "facture", "nombre_postes": 4})
    r = extract_site_organisme(payload)
    assert r.kind == "invalid"


def test_facture_premiere_valeur_non_vide():
    r = facture_site_organisme(["", "  ", "CENTRE HOSPITALIER", "AUTRE"])
    assert r.nom == "CENTRE HOSPITALIER"


def test_prepare_frame_ajoute_entite_publique():
    frame = pd.DataFrame(
        {
            "demande_paiement_id": ["1"],
            "id_poste": ["1"],
            "date_depot": ["2025-01-01"],
            "siret_fournisseur": ["42498265000014"],
            "raison_sociale_fournisseur": ["ACME"],
            "nom_poste": ["x"],
            "information_additionnelle_poste": [""],
            "complement_poste": [""],
            "note_poste": [""],
            "site_livraison_nom_facture": ["UGAP - MAIRIE DE LYON"],
            "site_livraison_commune": ["LYON"],
            "site_livraison_code_postal": ["69001"],
            "site_livraison_pays": ["FR"],
        }
    )
    out = prepare_frame(frame)
    assert out["entite_publique_type"].iloc[0] == "MAIRIE"
    assert out["entite_publique_site"].iloc[0] == "MAIRIE DE LYON"
    assert out["entite_publique_commune"].iloc[0] == "LYON"
