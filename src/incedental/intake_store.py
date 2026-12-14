"""Transactional observation replay, matching, and persistence."""

import json
import sqlite3
import uuid
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime

from incedental.intake_db import APPLICATION_ID, DATABASE_SCHEMA_VERSION
from incedental.intake_match import (
    ApplicabilityEvidence,
    IssueCandidate,
    MatchDecision,
    complete_distinct_evidence,
    diagnostic_codes_conflict,
    has_dependency_coordinate,
    normalize_repository,
    normalize_target,
    resolve_match,
    technical_match,
    version_applies,
)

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
    candidates: tuple[IssueCandidate, ...] = ()
    next_action: str | None = None
    guidance: tuple[str, str] | None = None

    def as_dict(self) -> dict[str, object]:
        result: dict[str, object] = {
            "schema_version": RECEIPT_SCHEMA_VERSION,
            "observation_id": self.observation_id,
            "status": self.status,
        }
        if self.issue_id is not None:
            result["issue_id"] = self.issue_id
            if self.guidance is not None:
                result["guidance"] = {
                    "disposition": self.guidance[0],
                    "text": self.guidance[1],
                }
        else:
            result.update(
                pending_reason=self.pending_reason,
                candidates=[
                    {
                        "issue_id": candidate.issue_id,
                        "reason_codes": list(candidate.reason_codes),
                    }
                    for candidate in self.candidates[:5]
                ],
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


@dataclass(frozen=True, slots=True)
class MatchSelection:
    """One complete or explicitly incomplete read-only association selection."""

    decision: MatchDecision
    issues: Mapping[str, Mapping[str, object]]
    has_more: bool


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
        if version < 1 or version > DATABASE_SCHEMA_VERSION:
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
    if not has_dependency_coordinate(observation):
        return "uncertain_version"
    return None


def _issue_rows(
    connection: sqlite3.Connection,
    observation: Mapping[str, object] | None = None,
    *,
    candidate_limit: int | None = None,
) -> tuple[dict[str, dict[str, object]], bool]:
    columns = (
        "issue_id",
        "target_name",
        "target_ecosystem",
        "operation",
        "diagnostic_component",
        "diagnostic_condition",
        "diagnostic_code",
        "dependency_version",
        "dependency_revision",
    )
    target_name: str | None = None
    target_ecosystem: str | None = None
    if observation is not None:
        target = _mapping(observation.get("target"))
        target_name, target_ecosystem = normalize_target(
            target.get("name"), target.get("ecosystem")
        )
    select = (
        "SELECT issue_id, target_name, target_ecosystem, operation, "
        "diagnostic_component, diagnostic_condition, diagnostic_code, "
        "dependency_version, dependency_revision FROM issues"
    )
    if target_name is not None and target_ecosystem is not None:
        if candidate_limit is None:
            rows = connection.execute(
                select + " WHERE target_name = ? AND target_ecosystem = ? ORDER BY issue_id",
                (target_name, target_ecosystem),
            ).fetchall()
        else:
            rows = connection.execute(
                select
                + " WHERE target_name = ? AND target_ecosystem = ? ORDER BY issue_id LIMIT ?",
                (target_name, target_ecosystem, candidate_limit + 1),
            ).fetchall()
    elif target_name is not None:
        if candidate_limit is None:
            rows = connection.execute(
                select + " WHERE target_name = ? ORDER BY issue_id",
                (target_name,),
            ).fetchall()
        else:
            rows = connection.execute(
                select + " WHERE target_name = ? ORDER BY issue_id LIMIT ?",
                (target_name, candidate_limit + 1),
            ).fetchall()
    elif candidate_limit is None:
        rows = connection.execute(select + " ORDER BY issue_id").fetchall()
    else:
        rows = connection.execute(
            select + " ORDER BY issue_id LIMIT ?", (candidate_limit + 1,)
        ).fetchall()
    has_more = candidate_limit is not None and len(rows) > candidate_limit
    if candidate_limit is not None:
        rows = rows[:candidate_limit]
    return (
        {str(row[0]): dict(zip(columns, row, strict=True)) for row in rows},
        has_more,
    )


def _has_table(connection: sqlite3.Connection, table: str) -> bool:
    return (
        connection.execute(
            "SELECT 1 FROM sqlite_schema WHERE type = 'table' AND name = ?",
            (table,),
        ).fetchone()
        is not None
    )


def _applicability_rows(
    connection: sqlite3.Connection, issue_id: str
) -> tuple[ApplicabilityEvidence, ...]:
    if not _has_table(connection, "issue_applicability"):
        return ()
    return tuple(
        ApplicabilityEvidence(
            applicability_id=str(row[0]),
            dependency_version=_text(row[1]),
            dependency_revision=_text(row[2]),
            version_independent=bool(row[3]),
        )
        for row in connection.execute(
            "SELECT id, dependency_version, dependency_revision, version_independent "
            "FROM issue_applicability WHERE issue_id = ? ORDER BY id",
            (issue_id,),
        ).fetchall()
    )


def _is_applicable(
    connection: sqlite3.Connection,
    observation: Mapping[str, object],
    issue: Mapping[str, object],
    applicability_predicate: Callable[..., bool],
) -> bool:
    return bool(
        applicability_predicate(
            supplied_version=_text(observation.get("dependency_version")),
            supplied_revision=_text(observation.get("dependency_revision")),
            issue_version=_text(issue.get("dependency_version")),
            issue_revision=_text(issue.get("dependency_revision")),
            applicability=_applicability_rows(connection, str(issue["issue_id"])),
        )
    )


def _candidate(
    connection: sqlite3.Connection,
    observation: Mapping[str, object],
    issue: Mapping[str, object],
    *,
    reasons: tuple[str, ...],
    referenced: bool = False,
    applicability_predicate: Callable[..., bool] = version_applies,
) -> IssueCandidate:
    strong, _ = technical_match(observation, issue)
    applicable = _is_applicable(connection, observation, issue, applicability_predicate)
    reason_codes = reasons + (() if applicable else ("applicability_uncovered",))
    return IssueCandidate(
        issue_id=str(issue["issue_id"]),
        reason_codes=reason_codes,
        applicable=applicable,
        strong=strong,
        referenced=referenced,
    )


def _reference_candidates(
    connection: sqlite3.Connection,
    observation: Mapping[str, object],
    issues: Mapping[str, Mapping[str, object]],
    *,
    candidate_limit: int | None,
    applicability_predicate: Callable[..., bool],
) -> tuple[IssueCandidate, ...]:
    reference = _mapping(observation.get("issue_ref"))
    repository = normalize_repository(reference.get("repository"))
    number = reference.get("number")
    if repository is None or type(number) is not int:
        return ()
    if not _has_table(connection, "issue_links"):
        return ()
    if candidate_limit is None:
        link_rows = connection.execute(
            "SELECT issue_id, repository FROM issue_links WHERE issue_number = ? ORDER BY issue_id",
            (number,),
        )
    else:
        link_rows = connection.execute(
            "SELECT issue_id, repository FROM issue_links WHERE issue_number = ? "
            "ORDER BY issue_id LIMIT ?",
            (number, candidate_limit + 1),
        )
    linked_ids = {
        issue_id
        for issue_id, stored_repository in link_rows
        if normalize_repository(stored_repository) == repository
    }
    return tuple(
        _candidate(
            connection,
            observation,
            issues[issue_id],
            reasons=("reference_match",),
            referenced=True,
            applicability_predicate=applicability_predicate,
        )
        for issue_id in sorted(linked_ids)
        if issue_id in issues
    )


def _cached_candidate_ids(
    connection: sqlite3.Connection,
    observation: Mapping[str, object],
    *,
    candidate_limit: int | None,
) -> tuple[set[str], bool]:
    result: set[str] = set()
    if candidate_limit is None:
        rows = connection.execute(
            "SELECT mc.issue_id, o.caller_json FROM match_candidates mc "
            "JOIN observations o ON o.observation_id = mc.observation_id "
            "JOIN issues i ON i.issue_id = mc.issue_id "
            "ORDER BY mc.issue_id, o.observation_id"
        ).fetchall()
    else:
        rows = connection.execute(
            "SELECT mc.issue_id, o.caller_json FROM match_candidates mc "
            "JOIN observations o ON o.observation_id = mc.observation_id "
            "JOIN issues i ON i.issue_id = mc.issue_id "
            "ORDER BY mc.issue_id, o.observation_id LIMIT ?",
            (candidate_limit + 1,),
        ).fetchall()
    has_more = candidate_limit is not None and len(rows) > candidate_limit
    if candidate_limit is not None:
        rows = rows[:candidate_limit]
    for issue_id, caller_json in rows:
        try:
            historical = json.loads(str(caller_json))
        except json.JSONDecodeError, TypeError, ValueError:
            continue
        if not isinstance(historical, Mapping):
            continue
        historical_target = _mapping(historical.get("target"))
        historical_diagnostic = _mapping(historical.get("diagnostic"))
        evidence_issue: dict[str, object] = {
            "target_name": historical_target.get("name"),
            "target_ecosystem": historical_target.get("ecosystem"),
            "operation": historical.get("operation"),
            "diagnostic_component": historical_diagnostic.get("component"),
            "diagnostic_condition": historical_diagnostic.get("condition"),
            "diagnostic_code": historical_diagnostic.get("code"),
        }
        strong, plausible = technical_match(observation, evidence_issue)
        if strong or plausible:
            result.add(str(issue_id))
    return result, has_more


def _fingerprint_candidates(
    connection: sqlite3.Connection,
    observation: Mapping[str, object],
    issues: Mapping[str, Mapping[str, object]] | None = None,
    cached_ids: set[str] | None = None,
    *,
    applicability_predicate: Callable[..., bool] = version_applies,
) -> tuple[IssueCandidate, ...]:
    if issues is None:
        issues, _ = _issue_rows(connection)
    if cached_ids is None:
        cached_ids, _ = _cached_candidate_ids(
            connection,
            observation,
            candidate_limit=None,
        )
    result: list[IssueCandidate] = []
    diagnostic = _mapping(observation.get("diagnostic"))
    code = _text(diagnostic.get("code"))
    code_only = (
        code is not None
        and _text(observation.get("operation")) is None
        and _text(diagnostic.get("component")) is None
        and _text(diagnostic.get("condition")) is None
    )
    for issue_id, issue in issues.items():
        strong, plausible = technical_match(observation, issue)
        if code_only and code == _text(issue.get("diagnostic_code")):
            result.append(
                _candidate(
                    connection,
                    observation,
                    issue,
                    reasons=("diagnostic_code",),
                    applicability_predicate=applicability_predicate,
                )
            )
            continue
        if not plausible and issue_id not in cached_ids:
            continue
        reasons: list[str] = []
        if strong:
            reasons.append("strong_fingerprint")
        elif plausible:
            reasons.append("partial_fingerprint")
        if issue_id in cached_ids:
            reasons.append("cached_evidence")
        if not reasons:
            continue
        result.append(
            _candidate(
                connection,
                observation,
                issue,
                reasons=tuple(reasons),
                applicability_predicate=applicability_predicate,
            )
        )
    return tuple(result)


def _reference_contradicted(
    connection: sqlite3.Connection,
    observation: Mapping[str, object],
    reference_candidates: tuple[IssueCandidate, ...],
    issues: Mapping[str, Mapping[str, object]],
) -> bool:
    if len(reference_candidates) != 1:
        return False
    issue = issues.get(reference_candidates[0].issue_id)
    if issue is None:
        return True

    target = _mapping(observation.get("target"))
    supplied_target = normalize_target(
        target.get("name"), target.get("ecosystem") or issue.get("target_ecosystem")
    )
    issue_target = normalize_target(issue.get("target_name"), issue.get("target_ecosystem"))
    if supplied_target[0] is not None and supplied_target[0] != issue_target[0]:
        return True
    if supplied_target[1] is not None and supplied_target[1] != issue_target[1]:
        return True

    diagnostic = _mapping(observation.get("diagnostic"))
    if diagnostic_codes_conflict(diagnostic.get("code"), issue.get("diagnostic_code")):
        return True
    supplied_identity = (
        (observation.get("operation"), issue.get("operation")),
        (diagnostic.get("component"), issue.get("diagnostic_component")),
        (diagnostic.get("condition"), issue.get("diagnostic_condition")),
    )
    return any(
        isinstance(supplied, str)
        and supplied.replace("\r\n", "\n").replace("\r", "\n").strip()
        != (
            stored.replace("\r\n", "\n").replace("\r", "\n").strip()
            if isinstance(stored, str)
            else None
        )
        for supplied, stored in supplied_identity
    )


def select_match(
    connection: sqlite3.Connection,
    observation: Mapping[str, object],
    *,
    candidate_limit: int | None,
    applicability_predicate: Callable[..., bool] = version_applies,
) -> MatchSelection:
    """Select a match without writes, preserving whether bounded evidence overflowed."""
    issues, issue_overflow = _issue_rows(
        connection,
        observation if candidate_limit is not None else None,
        candidate_limit=candidate_limit,
    )
    cached_ids, cached_overflow = _cached_candidate_ids(
        connection,
        observation,
        candidate_limit=candidate_limit,
    )
    reference_supplied = observation.get("issue_ref") is not None
    reference_candidates = _reference_candidates(
        connection,
        observation,
        issues,
        candidate_limit=candidate_limit,
        applicability_predicate=applicability_predicate,
    )
    fingerprint_candidates = _fingerprint_candidates(
        connection,
        observation,
        issues,
        cached_ids,
        applicability_predicate=applicability_predicate,
    )
    base_pending_reason = _pending_reason(observation)
    if base_pending_reason is None:
        if any(candidate.strong for candidate in fingerprint_candidates):
            base_pending_reason = "uncertain_version"
        else:
            base_pending_reason = "incomplete_evidence"
    decision = resolve_match(
        reference_supplied=reference_supplied,
        reference_candidates=reference_candidates,
        fingerprint_candidates=fingerprint_candidates,
        reference_contradicted=_reference_contradicted(
            connection, observation, reference_candidates, issues
        ),
        complete_evidence=complete_distinct_evidence(observation),
        incomplete_reason=base_pending_reason,
    )
    has_more = issue_overflow or cached_overflow
    if has_more:
        decision = MatchDecision(None, "incomplete_evidence", decision.candidates)
    return MatchSelection(decision=decision, issues=issues, has_more=has_more)


def _guidance(
    connection: sqlite3.Connection,
    issue_id: str,
    observation: Mapping[str, object],
) -> tuple[str, str] | None:
    rows = connection.execute(
        "SELECT g.disposition, g.guidance_text, a.id, a.dependency_version, "
        "a.dependency_revision, a.version_independent "
        "FROM issue_guidance g JOIN issue_applicability a "
        "ON a.id = g.applicability_id AND a.issue_id = g.issue_id "
        "WHERE g.issue_id = ? ORDER BY a.id",
        (issue_id,),
    ).fetchall()
    for disposition, text, applicability_id, version, revision, independent in rows:
        evidence = ApplicabilityEvidence(
            str(applicability_id), _text(version), _text(revision), bool(independent)
        )
        if version_applies(
            supplied_version=_text(observation.get("dependency_version")),
            supplied_revision=_text(observation.get("dependency_revision")),
            issue_version=None,
            issue_revision=None,
            applicability=(evidence,),
        ):
            return (str(disposition), str(text))
    return None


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
    decision = select_match(
        connection,
        observation,
        candidate_limit=None,
    ).decision
    candidates = decision.candidates
    pending_reason = decision.pending_reason
    issue_id: str | None = None
    status = "pending"
    if decision.issue_id is not None:
        issue_id = decision.issue_id
        status = "recurrence"
    elif pending_reason is None:
        target = _mapping(observation["target"])
        diagnostic = _mapping(observation["diagnostic"])
        normalized_name, normalized_ecosystem = normalize_target(
            target.get("name"), target.get("ecosystem")
        )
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
                normalized_name,
                normalized_ecosystem,
                str(observation["operation"]).replace("\r\n", "\n").strip(),
                str(diagnostic["component"]).replace("\r\n", "\n").strip(),
                str(diagnostic["condition"]).replace("\r\n", "\n").strip(),
                diagnostic.get("code"),
                observation.get("dependency_version"),
                observation.get("dependency_revision"),
                accepted_at,
            ),
        )
        status = "created"

    guidance = (
        _guidance(connection, issue_id, observation)
        if status == "recurrence" and issue_id is not None
        else None
    )
    receipt_model = IntakeReceipt(
        observation_id=observation_id,
        status=status,
        issue_id=issue_id,
        pending_reason=pending_reason,
        candidates=candidates,
        next_action="reconcile_observation" if issue_id is None else None,
        guidance=guidance,
    )
    receipt = receipt_model.to_bytes()
    try:
        screen_receipt(receipt)
    except Exception:
        if guidance is None:
            raise
        receipt_model = IntakeReceipt(
            observation_id=observation_id,
            status=status,
            issue_id=issue_id,
            pending_reason=pending_reason,
            candidates=candidates,
            next_action="reconcile_observation" if issue_id is None else None,
        )
        receipt = receipt_model.to_bytes()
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
    for rank, candidate in enumerate(candidates):
        connection.execute(
            "INSERT INTO match_candidates (observation_id, issue_id, rank, reason) "
            "VALUES (?, ?, ?, ?)",
            (
                observation_id,
                candidate.issue_id,
                rank,
                json.dumps(list(candidate.reason_codes), separators=(",", ":")),
            ),
        )
    publishable = _text(observation.get("publishable_text"))
    if publishable is not None:
        connection.execute(
            "INSERT INTO publishable_texts (observation_id, text) VALUES (?, ?)",
            (observation_id, publishable),
        )
    return StoreResult(receipt, False)
