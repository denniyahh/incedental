---
status: complete
quick_id: 261214-lgv
issue: 40
implementation: fad8b6e
---

# Issue #40 Phase 08 lookup remediation

The six issues reproduced at `70f30a4` are fixed in the signed local commit `fad8b6e`. Cache and link selection apply canonical relevance and repository identity before counting distinct candidates. Genuine candidate overflow remains visible. Candidate output compares coordinates, including missing values on either side. Inspection includes explicit-unknown observations, renders null targets, filters by each row's ecosystem, and probes for an eligible continuation.

| Gate | Result |
|---|---|
| Boundary controls before and after the fix | 9 expected failures, then 9 passes |
| Focused tests | 155 passed |
| Installed-wheel and example acceptance | 7 passed |
| Ruff lint/format, strict mypy, and diff check | Passed |
| Full suite with real Gitleaks controls | 1,025 passed, 2 live advisory-service tests skipped, 51 subtests passed |

The worktree's `.gsd/tdd-evidence/issue-40/` contains command output and exit statuses. The Graphify code graph was refreshed. Phase 08 verification covers the tested source and test files. DevFlow owns Validate and its `08-VALIDATION.md` artifact.

The advisory self-check found no further drift in the fix or planning notes. The focused and installed tests cover bounded read-only behavior, privacy screening, and incumbent intake. The prior held-out agent-behavior caveat remains recorded. Issue attribution was outside the local checks.
