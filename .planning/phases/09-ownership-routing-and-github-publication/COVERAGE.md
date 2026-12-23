# Phase 09 External API Coverage

The phase extends the existing authenticated `gh` transport. This matrix covers the GitHub surface that ownership routing and immediate issue publication can reach; every other external action remains unavailable.

| capability | decision | reason |
|---|---|---|
| Paginated repository issue and pull-request inventory across all states | INTEGRATE | Completeness authority for duplicate checks and marker recovery. |
| Read and verify one repository issue by number | INTEGRATE | Confirms linked and returned issue identity before reuse. |
| Create one repository issue with title labels and stdin body | INTEGRATE | Required for an authorized immediate personal fix after every local gate. |
| Read pull-request detail and merged state for a candidate | INTEGRATE | Preserves PR evidence without treating a PR as the required issue. |
| GitHub Search API for issue and pull-request discovery | OPT-OUT | Result caps and incomplete responses cannot prove complete duplicate coverage. |
| Create or edit issue comments | OPT-OUT | Phase 09 stores independent comment permission but performs only issue handoff. |
| Create edit close or delete existing issues | OPT-OUT | The approved action is create-or-reuse only and never mutates an existing issue. |
| Repository label creation or mutation | OPT-OUT | Creation may use an authorized existing label set but cannot administer labels. |
| Releases tags and package-version discovery | OPT-OUT | Released-fix coverage requires existing sourced applicable policy rather than inferred metadata. |
| GraphQL API | OPT-OUT | Existing REST endpoints through gh provide the bounded required surface. |
| OAuth token or credential management | OPT-OUT | Authentication remains delegated to the operator-authenticated gh CLI. |
| Webhooks scheduled polling and background processing | OPT-OUT | Scheduling budgets and overnight execution belong to Phase 10. |
