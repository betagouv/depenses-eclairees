from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import sharepoint2text

_LEGACY_WORD = {".doc", ".dot"}
_LEGACY_PPT = {".ppt", ".pps", ".pot"}

LEGACY_OFFICE_SUFFIXES = _LEGACY_WORD | _LEGACY_PPT


def legacy_office_to_markdown(file_content: bytes, filename: str) -> str:
    """Extract text from Word 97–2003 / PowerPoint 97–2003 (OLE), no LibreOffice."""
    suffix = Path(filename).suffix.lower()
    if suffix not in LEGACY_OFFICE_SUFFIXES:
        raise ValueError(f"Not a legacy Office suffix: {suffix}")

    try:
        document = next(sharepoint2text.read_bytes(file_content, extension=suffix))
    except StopIteration as exc:
        raise ValueError(f"No content extracted from {filename}") from exc

    slide_mode = suffix in _LEGACY_PPT
    if slide_mode and document.units:
        parts: list[str] = []
        for unit in document.units:
            text = (unit.text or "").strip()
            if not text and unit.title:
                text = unit.title.strip()
            if text:
                index = unit.number if unit.number else len(parts) + 1
                parts.append(f"## Slide {index}\n\n{text}")
        body = "\n\n".join(parts).strip()
        if body:
            return body

    text = document.full_text.strip()
    if not text:
        raise ValueError(f"Empty extraction for {filename}")
    if suffix in _LEGACY_WORD:
        return f"## Document\n\n{text}"
    return f"## Présentation\n\n{text}"