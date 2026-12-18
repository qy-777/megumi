"""WorldKit project, native travel and decision audit. No product imports."""

import asyncio
import json

from megumi import history_fingerprint
from megumi.worldkit import (
    assemble_project,
    compile_world,
    policies_for,
    source_for,
    streams_for,
    validate_project,
)


def parts():
    def rule(kind, priority, action=-1, place=-1, when="always"):
        return {
            "kind": kind,
            "priority": priority,
            "action": action,
            "place": place,
            "when": when,
            "weight": 1,
            "value": 0,
            "source": -1,
            "peer": -1,
            "event": -1,
        }

    def person(i):
        return {"id": i, "start": 10, "energy": 4, "chance": 0, "goal": 0, "strategy": "rules"}

    def task(key, place):
        return {
            "id": key,
            "kind": "task",
            "owners": [4],
            "targets": [],
            "gain": 1,
            "cost": 1,
            "place": place,
            "public": False,
            "near": False,
            "follow": False,
        }

    rules = [
        rule("task", 9, 20, when="ready"),
        rule("move", 6, place=30),
        rule("task", 2, 20),
        rule("move", 7, place=70),
        rule("task", 5, 21),
    ]
    return {
        "parts/base.json": {"rounds": 4, "travel": 1, "places": [{"id": k} for k in (10, 30, 70)]},
        "parts/observer.json": {"people": [person(8)]},
        "parts/worker.json": {"people": [dict(person(4), rules=rules)]},
        "parts/network.json": {
            "routes": [
                {"id": 3, "source": 10, "target": 30, "duration": 2, "cost": 1},
                {"id": 9, "source": 30, "target": 70, "cost": 2, "travelers": [4]},
            ]
        },
        "parts/start.json": {"actions": [task(20, 10)]},
        "parts/end.json": {"actions": [task(21, 70)]},
    }


def files(data=None):
    data = parts() if data is None else data
    manifest = {"format": "megumi-worldkit/1", "modules": list(data)}
    return {
        k: json.dumps(v, ensure_ascii=False, indent=2)
        for k, v in {"manifest.json": manifest, **data}.items()
    }


def document():
    return assemble_project(files())[0]


async def run(d, debug):
    w, names, menu, signals = compile_world(d)
    seats = policies_for(d, names, menu, signals, diagnostics=debug)
    s = w.session(17, seats=seats, streams=streams_for(d, 19))
    rows = []
    for step in range(4):
        v = w.observe(s, "r4")
        assert v.info.visible["locr4"] == [10, -1, 30, 70][step]
        assert v.info.budget[v.info.resource_names.index("energy")] == [4, 3, 3, 1][step]
        targets = [a["index"] for k, a in menu["r4"].items() if a["kind"] == "move" and k in v.legal]
        assert targets == [[30], [], [70], []][step]
        if step == 1:
            assert v.info.present == [] and v.legal == ["idle"]
            if debug:
                s = w.restore(s.checkpoint(w.id, w.config_hash).model_dump(), seats=seats)
        rows.extend([r async for r in s.stream(auto=True, max_steps=1)])
    assert w.observe(s, "r4").info.visible["scorer4"] == 1
    assert all(a.get("route") != 9 for a in menu["r8"].values())
    wire = w.export(s).to_dict()
    assert history_fingerprint(w.replay(wire)) == wire["fingerprint"]
    return wire, rows, seats["r4"].diagnostics


async def verify():
    source = files()
    assert validate_project(source) == {"ok": True, "errors": []}
    d, origins = assemble_project(source)
    assert source_for(origins, "people.1.rules.2.priority") == {
        "file": "parts/worker.json",
        "field": "people.0.rules.2.priority",
    }
    assert d == document()
    invalid = parts()
    invalid["parts/worker.json"]["people"][0]["rules"][2]["peer"] = 8
    problem = validate_project(files(invalid))
    assert not problem["ok"]
    assert problem["errors"][0]["field"] == "people.0.rules.2.peer"
    w, rows, disabled = await run(d, False)
    other, events, audit = await run(json.loads(json.dumps(d)), True)
    assert disabled is None and w == other and rows == events
    rules = audit[0]["passes"][0]["rules"]
    assert [r["status"] for r in rules] == [
        "condition_missed",
        "selected",
        "lower_priority",
        "no_legal_candidate",
        "no_legal_candidate",
    ]
    assert rules[0]["failed"] == "when" and rules[2]["winner"] == 1 and rules[2]["legal"]
    assert audit[1]["reason"] == "strict_idle"
    return w["fingerprint"]


if __name__ == "__main__":
    print(asyncio.run(verify()))
