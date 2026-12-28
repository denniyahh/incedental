# External review: PR #69 (uv version check)

Lanes: Claude Fable 5.2, GPT-6.3 Astra (codex), Gemini 4 Carbon (agy), all at medium effort, each on its own snapshot.

## Round 1, on 9ec0289

agy rated two gaps as blockers; Claude and Codex rated the same gaps major. Both were fixed in aa5237c.

- No test proved that the fixture calls the check. Codex removed the call and all six tests still passed.
- The CI pin test missed valid YAML forms (single quotes, longer steps). It was removed: CI does not run this file.

aa5237c also rejects suffixed versions, runs the probe in the build's directory and environment, and reads the bounds from pyproject.toml.

## Round 2, on aa5237c

No blockers from any lane. Left open, as test strength on a local-only check:

- Reverting the fixture to an inline build keeps every test green. (all three; reproduced by Codex)
- No interior version, no version just below the minimum and none above the maximum is tested. (all three)
- A failing or hanging shim gives a raw error instead of the PATH hint. (Claude, agy)
- Builds with a suffix, such as 0.13.10+local, are refused although they may work. (all three; Codex reproduced the rejection)
- A requirement split over two list entries is accepted. (all three; reproduced by Codex)
