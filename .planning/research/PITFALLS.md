# Pitfalls Research

**Domain:** Lossless markdown incident-log parsing, deterministic clustering, stdlib YAML issue-template parsing, fail-closed PII scanning, and idempotent GitHub/fork issue automation via `gh`
**Researched:** 2026-12-04
**Confidence:** HIGH (verified against real-world 200-entry incident log structure, target `.github/ISSUE_TEMPLATE/bug_report.yml`, and `gh` CLI v2.106.1 behavior)

## Critical Pitfalls

### Pitfall 1: Naive Markdown Splitting Corrupts Entries Inside Code Fences and Loses Unstructured Sections

**What goes wrong:**
Splitting an incident log with `re.split(r"^## ", text, flags=re.M)` or assuming every `## ` heading follows an exact 3-part `YYYY-MM-DD — <project> — <artifact>` format with a mandatory `- **Status:**` bullet causes three silent failures:
1. Preamble example templates inside fenced code blocks (` ```markdown ... ## YYYY-MM-DD ... ``` `) are parsed as real `open` incidents.
2. Entries whose headings contain a parenthetical date qualifier (`## YYYY-MM-DD (note) — ...`) or 4+ em-dash segments fail to parse or truncate their artifact name.
3. Historical entries missing `- **Status:**` (or using variant field labels like `Exact fix` / `Producing command`, or freeform prose without `- **Field:**` bullets) are either dropped or crash `apply-status` when trying to rewrite a nonexistent `Status:` line.

**Why it happens:**
Append-only logs maintained by multiple agents and humans over months inevitably drift from the preamble template. In real 200-entry logs, fenced template examples, 4-segment headings, missing `Status:` lines, addendum bullets (`Follow-up`, `Also seen`), and non-template status tokens (`closed`, `bypassed`) all appear naturally.

**How to avoid:**
- Parse line-by-line with an explicit fenced-code-block state machine (` ``` ` / `~~~`) so `## ` headings inside fences are never treated as entry boundaries.
- Store exact byte/line spans `(start_line, end_line, status_line_index | None)` for every entry and treat unknown/extra bullets and prose as opaque preserved slices.
- Split headings defensively: extract leading `YYYY-MM-DD` with a regex, treat the remainder as free text (splitting on `—` with `maxsplit=2` or optional parts rather than unpacking exactly 3 elements).
- Normalize `status_kind` from the first token before whitespace, `(`, or `—`, and explicitly support `open`, `triaged`, `upstreamed`, `wont-fix`, `closed`, `bypassed`, plus `missing` when no `Status:` line exists.
- In `apply-status`, when an entry has `status_line_index is None`, either refuse with a clear diagnostic or insert a `- **Status:** ...` line immediately after the heading (controlled by explicit policy, never silently skipping).

**Warning signs:**
- Entry count from `parse` is `N + 1` (the extra entry is the preamble template block).
- `apply-status` dry-run diff touches lines outside targeted `Status:` bullets or shifts line numbers for later updates in the same batch.
- Entries with `Status: open (recurrence; https://github.com/...)` or `Status: bypassed (upstream https://...)` are misclassified as un-linked because only `status_kind == "upstreamed"` was checked for URLs.

**Phase to address:**
Phase 2 (Lossless Parser & Atomic Updater)

---

### Pitfall 2: Cross-Device Atomic Write Failures (`EXDEV`) and Symlink Clobbering in `apply-status`

**What goes wrong:**
Using `tempfile.NamedTemporaryFile(delete=False)` with default `dir=None` creates the temporary file in `/tmp`. On Linux distributions where `/tmp` is RAM-backed `tmpfs` (such as Fedora Kinoite/Silverblue) while the incident log lives on the home filesystem, `os.replace(tmp_path, log_path)` raises `OSError: [Errno 18] Invalid cross-device link`. Additionally, if `log_path` is a symlink (common in dotfile setups), `os.replace` replaces the symlink itself with a regular file, breaking the symlink, and default `NamedTemporaryFile` permissions (`0600`) silently alter the target file's permissions.

**Why it happens:**
Developers test `tempfile` + `os.replace` in `pytest`'s `tmp_path` (where both source and temp are on `/tmp`), so cross-filesystem `EXDEV` never triggers in unit tests.

**How to avoid:**
- Resolve symlinks first (`target = log_path.resolve(strict=True)`) so updates write to the real file, not over the symlink.
- Create the temp file in the target's own directory: `tempfile.NamedTemporaryFile(dir=target.parent, prefix=f".{target.name}.", suffix=".tmp", delete=False)`.
- Preserve original file permissions (`os.chmod(tmp_path, stat.S_IMODE(target.stat().st_mode))`), flush + `os.fsync(f.fileno())` before closing, then `os.replace(tmp_path, target)`.
- Wrap in `try/except` that unlinks `tmp_path` on any failure so failed runs never leave orphan `.tmp` files.
- Preserve exact line endings (`\n` vs `\r\n`) and trailing newline presence by operating on raw line slices (`splitlines(keepends=True)`) rather than `splitlines()` + `"\n".join(...)`.

**Warning signs:**
- `EXDEV` error only on real host runs, never in `pytest`.
- `git diff` after `apply-status --write` shows CRLF/LF conversion, a missing/added trailing EOF newline, or file mode `100644 -> 100600`.
- Dotfile symlink replaced by a regular file.

**Phase to address:**
Phase 2 (Lossless Parser & Atomic Updater)

---

### Pitfall 3: Line-by-Line Regex YAML Parsing Breaks on GitHub Issue Form Block Scalars (`|`)

**What goes wrong:**
Writing a zero-dependency YAML parser for `.github/ISSUE_TEMPLATE/*.yml` using flat regexes (e.g., matching `- type:`, `label:`, `options:`) breaks immediately on real GitHub issue forms. Literal block scalars (`description: |`, `value: |`, `placeholder: |`) contain markdown lists (`- Claude Code`, `1. Install...`), bold colons (`**How to retrieve:**`), blockquotes (`> **Privacy Notice:**`), and blank lines. A naive regex parser mistakes lines inside a `|` block for top-level YAML keys or sequence items, corrupting extracted field labels, injecting bogus dropdown options, or misreading `validations: {required: true}`.

**Why it happens:**
GitHub Issue Forms (`.github/ISSUE_TEMPLATE/*.yml`) use a richer YAML subset than simple key-value configs: document start markers (`---`), flow lists (`labels: ["bug", "needs-triage"]`), nested mappings (`attributes`, `validations`), sequences of mappings (`body`, `options`), escaped quotes inside double-quoted strings (`\"version\"`), and multiline block scalars (`|`, `|-`, `>`).

**How to avoid:**
- Implement a small, indentation-aware state-machine YAML subset parser specifically for GitHub Issue Form schemas:
  - Skip `---` document markers and `#` comments (only outside quotes/block scalars).
  - Track indentation depth on every line; when a key's value is `|`, `|-`, `|+`, `>`, or `>-`, consume all subsequent lines with `indent > key_indent` (plus blank lines) as raw literal text without parsing keys or `- ` items inside them.
  - Handle both block sequences (`- item`) and single-line flow sequences (`["a", "b"]`).
  - Handle double-quoted string unescaping (`\"`, `\\`, `\n`) and single-quoted strings (`''`).
- Respect GitHub's exact Issue Form rendering rules:
  - Skip `type: markdown` elements (informational banners only; GitHub does not render them as `###` headings in submitted issues).
  - Render `input`, `textarea`, `dropdown`, and `checkboxes` as `### <attributes.label>` sections.
  - Wrap `textarea` bodies with `attributes.render` (e.g. `shell`, `json`, `markdown`) in fenced code blocks (` ```<render> ... ``` `).
  - Render `checkboxes` options as `- [x] <option.label>` (for required/checked items).
- Fall back cleanly to a standard template if `issue_template` is absent or unparseable, while emitting a clear warning (never silently producing a half-parsed broken form).

**Warning signs:**
- `render-template` outputs markdown list items from `description: |` as if they were issue form fields or dropdown options.
- `type: markdown` privacy notices appear as `### None` headings in generated drafts.
- Upstream triage bots reject newly created issues for missing required `### <label>` headings.

**Phase to address:**
Phase 4 (Template Renderer & PII Guard)

---

### Pitfall 4: PII Guard Bypassed by Encoded Paths, Variant OS Roots, and Unscanned Surfaces

**What goes wrong:**
A PII guard that only checks configured `pii_patterns` plus `/(home|Users)/[^/\s]+` lets real PII leak into public upstream GitHub issues in four ways:
1. **Encoded path slugs**: Tooling like Claude Code encodes project paths with dashes instead of slashes (`-var-home-<user>-Github-...`, `-home-<user>-...`), and URLs encode slashes as `%2Fhome%2F<user>`. A slash-only regex misses all of these.
2. **Windows & variant Linux paths**: `C:\Users\<user>`, `/var/home/<user>` (Fedora Silverblue/Kinoite), `/root/...`, and `file:///home/<user>`.
3. **Unscanned payload surfaces**: Scanning only the issue `body` while forgetting the issue `title`, `comment` body, or fork-mirror body (if the fork is public) allows leaks in titles (e.g., `Bug in <private-repo> worktree`).
4. **Secret patterns & over-broad false positives**: Missing common token prefixes (`ghp_`, `github_pat_`, `sk-`, `AKIA`, `Bearer <jwt>`, private keys `-----BEGIN .* PRIVATE KEY-----`), OR flagging benign documentation examples (e.g., `/Users/yourname/` from an upstream issue template's own privacy notice) if template boilerplate isn't separated from user content.

**Why it happens:**
PII scanners are often tested only against a single `/home/alice/project` string without testing encoded paths, secrets, titles, or negative controls (must-trip AND must-pass fixtures).

**How to avoid:**
- Build a layered fail-closed scanner in `pii.py`:
  - User-configured `pii_patterns` (compiled case-insensitively by default or configurable, supporting literal substrings and regexes).
  - Built-in path detectors covering:
    - Unix/macOS/immutable-Linux: `/(?:var/)?(?:home|Users)/[^/\s'"`<>]+`
    - Dash-encoded paths (Claude/session dirs): `-(?:var-)?(?:home|Users)-[A-Za-z0-9._-]+`
    - URL-encoded paths: `%2[Ff](?:var%2[Ff])?(?:home|Users)%2[Ff][^%\s'"`<>]+`
    - Windows paths: `[A-Za-z]:\\Users\\[^\\\s'"`<>]+`
  - Built-in secret/credential detectors: GitHub tokens (`gh[pousr]_[A-Za-z0-9_]{20,}`, `github_pat_[A-Za-z0-9_]{20,}`), OpenAI/Anthropic/AWS keys (`sk-[A-Za-z0-9_-]{20,}`, `AKIA[0-9A-Z]{16}`), PEM private keys, `Bearer <token>`, and non-noreply email addresses (allowlisting `noreply@github.com` / `example.com`).
  - Auto-derive the current host username (`getpass.getuser()` / `Path.home().name`) as an optional defense-in-depth warning/match when present in path-like contexts.
- Scan **every** outbound text field in `execute`: upstream issue `title`, upstream issue `body`, upstream `comment` body, AND fork-mirror `title`/`body`.
- Require both **must-trip** (planted fake `/var/home/<user>`, `-var-home-<user>-...`, fake `ghp_...` token, configured project name) and **must-pass** (clean redacted draft with `/home/REDACTED/` or `~/...`) tests.

**Warning signs:**
- `pii-check` passes on a fixture containing `-var-home-alice-Github-secretproj` or `C:\Users\alice\repo`.
- `execute` calls `pii-check` only on `body` and skips `title`.
- `pii-check` exits 0 when given an empty/unreadable file or invalid regex in `pii_patterns` (fail-open instead of fail-closed).

**Phase to address:**
Phase 4 (Template Renderer & PII Guard) and Phase 5 (GitHub Wrapper & Executor)

---

### Pitfall 5: `gh` CLI Silent Truncation (`--limit 30`), Missing `--include-prs`, and Rate-Limit Failures

**What goes wrong:**
1. **`check-fork-mirrors` duplicates mirrors after issue #30**: `gh issue list --repo <fork_repo> --state all --json ...` defaults to `--limit 30`. Once a fork has 31+ issues, older mirrors silently drop off the list and `incedental` creates duplicate fork tracking issues.
2. **Upstream duplicate search misses PRs and closed issues**: `gh search issues` also defaults to `--limit 30`, excludes PRs unless `--include-prs` is passed, and rejects `--state all` (valid values are only `open` or `closed`; omitting `--state` searches both).
3. **Search API rate limit (30 req/min)**: Fanning out parallel `gh search issues` calls across 20+ clusters in Stage 3 trips GitHub's 30 requests/minute Search API limit, causing `HTTP 403 API rate limit exceeded` and causing agents to falsely conclude "no upstream match found" → filing duplicate upstream issues!
4. **Label failures on `gh issue create`**: Passing `--label` for a label that doesn't exist in `fork_repo` fails the entire `gh issue create` call (`could not add label: '...' not found`). Passing `--label` on an upstream repo where the user lacks triage permissions can either fail or be silently stripped.
5. **Passing large/multiline bodies via `--body` argv**: Special characters, leading dashes, or very large bodies on argv are brittle; `--body-file -` (stdin) is strictly safer.

**Why it happens:**
`gh` CLI defaults are optimized for interactive terminal display (30 rows, open issues only), not exhaustive programmatic deduplication.

**How to avoid:**
- In `check-fork-mirrors`, pass `--limit 1000` (or use `gh api --paginate repos/{owner}/{repo}/issues?state=all&per_page=100` to be completely immune to any limit cap, filtering out PRs via `"pull_request" not in item`).
- Match fork mirrors deterministically by parsing `upstream_repo#NNN` AND full URL `https://github.com/<upstream_repo>/issues/NNN` (case-insensitive on repo owner/name) across both fork issue `title` and `body`, using word/digit boundaries (`(?<!\d)NNN(?!\d)`) so `#12` never falsely matches `#123`!
- In upstream search, omit `--state` (to include both open and closed), pass `--include-prs` when searching for fixing PRs, and treat any non-zero `gh` exit or rate-limit stderr as a **hard error / retryable pause**, NEVER as "0 duplicates found".
- For `gh issue create` and `gh issue comment`, always pass `--body-file -` via `subprocess.run(..., input=body, text=True, check=True)`.
- Before creating fork issues with `fork_labels`, either verify labels exist (or ensure/filter them, or warn cleanly) so a missing label in `fork_repo` never aborts execution halfway through a batch.

**Warning signs:**
- `check-fork-mirrors` returns 30 items exactly (silent truncation!).
- Upstream duplicate search reports "0 matches" during a burst of parallel searches (swallowed 403 rate limit).
- Fork mirror check thinks upstream `#1` is already mirrored because fork issue `#5` mentions upstream `#10` or `#12`.

**Phase to address:**
Phase 5 (GitHub Wrapper & Executor) and Phase 6 (Agent Skill)

---

### Pitfall 6: Non-Idempotent Partial Failures During Multi-Cluster `execute --write`

**What goes wrong:**
In a batch of 10 approved clusters, `execute --write` creates upstream issue #5001 for Cluster 1, creates upstream issue #5002 for Cluster 2, then fails on Cluster 3 (network blip, missing fork label, or rate limit) and exits before calling `apply-status --write`. Because the incident log was never updated with `#5001` and `#5002`, re-running the workflow does not know Cluster 1 and Cluster 2 were already filed and risks filing duplicate upstream issues.

**Why it happens:**
Treating `execute` as "do all GitHub writes first, then call `apply-status --write` once at the end" leaves the local log out of sync with GitHub whenever any step mid-batch fails.

**How to avoid:**
- Persist progress **incrementally per cluster** (checkpointing `apply-status --write` after each completed cluster's GitHub action, or writing a durable execution journal and flushing `apply-status` in a `finally` block for all clusters that succeeded before the error).
- Order each cluster's operations so the most irreversible external write is recorded immediately:
  1. Pre-flight: run `pii-check` on ALL clusters in the plan before mutating anything.
  2. For each cluster: execute upstream action → immediately record upstream URL in local log (or journal) → execute idempotent fork mirror (checking existing mirrors first) → update log status.
- Make `execute` resumable: if an approved plan is re-run, skip clusters whose entries in `log_path` already contain the target `upstream_repo#NNN` URL.

**Warning signs:**
- `execute` loops over all clusters and only calls `apply_status()` after the loop finishes.
- No test simulating a `gh` failure on cluster 2 of 3 to verify cluster 1's status was still persisted and re-running doesn't duplicate cluster 1.

**Phase to address:**
Phase 5 (GitHub Wrapper & Executor)

---

### Pitfall 7: Over-Merging or Under-Merging in Deterministic Clustering + Unparsed Version Strings

**What goes wrong:**
1. **Over-merging**: Grouping strictly by `(component, artifact)` collapses completely unrelated bugs that happen to touch the same central file (e.g., `.planning/STATE.md` or `.planning/ROADMAP.md` in `gsd-core` has 40+ entries spanning 10+ distinct bugs!). If clustered into one giant bucket, verification misses distinct defects or merges unrelated bugs into one incoherent upstream issue.
2. **Under-merging**: Failing to normalize artifacts (e.g., `.planning/STATE.md in <project>/.worktrees/phase-48` vs `/var/home/<user>/Github/<project>/.worktrees/phase-49/.planning/STATE.md` vs `STATE.md`) or commands with phase-specific arguments (`state.begin-phase --phase 48 ...` vs `state.begin-phase --phase 49 ...`) splits recurrences of the exact same bug into dozens of single-entry clusters, wasting LLM verification tokens.
3. **Broken version comparison**: Real logs mix `@org/pkg 1.23.0`, raw JSON `{"packageName":"...","version":"1.20.1"}`, **backtick-wrapped JSON** `` `{"packageName":"...","version":"1.20.1"}` ``, prose-prefixed `source checkout @org/pkg 1.21.0`, and datestamp/unknown strings. String comparison (`"1.9.0" > "1.22.0"` is `True`!) or failing to strip backticks misclassifies `min_version_for_active` recency.

**Why it happens:**
Developers normalize only whitespace/case without stripping worktree prefixes, phase numbers, or CLI flag arguments, and forget that markdown inline code backticks wrap JSON version strings.

**How to avoid:**
- Normalize `artifact` by stripping leading worktree/repo paths and extracting canonical relative paths (e.g. `.planning/STATE.md`) and stripping numeric phase/plan IDs (`48-04-PLAN.md` → `<N>-<N>-PLAN.md`).
- Normalize `component` by extracting the canonical subcommand/agent name (e.g. `state.begin-phase`, `gsd-planner`) and stripping invocation-specific flags (`--phase 48`, `--name "..."`).
- Use a two-tier clustering key: first bucket by normalized `(component, artifact)`, then sub-cluster within large buckets using deterministic token similarity (e.g. Jaccard / TF-IDF cosine over `summary` + heading keywords with a tuned threshold) so distinct bugs on hot files like `STATE.md` stay separate while recurrences merge.
- Parse versions by stripping surrounding backticks/quotes first, attempting `json.loads` for `{"version": ...}`, then falling back to a semver regex `(\d+)\.(\d+)\.(\d+)` converted to `tuple[int, int, int]` for true numeric comparison (never lexicographical string compare), returning `None` for unparseable/unknown versions.
- Ensure cluster IDs and ordering are **100% deterministic** across runs (sort entries by stable anchor, sort clusters deterministically by `(newest_version, entry_count, first_anchor)`).

**Warning signs:**
- A single cluster contains >20 entries with wildly different summaries on a shared file like `STATE.md`.
- Identical bugs from two different worktrees or phase numbers land in separate clusters.
- Version `"1.9.0"` is treated as newer than `"1.22.0"`, or backtick-wrapped JSON versions parse as `unknown`.

**Phase to address:**
Phase 2 (Version parsing in `parser.py`) and Phase 3 (Deterministic Clustering in `cluster.py`)

---

### Pitfall 8: AI Verification Hallucinations, Stale Local Checkouts, and Noisy Upstream Comments

**What goes wrong:**
In the 5-stage agent skill (`skills/incident-triage/SKILL.md`):
1. **Verifying against stale local branch**: Running Stage 2 verification without `git fetch` + inspecting `base_ref` (e.g., `upstream/next`) verifies against an outdated local `main` and files bugs that were already fixed weeks ago upstream.
2. **Unverified verdicts**: An LLM verification subagent guesses `new-upstream-bug` from the incident log description alone without actually reading `local_checkout` at `base_ref`, leading to embarrassing upstream issues citing deleted files or renamed functions.
3. **Noisy `ADD_EVIDENCE` comments**: Agents default to posting comments on existing open upstream issues even when the incident log only repeats what's already in the issue ("still happens on 1.14.0"), annoying upstream maintainers.
4. **Approval-gate drift**: The operator approves a summary table in Stage 4, and the agent regenerates or tweaks the plan JSON before Stage 5, causing `execute --write` to post different text than what was PII-checked and approved.

**Why it happens:**
LLM agents optimize for helpfulness and completion rather than strict evidence gating unless the skill protocol enforces hard structural invariants.

**How to avoid:**
- Stage 2 must explicitly run `git -C <local_checkout> fetch` and verify against `base_ref` (e.g. `git show <base_ref>:<path>` or a detached/clean checkout at `base_ref`), never the working tree's arbitrary checked-out branch.
- Require every Stage 2 verdict in the structured output to include either a verified `file:line` quote from `base_ref` (for `new-upstream-*`) or a fixing commit SHA/PR (for `fixed-on-base`); any verdict lacking citation is downgraded to `needs-human-repro`.
- Default existing-upstream matches to `LINK_ONLY (#NNN)` unless the agent explicitly identifies one of the concrete `ADD_EVIDENCE` criteria (newer version than latest comment, new affected code path/verb, or new minimal repro).
- Freeze the approved plan file (`approved-plan.json`) **before** Stage 4 operator presentation, run `pii-check` on that exact file, and pass that exact immutable file to Stage 5 `execute --plan <approved-plan.json> --write` (which re-runs `pii-check` internally before any `gh` call).

**Warning signs:**
- Stage 2 verification agents cite line numbers that don't exist on `base_ref`.
- Stage 4 table proposes `ADD_EVIDENCE` on >50% of duplicate matches.
- `execute` accepts ad-hoc CLI flags instead of the frozen, PII-checked plan JSON.

**Phase to address:**
Phase 5 (Executor plan schema & pre-flight PII gate) and Phase 6 (Agent Skill `SKILL.md`)

---

## Technical Debt Patterns

Shortcuts that seem reasonable but create long-term problems.

| Shortcut | Immediate Benefit | Long-term Cost | When Acceptable |
|----------|-------------------|----------------|-----------------|
| Using `re.sub` on the whole log file to update `Status:` lines | 5 lines of code | Corrupts duplicate/similar lines, rewrites inside code fences, breaks byte-for-byte preservation | Never |
| Relying on `gh issue list` default `--limit 30` | Fewer flags to write | Silently creates duplicate fork mirrors once fork exceeds 30 issues | Never |
| Hardcoding `gsd-core` field names (`GSD version`, `Produced by`) in `parser.py` or `cluster.py` | Faster initial prototype | Breaks portability to any other project profile; forces refactor across modules | Never — use `profile.fields` mapping from Phase 1 |
| Skipping sub-clustering inside `(component, artifact)` buckets | Simpler `cluster.py` | Collapses 10+ unrelated bugs touching hot files (`STATE.md`) into one mega-cluster | Only if a bucket has ≤3 entries; otherwise sub-cluster by text similarity |
| Regex-only YAML parsing without block-scalar (`\|`) state tracking | Quick 20-line parser | Misreads markdown bullets inside `description: \|` as YAML fields on real GitHub forms | Never |
| Batching all `apply-status --write` at the end of `execute` | Single file write | Mid-batch `gh` failure leaves filed upstream issues unrecorded in local log → duplicates on retry | Never — checkpoint per cluster or in `finally` |

## Integration Gotchas

Common mistakes when connecting to external services (`gh` CLI & GitHub).

| Integration | Common Mistake | Correct Approach |
|-------------|----------------|------------------|
| `gh issue list` | Omitting `--state all` or `--limit` (defaults to `open` and `30`) | Pass `--state all --limit 1000` or use `gh api --paginate repos/{owner}/{repo}/issues?state=all&per_page=100` (filtering out PRs) |
| `gh search issues` | Passing `--state all` (unsupported; errors out) or omitting `--include-prs` | Omit `--state` to search both open and closed; pass `--include-prs` when checking for fixing PRs; cap concurrency to stay under 30 req/min Search API limit |
| `gh issue create` | Passing multiline markdown via `--body "..."` on argv | Always pass `--body-file -` via `subprocess.run(..., input=body, text=True)` |
| `gh issue create --label` | Assuming configured `fork_labels` already exist on `fork_repo` | Query existing labels (`gh label list --repo <fork_repo>`) or gracefully handle missing labels before creating, and avoid passing labels to `upstream_repo` if non-collaborator |
| `gh` authentication & errors | Treating any non-zero exit or empty stdout as "no matches" | Check `returncode`, distinguish auth errors (`gh auth status`), rate limits (`403`/`API rate limit`), and network errors; fail closed |
| `git` in `local_checkout` | Reading files directly from working directory (may be on stale branch or dirty worktree) | Fetch `upstream` and inspect `base_ref` explicitly via `git show <base_ref>:<path>` / `git log <base_ref>` |

## Performance Traps

Patterns that work at small scale but fail as usage grows.

| Trap | Symptoms | Prevention | When It Breaks |
|------|----------|------------|----------------|
| $O(N^2)$ full-text similarity across all entries in a log | Fast at 20 entries, sluggish at 1,000+ entries | Pre-bucket by normalized `(component, artifact)` first, then run pairwise similarity only within each bucket | >500 open entries |
| Unthrottled parallel `gh search issues` calls | 403 rate limit errors and missed duplicates | Deduplicate queries per cluster, throttle search calls, and cache search results per run | >25–30 clusters in one minute (GitHub Search API limit is 30 req/min) |
| Re-reading and re-parsing the full log file on every single entry status update | Slow I/O and risk of line-offset drift | Apply all updates for a checkpoint in a single pass using stable entry anchors (`date + heading hash`), re-resolving line indices from the current file bytes | >50 updates in one batch |
| Compiling `pii_patterns` regexes inside inner loops | Unnecessary CPU overhead on large logs/plans | Pre-compile all configured + built-in regexes once in `PiiScanner.__init__` | Large multi-cluster batches |

## Security Mistakes

Domain-specific security issues beyond general web security.

| Mistake | Risk | Prevention |
|---------|------|------------|
| Failing open on invalid regex in `pii_patterns` or missing draft file | **HIGH** — Private paths, internal repo names, or tokens leak permanently to public GitHub issues (even edited GitHub issues retain full edit history!) | Fail closed: invalid regex in `config.py` or `pii.py` raises a hard error and blocks execution; `pii-check` exits non-zero on any error or hit |
| Scanning only `body` and not `title` or `fork_repo` drafts | **HIGH** — Private project names or usernames leak in issue titles or public forks | Scan every outbound string (`title`, `body`, `comment`) for both upstream and fork targets |
| Missing dash-encoded (`-var-home-<user>-...`) and URL-encoded (`%2Fhome%2F<user>`) paths | **HIGH** — Real session/transcript paths in agent incident logs leak OS username and private repo names | Include dash-encoded, URL-encoded, `/var/home/`, `/Users/`, and Windows `C:\Users\` patterns in built-in PII rules |
| Shell injection via `subprocess.run(..., shell=True)` with incident log text | **HIGH** — Incident logs contain arbitrary shell snippets, backticks, `$()`, and quotes from error output | Always use list-form `subprocess.run(["gh", ...], shell=False)` and pass untrusted text via stdin (`--body-file -`) |
| Auto-executing `--write` without explicit operator approval or re-running `pii-check` | **MEDIUM/HIGH** — Unreviewed or mutated drafts posted publicly | Dry-run by default; `--write` is strictly opt-in; `execute` always runs `pii-check` internally right before `gh` invocation |

## UX Pitfalls

Common user experience mistakes in this domain.

| Pitfall | User Impact | Better Approach |
|---------|-------------|-----------------|
| Printing raw 200-entry JSON dumps to the operator in Stage 4 | Operator cannot realistically review drafts and blindly approves or abandons | Present one compact batch approval table (`cluster_id \| entries \| verdict \| upstream_action \| fork_action`) with clear selective approval syntax (`approve 1,3,5; skip 2`) |
| Failing `apply-status` with cryptic line-number mismatch when log was appended to between Stage 1 and Stage 5 | Operator loses triage work because a new incident was logged mid-session | Key updates by **stable entry anchor** (`date + heading hash`), not raw line numbers, so appending new entries at the bottom of the log never invalidates earlier updates |
| Opaque `pii-check` failure ("PII detected") without showing *what* matched and *where* | Operator has to hunt through 10 drafts to find which line tripped the guard | Report exact `(field, line_number, rule_name, redacted_snippet)` for every hit |
| Requiring `fork_repo` to be non-null | Blocks users who own upstream repos directly without a personal fork | Treat `fork_repo: null` or omitted as a first-class mode that cleanly skips fork mirroring and reports `fork_action: skip (no fork_repo)` |

## "Looks Done But Isn't" Checklist

Things that appear complete but are missing critical pieces.

- [ ] **Lossless Parser:** Often fails on `## ` inside fenced code blocks, 4-segment em-dash headings, missing `Status:` lines, or backtick-wrapped JSON versions — verify against a fixture mirroring all real structural edge cases of `gsd-manual-fix-incidents.md` plus a byte-for-byte round-trip check (`parse` + no-op `apply-status` produces 0 byte diff).
- [ ] **Atomic Log Updater:** Often uses `/tmp` (`EXDEV` on Fedora Kinoite) or breaks symlinks/file modes — verify temp file is created in `target.parent`, symlink target is preserved, and CRLF/LF + trailing newline are preserved byte-for-byte.
- [ ] **Deterministic Clustering:** Often over-merges unrelated bugs on hot files (`STATE.md`) or compares semver as strings — verify `"1.9.0" < "1.22.0"` and verify two distinct bugs on the same artifact stay in separate clusters while worktree-path variants of the same bug merge.
- [ ] **Stdlib YAML Template Parser:** Often breaks on `|` literal block scalars containing `- list` items or `:` colons — verify against the real `.github/ISSUE_TEMPLATE/bug_report.yml` from `open-gsd/gsd-core` (confirming `type: markdown` is skipped, `render: shell/json` is preserved, and all `required: true` fields are extracted cleanly).
- [ ] **PII Guard:** Often only tested on `/home/alice` — verify must-trip controls for `/var/home/<user>`, `-var-home-<user>-...`, `%2Fhome%2F<user>`, `C:\Users\<user>`, fake `ghp_` token, configured `pii_patterns`, AND title-field leaks, plus a must-pass control for a clean redacted draft.
- [ ] **Fork Mirror Deduplication:** Often truncates at 30 issues or substring-matches `#1` against `#10` — verify `--limit` / pagination handling and verify `#1` does not falsely match `#10`–`#19`, and verify dry-run detects existing `denniyahh/gsd-core` `#1`–`#10` mirrors accurately.
- [ ] **Partial Failure Recovery:** Often leaves local log stale if `execute --write` fails mid-batch — verify with a mocked `gh` test that fails on cluster 2 of 3 and confirms cluster 1's `Status:` update is persisted and re-running skips cluster 1.

## Recovery Strategies

When pitfalls occur despite prevention, how to recover.

| Pitfall | Recovery Cost | Recovery Steps |
|---------|---------------|----------------|
| PII leaked in a public GitHub issue | HIGH (GitHub preserves edit history for collaborators/bots; search indexes cache quickly) | Immediately edit the issue to redact sensitive text, rotate any leaked tokens/secrets, and contact GitHub Support (or delete/recreate if repo admin) to purge edit history; add the missed pattern as a must-trip regression test in `tests/test_pii.py` |
| Duplicate upstream issue or fork mirror created | LOW | Close the duplicate with a `Duplicate of #NNN` comment, update the local incident log's `Status:` line to point to the canonical `#NNN`, and add a regression test for the missed mirror/search case |
| Corrupted incident log from non-atomic write | MEDIUM (LOW if git-tracked or backed up) | Restore from git/backup; if untracked, diff against `.tmp` file if present; fix `apply-status` to write via `target.parent` tempfile + `os.replace` |
| Mid-batch `execute --write` crash | LOW | Run `check-fork-mirrors` and inspect recently created upstream issues (`gh issue list --author @me`), apply missing `Status:` updates via `apply-status --write`, then re-run `execute` for remaining clusters |

## Pitfall-to-Phase Mapping

How roadmap phases should address these pitfalls.

| Pitfall | Prevention Phase | Verification |
|---------|------------------|--------------|
| Hardcoded field names / invalid regex in profile config | Phase 1 (Scaffold & Config) | Unit tests validating arbitrary `fields` mappings, optional `fork_repo: null`, and fail-closed rejection of invalid regexes in `pii_patterns` |
| Fenced `## ` headings, variant headings/statuses, backtick JSON versions | Phase 2 (Parser & Atomic Updater) | Parser tests covering fenced templates, 4-part headings, missing `Status:`, `closed`/`bypassed` statuses, inline URLs outside `Status:`, and backtick-wrapped JSON versions |
| Cross-device `EXDEV`, symlink clobbering, line-ending drift | Phase 2 (Parser & Atomic Updater) | Atomic write tests verifying `target.parent` temp placement, symlink preservation, mode preservation, and byte-for-byte untouched preservation outside targeted `Status:` lines |
| Over-merging hot files, under-merging worktree paths, string semver compare | Phase 3 (Deterministic Clustering) | Clustering tests verifying worktree/phase normalization, sub-clustering within hot artifacts, numeric semver comparison (`1.9.0 < 1.22.0`), and deterministic ordering |
| YAML block-scalar (`\|`) misparsing & `type: markdown` leaks | Phase 4 (Template Renderer & PII Guard) | Template test parsing real `bug_report.yml` structure with `---`, flow lists, `\|` blocks containing bullets/colons, `render:` attributes, and `required: true` checkboxes |
| Encoded paths, missing secret regexes, unscanned titles | Phase 4 (Template Renderer & PII Guard) | Negative controls: must-trip suite (Unix/macOS/Windows/dash-encoded/URL-encoded paths, tokens, custom patterns, title leaks) + must-pass suite (clean redacted drafts) |
| `gh` `--limit 30` truncation, `#1` vs `#10` false match, mid-batch partial failure | Phase 5 (GitHub Wrapper & Executor) | Mocked `gh` integration tests: >30 fork issues, `#1` vs `#10` boundary check, `--body-file -` stdin check, rate-limit hard failure, and mid-batch failure checkpointing |
| Stale `base_ref` verification, unverified verdicts, noisy `+1` comments, plan drift | Phase 6 (Agent Skill & First Dry-Run) | Skill contract checks + live dry-run against `~/.config/agents/gsd-manual-fix-incidents.md` verifying `denniyahh/gsd-core` `#1`–`#10` detection with zero mutations |

## Sources

- Structural analysis of real-world 200-entry incident log (`~/.config/agents/gsd-manual-fix-incidents.md`, 257 KB) — verified fenced template heading, 4-part em-dash headings, missing `Status:` lines, `closed`/`bypassed` status tokens, inline URLs in non-`upstreamed` entries, backtick-wrapped JSON versions, and dash-encoded home-path slugs (`-var-home-...`).
- Real-world GitHub Issue Form template inspection (`open-gsd/gsd-core/.github/ISSUE_TEMPLATE/bug_report.yml`) — verified `---` marker, flow lists, `type: markdown`, literal block scalars (`|`) containing markdown lists/colons/blockquotes, escaped quotes, `render:` fields, and required checkboxes.
- Local `gh` CLI v2.106.1 help output (`gh issue list --help`, `gh search issues --help`, `gh issue create --help`, `gh issue comment --help`) — verified `--limit 30` defaults, `--state` enum differences, `--include-prs`, and `--body-file -` stdin support.
- `docs/SPEC.md` and `.planning/PROJECT.md` project requirements and safety invariants.

---
*Pitfalls research for: Incedental (incident-log triage, verification, and GitHub automation)*
*Researched: 2026-12-04*
