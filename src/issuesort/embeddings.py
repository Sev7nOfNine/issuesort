"""Embeddings client for OpenAI-compatible APIs, stdlib only."""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from typing import Any, Callable, Dict, List, Optional

Opener = Callable[..., Any]


class EmbeddingError(RuntimeError):
    """Raised when the embeddings request fails or is malformed."""


def parse_embeddings(data: Dict[str, Any]) -> List[List[float]]:
    try:
        return [item["embedding"] for item in data["data"]]
    except (KeyError, TypeError):
        raise EmbeddingError(
            "unexpected embeddings response: {0}".format(json.dumps(data)[:300])
        )


def embed(
    texts: List[str],
    *,
    model: str,
    api_key: str,
    base_url: str = "https://api.openai.com/v1",
    timeout: int = 120,
    opener: Optional[Opener] = None,
) -> List[List[float]]:
    if not texts:
        return []
    url = base_url.rstrip("/") + "/embeddings"
    payload = json.dumps({"model": model, "input": texts}).encode("utf-8")
    req = urllib.request.Request(url, data=payload, method="POST")
    req.add_header("Content-Type", "application/json")
    req.add_header("Authorization", "Bearer " + api_key)
    do_open = opener or urllib.request.urlopen
    try:
        with do_open(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8")
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", "replace")
        raise EmbeddingError(
            "embeddings request failed (HTTP {0}): {1}".format(exc.code, body[:500])
        )
    except urllib.error.URLError as exc:
        raise EmbeddingError("embeddings request failed: {0}".format(exc.reason))
    return parse_embeddings(json.loads(raw))
