"""Portable private rolling-plan vector. Uses installed public SDK only."""

from megumi.worldkit import (
    branch_once,
    compile_world,
    policies_for,
    streams_for,
    views_for,
)


def forecast(kind, action, value, **extra):
    return dict(kind=kind, action=action, changes=[{"kind": "score", "delta": value}], **extra)


def document():
    people = [
        {
            "id": i,
            "start": 0 if i == 1 else 2,
            "energy": 4,
            "goal": 0,
            "chance": 0,
            "strategy": "rules",
            "rules": [],
        }
        for i in range(3)
    ]
    people[1].update(
        strategy="plan",
        horizon=6,
        utility=[{"kind": "score", "weight": 1}, {"kind": "energy", "weight": 1}],
        forecasts=[
            forecast("ask", 8, 12, peer=2, meetAt=2, attempts=1),
            forecast("task", 9, 4),
            forecast("task", 10, 5, history=[{"kind": "no", "action": 8, "source": 2, "within": 3}]),
        ],
    )
    people[2]["rules"] = [
        {
            "kind": "no",
            "action": 8,
            "when": "received",
            "event": 8,
            "source": 1,
            "peer": 1,
            "place": -1,
            "weight": 1,
            "value": 0,
            "priority": 1,
        }
    ]
    task = {
        "kind": "task",
        "owners": [1],
        "targets": [],
        "cost": 2,
        "place": 0,
        "public": False,
        "near": False,
        "follow": False,
        "once": True,
    }
    return {
        "rounds": 8,
        "travel": 1,
        "places": [{"id": i} for i in range(3)],
        "people": people,
        "cycle": {"phases": [{"active": [0, 1, 2]}, {"active": [0, 1, 2], "replyOnly": True}]},
        "routes": [
            {"id": 4, "source": 0, "target": 1, "cost": 1},
            {"id": 5, "source": 1, "target": 2, "cost": 1, "firstStep": 3},
        ],
        "actions": [
            {
                "id": 8,
                "kind": "ask",
                "owners": [1],
                "targets": [2],
                "cost": 1,
                "price": 0,
                "gain": 1,
                "reward": 0,
                "place": -1,
                "public": False,
                "near": True,
                "follow": False,
            },
            dict(task, id=9, gain=4),
            dict(task, id=10, gain=5, place=2, cost=1),
        ],
    }


async def play(d):
    w, n, m, g = compile_world(d)
    policies = policies_for(d, n, m, g, diagnostics=True)
    s = w.session(17, seats=policies, streams=streams_for(d, 0))
    async for _ in s.stream(auto=True):
        pass
    wire = w.export(s).to_dict()
    w.replay(wire)
    return wire, policies["r1"].diagnostics


async def verify():
    d = document()
    wire, log = await play(d)
    assert [row["kind"] for row in log[0]["planning"]["path"]] == ["move", "idle", "move", "idle", "ask"]
    assert log[6]["planning"]["path"][0]["action"] == 10
    assert (await views_for(d, wire, "r1"))[6].info.own_counts["ask8_r1_r2"] == 1
    assert (await views_for(d, wire, "r2"))[6].info.own_counts is None
    for turn in (0, 4, 5):
        action = next(a for t, i, a in wire["actions"] if t == turn and i == 1)
        assert (await branch_once(d, wire, turn + 1, "r1", action))["fingerprint"] == wire["fingerprint"]
    return wire["fingerprint"]


if __name__ == "__main__":
    import asyncio

    print(asyncio.run(verify()))
