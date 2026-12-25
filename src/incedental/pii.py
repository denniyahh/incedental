"""Check local drafts for sensitive paths and credentials."""

import hashlib
import json
import re
from collections.abc import Iterable, Iterator, Sequence
from dataclasses import asdict, dataclass
from itertools import chain

MAX_PII_BYTES = 16 * 1024 * 1024
MAX_FINDINGS = 1000
REDACTED = "<REDACTED>"

_ENCODED_SEP = r"%(?:2f|5c)"
_URL_SEP = rf"(?:{_ENCODED_SEP}|[/\\])"
_PRIVATE_SEGMENT = r"""(?!REDACTED(?=$|[/\\\s])|~(?=$|[/\\\s]))[^\s/\\<>"']+"""
_URL_SEGMENT = (
    rf"(?!%3c|(?:REDACTED|~)(?=$|{_URL_SEP}|\s))"
    r"""(?:%(?!2f|5c|20|3c|3e)[0-9a-f]{2}|[^%\s/\\<>"'])+"""
)
_URL_ROOT = rf"(?:(?:var{_URL_SEP})?home|users|root)"
_URL_PATH = (
    rf"(?:{_ENCODED_SEP}{_URL_ROOT}{_URL_SEP}|[/\\]{_URL_ROOT}{_ENCODED_SEP}"
    rf"|[/\\]var{_ENCODED_SEP}home{_URL_SEP}){_URL_SEGMENT}"
)
_WINDOWS_SEP = r"(?:/|\\+)"
_UNIX_ROOT = r"(?:/(?:var/home|home|root)/|(?:(?<![A-Za-z]:)|(?<=\w[A-Za-z]:))/users/)"

_BUILTIN_RULES = (
    (
        "builtin:unix-home",
        re.compile(rf"{_UNIX_ROOT}{_PRIVATE_SEGMENT}", re.IGNORECASE),
    ),
    (
        "builtin:windows-home",
        re.compile(
            rf"(?<!\w)[A-Za-z]:{_WINDOWS_SEP}users{_WINDOWS_SEP}{_PRIVATE_SEGMENT}",
            re.IGNORECASE,
        ),
    ),
    (
        "builtin:dash-home",
        re.compile(
            r"(?<![\w-])-(?:(?:var-)?home-|users-|root-)(?!redacted(?:-|\b))[\w.-]+",
            re.IGNORECASE,
        ),
    ),
    (
        "builtin:url-home",
        re.compile(_URL_PATH, re.IGNORECASE),
    ),
    ("builtin:github-token", re.compile(r"\b(?:gh[pousr]_|github_pat_)[A-Za-z0-9_]{20,}\b")),
    ("builtin:api-token", re.compile(r"\bsk-[A-Za-z0-9_-]{20,}(?![\w-])")),
    ("builtin:aws-access-key", re.compile(r"\b(?:AKIA|ASIA)[A-Z0-9]{16}\b")),
    ("builtin:bearer-token", re.compile(r"\bBearer[ \t]+[A-Za-z0-9._~+/=-]{16,}", re.IGNORECASE)),
    ("builtin:private-key", re.compile(r"-----BEGIN (?:[A-Z0-9]+ )*PRIVATE KEY-----")),
)


class _Pairs(list[tuple[str, object]]):
    """JSON object members that preserve duplicate names and encounter order."""


def _json_subjects(text: str, *, strict: bool = True) -> Iterator[ScanSubject]:
    has_nonfinite_constant = False

    def mark_nonfinite_constant(_constant: str) -> None:
        # Let the parser decide whether the input is a complete document or prose.
        nonlocal has_nonfinite_constant
        has_nonfinite_constant = True

    try:
        document: object = json.loads(
            text, object_pairs_hook=_Pairs, parse_constant=mark_nonfinite_constant
        )
    except json.JSONDecodeError as error:
        if strict:
            raise ScanError("input is not valid JSON", invalid_input=True) from error
        yield ScanSubject("text", text)
        return
    except (ValueError, RecursionError) as error:
        raise ScanError("input is not valid JSON", invalid_input=True) from error
    if has_nonfinite_constant:
        raise ScanError("input is not valid JSON", invalid_input=True)
    stack: list[Iterator[object]] = [iter((document,))]
    ordinal = 0
    while stack:
        try:
            value = next(stack[-1])
        except StopIteration:
            stack.pop()
            continue
        if isinstance(value, _Pairs):
            stack.append(chain.from_iterable(value))
        elif isinstance(value, list):
            stack.append(iter(value))
        elif isinstance(value, str):
            if re.search(r"[\ud800-\udfff]", value):
                raise ScanError("input contains an invalid Unicode scalar", invalid_input=True)
            ordinal += 1
            yield ScanSubject(f"json:{ordinal}", value)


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
    if suffix.lower() == ".json":
        subjects = _json_subjects(text)
    elif text.lstrip().startswith(("{", "[", '"')):
        subjects = _json_subjects(text, strict=False)
    else:
        subjects = iter((ScanSubject("text", text),))
    findings = scan_strings(subjects, profile_patterns)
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


def patterns_digest(profile_patterns: Iterable[str]) -> str:
    """Return the order-independent fingerprint a repository policy pins screening to."""
    canonical = json.dumps(sorted(set(profile_patterns)), separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8", "surrogatepass")).hexdigest()
