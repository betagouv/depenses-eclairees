from __future__ import annotations

import json

from rag_search.search import load_index, search


def _write_meta(tmp_path, name: str, summary: str, keywords: list[str]) -> None:
    path = tmp_path / f"{name}.json"
    path.write_text(
        json.dumps(
            {"source": f"/inbox/{name}.pdf", "summary": summary, "keywords": keywords},
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )


def test_search_keywords_and_summary(tmp_path):
    _write_meta(
        tmp_path,
        "chorus",
        "Panorama des jeux de données BO Webi pour Chorus.",
        ["BO Webi", "Chorus", "Budget"],
    )
    _write_meta(
        tmp_path,
        "autre",
        "Document sans rapport.",
        ["fiscalité"],
    )
    records = load_index(tmp_path)
    hits = search("Chorus Webi", records, top_k=3)
    assert len(hits) >= 1
    assert hits[0].record.stem == "chorus"
    assert "Chorus" in hits[0].matched_keywords or hits[0].summary_score > 0


def test_search_empty_query(tmp_path):
    _write_meta(tmp_path, "x", "hello", ["a"])
    assert search("", load_index(tmp_path)) == []