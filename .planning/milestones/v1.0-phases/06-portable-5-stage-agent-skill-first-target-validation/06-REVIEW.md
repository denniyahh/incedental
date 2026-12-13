---
phase: 06-portable-5-stage-agent-skill-first-target-validation
reviewed: 2026-12-12T01:26:43Z
depth: deep
review_head: 08a8dce454ccf61d5fde5b46c6aa74197ea14e4e
diff_base: d22fea4
files_reviewed: 5
files_reviewed_list:
  - skills/incident-triage/SKILL.md
  - profiles/gsd-core.example.json
  - tests/test_skill_contract.py
  - tests/test_gsd_core_profile.py
  - tests/test_first_target_validation.py
findings:
  critical: 3
  warning: 2
  info: 0
  total: 5
  necessity: 0
status: issues_found
---

# Phase 06: Code Review Report

**Reviewed:** 2026-12-12T01:26:43Z
**Depth:** deep
**Files Reviewed:** 5
**Status:** issues_found

## Summary

The exact committed scope at `08a8dce454ccf61d5fde5b46c6aa74197ea14e4e` was reviewed against the Phase 05 producer/executor contract and the live `06-FIRST-TARGET-VALIDATION.md` ledger. The portable skill and tracked profile are internally consistent, but the report gate can still return PASS for a ledger containing the skill's actual write-form command, stale or contradictory run evidence, or an absolute private path outside a small hard-coded set. Two synthetic decision/report tests also give false confidence about Stage 3 action compatibility and actual-ledger mutation coverage. These gaps block closeout because the tests do not establish the claimed read-only, current, privacy-preserving live result.

Direct, read-only probes against the live sanitized ledger reproduced all three false-PASS cases. No raw incident content, external service call, or source mutation was used. The parent-owned locked actual-report test result was not available to this review and is not claimed here.

## Narrative Findings (AI reviewer)

## Critical Issues

### CR-01: The report gate accepts the skill's real write-form command

**File:** `tests/test_first_target_validation.py:27-33,555-560,674-676`
**Issue:** `_WRITE_SHAPES` searches for the contiguous substring `execute --write`, but the documented command is `incedental --config "$PROFILE" execute --plan "$APPROVAL" --write`. Because arguments separate `execute` and `--write`, appending that exact write-shaped command to the live ledger still produces `(True, "ok")`. The same denylist also accepted `gh api -X POST ...`. A live mutation command can therefore be recorded while `command_allowlist_passed: true` and `validation_status: PASS` remain accepted, directly violating the Phase 06 no-write boundary.
**Fix:** Parse each command-ledger row into tokens and enforce a positive allowlist: reject any `incedental execute` row containing a `--write` token anywhere, require GitHub API rows to use exactly GET, and admit only the documented read-only command families/shapes. Add negative controls using the exact Stage 5 command from `SKILL.md`, `gh api -X POST`, `--method=POST`, and other mutation aliases instead of abbreviated substrings.

### CR-02: Stale and contradictory evidence is accepted as a current PASS

**File:** `tests/test_first_target_validation.py:550-603`
**Issue:** `_validate_report` does not validate `source_revision`, `observed_at_utc`, authentication/repository identity, pinned-OID stability, or target-checkout preservation. `_report_value` also returns only the first occurrence of a key. Replacing the live ledger's source revision with forty zeroes still returned `(True, "ok")`, and appending a second `validation_status: BLOCKED` after the existing PASS also returned `(True, "ok")`. A copied/stale or internally contradictory ledger can therefore satisfy the closeout gate even though the 06-03 contract requires current proof and forbids BLOCKED evidence from being represented as passed.
**Fix:** Parse the ledger into a strict schema, reject duplicate keys, and require exactly one value for every verdict field. Bind `source_revision` to an explicit expected revision supplied by the test environment, validate the observation timestamp/freshness policy, and require the current auth, repository identity, pinned-stability, checkout-state, and preservation fields. Add failing controls for a stale revision, duplicate/conflicting verdicts, and each omitted freshness field.

### CR-03: The privacy validator accepts absolute private paths outside three prefixes

**File:** `tests/test_first_target_validation.py:34-40,555-560,644-671`
**Issue:** `_FORBIDDEN_REPORT_TEXT` recognizes only `/home/`, `/var/home/`, `/users/`, and two fixed phrases. Appending `scratch: /opt/operator/private/run` to the live ledger still returned `(True, "ok")`; Windows drive paths, `/mnt/...`, and other host-specific locations are likewise not covered. The ledger can leak a machine path while the privacy gate passes, contrary to the skill and live-ledger contract that no local machine paths enter tracked evidence.
**Fix:** Validate the report as a closed schema and reject unexpected path-bearing fields. For permitted free text, reject absolute POSIX paths and Windows drive/UNC paths while explicitly allowing canonical public HTTPS URLs. Add isolated controls for `/opt/...`, `/mnt/...`, `C:\\Users\\...`, and an unexpected local-path field.

## Warnings

### WR-01: The Stage 3 test oracle invents ADD_EVIDENCE without material evidence

**File:** `tests/test_first_target_validation.py:87-109,376-390`
**Issue:** `_classify_search` returns `ADD_EVIDENCE` for every open exact match based only on its state. It has no input representing materially new evidence, even though `SKILL.md:135-137` and the Phase 05 contract permit `ADD_EVIDENCE` only for a newer affected version, another verified path/verb, or a minimal reproduction. This synthetic oracle would bless noisy comments and cannot catch a regression that drops the material-evidence gate.
**Fix:** Add an explicit material-evidence classification to the decision input. Return `ADD_EVIDENCE` only when an open exact match and qualifying new evidence are both present; otherwise select `LINK_ONLY` (or HOLD if the evidence decision is unavailable). Test both directions and the accepted evidence categories.

### WR-02: Negative report controls mutate a fabricated report, not the live ledger

**File:** `tests/test_first_target_validation.py:606-671`
**Issue:** The environment-selected actual report is used only by the happy-path test at lines 638-641. Every failing mutation starts from `_clean_report()`, a smaller fabricated document that omits current-run fields such as `source_revision`, auth/repository status, pinned stability, and the real preservation evidence. Consequently, the suite does not prove that isolated unsafe mutations of the actual 06-03 ledger fail; the missing currentness checks above remain invisible.
**Fix:** Centralize report loading so, when `INCEDENTAL_FIRST_TARGET_REPORT` is set, both the acceptance test and every isolated negative control mutate an in-memory copy of that exact report. Keep `_clean_report()` only as an offline fallback, and require the live-gate invocation to assert that it actually selected the environment path.

---

_Reviewed: 2026-12-12T01:26:43Z_
_Reviewer: the agent (gsd-code-reviewer)_
_Depth: deep_
