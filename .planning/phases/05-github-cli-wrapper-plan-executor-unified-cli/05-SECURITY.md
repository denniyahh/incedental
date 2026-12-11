---
phase: "05"
slug: github-cli-wrapper-plan-executor-unified-cli
status: verified
threats_open: 0
asvs_level: 1
register_authored_at_plan_time: true
created: "2026-12-11"
---

# Phase 05 — Security

The planned mitigations were checked against the integrated repair tip `cc9c9aa`. The full locked offline suite passed 752 tests. The review follow-up additionally exercised status-field binding, path aliases, mirror declarations, process and log size limits, durable recovery, and concurrent snapshots. [Review repair evidence](05-REVIEW-FIX.md) This check covers the planned trust boundaries and offline acceptance for GHUB-01 through GHUB-03. Phase 06 owns live target validation.

## Trust Boundaries

| Boundary | Data crossing |
| --- | --- |
| Approval to executor | JSON payloads, selected anchors, approved repositories and canonical local log identity |
| Executor to disk | Private journal transitions, process lock and selected Status lines |
| Executor to GitHub CLI | Strict UTF-8 arguments and bytes approved for transmission |
| GitHub CLI to executor | All-state issue pages, checked resource identities, labels and recovery markers |

## Threat Register

| Threat ID | Component | Severity | Disposition | Evidence | Status |
| --- | --- | --- | --- | --- | --- |
| T-05-01 | Approval and target binding | High | Mitigate | `load_approved_plan` binds the digest and profile targets. The changed approval, alias and corrupt-selection tests prevent effects. | Closed |
| T-05-02 | Local journal and log | High | Mitigate | `approval_lock`, `read_state`, `commit_state` and canonical `apply_status_updates` enforce the approved checkpoint. Lock removal, hard-link, retarget, and lost local checkpoint controls exercised the boundary. | Closed |
| T-05-03 | Local scan and receipt | High | Mitigate | `_scan_outbound` rejects scanner failures and `_receipt` emits fixed failure codes. Local and mixed-batch scan tests include a passing counterpart. | Closed |
| T-05-04 | GitHub CLI process | High | Mitigate | `prepare_create`, `prepare_comment` and `_run` freeze inputs, use shell-free execution and send the body by stdin. The fake CLI tests observe exact arguments and bytes. | Closed |
| T-05-05 | Outbound data and diagnostics | High | Mitigate | Mixed-batch controls reject flagged, non-UTF-8 and NUL-bearing values before any earlier post. The producer test keeps the local path out of outbound payloads. | Closed |
| T-05-06 | Upstream recovery | High | Mitigate | Pending effects persist before launch. `reconcile_create` and `reconcile_comment` check scope and exact marker. Ambiguous or wrong-parent recovery cannot retry the post. | Closed |
| T-05-07 | Sequential checkpointing | High | Mitigate | The three-cluster CAS failure control checks completed, partially applied and unattempted outcomes and no repost on restart. | Closed |
| T-05-08 | Fork mirror identity | High | Mitigate | `list_issues` and `find_mirrors` validate paginated complete reads, repositories, digit boundaries and candidate identities. First-page-only and competing-match controls exercise the decision. | Closed |
| T-05-09 | Fork approval and labels | High | Mitigate | `_preflight_forks` checks the approved label set and known inputs. `_prepare_fork_post` scans the exact concrete URL and argv before posting. Label, template and deferred URL controls exercise those checks. | Closed |
| T-05-10 | Fork recovery | High | Mitigate | `_reconcile_fork` verifies the pending marker and intended upstream reference before resuming. The unmatched-marker control forbids ordinary mirror reuse as proof of an uncertain create. | Closed |
| T-05-11 | Fork output | High | Mitigate | Resolver and execution outputs use typed candidate URLs and fixed error stages. Malformed and incomplete paging tests with planted response text verify safe error output. | Closed |
| T-05-SC | Package installs | Low | Accept | The three plans record the same decision to use the existing lock and runtime. `pyproject.toml` and `uv.lock` are unchanged across Phase 05. | Closed |

## Accepted Risks Log

| Risk ID | Threat Ref | Rationale | Accepted By | Date |
| --- | --- | --- | --- | --- |
| SC-05 | T-05-SC | The approved phase uses the existing locked tooling with no changes to dependency inputs. | Phase 05 plan author | 2026-12-10 |

## Security Audit Trail

| Audit Date | Threats Total | Closed | Open | Run By |
| --- | --- | --- | --- | --- |
| 2026-12-11 | 12 | 12 | 0 | Codex |

## Sign-Off

- [x] All planned threat dispositions have evidence.
- [x] The planned acceptance is recorded.
- [x] No planned threat at or above the blocking threshold remains open.
- [x] The ASVS level 1 evidence covers the Phase 05 offline scope.
