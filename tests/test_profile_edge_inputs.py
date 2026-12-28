"""Profile inputs at the edges of the path, JSON and regex rules."""

import errno
import gc
import os
import subprocess
import sys
from collections.abc import Callable
from dataclasses import FrozenInstanceError
from pathlib import Path
from typing import NoReturn

import pytest

from incedental.cli import main
from incedental.config import ProfileError, ProfileReadError, load_profile

CHILD_TIMEOUT_SECONDS = 30
VALIDATION_EXIT = 2
RUNTIME_EXIT = 1
REPEAT_COUNT_DIGITS = sys.int_info.default_max_str_digits + 1
REPO_PROBLEM = "upstream_repo: must be in owner/name form"
TILDE_EXPAND_PROBLEM = "log_path: cannot expand ~ to a home directory"
RELATIVE_LOG_PROBLEM = "log_path: must be an absolute path or start with ~"
TEMPLATE_PROBLEM = "issue_template: must be a relative path inside local_checkout"
PROFILE_LOADS = 5

WriteProfile = Callable[[object], Path]


def _problems(path: Path) -> tuple[str, ...]:
    with pytest.raises(ProfileError) as excinfo:
        load_profile(path)
    return excinfo.value.problems


def _run_cli(config: Path, env: dict[str, str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-m", "incedental", "--config", str(config), "parse"],
        capture_output=True,
        text=True,
        check=False,
        timeout=CHILD_TIMEOUT_SECONDS,
        env=env,
    )


def test_failed_profile_stream_creation_closes_descriptor(
    valid_profile_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    descriptors: list[int] = []

    def fail_fdopen(descriptor: int, *_args: object, **_kwargs: object) -> NoReturn:
        descriptors.append(descriptor)
        raise OSError(errno.EIO, "stream creation failed")

    monkeypatch.setattr(os, "fdopen", fail_fdopen)
    with pytest.raises(ProfileReadError) as profile_error:
        load_profile(valid_profile_path)
    assert profile_error.value.reason == "stream creation failed"
    (descriptor,) = descriptors
    try:
        os.fstat(descriptor)
    except OSError as error:
        assert error.errno == errno.EBADF
    else:
        os.close(descriptor)
        pytest.fail("stream creation failure leaked the descriptor")


def _open_descriptors() -> int:
    return len(list(Path("/dev/fd").iterdir()))


def _descriptor_growth(path: Path) -> int:
    gc.collect()  # A file left in a cycle by an earlier test must not close during the count.
    before = _open_descriptors()
    for _ in range(PROFILE_LOADS):
        load_profile(path)
    return _open_descriptors() - before


def test_successful_profile_loads_leak_no_descriptors(valid_profile_path: Path) -> None:
    assert _descriptor_growth(valid_profile_path) == 0


def test_descriptor_count_reports_a_leak(
    valid_profile_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    leaked: list[int] = []
    with monkeypatch.context() as patch:
        patch.setattr(os, "close", leaked.append)
        growth = _descriptor_growth(valid_profile_path)
    for descriptor in leaked:
        os.close(descriptor)
    assert growth == len(leaked) == PROFILE_LOADS


def test_over_long_repeat_count_keeps_other_problems(
    valid_profile_dict: dict[str, object], write_profile: WriteProfile
) -> None:
    valid_profile_dict["upstream_repo"] = "not-a-repo"
    valid_profile_dict["pii_patterns"] = ["a{" + "9" * REPEAT_COUNT_DIGITS + "}"]
    assert _problems(write_profile(valid_profile_dict)) == (
        REPO_PROBLEM,
        "pii_patterns[0]: does not compile",
    )


def test_empty_home_does_not_expand_tilde_to_root(
    valid_profile_dict: dict[str, object], write_profile: WriteProfile
) -> None:
    valid_profile_dict["log_path"] = "~/logs/incidents.md"
    path = write_profile(valid_profile_dict)
    result = _run_cli(path, {**os.environ, "HOME": ""})
    assert result.returncode == VALIDATION_EXIT
    assert result.stderr == f"incedental: profile {path}: {TILDE_EXPAND_PROBLEM}\n"


def test_set_home_expands_tilde(
    valid_profile_dict: dict[str, object], write_profile: WriteProfile, tmp_path: Path
) -> None:
    valid_profile_dict["log_path"] = "~/logs/incidents.md"
    path = write_profile(valid_profile_dict)
    result = _run_cli(path, {**os.environ, "HOME": str(tmp_path)})
    assert result.returncode == RUNTIME_EXIT
    assert result.stderr == (
        f"incedental: log {tmp_path / 'logs' / 'incidents.md'}: cannot read: "
        "No such file or directory\n"
    )


@pytest.mark.parametrize("log_path", ["./~/logs/incidents.md", "././~/x"])
def test_dot_prefixed_tilde_is_a_relative_path(
    valid_profile_dict: dict[str, object], write_profile: WriteProfile, log_path: str
) -> None:
    valid_profile_dict["log_path"] = log_path
    assert _problems(write_profile(valid_profile_dict)) == (RELATIVE_LOG_PROBLEM,)


@pytest.mark.parametrize("key", ["log_path", "local_checkout"])
@pytest.mark.parametrize("value", [".", "././"])
def test_dot_only_profile_path_exits_2(
    valid_profile_dict: dict[str, object], write_profile: WriteProfile, key: str, value: str
) -> None:
    valid_profile_dict[key] = value
    path = write_profile(valid_profile_dict)
    result = _run_cli(path, dict(os.environ))
    assert result.returncode == VALIDATION_EXIT
    assert result.stdout == ""
    assert (
        result.stderr
        == f"incedental: profile {path}: {key}: must be an absolute path or start with ~\n"
    )


def test_dot_prefixed_tilde_with_empty_home_stays_relative(
    valid_profile_dict: dict[str, object], write_profile: WriteProfile
) -> None:
    valid_profile_dict["log_path"] = "./~/logs/incidents.md"
    path = write_profile(valid_profile_dict)
    result = _run_cli(path, {**os.environ, "HOME": ""})
    assert result.returncode == VALIDATION_EXIT
    assert result.stdout == ""
    assert result.stderr == f"incedental: profile {path}: {RELATIVE_LOG_PROBLEM}\n"


@pytest.mark.parametrize("template", ["\\other\\bug.yml", "C:foo.yml", "C:\\x\\bug.yml"])
def test_template_with_a_windows_root_or_drive_is_rejected(
    valid_profile_dict: dict[str, object], write_profile: WriteProfile, template: str
) -> None:
    valid_profile_dict["issue_template"] = template
    assert _problems(write_profile(valid_profile_dict)) == (TEMPLATE_PROBLEM,)


@pytest.mark.skipif(not hasattr(os, "mkfifo"), reason="named pipes need os.mkfifo")
def test_named_pipe_without_writer_does_not_hang(tmp_path: Path) -> None:
    fifo = tmp_path / "profile.fifo"
    os.mkfifo(fifo)
    result = _run_cli(fifo, dict(os.environ))
    assert result.returncode == VALIDATION_EXIT
    assert result.stderr == f"incedental: profile {fifo}: line 1 column 1: Expecting value\n"


@pytest.mark.parametrize("constant", ["NaN", "Infinity", "-Infinity"])
def test_non_standard_json_constant_is_a_syntax_problem(tmp_path: Path, constant: str) -> None:
    path = tmp_path / "profile.json"
    path.write_text(f'{{"name": {constant}}}', encoding="utf-8")
    assert _problems(path) == (f"(root): {constant} is not valid JSON",)


def test_nul_in_config_path_is_a_read_error(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["--config", "a\x00b", "parse"]) == RUNTIME_EXIT
    err = capsys.readouterr().err
    assert err.startswith("incedental: profile a\\x00b: cannot read: ")
    assert err.count("\n") == 1


def test_profile_is_immutable(valid_profile_path: Path) -> None:
    profile = load_profile(valid_profile_path)
    with pytest.raises(FrozenInstanceError):
        profile.name = "other"  # type: ignore[misc]
    with pytest.raises(TypeError):
        profile.fields["status"] = "Other"  # type: ignore[index]
    with pytest.raises(TypeError):
        profile.fork_labels["bug"] = ()  # type: ignore[index]
    assert not hasattr(profile, "__dict__")


def test_rejects_duplicate_key_inside_fork_labels(tmp_path: Path) -> None:
    path = tmp_path / "profile.json"
    path.write_text('{"fork_labels": {"bug": ["a"], "bug": ["b"]}}', encoding="utf-8")
    assert "fork_labels.bug: duplicate key" in _problems(path)
