from __future__ import annotations

from rag_search.summarize import (
    finalize_suggested_filename,
    normalize_suggested_filename,
    title_to_filename_slug,
)


def test_normalize_suggested_filename_adds_extension():
    assert normalize_suggested_filename("chorus_panorama_webi", "deck.pptx") == "chorus_panorama_webi.pptx"


def test_normalize_suggested_filename_sanitizes():
    assert normalize_suggested_filename("bad/name here.pdf", "x.doc") == "bad-name_here.pdf"


def test_finalize_replaces_code_like_name():
    out = finalize_suggested_filename(
        "FCF_M30_002_00_01.pptx",
        "Fiches contrôle facture — module engagement",
        "FCF_M30_002_00_01.pptx",
    )
    assert out.endswith(".pptx")
    assert "fcf_m30" not in out.casefold()
    assert "fiches" in out or "controle" in out or "engagement" in out


def test_title_to_filename_slug():
    assert title_to_filename_slug("Panorama Chorus — BO Webi", ".pptx") == "panorama_chorus_bo_webi.pptx"