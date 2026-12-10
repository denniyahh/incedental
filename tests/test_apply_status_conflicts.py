"""apply-status conflict codes: every reason an update cannot apply, listed in a fixed order."""

import json
from collections.abc import Callable
from pathlib import Path

import pytest

from incedental.cli import main
from incedental.config import Profile
from incedental.models import Conflict, ConflictReason, StatusUpdate
from incedental.parser import parse_log, plan_status_updates

CONFLICT_EXIT = 2
HEADING = b"## 2026-01-15 example tool drops a field\n"
TRACER_LOG = b"# Incidents\n\n" + HEADING + b"- **Status:** open\n"
NO_STATUS_LOG = b"# Incidents\n\n" + HEADING + b"- **Version:** 1.0.0\n"
MULTILINE_STATUS_LOG = b"# Incidents\n\n" + HEADING + b"- **Status:** open (see\n  below)\n"
TWO_ENTRY_LOG = TRACER_LOG + b"\n## 2026-01-16 second tool loses a key\n- **Status:** open\n"
ANCHOR = "2026-01-15:6f6e4041"
SECOND_ANCHOR = "2026-01-16:fb0e9137"
UNKNOWN_ANCHOR = "2026-01-15:00000000"
NO_STATUS_LINE_DETAIL = "entry has no Status line"
MULTILINE_STATUS_DETAIL = "current status spans more than one line"
DUPLICATE_ANCHOR_DETAIL = "anchor already updated by updates[0]"
INVALID_NEW_STATUS_DETAIL = "new_status must be non-empty, on one line and encodable as UTF-8"
UNKNOWN_ANCHOR_DETAIL = "no entry has this anchor"
LINE_SEPARATOR = chr(0x2028)
NEXT_LINE = chr(0x85)
LONE_SURROGATE = chr(0xD800)

type Update = tuple[str, str, str]


def _document(*updates: Update) -> dict[str, object]:
    return {
        "schema_version": 1,
        "updates": [
            {"anchor": anchor, "expected_status_raw": expected, "new_status": new}
            for anchor, expected, new in updates
        ],
    }


def _run(
    profile: Path, updates: Path, capsys: pytest.CaptureFixture[str]
) -> tuple[int, dict[str, object]]:
    code = main(["--config", str(profile), "apply-status", "--updates", str(updates)])
    payload = json.loads(capsys.readouterr().out)
    assert isinstance(payload, dict)
    return code, payload


def _conflict(index: int, reason: str, detail: str) -> dict[str, object]:
    return {"index": index, "anchor": ANCHOR, "reason": reason, "detail": detail}


def _assert_single_conflict(
    log: bytes,
    update: Update,
    expected: dict[str, object],
    profile: Path,
    write_log: Callable[[bytes], Path],
    write_updates: Callable[[object], Path],
    capsys: pytest.CaptureFixture[str],
) -> None:
    log_path = write_log(log)
    code, payload = _run(profile, write_updates(_document(update)), capsys)
    assert code == CONFLICT_EXIT
    assert payload["conflicts"] == [expected]
    assert payload["applied_count"] == 0
    assert payload["unified_diff"] == ""
    assert log_path.read_bytes() == log


def _assert_invalid_new_status(
    new_status: str,
    profile: Path,
    write_log: Callable[[bytes], Path],
    write_updates: Callable[[object], Path],
    capsys: pytest.CaptureFixture[str],
) -> None:
    _assert_single_conflict(
        TRACER_LOG,
        (ANCHOR, "open", new_status),
        _conflict(0, "invalid_new_status", INVALID_NEW_STATUS_DETAIL),
        profile,
        write_log,
        write_updates,
        capsys,
    )


def test_entry_without_status_line_is_a_no_status_line_conflict(
    valid_profile_path: Path,
    write_log: Callable[[bytes], Path],
    write_updates: Callable[[object], Path],
    capsys: pytest.CaptureFixture[str],
) -> None:
    _assert_single_conflict(
        NO_STATUS_LOG,
        (ANCHOR, "", "closed"),
        _conflict(0, "no_status_line", NO_STATUS_LINE_DETAIL),
        valid_profile_path,
        write_log,
        write_updates,
        capsys,
    )


def test_multi_line_current_status_is_a_multiline_status_conflict(
    valid_profile_path: Path,
    write_log: Callable[[bytes], Path],
    write_updates: Callable[[object], Path],
    capsys: pytest.CaptureFixture[str],
) -> None:
    _assert_single_conflict(
        MULTILINE_STATUS_LOG,
        (ANCHOR, "open (see\n  below)", "closed"),
        _conflict(0, "multiline_status", MULTILINE_STATUS_DETAIL),
        valid_profile_path,
        write_log,
        write_updates,
        capsys,
    )


def test_second_update_for_the_same_anchor_is_a_duplicate_anchor_conflict(
    valid_profile_path: Path,
    write_log: Callable[[bytes], Path],
    write_updates: Callable[[object], Path],
    capsys: pytest.CaptureFixture[str],
) -> None:
    log_path = write_log(TRACER_LOG)
    update = (ANCHOR, "open", "closed")
    code, payload = _run(valid_profile_path, write_updates(_document(update, update)), capsys)
    assert code == CONFLICT_EXIT
    assert payload["conflicts"] == [_conflict(1, "duplicate_anchor", DUPLICATE_ANCHOR_DETAIL)]
    assert log_path.read_bytes() == TRACER_LOG


def test_new_status_with_newline_is_invalid(
    valid_profile_path: Path,
    write_log: Callable[[bytes], Path],
    write_updates: Callable[[object], Path],
    capsys: pytest.CaptureFixture[str],
) -> None:
    _assert_invalid_new_status(
        "closed\nextra", valid_profile_path, write_log, write_updates, capsys
    )


def test_empty_new_status_is_invalid(
    valid_profile_path: Path,
    write_log: Callable[[bytes], Path],
    write_updates: Callable[[object], Path],
    capsys: pytest.CaptureFixture[str],
) -> None:
    _assert_invalid_new_status("", valid_profile_path, write_log, write_updates, capsys)


def test_whitespace_only_new_status_is_invalid(
    valid_profile_path: Path,
    write_log: Callable[[bytes], Path],
    write_updates: Callable[[object], Path],
    capsys: pytest.CaptureFixture[str],
) -> None:
    _assert_invalid_new_status("   ", valid_profile_path, write_log, write_updates, capsys)


def test_new_status_with_line_separator_is_invalid(
    valid_profile_path: Path,
    write_log: Callable[[bytes], Path],
    write_updates: Callable[[object], Path],
    capsys: pytest.CaptureFixture[str],
) -> None:
    _assert_invalid_new_status(
        f"a{LINE_SEPARATOR}b", valid_profile_path, write_log, write_updates, capsys
    )


def test_new_status_with_next_line_control_is_invalid(
    valid_profile_path: Path,
    write_log: Callable[[bytes], Path],
    write_updates: Callable[[object], Path],
    capsys: pytest.CaptureFixture[str],
) -> None:
    _assert_invalid_new_status(
        f"a{NEXT_LINE}", valid_profile_path, write_log, write_updates, capsys
    )


def test_lone_surrogate_new_status_from_library_caller_is_invalid(
    loaded_profile: Profile,
) -> None:
    # A library call: the CLI rejects the surrogate earlier, when it loads the updates file.
    result = parse_log(TRACER_LOG, loaded_profile)
    _, conflicts = plan_status_updates(result, [StatusUpdate(ANCHOR, "open", LONE_SURROGATE)])
    assert conflicts == (
        Conflict(0, ANCHOR, ConflictReason.INVALID_NEW_STATUS, INVALID_NEW_STATUS_DETAIL),
    )


def test_conflicts_are_listed_in_index_then_check_order(
    valid_profile_path: Path,
    write_log: Callable[[bytes], Path],
    write_updates: Callable[[object], Path],
    capsys: pytest.CaptureFixture[str],
) -> None:
    log_path = write_log(TRACER_LOG)
    updates = _document(
        (UNKNOWN_ANCHOR, "open", ""),
        (ANCHOR, "open", "closed"),
        (ANCHOR, "open", "x\ny"),
    )
    code, payload = _run(valid_profile_path, write_updates(updates), capsys)
    assert code == CONFLICT_EXIT
    conflicts = payload["conflicts"]
    assert isinstance(conflicts, list)
    assert [(item["index"], item["reason"]) for item in conflicts] == [
        (0, "invalid_new_status"),
        (0, "unknown_anchor"),
        (2, "duplicate_anchor"),
        (2, "invalid_new_status"),
    ]
    assert payload["applied_count"] == 0
    assert payload["unified_diff"] == ""
    assert log_path.read_bytes() == TRACER_LOG


def test_one_valid_and_one_unknown_anchor_apply_nothing(
    valid_profile_path: Path,
    write_log: Callable[[bytes], Path],
    write_updates: Callable[[object], Path],
    capsys: pytest.CaptureFixture[str],
) -> None:
    log_path = write_log(TRACER_LOG)
    updates = _document((ANCHOR, "open", "closed"), (UNKNOWN_ANCHOR, "open", "closed"))
    code, payload = _run(valid_profile_path, write_updates(updates), capsys)
    assert code == CONFLICT_EXIT
    assert payload["applied_count"] == 0
    assert payload["unified_diff"] == ""
    assert payload["conflicts"] == [
        {
            "index": 1,
            "anchor": UNKNOWN_ANCHOR,
            "reason": "unknown_anchor",
            "detail": UNKNOWN_ANCHOR_DETAIL,
        }
    ]
    assert log_path.read_bytes() == TRACER_LOG


def test_two_valid_updates_change_both_lines(
    valid_profile_path: Path,
    write_log: Callable[[bytes], Path],
    write_updates: Callable[[object], Path],
    capsys: pytest.CaptureFixture[str],
) -> None:
    log_path = write_log(TWO_ENTRY_LOG)
    updates = _document((ANCHOR, "open", "closed"), (SECOND_ANCHOR, "open", "closed"))
    code, payload = _run(valid_profile_path, write_updates(updates), capsys)
    assert code == 0
    assert payload["applied_count"] == 2
    diff = payload["unified_diff"]
    assert isinstance(diff, str)
    assert diff.count("+- **Status:** closed") == 2
    assert log_path.read_bytes() == TWO_ENTRY_LOG
