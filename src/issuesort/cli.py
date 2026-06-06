"""Command-line interface for issuesort."""

from __future__ import annotations

import argparse
import os
import sys
from typing import List, Optional

from . import __version__, github
from .embeddings import EmbeddingError, embed
from .llm import LLMError, suggest_labels
from .triage import triage_issue


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="issuesort",
        description="Triage a GitHub issue: find duplicates and suggest labels.",
    )
    parser.add_argument("--repo", required=True, metavar="OWNER/NAME")
    parser.add_argument("--issue", required=True, type=int, metavar="N")
    parser.add_argument(
        "--embed-model",
        default=os.environ.get("ISSUESORT_EMBED_MODEL", "text-embedding-3-small"),
        metavar="NAME",
        help="embedding model for duplicate detection.",
    )
    parser.add_argument(
        "--model",
        default=os.environ.get("ISSUESORT_MODEL", "gpt-4o-mini"),
        metavar="NAME",
        help="chat model for label suggestion.",
    )
    parser.add_argument(
        "--base-url",
        default=os.environ.get("OPENAI_BASE_URL", "https://api.openai.com/v1"),
        metavar="URL",
    )
    parser.add_argument(
        "--api-key", default=os.environ.get("OPENAI_API_KEY"), metavar="KEY"
    )
    parser.add_argument(
        "--github-token", default=os.environ.get("GITHUB_TOKEN"), metavar="TOKEN"
    )
    parser.add_argument(
        "--threshold",
        type=float,
        default=0.83,
        help="duplicate similarity threshold 0-1 (default 0.83).",
    )
    parser.add_argument(
        "--top", type=int, default=5, help="max duplicates to report (default 5)."
    )
    parser.add_argument(
        "--no-labels", action="store_true", help="skip LLM label suggestion."
    )
    parser.add_argument(
        "--post", action="store_true", help="post the triage as an issue comment."
    )
    parser.add_argument(
        "--apply-labels",
        action="store_true",
        help="apply the suggested labels to the issue.",
    )
    parser.add_argument(
        "--version", action="version", version="%(prog)s {0}".format(__version__)
    )
    return parser


def main(argv: Optional[List[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if not args.api_key:
        parser.exit(2, "issuesort: no API key (set $OPENAI_API_KEY or --api-key)\n")
    if (args.post or args.apply_labels) and not args.github_token:
        parser.exit(2, "issuesort: --post/--apply-labels need $GITHUB_TOKEN\n")

    def embedder(texts: List[str]) -> List[List[float]]:
        return embed(
            texts, model=args.embed_model, api_key=args.api_key, base_url=args.base_url
        )

    label_suggester = None
    if not args.no_labels:
        def label_suggester(title, body, allowed):  # noqa: E306
            return suggest_labels(
                title,
                body,
                allowed,
                model=args.model,
                api_key=args.api_key,
                base_url=args.base_url,
            )

    try:
        result = triage_issue(
            args.repo,
            args.issue,
            embedder=embedder,
            label_suggester=label_suggester,
            github_token=args.github_token,
            threshold=args.threshold,
            top=args.top,
        )
    except (EmbeddingError, LLMError, github.GitHubError) as exc:
        parser.exit(1, "issuesort: {0}\n".format(exc))

    if args.apply_labels and result["labels"]:
        try:
            github.add_labels(
                args.repo, args.issue, result["labels"], token=args.github_token
            )
            sys.stderr.write(
                "issuesort: applied labels {0}\n".format(", ".join(result["labels"]))
            )
        except github.GitHubError as exc:
            parser.exit(1, "issuesort: {0}\n".format(exc))

    if args.post:
        try:
            url = github.post_comment(
                args.repo, args.issue, result["report"], token=args.github_token
            )
            sys.stderr.write("issuesort: posted triage -> {0}\n".format(url))
        except github.GitHubError as exc:
            parser.exit(1, "issuesort: {0}\n".format(exc))
    else:
        sys.stdout.write(result["report"].rstrip() + "\n")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
