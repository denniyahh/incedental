"""Offline process-level controls for approved upstream writes and recovery."""

import base64
import json
import subprocess
import sys
from pathlib import Path

import pytest
from test_execute import PREFIX, UPSTREAM, _Approval, _cluster, _entry, _status

OP = "0123456789abcdef0123456789abcdef"
TITLE = "--literal $(echo local)"
BODY = f"Résumé and CRLF example\r\n\r\n<!-- incedental-op:{OP} -->\r\n"


def _create(entry: int, *, body: str = BODY, title: str = TITLE) -> dict[str, object]:
    return {
        **_cluster(entry, entry),
        "upstream_action": "CREATE_NEW",
        "upstream_number": None,
        "draft_title": title,
        "draft_body": body,
        "upstream_operation_id": OP,
    }


@pytest.fixture
def remote_approval(tmp_path: Path, valid_profile_path: Path, fake_gh: Path) -> _Approval:
    log = tmp_path / "incidents.md"
    log.write_bytes(PREFIX + _entry(1) + _entry(2) + _entry(3))
    result = _Approval(
        log,
        valid_profile_path,
        tmp_path / "approval.json",
        {
            "schema_version": 1,
            "approval_id": OP,
            "profile": "example-project",
            "upstream_repo": UPSTREAM,
            "fork_repo": "example-user/example-repo",
            "log_path": str(log.resolve()),
            "clusters": [_create(1)],
        },
    )
    result.save()
    return result


def _run(approval: _Approval, *, write: bool = False) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-m", "incedental", *approval.argv(write=write)],
        text=True,
        capture_output=True,
        timeout=8,
        check=False,
    )


def _settings(root: Path, **values: object) -> None:
    (root / "settings.json").write_text(json.dumps(values), encoding="utf-8")


def _calls(root: Path) -> list:
    return [json.loads(line) for line in (root / "calls.jsonl").read_text().splitlines()]


def _posts(root: Path) -> list:
    return [call for call in _calls(root) if call[0][0] == "issue"]


def test_create_fake_gh_control(fake_gh: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GH_PROMPT_DISABLED", "1")
    cmd = [
        str(fake_gh / "gh"),
        "issue",
        "create",
        f"--repo=github.com/{UPSTREAM}",
        f"--title={TITLE}",
        "--body-file",
        "-",
    ]
    result = subprocess.run(cmd, input=BODY.encode(), capture_output=True, timeout=3, check=False)
    assert result.returncode == 0, result.stderr
    assert _posts(fake_gh) == [[cmd[1:], base64.b64encode(BODY.encode()).decode()]]
    assert result.stdout.decode().strip() == f"https://github.com/{UPSTREAM}/issues/101"


def test_create_cli_recovers_post_after_lost_reply(
    remote_approval: _Approval, fake_gh: Path
) -> None:
    before = remote_approval.log.read_bytes()
    listing = remote_approval.files()
    preview = _run(remote_approval)
    assert _posts(fake_gh) == []
    assert remote_approval.files() == listing
    _settings(fake_gh, reply="lost")
    first = _run(remote_approval, write=True)
    assert remote_approval.log.read_bytes() == before
    second = _run(remote_approval, write=True)

    assert second.returncode == 0, f"lost create response was not recovered: {second.stderr}"
    assert preview.returncode == 0, preview.stderr
    assert json.loads(preview.stdout)["results"][0]["safe_url"] is None
    assert (
        json.loads(preview.stdout)["results"][0]["planned_status"] == "upstreamed ({upstream_url})"
    )
    assert first.returncode != 0
    assert json.loads(first.stdout)["results"][0]["operation_id"] == OP
    assert json.loads(second.stdout)["results"][0]["outcome"] == "completed"
    assert _posts(fake_gh) == [
        [
            [
                "issue",
                "create",
                f"--repo=github.com/{UPSTREAM}",
                f"--title={TITLE}",
                "--body-file",
                "-",
            ],
            base64.b64encode(BODY.encode()).decode(),
        ]
    ]
    assert _calls(fake_gh)[1][0][5:7] == ["--paginate", "--slurp"]
    assert remote_approval.log.read_bytes() == PREFIX + _entry(1, _status(101)) + _entry(
        2
    ) + _entry(3)
