"""Deterministic intake matching, applicability, and receipt controls."""

import hashlib
import json
import sqlite3
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import cast

import pytest

from incedental.decisions import read_decision_input, record_decision
from incedental.intake import run_log
from incedental.intake_db import initialize_schema, open_intake_db, write_transaction
from incedental.intake_store import IntakeReceipt


@pytest.fixture(autouse=True)
def _disable_unrelated_git_discovery(monkeypatch: pytest.MonkeyPatch) -> None:
    """Keep matching controls local and remove Git process latency as a test variable."""
    monkeypatch.setenv("PATH", "")


def _payload(
    key: str,
    *,
    target: str = "example-lib",
    ecosystem: str = "python",
    operation: str | None = "install",
    component: str | None = "registry",
    condition: str | None = "request timed out",
    code: str | None = "E_TIMEOUT",
    version: str | None = "1.0.0",
    revision: str | None = None,
    issue_ref: tuple[str, int] | None = None,
) -> dict[str, object]:
    payload: dict[str, object] = {
        "submission_key": key,
        "target": {"name": target, "ecosystem": ecosystem},
        "title": "Dependency operation timed out",
        "observed_behavior": "private failure detail",
        "publishable_text": "The dependency operation timed out",
    }
    if operation is not None:
        payload["operation"] = operation
    diagnostic = {
        name: value
        for name, value in {
            "component": component,
            "condition": condition,
            "code": code,
            "text": "private stack and path detail",
        }.items()
        if value is not None
    }
    if diagnostic:
        payload["diagnostic"] = diagnostic
    if version is not None:
        payload["dependency_version"] = version
    if revision is not None:
        payload["dependency_revision"] = revision
    if issue_ref is not None:
        payload["issue_ref"] = {"repository": issue_ref[0], "number": issue_ref[1]}
    return payload


def _submit(
    tmp_path: Path,
    db: Path,
    payload: Mapping[str, object],
    *,
    patterns: Sequence[str] = (),
) -> tuple[int, dict[str, object] | None, bytes, bytes]:
    input_path = tmp_path / f"{payload['submission_key']}.json"
    input_path.write_text(json.dumps(payload), encoding="utf-8")
    code, stdout, stderr = run_log(
        input_path=str(input_path),
        db_path=db,
        profile_patterns=patterns,
        cwd=tmp_path,
    )
    receipt = cast(dict[str, object], json.loads(stdout)) if stdout else None
    return code, receipt, stdout, stderr


def _seed_issue(
    db: Path,
    issue_id: str,
    *,
    target: str = "example-lib",
    ecosystem: str = "python",
    operation: str = "install",
    component: str = "registry",
    condition: str = "request timed out",
    code: str | None = "E_TIMEOUT",
    version: str | None = "1.0.0",
    revision: str | None = None,
    link: tuple[str, int] | None = None,
    applicability: Sequence[tuple[str, str | None, str | None, bool]] = (),
    guidance: Sequence[tuple[str, str, str]] = (),
) -> None:
    connection = open_intake_db(db)
    try:
        with write_transaction(connection):
            initialize_schema(connection)
            connection.execute(
                "INSERT INTO issues VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    issue_id,
                    target,
                    ecosystem,
                    operation,
                    component,
                    condition,
                    code,
                    version,
                    revision,
                    "2026-01-01T00:00:00Z",
                ),
            )
            if link is not None:
                connection.execute(
                    "INSERT INTO issue_links (issue_id, repository, issue_number) VALUES (?, ?, ?)",
                    (issue_id, *link),
                )
            for applicability_id, covered_version, covered_revision, independent in applicability:
                connection.execute(
                    "INSERT INTO issue_applicability VALUES (?, ?, ?, ?, ?, ?)",
                    (
                        applicability_id,
                        issue_id,
                        covered_version,
                        covered_revision,
                        int(independent),
                        f"evidence for {applicability_id}",
                    ),
                )
            for applicability_id, disposition, text in guidance:
                connection.execute(
                    "INSERT INTO issue_guidance VALUES (?, ?, ?, ?)",
                    (issue_id, disposition, text, applicability_id),
                )
    finally:
        connection.close()


def _candidate_ids(receipt: Mapping[str, object]) -> list[str]:
    candidates = receipt["candidates"]
    assert isinstance(candidates, list)
    return [str(cast(dict[str, object], candidate)["issue_id"]) for candidate in candidates]


def _record_policy(
    db: Path,
    issue_id: str,
    *,
    comment: int = 700,
    disposition: str = "intended_behavior",
    rationale: str = "The maintainer confirmed this exact failure is intentional.",
    guidance: str | None = "Keep the stable registry mirror enabled.",
    applicability_ids: Sequence[str] = (),
    fixed_version: str | None = None,
) -> str:
    payload: dict[str, object] = {
        "issue_id": issue_id,
        "source_ref": f"https://github.com/example/lib/issues/17#issuecomment-{comment}",
        "decision_date": "2026-12-14",
        "disposition": disposition,
        "rationale": rationale,
        "attribution": "maintainer_statement",
        "maintainer_attested": True,
        "use_issue_coordinates": not applicability_ids,
    }
    if applicability_ids:
        payload["applicability_ids"] = list(applicability_ids)
    if guidance is not None:
        payload["guidance"] = (
            {"text": guidance, "applicability_id": applicability_ids[0]}
            if applicability_ids
            else {"text": guidance, "use_issue_coordinates": True}
        )
    if disposition == "fixed":
        payload["fixed_version"] = fixed_version or "2.0.0"
        payload["fixed_source"] = "https://github.com/example/lib/releases/tag/v2.0.0"
    value = read_decision_input(json.dumps(payload).encode())
    return record_decision(value, db).decision_id


def test_equivalent_recurrence_returns_sourced_suppression_snapshot(tmp_path: Path) -> None:
    db = tmp_path / "suppression" / "intake.sqlite3"
    _seed_issue(db, "issue-suppressed")
    decision_id = _record_policy(db, "issue-suppressed")

    code, receipt, _, stderr = _submit(tmp_path, db, _payload("equivalent-recurrence"))

    assert code == 0 and stderr == b""
    assert receipt is not None
    assert receipt["schema_version"] == 2
    assert receipt["status"] == "recurrence"
    assert receipt["issue_id"] == "issue-suppressed"
    assert "guidance" not in receipt
    assert receipt["policy_snapshot"] == {
        "issue_id": "issue-suppressed",
        "decision_id": decision_id,
        "disposition": "intended_behavior",
        "suppress": True,
        "rationale": "The maintainer confirmed this exact failure is intentional.",
        "decision_date": "2026-12-14",
        "source_ref": "https://github.com/example/lib/issues/17#issuecomment-700",
        "next_action": "reuse_prior_decision",
        "workaround": "Keep the stable registry mirror enabled.",
    }


def test_material_change_stays_pending_with_prior_reason(tmp_path: Path) -> None:
    db = tmp_path / "material" / "intake.sqlite3"
    _seed_issue(db, "issue-prior")
    decision_id = _record_policy(db, "issue-prior", guidance=None)

    changed = _payload("changed-code", code="E_DIFFERENT")
    code, receipt, _, stderr = _submit(tmp_path, db, changed)

    assert code == 0 and stderr == b""
    assert receipt is not None
    assert receipt["schema_version"] == 2
    assert receipt["status"] == "pending"
    assert receipt["pending_reason"] == "material_change"
    assert receipt["next_action"] == "reconcile_observation"
    assert _candidate_ids(receipt) == ["issue-prior"]
    prior = cast(dict[str, object], receipt["prior_decision"])
    assert prior["issue_id"] == "issue-prior"
    assert prior["decision_id"] == decision_id
    assert prior["rationale"] == "The maintainer confirmed this exact failure is intentional."
    assert prior["change_codes"] == ["technical_failure_changed"]
    assert prior["missing_evidence"] == ["confirm_issue_identity"]
    assert "policy_snapshot" not in receipt
    assert "guidance" not in receipt
    assert "workaround" not in json.dumps(receipt)


def test_original_receipt_replay_is_byte_exact_after_new_decision(tmp_path: Path) -> None:
    db = tmp_path / "immutable" / "intake.sqlite3"
    _seed_issue(db, "issue-immutable")
    _record_policy(db, "issue-immutable", guidance=None)
    payload = _payload("immutable-recurrence")
    _, accepted, original, _ = _submit(tmp_path, db, payload)
    assert accepted is not None and accepted["schema_version"] == 2
    original_hash = hashlib.sha256(original).hexdigest()

    _record_policy(
        db,
        "issue-immutable",
        comment=701,
        disposition="fixed",
        rationale="A later maintainer reported a fixed release.",
        guidance=None,
    )
    _, replay, replayed, _ = _submit(tmp_path, db, payload)

    assert replay == accepted
    assert replayed == original
    assert hashlib.sha256(replayed).hexdigest() == original_hash


def test_receipt_schema_one_and_two_are_both_supported(tmp_path: Path) -> None:
    plain_db = tmp_path / "plain" / "intake.sqlite3"
    _, plain, plain_bytes, _ = _submit(tmp_path, plain_db, _payload("plain-created"))
    assert plain is not None and plain["schema_version"] == 1

    policy_db = tmp_path / "policy" / "intake.sqlite3"
    _seed_issue(policy_db, "issue-policy")
    _record_policy(policy_db, "issue-policy", guidance=None)
    _, policy, policy_bytes, _ = _submit(tmp_path, policy_db, _payload("policy-recurrence"))
    assert policy is not None and policy["schema_version"] == 2

    parsed_plain = IntakeReceipt.from_bytes(plain_bytes)
    parsed_policy = IntakeReceipt.from_bytes(policy_bytes)
    assert parsed_plain.to_bytes() == plain_bytes
    assert parsed_policy.to_bytes() == policy_bytes


def test_material_change_precedes_identity_outcome(tmp_path: Path) -> None:
    db = tmp_path / "precedence" / "intake.sqlite3"
    _seed_issue(db, "issue-prior", link=("example/lib", 17))
    _record_policy(db, "issue-prior", guidance=None)

    _, explicit, _, _ = _submit(
        tmp_path,
        db,
        _payload(
            "explicit-change",
            code="E_CHANGED",
            issue_ref=("example/lib", 17),
        ),
    )
    _, corroborated, _, _ = _submit(tmp_path, db, _payload("corroborated-change", code="E_CHANGED"))
    _, uncovered, _, _ = _submit(tmp_path, db, _payload("uncovered-change", version="9.0.0"))
    _, distinct, _, _ = _submit(
        tmp_path,
        db,
        _payload(
            "distinct-new",
            operation="publish",
            component="release",
            condition="upload rejected",
            code="E_PUBLISH",
        ),
    )

    for pending in (explicit, corroborated, uncovered):
        assert pending is not None
        assert pending["status"] == "pending"
        assert pending["pending_reason"] == "material_change"
        assert _candidate_ids(pending) == ["issue-prior"]
    assert distinct is not None and distinct["status"] == "created"
    assert distinct["issue_id"] != "issue-prior"

    no_reference = _payload(
        "explicit-control",
        code="E_CHANGED",
        issue_ref=("example/lib", 17),
    )
    no_reference.pop("issue_ref")
    no_reference["operation"] = "publish"
    _, control, _, _ = _submit(tmp_path, db, no_reference)
    assert control is not None and control["status"] == "created"


def test_policy_receipt_screening_and_replay(tmp_path: Path) -> None:
    db = tmp_path / "screening" / "intake.sqlite3"
    guidance_marker = "OPTIONAL-GUIDANCE-MARKER"
    rationale_marker = "REQUIRED-RATIONALE-MARKER"
    _seed_issue(db, "issue-screened")
    _record_policy(
        db,
        "issue-screened",
        rationale=f"The prior reason includes {rationale_marker}.",
        guidance=f"Use {guidance_marker} only for this scope.",
    )

    optional_code, optional, _, _ = _submit(
        tmp_path,
        db,
        _payload("optional-screen"),
        patterns=(guidance_marker,),
    )
    assert optional_code == 0 and optional is not None
    optional_policy = cast(dict[str, object], optional["policy_snapshot"])
    assert optional_policy["suppress"] is True
    assert "workaround" not in optional_policy

    required_code, redacted, _, _ = _submit(
        tmp_path,
        db,
        _payload("required-screen"),
        patterns=(rationale_marker,),
    )
    assert required_code == 0 and redacted is not None
    redacted_policy = cast(dict[str, object], redacted["policy_snapshot"])
    assert redacted_policy == {
        "issue_id": "issue-screened",
        "suppress": False,
        "next_action": "review_prior_decision",
        "policy_redacted": True,
    }

    payload = _payload("accepted-before-strict")
    _, accepted, original, _ = _submit(tmp_path, db, payload)
    with sqlite3.connect(db) as connection:
        count_before = connection.execute("SELECT count(*) FROM observations").fetchone()
    blocked_code, blocked, blocked_stdout, blocked_stderr = _submit(
        tmp_path, db, payload, patterns=(rationale_marker,)
    )
    assert blocked_code == 2 and blocked is None and blocked_stdout == b""
    assert json.loads(blocked_stderr) == {
        "code": "receipt_screening_failed",
        "field": "receipt",
    }
    with sqlite3.connect(db) as connection:
        assert connection.execute("SELECT count(*) FROM observations").fetchone() == count_before
    _, replay, replayed, _ = _submit(tmp_path, db, payload)
    assert replay == accepted and replayed == original


def test_pending_reconciliation_survives_policy_and_redaction(tmp_path: Path) -> None:
    plain_db = tmp_path / "plain-pending" / "intake.sqlite3"
    _, plain, _, _ = _submit(
        tmp_path,
        plain_db,
        _payload("plain-pending", operation=None),
    )
    assert plain is not None and plain["schema_version"] == 1

    policy_db = tmp_path / "policy-pending" / "intake.sqlite3"
    marker = "PRIOR-PRIVATE-MARKER"
    _seed_issue(policy_db, "issue-prior")
    _record_policy(
        policy_db,
        "issue-prior",
        rationale=f"Prior rationale {marker}",
        guidance=None,
    )
    _, reassessment, _, _ = _submit(
        tmp_path,
        policy_db,
        _payload("reassessment", code="E_CHANGED"),
    )
    _, redacted, _, _ = _submit(
        tmp_path,
        policy_db,
        _payload("redacted-reassessment", code="E_CHANGED"),
        patterns=(marker,),
    )

    for pending in (plain, reassessment, redacted):
        assert pending is not None
        assert pending["status"] == "pending"
        assert pending["next_action"] == "reconcile_observation"
        rendered = json.dumps(pending)
        assert "guidance" not in rendered
        assert "workaround" not in rendered
        assert "reuse_prior_decision" not in rendered
    redacted_prior = cast(dict[str, object], cast(dict[str, object], redacted)["prior_decision"])
    assert redacted_prior["policy_redacted"] is True
    assert marker not in json.dumps(redacted)


def test_recurrence_after_revocation_preserves_original_receipt(tmp_path: Path) -> None:
    db = tmp_path / "revoked-policy" / "intake.sqlite3"
    _seed_issue(
        db,
        "issue-revoked-policy",
        applicability=(("scope-shared", "1.0.0", None, False),),
    )
    _record_policy(
        db,
        "issue-revoked-policy",
        applicability_ids=("scope-shared",),
    )
    original_payload = _payload("before-policy-revoke")
    _, original, original_bytes, _ = _submit(tmp_path, db, original_payload)
    assert original is not None and original["schema_version"] == 2

    with sqlite3.connect(db) as connection:
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute("DELETE FROM issue_applicability WHERE id='scope-shared'")
        connection.commit()

    _, fresh, _, _ = _submit(tmp_path, db, _payload("after-policy-revoke"))
    assert fresh is not None and fresh["status"] == "recurrence"
    assert "policy_snapshot" not in fresh
    assert "guidance" not in fresh
    _, replay, replay_bytes, _ = _submit(tmp_path, db, original_payload)
    assert replay == original and replay_bytes == original_bytes


def test_linked_reference_accepts_code_when_no_code_is_stored(tmp_path: Path) -> None:
    db = tmp_path / "linked-without-code" / "intake.sqlite3"
    _seed_issue(db, "issue-linked", code=None, link=("example/lib", 17))
    payload = _payload(
        "linked-reference",
        operation=None,
        component=None,
        condition=None,
        code="E_TIMEOUT",
        issue_ref=("example/lib", 17),
    )

    code, receipt, _, stderr = _submit(tmp_path, db, payload)

    assert code == 0 and stderr == b""
    assert receipt is not None and receipt["status"] == "recurrence"
    assert receipt["issue_id"] == "issue-linked"


def test_unique_linked_reference_with_covered_coordinates_recurs(tmp_path: Path) -> None:
    db = tmp_path / "linked" / "intake.sqlite3"
    _seed_issue(
        db,
        "issue-linked",
        link=("example/lib", 17),
        applicability=(("app-v1", "1.0.0", None, False),),
        guidance=(("app-v1", "workaround", "Use the stable registry mirror"),),
    )
    payload = _payload(
        "linked-reference",
        operation=None,
        component=None,
        condition=None,
        code=None,
        issue_ref=("https://github.com/example/lib.git", 17),
    )

    code, receipt, _, stderr = _submit(tmp_path, db, payload)

    assert code == 0, stderr.decode()
    assert receipt is not None
    assert receipt["status"] == "recurrence"
    assert receipt["issue_id"] == "issue-linked"
    assert receipt["guidance"] == {
        "disposition": "workaround",
        "text": "Use the stable registry mirror",
    }


@pytest.mark.parametrize(
    ("target", "operation", "component", "condition", "code"),
    [
        ("other-lib", None, None, None, "E_TIMEOUT"),
        ("example-lib", "publish", None, None, "E_TIMEOUT"),
        ("example-lib", None, None, None, "E_OTHER"),
    ],
    ids=("target-only", "operation-only", "code-only"),
)
def test_linked_reference_rejects_each_supplied_identity_conflict(
    tmp_path: Path,
    target: str,
    operation: str | None,
    component: str | None,
    condition: str | None,
    code: str,
) -> None:
    db = tmp_path / "reference-identity" / "intake.sqlite3"
    _seed_issue(db, "issue-linked", link=("example/lib", 17))
    payload = _payload(
        f"reference-{target}-{operation}-{code}",
        target=target,
        operation=operation,
        component=component,
        condition=condition,
        code=code,
        issue_ref=("example/lib", 17),
    )

    _, receipt, _, _ = _submit(tmp_path, db, payload)

    assert receipt is not None
    assert receipt["status"] == "pending"
    assert receipt["pending_reason"] == "unresolved_reference"
    assert _candidate_ids(receipt) == ["issue-linked"]


def test_reference_unknown_nonunique_and_conflicting_fingerprint_stay_pending(
    tmp_path: Path,
) -> None:
    db = tmp_path / "references" / "intake.sqlite3"
    _seed_issue(db, "issue-a", link=("example/lib", 17))
    _seed_issue(db, "issue-a-copy", link=("example/lib", 17))
    _seed_issue(
        db,
        "issue-b",
        component="postinstall",
        condition="hook timed out",
        version="2.0.0",
    )

    _, unknown, _, _ = _submit(
        tmp_path,
        db,
        _payload("unknown-ref", issue_ref=("example/lib", 404)),
    )
    assert unknown is not None
    assert unknown["status"] == "pending"
    assert unknown["pending_reason"] == "unresolved_reference"
    assert _candidate_ids(unknown) == ["issue-a", "issue-a-copy"]

    _, nonunique, _, _ = _submit(
        tmp_path,
        db,
        _payload("nonunique-ref", issue_ref=("example/lib", 17)),
    )
    assert nonunique is not None
    assert nonunique["status"] == "pending"
    assert _candidate_ids(nonunique) == ["issue-a", "issue-a-copy"]

    conflict_payload = _payload(
        "reference-conflict",
        component="postinstall",
        condition="hook timed out",
        version="3.0.0",
        issue_ref=("example/lib", 17),
    )
    _, conflict, conflict_bytes, _ = _submit(tmp_path, db, conflict_payload)
    assert conflict is not None
    assert conflict["status"] == "pending"
    assert set(_candidate_ids(conflict)) == {"issue-a", "issue-a-copy", "issue-b"}
    with sqlite3.connect(db) as connection:
        evidence = connection.execute(
            "SELECT issue_id, reason FROM match_candidates "
            "WHERE observation_id = ? ORDER BY issue_id",
            (conflict["observation_id"],),
        ).fetchall()
    assert {row[0] for row in evidence} == {"issue-a", "issue-a-copy", "issue-b"}
    _, replay, replay_bytes, _ = _submit(tmp_path, db, conflict_payload)
    assert replay == conflict
    assert replay_bytes == conflict_bytes


def test_reference_and_fingerprint_use_the_same_applicability_matrix(tmp_path: Path) -> None:
    db = tmp_path / "matrix" / "intake.sqlite3"
    _seed_issue(
        db,
        "issue-matrix",
        version="1.0.0",
        revision="rev-one",
        link=("example/lib", 22),
        applicability=(("app-v2", "2.0.0", "rev-two", False),),
    )

    for route in ("fingerprint", "reference"):
        reference = ("example/lib", 22) if route == "reference" else None
        _, same, _, _ = _submit(
            tmp_path,
            db,
            _payload(
                f"{route}-same",
                version="1.0.0",
                revision="rev-one",
                issue_ref=reference,
            ),
        )
        _, recorded, _, _ = _submit(
            tmp_path,
            db,
            _payload(
                f"{route}-recorded",
                version="2.0.0",
                revision="rev-two",
                issue_ref=reference,
            ),
        )
        _, uncovered, _, _ = _submit(
            tmp_path,
            db,
            _payload(
                f"{route}-uncovered",
                version="3.0.0",
                revision="rev-three",
                issue_ref=reference,
            ),
        )
        _, conflicting_revision, _, _ = _submit(
            tmp_path,
            db,
            _payload(
                f"{route}-conflict-revision",
                version="1.0.0",
                revision="other-revision",
                issue_ref=reference,
            ),
        )
        assert same is not None and same["status"] == "recurrence"
        assert recorded is not None and recorded["status"] == "recurrence"
        assert uncovered is not None and uncovered["status"] == "pending"
        assert conflicting_revision is not None and conflicting_revision["status"] == "pending"

    _, unknown, _, _ = _submit(
        tmp_path,
        db,
        _payload("unknown-coordinates", version=None, revision=None),
    )
    assert unknown is not None and unknown["status"] == "pending"
    with sqlite3.connect(db) as connection:
        connection.execute(
            "INSERT INTO issue_applicability VALUES (?, ?, NULL, NULL, 1, ?)",
            ("app-independent", "issue-matrix", "version-independent maintainer evidence"),
        )
    _, independent, _, _ = _submit(
        tmp_path,
        db,
        _payload("independent-coordinates", version=None, revision=None),
    )
    assert independent is not None and independent["status"] == "recurrence"


@pytest.mark.parametrize("route", ["fingerprint", "reference"])
def test_version_independence_does_not_cover_conflicting_revisions(
    tmp_path: Path, route: str
) -> None:
    db = tmp_path / f"independent-revision-{route}" / "intake.sqlite3"
    _seed_issue(
        db,
        "issue-independent",
        revision="rev-one",
        link=("example/lib", 23),
        applicability=(
            ("app-independent-rev-one", None, "rev-one", True),
            ("app-v9-rev-two", "9.0.0", "rev-two", False),
        ),
        guidance=(("app-independent-rev-one", "workaround", "Use revision one"),),
    )
    reference = ("example/lib", 23) if route == "reference" else None

    _, matching, _, _ = _submit(
        tmp_path,
        db,
        _payload(
            f"{route}-independent-matching-revision",
            version="99.0.0",
            revision="rev-one",
            issue_ref=reference,
        ),
    )
    _, conflicting, _, _ = _submit(
        tmp_path,
        db,
        _payload(
            f"{route}-independent-conflicting-revision",
            version="99.0.0",
            revision="rev-two",
            issue_ref=reference,
        ),
    )
    _, separately_covered, _, _ = _submit(
        tmp_path,
        db,
        _payload(
            f"{route}-explicitly-covered-revision",
            version="9.0.0",
            revision="rev-two",
            issue_ref=reference,
        ),
    )

    assert matching is not None and matching["status"] == "recurrence"
    assert matching["guidance"] == {
        "disposition": "workaround",
        "text": "Use revision one",
    }
    assert conflicting is not None and conflicting["status"] == "pending"
    assert "guidance" not in conflicting
    assert separately_covered is not None and separately_covered["status"] == "recurrence"
    assert "guidance" not in separately_covered


def test_strong_identity_is_specific_and_incomplete_wording_never_attaches(tmp_path: Path) -> None:
    db = tmp_path / "identity" / "intake.sqlite3"
    _, registry, _, _ = _submit(tmp_path, db, _payload("registry"))
    _, postinstall, _, _ = _submit(
        tmp_path,
        db,
        _payload("postinstall", component="postinstall", condition="hook timed out"),
    )
    _, different_operation, _, _ = _submit(
        tmp_path,
        db,
        _payload("different-operation", operation="publish"),
    )
    _, different_target, _, _ = _submit(
        tmp_path,
        db,
        _payload("different-target", target="other-lib"),
    )
    _, registry_repeat, _, _ = _submit(tmp_path, db, _payload("registry-repeat"))
    incomplete = _payload(
        "same-wording-incomplete",
        component=None,
        condition=None,
        code=None,
    )
    _, wording_only, _, _ = _submit(tmp_path, db, incomplete)

    assert registry is not None and registry["status"] == "created"
    assert postinstall is not None and postinstall["status"] == "created"
    assert different_operation is not None and different_operation["status"] == "created"
    assert different_target is not None and different_target["status"] == "created"
    assert registry_repeat is not None and registry_repeat["status"] == "recurrence"
    assert registry_repeat["issue_id"] == registry["issue_id"]
    assert wording_only is not None and wording_only["status"] == "pending"


def test_six_strong_matches_are_capped_in_receipt_but_preserved_locally(tmp_path: Path) -> None:
    db = tmp_path / "bounded" / "intake.sqlite3"
    issue_ids = [f"issue-{index}" for index in range(6)]
    for issue_id in reversed(issue_ids):
        _seed_issue(db, issue_id)

    _, pending, _, _ = _submit(tmp_path, db, _payload("six-matches"))

    assert pending is not None
    assert pending["status"] == "pending"
    assert _candidate_ids(pending) == issue_ids[:5]
    with sqlite3.connect(db) as connection:
        assert connection.execute(
            "SELECT count(*) FROM match_candidates WHERE observation_id = ?",
            (pending["observation_id"],),
        ).fetchone() == (6,)
        connection.execute(
            "DELETE FROM match_candidates WHERE observation_id = ?",
            (pending["observation_id"],),
        )
        connection.executemany(
            "DELETE FROM issues WHERE issue_id = ?",
            [(issue_id,) for issue_id in issue_ids[1:]],
        )
        connection.execute(
            "INSERT INTO issue_applicability VALUES (?, ?, ?, NULL, 0, ?)",
            ("app-only", issue_ids[0], "1.0.0", "confirmed version"),
        )
        connection.execute(
            "INSERT INTO issue_guidance VALUES (?, ?, ?, ?)",
            (issue_ids[0], "workaround", "Use a bounded retry", "app-only"),
        )
    _, resolved, _, _ = _submit(tmp_path, db, _payload("resolved-after-reconcile"))
    assert resolved is not None and resolved["status"] == "recurrence"
    assert resolved["guidance"] == {"disposition": "workaround", "text": "Use a bounded retry"}


def test_one_applicable_strong_match_is_not_vetoed_by_cached_weak_evidence(
    tmp_path: Path,
) -> None:
    db = tmp_path / "strong-plus-weak" / "intake.sqlite3"
    _seed_issue(db, "issue-strong")
    _seed_issue(db, "issue-weak", version="2.0.0")
    _, first, _, _ = _submit(tmp_path, db, _payload("seed-cached-evidence"))
    assert first is not None and first["issue_id"] == "issue-strong"
    with sqlite3.connect(db) as connection:
        connection.execute(
            "UPDATE issues SET diagnostic_component = ?, diagnostic_condition = ? "
            "WHERE issue_id = ?",
            ("different-component", "different condition", "issue-weak"),
        )

    _, fresh, _, _ = _submit(tmp_path, db, _payload("strong-with-cached-weak"))

    assert fresh is not None and fresh["status"] == "recurrence"
    assert fresh["issue_id"] == "issue-strong"
    with sqlite3.connect(db) as connection:
        stored = connection.execute(
            "SELECT issue_id FROM match_candidates WHERE observation_id = ? ORDER BY issue_id",
            (fresh["observation_id"],),
        ).fetchall()
    assert stored == [("issue-strong",), ("issue-weak",)]


def test_revoked_applicability_invalidates_cached_recurrence_and_guidance(tmp_path: Path) -> None:
    db = tmp_path / "revoked" / "intake.sqlite3"
    _seed_issue(
        db,
        "issue-revoked",
        applicability=(("app-v2", "2.0.0", None, False),),
        guidance=(("app-v2", "workaround", "Use the v2 workaround"),),
    )
    _, before, _, _ = _submit(tmp_path, db, _payload("before-revoke", version="2.0.0"))
    assert before is not None and before["status"] == "recurrence"
    assert "guidance" in before

    with sqlite3.connect(db) as connection:
        connection.execute("DELETE FROM issue_applicability WHERE id = ?", ("app-v2",))

    _, after, _, _ = _submit(tmp_path, db, _payload("after-revoke", version="2.0.0"))
    assert after is not None and after["status"] == "pending"
    assert _candidate_ids(after) == ["issue-revoked"]
    assert "guidance" not in after


def test_guidance_is_scoped_screened_and_replay_preserves_accepted_bytes(tmp_path: Path) -> None:
    db = tmp_path / "guidance" / "intake.sqlite3"
    marker = "GUIDANCE-ONLY-MARKER"
    _seed_issue(
        db,
        "issue-guidance",
        applicability=(
            ("app-v1", "1.0.0", None, False),
            ("app-v2", "2.0.0", None, False),
        ),
        guidance=(("app-v1", "workaround", marker),),
    )
    payload_v1 = _payload("guidance-v1", version="1.0.0")
    _, v1, accepted_bytes, _ = _submit(tmp_path, db, payload_v1)
    _, v2, _, _ = _submit(tmp_path, db, _payload("guidance-v2", version="2.0.0"))
    assert v1 is not None and v1["status"] == "recurrence" and "guidance" in v1
    assert v2 is not None and v2["status"] == "recurrence" and "guidance" not in v2
    safe_code, safe, _, _ = _submit(
        tmp_path,
        db,
        _payload("guidance-screened", version="1.0.0"),
        patterns=(marker,),
    )
    assert safe_code == 0
    assert safe is not None and safe["status"] == "recurrence" and "guidance" not in safe
    with sqlite3.connect(db) as connection:
        row_count = connection.execute("SELECT count(*) FROM observations").fetchone()

    blocked_code, blocked, blocked_stdout, blocked_stderr = _submit(
        tmp_path,
        db,
        payload_v1,
        patterns=(marker,),
    )
    assert blocked_code == 2
    assert blocked is None and blocked_stdout == b""
    assert json.loads(blocked_stderr) == {"code": "receipt_screening_failed", "field": "receipt"}
    with sqlite3.connect(db) as connection:
        assert connection.execute("SELECT count(*) FROM observations").fetchone() == row_count
    _, replay, replay_bytes, _ = _submit(tmp_path, db, payload_v1)
    assert replay == v1
    assert replay_bytes == accepted_bytes


def test_version_applies_never_compares_versions_to_revisions() -> None:
    from incedental.intake_match import technical_match, version_applies

    assert version_applies(
        supplied_version="1.0.0",
        supplied_revision="rev-one",
        issue_version="1.0.0",
        issue_revision="rev-one",
        applicability=(),
    )
    assert not version_applies(
        supplied_version="rev-one",
        supplied_revision=None,
        issue_version=None,
        issue_revision="rev-one",
        applicability=(),
    )
    issue = {
        "target_name": "example-lib",
        "target_ecosystem": "python",
        "operation": "install",
        "diagnostic_component": "Registry",
        "diagnostic_condition": "request  timed out",
        "diagnostic_code": "E_TIMEOUT",
    }
    exact = _payload(
        "exact-technical",
        component=" Registry\r\n",
        condition="request  timed out",
    )
    assert technical_match(exact, issue) == (True, True)
    changed_case = _payload(
        "case-sensitive-technical",
        component="registry",
        condition="request  timed out",
    )
    assert technical_match(changed_case, issue) == (False, False)
    changed_code = _payload(
        "code-sensitive-technical",
        component="Registry",
        condition="request  timed out",
        code="E_OTHER",
    )
    assert technical_match(changed_code, issue) == (False, False)


def test_missing_matching_table_fails_closed(tmp_path: Path) -> None:
    db = tmp_path / "missing-table" / "intake.sqlite3"
    _seed_issue(db, "issue-required-table")
    with sqlite3.connect(db) as connection:
        connection.execute("DROP TABLE issue_guidance")
    code, receipt, stdout, stderr = _submit(tmp_path, db, _payload("missing-table"))
    assert code == 2
    assert receipt is None and stdout == b""
    assert json.loads(stderr) == {"code": "unsupported_schema", "field": "database"}


@pytest.mark.parametrize("links", ["single", "equivalent", "ambiguous"])
@pytest.mark.parametrize("target", ["example-lib", "other-lib"])
def test_link_identity_controls_attachment_and_guidance(
    tmp_path: Path, links: str, target: str
) -> None:
    db = tmp_path / "identity" / "intake.sqlite3"
    _seed_issue(
        db,
        "issue-a",
        link=("example/lib", 17),
        applicability=(("app", "1.0.0", None, False),),
        guidance=(("app", "workaround", "Use the mirror"),),
    )
    alias = "https://github.com/Example/Lib.git"
    if links == "equivalent":
        with sqlite3.connect(db) as connection:
            connection.execute("INSERT INTO issue_links VALUES ('issue-a', ?, 17)", (alias,))
    elif links == "ambiguous":
        _seed_issue(db, "issue-b", link=(alias, 17))

    payload = _payload("identity", target=target, issue_ref=("git@github.com:example/lib.git", 17))
    code, receipt, stdout, stderr = _submit(tmp_path, db, payload)
    assert code == 0 and stderr == b""
    assert receipt is not None
    confirmed = target == "example-lib" and links != "ambiguous"
    if confirmed:
        assert receipt["status"] == "recurrence"
        assert receipt["issue_id"] == "issue-a"
        assert receipt["guidance"] == {"disposition": "workaround", "text": "Use the mirror"}
    else:
        assert receipt["status"] == "pending"
        assert receipt["pending_reason"] == "unresolved_reference"
        assert "issue_id" not in receipt and "guidance" not in receipt
        assert _candidate_ids(receipt) == (
            ["issue-a", "issue-b"] if links == "ambiguous" else ["issue-a"]
        )
    with sqlite3.connect(db) as connection:
        assert connection.execute("SELECT issue_id, receipt_json FROM observations").fetchall() == [
            ("issue-a" if confirmed else None, stdout)
        ]


@pytest.mark.parametrize("seed_decision", [False, True])
def test_live_decision_scope_controls_material_recurrence(
    tmp_path: Path, seed_decision: bool
) -> None:
    db = tmp_path / "scoped" / "intake.sqlite3"
    _seed_issue(db, "issue-scoped", applicability=(("scope-current", "2.0.0", None, False),))
    if seed_decision:
        _record_policy(db, "issue-scoped", comment=701)
    current = _record_policy(db, "issue-scoped", applicability_ids=["scope-current"])
    _, covered, _, _ = _submit(tmp_path, db, _payload("covered-nonseed", version="2.0.0"))
    _, uncovered, _, _ = _submit(tmp_path, db, _payload("uncovered-nonseed", version="3.0.0"))
    assert covered is not None and uncovered is not None
    assert covered["status"] == "recurrence"
    assert cast(dict[str, object], covered["policy_snapshot"])["suppress"] is True
    assert cast(dict[str, object], covered["policy_snapshot"])["decision_id"] == current
    assert uncovered["status"] == "pending"
    assert uncovered["pending_reason"] == "material_change"


def test_locating_a_fix_does_not_cover_an_observation_without_coordinates(tmp_path: Path) -> None:
    db = tmp_path / "fix-location" / "intake.sqlite3"
    _seed_issue(db, "issue-fixed")
    decision_id = _record_policy(
        db, "issue-fixed", disposition="fixed", guidance=None, fixed_version="2.0.0"
    )

    _, covered, _, _ = _submit(tmp_path, db, _payload("covered-fix", version="1.0.0"))
    _, unknown, _, _ = _submit(tmp_path, db, _payload("unknown-fix", version=None))

    assert covered is not None and covered["status"] == "recurrence"
    assert unknown is not None and unknown["status"] == "pending"
    assert unknown["pending_reason"] == "material_change"
    prior = cast(dict[str, object], unknown["prior_decision"])
    assert prior["decision_id"] == decision_id
    assert prior["change_codes"] == ["applicability_changed"]


def test_independent_decision_scope_does_not_make_new_version_material(tmp_path: Path) -> None:
    db = tmp_path / "independent" / "intake.sqlite3"
    _seed_issue(db, "issue-scoped", applicability=(("scope-current", None, None, True),))
    _record_policy(db, "issue-scoped", applicability_ids=["scope-current"])
    _, result, _, _ = _submit(tmp_path, db, _payload("same-scope-new-version", version="2.0.0"))
    assert result is not None and result["status"] == "recurrence"
    assert cast(dict[str, object], result["policy_snapshot"])["suppress"] is True


@pytest.mark.parametrize("target", ["another-lib", None])
def test_code_only_cannot_establish_an_unrelated_prior(tmp_path: Path, target: str | None) -> None:
    db = tmp_path / "code-only" / "intake.sqlite3"
    _seed_issue(db, "issue-scoped")
    _record_policy(db, "issue-scoped")
    payload = _payload("code-only", operation=None, component=None, condition=None)
    payload["target"] = {"name": target, "ecosystem": "python"} if target else None
    _, result, _, _ = _submit(tmp_path, db, payload)
    assert result is not None and result["status"] == "pending"
    assert result["pending_reason"] in {"incomplete_evidence", "unknown_target"}
    assert _candidate_ids(result) == []
    assert "prior_decision" not in result


@pytest.mark.parametrize("operation", ["install", " install "])
def test_corroboration_normalizes_operation_before_material_change(
    tmp_path: Path, operation: str
) -> None:
    db = tmp_path / "normalized-prior" / "intake.sqlite3"
    _seed_issue(db, "issue-prior")
    _record_policy(db, "issue-prior")
    _, result, _, _ = _submit(
        tmp_path, db, _payload("changed-code", operation=operation, code="E_CHANGED")
    )
    assert result is not None and result["status"] == "pending"
    assert result["pending_reason"] == "material_change"
    assert "prior_decision" in result
