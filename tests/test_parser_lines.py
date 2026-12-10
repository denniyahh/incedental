"""Line model and losslessness: LF-only lines, endings kept, byte-exact span reassembly."""

import pytest

from incedental.config import Profile
from incedental.models import ParseResult, StatusKind
from incedental.parser import InputError, parse_log, split_lines

UTF8_BOM = b"\xef\xbb\xbf"
BOM_TRACER_LOG = b"## 2026-01-15 example tool drops a field\n- **Status:** open\n"
TRACER_ANCHOR = "2026-01-15:6f6e4041"
UNICODE_SEPARATOR_LINE = "a\u2028b\x0bc\x1cd\re\n".encode()
LONE_CR_LOG = b"## 2026-01-15 x\n- **Status:** open\r"
NON_UTF8_LOG = b"ok\n\xff\xfe"
MULTIBYTE_HEADING = "2026-01-15 caf\xe9 \u2014 x"
DROPPED_LINE = 18


def _reassemble(result: ParseResult, skip_line: int | None = None) -> bytes:
    lines = result.lines
    pieces = list(lines[: result.entries[0].heading_line - 1])
    for entry in result.entries:
        pieces.extend(lines[entry.heading_line - 1 : entry.end_line])
    if skip_line is not None:
        del pieces[skip_line - 1]
    return b"".join(pieces)


def test_split_keeps_crlf_and_lf_endings() -> None:
    assert split_lines(b"x\r\ny\n") == (b"x\r\n", b"y\n")


def test_split_keeps_last_line_without_newline() -> None:
    assert split_lines(b"x\r\ny") == (b"x\r\n", b"y")


def test_split_does_not_break_on_unicode_line_separators() -> None:
    assert split_lines(UNICODE_SEPARATOR_LINE) == (UNICODE_SEPARATOR_LINE,)


def test_empty_log_has_no_lines_and_no_entries(loaded_profile: Profile) -> None:
    result = parse_log(b"", loaded_profile)
    assert result.lines == ()
    assert result.entries == ()


def test_spans_reassemble_lf_sample_exactly(sample_log: bytes, loaded_profile: Profile) -> None:
    assert _reassemble(parse_log(sample_log, loaded_profile)) == sample_log


def test_spans_reassemble_crlf_sample_exactly(sample_log: bytes, loaded_profile: Profile) -> None:
    data = sample_log.replace(b"\n", b"\r\n")
    assert _reassemble(parse_log(data, loaded_profile)) == data


def test_spans_reassemble_log_without_final_newline(
    sample_log: bytes, loaded_profile: Profile
) -> None:
    data = sample_log.rstrip(b"\n")
    assert _reassemble(parse_log(data, loaded_profile)) == data


def test_spans_reassemble_bom_log_exactly(sample_log: bytes, loaded_profile: Profile) -> None:
    data = UTF8_BOM + sample_log
    assert _reassemble(parse_log(data, loaded_profile)) == data


def test_reassembly_without_one_line_differs(sample_log: bytes, loaded_profile: Profile) -> None:
    result = parse_log(sample_log, loaded_profile)
    assert _reassemble(result, skip_line=DROPPED_LINE) != sample_log


def test_bom_before_first_heading_is_found(loaded_profile: Profile) -> None:
    entries = parse_log(UTF8_BOM + BOM_TRACER_LOG, loaded_profile).entries
    assert len(entries) == 1
    assert entries[0].heading_line == 1
    assert entries[0].anchor == TRACER_ANCHOR


def test_crlf_log_gives_same_anchors_and_status_as_lf(
    sample_log: bytes, loaded_profile: Profile
) -> None:
    lf = parse_log(sample_log, loaded_profile).entries
    crlf = parse_log(sample_log.replace(b"\n", b"\r\n"), loaded_profile).entries
    assert [(e.anchor, e.status_raw) for e in crlf] == [(e.anchor, e.status_raw) for e in lf]


def test_lone_trailing_cr_stays_in_status_raw(loaded_profile: Profile) -> None:
    entry = parse_log(LONE_CR_LOG, loaded_profile).entries[0]
    assert entry.status_raw == "open\r"
    assert entry.status_kind is StatusKind.OPEN


def test_non_utf8_byte_offset_is_reported(loaded_profile: Profile) -> None:
    with pytest.raises(InputError) as exc_info:
        parse_log(NON_UTF8_LOG, loaded_profile)
    assert exc_info.value.problems == ("byte 3: not valid UTF-8",)


def test_multibyte_heading_parses(loaded_profile: Profile) -> None:
    data = f"## {MULTIBYTE_HEADING}\n".encode()
    entries = parse_log(data, loaded_profile).entries
    assert len(entries) == 1
    assert entries[0].heading == MULTIBYTE_HEADING
