"""SQLite intake CLI acceptance controls."""

import json
import os
import shutil
import sqlite3
import stat
import subprocess
import sys
import time
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import cast

import pytest

PROJECT_ROOT = Path(__file__).parents[1]
SOURCE_ROOT = PROJECT_ROOT / "src"
MAX_INPUT_BYTES = 256 * 1024
PRIVATE_TOKEN = "ghp_" + "A" * 24


def _payload(key: str = "submission-1") -> dict[str, object]:
    return {
        "submission_key": key,
        "target": {"name": "example-lib", "ecosystem": "python"},
        "title": "Parser drops a field",
        "observed_behavior": "field  value is absent",
        "expected_behavior": "field remains present",
        "reproduction": "run the parser twice",
        "operation": "parse",
        "diagnostic": {
            "component": "decoder",
            "condition": "missing field",
            "code": "E_PARSE",
            "text": "private stack detail",
        },
        "workaround": "retry with the stable parser",
        "external_links": ["https://example.invalid/one", "https://example.invalid/two"],
        "dependency_version": "1.2.3",
        "dependency_revision": "abc123",
        "agent": "pytest-agent",
        "project": {
            "name": "sample-project",
            "repository": "example/project",
            "revision": "deadbeef",
        },
        "publishable_text": "Public reproduction without private paths",
    }


def _environment(extra: Mapping[str, str] | None = None) -> dict[str, str]:
    environment = dict(os.environ)
    environment["PYTHONPATH"] = str(SOURCE_ROOT)
    if extra is not None:
        environment.update(extra)
    return environment


def _run_log(
    db: Path,
    *,
    payload: object | None = None,
    raw: bytes | None = None,
    input_path: Path | str | None = None,
    config: Path | None = None,
    cwd: Path | None = None,
    env: Mapping[str, str] | None = None,
) -> subprocess.CompletedProcess[bytes]:
    command = [sys.executable, "-m", "incedental"]
    if config is not None:
        command += ["--config", str(config)]
    command += ["log", "--db", str(db)]
    if input_path is not None:
        command += ["--input", str(input_path)]
    if raw is None and payload is not None:
        raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    return subprocess.run(
        command,
        input=raw,
        capture_output=True,
        check=False,
        timeout=30,
        cwd=cwd,
        env=_environment(env),
    )


def _error(result: subprocess.CompletedProcess[bytes]) -> dict[str, object]:
    assert result.stdout == b""
    assert result.stderr.endswith(b"\n")
    parsed = json.loads(result.stderr)
    assert isinstance(parsed, dict)
    return cast(dict[str, object], parsed)


def test_public_log_decision_check_recurrence_without_scope_fixtures(
    tmp_path: Path,
) -> None:
    db = tmp_path / "public-flow" / "intake.sqlite3"
    original_payload = _payload("public-original")
    original = _run_log(db, payload=original_payload)
    assert original.returncode == 0 and original.stderr == b""
    issue_id = str(json.loads(original.stdout)["issue_id"])

    decision = {
        "issue_id": issue_id,
        "source_ref": "https://github.com/example/project/issues/41#issuecomment-900",
        "decision_date": "2026-12-14",
        "disposition": "intended_behavior",
        "rationale": "The maintainer confirmed the parser contract.",
        "attribution": "maintainer_statement",
        "maintainer_attested": True,
        "use_issue_coordinates": True,
        "guidance": {
            "text": "Keep the stable parser configuration.",
            "use_issue_coordinates": True,
        },
    }
    decision_path = tmp_path / "decision.json"
    decision_path.write_text(json.dumps(decision), encoding="utf-8")
    recorded = subprocess.run(
        [
            sys.executable,
            "-m",
            "incedental",
            "record-decision",
            "--db",
            str(db),
            "--input",
            str(decision_path),
            "--format",
            "json",
        ],
        capture_output=True,
        check=False,
        timeout=30,
        cwd=tmp_path,
        env=_environment(),
    )
    assert recorded.returncode == 0 and recorded.stderr == b""

    check_path = tmp_path / "check.json"
    check_path.write_text(
        json.dumps(
            {
                "target": original_payload["target"],
                "operation": original_payload["operation"],
                "diagnostic": {
                    "component": cast(dict[str, object], original_payload["diagnostic"])[
                        "component"
                    ],
                    "condition": cast(dict[str, object], original_payload["diagnostic"])[
                        "condition"
                    ],
                    "code": cast(dict[str, object], original_payload["diagnostic"])["code"],
                },
                "dependency_version": original_payload["dependency_version"],
                "dependency_revision": original_payload["dependency_revision"],
            }
        ),
        encoding="utf-8",
    )
    checked = subprocess.run(
        [
            sys.executable,
            "-m",
            "incedental",
            "check",
            "--db",
            str(db),
            "--input",
            str(check_path),
            "--format",
            "json",
        ],
        capture_output=True,
        check=False,
        timeout=30,
        cwd=tmp_path,
        env=_environment(),
    )
    assert checked.returncode == 0 and checked.stderr == b""
    assert json.loads(checked.stdout)["policy"]["suppress"] is True

    recurrence_payload = _payload("public-recurrence")
    recurrence = _run_log(db, payload=recurrence_payload)
    assert recurrence.returncode == 0 and recurrence.stderr == b""
    receipt = json.loads(recurrence.stdout)
    assert receipt["schema_version"] == 2
    assert receipt["status"] == "recurrence"
    assert receipt["issue_id"] == issue_id
    assert receipt["policy_snapshot"]["suppress"] is True


def test_log_accepts_and_replays_observation(tmp_path: Path) -> None:
    db = tmp_path / "private" / "intake.sqlite3"
    payload = _payload()

    first = _run_log(db, payload=payload)
    assert first.returncode == 0, first.stderr.decode("utf-8", "replace")
    receipt = json.loads(first.stdout)
    assert receipt == {
        "schema_version": 1,
        "observation_id": receipt["observation_id"],
        "status": "created",
        "issue_id": receipt["issue_id"],
    }
    assert first.stderr == b""

    input_file = tmp_path / "observation.json"
    input_file.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    replay_file = _run_log(db, input_path=input_file)
    replay_dash = _run_log(db, payload=payload, input_path="-")
    assert replay_file.returncode == replay_dash.returncode == 0
    assert replay_file.stdout == replay_dash.stdout == first.stdout

    changed = _payload()
    changed["observed_behavior"] = "field value is absent"
    conflict = _run_log(db, payload=changed)
    assert conflict.returncode == 2
    assert _error(conflict) == {"code": "submission_key_conflict", "field": "submission_key"}

    second = _run_log(db, payload=_payload("submission-2"))
    assert second.returncode == 0
    second_receipt = json.loads(second.stdout)
    assert second_receipt["status"] == "recurrence"
    assert second_receipt["issue_id"] == receipt["issue_id"]
    assert second_receipt["observation_id"] != receipt["observation_id"]

    with sqlite3.connect(db) as connection:
        assert connection.execute("SELECT count(*) FROM issues").fetchone() == (1,)
        assert connection.execute("SELECT count(*) FROM observations").fetchone() == (2,)
        assert connection.execute("SELECT count(*) FROM publishable_texts").fetchone() == (2,)
        evidence = connection.execute(
            "SELECT observed_behavior, diagnostic_text FROM observations "
            "ORDER BY accepted_at, observation_id LIMIT 1"
        ).fetchone()
        assert evidence == ("field  value is absent", "private stack detail")
        assert connection.execute(
            "SELECT text FROM publishable_texts ORDER BY observation_id LIMIT 1"
        ).fetchone() == ("Public reproduction without private paths",)

    assert stat.S_IMODE(db.parent.stat().st_mode) == 0o700
    assert stat.S_IMODE(db.stat().st_mode) == 0o600


@pytest.mark.parametrize(
    ("remove", "replacement", "reason"),
    [
        ("operation", None, "incomplete_evidence"),
        ("target", None, "unknown_target"),
        ("dependency_coordinates", None, "uncertain_version"),
    ],
)
def test_log_incomplete_observation_stays_pending(
    tmp_path: Path, remove: str, replacement: object, reason: str
) -> None:
    payload = _payload()
    if remove == "dependency_coordinates":
        payload.pop("dependency_version")
        payload.pop("dependency_revision")
    elif replacement is None and remove != "target":
        payload.pop(remove)
    else:
        payload[remove] = replacement
    db = tmp_path / remove / "intake.sqlite3"

    result = _run_log(db, payload=payload)

    assert result.returncode == 0, result.stderr.decode("utf-8", "replace")
    receipt = json.loads(result.stdout)
    assert receipt == {
        "schema_version": 1,
        "observation_id": receipt["observation_id"],
        "status": "pending",
        "pending_reason": reason,
        "candidates": [],
        "next_action": "reconcile_observation",
    }
    with sqlite3.connect(db) as connection:
        assert connection.execute("SELECT count(*) FROM issues").fetchone() == (0,)
        assert connection.execute("SELECT count(*) FROM observations").fetchone() == (1,)


def test_log_revision_only_creates_and_replays_exact_receipt(tmp_path: Path) -> None:
    db = tmp_path / "revision-only" / "intake.sqlite3"
    payload = _payload("revision-only")
    payload.pop("dependency_version")

    first = _run_log(db, payload=payload)
    replay = _run_log(db, payload=payload)

    assert first.returncode == replay.returncode == 0
    receipt = json.loads(first.stdout)
    assert receipt["status"] == "created"
    assert replay.stdout == first.stdout
    with sqlite3.connect(db) as connection:
        assert connection.execute(
            "SELECT dependency_version, dependency_revision FROM issues"
        ).fetchone() == (None, "abc123")
        assert connection.execute("SELECT count(*) FROM observations").fetchone() == (1,)


def test_log_revision_only_matches_a_distinct_occurrence(tmp_path: Path) -> None:
    db = tmp_path / "revision-only-recurrence" / "intake.sqlite3"
    original = _payload("revision-only-original")
    original.pop("dependency_version")
    followup = {**original, "submission_key": "revision-only-followup"}

    first = _run_log(db, payload=original)
    second = _run_log(db, payload=followup)

    assert first.returncode == second.returncode == 0
    original_receipt = json.loads(first.stdout)
    recurrence_receipt = json.loads(second.stdout)
    assert original_receipt["status"] == "created"
    assert recurrence_receipt["status"] == "recurrence"
    assert recurrence_receipt["issue_id"] == original_receipt["issue_id"]
    assert recurrence_receipt["observation_id"] != original_receipt["observation_id"]
    with sqlite3.connect(db) as connection:
        assert connection.execute("SELECT count(*) FROM issues").fetchone() == (1,)
        assert connection.execute("SELECT count(*) FROM observations").fetchone() == (2,)


@pytest.mark.parametrize(
    ("raw", "code", "field"),
    [
        (b"", "invalid_input", "root"),
        (b"null", "invalid_input", "root"),
        (b'{"submission_key":"a","submission_key":"b"}', "duplicate_field", "submission_key"),
        (b"\xff", "invalid_utf8", "root"),
        (b'{"submission_key":"a","unknown":1}', "unknown_field", "unknown"),
    ],
)
def test_log_rejects_invalid_documents_before_database(
    tmp_path: Path, raw: bytes, code: str, field: str
) -> None:
    db = tmp_path / "private" / "intake.sqlite3"
    result = _run_log(db, raw=raw)
    assert result.returncode == 2
    error = _error(result)
    assert error["code"] == code
    assert error["field"] == field
    assert not db.exists()


def test_log_rejects_oversized_input_before_database(tmp_path: Path) -> None:
    db = tmp_path / "private" / "intake.sqlite3"
    result = _run_log(db, raw=b" " * (MAX_INPUT_BYTES + 1))
    assert result.returncode == 2
    assert _error(result) == {"code": "input_too_large", "field": "root"}
    assert not db.exists()


@pytest.mark.parametrize("number", [True, 1.0, 0, -1, 9223372036854775808])
def test_log_rejects_invalid_issue_numbers_before_database(tmp_path: Path, number: object) -> None:
    payload = _payload()
    payload["issue_ref"] = {"repository": "example/project", "number": number}
    db = tmp_path / str(number) / "intake.sqlite3"
    result = _run_log(db, payload=payload)
    assert result.returncode == 2
    assert _error(result) == {
        "code": "invalid_value",
        "field": "issue_ref.number",
        "rule": "integer_1_to_9223372036854775807",
    }
    assert not db.exists()


@pytest.mark.parametrize("number", [1, 9223372036854775807])
def test_log_accepts_issue_number_bounds(tmp_path: Path, number: int) -> None:
    payload = _payload(f"issue-{number}")
    payload["issue_ref"] = {"repository": "example/project", "number": number}
    result = _run_log(tmp_path / str(number) / "intake.sqlite3", payload=payload)
    assert result.returncode == 0, result.stderr.decode("utf-8", "replace")


def test_log_screening_rejection_claims_no_key_and_never_echoes_value(tmp_path: Path) -> None:
    db = tmp_path / "private" / "intake.sqlite3"
    payload = _payload()
    payload["diagnostic"] = {
        "component": "decoder",
        "condition": "missing field",
        "text": PRIVATE_TOKEN,
    }
    rejected = _run_log(db, payload=payload)
    assert rejected.returncode == 2
    assert _error(rejected) == {
        "code": "screening_rejected",
        "field": "diagnostic.text",
        "rule": "builtin:github-token",
    }
    assert PRIVATE_TOKEN.encode() not in rejected.stdout + rejected.stderr
    assert not db.exists()

    payload["diagnostic"] = {
        "component": "decoder",
        "condition": "missing field",
        "text": "safe detail",
    }
    corrected = _run_log(db, payload=payload)
    assert corrected.returncode == 0, corrected.stderr.decode("utf-8", "replace")


def test_log_uses_explicit_profile_rules_and_rejects_malformed_profile(
    tmp_path: Path,
    valid_profile_dict: dict[str, object],
    write_profile: Callable[[object], Path],
) -> None:
    valid_profile_dict["pii_patterns"] = ["PRIVATE-MARKER"]
    profile = write_profile(valid_profile_dict)
    payload = _payload()
    payload["workaround"] = "contains PRIVATE-MARKER"
    db = tmp_path / "profile" / "intake.sqlite3"
    rejected = _run_log(db, payload=payload, config=profile)
    assert rejected.returncode == 2
    assert _error(rejected) == {
        "code": "screening_rejected",
        "field": "workaround",
        "rule": "profile:0",
    }
    assert not db.exists()

    profile.write_text("{", encoding="utf-8")
    malformed = _run_log(db, payload=_payload(), config=profile)
    assert malformed.returncode == 2
    error = _error(malformed)
    assert error["code"] == "invalid_profile"
    assert "PRIVATE-MARKER" not in malformed.stderr.decode("utf-8", "replace")
    assert not db.exists()


def test_log_help_is_profile_optional_and_legacy_help_remains_available(tmp_path: Path) -> None:
    module = subprocess.run(
        [sys.executable, "-m", "incedental", "log", "--help"],
        capture_output=True,
        check=False,
        text=True,
        timeout=30,
        env=_environment(),
    )
    assert module.returncode == 0
    assert "--input" in module.stdout and "--db" in module.stdout
    assert module.stderr == ""

    legacy = subprocess.run(
        [sys.executable, "-m", "incedental", "--config", str(tmp_path), "parse", "--help"],
        capture_output=True,
        check=False,
        text=True,
        timeout=30,
        env=_environment(),
    )
    assert legacy.returncode == 0
    assert "usage:" in legacy.stdout
    assert legacy.stderr == ""


def _git(repo: Path, *arguments: str) -> str:
    executable = shutil.which("git")
    assert executable is not None
    result = subprocess.run(
        [executable, "-C", str(repo), *arguments],
        capture_output=True,
        check=False,
        text=True,
        timeout=30,
        env={
            **os.environ,
            "GIT_CONFIG_GLOBAL": os.devnull,
            "GIT_CONFIG_SYSTEM": os.devnull,
        },
    )
    assert result.returncode == 0, result.stderr
    return result.stdout.strip()


def _create_git_repo(path: Path) -> tuple[Path, str]:
    path.mkdir(mode=0o700)
    _git(path, "init", "-b", "main")
    _git(path, "config", "user.name", "Intake Test")
    _git(path, "config", "user.email", "intake@example.invalid")
    source = path / "source.txt"
    source.write_text("first\n", encoding="utf-8")
    _git(path, "add", "source.txt")
    _git(path, "commit", "--no-gpg-sign", "-m", "first")
    _git(path, "remote", "add", "origin", "https://token@github.com/example/project.git")
    return (path, _git(path, "rev-parse", "HEAD"))


def test_derived_provenance_rejection_does_not_create_database(
    tmp_path: Path,
    valid_profile_dict: dict[str, object],
    write_profile: Callable[[object], Path],
) -> None:
    marker = "DERIVED-BLOCKED"
    repo, _ = _create_git_repo(tmp_path / "checkout")
    _git(repo, "remote", "set-url", "origin", f"https://github.com/example/{marker}.git")
    valid_profile_dict["pii_patterns"] = [marker]
    profile = write_profile(valid_profile_dict)
    payload = _payload("derived-provenance")
    payload.pop("project")
    db = tmp_path / "private" / "intake.sqlite3"

    rejected = _run_log(db, payload=payload, cwd=repo, config=profile)

    assert rejected.returncode == 2
    assert _error(rejected) == {
        "code": "screening_rejected",
        "field": "project.repository",
        "rule": "profile:0",
    }
    assert not db.exists()


def test_existing_key_replays_and_conflicts_without_running_git(tmp_path: Path) -> None:
    repo, accepted_revision = _create_git_repo(tmp_path / "checkout")
    payload = _payload("stable-key")
    payload["project"] = {"repository": "example/project"}
    db = tmp_path / "private" / "intake.sqlite3"
    first = _run_log(db, payload=payload, cwd=repo)
    assert first.returncode == 0, first.stderr.decode("utf-8", "replace")

    with sqlite3.connect(db) as connection:
        provenance = connection.execute(
            "SELECT project_name, project_repository, project_revision, "
            "project_name_source, project_repository_source, project_revision_source "
            "FROM observations"
        ).fetchone()
    assert provenance == (
        "project",
        "example/project",
        accepted_revision,
        "git",
        "caller",
        "git",
    )

    (repo / "source.txt").write_text("second\n", encoding="utf-8")
    _git(repo, "add", "source.txt")
    _git(repo, "commit", "--no-gpg-sign", "-m", "second")
    assert _git(repo, "rev-parse", "HEAD") != accepted_revision

    marker = tmp_path / "git-was-run"
    fake_bin = tmp_path / "fake-bin"
    fake_bin.mkdir()
    fake_git = fake_bin / "git"
    fake_git.write_text(
        '#!/bin/sh\n: > "$INTAKE_GIT_MARKER"\nexit 1\n',
        encoding="utf-8",
    )
    fake_git.chmod(0o700)
    replay_environment = {
        "PATH": str(fake_bin),
        "INTAKE_GIT_MARKER": str(marker),
    }

    replay = _run_log(db, payload=payload, cwd=repo, env=replay_environment)
    assert replay.returncode == 0, replay.stderr.decode("utf-8", "replace")
    assert replay.stdout == first.stdout
    assert not marker.exists(), "replay must finish from the preliminary snapshot without Git"

    changed = dict(payload)
    changed["title"] = "Changed evidence"
    conflict = _run_log(db, payload=changed, cwd=repo, env=replay_environment)
    assert conflict.returncode == 2
    assert _error(conflict)["code"] == "submission_key_conflict"
    assert not marker.exists(), "conflicting key must fail before Git discovery"


def test_git_provenance_requires_matching_identity_and_preserves_supplied_revision(
    tmp_path: Path,
) -> None:
    repo, head = _create_git_repo(tmp_path / "checkout")

    mismatch = _payload("mismatch")
    mismatch["project"] = {"name": "different-project"}
    mismatch_db = tmp_path / "mismatch" / "intake.sqlite3"
    mismatch_result = _run_log(mismatch_db, payload=mismatch, cwd=repo)
    assert mismatch_result.returncode == 0
    with sqlite3.connect(mismatch_db) as connection:
        assert connection.execute(
            "SELECT project_name, project_repository, project_revision, "
            "project_name_source FROM observations"
        ).fetchone() == ("different-project", None, None, "caller")

    supplied = _payload("supplied-revision")
    supplied["project"] = {
        "repository": "example/project",
        "revision": "caller-revision",
    }
    supplied_db = tmp_path / "supplied" / "intake.sqlite3"
    supplied_result = _run_log(supplied_db, payload=supplied, cwd=repo)
    assert supplied_result.returncode == 0
    with sqlite3.connect(supplied_db) as connection:
        assert connection.execute(
            "SELECT project_name, project_repository, project_revision, "
            "project_name_source, project_repository_source, project_revision_source "
            "FROM observations"
        ).fetchone() == (
            "project",
            "example/project",
            "caller-revision",
            "git",
            "caller",
            "caller",
        )

    _git(repo, "checkout", "--detach", head)
    detached = _payload("detached")
    detached["project"] = {"repository": "example/project"}
    detached_db = tmp_path / "detached" / "intake.sqlite3"
    detached_result = _run_log(detached_db, payload=detached, cwd=repo)
    assert detached_result.returncode == 0
    with sqlite3.connect(detached_db) as connection:
        assert connection.execute(
            "SELECT project_revision, project_revision_source FROM observations"
        ).fetchone() == (head, "git")


@pytest.mark.parametrize("location", ["missing-remote", "no-checkout"])
def test_git_provenance_stays_unknown_without_verified_remote(
    tmp_path: Path, location: str
) -> None:
    if location == "missing-remote":
        cwd, _ = _create_git_repo(tmp_path / "checkout")
        _git(cwd, "remote", "remove", "origin")
    else:
        cwd = tmp_path / "plain"
        cwd.mkdir()
    payload = _payload(location)
    payload.pop("project")
    db = tmp_path / location / "intake.sqlite3"
    result = _run_log(db, payload=payload, cwd=cwd)
    assert result.returncode == 0
    with sqlite3.connect(db) as connection:
        assert connection.execute(
            "SELECT project_name, project_repository, project_revision FROM observations"
        ).fetchone() == (None, None, None)


def _stalling_git(tmp_path: Path) -> tuple[Path, Path, Path]:
    fake_bin = tmp_path / "stall-bin"
    fake_bin.mkdir()
    started = tmp_path / "git-started"
    release = tmp_path / "git-release"
    fake_git = fake_bin / "git"
    fake_git.write_text(
        f"#!{sys.executable}\n"
        "import os, sys, time\n"
        "from pathlib import Path\n"
        "Path(os.environ['INTAKE_GIT_STARTED']).write_text('started')\n"
        "release = Path(os.environ['INTAKE_GIT_RELEASE'])\n"
        "while not release.exists(): time.sleep(0.01)\n"
        "args = sys.argv[1:]\n"
        "if args[-3:] == ['remote', 'get-url', 'origin']:\n"
        "    print('https://github.com/example/project.git')\n"
        "elif args[-3:] == ['rev-parse', '--verify', 'HEAD']:\n"
        "    print('a' * 40)\n"
        "else:\n"
        "    raise SystemExit(1)\n",
        encoding="utf-8",
    )
    fake_git.chmod(0o700)
    return (fake_bin, started, release)


@pytest.mark.parametrize("race", ["equal", "conflict"])
def test_git_discovery_rechecks_key_without_holding_writer_lock(tmp_path: Path, race: str) -> None:
    db = tmp_path / race / "intake.sqlite3"
    stalled_payload = _payload(f"race-{race}")
    stalled_payload["project"] = {"repository": "example/project"}
    winner_payload = json.loads(json.dumps(stalled_payload))
    if race == "conflict":
        winner_payload["title"] = "Winner changed the caller evidence"
    fake_bin, started, release = _stalling_git(tmp_path)
    environment = _environment(
        {
            "PATH": str(fake_bin),
            "INTAKE_GIT_STARTED": str(started),
            "INTAKE_GIT_RELEASE": str(release),
        }
    )
    command = [sys.executable, "-m", "incedental", "log", "--db", str(db)]
    stalled = subprocess.Popen(
        command,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        cwd=tmp_path,
        env=environment,
    )
    assert stalled.stdin is not None
    stalled.stdin.write(json.dumps(stalled_payload).encode())
    stalled.stdin.close()
    stalled.stdin = None
    deadline = time.monotonic() + 10
    while not started.exists() and time.monotonic() < deadline:
        time.sleep(0.01)
    assert started.exists(), "controlled Git discovery did not start"

    winner = _run_log(db, payload=winner_payload, cwd=tmp_path, env={"PATH": ""})
    assert winner.returncode == 0, winner.stderr.decode("utf-8", "replace")
    release.write_text("release\n", encoding="utf-8")
    stdout, stderr = stalled.communicate(timeout=10)
    if race == "equal":
        assert stalled.returncode == 0, stderr.decode("utf-8", "replace")
        assert stdout == winner.stdout
    else:
        assert stalled.returncode == 2
        assert json.loads(stderr)["code"] == "submission_key_conflict"
        assert stdout == b""

    with sqlite3.connect(db) as connection:
        assert connection.execute("SELECT count(*) FROM observations").fetchone() == (1,)


@pytest.mark.parametrize(
    ("repository", "valid"),
    [
        ("https://[", False),
        ("https://github.com:invalid/example/lib", False),
        ("https://github.com/example/lib.git/", True),
    ],
)
def test_log_reference_parse_and_replay(tmp_path: Path, repository: str, valid: bool) -> None:
    db = tmp_path / "references" / "intake.sqlite3"
    seed = _run_log(db, payload=_payload("original"))
    issue = json.loads(seed.stdout)["issue_id"]
    with sqlite3.connect(db) as connection:
        connection.execute("INSERT INTO issue_links VALUES (?, 'example/lib', 17)", (issue,))
    payload = _payload("reference")
    payload["issue_ref"] = {"repository": repository, "number": 17}
    result = _run_log(db, payload=payload)
    assert result.returncode == 0 and not result.stderr
    receipt = json.loads(result.stdout)
    if valid:
        assert receipt["status"] == "recurrence" and receipt["issue_id"] == issue
    else:
        assert receipt["status"] == "pending"
        assert receipt["pending_reason"] == "unresolved_reference"
        assert "issue_id" not in receipt and "guidance" not in receipt
    replay = _run_log(db, payload=payload)
    assert replay.returncode == 0 and replay.stdout == result.stdout
    with sqlite3.connect(db) as connection:
        assert connection.execute(
            "SELECT observation_id, issue_id, receipt_json FROM observations "
            "WHERE submission_key = 'reference'"
        ).fetchall() == [(receipt["observation_id"], issue if valid else None, result.stdout)]
