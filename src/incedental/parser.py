"""Lossless incident-log parser: LF-only byte lines, dated entries and their labelled fields."""

import datetime
import difflib
import hashlib
import json
import os
import re
import stat
import tempfile
import unicodedata
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from types import MappingProxyType
from typing import NamedTuple, NoReturn, cast

from incedental.config import Profile, _json_type_name, _ProfileObject, _read_capped
from incedental.models import (
    ApplyResult,
    Conflict,
    ConflictReason,
    FieldRole,
    IncidentEntry,
    ParseResult,
    StatusKind,
    StatusUpdate,
)

SCHEMA_VERSION = 1
STALE_FILE_DETAIL = "log changed on disk after it was read"
ANCHOR_HASH_DIGITS = 8
HEADING_PREFIX = "## "
BYTE_ORDER_MARK = "\ufeff"
HEADING_PATTERN: re.Pattern[str] = re.compile(
    r"^## (?P<date>[0-9]{4}-[0-9]{2}-[0-9]{2})(?=[ \t]|$)"
)
FIELD_PATTERN: re.Pattern[str] = re.compile(r"- \*\*(?P<label>[^*]+?):\*\*(?: (?P<value>.*))?")
TOP_LEVEL_BULLET_PATTERN: re.Pattern[str] = re.compile(r"^[-*+][ \t]")
# An unindented ATX heading, block quote or thematic break starts a new block, so it is not
# lazy continuation text of the field before it.
BLOCK_START_PATTERN: re.Pattern[str] = re.compile(
    r"#{1,6}(?:[ \t]|$)|>|(?P<mark>[-*_])(?:[ \t]*(?P=mark)){2,}[ \t]*$"
)
# A bold-labelled top-level bullet in a form FIELD_PATTERN refuses: another bullet marker,
# the colon outside the bold, or no single space after it.
NEAR_MISS_FIELD_PATTERN: re.Pattern[str] = re.compile(
    r"[-*+][ \t]+\*\*(?P<label>[^*]+?)(?::\*\*|\*\*:)"
)
STATUS_TOKEN_PATTERN: re.Pattern[str] = re.compile(r"[^\s(]+")
FENCE_OPEN_PATTERN: re.Pattern[str] = re.compile(r"^ {0,3}(?P<run>`{3,}|~{3,})(?P<info>.*)$")
FENCE_CLOSE_PATTERN: re.Pattern[str] = re.compile(r"^ {0,3}(?P<run>`{3,}|~{3,})[ \t]*$")
LIST_FENCE_OPEN_PATTERN: re.Pattern[str] = re.compile(
    r"^ {0,3}(?:[-+*]|[0-9]{1,9}[.)]) {1,4}(?P<run>`{3,}|~{3,})(?P<info>.*)$"
)
TAB_STOP = 4
PACKAGE_VERSION_PATTERN: re.Pattern[str] = re.compile(
    r"(?P<package>@[\w.-]+/[\w.-]+)\s+(?P<version>\S+)"
)
VERSION_TOKEN_PATTERN: re.Pattern[str] = re.compile(r"[0-9]{1,9}\.[0-9]{1,9}\.[0-9]{1,9}")
URL_PATTERN: re.Pattern[str] = re.compile(r"https?://[^\s<>\"'`]+")
# No backtick: URL_PATTERN already stops before one (D-23).
URL_TRAILING_CHARS = ").,"
BACKTICK = "`"
# Issue numbers start at 1 and are bounded to nine digits, so int() never meets the digit limit.
ISSUE_NUMBER = r"([1-9][0-9]{0,8})\b"
UNDATED_HEADING_PROBLEM = 'line {line}: "## " heading has no leading YYYY-MM-DD date'
UNCLOSED_FENCE_PROBLEM = "line {line}: code fence opened here is never closed"
NEAR_MISS_FIELD_PROBLEM = (
    'line {line}: bullet looks like field "{label}" but is not in "- **{label}:** value" form'
)
DUPLICATE_FIELD_PROBLEM = (
    'line {line}: duplicate field "{label}" in entry {anchor} (first at line {first})'
)
NO_NEWLINE_MARKER = "\\ No newline at end of file"
FIELD_LABEL_END = b":**"
UNKNOWN_ANCHOR_DETAIL = "no entry has this anchor"
CAS_MISMATCH_DETAIL = "current status differs from expected_status_raw"
NO_STATUS_LINE_DETAIL = "entry has no Status line"
MULTILINE_STATUS_DETAIL = "current status spans more than one line"
DUPLICATE_ANCHOR_DETAIL = "anchor already updated by updates[{first_index}]"
INVALID_NEW_STATUS_DETAIL = "new_status must be non-empty, on one line and encodable as UTF-8"
# Caps far above any real log or updates batch; they keep an unbounded input (such as
# /dev/zero) from exhausting memory.
MAX_LOG_BYTES = 64 * 1024 * 1024
MAX_UPDATES_BYTES = 16 * 1024 * 1024
OVERSIZED_INPUT_PROBLEM = "file is larger than {cap} bytes"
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


class LogOutputSizeError(InputError):
    """A replacement would make the log exceed its input size limit."""


def read_input(path: Path, cap: int, *, require_regular: bool = False) -> bytes:
    """Return the bytes at ``path``; optionally require an opened regular file.

    Any read failure becomes ``InputReadError``; more than ``cap`` bytes is an ``InputError``.
    Only ``cap + 1`` bytes are ever read. By default, a named pipe with no writer reads empty.
    """
    try:
        data = _read_capped(path, cap, require_regular=require_regular)
    except OSError as exc:
        raise InputReadError(exc.strerror or str(exc)) from exc
    except ValueError as exc:
        # The path holds a NUL byte.
        raise InputReadError(str(exc)) from exc
    if len(data) > cap:
        raise InputError((OVERSIZED_INPUT_PROBLEM.format(cap=cap),))
    return data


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


def _json_version(text: str) -> tuple[str | None, str | None]:
    """Return packageName and version from a JSON Version value; anything else gives nulls."""
    try:
        value = json.loads(text)
    except ValueError, RecursionError:
        return None, None
    if not isinstance(value, dict):
        return None, None
    package, version = value.get("packageName"), value.get("version")
    return (
        package if isinstance(package, str) else None,
        version if isinstance(version, str) else None,
    )


def _version_parts(raw: str | None) -> tuple[str | None, str | None]:
    """Return (version_package, version_norm) from a raw Version value (D-22)."""
    if raw is None:
        return None, None
    text = raw.strip()
    if text.startswith(BACKTICK) and text.endswith(BACKTICK):
        text = text[1:-1].strip()
    if not text:
        return None, None
    package: str | None = None
    if text.startswith("{"):
        package, token = _json_version(text)
    elif (match := PACKAGE_VERSION_PATTERN.search(text)) is not None:
        package, token = match["package"], match["version"]
    else:
        token = text.split()[0]
    if token is None or VERSION_TOKEN_PATTERN.fullmatch(token) is None:
        return package, None
    return package, token


def _inline_urls(texts: Sequence[str]) -> tuple[str, ...]:
    """Return every http(s) URL in order of first appearance, trimmed and de-duplicated (D-23)."""
    urls = (
        match.group().rstrip(URL_TRAILING_CHARS)
        for text in texts
        for match in URL_PATTERN.finditer(text)
    )
    return tuple(dict.fromkeys(urls))


def _upstream_refs(texts: Sequence[str], repo: str) -> tuple[int, ...]:
    """Return the sorted unique issue numbers of ``repo``, an already regex-escaped owner/name.

    Issue URLs (comment fragments included) and ``owner/name#N`` shorthand count; pull URLs,
    other repos and shorthand preceded by a path character do not (D-23).
    """
    patterns = (
        re.compile(rf"https://github\.com/{repo}/issues/{ISSUE_NUMBER}", re.IGNORECASE),
        re.compile(rf"(?<![\w./-]){repo}#{ISSUE_NUMBER}", re.IGNORECASE),
    )
    return tuple(
        sorted(
            {
                int(match.group(1))
                for pattern in patterns
                for text in texts
                for match in pattern.finditer(text)
            }
        )
    )


def _fence_opener(text: str) -> tuple[str, int] | None:
    """Return the fence run and its content column (0 at top level) if ``text`` opens a fence."""
    for pattern in (FENCE_OPEN_PATTERN, LIST_FENCE_OPEN_PATTERN):
        match = pattern.match(text)
        if match is None:
            continue
        if match["run"].startswith("`") and "`" in match["info"]:
            return None
        return match["run"], 0 if pattern is FENCE_OPEN_PATTERN else match.start("run")
    return None


def _closes_fence(text: str, opener: str, column: int) -> bool:
    """True if ``text``, less its content column, closes the fence opened by ``opener``."""
    match = FENCE_CLOSE_PATTERN.match(text.removeprefix(" " * column))
    return match is not None and match["run"][0] == opener[0] and len(match["run"]) >= len(opener)


def _ends_list_item(text: str, column: int) -> bool:
    """True if non-blank ``text`` is indented less than a list item's content column."""
    content = text.lstrip(" ")
    return content != "" and len(text) - len(content) < column


def _is_calendar_date(text: str) -> bool:
    try:
        datetime.date.fromisoformat(text)
    except ValueError:
        return False
    return True


@dataclass(slots=True)
class _Field:
    """A labelled bullet still being read: its label, 1-based first line and value lines."""

    label: str
    line: int
    parts: list[str]


class _Fences(NamedTuple):
    """0-based fence lines: the openers, and every line after an opener up to its closer."""

    body: frozenset[int]
    openers: frozenset[int]


@dataclass(slots=True)
class _EntryFields:
    """One entry's field values, filled as each labelled bullet ends (D-19..D-22)."""

    anchor: str
    label_roles: Mapping[str, FieldRole]
    fields: dict[FieldRole, str | None] = field(
        default_factory=lambda: dict.fromkeys(EXTRACTED_ROLES)
    )
    extra_fields: dict[str, str] = field(default_factory=dict)
    status: tuple[int, str] | None = None
    version_raw: str | None = None
    first_lines: dict[str, int] = field(default_factory=dict)
    problems: list[tuple[int, str]] = field(default_factory=list)

    def close(self, ended: _Field | None) -> None:
        """Store the value of a field that has ended; a repeated mapped label is a problem."""
        if ended is None:
            return
        value = "\n".join(ended.parts)
        role = self.label_roles.get(ended.label)
        if role is None:
            previous = self.extra_fields.get(ended.label)
            self.extra_fields[ended.label] = value if previous is None else f"{previous}\n{value}"
        elif ended.label in self.first_lines:
            self.problems.append(
                (
                    ended.line,
                    DUPLICATE_FIELD_PROBLEM.format(
                        line=ended.line,
                        label=ended.label,
                        anchor=self.anchor,
                        first=self.first_lines[ended.label],
                    ),
                )
            )
        else:
            self.first_lines[ended.label] = ended.line
            if role is FieldRole.STATUS:
                self.status = (ended.line, value)
            elif role is FieldRole.VERSION:
                self.version_raw = value
            else:
                self.fields[role] = value


def _label_roles(profile: Profile) -> dict[str, FieldRole]:
    """Map each profile label to its role, walking roles in ``FieldRole`` order (D-19, D-20).

    The profile loader rejects a label shared by two roles; should one get here, the first
    role in ``FieldRole`` order keeps it.
    """
    roles: dict[str, FieldRole] = {}
    for role in FieldRole:
        label = profile.fields.get(role)
        if label is not None:
            roles.setdefault(label, role)
    return roles


def _next_field_state(
    text: str, line: int, open_field: _Field | None, pending: list[str], found: _EntryFields
) -> tuple[_Field | None, list[str]]:
    """Apply the D-19 continuation rules to one unfenced line; return the open field and blanks.

    A bullet that looks like a profile label's field but is not in field form is a problem.
    """
    if (match := FIELD_PATTERN.fullmatch(text)) is not None:
        found.close(open_field)
        return _Field(match["label"], line, [match["value"] or ""]), []
    near_miss = NEAR_MISS_FIELD_PATTERN.match(text)
    if near_miss is not None and near_miss["label"] in found.label_roles:
        problem = NEAR_MISS_FIELD_PROBLEM.format(line=line, label=near_miss["label"])
        found.problems.append((line, problem))
    if text.strip(" \t") == "":
        return open_field, [*pending, text] if open_field is not None else []
    indented = text[0] in " \t"
    if open_field is not None and (
        indented
        or not (pending or TOP_LEVEL_BULLET_PATTERN.match(text) or BLOCK_START_PATTERN.match(text))
    ):
        open_field.parts.extend([*pending, text])
        return open_field, []
    found.close(open_field)
    return None, []


def _collect_fields(
    texts: list[str], start: int, end: int, fences: _Fences, found: _EntryFields
) -> None:
    """Read the labelled bullets after the heading at 0-based ``start`` up to ``end - 1``.

    A fence opener is classified like any line; the fence then belongs to the field still
    open (or to none), and its body and closer join that field unchanged.
    """
    open_field: _Field | None = None
    pending: list[str] = []
    owner: _Field | None = None
    for index in range(start + 1, end):
        if index in fences.body:
            if owner is not None:
                owner.parts.append(texts[index])
            continue
        open_field, pending = _next_field_state(texts[index], index + 1, open_field, pending, found)
        if index in fences.openers:
            owner = open_field
    found.close(open_field)


def _entry(
    texts: list[str],
    start: int,
    end: int,
    anchor: str,
    label_roles: Mapping[str, FieldRole],
    fences: _Fences,
    repo: str,
) -> tuple[IncidentEntry, list[tuple[int, str]]]:
    """Build the entry whose heading is at 0-based ``start``; also return its field problems.

    ``repo`` is the regex-escaped upstream repo whose issue numbers become upstream_refs.
    """
    found = _EntryFields(anchor, label_roles)
    _collect_fields(texts, start, end, fences, found)
    status_line, status_raw = found.status if found.status is not None else (None, None)
    version_package, version_norm = _version_parts(found.version_raw)
    entry_texts = texts[start:end]
    entry = IncidentEntry(
        anchor=anchor,
        date=anchor[: anchor.index(":")],
        heading=texts[start].removeprefix(HEADING_PREFIX),
        heading_line=start + 1,
        end_line=end,
        status_line=status_line,
        status_raw=status_raw,
        status_kind=_status_kind(status_raw),
        version_raw=found.version_raw,
        version_package=version_package,
        version_norm=version_norm,
        fields=MappingProxyType(found.fields),
        extra_fields=MappingProxyType(found.extra_fields),
        inline_urls=_inline_urls(entry_texts),
        upstream_refs=_upstream_refs(entry_texts, repo),
    )
    return entry, found.problems


def parse_log(data: bytes, profile: Profile) -> ParseResult:
    """Split ``data`` into lines and parse every dated entry.

    Non-UTF-8 input or any entry or field problem raises ``InputError``; entry and field
    problems are reported together in line order.
    """
    label_roles = _label_roles(profile)
    repo = re.escape(profile.upstream_repo)
    try:
        data.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise InputError((f"byte {exc.start}: not valid UTF-8",)) from exc
    lines = split_lines(data)
    texts = [_line_text(line) for line in lines]
    if texts:
        # A BOM hides a first-line heading from matching; the line bytes keep it.
        texts[0] = texts[0].removeprefix(BYTE_ORDER_MARK)
    headings, fences, problems = _scan_entries(texts)
    ends = [index for index, _ in headings[1:]] + [len(texts)]
    entries: list[IncidentEntry] = []
    for (start, anchor), end in zip(headings, ends, strict=False):
        entry, entry_problems = _entry(texts, start, end, anchor, label_roles, fences, repo)
        entries.append(entry)
        problems.extend(entry_problems)
    if problems:
        raise InputError(
            tuple(text for _, text in sorted(problems, key=lambda problem: problem[0]))
        )
    return ParseResult(lines=lines, entries=tuple(entries))


def _scan_fences(texts: Sequence[str]) -> tuple[_Fences, int | None]:
    """Return top-level and list fence lines and the index of an unclosed opener."""
    fenced: set[int] = set()
    openers: set[int] = set()
    fence: tuple[str, int, int] | None = None
    for index, text in enumerate(texts):
        expanded = text.expandtabs(TAB_STOP)
        if fence is not None:
            run, column, _ = fence
            if not (column and _ends_list_item(expanded, column)):
                fenced.add(index)
                if _closes_fence(expanded, run, column):
                    fence = None
                continue
            fence = None
        if (opener := _fence_opener(expanded)) is not None:
            fence = (*opener, index)
            openers.add(index)
    return _Fences(frozenset(fenced), frozenset(openers)), fence[2] if fence else None


def markdown_prose_lines(text: str) -> list[str]:
    """Return lines outside fenced code, preserving their text and order."""
    lines = text.replace("\r\n", "\n").split("\n")
    fences, _ = _scan_fences(lines)
    fenced = fences.body | fences.openers
    return [line for index, line in enumerate(lines) if index not in fenced]


def _scan_entries(
    texts: list[str],
) -> tuple[list[tuple[int, str]], _Fences, list[tuple[int, str]]]:
    """Return each heading's 0-based line and unique anchor, the fence lines, and problems."""
    problems: list[tuple[int, str]] = []
    headings: list[tuple[int, str]] = []
    seen: dict[str, int] = {}
    fences, unclosed = _scan_fences(texts)
    for index, text in enumerate(texts):
        if index not in fences.body and text.startswith(HEADING_PREFIX):
            match = HEADING_PATTERN.match(text)
            if match is None or not _is_calendar_date(match["date"]):
                problems.append((index + 1, UNDATED_HEADING_PROBLEM.format(line=index + 1)))
                continue
            base = f"{match['date']}:{heading_hash(text.removeprefix(HEADING_PREFIX))}"
            seen[base] = seen.get(base, 0) + 1
            headings.append((index, base if seen[base] == 1 else f"{base}-{seen[base]}"))
    if unclosed is not None:
        problems.append((unclosed + 1, UNCLOSED_FENCE_PROBLEM.format(line=unclosed + 1)))
    return headings, fences, problems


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


UPDATES_KEYS = ("schema_version", "updates")
UPDATE_ITEM_KEYS = ("anchor", "expected_status_raw", "new_status")
UPDATES_SCHEMA_VERSION = 1
SCHEMA_VERSION_PROBLEM = "schema_version: must be 1"
UPDATES_ROOT_PATH = "(root)"
UNVALIDATED_UPDATES_PROBLEM = f"{UPDATES_ROOT_PATH}: could not be validated"


def _reject_updates_constant(name: str) -> NoReturn:
    raise InputError((f"{UPDATES_ROOT_PATH}: {name} is not valid JSON",))


def _decode_updates(data: bytes) -> object:
    """Decode the --updates bytes; every decode failure is one ``InputError`` problem."""
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise InputError((f"byte {exc.start}: not valid UTF-8",)) from exc
    try:
        return json.loads(
            text, object_pairs_hook=_ProfileObject, parse_constant=_reject_updates_constant
        )
    except json.JSONDecodeError as exc:
        raise InputError((f"line {exc.lineno} column {exc.colno}: {exc.msg}",)) from exc
    except RecursionError as exc:
        raise InputError((f"{UPDATES_ROOT_PATH}: JSON nesting is too deep",)) from exc
    except ValueError as exc:
        # The int-string digit limit (sys.int_info.default_max_str_digits).
        raise InputError((f"{UPDATES_ROOT_PATH}: integer literal is too long",)) from exc


def _object_key_problems(document: _ProfileObject, keys: tuple[str, ...], prefix: str) -> list[str]:
    problems = [f"{prefix}{key}: duplicate key" for key in document.duplicate_keys]
    problems.extend(f"{prefix}{key}: unknown key" for key in document if key not in keys)
    problems.extend(
        f"{prefix}{key}: required key is missing" for key in keys if key not in document
    )
    return problems


def _item_problems(item: object, path: str) -> list[str]:
    if not isinstance(item, _ProfileObject):
        return [f"{path}: expected an object, got {_json_type_name(item)}"]
    problems = _object_key_problems(item, UPDATE_ITEM_KEYS, f"{path}.")
    for key in UPDATE_ITEM_KEYS:
        if key not in item:
            continue
        value = item[key]
        if not isinstance(value, str):
            problems.append(f"{path}.{key}: expected a string, got {_json_type_name(value)}")
            continue
        try:
            value.encode("utf-8")
        except UnicodeEncodeError:
            problems.append(f"{path}.{key}: contains a lone surrogate")
    return problems


def _updates_problems(document: object) -> list[str]:
    """Return every shape problem in a decoded --updates document, in a deterministic order."""
    if not isinstance(document, _ProfileObject):
        return [f"{UPDATES_ROOT_PATH}: expected a JSON object, got {_json_type_name(document)}"]
    problems = _object_key_problems(document, UPDATES_KEYS, "")
    if "schema_version" in document:
        version = document["schema_version"]
        if (
            not isinstance(version, int)
            or isinstance(version, bool)
            or version != UPDATES_SCHEMA_VERSION
        ):
            problems.append(SCHEMA_VERSION_PROBLEM)
    if "updates" in document:
        items = document["updates"]
        if not isinstance(items, list):
            problems.append(f"updates: expected an array, got {_json_type_name(items)}")
        else:
            for index, item in enumerate(items):
                problems.extend(_item_problems(item, f"updates[{index}]"))
    return problems


def load_updates(data: bytes) -> tuple[StatusUpdate, ...]:
    """Build one StatusUpdate per item of the document's "updates" list.

    Raises ``InputError`` when the bytes are not UTF-8, not well-formed JSON (NaN and
    Infinity included), nested too deeply, hold an over-long integer literal, or do not match
    the updates schema; every schema problem is collected into one error (D-33).
    """
    document = _decode_updates(data)
    try:
        problems = _updates_problems(document)
    except (ValueError, RecursionError) as exc:
        raise InputError((UNVALIDATED_UPDATES_PROBLEM,)) from exc
    if problems:
        raise InputError(tuple(problems))
    # The checks above proved the shape: an object whose "updates" is a list of string maps.
    items = cast(list[Mapping[str, str]], cast(_ProfileObject, document)["updates"])
    return tuple(
        StatusUpdate(
            anchor=item["anchor"],
            expected_status_raw=item["expected_status_raw"],
            new_status=item["new_status"],
        )
        for item in items
    )


def _line_ending(line: bytes) -> bytes:
    if line.endswith(b"\r\n"):
        return b"\r\n"
    return b"\n" if line.endswith(b"\n") else b""


def _rewrite_status(line: bytes, new_status: str) -> bytes:
    """Keep the bullet and label through ":**", then one space, the new status and the ending."""
    prefix = line[: line.index(FIELD_LABEL_END) + len(FIELD_LABEL_END)]
    return prefix + b" " + new_status.encode("utf-8") + _line_ending(line)


def _new_status_is_valid(text: str) -> bool:
    """Non-empty, one line by every `str.splitlines` break, and encodable as UTF-8 (D-26)."""
    if not text.strip() or text.splitlines() != [text]:
        return False
    try:
        text.encode("utf-8")
    except UnicodeEncodeError:
        return False
    return True


def _entry_conflict(
    entry: IncidentEntry | None, update: StatusUpdate
) -> tuple[ConflictReason, str] | None:
    """Return the first reason the target entry cannot take this update, if any (D-34 order)."""
    if entry is None:
        return ConflictReason.UNKNOWN_ANCHOR, UNKNOWN_ANCHOR_DETAIL
    if entry.status_line is None:
        return ConflictReason.NO_STATUS_LINE, NO_STATUS_LINE_DETAIL
    if entry.status_raw is not None and "\n" in entry.status_raw:
        return ConflictReason.MULTILINE_STATUS, MULTILINE_STATUS_DETAIL
    if entry.status_raw != update.expected_status_raw:
        return ConflictReason.CAS_MISMATCH, CAS_MISMATCH_DETAIL
    return None


def _update_conflicts(
    index: int,
    update: StatusUpdate,
    entry: IncidentEntry | None,
    first_index: Mapping[str, int],
) -> list[Conflict]:
    """Return every conflict of one update: duplicate, invalid new status, then entry checks."""
    found: list[Conflict] = []
    if update.anchor in first_index:
        detail = DUPLICATE_ANCHOR_DETAIL.format(first_index=first_index[update.anchor])
        found.append(Conflict(index, update.anchor, ConflictReason.DUPLICATE_ANCHOR, detail))
    if not _new_status_is_valid(update.new_status):
        found.append(
            Conflict(
                index, update.anchor, ConflictReason.INVALID_NEW_STATUS, INVALID_NEW_STATUS_DETAIL
            )
        )
    entry_conflict = _entry_conflict(entry, update)
    if entry_conflict is not None:
        found.append(Conflict(index, update.anchor, *entry_conflict))
    return found


def plan_status_updates(
    result: ParseResult, updates: Sequence[StatusUpdate]
) -> tuple[tuple[bytes, ...], tuple[Conflict, ...]]:
    """Return the log lines with every conflict-free Status rewrite applied, and every conflict.

    Conflicts are collected for all updates, in update order (D-27, D-34). The status
    comparison is exact (D-26); no line is ever inserted; every untouched line is the
    original object.
    """
    by_anchor = {entry.anchor: entry for entry in result.entries}
    first_index: dict[str, int] = {}
    lines = list(result.lines)
    conflicts: list[Conflict] = []
    for index, update in enumerate(updates):
        entry = by_anchor.get(update.anchor)
        found = _update_conflicts(index, update, entry, first_index)
        first_index.setdefault(update.anchor, index)
        conflicts.extend(found)
        if not found and entry is not None and entry.status_line is not None:
            position = entry.status_line - 1
            lines[position] = _rewrite_status(lines[position], update.new_status)
    return tuple(lines), tuple(conflicts)


def render_diff(old: Sequence[bytes], new: Sequence[bytes], name: str) -> str:
    """Return a unified diff of two line lists, marking lines that lack a final newline."""
    diff = difflib.unified_diff(
        [line.decode("utf-8") for line in old],
        [line.decode("utf-8") for line in new],
        f"a/{name}",
        f"b/{name}",
    )
    return "".join(
        line if line.endswith("\n") else f"{line}\n{NO_NEWLINE_MARKER}\n" for line in diff
    )


class LogWriteError(Exception):
    """The log could not be written; with ``replaced`` the new bytes are in place but unsynced.

    Without ``replaced`` the original file is left as it was. With it, only the directory fsync
    after the replace failed, so the rename may not yet be durable; ``result`` then holds what
    was applied.
    """

    def __init__(self, reason: str, *, replaced: bool = False) -> None:
        super().__init__(reason)
        self.reason = reason
        self.replaced = replaced
        self.result: ApplyResult | None = None


class WriteConflict(Exception):
    """The log may not be replaced: it changed after it was read, or has other hard links."""

    def __init__(self, reason: ConflictReason, detail: str) -> None:
        super().__init__(detail)
        self.reason = reason
        self.detail = detail


def _hard_links_conflict(link_count: int) -> WriteConflict:
    return WriteConflict(
        ConflictReason.HARD_LINKS,
        f"log has {link_count} hard links; replacing it would split them",
    )


def _require_unchanged(target: Path, planned_against: bytes, *, require_canonical: bool) -> None:
    """Re-read the target just before the replace (D-29, D-32); the window after it is accepted."""
    if require_canonical and target.resolve(strict=True) != target:
        raise WriteConflict(ConflictReason.STALE_FILE, STALE_FILE_DETAIL)
    data = (
        _read_capped(target, MAX_LOG_BYTES, require_regular=True)
        if require_canonical
        else target.read_bytes()
    )
    if data != planned_against or (require_canonical and target.resolve(strict=True) != target):
        raise WriteConflict(ConflictReason.STALE_FILE, STALE_FILE_DETAIL)
    link_count = target.stat().st_nlink
    if link_count > 1:
        raise _hard_links_conflict(link_count)


def _fsync_directory(directory: Path) -> None:
    descriptor = os.open(directory, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(descriptor)
    finally:
        os.close(descriptor)


def write_atomically(
    path: Path, planned_against: bytes, new_data: bytes, *, require_canonical: bool = False
) -> None:
    """Replace the file behind ``path`` with ``new_data`` through a same-directory temp (D-29).

    The symlink is resolved first so the real file is replaced, not the link. A log with more
    than one hard link is refused before any temp exists (D-32). The original mode is set after
    the data is written, because a write clears setuid. Just before the replace the target is
    re-read and must still hold ``planned_against`` with one link, else ``WriteConflict``. A
    temp file left by a failure before the replace is removed; every ``OSError`` becomes
    ``LogWriteError``, with ``replaced`` set when only the directory fsync after it failed.
    """
    try:
        target = path.resolve(strict=True)
        if require_canonical and target != path:
            raise WriteConflict(ConflictReason.STALE_FILE, STALE_FILE_DETAIL)
        status = target.stat()
        if status.st_nlink > 1:
            raise _hard_links_conflict(status.st_nlink)
        if len(new_data) > MAX_LOG_BYTES:
            raise LogOutputSizeError((f"updated log would exceed {MAX_LOG_BYTES} bytes",))
        descriptor, temp_name = tempfile.mkstemp(
            dir=target.parent, prefix=f".{target.name}.", suffix=".tmp"
        )
        temp = Path(temp_name)
        try:
            with os.fdopen(descriptor, "wb") as handle:
                handle.write(new_data)
                handle.flush()
                os.fchmod(handle.fileno(), stat.S_IMODE(status.st_mode))
                os.fsync(handle.fileno())
            _require_unchanged(target, planned_against, require_canonical=require_canonical)
            # D-29 names os.replace, and the failure-injection test patches it as a module
            # attribute, which Path.replace reaches only through pathlib internals.
            os.replace(temp, target)  # noqa: PTH105
        except BaseException:
            temp.unlink(missing_ok=True)
            raise
    except OSError as exc:
        raise LogWriteError(exc.strerror or str(exc)) from exc
    try:
        _fsync_directory(target.parent)
    except OSError as exc:
        raise LogWriteError(exc.strerror or str(exc), replaced=True) from exc


def apply_status_updates(
    profile: Profile,
    updates: Sequence[StatusUpdate],
    *,
    write: bool,
    require_canonical: bool = False,
) -> ApplyResult:
    """Plan the updates against the log; with ``write``, replace the log atomically.

    With any conflict nothing is applied or written and the diff is empty (D-27). A plan that
    leaves the bytes unchanged writes nothing. Read and parse errors propagate, as does
    ``LogWriteError``, which carries the applied result when the log was replaced. A
    ``WriteConflict`` at write time is reported against every update in the batch (D-34). Diff
    headers carry the log's basename only. An approved execute caller can require the
    bound canonical path to remain unchanged through the final compare-and-swap.
    """
    data = read_input(profile.log_path, MAX_LOG_BYTES, require_regular=require_canonical)
    result = parse_log(data, profile)
    new_lines, conflicts = plan_status_updates(result, updates)
    dry_run = not write
    if conflicts:
        return ApplyResult(dry_run=dry_run, applied_count=0, conflicts=conflicts, unified_diff="")
    new_data = b"".join(new_lines)
    diff = render_diff(result.lines, new_lines, profile.log_path.name)
    applied = ApplyResult(
        dry_run=dry_run, applied_count=len(updates), conflicts=(), unified_diff=diff
    )
    if write and new_data != data:
        try:
            write_atomically(profile.log_path, data, new_data, require_canonical=require_canonical)
        except WriteConflict as refusal:
            refused = tuple(
                Conflict(index, update.anchor, refusal.reason, refusal.detail)
                for index, update in enumerate(updates)
            )
            return ApplyResult(dry_run=False, applied_count=0, conflicts=refused, unified_diff="")
        except LogWriteError as error:
            if error.replaced:
                error.result = applied
            raise
    return applied


def apply_output(result: ApplyResult) -> dict[str, object]:
    """Return the apply-status JSON payload in the D-28 key order."""
    return {
        "schema_version": SCHEMA_VERSION,
        "dry_run": result.dry_run,
        "applied_count": result.applied_count,
        "conflicts": [
            {
                "index": conflict.index,
                "anchor": conflict.anchor,
                "reason": conflict.reason.value,
                "detail": conflict.detail,
            }
            for conflict in result.conflicts
        ],
        "unified_diff": result.unified_diff,
    }
