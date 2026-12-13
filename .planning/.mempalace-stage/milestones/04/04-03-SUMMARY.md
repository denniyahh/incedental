---
phase: 04-issue-template-renderer-fail-closed-pii-guard
plan: "03"
subsystem: cli
tags: [python, tdd]
provides:
  - "Screen plain drafts through the PII CLI"
key-files:
  modified: [src/incedental/cli.py, src/incedental/pii.py, tests/test_cli.py, tests/test_pii.py]
actuals:
  tokens: 3596
  tasks: 1
  commits: 2
requirements-completed: [SAFE-02]
completed: 2026-12-10
status: complete
---

# Plan 04-03 — Screen plain drafts through the PII CLI

## Accomplishments

The command scans an ordered set of subjects and emits a digest, safe rule metadata and exit 2 for private home-path hits. The renderer emits a source-free configured fallback diagnostic.

## TDD Evidence

- RED (`edaf02b`): The PII stub rejected FILE and returned 1 instead of 2 with a finding. GSD returned `RED_EVIDENCE_OK`; the opposite control passed.
- GREEN (`d4b3872`): Selected PII and renderer routes passed with static gates. JSON expansion remains in Plan 04-04.

## Decisions

The operator approved locked local `uv` verification for Phase 4 on 2026-12-10. The repository has no pinned-container check script.

## Issues Encountered

None.
