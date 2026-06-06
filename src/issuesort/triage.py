"""Orchestrate issue triage: duplicates + label suggestions, then a report."""

from __future__ import annotations

from typing import Any, Callable, Dict, List, Optional

from . import github
from .dedup import Duplicate, issue_text, rank_duplicates

Embedder = Callable[[List[str]], List[List[float]]]
LabelSuggester = Callable[[str, str, List[str]], List[str]]


def build_report(duplicates: List[Duplicate], labels: List[str]) -> str:
    """Render a markdown triage comment."""
    lines = ["## issuesort triage", ""]

    if duplicates:
        lines.append("**Possible duplicates:**")
        for score, meta in duplicates:
            lines.append(
                "- #{0} {1} _(similarity {2:.2f})_".format(
                    meta.get("number"), meta.get("title", ""), score
                )
            )
    else:
        lines.append("**Possible duplicates:** none found.")
    lines.append("")

    if labels:
        lines.append("**Suggested labels:** " + ", ".join("`{0}`".format(l) for l in labels))
    else:
        lines.append("**Suggested labels:** none.")
    lines.append("")
    return "\n".join(lines)


def triage_issue(
    repo: str,
    number: int,
    *,
    embedder: Embedder,
    label_suggester: Optional[LabelSuggester] = None,
    github_token: Optional[str] = None,
    threshold: float = 0.83,
    top: int = 5,
    max_issues: int = 200,
) -> Dict[str, Any]:
    """Triage one issue. Returns duplicates, suggested labels and a report."""
    issue = github.get_issue(repo, number, token=github_token)
    title = issue.get("title", "")
    body = issue.get("body", "") or ""

    candidates = github.list_open_issues(
        repo, token=github_token, exclude=number, max_issues=max_issues
    )

    duplicates: List[Duplicate] = []
    if candidates:
        texts = [issue_text(title, body)]
        texts.extend(issue_text(c.get("title", ""), c.get("body", "")) for c in candidates)
        vectors = embedder(texts)
        target_vec = vectors[0]
        enriched = []
        for cand, vec in zip(candidates, vectors[1:]):
            enriched.append(
                {"number": cand.get("number"), "title": cand.get("title", ""), "vector": vec}
            )
        duplicates = rank_duplicates(
            target_vec, enriched, threshold=threshold, top=top
        )

    labels: List[str] = []
    if label_suggester is not None:
        allowed = github.get_label_names(repo, token=github_token)
        labels = label_suggester(title, body, allowed)

    return {
        "duplicates": duplicates,
        "labels": labels,
        "report": build_report(duplicates, labels),
    }
