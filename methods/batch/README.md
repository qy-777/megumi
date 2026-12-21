# megumi_batch

Optional trusted offline Python method for sampling directed channel events at fixed explicit action schedules. The host controls access to all schedules, seeds, actions and traces. Do not pass the output to players.

Install the reviewed engine 2.0.0rc24.dev6 wheel. It includes this module. Run `python -I -m pytest -q methods/batch/test_batch.py` from the core checkout. No GPU dependency. The source guard checks all installed engine Python files, normalized to LF, against the reviewed engine. A changed build needs review even if the distribution version stayed constant.

~~~python
from megumi_batch import sample
source = """
rounds: 1
actors:
  alice: {budget: 1}
  bob: {budget: 1}
actions:
  - {id: send, cost: [1, 0], signal: 0}
  - {id: idle, cost: [0, 0], idle: true}
edges:
  - {source: alice, target: bob, detection: 0.7}
noise: [0.9, 0.8, 0.7]
"""
jobs = [[{"alice": ["send"], "bob": ["idle"]}]]
b = sample(source, jobs, [0, 0, 1], episodes=[0, 1, 0])
for e in b.events:
    print(e.schedule, e.step, e.source, e.target, e.event, e.action, e.attempted, e.trace)
assert sample(source, jobs, [0, 0, 1], episodes=[0, 1, 0], reuse=b) is b
~~~

- Input is a single data-only World YAML or JSON string and a nonempty list of complete schedules. Each schedule is a list of HostSession plans by step. Seed and episode vectors are paired, not crossed. Default episode zero. Only native unsplit streams are supported.
- Output follows schedule order and SDK joint audit order within each run. Each event holds a read-only int64 matrix in request order, one row per coordinate with columns V, x, u, y. An absent trace uses four -1 entries and attempted distinguishes silence from a missed signal. Contact is -2. A known zero is 0. No row is invented for a non-routed edge. No receipts, candidates, payoffs, information sets or replay are produced.
- Each schedule is checked by HostSession and replayed once at seed zero. The SDK supplies event identities (including repeated actions), routes, values, edge probabilities, compiled groups, actor IDs and conditional channel rows. Fixed legal plans, fixed costs, static visibility and state-independent channels make this skeleton invariant. Private draws keep the SDK event coordinate. Shared expression replaces the target only. Joint draw groups use the SDK group coordinate and replace both endpoints. Different actions may select different rows even under the same uniform draw.
- Fast domain requires standard data-only bindings, independent marginal discovery, zero actor distortion, no conflict erasure. Nondefault runtime options are limited to mutex, joint draws/provenance and systems.shared_expression. Non-default routes, availability, initial distributions, execution noise, channel modifiers, grouped or opposed discovery, inline engine or hooks and other extensions are rejected. Rejected cases require ordinary SDK simulation. No support for policy adaptation, new RNG models, online sessions, arbitrary world object mutation or untrusted inputs.
- The CPU path uses CoordinateRNG.uniform or uniform_batch on consecutive episodes of a common seed. It applies normalized cumulative distributions with NumPy right-sided search, skips deterministic draws and caches identical coordinates within a request. Separate seeds still require separate generator initialization. Memory grows with requested coordinates times event and draw count. Split large requests by coordinates. Each split runs its own schedule validation.
- Reuse is explicit and in memory. A digest binds exact document text and plans including order, coordinate order, engine sources, method code and NumPy version. Reuse revalidates the configuration hash and an output checksum. Even whitespace changes to the source invalidate the key. Integrity checks catch accidental changes only. Never accept caller-forged objects or load untrusted serialized batches.
- Finite coordinate samples are empirical evidence. They do not integrate the channel law or certify a game solution.
