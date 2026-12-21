# Bounded seat queries and sparse channels

Set the WorldKit field `bindingMode` to `"bounded"`. Ordinary documents keep the
2.0.0 validation path. A bounded document uses the ordinary owner, target, size,
location, evidence and resource rules. See [agreements](WORLDKIT_AGREEMENTS.md)
for response and cancellation rules.

## One selector at an open decision

```python
from megumi.worldkit import query_bindings

ids = query_bindings(world, session, "r1", kind="task", action=10,
                     peer="r2", quantity=2, prefix=())
```

A trusted host authorizes the role. The selector accepts an author ID (or the
original action index when there is no ID), a seat name and an integer quantity.
For movement use the descriptor index. Leave peer or quantity out to request
that part of the domain. An action with several valid alternatives may return
several IDs. The result follows native declaration order. Calls on inactive or
finished seats return an empty tuple.

The host consults the existing ID index, then rechecks only the requested keys
and prefix against the opening snapshot. It uses the same active phases,
evidence windows, co-presence, pending requests, costs and mutex constraints as
the full menu. Prefix length is at most eight. Compact menus use
`PlanSpace.canonical`. Queries never advance a session. Submit IDs through
the ordinary session, which rechecks every complete plan before settlement.
A host exposing queries over a network must authenticate each role, serialize
queries with submissions and limit request frequency.

For an existing projection, `bindings_for(document, names, menu, view)` filters
the full legal list. That helper and `observe` still materialize legal IDs.
The existing physical registry is built once at compilation. It contains
concrete IDs for all declared endpoint and quantity combinations, preserving
wire format and old coordinate ordering. This approach supports bounded finite
families. It does not support arbitrary payloads or infinite domains.

## Resource accounting

Native `runtime.bounded=true` opts into the same session checks. The registry
and total ownership each have a 768-entry cap, including idle. The 64-edge,
131072 menu-scan, 8192 delivery and 524288 channel-work ceilings remain enforced.
Actual physical costs are independent of these computational checks. The native
preflight `bounded_work(rules, rules.action_pool(), steps)` in kernel.sandbox
returns the conservative estimate. Generated data is still limited to 256 KiB.

Sparse edges use ordered records `[layer, source, destination, percent]` for
layers 0, 1 and 2. Each input record consumes four cells. Duplicate sources
within a layer are invalid. Resident sparse cells charge three references per
edge plus four entries per shift per distinct profile. Work includes splitting,
ordering, protected-cue checks and three layers with up to three columns each
per possible delivery. Identity rows have no stored square table. Identical
profiles share immutable lookups. Each draw retains its original coordinate.
The separate joint contract controls correlated draws and inbox conflicts.
The receiver override precedes contact. Explicit dense matrices, modifiers
and full channel projections use the dense fallback and its own preflight.

Run `tests/test_bounded.py` for the static boundary, direct quantity and prefix
queries, dense comparison, grouped draws and independent draws. The installed
wheel and browser probes share `tests/bounded_probe.py`.
