from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from rag_search.embeddings import StoredEmbedding, cosine_similarity
from rag_search.llm_client import AlbertChatClient

_WORD_RE = re.compile(r"\w+", re.UNICODE)

SearchMode = Literal["lexical", "vector", "hybrid"]


@dataclass
class DocumentRecord:
    stem: str
    source_name: str
    title: str
    suggested_filename: str
    summary: str
    keywords: list[str]
    markdown_path: Path | None
    meta_path: Path


@dataclass
class SearchHit:
    record: DocumentRecord
    score: float
    keyword_score: float
    summary_score: float
    vector_score: float
    matched_keywords: list[str]


def _query_terms(query: str) -> list[str]:
    q = query.strip().casefold()
    if not q:
        return []
    terms = [t for t in _WORD_RE.findall(q) if len(t) >= 2]
    return terms or [q]


def load_index(meta_dir: Path) -> list[DocumentRecord]:
    meta_dir = meta_dir.resolve()
    if not meta_dir.is_dir():
        return []
    records: list[DocumentRecord] = []
    for path in sorted(meta_dir.glob("*.json")):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            continue
        summary = data.get("summary")
        keywords = data.get("keywords")
        if not isinstance(summary, str) or not isinstance(keywords, list):
            continue
        kw = [k for k in keywords if isinstance(k, str)]
        source = data.get("source", path.stem)
        source_name = Path(str(source)).name
        md = data.get("markdown")
        markdown_path = Path(md) if isinstance(md, str) else None
        title = data.get("title") if isinstance(data.get("title"), str) else ""
        suggested = data.get("suggested_filename") if isinstance(data.get("suggested_filename"), str) else ""
        records.append(
            DocumentRecord(
                stem=path.stem,
                source_name=source_name,
                title=title.strip(),
                suggested_filename=suggested.strip(),
                summary=summary,
                keywords=kw,
                markdown_path=markdown_path,
                meta_path=path,
            )
        )
    return records


def search_lexical(
    query: str,
    records: list[DocumentRecord],
    *,
    top_k: int = 10,
) -> list[SearchHit]:
    terms = _query_terms(query)
    if not terms or not records:
        return []

    q_fold = query.strip().casefold()
    hits: list[SearchHit] = []

    for record in records:
        summary_fold = record.summary.casefold()
        keyword_score = 0.0
        matched: list[str] = []
        for keyword in record.keywords:
            kw_fold = keyword.casefold()
            if q_fold in kw_fold or any(t in kw_fold for t in terms):
                keyword_score += 2.0
                matched.append(keyword)

        summary_score = 0.0
        for term in terms:
            summary_score += summary_fold.count(term)
        if q_fold and q_fold in summary_fold:
            summary_score += 5.0

        total = keyword_score + summary_score
        if total > 0:
            hits.append(
                SearchHit(
                    record=record,
                    score=total,
                    keyword_score=keyword_score,
                    summary_score=summary_score,
                    vector_score=0.0,
                    matched_keywords=matched,
                )
            )

    hits.sort(key=lambda h: (-h.score, h.record.source_name))
    return hits[: max(1, top_k)]


def search_vector(
    query: str,
    records: list[DocumentRecord],
    embeddings: dict[str, StoredEmbedding],
    *,
    client: AlbertChatClient | None = None,
    top_k: int = 10,
) -> list[SearchHit]:
    query = query.strip()
    if not query or not records:
        return []
    client = client or AlbertChatClient()
    query_vec = client.embed_text(query)
    hits: list[SearchHit] = []
    for record in records:
        stored = embeddings.get(record.stem)
        if not stored:
            continue
        sim = cosine_similarity(query_vec, stored.embedding)
        if sim > 0:
            hits.append(
                SearchHit(
                    record=record,
                    score=sim,
                    keyword_score=0.0,
                    summary_score=0.0,
                    vector_score=sim,
                    matched_keywords=[],
                )
            )
    hits.sort(key=lambda h: (-h.score, h.record.source_name))
    return hits[: max(1, top_k)]


def _normalize_lexical_score(score: float) -> float:
    return score / (score + 10.0) if score > 0 else 0.0


def search_hybrid(
    query: str,
    records: list[DocumentRecord],
    embeddings: dict[str, StoredEmbedding],
    *,
    client: AlbertChatClient | None = None,
    top_k: int = 10,
    vector_weight: float = 0.6,
) -> list[SearchHit]:
    lexical_hits = {h.record.stem: h for h in search_lexical(query, records, top_k=len(records))}
    vector_hits = {h.record.stem: h for h in search_vector(query, records, embeddings, client=client, top_k=len(records))}
    stems = set(lexical_hits) | set(vector_hits)
    if not stems:
        return []

    combined: list[SearchHit] = []
    vw = min(1.0, max(0.0, vector_weight))
    lw = 1.0 - vw
    for stem in stems:
        lex = lexical_hits.get(stem)
        vec = vector_hits.get(stem)
        record = (lex or vec).record
        keyword_score = lex.keyword_score if lex else 0.0
        summary_score = lex.summary_score if lex else 0.0
        vector_score = vec.vector_score if vec else 0.0
        lex_total = lex.score if lex else 0.0
        lex_norm = _normalize_lexical_score(lex_total)
        total = vw * vector_score + lw * lex_norm
        if total <= 0:
            continue
        combined.append(
            SearchHit(
                record=record,
                score=total,
                keyword_score=keyword_score,
                summary_score=summary_score,
                vector_score=vector_score,
                matched_keywords=lex.matched_keywords if lex else [],
            )
        )
    combined.sort(key=lambda h: (-h.score, h.record.source_name))
    return combined[: max(1, top_k)]


def search(
    query: str,
    records: list[DocumentRecord],
    *,
    top_k: int = 10,
    mode: SearchMode = "lexical",
    embeddings: dict[str, StoredEmbedding] | None = None,
    client: AlbertChatClient | None = None,
    vector_weight: float = 0.6,
) -> list[SearchHit]:
    if mode == "lexical":
        return search_lexical(query, records, top_k=top_k)
    if mode == "vector":
        if not embeddings:
            return []
        return search_vector(query, records, embeddings, client=client, top_k=top_k)
    if not embeddings:
        return search_lexical(query, records, top_k=top_k)
    return search_hybrid(
        query,
        records,
        embeddings,
        client=client,
        top_k=top_k,
        vector_weight=vector_weight,
    )