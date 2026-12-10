from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path

_WORD_RE = re.compile(r"\w+", re.UNICODE)


@dataclass
class DocumentRecord:
    stem: str
    source_name: str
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
        records.append(
            DocumentRecord(
                stem=path.stem,
                source_name=source_name,
                summary=summary,
                keywords=kw,
                markdown_path=markdown_path,
                meta_path=path,
            )
        )
    return records


def search(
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
                    matched_keywords=matched,
                )
            )

    hits.sort(key=lambda h: (-h.score, h.record.source_name))
    return hits[: max(1, top_k)]