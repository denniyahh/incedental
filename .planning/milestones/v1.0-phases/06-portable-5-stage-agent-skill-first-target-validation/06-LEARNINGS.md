---
phase: "06"
phase_name: "Portable 5-Stage Agent Skill & First Target Validation"
project: "Incedental"
generated: "2026-12-12"
counts:
  decisions: 3
  lessons: 3
  patterns: 2
  surprises: 2
missing_artifacts:
  - "UAT.md"
---

# Phase 06 learnings

## Decisions

### Resolve one base revision in a disposable checkout

Match the remote identity to the upstream repository, resolve the advertised ref, and verify one immutable commit in a disposable checkout.

**Rationale:** Workers inspect the same revision and the operator's checkout remains untouched even when its refs lag.
**Source:** [06-01-SUMMARY.md](06-01-SUMMARY.md) · [Live validation](06-FIRST-TARGET-VALIDATION.md)

### Keep screening, selection, and write authorization distinct

Scan the exact outbound payload locally and present it with its destination and ordered entry anchors before selection. Copy the exact raw statuses from parse output. Require a separate authorization after preview for the sealed selection.

**Rationale:** Operators can see the exact effect they would authorize, and the executor can reject drift from what was reviewed.
**Source:** [06-03-PLAN.md](06-03-PLAN.md) · [External review gap fixes](../../reviews/phase-06-external/GAP-FIX.md)

### Bind live evidence to its run and profile

Record the observed source revision independently and keep the adapted profile available for final payload and ledger screening. Replay archived evidence with the expected observed revision.

**Rationale:** An archived replay can check structure and built-in privacy rules. The private profile's additional rules are verified while the profile exists in restricted scratch.
**Source:** [06-03-PLAN.md](06-03-PLAN.md) · [06-VERIFICATION.md](06-VERIFICATION.md)

## Lessons

### Exercise the exact documented command

The original duplicate-search example omitted the structured output the fixture expected. The real CLI also applied a default result cap.

**Context:** The revised skill and the fixture share bounded structured command shapes. Controls exercise malformed output and the 99/100 result boundary. The live run exercised both state queries.
**Source:** [External review gap fixes](../../reviews/phase-06-external/GAP-FIX.md) · [Live validation](06-FIRST-TARGET-VALIDATION.md)

### Mutate the accepted real report one field at a time

A verdict field can stay green after its supporting command or payload proof is removed. A positive fixture alone misses that discrepancy.

**Context:** The gap round removed or relocated required rows in copies of the accepted ledger, repeated upstream mappings, and added contradictory selection states and a profile-specific privacy marker. The corresponding failing controls verified the revised guard.
**Source:** [06-02-SUMMARY.md](06-02-SUMMARY.md) · [External review gap fixes](../../reviews/phase-06-external/GAP-FIX.md)

### Check that each denial proves the named guard

Mutating a sealed approval demonstrates digest rejection. To demonstrate an independent field guard, the test must vary that field while preserving a valid digest and the other prerequisites.

**Context:** Pin the failure lane and assert its reason. This prevents one earlier guard from accidentally proving a later guard.
**Source:** [External review](../../reviews/phase-06-external/SUMMARY.md) · [External review gap fixes](../../reviews/phase-06-external/GAP-FIX.md)

## Patterns

### Use independent evidence when search indexing misses a known match

Complete both bounded state queries, then read the exact public issue when its identity is otherwise established.

**When to use:** An operator-nominated incident has a public reference that the lexical index omits. Keep the direct identity and state evidence separate from the query results.
**Source:** [06-03-SUMMARY.md](06-03-SUMMARY.md) · [Live validation](06-FIRST-TARGET-VALIDATION.md)

### Run an observable offline counterexample before a live check

Retain one passing baseline and one failing control for each consequential assumption. Preserve raw material in scratch and record only aggregate evidence.

**When to use:** A workflow makes a read-only, privacy, or preservation claim. A fake-only write demonstrates that the observer would detect a mutation. The real case can then remain read-only.
**Source:** [06-02-SUMMARY.md](06-02-SUMMARY.md) · [06-VERIFICATION.md](06-VERIFICATION.md)

## Surprises

### Fork issue numbers are a separate namespace

The ten expected fork issues had upstream numbers such as 5995 and 5798. Passing fork numbers to a flag that expects upstream numbers correctly reported absences.

**Impact:** The plan now derives the upstream numbers from the expected fork issues and the report requires distinct upstream mappings before it can pass.
**Source:** [06-03-PLAN.md](06-03-PLAN.md) · [Live validation](06-FIRST-TARGET-VALIDATION.md)

### A closed issue still yielded a meaningful draft

The nominated incident matched a closed issue and supported an upstream link. The absence of a fork mirror supplied a genuine fork draft for local PII screening.

**Impact:** The acceptance run exercised a real payload while preserving the incident log and both repositories' issue records.
**Source:** [06-03-SUMMARY.md](06-03-SUMMARY.md) · [Live validation](06-FIRST-TARGET-VALIDATION.md)
