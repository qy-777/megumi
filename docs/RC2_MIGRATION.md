# MEGUMI Engine 2.0.0rc2 | local acceptance only

Upgrade from 2.0.0rc1 in an isolated environment. Keep existing deployments,
rc1 archives and production locks intact. Verify all files against SHA256SUMS
and check the wheel and extracted browser assets against manifest.json.
Install the matching wheel with its dependencies. The browser archive contains
the Python overlay, JS menu and four schemas. Update the world and replay
validators together. PlayerView, UI schema and action_menu.js are unchanged.

## Run the public probes

From the handoff directory after installation, run

```sh
python -I rc2_examples.py lab
python -I rc2_examples.py benchmark
python -I rc2_examples.py encounters
```

Compare each printed JSON array with its key in initial.json. In Pyodide,
load rc2_examples.py as a module and await the corresponding functions.
The wire key is a complete privileged V4 replay of the WIRE example.
Check World.from_yaml(WIRE).replay(data) and compare await wire() against it.
The probes use no network, provider credentials or sibling sources.

## Authoring

Use runtime.initial_distribution as shown in LAB and BENCHMARK. A stable
factor ID owns a joint set of state fields and/or goals. Its rows map '*'
for a root or every outcome name of one parent to weighted outcomes. Encode
multiple parents as a joint factor. The graph must be acyclic. Declare
numeric fields in initial_state and referenced goals in hidden_objectives.
Every outcome in a factor writes the same targets. Conflicting writers and
overlapping continuation imports fail validation. Unbound goal pools retain
their original uniform selection. Role keys identify the actor in YAML.
Use stable_actor_id for persistent identities and keep factor IDs stable.

Weights are nonnegative relative masses. Use integers through 2^53-1 or
quoted digit strings, decimals or fractions such as '0.125' and '1/8'.
Unquoted floats are rejected. Each digit group has at most 128 digits.
The row common denominator is limited to 4096 bits. Empty support is invalid.
The sampler clears denominators, divides by the GCD and selects from sorted
outcome IDs by exact integer intervals. finite-v1 uses SHAKE256 rejection
sampling keyed by initial seed, episode, factor ID and retry index. Reordering
factors or outcomes does not change their draws. Adding a factor changes the
configuration hash. Old product-specific seed mappings are not interchangeable.

## Host API and permissions

```python
s = world.session(42, episode=3, streams={"initial": 7, "policy": 2, "channel": 9})
view = world.observe(s, authorized_role)
```

Each missing stream inherits the master seed. Seeds are unsigned 64-bit
integers and episode is unsigned 32-bit. Keep large integers in Python or
use a lossless JSON transport. JavaScript Number cannot represent every seed.

* initial controls factor draws and the legacy objective coordinate.
* policy controls engine action, bundle and scripted verification decisions.
  External models and policies own their own randomness and memory.
* channel controls expression, propagation and decoding. Discovery, execution
  noise, distortion and audit retain their master coordinates. Equal coordinates
  can produce different results when rules, inputs or actions differ.

The host authorizes each seat before calling observe. Numeric truth is
visible via visible_fields and a goal prompt is private to the holder.
No automatic subjective prior, scoring model or persistence is installed.
The encounters example carries an authorized count under a directional pair
of stable IDs and schedules a fixed roster. It does not implement matchmaking.

Use World.session on standard compiled worlds. Custom engine bindings,
external execution hooks and uninitialized low-level sampled runs are unsupported.
Use World.resume for policy takeover. For fixed-action counterfactuals use the
initialized session.line.bindings with its original seed and episode, provide
the desired actions and interventions. Starting with different random sources
requires a fresh session from step zero. Preserve task splits, solver eligibility,
trial weights, model budgets and external policy seeds in the host.

## Replay and migration gates

An empty distribution and no stream override retain the rc1 replay path.
Opting in emits V4 with effective streams, definition digest, selected outcomes,
bound goals by stable identity, resolved initial state and an integrity digest.
V4 also carries continuation records when present. Use World.replay to validate
the digest, recompute the draw, check action legality and verify the physical
fingerprint. A changed goal may leave that fingerprint identical. Pin configuration,
master seed, episode, streams and the original integrity value in the trusted
experiment record. These unkeyed checks cannot authenticate a rewritten archive.
Verify an independently protected digest or signature before accepting untrusted
files. Reject downgrades for records registered as V4.

Replay and checkpoint records are privileged host material. Never send them,
sample seeds, goal IDs, private state or outcome digests to live players.
Keep dialogue in trusted checkpoints only. Supply model credentials separately.
A browser running the whole simulation locally is under its user's control.
Use a trusted host when isolation from that user is required.

Lab should compare complete unauthorized views and menus across hidden draws,
validate the browser probes, and migrate seed mappings explicitly. Benchmark
should pair streams across treatments, preserve its task sampler, and validate
V4 archives and private checkpoint continuation before accepting new runs.
