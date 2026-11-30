from invoice_sampling.entite_publique import entite_publique_from_row
from invoice_sampling.entite_publique_types import (
    _normalize_for_type,
    classify_entite_publique_type,
    coerce_entite_publique_type,
)


def test_type_mairie_et_ecole():
    assert classify_entite_publique_type("MAIRIE") == "MAIRIE"
    assert classify_entite_publique_type("ECOLE MATERNELLE") == "ECOLE"
    assert classify_entite_publique_type("UGAP - MAIRIE DE LYON") == "MAIRIE"
    assert classify_entite_publique_type("LYCEE LOUIS LE GRAND") == "LYCEE"


def test_normalisation_sans_tirets():
    assert _normalize_for_type("AP-HP") == "aphp"
    assert classify_entite_publique_type("AP-HP LARIBOISIERE") == "CENTRE_HOSPITALIER"


def test_dgac_port_aeroport():
    assert classify_entite_publique_type("DGAC") == "MINISTERE_ECOLOGIE"
    assert (
        classify_entite_publique_type("DIRECTION GENERALE DE L'AVIATION CI")
        == "MINISTERE_ECOLOGIE"
    )
    assert classify_entite_publique_type("AEROPORT DE LYON") == "AEROPORT"
    assert classify_entite_publique_type("PORT DE MARSEILLE") == "PORT"


def test_type_ministere_et_justice():
    assert classify_entite_publique_type("MINISTERE DE LA JUSTICE") == "MINISTERE_JUSTICE"
    assert classify_entite_publique_type("MINISTERE DE L INTERIEUR") == "MINISTERE_INTERIEUR"
    assert classify_entite_publique_type("TRIBUNAL JUDICIAIRE DE LYON") == "MINISTERE_JUSTICE"
    assert classify_entite_publique_type("UNIVERSITE PARIS VIII") == "UNIVERSITE"
    assert classify_entite_publique_type("VILLE DE MARSEILLE") == "VILLE"


def test_commune_ap_hp_conseil_dep():
    assert classify_entite_publique_type("COMMUNE DE WOIPPY") == "COMMUNE"
    assert classify_entite_publique_type("AP-HP LARIBOISIERE") == "CENTRE_HOSPITALIER"
    assert classify_entite_publique_type("CH BISCHWILLER") == "CENTRE_HOSPITALIER"
    assert classify_entite_publique_type("LES HOPITAUX DE CHARTRES") == "CENTRE_HOSPITALIER"
    assert classify_entite_publique_type("CONSEIL DEP DES ALPES MARITIME") == "CONSEIL_DEPARTEMENTAL"
    assert classify_entite_publique_type("CD78 DGAS") == "CONSEIL_DEPARTEMENTAL"
    assert classify_entite_publique_type("DEPARTEMENT CHARENTE MARITIME") == "CONSEIL_DEPARTEMENTAL"
    assert classify_entite_publique_type("DIPN77 SDAN") == "MINISTERE_INTERIEUR"
    assert classify_entite_publique_type("SKEMA BUSINESS SCHOOL") == "UNIVERSITE"
    assert classify_entite_publique_type("Dp1") == "UGAP"


def test_types_fusionnes_et_corrections():
    assert classify_entite_publique_type("GENDARMERIE NATIONALE") == "MINISTERE_INTERIEUR"
    assert classify_entite_publique_type("DIRECTION DE LA POLICE JUDICIAIRE") == "MINISTERE_INTERIEUR"
    assert classify_entite_publique_type("RECTORAT DE LYON") == "MINISTERE_EDUCATION"
    assert classify_entite_publique_type("CNRS") == "OPERATEUR"
    assert classify_entite_publique_type("DGA DPAP DIRECTION MINISTERE") == "MINISTERE_ARMEE"
    assert classify_entite_publique_type("MEAE MINISTERE DE L EUROPE") == "MINISTERE_AFF_ETR"
    assert classify_entite_publique_type("MINISTERE TRANSITION ECOLOG SOLIDAIRE") == "MINISTERE_ECOLOGIE"
    assert classify_entite_publique_type("EFS ETAB FRANCAIS DU SANG") == "OPERATEUR"
    assert classify_entite_publique_type("ETABLISSEMENT FRANCAIS DU SANG") == "OPERATEUR"
    assert classify_entite_publique_type("DSN AP HP SITE CAMPUS CS") == "CENTRE_HOSPITALIER"
    assert (
        classify_entite_publique_type("CONSEIL DEPARTEMENTAL DES VOSGES DAP ASSEMBLEE AUDIOVISUEL")
        == "CONSEIL_DEPARTEMENTAL"
    )
    assert classify_entite_publique_type("MUSEE DU LOUVRE") == "PATRIMOINE"
    assert classify_entite_publique_type("SCE PATRIMOINE") == "PATRIMOINE"
    assert classify_entite_publique_type("MINISTERE DES OUTRE MER") == "MINISTERE_INTERIEUR"
    assert coerce_entite_publique_type("AGENCE_ETAT") == "OPERATEUR"
    assert coerce_entite_publique_type("POLICE") == "MINISTERE_INTERIEUR"
    assert coerce_entite_publique_type("DGAC") == "MINISTERE_ECOLOGIE"
    assert coerce_entite_publique_type("MUSEE") == "PATRIMOINE"
    assert coerce_entite_publique_type("SERVICE_MUNICIPAL") == ""
    assert coerce_entite_publique_type("LOGISTIQUE") == "UGAP"


def test_reaffectation_sans_type():
    assert classify_entite_publique_type("INRAE") == "OPERATEUR"
    assert classify_entite_publique_type("ACOSS") == "SECURITE_SOCIALE"
    assert classify_entite_publique_type("EPNAK") == "INSERTION"
    assert classify_entite_publique_type("EPIDE") == "INSERTION"
    assert classify_entite_publique_type("ASSO HOSPITALIERE DE BRETAGNE") == "CENTRE_HOSPITALIER"
    assert classify_entite_publique_type("CENTRE D INCENDIE ET DE SECOUR") == "SDIS"
    assert classify_entite_publique_type("SCP CANAL DE PROVENCE") == "OPERATEUR"
    assert classify_entite_publique_type("EHESP ECOLE DES HAUTES ETUDES") == "FORMATION"
    assert classify_entite_publique_type("VETAGRO SUP") == "UNIVERSITE"
    assert classify_entite_publique_type("MIN ECONOMIE ET FINANCES") == "MINISTERE_FINANCES"
    assert classify_entite_publique_type("SGDSN SECRET GAL DEFENSE ET") == "MINISTERE_ARMEE"
    assert classify_entite_publique_type("CHAMBRE METIERS ARTISANAT") == "CCI"
    assert classify_entite_publique_type("OPAC DE L OISE") == "OPH"
    assert classify_entite_publique_type("GD PORT FLUVIO MARITIME DE L AXE") == "PORT"
    assert classify_entite_publique_type("BUSINESS FRANCE") == "OPERATEUR"
    assert classify_entite_publique_type("IRD") == "OPERATEUR"
    assert classify_entite_publique_type("IMPRIMERIE NATIONALE") == "MINISTERE_CULTURE"
    assert classify_entite_publique_type("CANSSM FILIERIS") == "CENTRE_HOSPITALIER"


def test_ugap_fallback_generique():
    assert classify_entite_publique_type("SCC CENTRE TECHNIQUE ET LOGISTIQUE") == "UGAP"
    assert classify_entite_publique_type("SCC PLATEFORME TECHNIQUE ET LOGI") == "UGAP"
    assert classify_entite_publique_type("MAGASIN CENTRAL") == "UGAP"
    assert classify_entite_publique_type("CITE ADMINISTRATIVE") == "CONSEIL_DEPARTEMENTAL"
    assert classify_entite_publique_type("CENTRE TECHNIQUE MUNICIPAL") == "COMMUNE"
    assert classify_entite_publique_type("UGAP - MAIRIE DE LYON") == "MAIRIE"
    assert classify_entite_publique_type("VILLE DE LYON - DIRECTION COMMANDE") == "VILLE"


def test_nouveaux_motifs_classification_lot2():
    assert classify_entite_publique_type("DSAF") == "MINISTERE_FINANCES"
    assert classify_entite_publique_type("MINEFE DPAEP AIFE") == "MINISTERE_FINANCES"
    assert classify_entite_publique_type("SCN TRACFIN") == "MINISTERE_FINANCES"
    assert classify_entite_publique_type("CTI STRASBOURG") == "SECURITE_SOCIALE"
    assert classify_entite_publique_type("CNAF SITE SOFIA") == "CAF"
    assert classify_entite_publique_type("CNAV") == "RETRAITE"
    assert classify_entite_publique_type("RADIO FRANCE") == "MINISTERE_CULTURE"
    assert classify_entite_publique_type("MINISTERES SOCIAUX DNUM") == "MINISTERE"
    assert classify_entite_publique_type("HIGHLINE DNUM") == "MINISTERE"  # troncature DINUM
    assert classify_entite_publique_type("ANTS") == "OPERATEUR"
    assert classify_entite_publique_type("IGN") == "OPERATEUR"
    assert classify_entite_publique_type("INPI") == "OPERATEUR"
    assert classify_entite_publique_type("ATLAS SOUTENIR LES COMPETENCES") == "MINISTERE_TRAVAIL"
    assert classify_entite_publique_type("CONSEIL D'ETAT CNDA") == "ASSEMBLEE"
    assert classify_entite_publique_type("MINISTERE DE JUSTICE / M3") == "MINISTERE_JUSTICE"
    assert classify_entite_publique_type("SECRETARIAT GAL MINISTERE EDUC NAT") == "MINISTERE_EDUCATION"
    assert classify_entite_publique_type("LA POSTE BRUNOY") == "CAISSE_DEPOTS"
    assert classify_entite_publique_type("GIP MIPIH") == "CENTRE_HOSPITALIER"
    assert classify_entite_publique_type("CHU CLINIQUE CARDIO") == "CENTRE_HOSPITALIER"
    assert classify_entite_publique_type("CLINIQUE BOVINE") == ""
    assert classify_entite_publique_type("ISAE COMPTE") == "UNIVERSITE"
    assert classify_entite_publique_type("DIRECTION GENERALE AVIATION CIVI") == "MINISTERE_ECOLOGIE"
    assert classify_entite_publique_type("MINISTERE DE LA TRANSITION ECOLO") == "MINISTERE_ECOLOGIE"
    assert classify_entite_publique_type("MTE MINISTERE TRANSITION ECOLOGI") == "MINISTERE_ECOLOGIE"
    assert classify_entite_publique_type("ILE DE FRANCE MOBILITE") == "TRANSPORT"
    assert classify_entite_publique_type("PERISCOLAIRE WIMPFELING") == "ECOLE"
    assert classify_entite_publique_type("ECONOMAT DES ARMEES") == "MINISTERE_ARMEE"


def test_champs_tel_quel():
    fields = entite_publique_from_row(
        site_livraison_nom_facture="MAIRIE",
        site_livraison_code_postal="50700",
        site_livraison_commune="VALOGNES",
        site_livraison_pays="FR",
    )
    assert fields["entite_publique_site"] == "MAIRIE"
    assert fields["entite_publique_type"] == "MAIRIE"
    assert fields["entite_publique_code_postal"] == "50700"
    assert fields["entite_publique_commune"] == "VALOGNES"
    assert fields["entite_publique_pays"] == "FR"
