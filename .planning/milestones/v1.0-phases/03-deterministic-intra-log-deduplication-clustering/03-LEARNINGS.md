---
phase: "03"
phase_name: "Deterministic Intra-Log Deduplication & Clustering"
project: "Incedental"
generated: "2026-12-09"
counts:
  decisions: 3
  lessons: 3
  patterns: 3
  surprises: 2
missing_artifacts:
  - "03-UAT.md"
---

# Phase 03 Learnings: Deterministic Intra-Log Deduplication & Clustering

## Decisions

### Partition parsed references before status

A configured upstream reference makes an entry pre-linked regardless of status. Only unlinked open entries qualify for grouping. Incomplete component or artifact keys stay singleton.

**Rationale:** A reference already routes the incident for review, and missing grouping information provides no evidence of recurrence.
**Source:** 03-CONTEXT.md, 03-01-PLAN.md, 03-VERIFICATION.md

### Use membership anchors for cluster identity

Derive IDs from sorted parser anchors. Changing membership can change the ID. Appending an unrelated incident leaves existing IDs intact.

**Rationale:** Stable membership IDs can flow into review without depending on display order or hash randomization.
**Source:** 03-CONTEXT.md, 03-02-SUMMARY.md

### Use the newest member's own version for priority

Choose the newest date and then the later source line on a tie. Set the hint only when that member's known numeric version is strictly below the threshold.

**Rationale:** The hint describes the newest observation. Falling back to an older member's version would misrepresent it. Threshold changes preserve membership and IDs.
**Source:** 03-CONTEXT.md, 03-03-SUMMARY.md, 03-VERIFICATION.md

## Lessons

### Separate checkout metadata from symptom words

Remove component and artifact tokens using normalized inputs, and mask matching references before lexical scoring.

**Context:** A branch named `cursor-rollback` erased those symptom words from one entry when scoring subtracted its raw artifact. Conversely, a third checkout could introduce shared tokens through a line suffix or closing wrapper. Paired cases verified both directions.
**Source:** ../../reviews/03-external-review.md, 03-VERIFICATION.md

### Treat a final reviewer report as the evidence boundary

Record the provider, exit status, reviewed revision, and reproducible cases. Verify behavioral claims independently before citing them.

**Context:** The interrupted DeepSeek run produced probes without a final report. Claude's tool-disabled run claimed tests it could not have run. Local probes settled the reported grouping cases.
**Source:** ../../reviews/03-external-review.md

### Use one supported RED report per behavior slice

Give each slice its own plan ID and produce a singular JUnit assertion failure. Require the explicit positive classifier verdict as well as exit zero.

**Context:** The installed executor checks test-before-implementation within the plan scope. A wrong-target control returned `INVALID_RED` with an exit code of zero, so an exit-code check alone would miss it.
**Source:** 03-VALIDATION.md, 03-01-SUMMARY.md, 03-02-SUMMARY.md, 03-03-SUMMARY.md

## Patterns

### Cross lexical boundaries with both expected outcomes

Check ordinary quotes and inline code, standalone and label-adjacent, in headings and summaries. Run each case with a path alone and with genuine recurrence text.

**When to use:** A scanner must remove incidental evidence while preserving meaningful words. Turning off masking should fail the path-only cases, and dropping all text should fail the recurrence cases.
**Source:** 03-REVIEW-FIX.md, 03-VERIFICATION.md

### Verify local boundaries with deliberate calls

Pair the legitimate configured-read path with explicit calls to the file, subprocess, and socket guards. Match the expected diagnostic for each.

**When to use:** A local command consumes incident data. Separate controls for `os.open`, `io.open`, and `builtins.open` distinguish the APIs reached by the guard.
**Source:** 03-01-PLAN.md, 03-01-SUMMARY.md, 03-REVIEW-FIX.md

### Test the bridge in connected-component grouping

Include an A–B and B–C recurrence pair, an unrelated case from the same bucket, and a run with B removed.

**When to use:** Union-Find intentionally groups qualifying paths transitively. Removing the bridge verifies that the endpoints did not qualify directly.
**Source:** 03-02-PLAN.md, 03-02-SUMMARY.md

## Surprises

### Passing tests missed a label next to a quote

The phase verifier reproduced a false merge when `artifact:` touched the opening quote, although the focused review's standalone quote cases passed.

**Impact:** The scanner boundary fix required distinct heading and summary cases. The regression matrix now covers both positions and both evidence outcomes.
**Source:** 03-REVIEW-FIX.md, 03-VERIFICATION.md

### A relative directory can look like prose

An unrooted checkout directory can contain the words ` at `, which also introduce a path in an ordinary sentence.

**Impact:** The masking rule uses explicit boundaries and treats a one-word prefix as part of a fully matching unrooted path. The spaced-directory and genuine-recurrence controls pin that choice.
**Source:** ../../reviews/03-external-review.md, 03-VERIFICATION.md
