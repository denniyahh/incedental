"""Private SQLite connection, metadata, and schema primitives for intake."""

import os
import sqlite3
import stat
import sys
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path

APPLICATION_ID = 0x494E4344
# Receipt JSON has an independent compatibility contract used by intake_store.
SCHEMA_VERSION = 1
DATABASE_SCHEMA_VERSION = 4
PRIVATE_DIRECTORY_MODE = 0o700
PRIVATE_FILE_MODE = 0o600
BUSY_TIMEOUT_SECONDS = 5.0
_SIDECAR_SUFFIXES = ("-journal", "-wal", "-shm")
_SQLITE_HEADER_SIZE = 100
_SQLITE_MAGIC = b"SQLite format 3\x00"
_V1_TABLES = {"issues", "observations", "publishable_texts", "match_candidates"}
_V2_TABLES = {
    *_V1_TABLES,
    "issue_links",
    "issue_applicability",
    "issue_guidance",
    "processing_state",
    "authorization_events",
}
_V3_TABLES = {
    *_V2_TABLES,
    "upstream_decisions",
    "upstream_decision_applicability",
    "upstream_decision_guidance",
    "upstream_decision_changes",
    "upstream_decision_bindings",
}
_V3_TRIGGERS = {
    "applicability_binding_invalidate_delete",
    "applicability_binding_invalidate_replace",
    "applicability_binding_invalidate_update",
}
_V4_CORE_TABLES = {
    *_V3_TABLES,
    "repository_policies",
    "issue_destinations",
    "task_grants",
    "task_grant_events",
    "investigation_claims",
    "verification_records",
    "publication_actions",
    "publication_effects",
}
# Readers accept a schema 4 store without the other late tables; a writer adds them.
_V4_TABLES = {*_V4_CORE_TABLES, "repository_policy_constraints"}


class IntakeDatabaseError(OSError):
    """The intake store could not be opened or identified safely."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


class ReadonlyIntakeConnection(sqlite3.Connection):
    """A verified read transaction with immutable schema capability metadata."""

    schema_version: int
    schema_tables: frozenset[str]
    database_path: Path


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


def _require_private_file(path: Path, *, info: os.stat_result | None = None) -> None:
    if info is None:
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


def _require_private_sidecars(path: Path) -> None:
    for suffix in _SIDECAR_SUFFIXES:
        sidecar = Path(f"{path}{suffix}")
        try:
            info = sidecar.lstat()
        except FileNotFoundError:
            continue
        _require_private_file(sidecar, info=info)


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
    _require_private_sidecars(selected)
    return selected


def open_existing_intake_db(path: Path | None) -> sqlite3.Connection | None:
    """Open an existing private store without creating or migrating it."""
    selected = default_db_path() if path is None else path.expanduser()
    try:
        selected = selected.absolute()
        selected.lstat()
    except FileNotFoundError:
        return None
    except (OSError, RuntimeError, ValueError) as error:
        raise IntakeDatabaseError("database_unavailable") from error
    _require_private_directory(selected.parent)
    _require_private_file(selected)
    _require_private_sidecars(selected)
    connection: sqlite3.Connection | None = None
    try:
        connection = sqlite3.connect(
            f"{selected.as_uri()}?mode=rw",
            uri=True,
            autocommit=True,
            timeout=BUSY_TIMEOUT_SECONDS,
        )
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute(f"PRAGMA busy_timeout = {int(BUSY_TIMEOUT_SECONDS * 1000)}")
        connection.execute("PRAGMA temp_store = MEMORY")
        connection.execute("BEGIN")
        try:
            application_id, version, tables = _schema_identity(connection)
        finally:
            connection.execute("COMMIT")
        if application_id == 0 and version == 0 and not tables:
            return connection
        if application_id != APPLICATION_ID or version < 1 or version > DATABASE_SCHEMA_VERSION:
            raise IntakeDatabaseError("unsupported_schema")
        _require_schema_capabilities(connection, version, tables)
        _require_private_file(selected)
        _require_private_sidecars(selected)
    except IntakeDatabaseError:
        if connection is not None:
            connection.close()
        raise
    except sqlite3.Error as error:
        if connection is not None:
            connection.close()
        raise IntakeDatabaseError("database_unavailable") from error
    return connection


def open_intake_db(path: Path | None) -> sqlite3.Connection:
    """Open a private SQLite store without beginning or initializing a transaction."""
    selected = _prepare_path(path)
    connection: sqlite3.Connection | None = None
    try:
        connection = sqlite3.connect(
            selected,
            autocommit=True,
            timeout=BUSY_TIMEOUT_SECONDS,
        )
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute(f"PRAGMA busy_timeout = {int(BUSY_TIMEOUT_SECONDS * 1000)}")
        connection.execute("PRAGMA temp_store = MEMORY")
        connection.execute("BEGIN")
        try:
            application_id, version, tables = _schema_identity(connection)
        finally:
            connection.execute("COMMIT")
        if application_id == 0 and version == 0 and not tables:
            return connection
        if application_id != APPLICATION_ID or version < 1 or version > DATABASE_SCHEMA_VERSION:
            raise IntakeDatabaseError("unsupported_schema")
        if version == 4 and tables >= _V4_CORE_TABLES and not tables >= set(_V4_LATE_TABLES):
            with write_transaction(connection):
                migrate_schema(connection)
        else:
            _require_schema_capabilities(connection, version, tables)
        if version < DATABASE_SCHEMA_VERSION:
            with write_transaction(connection):
                migrate_schema(connection)
        _, current_version, current_tables = _schema_identity(connection)
        _require_schema_capabilities(connection, current_version, current_tables)
        _require_private_file(selected)
        _require_private_sidecars(selected)
    except IntakeDatabaseError:
        if connection is not None:
            connection.close()
        raise
    except sqlite3.Error as error:
        if connection is not None:
            connection.close()
        raise IntakeDatabaseError("database_unavailable") from error
    if connection is None:
        raise IntakeDatabaseError("database_unavailable")
    return connection


def open_readonly_intake_db(path: Path | None) -> ReadonlyIntakeConnection:
    """Open one verified rollback-journal store in an engine-enforced read snapshot."""
    selected = default_db_path() if path is None else path.expanduser()
    descriptor: int | None = None
    connection: ReadonlyIntakeConnection | None = None
    try:
        selected = selected.absolute()
        _require_private_directory(selected.parent)
        _require_private_file(selected)
        for suffix in ("-wal", "-shm"):
            try:
                Path(f"{selected}{suffix}").lstat()
            except FileNotFoundError:
                continue
            raise IntakeDatabaseError("unsupported_journal_format")
        journal = Path(f"{selected}-journal")
        try:
            journal_info = journal.lstat()
        except FileNotFoundError:
            pass
        else:
            _require_private_file(journal, info=journal_info)

        descriptor = os.open(
            selected,
            os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0),
        )
        preflight = os.fstat(descriptor)
        header = os.read(descriptor, _SQLITE_HEADER_SIZE)
        if (
            len(header) != _SQLITE_HEADER_SIZE
            or header[:16] != _SQLITE_MAGIC
            or header[18:20] != b"\x01\x01"
        ):
            raise IntakeDatabaseError("unsupported_journal_format")

        connection = sqlite3.connect(
            f"{selected.as_uri()}?mode=ro",
            uri=True,
            factory=ReadonlyIntakeConnection,
            autocommit=True,
            timeout=BUSY_TIMEOUT_SECONDS,
        )
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute(f"PRAGMA busy_timeout = {int(BUSY_TIMEOUT_SECONDS * 1000)}")
        connection.execute("PRAGMA temp_store = MEMORY")
        connection.execute("PRAGMA query_only = ON")
        if connection.execute("PRAGMA query_only").fetchone() != (1,):
            raise IntakeDatabaseError("readonly_barrier_unavailable")
        journal_mode = str(connection.execute("PRAGMA journal_mode").fetchone()[0]).casefold()
        if journal_mode == "wal":
            raise IntakeDatabaseError("unsupported_journal_format")
        current = selected.stat()
        if (current.st_dev, current.st_ino) != (preflight.st_dev, preflight.st_ino):
            raise IntakeDatabaseError("database_identity_changed")

        connection.execute("BEGIN")
        application_id, version, tables = _schema_identity(connection)
        if application_id != APPLICATION_ID or version < 1 or version > DATABASE_SCHEMA_VERSION:
            raise IntakeDatabaseError("unsupported_schema")
        _require_schema_capabilities(connection, version, tables)
        connection.schema_version = version
        connection.schema_tables = frozenset(tables)
        connection.database_path = selected
        _require_private_file(selected)
        return connection
    except IntakeDatabaseError:
        if connection is not None:
            if connection.in_transaction:
                connection.execute("ROLLBACK")
            connection.close()
        raise
    except (OSError, RuntimeError, ValueError, sqlite3.Error) as error:
        if connection is not None:
            if connection.in_transaction:
                connection.execute("ROLLBACK")
            connection.close()
        raise IntakeDatabaseError("database_unavailable") from error
    finally:
        if descriptor is not None:
            os.close(descriptor)


@contextmanager
def write_transaction(connection: sqlite3.Connection) -> Iterator[None]:
    """Hold one bounded immediate transaction and roll it back on every failure."""
    deadline = time.monotonic() + BUSY_TIMEOUT_SECONDS
    while True:
        try:
            connection.execute(f"PRAGMA busy_timeout = {int(BUSY_TIMEOUT_SECONDS * 1000)}")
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
        try:
            connection.execute("COMMIT")
        except sqlite3.Error as error:
            if connection.in_transaction:
                connection.execute("ROLLBACK")
            if error.sqlite_errorcode & 0xFF in {sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED}:
                raise IntakeDatabaseError("database_busy") from error
            raise


def _schema_identity(connection: sqlite3.Connection) -> tuple[int, int, set[str]]:
    application_id = int(connection.execute("PRAGMA application_id").fetchone()[0])
    version = int(connection.execute("PRAGMA user_version").fetchone()[0])
    tables = {
        str(row[0])
        for row in connection.execute(
            "SELECT name FROM sqlite_schema WHERE type = 'table' AND name NOT LIKE 'sqlite_%'"
        )
    }
    return application_id, version, tables


def _require_tables(actual: set[str], required: set[str]) -> None:
    if not required <= actual:
        raise IntakeDatabaseError("unsupported_schema")


def _require_schema_capabilities(
    connection: sqlite3.Connection, version: int, tables: set[str]
) -> None:
    required = (
        _V1_TABLES
        if version == 1
        else _V2_TABLES
        if version == 2
        else _V3_TABLES
        if version == 3
        else _V4_TABLES
    )
    _require_tables(tables, required)
    if version < 3:
        return
    triggers = {
        str(row[0])
        for row in connection.execute("SELECT name FROM sqlite_schema WHERE type = 'trigger'")
    }
    if not triggers >= _V3_TRIGGERS:
        raise IntakeDatabaseError("unsupported_schema")


_V1_SCHEMA = """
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

_V2_STATEMENTS = (
    """
    CREATE TABLE issue_links (
        issue_id TEXT NOT NULL REFERENCES issues(issue_id) ON DELETE CASCADE,
        repository TEXT NOT NULL,
        issue_number INTEGER NOT NULL CHECK (issue_number > 0),
        UNIQUE (issue_id, repository, issue_number)
    )
    """,
    "CREATE INDEX issue_links_repository_number ON issue_links (repository, issue_number)",
    """
    CREATE TABLE issue_applicability (
        id TEXT PRIMARY KEY,
        issue_id TEXT NOT NULL REFERENCES issues(issue_id) ON DELETE CASCADE,
        dependency_version TEXT,
        dependency_revision TEXT,
        version_independent INTEGER NOT NULL DEFAULT 0 CHECK (version_independent IN (0, 1)),
        evidence TEXT NOT NULL,
        UNIQUE (id, issue_id),
        CHECK (
            dependency_version IS NOT NULL OR dependency_revision IS NOT NULL
            OR version_independent = 1
        )
    )
    """,
    """
    CREATE TABLE issue_guidance (
        issue_id TEXT NOT NULL REFERENCES issues(issue_id) ON DELETE CASCADE,
        disposition TEXT NOT NULL,
        guidance_text TEXT NOT NULL,
        applicability_id TEXT NOT NULL,
        PRIMARY KEY (issue_id, applicability_id),
        FOREIGN KEY (applicability_id, issue_id)
            REFERENCES issue_applicability(id, issue_id) ON DELETE CASCADE
    )
    """,
    """
    CREATE TABLE processing_state (
        observation_id TEXT PRIMARY KEY
            REFERENCES observations(observation_id) ON DELETE CASCADE,
        state TEXT NOT NULL CHECK (state IN ('pending', 'ready'))
    )
    """,
    """
    INSERT INTO processing_state (observation_id, state)
    SELECT observation_id, 'pending' FROM observations WHERE issue_id IS NULL
    """,
    """
    CREATE TRIGGER observations_pending_processing_state
    AFTER INSERT ON observations
    WHEN NEW.issue_id IS NULL
    BEGIN
        INSERT INTO processing_state (observation_id, state)
        VALUES (NEW.observation_id, 'pending');
    END
    """,
    """
    CREATE TABLE authorization_events (
        id TEXT PRIMARY KEY,
        issue_id TEXT NOT NULL REFERENCES issues(issue_id) ON DELETE CASCADE,
        recorded_at TEXT NOT NULL,
        decision TEXT NOT NULL,
        evidence_ref TEXT NOT NULL
    )
    """,
)

_V3_STATEMENTS = (
    """
    CREATE TABLE upstream_decisions (
        decision_id TEXT PRIMARY KEY,
        issue_id TEXT NOT NULL REFERENCES issues(issue_id) ON DELETE CASCADE,
        retry_digest TEXT NOT NULL UNIQUE,
        source_ref TEXT NOT NULL,
        decision_date TEXT NOT NULL,
        recorded_at TEXT NOT NULL,
        append_sequence INTEGER NOT NULL CHECK (append_sequence > 0),
        attribution TEXT NOT NULL
            CHECK (attribution IN ('maintainer_statement', 'operator_inference')),
        maintainer_attested INTEGER NOT NULL CHECK (maintainer_attested IN (0, 1)),
        authoritative INTEGER NOT NULL CHECK (authoritative IN (0, 1)),
        disposition TEXT NOT NULL CHECK (disposition IN (
            'duplicate', 'intended_behavior', 'wont_fix', 'out_of_scope',
            'insufficient_information', 'cannot_reproduce', 'unsupported_version',
            'fixed', 'unclear'
        )),
        rationale TEXT NOT NULL,
        excerpt TEXT,
        fixed_version TEXT,
        fixed_revision TEXT,
        fixed_source TEXT,
        change_kind TEXT CHECK (change_kind IS NULL OR change_kind IN (
            'supersedes', 'support_policy_changed', 'resubmission_invited'
        )),
        UNIQUE (issue_id, append_sequence)
    )
    """,
    "CREATE INDEX upstream_decisions_issue_date ON upstream_decisions "
    "(issue_id, decision_date, recorded_at, decision_id)",
    "CREATE INDEX upstream_decisions_issue_sequence ON upstream_decisions "
    "(issue_id, append_sequence)",
    """
    CREATE TABLE upstream_decision_applicability (
        decision_id TEXT NOT NULL
            REFERENCES upstream_decisions(decision_id) ON DELETE CASCADE,
        position INTEGER NOT NULL,
        origin_kind TEXT NOT NULL
            CHECK (origin_kind IN ('issue_coordinates', 'applicability_id')),
        origin_id TEXT,
        dependency_version TEXT,
        dependency_revision TEXT,
        version_independent INTEGER NOT NULL CHECK (version_independent IN (0, 1)),
        PRIMARY KEY (decision_id, position),
        CHECK (
            (origin_kind = 'issue_coordinates' AND origin_id IS NULL)
            OR (origin_kind = 'applicability_id' AND origin_id IS NOT NULL)
        )
    )
    """,
    """
    CREATE TABLE upstream_decision_guidance (
        decision_id TEXT PRIMARY KEY
            REFERENCES upstream_decisions(decision_id) ON DELETE CASCADE,
        guidance_text TEXT NOT NULL,
        origin_kind TEXT NOT NULL
            CHECK (origin_kind IN ('issue_coordinates', 'applicability_id')),
        origin_id TEXT,
        dependency_version TEXT,
        dependency_revision TEXT,
        version_independent INTEGER NOT NULL CHECK (version_independent IN (0, 1)),
        CHECK (
            (origin_kind = 'issue_coordinates' AND origin_id IS NULL)
            OR (origin_kind = 'applicability_id' AND origin_id IS NOT NULL)
        )
    )
    """,
    """
    CREATE TABLE upstream_decision_changes (
        decision_id TEXT NOT NULL
            REFERENCES upstream_decisions(decision_id) ON DELETE CASCADE,
        position INTEGER NOT NULL,
        prior_decision_id TEXT NOT NULL
            REFERENCES upstream_decisions(decision_id),
        PRIMARY KEY (decision_id, position),
        UNIQUE (decision_id, prior_decision_id)
    )
    """,
    """
    CREATE TABLE upstream_decision_bindings (
        decision_id TEXT NOT NULL
            REFERENCES upstream_decisions(decision_id) ON DELETE CASCADE,
        binding_kind TEXT NOT NULL CHECK (binding_kind IN ('decision', 'guidance')),
        scope_position INTEGER NOT NULL,
        origin_id TEXT NOT NULL,
        PRIMARY KEY (decision_id, binding_kind, scope_position)
    )
    """,
    """
    CREATE TRIGGER applicability_binding_invalidate_delete
    AFTER DELETE ON issue_applicability
    BEGIN
        DELETE FROM upstream_decision_bindings WHERE origin_id = OLD.id;
    END
    """,
    """
    CREATE TRIGGER applicability_binding_invalidate_update
    AFTER UPDATE OF id, issue_id, dependency_version, dependency_revision, version_independent
    ON issue_applicability
    WHEN OLD.id IS NOT NEW.id
      OR OLD.issue_id IS NOT NEW.issue_id
      OR OLD.dependency_version IS NOT NEW.dependency_version
      OR OLD.dependency_revision IS NOT NEW.dependency_revision
      OR OLD.version_independent IS NOT NEW.version_independent
    BEGIN
        DELETE FROM upstream_decision_bindings WHERE origin_id = OLD.id;
    END
    """,
    """
    CREATE TRIGGER applicability_binding_invalidate_replace
    BEFORE INSERT ON issue_applicability
    WHEN EXISTS (SELECT 1 FROM issue_applicability WHERE id = NEW.id)
    BEGIN
        DELETE FROM upstream_decision_bindings WHERE origin_id = NEW.id;
    END
    """,
    "CREATE INDEX observations_project_repository_name ON observations "
    "(project_repository, project_name)",
    "CREATE INDEX observations_target_filter ON observations (target_name, target_ecosystem)",
)

_V4_STATEMENTS = (
    """
    CREATE TABLE repository_policies (
        repository TEXT NOT NULL,
        revision TEXT NOT NULL,
        ownership TEXT NOT NULL CHECK (ownership IN ('personal', 'third_party', 'unknown')),
        filing_permitted INTEGER NOT NULL CHECK (filing_permitted IN (0, 1)),
        commenting_permitted INTEGER NOT NULL CHECK (commenting_permitted IN (0, 1)),
        remediation_permitted INTEGER NOT NULL CHECK (remediation_permitted IN (0, 1)),
        rule_source TEXT NOT NULL,
        rule_revision TEXT NOT NULL,
        template_required INTEGER NOT NULL CHECK (template_required IN (0, 1)),
        attribution_section TEXT,
        attribution_fields_json TEXT NOT NULL,
        attribution_exempt INTEGER NOT NULL DEFAULT 0 CHECK (attribution_exempt IN (0, 1)),
        recorded_at TEXT NOT NULL,
        PRIMARY KEY (repository, revision)
    )
    """,
    """
    CREATE TABLE repository_policy_constraints (
        repository TEXT NOT NULL,
        revision TEXT NOT NULL,
        valid_from TEXT NOT NULL,
        valid_until TEXT NOT NULL,
        authorized_labels_json TEXT NOT NULL,
        verification_sources_json TEXT NOT NULL,
        verification_freshness_seconds INTEGER NOT NULL
            CHECK (verification_freshness_seconds BETWEEN 1 AND 604800),
        template_profile TEXT,
        template_digest TEXT,
        template_fields_json TEXT NOT NULL,
        no_template_rule INTEGER NOT NULL CHECK (no_template_rule IN (0, 1)),
        PRIMARY KEY (repository, revision),
        FOREIGN KEY (repository, revision)
            REFERENCES repository_policies(repository, revision) ON DELETE CASCADE,
        CHECK (
            (no_template_rule = 1 AND template_profile IS NULL AND template_digest IS NULL)
            OR (
                no_template_rule = 0
                AND template_profile IS NOT NULL
                AND template_digest IS NOT NULL
            )
        )
    )
    """,
    """
    CREATE TABLE issue_destinations (
        issue_id TEXT NOT NULL REFERENCES issues(issue_id) ON DELETE CASCADE,
        repository TEXT NOT NULL,
        policy_revision TEXT,
        recorded_at TEXT NOT NULL,
        PRIMARY KEY (issue_id, repository)
    )
    """,
    """
    CREATE TABLE task_grants (
        grant_id TEXT PRIMARY KEY,
        issue_id TEXT NOT NULL REFERENCES issues(issue_id) ON DELETE CASCADE,
        repository TEXT NOT NULL,
        action TEXT NOT NULL CHECK (action = 'immediate_remediation'),
        issuer TEXT NOT NULL,
        task_ref TEXT NOT NULL,
        issued_at TEXT NOT NULL,
        expires_at TEXT NOT NULL,
        revoked_at TEXT,
        revoked_by TEXT,
        revocation_reason TEXT,
        revocation_generation INTEGER NOT NULL DEFAULT 0 CHECK (revocation_generation >= 0),
        UNIQUE (issuer, task_ref)
    )
    """,
    """
    CREATE TABLE task_grant_events (
        event_id TEXT PRIMARY KEY,
        grant_id TEXT NOT NULL REFERENCES task_grants(grant_id) ON DELETE CASCADE,
        event TEXT NOT NULL CHECK (event IN ('issued', 'revoked')),
        actor TEXT NOT NULL,
        reason_code TEXT,
        recorded_at TEXT NOT NULL,
        generation INTEGER NOT NULL CHECK (generation >= 0),
        UNIQUE (grant_id, event)
    )
    """,
    """
    CREATE TABLE investigation_claims (
        claim_id TEXT PRIMARY KEY,
        issue_id TEXT NOT NULL REFERENCES issues(issue_id) ON DELETE CASCADE,
        material_generation TEXT NOT NULL,
        preflight_reference TEXT NOT NULL,
        owner_token TEXT NOT NULL,
        status TEXT NOT NULL CHECK (status IN ('claimed', 'completed', 'abandoned')),
        version INTEGER NOT NULL DEFAULT 1 CHECK (version > 0),
        claimed_at TEXT NOT NULL,
        completed_at TEXT,
        UNIQUE (issue_id, material_generation)
    )
    """,
    """
    CREATE TABLE verification_records (
        verification_id TEXT PRIMARY KEY,
        claim_id TEXT NOT NULL REFERENCES investigation_claims(claim_id) ON DELETE CASCADE,
        observation_id TEXT NOT NULL REFERENCES observations(observation_id) ON DELETE CASCADE,
        dependency_version TEXT,
        dependency_revision TEXT,
        verifier TEXT NOT NULL,
        run_reference TEXT NOT NULL,
        expected TEXT NOT NULL,
        actual TEXT NOT NULL,
        verified_at TEXT NOT NULL,
        UNIQUE (claim_id, observation_id, dependency_version, dependency_revision)
    )
    """,
    """
    CREATE TABLE publication_actions (
        action_id TEXT PRIMARY KEY,
        issue_id TEXT NOT NULL REFERENCES issues(issue_id) ON DELETE CASCADE,
        repository TEXT NOT NULL,
        operation_id TEXT NOT NULL UNIQUE,
        action_kind TEXT NOT NULL CHECK (action_kind IN ('create', 'reuse')),
        state TEXT NOT NULL CHECK (state IN (
            'prepared', 'dispatching', 'pending_reconciliation', 'confirmed'
        )),
        policy_revision TEXT NOT NULL,
        grant_id TEXT NOT NULL REFERENCES task_grants(grant_id),
        grant_generation INTEGER NOT NULL CHECK (grant_generation >= 0),
        binding_digest TEXT NOT NULL,
        match_evidence_json TEXT NOT NULL,
        caller_actor TEXT,
        caller_reference TEXT,
        version INTEGER NOT NULL DEFAULT 1 CHECK (version > 0),
        prepared_at TEXT NOT NULL,
        dispatch_claimed_at TEXT,
        confirmed_at TEXT
    )
    """,
    """
    CREATE UNIQUE INDEX publication_actions_one_active_create
    ON publication_actions (issue_id)
    WHERE action_kind = 'create' AND state IN (
        'prepared', 'dispatching', 'pending_reconciliation'
    )
    """,
    """
    CREATE TABLE publication_effects (
        effect_id TEXT PRIMARY KEY,
        action_id TEXT NOT NULL UNIQUE
            REFERENCES publication_actions(action_id) ON DELETE CASCADE,
        issue_id TEXT NOT NULL REFERENCES issues(issue_id) ON DELETE CASCADE,
        repository TEXT NOT NULL,
        issue_number INTEGER NOT NULL CHECK (issue_number > 0),
        url TEXT NOT NULL,
        effect_kind TEXT NOT NULL CHECK (effect_kind IN ('created', 'reused', 'reconciled')),
        verified_at TEXT NOT NULL,
        UNIQUE (issue_id, repository, issue_number)
    )
    """,
    """
    CREATE TABLE publication_invalidations (
        action_id TEXT PRIMARY KEY,
        issue_id TEXT NOT NULL REFERENCES issues(issue_id) ON DELETE CASCADE,
        repository TEXT NOT NULL,
        operation_id TEXT NOT NULL UNIQUE,
        policy_revision TEXT NOT NULL,
        grant_id TEXT NOT NULL,
        grant_generation INTEGER NOT NULL CHECK (grant_generation >= 0),
        binding_digest TEXT NOT NULL,
        match_evidence_json TEXT NOT NULL,
        caller_actor TEXT,
        caller_reference TEXT,
        version INTEGER NOT NULL CHECK (version > 0),
        prepared_at TEXT NOT NULL,
        reason_code TEXT NOT NULL,
        invalidated_at TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE repository_policy_screening (
        repository TEXT NOT NULL,
        revision TEXT NOT NULL,
        patterns_digest TEXT NOT NULL CHECK (length(patterns_digest) = 64),
        PRIMARY KEY (repository, revision),
        FOREIGN KEY (repository, revision)
            REFERENCES repository_policies(repository, revision) ON DELETE CASCADE
    )
    """,
    """
    CREATE TABLE duplicate_dismissals (
        issue_id TEXT NOT NULL REFERENCES issues(issue_id) ON DELETE CASCADE,
        repository TEXT NOT NULL,
        item_number INTEGER NOT NULL CHECK (item_number > 0),
        dismissed_by TEXT NOT NULL,
        reason TEXT NOT NULL,
        dismissed_at TEXT NOT NULL,
        PRIMARY KEY (issue_id, repository, item_number)
    )
    """,
    """
    CREATE TABLE task_grant_policies (
        grant_id TEXT PRIMARY KEY REFERENCES task_grants(grant_id) ON DELETE CASCADE,
        policy_revision TEXT NOT NULL
    )
    """,
)
# Tables added to schema 4 after its first stores existed; an open store gains them in place.
_V4_LATE_TABLES = {
    "repository_policy_constraints": _V4_STATEMENTS[1],
    "publication_invalidations": _V4_STATEMENTS[-4],
    "repository_policy_screening": _V4_STATEMENTS[-3],
    "duplicate_dismissals": _V4_STATEMENTS[-2],
    # A grant from before this table has no row here and so authorizes nothing.
    "task_grant_policies": _V4_STATEMENTS[-1],
}


def migrate_schema(
    connection: sqlite3.Connection,
    *,
    after_statement: Callable[[int], None] | None = None,
) -> None:
    """Identify and advance a store to the current schema in the active transaction."""
    application_id, version, tables = _schema_identity(connection)
    if application_id == 0 and version == 0 and not tables:
        try:
            for statement in _V1_SCHEMA.split(";"):
                if statement.strip():
                    connection.execute(statement)
            connection.execute(f"PRAGMA application_id = {APPLICATION_ID}")
            connection.execute("PRAGMA user_version = 1")
        except sqlite3.Error as error:
            raise IntakeDatabaseError("schema_upgrade_failed") from error
        application_id, version, tables = _schema_identity(connection)
    if application_id != APPLICATION_ID or version < 1 or version > DATABASE_SCHEMA_VERSION:
        raise IntakeDatabaseError("unsupported_schema")
    if version == 4 and tables >= _V4_CORE_TABLES:
        _require_tables(tables, _V4_CORE_TABLES)
    else:
        _require_schema_capabilities(connection, version, tables)
    statement_number = 0
    try:
        if version == 1:
            for statement in _V2_STATEMENTS:
                statement_number += 1
                connection.execute(statement)
                if after_statement is not None:
                    after_statement(statement_number)
            connection.execute("PRAGMA user_version = 2")
            version = 2
        if version == 2:
            for statement in _V3_STATEMENTS:
                statement_number += 1
                connection.execute(statement)
                if after_statement is not None:
                    after_statement(statement_number)
            connection.execute("PRAGMA user_version = 3")
            version = 3
        if version == 3:
            for statement in _V4_STATEMENTS:
                statement_number += 1
                connection.execute(statement)
                if after_statement is not None:
                    after_statement(statement_number)
            connection.execute("PRAGMA user_version = 4")
            version = 4
            tables.update(_V4_LATE_TABLES)
        if version == 4:
            for table, statement in _V4_LATE_TABLES.items():
                if table in tables:
                    continue
                statement_number += 1
                connection.execute(statement)
                if after_statement is not None:
                    after_statement(statement_number)
    except sqlite3.Error as error:
        raise IntakeDatabaseError("schema_upgrade_failed") from error


def initialize_schema(connection: sqlite3.Connection) -> None:
    """Identify, initialize, or migrate the schema inside a writer transaction."""
    migrate_schema(connection)
