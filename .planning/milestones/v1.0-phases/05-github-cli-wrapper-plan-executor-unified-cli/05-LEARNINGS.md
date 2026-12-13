---
phase: "05"
phase_name: "GitHub CLI Wrapper, Plan Executor & Unified CLI"
project: "Incedental"
generated: "2026-12-11"
counts:
  decisions: 4
  lessons: 4
  patterns: 3
  surprises: 3
missing_artifacts:
  - "05-UAT.md"
---

# Phase 05 Learnings: GitHub CLI Wrapper, Plan Executor & Unified CLI

## Decisions

### Seal the exact approval

The digest covers the explicit status label, approved destination identities, actions, outbound payloads, and selected anchors with their expected raw statuses. A legacy envelope without a bound status label needs fresh review, approval, and sealing.

**Rationale:** A profile edit can redirect an otherwise unchanged approval to a different field. Binding the label makes that change visible before any post or rewrite.
**Source:** [05-VERIFICATION.md](05-VERIFICATION.md#issue-28-re-review), [STATE.md](../../STATE.md)

### Require scoped evidence to recover a remote write

Record intent durably before launching a GitHub mutation. Recover through a verified recorded identity or one exact operation marker in the approved repository or issue. A missing, ambiguous, or incomplete result leaves the intent pending.

**Rationale:** A lost response leaves the remote outcome unknown. A repeated post could duplicate an effect that already happened.
**Source:** [05-02-PLAN.md](05-02-PLAN.md), [05-02-SUMMARY.md](05-02-SUMMARY.md)

### Define mirror absence only after complete discovery

Read all pages and issue states in the configured fork. Count distinct validated issue URLs and treat incomplete discovery as unknown. A unique authoritative upstream match can be reused, while competing matches block the affected cluster.

**Rationale:** The executor needs confirmed absence before it can safely create a mirror. Closed issues, later pages, and repeated sightings all affect that decision.
**Source:** [05-03-PLAN.md](05-03-PLAN.md), [05-03-SUMMARY.md](05-03-SUMMARY.md)

### Preflight the full batch and checkpoint in approval order

Preview performs validation without creating sidecars or posting. Explicit write mode validates the selected batch before effects, checkpoints each verified cluster through the atomic updater, and stops on the first execution failure with an ordered receipt.

**Rationale:** Whole-batch checks prevent predictable late failures after a post. Ordered receipts let the operator distinguish completed work, confirmed partial effects, and unattempted clusters.
**Source:** [05-01-PLAN.md](05-01-PLAN.md), [05-01-SUMMARY.md](05-01-SUMMARY.md), [05-02-SUMMARY.md](05-02-SUMMARY.md)

## Lessons

### Test the committed snapshot when adding an import

An untracked journal module let the shared checkout pass while the first tracer commit lacked its dependency. A corrective commit added the module. Verify new imports in a checkout or archive of the commit whose tests will serve as evidence.

**Context:** The Plan 05-01 tracer introduced execution and journaling together.
**Source:** [05-01-SUMMARY.md](05-01-SUMMARY.md#deviations-from-plan)

### Check transport limits before recording a post intent

Include serialized label arguments, environment strings, the executable name, and pointer overhead in the launch budget. Test the exact transport inputs alongside the logical outbound fields.

**Context:** A late argument or the combined environment could make the process unlaunchable after preview accepted it. The environment-padding control isolated that failure.
**Source:** [05-REVIEW-FIX.md](05-REVIEW-FIX.md)

### Verify the size of every intermediate checkpoint

Check projected log size after each approved cluster and enforce the same cap in the atomic writer.

**Context:** A larger early checkpoint could exceed the read limit even if a later cluster would shrink the final log. The intermediate write has to remain readable for recovery.
**Source:** [05-REVIEW-FIX.md](05-REVIEW-FIX.md)

### Preserve recovered identity before validating local completion

A write retry saves a newly confirmed remote URL under the lock before later CAS checks. A completed receipt row also requires verification of the corresponding local checkpoint.

**Context:** A later CAS conflict could otherwise lose the recovered identity or leave an inaccurate completed row. The re-review proved confirmed remote URLs survive local status drift.
**Source:** [05-REVIEW-FIX.md](05-REVIEW-FIX.md), [05-VERIFICATION.md](05-VERIFICATION.md#issue-28-re-review)

## Patterns

### Exercise both public CLI entry points with a sealed synthetic fixture

Independently compute the digest, capture shell-free argv and exact stdin bytes through fake `gh`, and assert effect counts and log bytes. Pair the valid approval with unsealed-payload and outbound-private-path controls.

**When to use:** Testing the Phase 06 approval producer as it crosses into the Phase 05 executor. Keep live permissions and service behavior in the first-target validation.
**Source:** [05-02-SUMMARY.md](05-02-SUMMARY.md), [05-03-SUMMARY.md](05-03-SUMMARY.md), [05-VERIFICATION.md](05-VERIFICATION.md#human-verification-and-gaps)

### Recheck moving snapshots under a bounded lock

After a provisional failure, compare the journal progress and log metadata against the initial snapshot. An advance warrants fresh validation under the lock. With an unchanged invalid snapshot, return before creating sidecars.

**When to use:** A parallel retry can observe another process's remote or local transition between preliminary reads.
**Source:** [05-REVIEW-FIX.md](05-REVIEW-FIX.md), [05-VERIFICATION.md](05-VERIFICATION.md#issue-28-re-review)

### Scan the prepared outbound values and resolved payloads

Scan the frozen fields once per invocation, keep local path metadata in the local envelope, and scan the exact fork payload again when the verified upstream URL resolves. Include both configured and canonical spellings of the log path in the outbound guard.

**When to use:** A local approval contains metadata and a remote payload with a typed slot resolved at execution time.
**Source:** [05-02-PLAN.md](05-02-PLAN.md), [05-03-PLAN.md](05-03-PLAN.md), [05-REVIEW-FIX.md](05-REVIEW-FIX.md), [05-VERIFICATION.md](05-VERIFICATION.md#anti-patterns-and-scope)

## Surprises

### Recovery injection must precede completion persistence

The first recovery test raised after completion was already saved.

**Impact:** Moving the injection before the completion save exercised genuine recovery from durable intent and verified that retry leaves the replaced log inode intact.
**Source:** [05-01-SUMMARY.md](05-01-SUMMARY.md#deviations-from-plan)

### A fenced mirror example can look like an authoritative declaration

The initial mirror parser treated a fenced example like a prose `Upstream:` declaration.

**Impact:** Discovery, approval, and recovery now share fence-aware parsing. The same malformed declaration in prose still makes absence indeterminate.
**Source:** [05-REVIEW-FIX.md](05-REVIEW-FIX.md#integrated-re-review-repairs), [05-VERIFICATION.md](05-VERIFICATION.md#issue-28-re-review)

### Literal path checks can miss dynamic Python wiring

The GSD verifier flagged six 05-02 and 05-03 key links whose imports or runtime fixture paths lacked literal repository-relative references.

**Impact:** Current imports, the call graph, and subprocess behavior provided evidence for those links. A literal check result alone would have misclassified the working connections.
**Source:** [05-03-SUMMARY.md](05-03-SUMMARY.md#verification), [05-VERIFICATION.md](05-VERIFICATION.md#current-head-stale-evidence-refresh)
