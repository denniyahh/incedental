"""apply-status dry run: --updates in, CAS-checked plan, unified diff out, log untouched."""

import json
import os
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path

import pytest

from incedental import parser
from incedental.cli import main

RUN_TIMEOUT_SECONDS = 60
READ_ONLY_MODE = 0o444
TRACER_LOG = b"# Incidents\n\n## 2026-01-15 example tool drops a field\n- **Status:** open\n"
ANCHOR = "2026-01-15:6f6e4041"
UNKNOWN_ANCHOR = "2026-01-15:00000000"
NO_NEWLINE_MARKER = "\\ No newline at end of file"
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
DIFF_NO_FINAL_NEWLINE = (
    "--- a/incidents.md\n"
    "+++ b/incidents.md\n"
    "@@ -1,4 +1,4 @@\n"
    " # Incidents\n"
    " \n"
    " ## 2026-01-15 example tool drops a field\n"
    "-- **Status:** open\n"
    "\\ No newline at end of file\n"
    "+- **Status:** closed\n"
    "\\ No newline at end of file\n"
)
UNDATED_HEADING_LINE_1 = 'line 1: "## " heading has no leading YYYY-MM-DD date'


def _updates(anchor: str = ANCHOR, expected: str = "open") -> dict[str, object]:
    return {
        "schema_version": 1,
        "updates": [{"anchor": anchor, "expected_status_raw": expected, "new_status": "closed"}],
    }


def _run_apply(profile: Path, updates: Path | None) -> subprocess.CompletedProcess[str]:
    command = [sys.executable, "-m", "incedental", "--config", str(profile), "apply-status"]
    if updates is not None:
        command += ["--updates", str(updates)]
    return subprocess.run(
        command, capture_output=True, text=True, check=False, timeout=RUN_TIMEOUT_SECONDS
    )


def _payload(result: subprocess.CompletedProcess[str]) -> dict[str, object]:
    payload = json.loads(result.stdout)
    assert isinstance(payload, dict)
    return payload


def _conflict_payload(reason: str, detail: str) -> dict[str, object]:
    return {
        "schema_version": 1,
        "dry_run": True,
        "applied_count": 0,
        "conflicts": [{"index": 0, "anchor": ANCHOR, "reason": reason, "detail": detail}],
        "unified_diff": "",
    }


@pytest.mark.parametrize("room", [0, 2], ids=["oversize-replacement", "fits-exactly"])
def test_apply_status_cannot_write_a_log_exceeding_its_read_cap(
    valid_profile_path: Path,
    write_log: Callable[[bytes], Path],
    write_updates: Callable[[object], Path],
    monkeypatch: pytest.MonkeyPatch,
    room: int,
) -> None:
    log = write_log(TRACER_LOG)
    monkeypatch.setattr(parser, "MAX_LOG_BYTES", len(TRACER_LOG) + room)
    updates = write_updates(_updates())
    argv = [
        "--config",
        str(valid_profile_path),
        "apply-status",
        "--updates",
        str(updates),
        "--write",
    ]
    inode = log.stat().st_ino
    result = main(argv)
    if room == 0:
        assert result == 2
        assert log.read_bytes() == TRACER_LOG
        assert log.stat().st_ino == inode
    else:
        assert result == 0
        assert log.read_bytes() == TRACER_LOG.replace(b"open", b"closed", 1)


def test_dry_run_prints_diff_object_and_exits_0(
    valid_profile_path: Path,
    write_log: Callable[[bytes], Path],
    write_updates: Callable[[object], Path],
) -> None:
    write_log(TRACER_LOG)
    result = _run_apply(valid_profile_path, write_updates(_updates()))
    assert result.returncode == 0
    assert result.stderr == ""
    assert result.stdout.endswith("}\n")
    assert _payload(result) == {
        "schema_version": 1,
        "dry_run": True,
        "applied_count": 1,
        "conflicts": [],
        "unified_diff": DIFF,
    }


def test_dry_run_leaves_log_bytes_and_mtime_unchanged(
    tmp_path: Path,
    valid_profile_path: Path,
    write_log: Callable[[bytes], Path],
    write_updates: Callable[[object], Path],
) -> None:
    log_path = write_log(TRACER_LOG)
    updates = write_updates(_updates())
    mtime_before = log_path.stat().st_mtime_ns
    listing_before = sorted(tmp_path.iterdir())
    result = _run_apply(valid_profile_path, updates)
    assert result.returncode == 0
    assert log_path.read_bytes() == TRACER_LOG
    assert log_path.stat().st_mtime_ns == mtime_before
    assert sorted(tmp_path.iterdir()) == listing_before


@pytest.mark.skipif(os.geteuid() == 0, reason="root ignores file mode bits")
def test_dry_run_succeeds_on_read_only_log(
    valid_profile_path: Path,
    write_log: Callable[[bytes], Path],
    write_updates: Callable[[object], Path],
) -> None:
    log_path = write_log(TRACER_LOG)
    log_path.chmod(READ_ONLY_MODE)
    result = _run_apply(valid_profile_path, write_updates(_updates()))
    assert result.returncode == 0
    assert log_path.read_bytes() == TRACER_LOG


def test_dry_run_twice_gives_identical_stdout(
    valid_profile_path: Path,
    write_log: Callable[[bytes], Path],
    write_updates: Callable[[object], Path],
) -> None:
    log_path = write_log(TRACER_LOG)
    updates = write_updates(_updates())
    mtime_before = log_path.stat().st_mtime_ns
    first = _run_apply(valid_profile_path, updates)
    second = _run_apply(valid_profile_path, updates)
    assert first.returncode == 0
    assert second.returncode == 0
    assert first.stdout == second.stdout
    assert log_path.read_bytes() == TRACER_LOG
    assert log_path.stat().st_mtime_ns == mtime_before


def test_diff_marks_last_line_without_newline(
    valid_profile_path: Path,
    write_log: Callable[[bytes], Path],
    write_updates: Callable[[object], Path],
) -> None:
    write_log(TRACER_LOG.removesuffix(b"\n"))
    result = _run_apply(valid_profile_path, write_updates(_updates()))
    assert result.returncode == 0
    assert _payload(result)["unified_diff"] == DIFF_NO_FINAL_NEWLINE


def test_middle_line_target_has_no_no_newline_marker(
    valid_profile_path: Path,
    write_log: Callable[[bytes], Path],
    write_updates: Callable[[object], Path],
) -> None:
    write_log(TRACER_LOG + b"- **Version:** 1.0.0\n")
    result = _run_apply(valid_profile_path, write_updates(_updates()))
    assert result.returncode == 0
    diff = _payload(result)["unified_diff"]
    assert isinstance(diff, str)
    assert "+- **Status:** closed\n" in diff
    assert NO_NEWLINE_MARKER not in diff


def test_rewritten_line_keeps_crlf_ending_in_diff(
    valid_profile_path: Path,
    write_log: Callable[[bytes], Path],
    write_updates: Callable[[object], Path],
) -> None:
    write_log(TRACER_LOG.replace(b"\n", b"\r\n"))
    result = _run_apply(valid_profile_path, write_updates(_updates()))
    assert result.returncode == 0
    diff = _payload(result)["unified_diff"]
    assert isinstance(diff, str)
    assert "+- **Status:** closed\r\n" in diff


def test_cas_mismatch_by_one_trailing_space_is_a_conflict(
    valid_profile_path: Path,
    write_log: Callable[[bytes], Path],
    write_updates: Callable[[object], Path],
) -> None:
    log_path = write_log(TRACER_LOG)
    result = _run_apply(valid_profile_path, write_updates(_updates(expected="open ")))
    assert result.returncode == 2
    assert _payload(result) == _conflict_payload(
        "cas_mismatch", "current status differs from expected_status_raw"
    )
    assert log_path.read_bytes() == TRACER_LOG


def test_unknown_anchor_is_a_conflict(
    valid_profile_path: Path,
    write_log: Callable[[bytes], Path],
    write_updates: Callable[[object], Path],
) -> None:
    write_log(TRACER_LOG)
    result = _run_apply(valid_profile_path, write_updates(_updates(anchor=UNKNOWN_ANCHOR)))
    assert result.returncode == 2
    assert _payload(result)["conflicts"] == [
        {
            "index": 0,
            "anchor": UNKNOWN_ANCHOR,
            "reason": "unknown_anchor",
            "detail": "no entry has this anchor",
        }
    ]


def test_apply_status_requires_updates(
    valid_profile_path: Path, write_log: Callable[[bytes], Path]
) -> None:
    write_log(TRACER_LOG)
    result = _run_apply(valid_profile_path, None)
    assert result.returncode == 1
    assert "the following arguments are required: --updates" in result.stderr


def test_missing_updates_file_exits_1(
    tmp_path: Path, valid_profile_path: Path, write_log: Callable[[bytes], Path]
) -> None:
    write_log(TRACER_LOG)
    updates = tmp_path / "absent-updates.json"
    result = _run_apply(valid_profile_path, updates)
    assert result.returncode == 1
    assert result.stdout == ""
    assert result.stderr == (
        f"incedental: updates {updates}: cannot read: No such file or directory\n"
    )


def test_updates_path_with_nul_byte_exits_1(
    tmp_path: Path,
    valid_profile_path: Path,
    write_log: Callable[[bytes], Path],
    capsys: pytest.CaptureFixture[str],
) -> None:
    # In-process: an OS argv cannot carry a NUL byte, so subprocess.run would refuse it.
    write_log(TRACER_LOG)
    argv = [
        "--config",
        str(valid_profile_path),
        "apply-status",
        "--updates",
        f"{tmp_path}/u\x00.json",
    ]
    assert main(argv) == 1
    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err == (
        f"incedental: updates {tmp_path}/u\\x00.json: "
        "cannot read: open: embedded null character in path\n"
    )


def test_log_parse_error_in_apply_status_exits_2(
    valid_profile_path: Path,
    write_log: Callable[[bytes], Path],
    write_updates: Callable[[object], Path],
) -> None:
    log_path = write_log(b"## Notes\n" + TRACER_LOG)
    result = _run_apply(valid_profile_path, write_updates(_updates()))
    assert result.returncode == 2
    assert result.stdout == ""
    assert result.stderr == f"incedental: log {log_path}: {UNDATED_HEADING_LINE_1}\n"
    assert "Traceback" not in result.stderr
