---
status: complete
completed: 2026-12-10
---

# Scan Markdown prose containing nonfinite tokens

Signed commit `073d257` fixes [issue #26](https://github.com/denniyahh/incedental/issues/26). The scanner waits for the JSON parser to recognize a complete document before rejecting a nonfinite constant. Markdown prose falls back to the raw text scan. Complete documents with nonfinite constants still fail regardless of the filename.

The three new CLI cases failed before the fix and passed afterward. Each exercises a clean draft and a redacted synthetic finding. All six complete-document rejection controls passed before and after the fix.

On Python 3.15.3 the full suite passed all 593 tests with real Gitleaks and pip-audit controls enabled. The pip-audit controls needed network access to reach PyPI. Ruff lint, Ruff format, and strict mypy passed.
