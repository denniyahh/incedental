"""Bounded list/search/show inspection contracts for the private intake store."""

from __future__ import annotations

import json
from collections.abc import Mapping
from pathlib import Path
from typing import Any, cast

import pytest

from incedental import lookup
from incedental.cli import main
from incedental.intake_db import initialize_schema, open_intake_db, write_transaction


def _private_db(tmp_path: Path, name: str = "intake.sqlite3") -> Path:
    parent = tmp_path / "private"
    parent.mkdir(mode=0o700, exist_ok=True)
    parent.chmod(0o700)
    return parent / name


def _initialize(db: Path) -> None:
    connection = open_intake_db(db)
    try:
        with write_transaction(connection):
            initialize_schema(connection)
    finally:
        connection.close()


def _issue(
    db: Path,
    issue_id: str,
    *,
    target: str = "example-lib",
    ecosystem: str = "python",
    version: str | None = "1.2.3",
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
                    "install",
                    "resolver",
                    "dependency lookup failed",
                    "E_LOOKUP",
                    version,
                    None,
                    "2026-01-01T00:00:00Z",
                ),
            )
    finally:
        connection.close()


def _receipt(
    observation_id: str,
    issue_id: str | None,
    *,
    policy: Mapping[str, object] | None = None,
) -> bytes:
    value: dict[str, object] = {
        "schema_version": 2 if policy is not None else 1,
        "observation_id": observation_id,
        "status": "recurrence" if issue_id is not None else "pending",
    }
    if issue_id is not None:
        value["issue_id"] = issue_id
    else:
        value.update(pending_reason="incomplete_evidence", next_action="reconcile_observation")
    if policy is not None:
        value["policy_snapshot"] = dict(policy)
    return json.dumps(value, separators=(",", ":")).encode()


def _observation(
    db: Path,
    observation_id: str,
    *,
    issue_id: str | None,
    target: str | None = "example-lib",
    project_name: str = "demo",
    repository: str | None = "example/demo",
    receipt: bytes | None = None,
    private_marker: str = "private diagnostic prose",
) -> None:
    stored_receipt = receipt or _receipt(observation_id, issue_id)
    connection = open_intake_db(db)
    try:
        with write_transaction(connection):
            connection.execute(
                "INSERT INTO observations VALUES "
                "(?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    observation_id,
                    f"submission-{observation_id}",
                    "hash",
                    json.dumps({"secret": private_marker}),
                    stored_receipt,
                    issue_id,
                    "2026-01-02T00:00:00Z",
                    private_marker,
                    private_marker,
                    None,
                    private_marker,
                    private_marker,
                    None,
                    "[]",
                    "1.2.3",
                    None,
                    "agent",
                    target,
                    "python" if target is not None else None,
                    project_name,
                    repository,
                    "abc123",
                    "caller",
                    "caller",
                    "caller",
                ),
            )
    finally:
        connection.close()


def _decision(
    db: Path,
    issue_id: str,
    decision_id: str,
    sequence: int,
    *,
    date: str = "2026-02-01",
    disposition: str = "duplicate",
    rationale: str = "maintainer confirmed equivalent behavior",
    source: str | None = None,
    scope_id: str | None = None,
    guidance: str | None = None,
) -> None:
    source_ref = source or f"https://example.test/issues/1#issuecomment-{sequence}"
    connection = open_intake_db(db)
    try:
        with write_transaction(connection):
            connection.execute(
                "INSERT INTO upstream_decisions VALUES "
                "(?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    decision_id,
                    issue_id,
                    f"digest-{decision_id}",
                    source_ref,
                    date,
                    f"2026-03-01T00:00:{sequence:02d}Z",
                    sequence,
                    "maintainer_statement",
                    1,
                    1,
                    disposition,
                    rationale,
                    f"excerpt {sequence}",
                    "2.0.0" if disposition == "fixed" else None,
                    None,
                    source_ref if disposition == "fixed" else None,
                    None,
                ),
            )
            if scope_id is None:
                connection.execute(
                    "INSERT INTO upstream_decision_applicability VALUES (?, ?, ?, ?, ?, ?, ?)",
                    (decision_id, 0, "issue_coordinates", None, "1.2.3", None, 0),
                )
            else:
                connection.execute(
                    "INSERT INTO upstream_decision_applicability VALUES (?, ?, ?, ?, ?, ?, ?)",
                    (decision_id, 0, "applicability_id", scope_id, "1.2.3", None, 0),
                )
                connection.execute(
                    "INSERT INTO upstream_decision_bindings VALUES (?, 'decision', 0, ?)",
                    (decision_id, scope_id),
                )
            if guidance is not None:
                origin = "issue_coordinates" if scope_id is None else "applicability_id"
                connection.execute(
                    "INSERT INTO upstream_decision_guidance VALUES (?, ?, ?, ?, ?, ?, ?)",
                    (decision_id, guidance, origin, scope_id, "1.2.3", None, 0),
                )
                if scope_id is not None:
                    connection.execute(
                        "INSERT INTO upstream_decision_bindings VALUES (?, 'guidance', 0, ?)",
                        (decision_id, scope_id),
                    )
    finally:
        connection.close()


def _as_dict(value: Any) -> dict[str, object]:
    result = value.as_dict()
    assert isinstance(result, dict)
    return result


def test_lookup_cli_json_human_list_search_show(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert all(
        hasattr(lookup, name) for name in ("list_records", "search_records", "show_record")
    ), "planned list/search/show lookup API is absent"
    db = _private_db(tmp_path)
    _initialize(db)
    _issue(db, "issue-b")
    _issue(db, "issue-a")
    _observation(db, "observation-a", issue_id="issue-a")

    listed = _as_dict(lookup.list_records(db, resource="issues", limit=10))
    searched = _as_dict(lookup.search_records(db, query="example-lib", limit=10))
    shown = _as_dict(lookup.show_record(db, "issue-a"))
    assert [record["issue_id"] for record in cast(list[dict[str, object]], listed["records"])] == [
        "issue-a",
        "issue-b",
    ]
    assert any(
        record.get("issue_id") == "issue-a"
        for record in cast(list[dict[str, object]], searched["records"])
    )
    assert cast(dict[str, object], shown["record"])["issue_id"] == "issue-a"

    assert main(["list", "--db", str(db), "--resource", "issues", "--format", "human"]) == 0
    human = capsys.readouterr()
    assert human.err == ""
    assert "issue-a" in human.out and "issue-b" in human.out


def test_search_treats_percent_underscore_and_backslash_literally(tmp_path: Path) -> None:
    db = _private_db(tmp_path)
    _initialize(db)
    _issue(db, "issue-percent", target=r"resolver%failure_name\\tail")
    _issue(db, "issue-broad", target="resolverXfailureZnameQtail")
    for query in ("%", "_", "\\"):
        result = _as_dict(lookup.search_records(db, query=query, limit=10))
        assert [
            record["issue_id"] for record in cast(list[dict[str, object]], result["records"])
        ] == ["issue-percent"]


def test_show_separates_accepted_result_from_current_policy(tmp_path: Path) -> None:
    db = _private_db(tmp_path)
    _initialize(db)
    _issue(db, "issue-policy")
    accepted = {
        "issue_id": "issue-policy",
        "suppress": True,
        "next_action": "reuse_prior_decision",
        "decision_id": "accepted-decision",
        "disposition": "duplicate",
        "rationale": "accepted rationale",
        "decision_date": "2026-01-01",
        "source_ref": "https://example.test/issues/1#issuecomment-1",
    }
    _observation(
        db,
        "observation-policy",
        issue_id="issue-policy",
        receipt=_receipt("observation-policy", "issue-policy", policy=accepted),
    )
    _decision(db, "issue-policy", "current-decision", 1, disposition="fixed")
    record = cast(
        dict[str, object], _as_dict(lookup.show_record(db, "observation-policy"))["record"]
    )
    assert cast(dict[str, object], record["accepted_result"])["policy_snapshot"] == accepted
    assert cast(dict[str, object], record["current_policy"])["state"] == "fixed"


def test_show_timeline_pages_preserve_attribution_and_all_conflicts(tmp_path: Path) -> None:
    db = _private_db(tmp_path)
    _initialize(db)
    _issue(db, "issue-history")
    for sequence in range(1, 36):
        _decision(
            db,
            "issue-history",
            f"decision-{sequence:02d}",
            sequence,
            date=f"2026-02-{((sequence - 1) % 28) + 1:02d}",
            disposition="duplicate" if sequence % 2 else "fixed",
        )
    cursor: str | None = None
    events: list[dict[str, object]] = []
    while True:
        page = _as_dict(
            lookup.show_record(
                db,
                "issue-history",
                decision_limit=7,
                decision_after=cursor,
            )
        )
        issue = cast(dict[str, object], page["record"])
        events.extend(cast(list[dict[str, object]], issue["decisions"]))
        cursor_value = issue.get("next_cursor")
        cursor = cursor_value if isinstance(cursor_value, str) else None
        if cursor is None:
            break
    assert len(events) == 35
    assert len({event["decision_id"] for event in events}) == 35
    assert all(
        all(
            field in event
            for field in (
                "source_ref",
                "decision_date",
                "rationale",
                "attribution",
                "applicability",
            )
        )
        for event in events
    )


def test_lookup_output_omits_private_evidence_and_escapes_controls(tmp_path: Path) -> None:
    db = _private_db(tmp_path)
    _initialize(db)
    _issue(db, "issue-safe", target="safe\nname\x1b[31m")
    marker = "PRIVATE-CALLER-DIAGNOSTIC"
    _observation(db, "observation-safe", issue_id="issue-safe", private_marker=marker)
    rendered = json.dumps(_as_dict(lookup.show_record(db, "observation-safe")))
    assert marker not in rendered
    assert "caller_json" not in rendered and "receipt_json" not in rendered


def test_search_cannot_discover_private_only_matches(tmp_path: Path) -> None:
    db = _private_db(tmp_path)
    _initialize(db)
    _issue(db, "issue-public", target="needle-target")
    _issue(db, "issue-private", target="other-target")
    _observation(
        db,
        "observation-public",
        issue_id="issue-public",
        target="needle-target",
        repository="one/demo",
    )
    _observation(
        db,
        "observation-private",
        issue_id="issue-private",
        target="other-target",
        repository="two/demo",
        private_marker="needle-target",
    )
    result = _as_dict(
        lookup.search_records(db, query="needle-target", project="one/demo", target="NEEDLE-TARGET")
    )
    ids = {
        str(record.get("issue_id") or record.get("observation_id"))
        for record in cast(list[dict[str, object]], result["records"])
    }
    assert ids == {"issue-public"}


def test_timeline_cursor_freezes_generation_for_backdated_append(tmp_path: Path) -> None:
    db = _private_db(tmp_path)
    _initialize(db)
    _issue(db, "issue-freeze")
    _decision(db, "issue-freeze", "decision-a", 1, date="2026-02-01")
    _decision(db, "issue-freeze", "decision-c", 2, date="2026-02-03")
    first = cast(
        dict[str, object],
        _as_dict(lookup.show_record(db, "issue-freeze", decision_limit=1))["record"],
    )
    cursor = cast(str, first["next_cursor"])
    _decision(db, "issue-freeze", "decision-b-new", 3, date="2026-02-02")
    second = cast(
        dict[str, object],
        _as_dict(lookup.show_record(db, "issue-freeze", decision_limit=10, decision_after=cursor))[
            "record"
        ],
    )
    assert [
        event["decision_id"] for event in cast(list[dict[str, object]], second["decisions"])
    ] == ["decision-c"]
    fresh = cast(
        dict[str, object],
        _as_dict(lookup.show_record(db, "issue-freeze", decision_limit=10))["record"],
    )
    assert [
        event["decision_id"] for event in cast(list[dict[str, object]], fresh["decisions"])
    ] == [
        "decision-a",
        "decision-b-new",
        "decision-c",
    ]


def test_show_legacy_capabilities_and_safe_invalid_values(tmp_path: Path) -> None:
    db = _private_db(tmp_path)
    _initialize(db)
    _issue(db, "shared-id")
    _observation(db, "shared-id", issue_id="shared-id")
    with pytest.raises(lookup.LookupError) as ambiguous:
        lookup.show_record(db, "shared-id")
    assert ambiguous.value.code == "ambiguous_id"
    with pytest.raises(lookup.LookupError) as cursor_error:
        lookup.show_record(db, "missing", decision_after="not-a-cursor")
    assert cursor_error.value.code == "invalid_cursor"

    legacy = _private_db(tmp_path, "legacy.sqlite3")
    _initialize(legacy)
    _issue(legacy, "legacy-issue")
    connection = open_intake_db(legacy)
    try:
        with write_transaction(connection):
            for table in (
                "upstream_decision_bindings",
                "upstream_decision_changes",
                "upstream_decision_guidance",
                "upstream_decision_applicability",
                "upstream_decisions",
            ):
                connection.execute(f"DROP TABLE {table}")
            connection.execute("PRAGMA user_version = 2")
    finally:
        connection.close()
    record = cast(dict[str, object], _as_dict(lookup.show_record(legacy, "legacy-issue"))["record"])
    assert record["decisions"] == [] and record["current_policy"] is None


def test_show_revoked_scope_preserves_accepted_result(tmp_path: Path) -> None:
    db = _private_db(tmp_path)
    _initialize(db)
    _issue(db, "issue-revoked")
    connection = open_intake_db(db)
    try:
        with write_transaction(connection):
            connection.execute(
                "INSERT INTO issue_applicability VALUES (?, ?, ?, ?, ?, ?)",
                ("scope-revoked", "issue-revoked", "1.2.3", None, 0, "screened evidence"),
            )
    finally:
        connection.close()
    _decision(
        db,
        "issue-revoked",
        "decision-revoked",
        1,
        scope_id="scope-revoked",
        guidance="use the safe workaround",
    )
    accepted = {
        "issue_id": "issue-revoked",
        "suppress": True,
        "next_action": "reuse_prior_decision",
        "decision_id": "decision-revoked",
        "disposition": "duplicate",
        "rationale": "maintainer confirmed equivalent behavior",
        "decision_date": "2026-02-01",
        "source_ref": "https://example.test/issues/1#issuecomment-1",
        "guidance": "use the safe workaround",
    }
    _observation(
        db,
        "observation-revoked",
        issue_id="issue-revoked",
        receipt=_receipt("observation-revoked", "issue-revoked", policy=accepted),
    )
    connection = open_intake_db(db)
    try:
        with write_transaction(connection):
            connection.execute("DELETE FROM issue_applicability WHERE id = ?", ("scope-revoked",))
    finally:
        connection.close()
    record = cast(
        dict[str, object], _as_dict(lookup.show_record(db, "observation-revoked"))["record"]
    )
    assert cast(dict[str, object], record["accepted_result"])["policy_snapshot"] == accepted
    current = cast(dict[str, object], record["current_policy"])
    assert current["applicable"] is False
    assert "guidance" not in current
    issue = cast(dict[str, object], _as_dict(lookup.show_record(db, "issue-revoked"))["record"])
    decision = cast(list[dict[str, object]], issue["decisions"])[0]
    assert cast(list[dict[str, object]], decision["applicability"])[0]["live"] is False


def test_brief_cli_json_and_quiet_human(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert "brief" in __import__("incedental.cli", fromlist=["LOCAL_SUBCOMMANDS"]).LOCAL_SUBCOMMANDS
    db = _private_db(tmp_path)
    _initialize(db)
    empty_input = tmp_path / "empty-brief.json"
    empty_input.write_text(
        json.dumps(
            {
                "project": {"repository": "example/project", "revision": "PROJECT_OID"},
                "dependencies": [
                    {
                        "target": {"name": "other-lib", "ecosystem": "python"},
                        "dependency_version": "1.2.3",
                    }
                ],
            }
        ),
        encoding="utf-8",
    )
    assert (
        main(
            [
                "brief",
                "--db",
                str(db),
                "--input",
                str(empty_input),
                "--format",
                "human",
            ]
        )
        == 0
    )
    quiet = capsys.readouterr()
    assert quiet.out == "" and quiet.err == ""

    assert (
        main(
            [
                "brief",
                "--db",
                str(db),
                "--input",
                str(empty_input),
                "--format",
                "json",
                "--limit",
                "10",
            ]
        )
        == 0
    )
    structured = capsys.readouterr()
    assert structured.err == ""
    assert json.loads(structured.out) == {
        "schema_version": 1,
        "status": "ok",
        "project": {"repository": "example/project", "revision": "PROJECT_OID"},
        "items": [],
        "has_more": False,
    }


@pytest.mark.parametrize("entry", ["list", "search", "json", "human"])
def test_issue40_unknown_observation_is_visible(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], entry: str
) -> None:
    db = _private_db(tmp_path)
    _initialize(db)
    observation_id = "observation-unknown"
    _observation(db, observation_id, issue_id=None, target=None)

    if entry == "list":
        document = lookup.list_records(db, resource="observations").as_dict()
        [record] = cast(list[dict[str, object]], document["records"])
    elif entry == "search":
        document = lookup.search_records(db, query=observation_id).as_dict()
        [record] = cast(list[dict[str, object]], document["records"])
    else:
        assert main(["show", observation_id, "--db", str(db), "--format", entry]) == 0
        output = capsys.readouterr()
        assert output.err == ""
        record = json.loads(output.out)
        if entry == "json":
            record = record["record"]
    assert record["observation_id"] == observation_id
    assert record["target"] is None
    filtered = lookup.list_records(db, resource="observations", target="unknown").as_dict()
    assert filtered["records"] == []


def test_issue40_target_filter_respects_ecosystem(tmp_path: Path) -> None:
    db = _private_db(tmp_path)
    _initialize(db)
    _issue(db, "issue-python", target="foo-bar")
    _issue(db, "issue-cargo", target="foo_bar", ecosystem="cargo")
    _issue(db, "issue-cargo-other", target="foo-bar", ecosystem="cargo")
    _observation(db, "observation-python", target="foo-bar", issue_id="issue-python")

    listed = lookup.list_records(db, resource="issues", target="FOO_bar").as_dict()
    assert [record["issue_id"] for record in cast(list[dict[str, object]], listed["records"])] == [
        "issue-cargo",
        "issue-python",
    ]
    searched = lookup.search_records(db, query="foo", target="foo.bar").as_dict()
    assert [record["type"] for record in cast(list[dict[str, object]], searched["records"])] == [
        "issue",
        "observation",
    ]


def test_issue40_exact_search_limit_requires_eligible_continuation(tmp_path: Path) -> None:
    db = _private_db(tmp_path)
    _initialize(db)
    _issue(db, "issue-one")
    _observation(db, "observation-unrelated", issue_id=None, target="another-lib")

    def search() -> dict[str, object]:
        return lookup.search_records(db, query="example-lib", limit=1).as_dict()

    page = search()
    assert page["has_more"] is False
    _observation(db, "observation-match", issue_id="issue-one")
    next_page = search()
    assert next_page["records"] == page["records"]
    assert next_page["has_more"] is True
