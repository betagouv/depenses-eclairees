from invoice_sampling.config import SampleConfig
from invoice_sampling.sample import CANAL_REPRESENTATIF, build_sample, channel_counts

import pandas as pd


def _frame() -> pd.DataFrame:
    rows = []
    labels = [f"prestation {index:02d}" for index in range(12)]
    for invoice in range(40):
        for poste in range(2):
            label = labels[(invoice + poste) % len(labels)]
            rare = invoice >= 34
            rows.append(
                {
                    "demande_paiement_id": f"F{invoice:03d}",
                    "id_poste": str(poste + 1),
                    "libelle_poste": label if not rare else f"cas rare {invoice} {poste}",
                    "libelle_norm": label if not rare else f"cas rare {invoice} {poste}",
                    "libelle_tfidf": label if not rare else f"cas rare {invoice} {poste}",
                    "freq_postes": 1 if rare else 8,
                    "freq_factures": 1 if rare else 4,
                    "cluster_id": invoice % 3,
                    "distance": 5.0 if rare else 0.2,
                    "trop_court": False,
                    "vide": False,
                    "vectorisable": True,
                    "montant_ht_poste": 5000.0 if rare else 10.0 + poste,
                    "montant_ttc_facture": 20.0,
                    "siret_fournisseur": f"{10000000000000 + (invoice % 7):014d}",
                    "raison_sociale_fournisseur": f"FOURNISSEUR {invoice % 7}",
                    "siret_destinataire": "77605646700587",
                    "raison_sociale_destinataire": "UGAP",
                    "date_depot": f"2025-{(invoice % 12) + 1:02d}-01",
                    "site_livraison_nom_facture": "SITE",
                    "mode_depot": "EDI",
                    "code_mode": "6",
                    "cyber_brut": "",
                    "hebergement_brut": "",
                }
            )
    return pd.DataFrame(rows)


def test_couverture_complete_le_quota_quand_les_amas_sont_deja_touches():
    rows = []
    for invoice in range(30):
        rows.append(
            {
                "demande_paiement_id": f"F{invoice:03d}",
                "id_poste": "1",
                "libelle_poste": f"libelle {invoice}",
                "libelle_norm": f"libelle {invoice}",
                "libelle_tfidf": f"libelle {invoice}",
                "freq_postes": 1,
                "freq_factures": 1,
                "cluster_id": 0,
                "distance": 0.1,
                "trop_court": False,
                "vide": False,
                "vectorisable": True,
                "montant_ht_poste": 10.0,
                "montant_ttc_facture": 12.0,
                "siret_fournisseur": "34305956400959",
                "raison_sociale_fournisseur": "SFR",
                "siret_destinataire": "77605646700587",
                "raison_sociale_destinataire": "UGAP",
                "date_depot": "2025-01-01",
                "site_livraison_nom_facture": "",
                "mode_depot": "EDI",
                "code_mode": "6",
                "cyber_brut": "",
                "hebergement_brut": "",
            }
        )
    config = SampleConfig(n_representatif=4, n_couverture=8, n_atypique=0, n_holdout=2, seed=1, holdout_seed=2)
    export, _holdout, _chosen = build_sample(pd.DataFrame(rows), config)
    assert channel_counts(export)["couverture"] == 8


def test_tirage_factures_entieres_et_reproductible():
    config = SampleConfig(
        n_representatif=6,
        n_couverture=4,
        n_atypique=3,
        n_holdout=5,
        n_vague=4,
        seed=7,
        holdout_seed=11,
    )
    frame = _frame()
    export_a, holdout_a, _ = build_sample(frame, config)
    export_b, holdout_b, _ = build_sample(frame, config)
    assert export_a["demande_paiement_id"].tolist() == export_b["demande_paiement_id"].tolist()
    assert set(holdout_a["demande_paiement_id"]) == set(holdout_b["demande_paiement_id"])
    selected = set(export_a["demande_paiement_id"])
    assert selected.isdisjoint(set(holdout_a["demande_paiement_id"]))
    assert export_a.groupby(["demande_paiement_id", "canal"]).ngroups == export_a["demande_paiement_id"].nunique()
    for invoice_id, group in export_a.groupby("demande_paiement_id"):
        expected = frame.loc[frame["demande_paiement_id"] == invoice_id, "id_poste"]
        assert set(group["id_poste"]) == set(expected)
    counts = channel_counts(export_a)
    assert sum(counts.values()) == export_a["demande_paiement_id"].nunique()
    assert counts[CANAL_REPRESENTATIF] == 6
    proba = export_a.loc[export_a["canal"] == CANAL_REPRESENTATIF, "probabilite_selection"].dropna().unique()
    assert len(proba) == 1
    autres = export_a.loc[export_a["canal"] != CANAL_REPRESENTATIF, "probabilite_selection"]
    assert autres.isna().all()
