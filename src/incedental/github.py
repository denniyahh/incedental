"""Pinned GitHub CLI transport and scoped, typed issue identities."""

import csv
import io
import json
import os
import re
import shutil
import struct
import subprocess
import sys
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass

from incedental.config import REPO_PATTERN
from incedental.execution_plan import (
    FORK_UPSTREAM_HEADER,
    FORK_UPSTREAM_PREFIX,
    MAX_ISSUE_NUMBER,
    fork_header_lines,
    has_operation_marker,
)
from incedental.parser import markdown_prose_lines
from incedental.pii import ScanSubject

_TIMEOUT = 30
_LINUX_STRING_LIMIT = 32 * os.sysconf("SC_PAGESIZE") if sys.platform == "linux" else None
_POINTER_BYTES = struct.calcsize("P")
_GH_ENV = {
    "GH_PROMPT_DISABLED": "1",
    "GH_NO_UPDATE_NOTIFIER": "1",
    "GH_NO_EXTENSION_UPDATE_NOTIFIER": "1",
    "GH_PAGER": "cat",
}
_ISSUE_URL = re.compile(r"https://github\.com/([^/]+/[^/]+)/issues/([1-9][0-9]{0,18})")
_PULL_URL = re.compile(r"https://github\.com/([^/]+/[^/]+)/pull/([1-9][0-9]{0,18})")
_GITHUB_TIMESTAMP = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z")
_MIRROR_REFERENCE = re.compile(
    r"(?<![\w./%+-])(?ai:https://github\.com/([a-z0-9-]+/[a-z0-9_.-]+)/issues/"
    r"|([a-z0-9-]+/[a-z0-9_.-]+)#)([1-9][0-9]{0,18})(?![\w/%?#-]|\.[\w.])"
)
_LEGACY_MIRROR_TITLE = re.compile(r"\[Upstream #([1-9][0-9]{0,18})\]")
_CSV_ISSUE_NUMBER = re.compile(r"[0-9]{1,19}")
_COMMENT_ID = re.compile(r"[1-9][0-9]{0,18}")
_API_ISSUE_URL = re.compile(
    r"https://api\.github\.com/repos/([^/]+/[^/]+)/issues/([1-9][0-9]{0,18})"
)


class GitHubError(Exception):
    """A safe, fixed error code from transport, parsing or identity checks."""

    def __init__(self, reason: str, *, field: str | None = None) -> None:
        super().__init__(reason)
        self.reason = reason
        self.field = field


@dataclass(frozen=True, slots=True)
class Issue:
    repo: str
    number: int
    state: str
    title: str
    body: str

    @property
    def url(self) -> str:
        return issue_url(self.repo, self.number)


@dataclass(frozen=True, slots=True)
class RepositoryItem:
    """One validated issue-or-pull row from complete repository inventory."""

    repo: str
    number: int
    kind: str
    state: str
    title: str
    body: str

    @property
    def url(self) -> str:
        segment = "issues" if self.kind == "issue" else "pull"
        return f"https://github.com/{self.repo}/{segment}/{self.number}"


@dataclass(frozen=True, slots=True)
class PullRequestEvidence:
    """Validated pull detail used only for a plausible duplicate candidate."""

    repo: str
    number: int
    state: str
    title: str
    body: str
    merged_at: str | None

    @property
    def kind(self) -> str:
        return "pull_request"

    @property
    def url(self) -> str:
        return f"https://github.com/{self.repo}/pull/{self.number}"


@dataclass(frozen=True, slots=True)
class Comment:
    issue: Issue
    id: int
    body: str

    @property
    def url(self) -> str:
        return f"{self.issue.url}#issuecomment-{self.id}"


@dataclass(frozen=True, slots=True)
class Post:
    argv: tuple[bytes, ...]
    body: bytes
    subjects: tuple[ScanSubject, ...]


def issue_url(repo: str, number: int) -> str:
    """Construct a canonical URL from an approved repo and a typed issue number."""
    return f"https://github.com/{repo}/issues/{number}"


def issue_number(url: str, repo: str) -> int:
    """Accept only a canonical GitHub issue URL scoped to the expected repo."""
    match = _ISSUE_URL.fullmatch(url)
    if match is None or match[1].casefold() != repo.casefold() or int(match[2]) > MAX_ISSUE_NUMBER:
        raise GitHubError("unexpected_issue_identity")
    return int(match[2])


def _pull_number(url: str, repo: str) -> int:
    match = _PULL_URL.fullmatch(url)
    if match is None or match[1].casefold() != repo.casefold() or int(match[2]) > MAX_ISSUE_NUMBER:
        raise GitHubError("unexpected_issue_identity")
    return int(match[2])


def parse_issue_numbers(csv_numbers: str) -> tuple[int, ...]:
    """Parse a CSV of positive issue IDs, retaining their first appearance."""
    numbers: dict[int, None] = {}
    for part in csv_numbers.split(","):
        part = part.strip()
        if _CSV_ISSUE_NUMBER.fullmatch(part) is None:
            raise GitHubError("invalid_upstream_numbers")
        number = int(part)
        if not 1 <= number <= MAX_ISSUE_NUMBER:
            raise GitHubError("invalid_upstream_numbers")
        numbers[number] = None
    return tuple(numbers)


def comment_id(url: str, repo: str, number: int) -> int:
    """Accept only a canonical comment URL under the approved issue."""
    parent, _, identifier = url.partition("#issuecomment-")
    if _COMMENT_ID.fullmatch(identifier) is None or issue_number(parent, repo) != number:
        raise GitHubError("unexpected_comment_identity")
    return int(identifier)


def _encode(value: str, location: str, *, argv: bool = False) -> bytes:
    if argv and "\x00" in value:
        raise GitHubError("invalid_argv", field=location)
    try:
        encoded = value.encode("utf-8")
    except UnicodeError:
        raise GitHubError("invalid_utf8", field=location) from None
    if argv and _LINUX_STRING_LIMIT is not None and len(encoded) + 1 > _LINUX_STRING_LIMIT:
        raise GitHubError("argv_too_large", field=location)
    return encoded


def _label_argument(labels: tuple[str, ...]) -> str:
    stream = io.StringIO(newline="")
    csv.writer(stream, lineterminator="\r\n").writerow(labels)
    return f"--label={stream.getvalue()[:-2]}"


def _check_command_size(argv: tuple[bytes, ...], env: dict[str, str]) -> None:
    env_sizes = [len(os.fsencode(f"{key}={value}")) + 1 for key, value in env.items()]
    if _LINUX_STRING_LIMIT is not None and any(size > _LINUX_STRING_LIMIT for size in env_sizes):
        raise GitHubError("argv_too_large")
    # execve accounts for terminated strings, the executable name and argv/envp pointers.
    executable = os.fsdecode(argv[0])
    resolved = shutil.which(executable, path=env.get("PATH")) or executable
    total = (
        sum(len(argument) + 1 for argument in argv)
        + sum(env_sizes)
        + len(os.fsencode(resolved))
        + 1
        + (len(argv) + len(env) + 2) * _POINTER_BYTES
    )
    limit = os.sysconf("SC_ARG_MAX")
    if limit > 0 and total > limit:
        raise GitHubError("argv_too_large")


def _prepared(argv: tuple[bytes, ...], fields: list[tuple[str, str]], body: str) -> Post:
    _check_command_size(argv, {**os.environ, **_GH_ENV})
    subjects = tuple(ScanSubject(location, value) for location, value in (*fields, ("body", body)))
    return Post(argv, _encode(body, "body"), subjects)


def prepare_create(repo: str, title: str, body: str, labels: tuple[str, ...] = ()) -> Post:
    """Freeze exact issue create argument bytes and the approved body before launch."""
    fields = [("repo", f"github.com/{repo}"), ("title", title)]
    flags = [(field, f"--{field}={value}") for field, value in fields]
    arguments = [_encode(flag, field, argv=True) for field, flag in flags]
    fields.extend((f"{field}_argument", flag) for field, flag in flags)
    for index, label in enumerate(labels):
        _encode(label, f"labels[{index}]", argv=True)
    argv = (b"gh", b"issue", b"create", *arguments, b"--body-file", b"-")
    if labels:
        label_argument = _label_argument(labels)
        argv = (*argv, _encode(label_argument, "labels", argv=True))
        fields.extend((f"labels[{index}]", label) for index, label in enumerate(labels))
        fields.append(("label_argument", label_argument))
    return _prepared(argv, fields, body)


def prepare_comment(repo: str, number: int, body: str) -> Post:
    """Freeze exact comment argument bytes and the approved evidence body."""
    target = f"github.com/{repo}"
    repo_argument = f"--repo={target}"
    argv = (
        b"gh",
        b"issue",
        b"comment",
        _encode(str(number), "number", argv=True),
        _encode(repo_argument, "repo", argv=True),
        b"--body-file",
        b"-",
    )
    return _prepared(
        argv, [("repo", target), ("repo_argument", repo_argument), ("number", str(number))], body
    )


def _run(argv: tuple[bytes, ...], body: bytes = b"") -> str:
    env = {**os.environ, **_GH_ENV}
    _check_command_size(argv, env)
    try:
        result = subprocess.run(  # noqa: S603 - fixed gh command, checked argument boundaries
            list(argv),
            input=body,
            capture_output=True,
            check=False,
            shell=False,
            timeout=_TIMEOUT,
            env=env,
        )
    except subprocess.TimeoutExpired:
        raise GitHubError("gh_timeout") from None
    except OSError, ValueError:
        raise GitHubError("gh_launch_failed") from None
    if result.returncode != 0:
        raise GitHubError("gh_failed")
    try:
        return result.stdout.decode("utf-8")
    except UnicodeError:
        raise GitHubError("gh_invalid_response") from None


def _unique_pairs(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("duplicate key")
    return result


def _read(endpoint: str, *, pages: bool = False) -> object:
    argv: tuple[bytes, ...] = (b"gh", b"api", b"--hostname", b"github.com", b"--method", b"GET")
    if pages:
        argv = (*argv, b"--paginate", b"--slurp")
    data = _run((*argv, _encode(endpoint, "endpoint", argv=True)))
    try:
        return json.loads(data, object_pairs_hook=_unique_pairs)
    except ValueError, RecursionError:
        raise GitHubError("gh_invalid_response") from None


def _parse_repository_item(value: object, repo: str) -> RepositoryItem:
    if not isinstance(value, dict):
        raise GitHubError("gh_invalid_issue")
    number, url, state, title, body = (
        value.get(field) for field in ("number", "html_url", "state", "title", "body")
    )
    if (
        "body" not in value
        or type(number) is not int
        or number <= 0
        or not isinstance(url, str)
        or state not in ("open", "closed")
        or not isinstance(title, str)
        or (body is not None and not isinstance(body, str))
    ):
        raise GitHubError("gh_invalid_issue")
    kind = "pull_request" if "pull_request" in value else "issue"
    if kind == "pull_request" and not isinstance(value["pull_request"], dict):
        raise GitHubError("gh_invalid_issue")
    identity = issue_number(url, repo) if kind == "issue" else _pull_number(url, repo)
    if identity != number:
        raise GitHubError("unexpected_issue_identity")
    return RepositoryItem(repo, number, kind, state, title, body or "")


def _parse_issue(value: object, repo: str) -> Issue | None:
    item = _parse_repository_item(value, repo)
    if item.kind == "pull_request":
        return None
    return Issue(item.repo, item.number, item.state, item.title, item.body)


def _records(value: object) -> Iterable[object]:
    if not isinstance(value, list) or not value:
        raise GitHubError("gh_incomplete_listing")
    for page in value:
        if not isinstance(page, list):
            raise GitHubError("gh_incomplete_listing")
        yield from page


def read_issue(repo: str, number: int) -> Issue:
    """Verify an issue's repository, number, and non-PR type."""
    issue = _parse_issue(_read(f"repos/{repo}/issues/{number}"), repo)
    if issue is None or issue.number != number:
        raise GitHubError("unexpected_issue_identity")
    return issue


def read_pull_request(repo: str, number: int) -> PullRequestEvidence:
    """Read and validate one candidate pull's canonical identity and merge state."""
    value = _read(f"repos/{repo}/pulls/{number}")
    if not isinstance(value, dict):
        raise GitHubError("gh_invalid_issue")
    identifier, url, state, title, body, merged_at = (
        value.get(field) for field in ("number", "html_url", "state", "title", "body", "merged_at")
    )
    if (
        "body" not in value
        or "merged_at" not in value
        or type(identifier) is not int
        or identifier <= 0
        or not isinstance(url, str)
        or state not in ("open", "closed")
        or not isinstance(title, str)
        or (body is not None and not isinstance(body, str))
        or (merged_at is not None and not isinstance(merged_at, str))
        or (isinstance(merged_at, str) and _GITHUB_TIMESTAMP.fullmatch(merged_at) is None)
        or (merged_at is not None and state != "closed")
        or _pull_number(url, repo) != identifier
        or identifier != number
    ):
        raise GitHubError("gh_invalid_issue")
    return PullRequestEvidence(
        repo,
        identifier,
        "merged" if merged_at is not None else state,
        title,
        body or "",
        merged_at,
    )


def list_repository_items(repo: str) -> tuple[RepositoryItem, ...]:
    """Return a complete deterministic all-state issue and pull inventory."""
    items: dict[int, RepositoryItem] = {}
    records = _records(_read(f"repos/{repo}/issues?state=all&per_page=100", pages=True))
    for record in records:
        item = _parse_repository_item(record, repo)
        prior = items.setdefault(item.number, item)
        if prior != item:
            raise GitHubError("gh_conflicting_listing")
    return tuple(sorted(items.values(), key=lambda item: (item.number, item.kind)))


def list_issues(repo: str) -> tuple[Issue, ...]:
    """Compatibility wrapper retaining only issues from typed inventory."""
    return tuple(
        Issue(item.repo, item.number, item.state, item.title, item.body)
        for item in list_repository_items(repo)
        if item.kind == "issue"
    )


def list_labels(repo: str) -> frozenset[str]:
    """Read existing label names across all pages in the approved repository."""
    labels: set[str] = set()
    for record in _records(_read(f"repos/{repo}/labels?per_page=100", pages=True)):
        name = record.get("name") if isinstance(record, dict) else None
        if not isinstance(name, str) or not name.strip():
            raise GitHubError("gh_invalid_label")
        _encode(name, "label", argv=True)
        labels.add(name)
    return frozenset(labels)


def mirror_references(issue: Issue, upstream_repo: str) -> set[int]:
    """Resolve a declared upstream target or apply the legacy reference rules."""
    upstream = upstream_repo.lower()
    prose = markdown_prose_lines(issue.body)
    declarations = fork_header_lines(prose, FORK_UPSTREAM_HEADER)
    if declarations:
        targets: set[tuple[str, int]] = set()
        for declaration in declarations:
            match = _ISSUE_URL.fullmatch(declaration.removeprefix(FORK_UPSTREAM_PREFIX))
            if match is None:
                raise GitHubError("invalid_mirror_reference")
            repo, number = match[1], int(match[2])
            if (
                REPO_PATTERN.fullmatch(repo) is None
                or repo.endswith(("/.", "/.."))
                or number > MAX_ISSUE_NUMBER
            ):
                raise GitHubError("invalid_mirror_reference")
            targets.add((repo.lower(), number))
        if len(targets) != 1:
            raise GitHubError("invalid_mirror_reference")
        ((repo, number),) = targets
        return {number} if repo == upstream else set()

    qualified = {
        ((match[1] or match[2]).lower(), int(match[3]))
        for text in (issue.title, *prose)
        for match in _MIRROR_REFERENCE.finditer(text)
    }
    references = {number for repo, number in qualified if repo == upstream}
    if not qualified and (legacy := _LEGACY_MIRROR_TITLE.match(issue.title)) is not None:
        references.add(int(legacy[1]))
    return {number for number in references if number <= MAX_ISSUE_NUMBER}


def find_mirrors(
    issues: Sequence[Issue], upstream_repo: str, numbers: Sequence[int]
) -> dict[int, list[Issue]]:
    """Resolve each requested upstream identity against a complete validated fork listing."""
    matches: dict[int, list[Issue]] = {number: [] for number in numbers}
    for issue in sorted(issues, key=lambda issue: issue.number):
        for number in mirror_references(issue, upstream_repo) & matches.keys():
            matches[number].append(issue)
    return matches


def _verify_issue_marker(issue: Issue, operation_id: str) -> Issue:
    if not has_operation_marker(issue.body, operation_id):
        raise GitHubError("operation_marker_missing")
    return issue


def reconcile_create(repo: str, operation_id: str, url: str | None) -> Issue:
    """Verify a recorded issue or find its unique operation marker across all pages."""
    if url is not None:
        return _verify_issue_marker(read_issue(repo, issue_number(url, repo)), operation_id)
    matches = [
        issue for issue in list_issues(repo) if has_operation_marker(issue.body, operation_id)
    ]
    if len(matches) != 1:
        reason = "operation_not_found" if not matches else "operation_ambiguous"
        raise GitHubError(reason)
    return matches[0]


def create_issue(
    post: Post, repo: str, operation_id: str, *, hold: Callable[[], str | None] = lambda: None
) -> Issue:
    """Run a prepared issue create and verify its returned identity and marker.

    ``hold`` runs between the create and its receipt read; a reason leaves the create
    unverified for later reconciliation instead of contacting GitHub again.
    """
    url = _run(post.argv, post.body).rstrip("\r\n")
    if hold() is not None:
        raise GitHubError("receipt_read_held")
    return reconcile_create(repo, operation_id, url)


def _parse_comment(value: object, issue: Issue) -> Comment:
    if not isinstance(value, dict):
        raise GitHubError("gh_invalid_comment")
    identifier, url, parent_url, body = (
        value.get(field) for field in ("id", "html_url", "issue_url", "body")
    )
    if (
        type(identifier) is not int
        or identifier <= 0
        or not isinstance(url, str)
        or not isinstance(parent_url, str)
        or not isinstance(body, str)
    ):
        raise GitHubError("gh_invalid_comment")
    parent = _API_ISSUE_URL.fullmatch(parent_url)
    if (
        parent is None
        or parent[1].casefold() != issue.repo.casefold()
        or int(parent[2]) != issue.number
        or identifier != comment_id(url, issue.repo, issue.number)
    ):
        raise GitHubError("unexpected_comment_identity")
    return Comment(issue, identifier, body)


def reconcile_comment(issue: Issue, operation_id: str, url: str | None) -> Comment:
    """Verify a recorded comment or find one marker on its approved issue."""
    if url is not None:
        identifier = comment_id(url, issue.repo, issue.number)
        comment = _parse_comment(_read(f"repos/{issue.repo}/issues/comments/{identifier}"), issue)
        if comment.id != identifier:
            raise GitHubError("unexpected_comment_identity")
        if not has_operation_marker(comment.body, operation_id):
            raise GitHubError("operation_marker_missing")
        return comment

    endpoint = f"repos/{issue.repo}/issues/{issue.number}/comments?per_page=100"
    items: dict[int, Comment] = {}
    for record in _records(_read(endpoint, pages=True)):
        comment = _parse_comment(record, issue)
        prior = items.setdefault(comment.id, comment)
        if prior != comment:
            raise GitHubError("gh_conflicting_listing")
    matches = [
        comment for comment in items.values() if has_operation_marker(comment.body, operation_id)
    ]
    if len(matches) != 1:
        reason = "operation_not_found" if not matches else "operation_ambiguous"
        raise GitHubError(reason)
    return matches[0]


def post_comment(post: Post, issue: Issue, operation_id: str) -> Comment:
    """Run a prepared comment post and verify its returned identity and marker."""
    url = _run(post.argv, post.body).rstrip("\r\n")
    return reconcile_comment(issue, operation_id, url)
