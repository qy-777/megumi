"""Public API only. Two devices respond to a hub, which selects a peer."""

import asyncio

from megumi import history_fingerprint
from megumi.worldkit import (
    compile_world,
    policies_for,
    relation_events_for,
    relations_for,
    streams_for,
)


def document(order="max"):
    def rule(action, peer, **options):
        return dict(
            kind="task",
            action=action,
            peer=peer,
            when="always",
            source=-1,
            event=-1,
            place=-1,
            value=0,
            priority=1,
            weight=1,
            **options,
        )

    def task(key, owner, targets):
        return {
            "id": key,
            "kind": "task",
            "owners": [owner],
            "targets": targets,
            "place": -1,
            "directed": True,
            "cost": 1,
            "gain": 0,
            "near": False,
            "public": False,
            "follow": False,
        }

    rank = {"relation": 5, "order": order}
    rules = [[rule(12, -1, rank=rank)], [rule(10, 0)], [rule(11, 0)], []]
    return {
        "rounds": 4,
        "travel": 1,
        "places": [{"id": 0}],
        "cycle": {"phases": [{"active": [1, 2]}, {"active": [0, 3]}]},
        "people": [
            {
                "id": i,
                "start": 0,
                "mode": "wait",
                "strict": True,
                "energy": 3,
                "goal": 0,
                "chance": 0,
                "rules": r,
            }
            for i, r in enumerate(rules)
        ],
        "actions": [task(10, 1, [0]), task(11, 2, [0]), task(12, 0, [1, 2])],
        "relations": [
            {
                "id": 5,
                "name": "reports",
                "start": 1,
                "events": [
                    {"action": 10, "kind": "task", "delta": -1},
                    {"action": 11, "kind": "task", "delta": 2},
                ],
            }
        ],
    }


async def run(order, resume):
    d = document(order)
    w, names, menu, signals = compile_world(d)
    seats = policies_for(d, names, menu, signals)
    s = w.session(17, seats=seats, streams=streams_for(d, 11))
    for t in range(4):
        rows = [r async for r in s.stream(auto=True, max_steps=1)]
        if t % 2 == 0:
            info = w.observe(s, "r0").info
            values = relations_for(d, names, signals, info)
            count = t // 2 + 1
            assert values == {"r1": {"5": 1 - count}, "r2": {"5": 1 + 2 * count}, "r3": {"5": 1}}
            events = relation_events_for(d, names, signals, info)
            assert len(events) == 2 * count and {e["peer"] for e in events} == {"r1", "r2"}
            assert relations_for(d, names, signals, info.model_dump()) == values
            assert relation_events_for(d, names, signals, w.observe(s, "r3").info) == []
            if resume:
                s = w.restore(
                    s.checkpoint(w.id, w.config_hash).model_dump(),
                    seats=policies_for(d, names, menu, signals),
                )
        else:
            pick = next(
                r["actions"][0] for r in rows if r["event"] == "seat_decided" and r["actor"] == 0
            )
            assert menu["r0"][pick]["peer"] == ("r2" if order == "max" else "r1")
    wire = w.export(s).to_dict()
    assert wire["version"] == 4 and history_fingerprint(w.replay(wire)) == wire["fingerprint"]
    return wire


async def select(d):
    w, names, menu, signals = compile_world(d)
    s = w.session(17, seats=policies_for(d, names, menu, signals), streams=streams_for(d, 11))
    rows = [r async for r in s.stream(auto=True, max_steps=2)]
    pick = next(
        r["actions"][0] for r in rows if r["event"] == "seat_decided" and r["actor"] == names.index("r0")
    )
    return None if pick == "idle" else menu["r0"][pick]["peer"]


async def verify():
    d = document()
    d["detection"] = 0
    d["relations"][0]["start"] = 0
    assert await select(d) == "r1"
    d["people"][0]["rules"][0]["rank"]["at_least"] = 1
    assert await select(d) is None
    d["detection"] = 100
    assert await select(d) == "r2"
    wire = await run("max", False)
    assert wire == await run("max", True)
    assert wire["fingerprint"] != (await run("min", True))["fingerprint"]
    return wire["fingerprint"]


if __name__ == "__main__":
    print(asyncio.run(verify()))
