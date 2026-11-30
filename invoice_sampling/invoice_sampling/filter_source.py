"""Une passe sur le CSV complet : retire les colonnes de classement et d'ingestion."""

from __future__ import annotations

import csv
import logging
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq

from invoice_sampling.config import write_json
from invoice_sampling.entite_publique import entite_publique_from_row
from invoice_sampling.load import row_from_named
from invoice_sampling.prompt_leak import clean_text_field

logger = logging.getLogger(__name__)

# Noms du fichier complet. MODE_DEPOT y est le code, LIBELLE_MODE_DEPOT le libellé.
SOURCE_TO_FIELD = {
    "DEMANDE_PAIEMENT_ID": "demande_paiement_id",
    "NUMERO_FACTURE": "numero_facture",
    "DATE_DEPOT": "date_depot",
    "MODE_DEPOT": "code_mode",
    "LIBELLE_MODE_DEPOT": "mode_depot",
    "SIRET_FOURNISSEUR": "siret_fournisseur",
    "RAISON_SOCIALE_FOURNISSEUR": "raison_sociale_fournisseur",
    "SIRET_DESTINATAIRE": "siret_destinataire",
    "RAISON_SOCIALE_DESTINATAIRE": "raison_sociale_destinataire",
    "ID_POSTE": "id_poste",
    "NOM_POSTE": "nom_poste",
    "INFORMATION_ADDITIONNELLE_POSTE": "information_additionnelle_poste",
    "COMPLEMENT_POSTE": "complement_poste",
    "NOTE_POSTE": "note_poste",
    "UNITE_ARTICLE_POSTE": "unite_article_poste",
    "MONTANT_HT_POSTE": "montant_ht_poste",
    "NOTE_FACTURE": "note_facture",
    "DEVISE_FACTURE": "devise_facture",
    "MONTANT_TTC_FACTURE": "montant_ttc_facture",
    "SITE_LIVRAISON_NOM_FACTURE": "site_livraison_nom_facture",
}

# Colonnes absentes sur certains exports (ex. UGAP_DEPOT_PDF).
OPTIONAL_SOURCE_FIELDS = frozenset({"UNITE_ARTICLE_POSTE", "DEVISE_FACTURE"})

# En-têtes snake_case / minuscules → clés DATA360.
_SNAKE_TO_SOURCE: dict[str, str] = {
    name.lower(): name for name in SOURCE_TO_FIELD
}
_SNAKE_TO_SOURCE["denomination_fournisseur"] = "RAISON_SOCIALE_FOURNISSEUR"

# Colonnes site optionnelles (variantes d'en-tête observées sur DATA360).
OPTIONAL_SITE_SOURCES: dict[str, tuple[str, ...]] = {
    "site_livraison_code_postal": (
        "SITE_LIVRAISON_CODE POSTAL_FACTURE",
        "SITE_LIVRAISON_CODE_POSTAL_FACTURE",
        "site_livraison_code_postal_facture",
    ),
    "site_livraison_commune": (
        "SITE_LIVRAISON_COMMUNE_FACTURE",
        "site_livraison_commune_facture",
    ),
    "site_livraison_pays": (
        "SITE_LIVRAISON_PAYS_FACTURE",
        "site_livraison_pays_facture",
    ),
}

for _aliases in OPTIONAL_SITE_SOURCES.values():
    for _alias in _aliases:
        _SNAKE_TO_SOURCE.setdefault(_alias.lower(), _alias)

SCHEMA = pa.schema(
    [
        ("demande_paiement_id", pa.string()),
        ("numero_facture", pa.string()),
        ("date_depot", pa.string()),
        ("code_mode", pa.string()),
        ("mode_depot", pa.string()),
        ("siret_fournisseur", pa.string()),
        ("raison_sociale_fournisseur", pa.string()),
        ("siret_destinataire", pa.string()),
        ("raison_sociale_destinataire", pa.string()),
        ("id_poste", pa.string()),
        ("nom_poste", pa.string()),
        ("information_additionnelle_poste", pa.string()),
        ("complement_poste", pa.string()),
        ("note_poste", pa.string()),
        ("unite_article_poste", pa.string()),
        ("montant_ht_poste", pa.float64()),
        ("note_facture", pa.string()),
        ("devise_facture", pa.string()),
        ("montant_ttc_facture", pa.float64()),
        ("site_livraison_nom_facture", pa.string()),
        ("site_livraison_code_postal", pa.string()),
        ("site_livraison_commune", pa.string()),
        ("site_livraison_pays", pa.string()),
        ("entite_publique_type", pa.string()),
        ("entite_publique_code_postal", pa.string()),
        ("entite_publique_commune", pa.string()),
        ("entite_publique_pays", pa.string()),
        ("entite_publique_site", pa.string()),
        ("montant_ht_illisible", pa.bool_()),
        ("montant_ttc_illisible", pa.bool_()),
        ("annee_hors_2025", pa.bool_()),
    ]
)

BATCH = 20_000


def detect_delimiter(path: Path) -> str:
    """Pipe, virgule ou point-virgule, d'après la ligne d'en-tête."""
    with path.open(encoding="utf-8-sig", newline="") as handle:
        header = handle.readline()
    counts = {separator: header.count(separator) for separator in ("|", ",", ";")}
    separator, hits = max(counts.items(), key=lambda item: item[1])
    if hits == 0:
        raise ValueError(f"Séparateur introuvable : {path}")
    return separator


def _optional_index(header: list[str], aliases: tuple[str, ...]) -> int | None:
    for name in aliases:
        if name in header:
            return header.index(name)
    return None


def canonicalize_header_row(header: list[str]) -> list[str]:
    """Normalise les noms de colonnes vers les clés SOURCE_TO_FIELD quand c'est possible."""
    out: list[str] = []
    for raw in header:
        key = raw.strip()
        if key in SOURCE_TO_FIELD:
            out.append(key)
            continue
        mapped = _SNAKE_TO_SOURCE.get(key.lower())
        out.append(mapped if mapped else key)
    return out


def filter_dataset(source: Path, destination: Path, delimiter: str | None = None) -> dict:
    """Lit le CSV en flux et écrit les postes acceptés, sans les colonnes de classement."""
    if not source.is_file():
        raise FileNotFoundError(f"CSV introuvable : {source}")
    destination.parent.mkdir(parents=True, exist_ok=True)
    rejected: dict[str, int] = {}
    examples: list[dict[str, str]] = []
    n_physical = 0
    n_accepted = 0
    batch: list[dict] = []
    writer: pq.ParquetWriter | None = None
    dropped: list[str] = []

    def flush() -> None:
        nonlocal writer
        if not batch:
            return
        table = pa.Table.from_pylist(batch, schema=SCHEMA)
        if writer is None:
            writer = pq.ParquetWriter(destination, SCHEMA, compression="zstd")
        writer.write_table(table)
        batch.clear()

    separator = delimiter or detect_delimiter(source)
    csv.field_size_limit(50_000_000)
    with source.open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.reader(handle, delimiter=separator, quotechar='"')
        header_raw = next(reader)
        header = canonicalize_header_row(header_raw)
        n_physical += 1
        required = [name for name in SOURCE_TO_FIELD if name not in OPTIONAL_SOURCE_FIELDS]
        missing = [name for name in required if name not in header]
        if missing:
            raise ValueError(f"Colonnes absentes : {missing}")
        index = {name: header.index(name) for name in SOURCE_TO_FIELD if name in header}
        optional_index = {
            field: _optional_index(header, aliases) for field, aliases in OPTIONAL_SITE_SOURCES.items()
        }
        kept_optional = {field: pos for field, pos in optional_index.items() if pos is not None}
        optional_headers = {name for aliases in OPTIONAL_SITE_SOURCES.values() for name in aliases}
        dropped = [
            raw
            for raw, name in zip(header_raw, header, strict=False)
            if name not in SOURCE_TO_FIELD and name not in optional_headers
        ]
        for fields in reader:
            n_physical += 1
            if len(fields) == 1 and not fields[0].strip():
                continue
            if len(fields) != len(header):
                rejected["colonnes_decalees"] = rejected.get("colonnes_decalees", 0) + 1
                if len(examples) < 15:
                    examples.append(
                        {
                            "motif": "colonnes_decalees",
                            "extrait": separator.join(fields)[:240],
                        }
                    )
                continue
            named = {
                SOURCE_TO_FIELD[name]: fields[index[name]] if name in index and index[name] < len(fields) else ""
                for name in SOURCE_TO_FIELD
            }
            for source_name, field_name in SOURCE_TO_FIELD.items():
                if source_name in (
                    "NOM_POSTE",
                    "INFORMATION_ADDITIONNELLE_POSTE",
                    "COMPLEMENT_POSTE",
                    "NOTE_POSTE",
                    "NOTE_FACTURE",
                ):
                    named[field_name] = clean_text_field(source_name, named.get(field_name))
            row, reason = row_from_named(named)
            if row is None:
                rejected[reason] = rejected.get(reason, 0) + 1
                if len(examples) < 15:
                    examples.append({"motif": reason, "extrait": separator.join(fields)[:240]})
                continue
            site_extra = {
                field: fields[pos] if pos is not None and pos < len(fields) else ""
                for field, pos in optional_index.items()
            }
            for field in ("site_livraison_code_postal", "site_livraison_commune", "site_livraison_pays"):
                row[field] = site_extra.get(field, "")
            row.update(
                entite_publique_from_row(
                    site_livraison_nom_facture=row.get("site_livraison_nom_facture"),
                    site_livraison_code_postal=row.get("site_livraison_code_postal"),
                    site_livraison_commune=row.get("site_livraison_commune"),
                    site_livraison_pays=row.get("site_livraison_pays"),
                )
            )
            batch.append(row)
            n_accepted += 1
            if len(batch) >= BATCH:
                flush()
                if n_accepted % 200_000 == 0:
                    logger.info("Filtrage : %s postes acceptés", n_accepted)
    flush()
    if writer is not None:
        writer.close()
    elif not destination.exists():
        pa.Table.from_pylist([], schema=SCHEMA).to_parquet(destination, compression="zstd")
    metrics = {
        "source": str(source),
        "destination": str(destination),
        "delimiter": separator,
        "n_physical": n_physical,
        "n_accepted": n_accepted,
        "n_rejected": sum(rejected.values()),
        "rejets": rejected,
        "reject_examples": examples,
        "columns_kept": list(SOURCE_TO_FIELD),
        "columns_kept_optional": kept_optional,
        "columns_dropped": dropped,
        "question": (
            "Combien de lignes du fichier complet deviennent un poste, une fois les colonnes de classement retirées ?"
        ),
        "limite": (
            "Le décompte porte sur les lignes acceptées du fichier filtré, pas sur la taille en octets du CSV source."
        ),
    }
    write_json(destination.with_suffix(".filter.json"), metrics)
    logger.info("Filtré : %s postes, %s colonnes retirées", n_accepted, len(dropped))
    return metrics
