"""Duplicate detection by embedding similarity."""

from __future__ import annotations

import math
from typing import Dict, List, Sequence, Tuple

Duplicate = Tuple[float, Dict[str, object]]


def cosine(a: Sequence[float], b: Sequence[float]) -> float:
    if len(a) != len(b):
        raise ValueError("vectors have different lengths")
    dot = sum(x * y for x, y in zip(a, b))
    norm_a = math.sqrt(sum(x * x for x in a))
    norm_b = math.sqrt(sum(y * y for y in b))
    if norm_a == 0.0 or norm_b == 0.0:
        return 0.0
    return dot / (norm_a * norm_b)


def issue_text(title: str, body: str) -> str:
    """Combine an issue's title and body into a single text for embedding."""
    body = (body or "").strip()
    return "{0}\n\n{1}".format(title.strip(), body[:4000]).strip()


def rank_duplicates(
    target_vec: Sequence[float],
    candidates: List[Dict[str, object]],
    *,
    threshold: float = 0.83,
    top: int = 5,
) -> List[Duplicate]:
    """Return candidates similar to the target above ``threshold``, best first.

    Each candidate must hold a ``vector`` key plus whatever metadata callers
    want back (e.g. ``number``, ``title``).
    """
    scored: List[Duplicate] = []
    for cand in candidates:
        vec = cand.get("vector")
        if not vec:
            continue
        score = cosine(target_vec, vec)  # type: ignore[arg-type]
        if score >= threshold:
            meta = {key: value for key, value in cand.items() if key != "vector"}
            scored.append((score, meta))
    scored.sort(key=lambda item: item[0], reverse=True)
    return scored[:top]
