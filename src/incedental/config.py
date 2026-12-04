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


def _parse_version(text: str) -> tuple[int, int, int]:
    major, minor, patch = (int(part) for part in text.split("."))
    return (major, minor, patch)


def load_profile(path: Path) -> Profile:
    """Read and decode the profile at ``path`` and build a ``Profile``."""
    document = json.loads(path.read_text(encoding="utf-8"))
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
