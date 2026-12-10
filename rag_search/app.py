"""Streamlit UI (v2): upload documents and search over summaries + keywords."""

from __future__ import annotations

from pathlib import Path

import streamlit as st

from rag_search.convert import SUPPORTED_SUFFIXES
from rag_search.llm_client import LLMError
from rag_search.pipeline import process_file
from rag_search.search import load_index, search

PROJECT_ROOT = Path(__file__).resolve().parent
DEFAULT_INBOX = PROJECT_ROOT / "data" / "inbox"
DEFAULT_MD = PROJECT_ROOT / "data" / "markdown"
DEFAULT_META = PROJECT_ROOT / "data" / "meta"


def _save_upload(uploaded, inbox: Path) -> Path:
    inbox.mkdir(parents=True, exist_ok=True)
    dest = inbox / uploaded.name
    dest.write_bytes(uploaded.getvalue())
    return dest


def main() -> None:
    st.set_page_config(page_title="rag_search", layout="wide")
    st.title("rag_search — ingestion & recherche (v2)")

    inbox = DEFAULT_INBOX
    markdown_dir = DEFAULT_MD
    meta_dir = DEFAULT_META

    tab_upload, tab_search = st.tabs(["Déposer un document", "Rechercher"])

    with tab_upload:
        st.caption("PDF, DOCX ou PPTX → markdown + résumé + mots-clés (Albert)")
        uploaded = st.file_uploader(
            "Glisser-déposer un fichier",
            type=[ext.lstrip(".") for ext in sorted(SUPPORTED_SUFFIXES)],
        )
        force = st.checkbox("Forcer le retraitement si déjà indexé", value=False)
        if uploaded and st.button("Indexer", type="primary"):
            path = _save_upload(uploaded, inbox)
            with st.spinner(f"Traitement de {uploaded.name}…"):
                try:
                    result = process_file(
                        path,
                        markdown_dir=markdown_dir,
                        meta_dir=meta_dir,
                        force=force,
                    )
                except LLMError as exc:
                    st.error(f"Erreur LLM : {exc}")
                except Exception as exc:
                    st.error(str(exc))
                else:
                    if result.skipped:
                        st.info("Déjà indexé (cocher « Forcer » pour relancer).")
                    else:
                        st.success(f"Indexé : {result.meta_path.name}")

    with tab_search:
        records = load_index(meta_dir)
        st.caption(f"{len(records)} document(s) dans l’index (`data/meta/`)")
        query = st.text_input("Recherche (mots-clés et texte du résumé)")
        top_k = st.slider("Nombre de résultats", min_value=1, max_value=20, value=5)
        if query.strip():
            hits = search(query, records, top_k=top_k)
            if not hits:
                st.warning("Aucun résultat.")
            for rank, hit in enumerate(hits, start=1):
                with st.container(border=True):
                    st.subheader(f"{rank}. {hit.record.source_name}")
                    st.caption(
                        f"score {hit.score:.1f} "
                        f"(mots-clés {hit.keyword_score:.0f}, résumé {hit.summary_score:.0f})"
                    )
                    if hit.matched_keywords:
                        st.write("Mots-clés correspondants :", ", ".join(hit.matched_keywords))
                    st.write(hit.record.summary)


if __name__ == "__main__":
    main()