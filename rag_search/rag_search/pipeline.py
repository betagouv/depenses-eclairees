from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from rag_search.config import DEFAULT_EMBEDDING_MODEL, DEFAULT_MODEL
from rag_search.convert import SUPPORTED_SUFFIXES, convert_to_markdown
from rag_search.embeddings import upsert_summary_embedding
from rag_search.llm_client import AlbertChatClient, LLMError
from rag_search.summarize import summarize_markdown


@dataclass
class ProcessResult:
    source: Path
    markdown_path: Path
    meta_path: Path
    skipped: bool


def stem_for(path: Path) -> str:
    return path.stem


def output_paths(source: Path, markdown_dir: Path, meta_dir: Path) -> tuple[Path, Path]:
    name = stem_for(source)
    return markdown_dir / f"{name}.md", meta_dir / f"{name}.json"


def is_already_done(source: Path, markdown_dir: Path, meta_dir: Path) -> bool:
    md_path, meta_path = output_paths(source, markdown_dir, meta_dir)
    return md_path.is_file() and meta_path.is_file()


def process_file(
    source: Path,
    *,
    markdown_dir: Path,
    meta_dir: Path,
    force: bool = False,
    model: str = DEFAULT_MODEL,
    client: AlbertChatClient | None = None,
    embeddings_dir: Path | None = None,
    embed_summary: bool = True,
    embedding_model: str = DEFAULT_EMBEDDING_MODEL,
) -> ProcessResult:
    source = source.resolve()
    if source.suffix.lower() not in SUPPORTED_SUFFIXES:
        raise ValueError(f"Unsupported file: {source}")

    markdown_dir.mkdir(parents=True, exist_ok=True)
    meta_dir.mkdir(parents=True, exist_ok=True)
    md_path, meta_path = output_paths(source, markdown_dir, meta_dir)

    if not force and is_already_done(source, markdown_dir, meta_dir):
        return ProcessResult(source=source, markdown_path=md_path, meta_path=meta_path, skipped=True)

    markdown = convert_to_markdown(source)
    md_path.write_text(markdown, encoding="utf-8")

    try:
        result = summarize_markdown(
            markdown,
            source_name=source.name,
            model=model,
            client=client,
        )
    except LLMError:
        if meta_path.is_file():
            meta_path.unlink()
        raise

    meta = {
        "source": str(source),
        "markdown": str(md_path),
        "model": result.model,
        "summary": result.summary,
        "keywords": result.keywords,
    }
    meta_path.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")

    if embed_summary:
        ed = embeddings_dir if embeddings_dir is not None else meta_dir.parent / "embeddings"
        llm = client or AlbertChatClient()
        upsert_summary_embedding(
            stem_for(source),
            result.summary,
            ed,
            llm,
            model=embedding_model,
            force=force,
        )

    return ProcessResult(source=source, markdown_path=md_path, meta_path=meta_path, skipped=False)


def iter_inbox_files(inbox: Path) -> list[Path]:
    files = []
    for path in sorted(inbox.iterdir()):
        if path.is_file() and path.suffix.lower() in SUPPORTED_SUFFIXES:
            files.append(path)
    return files


def process_folder(
    inbox: Path,
    *,
    markdown_dir: Path,
    meta_dir: Path,
    force: bool = False,
    model: str = DEFAULT_MODEL,
    client: AlbertChatClient | None = None,
    embeddings_dir: Path | None = None,
    embed_summary: bool = True,
    embedding_model: str = DEFAULT_EMBEDDING_MODEL,
) -> list[ProcessResult]:
    inbox = inbox.resolve()
    if not inbox.is_dir():
        raise FileNotFoundError(f"Inbox directory not found: {inbox}")
    results: list[ProcessResult] = []
    for path in iter_inbox_files(inbox):
        results.append(
            process_file(
                path,
                markdown_dir=markdown_dir,
                meta_dir=meta_dir,
                force=force,
                model=model,
                client=client,
                embeddings_dir=embeddings_dir,
                embed_summary=embed_summary,
                embedding_model=embedding_model,
            )
        )
    return results