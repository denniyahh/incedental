"""Append-only sourced decision history, migration, and privacy controls."""

import importlib
import json
import os
import sqlite3
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

from incedental import intake_db
from incedental.decisions import (
    DecisionEvent,
    DecisionInput,
    read_decision_input,
    record_decision,
)


def _private_db(tmp_path: Path, name: str = "intake.sqlite3") -> Path:
    parent = tmp_path / "private"
    parent.mkdir(mode=0o700, exist_ok=True)
    return parent / name


def _seed_issue(
    path: Path,
    *,
    issue_id: str = "issue-1",
    version: str | None = "1.0",
    revision: str | None = None,
) -> None:
    connection = intake_db.open_intake_db(path)
    with intake_db.write_transaction(connection):
        intake_db.initialize_schema(connection)
        connection.execute(
            "INSERT INTO issues VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                issue_id,
                "example-lib",
                "python",
                "parse",
                "decoder",
                "missing field",
                "E1",
                version,
                revision,
                "2026-12-14T00:00:00Z",
            ),
        )
    connection.close()


def _set_legacy_schema(connection: sqlite3.Connection, version: int) -> None:
    for index in (
        "observations_project_repository_name",
        "observations_target_filter",
    ):
        if version < 3:
            connection.execute(f"DROP INDEX IF EXISTS {index}")
    for trigger in (
        "applicability_binding_invalidate_delete",
        "applicability_binding_invalidate_replace",
        "applicability_binding_invalidate_update",
    ):
        if version < 3:
            connection.execute(f"DROP TRIGGER IF EXISTS {trigger}")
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
        "upstream_decision_bindings",
        "upstream_decision_changes",
        "upstream_decision_guidance",
        "upstream_decision_applicability",
        "upstream_decisions",
    ):
        if version < 3 or not table.startswith("upstream_"):
            connection.execute(f"DROP TABLE IF EXISTS {table}")
    if version == 1:
        connection.execute("DROP TRIGGER IF EXISTS observations_pending_processing_state")
        for table in (
            "authorization_events",
            "processing_state",
            "issue_guidance",
            "issue_applicability",
            "issue_links",
        ):
            connection.execute(f"DROP TABLE IF EXISTS {table}")
    connection.execute(f"PRAGMA user_version = {version}")


def _payload(**updates: object) -> dict[str, object]:
    payload: dict[str, object] = {
        "issue_id": "issue-1",
        "source_ref": "https://github.com/example/project/issues/41#issuecomment-100",
        "decision_date": "2026-12-14",
        "disposition": "intended_behavior",
        "rationale": "The documented behavior is intentional.",
        "attribution": "maintainer_statement",
        "maintainer_attested": True,
        "use_issue_coordinates": True,
    }
    payload.update(updates)
    return payload


def _read(payload: dict[str, object]) -> DecisionInput:
    return read_decision_input(json.dumps(payload).encode())


def _record(path: Path, payload: dict[str, object]) -> DecisionEvent:
    return record_decision(_read(payload), path)


def test_record_decision_preserves_append_only_attribution_and_source(tmp_path: Path) -> None:
    assert importlib.util.find_spec("incedental.decisions") is not None, (
        "record-decision service is not implemented"
    )
    decisions = importlib.import_module("incedental.decisions")
    assert hasattr(decisions, "record_decision")
    db = _private_db(tmp_path)
    _seed_issue(db)

    first = _record(db, _payload())
    replay = _record(db, _payload())
    second = _record(
        db,
        _payload(
            source_ref="https://github.com/example/project/issues/41#issuecomment-101",
            decision_date="2026-12-15",
            rationale="A later maintainer clarified the supported contract.",
        ),
    )

    assert replay.decision_id == first.decision_id
    assert replay.replayed is True
    assert second.decision_id != first.decision_id
    with sqlite3.connect(db) as connection:
        rows = connection.execute(
            "SELECT decision_id, decision_date, source_ref, rationale, attribution, "
            "append_sequence "
            "FROM upstream_decisions ORDER BY append_sequence"
        ).fetchall()
    assert rows == [
        (
            first.decision_id,
            "2026-12-14",
            "https://github.com/example/project/issues/41#issuecomment-100",
            "The documented behavior is intentional.",
            "maintainer_statement",
            1,
        ),
        (
            second.decision_id,
            "2026-12-15",
            "https://github.com/example/project/issues/41#issuecomment-101",
            "A later maintainer clarified the supported contract.",
            "maintainer_statement",
            2,
        ),
    ]


def test_decision_migration_preserves_old_rows_and_receipt_bytes(tmp_path: Path) -> None:
    db = _private_db(tmp_path)
    connection = intake_db.open_intake_db(db)
    receipt = b'{"schema_version":1,"observation_id":"obs-old","status":"pending"}\n'
    with intake_db.write_transaction(connection):
        intake_db.initialize_schema(connection)
        connection.execute(
            "INSERT INTO issues VALUES "
            "('issue-1','example-lib','python','parse','decoder','missing','E1','1.0',NULL,'now')"
        )
        connection.execute(
            "INSERT INTO observations "
            "(observation_id,submission_key,caller_hash,caller_json,receipt_json,accepted_at,title,"
            "observed_behavior,external_links_json) VALUES (?,?,?,?,?,?,?,?,?)",
            ("obs-old", "key-old", "hash", "{}", receipt, "now", "title", "evidence", "[]"),
        )
        connection.execute(
            "INSERT INTO issue_applicability VALUES ('scope-1','issue-1','1.0',NULL,0,'verified')"
        )
        connection.execute(
            "INSERT INTO issue_guidance VALUES "
            "('issue-1','workaround','Retain this local guidance.','scope-1')"
        )
    _set_legacy_schema(connection, 2)
    connection.close()

    result = _record(db, _payload(applicability_ids=["scope-1"], use_issue_coordinates=False))

    with sqlite3.connect(db) as reopened:
        assert reopened.execute("PRAGMA user_version").fetchone() == (4,)
        assert reopened.execute("SELECT receipt_json FROM observations").fetchone() == (receipt,)
        assert reopened.execute("SELECT id, evidence FROM issue_applicability").fetchone() == (
            "scope-1",
            "verified",
        )
        assert reopened.execute("SELECT guidance_text FROM issue_guidance").fetchone() == (
            "Retain this local guidance.",
        )
        assert reopened.execute("SELECT decision_id FROM upstream_decisions").fetchone() == (
            result.decision_id,
        )


@pytest.mark.parametrize("starting_version", [1, 2])
def test_failed_decision_migration_rolls_back_and_retries(
    tmp_path: Path, starting_version: int
) -> None:
    db = _private_db(tmp_path)
    _seed_issue(db)
    connection = sqlite3.connect(db, autocommit=True)
    connection.execute("PRAGMA foreign_keys = ON")
    _set_legacy_schema(connection, starting_version)
    before = tuple(connection.iterdump())

    def fail_first_v3(_number: int) -> None:
        tables = {
            str(row[0])
            for row in connection.execute("SELECT name FROM sqlite_schema WHERE type='table'")
        }
        if "upstream_decisions" in tables:
            raise RuntimeError("injected v3 fault")

    with (
        pytest.raises(RuntimeError, match="injected v3 fault"),
        intake_db.write_transaction(connection),
    ):
        intake_db.migrate_schema(connection, after_statement=fail_first_v3)

    assert tuple(connection.iterdump()) == before
    with intake_db.write_transaction(connection):
        intake_db.migrate_schema(connection)
    assert connection.execute("PRAGMA user_version").fetchone() == (4,)
    connection.close()


def test_rejected_decision_neither_persists_nor_echoes(tmp_path: Path) -> None:
    decisions = importlib.import_module("incedental.decisions")
    marker = "sk-this-marker-must-never-echo-1234567890"
    missing = _private_db(tmp_path, "missing.sqlite3")
    with pytest.raises(decisions.DecisionError) as absent:
        decisions.record_decision(_read(_payload(rationale=marker)), missing)
    assert marker not in absent.value.output().decode()
    assert not missing.exists()

    db = _private_db(tmp_path)
    _seed_issue(db)
    before = db.read_bytes()
    for field in ("rationale", "excerpt"):
        with pytest.raises(decisions.DecisionError) as rejected:
            _record(db, _payload(**{field: marker}))
        assert rejected.value.code == "content_rejected"
        assert marker not in rejected.value.output().decode()
        assert db.read_bytes() == before
    with pytest.raises(decisions.DecisionError, match="unknown_key"):
        _read(_payload(paraphrase="duplicate rationale"))
    accepted = _record(db, _payload(rationale="Safe retained paraphrase."))
    assert accepted.replayed is False


def test_closure_and_inference_do_not_become_maintainer_rejection(tmp_path: Path) -> None:
    decisions = importlib.import_module("incedental.decisions")
    with pytest.raises(decisions.DecisionError, match="invalid_disposition"):
        _read(_payload(disposition="closed"))
    db = _private_db(tmp_path)
    _seed_issue(db)
    event = _record(
        db,
        _payload(
            attribution="operator_inference",
            maintainer_attested=True,
            rationale="Closure suggests, but does not prove, upstream intent.",
        ),
    )
    assert event.authoritative is False
    with sqlite3.connect(db) as connection:
        assert connection.execute(
            "SELECT attribution, authoritative FROM upstream_decisions"
        ).fetchone() == ("operator_inference", 0)


def test_record_decision_scopes_fresh_public_log(tmp_path: Path) -> None:
    db = _private_db(tmp_path)
    payload = {
        "submission_key": "public-scope",
        "target": {"name": "example-lib", "ecosystem": "python"},
        "title": "Observed parse failure",
        "observed_behavior": "The decoder rejected a documented input.",
        "operation": "parse",
        "diagnostic": {"component": "decoder", "condition": "missing field", "code": "E1"},
        "dependency_version": "1.0",
    }
    input_path = tmp_path / "observation.json"
    input_path.write_text(json.dumps(payload), encoding="utf-8")
    environment = {**os.environ, "PYTHONPATH": str(Path.cwd() / "src"), "PATH": ""}
    logged = subprocess.run(
        [
            sys.executable,
            "-m",
            "incedental",
            "log",
            "--input",
            str(input_path),
            "--db",
            str(db),
        ],
        capture_output=True,
        check=False,
        timeout=20,
        env=environment,
        cwd=tmp_path,
    )
    assert logged.returncode == 0 and logged.stderr == b""
    issue_id = str(json.loads(logged.stdout)["issue_id"])
    decision_path = tmp_path / "decision.json"
    decision_path.write_text(json.dumps(_payload(issue_id=issue_id)), encoding="utf-8")
    command = [
        sys.executable,
        "-m",
        "incedental",
        "record-decision",
        "--db",
        str(db),
        "--input",
        str(decision_path),
        "--format",
        "json",
    ]
    recorded = subprocess.run(
        command,
        capture_output=True,
        check=False,
        timeout=20,
        env=environment,
        cwd=tmp_path,
    )
    replayed = subprocess.run(
        command,
        capture_output=True,
        check=False,
        timeout=20,
        env=environment,
        cwd=tmp_path,
    )
    assert recorded.returncode == 0 and recorded.stderr == b""
    assert replayed.returncode == 0 and replayed.stderr == b""
    event = json.loads(recorded.stdout)
    replay = json.loads(replayed.stdout)
    assert event["outcome"] == "recorded"
    assert replay == {**event, "outcome": "replayed"}
    with sqlite3.connect(db) as connection:
        assert connection.execute(
            "SELECT origin_kind, dependency_version FROM upstream_decision_applicability"
        ).fetchone() == ("issue_coordinates", "1.0")
        assert connection.execute(
            "SELECT count(*) FROM upstream_decision_applicability"
        ).fetchone() == (1,)


@pytest.mark.parametrize("case", ["absent", "unknown_issue", "foreign_scope"])
def test_rejected_decision_identity_never_upgrades_or_creates_store(
    tmp_path: Path, case: str
) -> None:
    decisions = importlib.import_module("incedental.decisions")
    db = _private_db(tmp_path)
    if case == "absent":
        with pytest.raises(decisions.DecisionError, match="database_unavailable"):
            _record(db, _payload())
        assert not db.exists()
        return
    _seed_issue(db)
    with sqlite3.connect(db) as connection:
        connection.execute(
            "INSERT INTO issues VALUES "
            "('issue-2','other','python','parse','decoder','missing',NULL,'2.0',NULL,'now')"
        )
        connection.execute(
            "INSERT INTO issue_applicability VALUES "
            "('foreign-scope','issue-2','2.0',NULL,0,'verified')"
        )
        _set_legacy_schema(connection, 2)
        connection.commit()
    before = db.read_bytes()
    payload = (
        _payload(issue_id="missing")
        if case == "unknown_issue"
        else _payload(use_issue_coordinates=False, applicability_ids=["foreign-scope"])
    )
    with pytest.raises(decisions.DecisionError):
        _record(db, payload)
    assert db.read_bytes() == before
    with sqlite3.connect(db) as connection:
        assert connection.execute("PRAGMA user_version").fetchone() == (2,)


def test_decision_attestation_change_and_guidance_history(tmp_path: Path) -> None:
    decisions = importlib.import_module("incedental.decisions")
    db = _private_db(tmp_path)
    _seed_issue(db)
    lead = _record(
        db,
        _payload(
            source_ref="https://github.com/example/project/issues/41",
            maintainer_attested=True,
            guidance={"text": "Try the documented input shape.", "use_issue_coordinates": True},
        ),
    )
    assert lead.authoritative is False
    first = _record(
        db,
        _payload(
            source_ref="https://github.com/example/project/issues/41#issuecomment-102",
            rationale="The maintainer confirmed this behavior.",
            guidance={
                "text": "Keep the existing parser configuration.",
                "use_issue_coordinates": True,
            },
        ),
    )
    changed = _record(
        db,
        _payload(
            source_ref="https://github.com/example/project/issues/41#issuecomment-103",
            decision_date="2026-12-16",
            disposition="unclear",
            rationale="New evidence is invited for the same scope.",
            guidance={"text": "Capture a minimal reproducer.", "use_issue_coordinates": True},
            change={"kind": "resubmission_invited", "prior_decision_ids": [first.decision_id]},
        ),
    )
    assert changed.authoritative is True
    with sqlite3.connect(db) as connection:
        assert connection.execute(
            "SELECT guidance_text FROM upstream_decision_guidance ORDER BY rowid"
        ).fetchall() == [
            ("Try the documented input shape.",),
            ("Keep the existing parser configuration.",),
            ("Capture a minimal reproducer.",),
        ]
        assert connection.execute(
            "SELECT prior_decision_id FROM upstream_decision_changes"
        ).fetchone() == (first.decision_id,)
        connection.execute(
            "INSERT INTO issue_applicability VALUES "
            "('scope-other','issue-1','2.0',NULL,0,'different scope')"
        )
        connection.commit()
    with pytest.raises(decisions.DecisionError, match="change_scope_mismatch"):
        _record(
            db,
            _payload(
                source_ref="https://github.com/example/project/issues/41#issuecomment-104",
                decision_date="2026-12-17",
                use_issue_coordinates=False,
                applicability_ids=["scope-other"],
                change={"kind": "supersedes", "prior_decision_ids": [first.decision_id]},
            ),
        )


def test_scope_binding_tracks_revocation_without_rewriting_history(tmp_path: Path) -> None:
    db = _private_db(tmp_path)
    _seed_issue(db)
    with sqlite3.connect(db) as connection:
        connection.execute(
            "INSERT INTO issue_applicability VALUES ('scope-1','issue-1','1.0',NULL,0,'verified')"
        )
        connection.execute(
            "INSERT INTO issue_applicability VALUES "
            "('scope-guidance','issue-1','1.0',NULL,0,'guidance')"
        )
        connection.commit()
    event = _record(
        db,
        _payload(
            use_issue_coordinates=False,
            applicability_ids=["scope-1"],
            guidance={
                "text": "Retain this guidance.",
                "applicability_id": "scope-guidance",
            },
        ),
    )
    before = db.read_bytes()
    with sqlite3.connect(db, autocommit=True) as connection:
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute("BEGIN")
        connection.execute("DELETE FROM issue_applicability WHERE id='scope-1'")
        assert connection.execute("SELECT count(*) FROM upstream_decision_bindings").fetchone() == (
            1,
        )
        connection.execute("ROLLBACK")
    assert db.read_bytes() == before
    with sqlite3.connect(db) as connection:
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute("DELETE FROM issue_applicability WHERE id='scope-1'")
        connection.commit()
        assert connection.execute("SELECT count(*) FROM upstream_decisions").fetchone() == (1,)
        assert connection.execute(
            "SELECT count(*) FROM upstream_decision_applicability"
        ).fetchone() == (1,)
        assert connection.execute("SELECT count(*) FROM upstream_decision_bindings").fetchone() == (
            1,
        )
        connection.execute(
            "INSERT INTO issue_applicability VALUES "
            "('scope-1','issue-1','1.0',NULL,0,'replacement')"
        )
        connection.commit()
    replay = _record(
        db,
        _payload(
            use_issue_coordinates=False,
            applicability_ids=["scope-1"],
            guidance={
                "text": "Retain this guidance.",
                "applicability_id": "scope-guidance",
            },
        ),
    )
    assert replay.decision_id == event.decision_id
    with sqlite3.connect(db) as connection:
        assert connection.execute("SELECT count(*) FROM upstream_decision_bindings").fetchone() == (
            1,
        )
        connection.execute(
            "UPDATE issue_applicability SET dependency_version='1.1' WHERE id='scope-guidance'"
        )
        connection.execute(
            "INSERT INTO issue_applicability VALUES "
            "('scope-replace','issue-1','1.0',NULL,0,'replace')"
        )
        connection.commit()
        assert connection.execute("SELECT count(*) FROM upstream_decision_bindings").fetchone() == (
            0,
        )
    replacement_event = _record(
        db,
        _payload(
            source_ref="https://github.com/example/project/issues/41#issuecomment-110",
            decision_date="2026-12-18",
            rationale="A second scoped event proves replacement invalidation.",
            use_issue_coordinates=False,
            applicability_ids=["scope-replace"],
        ),
    )
    with sqlite3.connect(db) as connection:
        assert connection.execute(
            "SELECT count(*) FROM upstream_decision_bindings WHERE decision_id = ?",
            (replacement_event.decision_id,),
        ).fetchone() == (1,)
        connection.execute(
            "INSERT OR REPLACE INTO issue_applicability VALUES "
            "('scope-replace','issue-1','1.0',NULL,0,'replacement')"
        )
        connection.commit()
        assert connection.execute(
            "SELECT count(*) FROM upstream_decision_bindings WHERE decision_id = ?",
            (replacement_event.decision_id,),
        ).fetchone() == (0,)
        assert connection.execute("SELECT count(*) FROM upstream_decisions").fetchone() == (2,)
        assert connection.execute(
            "SELECT count(*) FROM upstream_decision_applicability"
        ).fetchone() == (2,)
        connection.execute("DROP TRIGGER applicability_binding_invalidate_delete")
        connection.commit()
    decisions = importlib.import_module("incedental.decisions")
    with pytest.raises(decisions.DecisionError, match="unsupported_schema"):
        _record(db, _payload(rationale="A new event after trigger removal."))


def _policy_api() -> Any:
    decisions = importlib.import_module("incedental.decisions")
    required = (
        "load_decision_page",
        "iter_decision_timeline",
        "evaluate_decision_policy",
        "classify_material_change",
    )
    missing = [name for name in required if not hasattr(decisions, name)]
    assert not missing, f"decision policy API is missing: {', '.join(missing)}"
    return decisions


def _policy(
    db: Path,
    *,
    version: str | None = "1.0",
    revision: str | None = None,
    issue_id: str = "issue-1",
    patterns: tuple[str, ...] = (),
) -> Any:
    decisions = _policy_api()
    with sqlite3.connect(db) as connection:
        events = decisions.iter_decision_timeline(connection, issue_id)
        return decisions.evaluate_decision_policy(
            events,
            supplied_version=version,
            supplied_revision=revision,
            profile_patterns=patterns,
        )


def test_conflicting_sourced_decisions_disable_suppression(tmp_path: Path) -> None:
    db = _private_db(tmp_path)
    _seed_issue(db)
    first = _record(db, _payload(disposition="wont_fix"))
    accepted = _policy(db)
    assert accepted.suppress is True
    assert accepted.state == "suppress"

    second = _record(
        db,
        _payload(
            source_ref="https://github.com/example/project/issues/41#issuecomment-201",
            decision_date="2026-12-15",
            disposition="fixed",
            rationale="The maintainer later identified a fix.",
            fixed_version="2.0",
            fixed_source="https://github.com/example/project/releases/tag/v2.0",
        ),
    )
    conflicted = _policy(db)

    assert conflicted.state == "conflict"
    assert conflicted.suppress is False
    assert [(item.decision_id, item.decision_date) for item in conflicted.conflicts] == [
        (first.decision_id, "2026-12-14"),
        (second.decision_id, "2026-12-15"),
    ]
    assert [item.source_ref for item in conflicted.conflicts] == [
        "https://github.com/example/project/issues/41#issuecomment-100",
        "https://github.com/example/project/issues/41#issuecomment-201",
    ]


def test_policy_keeps_disposition_applicability_fix_and_guidance_independent(
    tmp_path: Path,
) -> None:
    db = _private_db(tmp_path)
    _seed_issue(db)
    _record(
        db,
        _payload(
            disposition="fixed",
            fixed_version="2.0",
            fixed_revision="fix-rev",
            fixed_source="https://github.com/example/project/releases/tag/v2.0",
            guidance={
                "text": "Keep the compatibility flag enabled.",
                "use_issue_coordinates": True,
            },
        ),
    )

    policy = _policy(db)
    assert policy.disposition == "fixed"
    assert policy.applicable is True
    assert policy.fixed_version == "2.0"
    assert policy.fixed_revision == "fix-rev"
    assert policy.guidance == "Keep the compatibility flag enabled."
    assert policy.next_action == "upgrade_to_known_release"


def test_material_change_matrix_is_structured() -> None:
    decisions = _policy_api()
    prior = {
        "target": {"name": "example-lib", "ecosystem": "python"},
        "operation": "parse",
        "diagnostic": {"component": "decoder", "condition": "missing field", "code": "E1"},
        "dependency_version": "1.0",
        "detail": "old prose",
    }
    prose = {**prior, "detail": "new prose only"}
    uncovered = {**prose, "dependency_version": "2.0"}
    technical = {
        **prior,
        "diagnostic": {"component": "decoder", "condition": "wrong token", "code": "E2"},
    }

    assert decisions.classify_material_change(prior, prose).reason_codes == ("no_material_change",)
    assert decisions.classify_material_change(prior, uncovered).reason_codes == (
        "applicability_changed",
    )
    assert decisions.classify_material_change(prior, technical).reason_codes == (
        "technical_failure_changed",
    )
    assert decisions.classify_material_change(
        prior, prose, new_sourced_guidance=True
    ).reason_codes == ("new_sourced_guidance",)


def test_fixed_policy_recommends_only_known_relevant_release(tmp_path: Path) -> None:
    db = _private_db(tmp_path)
    _seed_issue(db)
    _record(
        db,
        _payload(
            disposition="fixed",
            fixed_revision="fix-rev",
            fixed_source="https://github.com/example/project/commit/abcdef1",
            guidance={"text": "Keep the local workaround.", "use_issue_coordinates": True},
        ),
    )
    branch_only = _policy(db)
    assert branch_only.next_action == "inspect_fix_location"
    assert branch_only.guidance == "Keep the local workaround."

    release_db = _private_db(tmp_path, "release.sqlite3")
    _seed_issue(release_db)
    _record(
        release_db,
        _payload(
            disposition="fixed",
            fixed_version="2.0",
            fixed_source="https://github.com/example/project/releases/tag/v2.0",
        ),
    )
    assert _policy(release_db).next_action == "upgrade_to_known_release"
    assert _policy(release_db, version="2.0").next_action == "investigate_possible_regression"
    assert _policy(release_db, version=None).next_action == "inspect_fix_location"


def test_inference_and_unclear_closure_never_suppress(tmp_path: Path) -> None:
    db = _private_db(tmp_path)
    _seed_issue(db)
    _record(
        db,
        _payload(
            attribution="operator_inference",
            disposition="wont_fix",
            rationale="An operator inferred intent from closure.",
        ),
    )
    _record(
        db,
        _payload(
            source_ref="https://github.com/example/project/issues/41#issuecomment-202",
            decision_date="2026-12-15",
            disposition="unclear",
            rationale="The closure does not state a decision.",
        ),
    )
    policy = _policy(db)
    assert policy.state == "lead"
    assert policy.suppress is False
    assert len(policy.timeline) == 2


def test_policy_folds_bounded_timeline_pages_without_missing_conflict(tmp_path: Path) -> None:
    db = _private_db(tmp_path)
    _seed_issue(db)
    _record(db, _payload(disposition="wont_fix"))
    for number in range(31):
        _record(
            db,
            _payload(
                source_ref=(
                    f"https://github.com/example/project/issues/41#issuecomment-{300 + number}"
                ),
                rationale=f"Compatible maintainer restatement {number}.",
            ),
        )
    last = _record(
        db,
        _payload(
            source_ref="https://github.com/example/project/issues/41#issuecomment-400",
            disposition="fixed",
            rationale="The maintainer supplied a later fixed release.",
            fixed_version="2.0",
            fixed_source="https://github.com/example/project/releases/tag/v2.0",
        ),
    )

    decisions = _policy_api()
    with sqlite3.connect(db) as connection:
        page = decisions.load_decision_page(connection, "issue-1")
        assert len(page.events) == 32 and page.next_cursor is not None
        all_events = tuple(decisions.iter_decision_timeline(connection, "issue-1"))
        assert len(all_events) == 33
        policy = decisions.evaluate_decision_policy(
            iter(all_events), supplied_version="1.0", supplied_revision=None
        )
    assert policy.state == "conflict"
    assert last.decision_id in {event.decision_id for event in policy.conflicts}
    assert {event.source_ref for event in policy.conflicts} == {
        "https://github.com/example/project/issues/41#issuecomment-330",
        "https://github.com/example/project/issues/41#issuecomment-400",
    }


def test_policy_authority_requires_only_constrained_coordinates() -> None:
    match = importlib.import_module("incedental.intake_match")
    assert hasattr(match, "scope_applies"), "scope_applies is missing"
    applies = match.scope_applies
    assert applies(
        supplied_version="1.0",
        supplied_revision="extra",
        covered_version="1.0",
        covered_revision=None,
        version_independent=False,
    )
    assert not applies(
        supplied_version=None,
        supplied_revision="extra",
        covered_version="1.0",
        covered_revision=None,
        version_independent=False,
    )
    assert applies(
        supplied_version="99",
        supplied_revision="rev-one",
        covered_version=None,
        covered_revision="rev-one",
        version_independent=True,
    )
    assert not applies(
        supplied_version="99",
        supplied_revision=None,
        covered_version=None,
        covered_revision="rev-one",
        version_independent=True,
    )
    assert applies(
        supplied_version="99",
        supplied_revision="rev-one",
        covered_version=None,
        covered_revision="rev-one",
        version_independent=False,
    )
    assert applies(
        supplied_version=None,
        supplied_revision=None,
        covered_version=None,
        covered_revision=None,
        version_independent=True,
    )
    assert not applies(
        supplied_version=None,
        supplied_revision=None,
        covered_version=None,
        covered_revision=None,
        version_independent=False,
    )


def test_policy_scoped_resolution_preserves_the_timeline(tmp_path: Path) -> None:
    db = _private_db(tmp_path)
    _seed_issue(db)
    first = _record(db, _payload(disposition="wont_fix"))
    second = _record(
        db,
        _payload(
            source_ref="https://github.com/example/project/issues/41#issuecomment-501",
            decision_date="2026-12-15",
            disposition="fixed",
            rationale="A fixed release was proposed.",
            fixed_version="2.0",
            fixed_source="https://github.com/example/project/releases/tag/v2.0",
        ),
    )
    _record(
        db,
        _payload(
            source_ref="https://github.com/example/project/issues/41",
            decision_date="2026-12-16",
            attribution="operator_inference",
            maintainer_attested=False,
            disposition="unclear",
            rationale="An unrelated later observation.",
        ),
    )
    assert _policy(db).state == "conflict"
    resolution = _record(
        db,
        _payload(
            source_ref="https://github.com/example/project/issues/41#issuecomment-502",
            decision_date="2026-12-17",
            disposition="wont_fix",
            rationale="The maintainer resolved both disputed statements.",
            change={
                "kind": "supersedes",
                "prior_decision_ids": [first.decision_id, second.decision_id],
            },
        ),
    )
    policy = _policy(db)
    assert policy.state == "suppress"
    assert policy.suppress is True
    assert policy.source_ref.endswith("#issuecomment-502")
    assert len(policy.timeline) == 4
    assert {item.decision_id for item in policy.timeline if not item.active} >= {
        first.decision_id,
        second.decision_id,
    }
    assert resolution.decision_id in {item.decision_id for item in policy.timeline}


def test_policy_equal_fixed_release_and_required_screening(tmp_path: Path) -> None:
    db = _private_db(tmp_path)
    _seed_issue(db)
    _record(
        db,
        _payload(
            disposition="fixed",
            fixed_version="2.0",
            fixed_source="https://github.com/example/project/releases/tag/v2.0",
        ),
    )
    assert _policy(db).next_action == "upgrade_to_known_release"
    assert _policy(db, version="2.0").next_action == "investigate_possible_regression"
    with pytest.raises(importlib.import_module("incedental.decisions").DecisionError) as screened:
        _policy(db, patterns=("github\\.com",))
    assert screened.value.code == "output_screening_failed"


@pytest.mark.parametrize("schema_version", [1, 2])
def test_legacy_decision_iterator_is_empty(tmp_path: Path, schema_version: int) -> None:
    db = _private_db(tmp_path, f"legacy-{schema_version}.sqlite3")
    _seed_issue(db)
    connection = sqlite3.connect(db, autocommit=True)
    _set_legacy_schema(connection, schema_version)
    decisions = _policy_api()
    assert tuple(decisions.iter_decision_timeline(connection, "issue-1")) == ()
    connection.close()


@pytest.mark.parametrize(
    ("kind", "expected"),
    [
        ("resubmission_invited", "reassessment"),
        ("support_policy_changed", "lead"),
        ("supersedes", "lead"),
    ],
)
def test_unclear_scoped_change_retires_only_its_named_prior(
    tmp_path: Path, kind: str, expected: str
) -> None:
    db = _private_db(tmp_path)
    _seed_issue(db)
    first = _record(db, _payload())
    plain = _record(
        db,
        _payload(
            source_ref="https://github.com/example/project/issues/41#issuecomment-101",
            disposition="unclear",
        ),
    )
    unchanged = _policy(db, version="1.0")
    assert unchanged.suppress is True
    assert plain.decision_id != unchanged.decision_id

    _record(
        db,
        _payload(
            source_ref="https://github.com/example/project/issues/41#issuecomment-102",
            disposition="unclear",
            change={"kind": kind, "prior_decision_ids": [first.decision_id]},
        ),
    )
    result = _policy(db, version="1.0")
    assert result.state == expected
    assert result.suppress is False
    assert not any(item.active for item in result.timeline if item.decision_id == first.decision_id)


def test_revision_only_fixed_evidence_excludes_an_unrelated_revision(tmp_path: Path) -> None:
    db = _private_db(tmp_path)
    _seed_issue(db, version=None, revision="affected-revision")
    _record(
        db,
        _payload(
            disposition="fixed",
            fixed_revision="fixed-revision",
            fixed_source="https://github.com/example/project/commit/abcdef1234567",
        ),
    )
    assert _policy(db, version=None, revision="affected-revision").state == "fixed"
    assert _policy(db, version=None, revision="unrelated-revision").state == "lead"
    assert _policy(db, version=None, revision="fixed-revision").next_action == (
        "investigate_possible_regression"
    )
    assert _policy(db, version=None, revision=None).next_action == "inspect_fix_location"


@pytest.mark.parametrize(
    ("version", "before"),
    [
        ("1.0", "upgrade_to_known_release"),
        ("2.0", "investigate_possible_regression"),
        (None, "inspect_fix_location"),
    ],
)
def test_superseded_fix_cannot_drive_policy_at_any_coordinate(
    tmp_path: Path, version: str | None, before: str
) -> None:
    db = _private_db(tmp_path)
    _seed_issue(db)
    fix = _record(
        db,
        _payload(
            disposition="fixed",
            fixed_version="2.0",
            fixed_source="https://github.com/example/project/releases/tag/v2.0",
        ),
    )
    assert _policy(db, version=version).next_action == before
    _record(
        db,
        _payload(
            source_ref="https://github.com/example/project/issues/41#issuecomment-103",
            disposition="unclear",
            change={"kind": "supersedes", "prior_decision_ids": [fix.decision_id]},
        ),
    )
    result = _policy(db, version=version)
    assert result.state == "lead"
    assert result.fixed_source is None
    assert not any(
        entry.active for entry in result.timeline if entry.decision_id == fix.decision_id
    )


@pytest.mark.parametrize("starting_version", [1, 2, 3])
def test_schema_four_migration_preserves_every_earlier_row(
    tmp_path: Path, starting_version: int
) -> None:
    db = _private_db(tmp_path)
    _seed_issue(db)
    _record(db, _payload())
    connection = intake_db.open_intake_db(db)
    with intake_db.write_transaction(connection):
        connection.execute(
            "INSERT INTO observations (observation_id, submission_key, caller_hash, caller_json, "
            "receipt_json, accepted_at, title, observed_behavior, external_links_json) "
            "VALUES ('obs-1', 'key-1', 'hash', '{}', X'7B0A7D', 'now', 'title', 'private', '[]')"
        )
        connection.execute("INSERT INTO publishable_texts VALUES ('obs-1', 'public')")
        connection.execute("INSERT INTO issue_links VALUES ('issue-1', 'example/project', 41)")
        connection.execute(
            "INSERT INTO issue_applicability "
            "(id, issue_id, dependency_version, version_independent, evidence) "
            "VALUES ('scope-1', 'issue-1', '1.0', 0, 'synthetic')"
        )
        connection.execute(
            "INSERT INTO issue_guidance VALUES ('issue-1', 'known', 'Pin it', 'scope-1')"
        )
        connection.execute(
            "INSERT INTO authorization_events VALUES ('event-1', 'issue-1', 'now', 'yes', 'ref')"
        )
    connection.execute("PRAGMA foreign_keys = OFF")
    _set_legacy_schema(connection, starting_version)
    connection.execute("PRAGMA foreign_keys = ON")

    def snapshot() -> dict[str, list[tuple[object, ...]]]:
        return {
            str(name): sorted(connection.execute(f'SELECT * FROM "{name}"').fetchall(), key=repr)  # noqa: S608
            for (name,) in connection.execute(
                "SELECT name FROM sqlite_schema WHERE type='table' AND name NOT LIKE 'sqlite_%'"
            ).fetchall()
        }

    before = snapshot()
    filled = {name for name, rows in before.items() if rows}
    assert {"issues", "observations", "publishable_texts"} <= filled
    assert ("issue_links" in filled) is (starting_version >= 2)
    assert ("upstream_decisions" in filled) is (starting_version == 3)

    def fail(number: int) -> None:
        if number == 5:
            raise RuntimeError("injected migration fault")

    with pytest.raises(RuntimeError, match="injected"), intake_db.write_transaction(connection):
        intake_db.migrate_schema(connection, after_statement=fail)
    assert snapshot() == before

    with intake_db.write_transaction(connection):
        intake_db.migrate_schema(connection)
    after = snapshot()
    assert {name: after[name] for name in before} == before
    assert connection.execute("PRAGMA user_version").fetchone() == (4,)
    connection.close()
