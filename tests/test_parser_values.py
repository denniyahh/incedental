"""Version shapes, inline URLs and upstream issue refs extracted from each entry (D-22, D-23)."""

from incedental.config import Profile
from incedental.models import IncidentEntry
from incedental.parser import parse_log

HEADING = b"## 2026-01-02 x"
PACKAGE = "@example-org/tool"
REPO_ISSUE_URL = "https://github.com/example-org/example-repo/issues"
DELTA_VERSION_RAW = "@example-org/tool unknown (phase 4.1 closed 2026-01-01)"
NESTED_JSON_DEPTH = 200_000
SAMPLE_ALPHA = 0
SAMPLE_BETA = 1
SAMPLE_GAMMA = 2
SAMPLE_DELTA = 3
SAMPLE_EPSILON = 4
SAMPLE_ETA = 6


def _log(*lines: bytes) -> bytes:
    return b"\n".join(lines) + b"\n"


def _entry(profile: Profile, *lines: bytes, heading: bytes = HEADING) -> IncidentEntry:
    return parse_log(_log(heading, *lines), profile).entries[0]


def _version_pair(entry: IncidentEntry) -> tuple[str | None, str | None]:
    return entry.version_package, entry.version_norm


def _version_entry(profile: Profile, value: bytes) -> IncidentEntry:
    return _entry(profile, b"- **Version:** " + value)


def _refs(profile: Profile, *lines: bytes) -> tuple[int, ...]:
    return _entry(profile, *lines).upstream_refs


def test_json_version_gives_package_and_norm(sample_log: bytes, loaded_profile: Profile) -> None:
    entry = parse_log(sample_log, loaded_profile).entries[SAMPLE_ALPHA]
    assert _version_pair(entry) == (PACKAGE, "1.23.0")


def test_plain_package_version(sample_log: bytes, loaded_profile: Profile) -> None:
    entry = parse_log(sample_log, loaded_profile).entries[SAMPLE_BETA]
    assert _version_pair(entry) == (PACKAGE, "1.22.0")


def test_backtick_wrapped_json_version(sample_log: bytes, loaded_profile: Profile) -> None:
    entry = parse_log(sample_log, loaded_profile).entries[SAMPLE_GAMMA]
    assert _version_pair(entry) == (PACKAGE, "1.21.0")
    assert entry.version_raw is not None
    assert entry.version_raw.startswith("`")
    assert entry.version_raw.endswith("`")


def test_unknown_version_keeps_package(sample_log: bytes, loaded_profile: Profile) -> None:
    entry = parse_log(sample_log, loaded_profile).entries[SAMPLE_DELTA]
    assert _version_pair(entry) == (PACKAGE, None)
    assert entry.version_raw == DELTA_VERSION_RAW


def test_bare_unknown_version_has_no_package_or_norm(
    sample_log: bytes, loaded_profile: Profile
) -> None:
    entry = parse_log(sample_log, loaded_profile).entries[SAMPLE_EPSILON]
    assert entry.version_raw == "unknown"
    assert _version_pair(entry) == (None, None)


def test_bare_semver_version(loaded_profile: Profile) -> None:
    assert _version_pair(_version_entry(loaded_profile, b"2.0.1")) == (None, "2.0.1")


def test_package_found_mid_string(loaded_profile: Profile) -> None:
    entry = _version_entry(loaded_profile, b"source checkout @example-org/tool 1.20.3")
    assert _version_pair(entry) == (PACKAGE, "1.20.3")


def test_version_with_trailing_note(loaded_profile: Profile) -> None:
    entry = _version_entry(loaded_profile, b"@example-org/tool 1.19.0 (local patch)")
    assert entry.version_norm == "1.19.0"


def test_version_without_package_or_semver_is_null(loaded_profile: Profile) -> None:
    raw = "tool (installed ~/x, 2026-01-01)"
    entry = _version_entry(loaded_profile, raw.encode("utf-8"))
    assert entry.version_raw == raw
    assert _version_pair(entry) == (None, None)


def test_deeply_nested_json_version_is_not_a_traceback(loaded_profile: Profile) -> None:
    entry = _version_entry(loaded_profile, b'{"a":' * NESTED_JSON_DEPTH)
    assert _version_pair(entry) == (None, None)


def test_version_digits_over_nine_are_not_normalised(loaded_profile: Profile) -> None:
    assert _version_entry(loaded_profile, b"1234567890.0.0").version_norm is None


def test_empty_version_value_is_null(loaded_profile: Profile) -> None:
    entry = _entry(loaded_profile, b"- **Version:**")
    assert entry.version_raw == ""
    assert _version_pair(entry) == (None, None)


def test_backtick_only_version_value_is_null(loaded_profile: Profile) -> None:
    assert _version_pair(_version_entry(loaded_profile, b"``")) == (None, None)


def test_inline_urls_in_order_deduplicated_and_trimmed(
    sample_log: bytes, loaded_profile: Profile
) -> None:
    entry = parse_log(sample_log, loaded_profile).entries[SAMPLE_BETA]
    assert entry.inline_urls == (f"{REPO_ISSUE_URL}/12", "https://example.com/a")


def test_url_in_heading_is_included(loaded_profile: Profile) -> None:
    entry = _entry(loaded_profile, heading=b"## 2026-01-02 see https://example.com/h)")
    assert entry.inline_urls == ("https://example.com/h",)


def test_url_stops_before_backtick(loaded_profile: Profile) -> None:
    entry = _entry(loaded_profile, b"`https://example.com/x`")
    assert entry.inline_urls == ("https://example.com/x",)


def test_trailing_comma_period_and_paren_are_trimmed(loaded_profile: Profile) -> None:
    entry = _entry(
        loaded_profile, b"see https://example.com/a, https://example.com/b. (https://example.com/c)"
    )
    assert entry.inline_urls == (
        "https://example.com/a",
        "https://example.com/b",
        "https://example.com/c",
    )


def test_repeated_url_is_listed_once(loaded_profile: Profile) -> None:
    entry = _entry(
        loaded_profile, b"https://example.com/x", b"https://example.com/y", b"https://example.com/x"
    )
    assert entry.inline_urls == ("https://example.com/x", "https://example.com/y")


def test_upstream_ref_from_issue_url_with_comment_fragment(loaded_profile: Profile) -> None:
    line = f"{REPO_ISSUE_URL}/12#issuecomment-99".encode()
    assert _refs(loaded_profile, line) == (12,)


def test_upstream_ref_from_shorthand(sample_log: bytes, loaded_profile: Profile) -> None:
    assert parse_log(sample_log, loaded_profile).entries[SAMPLE_ETA].upstream_refs == (14,)


def test_refs_sorted_unique_across_forms(loaded_profile: Profile) -> None:
    refs = _refs(
        loaded_profile,
        b"example-org/example-repo#14",
        f"{REPO_ISSUE_URL}/3".encode(),
        b"example-org/example-repo#14",
    )
    assert refs == (3, 14)


def test_repo_match_ignores_case(loaded_profile: Profile) -> None:
    assert _refs(loaded_profile, b"Example-Org/Example-Repo#21") == (21,)


def test_pull_request_url_is_not_an_issue_ref(loaded_profile: Profile) -> None:
    line = b"https://github.com/example-org/example-repo/pull/5"
    assert _refs(loaded_profile, line) == ()


def test_other_repo_issue_is_not_a_ref(loaded_profile: Profile) -> None:
    refs = _refs(
        loaded_profile, b"other-org/example-repo#7", b"https://github.com/other/x/issues/8"
    )
    assert refs == ()


def test_shorthand_preceded_by_path_is_not_a_ref(loaded_profile: Profile) -> None:
    assert _refs(loaded_profile, b"fork/example-org/example-repo#9") == ()


def test_issue_number_over_nine_digits_is_not_a_ref(loaded_profile: Profile) -> None:
    assert _refs(loaded_profile, b"example-org/example-repo#1234567890") == ()


def test_issue_zero_is_not_a_ref(loaded_profile: Profile) -> None:
    refs = _refs(loaded_profile, b"example-org/example-repo#0", f"{REPO_ISSUE_URL}/0".encode())
    assert refs == ()


def test_issue_number_followed_by_letters_is_not_a_ref(loaded_profile: Profile) -> None:
    refs = _refs(
        loaded_profile, b"example-org/example-repo#12foo", f"{REPO_ISSUE_URL}/12abc".encode()
    )
    assert refs == ()
