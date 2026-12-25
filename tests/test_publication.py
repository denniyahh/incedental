"""Typed issue/PR inventory and duplicate-coverage controls."""

import hashlib
import json
import threading
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import cast

import pytest
from conftest import current_policy_revision

from incedental import authority, github, publication
from incedental.config import load_profile
from incedental.decisions import PolicyResult
from incedental.github import Issue
from incedental.intake_db import initialize_schema, open_intake_db, write_transaction
from incedental.pii import patterns_digest
from incedental.template import render_template, template_output

REPOSITORY = "example-org/example-repo"


@pytest.fixture(autouse=True)
def _production_inventory_uses_fake_gh(fake_gh: Path) -> None:
    """Every investigation path uses the real typed adapter against fake GitHub."""


def _issue(
    number: int, *, state: str = "open", title: str = "Parser missing field"
) -> dict[str, object]:
    return {
        "number": number,
        "state": state,
        "html_url": f"https://github.com/{REPOSITORY}/issues/{number}",
        "title": title,
        "body": "The parser drops a required field",
    }


def _pull(
    number: int,
    *,
    state: str = "open",
    title: str = "Fix parser field",
    body: str = "The parser field fix",
) -> dict[str, object]:
    return {
        "number": number,
        "state": state,
        "html_url": f"https://github.com/{REPOSITORY}/pull/{number}",
        "title": title,
        "body": body,
        "pull_request": {},
    }


def _pull_detail(number: int, *, merged: bool = False) -> dict[str, object]:
    return {
        "number": number,
        "state": "closed" if merged else "open",
        "html_url": f"https://github.com/{REPOSITORY}/pull/{number}",
        "title": "Fix parser field",
        "body": "The parser field fix",
        "merged_at": "2026-12-23T00:00:00Z" if merged else None,
    }


def _seed(root: Path, rows: list[dict[str, object]], *, first: object | None = None) -> None:
    (root / "remote.json").write_text(json.dumps(rows), encoding="utf-8")
    settings = {} if first is None else {"first_page": first}
    (root / "settings.json").write_text(json.dumps(settings), encoding="utf-8")


def _seed_pulls(root: Path, *rows: dict[str, object]) -> None:
    (root / "pulls.json").write_text(json.dumps(rows), encoding="utf-8")


def _calls(root: Path) -> list[tuple[list[str], str]]:
    return [
        cast(tuple[list[str], str], json.loads(line))
        for line in (root / "calls.jsonl").read_text().splitlines()
    ]


def _settings(root: Path, **values: object) -> None:
    (root / "settings.json").write_text(json.dumps(values), encoding="utf-8")


def test_repository_inventory_keeps_open_closed_issue_and_pull_rows(fake_gh: Path) -> None:
    _seed(
        fake_gh,
        [_issue(4, state="closed"), _pull(5, state="closed")],
        first=[_issue(1), _pull(2)],
    )
    _seed_pulls(fake_gh, _pull_detail(2), _pull_detail(5, merged=True))
    inventory = getattr(github, "list_repository_items", github.list_issues)(REPOSITORY)

    observed = [
        (getattr(item, "kind", "issue"), item.number, item.state, item.url) for item in inventory
    ]
    assert observed == [
        ("issue", 1, "open", f"https://github.com/{REPOSITORY}/issues/1"),
        ("pull_request", 2, "open", f"https://github.com/{REPOSITORY}/pull/2"),
        ("issue", 4, "closed", f"https://github.com/{REPOSITORY}/issues/4"),
        ("pull_request", 5, "closed", f"https://github.com/{REPOSITORY}/pull/5"),
    ]


def test_legacy_list_issues_still_filters_pull_rows(fake_gh: Path) -> None:
    _seed(fake_gh, [_pull(5), _issue(4, state="closed")], first=[_issue(1), _pull(2)])

    issues = github.list_issues(REPOSITORY)

    assert issues == (
        Issue(REPOSITORY, 1, "open", "Parser missing field", "The parser drops a required field"),
        Issue(
            REPOSITORY,
            4,
            "closed",
            "Parser missing field",
            "The parser drops a required field",
        ),
    )


def test_inventory_adjacency_empty_and_ordering(fake_gh: Path) -> None:
    adjacent = [_issue(11), _issue(10), _pull(12)]
    _seed_pulls(fake_gh, _pull_detail(12))
    _seed(fake_gh, adjacent)
    first = publication.discover_duplicate_candidates(REPOSITORY, terms=("parser", "field"))
    _seed(fake_gh, list(reversed(adjacent)), first=[adjacent[1]])
    reordered = publication.discover_duplicate_candidates(REPOSITORY, terms=("parser", "field"))
    assert first == reordered
    assert [candidate.number for candidate in first.candidates] == [10, 11, 12]

    _seed(fake_gh, [])
    complete_empty = publication.discover_duplicate_candidates(REPOSITORY, terms=("novel",))
    _settings(fake_gh, incomplete=True)
    incomplete_empty = publication.discover_duplicate_candidates(REPOSITORY, terms=("novel",))
    assert (complete_empty.complete, complete_empty.disposition) == (True, "novel")
    assert (incomplete_empty.complete, incomplete_empty.disposition) == (False, "deferred")


@pytest.mark.parametrize("fault", ["conflict", "discriminator", "page", "transport"])
def test_inventory_conflict_or_malformed_page_is_incomplete(fake_gh: Path, fault: str) -> None:
    row = _issue(1)
    if fault == "conflict":
        _seed(fake_gh, [{**row, "state": "closed"}], first=[row])
    elif fault == "discriminator":
        _seed(fake_gh, [{**_pull(2), "pull_request": "not-an-object"}])
    elif fault == "page":
        _seed(fake_gh, [])
        _settings(fake_gh, incomplete=True)
    else:
        _seed(fake_gh, [])
        _settings(fake_gh, api_fail=True)

    result = publication.discover_duplicate_candidates(REPOSITORY, terms=("parser",))

    assert result.complete is False
    assert result.disposition == "deferred"
    assert result.candidates == ()
    assert result.reason_code in {
        "gh_conflicting_listing",
        "gh_invalid_issue",
        "gh_incomplete_listing",
        "gh_failed",
    }


@pytest.mark.parametrize("merged", [False, True], ids=["open", "merged"])
def test_pull_candidate_never_qualifies_as_issue(fake_gh: Path, merged: bool) -> None:
    matching = _pull(7, state="closed" if merged else "open")
    unrelated = _pull(8, title="Unrelated documentation", body="Documentation wording only")
    _seed(fake_gh, [unrelated, matching])
    _seed_pulls(fake_gh, _pull_detail(7, merged=merged), _pull_detail(8))

    result = publication.discover_duplicate_candidates(REPOSITORY, terms=("parser", "field"))

    assert result.complete is True
    assert result.disposition == "pending"
    assert [(item.kind, item.number, item.state) for item in result.candidates] == [
        ("pull_request", 7, "merged" if merged else "open")
    ]
    assert result.qualifying_issue is None
    pull_endpoints = [
        call[0][-1]
        for call in _calls(fake_gh)
        if str(call[0][-1]).startswith(f"repos/{REPOSITORY}/pulls/")
    ]
    assert pull_endpoints == [f"repos/{REPOSITORY}/pulls/7"]


def _policy(
    state: str = "none",
    *,
    suppress: bool = False,
    applicable: bool = False,
    rationale: str | None = None,
    fixed_version: str | None = None,
) -> PolicyResult:
    return PolicyResult(
        state,
        suppress,
        applicable,
        "test-policy",
        disposition="fixed" if state == "fixed" else "wont_fix" if suppress else None,
        source_ref="https://github.com/example/lib/issues/1#issuecomment-2" if applicable else None,
        decision_date="2026-12-23" if applicable else None,
        rationale=rationale,
        fixed_version=fixed_version,
    )


def _coordinate(version: str, revision: str | None = None) -> publication.PublicationCoordinate:
    return publication.PublicationCoordinate(version, revision)


def _coverage(
    *candidates: publication.DuplicateCandidate, complete: bool = True
) -> publication.DuplicateCoverage:
    return (
        publication.fold_duplicate_coverage(candidates)
        if complete
        else publication.DuplicateCoverage(False, "deferred", reason_code="gh_incomplete_listing")
    )


def test_open_issue_reuses_and_closed_issue_requires_policy() -> None:
    coordinate = _coordinate("1.0.0")
    open_result = publication.fold_current_publication(
        _coverage(publication.DuplicateCandidate("issue", 4, "open", "match", "url")),
        coordinates=(coordinate,),
        policies={coordinate: _policy()},
    )
    closed_result = publication.fold_current_publication(
        _coverage(publication.DuplicateCandidate("issue", 4, "closed", "match", "url")),
        coordinates=(coordinate,),
        policies={coordinate: _policy()},
    )
    assert open_result.disposition == "reuse"
    assert (closed_result.disposition, closed_result.reason_code) == (
        "pending",
        "closed_issue_requires_policy",
    )


def test_applicable_rejection_suppresses_and_uncovered_coordinates_reassess() -> None:
    assert hasattr(publication, "fold_current_publication"), (
        "current coordinate policy fold missing"
    )
    covered = _coordinate("1.0.0")
    uncovered = _coordinate("2.0.0")
    rejection = _policy(suppress=True, applicable=True, rationale="Maintainer rejected this scope")
    covered_result = publication.fold_current_publication(
        _coverage(), coordinates=(covered,), policies={covered: rejection}
    )
    changed = publication.fold_current_publication(
        _coverage(),
        coordinates=(covered, uncovered),
        policies={covered: rejection, uncovered: _policy()},
    )
    assert (covered_result.disposition, covered_result.rationale) == (
        "suppress",
        "Maintainer rejected this scope",
    )
    assert (changed.disposition, changed.reason_code) == (
        "reassess",
        "coordinate_policy_uncovered",
    )
    assert changed.rationale == "Maintainer rejected this scope"


def test_occurrence_coordinate_disagreement_defers() -> None:
    first, second = _coordinate("1.0.0"), _coordinate("2.0.0")
    result = publication.fold_current_publication(
        _coverage(),
        coordinates=(first, second),
        policies={
            first: _policy(suppress=True, applicable=True, rationale="Scoped rejection"),
            second: _policy("await_material_evidence", applicable=True),
        },
    )
    assert (result.disposition, result.reason_code) == (
        "pending",
        "coordinate_policy_conflict",
    )


def test_pull_evidence_requires_issue_or_applicable_released_fix() -> None:
    coordinate = _coordinate("1.0.0")
    open_pull = _coverage(publication.DuplicateCandidate("pull_request", 9, "open", "fix", "url"))
    merged_pull = _coverage(
        publication.DuplicateCandidate("pull_request", 9, "merged", "fix", "url")
    )
    assert (
        publication.fold_current_publication(
            open_pull, coordinates=(coordinate,), policies={coordinate: _policy()}
        ).disposition
        == "pending"
    )
    fixed = publication.fold_current_publication(
        merged_pull,
        coordinates=(coordinate,),
        policies={coordinate: _policy("fixed", applicable=True, fixed_version="2.0.0")},
    )
    assert (fixed.disposition, fixed.reason_code) == ("fixed_coverage", "released_fix_covers")
    closed = _coverage(publication.DuplicateCandidate("issue", 9, "closed", "fix", "url"))
    closed_fixed = publication.fold_current_publication(
        closed,
        coordinates=(coordinate,),
        policies={coordinate: _policy("fixed", applicable=True, fixed_version="2.0.0")},
    )
    assert (closed_fixed.disposition, closed_fixed.reason_code) == (
        "fixed_coverage",
        "released_fix_covers",
    )


def _publication_db(tmp_path: Path, *, public_rows: int = 1) -> Path:
    db = tmp_path / "private" / "intake.sqlite3"
    db.parent.mkdir(mode=0o700)
    connection = open_intake_db(db)
    with write_transaction(connection):
        initialize_schema(connection)
        connection.execute(
            "INSERT INTO issues VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                "issue-1",
                "example-lib",
                "python",
                "build",
                "resolver",
                "missing artifact",
                "E_MISSING",
                "1.0.0",
                None,
                "2026-12-23T00:00:00Z",
            ),
        )
        for index in range(1, public_rows + 1):
            observation_id = f"obs-{index}"
            connection.execute(
                """
                INSERT INTO observations (
                    observation_id, submission_key, caller_hash, caller_json, receipt_json,
                    issue_id, accepted_at, title, observed_behavior, external_links_json,
                    dependency_version, target_name, target_ecosystem
                ) VALUES (?, ?, 'hash', '{}', X'7B7D', 'issue-1', 'now', ?, ?, '[]',
                          '1.0.0', 'example-lib', 'python')
                """,
                (
                    observation_id,
                    f"key-{index}",
                    f"Private title {index}",
                    f"Private detail {index}",
                ),
            )
            connection.execute(
                "INSERT INTO publishable_texts VALUES (?, ?)",
                (observation_id, "Public benign reproduction"),
            )
    connection.close()
    authority.record_repository_policy(
        db,
        issue_id="issue-1",
        repository=REPOSITORY,
        ownership="personal",
        filing_permitted=True,
        commenting_permitted=False,
        remediation_permitted=True,
        destination=REPOSITORY,
        rule_source="https://example.invalid/contributing",
        rule_revision="policy-filing-r1",
        template_required=False,
        attribution_section="Attribution:",
        attribution_fields={"Introduced by": "example-author"},
        no_template_rule=True,
        screening_digest=patterns_digest(()),
    )
    now = datetime.now(UTC)
    authority.register_task_grant(
        db,
        issue_id="issue-1",
        repository=REPOSITORY,
        action="immediate_remediation",
        issuer="operator:pytest",
        task_ref="filing-task",
        policy_revision=current_policy_revision(db, "issue-1"),
        issued_at=(now - timedelta(minutes=1)).isoformat(),
        expires_at=(now + timedelta(hours=1)).isoformat(),
    )
    return db


def _trusted_verifier(
    coverage: publication.DuplicateCoverage | None = None,
) -> publication.TrustedVerifier:
    del coverage
    return publication.TrustedVerifier("trusted-verifier")


def _reproduction(
    scope: publication.InvestigationScope,
) -> tuple[publication.ReproductionResult, ...]:
    coordinate = scope.coordinates[0]
    sources = scope.sources_by_coordinate[coordinate]
    return (
        publication.ReproductionResult(
            coordinate,
            tuple(source.observation_id for source in sources),
            tuple(source.text_digest for source in sources),
            "run:immutable:1",
            datetime.now(UTC).isoformat(),
            "artifact resolves",
            "artifact remains missing",
            "reproduced",
        ),
    )


def test_canonical_issue_shares_findings_without_merging_evidence(tmp_path: Path) -> None:
    db = _publication_db(tmp_path)
    starts = 0
    lock = threading.Lock()
    callers = threading.Barrier(2)

    def reproduce(
        scope: publication.InvestigationScope,
    ) -> tuple[publication.ReproductionResult, ...]:
        nonlocal starts
        with lock:
            starts += 1
        time.sleep(0.1)
        return _reproduction(scope)

    def run() -> publication.InvestigationResult:
        callers.wait()
        return publication.investigate_novel_issue(
            db, issue_id="issue-1", verifier=_trusted_verifier(), reproduce=reproduce
        )

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = tuple(pool.map(lambda _index: run(), range(2)))
    assert starts == 1
    assert {result.status for result in results} <= {"verified", "in_progress", "shared"}
    connection = open_intake_db(db)
    assert connection.execute("SELECT COUNT(*) FROM investigation_claims").fetchone() == (1,)
    assert connection.execute("SELECT COUNT(*) FROM verification_records").fetchone() == (1,)
    connection.close()


@pytest.mark.parametrize(
    "coverage",
    [
        _coverage(publication.DuplicateCandidate("issue", 1, "open", "match", "url")),
        _coverage(publication.DuplicateCandidate("pull_request", 2, "open", "match", "url")),
        publication.DuplicateCoverage(False, "deferred", reason_code="gh_incomplete_listing"),
    ],
)
def test_preflight_gates_verifier_start(
    tmp_path: Path, fake_gh: Path, coverage: publication.DuplicateCoverage
) -> None:
    db = _publication_db(tmp_path)
    if not coverage.complete:
        _settings(fake_gh, incomplete=True)
    elif coverage.candidates and coverage.candidates[0].kind == "issue":
        _seed(fake_gh, [_issue(1, title="Build fails with E_MISSING")])
    elif coverage.candidates:
        _seed(fake_gh, [_pull(2, title="Missing resolver fix")])
        _seed_pulls(fake_gh, _pull_detail(2))
    starts = 0

    def reproduce(
        _scope: publication.InvestigationScope,
    ) -> tuple[publication.ReproductionResult, ...]:
        nonlocal starts
        starts += 1
        return ()

    result = publication.investigate_novel_issue(
        db, issue_id="issue-1", verifier=_trusted_verifier(coverage), reproduce=reproduce
    )
    assert result.status == "held"
    assert starts == 0


def test_stale_investigation_cannot_complete(tmp_path: Path, fake_gh: Path) -> None:
    db = _publication_db(tmp_path)
    verifier = publication.TrustedVerifier("trusted-verifier")
    claimed = publication.claim_novel_investigation(db, issue_id="issue-1", verifier=verifier)
    assert claimed.owner_token is not None
    assert claimed.claim_id is not None
    assert claimed.generation is not None
    with pytest.raises(publication.PublicationError, match="investigation_owner_mismatch"):
        publication.record_publication_verification(
            db,
            claim_id=claimed.claim_id,
            owner_token=f"{claimed.owner_token}-wrong",
            generation=claimed.generation,
            results=(),
            verifier=verifier,
        )
    _seed(fake_gh, [_issue(99, title="Build fails with E_MISSING")])
    with pytest.raises(publication.PublicationError, match="investigation_preflight_changed"):
        publication.record_publication_verification(
            db,
            claim_id=claimed.claim_id,
            owner_token=claimed.owner_token,
            generation=claimed.generation,
            results=(),
            verifier=verifier,
        )
    connection = open_intake_db(db)
    assert connection.execute(
        "SELECT status FROM investigation_claims WHERE claim_id = ?", (claimed.claim_id,)
    ).fetchone() == ("claimed",)
    connection.close()


def test_novel_requires_verified_evidence_for_every_coordinate(tmp_path: Path) -> None:
    db = _publication_db(tmp_path)
    missing = publication.investigate_novel_issue(
        db, issue_id="issue-1", verifier=_trusted_verifier(), reproduce=lambda _scope: ()
    )
    assert (missing.status, missing.reason_code) == ("held", "verification_scope_incomplete")
    assert publication.select_publication_evidence(db, issue_id="issue-1").status == "held"
    connection = open_intake_db(db)
    assert connection.execute(
        "SELECT status FROM investigation_claims WHERE issue_id='issue-1'"
    ).fetchone() == ("abandoned",)
    connection.close()
    unchanged = publication.claim_novel_investigation(
        db, issue_id="issue-1", verifier=_trusted_verifier()
    )
    assert (unchanged.status, unchanged.reason_code) == (
        "held",
        "investigation_abandoned",
    )
    connection = open_intake_db(db)
    with write_transaction(connection):
        connection.execute(
            "UPDATE publishable_texts SET text=text || ' materially changed' "
            "WHERE observation_id='obs-1'"
        )
    connection.close()
    changed = publication.claim_novel_investigation(
        db, issue_id="issue-1", verifier=_trusted_verifier()
    )
    assert changed.status == "claimed"


def test_affected_coordinate_parser_requires_exact_documented_tokens() -> None:
    assert publication._parse_affected_coordinates("version=1.2.3") == {("1.2.3", None)}
    assert publication._parse_affected_coordinates("revision=abc123") == {(None, "abc123")}
    assert publication._parse_affected_coordinates("version=1.2.3, revision=abc123") == {
        ("1.2.3", "abc123")
    }
    assert publication._parse_affected_coordinates("version=11.2.3") != {("1.2.3", None)}
    for invalid in (
        "version=1.2.3 unrelated",
        "version=1.2.3, other=abc123",
        "version=1.2.3, version=1.2.3",
    ):
        with pytest.raises(publication.PublicationError, match="affected_coordinate_invalid"):
            publication._parse_affected_coordinates(invalid)


def test_publishable_selection_respects_observation_identity(tmp_path: Path) -> None:
    db = _publication_db(tmp_path, public_rows=2)
    result = publication.investigate_novel_issue(
        db, issue_id="issue-1", verifier=_trusted_verifier(), reproduce=_reproduction
    )
    assert result.status == "verified"
    selected = publication.select_publication_evidence(db, issue_id="issue-1")
    assert selected.status == "ready"
    assert selected.content == ("Public benign reproduction",)
    assert selected.observation_ids == ("obs-1", "obs-2")

    connection = open_intake_db(db)
    with write_transaction(connection):
        connection.execute(
            "UPDATE publishable_texts SET text = 'changed public text' WHERE observation_id='obs-1'"
        )
    connection.close()
    assert publication.select_publication_evidence(db, issue_id="issue-1").reason_code == (
        "publishable_text_changed"
    )


def test_private_fields_never_supply_publishable_content(tmp_path: Path) -> None:
    db = _publication_db(tmp_path)
    publication.investigate_novel_issue(
        db, issue_id="issue-1", verifier=_trusted_verifier(), reproduce=_reproduction
    )
    before = publication.select_publication_evidence(db, issue_id="issue-1")
    connection = open_intake_db(db)
    with write_transaction(connection):
        connection.execute(
            "UPDATE observations SET title='different private title', "
            "observed_behavior='different private detail' WHERE issue_id='issue-1'"
        )
    connection.close()
    after = publication.select_publication_evidence(db, issue_id="issue-1")
    assert before == after


STRUCTURED_PUBLIC = """Title: Benign artifact resolution failure
Affected: version=1.0.0
Steps: Run the synthetic resolver once
Expected: artifact resolves
Actual: artifact remains missing
Attribution:
Introduced by: example-author
"""


def _filing_db(tmp_path: Path) -> Path:
    db = _publication_db(tmp_path)
    connection = open_intake_db(db)
    with write_transaction(connection):
        connection.execute(
            "UPDATE publishable_texts SET text=? WHERE observation_id='obs-1'",
            (STRUCTURED_PUBLIC,),
        )
    connection.close()
    verified = publication.investigate_novel_issue(
        db, issue_id="issue-1", verifier=_trusted_verifier(), reproduce=_reproduction
    )
    assert verified.status == "verified"
    return db


def _screening_profile(root: Path, patterns: tuple[str, ...] = ("never-present-canary",)) -> Path:
    """Write an operator profile whose only role here is to supply screening patterns."""
    path = root / "screening-profile.json"
    path.write_text(
        json.dumps(
            {
                "name": "example-project",
                "log_path": str(root / "incidents.md"),
                "upstream_repo": REPOSITORY,
                "fork_repo": "example-user/example-repo",
                "local_checkout": str(root / "checkout"),
                "base_ref": "upstream/next",
                "issue_template": ".github/ISSUE_TEMPLATE/bug_report.yml",
                "fork_labels": {
                    "default": ["dogfooding"],
                    "bug": ["bug", "ready-to-fix"],
                    "enhancement": ["enhancement", "ready-to-fix"],
                    "needs_repro": ["bug", "needs-repro"],
                },
                "pii_patterns": list(patterns),
                "min_version_for_active": "1.22.0",
                "fields": {
                    "status": "Status",
                    "version": "Version",
                    "component": "Produced by",
                    "artifact": "Artifact",
                    "summary": "What was wrong",
                    "evidence": "Evidence",
                    "recurrence": "Recurrence",
                },
            }
        ),
        encoding="utf-8",
    )
    return path


def _pin_patterns(db: Path, patterns: tuple[str, ...]) -> None:
    """Point the recorded policy at other screening patterns without a new revision."""
    connection = open_intake_db(db)
    with write_transaction(connection):
        connection.execute(
            "UPDATE repository_policy_screening SET patterns_digest=?", (patterns_digest(patterns),)
        )
    connection.close()


def _post_calls(root: Path) -> list[tuple[list[str], str]]:
    return [call for call in _calls(root) if call[0][:2] == ["issue", "create"]]


def _publish(
    db: Path,
    fake_gh: Path,
    *,
    final: publication.DuplicateCoverage | None = None,
    patterns: tuple[str, ...] = (),
    fault: str | None = None,
) -> publication.PublicationResult:
    return publication.publish_novel_issue(
        db,
        issue_id="issue-1",
        initial_coverage=publication.fold_duplicate_coverage(()),
        final_search=lambda _scope: final or publication.fold_duplicate_coverage(()),
        profile_patterns=patterns,
        caller_actor="agent:test",
        caller_reference="request:test",
        fault=fault,
    )


def test_exact_binding_invalidates_each_material_mutation(tmp_path: Path, fake_gh: Path) -> None:
    db = _filing_db(tmp_path)
    _publish(db, fake_gh, fault="after_prepare")
    connection = open_intake_db(db)
    evidence, digest = connection.execute(
        "SELECT match_evidence_json, binding_digest FROM publication_actions"
    ).fetchone()
    connection.close()
    material = json.loads(str(evidence))

    assert set(material) == {
        "attribution_fields",
        "attribution_section",
        "body",
        "caller_actor",
        "caller_reference",
        "destination",
        "grant_expiry",
        "grant_generation",
        "grant_id",
        "grant_issuer",
        "grant_scope",
        "investigation_generation",
        "investigation_id",
        "labels",
        "no_template_rule",
        "observation_ids",
        "operation_id",
        "policy_revision",
        "policy_validity",
        "search_generation",
        "template_digest",
        "template_fields",
        "template_profile",
        "text_digests",
        "title",
        "transport",
        "verification",
    }
    assert publication.publication_action_binding(material) == digest
    for key, value in material.items():
        assert publication.publication_action_binding({**material, key: [value]}) != digest


def test_grant_freshness_blocks_remote_and_final_remediation_handoff(
    tmp_path: Path, fake_gh: Path
) -> None:
    db = _filing_db(tmp_path)
    connection = open_intake_db(db)
    grant_id = str(connection.execute("SELECT grant_id FROM task_grants").fetchone()[0])
    connection.close()
    authority.revoke_task_grant(
        db, grant_id=grant_id, issuer="operator:pytest", reason_code="cancelled"
    )
    denied = _publish(db, fake_gh)
    assert denied.remediation_authorized is False
    assert _post_calls(fake_gh) == []

    after_root = tmp_path / "after-effect"
    after_root.mkdir()
    after_db = _filing_db(after_root)
    created = _publish(after_db, fake_gh)
    assert created.outcome == "created"
    connection = open_intake_db(after_db)
    after_grant = str(connection.execute("SELECT grant_id FROM task_grants").fetchone()[0])
    connection.close()
    authority.revoke_task_grant(
        after_db,
        grant_id=after_grant,
        issuer="operator:pytest",
        reason_code="cancelled_after_effect",
    )
    retained = _publish(after_db, fake_gh)
    assert retained.number == created.number
    assert retained.remediation_authorized is False
    assert retained.reason_code == "task_grant_revoked"
    assert len(_post_calls(fake_gh)) == 1


def test_confirmed_effect_without_grant_returns_local_identity_only(
    tmp_path: Path, fake_gh: Path
) -> None:
    db = _filing_db(tmp_path)
    created = _publish(db, fake_gh)
    calls_before = tuple(_calls(fake_gh))
    connection = open_intake_db(db)
    grant_id = str(connection.execute("SELECT grant_id FROM task_grants").fetchone()[0])
    connection.close()
    authority.revoke_task_grant(
        db, grant_id=grant_id, issuer="operator:pytest", reason_code="confirmed-local"
    )

    local = publication.ensure_issue(db, issue_id="issue-1")

    assert (local.number, local.url) == (created.number, created.url)
    assert local.remediation_authorized is False
    assert local.reason_code == "task_grant_revoked"
    assert local.attribution_status == "not_checked"
    assert tuple(_calls(fake_gh)) == calls_before


def test_pending_effect_without_grant_is_local_until_renewed(tmp_path: Path, fake_gh: Path) -> None:
    db = _filing_db(tmp_path)
    pending = _publish(db, fake_gh, fault="after_dispatch_claim")
    assert pending.reason_code == "pending_reconciliation"
    calls_before = tuple(_calls(fake_gh))
    connection = open_intake_db(db)
    grant_id = str(connection.execute("SELECT grant_id FROM task_grants").fetchone()[0])
    connection.close()
    authority.revoke_task_grant(
        db, grant_id=grant_id, issuer="operator:pytest", reason_code="renew-for-reconcile"
    )

    held = publication.ensure_issue(db, issue_id="issue-1")

    assert held.outcome == "pending_reconciliation"
    assert held.next_action == "renew_task_grant_to_reconcile_no_repost"
    assert tuple(_calls(fake_gh)) == calls_before

    now = datetime.now(UTC)
    authority.register_task_grant(
        db,
        issue_id="issue-1",
        repository=REPOSITORY,
        action="immediate_remediation",
        issuer="operator:pytest",
        task_ref="reconcile-renewal",
        policy_revision=current_policy_revision(db, "issue-1"),
        issued_at=(now - timedelta(minutes=1)).isoformat(),
        expires_at=(now + timedelta(hours=1)).isoformat(),
    )
    retried = publication.ensure_issue(db, issue_id="issue-1")
    assert retried.reason_code == "pending_reconciliation"
    assert len(_post_calls(fake_gh)) == 0
    assert len(_calls(fake_gh)) > len(calls_before)


def test_public_report_requires_verified_content_and_applicable_rules(
    tmp_path: Path,
    valid_profile_dict: dict[str, object],
    write_profile: Callable[[object], Path],
) -> None:
    db = _filing_db(tmp_path)
    connection = open_intake_db(db)
    with write_transaction(connection):
        connection.execute(
            """
            INSERT INTO investigation_claims (
                claim_id, issue_id, material_generation, preflight_reference,
                owner_token, status, claimed_at, completed_at
            ) VALUES ('older-claim','issue-1','older-generation','{}',
                      'older-owner','completed','2000-01-01','2000-01-02')
            """
        )
        connection.execute(
            """
            INSERT INTO verification_records (
                verification_id, claim_id, observation_id, dependency_version,
                dependency_revision, verifier, run_reference, expected, actual, verified_at
            ) VALUES ('older-verification','older-claim','obs-1','1.0.0',NULL,
                      'older-verifier','run:older','unrelated expected',
                      'unrelated actual','2000-01-01')
            """
        )
    connection.close()
    report = publication.render_publication_report(db, issue_id="issue-1")
    assert report.title == "Benign artifact resolution failure"
    assert "Private" not in report.body

    checkout = tmp_path / "checkout"
    form = checkout / ".github/ISSUE_TEMPLATE/bug.yml"
    form.parent.mkdir(parents=True)
    form.write_text(
        """name: Bug
description: Benign functional defect
body:
  - type: input
    id: affected
    attributes:
      label: Affected
    validations:
      required: true
  - type: textarea
    id: steps
    attributes:
      label: Steps
    validations:
      required: true
  - type: textarea
    id: expected
    attributes:
      label: Expected
    validations:
      required: true
  - type: textarea
    id: actual
    attributes:
      label: Actual
    validations:
      required: true
  - type: textarea
    id: attribution
    attributes:
      label: Attribution
    validations:
      required: true
""",
        encoding="utf-8",
    )
    profile_data = dict(valid_profile_dict)
    profile_data["local_checkout"] = str(checkout)
    profile_data["issue_template"] = ".github/ISSUE_TEMPLATE/bug.yml"
    profile_path = write_profile(profile_data)
    template = render_template(load_profile(profile_path))
    digest = hashlib.sha256(
        json.dumps(template_output(template), sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()
    authority.record_repository_policy(
        db,
        issue_id="issue-1",
        repository=REPOSITORY,
        ownership="personal",
        filing_permitted=True,
        commenting_permitted=False,
        remediation_permitted=True,
        destination=REPOSITORY,
        rule_source="https://example.invalid/contributing",
        rule_revision="policy-template-r2",
        template_required=True,
        attribution_section="### Attribution",
        attribution_fields={"Introduced by": "example-author"},
        template_profile=str(profile_path),
        template_digest=digest,
        template_fields={
            "affected": "Affected",
            "steps": "Steps",
            "expected": "Expected",
            "actual": "Actual",
            "attribution": "Attribution",
        },
        no_template_rule=False,
        screening_digest=patterns_digest(()),
    )
    now = datetime.now(UTC)
    authority.register_task_grant(
        db,
        issue_id="issue-1",
        repository=REPOSITORY,
        action="immediate_remediation",
        issuer="operator:pytest",
        task_ref="templated-task",
        policy_revision=current_policy_revision(db, "issue-1"),
        issued_at=(now - timedelta(minutes=1)).isoformat(),
        expires_at=(now + timedelta(hours=1)).isoformat(),
    )
    templated = publication.render_publication_report(db, issue_id="issue-1")
    assert "### Affected" in templated.body
    assert "### Attribution" in templated.body

    connection = open_intake_db(db)
    with write_transaction(connection):
        connection.execute(
            "UPDATE verification_records SET expected='different verified expectation'"
        )
    connection.close()
    with pytest.raises(publication.PublicationError, match="verified_public_mismatch"):
        publication.render_publication_report(db, issue_id="issue-1")

    connection = open_intake_db(db)
    with write_transaction(connection):
        connection.execute("UPDATE verification_records SET expected='artifact resolves'")
        connection.execute(
            "UPDATE publishable_texts SET text='Title: incomplete' WHERE observation_id='obs-1'"
        )
    connection.close()
    with pytest.raises(
        publication.PublicationError,
        match=r"public_report_incomplete|publishable_text_changed",
    ):
        publication.render_publication_report(db, issue_id="issue-1")


def test_screened_marker_body_precedes_intent_and_remote_call(
    tmp_path: Path, fake_gh: Path
) -> None:
    db = _filing_db(tmp_path)
    _pin_patterns(db, ("synthetic resolver",))
    denied = _publish(db, fake_gh, patterns=("synthetic resolver",))
    assert denied.reason_code == "payload_screening_failed"
    connection = open_intake_db(db)
    assert connection.execute("SELECT COUNT(*) FROM publication_actions").fetchone() == (0,)
    connection.close()
    assert _post_calls(fake_gh) == []


def test_prepared_crash_resumes_once_after_revalidation(tmp_path: Path, fake_gh: Path) -> None:
    db = _filing_db(tmp_path)
    prepared = _publish(db, fake_gh, fault="after_prepare")
    assert prepared.reason_code == "prepared_for_resume"
    assert _post_calls(fake_gh) == []
    resumed = _publish(db, fake_gh)
    assert resumed.outcome == "created"
    assert len(_post_calls(fake_gh)) == 1


def test_dispatch_claim_crash_never_reopens_send(tmp_path: Path, fake_gh: Path) -> None:
    db = _filing_db(tmp_path)
    claimed = _publish(db, fake_gh, fault="after_dispatch_claim")
    assert claimed.reason_code == "pending_reconciliation"
    assert _post_calls(fake_gh) == []
    retry = _publish(db, fake_gh)
    assert retry.reason_code == "pending_reconciliation"
    assert _post_calls(fake_gh) == []


def test_final_duplicate_race_stops_create_and_retains_match(tmp_path: Path, fake_gh: Path) -> None:
    db = _filing_db(tmp_path)
    duplicate = publication.fold_duplicate_coverage(
        (publication.DuplicateCandidate("issue", 77, "open", "match", "url"),)
    )
    result = _publish(db, fake_gh, final=duplicate)
    assert result.reason_code == "final_duplicate_found"
    assert _post_calls(fake_gh) == []


def test_post_success_interruption_reconciles_one_issue(tmp_path: Path, fake_gh: Path) -> None:
    assert hasattr(publication, "publish_novel_issue"), "publication dispatch state machine missing"
    db = _filing_db(tmp_path)
    _settings(fake_gh, reply="lost")
    first = _publish(db, fake_gh)
    assert first.reason_code == "pending_reconciliation"
    assert len(_post_calls(fake_gh)) == 1
    _settings(fake_gh)
    recovered = _publish(db, fake_gh)
    assert recovered.outcome == "reconciled"
    assert recovered.number == 101
    assert len(_post_calls(fake_gh)) == 1


def test_missing_or_ambiguous_reconciliation_never_reposts(tmp_path: Path, fake_gh: Path) -> None:
    db = _filing_db(tmp_path)
    _publish(db, fake_gh, fault="after_dispatch_claim")
    connection = open_intake_db(db)
    [operation_id] = connection.execute("SELECT operation_id FROM publication_actions").fetchone()
    connection.close()
    marker = f"<!-- incedental-op:{operation_id} -->"
    marked = {"body": f"Attribution:\nIntroduced by: example-author\n{marker}"}
    for rows in ([], [{**_issue(88), **marked}, {**_issue(89), **marked}]):
        _seed(fake_gh, rows)
        result = _publish(db, fake_gh)
        assert result.reason_code == "pending_reconciliation"
        assert _post_calls(fake_gh) == []
    _seed(fake_gh, [{**_issue(88), **marked}, _issue(89)])
    assert (_publish(db, fake_gh).number, _post_calls(fake_gh)) == (88, [])


def test_concurrent_ensure_calls_converge(tmp_path: Path, fake_gh: Path) -> None:
    db = _filing_db(tmp_path)
    barrier = threading.Barrier(2)

    def run() -> publication.PublicationResult:
        barrier.wait()
        return _publish(db, fake_gh)

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = tuple(pool.map(lambda _index: run(), range(2)))
    assert len(_post_calls(fake_gh)) == 1
    assert any(result.outcome in {"created", "reconciled"} for result in results)
    connection = open_intake_db(db)
    assert connection.execute("SELECT COUNT(*) FROM publication_effects").fetchone() == (1,)
    assert connection.execute("SELECT COUNT(*) FROM issue_links").fetchone() == (1,)
    connection.close()


@pytest.mark.parametrize("blocker", ["authority", "action", "link"])
def test_trusted_investigation_preflight_blocks_ineligible_state(
    tmp_path: Path, blocker: str
) -> None:
    case = tmp_path / blocker
    case.mkdir()
    db = _publication_db(case)
    connection = open_intake_db(db)
    with write_transaction(connection):
        if blocker == "authority":
            connection.execute(
                "UPDATE task_grants SET revoked_at='now', revoked_by='operator', "
                "revocation_reason='blocked', revocation_generation=1"
            )
        elif blocker == "link":
            connection.execute("INSERT INTO issue_links VALUES ('issue-1', ?, 77)", (REPOSITORY,))
        else:
            grant = connection.execute("SELECT grant_id FROM task_grants LIMIT 1").fetchone()[0]
            connection.execute(
                """
                INSERT INTO publication_actions (
                    action_id, issue_id, repository, operation_id, action_kind, state,
                    policy_revision, grant_id, grant_generation, binding_digest,
                    match_evidence_json, prepared_at
                ) VALUES ('active-action','issue-1',?,'operation','create','prepared',
                          'policy-filing-r1',?,0,'binding','{}','now')
                """,
                (REPOSITORY, grant),
            )
    connection.close()
    starts = 0

    def reproduce(
        _scope: publication.InvestigationScope,
    ) -> tuple[publication.ReproductionResult, ...]:
        nonlocal starts
        starts += 1
        return ()

    result = publication.investigate_novel_issue(
        db, issue_id="issue-1", verifier=_trusted_verifier(), reproduce=reproduce
    )
    assert result.status == "held"
    assert starts == 0


@pytest.mark.parametrize("drift", ["authority", "evidence", "link"])
def test_final_claim_transaction_rejects_local_drift(
    tmp_path: Path, fake_gh: Path, drift: str
) -> None:
    case = tmp_path / drift
    case.mkdir()
    db = _filing_db(case)

    def mutate(_scope: publication.InvestigationScope) -> publication.DuplicateCoverage:
        connection = open_intake_db(db)
        with write_transaction(connection):
            if drift == "authority":
                connection.execute(
                    "UPDATE task_grants SET revoked_at='now', revoked_by='operator', "
                    "revocation_reason='changed', revocation_generation=1"
                )
            elif drift == "evidence":
                connection.execute(
                    "UPDATE publishable_texts SET text=text || ' changed' "
                    "WHERE observation_id='obs-1'"
                )
            else:
                connection.execute(
                    "INSERT INTO issue_links VALUES ('issue-1', ?, 88)", (REPOSITORY,)
                )
        connection.close()
        return publication.DuplicateCoverage(True, "novel")

    result = publication.publish_novel_issue(
        db,
        issue_id="issue-1",
        initial_coverage=publication.DuplicateCoverage(True, "novel"),
        final_search=mutate,
        profile_patterns=(),
    )
    assert result.remediation_authorized is False
    assert _post_calls(fake_gh) == []
