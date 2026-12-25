"""Operator-owned repository policy and scoped task-grant lifecycle."""

import json
import re
import sqlite3
import uuid
from collections.abc import Mapping, Sequence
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
    route: str = "deferred"
    next_action: str = "inspect_authority"
    policy_valid_from: str | None = None
    policy_valid_until: str | None = None
    authorized_labels: tuple[str, ...] = ()
    verification_sources: tuple[str, ...] = ()
    verification_freshness_seconds: int = 0
    template_profile: str | None = None
    template_digest: str | None = None
    template_fields: Mapping[str, str] | None = None
    no_template_rule: bool = False
    screening_digest: str | None = None


@dataclass(frozen=True, slots=True)
class MatchDismissal:
    """An operator's record that one upstream item is not this local issue's problem."""

    issue_id: str
    repository: str
    number: int
    dismissed_by: str
    reason: str
    dismissed_at: str


@dataclass(frozen=True, slots=True)
class VerificationResult:
    """Pure validation result for one trusted publication-verification record."""

    valid: bool
    reason_code: str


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
    if any(part in {".", ".."} or part.startswith("-") for part in repository.split("/")):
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


def _safe_values(values: Sequence[str], field: str, *, limit: int = 100) -> tuple[str, ...]:
    if isinstance(values, str):
        _fail("invalid_value", field)
    normalized = tuple(_safe_text(value, field, limit=limit) for value in values)
    if len(normalized) != len(set(normalized)) or len(normalized) > 32:
        _fail("invalid_value", field)
    return normalized


def _policy_freshness(value: object) -> int:
    if not isinstance(value, int) or isinstance(value, bool) or not 1 <= value <= 604800:
        _fail("invalid_value", "verification_freshness_seconds")
    return value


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
    valid_from: str | None = None,
    valid_until: str | None = None,
    authorized_labels: Sequence[str] = (),
    verification_sources: Sequence[str] = ("trusted-verifier",),
    verification_freshness_seconds: int = 86400,
    template_profile: str | None = None,
    template_digest: str | None = None,
    template_fields: Mapping[str, str] | None = None,
    no_template_rule: bool | None = None,
    screening_digest: str | None = None,
) -> AuthorityResult:
    """Record one immutable repository policy and one explicit issue destination.

    Pointing the issue at a different revision revokes its unrevoked grants: each grant
    was issued under the policy the operator saw. ``screening_digest`` pins the profile
    patterns (``pii.patterns_digest``) every new post must be screened with.
    """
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
    # Only an omitted bound is open; an empty or mistyped one is an error, not "unlimited".
    valid_from_text, valid_from_time = _instant(
        "1970-01-01T00:00:00Z" if valid_from is None else valid_from, "valid_from"
    )
    valid_until_text, valid_until_time = _instant(
        "9999-12-31T23:59:59Z" if valid_until is None else valid_until, "valid_until"
    )
    if valid_from_time >= valid_until_time:
        _fail("invalid_interval", "valid_until")
    labels = _safe_values(authorized_labels, "authorized_labels")
    verifier_sources = _safe_values(verification_sources, "verification_sources", limit=200)
    if not verifier_sources:
        _fail("invalid_value", "verification_sources")
    freshness = _policy_freshness(verification_freshness_seconds)
    selected_no_template = not template_required if no_template_rule is None else no_template_rule
    if not isinstance(selected_no_template, bool):
        _fail("invalid_value", "no_template_rule")
    selected_profile = (
        None
        if template_profile is None
        else _safe_text(template_profile, "template_profile", limit=300)
    )
    selected_digest = (
        None
        if template_digest is None
        else _safe_text(template_digest, "template_digest", limit=64)
    )
    if selected_digest is not None and re.fullmatch(r"[0-9a-f]{64}", selected_digest) is None:
        _fail("invalid_value", "template_digest")
    pinned_digest: object = screening_digest
    if pinned_digest is not None and (
        not isinstance(pinned_digest, str) or re.fullmatch(r"[0-9a-f]{64}", pinned_digest) is None
    ):
        _fail("invalid_value", "screening_digest")
    template_fields_json, normalized_template_fields = _policy_fields(template_fields or {})
    if template_required:
        if (
            selected_no_template
            or selected_profile is None
            or selected_digest is None
            or not normalized_template_fields
        ):
            _fail("template_policy_required", "template_profile")
    elif not selected_no_template or selected_profile is not None or selected_digest is not None:
        _fail("contradictory_template_policy", "no_template_rule")
    constraints = (
        canonical,
        revision,
        valid_from_text,
        valid_until_text,
        json.dumps(labels, separators=(",", ":")),
        json.dumps(verifier_sources, separators=(",", ":")),
        freshness,
        selected_profile,
        selected_digest,
        template_fields_json,
        int(selected_no_template),
    )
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
            if destinations and (len(destinations) != 1 or str(destinations[0][0]) != canonical):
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
            existing_constraints = connection.execute(
                """
                SELECT repository, revision, valid_from, valid_until,
                       authorized_labels_json, verification_sources_json,
                       verification_freshness_seconds, template_profile,
                       template_digest, template_fields_json, no_template_rule
                FROM repository_policy_constraints
                WHERE repository = ? AND revision = ?
                """,
                (canonical, revision),
            ).fetchone()
            if existing_constraints is not None and tuple(existing_constraints) != constraints:
                _fail("policy_replay_conflict", "rule_revision")
            pinned = connection.execute(
                """
                SELECT patterns_digest FROM repository_policy_screening
                WHERE repository = ? AND revision = ?
                """,
                (canonical, revision),
            ).fetchone()
            if existing is not None and (None if pinned is None else pinned[0]) != screening_digest:
                _fail("policy_replay_conflict", "rule_revision")
            if existing is None and screening_digest is not None:
                connection.execute(
                    "INSERT INTO repository_policy_screening VALUES (?, ?, ?)",
                    (canonical, revision, screening_digest),
                )
            if destinations and str(destinations[0][1]) != revision:
                _revoke_for_policy_change(connection, local_issue, canonical, recorded_at)
            if existing_constraints is None:
                connection.execute(
                    """
                    INSERT INTO repository_policy_constraints (
                        repository, revision, valid_from, valid_until,
                        authorized_labels_json, verification_sources_json,
                        verification_freshness_seconds, template_profile,
                        template_digest, template_fields_json, no_template_rule
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    constraints,
                )
            connection.execute(
                """
                INSERT INTO issue_destinations (
                    issue_id, repository, policy_revision, recorded_at
                ) VALUES (?, ?, ?, ?)
                ON CONFLICT (issue_id, repository) DO UPDATE SET
                    policy_revision = excluded.policy_revision,
                    recorded_at = excluded.recorded_at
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
        policy_valid_from=valid_from_text,
        policy_valid_until=valid_until_text,
        authorized_labels=labels,
        verification_sources=verifier_sources,
        verification_freshness_seconds=freshness,
        template_profile=selected_profile,
        template_digest=selected_digest,
        template_fields=normalized_template_fields,
        no_template_rule=selected_no_template,
        screening_digest=screening_digest,
    )


_POLICY_CHANGED = "policy_changed"


def _revoke_for_policy_change(
    connection: sqlite3.Connection, issue_id: str, repository: str, recorded_at: str
) -> None:
    for grant_id, generation in connection.execute(
        """
        SELECT grant_id, revocation_generation FROM task_grants
        WHERE issue_id = ? AND repository = ? AND revoked_at IS NULL
        """,
        (issue_id, repository),
    ).fetchall():
        connection.execute(
            """
            UPDATE task_grants
            SET revoked_at = ?, revoked_by = 'repository-policy', revocation_reason = ?,
                revocation_generation = ?
            WHERE grant_id = ?
            """,
            (recorded_at, _POLICY_CHANGED, int(generation) + 1, grant_id),
        )
        connection.execute(
            """
            INSERT INTO task_grant_events (
                event_id, grant_id, event, actor, reason_code, recorded_at, generation
            ) VALUES (?, ?, 'revoked', 'repository-policy', ?, ?, ?)
            """,
            (str(uuid.uuid4()), grant_id, _POLICY_CHANGED, recorded_at, int(generation) + 1),
        )


def dismiss_duplicate_match(
    db_path: Path | None,
    *,
    issue_id: str,
    repository: str,
    number: int,
    actor: str,
    reason: str,
) -> MatchDismissal:
    """Record that one upstream issue or pull request is not this local issue's problem.

    Duplicate checks for this issue then ignore that number; any other match still holds.
    An exact replay returns the stored record. This is an operator decision, so it has no
    agent command. It is refused for a linked issue and while a create is unreconciled.
    """
    local_issue = _safe_text(issue_id, "issue_id", limit=200)
    canonical = _repository(repository)
    item: object = number
    if not isinstance(item, int) or isinstance(item, bool) or not 0 < item < 10**18:
        _fail("invalid_value", "number")
    selected_actor = _safe_text(actor, "actor", limit=200)
    selected_reason = _safe_text(reason, "reason", limit=200)
    recorded_at, _ = _now()
    connection = open_intake_db(db_path)
    try:
        with write_transaction(connection):
            destinations = connection.execute(
                "SELECT repository FROM issue_destinations WHERE issue_id = ?", (local_issue,)
            ).fetchall()
            if len(destinations) != 1:
                _fail("destination_required" if not destinations else "destination_ambiguous")
            if str(destinations[0][0]) != canonical:
                _fail("destination_mismatch", "repository")
            if (
                connection.execute(
                    """
                    SELECT 1 FROM issue_links
                    WHERE issue_id = ? AND repository = ? AND issue_number = ?
                    """,
                    (local_issue, canonical, number),
                ).fetchone()
                is not None
            ):
                _fail("issue_already_linked", "number")
            # A create whose outcome is unknown may be this very item; reconcile it first.
            if (
                connection.execute(
                    """
                    SELECT 1 FROM publication_actions
                    WHERE issue_id = ? AND action_kind = 'create'
                      AND state IN ('dispatching', 'pending_reconciliation')
                    """,
                    (local_issue,),
                ).fetchone()
                is not None
            ):
                _fail("pending_reconciliation", "issue_id")
            stored = connection.execute(
                """
                SELECT dismissed_by, reason, dismissed_at FROM duplicate_dismissals
                WHERE issue_id = ? AND repository = ? AND item_number = ?
                """,
                (local_issue, canonical, number),
            ).fetchone()
            if stored is None:
                connection.execute(
                    "INSERT INTO duplicate_dismissals VALUES (?, ?, ?, ?, ?, ?)",
                    (local_issue, canonical, number, selected_actor, selected_reason, recorded_at),
                )
                stored = (selected_actor, selected_reason, recorded_at)
            elif (str(stored[0]), str(stored[1])) != (selected_actor, selected_reason):
                _fail("dismissal_conflict", "reason")
    finally:
        connection.close()
    return MatchDismissal(
        local_issue, canonical, number, str(stored[0]), str(stored[1]), str(stored[2])
    )


def register_task_grant(
    db_path: Path | None,
    *,
    issue_id: str,
    repository: str,
    action: str,
    issuer: str,
    task_ref: str,
    policy_revision: str,
    issued_at: str,
    expires_at: str,
) -> AuthorityResult:
    """Issue or exactly replay an opaque, finite, operator-scoped task grant.

    ``policy_revision`` names the policy the operator reviewed. The grant is issued only
    while the issue still points at it and authorizes nothing under any other revision.
    """
    local_issue = _safe_text(issue_id, "issue_id", limit=200)
    canonical = _repository(repository)
    selected_action = _safe_text(action, "action", limit=64)
    if selected_action != _GRANT_ACTION:
        _fail("invalid_value", "action")
    selected_issuer = _safe_text(issuer, "issuer", limit=200)
    selected_task = _safe_text(task_ref, "task_ref", limit=200)
    reviewed = _safe_text(policy_revision, "policy_revision", limit=200)
    issued_text, issued = _instant(issued_at, "issued_at")
    expires_text, expires = _instant(expires_at, "expires_at")
    if issued >= expires:
        _fail("invalid_interval", "expires_at")
    connection = open_intake_db(db_path)
    try:
        with write_transaction(connection):
            destinations = connection.execute(
                """
                SELECT repository, policy_revision FROM issue_destinations
                WHERE issue_id = ? ORDER BY repository
                """,
                (local_issue,),
            ).fetchall()
            if len(destinations) != 1:
                _fail("destination_required" if not destinations else "destination_ambiguous")
            if str(destinations[0][0]) != canonical:
                _fail("grant_scope_mismatch", "repository")
            existing = connection.execute(
                """
                SELECT g.grant_id, g.issue_id, g.repository, g.action, g.issuer, g.task_ref,
                       g.issued_at, g.expires_at, g.revoked_at, g.revocation_generation,
                       b.policy_revision
                FROM task_grants AS g
                LEFT JOIN task_grant_policies AS b ON b.grant_id = g.grant_id
                WHERE g.issuer = ? AND g.task_ref = ?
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
                if tuple(existing[1:8]) != scope or existing[10] != reviewed:
                    _fail("task_reference_conflict", "task_ref")
                return AuthorityResult(
                    "revoked" if existing[8] is not None else "active",
                    local_issue,
                    repository=canonical,
                    policy_revision=reviewed,
                    grant_id=str(existing[0]),
                    action=selected_action,
                    issuer=selected_issuer,
                    task_ref=selected_task,
                    issued_at=issued_text,
                    expires_at=expires_text,
                    revocation_generation=int(existing[9]),
                )
            # The policy may have changed since the operator reviewed it.
            if str(destinations[0][1]) != reviewed:
                _fail("policy_revision_mismatch", "policy_revision")
            # Compare instants: stored text sorts wrongly across fractional precisions.
            starts, ends = (
                _instant(issued_text, "issued_at")[1],
                _instant(expires_text, "expires_at")[1],
            )
            for other_start, other_end in connection.execute(
                """
                SELECT issued_at, expires_at FROM task_grants
                WHERE issue_id = ? AND repository = ? AND action = ? AND revoked_at IS NULL
                """,
                (local_issue, canonical, selected_action),
            ).fetchall():
                if (
                    _instant(other_start, "issued_at")[1] < ends
                    and _instant(other_end, "expires_at")[1] > starts
                ):
                    _fail("overlapping_task_grant", "task_ref")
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
                "INSERT INTO task_grant_policies VALUES (?, ?)", (grant_id, reviewed)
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
        policy_revision=reviewed,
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
    _issued_text, issued = _instant(row[5], "issued_at")
    _expires_text, expires = _instant(row[6], "expires_at")
    now = datetime.now(UTC)
    status = (
        "revoked"
        if row[7] is not None
        else "expired"
        if now >= expires
        else "not_current"
        if now < issued
        else "active"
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


def _json_string_map(value: object) -> dict[str, str] | None:
    try:
        decoded = json.loads(str(value))
    except json.JSONDecodeError, ValueError:
        return None
    if not isinstance(decoded, dict) or not all(
        isinstance(key, str) and isinstance(item, str) for key, item in decoded.items()
    ):
        return None
    return decoded


def _json_string_tuple(value: object) -> tuple[str, ...] | None:
    try:
        decoded = json.loads(str(value))
    except json.JSONDecodeError, ValueError:
        return None
    if not isinstance(decoded, list) or not all(isinstance(item, str) for item in decoded):
        return None
    return tuple(decoded)


type _AuthorityRows = tuple[
    list[tuple[object, ...]], tuple[object, ...] | None, list[tuple[object, ...]]
]


def _read_authority(connection: sqlite3.Connection, issue_id: str) -> _AuthorityRows:
    """Read the destination, its policy and its grants inside the caller's transaction."""
    destinations = connection.execute(
        """
        SELECT repository, policy_revision
        FROM issue_destinations WHERE issue_id = ? ORDER BY repository
        """,
        (issue_id,),
    ).fetchall()
    if len(destinations) != 1:
        return destinations, None, []
    policy = connection.execute(
        """
        SELECT p.ownership, p.filing_permitted, p.commenting_permitted,
               p.remediation_permitted, p.template_required,
               p.attribution_section, p.attribution_fields_json,
               p.attribution_exempt, c.valid_from, c.valid_until,
               c.authorized_labels_json, c.verification_sources_json,
               c.verification_freshness_seconds, c.template_profile,
               c.template_digest, c.template_fields_json, c.no_template_rule,
               s.patterns_digest
        FROM repository_policies AS p
        JOIN repository_policy_constraints AS c
          ON c.repository = p.repository AND c.revision = p.revision
        LEFT JOIN repository_policy_screening AS s
          ON s.repository = p.repository AND s.revision = p.revision
        WHERE p.repository = ? AND p.revision = ?
        """,
        tuple(destinations[0]),
    ).fetchone()
    grants = connection.execute(
        """
        SELECT g.grant_id, g.issuer, g.task_ref, g.issued_at, g.expires_at,
               g.revoked_at, g.revocation_generation, g.revocation_reason, b.policy_revision
        FROM task_grants AS g
        LEFT JOIN task_grant_policies AS b ON b.grant_id = g.grant_id
        WHERE g.issue_id = ? AND g.repository = ? AND g.action = ?
        """,
        (issue_id, destinations[0][0], _GRANT_ACTION),
    ).fetchall()
    return destinations, policy, grants


def resolve_authority(
    db_path: Path | None,
    *,
    issue_id: str,
    immediate_remediation: bool,
    reporting_project: str | None = None,
    reporting_fork: str | None = None,
    caller_actor: str | None = None,
    caller_reference: str | None = None,
) -> AuthorityResult:
    """Fold explicit policy and the current registrar snapshot into one local route."""
    local_issue = _safe_text(issue_id, "issue_id", limit=200)
    if not isinstance(immediate_remediation, bool):
        _fail("invalid_value", "immediate_remediation")
    for field, value in (
        ("reporting_project", reporting_project),
        ("reporting_fork", reporting_fork),
        ("caller_actor", caller_actor),
        ("caller_reference", caller_reference),
    ):
        if value is not None:
            _safe_text(value, field, limit=200)
    connection = open_intake_db(db_path)
    try:
        # One snapshot: a policy and a grant that never coexisted must not combine.
        connection.execute("BEGIN")
        try:
            rows = _read_authority(connection, local_issue)
        finally:
            connection.execute("COMMIT")
    finally:
        connection.close()
    return _fold_authority(local_issue, rows, immediate_remediation=immediate_remediation)


def resolve_remediation_authority(
    connection: sqlite3.Connection, *, issue_id: str
) -> AuthorityResult:
    """Resolve immediate-remediation authority inside the caller's open transaction."""
    return _fold_authority(
        issue_id, _read_authority(connection, issue_id), immediate_remediation=True
    )


def _fold_authority(
    local_issue: str, rows: _AuthorityRows, *, immediate_remediation: bool
) -> AuthorityResult:
    destinations, policy, grants = rows
    if not destinations:
        return AuthorityResult(
            "blocked",
            local_issue,
            reason_code="destination_required",
            next_action="record_destination",
        )
    if len(destinations) != 1:
        return AuthorityResult(
            "blocked",
            local_issue,
            reason_code="destination_ambiguous",
            next_action="resolve_destination",
        )
    repository, policy_revision = str(destinations[0][0]), destinations[0][1]
    if policy is None:
        return AuthorityResult(
            "blocked",
            local_issue,
            repository=repository,
            reason_code="repository_policy_required",
            next_action="record_repository_policy",
        )
    attribution_fields = _json_string_map(policy[6])
    labels = _json_string_tuple(policy[10])
    verifier_sources = _json_string_tuple(policy[11])
    template_fields = _json_string_map(policy[15])
    if (
        attribution_fields is None
        or labels is None
        or verifier_sources is None
        or template_fields is None
    ):
        return AuthorityResult(
            "blocked",
            local_issue,
            repository=repository,
            reason_code="repository_policy_invalid",
            next_action="repair_repository_policy",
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
        attribution_fields=attribution_fields,
        attribution_exempt=bool(policy[7]),
        policy_valid_from=str(policy[8]),
        policy_valid_until=str(policy[9]),
        authorized_labels=labels,
        verification_sources=verifier_sources,
        verification_freshness_seconds=int(str(policy[12])),
        template_profile=None if policy[13] is None else str(policy[13]),
        template_digest=None if policy[14] is None else str(policy[14]),
        template_fields=template_fields,
        no_template_rule=bool(policy[16]),
        screening_digest=None if policy[17] is None else str(policy[17]),
    )
    _, valid_from = _instant(base.policy_valid_from, "valid_from")
    _, valid_until = _instant(base.policy_valid_until, "valid_until")
    now = datetime.now(UTC)
    if not valid_from <= now < valid_until:
        return replace(
            base,
            status="blocked",
            reason_code="repository_policy_stale",
            next_action="refresh_repository_policy",
        )
    if base.ownership == "third_party":
        return replace(
            base,
            status="routed",
            route="overnight",
            reason_code="third_party_target",
            next_action="queue_overnight",
        )
    if base.ownership == "unknown":
        return replace(
            base,
            status="blocked",
            reason_code="ownership_unknown",
            next_action="record_ownership",
        )
    if base.ownership != "personal":
        return replace(
            base,
            status="blocked",
            reason_code="ownership_invalid",
            next_action="repair_repository_policy",
        )
    if not immediate_remediation:
        return replace(
            base,
            status="routed",
            route="overnight",
            reason_code="personal_without_immediate_fix",
            next_action="queue_overnight",
        )
    if not base.filing_permitted or not base.remediation_permitted:
        return replace(
            base,
            status="blocked",
            reason_code="permission_required",
            next_action="review_permissions",
        )
    # Stored text sorts wrongly across fractional precisions, so order by instant.
    grants = sorted(
        grants,
        key=lambda row: (_instant(row[3], "issued_at")[1], str(row[0])),
        reverse=True,
    )
    active = []
    for row in grants:
        _, issued = _instant(row[3], "issued_at")
        _, expires = _instant(row[4], "expires_at")
        # A grant counts only under the policy revision it was issued for.
        if row[5] is None and issued <= now < expires and row[8] == policy_revision:
            active.append(row)
    if len(active) > 1:
        return replace(
            base,
            status="blocked",
            reason_code="task_grant_ambiguous",
            next_action="revoke_overlapping_grants",
        )
    if not active:
        reason = "task_grant_required"
        if grants:
            latest = grants[0]
            _, latest_issued = _instant(latest[3], "issued_at")
            _, latest_expires = _instant(latest[4], "expires_at")
            if latest[5] is not None:
                reason = (
                    "task_grant_policy_changed"
                    if latest[7] == _POLICY_CHANGED
                    else "task_grant_revoked"
                )
            elif latest_issued <= now < latest_expires:
                reason = "task_grant_policy_changed"
            elif now >= latest_expires:
                reason = "task_grant_expired"
            elif now < latest_issued:
                reason = "task_grant_not_current"
        return replace(
            base,
            status="blocked",
            reason_code=reason,
            next_action="request_task_grant",
        )
    grant = active[0]
    return replace(
        base,
        status="authorized",
        route="immediate",
        reason_code="authorized",
        next_action="continue_duplicate_check",
        grant_id=str(grant[0]),
        action=_GRANT_ACTION,
        issuer=str(grant[1]),
        task_ref=str(grant[2]),
        issued_at=str(grant[3]),
        expires_at=str(grant[4]),
        revocation_generation=int(str(grant[6])),
    )


def validate_publication_verification(
    *,
    policy: AuthorityResult,
    observations: Sequence[Mapping[str, object]],
    verification: Mapping[str, object],
    now: datetime | None = None,
) -> VerificationResult:
    """Purely validate trusted reproduction facts without starting or storing work."""
    current = datetime.now(UTC) if now is None else now.astimezone(UTC)
    if not observations:
        return VerificationResult(False, "observation_scope_required")
    verifier = verification.get("verifier")
    if not isinstance(verifier, str) or verifier not in policy.verification_sources:
        return VerificationResult(False, "verification_source_unapproved")
    try:
        _safe_text(verification.get("run_reference"), "run_reference", limit=300)
        _, verified_at = _instant(verification.get("verified_at"), "verified_at")
    except AuthorityError:
        return VerificationResult(False, "verification_provenance_invalid")
    if (
        verified_at > current
        or (current - verified_at).total_seconds() > policy.verification_freshness_seconds
    ):
        return VerificationResult(False, "verification_stale")
    expected_ids = tuple(str(item.get("observation_id")) for item in observations)
    supplied_ids = verification.get("observation_ids")
    if not isinstance(supplied_ids, list) or tuple(supplied_ids) != expected_ids:
        return VerificationResult(False, "observation_scope_mismatch")
    supplied_digests = verification.get("public_text_digests")
    expected_digests = {
        str(item.get("observation_id")): item.get("public_text_digest") for item in observations
    }
    if supplied_digests != expected_digests:
        return VerificationResult(False, "public_text_digest_mismatch")
    for field in ("target_name", "dependency_version", "dependency_revision"):
        values = {item.get(field) for item in observations}
        if len(values) != 1 or verification.get(field) not in values:
            return VerificationResult(False, "verification_scope_mismatch")
    expected = verification.get("expected")
    actual = verification.get("actual")
    if not isinstance(expected, str) or not isinstance(actual, str) or expected == actual:
        return VerificationResult(False, "reproduction_not_distinct")
    if verification.get("verdict") not in {"reproduced", "not_reproduced"}:
        return VerificationResult(False, "verification_verdict_invalid")
    return VerificationResult(True, "verified")
