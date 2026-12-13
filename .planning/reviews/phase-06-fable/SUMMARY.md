# Phase 06 Claude Fable review and incorporation assessment

Claude Fable 5.2 completed the review at medium effort against `63a9d1b5f2f0de982424307faa767de5558b898f`. The scanned snapshot contained the five Phase 06 code, skill, profile and test changes, plus their relevant runtime modules and specification. Fable analyzed the committed text. The reproductions below were run independently after the review.

## Incorporate before relying on approved issue creation

1. **H1 · Confirmed behavioral defect in duplicate search.** The skill sends the qualifier and identifier as one argument. A read-only `gh` request for the public term `annotate-dependencies` encoded it as `is:"issue annotate-dependencies"` and returned zero closed issues. With the repository, state, limit, fields and keyword unchanged, separate arguments returned 16 results including #5321. The bare keyword also returned the same 16 because the CLI already adds `type:issue`. A second public repository reproduced zero versus 100 for `codespaces`. Change the skill and fake CLI to pass one keyword argument after `--`, retain the saturation HOLD, and add a read-only positive control for a known issue. [Skill search commands](../../../skills/incident-triage/SKILL.md#L132-L133)
2. **M7 · Confirmed Git test isolation defect.** A reproduction set an inherited Git directory to a disposable outer repository. The actual pinned-revision fixture created two commits there. Removing the inherited Git environment put the repository and commits inside the fixture as intended. Scrub inherited Git environment variables before setting the fixture's controlled configuration. Add the separate-repository control to the test. No project Git state was touched by the probe. [Git fixture](../../../tests/test_first_target_validation.py#L146-L158)
3. **M5 · Confirmed safety contract coverage gap.** The original skill passed the contract checker. A copy with its standalone preview command removed also passed because the write command contains the required substring. A copy with the checkout-drift HOLD sentence removed also passed. Pin preview and write as distinct complete commands in order, and add isolated removal controls for checkout preservation, no direct issue writes, and explicit selection. [Skill contract checker](../../../tests/test_skill_contract.py#L121-L158)

## Incorporate in the same coding round

| Finding | Disposition and verification |
|---|---|
| M2 · Valid selected-preview report fails the test that mutates it | Confirmed. A synthetic selected-preview ledger passed the validator. Providing that same ledger as the actual input made the contract test fail at the unbound-preview assertion. Build mutation cases from an explicit preview/no-preview baseline and verify both actual-report shapes. Keep empty selections unsealed. |
| M6 · Portable skill depends on the source checkout's spec | Source-confirmed documentation gap. The installed skill refers to a repo-root path for required envelope and mirror fields. Make the approval contract reachable from the installed skill, including the exact fork body, label rules and scope. Smoke-test the copied, installed layout. |
| L4/L5 · Pinned template and wording | The renderer resolves its template against the profile's local checkout, which may differ from the pinned source. Use the pinned checkout for rendering and inspect the structured fallback result. Reuse the CLI cluster ID, say to expect deferred mirror identity in the receipt, and require a successful dry-run receipt before a selected approval can proceed. |
| L1 · Malformed preservation values pass | Confirmed. Replacing both directory digest values with the same `unknown` string still passed. Require structured digest and numeric evidence and validate required receipt fields when a preview is claimed. Keep historical replay available and document its built-in-only scope when a private profile is unavailable. |

## Scope and lower-priority feedback

- **M1:** The real ledger checker is target-specific. A no-fork run need not satisfy the ten-mirror first-target acceptance case. The command vocabulary still merits an update. Adding a legitimate remote identity read produced `unknown_command` in a local control. Define the acceptance ledger's read classes and make render/mirror commands conditional only where the acceptance contract allows it.
- **M3:** The Phase 06 mutation test exercises digest binding as written. Existing executor tests separately cover repository mismatch, status-label binding, and stale status preflight. Twelve focused checks in those suites passed. Keep the unsealed digest control and add only a missing independent field check.
- **M4/L2:** Test-local classifiers and fake commands describe a model. They do not exercise a live orchestration engine. Tighten demonstrable differences and label modeled coverage accurately. The CLI preview integration could check receipt fields and add parse/render coverage where useful.
- **L1 general:** The ledger validator establishes consistency of recorded observations, not independent command execution. A time-to-live would invalidate intentional archival replay. The missing custom-profile check in archival mode is a documented boundary. Bind the profile for live reruns and preserve the separate read-only record.
- **L3:** The Windows relative-path assertion uses native `str(Path)` against a POSIX literal. The fake GitHub CLI also uses a POSIX shebang. These are source-confirmed portability issues. Native Windows behavior was not executed. Normalize the assertion, declare the shell used in examples, and use a named JSON extension for the payload file to select strict scanning.
- **L4 default PII patterns:** The skill already directs the user to replace example patterns. A check for untouched placeholders in first-target validation would improve diagnostics. A generic profile-loader ban would also affect valid deliberately built-in-only profiles and is outside this identified gap.
- **L5 scope:** Align the spec with disposable checkout usage and distinguish the batch selection from explicit write authorization. These consistency fixes do not establish an executor defect.

The original #5321 live run used a direct canonical issue read and validated its draft without writes. That evidence is still valid for the specific draft. Its zero-row search observations do not establish duplicate-search coverage. The review found no observed duplicate creation. No code or issue changes were made during this assessment.

[Full Fable review](claude-fable.md)

[Gap-fix dispositions and evidence](GAP-FIX.md)
