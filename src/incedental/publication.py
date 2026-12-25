"""Immediate-fix handoff for a verified existing GitHub issue."""

import base64
import hashlib
import json
import re
import sqlite3
import uuid
from collections.abc import Callable, Mapping, Sequence
from contextlib import suppress
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import cast

from incedental.authority import (
    AuthorityResult,
    resolve_authority,
    resolve_remediation_authority,
    validate_publication_verification,
)
from incedental.config import ProfileError, ProfileReadError, load_profile
from incedental.decisions import PolicyResult, evaluate_decision_policy, iter_decision_timeline
from incedental.github import (
    GitHubError,
    Issue,
    Post,
    RepositoryItem,
    create_issue,
    list_repository_items,
    prepare_create,
    read_issue,
    read_pull_request,
    reconcile_create,
)
from incedental.intake_db import default_db_path, open_intake_db, write_transaction
from incedental.intake_match import normalize_coordinate
from incedental.parser import markdown_prose_lines
from incedental.pii import ScanError, patterns_digest, scan_strings
from incedental.template import Section, TemplateReadError, render_template, template_output

_OPERATION_MARKER = "<!-- incedental-op:"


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


@dataclass(frozen=True, slots=True)
class PublicationCoordinate:
    """One normalized affected version/revision coordinate."""

    version: str | None
    revision: str | None


@dataclass(frozen=True, slots=True)
class CurrentPublication:
    """Current duplicate and decision-policy disposition."""

    disposition: str
    reason_code: str
    rationale: str | None = None
    qualifying_issue: int | None = None


@dataclass(frozen=True, slots=True)
class PublicSource:
    """Explicitly publishable observation content frozen by identity and digest."""

    observation_id: str
    coordinate: PublicationCoordinate
    text: str
    text_digest: str


@dataclass(frozen=True, slots=True)
class InvestigationScope:
    """Public, coordinate-scoped input exposed to trusted callbacks."""

    issue_id: str
    target_name: str
    generation: str
    coordinates: tuple[PublicationCoordinate, ...]
    sources_by_coordinate: Mapping[PublicationCoordinate, tuple[PublicSource, ...]]


@dataclass(frozen=True, slots=True)
class TrustedVerifier:
    """Operator-approved stable verifier identity; inventory remains production-owned."""

    name: str


@dataclass(frozen=True, slots=True)
class ReproductionResult:
    """Typed benign functional result returned by the trusted callback."""

    coordinate: PublicationCoordinate
    observation_ids: tuple[str, ...]
    text_digests: tuple[str, ...]
    run_reference: str
    verified_at: str
    expected: str
    actual: str
    verdict: str


@dataclass(frozen=True, slots=True)
class InvestigationResult:
    """Safe claim/start/completion outcome."""

    status: str
    reason_code: str
    claim_id: str | None = None
    generation: str | None = None
    owner_token: str | None = None


@dataclass(frozen=True, slots=True)
class EvidenceSelection:
    """Verified explicit public content and local provenance for drafting."""

    status: str
    reason_code: str
    content: tuple[str, ...] = ()
    observation_ids: tuple[str, ...] = ()
    text_digests: tuple[str, ...] = ()
    claim_id: str | None = None
    generation: str | None = None


@dataclass(frozen=True, slots=True)
class PublicReport:
    """Exact explicit-public report ready for marker insertion and screening."""

    title: str
    body: str
    labels: tuple[str, ...]


def _identifier_words(identifier: str) -> frozenset[str]:
    return frozenset(re.findall(r"[a-z0-9]+", identifier.casefold()))


def _candidate_matches(item: RepositoryItem | Issue, terms: Sequence[str]) -> bool:
    """Return whether the item contains every word of any one identifier in ``terms``."""
    words = _identifier_words(f"{item.title}\n{item.body}")
    return any(wanted and wanted <= words for wanted in map(_identifier_words, terms))


def _duplicate_identifiers(
    repository: str, *, target: str, component: str, code: str | None
) -> tuple[str, ...]:
    """Return the identifiers that make a remote item a possible duplicate.

    Any one of them is enough. The package name is left out in a repository of the same
    name, where it describes nearly every item, unless nothing else is recorded.
    """
    specific = tuple(value for value in (code, component) if value and _identifier_words(value))
    own_name, name = (
        re.sub(r"[^a-z0-9]+", "-", value.casefold())
        for value in (repository.rpartition("/")[2], target)
    )
    if not _identifier_words(target) or (specific and own_name == name):
        return specific
    return (*specific, target)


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


def fold_current_publication(
    coverage: DuplicateCoverage,
    *,
    coordinates: Sequence[PublicationCoordinate],
    policies: Mapping[PublicationCoordinate, PolicyResult],
) -> CurrentPublication:
    """Combine typed duplicate evidence with current per-coordinate policy."""
    if not coverage.complete:
        return CurrentPublication("pending", coverage.reason_code or "inventory_incomplete")
    ordered_coordinates = tuple(sorted(set(coordinates), key=_coordinate_key))
    if not ordered_coordinates:
        return CurrentPublication("pending", "coordinate_required")
    issue_candidates = [item for item in coverage.candidates if item.kind == "issue"]
    open_issues = [item for item in issue_candidates if item.state == "open"]
    if open_issues:
        return CurrentPublication(
            "reuse", "confirmed_open_issue", qualifying_issue=open_issues[0].number
        )
    states = [
        policies.get(coordinate, PolicyResult("none", False, False, "none"))
        for coordinate in ordered_coordinates
    ]
    rationales = tuple(dict.fromkeys(policy.rationale for policy in states if policy.rationale))
    if any(policy.state == "conflict" for policy in states):
        return CurrentPublication("pending", "coordinate_policy_conflict")
    suppressing = [policy for policy in states if policy.suppress and policy.applicable]
    uncovered = [policy for policy in states if not policy.applicable]
    if suppressing and uncovered:
        return CurrentPublication(
            "reassess",
            "coordinate_policy_uncovered",
            rationale=rationales[0] if rationales else None,
        )
    if len(suppressing) == len(states):
        return CurrentPublication(
            "suppress",
            "applicable_sourced_rejection",
            rationale=rationales[0] if rationales else None,
        )
    if len({(policy.state, policy.suppress, policy.applicable) for policy in states}) > 1:
        return CurrentPublication("pending", "coordinate_policy_conflict")
    pull_candidates = [item for item in coverage.candidates if item.kind == "pull_request"]
    if pull_candidates:
        if any(item.state != "merged" for item in pull_candidates):
            return CurrentPublication("pending", "pull_request_evidence_only")
        fixed = [policy for policy in states if policy.state == "fixed" and policy.applicable]
        if len(fixed) == len(states) and all(
            policy.fixed_version is not None or policy.fixed_revision is not None
            for policy in fixed
        ):
            return CurrentPublication("fixed_coverage", "released_fix_covers")
        return CurrentPublication("pending", "merged_pull_without_released_coverage")
    if all(policy.state == "fixed" and policy.applicable for policy in states) and all(
        policy.fixed_version is not None or policy.fixed_revision is not None for policy in states
    ):
        return CurrentPublication("fixed_coverage", "released_fix_covers")
    if issue_candidates:
        return CurrentPublication("pending", "closed_issue_requires_policy")
    if all(policy.state == "none" for policy in states):
        return CurrentPublication("novel", "complete_novel_preflight")
    return CurrentPublication("pending", "policy_requires_review")


def discover_duplicate_candidates(
    repo: str,
    *,
    terms: Sequence[str],
    hold: Callable[[], str | None] = lambda: None,
    dismissed: frozenset[int] = frozenset(),
) -> DuplicateCoverage:
    """Fold complete typed inventory into deterministic duplicate evidence.

    ``hold`` runs before each remote read and stops discovery by returning a reason.
    ``dismissed`` holds the item numbers the operator ruled out for this issue.
    """
    if (reason := hold()) is not None:
        return DuplicateCoverage(False, "deferred", reason_code=reason)
    try:
        inventory = list_repository_items(repo)
        plausible = [
            item
            for item in inventory
            if item.number not in dismissed and _candidate_matches(item, terms)
        ]
        candidates: list[DuplicateCandidate] = []
        for item in plausible:
            if item.kind == "issue":
                candidates.append(
                    DuplicateCandidate(item.kind, item.number, item.state, item.title, item.url)
                )
                continue
            if (reason := hold()) is not None:
                return DuplicateCoverage(False, "deferred", reason_code=reason)
            pull = read_pull_request(repo, item.number)
            candidates.append(
                DuplicateCandidate(pull.kind, pull.number, pull.state, pull.title, pull.url)
            )
    except GitHubError as error:
        return DuplicateCoverage(False, "deferred", reason_code=error.reason)
    return fold_duplicate_coverage(candidates)


def _lost_authority(db_path: Path, issue_id: str) -> str | None:
    """Return why remote reads must stop, or None while the task grant is current."""
    authority = resolve_authority(db_path, issue_id=issue_id, immediate_remediation=True)
    if authority.status == "authorized":
        return None
    return authority.reason_code or "authority_required"


def _recorded_identifiers(
    connection: sqlite3.Connection, issue_id: str, repository: str
) -> tuple[str, ...]:
    row = connection.execute(
        """
        SELECT target_name, diagnostic_component, diagnostic_code
        FROM issues WHERE issue_id=?
        """,
        (issue_id,),
    ).fetchone()
    if row is None:
        raise PublicationError("issue_not_found")
    return _duplicate_identifiers(
        repository,
        target=str(row[0]),
        component=str(row[1]),
        code=None if row[2] is None else str(row[2]),
    )


def _production_duplicate_preflight(
    db_path: Path, issue_id: str, repository: str
) -> tuple[DuplicateCoverage, CurrentPublication, InvestigationScope]:
    """Load current local policy and complete typed remote inventory from stable identifiers."""
    connection = open_intake_db(db_path)
    try:
        terms = _recorded_identifiers(connection, issue_id, repository)
        scope, policies = _load_investigation_scope(connection, issue_id)
        dismissed = frozenset(
            int(row[0])
            for row in connection.execute(
                "SELECT item_number FROM duplicate_dismissals WHERE issue_id=? AND repository=?",
                (issue_id, repository),
            )
        )
    finally:
        connection.close()
    if not terms:
        raise PublicationError("duplicate_identifier_required")
    coverage = discover_duplicate_candidates(
        repository,
        terms=terms,
        hold=lambda: _lost_authority(db_path, issue_id),
        dismissed=dismissed,
    )
    disposition = fold_current_publication(
        coverage, coordinates=scope.coordinates, policies=policies
    )
    return coverage, disposition, scope


def _current_final_search(
    db_path: Path, issue_id: str, repository: str
) -> Callable[[InvestigationScope], DuplicateCoverage]:
    def refresh(_scope: InvestigationScope) -> DuplicateCoverage:
        coverage, _disposition, _current = _production_duplicate_preflight(
            db_path, issue_id, repository
        )
        return coverage

    return refresh


def _coordinate_key(coordinate: PublicationCoordinate) -> tuple[str, str]:
    return (coordinate.version or "", coordinate.revision or "")


def _load_investigation_scope(
    connection: sqlite3.Connection, issue_id: str
) -> tuple[InvestigationScope, dict[PublicationCoordinate, PolicyResult]]:
    issue = connection.execute(
        "SELECT target_name, dependency_version, dependency_revision FROM issues WHERE issue_id=?",
        (issue_id,),
    ).fetchone()
    if issue is None:
        raise PublicationError("issue_not_found")
    rows = connection.execute(
        """
        SELECT o.observation_id, COALESCE(o.dependency_version, i.dependency_version),
               COALESCE(o.dependency_revision, i.dependency_revision), p.text
        FROM observations AS o
        JOIN issues AS i ON i.issue_id = o.issue_id
        LEFT JOIN publishable_texts AS p ON p.observation_id = o.observation_id
        WHERE o.issue_id = ? ORDER BY o.observation_id
        """,
        (issue_id,),
    ).fetchall()
    seed = PublicationCoordinate(normalize_coordinate(issue[1]), normalize_coordinate(issue[2]))
    coordinates = {seed}
    sources: dict[PublicationCoordinate, list[PublicSource]] = {}
    for observation_id, version, revision, text in rows:
        coordinate = PublicationCoordinate(
            normalize_coordinate(version), normalize_coordinate(revision)
        )
        coordinates.add(coordinate)
        if text is None:
            continue
        public_text = str(text)
        source = PublicSource(
            str(observation_id),
            coordinate,
            public_text,
            hashlib.sha256(public_text.encode()).hexdigest(),
        )
        sources.setdefault(coordinate, []).append(source)
    ordered_coordinates = tuple(sorted(coordinates, key=_coordinate_key))
    timeline = tuple(iter_decision_timeline(connection, issue_id))
    policies = {
        coordinate: evaluate_decision_policy(
            timeline,
            supplied_version=coordinate.version,
            supplied_revision=coordinate.revision,
        )
        for coordinate in ordered_coordinates
    }
    source_projection = {
        f"{coordinate.version or ''}\0{coordinate.revision or ''}": [
            {"observation_id": source.observation_id, "digest": source.text_digest}
            for source in sorted(values, key=lambda item: item.observation_id)
        ]
        for coordinate, values in sorted(sources.items(), key=lambda item: _coordinate_key(item[0]))
    }
    material = {
        "issue_id": issue_id,
        "destinations": [
            [str(repository), None if revision is None else str(revision)]
            for repository, revision in connection.execute(
                "SELECT repository, policy_revision FROM issue_destinations "
                "WHERE issue_id=? ORDER BY repository",
                (issue_id,),
            )
        ],
        "target_name": str(issue[0]),
        "coordinates": [list(_coordinate_key(coordinate)) for coordinate in ordered_coordinates],
        "policies": {
            f"{coordinate.version or ''}\0{coordinate.revision or ''}": policy.as_dict()
            for coordinate, policy in sorted(
                policies.items(), key=lambda item: _coordinate_key(item[0])
            )
        },
        "sources": source_projection,
    }
    generation = hashlib.sha256(
        json.dumps(material, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()
    frozen_sources = {
        coordinate: tuple(sorted(values, key=lambda item: item.observation_id))
        for coordinate, values in sources.items()
    }
    return (
        InvestigationScope(
            issue_id,
            str(issue[0]),
            generation,
            ordered_coordinates,
            frozen_sources,
        ),
        policies,
    )


def _preflight_reference(
    scope: InvestigationScope, verifier: TrustedVerifier, coverage: DuplicateCoverage
) -> str:
    document = {
        "generation": scope.generation,
        "verifier": verifier.name,
        "coverage": {
            "complete": coverage.complete,
            "disposition": coverage.disposition,
            "reason_code": coverage.reason_code,
        },
        "sources": [
            {
                "observation_id": source.observation_id,
                "version": source.coordinate.version,
                "revision": source.coordinate.revision,
                "digest": source.text_digest,
            }
            for coordinate in scope.coordinates
            for source in scope.sources_by_coordinate.get(coordinate, ())
        ],
    }
    return json.dumps(document, sort_keys=True, separators=(",", ":"))


def _trusted_investigation_preflight(
    db_path: Path, issue_id: str
) -> tuple[AuthorityResult, InvestigationScope, DuplicateCoverage]:
    authority = resolve_authority(db_path, issue_id=issue_id, immediate_remediation=True)
    if authority.status != "authorized" or authority.repository is None:
        raise PublicationError(authority.reason_code or "authority_required")
    connection = open_intake_db(db_path)
    try:
        if (
            connection.execute(
                "SELECT 1 FROM issue_links WHERE issue_id=? LIMIT 1", (issue_id,)
            ).fetchone()
            is not None
        ):
            raise PublicationError("qualifying_issue_already_linked")
        if (
            connection.execute(
                "SELECT 1 FROM publication_actions WHERE issue_id=? LIMIT 1", (issue_id,)
            ).fetchone()
            is not None
        ):
            raise PublicationError("publication_action_exists")
    finally:
        connection.close()
    coverage, disposition, scope = _production_duplicate_preflight(
        db_path, issue_id, authority.repository
    )
    if disposition.disposition != "novel":
        raise PublicationError(disposition.reason_code)
    if (lost := _lost_authority(db_path, issue_id)) is not None:
        raise PublicationError(lost)
    return authority, scope, coverage


def claim_novel_investigation(
    db_path: Path,
    *,
    issue_id: str,
    verifier: TrustedVerifier,
) -> InvestigationResult:
    """Commit one durable owner only after a typed complete novel preflight."""
    try:
        authority, scope, coverage = _trusted_investigation_preflight(db_path, issue_id)
    except PublicationError as error:
        return InvestigationResult("held", error.code)
    if verifier.name not in authority.verification_sources:
        return InvestigationResult(
            "held", "verification_source_unapproved", generation=scope.generation
        )
    if any(not coordinate.version and not coordinate.revision for coordinate in scope.coordinates):
        return InvestigationResult("held", "coordinate_required", generation=scope.generation)
    if any(not scope.sources_by_coordinate.get(coordinate) for coordinate in scope.coordinates):
        return InvestigationResult(
            "held", "publishable_source_required", generation=scope.generation
        )
    claim_id = str(uuid.uuid4())
    owner_token = str(uuid.uuid4())
    claimed_at = datetime.now(UTC).isoformat().replace("+00:00", "Z")
    connection = open_intake_db(db_path)
    try:
        with write_transaction(connection):
            refreshed, _ = _load_investigation_scope(connection, issue_id)
            if refreshed.generation != scope.generation:
                return InvestigationResult(
                    "held", "investigation_generation_changed", generation=refreshed.generation
                )
            existing = connection.execute(
                """
                SELECT claim_id, owner_token, status FROM investigation_claims
                WHERE issue_id=? AND material_generation=?
                """,
                (issue_id, scope.generation),
            ).fetchone()
            if (
                existing is not None
                and str(existing[2]) == "completed"
                and _proof_problem(connection, issue_id, str(existing[0])) is not None
            ):
                # Outdated proof cannot be published. Keep it as history under its own
                # generation so exactly one new claim can verify the same material again.
                connection.execute(
                    "UPDATE investigation_claims SET status='abandoned', "
                    "material_generation=material_generation || ':superseded:' || claim_id "
                    "WHERE claim_id=? AND status='completed'",
                    (str(existing[0]),),
                )
                existing = None
            if existing is not None:
                status_by_state = {
                    "completed": ("shared", "verified_finding_reused"),
                    "abandoned": ("held", "investigation_abandoned"),
                    "claimed": ("in_progress", "investigation_in_progress"),
                }
                status, reason = status_by_state.get(
                    str(existing[2]), ("held", "investigation_state_invalid")
                )
                return InvestigationResult(
                    status,
                    reason,
                    str(existing[0]),
                    scope.generation,
                )
            connection.execute(
                """
                INSERT INTO investigation_claims (
                    claim_id, issue_id, material_generation, preflight_reference,
                    owner_token, status, claimed_at
                ) VALUES (?, ?, ?, ?, ?, 'claimed', ?)
                """,
                (
                    claim_id,
                    issue_id,
                    scope.generation,
                    _preflight_reference(scope, verifier, coverage),
                    owner_token,
                    claimed_at,
                ),
            )
    finally:
        connection.close()
    return InvestigationResult(
        "claimed", "investigation_claimed", claim_id, scope.generation, owner_token
    )


def _abandon_claim(connection: sqlite3.Connection, claim_id: str) -> None:
    connection.execute(
        "UPDATE investigation_claims SET status='abandoned', completed_at=? "
        "WHERE claim_id=? AND status='claimed'",
        (datetime.now(UTC).isoformat().replace("+00:00", "Z"), claim_id),
    )


def _close_unfinished_claim(db_path: Path, claim: InvestigationResult, *, abandon: bool) -> None:
    """Abandon an owner's failed claim, or release it when nothing was learned."""
    connection = open_intake_db(db_path)
    try:
        with write_transaction(connection):
            if abandon:
                _abandon_claim(connection, str(claim.claim_id))
            else:
                connection.execute(
                    "DELETE FROM investigation_claims "
                    "WHERE claim_id=? AND owner_token=? AND status='claimed'",
                    (claim.claim_id, claim.owner_token),
                )
    finally:
        connection.close()


def _verification_policy(connection: sqlite3.Connection, issue_id: str) -> AuthorityResult:
    """Load the verifier rules of the issue's current repository policy."""
    rows = connection.execute(
        """
        SELECT c.verification_sources_json, c.verification_freshness_seconds
        FROM issue_destinations AS d
        JOIN repository_policy_constraints AS c
          ON c.repository = d.repository AND c.revision = d.policy_revision
        WHERE d.issue_id = ?
        """,
        (issue_id,),
    ).fetchall()
    if len(rows) != 1:
        raise PublicationError("repository_policy_required")
    try:
        sources = json.loads(str(rows[0][0]))
    except ValueError as error:
        raise PublicationError("repository_policy_invalid") from error
    if not isinstance(sources, list) or not all(isinstance(item, str) for item in sources):
        raise PublicationError("repository_policy_invalid")
    return AuthorityResult(
        "policy",
        issue_id,
        verification_sources=tuple(sources),
        verification_freshness_seconds=int(rows[0][1]),
    )


def _proof_records(connection: sqlite3.Connection, claim_id: str | None) -> list[list[str | None]]:
    """Return every recorded fact of a claim's proof, as the dispatch binding stores it."""
    return [
        [None if value is None else str(value) for value in row]
        for row in connection.execute(
            """
            SELECT verification_id, observation_id, dependency_version, dependency_revision,
                   verifier, run_reference, expected, actual, verified_at
            FROM verification_records WHERE claim_id=? ORDER BY verification_id
            """,
            (claim_id,),
        )
    ]


def _proof_problem(connection: sqlite3.Connection, issue_id: str, claim_id: str) -> str | None:
    """Return why a claim's recorded proof fails the current policy, or None if it holds."""
    try:
        policy = _verification_policy(connection, issue_id)
    except PublicationError as error:
        return error.code
    now = datetime.now(UTC)
    records = connection.execute(
        "SELECT verifier, verified_at FROM verification_records WHERE claim_id=?", (claim_id,)
    ).fetchall()
    if not records:
        return "verification_sources_incomplete"
    for verifier, verified_at in records:
        if str(verifier) not in policy.verification_sources:
            return "verification_source_unapproved"
        try:
            instant = datetime.fromisoformat(str(verified_at).replace("Z", "+00:00"))
        except ValueError:
            return "verification_provenance_invalid"
        if instant.tzinfo is None:
            return "verification_provenance_invalid"
        if not 0 <= (now - instant).total_seconds() <= policy.verification_freshness_seconds:
            return "verification_stale"
    return None


def record_publication_verification(
    db_path: Path,
    *,
    claim_id: str,
    owner_token: str,
    generation: str,
    results: Sequence[ReproductionResult],
    verifier: TrustedVerifier,
) -> None:
    """Conditionally complete only the matching owner and frozen material generation."""
    precheck = open_intake_db(db_path)
    try:
        issue_row = precheck.execute(
            "SELECT issue_id FROM investigation_claims WHERE claim_id=?",
            (claim_id,),
        ).fetchone()
    finally:
        precheck.close()
    if issue_row is None:
        raise PublicationError("investigation_stale")
    try:
        _authority, refreshed_scope, _coverage = _trusted_investigation_preflight(
            db_path, str(issue_row[0])
        )
    except PublicationError as error:
        raise PublicationError("investigation_preflight_changed") from error
    if refreshed_scope.generation != generation:
        raise PublicationError("investigation_generation_changed")
    connection = open_intake_db(db_path)
    try:
        with write_transaction(connection):
            claim = connection.execute(
                """
                SELECT issue_id, material_generation, preflight_reference, owner_token, status
                FROM investigation_claims WHERE claim_id=?
                """,
                (claim_id,),
            ).fetchone()
            if claim is None or claim[3] != owner_token:
                raise PublicationError("investigation_owner_mismatch")
            if claim[1] != generation or claim[4] != "claimed":
                raise PublicationError("investigation_stale")
            scope, _policies = _load_investigation_scope(connection, str(claim[0]))
            if scope.generation != generation:
                raise PublicationError("investigation_generation_changed")
            preflight = json.loads(str(claim[2]))
            if verifier.name != preflight.get("verifier"):
                raise PublicationError("investigation_verifier_changed")
            by_coordinate = {result.coordinate: result for result in results}
            # Several results for one coordinate could disagree, so none of them is proof.
            if len(by_coordinate) != len(results) or set(by_coordinate) != set(scope.coordinates):
                _abandon_claim(connection, claim_id)
                raise PublicationError("verification_scope_incomplete")
            verifier_name = str(preflight["verifier"])
            policy = _verification_policy(connection, scope.issue_id)
            for coordinate in scope.coordinates:
                result = by_coordinate[coordinate]
                sources = scope.sources_by_coordinate.get(coordinate, ())
                expected_ids = tuple(source.observation_id for source in sources)
                expected_digests = tuple(source.text_digest for source in sources)
                if (
                    result.observation_ids != expected_ids
                    or result.text_digests != expected_digests
                ):
                    _abandon_claim(connection, claim_id)
                    raise PublicationError("verification_sources_changed")
                observations = tuple(
                    {
                        "observation_id": source.observation_id,
                        "target_name": scope.target_name,
                        "dependency_version": coordinate.version,
                        "dependency_revision": coordinate.revision,
                        "public_text_digest": source.text_digest,
                    }
                    for source in sources
                )
                verification = {
                    "verifier": verifier_name,
                    "run_reference": result.run_reference,
                    "verified_at": result.verified_at,
                    "observation_ids": list(result.observation_ids),
                    "public_text_digests": dict(
                        zip(result.observation_ids, result.text_digests, strict=True)
                    ),
                    "target_name": scope.target_name,
                    "dependency_version": coordinate.version,
                    "dependency_revision": coordinate.revision,
                    "expected": result.expected,
                    "actual": result.actual,
                    "verdict": result.verdict,
                }
                validation = validate_publication_verification(
                    policy=policy,
                    observations=observations,
                    verification=verification,
                )
                if not validation.valid:
                    raise PublicationError(validation.reason_code)
                if result.verdict != "reproduced":
                    raise PublicationError("verification_not_reproduced")
                for source in sources:
                    connection.execute(
                        """
                        INSERT INTO verification_records (
                            verification_id, claim_id, observation_id,
                            dependency_version, dependency_revision, verifier,
                            run_reference, expected, actual, verified_at
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            str(uuid.uuid4()),
                            claim_id,
                            source.observation_id,
                            coordinate.version,
                            coordinate.revision,
                            verifier_name,
                            result.run_reference,
                            result.expected,
                            result.actual,
                            result.verified_at,
                        ),
                    )
            connection.execute(
                "UPDATE investigation_claims SET status='completed', completed_at=? "
                "WHERE claim_id=? AND owner_token=? AND status='claimed'",
                (
                    datetime.now(UTC).isoformat().replace("+00:00", "Z"),
                    claim_id,
                    owner_token,
                ),
            )
    except PublicationError as error:
        if error.code in {
            "verification_scope_incomplete",
            "verification_sources_changed",
            "verification_source_unapproved",
            "verification_provenance_invalid",
            "verification_stale",
            "observation_scope_mismatch",
            "public_text_digest_mismatch",
            "verification_scope_mismatch",
            "reproduction_not_distinct",
            "verification_verdict_invalid",
            "verification_not_reproduced",
            "repository_policy_required",
            "repository_policy_invalid",
        }:
            with write_transaction(connection):
                _abandon_claim(connection, claim_id)
        raise
    finally:
        connection.close()


def investigate_novel_issue(
    db_path: Path,
    *,
    issue_id: str,
    verifier: TrustedVerifier,
    reproduce: Callable[[InvestigationScope], Sequence[ReproductionResult]],
) -> InvestigationResult:
    """Run the trusted benign callback once for the committed winning claim."""
    claim = claim_novel_investigation(db_path, issue_id=issue_id, verifier=verifier)
    if claim.status != "claimed":
        return claim
    if claim.owner_token is None or claim.claim_id is None or claim.generation is None:
        return InvestigationResult("held", "investigation_claim_invalid")
    try:
        _authority, scope, _coverage = _trusted_investigation_preflight(db_path, issue_id)
    except PublicationError as error:
        _close_unfinished_claim(db_path, claim, abandon=False)
        return InvestigationResult("held", error.code, claim.claim_id, claim.generation)
    if scope.generation != claim.generation:
        _close_unfinished_claim(db_path, claim, abandon=False)
        return InvestigationResult(
            "held", "investigation_generation_changed", claim.claim_id, claim.generation
        )
    try:
        results = tuple(reproduce(scope))
        record_publication_verification(
            db_path,
            claim_id=claim.claim_id,
            owner_token=claim.owner_token,
            generation=claim.generation,
            results=results,
            verifier=verifier,
        )
    except PublicationError as error:
        # A changed preflight says nothing about the proof, so it must not become a
        # lasting negative finding; every other failure here is one.
        _close_unfinished_claim(
            db_path, claim, abandon=error.code != "investigation_preflight_changed"
        )
        return InvestigationResult("held", error.code, claim.claim_id, claim.generation)
    except Exception:
        _close_unfinished_claim(db_path, claim, abandon=True)
        return InvestigationResult(
            "held", "verification_callback_failed", claim.claim_id, claim.generation
        )
    return InvestigationResult(
        "verified", "verification_recorded", claim.claim_id, claim.generation
    )


def select_publication_evidence(db_path: Path, *, issue_id: str) -> EvidenceSelection:
    """Return only frozen, verified explicit public rows for a completed finding."""
    connection = open_intake_db(db_path)
    try:
        try:
            current, _policies = _load_investigation_scope(connection, issue_id)
        except PublicationError as error:
            return EvidenceSelection("held", error.code)
        # Proof for the current material wins over newer proof for other material.
        claim = connection.execute(
            """
            SELECT claim_id, preflight_reference, material_generation FROM investigation_claims
            WHERE issue_id=? AND status='completed'
            ORDER BY material_generation=? DESC, completed_at DESC LIMIT 1
            """,
            (issue_id, current.generation),
        ).fetchone()
        if claim is None:
            return EvidenceSelection("held", "verification_required")
        preflight = json.loads(str(claim[1]))
        source_rows = preflight.get("sources")
        if not isinstance(source_rows, list) or not source_rows:
            return EvidenceSelection("held", "publishable_source_required")
        records = {
            str(row[0])
            for row in connection.execute(
                "SELECT observation_id FROM verification_records WHERE claim_id=?",
                (claim[0],),
            )
        }
        problem = _proof_problem(connection, issue_id, str(claim[0]))
        if problem is not None:
            return EvidenceSelection("held", problem)
        contents_by_coordinate: dict[tuple[str, str], set[str]] = {}
        observation_ids: list[str] = []
        digests: list[str] = []
        for item in source_rows:
            if not isinstance(item, dict):
                return EvidenceSelection("held", "verification_sources_invalid")
            observation_id = str(item.get("observation_id"))
            if observation_id not in records:
                return EvidenceSelection("held", "verification_sources_incomplete")
            row = connection.execute(
                """
                SELECT p.text FROM publishable_texts AS p
                JOIN observations AS o ON o.observation_id=p.observation_id
                WHERE p.observation_id=? AND o.issue_id=?
                """,
                (observation_id, issue_id),
            ).fetchone()
            if row is None:
                return EvidenceSelection("held", "publishable_source_missing")
            text = str(row[0])
            digest = hashlib.sha256(text.encode()).hexdigest()
            if digest != item.get("digest"):
                return EvidenceSelection("held", "publishable_text_changed")
            coordinate = (str(item.get("version") or ""), str(item.get("revision") or ""))
            contents_by_coordinate.setdefault(coordinate, set()).add(text)
            observation_ids.append(observation_id)
            digests.append(digest)
        if any(len(values) != 1 for values in contents_by_coordinate.values()):
            return EvidenceSelection("held", "conflicting_public_facts")
        content = tuple(
            next(iter(contents_by_coordinate[coordinate]))
            for coordinate in sorted(contents_by_coordinate)
        )
        ordered = sorted(zip(observation_ids, digests, strict=True))
        return EvidenceSelection(
            status="ready",
            reason_code="verified_publication_evidence",
            content=content,
            observation_ids=tuple(item[0] for item in ordered),
            text_digests=tuple(item[1] for item in ordered),
            claim_id=str(claim[0]),
            generation=str(claim[2]),
        )
    finally:
        connection.close()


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


def _visible_lines(body: str) -> list[str]:
    """Return the lines a reader sees as text: no comments, fenced code or indented code."""
    prose = "\n".join(markdown_prose_lines(body))
    # The placeholder keeps text beside a comment from turning into a line of its own.
    shown = re.sub(r"<!--.*?(?:-->|\Z)", "|", prose, flags=re.DOTALL)
    return [line for line in shown.splitlines() if re.match(r" {4}| {0,3}\t", line) is None]


def _attribution_status(issue: Issue, authority: AuthorityResult) -> str:
    if authority.attribution_exempt:
        return "exempt"
    section = authority.attribution_section
    fields = authority.attribution_fields
    if section is None or not fields:
        return "missing"
    lines = _visible_lines(issue.body)
    starts = [index for index, line in enumerate(lines) if line.strip() == section]
    if len(starts) != 1:
        return "missing"
    start = starts[0]
    configured_heading = re.fullmatch(r"(#{1,6})\s+.+", section)
    configured_level = len(configured_heading[1]) if configured_heading is not None else None
    scoped: list[str] = []
    for line in lines[start + 1 :]:
        heading = re.fullmatch(r"(#{1,6})\s+.+", line.strip())
        if heading is not None and (
            configured_level is None or len(heading[1]) <= configured_level
        ):
            break
        scoped.append(line.strip())
    available: dict[str, str] = {}
    for line in scoped:
        if ":" not in line:
            continue
        key, value = line.split(":", 1)
        normalized = key.strip()
        if normalized in available:
            return "incomplete"
        available[normalized] = value.strip()
    return (
        "verified"
        if all(available.get(key) == value for key, value in fields.items())
        else "incomplete"
    )


def _is_dismissed(
    connection: sqlite3.Connection, issue_id: str, repository: str, number: int
) -> bool:
    """Return whether the operator ruled this upstream item out for the local issue."""
    return (
        connection.execute(
            """
            SELECT 1 FROM duplicate_dismissals
            WHERE issue_id=? AND repository=? AND item_number=?
            """,
            (issue_id, repository, number),
        ).fetchone()
        is not None
    )


def _link_existing(connection: sqlite3.Connection, issue_id: str, issue: Issue) -> None:
    """Link a verified existing issue, unless a send may have happened or a link exists."""
    links = connection.execute(
        "SELECT repository, issue_number FROM issue_links WHERE issue_id=?", (issue_id,)
    ).fetchall()
    if links and links != [(issue.repo, issue.number)]:
        raise PublicationError("issue_already_linked")
    if _is_dismissed(connection, issue_id, issue.repo, issue.number):
        raise PublicationError("match_dismissed")
    action = _load_create_action(connection, issue_id)
    if action is not None:
        if str(action[3]) != "prepared":
            raise PublicationError("pending_reconciliation")
        _retire_prepared(connection, action, str(action[8]), "linked_existing_issue")
    connection.execute(
        "INSERT OR IGNORE INTO issue_links VALUES (?, ?, ?)", (issue_id, issue.repo, issue.number)
    )


def _record_reuse(
    db_path: Path | None,
    *,
    issue: Issue,
    authority: AuthorityResult,
    caller_actor: str | None,
    caller_reference: str | None,
    link: bool = False,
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
    # One confirmed reuse record per authority binding, so a renewed grant adds its own row.
    action_id = str(
        uuid.uuid5(uuid.NAMESPACE_URL, f"incedental:{authority.issue_id}:{issue.url}:{binding}")
    )
    operation_id = f"reuse-{binding[:32]}"
    effect_id = str(
        uuid.uuid5(
            uuid.NAMESPACE_URL,
            f"incedental-effect:{authority.issue_id}:{issue.url}",
        )
    )
    recorded_at = datetime.now(UTC).isoformat().replace("+00:00", "Z")
    connection = open_intake_db(db_path)
    try:
        with write_transaction(connection):
            current = resolve_remediation_authority(connection, issue_id=str(authority.issue_id))
            if current.status != "authorized":
                raise PublicationError(current.reason_code or "authority_required")
            if _authority_dispatch_identity(current) != _authority_dispatch_identity(authority):
                raise PublicationError("authority_changed")
            if link:
                _link_existing(connection, str(authority.issue_id), issue)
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
                        {
                            "kind": "explicit_link" if link else "verified_link",
                            "number": issue.number,
                        },
                        separators=(",", ":"),
                    ),
                    caller_actor,
                    caller_reference,
                    recorded_at,
                    recorded_at,
                ),
            )
            stored_action = connection.execute(
                "SELECT issue_id, repository, binding_digest FROM publication_actions "
                "WHERE action_id=?",
                (action_id,),
            ).fetchone()
            if stored_action != (authority.issue_id, issue.repo, binding):
                raise PublicationError("publication_reuse_conflict")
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
            stored_effect = connection.execute(
                "SELECT issue_id, repository, issue_number FROM publication_effects "
                "WHERE effect_id=?",
                (effect_id,),
            ).fetchone()
            if stored_effect != (authority.issue_id, issue.repo, issue.number):
                raise PublicationError("publication_reuse_conflict")
    except sqlite3.Error as error:
        raise PublicationError("publication_record_failed") from error
    finally:
        connection.close()


def ensure_issue(
    db_path: Path | None,
    *,
    issue_id: str,
    profile_patterns: Sequence[str] | None = None,
    caller_actor: str | None = None,
    caller_reference: str | None = None,
) -> PublicationResult:
    """Return a verified qualifying link only while explicit authority is current.

    A new post is screened with the operator profile's patterns, so preparing or sending
    one without ``profile_patterns`` is refused. Reuse and recovery send nothing.
    """
    selected_db = default_db_path() if db_path is None else db_path
    authority = resolve_authority(
        db_path,
        issue_id=issue_id,
        immediate_remediation=True,
        caller_actor=caller_actor,
        caller_reference=caller_reference,
    )
    connection = open_intake_db(selected_db)
    try:
        create_action = connection.execute(
            """
            SELECT repository, state FROM publication_actions
            WHERE issue_id=? AND action_kind='create'
              AND state IN ('prepared','dispatching','pending_reconciliation','confirmed')
            ORDER BY prepared_at DESC LIMIT 1
            """,
            (issue_id,),
        ).fetchone()
        reused = connection.execute(
            "SELECT 1 FROM publication_effects WHERE issue_id=? AND effect_kind='reused' LIMIT 1",
            (issue_id,),
        ).fetchone()
        links = connection.execute(
            """
            SELECT repository, issue_number FROM issue_links
            WHERE issue_id = ? ORDER BY repository, issue_number
            """,
            (issue_id,),
        ).fetchall()
    finally:
        connection.close()
    if authority.status != "authorized":
        if (create_action is None and reused is not None) or (
            create_action is not None and str(create_action[1]) == "confirmed"
        ):
            return _local_confirmed_result(selected_db, issue_id, authority)
        if create_action is not None and str(create_action[1]) in {
            "dispatching",
            "pending_reconciliation",
        }:
            return _sealed_pending_result(issue_id, authority, str(create_action[0]))
        return _blocked(
            issue_id,
            authority.reason_code or "authority_required",
            authority=authority,
            repository=authority.repository,
        )
    if authority.repository is None:
        return _blocked(issue_id, "destination_required", authority=authority)
    unscreened = _blocked(
        issue_id,
        "screening_profile_required",
        authority=authority,
        repository=authority.repository,
        next_action="provide_profile_config",
    )
    if create_action is not None:
        if profile_patterns is None and str(create_action[1]) == "prepared":
            return unscreened
        return publish_novel_issue(
            selected_db,
            issue_id=issue_id,
            initial_coverage=DuplicateCoverage(True, "novel"),
            final_search=_current_final_search(selected_db, issue_id, authority.repository),
            profile_patterns=profile_patterns or (),
            caller_actor=caller_actor,
            caller_reference=caller_reference,
        )
    matching = [row for row in links if str(row[0]) == authority.repository]
    if len(matching) != 1 or len(links) != 1:
        try:
            coverage, disposition, _scope = _production_duplicate_preflight(
                selected_db, issue_id, authority.repository
            )
        except PublicationError as error:
            return _blocked(
                issue_id,
                error.code,
                authority=authority,
                repository=authority.repository,
                next_action="review_publication_preflight",
            )
        if disposition.disposition == "novel":
            selection = select_publication_evidence(selected_db, issue_id=issue_id)
            if selection.status != "ready":
                return _blocked(
                    issue_id,
                    "verification_required",
                    authority=authority,
                    repository=authority.repository,
                    next_action="run_trusted_verification",
                )
            if profile_patterns is None:
                return unscreened
            return publish_novel_issue(
                selected_db,
                issue_id=issue_id,
                initial_coverage=coverage,
                final_search=_current_final_search(selected_db, issue_id, authority.repository),
                profile_patterns=profile_patterns,
                caller_actor=caller_actor,
                caller_reference=caller_reference,
            )
        return _blocked(
            issue_id,
            disposition.reason_code,
            authority=authority,
            repository=authority.repository,
            number=disposition.qualifying_issue,
            next_action="review_duplicate_evidence",
        )
    return _reuse_issue(
        db_path,
        number=int(matching[0][1]),
        authority=authority,
        caller_actor=caller_actor,
        caller_reference=caller_reference,
    )


def link_issue(
    db_path: Path | None,
    *,
    issue_id: str,
    number: int,
    caller_actor: str | None = None,
    caller_reference: str | None = None,
) -> PublicationResult:
    """Link one named open issue in the policy's destination after verifying it.

    Nothing is posted. The issue must satisfy the same checks as reuse, an existing link is
    never replaced, and a send whose outcome is uncertain must be reconciled first.
    """
    selected_db = default_db_path() if db_path is None else db_path
    authority = resolve_authority(
        db_path,
        issue_id=issue_id,
        immediate_remediation=True,
        caller_actor=caller_actor,
        caller_reference=caller_reference,
    )
    connection = open_intake_db(selected_db)
    try:
        action = _load_create_action(connection, issue_id)
        links = connection.execute(
            "SELECT repository, issue_number FROM issue_links WHERE issue_id=?", (issue_id,)
        ).fetchall()
        dismissed = authority.repository is not None and _is_dismissed(
            connection, authority.issue_id, authority.repository, number
        )
    finally:
        connection.close()
    if authority.status != "authorized" or links == [(authority.repository, number)]:
        # Without a profile this can only report stored state or verify the same link.
        return ensure_issue(
            db_path,
            issue_id=issue_id,
            caller_actor=caller_actor,
            caller_reference=caller_reference,
        )
    if authority.repository is None:
        return _blocked(issue_id, "destination_required", authority=authority)
    if links:
        return _blocked(
            issue_id,
            "issue_already_linked",
            authority=authority,
            repository=str(links[0][0]),
            number=int(links[0][1]),
            next_action="review_duplicate_evidence",
        )
    if dismissed:
        # Only the operator decides that a match is a different problem; an agent cannot undo it.
        return _blocked(
            issue_id,
            "match_dismissed",
            authority=authority,
            repository=authority.repository,
            number=number,
            next_action="report_to_operator",
        )
    if action is not None and str(action[3]) != "prepared":
        return _result_pending(issue_id, authority, "pending_reconciliation")
    return _reuse_issue(
        db_path,
        number=number,
        authority=authority,
        caller_actor=caller_actor,
        caller_reference=caller_reference,
        link=True,
    )


def _reuse_issue(
    db_path: Path | None,
    *,
    number: int,
    authority: AuthorityResult,
    caller_actor: str | None,
    caller_reference: str | None,
    link: bool = False,
) -> PublicationResult:
    """Verify one existing issue under current authority and record its reuse."""
    issue_id = str(authority.issue_id)
    selected_db = default_db_path() if db_path is None else db_path
    if authority.repository is None:
        return _blocked(issue_id, "destination_required", authority=authority)
    if (lost := _lost_authority(selected_db, issue_id)) is not None:
        return _blocked(issue_id, lost, authority=authority, repository=authority.repository)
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
    if link:
        connection = open_intake_db(db_path)
        try:
            identifiers = _recorded_identifiers(connection, issue_id, authority.repository)
        finally:
            connection.close()
        if not _candidate_matches(issue, identifiers):
            return _blocked(
                issue_id,
                "issue_does_not_match",
                authority=authority,
                repository=issue.repo,
                number=issue.number,
                url=issue.url,
                next_action="review_duplicate_evidence",
            )
    if issue.state != "open":
        return _blocked(
            issue_id,
            "closed_issue_requires_policy",
            authority=authority,
            repository=issue.repo,
            number=issue.number,
            url=issue.url,
            next_action="review_duplicate_evidence",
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
    if _authority_dispatch_identity(refreshed) != _authority_dispatch_identity(authority):
        # The attribution above was judged by rules that changed during the read.
        return _blocked(
            issue_id,
            "authority_changed",
            authority=refreshed,
            repository=issue.repo,
            number=issue.number,
            url=issue.url,
        )
    try:
        _record_reuse(
            db_path,
            issue=issue,
            authority=refreshed,
            caller_actor=caller_actor,
            caller_reference=caller_reference,
            link=link,
        )
    except PublicationError as error:
        if error.code == "pending_reconciliation":
            return _result_pending(issue_id, authority, error.code)
        return _blocked(
            issue_id,
            error.code,
            authority=authority,
            repository=issue.repo,
            number=issue.number,
            url=issue.url,
            attribution_status=status,
        )
    final = resolve_authority(db_path, issue_id=issue_id, immediate_remediation=True)
    if final.status != "authorized" or _authority_dispatch_identity(
        final
    ) != _authority_dispatch_identity(refreshed):
        return _blocked(
            issue_id,
            "authority_changed"
            if final.status == "authorized"
            else final.reason_code or "authority_required",
            authority=final,
            repository=issue.repo,
            number=issue.number,
            url=issue.url,
            attribution_status=status,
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


def publication_action_binding(value: Mapping[str, object]) -> str:
    """Return the canonical drift digest for every material action input."""
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode()
    ).hexdigest()


def _transport_material(post: Post) -> dict[str, object]:
    return {
        "argv_b64": [base64.b64encode(argument).decode("ascii") for argument in post.argv],
        "stdin_b64": base64.b64encode(post.body).decode("ascii"),
    }


def _parse_public_report(text: str) -> tuple[str, dict[str, str]]:
    fields: dict[str, str] = {}
    attribution: list[str] = []
    in_attribution = False
    for raw_line in text.replace("\r\n", "\n").splitlines():
        line = raw_line.strip()
        if line == "Attribution:":
            in_attribution = True
            continue
        if in_attribution:
            if line:
                attribution.append(line)
            continue
        if ":" not in line:
            continue
        key, value = line.split(":", 1)
        normalized = key.strip()
        if normalized in fields or normalized == "Attribution":
            raise PublicationError("public_report_ambiguous")
        fields[normalized] = value.strip()
    if attribution:
        fields["Attribution"] = "\n".join(attribution)
    title = fields.get("Title", "")
    if not title or "\n" in title:
        raise PublicationError("public_report_incomplete")
    return title, fields


def _parse_affected_coordinates(value: str) -> set[tuple[str | None, str | None]]:
    parts = [part.strip() for part in value.split(",")]
    parsed: dict[str, str] = {}
    for part in parts:
        match = re.fullmatch(r"(version|revision)=([A-Za-z0-9._:+/-]+)", part)
        if match is None or match[1] in parsed:
            raise PublicationError("affected_coordinate_invalid")
        parsed[match[1]] = match[2]
    if not parsed:
        raise PublicationError("affected_coordinate_invalid")
    return {(parsed.get("version"), parsed.get("revision"))}


def _validate_public_report_facts(
    db_path: Path,
    issue_id: str,
    claim_id: str,
    content: Sequence[str],
    parsed: Sequence[tuple[str, dict[str, str]]],
) -> None:
    connection = open_intake_db(db_path)
    try:
        rows = connection.execute(
            """
            SELECT p.text, v.dependency_version, v.dependency_revision,
                   v.expected, v.actual
            FROM verification_records AS v
            JOIN investigation_claims AS c ON c.claim_id=v.claim_id
            JOIN publishable_texts AS p ON p.observation_id=v.observation_id
            JOIN observations AS o ON o.observation_id=v.observation_id
            WHERE c.issue_id=? AND c.claim_id=? AND c.status='completed' AND o.issue_id=?
            """,
            (issue_id, claim_id, issue_id),
        ).fetchall()
    finally:
        connection.close()
    for text, (_title, fields) in zip(content, parsed, strict=True):
        represented = [row for row in rows if str(row[0]) == text]
        if not represented:
            raise PublicationError("verified_public_mismatch")
        expected = {str(row[3]).strip() for row in represented}
        actual = {str(row[4]).strip() for row in represented}
        if expected != {fields.get("Expected", "").strip()} or actual != {
            fields.get("Actual", "").strip()
        }:
            raise PublicationError("verified_public_mismatch")
        affected = _parse_affected_coordinates(fields.get("Affected", ""))
        verified_coordinates = {
            (
                None if version is None else str(version),
                None if revision is None else str(revision),
            )
            for _public, version, revision, _expected, _actual in represented
        }
        if affected != verified_coordinates:
            raise PublicationError("verified_public_mismatch")


def _template_answer(section: Section, value: str | None) -> str | None:
    """Return one validated form answer, or None when an optional field has none."""
    if section.required and not value:
        raise PublicationError("template_field_missing")
    if section.type != "checkboxes":
        if value and section.options and value not in section.options:
            raise PublicationError("template_option_invalid")
        return value or None
    selected = [item.strip() for item in value.split(",")] if value else []
    if len(set(selected)) != len(selected) or not set(selected) <= set(section.options):
        raise PublicationError("template_option_invalid")
    if not set(section.required_options) <= set(selected):
        raise PublicationError("template_option_missing")
    if not selected:
        return None
    return "\n".join(
        f"- [{'x' if option in selected else ' '}] {option}" for option in section.options
    )


def render_publication_report(
    db_path: Path,
    *,
    issue_id: str,
    selection: EvidenceSelection | None = None,
    authority: AuthorityResult | None = None,
) -> PublicReport:
    """Render only verified explicit public rows under one contribution policy.

    A caller that binds the report passes the selection and authority it binds.
    """
    if authority is None:
        authority = resolve_authority(db_path, issue_id=issue_id, immediate_remediation=True)
    if authority.status != "authorized":
        raise PublicationError(authority.reason_code or "authority_required")
    if selection is None:
        selection = select_publication_evidence(db_path, issue_id=issue_id)
    if selection.status != "ready" or not selection.content:
        raise PublicationError(selection.reason_code)
    if selection.claim_id is None or selection.generation is None:
        raise PublicationError("verification_required")
    if any(_OPERATION_MARKER in text for text in selection.content):
        raise PublicationError("operation_marker_forbidden")
    parsed = [_parse_public_report(text) for text in selection.content]
    _validate_public_report_facts(db_path, issue_id, selection.claim_id, selection.content, parsed)
    titles = {title for title, _fields in parsed}
    if len(titles) != 1:
        raise PublicationError("public_report_conflict")
    required = ("Affected", "Steps", "Expected", "Actual", "Attribution")
    if any(not fields.get(field) for _title, fields in parsed for field in required):
        raise PublicationError("public_report_incomplete")
    attribution_fields = authority.attribution_fields or {}
    for _title, fields in parsed:
        attribution = fields["Attribution"].splitlines()
        actual = {
            key.strip(): value.strip()
            for line in attribution
            if ":" in line
            for key, value in (line.split(":", 1),)
        }
        if any(actual.get(key) != value for key, value in attribution_fields.items()):
            raise PublicationError("required_attribution_missing")
    title = next(iter(titles))
    if authority.template_required:
        if any(fields != parsed[0][1] for _title, fields in parsed):
            # One form cannot state several coordinates' facts; never drop any of them.
            raise PublicationError("template_coordinates_unsupported")
        if authority.template_profile is None or authority.template_digest is None:
            raise PublicationError("template_validation_required")
        try:
            rendered = render_template(load_profile(Path(authority.template_profile)))
        except ProfileError, ProfileReadError, TemplateReadError:
            raise PublicationError("template_validation_required") from None
        if rendered.fallback_used:
            raise PublicationError("template_validation_required")
        digest = hashlib.sha256(
            json.dumps(template_output(rendered), sort_keys=True, separators=(",", ":")).encode()
        ).hexdigest()
        if digest != authority.template_digest:
            raise PublicationError("template_changed")
        field_map = authority.template_fields or {}
        public_fields = parsed[0][1]
        sections: list[str] = []
        for section in rendered.sections:
            if section.type == "markdown":
                continue
            key = section.id or section.label
            public_key = field_map.get(key)
            value = None if public_key is None else public_fields.get(public_key)
            answer = _template_answer(section, value)
            if answer is not None:
                sections.append(f"### {section.label}\n\n{answer}")
        if not sections:
            raise PublicationError("template_field_missing")
        labels = rendered.default_labels
        if any(label not in authority.authorized_labels for label in labels):
            raise PublicationError("template_label_unauthorized")
        return _attributed_report(authority, title, "\n\n".join(sections) + "\n", labels)
    if not authority.no_template_rule:
        raise PublicationError("no_template_rule_required")
    facts: list[str] = []
    attribution_lines: dict[str, None] = {}
    for text in selection.content:
        lines = [line.rstrip() for line in text.strip().splitlines()]
        start = next(index for index, line in enumerate(lines) if line.strip() == "Attribution:")
        facts.append("\n".join(lines[:start]).strip())
        attribution_lines.update(
            (line.strip(), None)
            for line in lines[start + 1 :]
            if line.strip() not in {"", "Attribution:"}
        )
    # One attribution section under the policy's own heading, however many reports there are.
    heading = authority.attribution_section or "Attribution:"
    body = "\n\n".join(facts) + "\n" + "\n".join((heading, *attribution_lines)) + "\n"
    return _attributed_report(authority, title, body, authority.authorized_labels)


def _attributed_report(
    authority: AuthorityResult, title: str, body: str, labels: tuple[str, ...]
) -> PublicReport:
    """Refuse a report that would fail the policy's attribution check once posted."""
    if _OPERATION_MARKER in f"{title}\n{body}":
        raise PublicationError("operation_marker_forbidden")
    posted = Issue(str(authority.repository), 1, "open", title, body)
    if _attribution_status(posted, authority) not in {"verified", "exempt"}:
        raise PublicationError("required_attribution_missing")
    return PublicReport(title, body, labels)


def _prepare_post(repository: str, title: str, body: str, labels: Sequence[str]) -> Post:
    try:
        return prepare_create(repository, title, body, tuple(labels))
    except GitHubError as error:
        raise PublicationError("payload_unsendable") from error


def _coverage_generation(coverage: DuplicateCoverage) -> str:
    document = {
        "complete": coverage.complete,
        "disposition": coverage.disposition,
        "reason_code": coverage.reason_code,
        "candidates": [
            [item.kind, item.number, item.state, item.title, item.url]
            for item in coverage.candidates
        ],
    }
    return publication_action_binding(document)


def _load_create_action(connection: sqlite3.Connection, issue_id: str) -> tuple[object, ...] | None:
    row = connection.execute(
        """
        SELECT action_id, repository, operation_id, state, policy_revision,
               grant_id, grant_generation, binding_digest, match_evidence_json,
               caller_actor, caller_reference, version
        FROM publication_actions
        WHERE issue_id=? AND action_kind='create'
        ORDER BY prepared_at DESC LIMIT 1
        """,
        (issue_id,),
    ).fetchone()
    return None if row is None else tuple(row)


def _result_pending(
    issue_id: str, authority: AuthorityResult | None, reason: str
) -> PublicationResult:
    return PublicationResult(
        issue_id,
        "blocked",
        repository=None if authority is None else authority.repository,
        authority=authority,
        reason_code=reason,
        next_action="reconcile_publication" if reason == "pending_reconciliation" else "review",
    )


def _sealed_pending_result(
    issue_id: str, authority: AuthorityResult, repository: str
) -> PublicationResult:
    return PublicationResult(
        issue_id,
        "blocked",
        repository=repository,
        authority=authority,
        outcome="pending_reconciliation",
        remediation_authorized=False,
        reason_code=authority.reason_code or "authority_required",
        next_action="renew_task_grant_to_reconcile_no_repost",
    )


def _local_confirmed_result(
    db_path: Path, issue_id: str, authority: AuthorityResult
) -> PublicationResult:
    connection = open_intake_db(db_path)
    try:
        row = connection.execute(
            """
            SELECT e.repository, e.issue_number, e.url, e.effect_kind
            FROM publication_effects AS e
            JOIN publication_actions AS a ON a.action_id=e.action_id
            WHERE a.issue_id=? AND a.state='confirmed'
            ORDER BY e.verified_at DESC LIMIT 1
            """,
            (issue_id,),
        ).fetchone()
    finally:
        connection.close()
    if row is None:
        return _sealed_pending_result(
            issue_id, authority, authority.repository or "unknown/unknown"
        )
    return PublicationResult(
        issue_id,
        "ready",
        repository=str(row[0]),
        number=int(row[1]),
        url=str(row[2]),
        attribution_status="not_checked",
        authority=authority,
        outcome=str(row[3]),
        remediation_authorized=False,
        reason_code=authority.reason_code or "authority_required",
        next_action="renew_task_grant_for_remediation",
    )


def _retire_prepared(
    connection: sqlite3.Connection, action: tuple[object, ...], evidence: str, reason: str
) -> bool:
    """Move one unsent create to history; False if it is no longer the action given."""
    condition = "action_id=? AND action_kind='create' AND state='prepared' AND version=?"
    identity = (str(action[0]), int(str(action[11])))
    connection.execute(
        f"""
        INSERT INTO publication_invalidations (
            action_id, issue_id, repository, operation_id, policy_revision,
            grant_id, grant_generation, binding_digest, match_evidence_json,
            caller_actor, caller_reference, version, prepared_at,
            reason_code, invalidated_at
        )
        SELECT action_id, issue_id, repository, operation_id, policy_revision,
               grant_id, grant_generation, binding_digest, ?,
               caller_actor, caller_reference, version, prepared_at, ?, ?
        FROM publication_actions WHERE {condition}
        """,  # noqa: S608
        (evidence, reason, datetime.now(UTC).isoformat().replace("+00:00", "Z"), *identity),
    )
    deleted = connection.execute(
        f"DELETE FROM publication_actions WHERE {condition}",  # noqa: S608
        identity,
    )
    return deleted.rowcount == 1


def _invalidate_prepared_action(
    db_path: Path,
    *,
    issue_id: str,
    action: tuple[object, ...],
    authority: AuthorityResult,
    reason: str,
    matches: Sequence[DuplicateCandidate] = (),
) -> PublicationResult:
    """Retire a stale unsent create, keep its record, and require fresh validation.

    Only ``prepared`` proves nothing was sent, so the move is conditional on that exact
    state, version and binding. This call still creates nothing; a later one may prepare.
    """
    evidence = str(action[8])
    if matches:
        evidence = json.dumps(
            {**json.loads(evidence), "final_candidates": [asdict(item) for item in matches]},
            sort_keys=True,
            separators=(",", ":"),
        )
    match = next((item for item in matches if item.kind == "issue"), None)
    connection = open_intake_db(db_path)
    try:
        with write_transaction(connection):
            retired = _retire_prepared(connection, action, evidence, reason)
            current = _load_create_action(connection, issue_id)
    finally:
        connection.close()
    if not retired:
        # Another call moved this action first; never claim it was retired unsent.
        moved = current is not None and str(current[3]) != "prepared"
        return _result_pending(
            issue_id, authority, "pending_reconciliation" if moved else "publication_state_changed"
        )
    return PublicationResult(
        issue_id,
        "blocked",
        repository=authority.repository,
        number=None if match is None else match.number,
        url=None if match is None else match.url,
        authority=authority,
        reason_code=reason,
        next_action="review_duplicate_evidence" if matches else "retry_publication",
    )


def _adopt_created_issue(
    db_path: Path,
    *,
    action_id: str,
    issue_id: str,
    issue: Issue,
    outcome: str,
) -> None:
    completed_at = datetime.now(UTC).isoformat().replace("+00:00", "Z")
    connection = open_intake_db(db_path)
    try:
        with write_transaction(connection):
            row = connection.execute(
                "SELECT state FROM publication_actions WHERE action_id=?",
                (action_id,),
            ).fetchone()
            if row is None:
                raise PublicationError("publication_action_missing")
            if row[0] == "confirmed":
                stored = connection.execute(
                    "SELECT repository, issue_number FROM publication_effects WHERE action_id=?",
                    (action_id,),
                ).fetchall()
                if stored != [(issue.repo, issue.number)]:
                    raise PublicationError("publication_identity_conflict")
                return
            existing = connection.execute(
                "SELECT repository, issue_number FROM issue_links WHERE issue_id=?",
                (issue_id,),
            ).fetchall()
            if existing and existing != [(issue.repo, issue.number)]:
                raise PublicationError("publication_identity_conflict")
            connection.execute(
                "INSERT OR IGNORE INTO issue_links VALUES (?, ?, ?)",
                (issue_id, issue.repo, issue.number),
            )
            connection.execute(
                """
                INSERT OR IGNORE INTO publication_effects (
                    effect_id, action_id, issue_id, repository, issue_number,
                    url, effect_kind, verified_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    str(uuid.uuid5(uuid.NAMESPACE_URL, f"effect:{action_id}")),
                    action_id,
                    issue_id,
                    issue.repo,
                    issue.number,
                    issue.url,
                    outcome,
                    completed_at,
                ),
            )
            connection.execute(
                "UPDATE publication_actions SET state='confirmed', confirmed_at=? "
                "WHERE action_id=? AND state IN ('dispatching','pending_reconciliation')",
                (completed_at, action_id),
            )
    finally:
        connection.close()


def _confirmed_result(
    db_path: Path, issue_id: str, authority: AuthorityResult
) -> PublicationResult:
    connection = open_intake_db(db_path)
    try:
        row = connection.execute(
            """
            SELECT e.issue_number, e.url, e.effect_kind
            FROM publication_effects AS e
            JOIN publication_actions AS a ON a.action_id=e.action_id
            WHERE a.issue_id=? AND a.state='confirmed'
            ORDER BY e.verified_at DESC LIMIT 1
            """,
            (issue_id,),
        ).fetchone()
    finally:
        connection.close()
    if row is None:
        return _result_pending(issue_id, authority, "pending_reconciliation")
    refreshed = resolve_authority(db_path, issue_id=issue_id, immediate_remediation=True)
    if refreshed.status != "authorized":
        # A grant lost during the call ends GitHub contact; report the stored effect only.
        return _local_confirmed_result(db_path, issue_id, refreshed)
    attribution_status = "not_checked"
    attribution_reason = refreshed.reason_code
    closed = False
    if refreshed.repository is not None:
        try:
            linked = read_issue(refreshed.repository, int(row[0]))
            attribution_status = _attribution_status(linked, refreshed)
        except GitHubError:
            attribution_reason = "remote_issue_unavailable"
        else:
            closed = linked.state != "open"
            if closed:
                attribution_reason = "closed_issue_requires_policy"
            elif attribution_status not in {"verified", "exempt"}:
                attribution_reason = "required_attribution_missing"
    # The read above takes time: permission to remediate needs authority that is still
    # current, and still the same, at the moment the result is returned.
    final = resolve_authority(db_path, issue_id=issue_id, immediate_remediation=True)
    if final.status != "authorized":
        return _local_confirmed_result(db_path, issue_id, final)
    if _authority_dispatch_identity(final) != _authority_dispatch_identity(refreshed):
        attribution_status, attribution_reason = "not_checked", "authority_changed"
    authorized = attribution_status in {"verified", "exempt"} and not closed
    return PublicationResult(
        issue_id,
        "ready",
        repository=authority.repository,
        number=int(row[0]),
        url=str(row[1]),
        attribution_status=attribution_status,
        authority=final,
        outcome=str(row[2]),
        remediation_authorized=authorized,
        reason_code=None if authorized else attribution_reason,
        next_action="begin_remediation" if authorized else "review_authority",
    )


def _authority_dispatch_identity(authority: AuthorityResult) -> tuple[object, ...]:
    return (
        authority.repository,
        authority.policy_revision,
        authority.policy_valid_from,
        authority.policy_valid_until,
        authority.grant_id,
        authority.issuer,
        authority.action,
        authority.expires_at,
        authority.revocation_generation,
        authority.template_digest,
        tuple(sorted((authority.template_fields or {}).items())),
        tuple(sorted((authority.attribution_fields or {}).items())),
    )


def _dispatch_snapshot_valid(
    connection: sqlite3.Connection,
    *,
    issue_id: str,
    action: tuple[object, ...],
    material: Mapping[str, object],
    expected_binding: str,
) -> bool:
    current = connection.execute(
        """
        SELECT state, version, binding_digest FROM publication_actions
        WHERE action_id=? AND issue_id=?
        """,
        (str(action[0]), issue_id),
    ).fetchone()
    if current != ("prepared", int(str(action[11])), expected_binding):
        return False
    if (
        connection.execute(
            "SELECT 1 FROM issue_links WHERE issue_id=? LIMIT 1", (issue_id,)
        ).fetchone()
        is not None
    ):
        return False
    if (
        connection.execute(
            "SELECT 1 FROM publication_effects WHERE issue_id=? LIMIT 1", (issue_id,)
        ).fetchone()
        is not None
    ):
        return False
    grant = connection.execute(
        """
        SELECT repository, action, issuer, issued_at, expires_at,
               revoked_at, revocation_generation
        FROM task_grants WHERE grant_id=? AND issue_id=?
        """,
        (material.get("grant_id"), issue_id),
    ).fetchone()
    if grant is None or grant[5] is not None:
        return False
    now = datetime.now(UTC)
    issued = datetime.fromisoformat(str(grant[3]).replace("Z", "+00:00"))
    expires = datetime.fromisoformat(str(grant[4]).replace("Z", "+00:00"))
    if not issued <= now < expires:
        return False
    if [issue_id, str(grant[0]), str(grant[1])] != material.get("grant_scope"):
        return False
    if str(grant[2]) != material.get("grant_issuer") or int(grant[6]) != material.get(
        "grant_generation"
    ):
        return False
    destination = connection.execute(
        "SELECT repository, policy_revision FROM issue_destinations WHERE issue_id=?",
        (issue_id,),
    ).fetchall()
    if destination != [(material.get("destination"), material.get("policy_revision"))]:
        return False
    policy = connection.execute(
        """
        SELECT p.ownership, p.filing_permitted, p.remediation_permitted,
               p.attribution_section, p.attribution_fields_json,
               c.valid_from, c.valid_until, c.template_profile, c.template_digest,
               c.template_fields_json, c.no_template_rule
        FROM repository_policies AS p
        JOIN repository_policy_constraints AS c
          ON c.repository=p.repository AND c.revision=p.revision
        WHERE p.repository=? AND p.revision=?
        """,
        (material.get("destination"), material.get("policy_revision")),
    ).fetchone()
    if policy is None or policy[0] != "personal" or not bool(policy[1]) or not bool(policy[2]):
        return False
    if [str(policy[5]), str(policy[6])] != material.get("policy_validity"):
        return False
    valid_from, valid_until = (
        datetime.fromisoformat(str(value).replace("Z", "+00:00")) for value in policy[5:7]
    )
    if not valid_from <= now < valid_until:
        return False
    if (
        policy[3] != material.get("attribution_section")
        or json.loads(str(policy[4])) != material.get("attribution_fields")
        or policy[7] != material.get("template_profile")
        or policy[8] != material.get("template_digest")
        or json.loads(str(policy[9])) != material.get("template_fields")
        or bool(policy[10]) != material.get("no_template_rule")
    ):
        return False
    claim = connection.execute(
        "SELECT status, material_generation FROM investigation_claims WHERE claim_id=?",
        (material.get("investigation_id"),),
    ).fetchone()
    if claim != ("completed", material.get("investigation_generation")):
        return False
    if _proof_problem(connection, issue_id, str(material.get("investigation_id"))) is not None:
        return False
    scope, _policies = _load_investigation_scope(connection, issue_id)
    if scope.generation != material.get("investigation_generation"):
        return False
    proof = _proof_records(connection, str(material.get("investigation_id")))
    if proof != material.get("verification") or {row[1] for row in proof} != set(
        cast(list[str], material.get("observation_ids"))
    ):
        return False
    # Same order as ``select_publication_evidence``, which the material was built from.
    sources = sorted(
        (source.observation_id, source.text_digest)
        for coordinate in scope.coordinates
        for source in scope.sources_by_coordinate.get(coordinate, ())
    )
    return [item[0] for item in sources] == material.get("observation_ids") and [
        item[1] for item in sources
    ] == material.get("text_digests")


def publish_novel_issue(
    db_path: Path,
    *,
    issue_id: str,
    initial_coverage: DuplicateCoverage,
    final_search: Callable[[InvestigationScope], DuplicateCoverage],
    profile_patterns: Sequence[str],
    caller_actor: str | None = None,
    caller_reference: str | None = None,
    fault: str | None = None,
) -> PublicationResult:
    """Prepare, claim, send once, and reconcile one exact authorized issue creation."""
    authority = resolve_authority(
        db_path,
        issue_id=issue_id,
        immediate_remediation=True,
        caller_actor=caller_actor,
        caller_reference=caller_reference,
    )
    connection = open_intake_db(db_path)
    try:
        action = _load_create_action(connection, issue_id)
    finally:
        connection.close()
    if action is not None and str(action[3]) == "confirmed":
        if authority.status != "authorized":
            return _local_confirmed_result(db_path, issue_id, authority)
        return _confirmed_result(db_path, issue_id, authority)
    if (
        action is not None
        and str(action[3]) in {"dispatching", "pending_reconciliation"}
        and authority.status != "authorized"
    ):
        return _sealed_pending_result(issue_id, authority, str(action[1]))
    if authority.status != "authorized" or authority.repository is None:
        return _result_pending(issue_id, authority, authority.reason_code or "authority_required")
    if action is not None and str(action[3]) in {"dispatching", "pending_reconciliation"}:
        current = resolve_authority(db_path, issue_id=issue_id, immediate_remediation=True)
        if current.status != "authorized":
            return _sealed_pending_result(issue_id, current, str(action[1]))
        try:
            recovered = reconcile_create(str(action[1]), str(action[2]), None)
        except GitHubError:
            connection = open_intake_db(db_path)
            try:
                with write_transaction(connection):
                    connection.execute(
                        "UPDATE publication_actions SET state='pending_reconciliation' "
                        "WHERE action_id=? AND state='dispatching'",
                        (str(action[0]),),
                    )
            finally:
                connection.close()
            return _result_pending(issue_id, authority, "pending_reconciliation")
        _adopt_created_issue(
            db_path,
            action_id=str(action[0]),
            issue_id=issue_id,
            issue=recovered,
            outcome="reconciled",
        )
        return _confirmed_result(db_path, issue_id, authority)
    if not initial_coverage.complete or initial_coverage.disposition != "novel":
        return _result_pending(issue_id, authority, "duplicate_or_incomplete_preflight")

    def unprovable(reason: str) -> PublicationResult:
        # A prepared create whose proof is no longer current is stale: retire it so a
        # fresh investigation is not held behind an action that can never be sent.
        if action is None:
            return _result_pending(issue_id, authority, reason)
        return _invalidate_prepared_action(
            db_path, issue_id=issue_id, action=action, authority=authority, reason=reason
        )

    # One selection for both: the binding must name the proof the report was rendered from.
    selection = select_publication_evidence(db_path, issue_id=issue_id)
    try:
        report = render_publication_report(
            db_path, issue_id=issue_id, selection=selection, authority=authority
        )
    except PublicationError as error:
        return unprovable(error.code)
    connection = open_intake_db(db_path)
    try:
        scope, _ = _load_investigation_scope(connection, issue_id)
        proof = _proof_records(connection, selection.claim_id)
    finally:
        connection.close()
    if (
        selection.claim_id is None
        or selection.generation is None
        or scope.generation != selection.generation
    ):
        return unprovable("verification_required")
    # The policy names the screening patterns; any other set is not the operator's choice.
    if authority.screening_digest is None:
        return _result_pending(issue_id, authority, "screening_patterns_unpinned")
    if patterns_digest(profile_patterns) != authority.screening_digest:
        return _result_pending(issue_id, authority, "screening_patterns_mismatch")
    if action is None:
        operation_id = uuid.uuid4().hex
        marker = f"<!-- incedental-op:{operation_id} -->"
        marked_body = f"{report.body.rstrip()}\n\n{marker}\n"
        try:
            post = _prepare_post(authority.repository, report.title, marked_body, report.labels)
        except PublicationError as error:
            return _result_pending(issue_id, authority, error.code)
        try:
            if scan_strings(post.subjects, profile_patterns):
                return _result_pending(issue_id, authority, "payload_screening_failed")
        except ScanError:
            return _result_pending(issue_id, authority, "payload_screening_failed")
        material: dict[str, object] = {
            "destination": authority.repository,
            "title": report.title,
            "body": marked_body,
            "labels": list(report.labels),
            "operation_id": operation_id,
            "policy_revision": authority.policy_revision,
            "policy_validity": [authority.policy_valid_from, authority.policy_valid_until],
            "template_profile": authority.template_profile,
            "template_digest": authority.template_digest,
            "template_fields": dict(authority.template_fields or {}),
            "no_template_rule": authority.no_template_rule,
            "attribution_section": authority.attribution_section,
            "attribution_fields": dict(authority.attribution_fields or {}),
            "grant_id": authority.grant_id,
            "grant_issuer": authority.issuer,
            "grant_scope": [issue_id, authority.repository, authority.action],
            "grant_expiry": authority.expires_at,
            "grant_generation": authority.revocation_generation,
            "investigation_id": selection.claim_id,
            "investigation_generation": selection.generation,
            "observation_ids": list(selection.observation_ids),
            "text_digests": list(selection.text_digests),
            "verification": proof,
            "caller_actor": caller_actor,
            "caller_reference": caller_reference,
            "search_generation": _coverage_generation(initial_coverage),
            "transport": _transport_material(post),
        }
        binding = publication_action_binding(material)
        evidence = json.dumps(material, sort_keys=True, separators=(",", ":"))
        action_id = str(uuid.uuid4())
        prepared_at = datetime.now(UTC).isoformat().replace("+00:00", "Z")
        connection = open_intake_db(db_path)
        try:
            with write_transaction(connection), suppress(sqlite3.IntegrityError):
                connection.execute(
                    """
                    INSERT INTO publication_actions (
                        action_id, issue_id, repository, operation_id, action_kind,
                        state, policy_revision, grant_id, grant_generation,
                        binding_digest, match_evidence_json, caller_actor,
                        caller_reference, prepared_at
                    ) VALUES (?, ?, ?, ?, 'create', 'prepared', ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        action_id,
                        issue_id,
                        authority.repository,
                        operation_id,
                        authority.policy_revision,
                        authority.grant_id,
                        authority.revocation_generation,
                        binding,
                        evidence,
                        caller_actor,
                        caller_reference,
                        prepared_at,
                    ),
                )
        finally:
            connection.close()
        if fault == "after_prepare":
            return _result_pending(issue_id, authority, "prepared_for_resume")
        connection = open_intake_db(db_path)
        try:
            action = _load_create_action(connection, issue_id)
        finally:
            connection.close()
    if action is None:
        return _result_pending(issue_id, authority, "publication_action_missing")
    material = json.loads(str(action[8]))
    operation_id = str(material["operation_id"])
    current_body = f"{report.body.rstrip()}\n\n<!-- incedental-op:{operation_id} -->\n"
    try:
        post = _prepare_post(str(action[1]), report.title, current_body, report.labels)
    except PublicationError as error:
        return unprovable(error.code)
    current_material: dict[str, object] = {
        "destination": authority.repository,
        "title": report.title,
        "body": current_body,
        "labels": list(report.labels),
        "operation_id": operation_id,
        "policy_revision": authority.policy_revision,
        "policy_validity": [authority.policy_valid_from, authority.policy_valid_until],
        "template_profile": authority.template_profile,
        "template_digest": authority.template_digest,
        "template_fields": dict(authority.template_fields or {}),
        "no_template_rule": authority.no_template_rule,
        "attribution_section": authority.attribution_section,
        "attribution_fields": dict(authority.attribution_fields or {}),
        "grant_id": authority.grant_id,
        "grant_issuer": authority.issuer,
        "grant_scope": [issue_id, authority.repository, authority.action],
        "grant_expiry": authority.expires_at,
        "grant_generation": authority.revocation_generation,
        "investigation_id": selection.claim_id,
        "investigation_generation": selection.generation,
        "observation_ids": list(selection.observation_ids),
        "text_digests": list(selection.text_digests),
        "verification": proof,
        "caller_actor": caller_actor,
        "caller_reference": caller_reference,
        "search_generation": _coverage_generation(initial_coverage),
        "transport": _transport_material(post),
    }
    try:
        screened = scan_strings(post.subjects, profile_patterns)
    except ScanError:
        return _result_pending(issue_id, authority, "payload_screening_failed")
    if screened:
        return _result_pending(issue_id, authority, "payload_screening_failed")
    if publication_action_binding(material) != str(action[7]) or publication_action_binding(
        current_material
    ) != str(action[7]):
        return _invalidate_prepared_action(
            db_path,
            issue_id=issue_id,
            action=action,
            authority=authority,
            reason="action_binding_changed",
        )
    final_coverage = final_search(scope)
    if (lost := _lost_authority(db_path, issue_id)) is not None:
        return _result_pending(issue_id, authority, lost)
    if not final_coverage.complete:
        return _result_pending(
            issue_id, authority, final_coverage.reason_code or "inventory_incomplete"
        )
    if final_coverage.disposition != "novel":
        return _invalidate_prepared_action(
            db_path,
            issue_id=issue_id,
            action=action,
            authority=authority,
            reason="final_duplicate_found",
            matches=final_coverage.candidates,
        )
    final_generation = _coverage_generation(final_coverage)
    final_material = {**material, "final_search_generation": final_generation}
    final_binding = publication_action_binding(final_material)
    final_evidence = json.dumps(final_material, sort_keys=True, separators=(",", ":"))
    claimed_at = datetime.now(UTC).isoformat().replace("+00:00", "Z")
    connection = open_intake_db(db_path)
    try:
        with write_transaction(connection):
            if not _dispatch_snapshot_valid(
                connection,
                issue_id=issue_id,
                action=action,
                material=current_material,
                expected_binding=str(action[7]),
            ):
                changed = 0
            else:
                changed = connection.execute(
                    """
                    UPDATE publication_actions
                    SET state='dispatching', dispatch_claimed_at=?, binding_digest=?,
                        match_evidence_json=?, version=version+1
                    WHERE action_id=? AND state='prepared' AND binding_digest=? AND version=?
                    """,
                    (
                        claimed_at,
                        final_binding,
                        final_evidence,
                        str(action[0]),
                        str(action[7]),
                        int(str(action[11])),
                    ),
                ).rowcount
    finally:
        connection.close()
    if changed != 1:
        connection = open_intake_db(db_path)
        try:
            current_action = _load_create_action(connection, issue_id)
        finally:
            connection.close()
        if current_action == action:
            # Still prepared, so nothing was sent: retire it rather than claim a send.
            return _invalidate_prepared_action(
                db_path,
                issue_id=issue_id,
                action=action,
                authority=authority,
                reason="dispatch_state_changed",
            )
        return _result_pending(issue_id, authority, "pending_reconciliation")
    if fault == "after_dispatch_claim":
        return _result_pending(issue_id, authority, "pending_reconciliation")
    refreshed = resolve_authority(db_path, issue_id=issue_id, immediate_remediation=True)
    if refreshed.status != "authorized":
        return _result_pending(issue_id, refreshed, refreshed.reason_code or "authority_required")
    if _authority_dispatch_identity(refreshed) != _authority_dispatch_identity(authority):
        return _result_pending(issue_id, refreshed, "pending_reconciliation")
    try:
        created = create_issue(
            post,
            str(action[1]),
            str(action[2]),
            hold=lambda: _lost_authority(db_path, issue_id),
        )
    except GitHubError:
        connection = open_intake_db(db_path)
        try:
            with write_transaction(connection):
                connection.execute(
                    "UPDATE publication_actions SET state='pending_reconciliation', "
                    "match_evidence_json=? WHERE action_id=? AND state='dispatching'",
                    (
                        final_evidence,
                        str(action[0]),
                    ),
                )
        finally:
            connection.close()
        current = resolve_authority(db_path, issue_id=issue_id, immediate_remediation=True)
        if current.status != "authorized":
            return _sealed_pending_result(issue_id, current, str(action[1]))
        return _result_pending(issue_id, refreshed, "pending_reconciliation")
    _adopt_created_issue(
        db_path,
        action_id=str(action[0]),
        issue_id=issue_id,
        issue=created,
        outcome="created",
    )
    return _confirmed_result(db_path, issue_id, refreshed)
