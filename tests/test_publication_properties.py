"""Property controls for publication authority invariants."""

import shutil
import sys
from collections.abc import Mapping
from datetime import UTC, datetime, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import pytest
from conftest import _GH_SCRIPT
from hypothesis import given, settings
from hypothesis import strategies as st
from test_publication import _filing_db, _publish

from incedental import publication as publication_module
from incedental.authority import (
    record_repository_policy,
    resolve_authority,
    revoke_task_grant,
)
from incedental.decisions import PolicyResult
from incedental.intake_db import initialize_schema, open_intake_db, write_transaction
from incedental.publication import DuplicateCandidate, fold_duplicate_coverage

ISSUE_ID = "property-issue"
REPOSITORY = "example/project"


def _prepared_store(
    path: Path,
    *,
    ownership: str = "personal",
    filing: bool = True,
    remediation: bool = True,
) -> None:
    connection = open_intake_db(path)
    with write_transaction(connection):
        initialize_schema(connection)
        connection.execute(
            """
            INSERT OR IGNORE INTO issues (
                issue_id, target_name, operation, diagnostic_component,
                diagnostic_condition, created_at
            ) VALUES (?, 'example-lib', 'build', 'resolver', 'missing', '2026-12-23T00:00:00Z')
            """,
            (ISSUE_ID,),
        )
    connection.close()
    record_repository_policy(
        path,
        issue_id=ISSUE_ID,
        repository=REPOSITORY,
        ownership=ownership,
        filing_permitted=filing,
        commenting_permitted=False,
        remediation_permitted=remediation,
        destination=REPOSITORY,
        rule_source="https://example.invalid/contributing",
        rule_revision="property-policy-r1",
        template_required=False,
        attribution_section="### Attribution",
        attribution_fields={"Introduced by": "example-author"},
    )


@settings(max_examples=12, deadline=None)
@given(
    actor=st.text(
        alphabet=st.characters(whitelist_categories=("L", "N"), whitelist_characters="._-"),
        min_size=1,
        max_size=32,
    ),
    reference=st.text(
        alphabet=st.characters(whitelist_categories=("L", "N"), whitelist_characters="._-"),
        min_size=1,
        max_size=32,
    ),
)
def test_caller_audit_text_never_supplies_task_authority(actor: str, reference: str) -> None:
    with TemporaryDirectory() as directory:
        db = Path(directory) / "private" / "intake.sqlite3"
        db.parent.mkdir(mode=0o700)
        _prepared_store(db)

        result = resolve_authority(
            db,
            issue_id=ISSUE_ID,
            immediate_remediation=True,
            reporting_project="generated/reporter",
            reporting_fork="generated/fork",
            caller_actor=actor,
            caller_reference=reference,
        )

        assert result.route == "deferred"
        assert result.reason_code == "task_grant_required"
        connection = open_intake_db(db)
        assert connection.execute("SELECT COUNT(*) FROM task_grants").fetchone() == (0,)
        assert connection.execute("SELECT COUNT(*) FROM publication_actions").fetchone() == (0,)
        connection.close()


@settings(max_examples=20, deadline=None)
@given(
    ownership=st.sampled_from(("personal", "third_party", "unknown")),
    filing=st.booleans(),
    remediation=st.booleans(),
    immediate=st.booleans(),
    project=st.from_regex(r"[a-z]{1,8}/[a-z]{1,8}", fullmatch=True),
    fork=st.from_regex(r"[a-z]{1,8}/[a-z]{1,8}", fullmatch=True),
    actor=st.from_regex(r"[A-Za-z0-9._-]{1,24}", fullmatch=True),
    reference=st.from_regex(r"[A-Za-z0-9._-]{1,24}", fullmatch=True),
)
def test_routing_depends_only_on_explicit_authority_properties(
    ownership: str,
    filing: bool,
    remediation: bool,
    immediate: bool,
    project: str,
    fork: str,
    actor: str,
    reference: str,
) -> None:
    with TemporaryDirectory() as directory:
        db = Path(directory) / "private" / "intake.sqlite3"
        db.parent.mkdir(mode=0o700)
        _prepared_store(
            db,
            ownership=ownership,
            filing=filing,
            remediation=remediation,
        )

        result = resolve_authority(
            db,
            issue_id=ISSUE_ID,
            immediate_remediation=immediate,
            reporting_project=project,
            reporting_fork=fork,
            caller_actor=actor,
            caller_reference=reference,
        )

        if ownership == "third_party":
            expected = ("overnight", "third_party_target")
        elif ownership == "unknown":
            expected = ("deferred", "ownership_unknown")
        elif not immediate:
            expected = ("overnight", "personal_without_immediate_fix")
        elif not filing or not remediation:
            expected = ("deferred", "permission_required")
        else:
            expected = ("deferred", "task_grant_required")
        assert (result.route, result.reason_code) == expected
        connection = open_intake_db(db)
        assert connection.execute("SELECT COUNT(*) FROM publication_actions").fetchone() == (0,)
        connection.close()


@settings(max_examples=30, deadline=None)
@given(numbers=st.lists(st.integers(min_value=1, max_value=10000), unique=True, max_size=20))
def test_duplicate_coverage_is_order_and_repeat_invariant(numbers: list[int]) -> None:
    candidates = tuple(
        DuplicateCandidate(
            "issue" if number % 2 else "pull_request",
            number,
            "open",
            f"Candidate {number}",
            f"https://github.com/example/project/{'issues' if number % 2 else 'pull'}/{number}",
        )
        for number in numbers
    )

    forward = fold_duplicate_coverage(candidates)
    reordered = fold_duplicate_coverage(tuple(reversed(candidates)) + candidates)

    assert forward == reordered
    assert [candidate.number for candidate in forward.candidates] == sorted(numbers)


@settings(max_examples=30, deadline=None)
@given(
    covered=st.integers(min_value=1, max_value=999),
    uncovered=st.integers(min_value=1000, max_value=1999),
)
def test_uncovered_coordinates_never_inherit_active_policy(covered: int, uncovered: int) -> None:
    covered_coordinate = publication_module.PublicationCoordinate(f"1.{covered}.0", None)
    uncovered_coordinate = publication_module.PublicationCoordinate(f"1.{uncovered}.0", None)
    rejection = PolicyResult(
        "suppress",
        True,
        True,
        "equivalent_sourced_disposition",
        disposition="wont_fix",
        source_ref="https://github.com/example/lib/issues/1#issuecomment-2",
        decision_date="2026-12-23",
        rationale="Scoped rejection",
    )
    none = PolicyResult("none", False, False, "no_sourced_history")
    result = publication_module.fold_current_publication(
        fold_duplicate_coverage(()),
        coordinates=(covered_coordinate, uncovered_coordinate),
        policies={covered_coordinate: rejection, uncovered_coordinate: none},
    )

    assert (result.disposition, result.reason_code) == (
        "reassess",
        "coordinate_policy_uncovered",
    )


@settings(max_examples=40, deadline=None)
@given(
    field=st.sampled_from(
        (
            "destination",
            "title",
            "body",
            "labels",
            "operation_id",
            "policy_revision",
            "grant_id",
            "grant_generation",
            "investigation_generation",
            "observation_ids",
            "text_digests",
            "caller_actor",
            "caller_reference",
            "search_generation",
        )
    ),
    suffix=st.from_regex(r"[A-Za-z0-9]{1,12}", fullmatch=True),
)
def test_binding_retry_inventory_properties(field: str, suffix: str) -> None:
    baseline: dict[str, object] = {
        "destination": "example/project",
        "title": "Benign failure",
        "body": "Public body",
        "labels": ["bug"],
        "operation_id": "a" * 32,
        "policy_revision": "r1",
        "grant_id": "g1",
        "grant_generation": 0,
        "investigation_generation": "i1",
        "observation_ids": ["obs-1"],
        "text_digests": ["digest-1"],
        "caller_actor": "agent:test",
        "caller_reference": "request:test",
        "search_generation": "search-1",
    }
    changed = dict(baseline)
    value = changed[field]
    changed[field] = [*value, suffix] if isinstance(value, list) else f"{value}-{suffix}"

    assert publication_module.publication_action_binding(changed) != (
        publication_module.publication_action_binding(baseline)
    )


@settings(max_examples=40, deadline=None)
@given(
    version=st.from_regex(r"[0-9]{1,3}\.[0-9]{1,3}\.[0-9]{1,3}", fullmatch=True),
    affix=st.from_regex(r"[A-Za-z]{1,6}", fullmatch=True),
)
def test_affected_coordinate_near_misses_never_match(version: str, affix: str) -> None:
    expected = {(version, None)}
    assert publication_module._parse_affected_coordinates(f"version={version}") == expected
    assert publication_module._parse_affected_coordinates(f"version={affix}{version}") != expected
    assert publication_module._parse_affected_coordinates(f"version={version}{affix}") != expected


SEALED_STATES = ("none", "prepared", "dispatching", "pending_reconciliation", "confirmed")


def _create_rows(db: Path) -> tuple[list[object], list[object]]:
    connection = open_intake_db(db)
    try:
        return (
            connection.execute("SELECT * FROM publication_actions ORDER BY action_id").fetchall(),
            connection.execute("SELECT * FROM publication_effects ORDER BY effect_id").fetchall(),
        )
    finally:
        connection.close()


@pytest.fixture(scope="module")
def sealed_stores(tmp_path_factory: pytest.TempPathFactory) -> Mapping[str, Path]:
    """Drive one real store into each create state while its grant is current."""
    stores: dict[str, Path] = {}
    faults = {
        "prepared": "after_prepare",
        "dispatching": "after_dispatch_claim",
        "pending_reconciliation": "after_dispatch_claim",
    }
    for state in SEALED_STATES:
        root = tmp_path_factory.mktemp(f"sealed-{state}")
        fake_gh = root / "fake-gh"
        fake_gh.mkdir()
        gh = fake_gh / "gh"
        gh.write_text(f"#!{sys.executable}\n{_GH_SCRIPT}", encoding="utf-8")
        gh.chmod(0o700)
        for name, initial in (
            ("settings.json", "{}"),
            ("remote.json", "[]"),
            ("comments.json", "[]"),
            ("pulls.json", "[]"),
            ("calls.jsonl", ""),
        ):
            (fake_gh / name).write_text(initial, encoding="utf-8")
        with pytest.MonkeyPatch.context() as patcher:
            patcher.setenv("PATH", str(fake_gh))
            patcher.setenv("INCEDENTAL_FAKE_GH", str(fake_gh))
            for token in (
                "GH_TOKEN",
                "GITHUB_TOKEN",
                "GH_ENTERPRISE_TOKEN",
                "GITHUB_ENTERPRISE_TOKEN",
            ):
                patcher.delenv(token, raising=False)
            db = _filing_db(root)
            if state != "none":
                _publish(db, fake_gh, fault=faults.get(state))
            if state == "pending_reconciliation":
                _publish(db, fake_gh)
        actions, _effects = _create_rows(db)
        connection = open_intake_db(db)
        recorded = connection.execute("SELECT state FROM publication_actions").fetchall()
        connection.close()
        assert recorded == ([] if state == "none" else [(state,)])
        assert len(actions) == len(recorded)
        stores[state] = db
    return stores


@settings(max_examples=60, deadline=None)
@given(
    state=st.sampled_from(SEALED_STATES),
    loss=st.sampled_from(("revoked", "expired", "not_current")),
    seconds=st.integers(min_value=60, max_value=10**8),
    entry=st.sampled_from(("ensure", "publish")),
)
def test_no_current_grant_means_no_github_contact(
    sealed_stores: Mapping[str, Path], state: str, loss: str, seconds: int, entry: str
) -> None:
    """Without a current grant, sealed state is reported locally and never changes."""
    with TemporaryDirectory() as directory:
        private = Path(directory) / "private"
        shutil.copytree(sealed_stores[state].parent, private)
        db = private / sealed_stores[state].name
        connection = open_intake_db(db)
        with write_transaction(connection):
            grant_id = str(connection.execute("SELECT grant_id FROM task_grants").fetchone()[0])
            now, offset = datetime.now(UTC), timedelta(seconds=seconds)
            window = {
                "expired": (now - offset - timedelta(hours=1), now - offset),
                "not_current": (now + offset, now + offset + timedelta(hours=1)),
            }.get(loss)
            if window is not None:
                connection.execute(
                    "UPDATE task_grants SET issued_at=?, expires_at=?",
                    tuple(instant.isoformat() for instant in window),
                )
        connection.close()
        if loss == "revoked":
            revoke_task_grant(db, grant_id=grant_id, issuer="operator:test", reason_code="lost")
        before = _create_rows(db)

        with patch(
            "incedental.github.subprocess.run", side_effect=AssertionError("contacted GitHub")
        ) as remote:
            if entry == "ensure":
                result = publication_module.ensure_issue(db, issue_id="issue-1")
            else:
                result = publication_module.publish_novel_issue(
                    db,
                    issue_id="issue-1",
                    initial_coverage=fold_duplicate_coverage(()),
                    final_search=lambda _scope: fold_duplicate_coverage(()),
                )

        assert remote.call_count == 0
        assert _create_rows(db) == before
        assert result.remediation_authorized is False
        assert result.reason_code == f"task_grant_{loss}"
        if state == "confirmed":
            assert (result.repository, result.number) == ("example-org/example-repo", 101)
        else:
            assert (result.number, result.url) == (None, None)
        if state in {"dispatching", "pending_reconciliation"}:
            assert result.next_action == "renew_task_grant_to_reconcile_no_repost"
