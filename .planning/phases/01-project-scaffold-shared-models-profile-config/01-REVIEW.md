---
phase: 01-project-scaffold-shared-models-profile-config
reviewed: 2026-12-04T23:58:18Z
depth: deep
files_reviewed: 2
files_reviewed_list:
  - src/incedental/config.py
  - tests/test_cli.py
findings:
  critical: 1
  warning: 2
  info: 6
  total: 9
  necessity: 0
status: issues_found
---

# Phase 1: Code Review Report (re-review after gap closure 01-06)

**Reviewed:** 2026-12-04T23:58:18Z
**Depth:** deep
**Files Reviewed:** 2
**Status:** issues_found

## Summary

Scope: the 01-06 diff since `a92e3a6`, which touches `src/incedental/config.py` and `tests/test_cli.py`. The change maps `RecursionError` and `ValueError` from `json.loads`, and `RecursionError` from `re.compile`, to `ProfileError`. The call chain into `cli.main` / `_report_profile_failure` was also traced. Gates on this checkout: `pytest` 125 passed, `mypy --strict src tests` clean, `ruff check` and `ruff format --check` clean.

**CR-01 and CR-02 from the previous review are resolved.** The three new real-process tests assert exit 2, empty stdout, the exact one-line stderr, and no traceback. The previous review's reproductions of the same inputs (rc=1 with a traceback) serve as the negative control. The pattern text is absent from stderr (CONF-02 holds).

The same class of defect remains on another path. A `~user` path whose user name contains a NUL byte still crashes the loader with a traceback and exits 1 (CR-01 below). Reproduced in a child process (`uv run python -I -m incedental`) next to a valid profile, which acted as the control: the valid profile reached the stub with rc=1 and one line, and the NUL case gave rc=1 with a 20-line traceback ending in `ValueError: embedded null byte`. Other probes exited cleanly: an over-long `~user` gave rc=2, a NUL byte inside a pattern loaded, 300 nested groups loaded, a deep array inside a value gave rc=2, and a 100000-digit float gave rc=2.

Every earlier warning and info item is unchanged by 01-06 and is carried forward as **open**.

No necessity findings. The new except clauses guard states that were reproduced, so none of them is an impossible state.

## Narrative Findings (AI reviewer)

## Critical Issues

### CR-01: A `~user` path containing a NUL byte still crashes the loader with a traceback (exit 1, not 2)

**File:** `src/incedental/config.py:229-234`
**Status:** new
**Issue:** `_absolute_path` calls `Path(value).expanduser()` and catches only `RuntimeError`. For `log_path` or `local_checkout` set to `"~a\u0000b/x"`, `expanduser` calls `pwd.getpwnam("a\0b")`, which raises `ValueError: embedded null byte`. Nothing on the path to `cli.main` catches it. Reproduced: rc=1, 20 stderr lines, last line `ValueError: embedded null byte`. This is the defect class 01-06 set out to close: D-14 requires every invalid profile to exit 2 with `incedental: profile <path>: ...` lines, and D-05 makes exit 1 mean "runtime error" to the Phase 6 skill. The input is a single JSON escape in a path value. (IN-03 below covers the NUL case without `~`, which loads and fails later.)
**Fix:** Reject NUL before expanding, which also closes IN-03:
```python
    if "\0" in value:
        problems.append(f"{key}: must not contain a NUL byte")
        return None
    try:
        expanded = Path(value).expanduser()
    except RuntimeError:
        ...
```
Add a real-process test for `"~a\u0000b/x"` that asserts exit 2 and the exact stderr line, plus one for `"/a\u0000b"`.

## Warnings

### WR-01: Profile keys are echoed to stderr unescaped, so they can forge diagnostic lines or inject terminal escapes

**File:** `src/incedental/config.py:136,155-159,277-283` (problem strings), `src/incedental/cli.py:43,46` (writer)
**Status:** open (carried forward; 01-06 did not touch it)
**Issue:** Unknown top-level keys, duplicate keys, nested `fields`/`fork_labels` keys and unknown role names are interpolated into problem strings exactly as written. `cli._report_profile_failure` writes them unchanged. A key such as `"x\nincedental: profile FAKE: forged"` produces a second, forged stderr line, and `"\u001b[31m"` emits a raw ANSI escape. This breaks the one-problem-per-line format in D-13/D-14 that the agent skill will parse. The `--config` path is written the same way.
**Fix:** Escape every untrusted fragment before interpolating it, e.g. `def _show(key: str) -> str: return key if key.isprintable() else ascii(key)`, and use it in each f-string that embeds a profile key and for `config` in `cli.py`. Add a test with a newline in a key that asserts exactly one stderr line per problem.

### WR-02: `base_ref` is not format-checked, so an option-like value reaches later `git` invocations

**File:** `src/incedental/config.py:215`
**Status:** open (carried forward)
**Issue:** `base_ref` only has to be a non-empty string. `"--upload-pack=touch /tmp/pwn"` loads without error. SPEC Stage 2 fetches `base_ref` with `git`, and a leading `-` is the classic git option-injection vector. D-08 format-checks `upstream_repo` and `fork_repo` but not this value.
**Fix:** Add a `_check_ref` checker that rejects a leading `-`, whitespace and control characters, `..`, `@{`, and a trailing `/` or `.lock`. Separately, require `--end-of-options` on every later `git` call.

## Info

### IN-01: `issue_template` containment is lexical only, so a symlink inside the checkout can escape it

**File:** `src/incedental/config.py:241-255`
**Status:** open (carried forward)
**Issue:** D-10 chooses a lexical check, so `Profile.issue_template` can name a symlink inside `local_checkout` whose target is outside it.
**Fix:** Note this in the `Profile` docstring. `render-template` should `resolve()` and repeat the `is_relative_to(local_checkout.resolve())` check before reading.

### IN-02: A `FutureWarning` from `re.compile` writes an unformatted line to stderr

**File:** `src/incedental/config.py:190`
**Status:** open (carried forward; re-reproduced: `"[[a]"` loads and stderr has 3 lines instead of 1)
**Issue:** The warning line and its source line fall outside the `incedental: ...` stderr format.
**Fix:** Wrap the compile in `warnings.catch_warnings()` with `simplefilter("error", FutureWarning)` and report it as a problem, or suppress it.

### IN-03: A NUL byte in `log_path` or `local_checkout` (without `~`) is accepted

**File:** `src/incedental/config.py:225-238`
**Status:** open (carried forward; the `~`-prefixed variant is now CR-01)
**Issue:** `"/x/a\u0000b"` loads. Every later filesystem call on that path raises `ValueError: embedded null byte`, which callers do not handle.
**Fix:** The same NUL check as in CR-01.

### IN-04: `Profile` is a frozen dataclass but `hash()` raises `TypeError`

**File:** `src/incedental/config.py:14-27`
**Status:** open (carried forward)
**Issue:** `frozen=True` generates `__hash__`, but the `MappingProxyType` fields are unhashable, so `hash(profile)` raises.
**Fix:** Document this, or set `__hash__ = None` explicitly, and add a test for whichever you choose.

### IN-05: `Profile` construction is not type-checked; `json.loads` returns `Any`; `"(root)"` literal duplicates `ROOT_PATH`

**File:** `src/incedental/config.py:316,318,329-347`
**Status:** open (carried forward)
**Issue:** `document` is `Any`, so `mypy --strict` cannot check the `Profile(...)` call. Line 316 still hard-codes `"(root)"`, while the two clauses 01-06 added at lines 322 and 325 use `ROOT_PATH`, so the inconsistency now sits in a single `try` sequence.
**Fix:** Narrow `document` explicitly after validation (`cast` plus typed accessors), and use `ROOT_PATH` at line 316.

### IN-06: `except ValueError` labels every non-`JSONDecodeError` `ValueError` as "integer literal is too long"

**File:** `src/incedental/config.py:323-325`
**Status:** new
**Issue:** The clause is broader than the one cause it names. Today the only reachable trigger is the int-string digit limit (probe: a 100000-digit float decodes to a number and is not caught here). Any future `ValueError` source inside `json.loads` would be misreported, though: a change to `_ProfileObject` or to a `parse_*` hook, for example. The comment also names `sys.int_info.default_max_str_digits`, but the limit that applies is the current one (`sys.get_int_max_str_digits()`, which can be set by `PYTHONINTMAXSTRDIGITS` or `-X int_max_str_digits`). That is why the test has to pin the env var.
**Fix:** Correct the comment so it names `sys.get_int_max_str_digits()`. Optionally, narrow the clause by rejecting oversized numbers in a `parse_int` hook (`parse_int=_bounded_int`) that raises `ProfileError` directly, so that an unrelated `ValueError` still surfaces as a bug.

---

_Reviewed: 2026-12-04T23:58:18Z_
_Reviewer: Claude (gsd-code-reviewer)_
_Depth: deep_
