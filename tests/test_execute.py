"""Offline CLI controls for approval validation and recoverable local checkpoints."""

import contextlib
import hashlib
import json
import os
import subprocess
import sys
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

import pytest

import incedental.executor as executor
import incedental.parser as parser
from incedental.cli import main
from incedental.config import Profile
from incedental.journal import commit_state
from incedental.models import ApplyResult, StatusUpdate
from incedental.parser import heading_hash
from incedental.pii import ScanError, ScanSubject

UPSTREAM = "example-org/example-repo"
PREFIX = b"# Incident log\r\n\r\n"


def _entry(index: int, status: str = "open") -> bytes:
    return f"## 2026-01-01 example {index}\r\n- **Status:** {status}\r\n".encode()


def _status(number: int) -> str:
    return f"upstreamed (https://github.com/{UPSTREAM}/issues/{number})"


def _cluster(cluster: int, *entries: int) -> dict[str, object]:
    return {
        "cluster_id": f"cluster-{cluster}",
        "upstream_action": "LINK_ONLY",
        "upstream_number": cluster,
        "fork_action": "SKIP",
        "entry_anchors": [
            {
                "anchor": f"2026-01-01:{heading_hash(f'2026-01-01 example {entry}')}",
                "expected_status_raw": "open",
            }
            for entry in entries
        ],
        "target_status_template": "upstreamed ({upstream_url})",
    }


@dataclass
class _Approval:
    log: Path
    profile: Path
    path: Path
    document: dict[str, object]

    def save(self, **changes: object) -> None:
        self.document.update(changes)
        unsigned = {key: value for key, value in self.document.items() if key != "approval_digest"}
        encoded = json.dumps(
            unsigned, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False
        ).encode()
        self.document["approval_digest"] = hashlib.sha256(encoded).hexdigest()
        self.path.write_text(json.dumps(self.document), encoding="utf-8")

    def argv(self, *, write: bool = False) -> list[str]:
        argv = ["--config", str(self.profile), "execute", "--plan", str(self.path)]
        return [*argv, "--write"] if write else argv

    def files(self) -> set[str]:
        return {path.name for path in self.log.parent.iterdir()}


@pytest.fixture
def approval(tmp_path: Path, valid_profile_path: Path, fake_gh: Path) -> _Approval:
    log = tmp_path / "incidents.md"
    log.write_bytes(PREFIX + _entry(1) + _entry(2) + _entry(3))
    result = _Approval(
        log,
        valid_profile_path,
        tmp_path / "approval.json",
        {
            "schema_version": 1,
            "approval_id": "0123456789abcdef0123456789abcdef",
            "profile": "example-project",
            "upstream_repo": UPSTREAM,
            "fork_repo": "example-user/example-repo",
            "log_path": str(log.resolve()),
            "status_label": "Status",
            "clusters": [_cluster(42, 1)],
        },
    )
    result.save()

    (fake_gh / "settings.json").write_text('{"default_issue":true}', encoding="utf-8")
    return result


def test_link_only_cli_preview_then_write(
    approval: _Approval, fake_gh: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    listing = approval.files()
    before = approval.log.read_bytes()
    assert main(approval.argv()) == 0
    output = capsys.readouterr().out
    preview = json.loads(output)
    assert preview["dry_run"] is True
    assert preview["results"][0]["safe_url"] == f"https://github.com/{UPSTREAM}/issues/42"
    assert preview["results"][0]["planned_status"] == _status(42)
    assert preview["results"][0]["upstream_state"] == "open"
    assert main(approval.argv()) == 0
    assert capsys.readouterr().out == output
    assert approval.files() == listing
    assert approval.log.read_bytes() == before

    assert main(approval.argv(write=True)) == 0
    receipt = json.loads(capsys.readouterr().out)
    assert receipt["dry_run"] is False
    assert receipt["results"][0]["outcome"] == "completed"
    assert approval.log.read_bytes() == PREFIX + _entry(1, _status(42)) + _entry(2) + _entry(3)


def test_execute_reports_one_row_per_cluster_in_approval_order(
    approval: _Approval, capsys: pytest.CaptureFixture[str]
) -> None:
    approval.save(clusters=[_cluster(30, 3), _cluster(10, 1, 2)])
    assert main(approval.argv()) == 0
    results = json.loads(capsys.readouterr().out)["results"]
    assert [row["cluster_id"] for row in results] == ["cluster-30", "cluster-10"]
    assert main(approval.argv(write=True)) == 0
    results = json.loads(capsys.readouterr().out)["results"]
    assert [row["cluster_id"] for row in results] == ["cluster-30", "cluster-10"]
    assert approval.log.read_bytes() == PREFIX + _entry(1, _status(10)) + _entry(
        2, _status(10)
    ) + _entry(3, _status(30))


def test_execute_empty_approval_does_not_create_sidecars(
    approval: _Approval, capsys: pytest.CaptureFixture[str]
) -> None:
    approval.save(clusters=[])
    listing = approval.files()
    before = approval.log.stat()
    assert main(approval.argv(write=True)) == 0
    assert json.loads(capsys.readouterr().out)["results"] == []
    assert approval.files() == listing
    assert approval.log.stat().st_ino == before.st_ino
    assert approval.log.read_bytes() == PREFIX + _entry(1) + _entry(2) + _entry(3)


@pytest.mark.parametrize("version", [True, 1.0])
def test_execute_rejects_noninteger_schema_version(approval: _Approval, version: object) -> None:
    approval.save(schema_version=version)
    listing = approval.files()
    assert main(approval.argv(write=True)) == 2
    assert approval.files() == listing


@pytest.mark.parametrize(
    "change", ["destination", "digest", "alias", "redundant_path", "missing_fork"]
)
def test_execute_rejects_unbound_document(approval: _Approval, change: str) -> None:
    if change == "destination":
        approval.save(upstream_repo="other-org/other-repo")
    elif change == "digest":
        approval.document["clusters"] = [_cluster(51, 1)]
        approval.path.write_text(json.dumps(approval.document), encoding="utf-8")
    elif change == "alias":
        alias = approval.log.with_name("alias.md")
        alias.symlink_to(approval.log)
        approval.save(log_path=str(alias))
    elif change == "redundant_path":
        approval.save(log_path=f"{approval.log.parent}/./{approval.log.name}")
    else:
        profile = json.loads(approval.profile.read_text(encoding="utf-8"))
        profile["fork_repo"] = None
        approval.profile.write_text(json.dumps(profile), encoding="utf-8")
        del approval.document["fork_repo"]
        approval.save()
    listing = approval.files()
    assert main(approval.argv(write=True)) == 2
    assert approval.files() == listing
    assert approval.log.read_bytes() == PREFIX + _entry(1) + _entry(2) + _entry(3)


@pytest.mark.parametrize(
    "clusters",
    [
        [_cluster(42)],
        [_cluster(42, 1), _cluster(42, 2)],
        [_cluster(42, 1, 1)],
        [_cluster(42, 1), _cluster(43, 1)],
    ],
)
def test_execute_rejects_invalid_cluster_selection(approval: _Approval, clusters: object) -> None:
    approval.save(clusters=clusters)
    listing = approval.files()
    assert main(approval.argv(write=True)) == 2
    assert approval.files() == listing


def test_execute_preflights_later_status_before_any_write(
    approval: _Approval, capsys: pytest.CaptureFixture[str]
) -> None:
    approval.save(clusters=[_cluster(10, 1), _cluster(20, 2)])
    before = PREFIX + _entry(1) + _entry(2, "new status") + _entry(3)
    approval.log.write_bytes(before)
    listing = approval.files()
    assert main(approval.argv(write=True)) == 2
    assert approval.files() == listing
    receipt = json.loads(capsys.readouterr().out)
    assert [row["outcome"] for row in receipt["results"]] == ["unattempted", "failed"]
    assert approval.log.read_bytes() == before


def test_execute_fails_closed_on_scanner_error_with_scoped_read_subjects(
    approval: _Approval, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    seen: list[object] = []

    def fail_scan(subjects: Iterable[ScanSubject], patterns: Sequence[str]) -> tuple[()]:
        seen.extend(subjects)
        raise ScanError("private planted text")

    monkeypatch.setattr(executor, "scan_strings", fail_scan)
    listing = approval.files()
    assert main(approval.argv(write=True)) == 2
    output = capsys.readouterr()
    assert seen == [ScanSubject("repo", UPSTREAM), ScanSubject("number", "42")]
    assert approval.files() == listing
    assert "private planted text" not in output.out + output.err
    assert json.loads(output.out)["pii_passed"] is False


def test_execute_hard_links_are_refused_before_sidecars(
    approval: _Approval, capsys: pytest.CaptureFixture[str]
) -> None:
    alias = approval.log.with_name("hard-link.md")
    alias.hardlink_to(approval.log)
    listing = approval.files()
    inode = approval.log.stat().st_ino
    for write in (False, True):
        assert main(approval.argv(write=write)) == 2
        output = capsys.readouterr()
        assert '"hard_links"' in output.out or output.err.endswith("hard_links\n")
        assert approval.files() == listing
        assert alias.stat().st_ino == approval.log.stat().st_ino == inode
    alias.unlink()
    assert main(approval.argv(write=True)) == 0


def test_execute_distinct_approvals_keep_independent_checkpoints(
    approval: _Approval, capsys: pytest.CaptureFixture[str]
) -> None:
    first = approval.document.copy()
    assert main(approval.argv(write=True)) == 0
    approval.save(approval_id="a" * 32, clusters=[_cluster(20, 2)])
    assert main(approval.argv(write=True)) == 0
    inode = approval.log.stat().st_ino
    approval.save(**first)
    assert main(approval.argv(write=True)) == 0
    assert approval.log.stat().st_ino == inode
    assert approval.log.read_bytes() == PREFIX + _entry(1, _status(42)) + _entry(
        2, _status(20)
    ) + _entry(3)
    capsys.readouterr()


@pytest.mark.parametrize("clusters", [[_cluster(20, 2)], []], ids=["changed", "empty"])
def test_execute_same_id_with_changed_digest_is_refused(
    approval: _Approval, clusters: list[dict[str, object]]
) -> None:
    assert main(approval.argv(write=True)) == 0
    approval.save(clusters=clusters)
    inode = approval.log.stat().st_ino
    assert main(approval.argv(write=True)) == 2
    assert approval.log.stat().st_ino == inode


def _journal_file(approval: _Approval) -> Path:
    return next(approval.log.parent.glob(f".{approval.log.name}.incedental*json"))


@pytest.mark.parametrize(
    "damage", ["symlink", "hardlink", "permissions", "malformed", "duplicate", "oversize"]
)
def test_execute_rejects_unsafe_journal(
    approval: _Approval, damage: str, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(approval.argv(write=True)) == 0
    capsys.readouterr()
    journal = _journal_file(approval)
    raw = journal.read_bytes()
    if damage in {"symlink", "hardlink"}:
        alias = journal.with_name("alias.json")
        journal.rename(alias)
        if damage == "symlink":
            journal.symlink_to(alias)
        else:
            journal.hardlink_to(alias)
    elif damage == "permissions":
        journal.chmod(0o644)
    elif damage == "malformed":
        journal.write_bytes(raw.replace(b"\n", b"")[:-1] + b',"extra":true}')
    elif damage == "duplicate":
        journal.write_bytes(
            raw.replace(b"\n", b"")[:-1] + b',"approval_id":"0123456789abcdef0123456789abcdef"}'
        )
    else:
        journal.write_bytes(raw + b" " * (32 * 1024 * 1024))
    listing = approval.files()
    inode = approval.log.stat().st_ino
    assert main(approval.argv(write=True)) == 2
    assert approval.files() == listing
    assert approval.log.stat().st_ino == inode
    assert str(journal) not in capsys.readouterr().err


def test_execute_symlinked_lock_is_refused_before_checkpoint(
    approval: _Approval, capsys: pytest.CaptureFixture[str]
) -> None:
    target = approval.log.with_name("private.txt")
    target.write_text("private planted text", encoding="utf-8")
    target.chmod(0o600)
    approval.log.with_name(f".{approval.log.name}.incedental.lock").symlink_to(target)
    listing = approval.files()
    assert main(approval.argv(write=True)) == 2
    assert approval.files() == listing
    assert target.read_text(encoding="utf-8") == "private planted text"
    assert "private planted text" not in capsys.readouterr().err


def test_execute_failed_intent_persistence_keeps_the_log(
    approval: _Approval, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    def fail(*args: object) -> None:
        raise OSError("private planted text")

    inode = approval.log.stat().st_ino
    with monkeypatch.context() as fault:
        fault.setattr(executor, "commit_state", fail)
        try:
            code = main(approval.argv(write=True))
        except OSError:
            code = 1
    assert code == 2
    output = capsys.readouterr()
    assert json.loads(output.out)["results"][0]["outcome"] == "failed"
    assert "private planted text" not in output.out + output.err
    assert approval.log.stat().st_ino == inode
    assert main(approval.argv(write=True)) == 0
    assert approval.log.stat().st_ino != inode


def test_execute_accepts_unrelated_appended_entry(approval: _Approval) -> None:
    before = approval.log.read_bytes()
    with approval.log.open("ab") as handle:
        handle.write(_entry(4))
    assert main(approval.argv(write=True)) == 0
    expected = before.replace(_entry(1), _entry(1, _status(42))) + _entry(4)
    assert approval.log.read_bytes() == expected


def test_execute_rechecks_target_during_checkpoint(
    approval: _Approval, monkeypatch: pytest.MonkeyPatch
) -> None:
    log = approval.log
    target = log.with_name("replacement-target.md")
    original = log.read_bytes()
    real_read = parser.read_input

    def retarget_after_read(path: Path, cap: int, *, require_regular: bool = False) -> bytes:
        data = real_read(path, cap, require_regular=require_regular)
        if path == log:
            log.rename(target)
            log.symlink_to(target)
        return data

    with monkeypatch.context() as fault:
        fault.setattr(parser, "read_input", retarget_after_read)
        assert main(approval.argv(write=True)) == 2
    assert target.read_bytes() == original
    assert log.is_symlink()


def test_same_approval_retry_after_status_replace(
    approval: _Approval, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    before = approval.log.stat().st_ino

    def fail_completion(log_path: Path, approval_id: str, state: Mapping[str, object]) -> None:
        if approval.log.stat().st_ino != before:
            raise OSError("private planted text")
        commit_state(log_path, approval_id, state)

    with monkeypatch.context() as fault:
        fault.setattr(executor, "commit_state", fail_completion)
        try:
            code = main(approval.argv(write=True))
        except OSError:
            code = 1  # An unhandled exception from the executable exits 1.
    after = approval.log.stat().st_ino
    assert after != before
    assert approval.log.read_bytes() == PREFIX + _entry(1, _status(42)) + _entry(2) + _entry(3)
    assert code == 2
    output = capsys.readouterr()
    assert "private planted text" not in output.out + output.err
    assert json.loads(output.out)["results"][0]["outcome"] == "partially_applied"
    pending = _journal_file(approval).read_bytes()
    assert main(approval.argv(write=True)) == 0
    assert json.loads(capsys.readouterr().out)["results"][0]["outcome"] == "completed"
    assert approval.log.stat().st_ino == after
    assert _journal_file(approval).read_bytes() != pending


@pytest.mark.parametrize("changed", [False, True])
def test_execute_cannot_recover_without_matching_intent(
    approval: _Approval, monkeypatch: pytest.MonkeyPatch, changed: bool
) -> None:
    approval.save(clusters=[_cluster(42, 1, 2)])
    log = approval.log
    before = log.stat().st_ino

    def fail_completion(log_path: Path, approval_id: str, state: Mapping[str, object]) -> None:
        if log.stat().st_ino != before:
            raise OSError("injected completion failure")
        commit_state(log_path, approval_id, state)

    with monkeypatch.context() as fault:
        fault.setattr(executor, "commit_state", fail_completion)
        with contextlib.suppress(OSError):
            assert main(approval.argv(write=True)) == 2
    if changed:
        log.write_bytes(PREFIX + _entry(1, _status(42)) + _entry(2) + _entry(3))
    else:
        _journal_file(approval).unlink()
    after = log.stat().st_ino
    data = log.read_bytes()
    assert main(approval.argv(write=True)) == 2
    assert log.stat().st_ino == after
    assert log.read_bytes() == data


def test_execute_stops_at_first_checkpoint_failure(
    approval: _Approval, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    approval.save(clusters=[_cluster(10, 1), _cluster(20, 2), _cluster(30, 3)])

    def apply_then_change(
        profile: Profile,
        updates: Sequence[StatusUpdate],
        *,
        write: bool,
        require_canonical: bool = False,
    ) -> ApplyResult:
        applied = parser.apply_status_updates(
            profile, updates, write=write, require_canonical=require_canonical
        )
        if approval.log.read_bytes() == PREFIX + _entry(1, _status(10)) + _entry(2) + _entry(3):
            approval.log.write_bytes(
                PREFIX + _entry(1, _status(10)) + _entry(2, "racing edit") + _entry(3)
            )
        return applied

    monkeypatch.setattr(executor, "apply_status_updates", apply_then_change)
    assert main(approval.argv(write=True)) == 2
    receipt = json.loads(capsys.readouterr().out)
    assert [row["outcome"] for row in receipt["results"]] == ["completed", "failed", "unattempted"]
    assert receipt["summary"] == {
        "completed": 1,
        "partially_applied": 0,
        "failed": 1,
        "unattempted": 1,
    }
    assert approval.log.read_bytes() == PREFIX + _entry(1, _status(10)) + _entry(
        2, "racing edit"
    ) + _entry(3)


def test_execute_preview_during_lock_and_bounded_second_writer(
    approval: _Approval, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    copy = approval.path.with_name("copy.json")
    copy.write_bytes(approval.path.read_bytes())
    argv = approval.argv(write=True)
    argv[4] = str(copy)
    inode = approval.log.stat().st_ino

    def hold_before_replace(
        profile: Profile,
        updates: Sequence[StatusUpdate],
        *,
        write: bool,
        require_canonical: bool = False,
    ) -> ApplyResult:
        listing = approval.files()
        assert main(approval.argv()) == 0
        assert approval.files() == listing
        assert approval.log.stat().st_ino == inode
        with subprocess.Popen(
            [sys.executable, "-m", "incedental", *argv],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            env=os.environ.copy(),
        ) as writer:
            try:
                stdout, stderr = writer.communicate(timeout=7)
            except subprocess.TimeoutExpired:
                writer.kill()
                writer.communicate()
                pytest.fail("second writer did not return within the lock deadline")
        assert writer.returncode == 2
        assert b"busy" in stdout + stderr
        assert approval.files() == listing
        assert approval.log.stat().st_ino == inode
        return parser.apply_status_updates(
            profile, updates, write=write, require_canonical=require_canonical
        )

    with monkeypatch.context() as barrier:
        barrier.setattr(executor, "apply_status_updates", hold_before_replace)
        assert main(approval.argv(write=True)) == 0
    capsys.readouterr()
    replaced = approval.log.stat().st_ino
    assert replaced != inode
    assert main(argv) == 0
    assert approval.log.stat().st_ino == replaced
