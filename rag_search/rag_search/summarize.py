from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from rag_search.config import DEFAULT_MODEL
from rag_search.llm_client import AlbertChatClient

SYSTEM_PROMPT = """Tu analyses des documents administratifs ou techniques en français.
Réponds uniquement avec un objet JSON valide, sans markdown ni texte autour."""

USER_PROMPT_TEMPLATE = """À partir du document markdown ci-dessous, produis un JSON avec exactement ces clés :
- "summary" : résumé clair en français (quelques paragraphes courts).
- "keywords" : liste de mots-clés ou expressions courtes (notions principales), sans doublons.

Document ({source_name}) :

{markdown}
"""


@dataclass
class SummaryResult:
    summary: str
    keywords: list[str]
    model: str
    raw_response: str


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
    user_content = USER_PROMPT_TEMPLATE.format(source_name=source_name, markdown=markdown)
    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": user_content},
    ]
    parsed, raw = client.chat_json(messages, model=model)
    summary = parsed.get("summary")
    if not isinstance(summary, str) or not summary.strip():
        raise ValueError('LLM JSON missing non-empty "summary"')
    keywords = normalize_keywords(parsed.get("keywords"))
    return SummaryResult(
        summary=summary.strip(),
        keywords=keywords,
        model=model,
        raw_response=raw,
    )


def source_label(path: Path) -> str:
    return path.name