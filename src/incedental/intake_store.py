"""Transactional observation replay, matching, and persistence."""

import json
import sqlite3
import uuid
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime

from incedental.decisions import (
    DecisionTimelineEvent,
    PolicyResult,
    classify_material_change,
    evaluate_decision_policy,
    iter_decision_timeline,
)
from incedental.intake_db import APPLICATION_ID, DATABASE_SCHEMA_VERSION
from incedental.intake_match import (
    ApplicabilityEvidence,
    IssueCandidate,
    MatchDecision,
    complete_distinct_evidence,
    diagnostic_codes_conflict,
    has_dependency_coordinate,
    normalize_coordinate,
    normalize_repository,
    normalize_target,
    ordered_candidates,
    resolve_match,
    technical_match,
    version_applies,
)

RECEIPT_SCHEMA_VERSION = 1
POLICY_RECEIPT_SCHEMA_VERSION = 2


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
    policy_snapshot: Mapping[str, object] | None = None
    prior_decision: Mapping[str, object] | None = None
    raw: bytes | None = None

    def as_dict(self) -> dict[str, object]:
        result: dict[str, object] = {
            "schema_version": (
                POLICY_RECEIPT_SCHEMA_VERSION
                if self.policy_snapshot is not None or self.prior_decision is not None
                else RECEIPT_SCHEMA_VERSION
            ),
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
        if self.policy_snapshot is not None:
            result["policy_snapshot"] = dict(self.policy_snapshot)
        if self.prior_decision is not None:
            result["prior_decision"] = dict(self.prior_decision)
        return result

    def to_bytes(self) -> bytes:
        if self.raw is not None:
            return self.raw
        return (
            json.dumps(self.as_dict(), separators=(",", ":"), ensure_ascii=True) + "\n"
        ).encode()

    @classmethod
    def from_bytes(cls, raw: bytes) -> IntakeReceipt:
        """Parse a supported receipt while retaining its authoritative stored bytes."""
        try:
            document = json.loads(raw)
        except (UnicodeDecodeError, json.JSONDecodeError, ValueError) as error:
            raise IntakeStoreError("invalid_receipt", field="receipt") from error
        if not isinstance(document, Mapping):
            raise IntakeStoreError("invalid_receipt", field="receipt")
        schema = document.get("schema_version")
        if schema not in {RECEIPT_SCHEMA_VERSION, POLICY_RECEIPT_SCHEMA_VERSION}:
            raise IntakeStoreError("unsupported_receipt", field="receipt")
        observation_id = document.get("observation_id")
        status = document.get("status")
        if not isinstance(observation_id, str) or status not in {
            "created",
            "recurrence",
            "pending",
        }:
            raise IntakeStoreError("invalid_receipt", field="receipt")
        candidates_value = document.get("candidates", [])
        if not isinstance(candidates_value, list):
            raise IntakeStoreError("invalid_receipt", field="receipt")
        candidates: list[IssueCandidate] = []
        for value in candidates_value:
            if not isinstance(value, Mapping):
                raise IntakeStoreError("invalid_receipt", field="receipt")
            issue_id = value.get("issue_id")
            reasons = value.get("reason_codes")
            if (
                not isinstance(issue_id, str)
                or not isinstance(reasons, list)
                or not all(isinstance(reason, str) for reason in reasons)
            ):
                raise IntakeStoreError("invalid_receipt", field="receipt")
            candidates.append(IssueCandidate(issue_id, tuple(reasons), False, False))
        guidance_value = document.get("guidance")
        guidance: tuple[str, str] | None = None
        if guidance_value is not None:
            if not isinstance(guidance_value, Mapping):
                raise IntakeStoreError("invalid_receipt", field="receipt")
            disposition = guidance_value.get("disposition")
            text = guidance_value.get("text")
            if not isinstance(disposition, str) or not isinstance(text, str):
                raise IntakeStoreError("invalid_receipt", field="receipt")
            guidance = (disposition, text)
        policy = document.get("policy_snapshot")
        prior = document.get("prior_decision")
        if schema == POLICY_RECEIPT_SCHEMA_VERSION:
            if (policy is None) == (prior is None):
                raise IntakeStoreError("invalid_receipt", field="receipt")
            if policy is not None and not _valid_policy_snapshot(policy):
                raise IntakeStoreError("invalid_receipt", field="receipt")
            if prior is not None and not _valid_prior_decision(prior):
                raise IntakeStoreError("invalid_receipt", field="receipt")
        elif policy is not None or prior is not None:
            raise IntakeStoreError("invalid_receipt", field="receipt")
        return cls(
            observation_id=observation_id,
            status=status,
            issue_id=_text(document.get("issue_id")),
            pending_reason=_text(document.get("pending_reason")),
            candidates=tuple(candidates),
            next_action=_text(document.get("next_action")),
            guidance=guidance,
            policy_snapshot=policy if isinstance(policy, Mapping) else None,
            prior_decision=prior if isinstance(prior, Mapping) else None,
            raw=raw,
        )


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


def _valid_policy_snapshot(value: object) -> bool:
    if not isinstance(value, Mapping):
        return False
    if (
        not isinstance(value.get("issue_id"), str)
        or type(value.get("suppress")) is not bool
        or not isinstance(value.get("next_action"), str)
    ):
        return False
    if value.get("policy_redacted") is True:
        return value.get("suppress") is False
    conflicts = value.get("conflicts")
    if conflicts is not None:
        return bool(
            isinstance(conflicts, list)
            and conflicts
            and all(
                isinstance(item, Mapping)
                and all(
                    isinstance(item.get(field), str)
                    for field in ("decision_id", "source_ref", "decision_date", "disposition")
                )
                for item in conflicts
            )
        )
    return all(
        isinstance(value.get(field), str)
        for field in (
            "decision_id",
            "disposition",
            "rationale",
            "decision_date",
            "source_ref",
        )
    )


def _valid_prior_decision(value: object) -> bool:
    if not isinstance(value, Mapping):
        return False
    required = ("issue_id", "change_codes", "missing_evidence")
    if not isinstance(value.get("issue_id"), str) or not all(
        isinstance(value.get(field), list) and all(isinstance(item, str) for item in value[field])
        for field in required[1:]
    ):
        return False
    if value.get("policy_redacted") is True:
        return True
    return all(
        isinstance(value.get(field), str)
        for field in ("decision_id", "decision_date", "source_ref", "rationale")
    )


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


_ISSUE_COLUMNS = (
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
_ISSUE_SELECT = (
    "SELECT issue_id, target_name, target_ecosystem, operation, "
    "diagnostic_component, diagnostic_condition, diagnostic_code, "
    "dependency_version, dependency_revision FROM issues"
)


def _issue_rows(
    connection: sqlite3.Connection,
    observation: Mapping[str, object] | None = None,
    *,
    candidate_limit: int | None = None,
) -> tuple[dict[str, dict[str, object]], bool]:
    sql = _ISSUE_SELECT
    params: list[object] = []
    if observation is not None:
        target = _mapping(observation.get("target"))
        name, ecosystem = normalize_target(target.get("name"), target.get("ecosystem"))
        if name is None:
            return {}, False

        def fingerprint_relevant(
            operation: object, component: object, condition: object, code: object
        ) -> bool:
            issue = {
                "target_name": name,
                "target_ecosystem": ecosystem,
                "operation": operation,
                "diagnostic_component": component,
                "diagnostic_condition": condition,
                "diagnostic_code": code,
            }
            return any(_fingerprint_evidence(observation, issue))

        connection.create_function(
            "fingerprint_relevant", 4, fingerprint_relevant, deterministic=True
        )
        sql += (
            " WHERE target_name = ? AND target_ecosystem IS ? AND "
            "fingerprint_relevant(operation, diagnostic_component, diagnostic_condition, "
            "diagnostic_code)"
        )
        params.extend((name, ecosystem))
    sql += " ORDER BY issue_id"
    if candidate_limit is not None:
        sql += " LIMIT ?"
        params.append(candidate_limit + 1)
    try:
        rows = connection.execute(sql, params).fetchall()
    finally:
        if observation is not None:
            connection.create_function("fingerprint_relevant", 4, None)
    return (
        {
            str(row[0]): dict(zip(_ISSUE_COLUMNS, row, strict=True))
            for row in rows[:candidate_limit]
        },
        candidate_limit is not None and len(rows) > candidate_limit,
    )


def _load_missing_issues(
    connection: sqlite3.Connection,
    issues: dict[str, dict[str, object]],
    issue_ids: set[str],
) -> None:
    # Bounded cache and reference evidence can point outside the direct target query.
    for issue_id in sorted(issue_ids - issues.keys()):
        row = connection.execute(_ISSUE_SELECT + " WHERE issue_id = ?", (issue_id,)).fetchone()
        if row is not None:
            issues[issue_id] = dict(zip(_ISSUE_COLUMNS, row, strict=True))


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


def _reference_candidate_ids(
    connection: sqlite3.Connection,
    observation: Mapping[str, object],
    *,
    candidate_limit: int | None,
) -> tuple[set[str], bool]:
    reference = _mapping(observation.get("issue_ref"))
    repository = normalize_repository(reference.get("repository"))
    number = reference.get("number")
    if repository is None or type(number) is not int or not _has_table(connection, "issue_links"):
        return set(), False

    connection.create_function("canonical_repository", 1, normalize_repository, deterministic=True)
    sql = (
        "SELECT DISTINCT l.issue_id FROM issue_links l JOIN issues i ON i.issue_id = l.issue_id "
        "WHERE l.issue_number = ? AND canonical_repository(l.repository) = ? ORDER BY l.issue_id"
    )
    params: list[object] = [number, repository]
    if candidate_limit is not None:
        sql += " LIMIT ?"
        params.append(candidate_limit + 1)
    rows = connection.execute(sql, params).fetchall()
    return (
        {str(row[0]) for row in rows[:candidate_limit]},
        candidate_limit is not None and len(rows) > candidate_limit,
    )


def _cached_candidate_ids(
    connection: sqlite3.Connection,
    observation: Mapping[str, object],
    *,
    candidate_limit: int | None,
) -> tuple[set[str], bool]:
    def relevant(caller_json: object) -> bool:
        try:
            historical = json.loads(str(caller_json))
        except json.JSONDecodeError, TypeError, ValueError, RecursionError:
            return False
        if not isinstance(historical, Mapping):
            return False
        historical_target = _mapping(historical.get("target"))
        historical_diagnostic = _mapping(historical.get("diagnostic"))
        evidence_issue = {
            "target_name": historical_target.get("name"),
            "target_ecosystem": historical_target.get("ecosystem"),
            "operation": historical.get("operation"),
            "diagnostic_component": historical_diagnostic.get("component"),
            "diagnostic_condition": historical_diagnostic.get("condition"),
            "diagnostic_code": historical_diagnostic.get("code"),
        }
        _, plausible = technical_match(observation, evidence_issue)
        return plausible

    connection.create_function("relevant_cached_evidence", 1, relevant, deterministic=True)
    # Count distinct eligible issues. Multiple historical observations of one issue
    # add corroboration without consuming the candidate budget.
    sql = (
        "SELECT DISTINCT mc.issue_id FROM match_candidates mc "
        "JOIN observations o ON o.observation_id = mc.observation_id "
        "JOIN issues i ON i.issue_id = mc.issue_id "
        "WHERE relevant_cached_evidence(o.caller_json) ORDER BY mc.issue_id"
    )
    params: tuple[int, ...] = ()
    if candidate_limit is not None:
        sql += " LIMIT ?"
        params = (candidate_limit + 1,)
    try:
        rows = connection.execute(sql, params).fetchall()
    finally:
        connection.create_function("relevant_cached_evidence", 1, None)
    return (
        {str(row[0]) for row in rows[:candidate_limit]},
        candidate_limit is not None and len(rows) > candidate_limit,
    )


def _fingerprint_evidence(
    observation: Mapping[str, object], issue: Mapping[str, object]
) -> tuple[bool, bool, bool]:
    strong, plausible = technical_match(observation, issue)
    diagnostic = _mapping(observation.get("diagnostic"))
    code = normalize_coordinate(diagnostic.get("code"))
    target = _mapping(observation.get("target"))
    supplied_target = normalize_target(target.get("name"), target.get("ecosystem"))
    code_only = (
        code is not None
        and code == normalize_coordinate(issue.get("diagnostic_code"))
        and supplied_target[0] is not None
        and supplied_target
        == normalize_target(issue.get("target_name"), issue.get("target_ecosystem"))
        and normalize_coordinate(observation.get("operation")) is None
        and normalize_coordinate(diagnostic.get("component")) is None
        and normalize_coordinate(diagnostic.get("condition")) is None
    )
    return strong, plausible, code_only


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
    for issue_id, issue in issues.items():
        strong, plausible, code_only = _fingerprint_evidence(observation, issue)
        if code_only:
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
    reference_ids, reference_overflow = _reference_candidate_ids(
        connection, observation, candidate_limit=candidate_limit
    )
    _load_missing_issues(connection, issues, cached_ids)
    fingerprint_candidates = _fingerprint_candidates(
        connection,
        observation,
        issues,
        cached_ids,
        applicability_predicate=applicability_predicate,
    )
    _load_missing_issues(connection, issues, reference_ids)
    reference_candidates = tuple(
        _candidate(
            connection,
            observation,
            issues[issue_id],
            reasons=("reference_match",),
            referenced=True,
            applicability_predicate=applicability_predicate,
        )
        for issue_id in sorted(reference_ids)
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
    has_more = issue_overflow or cached_overflow or reference_overflow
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


def _issue_evidence(issue: Mapping[str, object]) -> dict[str, object]:
    return {
        "target": {
            "name": issue.get("target_name"),
            "ecosystem": issue.get("target_ecosystem"),
        },
        "operation": issue.get("operation"),
        "diagnostic": {
            "component": issue.get("diagnostic_component"),
            "condition": issue.get("diagnostic_condition"),
            "code": issue.get("diagnostic_code"),
        },
        "dependency_version": issue.get("dependency_version"),
        "dependency_revision": issue.get("dependency_revision"),
    }


def _conservative_prior_ids(
    observation: Mapping[str, object],
    issues: Mapping[str, Mapping[str, object]],
) -> tuple[str, ...]:
    """Find corroborated priors without treating target, code, or prose as identity."""
    target = _mapping(observation.get("target"))
    diagnostic = _mapping(observation.get("diagnostic"))
    supplied_target = normalize_target(target.get("name"), target.get("ecosystem"))
    operation = normalize_coordinate(observation.get("operation"))
    component = normalize_coordinate(diagnostic.get("component"))
    condition = normalize_coordinate(diagnostic.get("condition"))
    if supplied_target[0] is None or not all((operation, component, condition)):
        return ()
    return tuple(
        issue_id
        for issue_id, issue in sorted(issues.items())
        if normalize_target(issue.get("target_name"), issue.get("target_ecosystem"))
        == supplied_target
        and normalize_coordinate(issue.get("operation")) == operation
        and normalize_coordinate(issue.get("diagnostic_component")) == component
        and normalize_coordinate(issue.get("diagnostic_condition")) == condition
    )


def _policy_for_coordinates(
    connection: sqlite3.Connection,
    issue_id: str,
    *,
    version: str | None,
    revision: str | None,
) -> PolicyResult:
    return evaluate_decision_policy(
        iter_decision_timeline(connection, issue_id),
        supplied_version=version,
        supplied_revision=revision,
    )


def _single_policy_snapshot(
    issue_id: str,
    policy: PolicyResult,
    *,
    workaround: str | None,
) -> dict[str, object] | None:
    if policy.state in {"none", "lead"}:
        return None
    if policy.state == "conflict":
        return {
            "issue_id": issue_id,
            "suppress": False,
            "next_action": policy.next_action,
            "conflicts": [
                {
                    "decision_id": item.decision_id,
                    "source_ref": item.source_ref,
                    "decision_date": item.decision_date,
                    "disposition": item.disposition,
                }
                for item in policy.conflicts
            ],
        }
    required = (
        policy.decision_id,
        policy.disposition,
        policy.rationale,
        policy.decision_date,
        policy.source_ref,
    )
    if not all(isinstance(item, str) for item in required):
        return None
    snapshot: dict[str, object] = {
        "issue_id": issue_id,
        "decision_id": policy.decision_id,
        "disposition": policy.disposition,
        "suppress": policy.suppress,
        "rationale": policy.rationale,
        "decision_date": policy.decision_date,
        "source_ref": policy.source_ref,
        "next_action": policy.next_action,
    }
    fix = {
        key: value
        for key, value in (
            ("version", policy.fixed_version),
            ("revision", policy.fixed_revision),
            ("source", policy.fixed_source),
        )
        if value is not None
    }
    if fix:
        snapshot["fix"] = fix
    if workaround is not None:
        snapshot["workaround"] = workaround
    return snapshot


def _historical_policy(
    events: tuple[DecisionTimelineEvent, ...],
    *,
    seed_version: str | None,
    seed_revision: str | None,
) -> PolicyResult:
    policy = evaluate_decision_policy(
        events, supplied_version=seed_version, supplied_revision=seed_revision
    )
    if policy.decision_id is not None or policy.state == "conflict":
        return policy

    # A later decision can cover coordinates beyond the issue's creation coordinates.
    # Evaluate that live historical scope as a whole, including conflicts and retirements.
    tried = {(seed_version, seed_revision)}
    for event in sorted(events, key=lambda item: item.append_sequence, reverse=True):
        if not event.authoritative:
            continue
        for scope in event.scopes:
            coordinates = (scope.dependency_version, scope.dependency_revision)
            if not scope.live or coordinates in tried:
                continue
            tried.add(coordinates)
            scoped = evaluate_decision_policy(
                events, supplied_version=coordinates[0], supplied_revision=coordinates[1]
            )
            if scoped.decision_id is not None or scoped.state == "conflict":
                return scoped
    return policy


def _missing_evidence(change_codes: tuple[str, ...]) -> list[str]:
    missing: list[str] = []
    if "applicability_changed" in change_codes:
        missing.append("confirm_applicability")
    if "technical_failure_changed" in change_codes:
        missing.append("confirm_issue_identity")
    if "possible_regression" in change_codes:
        missing.append("confirm_regression")
    if "new_sourced_guidance" in change_codes:
        missing.append("review_new_source")
    return missing or ["confirm_material_change"]


def _prior_decision_snapshot(
    issue_id: str,
    policy: PolicyResult,
    change_codes: tuple[str, ...],
) -> dict[str, object] | None:
    required = (
        policy.decision_id,
        policy.decision_date,
        policy.source_ref,
        policy.rationale,
    )
    if policy.state in {"none", "lead", "conflict"} or not all(
        isinstance(item, str) for item in required
    ):
        return None
    return {
        "issue_id": issue_id,
        "decision_id": policy.decision_id,
        "decision_date": policy.decision_date,
        "source_ref": policy.source_ref,
        "rationale": policy.rationale,
        "change_codes": list(change_codes),
        "missing_evidence": _missing_evidence(change_codes),
    }


def _screen_new_receipt(
    receipt_model: IntakeReceipt,
    screen_receipt: Callable[[bytes], None],
) -> bytes:
    def accepted(candidate: bytes) -> bool:
        try:
            screen_receipt(candidate)
        except Exception:
            return False
        return True

    receipt = receipt_model.to_bytes()
    if accepted(receipt):
        return receipt
    if receipt_model.policy_snapshot is not None:
        policy = dict(receipt_model.policy_snapshot)
        if "workaround" in policy:
            policy.pop("workaround")
            without_optional = IntakeReceipt(
                observation_id=receipt_model.observation_id,
                status=receipt_model.status,
                issue_id=receipt_model.issue_id,
                policy_snapshot=policy,
            )
            receipt = without_optional.to_bytes()
            if accepted(receipt):
                return receipt
        redacted = IntakeReceipt(
            observation_id=receipt_model.observation_id,
            status=receipt_model.status,
            issue_id=receipt_model.issue_id,
            policy_snapshot={
                "issue_id": receipt_model.issue_id,
                "suppress": False,
                "next_action": "review_prior_decision",
                "policy_redacted": True,
            },
        )
        receipt = redacted.to_bytes()
        screen_receipt(receipt)
        return receipt
    if receipt_model.prior_decision is not None:
        prior = receipt_model.prior_decision
        redacted_prior = {
            "issue_id": prior["issue_id"],
            "change_codes": prior["change_codes"],
            "missing_evidence": prior["missing_evidence"],
            "policy_redacted": True,
        }
        redacted = IntakeReceipt(
            observation_id=receipt_model.observation_id,
            status=receipt_model.status,
            pending_reason=receipt_model.pending_reason,
            candidates=receipt_model.candidates,
            next_action="reconcile_observation",
            prior_decision=redacted_prior,
        )
        receipt = redacted.to_bytes()
        screen_receipt(receipt)
        return receipt
    if receipt_model.guidance is not None:
        without_guidance = IntakeReceipt(
            observation_id=receipt_model.observation_id,
            status=receipt_model.status,
            issue_id=receipt_model.issue_id,
        )
        receipt = without_guidance.to_bytes()
        screen_receipt(receipt)
        return receipt
    screen_receipt(receipt)
    return receipt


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
    selection = select_match(
        connection,
        observation,
        candidate_limit=None,
    )
    decision = selection.decision
    candidates = decision.candidates
    pending_reason = decision.pending_reason
    issue_id: str | None = None
    status = "pending"
    prior_decision: Mapping[str, object] | None = None
    grounded_ids = {
        *(
            candidate.issue_id
            for candidate in decision.candidates
            if candidate.strong or candidate.referenced
        ),
        *_conservative_prior_ids(observation, selection.issues),
    }
    material_priors: list[tuple[str, PolicyResult, tuple[str, ...]]] = []
    material_candidates: list[IssueCandidate] = []
    current_version = normalize_coordinate(observation.get("dependency_version"))
    current_revision = normalize_coordinate(observation.get("dependency_revision"))
    recurrence_policy = None
    for prior_id in sorted(grounded_ids):
        prior_issue = selection.issues.get(prior_id)
        if prior_issue is None:
            continue
        history = tuple(iter_decision_timeline(connection, prior_id))
        if not history:
            continue
        seed_version = normalize_coordinate(prior_issue.get("dependency_version"))
        seed_revision = normalize_coordinate(prior_issue.get("dependency_revision"))
        prior_policy = _historical_policy(
            history, seed_version=seed_version, seed_revision=seed_revision
        )
        current = evaluate_decision_policy(
            history, supplied_version=current_version, supplied_revision=current_revision
        )
        if decision.issue_id == prior_id:
            recurrence_policy = current
        change = classify_material_change(
            _issue_evidence(prior_issue),
            observation,
            possible_regression=current.next_action == "investigate_possible_regression",
            covered_by_prior_decision=any(
                entry.active and entry.decision_id == prior_policy.decision_id
                for entry in current.timeline
            ),
        )
        prior_snapshot = _prior_decision_snapshot(prior_id, prior_policy, change.reason_codes)
        if not change.changed or prior_snapshot is None:
            continue
        material_priors.append((prior_id, prior_policy, change.reason_codes))
        existing = next(
            (candidate for candidate in decision.candidates if candidate.issue_id == prior_id),
            None,
        )
        material_candidates.append(
            IssueCandidate(
                issue_id=prior_id,
                reason_codes=tuple(
                    dict.fromkeys(
                        (
                            *(existing.reason_codes if existing is not None else ()),
                            "material_change",
                            *change.reason_codes,
                        )
                    )
                ),
                applicable=False,
                strong=False,
                referenced=bool(existing is not None and existing.referenced),
            )
        )
    if material_priors:
        status = "pending"
        pending_reason = "material_change"
        issue_id = None
        candidates = ordered_candidates((*decision.candidates, *material_candidates))
        if len(material_priors) == 1:
            prior_id, prior_policy, change_codes = material_priors[0]
            prior_decision = _prior_decision_snapshot(prior_id, prior_policy, change_codes)
    elif decision.issue_id is not None:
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

    guidance: tuple[str, str] | None = None
    policy_snapshot: Mapping[str, object] | None = None
    if status == "recurrence" and issue_id is not None:
        legacy_guidance = _guidance(connection, issue_id, observation)
        current_policy = recurrence_policy or _policy_for_coordinates(
            connection, issue_id, version=current_version, revision=current_revision
        )
        workaround = current_policy.guidance
        if workaround is None and legacy_guidance is not None:
            workaround = legacy_guidance[1]
        policy_snapshot = _single_policy_snapshot(
            issue_id,
            current_policy,
            workaround=workaround,
        )
        if policy_snapshot is None:
            guidance = legacy_guidance
    receipt_model = IntakeReceipt(
        observation_id=observation_id,
        status=status,
        issue_id=issue_id,
        pending_reason=pending_reason,
        candidates=candidates,
        next_action="reconcile_observation" if issue_id is None else None,
        guidance=guidance,
        policy_snapshot=policy_snapshot,
        prior_decision=prior_decision,
    )
    receipt = _screen_new_receipt(receipt_model, screen_receipt)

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
