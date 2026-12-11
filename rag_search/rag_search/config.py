from __future__ import annotations

import os
from pathlib import Path

DEFAULT_MODEL = "openweight-medium"
DEFAULT_EMBEDDING_MODEL = "openweight-embeddings"
DEFAULT_OCR_MODEL = "openweight-ocr"
DEFAULT_HTTP_TIMEOUT = 600.0
OCR_PAGE_DPI = 200
OCR_MAX_LONG_EDGE = 1540
DEFAULT_OCR_WORKERS = 20


def find_repo_root(start: Path | None = None) -> Path | None:
    """Walk up from start (or cwd) looking for a .env at repo root."""
    current = (start or Path.cwd()).resolve()
    for path in [current, *current.parents]:
        if (path / ".env").is_file():
            return path
        if (path / "rag_search" / "pyproject.toml").is_file() and (path / "docia").is_dir():
            return path
    return None


def load_dotenv_file(path: Path) -> None:
    """Minimal .env loader (KEY=VALUE, optional quotes). Does not override existing env."""
    if not path.is_file():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        if "=" not in line:
            continue
        key, _, value = line.partition("=")
        key = key.strip()
        value = value.strip().strip("'\"")
        if key and key not in os.environ:
            os.environ[key] = value


def ensure_albert_env() -> tuple[str, str]:
    """Return (api_key, base_url). Loads repo .env if vars missing."""
    api_key = os.environ.get("ALBERT_API_KEY")
    base_url = os.environ.get("ALBERT_BASE_URL")
    if not api_key or not base_url:
        root = find_repo_root()
        if root:
            load_dotenv_file(root / ".env")
        api_key = os.environ.get("ALBERT_API_KEY")
        base_url = os.environ.get("ALBERT_BASE_URL")
    if not api_key:
        raise RuntimeError("ALBERT_API_KEY is not set (environment or repo .env)")
    if not base_url:
        raise RuntimeError("ALBERT_BASE_URL is not set (environment or repo .env)")
    return api_key, base_url.rstrip("/")