"""Closed vocabularies shared across incedental modules."""

from collections.abc import Mapping
from dataclasses import dataclass
from enum import IntEnum, StrEnum


class ExitCode(IntEnum):
    """Process exit codes the CLI returns.

    OK: the command succeeded.
    RUNTIME: a runtime or CLI usage error.
    VALIDATION: a profile validation or PII-gate failure.
    """

    OK = 0
    RUNTIME = 1
    VALIDATION = 2


class FieldRole(StrEnum):
    """Canonical roles a profile's ``fields`` mapping assigns log labels to."""

    STATUS = "status"
    VERSION = "version"
    COMPONENT = "component"
    ARTIFACT = "artifact"
    SUMMARY = "summary"
    EVIDENCE = "evidence"
    RECURRENCE = "recurrence"


class StatusKind(StrEnum):
    """Closed classification of an entry's Status field; MISSING means no Status line."""

    OPEN = "open"
    TRIAGED = "triaged"
    UPSTREAMED = "upstreamed"
    BYPASSED = "bypassed"
    WONT_FIX = "wont-fix"
    CLOSED = "closed"
    OTHER = "other"
    MISSING = "missing"


@dataclass(frozen=True, slots=True)
class IncidentEntry:
    """One dated log entry; line numbers are 1-based and inclusive."""

    anchor: str
    date: str
    heading: str
    heading_line: int
    end_line: int
    status_line: int | None
    status_raw: str | None
    status_kind: StatusKind
    version_raw: str | None
    version_package: str | None
    version_norm: str | None
    fields: Mapping[FieldRole, str | None]
    extra_fields: Mapping[str, str]
    inline_urls: tuple[str, ...]
    upstream_refs: tuple[int, ...]


@dataclass(frozen=True, slots=True)
class ParseResult:
    """A parsed log: every original line as bytes (ending kept) and the entries found in it."""

    lines: tuple[bytes, ...]
    entries: tuple[IncidentEntry, ...]
