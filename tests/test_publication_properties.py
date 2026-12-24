"""Property controls for publication authority invariants."""

from pathlib import Path
from tempfile import TemporaryDirectory

from hypothesis import given, settings
from hypothesis import strategies as st

from incedental import publication as publication_module
from incedental.authority import record_repository_policy, resolve_authority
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
