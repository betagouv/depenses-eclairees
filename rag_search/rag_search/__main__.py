from __future__ import annotations

import argparse
import sys
from pathlib import Path

from rag_search.config import DEFAULT_HTTP_TIMEOUT, DEFAULT_MODEL
from rag_search.llm_client import LLMError
from rag_search.pipeline import process_folder


def _default_data_dir() -> Path:
    return Path(__file__).resolve().parent.parent / "data"


def build_parser() -> argparse.ArgumentParser:
    data = _default_data_dir()
    parser = argparse.ArgumentParser(description="Ingest documents: OCR/native text → markdown → LLM summary")
    parser.add_argument("--input", type=Path, default=data / "inbox", help="Folder with pdf, docx, pptx files")
    parser.add_argument("--markdown", type=Path, default=data / "markdown", help="Output folder for .md")
    parser.add_argument("--meta", type=Path, default=data / "meta", help="Output folder for summary JSON")
    parser.add_argument("--embeddings", type=Path, default=data / "embeddings", help="Output folder for summary vectors")
    parser.add_argument("--model", type=str, default=DEFAULT_MODEL, help="Albert chat model name")
    parser.add_argument("--no-embed", action="store_true", help="Skip embedding the summary after ingest")
    parser.add_argument(
        "--force",
        action="store_true",
        help="Re-run LLM summary / meta / embeddings even if .json exists (keeps .md unless --reconvert)",
    )
    parser.add_argument(
        "--reconvert",
        action="store_true",
        help="Re-extract markdown (OCR / conversion) even if .md already exists",
    )
    parser.add_argument("--no-progress", action="store_true", help="Disable progress bar")
    parser.add_argument(
        "--timeout",
        type=float,
        default=DEFAULT_HTTP_TIMEOUT,
        help="Albert HTTP read timeout in seconds (default: 600)",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        results = process_folder(
            args.input,
            markdown_dir=args.markdown,
            meta_dir=args.meta,
            embeddings_dir=args.embeddings,
            embed_summary=not args.no_embed,
            force=args.force,
            reconvert=args.reconvert,
            model=args.model,
            timeout=args.timeout,
            show_progress=not args.no_progress,
        )
    except FileNotFoundError as exc:
        print(str(exc), file=sys.stderr)
        return 1

    done = sum(1 for r in results if not r.skipped and not r.error)
    skipped = sum(1 for r in results if r.skipped)
    failed = sum(1 for r in results if r.error)
    print(f"Processed: {done}, skipped: {skipped}, errors: {failed}, total: {len(results)}")
    for r in results:
        if r.error:
            print(f"  ERR  {r.source.name} — {r.error}", file=sys.stderr)
        elif r.skipped:
            print(f"  skip {r.source.name}")
        else:
            print(f"  ok   {r.source.name} → {r.markdown_path.name}, {r.meta_path.name}")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())