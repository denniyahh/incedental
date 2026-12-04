"""CLI contract: entry points, subcommand stubs, exit codes and stderr format."""

import subprocess
import sys
from pathlib import Path

STUB_TIMEOUT_SECONDS = 60
PARSE_STUB_LINE = "incedental: parse: not implemented yet\n"


def _run(command: list[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        command, capture_output=True, text=True, check=False, timeout=STUB_TIMEOUT_SECONDS
    )


def test_parse_stub_reached_through_module_entrypoint(valid_profile_path: Path) -> None:
    result = _run(
        [sys.executable, "-m", "incedental", "--config", str(valid_profile_path), "parse"]
    )
    assert result.returncode == 1
    assert result.stdout == ""
    assert result.stderr == PARSE_STUB_LINE


def test_parse_stub_reached_through_console_script(valid_profile_path: Path) -> None:
    script = Path(sys.executable).with_name("incedental")
    result = _run([str(script), "--config", str(valid_profile_path), "parse"])
    assert result.returncode == 1
    assert result.stdout == ""
    assert result.stderr == PARSE_STUB_LINE


def test_parse_stub_not_reached_when_profile_is_missing(tmp_path: Path) -> None:
    missing = tmp_path / "absent.json"
    result = _run([sys.executable, "-m", "incedental", "--config", str(missing), "parse"])
    assert result.returncode != 0
    assert "not implemented yet" not in result.stderr
