from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path

from rag_search.config import DEFAULT_EMBEDDING_MODEL
from rag_search.llm_client import AlbertChatClient, LLMError


@dataclass
class StoredEmbedding:
    stem: str
    model: str
    summary_fingerprint: str
    embedding: list[float]
    path: Path


def embedding_text_fingerprint(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def embedding_path(embeddings_dir: Path, stem: str) -> Path:
    return embeddings_dir / f"{stem}.json"


def load_stored_embedding(path: Path) -> StoredEmbedding | None:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return None
    emb = data.get("embedding")
    if not isinstance(emb, list) or not all(isinstance(x, (int, float)) for x in emb):
        return None
    return StoredEmbedding(
        stem=path.stem,
        model=str(data.get("model", "")),
        summary_fingerprint=str(data.get("text_fingerprint") or data.get("summary_fingerprint", "")),
        embedding=[float(x) for x in emb],
        path=path,
    )


def save_stored_embedding(
    embeddings_dir: Path,
    stem: str,
    *,
    model: str,
    embedding_text: str,
    embedding: list[float],
) -> Path:
    embeddings_dir.mkdir(parents=True, exist_ok=True)
    path = embedding_path(embeddings_dir, stem)
    payload = {
        "stem": stem,
        "model": model,
        "text_fingerprint": embedding_text_fingerprint(embedding_text),
        "embedding": embedding,
    }
    path.write_text(json.dumps(payload), encoding="utf-8")
    return path


def upsert_summary_embedding(
    stem: str,
    title: str,
    summary: str,
    embeddings_dir: Path,
    client: AlbertChatClient | None = None,
    *,
    model: str = DEFAULT_EMBEDDING_MODEL,
    force: bool = False,
) -> StoredEmbedding:
    client = client or AlbertChatClient()
    path = embedding_path(embeddings_dir, stem)
    title = title.strip()
    summary = summary.strip()
    embedding_text = f"{title}\n\n{summary}".strip() if title else summary
    fp = embedding_text_fingerprint(embedding_text)
    if not force and path.is_file():
        stored = load_stored_embedding(path)
        if stored and stored.summary_fingerprint == fp and stored.model == model:
            return stored

    vector = client.embed_text(embedding_text, model=model)
    save_stored_embedding(
        embeddings_dir,
        stem,
        model=model,
        embedding_text=embedding_text,
        embedding=vector,
    )
    return load_stored_embedding(path)  # type: ignore[return-value]


def load_embeddings_map(embeddings_dir: Path) -> dict[str, StoredEmbedding]:
    embeddings_dir = embeddings_dir.resolve()
    if not embeddings_dir.is_dir():
        return {}
    out: dict[str, StoredEmbedding] = {}
    for path in sorted(embeddings_dir.glob("*.json")):
        stored = load_stored_embedding(path)
        if stored:
            out[stored.stem] = stored
    return out


def ensure_embeddings_for_records(
    records: list[tuple[str, str, str]],
    embeddings_dir: Path,
    client: AlbertChatClient | None = None,
    *,
    model: str = DEFAULT_EMBEDDING_MODEL,
    force: bool = False,
) -> tuple[int, int]:
    """Each item is (stem, title, summary). Returns (created_or_updated, skipped)."""
    client = client or AlbertChatClient()
    updated = 0
    skipped = 0
    for stem, title, summary in records:
        title = title.strip()
        summary = summary.strip()
        embedding_text = f"{title}\n\n{summary}".strip() if title else summary
        path = embedding_path(embeddings_dir, stem)
        fp = embedding_text_fingerprint(embedding_text)
        if not force and path.is_file():
            stored = load_stored_embedding(path)
            if stored and stored.summary_fingerprint == fp and stored.model == model:
                skipped += 1
                continue
        upsert_summary_embedding(stem, title, summary, embeddings_dir, client, model=model, force=True)
        updated += 1
    return updated, skipped


def cosine_similarity(a: list[float], b: list[float]) -> float:
    if len(a) != len(b) or not a:
        return 0.0
    dot = 0.0
    na = 0.0
    nb = 0.0
    for x, y in zip(a, b, strict=True):
        dot += x * y
        na += x * x
        nb += y * y
    if na <= 0.0 or nb <= 0.0:
        return 0.0
    return dot / ((na**0.5) * (nb**0.5))