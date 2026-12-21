---
phase: "08"
phase_name: "Agent Lookup and Upstream Decision History"
project: "Incedental"
generated: "2026-12-21"
counts:
  decisions: 4
  lessons: 3
  patterns: 3
  surprises: 2
missing_artifacts:
  - "08-UAT.md"
---

# Phase 08 Learnings — Agent Lookup and Upstream Decision History

## Decisions

### Keep uncertain lookup results free of actionable guidance

`check` distinguishes match, candidates, no match, and unavailable. Candidate results contain bounded, screened evidence. A truncated scan leaves the result uncertain when the unseen rows could affect the match.

**Rationale** An agent needs to distinguish absence of a known issue from incomplete evidence or an unavailable store before choosing its next action.

**Source** `08-01-PLAN.md`, `08-01-SUMMARY.md`

### Preserve decision history when live authority changes

Store immutable scope snapshots and track live applicability in separate revocable bindings. Suppression authority requires a maintainer statement, explicit offline attestation, and a specific source locator. Keep incompatible applicable statements visible with their sources and withhold suppression. An applicable change retires only the decisions it explicitly links.

**Rationale** Later changes to scope or authority must leave the record of the earlier decision inspectable.

**Source** `08-02-SUMMARY.md`, `08-03-SUMMARY.md`

### Preserve the accepted receipt alongside current policy

Keep the original receipt bytes and use the richer schema only for receipts carrying a policy or reassessment snapshot. Observation inspection presents the accepted result and current policy separately.

**Rationale** Exact replay preserves the result returned at admission while live policy can respond to newer evidence or revoked authority.

**Source** `08-04-SUMMARY.md`, `08-05-SUMMARY.md`

### Briefing takes its dependency coordinates from the request

Evaluate `brief` using each explicit dependency tuple, including its ecosystem and constrained coordinates. Use project identity to scope the briefing, and keep optional briefing separate from the clue-specific check.

**Rationale** A project revision or earlier observation cannot establish which dependency version or revision the agent has encountered.

**Source** `08-06-SUMMARY.md`, `08-07-SUMMARY.md`

## Lessons

### Filter relevant evidence before applying scan and continuation limits

Regression cases paired unrelated and relevant rows at the same count. Foreign issue links sharing an issue number must be excluded by canonical repository identity. A continuation requires another eligible row.

**Context** Issue #40 exposed lookups where unrelated rows crowded out applicable evidence. The same controls proved that genuine overflow still produces an uncertain result.

**Source** `08-VERIFICATION.md`

### Test current and historical decision scope together

Evaluate recurrence against the submitted coordinates when the seed observation has a differently scoped decision. Apply linked retirement to fixed-release and location-only fallback evidence, and retain a live-fix control.

**Context** Issue #42 reproduced both defects. Three regression cases failed on the baseline, two controls passed, and the repaired tests covered lookup and intake.

**Source** `08-VERIFICATION.md`

### Limit installed guard claims to the paths exercised

The installed-wheel checks establish package origin and exercise the Python socket and process controls. A held-out agent-behavior test for arbitrary stored text remains unverified.

**Context** The skill mutation and installed guards passed. Phase verification kept the agent-behavior prohibition open for human review.

**Source** `08-07-SUMMARY.md`, `08-VERIFICATION.md`

## Patterns

### Prove read-only lookup at the connection and filesystem boundaries

Check the private file and supported rollback format before connecting. Use `mode=ro` and verified `query_only` within one snapshot. Compare database and sidecar state after the call, including an absent-store case.

**When to use** Local SQLite commands that must inspect an existing store without creating data or sidecars.

**Source** `08-01-PLAN.md`, `08-01-SUMMARY.md`, `08-06-SUMMARY.md`

### Freeze timeline traversal with an append generation

Bind the cursor to the issue, the append generation, and the chronological keyset. A fresh traversal picks up backdated entries appended after an earlier cursor was issued.

**When to use** Bounded inspection of an append-only history whose business dates can precede previously recorded entries.

**Source** `08-05-SUMMARY.md`

### Exercise the installed console with paired guard controls

Assert that the console and module both resolve inside a disposable wheel install. Exercise denied network and process paths and use the same fixture Git binary to check the narrow logging allowance.

**When to use** CLI acceptance where source imports or an untested guard could make a test pass without exercising the intended installed behavior.

**Source** `08-07-PLAN.md`, `08-07-SUMMARY.md`

## Surprises

### A known fix and an applicable workaround can coexist

Disposition, release availability, and workaround applicability are independent. A fix outside the installed version can coexist with live advice, and upgrade guidance needs an explicitly known relevant release.

**Impact** The policy fold and briefing needed to evaluate each piece of guidance on its own scope.

**Source** `08-03-PLAN.md`, `08-03-SUMMARY.md`, `08-06-SUMMARY.md`

### SQLite replacement can revoke live applicability

Deleting, modifying, or replacing the applicability identity can revoke a live binding while the original decision and scope remain available.

**Impact** Migration and revocation tests covered replacement in addition to ordinary updates and deletes.

**Source** `08-02-SUMMARY.md`
