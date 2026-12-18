# Optional initial distributions | design review

Status: proposal for a separate candidate. Only the fixed-outcome examples
run on rc1. No engine, schema or release change is implied by this document.

## Frozen reference

Local source commit `26fe2cb7f893d28bd2a79f40725bd52f8bb0ce66` records the
previously uncommitted build inputs and regression tests after the build.
Parent `1876c09ccf358ef61ede3f430873c256c7d70f8c`. Pin the original
`megumi-sdk-candidate/2.0.0rc1` files together. Follow that directory's
`MIGRATION.md` and `manifest.json`.

| File | SHA-256 |
| --- | --- |
| megumi_engine-2.0.0rc1-py3-none-any.whl | 3ccd1191e92830590030e7fae1b2fdb2226a379e76224792cfd25cc2b1d910dd |
| browser-sdk.zip | f997b222579267069f931c520404a396a6dcc922352aa1fe292ec8fa0f6e2c2a |
| manifest.json | e6043bba7c9025d16b45f6aa04ded6a82a0dd2af56a3869f2ffa683fbd5f9bc4 |
| MIGRATION.md | 4acd8cfeb4930471c930d7996490299bc2877f4fdbf606d335096d903942a736 |

Fresh CPython 3.13.14 offline install of the pinned wheel passed 101 tests
with `python -I -m pytest -q`. Verified SHA256SUMS and all manifest entries.
In a separate build directory, `python -m build --wheel --no-isolation`
and `python -m tools.build_browser` reproduced every wheel member (54)
and the exact browser ZIP (6 members). Wheel ZIP timestamps differed.
Only the wheel digest changed in the rebuilt manifest. Keep the original
hash pin. For browser verification extract the original ZIP into an isolated
dist alongside its wheel and manifest, set PYODIDE_DIR to a local distribution
and run `node tools/check_browser.cjs` there with the source tests and examples.
All three frozen vectors and the compact menu check passed.

## What exists and where it stops

* `runtime/contracts.py:assign_goals` selects one uniform entry per actor
  at step zero, stage 12. Adding `weight: 3` to a goal such as
  `{id: g, prompt: p}` fails validation at `actors.a.hidden_objectives.0.weight`.
  Repeating entries cannot express arbitrary ratios or joint draws across
  actors. Keep this uniform path for unbound actors, including its pool order.
* `World.from_yaml("rounds: 1\nactors: {a: {budget: 1}}").session(7, initial_seed=1)`
  raises TypeError. The one master seed currently feeds multiple stages.
  Changing it cannot guarantee a paired change to the initial condition alone.
* `runtime/session.py` already applies initial numeric state and adds a private
  goal through the shared seat projection. Reuse `visible_fields` and goal
  prompts. A host can already compile a fixed realization. Per-draw recompilation
  changes configuration identity and gives no verifiable sampling provenance.
* Lab's workshop.conditions couples short and rush through one uniform draw
  when linked. Different thresholds still allow unequal outcomes. reserved
  has its own draw. In house.sample, initial style belongs to the world if
  declared as a fact. Explicit styles and links are fixed inputs. The pull
  tie-break and turn decisions are policy choices. Existing Lab seed mappings
  would change on migration. Preserve old sessions under their existing rules.
* Benchmark runner.py expands worlds, seeds, noise, models and roles.
  Study units, splits, task selection, repetitions, scoring and pairing remain
  host concerns. tasks.py passes a seat observation and legal choices to a
  policy. Keep solver eligibility checks for hidden goals and unknown value
  models. Do not silently treat a task's selection probability as world truth.

## Proposed smallest author and host interface

One optional `runtime.initial_distribution` map of stable factor IDs.
Each factor has zero or one parent. A row maps stable outcome IDs to a
relative weight and simultaneous assignments to existing numeric state fields
and/or a declared goal ID per actor. Root rows use the reserved key '*'.
Conditional rows use the parent's outcome ID. A joint root can encode any
finite joint table, including a tuple of conditioning variables. Independent
roots avoid enumerating the cross product. No expression language.

Validate before any draw. Reject cycles, missing or extra rows, duplicate
keys, empty support, unknown fields, non-finite values, out-of-domain values,
ambiguous goal IDs and multiple writers. Every outcome of a factor writes
the same targets. A bound goal pool is a catalogue. Skip its uniform draw.
Resolve actor references to unique stable IDs. Apply assignments once to
session-local copies before the first menu, observation or policy invocation.
Respect existing type checks, invariants and feasible-set checks. Reject
unreviewed projection or unsupported execution paths explicitly.

Accept nonnegative integer weights and exact decimal or rational strings
(e.g. '0.125', '1/3'), with positive denominators and positive row total.
Reject booleans, negatives, infinities and all-zero rows. Use exact integer
ratios after clearing denominators and dividing by the GCD. Wire values
outside JS safe integer range travel as strings. Document parser limits for
digit counts and table sizes before implementation. Never truncate or round.
Sort IDs by UTF-8 bytes. Use unbiased rejection sampling below the integer
total and half-open cumulative intervals. Zero mass is unreachable.

Propose one optional host argument `World.session(seed, streams={...})`.
Omitted keys inherit seed. Omitted distributions and streams preserve the
original path, hashes and replay bytes. Reserve a new coordinate domain for
initial factors. Derive independent words from the domain version, initial
seed, episode ID, stable factor ID and rejection/word index. Keep parent
outcomes out of the coordinate so conditional comparisons reuse the draw.
Reuse the existing coordinate RNG for existing stages. Never renumber them.

| Source | Ownership and substitution |
| --- | --- |
| initial | World facts, declared goal assignments and legacy objective stage when explicitly overridden |
| policy | Engine action and bundle sampling. Host policies own their own random inputs and memory. Record actual actions for external models |
| channel | Expression, propagation and decoding. Preserve discovery and execution coordinates under the master seed |
| subjective prior | Optional seat-owned belief supplied by the author or policy. No automatic access to truth, sampling weights or other seats' beliefs |

Keep other stages on the master seed. Audit custom hooks and fast paths
before claiming full support. A shared coordinate guarantees the same random
input, while changed observations can still cause different decisions.
For a policy-only comparison of external agents the host must pair their
random inputs. No deterministic guarantee for a remote model.

Version the privileged replay extension. Bind the distribution definition,
sampler version, effective streams, episode, selected IDs and resolved targets
to the host record. Recompute and verify on import. Reject tampering and
unknown versions. Include the definition in configuration identity, keep
realization identity separate from the physical history fingerprint. Restore,
takeover and ordinary forks inherit the draw exactly once. A changed initial
draw starts a new episode trajectory at step zero. Explicit scenario selection
must be recorded as an intervention, never counted as an independent draw.
Check continuation imports for overlapping targets before starting.

Keep private dialogue and credentials out of replay. Seeds, digests of small
secret spaces and outcome IDs can reveal hidden facts. Keep these on the
trusted host, outside PlayerView, menus, prompts, logs and public links.
Only explicitly projected state or the holder's prompt reaches a seat.
Test identical full views, policy inputs and legal plans under indistinguishable
outcomes. Reject rules that encode hidden differences in visible menus.
An untrusted browser controlling the whole simulation can inspect local
state. Strict multiplayer secrecy requires the trusted host boundary.

## Independent acceptance cases

Run with the installed original wheel from this repository. Both examples
use only public imports. In Pyodide load the file as a module and await
`lab()` or `benchmark()`. Both runtimes produced identical vectors.
These probes enumerate fixed inputs. The proposed YAML below is for the
next candidate's sampler tests only.

### Lab

`python -I docs/initial_examples.py lab` checks the three possible outcomes,
the guest's visible state, identical complete host views and physical replay.
For thresholds 30 and 70, the linked outcomes have probabilities 30%, 40%,
30% respectively. The pair (1,0) is impossible. Add an independent reserved
factor and verify it cannot shift this draw. With weights reduced to 3/4/3,
test integer tickets 0, 2, 3, 6, 7, 9 against the exact intervals.

```yaml
initial_distribution:
  arrival:
    rows:
      '*':
        a: {weight: 3, state: {short: 0, rush: 0}}
        b: {weight: 4, state: {short: 0, rush: 1}}
        c: {weight: 3, state: {short: 1, rush: 1}}
```

### Benchmark

`python -I docs/initial_examples.py benchmark` checks both prompts at seeds
7 and 8, observer isolation, checkpoint restore and replay. All four histories
have fingerprint `c55d47af6412ab0d3d2e25a5406b5a38`. Identical physics
does not establish which objective was assigned. In the next candidate
declare both goals on a, then test this conditional table. Only the holder
sees stock and its own goal. Expected joint masses (low/hold, low/release,
high/hold, high/release) are 1/4, 0, 1/4, 1/2.

```yaml
initial_distribution:
  supply:
    rows:
      '*':
        low: {weight: 1, state: {stock: 0}}
        high: {weight: 3, state: {stock: 1}}
  assignment:
    parent: supply
    rows:
      low:
        a: {weight: 1, goals: {a: hold}}
      high:
        a: {weight: '1/3', goals: {a: hold}}
        b: {weight: '2/3', goals: {a: release}}
```

Before release freeze CPython/Pyodide draw vectors including rejection,
large weights and zero mass. Swap one stream at a time, compare unaffected
coordinates directly, reorder mappings, rename a seat keeping its stable ID,
exercise wrong provenance, private restore, resume and re-export. Require
all rc1 physical vectors without opt-in. Version the world/UI schemas,
replay validator, checkpoint reader and downstream archive keys together.

## Encounters

Use a fixed roster, explicit stable_actor_id, existing phases and meeting
rules for a first prototype. Test A+B, A+C, then A+B in distinct episodes.
Key authorized persistent facts by campaign and stable ID, pair-specific
facts by both IDs with direction where applicable. Transfer only declared
numeric state at settled boundaries. A new identity gets no previous facts.
The returning B recovers only permitted facts, even if a display name or
seat changes. Never infer memory from RNG identity. Use fresh episode
coordinates for new encounters. Keep consent, matching, retention and
private policy memory with the host. Dynamic seats would require an actual
mid-step membership or unbounded roster requirement and a separate review
of budgets, edges, information sets and replay indices.

On the installed rc1 wheel, renaming a to renamed and reversing two seats
while retaining stable_actor_id personA preserved all 64 goal assignments
for seeds 0 through 63. Both prompts occurred. This checks the objective
coordinate only. It makes no claim of identical indexed histories.
