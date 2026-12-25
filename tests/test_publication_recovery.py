"""Regression controls for the Phase 09 external-review defects (#50-#55)."""

import dataclasses
import json
import sqlite3
import subprocess
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from conftest import current_policy_revision
from test_publication import (
    REPOSITORY,
    STRUCTURED_PUBLIC,
    _calls,
    _filing_db,
    _issue,
    _post_calls,
    _publication_db,
    _publish,
    _pull,
    _pull_detail,
    _reproduction,
    _seed,
    _seed_pulls,
    _settings,
    _trusted_verifier,
)

from incedental import authority, github, pii, publication
from incedental.cli import main
from incedental.intake_db import (
    open_existing_intake_db,
    open_intake_db,
    open_readonly_intake_db,
    write_transaction,
)
from incedental.models import ExitCode
from incedental.template import Section

Reproduce = Callable[[publication.InvestigationScope], tuple[publication.ReproductionResult, ...]]


def _rows(db: Path, query: str) -> list[tuple[object, ...]]:
    connection = open_intake_db(db)
    try:
        return [tuple(row) for row in connection.execute(query).fetchall()]
    finally:
        connection.close()


def _execute(db: Path, statement: str, parameters: tuple[object, ...] = ()) -> None:
    connection = open_intake_db(db)
    try:
        with write_transaction(connection):
            connection.execute(statement, parameters)
    finally:
        connection.close()


def _unverified_db(tmp_path: Path) -> Path:
    db = _publication_db(tmp_path)
    _execute(db, "UPDATE publishable_texts SET text=?", (STRUCTURED_PUBLIC,))
    return db


def _revoke(db: Path) -> None:
    grant_id = str(_rows(db, "SELECT grant_id FROM task_grants WHERE revoked_at IS NULL")[0][0])
    authority.revoke_task_grant(
        db, grant_id=grant_id, issuer="operator:pytest", reason_code="review-control"
    )


def _renew(db: Path) -> None:
    _revoke(db)
    issued = len(_rows(db, "SELECT 1 FROM task_grants"))
    now = datetime.now(UTC)
    authority.register_task_grant(
        db,
        issue_id="issue-1",
        repository=REPOSITORY,
        action="immediate_remediation",
        issuer="operator:pytest",
        task_ref=f"renewal-{issued}",
        policy_revision=current_policy_revision(db, "issue-1"),
        issued_at=(now - timedelta(minutes=1)).isoformat(),
        expires_at=(now + timedelta(hours=1)).isoformat(),
    )


def _aged(seconds: int) -> Reproduce:
    stamp = (datetime.now(UTC) - timedelta(seconds=seconds)).isoformat()

    def reproduce(
        scope: publication.InvestigationScope,
    ) -> tuple[publication.ReproductionResult, ...]:
        return tuple(dataclasses.replace(item, verified_at=stamp) for item in _reproduction(scope))

    return reproduce


def _all_reproductions(
    scope: publication.InvestigationScope,
) -> tuple[publication.ReproductionResult, ...]:
    return tuple(
        dataclasses.replace(
            item,
            observation_ids=tuple(source.observation_id for source in sources),
            text_digests=tuple(source.text_digest for source in sources),
        )
        for item in _reproduction(scope)
        for sources in (scope.sources_by_coordinate[item.coordinate],)
    )


@pytest.mark.usefixtures("fake_gh")
def test_unapproved_verifier_is_refused_before_reproduction(tmp_path: Path) -> None:
    db = _unverified_db(tmp_path)
    _execute(
        db,
        "UPDATE repository_policy_constraints SET verification_sources_json=?",
        (json.dumps(["approved-only"]),),
    )
    started: list[str] = []

    def reproduce(
        scope: publication.InvestigationScope,
    ) -> tuple[publication.ReproductionResult, ...]:
        started.append(scope.issue_id)
        return _reproduction(scope)

    refused = publication.investigate_novel_issue(
        db,
        issue_id="issue-1",
        verifier=publication.TrustedVerifier("unapproved"),
        reproduce=reproduce,
    )

    assert (refused.status, refused.reason_code) == ("held", "verification_source_unapproved")
    assert started == []
    assert _rows(db, "SELECT 1 FROM investigation_claims") == []
    assert _rows(db, "SELECT 1 FROM verification_records") == []

    approved = publication.investigate_novel_issue(
        db,
        issue_id="issue-1",
        verifier=publication.TrustedVerifier("approved-only"),
        reproduce=reproduce,
    )
    assert approved.status == "verified"
    assert started == ["issue-1"]


@pytest.mark.usefixtures("fake_gh")
def test_verifier_approval_is_rechecked_when_the_result_is_recorded(tmp_path: Path) -> None:
    db = _unverified_db(tmp_path)

    def reproduce(
        scope: publication.InvestigationScope,
    ) -> tuple[publication.ReproductionResult, ...]:
        _execute(
            db,
            "UPDATE repository_policy_constraints SET verification_sources_json=?",
            (json.dumps(["approved-only"]),),
        )
        return _reproduction(scope)

    refused = publication.investigate_novel_issue(
        db, issue_id="issue-1", verifier=_trusted_verifier(), reproduce=reproduce
    )

    assert (refused.status, refused.reason_code) == ("held", "verification_source_unapproved")
    assert _rows(db, "SELECT status FROM investigation_claims") == [("abandoned",)]
    assert _rows(db, "SELECT 1 FROM verification_records") == []


def test_policy_freshness_limit_bounds_recorded_verification(tmp_path: Path, fake_gh: Path) -> None:
    db = _unverified_db(tmp_path)
    _execute(db, "UPDATE repository_policy_constraints SET verification_freshness_seconds=60")

    stale = publication.investigate_novel_issue(
        db, issue_id="issue-1", verifier=_trusted_verifier(), reproduce=_aged(1800)
    )

    assert (stale.status, stale.reason_code) == ("held", "verification_stale")
    assert _rows(db, "SELECT status FROM investigation_claims") == [("abandoned",)]
    assert _rows(db, "SELECT 1 FROM verification_records") == []
    blocked = publication.ensure_issue(db, issue_id="issue-1", profile_patterns=())
    assert blocked.remediation_authorized is False
    assert _post_calls(fake_gh) == []

    control_root = tmp_path / "control"
    control_root.mkdir()
    control = _unverified_db(control_root)
    _execute(control, "UPDATE repository_policy_constraints SET verification_freshness_seconds=60")
    fresh = publication.investigate_novel_issue(
        control, issue_id="issue-1", verifier=_trusted_verifier(), reproduce=_aged(5)
    )
    assert fresh.status == "verified"


@pytest.mark.usefixtures("fake_gh")
def test_failed_reproduction_abandons_the_claim(tmp_path: Path) -> None:
    db = _unverified_db(tmp_path)

    def not_reproduced(
        scope: publication.InvestigationScope,
    ) -> tuple[publication.ReproductionResult, ...]:
        return tuple(
            dataclasses.replace(item, verdict="not_reproduced") for item in _reproduction(scope)
        )

    held = publication.investigate_novel_issue(
        db, issue_id="issue-1", verifier=_trusted_verifier(), reproduce=not_reproduced
    )

    assert (held.status, held.reason_code) == ("held", "verification_not_reproduced")
    assert _rows(db, "SELECT status FROM investigation_claims") == [("abandoned",)]
    assert _rows(db, "SELECT 1 FROM verification_records") == []

    started: list[str] = []

    def reproduce(
        scope: publication.InvestigationScope,
    ) -> tuple[publication.ReproductionResult, ...]:
        started.append(scope.issue_id)
        return _reproduction(scope)

    retried = publication.investigate_novel_issue(
        db, issue_id="issue-1", verifier=_trusted_verifier(), reproduce=reproduce
    )
    assert (retried.status, retried.reason_code) == ("held", "investigation_abandoned")
    assert started == []


def test_linked_issue_reuse_survives_grant_renewal(tmp_path: Path, fake_gh: Path) -> None:
    db = _publication_db(tmp_path)
    _execute(db, "INSERT INTO issue_links VALUES ('issue-1', ?, 55)", (REPOSITORY,))
    linked = _issue(55)
    linked["body"] = "Attribution:\nIntroduced by: example-author\n"
    _seed(fake_gh, [linked])

    first = publication.ensure_issue(db, issue_id="issue-1")
    assert (first.disposition, first.outcome) == ("ready", "reused")
    _renew(db)

    renewed = publication.ensure_issue(db, issue_id="issue-1")

    assert (renewed.disposition, renewed.outcome, renewed.number) == ("ready", "reused", 55)
    assert renewed.remediation_authorized is True
    actions = _rows(db, "SELECT grant_id FROM publication_actions WHERE action_kind='reuse'")
    assert len(actions) == len(set(actions)) == 2
    assert _rows(db, "SELECT issue_number, effect_kind FROM publication_effects") == [
        (55, "reused")
    ]
    again = publication.ensure_issue(db, issue_id="issue-1")
    assert again.remediation_authorized is True
    assert len(_rows(db, "SELECT 1 FROM publication_actions")) == 2
    assert _post_calls(fake_gh) == []


@pytest.mark.parametrize("entry", ["publish", "ensure"])
def test_stale_prepared_create_is_invalidated_then_prepared_again(
    tmp_path: Path, fake_gh: Path, entry: str
) -> None:
    db = _filing_db(tmp_path)
    assert _publish(db, fake_gh, fault="after_prepare").reason_code == "prepared_for_resume"
    stale = _rows(db, "SELECT action_id, operation_id, binding_digest FROM publication_actions")
    _renew(db)

    def retry() -> publication.PublicationResult:
        if entry == "publish":
            return _publish(db, fake_gh)
        return publication.ensure_issue(
            db,
            issue_id="issue-1",
            profile_patterns=(),
            caller_actor="agent:test",
            caller_reference="request:test",
        )

    changed = retry()

    assert changed.reason_code == "action_binding_changed"
    assert changed.next_action == "retry_publication"
    assert changed.remediation_authorized is False
    assert _post_calls(fake_gh) == []
    assert _rows(db, "SELECT 1 FROM publication_actions") == []
    assert _rows(
        db,
        "SELECT action_id, operation_id, binding_digest, reason_code "
        "FROM publication_invalidations",
    ) == [(*stale[0], "action_binding_changed")]

    created = retry()

    assert created.outcome == "created"
    assert created.remediation_authorized is True
    assert len(_post_calls(fake_gh)) == 1
    fresh = _rows(db, "SELECT operation_id, state FROM publication_actions")
    assert [row[1] for row in fresh] == ["confirmed"]
    assert fresh[0][0] != stale[0][1]
    assert retry().number == created.number
    assert len(_post_calls(fake_gh)) == 1
    assert len(_rows(db, "SELECT 1 FROM publication_invalidations")) == 1


def test_prepared_create_with_superseded_proof_is_retired(tmp_path: Path, fake_gh: Path) -> None:
    db = _filing_db(tmp_path)
    assert _publish(db, fake_gh, fault="after_prepare").reason_code == "prepared_for_resume"
    _execute(
        db,
        """
        INSERT INTO observations (
            observation_id, submission_key, caller_hash, caller_json, receipt_json,
            issue_id, accepted_at, title, observed_behavior, external_links_json,
            dependency_version, target_name, target_ecosystem
        ) VALUES ('obs-2', 'key-2', 'hash', '{}', X'7B7D', 'issue-1', 'now', 'Private', 'Private',
                  '[]', '1.0.0', 'example-lib', 'python')
        """,
    )
    _execute(db, "INSERT INTO publishable_texts VALUES ('obs-2', ?)", (STRUCTURED_PUBLIC,))

    held = _publish(db, fake_gh)

    assert held.reason_code == "verification_required"
    assert held.next_action == "retry_publication"
    assert _post_calls(fake_gh) == []
    assert _rows(db, "SELECT 1 FROM publication_actions") == []
    assert _rows(db, "SELECT reason_code FROM publication_invalidations") == [
        ("verification_required",)
    ]
    again = publication.investigate_novel_issue(
        db, issue_id="issue-1", verifier=_trusted_verifier(), reproduce=_all_reproductions
    )
    assert again.status == "verified"
    assert _publish(db, fake_gh).outcome == "created"
    assert len(_post_calls(fake_gh)) == 1


def test_policy_recording_reports_an_unusable_store_without_a_traceback(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    document = tmp_path / "policy.json"
    document.write_text(
        json.dumps(
            {
                "schema_version": 1,
                "issue_id": "issue-1",
                "repository": REPOSITORY,
                "ownership": "personal",
                "permissions": {"filing": True, "commenting": False, "remediation": True},
                "destination": REPOSITORY,
                "rule_source": "https://example.invalid/contributing",
                "rule_revision": "policy-r1",
                "template_required": False,
                "attribution": {
                    "section": "Attribution:",
                    "fields": {"Introduced by": "example-author"},
                    "exempt": False,
                },
                "no_template_rule": True,
            }
        ),
        encoding="utf-8",
    )
    foreign = tmp_path / "private" / "foreign.sqlite3"
    foreign.parent.mkdir(mode=0o700)
    foreign.write_bytes(b"not a database")
    foreign.chmod(0o600)

    code = main(["record-policy", "--input", str(document), "--db", str(foreign)])

    output = capsys.readouterr()
    assert code != 0
    assert output.out == ""
    assert json.loads(output.err) == {"code": "database_unavailable", "field": "db"}


def test_grant_lost_after_create_stops_the_confirmation_read(
    tmp_path: Path, fake_gh: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    db = _filing_db(tmp_path)
    seen: list[int] = []

    def create_then_revoke(
        post: github.Post, repo: str, operation_id: str, *, hold: Callable[[], str | None]
    ) -> github.Issue:
        created = github.create_issue(post, repo, operation_id, hold=hold)
        _revoke(db)
        seen.append(len(_calls(fake_gh)))
        return created

    monkeypatch.setattr(publication, "create_issue", create_then_revoke)

    result = _publish(db, fake_gh)

    assert len(_calls(fake_gh)) == seen[0]
    assert (result.disposition, result.number, result.outcome) == ("ready", 101, "created")
    assert result.remediation_authorized is False
    assert result.reason_code == "task_grant_revoked"
    assert result.attribution_status == "not_checked"


def test_grant_lost_during_reconciliation_stops_remote_reads(
    tmp_path: Path, fake_gh: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    db = _filing_db(tmp_path)
    _settings(fake_gh, reply="lost")
    assert _publish(db, fake_gh).reason_code == "pending_reconciliation"
    _settings(fake_gh)
    seen: list[int] = []

    def reconcile_then_revoke(repo: str, operation_id: str, url: str | None) -> github.Issue:
        recovered = github.reconcile_create(repo, operation_id, url)
        _revoke(db)
        seen.append(len(_calls(fake_gh)))
        return recovered

    monkeypatch.setattr(publication, "reconcile_create", reconcile_then_revoke)

    result = _publish(db, fake_gh)

    assert len(_calls(fake_gh)) == seen[0]
    assert (result.disposition, result.outcome) == ("ready", "reconciled")
    assert result.remediation_authorized is False
    assert result.reason_code == "task_grant_revoked"
    assert len(_post_calls(fake_gh)) == 1


def test_ensure_issue_applies_profile_patterns_before_any_intent(
    tmp_path: Path, fake_gh: Path
) -> None:
    db = _filing_db(tmp_path)
    _pin(db, ("synthetic resolver",))

    denied = publication.ensure_issue(
        db, issue_id="issue-1", profile_patterns=("synthetic resolver",)
    )

    assert denied.reason_code == "payload_screening_failed"
    assert denied.remediation_authorized is False
    assert _rows(db, "SELECT 1 FROM publication_actions") == []
    assert _post_calls(fake_gh) == []


def test_ensure_issue_refuses_a_new_post_without_a_profile(tmp_path: Path, fake_gh: Path) -> None:
    db = _filing_db(tmp_path)

    refused = publication.ensure_issue(db, issue_id="issue-1")

    assert refused.disposition == "blocked"
    assert refused.reason_code == "screening_profile_required"
    assert refused.next_action == "provide_profile_config"
    assert _rows(db, "SELECT 1 FROM publication_actions") == []
    assert _post_calls(fake_gh) == []

    assert _publish(db, fake_gh, fault="after_prepare").reason_code == "prepared_for_resume"
    resumed = publication.ensure_issue(
        db, issue_id="issue-1", caller_actor="agent:test", caller_reference="request:test"
    )
    assert resumed.reason_code == "screening_profile_required"
    assert _post_calls(fake_gh) == []
    assert _rows(db, "SELECT state FROM publication_actions") == [("prepared",)]


def test_ensure_issue_command_screens_with_the_profile(
    tmp_path: Path,
    fake_gh: Path,
    valid_profile_dict: dict[str, object],
    write_profile: Callable[[object], Path],
    capsys: pytest.CaptureFixture[str],
) -> None:
    db = _filing_db(tmp_path)
    command = ["ensure-issue", "issue-1", "--db", str(db)]

    def with_profile(profile: Path) -> list[str]:
        return ["--config", str(profile), *command]

    assert main(command) != 0
    assert json.loads(capsys.readouterr().out)["reason_code"] == "screening_profile_required"

    valid_profile_dict["pii_patterns"] = ["synthetic resolver"]
    assert main(with_profile(write_profile(valid_profile_dict))) != 0
    assert json.loads(capsys.readouterr().out)["reason_code"] == "screening_patterns_mismatch"
    _pin(db, ("synthetic resolver",))
    assert main(with_profile(write_profile(valid_profile_dict))) != 0
    assert json.loads(capsys.readouterr().out)["reason_code"] == "payload_screening_failed"
    assert _post_calls(fake_gh) == []
    assert _rows(db, "SELECT 1 FROM publication_actions") == []

    assert main(with_profile(tmp_path / "missing-profile.json")) != 0
    assert json.loads(capsys.readouterr().out)["reason_code"] == "profile_unavailable"
    assert _post_calls(fake_gh) == []

    valid_profile_dict["pii_patterns"] = ["never-present-canary"]
    _pin(db, ("never-present-canary",))
    assert main(with_profile(write_profile(valid_profile_dict))) == 0
    document = json.loads(capsys.readouterr().out)
    assert (document["outcome"], document["remediation_authorized"]) == ("created", True)
    assert len(_post_calls(fake_gh)) == 1

    assert main(command) == 0
    assert json.loads(capsys.readouterr().out)["number"] == document["number"]
    assert len(_post_calls(fake_gh)) == 1


def test_inspection_reports_a_future_grant_as_not_current(tmp_path: Path) -> None:
    db = _publication_db(tmp_path)
    _revoke(db)
    now = datetime.now(UTC)
    future = authority.register_task_grant(
        db,
        issue_id="issue-1",
        repository=REPOSITORY,
        action="immediate_remediation",
        issuer="operator:pytest",
        task_ref="future-task",
        policy_revision=current_policy_revision(db, "issue-1"),
        issued_at=(now + timedelta(hours=1)).isoformat(),
        expires_at=(now + timedelta(hours=2)).isoformat(),
    )

    assert future.grant_id is not None
    assert authority.inspect_task_grant(db, grant_id=future.grant_id).status == "not_current"
    resolved = authority.resolve_authority(db, issue_id="issue-1", immediate_remediation=True)
    assert resolved.reason_code == "task_grant_not_current"


@pytest.mark.parametrize(
    "repository", ["owner/..", "owner/.", "../repo", "-owner/repo", "owner/-repo"]
)
def test_policy_rejects_path_like_repository_names(tmp_path: Path, repository: str) -> None:
    db = _publication_db(tmp_path)

    with pytest.raises(authority.AuthorityError) as raised:
        authority.record_repository_policy(
            db,
            issue_id="issue-1",
            repository=repository,
            ownership="personal",
            filing_permitted=True,
            commenting_permitted=False,
            remediation_permitted=True,
            destination=repository,
            rule_source="https://example.invalid/contributing",
            rule_revision="policy-path-like",
            template_required=False,
            attribution_section="Attribution:",
            attribution_fields={"Introduced by": "example-author"},
            no_template_rule=True,
        )

    assert raised.value.code == "invalid_value"


def _link(db: Path, fake_gh: Path, **changes: object) -> None:
    _execute(db, "INSERT INTO issue_links VALUES ('issue-1', ?, 55)", (REPOSITORY,))
    linked = _issue(55)
    linked.update(body="Attribution:\nIntroduced by: example-author\n", **changes)
    _seed(fake_gh, [linked])


@pytest.mark.parametrize("change", ["stale", "unapproved"])
@pytest.mark.parametrize("prepared", [False, True])
def test_outdated_proof_is_not_published_and_can_be_renewed(
    tmp_path: Path, fake_gh: Path, change: str, prepared: bool
) -> None:
    db = _filing_db(tmp_path)
    if prepared:
        assert _publish(db, fake_gh, fault="after_prepare").reason_code == "prepared_for_resume"
    verifier = _trusted_verifier()
    if change == "stale":
        old = (datetime.now(UTC) - timedelta(days=5)).isoformat()
        _execute(db, "UPDATE verification_records SET verified_at=?", (old,))
        reason = "verification_stale"
    else:
        verifier = publication.TrustedVerifier("replacement")
        _execute(
            db,
            "UPDATE repository_policy_constraints SET verification_sources_json=?",
            (json.dumps(["replacement"]),),
        )
        reason = "verification_source_unapproved"

    assert publication.select_publication_evidence(db, issue_id="issue-1").reason_code == reason
    assert _publish(db, fake_gh).reason_code == reason
    held = publication.ensure_issue(db, issue_id="issue-1", profile_patterns=())
    assert (held.reason_code, held.next_action) == (
        "verification_required",
        "run_trusted_verification",
    )
    assert _post_calls(fake_gh) == []

    renewed = publication.investigate_novel_issue(
        db, issue_id="issue-1", verifier=verifier, reproduce=_reproduction
    )
    assert renewed.status == "verified"
    assert len(_rows(db, "SELECT 1 FROM verification_records")) == 2
    assert sorted(_rows(db, "SELECT status FROM investigation_claims")) == [
        ("abandoned",),
        ("completed",),
    ]
    assert _publish(db, fake_gh).outcome == "created"
    assert len(_post_calls(fake_gh)) == 1


def test_proof_that_expires_before_dispatch_blocks_the_create(
    tmp_path: Path, fake_gh: Path
) -> None:
    db = _filing_db(tmp_path)

    def expire(_scope: publication.InvestigationScope) -> publication.DuplicateCoverage:
        old = (datetime.now(UTC) - timedelta(days=5)).isoformat()
        _execute(db, "UPDATE verification_records SET verified_at=?", (old,))
        return publication.fold_duplicate_coverage(())

    held = publication.publish_novel_issue(
        db,
        issue_id="issue-1",
        initial_coverage=publication.fold_duplicate_coverage(()),
        final_search=expire,
        profile_patterns=(),
    )

    assert held.remediation_authorized is False
    assert _post_calls(fake_gh) == []


def test_closed_linked_issue_never_authorizes_remediation(tmp_path: Path, fake_gh: Path) -> None:
    db = _publication_db(tmp_path)
    _link(db, fake_gh, state="closed")

    held = publication.ensure_issue(db, issue_id="issue-1")

    assert (held.disposition, held.number) == ("blocked", 55)
    assert held.reason_code == "closed_issue_requires_policy"
    assert held.next_action == "review_duplicate_evidence"
    assert held.remediation_authorized is False
    assert _rows(db, "SELECT 1 FROM publication_actions") == []


def test_created_issue_closed_later_stops_authorizing_remediation(
    tmp_path: Path, fake_gh: Path
) -> None:
    db = _filing_db(tmp_path)
    created = _publish(db, fake_gh)
    assert created.remediation_authorized is True
    remote = json.loads((fake_gh / "remote.json").read_text(encoding="utf-8"))
    for row in remote:
        row["state"] = "closed"
    _seed(fake_gh, remote)

    retained = _publish(db, fake_gh)

    assert (retained.disposition, retained.number) == ("ready", created.number)
    assert retained.remediation_authorized is False
    assert retained.reason_code == "closed_issue_requires_policy"


@pytest.mark.usefixtures("fake_gh")
def test_raising_reproduction_abandons_the_claim(tmp_path: Path) -> None:
    db = _unverified_db(tmp_path)

    def broken(
        _scope: publication.InvestigationScope,
    ) -> tuple[publication.ReproductionResult, ...]:
        raise RuntimeError("synthetic failure")

    failed = publication.investigate_novel_issue(
        db, issue_id="issue-1", verifier=_trusted_verifier(), reproduce=broken
    )

    assert (failed.status, failed.reason_code) == ("held", "verification_callback_failed")
    assert _rows(db, "SELECT status FROM investigation_claims") == [("abandoned",)]
    retried = publication.investigate_novel_issue(
        db, issue_id="issue-1", verifier=_trusted_verifier(), reproduce=_reproduction
    )
    assert retried.reason_code == "investigation_abandoned"


@pytest.mark.usefixtures("fake_gh")
def test_claim_is_released_when_reproduction_never_started(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    db = _unverified_db(tmp_path)
    real = publication.claim_novel_investigation

    def claim_then_lose(*arguments: object, **keywords: object) -> publication.InvestigationResult:
        claimed = real(*arguments, **keywords)  # type: ignore[arg-type]
        _revoke(db)
        return claimed

    monkeypatch.setattr(publication, "claim_novel_investigation", claim_then_lose)
    started: list[str] = []

    def reproduce(
        scope: publication.InvestigationScope,
    ) -> tuple[publication.ReproductionResult, ...]:
        started.append(scope.issue_id)
        return _reproduction(scope)

    held = publication.investigate_novel_issue(
        db, issue_id="issue-1", verifier=_trusted_verifier(), reproduce=reproduce
    )
    assert (held.status, held.reason_code) == ("held", "task_grant_revoked")
    assert started == []
    assert _rows(db, "SELECT 1 FROM investigation_claims") == []


def test_reuse_is_not_authorized_when_the_grant_is_lost_while_recording(
    tmp_path: Path, fake_gh: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    db = _publication_db(tmp_path)
    _link(db, fake_gh)
    real = publication._record_reuse

    def record_then_lose(*arguments: object, **keywords: object) -> None:
        real(*arguments, **keywords)  # type: ignore[arg-type]
        _revoke(db)

    monkeypatch.setattr(publication, "_record_reuse", record_then_lose)

    result = publication.ensure_issue(db, issue_id="issue-1")

    assert result.remediation_authorized is False
    assert result.reason_code == "task_grant_revoked"


def test_grant_lost_during_discovery_stops_pull_request_reads(
    tmp_path: Path, fake_gh: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    db = _filing_db(tmp_path)
    pulls = [_pull(7), _pull(8)]
    for row in pulls:
        row["title"] = "e missing example lib resolver"
    _seed(fake_gh, pulls)
    _seed_pulls(fake_gh, _pull_detail(7), _pull_detail(8))
    lose = [False]
    seen: list[int] = []

    def inventory_then_lose(repo: str) -> object:
        items = github.list_repository_items(repo)
        if lose[0]:
            _revoke(db)
            seen.append(len(_calls(fake_gh)))
        return items

    monkeypatch.setattr(publication, "list_repository_items", inventory_then_lose)
    before = len(_calls(fake_gh))
    publication.ensure_issue(db, issue_id="issue-1", profile_patterns=())
    assert len(_calls(fake_gh)) - before == 3, "control: a current grant reads both pull requests"
    lose[0] = True

    result = publication.ensure_issue(db, issue_id="issue-1", profile_patterns=())

    assert len(_calls(fake_gh)) == seen[0]
    assert result.remediation_authorized is False
    assert result.reason_code == "task_grant_revoked"


def test_schema_4_store_without_the_history_table_stays_readable(tmp_path: Path) -> None:
    db = _publication_db(tmp_path)
    _execute(db, "DROP TABLE publication_invalidations")

    existing = open_existing_intake_db(db)
    assert existing is not None
    existing.close()
    open_readonly_intake_db(db).close()

    assert _rows(db, "SELECT 1 FROM publication_invalidations") == []


def test_unreadable_profile_is_a_runtime_error_with_its_own_next_action(
    tmp_path: Path, fake_gh: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    db = _filing_db(tmp_path)
    missing = str(tmp_path / "missing-profile.json")

    code = main(["--config", missing, "ensure-issue", "issue-1", "--db", str(db)])

    document = json.loads(capsys.readouterr().out)
    assert code == ExitCode.RUNTIME
    assert document["reason_code"] == "profile_unavailable"
    assert document["next_action"] == "provide_profile_config"
    assert _post_calls(fake_gh) == []


@pytest.mark.parametrize("target", ["Steps: Run", "Title: Benign"])
def test_public_text_with_an_operation_marker_is_never_sent(
    tmp_path: Path, fake_gh: Path, target: str
) -> None:
    db = _publication_db(tmp_path)
    marked = STRUCTURED_PUBLIC.replace(target, f"{target} <!-- incedental-op:deadbeef -->")
    assert marked != STRUCTURED_PUBLIC
    _execute(db, "UPDATE publishable_texts SET text=?", (marked,))
    verified = publication.investigate_novel_issue(
        db, issue_id="issue-1", verifier=_trusted_verifier(), reproduce=_reproduction
    )
    assert verified.status == "verified"

    held = _publish(db, fake_gh)

    assert held.reason_code == "operation_marker_forbidden"
    assert _post_calls(fake_gh) == []
    assert _rows(db, "SELECT 1 FROM publication_actions") == []


def _record_revision(db: Path, revision: str, *, regrant: bool = True, **changes: object) -> None:
    """Record a policy revision; a change revokes the grant, so issue the next one."""
    rules: dict[str, object] = {
        "ownership": "personal",
        "filing_permitted": True,
        "commenting_permitted": False,
        "remediation_permitted": True,
        "rule_source": "https://example.invalid/contributing",
        "template_required": False,
        "attribution_section": "Attribution:",
        "attribution_fields": {"Introduced by": "example-author"},
        "no_template_rule": True,
        "screening_digest": pii.patterns_digest(()),
    }
    rules.update(changes)
    authority.record_repository_policy(
        db,
        issue_id="issue-1",
        repository=REPOSITORY,
        destination=REPOSITORY,
        rule_revision=revision,
        **rules,  # type: ignore[arg-type]
    )
    if regrant and not _rows(db, "SELECT 1 FROM task_grants WHERE revoked_at IS NULL"):
        _fresh_grant(db, f"after-{revision}")


def test_policy_changed_while_the_linked_issue_is_read_blocks_reuse(
    tmp_path: Path, fake_gh: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    db = _publication_db(tmp_path)
    _link(db, fake_gh)

    def read_then_revise(repo: str, number: int) -> github.Issue:
        issue = github.read_issue(repo, number)
        _record_revision(
            db,
            "policy-stricter",
            attribution_fields={"Introduced by": "example-author", "Commit": "abc123"},
        )
        return issue

    monkeypatch.setattr(publication, "read_issue", read_then_revise)

    result = publication.ensure_issue(db, issue_id="issue-1")

    assert result.remediation_authorized is False
    assert result.reason_code == "authority_changed"
    assert _rows(db, "SELECT 1 FROM publication_actions") == []


@pytest.mark.usefixtures("fake_gh")
def test_new_policy_revision_permits_a_fresh_investigation(tmp_path: Path) -> None:
    db = _unverified_db(tmp_path)
    _record_revision(db, "policy-short", verification_freshness_seconds=60)
    stale = publication.investigate_novel_issue(
        db, issue_id="issue-1", verifier=_trusted_verifier(), reproduce=_aged(1800)
    )
    assert stale.reason_code == "verification_stale"
    unchanged = publication.investigate_novel_issue(
        db, issue_id="issue-1", verifier=_trusted_verifier(), reproduce=_aged(1800)
    )
    assert unchanged.reason_code == "investigation_abandoned"

    _record_revision(db, "policy-longer", verification_freshness_seconds=86400)

    renewed = publication.investigate_novel_issue(
        db, issue_id="issue-1", verifier=_trusted_verifier(), reproduce=_aged(1800)
    )
    assert renewed.status == "verified"


def test_grant_lost_while_posting_skips_the_receipt_read(
    tmp_path: Path, fake_gh: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    db = _filing_db(tmp_path)
    real_run = subprocess.run

    def run(*arguments: object, **keywords: object) -> object:
        completed = real_run(*arguments, **keywords)  # type: ignore[call-overload]
        if _calls(fake_gh)[-1][0][:2] == ["issue", "create"]:
            _revoke(db)
        return completed

    monkeypatch.setattr("incedental.github.subprocess.run", run)

    held = _publish(db, fake_gh)

    assert _calls(fake_gh)[-1][0][:2] == ["issue", "create"]
    assert held.outcome == "pending_reconciliation"
    assert held.reason_code == "task_grant_revoked"
    assert held.next_action == "renew_task_grant_to_reconcile_no_repost"
    monkeypatch.setattr("incedental.github.subprocess.run", real_run)
    _renew_after_loss(db)
    recovered = publication.ensure_issue(db, issue_id="issue-1")
    assert (recovered.outcome, recovered.number) == ("reconciled", 101)
    assert len(_post_calls(fake_gh)) == 1


def _renew_after_loss(db: Path) -> None:
    now = datetime.now(UTC)
    authority.register_task_grant(
        db,
        issue_id="issue-1",
        repository=REPOSITORY,
        action="immediate_remediation",
        issuer="operator:pytest",
        task_ref="after-loss",
        policy_revision=current_policy_revision(db, "issue-1"),
        issued_at=(now - timedelta(minutes=1)).isoformat(),
        expires_at=(now + timedelta(hours=1)).isoformat(),
    )


def test_policy_that_expires_before_dispatch_leaves_the_action_unsent(
    tmp_path: Path, fake_gh: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    db = _filing_db(tmp_path)
    _execute(
        db,
        "UPDATE repository_policy_constraints SET valid_until=?",
        ((datetime.now(UTC) + timedelta(hours=1)).isoformat(),),
    )
    monkeypatch.setattr(publication, "_lost_authority", lambda _db, _issue_id: None)
    clock = datetime.now(UTC)

    class Later(datetime):
        @classmethod
        def now(cls, tz: object = None) -> datetime:  # type: ignore[override]
            return clock

    def expire(_scope: publication.InvestigationScope) -> publication.DuplicateCoverage:
        nonlocal clock
        until = str(_rows(db, "SELECT valid_until FROM repository_policy_constraints")[0][0])
        clock = datetime.fromisoformat(until.replace("Z", "+00:00")) + timedelta(seconds=1)
        _execute(
            db,
            "UPDATE task_grants SET expires_at=?",
            ((clock + timedelta(hours=1)).isoformat(),),
        )
        _execute(db, "UPDATE verification_records SET verified_at=?", (clock.isoformat(),))
        return publication.fold_duplicate_coverage(())

    monkeypatch.setattr(publication, "datetime", Later)
    held = publication.publish_novel_issue(
        db,
        issue_id="issue-1",
        initial_coverage=publication.fold_duplicate_coverage(()),
        final_search=expire,
        profile_patterns=(),
    )

    assert held.remediation_authorized is False
    assert (held.reason_code, held.next_action) == ("dispatch_state_changed", "retry_publication")
    assert _post_calls(fake_gh) == []
    assert _rows(db, "SELECT 1 FROM publication_actions") == []
    assert _rows(db, "SELECT reason_code FROM publication_invalidations") == [
        ("dispatch_state_changed",)
    ]


@pytest.mark.parametrize(
    ("field", "value"),
    [("template_fields", "x"), ("authorized_labels", 5), ("verification_sources", [1])],
)
def test_malformed_policy_collections_are_validation_errors(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], field: str, value: object
) -> None:
    document = {
        "schema_version": 1,
        "issue_id": "issue-1",
        "repository": REPOSITORY,
        "ownership": "personal",
        "permissions": {"filing": True, "commenting": False, "remediation": True},
        "destination": REPOSITORY,
        "rule_source": "https://example.invalid/contributing",
        "rule_revision": "policy-r1",
        "template_required": False,
        "attribution": {"section": None, "fields": {}, "exempt": True},
        "no_template_rule": True,
        field: value,
    }
    source = tmp_path / "policy.json"
    source.write_text(json.dumps(document), encoding="utf-8")

    code = main(["record-policy", "--input", str(source), "--db", str(_publication_db(tmp_path))])

    output = capsys.readouterr()
    assert code == ExitCode.VALIDATION
    assert json.loads(output.err) == {"code": "invalid_policy_document", "field": field}


@pytest.mark.usefixtures("fake_gh")
def test_template_never_drops_an_affected_coordinate(tmp_path: Path) -> None:
    db = _publication_db(tmp_path, public_rows=2)
    _execute(db, "UPDATE observations SET dependency_version='2.0.0' WHERE observation_id='obs-2'")
    for observation, version in (("obs-1", "1.0.0"), ("obs-2", "2.0.0")):
        _execute(
            db,
            "UPDATE publishable_texts SET text=? WHERE observation_id=?",
            (STRUCTURED_PUBLIC.replace("version=1.0.0", f"version={version}"), observation),
        )
    _record_revision(
        db,
        "policy-template",
        template_required=True,
        no_template_rule=False,
        template_profile=str(tmp_path / "profile.json"),
        template_digest="a" * 64,
        template_fields={"steps": "Steps"},
    )

    def both(
        scope: publication.InvestigationScope,
    ) -> tuple[publication.ReproductionResult, ...]:
        base = _reproduction(scope)[0]
        return tuple(
            dataclasses.replace(
                base,
                coordinate=coordinate,
                observation_ids=tuple(source.observation_id for source in sources),
                text_digests=tuple(source.text_digest for source in sources),
            )
            for coordinate in scope.coordinates
            for sources in (scope.sources_by_coordinate[coordinate],)
        )

    verified = publication.investigate_novel_issue(
        db, issue_id="issue-1", verifier=_trusted_verifier(), reproduce=both
    )
    assert verified.status == "verified"

    with pytest.raises(publication.PublicationError, match="template_coordinates_unsupported"):
        publication.render_publication_report(db, issue_id="issue-1")


def test_reused_effect_without_a_grant_is_shown_locally(tmp_path: Path, fake_gh: Path) -> None:
    db = _publication_db(tmp_path)
    _link(db, fake_gh)
    assert publication.ensure_issue(db, issue_id="issue-1").outcome == "reused"
    _revoke(db)
    before = len(_calls(fake_gh))

    local = publication.ensure_issue(db, issue_id="issue-1")

    assert (local.repository, local.number, local.outcome) == (REPOSITORY, 55, "reused")
    assert local.remediation_authorized is False
    assert local.reason_code == "task_grant_revoked"
    assert len(_calls(fake_gh)) == before


@pytest.mark.usefixtures("fake_gh")
def test_grant_lost_during_reproduction_allows_a_retry_after_renewal(tmp_path: Path) -> None:
    db = _unverified_db(tmp_path)

    def lose(
        scope: publication.InvestigationScope,
    ) -> tuple[publication.ReproductionResult, ...]:
        _revoke(db)
        return _reproduction(scope)

    held = publication.investigate_novel_issue(
        db, issue_id="issue-1", verifier=_trusted_verifier(), reproduce=lose
    )

    assert held.reason_code == "investigation_preflight_changed"
    assert _rows(db, "SELECT 1 FROM verification_records") == []
    _renew_after_loss(db)
    retried = publication.investigate_novel_issue(
        db, issue_id="issue-1", verifier=_trusted_verifier(), reproduce=_reproduction
    )
    assert retried.status == "verified"


@pytest.mark.parametrize("versions", [("1.0.0", "2.0.0"), ("2.0.0", "1.0.0")])
def test_several_versions_publish_whatever_order_their_observations_have(
    tmp_path: Path, fake_gh: Path, versions: tuple[str, str]
) -> None:
    db = _publication_db(tmp_path, public_rows=2)
    for observation, version in zip(("obs-1", "obs-2"), versions, strict=True):
        _execute(
            db,
            "UPDATE observations SET dependency_version=? WHERE observation_id=?",
            (version, observation),
        )
        _execute(
            db,
            "UPDATE publishable_texts SET text=? WHERE observation_id=?",
            (STRUCTURED_PUBLIC.replace("version=1.0.0", f"version={version}"), observation),
        )

    def both(
        scope: publication.InvestigationScope,
    ) -> tuple[publication.ReproductionResult, ...]:
        base = _reproduction(scope)[0]
        return tuple(
            dataclasses.replace(
                base,
                coordinate=coordinate,
                observation_ids=tuple(source.observation_id for source in sources),
                text_digests=tuple(source.text_digest for source in sources),
            )
            for coordinate in scope.coordinates
            for sources in (scope.sources_by_coordinate[coordinate],)
        )

    verified = publication.investigate_novel_issue(
        db, issue_id="issue-1", verifier=_trusted_verifier(), reproduce=both
    )
    assert verified.status == "verified"

    created = _publish(db, fake_gh)

    assert (created.outcome, created.attribution_status) == ("created", "verified")
    assert created.remediation_authorized is True
    [(body,)] = [
        (json.loads(str(row[0]))["body"],)
        for row in _rows(db, "SELECT match_evidence_json FROM publication_actions")
    ]
    assert str(body).count("Attribution:") == 1
    assert all(f"Affected: version={version}" in str(body) for version in versions)
    assert len(_post_calls(fake_gh)) == 1


def test_late_duplicate_is_returned_and_recorded(tmp_path: Path, fake_gh: Path) -> None:
    db = _filing_db(tmp_path)
    late = publication.DuplicateCandidate(
        "issue", 77, "open", "match", f"https://github.com/{REPOSITORY}/issues/77"
    )

    held = _publish(db, fake_gh, final=publication.fold_duplicate_coverage((late,)))

    assert (held.reason_code, held.next_action) == (
        "final_duplicate_found",
        "review_duplicate_evidence",
    )
    assert (held.number, held.url) == (77, late.url)
    assert _post_calls(fake_gh) == []
    assert _rows(db, "SELECT 1 FROM publication_actions") == []
    [(reason, evidence)] = _rows(
        db, "SELECT reason_code, match_evidence_json FROM publication_invalidations"
    )
    assert reason == "final_duplicate_found"
    assert json.loads(str(evidence))["final_candidates"] == [dataclasses.asdict(late)]


def test_incomplete_final_search_keeps_the_action_prepared(tmp_path: Path, fake_gh: Path) -> None:
    db = _filing_db(tmp_path)
    incomplete = publication.DuplicateCoverage(False, "deferred", reason_code="gh_failed")

    held = _publish(db, fake_gh, final=incomplete)

    assert held.reason_code == "gh_failed"
    assert _rows(db, "SELECT state FROM publication_actions") == [("prepared",)]
    assert _post_calls(fake_gh) == []
    assert _publish(db, fake_gh).outcome == "created"


@pytest.mark.parametrize(
    ("expires", "starts", "overlaps"),
    [(".500000", "", True), ("", ".500000", False), ("", "", False)],
)
def test_grant_overlap_compares_instants(
    tmp_path: Path, expires: str, starts: str, overlaps: bool
) -> None:
    db = _publication_db(tmp_path)
    _revoke(db)
    day = (datetime.now(UTC) + timedelta(days=2)).date().isoformat()

    def register(reference: str, issued_at: str, expires_at: str) -> None:
        authority.register_task_grant(
            db,
            issue_id="issue-1",
            repository=REPOSITORY,
            action="immediate_remediation",
            issuer="operator:pytest",
            task_ref=reference,
            policy_revision=current_policy_revision(db, "issue-1"),
            issued_at=issued_at,
            expires_at=expires_at,
        )

    register("first", f"{day}T00:00:00Z", f"{day}T01:00:00{expires}Z")
    if overlaps:
        with pytest.raises(authority.AuthorityError, match="overlapping_task_grant"):
            register("second", f"{day}T01:00:00{starts}Z", f"{day}T02:00:00Z")
    else:
        register("second", f"{day}T01:00:00{starts}Z", f"{day}T02:00:00Z")


ATTRIBUTED = "Attribution:\nIntroduced by: example-author\n"


def _existing(fake_gh: Path, changes: dict[str, object] | None = None) -> None:
    row = {**_issue(55, title="Build fails with E_MISSING"), "body": ATTRIBUTED}
    _seed(fake_gh, [{**row, **(changes or {})}])


def _link_issue(db: Path, number: int = 55) -> publication.PublicationResult:
    return publication.link_issue(
        db,
        issue_id="issue-1",
        number=number,
        caller_actor="agent:test",
        caller_reference="request:test",
    )


def test_link_issue_adopts_an_existing_open_issue(tmp_path: Path, fake_gh: Path) -> None:
    db = _publication_db(tmp_path)
    _existing(fake_gh)

    linked = _link_issue(db)

    assert (linked.disposition, linked.number, linked.outcome) == ("ready", 55, "reused")
    assert linked.remediation_authorized is True
    assert _rows(db, "SELECT * FROM issue_links") == [("issue-1", REPOSITORY, 55)]
    [(state, evidence, actor)] = _rows(
        db, "SELECT state, match_evidence_json, caller_actor FROM publication_actions"
    )
    assert (state, actor) == ("confirmed", "agent:test")
    assert json.loads(str(evidence)) == {"kind": "explicit_link", "number": 55}
    again = publication.ensure_issue(db, issue_id="issue-1")
    assert (again.disposition, again.number, again.remediation_authorized) == ("ready", 55, True)
    assert _link_issue(db).outcome == "reused"
    assert len(_rows(db, "SELECT 1 FROM issue_links")) == 1
    assert _post_calls(fake_gh) == []


@pytest.mark.parametrize(
    ("changes", "reason"),
    [
        ({"state": "closed"}, "closed_issue_requires_policy"),
        ({"body": "No attribution"}, "required_attribution_missing"),
        ({"pull_request": {}}, "remote_issue_unavailable"),
        ({"title": "Bump dependency"}, "issue_does_not_match"),
    ],
)
def test_link_issue_refuses_an_unqualified_issue(
    tmp_path: Path, fake_gh: Path, changes: dict[str, object], reason: str
) -> None:
    db = _publication_db(tmp_path)
    _existing(fake_gh, changes)

    held = _link_issue(db)

    assert (held.disposition, held.reason_code) == ("blocked", reason)
    assert held.remediation_authorized is False
    assert _rows(db, "SELECT 1 FROM issue_links") == []
    assert _rows(db, "SELECT 1 FROM publication_actions") == []


def test_link_issue_never_replaces_another_link(tmp_path: Path, fake_gh: Path) -> None:
    db = _publication_db(tmp_path)
    _link(db, fake_gh)

    held = _link_issue(db, 56)

    assert (held.reason_code, held.number) == ("issue_already_linked", 55)
    assert _rows(db, "SELECT issue_number FROM issue_links") == [(55,)]


def test_link_issue_retires_an_unsent_create(tmp_path: Path, fake_gh: Path) -> None:
    db = _filing_db(tmp_path)
    assert _publish(db, fake_gh, fault="after_prepare").reason_code == "prepared_for_resume"
    _existing(fake_gh)

    assert _link_issue(db).outcome == "reused"

    assert _rows(db, "SELECT reason_code FROM publication_invalidations") == [
        ("linked_existing_issue",)
    ]
    assert _rows(db, "SELECT action_kind FROM publication_actions") == [("reuse",)]
    assert _rows(db, "SELECT issue_number FROM issue_links") == [(55,)]
    again = publication.ensure_issue(db, issue_id="issue-1")
    assert (again.disposition, again.number, again.remediation_authorized) == ("ready", 55, True)
    assert _post_calls(fake_gh) == []


def test_link_issue_never_hides_an_uncertain_send(tmp_path: Path, fake_gh: Path) -> None:
    db = _filing_db(tmp_path)
    _publish(db, fake_gh, fault="after_dispatch_claim")
    _existing(fake_gh)

    held = _link_issue(db)

    assert (held.reason_code, held.next_action) == (
        "pending_reconciliation",
        "reconcile_publication",
    )
    assert _rows(db, "SELECT state FROM publication_actions") == [("dispatching",)]
    assert _rows(db, "SELECT 1 FROM issue_links") == []


def test_link_issue_records_nothing_when_a_send_starts_during_the_read(
    tmp_path: Path, fake_gh: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    db = _filing_db(tmp_path)
    _existing(fake_gh)

    def read_then_dispatch(repo: str, number: int) -> github.Issue:
        issue = github.read_issue(repo, number)
        _publish(db, fake_gh, fault="after_dispatch_claim")
        return issue

    monkeypatch.setattr(publication, "read_issue", read_then_dispatch)

    held = _link_issue(db)

    assert (held.disposition, held.reason_code) == ("blocked", "pending_reconciliation")
    assert _rows(db, "SELECT state FROM publication_actions") == [("dispatching",)]
    assert _rows(db, "SELECT 1 FROM issue_links") == []


def test_link_issue_records_nothing_when_the_grant_is_lost_during_the_read(
    tmp_path: Path, fake_gh: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    db = _publication_db(tmp_path)
    _existing(fake_gh)

    def read_then_revoke(repo: str, number: int) -> github.Issue:
        issue = github.read_issue(repo, number)
        _revoke(db)
        return issue

    monkeypatch.setattr(publication, "read_issue", read_then_revoke)

    held = _link_issue(db)

    assert (held.disposition, held.reason_code) == ("blocked", "task_grant_revoked")
    assert held.remediation_authorized is False
    assert _rows(db, "SELECT 1 FROM issue_links") == []


@pytest.mark.parametrize(
    ("number", "exit_code"), [("55", ExitCode.OK), ("0", 2), ("-1", 2), ("x", 2), ("9" * 30, 2)]
)
def test_link_issue_command(
    tmp_path: Path,
    fake_gh: Path,
    capsys: pytest.CaptureFixture[str],
    number: str,
    exit_code: int,
) -> None:
    db = _publication_db(tmp_path)
    _existing(fake_gh)

    status = main(["link-issue", "issue-1", f"--number={number}", "--db", str(db)])
    output = capsys.readouterr()

    assert status == exit_code
    if status == ExitCode.OK:
        assert json.loads(output.out)["number"] == 55
    else:
        assert json.loads(output.err) == {"code": "invalid_value", "field": "number"}
        assert _calls(fake_gh) == []


@pytest.mark.parametrize(
    ("body", "matches"),
    [
        ("Fails with E_MISSING", True),
        ("The resolver cannot produce the artifact", True),
        ("Breaks when example-lib is installed", True),
        ("An example of unrelated documentation", False),
    ],
)
def test_duplicates_match_any_recorded_identifier(
    tmp_path: Path, fake_gh: Path, body: str, matches: bool
) -> None:
    db = _publication_db(tmp_path)
    _seed(fake_gh, [{**_issue(12, title="Build fails"), "body": body}])

    held = publication.ensure_issue(db, issue_id="issue-1", profile_patterns=())

    assert held.reason_code == ("confirmed_open_issue" if matches else "verification_required")
    assert held.number == (12 if matches else None)


@pytest.mark.parametrize("only", [False, True])
def test_package_name_is_skipped_in_its_own_repository(only: bool) -> None:
    """Nearly every issue there names the package, so the name identifies nothing."""
    code, component = (None, "-") if only else ("E_MISSING", "resolver")
    assert publication._duplicate_identifiers(
        "example/example-lib", target="example-lib", component=component, code=code
    ) == (("example-lib",) if only else ("E_MISSING", "resolver"))


@pytest.mark.usefixtures("fake_gh")
def test_completed_claim_without_proof_records_is_not_proof(tmp_path: Path) -> None:
    db = _filing_db(tmp_path)
    _execute(db, "DELETE FROM verification_records")

    retried = publication.investigate_novel_issue(
        db, issue_id="issue-1", verifier=_trusted_verifier(), reproduce=_reproduction
    )

    assert (retried.status, retried.reason_code) != ("shared", "verified_finding_reused")
    assert len(_rows(db, "SELECT 1 FROM verification_records")) == 1


@pytest.mark.parametrize("link", [True, False])
def test_reuse_records_nothing_when_the_grant_is_lost_before_the_write(
    tmp_path: Path, fake_gh: Path, monkeypatch: pytest.MonkeyPatch, link: bool
) -> None:
    db = _filing_db(tmp_path) if link else _publication_db(tmp_path)
    if link:
        _publish(db, fake_gh, fault="after_prepare")
        _existing(fake_gh)
    else:
        _link(db, fake_gh)
    before = _rows(db, "SELECT state FROM publication_actions")
    links = _rows(db, "SELECT * FROM issue_links")
    record = publication._record_reuse

    def lose_then_record(*arguments: Any, **keywords: Any) -> None:
        _revoke(db)
        record(*arguments, **keywords)

    monkeypatch.setattr(publication, "_record_reuse", lose_then_record)

    held = _link_issue(db) if link else publication.ensure_issue(db, issue_id="issue-1")

    assert (held.disposition, held.reason_code) == ("blocked", "task_grant_revoked")
    assert held.remediation_authorized is False
    assert _rows(db, "SELECT state FROM publication_actions") == before
    assert _rows(db, "SELECT * FROM issue_links") == links
    assert _rows(db, "SELECT 1 FROM publication_effects") == []
    assert _rows(db, "SELECT 1 FROM publication_invalidations") == []


def test_policy_and_grant_are_read_as_one_snapshot(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """No writer can commit between reading the policy and reading its grants."""
    db = _publication_db(tmp_path)
    committed: list[bool] = []

    def write_between(statement: str) -> None:
        if "FROM task_grants" not in statement:
            return
        writer = sqlite3.connect(db, timeout=0, autocommit=True)
        try:
            writer.execute("UPDATE task_grants SET revoked_at='2026-01-01T00:00:00Z'")
            committed.append(True)
        except sqlite3.OperationalError:
            committed.append(False)
        finally:
            writer.close()

    def traced(path: Path | None) -> sqlite3.Connection:
        connection = open_intake_db(path)
        connection.set_trace_callback(write_between)
        return connection

    monkeypatch.setattr(authority, "open_intake_db", traced)

    seen = authority.resolve_authority(db, issue_id="issue-1", immediate_remediation=True)

    assert committed == [False]
    assert seen.status == "authorized"


@pytest.mark.usefixtures("fake_gh")
@pytest.mark.parametrize("negative_first", [True, False])
def test_two_results_for_one_coordinate_are_never_proof(
    tmp_path: Path, negative_first: bool
) -> None:
    db = _unverified_db(tmp_path)

    def contradict(
        scope: publication.InvestigationScope,
    ) -> tuple[publication.ReproductionResult, ...]:
        [positive] = _reproduction(scope)
        negative = dataclasses.replace(positive, verdict="not_reproduced")
        return (negative, positive) if negative_first else (positive, negative)

    held = publication.investigate_novel_issue(
        db, issue_id="issue-1", verifier=_trusted_verifier(), reproduce=contradict
    )

    assert (held.status, held.reason_code) == ("held", "verification_scope_incomplete")
    assert _rows(db, "SELECT 1 FROM verification_records") == []


@pytest.mark.parametrize(
    ("repository", "kept"),
    [
        ("example/example-lib", False),
        ("example/example_lib", False),
        ("example/example-lib-integration", True),
        ("example/lib-example", True),
    ],
)
def test_only_the_same_repository_name_drops_the_package_name(repository: str, kept: bool) -> None:
    identifiers = publication._duplicate_identifiers(
        repository, target="example-lib", component="resolver", code=None
    )
    assert ("example-lib" in identifiers) is kept


def test_unsendable_public_text_is_a_safe_hold(
    tmp_path: Path, fake_gh: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    db = _unverified_db(tmp_path)
    _execute(
        db,
        "UPDATE publishable_texts SET text=?",
        (STRUCTURED_PUBLIC.replace("Title: Benign", "Title: Be\x00nign"),),
    )
    verified = publication.investigate_novel_issue(
        db, issue_id="issue-1", verifier=_trusted_verifier(), reproduce=_reproduction
    )
    assert verified.status == "verified"

    held = _publish(db, fake_gh)

    assert (held.remediation_authorized, held.reason_code) == (False, "payload_unsendable")
    assert _post_calls(fake_gh) == []
    assert _rows(db, "SELECT 1 FROM publication_actions") == []
    assert capsys.readouterr().err == ""


def test_attribution_is_written_under_the_policy_heading(tmp_path: Path, fake_gh: Path) -> None:
    db = _unverified_db(tmp_path)
    _record_revision(db, "policy-heading", attribution_section="### Attribution")
    verified = publication.investigate_novel_issue(
        db, issue_id="issue-1", verifier=_trusted_verifier(), reproduce=_reproduction
    )
    assert verified.status == "verified"

    created = _publish(db, fake_gh)

    assert (created.outcome, created.attribution_status) == ("created", "verified")
    assert created.remediation_authorized is True


def test_send_that_started_elsewhere_is_not_reported_as_retired(
    tmp_path: Path, fake_gh: Path
) -> None:
    db = _filing_db(tmp_path)
    late = publication.DuplicateCandidate(
        "issue", 77, "open", "match", f"https://github.com/{REPOSITORY}/issues/77"
    )

    def dispatch_elsewhere(_scope: publication.InvestigationScope) -> publication.DuplicateCoverage:
        _publish(db, fake_gh, fault="after_dispatch_claim")
        return publication.fold_duplicate_coverage((late,))

    held = publication.publish_novel_issue(
        db,
        issue_id="issue-1",
        initial_coverage=publication.fold_duplicate_coverage(()),
        final_search=dispatch_elsewhere,
        profile_patterns=(),
        caller_actor="agent:test",
        caller_reference="request:test",
    )

    assert (held.reason_code, held.next_action) == (
        "pending_reconciliation",
        "reconcile_publication",
    )
    assert _rows(db, "SELECT state FROM publication_actions") == [("dispatching",)]


def test_dispatch_needs_proof_for_every_observation(tmp_path: Path, fake_gh: Path) -> None:
    db = _publication_db(tmp_path, public_rows=2)
    _execute(db, "UPDATE publishable_texts SET text=?", (STRUCTURED_PUBLIC,))
    verified = publication.investigate_novel_issue(
        db, issue_id="issue-1", verifier=_trusted_verifier(), reproduce=_all_reproductions
    )
    assert verified.status == "verified"

    def lose_one(_scope: publication.InvestigationScope) -> publication.DuplicateCoverage:
        _execute(db, "DELETE FROM verification_records WHERE observation_id='obs-2'")
        return publication.fold_duplicate_coverage(())

    held = publication.publish_novel_issue(
        db,
        issue_id="issue-1",
        initial_coverage=publication.fold_duplicate_coverage(()),
        final_search=lose_one,
        profile_patterns=(),
        caller_actor="agent:test",
        caller_reference="request:test",
    )

    assert held.reason_code == "dispatch_state_changed"
    assert _post_calls(fake_gh) == []


def test_latest_grant_reason_compares_instants(tmp_path: Path) -> None:
    db = _publication_db(tmp_path)
    _execute(
        db,
        "UPDATE task_grants SET issued_at='2026-01-01T00:00:00Z', "
        "expires_at='2026-01-01T00:00:00.400000Z', revoked_at='2026-01-01T00:00:00Z'",
    )
    authority.register_task_grant(
        db,
        issue_id="issue-1",
        repository=REPOSITORY,
        action="immediate_remediation",
        issuer="operator:pytest",
        task_ref="later",
        policy_revision=current_policy_revision(db, "issue-1"),
        issued_at="2026-01-01T00:00:00.500000Z",
        expires_at="2026-01-01T01:00:00Z",
    )

    seen = authority.resolve_authority(db, issue_id="issue-1", immediate_remediation=True)

    assert seen.reason_code == "task_grant_expired"


@pytest.mark.parametrize(
    ("public", "heading", "reason"),
    [
        (
            STRUCTURED_PUBLIC.replace("Steps:", "### Attribution\nSteps:"),
            "### Attribution",
            "required_attribution_missing",
        ),
        (
            STRUCTURED_PUBLIC.replace("Attribution:\n", "Attribution: "),
            "Attribution:",
            "public_report_ambiguous",
        ),
        (
            STRUCTURED_PUBLIC,
            "### Attribution <!-- incedental-op:old -->",
            "operation_marker_forbidden",
        ),
    ],
)
def test_report_that_could_not_be_used_once_posted_is_not_posted(
    tmp_path: Path, fake_gh: Path, public: str, heading: str, reason: str
) -> None:
    db = _publication_db(tmp_path)
    _execute(db, "UPDATE publishable_texts SET text=?", (public,))
    _record_revision(db, "policy-heading", attribution_section=heading)
    verified = publication.investigate_novel_issue(
        db, issue_id="issue-1", verifier=_trusted_verifier(), reproduce=_reproduction
    )
    assert verified.status == "verified"

    held = _publish(db, fake_gh)

    assert (held.remediation_authorized, held.reason_code) == (False, reason)
    assert _post_calls(fake_gh) == []


@pytest.mark.parametrize(
    "body",
    [
        f"The build fails.\n\n<!--\n{ATTRIBUTED}-->\n",
        f"The build fails.\n\n<!--\n{ATTRIBUTED}",
        f"The build fails.\n\n```text\n{ATTRIBUTED}```\n",
        "The build fails.\n\n    Attribution:\n    Introduced by: example-author\n",
        "<!-- note -->Attribution:\nIntroduced by: example-author\n",
    ],
)
def test_attribution_readers_cannot_see_does_not_count(
    tmp_path: Path, fake_gh: Path, body: str
) -> None:
    db = _publication_db(tmp_path)
    _existing(fake_gh, {"body": body})

    held = _link_issue(db)

    assert (held.reason_code, held.remediation_authorized) == (
        "required_attribution_missing",
        False,
    )
    assert _rows(db, "SELECT 1 FROM issue_links") == []


def test_report_and_proof_come_from_the_same_investigation(
    tmp_path: Path, fake_gh: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A re-verification between rendering and binding never pairs with the old report."""
    db = _filing_db(tmp_path)
    render = publication.render_publication_report
    switched: list[bool] = []

    def differently(
        scope: publication.InvestigationScope,
    ) -> tuple[publication.ReproductionResult, ...]:
        return tuple(
            dataclasses.replace(item, actual="artifact is corrupt") for item in _reproduction(scope)
        )

    def render_then_reverify(*arguments: Any, **keywords: Any) -> publication.PublicReport:
        report = render(*arguments, **keywords)
        if not switched:
            switched.append(True)
            _execute(db, "UPDATE verification_records SET verified_at='2026-01-01T00:00:00Z'")
            again = publication.investigate_novel_issue(
                db, issue_id="issue-1", verifier=_trusted_verifier(), reproduce=differently
            )
            assert again.status == "verified"
        return report

    monkeypatch.setattr(publication, "render_publication_report", render_then_reverify)

    held = _publish(db, fake_gh)

    assert switched
    assert held.remediation_authorized is False
    assert _post_calls(fake_gh) == []


@pytest.mark.parametrize("state", ["linked", "linking", "dispatching"])
def test_grant_lost_during_local_lookups_starts_no_request(
    tmp_path: Path, fake_gh: Path, monkeypatch: pytest.MonkeyPatch, state: str
) -> None:
    db = _filing_db(tmp_path)
    if state == "linked":
        _link(db, fake_gh)
    elif state == "linking":
        _existing(fake_gh)
    else:
        _publish(db, fake_gh, fault="after_dispatch_claim")
    before = len(_calls(fake_gh))
    lost: list[bool] = []

    def lose_then_open(path: Path | None) -> sqlite3.Connection:
        if not lost:
            lost.append(True)
            _revoke(db)
        return open_intake_db(path)

    monkeypatch.setattr(publication, "open_intake_db", lose_then_open)

    if state == "linking":
        held = _link_issue(db)
    elif state == "linked":
        held = publication.ensure_issue(db, issue_id="issue-1")
    else:
        held = _publish(db, fake_gh)

    assert lost
    assert held.reason_code == "task_grant_revoked"
    assert held.remediation_authorized is False
    assert len(_calls(fake_gh)) == before


def _checkboxes() -> Section:
    options = ("Reproduced", "Checked duplicates", "Has a workaround")
    return Section("checks", "checkboxes", "Checks", False, options, options[:2], None)


def test_checkbox_answers_cover_every_required_option() -> None:
    assert publication._template_answer(_checkboxes(), "Checked duplicates, Reproduced") == (
        "- [x] Reproduced\n- [x] Checked duplicates\n- [ ] Has a workaround"
    )


@pytest.mark.parametrize(
    ("answer", "reason"),
    [
        (None, "template_option_missing"),
        ("Reproduced", "template_option_missing"),
        ("Reproduced, Checked duplicates, Other", "template_option_invalid"),
        ("Reproduced, Reproduced, Checked duplicates", "template_option_invalid"),
    ],
)
def test_checkbox_answers_are_validated(answer: str | None, reason: str) -> None:
    with pytest.raises(publication.PublicationError, match=reason):
        publication._template_answer(_checkboxes(), answer)


def test_confirmed_action_never_adopts_another_issue(tmp_path: Path, fake_gh: Path) -> None:
    db = _filing_db(tmp_path)
    assert _publish(db, fake_gh).number == 101
    [(action_id,)] = _rows(db, "SELECT action_id FROM publication_actions")

    with pytest.raises(publication.PublicationError, match="publication_identity_conflict"):
        publication._adopt_created_issue(
            db,
            action_id=str(action_id),
            issue_id="issue-1",
            issue=github.Issue(REPOSITORY, 77, "open", "Other", ATTRIBUTED),
            outcome="reconciled",
        )


def test_report_is_rendered_under_the_policy_it_is_bound_to(
    tmp_path: Path, fake_gh: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A policy that was current only while rendering decides nothing about the post."""
    db = _filing_db(tmp_path)
    render = publication.render_publication_report

    def render_under_another_policy(*arguments: Any, **keywords: Any) -> publication.PublicReport:
        original = str(_rows(db, "SELECT policy_revision FROM issue_destinations")[0][0])
        _record_revision(db, "policy-other", authorized_labels=("urgent",))
        try:
            return render(*arguments, **keywords)
        finally:
            _execute(db, "UPDATE issue_destinations SET policy_revision=?", (original,))

    monkeypatch.setattr(publication, "render_publication_report", render_under_another_policy)

    _publish(db, fake_gh)

    assert all("urgent" not in str(call) for call in _post_calls(fake_gh))


@pytest.mark.usefixtures("fake_gh")
def test_grant_lost_during_the_last_listing_never_starts_the_verifier(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    db = _unverified_db(tmp_path)
    listings: list[int] = []
    started: list[bool] = []

    def list_then_revoke(repo: str) -> tuple[github.RepositoryItem, ...]:
        items = github.list_repository_items(repo)
        listings.append(1)
        if len(listings) == 2:
            _revoke(db)
        return items

    def reproduce(
        scope: publication.InvestigationScope,
    ) -> tuple[publication.ReproductionResult, ...]:
        started.append(True)
        return _reproduction(scope)

    monkeypatch.setattr(publication, "list_repository_items", list_then_revoke)

    held = publication.investigate_novel_issue(
        db, issue_id="issue-1", verifier=_trusted_verifier(), reproduce=reproduce
    )

    assert len(listings) == 2
    assert (held.status, held.reason_code) == ("held", "task_grant_revoked")
    assert started == []


@pytest.mark.usefixtures("fake_gh")
def test_proof_for_a_restored_policy_is_selected_again(tmp_path: Path) -> None:
    db = _filing_db(tmp_path)
    [(original, first)] = _rows(
        db,
        "SELECT d.policy_revision, c.claim_id "
        "FROM issue_destinations AS d, investigation_claims AS c",
    )
    _record_revision(db, "policy-later")
    later = publication.investigate_novel_issue(
        db, issue_id="issue-1", verifier=_trusted_verifier(), reproduce=_reproduction
    )
    assert later.status == "verified"
    _execute(db, "UPDATE issue_destinations SET policy_revision=?", (original,))

    selected = publication.select_publication_evidence(db, issue_id="issue-1")

    assert (selected.status, selected.claim_id) == ("ready", first)


def test_proof_changed_before_dispatch_is_not_sent(tmp_path: Path, fake_gh: Path) -> None:
    for column, value in (
        ("actual", "artifact is corrupt"),
        ("expected", "something else"),
        ("run_reference", "run:other"),
        ("verified_at", datetime.now(UTC).isoformat()),
    ):
        case = tmp_path / column
        case.mkdir()
        db = _filing_db(case)

        def change(
            _scope: publication.InvestigationScope,
            db: Path = db,
            column: str = column,
            value: str = value,
        ) -> publication.DuplicateCoverage:
            _execute(db, f"UPDATE verification_records SET {column}=?", (value,))  # noqa: S608
            return publication.fold_duplicate_coverage(())

        held = publication.publish_novel_issue(
            db,
            issue_id="issue-1",
            initial_coverage=publication.fold_duplicate_coverage(()),
            final_search=change,
            profile_patterns=(),
            caller_actor="agent:test",
            caller_reference="request:test",
        )
        assert held.reason_code == "dispatch_state_changed", column
    assert _post_calls(fake_gh) == []


def test_part_of_an_error_code_does_not_qualify_an_issue(tmp_path: Path, fake_gh: Path) -> None:
    db = _publication_db(tmp_path)
    _existing(fake_gh, {"title": "Missing documentation"})

    assert _link_issue(db).reason_code == "issue_does_not_match"
    assert _rows(db, "SELECT 1 FROM issue_links") == []


@pytest.mark.parametrize("field", ["valid_from", "valid_until"])
@pytest.mark.parametrize("value", [False, 0, ""])
def test_invalid_policy_validity_is_never_treated_as_unlimited(
    tmp_path: Path, field: str, value: object
) -> None:
    db = _publication_db(tmp_path)
    with pytest.raises(authority.AuthorityError):
        _record_revision(db, "policy-invalid", **{field: value})


@pytest.mark.parametrize(
    ("content", "code"),
    [("[" * 60000, "invalid_policy_json"), (" " * 70000, "policy_input_too_large")],
)
def test_policy_input_is_bounded(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], content: str, code: str
) -> None:
    source = tmp_path / "policy.json"
    source.write_text(content, encoding="utf-8")

    status = main(["record-policy", "--input", str(source), "--db", str(tmp_path / "db")])

    assert status == ExitCode.VALIDATION
    assert json.loads(capsys.readouterr().err)["code"] == code


def test_policy_file_is_not_read_past_its_limit(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    status = main(["record-policy", "--input", "/dev/zero", "--db", str(tmp_path / "db")])

    assert status == ExitCode.VALIDATION
    assert "policy_input" in capsys.readouterr().err


def _fresh_grant(db: Path, reference: str) -> None:
    now = datetime.now(UTC)
    authority.register_task_grant(
        db,
        issue_id="issue-1",
        repository=REPOSITORY,
        action="immediate_remediation",
        issuer="operator:pytest",
        task_ref=reference,
        policy_revision=current_policy_revision(db, "issue-1"),
        issued_at=(now - timedelta(minutes=1)).isoformat(),
        expires_at=(now + timedelta(hours=1)).isoformat(),
    )


def test_policy_change_cancels_the_issue_grant(tmp_path: Path, fake_gh: Path) -> None:
    db = _filing_db(tmp_path)
    [(grant_id,)] = _rows(db, "SELECT grant_id FROM task_grants")
    contacts = len(_calls(fake_gh))

    _record_revision(db, "policy-filing-r1")
    replayed = authority.resolve_authority(db, issue_id="issue-1", immediate_remediation=True)
    assert replayed.status == "authorized"

    _record_revision(db, "policy-looser", regrant=False, attribution_exempt=True)

    resolved = authority.resolve_authority(db, issue_id="issue-1", immediate_remediation=True)
    assert (resolved.status, resolved.reason_code) == ("blocked", "task_grant_policy_changed")
    assert authority.inspect_task_grant(db, grant_id=str(grant_id)).status == "revoked"
    assert _rows(db, "SELECT event, reason_code FROM task_grant_events ORDER BY generation") == [
        ("issued", None),
        ("revoked", "policy_changed"),
    ]
    held = publication.ensure_issue(db, issue_id="issue-1", profile_patterns=())
    assert (held.remediation_authorized, held.reason_code) == (False, "task_grant_policy_changed")
    assert len(_calls(fake_gh)) == contacts

    _fresh_grant(db, "after-policy-change")
    again = authority.resolve_authority(db, issue_id="issue-1", immediate_remediation=True)
    assert again.status == "authorized"


def _pin(db: Path, patterns: tuple[str, ...] | None) -> None:
    serial = len(_rows(db, "SELECT 1 FROM repository_policies"))
    _record_revision(
        db,
        f"policy-pinned-{serial}",
        screening_digest=None if patterns is None else pii.patterns_digest(patterns),
    )
    verified = publication.investigate_novel_issue(
        db, issue_id="issue-1", verifier=_trusted_verifier(), reproduce=_reproduction
    )
    assert verified.status == "verified"


@pytest.mark.parametrize(
    ("pinned", "supplied", "reason"),
    [
        (None, (), "screening_patterns_unpinned"),
        (("never-present-a",), (), "screening_patterns_mismatch"),
        ((), ("never-present-a",), "screening_patterns_mismatch"),
        (("never-present-a", "never-present-b"), ("never-present-b", "never-present-a"), None),
    ],
)
def test_new_post_uses_the_screening_patterns_the_policy_pins(
    tmp_path: Path,
    fake_gh: Path,
    pinned: tuple[str, ...] | None,
    supplied: tuple[str, ...],
    reason: str | None,
) -> None:
    db = _filing_db(tmp_path)
    _pin(db, pinned)

    result = publication.ensure_issue(db, issue_id="issue-1", profile_patterns=supplied)

    if reason is None:
        assert (result.outcome, result.remediation_authorized) == ("created", True)
        assert len(_post_calls(fake_gh)) == 1
    else:
        assert (result.reason_code, result.remediation_authorized) == (reason, False)
        assert _rows(db, "SELECT 1 FROM publication_actions") == []
        assert _post_calls(fake_gh) == []


def test_prepared_post_is_not_sent_under_other_screening_patterns(
    tmp_path: Path, fake_gh: Path
) -> None:
    db = _filing_db(tmp_path)
    _pin(db, ("never-present-a",))
    prepared = _publish(db, fake_gh, patterns=("never-present-a",), fault="after_prepare")
    assert prepared.reason_code == "prepared_for_resume"

    swapped = _publish(db, fake_gh, patterns=())

    assert (swapped.reason_code, swapped.remediation_authorized) == (
        "screening_patterns_mismatch",
        False,
    )
    assert _post_calls(fake_gh) == []
    assert _rows(db, "SELECT state FROM publication_actions") == [("prepared",)]
    assert _publish(db, fake_gh, patterns=("never-present-a",)).outcome == "created"


def test_record_policy_command_pins_the_profile_patterns(
    tmp_path: Path,
    valid_profile_dict: dict[str, object],
    write_profile: Callable[[object], Path],
    capsys: pytest.CaptureFixture[str],
) -> None:
    db = _publication_db(tmp_path)
    valid_profile_dict["pii_patterns"] = ["never-present-a"]
    profile = write_profile(valid_profile_dict)
    document = {
        "schema_version": 1,
        "issue_id": "issue-1",
        "repository": REPOSITORY,
        "ownership": "personal",
        "permissions": {"filing": True, "commenting": False, "remediation": True},
        "destination": REPOSITORY,
        "rule_source": "https://example.invalid/contributing",
        "rule_revision": "policy-from-command",
        "template_required": False,
        "attribution": {
            "section": "Attribution:",
            "fields": {"Introduced by": "example-author"},
            "exempt": False,
        },
    }
    source = tmp_path / "policy.json"
    source.write_text(json.dumps(document), encoding="utf-8")
    command = ["record-policy", "--input", str(source), "--db", str(db)]

    assert main(["--config", str(profile), *command]) == ExitCode.OK
    capsys.readouterr()

    assert authority.resolve_authority(
        db, issue_id="issue-1", immediate_remediation=True
    ).screening_digest == pii.patterns_digest(("never-present-a",))
    source.write_text(
        json.dumps({**document, "rule_revision": "policy-unpinned"}), encoding="utf-8"
    )
    assert main(command) == ExitCode.OK
    assert (
        authority.resolve_authority(
            db, issue_id="issue-1", immediate_remediation=True
        ).screening_digest
        is None
    )


def _dismiss(db: Path, number: int) -> authority.MatchDismissal:
    return authority.dismiss_duplicate_match(
        db,
        issue_id="issue-1",
        repository=REPOSITORY,
        number=number,
        actor="operator:pytest",
        reason="different-failure",
    )


def test_dismissed_match_no_longer_holds_the_post(tmp_path: Path, fake_gh: Path) -> None:
    db = _filing_db(tmp_path)
    _existing(fake_gh)
    held = publication.ensure_issue(db, issue_id="issue-1", profile_patterns=())
    assert (held.reason_code, held.number) == ("confirmed_open_issue", 55)

    dismissed = _dismiss(db, 55)

    assert (dismissed.number, dismissed.dismissed_by) == (55, "operator:pytest")
    assert _dismiss(db, 55) == dismissed
    with pytest.raises(authority.AuthorityError, match="dismissal_conflict"):
        authority.dismiss_duplicate_match(
            db,
            issue_id="issue-1",
            repository=REPOSITORY,
            number=55,
            actor="operator:other",
            reason="different-failure",
        )
    _seed(
        fake_gh,
        [
            {**_issue(55, title="Build fails with E_MISSING"), "body": ATTRIBUTED},
            {**_issue(56, title="E_MISSING again"), "body": ATTRIBUTED},
        ],
    )
    other = publication.ensure_issue(db, issue_id="issue-1", profile_patterns=())
    assert (other.reason_code, other.number) == ("confirmed_open_issue", 56)
    assert _post_calls(fake_gh) == []

    _dismiss(db, 56)
    posted = publication.ensure_issue(db, issue_id="issue-1", profile_patterns=())
    assert (posted.outcome, posted.remediation_authorized) == ("created", True)
    assert len(_post_calls(fake_gh)) == 1


def test_dismissal_also_applies_to_the_final_duplicate_check(tmp_path: Path, fake_gh: Path) -> None:
    db = _filing_db(tmp_path)
    assert _publish(db, fake_gh, fault="after_prepare").reason_code == "prepared_for_resume"
    _existing(fake_gh)
    _dismiss(db, 55)

    posted = publication.ensure_issue(
        db,
        issue_id="issue-1",
        profile_patterns=(),
        caller_actor="agent:test",
        caller_reference="request:test",
    )

    assert (posted.outcome, posted.remediation_authorized) == ("created", True)
    assert len(_post_calls(fake_gh)) == 1


@pytest.mark.parametrize(
    ("changes", "reason"),
    [
        ({"number": 0}, "invalid_value"),
        ({"number": True}, "invalid_value"),
        ({"repository": "example-org/another"}, "destination_mismatch"),
        ({"issue_id": "issue-unknown"}, "destination_required"),
        ({"actor": ""}, "invalid_value"),
    ],
)
def test_dismissal_is_validated(tmp_path: Path, changes: dict[str, Any], reason: str) -> None:
    db = _publication_db(tmp_path)
    request: dict[str, Any] = {
        "issue_id": "issue-1",
        "repository": REPOSITORY,
        "number": 55,
        "actor": "operator:pytest",
        "reason": "different-failure",
    }
    with pytest.raises(authority.AuthorityError, match=reason):
        authority.dismiss_duplicate_match(db, **{**request, **changes})
    assert _rows(db, "SELECT 1 FROM duplicate_dismissals") == []


def test_dismissal_is_not_an_agent_command(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit):
        main(["dismiss-match", "issue-1"])
    assert "invalid choice" in capsys.readouterr().err


def test_dismissal_stays_with_its_own_local_issue(tmp_path: Path, fake_gh: Path) -> None:
    db = _filing_db(tmp_path)
    _existing(fake_gh)
    _execute(
        db,
        """
        INSERT INTO issues (
            issue_id, target_name, operation, diagnostic_component, diagnostic_condition,
            created_at
        ) VALUES ('issue-2', 'other-lib', 'build', 'resolver', 'missing', '2026-12-25T00:00:00Z')
        """,
    )
    _execute(
        db,
        "INSERT INTO duplicate_dismissals VALUES ('issue-2', ?, 55, 'operator:pytest', 'x', 'now')",
        (REPOSITORY,),
    )

    held = publication.ensure_issue(db, issue_id="issue-1", profile_patterns=())

    assert (held.reason_code, held.number) == ("confirmed_open_issue", 55)
    assert _post_calls(fake_gh) == []


def test_dismissed_issue_cannot_be_linked(tmp_path: Path, fake_gh: Path) -> None:
    db = _publication_db(tmp_path)
    _existing(fake_gh)
    _dismiss(db, 55)
    contacts = len(_calls(fake_gh))

    refused = _link_issue(db)

    assert (refused.disposition, refused.reason_code) == ("blocked", "match_dismissed")
    assert refused.remediation_authorized is False
    padded = publication.link_issue(db, issue_id=" issue-1 ", number=55)
    assert padded.reason_code == "match_dismissed"
    assert _rows(db, "SELECT 1 FROM issue_links") == []
    assert len(_calls(fake_gh)) == contacts


def test_issue_dismissed_during_the_link_read_is_not_linked(
    tmp_path: Path, fake_gh: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    db = _publication_db(tmp_path)
    _existing(fake_gh)

    def read_then_dismiss(repo: str, number: int) -> github.Issue:
        issue = github.read_issue(repo, number)
        _dismiss(db, 55)
        return issue

    monkeypatch.setattr(publication, "read_issue", read_then_dismiss)

    refused = _link_issue(db)

    assert (refused.reason_code, refused.remediation_authorized) == ("match_dismissed", False)
    assert _rows(db, "SELECT 1 FROM issue_links") == []
    assert _rows(db, "SELECT 1 FROM publication_actions") == []


def test_linked_issue_cannot_be_dismissed(tmp_path: Path, fake_gh: Path) -> None:
    db = _publication_db(tmp_path)
    _existing(fake_gh)
    assert _link_issue(db).outcome == "reused"

    with pytest.raises(authority.AuthorityError, match="issue_already_linked"):
        _dismiss(db, 55)

    assert _rows(db, "SELECT 1 FROM duplicate_dismissals") == []
    assert _link_issue(db).remediation_authorized is True


def _register(
    db: Path, reference: str, revision: str, now: datetime | None = None
) -> authority.AuthorityResult:
    now = now or datetime.now(UTC)
    return authority.register_task_grant(
        db,
        issue_id="issue-1",
        repository=REPOSITORY,
        action="immediate_remediation",
        issuer="operator:pytest",
        task_ref=reference,
        policy_revision=revision,
        issued_at=(now - timedelta(minutes=1)).isoformat(),
        expires_at=(now + timedelta(hours=1)).isoformat(),
    )


def test_grant_is_issued_only_under_the_policy_the_operator_reviewed(tmp_path: Path) -> None:
    db = _publication_db(tmp_path)
    _revoke(db)
    _record_revision(db, "policy-looser", regrant=False, attribution_exempt=True)

    with pytest.raises(authority.AuthorityError, match="policy_revision_mismatch"):
        _register(db, "reviewed-the-old-policy", "policy-filing-r1")

    assert len(_rows(db, "SELECT 1 FROM task_grants")) == 1
    resolved = authority.resolve_authority(db, issue_id="issue-1", immediate_remediation=True)
    assert resolved.status == "blocked"
    now = datetime.now(UTC)
    granted = _register(db, "reviewed-the-new-policy", "policy-looser", now)
    assert granted.policy_revision == "policy-looser"
    assert _register(db, "reviewed-the-new-policy", "policy-looser", now) == granted
    with pytest.raises(authority.AuthorityError, match="task_reference_conflict"):
        _register(db, "reviewed-the-new-policy", "policy-filing-r1", now)


@pytest.mark.parametrize(
    "legacy",
    [
        "DELETE FROM task_grant_policies",
        "UPDATE task_grant_policies SET policy_revision='policy-another'",
    ],
)
def test_grant_without_its_issuing_policy_authorizes_nothing(
    tmp_path: Path, fake_gh: Path, legacy: str
) -> None:
    db = _filing_db(tmp_path)
    contacts = len(_calls(fake_gh))
    _execute(db, legacy)

    resolved = authority.resolve_authority(db, issue_id="issue-1", immediate_remediation=True)
    held = publication.ensure_issue(db, issue_id="issue-1", profile_patterns=())

    assert (resolved.status, resolved.reason_code) == ("blocked", "task_grant_policy_changed")
    assert (held.remediation_authorized, held.reason_code) == (False, "task_grant_policy_changed")
    assert len(_calls(fake_gh)) == contacts


def test_issue_being_created_cannot_be_dismissed_before_it_is_reconciled(
    tmp_path: Path, fake_gh: Path
) -> None:
    db = _filing_db(tmp_path)
    _settings(fake_gh, reply="lost")
    assert _publish(db, fake_gh).reason_code == "pending_reconciliation"
    assert len(_post_calls(fake_gh)) == 1

    with pytest.raises(authority.AuthorityError, match="pending_reconciliation"):
        _dismiss(db, 101)

    assert _rows(db, "SELECT 1 FROM duplicate_dismissals") == []
    _settings(fake_gh)
    recovered = _publish(db, fake_gh)
    assert (recovered.outcome, recovered.number) == ("reconciled", 101)
    with pytest.raises(authority.AuthorityError, match="issue_already_linked"):
        _dismiss(db, 101)
    assert len(_post_calls(fake_gh)) == 1


def test_store_from_before_grant_binding_is_upgraded_and_its_grant_stops(
    tmp_path: Path, fake_gh: Path
) -> None:
    db = _filing_db(tmp_path)
    contacts = len(_calls(fake_gh))
    [(grant_id,)] = _rows(db, "SELECT grant_id FROM task_grants")
    for table in ("task_grant_policies", "duplicate_dismissals", "repository_policy_screening"):
        _execute(db, f"DROP TABLE {table}")

    open_readonly_intake_db(db).close()
    assert authority.inspect_task_grant(db, grant_id=str(grant_id)).grant_id == grant_id
    resolved = authority.resolve_authority(db, issue_id="issue-1", immediate_remediation=True)

    assert (resolved.status, resolved.reason_code) == ("blocked", "task_grant_policy_changed")
    assert _rows(db, "SELECT 1 FROM task_grant_policies") == []
    assert _rows(db, "SELECT 1 FROM repository_policy_screening") == []
    assert _rows(db, "SELECT grant_id FROM task_grants") == [(grant_id,)]
    held = publication.ensure_issue(db, issue_id="issue-1", profile_patterns=())
    assert held.remediation_authorized is False
    assert len(_calls(fake_gh)) == contacts
