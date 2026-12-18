import asyncio
import runpy

import pytest

from megumi.worldkit import Problem, compile_world, relation_events_for, relations_for

probe = runpy.run_path("tests/relations_probe.py")
document = probe["document"]


def test_verified_projection(monkeypatch):
    monkeypatch.setenv("MEGUMI_SANDBOX_MODE", "1")
    assert asyncio.run(probe["verify"]()) == "9f8e4f411ebb10b0c4ea97116a0d2f4d"


def test_ties_and_thresholds():
    d = document()
    d["detection"] = 0
    d["relations"][0]["start"] = 0
    d["people"][1:3] = reversed(d["people"][1:3])
    assert asyncio.run(probe["select"](d)) == "r2"
    rank = d["people"][0]["rules"][0]["rank"]
    rank["at_least"] = 1
    assert asyncio.run(probe["select"](d)) is None
    d["detection"] = 100
    assert asyncio.run(probe["select"](d)) == "r2"
    rank["below"] = 2
    assert asyncio.run(probe["select"](d)) is None
    rank["at_least"] = -1
    assert asyncio.run(probe["select"](d)) == "r1"


def test_public_bystander_and_zero():
    d = document()
    d["actions"][0]["public"] = True
    d["relations"].append(
        {"id": 6, "events": [{"action": 10, "kind": "task", "delta": 3, "scope": "seen"}]}
    )
    w, names, menu, signals = compile_world(d)
    from megumi.worldkit import policies_for

    s = w.session(17, seats=policies_for(d, names, menu, signals))
    list(s.events(auto=True, max_steps=1))
    info = w.observe(s, "r3").info
    assert relations_for(d, names, signals, info)["r1"] == {"5": 1, "6": 3}
    assert len(relation_events_for(d, names, signals, info)) == 1
    info = {"actor": 0, "turn": 1, "observations": [(0, 1, "⊥"), (0, 1, "∅"), (0, 1, 0), (1, 1, 0)]}
    assert relations_for(d, names, signals, info)["r1"] == {"5": 0, "6": 3}
    assert len(relation_events_for(d, names, signals, info)) == 2


def test_missing_observation_and_unchanged_menu():
    d = document()

    def snapshot():
        w, names, menu, signals = compile_world(d)
        s = w.session(17)
        return (
            w.config_hash,
            menu,
            w.observe(s, "r0").info,
            relations_for(d, names, signals, w.observe(s, "r0").info),
        )

    first = snapshot()
    d["people"][0]["rules"][0]["rank"]["below"] = 1
    assert snapshot() == first
    d["people"][1]["chance"] = 100
    assert snapshot()[1:] == first[1:]


@pytest.mark.parametrize(
    "bad",
    [
        {"relation": 7},
        {"at_least": False},
        {"order": "first"},
        {"below": 0, "at_least": 0},
        {"at_least": 0.2},
    ],
)
def test_bad_rank(bad):
    d = document()
    d["people"][0]["rules"][0]["rank"].update(bad)
    with pytest.raises(Problem):
        compile_world(d)


@pytest.mark.parametrize("bad", [{"action": 99}, {"kind": "yes"}, {"scope": "hidden"}, {"delta": True}])
def test_bad_event(bad):
    d = document()
    d["relations"][0]["events"][0].update(bad)
    with pytest.raises(Problem):
        compile_world(d)
