"""Immediate-publication CLI, authority, and schema controls."""

import importlib
import importlib.util
import json
from datetime import UTC, datetime, timedelta
from functools import partial
from pathlib import Path
from types import ModuleType
from typing import cast

import pytest
from conftest import current_policy_revision

from incedental import intake_db
from incedental.authority import AuthorityResult
from incedental.cli import main
from incedental.github import Issue
from incedental.pii import patterns_digest

REPOSITORY = "example/project"
ISSUE_ID = "issue-publication-1"
ISSUE_NUMBER = 41
ATTRIBUTION_SECTION = "### Attribution"
ATTRIBUTION_FIELDS = {"Introduced by": "example-author", "Commit": "abc123"}


def _modules() -> tuple[ModuleType, ModuleType]:
    authority_spec = importlib.util.find_spec("incedental.authority")
    publication_spec = importlib.util.find_spec("incedental.publication")
    assert authority_spec is not None, "operator authority registrar is unavailable"
    assert publication_spec is not None, "publication handoff is unavailable"
    return (
        importlib.import_module("incedental.authority"),
        importlib.import_module("incedental.publication"),
    )


def _private_db(tmp_path: Path) -> Path:
    parent = tmp_path / "private"
    parent.mkdir(mode=0o700)
    return parent / "intake.sqlite3"


def _seed_issue(db: Path, *, link: bool = True) -> None:
    connection = intake_db.open_intake_db(db)
    with intake_db.write_transaction(connection):
        intake_db.initialize_schema(connection)
        connection.execute(
            """
            INSERT INTO issues (
                issue_id, target_name, target_ecosystem, operation,
                diagnostic_component, diagnostic_condition, diagnostic_code,
                dependency_version, dependency_revision, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                ISSUE_ID,
                "example-lib",
                "python",
                "build",
                "resolver",
                "missing artifact",
                "E_MISSING",
                "1.2.3",
                "deadbeef",
                "2026-12-23T00:00:00Z",
            ),
        )
        if link:
            connection.execute(
                "INSERT INTO issue_links (issue_id, repository, issue_number) VALUES (?, ?, ?)",
                (ISSUE_ID, REPOSITORY, ISSUE_NUMBER),
            )
    connection.close()


def _record_policy(authority: ModuleType, db: Path, *, destination: str = REPOSITORY) -> None:
    authority.record_repository_policy(
        db,
        issue_id=ISSUE_ID,
        repository=REPOSITORY,
        ownership="personal",
        filing_permitted=True,
        commenting_permitted=False,
        remediation_permitted=True,
        destination=destination,
        rule_source="https://example.invalid/contributing",
        rule_revision="policy-r1",
        template_required=False,
        attribution_section=ATTRIBUTION_SECTION,
        attribution_fields=ATTRIBUTION_FIELDS,
        screening_digest=patterns_digest(()),
    )


def _grant(
    authority: ModuleType,
    db: Path,
    *,
    task_ref: str = "task-09-01",
    issued_at: str | None = None,
    expires_at: str | None = None,
) -> AuthorityResult:
    now = datetime.now(UTC)
    return cast(
        AuthorityResult,
        authority.register_task_grant(
            db,
            issue_id=ISSUE_ID,
            repository=REPOSITORY,
            action="immediate_remediation",
            issuer="operator:pytest",
            task_ref=task_ref,
            policy_revision=current_policy_revision(db, ISSUE_ID),
            issued_at=issued_at or (now - timedelta(minutes=1)).isoformat(),
            expires_at=expires_at or (now + timedelta(hours=1)).isoformat(),
        ),
    )


def _attributed_issue(*, body: str | None = None) -> Issue:
    if body is None:
        body = f"{ATTRIBUTION_SECTION}\n\nIntroduced by: example-author\nCommit: abc123\n"
    return Issue(REPOSITORY, ISSUE_NUMBER, "open", "Synthetic issue", body)


def _recorded_issue(calls: list[tuple[str, int]], repository: str, number: int) -> Issue:
    calls.append((repository, number))
    return _attributed_issue()


def _run_ensure(
    _grant_id: str | None, capsys: pytest.CaptureFixture[str], db: Path
) -> dict[str, object]:
    arguments = ["ensure-issue", ISSUE_ID, "--db", str(db), "--format", "json"]
    arguments += ["--caller-actor", "untrusted-agent", "--caller-reference", "self-asserted"]
    exit_code = main(arguments)
    output = capsys.readouterr()
    assert output.err == ""
    document = cast(dict[str, object], json.loads(output.out))
    document["_exit_code"] = exit_code
    return document


def test_ensure_issue_reuses_verified_link_end_to_end(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    authority, publication = _modules()
    db = _private_db(tmp_path)
    _seed_issue(db)
    _record_policy(authority, db)
    grant = _grant(authority, db)
    calls: list[tuple[str, int]] = []

    def read_issue(repository: str, number: int) -> Issue:
        calls.append((repository, number))
        return _attributed_issue()

    monkeypatch.setattr(publication, "read_issue", read_issue)
    result = _run_ensure(grant.grant_id, capsys, db)

    assert result == {
        "schema_version": 1,
        "issue_id": ISSUE_ID,
        "disposition": "ready",
        "repository": REPOSITORY,
        "number": ISSUE_NUMBER,
        "url": f"https://github.com/{REPOSITORY}/issues/{ISSUE_NUMBER}",
        "attribution_status": "verified",
        "grant": {
            "grant_id": grant.grant_id,
            "issuer": "operator:pytest",
            "task_ref": "task-09-01",
            "action": "immediate_remediation",
        },
        "outcome": "reused",
        "remediation_authorized": True,
        "reason_code": None,
        "next_action": "begin_remediation",
        "_exit_code": 0,
    }
    assert calls == [(REPOSITORY, ISSUE_NUMBER)]


def test_caller_text_cannot_replace_operator_grant(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    authority, publication = _modules()
    db = _private_db(tmp_path)
    _seed_issue(db)
    _record_policy(authority, db)
    calls: list[tuple[str, int]] = []
    monkeypatch.setattr(
        publication,
        "read_issue",
        partial(_recorded_issue, calls),
    )

    denied = _run_ensure(None, capsys, db)
    grant = _grant(authority, db)
    allowed = _run_ensure(grant.grant_id, capsys, db)

    assert denied["disposition"] == "blocked"
    assert denied["reason_code"] == "task_grant_required"
    assert denied["remediation_authorized"] is False
    assert denied["_exit_code"] != 0
    assert allowed["disposition"] == "ready"
    assert calls == [(REPOSITORY, ISSUE_NUMBER)]


def test_registrar_lifecycle_controls_the_same_cli_request(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    authority, publication = _modules()
    db = _private_db(tmp_path)
    _seed_issue(db)
    _record_policy(authority, db)
    calls: list[tuple[str, int]] = []
    monkeypatch.setattr(
        publication,
        "read_issue",
        partial(_recorded_issue, calls),
    )

    assert _run_ensure(None, capsys, db)["reason_code"] == "task_grant_required"
    grant = _grant(authority, db)
    replay = _grant(authority, db, issued_at=grant.issued_at, expires_at=grant.expires_at)
    inspected = authority.inspect_task_grant(db, grant_id=grant.grant_id)
    assert replay.grant_id == grant.grant_id
    assert inspected.status == "active"
    assert _run_ensure(grant.grant_id, capsys, db)["disposition"] == "ready"

    revoked = authority.revoke_task_grant(
        db,
        grant_id=grant.grant_id,
        issuer="operator:pytest",
        reason_code="task_complete",
    )
    replay_revocation = authority.revoke_task_grant(
        db,
        grant_id=grant.grant_id,
        issuer="operator:pytest",
        reason_code="task_complete",
    )
    denied = _run_ensure(grant.grant_id, capsys, db)

    assert revoked.status == replay_revocation.status == "revoked"
    assert authority.inspect_task_grant(db, grant_id=grant.grant_id).status == "revoked"
    assert denied["reason_code"] == "task_grant_revoked"
    assert calls == [(REPOSITORY, ISSUE_NUMBER)]
    connection = intake_db.open_intake_db(db)
    assert connection.execute(
        "SELECT COUNT(*) FROM task_grant_events WHERE grant_id = ? AND event = 'revoked'",
        (grant.grant_id,),
    ).fetchone() == (1,)
    connection.close()


def test_reuse_requires_target_attribution(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    authority, publication = _modules()
    db = _private_db(tmp_path)
    _seed_issue(db)
    _record_policy(authority, db)
    grant = _grant(authority, db)
    monkeypatch.setattr(
        publication,
        "read_issue",
        lambda _repository, _number: _attributed_issue(body="No attribution"),
    )

    result = _run_ensure(grant.grant_id, capsys, db)

    assert result["disposition"] == "blocked"
    assert result["attribution_status"] == "missing"
    assert result["reason_code"] == "required_attribution_missing"
    assert result["remediation_authorized"] is False


def test_ensure_issue_blocks_without_qualifying_link(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    authority, publication = _modules()
    db = _private_db(tmp_path)
    _seed_issue(db, link=False)
    _record_policy(authority, db)
    grant = _grant(authority, db)
    calls: list[tuple[str, int]] = []
    monkeypatch.setattr(
        publication,
        "read_issue",
        partial(_recorded_issue, calls),
    )
    monkeypatch.setattr(
        publication,
        "discover_duplicate_candidates",
        lambda _repository, **_search: publication.DuplicateCoverage(
            False, "deferred", reason_code="gh_incomplete_listing"
        ),
    )

    result = _run_ensure(grant.grant_id, capsys, db)

    assert result["reason_code"] == "gh_incomplete_listing"
    assert result["next_action"] == "review_duplicate_evidence"
    assert calls == []


def test_policy_and_destination_are_required_not_inferred(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    authority, publication = _modules()
    db = _private_db(tmp_path)
    _seed_issue(db)
    _record_policy(authority, db)
    grant = _grant(authority, db)
    calls: list[tuple[str, int]] = []
    monkeypatch.setattr(
        publication,
        "read_issue",
        partial(_recorded_issue, calls),
    )

    connection = intake_db.open_intake_db(db)
    with intake_db.write_transaction(connection):
        connection.execute("DELETE FROM repository_policies")
    connection.close()
    no_policy = _run_ensure(grant.grant_id, capsys, db)
    _record_policy(authority, db)
    connection = intake_db.open_intake_db(db)
    with intake_db.write_transaction(connection):
        connection.execute(
            "INSERT INTO issue_destinations (issue_id, repository, recorded_at) VALUES (?, ?, ?)",
            (ISSUE_ID, "other/project", "2026-12-23T00:00:00Z"),
        )
    connection.close()
    ambiguous = _run_ensure(grant.grant_id, capsys, db)

    assert no_policy["reason_code"] == "repository_policy_required"
    assert ambiguous["reason_code"] == "destination_ambiguous"
    assert calls == []


def test_schema_four_migration_is_atomic_and_preserves_history(tmp_path: Path) -> None:
    _modules()
    db = _private_db(tmp_path)
    _seed_issue(db)
    connection = intake_db.open_intake_db(db)
    assert intake_db.DATABASE_SCHEMA_VERSION == 4
    assert connection.execute("PRAGMA user_version").fetchone() == (4,)
    assert connection.execute("SELECT issue_id FROM issues").fetchone() == (ISSUE_ID,)
    required = {
        "repository_policies",
        "repository_policy_constraints",
        "issue_destinations",
        "task_grants",
        "task_grant_events",
        "investigation_claims",
        "verification_records",
        "publication_actions",
        "publication_effects",
        "publication_invalidations",
    }
    tables = {
        str(row[0])
        for row in connection.execute(
            "SELECT name FROM sqlite_schema WHERE type = 'table' AND name NOT LIKE 'sqlite_%'"
        )
    }
    assert required <= tables
    connection.close()

    retry = tmp_path / "private" / "retry.sqlite3"
    base = intake_db.open_intake_db(retry)
    with intake_db.write_transaction(base):
        intake_db.initialize_schema(base)
    base.execute("PRAGMA foreign_keys = OFF")
    base.execute("PRAGMA user_version = 3")
    for table in (
        "task_grant_policies",
        "duplicate_dismissals",
        "repository_policy_screening",
        "publication_invalidations",
        "publication_effects",
        "publication_actions",
        "verification_records",
        "investigation_claims",
        "task_grant_events",
        "task_grants",
        "issue_destinations",
        "repository_policy_constraints",
        "repository_policies",
    ):
        base.execute(f"DROP TABLE {table}")
    base.execute("PRAGMA foreign_keys = ON")
    before = base.execute("SELECT COUNT(*) FROM issues").fetchone()
    with (
        pytest.raises(RuntimeError, match="injected migration fault"),
        intake_db.write_transaction(base),
    ):
        intake_db.migrate_schema(
            base,
            after_statement=lambda number: (
                (_ for _ in ()).throw(RuntimeError("injected migration fault"))
                if number == 2
                else None
            ),
        )
    assert base.execute("PRAGMA user_version").fetchone() == (3,)
    assert base.execute("SELECT COUNT(*) FROM issues").fetchone() == before
    with intake_db.write_transaction(base):
        intake_db.migrate_schema(base)
    assert base.execute("PRAGMA user_version").fetchone() == (4,)
    base.close()


def test_log_remains_offline_after_publication_commands_exist(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    _authority, publication = _modules()
    db = _private_db(tmp_path)
    payload = {
        "submission_key": "offline-log",
        "target": {"name": "example-lib", "ecosystem": "python"},
        "title": "Dependency failure",
        "observed_behavior": "artifact missing",
        "expected_behavior": "artifact resolves",
        "reproduction": "resolve example-lib 1.2.3",
        "operation": "build",
        "diagnostic": {"component": "resolver", "condition": "missing artifact"},
        "project": {"name": "sample"},
        "dependency_version": "1.2.3",
        "publishable_text": "Public missing artifact reproduction",
    }
    input_path = tmp_path / "observation.json"
    input_path.write_text(json.dumps(payload), encoding="utf-8")
    calls: list[tuple[object, ...]] = []
    monkeypatch.setattr(publication, "read_issue", lambda *args: calls.append(args))

    assert main(["log", "--db", str(db), "--input", str(input_path)]) == 0
    output = capsys.readouterr()

    assert json.loads(output.out)["status"] == "created"
    assert output.err == ""
    assert calls == []
    connection = intake_db.open_intake_db(db)
    assert connection.execute("SELECT COUNT(*) FROM task_grants").fetchone() == (0,)
    connection.close()


def test_skill_requires_verified_issue_before_editing() -> None:
    text = (Path(__file__).parents[1] / "skills/incident-triage/SKILL.md").read_text(
        encoding="utf-8"
    )
    assert 'incedental --config "$PROFILE" ensure-issue ISSUE_ID' in text
    assert "screening_profile_required" in text
    assert "remediation_authorized" in text
    assert "Caller actor/reference text" in text
    assert "Phase 10" in text and "Phase 11" in text and "Phase 12" in text
    assert "must not issue or revoke" in text


def test_ensure_issue_novel_uses_production_preflight(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    authority, publication = _modules()
    db = _private_db(tmp_path)
    _seed_issue(db, link=False)
    _record_policy(authority, db)
    grant = _grant(authority, db)
    adapter_calls: list[tuple[str, tuple[str, ...]]] = []

    def complete_inventory(
        repository: str, *, terms: tuple[str, ...], hold: object, dismissed: object
    ) -> object:
        assert callable(hold)
        adapter_calls.append((repository, terms))
        return publication.DuplicateCoverage(True, "novel")

    monkeypatch.setattr(publication, "discover_duplicate_candidates", complete_inventory)
    result = _run_ensure(grant.grant_id, capsys, db)

    assert result["reason_code"] == "verification_required"
    assert result["remediation_authorized"] is False
    assert result["next_action"] == "run_trusted_verification"
    assert adapter_calls and adapter_calls[0][0] == REPOSITORY


def test_attribution_stops_at_equal_or_higher_heading() -> None:
    _authority, publication = _modules()
    policy = AuthorityResult(
        "authorized",
        ISSUE_ID,
        attribution_section="### Attribution",
        attribution_fields={"Introduced by": "example-author", "Commit": "abc123"},
    )
    for boundary in ("### Details", "## Details", "# Details"):
        issue = Issue(
            REPOSITORY,
            ISSUE_NUMBER,
            "open",
            "Synthetic issue",
            f"### Attribution\n\nMissing fields\n\n{boundary}\n\n"
            "Introduced by: example-author\nCommit: abc123\n",
        )
        assert publication._attribution_status(issue, policy) == "incomplete"
    duplicate = Issue(
        REPOSITORY,
        ISSUE_NUMBER,
        "open",
        "Synthetic issue",
        "### Attribution\n\nIntroduced by: wrong\nIntroduced by: example-author\nCommit: abc123\n",
    )
    assert publication._attribution_status(duplicate, policy) == "incomplete"


def test_trusted_verifier_exposes_identity_only() -> None:
    _authority, publication = _modules()
    assert tuple(publication.TrustedVerifier.__dataclass_fields__) == ("name",)


def test_two_local_issues_reuse_one_remote_with_distinct_audit_rows(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    authority, publication = _modules()
    db = _private_db(tmp_path)
    _seed_issue(db)
    _record_policy(authority, db)
    _grant(authority, db, task_ref="task-first")
    connection = intake_db.open_intake_db(db)
    with intake_db.write_transaction(connection):
        connection.execute(
            """
            INSERT INTO issues
            SELECT 'issue-2', target_name, target_ecosystem, operation,
                   diagnostic_component, diagnostic_condition, diagnostic_code,
                   dependency_version, dependency_revision, created_at
            FROM issues WHERE issue_id=?
            """,
            (ISSUE_ID,),
        )
        connection.execute(
            "INSERT INTO issue_links VALUES ('issue-2', ?, ?)",
            (REPOSITORY, ISSUE_NUMBER),
        )
    connection.close()
    authority.record_repository_policy(
        db,
        issue_id="issue-2",
        repository=REPOSITORY,
        ownership="personal",
        filing_permitted=True,
        commenting_permitted=False,
        remediation_permitted=True,
        destination=REPOSITORY,
        rule_source="https://example.invalid/contributing",
        rule_revision="policy-r1",
        template_required=False,
        attribution_section=ATTRIBUTION_SECTION,
        attribution_fields=ATTRIBUTION_FIELDS,
        screening_digest=patterns_digest(()),
    )
    now = datetime.now(UTC)
    authority.register_task_grant(
        db,
        issue_id="issue-2",
        repository=REPOSITORY,
        action="immediate_remediation",
        issuer="operator:pytest",
        task_ref="task-second",
        policy_revision=current_policy_revision(db, "issue-2"),
        issued_at=(now - timedelta(minutes=1)).isoformat(),
        expires_at=(now + timedelta(hours=1)).isoformat(),
    )
    monkeypatch.setattr(publication, "read_issue", lambda _repo, _number: _attributed_issue())

    assert main(["ensure-issue", ISSUE_ID, "--db", str(db)]) == 0
    capsys.readouterr()
    assert main(["ensure-issue", "issue-2", "--db", str(db)]) == 0
    capsys.readouterr()

    connection = intake_db.open_intake_db(db)
    assert connection.execute(
        "SELECT COUNT(*) FROM publication_actions WHERE action_kind='reuse'"
    ).fetchone() == (2,)
    assert connection.execute("SELECT COUNT(*) FROM publication_effects").fetchone() == (2,)
    connection.close()
