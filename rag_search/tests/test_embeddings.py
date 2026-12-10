from __future__ import annotations

import httpx

from rag_search.embeddings import cosine_similarity, save_stored_embedding, upsert_summary_embedding
from rag_search.llm_client import AlbertChatClient


def test_cosine_similarity():
    assert cosine_similarity([1.0, 0.0], [1.0, 0.0]) == 1.0
    assert cosine_similarity([1.0, 0.0], [0.0, 1.0]) == 0.0


def test_upsert_summary_embedding_mock(tmp_path):
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path.endswith("/embeddings")
        return httpx.Response(
            200,
            json={"data": [{"index": 0, "embedding": [1.0, 0.0, 0.0]}]},
        )

    client = httpx.Client(transport=httpx.MockTransport(handler))
    albert = AlbertChatClient(api_key="k", base_url="https://example/v1", client=client)
    stored = upsert_summary_embedding("doc", "Mon titre", "résumé test", tmp_path, albert)
    assert stored.stem == "doc"
    assert len(stored.embedding) == 3
    client.close()


def test_upsert_skips_when_fingerprint_unchanged(tmp_path):
    text = "T\n\nsame"
    save_stored_embedding(
        tmp_path,
        "doc",
        model="openweight-embeddings",
        embedding_text=text,
        embedding=[0.1, 0.2],
    )
    calls = {"n": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        return httpx.Response(200, json={"data": [{"index": 0, "embedding": [9.0]}]})

    client = httpx.Client(transport=httpx.MockTransport(handler))
    albert = AlbertChatClient(api_key="k", base_url="https://example/v1", client=client)
    upsert_summary_embedding("doc", "T", "same", tmp_path, albert)
    assert calls["n"] == 0
    client.close()