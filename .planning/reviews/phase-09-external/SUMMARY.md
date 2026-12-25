# Phase 09 external review

Lens: challenge. Reviewed branch: `feature/phase-09`. Raw reviewer output is in `raw/`, named by round and reviewed commit.

## Lanes

| Lane | Model | Result |
|---|---|---|
| pi | DeepSeek Flash | Returned a review in rounds 1–6, 9 and 10 |
| codex | GPT-6.3 Astra, medium effort | Returned a review in rounds 6–10; replaced agy from round 6 with the operator's approval |
| agy | Gemini 4 Carbon | DROPPED in rounds 1 and 5: quota exhausted, no review returned |

DeepSeek was not run in rounds 7 and 8 (peak hours). Every reviewer snapshot was compared with a fresh `git archive`; no tracked file was changed.

## Rounds

| Round | Commit | Lanes | Reproduced defects | Tracked in |
|---|---|---|---|---|
| 1 | ae50dd1 | pi | 6 | #50–#55 |
| 2 | 44619b5 | pi | yes | #56 |
| 3 | 45d97cb | pi | yes | #57 |
| 4 | 6fb3039 | pi | yes | #58 |
| 5 | 28b9965 | pi | yes | #59, #60 |
| 6 | 687263f | codex, pi | yes | #61 |
| 7 | 675a02d | codex | yes | #62 |
| 8 | ecb191e | codex | 8 | #63 |
| 9 | 2a1f49a | codex, pi | 3 blockers | #65 |
| 10 | 58a091c | codex, pi | 2, in a confirmation pass limited to the fix | #65 |

The issue numbers for rounds 2 to 7 follow the fix commits' messages; the issues hold the detail.

Operator decisions taken during the review: `retain` for recovery reads; `--config` required for a new post; explicit `link-issue`; a policy change cancels grants, the policy pins the screening patterns, and an operator-only dismissal (#64).

## Confirmed blocking defects

All were reproduced by a failing test before the fix and are fixed on the branch. The last ones:

- `link-issue` linked an issue the operator had dismissed (round 9, both lanes). Fixed in 58a091c.
- A grant was not tied to the policy revision it was issued under, so a grant from an earlier store or one registered just after a policy change authorized under a policy the operator had not reviewed (round 9, codex). Fixed in 58a091c.
- An issue Incedental created could be dismissed while its create was unreconciled, then linked by reconciliation (round 10, both lanes; codex BLOCKER, pi MAJOR). Fixed in b630f6d.

Round 10 found no path by which a grant authorizes under another revision and no regression in reuse, reconciliation or sealed-state reporting.

## Suspected or disputed

- Codex round 10, BLOCKER: a store holding both a link and a dismissal for the same issue still authorizes reuse. Not fixed. That state could only be written by 2a1f49a, which existed on this branch for under an hour and was never merged; the current code refuses both orders.
- Codex round 9, speculation: a repository transfer after the last listing could redirect a create. Not confirmed.
- DeepSeek round 9: `GEMINI.md`, `devflow.toml` and the `.gitignore` change appear in the phase diff. They belong to the workspace branch; the pull request into `develop` is cut without them.

## Residual risks and test gaps

Tracked in #66: contradictory attribution exemption accepted; policy text not screened by `record-policy`; screening pin not part of the action binding; `--config` checked after remote reads; attribution section ends only at ATX headings; expected and actual compared with different normalization; a crash between the dispatch claim and the send; `inspect_task_grant` reports an unbound grant as active; identical public recurrence needs a new verification; acceptance tests use test helpers; no undo for a link or a dismissal.

## Not reviewed externally

b630f6d (62 added lines: the dismissal refusal during an unreconciled create, the padded issue id lookup, and an upgrade test) was written after round 10 and has no external review. Each change has a failing-first test and a mutation control.
