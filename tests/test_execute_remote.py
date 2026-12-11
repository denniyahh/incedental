"""Offline process-level controls for approved upstream writes and recovery."""

import base64
import csv
import json
import subprocess
import sys
import time
from dataclasses import replace
from pathlib import Path

import pytest
from test_execute import PREFIX, UPSTREAM, _Approval, _cluster, _entry, _status

from incedental import executor
from incedental.cli import main
from incedental.pii import ScanError

OP = "0123456789abcdef0123456789abcdef"
TITLE = "--literal $(echo local)"
BODY = f"Résumé and CRLF example\r\n\r\n<!-- incedental-op:{OP} -->\r\n"


def _create(entry: int, *, body: str = BODY, title: str = TITLE) -> dict[str, object]:
    operation = OP if entry == 1 else f"{entry:032x}"
    return {
        **_cluster(entry, entry),
        "upstream_action": "CREATE_NEW",
        "upstream_number": None,
        "draft_title": title,
        "draft_body": body.replace(OP, operation),
        "upstream_operation_id": operation,
    }


def _evidence(entry: int, *, number: int = 42, body: str = BODY) -> dict[str, object]:
    operation = f"{entry:032x}"
    return {
        **_cluster(number, entry),
        "upstream_action": "ADD_EVIDENCE",
        "evidence_body": body.replace(OP, operation),
        "upstream_operation_id": operation,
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


def _run(
    approval: _Approval, *, write: bool = False, setup: str = ""
) -> subprocess.CompletedProcess[str]:
    entrypoint = ["-m", "incedental"]
    if setup:
        entrypoint = ["-c", f"{setup}; from incedental.cli import main; raise SystemExit(main())"]
    return subprocess.run(
        [sys.executable, *entrypoint, *approval.argv(write=write)],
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


def _issues(root: Path) -> list[dict[str, object]]:
    return json.loads((root / "remote.json").read_bytes())


def _seed_issues(root: Path, *issues: dict[str, object]) -> None:
    (root / "remote.json").write_text(json.dumps(issues), encoding="utf-8")


def _issue(number: int, *, body: str = "", state: str = "open", **fields: object) -> dict:
    return {
        "number": number,
        "state": state,
        "title": "Synthetic issue",
        "body": body,
        "html_url": f"https://github.com/{UPSTREAM}/issues/{number}",
        **fields,
    }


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
    _settings(fake_gh, reply="lost", first_page=[_issue(83, body=BODY, pull_request={})])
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


def test_create_writes_exact_frozen_labels(remote_approval: _Approval, fake_gh: Path) -> None:
    labels = ["needs, repro", 'has "quotes"']
    remote_approval.save(clusters=[{**_create(1), "draft_labels": labels}])
    result = _run(remote_approval, write=True)
    assert result.returncode == 0, result.stderr
    argv, body = _posts(fake_gh)[0]
    assert next(csv.reader([argv[-1].removeprefix("--label=")])) == labels
    assert base64.b64decode(body) == BODY.encode("utf-8")


@pytest.mark.parametrize(
    ("bad", "code"),
    [
        ({"body": "bad:\ud800" + BODY}, "invalid_utf8"),
        ({"title": "bad:\x00" + TITLE}, "invalid_argv"),
        ({"body": "path /home/example-user " + BODY}, "pii_rejected"),
    ],
)
def test_preflight_late_outbound_failures_block_every_post(
    remote_approval: _Approval, fake_gh: Path, bad: dict[str, str], code: str
) -> None:
    remote_approval.save(clusters=[_create(1), _create(2, **bad)])
    original = remote_approval.log.read_bytes()
    listing = remote_approval.files()
    for write in (False, True):
        result = _run(remote_approval, write=write)
        assert result.returncode != 0
        receipt = json.loads(result.stdout)
        assert receipt["error"]["reason"] == code
        if code.startswith("invalid_"):
            assert receipt["error"]["field"] == f"clusters[1].{next(iter(bad))}"
        assert [row["outcome"] for row in receipt["results"]] == ["unattempted", "failed"]
        assert "/home/example-user" not in result.stdout + result.stderr
        assert "bad:" not in result.stdout + result.stderr
        assert remote_approval.log.read_bytes() == original
        assert remote_approval.files() == listing
        assert _calls(fake_gh) == []
    remote_approval.save(clusters=[_create(1), _create(2)])
    result = _run(remote_approval, write=True)
    assert result.returncode == 0, result.stderr
    assert len(_posts(fake_gh)) == 2


def test_preflight_scanner_fault_blocks_every_post(
    remote_approval: _Approval,
    fake_gh: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    remote_approval.save(clusters=[_create(1), _create(2)])
    scan = executor.scan_strings
    original = remote_approval.log.read_bytes()
    listing = remote_approval.files()

    def fail_second(subjects, patterns):
        if any(f"{2:032x}" in subject.text for subject in subjects):
            raise ScanError("raw planted scanner error")
        return scan(subjects, patterns)

    with monkeypatch.context() as fault:
        fault.setattr(executor, "scan_strings", fail_second)
        assert main(remote_approval.argv(write=True)) != 0
    output = capsys.readouterr()
    assert "scanner_failed" in output.err
    assert "raw planted scanner error" not in output.out + output.err
    assert remote_approval.log.read_bytes() == original
    assert remote_approval.files() == listing
    assert _calls(fake_gh) == []
    assert _run(remote_approval, write=True).returncode == 0
    assert len(_posts(fake_gh)) == 2


def test_preflight_hard_link_blocks_create(remote_approval: _Approval, fake_gh: Path) -> None:
    additional = remote_approval.log.with_name("extra-link")
    additional.hardlink_to(remote_approval.log)
    original = remote_approval.log.read_bytes()
    listing = remote_approval.files()
    result = _run(remote_approval, write=True)
    assert result.returncode != 0
    assert json.loads(result.stdout)["error"]["reason"] == "hard_links"
    assert remote_approval.log.read_bytes() == original
    assert remote_approval.files() == listing
    assert _calls(fake_gh) == []
    additional.unlink()
    assert _run(remote_approval, write=True).returncode == 0
    assert len(_posts(fake_gh)) == 1


def test_create_persistence_error_precedes_gh_launch(
    remote_approval: _Approval,
    fake_gh: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    original = remote_approval.log.read_bytes()

    def fail(*args):
        raise OSError("raw planted journal error")

    with monkeypatch.context() as fault:
        fault.setattr(executor, "commit_state", fail)
        assert main(remote_approval.argv(write=True)) != 0
    output = capsys.readouterr()
    assert "intent_not_saved" in output.err
    assert "raw planted journal error" not in output.out + output.err
    assert _calls(fake_gh) == []
    assert remote_approval.log.read_bytes() == original
    assert _run(remote_approval, write=True).returncode == 0
    assert len(_posts(fake_gh)) == 1


@pytest.mark.parametrize(
    ("reply", "delay", "setup", "reason"),
    [
        ("error", 0, "", "gh_failed"),
        ("lost", 0, "", "unexpected_issue_identity"),
        ("wrong_repo", 0, "", "unexpected_issue_identity"),
        ("ok", 2, "from incedental import github; github._TIMEOUT = 0.5", "gh_timeout"),
    ],
)
def test_create_unusable_reply_keeps_pending(
    remote_approval: _Approval, fake_gh: Path, reply: str, delay: int, setup: str, reason: str
) -> None:
    original = remote_approval.log.read_bytes()
    _settings(fake_gh, reply=reply, delay=delay)
    result = _run(remote_approval, write=True, setup=setup)
    assert result.returncode != 0
    row = json.loads(result.stdout)["results"][0]
    assert (row["reason"], row["safe_url"], row["operation_id"]) == (reason, None, OP)
    assert "raw planted secret" not in result.stdout + result.stderr
    assert remote_approval.log.read_bytes() == original
    assert _run(remote_approval, write=True).returncode == 0
    assert len(_posts(fake_gh)) == 1


@pytest.mark.parametrize(
    ("change", "reason"),
    [
        ("embedded", "operation_not_found"),
        ("pr", "operation_not_found"),
        ("multiple", "operation_ambiguous"),
        ("incomplete", "gh_incomplete_listing"),
        ("wrong_repo", "unexpected_issue_identity"),
        ("conflict", "gh_conflicting_listing"),
    ],
)
def test_create_blocks_inconclusive_marker_recovery(
    remote_approval: _Approval, fake_gh: Path, change: str, reason: str
) -> None:
    _settings(fake_gh, reply="lost")
    assert _run(remote_approval, write=True).returncode != 0
    original = remote_approval.log.read_bytes()
    (valid,) = _issues(fake_gh)
    if change == "embedded":
        _seed_issues(fake_gh, _issue(101, body=BODY.replace("<!--", "text <!--")))
    elif change == "pr":
        _seed_issues(fake_gh, _issue(101, body=BODY, pull_request={}))
    elif change == "multiple":
        _settings(fake_gh, first_page=[_issue(82, body=BODY, state="closed")])
    elif change == "incomplete":
        _settings(fake_gh, incomplete=True)
    elif change == "wrong_repo":
        _seed_issues(fake_gh, {**valid, "html_url": "https://github.com/other/repo/issues/101"})
    else:
        _settings(fake_gh, first_page=[{**valid, "state": "closed"}])
    result = _run(remote_approval, write=True)
    assert result.returncode != 0
    assert json.loads(result.stdout)["results"][0]["reason"] == reason
    assert len(_posts(fake_gh)) == 1
    assert remote_approval.log.read_bytes() == original
    _seed_issues(fake_gh, valid)
    _settings(fake_gh, first_page=[valid])
    assert _run(remote_approval, write=True).returncode == 0
    assert len(_posts(fake_gh)) == 1


def test_create_retry_verifies_recorded_issue_and_marker(
    remote_approval: _Approval, fake_gh: Path
) -> None:
    first = _run(remote_approval, write=True)
    assert first.returncode == 0, first.stderr
    inode = remote_approval.log.stat().st_ino
    (issue,) = _issues(fake_gh)
    _seed_issues(fake_gh, {**issue, "body": "raw planted replacement body"})
    rejected = _run(remote_approval, write=True)
    assert rejected.returncode != 0
    assert "operation_marker_missing" in rejected.stderr
    assert "raw planted replacement body" not in rejected.stdout + rejected.stderr
    _seed_issues(fake_gh, issue)
    assert _run(remote_approval, write=True).returncode == 0
    assert len(_posts(fake_gh)) == 1
    assert remote_approval.log.stat().st_ino == inode


def test_create_competing_approval_copies_post_once(
    remote_approval: _Approval, fake_gh: Path
) -> None:
    _settings(fake_gh, delay=0.75)
    copy = remote_approval.path.with_name("copy.json")
    copy.write_bytes(remote_approval.path.read_bytes())
    cmd = [sys.executable, "-m", "incedental", *remote_approval.argv(write=True)]
    with subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE) as first:
        try:
            deadline = time.monotonic() + 3
            while not _posts(fake_gh) and time.monotonic() < deadline:
                time.sleep(0.01)
            assert _posts(fake_gh)
            second = _run(replace(remote_approval, path=copy), write=True)
            stdout, stderr = first.communicate(timeout=6)
        finally:
            if first.poll() is None:
                first.kill()
                first.communicate()
    assert first.returncode == 0, stderr
    assert second.returncode == 0, second.stderr
    assert json.loads(stdout)["results"][0]["outcome"] == "completed"
    assert len(_posts(fake_gh)) == 1
    assert remote_approval.log.read_bytes() == PREFIX + _entry(1, _status(101)) + _entry(
        2
    ) + _entry(3)


def test_evidence_cli_recovers_comment_after_lost_reply(
    remote_approval: _Approval, fake_gh: Path
) -> None:
    _seed_issues(fake_gh, _issue(42), _issue(43))
    remote_approval.save(clusters=[_evidence(1)])
    original = remote_approval.log.read_bytes()
    listing = remote_approval.files()
    preview = _run(remote_approval)
    assert remote_approval.files() == listing
    assert _posts(fake_gh) == []
    _settings(fake_gh, reply="lost")
    first = _run(remote_approval, write=True)
    assert remote_approval.log.read_bytes() == original
    _seed_issues(fake_gh, _issue(42, state="closed"), _issue(43))
    second = _run(remote_approval, write=True)

    assert second.returncode == 0, f"lost evidence reply was not recovered: {second.stderr}"
    assert preview.returncode == 0, preview.stderr
    assert (
        json.loads(preview.stdout)["results"][0]["safe_url"]
        == f"https://github.com/{UPSTREAM}/issues/42"
    )
    assert first.returncode != 0
    attempt = json.loads(first.stdout)["results"][0]
    assert attempt["operation_id"] == f"{1:032x}"
    outcome = json.loads(second.stdout)["results"][0]
    assert outcome["outcome"] == "completed"
    assert outcome["upstream_state"] == "closed"
    assert outcome["effect_url"] == f"https://github.com/{UPSTREAM}/issues/42#issuecomment-201"
    (post,) = _posts(fake_gh)
    assert post[0] == [
        "issue",
        "comment",
        "42",
        f"--repo=github.com/{UPSTREAM}",
        "--body-file",
        "-",
    ]
    assert base64.b64decode(post[1]) == BODY.replace(OP, f"{1:032x}").encode("utf-8")
    assert remote_approval.log.read_bytes() == PREFIX + _entry(1, _status(42)) + _entry(2) + _entry(
        3
    )


def test_evidence_batch_preserves_order_after_cas_failure(
    remote_approval: _Approval, fake_gh: Path
) -> None:
    _seed_issues(fake_gh, _issue(42))
    remote_approval.save(clusters=[_create(1), _evidence(2), _create(3)])
    _settings(
        fake_gh,
        edit_on="comment",
        edit_log=[_entry(2).decode(), _entry(2, "racing change").decode()],
    )
    first = _run(remote_approval, write=True)
    assert first.returncode != 0
    assert first.stdout, f"failed execution should return an ordered receipt: {first.stderr}"
    result = json.loads(first.stdout)
    assert [row["outcome"] for row in result["results"]] == [
        "completed",
        "partially_applied",
        "unattempted",
    ]
    assert result["summary"] == {
        "completed": 1,
        "partially_applied": 1,
        "failed": 0,
        "unattempted": 1,
    }
    assert (
        result["results"][1]["effect_url"]
        == f"https://github.com/{UPSTREAM}/issues/42#issuecomment-201"
    )
    assert result["results"][1]["stage"] == "checkpoint"
    assert remote_approval.log.read_bytes() == (
        PREFIX + _entry(1, _status(102)) + _entry(2, "racing change") + _entry(3)
    )
    assert [call[0][1] for call in _posts(fake_gh)] == ["create", "comment"]

    _settings(fake_gh)
    remote_approval.log.write_bytes(PREFIX + _entry(1, _status(102)) + _entry(2) + _entry(3))
    assert _run(remote_approval, write=True).returncode == 0
    assert [call[0][1] for call in _posts(fake_gh)] == ["create", "comment", "create"]
    assert remote_approval.log.read_bytes() == (
        PREFIX + _entry(1, _status(102)) + _entry(2, _status(42)) + _entry(3, _status(103))
    )
