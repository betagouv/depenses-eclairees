from __future__ import annotations

import json
import httpx
import pytest
from docx import Document

from rag_search.llm_client import AlbertChatClient, LLMError
from rag_search.pipeline import load_or_convert_markdown, process_file
from rag_search.summarize import summarize_markdown


def _chat_response(content: str) -> dict:
    return {
        "choices": [{"message": {"content": content}}],
        "usage": {"prompt_tokens": 1, "completion_tokens": 1},
    }


def test_ocr_page_image_mock():
    client = httpx.Client(
        transport=httpx.MockTransport(
            lambda req: httpx.Response(200, json=_chat_response("## Page\n\nTexte extrait."))
        )
    )
    albert = AlbertChatClient(api_key="k", base_url="https://example/v1", client=client)
    text = albert.ocr_page_image(b"\xff\xd8\xff\xd9")
    assert "Texte extrait" in text
    client.close()


def test_chat_json_valid():
    client = httpx.Client(
        transport=httpx.MockTransport(
            lambda req: httpx.Response(
                200,
                json=_chat_response(
                    '{"title":"T","suggested_filename":"doc.pdf","summary":"S","keywords":["a"]}'
                ),
            )
        )
    )
    albert = AlbertChatClient(api_key="k", base_url="https://example/v1", client=client)
    parsed, raw = albert.chat_json([{"role": "user", "content": "x"}])
    assert parsed["summary"] == "S"
    assert raw.startswith("{")
    client.close()


def test_chat_json_retry_on_invalid():
    calls = {"n": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        if calls["n"] == 1:
            return httpx.Response(200, json=_chat_response("not-json"))
        return httpx.Response(
            200,
            json=_chat_response('{"title":"T","suggested_filename":"ok.pdf","summary":"OK","keywords":[]}'),
        )

    client = httpx.Client(transport=httpx.MockTransport(handler))
    albert = AlbertChatClient(api_key="k", base_url="https://example/v1", client=client)
    parsed, _ = albert.chat_json([{"role": "user", "content": "x"}], json_retries=1)
    assert parsed["summary"] == "OK"
    assert calls["n"] == 2
    client.close()


def test_chat_json_api_error():
    client = httpx.Client(transport=httpx.MockTransport(lambda req: httpx.Response(429, text="rate limit")))
    albert = AlbertChatClient(api_key="k", base_url="https://example/v1", client=client)
    with pytest.raises(LLMError) as exc_info:
        albert.chat_json([{"role": "user", "content": "x"}])
    assert exc_info.value.status_code == 429
    client.close()


def test_summarize_markdown_mock():
    client = httpx.Client(
        transport=httpx.MockTransport(
            lambda req: httpx.Response(
                200,
                json=_chat_response(
                    json.dumps(
                        {
                            "title": "Contrat type",
                            "suggested_filename": "contrat_type.pdf",
                            "summary": "Résumé test.",
                            "keywords": ["contrat", "contrat", "budget"],
                        },
                        ensure_ascii=False,
                    )
                ),
            )
        )
    )
    albert = AlbertChatClient(api_key="k", base_url="https://example/v1", client=client)
    result = summarize_markdown("# doc\n\ncontenu", source_name="f.docx", client=albert)
    assert result.summary == "Résumé test."
    assert result.keywords == ["contrat", "budget"]
    client.close()


class StubAlbertClient:
    def chat_json(self, messages, model="openweight-medium", temperature=0.0, json_retries=1):
        return (
            {
                "title": "Doc pipeline",
                "suggested_filename": "doc.docx",
                "summary": "Un résumé.",
                "keywords": ["pipeline"],
            },
            "{}",
        )


def test_process_file_writes_meta(tmp_path):
    doc = Document()
    doc.add_paragraph("Contenu pour pipeline.")
    source = tmp_path / "in" / "doc.docx"
    source.parent.mkdir(parents=True)
    doc.save(source)
    md_dir = tmp_path / "md"
    meta_dir = tmp_path / "meta"

    out = process_file(
        source,
        markdown_dir=md_dir,
        meta_dir=meta_dir,
        client=StubAlbertClient(),
        embed_summary=False,
    )

    assert not out.skipped
    assert out.markdown_path.is_file()
    assert out.meta_path.is_file()
    meta = json.loads(out.meta_path.read_text(encoding="utf-8"))
    assert meta["title"] == "Doc pipeline"
    assert meta["suggested_filename"] == "doc_pipeline.docx"
    assert meta["summary"] == "Un résumé."
    assert meta["keywords"] == ["pipeline"]


def test_load_or_convert_reuses_existing_md(tmp_path, monkeypatch):
    md_path = tmp_path / "doc.md"
    md_path.write_text("contenu existant", encoding="utf-8")

    def fail_convert(*args, **kwargs):
        raise AssertionError("convert should not run")

    monkeypatch.setattr("rag_search.pipeline.convert_to_markdown", fail_convert)
    text = load_or_convert_markdown(tmp_path / "doc.pdf", md_path, reconvert=False)
    assert text == "contenu existant"


def test_process_file_skips_when_done(tmp_path):
    doc = Document()
    doc.add_paragraph("x")
    source = tmp_path / "doc.docx"
    doc.save(source)
    md_dir = tmp_path / "md"
    meta_dir = tmp_path / "meta"
    md_dir.mkdir()
    meta_dir.mkdir()
    (md_dir / "doc.md").write_text("md", encoding="utf-8")
    (meta_dir / "doc.json").write_text("{}", encoding="utf-8")
    out = process_file(source, markdown_dir=md_dir, meta_dir=meta_dir)
    assert out.skipped


def test_process_file_llm_error_no_meta(tmp_path):
    doc = Document()
    doc.add_paragraph("x")
    source = tmp_path / "doc.docx"
    doc.save(source)
    md_dir = tmp_path / "md"
    meta_dir = tmp_path / "meta"

    class FailingClient:
        def chat_json(self, *args, **kwargs):
            raise LLMError("fail", status_code=500)

    with pytest.raises(LLMError):
        process_file(
            source,
            markdown_dir=md_dir,
            meta_dir=meta_dir,
            client=FailingClient(),
            embed_summary=False,
        )
    assert (md_dir / "doc.md").is_file()
    assert not (meta_dir / "doc.json").is_file()