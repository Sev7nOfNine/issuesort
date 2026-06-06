"""Chat-completion client + label suggestion, stdlib only."""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from typing import Any, Callable, Dict, List, Optional

Opener = Callable[..., Any]


class LLMError(RuntimeError):
    """Raised when the chat request fails or is malformed."""


def extract_message(data: Dict[str, Any]) -> str:
    try:
        content = data["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError):
        raise LLMError("unexpected LLM response: {0}".format(json.dumps(data)[:300]))
    if not isinstance(content, str):
        raise LLMError("LLM returned non-text content")
    return content.strip()


def chat_completion(
    messages: List[Dict[str, str]],
    *,
    model: str,
    api_key: str,
    base_url: str = "https://api.openai.com/v1",
    temperature: float = 0.0,
    timeout: int = 120,
    opener: Optional[Opener] = None,
) -> str:
    url = base_url.rstrip("/") + "/chat/completions"
    payload = json.dumps(
        {"model": model, "messages": messages, "temperature": temperature}
    ).encode("utf-8")
    req = urllib.request.Request(url, data=payload, method="POST")
    req.add_header("Content-Type", "application/json")
    req.add_header("Authorization", "Bearer " + api_key)
    do_open = opener or urllib.request.urlopen
    try:
        with do_open(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8")
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", "replace")
        raise LLMError("LLM request failed (HTTP {0}): {1}".format(exc.code, body[:500]))
    except urllib.error.URLError as exc:
        raise LLMError("LLM request failed: {0}".format(exc.reason))
    return extract_message(json.loads(raw))


def parse_label_list(reply: str, allowed: List[str]) -> List[str]:
    """Parse a model reply into a clean list of labels from the allowed set.

    Accepts a JSON array or a comma/newline separated list, and only keeps
    labels that actually exist on the repository (case-insensitive match).
    """
    candidates: List[str] = []
    reply = reply.strip()
    parsed = None
    if reply.startswith("["):
        try:
            parsed = json.loads(reply)
        except json.JSONDecodeError:
            parsed = None
    if isinstance(parsed, list):
        candidates = [str(x) for x in parsed]
    else:
        for piece in reply.replace("\n", ",").split(","):
            piece = piece.strip().strip("-*`\"' ")
            if piece:
                candidates.append(piece)

    lookup = {label.lower(): label for label in allowed}
    result: List[str] = []
    for cand in candidates:
        match = lookup.get(cand.lower())
        if match and match not in result:
            result.append(match)
    return result


def suggest_labels(
    title: str,
    body: str,
    allowed: List[str],
    *,
    model: str,
    api_key: str,
    base_url: str = "https://api.openai.com/v1",
    opener: Optional[Opener] = None,
) -> List[str]:
    """Ask the model which of the repo's labels fit an issue."""
    if not allowed:
        return []
    system = (
        "You label GitHub issues. Choose only from the provided label list. "
        "Return a JSON array of the labels that apply (zero or more). "
        "Do not invent labels."
    )
    user = "Available labels: {0}\n\nIssue title: {1}\n\nIssue body:\n{2}".format(
        ", ".join(allowed), title, (body or "")[:4000]
    )
    reply = chat_completion(
        [{"role": "system", "content": system}, {"role": "user", "content": user}],
        model=model,
        api_key=api_key,
        base_url=base_url,
        opener=opener,
    )
    return parse_label_list(reply, allowed)
