"""Immediate-fix handoff for a verified existing GitHub issue."""

import hashlib
import json
import re
import sqlite3
import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from incedental.authority import AuthorityResult, resolve_authority
from incedental.github import (
    GitHubError,
    Issue,
    RepositoryItem,
    list_repository_items,
    read_issue,
    read_pull_request,
)
from incedental.intake_db import open_intake_db, write_transaction


class PublicationError(Exception):
    """A publication request failed with a fixed safe reason."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


@dataclass(frozen=True, slots=True)
class PublicationResult:
    """Safe machine-readable immediate-fix handoff result."""

    issue_id: str
    disposition: str
    repository: str | None = None
    number: int | None = None
    url: str | None = None
    attribution_status: str = "not_checked"
    authority: AuthorityResult | None = None
    outcome: str | None = None
    remediation_authorized: bool = False
    reason_code: str | None = None
    next_action: str = "inspect_authority"

    def as_dict(self) -> dict[str, object]:
        grant: dict[str, object] | None = None
        if self.authority is not None and self.authority.grant_id is not None:
            grant = {
                "grant_id": self.authority.grant_id,
                "issuer": self.authority.issuer,
                "task_ref": self.authority.task_ref,
                "action": self.authority.action,
            }
        return {
            "schema_version": 1,
            "issue_id": self.issue_id,
            "disposition": self.disposition,
            "repository": self.repository,
            "number": self.number,
            "url": self.url,
            "attribution_status": self.attribution_status,
            "grant": grant,
            "outcome": self.outcome,
            "remediation_authorized": self.remediation_authorized,
            "reason_code": self.reason_code,
            "next_action": self.next_action,
        }


@dataclass(frozen=True, slots=True)
class DuplicateCandidate:
    """One plausible typed duplicate candidate."""

    kind: str
    number: int
    state: str
    title: str
    url: str


@dataclass(frozen=True, slots=True)
class DuplicateCoverage:
    """Complete-or-deferred duplicate evidence for later policy evaluation."""

    complete: bool
    disposition: str
    candidates: tuple[DuplicateCandidate, ...] = ()
    qualifying_issue: int | None = None
    reason_code: str | None = None


def _candidate_matches(item: RepositoryItem, terms: Sequence[str]) -> bool:
    words = {token for token in re.findall(r"[a-z0-9]+", f"{item.title}\n{item.body}".casefold())}
    requested = tuple(term.casefold().strip() for term in terms if term.strip())
    return bool(requested) and all(term in words for term in requested)


def fold_duplicate_coverage(candidates: Sequence[DuplicateCandidate]) -> DuplicateCoverage:
    """Deduplicate validated candidates and derive an order-invariant disposition."""
    distinct: dict[tuple[str, int], DuplicateCandidate] = {}
    for candidate in candidates:
        identity = (candidate.kind, candidate.number)
        prior = distinct.setdefault(identity, candidate)
        if prior != candidate:
            return DuplicateCoverage(False, "deferred", reason_code="gh_conflicting_listing")
    ordered = tuple(sorted(distinct.values(), key=lambda item: (item.number, item.kind)))
    if not ordered:
        return DuplicateCoverage(True, "novel")
    issues = [candidate for candidate in ordered if candidate.kind == "issue"]
    if issues:
        return DuplicateCoverage(
            True,
            "duplicate",
            ordered,
            qualifying_issue=issues[0].number,
        )
    return DuplicateCoverage(True, "pending", ordered, reason_code="pull_request_evidence_only")


def discover_duplicate_candidates(repo: str, *, terms: Sequence[str]) -> DuplicateCoverage:
    """Fold complete typed inventory into deterministic duplicate evidence."""
    try:
        inventory = list_repository_items(repo)
        plausible = [item for item in inventory if _candidate_matches(item, terms)]
        candidates: list[DuplicateCandidate] = []
        for item in plausible:
            if item.kind == "issue":
                candidates.append(
                    DuplicateCandidate(item.kind, item.number, item.state, item.title, item.url)
                )
                continue
            pull = read_pull_request(repo, item.number)
            candidates.append(
                DuplicateCandidate(pull.kind, pull.number, pull.state, pull.title, pull.url)
            )
    except GitHubError as error:
        return DuplicateCoverage(False, "deferred", reason_code=error.reason)
    return fold_duplicate_coverage(candidates)


def _blocked(
    issue_id: str,
    reason: str,
    *,
    authority: AuthorityResult | None = None,
    repository: str | None = None,
    number: int | None = None,
    url: str | None = None,
    attribution_status: str = "not_checked",
    next_action: str = "inspect_authority",
) -> PublicationResult:
    return PublicationResult(
        issue_id,
        "blocked",
        repository=repository,
        number=number,
        url=url,
        attribution_status=attribution_status,
        authority=authority,
        reason_code=reason,
        next_action=next_action,
    )


def _attribution_status(issue: Issue, authority: AuthorityResult) -> str:
    if authority.attribution_exempt:
        return "exempt"
    section = authority.attribution_section
    fields = authority.attribution_fields
    if section is None or not fields:
        return "missing"
    lines = issue.body.replace("\r\n", "\n").splitlines()
    try:
        start = next(index for index, line in enumerate(lines) if line.strip() == section)
    except StopIteration:
        return "missing"
    scoped: list[str] = []
    for line in lines[start + 1 :]:
        if line.startswith("### "):
            break
        scoped.append(line.strip())
    available: dict[str, str] = {}
    for line in scoped:
        if ":" not in line:
            continue
        key, value = line.split(":", 1)
        available[key.strip()] = value.strip()
    return (
        "verified"
        if all(available.get(key) == value for key, value in fields.items())
        else "incomplete"
    )


def _record_reuse(
    db_path: Path | None,
    *,
    issue: Issue,
    authority: AuthorityResult,
    caller_actor: str | None,
    caller_reference: str | None,
) -> None:
    if authority.grant_id is None or authority.policy_revision is None:
        raise PublicationError("authority_incomplete")
    binding_document = {
        "issue_id": authority.issue_id,
        "repository": issue.repo,
        "number": issue.number,
        "policy_revision": authority.policy_revision,
        "grant_id": authority.grant_id,
        "grant_generation": authority.revocation_generation,
        "outcome": "reused",
    }
    binding = hashlib.sha256(
        json.dumps(binding_document, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()
    action_id = str(uuid.uuid5(uuid.NAMESPACE_URL, f"incedental:{issue.url}"))
    operation_id = f"reuse-{binding[:32]}"
    effect_id = str(uuid.uuid5(uuid.NAMESPACE_URL, f"incedental-effect:{issue.url}"))
    recorded_at = datetime.now(UTC).isoformat().replace("+00:00", "Z")
    connection = open_intake_db(db_path)
    try:
        with write_transaction(connection):
            connection.execute(
                """
                INSERT OR IGNORE INTO publication_actions (
                    action_id, issue_id, repository, operation_id, action_kind,
                    state, policy_revision, grant_id, grant_generation,
                    binding_digest, match_evidence_json, caller_actor,
                    caller_reference, prepared_at, confirmed_at
                ) VALUES (?, ?, ?, ?, 'reuse', 'confirmed', ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    action_id,
                    authority.issue_id,
                    issue.repo,
                    operation_id,
                    authority.policy_revision,
                    authority.grant_id,
                    authority.revocation_generation,
                    binding,
                    json.dumps(
                        {"kind": "verified_link", "number": issue.number},
                        separators=(",", ":"),
                    ),
                    caller_actor,
                    caller_reference,
                    recorded_at,
                    recorded_at,
                ),
            )
            connection.execute(
                """
                INSERT OR IGNORE INTO publication_effects (
                    effect_id, action_id, issue_id, repository, issue_number,
                    url, effect_kind, verified_at
                ) VALUES (?, ?, ?, ?, ?, ?, 'reused', ?)
                """,
                (
                    effect_id,
                    action_id,
                    authority.issue_id,
                    issue.repo,
                    issue.number,
                    issue.url,
                    recorded_at,
                ),
            )
    except sqlite3.Error as error:
        raise PublicationError("publication_record_failed") from error
    finally:
        connection.close()


def ensure_issue(
    db_path: Path | None,
    *,
    issue_id: str,
    caller_actor: str | None = None,
    caller_reference: str | None = None,
) -> PublicationResult:
    """Return a verified qualifying link only while explicit authority is current."""
    authority = resolve_authority(
        db_path,
        issue_id=issue_id,
        immediate_remediation=True,
        caller_actor=caller_actor,
        caller_reference=caller_reference,
    )
    if authority.status != "authorized":
        return _blocked(
            issue_id,
            authority.reason_code or "authority_required",
            authority=authority,
            repository=authority.repository,
        )
    if authority.repository is None:
        return _blocked(issue_id, "destination_required", authority=authority)
    connection = open_intake_db(db_path)
    try:
        links = connection.execute(
            """
            SELECT repository, issue_number FROM issue_links
            WHERE issue_id = ? ORDER BY repository, issue_number
            """,
            (issue_id,),
        ).fetchall()
    finally:
        connection.close()
    matching = [row for row in links if str(row[0]) == authority.repository]
    if len(matching) != 1 or len(links) != 1:
        return _blocked(
            issue_id,
            "qualifying_issue_required",
            authority=authority,
            repository=authority.repository,
            next_action="queue_for_publication",
        )
    number = int(matching[0][1])
    try:
        issue = read_issue(authority.repository, number)
    except GitHubError:
        return _blocked(
            issue_id,
            "remote_issue_unavailable",
            authority=authority,
            repository=authority.repository,
            number=number,
            next_action="retry_verification",
        )
    status = _attribution_status(issue, authority)
    if status not in {"verified", "exempt"}:
        return _blocked(
            issue_id,
            "required_attribution_missing",
            authority=authority,
            repository=issue.repo,
            number=issue.number,
            url=issue.url,
            attribution_status="missing" if status == "missing" else "incomplete",
            next_action="add_required_attribution",
        )
    refreshed = resolve_authority(
        db_path,
        issue_id=issue_id,
        immediate_remediation=True,
        caller_actor=caller_actor,
        caller_reference=caller_reference,
    )
    if refreshed.status != "authorized":
        return _blocked(
            issue_id,
            refreshed.reason_code or "authority_expired",
            authority=refreshed,
            repository=issue.repo,
            number=issue.number,
            url=issue.url,
            attribution_status=status,
        )
    _record_reuse(
        db_path,
        issue=issue,
        authority=refreshed,
        caller_actor=caller_actor,
        caller_reference=caller_reference,
    )
    return PublicationResult(
        issue_id,
        "ready",
        repository=issue.repo,
        number=issue.number,
        url=issue.url,
        attribution_status=status,
        authority=refreshed,
        outcome="reused",
        remediation_authorized=True,
        next_action="begin_remediation",
    )
