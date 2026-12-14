---
type: quick
quick_id: 261214-lgv
---

# Fix the six Phase 08 lookup findings in #40

1. Add controls in tests/test_lookup.py and tests/test_lookup_cli.py that reproduce the six findings against 70f30a4. Cover genuine overflow and eligible continuation alongside false positives.
2. Filter cached and reference evidence before bounding it, compare candidate coordinates, and correct inspection targets and continuation in src/incedental/intake_store.py and src/incedental/lookup.py. Run the focused, installed-wheel, static, and full suites.
3. Refresh the covered Phase 08 verification fingerprint, preserving the Validate-owned artifact exclusion. Record evidence and finish the quick task locally on feature/phase-08.

Advisory plan self-check covered document accuracy, data exposure, check commands, and external claims. The scope matches the six recorded findings, uses synthetic fixtures, and makes no external state claims.
