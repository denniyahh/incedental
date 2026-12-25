---
phase: "09"
slug: ownership-routing-and-github-publication
status: verified
threats_open: 0
asvs_level: 1
created: "2026-12-24"
---

# Phase 09 — Security

The initial audit at `c94a413` closed thirteen planned threats and identified two blocking gaps. A second audit at `21fe114` verified both corrected controls. The auditor rechecked the review corrections at `637f1a0` and the retained recovery policy at `c8100ba`. All fifteen planned threats are closed.

## Trust boundaries

| Boundary | Data and authority |
|---|---|
| Ordinary caller to operator-owned SQLite records | Caller audit text and issue identifiers cross into explicit destination, policy, and grant checks. |
| Trusted verifier to publication evidence | Current scope, selected public sources, and typed verification results cross into durable investigation state. |
| Publication service to GitHub | Exact screened issue content crosses the adapter only after a durable intent and dispatch claim. |

## Threat register

| Threat | Severity | Disposition | Evidence | Status |
|---|---|---|---|---|
| T-09-01 | high | mitigate | `resolve_authority` and `ensure_issue` validate explicit scope, identity, attribution, and current grant. | closed |
| T-09-02 | high | mitigate | `write_transaction`, immutable policy replay checks, and atomic verified reuse records. | closed |
| T-09-03 | high | mitigate | `resolve_authority` routes from stored destination and independent permissions. | closed |
| T-09-04 | high | mitigate | Grant registrar, revocation history, exact scope, and separate scoped verification checks. | closed |
| T-09-05 | high | mitigate | Typed GitHub issue and PR identity checks in `list_repository_items` and `read_pull_request`. | closed |
| T-09-06 | high | mitigate | Fixed GitHub read commands, pagination, time bounds, and strict response checks. | closed |
| T-09-07 | high | mitigate | `fold_current_publication` evaluates live decision policy for each represented coordinate. | closed |
| T-09-08 | high | mitigate | `_trusted_investigation_preflight` rechecks current authority, outstanding action or link state, and production-owned duplicate inventory before claim, callback, and completion. | closed |
| T-09-09 | high | mitigate | `_transport_material` binds argv and stdin. `_dispatch_snapshot_valid` checks current authority, linked effects, investigation generation, selected evidence, and prepared action state inside the dispatch claim transaction. | closed |
| T-09-10 | high | mitigate | `render_publication_report` uses selected public sources and `publish_novel_issue` screens prepared subjects. | closed |
| T-09-11 | high | mitigate | One active create, conditional dispatch claim, and recovery-only uncertain states. | closed |
| T-09-12 | high | mitigate | The portable skill requires verified identity, attribution, and a current grant-backed handoff. | closed |
| T-09-13 | high | mitigate | Disposable wheel harness, controlled fake transport, and private-marker checks. | closed |
| T-09-14 | medium | mitigate | Locked offline first-party wheel build, module-origin proof, and named acceptance cases. | closed |
| T-09-SC | high | mitigate | Runtime dependencies remain empty and the phase did not change the manifest or lockfile. | closed |

## Accepted risks

No accepted risks.

## Security audit trail

| Audit date | Threats | Closed | Open | Reviewer |
|---|---:|---:|---:|---|
| 2026-12-24 | 15 | 13 | 2 | GSD security auditor |
| 2026-12-24 | 15 | 15 | 0 | GSD security auditor |
| 2026-12-24 | 15 | 15 | 0 | GSD security auditor recheck at `637f1a0` |
| 2026-12-24 | 15 | 15 | 0 | GSD security auditor recheck at `c8100ba`, 16 offline controls passed |

DevFlow question `18f30b487c24b3e0` selected verification through Jev's auto-answer.

DevFlow question `18fc0ba761921f0c` recorded denniyahh's choice to fix both blocking controls. Five causal controls failed at signed RED `eb5c3b2`. The existing authority control passed there. All thirteen relevant controls passed at signed GREEN `21fe114`.

## Security Audit 2026-12-24

| Metric | Count |
|---|---|
| Threats found | 15 |
| Closed | 15 |
| Open | 0 |
