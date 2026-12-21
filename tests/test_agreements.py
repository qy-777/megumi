import asyncio
import runpy

import pytest

from megumi import HumanSeat, history_fingerprint
from megumi.worldkit import compile_world, memory_for, policies_for, streams_for

base = runpy.run_path("tests/channels_probe.py")["base"]


def scenario(mutual=False, mask=None, grants=False, explicit=False, selected=0):
    d = dict(
        base(),
        actions=[
            dict(
                id=7,
                kind="ask",
                owners=[1, 2] if mutual else [1, 3],
                targets=[1, 2] if mutual else [2],
                public=False,
                place=-1,
                near=False,
                follow=False,
                cost=1,
                gain=0,
                reward=0,
                price=1,
                agreement=dict(cancelCost=1),
                semantics=dict(topic="review"),
            )
        ],
    )
    if explicit:
        d["actions"][0]["checks"] = [dict(kind="score", ref=-1, value=0)]
    if mask:
        d["channels"] = [dict(source=1, target=2, **{mask: 0})]
    if grants:
        d["rounds"] = 6
        d["actions"].append(
            dict(
                id=8,
                kind="task",
                owners=[2],
                targets=[],
                public=False,
                place=-1,
                near=False,
                follow=False,
                cost=0,
                gain=1,
                authorizations=[dict(action=7, peer=p) for p in (1, 3)],
            )
        )
    d["people"][1]["rules"] = [
        dict(
            kind="dissolve",
            action=7,
            peer=1,
            when="always",
            event=-1,
            source=-1,
            place=-1,
            value=0,
            priority=1,
            weight=1,
            checks=[dict(kind="agreement", ref=7, peer=1, value=1)],
        )
    ]
    from megumi.worldkit import validate_project

    files = runpy.run_path("tests/channels_probe.py")["files"]
    result = validate_project(files({"channels": [], **d}))
    assert result["ok"], result
    w, names, menu, signals = compile_world(d)
    s = w.session(17, seats={k: HumanSeat() for k in names}, streams=streams_for(d, 42))

    def view(i):
        return w.observe(s, names[i])

    def memory(i):
        return memory_for(d, names, signals, view(i).info)

    def aid(i, tag, peer):
        return next(
            k
            for k, v in menu[names[i]].items()
            if v["kind"] == tag and v["peer"] == (None if peer is None else names[peer])
        )

    async def step(*moves):
        actions = {i: ["idle"] for i in range(3)}
        for move in moves:
            actions[move[0]] = [aid(*move)]
        async for _ in s.stream(actions=actions):
            pass
        if not moves:
            wire = w.export(s).to_dict()
            assert history_fingerprint(w.replay(wire)) == wire["fingerprint"]

    async def run():
        other = 1 if mutual else 2
        await step((0, "ask", 1), (other, "ask", 0 if mutual else 1))
        if mask:
            assert aid(1, "yes", 0) not in view(1).legal
            assert aid(1, "yes", 2) in view(1).legal
            assert all(
                e.get("contact") for e in memory(1)["events"] if e["sender"] == "r1"
            )
            return
        assert memory(1)["events"][0]["semantics"]["topic"] == "review"
        if mutual:
            await step((1, "yes", 0), (0, "yes", 1))
        else:
            await step((1, "yes", selected))
            if selected:
                assert aid(1, "dissolve", 0) not in view(1).legal
                assert aid(1, "dissolve", 2) in view(1).legal
                await step((1, "dissolve", 2))
                assert not memory(2)["agreements"][0]["active"]
                await step()
                return
            assert aid(1, "dissolve", 2) not in view(1).legal
        assert [len(memory(i)["agreements"]) for i in range(3)] == [1, 1, 0]
        policy = policies_for(d, names, menu, signals)["r2"]
        assert policy.custom(
            view(1).info.model_dump(), set(view(1).legal) - {"idle"}, 0
        ) == aid(1, "dissolve", 0)
        if grants:
            assert aid(1, "task", None) not in view(1).legal
            await step((2, "ask", 1))
            await step((1, "yes", 2))
            assert aid(1, "task", None) in view(1).legal
            await step((0, "dissolve", 1), (1, "task", None))
            assert view(1).info.visible["scorer2"] == 1
            assert aid(1, "task", None) not in view(1).legal
            await step()
            return
        if not mutual:
            before = view(1)
            with pytest.raises(ValueError):
                await step((0, "dissolve", 1), (1, "dissolve", 2))
            assert view(1) == before
        await step((1, "dissolve", 0), (0, "dissolve", 1))
        for i in (0, 1):
            info = view(i).info
            assert info.budget[info.resource_names.index("energy")] == (
                1 if mutual else 2
            )
            assert not memory(i)["agreements"][0]["active"]
            assert aid(i, "dissolve", 1 - i) not in view(i).legal
        await step()

    asyncio.run(run())


def test_review():
    scenario()
    scenario(True)
    scenario(explicit=True)
    scenario(selected=2)
    scenario(mask="detection")
    scenario(mask="disclosure")
    scenario(grants=True)


def test_decoded_semantics_and_replay_identity():
    d = runpy.run_path("tests/channels_probe.py")["invitation"]()
    for action, tone in zip(d["actions"], ("formal", "warm")):
        action["semantics"] = dict(tone=tone)
    w, names, _, signals = compile_world(d)
    info = dict(
        actor=1, turn=1, observations=[(0, 0, 1), (0, 0, 1), (0, 0, "⊥"), (1, 0, 0)]
    )
    events = memory_for(d, names, signals, info)["events"]
    assert [row["sequence"] for row in events] == [0, 1, 2]
    assert events[0]["semantics"] == dict(tone="warm")
    assert "semantics" not in events[2]
    d["actions"][1]["semantics"]["tone"] = "cold"
    assert compile_world(d)[0].config_hash != w.config_hash
