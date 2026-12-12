---
phase: 04-issue-template-renderer-fail-closed-pii-guard
reviewed: 2026-12-10
reviewed_head: 1c7c62159c2c9ae9d7a7efedd19b83864134fcd2
depth: deep
files_reviewed: 6
files_reviewed_list:
  - src/incedental/cli.py
  - src/incedental/pii.py
  - src/incedental/template.py
  - tests/test_cli.py
  - tests/test_pii.py
  - tests/test_template.py
findings:
  critical: 0
  warning: 4
  info: 0
  total: 4
status: issues_found
---

# Phase 04 Code Review

Gemini and LiteLLM DeepSeek each returned a review of the committed Phase 4 snapshot. The orchestrator independently reproduced the four findings below. The test gate passed before the review.

### WR-01 — Unix paths after a colon can be missed

`src/incedental/pii.py` applies the drive-letter exclusion to all Unix roots. A planted private path was detected on its own and missed when adjacent to a label. Limit Windows drive disambiguation to genuine drive paths.

### WR-02 — Escaped separators in Windows paths can be missed

`src/incedental/pii.py` expects one separator per segment. A synthetic Windows path tripped the detector with ordinary separators and passed with escaped separators in a text draft. Cover escaped separators and retain an explicit redacted control.

### WR-03 — Plain YAML apostrophes can prevent comment stripping

`src/incedental/template.py` treats a contraction apostrophe as a quote opener. A plain label rendered correctly without the contraction, and the corresponding label with a contraction included the comment. Recognize a quote only where a quoted scalar can start.

### WR-04 — The filename can determine whether a JSON path is detected

`src/incedental/pii.py` selects logical JSON scanning from the suffix. The identical synthetic JSON document tripped with its standard extension and passed with an alternate extension. Recognize complete JSON documents with escaped text while retaining input validation for declared JSON and the plain-draft control.

At the time of review, the findings were open. The operator subsequently authorized attributed issues and remediation. See `04-REVIEW-DISPOSITION.md` for the current status.
