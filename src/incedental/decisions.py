"""Strict, screened, append-only upstream decision recording."""

import hashlib
import json
import re
import sqlite3
import sys
import unicodedata
import uuid
from collections.abc import Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime
from pathlib import Path
from typing import NoReturn

from incedental.intake_db import (
    IntakeDatabaseError,
    migrate_schema,
    open_existing_intake_db,
    write_transaction,
)
from incedental.intake_match import (
    normalize_coordinate,
    normalize_target,
    scope_applies,
    technical_match,
)
from incedental.models import ExitCode
from incedental.pii import ScanError, ScanSubject, scan_strings

MAX_DECISION_BYTES = 256 * 1024
MAX_ID_LIST = 32
STABLE_ID = re.compile(r"[A-Za-z0-9._:-]{1,128}\Z")
SPECIFIC_STATEMENT = re.compile(
    r"https://github\.com/[^/\s]+/[^/\s]+/"
    r"(?:(?:issues|pull)/\d+#issuecomment-\d+|pull/\d+#pullrequestreview-\d+)\Z"
)
UNRELEASED_LOCATION = re.compile(
    r"https://github\.com/[^/\s]+/[^/\s]+/(?:commit/[0-9A-Fa-f]{7,64}|tree/[^\s#?]+)\Z"
)

DISPOSITIONS = frozenset(
    {
        "duplicate",
        "intended_behavior",
        "wont_fix",
        "out_of_scope",
        "insufficient_information",
        "cannot_reproduce",
        "unsupported_version",
        "fixed",
        "unclear",
    }
)
ATTRIBUTIONS = frozenset({"maintainer_statement", "operator_inference"})
CHANGE_KINDS = frozenset({"supersedes", "support_policy_changed", "resubmission_invited"})
ROOT_FIELDS = frozenset(
    {
        "issue_id",
        "source_ref",
        "decision_date",
        "disposition",
        "rationale",
        "attribution",
        "maintainer_attested",
        "excerpt",
        "use_issue_coordinates",
        "applicability_ids",
        "guidance",
        "fixed_version",
        "fixed_revision",
        "fixed_source",
        "change",
    }
)
REQUIRED_FIELDS = (
    "issue_id",
    "source_ref",
    "decision_date",
    "disposition",
    "rationale",
    "attribution",
    "maintainer_attested",
)


class _Object(dict[str, object]):
    """Decoded object retaining duplicate names."""

    def __init__(self, pairs: list[tuple[str, object]]) -> None:
        super().__init__()
        duplicates: list[str] = []
        for key, value in pairs:
            if key in self and key not in duplicates:
                duplicates.append(key)
            self[key] = value
        self.duplicates = tuple(duplicates)


class DecisionError(Exception):
    """A safe validation or storage failure for the local command."""

    def __init__(
        self,
        code: str,
        *,
        field: str | None = None,
        rule: str | None = None,
        exit_code: int = ExitCode.VALIDATION,
    ) -> None:
        super().__init__(code)
        self.code = code
        self.field = field
        self.rule = rule
        self.exit_code = exit_code

    def output(self) -> bytes:
        result: dict[str, object] = {"code": self.code}
        if self.field is not None:
            result["field"] = self.field
        if self.rule is not None:
            result["rule"] = self.rule
        return (json.dumps(result, separators=(",", ":"), ensure_ascii=True) + "\n").encode()


@dataclass(frozen=True, slots=True)
class DecisionGuidance:
    """One independently scoped local action recorded with an event."""

    text: str
    use_issue_coordinates: bool
    applicability_id: str | None


@dataclass(frozen=True, slots=True)
class DecisionChange:
    """One explicit relationship to earlier authoritative events."""

    kind: str
    prior_decision_ids: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class DecisionInput:
    """Validated caller intent and its canonical retry identity."""

    issue_id: str
    source_ref: str
    decision_date: str
    disposition: str
    rationale: str
    attribution: str
    maintainer_attested: bool
    excerpt: str | None
    use_issue_coordinates: bool
    applicability_ids: tuple[str, ...]
    guidance: DecisionGuidance | None
    fixed_version: str | None
    fixed_revision: str | None
    fixed_source: str | None
    change: DecisionChange | None
    retry_digest: str


@dataclass(frozen=True, slots=True)
class DecisionEvent:
    """The stable result of an append or exact replay."""

    decision_id: str
    issue_id: str
    recorded_at: str
    append_sequence: int
    authoritative: bool
    replayed: bool

    def as_dict(self) -> dict[str, object]:
        return {
            "schema_version": 1,
            "decision_id": self.decision_id,
            "issue_id": self.issue_id,
            "outcome": "replayed" if self.replayed else "recorded",
        }


@dataclass(frozen=True, slots=True)
class DecisionScope:
    """One immutable decision scope plus its current binding authority."""

    dependency_version: str | None
    dependency_revision: str | None
    version_independent: bool
    live: bool


@dataclass(frozen=True, slots=True)
class DecisionTimelineEvent:
    """One complete immutable event used by the pure policy evaluator."""

    decision_id: str
    issue_id: str
    source_ref: str
    decision_date: str
    recorded_at: str
    append_sequence: int
    attribution: str
    authoritative: bool
    disposition: str
    rationale: str
    excerpt: str | None
    fixed_version: str | None
    fixed_revision: str | None
    fixed_source: str | None
    change_kind: str | None
    prior_decision_ids: tuple[str, ...]
    scopes: tuple[DecisionScope, ...]
    guidance: str | None
    guidance_scope: DecisionScope | None


@dataclass(frozen=True, slots=True)
class DecisionSummary:
    """Safe inspectable event summary retained in current policy output."""

    decision_id: str
    source_ref: str
    decision_date: str
    disposition: str
    active: bool
    covers_coordinates: bool = False

    def as_dict(self) -> dict[str, object]:
        return {
            "decision_id": self.decision_id,
            "source_ref": self.source_ref,
            "decision_date": self.decision_date,
            "disposition": self.disposition,
            "active": self.active,
        }


DecisionCursor = tuple[str, ...]


@dataclass(frozen=True, slots=True)
class DecisionPage:
    """One bounded stable-keyset page from an issue timeline."""

    events: tuple[DecisionTimelineEvent, ...]
    next_cursor: DecisionCursor | None


@dataclass(frozen=True, slots=True)
class PolicyResult:
    """Current safe policy derived from an ordered immutable timeline."""

    state: str
    suppress: bool
    applicable: bool
    reason: str
    disposition: str | None = None
    source_ref: str | None = None
    decision_date: str | None = None
    rationale: str | None = None
    next_action: str = "continue_local_diagnosis"
    conflicts: tuple[DecisionSummary, ...] = ()
    guidance: str | None = None
    fixed_version: str | None = None
    fixed_revision: str | None = None
    fixed_source: str | None = None
    timeline: tuple[DecisionSummary, ...] = ()
    decision_id: str | None = None

    def as_dict(self) -> dict[str, object]:
        result: dict[str, object] = {
            "state": self.state,
            "suppress": self.suppress,
            "applicable": self.applicable,
            "reason": self.reason,
            "next_action": self.next_action,
        }
        for key, value in (
            ("decision_id", self.decision_id),
            ("disposition", self.disposition),
            ("source_ref", self.source_ref),
            ("decision_date", self.decision_date),
            ("rationale", self.rationale),
            ("guidance", self.guidance),
            ("fixed_version", self.fixed_version),
            ("fixed_revision", self.fixed_revision),
            ("fixed_source", self.fixed_source),
        ):
            if value is not None:
                result[key] = value
        if self.conflicts:
            result["conflicts"] = [item.as_dict() for item in self.conflicts]
        return result


@dataclass(frozen=True, slots=True)
class MaterialChange:
    """Machine-readable material-change classification for later reconciliation."""

    changed: bool
    reason_codes: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class _Scope:
    origin_kind: str
    origin_id: str | None
    dependency_version: str | None
    dependency_revision: str | None
    version_independent: bool

    def canonical(self) -> tuple[str | None, str | None, bool]:
        return (self.dependency_version, self.dependency_revision, self.version_independent)


def _fail(code: str, field: str | None = None, rule: str | None = None) -> NoReturn:
    raise DecisionError(code, field=field, rule=rule)


def _safe_text(value: object, field: str, *, multiline: bool = False) -> str:
    if not isinstance(value, str) or not value:
        _fail("invalid_value", field, "nonempty_string")
    for character in value:
        category = unicodedata.category(character)
        if category == "Cs" or category in {"Cf", "Zl", "Zp"}:
            _fail("invalid_unicode", field)
        if category == "Cc" and not (multiline and character == "\n"):
            _fail("invalid_unicode", field)
    return value


def _stable_id(value: object, field: str) -> str:
    text = _safe_text(value, field)
    if STABLE_ID.fullmatch(text) is None:
        _fail("invalid_value", field, "stable_id")
    return text


def _optional_text(
    document: Mapping[str, object], field: str, *, multiline: bool = False
) -> str | None:
    value = document.get(field)
    return None if value is None else _safe_text(value, field, multiline=multiline)


def _strict_object(value: object, field: str, allowed: frozenset[str]) -> _Object:
    if not isinstance(value, _Object):
        _fail("invalid_value", field, "object")
    if value.duplicates:
        _fail("duplicate_key", field)
    for key in value:
        if key not in allowed:
            _fail("unknown_key", field)
    return value


def _id_list(value: object, field: str) -> tuple[str, ...]:
    if not isinstance(value, list) or not 1 <= len(value) <= MAX_ID_LIST:
        _fail("invalid_value", field, "one_to_32_ids")
    ids = tuple(_stable_id(item, f"{field}[{index}]") for index, item in enumerate(value))
    if len(set(ids)) != len(ids):
        _fail("duplicate_id", field)
    return ids


def _guidance(value: object) -> DecisionGuidance:
    document = _strict_object(
        value,
        "guidance",
        frozenset({"text", "use_issue_coordinates", "applicability_id"}),
    )
    text = _safe_text(document.get("text"), "guidance.text", multiline=True)
    use_issue = document.get("use_issue_coordinates", False)
    if type(use_issue) is not bool:
        _fail("invalid_value", "guidance.use_issue_coordinates", "boolean")
    applicability_id = (
        None
        if document.get("applicability_id") is None
        else _stable_id(document["applicability_id"], "guidance.applicability_id")
    )
    if use_issue == (applicability_id is not None):
        _fail("invalid_scope", "guidance")
    return DecisionGuidance(text, use_issue, applicability_id)


def _change(value: object) -> DecisionChange:
    document = _strict_object(
        value,
        "change",
        frozenset({"kind", "prior_decision_ids"}),
    )
    kind = _safe_text(document.get("kind"), "change.kind")
    if kind not in CHANGE_KINDS:
        _fail("invalid_value", "change.kind", "known_change_kind")
    return DecisionChange(
        kind, _id_list(document.get("prior_decision_ids"), "change.prior_decision_ids")
    )


def read_decision_input(raw: bytes) -> DecisionInput:
    """Decode one bounded strict JSON decision document."""
    if len(raw) > MAX_DECISION_BYTES:
        _fail("input_too_large", "input")
    try:
        text = raw.decode("utf-8")
        document = json.loads(text, object_pairs_hook=_Object)
    except (UnicodeDecodeError, json.JSONDecodeError, ValueError, RecursionError) as error:
        raise DecisionError("invalid_json", field="input") from error
    root = _strict_object(document, "input", ROOT_FIELDS)
    for field in REQUIRED_FIELDS:
        if field not in root:
            _fail("missing_field", field)

    issue_id = _stable_id(root["issue_id"], "issue_id")
    source_ref = _safe_text(root["source_ref"], "source_ref")
    decision_date = _safe_text(root["decision_date"], "decision_date")
    try:
        parsed_date = date.fromisoformat(decision_date)
    except ValueError as error:
        raise DecisionError("invalid_date", field="decision_date") from error
    if parsed_date.isoformat() != decision_date:
        _fail("invalid_date", "decision_date")
    disposition = _safe_text(root["disposition"], "disposition")
    if disposition not in DISPOSITIONS:
        _fail("invalid_disposition", "disposition")
    rationale = _safe_text(root["rationale"], "rationale", multiline=True)
    attribution = _safe_text(root["attribution"], "attribution")
    if attribution not in ATTRIBUTIONS:
        _fail("invalid_attribution", "attribution")
    maintainer_attested = root["maintainer_attested"]
    if type(maintainer_attested) is not bool:
        _fail("invalid_value", "maintainer_attested", "boolean")
    excerpt = _optional_text(root, "excerpt", multiline=True)

    use_issue_coordinates = root.get("use_issue_coordinates", False)
    if type(use_issue_coordinates) is not bool:
        _fail("invalid_value", "use_issue_coordinates", "boolean")
    applicability_ids = (
        ()
        if root.get("applicability_ids") is None
        else _id_list(root["applicability_ids"], "applicability_ids")
    )
    if use_issue_coordinates and applicability_ids:
        _fail("invalid_scope", "applicability_ids")

    guidance = None if root.get("guidance") is None else _guidance(root["guidance"])
    fixed_version = _optional_text(root, "fixed_version")
    fixed_revision = _optional_text(root, "fixed_revision")
    fixed_source = _optional_text(root, "fixed_source")
    fixed_values = (fixed_version, fixed_revision, fixed_source)
    if disposition != "fixed" and any(value is not None for value in fixed_values):
        _fail("invalid_fix", "disposition")
    if disposition == "fixed":
        if fixed_source is None:
            _fail("missing_field", "fixed_source")
        if (
            fixed_version is None
            and fixed_revision is None
            and not UNRELEASED_LOCATION.fullmatch(fixed_source)
        ):
            _fail("invalid_fix", "fixed_source")
    change = None if root.get("change") is None else _change(root["change"])

    canonical: dict[str, object] = {
        "issue_id": issue_id,
        "source_ref": source_ref,
        "decision_date": decision_date,
        "disposition": disposition,
        "rationale": rationale,
        "attribution": attribution,
        "maintainer_attested": maintainer_attested,
        "use_issue_coordinates": use_issue_coordinates,
        "applicability_ids": list(applicability_ids),
    }
    for key, value in (
        ("excerpt", excerpt),
        ("fixed_version", fixed_version),
        ("fixed_revision", fixed_revision),
        ("fixed_source", fixed_source),
    ):
        if value is not None:
            canonical[key] = value
    if guidance is not None:
        canonical["guidance"] = {
            "text": guidance.text,
            "use_issue_coordinates": guidance.use_issue_coordinates,
            "applicability_id": guidance.applicability_id,
        }
    if change is not None:
        canonical["change"] = {
            "kind": change.kind,
            "prior_decision_ids": list(change.prior_decision_ids),
        }
    canonical_json = json.dumps(canonical, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    retry_digest = hashlib.sha256(f"{issue_id}\0{canonical_json}".encode()).hexdigest()
    return DecisionInput(
        issue_id,
        source_ref,
        decision_date,
        disposition,
        rationale,
        attribution,
        maintainer_attested,
        excerpt,
        use_issue_coordinates,
        applicability_ids,
        guidance,
        fixed_version,
        fixed_revision,
        fixed_source,
        change,
        retry_digest,
    )


def read_decision_file(input_path: str | None) -> DecisionInput:
    """Read one decision from a path or stdin without exceeding the input bound."""
    try:
        if input_path is None or input_path == "-":
            raw = sys.stdin.buffer.read(MAX_DECISION_BYTES + 1)
        else:
            with Path(input_path).open("rb") as handle:
                raw = handle.read(MAX_DECISION_BYTES + 1)
    except (OSError, ValueError) as error:
        raise DecisionError(
            "input_unavailable", field="input", exit_code=ExitCode.RUNTIME
        ) from error
    return read_decision_input(raw)


def _screen(value: DecisionInput, profile_patterns: Sequence[str]) -> None:
    subjects = [
        ScanSubject("issue_id", value.issue_id),
        ScanSubject("source_ref", value.source_ref),
        ScanSubject("decision_date", value.decision_date),
        ScanSubject("disposition", value.disposition),
        ScanSubject("rationale", value.rationale),
        ScanSubject("attribution", value.attribution),
    ]
    subjects.extend(ScanSubject("applicability_ids", item) for item in value.applicability_ids)
    for name, text in (
        ("excerpt", value.excerpt),
        ("fixed_version", value.fixed_version),
        ("fixed_revision", value.fixed_revision),
        ("fixed_source", value.fixed_source),
        ("guidance.text", None if value.guidance is None else value.guidance.text),
    ):
        if text is not None:
            subjects.append(ScanSubject(name, text))
    if value.guidance is not None and value.guidance.applicability_id is not None:
        subjects.append(ScanSubject("guidance.applicability_id", value.guidance.applicability_id))
    if value.change is not None:
        subjects.append(ScanSubject("change.kind", value.change.kind))
        subjects.extend(
            ScanSubject("change.prior_decision_ids", item)
            for item in value.change.prior_decision_ids
        )
    try:
        findings = scan_strings(subjects, profile_patterns)
    except ScanError as error:
        raise DecisionError(
            "screening_failed", field="input", exit_code=ExitCode.RUNTIME
        ) from error
    if findings:
        raise DecisionError("content_rejected", field=findings[0].location)


def _issue_scope(connection: sqlite3.Connection, issue_id: str) -> _Scope:
    row = connection.execute(
        "SELECT dependency_version, dependency_revision FROM issues WHERE issue_id = ?",
        (issue_id,),
    ).fetchone()
    if row is None:
        _fail("unknown_issue", "issue_id")
    version = None if row[0] is None else str(row[0])
    revision = None if row[1] is None else str(row[1])
    if version is None and revision is None:
        _fail("invalid_scope", "use_issue_coordinates")
    return _Scope("issue_coordinates", None, version, revision, False)


def _id_scope(connection: sqlite3.Connection, issue_id: str, applicability_id: str) -> _Scope:
    row = connection.execute(
        "SELECT issue_id, dependency_version, dependency_revision, version_independent "
        "FROM issue_applicability WHERE id = ?",
        (applicability_id,),
    ).fetchone()
    if row is None:
        _fail("unknown_applicability", "applicability_ids")
    if str(row[0]) != issue_id:
        _fail("foreign_applicability", "applicability_ids")
    return _Scope(
        "applicability_id",
        applicability_id,
        None if row[1] is None else str(row[1]),
        None if row[2] is None else str(row[2]),
        bool(row[3]),
    )


def _event_scopes(connection: sqlite3.Connection, value: DecisionInput) -> tuple[_Scope, ...]:
    if value.use_issue_coordinates:
        return (_issue_scope(connection, value.issue_id),)
    return tuple(_id_scope(connection, value.issue_id, item) for item in value.applicability_ids)


def _guidance_scope(connection: sqlite3.Connection, value: DecisionInput) -> _Scope | None:
    guidance = value.guidance
    if guidance is None:
        return None
    if guidance.use_issue_coordinates:
        return _issue_scope(connection, value.issue_id)
    if guidance.applicability_id is None:
        _fail("invalid_scope", "guidance")
    return _id_scope(connection, value.issue_id, guidance.applicability_id)


def _canonical_scope(scopes: Sequence[_Scope]) -> tuple[tuple[str | None, str | None, bool], ...]:
    return tuple(sorted((scope.canonical() for scope in scopes), key=repr))


def _validate_change(
    connection: sqlite3.Connection,
    value: DecisionInput,
    scopes: tuple[_Scope, ...],
    *,
    authoritative: bool,
) -> None:
    change = value.change
    if change is None:
        return
    if not authoritative or not scopes:
        _fail("change_requires_authority", "change")
    expected = _canonical_scope(scopes)
    for prior_id in change.prior_decision_ids:
        row = connection.execute(
            "SELECT issue_id, authoritative FROM upstream_decisions WHERE decision_id = ?",
            (prior_id,),
        ).fetchone()
        if row is None:
            _fail("unknown_prior_decision", "change.prior_decision_ids")
        if str(row[0]) != value.issue_id or not bool(row[1]):
            _fail("foreign_prior_decision", "change.prior_decision_ids")
        prior_scopes = tuple(
            _Scope("snapshot", None, row[0], row[1], bool(row[2]))
            for row in connection.execute(
                "SELECT dependency_version, dependency_revision, version_independent "
                "FROM upstream_decision_applicability WHERE decision_id = ? ORDER BY position",
                (prior_id,),
            ).fetchall()
        )
        if _canonical_scope(prior_scopes) != expected:
            _fail("change_scope_mismatch", "change.prior_decision_ids")


def _replay(connection: sqlite3.Connection, digest: str) -> DecisionEvent | None:
    tables = {
        str(row[0])
        for row in connection.execute(
            "SELECT name FROM sqlite_schema WHERE type='table' AND name='upstream_decisions'"
        )
    }
    if not tables:
        return None
    row = connection.execute(
        "SELECT decision_id, issue_id, recorded_at, append_sequence, authoritative "
        "FROM upstream_decisions WHERE retry_digest = ?",
        (digest,),
    ).fetchone()
    if row is None:
        return None
    return DecisionEvent(str(row[0]), str(row[1]), str(row[2]), int(row[3]), bool(row[4]), True)


def _insert_scope(
    connection: sqlite3.Connection,
    decision_id: str,
    position: int,
    scope: _Scope,
) -> None:
    connection.execute(
        "INSERT INTO upstream_decision_applicability VALUES (?, ?, ?, ?, ?, ?, ?)",
        (
            decision_id,
            position,
            scope.origin_kind,
            scope.origin_id,
            scope.dependency_version,
            scope.dependency_revision,
            int(scope.version_independent),
        ),
    )
    if scope.origin_id is not None:
        connection.execute(
            "INSERT INTO upstream_decision_bindings VALUES (?, 'decision', ?, ?)",
            (decision_id, position, scope.origin_id),
        )


def record_decision(
    value: DecisionInput,
    db_path: Path | None,
    *,
    profile_patterns: Sequence[str] = (),
) -> DecisionEvent:
    """Screen and append one event inside an existing store's writer transaction."""
    _screen(value, profile_patterns)
    connection: sqlite3.Connection | None = None
    try:
        connection = open_existing_intake_db(db_path)
        if connection is None:
            raise DecisionError(
                "database_unavailable", field="database", exit_code=ExitCode.RUNTIME
            )
        with write_transaction(connection):
            replay = _replay(connection, value.retry_digest)
            if replay is not None:
                return replay
            schema_version = int(connection.execute("PRAGMA user_version").fetchone()[0])
            if schema_version < 2 and (
                value.applicability_ids
                or (value.guidance is not None and value.guidance.applicability_id is not None)
            ):
                _fail("unsupported_applicability", "applicability_ids")
            if schema_version < 3 and value.change is not None:
                _fail("unknown_prior_decision", "change.prior_decision_ids")
            issue_exists = connection.execute(
                "SELECT 1 FROM issues WHERE issue_id = ?", (value.issue_id,)
            ).fetchone()
            if issue_exists is None:
                _fail("unknown_issue", "issue_id")
            scopes = _event_scopes(connection, value)
            guidance_scope = _guidance_scope(connection, value)
            authoritative = bool(
                value.attribution == "maintainer_statement"
                and value.maintainer_attested
                and SPECIFIC_STATEMENT.fullmatch(value.source_ref)
            )
            _validate_change(connection, value, scopes, authoritative=authoritative)
            migrate_schema(connection)

            decision_id = str(uuid.uuid4())
            recorded_at = datetime.now(UTC).isoformat().replace("+00:00", "Z")
            append_sequence = int(
                connection.execute(
                    "SELECT coalesce(max(append_sequence), 0) + 1 "
                    "FROM upstream_decisions WHERE issue_id = ?",
                    (value.issue_id,),
                ).fetchone()[0]
            )
            connection.execute(
                "INSERT INTO upstream_decisions VALUES "
                "(?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    decision_id,
                    value.issue_id,
                    value.retry_digest,
                    value.source_ref,
                    value.decision_date,
                    recorded_at,
                    append_sequence,
                    value.attribution,
                    int(value.maintainer_attested),
                    int(authoritative),
                    value.disposition,
                    value.rationale,
                    value.excerpt,
                    value.fixed_version,
                    value.fixed_revision,
                    value.fixed_source,
                    None if value.change is None else value.change.kind,
                ),
            )
            for position, scope in enumerate(scopes):
                _insert_scope(connection, decision_id, position, scope)
            if value.guidance is not None and guidance_scope is not None:
                connection.execute(
                    "INSERT INTO upstream_decision_guidance VALUES (?, ?, ?, ?, ?, ?, ?)",
                    (
                        decision_id,
                        value.guidance.text,
                        guidance_scope.origin_kind,
                        guidance_scope.origin_id,
                        guidance_scope.dependency_version,
                        guidance_scope.dependency_revision,
                        int(guidance_scope.version_independent),
                    ),
                )
                if guidance_scope.origin_id is not None:
                    connection.execute(
                        "INSERT INTO upstream_decision_bindings VALUES (?, 'guidance', 0, ?)",
                        (decision_id, guidance_scope.origin_id),
                    )
            if value.change is not None:
                for position, prior_id in enumerate(value.change.prior_decision_ids):
                    connection.execute(
                        "INSERT INTO upstream_decision_changes VALUES (?, ?, ?)",
                        (decision_id, position, prior_id),
                    )
        return DecisionEvent(
            decision_id,
            value.issue_id,
            recorded_at,
            append_sequence,
            authoritative,
            False,
        )
    except DecisionError:
        raise
    except IntakeDatabaseError as error:
        runtime_reasons = {"database_unavailable", "database_busy"}
        raise DecisionError(
            error.reason,
            field="database",
            exit_code=(
                ExitCode.RUNTIME if error.reason in runtime_reasons else ExitCode.VALIDATION
            ),
        ) from error
    except sqlite3.Error as error:
        raise DecisionError(
            "database_unavailable", field="database", exit_code=ExitCode.RUNTIME
        ) from error
    finally:
        if connection is not None:
            connection.close()


def _table_exists(connection: sqlite3.Connection, name: str) -> bool:
    return (
        connection.execute(
            "SELECT 1 FROM sqlite_schema WHERE type='table' AND name=?", (name,)
        ).fetchone()
        is not None
    )


def _binding_live(
    connection: sqlite3.Connection,
    *,
    decision_id: str,
    binding_kind: str,
    scope_position: int,
    issue_id: str,
    origin_kind: str,
    origin_id: str | None,
    dependency_version: str | None,
    dependency_revision: str | None,
    version_independent: bool,
) -> bool:
    if origin_kind == "issue_coordinates":
        return True
    if origin_id is None:
        return False
    binding = connection.execute(
        "SELECT 1 FROM upstream_decision_bindings "
        "WHERE decision_id=? AND binding_kind=? AND scope_position=? AND origin_id=?",
        (decision_id, binding_kind, scope_position, origin_id),
    ).fetchone()
    if binding is None:
        return False
    current = connection.execute(
        "SELECT issue_id, dependency_version, dependency_revision, version_independent "
        "FROM issue_applicability WHERE id=?",
        (origin_id,),
    ).fetchone()
    return bool(
        current
        == (
            issue_id,
            dependency_version,
            dependency_revision,
            int(version_independent),
        )
    )


def _load_timeline_event(
    connection: sqlite3.Connection, row: Sequence[object]
) -> DecisionTimelineEvent:
    decision_id = str(row[0])
    issue_id = str(row[1])
    scopes: list[DecisionScope] = []
    for scope_row in connection.execute(
        "SELECT position, origin_kind, origin_id, dependency_version, "
        "dependency_revision, version_independent "
        "FROM upstream_decision_applicability WHERE decision_id=? ORDER BY position",
        (decision_id,),
    ):
        position = int(scope_row[0])
        origin_kind = str(scope_row[1])
        origin_id = None if scope_row[2] is None else str(scope_row[2])
        version = None if scope_row[3] is None else str(scope_row[3])
        revision = None if scope_row[4] is None else str(scope_row[4])
        independent = bool(scope_row[5])
        scopes.append(
            DecisionScope(
                version,
                revision,
                independent,
                _binding_live(
                    connection,
                    decision_id=decision_id,
                    binding_kind="decision",
                    scope_position=position,
                    issue_id=issue_id,
                    origin_kind=origin_kind,
                    origin_id=origin_id,
                    dependency_version=version,
                    dependency_revision=revision,
                    version_independent=independent,
                ),
            )
        )

    guidance_row = connection.execute(
        "SELECT guidance_text, origin_kind, origin_id, dependency_version, "
        "dependency_revision, version_independent "
        "FROM upstream_decision_guidance WHERE decision_id=?",
        (decision_id,),
    ).fetchone()
    guidance: str | None = None
    guidance_scope: DecisionScope | None = None
    if guidance_row is not None:
        guidance = str(guidance_row[0])
        origin_kind = str(guidance_row[1])
        origin_id = None if guidance_row[2] is None else str(guidance_row[2])
        version = None if guidance_row[3] is None else str(guidance_row[3])
        revision = None if guidance_row[4] is None else str(guidance_row[4])
        independent = bool(guidance_row[5])
        guidance_scope = DecisionScope(
            version,
            revision,
            independent,
            _binding_live(
                connection,
                decision_id=decision_id,
                binding_kind="guidance",
                scope_position=0,
                issue_id=issue_id,
                origin_kind=origin_kind,
                origin_id=origin_id,
                dependency_version=version,
                dependency_revision=revision,
                version_independent=independent,
            ),
        )
    prior_ids = tuple(
        str(change[0])
        for change in connection.execute(
            "SELECT prior_decision_id FROM upstream_decision_changes "
            "WHERE decision_id=? ORDER BY position",
            (decision_id,),
        )
    )
    return DecisionTimelineEvent(
        decision_id=decision_id,
        issue_id=issue_id,
        source_ref=str(row[2]),
        decision_date=str(row[3]),
        recorded_at=str(row[4]),
        append_sequence=int(str(row[5])),
        attribution=str(row[6]),
        authoritative=bool(row[7]),
        disposition=str(row[8]),
        rationale=str(row[9]),
        excerpt=None if row[10] is None else str(row[10]),
        fixed_version=None if row[11] is None else str(row[11]),
        fixed_revision=None if row[12] is None else str(row[12]),
        fixed_source=None if row[13] is None else str(row[13]),
        change_kind=None if row[14] is None else str(row[14]),
        prior_decision_ids=prior_ids,
        scopes=tuple(scopes),
        guidance=guidance,
        guidance_scope=guidance_scope,
    )


def load_decision_page(
    connection: sqlite3.Connection,
    issue_id: str,
    *,
    after: DecisionCursor | None = None,
    limit: int = 32,
) -> DecisionPage:
    """Load one issue-scoped keyset page without touching v1/v2-only tables."""
    if not 1 <= limit <= 32:
        raise DecisionError("invalid_page_limit", field="limit")
    if not _table_exists(connection, "upstream_decisions"):
        return DecisionPage((), None)
    if after is None:
        rows = connection.execute(
            "SELECT decision_id, issue_id, source_ref, decision_date, recorded_at, "
            "append_sequence, attribution, authoritative, disposition, rationale, excerpt, "
            "fixed_version, fixed_revision, fixed_source, change_kind "
            "FROM upstream_decisions WHERE issue_id=? "
            "ORDER BY decision_date, recorded_at, decision_id LIMIT ?",
            (issue_id, limit + 1),
        ).fetchall()
    else:
        if len(after) != 3 or not all(isinstance(item, str) for item in after):
            raise DecisionError("invalid_cursor", field="cursor")
        rows = connection.execute(
            "SELECT decision_id, issue_id, source_ref, decision_date, recorded_at, "
            "append_sequence, attribution, authoritative, disposition, rationale, excerpt, "
            "fixed_version, fixed_revision, fixed_source, change_kind "
            "FROM upstream_decisions WHERE issue_id=? AND "
            "(decision_date, recorded_at, decision_id) > (?, ?, ?) "
            "ORDER BY decision_date, recorded_at, decision_id LIMIT ?",
            (issue_id, *after, limit + 1),
        ).fetchall()
    has_more = len(rows) > limit
    selected = rows[:limit]
    events = tuple(_load_timeline_event(connection, row) for row in selected)
    next_cursor = (
        (events[-1].decision_date, events[-1].recorded_at, events[-1].decision_id)
        if has_more and events
        else None
    )
    return DecisionPage(events, next_cursor)


def iter_decision_timeline(
    connection: sqlite3.Connection, issue_id: str
) -> Iterator[DecisionTimelineEvent]:
    """Yield the full stable issue timeline through pages of at most 32 events."""
    cursor: DecisionCursor | None = None
    while True:
        page = load_decision_page(connection, issue_id, after=cursor)
        yield from page.events
        if page.next_cursor is None:
            return
        cursor = page.next_cursor


def _event_scope_applies(
    event: DecisionTimelineEvent,
    supplied_version: str | None,
    supplied_revision: str | None,
) -> bool:
    return any(
        scope.live
        and scope_applies(
            supplied_version=supplied_version,
            supplied_revision=supplied_revision,
            covered_version=scope.dependency_version,
            covered_revision=scope.dependency_revision,
            version_independent=scope.version_independent,
        )
        for scope in event.scopes
    )


def _fixed_event_relevant(
    event: DecisionTimelineEvent,
    supplied_version: str | None,
    supplied_revision: str | None,
) -> bool:
    if event.disposition != "fixed" or not any(scope.live for scope in event.scopes):
        return False
    return (
        (supplied_version is None and supplied_revision is None)
        or (supplied_version is not None and supplied_version == event.fixed_version)
        or (supplied_revision is not None and supplied_revision == event.fixed_revision)
    )


def _guidance_applies(
    event: DecisionTimelineEvent,
    supplied_version: str | None,
    supplied_revision: str | None,
) -> bool:
    scope = event.guidance_scope
    return bool(
        event.authoritative
        and event.guidance is not None
        and scope is not None
        and scope.live
        and scope_applies(
            supplied_version=supplied_version,
            supplied_revision=supplied_revision,
            covered_version=scope.dependency_version,
            covered_revision=scope.dependency_revision,
            version_independent=scope.version_independent,
        )
    )


def _screen_policy(
    event: DecisionTimelineEvent,
    guidance: str | None,
    profile_patterns: Sequence[str],
) -> str | None:
    if not profile_patterns:
        return guidance
    required = (
        ScanSubject("source_ref", event.source_ref),
        ScanSubject("rationale", event.rationale),
    )
    try:
        findings = scan_strings(required, profile_patterns)
    except ScanError as error:
        raise DecisionError(
            "output_screening_failed", field="policy", exit_code=ExitCode.RUNTIME
        ) from error
    if findings:
        raise DecisionError("output_screening_failed", field="policy", exit_code=ExitCode.RUNTIME)
    if guidance is None:
        return None
    try:
        return (
            None
            if scan_strings((ScanSubject("guidance", guidance),), profile_patterns)
            else guidance
        )
    except ScanError:
        return None


def evaluate_decision_policy(
    events: Iterable[DecisionTimelineEvent],
    *,
    supplied_version: str | None,
    supplied_revision: str | None,
    profile_patterns: Sequence[str] = (),
) -> PolicyResult:
    """Fold ordered decision evidence into one conflict-preserving current policy."""
    ordered = tuple(events)
    if not ordered:
        return PolicyResult("none", False, False, "no_sourced_history", timeline=())
    scoped = {
        event.decision_id
        for event in ordered
        if event.authoritative and _event_scope_applies(event, supplied_version, supplied_revision)
    }
    retired = {
        prior_id
        for event in ordered
        if event.decision_id in scoped and event.change_kind in CHANGE_KINDS
        for prior_id in event.prior_decision_ids
    }
    retired_scopes: dict[str, set[DecisionScope]] = {}
    for event in ordered:
        if event.authoritative and event.change_kind in CHANGE_KINDS:
            for prior_id in event.prior_decision_ids:
                retired_scopes.setdefault(prior_id, set()).update(
                    scope for scope in event.scopes if scope.live
                )

    active = [
        event
        for event in ordered
        if event.decision_id not in retired
        and (
            (
                event.decision_id in scoped
                and (event.disposition != "unclear" or event.change_kind == "resubmission_invited")
            )
            or (
                event.authoritative
                and event.change_kind != "resubmission_invited"
                and _fixed_event_relevant(event, supplied_version, supplied_revision)
                # Fixed-release and location queries can fall outside the affected scope.
                and any(
                    scope.live and scope not in retired_scopes.get(event.decision_id, ())
                    for scope in event.scopes
                )
            )
        )
    ]
    active_ids = {event.decision_id for event in active}
    timeline = tuple(
        DecisionSummary(
            event.decision_id,
            event.source_ref,
            event.decision_date,
            event.disposition,
            active=event.decision_id in active_ids,
            covers_coordinates=event.decision_id in active_ids and event.decision_id in scoped,
        )
        for event in ordered
    )
    guidance_events = [
        event
        for event in ordered
        if event.decision_id not in retired
        and _guidance_applies(event, supplied_version, supplied_revision)
    ]
    guidance_event = max(guidance_events, key=lambda event: event.append_sequence, default=None)
    guidance = None if guidance_event is None else guidance_event.guidance

    invitations = [event for event in active if event.change_kind == "resubmission_invited"]
    if invitations:
        selected = max(invitations, key=lambda event: event.append_sequence)
        guidance = _screen_policy(selected, guidance, profile_patterns)
        return PolicyResult(
            "reassessment",
            False,
            True,
            "resubmission_invited",
            selected.disposition,
            selected.source_ref,
            selected.decision_date,
            selected.rationale,
            "reassess_with_material_evidence",
            guidance=guidance,
            timeline=timeline,
            decision_id=selected.decision_id,
        )

    categories: dict[str, list[DecisionTimelineEvent]] = {}
    suppressing = {"duplicate", "intended_behavior", "wont_fix", "out_of_scope"}
    awaiting = {"insufficient_information", "cannot_reproduce", "unsupported_version"}
    for event in active:
        category = (
            "suppress"
            if event.disposition in suppressing
            else "await"
            if event.disposition in awaiting
            else "fixed"
            if event.disposition == "fixed"
            else "lead"
        )
        categories.setdefault(category, []).append(event)
    actionable_categories = [key for key in ("suppress", "await", "fixed") if key in categories]
    if len(actionable_categories) > 1:
        representatives = tuple(
            max(categories[key], key=lambda event: event.append_sequence)
            for key in actionable_categories
        )
        conflicts = tuple(
            DecisionSummary(
                event.decision_id,
                event.source_ref,
                event.decision_date,
                event.disposition,
                True,
            )
            for event in sorted(
                representatives,
                key=lambda item: (item.decision_date, item.recorded_at, item.decision_id),
            )
        )
        for representative in representatives:
            _screen_policy(representative, None, profile_patterns)
        return PolicyResult(
            "conflict",
            False,
            True,
            "conflicting_sourced_decisions",
            next_action="review_conflicting_sources",
            conflicts=conflicts,
            timeline=timeline,
        )
    if not actionable_categories:
        if guidance_event is not None:
            guidance = _screen_policy(guidance_event, guidance, profile_patterns)
            return PolicyResult(
                "guidance",
                False,
                True,
                "applicable_guidance",
                guidance_event.disposition,
                guidance_event.source_ref,
                guidance_event.decision_date,
                guidance_event.rationale,
                next_action="apply_local_guidance",
                guidance=guidance,
                timeline=timeline,
                decision_id=guidance_event.decision_id,
            )
        return PolicyResult(
            "lead",
            False,
            False,
            "non_authoritative_or_unclear_history",
            timeline=timeline,
        )

    category = actionable_categories[0]
    selected = max(categories[category], key=lambda event: event.append_sequence)
    guidance = _screen_policy(selected, guidance, profile_patterns)
    if category == "suppress":
        return PolicyResult(
            "suppress",
            True,
            True,
            "equivalent_sourced_disposition",
            selected.disposition,
            selected.source_ref,
            selected.decision_date,
            selected.rationale,
            "reuse_prior_decision",
            guidance=guidance,
            timeline=timeline,
            decision_id=selected.decision_id,
        )
    if category == "await":
        return PolicyResult(
            "await_material_evidence",
            False,
            True,
            "material_evidence_required",
            selected.disposition,
            selected.source_ref,
            selected.decision_date,
            selected.rationale,
            "collect_material_evidence",
            guidance=guidance,
            timeline=timeline,
            decision_id=selected.decision_id,
        )
    next_action = "inspect_fix_location"
    if selected.fixed_version is not None and supplied_version is not None:
        next_action = (
            "investigate_possible_regression"
            if supplied_version == selected.fixed_version
            else "upgrade_to_known_release"
        )
    elif (
        selected.fixed_revision is not None
        and supplied_revision is not None
        and supplied_revision == selected.fixed_revision
    ):
        next_action = "investigate_possible_regression"
    return PolicyResult(
        "fixed",
        False,
        True,
        "sourced_fix",
        selected.disposition,
        selected.source_ref,
        selected.decision_date,
        selected.rationale,
        next_action,
        guidance=guidance,
        fixed_version=selected.fixed_version,
        fixed_revision=selected.fixed_revision,
        fixed_source=selected.fixed_source,
        timeline=timeline,
        decision_id=selected.decision_id,
    )


def _technical_issue(evidence: Mapping[str, object]) -> dict[str, object]:
    target = evidence.get("target")
    target_map = target if isinstance(target, Mapping) else {}
    diagnostic = evidence.get("diagnostic")
    diagnostic_map = diagnostic if isinstance(diagnostic, Mapping) else {}
    target_name, target_ecosystem = normalize_target(
        target_map.get("name"), target_map.get("ecosystem")
    )
    return {
        "target_name": target_name,
        "target_ecosystem": target_ecosystem,
        "operation": evidence.get("operation"),
        "diagnostic_component": diagnostic_map.get("component"),
        "diagnostic_condition": diagnostic_map.get("condition"),
        "diagnostic_code": diagnostic_map.get("code"),
    }


def classify_material_change(
    prior_evidence: Mapping[str, object],
    submitted_evidence: Mapping[str, object],
    *,
    new_sourced_guidance: bool = False,
    possible_regression: bool = False,
    covered_by_prior_decision: bool = False,
) -> MaterialChange:
    """Classify only structured applicability, technical, and sourced changes."""
    reasons: list[str] = []
    prior_coordinates = (
        normalize_coordinate(prior_evidence.get("dependency_version")),
        normalize_coordinate(prior_evidence.get("dependency_revision")),
    )
    submitted_coordinates = (
        normalize_coordinate(submitted_evidence.get("dependency_version")),
        normalize_coordinate(submitted_evidence.get("dependency_revision")),
    )
    if prior_coordinates != submitted_coordinates and not covered_by_prior_decision:
        reasons.append("applicability_changed")
    if possible_regression:
        reasons.append("possible_regression")
    strong, _ = technical_match(submitted_evidence, _technical_issue(prior_evidence))
    prior_strong, _ = technical_match(prior_evidence, _technical_issue(prior_evidence))
    if prior_strong and not strong:
        reasons.append("technical_failure_changed")
    if new_sourced_guidance:
        reasons.append("new_sourced_guidance")
    if not reasons:
        reasons.append("no_material_change")
    return MaterialChange(reasons != ["no_material_change"], tuple(reasons))
