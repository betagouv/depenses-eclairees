"""Lightweight document ingest: convert to markdown, summarize via Albert LLM."""

from rag_search.pipeline import process_file, process_folder

__all__ = ["process_file", "process_folder"]