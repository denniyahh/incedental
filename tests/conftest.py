"""Shared fixtures: a neutral profile, its writer and loader, and a synthetic incident log."""

import json
from collections.abc import Callable
from pathlib import Path

import pytest

from incedental.config import Profile, load_profile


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
def write_updates(tmp_path: Path) -> Callable[[object], Path]:
    def _write(data: object) -> Path:
        path = tmp_path / "updates.json"
        path.write_text(json.dumps(data), encoding="utf-8")
        return path

    return _write


@pytest.fixture
def valid_profile_path(
    valid_profile_dict: dict[str, object], write_profile: Callable[[object], Path]
) -> Path:
    return write_profile(valid_profile_dict)


@pytest.fixture
def write_log(valid_profile_dict: dict[str, object]) -> Callable[[bytes], Path]:
    value = valid_profile_dict["log_path"]
    assert isinstance(value, str)
    log_path = Path(value)

    def _write(data: bytes) -> Path:
        log_path.write_bytes(data)
        return log_path

    return _write


@pytest.fixture
def loaded_profile(valid_profile_path: Path) -> Profile:
    return load_profile(valid_profile_path)


@pytest.fixture
def sample_log() -> bytes:
    # Synthetic only (D-30): mirrors the real log's shapes, carries none of its text.
    return (
        "# Incident log\n"
        "\n"
        "Append one entry per incident using this template:\n"
        "\n"
        "```markdown\n"
        "## 2026-01-01 COMPONENT \u2014 ARTIFACT\n"
        "- **Status:** open, triaged or upstreamed\n"
        "- **Version:** output of tool --version\n"
        "```\n"
        "\n"
        "## 2026-01-03 alpha tool \u2014 config drift\n"
        "- **Status:** open (recurrence; seen 2026-01-02)\n"
        '- **Version:** {"packageName":"@example-org/tool","version":"1.23.0"}\n'
        "- **Produced by:** alpha step\n"
        "- **What was wrong:** the config key was renamed\n"
        "\n"
        "## 2026-01-04 beta tool \u2014 dropped key\n"
        "- **Status:** upstreamed (https://github.com/example-org/example-repo/issues/12) "
        "\u2014 recurrence noted\n"
        "- **Version:** @example-org/tool 1.22.0\n"
        "- **Evidence:** the diff shows the key removed\n"
        "  - first nested point, see https://example.com/a.\n"
        "  - second nested point\n"
        "\n"
        "## 2026-01-05 gamma tool \u2014 wrong path\n"
        "- **Status:** triaged (needs repro)\n"
        '- **Version:** `{"packageName":"@example-org/tool","version":"1.21.0"}`\n'
        "\n"
        "## 2026-01-06 delta tool \u2014 stale cache\n"
        "- **Version:** @example-org/tool unknown (phase 4.1 closed 2026-01-01)\n"
        "- **Notes:** no status recorded\n"
        "\n"
        "## 2026-01-07 epsilon tool \u2014 bad link\n"
        "- **Status:** bypassed (manual edit)\n"
        "- **Version:** unknown\n"
        "\n"
        "## 2026-01-08 zeta tool \u2014 noisy log\n"
        "- **Status:** wont-fix (by design)\n"
        "\n"
        "## 2026-01-09 eta tool \u2014 fixed upstream\n"
        "- **Status:** closed (example-org/example-repo#14)\n"
    ).encode("utf-8")
