# Phase 06: Portable 5-Stage Agent Skill & First Target Validation - Pattern Map

**Mapped:** 2026-12-11
**Files analyzed:** 6
**Analogs found:** 6 / 6

## File Classification

| New/Modified File | Role | Data Flow | Closest Analog | Match Quality |
|---|---|---|---|---|
| `skills/incident-triage/SKILL.md` | workflow specification | batch | `docs/SPEC.md` | contract-match |
| `profiles/gsd-core.example.json` | config | transform | `tests/conftest.py` | schema-match |
| `tests/test_skill_contract.py` | test | batch | `tests/test_execute_fork.py` | behavior-match |
| `tests/test_gsd_core_profile.py` | test | transform | `tests/test_config_schema.py` | exact role/data-flow |
| `tests/test_first_target_validation.py` | test | file-I/O / batch | `tests/test_execute_fork.py` | exact role/data-flow |
| `.planning/phases/06-portable-5-stage-agent-skill-first-target-validation/06-FIRST-TARGET-VALIDATION.md` | documentation / evidence ledger | batch | `.planning/phases/05-github-cli-wrapper-plan-executor-unified-cli/05-VERIFICATION.md` | role-match |

All named analogs are tracked (`git ls-files` verified). No install/runtime mirror paths are used.

## Pattern Assignments

### `skills/incident-triage/SKILL.md` (workflow specification, batch)

**Analog:** `docs/SPEC.md`

There is no existing repository `SKILL.md`; copy the executable workflow contract rather than inventing a parallel runtime implementation.

**Five-stage sequence** (lines 119-127):

```markdown
1. Run `incedental --config <profile> cluster`.
2. Verify against the configured base and require `file:line` or fixing-commit evidence.
3. Search upstream open and closed issues before assigning an action.
4. Render, PII-scan payload-only JSON, check mirrors, then present one approval table.
5. Seal selected clusters, preview `execute`, and require separate explicit `--write` approval.
```

**Approval/write boundary** (lines 131-145, 151-164): preserve `status_label`, exact anchors and selected order in the sealed local document; compute the canonical sorted-key SHA-256 digest; never treat the table or preview as write authorization.

**Preview outcome contract** (lines 168-176): use structured receipts, omit raw remote diagnostics/payloads, leave preview free of lock, journal, post, and log effects, and retain approval/journal state for retries.

### `profiles/gsd-core.example.json` (config, transform)

**Analog:** `tests/conftest.py`

**Loadable profile shape** (lines 145-171):

```python
{
    "name": "example-project",
    "log_path": str(tmp_path / "incidents.md"),
    "upstream_repo": "example-org/example-repo",
    "fork_repo": "example-user/example-repo",
    "local_checkout": str(tmp_path / "checkout"),
    "base_ref": "upstream/next",
    "issue_template": ".github/ISSUE_TEMPLATE/bug_report.yml",
    "fork_labels": {"default": ["dogfooding"], "bug": ["bug", "ready-to-fix"]},
    "pii_patterns": ["/home/example-user", "internal-project/"],
    "fields": {"status": "Status", "component": "Produced by", "artifact": "Artifact", ...},
}
```

Substitute the locked public repositories and canonical field labels, but keep paths neutral/example-safe. `src/incedental/config.py` lines 54-83 requires six root keys, allows only the listed optionals, requires four canonical field roles, and requires absolute `log_path` and `local_checkout` after expansion. Keep `issue_template` relative to the checkout.

### `tests/test_skill_contract.py` (test, batch)

**Analog:** `tests/test_execute_fork.py`

**Imports and CLI invocation pattern** (lines 1-18, 409-423): use stdlib `json`, `subprocess`, `sys`, `Path`, typed values, and a bounded subprocess (`check=False`, `capture_output=True`, `text=True`, `timeout=15`) when exercising public CLI interfaces.

**Contract assertion pattern** (lines 451-486): derive expected ordered actions/dispositions independently, assert both public entry points agree, and assert preview preserves a before-snapshot of the log directory and produces zero posts. The skill test should similarly read only the tracked `SKILL.md` and assert the five ordered stages, exact verdict/action vocabulary, two search states, a single approval table, HOLD behavior, and separate `--write` authorization.

### `tests/test_gsd_core_profile.py` (test, transform)

**Analog:** `tests/test_config_schema.py`

**Imports and loader-backed assertion pattern** (lines 1-29, 63-84):

```python
from incedental.config import ProfileError, load_profile
from incedental.models import FieldRole

profile = load_profile(profile_path)
assert profile.upstream_repo == expected_upstream
assert profile.local_checkout == expected_checkout
assert dict(profile.fields) == {FieldRole(role): label for role, label in fields.items()}
```

Copy this loader-first style: adapt a copied example under `tmp_path`/temporary `HOME`, then call `load_profile`; do not merely parse JSON. Add a paired rejection control for private absolute paths/credentials/operator patterns and keep its assertion redacted, following `tests/test_pii.py` lines 63-74.

### `tests/test_first_target_validation.py` (test, file-I/O / batch)

**Analog:** `tests/test_execute_fork.py` with `tests/conftest.py` and `tests/test_fork_mirrors.py`

**Independent select-and-seal fixture pattern** (`tests/test_execute_fork.py` lines 356-405): load the tracked fixture, replace only temporary log path and parser-derived anchors, then independently seal it with canonical JSON and SHA-256. Keep real/private input outside the fixture.

```python
payload.pop("approval_digest", None)
json_bytes = json.dumps(
    payload, ensure_ascii=True, sort_keys=True, separators=(",", ":"), allow_nan=False
).encode("utf-8")
approval.document["approval_digest"] = hashlib.sha256(json_bytes).hexdigest()
```

**Read-only/write paired control** (`tests/test_execute_fork.py` lines 451-500): snapshot bytes and directory entries before preview; assert preview has zero posts and an unchanged snapshot; run the same sealed case with `--write` only as the failing control and assert observable fixture effects.

**Fake-`gh` boundary** (`tests/conftest.py` lines 122-141): install an executable fake on `PATH`, point it at a temporary state directory, remove token environment variables, and record calls. Extend it with an explicit read-only allowlist for lexical search and `gh api --method GET`; reject `issue create`, `issue comment`, and any non-GET API before fixture state changes.

**Mirror ambiguity/unavailable contract** (`tests/test_fork_mirrors.py` lines 254-273): pair a successful complete listing with malformed/incomplete/failed listings, require `missing is None` on failure, and ensure raw remote stderr never reaches reported output.

### `06-FIRST-TARGET-VALIDATION.md` (documentation / evidence ledger, batch)

**Analog:** `.planning/phases/05-github-cli-wrapper-plan-executor-unified-cli/05-VERIFICATION.md`

**Evidence layout** (lines 1-48, 134-160): begin with phase metadata, current status, covered files/digest and unverified count; then use compact behavior/result tables tied to named tests and exit-status evidence. State live GitHub prerequisites separately from deterministic offline controls.

For Phase 06, record only sanitized aggregate counts, pinned OID, command classes/exit states, issue 1-10 mirror classifications, byte/metadata equality, and `PREVIEWED` or `HOLD(reason)`. Do not include raw incident text, private absolute paths, search terms, draft bodies, credentials, or raw remote diagnostics.

## Shared Patterns

### Profile loading and validation

**Sources:** `src/incedental/config.py` lines 54-83, 404-463; `tests/test_config_schema.py` lines 63-97
**Apply to:** example profile and its test

Use `load_profile` as the authoritative validation step. It rejects invalid UTF-8/JSON/schema/path values before constructing the immutable `Profile`; test all intended mappings from the loaded object, not raw JSON.

### PII-safe output with a paired negative control

**Source:** `tests/test_pii.py` lines 47-74

```python
assert main(args) == 0
assert json.loads(result.out)["passed"] is True

assert main(args) == 2
assert scan["passed"] is False
assert "fixture-user" not in result.out
```

**Apply to:** profile, skill, offline first-target test, and sanitized report. Passing payloads are required, but the guard claim also needs a synthetic unsafe payload that blocks without echoing the private value.

### Preview is the write boundary

**Sources:** `docs/SPEC.md` lines 168-176; `tests/test_execute_fork.py` lines 451-500
**Apply to:** skill instructions and first-target proof

Preview must have no log, directory, journal, or fake-remote effects. The corresponding `--write` fake-remote control proves the harness can observe a mutation; the live first-target procedure stops at preview or HOLD.

### Unavailable remote state stays unresolved

**Source:** `tests/test_fork_mirrors.py` lines 254-273
**Apply to:** duplicate search/mirror rows and live report

Treat nonzero or incomplete discovery as unavailable (`missing: null`), preserve a fixed safe reason, and never infer absence or authorize creation from that condition.

## No Analog Found

None. There is no same-role repository `SKILL.md`, but the tracked `docs/SPEC.md` workflow is a concrete contract analogue; do not copy an external or runtime-mirrored skill.

## Metadata

**Analog search scope:** `docs/`, `src/incedental/`, `tests/`, and tracked Phase 05 evidence
**Files scanned:** 10 candidate files; 6 tracked analogs read
**Pattern extraction date:** 2026-12-11
