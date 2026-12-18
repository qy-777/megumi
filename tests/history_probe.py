"""Installed-only history, conditional outcomes, simultaneous decisions and branch vectors."""

import asyncio

from megumi import history_fingerprint
from megumi.worldkit import (
    audit_events,
    branch_once,
    compile_world,
    policies_for,
    streams_for,
    views_for,
)


def rule(action, priority=1, **kw):
    return {
        "action": action,
        "kind": "task",
        "when": "always",
        "event": -1,
        "source": -1,
        "peer": -1,
        "place": -1,
        "weight": 1,
        "value": 0,
        "priority": priority,
    } | kw


def person(i):
    return {"id": i, "start": 0, "energy": 5, "goal": 0, "chance": 0, "strategy": "rules", "rules": []}


def task(i, src, dst, **kw):
    return {
        "id": i,
        "owners": [src],
        "targets": [dst],
        "cost": 1,
        "gain": 0,
        "place": -1,
        "kind": "task",
        "directed": True,
        "near": False,
        "public": False,
        "follow": False,
    } | kw


def document():
    people = [person(i) for i in range(3)]
    people[0]["rules"] = [
        rule(8, 9, checks=[{"kind": "energy", "ref": -1, "value": 5}]),
        rule(9, 8, when="attempted", event=8, checks=[{"kind": "ack", "ref": 8, "value": 1}]),
        rule(10),
    ]
    people[1]["rules"] = [
        rule(11, history=[{"kind": "task", "action": 8, "source": 0, "within": 3, "minAge": 2}])
    ]
    people[2].update(
        motives=[{"id": 1, "weight": 1}, {"id": 2, "weight": 1}],
        rules=[rule(12, motive=1), rule(13, motive=2)],
    )
    return {
        "rounds": 4,
        "travel": 1,
        "places": [{"id": 0}],
        "people": people,
        "environment": [{"id": 1, "chance": 50}],
        "reveal": {"activity": [0, 1], "messages": [{"from": 0, "to": 1, "action": 8}]},
        "actions": [
            task(8, 0, 1, hiddenEnv=1, gain=3, trace=True),
            task(9, 0, 1),
            task(10, 0, 1),
            task(11, 1, 0),
            task(12, 2, 0),
            task(13, 2, 0),
        ],
    }


async def run(d, seed):
    w, n, m, s = compile_world(d)
    seats = policies_for(d, n, m, s, diagnostics=True)
    session = w.session(17, seats=seats, streams=streams_for(d, seed))
    async for _ in session.stream(auto=True):
        pass
    wire = w.export(session).to_dict()
    assert history_fingerprint(w.replay(wire)) == wire["fingerprint"]
    return wire, seats


async def verify():
    d = document()
    lost, policies = await run(d, 0)
    won, _ = await run(d, 7)
    assert lost["initial"] | {"env1": 1} == won["initial"]
    a, b = [await views_for(d, w, "r0") for w in (lost, won)]
    assert a[0] == b[0] and len(a) == 5 and a[1].info.budget == b[1].info.budget
    assert a[1].info.budget[a[1].info.resource_names.index("energy")] == 4
    for v, i in ((a, 0), (b, 1)):
        assert v[1].info.visible["ackr0_0"] == i and v[1].info.visible["scorer0"] == 3 * i
        assert all("env1" not in x.info.visible for x in v)
    for role in ("r1", "r2"):
        x, y = [await views_for(d, w, role) for w in (lost, won)]
        assert x[:2] == y[:2] and "ackr0_0" not in x[1].info.visible

    def audit(wire):
        return audit_events(d, wire, authorized=True)

    rows = audit(lost)
    assert rows[0]["action"] == 8 and rows[0]["deliveries"][0]["received"]["action"] == 8
    contact = rows[0]["deliveries"][1]
    assert contact["status"] == "contact" and contact["received"] is None
    assert rows[3]["action"] == 10 and audit(won)[3]["action"] == 9
    assert rows[4]["kind"] == "idle" and rows[7]["action"] == 11
    assert policies["r1"].diagnostics[2]["passes"][0]["rules"][0]["history"][0]["count"] == 1
    assert (await branch_once(d, won, 2, "r0", won["actions"][3][2]))["fingerprint"] == won[
        "fingerprint"
    ]
    changed = await branch_once(d, lost, 1, "r0", ["idle"])
    assert changed["initial"] == lost["initial"] and changed["actions"][1:3] == lost["actions"][1:3]
    assert audit(changed)[7]["kind"] == "idle"
    assert audit((await run(d, 1))[0])[2]["action"] != rows[2]["action"]
    return " ".join(w["fingerprint"] for w in (lost, won, changed))


if __name__ == "__main__":
    print(asyncio.run(verify()))
