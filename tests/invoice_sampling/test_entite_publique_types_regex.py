"""Vérifie la classification sur le corpus parquet et des cas critiques."""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from invoice_sampling.entite_publique_types import (
    ENTITE_PUBLIQUE_TYPE_PATTERNS,
    _classify_label,
    _normalize_for_type,
    classify_entite_publique_type,
)
from invoice_sampling.site_org import extract_site_organisme


def test_patterns_compile_and_classify_corpus():
    path = Path("report/analyze_entite_publique/factures_entite_publique.parquet")
    if not path.is_file():
        return
    df = pd.read_parquet(path, columns=["entite_publique_site", "entite_publique_type"])
    sites = df["entite_publique_site"].astype(str).str.strip()
    sites = sites[sites.ne("") & sites.ne("nan")].unique()
    for raw in sites:
        ext = extract_site_organisme(raw)
        if ext.kind != "organisme":
            continue
        label = _normalize_for_type(ext.nom)
        if not label:
            continue
        code = _classify_label(label)
        if code:
            assert code in ENTITE_PUBLIQUE_TYPE_PATTERNS


def test_pipeline_samples():
    samples = [
        ("GENDARMERIE NATIONALE", "MINISTERE_INTERIEUR"),
        ("DIRECTION DE LA POLICE JUDICIAIRE", "MINISTERE_INTERIEUR"),
        ("TRIBUNAL JUDICIAIRE DE LYON", "MINISTERE_JUSTICE"),
        ("CNRS", "OPERATEUR"),
        ("RECTORAT DE LYON", "MINISTERE_EDUCATION"),
        ("UGAP - MAIRIE DE LYON", "MAIRIE"),
        ("MINISTERE DE LA DEFENSE DIRISI", "MINISTERE_ARMEE"),
        ("MEAE MINISTERE DE L EUROPE", "MINISTERE_AFF_ETR"),
    ]
    for site, expected in samples:
        assert classify_entite_publique_type(site) == expected
