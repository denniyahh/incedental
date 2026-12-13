---
phase: "04"
phase_name: "Issue Template Renderer & Fail-Closed PII Guard"
project: "Incedental"
generated: "2026-12-10"
counts:
  decisions: 2
  lessons: 2
  patterns: 2
  surprises: 2
missing_artifacts:
  - "04-UAT.md"
---

# Phase 04 Learnings

## Decisions

### Render a complete scaffold

Render supported fields in order and preserve required checkbox metadata with options unchecked. Use the complete default scaffold for unsupported forms and return a safe error for escaped or unreadable paths.

**Rationale:** Unsupported grammar and unsafe reads need distinct outcomes. A partial scaffold can omit a required field.
**Source:** 04-02-PLAN.md, 04-02-SUMMARY.md

### Keep findings safe to display

Report safe rule metadata and a digest, and exit 2 on a finding.

**Rationale:** Callers need a verdict and enough metadata to identify the rule while keeping private paths out of diagnostics.
**Source:** 04-03-PLAN.md, 04-03-SUMMARY.md

## Lessons

### Decode outbound payloads before scanning

The plain scanner missed a private path in a JSON-escaped fork body. Decode keys and values in encounter order, preserving duplicates.

**Context:** The fork body is one outbound surface that the CLI checks. Collapsing duplicate keys would drop subjects before scanning.
**Source:** 04-04-SUMMARY.md

### Verify both sides of a read-error contract

Verify that the planned error type is importable from the renderer module and that the actual CLI path reports the read failure safely.

**Context:** Closing the gap took an export assertion and separate read-error and CLI cases.
**Source:** 04-VERIFICATION.md

## Patterns

### Prove a complete CLI path before expanding input coverage

Start with one supported form that exercises checkout containment, typed transformation, and JSON output through the renderer command.

**When to use:** Establish the CLI and library boundaries before adding grammar branches and fallback cases.
**Source:** 04-01-PLAN.md, 04-02-PLAN.md

### Pair each detector change with an opposite control

Check that native and escaped private paths trigger findings and that corresponding redacted inputs pass. Assert safe output and exit behavior through the CLI.

**When to use:** Changing path or credential matching, or the handling of encoded scan subjects.
**Source:** 04-04-SUMMARY.md, 04-VERIFICATION.md

## Surprises

### A filename extension changed the JSON verdict

Review found that identical complete JSON could receive different verdicts under `.json` and `.md`.

**Impact:** A filename-based boundary could bypass decoded scanning. The closure check exercises identical payloads under both names and a redacted control.
**Source:** 04-VERIFICATION.md

### Contractions affected YAML comment boundaries

Review found a parser edge case where a contraction affected recognition of a trailing comment.

**Impact:** The closure check covers both plain and quoted scalars so comment handling preserves the intended field value.
**Source:** 04-VERIFICATION.md
