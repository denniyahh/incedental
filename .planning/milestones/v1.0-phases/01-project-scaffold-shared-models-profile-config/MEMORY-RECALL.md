# Memory Recall (MemPalace)

_Wing incedental · Mode augment · Transport MCP_

## Prior decisions

- Expand a leading tilde in profile paths. Require absolute log and checkout paths after expansion. See D-02 and D-15 in 01-CONTEXT.md and the 01-05 summary drawer `drawer_incedental_milestones_0cb2236e81e09c5a73cff13f`.

## Patterns

- Use a child process to set HOME and compare CLI diagnostics without mutating the test runner environment. See the 01-05 summary drawer.

## Surprises / gotchas

- Distinguish an empty HOME from HOME=/ on the current checkout. The Phase 01 verification report records the observed failures and controls.
