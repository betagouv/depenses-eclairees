from __future__ import annotations

import argparse
import sys
from pathlib import Path

from rag_search.config import DEFAULT_MODEL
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
    parser.add_argument("--force", action="store_true", help="Reprocess even if outputs exist")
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
            model=args.model,
        )
    except LLMError as exc:
        print(f"LLM error: {exc}", file=sys.stderr)
        if exc.body:
            print(exc.body, file=sys.stderr)
        return 1
    except FileNotFoundError as exc:
        print(str(exc), file=sys.stderr)
        return 1

    done = sum(1 for r in results if not r.skipped)
    skipped = sum(1 for r in results if r.skipped)
    print(f"Processed: {done}, skipped: {skipped}, total files: {len(results)}")
    for r in results:
        if r.skipped:
            print(f"  skip {r.source.name}")
        else:
            print(f"  ok   {r.source.name} → {r.markdown_path.name}, {r.meta_path.name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())