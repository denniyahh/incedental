"""Shared fixtures: a neutral profile, its writer and loader, and a synthetic incident log."""

import json
import os
import sqlite3
import sys
from collections.abc import Callable
from pathlib import Path

import pytest

from incedental.config import Profile, load_profile


def current_policy_revision(db: Path, issue_id: str) -> str:
    """Return the policy revision an issue points at, which the operator names in a grant."""
    connection = sqlite3.connect(db)
    try:
        row = connection.execute(
            "SELECT policy_revision FROM issue_destinations WHERE issue_id = ?", (issue_id,)
        ).fetchone()
    finally:
        connection.close()
    return str(row[0])


_GH_SCRIPT = """
import base64
import json
import os
import sys
import time
from pathlib import Path

root = Path(os.environ["INCEDENTAL_FAKE_GH"])
settings = json.loads((root / "settings.json").read_bytes())
args = sys.argv[1:]
body = sys.stdin.buffer.read()
with (root / "calls.jsonl").open("a") as calls:
    calls.write(json.dumps([args, base64.b64encode(body).decode()]) + "\\n")
assert os.environ.get("GH_PROMPT_DISABLED") == "1"
assert not any(key in os.environ for key in ("GH_TOKEN", "GITHUB_TOKEN"))
repo = "example-org/example-repo"
issue_url = f"https://github.com/{repo}/issues"
api_url = f"https://api.github.com/repos/{repo}/issues"
remote = root / "remote.json"
issues = json.loads(remote.read_bytes())
comment_file = root / "comments.json"
comments = json.loads(comment_file.read_bytes())
pull_file = root / "pulls.json"
pulls = json.loads(pull_file.read_bytes())


def finish(item):
    if delay := settings.get("delay"):
        time.sleep(delay)
    if settings.get("edit_log") and settings.get("edit_on", args[1]) == args[1]:
        path = root.parent / "incidents.md"
        before = path.read_bytes()
        old, new = settings["edit_log"]
        path.write_bytes(before.replace(old.encode(), new.encode(), 1))
    reply = settings.get("reply")
    if reply == "lost":
        sys.exit(0)
    if reply == "error":
        print("raw planted secret", file=sys.stderr)
        sys.exit(1)
    url = item["html_url"]
    if reply == "wrong_repo":
        url = url.replace(repo, "other-org/other-repo")
    if reply == "wrong_parent":
        url = url.replace("/issues/42#", "/issues/43#")
    print(url)

if args[:2] == ["issue", "create"]:
    assert args[2] == f"--repo=github.com/{repo}"
    assert args[3].startswith("--title=")
    assert args[4:6] == ["--body-file", "-"]
    assert all(argument.startswith("--label=") for argument in args[6:])
    number = 101 + len(issues)
    item = dict(number=number, state="open", html_url=f"{issue_url}/{number}",
                body=body.decode(), title=args[3].removeprefix("--title="))
    issues.append(item)
    remote.write_text(json.dumps(issues))
    finish(item)
elif args[:2] == ["issue", "comment"]:
    number = int(args[2])
    assert args[3:] == [f"--repo=github.com/{repo}", "--body-file", "-"]
    assert any(issue["number"] == number and issue["state"] == "open" for issue in issues)
    comment_id = 201 + len(comments)
    item = dict(id=comment_id, html_url=f"{issue_url}/{number}#issuecomment-{comment_id}",
                issue_url=f"{api_url}/{number}", body=body.decode())
    comments.append(item)
    comment_file.write_text(json.dumps(comments))
    finish(item)
elif args[:5] == ["api", "--hostname", "github.com", "--method", "GET"]:
    prefix = f"repos/{repo}/issues"
    pull_prefix = f"repos/{repo}/pulls"
    endpoint = args[-1]
    if endpoint == prefix + "?state=all&per_page=100":
        assert args[5:-1] == ["--paginate", "--slurp"]
        if settings.get("api_fail"):
            print("raw remote secret", file=sys.stderr)
            sys.exit(1)
        if settings.get("incomplete"):
            print(json.dumps([issues, {}]))
        else:
            print(json.dumps([settings.get("first_page", []), issues]))
    elif endpoint.startswith(prefix + "/comments/"):
        assert args[5:-1] == []
        comment_id = int(endpoint.removeprefix(prefix + "/comments/"))
        comment = next((row for row in comments if row["id"] == comment_id), None)
        if comment is None:
            sys.exit(1)
        print(json.dumps(comment))
    elif endpoint.startswith(prefix + "/") and endpoint.endswith("/comments?per_page=100"):
        assert args[5:-1] == ["--paginate", "--slurp"]
        number = int(endpoint.removeprefix(prefix + "/").removesuffix("/comments?per_page=100"))
        parent = f"{api_url}/{number}"
        rows = [row for row in comments if row["issue_url"] == parent]
        if settings.get("incomplete"):
            print(json.dumps([rows, {}]))
        else:
            print(json.dumps([settings.get("first_comments_page", []), rows]))
    elif endpoint.startswith(pull_prefix + "/"):
        assert args[5:-1] == []
        number = int(endpoint.removeprefix(pull_prefix + "/"))
        pull = next((row for row in pulls if row["number"] == number), None)
        if pull is None:
            sys.exit(1)
        print(json.dumps(pull))
    elif endpoint.startswith(prefix + "/"):
        assert args[5:-1] == []
        number = int(endpoint.removeprefix(prefix + "/"))
        issue = next((row for row in issues if row["number"] == number), None)
        if issue is None and settings.get("default_issue"):
            issue = dict(number=number, state="open", html_url=f"{issue_url}/{number}",
                         body="", title="Synthetic linked issue")
        if issue is None:
            sys.exit(1)
        print(json.dumps(issue))
    else:
        raise AssertionError("unexpected API endpoint")
else:
    raise AssertionError("unexpected gh command")
"""


@pytest.fixture
def fake_gh(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Put a process on PATH that records every gh call and has no network path."""
    root = tmp_path / "fake-gh"
    root.mkdir()
    gh = root / "gh"
    gh.write_text(f"#!{sys.executable}\n{_GH_SCRIPT}", encoding="utf-8")
    gh.chmod(0o700)
    for file, initial in (
        ("settings.json", "{}"),
        ("remote.json", "[]"),
        ("comments.json", "[]"),
        ("pulls.json", "[]"),
        ("calls.jsonl", ""),
    ):
        (root / file).write_text(initial, encoding="utf-8")
    monkeypatch.setenv("PATH", os.pathsep.join((str(root), os.environ.get("PATH", ""))))
    monkeypatch.setenv("INCEDENTAL_FAKE_GH", str(root))
    for token in ("GH_TOKEN", "GITHUB_TOKEN", "GH_ENTERPRISE_TOKEN", "GITHUB_ENTERPRISE_TOKEN"):
        monkeypatch.delenv(token, raising=False)
    return root


@pytest.fixture
def valid_profile_dict(tmp_path: Path) -> dict[str, object]:
    return {
        "name": "example-project",
        "log_path": str(tmp_path / "incidents.md"),
        "upstream_repo": "example-org/example-repo",
        "fork_repo": "example-user/example-repo",
        "local_checkout": str(tmp_path / "checkout"),
        "base_ref": "upstream/next",
        "issue_template": ".github/ISSUE_TEMPLATE/bug_report.yml",
        "fork_labels": {
            "default": ["dogfooding"],
            "bug": ["bug", "ready-to-fix"],
            "enhancement": ["enhancement", "ready-to-fix"],
            "needs_repro": ["bug", "needs-repro"],
        },
        "pii_patterns": ["/home/example-user", "internal-project/"],
        "min_version_for_active": "1.22.0",
        "fields": {
            "status": "Status",
            "version": "Version",
            "component": "Produced by",
            "artifact": "Artifact",
            "summary": "What was wrong",
            "evidence": "Evidence",
            "recurrence": "Recurrence",
        },
    }


@pytest.fixture
def write_profile(tmp_path: Path) -> Callable[[object], Path]:
    def _write(data: object) -> Path:
        path = tmp_path / "profile.json"
        path.write_text(json.dumps(data), encoding="utf-8")
        return path

    return _write


@pytest.fixture
def write_updates(tmp_path: Path) -> Callable[[object], Path]:
    def _write(data: object) -> Path:
        path = tmp_path / "updates.json"
        path.write_text(json.dumps(data), encoding="utf-8")
        return path

    return _write


@pytest.fixture
def valid_profile_path(
    valid_profile_dict: dict[str, object], write_profile: Callable[[object], Path]
) -> Path:
    return write_profile(valid_profile_dict)


@pytest.fixture
def write_log(valid_profile_dict: dict[str, object]) -> Callable[[bytes], Path]:
    value = valid_profile_dict["log_path"]
    assert isinstance(value, str)
    log_path = Path(value)

    def _write(data: bytes) -> Path:
        log_path.write_bytes(data)
        return log_path

    return _write


@pytest.fixture
def loaded_profile(valid_profile_path: Path) -> Profile:
    return load_profile(valid_profile_path)


@pytest.fixture
def sample_log() -> bytes:
    # Synthetic only (D-30): mirrors the real log's shapes, carries none of its text.
    return (
        "# Incident log\n"
        "\n"
        "Append one entry per incident using this template:\n"
        "\n"
        "```markdown\n"
        "## 2026-01-01 COMPONENT \u2014 ARTIFACT\n"
        "- **Status:** open, triaged or upstreamed\n"
        "- **Version:** output of tool --version\n"
        "```\n"
        "\n"
        "## 2026-01-03 alpha tool \u2014 config drift\n"
        "- **Status:** open (recurrence; seen 2026-01-02)\n"
        '- **Version:** {"packageName":"@example-org/tool","version":"1.23.0"}\n'
        "- **Produced by:** alpha step\n"
        "- **What was wrong:** the config key was renamed\n"
        "\n"
        "## 2026-01-04 beta tool \u2014 dropped key\n"
        "- **Status:** upstreamed (https://github.com/example-org/example-repo/issues/12) "
        "\u2014 recurrence noted\n"
        "- **Version:** @example-org/tool 1.22.0\n"
        "- **Evidence:** the diff shows the key removed\n"
        "  - first nested point, see https://example.com/a.\n"
        "  - second nested point\n"
        "\n"
        "## 2026-01-05 gamma tool \u2014 wrong path\n"
        "- **Status:** triaged (needs repro)\n"
        '- **Version:** `{"packageName":"@example-org/tool","version":"1.21.0"}`\n'
        "\n"
        "## 2026-01-06 delta tool \u2014 stale cache\n"
        "- **Version:** @example-org/tool unknown (phase 4.1 closed 2026-01-01)\n"
        "- **Notes:** no status recorded\n"
        "\n"
        "## 2026-01-07 epsilon tool \u2014 bad link\n"
        "- **Status:** bypassed (manual edit)\n"
        "- **Version:** unknown\n"
        "\n"
        "## 2026-01-08 zeta tool \u2014 noisy log\n"
        "- **Status:** wont-fix (by design)\n"
        "\n"
        "## 2026-01-09 eta tool \u2014 fixed upstream\n"
        "- **Status:** closed (example-org/example-repo#14)\n"
    ).encode("utf-8")


# Hypothesis profiles for the property tests (tests/test_*_properties.py).
# On CI, Hypothesis loads its built-in "ci" profile by itself (fixed seeds,
# no deadline). HYPOTHESIS_PROFILE=nightly, set by the nightly
# property-tests run, adds more examples and random seeds. Hypothesis is
# only needed by those tests: without it, they are left out of the run.
try:
    from hypothesis import settings as _hypothesis_settings
except ImportError:
    # Without Hypothesis, leave the property tests out of this run instead
    # of failing on import; the property-tests job installs it.
    collect_ignore_glob = ["*_properties.py"]
else:
    import os as _os

    _hypothesis_settings.register_profile(
        "nightly",
        parent=_hypothesis_settings.get_profile("ci"),
        max_examples=2000,
        derandomize=False,
    )
    if "HYPOTHESIS_PROFILE" in _os.environ:
        _hypothesis_settings.load_profile(_os.environ["HYPOTHESIS_PROFILE"])
