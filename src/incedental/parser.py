"""Lossless incident-log parser: LF-only byte lines, dated entries and their Status field."""

import hashlib
import re
import unicodedata
from pathlib import Path
from types import MappingProxyType

from incedental.config import Profile
from incedental.models import FieldRole, IncidentEntry, ParseResult, StatusKind

SCHEMA_VERSION = 1
ANCHOR_HASH_DIGITS = 8
HEADING_PREFIX = "## "
BYTE_ORDER_MARK = "\ufeff"
HEADING_PATTERN: re.Pattern[str] = re.compile(
    r"^## (?P<date>[0-9]{4}-[0-9]{2}-[0-9]{2})(?=[ \t]|$)"
)
FIELD_PATTERN: re.Pattern[str] = re.compile(r"- \*\*(?P<label>[^*]+?):\*\*(?: (?P<value>.*))?")
STATUS_TOKEN_PATTERN: re.Pattern[str] = re.compile(r"[^\s(]+")
EXTRACTED_ROLES: tuple[FieldRole, ...] = (
    FieldRole.COMPONENT,
    FieldRole.ARTIFACT,
    FieldRole.SUMMARY,
    FieldRole.EVIDENCE,
    FieldRole.RECURRENCE,
)
NAMED_STATUS_KINDS: frozenset[StatusKind] = frozenset(StatusKind) - {
    StatusKind.OTHER,
    StatusKind.MISSING,
}


class InputError(Exception):
    """The input was read but is not acceptable; each problem is one diagnostic line."""

    def __init__(self, problems: tuple[str, ...]) -> None:
        super().__init__("; ".join(problems))
        self.problems = problems


class InputReadError(Exception):
    """The input file could not be read at all."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


def read_input(path: Path) -> bytes:
    """Return the bytes at ``path``; any read failure becomes ``InputReadError``."""
    try:
        return path.read_bytes()
    except OSError as exc:
        raise InputReadError(exc.strerror or str(exc)) from exc
    except ValueError as exc:
        # The path holds a NUL byte.
        raise InputReadError(str(exc)) from exc


def split_lines(data: bytes) -> tuple[bytes, ...]:
    """Split on LF only, keeping each line's LF or CRLF ending; the last line may have none."""
    lines: list[bytes] = []
    start = 0
    while (end := data.find(b"\n", start)) != -1:
        lines.append(data[start : end + 1])
        start = end + 1
    if start < len(data):
        lines.append(data[start:])
    return tuple(lines)


def normalize_heading(text: str) -> str:
    """NFC-normalise and collapse every Unicode whitespace run to one space (D-18)."""
    return " ".join(unicodedata.normalize("NFC", text).split())


def heading_hash(text: str) -> str:
    """Return the first 8 hex digits of the SHA-256 of the normalised heading."""
    digest = hashlib.sha256(normalize_heading(text).encode("utf-8")).hexdigest()
    return digest[:ANCHOR_HASH_DIGITS]


def _line_text(line: bytes) -> str:
    """Decode one line and remove its CRLF or LF ending; a bare CR is text, not an ending."""
    text = line.decode("utf-8")
    if text.endswith("\r\n"):
        return text[:-2]
    return text.removesuffix("\n")


def _status_kind(status_raw: str | None) -> StatusKind:
    if status_raw is None:
        return StatusKind.MISSING
    match = STATUS_TOKEN_PATTERN.match(status_raw.lstrip())
    if match is None:
        return StatusKind.OTHER
    token = match.group().lower()
    return next((kind for kind in NAMED_STATUS_KINDS if kind.value == token), StatusKind.OTHER)


def _status_field(
    texts: list[str], start: int, end: int, label: str
) -> tuple[int | None, str | None]:
    """Return the 1-based line and raw value of the first Status field in lines start..end-1."""
    for index in range(start, end):
        match = FIELD_PATTERN.fullmatch(texts[index])
        if match is not None and match["label"] == label:
            return index + 1, match["value"] or ""
    return None, None


def _entry(
    texts: list[str], heading: re.Match[str], start: int, end: int, profile: Profile
) -> IncidentEntry:
    """Build the entry whose heading is at 0-based ``start`` and whose last line is ``end - 1``."""
    heading_text = texts[start].removeprefix(HEADING_PREFIX)
    status_line, status_raw = _status_field(texts, start + 1, end, profile.fields[FieldRole.STATUS])
    return IncidentEntry(
        anchor=f"{heading['date']}:{heading_hash(heading_text)}",
        date=heading["date"],
        heading=heading_text,
        heading_line=start + 1,
        end_line=end,
        status_line=status_line,
        status_raw=status_raw,
        status_kind=_status_kind(status_raw),
        version_raw=None,
        version_package=None,
        version_norm=None,
        fields=MappingProxyType(dict.fromkeys(EXTRACTED_ROLES)),
        extra_fields=MappingProxyType({}),
        inline_urls=(),
        upstream_refs=(),
    )


def parse_log(data: bytes, profile: Profile) -> ParseResult:
    """Split ``data`` into lines and find every dated entry; non-UTF-8 raises ``InputError``."""
    try:
        data.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise InputError((f"byte {exc.start}: not valid UTF-8",)) from exc
    lines = split_lines(data)
    texts = [_line_text(line) for line in lines]
    if texts:
        # A BOM hides a first-line heading from matching; the line bytes keep it.
        texts[0] = texts[0].removeprefix(BYTE_ORDER_MARK)
    headings = [
        (index, match)
        for index, text in enumerate(texts)
        if (match := HEADING_PATTERN.match(text)) is not None
    ]
    ends = [index for index, _ in headings[1:]] + [len(texts)]
    entries = tuple(
        _entry(texts, match, start, end, profile)
        for (start, match), end in zip(headings, ends, strict=False)
    )
    return ParseResult(lines=lines, entries=entries)


def _entry_output(entry: IncidentEntry) -> dict[str, object]:
    return {
        "anchor": entry.anchor,
        "date": entry.date,
        "heading": entry.heading,
        "heading_line": entry.heading_line,
        "end_line": entry.end_line,
        "status_line": entry.status_line,
        "status_raw": entry.status_raw,
        "status_kind": entry.status_kind.value,
        "version_raw": entry.version_raw,
        "version_package": entry.version_package,
        "version_norm": entry.version_norm,
        "fields": {role.value: entry.fields[role] for role in EXTRACTED_ROLES},
        "extra_fields": dict(entry.extra_fields),
        "inline_urls": list(entry.inline_urls),
        "upstream_refs": list(entry.upstream_refs),
    }


def parse_output(log_path: Path, result: ParseResult) -> dict[str, object]:
    """Return the ``parse`` JSON payload; it carries no raw entry text (D-25)."""
    return {
        "schema_version": SCHEMA_VERSION,
        "log_path": str(log_path),
        "entry_count": len(result.entries),
        "entries": [_entry_output(entry) for entry in result.entries],
    }
