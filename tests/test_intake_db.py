"""Private SQLite schema migration, recovery, and path-safety controls."""

import json
import os
import sqlite3
import stat
import subprocess
import sys
from pathlib import Path

import pytest

from incedental import intake_db

PROJECT_ROOT = Path(__file__).parents[1]
SOURCE_ROOT = PROJECT_ROOT / "src"
V1_SCHEMA = """
CREATE TABLE issues (
    issue_id TEXT PRIMARY KEY, target_name TEXT NOT NULL, target_ecosystem TEXT,
    operation TEXT NOT NULL, diagnostic_component TEXT NOT NULL,
    diagnostic_condition TEXT NOT NULL, diagnostic_code TEXT,
    dependency_version TEXT, dependency_revision TEXT, created_at TEXT NOT NULL
);
CREATE INDEX issues_strong_match ON issues (
    target_name, target_ecosystem, operation, diagnostic_component,
    diagnostic_condition, dependency_version, dependency_revision
);
CREATE TABLE observations (
    observation_id TEXT PRIMARY KEY, submission_key TEXT NOT NULL UNIQUE,
    caller_hash TEXT NOT NULL, caller_json TEXT NOT NULL, receipt_json BLOB NOT NULL,
    issue_id TEXT REFERENCES issues(issue_id), accepted_at TEXT NOT NULL,
    title TEXT NOT NULL, observed_behavior TEXT NOT NULL, expected_behavior TEXT,
    reproduction TEXT, diagnostic_text TEXT, workaround TEXT,
    external_links_json TEXT NOT NULL, dependency_version TEXT,
    dependency_revision TEXT, agent TEXT, target_name TEXT, target_ecosystem TEXT,
    project_name TEXT, project_repository TEXT, project_revision TEXT,
    project_name_source TEXT, project_repository_source TEXT,
    project_revision_source TEXT
);
CREATE INDEX observations_issue ON observations(issue_id);
CREATE TABLE publishable_texts (
    observation_id TEXT PRIMARY KEY REFERENCES observations(observation_id) ON DELETE CASCADE,
    text TEXT NOT NULL
);
CREATE TABLE match_candidates (
    observation_id TEXT NOT NULL REFERENCES observations(observation_id) ON DELETE CASCADE,
    issue_id TEXT NOT NULL REFERENCES issues(issue_id), rank INTEGER NOT NULL,
    reason TEXT NOT NULL, PRIMARY KEY (observation_id, issue_id)
);
"""


def _private_db(tmp_path: Path, name: str = "intake.sqlite3") -> Path:
    parent = tmp_path / "private"
    parent.mkdir(mode=0o700)
    return parent / name


def _v1_store(path: Path) -> bytes:
    receipt = b'{"schema_version":1,"observation_id":"obs-1","status":"pending"}\n'
    connection = sqlite3.connect(path, autocommit=True)
    connection.executescript(V1_SCHEMA)
    connection.execute(f"PRAGMA application_id = {intake_db.APPLICATION_ID}")
    connection.execute("PRAGMA user_version = 1")
    connection.execute(
        "INSERT INTO issues VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        ("issue-1", "example-lib", "python", "parse", "decoder", "missing", "E1", "1", None, "now"),
    )
    connection.execute(
        "INSERT INTO observations VALUES "
        "(?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (
            "obs-1",
            "key-1",
            "hash",
            "{}",
            receipt,
            None,
            "now",
            "title",
            "private evidence",
            None,
            None,
            "diagnostic",
            None,
            "[]",
            "1",
            None,
            "agent",
            "example-lib",
            "python",
            "project",
            "example/project",
            "rev",
            "caller",
            "caller",
            "caller",
        ),
    )
    connection.execute("INSERT INTO publishable_texts VALUES ('obs-1', 'public')")
    connection.close()
    path.chmod(0o600)
    return receipt


def _tables(connection: sqlite3.Connection) -> set[str]:
    return {
        str(row[0])
        for row in connection.execute(
            "SELECT name FROM sqlite_schema WHERE type = 'table' AND name NOT LIKE 'sqlite_%'"
        )
    }


def test_v1_store_upgrades_atomically_preserving_rows_and_receipt(tmp_path: Path) -> None:
    db = _private_db(tmp_path)
    receipt = _v1_store(db)

    connection = intake_db.open_intake_db(db)

    assert intake_db.DATABASE_SCHEMA_VERSION == 4
    assert connection.execute("PRAGMA user_version").fetchone() == (4,)
    assert connection.execute("SELECT issue_id FROM issues").fetchone() == ("issue-1",)
    assert connection.execute(
        "SELECT observation_id, receipt_json FROM observations"
    ).fetchone() == (
        "obs-1",
        receipt,
    )
    assert connection.execute("SELECT observation_id, state FROM processing_state").fetchone() == (
        "obs-1",
        "pending",
    )
    assert {
        "issue_links",
        "issue_applicability",
        "issue_guidance",
        "processing_state",
        "authorization_events",
    } <= _tables(connection)
    connection.close()


def test_failed_v2_statement_rolls_back_v1_schema_and_data(tmp_path: Path) -> None:
    db = _private_db(tmp_path)
    receipt = _v1_store(db)
    connection = sqlite3.connect(db, autocommit=True)
    connection.execute("PRAGMA foreign_keys = ON")

    with (
        pytest.raises(RuntimeError, match="injected migration fault"),
        intake_db.write_transaction(connection),
    ):
        intake_db.migrate_schema(
            connection,
            after_statement=lambda number: (
                (_ for _ in ()).throw(RuntimeError("injected migration fault"))
                if number == 1
                else None
            ),
        )

    assert connection.execute("PRAGMA user_version").fetchone() == (1,)
    assert connection.execute("SELECT receipt_json FROM observations").fetchone() == (receipt,)
    assert "issue_links" not in _tables(connection)
    connection.close()


@pytest.mark.parametrize("kind", ["newer", "foreign", "unidentified"])
def test_refused_store_is_byte_identical(tmp_path: Path, kind: str) -> None:
    db = _private_db(tmp_path)
    connection = sqlite3.connect(db)
    connection.execute("CREATE TABLE unrelated (value TEXT)")
    if kind == "newer":
        connection.execute(f"PRAGMA application_id = {intake_db.APPLICATION_ID}")
        connection.execute("PRAGMA user_version = 99")
    elif kind == "foreign":
        connection.execute("PRAGMA application_id = 1234")
        connection.execute("PRAGMA user_version = 1")
    connection.commit()
    connection.close()
    db.chmod(0o600)
    before = db.read_bytes()

    with pytest.raises(intake_db.IntakeDatabaseError) as captured:
        intake_db.open_intake_db(db)

    assert captured.value.reason == "unsupported_schema"
    assert db.read_bytes() == before


def test_missing_required_v1_table_is_refused_without_migration(tmp_path: Path) -> None:
    db = _private_db(tmp_path)
    _v1_store(db)
    connection = sqlite3.connect(db)
    connection.execute("DROP TABLE match_candidates")
    connection.commit()
    connection.close()
    before = db.read_bytes()

    with pytest.raises(intake_db.IntakeDatabaseError, match="unsupported_schema"):
        intake_db.open_intake_db(db)

    assert db.read_bytes() == before


def test_fresh_schema_uses_v4_constraints_and_pending_trigger(tmp_path: Path) -> None:
    db = _private_db(tmp_path)
    connection = intake_db.open_intake_db(db)
    with intake_db.write_transaction(connection):
        intake_db.initialize_schema(connection)
        connection.execute(
            "INSERT INTO observations (observation_id, submission_key, caller_hash, caller_json, "
            "receipt_json, accepted_at, title, observed_behavior, external_links_json) "
            "VALUES ('obs-new', 'key-new', 'hash', '{}', X'7B7D', 'now', 'title', 'private', '[]')"
        )
    assert connection.execute("PRAGMA user_version").fetchone() == (4,)
    assert connection.execute("SELECT * FROM processing_state").fetchone() == (
        "obs-new",
        "pending",
    )
    with pytest.raises(sqlite3.IntegrityError):
        connection.execute(
            "INSERT INTO issue_applicability "
            "(id, issue_id, version_independent, evidence) VALUES ('a', 'missing', 2, 'bad')"
        )
    connection.close()


def test_private_modes_hold_under_permissive_umask_with_live_journal(tmp_path: Path) -> None:
    db = _private_db(tmp_path)
    old_umask = os.umask(0)
    try:
        connection = intake_db.open_intake_db(db)
        connection.execute("BEGIN IMMEDIATE")
        intake_db.initialize_schema(connection)
        journal = Path(f"{db}-journal")
        assert journal.exists()
        assert stat.S_IMODE(db.parent.stat().st_mode) == 0o700
        assert stat.S_IMODE(db.stat().st_mode) == 0o600
        assert stat.S_IMODE(journal.stat().st_mode) == 0o600
        connection.execute("ROLLBACK")
        connection.close()
    finally:
        os.umask(old_umask)


def test_optional_journal_uses_one_metadata_snapshot(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    db = _private_db(tmp_path)
    db.touch(mode=0o600)
    journal = Path(f"{db}-journal")
    journal.touch(mode=0o600)
    original_lstat = Path.lstat
    journal_lookups = 0

    def disappearing_after_snapshot(path: Path) -> os.stat_result:
        nonlocal journal_lookups
        if path == journal:
            journal_lookups += 1
            if journal_lookups > 1:
                raise FileNotFoundError(journal)
        return original_lstat(path)

    monkeypatch.setattr(Path, "lstat", disappearing_after_snapshot)

    intake_db._require_private_sidecars(db)

    assert journal_lookups == 1


def test_readonly_optional_journal_can_disappear_before_snapshot(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    db = _private_db(tmp_path)
    connection = intake_db.open_intake_db(db)
    with intake_db.write_transaction(connection):
        intake_db.initialize_schema(connection)
    connection.close()
    journal = Path(f"{db}-journal")
    journal.touch(mode=0o600)
    original_lstat = Path.lstat
    journal_lookups = 0

    def disappearing_journal(path: Path) -> os.stat_result:
        nonlocal journal_lookups
        if path == journal:
            journal_lookups += 1
            raise FileNotFoundError(journal)
        return original_lstat(path)

    monkeypatch.setattr(Path, "lstat", disappearing_journal)

    readonly = intake_db.open_readonly_intake_db(db)
    readonly.close()

    assert journal_lookups == 1


@pytest.mark.parametrize("unsafe", ["symlink", "hardlink", "parent", "sidecar"])
def test_unsafe_paths_fail_closed_preserving_bytes(tmp_path: Path, unsafe: str) -> None:
    db = _private_db(tmp_path)
    protected = tmp_path / "protected"
    protected.write_bytes(b"do not replace")
    protected.chmod(0o600)
    if unsafe == "symlink":
        db.symlink_to(protected)
    elif unsafe == "hardlink":
        os.link(protected, db)
    elif unsafe == "parent":
        db.parent.chmod(0o755)
    else:
        db.touch(mode=0o600)
        Path(f"{db}-journal").symlink_to(protected)

    with pytest.raises(intake_db.IntakeDatabaseError):
        intake_db.open_intake_db(db)

    assert protected.read_bytes() == b"do not replace"


@pytest.mark.parametrize("platform", ["linux", "darwin"])
def test_default_location_by_platform(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, platform: str
) -> None:
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: home))
    monkeypatch.setattr(sys, "platform", platform)
    fallback = home / ("Library/Application Support" if platform == "darwin" else ".local/share")
    for value in (None, "", "relative"):
        if value is None:
            monkeypatch.delenv("XDG_DATA_HOME", raising=False)
        else:
            monkeypatch.setenv("XDG_DATA_HOME", value)
        assert intake_db.default_db_path() == fallback / "incedental/intake.sqlite3"
    absolute = tmp_path / "xdg"
    monkeypatch.setenv("XDG_DATA_HOME", str(absolute))
    expected = fallback if platform == "darwin" else absolute
    assert intake_db.default_db_path() == expected / "incedental/intake.sqlite3"


def test_busy_timeout_is_retryable_after_lock_release(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    db = _private_db(tmp_path)
    first = intake_db.open_intake_db(db)
    with intake_db.write_transaction(first):
        intake_db.initialize_schema(first)
    first.execute("BEGIN IMMEDIATE")
    monkeypatch.setattr(intake_db, "BUSY_TIMEOUT_SECONDS", 0.05)
    second = intake_db.open_intake_db(db)
    with (
        pytest.raises(intake_db.IntakeDatabaseError, match="database_busy"),
        intake_db.write_transaction(second),
    ):
        pass
    first.execute("ROLLBACK")
    with intake_db.write_transaction(second):
        second.execute("SELECT 1")
    first.close()
    second.close()


def test_killed_uncommitted_writer_leaves_no_partial_rows(tmp_path: Path) -> None:
    db = _private_db(tmp_path)
    connection = intake_db.open_intake_db(db)
    with intake_db.write_transaction(connection):
        intake_db.initialize_schema(connection)
    connection.close()
    script = (
        "import os, sqlite3, sys; "
        "c=sqlite3.connect(sys.argv[1], autocommit=True); c.execute('PRAGMA foreign_keys=ON'); "
        "c.execute('BEGIN IMMEDIATE'); "
        'c.execute("INSERT INTO issues VALUES '
        "('partial','x',NULL,'op','c','d',NULL,NULL,NULL,'now')\"); "
        "os._exit(23)"
    )
    result = subprocess.run([sys.executable, "-c", script, str(db)], check=False, timeout=10)
    assert result.returncode == 23
    reopened = intake_db.open_intake_db(db)
    assert reopened.execute("SELECT count(*) FROM issues").fetchone() == (0,)
    reopened.close()


def _concurrent_payload(key: str, evidence: str) -> dict[str, object]:
    return {
        "submission_key": key,
        "target": {"name": "race-lib", "ecosystem": "python"},
        "title": "Concurrent failure",
        "observed_behavior": evidence,
        "operation": "parse",
        "diagnostic": {"component": "decoder", "condition": "missing field"},
        "dependency_version": "1.0",
    }


def _assert_two_worker_serialized_outcome(
    db: Path,
    workers: list[subprocess.Popen[bytes]],
    results: list[tuple[bytes, bytes]],
) -> None:
    for worker, (_, stderr) in zip(workers, results, strict=True):
        assert worker.returncode == 0, stderr.decode("utf-8", "replace")
    receipts = [json.loads(stdout) for stdout, _ in results]
    assert {receipt["status"] for receipt in receipts} == {"created", "recurrence"}
    assert len({receipt["issue_id"] for receipt in receipts}) == 1

    with sqlite3.connect(db) as connection:
        assert connection.execute("SELECT count(*) FROM issues").fetchone() == (1,)
        assert connection.execute("SELECT count(*) FROM observations").fetchone() == (2,)
        assert connection.execute(
            "SELECT observed_behavior FROM observations ORDER BY observed_behavior"
        ).fetchall() == [("private evidence one",), ("private evidence two",)]


def test_fresh_key_processes_serialize_matching_and_preserve_evidence(tmp_path: Path) -> None:
    db = tmp_path / "race" / "intake.sqlite3"
    environment = {**os.environ, "PYTHONPATH": str(SOURCE_ROOT), "PATH": ""}
    command = [sys.executable, "-m", "incedental", "log", "--db", str(db)]
    payloads = [
        _concurrent_payload("race-one", "private evidence one"),
        _concurrent_payload("race-two", "private evidence two"),
    ]
    workers = [
        subprocess.Popen(
            command,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            env=environment,
            cwd=tmp_path,
        )
        for _ in payloads
    ]
    for worker, payload in zip(workers, payloads, strict=True):
        assert worker.stdin is not None
        worker.stdin.write(json.dumps(payload).encode())
        worker.stdin.close()
        worker.stdin = None
    results = [worker.communicate(timeout=20) for worker in workers]
    _assert_two_worker_serialized_outcome(db, workers, results)

    for payload, (expected, _) in zip(payloads, results, strict=True):
        replay = subprocess.run(
            command,
            input=json.dumps(payload).encode(),
            capture_output=True,
            check=False,
            timeout=20,
            env=environment,
            cwd=tmp_path,
        )
        assert replay.returncode == 0
        assert replay.stdout == expected


_STALE_CANDIDATE_WORKER = """
import json
import sys
import time
from pathlib import Path
from unittest import mock

from incedental import intake, intake_db, intake_store

payload_path = Path(sys.argv[1])
database = Path(sys.argv[2])
barrier = Path(sys.argv[3])
payload = json.loads(payload_path.read_text(encoding="utf-8"))
connection = intake_db.open_existing_intake_db(database)
if connection is None:
    raise SystemExit("fixture database is missing")
stale_candidates = intake_store._fingerprint_candidates(connection, payload)
connection.close()
ready = barrier / str(payload["submission_key"])
ready.write_text("ready", encoding="utf-8")
deadline = time.monotonic() + 10
while len(tuple(barrier.iterdir())) < 2 and time.monotonic() < deadline:
    time.sleep(0.01)
if len(tuple(barrier.iterdir())) < 2:
    raise SystemExit("stale-candidate barrier timed out")
with mock.patch.object(intake_store, "_fingerprint_candidates", return_value=stale_candidates):
    code, stdout, stderr = intake.run_log(
        input_path=str(payload_path),
        db_path=database,
        cwd=barrier.parent,
    )
sys.stdout.buffer.write(stdout)
sys.stderr.buffer.write(stderr)
raise SystemExit(code)
"""


def test_stale_candidate_selection_fails_same_two_worker_assertion(tmp_path: Path) -> None:
    """Prove stale production candidate selection breaks the serialized outcome contract."""
    db = _private_db(tmp_path)
    connection = intake_db.open_intake_db(db)
    with intake_db.write_transaction(connection):
        intake_db.initialize_schema(connection)
    connection.close()
    barrier = tmp_path / "stale-barrier"
    barrier.mkdir()
    payloads = [
        _concurrent_payload("race-one", "private evidence one"),
        _concurrent_payload("race-two", "private evidence two"),
    ]
    payload_paths = []
    for payload in payloads:
        path = tmp_path / f"{payload['submission_key']}.json"
        path.write_text(json.dumps(payload), encoding="utf-8")
        payload_paths.append(path)
    environment = {**os.environ, "PYTHONPATH": str(SOURCE_ROOT), "PATH": ""}
    workers = [
        subprocess.Popen(
            [sys.executable, "-c", _STALE_CANDIDATE_WORKER, str(path), str(db), str(barrier)],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            env=environment,
            cwd=tmp_path,
        )
        for path in payload_paths
    ]
    results = [worker.communicate(timeout=20) for worker in workers]

    with pytest.raises(AssertionError):
        _assert_two_worker_serialized_outcome(db, workers, results)
    assert {json.loads(stdout)["status"] for stdout, _ in results} == {"created"}
    with sqlite3.connect(db) as reopened:
        assert reopened.execute("SELECT count(*) FROM issues").fetchone() == (2,)
        assert reopened.execute("SELECT count(*) FROM observations").fetchone() == (2,)


@pytest.mark.parametrize("xdg_value", [None, "", "relative-data"])
def test_cli_default_location_falls_back_to_isolated_home(
    tmp_path: Path, xdg_value: str | None
) -> None:
    home = tmp_path / "home"
    cwd = tmp_path / "cwd"
    home.mkdir()
    cwd.mkdir()
    environment = {
        **os.environ,
        "PYTHONPATH": str(SOURCE_ROOT),
        "HOME": str(home),
        "PATH": "",
    }
    if xdg_value is None:
        environment.pop("XDG_DATA_HOME", None)
    else:
        environment["XDG_DATA_HOME"] = xdg_value
    result = subprocess.run(
        [sys.executable, "-m", "incedental", "log"],
        input=json.dumps(_concurrent_payload(f"location-{xdg_value}", "evidence")).encode(),
        capture_output=True,
        check=False,
        timeout=20,
        env=environment,
        cwd=cwd,
    )
    assert result.returncode == 0, result.stderr.decode("utf-8", "replace")
    base = "Library/Application Support" if sys.platform == "darwin" else ".local/share"
    assert (home / base / "incedental/intake.sqlite3").is_file()
    assert not (cwd / "relative-data").exists()


def test_cli_absolute_xdg_and_override_create_only_selected_database(tmp_path: Path) -> None:
    home = tmp_path / "home"
    cwd = tmp_path / "cwd"
    xdg = tmp_path / "xdg"
    override = tmp_path / "override" / "intake.sqlite3"
    home.mkdir()
    cwd.mkdir()
    environment = {
        **os.environ,
        "PYTHONPATH": str(SOURCE_ROOT),
        "HOME": str(home),
        "XDG_DATA_HOME": str(xdg),
        "PATH": "",
    }
    default_result = subprocess.run(
        [sys.executable, "-m", "incedental", "log"],
        input=json.dumps(_concurrent_payload("absolute-xdg", "evidence")).encode(),
        capture_output=True,
        check=False,
        timeout=20,
        env=environment,
        cwd=cwd,
    )
    assert default_result.returncode == 0
    xdg_db = xdg / "incedental/intake.sqlite3"
    mac_db = home / "Library/Application Support/incedental/intake.sqlite3"
    selected = mac_db if sys.platform == "darwin" else xdg_db
    assert selected.is_file()
    assert not (xdg_db if sys.platform == "darwin" else mac_db).exists()
    selected.unlink()
    selected.parent.rmdir()

    override_result = subprocess.run(
        [sys.executable, "-m", "incedental", "log", "--db", str(override)],
        input=json.dumps(_concurrent_payload("override", "evidence")).encode(),
        capture_output=True,
        check=False,
        timeout=20,
        env=environment,
        cwd=cwd,
    )
    assert override_result.returncode == 0
    assert override.is_file()
    assert not xdg_db.exists() and not mac_db.exists()
    assert not (home / ".local/share/incedental/intake.sqlite3").exists()
