"""Strict, screened, append-only upstream decision recording."""

import hashlib
import json
import re
import sqlite3
import sys
import unicodedata
import uuid
from collections.abc import Mapping, Sequence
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
