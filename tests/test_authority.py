"""Causal controls for ownership routing and publication verification."""

import hashlib
import inspect
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from incedental import authority, intake_db

REPOSITORY = "example/project"
OTHER_REPOSITORY = "other/project"


def _db(tmp_path: Path, name: str = "intake.sqlite3") -> Path:
    parent = tmp_path / name.removesuffix(".sqlite3")
    parent.mkdir(mode=0o700)
    path = parent / "intake.sqlite3"
    connection = intake_db.open_intake_db(path)
    with intake_db.write_transaction(connection):
        intake_db.initialize_schema(connection)
    connection.close()
    return path


def _seed_issue(db: Path, issue_id: str = "issue-1") -> None:
    connection = intake_db.open_intake_db(db)
    with intake_db.write_transaction(connection):
        connection.execute(
            """
            INSERT INTO issues (
                issue_id, target_name, target_ecosystem, operation,
                diagnostic_component, diagnostic_condition, dependency_version,
                dependency_revision, created_at
            ) VALUES (?, 'example-lib', 'python', 'build', 'resolver', 'missing',
                      '1.2.3', 'abc123', '2026-12-23T00:00:00Z')
            """,
            (issue_id,),
        )
    connection.close()


def _policy(
    db: Path,
    *,
    issue_id: str = "issue-1",
    repository: str = REPOSITORY,
    ownership: str = "personal",
    filing: bool = True,
    commenting: bool = False,
    remediation: bool = True,
) -> object:
    now = datetime.now(UTC)
    return authority.record_repository_policy(
        db,
        issue_id=issue_id,
        repository=repository,
        ownership=ownership,
        filing_permitted=filing,
        commenting_permitted=commenting,
        remediation_permitted=remediation,
        destination=repository,
        rule_source="https://example.invalid/contributing",
        rule_revision=f"policy-{issue_id}",
        template_required=False,
        attribution_section="### Attribution",
        attribution_fields={"Introduced by": "example-author"},
        valid_from=(now - timedelta(days=1)).isoformat(),
        valid_until=(now + timedelta(days=30)).isoformat(),
        authorized_labels=("bug",),
        verification_sources=("trusted-verifier",),
        verification_freshness_seconds=3600,
        no_template_rule=True,
    )


def _grant(
    db: Path,
    *,
    issue_id: str = "issue-1",
    repository: str = REPOSITORY,
    task_ref: str = "task-1",
    issued_at: datetime | None = None,
    expires_at: datetime | None = None,
) -> object:
    now = datetime.now(UTC)
    return authority.register_task_grant(
        db,
        issue_id=issue_id,
        repository=repository,
        action="immediate_remediation",
        issuer="operator:pytest",
        task_ref=task_ref,
        issued_at=(issued_at or now - timedelta(minutes=1)).isoformat(),
        expires_at=(expires_at or now + timedelta(hours=1)).isoformat(),
    )


def _route(
    db: Path,
    *,
    issue_id: str = "issue-1",
    immediate: bool = True,
    project: str = "reporter/project",
    fork: str = "operator/fork",
    actor: str = "caller-agent",
    reference: str = "caller-claim",
) -> object:
    return authority.resolve_authority(
        db,
        issue_id=issue_id,
        immediate_remediation=immediate,
        reporting_project=project,
        reporting_fork=fork,
        caller_actor=actor,
        caller_reference=reference,
    )


def test_reporting_project_and_fork_never_elevate_authority(tmp_path: Path) -> None:
    parameters = inspect.signature(authority.resolve_authority).parameters
    assert "immediate_remediation" in parameters, "typed ownership routing is unavailable"
    db = _db(tmp_path)
    _seed_issue(db)
    _policy(db)

    first = _route(db, project="operator/personal", fork=REPOSITORY)
    second = _route(db, project="unrelated/third-party", fork="unrelated/fork")
    assert (
        (first.route, first.reason_code)
        == (second.route, second.reason_code)
        == (
            "deferred",
            "task_grant_required",
        )
    )

    connection = intake_db.open_intake_db(db)
    with intake_db.write_transaction(connection):
        connection.execute(
            "UPDATE repository_policies SET ownership = 'third_party' WHERE repository = ?",
            (REPOSITORY,),
        )
    connection.close()
    changed = _route(db, project="operator/personal", fork=REPOSITORY)
    assert (changed.route, changed.reason_code) == ("overnight", "third_party_target")


@pytest.mark.parametrize(
    ("filing", "commenting", "remediation", "with_grant", "expected"),
    [
        (True, False, False, True, "permission_required"),
        (False, False, True, True, "permission_required"),
        (False, True, False, True, "permission_required"),
        (True, True, True, False, "task_grant_required"),
        (True, False, True, True, "authorized"),
    ],
)
def test_independent_permission_matrix(
    tmp_path: Path,
    filing: bool,
    commenting: bool,
    remediation: bool,
    with_grant: bool,
    expected: str,
) -> None:
    db = _db(tmp_path, f"{filing}-{commenting}-{remediation}-{with_grant}.sqlite3")
    _seed_issue(db)
    _policy(
        db,
        filing=filing,
        commenting=commenting,
        remediation=remediation,
    )
    if with_grant:
        _grant(db)

    result = _route(db)

    assert result.reason_code == expected
    assert result.route == ("immediate" if expected == "authorized" else "deferred")


def test_task_grant_valid_vs_self_asserted_missing_expired_and_mismatched(
    tmp_path: Path,
) -> None:
    now = datetime.now(UTC)
    cases: list[tuple[str, str]] = []
    for name in ("missing", "expired", "mismatched", "valid"):
        db = _db(tmp_path, f"{name}.sqlite3")
        _seed_issue(db)
        _policy(db)
        if name == "expired":
            _grant(
                db,
                issued_at=now - timedelta(hours=2),
                expires_at=now - timedelta(hours=1),
            )
        elif name == "mismatched":
            _seed_issue(db, "issue-2")
            _policy(db, issue_id="issue-2", repository=OTHER_REPOSITORY)
            _grant(db, issue_id="issue-2", repository=OTHER_REPOSITORY)
        elif name == "valid":
            _grant(db)
        result = _route(db, actor="operator:pytest", reference="grant:anything")
        cases.append((result.route, result.reason_code))
    assert cases == [
        ("deferred", "task_grant_required"),
        ("deferred", "task_grant_expired"),
        ("deferred", "task_grant_required"),
        ("immediate", "authorized"),
    ]


def test_task_grant_revocation_and_freshness_are_rechecked(tmp_path: Path) -> None:
    db = _db(tmp_path)
    _seed_issue(db)
    _policy(db)
    grant = _grant(db)
    inspected = authority.inspect_task_grant(db, grant_id=grant.grant_id)
    assert inspected.status == "active"

    authority.revoke_task_grant(
        db,
        grant_id=grant.grant_id,
        issuer="operator:second-connection",
        reason_code="task_cancelled",
    )
    result = _route(db)

    assert result.route == "deferred"
    assert result.reason_code == "task_grant_revoked"
    assert inspected.status == "active"
    connection = intake_db.open_intake_db(db)
    assert connection.execute("SELECT COUNT(*) FROM publication_actions").fetchone() == (0,)
    connection.close()


def test_registrar_rejects_invalid_scope_and_preserves_revocations(tmp_path: Path) -> None:
    db = _db(tmp_path)
    _seed_issue(db)
    _policy(db)
    now = datetime.now(UTC)
    with pytest.raises(authority.AuthorityError, match="invalid_interval"):
        _grant(db, issued_at=now, expires_at=now)
    first = _grant(db, task_ref="task-first")
    with pytest.raises(authority.AuthorityError, match="overlapping_task_grant"):
        _grant(db, task_ref="task-overlap")
    with pytest.raises(authority.AuthorityError, match="task_reference_conflict"):
        _grant(
            db,
            task_ref="task-first",
            issued_at=now - timedelta(minutes=2),
            expires_at=now + timedelta(hours=2),
        )
    authority.revoke_task_grant(
        db,
        grant_id=first.grant_id,
        issuer="operator:second-connection",
        reason_code="superseded",
    )
    replacement = _grant(db, task_ref="task-replacement")
    assert replacement.grant_id != first.grant_id
    assert authority.inspect_task_grant(db, grant_id=first.grant_id).status == "revoked"


def test_verification_is_scoped_and_cannot_authorize_remediation(tmp_path: Path) -> None:
    db = _db(tmp_path)
    _seed_issue(db)
    policy = _policy(db)
    text_digest = hashlib.sha256(b"public reproduction").hexdigest()
    observation = {
        "observation_id": "obs-1",
        "target_name": "example-lib",
        "dependency_version": "1.2.3",
        "dependency_revision": "abc123",
        "public_text_digest": text_digest,
    }
    verified_at = datetime.now(UTC).isoformat()
    verification = {
        "verifier": "trusted-verifier",
        "run_reference": "run:immutable:1",
        "verified_at": verified_at,
        "observation_ids": ["obs-1"],
        "public_text_digests": {"obs-1": text_digest},
        "target_name": "example-lib",
        "dependency_version": "1.2.3",
        "dependency_revision": "abc123",
        "expected": "artifact resolves",
        "actual": "artifact missing",
        "verdict": "reproduced",
    }

    valid = authority.validate_publication_verification(
        policy=policy,
        observations=(observation,),
        verification=verification,
    )
    foreign = authority.validate_publication_verification(
        policy=policy,
        observations=({**observation, "observation_id": "obs-2"},),
        verification=verification,
    )

    assert (valid.valid, valid.reason_code) == (True, "verified")
    assert (foreign.valid, foreign.reason_code) == (False, "observation_scope_mismatch")
    assert _route(db).reason_code == "task_grant_required"
    connection = intake_db.open_intake_db(db)
    assert connection.execute("SELECT COUNT(*) FROM verification_records").fetchone() == (0,)
    assert connection.execute("SELECT COUNT(*) FROM publication_actions").fetchone() == (0,)
    connection.close()


def test_personal_without_immediate_fix_routes_overnight(tmp_path: Path) -> None:
    db = _db(tmp_path)
    _seed_issue(db)
    _policy(db)
    result = _route(db, immediate=False)
    assert (result.route, result.reason_code, result.next_action) == (
        "overnight",
        "personal_without_immediate_fix",
        "queue_overnight",
    )


def test_third_party_always_routes_overnight_during_session(tmp_path: Path) -> None:
    db = _db(tmp_path)
    _seed_issue(db)
    _policy(db, ownership="third_party")
    assert (
        _route(db, immediate=True, project="operator/project", fork=REPOSITORY).route == "overnight"
    )
    assert (
        _route(db, immediate=False, project="third/project", fork="third/fork").route == "overnight"
    )


def test_unknown_or_ambiguous_destination_defers_locally(tmp_path: Path) -> None:
    unknown = _db(tmp_path, "unknown.sqlite3")
    _seed_issue(unknown)
    _policy(unknown, ownership="unknown")
    assert _route(unknown).reason_code == "ownership_unknown"

    ambiguous = _db(tmp_path, "ambiguous.sqlite3")
    _seed_issue(ambiguous)
    _policy(ambiguous)
    connection = intake_db.open_intake_db(ambiguous)
    with intake_db.write_transaction(connection):
        connection.execute(
            "INSERT INTO issue_destinations (issue_id, repository, recorded_at) VALUES "
            "('issue-1', ?, '2026-12-23T00:00:00Z')",
            (OTHER_REPOSITORY,),
        )
    connection.close()
    assert _route(ambiguous).reason_code == "destination_ambiguous"
