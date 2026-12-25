---
phase: 09
phase_name: "Ownership Routing and GitHub Publication"
project: "Incedental"
generated: "2026-12-25"
counts:
  decisions: 8
  lessons: 6
  patterns: 5
  surprises: 4
missing_artifacts: []
---

# Phase 09 Learnings: Ownership Routing and GitHub Publication

## Decisions

### Remote recovery reads keep the current-grant requirement
After an interrupted create, GitHub is contacted only under a current grant. Without one, a confirmed effect is returned from local state with remediation denied, and a pending create tells the operator to renew the grant, which reconciles and never reposts.

**Rationale:** Keeps revocation absolute and matches approved Plan 09-05; duplicates are prevented either way.
**Source:** 09-UAT.md, 09-REVIEW-FIX.md (CR-01)

### Possibly sent is irreversible
Once the prepared-to-dispatching compare-and-swap commits, every retry is reconciliation by marker and identity only, even when no marker is visible yet.

**Rationale:** A second POST can never be justified by an unknown outcome.
**Source:** 09-05-SUMMARY.md

### The grant is selected inside the trusted store, never named by the caller
The authority service resolves the single current exact-scope grant; the ordinary CLI cannot name one.

**Rationale:** Removes a caller-controlled input from the authorization path.
**Source:** 09-02-SUMMARY.md

### A new post requires the profile's private-data patterns
`ensure-issue` refuses a new post without `--config`; the policy pins a digest of the profile's patterns and a post goes out only under that pinned set. Only the patterns are pinned, not the whole profile.

**Rationale:** The built-in rules alone let a payload blocked by a custom pattern be published; pinning the whole profile would cancel grants on every unrelated profile edit.
**Source:** .planning/reviews/phase-09-external/SUMMARY.md (round 1, issues #50–#55; operator decision #64)

### Linking an existing upstream issue is explicit
`link-issue` links an issue the operator or agent names, after checking grant, state, attribution and a recorded identifier. Matches are never linked automatically.

**Rationale:** A match can rest on one shared word, and a wrong link would authorize a fix against the wrong issue.
**Source:** .planning/reviews/phase-09-external/SUMMARY.md (rounds 5–6)

### A grant is bound to the policy revision it was issued under
`register_task_grant` requires the reviewed `policy_revision`; a policy change revokes the issue's grants and an unbound grant authorizes nothing.

**Rationale:** The operator's approval covers one policy. `record-policy` stays in the agent CLI because loosening the policy now costs the agent its own grant.
**Source:** .planning/reviews/phase-09-external/SUMMARY.md (rounds 8–9, issues #64, #65)

### Dismissing a false duplicate match is an operator-only Python call
`dismiss_duplicate_match` covers one upstream number for one local issue, has no agent command, and is refused for a linked issue and while a create is unreconciled.

**Rationale:** Wider matching makes false matches more likely; an agent must not clear its own hold.
**Source:** .planning/reviews/phase-09-external/SUMMARY.md (rounds 9–10)

### Same-version capability completion for schema 4
Tables added after schema 4 first existed are created in place when a writer opens the store; the version number does not change while the schema is unreleased.

**Rationale:** Avoids a version bump per late table before any release.
**Source:** 09-02-SUMMARY.md

---

## Lessons

### A passed verification did not mean the approved plan was met
The phase was marked passed with all eight internal review findings fixed, yet the first external round reproduced six defects, two of which contradicted the approved plan (verifier policy ignored; profile patterns not applied when posting).

**Context:** The run's own reviewers and verifier shared the implementer's reading of the plan. Ten external rounds each found something real.
**Source:** 09-VERIFICATION.md, .planning/reviews/phase-09-external/SUMMARY.md

### Tests that stop before dispatch keep the suite green over real defects
Many tests asserted only a reason code or exercised a wrapper, so the suite stayed green through every defect the reviews found.

**Context:** The fixes that held were the ones whose test drove the real entry point to the send and whose guard was removed in a scratch copy to confirm the test fails.
**Source:** .planning/reviews/phase-09-external/SUMMARY.md (residual risks and test gaps)

### Fixes written under review need review themselves
One fix introduced a regression, and the first implementation of the grant-to-policy decision revoked grants on change without recording the binding, which the next round showed was insufficient.

**Context:** Budget a confirmation pass limited to the fix diff after any blocker fix.
**Source:** .planning/reviews/phase-09-external/SUMMARY.md (rounds 9–10)

### A single reviewer family is not enough
Rounds 1–5 came from one model; a second family found a different class of defect (proof contradicting the report, policy changing mid-call) as soon as it was added.

**Context:** A dropped lane (agy quota) left one family for five rounds.
**Source:** .planning/reviews/phase-09-external/SUMMARY.md (lanes table)

### Fix commits need a live attributed issue
The commit hook rejects a `fix` subject without a GitHub issue carrying attribution; during planned execution a missing planned behaviour is committed as `feat`.

**Context:** File the issue with introduction commit and missed safeguard before starting the fix.
**Source:** 09-04-SUMMARY.md

### Test time budgets vary widely on this host
The same gate ran in 60 s, exceeded 90 s, and passed in 165 s; fork tests time out under load and pass on rerun.

**Context:** Use bounded reruns and the CI Hypothesis profile before treating a timeout as a failure.
**Source:** 09-03-SUMMARY.md, 09-05-SUMMARY.md

---

## Patterns

### Recheck authority at every use, inside the write transaction
Grant, policy revision, issue state, proof and dismissal are rechecked after each remote read and again in the transaction that records the effect.

**When to use:** Any action whose authority can change while a remote call is in flight.
**Source:** 09-01-SUMMARY.md, .planning/reviews/phase-09-external/SUMMARY.md

### Bind the exact bytes and their provenance into one action digest
The action binding covers the marker-bearing bytes, destination, policy and template facts, grant scope, the completed investigation and its proof.

**When to use:** Whenever a prepared effect may be sent later than it was authorized.
**Source:** 09-05-SUMMARY.md

### Typed inventory with a compatibility wrapper
All listing reads go through one typed parser that keeps issues and pull requests distinct; the legacy issue-only function projects from it.

**When to use:** Closing a blind spot in a shared reader without changing its public type.
**Source:** 09-03-SUMMARY.md

### Property test plus mutation control for each guard
Each "never" rule has a Hypothesis property over real stores, and each guard is removed in a scratch copy to confirm a test fails.

**When to use:** Security and state-transition rules; alongside, not instead of, example tests.
**Source:** 09-01-SUMMARY.md, .planning/reviews/phase-09-external/SUMMARY.md

### Review snapshot with drift check
Reviewers work in a `git archive` snapshot that is compared with a fresh archive afterwards.

**When to use:** Every external review that may run checks.
**Source:** .planning/reviews/phase-09-external/SUMMARY.md

---

## Surprises

### OWN-01's "retrieve" half was missing from a phase marked complete
Incedental found a matching open issue and stopped; no command could link it.

**Impact:** A new command (`link-issue`) and wider duplicate matching were added after verification.
**Source:** .planning/reviews/phase-09-external/SUMMARY.md (round 5)

### External review took ten rounds and did not fully converge
Each round found reproduced defects, narrowing from private data reaching a post to an ordering gap around an operator dismissal.

**Impact:** About a day of fixes after the phase was verified; remaining findings are tracked in #66 for a hardening pass before v1.1.
**Source:** .planning/reviews/phase-09-external/SUMMARY.md

### Two uv versions on PATH broke the offline wheel build
The installed-wheel tests could not start under the newer uv that comes first on PATH; they pass with the version CI pins.

**Impact:** Installed-command checks must run with the pinned uv; a plain `uv` still fails locally.
**Source:** 09-01-SUMMARY.md (uv cache issue), .planning/reviews/phase-09-external/SUMMARY.md

### Existing stores stop authorizing after the upgrade
Grants issued before the policy binding authorize nothing, and a policy needs a new revision recorded with `--config` before anything can be posted.

**Impact:** Operator action is required once per store; acceptable because schema 4 is unreleased.
**Source:** .planning/reviews/phase-09-external/SUMMARY.md (round 9)
