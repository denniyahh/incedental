---
phase: "09"
fixed_at: "2026-12-24"
review_path: 09-REVIEW.md
findings_in_scope: 8
fixed: 8
skipped: 0
status: all_fixed
---

# Phase 09 — Code review corrections

The review at `21fe114` identified eight findings. The corrections below reference GitHub issue #48. The SQLite concurrency correction separately references issue #49.

## Fixed Issues

### CR-01: Normal `ensure-issue` blocks sealed recovery and confirmed effects after grant loss

**Commits** — `9075834`, `c8100ba`. Denniyahh chose to retain the current-grant requirement for remote recovery reads in DevFlow question `18fe0d2097a86106`. Without the grant, a confirmed effect is returned from SQLite with remediation denied. A pending operation tells the operator that renewing authority reconciles the recorded operation and never reposts it. Independent re-review of all four focused controls passed at `c8100ba`.

### CR-02: Outbound factual claims are never compared with trusted verification facts

**Commits** — `d09f50b`, `a5b9d2c`, `637f1a0`. Rendering compares exact affected coordinates and expected and actual behavior with the selected completed claim. A generated near-match and a separate older-claim control passed.

### CR-03: Failed verification abandonment is rolled back with the error

**Commits** — `d09f50b`, `a5b9d2c`. Abandonment commits before the error is surfaced. The unchanged generation stays held, and material evidence changes can form a new claim.

### CR-04: Reusing one remote issue for two local issues silently loses the second audit record

**Commit** — `d09f50b`. Reuse IDs include the local issue, and returned replay success requires matching persisted action and effect records.

### CR-05: Attribution fields outside the configured Markdown section can authorize remediation

**Commit** — `d09f50b`. Required attribution keys are scoped by Markdown heading level. Duplicate sections and keys fail closed.

### CR-06: Applicable released-fix policy is ignored when the candidate is a closed issue

**Commit** — `d09f50b`. Applicable fixed coverage now takes precedence over the generic closed-issue hold.

### WR-01: Installed-effect tests do not enforce the executable they claim to allow

**Commit** — `d09f50b`. The fixture verifies that PATH resolves the permitted simulated GitHub executable.

### WR-02: Generality without instantiation — `TrustedVerifier.preflight` is a public but ignored seam

**Commit** — `d09f50b`. The trusted verifier supplies its identity, and the production pipeline owns preflight.

## SQLite sidecar correction

Commits `d504a03` and `a5b9d2c` use one optional journal metadata snapshot in both openers. The causal tests cover normal journal disappearance and retain the present-file metadata checks.
