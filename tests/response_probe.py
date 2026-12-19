"""Public API only. The host explicitly submits an idle iff it is forced."""

import asyncio

from megumi import HumanSeat, history_fingerprint
from megumi.worldkit import (
    branch_once,
    compile_world,
    evidence_for,
    forced_idle,
    policies_for,
    streams_for,
    views_for,
)


def rule(kind, peer, when="received"):
    return {
        "kind": kind,
        "when": when,
        "peer": peer,
        "action": 7,
        "event": 7 if when == "received" else -1,
        "source": peer if when == "received" else -1,
        "place": -1,
        "priority": 5,
        "weight": 1,
        "value": 0,
    }


def document(concurrent=False):
    ids = [0, 1, 2]
    people = [
        {"id": i, "start": 0, "energy": 5, "goal": 0, "chance": 100, "strategy": "rules", "rules": []}
        for i in ids
    ]
    people[1]["rules"] = [rule("yes", 0)]
    people[2]["rules"] = [rule("no", 0)]
    if concurrent:
        people[2]["rules"].append(dict(rule("ask", 0, "always"), phase=0))
    return {
        "rounds": 6,
        "travel": 1,
        "places": [{"id": 0}, {"id": 1}],
        "people": people,
        "cycle": {"phases": [{"active": ids}, {"active": ids, "replyOnly": True}]},
        "actions": [
            {
                "id": 7,
                "kind": "ask",
                "owners": [],
                "targets": [],
                "public": False,
                "near": True,
                "follow": False,
                "cost": 1,
                "gain": 1,
                "price": 1,
                "reward": 1,
                "place": -1,
            }
        ],
    }


def start(d):
    w, n, m, sig = compile_world(d)
    seats = policies_for(d, n, m, sig)
    seats["r0"] = HumanSeat()
    game = w.session(17, seats=seats, streams=streams_for(d, 4))
    return w, n, m, sig, seats, game


async def submit(game, aid):
    async for _ in game.stream(actions={0: [aid]}, max_steps=1):
        pass


async def play(concurrent=False):
    d = document(concurrent)
    w, n, m, sig, seats, game = start(d)

    def own():
        return w.observe(game, "r0")

    def key(kind, peer=None):
        return next(
            k
            for k in own().legal
            if k != "idle" and m["r0"][k]["kind"] == kind and m["r0"][k]["peer"] == peer
        )

    def seen():
        return evidence_for(d, n, sig, own().info)

    await submit(game, key("ask", "r1"))
    assert own().step == 1 and not any(e["sender"] == "r1" for e in seen())
    assert forced_idle(own()) == (not concurrent)
    before = own()
    checkpoint = game.checkpoint(w.id, w.config_hash).model_dump()
    async for _ in game.stream(auto=True):
        pass
    assert game.state == "WAITING_HUMAN" and own() == before
    game = w.restore(checkpoint, seats=seats)
    if concurrent:
        assert seen()[0]["sender"] == "r2" and seen()[0]["kind"] == "ask"
        await submit(game, key("no", "r2"))
    else:
        assert forced_idle(own())
        await submit(game, "idle")
    assert own().step == 2 and any(e["kind"] == "yes" and e["sender"] == "r1" for e in seen())
    for who in ("r0", "r1"):
        info = w.observe(game, who).info
        assert info.budget[info.resource_names.index("energy")] == 4
    await submit(game, key("ask", "r2"))
    if concurrent:
        await submit(game, key("yes", "r2"))
    else:
        assert forced_idle(own())
        await submit(game, "idle")
    assert any(e["sender"] == "r2" and e["kind"] == "no" for e in seen())
    await submit(game, key("move"))
    assert own().info.visible["locr0"] == 1
    # Arrival elsewhere cannot erase an invitation valid at departure.
    assert forced_idle(own()) == (not concurrent)
    await submit(game, key("no", "r2") if concurrent else "idle")
    assert not forced_idle(own())
    wire = w.export(game).to_dict()
    assert history_fingerprint(w.replay(wire)) == wire["fingerprint"]
    views = await views_for(d, wire, "r0")
    assert len(views) == 7 and views[1] == before
    branch = await branch_once(d, wire, 1, "r0", ["idle"])
    assert branch["initial"] == wire["initial"] and branch["fingerprint"] != wire["fingerprint"]
    assert branch["actions"][1:3] == wire["actions"][1:3]
    return wire["fingerprint"]


async def verify():
    return await play() + " " + await play(True)


if __name__ == "__main__":
    print(asyncio.run(verify()))
