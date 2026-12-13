---
phase: "07"
phase_name: "SQLite Intake and Duplicate Detection"
project: "Incedental"
generated: "2026-12-13"
counts:
  decisions: 3
  lessons: 3
  patterns: 3
  surprises: 2
missing_artifacts:
  - "07-UAT.md"
---

# Phase 07 Learnings — SQLite Intake and Duplicate Detection

## Decisions

### Base submission identity on caller evidence

Exclude the transport key and discovered Git provenance from caller identity. Preserve the accepted provenance and receipt on replay.

**Rationale.** JSON formatting and later Git HEAD changes can vary between retries even when the submitted evidence is identical.

**Source:** 07-01-SUMMARY.md

### Version the store and the receipt independently

The SQLite schema moved to v2 while the stored and public receipt format remained v1.

**Rationale.** A storage upgrade must preserve exact replay for existing clients and previously accepted submissions.

**Source:** 07-02-SUMMARY.md

### Establish match confidence and guidance applicability separately

A unique explicit reference can establish issue identity when the evidence is consistent. Independently check each guidance record against the submission coordinates and current output screening.

**Rationale.** One issue can cover multiple dependency versions while an individual workaround applies to a narrower range.

**Source:** 07-03-SUMMARY.md

## Lessons

### Count distinct linked issues after normalization

Equivalent repository URL spellings can yield multiple rows for one issue. Deduplicate by canonical issue ID before applying the contradiction check.

**Context.** Adding a second spelling of the same link caused conflicting target evidence to recur. Reverification covered the one-link case, its equivalent spellings, and a two-issue conflict.

**Source:** 07-VERIFICATION.md

### Preserve malformed explicit references as unresolved

Reject malformed references from matching and persist a pending result that can be replayed. Cover valid alternate spellings independently.

**Context.** An unmatched bracket raised an exception, an invalid port matched, and a valid clone URL with a trailing slash missed. A strong fingerprint could otherwise obscure the invalid explicit reference.

**Source:** 07-VERIFICATION.md

### Verify which package a console wrapper imports

Assert the import location for installed acceptance and explicitly use current worktree source for repository-suite runs that reuse a console wrapper.

**Context.** The root virtual environment loaded an older package and failed all three new acceptance tests. The disposable wheel check asserted its own package location.

**Source:** 07-04-SUMMARY.md

## Patterns

### Use a read snapshot before enrichment and recheck under the writer lock

Read schema identity and the stored receipt together in a short snapshot. Close it before Git discovery for new submissions, then recheck and resolve within the definitive writer transaction.

**When to use.** A retry should be cheap and stable, and multiple concurrent writers can observe the same recurrence. The stale-selection control checks that the test can detect a missed recheck.

**Source:** 07-01-SUMMARY.md, 07-02-SUMMARY.md, 07-VERIFICATION.md

### Exercise offline behavior through the installed entry point

Install the wheel into a disposable environment, verify its import path, and load fail-closed network and child-process controls before the application. Include a control that attempts a forbidden command.

**When to use.** An operator-facing promise depends on packaging, installed dispatch, and the absence of runtime access to remote tools.

**Source:** 07-04-SUMMARY.md, 07-VERIFICATION.md

### Execute the published CLI input examples

Read the fenced JSON examples from the README and exercise them against the CLI.

**When to use.** Agents and operators copy documented payloads directly, and schema or interface drift should fail acceptance.

**Source:** 07-04-SUMMARY.md

## Surprises

### Separate SQLite metadata reads could straddle an upgrade

Concurrent initialization exposed inconsistent schema identity during the preliminary read. Collecting the identity fields and receipt in one read transaction resolved the race.

**Impact.** The repaired case passed 20 forced repetitions as well as the plan gate.

**Source:** 07-02-SUMMARY.md

### A temporary directory inside Git invalidated the no-checkout control

An execution placed fixture paths inside a Git tree, which changed the provenance context of the supposed no-checkout case.

**Impact.** Verification reran from an isolated directory outside Git and the control passed.

**Source:** 07-VERIFICATION.md
