"""Operator-owned repository policy and scoped task-grant lifecycle."""

import json
import re
import uuid
from collections.abc import Mapping
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from pathlib import Path
from typing import NoReturn

from incedental.intake_db import open_intake_db, open_readonly_intake_db, write_transaction

_REPOSITORY = re.compile(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+")
_SAFE_TEXT_LIMIT = 512
_GRANT_ACTION = "immediate_remediation"


class AuthorityError(Exception):
    """A policy or grant request failed with a fixed safe reason."""

    def __init__(self, code: str, *, field: str | None = None) -> None:
        super().__init__(code)
        self.code = code
        self.field = field


@dataclass(frozen=True, slots=True)
class AuthorityResult:
    """A bounded projection of policy and grant authority."""

    status: str
    issue_id: str
    repository: str | None = None
    policy_revision: str | None = None
    ownership: str | None = None
    filing_permitted: bool = False
    commenting_permitted: bool = False
    remediation_permitted: bool = False
    template_required: bool = False
    attribution_section: str | None = None
    attribution_fields: Mapping[str, str] | None = None
    attribution_exempt: bool = False
    grant_id: str | None = None
    action: str | None = None
    issuer: str | None = None
    task_ref: str | None = None
    issued_at: str | None = None
    expires_at: str | None = None
    revocation_generation: int = 0
    reason_code: str | None = None


def _fail(code: str, field: str | None = None) -> NoReturn:
    raise AuthorityError(code, field=field)


def _safe_text(value: object, field: str, *, limit: int = _SAFE_TEXT_LIMIT) -> str:
    if not isinstance(value, str):
        _fail("invalid_value", field)
    result = value.strip()
    if (
        not result
        or len(result) > limit
        or any(ord(char) < 32 or ord(char) == 127 for char in result)
    ):
        _fail("invalid_value", field)
    return result


def _repository(value: object, field: str = "repository") -> str:
    repository = _safe_text(value, field, limit=200)
    if _REPOSITORY.fullmatch(repository) is None:
        _fail("invalid_value", field)
    return repository.casefold()


def _instant(value: object, field: str) -> tuple[str, datetime]:
    text = _safe_text(value, field, limit=64)
    try:
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError as error:
        raise AuthorityError("invalid_value", field=field) from error
    if parsed.tzinfo is None:
        _fail("invalid_value", field)
    normalized = parsed.astimezone(UTC)
    return normalized.isoformat().replace("+00:00", "Z"), normalized


def _now() -> tuple[str, datetime]:
    current = datetime.now(UTC)
    return current.isoformat().replace("+00:00", "Z"), current


def _policy_fields(value: Mapping[str, str]) -> tuple[str, dict[str, str]]:
    normalized: dict[str, str] = {}
    for key, item in value.items():
        normalized[_safe_text(key, "attribution_fields.key", limit=100)] = _safe_text(
            item, "attribution_fields.value", limit=200
        )
    return json.dumps(normalized, sort_keys=True, separators=(",", ":")), normalized


def record_repository_policy(
    db_path: Path | None,
    *,
    issue_id: str,
    repository: str,
    ownership: str,
    filing_permitted: bool,
    commenting_permitted: bool,
    remediation_permitted: bool,
    destination: str,
    rule_source: str,
    rule_revision: str,
    template_required: bool,
    attribution_section: str | None,
    attribution_fields: Mapping[str, str],
    attribution_exempt: bool = False,
) -> AuthorityResult:
    """Record one immutable repository policy and one explicit issue destination."""
    local_issue = _safe_text(issue_id, "issue_id", limit=200)
    canonical = _repository(repository)
    selected_destination = _repository(destination, "destination")
    if selected_destination != canonical:
        _fail("destination_mismatch", "destination")
    selected_ownership = _safe_text(ownership, "ownership", limit=32)
    if selected_ownership not in {"personal", "third_party", "unknown"}:
        _fail("invalid_value", "ownership")
    if not all(
        isinstance(value, bool)
        for value in (
            filing_permitted,
            commenting_permitted,
            remediation_permitted,
            template_required,
            attribution_exempt,
        )
    ):
        _fail("invalid_value", "permissions")
    source = _safe_text(rule_source, "rule_source")
    revision = _safe_text(rule_revision, "rule_revision", limit=200)
    section = (
        None
        if attribution_section is None
        else _safe_text(attribution_section, "attribution_section", limit=200)
    )
    fields_json, normalized_fields = _policy_fields(attribution_fields)
    if not attribution_exempt and (section is None or not normalized_fields):
        _fail("attribution_required", "attribution_fields")
    recorded_at, _ = _now()
    connection = open_intake_db(db_path)
    try:
        with write_transaction(connection):
            if (
                connection.execute(
                    "SELECT 1 FROM issues WHERE issue_id = ?", (local_issue,)
                ).fetchone()
                is None
            ):
                _fail("issue_not_found", "issue_id")
            expected = (
                canonical,
                revision,
                selected_ownership,
                int(filing_permitted),
                int(commenting_permitted),
                int(remediation_permitted),
                source,
                revision,
                int(template_required),
                section,
                fields_json,
                int(attribution_exempt),
            )
            existing = connection.execute(
                """
                SELECT repository, revision, ownership, filing_permitted,
                       commenting_permitted, remediation_permitted, rule_source,
                       rule_revision, template_required, attribution_section,
                       attribution_fields_json, attribution_exempt
                FROM repository_policies
                WHERE repository = ? AND revision = ?
                """,
                (canonical, revision),
            ).fetchone()
            if existing is not None and tuple(existing) != expected:
                _fail("policy_replay_conflict", "rule_revision")
            destinations = connection.execute(
                "SELECT repository, policy_revision FROM issue_destinations WHERE issue_id = ?",
                (local_issue,),
            ).fetchall()
            if destinations and destinations != [(canonical, revision)]:
                _fail("destination_conflict", "destination")
            if existing is None:
                connection.execute(
                    """
                    INSERT INTO repository_policies (
                        repository, revision, ownership, filing_permitted,
                        commenting_permitted, remediation_permitted, rule_source,
                        rule_revision, template_required, attribution_section,
                        attribution_fields_json, attribution_exempt, recorded_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (*expected, recorded_at),
                )
            connection.execute(
                """
                INSERT OR IGNORE INTO issue_destinations (
                    issue_id, repository, policy_revision, recorded_at
                ) VALUES (?, ?, ?, ?)
                """,
                (local_issue, canonical, revision, recorded_at),
            )
    finally:
        connection.close()
    return AuthorityResult(
        "policy_recorded",
        local_issue,
        repository=canonical,
        policy_revision=revision,
        ownership=selected_ownership,
        filing_permitted=filing_permitted,
        commenting_permitted=commenting_permitted,
        remediation_permitted=remediation_permitted,
        template_required=template_required,
        attribution_section=section,
        attribution_fields=normalized_fields,
        attribution_exempt=attribution_exempt,
    )


def register_task_grant(
    db_path: Path | None,
    *,
    issue_id: str,
    repository: str,
    action: str,
    issuer: str,
    task_ref: str,
    issued_at: str,
    expires_at: str,
) -> AuthorityResult:
    """Issue or exactly replay an opaque, finite, operator-scoped task grant."""
    local_issue = _safe_text(issue_id, "issue_id", limit=200)
    canonical = _repository(repository)
    selected_action = _safe_text(action, "action", limit=64)
    if selected_action != _GRANT_ACTION:
        _fail("invalid_value", "action")
    selected_issuer = _safe_text(issuer, "issuer", limit=200)
    selected_task = _safe_text(task_ref, "task_ref", limit=200)
    issued_text, issued = _instant(issued_at, "issued_at")
    expires_text, expires = _instant(expires_at, "expires_at")
    if issued >= expires:
        _fail("invalid_interval", "expires_at")
    connection = open_intake_db(db_path)
    try:
        with write_transaction(connection):
            destinations = connection.execute(
                "SELECT repository FROM issue_destinations WHERE issue_id = ? ORDER BY repository",
                (local_issue,),
            ).fetchall()
            if len(destinations) != 1:
                _fail("destination_required" if not destinations else "destination_ambiguous")
            if str(destinations[0][0]) != canonical:
                _fail("grant_scope_mismatch", "repository")
            existing = connection.execute(
                """
                SELECT grant_id, issue_id, repository, action, issuer, task_ref,
                       issued_at, expires_at, revoked_at, revocation_generation
                FROM task_grants WHERE issuer = ? AND task_ref = ?
                """,
                (selected_issuer, selected_task),
            ).fetchone()
            scope = (
                local_issue,
                canonical,
                selected_action,
                selected_issuer,
                selected_task,
                issued_text,
                expires_text,
            )
            if existing is not None:
                if tuple(existing[1:8]) != scope:
                    _fail("task_reference_conflict", "task_ref")
                return AuthorityResult(
                    "revoked" if existing[8] is not None else "active",
                    local_issue,
                    repository=canonical,
                    grant_id=str(existing[0]),
                    action=selected_action,
                    issuer=selected_issuer,
                    task_ref=selected_task,
                    issued_at=issued_text,
                    expires_at=expires_text,
                    revocation_generation=int(existing[9]),
                )
            grant_id = str(uuid.uuid4())
            connection.execute(
                """
                INSERT INTO task_grants (
                    grant_id, issue_id, repository, action, issuer, task_ref,
                    issued_at, expires_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (grant_id, *scope),
            )
            connection.execute(
                """
                INSERT INTO task_grant_events (
                    event_id, grant_id, event, actor, reason_code, recorded_at, generation
                ) VALUES (?, ?, 'issued', ?, NULL, ?, 0)
                """,
                (str(uuid.uuid4()), grant_id, selected_issuer, issued_text),
            )
    finally:
        connection.close()
    return AuthorityResult(
        "active",
        local_issue,
        repository=canonical,
        grant_id=grant_id,
        action=selected_action,
        issuer=selected_issuer,
        task_ref=selected_task,
        issued_at=issued_text,
        expires_at=expires_text,
    )


def inspect_task_grant(db_path: Path | None, *, grant_id: str) -> AuthorityResult:
    """Inspect a grant through an engine-enforced read-only connection."""
    selected_id = _safe_text(grant_id, "grant_id", limit=200)
    connection = open_readonly_intake_db(db_path)
    try:
        row = connection.execute(
            """
            SELECT issue_id, repository, action, issuer, task_ref, issued_at,
                   expires_at, revoked_at, revocation_generation
            FROM task_grants WHERE grant_id = ?
            """,
            (selected_id,),
        ).fetchone()
    finally:
        connection.close()
    if row is None:
        _fail("task_grant_not_found", "grant_id")
    _expires_text, expires = _instant(row[6], "expires_at")
    status = (
        "revoked" if row[7] is not None else "expired" if datetime.now(UTC) >= expires else "active"
    )
    return AuthorityResult(
        status,
        str(row[0]),
        repository=str(row[1]),
        grant_id=selected_id,
        action=str(row[2]),
        issuer=str(row[3]),
        task_ref=str(row[4]),
        issued_at=str(row[5]),
        expires_at=str(row[6]),
        revocation_generation=int(row[8]),
    )


def revoke_task_grant(
    db_path: Path | None,
    *,
    grant_id: str,
    issuer: str,
    reason_code: str,
) -> AuthorityResult:
    """Append one idempotent revocation and permanently advance its generation."""
    selected_id = _safe_text(grant_id, "grant_id", limit=200)
    actor = _safe_text(issuer, "issuer", limit=200)
    reason = _safe_text(reason_code, "reason_code", limit=100)
    recorded_at, _ = _now()
    connection = open_intake_db(db_path)
    try:
        with write_transaction(connection):
            row = connection.execute(
                """
                SELECT issue_id, repository, action, issuer, task_ref, issued_at,
                       expires_at, revoked_at, revoked_by, revocation_reason,
                       revocation_generation
                FROM task_grants WHERE grant_id = ?
                """,
                (selected_id,),
            ).fetchone()
            if row is None:
                _fail("task_grant_not_found", "grant_id")
            if row[7] is not None:
                if row[8] != actor or row[9] != reason:
                    _fail("revocation_conflict", "reason_code")
            else:
                generation = int(row[10]) + 1
                connection.execute(
                    """
                    UPDATE task_grants
                    SET revoked_at = ?, revoked_by = ?, revocation_reason = ?,
                        revocation_generation = ?
                    WHERE grant_id = ? AND revoked_at IS NULL
                    """,
                    (recorded_at, actor, reason, generation, selected_id),
                )
                connection.execute(
                    """
                    INSERT INTO task_grant_events (
                        event_id, grant_id, event, actor, reason_code, recorded_at, generation
                    ) VALUES (?, ?, 'revoked', ?, ?, ?, ?)
                    """,
                    (str(uuid.uuid4()), selected_id, actor, reason, recorded_at, generation),
                )
                row = (*row[:7], recorded_at, actor, reason, generation)
    finally:
        connection.close()
    return AuthorityResult(
        "revoked",
        str(row[0]),
        repository=str(row[1]),
        grant_id=selected_id,
        action=str(row[2]),
        issuer=str(row[3]),
        task_ref=str(row[4]),
        issued_at=str(row[5]),
        expires_at=str(row[6]),
        revocation_generation=int(row[10]),
    )


def resolve_authority(
    db_path: Path | None,
    *,
    issue_id: str,
    grant_id: str | None,
    caller_actor: str | None = None,
    caller_reference: str | None = None,
) -> AuthorityResult:
    """Resolve policy and task authority without trusting caller audit text."""
    local_issue = _safe_text(issue_id, "issue_id", limit=200)
    if caller_actor is not None:
        _safe_text(caller_actor, "caller_actor", limit=200)
    if caller_reference is not None:
        _safe_text(caller_reference, "caller_reference", limit=200)
    connection = open_intake_db(db_path)
    try:
        destinations = connection.execute(
            """
            SELECT repository, policy_revision
            FROM issue_destinations WHERE issue_id = ? ORDER BY repository
            """,
            (local_issue,),
        ).fetchall()
        if not destinations:
            return AuthorityResult("blocked", local_issue, reason_code="destination_required")
        if len(destinations) != 1:
            return AuthorityResult("blocked", local_issue, reason_code="destination_ambiguous")
        repository, policy_revision = str(destinations[0][0]), destinations[0][1]
        policy = connection.execute(
            """
            SELECT ownership, filing_permitted, commenting_permitted,
                   remediation_permitted, template_required, attribution_section,
                   attribution_fields_json, attribution_exempt
            FROM repository_policies
            WHERE repository = ? AND revision = ?
            """,
            (repository, policy_revision),
        ).fetchone()
    finally:
        connection.close()
    if policy is None:
        return AuthorityResult(
            "blocked", local_issue, repository=repository, reason_code="repository_policy_required"
        )
    try:
        decoded_fields = json.loads(str(policy[6]))
    except json.JSONDecodeError, ValueError:
        return AuthorityResult(
            "blocked", local_issue, repository=repository, reason_code="repository_policy_invalid"
        )
    if not isinstance(decoded_fields, dict) or not all(
        isinstance(key, str) and isinstance(value, str) for key, value in decoded_fields.items()
    ):
        return AuthorityResult(
            "blocked", local_issue, repository=repository, reason_code="repository_policy_invalid"
        )
    base = AuthorityResult(
        "policy",
        local_issue,
        repository=repository,
        policy_revision=str(policy_revision),
        ownership=str(policy[0]),
        filing_permitted=bool(policy[1]),
        commenting_permitted=bool(policy[2]),
        remediation_permitted=bool(policy[3]),
        template_required=bool(policy[4]),
        attribution_section=None if policy[5] is None else str(policy[5]),
        attribution_fields=decoded_fields,
        attribution_exempt=bool(policy[7]),
    )
    if base.ownership != "personal":
        return replace(base, status="blocked", reason_code="personal_ownership_required")
    if not base.filing_permitted or not base.remediation_permitted:
        return replace(base, status="blocked", reason_code="permission_required")
    if grant_id is None:
        return replace(base, status="blocked", reason_code="task_grant_required")
    try:
        grant = inspect_task_grant(db_path, grant_id=grant_id)
    except AuthorityError:
        return replace(base, status="blocked", reason_code="task_grant_invalid")
    if (
        grant.issue_id != local_issue
        or grant.repository != repository
        or grant.action != _GRANT_ACTION
    ):
        return replace(base, status="blocked", reason_code="task_grant_scope_mismatch")
    if grant.status != "active":
        return replace(
            base,
            status="blocked",
            grant_id=grant.grant_id,
            action=grant.action,
            issuer=grant.issuer,
            task_ref=grant.task_ref,
            issued_at=grant.issued_at,
            expires_at=grant.expires_at,
            revocation_generation=grant.revocation_generation,
            reason_code=f"task_grant_{grant.status}",
        )
    return replace(
        base,
        status="authorized",
        grant_id=grant.grant_id,
        action=grant.action,
        issuer=grant.issuer,
        task_ref=grant.task_ref,
        issued_at=grant.issued_at,
        expires_at=grant.expires_at,
        revocation_generation=grant.revocation_generation,
    )
