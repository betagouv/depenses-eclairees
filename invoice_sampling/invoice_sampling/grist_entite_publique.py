"""Export factures entité publique → Grist DATA360 (table EntitePublique)."""

from __future__ import annotations

import logging
import os
import time
from typing import Any

import pandas as pd
import requests
from tqdm import tqdm

from invoice_sampling.analyze_entite_publique import build_factures_table
from invoice_sampling.entite_publique import ENTITE_PUBLIQUE_COLUMNS

logger = logging.getLogger(__name__)

TABLE_ID = "EntitePublique"
KEY_FIELD = "upsert_key"
SITE_LIVRAISON_FIELD = "Site_livraison"

PATCH_SITE_FIELD_IDS = frozenset(
    {
        "entite_publique_type",
        "entite_publique_site",
        SITE_LIVRAISON_FIELD,
    }
)

PATCH_TYPE_FIELD_IDS = frozenset({"entite_publique_type"})

COLUMN_SPECS: list[dict[str, Any]] = [
    {"id": "upsert_key", "fields": {"type": "Text", "label": "Clé upsert"}},
    {"id": "demande_paiement_id", "fields": {"type": "Text", "label": "Demande paiement ID"}},
    {"id": "numero_facture", "fields": {"type": "Text", "label": "Numéro facture"}},
    {"id": "date_depot", "fields": {"type": "Text", "label": "Date dépôt"}},
    {"id": "denomination_fournisseur", "fields": {"type": "Text", "label": "Dénomination fournisseur"}},
    {"id": "montant_ttc_facture", "fields": {"type": "Numeric", "label": "Montant TTC facture"}},
    *[
        {"id": col, "fields": {"type": "Text", "label": col.replace("_", " ").title()}}
        for col in ENTITE_PUBLIQUE_COLUMNS
    ],
    {"id": "dataset", "fields": {"type": "Text", "label": "Dataset"}},
    {"id": SITE_LIVRAISON_FIELD, "fields": {"type": "Text", "label": "Site_livraison"}},
]

MANAGED_FIELD_IDS = frozenset(spec["id"] for spec in COLUMN_SPECS)


def _doc_url() -> str:
    url = os.environ.get("GRIST_DOCS_DATA360") or ""
    if not url:
        raise RuntimeError("GRIST_DOCS_DATA360 requis")
    return url.rstrip("/")


def _headers() -> dict[str, str]:
    api_key = os.environ.get("GRIST_API_KEY") or ""
    if not api_key:
        raise RuntimeError("GRIST_API_KEY requis")
    return {"Authorization": f"Bearer {api_key}"}


def _table_url(table_id: str, suffix: str = "") -> str:
    return f"{_doc_url()}/tables/{table_id}{suffix}"


def ensure_columns(table_id: str = TABLE_ID) -> None:
    r = requests.get(_table_url(table_id, "/columns"), headers=_headers(), timeout=60)
    if r.status_code == 404:
        columns = [{"id": s["id"], "fields": s["fields"]} for s in COLUMN_SPECS]
        logger.info("Création table Grist %r (%s colonnes)", table_id, len(columns))
        requests.post(
            f"{_doc_url()}/tables",
            headers=_headers(),
            json={"tables": [{"id": table_id, "columns": columns}]},
            timeout=60,
        ).raise_for_status()
        return
    r.raise_for_status()
    existing = {col["id"] for col in (r.json().get("columns") or [])}
    to_create = [s for s in COLUMN_SPECS if s["id"] not in existing]
    if to_create:
        requests.post(
            _table_url(table_id, "/columns"),
            headers=_headers(),
            json={"columns": to_create},
            timeout=60,
        ).raise_for_status()


def _grist_value(value: Any) -> Any:
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return None
    if isinstance(value, float):
        return value
    text = str(value).strip()
    if text.lower() in {"", "nan", "none", "null"}:
        return None
    return text


def _text_series(frame: pd.DataFrame, column: str) -> pd.Series:
    if column not in frame.columns:
        return pd.Series([None] * len(frame), index=frame.index, dtype=object)
    s = frame[column].astype(str).str.strip()
    return s.mask(s.str.lower().isin({"", "nan", "none", "null"}), None)


def factures_to_grist_rows(factures: pd.DataFrame) -> list[dict[str, Any]]:
    work = factures.copy()
    dataset = work["dataset"].astype(str)
    invoice_id = work["demande_paiement_id"].astype(str)
    out = pd.DataFrame(
        {
            "upsert_key": dataset + "|" + invoice_id,
            "demande_paiement_id": invoice_id,
            "numero_facture": _text_series(work, "numero_facture"),
            "date_depot": _text_series(work, "date_depot"),
            "denomination_fournisseur": _text_series(work, "raison_sociale_fournisseur"),
            "montant_ttc_facture": pd.to_numeric(
                work["montant_ttc_facture"] if "montant_ttc_facture" in work.columns else None,
                errors="coerce",
            ),
            "entite_publique_type": _text_series(work, "entite_publique_type"),
            "entite_publique_code_postal": _text_series(work, "entite_publique_code_postal"),
            "entite_publique_commune": _text_series(work, "entite_publique_commune"),
            "entite_publique_pays": _text_series(work, "entite_publique_pays"),
            "entite_publique_site": _text_series(work, "entite_publique_site"),
            "dataset": dataset,
        }
    )
    records = out.to_dict(orient="records")
    return [{key: _grist_value(value) for key, value in rec.items()} for rec in records]


def factures_to_grist_patch_type_rows(factures: pd.DataFrame) -> list[dict[str, Any]]:
    """Lignes Grist : clé + entite_publique_type uniquement."""
    work = factures.copy()
    dataset = work["dataset"].astype(str)
    invoice_id = work["demande_paiement_id"].astype(str)
    out = pd.DataFrame(
        {
            KEY_FIELD: dataset + "|" + invoice_id,
            "entite_publique_type": _text_series(work, "entite_publique_type"),
        }
    )
    records = out.to_dict(orient="records")
    return [{key: _grist_value(value) for key, value in rec.items()} for rec in records]


def factures_to_grist_patch_site_rows(factures: pd.DataFrame) -> list[dict[str, Any]]:
    """Lignes Grist : clé + type, site dédoublonné, libellé site brut."""
    work = factures.copy()
    dataset = work["dataset"].astype(str)
    invoice_id = work["demande_paiement_id"].astype(str)
    out = pd.DataFrame(
        {
            KEY_FIELD: dataset + "|" + invoice_id,
            "entite_publique_type": _text_series(work, "entite_publique_type"),
            "entite_publique_site": _text_series(work, "entite_publique_site"),
            SITE_LIVRAISON_FIELD: _text_series(work, "site_livraison_nom_facture"),
        }
    )
    records = out.to_dict(orient="records")
    return [{key: _grist_value(value) for key, value in rec.items()} for rec in records]


def _fetch_key_map(table_id: str, field: str) -> dict[str, int]:
    r = requests.get(_table_url(table_id, "/records"), headers=_headers(), timeout=300)
    if r.status_code == 404:
        return {}
    r.raise_for_status()
    mapping: dict[str, int] = {}
    for rec in r.json().get("records") or []:
        value = str((rec.get("fields") or {}).get(field) or "")
        if value and "id" in rec:
            mapping[value] = int(rec["id"])
    return mapping


def _request_with_retry(method: str, url: str, *, json: list[dict[str, Any]], attempts: int = 8) -> None:
    request = requests.patch if method == "patch" else requests.post
    delay = 2.0
    for attempt in range(1, attempts + 1):
        try:
            response = request(url, headers=_headers(), json={"records": json}, timeout=180)
            response.raise_for_status()
            return
        except requests.exceptions.HTTPError as exc:
            status = exc.response.status_code if exc.response is not None else None
            if status not in {429, 502, 503, 504} or attempt >= attempts:
                raise
            logger.warning(
                "Grist %s HTTP %s (tentative %s/%s), attente %.0fs",
                method.upper(),
                status,
                attempt,
                attempts,
                delay,
            )
            time.sleep(delay)
            delay = min(delay * 2, 120.0)
        except (requests.exceptions.Timeout, requests.exceptions.ConnectionError) as exc:
            if attempt >= attempts:
                raise
            logger.warning("Grist %s échec (tentative %s/%s) : %s", method.upper(), attempt, attempts, exc)
            time.sleep(delay)
            delay = min(delay * 2, 120.0)


def _upload_record_chunks(
    chunks: list[list[dict[str, Any]]],
    *,
    method: str,
    table_id: str,
    desc: str,
    show_progress: bool,
) -> int:
    if not chunks:
        return 0
    total = sum(len(chunk) for chunk in chunks)
    sent = 0
    url = _table_url(table_id, "/records")
    with tqdm(total=total, desc=desc, unit="lignes", disable=not show_progress) as bar:
        for chunk in chunks:
            _request_with_retry(method, url, json=chunk)
            sent += len(chunk)
            bar.update(len(chunk))
    return sent


def upsert_rows(
    rows: list[dict[str, Any]],
    *,
    table_id: str = TABLE_ID,
    chunk_size: int = 200,
    show_progress: bool = True,
    field_ids: frozenset[str] | None = None,
    insert_missing: bool = True,
    ensure_schema: bool = True,
) -> dict[str, int]:
    if not rows:
        return {"inserted": 0, "updated": 0}

    if ensure_schema:
        ensure_columns(table_id)
    export_fields = field_ids or MANAGED_FIELD_IDS
    fetch_label = "Index Grist (clés existantes)"
    with tqdm(total=1, desc=fetch_label, disable=not show_progress, bar_format="{desc}…") as bar:
        id_map = _fetch_key_map(table_id, KEY_FIELD)
        bar.update(1)
    logger.info("%s : %s clés", fetch_label, len(id_map))

    to_insert: list[dict[str, Any]] = []
    to_update: list[dict[str, Any]] = []
    skipped_missing = 0
    for row in rows:
        fields = {k: _grist_value(v) for k, v in row.items() if k in export_fields}
        key = str(row.get(KEY_FIELD) or "")
        row_id = id_map.get(key)
        if row_id is not None:
            to_update.append({"id": row_id, "fields": fields})
        elif insert_missing:
            if KEY_FIELD in export_fields:
                fields[KEY_FIELD] = _grist_value(key)
            to_insert.append({"fields": fields})
        else:
            skipped_missing += 1

    update_chunks = [to_update[i : i + chunk_size] for i in range(0, len(to_update), chunk_size)]
    insert_chunks = [to_insert[i : i + chunk_size] for i in range(0, len(to_insert), chunk_size)]

    updated = _upload_record_chunks(
        update_chunks,
        method="patch",
        table_id=table_id,
        desc="Grist mise à jour",
        show_progress=show_progress,
    )
    inserted = _upload_record_chunks(
        insert_chunks,
        method="post",
        table_id=table_id,
        desc="Grist insertion",
        show_progress=show_progress,
    )

    logger.info(
        "Grist %s: inserted=%s updated=%s skipped_missing=%s",
        table_id,
        inserted,
        updated,
        skipped_missing,
    )
    return {"inserted": inserted, "updated": updated, "skipped_missing": skipped_missing}


def purge_orphans(
    rows: list[dict[str, Any]],
    *,
    table_id: str = TABLE_ID,
    show_progress: bool = True,
) -> int:
    valid = frozenset(str(row.get(KEY_FIELD) or "") for row in rows)
    r = requests.get(_table_url(table_id, "/records"), headers=_headers(), timeout=300)
    if not r.ok:
        return 0
    to_delete: list[int] = []
    for rec in r.json().get("records") or []:
        key = str((rec.get("fields") or {}).get(KEY_FIELD) or "")
        if key and key not in valid and "id" in rec:
            to_delete.append(int(rec["id"]))

    deleted = 0
    with tqdm(total=len(to_delete), desc="Grist purge", unit="lignes", disable=not show_progress) as bar:
        for i in range(0, len(to_delete), 50):
            chunk = to_delete[i : i + 50]
            requests.post(
                _table_url(table_id, "/records/delete"),
                headers=_headers(),
                json=chunk,
                timeout=120,
            ).raise_for_status()
            deleted += len(chunk)
            bar.update(len(chunk))
    return deleted


def export_entite_publique_grist(
    factures: pd.DataFrame,
    *,
    purge: bool = True,
    show_progress: bool = True,
) -> dict[str, int]:
    rows = factures_to_grist_rows(factures)
    stats = upsert_rows(rows, show_progress=show_progress)
    if purge:
        stats["purged"] = purge_orphans(rows, show_progress=show_progress)
    return stats


def patch_entite_publique_sites_grist(
    factures: pd.DataFrame,
    *,
    show_progress: bool = True,
) -> dict[str, int]:
    """Met à jour uniquement type, site normalisé et libellé site brut (lignes existantes)."""
    rows = factures_to_grist_patch_site_rows(factures)
    return upsert_rows(
        rows,
        show_progress=show_progress,
        field_ids=PATCH_SITE_FIELD_IDS,
        insert_missing=False,
        ensure_schema=False,
    )


def patch_entite_publique_type_grist(
    factures: pd.DataFrame,
    *,
    show_progress: bool = True,
) -> dict[str, int]:
    """Met à jour uniquement entite_publique_type (lignes existantes)."""
    rows = factures_to_grist_patch_type_rows(factures)
    return upsert_rows(
        rows,
        show_progress=show_progress,
        field_ids=PATCH_TYPE_FIELD_IDS,
        insert_missing=False,
        ensure_schema=False,
    )


def load_and_export(root: Any, *, purge: bool = True, show_progress: bool = True) -> dict[str, Any]:
    from pathlib import Path

    factures = build_factures_table(Path(root))
    stats = export_entite_publique_grist(factures, purge=purge, show_progress=show_progress)
    return {"n_factures": len(factures), **stats}
