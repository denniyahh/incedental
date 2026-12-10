"""Positive and negative controls for local PII screening."""

import pytest

from incedental.pii import ScanError, ScanSubject, scan_input, scan_strings


def test_pii_plain_home_path_is_blocked() -> None:
    result = scan_input(b"/var/home/private-user/project", ".md", ())
    assert [finding.rule_id for finding in result.findings] == ["builtin:unix-home"]


def test_pii_decodes_escaped_fork_body() -> None:
    raw = rb'{"fork_body":"\u002fvar\u002fhome\u002fprivate-user\u002fproject"}'
    result = scan_input(raw, ".json", ())
    assert [finding.rule_id for finding in result.findings] == ["builtin:unix-home"]


@pytest.mark.parametrize("text", ["~/project", "/var/home/<REDACTED>/project", ""])
def test_pii_plain_redacted_draft_passes(text: str) -> None:
    assert scan_strings((ScanSubject("text", text),), ()) == ()


def test_pii_profile_flags_follow_regex_semantics() -> None:
    subject = ScanSubject("text", "internal-token")
    assert scan_strings((subject,), ("INTERNAL-TOKEN",)) == ()
    assert [finding.rule_id for finding in scan_strings((subject,), ("(?i)INTERNAL-TOKEN",))] == [
        "profile:0"
    ]


def test_pii_empty_matching_profile_rule_is_rejected() -> None:
    with pytest.raises(ScanError, match="profile pattern 0 is unsafe") as error:
        scan_strings((ScanSubject("text", "clean"),), ("example-private|",))
    assert error.value.invalid_input
    assert "example-private" not in str(error.value)
