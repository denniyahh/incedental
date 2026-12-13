"""Profile loading: read a JSON profile file into a frozen ``Profile``."""

import json
import os
import re
import stat
import sys
import warnings
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path, PurePosixPath, PureWindowsPath
from types import MappingProxyType
from typing import NoReturn

from incedental.models import FieldRole


@dataclass(frozen=True, slots=True)
class Profile:
    """One project's validated configuration."""

    name: str
    log_path: Path
    upstream_repo: str
    local_checkout: Path
    base_ref: str
    fields: Mapping[FieldRole, str]
    fork_repo: str | None
    issue_template: Path | None
    fork_labels: Mapping[str, tuple[str, ...]]
    pii_patterns: tuple[str, ...]
    min_version_for_active: tuple[int, int, int] | None


class ProfileError(Exception):
    """The profile was read but is malformed or invalid.

    Each entry in ``problems`` has the form ``{key path}: {problem}``.
    """

    def __init__(self, problems: tuple[str, ...]) -> None:
        super().__init__("; ".join(problems))
        self.problems = problems


class ProfileReadError(Exception):
    """The profile file could not be read at all."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


REQUIRED_KEYS: tuple[str, ...] = (
    "name",
    "log_path",
    "upstream_repo",
    "local_checkout",
    "base_ref",
    "fields",
)
OPTIONAL_KEYS: tuple[str, ...] = (
    "fork_repo",
    "issue_template",
    "fork_labels",
    "pii_patterns",
    "min_version_for_active",
)
ROOT_PATH = "(root)"
NESTED_OBJECT_KEYS: tuple[str, ...] = ("fields", "fork_labels")
REQUIRED_FIELD_ROLES: tuple[FieldRole, ...] = (
    FieldRole.STATUS,
    FieldRole.COMPONENT,
    FieldRole.ARTIFACT,
    FieldRole.SUMMARY,
)
# GitHub owners: 1-39 characters, hyphens only between alphanumerics.
REPO_PATTERN: re.Pattern[str] = re.compile(
    r"(?=[A-Za-z0-9-]{1,39}/)[A-Za-z0-9]+(?:-[A-Za-z0-9]+)*/[A-Za-z0-9._-]{1,100}"
)
VERSION_PATTERN: re.Pattern[str] = re.compile(r"(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)")
ABSOLUTE_PATH_KEYS: tuple[str, ...] = ("log_path", "local_checkout")
TEMPLATE_PROBLEM = "issue_template: must be a relative path inside local_checkout"
UNVALIDATED_PROBLEM = f"{ROOT_PATH}: could not be validated"
UNUSABLE_PATH_PROBLEM = "contains a character that cannot be used in a path"
# A profile is a few kilobytes; this cap keeps an unbounded --config (such as /dev/zero)
# from exhausting memory.
MAX_PROFILE_BYTES = 1024 * 1024
OVERSIZED_PROBLEM = f"{ROOT_PATH}: profile is larger than {MAX_PROFILE_BYTES} bytes"
# Opening a named pipe waits for a writer unless it is opened non-blocking (0 where unsupported).
NONBLOCKING_OPEN = getattr(os, "O_NONBLOCK", 0)

_Checker = Callable[[object, str, list[str]], None]


class _ProfileObject(dict[str, object]):
    """A decoded JSON object that remembers keys it saw more than once."""

    def __init__(self, pairs: list[tuple[str, object]]) -> None:
        super().__init__()
        duplicates: dict[str, None] = {}
        for key, value in pairs:
            if key in self:
                duplicates[key] = None
            self[key] = value
        self.duplicate_keys: tuple[str, ...] = tuple(duplicates)


def _json_type_name(value: object) -> str:
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "boolean"
    if isinstance(value, int | float):
        return "number"
    if isinstance(value, str):
        return "string"
    if isinstance(value, list):
        return "array"
    return "object"


def _check_string(value: object, path: str, problems: list[str]) -> None:
    if not isinstance(value, str):
        problems.append(f"{path}: expected a string, got {_json_type_name(value)}")
    elif not value:
        problems.append(f"{path}: must be a non-empty string")


def _check_string_or_null(value: object, path: str, problems: list[str]) -> None:
    if value is not None and not isinstance(value, str):
        problems.append(f"{path}: expected a string or null, got {_json_type_name(value)}")
    elif value is not None:
        _check_string(value, path, problems)


def _check_string_array(value: object, path: str, problems: list[str]) -> None:
    if not isinstance(value, list):
        problems.append(f"{path}: expected an array, got {_json_type_name(value)}")
        return
    for index, item in enumerate(value):
        _check_string(item, f"{path}[{index}]", problems)


def _object_checker(check_value: _Checker) -> _Checker:
    def check(value: object, path: str, problems: list[str]) -> None:
        if not isinstance(value, dict):
            problems.append(f"{path}: expected an object, got {_json_type_name(value)}")
            return
        for key, item in value.items():
            check_value(item, f"{path}.{key}", problems)

    return check


def _all_of(*checks: _Checker) -> _Checker:
    def check(value: object, path: str, problems: list[str]) -> None:
        for each in checks:
            each(value, path, problems)

    return check


def _check_field_roles(value: object, path: str, problems: list[str]) -> None:
    """Accept only exact FieldRole values as keys and require REQUIRED_FIELD_ROLES."""
    if not isinstance(value, dict):
        return
    accepted = sorted(role.value for role in FieldRole)
    expected = ", ".join(accepted)
    problems.extend(
        f"{path}.{key}: unknown role (expected one of: {expected})"
        for key in value
        if key not in accepted
    )
    problems.extend(
        f"{path}.{role}: required role is missing"
        for role in REQUIRED_FIELD_ROLES
        if role.value not in value
    )


def _check_label_matchable(value: object, path: str, problems: list[str]) -> None:
    """Reject labels that cannot appear on a UTF-8 log field line."""
    if not isinstance(value, str):
        return
    if "*" in value or "\n" in value:
        problems.append(f'{path}: label must not contain "*" or a newline')
    try:
        value.encode("utf-8")
    except UnicodeEncodeError:
        problems.append(f"{path}: label must be encodable as UTF-8")


def _check_shared_labels(value: object, path: str, problems: list[str]) -> None:
    """Reject a label claimed by two or more roles, naming the roles in ``FieldRole`` order."""
    if not isinstance(value, dict):
        return
    claims: dict[str, list[str]] = {}
    for role in FieldRole:
        label = value.get(role.value)
        if isinstance(label, str) and label:
            claims.setdefault(label, []).append(role.value)
    problems.extend(
        f'{path}: roles {", ".join(roles)} share the label "{label}"'
        for label, roles in claims.items()
        if len(roles) > 1
    )


def _check_repo(value: object, path: str, problems: list[str]) -> None:
    if not isinstance(value, str) or not value:
        return
    if REPO_PATTERN.fullmatch(value) is None or value.split("/")[1] in (".", ".."):
        problems.append(f"{path}: must be in owner/name form")


def _parse_version(text: str) -> tuple[int, int, int] | None:
    match = VERSION_PATTERN.fullmatch(text)
    if match is None:
        return None
    try:
        major, minor, patch = (int(part) for part in match.groups())
    except ValueError:
        # int() refuses more digits than sys.get_int_max_str_digits() allows.
        return None
    return (major, minor, patch)


def _check_version(value: object, path: str, problems: list[str]) -> None:
    if isinstance(value, str) and value and _parse_version(value) is None:
        problems.append(f"{path}: must be a numeric version X.Y.Z")


def _regex_problem(pattern: str) -> str | None:
    """Describe why ``pattern`` does not compile, never quoting the pattern itself."""
    # FutureWarning marks set syntax whose meaning a future Python changes, so a PII pattern
    # could silently stop matching after an upgrade: it is promoted to a pattern problem. The
    # re cache skips the parser and its warning on a repeat compile, so it is cleared first,
    # keeping the verdict independent of what compiled before and of the caller's filters (D-03).
    with warnings.catch_warnings(action="error", category=FutureWarning):
        re.purge()
        try:
            re.compile(pattern)
        except re.error as exc:
            # exc.msg can quote fragments of the pattern (group names, escapes), so only the
            # position is reported.
            return "" if exc.pos is None else f" at position {exc.pos}"
        # ValueError: a repeat count longer than the int-string digit limit.
        except OverflowError, RecursionError, ValueError:
            return ""
        except FutureWarning:
            return " (ambiguous syntax)"
    return None


def _check_patterns(value: object, path: str, problems: list[str]) -> None:
    if not isinstance(value, list):
        return
    for index, entry in enumerate(value):
        if isinstance(entry, str) and entry:
            reason = _regex_problem(entry)
            if reason is not None:
                problems.append(f"{path}[{index}]: does not compile{reason}")


_VALUE_CHECKS: dict[str, _Checker] = {
    "name": _check_string,
    "log_path": _check_string,
    "upstream_repo": _all_of(_check_string, _check_repo),
    "local_checkout": _check_string,
    "base_ref": _check_string,
    "fields": _all_of(
        _object_checker(_all_of(_check_string, _check_label_matchable)),
        _check_field_roles,
        _check_shared_labels,
    ),
    "fork_repo": _all_of(_check_string_or_null, _check_repo),
    "issue_template": _check_string,
    "fork_labels": _object_checker(_check_string_array),
    "pii_patterns": _all_of(_check_string_array, _check_patterns),
    "min_version_for_active": _all_of(_check_string, _check_version),
}


def _unusable_in_path(value: str) -> bool:
    """Whether ``value`` holds a NUL or a character the filesystem encoding cannot encode."""
    if "\x00" in value:
        return True
    try:
        value.encode(sys.getfilesystemencoding())
    except UnicodeEncodeError:
        return True
    return False


def _absolute_path(value: str, key: str, problems: list[str]) -> Path | None:
    """Expand a leading ``~`` and normalise ``value``; it must then be absolute (D-15).

    The filesystem is not touched: each subcommand checks the paths it reads (D-09).
    """
    # Only a leading ~ expands: Path("./~/x") drops the "./" and would expand otherwise.
    starts_with_tilde = value.startswith("~")
    current_user_tilde = value == "~" or value.startswith("~/")
    # An empty POSIX HOME expands to root. An explicit HOME="/" is valid.
    empty_home = os.name == "posix" and current_user_tilde and os.environ.get("HOME") == ""
    try:
        expanded = Path(value).expanduser() if starts_with_tilde else Path(value)
    # ValueError: the ~user name holds a NUL byte or a character the filesystem cannot encode.
    except RuntimeError, ValueError:
        expanded = None
    if expanded is None or empty_home:
        problems.append(f"{key}: cannot expand ~ to a home directory")
        return None
    if not expanded.is_absolute():
        problems.append(f"{key}: must be an absolute path or start with ~")
        return None
    if _unusable_in_path(str(expanded)):
        problems.append(f"{key}: {UNUSABLE_PATH_PROBLEM}")
        return None
    return Path(os.path.normpath(expanded))


def _template_escapes(value: str) -> bool:
    """Whether ``value`` names no file strictly inside a checkout, decided lexically (D-10).

    It needs no checkout, so it is reported even when ``local_checkout`` is rejected (D-13).
    """
    relative = os.path.normpath(value)
    # A root or drive under either path flavour escapes: "\\x" and "C:x" are not absolute on
    # Windows, yet joining them replaces the checkout's root or drive.
    return (
        bool(PurePosixPath(value).anchor or PureWindowsPath(value).anchor)
        or relative in (os.curdir, os.pardir)
        or relative.startswith(os.pardir + os.sep)
    )


def _path_values(document: _ProfileObject, problems: list[str]) -> dict[str, Path]:
    """Return the accepted path values by key, appending a problem for each rejected one."""
    paths: dict[str, Path] = {}
    for key in ABSOLUTE_PATH_KEYS:
        value = document.get(key)
        if isinstance(value, str) and value:
            path = _absolute_path(value, key, problems)
            if path is not None:
                paths[key] = path
    template = document.get("issue_template")
    checkout = paths.get("local_checkout")
    if isinstance(template, str) and template:
        if _unusable_in_path(template):
            problems.append(f"issue_template: {UNUSABLE_PATH_PROBLEM}")
        elif template.startswith("~"):
            problems.append("issue_template: must not start with ~")
        elif _template_escapes(template):
            problems.append(TEMPLATE_PROBLEM)
        elif checkout is not None:
            paths["issue_template"] = Path(os.path.normpath(checkout / template))
    return paths


def _key_problems(document: _ProfileObject) -> list[str]:
    problems = [f"{key}: duplicate key" for key in document.duplicate_keys]
    for parent in NESTED_OBJECT_KEYS:
        nested = document.get(parent)
        if isinstance(nested, _ProfileObject):
            problems.extend(f"{parent}.{key}: duplicate key" for key in nested.duplicate_keys)
    known = REQUIRED_KEYS + OPTIONAL_KEYS
    problems.extend(f"{key}: unknown key" for key in document if key not in known)
    problems.extend(
        f"{key}: required key is missing" for key in REQUIRED_KEYS if key not in document
    )
    return problems


def _schema_problems(document: object) -> tuple[str, ...]:
    """Return every schema-shape problem in ``document``, in a deterministic order."""
    if not isinstance(document, _ProfileObject):
        return (f"{ROOT_PATH}: expected a JSON object, got {_json_type_name(document)}",)
    problems = _key_problems(document)
    for key in REQUIRED_KEYS + OPTIONAL_KEYS:
        if key in document:
            _VALUE_CHECKS[key](document[key], key, problems)
    return tuple(problems)


def _reject_constant(name: str) -> NoReturn:
    raise ProfileError((f"{ROOT_PATH}: {name} is not valid JSON",))


def _read_capped(path: Path, cap: int, *, require_regular: bool = False) -> bytes:
    """Read at most ``cap + 1`` bytes; a named pipe with no writer reads empty."""
    descriptor = os.open(path, os.O_RDONLY | NONBLOCKING_OPEN)
    try:
        if require_regular and not stat.S_ISREG(os.fstat(descriptor).st_mode):
            raise OSError("expected a regular file")
        with os.fdopen(descriptor, "rb", closefd=False) as handle:
            if NONBLOCKING_OPEN:
                os.set_blocking(descriptor, True)
            return handle.read(cap + 1)
    finally:
        os.close(descriptor)


def load_profile(path: Path) -> Profile:
    """Read and decode the profile at ``path`` and build a ``Profile``.

    Raises ``ProfileReadError`` when the file cannot be read and ``ProfileError``
    when it is larger than ``MAX_PROFILE_BYTES`` (1 MiB; only that much plus one byte is
    read), when its bytes are not UTF-8, not well-formed JSON (NaN and Infinity included),
    nested too deeply, hold an over-long integer literal, or do not match the profile schema
    (every schema problem is collected into one error). An unexpected ValueError, RecursionError or
    warning raised as an error during the schema or path checks becomes the single
    problem ``(root): could not be validated``.
    """
    try:
        raw = _read_capped(path, MAX_PROFILE_BYTES)
    except OSError as exc:
        raise ProfileReadError(exc.strerror or str(exc)) from exc
    except ValueError as exc:
        # The path holds a NUL byte.
        raise ProfileReadError(str(exc)) from exc
    if len(raw) > MAX_PROFILE_BYTES:
        raise ProfileError((OVERSIZED_PROBLEM,))
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise ProfileError((f"(root): not valid UTF-8 at byte {exc.start}",)) from exc
    try:
        document = json.loads(
            text, object_pairs_hook=_ProfileObject, parse_constant=_reject_constant
        )
    except json.JSONDecodeError as exc:
        raise ProfileError((f"line {exc.lineno} column {exc.colno}: {exc.msg}",)) from exc
    except RecursionError as exc:
        raise ProfileError((f"{ROOT_PATH}: JSON nesting is too deep",)) from exc
    except ValueError as exc:
        # The int-string digit limit (sys.int_info.default_max_str_digits).
        raise ProfileError((f"{ROOT_PATH}: integer literal is too long",)) from exc
    try:
        problems = list(_schema_problems(document))
        paths = _path_values(document, problems) if isinstance(document, _ProfileObject) else {}
    except (ValueError, RecursionError, Warning) as exc:
        raise ProfileError((UNVALIDATED_PROBLEM,)) from exc
    if problems:
        raise ProfileError(tuple(problems))
    min_version = document.get("min_version_for_active")
    return Profile(
        name=document["name"],
        log_path=paths["log_path"],
        upstream_repo=document["upstream_repo"],
        local_checkout=paths["local_checkout"],
        base_ref=document["base_ref"],
        fields=MappingProxyType(
            {FieldRole(role): label for role, label in document["fields"].items()}
        ),
        fork_repo=document.get("fork_repo"),
        issue_template=paths.get("issue_template"),
        fork_labels=MappingProxyType(
            {key: tuple(labels) for key, labels in document.get("fork_labels", {}).items()}
        ),
        pii_patterns=tuple(document.get("pii_patterns", ())),
        min_version_for_active=None if min_version is None else _parse_version(min_version),
    )
