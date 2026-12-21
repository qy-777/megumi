import asyncio
import json
import runpy
from copy import deepcopy

import pytest
from megumi import HumanSeat
from megumi.organization import compile_structure

probe = runpy.run_path("tests/organization_probe.py")
example = probe["example"]


def test_matrix():
    assert asyncio.run(probe["verify"]()) == [
        "8687b2482414dcd38dee46bc6708ec37",
        "8d383c93b0c5d68d122429edb9546cab",
        "11a99dc67e14019bfd59134611ecac95",
        "61653db595c4a2a88e11c492f8857f30",
    ]


def test_dynamic_and_bypass():
    async def play():
        b, d = example(bypass=True)
        w, c, i = compile_structure(b, d)
        s = w.session(17, seats={x: HumanSeat() for x in c["actors"]})

        async def step(a, c):
            async for _ in s.stream(
                actions={0: [a], 1: ["idle"], 2: [c], 3: ["idle"], 4: ["idle"]}, max_steps=1
            ):
                pass

        await step("tell", "close")
        assert w.observe(s, "c").info.observations == [(0, 0, 1)]
        assert w.observe(s, "e").info.observations == [(0, 0, 1)]
        assert "close" not in w.observe(s, "e").legal
        assert "relay" in w.observe(s, "c").legal
        assert "tell" in w.observe(s, "a").legal
        await step("tell", "relay")
        assert w.observe(s, "c").info.observations == [(0, 0, 1)]
        assert "relay" not in w.observe(s, "c").legal
        assert w.observe(s, "e").info.observations == [(0, 0, 1), (1, 2, 0), (1, 0, 1)]
        assert w.observe(s, "a").info.budget == [1]
        await step("idle", "idle")
        assert len(w.replay(w.export(s))) == 3

    asyncio.run(play())


def test_no_discovery_no_authority():
    b, d = example()
    b["edges"][0]["detection"] = 0
    w, _, _ = compile_structure(b, d)
    s = w.session(17, seats={x: HumanSeat() for x in b["actors"]})
    list(s.events(actions={0: ["tell"], **{i: ["idle"] for i in range(1, 5)}}, max_steps=1))
    assert not w.observe(s, "c").info.observations
    assert "relay" not in w.observe(s, "c").legal
    assert "approve" not in w.observe(s, "c").legal
    assert w.observe(s, "a").info.budget == [2]


def test_reorder_multiple_executors_and_source_rows():
    b, d = example(True, True)
    d["bindings"]["sign"].append("d")
    before = deepcopy((b, d))
    w, c, i = compile_structure(b, d)
    assert (b, d) == before
    assert i["origins"]["feed"][0]["rows"] == [0, 1]
    assert i["grants"]["a"]["tell"] == ["first", "second"]
    assert c["actors"]["a"]["actions"].count("tell") == 1
    assert all("approve" in c["actors"][x]["actions"] for x in "cd")
    assert i == json.loads(json.dumps(i))
    b["actors"] = dict(reversed(b["actors"].items()))
    d["bindings"]["sign"].reverse()
    w2, c2, i2 = compile_structure(b, d)
    assert c2 == c and i2 == i
    assert asyncio.run(probe["play"](w, True)) == asyncio.run(probe["play"](w2, True))


def test_tree_opt_in():
    b, d = example()
    d["networks"]["overlay"] = [
        dict(source="first", target="second"),
        dict(source="second", target="first"),
    ]
    compile_structure(b, d)
    d["trees"] = ["overlay"]
    with pytest.raises(ValueError, match="cycle"):
        compile_structure(b, d)
    d["networks"]["overlay"].pop()
    compile_structure(b, d)


@pytest.mark.parametrize(
    "bad,reason",
    [
        (lambda b, d: d["bindings"]["first"].append("gone"), "unknown seat"),
        (lambda b, d: d["grants"]["sign"].append("typo"), "unknown action"),
        (lambda b, d: d["routes"]["tell"].update(network="typo"), "missing network"),
        (lambda b, d: d["networks"]["feed"][1].update(field="typo"), "unknown state"),
        (lambda b, d: d["networks"]["feed"][1].update(threshold=2), "conflicting arc"),
        (lambda b, d: b["actors"]["e"].update(actions=["approve"]), "grants only"),
        (lambda b, d: b["edges"].pop(0), "missing physical edge"),
        (lambda b, d: d["routes"].pop("relay"), "routes.relay"),
        (lambda b, d: b["actors"]["b"].update(stable_actor_id="unit_a"), "stable_actor_id"),
        (lambda b, d: d["bindings"]["first"].append("a"), "duplicate reference"),
        (lambda b, d: d.update(extra=True), "Extra inputs"),
    ],
)
def test_invalid(bad, reason):
    b, d = example(True, True)
    bad(b, d)
    with pytest.raises(ValueError, match=reason):
        compile_structure(b, d)
