"""apply-status --updates file validation: every file-level problem exits 2, collected (D-33)."""

import json
import os
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path

import pytest

RUN_TIMEOUT_SECONDS = 60
FIFO_TIMEOUT_SECONDS = 10
MAX_UPDATES_BYTES = 16 * 1024 * 1024
JSON_NESTING_DEPTH = 200_000
INT_LITERAL_DIGITS = 5001
TRACER_LOG = b"# Incidents\n\n## 2026-01-15 example tool drops a field\n- **Status:** open\n"
VALID_ITEM = '{"anchor": "a", "expected_status_raw": "open", "new_status": "closed"}'

TRAILING_COMMA_PROBLEM = "line 1 column 21: Illegal trailing comma before end of object"
NOT_UTF8_PROBLEM = "byte 0: not valid UTF-8"
NESTING_PROBLEM = "(root): JSON nesting is too deep"
INTEGER_PROBLEM = "(root): integer literal is too long"
ROOT_ARRAY_PROBLEM = "(root): expected a JSON object, got array"
SCHEMA_VERSION_PROBLEM = "schema_version: must be 1"
EXTRA_UNKNOWN_PROBLEM = "extra: unknown key"
UPDATES_MISSING_PROBLEM = "updates: required key is missing"
UPDATES_DUPLICATE_PROBLEM = "updates: duplicate key"
UPDATES_NOT_ARRAY_PROBLEM = "updates: expected an array, got object"
ITEM_NOT_OBJECT_PROBLEM = "updates[0]: expected an object, got number"
ITEM_UNKNOWN_PROBLEM = "updates[0].x: unknown key"
ITEM_MISSING_PROBLEM = "updates[0].expected_status_raw: required key is missing"
ITEM_TYPE_PROBLEM = "updates[0].new_status: expected a string, got number"
LONE_SURROGATE_PROBLEM = "updates[0].new_status: contains a lone surrogate"
NAN_PROBLEM = "(root): NaN is not valid JSON"
ESCAPED_KEY_PROBLEM = "a\\x1b: unknown key"
MISSING_FILE_REASON = "cannot read: No such file or directory"
EMPTY_INPUT_PROBLEM = "line 1 column 1: Expecting value"
OVERSIZED_UPDATES_PROBLEM = f"file is larger than {MAX_UPDATES_BYTES} bytes"


def _default_int_digit_limit_env() -> dict[str, str]:
    env = dict(os.environ)
    env["PYTHONINTMAXSTRDIGITS"] = str(sys.int_info.default_max_str_digits)
    return env


def _write_raw(tmp_path: Path, data: str | bytes) -> Path:
    path = tmp_path / "updates.json"
    if isinstance(data, str):
        path.write_text(data, encoding="utf-8")
    else:
        path.write_bytes(data)
    return path


def _run_apply(
    profile: Path,
    updates: Path,
    env: dict[str, str] | None = None,
    timeout: float = RUN_TIMEOUT_SECONDS,
) -> subprocess.CompletedProcess[str]:
    command = [
        sys.executable,
        "-m",
        "incedental",
        "--config",
        str(profile),
        "apply-status",
        "--updates",
        str(updates),
    ]
    return subprocess.run(
        command, capture_output=True, text=True, check=False, timeout=timeout, env=env
    )


def _assert_problems(
    result: subprocess.CompletedProcess[str], updates: Path, *problems: str
) -> None:
    assert result.returncode == 2
    assert result.stdout == ""
    assert result.stderr == "".join(f"incedental: updates {updates}: {p}\n" for p in problems)
    assert "Traceback" not in result.stderr


def _apply_raw(
    tmp_path: Path,
    profile: Path,
    write_log: Callable[[bytes], Path],
    data: str | bytes,
    env: dict[str, str] | None = None,
) -> tuple[Path, subprocess.CompletedProcess[str]]:
    write_log(TRACER_LOG)
    updates = _write_raw(tmp_path, data)
    return updates, _run_apply(profile, updates, env)


def test_updates_not_json_exits_2(
    tmp_path: Path, valid_profile_path: Path, write_log: Callable[[bytes], Path]
) -> None:
    updates, result = _apply_raw(tmp_path, valid_profile_path, write_log, '{"schema_version": 1,}')
    _assert_problems(result, updates, TRAILING_COMMA_PROBLEM)


def test_updates_not_utf8_exits_2(
    tmp_path: Path, valid_profile_path: Path, write_log: Callable[[bytes], Path]
) -> None:
    updates, result = _apply_raw(tmp_path, valid_profile_path, write_log, b"\xff")
    _assert_problems(result, updates, NOT_UTF8_PROBLEM)


def test_updates_deep_nesting_exits_2(
    tmp_path: Path, valid_profile_path: Path, write_log: Callable[[bytes], Path]
) -> None:
    updates, result = _apply_raw(tmp_path, valid_profile_path, write_log, "[" * JSON_NESTING_DEPTH)
    _assert_problems(result, updates, NESTING_PROBLEM)


def test_updates_huge_integer_exits_2(
    tmp_path: Path, valid_profile_path: Path, write_log: Callable[[bytes], Path]
) -> None:
    text = '{"schema_version": ' + "1" * INT_LITERAL_DIGITS + ', "updates": []}'
    updates, result = _apply_raw(
        tmp_path, valid_profile_path, write_log, text, _default_int_digit_limit_env()
    )
    _assert_problems(result, updates, INTEGER_PROBLEM)


def test_updates_root_not_object_exits_2(
    tmp_path: Path, valid_profile_path: Path, write_log: Callable[[bytes], Path]
) -> None:
    updates, result = _apply_raw(tmp_path, valid_profile_path, write_log, "[]")
    _assert_problems(result, updates, ROOT_ARRAY_PROBLEM)


def test_wrong_schema_version_exits_2(
    tmp_path: Path, valid_profile_path: Path, write_log: Callable[[bytes], Path]
) -> None:
    updates, result = _apply_raw(
        tmp_path, valid_profile_path, write_log, '{"schema_version": 2, "updates": []}'
    )
    _assert_problems(result, updates, SCHEMA_VERSION_PROBLEM)


def test_boolean_schema_version_exits_2(
    tmp_path: Path, valid_profile_path: Path, write_log: Callable[[bytes], Path]
) -> None:
    updates, result = _apply_raw(
        tmp_path, valid_profile_path, write_log, '{"schema_version": true, "updates": []}'
    )
    _assert_problems(result, updates, SCHEMA_VERSION_PROBLEM)


def test_missing_and_unknown_top_level_keys_are_all_reported(
    tmp_path: Path, valid_profile_path: Path, write_log: Callable[[bytes], Path]
) -> None:
    updates, result = _apply_raw(
        tmp_path, valid_profile_path, write_log, '{"schema_version": 1, "extra": 0}'
    )
    _assert_problems(result, updates, EXTRA_UNKNOWN_PROBLEM, UPDATES_MISSING_PROBLEM)


def test_duplicate_top_level_key_exits_2(
    tmp_path: Path, valid_profile_path: Path, write_log: Callable[[bytes], Path]
) -> None:
    text = '{"schema_version": 1, "updates": [], "updates": []}'
    updates, result = _apply_raw(tmp_path, valid_profile_path, write_log, text)
    _assert_problems(result, updates, UPDATES_DUPLICATE_PROBLEM)


def test_updates_not_array_exits_2(
    tmp_path: Path, valid_profile_path: Path, write_log: Callable[[bytes], Path]
) -> None:
    updates, result = _apply_raw(
        tmp_path, valid_profile_path, write_log, '{"schema_version": 1, "updates": {}}'
    )
    _assert_problems(result, updates, UPDATES_NOT_ARRAY_PROBLEM)


def test_update_item_not_object_exits_2(
    tmp_path: Path, valid_profile_path: Path, write_log: Callable[[bytes], Path]
) -> None:
    updates, result = _apply_raw(
        tmp_path, valid_profile_path, write_log, '{"schema_version": 1, "updates": [1]}'
    )
    _assert_problems(result, updates, ITEM_NOT_OBJECT_PROBLEM)


def test_update_item_key_problems_are_all_reported(
    tmp_path: Path, valid_profile_path: Path, write_log: Callable[[bytes], Path]
) -> None:
    text = '{"schema_version": 1, "updates": [{"anchor": "a", "new_status": 5, "x": 1}]}'
    updates, result = _apply_raw(tmp_path, valid_profile_path, write_log, text)
    _assert_problems(result, updates, ITEM_UNKNOWN_PROBLEM, ITEM_MISSING_PROBLEM, ITEM_TYPE_PROBLEM)


def test_lone_surrogate_in_new_status_exits_2_without_traceback(
    tmp_path: Path, valid_profile_path: Path, write_log: Callable[[bytes], Path]
) -> None:
    # The six-character JSON escape for U+D800, so the file itself is valid UTF-8.
    item = VALID_ITEM.replace('"closed"', '"\\ud800"')
    text = '{"schema_version": 1, "updates": [' + item + "]}"
    updates, result = _apply_raw(tmp_path, valid_profile_path, write_log, text)
    _assert_problems(result, updates, LONE_SURROGATE_PROBLEM)


def test_updates_nan_constant_exits_2(
    tmp_path: Path, valid_profile_path: Path, write_log: Callable[[bytes], Path]
) -> None:
    updates, result = _apply_raw(
        tmp_path, valid_profile_path, write_log, '{"schema_version": NaN, "updates": []}'
    )
    _assert_problems(result, updates, NAN_PROBLEM)


def test_control_character_in_key_is_escaped_on_stderr(
    tmp_path: Path, valid_profile_path: Path, write_log: Callable[[bytes], Path]
) -> None:
    text = '{"schema_version": 1, "updates": [], "a\\u001b": 0}'
    updates, result = _apply_raw(tmp_path, valid_profile_path, write_log, text)
    _assert_problems(result, updates, ESCAPED_KEY_PROBLEM)
    assert "\x1b" not in result.stderr


def test_unreadable_updates_file_exits_1(
    tmp_path: Path, valid_profile_path: Path, write_log: Callable[[bytes], Path]
) -> None:
    write_log(TRACER_LOG)
    updates = tmp_path / "absent-updates.json"
    result = _run_apply(valid_profile_path, updates)
    assert result.returncode == 1
    assert result.stdout == ""
    assert result.stderr == f"incedental: updates {updates}: {MISSING_FILE_REASON}\n"


def test_valid_updates_file_with_no_updates_exits_0(
    tmp_path: Path, valid_profile_path: Path, write_log: Callable[[bytes], Path]
) -> None:
    _, result = _apply_raw(
        tmp_path, valid_profile_path, write_log, '{"schema_version": 1, "updates": []}'
    )
    assert result.returncode == 0
    payload = json.loads(result.stdout)
    assert payload["applied_count"] == 0
    assert payload["conflicts"] == []
    assert payload["unified_diff"] == ""


@pytest.mark.skipif(not hasattr(os, "mkfifo"), reason="named pipes need os.mkfifo")
def test_updates_named_pipe_without_writer_does_not_hang(
    tmp_path: Path, valid_profile_path: Path, write_log: Callable[[bytes], Path]
) -> None:
    write_log(TRACER_LOG)
    fifo = tmp_path / "updates.fifo"
    os.mkfifo(fifo)
    try:
        result = _run_apply(valid_profile_path, fifo, timeout=FIFO_TIMEOUT_SECONDS)
    except subprocess.TimeoutExpired:
        pytest.fail(
            f"apply-status blocked on a writerless --updates pipe for {FIFO_TIMEOUT_SECONDS} s"
        )
    _assert_problems(result, fifo, EMPTY_INPUT_PROBLEM)


def test_updates_over_the_size_cap_exits_2(
    tmp_path: Path, valid_profile_path: Path, write_log: Callable[[bytes], Path]
) -> None:
    write_log(TRACER_LOG)
    updates = tmp_path / "updates.json"
    with updates.open("wb") as handle:
        handle.truncate(MAX_UPDATES_BYTES + 1)
    _assert_problems(_run_apply(valid_profile_path, updates), updates, OVERSIZED_UPDATES_PROBLEM)
