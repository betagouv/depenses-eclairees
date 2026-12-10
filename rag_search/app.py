"""Streamlit UI: upload, lexical search, and vector / hybrid search (v3)."""

from __future__ import annotations

import json
from pathlib import Path

import streamlit as st

from rag_search.convert import SUPPORTED_SUFFIXES
from rag_search.embeddings import ensure_embeddings_for_records, load_embeddings_map
from rag_search.llm_client import LLMError
from rag_search.pipeline import process_file
from rag_search.search import SearchMode, load_index, search

PROJECT_ROOT = Path(__file__).resolve().parent
DEFAULT_INBOX = PROJECT_ROOT / "data" / "inbox"
DEFAULT_MD = PROJECT_ROOT / "data" / "markdown"
DEFAULT_META = PROJECT_ROOT / "data" / "meta"
DEFAULT_EMBEDDINGS = PROJECT_ROOT / "data" / "embeddings"


def _save_upload(uploaded, inbox: Path) -> Path:
    inbox.mkdir(parents=True, exist_ok=True)
    dest = inbox / uploaded.name
    dest.write_bytes(uploaded.getvalue())
    return dest


def _show_document_meta(meta_path: Path, *, source_label: str) -> None:
    try:
        data = json.loads(meta_path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        st.caption(f"Fichier source : `{source_label}`")
        return
    title = data.get("title") or "—"
    suggested = data.get("suggested_filename") or "—"
    st.markdown(f"**Titre** : {title}")
    st.markdown(f"**Nom de fichier suggéré** : `{suggested}`")
    st.caption(f"Fichier source : `{source_label}`")


def main() -> None:
    st.set_page_config(page_title="rag_search", layout="wide")
    st.title("rag_search — ingestion & recherche")

    inbox = DEFAULT_INBOX
    markdown_dir = DEFAULT_MD
    meta_dir = DEFAULT_META
    embeddings_dir = DEFAULT_EMBEDDINGS

    tab_upload, tab_search = st.tabs(["Déposer des documents", "Rechercher"])

    with tab_upload:
        st.caption("PDF, DOCX ou PPTX → markdown + résumé + mots-clés + embedding du résumé")
        uploads = st.file_uploader(
            "Glisser-déposer un ou plusieurs fichiers",
            type=[ext.lstrip(".") for ext in sorted(SUPPORTED_SUFFIXES)],
            accept_multiple_files=True,
        )
        force = st.checkbox("Forcer le retraitement (LLM / meta) si déjà indexé", value=False)
        reconvert = st.checkbox("Refaire l'extraction markdown (OCR / conversion)", value=False)
        if uploads:
            st.write(f"**{len(uploads)}** fichier(s) sélectionné(s)")
        if uploads and st.button("Indexer tout", type="primary"):
            ok = skipped = errors = 0
            progress = st.progress(0, text="Indexation…")
            for i, uploaded in enumerate(uploads):
                progress.progress((i) / len(uploads), text=f"{uploaded.name} ({i + 1}/{len(uploads)})")
                path = _save_upload(uploaded, inbox)
                try:
                    result = process_file(
                        path,
                        markdown_dir=markdown_dir,
                        meta_dir=meta_dir,
                        embeddings_dir=embeddings_dir,
                        force=force,
                        reconvert=reconvert,
                    )
                except LLMError as exc:
                    errors += 1
                    st.error(f"{uploaded.name} — API Albert : {exc}")
                except Exception as exc:
                    errors += 1
                    st.error(f"{uploaded.name} — {exc}")
                else:
                    with st.expander(uploaded.name, expanded=not result.skipped):
                        _show_document_meta(result.meta_path, source_label=uploaded.name)
                    if result.skipped:
                        skipped += 1
                    else:
                        ok += 1
            progress.progress(1.0, text="Terminé")
            st.success(f"Indexés : {ok} · ignorés (déjà faits) : {skipped} · erreurs : {errors}")

    with tab_search:
        records = load_index(meta_dir)
        embeddings = load_embeddings_map(embeddings_dir)
        missing = sum(1 for r in records if r.stem not in embeddings)
        st.caption(
            f"{len(records)} document(s) · {len(embeddings)} embedding(s)"
            + (f" · {missing} sans vecteur" if missing else "")
        )
        if missing and st.button("Calculer les embeddings manquants"):
            pairs = [(r.stem, r.title, r.summary) for r in records if r.stem not in embeddings]
            with st.spinner("Appel Albert openweight-embeddings…"):
                try:
                    updated, skipped = ensure_embeddings_for_records(pairs, embeddings_dir)
                except LLMError as exc:
                    st.error(str(exc))
                else:
                    st.success(f"{updated} créé(s), {skipped} déjà à jour.")
                    embeddings = load_embeddings_map(embeddings_dir)

        mode_label = st.radio(
            "Mode de recherche",
            options=["Hybride (recommandé)", "Sémantique (vecteur)", "Lexical (mots-clés + résumé)"],
            horizontal=True,
        )
        mode_map: dict[str, SearchMode] = {
            "Hybride (recommandé)": "hybrid",
            "Sémantique (vecteur)": "vector",
            "Lexical (mots-clés + résumé)": "lexical",
        }
        mode = mode_map[mode_label]
        vector_weight = 0.6
        if mode == "hybrid":
            vector_weight = st.slider("Poids sémantique (hybride)", 0.0, 1.0, 0.6, 0.05)

        query = st.text_input("Requête")
        top_k = st.slider("Nombre de résultats", min_value=1, max_value=20, value=5)
        if query.strip():
            if mode in ("vector", "hybrid") and not embeddings:
                st.warning("Aucun embedding : indexer des documents ou lancer le calcul ci-dessus.")
            else:
                hits = search(
                    query,
                    records,
                    top_k=top_k,
                    mode=mode,
                    embeddings=embeddings,
                    vector_weight=vector_weight,
                )
                if not hits:
                    st.warning("Aucun résultat.")
                for rank, hit in enumerate(hits, start=1):
                    with st.container(border=True):
                        heading = hit.record.title or hit.record.source_name
                        st.subheader(f"{rank}. {heading}")
                        if hit.record.title:
                            st.caption(f"Fichier : `{hit.record.source_name}`")
                        if hit.record.suggested_filename:
                            st.markdown(f"**Nom suggéré** : `{hit.record.suggested_filename}`")
                        parts = [
                            f"score {hit.score:.3f}",
                            f"lexical {hit.keyword_score:.0f}+{hit.summary_score:.0f}",
                        ]
                        if hit.vector_score:
                            parts.append(f"vecteur {hit.vector_score:.3f}")
                        st.caption(" · ".join(parts))
                        if hit.matched_keywords:
                            st.write("Mots-clés :", ", ".join(hit.matched_keywords))
                        st.write(hit.record.summary)


if __name__ == "__main__":
    main()