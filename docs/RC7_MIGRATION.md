# MEGUMI 2.0.0rc7 | Directed families and compact menus

Local review only. Verify SHA256SUMS, install the wheel into a fresh environment
and replace the overlay, JS menu, manifest and schemas as a set in a separate
downstream review. Leave existing release pins and previous candidates intact.
Run `python -I pair_probe.py` with MEGUMI_SANDBOX_MODE=1. The example uses
only public imports. The browser test runs the same functions in Pyodide.
Only world.schema.json changes. It now includes the authoring blueprint,
including the previous actions and space forms. Validate cross-field constraints
with World.from_yaml. PlayerView and replay schemas are unchanged.

## Authoring

Use `document(8)` from pair_probe.py for a complete private example and
`document(8, public=True)` for public addressed signals. Keep the compact source
for saves. The normalized world still has one logical ID per directed action.
The 64000-character input ceiling also applies on re-import.

```json
{"blueprint":{"pairs":{
  "ask":{"owners":["a","b"],"targets":["a","b"],"cost":{"slot":1},"signal":0,"answers":["accept","decline"],"within":1,"colocated":true,"remaining":3},
  "accept":{"owners":["a","b"],"targets":["a","b"],"cost":{"slot":1},"signal":1,"received":"ask"},
  "decline":{"owners":["a","b"],"targets":["a","b"],"cost":{"slot":1},"signal":2,"received":"ask"},
  "finish":{"owners":["a","b"],"targets":["a","b"],"cost":{"slot":1},"signal":3,"received":"accept","add":{"done_{owner}":1}}
}}}
```

* Declare actors, named budgets, edges, signal_count and initial fields in the
  enclosing world. Ordering follows family, owner, target. Self pairs are omitted.
  Each remaining pair requires a directed edge. Submit `ask_a_b`, `accept_b_a`,
  `finish_a_b`. IDs must be unique and fit 32 characters. Preserve actor keys,
  action IDs and ordering for replay. The SDK binds a fixed roster during
  compilation and selects the seat's indexed actions at decision time.
* Private groups contain only the endpoints. A public family uses `"public":true`
  and a distinct integer per target, e.g. `"signal":{"a":0,"b":1}`. Delivery
  follows the sender's outgoing edges. Reserve family codes across the entire
  world. Reuse within one private family is safe because delivery identifies
  both endpoints. Distinct requests need distinct families and symbols.
* `received` means a delivered symbol of the reverse family from this peer in
  the preceding physical step. `answers` plus `within` generate social.requests
  for the exact reverse responses. The status window does not extend receipt
  eligibility. Misses and contact-only records never authorize replies.
  Linked edges must exclude substitution, including distortion and conditional
  misreading. Use explicit observation gates for experiments about mistaken
  replies. A symbol does not give an occurrence ID. Use max_per_step=1 to
  preclude duplicate same-pair sends within one decision. This is a one-step
  protocol, with no matching of several outstanding copies or delayed receipts.
* `colocated` needs social.positions and owner-visible locations. Set it on
  each family requiring presence. `remaining` uses physical steps. Numeric
  at_least, below, add and set_state keys allow literal {owner} and {target}.
  Menu fields must be visible to the acting seat. Add and set_state lower to
  ordinary outcome rules once per matching ID per step. Use explicit effects
  for per_event or joint milestones. Family mutex excludes different targets
  for one owner. max_per_step bounds repeats of one ID. Standard runtime.mutex
  can also span families. Author each resource cost explicitly.
* Keep earlier worlds for earlier replays. Changing IDs, signal numbering,
  cardinality or group rules can change coordinates, noise, scores and hashes.
  The differential fixture compares identical expanded physical declarations,
  including systems.families. It makes no equivalence claim for recoding signals.

## Multi-action consumers

Set runtime.compact_plans=true. For an authorized active seat use
`from megumi import PlanSpace` and `space = PlanSpace.restore(view.space)`.
Use `space.extend(picks)`, `space.canonical(picks)` (None rejects) and
`tuple(picks) in space` (canonical order). Recompute after every step.
The session verifies submissions against its own menu. Never trust a
client-supplied description as authorization. For explicit menus use view.plans.
The browser JS planMenu accepts the same compact description.
Rank and count run on demand with bounded workspace. The 16-action budget-8
example has 660857 nonempty plans with one mutually exclusive pair and no
idle option. Iterating over more than 10000 plans fails explicitly.

## Sandbox and workload

Existing plain and phased admission paths remain available. Additional
factored worlds require standard bindings, at most 12 seats, 12 physical steps,
64 edges, 512 edge-steps, 32 symbols and 8 named axes. The registry is bounded
by 64 times 12 IDs including one idle. Each seat has at most 64 IDs. At most
64 distinct combinations of family, costs, signal, verification and multiplicity
are allowed, counting each ungrouped ID separately. No action is truncated.
The pair authoring form also bounds expansion to 768 directed IDs.

A common resource must prove single choice for eager menus or at most eight
events per seat-step for compact menus. Charge those worst-case counts against
512 outgoing deliveries per episode, independent of actual phase or receipts.
Distinct immutable matrix sets cost at most 32768 cells per layer including
contact. Explicit channel projections also pay for the expanded graph.
Eager sandbox search stops beyond 500000 candidate visits. A refusal calls
for compact decisions or a smaller authored workload. Preserve all sandbox
checks. The SDK never samples a subset to make an oversized menu fit.

Eight actors, three places, eight steps and two role tasks yield 250 work IDs
and idle. One full sweep visits 258 owned IDs instead of 2008 global candidates.
The common slot removes the second-choice search. Signal lookup stores 224
action values and 56 edges instead of 12544 edge-action entries. All 56
homogeneous edges share one immutable matrix triple. For 32 public symbols
this reduces resident cells per layer from 60984 to 1089 including contact.
For four private symbols the reduction is from 1400 to 25. Gates, logical IDs,
effects, replay and graph history remain explicit. Network history still
records all declared edges. There is no dynamic seat allocation.

## Local measurements

CPython 3.13.14 medians of four runs in milliseconds. Both rc6 sandbox
inputs failed admission, so timing uses the trusted rc6 wheel on explicit
input and the sandboxed rc7 wheel on compact input. The timing includes
all eight authorized seat observations at each step, submission, export and
replay. Node Pyodide results are single runs on this host, excluding startup.

| Mode | Input characters | Compile | Play | Export and replay |
|---|---:|---:|---:|---:|
| rc6 private | 57564 | 416.2 | 191.1 | 95.5 |
| rc7 private | 7512 | 73.5 | 73.7 | 59.0 |
| rc6 public | 44981 | 360.2 | 195.3 | 99.7 |
| rc7 public | 7755 | 78.9 | 76.2 | 60.8 |
| rc7 Pyodide private | 7512 | 114.5 | 133.2 | 108.8 |
| rc7 Pyodide public | 7755 | 134.1 | 132.3 | 113.2 |

Expected V4 history fingerprints for eight seats are
`53899b97169c6bf0b3e2c8387861fc80` (private) and
`8c9cb5e97afbb99fe6b6f795e03ea722` (public).
These are independent SDK probes. Retest actual authoring, browser policy
and save flows in the product before updating any production lock.
