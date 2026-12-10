# Phase 05 — GitHub CLI Wrapper, Plan Executor & Unified CLI

**Gathered** 2026-12-10
**Status** Ready for planning

<domain>

## Phase boundary

Implement GHUB-01 through GHUB-03. Detect existing fork mirrors across open and closed issues, preview approved cluster actions, and execute them with explicit write authorization, outbound PII checks and per-cluster log updates.

</domain>

<decisions>

## Implementation decisions

The operator delegated these four choices to Codex.

- **D-48 — Recover partial writes.** Before sending a create or comment, persist an intent with a stable opaque operation ID. Include that ID in the approved and PII-scanned outbound body as a recovery marker. Serialize executions for the same approval on the local machine. On retry, verify the recorded remote URL or locate the marker in the intended repository and, for a comment, on its intended issue. A single matching operation permits resumption at the next unfinished step. If a request may have succeeded and its result cannot be established, stop and report the unresolved operation. An empty lookup after a timeout cannot authorize a second post. Record each confirmed remote result before proceeding and use the atomic status updater for the final cluster checkpoint.
- **D-49 — Resolve fork mirrors conservatively.** Collect distinct fork issue URLs across all result pages and states using exact upstream references and digit boundaries. Reuse a unique match. Multiple matches block the cluster and the receipt lists the candidates for operator resolution. A failed or incomplete listing cannot establish that a mirror is missing.
- **D-50 — Bind approval to its targets.** The approved plan identifies the upstream repository, optional fork, and local log destination and binds the selected clusters, actions, outbound payloads and expected entry statuses. Validate against the loaded profile and current entries before the first mutation. A changed destination or material change to the approved action requires renewed approval. Unrelated appended entries are permitted when the selected anchors and expected statuses still match. Keep local path identity out of remote payloads. Scan the exact outbound strings before sending.
- **D-51 — Stop the batch on failure.** Preflight the entire approved batch before the first write. Process clusters in approved order. At the first execution failure, keep earlier checkpoints and report completed, partially applied, failed and unattempted work distinctly, with a nonzero exit. Reconciliation of recorded effects precedes any further writes on retry.

</decisions>

<canonical_refs>

## Canonical references

- `.planning/ROADMAP.md` Phase 5 and `.planning/REQUIREMENTS.md` GHUB-01 through GHUB-03 define acceptance.
- `docs/SPEC.md` sections 2, 4 and 5 define the approval and mutation boundaries.
- `.planning/research/ARCHITECTURE.md` sections 5–7 provide the mirror, status-update and executor JSON examples.

</canonical_refs>

<code_context>

## Existing code

Use the loaded profile from `src/incedental/config.py`, the logical string scanner in `src/incedental/pii.py`, and the status planning and atomic write functions in `src/incedental/parser.py`. Wire both commands through `src/incedental/cli.py`.

</code_context>

<specifics>

## Acceptance examples

Simulate a remote create succeeding before its response is recorded. A retry with one verified marker finishes the log update with zero further creates. Repeat for an evidence comment. Exercise zero and multiple matches after an ambiguous outcome, two fork mirrors referencing the same upstream issue, changed targets, and a second-cluster failure in a three-cluster batch.

</specifics>

<deferred>

No additional capabilities were proposed.

</deferred>
