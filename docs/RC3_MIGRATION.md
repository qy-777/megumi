# MEGUMI Engine 2.0.0rc3 | BENCH-002

Local acceptance only. Keep rc1 and rc2 immutable. Install the matching rc3
wheel in a fresh environment and verify SHA256SUMS. Verify the wheel and
extracted browser assets against manifest.json. Replace browser assets and
schemas as a unit in an isolated consumer test. Keep production pins intact.

## Coordinate contract

Use Python integers in [0, 2^64) for the master seed and every explicit
initial, policy and channel seed. Use integers in [0, 2^32) for episode and
episode_id. Pass the episode as a keyword to World.session. Omission keeps
the default zero. An omitted episode override on an existing Timeline
inherits its current episode. Booleans, floats including 1.0, numeric strings,
negative values and overflow are rejected. Do not cast a malformed value.
Reject and regenerate affected runs from a verified original coordinate.

The UI tuning master_seed now accepts the same unsigned 64-bit range.
Replay schemas V1 through V4 declare the exclusive upper bound for episode_id.
World, PlayerView, the menu, valid RNG vectors and replay versions are
unchanged. JSON Schema alone cannot distinguish 1.0 from 1. Preserve raw
integer tokens and validate through the installed SDK. For browser transport
keep integers above 2^53-1 in Python or use a lossless JSON codec. Avoid
round trips through JavaScript Number.

Validate the batch before starting paid or external work. Recheck imported
archives, takeovers and private checkpoint restores. Existing valid rc2
inputs require no coordinate migration. Preserve the host's trusted digest,
private storage and role authorization boundaries.

## Independent probes

From the handoff directory run the same public probes as rc2.

```sh
python -I rc2_examples.py lab
python -I rc2_examples.py benchmark
python -I rc2_examples.py encounters
```

Compare each JSON array with the corresponding key in initial.json. The wire
entry is the frozen V4 cross-runtime replay. The examples and fixture are
byte-identical to rc2. Benchmark can rerun acceptance/repro_coordinates.py
with this directory as its argument. Expect exit code zero without late
rejections. Lab should additionally exercise invalid inputs before execution
and lossless round trips for both upper endpoints in Pyodide.
