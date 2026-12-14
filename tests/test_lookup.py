"""Read-only local issue lookup, safety barriers, and result-state controls."""

from __future__ import annotations

import importlib
import json
import sqlite3
import threading
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Any, cast

import pytest

from incedental import intake_db
from incedental.cli import main
from incedental.intake_db import initialize_schema, open_intake_db, write_transaction


def _lookup() -> Any:
    try:
        return importlib.import_module("incedental.lookup")
    except ModuleNotFoundError:
        pytest.fail("lookup service is not implemented")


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


def _seed_issue(
    db: Path,
    issue_id: str,
    *,
    target: str = "example-lib",
    operation: str = "install",
    component: str = "resolver",
    condition: str = "dependency lookup failed",
    code: str | None = "E_LOOKUP",
    version: str | None = "1.2.3",
    link: tuple[str, int] | None = None,
    guidance: str | None = None,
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
                    "python",
                    operation,
                    component,
                    condition,
                    code,
                    version,
                    None,
                    "2026-01-01T00:00:00Z",
                ),
            )
            if link is not None:
                connection.execute(
                    "INSERT INTO issue_links (issue_id, repository, issue_number) VALUES (?, ?, ?)",
                    (issue_id, *link),
                )
            if guidance is not None:
                applicability_id = f"scope-{issue_id}"
                connection.execute(
                    "INSERT INTO issue_applicability VALUES (?, ?, ?, ?, ?, ?)",
                    (applicability_id, issue_id, version, None, 0, "screened evidence"),
                )
                connection.execute(
                    "INSERT INTO issue_guidance VALUES (?, ?, ?, ?)",
                    (issue_id, "workaround", guidance, applicability_id),
                )
    finally:
        connection.close()


def _request(**overrides: object) -> dict[str, object]:
    request: dict[str, object] = {
        "target": {"name": "example-lib", "ecosystem": "python"},
        "operation": "install",
        "diagnostic": {
            "component": "resolver",
            "condition": "dependency lookup failed",
            "code": "E_LOOKUP",
        },
        "dependency_version": "1.2.3",
    }
    request.update(overrides)
    return request


def _write_request(tmp_path: Path, request: Mapping[str, object] | str) -> Path:
    path = tmp_path / "check.json"
    path.write_text(
        request if isinstance(request, str) else json.dumps(request),
        encoding="utf-8",
    )
    return path


def _run_check(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    db: Path,
    request: Mapping[str, object] | str,
    *,
    output_format: str = "json",
) -> tuple[int, dict[str, object] | str, str]:
    input_path = _write_request(tmp_path, request)
    code = main(
        [
            "check",
            "--db",
            str(db),
            "--input",
            str(input_path),
            "--format",
            output_format,
        ]
    )
    streams = capsys.readouterr()
    output: dict[str, object] | str
    output = json.loads(streams.out) if output_format == "json" and streams.out else streams.out
    return code, output, streams.err


def _store_state(db: Path) -> tuple[bytes, dict[str, tuple[int, int, int]], tuple[int, ...]]:
    sidecars: dict[str, tuple[int, int, int]] = {}
    for suffix in ("-journal", "-wal", "-shm"):
        path = Path(f"{db}{suffix}")
        if path.exists():
            info = path.stat()
            sidecars[suffix] = (info.st_size, info.st_mtime_ns, info.st_mode)
    connection = sqlite3.connect(f"{db.as_uri()}?mode=ro", uri=True)
    try:
        counts = (
            int(connection.execute("SELECT count(*) FROM issues").fetchone()[0]),
            int(connection.execute("SELECT count(*) FROM observations").fetchone()[0]),
            int(connection.execute("SELECT count(*) FROM match_candidates").fetchone()[0]),
        )
    finally:
        connection.close()
    return db.read_bytes(), sidecars, counts


def test_check_confirmed_match_is_read_only(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert hasattr(intake_db, "open_readonly_intake_db")
    lookup = _lookup()
    assert hasattr(lookup, "check_issue")
    db = _private_db(tmp_path)
    _seed_issue(db, "issue-stable", guidance="do not expose candidate guidance")
    before = _store_state(db)

    code, result, stderr = _run_check(tmp_path, capsys, db, _request())

    assert code == 0
    assert stderr == ""
    assert result == {
        "schema_version": 1,
        "status": "match",
        "issue_id": "issue-stable",
        "match_evidence": [
            "target",
            "operation",
            "diagnostic.component",
            "diagnostic.condition",
            "dependency_version",
        ],
        "next_action": "inspect_issue",
    }
    assert _store_state(db) == before


def test_check_candidates_withhold_issue_guidance(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    db = _private_db(tmp_path)
    for number in range(6):
        _seed_issue(
            db,
            f"issue-{number}",
            condition=f"condition-{number}",
            guidance=f"private workaround {number}",
        )
    request = _request(diagnostic={})

    code, result, stderr = _run_check(tmp_path, capsys, db, request)

    assert code == 0
    assert stderr == ""
    assert isinstance(result, dict)
    assert result["status"] == "candidates"
    candidates = cast(list[dict[str, object]], result["candidates"])
    assert len(candidates) == 5
    assert [candidate["issue_id"] for candidate in candidates] == [
        f"issue-{number}" for number in range(5)
    ]
    assert result["has_more"] is True
    serialized = json.dumps(result)
    for forbidden in ("workaround", "rationale", "excerpt", "suppression", "next_action"):
        assert forbidden not in serialized
    assert all(
        set(candidate) <= {"issue_id", "reason_codes", "matched", "missing", "coordinates"}
        for candidate in candidates
    )


def test_check_distinguishes_no_match_from_unavailable(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    db = _private_db(tmp_path)
    _initialize(db)

    code, result, stderr = _run_check(tmp_path, capsys, db, _request())
    assert (code, result, stderr) == (
        0,
        {"schema_version": 1, "status": "no_match"},
        "",
    )

    missing = db.with_name("missing.sqlite3")
    code, result, stderr = _run_check(tmp_path, capsys, missing, _request())
    assert code == 1
    assert stderr == ""
    assert isinstance(result, dict)
    assert result["status"] == "unavailable"
    assert result["reason_code"] == "database_unavailable"
    assert result["message"]
    assert not missing.exists()


def test_readonly_barriers_are_independently_causal(tmp_path: Path) -> None:
    _lookup()
    db = _private_db(tmp_path)
    _initialize(db)

    def attempt(mode: str, query_only: bool) -> str:
        connection = sqlite3.connect(f"{db.as_uri()}?mode={mode}", uri=True, autocommit=True)
        try:
            connection.execute(f"PRAGMA query_only = {'ON' if query_only else 'OFF'}")
            try:
                connection.execute(
                    "INSERT INTO issues VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    ("probe", "probe", None, "op", "c", "x", None, None, None, "now"),
                )
            except sqlite3.OperationalError as error:
                assert error.sqlite_errorcode == sqlite3.SQLITE_READONLY
                return "readonly"
            return "wrote"
        finally:
            connection.close()

    production = intake_db.open_readonly_intake_db(db)
    try:
        with pytest.raises(sqlite3.OperationalError) as caught:
            production.execute(
                "INSERT INTO issues VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                ("prod", "probe", None, "op", "c", "x", None, None, None, "now"),
            )
        assert caught.value.sqlite_errorcode == sqlite3.SQLITE_READONLY
    finally:
        production.execute("ROLLBACK")
        production.close()
    assert attempt("rw", True) == "readonly"
    assert attempt("ro", False) == "readonly"
    assert attempt("rw", False) == "wrote"


def test_rollback_snapshot_control_is_causal_without_sleeps(tmp_path: Path) -> None:
    _lookup()
    db = _private_db(tmp_path)
    _initialize(db)

    reader = intake_db.open_readonly_intake_db(db)
    assert reader.execute("SELECT count(*) FROM issues").fetchone() == (0,)
    writer = sqlite3.connect(db, autocommit=True, timeout=0.01, check_same_thread=False)
    writer.execute("PRAGMA busy_timeout = 10")
    writer.execute("BEGIN IMMEDIATE")
    writer.execute(
        "INSERT INTO issues VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        ("generation-1", "probe", None, "op", "c", "x", None, None, None, "now"),
    )
    reached_commit = threading.Event()
    finished = threading.Event()
    outcome: list[str] = []

    def commit() -> None:
        reached_commit.set()
        try:
            writer.execute("COMMIT")
        except sqlite3.OperationalError:
            outcome.append("busy")
            writer.execute("ROLLBACK")
        else:
            outcome.append("committed")
        finally:
            finished.set()

    thread = threading.Thread(target=commit)
    thread.start()
    assert reached_commit.wait(1)
    assert finished.wait(1)
    assert outcome == ["busy"]
    reader.execute("ROLLBACK")
    reader.close()
    thread.join()

    with write_transaction(writer):
        writer.execute(
            "INSERT INTO issues VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            ("generation-2", "probe", None, "op", "c", "x", None, None, None, "now"),
        )
    writer.close()

    no_snapshot = sqlite3.connect(f"{db.as_uri()}?mode=ro", uri=True, autocommit=True)
    assert no_snapshot.execute("SELECT count(*) FROM issues").fetchone() == (1,)
    second_writer = sqlite3.connect(db, autocommit=True)
    with write_transaction(second_writer):
        second_writer.execute(
            "INSERT INTO issues VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            ("generation-3", "probe", None, "op", "c", "x", None, None, None, "now"),
        )
    assert no_snapshot.execute("SELECT count(*) FROM issues").fetchone() == (2,)
    no_snapshot.close()
    second_writer.close()


@pytest.mark.parametrize(
    ("header_mutation", "suffix"),
    [
        (lambda data: data[:18] + b"\x02" + data[19:], None),
        (lambda data: b"Not SQLite data" + data[15:], None),
        (lambda data: data, "-wal"),
    ],
)
def test_wal_and_unrecognized_headers_refuse_before_connect(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    header_mutation: Callable[[bytes], bytes],
    suffix: str | None,
) -> None:
    _lookup()
    db = _private_db(tmp_path)
    _initialize(db)
    db.write_bytes(header_mutation(db.read_bytes()))
    if suffix is not None:
        sidecar = Path(f"{db}{suffix}")
        sidecar.write_bytes(b"stale")
        sidecar.chmod(0o600)
    before = {
        path.name: (path.read_bytes(), path.stat().st_mtime_ns) for path in db.parent.iterdir()
    }
    called = False

    def forbidden_connect(*_args: object, **_kwargs: object) -> sqlite3.Connection:
        nonlocal called
        called = True
        raise AssertionError("sqlite3 connected before preflight refusal")

    monkeypatch.setattr(sqlite3, "connect", forbidden_connect)
    with pytest.raises(intake_db.IntakeDatabaseError):
        intake_db.open_readonly_intake_db(db)
    assert called is False
    after = {
        path.name: (path.read_bytes(), path.stat().st_mtime_ns) for path in db.parent.iterdir()
    }
    assert after == before


def test_check_overflow_never_confirms_or_reports_no_match(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    db = _private_db(tmp_path)
    for number in range(34):
        _seed_issue(db, f"issue-{number:02}")

    code, result, stderr = _run_check(tmp_path, capsys, db, _request())

    assert code == 0
    assert stderr == ""
    assert isinstance(result, dict)
    assert result["status"] == "candidates"
    assert result["has_more"] is True
    assert len(cast(list[object], result["candidates"])) == 5

    exact_db = _private_db(tmp_path, "exact.sqlite3")
    _seed_issue(exact_db, "issue-exact", link=("owner/repo", 9))
    exact = _request(issue_ref={"repository": "owner/repo", "number": 9})
    code, result, _ = _run_check(tmp_path, capsys, exact_db, exact)
    assert code == 0
    assert isinstance(result, dict) and result["status"] == "match"


def test_check_populated_v1_uses_issue_coordinates(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    db = _private_db(tmp_path)
    connection = sqlite3.connect(db, autocommit=True)
    connection.executescript(cast(str, vars(intake_db)["_V1_SCHEMA"]))
    connection.execute(f"PRAGMA application_id = {intake_db.APPLICATION_ID}")
    connection.execute("PRAGMA user_version = 1")
    connection.execute(
        "INSERT INTO issues VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (
            "legacy-issue",
            "example-lib",
            "python",
            "install",
            "resolver",
            "dependency lookup failed",
            "E_LOOKUP",
            "1.2.3",
            None,
            "now",
        ),
    )
    connection.close()
    db.chmod(0o600)
    before = db.read_bytes()

    code, result, stderr = _run_check(tmp_path, capsys, db, _request())

    assert code == 0
    assert stderr == ""
    assert isinstance(result, dict)
    assert (result["status"], result["issue_id"]) == ("match", "legacy-issue")
    assert db.read_bytes() == before
    verify = sqlite3.connect(db)
    assert verify.execute("PRAGMA user_version").fetchone() == (1,)
    verify.close()


def test_check_code_only_and_validation_streams(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    db = _private_db(tmp_path)
    _seed_issue(db, "issue-code")
    code_only = {
        "target": {"name": "example-lib", "ecosystem": "python"},
        "diagnostic": {"code": "E_LOOKUP"},
    }
    code, result, stderr = _run_check(tmp_path, capsys, db, code_only)
    assert code == 0 and stderr == ""
    assert isinstance(result, dict) and result["status"] == "candidates"
    reason_codes = cast(
        list[str],
        cast(list[dict[str, object]], result["candidates"])[0]["reason_codes"],
    )
    assert "diagnostic_code" in reason_codes

    other_code = {**code_only, "diagnostic": {"code": "E_OTHER"}}
    code, result, _ = _run_check(tmp_path, capsys, db, other_code)
    assert code == 0 and isinstance(result, dict) and result["status"] == "no_match"
    other_target = {**code_only, "target": {"name": "other", "ecosystem": "python"}}
    code, result, _ = _run_check(tmp_path, capsys, db, other_target)
    assert code == 0 and isinstance(result, dict) and result["status"] == "no_match"

    marker = "DO-NOT-ECHO-PLANTED-MARKER"
    invalid = (
        '{"target":{"name":"example-lib","ecosystem":"python"},'
        f'"diagnostic":{{"component":"{marker}"}}}}'
    )
    code, result, stderr = _run_check(tmp_path, capsys, db, invalid)
    assert code == 2
    assert result == ""
    assert marker not in stderr
    assert json.loads(stderr) == {
        "code": "invalid_value",
        "field": "diagnostic",
        "rule": "component_and_condition_together",
    }

    input_path = _write_request(tmp_path, code_only)
    assert main(["check", "--db", str(db), "--input", str(input_path), "--format", "yaml"]) == 2
    streams = capsys.readouterr()
    assert streams.out == ""
    assert json.loads(streams.err) == {
        "code": "invalid_value",
        "field": "format",
        "rule": "json_or_human",
    }

    missing = db.with_name("absent.sqlite3")
    code, result, stderr = _run_check(tmp_path, capsys, missing, code_only, output_format="human")
    assert code == 1 and stderr == ""
    assert isinstance(result, str) and "unavailable" in result


def test_read_snapshot_writer_wrapper_rolls_back_busy_commit(tmp_path: Path) -> None:
    _lookup()
    db = _private_db(tmp_path)
    _initialize(db)
    reader = intake_db.open_readonly_intake_db(db)
    reader.execute("SELECT count(*) FROM issues").fetchone()
    writer = sqlite3.connect(db, autocommit=True, timeout=0.01)
    writer.execute("PRAGMA busy_timeout = 10")

    with (
        pytest.raises(intake_db.IntakeDatabaseError, match="database_busy"),
        write_transaction(writer),
    ):
        writer.execute(
            "INSERT INTO issues VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            ("busy", "probe", None, "op", "c", "x", None, None, None, "now"),
        )
    assert writer.in_transaction is False
    reader.execute("ROLLBACK")
    reader.close()

    with write_transaction(writer):
        writer.execute(
            "INSERT INTO issues VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            ("retry", "probe", None, "op", "c", "x", None, None, None, "now"),
        )
    assert writer.execute("SELECT issue_id FROM issues").fetchall() == [("retry",)]
    writer.close()


@pytest.mark.parametrize("fixture", ["empty", "stale-wal", "stale-shm"])
def test_uninitialized_and_stale_wal_sidecars_refuse_before_connect(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    fixture: str,
) -> None:
    _lookup()
    db = _private_db(tmp_path)
    if fixture == "empty":
        db.touch(mode=0o600)
    else:
        _initialize(db)
        sidecar = Path(f"{db}-{'wal' if fixture == 'stale-wal' else 'shm'}")
        sidecar.write_bytes(b"stale")
        sidecar.chmod(0o600)
    called = False

    def forbidden_connect(*_args: object, **_kwargs: object) -> sqlite3.Connection:
        nonlocal called
        called = True
        raise AssertionError("sqlite3 connected before preflight refusal")

    monkeypatch.setattr(sqlite3, "connect", forbidden_connect)
    with pytest.raises(intake_db.IntakeDatabaseError):
        intake_db.open_readonly_intake_db(db)
    assert called is False


def _record_lookup_policy(
    db: Path,
    issue_id: str,
    *,
    use_issue_coordinates: bool = True,
    applicability_ids: list[str] | None = None,
    guidance: dict[str, object] | None = None,
) -> str:
    decisions = importlib.import_module("incedental.decisions")
    payload: dict[str, object] = {
        "issue_id": issue_id,
        "source_ref": "https://github.com/example/project/issues/41#issuecomment-700",
        "decision_date": "2026-12-14",
        "disposition": "wont_fix",
        "rationale": "The maintainer confirmed the reported behavior is intentional.",
        "attribution": "maintainer_statement",
        "maintainer_attested": True,
        "use_issue_coordinates": use_issue_coordinates,
    }
    if applicability_ids is not None:
        payload["applicability_ids"] = applicability_ids
    if guidance is not None:
        payload["guidance"] = guidance
    value = decisions.read_decision_input(json.dumps(payload).encode())
    return str(decisions.record_decision(value, db).decision_id)


def _policy_from_result(result: dict[str, object]) -> dict[str, object]:
    policy = result.get("policy")
    assert isinstance(policy, dict), "confirmed lookup did not include current policy"
    return policy


def test_check_resolves_version_only_before_confirmation(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    db = _private_db(tmp_path)
    _seed_issue(db, "issue-version", version="1.2.3", link=("owner/repo", 9))
    _record_lookup_policy(db, "issue-version")

    with_revision = _request(dependency_revision="extra-revision")
    code, result, stderr = _run_check(tmp_path, capsys, db, with_revision)
    assert code == 0 and stderr == ""
    assert isinstance(result, dict) and result["status"] == "match"
    assert result["issue_id"] == "issue-version"
    assert _policy_from_result(result)["suppress"] is True

    changed_version = _request(dependency_version="9.9.9", dependency_revision="extra-revision")
    _, uncovered, _ = _run_check(tmp_path, capsys, db, changed_version)
    assert isinstance(uncovered, dict) and uncovered["status"] == "candidates"
    assert "policy" not in uncovered

    referenced = _request(
        issue_ref={"repository": "owner/repo", "number": 9},
        dependency_revision="extra-revision",
    )
    _, linked, _ = _run_check(tmp_path, capsys, db, referenced)
    assert isinstance(linked, dict) and linked["status"] == "match"
    assert _policy_from_result(linked)["suppress"] is True

    _seed_issue(db, "issue-competing", version="1.2.3")
    _, ambiguous, _ = _run_check(tmp_path, capsys, db, with_revision)
    assert isinstance(ambiguous, dict) and ambiguous["status"] == "candidates"
    assert "policy" not in ambiguous


def test_check_independent_version_still_requires_revision(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    db = _private_db(tmp_path)
    _seed_issue(db, "issue-revision", version=None, link=("owner/repo", 10))
    with sqlite3.connect(db) as connection:
        connection.execute(
            "UPDATE issues SET dependency_revision='rev-one' WHERE issue_id=?", ("issue-revision",)
        )
        connection.execute(
            "INSERT INTO issue_applicability VALUES "
            "('scope-rev','issue-revision',NULL,'rev-one',1,'verified revision')"
        )
        connection.commit()
    _record_lookup_policy(
        db,
        "issue-revision",
        use_issue_coordinates=False,
        applicability_ids=["scope-rev"],
        guidance={"text": "Keep revision one.", "applicability_id": "scope-rev"},
    )

    matching = _request(dependency_version="99.0", dependency_revision="rev-one")
    _, matched, _ = _run_check(tmp_path, capsys, db, matching)
    assert isinstance(matched, dict) and matched["status"] == "match"
    policy = _policy_from_result(matched)
    assert policy["guidance"] == "Keep revision one."

    for label, revision in (("missing", None), ("different", "rev-two")):
        request = _request(dependency_version="99.0")
        if revision is not None:
            request["dependency_revision"] = revision
        _, withheld, _ = _run_check(tmp_path, capsys, db, request)
        assert isinstance(withheld, dict), label
        assert withheld["status"] != "match", label
        assert "policy" not in withheld, label

    referenced = _request(
        issue_ref={"repository": "owner/repo", "number": 10},
        dependency_version="99.0",
        dependency_revision="rev-one",
    )
    _, linked, _ = _run_check(tmp_path, capsys, db, referenced)
    assert isinstance(linked, dict) and linked["status"] == "match"


def test_check_revoked_scope_loses_authority(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    db = _private_db(tmp_path)
    _seed_issue(db, "issue-revoked", version="1.2.3")
    with sqlite3.connect(db) as connection:
        connection.execute(
            "INSERT INTO issue_applicability VALUES "
            "('scope-decision','issue-revoked','1.2.3',NULL,0,'decision')"
        )
        connection.execute(
            "INSERT INTO issue_applicability VALUES "
            "('scope-guidance','issue-revoked','1.2.3',NULL,0,'guidance')"
        )
        connection.commit()
    _record_lookup_policy(
        db,
        "issue-revoked",
        use_issue_coordinates=False,
        applicability_ids=["scope-decision"],
        guidance={"text": "Retain the scoped workaround.", "applicability_id": "scope-guidance"},
    )

    _, before, _ = _run_check(tmp_path, capsys, db, _request())
    assert isinstance(before, dict) and before["status"] == "match"
    before_policy = _policy_from_result(before)
    assert before_policy["suppress"] is True
    assert before_policy["guidance"] == "Retain the scoped workaround."

    with sqlite3.connect(db) as connection:
        connection.execute("DELETE FROM issue_applicability WHERE id='scope-decision'")
        connection.commit()
    _, decision_revoked, _ = _run_check(tmp_path, capsys, db, _request())
    assert isinstance(decision_revoked, dict) and decision_revoked["status"] == "match"
    decision_policy = _policy_from_result(decision_revoked)
    assert decision_policy["suppress"] is False
    assert decision_policy["guidance"] == "Retain the scoped workaround."

    with sqlite3.connect(db) as connection:
        connection.execute("DELETE FROM issue_applicability WHERE id='scope-guidance'")
        connection.commit()
    _, all_revoked, _ = _run_check(tmp_path, capsys, db, _request())
    assert isinstance(all_revoked, dict) and all_revoked["status"] == "match"
    final_policy = _policy_from_result(all_revoked)
    assert final_policy["suppress"] is False
    assert "guidance" not in final_policy
