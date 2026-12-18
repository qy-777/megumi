"""Author-side vectors. Only installed megumi APIs, also executed in Pyodide."""

import asyncio
import json

from megumi import HumanSeat, World, history_fingerprint
from megumi.worldkit import arbitration_for, compile_world, evidence_for, streams_for


def person(i):
    return {
        "id": i,
        "start": 0,
        "energy": 4,
        "chance": 0,
        "goal": 0,
        "strategy": "rules",
        "key": f"unit{i}",
    }


def action(i, kind="task"):
    return {
        "id": i,
        "kind": kind,
        "owners": [0],
        "targets": [2],
        "directed": kind == "task",
        "public": False,
        "place": -1,
        "near": False,
        "follow": False,
        "cost": 1,
        "gain": 0,
    }


def workspace(duration=None, noisy=True):
    actions = [
        dict(
            action(i, "ask"),
            owners=[1, 2] if i < 4 else [0],
            targets=[] if i < 4 else [3],
            reward=1,
            price=1,
        )
        for i in range(8)
    ]
    actions.extend(dict(action(i), owners=[0, 1] if i < 10 else [0]) for i in range(8, 17))
    actions[-1].update(
        owners=[2], targets=[0], condition={"kind": "inbox", "sender": 0, "ref": 9, "value": 1}
    )
    d = {
        "rounds": 16,
        "travel": 1,
        "places": [{"id": i} for i in range(3)],
        "people": [person(i) for i in range(6)],
        "actions": actions,
        "meters": [{"id": i, "start": 0} for i in range(9)],
        "cycle": {"phases": [{"active": list(range(6))} for _ in range(4)], "refill": True},
    }
    if noisy:
        d["channels"] = [{"source": 0, "target": 2, "shifts": [{"from": 8, "to": 9, "base": 100}]}]
    if duration:
        d["places"].append({"id": 3})
        d["routes"] = [
            {"id": 0, "source": 0, "target": 1, "cost": 1, "travelers": [0], "lastStep": 12},
            {"id": 1, "source": 0, "target": 1, "cost": 1, "travelers": [1, 2, 3, 4, 5]},
            {"id": 2, "source": 0, "target": 3, "cost": 1, "travelers": [0], "firstStep": 13},
            {
                "id": 3,
                "source": 3,
                "target": 1,
                "cost": 1,
                "travelers": [0],
                "firstStep": 14,
                "lastStep": 14,
                "duration": duration,
            },
        ]
    return d


def market(twin=False):
    offer = {"seller": 0, "give": 0, "get": -1, "preferred": -1, "amount": 3, "price": 1}
    deal = dict(action(18, "deal"), offer=offer, price=1, owners=[1, 2], targets=[], once=True)
    actions = [deal]
    if twin:
        deal["owners"] = [1]
        actions.append(dict(deal, id=19, owners=[2], offer=offer.copy()))
    return {
        "rounds": 3,
        "travel": 1,
        "places": [{"id": 0}],
        "people": [person(i) for i in range(3)],
        "stock": [{"id": 0, "type": "goods", "start": {"r0": 3}, "target": {}}],
        "actions": actions,
        "slots": 2 if twin else 1,
    }


async def submit(s, n, choices):
    plans = {i: choices.get(k, ["idle"]) for i, k in enumerate(n)}
    async for _ in s.stream(actions=plans):
        pass


async def contest(d, seed):
    w, n, m, _ = compile_world(d)
    seats = {k: HumanSeat() for k in n}
    s = w.session(17, seats=seats, streams=streams_for(d, seed))
    rows = arbitration_for(d, seed, 2)

    def picks(kind):
        return {k: [a for a, x in m[k].items() if x["kind"] == kind] or ["idle"] for k in n}

    await submit(s, n, picks("offer"))
    s = w.restore(s.checkpoint(w.id, w.config_hash).model_dump(), seats=seats)
    await submit(s, n, picks("take"))
    balances = {k: w.observe(s, k).info.visible["s0" + k] for k in n}
    assert sum(balances.values()) == 3 and balances["r0"] == 0
    winner = "r" + str(rows[0]["buyer"])
    assert balances[winner] == 3
    for k in n:
        if k != "r0":
            receipts = w.observe(s, k).info.exchange_receipts
            assert len(receipts) == 1 and receipts[0]["settled"] == (k == winner)
    await submit(s, n, {})
    wire = w.export(s).to_dict()
    assert history_fingerprint(w.replay(wire)) == wire["fingerprint"]
    return d["people"][n.index(winner)]["key"], wire["fingerprint"]


async def travel(duration):
    d = workspace(duration)
    w, n, m, sg = compile_world(d)
    seats = {k: HumanSeat() for k in n}
    s = w.session(17, seats=seats, streams=streams_for(d, 5))

    def view(k=0):
        return w.observe(s, n[k])

    def find(owner, idx):
        return next(k for k, v in m[n[owner]].items() if v["kind"] == "task" and v["index"] == idx)

    for step in range(1, 17):
        orders = {}
        v = view()
        for j in range(len(n)):
            visible = view(j).info.visible
            assert all(visible[f"at{n[j]}_{k}"] == int(visible["loc" + n[j]] == k) for k in range(4))
        if step <= 12:
            assert "r0_path0" in v.legal and "r0_path2" not in v.legal
        if step == 9:
            orders["r0"] = [find(0, 8)]
        if step == 10:
            assert evidence_for(d, n, sg, view(2).info)[0]["action"] == 9
            assert not evidence_for(d, n, sg, view(3).info)
            orders["r2"] = [find(2, 16)]
        if step == 13:
            assert "r0_path0" not in v.legal and "r1_path1" in view(1).legal
            orders["r0"] = ["r0_path2"]
            orders["r1"] = ["r1_path1"]
        if step == 14:
            assert v.info.visible["locr0"] == 3
            orders["r0"] = ["r0_path3"]
        if step == 15:
            assert v.info.visible["locr0"] == (1 if duration == 1 else -1)
            assert ("r0" in view(1).info.present) == (duration == 1)
            assert v.info.budget[v.info.resource_names.index("energy")] == 2
            s = w.restore(s.checkpoint(w.id, w.config_hash).model_dump(), seats=seats)
        if step == 16:
            assert v.info.visible["locr0"] == 1 and "r0" in view(1).info.present
        await submit(s, n, orders)
    wire = w.export(s).to_dict()
    assert history_fingerprint(w.replay(wire)) == wire["fingerprint"]
    branch = w.resume(wire, 12, seats=seats)
    for _ in range(4):
        await submit(branch, n, {})
    other = w.export(branch).to_dict()
    assert history_fingerprint(w.replay(other)) == other["fingerprint"] != wire["fingerprint"]
    return wire["fingerprint"]


def payload():
    values = {f"f{i}": i for i in range(160)}
    return {
        "rounds": 3,
        "actors": {"device": {"budget": {"power": 3}, "actions": ["emit"]}},
        "actions": [{"id": "emit", "cost": {"power": 1}}],
        "runtime": {
            "initial_state": values,
            "visible_fields": {"device": list(values)},
            "availability": {"emit": {"at_least": values.copy()}},
            "effects": [
                {"actions": ["emit"], "add": {f"f{i}": 1 for i in range(j, j + 16)}}
                for j in range(0, 160, 16)
            ],
        },
    }


async def verify_payload(sampled=True):
    d = payload()
    w = World.from_yaml(json.dumps(d))
    seats = {"device": HumanSeat()}
    s = w.session(17, seats=seats, streams={"initial": 2} if sampled else None)
    for turn in range(3):
        assert w.observe(s, "device").info.visible == {f"f{i}": i + turn for i in range(160)}
        await submit(s, ["device"], {"device": ["emit"]})
        if turn == 0:
            s = w.restore(s.checkpoint(w.id, w.config_hash).model_dump(), seats=seats)
    wire = w.export(s).to_dict()
    assert len(wire["initial"]) == 160 and wire["version"] == (4 if sampled else 2)
    assert history_fingerprint(w.replay(wire)) == wire["fingerprint"]
    branch = w.resume(wire, 2, seats=seats)
    await submit(branch, ["device"], {})
    other = w.export(branch).to_dict()
    assert history_fingerprint(w.replay(other)) == other["fingerprint"] != wire["fingerprint"]
    bad = payload()
    bad["runtime"]["initial_state"].update({f"long_{i:024}": 0 for i in range(250)})
    try:
        World.from_yaml(json.dumps(bad))
    except ValueError as e:
        assert "initial payload" in str(e)
    else:
        raise AssertionError("unbounded initial payload")
    return wire


async def verify():
    await verify_payload(False)
    await verify_payload()

    d = workspace()
    w, n, m, sg = compile_world(d)
    assert len(sg) == 33 and sum(map(len, m.values())) == 161
    s = w.session(17, seats={k: HumanSeat() for k in n}, streams=streams_for(d, 5))
    for _ in range(16):
        await submit(s, n, {})
    wire = w.export(s).to_dict()
    assert history_fingerprint(w.replay(wire)) == wire["fingerprint"]
    return " ".join(
        [
            wire["fingerprint"],
            await travel(1),
            await travel(2),
            (await contest(market(), 5))[1],
            (await contest(market(True), 5))[1],
        ]
    )


if __name__ == "__main__":
    print(asyncio.run(verify()))
