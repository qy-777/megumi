"""Public SDK only. Dual-world evidence and replay probe for authors."""

import asyncio
import json

from megumi import HumanSeat, history_fingerprint
from megumi.worldkit import (
    assemble_project,
    compile_world,
    evidence_for,
    streams_for,
    validate_project,
)


def base():
    return {
        "rounds": 4,
        "travel": 1,
        "places": [{"id": 0}],
        "people": [
            {"id": i, "start": 0, "energy": 4, "chance": 0, "goal": 0, "strategy": "rules"}
            for i in (1, 2, 3)
        ],
    }


def task(key, label):
    return {
        "id": key,
        "name": label,
        "kind": "task",
        "owners": [1],
        "targets": [2],
        "directed": True,
        "public": False,
        "place": -1,
        "near": False,
        "follow": False,
        "cost": 1,
        "gain": 0,
    }


def invitation():
    return dict(
        base(),
        actions=[
            task(10, "私下邀请"),
            task(11, "试探意向"),
            dict(
                task(12, "追问"),
                owners=[2],
                targets=[1],
                checks=[{"kind": "inbox", "ref": 11, "sender": 1, "value": 1}],
            ),
        ],
        channels=[{"source": 1, "target": 2, "shifts": [{"from": 10, "to": 11, "base": 100}]}],
    )


def funding():
    def offer(key, seller, buyer):
        return {
            "id": key,
            "kind": "deal",
            "owners": [buyer],
            "targets": [],
            "public": False,
            "place": -1,
            "near": False,
            "follow": False,
            "cost": 1,
            "gain": 0,
            "price": 1,
            "once": True,
            "offer": {"seller": seller, "give": 0, "get": -1, "preferred": -1, "amount": 3, "price": 1},
        }

    return dict(
        base(),
        stock=[{"id": 0, "type": "goods", "start": {"r1": 3}, "target": {}}],
        actions=[offer(20, 1, 2), offer(21, 2, 3)],
        channels=[{"source": 2, "target": 3, "disclosure": 0}],
    )


def mixed():
    d = invitation()
    d["people"] += [dict(d["people"][0], id=i) for i in range(4, 12)]
    d["rounds"] = 6
    d["stock"] = funding()["stock"]
    ask = dict(task(13, "request"), kind="ask", directed=False, follow=True, reward=1, price=1, gain=2)
    d["actions"] += [ask, funding()["actions"][0]]
    d["actions"] += [dict(task(i, "note"), owners=[4 + (i % 8)], targets=[3]) for i in range(30, 42)]
    return d


async def verify_mixed():
    d = mixed()
    assert len(d["actions"]) == 17
    aid, step, view, received, replay = play(d)

    def energy(i):
        info = view(i).info
        return info.budget[info.resource_names.index("energy")]

    await step((0, "task", 0))
    assert received(1)[0]["action"] == 11 and aid(1, "yes", 3) not in view(1).legal
    await step((0, "ask", 3))
    assert aid(1, "yes", 3) in view(1).legal
    await step((1, "yes", 3))
    assert energy(0) == 2 and energy(1) == 3 and aid(0, "finish", 3) in view(0).legal
    await step((0, "finish", 3))
    assert view(0).info.visible["scorer1"] == 2
    await step((0, "offer", 4))
    await step((1, "take", 4))
    assert view(1).info.visible["s0r2"] == 3 and view(1).info.exchange_receipts[0]["settled"]
    assert energy(0) == 1 and energy(1) == 2 and not received(2)
    return replay()[0]


def files(d):
    parts = {
        "parts/base.json": {k: v for k, v in d.items() if k not in ("actions", "channels")},
        "parts/actions.json": {"actions": d["actions"]},
        "parts/edges.json": {"channels": d["channels"]},
    }
    return {
        k: json.dumps(v)
        for k, v in dict(
            parts, **{"manifest.json": {"format": "megumi-worldkit/1", "modules": list(parts)}}
        ).items()
    }


def play(d):
    source = files(d)
    result = validate_project(source)
    assert result["ok"], result
    assert assemble_project(source)[0] == d
    w, n, m, symbols = compile_world(d)
    s = w.session(17, seats={k: HumanSeat() for k in n}, streams=streams_for(d, 42))

    def aid(i, tag, idx):
        return next(k for k, v in m[n[i]].items() if v["kind"] == tag and v["index"] == idx)

    async def step(*moves):
        actions = {i: ["idle"] for i in range(len(n))}
        for i, tag, idx in moves:
            actions[i] = [aid(i, tag, idx)]
        async for _ in s.stream(actions=actions):
            pass

    def view(i):
        return w.observe(s, n[i])

    def received(i):
        return evidence_for(d, n, symbols, view(i).info)

    def replay():
        wire = w.export(s).to_dict()
        history = w.replay(wire)
        assert wire["version"] == 4 and history_fingerprint(history) == wire["fingerprint"]
        return wire["fingerprint"], history

    return aid, step, view, received, replay


async def vectors():
    """Small synthetic author-only expectations for independent consumers."""
    d = invitation()
    d["actions"][0]["id"] = 40
    error = validate_project(files(d))
    assert error["errors"][0]["file"] == "parts/edges.json"
    assert error["errors"][0]["field"] == "channels.0.shifts.0.from"
    d["channels"][0]["shifts"][0]["from"] = 40
    repaired = validate_project(files(d))
    assert repaired["ok"]
    cases = []
    for overrides in ({}, {"disclosure": 0}, {"detection": 0}):
        d = invitation()
        d["channels"][0].update(overrides)
        aid, step, view, received, replay = play(d)
        await step((0, "task", 0))
        can_reply = aid(1, "task", 2) in view(1).legal
        assert can_reply == (not overrides) and not received(2)
        case = {
            "override": overrides,
            "senderPrevious": view(0).info.previous,
            "receiver": received(1),
            "canReply": can_reply,
            "observer": received(2),
        }
        for _ in range(3):
            await step()
        case["fingerprint"] = replay()[0]
        cases.append(case)
    return {
        "project": "invitation.files.json",
        "rename": {"actions.0.id": 40},
        "error": error,
        "repair": {"channels.0.shifts.0.from": 40},
        "repaired": repaired,
        "experiment": "Apply override to channels.0. r1 sends task 10 on step 0. All other inputs idle.",
        "seed": 42,
        "cases": cases,
    }


async def verify():
    await vectors()
    assert await verify_mixed() == "320792c028753e9fe6f8de649cee159c"
    aid, step, view, received, replay = play(invitation())
    await step((0, "task", 0))
    assert view(0).info.previous == [aid(0, "task", 0)]
    assert received(1) == [{"turn": 0, "sender": "r1", "kind": "task", "action": 11, "target": "r2"}]
    assert not received(2) and aid(1, "task", 2) in view(1).legal
    await step((1, "task", 2))
    await step()
    await step()
    first, h = replay()
    assert [trace for (i, j, _), trace in h[0].channel_trace.items() if (i, j) == (0, 1)] == [
        (0, 0, 1, 1)
    ]
    aid, step, view, received, replay = play(funding())
    await step((0, "offer", 0))
    await step((1, "take", 0))
    assert view(1).info.exchange_receipts[0]["settled"] and not view(2).info.exchange_receipts
    await step((1, "offer", 1))
    assert received(2) == [{"turn": 2, "sender": "r2", "contact": True}]
    assert aid(2, "take", 1) not in view(2).legal
    await step()
    assert [view(i).info.visible[f"s0r{i + 1}"] for i in range(3)] == [0, 3, 0]
    second, _ = replay()
    return first + " " + second


if __name__ == "__main__":
    print(asyncio.run(verify()))
