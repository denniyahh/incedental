"""Labelled fields: continuation lines, extra_fields, multi-line Status and duplicate labels."""

import subprocess
import sys
from collections.abc import Callable
from pathlib import Path

import pytest

from incedental.config import Profile, ProfileError, load_profile
from incedental.models import FieldRole, StatusKind
from incedental.parser import InputError, heading_hash, parse_log

PROCESS_TIMEOUT_SECONDS = 60
FENCE = b"```"
HEADING = b"## 2026-01-02 x"
ANCHOR = "2026-01-02:" + heading_hash("2026-01-02 x")
DUPLICATE_STATUS_PROBLEM = f'line 3: duplicate field "Status" in entry {ANCHOR} (first at line 2)'
NEAR_MISS_STATUS_PROBLEM = (
    'line 2: bullet looks like field "Status" but is not in "- **Status:** value" form'
)
SHARED_STATUS_PROBLEM = 'fields: roles status, summary share the label "Status"'
FENCED_STATUS_LINE = 6
SAMPLE_STATUS_KINDS = [
    StatusKind.OPEN,
    StatusKind.UPSTREAMED,
    StatusKind.TRIAGED,
    StatusKind.MISSING,
    StatusKind.BYPASSED,
    StatusKind.WONT_FIX,
    StatusKind.CLOSED,
]
SAMPLE_NESTED_EVIDENCE = (
    "the diff shows the key removed\n"
    "  - first nested point, see https://example.com/a.\n"
    "  - second nested point"
)
SAMPLE_UPSTREAMED_STATUS = (
    "upstreamed (https://github.com/example-org/example-repo/issues/12) \u2014 recurrence noted"
)
SHARED_LABEL_FIELDS: dict[str, str] = {
    "status": "Status",
    "version": "Version",
    "component": "Produced by",
    "artifact": "Artifact",
    "summary": "Status",
    "evidence": "Evidence",
    "recurrence": "Recurrence",
}
SHARED_LABEL_FIELDS_SUMMARY_FIRST: dict[str, str] = {
    "summary": "Status",
    "status": "Status",
    "version": "Version",
    "component": "Produced by",
    "artifact": "Artifact",
    "evidence": "Evidence",
    "recurrence": "Recurrence",
}
FIELDS_WITHOUT_EVIDENCE: dict[str, str] = {
    "status": "Status",
    "version": "Version",
    "component": "Produced by",
    "artifact": "Artifact",
    "summary": "What was wrong",
    "recurrence": "Recurrence",
}


def _log(*lines: bytes) -> bytes:
    return b"\n".join(lines) + b"\n"


def _evidence(profile: Profile, *lines: bytes) -> str | None:
    return parse_log(_log(HEADING, *lines), profile).entries[0].fields[FieldRole.EVIDENCE]


def _problems(data: bytes, profile: Profile) -> tuple[str, ...]:
    with pytest.raises(InputError) as exc_info:
        parse_log(data, profile)
    return exc_info.value.problems


def _profile_with_fields(
    valid_profile_dict: dict[str, object],
    write_profile: Callable[[object], Path],
    fields: dict[str, str],
) -> Profile:
    return load_profile(write_profile({**valid_profile_dict, "fields": fields}))


def test_mapped_fields_are_emitted_by_role(sample_log: bytes, loaded_profile: Profile) -> None:
    fields = parse_log(sample_log, loaded_profile).entries[0].fields
    assert (fields[FieldRole.COMPONENT], fields[FieldRole.SUMMARY], fields[FieldRole.ARTIFACT]) == (
        "alpha step",
        "the config key was renamed",
        None,
    )


def test_indented_continuation_and_nested_list_join_the_field(
    sample_log: bytes, loaded_profile: Profile
) -> None:
    fields = parse_log(sample_log, loaded_profile).entries[1].fields
    assert fields[FieldRole.EVIDENCE] == SAMPLE_NESTED_EVIDENCE


def test_blank_line_then_indented_line_continues_the_field(loaded_profile: Profile) -> None:
    assert _evidence(loaded_profile, b"- **Evidence:** a", b"", b"  b") == "a\n\n  b"


def test_blank_line_then_unindented_text_ends_the_field(loaded_profile: Profile) -> None:
    assert _evidence(loaded_profile, b"- **Evidence:** a", b"", b"prose") == "a"


def test_unindented_text_right_after_a_field_continues_it(loaded_profile: Profile) -> None:
    assert _evidence(loaded_profile, b"- **Evidence:** a", b"b") == "a\nb"


def test_next_top_level_bullet_ends_the_field(loaded_profile: Profile) -> None:
    assert _evidence(loaded_profile, b"- **Evidence:** a", b"- plain bullet", b"  c") == "a"


def test_multi_line_status_keeps_every_line(loaded_profile: Profile) -> None:
    data = _log(HEADING, b"- **Status:** open (see", b"  below)")
    entry = parse_log(data, loaded_profile).entries[0]
    assert (entry.status_raw, entry.status_kind) == ("open (see\n  below)", StatusKind.OPEN)


def test_unmapped_labelled_bullet_goes_to_extra_fields(
    sample_log: bytes, loaded_profile: Profile
) -> None:
    entry = parse_log(sample_log, loaded_profile).entries[3]
    assert dict(entry.extra_fields) == {"Notes": "no status recorded"}


def test_repeated_unmapped_label_values_are_joined(loaded_profile: Profile) -> None:
    data = _log(HEADING, b"- **Notes:** a", b"- **Notes:** b")
    entry = parse_log(data, loaded_profile).entries[0]
    assert dict(entry.extra_fields) == {"Notes": "a\nb"}


def test_label_of_unmapped_role_goes_to_extra_fields(
    valid_profile_dict: dict[str, object], write_profile: Callable[[object], Path]
) -> None:
    profile = _profile_with_fields(valid_profile_dict, write_profile, FIELDS_WITHOUT_EVIDENCE)
    entry = parse_log(_log(HEADING, b"- **Evidence:** x"), profile).entries[0]
    assert (entry.fields[FieldRole.EVIDENCE], dict(entry.extra_fields)) == (None, {"Evidence": "x"})


def test_duplicate_status_label_in_one_entry_is_an_error(loaded_profile: Profile) -> None:
    data = _log(HEADING, b"- **Status:** open", b"- **Status:** closed")
    assert _problems(data, loaded_profile) == (DUPLICATE_STATUS_PROBLEM,)


def test_duplicate_mapped_label_exits_2_in_real_process(
    write_log: Callable[[bytes], Path], valid_profile_path: Path
) -> None:
    log_path = write_log(_log(HEADING, b"- **Status:** open", b"- **Status:** closed"))
    result = subprocess.run(
        [sys.executable, "-m", "incedental", "--config", str(valid_profile_path), "parse"],
        capture_output=True,
        text=True,
        check=False,
        timeout=PROCESS_TIMEOUT_SECONDS,
    )
    assert result.returncode == 2
    assert result.stdout == ""
    assert result.stderr == f"incedental: log {log_path}: {DUPLICATE_STATUS_PROBLEM}\n"
    assert "Traceback" not in result.stderr


def _profile_problems(
    valid_profile_dict: dict[str, object],
    write_profile: Callable[[object], Path],
    fields: dict[str, str],
) -> tuple[str, ...]:
    with pytest.raises(ProfileError) as exc_info:
        _profile_with_fields(valid_profile_dict, write_profile, fields)
    return exc_info.value.problems


def test_label_shared_by_two_roles_is_a_profile_error(
    valid_profile_dict: dict[str, object], write_profile: Callable[[object], Path]
) -> None:
    problems = _profile_problems(valid_profile_dict, write_profile, SHARED_LABEL_FIELDS)
    assert problems == (SHARED_STATUS_PROBLEM,)


def test_shared_label_problem_ignores_profile_key_order(
    valid_profile_dict: dict[str, object], write_profile: Callable[[object], Path]
) -> None:
    problems = _profile_problems(
        valid_profile_dict, write_profile, SHARED_LABEL_FIELDS_SUMMARY_FIRST
    )
    assert problems == (SHARED_STATUS_PROBLEM,)


def test_shared_label_is_reported_against_the_profile_before_the_log_is_read(
    valid_profile_dict: dict[str, object], write_profile: Callable[[object], Path]
) -> None:
    profile = write_profile({**valid_profile_dict, "fields": SHARED_LABEL_FIELDS})
    result = subprocess.run(
        [sys.executable, "-m", "incedental", "--config", str(profile), "parse"],
        capture_output=True,
        text=True,
        check=False,
        timeout=PROCESS_TIMEOUT_SECONDS,
    )
    assert result.returncode == 2
    assert result.stdout == ""
    assert result.stderr == f"incedental: profile {profile}: {SHARED_STATUS_PROBLEM}\n"


def test_fenced_block_inside_a_field_belongs_to_it(loaded_profile: Profile) -> None:
    data = _log(
        HEADING, b"- **Evidence:** log:", FENCE, b"- **Status:** fake", FENCE, b"- **Status:** open"
    )
    entry = parse_log(data, loaded_profile).entries[0]
    expected = "log:\n```\n- **Status:** fake\n```"
    assert (entry.fields[FieldRole.EVIDENCE], entry.status_line, entry.status_raw) == (
        expected,
        FENCED_STATUS_LINE,
        "open",
    )


def test_status_kinds_of_sample_entries(sample_log: bytes, loaded_profile: Profile) -> None:
    entries = parse_log(sample_log, loaded_profile).entries
    assert [entry.status_kind for entry in entries] == SAMPLE_STATUS_KINDS


def test_unknown_status_token_is_other(loaded_profile: Profile) -> None:
    entry = parse_log(_log(HEADING, b"- **Status:** pending review"), loaded_profile).entries[0]
    assert entry.status_kind == StatusKind.OTHER


def test_status_token_is_case_insensitive(loaded_profile: Profile) -> None:
    entry = parse_log(_log(HEADING, b"- **Status:** Upstreamed (x)"), loaded_profile).entries[0]
    assert entry.status_kind == StatusKind.UPSTREAMED


def test_same_label_in_two_entries_is_allowed(loaded_profile: Profile) -> None:
    data = _log(HEADING, b"- **Status:** open", b"## 2026-01-03 y", b"- **Status:** closed")
    entries = parse_log(data, loaded_profile).entries
    assert [entry.status_raw for entry in entries] == ["open", "closed"]


def test_status_raw_keeps_trailing_note_verbatim(
    sample_log: bytes, loaded_profile: Profile
) -> None:
    entry = parse_log(sample_log, loaded_profile).entries[1]
    assert entry.status_raw == SAMPLE_UPSTREAMED_STATUS


@pytest.mark.parametrize(
    "bullet",
    [
        b"- **Status**: open",
        b"- **Status:**open",
        b"- **Status:**\topen",
        b"* **Status:** open",
    ],
)
def test_near_miss_of_a_profile_label_is_a_problem(bullet: bytes, loaded_profile: Profile) -> None:
    assert _problems(_log(HEADING, bullet), loaded_profile) == (NEAR_MISS_STATUS_PROBLEM,)


def test_near_miss_of_an_unmapped_label_is_not_a_problem(loaded_profile: Profile) -> None:
    entry = parse_log(_log(HEADING, b"- **Notes**: x"), loaded_profile).entries[0]
    assert dict(entry.extra_fields) == {}


@pytest.mark.parametrize("block_start", [b"### Notes", b"---", b"> quote"])
def test_unindented_block_start_right_after_a_field_ends_it(
    block_start: bytes, loaded_profile: Profile
) -> None:
    entry = parse_log(_log(HEADING, b"- **Status:** open", block_start), loaded_profile).entries[0]
    assert entry.status_raw == "open"
