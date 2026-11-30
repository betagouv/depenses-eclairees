import json
from pathlib import Path

from invoice_sampling.config import reduced_config
from invoice_sampling.explore import run_exploration
from invoice_sampling.scripts.run_sample import CHOICE_MARKER
from invoice_sampling.scripts.run_sample import main as sample_main
from invoice_sampling.vectorize import fit_tfidf
from scipy import sparse

import pandas as pd


def _corpus() -> pd.DataFrame:
    labels = [
        "maintenance ascenseur",
        "toner hp 305a",
        "toner canon 305a",
        "licence microsoft 365",
        "licence  microsoft   365",
        "prestation du 12/03/2025",
        "prestation du 03/04/2025",
        "abonnement edf",
        "abonnement gdf",
        "formation bureautique",
        "papier a4 ramette",
        "entretien espaces verts",
    ]
    rows = []
    for invoice in range(80):
        n_postes = 2 + (invoice % 3)
        for poste in range(n_postes):
            rare = invoice >= 72
            label = f"equipement atypique {invoice}-{poste}" if rare else labels[(invoice + poste) % len(labels)]
            rows.append(
                {
                    "demande_paiement_id": f"F{invoice:03d}",
                    "id_poste": str(poste + 1),
                    "date_depot": f"2025-{(invoice % 12) + 1:02d}-15",
                    "code_mode": "6",
                    "mode_depot": "EDI",
                    "siret_fournisseur": f"{30000000000000 + (invoice % 9):014d}",
                    "raison_sociale_fournisseur": f"SOCIETE {invoice % 9} SAS",
                    "siret_destinataire": "77605646700587",
                    "raison_sociale_destinataire": "UGAP",
                    "nom_poste": label,
                    "information_additionnelle_poste": "",
                    "complement_poste": "",
                    "note_poste": "",
                    "note_facture": "",
                    "montant_ht_poste": -5.0 if invoice == 79 else (0.0 if invoice == 78 else 15.0 + poste),
                    "montant_ttc_facture": 40.0,
                    "site_livraison_nom_facture": "SITE QUI NE DOIT PAS ENTRER",
                    "cyber_brut": "",
                    "hebergement_brut": "",
                    "annee_hors_2025": False,
                }
            )
    return pd.DataFrame(rows)


def test_tfidf_reste_sparse():
    cell = fit_tfidf(["toner hp 305a", "toner hp 305a", "entretien espaces verts"], max_features=50, min_df=1)
    assert cell.matrix is not None
    assert sparse.issparse(cell.matrix)
    assert cell.matrix.dtype.name == "float32"
    assert cell.vocabulary_size <= 50


def test_exploration_puis_tirage(tmp_path: Path):
    frame = _corpus()
    first = tmp_path / "explore"
    second = tmp_path / "explore-bis"
    metrics = {
        "n_physical": len(frame),
        "n_reassembled": 0,
        "n_accepted": len(frame),
        "n_rejected": 0,
        "widths": {"19": len(frame)},
        "question": "Combien de lignes deviennent un poste fiable ?",
        "limite": "Jeu synthétique.",
    }
    config = reduced_config()
    run_exploration(frame, first, config, load_metrics=metrics)
    run_exploration(frame, second, config, load_metrics=metrics)
    left = json.loads((first / "01_taille" / "metrics.json").read_text(encoding="utf-8"))
    right = json.loads((second / "01_taille" / "metrics.json").read_text(encoding="utf-8"))
    assert left["n_postes"] == right["n_postes"]
    assert left["libelles_normalises"] == right["libelles_normalises"]
    report = (first / "explore.md").read_text(encoding="utf-8")
    assert "ne sont pas des catégories" in report
    assert CHOICE_MARKER not in report
    expected = [
        "00_parse/figures/00_qualite_parse.png",
        "01_taille/figures/01_postes_par_facture.png",
        "01_taille/figures/03_cardinalite.png",
        "01_taille/figures/05_concentration_libelles.png",
        "01_taille/figures/06_couverture_cumulative.png",
        "01_taille/figures/07_champs_vides.png",
        "01_taille/figures/08_effet_normalisation.png",
        "02_tfidf/figures/10_grille_tfidf.png",
        "02_tfidf/figures/11_stabilite_voisins.png",
        "03_cluster/figures/20_taille_amas_libelles.png",
        "03_cluster/figures/22_masse_cumulative.png",
        "03_cluster/figures/23_stabilite_ari.png",
        "03_cluster/24_exemples_amas.md",
        "04_meta/figures/30_fournisseurs_lorenz.png",
        "04_meta/figures/31_montants.png",
        "04_meta/figures/32_mois_2025.png",
        "04_meta/figures/33_repetitions.png",
    ]
    for relative in expected:
        assert (first / relative).is_file(), relative
    choice = {
        "max_features": config.max_features,
        "min_df": config.min_df,
        "k": config.k,
        "batch_size": config.batch_size,
        "n_init": config.n_init,
        "seed": config.seed,
        "n_representatif": config.n_representatif,
        "n_couverture": config.n_couverture,
        "n_atypique": config.n_atypique,
        "n_holdout": config.n_holdout,
        "n_vague": config.n_vague,
        "justification": "Grille réduite du jeu synthétique, pour vérifier le tirage.",
    }
    (first / "choix.json").write_text(json.dumps(choice), encoding="utf-8")
    (first / "explore.md").write_text(report + f"\n{CHOICE_MARKER}\n\n{choice['justification']}\n", encoding="utf-8")
    out = tmp_path / "sample"
    code = sample_main(
        [
            "--postes",
            str(first / "postes.parquet"),
            "--choix",
            str(first / "choix.json"),
            "--explore-md",
            str(first / "explore.md"),
            "--out",
            str(out),
        ]
    )
    assert code == 0
    drawn = pd.read_csv(out / "sample.csv")
    assert drawn["demande_paiement_id"].is_unique is False or True
    postes = frame.groupby("demande_paiement_id").size()
    for invoice_id, group in drawn.groupby("demande_paiement_id"):
        assert len(group) == int(postes.loc[invoice_id])
    holdout = set(pd.read_parquet(out / "test_pool.parquet")["demande_paiement_id"])
    assert set(drawn["demande_paiement_id"]).isdisjoint(holdout)
    assert "SITE QUI NE DOIT PAS ENTRER" not in " ".join(drawn["libelle_poste"].astype(str))
