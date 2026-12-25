"""Property controls for publication authority invariants."""

import dataclasses
import json
import os
import re
import shutil
import subprocess
import sys
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import pytest
from conftest import _GH_SCRIPT, current_policy_revision
from hypothesis import assume, given, settings
from hypothesis import strategies as st
from test_publication import (
    STRUCTURED_PUBLIC,
    _calls,
    _filing_db,
    _issue,
    _pin_patterns,
    _post_calls,
    _publication_db,
    _publish,
    _reproduction,
    _seed,
    _trusted_verifier,
)

from incedental import publication as publication_module
from incedental.authority import (
    AuthorityError,
    dismiss_duplicate_match,
    record_repository_policy,
    register_task_grant,
    resolve_authority,
    revoke_task_grant,
)
from incedental.decisions import PolicyResult
from incedental.github import RepositoryItem
from incedental.intake_db import initialize_schema, open_intake_db, write_transaction
from incedental.pii import patterns_digest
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
    for state in (*SEALED_STATES, "unverified"):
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
            if state == "unverified":
                db = _publication_db(root)
                connection = open_intake_db(db)
                with write_transaction(connection):
                    connection.execute("UPDATE publishable_texts SET text=?", (STRUCTURED_PUBLIC,))
                connection.close()
                stores[state] = db
                continue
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
    entry=st.sampled_from(("ensure", "publish", "link")),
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
            elif entry == "link":
                result = publication_module.link_issue(db, issue_id="issue-1", number=7)
            else:
                result = publication_module.publish_novel_issue(
                    db,
                    issue_id="issue-1",
                    initial_coverage=fold_duplicate_coverage(()),
                    final_search=lambda _scope: fold_duplicate_coverage(()),
                    profile_patterns=(),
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


_TOKENS = ("GH_TOKEN", "GITHUB_TOKEN", "GH_ENTERPRISE_TOKEN", "GITHUB_ENTERPRISE_TOKEN")


@contextmanager
def _private_case(stores: Mapping[str, Path], state: str) -> Iterator[tuple[Path, Path]]:
    """Copy one sealed store with its own offline gh, and point this process at the copy."""
    source = stores[state].parent.parent
    with TemporaryDirectory() as directory:
        root = Path(directory) / "case"
        shutil.copytree(source, root)
        fake_gh = root / "fake-gh"
        environment = {key: value for key, value in os.environ.items() if key not in _TOKENS}
        environment.update(PATH=str(fake_gh), INCEDENTAL_FAKE_GH=str(fake_gh))
        with patch.dict(os.environ, environment, clear=True):
            yield root / "private" / stores[state].name, fake_gh


def _query(db: Path, statement: str) -> list[tuple[object, ...]]:
    connection = open_intake_db(db)
    try:
        return [tuple(row) for row in connection.execute(statement).fetchall()]
    finally:
        connection.close()


def _lose_grant(db: Path, loss: str) -> None:
    connection = open_intake_db(db)
    try:
        with write_transaction(connection):
            grant_id = str(
                connection.execute(
                    "SELECT grant_id FROM task_grants WHERE revoked_at IS NULL"
                ).fetchone()[0]
            )
            if loss == "expired":
                now = datetime.now(UTC)
                connection.execute(
                    "UPDATE task_grants SET issued_at=?, expires_at=? WHERE grant_id=?",
                    (
                        (now - timedelta(hours=2)).isoformat(),
                        (now - timedelta(hours=1)).isoformat(),
                        grant_id,
                    ),
                )
    finally:
        connection.close()
    if loss == "revoked":
        revoke_task_grant(db, grant_id=grant_id, issuer="operator:test", reason_code="lost")


def _renew_grant(db: Path, reference: str) -> None:
    _lose_grant(db, "revoked")
    now = datetime.now(UTC)
    register_task_grant(
        db,
        issue_id="issue-1",
        repository="example-org/example-repo",
        action="immediate_remediation",
        issuer="operator:test",
        task_ref=reference,
        policy_revision=current_policy_revision(db, "issue-1"),
        issued_at=(now - timedelta(minutes=1)).isoformat(),
        expires_at=(now + timedelta(hours=1)).isoformat(),
    )


@settings(max_examples=40, deadline=None)
@given(
    state=st.sampled_from(("none", "prepared", "dispatching", "pending_reconciliation")),
    at=st.integers(min_value=0, max_value=7),
    loss=st.sampled_from(("revoked", "expired")),
    entry=st.sampled_from(("ensure", "publish")),
)
def test_grant_lost_during_a_github_call_ends_writes_and_contact(
    sealed_stores: Mapping[str, Path], state: str, at: int, loss: str, entry: str
) -> None:
    """A grant lost during any GitHub call ends all contact and permits no remediation."""
    # Calls each entry point makes when nothing is lost, so every example loses the grant.
    contacts = {"none": (5, 3), "prepared": (4, 3)}.get(state, (1, 1))
    at %= contacts[entry == "publish"]
    with _private_case(sealed_stores, state) as (db, fake_gh):
        real_run = subprocess.run
        started: list[int] = []
        lost_after: list[int] = []

        def run(*arguments: object, **keywords: object) -> object:
            completed = real_run(*arguments, **keywords)  # type: ignore[call-overload]
            started.append(1)
            if len(started) == at + 1:
                _lose_grant(db, loss)
                lost_after.append(len(_calls(fake_gh)))
            return completed

        with patch("incedental.github.subprocess.run", side_effect=run):
            if entry == "ensure":
                result = publication_module.ensure_issue(
                    db,
                    issue_id="issue-1",
                    profile_patterns=(),
                    caller_actor="agent:test",
                    caller_reference="request:test",
                )
            else:
                result = _publish(db, fake_gh)

        assert len(_post_calls(fake_gh)) <= 1
        assert lost_after, "every example must lose the grant during a call"
        assert _calls(fake_gh)[lost_after[0] :] == []
        assert result.remediation_authorized is False


@settings(max_examples=40, deadline=None)
@given(
    limit=st.integers(min_value=1, max_value=604800),
    age=st.integers(min_value=0, max_value=700000),
    approved=st.booleans(),
)
def test_verification_obeys_policy_sources_and_freshness(
    sealed_stores: Mapping[str, Path], limit: int, age: int, approved: bool
) -> None:
    """Proof is recorded only from an approved verifier inside the policy's freshness limit."""
    assume(abs(age - limit) > 30)
    with _private_case(sealed_stores, "unverified") as (db, _fake_gh):
        connection = open_intake_db(db)
        with write_transaction(connection):
            connection.execute(
                "UPDATE repository_policy_constraints SET verification_sources_json=?, "
                "verification_freshness_seconds=?",
                (json.dumps(["trusted-verifier" if approved else "another-verifier"]), limit),
            )
        connection.close()
        stamp = (datetime.now(UTC) - timedelta(seconds=age)).isoformat()
        started: list[str] = []

        def reproduce(
            scope: publication_module.InvestigationScope,
        ) -> tuple[publication_module.ReproductionResult, ...]:
            started.append(scope.issue_id)
            return tuple(
                dataclasses.replace(item, verified_at=stamp) for item in _reproduction(scope)
            )

        result = publication_module.investigate_novel_issue(
            db, issue_id="issue-1", verifier=_trusted_verifier(), reproduce=reproduce
        )

        recorded = _query(db, "SELECT 1 FROM verification_records")
        if not approved:
            assert (result.status, result.reason_code) == ("held", "verification_source_unapproved")
            assert started == []
            assert recorded == []
        elif age > limit:
            assert (result.status, result.reason_code) == ("held", "verification_stale")
            assert recorded == []
            assert _query(db, "SELECT status FROM investigation_claims") == [("abandoned",)]
        else:
            assert result.status == "verified"
            assert len(recorded) == 1


@settings(max_examples=30, deadline=None)
@given(
    state=st.sampled_from(("none", "prepared")),
    limit=st.integers(min_value=60, max_value=604800),
    age=st.integers(min_value=0, max_value=700000),
    approved=st.booleans(),
)
def test_only_proof_current_at_publication_is_posted(
    sealed_stores: Mapping[str, Path], state: str, limit: int, age: int, approved: bool
) -> None:
    """Recorded proof is posted only while its verifier is approved and its age is in bounds."""
    assume(abs(age - limit) > 50)
    with _private_case(sealed_stores, state) as (db, fake_gh):
        connection = open_intake_db(db)
        with write_transaction(connection):
            connection.execute(
                "UPDATE repository_policy_constraints SET verification_sources_json=?, "
                "verification_freshness_seconds=?",
                (json.dumps(["trusted-verifier" if approved else "another-verifier"]), limit),
            )
            connection.execute(
                "UPDATE verification_records SET verified_at=?",
                ((datetime.now(UTC) - timedelta(seconds=age)).isoformat(),),
            )
        connection.close()

        result = _publish(db, fake_gh)

        current = approved and age <= limit
        # An action prepared from the earlier record is bound to it, so it is retired.
        posted = current and state == "none"
        assert len(_post_calls(fake_gh)) == int(posted)
        assert result.remediation_authorized is posted
        if current and not posted:
            assert result.reason_code == "action_binding_changed"
        elif not current:
            assert result.reason_code == (
                "verification_stale" if approved else "verification_source_unapproved"
            )


@settings(max_examples=30, deadline=None)
@given(
    state=st.sampled_from(("none", "prepared")),
    start=st.integers(min_value=0, max_value=400),
    length=st.integers(min_value=3, max_value=24),
    supplied=st.booleans(),
)
def test_ensure_issue_never_posts_what_the_profile_forbids(
    sealed_stores: Mapping[str, Path], state: str, start: int, length: int, supplied: bool
) -> None:
    """Any profile pattern matching the public report blocks it, and so does a missing profile."""
    with _private_case(sealed_stores, state) as (db, fake_gh):
        body = publication_module.render_publication_report(db, issue_id="issue-1").body
        fragment = body[start % len(body) :][:length]
        assume(len(fragment) >= 3 and "\n" not in fragment and fragment.strip() == fragment)
        if supplied:
            _pin_patterns(db, (re.escape(fragment),))

        result = publication_module.ensure_issue(
            db,
            issue_id="issue-1",
            profile_patterns=(re.escape(fragment),) if supplied else None,
            caller_actor="agent:test",
            caller_reference="request:test",
        )

        assert result.reason_code == (
            "payload_screening_failed" if supplied else "screening_profile_required"
        )
        assert result.remediation_authorized is False
        assert _post_calls(fake_gh) == []
        assert _query(db, "SELECT 1 FROM publication_actions WHERE state != 'prepared'") == []


@settings(max_examples=30, deadline=None)
@given(steps=st.lists(st.sampled_from(("renew", "retry", "interrupt")), max_size=5))
def test_grant_renewal_never_strands_or_repeats_a_create(
    sealed_stores: Mapping[str, Path], steps: list[str]
) -> None:
    """Whatever mix of renewals, retries and interruptions came first, two retries file once."""
    with _private_case(sealed_stores, "none") as (db, fake_gh):
        for index, step in enumerate(steps):
            if step == "renew":
                _renew_grant(db, f"renewal-{index}")
            else:
                _publish(db, fake_gh, fault="after_prepare" if step == "interrupt" else None)
            assert len(_post_calls(fake_gh)) <= 1
        _publish(db, fake_gh)
        final = _publish(db, fake_gh)

        assert (final.disposition, final.number) == ("ready", 101)
        assert final.remediation_authorized is True
        assert len(_post_calls(fake_gh)) == 1
        assert _query(db, "SELECT state FROM publication_actions") == [("confirmed",)]
        assert len(_query(db, "SELECT 1 FROM publication_effects")) == 1


@settings(max_examples=10, deadline=None)
@given(renewals=st.integers(min_value=1, max_value=4))
def test_linked_issue_stays_reusable_across_grant_renewals(
    sealed_stores: Mapping[str, Path], renewals: int
) -> None:
    """Each renewed grant re-authorizes the same linked issue and adds no second effect."""
    with _private_case(sealed_stores, "unverified") as (db, fake_gh):
        connection = open_intake_db(db)
        with write_transaction(connection):
            connection.execute(
                "INSERT INTO issue_links VALUES ('issue-1', 'example-org/example-repo', 55)"
            )
        connection.close()
        linked = _issue(55)
        linked["body"] = "Attribution:\nIntroduced by: example-author\n"
        _seed(fake_gh, [linked])
        for index in range(renewals + 1):
            if index:
                _renew_grant(db, f"renewal-{index}")
            result = publication_module.ensure_issue(db, issue_id="issue-1")
            assert (result.disposition, result.outcome, result.number) == ("ready", "reused", 55)
            assert result.remediation_authorized is True

        assert len(_query(db, "SELECT 1 FROM publication_actions")) == renewals + 1
        assert len(_query(db, "SELECT 1 FROM publication_effects")) == 1
        assert _post_calls(fake_gh) == []


@settings(max_examples=60, deadline=None)
@given(index=st.integers(min_value=0, max_value=100), suffix=st.text(min_size=1, max_size=12))
def test_binding_retry_inventory_properties(
    sealed_stores: Mapping[str, Path], index: int, suffix: str
) -> None:
    """Changing any one field of a really prepared action changes its binding."""
    [(evidence, digest)] = _query(
        sealed_stores["prepared"],
        "SELECT match_evidence_json, binding_digest FROM publication_actions",
    )
    material = json.loads(str(evidence))
    field = sorted(material)[index % len(material)]
    value = material[field]
    material[field] = [*value, suffix] if isinstance(value, list) else [value, suffix]

    assert publication_module.publication_action_binding(material) != digest


_IDENTIFIER = st.from_regex(r"[A-Za-z][A-Za-z0-9]{1,8}([-_.][A-Za-z0-9]{2,8}){0,2}", fullmatch=True)


@settings(max_examples=100, deadline=None)
@given(
    code=st.none() | _IDENTIFIER,
    component=_IDENTIFIER,
    target=_IDENTIFIER,
    pick=st.integers(min_value=0, max_value=2),
    before=st.text(max_size=20),
    after=st.text(max_size=20),
)
def test_issue_naming_any_used_identifier_is_always_a_candidate(
    code: str | None, component: str, target: str, pick: int, before: str, after: str
) -> None:
    """Wording around an identifier never hides a possible duplicate."""
    identifiers = publication_module._duplicate_identifiers(
        "example/project", target=target, component=component, code=code
    )
    assert {component, *([code] if code else [])} <= set(identifiers)
    named = identifiers[pick % len(identifiers)]
    item = RepositoryItem(
        "example/project", 7, "issue", "open", "Report", f"{before} {named.upper()} {after}"
    )
    assert publication_module._candidate_matches(item, identifiers)


@settings(max_examples=40, deadline=None)
@given(
    steps=st.lists(
        st.sampled_from(("change", "replay", "grant", "stale_grant", "unbind")), max_size=8
    )
)
def test_a_grant_never_outlives_the_policy_it_was_issued_under(steps: list[str]) -> None:
    """Only a grant issued under the issue's current policy revision authorizes anything."""
    with TemporaryDirectory() as directory:
        db = Path(directory) / "private" / "intake.sqlite3"
        db.parent.mkdir(mode=0o700)
        _prepared_store(db)
        revision, live, now = 1, False, datetime.now(UTC)

        def grant(reference: str, reviewed: int) -> None:
            register_task_grant(
                db,
                issue_id=ISSUE_ID,
                repository=REPOSITORY,
                action="immediate_remediation",
                issuer="operator:test",
                task_ref=reference,
                policy_revision=f"property-policy-r{reviewed}",
                issued_at=(now - timedelta(minutes=1)).isoformat(),
                expires_at=(now + timedelta(hours=1)).isoformat(),
            )

        for index, step in enumerate(steps):
            if step == "grant" and not live:
                connection = open_intake_db(db)
                with write_transaction(connection):
                    # An unbound grant left by "unbind" would overlap; the operator revokes it.
                    connection.execute("UPDATE task_grants SET revoked_at='2026-01-01T00:00:00Z'")
                connection.close()
                grant(f"task-{index}", revision)
                live = True
            elif step == "stale_grant":
                with pytest.raises(AuthorityError):
                    grant(f"stale-{index}", revision - 1)
            elif step == "unbind":
                connection = open_intake_db(db)
                with write_transaction(connection):
                    connection.execute("DELETE FROM task_grant_policies")
                connection.close()
                live = False
            elif step != "grant":
                revision += step == "change"
                live = live and step == "replay"
                record_repository_policy(
                    db,
                    issue_id=ISSUE_ID,
                    repository=REPOSITORY,
                    ownership="personal",
                    filing_permitted=True,
                    commenting_permitted=False,
                    remediation_permitted=True,
                    destination=REPOSITORY,
                    rule_source="https://example.invalid/contributing",
                    rule_revision=f"property-policy-r{revision}",
                    template_required=False,
                    attribution_section="### Attribution",
                    attribution_fields={"Introduced by": "example-author"},
                )
            result = resolve_authority(db, issue_id=ISSUE_ID, immediate_remediation=True)
            assert (result.status == "authorized") is live


_HARMLESS = ("never-present-a", "never-present-b", "never-[0-9]+-present")


@settings(max_examples=30, deadline=None)
@given(
    state=st.sampled_from(("none", "prepared")),
    pinned=st.one_of(st.none(), st.lists(st.sampled_from(_HARMLESS), unique=True)),
    supplied=st.lists(st.sampled_from(_HARMLESS), unique=True),
)
def test_a_post_is_sent_only_under_the_pinned_screening_patterns(
    sealed_stores: Mapping[str, Path], state: str, pinned: list[str] | None, supplied: list[str]
) -> None:
    """A new post goes out only when the supplied patterns are the ones the policy pins."""
    with _private_case(sealed_stores, state) as (db, fake_gh):
        connection = open_intake_db(db)
        with write_transaction(connection):
            connection.execute("DELETE FROM repository_policy_screening")
            if pinned is not None:
                connection.execute(
                    "INSERT INTO repository_policy_screening "
                    "SELECT repository, policy_revision, ? FROM issue_destinations",
                    (patterns_digest(pinned),),
                )
        connection.close()

        result = publication_module.ensure_issue(
            db,
            issue_id="issue-1",
            profile_patterns=tuple(supplied),
            caller_actor="agent:test",
            caller_reference="request:test",
        )

        allowed = pinned is not None and set(pinned) == set(supplied)
        assert len(_post_calls(fake_gh)) == int(allowed)
        assert result.remediation_authorized is allowed
        if not allowed:
            assert result.reason_code == (
                "screening_patterns_unpinned" if pinned is None else "screening_patterns_mismatch"
            )


@settings(max_examples=30, deadline=None)
@given(
    state=st.sampled_from(("none", "prepared")),
    matching=st.sets(st.integers(min_value=1, max_value=6)),
    dismissed=st.sets(st.integers(min_value=1, max_value=6)),
)
def test_a_post_is_held_while_any_open_match_is_not_dismissed(
    sealed_stores: Mapping[str, Path], state: str, matching: set[int], dismissed: set[int]
) -> None:
    """Dismissals clear only the matches they name; any other open match still holds."""
    with _private_case(sealed_stores, state) as (db, fake_gh):
        _seed(fake_gh, [_issue(number, title="Build fails with E_MISSING") for number in matching])
        for number in dismissed:
            dismiss_duplicate_match(
                db,
                issue_id="issue-1",
                repository="example-org/example-repo",
                number=number,
                actor="operator:test",
                reason="different-failure",
            )

        result = publication_module.ensure_issue(
            db,
            issue_id="issue-1",
            profile_patterns=(),
            caller_actor="agent:test",
            caller_reference="request:test",
        )

        remaining = matching - dismissed
        assert len(_post_calls(fake_gh)) == int(not remaining)
        assert result.remediation_authorized is (not remaining)
        if remaining:
            assert result.number == min(remaining)
