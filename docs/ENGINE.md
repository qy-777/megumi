# SDK contracts

For explicit step-by-step decisions from an external host, see [HostSession](HOST.md) and [static duty assignments](ORGANIZATION.md) (dev1 adapter). For changes during play, see [WorldKit bindings](BINDINGS.md) (dev7 candidate) and the [audience example](../examples/organization/audience.json).

## World input

`World.load(path)` takes an explicit YAML file, world directory or data archive. `World.from_yaml(text, world_id=...)` accepts a data document. Actor order, seeds, physical rules and interventions matter for replay. Resolve world IDs in the host. Never use an untrusted replay ID as a path.

A trusted local path can select executable Python extensions. Enable `MEGUMI_SANDBOX_MODE=1` before accepting external inputs. The Pyodide build enables that policy on import. Serve untrusted users through a host that also enforces resource and time limits.

## Intervention declarations

Import the public parser from the package root. It compiles an ordered list or tuple into a sequence. Pass `.ops` to a timeline, or use `.describe()` for inspection. A missing list (`None`) produces no operations.

~~~python
from megumi import parse_interventions

seq = parse_interventions([
    {"op": "clamp_budget", "actor": 0, "amount": 2, "scope": {"t_from": 1, "t_to": 3}},
    {"set": "policy", "value": "uniform"},
])
assert seq.ops[0].active(1) and not seq.ops[0].active(3)
~~~

The parser accepts named overrides, filters, layer replacements and budget clamps. Invalid rows raise `ValueError` with a zero-based row index. The default sandbox rejects Python references. Only a trusted host may pass `hooks=module, sandbox=False`. The process setting `MEGUMI_SANDBOX_MODE=1` still takes precedence. A blocked reference raises `SandboxLimitError` with status 403.

Replay files use a narrower contract. They accept only data-only budget clamps and time bounds. Keep replay validation in place before parsing.

## Sessions and projections

Assign seats by actor name with `world.session(42, seats={"sender": HumanSeat()})`. Unassigned seats use `ScriptSeat`. For a human turn, submit an action list under the actor's zero-based index with `list(session.events(actions={0: ["send"]}))`. In an async host, consume `session.stream(...)` with `async for`. Use `world.observe(session, role)` after authorizing that role. Session events, bindings, histories and replay bundles can contain privileged data.

## Replay and continuation

`world.export(session)` requires a finished session. `world.replay(bundle)` verifies the world ID and configuration and returns physical history. `world.resume(bundle, at_step, seats=...)` replays the prefix and rebinds seats for future steps. A cross-world `Chain` requires an explicit trusted target or compiled child bindings.

## Distribution

The wheel contains `megumi` and `megumi_run_tools`. The latter allocates unique run folders under `MEGUMI_RUNS` and process leases under `MEGUMI_LOCKS`. It is excluded from the browser overlay. Consumers should record the SDK version and exact artifact digest from `manifest.json` alongside the world configuration hash, seed, and physical fingerprint.

The browser host loads the packages named in the manifest and unpacks `megumi_browser_runtime.zip` into the Pyodide working directory. The host owns rendering, storage, role authorization and policy selection. `action_menu.js` is a pure helper for projecting legal combinations.

[World](../contracts/world.schema.json) describes normalized rules. [Migration to rc5](RC5_MIGRATION.md) covers host-owned presentation and parameter handling. Compile author documents to resolve includes and apply cross-field checks. [PlayerView](../contracts/player_view.schema.json) and [replay](../contracts/replay.schema.json) describe wire data. JSON Schema validation alone cannot establish the legality of a trajectory.

## 2.0 candidate migration

Use the matching wheel, manifest and browser archive as a unit. Recompile author
documents and review conflicting inline action definitions. The same action ID
must have one definition across all seats. Use distinct IDs for different costs,
signals or verification rules. Unchanged 1.1 worlds retain their physical hashes.

Set an action's positive integer `max_per_step` to bound its multiplicity per
actor per physical step. A bounded zero-cost action is ordinary work, even
without a signal. Unbounded free work is rejected. An explicit idle stays free,
silent and exclusive. Declaring a limit enables bundle planning by default.
Set `require_action: true` on an actor to remove all idle options on active
steps. Provide an always-available bounded choice if resources may run out.
An empty required menu raises before decision or settlement. Feasibility is
checked at the actual step, with no global reachability guarantee. The compact
menu's optional `limits` map must be respected by clients.

```yaml
rounds: 1
actors:
  sender: {budget: 0, actions: [call, decline], require_action: true}
actions:
  - {id: call, cost: [0, 0], signal: 1, max_per_step: 1}
  - {id: decline, cost: [0, 0], max_per_step: 1}
runtime:
  mutex: [[call, decline]]
```

Use `world.capabilities()` for host-only structural wiring, projection source,
declared overrides, resources and physics hash. A standard filter does not
certify custom hooks. Use `world.observe` for authorized player data. Seat
policies consume timestamped observations and the actual legal plans. The
wire view also presents events derived from those observations.

Model seats and credentialed model parsers split remaining calls and token
envelopes equally at first execution. Keep the roster and parser credentials
stable. Integer remainders stay unused. Retries debit the same seat.
Explicit host partitions must fit the parent envelope. Supply credentials
and transports separately on restore.

Treat checkpoints as sensitive. Store them privately with access control and
integrity protection. They now contain delivered dialogue and per-seat ledgers.
Use `world.restore(checkpoint, seats=...)` to continue a settled game. Old
checkpoints lack these fields and must be finished under their original SDK.
Custom policy memory remains host-owned. Physical export excludes dialogue
text and provider credentials. Bundles still contain privileged actions and
state. Never serve them to live players. `world.resume` starts a new policy
run with fresh model allowances and no earlier text. It inherits recorded
budget interventions, including future windows. A host paying across forks
must enforce a separate overall spending cap.
