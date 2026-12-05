"""Profile diagnostics stay one line per problem, and bad profiles exit 2 without a traceback."""

import subprocess
import sys
import unicodedata
from collections.abc import Callable
from pathlib import Path

import pytest

WriteProfile = Callable[[object], Path]

CHILD_TIMEOUT_SECONDS = 60
VALIDATION_EXIT = 2
STUB_EXIT = 1
LINE_BREAKING_CATEGORIES = frozenset({"Cc", "Zl", "Zp"})
FORGED_LINE = "incedental: profile /etc/passwd: forged"
CHECKOUT_PROBLEM = "local_checkout: must be an absolute path or start with ~"
TEMPLATE_PROBLEM = "issue_template: must be a relative path inside local_checkout"


def _run_cli(
    config: Path | str, preexec: Callable[[], None] | None = None
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-m", "incedental", "--config", str(config), "parse"],
        capture_output=True,
        text=True,
        check=False,
        timeout=CHILD_TIMEOUT_SECONDS,
        preexec_fn=preexec,
    )


def _problem_lines(result: subprocess.CompletedProcess[str], count: int) -> list[str]:
    """Assert exit 2, no traceback and exactly ``count`` clean stderr lines; return them."""
    assert result.returncode == VALIDATION_EXIT
    assert "Traceback" not in result.stdout + result.stderr
    assert result.stderr.count("\n") == count
    lines = result.stderr.splitlines()
    assert len(lines) == count
    for line in lines:
        assert not any(unicodedata.category(char) in LINE_BREAKING_CATEGORIES for char in line)
    return lines


@pytest.mark.parametrize("separator", ["\n", "\r", "\x1b[2K", "\x85", "\u2028"])
def test_unknown_key_cannot_forge_a_diagnostic_line(
    valid_profile_dict: dict[str, object], write_profile: WriteProfile, separator: str
) -> None:
    valid_profile_dict["typo" + separator + FORGED_LINE] = 1
    lines = _problem_lines(_run_cli(write_profile(valid_profile_dict)), 1)
    assert lines[0].endswith(": unknown key")


def test_fields_role_cannot_forge_a_diagnostic_line(
    valid_profile_dict: dict[str, object], write_profile: WriteProfile
) -> None:
    fields = valid_profile_dict["fields"]
    assert isinstance(fields, dict)
    fields["typo\n" + FORGED_LINE] = "Label"
    lines = _problem_lines(_run_cli(write_profile(valid_profile_dict)), 1)
    assert "unknown role" in lines[0]


def test_plain_unknown_key_reports_one_readable_line(
    valid_profile_dict: dict[str, object], write_profile: WriteProfile
) -> None:
    valid_profile_dict["typo"] = 1
    path = write_profile(valid_profile_dict)
    assert _problem_lines(_run_cli(path), 1) == [f"incedental: profile {path}: typo: unknown key"]


# The absolute path is only validated as text, never opened.
@pytest.mark.parametrize("template", ["/tmp/wrong.yml", "../x.yml"])  # noqa: S108
def test_relative_checkout_does_not_hide_template_problem(
    valid_profile_dict: dict[str, object], write_profile: WriteProfile, template: str
) -> None:
    valid_profile_dict["local_checkout"] = "repo"
    valid_profile_dict["issue_template"] = template
    path = write_profile(valid_profile_dict)
    assert _problem_lines(_run_cli(path), 2) == [
        f"incedental: profile {path}: {CHECKOUT_PROBLEM}",
        f"incedental: profile {path}: {TEMPLATE_PROBLEM}",
    ]
