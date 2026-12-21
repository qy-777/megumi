"""Self-contained v2 compiler and local policy verification, including Pyodide."""

import json

from megumi import history_fingerprint
from megumi.worldkit import Forest, compile_world, policies_for, streams_for


def document():
    rule = {
        "kind": "yes",
        "when": "received",
        "source": 4,
        "peer": 4,
        "action": 8,
        "event": 8,
        "place": -1,
        "priority": 2,
        "value": 0,
        "weight": 1,
    }
    return {
        "rounds": 4,
        "travel": 1,
        "places": [{"id": 2}],
        "people": [
            {
                "id": i,
                "start": 2,
                "mode": "ask" if i == 4 else "wait",
                "chance": 0,
                "goal": 0,
                "energy": 3,
                "strict": i != 4,
                "rules": [rule] if i == 7 else [],
            }
            for i in (4, 7, 9)
        ],
        "actions": [
            {
                "id": 8,
                "kind": "ask",
                "place": -1,
                "owners": [4],
                "targets": [7],
                "public": False,
                "near": True,
                "follow": True,
                "once": True,
                "cost": 1,
                "gain": 2,
                "price": 1,
                "reward": 1,
            }
        ],
    }


async def verify():
    d = document()
    source = json.dumps(d)
    w, names, menu, signals = compile_world(d)
    assert names == ["r4", "r7", "r9"] and json.dumps(d) == source
    seats = policies_for(d, names, menu, signals)
    streams = streams_for(d, 42)
    assert streams == {"initial": 42, "policy": 42, "channel": 17}
    session = w.session(17, seats=seats, streams=streams)
    # A visiting conservator asks a curator to supervise one restoration.
    bindings = {"ask8_r4_r7": "apply", "yes8_r7_r4": "accept", "finish8_r4_r7": "leave"}
    initial = Forest((-1, -1, -1), 2)
    live = [initial]
    turns = []
    for t in range(4):
        rows = [r async for r in session.stream(auto=True, max_steps=1)]
        turns.extend(row["turn"] for row in rows if row["event"] == "step_settled")
        f, _ = live[-1].settle(names, menu, session.line.history[-1], bindings)
        live.append(f)
        assert f.permits(1, 0) == (t == 1)
        assert f.view(2) == initial.view(2)
        if t == 0:
            recipient = w.observe(session, "r7")
            outsider = w.observe(session, "r9")
            assert any(
                type(x) is int and signals[x][0] == "ask" for _, _, x in recipient.info.observations
            )
            assert not any(type(x) is int for _, _, x in outsider.info.observations)
            assert "readyr4" not in outsider.info.visible
    assert turns == [1, 2, 3, 4]
    assert seats["r7"].trace[1]["id"] == "yes8_r7_r4"
    assert w.observe(session, "r4").info.visible["scorer4"] == 2
    assert policies_for(d, names, menu, signals)["r7"].trace == {}
    wire = w.export(session).to_dict()
    assert wire["version"] == 4 and history_fingerprint(w.replay(wire)) == wire["fingerprint"]
    replay = initial
    for record in w.replay(wire):
        replay, _ = replay.settle(names, menu, record, bindings)
        assert replay == live[record.t + 1]
    return wire["fingerprint"]


if __name__ == "__main__":
    import asyncio

    print(asyncio.run(verify()))
