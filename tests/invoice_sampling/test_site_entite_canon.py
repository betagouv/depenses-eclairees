from invoice_sampling.site_entite_canon import canonical_organisme_nom
from invoice_sampling.site_org import extract_site_organisme


def test_france_travail_variants():
    assert canonical_organisme_nom("FRANCE TRAVAIL DSI MONTREUIL") == "FRANCE TRAVAIL"
    assert canonical_organisme_nom("AGENCE FRANCE TRAVAIL AGENCE R DC PARIS") == "FRANCE TRAVAIL"
    assert canonical_organisme_nom("POLE EMPLOI - DIRECTION GENERALE") == "FRANCE TRAVAIL"
    assert canonical_organisme_nom("DT 75 FRANCE TRAVAIL 2E ETAGE - Nadia EL JARROUDI") == "FRANCE TRAVAIL"
    assert canonical_organisme_nom("DG POLE EMPLOI") == "FRANCE TRAVAIL"


def test_agirc_arrco_variants():
    assert canonical_organisme_nom("AGIRC-ARRCO JULES CESAR - COPI") == "AGIRC-ARRCO"
    assert canonical_organisme_nom("AGIRC ARRCO LYON - COPIEURS") == "AGIRC-ARRCO"


def test_extract_applies_canon():
    r = extract_site_organisme("FRANCE TRAVAIL DIR REG - Jean DUPONT")
    assert r.nom == "FRANCE TRAVAIL"


def test_ofb_and_ofii():
    assert canonical_organisme_nom("OFB_SD12") == "OFFICE FRANCAIS DE LA BIODIVERSITE"
    assert canonical_organisme_nom("AGENCE FRANCAISE BIODIVERSITE") == "OFFICE FRANCAIS DE LA BIODIVERSITE"
    assert canonical_organisme_nom("OFII OFFICE FRANCAIS DE L IMMIGRATION") == "OFII"
    assert canonical_organisme_nom("BUREAU ONF") == "OFFICE NATIONAL DES FORETS"


def test_national_agencies():
    assert canonical_organisme_nom("CNRS MOY1678_2 DSI") == "CNRS"
    assert canonical_organisme_nom("INRAP DIR INTER EST-SUD") == "INRAP"
    assert canonical_organisme_nom("MSA PROVENCE AZUR") == "MSA"
    assert canonical_organisme_nom("CAISSE REGIONALE MSA DE BOURGO") == "MSA"
    assert canonical_organisme_nom("CENTRE METEO DE REIMS") == "METEO FRANCE"
