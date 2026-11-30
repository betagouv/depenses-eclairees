from invoice_sampling.site_display_harmonize import harmonize_organisme_display
from invoice_sampling.site_org import extract_site_organisme, organisme_key


def test_ap_hp_and_apostrophe():
    assert harmonize_organisme_display("AP HP HOPITAL TENON") == "AP-HP - HOPITAL TENON"
    assert harmonize_organisme_display("MINISTERE DE L INTERIEUR") == "MINISTERE DE L'INTERIEUR"


def test_tribunal_trailing_dot():
    assert harmonize_organisme_display("TRIBUNAL JUDICIAIRE.") == "TRIBUNAL JUDICIAIRE"


def test_bdf_alias():
    assert harmonize_organisme_display("BDF BANQUE DE FRANCE") == "BANQUE DE FRANCE"


def test_extract_applies_harmonize():
    r = extract_site_organisme("AP HP HOPITAL TENON")
    assert r.nom.startswith("AP-HP")
    assert organisme_key(r.nom) == organisme_key("AP-HP HOPITAL TENON")
    assert extract_site_organisme("AP-HP - HOPITAL TENON").nom == r.nom
