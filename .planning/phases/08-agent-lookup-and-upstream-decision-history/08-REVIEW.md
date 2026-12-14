---
phase: 08-agent-lookup-and-upstream-decision-history
reviewed: 2026-12-14T20:05:52Z
depth: deep
files_reviewed: 16
files_reviewed_list:
  - README.md
  - skills/incident-lookup/SKILL.md
  - src/incedental/cli.py
  - src/incedental/decisions.py
  - src/incedental/intake_db.py
  - src/incedental/intake_match.py
  - src/incedental/intake_store.py
  - src/incedental/lookup.py
  - tests/test_decisions.py
  - tests/test_intake_acceptance.py
  - tests/test_intake_cli.py
  - tests/test_intake_db.py
  - tests/test_intake_matching.py
  - tests/test_lookup.py
  - tests/test_lookup_cli.py
  - tests/test_lookup_skill_contract.py
findings:
  critical: 2
  warning: 4
  info: 0
  total: 6
  necessity: 0
status: issues_found
---

# Phase 08: Code Review Report

**Reviewed:** 2026-12-14T20:05:52Z
**Reviewed head:** `ea479c5038a66a285a53d55642b59d0044dbbda4`
**Implementation:** `4c6d8ae` (no scoped source delta through the reviewed head)
**Depth:** deep
**Files Reviewed:** 16
**Status:** issues_found

## Summary

The deep review traced the lookup, candidate, decision-policy, inspection, and SQLite call paths at reviewed head `ea479c5038a66a285a53d55642b59d0044dbbda4`. The existing branch graph showed no circular imports. Ruff and strict mypy passed, and all 153 phase-scoped tests passed. A bounded full-suite run reached 42% before its 90-second timeout, so a complete repository-wide pytest result is not claimed.

Six reproducible correctness defects remain. Two boundary errors break the central lookup contract: unrelated cached rows can disable an exact match globally, and same-number links from other repositories can hide an exact reference and produce `no_match`. Four inspection/result-shape defects misstate candidate evidence, omit explicit-unknown observations, apply Python normalization to every ecosystem, or claim nonexistent search continuation.

## Narrative Findings (AI reviewer)

### CR-01: Unrelated cached rows disable every otherwise exact lookup after the global limit

**BLOCKER**

**File:** `src/incedental/intake_store.py:484-529,635-687`

**Issue:** `_cached_candidate_ids` applies `LIMIT 33` to the entire global `match_candidates` history and sets `has_more` before testing whether any row is relevant to the current request. `select_match` then treats that raw overflow as unresolved evidence and clears an otherwise unique exact decision. A disposable schema-v3 control returned `('issue-exact', None, False)` with 32 unrelated cached rows; adding only a 33rd unrelated row returned `(None, 'incomplete_evidence', True)`. As the store grows, unrelated history can therefore make `check` stop returning confirmed matches or exhausted `no_match` results for every dependency.

**Fix:** Prefilter cached rows by predicates equivalent to canonical target identity before applying the bound, or keyset-scan until either 33 relevant candidates are found or the relevant source is exhausted. Compute `cached_overflow` from potentially relevant unread evidence, not raw global rows. Add a regression with 32 and 33 unrelated cached rows around one exact match.

### CR-02: Link bounding before repository filtering turns an exact issue reference into `no_match`

**BLOCKER**

**File:** `src/incedental/intake_store.py:439-481` and `src/incedental/lookup.py:628-658`

**Issue:** `_reference_candidates` limits all links sharing an issue number before normalizing and comparing repository identity, and it returns no overflow signal. With 33 alphabetically earlier links for issue number 9 in other repositories and a later exact `owner/repo#9` link, the exact row is never examined. The selector retains `pending_reason='unresolved_reference'` with no candidates and `has_more=False`; `_selection_result` then discards that reason and emits `{"status":"no_match"}`. This falsely tells an agent that a supplied exact reference is absent.

**Fix:** Restrict the link query to the already bounded candidate issue IDs before `LIMIT`, or scan normalized repository matches with explicit continuation. Return and combine a reference overflow flag so an unexhausted reference source can never become `no_match`. Add a boundary regression with unrelated same-number links before and after the exact repository row.

### WR-01: Candidate output marks supplied-but-conflicting coordinates as matched

**WARNING**

**File:** `src/incedental/lookup.py:592-625`

**Issue:** `_candidate_output` defines `matched` as every field the caller supplied and `missing` as every omitted field; it never compares the supplied values with the candidate issue. A request for version `2.0` against a version-`1.0` candidate produced `reason_codes: ["strong_fingerprint", "applicability_uncovered"]` while also reporting `dependency_version` in `matched`. The two fields contradict one another and can mislead the agent during reconciliation.

**Fix:** Derive `matched`, mismatched/missing evidence, and coordinates from normalized candidate comparisons. Do not label a coordinate matched unless the applicable candidate scope covers it. Add assertions for a covered version, a conflicting version, and an omitted version rather than checking only the result keys.

### WR-02: Explicit-unknown observations disappear from collections and render as target `"None"`

**WARNING**

**File:** `src/incedental/lookup.py:848-867,931-953`

**Issue:** Observation list/search queries unconditionally require `target_name IS NOT NULL`, even though `log` deliberately accepts `target: null` and stores those observations for reconciliation. Such records cannot be listed or searched by stable ID. Direct `show` reaches `_observation_projection`, which stringifies the SQL null and returns `{"target":{"name":"None"}}` instead of an explicit unknown target. A control containing one named and one unknown-target observation listed only the named record and projected the unknown record as `"None"`.

**Fix:** Include null-target observations when no target filter is requested and search them by displayed stable ID. Project the target as `null` (or omit it under one documented contract) instead of stringifying `None`. Cover list, search-by-ID, JSON show, and human show for an actual `target: null` receipt.

### WR-03: The target filter applies Python package normalization to every ecosystem

**WARNING**

**File:** `src/incedental/lookup.py:821-826`

**Issue:** `_target_clause` normalizes every filter with ecosystem `"python"`, regardless of each stored issue or observation ecosystem. In a control with Python `foo-bar` and Cargo `foo_bar`, filtering for `foo_bar` returned only the Python record and omitted the exact Cargo name. The inspection API therefore cannot reliably filter non-Python targets containing Python-normalized separators.

**Fix:** Compare the exact/case-normalized input for non-Python ecosystems and apply PEP 503 separator normalization only to Python/PyPI rows, or add an ecosystem filter and normalize with that explicit value. Add cross-ecosystem controls for `foo_bar`, `foo-bar`, and `foo.bar`.

### WR-04: An exactly full issue page falsely reports more results when no observations match

**WARNING**

**File:** `src/incedental/lookup.py:1020-1040`

**Issue:** For `search --resource all`, filling the requested limit with issues makes `available <= 0`; the loop then sets `has_more=True` without probing whether the remaining observation resource contains a match. With one matching issue, no observations, and `limit=1`, the public result returned that sole issue plus `"has_more":true`. Consumers can request continuation that does not exist.

**Fix:** When the page is full, probe each remaining resource for one matching row (or use a combined ordered query/count probe) before setting `has_more`. Add exact-limit controls with zero and one matching observations.

---

_Reviewed: 2026-12-14T20:05:52Z_
_Reviewer: the agent (gsd-code-reviewer)_
_Depth: deep_
