"""No checkout imports. Two independent switches, fixed seats and endowments."""

import asyncio
import json

from megumi import HumanSeat, World, history_fingerprint
from megumi.organization import compile_structure


def example(merged=False, common=False, bypass=False):
    base = {
        "rounds": 3,
        "actors": {x: {"budget": {"energy": 3}, "stable_actor_id": "unit_" + x} for x in "abcde"},
        "actions": [
            {"id": "tell", "cost": {"energy": 1}, "signal": 1},
            {"id": "relay", "cost": {"energy": 1}, "signal": 0},
            {"id": "approve", "cost": {"energy": 1}},
            {"id": "close", "cost": {"energy": 1}},
            {"id": "idle", "cost": {"energy": 0}, "idle": True},
        ],
        "edges": [
            {"source": x, "target": y, "detection": 1} for x, y in ("ac", "ad", "bc", "bd", "ce", "ae")
        ],
        "runtime": {
            "initial_state": {"open": 1},
            "effects": [{"actions": ["close"], "set_state": {"open": 0}}],
            "availability": {"relay": {"received": {"sender": "a", "symbols": ["1"], "within": 1}}},
        },
    }
    routes = [
        {"source": "first", "target": "review", "field": "open"},
        {"source": "second", "target": "sign", "field": "open"},
    ]
    if bypass:
        routes.append({"source": "first", "target": "monitor"})
    spec = {
        "bindings": {
            "all": list("abcde"),
            "first": ["a"],
            "second": ["a" if common else "b"],
            "review": ["c"],
            "sign": ["c" if merged else "d"],
            "monitor": ["e"],
        },
        "grants": {
            "all": ["idle"],
            "first": ["tell"],
            "second": ["tell"],
            "review": ["relay", "close"],
            "sign": ["approve"],
        },
        "networks": {"feed": routes, "report": [{"source": "review", "target": "monitor"}]},
        "routes": {"tell": {"network": "feed"}, "relay": {"network": "report"}},
    }
    return base, spec


def manual(base):
    return dict(
        base,
        actors={
            n: dict(base["actors"][n], actions=actions)
            for n, actions in zip(
                "abcde",
                [
                    ["tell", "idle"],
                    ["tell", "idle"],
                    ["relay", "close", "idle"],
                    ["approve", "idle"],
                    ["idle"],
                ],
            )
        },
        runtime=dict(
            base["runtime"],
            systems={
                "networks": {
                    "feed": [
                        {"source": "a", "target": "c", "field": "open"},
                        {"source": "b", "target": "d", "field": "open"},
                    ],
                    "report": [{"source": "c", "target": "e"}],
                },
                "routes": {"tell": {"network": "feed"}, "relay": {"network": "report"}},
            },
        ),
    )


async def play(w, common=False):
    names = list(w.rules.actors)
    s = w.session(17, seats={k: HumanSeat() for k in names})

    def views():
        return {k: w.observe(s, k) for k in names}

    steps = [views()]
    for commands in [{"a": "tell", **({} if common else {"b": "tell"})}, {"c": "relay"}, {}]:
        async for _ in s.stream(
            actions={i: [commands.get(n, "idle")] for i, n in enumerate(names)}, max_steps=1
        ):
            pass
        steps.append(views())
    wire = w.export(s).to_dict()
    assert history_fingerprint(w.replay(wire)) == wire["fingerprint"]
    return steps, wire["fingerprint"]


async def verify():
    result = []
    for merged in (False, True):
        for common in (False, True):
            base, spec = example(merged, common)
            w, cfg, index = compile_structure(base, spec)
            v, fp = await play(w, common)
            assert len(v[0]) == 5 and v[0]["c"].info.budget == [3]
            assert ("approve" in v[0]["c"].legal) == merged
            assert ("approve" in v[0]["d"].legal) != merged
            assert "relay" not in v[0]["c"].legal and "relay" in v[1]["c"].legal
            assert "approve" not in v[1]["e"].legal and "relay" not in v[1]["e"].legal
            assert not v[1]["e"].info.observations and v[2]["e"].info.observations == [(1, 2, 0)]
            assert v[1]["a"].info.budget == [2]
            assert len(v[1]["c"].info.observations) == (2 if merged and not common else 1)
            assert len(v[1]["d"].info.observations) == int(not merged)
            assert v[1]["c" if merged else "d"].info.observations[-1][1] == (0 if common else 1)
            if not merged and not common:
                assert cfg == manual(base)
                written = World.from_yaml(json.dumps(manual(base)))
                assert (await play(written)) == (v, fp)
            result.append(fp)
    return result


if __name__ == "__main__":
    print(asyncio.run(verify()))
