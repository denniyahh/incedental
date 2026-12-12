# Incedental milestone retrospective

## Milestone v1.0 — Incedental v1

**Archived:** 2026-12-12
**Phases:** 7
**Plans:** 34
**Requirements:** 19 of 19 verified

### What was built

- A Python CLI with validated profiles, byte-preserving Markdown parsing, deterministic clustering, and atomic compare-and-swap status updates.
- Issue-form rendering, PII screening, an approved GitHub executor, and idempotent fork mirror discovery.
- A portable triage skill and an example profile verified through the first real target in read-only mode.
- Staged secret scanning and locked dependency audit workflows.

### What worked

- Negative controls against the normal CLI exposed missing guard coverage and verified that offline state comparisons detect real fixture changes.
- Signed commits tied suite evidence and independent reviews to the exact changed code.
- The #5321 read-only control proved the literal production search could find a known issue. Exact payload and ledger scans passed with the operator's configured private patterns.

### What took extra work

- A malformed search qualifier originally returned a successful empty response. The first-target run needed a known-positive control to distinguish search completion from usable search results.
- The evidence checker initially trusted PASS fields without requiring all command and payload proof. Mutating the accepted actual ledger exposed those gaps.
- Several generated planning fields needed reconciliation. The archive moved all seven phase directories, so historical verification fingerprints had to be rebound to their new paths after a byte-for-byte comparison against the pre-close snapshot.

### Patterns to retain

- Use one immutable upstream revision in disposable scratch. Exercise both positive and negative search controls when the result drives an absence decision.
- Keep scan, selection, sealed preview, and write authorization distinct. Verify each against the normal CLI or a precise offline fixture.
- Record live observations with the exact source revision, sanitized evidence, and explicit limits on what was exercised.

### Verification and cost observations

The final locked code suite passed 861 tests and 51 subtests with four opt-in skips. The milestone integration check passed five focused tests. Native Windows execution, a new hosted check run, and live GitHub writes were outside this archive validation. Model mix and session cost were not measured.

## Cross-milestone trends

| Milestone | Verified phases | Completed plans | Satisfied requirements |
|---|---:|---:|---:|
| v1.0 | 7 | 34 | 19 |

[Milestone audit](milestones/v1.0-MILESTONE-AUDIT.md)
