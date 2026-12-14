---
phase: 08-agent-lookup-and-upstream-decision-history
plan: "04"
subsystem: intake-policy
tags: [sqlite, receipts, decision-history, replay, privacy, tdd]

requires:
  - phase: 07-sqlite-intake-and-duplicate-detection
    provides: stable issue association, immutable receipt replay, private SQLite storage, and scoped legacy guidance
  - phase: 08-03
    provides: conflict-preserving policy evaluation, live scope authority, and structured material-change classification
provides:
  - additive schema-2 policy and reassessment receipts with schema-1 compatibility
  - conservative grounded-prior reassessment before recurrence or new-issue outcomes
  - exact stored-byte replay after later policy events, revocation, and screening changes
affects: [08-05, 08-06, 08-07, phase-10-reconciliation]

actuals:
  tokens: 10193
  tasks: 1
  commits: 2
plan_head_before: ec13cecda5d5ee9b531d39df46ddca6c1eb1e527
plan_head_after: bd0da882734894a8bbf1fc51060be6efdfee5302
commits: 2

tech-stack:
  added: []
  patterns:
    - immutable acceptance-time policy snapshots layered onto exact stored receipt replay
    - authoritative prior policy evaluated at recorded coordinates before current identity outcome
    - optional guidance omission followed by required-provenance redaction before persistence

key-files:
  created: []
  modified:
    - src/incedental/intake_store.py
    - src/incedental/decisions.py
    - tests/test_intake_matching.py
    - tests/test_intake_cli.py

key-decisions:
  - "Schema 2 is emitted only for policy_snapshot or prior_decision receipts; unaffected created, pending, recurrence, and historical schema-1 bytes remain unchanged."
  - "A non-confirmed prior is grounded only by complete target, operation, diagnostic component, and diagnostic condition evidence plus an authoritative prior policy; target, code, title, or prose alone cannot establish reassessment."
  - "Optional workaround content is omitted when screened, while rejected required provenance produces a non-suppressing redacted snapshot and exact accepted replay remains subject to the active receipt screen."

patterns-established:
  - "Receipt parser: validate schema 1 or 2 at IntakeReceipt.from_bytes and retain the original raw blob for byte-exact serialization."
  - "Policy receipt: evaluate current authority inside the writer transaction, snapshot safe fields once, and never recompute a stored receipt during replay."

requirements-completed: [AGT-04, HIS-03]

coverage:
  - id: D1
    description: "Equivalent confirmed recurrences return a sourced dated suppression snapshot and independently applicable workaround."
    requirement: HIS-03
    verification:
      - kind: integration
        ref: "tests/test_intake_matching.py#test_equivalent_recurrence_returns_sourced_suppression_snapshot"
        status: pass
      - kind: e2e
        ref: "tests/test_intake_cli.py#test_public_log_decision_check_recurrence_without_scope_fixtures"
        status: pass
    human_judgment: false
  - id: D2
    description: "Materially changed grounded evidence remains pending with prior rationale and structured change codes, without suppression or workaround authority."
    requirement: HIS-03
    verification:
      - kind: integration
        ref: "tests/test_intake_matching.py#test_material_change_stays_pending_with_prior_reason"
        status: pass
      - kind: unit
        ref: "tests/test_intake_matching.py#test_material_change_precedes_identity_outcome"
        status: pass
    human_judgment: false
  - id: D3
    description: "Schema-1 and schema-2 receipts parse independently, and later decisions, revocation, or screening never rewrite accepted bytes."
    requirement: AGT-04
    verification:
      - kind: integration
        ref: "tests/test_intake_matching.py#test_original_receipt_replay_is_byte_exact_after_new_decision"
        status: pass
      - kind: integration
        ref: "tests/test_intake_matching.py#test_policy_receipt_screening_and_replay"
        status: pass
      - kind: unit
        ref: "tests/test_intake_matching.py#test_receipt_schema_one_and_two_are_both_supported"
        status: pass
    human_judgment: false

duration: 14min
completed: 2026-12-14
status: complete
---

# Phase 08 Plan 04: Intake Policy Receipts Summary

**Immutable schema-2 intake policy snapshots now reuse sourced decisions for equivalent recurrences while conservative material changes remain pending and every accepted receipt replays byte-for-byte**

## Performance

- **Duration:** 14 min
- **Started:** 2026-12-14T18:33:13Z
- **Completed:** 2026-12-14T18:47:00Z
- **Tasks:** 1
- **Files modified:** 4

## Accomplishments

- Added typed schema-1/schema-2 receipt parsing with raw-blob retention, sourced suppression snapshots, conflict-safe policy output, fix metadata, and independently screened workarounds.
- Added conservative prior recovery that requires complete structured corroboration and authoritative history before changing a recurrence, pending, or creation outcome.
- Preserved Phase 07 receipt shapes and exact replay while proving policy revocation, stricter screening, required-provenance redaction, and later decisions cannot mutate stored results.

## Task Commits

The TDD task was committed atomically:

1. **RED: Add failing intake policy receipt controls** - `f0b65bf` (test)
2. **GREEN: Snapshot intake decision policy** - `bd0da88` (feat)

## Files Created/Modified

- `src/incedental/intake_store.py` - Schema-aware receipt parser, grounded-prior classification, policy/prior snapshots, screening fallbacks, and immutable replay integration.
- `src/incedental/decisions.py` - Stable selected decision identity in policy results so receipts can cite the exact accepted event.
- `tests/test_intake_matching.py` - Equivalent/material/prose matrix, schema compatibility, screening, redaction, revocation, and byte-exact replay controls.
- `tests/test_intake_cli.py` - Empty-store public log -> record-decision -> check -> recurrence workflow.

## Decisions Made

- Keep schema 1 as the default envelope and opt into schema 2 only when the receipt contains a policy or reassessment snapshot.
- Evaluate prior policy at the issue's recorded affected coordinates so an uncovered current version cannot erase the sourced reason that triggered reassessment.
- Treat stored receipt bytes as authoritative; typed parsing supports downstream inspection but never reserializes historical input.

## TDD Gate Compliance

- **RED:** `f0b65bf` added all nine named controls before production edits. The classifier returned `RED_EVIDENCE_OK` for `tests.test_intake_matching#test_equivalent_recurrence_returns_sourced_suppression_snapshot` after clean collection and fixture setup; the target failed because the recurrence still emitted schema 1 instead of the required schema-2 snapshot.
- **Semantic assessment:** Valid intentional RED. The planned target executed and failed on the missing receipt behavior, not on imports, collection, fixtures, syntax, or unrelated tests.
- **GREEN:** `bd0da88` added policy/reassessment receipt construction, conservative grounding, typed parsing, and stable decision identity after the RED commit.
- **REFACTOR:** No separate refactor commit was needed; Ruff format reported all files already formatted.

## Receipt Hash Evidence

The hashes below come from one isolated post-GREEN public intake run. UUID-bearing receipts are intentionally run-specific; equality is the claim, not a repository constant.

| Case | Outcome | SHA-256 |
|---|---|---|
| Schema 1 created | `created` | `9bd141ef38b0c3a2ef307aff24a469939dc7bb6878bb9db93f14cb6a76a8edf0` |
| Schema 2 equivalent | `recurrence`, suppresses | `c606280de556c89861737e1ff059fad68cfa66eece58e790d928103f6decfee3` |
| Exact replay | byte-identical to schema-2 acceptance | `c606280de556c89861737e1ff059fad68cfa66eece58e790d928103f6decfee3` |
| Material code change | `pending`, `technical_failure_changed` | `3585b91c67b56e695f1912a0143d3dc206c1b1c901c56513a0bb8578059e0f7c` |
| Prose-only change | `recurrence`, suppresses | `fda1497e5993699c96b2a3e9ffebd84ff85af557f05c07707890acff22c5cdc8` |

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 2 - Missing Critical] Exposed stable selected decision identity from the shared evaluator**
- **Found during:** Task 1 GREEN implementation
- **Issue:** The locked schema-2 contract requires `decision_id`, but `PolicyResult` exposed source/date/disposition without the stable ID of the selected event.
- **Fix:** Added optional `decision_id` to the existing typed policy result and populated it in each single-decision branch; conflicts continue to expose their independent IDs without making a single-decision claim.
- **Files modified:** `src/incedental/decisions.py`
- **Verification:** 86 plan tests, 40 adjacent lookup/database tests, Ruff, format, and strict mypy passed.
- **Committed in:** `bd0da88`

---

**Total deviations:** 1 auto-fixed (1 Rule 2 missing critical functionality).
**Impact on plan:** The additive field is necessary for the planned receipt contract and reuses the existing evaluator; no new storage or authority path was introduced.

## Issues Encountered

- The filesystem sandbox could see but not connect to the existing SSH signing agent on the first RED commit attempt. The authorized host socket path completed both normal signed commits, and `git show --show-signature` verified them.
- Graphify semantic extraction remains intentionally disabled because its network backend is unavailable. `GRAPHIFY_BACKEND=none graphify . --update --no-viz` refreshed the branch AST to 4,334 nodes and 9,444 edges; the graph and `rg` agree that lookup and intake both reach `evaluate_decision_policy`.

## Verification

- Plan suites: 86 passed in 24.15s (`tests/test_intake_matching.py`, `tests/test_intake_cli.py`, `tests/test_decisions.py`).
- Adjacent shared-seam regression: 40 passed in 7.28s (`tests/test_lookup.py`, `tests/test_intake_db.py`).
- Static gates: Ruff lint passed, all 60 files formatted, strict mypy passed across 54 source files.
- Full repository suite intentionally deferred to the end-of-phase gate per the Phase 08 handoff; no push is authorized.

## Known Stubs

None. The modified-file scan found no placeholders, TODO/FIXME markers, skipped tests, or empty UI-facing values.

## User Setup Required

None - no external service configuration required.

## Next Phase Readiness

- Plan 08-05 can parse both receipt schemas through `IntakeReceipt.from_bytes`, report immutable `accepted_result`, and evaluate current policy separately.
- The current branch graph is refreshed and all plan-scoped automated gates pass.
- No blockers remain.

## Self-Check: PASSED

- All four plan-owned source/test files and this summary exist.
- RED `f0b65bf` and GREEN `bd0da88` are signed ancestors of the current HEAD in the required order.
- The persisted plan ledger measures exactly two task commits from `ec13cec` through `bd0da88`.

---
*Phase: 08-agent-lookup-and-upstream-decision-history*
*Completed: 2026-12-14*
