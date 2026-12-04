---
phase: 01-project-scaffold-shared-models-profile-config
verified: 2026-12-04T23:55:00Z
status: gaps_found
score: 32/34 must-haves verified
covered_files:
  - .planning/phases/01-project-scaffold-shared-models-profile-config/01-01-PLAN.md
  - .planning/phases/01-project-scaffold-shared-models-profile-config/01-01-SUMMARY.md
  - .planning/phases/01-project-scaffold-shared-models-profile-config/01-02-PLAN.md
  - .planning/phases/01-project-scaffold-shared-models-profile-config/01-02-SUMMARY.md
  - .planning/phases/01-project-scaffold-shared-models-profile-config/01-03-PLAN.md
  - .planning/phases/01-project-scaffold-shared-models-profile-config/01-03-SUMMARY.md
  - .planning/phases/01-project-scaffold-shared-models-profile-config/01-04-PLAN.md
  - .planning/phases/01-project-scaffold-shared-models-profile-config/01-04-SUMMARY.md
  - .planning/phases/01-project-scaffold-shared-models-profile-config/01-05-PLAN.md
  - .planning/phases/01-project-scaffold-shared-models-profile-config/01-05-SUMMARY.md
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
  - uv.lock
covered_digest: "v4:sha256:9ebaa8009dd214b7a291c0db94b1df8de539d1307faa0a93cc70c84b82c7a477"
behavior_unverified: 0
overrides_applied: 0
gaps:
  - truth: "A pii_patterns entry that fails re.compile is rejected as a pii_patterns[i] profile problem (01-04 must_have; D-03; CONF-02) — and ROADMAP SC3 'invalid regex in pii_patterns ... clear diagnostic on stderr'"
    status: failed
    reason: "_regex_problem catches re.error and OverflowError only. A pattern with ~1000 nested groups makes re.compile raise RecursionError, which escapes load_profile and cli.main: exit 1 with a 3492-line traceback instead of exit 2 with 'pii_patterns[0]: does not compile'. Pattern text did not leak (checked with a positive control)."
    artifacts:
      - path: "src/incedental/config.py"
        issue: "line 195: `except OverflowError:` omits RecursionError"
    missing:
      - "Catch RecursionError alongside OverflowError in _regex_problem"
      - "Test: nesting depth ~1000 asserts problems == ('pii_patterns[0]: does not compile',) and CLI exit 2"
  - truth: "An invalid profile (malformed JSON or schema errors) exits 2 with `incedental: profile <path>: <problem>` lines (D-14, D-05 one-way exit-code contract) — ROADMAP SC3 'fail fast with a clear diagnostic message on stderr'"
    status: failed
    reason: "load_profile catches only json.JSONDecodeError. A profile with a 5001-digit integer raises ValueError (int-string conversion limit) and 200000-deep nesting raises RecursionError; both escape cli.main: exit 1 with a 19-line traceback. Exit 1 tells the Phase 6 skill 'runtime error' for an invalid profile. Same root cause as the gap above: too-narrow exception set in the loader."
    artifacts:
      - path: "src/incedental/config.py"
        issue: "lines 316-319: json.loads wrapped in `except json.JSONDecodeError` only"
    missing:
      - "Catch RecursionError and ValueError around json.loads and raise ProfileError with one (root) problem line each"
      - "One test per branch asserting exit 2 and the exact problem line"
---

# Phase 1: Project Scaffold, Shared Models & Profile Config Verification Report

**Phase Goal:** Establish the zero-dependency Python 3.15+ `uv` package, shared domain models, and validated JSON profile loader so every downstream module builds on strict types and fail-fast configuration.
**Verified:** 2026-12-04T23:55:00Z
**Status:** gaps_found
**Re-verification:** No — initial verification

## Goal Achievement

Packaging, models, schema, format and path validation all hold and are tested. The loader's fail-fast contract (exit 2, one `incedental: profile ...` line per problem) breaks on three hostile-but-plausible inputs, all from one root cause: `load_profile` and `_regex_problem` catch too narrow a set of exceptions. Reproduced in child processes against a valid profile control (control: exit 1, one `not implemented yet` line; malformed `{` control: exit 2, one line).

### Observable Truths

| # | Truth | Status | Evidence |
|---|-------|--------|----------|
| SC1 | Install/run in uv Python >=3.15, `dependencies = []`, ruff/format/mypy --strict/pytest clean | VERIFIED | `uv sync --locked` 0; ruff 0; format 0; mypy 0 (11 files); pytest 122 passed; Python 3.15.2. Gate controls: planted unused import → ruff 1, planted type error → mypy 1. `incedental --config valid parse` runs via console script |
| SC2 | Load profile via `--config` with all required/optional keys, `~` expanded | VERIFIED | `config.py` REQUIRED_KEYS/OPTIONAL_KEYS; `_absolute_path` uses `expanduser`; `test_expands_tilde_against_child_home`, `test_accepts_full_profile_with_every_field` pass |
| SC3 | Malformed JSON / missing fields / invalid regex → fail fast, clear stderr diagnostic, non-zero | FAILED | Holds for syntax errors, missing keys, `re.error` patterns. Fails for regex with ~1000 nested groups (traceback, exit 1) and for 5001-digit integer / 200000-deep nesting (traceback, exit 1). See gaps |
| 01-01.1 | pyproject `dependencies = []`, `>=3.15`, uv_build, console script; `.python-version` 3.15 | VERIFIED | Read `pyproject.toml`, `.python-version`; `test_packaging.py` |
| 01-01.2 | uv.lock resolves only from pypi.org/simple; install after operator approval | VERIFIED | All 13 `registry =` entries are `https://pypi.org/simple`; no git/url sources. Approval recorded (devflow_ask, answered_by denniyahh) |
| 01-01.3 | `uv sync --locked` + four gates exit 0 | VERIFIED | See SC1 |
| 01-01.4 | ExitCode 0/1/2; FieldRole exactly seven values | VERIFIED | `models.py` lines 6-28 |
| 01-01.5 | No non-stdlib import under src; scan trips on planted import | VERIFIED | `test_package_imports_only_stdlib_modules`, `test_import_scan_reports_a_third_party_module` pass; imports in src are stdlib + incedental only (read) |
| 01-02.1 | console script and `python -m` → stub line, empty stdout, exit 1 | VERIFIED | Ran console script: rc=1, stdout 0 bytes, one line; `test_parse_stub_reached_through_module_entrypoint` |
| 01-02.2 | All seven subcommands load --config before stub | VERIFIED | `cli.main` loads before dispatch; parametrized `test_subcommand_stub_runs_after_profile_load` |
| 01-02.3 | Missing --config / subcommand / unknown subcommand → exit 1 with usage + `incedental: error:` | VERIFIED | `_Parser.error`; three tests |
| 01-02.4 | Missing/directory --config → exit 1 `cannot read:` no traceback | VERIFIED | `ProfileReadError` path; two tests |
| 01-02.5 | Malformed JSON → exit 2, one line `line L column C: msg` | VERIFIED | Ran `{`: rc=2, one line, stdout empty. (Syntactically valid but undecodable JSON is the D-14 gap, not this truth) |
| 01-02.6 | 0-byte → `line 1 column 1: Expecting value` | VERIFIED | `test_empty_profile_file_exits_2` |
| 01-02.7 | Non-UTF-8 / BOM diagnostics | VERIFIED | `test_non_utf8_profile_exits_2`, `test_utf8_bom_profile_exits_2` |
| 01-02.8 | FORCE_COLOR=1: no ANSI in CLI stderr; default argparse control does colour | VERIFIED | `color=False` on parser and subparsers; test + control test |
| 01-03.1 | Full and required-only profiles load with correct defaults | VERIFIED | `load_profile` construction; two tests |
| 01-03.2 | `fork_repo: null` → None | VERIFIED | `test_accepts_null_fork_repo` |
| 01-03.3 | Unknown key `fork_lables: unknown key` | VERIFIED | `_key_problems`; test |
| 01-03.4 | Duplicate key rejected | VERIFIED | `_ProfileObject` via `object_pairs_hook`; root and `fields` tests |
| 01-03.5 | missing / wrong type / empty string messages | VERIFIED | `_check_string` etc.; three tests |
| 01-03.6 | `{}` → six missing lines; empty optional collections load | VERIFIED | two tests |
| 01-03.7 | Collect-all, one line per problem, exit 2 | VERIFIED | `test_rejects_profile_reporting_every_problem_at_once`, CLI test. Key-embedded newlines can split a line (WR-01, warning below) |
| 01-04.1 | Required/optional roles and messages | VERIFIED | `_check_field_roles`; tests |
| 01-04.2 | Exact code-point role match (case, homoglyph) | VERIFIED | `key not in accepted` exact compare; two tests |
| 01-04.3 | owner/name repo form | VERIFIED | `REPO_PATTERN.fullmatch` (rejects trailing newline) plus `.`/`..` check; tests |
| 01-04.4 | X.Y.Z ASCII digits, no leading zeros → tuple | VERIFIED | `VERSION_PATTERN` uses `[0-9]`; tests |
| 01-04.5 | Entry failing re.compile → `pii_patterns[i]` problem, text never echoed | FAILED | Wording superseded by decision (STATE.md, commit ec7e3b8: `does not compile at position N`); code matches the decision for `re.error`/`OverflowError` (tests pass). But a RecursionError-raising entry fails re.compile and is not rejected: exit 1 traceback. No pattern text leaked (positive control confirmed) |
| 01-04.6 | Format problems join collect-all report, exit 2 | VERIFIED | `test_rejects_format_problems_together`, CLI no-echo test |
| 01-05.1 | `~` expands to child HOME | VERIFIED | `test_expands_tilde_against_child_home` (subprocess, scratch HOME) |
| 01-05.2 | Relative after expansion rejected | VERIFIED | `_absolute_path`; two tests |
| 01-05.3 | normpath, no existence check | VERIFIED | `os.path.normpath`, no filesystem calls; two tests |
| 01-05.4 | issue_template containment and normalised storage | VERIFIED | `_contained_template`; three tests |
| 01-05.5 | Invalid local_checkout → no cascading template problem | VERIFIED | `checkout is not None` guard; test |

01-05 truth 6 (gates exit 0) restates SC1 and is merged into it.

**Score:** 32/34 truths verified (0 present, behavior-unverified)

### Operator decision on 01-04.5 wording

The diagnostic `pii_patterns[i]: does not compile at position N` replaces the planned `invalid regular expression: {message} at position {pos}`. The change is recorded in STATE.md and commit ec7e3b8 with answered_by `triage:jev`, an automated triage rather than the operator. The new wording is stricter, because it drops `re.error.msg`, which can quote fragments of the pattern. It therefore serves the no-echo prohibition, and the code matches it. The wording is accepted by decision. Truth 01-04.5 fails only on the RecursionError case.

### Prohibitions (judgment tier, settled from evidence)

| Plan | Prohibition | Verdict | Evidence |
|------|-------------|---------|----------|
| 01-01 | No non-stdlib runtime import | Holds | import-scan test plus its must-trip control |
| 01-02 | No subcommand handler / stdout when profile has a problem | Holds | `main` returns before the stub; stdout was empty in every reproduced case, including both crashes |
| 01-03 | No silently ignored/merged unknown or repeated key | Holds | unknown and duplicate key tests (root and `fields`) |
| 01-04 | No pii_patterns text in diagnostics | Holds | no-echo CLI test; the RecursionError traceback did not contain the pattern (`secretuser` absent from stderr, present in the profile file) |

### Required Artifacts

| Artifact | Status | Details |
|----------|--------|---------|
| `pyproject.toml` | VERIFIED | `dependencies = []`, uv_build, console script |
| `.python-version` | VERIFIED | `3.15` |
| `uv.lock` | VERIFIED | pypi.org/simple only |
| `src/incedental/models.py` | VERIFIED | ExitCode, FieldRole; imported by cli.py and config.py |
| `src/incedental/py.typed` | VERIFIED | present |
| `src/incedental/cli.py` | VERIFIED | main, build_parser, SUBCOMMANDS |
| `src/incedental/config.py` | VERIFIED (with gaps) | Profile, ProfileError, ProfileReadError, load_profile, REQUIRED_FIELD_ROLES, object_pairs_hook, normpath; exception handling incomplete |
| `src/incedental/__main__.py` | VERIFIED | `raise SystemExit(main())` |
| `tests/*.py` | VERIFIED | 122 tests, all pass |

### Key Link Verification

| From | To | Via | Status |
|------|----|----|--------|
| cli.py | config.py | `load_profile`; ProfileReadError→1, ProfileError→2 | WIRED |
| `__main__.py` | cli.py | `SystemExit(main())` | WIRED |
| cli.py | models.py | `ExitCode.RUNTIME/VALIDATION` | WIRED |
| pyproject.toml | cli.py | `incedental.cli:main` | WIRED (console script ran) |
| config.py | models.py | FieldRole / REQUIRED_FIELD_ROLES | WIRED |
| tests | config.py | `problems ==` assertions | WIRED |
| test_packaging.py | pyproject.toml | tomllib | WIRED |

### Behavioral Spot-Checks

| Behavior | Result | Status |
|----------|--------|--------|
| Valid profile via console script | rc=1, stdout 0 B, 1 line `not implemented yet` | PASS |
| `{` profile | rc=2, 1 line `line 1 column 2: ...` | PASS |
| `secretuser((` pattern | rc=2, 1 line `pii_patterns[0]: does not compile`, no echo | PASS |
| 5001-digit integer value | rc=1, 19-line ValueError traceback | FAIL |
| 200000-deep array | rc=1, 19-line RecursionError traceback | FAIL |
| Pattern with 1000 nested groups | rc=1, 3492-line RecursionError traceback | FAIL |

### Probe Execution

Step 7c: no probes declared or present.

### Requirements Coverage

| Requirement | Plans | Status | Evidence |
|-------------|-------|--------|----------|
| CONF-01 | 01-02..05 | SATISFIED | SC2 and the 01-03/01-04/01-05 truths |
| CONF-02 | 01-02..05 | BLOCKED (partial) | `~` expansion, missing fields and malformed syntax hold. Regexes that raise RecursionError, and JSON that is valid but cannot be decoded, crash with a traceback instead of the clear stderr error. REQUIREMENTS.md marks it `[x]` Complete, which overstates it |
| CONF-03 | 01-01, 01-02, 01-05 | SATISFIED | SC1 |

No orphaned requirements: REQUIREMENTS.md maps only CONF-01/02/03 to Phase 1, and all three are claimed by plans.

### Anti-Patterns Found

| File | Line | Pattern | Severity | Impact |
|------|------|---------|----------|--------|
| config.py | 195 | narrow `except` (no RecursionError) | Blocker | gap 1 |
| config.py | 318 | `except json.JSONDecodeError` only | Blocker | gap 2 |
| config.py / cli.py | 156, 277, 281, 283 / 43, 46 | untrusted keys and path echoed unescaped (01-REVIEW WR-01) | Warning | a key containing a newline or ESC can forge stderr lines or inject terminal escapes; exit code stays 2 |
| config.py | 215 | `base_ref` not format-checked (WR-02) | Warning | Option-like value accepted; no git call exists until Phase 5 |

No TBD/FIXME/XXX/TODO/HACK markers in `src` or `tests`. Every commit hash in the SUMMARYs resolves. The one non-resolving hex string, `4294967296`, is a number in the prose.

### Human Verification Required

None. The checks the evidence could not settle are recorded as gaps above.

### Deferred Items

None. No later phase covers the error handling in the Phase 1 loader. Phase 4 is the PII scanner, not the profile loader.

### Gaps Summary

Both gaps have one root cause: the loader turns only the exceptions it expected into `ProfileError`. When `re.compile` or `json.loads` raises `RecursionError`, or `ValueError` for the int-digit limit, the exception escapes as a traceback with exit 1. D-03 makes an uncompilable pattern a profile error. D-14 requires an invalid profile to exit 2. D-05 makes that exit code a one-way contract for the Phase 6 skill. The fix is about three `except` clauses plus three tests, matching 01-REVIEW CR-01/CR-02.

---

_Verified: 2026-12-04T23:55:00Z_
_Verifier: Claude (gsd-verifier)_
