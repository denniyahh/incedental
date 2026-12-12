---
phase: 01
phase_name: "Project Scaffold, Shared Models & Profile Config"
project: "incedental"
generated: "2026-12-06"
counts:
  decisions: 6
  lessons: 6
  patterns: 5
  surprises: 5
missing_artifacts:
  - "01-UAT.md"
---

# Phase 01 Learnings: Project Scaffold, Shared Models & Profile Config

## Decisions

### Ruff excludes .planning/
Added `extend-exclude = [".planning"]` to `[tool.ruff]` so GSD planning docs stay out of the `ruff format --check .` gate.

**Rationale:** ruff 0.17 formats Python blocks inside Markdown, which rewrote 01-RESEARCH.md and tied the code gate to GSD documents.
**Source:** 01-01-SUMMARY.md

---

### Zero runtime dependencies with an operator-vetted dev lock
`dependencies = []`, uv.lock resolved first and installed only after a blocking-human approval of ruff, mypy, pytest and 10 transitive packages, all from pypi.org.

**Rationale:** Supply-chain control (T-1-SC); the uv.lock SHA-256 was identical before and after `uv sync --locked`.
**Source:** 01-01-SUMMARY.md, 01-SECURITY.md

---

### JSON profiles with collect-all validation
`load_profile` reports every schema problem in one `ProfileError` (root type, duplicate keys, unknown keys, missing keys, then per-key problems), printed one line each with exit 2; the first JSON syntax error alone is reported.

**Rationale:** Keeps `[project.dependencies]` empty and gives the agent skill a parseable stderr contract (D-13, D-14).
**Source:** 01-02-SUMMARY.md, 01-03-SUMMARY.md, STATE.md

---

### pii_patterns compile errors report index and position only
Messages read `pii_patterns[i]: does not compile at position N`; `re.error.msg` is dropped.

**Rationale:** `re.error` messages can quote pattern fragments such as group names. Decided via devflow_ask (option position-only), commit ec7e3b8; supersedes the 01-04-PLAN must_have wording.
**Source:** STATE.md, 01-SECURITY.md (T-1-11)

---

### issue_template containment is lexical at load; symlink check transferred to Phase 4
Load time rejects absolute, `~` and escaping values via normpath and `is_relative_to`; Phase 4 render-template must `resolve(strict=True)` both paths and re-check.

**Rationale:** A load-time check cannot see a symlink inside local_checkout pointing outside (T-1-16).
**Source:** 01-05-SUMMARY.md, 01-SECURITY.md

---

### FutureWarning from re.compile is a pattern problem, cache-independent
`_regex_problem` promotes FutureWarning to `does not compile (ambiguous syntax)` and calls `re.purge()` before compiling, reversing the quick-task acceptance in c6f1988.

**Rationale:** The verdict must not depend on PYTHONWARNINGS or the process-wide re cache, and a silently accepted pattern can change meaning across Python versions. Marked human-verification-required in the fix report.
**Source:** 01-08-SUMMARY.md, 01-REVIEW-FIX.md

---

## Lessons

### A hostile profile input must never escape as a traceback
Oversized ints, deep JSON nesting, 1000 nested regex groups, NUL or surrogate characters in a `~user` path and a 4301-digit version part each escaped `load_profile` as an exit-1 traceback until separately mapped to exit 2.

**Context:** Verification found the first two (01-VERIFICATION gaps); review found the rest; closed by plans 01-06, 01-07 and 01-08.
**Source:** 01-VERIFICATION.md, 01-06-SUMMARY.md, 01-07-SUMMARY.md, 01-08-SUMMARY.md

---

### Planned `except re.error` was too narrow
`re.compile("x{4294967296}")` raises OverflowError, not re.error, and deep nesting raises RecursionError.

**Context:** Found while implementing 01-04 and again in verification.
**Source:** 01-04-SUMMARY.md, 01-06-SUMMARY.md

---

### `Path.expanduser` raises more than RuntimeError
An unknown `~user` raises RuntimeError; a NUL or unencodable character raises ValueError.

**Context:** Both must become a profile problem with exit 2, with the value never echoed.
**Source:** 01-05-SUMMARY.md, 01-07-SUMMARY.md

---

### Diagnostic escaping needs to cover every stderr path
argparse usage errors bypassed `_escaped`, so a newline plus ESC in argv could forge a diagnostic line; fixed in c67166c. Bidi/format characters (Cf) and the unescaped backslash remain open (IN-01, IN-02).

**Context:** The one-line-per-diagnostic contract is what the Phase 6 agent skill parses.
**Source:** 01-REVIEW.md, 01-REVIEW-FIX.md

---

### Plan literals can contradict the formatter
The plan's parenthesised `except (A, B):` fails `ruff format --check` at target py315, which rewrites it to PEP 758 form; the formatter's form was kept.

**Context:** The format gate wins over plan text; the plan's `rg` check had to be replaced by an equivalent.
**Source:** 01-06-SUMMARY.md, 01-07-SUMMARY.md

---

### Review dispositions drift from fixes
01-REVIEW-DISPOSITION.md records 8 of 9 findings as `open`, including CR-01 and CR-02 that plans 01-06/01-08 and 01-VERIFICATION show closed (flagged in the table as not in the current review).

**Context:** The disposition table keeps rows the current review no longer reports; stale rows need hand triage.
**Source:** 01-REVIEW-DISPOSITION.md, 01-VERIFICATION.md

---

## Patterns

### Must-trip test plus must-pass control
Each validation rule gets tests asserting an exact `ProfileError.problems` tuple plus accepting controls; guards are then removed in place to confirm the matching tests fail, and the source restored byte-for-byte.

**When to use:** Any new validation or guard.
**Source:** 01-03-SUMMARY.md, 01-05-SUMMARY.md

---

### Real-process tests for exit-code contracts
Spawn `python -m incedental` with HOME and cwd set on the subprocess only and assert exit code, empty stdout, exact stderr and no traceback.

**When to use:** Anything the agent skill depends on, such as exit codes, stderr lines and colour-free output.
**Source:** 01-02-SUMMARY.md, 01-06-SUMMARY.md

---

### Domain module raises, cli alone prints
config.py raises typed errors (`ProfileError`, `ProfileReadError`); cli.py alone writes stderr and chooses the exit code (1 usage/read, 2 profile invalid).

**When to use:** Every later subcommand module.
**Source:** 01-02-SUMMARY.md

---

### Per-key checker table with composed type and format checks
`_VALUE_CHECKS` plus `_all_of(type, format)`, with format checks skipped for wrong-typed values so one fault yields one problem; `fullmatch` and `[0-9]` for ASCII-only formats.

**When to use:** Extending the profile schema.
**Source:** 01-03-SUMMARY.md, 01-04-SUMMARY.md

---

### Narrow validation backstop
One `except (ValueError, RecursionError, Warning)` around the schema and path checks maps to `(root): could not be validated`; TypeError deliberately propagates and each class is pinned by a mutation-checked test.

**When to use:** Hardening a loader without hiding programmer errors.
**Source:** 01-08-SUMMARY.md, 01-VERIFICATION.md

---

## Surprises

### ruff 0.17 reformats Python inside Markdown
`ruff format .` rewrote a GSD research document.

**Impact:** Forced the `.planning` exclude and showed the code gate can touch planning docs.
**Source:** 01-01-SUMMARY.md

---

### Plan-expected output could not match a correct StrEnum
`print(sorted(FieldRole))` prints enum reprs, not bare strings.

**Impact:** None on code; the check was changed to `sorted(str(r) for r in FieldRole)`.
**Source:** 01-01-SUMMARY.md

---

### Plan 02's profile loader crashed on well-formed but incomplete JSON
`{}` raised KeyError and `[]` raised TypeError before Plans 03-05 added validation.

**Impact:** Anticipated and fixed by plan 03; `{}` now gives six missing-key lines and `[]` a root-type line.
**Source:** 01-02-SUMMARY.md, 01-03-SUMMARY.md

---

### Verification passed 32/34 first, with two exit-1 crash gaps
RecursionError in re.compile and ValueError/RecursionError from json.loads escaped the loader even though the suite was green.

**Impact:** Needed gap-closure plans 01-06 to 01-08 and re-verification to 48/48.
**Source:** 01-VERIFICATION.md

---

### `re.error` messages can leak pattern fragments
Group names and 2-3 characters appear in messages such as `unknown group name 'privatename'`.

**Impact:** Led to the position-only diagnostic decision.
**Source:** 01-04-SUMMARY.md, 01-SECURITY.md
