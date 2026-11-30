"""Pistes cybersécurité par dataset : texte prestation (nom + complément) uniquement."""

from __future__ import annotations

import math
import re
from collections import Counter
from pathlib import Path
from typing import Any

import pandas as pd

from invoice_sampling.config import write_json
from invoice_sampling.cyber_compare import confusion_markdown, run_cyber_compare
from invoice_sampling.explore import _keep_token
from invoice_sampling.text import normalize_dedup, normalize_tfidf

PRESTA_FIELDS = ("nom_poste", "complement_poste")

_MISSING = {"", "nan", "none", "null", "<na>"}

# Motifs sur libelle_presta_tfidf (sans note_facture : pas de « alerte cyber securite »).
_CYBER_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("anti_ddos", re.compile(r"\b(?:anti[\s-]?ddos|ddos)\b")),
    ("firewall_utm_waf", re.compile(r"\b(?:utm|firewall|waf)\b")),
    ("antivirus_antimalware", re.compile(r"\b(?:antivirus|antimalware)\b")),
    ("edr_xdr_mdr", re.compile(r"\b(?:edr|xdr|mdr)\b")),
    ("siem", re.compile(r"\bsiem\b")),
    ("pentest_intrusion", re.compile(r"\b(?:pentest|intrusion|red[\s-]?team)\b")),
    ("soc_cert", re.compile(r"\b(?:cert\b|csirt\b|soc\b)")),
    ("iam_mfa_pki", re.compile(r"\b(?:iam|mfa|pki|sso)\b")),
    ("chiffrement_crypto", re.compile(r"\b(?:chiffrement|cryptograph|vpn[\s-]?ipsec)\b")),
    ("audit_securite", re.compile(r"\baudit[\s-]?securit\w*\b")),
    ("cyber_securite", re.compile(r"\bcyber[\s-]?securit\w*\b|\bsecurit\w*[\s-]?informat\w*\b")),
    ("editeur_secu", re.compile(
        r"\b(?:trellix|fortinet|palo[\s-]?alto|checkpoint|crowdstrike|sentinel|"
        r"zscaler|proofpoint|mimecast|akamai|cloudflare|qualys|tenable|rapid7|"
        r"sophos|kaspersky|symantec|mcafee|bitdefender|eset)\b"
    )),
    ("hebergement_securise", re.compile(r"\b(?:dedie[\s-]?securise|mode[\s-]?dedie[\s-]?securise)\b")),
    ("catalogue_cds", re.compile(r"\bdepuis[\s-]?cds\b|\bcds[\s-]?mode\b")),
    ("securisation_lien", re.compile(r"\bsecurisation[\s-]?(?:niveau|regle|regles)\b")),
)

# Produits / activités cyber explicites (hors télécom « sécurisation de lien » et catalogue CDS).
_STRICT_MOTIFS = frozenset(
    {
        "anti_ddos",
        "firewall_utm_waf",
        "antivirus_antimalware",
        "edr_xdr_mdr",
        "siem",
        "pentest_intrusion",
        "soc_cert",
        "iam_mfa_pki",
        "chiffrement_crypto",
        "audit_securite",
        "cyber_securite",
        "editeur_secu",
    }
)

# Tokens à remonter comme voisins / lexique (hors stopwords).
_CYBER_LEXICON = frozenset(
    {
        "ddos",
        "firewall",
        "utm",
        "waf",
        "antivirus",
        "antimalware",
        "edr",
        "xdr",
        "mdr",
        "siem",
        "pentest",
        "intrusion",
        "soc",
        "cert",
        "iam",
        "mfa",
        "pki",
        "audit",
        "cyber",
        "securite",
        "securisation",
        "securise",
        "chiffrement",
        "vpn",
        "proxy",
        "filtrage",
        "malware",
        "ransomware",
        "phishing",
        "hardening",
        "conformite",
        "iso27001",
        "anssi",
        "trellix",
        "fortinet",
        "palo",
        "checkpoint",
        "crowdstrike",
        "sentinel",
        "zscaler",
        "proofpoint",
        "mimecast",
        "akamai",
        "cloudflare",
        "qualys",
        "tenable",
        "rapid7",
        "sophos",
        "kaspersky",
        "symantec",
        "mcafee",
        "bitdefender",
        "eset",
        "cds",
        "criticite",
        "dedie",
        "veille",
        "nettoyage",
        "flux",
        "essentiel",
        "pack",
        "http",
        "antispam",
        "antiphishing",
        "defender",
        "nessus",
        "burp",
    }
)


def _piece(value: Any) -> str:
    if value is None:
        return ""
    text = str(value).strip()
    if text.lower() in _MISSING:
        return ""
    return text


def fuse_presta(row: pd.Series | dict[str, Any]) -> str:
    """Libellé prestation : nom + complément (pas de note facture)."""
    if isinstance(row, pd.Series):
        row = row.to_dict()
    parts = [_piece(row.get(field)) for field in PRESTA_FIELDS]
    return " | ".join(part for part in parts if part)


def cyber_motifs(text: str) -> list[str]:
    if not text:
        return []
    return [name for name, pattern in _CYBER_PATTERNS if pattern.search(text)]


def _is_strict_motif(motifs: str) -> bool:
    return bool(_STRICT_MOTIFS.intersection(m for m in motifs.split("|") if m))


def _token_stats(texts: pd.Series) -> tuple[int, int, Counter[str], Counter[str]]:
    counts = texts.fillna("").astype(str).value_counts()
    n_postes = int(counts.sum())
    n_labels = int(counts.index[counts.index != ""].size)
    postes: Counter[str] = Counter()
    labels: Counter[str] = Counter()
    for text, n in counts.items():
        if not text:
            continue
        for token in set(text.split()):
            if not _keep_token(token):
                continue
            postes[token] += int(n)
            labels[token] += 1
    return n_postes, n_labels, postes, labels


def _idf(n_labels: int, n_token_labels: int) -> float:
    if not n_labels:
        return 0.0
    return math.log((n_labels + 1) / (n_token_labels + 1)) + 1


def run_cyber_analysis(frame: pd.DataFrame, out_dir: Path, *, min_token_postes: int = 20) -> dict[str, Any]:
    """Écrit 05_cyber/ et un sommaire markdown dans le dossier dataset."""
    out_dir = Path(out_dir)
    cyber_dir = out_dir / "05_cyber"
    cyber_dir.mkdir(parents=True, exist_ok=True)

    work = frame.copy()
    work["libelle_presta"] = work.apply(fuse_presta, axis=1)
    work["libelle_presta_norm"] = work["libelle_presta"].map(normalize_dedup)
    work["libelle_presta_tfidf"] = work["libelle_presta"].map(normalize_tfidf)
    work["cyber_motifs"] = work["libelle_presta_tfidf"].map(lambda text: "|".join(cyber_motifs(text)))
    work["cyber_match"] = work["cyber_motifs"].astype(str).ne("")
    work["cyber_strict"] = work["cyber_motifs"].map(_is_strict_motif)

    montant = pd.to_numeric(work.get("montant_ht_poste"), errors="coerce")
    work["_montant"] = montant
    work["_montant_cyber"] = montant.where(work["cyber_match"])
    work["_montant_strict"] = montant.where(work["cyber_strict"])
    if "montant_ttc_facture" in work.columns:
        work["_montant_ttc"] = pd.to_numeric(work["montant_ttc_facture"], errors="coerce")
    else:
        work["_montant_ttc"] = float("nan")

    n_postes = int(len(work))
    n_factures = int(work["demande_paiement_id"].nunique())
    n_postes_cyber = int(work["cyber_match"].sum())
    n_factures_cyber = int(work.loc[work["cyber_match"], "demande_paiement_id"].nunique())
    n_postes_strict = int(work["cyber_strict"].sum())
    n_factures_strict = int(work.loc[work["cyber_strict"], "demande_paiement_id"].nunique())

    _, n_labels_total, postes, labels = _token_stats(work["libelle_presta_tfidf"])

    seed_texts = work.loc[work["cyber_match"], "libelle_presta_tfidf"]
    seed_postes: Counter[str] = Counter()
    for text in seed_texts:
        for token in set(text.split()):
            if _keep_token(token):
                seed_postes[token] += 1

    token_rows: list[dict[str, Any]] = []
    seen_tokens: set[str] = set()

    for token, count in seed_postes.most_common():
        if count < min_token_postes and token not in _CYBER_LEXICON:
            continue
        if token not in _CYBER_LEXICON and len(token) < 4:
            continue
        n_lbl = labels.get(token, 0)
        token_rows.append(
            {
                "token": token,
                "role": "voisin_seed",
                "n_postes": postes[token],
                "n_postes_seed": count,
                "n_libelles": n_lbl,
                "part_libelles": n_lbl / n_labels_total if n_labels_total else 0.0,
                "idf": _idf(n_labels_total, n_lbl),
            }
        )
        seen_tokens.add(token)

    for token in sorted(_CYBER_LEXICON):
        if token in seen_tokens or postes[token] < min_token_postes:
            continue
        n_lbl = labels[token]
        part = n_lbl / n_labels_total if n_labels_total else 0.0
        if part > 0.35:
            continue
        token_rows.append(
            {
                "token": token,
                "role": "lexique",
                "n_postes": postes[token],
                "n_postes_seed": seed_postes.get(token, 0),
                "n_libelles": n_lbl,
                "part_libelles": part,
                "idf": _idf(n_labels_total, n_lbl),
            }
        )
        seen_tokens.add(token)

    token_rows.sort(key=lambda row: (-row["idf"], -row["n_postes"], row["token"]))
    tokens_table = pd.DataFrame(token_rows)
    if not tokens_table.empty:
        tokens_table.insert(0, "rang", range(1, len(tokens_table) + 1))
    tokens_table.to_csv(cyber_dir / "cyber_tokens.csv", index=False)

    libelles = (
        work.loc[work["cyber_match"]]
        .groupby("libelle_presta_norm", dropna=False)
        .agg(
            libelle_presta=("libelle_presta", "first"),
            n_postes=("demande_paiement_id", "size"),
            n_factures=("demande_paiement_id", "nunique"),
            montant_ht=("_montant", "sum"),
            motifs=("cyber_motifs", lambda values: "|".join(sorted(set(v for v in values if v)))),
        )
        .reset_index()
        .sort_values(["n_postes", "n_factures"], ascending=[False, False])
    )
    libelles.insert(0, "rang", range(1, len(libelles) + 1))
    libelles.to_csv(cyber_dir / "cyber_libelles.csv", index=False)

    libelles_strict = (
        work.loc[work["cyber_strict"]]
        .groupby("libelle_presta_norm", dropna=False)
        .agg(
            libelle_presta=("libelle_presta", "first"),
            n_postes=("demande_paiement_id", "size"),
            n_factures=("demande_paiement_id", "nunique"),
            montant_ht=("_montant", "sum"),
            motifs=("cyber_motifs", lambda values: "|".join(sorted(set(v for v in values if v)))),
        )
        .reset_index()
        .sort_values(["n_postes", "n_factures"], ascending=[False, False])
    )
    libelles_strict.insert(0, "rang", range(1, len(libelles_strict) + 1))
    libelles_strict.to_csv(cyber_dir / "cyber_libelles_strict.csv", index=False)

    def _merge_motifs(values: pd.Series) -> str:
        merged = {m for v in values for m in str(v).split("|") if m}
        return "|".join(sorted(merged))

    factures = (
        work.groupby("demande_paiement_id", dropna=False)
        .agg(
            siret_fournisseur=("siret_fournisseur", "first"),
            raison_sociale_fournisseur=("raison_sociale_fournisseur", "first"),
            n_postes=("demande_paiement_id", "size"),
            n_postes_cyber=("cyber_match", "sum"),
            montant_ht_facture=("_montant", "sum"),
            montant_ht_cyber=("_montant_cyber", "sum"),
            montant_ttc_facture=("_montant_ttc", "max"),
            motifs=("cyber_motifs", _merge_motifs),
            exemple_libelle=("libelle_presta", "first"),
        )
        .reset_index()
    )
    factures = factures.loc[factures["n_postes_cyber"] > 0].copy()
    factures["part_postes_cyber"] = factures["n_postes_cyber"] / factures["n_postes"]
    factures["part_montant_ht_cyber"] = factures["montant_ht_cyber"] / factures["montant_ht_facture"].replace(0, pd.NA)
    factures = factures.sort_values(["montant_ht_cyber", "n_postes_cyber"], ascending=[False, False])
    factures.insert(0, "rang", range(1, len(factures) + 1))
    factures.to_csv(cyber_dir / "cyber_factures.csv", index=False)

    invoice_totals = work.groupby("demande_paiement_id", dropna=False).agg(
        n_postes=("demande_paiement_id", "size"),
        montant_ht_facture=("_montant", "sum"),
        montant_ttc_facture=("_montant_ttc", "max"),
    )
    factures_strict = (
        work.loc[work["cyber_strict"]]
        .groupby("demande_paiement_id", dropna=False)
        .agg(
            siret_fournisseur=("siret_fournisseur", "first"),
            raison_sociale_fournisseur=("raison_sociale_fournisseur", "first"),
            n_postes_cyber=("cyber_strict", "sum"),
            montant_ht_cyber=("_montant_strict", "sum"),
            motifs=("cyber_motifs", _merge_motifs),
            exemple_libelle=("libelle_presta", "first"),
        )
        .reset_index()
        .merge(invoice_totals, on="demande_paiement_id", how="left")
    )
    factures_strict["part_postes_cyber"] = factures_strict["n_postes_cyber"] / factures_strict["n_postes"]
    factures_strict["part_montant_ht_cyber"] = (
        factures_strict["montant_ht_cyber"] / factures_strict["montant_ht_facture"].replace(0, pd.NA)
    )
    factures_strict = factures_strict.sort_values(["montant_ht_cyber", "n_postes_cyber"], ascending=[False, False])
    factures_strict.insert(0, "rang", range(1, len(factures_strict) + 1))
    factures_strict.to_csv(cyber_dir / "cyber_factures_strict.csv", index=False)

    by_motif: dict[str, int] = {}
    by_motif_montant: dict[str, float] = {}
    cyber_rows = work.loc[work["cyber_match"], ["cyber_motifs", "_montant"]]
    for motifs, amount in cyber_rows.itertuples(index=False, name=None):
        value = float(amount) if pd.notna(amount) else 0.0
        for motif in str(motifs).split("|"):
            if not motif:
                continue
            by_motif[motif] = by_motif.get(motif, 0) + 1
            by_motif_montant[motif] = by_motif_montant.get(motif, 0.0) + value

    montant_ht_cyber_total = float(work.loc[work["cyber_match"], "_montant"].sum(skipna=True))
    montant_ht_strict_total = float(work.loc[work["cyber_strict"], "_montant"].sum(skipna=True))
    n_postes_cyber_sans_montant = int(work.loc[work["cyber_match"], "_montant"].isna().sum())

    by_supplier = (
        work.loc[work["cyber_match"]]
        .groupby(["siret_fournisseur", "raison_sociale_fournisseur"], dropna=False)
        .agg(
            postes_cyber=("cyber_match", "sum"),
            factures=("demande_paiement_id", "nunique"),
            montant_ht_cyber=("_montant", "sum"),
        )
        .reset_index()
        .sort_values("montant_ht_cyber", ascending=False)
        .head(15)
    )

    metrics: dict[str, Any] = {
        "question": "Quelles factures et libellés prestation ressemblent à de la cybersécurité ?",
        "champs": list(PRESTA_FIELDS),
        "exclut_note_facture": True,
        "n_postes": n_postes,
        "n_factures": n_factures,
        "n_postes_match": n_postes_cyber,
        "n_factures_match": n_factures_cyber,
        "n_postes_strict": n_postes_strict,
        "n_factures_strict": n_factures_strict,
        "part_postes_match": n_postes_cyber / n_postes if n_postes else 0.0,
        "part_factures_match": n_factures_cyber / n_factures if n_factures else 0.0,
        "part_postes_strict": n_postes_strict / n_postes if n_postes else 0.0,
        "part_factures_strict": n_factures_strict / n_factures if n_factures else 0.0,
        "montant_ht_cyber_total": montant_ht_cyber_total,
        "montant_ht_cyber_strict_total": montant_ht_strict_total,
        "n_postes_cyber_sans_montant_ht": n_postes_cyber_sans_montant,
        "montant_ht_par_motif": by_motif_montant,
        "motifs": by_motif,
        "n_libelles_match": int(libelles.shape[0]),
        "n_tokens_exportes": int(tokens_table.shape[0]),
    }
    write_json(cyber_dir / "metrics.json", metrics)
    write_json(
        cyber_dir / "config.json",
        {
            "presta_fields": list(PRESTA_FIELDS),
            "min_token_postes": min_token_postes,
            "patterns": [name for name, _ in _CYBER_PATTERNS],
        },
    )

    lines = [
        "# Pistes cybersécurité",
        "",
        f"Texte analysé : **{' + '.join(PRESTA_FIELDS)}** (sans `note_facture`).",
        "",
        f"- Postes avec motif cyber (élargi) : **{n_postes_cyber}** / {n_postes} ({metrics['part_postes_match']:.2%})",
        f"- Postes strict (produit explicite) : **{n_postes_strict}** "
        f"({metrics['part_postes_strict']:.2%})",
        f"- Factures touchées (élargi / strict) : **{n_factures_cyber}** / **{n_factures_strict}**",
        f"- Libellés prestation distincts : **{metrics['n_libelles_match']}**",
        f"- Montant HT cyber (postes élargis) : **{montant_ht_cyber_total:,.2f} €**",
        f"- Montant HT cyber strict : **{montant_ht_strict_total:,.2f} €**",
    ]
    if n_postes_cyber_sans_montant:
        lines.append(f"- Postes cyber sans montant HT lisible : **{n_postes_cyber_sans_montant}**")
    lines.extend(
        [
            "",
            "## Motifs déclenchés (postes)",
            "",
            "Montants HT : somme des postes matchés (un poste multi-motifs compte une fois par motif).",
            "",
        ]
    )
    if by_motif:
        for name, count in sorted(by_motif.items(), key=lambda item: (-item[1], item[0])):
            amount = by_motif_montant.get(name, 0.0)
            lines.append(f"- `{name}` : {count} postes, {amount:,.2f} € HT")
    else:
        lines.append("- Aucun motif sur ce dataset.")
    lines.extend(["", "## Fournisseurs (postes cyber)", ""])
    if by_supplier.empty:
        lines.append("- Aucun.")
    else:
        for row in by_supplier.itertuples(index=False):
            lines.append(
                f"- {row.raison_sociale_fournisseur} ({row.siret_fournisseur}) : "
                f"{int(row.postes_cyber)} postes, {int(row.factures)} factures, "
                f"{float(row.montant_ht_cyber):,.2f} € HT cyber"
            )
    lines.extend(["", "## Tokens voisins / lexique", ""])
    if tokens_table.empty:
        lines.append("- Aucun token au-dessus du seuil.")
    else:
        preview = tokens_table.head(25)
        for row in preview.itertuples(index=False):
            lines.append(
                f"- `{row.token}` ({row.role}) : {int(row.n_postes)} postes, "
                f"idf={row.idf:.2f}, part libellés={row.part_libelles:.4f}"
            )
    lines.extend(
        [
            "",
            "## Fichiers",
            "",
            "- `05_cyber/cyber_factures.csv` — factures avec au moins un poste match (élargi)",
            "- `05_cyber/cyber_factures_strict.csv` — factures avec motif produit / activité explicite",
            "- `05_cyber/cyber_libelles.csv` — libellés prestation regroupés",
            "- `05_cyber/cyber_libelles_strict.csv` — libellés stricts uniquement",
            "- `05_cyber/cyber_tokens.csv` — tokens voisins des seeds et lexique cyber",
            "",
            "Les postes sans motif mais avec libellés rares restent à passer au LLM.",
        ]
    )
    compare = None
    if "id_poste" in work.columns:
        compare = run_cyber_compare(
            work[
                [
                    "demande_paiement_id",
                    "id_poste",
                    "cyber_match",
                    "cyber_strict",
                    "cyber_motifs",
                    "libelle_presta",
                ]
            ],
            out_dir,
        )
    if compare:
        metrics["llm_compare"] = {
            "n_postes_llm_cyber": compare["n_postes_llm_cyber"],
            "n_postes_llm_cyber_strict": compare["n_postes_llm_cyber_strict"],
            "n_postes_llm_cloud": compare["n_postes_llm_cloud"],
        }
        lines.extend(confusion_markdown(compare))

    (cyber_dir / "cyber_pistes.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    slug = out_dir.name
    (out_dir / f"{slug}_cyber_pistes.md").write_text("\n".join(lines) + "\n", encoding="utf-8")

    return metrics
