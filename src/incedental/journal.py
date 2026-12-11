"""Small durable journal and stable lock for local approvals."""

import fcntl
import json
import os
import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path


def _journal_path(log_path: Path) -> Path:
    return log_path.with_name(f".{log_path.name}.incedental-journal.json")


def _lock_path(log_path: Path) -> Path:
    return log_path.with_name(f".{log_path.name}.incedental.lock")


@contextmanager
def approval_lock(log_path: Path, *, timeout: float = 5.0) -> Iterator[None]:
    """Hold an exclusive lock on an inode that is never replaced."""
    lock_path = _lock_path(log_path)
    lock_path.touch(mode=0o600, exist_ok=True)
    with lock_path.open("r+b") as handle:
        fcntl.flock(handle.fileno(), fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(handle.fileno(), fcntl.LOCK_UN)


def read_state(log_path: Path) -> dict[str, object] | None:
    path = _journal_path(log_path)
    try:
        with path.open(encoding="utf-8") as handle:
            value = json.load(handle)
    except FileNotFoundError:
        return None
    except (OSError, json.JSONDecodeError) as error:
        raise ValueError("approval journal is unreadable") from error
    if not isinstance(value, dict):
        raise ValueError("approval journal is invalid")
    return value


def commit_state(log_path: Path, state: dict[str, object]) -> None:
    path = _journal_path(log_path)
    directory = log_path.parent
    descriptor, name = tempfile.mkstemp(dir=directory, prefix=f".{path.name}.", text=True)
    temporary = Path(name)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
            handle.write(json.dumps(state, sort_keys=True, separators=(",", ":")))
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
            os.fchmod(handle.fileno(), 0o600)
        temporary.replace(path)
        directory_fd = os.open(directory, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(directory_fd)
        finally:
            os.close(directory_fd)
    finally:
        temporary.unlink(missing_ok=True)
