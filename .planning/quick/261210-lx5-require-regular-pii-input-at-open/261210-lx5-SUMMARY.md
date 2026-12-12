---
status: complete
completed: 2026-12-10
---

# Require regular PII input at open

The PII CLI validates the opened input descriptor before reading. Other input readers retain their existing defaults. Signed planning-branch commit `30b08f3` and integration commit `9fd4904` carry the fix. [Issue 23](https://github.com/denniyahh/incedental/issues/23)

The paired CLI test observed one failing descriptor case and one passing regular control before the fix. Both passed after. Claude Fable 5.2 confirmed the correction and the final integration candidate passed 584 tests, Ruff checks, strict mypy, and the exact audit workflow command. See the [integration review](../../reviews/02-04.1-integration-review.md).
