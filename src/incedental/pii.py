"""Check local drafts for sensitive paths and credentials."""

import hashlib
import re
from collections.abc import Iterable, Sequence
from dataclasses import asdict, dataclass

MAX_PII_BYTES = 16 * 1024 * 1024
MAX_FINDINGS = 1000
REDACTED = "<REDACTED>"

_BUILTIN_RULES = (
    (
        "builtin:unix-home",
        re.compile(r"/(?:var/)?home/(?!REDACTED(?:/|$))[^\s/<>\x22']+", re.IGNORECASE),
    ),
)


@dataclass(frozen=True, slots=True)
class ScanSubject:
    """Content to scan together with a caller-supplied opaque location."""

    location: str
    text: str


@dataclass(frozen=True, slots=True)
class Finding:
    """A matching rule and position with a constant redaction marker."""

    rule_id: str
    pattern_source: str
    location: str
    line: int
    col: int
    redacted_snippet: str = REDACTED


@dataclass(frozen=True, slots=True)
class PiiResult:
    """A completed scan of one local document."""

    target: str
    findings: tuple[Finding, ...]


class ScanError(Exception):
    """The scanner could not produce a complete result."""

    def __init__(self, message: str, *, invalid_input: bool = False) -> None:
        super().__init__(message)
        self.invalid_input = invalid_input


def _compile_rules(profile_patterns: Sequence[str]) -> tuple[tuple[str, re.Pattern[str]], ...]:
    rules = list(_BUILTIN_RULES)
    for index, raw in enumerate(profile_patterns):
        try:
            pattern = re.compile(raw)
            if pattern.search("") is not None:
                raise ValueError
        except (ValueError, re.error, OverflowError, RecursionError) as error:
            raise ScanError(f"profile pattern {index} is unsafe", invalid_input=True) from error
        rules.append((f"profile:{index}", pattern))
    return tuple(rules)


def _subject_findings(
    subject: ScanSubject, rules: tuple[tuple[str, re.Pattern[str]], ...], limit: int
) -> list[Finding]:
    offsets: list[tuple[int, int, str]] = []
    for order, (rule_id, pattern) in enumerate(rules):
        for match in pattern.finditer(subject.text):
            if len(offsets) == limit:
                raise ScanError("finding limit exceeded")
            offsets.append((match.start(), order, rule_id))
    offsets.sort()
    findings: list[Finding] = []
    previous = 0
    line = 1
    line_start = 0
    for offset, _, rule_id in offsets:
        newlines = subject.text.count("\n", previous, offset)
        if newlines:
            line += newlines
            line_start = subject.text.rfind("\n", previous, offset) + 1
        pattern_source = "profile" if rule_id.startswith("profile:") else "builtin"
        findings.append(
            Finding(rule_id, pattern_source, subject.location, line, offset - line_start + 1)
        )
        previous = offset
    return findings


def scan_strings(
    subjects: Iterable[ScanSubject], profile_patterns: Sequence[str]
) -> tuple[Finding, ...]:
    """Scan logical outbound strings in input order, or raise on an incomplete scan."""
    rules = _compile_rules(profile_patterns)
    findings: list[Finding] = []
    try:
        for subject in subjects:
            findings.extend(_subject_findings(subject, rules, MAX_FINDINGS - len(findings)))
    except (RuntimeError, ValueError, OverflowError, OSError, re.error) as error:
        raise ScanError("scanner could not complete") from error
    return tuple(findings)


def scan_input(raw: bytes, suffix: str, profile_patterns: Sequence[str]) -> PiiResult:
    """Decode and scan a local draft before constructing a serializable verdict."""
    if len(raw) > MAX_PII_BYTES:
        raise ScanError("input exceeds the size limit", invalid_input=True)
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as error:
        raise ScanError("input is not valid UTF-8", invalid_input=True) from error
    findings = scan_strings((ScanSubject("text", text),), profile_patterns)
    return PiiResult(f"sha256:{hashlib.sha256(raw).hexdigest()}", findings)


def pii_output(result: PiiResult) -> dict[str, object]:
    """Serialize only safe verdict and finding metadata."""
    return {
        "schema_version": 1,
        "target": result.target,
        "passed": not result.findings,
        "finding_count": len(result.findings),
        "findings": [asdict(finding) for finding in result.findings],
    }
