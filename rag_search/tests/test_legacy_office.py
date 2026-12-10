from __future__ import annotations

from dataclasses import dataclass
from unittest.mock import patch

from rag_search.legacy_office import legacy_office_to_markdown


@dataclass
class _FakeUnit:
    number: int
    text: str
    title: str | None = None


@dataclass
class _FakeDoc:
    units: list[_FakeUnit]
    full_text: str = ""

    def __post_init__(self):
        if not self.full_text:
            self.full_text = "\n".join(u.text for u in self.units)


def test_legacy_ppt_markdown_slides():
    doc = _FakeDoc([_FakeUnit(1, "Titre A"), _FakeUnit(2, "Corps B")])

    def fake_read_bytes(_data, extension=None, **kwargs):
        yield doc

    with patch("rag_search.legacy_office.sharepoint2text.read_bytes", side_effect=fake_read_bytes):
        md = legacy_office_to_markdown(b"bin", "deck.ppt")
    assert "## Slide 1" in md
    assert "Titre A" in md
    assert "## Slide 2" in md


def test_legacy_doc_markdown():
    doc = _FakeDoc([_FakeUnit(1, "Paragraphe unique")])

    def fake_read_bytes(_data, extension=None, **kwargs):
        yield doc

    with patch("rag_search.legacy_office.sharepoint2text.read_bytes", side_effect=fake_read_bytes):
        md = legacy_office_to_markdown(b"bin", "note.doc")
    assert "## Document" in md
    assert "Paragraphe unique" in md