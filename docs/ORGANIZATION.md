# Organization and authority

Choose the compiler according to when assignments change.

* The static adapter below fixes duty holders at compilation. Its original probe targets the private 2.0.0rc24.dev1 candidate.
* [Dynamic WorldKit bindings](BINDINGS.md) in the 2.0.0rc24.dev7 candidate use `megumi.worldkit.compile_world`. Only the person and writer see each binding. Authority changes take effect next step. In the [audience example](../examples/organization/audience.json), an official can still send a report during the step in which the ruler removes them.

## Static duty bindings and structural evidence

The public Python entry point is `megumi.organization.compile_structure(base, structure)`. Validation is part of compilation. Install the wheel first. Run `python -I organization_probe.py` from the private candidate directory. The same probe lives in tests in a source checkout. A data-only reader can use matrix.json without importing Python.

```python
import json
from pathlib import Path
from megumi.organization import compile_structure

case = json.loads(Path("matrix.json").read_bytes())[0]
world, scenario, index = compile_structure(case["base"], case["structure"])
assert scenario == case["scenario"] and index == case["index"]
print(index["grants"]["c"], index["origins"]["feed"])
```

* Base is an ordinary JSON SDK scenario with explicit actors, action definitions and physical edges. Leave actor action lists, runtime.systems.networks and runtime.systems.routes to the adapter. Expand blueprint sugar first. Budget, phase schedules, signal matrices, availability, effects, disclosure and settlement remain native. No independent runner or hidden author scripts. A caller must enforce normal sandbox and host authorization. Never share the index, input, wire or scenario with an untrusted player.
* Bindings map duty IDs to nonempty lists of actor IDs. Grants map duties to action IDs. Grant even the free silent action explicitly. Unassigned actions and actors without grants are errors. Multiple executors each act on their own budget. Holding two duties takes a union of action IDs without adding resources, seats or automatic access to information. Authority is seat-wide after expansion. A shared action on one layer cannot distinguish the hat under which it was chosen. Use distinct actions and layers for separate channels.
* Network rows use native Arc fields with duty endpoints. Expansion is directed Cartesian product, excluding self-delivery. Identical physical arcs in a layer coalesce and keep all contributing row numbers. Contradictory gates fail. A field overrides constant weight and the native route opens only for value strictly above threshold. State effects apply after current sends. An unused monitoring layer has no automatic observation effect. Every signal action requires a native Route with a named network. Each potentially used pair requires an explicit physical edge. Scope, colocation, detection, disclosure and distortion still apply. Signal-free actions have no route. There is no automatic transitive closure, forwarding, truth certification, funds transfer or supervisor privilege.
* Optional trees lists layers constrained to one directed rooted tree over expanded incident actors, ignoring current gate values. Isolated actors outside these endpoints are not included. Ordinary layers allow cycles and lateral links. Reassignment during play is outside this adapter. Native conditional gates can change access and delivery without rebinding seats.
* Actor key order is normalized lexically. Active lists, action pool order, physical edge order and authored arc row indices remain meaningful. Reordering actors in the input map does not redraw coordinates. Use explicit stable_actor_id for long-term identity. Renaming keys or changing the number of actors does not promise identical wire hashes. An actor alias is not a new seat.
* The private index stores resolved identities, duty membership, grant sources, declared network rows, expanded network arcs and routes. origins[layer][k].rows points to zero-based declaration rows, edge to the physical edge index or null for a structural-only link. config_hash binds the SDK configuration. sha256 hashes the other index fields with Python sorted compact JSON (ensure_ascii=True). Retain original JSON bytes for exact reproduction. A matching hash does not authenticate the author.
* Input is limited to 256 KiB re-encoded JSON. The adapter separately bounds the seat-action product, grant plus arc expansion work and route scans at 32768 each. Native validation and workload guards still apply. No dynamic code, model calls, accelerator requirements or experiment search.

## Probe design

All four cases have five seats with three energy units each. A and B can be sources. C reviews, C or D approves, E monitors. With common sources only A sends. With merged duties C holds approval and review. Only the combined common/merged case coalesces the two arcs into one observation. The relay needs an actual signal from A within one step. The probe submits relay explicitly and checks the SDK wire and all four replays. The split/independent scenario also has a separately hand-written reference loaded through World.from_yaml. Additional tests cover bypass, closure, missing detection, registration order, multiple executors, invalid references and optional tree checking. This is a design comparison, not an estimate of equilibrium or institutional performance.

Rebuild in an isolated checkout with SOURCE_DATE_EPOCH=1704067200 and one numerical thread. Run python -m build --wheel --no-isolation, install the produced wheel with test dependencies, then python -I -m pytest -q, python -m tools.build_browser and node tools/check_browser.cjs with PYODIDE_DIR pointing to a local Pyodide 0.29.3 distribution. No changes to the SDK wire schemas are needed. structure.schema.json describes the adapter input only. Cross-references require compilation.
