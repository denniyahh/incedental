"""Offline controls for the first-target incident-triage validation."""

import hashlib
import json
import os
import re
import shlex
import shutil
import subprocess
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import cast

import pytest
from test_execute import _Approval
from test_execute_fork import _producer_case, _producer_cli, _producer_draft, _producer_seal, _rows
from test_execute_fork import fork_approval as fork_approval
from test_execute_remote import _posts
from test_execute_remote import remote_approval as remote_approval
from test_fork_mirrors import FORK, _fork_pages, _mirror, _url
from test_fork_mirrors import fork_gh as fork_gh

from incedental.config import load_profile
from incedental.pii import ScanError, ScanSubject, scan_strings

UPSTREAM = "example-org/example-repo"
EXECUTABLE_ACTIONS = {"CREATE_NEW", "ADD_EVIDENCE", "LINK_ONLY"}
PRIVATE_PASSAGE = "synthetic private passage alpha"
_OID = re.compile(r"[0-9a-f]{40}\Z")
_OFFLINE_REVISION = "a" * 40
_SEARCH_LIMIT = 100
_SEARCH_FIELDS = "number,url,title,state,isPullRequest"
_FORBIDDEN_REPORT_TEXT = (
    PRIVATE_PASSAGE,
    "raw remote secret",
)
_ABSOLUTE_POSIX_PATH = re.compile(r"(?<![A-Za-z0-9_:/])/(?:[^/\s]+/)*[^/\s]+")
_ABSOLUTE_WINDOWS_PATH = re.compile(r"(?i)(?<![A-Za-z0-9_])[a-z]:[\\/][^\s]+")
_UNC_PATH = re.compile(r"(?<!\\)\\\\[^\\\s]+\\[^\\\s]+")


@dataclass(frozen=True)
class Decision:
    """One fixed, sanitized offline decision."""

    status: str
    reason: str | None
    action: str | None


@dataclass(frozen=True)
class SearchObservation:
    """A complete or failed search without retained remote prose."""

    complete: bool
    rows: tuple[Mapping[str, object], ...] = ()


def _hold(reason: str) -> Decision:
    return Decision("HOLD", reason, None)


def _classify_freshness(
    *,
    remote_oid: str | None,
    local_oid: str | None,
    immutable: bool,
    evidence: str | None,
    fixing_evidence: str = "present",
) -> Decision:
    if (
        remote_oid is None
        or local_oid is None
        or not _OID.fullmatch(remote_oid)
        or remote_oid != local_oid
        or not immutable
    ):
        return _hold("base_unavailable")
    if evidence is None or not re.fullmatch(r"[^:\n]+:\d+", evidence):
        return _hold("code_evidence_unavailable")
    if fixing_evidence in {"weak", "conflicting"}:
        return _hold("code_evidence_unavailable")
    return Decision("READY", None, None)


def _classify_search(
    *,
    code_verdict: str,
    open_search: SearchObservation,
    closed_search: SearchObservation,
    material_evidence: str | None,
) -> Decision:
    if code_verdict == "unclassified":
        return _hold("unclassified")
    if not open_search.complete or not closed_search.complete:
        return _hold("upstream_search_unavailable")
    rows = (*open_search.rows, *closed_search.rows)
    if rows and all(row.get("isPullRequest") is True for row in rows):
        return _hold("upstream_search_unavailable")
    issue_rows = [row for row in rows if row.get("isPullRequest") is not True]
    exact: set[tuple[int, str]] = set()
    for row in issue_rows:
        if row.get("exact") is not True:
            continue
        number, state = row.get("number"), row.get("state")
        if type(number) is not int or number <= 0 or state not in ("open", "closed"):
            return _hold("upstream_search_unavailable")
        exact.add((number, state))
    if len(exact) > 1:
        return _hold("upstream_search_unavailable")
    if exact:
        _, state = next(iter(exact))
        if state == "closed":
            return Decision("READY", None, "LINK_ONLY")
        if material_evidence is None:
            return _hold("material_evidence_unavailable")
        if material_evidence in {
            "newer_affected_version",
            "verified_path_or_verb",
            "minimal_reproduction",
        }:
            return Decision("READY", None, "ADD_EVIDENCE")
        return Decision("READY", None, "LINK_ONLY")
    if code_verdict in {"new-upstream-bug", "new-upstream-enhancement"}:
        return Decision("READY", None, "CREATE_NEW")
    return Decision("READY", None, None)


def _classify_mirror(report: Mapping[str, object], number: int) -> Decision:
    if report.get("missing") is None:
        return _hold("mirror_inventory_unavailable")
    ambiguous = cast(Mapping[str, object], report.get("ambiguous", {}))
    if str(number) in ambiguous:
        return _hold("mirror_ambiguous")
    mirrors = cast(Mapping[str, object], report.get("mirrors", {}))
    if str(number) in mirrors:
        return Decision("READY", None, "REUSE")
    missing = report.get("missing")
    if isinstance(missing, list) and number in missing:
        return Decision("READY", None, "CONFIRMED_ABSENCE")
    return _hold("mirror_inventory_unavailable")


def _isolated_git_env(root: Path) -> dict[str, str]:
    home = root / "home"
    xdg = root / "xdg"
    home.mkdir()
    xdg.mkdir()
    return {
        **{key: value for key, value in os.environ.items() if not key.startswith("GIT_")},
        "HOME": str(home),
        "XDG_CONFIG_HOME": str(xdg),
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_CONFIG_GLOBAL": os.devnull,
        "LC_ALL": "C",
    }


def _git(repo: Path, env: Mapping[str, str], *args: str) -> str:
    git = shutil.which("git")
    assert git is not None
    result = subprocess.run(
        [git, "-C", str(repo), *args],
        env=env,
        capture_output=True,
        text=True,
        check=False,
        timeout=8,
    )
    assert result.returncode == 0, result.stderr
    return result.stdout.strip()


@pytest.mark.parametrize("inherit_git_paths", [False, True])
def test_pinned_oid_survives_checkout_drift(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, inherit_git_paths: bool
) -> None:
    for key in tuple(os.environ):
        if key.startswith("GIT_"):
            monkeypatch.delenv(key)
    if inherit_git_paths:
        outer = tmp_path / "outer"
        outer.mkdir()
        outer_env = _isolated_git_env(outer)
        _git(outer, outer_env, "init", "-b", "main")
        _git(outer, outer_env, "config", "user.name", "Synthetic Test")
        _git(outer, outer_env, "config", "user.email", "synthetic@example.invalid")
        (outer / "outer.txt").write_text("outer control\n", encoding="utf-8")
        _git(outer, outer_env, "add", "outer.txt")
        _git(outer, outer_env, "commit", "-m", "outer control")
        outer_head = _git(outer, outer_env, "rev-parse", "HEAD")
        outer_index = outer / ".git" / "index"
        outer_index_bytes = outer_index.read_bytes()
        monkeypatch.setenv("GIT_DIR", str(outer / ".git"))
        monkeypatch.setenv("GIT_INDEX_FILE", str(outer_index))

    env = _isolated_git_env(tmp_path)
    repo = tmp_path / "repo"
    repo.mkdir()
    _git(repo, env, "init", "-b", "main")
    _git(repo, env, "config", "user.name", "Synthetic Test")
    _git(repo, env, "config", "user.email", "synthetic@example.invalid")
    evidence = repo / "evidence.txt"
    evidence.write_text("pinned-value\n", encoding="utf-8")
    _git(repo, env, "add", "evidence.txt")
    _git(repo, env, "commit", "-m", "first")
    pinned_oid = _git(repo, env, "rev-parse", "HEAD")

    evidence.write_text("checkout-drift-value\n", encoding="utf-8")
    _git(repo, env, "commit", "-am", "second")

    assert _git(repo, env, "show", f"{pinned_oid}:evidence.txt") == "pinned-value"
    assert evidence.read_text(encoding="utf-8") == "checkout-drift-value\n"
    assert _git(repo, env, "show", "HEAD:evidence.txt") == "checkout-drift-value"
    assert (repo / ".git").is_dir()
    if inherit_git_paths:
        assert _git(outer, outer_env, "rev-parse", "HEAD") == outer_head
        assert outer_index.read_bytes() == outer_index_bytes


@pytest.mark.parametrize(
    ("change", "reason"),
    [
        ("remote_failed", "base_unavailable"),
        ("mismatch", "base_unavailable"),
        ("mutable", "base_unavailable"),
        ("missing_evidence", "code_evidence_unavailable"),
        ("weak_fix", "code_evidence_unavailable"),
        ("conflicting_fix", "code_evidence_unavailable"),
    ],
)
def test_freshness_gate_has_isolated_failing_controls(change: str, reason: str) -> None:
    oid = "a" * 40
    values: dict[str, object] = {
        "remote_oid": oid,
        "local_oid": oid,
        "immutable": True,
        "evidence": "src/cache.py:19",
        "fixing_evidence": "present",
    }
    assert _classify_freshness(**values) == Decision("READY", None, None)  # type: ignore[arg-type]
    if change == "remote_failed":
        values["remote_oid"] = None
    elif change == "mismatch":
        values["local_oid"] = "b" * 40
    elif change == "mutable":
        values["immutable"] = False
    elif change == "missing_evidence":
        values["evidence"] = None
    elif change == "weak_fix":
        values["fixing_evidence"] = "weak"
    else:
        values["fixing_evidence"] = "conflicting"
    blocked = _classify_freshness(**values)  # type: ignore[arg-type]
    assert (blocked.status, blocked.reason, blocked.action) == ("HOLD", reason, None)


_READ_ONLY_GH = r"""#!/usr/bin/env python3
import json
import os
import re
import sys
from pathlib import Path

root = Path(os.environ["FIRST_TARGET_FAKE_GH"])
args = sys.argv[1:]
remote = root / "remote.json"
before = remote.read_bytes()
allowed = False
if len(args) == 12 and args[:5] == [
    "search", "issues", "--repo", "example-org/example-repo", "--state",
]:
    allowed = (
        args[5] in {"open", "closed"}
        and args[6:11] == ["--limit", "100", "--json", "number,url,title,state,isPullRequest", "--"]
        and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*", args[11]) is not None
    )
elif args[:3] == ["api", "--method", "GET"]:
    allowed = len(args) == 4 and args[3].startswith("repos/example-org/example-repo/")
if not allowed:
    assert remote.read_bytes() == before
    raise SystemExit(64)
with (root / "calls.jsonl").open("a", encoding="utf-8") as stream:
    stream.write(json.dumps(args) + "\n")
response = root / "search.json"
print(response.read_text() if args[:2] == ["search", "issues"] and response.exists() else "[]")
"""


def _read_only_gh(tmp_path: Path) -> tuple[Path, dict[str, str]]:
    root = tmp_path / "read-only-gh"
    root.mkdir()
    executable = root / "gh"
    executable.write_text(_READ_ONLY_GH, encoding="utf-8")
    executable.chmod(0o700)
    (root / "remote.json").write_text('{"effects":[]}', encoding="utf-8")
    (root / "calls.jsonl").write_text("", encoding="utf-8")
    env = {
        **os.environ,
        "FIRST_TARGET_FAKE_GH": str(root),
        "PATH": os.pathsep.join((str(root), os.environ.get("PATH", ""))),
        "GH_PROMPT_DISABLED": "1",
    }
    for token in ("GH_TOKEN", "GITHUB_TOKEN", "GH_ENTERPRISE_TOKEN", "GITHUB_ENTERPRISE_TOKEN"):
        env.pop(token, None)
    return root, env


def _fake_gh(root: Path, env: Mapping[str, str], *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [str(root / "gh"), *args],
        env=env,
        capture_output=True,
        text=True,
        check=False,
        timeout=5,
    )


def _search_session(
    root: Path, env: Mapping[str, str], identifiers: Sequence[str], states: Sequence[str]
) -> Decision:
    if not identifiers or any(
        re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*", value) is None
        or value.casefold() in {"and", "or", "not"}
        for value in identifiers
    ):
        return _hold("private_identifier")
    if set(states) != {"open", "closed"}:
        return _hold("upstream_search_unavailable")
    for identifier in identifiers:
        for state in states:
            result = _fake_gh(
                root,
                env,
                "search",
                "issues",
                "--repo",
                UPSTREAM,
                "--state",
                state,
                "--limit",
                str(_SEARCH_LIMIT),
                "--json",
                _SEARCH_FIELDS,
                "--",
                identifier,
            )
            if result.returncode != 0:
                return _hold("upstream_search_unavailable")
            try:
                rows = json.loads(result.stdout)
            except json.JSONDecodeError:
                return _hold("upstream_search_unavailable")
            if not isinstance(rows, list) or len(rows) >= _SEARCH_LIMIT:
                return _hold("upstream_search_unavailable")
            for row in rows:
                if (
                    not isinstance(row, dict)
                    or type(row.get("number")) is not int
                    or row["number"] <= 0
                    or not isinstance(row.get("title"), str)
                    or row.get("state") not in ("open", "closed")
                    or type(row.get("isPullRequest")) is not bool
                    or row.get("url")
                    != f"https://github.com/{UPSTREAM}/"
                    f"{'pull' if row['isPullRequest'] else 'issues'}/{row['number']}"
                ):
                    return _hold("upstream_search_unavailable")
    return Decision("READY", None, None)


def test_read_allowlist_accepts_only_complete_reads(tmp_path: Path) -> None:
    root, env = _read_only_gh(tmp_path)
    before = (root / "remote.json").read_bytes()
    assert (
        _search_session(root, env, ["cache", "resolve-model"], ["open", "closed"]).status == "READY"
    )
    calls = [
        json.loads(line) for line in (root / "calls.jsonl").read_text(encoding="utf-8").splitlines()
    ]
    assert [call[5] for call in calls] == ["open", "closed", "open", "closed"]
    assert [call[11:] for call in calls] == [
        ["cache"],
        ["cache"],
        ["resolve-model"],
        ["resolve-model"],
    ]
    get = _fake_gh(root, env, "api", "--method", "GET", f"repos/{UPSTREAM}/issues/12")
    assert get.returncode == 0
    assert (root / "remote.json").read_bytes() == before


@pytest.mark.parametrize(
    "args",
    [
        ("issue", "create", "--repo", UPSTREAM),
        ("issue", "comment", "12", "--repo", UPSTREAM),
        ("api", "--method", "POST", f"repos/{UPSTREAM}/issues"),
        ("search", "issues", "--repo", UPSTREAM, "--json", "number,url,title,isPullRequest"),
        (
            "search",
            "issues",
            "--repo",
            UPSTREAM,
            "--state",
            "closed",
            "--limit",
            str(_SEARCH_LIMIT),
            "--json",
            _SEARCH_FIELDS,
            "--",
            "is:issue cache",
        ),
    ],
)
def test_read_allowlist_rejects_write_or_incomplete_shapes(
    tmp_path: Path, args: tuple[str, ...]
) -> None:
    root, env = _read_only_gh(tmp_path)
    before = (root / "remote.json").read_bytes()
    assert _fake_gh(root, env, *args).returncode == 64
    assert (root / "remote.json").read_bytes() == before


def test_read_allowlist_rejects_one_state_and_private_input(tmp_path: Path) -> None:
    root, env = _read_only_gh(tmp_path)
    assert _search_session(root, env, ["cache"], ["open"]) == _hold("upstream_search_unavailable")
    calls_before = (root / "calls.jsonl").read_bytes()
    assert _search_session(root, env, [PRIVATE_PASSAGE], ["open", "closed"]) == _hold(
        "private_identifier"
    )
    assert (root / "calls.jsonl").read_bytes() == calls_before
    assert PRIVATE_PASSAGE.encode() not in calls_before
    assert json.loads((root / "remote.json").read_bytes()) == {"effects": []}


@pytest.mark.parametrize("identifier", ["AND", "or", "Not"])
def test_search_rejects_reserved_words_before_calling_gh(tmp_path: Path, identifier: str) -> None:
    root, env = _read_only_gh(tmp_path)
    assert _search_session(root, env, [identifier], ["open", "closed"]) == _hold(
        "private_identifier"
    )
    assert (root / "calls.jsonl").read_bytes() == b""


def test_search_holds_on_malformed_structured_result(tmp_path: Path) -> None:
    root, env = _read_only_gh(tmp_path)
    (root / "search.json").write_text('[{"number":12}]', encoding="utf-8")
    assert _search_session(root, env, ["cache"], ["open", "closed"]) == _hold(
        "upstream_search_unavailable"
    )


@pytest.mark.parametrize("count", (_SEARCH_LIMIT - 1, _SEARCH_LIMIT))
def test_search_holds_at_the_result_bound(tmp_path: Path, count: int) -> None:
    root, env = _read_only_gh(tmp_path)
    rows = [
        {
            "number": number,
            "url": f"https://github.com/{UPSTREAM}/issues/{number}",
            "title": "cache",
            "state": "open",
            "isPullRequest": False,
        }
        for number in range(1, count + 1)
    ]
    (root / "search.json").write_text(json.dumps(rows), encoding="utf-8")
    expected = (
        _hold("upstream_search_unavailable")
        if count == _SEARCH_LIMIT
        else Decision("READY", None, None)
    )
    assert _search_session(root, env, ["cache"], ["open", "closed"]) == expected


@pytest.mark.parametrize(
    ("case", "reason"),
    [
        ("failed", "upstream_search_unavailable"),
        ("uncertain", "upstream_search_unavailable"),
        ("pull_request_only", "upstream_search_unavailable"),
        ("conflicting", "upstream_search_unavailable"),
        ("unclassified", "unclassified"),
    ],
)
def test_search_failures_and_unknowns_hold(case: str, reason: str) -> None:
    open_search = SearchObservation(True)
    closed_search = SearchObservation(True)
    verdict = "new-upstream-bug"
    if case in {"failed", "uncertain"}:
        open_search = SearchObservation(False)
    elif case == "pull_request_only":
        open_search = SearchObservation(True, ({"isPullRequest": True},))
    elif case == "conflicting":
        open_search = SearchObservation(
            True, ({"isPullRequest": False, "exact": True, "number": 12, "state": "open"},)
        )
        closed_search = SearchObservation(
            True, ({"isPullRequest": False, "exact": True, "number": 12, "state": "closed"},)
        )
    else:
        verdict = "unclassified"
    decision = _classify_search(
        code_verdict=verdict,
        open_search=open_search,
        closed_search=closed_search,
        material_evidence="none",
    )
    assert decision == _hold(reason)
    assert decision.action not in EXECUTABLE_ACTIONS


def test_search_exact_mapping_and_confirmed_absence() -> None:
    empty = SearchObservation(True)
    created = _classify_search(
        code_verdict="new-upstream-enhancement",
        open_search=empty,
        closed_search=empty,
        material_evidence="none",
    )
    assert created.action == "CREATE_NEW"
    linked = _classify_search(
        code_verdict="new-upstream-bug",
        open_search=empty,
        closed_search=SearchObservation(
            True, ({"isPullRequest": False, "exact": True, "number": 12, "state": "closed"},)
        ),
        material_evidence="none",
    )
    assert linked.action == "LINK_ONLY"


@pytest.mark.parametrize(
    ("second_row", "expected"),
    [
        ({"exact": True, "number": 12, "state": "open"}, Decision("READY", None, "LINK_ONLY")),
        ({"exact": True, "number": 12}, _hold("upstream_search_unavailable")),
        ({"exact": True, "number": 13, "state": "open"}, _hold("upstream_search_unavailable")),
    ],
)
def test_search_reconciles_exact_matches_by_number_and_state(
    second_row: Mapping[str, object],
    expected: Decision,
) -> None:
    first = {"exact": True, "number": 12, "state": "open"}
    assert (
        _classify_search(
            code_verdict="new-upstream-bug",
            open_search=SearchObservation(True, (first, second_row)),
            closed_search=SearchObservation(True),
            material_evidence="none",
        )
        == expected
    )


@pytest.mark.parametrize(
    ("material_evidence", "expected"),
    [
        (None, _hold("material_evidence_unavailable")),
        ("none", Decision("READY", None, "LINK_ONLY")),
        ("newer_affected_version", Decision("READY", None, "ADD_EVIDENCE")),
        ("verified_path_or_verb", Decision("READY", None, "ADD_EVIDENCE")),
        ("minimal_reproduction", Decision("READY", None, "ADD_EVIDENCE")),
    ],
)
def test_open_exact_match_requires_material_evidence(
    material_evidence: str | None, expected: Decision
) -> None:
    decision = _classify_search(
        code_verdict="new-upstream-bug",
        open_search=SearchObservation(
            True, ({"isPullRequest": False, "exact": True, "number": 12, "state": "open"},)
        ),
        closed_search=SearchObservation(True),
        material_evidence=material_evidence,
    )
    assert decision == expected


def _safe_snapshot(approval: _Approval, fake: Path) -> tuple[object, ...]:
    directory = tuple(
        sorted(
            (
                path.name,
                path.stat().st_mode,
                path.stat().st_size,
                hashlib.sha256(path.read_bytes()).hexdigest(),
            )
            for path in approval.log.parent.iterdir()
            if path.is_file()
        )
    )
    return (
        approval.log.read_bytes(),
        directory,
        (fake / "remote.json").read_bytes(),
        (fake / "comments.json").read_bytes(),
        (fake / "fork-created.json").read_bytes()
        if (fake / "fork-created.json").exists()
        else None,
    )


def _effect_snapshot(approval: _Approval, fake: Path) -> tuple[object, ...]:
    """Exclude deliberately varied approval/payload inputs from effect evidence."""
    return (
        approval.log.read_bytes(),
        tuple(sorted(path.name for path in approval.log.parent.iterdir())),
        (fake / "remote.json").read_bytes(),
        (fake / "comments.json").read_bytes(),
        (fake / "fork-created.json").read_bytes()
        if (fake / "fork-created.json").exists()
        else None,
    )


def test_preview_runs_normal_entry_points_without_mutation(
    fork_approval: _Approval, fork_gh: Path
) -> None:
    producer = _producer_case(fork_approval, fork_gh)
    parsed = _producer_cli(producer, "parse")
    assert parsed.returncode == 0, parsed.stderr
    parsed_statuses = {
        entry["anchor"]: entry["status_raw"] for entry in json.loads(parsed.stdout)["entries"]
    }
    approved_clusters = cast(list[dict[str, object]], producer.document["clusters"])
    for approved in approved_clusters:
        for anchor in cast(list[dict[str, str]], approved["entry_anchors"]):
            assert parsed_statuses[anchor["anchor"]] == anchor["expected_status_raw"]
    cluster = _producer_cli(producer, "cluster")
    assert cluster.returncode == 0, cluster.stderr
    load_profile(producer.profile).local_checkout.mkdir()
    rendered = _producer_cli(producer, "render-template")
    assert rendered.returncode == 0, rendered.stderr
    template = json.loads(rendered.stdout)
    assert template["fallback_used"] is True
    assert template["fallback_reason"] == "missing"
    payload = _producer_draft(producer)
    pii = _producer_cli(producer, "pii-check", str(payload))
    assert pii.returncode == 0, pii.stderr
    assert json.loads(pii.stdout)["findings"] == []
    mirrors = _producer_cli(producer, "check-fork-mirrors", "--upstream-numbers", "12,35")
    assert mirrors.returncode == 0, mirrors.stderr
    mirror_report = json.loads(mirrors.stdout)
    assert _classify_mirror(mirror_report, 12).action == "REUSE"
    assert _classify_mirror(mirror_report, 35).action == "CONFIRMED_ABSENCE"

    before = _safe_snapshot(producer, fork_gh)
    preview = _producer_cli(producer, "execute", "--plan", str(producer.path))
    rows = _rows(preview)
    receipt = json.loads(preview.stdout)
    assert receipt["dry_run"] is True
    assert receipt["pii_passed"] is True
    assert "error" not in receipt
    assert rows and all(row["outcome"] == "planned" for row in rows)
    assert [row["safe_url"] for row in rows] == [None, *(_url(UPSTREAM, n) for n in (12, 24, 35))]
    assert [row["fork_disposition"] for row in rows] == [
        "pending_upstream_identity",
        "reuse",
        "skip",
        "create",
    ]
    assert _safe_snapshot(producer, fork_gh) == before
    assert _posts(fork_gh) == []


@pytest.mark.parametrize("fault", ["ambiguous", "incomplete", "failed"])
def test_mirror_discovery_never_turns_failure_into_absence(
    fork_approval: _Approval, fork_gh: Path, fault: str
) -> None:
    producer = _producer_case(fork_approval, fork_gh)
    reference = _url(UPSTREAM, 12)
    if fault == "ambiguous":
        _fork_pages(fork_gh, [_mirror(70, body=reference)], [_mirror(71, body=reference)])
    elif fault == "incomplete":
        _fork_pages(fork_gh, [_mirror(70, body=reference)], {})
    else:
        _fork_pages(fork_gh, [_mirror(70, body=reference)], fail=True)
    result = _producer_cli(producer, "check-fork-mirrors", "--upstream-numbers", "12")
    assert result.returncode == (2 if fault == "ambiguous" else 1)
    report = json.loads(result.stdout)
    decision = _classify_mirror(report, 12)
    assert decision.status == "HOLD"
    assert decision.action is None
    assert report.get("missing") != [12]
    assert _posts(fork_gh) == []


def test_pii_blocks_presentation_and_executor_without_echo(
    fork_approval: _Approval, fork_gh: Path
) -> None:
    producer = _producer_case(fork_approval, fork_gh)
    private = "/home/synthetic-private-user/incidents.md"
    payload = _producer_draft(producer, extra=f"\n{private}")
    before = _effect_snapshot(producer, fork_gh)
    presentation = _producer_cli(producer, "pii-check", str(payload))
    assert presentation.returncode == 2
    assert json.loads(presentation.stdout)["passed"] is False
    assert private not in presentation.stdout + presentation.stderr

    clusters = cast(list[dict[str, object]], producer.document["clusters"])
    clusters[0]["draft_body"] = cast(str, clusters[0]["draft_body"]) + f"\n{private}"
    _producer_seal(producer)
    denied = _producer_cli(producer, "execute", "--plan", str(producer.path), "--write")
    assert denied.returncode == 2
    assert json.loads(denied.stdout)["error"] == {"stage": "pii", "reason": "pii_rejected"}
    assert private not in denied.stdout + denied.stderr
    assert _effect_snapshot(producer, fork_gh) == before
    assert _posts(fork_gh) == []


def _mutate_approval(document: dict[str, object], field: str) -> None:
    clusters = cast(list[dict[str, object]], document["clusters"])
    if field == "payload":
        clusters[0]["draft_title"] = "Changed after sealing"
    elif field == "repository":
        document["upstream_repo"] = "other-org/other-repo"
    elif field == "status_label":
        document["status_label"] = "Changed"
    elif field == "selected_anchor":
        anchors = cast(list[dict[str, object]], clusters[0]["entry_anchors"])
        anchors[0]["anchor"] = "2026-01-01:deadbeef"
    else:
        anchors = cast(list[dict[str, object]], clusters[0]["entry_anchors"])
        anchors[0]["expected_status_raw"] = "changed"


@pytest.mark.parametrize(
    "field", ["payload", "repository", "status_label", "selected_anchor", "expected_status"]
)
def test_approval_drift_requires_reapproval_before_effects(
    fork_approval: _Approval, fork_gh: Path, field: str
) -> None:
    producer = _producer_case(fork_approval, fork_gh)
    before = _effect_snapshot(producer, fork_gh)
    _mutate_approval(producer.document, field)
    producer.path.write_text(json.dumps(producer.document), encoding="utf-8")
    denied = _producer_cli(producer, "execute", "--plan", str(producer.path), "--write")
    assert denied.returncode == 2
    assert "approval_digest does not match approval contents" in denied.stderr
    assert _effect_snapshot(producer, fork_gh) == before
    assert _posts(fork_gh) == []


def test_write_boundary_control_mutates_fake_state_only(
    fork_approval: _Approval, fork_gh: Path, tmp_path: Path
) -> None:
    producer = _producer_case(fork_approval, fork_gh)
    profile = json.loads(producer.profile.read_bytes())
    assert producer.log.is_relative_to(tmp_path)
    assert Path(cast(str, profile["local_checkout"])).is_relative_to(tmp_path)
    assert profile["upstream_repo"] == UPSTREAM
    assert profile["fork_repo"] == FORK
    assert shutil.which("gh") == str(fork_gh / "gh")
    serialized = json.dumps(producer.document).lower()
    assert "gsd-core" not in serialized

    before = _safe_snapshot(producer, fork_gh)
    applied = _producer_cli(producer, "execute", "--plan", str(producer.path), "--write")
    rows = _rows(applied)
    assert rows and all(row["outcome"] == "completed" for row in rows)
    assert _safe_snapshot(producer, fork_gh) != before
    assert _posts(fork_gh)


def _report_value(text: str, key: str) -> str | None:
    values = _report_values(text, key)
    return values[0] if len(values) == 1 else None


def _report_values(text: str, key: str) -> tuple[str, ...]:
    return tuple(re.findall(rf"(?mi)^\s*(?:-\s*)?{re.escape(key)}:\s*(\S.*?)\s*$", text))


_PREVIEW_COMMAND = ("incedental execute", "sealed-preview", "0")
_REQUIRED_COMMAND_ROWS = {
    ("incedental parse", "local-read", "0"),
    ("incedental cluster", "local-read", "0"),
    ("incedental render-template", "local-read", "0"),
    ("incedental pii-check", "local-read", "0"),
    ("gh auth status", "read", "0"),
    ("gh api", "method=GET", "0"),
    ("gh search issues", "state=open", "0"),
    ("gh search issues", "state=closed", "0"),
    ("incedental check-fork-mirrors", "GET-only", "0"),
}
_BASE_COMMAND_ROWS = {
    ("git clone", "public-read into restricted scratch", "0"),
    ("git ls-remote", "public-read", "0"),
}
_ALLOWED_COMMAND_ROWS = (
    _REQUIRED_COMMAND_ROWS
    | _BASE_COMMAND_ROWS
    | {
        _PREVIEW_COMMAND,
        ("git rev-parse", "local-read", "0"),
        ("git remote get-url", "local-read", "0"),
        ("git merge-base", "local-read", "0"),
        ("git log", "local-read", "0"),
        ("git status", "local-read", "0"),
        ("git symbolic-ref", "local-read", "0"),
        ("git show", "local-read", "0"),
    }
)


def _markdown_rows(text: str) -> tuple[tuple[str, ...], ...]:
    rows: list[tuple[str, ...]] = []
    for line in text.splitlines():
        if not line.lstrip().startswith("|"):
            continue
        cells = tuple(cell.strip() for cell in line.strip().strip("|").split("|"))
        if not cells or all(re.fullmatch(r":?-+:?", cell) for cell in cells):
            continue
        rows.append(cells)
    return tuple(rows)


def _command_tokens(row: Sequence[str]) -> list[str]:
    try:
        return [token.lower() for token in shlex.split(" ".join(row[:2]))]
    except ValueError:
        return []


def _is_write_command(row: Sequence[str]) -> bool:
    tokens = _command_tokens(row)
    if "--write" in tokens:
        return True
    if any(
        tokens[index : index + 3] in (["gh", "issue", "create"], ["gh", "issue", "comment"])
        for index in range(max(0, len(tokens) - 2))
    ):
        return True
    for index in range(max(0, len(tokens) - 1)):
        if tokens[index : index + 2] != ["gh", "api"]:
            continue
        tail = tokens[index + 2 :]
        for position, token in enumerate(tail):
            if token in {"-x", "--method"} and position + 1 < len(tail):
                return tail[position + 1] != "get"
            for prefix in ("-x=", "-x", "--method=", "method="):
                if token.startswith(prefix) and token != prefix:
                    return token.removeprefix(prefix) != "get"
    return False


def _validate_command_ledger(text: str) -> tuple[bool, str]:
    sections = re.findall(
        r"(?ms)^## Read command ledger\s*$\n(.*?)(?=^##\s|\Z)",
        text,
    )
    if not sections:
        return False, "missing_command_ledger"
    if len(sections) != 1:
        return False, "duplicate_command_ledger"
    ledger_rows = set(_markdown_rows(sections[0])) - {("family", "shape", "exit")}
    for row in _markdown_rows(text):
        if _is_write_command(row):
            return False, "write_command"
        if (
            row
            and re.match(r"^(?:git|gh|incedental)\b", row[0], re.IGNORECASE)
            and row not in _ALLOWED_COMMAND_ROWS
        ):
            return False, "unknown_command"
    if ledger_rows - _ALLOWED_COMMAND_ROWS:
        return False, "unknown_command"
    if _REQUIRED_COMMAND_ROWS - ledger_rows or not (_BASE_COMMAND_ROWS & ledger_rows):
        return False, "incomplete_command_ledger"
    if (_report_value(text, "preview_status") == "complete") != (_PREVIEW_COMMAND in ledger_rows):
        return False, "unbound_preview"
    if _report_value(text, "mutation-shaped command count") != "0":
        return False, "invalid_mutation_command_count"
    return True, "ok"


def _validate_mirror_evidence(text: str) -> tuple[bool, str]:
    tables = re.findall(
        r"(?m)^\| fork_issue \| classification \| upstream_issue \|[ \t]*\n"
        r"((?:\|[^\n]*\n?)*)",
        text,
    )
    rows = _markdown_rows(tables[0]) if len(tables) == 1 else ()
    if any(
        len(row) != 3 or re.fullmatch(r"(?:[1-9]|10)", row[0]) is None for row in rows
    ) or sorted(int(row[0]) for row in rows) != list(range(1, 11)):
        return False, "incomplete_mirror_ids"
    if any(row[1] != "unique" for row in rows):
        return False, "mirror_not_unique"
    upstream_ids = {row[2] for row in rows}
    if len(upstream_ids) != len(rows) or any(
        re.fullmatch(r"[1-9][0-9]*", number) is None for number in upstream_ids
    ):
        return False, "invalid_upstream_mirror_ids"
    return True, "ok"


def _contains_private_report_content(text: str, pii_patterns: Sequence[str]) -> bool:
    lowered = text.lower()
    if (
        any(value in lowered for value in _FORBIDDEN_REPORT_TEXT)
        or "file://" in lowered
        or _ABSOLUTE_POSIX_PATH.search(text) is not None
        or _ABSOLUTE_WINDOWS_PATH.search(text) is not None
        or _UNC_PATH.search(text) is not None
    ):
        return True
    try:
        return bool(scan_strings((ScanSubject("report", text),), pii_patterns))
    except ScanError:
        return True


def _validate_report(
    text: str, *, expected_revision: str, pii_patterns: Sequence[str] = ()
) -> tuple[bool, str]:
    if _contains_private_report_content(text, pii_patterns):
        return False, "private_content"
    command_result = _validate_command_ledger(text)
    if not command_result[0]:
        return command_result
    required = {
        "auth_status": "complete",
        "repository_identity_status": "complete",
        "base_resolution_status": "complete",
        "remote_local_oid_equal": "true",
        "pinned_oid_stable_during_run": "true",
        "open_search_status": "complete",
        "closed_search_status": "complete",
        "pii_passed": "true",
        "pii_findings": "0",
        "payload_pii_status": "complete",
        "payload_nonempty": "true",
        "payload_contract_status": "complete",
        "mirror_inventory_status": "complete",
        "log_bytes_equal": "true",
        "directory_entries_equal": "true",
        "command_allowlist_passed": "true",
        "validation_status": "PASS",
        "target_checkout_state_equal": "true",
        "anchors_equal": "true",
    }
    for key, expected in required.items():
        values = _report_values(text, key)
        if len(values) > 1:
            return False, f"duplicate_{key}"
        if values != (expected,):
            return False, f"invalid_{key}"
    payload_byte_count = _report_value(text, "payload_byte_count")
    if payload_byte_count is None or re.fullmatch(r"[1-9][0-9]*", payload_byte_count) is None:
        return False, "invalid_payload_byte_count"
    if _OID.fullmatch(expected_revision) is None:
        return False, "invalid_expected_revision"
    revisions = _report_values(text, "source_revision")
    if len(revisions) > 1:
        return False, "duplicate_source_revision"
    if revisions != (expected_revision,):
        return False, "invalid_source_revision"
    observed_values = _report_values(text, "observed_at_utc")
    if len(observed_values) > 1:
        return False, "duplicate_observed_at_utc"
    if len(observed_values) != 1:
        return False, "invalid_observed_at_utc"
    try:
        observed = datetime.fromisoformat(observed_values[0].replace("Z", "+00:00"))
    except ValueError:
        return False, "invalid_observed_at_utc"
    if (
        not observed_values[0].endswith("Z")
        or observed.tzinfo is None
        or observed.utcoffset() != UTC.utcoffset(observed)
        or observed > datetime.now(UTC)
    ):
        return False, "invalid_observed_at_utc"
    pinned = _report_value(text, "pinned_oid")
    if pinned is None or _OID.fullmatch(pinned) is None:
        return False, "invalid_pinned_oid"
    preservation_patterns = {
        "log_byte_count": r"[1-9][0-9]*",
        "log_mode": r"[0-7]{3,4}",
        "directory_digest": r"[0-9a-f]{64}",
        "anchor_digest": r"[0-9a-f]{64}",
    }
    for field, pattern in preservation_patterns.items():
        before_key = f"{field}_before"
        before = _report_values(text, before_key)
        after = _report_values(text, f"{field}_after")
        if len(before) > 1 or len(after) > 1:
            return False, f"duplicate_{before_key}"
        if len(before) != 1 or before != after or re.fullmatch(pattern, before[0]) is None:
            return False, f"invalid_{before_key}"
    mirror_result = _validate_mirror_evidence(text)
    if not mirror_result[0]:
        return mirror_result
    preview = _report_value(text, "preview_status")
    disposition = _report_value(text, "write_disposition")
    selected = _report_values(text, "sealed_selection")
    receipt = _report_values(text, "preview_receipt")
    preview_dry_run = _report_values(text, "preview_dry_run")
    preview_pii_passed = _report_values(text, "preview_pii_passed")
    planned = _report_values(text, "preview_planned_count")
    if preview == "not_run_no_selection":
        if disposition != "HOLD(no_operator_selection)" or any(
            (selected, receipt, preview_dry_run, preview_pii_passed, planned)
        ):
            return False, "unbound_preview"
    elif preview == "complete":
        if (
            disposition != "HOLD(write_authorization_pending)"
            or selected != ("true",)
            or receipt != ("present",)
            or preview_dry_run != ("true",)
            or preview_pii_passed != ("true",)
            or len(planned) != 1
            or re.fullmatch(r"[1-9][0-9]*", planned[0]) is None
        ):
            return False, "unbound_preview"
    else:
        return False, "invalid_preview_status"
    return True, "ok"


def _clean_report() -> str:
    mirrors = "\n".join(f"| {number} | unique | {6000 + number} |" for number in range(1, 11))
    return f"""# First-target validation

- pinned_oid: {"a" * 40}
- observed_at_utc: 2026-01-01T00:00:00Z
- source_revision: {_OFFLINE_REVISION}
- auth_status: complete
- repository_identity_status: complete
- base_resolution_status: complete
- remote_local_oid_equal: true
- pinned_oid_stable_during_run: true
- open_search_status: complete
- closed_search_status: complete
- pii_passed: true
- pii_findings: 0
- payload_pii_status: complete
- payload_nonempty: true
- payload_byte_count: 42
- payload_contract_status: complete
- mirror_inventory_status: complete
- log_bytes_equal: true
- directory_entries_equal: true
- command_allowlist_passed: true
- validation_status: PASS
- write_disposition: HOLD(no_operator_selection)
- preview_status: not_run_no_selection
- target_checkout_state_equal: true
- anchors_equal: true

## Preservation evidence

- log_byte_count_before: 42
- log_byte_count_after: 42
- log_mode_before: 600
- log_mode_after: 600
- directory_digest_before: {"b" * 64}
- directory_digest_after: {"b" * 64}
- anchor_digest_before: {"c" * 64}
- anchor_digest_after: {"c" * 64}

## Mirror inventory

| fork_issue | classification | upstream_issue |
| --- | --- | --- |
{mirrors}

## Read command ledger

| family | shape | exit |
| --- | --- | ---: |
| git clone | public-read into restricted scratch | 0 |
| incedental parse | local-read | 0 |
| incedental cluster | local-read | 0 |
| incedental render-template | local-read | 0 |
| incedental pii-check | local-read | 0 |
| gh auth status | read | 0 |
| gh search issues | state=open | 0 |
| gh search issues | state=closed | 0 |
| gh api | method=GET | 0 |
| incedental check-fork-mirrors | GET-only | 0 |

- mutation-shaped command count: 0
"""


def _report_under_test() -> tuple[str, str, bool]:
    report_path = os.environ.get("INCEDENTAL_FIRST_TARGET_REPORT")
    if report_path is None:
        return _clean_report(), _OFFLINE_REVISION, False
    expected_revision = os.environ.get("INCEDENTAL_FIRST_TARGET_REVISION")
    assert expected_revision is not None, (
        "INCEDENTAL_FIRST_TARGET_REVISION is required with INCEDENTAL_FIRST_TARGET_REPORT"
    )
    return Path(report_path).read_text(encoding="utf-8"), expected_revision, True


def test_sanitized_report_accepts_read_only_pass_with_hold() -> None:
    text, expected_revision, selected_actual = _report_under_test()
    assert selected_actual is (os.environ.get("INCEDENTAL_FIRST_TARGET_REPORT") is not None)
    profile_path = os.environ.get("INCEDENTAL_FIRST_TARGET_PROFILE")
    patterns = load_profile(Path(profile_path)).pii_patterns if profile_path else ()
    assert _validate_report(text, expected_revision=expected_revision, pii_patterns=patterns) == (
        True,
        "ok",
    )


def test_report_rejects_a_profile_specific_private_marker() -> None:
    marker = "fictional-operated-node.invalid"
    text, revision, _ = _report_under_test()
    changed = text + f"\n- synthetic_note: {marker}\n"
    patterns = (re.escape(marker),)
    assert _validate_report(text, expected_revision=revision, pii_patterns=patterns) == (True, "ok")
    assert _validate_report(changed, expected_revision=revision, pii_patterns=patterns) == (
        False,
        "private_content",
    )


@pytest.mark.parametrize(
    "family",
    (
        "incedental cluster",
        "incedental pii-check",
        "gh auth status",
        "incedental check-fork-mirrors",
    ),
)
def test_report_requires_proof_inside_command_ledger(family: str) -> None:
    text, revision, _ = _report_under_test()
    row = re.search(rf"(?m)^\| {re.escape(family)} \|.*\n", text)
    assert row is not None
    moved = text.replace(row.group(), "", 1) + "\n## Detached evidence\n\n" + row.group()
    assert _validate_report(moved, expected_revision=revision)[0] is False


def _repeat_upstream_id(text: str) -> str:
    first = re.search(r"(?m)^\| 1 \| unique \| (\d+) \|$", text)
    assert first is not None
    return re.sub(
        r"(?m)^\| 2 \| unique \| \d+ \|$",
        f"| 2 | unique | {first[1]} |",
        text,
    )


@pytest.mark.parametrize(
    "mutation",
    [
        lambda text: text + "\n- sealed_selection: true\n",
        lambda text: text + "\n- synthetic_credential: " + "ghp_" + "x" * 24 + "\n",
        lambda text: re.sub(
            r"(?m)^- observed_at_utc:.*$", "- observed_at_utc: 2099-01-01T00:00:00Z", text
        ),
        lambda text: re.sub(r"(?m)^- payload_nonempty:.*\n", "", text),
        lambda text: re.sub(r"(?m)^- payload_byte_count:.*$", "- payload_byte_count: 0", text),
        _repeat_upstream_id,
    ],
)
def test_report_rejects_invalid_success_evidence(mutation: Callable[[str], str]) -> None:
    text, revision, _ = _report_under_test()
    assert _validate_report(mutation(text), expected_revision=revision)[0] is False


@pytest.mark.parametrize(
    "key",
    [
        "auth_status",
        "repository_identity_status",
        "pinned_oid_stable_during_run",
        "target_checkout_state_equal",
        "anchors_equal",
    ],
)
def test_report_requires_current_auth_stability_and_checkout_evidence(key: str) -> None:
    text, expected_revision, _ = _report_under_test()
    report = re.sub(rf"(?m)^- {re.escape(key)}:.*\n", "", text)
    assert _validate_report(report, expected_revision=expected_revision) == (
        False,
        f"invalid_{key}",
    )


@pytest.mark.parametrize(
    ("mutation", "reason"),
    [
        (
            lambda text: re.sub(
                r"(?m)(^- source_revision:\s*)[0-9a-f]{40}$",
                r"\g<1>" + "0" * 40,
                text,
            ),
            "invalid_source_revision",
        ),
        (
            lambda text: text + "\n- validation_status: BLOCKED\n",
            "duplicate_validation_status",
        ),
        (
            lambda text: re.sub(r"(?m)(^- observed_at_utc:\s*).*$", r"\g<1>yesterday", text),
            "invalid_observed_at_utc",
        ),
        (
            lambda text: re.sub(r"(?m)^- observed_at_utc:.*\n", "", text),
            "invalid_observed_at_utc",
        ),
        (
            lambda text: re.sub(
                r"(?m)^- log_byte_count_after:.*$", "- log_byte_count_after: 0", text
            ),
            "invalid_log_byte_count_before",
        ),
        (
            lambda text: re.sub(r"(?m)^- anchor_digest_after:.*\n", "", text),
            "invalid_anchor_digest_before",
        ),
    ],
)
def test_report_rejects_stale_conflicting_or_omitted_evidence(
    mutation: Callable[[str], str], reason: str
) -> None:
    text, expected_revision, _ = _report_under_test()
    assert _validate_report(mutation(text), expected_revision=expected_revision) == (
        False,
        reason,
    )


@pytest.mark.parametrize(
    "private_path",
    [
        "/opt/operator/private/run",
        "/mnt/private/incidents.md",
        r"C:\Users\operator\private\incidents.md",
        "C:/Users/operator/private/incidents.md",
        r"\\server\private\incidents.md",
        "file:///srv/private/incidents.md",
    ],
)
def test_report_rejects_absolute_private_path_variants(private_path: str) -> None:
    text, expected_revision, _ = _report_under_test()
    report = text + f"\n- unexpected_local_path: {private_path}\n"
    assert _validate_report(report, expected_revision=expected_revision) == (
        False,
        "private_content",
    )


def test_report_allows_public_https_and_relative_file_line_evidence() -> None:
    text, expected_revision, _ = _report_under_test()
    report = (
        text + "\n- public_evidence: "
        "https://github.com/open-gsd/gsd-core/blob/abc123/src/roadmap.cts#L2289\n"
        "- source_anchor: src/roadmap.cts:2289\n"
    )
    assert _validate_report(report, expected_revision=expected_revision) == (True, "ok")


@pytest.mark.parametrize(
    ("mutation", "reason"),
    [
        (lambda text: text + "\n/home/synthetic-user/private\n", "private_content"),
        (
            lambda text: text.replace("open_search_status: complete\n", ""),
            "invalid_open_search_status",
        ),
        (lambda text: re.sub(r"(?m)^\| 10 \|.*\n", "", text), "incomplete_mirror_ids"),
        (
            lambda text: text.replace("| 2 | unique |", "| 2 | confirmed_absence |"),
            "mirror_not_unique",
        ),
        (
            lambda text: text.replace("log_bytes_equal: true", "log_bytes_equal: false"),
            "invalid_log_bytes_equal",
        ),
        (lambda text: text + "\n| gh api | method=POST | 0 |\n", "write_command"),
        (
            lambda text: text.replace("validation_status: PASS", "validation_status: BLOCKED"),
            "invalid_validation_status",
        ),
    ],
)
def test_sanitized_report_rejects_isolated_mutations(
    mutation: Callable[[str], str], reason: str
) -> None:
    text, expected_revision, _ = _report_under_test()
    assert _validate_report(mutation(text), expected_revision=expected_revision) == (
        False,
        reason,
    )


@pytest.mark.parametrize("replay_selected_fixture", [False, True])
def test_live_command_ledger_and_preview_claims_fail_closed(replay_selected_fixture: bool) -> None:
    if replay_selected_fixture:
        text, expected_revision = _selected_preview_report(), _OFFLINE_REVISION
    else:
        text, expected_revision, _ = _report_under_test()
    assert _validate_report(text, expected_revision=expected_revision) == (True, "ok")
    write_ledger = text + "\n| incedental execute --write | selected | 0 |\n"
    assert _validate_report(write_ledger, expected_revision=expected_revision) == (
        False,
        "write_command",
    )
    if _report_value(text, "preview_status") == "complete":
        contradictory = text.replace(
            "HOLD(write_authorization_pending)", "HOLD(no_operator_selection)"
        )
    else:
        contradictory = text.replace(
            "preview_status: not_run_no_selection", "preview_status: complete"
        )
    assert _validate_report(contradictory, expected_revision=expected_revision) == (
        False,
        "unbound_preview",
    )


def _selected_preview_report() -> str:
    return _clean_report().replace(
        "preview_status: not_run_no_selection", "preview_status: complete"
    ).replace(
        "write_disposition: HOLD(no_operator_selection)",
        "write_disposition: HOLD(write_authorization_pending)",
    ).replace(
        "- mutation-shaped command count: 0",
        "| incedental execute | sealed-preview | 0 |\n\n- mutation-shaped command count: 0",
    ) + (
        "\n- sealed_selection: true\n- preview_receipt: present\n"
        "- preview_dry_run: true\n- preview_pii_passed: true\n- preview_planned_count: 1\n"
    )


@pytest.mark.parametrize(
    ("key", "bad_value"),
    [
        ("preview_receipt", "unknown"),
        ("preview_dry_run", "false"),
        ("preview_pii_passed", "false"),
        ("preview_planned_count", "0"),
    ],
)
def test_selected_preview_requires_successful_receipt_evidence(key: str, bad_value: str) -> None:
    report = _selected_preview_report()
    assert _validate_report(report, expected_revision=_OFFLINE_REVISION) == (True, "ok")
    changed = re.sub(rf"(?m)^(- {key}: ).+$", rf"\g<1>{bad_value}", report)
    assert _validate_report(changed, expected_revision=_OFFLINE_REVISION) == (
        False,
        "unbound_preview",
    )


def test_ledger_accepts_read_only_ref_resolution() -> None:
    text, expected_revision, _ = _report_under_test()
    queried = text.replace(
        "| git clone | public-read into restricted scratch | 0 |",
        "| git ls-remote | public-read | 0 |\n| git rev-parse | local-read | 0 |\n"
        "| git remote get-url | local-read | 0 |\n| git merge-base | local-read | 0 |",
    )
    assert _validate_report(queried, expected_revision=expected_revision) == (True, "ok")


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("log_byte_count", "unknown"),
        ("log_mode", "888"),
        ("directory_digest", "a" * 63),
        ("anchor_digest", "g" * 64),
    ],
)
def test_matching_malformed_preservation_evidence_holds(field: str, value: str) -> None:
    text, expected_revision, _ = _report_under_test()
    malformed = re.sub(rf"(?m)^(- {field}_(?:before|after):).*$", rf"\1 {value}", text)
    assert _validate_report(malformed, expected_revision=expected_revision) == (
        False,
        f"invalid_{field}_before",
    )


@pytest.mark.parametrize(
    ("row", "reason"),
    [
        (
            '| incedental execute | incedental --config "$PROFILE" execute '
            '--plan "$APPROVAL" --write | 0 |',
            "write_command",
        ),
        ("| gh api | -X POST repos/example/issues | 0 |", "write_command"),
        ("| gh api | -XPOST repos/example/issues | 0 |", "write_command"),
        ("| gh api | --method POST repos/example/issues | 0 |", "write_command"),
        ("| gh api | --method=POST repos/example/issues | 0 |", "write_command"),
        ("| curl | public-read | 0 |", "unknown_command"),
    ],
)
def test_command_ledger_rejects_write_aliases_and_unknown_rows(row: str, reason: str) -> None:
    text, expected_revision, _ = _report_under_test()
    report = text.replace(
        "- mutation-shaped command count: 0",
        f"{row}\n\n- mutation-shaped command count: 0",
    )
    assert _validate_report(report, expected_revision=expected_revision) == (False, reason)
