"""Installed-wheel acceptance controls for the offline SQLite intake workflow."""

import json
import os
import re
import shlex
import shutil
import sqlite3
import stat
import subprocess
import sys
import tomllib
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import cast

import pytest

import incedental
from incedental.intake_db import APPLICATION_ID

PROJECT_ROOT = Path(__file__).parents[1]
PRIVATE_REJECTED = "ghp_" + "A" * 24
V1_SCHEMA = """
CREATE TABLE issues (
    issue_id TEXT PRIMARY KEY, target_name TEXT NOT NULL, target_ecosystem TEXT,
    operation TEXT NOT NULL, diagnostic_component TEXT NOT NULL,
    diagnostic_condition TEXT NOT NULL, diagnostic_code TEXT,
    dependency_version TEXT, dependency_revision TEXT, created_at TEXT NOT NULL
);
CREATE INDEX issues_strong_match ON issues (
    target_name, target_ecosystem, operation, diagnostic_component,
    diagnostic_condition, dependency_version, dependency_revision
);
CREATE TABLE observations (
    observation_id TEXT PRIMARY KEY, submission_key TEXT NOT NULL UNIQUE,
    caller_hash TEXT NOT NULL, caller_json TEXT NOT NULL, receipt_json BLOB NOT NULL,
    issue_id TEXT REFERENCES issues(issue_id), accepted_at TEXT NOT NULL,
    title TEXT NOT NULL, observed_behavior TEXT NOT NULL, expected_behavior TEXT,
    reproduction TEXT, diagnostic_text TEXT, workaround TEXT,
    external_links_json TEXT NOT NULL, dependency_version TEXT,
    dependency_revision TEXT, agent TEXT, target_name TEXT, target_ecosystem TEXT,
    project_name TEXT, project_repository TEXT, project_revision TEXT,
    project_name_source TEXT, project_repository_source TEXT,
    project_revision_source TEXT
);
CREATE INDEX observations_issue ON observations(issue_id);
CREATE TABLE publishable_texts (
    observation_id TEXT PRIMARY KEY REFERENCES observations(observation_id) ON DELETE CASCADE,
    text TEXT NOT NULL
);
CREATE TABLE match_candidates (
    observation_id TEXT NOT NULL REFERENCES observations(observation_id) ON DELETE CASCADE,
    issue_id TEXT NOT NULL REFERENCES issues(issue_id), rank INTEGER NOT NULL,
    reason TEXT NOT NULL, PRIMARY KEY (observation_id, issue_id)
);
"""

OFFLINE_GUARD = """
import os
import socket
import subprocess
import urllib.request
from pathlib import Path

marker = os.environ.get("INCEDENTAL_OFFLINE_GUARD_MARKER")
if marker:
    Path(marker).write_text("loaded\\n", encoding="utf-8")


def _blocked_network(*_args, **_kwargs):
    raise RuntimeError("offline guard blocked network access")


socket.socket = _blocked_network
socket.create_connection = _blocked_network
urllib.request.urlopen = _blocked_network

_original_popen = subprocess.Popen


def _guarded_popen(args, *popen_args, **popen_kwargs):
    if isinstance(args, (list, tuple)) and args:
        executable = os.path.realpath(os.fsdecode(args[0]))
    else:
        executable = str(args).split()[0] if str(args).split() else ""
    allowed = os.environ.get("INCEDENTAL_TEST_ALLOWED_EXECUTABLE", "")
    if not allowed or executable != os.path.realpath(allowed):
        raise RuntimeError(f"offline guard blocked child command: {executable}")
    return _original_popen(args, *popen_args, **popen_kwargs)


subprocess.Popen = _guarded_popen
"""


@dataclass(frozen=True, slots=True)
class OfflineHarness:
    console: Path
    python: Path
    guard_dir: Path
    fake_git: Path
    git_log: Path
    home: Path
    xdg: Path
    source_override: Path | None


def _installed_console() -> Path:
    console = Path(sys.executable).with_name("incedental")
    assert console.is_file(), f"installed console script is unavailable: {console}"
    assert console.resolve().is_relative_to(Path(sys.prefix).resolve())
    return console


def _report(
    key: str,
    *,
    observed: str = "private dependency failure detail",
    target: str | None = "example-lib",
    operation: str = "install",
    component: str = "resolver",
    condition: str = "dependency lookup failed",
    code: str = "E_RESOLVE",
) -> dict[str, object]:
    return {
        "submission_key": key,
        "target": None if target is None else {"name": target, "ecosystem": "python"},
        "title": "Installed intake acceptance",
        "observed_behavior": observed,
        "expected_behavior": "the dependency operation completes",
        "reproduction": "run the synthetic dependency command",
        "operation": operation,
        "diagnostic": {
            "component": component,
            "condition": condition,
            "code": code,
            "text": f"diagnostic for {observed}",
        },
        "workaround": "retry with the stable synthetic mirror",
        "external_links": ["https://example.invalid/synthetic"],
        "dependency_version": "1.2.3",
        "dependency_revision": "dependency-revision",
        "agent": "acceptance-agent",
        "project": {"repository": "example/project"},
        "publishable_text": "The synthetic dependency lookup failed.",
    }


def _harness(tmp_path: Path) -> OfflineHarness:
    guard_dir = tmp_path / "startup"
    guard_dir.mkdir()
    (guard_dir / "sitecustomize.py").write_text(OFFLINE_GUARD, encoding="utf-8")
    fake_bin = tmp_path / "bin"
    fake_bin.mkdir()
    git_log = tmp_path / "git-calls.jsonl"
    fake_git = fake_bin / "git"
    fake_git.write_text(
        f"#!{sys.executable}\n"
        "import json, os, sys\n"
        "from pathlib import Path\n"
        "log = Path(os.environ['INCEDENTAL_FAKE_GIT_LOG'])\n"
        "with log.open('a', encoding='utf-8') as handle:\n"
        "    handle.write(json.dumps(sys.argv[1:]) + '\\n')\n"
        "args = sys.argv[1:]\n"
        "if args[-3:] == ['remote', 'get-url', 'origin']:\n"
        "    print('https://github.com/example/project.git')\n"
        "elif args[-3:] == ['rev-parse', '--verify', 'HEAD']:\n"
        "    print(os.environ['INCEDENTAL_FAKE_GIT_HEAD'])\n"
        "else:\n"
        "    raise SystemExit(17)\n",
        encoding="utf-8",
    )
    fake_git.chmod(0o700)
    home = tmp_path / "home"
    xdg = tmp_path / "xdg"
    home.mkdir(mode=0o700)
    xdg.mkdir(mode=0o700)
    package_file = Path(incedental.__file__).resolve()
    source_override = (
        None if package_file.is_relative_to(Path(sys.prefix).resolve()) else PROJECT_ROOT / "src"
    )
    return OfflineHarness(
        console=_installed_console(),
        python=Path(sys.executable),
        guard_dir=guard_dir,
        fake_git=fake_git,
        git_log=git_log,
        home=home,
        xdg=xdg,
        source_override=source_override,
    )


def _environment(harness: OfflineHarness, marker: Path) -> dict[str, str]:
    python_paths = [harness.guard_dir]
    if harness.source_override is not None:
        python_paths.append(harness.source_override)
    return {
        "HOME": str(harness.home),
        "INCEDENTAL_FAKE_GIT_HEAD": "a" * 40,
        "INCEDENTAL_FAKE_GIT_LOG": str(harness.git_log),
        "INCEDENTAL_OFFLINE_GUARD_MARKER": str(marker),
        "INCEDENTAL_TEST_ALLOWED_EXECUTABLE": str(harness.fake_git.resolve()),
        "LC_ALL": "C.UTF-8",
        "PATH": str(harness.fake_git.parent),
        "PYTHONPATH": os.pathsep.join(map(str, python_paths)),
        "XDG_DATA_HOME": str(harness.xdg),
    }


def _read_environment(harness: OfflineHarness, marker: Path) -> dict[str, str]:
    environment = _environment(harness, marker)
    environment["INCEDENTAL_TEST_ALLOWED_EXECUTABLE"] = ""
    return environment


def _build_uv_range() -> tuple[str, str]:
    """Return the inclusive and exclusive uv_build bounds declared in pyproject.toml."""
    text = (PROJECT_ROOT / "pyproject.toml").read_text(encoding="utf-8")
    requires: list[str] = tomllib.loads(text)["build-system"]["requires"]
    bounds = re.fullmatch(r"uv_build>=(\d+\.\d+\.\d+),<(\d+\.\d+\.\d+)", ",".join(requires))
    assert bounds is not None, f"update this check for the new build requirement: {requires}"
    return bounds[1], bounds[2]


def _build_wheel(uv: str, dist: Path, environment: Mapping[str, str]) -> None:
    """Build offline, which needs a uv whose bundled backend is in the declared range."""
    probe = subprocess.run(
        [uv, "--version"],
        capture_output=True,
        check=False,
        timeout=30,
        cwd=PROJECT_ROOT,
        env=environment,
    )
    assert probe.returncode == 0, probe.stderr.decode("utf-8", "replace")
    output = probe.stdout.decode("utf-8", "replace").strip()
    low, high = _build_uv_range()
    found = re.match(r"uv (\d+)\.(\d+)\.(\d+)(?!\S)", output)
    lower, upper = (tuple(map(int, bound.split("."))) for bound in (low, high))
    if found is None or not lower <= tuple(map(int, found.groups())) < upper:
        pytest.fail(
            f"{output!r} from {uv} cannot build offline; pyproject.toml needs uv >={low},<{high}. "
            "Put a uv in that range first on PATH.",
            pytrace=False,
        )
    build = subprocess.run(
        [uv, "--no-cache", "--offline", "build", "--out-dir", str(dist)],
        capture_output=True,
        check=False,
        timeout=90,
        cwd=PROJECT_ROOT,
        env=environment,
    )
    assert build.returncode == 0, build.stderr.decode("utf-8", "replace")


def _recording_uv(directory: Path, version: str) -> tuple[str, Path]:
    executable, calls = directory / "uv", directory / "calls"
    executable.write_text(
        f'#!/bin/sh\necho "$*" >> {shlex.quote(str(calls))}\necho {shlex.quote(f"uv {version}")}\n',
        encoding="utf-8",
    )
    executable.chmod(0o700)
    return str(executable), calls


@pytest.mark.parametrize("version", ["0.0.1", "{low}rc1", "{low}.1", "{high}", "{high} (Homebrew)"])
def test_incompatible_uv_never_starts_the_offline_build(tmp_path: Path, version: str) -> None:
    low, high = _build_uv_range()
    uv, calls = _recording_uv(tmp_path, version.format(low=low, high=high))
    with pytest.raises(pytest.fail.Exception, match="cannot build offline"):
        _build_wheel(uv, tmp_path, os.environ)
    assert calls.read_text(encoding="utf-8").splitlines() == ["--version"]


@pytest.mark.parametrize("suffix", ["", " (x86_64-unknown-linux-gnu)"])
def test_compatible_uv_starts_the_offline_build(tmp_path: Path, suffix: str) -> None:
    uv, calls = _recording_uv(tmp_path, _build_uv_range()[0] + suffix)
    _build_wheel(uv, tmp_path, os.environ)
    assert calls.read_text(encoding="utf-8").splitlines() == [
        "--version",
        f"--no-cache --offline build --out-dir {tmp_path}",
    ]


@pytest.fixture(scope="module")
def installed_lookup_harness(
    tmp_path_factory: pytest.TempPathFactory,
) -> tuple[OfflineHarness, Path]:
    """Build and install the current wheel without source-checkout imports."""
    root = tmp_path_factory.mktemp("installed-lookup")
    uv = shutil.which("uv")
    assert uv is not None, "uv is required for installed-wheel acceptance"
    uv_environment = dict(os.environ)
    uv_environment["UV_CACHE_DIR"] = str(root / "uv-cache")
    dist = root / "dist"
    dist.mkdir()
    _build_wheel(uv, dist, uv_environment)
    wheels = sorted(dist.glob("*.whl"))
    assert len(wheels) == 1

    environment = root / "environment"
    created = subprocess.run(
        [uv, "venv", "--python", sys.executable, str(environment)],
        capture_output=True,
        check=False,
        timeout=30,
        cwd=PROJECT_ROOT,
        env=uv_environment,
    )
    assert created.returncode == 0, created.stderr.decode("utf-8", "replace")
    python = environment / "bin" / "python"
    installed = subprocess.run(
        [
            uv,
            "pip",
            "install",
            "--python",
            str(python),
            "--no-deps",
            str(wheels[0]),
        ],
        capture_output=True,
        check=False,
        timeout=30,
        cwd=PROJECT_ROOT,
        env=uv_environment,
    )
    assert installed.returncode == 0, installed.stderr.decode("utf-8", "replace")

    guard_dir = root / "startup"
    guard_dir.mkdir()
    (guard_dir / "sitecustomize.py").write_text(OFFLINE_GUARD, encoding="utf-8")
    fake_bin = root / "bin"
    fake_bin.mkdir()
    git_log = root / "git-calls.jsonl"
    fake_git = fake_bin / "git"
    fake_git.write_text(
        f"#!{python}\n"
        "import json, os, sys\n"
        "from pathlib import Path\n"
        "with Path(os.environ['INCEDENTAL_FAKE_GIT_LOG']).open('a', encoding='utf-8') as f:\n"
        "    f.write(json.dumps(sys.argv[1:]) + '\\n')\n"
        "args = sys.argv[1:]\n"
        "if args[-3:] == ['remote', 'get-url', 'origin']:\n"
        "    print('https://github.com/example/project.git')\n"
        "elif args[-3:] == ['rev-parse', '--verify', 'HEAD']:\n"
        "    print(os.environ['INCEDENTAL_FAKE_GIT_HEAD'])\n"
        "else:\n"
        "    raise SystemExit(17)\n",
        encoding="utf-8",
    )
    fake_git.chmod(0o700)
    home = root / "home"
    xdg = root / "xdg"
    home.mkdir(mode=0o700)
    xdg.mkdir(mode=0o700)
    harness = OfflineHarness(
        console=environment / "bin" / "incedental",
        python=python,
        guard_dir=guard_dir,
        fake_git=fake_git,
        git_log=git_log,
        home=home,
        xdg=xdg,
        source_override=None,
    )
    return harness, root


def _run_installed(
    harness: OfflineHarness,
    root: Path,
    *arguments: str,
    payload: Mapping[str, object] | None = None,
    allow_fixture_git: bool = False,
    marker_name: str,
) -> subprocess.CompletedProcess[bytes]:
    marker = root / f"{marker_name}.guard"
    environment = (
        _environment(harness, marker) if allow_fixture_git else _read_environment(harness, marker)
    )
    result = subprocess.run(
        [str(harness.console), *arguments],
        input=None if payload is None else json.dumps(payload).encode(),
        capture_output=True,
        check=False,
        timeout=30,
        cwd=root,
        env=environment,
    )
    assert marker.read_text(encoding="utf-8") == "loaded\n"
    return result


def _command(
    harness: OfflineHarness,
    db: Path,
    *,
    input_form: str,
    input_file: Path | None = None,
) -> list[str]:
    command = [str(harness.console), "log", "--db", str(db)]
    if input_form == "dash":
        command += ["--input", "-"]
    elif input_form == "file":
        assert input_file is not None
        command += ["--input", str(input_file)]
    else:
        assert input_form == "stdin"
    return command


def _run_log(
    harness: OfflineHarness,
    db: Path,
    payload: Mapping[str, object],
    *,
    input_form: str = "stdin",
    marker_name: str,
    cwd: Path,
) -> subprocess.CompletedProcess[bytes]:
    input_file: Path | None = None
    raw: bytes | None = json.dumps(payload).encode()
    if input_form == "file":
        input_file = cwd / f"{marker_name}.json"
        input_file.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        raw = None
    marker = cwd / f"{marker_name}.guard"
    result = subprocess.run(
        _command(harness, db, input_form=input_form, input_file=input_file),
        input=raw,
        capture_output=True,
        check=False,
        timeout=30,
        cwd=cwd,
        env=_environment(harness, marker),
    )
    assert marker.read_text(encoding="utf-8") == "loaded\n"
    return result


def _receipt(result: subprocess.CompletedProcess[bytes]) -> dict[str, object]:
    assert result.returncode == 0, result.stderr.decode("utf-8", "replace")
    assert result.stderr == b""
    parsed = json.loads(result.stdout)
    assert isinstance(parsed, dict)
    return cast(dict[str, object], parsed)


def _readme_payload(marker: str) -> dict[str, object]:
    readme = (PROJECT_ROOT / "README.md").read_text(encoding="utf-8")
    marked = readme.split(f"<!-- {marker} -->", 1)
    assert len(marked) == 2, f"README marker is missing: {marker}"
    fenced = marked[1].split("```json\n", 1)
    assert len(fenced) == 2, f"README JSON fence is missing after: {marker}"
    document = fenced[1].split("\n```", 1)[0]
    parsed = json.loads(document)
    assert isinstance(parsed, dict)
    return cast(dict[str, object], parsed)


def _seed_v1_store(path: Path) -> bytes:
    path.parent.mkdir(mode=0o700)
    receipt = b'{"schema_version":1,"observation_id":"legacy-observation","status":"pending"}\n'
    connection = sqlite3.connect(path, autocommit=True)
    connection.executescript(V1_SCHEMA)
    connection.execute(f"PRAGMA application_id = {APPLICATION_ID}")
    connection.execute("PRAGMA user_version = 1")
    connection.execute(
        "INSERT INTO issues VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (
            "legacy-issue",
            "legacy-lib",
            "python",
            "parse",
            "decoder",
            "legacy failure",
            "E_LEGACY",
            "0.9",
            None,
            "2026-01-01T00:00:00Z",
        ),
    )
    connection.execute(
        "INSERT INTO observations VALUES "
        "(?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (
            "legacy-observation",
            "legacy-key",
            "legacy-hash",
            "{}",
            receipt,
            None,
            "2026-01-01T00:00:00Z",
            "Legacy title",
            "legacy private evidence",
            None,
            None,
            "legacy diagnostic",
            None,
            "[]",
            "0.9",
            None,
            "legacy-agent",
            "legacy-lib",
            "python",
            "legacy-project",
            "example/legacy",
            "legacy-head",
            "caller",
            "caller",
            "caller",
        ),
    )
    connection.execute(
        "INSERT INTO publishable_texts VALUES (?, ?)",
        ("legacy-observation", "legacy public text"),
    )
    connection.close()
    path.chmod(0o600)
    return receipt


def test_installed_cli_resolution_acceptance(tmp_path: Path) -> None:
    """The installed child blocks forbidden operations and loads the guard for intake."""
    harness = _harness(tmp_path)
    sentinel = tmp_path / "forbidden-command-ran"
    forbidden = tmp_path / "forbidden"
    forbidden.write_text(f"#!/bin/sh\nprintf reached > {sentinel}\n", encoding="utf-8")
    forbidden.chmod(0o700)
    marker = tmp_path / "control.guard"
    control = subprocess.run(
        [
            str(harness.python),
            "-c",
            "import subprocess,sys; subprocess.run([sys.argv[1]], check=False)",
            str(forbidden),
        ],
        capture_output=True,
        check=False,
        timeout=20,
        cwd=tmp_path,
        env=_environment(harness, marker),
    )
    assert control.returncode != 0
    assert b"offline guard blocked child command" in control.stderr
    assert not sentinel.exists(), "the prohibited executable must not be reached"
    assert marker.is_file()

    network_marker = tmp_path / "network.guard"
    network = subprocess.run(
        [str(harness.python), "-c", "import socket; socket.create_connection(('127.0.0.1', 9))"],
        capture_output=True,
        check=False,
        timeout=20,
        cwd=tmp_path,
        env=_environment(harness, network_marker),
    )
    assert network.returncode != 0
    assert b"offline guard blocked network access" in network.stderr
    assert network_marker.is_file()

    markdown = tmp_path / "incidents.md"
    markdown.write_bytes(b"# synthetic legacy sentinel\n\xff\n")
    before = markdown.read_bytes()
    result = _run_log(
        harness,
        tmp_path / "installed" / "intake.sqlite3",
        _report("installed-resolution"),
        marker_name="installed-resolution",
        cwd=tmp_path,
    )
    assert _receipt(result)["status"] == "created"
    assert markdown.read_bytes() == before
    assert harness.git_log.is_file()
    assert all(
        json.loads(line)[-3:]
        in (["remote", "get-url", "origin"], ["rev-parse", "--verify", "HEAD"])
        for line in harness.git_log.read_text(encoding="utf-8").splitlines()
    )


def test_offline_intake_acceptance(tmp_path: Path) -> None:
    """The installed CLI satisfies Phase 07 durability, matching, and privacy contracts."""
    harness = _harness(tmp_path)
    db = tmp_path / "private" / "intake.sqlite3"
    payloads = [
        _report("concurrent-one", observed="private occurrence one"),
        _report("concurrent-two", observed="private occurrence two"),
    ]
    workers: list[tuple[subprocess.Popen[bytes], Path]] = []
    for index, payload in enumerate(payloads):
        marker = tmp_path / f"concurrent-{index}.guard"
        worker = subprocess.Popen(
            _command(harness, db, input_form="stdin"),
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            cwd=tmp_path,
            env=_environment(harness, marker),
        )
        assert worker.stdin is not None
        worker.stdin.write(json.dumps(payload).encode())
        worker.stdin.close()
        worker.stdin = None
        workers.append((worker, marker))
    results = [worker.communicate(timeout=30) for worker, _ in workers]
    for (worker, marker), (_, stderr) in zip(workers, results, strict=True):
        assert worker.returncode == 0, stderr.decode("utf-8", "replace")
        assert marker.is_file()
    receipts = [cast(dict[str, object], json.loads(stdout)) for stdout, _ in results]
    assert {receipt["status"] for receipt in receipts} == {"created", "recurrence"}
    assert len({receipt["issue_id"] for receipt in receipts}) == 1
    assert len({receipt["observation_id"] for receipt in receipts}) == 2
    issue_id = str(receipts[0]["issue_id"])

    with sqlite3.connect(db) as connection:
        assert connection.execute("SELECT count(*) FROM issues").fetchone() == (1,)
        assert connection.execute("SELECT count(*) FROM observations").fetchone() == (2,)
        assert connection.execute(
            "SELECT observed_behavior FROM observations ORDER BY observed_behavior"
        ).fetchall() == [("private occurrence one",), ("private occurrence two",)]
        provenance = connection.execute(
            "SELECT DISTINCT project_revision, dependency_revision, project_revision_source "
            "FROM observations"
        ).fetchall()
        assert provenance == [("a" * 40, "dependency-revision", "git")]
        assert connection.execute("SELECT count(*) FROM publishable_texts").fetchone() == (2,)

    for index, (payload, (expected, _)) in enumerate(zip(payloads, results, strict=True)):
        replay = _run_log(
            harness,
            db,
            payload,
            input_form="file" if index == 0 else "dash",
            marker_name=f"replay-{index}",
            cwd=tmp_path,
        )
        assert replay.stdout == expected
    changed = dict(payloads[0])
    changed["title"] = "conflicting body"
    conflict = _run_log(
        harness,
        db,
        changed,
        marker_name="conflict",
        cwd=tmp_path,
    )
    assert conflict.returncode == 2
    assert json.loads(conflict.stderr) == {
        "code": "submission_key_conflict",
        "field": "submission_key",
    }
    with sqlite3.connect(db) as reopened:
        assert reopened.execute("SELECT count(*) FROM issues").fetchone() == (1,)
        assert reopened.execute("SELECT count(*) FROM observations").fetchone() == (2,)
        reopened.execute(
            "INSERT INTO issue_links VALUES (?, ?, ?)",
            (issue_id, "example/project", 41),
        )
        reopened.execute(
            "INSERT INTO issue_applicability VALUES (?, ?, ?, ?, ?, ?)",
            ("acceptance-app", issue_id, "1.2.3", "dependency-revision", 0, "local proof"),
        )
        reopened.execute(
            "INSERT INTO issue_guidance VALUES (?, ?, ?, ?)",
            (issue_id, "workaround", "Use the screened local workaround", "acceptance-app"),
        )

    guided_payload = _report("guided-recurrence")
    guided_payload["issue_ref"] = {"repository": "example/project", "number": 41}
    guided = _receipt(
        _run_log(
            harness,
            db,
            guided_payload,
            marker_name="guided",
            cwd=tmp_path,
        )
    )
    assert guided["status"] == "recurrence"
    assert guided["guidance"] == {
        "disposition": "workaround",
        "text": "Use the screened local workaround",
    }

    other_target = _receipt(
        _run_log(
            harness,
            db,
            _report("other-target", target="other-lib"),
            marker_name="other-target",
            cwd=tmp_path,
        )
    )
    other_operation = _receipt(
        _run_log(
            harness,
            db,
            _report("other-operation", operation="publish"),
            marker_name="other-operation",
            cwd=tmp_path,
        )
    )
    assert other_target["status"] == other_operation["status"] == "created"
    assert len({issue_id, str(other_target["issue_id"]), str(other_operation["issue_id"])}) == 3

    reference_issue = _receipt(
        _run_log(
            harness,
            db,
            _report(
                "reference-issue",
                component="builder",
                condition="hook crashed",
                code="E_BUILD",
            ),
            marker_name="reference-issue",
            cwd=tmp_path,
        )
    )
    reference_issue_id = str(reference_issue["issue_id"])
    with sqlite3.connect(db) as connection:
        connection.execute(
            "INSERT INTO issue_links VALUES (?, ?, ?)",
            (reference_issue_id, "example/project", 42),
        )
    ambiguous_payload = _report("ambiguous-reference")
    ambiguous_payload["issue_ref"] = {"repository": "example/project", "number": 42}
    ambiguous = _receipt(
        _run_log(
            harness,
            db,
            ambiguous_payload,
            marker_name="ambiguous",
            cwd=tmp_path,
        )
    )
    assert ambiguous["status"] == "pending"
    candidates = cast(list[dict[str, object]], ambiguous["candidates"])
    assert {str(candidate["issue_id"]) for candidate in candidates} == {
        issue_id,
        reference_issue_id,
    }
    assert b"private dependency failure detail" not in json.dumps(ambiguous).encode()
    with sqlite3.connect(db) as connection:
        local_candidates = connection.execute(
            "SELECT issue_id, reason FROM match_candidates WHERE observation_id = ?",
            (ambiguous["observation_id"],),
        ).fetchall()
    assert {row[0] for row in local_candidates} == {issue_id, reference_issue_id}
    assert all(json.loads(row[1]) for row in local_candidates)

    unknown = _receipt(
        _run_log(
            harness,
            db,
            _report("explicit-unknown", target=None),
            marker_name="unknown",
            cwd=tmp_path,
        )
    )
    assert unknown["status"] == "pending"
    assert unknown["pending_reason"] == "unknown_target"
    assert unknown["next_action"] == "reconcile_observation"

    rejected_payload = _report("rejected-private")
    diagnostic = cast(dict[str, object], rejected_payload["diagnostic"])
    diagnostic["text"] = PRIVATE_REJECTED
    rejected = _run_log(
        harness,
        db,
        rejected_payload,
        marker_name="rejected",
        cwd=tmp_path,
    )
    assert rejected.returncode == 2
    assert PRIVATE_REJECTED.encode() not in rejected.stdout + rejected.stderr
    assert PRIVATE_REJECTED.encode() not in db.read_bytes()

    legacy_db = tmp_path / "legacy" / "intake.sqlite3"
    legacy_receipt = _seed_v1_store(legacy_db)
    migrated = _receipt(
        _run_log(
            harness,
            legacy_db,
            _report("post-migration", target="post-migration-lib"),
            marker_name="migration",
            cwd=tmp_path,
        )
    )
    assert migrated["status"] == "created"
    with sqlite3.connect(legacy_db) as connection:
        assert connection.execute("PRAGMA user_version").fetchone() == (4,)
        assert connection.execute(
            "SELECT issue_id FROM issues WHERE issue_id = 'legacy-issue'"
        ).fetchone() == ("legacy-issue",)
        assert connection.execute(
            "SELECT observation_id, receipt_json FROM observations "
            "WHERE observation_id = 'legacy-observation'"
        ).fetchone() == ("legacy-observation", legacy_receipt)
        assert connection.execute(
            "SELECT state FROM processing_state WHERE observation_id = 'legacy-observation'"
        ).fetchone() == ("pending",)

    assert stat.S_IMODE(db.parent.stat().st_mode) == 0o700
    assert stat.S_IMODE(db.stat().st_mode) == 0o600
    all_output = b"".join(stdout + stderr for stdout, stderr in results)
    assert PRIVATE_REJECTED.encode() not in all_output


def test_readme_intake_examples_are_executable(tmp_path: Path) -> None:
    """README payloads and all documented input forms stay aligned with the installed CLI."""
    readme = (PROJECT_ROOT / "README.md").read_text(encoding="utf-8")
    for invocation in (
        "incedental log --db ./private/intake.sqlite3",
        "incedental log --db ./private/intake.sqlite3 --input observation.json",
        "incedental log --db ./private/intake.sqlite3 --input -",
        "incedental --config profile.json log --db ./private/intake.sqlite3",
    ):
        assert invocation in readme

    harness = _harness(tmp_path)
    db = tmp_path / "readme" / "intake.sqlite3"
    confirmed_payload = _readme_payload("incedental-log-confirmed")
    pending_payload = _readme_payload("incedental-log-pending")
    confirmed = _receipt(
        _run_log(
            harness,
            db,
            confirmed_payload,
            marker_name="readme-confirmed",
            cwd=tmp_path,
        )
    )
    pending_result = _run_log(
        harness,
        db,
        pending_payload,
        input_form="file",
        marker_name="readme-pending-file",
        cwd=tmp_path,
    )
    pending = _receipt(pending_result)
    pending_replay = _run_log(
        harness,
        db,
        pending_payload,
        input_form="dash",
        marker_name="readme-pending-dash",
        cwd=tmp_path,
    )

    assert confirmed["status"] == "created"
    assert pending["status"] == "pending"
    assert pending["pending_reason"] == "unknown_target"
    assert pending_replay.stdout == pending_result.stdout
    with sqlite3.connect(db) as connection:
        assert connection.execute("SELECT count(*) FROM issues").fetchone() == (1,)
        assert connection.execute("SELECT count(*) FROM observations").fetchone() == (2,)


def _lookup_documents() -> tuple[dict[str, object], dict[str, object]]:
    check: dict[str, object] = {
        "target": {"name": "example-lib", "ecosystem": "python"},
        "operation": "install",
        "diagnostic": {
            "component": "resolver",
            "condition": "dependency lookup failed",
            "code": "E_RESOLVE",
        },
        "dependency_version": "1.2.3",
        "dependency_revision": "dependency-revision",
    }
    briefing: dict[str, object] = {
        "project": {"repository": "example/project", "revision": "project-head"},
        "dependencies": [
            {
                "target": {"name": "example-lib", "ecosystem": "python"},
                "dependency_version": "1.2.3",
                "dependency_revision": "dependency-revision",
            }
        ],
    }
    return check, briefing


def _json_success(result: subprocess.CompletedProcess[bytes]) -> dict[str, object]:
    assert result.returncode == 0, result.stderr.decode("utf-8", "replace")
    assert result.stderr == b""
    value = json.loads(result.stdout)
    assert isinstance(value, dict)
    return cast(dict[str, object], value)


def test_installed_cli_lookup_history_acceptance(
    installed_lookup_harness: tuple[OfflineHarness, Path],
) -> None:
    """Every Phase 08 public command works from the guarded installed wheel."""
    harness, root = installed_lookup_harness
    assert harness.source_override is None
    assert harness.console.resolve().is_relative_to(root.resolve())
    origin_marker = root / "origin.guard"
    origin = subprocess.run(
        [
            str(harness.python),
            "-c",
            "import incedental,pathlib; print(pathlib.Path(incedental.__file__).resolve())",
        ],
        capture_output=True,
        check=False,
        timeout=20,
        cwd=root,
        env=_read_environment(harness, origin_marker),
    )
    assert origin.returncode == 0, origin.stderr.decode("utf-8", "replace")
    assert Path(origin.stdout.decode().strip()).is_relative_to(root.resolve())
    assert str(PROJECT_ROOT / "src") not in origin.stdout.decode()

    network_marker = root / "installed-network.guard"
    network = subprocess.run(
        [str(harness.python), "-c", "import socket; socket.create_connection(('127.0.0.1', 9))"],
        capture_output=True,
        check=False,
        timeout=20,
        cwd=root,
        env=_read_environment(harness, network_marker),
    )
    assert network.returncode != 0
    assert b"offline guard blocked network access" in network.stderr

    child_marker = root / "installed-child.guard"
    child = subprocess.run(
        [
            str(harness.python),
            "-c",
            "import subprocess,sys; subprocess.run([sys.argv[1], '--version'])",
            str(harness.fake_git),
        ],
        capture_output=True,
        check=False,
        timeout=20,
        cwd=root,
        env=_read_environment(harness, child_marker),
    )
    assert child.returncode != 0
    assert b"offline guard blocked child command" in child.stderr
    assert not harness.git_log.exists()

    db = root / "private" / "lookup.sqlite3"
    first = _json_success(
        _run_installed(
            harness,
            root,
            "log",
            "--db",
            str(db),
            payload=_report("installed-lookup-history"),
            allow_fixture_git=True,
            marker_name="lookup-log",
        )
    )
    issue_id = str(first["issue_id"])
    observation_id = str(first["observation_id"])
    decision = {
        "issue_id": issue_id,
        "source_ref": "https://github.com/example/project/issues/41#issuecomment-900",
        "decision_date": "2026-12-14",
        "disposition": "intended_behavior",
        "rationale": "The maintainer confirmed the installed resolver contract.",
        "attribution": "maintainer_statement",
        "maintainer_attested": True,
        "use_issue_coordinates": True,
        "guidance": {
            "text": "Keep the stable installed resolver configuration.",
            "use_issue_coordinates": True,
        },
    }
    recorded = _json_success(
        _run_installed(
            harness,
            root,
            "record-decision",
            "--db",
            str(db),
            "--input",
            "-",
            "--format",
            "json",
            payload=decision,
            marker_name="lookup-decision",
        )
    )
    decision_id = str(recorded["decision_id"])
    check, briefing = _lookup_documents()
    checked = _json_success(
        _run_installed(
            harness,
            root,
            "check",
            "--db",
            str(db),
            "--input",
            "-",
            "--format",
            "json",
            payload=check,
            marker_name="lookup-check",
        )
    )
    assert checked["status"] == "match"
    assert checked["issue_id"] == issue_id
    assert cast(dict[str, object], checked["policy"])["decision_id"] == decision_id

    briefed = _json_success(
        _run_installed(
            harness,
            root,
            "brief",
            "--db",
            str(db),
            "--input",
            "-",
            "--format",
            "json",
            payload=briefing,
            marker_name="lookup-brief",
        )
    )
    assert [item["issue_id"] for item in cast(list[dict[str, object]], briefed["items"])] == [
        issue_id
    ]

    listed = _json_success(
        _run_installed(
            harness,
            root,
            "list",
            "--db",
            str(db),
            "--resource",
            "issues",
            "--format",
            "json",
            marker_name="lookup-list",
        )
    )
    searched = _json_success(
        _run_installed(
            harness,
            root,
            "search",
            "--db",
            str(db),
            "--query",
            "example-lib",
            "--format",
            "json",
            marker_name="lookup-search",
        )
    )
    assert cast(list[dict[str, object]], listed["records"])[0]["issue_id"] == issue_id
    assert any(
        record.get("issue_id") == issue_id
        for record in cast(list[dict[str, object]], searched["records"])
    )
    for record_id in (issue_id, observation_id, decision_id):
        shown = _json_success(
            _run_installed(
                harness,
                root,
                "show",
                "--db",
                str(db),
                record_id,
                "--format",
                "json",
                marker_name=f"lookup-show-{record_id}",
            )
        )
        assert shown["status"] == "ok"

    recurrence_payload = _report("installed-lookup-recurrence")
    recurrence = _json_success(
        _run_installed(
            harness,
            root,
            "log",
            "--db",
            str(db),
            payload=recurrence_payload,
            allow_fixture_git=True,
            marker_name="lookup-recurrence",
        )
    )
    assert recurrence["status"] == "recurrence"
    assert cast(dict[str, object], recurrence["policy_snapshot"])["decision_id"] == decision_id


def test_installed_lookup_guard_rejects_fixture_git_for_reads(
    installed_lookup_harness: tuple[OfflineHarness, Path],
) -> None:
    harness, root = installed_lookup_harness
    allowed_marker = root / "allowed-git-control.guard"
    allowed = subprocess.run(
        [
            str(harness.python),
            "-c",
            "import subprocess,sys; "
            "subprocess.run([sys.argv[1], 'rev-parse', '--verify', 'HEAD'], check=True)",
            str(harness.fake_git),
        ],
        capture_output=True,
        check=False,
        timeout=20,
        cwd=root,
        env=_environment(harness, allowed_marker),
    )
    assert allowed.returncode == 0, allowed.stderr.decode("utf-8", "replace")
    marker = root / "read-git-control.guard"
    denied = subprocess.run(
        [
            str(harness.python),
            "-c",
            "import subprocess,sys; subprocess.run([sys.argv[1], 'rev-parse', '--verify', 'HEAD'])",
            str(harness.fake_git),
        ],
        capture_output=True,
        check=False,
        timeout=20,
        cwd=root,
        env=_read_environment(harness, marker),
    )
    assert denied.returncode != 0
    assert b"offline guard blocked child command" in denied.stderr
    assert harness.git_log.is_file(), "the controlled log path must have invoked fixture Git"


def test_installed_lookup_rejected_secret_neither_persists_nor_echoes(
    installed_lookup_harness: tuple[OfflineHarness, Path],
) -> None:
    harness, root = installed_lookup_harness
    db = root / "private-rejected" / "lookup.sqlite3"
    accepted = _json_success(
        _run_installed(
            harness,
            root,
            "log",
            "--db",
            str(db),
            payload=_report("rejected-secret-baseline"),
            allow_fixture_git=True,
            marker_name="rejected-baseline",
        )
    )
    issue_id = str(accepted["issue_id"])
    before = (0,)
    rejected = {
        "issue_id": issue_id,
        "source_ref": "https://github.com/example/project/issues/41#issuecomment-901",
        "decision_date": "2026-12-15",
        "disposition": "wont_fix",
        "rationale": PRIVATE_REJECTED,
        "attribution": "maintainer_statement",
        "maintainer_attested": True,
        "use_issue_coordinates": True,
    }
    result = _run_installed(
        harness,
        root,
        "record-decision",
        "--db",
        str(db),
        "--input",
        "-",
        "--format",
        "json",
        payload=rejected,
        marker_name="lookup-rejected",
    )
    assert result.returncode == 2
    assert PRIVATE_REJECTED.encode() not in result.stdout + result.stderr
    assert PRIVATE_REJECTED.encode() not in db.read_bytes()
    assert PRIVATE_REJECTED not in harness.git_log.read_text(encoding="utf-8")
    with sqlite3.connect(db) as connection:
        assert connection.execute("SELECT count(*) FROM upstream_decisions").fetchone() == before


def test_readme_lookup_examples_are_executable(
    installed_lookup_harness: tuple[OfflineHarness, Path],
) -> None:
    harness, root = installed_lookup_harness
    readme = (PROJECT_ROOT / "README.md").read_text(encoding="utf-8")
    start = "<!-- incedental-lookup-commands:start -->"
    end = "<!-- incedental-lookup-commands:end -->"
    assert start in readme and end in readme
    commands_section = readme.split(start, 1)[1].split(end, 1)[0]
    commands = commands_section.split("```sh\n", 1)[1].split("\n```", 1)[0]
    for command in (
        "incedental brief",
        "incedental check",
        "incedental list",
        "incedental search",
        "incedental show",
        "incedental record-decision",
        "incedental log",
    ):
        assert command in commands

    db = root / "private-readme" / "lookup.sqlite3"
    baseline = _json_success(
        _run_installed(
            harness,
            root,
            "log",
            "--db",
            str(db),
            payload=_report("readme-baseline"),
            allow_fixture_git=True,
            marker_name="readme-baseline",
        )
    )
    baseline_decision = {
        "issue_id": baseline["issue_id"],
        "source_ref": "https://github.com/example/project/issues/41#issuecomment-900",
        "decision_date": "2026-12-14",
        "disposition": "intended_behavior",
        "rationale": "The maintainer confirmed the installed resolver contract.",
        "attribution": "maintainer_statement",
        "maintainer_attested": True,
        "use_issue_coordinates": True,
        "guidance": {
            "text": "Keep the stable installed resolver configuration.",
            "use_issue_coordinates": True,
        },
    }
    _json_success(
        _run_installed(
            harness,
            root,
            "record-decision",
            "--db",
            str(db),
            "--input",
            "-",
            "--format",
            "json",
            payload=baseline_decision,
            marker_name="readme-baseline-decision",
        )
    )
    with sqlite3.connect(db) as connection:
        issue_id, observation_id, decision_id = connection.execute(
            "SELECT i.issue_id, o.observation_id, d.decision_id "
            "FROM issues i JOIN observations o ON o.issue_id = i.issue_id "
            "JOIN upstream_decisions d ON d.issue_id = i.issue_id "
            "ORDER BY o.accepted_at, d.append_sequence LIMIT 1"
        ).fetchone()
    check, briefing = _lookup_documents()
    paths = {
        "$DB": str(db),
        "$DEPENDENCIES": str(root / "readme-dependencies.json"),
        "$CHECK": str(root / "readme-check.json"),
        "$DECISION": str(root / "readme-decision.json"),
        "$OBSERVATION": str(root / "readme-observation.json"),
        "$ISSUE_ID": str(issue_id),
        "$OBSERVATION_ID": str(observation_id),
        "$DECISION_ID": str(decision_id),
    }
    Path(paths["$DEPENDENCIES"]).write_text(json.dumps(briefing), encoding="utf-8")
    Path(paths["$CHECK"]).write_text(json.dumps(check), encoding="utf-8")
    Path(paths["$DECISION"]).write_text(
        json.dumps(
            {
                "issue_id": issue_id,
                "source_ref": "https://github.com/example/project/issues/41#issuecomment-900",
                "decision_date": "2026-12-14",
                "disposition": "intended_behavior",
                "rationale": "The maintainer confirmed the installed resolver contract.",
                "attribution": "maintainer_statement",
                "maintainer_attested": True,
                "use_issue_coordinates": True,
                "guidance": {
                    "text": "Keep the stable installed resolver configuration.",
                    "use_issue_coordinates": True,
                },
            }
        ),
        encoding="utf-8",
    )
    Path(paths["$OBSERVATION"]).write_text(
        json.dumps(_report("readme-lookup-observation")), encoding="utf-8"
    )
    for index, line in enumerate(commands.splitlines()):
        tokens = shlex.split(line)
        assert tokens[0] == "incedental"
        substituted = [paths.get(token, token) for token in tokens[1:]]
        result = _run_installed(
            harness,
            root,
            *substituted,
            allow_fixture_git=tokens[1] == "log",
            marker_name=f"readme-command-{index}",
        )
        assert result.returncode == 0, f"{line}: {result.stderr.decode('utf-8', 'replace')}"

    typo = _run_installed(
        harness,
        root,
        "check",
        "--db",
        str(db),
        "--input",
        "-",
        "--format",
        "yaml",
        payload=_lookup_documents()[0],
        marker_name="readme-flag-mutation",
    )
    assert typo.returncode != 0


def _phase09_seed(
    harness: OfflineHarness, root: Path, db: Path, *, submission: str
) -> tuple[str, Path]:
    payload = _report(submission)
    payload["publishable_text"] = (
        "Title: Benign installed resolver failure\n"
        "Affected: version=1.2.3\n"
        "Steps: Run the synthetic resolver once\n"
        "Expected: artifact resolves\n"
        "Actual: artifact remains missing\n"
        "Attribution:\nIntroduced by: example-author\n"
    )
    receipt = _receipt(_run_log(harness, db, payload, marker_name=f"{submission}-log", cwd=root))
    issue_id = str(receipt["issue_id"])
    policy = {
        "schema_version": 1,
        "issue_id": issue_id,
        "repository": "example/project",
        "ownership": "personal",
        "permissions": {"filing": True, "commenting": False, "remediation": True},
        "destination": "example/project",
        "rule_source": "https://example.invalid/contributing",
        "rule_revision": f"policy-{submission}",
        "template_required": False,
        "attribution": {
            "section": "Attribution:",
            "fields": {"Introduced by": "example-author"},
            "exempt": False,
        },
        "no_template_rule": True,
    }
    policy_path = root / f"{submission}-policy.json"
    policy_path.write_text(json.dumps(policy), encoding="utf-8")
    result = _run_installed(
        harness,
        root,
        "record-policy",
        "--db",
        str(db),
        "--input",
        str(policy_path),
        marker_name=f"{submission}-policy",
    )
    assert result.returncode == 0, result.stderr.decode("utf-8", "replace")
    return issue_id, policy_path


def _operator_python(
    harness: OfflineHarness, root: Path, script: str, *arguments: str, marker: str
) -> subprocess.CompletedProcess[bytes]:
    guard = root / f"{marker}.guard"
    result = subprocess.run(
        [str(harness.python), "-c", script, *arguments],
        capture_output=True,
        check=False,
        timeout=30,
        cwd=root,
        env=_read_environment(harness, guard),
    )
    assert guard.read_text(encoding="utf-8") == "loaded\n"
    return result


def _installed_behavior(
    harness: OfflineHarness, root: Path, fake_gh: Path, script: str, *, marker: str
) -> subprocess.CompletedProcess[bytes]:
    guard = root / f"{marker}.guard"
    allowed_gh = root / "gh"
    shutil.copy2(fake_gh / "gh", allowed_gh)
    allowed_gh.chmod(0o700)
    environment = _environment(harness, guard)
    environment.update(
        INCEDENTAL_FAKE_GH=str(fake_gh),
        INCEDENTAL_TEST_ALLOWED_EXECUTABLE=str(allowed_gh.resolve()),
        PATH=str(root),
        PYTHONPATH=os.pathsep.join((str(harness.guard_dir), str(PROJECT_ROOT / "tests"))),
    )
    resolved = shutil.which("gh", path=environment["PATH"])
    assert resolved is not None
    assert (
        Path(resolved).resolve()
        == Path(environment["INCEDENTAL_TEST_ALLOWED_EXECUTABLE"]).resolve()
    )
    pytest_stub = (
        "import sys,types; "
        "mark=types.SimpleNamespace(parametrize=lambda *a,**k: (lambda fn: fn)); "
        "sys.modules['pytest']=types.SimpleNamespace(mark=mark,MonkeyPatch=object,"
        "CaptureFixture=object,raises=None,fixture=lambda *a,**k: (lambda fn: fn)); "
    )
    result = subprocess.run(
        [str(harness.python), "-c", pytest_stub + script, str(root), str(fake_gh)],
        capture_output=True,
        check=False,
        timeout=30,
        cwd=root,
        env=environment,
    )
    assert guard.read_text(encoding="utf-8") == "loaded\n"
    return result


def test_installed_operator_grant_lifecycle(
    installed_lookup_harness: tuple[OfflineHarness, Path],
) -> None:
    readme = (PROJECT_ROOT / "README.md").read_text(encoding="utf-8")
    assert "<!-- incedental-phase09-operator:start -->" in readme
    harness, root = installed_lookup_harness
    db = root / "phase09-lifecycle" / "intake.sqlite3"
    issue_id, _ = _phase09_seed(harness, root, db, submission="phase09-lifecycle")
    script = """
import json, sys
from datetime import UTC, datetime, timedelta
from pathlib import Path
from incedental.authority import register_task_grant, inspect_task_grant, revoke_task_grant
db, issue = Path(sys.argv[1]), sys.argv[2]
now = datetime.now(UTC)
grant = register_task_grant(db, issue_id=issue, repository='example/project',
    action='immediate_remediation', issuer='operator:installed', task_ref='installed-task',
    policy_revision='policy-phase09-lifecycle',
    issued_at=(now-timedelta(minutes=1)).isoformat(),
    expires_at=(now+timedelta(hours=1)).isoformat())
active = inspect_task_grant(db, grant_id=grant.grant_id)
revoked = revoke_task_grant(db, grant_id=grant.grant_id,
    issuer='operator:installed', reason_code='acceptance_complete')
replay = register_task_grant(db, issue_id=issue, repository='example/project',
    action='immediate_remediation', issuer='operator:installed', task_ref='installed-task',
    policy_revision='policy-phase09-lifecycle',
    issued_at=grant.issued_at, expires_at=grant.expires_at)
print(json.dumps({'grant_id': grant.grant_id, 'active': active.status,
                  'revoked': revoked.status, 'replay': replay.status}))
"""
    result = _operator_python(
        harness, root, script, str(db), issue_id, marker="phase09-lifecycle-operator"
    )
    assert result.returncode == 0, result.stderr.decode("utf-8", "replace")
    outcome = json.loads(result.stdout)
    assert outcome["active"] == "active"
    assert outcome["revoked"] == outcome["replay"] == "revoked"


def test_installed_immediate_issue_publication_acceptance(
    installed_lookup_harness: tuple[OfflineHarness, Path],
    fake_gh: Path,
) -> None:
    harness, root = installed_lookup_harness
    result = _installed_behavior(
        harness,
        root,
        fake_gh,
        "from pathlib import Path; "
        "from test_publication import _filing_db,_pin_patterns,_post_calls,_screening_profile; "
        "from incedental.cli import main; "
        "import incedental.publication as p,sys; case=Path(sys.argv[1])/'immediate'; "
        "case.mkdir(exist_ok=True); db=_filing_db(case); "
        "_pin_patterns(db,('never-present-canary',)); "
        "assert main(['ensure-issue','issue-1','--db',str(db)])!=0; "
        "assert _post_calls(Path(sys.argv[2]))==[]; "
        "assert main(['--config',str(_screening_profile(case)),"
        "'ensure-issue','issue-1','--db',str(db)])==0; "
        "assert len(_post_calls(Path(sys.argv[2])))==1; print(p.__file__)",
        marker="phase09-publication-origin",
    )
    assert result.returncode == 0, result.stderr.decode("utf-8", "replace")
    assert str(PROJECT_ROOT / "src") not in result.stdout.decode()


def test_installed_public_evidence_controls(
    installed_lookup_harness: tuple[OfflineHarness, Path],
    fake_gh: Path,
) -> None:
    harness, root = installed_lookup_harness
    result = _installed_behavior(
        harness,
        root,
        fake_gh,
        "from pathlib import Path; "
        "from test_publication import "
        "_filing_db,_pin_patterns,_publish,_post_calls,_screening_profile; "
        "from incedental.cli import main; "
        "from incedental.intake_db import open_intake_db; "
        "import sys; case=Path(sys.argv[1])/'evidence'; case.mkdir(exist_ok=True); "
        "db=_filing_db(case); _pin_patterns(db,('synthetic resolver',)); "
        "r=_publish(db,Path(sys.argv[2]),patterns=('synthetic resolver',)); "
        "assert r.reason_code=='payload_screening_failed'; "
        "profile=_screening_profile(case,('synthetic resolver',)); "
        "assert main(['--config',str(profile),'ensure-issue','issue-1','--db',str(db)])!=0; "
        "c=open_intake_db(db); "
        "assert c.execute('SELECT COUNT(*) FROM publication_actions').fetchone()==(0,); "
        "c.close(); "
        "assert _post_calls(Path(sys.argv[2]))==[]; print('bounded')",
        marker="phase09-public-evidence",
    )
    assert result.returncode == 0, result.stderr.decode("utf-8", "replace")
    assert b'"reason_code":"payload_screening_failed"' in result.stdout
    assert result.stdout.endswith(b"bounded\n")


def test_installed_invalid_task_grants_never_call_gh_or_allow_fix(
    installed_lookup_harness: tuple[OfflineHarness, Path],
) -> None:
    harness, root = installed_lookup_harness
    db = root / "phase09-invalid" / "intake.sqlite3"
    issue_id, _ = _phase09_seed(harness, root, db, submission="phase09-invalid")
    result = _run_installed(
        harness,
        root,
        "ensure-issue",
        issue_id,
        "--db",
        str(db),
        "--caller-actor",
        "self-asserted",
        marker_name="phase09-invalid-ensure",
    )
    assert result.returncode != 0
    document = json.loads(result.stdout)
    assert document["remediation_authorized"] is False
    assert document["reason_code"] == "task_grant_required"


def test_installed_deferred_routes_never_call_gh(
    installed_lookup_harness: tuple[OfflineHarness, Path],
) -> None:
    harness, root = installed_lookup_harness
    db = root / "phase09-deferred" / "intake.sqlite3"
    issue_id, _ = _phase09_seed(harness, root, db, submission="phase09-deferred")
    result = _run_installed(
        harness,
        root,
        "route-authority",
        issue_id,
        "--db",
        str(db),
        marker_name="phase09-deferred-route",
    )
    assert result.returncode == 0
    assert json.loads(result.stdout)["route"] == "overnight"


def test_installed_log_stays_offline(
    installed_lookup_harness: tuple[OfflineHarness, Path],
) -> None:
    harness, root = installed_lookup_harness
    result = _run_log(
        harness,
        root / "phase09-offline" / "intake.sqlite3",
        _report("phase09-offline"),
        marker_name="phase09-offline-log",
        cwd=root,
    )
    assert _receipt(result)["status"] == "created"


def test_installed_interruption_retry_posts_once(
    installed_lookup_harness: tuple[OfflineHarness, Path],
    fake_gh: Path,
) -> None:
    harness, root = installed_lookup_harness
    result = _installed_behavior(
        harness,
        root,
        fake_gh,
        "from pathlib import Path; from test_publication import "
        "_filing_db,_pin_patterns,_post_calls,_settings,_screening_profile; "
        "from incedental.cli import main; import sys; "
        "from incedental.authority import revoke_task_grant,register_task_grant; "
        "from incedental.intake_db import open_intake_db; "
        "from datetime import UTC,datetime,timedelta; "
        "root=Path(sys.argv[1]); gh=Path(sys.argv[2]); case=root/'recovery'; "
        "case.mkdir(exist_ok=True); db=_filing_db(case); "
        "_pin_patterns(db,('never-present-canary',)); "
        "_settings(gh,reply='lost'); "
        "assert main(['--config',str(_screening_profile(case)),"
        "'ensure-issue','issue-1','--db',str(db)])!=0; "
        "assert len(_post_calls(gh))==1; "
        "c=open_intake_db(db); "
        "gid=str(c.execute('SELECT grant_id FROM task_grants').fetchone()[0]); c.close(); "
        "revoke_task_grant(db,grant_id=gid,issuer='operator:installed',reason_code='renew'); "
        "before=len(_post_calls(gh)); assert main(['ensure-issue','issue-1','--db',str(db)])!=0; "
        "assert len(_post_calls(gh))==before; now=datetime.now(UTC); "
        "register_task_grant(db,issue_id='issue-1',repository='example-org/example-repo',"
        "action='immediate_remediation',issuer='operator:installed',task_ref='renewal',"
        "policy_revision='policy-filing-r1',"
        "issued_at=(now-timedelta(minutes=1)).isoformat(),"
        "expires_at=(now+timedelta(hours=1)).isoformat()); "
        "_settings(gh); assert main(['ensure-issue','issue-1','--db',str(db)])==0; "
        "assert len(_post_calls(gh))==1; print('recovery-first')",
        marker="phase09-recovery-contract",
    )
    assert result.returncode == 0, result.stderr.decode("utf-8", "replace")
    assert result.stdout.endswith(b"recovery-first\n")
