"""Profile loading: read a JSON profile file into a frozen ``Profile``."""

import json
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType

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

_Checker = Callable[[object, str, list[str]], None]


class _ProfileObject(dict[str, object]):
    """A decoded JSON object that remembers keys it saw more than once."""

    def __init__(self, pairs: list[tuple[str, object]]) -> None:
        super().__init__()
        duplicates: list[str] = []
        for key, value in pairs:
            if key in self and key not in duplicates:
                duplicates.append(key)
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


_VALUE_CHECKS: dict[str, _Checker] = {
    "name": _check_string,
    "log_path": _check_string,
    "upstream_repo": _check_string,
    "local_checkout": _check_string,
    "base_ref": _check_string,
    "fields": _object_checker(_check_string),
    "fork_repo": _check_string_or_null,
    "issue_template": _check_string,
    "fork_labels": _object_checker(_check_string_array),
    "pii_patterns": _check_string_array,
    "min_version_for_active": _check_string,
}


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


def _parse_version(text: str) -> tuple[int, int, int]:
    major, minor, patch = (int(part) for part in text.split("."))
    return (major, minor, patch)


def load_profile(path: Path) -> Profile:
    """Read and decode the profile at ``path`` and build a ``Profile``.

    Raises ``ProfileReadError`` when the file cannot be read and ``ProfileError``
    when its bytes are not UTF-8, not well-formed JSON, or do not match the
    profile schema (every schema problem is collected into one error).
    """
    try:
        raw = path.read_bytes()
    except OSError as exc:
        raise ProfileReadError(exc.strerror or str(exc)) from exc
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise ProfileError((f"(root): not valid UTF-8 at byte {exc.start}",)) from exc
    try:
        document = json.loads(text, object_pairs_hook=_ProfileObject)
    except json.JSONDecodeError as exc:
        raise ProfileError((f"line {exc.lineno} column {exc.colno}: {exc.msg}",)) from exc
    problems = _schema_problems(document)
    if problems:
        raise ProfileError(problems)
    local_checkout = Path(document["local_checkout"])
    issue_template = document.get("issue_template")
    min_version = document.get("min_version_for_active")
    return Profile(
        name=document["name"],
        log_path=Path(document["log_path"]),
        upstream_repo=document["upstream_repo"],
        local_checkout=local_checkout,
        base_ref=document["base_ref"],
        fields=MappingProxyType(
            {FieldRole(role): label for role, label in document["fields"].items()}
        ),
        fork_repo=document.get("fork_repo"),
        issue_template=None if issue_template is None else local_checkout / issue_template,
        fork_labels=MappingProxyType(
            {key: tuple(labels) for key, labels in document.get("fork_labels", {}).items()}
        ),
        pii_patterns=tuple(document.get("pii_patterns", ())),
        min_version_for_active=None if min_version is None else _parse_version(min_version),
    )
