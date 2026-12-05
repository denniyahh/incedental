---
quick_id: 261204-row
status: complete
completed: 2026-12-04
commits: [accd8ad, dc8ceca, c6f1988, c96a358, 0e1f4aa]
---

All five code fixes landed, each with a regression test in tests/test_profile_hardening.py that
failed before its fix (18 of 20 new cases failed on the pre-fix code; the two controls passed).

- accd8ad fix(cli): escape control characters in profile diagnostics
- dc8ceca fix(config): report issue_template escapes when local_checkout is rejected
- c6f1988 fix(config): make pii_patterns verdict independent of the re cache. Behaviour change:
  "[[a]" (FutureWarning only) is now accepted per D-03; the two tests in tests/test_cli.py that
  expected "(ambiguous syntax)" now expect acceptance with no warning line.
- c96a358 fix(config): reject NUL and unencodable characters in path values
- 0e1f4aa fix(config): cap profile reads at 1 MiB (MAX_PROFILE_BYTES)

Not done: reconciling 01-REVIEW-DISPOSITION.md with 01-VERIFICATION.md. The ledger is written only
by the code-review-disposition gate from REVIEW.md plus a REVIEW-FIX.md, and no REVIEW-FIX.md
exists; the GSD path is a fresh /gsd-code-review 1 --fix run, left for the operator to approve.
