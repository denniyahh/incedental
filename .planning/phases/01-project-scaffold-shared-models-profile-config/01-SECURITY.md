---
phase: "1"
slug: "project-scaffold-shared-models-profile-config"
status: verified
# threats_open = count of OPEN threats at or above workflow.security_block_on severity (the blocking gate)
threats_open: 0
asvs_level: 1
created: "2026-12-04"
---

# Phase 1 — Security

> Per-phase security contract: threat register, accepted risks, and audit trail.

---

## Trust Boundaries

| Boundary | Description | Data Crossing |
|----------|-------------|---------------|
| PyPI → developer environment | third-party dev-tool wheels and the uv_build backend enter the host | dev toolchain packages |
| src/incedental → runtime users | anything imported at runtime ships to every CLI user | runtime imports |
| operator/agent argv → CLI | arguments and the `--config` path are untrusted input | argv |
| profile file → loader / validator | file bytes are untrusted until decoded and every check passes | operator-authored JSON |
| CLI stderr/exit code → Phase 6 agent skill | the skill branches on exit codes and parses stderr | diagnostics |
| profile values → later phases (gh argv, parser, PII scanner) | accepted values flow into subprocess argv and regex compilation | repo names, regexes |
| diagnostics → terminal, agent transcripts | stderr can end up in shared logs | error text (may touch PII patterns) |
| profile path values → later file reads and writes | log_path rewritten in Phase 2; issue_template read in Phase 4 | filesystem paths |

---

## Threat Register

| Threat ID | Category | Component | Severity | Disposition | Mitigation | Status |
|-----------|----------|-----------|----------|-------------|------------|--------|
| T-1-01 | Tampering | src/incedental imports | medium | mitigate | `tests/test_packaging.py` stdlib-only import scan + must-trip control; `dependencies = []` pinned | closed |
| T-1-02 | Tampering | uv.lock sources | medium | mitigate | all 13 registry lines are `https://pypi.org/simple` (guard command passes); `uv sync --locked` | closed |
| T-1-SC | Tampering | dev toolchain install | high | mitigate | resolve-only lock, blocking-human approval recorded in 01-01-SUMMARY, uv.lock hash unchanged across sync | closed |
| T-1-03 | Tampering | argparse usage errors | medium | mitigate | `_Parser.error` (`src/incedental/cli.py:26`) exits 1; `test_missing_config_exits_1_with_argparse_message` | closed |
| T-1-04 | Tampering | stderr under FORCE_COLOR | low | mitigate | `color=False` on parser and subparsers (`cli.py:33,37`); ANSI test with colour-positive control | closed |
| T-1-05 | Spoofing | profile selection | medium | mitigate | `--config` `required=True`, no default or env fallback (`cli.py:34`) | closed |
| T-1-06 | Information disclosure | error output | low | mitigate | OSError → `ProfileReadError` one-liner (`config.py:310`); tests assert exact stderr | closed |
| T-1-07 | Elevation of privilege | subcommand dispatch | high | mitigate | `load_profile` before dispatch (`cli.py:54`); `test_stub_not_reached_when_profile_is_malformed` | closed |
| T-1-08 | Tampering | unknown top-level keys | high | mitigate | keys outside `REQUIRED_KEYS + OPTIONAL_KEYS` rejected (`config.py:282`); `test_rejects_unknown_top_level_key` | closed |
| T-1-09 | Tampering | duplicate JSON keys | high | mitigate | `object_pairs_hook=_ProfileObject` (`config.py:317`); root and nested duplicate tests | closed |
| T-1-10 | Denial of service | empty pii_patterns entry | medium | mitigate | non-empty string rule; `test_rejects_empty_string_value` | closed |
| T-1-11 | Information disclosure | pii_patterns error messages | medium | mitigate | index + position only, `exc.msg` dropped (`config.py:192-194`, commit ec7e3b8, decision in STATE.md); `test_rejects_pattern_without_quoting_its_group_name` | closed |
| T-1-12 | Tampering | repo values reaching gh argv | medium | mitigate | `REPO_PATTERN` fullmatch requires alphanumeric first char, rejects `.`/`..` (`config.py:73,170`) | closed |
| T-1-13 | Denial of service | catastrophic backtracking in operator pii pattern | low | accept | see Accepted Risks Log | closed |
| T-1-14 | Tampering | issue_template path traversal | high | mitigate | reject absolute/`~`, `normpath(checkout / value)` must be `is_relative_to(checkout)` (`config.py:246-251`); parametrised must-trip tests | closed |
| T-1-15 | Tampering | relative log_path / local_checkout | medium | mitigate | still-relative after `expanduser` is a profile error (`config.py:231-235`); `test_rejects_relative_*` | closed |
| T-1-16 | Tampering | symlink inside local_checkout pointing outside | medium | transfer | transferred to Phase 4 render-template: `resolve(strict=True)` both paths and repeat containment; recorded in 01-05-SUMMARY next-phase notes | closed |
| T-1-25 | Denial of service | Dot-only profile paths | medium | mitigate | Both profile fields reject dot-only paths with the expected diagnostic and exit 2 in the real-process regression tests. | closed |
| T-1-26 | Tampering | Current-user home expansion | medium | mitigate | The child-process tests distinguish explicit root, ordinary and empty POSIX HOME and cover the relative dot-prefixed tilde case. | closed |

*Status: open · closed · open — below high threshold (non-blocking)*
*Severity: critical > high > medium > low — only open threats at or above workflow.security_block_on count toward threats_open*
*Disposition: mitigate (implementation required) · accept (documented risk) · transfer (third-party)*

SUMMARY threat flag (01-04, `re.error` messages quoting pattern fragments) is resolved by T-1-11's position-only fix.

---

## Accepted Risks Log

| Risk ID | Threat Ref | Rationale | Accepted By | Date |
|---------|------------|-----------|-------------|------|
| AR-1-01 | T-1-13 | Patterns are authored by the operator for their own profile; load-time only checks compile validity. Phase 4's scanner owns runtime limits. | 01-04-PLAN threat model (disposition: accept) | 2026-12-04 |

---

## Security Audit Trail

| Audit Date | Threats Total | Closed | Open | Run By |
|------------|---------------|--------|------|--------|
| 2026-12-04 | 17 | 17 | 0 | gsd-secure-phase (L1 grep-depth, orchestrator; auditor skipped per ASVS-1 short-circuit) |
| 2026-12-09 | 2 | 2 | 0 | Phase 01 gap audit for T-1-25 and T-1-26 using the RED and GREEN evidence in 01-09-SUMMARY.md |

---

## Sign-Off

- [x] All threats have a disposition (mitigate / accept / transfer)
- [x] Accepted risks documented in Accepted Risks Log
- [x] `threats_open: 0` confirmed
- [x] `status: verified` set in frontmatter

**Approval:** verified 2026-12-04
