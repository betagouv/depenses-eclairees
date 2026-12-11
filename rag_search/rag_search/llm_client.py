from __future__ import annotations

import base64
import json
import time
from json import JSONDecodeError
from typing import Any

import httpx

from rag_search.config import (
    DEFAULT_EMBEDDING_MODEL,
    DEFAULT_HTTP_TIMEOUT,
    DEFAULT_MODEL,
    DEFAULT_OCR_MODEL,
    ensure_albert_env,
)

OCR_PAGE_PROMPT = (
    "Extrais tout le texte lisible de cette page de document. "
    "Réponds uniquement avec le contenu en markdown, sans commentaire ni préambule."
)


class LLMError(Exception):
    def __init__(self, message: str, *, status_code: int | None = None, body: Any = None):
        super().__init__(message)
        self.status_code = status_code
        self.body = body


class AlbertChatClient:
    def __init__(
        self,
        api_key: str | None = None,
        base_url: str | None = None,
        timeout: float = DEFAULT_HTTP_TIMEOUT,
        client: httpx.Client | None = None,
    ):
        if api_key is None or base_url is None:
            key, url = ensure_albert_env()
            api_key = api_key or key
            base_url = base_url or url
        self.api_key = api_key
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self._client = client

    def _post_json(self, url: str, payload: dict, *, network_retries: int = 2) -> dict:
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }
        attempts = 1 + max(0, network_retries)
        last_network_error: Exception | None = None
        for attempt in range(attempts):
            try:
                if self._client is not None:
                    response = self._client.post(url, headers=headers, json=payload, timeout=self.timeout)
                else:
                    response = httpx.post(url, headers=headers, json=payload, timeout=self.timeout)
            except (httpx.TimeoutException, httpx.ConnectError) as exc:
                last_network_error = exc
                if attempt >= attempts - 1:
                    raise LLMError(
                        f"Albert API network error ({exc.__class__.__name__})",
                        body=str(exc),
                    ) from exc
                time.sleep(15 * (attempt + 1))
                continue
            if response.status_code >= 400:
                raise LLMError(
                    f"Albert API error HTTP_{response.status_code}",
                    status_code=response.status_code,
                    body=response.text,
                )
            return response.json()
        raise LLMError("Unexpected HTTP flow", body=str(last_network_error))

    def _post_chat(self, payload: dict) -> dict:
        url = f"{self.base_url}/chat/completions"
        return self._post_json(url, payload)

    def ocr_page_image(
        self,
        image_jpeg: bytes,
        *,
        model: str = DEFAULT_OCR_MODEL,
        max_tokens: int = 4096,
    ) -> str:
        """OCR one page via Albert openweight-ocr (LightOnOCR) on /v1/chat/completions."""
        b64 = base64.b64encode(image_jpeg).decode("utf-8")
        data_uri = f"data:image/jpeg;base64,{b64}"
        payload = {
            "model": model,
            "messages": [
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": OCR_PAGE_PROMPT},
                        {"type": "image_url", "image_url": {"url": data_uri}},
                    ],
                }
            ],
            "temperature": 0.2,
            "max_tokens": max_tokens,
        }
        data = self._post_chat(payload)
        return data["choices"][0]["message"]["content"].strip()

    def chat_json(
        self,
        messages: list[dict[str, str]],
        *,
        model: str = DEFAULT_MODEL,
        temperature: float = 0.0,
        json_retries: int = 1,
    ) -> tuple[dict, str]:
        """Returns (parsed_object, raw_content). Retries once on JSON decode failure."""
        payload = {
            "model": model,
            "messages": messages,
            "temperature": temperature,
            "response_format": {"type": "json_object"},
        }
        attempt_messages = [m.copy() for m in messages]
        last_raw = ""
        attempts = 1 + max(0, json_retries)
        for attempt in range(attempts):
            data = self._post_chat(payload if attempt == 0 else {**payload, "messages": attempt_messages})
            raw = data["choices"][0]["message"]["content"].strip()
            last_raw = raw
            try:
                parsed = json.loads(raw)
            except JSONDecodeError as exc:
                if attempt >= attempts - 1:
                    raise LLMError(
                        f"Invalid JSON from model: {exc!s}",
                        body=raw,
                    ) from exc
                attempt_messages.append({"role": "assistant", "content": raw})
                attempt_messages.append(
                    {
                        "role": "user",
                        "content": f"Corrige le JSON pour qu'il soit valide. Erreur: {exc!s}",
                    }
                )
                continue
            if not isinstance(parsed, dict):
                raise LLMError("Model JSON must be an object", body=raw)
            return parsed, raw
        raise LLMError("Unexpected chat_json flow", body=last_raw)

    def embed_texts(
        self,
        texts: list[str],
        *,
        model: str = DEFAULT_EMBEDDING_MODEL,
    ) -> list[list[float]]:
        if not texts:
            return []
        url = f"{self.base_url}/embeddings"
        payload = {"model": model, "input": texts, "encoding_format": "float"}
        data = self._post_json(url, payload)
        items = sorted(data.get("data", []), key=lambda row: row.get("index", 0))
        vectors: list[list[float]] = []
        for row in items:
            embedding = row.get("embedding")
            if not isinstance(embedding, list):
                raise LLMError("Invalid embeddings response", body=data)
            vectors.append([float(x) for x in embedding])
        if len(vectors) != len(texts):
            raise LLMError("Embeddings count mismatch", body=data)
        return vectors

    def embed_text(self, text: str, *, model: str = DEFAULT_EMBEDDING_MODEL) -> list[float]:
        return self.embed_texts([text], model=model)[0]