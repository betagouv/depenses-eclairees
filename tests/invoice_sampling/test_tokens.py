from pathlib import Path

from invoice_sampling.explore import write_top_tokens

import pandas as pd


def test_ecarte_nombres_et_lettres_seules(tmp_path: Path):
    frame = pd.DataFrame(
        {
            "libelle_tfidf": [
                "maintenance de la 2 a couleur",
                "maintenance de la 2 a nb",
                "zc5 loc",
            ]
        }
    )
    path = tmp_path / "tokens.csv"
    write_top_tokens(frame, path, min_occurrences=1)
    tokens = pd.read_csv(path)["token"].tolist()
    assert "2" not in tokens
    assert "a" not in tokens
    assert "de" not in tokens
    assert "la" not in tokens
    assert tokens[0] == "maintenance"
    assert "zc5" in tokens
    assert "nb" in tokens


def test_garde_les_tokens_d_au_moins_50_occurrences(tmp_path: Path):
    frame = pd.DataFrame({"libelle_tfidf": ["maintenance"] * 50 + ["rarete"] * 49})
    path = tmp_path / "tokens.csv"
    write_top_tokens(frame, path)
    tokens = pd.read_csv(path)["token"].tolist()
    assert tokens == ["maintenance"]
