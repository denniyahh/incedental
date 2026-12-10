"""Entry boundaries: CommonMark fences, undated-heading and unclosed-fence errors, anchors."""

import subprocess
import sys
from collections.abc import Callable
from pathlib import Path

import pytest

from incedental.config import Profile
from incedental.parser import InputError, heading_hash, parse_log

PROCESS_TIMEOUT_SECONDS = 60
FENCE = b"```"
SAMPLE_ENTRY_COUNT = 7
SAMPLE_FIRST_HEADING_LINE = 11
GOLDEN_HEADING = "Caf" + chr(0xE9) + "  x "
GOLDEN_HASH = "a4eba87b"
NORMALISED_CAFE_ANCHOR = "2026-01-02:8cf553fb"
DUPLICATE_BASE_ANCHOR = "2026-01-02:" + heading_hash("2026-01-02 same")
UNDATED_LINE_1 = 'line 1: "## " heading has no leading YYYY-MM-DD date'
UNDATED_LINE_2 = 'line 2: "## " heading has no leading YYYY-MM-DD date'
UNDATED_LINE_3 = 'line 3: "## " heading has no leading YYYY-MM-DD date'
UNCLOSED_LINE_2 = "line 2: code fence opened here is never closed"
UNCLOSED_LINE_4 = "line 4: code fence opened here is never closed"


def _log(*lines: bytes) -> bytes:
    return b"\n".join(lines) + b"\n"


def _dates(data: bytes, profile: Profile) -> list[str]:
    return [entry.date for entry in parse_log(data, profile).entries]


def _problems(data: bytes, profile: Profile) -> tuple[str, ...]:
    with pytest.raises(InputError) as exc_info:
        parse_log(data, profile)
    return exc_info.value.problems


def test_heading_inside_backtick_fence_is_not_an_entry(loaded_profile: Profile) -> None:
    data = _log(FENCE, b"## 2026-01-01 inside", FENCE, b"## 2026-01-02 outside")
    assert _dates(data, loaded_profile) == ["2026-01-02"]


def test_tilde_line_does_not_close_backtick_fence(loaded_profile: Profile) -> None:
    data = _log(FENCE, b"~~~", b"## 2026-01-01 inside", FENCE)
    assert _dates(data, loaded_profile) == []


def test_shorter_closer_does_not_close_fence(loaded_profile: Profile) -> None:
    data = _log(b"````", FENCE, b"## 2026-01-01 inside", b"````")
    assert _dates(data, loaded_profile) == []


def test_status_bullet_inside_fence_is_not_the_status_line(loaded_profile: Profile) -> None:
    data = _log(b"## 2026-01-02 x", FENCE, b"- **Status:** fenced", FENCE, b"- **Status:** open")
    entry = parse_log(data, loaded_profile).entries[0]
    assert (entry.status_line, entry.status_raw) == (5, "open")


def test_sample_log_template_heading_is_not_an_entry(
    sample_log: bytes, loaded_profile: Profile
) -> None:
    entries = parse_log(sample_log, loaded_profile).entries
    assert len(entries) == SAMPLE_ENTRY_COUNT
    assert entries[0].heading_line == SAMPLE_FIRST_HEADING_LINE


def test_undated_heading_outside_fence_is_an_error(loaded_profile: Profile) -> None:
    data = _log(b"## 2026-01-02 x", b"## Notes")
    assert _problems(data, loaded_profile) == (UNDATED_LINE_2,)


def test_unclosed_fence_is_an_error_naming_its_opener(loaded_profile: Profile) -> None:
    data = _log(b"## 2026-01-02 x", FENCE + b"python", b"## 2026-01-03 y")
    assert _problems(data, loaded_profile) == (UNCLOSED_LINE_2,)


def test_all_entry_problems_are_reported_in_line_order(loaded_profile: Profile) -> None:
    data = _log(b"## Notes", b"## 2026-01-02 x", b"## Other", FENCE)
    assert _problems(data, loaded_profile) == (UNDATED_LINE_1, UNDATED_LINE_3, UNCLOSED_LINE_4)


def test_undated_heading_exits_2_in_real_process(
    write_log: Callable[[bytes], Path], valid_profile_path: Path
) -> None:
    log_path = write_log(_log(b"## 2026-01-02 x", b"## Notes"))
    result = subprocess.run(
        [sys.executable, "-m", "incedental", "--config", str(valid_profile_path), "parse"],
        capture_output=True,
        text=True,
        check=False,
        timeout=PROCESS_TIMEOUT_SECONDS,
    )
    assert result.returncode == 2
    assert result.stdout == ""
    assert result.stderr == f"incedental: log {log_path}: {UNDATED_LINE_2}\n"
    assert "Traceback" not in result.stderr


def test_unclosed_list_item_fence_is_an_error(loaded_profile: Profile) -> None:
    data = _log(b"## 2026-01-02 x", b"- " + FENCE, b"  code")
    assert _problems(data, loaded_profile) == (UNCLOSED_LINE_2,)


def test_date_running_into_digits_is_an_undated_heading(loaded_profile: Profile) -> None:
    data = _log(b"## 2026-01-02 x", b"## 2026-01-15999 y")
    assert _problems(data, loaded_profile) == (UNDATED_LINE_2,)


def test_impossible_calendar_date_is_an_undated_heading(loaded_profile: Profile) -> None:
    assert _problems(_log(b"## 2026-02-30 x"), loaded_profile) == (UNDATED_LINE_1,)


def test_duplicate_heading_gets_numbered_suffix(loaded_profile: Profile) -> None:
    data = _log(b"## 2026-01-02 same", b"## 2026-01-02 same", b"## 2026-01-02  same ")
    anchors = [entry.anchor for entry in parse_log(data, loaded_profile).entries]
    base = DUPLICATE_BASE_ANCHOR
    assert anchors == [base, base + "-2", base + "-3"]


def test_heading_after_longer_closer_is_an_entry(loaded_profile: Profile) -> None:
    data = _log(FENCE, b"``````", b"## 2026-01-02 x")
    assert _dates(data, loaded_profile) == ["2026-01-02"]


def test_info_string_with_backtick_does_not_open_fence(loaded_profile: Profile) -> None:
    data = _log(FENCE + b" a`b", b"## 2026-01-02 x")
    assert _dates(data, loaded_profile) == ["2026-01-02"]


def test_four_space_indented_backticks_do_not_open_fence(loaded_profile: Profile) -> None:
    data = _log(b"    " + FENCE, b"## 2026-01-02 x")
    assert _dates(data, loaded_profile) == ["2026-01-02"]


def test_undated_heading_inside_fence_is_allowed(loaded_profile: Profile) -> None:
    data = _log(FENCE, b"## Notes", FENCE, b"## 2026-01-02 x")
    assert _dates(data, loaded_profile) == ["2026-01-02"]


def test_anchor_hash_golden_vector() -> None:
    assert heading_hash(GOLDEN_HEADING) == GOLDEN_HASH


def test_nbsp_and_nfd_heading_give_same_anchor(loaded_profile: Profile) -> None:
    nfc = _log(("## 2026-01-02 Caf" + chr(0xE9) + "  x").encode())
    nfd = ("## 2026-01-02 Cafe" + chr(0x301) + chr(0xA0) + "x\r\n").encode()
    anchors = [parse_log(data, loaded_profile).entries[0].anchor for data in (nfc, nfd)]
    assert anchors == [NORMALISED_CAFE_ANCHOR, NORMALISED_CAFE_ANCHOR]


def test_different_heading_text_gives_different_anchor(loaded_profile: Profile) -> None:
    data = _log(b"## 2026-01-02 a", b"## 2026-01-02 b")
    first, second = parse_log(data, loaded_profile).entries
    assert first.anchor != second.anchor


def test_list_item_fence_closer_does_not_hide_next_heading(loaded_profile: Profile) -> None:
    data = _log(b"- " + FENCE, b"  code", b"  " + FENCE, b"", b"## 2026-01-02 x")
    assert _dates(data, loaded_profile) == ["2026-01-02"]


def test_list_item_fence_ends_with_its_list_item(loaded_profile: Profile) -> None:
    data = _log(b"## 2026-01-01 a", b"- " + FENCE, b"  code", b"## 2026-01-02 b")
    assert _dates(data, loaded_profile) == ["2026-01-01", "2026-01-02"]
