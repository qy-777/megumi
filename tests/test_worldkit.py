import asyncio
import runpy

import pytest

from megumi.worldkit import (
    Problem,
    compile_world,
    mission_id,
    objectives,
    policies_for,
    resolve,
    streams_for,
    validate,
)

probe = runpy.run_path("tests/worldkit_probe.py")
document = probe["document"]


@pytest.fixture(autouse=True)
def sandbox(monkeypatch):
    monkeypatch.setenv("MEGUMI_SANDBOX_MODE", "1")


def test_public_flow():
    assert asyncio.run(probe["verify"]()) == "cf7248217da0ce6036b029086346cad8"


def test_annotations_and_team_expansion_do_not_change_physics():
    d = document()
    w, *layout = compile_world(d)
    d.update(title="presentation", format="megumi-lab-creator/2")
    d["people"][0].update(team="source", name="hub", endings=[{}])
    d["actions"][0].update(ownersTeam="source", owners=[], say="private")
    assert resolve(d)["actions"][0]["owners"] == [4]
    assert validate(d) == d
    other, *expanded = compile_world(d)
    assert expanded == layout and w.config_hash == other.config_hash
    assert d["actions"][0]["owners"] == []


@pytest.mark.parametrize("seed", [False, -1, 1.0, 2**32])
def test_seeds(seed):
    with pytest.raises(Problem, match="32-bit"):
        streams_for(document(), seed)


def test_coordinates_and_fresh_policies():
    d = document()
    d["people"][1]["rules"] = []
    assert streams_for(d, 0) == {"initial": 0, "policy": 17, "channel": 17}
    d["detection"] = 50
    assert streams_for(d, 0) == {"initial": 0, "policy": 17, "channel": 0}
    d["slots"] = 2
    d["cycle"] = {"phases": [{"active": [4]}, {"active": [7]}]}
    _, names, menu, signals = compile_world(d)
    assert all(p.combo and p.width == 2 for p in policies_for(d, names, menu, signals).values())
    with pytest.raises(Problem, match="mapping"):
        policies_for(d, names[::-1], menu, signals)


@pytest.mark.parametrize(
    "bad", [{"owners": [True]}, {"targets": [4]}, {"requires": 8}, {"kind": "script"}]
)
def test_bad_actions(bad):
    d = document()
    d["actions"][0].update(bad)
    with pytest.raises(Problem) as exc:
        compile_world(d)
    assert exc.value.field.startswith(("actions", "people"))


def test_hidden_result_does_not_gate_attempt():
    def attempt(chance):
        d = document()
        d["people"][1].update(chance=chance, rules=[])
        d["people"][0].update(mode="task", mission=8)
        d["actions"][0].update(kind="task", follow=False, targets=[], hiddenBy=7)
        w, *layout = compile_world(d)
        s = w.session(17, seats=policies_for(d, *layout), streams=streams_for(d, 55))
        initial = w.observe(s, "r4")
        assert mission_id(initial.info.visible, "r4") == 8
        assert objectives(initial.info.visible, "r4") is False
        rows = list(s.events(auto=True, max_steps=1))
        picks = [r["actions"] for r in rows if r["event"] == "seat_decided" and r["actor"] == 0]
        return initial, picks, objectives(w.observe(s, "r4").info.visible, "r4")

    denied, picks, failed = attempt(0)
    granted, other, success = attempt(100)
    assert picks and picks == other
    assert denied.info == granted.info and denied.legal == granted.legal
    assert not failed and success


def test_capacity_vectors():
    import json
    from pathlib import Path
    expected = json.loads(Path("tests/capacity_vectors.json").read_text())
    assert asyncio.run(runpy.run_path("tests/capacity_probe.py")["capacity"]()) == expected
