# Quick 261213-if4 — Intake reference and recurrence fixes

Commit 8235688 addresses #37. Reference candidates now represent distinct linked issues. Duplicate spellings cannot bypass contradictory evidence. Malformed URLs and ambiguous links remain pending without guidance. Revision-only reports can recur and a missing stored code cannot contradict a supplied code. Database path tests distinguish Darwin from Linux.

Against archived 764a45a, six of eleven focused cases failed. They covered two existing edits, equivalent links with a conflicting target, invalid brackets, invalid ports and a trailing slash after .git. A separate Darwin simulation failed the old Linux path assertion. All 76 matching, CLI and database tests passed after the fix. Ruff lint, format and mypy passed.

Advisory check found stale phase status and prior validation evidence. Phase verification and Validate will record the new results separately. Gitleaks found no staged leaks. No CI or upstream state is inferred from local tests.
