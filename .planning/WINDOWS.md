---
schema_version: 1
open_count: 0
waived_count: 0
fixed_count: 1
total_count: 1
last_updated: 2026-12-13T15:50:58.133Z
---

# Broken Windows Ledger

> Cross-phase defect register. With `workflow.windows_enforce` enabled, `/gsd-ship` blocks while `open_count > 0`.
> Waive with `gsd-tools windows waive <id> "<reason>"` (reason required).
> Mark fixed with `gsd-tools windows fixed <id>`.

| id | phase | kind | file | line | description | status | reason | recorded_at | resolved_at |
|----|-------|------|------|------|-------------|--------|--------|-------------|-------------|
| 1 | 07 | unrun-verify | tests |  | Integrated pytest suite timed out at 39 percent after the required 300-second bound; no failures were printed before termination | fixed |  | 2026-12-13T15:14:29.341Z | 2026-12-13T15:50:58.133Z |

````json
[
  {
    "id": 1,
    "kind": "unrun-verify",
    "phase": "07",
    "file": "tests",
    "line": null,
    "description": "Integrated pytest suite timed out at 39 percent after the required 300-second bound; no failures were printed before termination",
    "status": "fixed",
    "reason": "",
    "recorded_at": "2026-12-13T15:14:29.341Z",
    "resolved_at": "2026-12-13T15:50:58.133Z",
    "milestone": "v1.1"
  }
]
````
