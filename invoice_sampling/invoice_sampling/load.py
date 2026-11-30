"""Lecture du CSV pipe. L'en-tête n'impose pas l'ordre des colonnes."""

from __future__ import annotations

import csv
import hashlib
import json
import re
from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

import pandas as pd

_DATE_RE = re.compile(r"^(\d{4})-(\d{2})-(\d{2})")
_AMOUNT_RE = re.compile(r"^-?\d+(?:[.,]\d+)?$")
_SIRET_RE = re.compile(r"^\d{14}$")

# Positions observées sur les lignes qui se parsent, pas l'ordre de l'en-tête.
POSITIONS = (
    "demande_paiement_id",
    "date_depot",
    "code_mode",
    "mode_depot",
    "siret_fournisseur",
    "raison_sociale_fournisseur",
    "siret_destinataire",
    "raison_sociale_destinataire",
    "id_poste",
    "nom_poste",
    "information_additionnelle_poste",
    "complement_poste",
    "note_poste",
    "montant_ht_poste",
    "note_facture",
    "montant_ttc_facture",
    "site_livraison_nom_facture",
    "cyber_brut",
    "hebergement_brut",
)


@dataclass
class LoadResult:
    frame: pd.DataFrame
    n_physical: int
    n_reassembled: int
    n_parsed: int
    n_accepted: int
    n_rejected: int
    widths: dict[int, int]
    reject_examples: list[dict[str, Any]] = field(default_factory=list)
    duplicate_keys: int = 0
    source_sha256: str = ""

    def metrics(self) -> dict[str, Any]:
        return {
            "n_physical": self.n_physical,
            "n_reassembled": self.n_reassembled,
            "n_parsed": self.n_parsed,
            "n_accepted": self.n_accepted,
            "n_rejected": self.n_rejected,
            "widths": {str(key): value for key, value in sorted(self.widths.items())},
            "duplicate_keys": self.duplicate_keys,
            "reject_examples": self.reject_examples,
            "source_sha256": self.source_sha256,
            "question": "Combien de lignes physiques deviennent un poste fiable ?",
            "limite": (
                "L'effectif des postes est celui des lignes acceptées, pas le nombre de lignes physiques du fichier."
            ),
        }


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


_INVOICE_START = re.compile(r"^\d+\|\d{4}-\d{2}-\d{2}")


def _is_complete_invoice_line(physical: str) -> bool:
    """Une ligne physique qui se parse seule ne doit pas être collée au guillemet cassé précédent."""
    text = physical.strip("\r\n")
    if not text or text.count('"') % 2 != 0 or not _INVOICE_START.match(text):
        return False
    try:
        fields = next(csv.reader([text], delimiter="|", quotechar='"'))
    except csv.Error:
        return False
    return len(fields) > 1 and bool(_DATE_RE.match(fields[1].strip()))


def _iter_records(path: Path):
    """Réassemble un guillemet ouvert, sauf si la ligne suivante est déjà une facture complète."""
    buffer = ""
    extra = 0
    with path.open(encoding="utf-8-sig", newline="") as handle:
        for physical in handle:
            if buffer and _is_complete_invoice_line(physical):
                yield buffer, extra
                buffer = physical
                extra = 0
            elif buffer:
                buffer += physical
                extra += 1
            else:
                buffer = physical
            if buffer.count('"') % 2 == 0:
                yield buffer, extra
                buffer = ""
                extra = 0
        if buffer:
            yield buffer, extra


def _clean_field(value: str) -> str:
    return value.replace("\r\n", "\n").replace("\r", "\n").strip()


def _parse_amount(value: str) -> tuple[float | None, bool]:
    text = value.strip().replace(" ", "")
    if not text:
        return None, False
    if not _AMOUNT_RE.match(text):
        return None, True
    return float(text.replace(",", ".")), False


def row_from_named(raw_fields: dict[str, str]) -> tuple[dict[str, Any] | None, str]:
    """Valide une ligne déjà nommée. L'unité et la devise ne sont pas des notes."""
    raw: dict[str, Any] = {key: _clean_field(value) for key, value in raw_fields.items()}
    for name in (
        "numero_facture",
        "code_mode",
        "mode_depot",
        "raison_sociale_fournisseur",
        "raison_sociale_destinataire",
        "id_poste",
        "nom_poste",
        "information_additionnelle_poste",
        "complement_poste",
        "note_poste",
        "unite_article_poste",
        "note_facture",
        "devise_facture",
        "site_livraison_nom_facture",
        "siret_destinataire",
        "siret_fournisseur",
        "demande_paiement_id",
        "date_depot",
        "montant_ht_poste",
        "montant_ttc_facture",
    ):
        raw.setdefault(name, "")
    invoice_id = raw["demande_paiement_id"]
    if invoice_id == "DEMANDE_PAIEMENT_ID":
        return None, "entete"
    if not invoice_id:
        return None, "identifiant_facture_vide"
    match = _DATE_RE.match(raw["date_depot"])
    if not match:
        return None, "date_illisible"
    try:
        parsed = datetime(int(match.group(1)), int(match.group(2)), int(match.group(3)))
    except ValueError:
        return None, "date_illisible"
    siret = re.sub(r"\s+", "", raw["siret_fournisseur"])
    if not _SIRET_RE.match(siret):
        return None, "siret_fournisseur_inattendu"
    raw["siret_fournisseur"] = siret
    raw["siret_destinataire"] = re.sub(r"\s+", "", raw["siret_destinataire"])
    amount_ht, ht_bad = _parse_amount(raw["montant_ht_poste"])
    amount_ttc, ttc_bad = _parse_amount(raw["montant_ttc_facture"])
    raw["montant_ht_poste"] = amount_ht
    raw["montant_ttc_facture"] = amount_ttc
    raw["montant_ht_illisible"] = ht_bad
    raw["montant_ttc_illisible"] = ttc_bad
    raw["annee_hors_2025"] = parsed.year != 2025
    raw["date_depot"] = parsed.date().isoformat()
    return raw, ""


def _row_from_fields(fields: list[str]) -> tuple[dict[str, Any] | None, str]:
    padded = list(fields) + [""] * (len(POSITIONS) - len(fields))
    raw = {name: padded[index] for index, name in enumerate(POSITIONS)}
    return row_from_named(raw)


def load_csv(path: Path, reject_limit: int = 15) -> LoadResult:
    if not path.is_file():
        raise FileNotFoundError(f"CSV introuvable : {path}")
    widths: Counter[int] = Counter()
    accepted: list[dict[str, Any]] = []
    examples: list[dict[str, Any]] = []
    n_physical = 0
    n_reassembled = 0
    n_parsed = 0
    n_rejected = 0
    with path.open(encoding="utf-8-sig", newline="") as handle:
        n_physical = sum(1 for _ in handle)
    for record, extra in _iter_records(path):
        n_reassembled += extra
        try:
            fields = next(csv.reader([record], delimiter="|", quotechar='"'))
        except csv.Error as exc:
            n_rejected += 1
            if len(examples) < reject_limit:
                examples.append({"motif": f"csv:{exc}", "extrait": record[:240]})
            continue
        if len(fields) == 1 and not fields[0].strip():
            continue
        n_parsed += 1
        widths[len(fields)] += 1
        row, reason = _row_from_fields(fields)
        if reason == "entete":
            n_parsed -= 1
            widths[len(fields)] -= 1
            if widths[len(fields)] <= 0:
                del widths[len(fields)]
            continue
        if row is None:
            n_rejected += 1
            if len(examples) < reject_limit:
                examples.append({"motif": reason, "extrait": record[:240]})
            continue
        accepted.append(row)
    frame = pd.DataFrame(accepted)
    duplicate_keys = 0
    if not frame.empty:
        duplicate_keys = int(frame.duplicated(["demande_paiement_id", "id_poste"]).sum())
    return LoadResult(
        frame=frame,
        n_physical=n_physical,
        n_reassembled=n_reassembled,
        n_parsed=n_parsed,
        n_accepted=len(accepted),
        n_rejected=n_rejected,
        widths=dict(widths),
        reject_examples=examples,
        duplicate_keys=duplicate_keys,
        source_sha256=file_sha256(path),
    )


def load_parquet(path: Path) -> LoadResult:
    """Lit le fichier déjà filtré. Le CSV complet n'est pas relu."""
    if not path.is_file():
        raise FileNotFoundError(f"Parquet introuvable : {path}")
    frame = pd.read_parquet(path)
    sidecar = path.with_suffix(".filter.json")
    extra: dict[str, Any] = {}
    if sidecar.is_file():
        extra = json.loads(sidecar.read_text(encoding="utf-8"))
    duplicate_keys = 0
    if not frame.empty and {"demande_paiement_id", "id_poste"} <= set(frame.columns):
        duplicate_keys = int(frame.duplicated(["demande_paiement_id", "id_poste"]).sum())
    n_accepted = int(extra.get("n_accepted", len(frame)))
    n_rejected = int(extra.get("n_rejected", 0))
    n_physical = int(extra.get("n_physical", len(frame)))
    examples = extra.get("reject_examples") or []
    if not isinstance(examples, list):
        examples = []
    return LoadResult(
        frame=frame,
        n_physical=n_physical,
        n_reassembled=0,
        n_parsed=n_accepted + n_rejected,
        n_accepted=len(frame),
        n_rejected=n_rejected,
        widths={},
        reject_examples=examples,
        duplicate_keys=duplicate_keys,
        source_sha256=file_sha256(path),
    )
