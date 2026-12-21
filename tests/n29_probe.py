"""Public SDK only. Run python -I n29_probe.py in an installed environment."""
import asyncio
import hashlib
import json
from itertools import product

from megumi import HumanSeat, World, history_fingerprint
from megumi.organization import compile_structure


def inquiry(mode):
    rt = dict(availability={"answer": {"received": dict(sender="a", symbols=["1"], within=1)}})
    if mode in ("private", "trace"):
        rt.update(groups={"ab": ["a", "b"]}, channels={"ask": ["ab"]})
        if mode == "trace":
            rt["contact_traces"] = {"ask": ["c"]}
    return dict(
        rounds=3,
        actors={k: dict(actions=actions + ["idle"], stable_actor_id="unit_" + k, budget={"unit": 3})
                for k, actions in zip("abc", [["ask", "work"], ["answer"], ["react"]])},
        actions=[dict(id="ask", signal=1, cost={"unit": 1}),
                 dict(id="work", cost={"unit": 1}),
                 dict(id="answer", signal=0, cost={"unit": 1}),
                 dict(id="react", cost={"unit": 1}),
                 dict(id="idle", idle=True, cost={"unit": 0})],
        edges=[dict(source=i, target=j, detection=int(mode != "miss" or i != "a"))
               for i, j in ("ab", "ac", "ba", "ca")],
        runtime=rt,
    )


async def play(w, script, seed=28):
    names = list(w.rules.actors)
    s = w.session(seed, seats={n: HumanSeat() for n in names})
    views = []
    for picks in [None, *script]:
        if picks is not None:
            actions = {i: picks.get(k, ["idle"]) for i, k in enumerate(names)}
            async for _ in s.stream(actions=actions, max_steps=1):
                pass
        views.append({k: w.observe(s, k) for k in names})
    wire = w.export(s).to_dict()
    history = w.replay(wire)
    assert history_fingerprint(history) == wire["fingerprint"]
    rows = w.joint_audit(wire, authorized=True)
    for t, rec in enumerate(history):
        for (i, j), any_seen in rec.discoveries.items():
            events = [r for r in rows if (r["step"], r["source"], r["target"]) == (t, names[i], names[j])]
            assert bool(any_seen) == any(r["discovered"] for r in events)
            for r in events:
                y = rec.event_observations[i, j, r["event"]]
                assert r["observed"] == r["discovered"] == (y != "∅")
                assert r["content"] == (None if y in ("∅", "⊥") else y)
                if y == "∅":
                    assert not r["receipt"] and r["trace"] is r["candidate"] is None
    return views, rows, wire["fingerprint"]


def signatures(nested, swap=False):
    fields = dict(first=0, second=0, veto=0)
    tests = [dict(at_least={"first": 1}), dict(at_least={"second": 1}), dict(below={"veto": 1})]
    if nested:
        tests = [{"all": tests[:2]}, tests[2]]
    duties = [*fields, "execute"]
    base = dict(
        rounds=2, actors={k: dict(budget={"unit": 2}, stable_actor_id="unit_" + k) for k in "abcd"},
        actions=[dict(id=k, cost={"unit": 1}) for k in duties] + [dict(id="idle", idle=True, cost={"unit": 0})],
        edges=[],
        runtime=dict(initial_state=fields, visible_fields={"d": list(fields)},
                     effects=[dict(actions=[k], set_state={k: 1}) for k in fields],
                     availability=dict(execute=dict(condition={"all": tests}))),
    )
    spec = dict(bindings={"everyone": list("abcd"), **{k: [v] for k, v in zip(duties, "bacd" if swap else "abcd")}},
                grants={"everyone": ["idle"], **{k: [k] for k in duties}}, networks={}, routes={})
    return base, spec


async def verify():
    result = {}
    for mode in ("public", "trace", "private", "miss"):
        w = World.from_yaml(json.dumps(inquiry(mode)))
        blank, idle, _ = await play(w, [{}, {}, {}])
        assert all(r["status"] == "silent" and not r["attempted"] for r in idle)
        assert blank[1]["a"].info.budget == [3]
        yes = mode != "miss"
        v, rows, result[mode] = await play(w, [
            {"a": ["ask", "work"]}, {"c": ["react"], **({"b": ["answer"]} if yes else {})}, {}
        ])
        assert v[1]["a"].info.budget == [1] and v[2]["c"].info.budget == [2]
        assert "answer" not in v[0]["b"].legal and ("answer" in v[1]["b"].legal) == yes
        assert "answer" not in v[2]["b"].legal
        assert not v[1]["a"].info.observations
        assert v[2]["a"].info.observations == ([(1, 1, 0)] if yes else [])
        if mode in ("private", "miss"):
            assert v[1]["c"] == blank[1]["c"]
        else:
            assert v[1]["c"].info.observations == [(0, 0, "⊥" if mode == "trace" else 1)]
        assert all(r["status"] == "silent" for r in rows if r["action"] in ("work", "react", "idle"))
        assert all(r["attempted"] for r in rows if r["action"] == "ask")
        assert any(r["status"] == ("content" if yes else "absent") for r in rows if r["target"] == "b")
        if yes:
            assert any(r["content"] == 0 for r in rows)
        if mode == "trace":
            assert any(r["status"] == "contact" for r in rows)
    # Same provenance label, with or without a shared binary expression draw.
    grouped = []
    for shared in (False, True):
        d = inquiry("public")
        d["noise"] = [0.5, 1, 1]
        joint = d["runtime"]["joint"] = dict(sources={"ask": "sensor"})
        if shared:
            joint["draws"] = [dict(source="a", target=k, layer="out", group="pair") for k in "bc"]
        for seed in range(6):
            async def sample():
                _, rows, fp = await play(World.from_yaml(json.dumps(d)), [{"a": ["ask"]}, {}, {}], seed)
                return {r["target"]: (r["event"], r["content"]) for r in rows if r["evidence"] == "sensor"}, fp

            pair, result[f"sample-{int(shared)}-{seed}"] = await sample()
            assert set(pair) == {"b", "c"}
            if shared:
                assert pair["b"] == pair["c"]
            else:
                grouped.append(pair["b"] == pair["c"])
            d["actors"] = dict(reversed(d["actors"].items()))
            d["edges"].reverse()
            assert (await sample())[0] == pair
    assert not all(grouped)
    for nested, swap in product((False, True), repeat=2):
        w, _, _ = compile_structure(*signatures(nested, swap))
        for x, y, z in product((0, 1), repeat=3):
            allowed = bool(x and y and not z)
            picks = {k: [name] for k, name, bit in zip("bac" if swap else "abc", ("first", "second", "veto"), (x, y, z)) if bit}
            v, _, fp = await play(w, [picks, {"d": ["execute"]} if allowed else {}])
            assert "execute" not in v[0]["d"].legal and ("execute" in v[1]["d"].legal) == allowed
            assert all("execute" not in v[1][k].legal for k in "abc")
            key = f"sign-{int(swap)}-{x}{y}{z}"
            assert result.setdefault(key, fp) == fp
    return hashlib.sha256(json.dumps(result, sort_keys=True).encode()).hexdigest()


if __name__ == "__main__":
    print(asyncio.run(verify()))
