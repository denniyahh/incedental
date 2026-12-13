"""Private recovery files and a stable per-log lock for approved batch execution."""

import fcntl
import json
import os
import re
import stat
import tempfile
import time
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from pathlib import Path

from incedental.parser import MAX_UPDATES_BYTES, _fsync_directory

_APPROVAL_ID = re.compile(r"[0-9a-f]{32}")
_PRIVATE_MODE = 0o600
_SAFE_OPEN = os.O_NOFOLLOW | os.O_NONBLOCK


class JournalError(OSError):
    """Recovery state could not be safely inspected or changed."""


def _journal_path(log_path: Path, approval_id: str) -> Path:
    if _APPROVAL_ID.fullmatch(approval_id) is None:
        raise JournalError("journal_invalid")
    return log_path.with_name(f".{log_path.name}.incedental-{approval_id}.json")


def _lock_path(log_path: Path) -> Path:
    return log_path.with_name(f".{log_path.name}.incedental.lock")


def _require_private_file(info: os.stat_result) -> None:
    if (
        not stat.S_ISREG(info.st_mode)
        or stat.S_IMODE(info.st_mode) != _PRIVATE_MODE
        or info.st_uid != os.geteuid()
        or info.st_nlink != 1
    ):
        raise JournalError("metadata_unsafe")


def _check_metadata(path: Path) -> None:
    try:
        info = path.lstat()
    except FileNotFoundError:
        return
    _require_private_file(info)


def check_lock(log_path: Path) -> None:
    """Validate an existing lock without creating one or waiting for its owner."""
    _check_metadata(_lock_path(log_path))


@contextmanager
def approval_lock(log_path: Path, *, timeout: float = 5.0) -> Iterator[None]:
    """Hold a bounded exclusive lock on the stable sidecar inode."""
    path = _lock_path(log_path)
    _check_metadata(path)
    descriptor = os.open(path, os.O_CREAT | os.O_RDWR | _SAFE_OPEN, _PRIVATE_MODE)
    try:
        _require_private_file(os.fstat(descriptor))
        deadline = time.monotonic() + timeout
        while True:
            try:
                fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except BlockingIOError:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise JournalError("lock_busy") from None
                time.sleep(min(remaining, 0.05))
        locked = os.fstat(descriptor)
        current = path.lstat()
        _require_private_file(locked)
        _require_private_file(current)
        if not os.path.samestat(locked, current):
            raise JournalError("lock_changed")
        yield
    finally:
        os.close(descriptor)


def _unique_pairs(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("duplicate key")
    return result


def read_state(log_path: Path, approval_id: str) -> dict[str, object] | None:
    """Read one bounded recovery record without following or creating metadata."""
    path = _journal_path(log_path, approval_id)
    _check_metadata(path)
    try:
        descriptor = os.open(path, os.O_RDONLY | _SAFE_OPEN)
    except FileNotFoundError:
        return None
    with os.fdopen(descriptor, "rb") as handle:
        _require_private_file(os.fstat(handle.fileno()))
        raw = handle.read(MAX_UPDATES_BYTES + 1)
    if len(raw) > MAX_UPDATES_BYTES:
        raise JournalError("journal_too_large")
    try:
        state = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique_pairs)
    except ValueError, RecursionError:
        raise JournalError("journal_invalid") from None
    if not isinstance(state, dict):
        raise JournalError("journal_invalid")
    return state


def commit_state(log_path: Path, approval_id: str, state: Mapping[str, object]) -> None:
    """Replace one recovery record durably while its caller holds the log lock."""
    path = _journal_path(log_path, approval_id)
    _check_metadata(path)
    raw = (
        json.dumps(dict(state), sort_keys=True, separators=(",", ":"), allow_nan=False) + "\n"
    ).encode()
    if len(raw) > MAX_UPDATES_BYTES:
        raise JournalError("journal_too_large")
    descriptor, name = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.")
    temporary = Path(name)
    try:
        with os.fdopen(descriptor, "wb") as handle:
            handle.write(raw)
            handle.flush()
            os.fchmod(handle.fileno(), _PRIVATE_MODE)
            os.fsync(handle.fileno())
        _check_metadata(path)
        temporary.replace(path)
        _fsync_directory(path.parent)
    finally:
        temporary.unlink(missing_ok=True)
