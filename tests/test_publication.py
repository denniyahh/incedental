"""Typed issue/PR inventory and duplicate-coverage controls."""

import json
from pathlib import Path

import pytest

from incedental import github, publication
from incedental.github import Issue

REPOSITORY = "example-org/example-repo"


def _issue(
    number: int, *, state: str = "open", title: str = "Parser missing field"
) -> dict[str, object]:
    return {
        "number": number,
        "state": state,
        "html_url": f"https://github.com/{REPOSITORY}/issues/{number}",
        "title": title,
        "body": "The parser drops a required field",
    }


def _pull(
    number: int,
    *,
    state: str = "open",
    title: str = "Fix parser field",
    body: str = "The parser field fix",
) -> dict[str, object]:
    return {
        "number": number,
        "state": state,
        "html_url": f"https://github.com/{REPOSITORY}/pull/{number}",
        "title": title,
        "body": body,
        "pull_request": {},
    }


def _pull_detail(number: int, *, merged: bool = False) -> dict[str, object]:
    return {
        "number": number,
        "state": "closed" if merged else "open",
        "html_url": f"https://github.com/{REPOSITORY}/pull/{number}",
        "title": "Fix parser field",
        "body": "The parser field fix",
        "merged_at": "2026-12-23T00:00:00Z" if merged else None,
    }


def _seed(root: Path, rows: list[dict[str, object]], *, first: object | None = None) -> None:
    (root / "remote.json").write_text(json.dumps(rows), encoding="utf-8")
    settings = {} if first is None else {"first_page": first}
    (root / "settings.json").write_text(json.dumps(settings), encoding="utf-8")


def _seed_pulls(root: Path, *rows: dict[str, object]) -> None:
    (root / "pulls.json").write_text(json.dumps(rows), encoding="utf-8")


def _calls(root: Path) -> list[list[object]]:
    return [json.loads(line) for line in (root / "calls.jsonl").read_text().splitlines()]


def _settings(root: Path, **values: object) -> None:
    (root / "settings.json").write_text(json.dumps(values), encoding="utf-8")


def test_repository_inventory_keeps_open_closed_issue_and_pull_rows(fake_gh: Path) -> None:
    _seed(
        fake_gh,
        [_issue(4, state="closed"), _pull(5, state="closed")],
        first=[_issue(1), _pull(2)],
    )
    _seed_pulls(fake_gh, _pull_detail(2), _pull_detail(5, merged=True))
    inventory = getattr(github, "list_repository_items", github.list_issues)(REPOSITORY)

    observed = [
        (getattr(item, "kind", "issue"), item.number, item.state, item.url) for item in inventory
    ]
    assert observed == [
        ("issue", 1, "open", f"https://github.com/{REPOSITORY}/issues/1"),
        ("pull_request", 2, "open", f"https://github.com/{REPOSITORY}/pull/2"),
        ("issue", 4, "closed", f"https://github.com/{REPOSITORY}/issues/4"),
        ("pull_request", 5, "closed", f"https://github.com/{REPOSITORY}/pull/5"),
    ]


def test_legacy_list_issues_still_filters_pull_rows(fake_gh: Path) -> None:
    _seed(fake_gh, [_pull(5), _issue(4, state="closed")], first=[_issue(1), _pull(2)])

    issues = github.list_issues(REPOSITORY)

    assert issues == (
        Issue(REPOSITORY, 1, "open", "Parser missing field", "The parser drops a required field"),
        Issue(
            REPOSITORY,
            4,
            "closed",
            "Parser missing field",
            "The parser drops a required field",
        ),
    )


def test_inventory_adjacency_empty_and_ordering(fake_gh: Path) -> None:
    adjacent = [_issue(11), _issue(10), _pull(12)]
    _seed_pulls(fake_gh, _pull_detail(12))
    _seed(fake_gh, adjacent)
    first = publication.discover_duplicate_candidates(REPOSITORY, terms=("parser", "field"))
    _seed(fake_gh, list(reversed(adjacent)), first=[adjacent[1]])
    reordered = publication.discover_duplicate_candidates(REPOSITORY, terms=("parser", "field"))
    assert first == reordered
    assert [candidate.number for candidate in first.candidates] == [10, 11, 12]

    _seed(fake_gh, [])
    complete_empty = publication.discover_duplicate_candidates(REPOSITORY, terms=("novel",))
    _settings(fake_gh, incomplete=True)
    incomplete_empty = publication.discover_duplicate_candidates(REPOSITORY, terms=("novel",))
    assert (complete_empty.complete, complete_empty.disposition) == (True, "novel")
    assert (incomplete_empty.complete, incomplete_empty.disposition) == (False, "deferred")


@pytest.mark.parametrize("fault", ["conflict", "discriminator", "page", "transport"])
def test_inventory_conflict_or_malformed_page_is_incomplete(fake_gh: Path, fault: str) -> None:
    row = _issue(1)
    if fault == "conflict":
        _seed(fake_gh, [{**row, "state": "closed"}], first=[row])
    elif fault == "discriminator":
        _seed(fake_gh, [{**_pull(2), "pull_request": "not-an-object"}])
    elif fault == "page":
        _seed(fake_gh, [])
        _settings(fake_gh, incomplete=True)
    else:
        _seed(fake_gh, [])
        _settings(fake_gh, api_fail=True)

    result = publication.discover_duplicate_candidates(REPOSITORY, terms=("parser",))

    assert result.complete is False
    assert result.disposition == "deferred"
    assert result.candidates == ()
    assert result.reason_code in {
        "gh_conflicting_listing",
        "gh_invalid_issue",
        "gh_incomplete_listing",
        "gh_failed",
    }


@pytest.mark.parametrize("merged", [False, True], ids=["open", "merged"])
def test_pull_candidate_never_qualifies_as_issue(fake_gh: Path, merged: bool) -> None:
    matching = _pull(7, state="closed" if merged else "open")
    unrelated = _pull(8, title="Unrelated documentation", body="Documentation wording only")
    _seed(fake_gh, [unrelated, matching])
    _seed_pulls(fake_gh, _pull_detail(7, merged=merged), _pull_detail(8))

    result = publication.discover_duplicate_candidates(REPOSITORY, terms=("parser", "field"))

    assert result.complete is True
    assert result.disposition == "pending"
    assert [(item.kind, item.number, item.state) for item in result.candidates] == [
        ("pull_request", 7, "merged" if merged else "open")
    ]
    assert result.qualifying_issue is None
    pull_endpoints = [
        call[0][-1]
        for call in _calls(fake_gh)
        if str(call[0][-1]).startswith(f"repos/{REPOSITORY}/pulls/")
    ]
    assert pull_endpoints == [f"repos/{REPOSITORY}/pulls/7"]
