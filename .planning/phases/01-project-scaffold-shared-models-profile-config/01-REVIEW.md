---
phase: 01-project-scaffold-shared-models-profile-config
reviewed: 2026-12-04T00:00:00Z
depth: deep
files_reviewed: 2
files_reviewed_list:
  - src/incedental/config.py
  - tests/test_cli.py
findings:
  critical: 1
  warning: 3
  info: 6
  total: 10
  necessity: 0
status: issues_found
---

# Phase 1: Code Review Report (re-review after gap closure 01-07)

**Reviewed:** 2026-12-04
**Depth:** deep
**Files Reviewed:** 2
**Status:** issues_found

## Summary

Scope: the 01-07 diff since `87adc87`. It widens `_absolute_path`'s `except RuntimeError` to `except RuntimeError, ValueError` (PEP 758 form, valid on the 3.15 target) and adds one real-process test. The call chain `cli.main` -> `load_profile` -> `_schema_problems` / `_path_values` was traced. Gates on this checkout: `pytest` 126 passed, `ruff check` and `ruff format --check` clean, `mypy --strict src tests` clean.

**The previous CR-01 is resolved.** In a child process (`python -I -m incedental ... parse`), `log_path: "~a\u0000b/x"` now gives rc=2 and exactly one `log_path: cannot expand ~ to a home directory` line. `local_checkout: "~\ud800/x"` gives rc=2 and the matching one line. A valid profile used as the control reached the stub (rc=1, one line). The previous review's rc=1 traceback on the same NUL input is the negative control. The path value never appears in stderr.

**The same defect class remains on a different input (new CR-01).** Each numeric part of `min_version_for_active` is passed to `int()` without a length bound. A part longer than 4300 digits raises `ValueError` inside `_parse_version`, and that error escapes `load_profile`, so the process exits 1 with a 28-line traceback. Control: 4300 digits loads cleanly, and 4301 crashes. Other probes run in child processes: `a{4294967296}` in `pii_patterns` exits 2. `/a\u0000b` and `/\ud800` as `log_path` load (IN-03). A NUL byte in `issue_template` loads (IN-03). `"[[a]"` exits 1 with 3 stderr lines, and under `PYTHONWARNINGS=error` it exits 1 with a traceback while the valid control stays clean (WR-03, promoted from IN-02).

Note on the plan: 01-07-PLAN's artifact `contains:` and its `rg -c "except \(RuntimeError, ValueError\)"` check expect the parenthesised form. The code uses the unparenthesised PEP 758 form, so that plan check would print nothing. This is a mismatch in the planning artifact, not a code defect.

No necessity findings. The widened clause guards states that were reproduced (NUL and lone-surrogate `~user`).

## Narrative Findings (AI reviewer)

## Critical Issues

### CR-01: An over-long version component in `min_version_for_active` crashes the loader with a traceback (exit 1, not 2)

**File:** `src/incedental/config.py:74,174-184`
**Status:** new
**Issue:** `VERSION_PATTERN` puts no bound on the digit count. `_check_version` -> `_parse_version` runs `int(part)` on each group, and once a group exceeds `sys.get_int_max_str_digits()` (4300 by default) the call raises `ValueError: Exceeds the limit (4300 digits) for integer string conversion`. `load_profile` catches `ValueError` only around `json.loads`, so the exception reaches `cli.main` uncaught. Reproduced in a child process: `"min_version_for_active": "1"*4301 + ".0.0"` gives rc=1 and a 28-line traceback (frames `config.py:327 -> 298 -> 144 -> 183 -> 178`). Control: 4300 digits loads and reaches the stub. This is the D-05/D-14 violation that 01-06 and 01-07 closed for other inputs: an invalid profile must exit 2 with `incedental: profile <path>: <key>: <problem>` lines, not with exit 1, which means "runtime error" to the Phase 6 skill.
**Fix:** Bound the components in the pattern so `int()` never sees an oversized string, and add a real-process test:
```python
VERSION_COMPONENT_MAX_DIGITS = 9
_PART = rf"(0|[1-9][0-9]{{0,{VERSION_COMPONENT_MAX_DIGITS - 1}}})"
VERSION_PATTERN: re.Pattern[str] = re.compile(rf"{_PART}\.{_PART}\.{_PART}")
```
With this bound an over-long component fails the existing `must be a numeric version X.Y.Z` check. Test: `"1"*4301 + ".0.0"` -> rc 2 and stderr exactly `incedental: profile <path>: min_version_for_active: must be a numeric version X.Y.Z\n`. Keep a 9-digit component as the must-pass control.

## Warnings

### WR-01: Profile keys are echoed to stderr unescaped, so they can forge diagnostic lines or inject terminal escapes

**File:** `src/incedental/config.py:136,155-159,277-284` (problem strings), `src/incedental/cli.py:43,46` (writer)
**Status:** open (carried forward; 01-07 did not touch it)
**Issue:** Unknown, duplicate and nested `fields`/`fork_labels` keys and unknown role names are interpolated into problem strings exactly as written, and `cli._report_profile_failure` writes them unchanged. A key containing `\n` can forge a second `incedental: profile ...` line, and `\u001b[` can emit a raw ANSI escape. This breaks the one-problem-per-line contract (D-13/D-14). The `--config` path is written the same way.
**Fix:** Escape untrusted fragments, e.g. `def _show(key: str) -> str: return key if key.isprintable() else ascii(key)`, in every f-string that embeds a profile key and for `config` in `cli.py`. Add a test with a newline in a key that asserts one stderr line per problem.

### WR-02: `base_ref` is not format-checked, so an option-like value reaches later `git` invocations

**File:** `src/incedental/config.py:215`
**Status:** open (carried forward)
**Issue:** `base_ref` only has to be a non-empty string, so `"--upload-pack=touch /tmp/pwn"` loads. SPEC Stage 2 fetches `base_ref` with `git`, where a leading `-` is an option-injection vector.
**Fix:** Add a `_check_ref` that rejects a leading `-`, whitespace or control characters, `..`, `@{`, and a trailing `/` or `.lock`. Separately, use `--end-of-options` on every later `git` call.

### WR-03: A pattern that triggers `FutureWarning` breaks the stderr format, and under `-W error` it crashes the loader

**File:** `src/incedental/config.py:187-197`
**Status:** promoted from IN-02 (new evidence)
**Issue:** `re.compile("[[a]")` emits `FutureWarning: Possible nested set`. With default warnings the profile loads, but stderr carries 3 lines instead of 1 (reproduced). With `PYTHONWARNINGS=error` (or `-W error`), the warning is raised as an exception that `_regex_problem` does not catch (it handles only `re.error`, `OverflowError` and `RecursionError`). The result is rc=1 with a traceback ending `FutureWarning: Possible nested set at position 1`. Control: the valid profile under the same environment exits cleanly at the stub.
**Fix:**
```python
with warnings.catch_warnings():
    warnings.simplefilter("error", FutureWarning)
    try:
        re.compile(pattern)
    except FutureWarning:
        return " (ambiguous syntax)"
    except re.error as exc:
        ...
```
Add a real-process test for `"[[a]"` that asserts exit 2 and a single stderr line.

## Info

### IN-01: `issue_template` containment is lexical only, so a symlink inside the checkout can escape it

**File:** `src/incedental/config.py:242-256`
**Status:** open (carried forward)
**Issue:** D-10 chooses a lexical check, so `Profile.issue_template` can name a symlink inside `local_checkout` whose target is outside it.
**Fix:** Note this in the `Profile` docstring. `render-template` should `resolve()` and repeat the containment check before reading.

### IN-03: NUL bytes and lone surrogates in path values without `~` are accepted

**File:** `src/incedental/config.py:225-256`
**Status:** open (carried forward; scope widened by new probes)
**Issue:** `log_path: "/a\u0000b"`, `log_path: "/\ud800"` and `issue_template: "a\u0000b"` each load (child process, rc=1 at the stub). Every later filesystem call on such a path raises `ValueError` or `UnicodeEncodeError`. The `~user` variants now exit 2, so the error depends on whether the value starts with `~`.
**Fix:** Reject `"\0"` and unencodable values (`os.fsencode` inside `try/except ValueError`) in `_absolute_path` and `_contained_template`, reporting `<key>: is not a valid path`.

### IN-04: `Profile` is a frozen dataclass but `hash()` raises `TypeError`

**File:** `src/incedental/config.py:14-28`
**Status:** open (carried forward)
**Issue:** `frozen=True` generates `__hash__`, but the `MappingProxyType` fields are unhashable.
**Fix:** Document this, or set `__hash__ = None` explicitly, and test whichever you choose.

### IN-05: `Profile` construction is not type-checked; `json.loads` returns `Any`; `"(root)"` literal duplicates `ROOT_PATH`

**File:** `src/incedental/config.py:317,319,331-348`
**Status:** open (carried forward)
**Issue:** `document` is `Any`, so `mypy --strict` cannot check the `Profile(...)` call. Line 317 still hard-codes `"(root)"`, while lines 323 and 326 use `ROOT_PATH`.
**Fix:** Narrow `document` after validation (`cast` plus typed accessors), and use `ROOT_PATH` at line 317.

### IN-06: `except ValueError` around `json.loads` labels every non-`JSONDecodeError` `ValueError` as "integer literal is too long"

**File:** `src/incedental/config.py:324-326`
**Status:** open (carried forward)
**Issue:** The clause is broader than the cause it names, and its comment names `sys.int_info.default_max_str_digits` when the limit that actually applies is `sys.get_int_max_str_digits()`. CR-01 shows the same limit firing outside this `try`.
**Fix:** Correct the comment. Optionally, use `parse_int=_bounded_int` to raise `ProfileError` directly.

### IN-07: The lone-surrogate cause of the new `ValueError` clause has no regression test

**File:** `tests/test_cli.py:234-243`
**Status:** new
**Issue:** The new comment at `config.py:232` names two causes, and the plan's must-haves list both, but only the NUL cause has a test. The surrogate cause (`UnicodeEncodeError`) was checked once by a `python -c` probe at plan time and is not covered by any test. `local_checkout` also has no test, although it shares the same code path.
**Fix:** Add a unit test in `tests/test_config_paths.py`: `_absolute_path("~\ud800/x", "local_checkout", problems)` returns `None` and appends exactly `local_checkout: cannot expand ~ to a home directory`.

---

_Reviewed: 2026-12-04_
_Reviewer: Claude (gsd-code-reviewer)_
_Depth: deep_
