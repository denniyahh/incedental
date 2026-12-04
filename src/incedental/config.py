"""Profile loading: read a JSON profile file into a frozen ``Profile``."""

import json
from collections.abc import Mapping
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


def _parse_version(text: str) -> tuple[int, int, int]:
    major, minor, patch = (int(part) for part in text.split("."))
    return (major, minor, patch)


def load_profile(path: Path) -> Profile:
    """Read and decode the profile at ``path`` and build a ``Profile``.

    Raises ``ProfileReadError`` when the file cannot be read and ``ProfileError``
    when its bytes are not UTF-8 or not well-formed JSON.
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
        document = json.loads(text)
    except json.JSONDecodeError as exc:
        raise ProfileError((f"line {exc.lineno} column {exc.colno}: {exc.msg}",)) from exc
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
