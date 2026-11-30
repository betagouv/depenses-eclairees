from invoice_sampling.text import fuse_libelle, is_too_short, normalize_dedup, normalize_tfidf


def test_fusion_ignore_site_et_mode():
    libelle = fuse_libelle(
        {
            "nom_poste": "Toner HP 305A",
            "information_additionnelle_poste": None,
            "complement_poste": "",
            "note_poste": "nan",
            "note_facture": None,
            "site_livraison_nom_facture": "MARSEILLE UNIQUE",
            "mode_depot": "EDI SPECIAL",
        }
    )
    assert libelle == "Toner HP 305A"
    assert "MARSEILLE" not in libelle
    assert "EDI SPECIAL" not in libelle


def test_normalize_casse_accents_espaces():
    assert normalize_dedup("Licence  Microsoft   365") == normalize_dedup("licence microsoft 365")
    assert normalize_dedup("Sécurité") == "securite"


def test_dates_rapprochees_references_produit_distinctes():
    left = normalize_dedup("Prestation du 12/03/2025")
    right = normalize_dedup("Prestation du 03/04/2025")
    assert left == right
    assert normalize_dedup("Toner HP 305A") != normalize_dedup("Toner Canon 305A")
    assert normalize_dedup("EDF") != normalize_dedup("GDF")
    assert "305a" in normalize_tfidf("Toner HP 305A")


def test_codes_contrat_masques_codes_produit_gardes():
    left = "internet fibre max 1g ug c1006525005 ka 7289 go fclkt250045992"
    right = "internet fibre max 1g ug c1006525005 ka 7289 go fclkt250021956"
    assert normalize_tfidf(left) == normalize_tfidf(right)
    assert normalize_dedup(left) == normalize_dedup(right)
    masked = normalize_tfidf(left)
    assert "fclkt" not in masked
    assert "c1006525005" not in masked
    assert "7289" in masked
    assert "305a" in normalize_tfidf("Toner HP 305A")
    assert "500m" in normalize_tfidf("internet fibre 500m")


def test_periode_ne_separe_pas_le_meme_libelle():
    couleur_t1 = (
        "Maintenance trimestrielle couleur loc | "
        "Période de Maintenance Année : 1 Trimestre : 1 Du : 12.10.24 Au : 11.01.25"
    )
    couleur_t4 = (
        "Maintenance trimestrielle couleur loc | "
        "Période de Maintenance Année : 3 Trimestre : 4 Du : 01.01.25 Au : 31.03.25"
    )
    noir_blanc = (
        "Maintenance trimestrielle nb loc | Période de Maintenance Année : 1 Trimestre : 1 Du : 12.10.24 Au : 11.01.25"
    )
    assert normalize_dedup(couleur_t1) == normalize_dedup(couleur_t4)
    assert normalize_tfidf(couleur_t1) == normalize_tfidf(couleur_t4)
    assert normalize_dedup(couleur_t1) != normalize_dedup(noir_blanc)
    assert "annee" not in normalize_dedup(couleur_t1)
    assert "trimestre" not in normalize_dedup(couleur_t1)
    assert " du " not in f" {normalize_dedup(couleur_t1)} "
    assert " au " not in f" {normalize_dedup(couleur_t1)} "


def test_vides_et_trop_court():
    assert fuse_libelle({}) == ""
    assert normalize_dedup("") == ""
    assert normalize_dedup("   ") == ""
    assert is_too_short("x")
    assert not is_too_short("edf")
