"""Run the CI audit command against real lock exports and scanner controls."""

import json
import os
import shutil
import subprocess
import sys
import tomllib
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
COMMAND = [sys.executable, str(ROOT / "scripts" / "audit-dependencies.py")]
REAL_SCANNER = pytest.mark.skipif(
    os.environ.get("INCEDENTAL_TEST_PIP_AUDIT") != "1",
    reason="set INCEDENTAL_TEST_PIP_AUDIT=1 to query the advisory service",
)

FIXTURE_LOCK = """lock-version = "1.0"
[[packages]]
name = "fixture"
version = "1.0"

[[packages]]
name = "fixture-marker"
version = "2.0"
marker = "sys_platform == 'win32'"
"""


def executable(path: Path, source: str) -> None:
    path.write_text(f"#!{sys.executable}\n{source}", encoding="utf-8")
    path.chmod(0o755)


def audit(
    tmp_path: Path,
    scanner: str | None,
    *,
    export: str | None = None,
    real: bool = False,
    summary: Path | None = None,
) -> subprocess.CompletedProcess[str]:
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    if export is None:
        uv = shutil.which("uv")
        assert uv, "uv is required for the checked-in lock export"
        executable(
            bin_dir / "uv",
            "import os, sys\n"
            f"os.environ['PATH'] = {os.environ['PATH']!r}\n"
            f"os.execv({uv!r}, [{uv!r}, *sys.argv[1:]])\n",
        )
    else:
        executable(bin_dir / "uv", export)
    if real:
        pip_audit = shutil.which("pip-audit")
        assert pip_audit, "pip-audit is required for the opt-in advisory controls"
        (bin_dir / "pip-audit").symlink_to(pip_audit)
    elif scanner is not None:
        executable(bin_dir / "pip-audit", scanner)
    env = {**os.environ, "PATH": str(bin_dir), "UV_NO_CACHE": "1"}
    env.pop("GITHUB_STEP_SUMMARY", None)
    if summary is not None:
        env["GITHUB_STEP_SUMMARY"] = str(summary)
    return subprocess.run(
        COMMAND,
        cwd=ROOT,
        env=env,
        capture_output=True,
        text=True,
        check=False,
        timeout=150,
    )


def test_audit_covers_every_registry_package_in_the_committed_lock(tmp_path: Path) -> None:
    lock = tomllib.loads((ROOT / "uv.lock").read_text(encoding="utf-8"))
    expected = {
        (row["name"], row["version"]) for row in lock["package"] if "registry" in row["source"]
    }
    scanner = f"""
import json, sys, tomllib
from pathlib import Path
data = tomllib.loads((Path(sys.argv[-1]) / "pylock.toml").read_text())
pairs = {{(row["name"], row["version"]) for row in data["packages"]}}
assert pairs == {expected!r}
print(json.dumps({{"dependencies": [
    {{"name": name, "version": version, "vulns": []}} for name, version in sorted(pairs)
], "fixes": []}}))
"""
    summary = tmp_path / "summary.md"
    result = audit(tmp_path, scanner, summary=summary)
    assert result.returncode == 0, result.stderr
    assert f"Scanned {len(expected)} locked package versions." in result.stdout
    assert summary.read_text(encoding="utf-8") == (
        f"\n## Dependency audit\n\nScanned {len(expected)} locked package versions.\n\n"
        "No known vulnerabilities found.\n"
    )


def export_lock(lock: str) -> str:
    return f"""
import sys
from pathlib import Path
Path(sys.argv[sys.argv.index("--output-file") + 1]).write_text({lock!r})
"""


@pytest.mark.parametrize("scanner_exit", [1, 0])
def test_complete_advisory_requires_matching_exit_status(tmp_path: Path, scanner_exit: int) -> None:
    report = {
        "dependencies": [
            {
                "name": "fixture",
                "version": "1.0",
                "vulns": [{"id": "PYSEC-fixture", "aliases": ["GHSA-fixture"]}],
            },
            {"name": "fixture-marker", "version": "2.0", "vulns": []},
        ]
    }
    scanner = f"print({json.dumps(report)!r})\nraise SystemExit({scanner_exit})\n"
    summary = tmp_path / "summary.md"
    previous = "Previous summary section\n"
    summary.write_text(previous, encoding="utf-8")
    result = audit(tmp_path, scanner, export=export_lock(FIXTURE_LOCK), summary=summary)
    if scanner_exit == 0:
        assert result.returncode == 1
        assert "status disagrees" in result.stderr
        assert summary.read_text(encoding="utf-8") == previous
    else:
        assert result.returncode == 0, result.stderr
        assert "fixture==1.0: PYSEC-fixture, GHSA-fixture" in result.stdout
        assert summary.read_text(encoding="utf-8") == previous + (
            "\n## Dependency audit\n\nScanned 2 locked package versions.\n\n"
            "Dependency advisories\n\n- `fixture==1.0: PYSEC-fixture, GHSA-fixture`\n"
        )


@pytest.mark.parametrize(
    ("mutation", "diagnostic"),
    [
        ("omit", "does not match the exported lock"),
        ("skipped", "skipped or invalid dependency"),
        ("missing", "pip-audit is required"),
        ("truncated", "invalid JSON"),
        ("wrong-status", "status disagrees"),
        ("export-error", "uv export failed"),
    ],
)
def test_incomplete_audit_fails(tmp_path: Path, mutation: str, diagnostic: str) -> None:
    scanner = f"""
import json, sys, tomllib
from pathlib import Path
data = tomllib.loads((Path(sys.argv[-1]) / "pylock.toml").read_text())
rows = [
    {{"name": row["name"], "version": row["version"], "vulns": []}}
    for row in data["packages"]
]
match {mutation!r}:
    case "omit":
        rows.pop()
    case "skipped":
        rows[0]["skip_reason"] = "test"
    case "truncated":
        print('{{"dependencies": [')
        sys.exit(1)
print(json.dumps({{"dependencies": rows, "fixes": []}}))
sys.exit(int({mutation!r} == "wrong-status"))
"""
    summary = tmp_path / "summary.md"
    result = audit(
        tmp_path,
        None if mutation == "missing" else scanner,
        export="raise SystemExit(2)\n" if mutation == "export-error" else export_lock(FIXTURE_LOCK),
        summary=summary,
    )
    assert result.returncode == 1
    assert diagnostic in result.stderr
    assert "Scanned" not in result.stdout
    assert not summary.exists()


def test_scanner_timeout_fails(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    import runpy

    module = runpy.run_path(COMMAND[1])
    original_run = subprocess.run

    def run(
        args: list[str], *, capture_output: bool, encoding: str, check: bool, timeout: int
    ) -> subprocess.CompletedProcess[str]:
        if args[0] == "pip-audit":
            raise subprocess.TimeoutExpired(args, timeout)
        return original_run(
            args, capture_output=capture_output, encoding=encoding, check=check, timeout=timeout
        )

    original_which = shutil.which
    monkeypatch.setattr(
        shutil, "which", lambda name: name if name == "pip-audit" else original_which(name)
    )
    monkeypatch.setattr(subprocess, "run", run)
    monkeypatch.setenv("UV_NO_CACHE", "1")
    monkeypatch.chdir(ROOT)
    assert module["main"]() == 1
    assert "pip-audit timed out" in capsys.readouterr().err


@REAL_SCANNER
@pytest.mark.parametrize(("pin", "advisory"), [("2.31.0", True), ("2.34.2", False)])
def test_real_advisory_and_clean_control(tmp_path: Path, pin: str, advisory: bool) -> None:
    lock = f'lock-version = "1.0"\n[[packages]]\nname = "requests"\nversion = "{pin}"\n'
    result = audit(tmp_path, None, export=export_lock(lock), real=True)
    assert result.returncode == 0, result.stderr
    assert "Scanned 1 locked package versions." in result.stdout
    if advisory:
        assert f"requests=={pin}" in result.stdout
        assert "GHSA-9wx4-h78v-vm56" in result.stdout or "CVE-2024-35195" in result.stdout
    else:
        assert "No known vulnerabilities found." in result.stdout
