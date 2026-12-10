# Phase 03 external review

Reviewed commit `5c0d5f7c442a4abd1ffcf7d2276e44e938552259` against `0ef6a23`. Agy (Gemini 4 Neon High) and Claude Opus 5.5 completed with exit 0. Claude replaced the DeepSeek lane, which was interrupted at the configured 8 p.m. Eastern cutoff before returning a review.

## Confirmed findings

1. **Checkout names erase genuine symptom words.** Both reviewers found that with the shared summary `cursor rollback failed`, using a checkout named `cursor-rollback` for one incident yielded two singletons. Using a neutral checkout name yielded one two-member cluster. Scoring subtracts tokens from each raw Artifact value, including checkout names. `src/incedental/cluster.py:113`
2. **File-and-line mentions contribute checkout-name tokens.** Claude identified a false merge when both summaries consisted only of a third checkout’s path to the bucket artifact with a `:42` or `#L42` suffix. Both forms yielded one two-member cluster. The corresponding repository-relative references yielded two singletons. The suffix prevents the full mention from matching the bucket artifact key. `src/incedental/cluster.py:91`
3. **Artifact masking can supply false similarity or remove real similarity.** Agy found that distinct symptoms before the same spaced checkout directory joined, while the otherwise equivalent one-word directory case stayed separate. Genuine symptom text preceding a drive-prefixed checkout alias was dropped in an inline code span. The equivalent double-quoted control grouped. The latter case depends on how code spans containing prose should be interpreted. `src/incedental/cluster.py:91`
4. **A closing wrapper hides the checkout suffix from the mask.** Agy found that an inline-code artifact wrapped in parentheses and followed by `in <checkout>` formed one cluster despite having no recurrence text. An unwrapped quoted artifact with the same suffix produced two singletons. `src/incedental/cluster.py:85`
5. **Ordinary quotes make equivalent Artifact values diverge.** Both reviewers identified inconsistent grouping with ordinary quotes. A double-quoted worktree path and a quoted relative path split. With enclosing backticks, the same paths grouped. Whether to support ordinary quotes or bold in Artifact fields falls outside the current code-span rule. `src/incedental/cluster.py:59`

Claude also questioned the missing-version priority rule. D-41 explicitly requires using the newest member’s version and withholding priority if that version is unknown. A paired local probe confirmed the rule for an unknown newest version and for a newest version below the threshold.

The orchestrator reproduced the paired cases through the real parser and cluster engine at the reviewed revision. These checks establish behavior on the listed synthetic inputs. Claude received the diff with tools disabled. Its claims of running tests and probes were disregarded. Agy also examined CLI input handling, upstream partitioning, ID generation, and version priority.

## Fixes and evidence

All fixes reference issue #16. Each finding had a failing parsed-log membership assertion before its fix and passed afterward.

1. `577fcf1` scores symptoms after subtracting the normalized component and repository-relative artifact tokens. The `cursor-rollback` checkout now groups like the neutral checkout. The dotted phase fixture excludes the actual phase numbers and preserves the literal symptom word `phase`.
2. `dba4a48` ignores terminal `:42` and `#L42` when the remaining mention resolves to the artifact. The absolute and drive-path alias-only cases stay separate in headings and summaries. Repository-relative mentions stay separate, and distinct paths and genuine `disk overflow` evidence still group.
3. `8ca5d3d` masks a complete matching path after a prose boundary in ordinary quotes and inline code. The spaced-directory alpha and beta inputs, the one-word directory control, and the `work at home` alias stay separate. Quoted and backticked recurrence before a drive path still groups. An unrooted path containing ` at ` is inherently ambiguous. When the entire span matches and the potential prose has fewer than two distinct tokens, the scanner masks the entire span. A recognizable root or multiple tokens before an explicit boundary supports retaining the prose.
4. `e57f522` recognizes the checkout suffix after a closing wrapper. Both wrapped and unwrapped alias-only inputs stay separate in headings and summaries.
5. `df3f471` unwraps one complete quoted Artifact field. Equivalent single-quoted, double-quoted and bare paths group together. Distinct directories and incomplete or multiple spans stay separate.

The final source passed 481 tests, Ruff lint and formatting checks, strict mypy, and syntax checks for the two edited files in the isolated worktree.
