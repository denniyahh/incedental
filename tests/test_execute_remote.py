"""Offline process-level controls for approved upstream writes and recovery."""

import base64
import csv
import json
import os
import subprocess
import sys
import time
from collections.abc import Iterable, Sequence
from dataclasses import replace
from pathlib import Path
from typing import Any, cast

import pytest
from test_execute import PREFIX, UPSTREAM, _Approval, _cluster, _entry, _journal_file, _status

from incedental import executor
from incedental.cli import main
from incedental.config import Profile
from incedental.execution_plan import ApprovedPlan
from incedental.pii import Finding, ScanError, ScanSubject, scan_strings

OP = "0123456789abcdef0123456789abcdef"
TITLE = "--literal $(echo local)"
BODY = f"Résumé and CRLF example\r\n\r\n<!-- incedental-op:{OP} -->\r\n"
# A hang guard, not a speed check: the costliest child here needs about 2 CPU-seconds (#45).
RUN_TIMEOUT_SECONDS = 30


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
            "status_label": "Status",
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
        timeout=RUN_TIMEOUT_SECONDS,
        check=False,
    )


def test_run_deadline_stops_a_stuck_child(
    remote_approval: _Approval, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(sys.modules[__name__], "RUN_TIMEOUT_SECONDS", 1)
    with pytest.raises(subprocess.TimeoutExpired) as expired:
        _run(remote_approval, setup="import time; time.sleep(10)")
    assert expired.value.timeout == 1


def _settings(root: Path, **values: object) -> None:
    (root / "settings.json").write_text(json.dumps(values), encoding="utf-8")


def _calls(root: Path) -> list[list[Any]]:
    return [json.loads(line) for line in (root / "calls.jsonl").read_text().splitlines()]


def _posts(root: Path) -> list[list[Any]]:
    return [call for call in _calls(root) if call[0][0] == "issue"]


def _issues(root: Path) -> list[dict[str, object]]:
    return cast(list[dict[str, object]], json.loads((root / "remote.json").read_bytes()))


def _seed_issues(root: Path, *issues: dict[str, object]) -> None:
    (root / "remote.json").write_text(json.dumps(issues), encoding="utf-8")


def _issue(
    number: int, *, body: str = "", state: str = "open", **fields: object
) -> dict[str, object]:
    kind = "pull" if "pull_request" in fields else "issues"
    return {
        "number": number,
        "state": state,
        "title": "Synthetic issue",
        "body": body,
        "html_url": f"https://github.com/{UPSTREAM}/{kind}/{number}",
        **fields,
    }


@pytest.mark.parametrize("spelling", ["configured", "canonical", "safe"])
def test_preflight_blocks_both_log_path_spellings(
    remote_approval: _Approval, fake_gh: Path, spelling: str
) -> None:
    alias = remote_approval.log.with_name("ledger-alias.md")
    alias.symlink_to(remote_approval.log.name)
    profile = json.loads(remote_approval.profile.read_bytes())
    profile["log_path"] = str(alias)
    remote_approval.profile.write_text(json.dumps(profile))
    title = {"configured": str(alias), "canonical": str(remote_approval.log), "safe": TITLE}[
        spelling
    ]
    remote_approval.save(clusters=[_create(1, title=title)])
    before, files = remote_approval.log.read_bytes(), remote_approval.files()
    preview = _run(remote_approval)
    result = _run(remote_approval, write=True)
    if spelling == "safe":
        assert preview.returncode == result.returncode == 0
        assert len(_posts(fake_gh)) == 1
        assert _status(101).encode() in remote_approval.log.read_bytes()
    else:
        assert (preview.returncode, result.returncode, len(_posts(fake_gh))) == (2, 2, 0)
        for run in (preview, result):
            assert json.loads(run.stdout)["error"] == {"stage": "pii", "reason": "pii_rejected"}
            assert str(alias) not in run.stdout + run.stderr
        assert remote_approval.log.read_bytes() == before
        assert remote_approval.files() == files


@pytest.mark.parametrize(
    ("bound", "current", "accepted"),
    [
        (None, "Status", False),
        (None, "State", False),
        ("Status", "Status", True),
        ("Status", "State", False),
        ("State", "State", True),
        ("State", "Status", False),
    ],
)
def test_approval_binds_status_label(
    remote_approval: _Approval, fake_gh: Path, bound: str | None, current: str, accepted: bool
) -> None:
    original = remote_approval.log.read_bytes()
    # Put both labels in the selected entry.
    original = original.replace(_entry(2), b"- **State:** open\r\n" + _entry(2), 1)
    remote_approval.log.write_bytes(original)
    profile = json.loads(remote_approval.profile.read_bytes())
    profile["fields"]["status"] = bound or "State"
    remote_approval.profile.write_text(json.dumps(profile))
    if bound is not None:
        remote_approval.save(status_label=bound)
    else:
        del remote_approval.document["status_label"]
        remote_approval.save()
    profile["fields"]["status"] = current
    remote_approval.profile.write_text(json.dumps(profile))
    files = remote_approval.files()
    preview = _run(remote_approval)
    result = _run(remote_approval, write=True)
    if accepted:
        assert (preview.returncode, result.returncode, len(_posts(fake_gh))) == (0, 0, 1)
        assert remote_approval.log.read_bytes() == original.replace(
            f"- **{current}:** open".encode(), f"- **{current}:** {_status(101)}".encode(), 1
        )
    else:
        assert (preview.returncode, result.returncode, len(_posts(fake_gh))) == (2, 2, 0)
        assert "status label" in result.stderr
        assert remote_approval.log.read_bytes() == original
        assert remote_approval.files() == files


@pytest.mark.parametrize("oversize", [True, False], ids=["oversize-utf8", "same-length-ascii"])
def test_late_argv_size_is_checked_before_first_post(
    remote_approval: _Approval, fake_gh: Path, oversize: bool
) -> None:
    if not sys.platform.startswith("linux"):
        pytest.skip("uses the Linux per-argument kernel limit")
    count = os.sysconf("SC_PAGESIZE") * 32 // 2
    remote_approval.save(
        clusters=[_create(1), _create(2, title=("é" if oversize else "a") * count)]
    )
    original, files = remote_approval.log.read_bytes(), remote_approval.files()
    preview = _run(remote_approval)
    result = _run(remote_approval, write=True)
    if oversize:
        assert (preview.returncode, result.returncode, len(_posts(fake_gh))) == (2, 2, 0)
        for run in (preview, result):
            assert json.loads(run.stdout)["error"] == {
                "stage": "transport",
                "reason": "argv_too_large",
                "field": "clusters[1].title",
            }
        assert remote_approval.log.read_bytes() == original
        assert remote_approval.files() == files
    else:
        assert (preview.returncode, result.returncode, len(_posts(fake_gh))) == (0, 0, 2)


@pytest.mark.parametrize("extra_env", [False, True], ids=["fits", "environment-overflow"])
def test_late_combined_argv_and_environment_budget(
    remote_approval: _Approval, fake_gh: Path, extra_env: bool
) -> None:
    if not sys.platform.startswith("linux") or os.sysconf("SC_PAGESIZE") != 4096:
        pytest.skip("uses the Linux stack-derived 128 KiB total argument limit")
    second = {**_create(2, title="a" * 90_000), "draft_labels": ["b" * 32_000]}
    remote_approval.save(clusters=[_create(1), second])
    original, files = remote_approval.log.read_bytes(), remote_approval.files()
    setup = (
        "import os, resource; "
        "_, hard_stack = resource.getrlimit(resource.RLIMIT_STACK); "
        "resource.setrlimit(resource.RLIMIT_STACK, (512 * 1024, hard_stack)); "
        f"os.environ['INCEDENTAL_SYNTHETIC_PADDING'] = 'c' * {16_384 if extra_env else 0}"
    )
    preview = _run(remote_approval, setup=setup)
    result = _run(remote_approval, write=True, setup=setup)
    if extra_env:
        assert (preview.returncode, result.returncode, len(_posts(fake_gh))) == (2, 2, 0)
        assert json.loads(result.stdout)["error"] == {
            "stage": "transport",
            "reason": "argv_too_large",
        }
        assert remote_approval.log.read_bytes() == original
        assert remote_approval.files() == files
    else:
        assert (preview.returncode, result.returncode, len(_posts(fake_gh))) == (0, 0, 2)


@pytest.mark.parametrize("room", [80, 512], ids=["over-cumulative-cap", "within-cap"])
def test_preflight_checks_cumulative_projected_log_bytes(
    remote_approval: _Approval, fake_gh: Path, room: int
) -> None:
    remote_approval.save(clusters=[_create(1), _create(2)])
    original, files = remote_approval.log.read_bytes(), remote_approval.files()
    cap = len(original) + room
    setup = f"from incedental import parser; parser.MAX_LOG_BYTES = {cap}"
    preview = _run(remote_approval, setup=setup)
    result = _run(remote_approval, write=True, setup=setup)
    if room == 80:
        assert (preview.returncode, result.returncode, len(_posts(fake_gh))) == (2, 2, 0)
        for run in (preview, result):
            receipt = json.loads(run.stdout)
            assert receipt["error"] == {"stage": "preflight", "reason": "log_too_large"}
            assert receipt["results"][1]["reason"] == "log_too_large"
        assert remote_approval.log.read_bytes() == original
        assert remote_approval.files() == files
    else:
        assert (preview.returncode, result.returncode, len(_posts(fake_gh))) == (0, 0, 2)
        assert len(remote_approval.log.read_bytes()) <= cap


def test_preflight_bounds_each_checkpoint_even_when_next_checkpoint_shrinks_log(
    remote_approval: _Approval, fake_gh: Path
) -> None:
    long_status = "open " + "x" * 256
    original = PREFIX + _entry(1) + _entry(2, long_status)
    remote_approval.log.write_bytes(original)
    second = _create(2)
    anchors = cast(list[dict[str, str]], second["entry_anchors"])
    anchors[0]["expected_status_raw"] = long_status
    remote_approval.save(clusters=[_create(1), second])
    files = remote_approval.files()
    assert len(PREFIX + _entry(1, _status(101)) + _entry(2, _status(102))) < len(original)
    setup = f"from incedental import parser; parser.MAX_LOG_BYTES = {len(original)}"
    preview = _run(remote_approval, setup=setup)
    result = _run(remote_approval, write=True, setup=setup)
    assert (preview.returncode, result.returncode, len(_posts(fake_gh))) == (2, 2, 0)
    assert json.loads(result.stdout)["results"][0]["reason"] == "log_too_large"
    assert remote_approval.log.read_bytes() == original
    assert remote_approval.files() == files


def test_recovered_upstream_url_survives_failed_checkpoint_preflight(
    remote_approval: _Approval, fake_gh: Path
) -> None:
    _settings(fake_gh, reply="lost")
    original = remote_approval.log.read_bytes()
    assert _run(remote_approval, write=True).returncode == 2
    journal = _journal_file(remote_approval)
    pending = journal.read_bytes()
    assert json.loads(pending)["upstream_effects"][OP]["url"] is None
    remote_approval.log.write_bytes(original.replace(b"Status:** open", b"Status:** closed", 1))
    preview = _run(remote_approval)
    assert preview.returncode == 2
    assert json.loads(preview.stdout)["results"][0]["effect_url"].endswith("/101")
    assert journal.read_bytes() == pending
    retry = _run(remote_approval, write=True)
    assert retry.returncode == 2
    row = json.loads(retry.stdout)["results"][0]
    assert row["reason"] == "cas_mismatch"
    state = json.loads(journal.read_bytes())
    assert state["checkpoints"] == ["pending"]
    assert state["upstream_effects"][OP]["url"] == row["effect_url"]
    remote_approval.log.write_bytes(original)
    _settings(fake_gh, incomplete=True)
    assert _run(remote_approval, write=True).returncode == 0
    assert len(_posts(fake_gh)) == 1


def test_completed_checkpoint_requires_current_local_verification(
    remote_approval: _Approval, fake_gh: Path
) -> None:
    assert _run(remote_approval, write=True).returncode == 0
    completed = remote_approval.log.read_bytes()
    remote_approval.log.write_bytes(completed.replace(_status(101).encode(), b"closed", 1))
    retry = _run(remote_approval, write=True)
    assert retry.returncode == 2
    receipt = json.loads(retry.stdout)
    row = receipt["results"][0]
    assert row["cluster_id"] == "cluster-1"
    assert row["effect_url"].endswith("/101")
    assert row["reason"] == "cas_mismatch"
    assert row["outcome"] == "partially_applied"
    assert receipt["summary"] == {
        "completed": 0,
        "partially_applied": 1,
        "failed": 0,
        "unattempted": 0,
    }
    remote_approval.log.write_bytes(completed)
    assert _run(remote_approval, write=True).returncode == 0
    assert len(_posts(fake_gh)) == 1


def test_concurrent_completion_between_initial_progress_read_and_preflight(
    remote_approval: _Approval,
    fake_gh: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    original_load = executor._load_progress
    completed = False

    def load_then_complete(plan: ApprovedPlan) -> executor._Progress:
        nonlocal completed
        old = original_load(plan)
        if not completed:
            completed = True
            assert _run(remote_approval, write=True).returncode == 0
        return old

    monkeypatch.setattr(executor, "_load_progress", load_then_complete)
    result = main(remote_approval.argv(write=True))
    receipt = json.loads(capsys.readouterr().out)
    assert result == 0, receipt
    assert receipt["summary"]["completed"] == 1
    assert len(_posts(fake_gh)) == 1


@pytest.mark.parametrize("drift", [False, True], ids=["verified-prefix", "drifted-prefix"])
def test_retry_reports_completed_prefix_when_later_effect_is_unresolved(
    remote_approval: _Approval, fake_gh: Path, drift: bool
) -> None:
    remote_approval.save(clusters=[_create(1), _create(2), _create(3)])
    # Let the second fake post succeed, then make its reply unavailable to the executor.
    setup = (
        "from incedental import github\n"
        "create_issue = github.create_issue\n"
        "def lose_second_reply(post, repo, operation):\n"
        "    issue = create_issue(post, repo, operation)\n"
        f"    if operation == {f'{2:032x}'!r}:\n"
        "        raise github.GitHubError('gh_timeout')\n"
        "    return issue\n"
        "github.create_issue = lose_second_reply\n"
    )
    assert _run(remote_approval, write=True, setup=f"exec({setup!r})").returncode == 2
    completed, uncertain = _issues(fake_gh)
    progress = _journal_file(remote_approval).read_bytes()
    checkpointed = remote_approval.log.read_bytes()
    assert checkpointed == PREFIX + _entry(1, _status(101)) + _entry(2) + _entry(3)
    assert json.loads(progress)["checkpoints"] == ["completed", "pending"]
    _seed_issues(fake_gh, completed)
    log = checkpointed.replace(_status(101).encode(), b"closed", 1) if drift else checkpointed
    remote_approval.log.write_bytes(log)

    for write in (False, True):
        retry = _run(remote_approval, write=write)
        assert retry.returncode == 2
        receipt = json.loads(retry.stdout)
        first, second, third = receipt["results"]
        assert first["effect_url"].endswith("/101")
        assert first["outcome"] == ("partially_applied" if drift else "completed")
        assert first.get("reason") == ("cas_mismatch" if drift else None)
        assert second["outcome"] == "failed"
        assert second["reason"] == "operation_not_found"
        assert third["outcome"] == "unattempted"
        assert receipt["summary"] == {
            "completed": int(not drift),
            "partially_applied": int(drift),
            "failed": 1,
            "unattempted": 1,
        }
        assert remote_approval.log.read_bytes() == log
        assert _journal_file(remote_approval).read_bytes() == progress
        assert len(_posts(fake_gh)) == 2

    _seed_issues(fake_gh, completed, uncertain)
    remote_approval.log.write_bytes(checkpointed)
    assert _run(remote_approval, write=True).returncode == 0
    assert len(_posts(fake_gh)) == 3


@pytest.mark.parametrize("other_writer", [False, True], ids=["unchanged-closed", "already-posted"])
def test_preliminary_evidence_check_retries_when_concurrent_writer_completes(
    remote_approval: _Approval,
    fake_gh: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    other_writer: bool,
) -> None:
    remote_approval.save(clusters=[_evidence(1)])
    _seed_issues(fake_gh, _issue(42, state="open" if other_writer else "closed"))
    original, files = remote_approval.log.read_bytes(), remote_approval.files()
    verify_targets, calls = executor._verify_targets, 0

    def verify_after_other_writer(
        plan: ApprovedPlan, prepared: list[executor._Checkpoint], progress: executor._Progress
    ) -> None:
        nonlocal calls
        calls += 1
        if other_writer and calls == 1:
            assert _run(remote_approval, write=True).returncode == 0
            _seed_issues(fake_gh, _issue(42, state="closed"))
        verify_targets(plan, prepared, progress)

    monkeypatch.setattr(executor, "_verify_targets", verify_after_other_writer)
    result = main(remote_approval.argv(write=True))
    receipt = json.loads(capsys.readouterr().out)
    if other_writer:
        assert (result, calls, len(_posts(fake_gh))) == (0, 2, 1), receipt
        assert receipt["results"][0]["outcome"] == "completed"
        assert receipt["results"][0]["upstream_state"] == "closed"
        assert _run(remote_approval, write=True).returncode == 0
        assert len(_posts(fake_gh)) == 1
    else:
        assert (result, calls, len(_posts(fake_gh))) == (2, 1, 0)
        assert receipt["results"][0]["reason"] == "issue_closed"
        assert remote_approval.log.read_bytes() == original
        assert remote_approval.files() == files


@pytest.mark.parametrize("advance", [False, True], ids=["unchanged", "log-only-advance"])
def test_unlocked_preflight_retries_only_after_snapshot_advances(
    remote_approval: _Approval,
    fake_gh: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    advance: bool,
) -> None:
    original = remote_approval.log.read_bytes()
    conflict = original.replace(b"Status:** open", b"Status:** closed", 1)
    remote_approval.log.write_bytes(conflict)
    files = remote_approval.files()
    preflight, attempts = executor._preflight, 0

    def preflight_then_correct(
        profile: Profile,
        plan: ApprovedPlan,
        prepared: list[executor._Checkpoint],
        progress: executor._Progress,
        outcomes: list[executor._Outcome],
    ) -> set[int]:
        nonlocal attempts
        attempts += 1
        try:
            return preflight(profile, plan, prepared, progress, outcomes)
        except executor.ExecutionError:
            if advance and attempts == 1:
                remote_approval.log.write_bytes(original)
            raise

    monkeypatch.setattr(executor, "_preflight", preflight_then_correct)
    result = main(remote_approval.argv(write=True))
    receipt = json.loads(capsys.readouterr().out)
    if advance:
        assert (result, attempts, len(_posts(fake_gh))) == (0, 2, 1)
        assert receipt["results"][0]["outcome"] == "completed"
    else:
        assert (result, attempts, len(_posts(fake_gh))) == (2, 1, 0)
        assert receipt["results"][0]["reason"] == "cas_mismatch"
        assert remote_approval.log.read_bytes() == conflict
        assert remote_approval.files() == files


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
    original = remote_approval.log.read_bytes()
    listing = remote_approval.files()

    def fail_second(
        subjects: Iterable[ScanSubject], patterns: Sequence[str]
    ) -> tuple[Finding, ...]:
        if any(f"{2:032x}" in subject.text for subject in subjects):
            raise ScanError("raw planted scanner error")
        return scan_strings(subjects, patterns)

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

    def fail(*args: object) -> None:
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


def _comment(identifier: int, parent: int, body: str, **changes: object) -> dict[str, object]:
    return {
        "id": identifier,
        "html_url": f"https://github.com/{UPSTREAM}/issues/{parent}#issuecomment-{identifier}",
        "issue_url": f"https://api.github.com/repos/{UPSTREAM}/issues/{parent}",
        "body": body,
        **changes,
    }


def _seed_comments(root: Path, *comments: dict[str, object]) -> None:
    (root / "comments.json").write_text(json.dumps(comments), encoding="utf-8")


@pytest.mark.parametrize(
    ("invalid", "reason"),
    [
        (None, "gh_failed"),
        (
            _issue(42, html_url="https://github.com/elsewhere/unit/issues/42"),
            "unexpected_issue_identity",
        ),
        (_issue(42, pull_request={}), "unexpected_issue_identity"),
        (_issue(42, state="closed"), "issue_closed"),
    ],
)
def test_preflight_bad_evidence_target_blocks_earlier_create(
    remote_approval: _Approval, fake_gh: Path, invalid: dict[str, object] | None, reason: str
) -> None:
    remote_approval.save(clusters=[_create(1), _evidence(2)])
    before = remote_approval.log.read_bytes()
    listing = remote_approval.files()
    _seed_issues(fake_gh, *([invalid] if invalid is not None else []))
    for write in (False, True):
        failure = _run(remote_approval, write=write)
        assert failure.returncode != 0
        assert json.loads(failure.stdout)["error"] == {"stage": "target", "reason": reason}
        assert _posts(fake_gh) == []
        assert remote_approval.files() == listing
        assert remote_approval.log.read_bytes() == before
    _seed_issues(fake_gh, _issue(42))
    control = _run(remote_approval, write=True)
    assert control.returncode == 0, control.stderr
    assert [call[0][1] for call in _posts(fake_gh)] == ["create", "comment"]


@pytest.mark.parametrize("change", ["closed", "missing", "wrong_repo", "wrong_number", "pr"])
def test_link_only_uses_scoped_reads(
    remote_approval: _Approval, fake_gh: Path, change: str
) -> None:
    remote_approval.save(clusters=[_cluster(42, 1)])
    rows = {
        "closed": [_issue(42, state="closed")],
        "missing": [],
        "wrong_repo": [_issue(42, html_url="https://github.com/elsewhere/unit/issues/42")],
        "wrong_number": [_issue(42, html_url=f"https://github.com/{UPSTREAM}/issues/43")],
        "pr": [_issue(42, pull_request={})],
    }
    _seed_issues(fake_gh, *rows[change])
    before = remote_approval.log.read_bytes()
    listing = remote_approval.files()
    preview = _run(remote_approval)
    assert remote_approval.files() == listing
    assert remote_approval.log.read_bytes() == before
    written = _run(remote_approval, write=True)
    assert _calls(fake_gh)
    assert all(
        args
        == ["api", "--hostname", "github.com", "--method", "GET", f"repos/{UPSTREAM}/issues/42"]
        and body == ""
        for args, body in _calls(fake_gh)
    )
    if change == "closed":
        assert preview.returncode == written.returncode == 0
        assert json.loads(preview.stdout)["results"][0]["upstream_state"] == "closed"
        assert remote_approval.log.read_bytes() == (
            PREFIX + _entry(1, _status(42)) + _entry(2) + _entry(3)
        )
    else:
        assert preview.returncode == written.returncode == 2
        assert json.loads(written.stdout)["results"][0]["safe_url"] is None
        assert remote_approval.files() == listing
        assert remote_approval.log.read_bytes() == before


@pytest.mark.parametrize(
    ("change", "reason"),
    [
        ("zero", "operation_not_found"),
        ("other_issue", "operation_not_found"),
        ("multiple", "operation_ambiguous"),
        ("incomplete", "gh_incomplete_listing"),
        ("wrong_api_parent", "unexpected_comment_identity"),
    ],
)
def test_evidence_rejects_unresolved_scoped_recovery(
    remote_approval: _Approval, fake_gh: Path, change: str, reason: str
) -> None:
    _seed_issues(fake_gh, _issue(42), _issue(43))
    remote_approval.save(clusters=[_evidence(1)])
    before = remote_approval.log.read_bytes()
    _settings(fake_gh, reply="wrong_parent")
    first = _run(remote_approval, write=True)
    assert first.returncode != 0
    assert json.loads(first.stdout)["results"][0]["reason"] == "unexpected_comment_identity"
    approved_body = BODY.replace(OP, f"{1:032x}")
    valid = _comment(201, 42, approved_body)
    if change == "zero":
        _seed_comments(fake_gh)
    elif change == "other_issue":
        _seed_comments(fake_gh, _comment(201, 43, approved_body))
    elif change == "multiple":
        _settings(fake_gh, first_comments_page=[_comment(202, 42, approved_body)])
    elif change == "incomplete":
        _settings(fake_gh, incomplete=True)
    else:
        _settings(
            fake_gh,
            first_comments_page=[_comment(203, 43, approved_body, issue_url=valid["issue_url"])],
        )
    retry = _run(remote_approval, write=True)
    assert retry.returncode != 0
    assert json.loads(retry.stdout)["error"] == {"stage": "reconcile", "reason": reason}
    assert _posts(fake_gh)[0][0][1] == "comment"
    assert len(_posts(fake_gh)) == 1
    assert remote_approval.log.read_bytes() == before

    _seed_comments(fake_gh, valid)
    _settings(fake_gh, first_comments_page=[valid])
    assert _run(remote_approval, write=True).returncode == 0
    assert len(_posts(fake_gh)) == 1


def test_evidence_revalidates_recorded_comment_parent(
    remote_approval: _Approval, fake_gh: Path
) -> None:
    _seed_issues(fake_gh, _issue(42), _issue(43))
    remote_approval.save(clusters=[_evidence(1), _create(2)])
    _settings(
        fake_gh,
        edit_on="comment",
        edit_log=[_entry(1).decode(), _entry(1, "racing change").decode()],
    )
    assert _run(remote_approval, write=True).returncode != 0
    existing = json.loads((fake_gh / "comments.json").read_bytes())[0]
    _seed_comments(
        fake_gh, {**existing, "issue_url": f"https://api.github.com/repos/{UPSTREAM}/issues/43"}
    )
    _settings(fake_gh)
    remote_approval.log.write_bytes(PREFIX + _entry(1) + _entry(2) + _entry(3))
    wrong = _run(remote_approval, write=True)
    assert wrong.returncode != 0
    assert json.loads(wrong.stdout)["error"] == {
        "stage": "reconcile",
        "reason": "unexpected_comment_identity",
    }
    assert [call[0][1] for call in _posts(fake_gh)] == ["comment"]
    _seed_comments(fake_gh, existing)
    assert _run(remote_approval, write=True).returncode == 0
    assert [call[0][1] for call in _posts(fake_gh)] == ["comment", "create"]


@pytest.mark.parametrize("fault", ["pii", "status", "argv"])
def test_preflight_mixed_batch_fail_closed(
    remote_approval: _Approval, fake_gh: Path, fault: str
) -> None:
    _seed_issues(fake_gh, _issue(42))
    original = remote_approval.log.read_bytes()
    body = "path /home/example-user " + BODY if fault == "pii" else BODY
    title = "flagged only when scanned as argv" if fault == "argv" else TITLE
    if fault == "status":
        remote_approval.log.write_bytes(original.replace(_entry(2), _entry(2, "racing edit")))
    if fault == "argv":
        document = json.loads(remote_approval.profile.read_bytes())
        document["pii_patterns"].append("^--title=flagged only")
        remote_approval.profile.write_text(json.dumps(document))
    remote_approval.save(clusters=[_create(1, title=title), _evidence(2, body=body)])
    listing = remote_approval.files()
    before = remote_approval.log.read_bytes()
    result = _run(remote_approval, write=True)
    assert result.returncode != 0
    rows = json.loads(result.stdout)["results"]
    assert [row["outcome"] for row in rows] == (
        ["failed", "unattempted"] if fault == "argv" else ["unattempted", "failed"]
    )
    assert "/home/example-user" not in result.stdout + result.stderr
    assert title not in result.stdout + result.stderr
    assert _calls(fake_gh) == []
    assert remote_approval.files() == listing
    assert remote_approval.log.read_bytes() == before
    remote_approval.log.write_bytes(original)
    remote_approval.save(clusters=[_create(1), _evidence(2)])
    assert _run(remote_approval, write=True).returncode == 0
    assert [call[0][1] for call in _posts(fake_gh)] == ["create", "comment"]


@pytest.mark.parametrize("fault", ["reused_id", "empty", "embedded", "duplicate_line"])
def test_preflight_evidence_requires_bound_unambiguous_marker(
    remote_approval: _Approval, fake_gh: Path, fault: str
) -> None:
    _seed_issues(fake_gh, _issue(42))
    evidence = _evidence(2)
    marker = f"<!-- incedental-op:{2:032x} -->"
    if fault == "reused_id":
        evidence.update(upstream_operation_id=OP, evidence_body=BODY)
    elif fault == "empty":
        evidence["evidence_body"] = f"  \r\n{marker}\r\n"
    elif fault == "embedded":
        evidence["evidence_body"] = f"embedded {marker}\n"
    else:
        evidence["evidence_body"] = f"details\n{marker}\n{marker}\n"
    remote_approval.save(clusters=[_create(1), evidence])
    denied = _run(remote_approval, write=True)
    assert denied.returncode == 2
    assert _calls(fake_gh) == []
    remote_approval.save(clusters=[_create(1), _evidence(2)])
    assert _run(remote_approval, write=True).returncode == 0
