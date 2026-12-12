# Phase 06 external review

Reviewed commit `d02dc8ee63eac64d42b7d488d78a6f815372f6b3` against `d22fea4`. The scanned packet contained the five changed skill, profile and test files plus `docs/SPEC.md`. Both completed with an explicit end marker. Claude Opus 5.5 cited 36 distinct source locations by the counted pattern. DeepSeek Flash through Pi and LiteLLM cited 15. Reviewers performed read-only analysis. The confirmations below came from local checks.

## Findings to address

| Finding | Verified consequence | Attribution |
|---|---|---|
| Duplicate search and coverage | The documented search omits structured output and explicit bounds. The installed CLI defaults to 30 results, and the guide supplies no check for that boundary. The literal command exited 64 through the fake GitHub CLI. Adding its expected JSON selector exited 0. A live duplicate issue was not created. | Claude H1. `skills/incident-triage/SKILL.md:113`, `tests/test_first_target_validation.py:233`. |
| Exact payload review | The only presentation instruction specifies an aggregate table. It omits the exact screened payloads, destinations and per-entry selection that the existing spec directs the operator to review. | Claude M1. `skills/incident-triage/SKILL.md:171`, `docs/SPEC.md:126`. |
| Fork and upstream identity | Example instructions adapt paths and patterns while leaving the author's fork configured. Revision pinning records the remote identity without requiring it to match the configured upstream repository. These instructions can lead an operator to the wrong target. No wrong-target operation was observed. | Claude M8/M9. `skills/incident-triage/SKILL.md:31`, `:58`, `profiles/gsd-core.example.json:5`. |
| PASS without required proof | In-memory copies of the actual ledger still passed after independently removing the scan, cluster, auth or mirror row. Removing exact-payload proof fields, assigning two fork IDs to the same upstream number, and setting a future timestamp also passed. The actual ledger passed as a positive control. | Claude M3/M7 and Low 3. `tests/test_first_target_validation.py:689`, `:727`, `:758`. |
| Report privacy check | The evidence validator accepted a synthetic credential-shaped string flagged by the normal PII scanner. This concerns tracked report validation. The executor's PII preflight was not shown to fail. | Claude M6. `tests/test_first_target_validation.py:678`, `src/incedental/pii.py:52`. |
| Preview and command records | A sealed-selection field passed alongside no-selection and no-preview statuses. Changing a completed preview's disposition to selection awaiting authorization failed. Adding a read-only preview or `git ls-remote` row produced `unknown_command`. | Both reviewers. `tests/test_first_target_validation.py:595`, `:710`, `:772`. |

## Additional findings and scope

- The cluster output has anchors but no raw statuses. The skill omits an explicit `parse` step to collect the exact values required by the producer contract. It also leaves the no-known-number fork case implicit. The existing contract specifies `pending_upstream_identity`. Claude Low 1 and DeepSeek D6. `src/incedental/cluster.py:212`, `docs/SPEC.md:135`, `:172`.
- The synthetic search oracle holds repeated exact rows even when their issue numbers match, and sends a row with missing state to `LINK_ONLY`. Both outcomes reproduced. Conflicting states warrant a hold until a direct read can reconcile them. No wrong live decision was observed. Claude Low 4, DeepSeek D4. `tests/test_first_target_validation.py:94`.
- Offline validation defaults to a synthetic report. The recorded Phase 06 gate explicitly selected the actual report. The fallback did not create the observed phase PASS. The drift tests exercise digest rejection because they mutate without resealing, so they do not independently demonstrate each subsequent guard. The denial tests could assert more precise failure reasons. Claude H2/M4/Low 5. `tests/test_first_target_validation.py:491`, `:511`, `:552`, `:839`.
- DeepSeek's profile-path findings overstate the discrepancy. The guide explicitly calls for adapting the neutral paths and PII patterns, and the built-in scanner caught the home-path example. An unconfigured hostname passes. The private-input test already checks the call log, and a separate fake-write control proves state change is observable. DeepSeek D1/D2/D5. `skills/incident-triage/SKILL.md:31`, `tests/test_first_target_validation.py:335`, `:565`.
- The fixed ten-row baseline and 40-hex OID are scoped to the specified gsd-core acceptance target. Unknown rows within the command ledger fail closed. The broader malformed-content claim did not establish an executor write. The worker OID example is preceded by explicit fresh-pin instructions. Older Python is outside declared support. Phase-specific prose, tilde-expansion coverage and undeclared shell metavariables are lower-priority portability gaps. Claude M5/M7 and Low 6–9/12, DeepSeek D7/D8.
- Search syntax restrictions and compound-query recall deserve controls. No live false absence from these inputs was reproduced. The executor preflights fork labels before a potential create, which narrows the claimed after-post failure to changing state. Claude Low 10–11. `src/incedental/executor.py:652`.

Both lanes completed. Findings remain open. The review did not change runtime code, live incident data or GitHub records.

[Claude review](claude.md) · [DeepSeek review](deepseek.md)

[Gap-fix round and dispositions](GAP-FIX.md)
