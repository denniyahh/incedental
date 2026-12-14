---
status: complete
quick_id: 261214-prc
issue: 42
implementation: 72155e2
---

# Phase 08 decision scope and retirement

Fixed both reproduced findings from issue #42. Current coverage determines recurrence across separately scoped prior decisions. Linked live retirement applies to fixed-release and location-only fallback evidence.

At `72155e2`, all 123 focused tests passed. The full suite passed 1,048 tests and 51 subtests, with 2 opt-in advisory skips. All seven installed acceptance tests passed in that run. Ruff and strict mypy passed, and Graphify refreshed the code graph.
