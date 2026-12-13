---
phase: "02"
phase_name: "Lossless Markdown Parser & Atomic Status Updater"
project: "Incedental"
generated: "2026-12-09"
counts:
  decisions: 6
  lessons: 4
  patterns: 4
  surprises: 2
missing_artifacts: []
---

# Phase 02 Learnings: Lossless Markdown Parser & Atomic Status Updater

## Decisions

### Preserve source bytes alongside logical lines

Split on LF only, keep original line bytes, and strip a leading BOM from first-line matching text only.

**Rationale:** The updater splices original byte lines and must preserve CRLF, the BOM, Unicode separators within lines, and a missing final newline.
**Source:** 02-01-PLAN.md, 02-01-SUMMARY.md

### Make anchors unique at the base-anchor level

Suffix repeated date-and-heading-hash anchors in encounter order, starting at `-2`.

**Rationale:** Different headings sharing the same truncated hash need distinct anchors just as repeated headings do.
**Source:** 02-02-SUMMARY.md, STATE.md

### End fields at unindented Markdown blocks

An unindented ATX heading, thematic break, or block quote ends a field without a preceding blank line. Ordinary unindented prose continues the field when no blank line is pending.

**Rationale:** The approved boundaries let the updater change just the Status line before a separate Markdown block and still refuse a genuinely multiline Status.
**Source:** 02-03-SUMMARY.md, 02-VERIFICATION.md, STATE.md

### Reject the whole batch on a status conflict

Both preview and write return zero applied updates and an empty diff when any update conflicts. Diff headers use the log basename.

**Rationale:** The preview reflects the write outcome and avoids exposing the full log path.
**Source:** 02-05-PLAN.md, 02-05-SUMMARY.md, 02-07-SUMMARY.md

### Make write intent explicit and preserve no-op metadata

Keep CLI dry run as the default, require library callers to pass `write` explicitly, and skip replacement when the planned bytes match the input.

**Rationale:** The later executor must choose whether to write, and skipping replacement preserves the inode on a no-op.
**Source:** 02-05-PLAN.md, 02-08-SUMMARY.md

### Guard replacement at the resolved target

Stage in the resolved target's directory, refuse multiply linked targets, and re-read target bytes and link count before replacement.

**Rationale:** Replacement preserves the symlink, would split hard links, and can overwrite an intervening edit. The re-read catches changes visible at that check. The workflow accepts the interval between the re-read and replacement without locking.
**Source:** 02-08-SUMMARY.md, 02-09-PLAN.md, 02-09-SUMMARY.md

## Lessons

### Include the zero-heading case in span tests

The first parser slice built one end index for an empty heading list, causing strict zip to raise. Pairing ends with actual starts gives an empty entry list.

**Context:** The full-suite run exposed the case through the profile size-cap test's empty log.
**Source:** 02-01-SUMMARY.md

### Make newline assumptions explicit in diff fixtures

A middle-line edit test unexpectedly got a no-newline marker because its unchanged EOF context lacked a final LF.

**Context:** Adding the final LF corrected the middle-line fixture, and the dedicated last-line case retained its exact marker assertion.
**Source:** 02-05-SUMMARY.md

### Validate update strings at the shared planner

The JSON loader rejects lone surrogates, and the shared planner also validates replacements for UTF-8 encodability, line breaks, and blank values.

**Context:** Phase 5's executor calls the planner directly and bypasses the updates-file validator. The shared check produces `invalid_new_status` on that route.
**Source:** 02-06-SUMMARY.md, 02-07-SUMMARY.md

### Report replacement separately from directory sync

Carry whether replacement already happened into the error report when directory sync fails.

**Context:** The injected post-replacement failure produced exit 1 with applied JSON and the new bytes already present. Callers need both the applied state and the durability error.
**Source:** 02-09-SUMMARY.md, 02-VERIFICATION.md

## Patterns

### Share fence classification between boundary consumers

Keep fence bodies and delimiters in the entry span while excluding fenced lines from heading and field-start discovery.

**When to use:** A parser must preserve literal Markdown examples while ensuring example headings and Status bullets never become write targets.
**Source:** 02-02-PLAN.md, 02-02-SUMMARY.md, 02-VERIFICATION.md

### Merge diagnostics by source line

Return line-numbered problems from the entry scan, then merge them with field validation problems before raising one input error.

**When to use:** Multiple passes detect independent, recoverable input problems and the caller needs a single ordered report.
**Source:** 02-03-SUMMARY.md

### Collect value metadata from the whole entry

Scan the heading and body for URLs and upstream references. Deduplicate URLs in encounter order and escape the configured repository once before building match patterns.

**When to use:** Downstream clustering needs references from both the heading and prose, scoped to the configured upstream repository.
**Source:** 02-04-PLAN.md, 02-04-SUMMARY.md

### Pair preservation checks with deliberate changes

Reassemble a synthetic byte fixture from spans, then omit a span as a control. Compare dry-run metadata and bytes with a write using the same updates, then replay the original expectation to exercise CAS refusal.

**When to use:** A test must establish that its fixture reaches the intended boundary and detects unintended mutations.
**Source:** 02-01-SUMMARY.md, 02-VERIFICATION.md

## Surprises

### A live append changed the real-log baseline

The December 6 read-only UAT found one more entry and one more upstreamed status than the plan expected. The appended entry accounted for both differences.

**Impact:** An independent dated-heading count and unchanged hash and mtime supported accepting the UAT at the observed snapshot.
**Source:** 02-UAT.md

### Shared-label diagnostic wording drifted

The verifier confirmed shared-label rejection during profile loading, but the emitted prefix differed from Plan 02-03's text.

**Impact:** The planned exact-wording assertion remained unmet. The synthetic control still confirmed exit 2 before log access, while the valid profile reached the missing-log error.
**Source:** 02-03-PLAN.md, 02-VERIFICATION.md
