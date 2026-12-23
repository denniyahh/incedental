"""Offline GitHub CLI controls for exhaustive fork mirror discovery."""

import json
import subprocess
import sys
from pathlib import Path

import pytest
from test_execute import UPSTREAM
from test_execute_remote import _calls

FORK = "example-user/example-repo"
LIST = f"repos/{FORK}/issues?state=all&per_page=100"
GET = ["api", "--hostname", "github.com", "--method", "GET", "--paginate", "--slurp", LIST]
MAX_NUMBER = 9223372036854775807

_FORK_SCRIPT = """
import base64
import csv
import io
import json
import os
import sys
from pathlib import Path

root = Path(__file__).parent
args = sys.argv[1:]
fork = "example-user/example-repo"
prefix = f"repos/{fork}/"
create = args[:3] == ["issue", "create", f"--repo=github.com/{fork}"]
if not create and not args[-1].startswith(prefix):
    os.execv(root / "upstream-gh", [str(root / "upstream-gh"), *args])
assert os.environ.get("GH_PROMPT_DISABLED") == "1"
assert not any(key in os.environ for key in ("GH_TOKEN", "GITHUB_TOKEN"))
body = sys.stdin.buffer.read()
with (root / "calls.jsonl").open("a") as calls:
    calls.write(json.dumps([args, base64.b64encode(body).decode()]) + "\\n")
settings = json.loads((root / "fork-settings.json").read_bytes())
created_file = root / "fork-created.json"
created = json.loads(created_file.read_bytes()) if created_file.exists() else []
pages = settings["pages"]
endpoint = args[-1]
if create:
    assert args[3].startswith("--title=")
    assert args[4:6] == ["--body-file", "-"]
    labels = []
    if len(args) == 7:
        assert args[6].startswith("--label=")
        labels = next(csv.reader(io.StringIO(args[6].removeprefix("--label="), newline="")))
    else:
        assert len(args) == 6
    assert all(label in settings.get("labels", []) for label in labels)
    number = 401 + len(created)
    item = dict(number=number, state="open", html_url=f"https://github.com/{fork}/issues/{number}",
                title=args[3].removeprefix("--title="), body=body.decode(), labels=labels)
    created.append(item)
    created_file.write_text(json.dumps(created))
    if not settings.get("lost"):
        print(item["html_url"])
else:
    assert not body
    assert args[:5] == ["api", "--hostname", "github.com", "--method", "GET"]
    if endpoint == prefix + "issues?state=all&per_page=100":
        assert args[5:-1] == ["--paginate", "--slurp"]
        if created and not settings.get("hide_created"):
            pages = [*pages, created]
        print(json.dumps(pages))
        if settings.get("fail"):
            print("raw remote secret", file=sys.stderr)
            sys.exit(1)
    elif endpoint == prefix + "labels?per_page=100":
        assert args[5:-1] == ["--paginate", "--slurp"]
        print(json.dumps([[], [{"name": label} for label in settings.get("labels", [])]]))
    elif endpoint.startswith(prefix + "issues/"):
        assert args[5:-1] == []
        number = int(endpoint.rsplit("/", 1)[-1])
        rows = (row for page in [*pages, created] for row in page)
        item = next((row for row in rows if row["number"] == number), None)
        if item is None:
            sys.exit(1)
        print(json.dumps(item))
    else:
        raise AssertionError("unexpected fork endpoint")
"""


@pytest.fixture
def fork_gh(fake_gh: Path) -> Path:
    gh = fake_gh / "gh"
    gh.rename(fake_gh / "upstream-gh")
    gh.write_text(f"#!{sys.executable}\n{_FORK_SCRIPT}", encoding="utf-8")
    gh.chmod(0o700)
    _fork_pages(fake_gh, [])
    return fake_gh


def _fork_pages(root: Path, *pages: object, **settings: object) -> None:
    (root / "fork-settings.json").write_text(json.dumps({"pages": pages, **settings}))


def _url(repo: str, number: int) -> str:
    return f"https://github.com/{repo}/issues/{number}"


def _mirror(
    number: int, *, body: str = "", title: str = "Synthetic mirror", **fields: object
) -> dict[str, object]:
    return {
        "number": number,
        "state": "closed",
        "html_url": _url(FORK, number),
        "body": body,
        "title": title,
        **fields,
    }


def _mirror_cli(profile: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-m", "incedental", "--config", str(profile), "check-fork-mirrors", *args],
        capture_output=True,
        text=True,
        check=False,
        timeout=8,
    )


def test_mirror_fake_gh_control(fork_gh: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GH_PROMPT_DISABLED", "1")
    mirror = _mirror(4, body=_url(UPSTREAM, 12))
    _fork_pages(fork_gh, [], [mirror])
    result = subprocess.run(
        [str(fork_gh / "gh"), *GET],
        capture_output=True,
        check=False,
        timeout=3,
    )
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout) == [[], [mirror]]


def test_mirror_cli_finds_closed_match_on_later_page(
    valid_profile_path: Path, fork_gh: Path
) -> None:
    _fork_pages(
        fork_gh,
        [_mirror(9, body=f"{UPSTREAM}#123")],
        [_mirror(4, body=f"Upstream: {_url(UPSTREAM.upper(), 12)}")],
    )
    result = _mirror_cli(valid_profile_path, "--upstream-numbers", "12")
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout) == {
        "schema_version": 1,
        "fork_repo": FORK,
        "skipped": False,
        "mirrors": {"12": {"fork_number": 4, "url": _url(FORK, 4), "state": "CLOSED"}},
        "missing": [],
        "ambiguous": {},
    }
    assert _calls(fork_gh) == [[GET, ""]]


@pytest.mark.parametrize("related", ["", "related", "conflicting", "malformed", "invalid-repo"])
def test_mirror_discovery_uses_authoritative_upstream_line(
    valid_profile_path: Path, fork_gh: Path, related: str
) -> None:
    extra = {
        "": "",
        "related": f"Related: {_url(UPSTREAM, 24)}",
        "conflicting": f"Upstream: {_url(UPSTREAM, 24)}",
        "malformed": "Upstream: unresolved",
        "invalid-repo": "Upstream: https://github.com/example-org/../issues/24",
    }[related]
    body = extra if related == "invalid-repo" else f"Upstream: {_url(UPSTREAM, 12)}\n{extra}"
    _fork_pages(fork_gh, [_mirror(4, body=body)])
    result = _mirror_cli(valid_profile_path, "--upstream-numbers", "12,24")
    report = json.loads(result.stdout)
    if related in ("conflicting", "malformed", "invalid-repo"):
        assert result.returncode == 1, report
        assert report["missing"] is None
        assert report["reason"] == "invalid_mirror_reference"
    else:
        assert result.returncode == 0
        assert set(report["mirrors"]) == {"12"}
        assert report["missing"] == [24]


@pytest.mark.parametrize("fence", ["", "````", "~~~"], ids=["prose", "backticks", "tildes"])
def test_mirror_declaration_ignores_examples_inside_code_fences(
    valid_profile_path: Path, fork_gh: Path, fence: str
) -> None:
    example = "Upstream: pending"
    if fence:
        example = f"{fence}markdown\n{example}\n{fence}"
    body = f"Upstream: {_url(UPSTREAM, 12)}\n\n{example}"
    _fork_pages(fork_gh, [_mirror(4, body=body)])
    result = _mirror_cli(valid_profile_path, "--upstream-numbers", "12,24")
    report = json.loads(result.stdout)
    if fence:
        assert result.returncode == 0, report
        assert set(report["mirrors"]) == {"12"}
        assert report["missing"] == [24]
    else:
        assert result.returncode == 1, report
        assert report["reason"] == "invalid_mirror_reference"
        assert report["missing"] is None


@pytest.mark.parametrize("fenced", [False, True], ids=["prose", "fenced"])
def test_legacy_mirror_ignores_qualified_examples_inside_code(
    valid_profile_path: Path, fork_gh: Path, fenced: bool
) -> None:
    reference = f"{UPSTREAM}#24"
    body = f"```text\n{reference}\n```" if fenced else reference
    _fork_pages(fork_gh, [_mirror(4, title="[Upstream #12] Synthetic", body=body)])
    result = _mirror_cli(valid_profile_path, "--upstream-numbers", "12,24")
    assert result.returncode == 0
    report = json.loads(result.stdout)
    assert set(report["mirrors"]) == ({"12"} if fenced else {"24"})
    assert report["missing"] == ([24] if fenced else [12])


def test_mirror_discovery_orders_distinct_matches(valid_profile_path: Path, fork_gh: Path) -> None:
    legacy = _mirror(1, title="[Upstream #1] Synthetic issue")
    high = _mirror(50, body=f"({UPSTREAM.upper()}#{MAX_NUMBER})")
    two = _mirror(9, body=f"Ref {UPSTREAM}#12.")
    seven = _mirror(15, body=_url(UPSTREAM, 12))
    other = [
        _mirror(17, body=f"{UPSTREAM}#123"),
        _mirror(18, body="other-org/example-repo#12", title="[Upstream #12] conflicting"),
        _mirror(19, body=f"other-site/{UPSTREAM}#12 {UPSTREAM}#12suffix"),
        _mirror(20, body=f"{_url(UPSTREAM, 12)}4 {_url(UPSTREAM, 12)}/extra"),
        _mirror(21, body=_url(UPSTREAM, 12).replace("/issues/", "/pull/")),
        _mirror(
            22,
            body=f"{UPSTREAM}#12",
            html_url=f"https://github.com/{FORK}/pull/22",
            pull_request={},
        ),
        _mirror(23, body="Bare reference #12"),
        _mirror(24, body=_url("other-org/example-repo", 12)),
    ]
    repeated = {**seven, "html_url": _url(FORK.upper(), 15)}
    pages = ([seven, legacy, *other], [high, two, repeated])
    targets = f"{MAX_NUMBER}, 12,1,12,123,11,123,10"
    _fork_pages(fork_gh, *pages)
    result = _mirror_cli(valid_profile_path, "--upstream-numbers", targets)
    assert result.returncode == 2, result.stderr
    data = json.loads(result.stdout)
    assert list(data["mirrors"]) == [str(MAX_NUMBER), "1", "123"]
    assert data["missing"] == [11, 10]
    assert data["ambiguous"] == {"12": [_url(FORK, 9), _url(FORK, 15)]}
    _fork_pages(fork_gh, *(list(reversed(page)) for page in reversed(pages)))
    reordered = _mirror_cli(valid_profile_path, "--upstream-numbers", targets)
    assert reordered.returncode == result.returncode
    assert reordered.stdout == result.stdout


@pytest.mark.parametrize("fault", ["late_failure", "bad_row", "malformed_page"])
def test_mirror_failed_listing_is_unknown(
    valid_profile_path: Path, fork_gh: Path, fault: str
) -> None:
    clean = _mirror(4, body=_url(UPSTREAM, 12))
    _fork_pages(fork_gh, [clean], [])
    control = _mirror_cli(valid_profile_path, "--upstream-numbers", "1,12")
    assert control.returncode == 0, control.stderr
    assert json.loads(control.stdout)["missing"] == [1]
    page = (
        [dict(clean, body=123)] if fault == "bad_row" else {} if fault == "malformed_page" else []
    )
    _fork_pages(fork_gh, [clean], page, fail=fault == "late_failure")
    failed = _mirror_cli(valid_profile_path, "--upstream-numbers", "1,12")
    assert failed.returncode == 1
    data = json.loads(failed.stdout)
    assert data["missing"] is None
    assert data["mirrors"] == data["ambiguous"] == {}
    assert data["reason"] in {"gh_failed", "gh_invalid_issue", "gh_incomplete_listing"}
    assert "raw remote secret" not in failed.stdout + failed.stderr


@pytest.mark.parametrize(
    "csv",
    ["", "1,", ",12", "1,,2", "+1", "-1", "\uff11", "0", "0" * 20, str(MAX_NUMBER + 1), "9" * 70],
)
def test_mirror_rejects_bad_csv_before_listing(
    valid_profile_path: Path, fork_gh: Path, csv: str
) -> None:
    denied = _mirror_cli(valid_profile_path, f"--upstream-numbers={csv}")
    assert denied.returncode == 2
    assert not denied.stdout
    assert _calls(fork_gh) == []


def test_mirror_requires_csv_and_skips_without_fork(
    valid_profile_path: Path, fork_gh: Path
) -> None:
    missing_argument = _mirror_cli(valid_profile_path)
    assert missing_argument.returncode == 1
    assert "required: --upstream-numbers" in missing_argument.stderr
    profile = json.loads(valid_profile_path.read_bytes())
    profile.pop("fork_repo")
    valid_profile_path.write_text(json.dumps(profile))
    skipped = _mirror_cli(valid_profile_path, "--upstream-numbers", "1,1")
    assert skipped.returncode == 0, skipped.stderr
    assert json.loads(skipped.stdout) == {
        "schema_version": 1,
        "fork_repo": None,
        "skipped": True,
        "mirrors": {},
        "missing": [],
        "ambiguous": {},
    }
    assert _calls(fork_gh) == []
