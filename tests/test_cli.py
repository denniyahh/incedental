"""CLI contract: entry points, subcommand stubs, exit codes and stderr format."""

import builtins
import errno
import hashlib
import io
import json
import os
import socket
import stat
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path
from typing import IO, NoReturn

import pytest

from incedental import cli
from incedental.cli import SUBCOMMANDS, main

STUB_TIMEOUT_SECONDS = 60
FIFO_TIMEOUT_SECONDS = 10
MAX_LOG_BYTES = 64 * 1024 * 1024
TRACER_LOG = b"# Incidents\n\n## 2026-01-15 example tool drops a field\n- **Status:** open\n"
TRACER_ANCHOR = "2026-01-15:6f6e4041"
NON_UTF8_LOG = b"## 2026-01-15 ok\n\xff\n"
NON_UTF8_OFFSET = 17
TRAILING_COMMA_JSON = '{"a":1,}'
ANSI_ESCAPE = "\x1b["
OVERSIZED_INT_DIGITS = 5001
JSON_NESTING_DEPTH = 200_000
REGEX_GROUP_DEPTH = 1000
PATTERN_MARKER = "secretuser"
NUL_BYTE_TILDE_PATH = "~a\x00b/x"
TILDE_EXPAND_PROBLEM = "log_path: cannot expand ~ to a home directory"
VERSION_PART_DIGITS = sys.int_info.default_max_str_digits + 1
VERSION_PROBLEM = "min_version_for_active: must be a numeric version X.Y.Z"
NESTED_SET_PATTERN = "[[a]"
NESTED_SET_PROBLEM = "pii_patterns[0]: does not compile (ambiguous syntax)"
BACKSTOP_SENTINEL = "backstop-probe"
BACKSTOP_PROBLEM = "(root): could not be validated"


def _run(command: list[str], env: dict[str, str] | None = None) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        command,
        capture_output=True,
        text=True,
        check=False,
        timeout=STUB_TIMEOUT_SECONDS,
        env=env,
    )


def _force_color_env() -> dict[str, str]:
    env = {k: v for k, v in os.environ.items() if k not in {"NO_COLOR", "PYTHON_COLORS"}}
    env["FORCE_COLOR"] = "1"
    return env


def _default_int_digit_limit_env() -> dict[str, str]:
    env = dict(os.environ)
    env["PYTHONINTMAXSTRDIGITS"] = str(sys.int_info.default_max_str_digits)
    return env


def _warnings_env(action: str | None) -> dict[str, str]:
    env = {k: v for k, v in os.environ.items() if k != "PYTHONWARNINGS"}
    if action is not None:
        env["PYTHONWARNINGS"] = action
    return env


def _raiser(error: type[Exception]) -> Callable[..., NoReturn]:
    def raise_error(*_args: object) -> NoReturn:
        raise error(BACKSTOP_SENTINEL)

    return raise_error


def _raise_type_error(*_args: object) -> NoReturn:
    raise TypeError(BACKSTOP_SENTINEL)


def _write_text_profile(tmp_path: Path, text: str) -> Path:
    path = tmp_path / "profile.json"
    path.write_text(text, encoding="utf-8")
    return path


def _log_path(profile: dict[str, object]) -> Path:
    value = profile["log_path"]
    assert isinstance(value, str)
    return Path(value)


def _tracer_payload(log_path: Path) -> dict[str, object]:
    return {
        "schema_version": 1,
        "log_path": str(log_path),
        "entry_count": 1,
        "entries": [
            {
                "anchor": TRACER_ANCHOR,
                "date": "2026-01-15",
                "heading": "2026-01-15 example tool drops a field",
                "heading_line": 3,
                "end_line": 4,
                "status_line": 4,
                "status_raw": "open",
                "status_kind": "open",
                "version_raw": None,
                "version_package": None,
                "version_norm": None,
                "fields": {
                    "component": None,
                    "artifact": None,
                    "summary": None,
                    "evidence": None,
                    "recurrence": None,
                },
                "extra_fields": {},
                "inline_urls": [],
                "upstream_refs": [],
            }
        ],
    }


def _assert_tracer_parsed(result: subprocess.CompletedProcess[str], log_path: Path) -> None:
    assert result.returncode == 0
    assert result.stderr == ""
    assert result.stdout.endswith("}\n")
    assert json.loads(result.stdout) == _tracer_payload(log_path)


def test_parse_prints_entry_json_through_module_entrypoint(
    valid_profile_dict: dict[str, object], valid_profile_path: Path
) -> None:
    log_path = _log_path(valid_profile_dict)
    log_path.write_bytes(TRACER_LOG)
    result = _run(
        [sys.executable, "-m", "incedental", "--config", str(valid_profile_path), "parse"]
    )
    _assert_tracer_parsed(result, log_path)


def test_parse_prints_entry_json_through_console_script(
    valid_profile_dict: dict[str, object], valid_profile_path: Path
) -> None:
    log_path = _log_path(valid_profile_dict)
    log_path.write_bytes(TRACER_LOG)
    script = Path(sys.executable).with_name("incedental")
    result = _run([str(script), "--config", str(valid_profile_path), "parse"])
    _assert_tracer_parsed(result, log_path)


def _assert_tracer_clustered(result: subprocess.CompletedProcess[str]) -> None:
    assert result.stderr == ""
    assert result.stdout.endswith("}\n")
    digest = hashlib.sha256(f'["{TRACER_ANCHOR}"]'.encode("ascii")).hexdigest()
    assert json.loads(result.stdout) == {
        "schema_version": 1,
        "total_entries": 1,
        "counts": {"pre_linked": 0, "non_open": 0, "open_unlinked": 1, "clusters": 1},
        "pre_linked": [],
        "clusters": [
            {
                "cluster_id": f"C-{digest}",
                "component_key": None,
                "artifact_key": None,
                "entry_count": 1,
                "entry_anchors": [TRACER_ANCHOR],
                "date_range": ["2026-01-15", "2026-01-15"],
                "newest_version": None,
                "below_min_version": False,
                "priority_hint": None,
                "representative_summary": "example tool drops a field",
                "evidence_snippets": [],
            }
        ],
    }


def test_cluster_emits_singleton_json_from_module(
    write_log: Callable[[bytes], Path], valid_profile_path: Path
) -> None:
    write_log(TRACER_LOG)
    result = _run(
        [sys.executable, "-m", "incedental", "--config", str(valid_profile_path), "cluster"]
    )
    assert result.returncode == 0, "cluster module entry point must exit 0"
    _assert_tracer_clustered(result)


def test_cluster_emits_singleton_json_from_console(
    write_log: Callable[[bytes], Path], valid_profile_path: Path
) -> None:
    write_log(TRACER_LOG)
    script = Path(sys.executable).with_name("incedental")
    result = _run([str(script), "--config", str(valid_profile_path), "cluster"])
    assert result.returncode == 0
    _assert_tracer_clustered(result)


def test_cluster_partitions_entries_by_parsed_reference_then_status(
    write_log: Callable[[bytes], Path],
    valid_profile_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    write_log(
        b"## 2026-01-04 unlinked open\n- **Status:** open\n"
        b"## 2026-01-02 closed linked\n- **Status:** closed (example-org/example-repo#27)\n"
        b"## 2026-01-01 open linked\n- **Status:** open\n"
        b"- **Evidence:** https://github.com/example-org/example-repo/issues/12 "
        b"and example-org/example-repo#12\n"
        b"## 2026-01-03 foreign link\n- **Status:** open\n"
        b"- **Evidence:** https://github.com/example-org/other/issues/12 and example-org/other#12\n"
        b"## 2026-01-05 triaged local\n- **Status:** triaged\n"
        b"## 2026-01-06 missing status\n"
    )
    assert main(["--config", str(valid_profile_path), "cluster"]) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["pre_linked"] == [
        {"anchor": "2026-01-01:6a22034b", "status_kind": "open", "upstream_refs": [12]},
        {"anchor": "2026-01-02:c2e157c3", "status_kind": "closed", "upstream_refs": [27]},
    ]
    assert [group["entry_anchors"] for group in result["clusters"]] == [
        ["2026-01-03:c18f8d2f"],
        ["2026-01-04:b94e2634"],
    ]
    counts = result["counts"]
    assert counts == {"pre_linked": 2, "non_open": 2, "open_unlinked": 2, "clusters": 2}
    assert (
        result["total_entries"]
        == counts["pre_linked"] + counts["non_open"] + counts["open_unlinked"]
        == 6
    )
    assert counts["pre_linked"] == len(result["pre_linked"])
    assert counts["clusters"] == len(result["clusters"])
    assert counts["open_unlinked"] == sum(group["entry_count"] for group in result["clusters"])


def test_cluster_output_repeats_across_hash_seeds(
    write_log: Callable[[bytes], Path], valid_profile_path: Path
) -> None:
    write_log(
        b"## 2026-01-04 unrelated path\n- **Status:** open\n"
        b"## 2026-01-03 linked\n- **Status:** closed (example-org/example-repo#17)\n"
        b"## 2026-01-02 cursor rollback drops checkpoint\n- **Status:** open\n"
        b"- **Produced by:** Writer\n- **Artifact:** /sample/.worktrees/feature/src/runner.py\n"
        b"- **Evidence:** Second sample\n"
        b"## 2026-01-01 cursor rollback drops checkpoint\n- **Status:** open\n"
        b"- **Produced by:** Writer\n- **Artifact:** src/runner.py\n"
        b"- **Evidence:** First sample\n"
    )
    command = [sys.executable, "-m", "incedental", "--config", str(valid_profile_path), "cluster"]
    first, second = (
        subprocess.run(
            command,
            capture_output=True,
            check=False,
            timeout=STUB_TIMEOUT_SECONDS,
            env={**os.environ, "PYTHONHASHSEED": seed},
        )
        for seed in ("1", "2")
    )
    assert first.returncode == second.returncode == 0
    assert first.stderr == second.stderr == b""
    assert first.stdout == second.stdout
    result = json.loads(first.stdout)
    assert result["counts"] == {"open_unlinked": 3, "clusters": 2, "pre_linked": 1, "non_open": 0}
    assert [group["entry_count"] for group in result["clusters"]] == [2, 1]
    assert result["clusters"][0]["evidence_snippets"] == ["First sample", "Second sample"]


def test_cluster_version_threshold_from_profile(
    valid_profile_dict: dict[str, object],
    write_profile: Callable[[object], Path],
    write_log: Callable[[bytes], Path],
) -> None:
    log = (
        b"## 2026-01-01 cursor rollback drops checkpoint\n- **Status:** open\n"
        b"- **Produced by:** Writer\n- **Artifact:** src/runner.py\n- **Version:** 1.23.0\n"
        b"## 2026-01-02 cursor rollback drops checkpoint on restart\n- **Status:** open\n"
        b"- **Produced by:** Writer\n- **Artifact:** src/runner.py\n- **Version:** 1.9.0\n"
        b"## 2026-01-03 unrelated path\n- **Status:** open\n"
    )
    log_path = write_log(log)
    profile_path = write_profile(valid_profile_dict)
    command = [sys.executable, "-m", "incedental", "--config", str(profile_path), "cluster"]
    configured = _run(command)
    assert configured.returncode == 0, configured.stderr
    configured_groups = json.loads(configured.stdout)["clusters"]
    assert [group["entry_count"] for group in configured_groups] == [2, 1]
    first = configured_groups[0]
    assert first["newest_version"] == "1.9.0"
    assert first["priority_hint"] == "check-fixed-on-base-first", (
        "newest 1.9.0 must trigger fixed-on-base priority"
    )
    assert first["below_min_version"] is True

    del valid_profile_dict["min_version_for_active"]
    write_profile(valid_profile_dict)
    omitted = _run(command)
    assert omitted.returncode == 0, omitted.stderr
    omitted_groups = json.loads(omitted.stdout)["clusters"]
    assert omitted_groups[0]["newest_version"] == "1.9.0"
    assert omitted_groups[0]["below_min_version"] is False
    assert omitted_groups[0]["priority_hint"] is None
    for field in ("entry_anchors", "cluster_id"):
        assert json.dumps([group[field] for group in configured_groups]) == json.dumps(
            [group[field] for group in omitted_groups]
        )
    assert log_path.read_bytes() == log


def test_cluster_version_equal_threshold(
    write_log: Callable[[bytes], Path], valid_profile_path: Path
) -> None:
    write_log(TRACER_LOG + b"- **Version:** 1.22.0\n")
    result = _run(
        [sys.executable, "-m", "incedental", "--config", str(valid_profile_path), "cluster"]
    )
    assert result.returncode == 0, result.stderr
    (group,) = json.loads(result.stdout)["clusters"]
    assert group["newest_version"] == "1.22.0"
    assert group["below_min_version"] is False
    assert group["priority_hint"] is None


def test_cluster_emits_zero_result_for_empty_log(
    write_log: Callable[[bytes], Path],
    valid_profile_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    write_log(b"")
    assert main(["--config", str(valid_profile_path), "cluster"]) == 0
    captured = capsys.readouterr()
    assert captured.err == ""
    assert json.loads(captured.out) == {
        "schema_version": 1,
        "total_entries": 0,
        "counts": {"pre_linked": 0, "non_open": 0, "open_unlinked": 0, "clusters": 0},
        "pre_linked": [],
        "clusters": [],
    }


@pytest.mark.parametrize(
    ("case", "exit_code", "message"),
    [
        ("missing", 1, "cannot read: No such file or directory"),
        ("directory", 1, "cannot read: Is a directory"),
        ("non-utf8", 2, f"byte {NON_UTF8_OFFSET}: not valid UTF-8"),
        ("over-cap", 2, f"file is larger than {len(TRACER_LOG)} bytes"),
    ],
)
def test_cluster_log_errors_match_parse(
    case: str,
    exit_code: int,
    message: str,
    valid_profile_dict: dict[str, object],
    write_profile: Callable[[object], Path],
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    log_path = tmp_path / "log-\x1b[31m.md"
    valid_profile_dict["log_path"] = str(log_path)
    argv = ["--config", str(write_profile(valid_profile_dict))]
    if case == "directory":
        log_path.mkdir()
    elif case == "non-utf8":
        log_path.write_bytes(NON_UTF8_LOG)
    elif case == "over-cap":
        monkeypatch.setattr(cli, "MAX_LOG_BYTES", len(TRACER_LOG))
        log_path.write_bytes(TRACER_LOG + b"\n")

    assert main([*argv, "parse"]) == exit_code
    parsed = capsys.readouterr()
    assert parsed.out == ""
    assert parsed.err == f"incedental: log {tmp_path}/log-\\x1b[31m.md: {message}\n"
    assert main([*argv, "cluster"]) == exit_code
    assert capsys.readouterr() == parsed


def test_cluster_accepts_log_at_cap(
    write_log: Callable[[bytes], Path],
    valid_profile_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    write_log(TRACER_LOG)
    monkeypatch.setattr(cli, "MAX_LOG_BYTES", len(TRACER_LOG))
    assert main(["--config", str(valid_profile_path), "cluster"]) == 0
    assert json.loads(capsys.readouterr().out)["total_entries"] == 1


def test_cluster_reads_locally_and_preserves_log(
    write_log: Callable[[bytes], Path], valid_profile_path: Path, tmp_path: Path
) -> None:
    evidence = "field\x1b[31m followed by\u2028separator"
    data = TRACER_LOG + f"- **Evidence:** {evidence}\n".encode()
    log_path = write_log(data)
    before = log_path.stat()
    assert not (tmp_path / "checkout").exists()
    result = _run(
        [sys.executable, "-m", "incedental", "--config", str(valid_profile_path), "cluster"]
    )
    after = log_path.stat()
    assert result.returncode == 0
    assert result.stderr == ""
    assert "\\u001b" in result.stdout
    assert "\\u2028" in result.stdout
    assert result.stdout.isascii()
    assert json.loads(result.stdout)["clusters"][0]["evidence_snippets"] == [evidence]
    assert log_path.read_bytes() == data
    assert after.st_mode == before.st_mode
    assert after.st_ino == before.st_ino
    assert after.st_size == before.st_size
    assert after.st_mtime_ns == before.st_mtime_ns
    with log_path.open("ab") as handle:
        handle.write(b"\n")
    assert log_path.read_bytes() != data


@pytest.mark.parametrize("probe_builtin", [False, True], ids=["configured-inputs", "builtin-open"])
def test_cluster_opens_only_configured_inputs_and_starts_no_external_work(
    write_log: Callable[[bytes], Path],
    valid_profile_path: Path,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    probe_builtin: bool,
) -> None:
    scratch = tmp_path / "artifact.txt"
    scratch.write_bytes(b"synthetic artifact")
    data = TRACER_LOG + f"- **Artifact:** {scratch}\n".encode()
    log_path = write_log(data)
    allowed = {valid_profile_path, log_path}
    opened: set[Path] = set()
    descriptors: set[int] = set()
    low_open, buffered_open = os.open, io.open

    def guard_os_open(path: Path, flags: int, *args: object, **kwargs: object) -> int:
        if path not in allowed:
            raise AssertionError("os.open blocked unconfigured path")
        if flags not in (os.O_RDONLY, os.O_RDONLY | getattr(os, "O_NONBLOCK", 0)):
            raise AssertionError("os.open blocked write")
        assert not args and not kwargs
        descriptor = low_open(path, flags)
        descriptors.add(descriptor)
        opened.add(path)
        return descriptor

    def guard_file_open(
        file: Path | int,
        mode: str = "r",
        buffering: int = -1,
        encoding: str | None = None,
        errors: str | None = None,
        newline: str | None = None,
        closefd: bool = True,
    ) -> IO[str] | IO[bytes]:
        if mode not in {"r", "rb"}:
            raise AssertionError("file open blocked write")
        if file not in allowed and file not in descriptors:
            raise AssertionError("file open blocked unconfigured path")
        if mode == "rb":
            return buffered_open(file, "rb", buffering, closefd=closefd)
        return buffered_open(file, "r", buffering, encoding, errors, newline, closefd)

    def guard_subprocess(*args: object, **kwargs: object) -> NoReturn:
        raise AssertionError("subprocess blocked launch")

    def guard_socket(*args: object, **kwargs: object) -> NoReturn:
        raise AssertionError("socket blocked creation")

    with monkeypatch.context() as guards:
        guards.setattr(os, "open", guard_os_open)
        guards.setattr(io, "open", guard_file_open)
        guards.setattr(builtins, "open", guard_file_open)
        guards.setattr(subprocess, "Popen", guard_subprocess)
        guards.setattr(socket, "socket", guard_socket)
        if probe_builtin:
            guarded_builtin_open = builtins.open
            with (
                pytest.raises(AssertionError, match=r"^file open blocked unconfigured path$"),
                guarded_builtin_open(scratch, "rb"),
            ):
                pass
            return
        assert main(["--config", str(valid_profile_path), "cluster"]) == 0
        assert opened == allowed
        with pytest.raises(AssertionError, match=r"^file open blocked write$"), log_path.open("a"):
            pass
        guarded_io_open = io.open
        with (
            pytest.raises(AssertionError, match=r"^file open blocked unconfigured path$"),
            guarded_io_open(scratch),
        ):
            pass
        with pytest.raises(AssertionError, match=r"^os\.open blocked unconfigured path$"):
            os.close(os.open(scratch, os.O_RDONLY))
        with pytest.raises(AssertionError, match=r"^os\.open blocked write$"):
            os.close(os.open(log_path, os.O_WRONLY))
        with pytest.raises(AssertionError, match=r"^subprocess blocked launch$"):
            _run([sys.executable, "--version"])
        with pytest.raises(AssertionError, match=r"^socket blocked creation$"):
            socket.socket().close()

    captured = capsys.readouterr()
    assert captured.err == ""
    assert json.loads(captured.out)["total_entries"] == 1
    assert log_path.read_bytes() == data


def test_parse_missing_log_exits_1(
    valid_profile_dict: dict[str, object],
    valid_profile_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    log_path = _log_path(valid_profile_dict)
    assert main(["--config", str(valid_profile_path), "parse"]) == 1
    captured = capsys.readouterr()
    assert captured.err == f"incedental: log {log_path}: cannot read: No such file or directory\n"
    assert captured.out == ""


def test_parse_directory_log_exits_1(
    valid_profile_dict: dict[str, object],
    write_profile: Callable[[object], Path],
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    log_dir = tmp_path / "log-dir"
    log_dir.mkdir()
    valid_profile_dict["log_path"] = str(log_dir)
    path = write_profile(valid_profile_dict)
    assert main(["--config", str(path), "parse"]) == 1
    captured = capsys.readouterr()
    assert captured.err.startswith("incedental: log ")
    assert captured.err.endswith(": cannot read: Is a directory\n")
    assert captured.out == ""


def test_parse_non_utf8_log_exits_2_without_traceback(
    valid_profile_dict: dict[str, object], valid_profile_path: Path
) -> None:
    log_path = _log_path(valid_profile_dict)
    log_path.write_bytes(NON_UTF8_LOG)
    result = _run(
        [sys.executable, "-m", "incedental", "--config", str(valid_profile_path), "parse"]
    )
    assert result.returncode == 2
    assert result.stdout == ""
    assert result.stderr == (
        f"incedental: log {log_path}: byte {NON_UTF8_OFFSET}: not valid UTF-8\n"
    )
    assert "Traceback" not in result.stderr


def test_missing_profile_exits_1_in_real_process(tmp_path: Path) -> None:
    missing = tmp_path / "absent.json"
    result = _run([sys.executable, "-m", "incedental", "--config", str(missing), "cluster"])
    assert result.returncode == 1
    assert result.stdout == ""
    assert (
        result.stderr
        == f"incedental: profile {missing}: cannot read: {os.strerror(errno.ENOENT)}\n"
    )


def test_render_template_from_main_and_module(
    valid_profile_dict: dict[str, object],
    write_profile: Callable[[object], Path],
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    checkout = tmp_path / "checkout"
    source = ".github/ISSUE_TEMPLATE/bug_report.yml"
    template = checkout / source
    template.parent.mkdir(parents=True)
    template.write_text(
        "name: Bug report\nlabels: [bug]\nbody:\n"
        "  - type: input\n    id: version\n    attributes:\n"
        "      label: Version\n      placeholder: e.g. 1.2.3\n"
        "    validations:\n      required: true\n",
        encoding="utf-8",
    )
    profile = write_profile(valid_profile_dict)
    args = ["--config", str(profile), "render-template"]
    module = _run([sys.executable, "-m", "incedental", *args])
    assert module.returncode == 0, module.stderr
    assert main(args) == 0
    captured = capsys.readouterr()
    expected = {
        "schema_version": 1,
        "template_source": source,
        "fallback_used": False,
        "fallback_reason": None,
        "default_labels": ["bug"],
        "sections": [
            {
                "id": "version",
                "type": "input",
                "label": "Version",
                "required": True,
                "options": [],
                "required_options": [],
                "placeholder": "e.g. 1.2.3",
            },
        ],
        "markdown_scaffold": "### Version\n\n<!-- required -->\n",
    }
    assert module.stdout == captured.out == json.dumps(expected) + "\n"
    assert module.stderr == captured.err == ""


def test_render_template_help_does_not_read_profile(tmp_path: Path) -> None:
    result = _run(
        [sys.executable, "-m", "incedental", "--config", str(tmp_path), "render-template", "--help"]
    )
    assert result.returncode == 0
    assert "usage:" in result.stdout
    assert result.stderr == ""


def test_pii_check_home_path_hit_from_module(valid_profile_path: Path, tmp_path: Path) -> None:
    payload = b"issue: /var/home/private-user/project"
    draft = tmp_path / "draft.md"
    draft.write_bytes(payload)
    result = _run(
        [
            sys.executable,
            "-m",
            "incedental",
            "--config",
            str(valid_profile_path),
            "pii-check",
            str(draft),
        ]
    )
    assert result.returncode == 2, result.stderr
    assert json.loads(result.stdout) == {
        "schema_version": 1,
        "target": f"sha256:{hashlib.sha256(payload).hexdigest()}",
        "passed": False,
        "finding_count": 1,
        "findings": [
            {
                "rule_id": "builtin:unix-home",
                "pattern_source": "builtin",
                "location": "text",
                "line": 1,
                "col": 8,
                "redacted_snippet": "<REDACTED>",
            },
        ],
    }
    assert "private-user" not in result.stdout + result.stderr
    assert str(draft) not in result.stdout + result.stderr
    assert result.stderr == ""


def test_render_template_reports_configured_fallback(
    valid_profile_path: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (tmp_path / "checkout").mkdir()
    assert main(["--config", str(valid_profile_path), "render-template"]) == 0
    result = capsys.readouterr()
    assert json.loads(result.out)["fallback_reason"] == "missing"
    assert result.err == "incedental: template: using standard scaffold (missing)\n"


@pytest.mark.parametrize("payload", [b"~/project", b"/var/home/<REDACTED>/project", b""])
def test_pii_check_clean_draft_from_console(
    valid_profile_path: Path, tmp_path: Path, payload: bytes
) -> None:
    draft = tmp_path / "draft.md"
    draft.write_bytes(payload)
    console = Path(sys.executable).with_name("incedental")
    result = _run([str(console), "--config", str(valid_profile_path), "pii-check", str(draft)])
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout)["passed"] is True
    assert result.stderr == ""


@pytest.mark.parametrize("directory", [False, True])
def test_pii_check_cannot_read_path(
    valid_profile_path: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str], directory: bool
) -> None:
    target = tmp_path / "private-target"
    if directory:
        target.mkdir()
    assert main(["--config", str(valid_profile_path), "pii-check", str(target)]) == 1
    result = capsys.readouterr()
    assert result.out == ""
    assert result.err == "incedental: pii-check: cannot read a regular input file\n"


@pytest.mark.parametrize("mode", [stat.S_IFREG, stat.S_IFIFO])
def test_pii_check_validates_opened_descriptor(
    valid_profile_path: Path,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    mode: int,
) -> None:
    target = tmp_path / "draft.md"
    target.write_text("clean draft", encoding="utf-8")
    fstat = os.fstat

    def descriptor_status(descriptor: int) -> os.stat_result:
        return os.stat_result((mode, *fstat(descriptor)[1:]))

    with monkeypatch.context() as patch:
        patch.setattr(os, "fstat", descriptor_status)
        status = main(["--config", str(valid_profile_path), "pii-check", str(target)])

    result = capsys.readouterr()
    if mode == stat.S_IFREG:
        assert status == 0
        assert json.loads(result.out)["passed"] is True
        assert result.err == ""
    else:
        assert status == 1
        assert result.out == ""
        assert result.err == "incedental: pii-check: cannot read a regular input file\n"


def test_pii_check_rejects_non_utf8(
    valid_profile_path: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    target = tmp_path / "draft.md"
    target.write_bytes(b"\xff")
    assert main(["--config", str(valid_profile_path), "pii-check", str(target)]) == 2
    result = capsys.readouterr()
    assert result.out == ""
    assert result.err == "incedental: pii-check: input is not valid UTF-8\n"


def test_pii_check_help_does_not_read_profile(tmp_path: Path) -> None:
    result = _run(
        [sys.executable, "-m", "incedental", "--config", str(tmp_path), "pii-check", "--help"]
    )
    assert result.returncode == 0
    assert "FILE" in result.stdout
    assert result.stderr == ""


def test_pii_check_requires_file(valid_profile_path: Path) -> None:
    with pytest.raises(SystemExit) as error:
        main(["--config", str(valid_profile_path), "pii-check"])
    assert error.value.code == 1


@pytest.mark.parametrize(
    "name",
    [
        "check-fork-mirrors",
    ],
)
def test_subcommand_stub_runs_after_profile_load(
    name: str, valid_profile_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["--config", str(valid_profile_path), name]) == 1
    captured = capsys.readouterr()
    assert captured.err == f"incedental: {name}: not implemented yet\n"
    assert captured.out == ""


@pytest.mark.parametrize("name", SUBCOMMANDS)
def test_stub_not_reached_when_profile_is_malformed(
    name: str, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    path = _write_text_profile(tmp_path, TRAILING_COMMA_JSON)
    argv = ["--config", str(path), name]
    if name == "apply-status":
        argv += ["--updates", str(tmp_path / "updates.json")]
    if name == "pii-check":
        argv.append(str(tmp_path / "draft.md"))
    if name == "execute":
        argv += ["--plan", str(tmp_path / "plan.json")]
    assert main(argv) == 2
    assert "not implemented yet" not in capsys.readouterr().err


def test_missing_config_exits_1_with_argparse_message(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as exc_info:
        main(["parse"])
    assert exc_info.value.code == 1
    assert "the following arguments are required: --config" in capsys.readouterr().err


def test_missing_subcommand_exits_1(
    valid_profile_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    with pytest.raises(SystemExit) as exc_info:
        main(["--config", str(valid_profile_path)])
    assert exc_info.value.code == 1
    assert "the following arguments are required: command" in capsys.readouterr().err


def test_unknown_subcommand_exits_1(
    valid_profile_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    with pytest.raises(SystemExit) as exc_info:
        main(["--config", str(valid_profile_path), "bogus"])
    assert exc_info.value.code == 1
    assert "invalid choice" in capsys.readouterr().err


def test_missing_profile_file_exits_1(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    path = tmp_path / "absent.json"
    assert main(["--config", str(path), "parse"]) == 1
    captured = capsys.readouterr()
    assert captured.err == f"incedental: profile {path}: cannot read: No such file or directory\n"
    assert captured.out == ""


def test_directory_as_profile_exits_1(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["--config", str(tmp_path), "parse"]) == 1
    assert (
        capsys.readouterr().err == f"incedental: profile {tmp_path}: cannot read: Is a directory\n"
    )


def test_malformed_json_exits_2_with_line_and_column(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    path = _write_text_profile(tmp_path, TRAILING_COMMA_JSON)
    assert main(["--config", str(path), "parse"]) == 2
    expected = (
        f"incedental: profile {path}: line 1 column 7: "
        "Illegal trailing comma before end of object\n"
    )
    assert capsys.readouterr().err == expected


def test_empty_profile_file_exits_2(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    path = _write_text_profile(tmp_path, "")
    assert main(["--config", str(path), "parse"]) == 2
    assert (
        capsys.readouterr().err == f"incedental: profile {path}: line 1 column 1: Expecting value\n"
    )


def test_utf8_bom_profile_exits_2(
    valid_profile_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    text = valid_profile_path.read_text(encoding="utf-8")
    valid_profile_path.write_text("\ufeff" + text, encoding="utf-8")
    assert main(["--config", str(valid_profile_path), "parse"]) == 2
    expected = (
        f"incedental: profile {valid_profile_path}: line 1 column 1: "
        "Unexpected UTF-8 BOM (decode using utf-8-sig)\n"
    )
    assert capsys.readouterr().err == expected


def test_non_utf8_profile_exits_2(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    path = tmp_path / "profile.json"
    path.write_bytes(b"\xff{}")
    assert main(["--config", str(path), "parse"]) == 2
    assert (
        capsys.readouterr().err
        == f"incedental: profile {path}: (root): not valid UTF-8 at byte 0\n"
    )


def test_malformed_profile_exits_2_in_real_process(tmp_path: Path) -> None:
    path = _write_text_profile(tmp_path, TRAILING_COMMA_JSON)
    result = _run([sys.executable, "-m", "incedental", "--config", str(path), "parse"])
    assert result.returncode == 2
    assert result.stdout == ""
    assert "line 1 column 7" in result.stderr


def test_oversized_integer_profile_exits_2_without_traceback(tmp_path: Path) -> None:
    path = _write_text_profile(tmp_path, '{"name": ' + "1" * OVERSIZED_INT_DIGITS + "}")
    result = _run(
        [sys.executable, "-m", "incedental", "--config", str(path), "parse"],
        env=_default_int_digit_limit_env(),
    )
    assert result.returncode == 2
    assert result.stdout == ""
    assert result.stderr == f"incedental: profile {path}: (root): integer literal is too long\n"
    assert "Traceback" not in result.stderr


def test_deeply_nested_profile_exits_2_without_traceback(tmp_path: Path) -> None:
    path = _write_text_profile(tmp_path, "[" * JSON_NESTING_DEPTH + "]" * JSON_NESTING_DEPTH)
    result = _run([sys.executable, "-m", "incedental", "--config", str(path), "parse"])
    assert result.returncode == 2
    assert result.stdout == ""
    assert result.stderr == f"incedental: profile {path}: (root): JSON nesting is too deep\n"
    assert "Traceback" not in result.stderr


def test_deeply_nested_pattern_exits_2_without_traceback(
    valid_profile_dict: dict[str, object], write_profile: Callable[[object], Path]
) -> None:
    valid_profile_dict["pii_patterns"] = [
        PATTERN_MARKER + "(" * REGEX_GROUP_DEPTH + ")" * REGEX_GROUP_DEPTH
    ]
    path = write_profile(valid_profile_dict)
    result = _run([sys.executable, "-m", "incedental", "--config", str(path), "parse"])
    assert result.returncode == 2
    assert result.stdout == ""
    assert result.stderr == f"incedental: profile {path}: pii_patterns[0]: does not compile\n"
    assert "Traceback" not in result.stderr
    assert PATTERN_MARKER not in result.stderr


def test_nul_byte_in_tilde_path_exits_2_without_traceback(
    valid_profile_dict: dict[str, object], write_profile: Callable[[object], Path]
) -> None:
    valid_profile_dict["log_path"] = NUL_BYTE_TILDE_PATH
    path = write_profile(valid_profile_dict)
    result = _run([sys.executable, "-m", "incedental", "--config", str(path), "parse"])
    assert result.returncode == 2
    assert result.stdout == ""
    assert result.stderr == f"incedental: profile {path}: {TILDE_EXPAND_PROBLEM}\n"
    assert "Traceback" not in result.stderr


def test_oversized_version_part_exits_2_without_traceback(
    valid_profile_dict: dict[str, object], write_profile: Callable[[object], Path]
) -> None:
    valid_profile_dict["min_version_for_active"] = "1" * VERSION_PART_DIGITS + ".0.0"
    path = write_profile(valid_profile_dict)
    result = _run(
        [sys.executable, "-m", "incedental", "--config", str(path), "parse"],
        env=_default_int_digit_limit_env(),
    )
    assert result.returncode == 2
    assert result.stdout == ""
    assert result.stderr == f"incedental: profile {path}: {VERSION_PROBLEM}\n"
    assert "Traceback" not in result.stderr


def test_nested_set_pattern_exits_2_under_warnings_as_errors(
    valid_profile_dict: dict[str, object], write_profile: Callable[[object], Path]
) -> None:
    valid_profile_dict["pii_patterns"] = [NESTED_SET_PATTERN]
    path = write_profile(valid_profile_dict)
    result = _run(
        [sys.executable, "-m", "incedental", "--config", str(path), "parse"],
        env=_warnings_env("error"),
    )
    assert result.returncode == 2
    assert result.stdout == ""
    assert result.stderr == f"incedental: profile {path}: {NESTED_SET_PROBLEM}\n"
    assert "Traceback" not in result.stderr


def test_nested_set_pattern_exits_2_with_one_line_under_default_warnings(
    valid_profile_dict: dict[str, object], write_profile: Callable[[object], Path]
) -> None:
    valid_profile_dict["pii_patterns"] = [NESTED_SET_PATTERN]
    path = write_profile(valid_profile_dict)
    result = _run(
        [sys.executable, "-m", "incedental", "--config", str(path), "parse"],
        env=_warnings_env(None),
    )
    assert result.returncode == 2
    assert result.stdout == ""
    assert result.stderr == f"incedental: profile {path}: {NESTED_SET_PROBLEM}\n"
    assert "Traceback" not in result.stderr


# In-process: no real input is known to reach the backstop, so the seams are patched.
@pytest.mark.parametrize(
    "target", ["incedental.config._parse_version", "incedental.config._absolute_path"]
)
@pytest.mark.parametrize("error", [ValueError, RecursionError, FutureWarning])
def test_unexpected_error_in_validation_exits_2(
    target: str,
    error: type[Exception],
    valid_profile_dict: dict[str, object],
    write_profile: Callable[[object], Path],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setattr(target, _raiser(error))
    path = write_profile(valid_profile_dict)
    assert main(["--config", str(path), "parse"]) == 2
    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err == f"incedental: profile {path}: {BACKSTOP_PROBLEM}\n"
    assert "Traceback" not in captured.err


def test_unexpected_type_error_in_validation_propagates(
    valid_profile_dict: dict[str, object],
    write_profile: Callable[[object], Path],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("incedental.config._parse_version", _raise_type_error)
    path = write_profile(valid_profile_dict)
    with pytest.raises(TypeError, match=BACKSTOP_SENTINEL):
        main(["--config", str(path), "parse"])


def test_usage_error_has_no_ansi_under_force_color() -> None:
    result = _run([sys.executable, "-m", "incedental", "parse"], env=_force_color_env())
    assert result.returncode == 1
    assert "incedental: error: the following arguments are required: --config" in result.stderr
    assert ANSI_ESCAPE not in result.stderr


def test_force_color_colours_default_argparse_usage() -> None:
    code = "import argparse; argparse.ArgumentParser(prog='x').parse_args(['--bogus'])"
    result = _run([sys.executable, "-c", code], env=_force_color_env())
    assert ANSI_ESCAPE in result.stderr


def test_parse_escapes_unicode_line_separators_in_json(
    valid_profile_dict: dict[str, object],
    valid_profile_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    log_path = _log_path(valid_profile_dict)
    log_path.write_bytes("## 2026-01-15 x\n- **Status:** open\u2028still\n".encode())
    assert main(["--config", str(valid_profile_path), "parse"]) == 0
    out = capsys.readouterr().out
    assert "\u2028" not in out
    assert json.loads(out)["entries"][0]["status_raw"] == "open\u2028still"


@pytest.mark.skipif(not hasattr(os, "mkfifo"), reason="named pipes need os.mkfifo")
def test_log_named_pipe_without_writer_does_not_hang(
    tmp_path: Path, valid_profile_dict: dict[str, object], write_profile: Callable[[object], Path]
) -> None:
    fifo = tmp_path / "incidents.fifo"
    os.mkfifo(fifo)
    profile = write_profile({**valid_profile_dict, "log_path": str(fifo)})
    command = [sys.executable, "-m", "incedental", "--config", str(profile), "parse"]
    try:
        result = subprocess.run(
            command, capture_output=True, text=True, check=False, timeout=FIFO_TIMEOUT_SECONDS
        )
    except subprocess.TimeoutExpired:
        pytest.fail(f"parse blocked on a writerless log pipe for {FIFO_TIMEOUT_SECONDS} s")
    assert result.returncode == 0
    assert json.loads(result.stdout)["entry_count"] == 0


def test_log_over_the_size_cap_exits_2(
    capsys: pytest.CaptureFixture[str], valid_profile_path: Path, write_log: Callable[[bytes], Path]
) -> None:
    log_path = write_log(b"")
    with log_path.open("r+b") as handle:
        handle.truncate(MAX_LOG_BYTES + 1)
    code = main(["--config", str(valid_profile_path), "parse"])
    assert code == 2
    assert capsys.readouterr().err == (
        f"incedental: log {log_path}: file is larger than {MAX_LOG_BYTES} bytes\n"
    )
