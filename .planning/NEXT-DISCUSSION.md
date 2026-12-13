# Incedental handoff for the next discussion

**Checkpoint:** 2026-12-12\
**Workspace:** `/var/home/denniyahh/Github/incedental`\
**Status:** v1.0 planning milestone archived. GSD is awaiting the next milestone.

## Start the next discussion

> Read `.planning/NEXT-DISCUSSION.md` in Incedental. Help me choose the next scope, starting with whether to replace the legacy GSD incident-tracking workflow and which branch should be the integration baseline. Explain the tradeoffs and settle the scope before starting implementation or a new milestone.

Once the scope is agreed, use `$gsd-new-milestone` directly to define the next milestone. The installed GSD version can give a first-phase hint after an archive despite the archived milestone and completed state. [Known routing issue](https://github.com/open-gsd/gsd-core/issues/6176)

## Repository and review state

| Ref | Verified tip | State |
|---|---|---|
| Local and remote `main` | `f0e22152bdd41102d82d0d3968d2b43a551aae1b` | Full v1 implementation and GSD archive from [PR #34](https://github.com/denniyahh/incedental/pull/34), plus setup-uv 10.4.2 from [PR #35](https://github.com/denniyahh/incedental/pull/35). |
| `origin/develop` | `fa4a39fc1b4b9b04323ac80d07c160e2e0eeef9c` | GitHub default branch. Includes the Dependabot bump from [PR #25](https://github.com/denniyahh/incedental/pull/25). Several v1 runtime and skill files differ from main. |
| `origin/workspace/denniyahh` | `302c41c007d8e00d3f1603f643a2c437a0d86e1c` | Existing GSD planning branch. The repository's current DevFlow configuration still names it as the phase base. |

All three PRs are merged. GitHub showed zero open PRs at this checkpoint. The local checkout is on `main`, with one registered worktree. The previous feature and scratch branches were cleaned up. The original feature history and the setup-uv PR branch are recoverable from the local bundles under `.git/branch-backups/`. Pre-existing untracked MemPalace staging and older phase notes remain local.

Choose where future work should land before syncing the branches. Review the app/runtime diff and planning ownership first. Merging branches wholesale would carry their divergent history and possibly bring planning files onto the wrong branch.

## What was verified

- The archived milestone passed its audit with **7 phases, 34 plans, and 19 requirements**. The current open-artifact audit found zero items. [Milestone record](MILESTONES.md) · [Milestone audit](milestones/v1.0-MILESTONE-AUDIT.md)
- The exact PR #35 head passed the locked suite with **861 tests, four opt-in skips, and 51 subtests**. The post-merge dependency audit passed on `f0e2215`. [Hosted audit](https://github.com/denniyahh/incedental/actions/runs/48989253239)
- Direct checks of the archived verification reports at current `main` showed six passing. Phase 04.1's fingerprint is stale after PR #35 changed the covered workflow's setup-uv pin. The new hosted audit passed. Keep the milestone-time evidence distinct from the current covered-file fingerprint. [Phase 04.1 report](milestones/v1.0-phases/04.1-supply-chain-scanning-gitleaks-pre-commit-pip-audit-on-push/04.1-VERIFICATION.md)
- The Phase 06 live read-only run used a pinned disposable checkout, found closed issue #5321 with the corrected search, verified ten existing fork mirrors, and screened the exact draft and report with zero findings. It preserved the log and target GitHub records. [Live ledger](milestones/v1.0-phases/06-portable-5-stage-agent-skill-first-target-validation/06-FIRST-TARGET-VALIDATION.md) · [Phase 06 verification](milestones/v1.0-phases/06-portable-5-stage-agent-skill-first-target-validation/06-VERIFICATION.md)

The GSD archive is labeled v1.0. The application package version is still 0.1.0.

## Migration decision for the next discussion

**Suggested first slice:** replace the legacy manual GSD incident-tracking workflow. Keep the existing phase, requirement, verification, and milestone archive readable while deciding whether broader planning replacement belongs in a later scope.

- Incedental already parses and clusters a private Markdown ledger, screens drafts, looks up upstream and fork issues, previews approved actions, and applies guarded status changes. Its current CLI has no incident intake command. [CLI specification](../docs/SPEC.md#4-cli-interface-incedental)
- The source ledger is `~/.config/agents/gsd-manual-fix-incidents.md`. A disposable shadow copy matched the original bytes, parsed entries, anchors, upstream references, and cluster JSON. That read-only observation counted **241 entries, 42 pre-linked, and 176 open unlinked clusters**. Capture fresh counts at cutover because the log grows.
- The current agent operations rule directs manual GSD artifact corrections to that legacy path, and the harness retrospective also reads it. Both need a coordinated change if Incedental becomes the intake owner.
- The prior recommendation is to build a small validated intake command, test repeated and concurrent append/status operations, rehearse a byte-preserving import, then switch the capture policy and profile together to a single writer. Retain the legacy ledger as a restricted historical snapshot.
- Before switching log paths, inventory sealed approvals and recovery journals and reconcile unfinished effects against the original log. Validate the new copy with contemporaneous parsed parity and a known-positive read-only search. After the switch, use a separately authorized link-only smoke case to check exactly one local status update.

**Decide first:** incident intake and triage only, or a broader replacement for GSD's project-planning artifacts? Where should future product changes merge? Who should own the single writer, and what rollback and observation window should the cutover use?

The migration remains a proposal. The only migration exercise performed was the disposable read-only shadow copy.
