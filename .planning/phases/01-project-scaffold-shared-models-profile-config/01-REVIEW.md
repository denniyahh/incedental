---
phase: 01-project-scaffold-shared-models-profile-config
reviewed: 2026-12-05T01:12:17Z
depth: deep
files_reviewed: 4
files_reviewed_list:
  - src/incedental/cli.py
  - src/incedental/config.py
  - tests/test_cli.py
  - tests/test_profile_hardening.py
findings:
  critical: 0
  warning: 2
  info: 5
  total: 7
  necessity: 0
status: issues_found
---

# Phase 01: Code Review Report

**Reviewed:** 2026-12-05T01:12:17Z
**Depth:** deep
**Files Reviewed:** 4
**Status:** issues_found

## Summary

I reviewed the four files changed since `034cfd8` (the quick-task fixes for the phase-1 external review), traced `cli.main` → `load_profile` → the schema and path checkers, and ran probes against the real interpreter. No critical defect was found. The test suite (156 passed), `ruff check`, `ruff format --check` and `mypy` are clean on HEAD.

Each must-trip control below was run, not inferred:
- The regex-cache regression test does catch the old behaviour. The snippet from `tests/test_profile_hardening.py` run against `config.py` from `c6f1988^` returns `[["...(ambiguous syntax)"], [], ["...(ambiguous syntax)"]]`. On HEAD it returns `[[], [], []]`.
- The one-line diagnostic invariant does **not** hold for argparse usage errors (WR-01). A newline plus ESC in an extra argv token reaches stderr raw.
- U+202E (RIGHT-TO-LEFT OVERRIDE) in an unknown key reaches stderr raw (IN-01).

Necessity: the rubric was read. The guards added in this range (`_parse_version` ValueError, `_unusable_in_path`, the `Cs` escape, the validation backstop) each guard either data that crosses the profile trust boundary or a state shown to be reachable, so no necessity finding is made.

## Narrative Findings (AI reviewer)

## Warnings

### WR-01: argparse usage errors bypass `_escaped`, so argv can still forge diagnostic lines and send terminal escapes

**File:** `src/incedental/cli.py:30-32`
**Issue:** `_report_profile_failure` escapes control characters, but `_Parser.error` writes argparse's `message` as it is. argparse quotes unrecognized arguments with plain `%s`. This probe:

```
main(["--config", p, "parse", "x\nincedental: profile /etc/passwd: forged\x1b[31m"])
```

writes `incedental: error: unrecognized arguments: x` on one line, then a second, forged line `incedental: profile /etc/passwd: forged` followed by a raw ESC `[31m`, and exits 1 (seen with `od -c`). The "invalid choice" path happens to use `repr` and is safe; "unrecognized arguments" is not. If an agent or a script builds argv from log content, it gets the line forgery that commit `accd8ad` set out to prevent.
**Fix:**
```python
def error(self, message: str) -> NoReturn:
    self.print_usage(sys.stderr)
    self.exit(ExitCode.RUNTIME, f"incedental: error: {_escaped(message)}\n")
```
(Move `_escaped` above `_Parser`, or into a small module both use.) Add a real-process test that sends an extra argv token containing `\n` and `\x1b` and asserts exactly one `incedental: error:` line with no Cc character.

### WR-02: `pii_patterns` that CPython flags as "will change meaning" are now accepted silently, so the PII gate's behaviour depends on the interpreter version

**File:** `src/incedental/config.py:199-214`
**Issue:** `_regex_problem` now ignores the FutureWarning, so `"[[a]"` loads as valid with no diagnostic. CPython emits that warning exactly because a future release will parse the pattern differently (as a nested set). `pyproject.toml` sets `requires-python = ">=3.15"` with no upper bound. A PII pattern that matches today can therefore stop matching after an interpreter upgrade, and nothing at load time or later says so. That is a silent weakening of the guard `pii-check` relies on. Plan 01-08 rejected suppression for this reason. Commit `c6f1988` reversed that to remove the dependency on the re cache, but cache-independence does not require accepting the pattern. Separately, a later subcommand that recompiles the pattern under `-W error` after the 512-entry re cache has evicted it will raise an uncaught FutureWarning.
**Fix:** Keep the verdict independent of the cache and still flag the pattern: clear the cache before a compile that promotes the warning.
```python
with warnings.catch_warnings(action="error", category=FutureWarning):
    re.purge()  # a cached compile skips the parser and its warning
    try:
        re.compile(pattern)
    except FutureWarning:
        return " (ambiguous syntax)"
    ...
```
If accepting the pattern is the operator's settled decision under D-03, record the upgrade risk next to the D-03 decision instead, and pin an upper bound on `requires-python`.

## Info

### IN-01: Bidi and format characters (category Cf) are not escaped

**File:** `src/incedental/cli.py:24`
**Issue:** `UNSAFE_CHAR_CATEGORIES` covers Cc/Zl/Zp/Cs but not Cf. A key containing U+202E was written to stderr raw (probe key: `typo`, then U+202E, then `yek nwonknu :`), so the rest of the line displays reversed. The line cannot break, but its visible text can be made to differ from its bytes ("Trojan Source" class).
**Fix:** Add `"Cf"` to `UNSAFE_CHAR_CATEGORIES`. This also escapes zero-width characters and BOM, which is acceptable for diagnostics. Add a U+202E case to `test_unknown_key_cannot_forge_a_diagnostic_line`.

### IN-02: The escaping is ambiguous because the backslash itself is not escaped

**File:** `src/incedental/cli.py:45-52`
**Issue:** A key containing a real newline and a key containing the two characters `\` `n` both print as `\n`, so the user cannot tell which key to fix.
**Fix:** Also escape the backslash (for example, treat a backslash character as unsafe), or quote the escaped key with `repr`.

### IN-03: The validation backstop discards the cause, which hides internal bugs

**File:** `src/incedental/config.py:364-368`
**Issue:** Any ValueError, RecursionError or Warning raised during schema or path checks becomes `(root): could not be validated`. The CLI prints only `problems`, so the `from exc` chain is never shown. A future programming error in a checker (a ValueError from a refactor) will look like a bad profile, exit 2, and carry no clue. The one generic line was an operator choice (01-08-PLAN), so this is Info.
**Fix:** Add the exception class name, which quotes no profile content: `f"{ROOT_PATH}: could not be validated ({type(exc).__name__})"`.

### IN-04: `issue_template` values starting with `~` are rejected with a message that does not fit them

**File:** `src/incedental/config.py:280`
**Issue:** `"~draft.yml"` is a relative path inside the checkout, yet it is rejected with "must be a relative path inside local_checkout". Rejecting `~` may be intended (no home expansion for templates), but the message points the user at the wrong cause.
**Fix:** Either reject only values that `expanduser` would change (`~`, `~/...`, `~user/...`), or give the `~` case its own message, such as `issue_template: must not start with ~`.

### IN-05: The missing-profile real-process test asserts only a non-zero exit

**File:** `tests/test_cli.py:95-99`
**Issue:** `assert result.returncode != 0` would also pass on exit 2 or on a crash with a traceback (exit 1). The contract is exit 1 with one `cannot read` line, which the in-process test at line 156 pins but this real-process test does not.
**Fix:** `assert result.returncode == 1` and `assert result.stderr == f"incedental: profile {missing}: cannot read: No such file or directory\n"`.

---

_Reviewed: 2026-12-05T01:12:17Z_
_Reviewer: Claude (gsd-code-reviewer)_
_Depth: deep_
