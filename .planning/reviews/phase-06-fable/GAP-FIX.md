# Phase 06 Fable review gap fixes

**Tracking:** [Issue #33](https://github.com/denniyahh/incedental/issues/33)
**Reviewed tip:** `63a9d1b`
**Signed fix:** `b3b6cf43ac8e18022b90ce409aef5fafe13eaa8a`

| Finding | Disposition |
|---|---|
| H1 · Duplicate search | The skill passes one screened keyword as the sole query argument. The fake CLI rejects the combined qualifier and keyword. The real closed search returned 16 results, including #5321 exactly once. The open query returned eight results. Both stayed below the 100-row cap. |
| M7 · Inherited Git state | The fixture removes inherited `GIT_*` variables before setting its isolated configuration. A paired control uses a disposable outer repository, observes the old leak, and verifies the corrected inner repository and unchanged outer state. |
| M5 · Preview and write checks | Contract tests now distinguish full-line preview and write commands and check their order. Isolated removals of checkout preservation, selection, and direct-write guards are rejected. |
| M2 and L1 · Preview and preservation evidence | Both no-selection and selected-preview reports are tested explicitly. Selected preview requires a sealed selection and successful dry-run evidence. Log counts, modes and digests must have valid formats and agree before and after. |
| M6 and L4/L5 · Installed skill contract | The installed skill contains its version-one approval contract. Rendering uses a private profile pointed at the pinned checkout and checks the structured fallback status. The real run used the expected template without fallback. The skill uses emitted cluster IDs, strict JSON payload screening, and separate write authorization. |
| M1, M4 and L2/L3 · Scoped coverage | The command grammar accepts supported read-only Git evidence. The fixture tests structured search, the public CLI flow checks parse/render/preview fields, and the profile path assertion uses portable separators. The ten-mirror ledger remains scoped to the gsd-core acceptance target. |
| M3 · Existing executor guards | The digest-only mutation test retains its stated scope. The existing runtime suites separately verify target and status binding. No executor change was needed for this round. |

The live run used the exact signed skill and code at `b3b6cf4` and a disposable upstream checkout at `f29ac1391b2cbc54cd20f074bc7082edaf29a8e8`. It matched all ten baseline mirrors, confirmed the nominated issue still had no mirror, and screened the 922-byte exact draft and sanitized ledger against the adapted profile with zero findings. The incident log and target repositories remained unchanged during validation. The independent code re-review found no remaining blocker within the committed gap-fix scope.

## Evidence

- The original combined query returned zero results. Holding the same repo, state, cap and keyword fixed and passing the keyword as its own argument returned 16 closed results.
- The focused suite passed 109 tests and 51 subtests using the historical ledger and again using the refreshed ledger. The live run also recorded 37 profile-aware report tests. Strict mypy, Ruff lint and format, and Git diff checks passed. Graphify's structural index was refreshed.
- The full locked replay at signed `b3b6cf4` exited zero with 861 passes, four opt-in skips and 51 passing subtests. Its first run recorded one eight-second timeout in the unchanged surrogate fork-preflight test. The case passed in isolation before the full rerun.
- The write-boundary and selected-preview tests run against local fixtures. The live run stopped before operator selection or execution.

[Original Fable assessment](SUMMARY.md) · [Live validation](../../milestones/v1.0-phases/06-portable-5-stage-agent-skill-first-target-validation/06-FIRST-TARGET-VALIDATION.md)
