"""Installed-wheel acceptance controls for the offline SQLite intake workflow."""

import json
import os
import subprocess
import sys
from pathlib import Path


def _installed_console() -> Path:
    console = Path(sys.executable).with_name("incedental")
    assert console.is_file(), f"installed console script is unavailable: {console}"
    return console


def _report() -> dict[str, object]:
    return {
        "submission_key": "installed-acceptance",
        "target": {"name": "example-lib", "ecosystem": "python"},
        "title": "Installed intake acceptance",
        "observed_behavior": "the dependency operation failed",
        "operation": "install",
        "diagnostic": {
            "component": "resolver",
            "condition": "dependency lookup failed",
            "code": "E_RESOLVE",
            "text": "private diagnostic detail",
        },
        "dependency_version": "1.2.3",
        "dependency_revision": "dependency-revision",
        "publishable_text": "The dependency lookup failed for the synthetic package.",
    }


def test_installed_cli_resolution_acceptance(tmp_path: Path) -> None:
    """The installed child must prove that the offline guard loaded before intake."""
    marker = tmp_path / "offline-guard-loaded"
    environment = dict(os.environ)
    environment.update(
        INCEDENTAL_OFFLINE_GUARD_MARKER=str(marker),
        PATH="",
    )
    result = subprocess.run(
        [str(_installed_console()), "log", "--db", str(tmp_path / "private" / "intake.sqlite3")],
        input=json.dumps(_report()).encode(),
        capture_output=True,
        check=False,
        timeout=30,
        cwd=tmp_path,
        env=environment,
    )

    assert result.returncode == 0, result.stderr.decode("utf-8", "replace")
    assert marker.is_file(), "installed child did not load the required offline guard"
