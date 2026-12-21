# Consent and dispatch on SDK 2.0.0

Install the engine wheel, then run this host example from the repository root.

```python
import asyncio
import json
from pathlib import Path
from megumi.worldkit import run_network

document = json.loads(Path("examples/network.json").read_text())
result = asyncio.run(run_network(document))
print(result["wire"]["fingerprint"])
```

The document embeds a one-slot WorldKit world. Omitting `world.slots` defaults to 1.
`run_network` rejects any other slot count before calling the seat controller.
Seat indices follow people order.
The initial parent vector uses -1 for roots. Capacity limits direct reports.
Bindings translate settled directed event IDs to Forest operations.
Dispatch lists actions that require a supervisor or appointed officer edge
at the start of the turn. All other actions retain ordinary WorldKit legality.
The host must use this runner to enforce those additional restrictions.
Keep the document alongside the replay. The physical fingerprint alone
does not attest to Forest state or to the chosen authorization policy.

The example spends two units on two unsuccessful requests by r2. A public
task by r4 reaches other seats alongside private requests. On acceptance,
r0 moves from r4 to r1. The next downward dispatch appoints r0, making
a subsequent upward dispatch possible. To decline repeated requests use

```python
async def choose(view, legal):
    return "no8_r1_r0" if "no8_r1_r0" in legal else None

other = asyncio.run(run_network(document, role="r1", choose=choose))
```

Only pass the callback's view and legal IDs to the authenticated seat.
None delegates to its local policy. Invalid choices abort the run.
Steps pair pre-decision views with settled plans, post-turn parents,
officers and physical prefix fingerprints. All results are host-only.
Trusted adapters may supply transform(world) and an asynchronous
settle(forest, names, menu, record, bindings) returning the next Forest.
Use tests/network_probe.py for the cross-runtime comparison.
