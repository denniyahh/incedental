---
phase: 01-project-scaffold-shared-models-profile-config
reviewed: 2026-12-04T23:33:35Z
depth: deep
files_reviewed: 15
files_reviewed_list:
  - .gitignore
  - .python-version
  - pyproject.toml
  - src/incedental/__init__.py
  - src/incedental/__main__.py
  - src/incedental/cli.py
  - src/incedental/config.py
  - src/incedental/models.py
  - src/incedental/py.typed
  - tests/conftest.py
  - tests/test_cli.py
  - tests/test_config_formats.py
  - tests/test_config_paths.py
  - tests/test_config_schema.py
  - tests/test_packaging.py
findings:
  critical: 2
  warning: 2
  info: 5
  total: 9
  necessity: 0
status: issues_found
---

# Phase 1: Code Review Report

**Reviewed:** 2026-12-04T23:33:35Z
**Depth:** deep
**Files Reviewed:** 15
**Status:** issues_found

## Summary

Scope: the Phase 1 scaffold (packaging, `ExitCode`/`FieldRole` models, the JSON profile loader, the CLI stub dispatcher) and its tests. Baseline on this checkout: `pytest` 122 passed, `mypy` (strict) clean, `ruff check` and `ruff format --check` clean.

The loader's happy path and the listed schema rules behave as specified. The defects are on hostile or unusual input. Two profile inputs crash the loader with a Python traceback and exit 1. D-14 requires every invalid profile to exit 2 with `incedental: profile <path>: ...` lines (CR-01, CR-02). Keys taken from the profile are copied into stderr unescaped, so a key can forge extra diagnostic lines or inject terminal escapes (WR-01). `base_ref` has no format check, so a value that looks like an option reaches later `git` calls (WR-02).

Every finding below was reproduced in a child process (`uv run python -I`). Each probe ran next to a valid profile, which acted as the negative control: that profile reached the stub (`rc=1`, one `not implemented yet` line), while the defective inputs did not.

No necessity findings. Every guard checked defends data crossing the profile-file trust boundary.

## Narrative Findings (AI reviewer)

## Critical Issues

### CR-01: Deeply nested or oversized-integer JSON crashes the loader with a traceback (exit 1, not 2)

**File:** `src/incedental/config.py:316-319`
**Issue:** `load_profile` catches only `json.JSONDecodeError`. `json.loads` also raises other errors on input that is valid JSON but malformed for this loader:
- `ValueError: Exceeds the limit (4300 digits) for integer string conversion` for an integer literal with more than 4300 digits. `JSONDecodeError` is a subclass of `ValueError`, not the other way round, so this error is not caught.
- `RecursionError: Stack overflow ... while decoding a JSON array` for deep nesting, e.g. 200000 levels of `[`.

Both escape `cli.main` because it catches only `ProfileError` and `ProfileReadError`. The process prints a roughly 20-line traceback and exits 1. Reproduced: `bigint: rc=1 stderr_lines=21` and `deepnest: rc=1 stderr_lines=21`. D-14 says an invalid profile exits 2 with `incedental: profile <path>: <problem>` lines. D-05 marks the exit code as a one-way contract that the Phase 6 agent skill branches on. Exit 1 tells that skill "runtime error" for what is really a malformed profile. Realistic triggers are rare (a corrupted or generated file), but the result is still a crash.
**Fix:**
```python
    try:
        document = json.loads(text, object_pairs_hook=_ProfileObject)
    except json.JSONDecodeError as exc:
        raise ProfileError((f"line {exc.lineno} column {exc.colno}: {exc.msg}",)) from exc
    except RecursionError as exc:
        raise ProfileError((f"{ROOT_PATH}: JSON nesting is too deep",)) from exc
    except ValueError as exc:  # int-string-conversion limit
        raise ProfileError((f"{ROOT_PATH}: number literal is too long",)) from exc
```
Add one test per branch that asserts exit 2 and the exact problem line.

### CR-02: A `pii_patterns` entry with about 500 or more nested groups crashes the loader with a traceback

**File:** `src/incedental/config.py:187-197`
**Issue:** `_regex_problem` catches `re.error` and `OverflowError`. It does not catch the `RecursionError` that `re._parser` raises on deeply nested groups. Reproduced with `"secretuser" + "("*N + ")"*N`: for N = 500, 1000 and 5000 the result was `rc=1` and a final line `RecursionError: maximum recursion depth exceeded`, with a traceback up to 3487 lines long. The traceback did not contain the pattern text (checked), so nothing leaks. But this is the field D-03 makes a profile error, and it exits 1 with a traceback rather than 2 with `pii_patterns[i]: does not compile`.
**Fix:**
```python
    except (OverflowError, RecursionError):
        return ""
```
Add a test that uses a nesting depth of about 1000 and asserts `("pii_patterns[0]: does not compile",)`.

## Warnings

### WR-01: Profile keys are echoed to stderr unescaped, so they can forge diagnostic lines or inject terminal escapes

**File:** `src/incedental/config.py:156,277,281,283` (problem strings), `src/incedental/cli.py:43,46` (writer)
**Issue:** Unknown top-level keys, duplicate keys and unknown `fields` role names are interpolated into problem strings exactly as written in the profile. `cli._report_profile_failure` writes them unchanged. JSON allows `\n` and `\u001b` in keys. Reproduced:
- the key `"x\nincedental: profile FAKE: forged"` produced a second stderr line, `incedental: profile FAKE: forged: unknown key`;
- the key `"\x1b[31mred"` emitted a raw ANSI escape;
- the role key `"o\nx"` split one problem across two lines.

This breaks D-13/D-14's one-problem-per-line `<key path>: <problem>` format, which the agent skill will parse. It also lets a profile write arbitrary terminal control sequences. The `--config` path at `cli.py:43,46` is written the same way.
**Fix:** Escape every untrusted fragment before interpolating it. For example, add `def _show(key: str) -> str: return key if key.isprintable() else ascii(key)` and use `_show(key)` in each f-string that embeds a profile key. Apply the same escaping to `config` in `cli.py`. Add a test with a newline in a key that asserts exactly one stderr line per problem.

### WR-02: `base_ref` is not format-checked, so an option-like value reaches later `git` invocations

**File:** `src/incedental/config.py:215`
**Issue:** `base_ref` only has to be a non-empty string. `"--upload-pack=touch /tmp/pwn"` loads without error (reproduced: it reached the stub, `rc=1`). SPEC Stage 2 says to "Fetch `base_ref` in `local_checkout`", so this value will become a `git` argument. A leading `-` there is the classic git option-injection vector. D-08 already format-checks the other values that become command arguments (`upstream_repo`, `fork_repo`), but not this one. Whitespace, newlines and `..` are also accepted. No `git` call exists in Phase 1, so nothing can be exploited yet. This is the layer where the check belongs.
**Fix:** Add a `_check_ref` checker to `"base_ref"` that rejects a leading `-`, whitespace and control characters, `..`, `@{`, and a trailing `/` or `.lock`. These follow the `git check-ref-format` rules, applied lexically. Separately, require `--end-of-options` on every later `git` call.

## Info

### IN-01: `issue_template` containment is lexical only, so a symlink inside the checkout can escape it

**File:** `src/incedental/config.py:241-255`
**Issue:** D-10 deliberately chooses a lexical check with no filesystem access. As a result, `Profile.issue_template` can point at a symlink inside `local_checkout` whose target is outside it. Downstream code may treat the field as proof of containment when it only proves lexical containment.
**Fix:** Note this in the `Profile.issue_template` docstring. `render-template` should run `resolve()` and repeat the `is_relative_to(local_checkout.resolve())` check before it reads the file.

### IN-02: A `FutureWarning` from `re.compile` writes an unformatted line to stderr

**File:** `src/incedental/config.py:190`
**Issue:** The pattern `"[[a]"` loads successfully, but stderr also gets `.../config.py:190: FutureWarning: Possible nested set at position 1` plus a source line. This is outside the `incedental: ...` stderr format. The pattern text is not echoed (checked).
**Fix:** Wrap the compile in `warnings.catch_warnings()` with `simplefilter("error", FutureWarning)` and report the warning as a problem, or ignore it.

### IN-03: A NUL byte in `log_path` or `local_checkout` is accepted

**File:** `src/incedental/config.py:225-238`
**Issue:** `"/x/a\u0000b"` loads (reproduced: it reached the stub). Every later filesystem call on that path will raise `ValueError: embedded null byte`, and that error will not be the `ProfileReadError` or `ProfileError` that callers handle.
**Fix:** In `_absolute_path`, reject values that contain `"\0"`, with a problem such as `{key}: must not contain a NUL byte`.

### IN-04: `Profile` is a frozen dataclass but `hash()` raises `TypeError`

**File:** `src/incedental/config.py:14-27`
**Issue:** `frozen=True` generates `__hash__`, but the `MappingProxyType` fields are unhashable. `hash(profile)` raises `TypeError: unhashable type: 'dict'` (reproduced). Nothing hashes a `Profile` today. A later phase that uses one as a dict key or cache key will fail at runtime.
**Fix:** Document that `Profile` is not hashable, or set `__hash__ = None` in the class body so the class openly declares itself unhashable instead of generating a `__hash__` that always fails. Add a test for whichever you choose.

### IN-05: `Profile` construction is not type-checked; `json.loads` returns `Any`

**File:** `src/incedental/config.py:317,324-341`
**Issue:** `document` is `Any`, so `mypy --strict` cannot check the `Profile(...)` call. If a validator is loosened later, the result is a wrongly typed `Profile` with no static error. A smaller point in the same code: `"(root)"` is a literal at line 315, while `ROOT_PATH` is used elsewhere.
**Fix:** After validation, narrow explicitly, for example with `cast(_ProfileObject, document)` plus typed accessors, or build each value from a typed helper. Use `ROOT_PATH` at line 315.

---

_Reviewed: 2026-12-04T23:33:35Z_
_Reviewer: Claude (gsd-code-reviewer)_
_Depth: deep_
