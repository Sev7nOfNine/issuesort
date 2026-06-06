"""Offline tests for issuesort."""

import json

import pytest

from issuesort import github
from issuesort.cli import build_parser
from issuesort.dedup import cosine, issue_text, rank_duplicates
from issuesort.llm import parse_label_list
from issuesort.triage import build_report, triage_issue


# --- dedup --------------------------------------------------------------------


def test_cosine():
    assert cosine([1, 0], [1, 0]) == pytest.approx(1.0)
    assert cosine([1, 0], [0, 1]) == pytest.approx(0.0)


def test_issue_text_combines():
    assert issue_text("Title", "Body") == "Title\n\nBody"


def test_rank_duplicates_threshold_and_order():
    target = [1.0, 0.0]
    candidates = [
        {"number": 1, "title": "exact", "vector": [1.0, 0.0]},
        {"number": 2, "title": "near", "vector": [0.99, 0.14]},
        {"number": 3, "title": "far", "vector": [0.0, 1.0]},
    ]
    dups = rank_duplicates(target, candidates, threshold=0.83, top=5)
    numbers = [meta["number"] for _, meta in dups]
    assert numbers == [1, 2]  # 3 is below threshold, sorted by score
    assert "vector" not in dups[0][1]


# --- label parsing ------------------------------------------------------------


def test_parse_label_list_json():
    out = parse_label_list('["bug", "Docs"]', ["bug", "docs", "feature"])
    assert out == ["bug", "docs"]


def test_parse_label_list_csv_and_filter():
    out = parse_label_list("bug, made-up, feature", ["bug", "feature"])
    assert out == ["bug", "feature"]


def test_parse_label_list_dedup():
    out = parse_label_list("bug\nbug", ["bug"])
    assert out == ["bug"]


# --- report -------------------------------------------------------------------


def test_build_report_with_dupes_and_labels():
    report = build_report([(0.91, {"number": 7, "title": "same"})], ["bug"])
    assert "#7" in report
    assert "similarity 0.91" in report
    assert "`bug`" in report


def test_build_report_empty():
    report = build_report([], [])
    assert "none found" in report
    assert "none." in report


# --- triage orchestration (fakes) --------------------------------------------


def test_triage_issue_end_to_end(monkeypatch):
    monkeypatch.setattr(
        github, "get_issue", lambda repo, n, **k: {"title": "crash on save", "body": "boom"}
    )
    monkeypatch.setattr(
        github,
        "list_open_issues",
        lambda repo, **k: [
            {"number": 10, "title": "crash when saving", "body": "boom too"},
            {"number": 11, "title": "totally unrelated", "body": "ui color"},
        ],
    )

    def fake_embed(texts):
        # target + #10 are similar; #11 is orthogonal
        table = {
            "crash on save\n\nboom": [1.0, 0.0],
            "crash when saving\n\nboom too": [0.98, 0.2],
            "totally unrelated\n\nui color": [0.0, 1.0],
        }
        return [table[t] for t in texts]

    result = triage_issue(
        "me/proj", 1, embedder=fake_embed, label_suggester=None, threshold=0.8
    )
    dup_numbers = [m["number"] for _, m in result["duplicates"]]
    assert dup_numbers == [10]
    assert result["labels"] == []
    assert "#10" in result["report"]


# --- github helpers -----------------------------------------------------------


class _FakeResp:
    def __init__(self, payload):
        self._p = payload.encode("utf-8")

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def read(self):
        return self._p


def test_list_open_issues_filters_prs():
    pages = [
        json.dumps(
            [
                {"number": 1, "title": "real issue"},
                {"number": 2, "title": "a pr", "pull_request": {"url": "x"}},
            ]
        ),
        json.dumps([]),
    ]
    calls = {"i": 0}

    def fake_opener(req, timeout=0):
        page = pages[calls["i"]]
        calls["i"] += 1
        return _FakeResp(page)

    issues = github.list_open_issues("me/proj", opener=fake_opener)
    numbers = [i["number"] for i in issues]
    assert numbers == [1]


# --- cli ----------------------------------------------------------------------


def test_parser_requires_repo_and_issue():
    with pytest.raises(SystemExit):
        build_parser().parse_args([])


def test_parser_core():
    args = build_parser().parse_args(["--repo", "me/proj", "--issue", "5", "--post"])
    assert args.repo == "me/proj"
    assert args.issue == 5
    assert args.post is True
