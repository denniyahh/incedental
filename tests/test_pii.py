"""Positive and negative controls for local PII screening."""

import json
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

from incedental import pii
from incedental.cli import main
from incedental.pii import (
    MAX_PII_BYTES,
    ScanError,
    ScanSubject,
    pii_output,
    scan_input,
    scan_strings,
)


def test_pii_plain_home_path_is_blocked() -> None:
    result = scan_input(b"/var/home/private-user/project", ".md", ())
    assert [finding.rule_id for finding in result.findings] == ["builtin:unix-home"]


def test_pii_decodes_escaped_fork_body() -> None:
    raw = rb'{"fork_body":"\u002fvar\u002fhome\u002fprivate-user\u002fproject"}'
    result = scan_input(raw, ".json", ())
    assert [finding.rule_id for finding in result.findings] == ["builtin:unix-home"]


def test_pii_complete_json_verdict_is_filename_independent() -> None:
    payload = rb'{"title":"\u002fhome\u002fexample-user\u002fwork"}'
    redacted = rb'{"title":"\u002fhome\u002f<REDACTED>\u002fwork"}'
    expected = scan_input(payload, ".json", ())
    assert [finding.rule_id for finding in expected.findings] == ["builtin:unix-home"]
    assert scan_input(payload, ".md", ()) == expected
    assert not scan_input(redacted, ".md", ()).findings


def test_pii_non_json_draft_remains_raw_text() -> None:
    payload = b"[context] /home/example-user/work"
    assert [finding.location for finding in scan_input(payload, ".md", ()).findings] == ["text"]


@pytest.mark.parametrize("constant", ["NaN", "Infinity", "-Infinity"])
def test_pii_check_scans_prose_with_nonfinite_tokens(
    constant: str,
    valid_profile_path: Path,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    draft = tmp_path / "draft.md"
    args = ["--config", str(valid_profile_path), "pii-check", str(draft)]
    prose = f"[{constant}] is a value"
    draft.write_text(prose, encoding="utf-8")
    assert main(args) == 0
    result = capsys.readouterr()
    assert json.loads(result.out)["passed"] is True
    assert result.err == ""

    private_path = "/home/fixture-user/work"
    draft.write_text(f"{prose} in {private_path}", encoding="utf-8")
    assert main(args) == 2
    result = capsys.readouterr()
    scan = json.loads(result.out)
    assert scan["passed"] is False
    assert [(item["rule_id"], item["location"]) for item in scan["findings"]] == [
        ("builtin:unix-home", "text")
    ]
    assert result.err == ""
    assert "fixture-user" not in result.out


@pytest.mark.parametrize("constant", [b"NaN", b"Infinity", b"-Infinity"])
@pytest.mark.parametrize("suffix", [".md", ".json"])
def test_pii_rejects_complete_documents_with_nonfinite_tokens(constant: bytes, suffix: str) -> None:
    with pytest.raises(ScanError, match="input is not valid JSON") as error:
        scan_input(b"[" + constant + b"]", suffix, ())
    assert error.value.invalid_input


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


@pytest.mark.parametrize(
    ("rule", "hit", "clean"),
    [
        ("unix-home", "/home/private-user/project", "/home/<REDACTED>/project"),
        ("unix-home", "/var/home/private-user/project", "/var/home/<REDACTED>/project"),
        ("unix-home", "/Users/private-user/project", "/Users/<REDACTED>/project"),
        ("unix-home", "/root/private-project", "/root/<REDACTED>"),
        ("unix-home", "file:/home/example-user/work", "file:/home/<REDACTED>/work"),
        ("unix-home", "host:/root/example-project", "host:/root/<REDACTED>"),
        ("unix-home", "path:/Users/example-user/work", "path:/Users/<REDACTED>/work"),
        ("windows-home", r"C:\Users\private-user\work", r"C:\Users\<REDACTED>\work"),
        ("windows-home", "C:/Users/private-user/work", "C:/Users/<REDACTED>/work"),
        ("windows-home", r"C:\\Users\\example-user\\work", r"C:\\Users\\<REDACTED>\\work"),
        ("windows-home", r"note-C:\Users\example-user\work", r"note-C:\Users\<REDACTED>\work"),
        ("dash-home", "-var-home-private-user-work", "-var-home-REDACTED-work"),
        ("dash-home", "-Users-private-user-work", "-Users-REDACTED-work"),
        ("url-home", "%2fvar%2Fhome%2fprivate-user%2Fwork", "%2Fhome%2F%3CREDACTED%3E%2Fwork"),
        ("url-home", "%2Fhome%2F%61lice%2Fwork", "%2Fhome%2FREDACTED%2Fwork"),
        ("url-home", "C%3a%5cUsers%5cprivate-user%5cwork", "C%3A%5CUsers%5CREDACTED%5Cwork"),
        ("github-token", "ghp_" + "x" * 36, "demo" + "x" * 36),
        ("github-token", "github_pat_" + "x" * 24, "example_id_" + "x" * 24),
        ("api-token", "sk-" + "x" * 24, "id-" + "x" * 24),
        ("aws-access-key", "AKIA" + "Z" * 16, "DEMO" + "Z" * 16),
        ("bearer-token", "Bearer " + "x" * 24, "Example " + "x" * 24),
        ("private-key", "-----BEGIN " + "OPENSSH PRIVATE KEY-----", "-----BEGIN PUBLIC KEY-----"),
    ],
)
def test_pii_builtin_detector_pair(rule: str, hit: str, clean: str) -> None:
    hit_result = scan_input(hit.encode(), ".md", ())
    assert [finding.rule_id for finding in hit_result.findings] == [f"builtin:{rule}"]
    assert hit not in json.dumps(pii_output(hit_result))
    assert not scan_input(clean.encode(), ".md", ()).findings


@pytest.mark.parametrize("field", ["title", "upstream_body", "comment", "fork_title", "fork_body"])
def test_pii_screens_each_decoded_surface(field: str) -> None:
    key = json.dumps(field).encode()
    prefix = b'{"plan":[{' + key + b':"'
    hit = prefix + rb"\u002fhome\u002fprivate-user\u002fwork" + b'"}]}'
    clean = prefix + rb"\u002fhome\u002f<REDACTED>\u002fwork" + b'"}]}'
    result = scan_input(hit, ".JSON", ())
    assert [(finding.rule_id, finding.location) for finding in result.findings] == [
        ("builtin:unix-home", "json:3")
    ]
    assert "private-user" not in json.dumps(pii_output(result))
    assert not scan_input(clean, ".JSON", ()).findings


def test_pii_scans_both_duplicate_members_and_keys() -> None:
    raw = b'{"/home/private-key/work":"/home/private-first/work",'
    raw += b'"/home/private-key/work":"/home/private-second/work"}'
    result = scan_input(raw, ".json", ())
    assert [finding.location for finding in result.findings] == [
        "json:1",
        "json:2",
        "json:3",
        "json:4",
    ]
    assert "private-" not in json.dumps(pii_output(result))


def test_pii_next_to_each_other_and_order() -> None:
    subjects = (
        ScanSubject("text:1", "note\n/home/first /home/second"),
        ScanSubject("text:2", "/Users/third"),
    )
    rules = (r"/home/first",)
    findings = scan_strings(subjects, rules)
    assert [(item.location, item.line, item.col, item.rule_id) for item in findings] == [
        ("text:1", 2, 1, "builtin:unix-home"),
        ("text:1", 2, 1, "profile:0"),
        ("text:1", 2, 13, "builtin:unix-home"),
        ("text:2", 1, 1, "builtin:unix-home"),
    ]
    assert scan_strings(subjects, rules) == findings


def test_pii_independent_concurrent_checks() -> None:
    with ThreadPoolExecutor(max_workers=2) as executor:
        hit = executor.submit(scan_input, b"/home/private-user/work", ".md", ())
        clean = executor.submit(scan_input, b"~/work", ".md", ())
        assert hit.result().findings[0].rule_id == "builtin:unix-home"
        assert not clean.result().findings


def _broken_subject(_text: str) -> Iterator[ScanSubject]:
    yield ScanSubject("json:1", "clean")
    raise RuntimeError("private-traversal-value")


def test_pii_traversal_error_withholds_pass(monkeypatch: pytest.MonkeyPatch) -> None:
    with monkeypatch.context() as patch:
        patch.setattr(pii, "_json_subjects", _broken_subject)
        with pytest.raises(ScanError, match="scanner could not complete") as error:
            scan_input(b"{}", ".json", ())
        assert "private-traversal-value" not in str(error.value)
    assert not scan_input(b"{}", ".json", ()).findings


def test_pii_matcher_error_does_not_echo_payload(
    monkeypatch: pytest.MonkeyPatch,
    valid_profile_path: Path,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    def fail(*_args: object) -> None:
        raise RuntimeError("/home/private-user/work")

    draft = tmp_path / "draft.md"
    draft.write_text("clean", encoding="utf-8")
    args = ["--config", str(valid_profile_path), "pii-check", str(draft)]
    with monkeypatch.context() as patch:
        patch.setattr(pii, "_subject_findings", fail)
        assert main(args) == 1
        failed = capsys.readouterr()
        assert failed.out == ""
        assert failed.err == "incedental: pii-check: scanner could not complete\n"
    assert main(args) == 0
    assert json.loads(capsys.readouterr().out)["passed"] is True


def test_pii_interruption_withholds_pass(monkeypatch: pytest.MonkeyPatch) -> None:
    def interrupt(*_args: object) -> None:
        raise KeyboardInterrupt

    with monkeypatch.context() as patch:
        patch.setattr(pii, "_subject_findings", interrupt)
        with pytest.raises(KeyboardInterrupt):
            scan_input(b"clean", ".md", ())
    assert not scan_input(b"clean", ".md", ()).findings


@pytest.mark.parametrize("raw", [b"", b'{"private-user":', b"[NaN]", rb'"\ud800"'])
def test_pii_rejects_invalid_json_without_payload(raw: bytes) -> None:
    with pytest.raises(ScanError, match="input") as error:
        scan_input(raw, ".json", ())
    assert error.value.invalid_input
    assert "private-user" not in str(error.value)
    assert not scan_input(b"{}", ".json", ()).findings


def test_pii_input_size_boundary(monkeypatch: pytest.MonkeyPatch) -> None:
    assert MAX_PII_BYTES == 16 * 1024 * 1024
    monkeypatch.setattr(pii, "MAX_PII_BYTES", 4)
    assert not scan_input(b"abcd", ".md", ()).findings
    with pytest.raises(ScanError, match="input exceeds the size limit"):
        scan_input(b"abcde", ".md", ())


def test_pii_finding_count_boundary(monkeypatch: pytest.MonkeyPatch) -> None:
    assert pii.MAX_FINDINGS == 1000
    monkeypatch.setattr(pii, "MAX_FINDINGS", 2)
    assert len(scan_strings((ScanSubject("text", "/home/one /home/two"),), ())) == 2
    with pytest.raises(ScanError, match="finding limit exceeded"):
        scan_strings((ScanSubject("text", "/home/one /home/two /home/three"),), ())
