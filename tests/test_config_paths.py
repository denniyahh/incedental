"""Profile paths: ~ expansion, the absolute-path rule, normalisation, template containment."""

import os
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path

import pytest

from incedental.cli import main
from incedental.config import ProfileError, load_profile

WriteProfile = Callable[[object], Path]

CHILD_TIMEOUT_SECONDS = 60
DEFAULT_TEMPLATE = ".github/ISSUE_TEMPLATE/bug_report.yml"
LOG_PATH_PROBLEM = "log_path: must be an absolute path or start with ~"
CHECKOUT_PROBLEM = "local_checkout: must be an absolute path or start with ~"
TEMPLATE_PROBLEM = "issue_template: must be a relative path inside local_checkout"
UNKNOWN_USER_PROBLEM = "log_path: cannot expand ~ to a home directory"
UNKNOWN_USER_LOG_PATH = "~incedental-no-such-user-7f3a/incidents.md"
CHILD_SNIPPET = (
    "import sys\n"
    "from pathlib import Path\n"
    "from incedental.config import load_profile\n"
    "profile = load_profile(Path(sys.argv[1]))\n"
    "print(profile.log_path)\n"
    "print(profile.local_checkout)\n"
    "print(profile.issue_template)\n"
)


def _problems(path: Path) -> tuple[str, ...]:
    with pytest.raises(ProfileError) as excinfo:
        load_profile(path)
    return excinfo.value.problems


def _load_in_child(profile: Path, home: Path, cwd: Path) -> list[str]:
    """Load ``profile`` in a child process whose HOME is ``home``; return its stdout lines."""
    env = dict(os.environ)
    env["HOME"] = str(home)
    result = subprocess.run(
        [sys.executable, "-c", CHILD_SNIPPET, str(profile)],
        capture_output=True,
        text=True,
        check=False,
        timeout=CHILD_TIMEOUT_SECONDS,
        env=env,
        cwd=cwd,
    )
    assert result.returncode == 0, result.stderr
    return result.stdout.splitlines()


def test_accepts_absolute_paths_unchanged(
    valid_profile_dict: dict[str, object], write_profile: WriteProfile, tmp_path: Path
) -> None:
    valid_profile_dict["log_path"] = str(tmp_path / "logs" / "incidents.md")
    valid_profile_dict["local_checkout"] = str(tmp_path / "checkouts" / "repo")
    profile = load_profile(write_profile(valid_profile_dict))
    assert profile.log_path == tmp_path / "logs" / "incidents.md"
    assert profile.local_checkout == tmp_path / "checkouts" / "repo"


def test_accepts_nonexistent_paths(
    valid_profile_dict: dict[str, object], write_profile: WriteProfile, tmp_path: Path
) -> None:
    log_path = tmp_path / "missing" / "incidents.md"
    local_checkout = tmp_path / "no-such-checkout"
    valid_profile_dict["log_path"] = str(log_path)
    valid_profile_dict["local_checkout"] = str(local_checkout)
    profile = load_profile(write_profile(valid_profile_dict))
    assert profile.log_path == log_path
    assert profile.local_checkout == local_checkout
    assert not log_path.exists()
    assert not local_checkout.exists()


def test_accepts_default_template_location(
    valid_profile_dict: dict[str, object], write_profile: WriteProfile
) -> None:
    profile = load_profile(write_profile(valid_profile_dict))
    local_checkout = Path(str(valid_profile_dict["local_checkout"]))
    assert profile.issue_template == local_checkout / DEFAULT_TEMPLATE


def test_accepts_absolute_paths_regardless_of_home_in_child_process(
    valid_profile_dict: dict[str, object], write_profile: WriteProfile, tmp_path: Path
) -> None:
    log_path = tmp_path / "logs" / "incidents.md"
    local_checkout = tmp_path / "checkouts" / "repo"
    valid_profile_dict["log_path"] = str(log_path)
    valid_profile_dict["local_checkout"] = str(local_checkout)
    profile = write_profile(valid_profile_dict)
    lines = _load_in_child(profile, home=tmp_path / "home", cwd=tmp_path)
    assert lines == [str(log_path), str(local_checkout), str(local_checkout / DEFAULT_TEMPLATE)]


def test_expands_tilde_against_child_home(
    valid_profile_dict: dict[str, object], write_profile: WriteProfile, tmp_path: Path
) -> None:
    home = tmp_path / "home"
    valid_profile_dict["log_path"] = "~/logs/incidents.md"
    valid_profile_dict["local_checkout"] = "~/checkouts/repo"
    profile = write_profile(valid_profile_dict)
    lines = _load_in_child(profile, home=home, cwd=tmp_path)
    assert lines == [
        str(home / "logs" / "incidents.md"),
        str(home / "checkouts" / "repo"),
        str(home / "checkouts" / "repo" / DEFAULT_TEMPLATE),
    ]


@pytest.mark.skipif(os.name != "posix", reason="POSIX HOME override")
def test_expands_tilde_against_explicit_root_home(
    valid_profile_dict: dict[str, object], write_profile: WriteProfile, tmp_path: Path
) -> None:
    valid_profile_dict["log_path"] = "~/logs/incidents.md"
    valid_profile_dict["local_checkout"] = "~/checkouts/repo"
    profile = write_profile(valid_profile_dict)
    lines = _load_in_child(profile, home=Path("/"), cwd=tmp_path)
    assert lines == [
        "/logs/incidents.md",
        "/checkouts/repo",
        f"/checkouts/repo/{DEFAULT_TEMPLATE}",
    ]


def test_normalises_dot_segments_in_log_path(
    valid_profile_dict: dict[str, object], write_profile: WriteProfile, tmp_path: Path
) -> None:
    valid_profile_dict["log_path"] = f"{tmp_path}/a/./b/../incidents.md"
    profile = load_profile(write_profile(valid_profile_dict))
    assert profile.log_path == tmp_path / "a" / "incidents.md"


def test_normalises_contained_template_with_inner_parent_segment(
    valid_profile_dict: dict[str, object], write_profile: WriteProfile
) -> None:
    valid_profile_dict["issue_template"] = "a/../b.yml"
    profile = load_profile(write_profile(valid_profile_dict))
    local_checkout = Path(str(valid_profile_dict["local_checkout"]))
    assert profile.issue_template == local_checkout / "b.yml"


def test_rejects_relative_log_path(
    valid_profile_dict: dict[str, object], write_profile: WriteProfile
) -> None:
    valid_profile_dict["log_path"] = "logs/incidents.md"
    assert _problems(write_profile(valid_profile_dict)) == (LOG_PATH_PROBLEM,)


def test_rejects_relative_local_checkout(
    valid_profile_dict: dict[str, object], write_profile: WriteProfile
) -> None:
    del valid_profile_dict["issue_template"]
    valid_profile_dict["local_checkout"] = "checkouts/repo"
    assert _problems(write_profile(valid_profile_dict)) == (CHECKOUT_PROBLEM,)


def test_rejects_tilde_for_unknown_user(
    valid_profile_dict: dict[str, object], write_profile: WriteProfile
) -> None:
    valid_profile_dict["log_path"] = UNKNOWN_USER_LOG_PATH
    assert _problems(write_profile(valid_profile_dict)) == (UNKNOWN_USER_PROBLEM,)


@pytest.mark.parametrize(
    "template",
    ["../repo2/x.yml", "/etc/passwd", "a/../../x.yml", ".", "./", "a/.."],
)
def test_rejects_template_outside_checkout(
    valid_profile_dict: dict[str, object], write_profile: WriteProfile, template: str
) -> None:
    valid_profile_dict["issue_template"] = template
    assert _problems(write_profile(valid_profile_dict)) == (TEMPLATE_PROBLEM,)


@pytest.mark.parametrize("template", ["~/x.yml", "~draft.yml"])
def test_rejects_leading_tilde_in_template_with_specific_diagnostic(
    valid_profile_dict: dict[str, object], write_profile: WriteProfile, template: str
) -> None:
    valid_profile_dict["issue_template"] = template
    assert _problems(write_profile(valid_profile_dict)) == (
        "issue_template: must not start with ~",
    )


def test_rejects_only_checkout_when_checkout_is_relative(
    valid_profile_dict: dict[str, object], write_profile: WriteProfile
) -> None:
    valid_profile_dict["local_checkout"] = "checkouts/repo"
    assert _problems(write_profile(valid_profile_dict)) == (CHECKOUT_PROBLEM,)


def test_rejects_escaping_template_through_cli_with_exit_2(
    valid_profile_dict: dict[str, object],
    write_profile: WriteProfile,
    capsys: pytest.CaptureFixture[str],
) -> None:
    valid_profile_dict["issue_template"] = "../repo2/x.yml"
    path = write_profile(valid_profile_dict)
    exit_code = main(["--config", str(path), "parse"])
    stderr = capsys.readouterr().err
    assert exit_code == 2
    assert stderr == f"incedental: profile {path}: {TEMPLATE_PROBLEM}\n"
