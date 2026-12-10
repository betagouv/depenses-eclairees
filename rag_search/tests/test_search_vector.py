from __future__ import annotations

from pathlib import Path

import httpx

from rag_search.embeddings import StoredEmbedding
from rag_search.llm_client import AlbertChatClient
from rag_search.search import DocumentRecord, search_vector


def _record(stem: str) -> DocumentRecord:
    return DocumentRecord(
        stem=stem,
        source_name=f"{stem}.pdf",
        title="",
        suggested_filename="",
        summary="s",
        keywords=[],
        markdown_path=None,
        meta_path=Path(f"{stem}.json"),
    )


def test_search_vector_ranks_by_similarity():
    records = [_record("a"), _record("b")]
    embeddings = {
        "a": StoredEmbedding("a", "m", "fp", [1.0, 0.0], Path("a.json")),
        "b": StoredEmbedding("b", "m", "fp", [0.0, 1.0], Path("b.json")),
    }

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"data": [{"index": 0, "embedding": [1.0, 0.0]}]})

    client = httpx.Client(transport=httpx.MockTransport(handler))
    albert = AlbertChatClient(api_key="k", base_url="https://example/v1", client=client)
    hits = search_vector("query", records, embeddings, client=albert, top_k=2)
    assert len(hits) == 1
    assert hits[0].record.stem == "a"
    assert hits[0].vector_score == 1.0
    client.close()