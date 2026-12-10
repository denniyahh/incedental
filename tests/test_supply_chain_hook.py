"""Exercise the staged scanner through Git's actual pre-commit entry point."""

import os
import shutil
import subprocess
from pathlib import Path

import pytest

HOOK = Path(__file__).resolve().parents[1] / ".githooks" / "pre-commit"
CHAIN = """#!/bin/sh
root=$(git rev-parse --show-toplevel) || exit 1
"$root/.githooks/pre-commit"
"""
# Synthetic shape only, assembled at runtime so this source contains no token.
FAKE = "ghp" + "_" + "7wSX9vyZ3aBC8DqE2JgFN0Mm5TrU4YkHP6si"

pytestmark = pytest.mark.skipif(
    os.environ.get("INCEDENTAL_TEST_GITLEAKS") != "1",
    reason="set INCEDENTAL_TEST_GITLEAKS=1 to run real scanner controls",
)


@pytest.fixture
def repository(tmp_path: Path) -> tuple[Path, dict[str, str]]:
    assert shutil.which("gitleaks"), "Gitleaks is required for the opt-in hook tests"
    repo = tmp_path / "repo"
    repo.mkdir()
    env = {
        "PATH": os.environ["PATH"],
        "HOME": str(tmp_path),
        "XDG_CONFIG_HOME": str(tmp_path),
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_CONFIG_GLOBAL": os.devnull,
    }
    git(repo, env, "init", "-q").check_returncode()
    git(repo, env, "config", "user.name", "Fixture").check_returncode()
    git(repo, env, "config", "user.email", "fixture@example.invalid").check_returncode()
    return repo, env


def git(repo: Path, env: dict[str, str], *args: str) -> subprocess.CompletedProcess[str]:
    executable = shutil.which("git", path=env["PATH"])
    assert executable
    return subprocess.run(
        [executable, *args],
        cwd=repo,
        env=env,
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )


def stage(repo: Path, env: dict[str, str], value: str) -> Path:
    fixture = repo / "data.txt"
    fixture.write_text(value + "\n", encoding="utf-8")
    git(repo, env, "add", "data.txt").check_returncode()
    return fixture


def install_hook(repo: Path, path: Path, before: str = "") -> None:
    hook = repo / ".githooks" / "pre-commit"
    hook.parent.mkdir()
    shutil.copy2(HOOK, hook)
    hook.chmod(0o755)
    path.write_text(CHAIN.replace("#!/bin/sh\n", "#!/bin/sh\n" + before), encoding="utf-8")
    path.chmod(0o755)


def test_default_hooks_scan_only_staged_content(repository: tuple[Path, dict[str, str]]) -> None:
    repo, env = repository
    hooks = repo / ".git" / "hooks"
    install_hook(repo, hooks / "pre-commit")
    commit_msg = hooks / "commit-msg"
    commit_msg.write_text("#!/bin/sh\nprintf ran > .commit-msg-ran\n", encoding="utf-8")
    commit_msg.chmod(0o755)

    stage(repo, env, FAKE)
    blocked = git(repo, env, "commit", "-qm", "synthetic staged value")
    assert FAKE not in blocked.stdout + blocked.stderr
    assert blocked.returncode == 1
    assert "Gitleaks found a possible secret in staged changes." in blocked.stderr
    assert not (repo / ".commit-msg-ran").exists()

    file = stage(repo, env, "clean staged text")
    file.write_text(FAKE + "\n", encoding="utf-8")
    git(repo, env, "commit", "-qm", "clean staged value").check_returncode()
    assert (repo / ".commit-msg-ran").read_text(encoding="utf-8") == "ran"
    assert git(repo, env, "show", "HEAD:data.txt").stdout == "clean staged text\n"


def test_custom_hook_preserves_checks_and_propagates_verdict(
    repository: tuple[Path, dict[str, str]],
) -> None:
    repo, env = repository
    custom = repo / "custom-hooks"
    custom.mkdir()
    git(repo, env, "config", "core.hooksPath", str(custom)).check_returncode()
    install_hook(repo, custom / "pre-commit", "printf ran > .custom-hook-ran || exit 1\n")
    stage(repo, env, FAKE)
    blocked = git(repo, env, "commit", "-qm", "synthetic staged value")
    assert FAKE not in blocked.stdout + blocked.stderr
    assert blocked.returncode == 1
    assert "Gitleaks found a possible secret in staged changes." in blocked.stderr
    assert (repo / ".custom-hook-ran").read_text(encoding="utf-8") == "ran"

    stage(repo, env, "clean staged text")
    git(repo, env, "commit", "-qm", "clean staged value").check_returncode()


def test_unavailable_scanner_blocks_commit(
    repository: tuple[Path, dict[str, str]], tmp_path: Path
) -> None:
    repo, env = repository
    install_hook(repo, repo / ".git" / "hooks" / "pre-commit")
    stage(repo, env, "clean staged text")
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    git_executable = shutil.which("git")
    assert git_executable
    (bin_dir / "git").symlink_to(git_executable)

    blocked = git(repo, {**env, "PATH": str(bin_dir)}, "commit", "-qm", "scanner missing")
    assert blocked.returncode == 1
    assert "Gitleaks is required to scan staged changes." in blocked.stderr
