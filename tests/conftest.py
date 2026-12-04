"""Shared fixtures: a neutral, fully populated profile and a writer for it."""

import json
from collections.abc import Callable
from pathlib import Path

import pytest


@pytest.fixture
def valid_profile_dict(tmp_path: Path) -> dict[str, object]:
    return {
        "name": "example-project",
        "log_path": str(tmp_path / "incidents.md"),
        "upstream_repo": "example-org/example-repo",
        "fork_repo": "example-user/example-repo",
        "local_checkout": str(tmp_path / "checkout"),
        "base_ref": "upstream/next",
        "issue_template": ".github/ISSUE_TEMPLATE/bug_report.yml",
        "fork_labels": {
            "default": ["dogfooding"],
            "bug": ["bug", "ready-to-fix"],
            "enhancement": ["enhancement", "ready-to-fix"],
            "needs_repro": ["bug", "needs-repro"],
        },
        "pii_patterns": ["/home/example-user", "internal-project/"],
        "min_version_for_active": "1.22.0",
        "fields": {
            "status": "Status",
            "version": "Version",
            "component": "Produced by",
            "artifact": "Artifact",
            "summary": "What was wrong",
            "evidence": "Evidence",
            "recurrence": "Recurrence",
        },
    }


@pytest.fixture
def write_profile(tmp_path: Path) -> Callable[[object], Path]:
    def _write(data: object) -> Path:
        path = tmp_path / "profile.json"
        path.write_text(json.dumps(data), encoding="utf-8")
        return path

    return _write


@pytest.fixture
def valid_profile_path(
    valid_profile_dict: dict[str, object], write_profile: Callable[[object], Path]
) -> Path:
    return write_profile(valid_profile_dict)
