"""Compare les libellés LLM (cyber, hebergement cloud) et la détection regex."""

from __future__ import annotations

import csv
import json
import math
from pathlib import Path
from typing import Any

import matplotlib

matplotlib.use("Agg", force=True)

import matplotlib.pyplot as plt

import pandas as pd

from invoice_sampling.config import write_json
from invoice_sampling.filter_source import detect_delimiter
from invoice_sampling.text import strip_accents

_LLM_COLUMNS = ("DEMANDE_PAIEMENT_ID", "ID_POSTE", "cyber", "hebergement")


def resolve_source_csv(out_dir: Path) -> tuple[Path | None, str | None]:
    """CSV d'origine avec colonnes LLM, et délimiteur si connu."""
    sidecar = out_dir / "filtre.filter.json"
    if sidecar.is_file():
        payload = json.loads(sidecar.read_text(encoding="utf-8"))
        source = Path(payload["source"])
        if source.is_file():
            return source, payload.get("delimiter")
    if out_dir.name == "20261008_resultats_lot1_dataset2":
        fallback = Path("/Users/dinum-304747/Documents/data/data360/20261008Resultat_dataset2.csv")
        if fallback.is_file():
            return fallback, "|"
    return None, None


def _normalize_token(value: str) -> str:
    return strip_accents(str(value or "").strip().casefold())


def llm_cyber_class(raw: str) -> str:
    """strict, elargi ou vide."""
    text = _normalize_token(raw)
    if text == "strict":
        return "strict"
    if text == "elargi":
        return "elargi"
    return ""


def llm_cyber_positive(raw: str) -> bool:
    return llm_cyber_class(raw) in {"strict", "elargi"}


def llm_hebergement_cloud(raw: str) -> bool:
    return _normalize_token(raw) == "cloud"


def load_llm_labels(
    source: Path,
    keys: set[tuple[str, str]],
    *,
    delimiter: str | None = None,
) -> pd.DataFrame:
    """Lit cyber / hebergement pour les postes présents dans le parquet exploré."""
    if not keys:
        return pd.DataFrame(columns=["demande_paiement_id", "id_poste", "llm_cyber", "llm_hebergement"])
    separator = delimiter or detect_delimiter(source)
    csv.field_size_limit(50_000_000)
    with source.open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.reader(handle, delimiter=separator, quotechar='"')
        header = next(reader)
        missing = [name for name in _LLM_COLUMNS if name not in header]
        if missing:
            raise ValueError(f"Colonnes LLM absentes dans {source} : {missing}")
        index = {name: header.index(name) for name in _LLM_COLUMNS}
        rows: list[dict[str, str]] = []
        for fields in reader:
            if len(fields) <= max(index.values()):
                continue
            key = (fields[index["DEMANDE_PAIEMENT_ID"]].strip(), fields[index["ID_POSTE"]].strip())
            if key not in keys:
                continue
            rows.append(
                {
                    "demande_paiement_id": key[0],
                    "id_poste": key[1],
                    "llm_cyber": fields[index["cyber"]].strip(),
                    "llm_hebergement": fields[index["hebergement"]].strip(),
                }
            )
    return pd.DataFrame(rows)


def _binary_confusion(ref: pd.Series, pred: pd.Series) -> dict[str, Any]:
    ref_bool = ref.astype(bool)
    pred_bool = pred.astype(bool)
    tn = int((~ref_bool & ~pred_bool).sum())
    fp = int((~ref_bool & pred_bool).sum())
    fn = int((ref_bool & ~pred_bool).sum())
    tp = int((ref_bool & pred_bool).sum())
    total = tn + fp + fn + tp
    precision = tp / (tp + fp) if (tp + fp) else math.nan
    recall = tp / (tp + fn) if (tp + fn) else math.nan
    f1 = (
        2 * precision * recall / (precision + recall)
        if precision == precision and recall == recall and (precision + recall)
        else math.nan
    )
    return {
        "tn": tn,
        "fp": fp,
        "fn": fn,
        "tp": tp,
        "total": total,
        "accuracy": (tn + tp) / total if total else math.nan,
        "precision": precision,
        "recall": recall,
        "f1": f1,
        "matrix": {
            "ref_non_pred_non": tn,
            "ref_non_pred_oui": fp,
            "ref_oui_pred_non": fn,
            "ref_oui_pred_oui": tp,
        },
    }


def _invoice_flags(frame: pd.DataFrame, ref_col: str, pred_col: str) -> pd.DataFrame:
    grouped = (
        frame.groupby("demande_paiement_id", dropna=False)
        .agg(ref=(ref_col, "max"), pred=(pred_col, "max"))
        .reset_index()
    )
    return grouped


def _plot_matrices(matrices: dict[str, dict[str, Any]], path: Path, *, title: str) -> None:
    names = list(matrices.keys())
    if not names:
        return
    cols = 2
    rows = int(math.ceil(len(names) / cols))
    fig, axes = plt.subplots(rows, cols, figsize=(cols * 5, rows * 4))
    axes_list = axes.flatten() if hasattr(axes, "flatten") else [axes]
    for axis, name in zip(axes_list, names, strict=False):
        matrix = matrices[name]["matrix"]
        data = [
            [matrix["ref_non_pred_non"], matrix["ref_non_pred_oui"]],
            [matrix["ref_oui_pred_non"], matrix["ref_oui_pred_oui"]],
        ]
        im = axis.imshow(data, cmap="Blues")
        axis.set_xticks([0, 1], labels=["regex non", "regex oui"])
        axis.set_yticks([0, 1], labels=["LLM non", "LLM oui"])
        axis.set_title(name.replace("_", " "), fontsize=9)
        for i in range(2):
            for j in range(2):
                axis.text(j, i, f"{data[i][j]:,}", ha="center", va="center", color="black", fontsize=10)
        fig.colorbar(im, ax=axis, fraction=0.046, pad=0.04)
    for axis in axes_list[len(names) :]:
        axis.axis("off")
    fig.suptitle(title, fontsize=11)
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)


def run_cyber_compare(
    frame: pd.DataFrame,
    out_dir: Path,
    *,
    source: Path | None = None,
    delimiter: str | None = None,
) -> dict[str, Any] | None:
    """Jointure LLM + matrices de confusion poste et facture."""
    out_dir = Path(out_dir)
    cyber_dir = out_dir / "05_cyber"
    cyber_dir.mkdir(parents=True, exist_ok=True)
    figures_dir = cyber_dir / "figures"

    csv_path, delim = source, delimiter
    if csv_path is None:
        csv_path, delim = resolve_source_csv(out_dir)
    if csv_path is None or not csv_path.is_file():
        return None

    required = {"demande_paiement_id", "id_poste", "cyber_match", "cyber_strict"}
    if not required.issubset(frame.columns):
        return None

    keys = {
        (str(row.demande_paiement_id), str(row.id_poste))
        for row in frame[["demande_paiement_id", "id_poste"]].drop_duplicates().itertuples(index=False)
    }
    llm = load_llm_labels(csv_path, keys, delimiter=delim)
    merged = frame.merge(llm, on=["demande_paiement_id", "id_poste"], how="left")
    merged["llm_cyber"] = merged["llm_cyber"].fillna("")
    merged["llm_hebergement"] = merged["llm_hebergement"].fillna("")

    merged["llm_cyber_strict"] = merged["llm_cyber"].map(lambda value: llm_cyber_class(value) == "strict")
    merged["llm_cyber_pos"] = merged["llm_cyber"].map(llm_cyber_positive)
    merged["llm_cloud"] = merged["llm_hebergement"].map(llm_hebergement_cloud)
    merged["llm_cyber_ou_cloud"] = merged["llm_cyber_pos"] | merged["llm_cloud"]

    poste_comparisons = {
        "cyber_llm_tous_vs_regex_elargi": ("llm_cyber_pos", "cyber_match"),
        "cyber_llm_strict_vs_regex_strict": ("llm_cyber_strict", "cyber_strict"),
        "cyber_llm_tous_vs_regex_strict": ("llm_cyber_pos", "cyber_strict"),
        "hebergement_cloud_vs_regex_elargi": ("llm_cloud", "cyber_match"),
        "hebergement_cloud_vs_regex_strict": ("llm_cloud", "cyber_strict"),
        "llm_cyber_ou_cloud_vs_regex_elargi": ("llm_cyber_ou_cloud", "cyber_match"),
    }

    results: dict[str, Any] = {
        "source_csv": str(csv_path),
        "n_postes": int(len(merged)),
        "n_postes_llm_cyber": int(merged["llm_cyber_pos"].sum()),
        "n_postes_llm_cyber_strict": int(merged["llm_cyber_strict"].sum()),
        "n_postes_llm_cloud": int(merged["llm_cloud"].sum()),
        "postes": {},
        "factures": {},
    }

    poste_matrices: dict[str, dict[str, Any]] = {}
    rows_csv: list[dict[str, Any]] = []
    for name, (ref_col, pred_col) in poste_comparisons.items():
        stats = _binary_confusion(merged[ref_col], merged[pred_col])
        results["postes"][name] = stats
        poste_matrices[name] = stats
        for cell, count in stats["matrix"].items():
            rows_csv.append({"grain": "poste", "comparaison": name, "cellule": cell, "n": count})

    invoice_frame = merged.copy()
    for name, (ref_col, pred_col) in poste_comparisons.items():
        inv = _invoice_flags(invoice_frame, ref_col, pred_col)
        stats = _binary_confusion(inv["ref"], inv["pred"])
        results["factures"][name] = stats
        for cell, count in stats["matrix"].items():
            rows_csv.append({"grain": "facture", "comparaison": name, "cellule": cell, "n": count})

    pd.DataFrame(rows_csv).to_csv(cyber_dir / "confusion_matrices.csv", index=False)
    write_json(cyber_dir / "confusion_matrices.json", results)
    _plot_matrices(
        poste_matrices,
        figures_dir / "confusion_postes.png",
        title=f"Confusion LLM vs regex (postes) — {out_dir.name}",
    )
    facture_matrices = {name: results["factures"][name] for name in poste_comparisons}
    _plot_matrices(
        facture_matrices,
        figures_dir / "confusion_factures.png",
        title=f"Confusion LLM vs regex (factures) — {out_dir.name}",
    )

    disagree_cols = [
        col
        for col in (
            "demande_paiement_id",
            "id_poste",
            "llm_cyber",
            "llm_hebergement",
            "cyber_motifs",
            "libelle_presta",
        )
        if col in merged.columns
    ]
    merged.loc[merged["llm_cyber_pos"] != merged["cyber_match"], disagree_cols].head(500).to_csv(
        cyber_dir / "compare_desaccords_cyber.csv",
        index=False,
    )

    return results


def confusion_markdown(results: dict[str, Any]) -> list[str]:
    lines = [
        "## Comparaison LLM (`cyber`, `hebergement=cloud`) vs regex",
        "",
        f"Source LLM : `{results['source_csv']}`",
        "",
        f"- Postes LLM cyber (strict ou élargi) : **{results['n_postes_llm_cyber']}**",
        f"- Postes LLM cyber strict : **{results['n_postes_llm_cyber_strict']}**",
        f"- Postes LLM hebergement cloud : **{results['n_postes_llm_cloud']}**",
        "",
        "### Matrices de confusion (postes)",
        "",
        "| Comparaison | TN | FP | FN | TP | F1 |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for name, stats in results["postes"].items():
        f1 = stats["f1"]
        f1_text = f"{f1:.3f}" if f1 == f1 else "—"
        lines.append(
            f"| `{name}` | {stats['tn']} | {stats['fp']} | {stats['fn']} | {stats['tp']} | {f1_text} |"
        )
    lines.extend(
        [
            "",
            "### Matrices de confusion (factures)",
            "",
            "| Comparaison | TN | FP | FN | TP | F1 |",
            "|---|---:|---:|---:|---:|---:|",
        ]
    )
    for name, stats in results["factures"].items():
        f1 = stats["f1"]
        f1_text = f"{f1:.3f}" if f1 == f1 else "—"
        lines.append(
            f"| `{name}` | {stats['tn']} | {stats['fp']} | {stats['fn']} | {stats['tp']} | {f1_text} |"
        )
    lines.extend(
        [
            "",
            "Figures : `05_cyber/figures/confusion_postes.png`, `confusion_factures.png`.",
            "Détail : `05_cyber/confusion_matrices.csv`, désaccords : `compare_desaccords_cyber.csv`.",
            "",
        ]
    )
    return lines
