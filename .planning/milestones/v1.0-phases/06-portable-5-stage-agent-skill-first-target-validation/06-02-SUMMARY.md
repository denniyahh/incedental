---
phase: 06-portable-5-stage-agent-skill-first-target-validation
plan: "02"
status: complete
subsystem: validation
tags: [offline, read-only, github, pii, tdd]
affects: [06-03]
requirements-completed: []
---

# Phase 06 Plan 02 — Offline first-target safety controls

The offline integration tests exercise the public CLI with synthetic logs and a fake GitHub process. They cover a pinned revision, scoped open and closed search, an allowlist limited to reads, mirror ambiguity and failure, payload screening, approval drift, and preview preservation. A fake-only write control demonstrates that the preserved-state comparison detects a mutation.

## Evidence

- Signed RED commit `7cf064e` records the failing missing-search assertion. GSD classified the saved unittest record `RED_EVIDENCE_OK`.
- Signed GREEN commit `3038fe0` implements the offline controls. The task checks recorded 21 and 19 passes. Three producer and selective-approval regressions passed. The related suite recorded 158 passes and 17 subtests.
- The locked suite exited zero at `8ab253c` with 795 passes, four opt-in skips, and 17 subtests. The strict type check across `src` and `tests` passed after the profile test fix for #30.
- After discovery that fork issue IDs and upstream issue IDs differed, an isolated report control showed the validator accepted a claimed successful report with an expected mirror missing. Signed commit `6680f25` requires all ten expected fork issues to have a unique match. The nine focused report and live-command controls passed afterward, along with Ruff, format, strict typing and diff checks.

## Live report contract

Set `INCEDENTAL_FIRST_TARGET_REPORT` to the actual evidence file and run the report tests. Its table is keyed by fork issue `#1` through `#10` and gives the uniquely matched upstream issue number. The ledger records explicit read command classes and aggregate privacy and preservation evidence. A complete read-only run may record `write_disposition: HOLD(no_operator_selection)`. Missing live evidence keeps SKILL-03 incomplete.
