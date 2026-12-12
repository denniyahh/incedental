# Phase 06 external review gap-fix round

**Tracking issue:** [#32](https://github.com/denniyahh/incedental/issues/32)
**Reviewed snapshot:** `d02dc8e`
**Tested fix tip:** `82a7017a55b1587683a32a97ce7ace8e15615755`

| External finding | Disposition | Evidence |
|---|---|---|
| Search result cap and undocumented response shape | Fixed | The skill and the fake CLI use the same explicit JSON fields, two states, and 100-row cap. Saturated or malformed results and reserved search words cause HOLD. The live #5321 reads exercised the revised commands. |
| Review omits exact drafts and selected entries | Fixed | The operator inspects the exact screened payload and destination with ordered anchors and dates before selection. A mutation control checks scan, inspection and selection order. |
| Fork defaults, revision identity and example setup | Fixed | The skill asks the operator to choose or skip the fork, adapt private patterns, and match the Git remote to the upstream identity. Loader tests exercise tilde expansion. |
| Missing raw status and unknown mirror ID | Fixed | The workflow obtains exact status through `parse` and records deferred mirror identity when a new issue has no upstream number. |
| Report can pass with missing evidence or duplicate mappings | Fixed | The canonical ledger must include the relevant successful commands and positive payload proof. Fork rows require distinct upstream numbers. Future observations and contradictory preview states fail. |
| Report can miss credential shapes or configured private terms | Fixed | The report gate reuses the built-in scanner and accepts the selected private profile's patterns for live verification. The scoped re-review verified that an example-configured hostname flips the result from PASS to private-content rejection. |
| Valid command and preview records can fail | Fixed | The schema accepts explicit read-only ref resolution and preview evidence when paired with a consistent sealed selection state. The live run ended before selection. |
| Synthetic oracle and denial controls | Improved | Repeated exact identities in the same state fold together. Unknown or conflicting states hold. Malformed results and cap exhaustion have isolated controls. Digest, PII, and mirror failures assert their specific rejection signal. |

The offline fixture remains available for contract testing. It cannot substitute for current live evidence. The live report records the separate profile-aware checks. Classification of search results still depends on available GitHub indexing and corroborating direct reads. The synthetic preview controls establish acceptance-gate behavior without exercising live write or operator selection. The review did not establish a runtime executor defect. The agreed scoped fixes leave the executor unchanged.

## Verification

- `43a13c8` updates the skill and its contract controls. `cd5ca80` hardens the report checker and structured-search controls. `82a7017` adds configured report patterns after the scoped re-review caught the remaining gap. All three commits are signed.
- Scoped profile re-review cleared the remaining finding at `82a7017`.
- The locked suite at `82a7017` replayed the historical ledger with its recorded revision and the example profile. It exited zero with 847 passes, four opt-in skips and 26 passing subtests.
- The 95-test focus run accepted the refreshed live ledger with 26 passing subtests. The live run separately recorded 37 profile-aware report tests passing and zero findings for the exact payload and report. The skill and runtime content at observed `cd5ca80` match `82a7017`.
- Ruff, formatting, strict mypy and Git diff checks passed. Graphify refreshed the local structural index.

[Original external review](SUMMARY.md) · [Refreshed live ledger](../../milestones/v1.0-phases/06-portable-5-stage-agent-skill-first-target-validation/06-FIRST-TARGET-VALIDATION.md)
