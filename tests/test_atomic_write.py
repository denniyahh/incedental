"""apply-status --write: atomic same-directory replace that keeps symlink, mode and line endings."""

import errno
import json
import os
import stat
import tempfile
from collections.abc import Callable
from pathlib import Path

import pytest

from incedental.cli import main
from incedental.config import Profile
from incedental.parser import parse_log

TRACER_LOG = b"# Incidents\n\n## 2026-01-15 example tool drops a field\n- **Status:** open\n"
NEW_LOG = TRACER_LOG.replace(b"- **Status:** open\n", b"- **Status:** closed\n")
ANCHOR = "2026-01-15:6f6e4041"
UNKNOWN_ANCHOR = "2026-01-15:00000000"
DIFF = (
    "--- a/incidents.md\n"
    "+++ b/incidents.md\n"
    "@@ -1,4 +1,4 @@\n"
    " # Incidents\n"
    " \n"
    " ## 2026-01-15 example tool drops a field\n"
    "-- **Status:** open\n"
    "+- **Status:** closed\n"
)
SETUID_MODE = 0o4640
SETUID_CLEARED_MODE = 0o640
FRESH_TEMP_MODE = 0o600
CRLF_OLD_STATUS_LINE = b"- **Status:** open (recurrence; seen 2026-01-02)\r\n"
CRLF_NEW_STATUS_LINE = b"- **Status:** closed (fixed)\r\n"
INJECTED_REASON = "injected failure"
CAS_MISMATCH_DETAIL = "current status differs from expected_status_raw"


def _update(
    anchor: str = ANCHOR, expected: str = "open", new_status: str = "closed"
) -> dict[str, str]:
    return {"anchor": anchor, "expected_status_raw": expected, "new_status": new_status}


def _document(*updates: dict[str, str]) -> dict[str, object]:
    return {"schema_version": 1, "updates": list(updates)}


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


def _symlinked_log(log_path: Path) -> Path:
    """Put TRACER_LOG in store/real.md and make the profile's log_path a symlink to it."""
    real = log_path.parent / "store" / "real.md"
    real.parent.mkdir()
    real.write_bytes(TRACER_LOG)
    log_path.symlink_to(real)
    return real


def test_write_replaces_status_line_and_reports_not_dry_run(
    capsys: pytest.CaptureFixture[str],
    valid_profile_path: Path,
    write_log: Callable[[bytes], Path],
    write_updates: Callable[[object], Path],
) -> None:
    log_path = write_log(TRACER_LOG)
    code = _main(_write_argv(valid_profile_path, write_updates(_document(_update()))))
    assert code == 0
    assert json.loads(capsys.readouterr().out) == {
        "schema_version": 1,
        "dry_run": False,
        "applied_count": 1,
        "conflicts": [],
        "unified_diff": DIFF,
    }
    assert log_path.read_bytes() == NEW_LOG


def test_write_keeps_symlink_and_updates_real_file(
    valid_profile_path: Path,
    valid_profile_dict: dict[str, object],
    write_updates: Callable[[object], Path],
) -> None:
    log_path = Path(str(valid_profile_dict["log_path"]))
    real = _symlinked_log(log_path)
    link_target = log_path.readlink()
    code = _main(_write_argv(valid_profile_path, write_updates(_document(_update()))))
    assert code == 0
    assert log_path.is_symlink()
    assert log_path.readlink() == link_target
    assert real.read_bytes() == NEW_LOG


def test_write_keeps_mode_with_setuid_bit(
    valid_profile_path: Path,
    write_log: Callable[[bytes], Path],
    write_updates: Callable[[object], Path],
) -> None:
    log_path = write_log(TRACER_LOG)
    log_path.chmod(SETUID_MODE)
    code = _main(_write_argv(valid_profile_path, write_updates(_document(_update()))))
    assert code == 0
    assert log_path.read_bytes() == NEW_LOG
    assert stat.S_IMODE(log_path.stat().st_mode) == SETUID_MODE


def test_write_keeps_crlf_and_untouched_bytes(
    sample_log: bytes,
    loaded_profile: Profile,
    valid_profile_path: Path,
    write_log: Callable[[bytes], Path],
    write_updates: Callable[[object], Path],
) -> None:
    crlf_log = sample_log.replace(b"\n", b"\r\n")
    assert crlf_log.count(CRLF_OLD_STATUS_LINE) == 1
    log_path = write_log(crlf_log)
    anchor = parse_log(crlf_log, loaded_profile).entries[0].anchor
    update = _update(anchor, "open (recurrence; seen 2026-01-02)", "closed (fixed)")
    code = _main(_write_argv(valid_profile_path, write_updates(_document(update))))
    assert code == 0
    assert log_path.read_bytes() == crlf_log.replace(CRLF_OLD_STATUS_LINE, CRLF_NEW_STATUS_LINE)


def test_temp_file_is_created_in_the_target_directory(
    monkeypatch: pytest.MonkeyPatch,
    valid_profile_path: Path,
    valid_profile_dict: dict[str, object],
    write_updates: Callable[[object], Path],
) -> None:
    real = _symlinked_log(Path(str(valid_profile_dict["log_path"])))
    updates = write_updates(_document(_update()))
    recorded: list[Path] = []
    real_mkstemp = tempfile.mkstemp

    def spy(*args: object, **kwargs: object) -> tuple[int, str]:
        recorded.append(Path(str(kwargs["dir"])))
        return real_mkstemp(*args, **kwargs)  # type: ignore[call-overload,no-any-return]

    monkeypatch.setattr(tempfile, "mkstemp", spy)
    code = _main(_write_argv(valid_profile_path, updates))
    assert code == 0
    assert recorded == [real.resolve().parent]


def test_failed_replace_leaves_original_and_no_temp(
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    valid_profile_path: Path,
    write_log: Callable[[bytes], Path],
    write_updates: Callable[[object], Path],
) -> None:
    log_path = write_log(TRACER_LOG)
    updates = write_updates(_document(_update()))
    listing_before = _listing(log_path.parent)

    def failing_replace(*_args: object, **_kwargs: object) -> None:
        raise OSError(errno.EIO, INJECTED_REASON)

    monkeypatch.setattr(os, "replace", failing_replace)
    code = _main(_write_argv(valid_profile_path, updates))
    captured = capsys.readouterr()
    assert captured.err == f"incedental: log {log_path}: cannot write: {INJECTED_REASON}\n"
    assert code == 1
    assert captured.out == ""
    assert log_path.read_bytes() == TRACER_LOG
    assert _listing(log_path.parent) == listing_before


def test_successful_write_leaves_no_temp_file(
    valid_profile_path: Path,
    write_log: Callable[[bytes], Path],
    write_updates: Callable[[object], Path],
) -> None:
    log_path = write_log(TRACER_LOG)
    updates = write_updates(_document(_update()))
    listing_before = _listing(log_path.parent)
    code = _main(_write_argv(valid_profile_path, updates))
    assert code == 0
    assert _listing(log_path.parent) == listing_before


def test_conflict_with_write_changes_nothing(
    capsys: pytest.CaptureFixture[str],
    valid_profile_path: Path,
    write_log: Callable[[bytes], Path],
    write_updates: Callable[[object], Path],
) -> None:
    log_path = write_log(TRACER_LOG)
    updates = write_updates(_document(_update(), _update(UNKNOWN_ANCHOR)))
    mtime_before = log_path.stat().st_mtime_ns
    code = _main(_write_argv(valid_profile_path, updates))
    assert code == 2
    payload = json.loads(capsys.readouterr().out)
    assert payload["dry_run"] is False
    assert payload["applied_count"] == 0
    assert log_path.read_bytes() == TRACER_LOG
    assert log_path.stat().st_mtime_ns == mtime_before


def test_write_with_no_byte_change_does_not_replace(
    capsys: pytest.CaptureFixture[str],
    valid_profile_path: Path,
    write_log: Callable[[bytes], Path],
    write_updates: Callable[[object], Path],
) -> None:
    log_path = write_log(TRACER_LOG)
    updates = write_updates(_document(_update(new_status="open")))
    inode_before = log_path.stat().st_ino
    code = _main(_write_argv(valid_profile_path, updates))
    assert code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["applied_count"] == 1
    assert payload["unified_diff"] == ""
    assert log_path.stat().st_ino == inode_before


def test_rerun_after_write_reports_cas_mismatch_and_changes_nothing(
    capsys: pytest.CaptureFixture[str],
    valid_profile_path: Path,
    write_log: Callable[[bytes], Path],
    write_updates: Callable[[object], Path],
) -> None:
    log_path = write_log(TRACER_LOG)
    argv = _write_argv(valid_profile_path, write_updates(_document(_update())))
    assert _main(argv) == 0
    capsys.readouterr()
    assert _main(argv) == 2
    assert json.loads(capsys.readouterr().out)["conflicts"] == [
        {"index": 0, "anchor": ANCHOR, "reason": "cas_mismatch", "detail": CAS_MISMATCH_DETAIL}
    ]
    assert log_path.read_bytes() == NEW_LOG


def test_raw_replace_onto_symlink_clobbers_it(tmp_path: Path) -> None:
    target = tmp_path / "target.md"
    target.write_bytes(TRACER_LOG)
    link = tmp_path / "link.md"
    link.symlink_to(target)
    temp = tmp_path / "temp.md"
    temp.write_bytes(NEW_LOG)
    temp.replace(link)
    assert link.is_symlink() is False
    assert target.read_bytes() == TRACER_LOG


def test_fresh_temp_file_mode_is_0o600(tmp_path: Path) -> None:
    descriptor, name = tempfile.mkstemp(dir=tmp_path)
    os.close(descriptor)
    mode = stat.S_IMODE(Path(name).stat().st_mode)
    assert mode == FRESH_TEMP_MODE
    assert mode != SETUID_MODE


@pytest.mark.skipif(
    os.geteuid() == 0,
    reason="root keeps setuid on write (CAP_FSETID), so write order cannot be observed",
)
def test_write_after_chmod_clears_setuid_on_this_host(tmp_path: Path) -> None:
    path = tmp_path / "setuid.md"
    path.write_bytes(TRACER_LOG)
    path.chmod(SETUID_MODE)
    with path.open("ab") as handle:
        handle.write(b"appended\n")
    assert stat.S_IMODE(path.stat().st_mode) == SETUID_CLEARED_MODE
