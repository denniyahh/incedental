---
phase: 01-project-scaffold-shared-models-profile-config
fixed_at: 2026-12-05T01:14:35Z
review_path: /var/home/denniyahh/Github/incedental/.worktrees/phase-01/.planning/phases/01-project-scaffold-shared-models-profile-config/01-REVIEW.md
iteration: 1
findings_in_scope: 2
fixed: 2
skipped: 0
status: all_fixed
---

# Phase 01: Code Review Fix Report

**Fixed at:** 2026-12-05T01:14:35Z
**Source review:** /var/home/denniyahh/Github/incedental/.worktrees/phase-01/.planning/phases/01-project-scaffold-shared-models-profile-config/01-REVIEW.md
**Iteration:** 1

**Summary:**
- Findings in scope: 2 (fix_scope critical_warning; IN-01 to IN-05 are out of scope and remain in REVIEW.md)
- Fixed: 2
- Skipped: 0

**Where verification ran:** directly in the phase worktree `/var/home/denniyahh/Github/incedental/.worktrees/phase-01` on `feature/phase-01` (the caller pinned work to that worktree, so no nested review-fix worktree was created). After each fix: `ruff check`, `ruff format --check`, `mypy --strict src tests` clean and `pytest -q` 157 passed.

## Fixed Issues

### WR-01: argparse usage errors bypass `_escaped`, so argv can still forge diagnostic lines and send terminal escapes

**Files modified:** `src/incedental/cli.py`, `tests/test_profile_hardening.py`
**Commit:** c67166c
**Applied fix:** Moved `_escaped` above `_Parser` and `_Parser.error` now writes `_escaped(message)`. New real-process test `test_extra_argument_cannot_forge_a_usage_error_line` passes an extra argv token holding a newline, a forged diagnostic line and ESC, and asserts exactly one `incedental: error:` line with the escaped text and no Cc character on any line. The test failed on the pre-fix code with the expected diff (the error line ended at `x`), then passed.

### WR-02: `pii_patterns` that CPython flags as "will change meaning" are now accepted silently

**Files modified:** `src/incedental/config.py`, `tests/test_cli.py`, `tests/test_profile_hardening.py`
**Commit:** 10eafbf
**Status:** fixed: requires human verification
**Applied fix:** `_regex_problem` again promotes FutureWarning to `does not compile (ambiguous syntax)`, and calls `re.purge()` inside the warning context before compiling so a cached compile cannot skip the warning. This reverses the acceptance introduced by c6f1988 (quick task 261204-row) and restores the 01-08 plan's exit-2 behaviour while keeping the verdict cache-independent. Tests: the two real-process `[[a]` tests in `tests/test_cli.py` are restored to expect exit 2 with one problem line (default warnings and PYTHONWARNINGS=error); `test_pattern_verdict_ignores_regex_cache` now expects the ambiguous-syntax problem on all three verdicts. Negative control: with the `re.purge()` line removed, the cache test fails (first verdict rejects, later ones accept); with it, all pass. Human check needed because this is a behaviour reversal: a profile holding `[[a]`-style patterns that loaded after c6f1988 now exits 2. `re.purge()` clears the process-wide re cache once per pattern at profile load.

---

_Fixed: 2026-12-05T01:14:35Z_
_Fixer: Claude (gsd-code-fixer)_
_Iteration: 1_


## December 9 follow-up

Six regression cases failed before the fixes and three controls passed. After the fixes, Ruff lint and format checks, strict mypy and all 357 tests passed on Python 3.15.2. The operator-selected generic backstop diagnostic remains the recorded disposition for IN-03.

## Fixed Issues

### WR-05: A failed profile stream opens a descriptor that stays live

**Commit:** `65b3529` ([#12](https://github.com/denniyahh/incedental/issues/12))

The capped reader owns the descriptor through stream creation and closes it on every exit. A forced stream-creation failure checks for EBADF. Real directory and regular-file reads through both entry points left the Linux descriptor set stable.

### WR-04: A surrogate field label cannot match UTF-8 log text

**Commit:** `8f17782` ([#13](https://github.com/denniyahh/incedental/issues/13))

Field labels must encode as UTF-8. An escaped lone surrogate fails with a role-specific diagnostic, and the accented-label control loads.

### IN-01: Bidi and format characters (category Cf) are not escaped

**Commit:** `139f59e` ([#14](https://github.com/denniyahh/incedental/issues/14))

Profile diagnostics escape Unicode format characters. The subprocess test rejects a raw U+202E in an unknown key.

### IN-02: The escaping is ambiguous because the backslash itself is not escaped

**Commit:** `139f59e` ([#14](https://github.com/denniyahh/incedental/issues/14))

Profile validation messages distinguish literal backslashes from escape sequences. The newline and literal backslash-n controls produce different diagnostics.

### IN-04: `issue_template` values starting with `~` are rejected with a message that does not fit them

**Commit:** `139f59e` ([#14](https://github.com/denniyahh/incedental/issues/14))

Leading-tilde template paths retain their rejection and get a dedicated diagnostic. Absolute and escaping paths retain the containment diagnostic.

### IN-05: The missing-profile real-process test asserts only a non-zero exit

**Commit:** `0603108` ([#15](https://github.com/denniyahh/incedental/issues/15))

The missing-profile subprocess test checks exact stderr, empty stdout and exit 1. Changing the exit code to 2 in a scratch copy produced the expected assertion failure.
