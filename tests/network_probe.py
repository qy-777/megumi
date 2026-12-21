"""Host-side comparison of decisions, seat projections and physical replay."""

import hashlib
import json

from megumi import history_fingerprint
from megumi.worldkit import compile_world, run_network


async def verify(document):
    world = compile_world(document["world"])[0]
    result = await run_network(document)
    steps = result["steps"]
    assert steps[1]["parent"][0] == 1
    assert steps[1]["views"]["r1"]["forest"]["requests"] == (0,)
    assert steps[1]["views"]["r1"]["observations"] == [(0, 0, 0), (0, 4, 12)]
    assert (0, 0, 0) not in steps[1]["views"]["r3"]["observations"]
    assert (0, 4, 12) in steps[1]["views"]["r3"]["observations"]
    assert steps[2]["officers"] == [0]
    assert steps[4]["plans"]["r0"] == "ask11_r0_r1"
    assert steps[4]["plans"]["r2"] == "idle"

    async def refuse(view, legal):
        return "no8_r1_r0" if "no8_r1_r0" in legal else None

    other = await run_network(document, role="r1", choose=refuse)
    assert all(s["parent"][0] == 4 and not s["officers"] for s in other["steps"])
    assert all(s["plans"]["r0"] != "ask11_r0_r1" for s in other["steps"])
    assert steps[0] == other["steps"][0]
    for run in (result, other):
        assert history_fingerprint(world.replay(run["wire"])) == run["steps"][-1]["fingerprint"]
    rows = json.dumps([steps, other["steps"]], sort_keys=True)
    return hashlib.sha256(rows.encode()).hexdigest()
