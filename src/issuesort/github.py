"""GitHub REST client for issue triage (stdlib only)."""

from __future__ import annotations

import json
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, Callable, Dict, List, Optional

API_ROOT = "https://api.github.com"
Opener = Callable[..., Any]


class GitHubError(RuntimeError):
    """Raised when a GitHub API request fails."""


def _request(
    url: str,
    *,
    token: Optional[str] = None,
    method: str = "GET",
    data: Optional[bytes] = None,
    opener: Optional[Opener] = None,
    timeout: int = 60,
) -> bytes:
    req = urllib.request.Request(url, data=data, method=method)
    req.add_header("Accept", "application/vnd.github+json")
    req.add_header("User-Agent", "issuesort")
    req.add_header("X-GitHub-Api-Version", "2022-11-28")
    if token:
        req.add_header("Authorization", "Bearer " + token)
    if data is not None:
        req.add_header("Content-Type", "application/json")
    do_open = opener or urllib.request.urlopen
    try:
        with do_open(req, timeout=timeout) as resp:
            return resp.read()
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", "replace")
        raise GitHubError("GitHub API error (HTTP {0}): {1}".format(exc.code, body[:300]))
    except urllib.error.URLError as exc:
        raise GitHubError("GitHub request failed: {0}".format(exc.reason))


def get_issue(
    repo: str, number: int, *, token: Optional[str] = None, opener: Optional[Opener] = None
) -> Dict[str, Any]:
    raw = _request(
        "{0}/repos/{1}/issues/{2}".format(API_ROOT, repo, number),
        token=token,
        opener=opener,
    )
    return json.loads(raw.decode("utf-8"))


def list_open_issues(
    repo: str,
    *,
    token: Optional[str] = None,
    exclude: Optional[int] = None,
    max_issues: int = 200,
    opener: Optional[Opener] = None,
) -> List[Dict[str, Any]]:
    """List open issues (pull requests filtered out)."""
    issues: List[Dict[str, Any]] = []
    page = 1
    while len(issues) < max_issues:
        query = urllib.parse.urlencode(
            {"state": "open", "per_page": 100, "page": page}
        )
        raw = _request(
            "{0}/repos/{1}/issues?{2}".format(API_ROOT, repo, query),
            token=token,
            opener=opener,
        )
        batch = json.loads(raw.decode("utf-8"))
        if not batch:
            break
        for item in batch:
            if "pull_request" in item:
                continue  # the issues endpoint also returns PRs
            if exclude is not None and item.get("number") == exclude:
                continue
            issues.append(item)
        page += 1
    return issues[:max_issues]


def get_label_names(
    repo: str, *, token: Optional[str] = None, opener: Optional[Opener] = None
) -> List[str]:
    raw = _request(
        "{0}/repos/{1}/labels?per_page=100".format(API_ROOT, repo),
        token=token,
        opener=opener,
    )
    return [label["name"] for label in json.loads(raw.decode("utf-8"))]


def post_comment(
    repo: str, number: int, body: str, *, token: str, opener: Optional[Opener] = None
) -> str:
    payload = json.dumps({"body": body}).encode("utf-8")
    raw = _request(
        "{0}/repos/{1}/issues/{2}/comments".format(API_ROOT, repo, number),
        token=token,
        method="POST",
        data=payload,
        opener=opener,
    )
    return json.loads(raw.decode("utf-8")).get("html_url", "")


def add_labels(
    repo: str,
    number: int,
    labels: List[str],
    *,
    token: str,
    opener: Optional[Opener] = None,
) -> None:
    if not labels:
        return
    payload = json.dumps({"labels": labels}).encode("utf-8")
    _request(
        "{0}/repos/{1}/issues/{2}/labels".format(API_ROOT, repo, number),
        token=token,
        method="POST",
        data=payload,
        opener=opener,
    )
