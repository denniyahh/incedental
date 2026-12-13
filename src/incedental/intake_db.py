"""Private SQLite connection, metadata, and schema primitives for intake."""

import os
import sqlite3
import stat
import sys
import time
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

APPLICATION_ID = 0x494E4344
SCHEMA_VERSION = 1
PRIVATE_DIRECTORY_MODE = 0o700
PRIVATE_FILE_MODE = 0o600
BUSY_TIMEOUT_SECONDS = 5.0


class IntakeDatabaseError(OSError):
    """The intake store could not be opened or identified safely."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


def default_db_path() -> Path:
    """Return the private per-user intake database path for this platform."""
    if sys.platform == "darwin":
        base = Path.home() / "Library" / "Application Support"
    else:
        configured = os.environ.get("XDG_DATA_HOME")
        candidate = Path(configured) if configured else None
        base = (
            candidate
            if candidate is not None and candidate.is_absolute()
            else Path.home() / ".local/share"
        )
    return base / "incedental" / "intake.sqlite3"


def _require_private_directory(path: Path) -> None:
    try:
        info = path.lstat()
    except OSError as error:
        raise IntakeDatabaseError("database_parent_unavailable") from error
    if (
        not stat.S_ISDIR(info.st_mode)
        or stat.S_IMODE(info.st_mode) != PRIVATE_DIRECTORY_MODE
        or info.st_uid != os.geteuid()
    ):
        raise IntakeDatabaseError("database_parent_unsafe")


def _require_private_file(path: Path) -> None:
    try:
        info = path.lstat()
    except OSError as error:
        raise IntakeDatabaseError("database_unavailable") from error
    if (
        not stat.S_ISREG(info.st_mode)
        or stat.S_IMODE(info.st_mode) != PRIVATE_FILE_MODE
        or info.st_uid != os.geteuid()
        or info.st_nlink != 1
    ):
        raise IntakeDatabaseError("database_metadata_unsafe")


def _prepare_path(path: Path | None) -> Path:
    selected = default_db_path() if path is None else path.expanduser()
    try:
        selected = selected.absolute()
        parent_existed = selected.parent.exists()
        selected.parent.mkdir(parents=True, mode=PRIVATE_DIRECTORY_MODE, exist_ok=True)
        if not parent_existed:
            selected.parent.chmod(PRIVATE_DIRECTORY_MODE)
    except (OSError, RuntimeError, ValueError) as error:
        raise IntakeDatabaseError("database_parent_unavailable") from error
    _require_private_directory(selected.parent)
    try:
        descriptor = os.open(
            selected,
            os.O_CREAT | os.O_EXCL | os.O_RDWR | getattr(os, "O_NOFOLLOW", 0),
            PRIVATE_FILE_MODE,
        )
    except FileExistsError:
        _require_private_file(selected)
    except OSError as error:
        raise IntakeDatabaseError("database_unavailable") from error
    else:
        try:
            os.fchmod(descriptor, PRIVATE_FILE_MODE)
            info = os.fstat(descriptor)
            if not stat.S_ISREG(info.st_mode) or info.st_uid != os.geteuid() or info.st_nlink != 1:
                raise IntakeDatabaseError("database_metadata_unsafe")
        finally:
            os.close(descriptor)
        _require_private_file(selected)
    return selected


def open_intake_db(path: Path | None) -> sqlite3.Connection:
    """Open a private SQLite store without beginning or initializing a transaction."""
    selected = _prepare_path(path)
    try:
        connection = sqlite3.connect(
            selected,
            autocommit=True,
            timeout=BUSY_TIMEOUT_SECONDS,
        )
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute(f"PRAGMA busy_timeout = {int(BUSY_TIMEOUT_SECONDS * 1000)}")
        connection.execute("PRAGMA temp_store = MEMORY")
    except sqlite3.Error as error:
        raise IntakeDatabaseError("database_unavailable") from error
    return connection


@contextmanager
def write_transaction(connection: sqlite3.Connection) -> Iterator[None]:
    """Hold one bounded immediate transaction and roll it back on every failure."""
    deadline = time.monotonic() + BUSY_TIMEOUT_SECONDS
    while True:
        try:
            connection.execute("BEGIN IMMEDIATE")
            break
        except sqlite3.OperationalError as error:
            if "locked" not in str(error).lower() or time.monotonic() >= deadline:
                raise IntakeDatabaseError("database_busy") from error
            time.sleep(0.05)
    try:
        yield
    except BaseException:
        connection.execute("ROLLBACK")
        raise
    else:
        connection.execute("COMMIT")


def initialize_schema(connection: sqlite3.Connection) -> None:
    """Identify or initialize the version-one schema inside a writer transaction."""
    application_id = int(connection.execute("PRAGMA application_id").fetchone()[0])
    version = int(connection.execute("PRAGMA user_version").fetchone()[0])
    table_count = int(
        connection.execute(
            "SELECT count(*) FROM sqlite_schema WHERE type = 'table' AND name NOT LIKE 'sqlite_%'"
        ).fetchone()[0]
    )
    if application_id not in (0, APPLICATION_ID):
        raise IntakeDatabaseError("foreign_database")
    if version > SCHEMA_VERSION:
        raise IntakeDatabaseError("unsupported_schema")
    if (application_id == 0 or version == 0) and table_count:
        raise IntakeDatabaseError("foreign_database")
    if version == SCHEMA_VERSION:
        if application_id != APPLICATION_ID:
            raise IntakeDatabaseError("foreign_database")
        return
    schema = """
        CREATE TABLE issues (
            issue_id TEXT PRIMARY KEY,
            target_name TEXT NOT NULL,
            target_ecosystem TEXT,
            operation TEXT NOT NULL,
            diagnostic_component TEXT NOT NULL,
            diagnostic_condition TEXT NOT NULL,
            diagnostic_code TEXT,
            dependency_version TEXT,
            dependency_revision TEXT,
            created_at TEXT NOT NULL
        );
        CREATE INDEX issues_strong_match ON issues (
            target_name, target_ecosystem, operation,
            diagnostic_component, diagnostic_condition,
            dependency_version, dependency_revision
        );
        CREATE TABLE observations (
            observation_id TEXT PRIMARY KEY,
            submission_key TEXT NOT NULL UNIQUE,
            caller_hash TEXT NOT NULL,
            caller_json TEXT NOT NULL,
            receipt_json BLOB NOT NULL,
            issue_id TEXT REFERENCES issues(issue_id),
            accepted_at TEXT NOT NULL,
            title TEXT NOT NULL,
            observed_behavior TEXT NOT NULL,
            expected_behavior TEXT,
            reproduction TEXT,
            diagnostic_text TEXT,
            workaround TEXT,
            external_links_json TEXT NOT NULL,
            dependency_version TEXT,
            dependency_revision TEXT,
            agent TEXT,
            target_name TEXT,
            target_ecosystem TEXT,
            project_name TEXT,
            project_repository TEXT,
            project_revision TEXT,
            project_name_source TEXT,
            project_repository_source TEXT,
            project_revision_source TEXT
        );
        CREATE INDEX observations_issue ON observations(issue_id);
        CREATE TABLE publishable_texts (
            observation_id TEXT PRIMARY KEY
                REFERENCES observations(observation_id) ON DELETE CASCADE,
            text TEXT NOT NULL
        );
        CREATE TABLE match_candidates (
            observation_id TEXT NOT NULL REFERENCES observations(observation_id) ON DELETE CASCADE,
            issue_id TEXT NOT NULL REFERENCES issues(issue_id),
            rank INTEGER NOT NULL,
            reason TEXT NOT NULL,
            PRIMARY KEY (observation_id, issue_id)
        );
        """
    for statement in schema.split(";"):
        if statement.strip():
            connection.execute(statement)
    connection.execute(f"PRAGMA application_id = {APPLICATION_ID}")
    connection.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")
