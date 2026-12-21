"""Small public-API parity vectors. All rows are synthetic, host-only fixtures."""
import asyncio
import hashlib
import json

from megumi import HumanSeat, World, history_fingerprint


def scenario(mode):
    runtime = {"availability": {"ack": {"received": {"sender": "s", "symbols": ["0"], "within": 1}}}}
    if mode == "contact":
        runtime.update(groups={"direct": ["s", "r"]}, channels={"send": ["direct"]},
                       contact_traces={"send": ["w"]})
    if mode == "broadcast":
        runtime["systems"] = {"shared_expression": ["s"]}
    noise = [1, 1, 1]
    if mode in ("broadcast", "independent"):
        noise[0] = 0.5
    if mode in ("out", "base", "in"):
        noise[("out", "base", "in").index(mode)] = 0
    return dict(
        rounds=3, signal_count=2, noise=[1, 1, 1], runtime=runtime,
        actors={k: dict(actions=acts + ["idle"], budget={"unit": 2})
                for k, acts in zip("srw", (["send", "work"], ["ack"], []))},
        actions=[dict(id="idle", idle=True, cost={"unit": 0}),
                 dict(id="work", cost={"unit": 1}),
                 dict(id="send", cost={"unit": 1}, signal=0),
                 dict(id="ack", cost={"unit": 1}, signal=1)],
        edges=[dict(source=a, target=b, detection=int(mode != "miss"),
                    noise=noise if a == "s" else [1, 1, 1])
               for a, b in ("sr", "sw", "rs")],
    )


async def sample(w, seed, plan):
    names = list(w.rules.actors)
    s = w.session(seed, seats={k: HumanSeat() for k in names})
    frames = []
    commands = []
    for step in range(4):
        views = {k: w.observe(s, k) for k in names}
        frames.append({k: dict(budget=v.info.budget, legal=v.legal, plans=v.plans, seen=v.info.observations)
                       for k, v in views.items()})
        if step == 3:
            break
        cmd = {k: ["idle"] for k in names}
        if step == 0:
            cmd["s"] = plan
        if step == 1 and "ack" in views["r"].legal:
            cmd["r"] = ["ack"]
        for k, v in views.items():
            assert cmd[k] in v.plans, (step, k, cmd[k], v.plans)
        commands.append(cmd)
        async for _ in s.stream(actions={i: cmd[k] for i, k in enumerate(names)}, max_steps=1):
            pass
    wire = w.export(s).to_dict()
    history = w.replay(wire)
    assert history_fingerprint(history) == wire["fingerprint"]
    try:
        w.joint_audit(wire)
    except PermissionError:
        pass
    else:
        raise AssertionError("audit accepted without explicit authorization")
    rows = w.joint_audit(wire, authorized=True)
    for t, rec in enumerate(history):
        for (i, j), any_seen in rec.discoveries.items():
            delivered = [r for r in rows if (r["step"], r["source"], r["target"]) == (t, names[i], names[j])]
            assert bool(any_seen) == any(r["discovered"] for r in delivered)
    assert "ack" not in frames[0]["r"]["legal"] and "ack" not in frames[2]["r"]["legal"]
    assert not frames[1]["s"]["seen"]
    assert frames[2]["s"]["seen"] == ([(1, 1, 1)] if commands[1]["r"] == ["ack"] else [])
    return dict(seed=seed, actions=commands, frames=frames, events=rows, fingerprint=wire["fingerprint"])


async def vectors():
    result = {}
    split = False
    expected = {"out": [0, 1, 1, 1], "base": [0, 0, 1, 1], "in": [0, 0, 0, 1]}
    for mode in ("blank", "work", "miss", "contact", "clear", *expected, "broadcast", "independent"):
        world = scenario(mode)
        w = World.from_yaml(json.dumps(world))
        plan = {"blank": ["idle"], "work": ["work"]}.get(mode, ["work", "send"])
        samples = []
        for seed in range(6 if mode in ("broadcast", "independent") else 1):
            row = await sample(w, seed, plan)
            samples.append(row)
            first = row["frames"][1]
            assert first["s"]["budget"] == [{"blank": 2, "work": 1}.get(mode, 0)]
            events = [e for e in row["events"] if e["step"] == 0]
            assert all(e["status"] == "silent" and not e["attempted"]
                       for e in events if e["action"] != "send")
            raised = [e for e in events if e["action"] == "send"]
            if mode == "miss":
                assert len(raised) == 2 and all(e["status"] == "absent" for e in raised)
            if mode == "contact":
                assert first["w"]["seen"] == [(0, 0, "⊥")]
            if mode in expected:
                assert len(raised) == 2 and all(e["trace"] == expected[mode] for e in raised)
            if mode in ("broadcast", "independent"):
                same = first["r"]["seen"] == first["w"]["seen"]
                if mode == "broadcast":
                    assert same
                else:
                    split |= not same
        result[mode] = dict(world=world, samples=samples)
    assert split
    for seat in ("r", "w"):
        for m in ("work", "miss"):
            assert result[m]["samples"][0]["frames"][1][seat] == result["blank"]["samples"][0]["frames"][1][seat]
    return result


def digest(data):
    return hashlib.sha256(json.dumps(data, ensure_ascii=False, separators=(",", ":")).encode()).hexdigest()


async def verify():
    data = await vectors()
    expected = "0c70bcb39ad1099d36f520f35b96d6f9ea0b3a96bb83696dae6dc6485e889b4b"
    if digest(data) != expected:
        raise ValueError("external contract drift")
    return data


if __name__ == "__main__":
    print(json.dumps(asyncio.run(verify()), ensure_ascii=True, separators=(",", ":")))
