"""Streamlit UI: upload, lexical search, and vector / hybrid search (v3)."""

from __future__ import annotations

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


def main() -> None:
    st.set_page_config(page_title="rag_search", layout="wide")
    st.title("rag_search — ingestion & recherche")

    inbox = DEFAULT_INBOX
    markdown_dir = DEFAULT_MD
    meta_dir = DEFAULT_META
    embeddings_dir = DEFAULT_EMBEDDINGS

    tab_upload, tab_search = st.tabs(["Déposer un document", "Rechercher"])

    with tab_upload:
        st.caption("PDF, DOCX ou PPTX → markdown + résumé + mots-clés + embedding du résumé")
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
                        embeddings_dir=embeddings_dir,
                        force=force,
                    )
                except LLMError as exc:
                    st.error(f"Erreur API Albert : {exc}")
                except Exception as exc:
                    st.error(str(exc))
                else:
                    if result.skipped:
                        st.info("Déjà indexé (cocher « Forcer » pour relancer).")
                    else:
                        st.success(f"Indexé : {result.meta_path.name}")

    with tab_search:
        records = load_index(meta_dir)
        embeddings = load_embeddings_map(embeddings_dir)
        missing = sum(1 for r in records if r.stem not in embeddings)
        st.caption(
            f"{len(records)} document(s) · {len(embeddings)} embedding(s)"
            + (f" · {missing} sans vecteur" if missing else "")
        )
        if missing and st.button("Calculer les embeddings manquants"):
            pairs = [(r.stem, r.summary) for r in records if r.stem not in embeddings]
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
                        st.subheader(f"{rank}. {hit.record.source_name}")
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