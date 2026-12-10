from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from pathlib import Path

from rag_search.config import DEFAULT_MODEL
from rag_search.llm_client import AlbertChatClient

_INVALID_FILENAME_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
_CODE_LIKE_STEM = re.compile(r"^[a-z]{2,6}_(m\d|std|tdc|bud|fcf|dep|fen)[-_a-z0-9]*$", re.IGNORECASE)

SYSTEM_PROMPT = """Tu analyses des documents administratifs ou techniques en français.
Réponds uniquement avec un objet JSON valide, sans markdown ni texte autour."""

USER_PROMPT_TEMPLATE = """À partir du document markdown ci-dessous, produis un JSON avec exactement ces clés :
- "title" : titre court et descriptif du document en français (compréhensible par un humain).
- "suggested_filename" : nom de fichier lisible dérivé du titre (mots français en slug, minuscules, underscores, extension {source_ext}). Ne reprends pas le nom du fichier source ni les codes internes type FCF_M30_002, STD_DEP_… — uniquement un libellé proche du titre.
- "summary" : résumé clair en français (quelques paragraphes courts).
- "keywords" : liste de mots-clés ou expressions courtes (notions principales), sans doublons.

Nom du fichier source (à ne pas recycler dans suggested_filename) : {source_name}

Document :

{markdown}
"""


@dataclass
class SummaryResult:
    title: str
    suggested_filename: str
    summary: str
    keywords: list[str]
    model: str
    raw_response: str


def title_to_filename_slug(title: str, source_ext: str) -> str:
    ascii_title = (
        unicodedata.normalize("NFKD", title.strip())
        .encode("ascii", "ignore")
        .decode("ascii")
    )
    slug = _INVALID_FILENAME_CHARS.sub("", ascii_title)
    slug = re.sub(r"\s+", "_", slug)
    slug = re.sub(r"[^a-zA-Z0-9_-]+", "", slug)
    slug = re.sub(r"_+", "_", slug).strip("_-").lower()
    if not slug:
        slug = "document"
    ext = source_ext if source_ext.startswith(".") else f".{source_ext}"
    if ext and not slug.endswith(ext):
        slug = f"{slug}{ext}"
    return slug[:200]


def normalize_suggested_filename(value: str, source_name: str) -> str:
    name = value.strip()
    if not name:
        return ""
    name = _INVALID_FILENAME_CHARS.sub("-", name)
    name = re.sub(r"\s+", "_", name)
    name = re.sub(r"_+", "_", name).strip("._-")
    source_ext = Path(source_name).suffix.lower()
    if source_ext and not Path(name).suffix:
        name = f"{name}{source_ext}"
    return name[:200]


def finalize_suggested_filename(suggested: str, title: str, source_name: str) -> str:
    """Si le LLM recopie un code source, dériver le nom du titre."""
    normalized = normalize_suggested_filename(suggested, source_name)
    source_stem = Path(source_name).stem.casefold()
    suggested_stem = Path(normalized).stem.casefold()
    source_ext = Path(source_name).suffix.lower() or ".pdf"
    if suggested_stem == source_stem or _CODE_LIKE_STEM.match(suggested_stem):
        return title_to_filename_slug(title, source_ext)
    return normalized


def normalize_keywords(keywords: object) -> list[str]:
    if not isinstance(keywords, list):
        return []
    out: list[str] = []
    seen: set[str] = set()
    for item in keywords:
        if not isinstance(item, str):
            continue
        k = item.strip()
        if k and k.lower() not in seen:
            seen.add(k.lower())
            out.append(k)
    return out


def summarize_markdown(
    markdown: str,
    *,
    source_name: str,
    model: str = DEFAULT_MODEL,
    client: AlbertChatClient | None = None,
) -> SummaryResult:
    client = client or AlbertChatClient()
    source_ext = Path(source_name).suffix.lower() or ".pdf"
    user_content = USER_PROMPT_TEMPLATE.format(
        source_name=source_name,
        source_ext=source_ext,
        markdown=markdown,
    )
    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": user_content},
    ]
    parsed, raw = client.chat_json(messages, model=model)
    title = parsed.get("title")
    if not isinstance(title, str) or not title.strip():
        raise ValueError('LLM JSON missing non-empty "title"')
    suggested = parsed.get("suggested_filename")
    if not isinstance(suggested, str) or not suggested.strip():
        raise ValueError('LLM JSON missing non-empty "suggested_filename"')
    summary = parsed.get("summary")
    if not isinstance(summary, str) or not summary.strip():
        raise ValueError('LLM JSON missing non-empty "summary"')
    keywords = normalize_keywords(parsed.get("keywords"))
    return SummaryResult(
        title=title.strip(),
        suggested_filename=finalize_suggested_filename(suggested, title.strip(), source_name),
        summary=summary.strip(),
        keywords=keywords,
        model=model,
        raw_response=raw,
    )


def source_label(path: Path) -> str:
    return path.name