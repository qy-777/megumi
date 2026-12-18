# SDK contracts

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

[World](../contracts/world.schema.json) and [UI](../contracts/ui.schema.json) describe normalized inputs. Compile author documents to resolve includes and apply cross-field checks. [PlayerView](../contracts/player_view.schema.json) and [replay](../contracts/replay.schema.json) describe wire data. JSON Schema validation alone cannot establish the legality of a trajectory.
