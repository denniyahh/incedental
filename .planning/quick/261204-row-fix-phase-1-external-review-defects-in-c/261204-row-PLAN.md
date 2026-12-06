---
quick_id: 261204-row
type: quick
created: 2026-12-04
---

Fix the defects confirmed by the external review of phase 1 (codex + deepseek, 2026-12-04) in
src/incedental/config.py and src/incedental/cli.py. Each fix gets a regression test that fails
before the fix, runs the CLI in a fresh subprocess and asserts exit 2, one stderr line per problem
and no traceback (tests/test_profile_hardening.py).

## Tasks

1. Escape C0/C1 controls, line separators and lone surrogates in stderr diagnostics (cli.py).
   Check: a key "typo" + newline + forged line gives one line; plain "typo" stays readable.
2. Decide issue_template escape lexically so a rejected local_checkout does not hide it (D-13).
   Check: local_checkout "repo" + issue_template "/tmp/wrong.yml" or "../x.yml" gives two lines.
3. pii_patterns verdict = whether re.compile raises (D-03); ignore FutureWarning.
   Check: validate "[[a]", compile it, validate, re.purge(), validate: three identical results.
4. NUL or unencodable characters in log_path, local_checkout, issue_template are profile errors.
   Check: each key with NUL and with a lone surrogate gives exit 2, one line.
5. Read at most 1 MiB + 1 byte of the profile; larger is one profile error.
   Check: 1 MiB + 1 file and /dev/zero (under a 1 GiB address-space limit) give exit 2, one line;
   a file of exactly 1 MiB is accepted.

Gate: uv sync --locked && ruff check && ruff format --check && mypy --strict src tests && pytest -q.
