"""apply-status --write guards at write time: stale log, hard-linked log, directory-sync failure."""

import errno
import json
import os
import stat
from collections.abc import Callable
from pathlib import Path

import pytest

from incedental.cli import main

TRACER_LOG = b"# Incidents\n\n## 2026-01-15 example tool drops a field\n- **Status:** open\n"
NEW_LOG = TRACER_LOG.replace(b"- **Status:** open\n", b"- **Status:** closed\n")
ANCHOR = "2026-01-15:6f6e4041"
CONCURRENT_EDIT = b"x"
INJECTED_REASON = "injected failure"
STALE_DETAIL = "log changed on disk after it was read"
TWO_LINKS_DETAIL = "log has 2 hard links; replacing it would split them"
MIN_FSYNC_CALLS = 2


def _update() -> dict[str, str]:
    return {"anchor": ANCHOR, "expected_status_raw": "open", "new_status": "closed"}


def _document() -> dict[str, object]:
    return {"schema_version": 1, "updates": [_update()]}


def _main(argv: list[str]) -> int:
    """Run the CLI in-process; an argparse rejection becomes its exit code."""
    try:
        return main(argv)
    except SystemExit as exc:
        assert isinstance(exc.code, int)
        return exc.code


def _write_argv(profile: Path, updates: Path) -> list[str]:
    return ["--config", str(profile), "apply-status", "--updates", str(updates), "--write"]


def _listing(directory: Path) -> list[str]:
    return sorted(p.name for p in directory.iterdir())


def _conflict_payload(reason: str, detail: str) -> dict[str, object]:
    return {
        "schema_version": 1,
        "dry_run": False,
        "applied_count": 0,
        "conflicts": [{"index": 0, "anchor": ANCHOR, "reason": reason, "detail": detail}],
        "unified_diff": "",
    }


def _patch_first_fsync(monkeypatch: pytest.MonkeyPatch, action: Callable[[], None]) -> None:
    """Run ``action`` once, on the first fsync (the temp file's), then fsync as usual."""
    real_fsync = os.fsync
    calls: list[int] = []

    def spy(descriptor: int) -> None:
        if not calls:
            action()
        calls.append(descriptor)
        real_fsync(descriptor)

    monkeypatch.setattr(os, "fsync", spy)


def _symlinked_log(log_path: Path) -> Path:
    """Put TRACER_LOG in store/real.md and make the profile's log_path a symlink to it."""
    real = log_path.parent / "store" / "real.md"
    real.parent.mkdir()
    real.write_bytes(TRACER_LOG)
    log_path.symlink_to(real)
    return real


def _append(path: Path) -> Callable[[], None]:
    def _run() -> None:
        with path.open("ab") as handle:
            handle.write(CONCURRENT_EDIT)

    return _run


def test_log_changed_after_read_is_a_stale_file_conflict(
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    valid_profile_path: Path,
    write_log: Callable[[bytes], Path],
    write_updates: Callable[[object], Path],
) -> None:
    log_path = write_log(TRACER_LOG)
    updates = write_updates(_document())
    listing_before = _listing(log_path.parent)
    _patch_first_fsync(monkeypatch, _append(log_path))
    code = _main(_write_argv(valid_profile_path, updates))
    assert code == 2
    assert json.loads(capsys.readouterr().out) == _conflict_payload("stale_file", STALE_DETAIL)
    assert log_path.read_bytes() == TRACER_LOG + CONCURRENT_EDIT
    assert _listing(log_path.parent) == listing_before


def test_stale_check_reads_the_resolved_target_through_a_symlink(
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    valid_profile_path: Path,
    valid_profile_dict: dict[str, object],
    write_updates: Callable[[object], Path],
) -> None:
    log_path = Path(str(valid_profile_dict["log_path"]))
    real = _symlinked_log(log_path)
    link_target = log_path.readlink()
    updates = write_updates(_document())
    _patch_first_fsync(monkeypatch, _append(real))
    code = _main(_write_argv(valid_profile_path, updates))
    assert code == 2
    assert json.loads(capsys.readouterr().out) == _conflict_payload("stale_file", STALE_DETAIL)
    assert real.read_bytes() == TRACER_LOG + CONCURRENT_EDIT
    assert log_path.is_symlink()
    assert log_path.readlink() == link_target


def test_hard_linked_log_is_refused(
    capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
    valid_profile_path: Path,
    write_log: Callable[[bytes], Path],
    write_updates: Callable[[object], Path],
) -> None:
    log_path = write_log(TRACER_LOG)
    second = tmp_path / "second-link.md"
    os.link(log_path, second)
    code = _main(_write_argv(valid_profile_path, write_updates(_document())))
    assert code == 2
    assert json.loads(capsys.readouterr().out) == _conflict_payload("hard_links", TWO_LINKS_DETAIL)
    assert log_path.read_bytes() == TRACER_LOG
    assert second.read_bytes() == TRACER_LOG
    assert log_path.stat().st_nlink == 2


def test_hard_link_added_during_temp_fsync_is_refused(
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    valid_profile_path: Path,
    write_log: Callable[[bytes], Path],
    write_updates: Callable[[object], Path],
) -> None:
    log_path = write_log(TRACER_LOG)
    updates = write_updates(_document())
    late = tmp_path / "late-link.md"
    listing_before = _listing(log_path.parent)
    _patch_first_fsync(monkeypatch, lambda: os.link(log_path, late))
    code = _main(_write_argv(valid_profile_path, updates))
    assert code == 2
    assert json.loads(capsys.readouterr().out) == _conflict_payload("hard_links", TWO_LINKS_DETAIL)
    assert log_path.read_bytes() == TRACER_LOG
    assert late.read_bytes() == TRACER_LOG
    assert _listing(log_path.parent) == sorted([*listing_before, late.name])


def test_directory_sync_failure_after_replace_is_reported_as_replaced(
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    valid_profile_path: Path,
    write_log: Callable[[bytes], Path],
    write_updates: Callable[[object], Path],
) -> None:
    log_path = write_log(TRACER_LOG)
    updates = write_updates(_document())
    real_fsync = os.fsync

    def failing_on_directory(descriptor: int) -> None:
        if stat.S_ISDIR(os.fstat(descriptor).st_mode):
            raise OSError(errno.EIO, INJECTED_REASON)
        real_fsync(descriptor)

    monkeypatch.setattr(os, "fsync", failing_on_directory)
    code = _main(_write_argv(valid_profile_path, updates))
    captured = capsys.readouterr()
    assert captured.err == (
        f"incedental: log {log_path}: replaced, but syncing its directory failed: "
        f"{INJECTED_REASON}\n"
    )
    assert code == 1
    assert captured.out != ""
    payload = json.loads(captured.out)
    assert {key: payload[key] for key in ("dry_run", "applied_count", "conflicts")} == {
        "dry_run": False,
        "applied_count": 1,
        "conflicts": [],
    }
    assert "+- **Status:** closed\n" in payload["unified_diff"]
    assert log_path.read_bytes() == NEW_LOG


def test_unmodified_log_is_replaced(
    monkeypatch: pytest.MonkeyPatch,
    valid_profile_path: Path,
    write_log: Callable[[bytes], Path],
    write_updates: Callable[[object], Path],
) -> None:
    log_path = write_log(TRACER_LOG)
    updates = write_updates(_document())
    real_fsync = os.fsync
    calls: list[int] = []

    def counting(descriptor: int) -> None:
        calls.append(descriptor)
        real_fsync(descriptor)

    monkeypatch.setattr(os, "fsync", counting)
    code = _main(_write_argv(valid_profile_path, updates))
    assert code == 0
    assert log_path.read_bytes() == NEW_LOG
    assert len(calls) >= MIN_FSYNC_CALLS


def test_single_link_log_is_written(
    valid_profile_path: Path,
    write_log: Callable[[bytes], Path],
    write_updates: Callable[[object], Path],
) -> None:
    log_path = write_log(TRACER_LOG)
    assert log_path.stat().st_nlink == 1
    code = _main(_write_argv(valid_profile_path, write_updates(_document())))
    assert code == 0
    assert log_path.read_bytes() == NEW_LOG
