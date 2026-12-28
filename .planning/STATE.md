---
gsd_state_version: "1.0"
milestone: v1.1
milestone_name: Dependency Incident Management MVP
current_phase: "09.1"
current_phase_name: Test Suite Health
status: planning
stopped_at: Phases 09.1 and 09.2 saved with context, ready to plan Phase 09.1
last_updated: "2026-12-28T06:39:26.753Z"
last_activity: 2026-12-28
last_activity_desc: Triaged 32 open issues, closed 21, saved Phases 09.1 and 09.2 with context
state_head: ee8ed67f7903e00b9c69a3f75530a3665e7edb0b
progress:
  total_phases: 9
  completed_phases: 3
  total_plans: 17
  completed_plans: 17
  percent: 33
---

# Project State

## Project Reference

See: .planning/PROJECT.md (updated 2026-12-24)

**Core value:** Turn noisy, append-only incident logs into verified, deduplicated, PII-free upstream GitHub issues and idempotent fork mirrors with zero accidental mutations or leaks.
**Current focus:** Phase 09.1 — Test Suite Health

## Current Position

Phase: 09.1 — Test Suite Health
Plan: Not started
Status: Ready to plan
Last activity: 2026-12-28 — Triaged 32 open issues, closed 21, saved Phases 09.1 and 09.2 with context


## Performance Metrics

**Velocity:**
- Total plans completed: 51
- Average duration: - min
- Total execution time: 0.0 hours

**By Phase:**

| Phase | Plans | Total | Avg/Plan |
|-------|-------|-------|----------|
| 01 | 9 | - | - |
| 02 | 9 | - | - |
| 03 | 3 | - | - |
| 04 | 4 | - | - |
| 04.1 | 3 | - | - |
| 05 | 3 | - | - |
| 06 | 3 | - | - |
| 7 | 4 | - | - |
| 8 | 7 | - | - |
| 09 | 6 | - | - |

**Recent Trend:**
- Last 5 plans: none yet
- Trend: -

*Updated after each plan completion*
**Per-Plan Metrics:**

| Plan | Duration | Tasks | Files |
|------|----------|-------|-------|
| Phase 01 P01 | ~1h | 3 tasks | 8 files |
| Phase 01 P02 | 4 min | 2 tasks | 5 files |
| Phase 01 P03 | 6min | 2 tasks | 2 files |
| Phase 01 P04 | 5min | 2 tasks | 2 files |
| Phase 01 P05 | 6min | 2 tasks | 2 files |
| Phase 1 P06 | 2min | 2 tasks | 2 files |
| Phase 1 P07 | 3min | 2 tasks | 2 files |
| Phase 1 P08 | 4min | 2 tasks | 2 files |
| Phase 02 P01 | 5 min | 2 tasks | 8 files |
| Phase 02 P02 | 3 min | 2 tasks | 2 files |
| Phase 2 P03 | 5 min | 2 tasks | 2 files |
| Phase 02 P04 | 3 min | 2 tasks | 2 files |
| Phase 02 P05 | 3 min | 2 tasks | 6 files |
| Phase 02 P06 | 4 min | 2 tasks | 2 files |
| Phase 02 P07 | 3min | 2 tasks | 2 files |
| Phase 02 P08 | 3 min | 2 tasks | 3 files |
| Phase 02 P09 | 3min | 2 tasks | 3 files |
| Phase 08 P01 | 20 min | 1 tasks | 5 files |
| Phase 08 P02 | 20min | 1 tasks | 6 files |
| Phase 08 P03 | 12min | 1 tasks | 5 files |
| Phase 08 P04 | 14min | 1 tasks | 4 files |
| Phase 08 P05 | 12 min | 1 tasks | 3 files |
| Phase 08 P06 | 12min | 1 tasks | 4 files |
| Phase 08 P07 | 18 min | 1 tasks | 4 files |

## Accumulated Context

### Decisions

Decisions are logged in PROJECT.md Key Decisions table.
Recent decisions affecting current work:

- [Phase 06] Resolve a single upstream commit in a disposable checkout for all verification workers.
- [Phase 06] Inspect the exact screened payload and ordered entry anchors before selection. Authorize writes separately after preview.
- [Phase 06] Verify live payload and evidence privacy with the selected profile. Preserve the incident log and remote state during first-target validation.

- [Phase 05] The producer seals the exact status label, selected anchors, destinations, and approved payloads. Unbound envelopes need a fresh approval and digest.
- [Phase 05] The executor records GitHub intent before writes, verifies recovery identities, and checkpoints clusters in approved order.
- [Phase 05] Live GitHub permissions and first-target validation are Phase 6 work. [Phase 05 verification](milestones/v1.0-phases/05-github-cli-wrapper-plan-executor-unified-cli/05-VERIFICATION.md)

- [Phase 04.1]: Use staged Gitleaks scanning and preserve existing Git hook configuration.
- [Phase 04.1]: Advisory findings are successful only after complete lock coverage is verified. CI runs the wrapper with managed Python 3.15.2.
- [Phase 04.1]: Dependabot alerts are enabled. The default branch will activate the weekly GitHub Actions updates after landing.

- [Phase 02]: The operator approved unindented headings, thematic breaks, and block quotes as field boundaries even without a blank line (D-19).

- [Init]: Zero-dependency Python `>=3.15` stdlib CLI managed with `uv` + `uv_build`, delegating GitHub operations to authenticated `gh` CLI
- [Init]: JSON profiles instead of YAML to keep `[project.dependencies]` empty
- [Init]: Optional `fork_repo` with idempotent mirror detection and dry-run by default (`--write` gate)
- [Phase 01]: Ruff excludes .planning/: ruff 0.17 formats Python blocks in Markdown, which put GSD planning docs under the ruff format --check code gate
- [Phase 01]: Usage errors exit 1 via an ArgumentParser subclass; -h/--help keeps stdout and exit 0
- [Phase 01]: Unreadable profile exits 1 (cannot read: strerror); non-UTF-8 and malformed JSON exit 2 with one D-14 line
- [Phase 01]: load_profile stops at the first JSON syntax error (D-13); Plans 03-05 add collect-all validation at the same function
- [Phase 01]: Profile schema problems are ordered: root type, duplicate keys, unknown keys, missing required keys, then per-key type/empty-string problems in schema order
- [Phase 01]: Duplicate JSON keys are recorded by an object_pairs_hook and reported, never raised from the hook, keeping collect-all reporting
- [Phase 01]: Format checks run only on values of the right type, so a wrong-type value yields one problem, not two
- [Phase 01]: Field-role names match FieldRole values by exact code point; unknown roles in document order, then missing required roles
- [Phase 01]: re.compile OverflowError (oversized repeat count) is reported as an invalid regular expression, like re.error
- [Phase 01]: pii_patterns compile errors report index and position only ('pii_patterns[i]: does not compile at position N'); re.error.msg dropped because it quotes pattern fragments. Decided via devflow_ask by triage:jev (option position-only), commit ec7e3b8; supersedes 01-04-PLAN must_have wording.
- [Phase 01]: Unexpandable ~user in log_path/local_checkout is a profile problem ('{key}: cannot expand ~ to a home directory'), not a crash
- [Phase 01]: issue_template containment is lexical at load; Phase 4 render-template must resolve(strict=True) both paths and re-check containment (T-1-16)
- [Phase 1]: 01-06: profile nesting and int-digit-limit errors exit 2 as '(root): JSON nesting is too deep' / '(root): integer literal is too long'; deeply nested pii_patterns report 'does not compile'
- [Phase 1]: 01-07: kept ruff PEP 758 form 'except RuntimeError, ValueError:' over plan's parenthesised form (format gate wins)
- [Phase 1]: 01-08: CR-01 closed by catching int() ValueError in _parse_version, not by bounding VERSION_PATTERN
- [Phase 1]: 01-08: FutureWarning from re.compile promoted to a pattern problem so the verdict ignores warning filters
- [Phase 02]: A leading U+FEFF is stripped from line 1 matching text only; line bytes keep it so reassembly stays byte-exact
- [Phase 02]: 02-02: duplicate-anchor suffix counter keyed on base anchor (date:hash), so anchors stay unique even on an 8-hex collision
- [Phase 02]: 02-02: fence opener/closer lines are fenced (never headings or field starts) but stay in the entry span
- [Phase 2]: 02-03: blank line = spaces/tabs only; scan and field problems raised together in line order; shared-label check precedes decoding
- [Phase 02]: 02-04: _upstream_refs takes the regex-escaped repo; parse_log escapes profile.upstream_repo once
- [Phase 02]: 02-04: a JSON Version value that is not an object gives null package and norm
- [Phase 02]: apply-status: any conflict empties the dry-run plan (applied_count 0, empty diff); diff headers use the log basename only
- [Phase 2]: load_updates reuses config._ProfileObject and _json_type_name by import, so duplicate-key semantics are not forked
- [Phase 02]: 02-07: duplicate_anchor counts any earlier update with the same anchor, even one that itself conflicted; detail names the first index
- [Phase 02]: 02-07: plan_status_updates validates new_status itself (lone surrogate gives invalid_new_status) because Phase 5 execute bypasses the --updates loader
- [Phase 02]: 02-08: apply_status_updates takes write as a required keyword, so library callers choose dry run or write explicitly
- [Phase 02]: 02-08: --write skips the replace when the planned bytes equal the bytes read (same inode)
- [Phase 02]: Plan 09: pre-replace re-read compares bytes first (stale_file), then st_nlink (hard_links)
- [Phase 02]: Plan 09: only a directory fsync failure after os.replace sets LogWriteError.replaced
- [Phase 08]: Only verified private v1/v2 rollback-journal stores enter lookup; lookup never initializes or migrates a store.
- [Phase 08]: Any 32-row lookup-source overflow remains non-actionable and returns candidates rather than match or no_match.
- [Phase 08]: A decision is authoritative only with maintainer attribution, explicit offline attestation, and a specific HTTPS statement locator; general locators and inference remain leads.
- [Phase 08]: Immutable decision and guidance scope snapshots are separate from live ID-backed bindings invalidated by delete, update, or replacement.
- [Phase 08]: A scope constrains only recorded dimensions: exact recorded versions and revisions are required, safe extra coordinates are allowed, and unconstrained rows require explicit independence.
- [Phase 08]: Explicit applicable change relationships retire only linked statements from the active policy while preserving the full timeline; compatible statements display the greatest append sequence.
- [Phase 08]: Lookup uses the strict policy scope predicate before confirmation while Phase 07 intake retains version_applies until Plan 08-04 integrates policy receipts.
- [Phase 08]: Schema 2 is emitted only for policy_snapshot or prior_decision receipts; unaffected schema-1 shapes and bytes remain unchanged.
- [Phase 08]: Material reassessment requires complete structured corroboration plus authoritative prior policy; target, code, title, or prose alone cannot ground it.
- [Phase 08]: Optional workaround content is omitted when screened; rejected required provenance yields a non-suppressing redacted snapshot.
- [Phase 08]: Search inspection projects only stable displayed IDs and screened target coordinates; private caller and receipt content never enters its predicate.
- [Phase 08]: Issue history cursors bind issue identity and append generation to a chronological keyset so later backdated events require a fresh traversal.
- [Phase 08]: Observation inspection keeps immutable accepted_result separate from current live policy.
- [Phase 08]: Project identity is briefing context only; dependency authority comes exclusively from each supplied dependency tuple.
- [Phase 08]: Briefing includes only live applicable sourced policy; conflicts retain dated review sources but withhold disputed actions.
- [Phase 08]: Optional briefing is context only; a concrete clue always triggers check before substantial diagnosis.
- [Phase 08]: Unavailable handoffs keep only safe status, an allowlisted reason, and a later successful observation ID.
- [Phase 08]: Installed read and decision commands deny child processes; fixture Git is permitted only for controlled log provenance.
- [Phase 09]: [auto] Publish the approved Phase 09 planning records — The prior session's handoff remains local under GSD session ownership.
- [Phase 08]: [auto] Preserve the local pause and sync the reviewed product tree — PR #44 merged as 57ff196. The workspace takes the merged test configuration, retains its project files, and carries the approved Phase 09 context.
- [Phase 09]: [auto] Use the isolated DevFlow planning base — DevFlow #556 rejects the padded roadmap heading. Normalize only the detailed heading on the planning branch to preserve the workspace base and approved decisions.
- [Phase 09]: [auto] Research before drafting plans — Verify existing SQLite, decision-policy, and GitHub reconciliation behavior against the approved Phase 09 context.
- [Phase 09]: [auto] Continue deterministic planning — The Phase 09 context puts Jev and model-driven review in Phase 11. Existing Phase 09 requirements cover deterministic CLI, SQLite, and GitHub operations.
- [Phase 09]: Operator approved operator-issued local grants for immediate fixes — The CLI verifies an expiring grant from a trusted operator-side registrar, scoped to the local issue, canonical repository, and immediate remediation. A caller-supplied actor/reference is audit evidence and grants no authority.
- [Phase 09]: Operator DevFlow decisions confirmed by denniyahh — Research first, continue deterministic planning without an AI specification, and require an operator-issued local task grant for immediate remediation.
- [Phase 09]: [auto] Use ensure-issue with operator policy and all-state typed inventory — The context delegates command spelling and representation; this uses the SQLite action store and preserves issue-only behavior for existing callers.
- [Phase 09]: [auto] Use an installed operator runbook for grant issuance, inspection and revocation — Operators need a reproducible path that keeps grant management outside the agent CLI.
- [Phase 09]: [auto] Separate prepared intent from atomic dispatch ownership — Only a provably unsent operation can safely resume dispatch after interruption.
- [Phase 09]: [auto] Bind publication to verified evidence and explicitly publishable observation text — A clean PII scan cannot establish permission to disclose private diagnostics.
- [Phase 09]: [auto] Run the complete installed acceptance module — The previous name filter omitted grant, deferred-route and interruption controls.
- [Phase 09]: [auto] Claim each eligible investigation atomically after complete duplicate checks — Concurrent reports must share one reproduction and rejected or unresolved candidates must start none.
- [Phase 09]: [auto] Execute waves sequentially in the phase worktree because the GSD fork-base check found HEAD diverges from origin/HEAD.
- [Phase 09]: [auto] Resolve the sole current task grant from the trusted store because caller-supplied identifiers must not select remediation authority.
- [Phase 09]: [auto] Keep dispatching and pending reconciliation recovery-only because another send after an uncertain result could create a duplicate.
- [Phase 09]: DevFlow question 18f60790c654bebc: operator denniyahh chose Fix all gaps for installed ensure-issue novel publication and reconciliation coverage. Continue in the existing phase worktree.
- [Phase 09]: DevFlow 18f30b487c24b3e0: Jev auto-answered Verify all open threats for ASVS L1 security verification.
- [Phase 09]: DevFlow 18fc0ba761921f0c: operator denniyahh chose Fix both blocking controls for T-09-08 and T-09-09. Keep the enforcement gate active.,
- [Phase 09]: DevFlow 18fe0d2097a86106: operator denniyahh retained Plan 09-05 authority for reconciliation reads. Report sealed state locally without grant, deny remediation, and reconcile the recorded operation only after grant renewal without another POST.
- [Phase 11.1]: [auto] Placed the issue #66 hardening work at Phase 11.1, before the Phase 12 cutover, so its external review covers what Phases 10 and 11 add to publication. The next phase stays 10.
- [Phase 09.2]: Operator approved Phases 09.1 and 09.2 before Phase 10 and approved the breaking change for issue 5: with fork_repo set, a missing fork_labels.default is a load error, and an explicit empty list means no default labels.

### Pending Todos

None yet.

### Blockers/Concerns

None yet.

### Quick Tasks Completed

| # | Description | Date | Commit | Directory |
|---|-------------|------|--------|-----------|
| 261204-row | Fix phase-1 external review defects in config.py and cli.py | 2026-12-04 | 0e1f4aa | [261204-row-fix-phase-1-external-review-defects-in-c](./quick/261204-row-fix-phase-1-external-review-defects-in-c/) |
| 261210-l23 | Address scanner review findings | 2026-12-10 | 99d55b0 | [261210-l23-address-scanner-review-findings](./quick/261210-l23-address-scanner-review-findings/) |
| 261210-lx5 | Require regular PII input at open | 2026-12-10 | 30b08f3 | [261210-lx5-require-regular-pii-input-at-open](./quick/261210-lx5-require-regular-pii-input-at-open/) |
| 261210-n2e | Scan Markdown prose containing nonfinite tokens | 2026-12-10 | 073d257 | [261210-n2e-scan-markdown-prose-containing-nonfinite](./quick/261210-n2e-scan-markdown-prose-containing-nonfinite/) |
| 261213-if4 | Fix intake reference identity, recurrence and platform path checks (#37) | 2026-12-13 | 8235688 | [261213-if4-fix-incedental-37-intake-matching-and-va](./quick/261213-if4-fix-incedental-37-intake-matching-and-va/) |
| 261214-lgv | Fix the six Phase 08 lookup findings in #40 | 2026-12-14 | fad8b6e | [261214-lgv-fix-phase-08-lookup-verification-finding](./quick/261214-lgv-fix-phase-08-lookup-verification-finding/) |
| 261214-pb7 | Fix Phase 08 external code review gaps | 2026-12-14 | 2f50c67 | [261214-pb7-fix-phase-08-external-code-review-gaps](./quick/261214-pb7-fix-phase-08-external-code-review-gaps/) |
| 261214-prc | Fix Phase 08 decision scope and retirement | 2026-12-14 | 72155e2 | [261214-prc-fix-phase-08-decision-scope-and-retireme](./quick/261214-prc-fix-phase-08-decision-scope-and-retireme/) |

### Roadmap Evolution

- Phase 4.1 inserted after Phase 4: Supply-chain scanning: gitleaks pre-commit, pip-audit on push/PR and weekly, grouped weekly Dependabot for github-actions, each scanner proven with a planted control
- Phase 11.1 inserted after Phase 11: Publication Hardening: issue #66 findings and a fresh external review of the whole publication path, before the Phase 12 cutover and the v1.1 release
- Phase 09.1 inserted after Phase 9: Test Suite Health: issues 6, 12, 38, 45, 46 and 70, tests only
- Phase 09.2 inserted after Phase 9: Profile Loading Fixes: issues 2, 3, 4 and 5

## Deferred Items

Items acknowledged and deferred at milestone close, most recent first:

| Category | Item | Status | Deferred At | Milestone |
|----------|------|--------|-------------|-----------|
| *(none)* | | | | |

## Session Continuity

Last session: 2026-12-24T18:42:05.477Z
Stopped at: Phases 09.1 and 09.2 saved with context, ready to plan Phase 09.1
Resume file: None

## Operator Next Steps

- Review Phase 07 verification and validation before closeout.
