"""Run with python -I joint_probe.py after installing the N28 candidate."""

import json
from megumi import World, HumanSeat, history_fingerprint


def example(rate=1):
    return dict(
        rounds=1,
        actors={
            n: dict(budget={"unit": 2}, actions=actions, stable_actor_id="unit_" + n)
            for n, actions in zip(
                "abcde", [["send", "copy", "idle"], ["other", "idle"], ["idle"], ["idle"], ["idle"]]
            )
        },
        actions=[
            dict(id=n, cost={"unit": 1}, signal=x) for n, x in zip(["send", "copy", "other"], [0, 0, 1])
        ]
        + [dict(id="idle", idle=True, cost={"unit": 0})],
        edges=[dict(source=i, target=j, detection=1) for i, j in ("ac", "bc", "ad", "ae")],
        runtime=dict(
            joint=dict(
                decoders={"c": {"conflict_erasure": rate}},
                sources={"send": "origin", "copy": "origin", "other": "second"},
            )
        ),
    )


async def simulate(d, seed=0, picks=("send",)):
    w = World.from_yaml(json.dumps(d))
    names = list(w.rules.actors)
    s = w.session(17, seats={k: HumanSeat() for k in names}, streams={"channel": seed})
    async for _ in s.stream(
        actions={
            i: list(picks) if k == "a" else ["other"] if k == "b" else ["idle"]
            for i, k in enumerate(names)
        }
    ):
        pass
    wire = w.export(s).to_dict()
    assert history_fingerprint(w.replay(wire)) == wire["fingerprint"]
    rows = w.joint_audit(wire, authorized=True)
    return w, wire, rows, w.observe(s, "c")


def run(*args):
    import asyncio

    return asyncio.run(simulate(*args))


async def verify():
    d = example()
    w, wire, rows, v = await simulate(d)
    inbox = [r for r in rows if r["target"] == "c"]
    assert sorted(r["trace"][2] for r in inbox) == [0, 1]
    assert all(r["trace"][3] == "⊥" and r["conflict"] for r in inbox)
    assert all(y == "⊥" for t, i, y in v.info.observations)
    assert all(r["trace"][-1] == 0 for r in rows if r["target"] != "c")
    assert "origin" not in v.model_dump_json()
    d["edges"][1]["detection"] = 0
    _, _, rows, v = await simulate(d)
    assert v.info.observations == [(0, 0, 0)]
    assert any(r["source"] == "b" and not r["discovered"] and r["trace"] is None for r in rows)
    d["edges"][1].update(detection=1, disclosure=0)
    assert (await simulate(d))[3].info.observations == [(0, 0, 0), (0, 1, "⊥")]
    return wire["fingerprint"]


if __name__ == "__main__":
    import asyncio

    print(asyncio.run(verify()))
