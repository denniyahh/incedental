"""Transactional observation replay, matching, and persistence."""

import json
import sqlite3
import uuid
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime

from incedental.intake_db import APPLICATION_ID, DATABASE_SCHEMA_VERSION

RECEIPT_SCHEMA_VERSION = 1


class IntakeStoreError(Exception):
    """A validated submission cannot be accepted by the current store."""

    def __init__(self, code: str, *, field: str | None = None) -> None:
        super().__init__(code)
        self.code = code
        self.field = field


@dataclass(frozen=True, slots=True)
class IntakeReceipt:
    """The immutable machine-readable result of one accepted observation."""

    observation_id: str
    status: str
    issue_id: str | None = None
    pending_reason: str | None = None
    candidates: tuple[str, ...] = ()
    next_action: str | None = None

    def as_dict(self) -> dict[str, object]:
        result: dict[str, object] = {
            "schema_version": RECEIPT_SCHEMA_VERSION,
            "observation_id": self.observation_id,
            "status": self.status,
        }
        if self.issue_id is not None:
            result["issue_id"] = self.issue_id
        else:
            result.update(
                pending_reason=self.pending_reason,
                candidates=list(self.candidates),
                next_action=self.next_action,
            )
        return result

    def to_bytes(self) -> bytes:
        return (
            json.dumps(self.as_dict(), separators=(",", ":"), ensure_ascii=True) + "\n"
        ).encode()


@dataclass(frozen=True, slots=True)
class StoreResult:
    """A receipt selected under the writer lock and whether it was replayed."""

    receipt: bytes
    replayed: bool


def _text(value: object) -> str | None:
    return value if isinstance(value, str) else None


def _mapping(value: object) -> Mapping[str, object]:
    return value if isinstance(value, Mapping) else {}


def lookup_submission(
    connection: sqlite3.Connection, submission_key: str
) -> tuple[str, bytes] | None:
    """Return the stored caller hash and exact receipt for one key."""
    row = connection.execute(
        "SELECT caller_hash, receipt_json FROM observations WHERE submission_key = ?",
        (submission_key,),
    ).fetchone()
    if row is None:
        return None
    return (str(row[0]), bytes(row[1]))


def inspect_submission(
    connection: sqlite3.Connection, submission_key: str
) -> tuple[str, bytes] | None:
    """Inspect one existing supported store in a short read-only snapshot."""
    connection.execute("BEGIN")
    try:
        application_id = int(connection.execute("PRAGMA application_id").fetchone()[0])
        version = int(connection.execute("PRAGMA user_version").fetchone()[0])
        table_count = int(
            connection.execute(
                "SELECT count(*) FROM sqlite_schema "
                "WHERE type = 'table' AND name NOT LIKE 'sqlite_%'"
            ).fetchone()[0]
        )
        if application_id == 0 and version == 0 and table_count == 0:
            return None
        if application_id != APPLICATION_ID:
            raise IntakeStoreError("foreign_database", field="database")
        if version != DATABASE_SCHEMA_VERSION:
            raise IntakeStoreError("unsupported_schema", field="database")
        return lookup_submission(connection, submission_key)
    finally:
        connection.execute("COMMIT")


def _pending_reason(observation: Mapping[str, object]) -> str | None:
    target = observation.get("target")
    diagnostic = _mapping(observation.get("diagnostic"))
    if target is None:
        return "unknown_target"
    if not _text(observation.get("operation")):
        return "incomplete_evidence"
    if not _text(diagnostic.get("component")) or not _text(diagnostic.get("condition")):
        return "incomplete_evidence"
    if not _text(observation.get("dependency_version")):
        return "uncertain_version"
    if observation.get("issue_ref") is not None:
        return "unresolved_reference"
    return None


def _match_candidates(
    connection: sqlite3.Connection, observation: Mapping[str, object]
) -> list[tuple[str, str]]:
    """Return deterministic exact candidates considered for this observation."""
    target = _mapping(observation.get("target"))
    diagnostic = _mapping(observation.get("diagnostic"))
    component = _text(diagnostic.get("component"))
    condition = _text(diagnostic.get("condition"))
    if component is None or condition is None:
        return []
    rows = connection.execute(
        """
        SELECT issue_id, diagnostic_code
        FROM issues
        WHERE target_name = ?
          AND target_ecosystem IS ?
          AND operation = ?
          AND diagnostic_component = ?
          AND diagnostic_condition = ?
          AND dependency_version IS ?
          AND dependency_revision IS ?
        ORDER BY issue_id
        """,
        (
            _text(target.get("name")),
            _text(target.get("ecosystem")),
            _text(observation.get("operation")),
            component.strip(),
            condition.strip(),
            _text(observation.get("dependency_version")),
            _text(observation.get("dependency_revision")),
        ),
    ).fetchall()
    supplied_code = _text(diagnostic.get("code"))
    return [
        (str(issue_id), "strong_diagnostic")
        for issue_id, stored_code in rows
        if supplied_code is None or stored_code is None or supplied_code == stored_code
    ]


def submit_observation(
    connection: sqlite3.Connection,
    observation: Mapping[str, object],
    *,
    caller_hash: str,
    caller_json: str,
    screen_receipt: Callable[[bytes], None],
) -> StoreResult:
    """Replay or persist one observation while the caller holds a writer transaction."""
    submission_key = str(observation["submission_key"])
    stored = lookup_submission(connection, submission_key)
    if stored is not None:
        stored_hash, receipt = stored
        if stored_hash != caller_hash:
            raise IntakeStoreError("submission_key_conflict", field="submission_key")
        return StoreResult(receipt, True)

    observation_id = str(uuid.uuid4())
    accepted_at = datetime.now(UTC).isoformat().replace("+00:00", "Z")
    pending_reason = _pending_reason(observation)
    candidates: list[tuple[str, str]] = []
    issue_id: str | None = None
    status = "pending"
    if pending_reason is None:
        candidates = _match_candidates(connection, observation)
        if len(candidates) == 1:
            issue_id = candidates[0][0]
            status = "recurrence"
        elif candidates:
            pending_reason = "ambiguous_match"
        else:
            target = _mapping(observation["target"])
            diagnostic = _mapping(observation["diagnostic"])
            issue_id = str(uuid.uuid4())
            connection.execute(
                """
                INSERT INTO issues (
                    issue_id, target_name, target_ecosystem, operation,
                    diagnostic_component, diagnostic_condition, diagnostic_code,
                    dependency_version, dependency_revision, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    issue_id,
                    target["name"],
                    target.get("ecosystem"),
                    observation["operation"],
                    str(diagnostic["component"]).strip(),
                    str(diagnostic["condition"]).strip(),
                    diagnostic.get("code"),
                    observation.get("dependency_version"),
                    observation.get("dependency_revision"),
                    accepted_at,
                ),
            )
            status = "created"

    receipt = IntakeReceipt(
        observation_id=observation_id,
        status=status,
        issue_id=issue_id,
        pending_reason=pending_reason,
        candidates=tuple(issue for issue, _ in candidates[:32]),
        next_action="reconcile_observation" if issue_id is None else None,
    ).to_bytes()
    screen_receipt(receipt)

    target = _mapping(observation.get("target"))
    diagnostic = _mapping(observation.get("diagnostic"))
    project = _mapping(observation.get("project"))
    project_sources = _mapping(observation.get("_project_sources"))
    connection.execute(
        """
        INSERT INTO observations (
            observation_id, submission_key, caller_hash, caller_json, receipt_json,
            issue_id, accepted_at, title, observed_behavior, expected_behavior,
            reproduction, diagnostic_text, workaround, external_links_json,
            dependency_version, dependency_revision, agent, target_name,
            target_ecosystem, project_name, project_repository, project_revision,
            project_name_source, project_repository_source, project_revision_source
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            observation_id,
            submission_key,
            caller_hash,
            caller_json,
            receipt,
            issue_id,
            accepted_at,
            observation["title"],
            observation["observed_behavior"],
            observation.get("expected_behavior"),
            observation.get("reproduction"),
            diagnostic.get("text"),
            observation.get("workaround"),
            json.dumps(observation.get("external_links", []), separators=(",", ":")),
            observation.get("dependency_version"),
            observation.get("dependency_revision"),
            observation.get("agent"),
            target.get("name"),
            target.get("ecosystem"),
            project.get("name"),
            project.get("repository"),
            project.get("revision"),
            project_sources.get("name"),
            project_sources.get("repository"),
            project_sources.get("revision"),
        ),
    )
    for rank, (candidate_id, reason) in enumerate(candidates):
        connection.execute(
            "INSERT INTO match_candidates (observation_id, issue_id, rank, reason) "
            "VALUES (?, ?, ?, ?)",
            (observation_id, candidate_id, rank, reason),
        )
    publishable = _text(observation.get("publishable_text"))
    if publishable is not None:
        connection.execute(
            "INSERT INTO publishable_texts (observation_id, text) VALUES (?, ?)",
            (observation_id, publishable),
        )
    return StoreResult(receipt, False)
