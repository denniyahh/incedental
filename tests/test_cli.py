"""CLI contract: entry points, subcommand stubs, exit codes and stderr format."""

import errno
import json
import os
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path
from typing import NoReturn

import pytest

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


@pytest.mark.parametrize(
    "name",
    [
        "cluster",
        "render-template",
        "pii-check",
        "check-fork-mirrors",
        "execute",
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
