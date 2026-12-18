import asyncio
import runpy

import pytest

from megumi.worldkit import (
    Problem,
    compile_world,
    estimates_for,
    policies_for,
    streams_for,
    utility_for,
)

probe = runpy.run_path("tests/utility_probe.py")
document = probe["document"]


@pytest.fixture(autouse=True)
def sandbox(monkeypatch):
    monkeypatch.setenv("MEGUMI_SANDBOX_MODE", "1")


def test_all_positions():
    assert asyncio.run(probe["verify"]()) == "9e28775644f0cb8c197f3a25bff7e05e"


def step(d, seed=31):
    w, names, menu, signals = compile_world(d)
    seats = policies_for(d, names, menu, signals)
    s = w.session(17, seats=seats, streams=streams_for(d, seed))
    begin = w.observe(s, "r0")
    rows = list(s.events(auto=True, max_steps=1))
    actor = names.index("r0")
    picks = next(
        row["actions"] for row in rows if row["event"] == "seat_decided" and row["actor"] == actor
    )
    return (
        seats["r0"].trace.get(0),
        [menu["r0"][key].get("peer") for key in picks if key != "idle"],
        begin,
    )


def test_wait_unknown_and_none():
    d = document()
    d["people"][0]["utility"][0]["weight"] = -1
    assert step(d)[0]["reason"] == "wait"
    d["people"][0]["forecasts"] = d["people"][0]["forecasts"][:2]
    d["actions"][0]["place"] = 1
    d["places"].append({"id": 1})
    assert step(d)[0]["reason"] == "unknown"
    d["people"][0]["energy"] = 1
    d["actions"][1]["cost"] = 2
    d["travel"] = 2
    assert step(d)[0]["reason"] == "no_candidates"


def test_ties_use_coordinates_no_menu_preference():
    d = document()
    d["slots"] = 1
    p = d["people"][0]
    p["forecasts"] = p["forecasts"][:1]
    p["forecasts"][0]["peer"] = -1
    selected = [step(d, seed)[1][0] for seed in range(8)]
    assert set(selected) == {"r1", "r2"}
    d["people"][1:] = reversed(d["people"][1:])
    assert selected == [step(d, seed)[1][0] for seed in range(8)]


def test_one_generic_estimate_consumed_only_once():
    d = document()
    p = d["people"][0]
    p["forecasts"] = p["forecasts"][:1]
    p["forecasts"][0]["peer"] = -1
    trace, picks, _ = step(d)
    assert trace["estimate"] == 3 and len(picks) == 1
    p["energy"] = 1
    p["forecasts"].append(document()["people"][0]["forecasts"][-1])
    assert len(step(d)[1]) == 1


def test_rules_without_utility_and_default_no_match():
    d = document()
    p = d["people"][0]
    p.update(strategy="rules", rules=[])
    del p["utility"], p["forecasts"]
    _, picks, v = step(d)
    assert not picks
    _, names, menu, signals = compile_world(d)
    assert utility_for(d, names, signals, v.info) is None
    assert estimates_for(d, names, menu, signals, v.info, v.legal) == {}


def test_missing_observation_is_not_zero():
    d = document()
    w, names, menu, signals = compile_world(d)
    v = w.observe(w.session(17), "r0")
    info = v.info.model_dump()
    del info["visible"]["meter5r0"]
    assert utility_for(d, names, signals, info) is None
    assert set(estimates_for(d, names, menu, signals, info, v.legal).values()) == {None}


def test_multiple_resources_and_directed_records():
    d = document()
    d["stock"] = [
        {"id": 2, "type": "supply", "start": {f"r{i}": 6 for i in range(3)}, "target": {}},
        {"id": 3, "type": "goods", "start": {"r0": 4}, "target": {}},
    ]
    d["relations"] = [{"id": 9, "start": 2, "events": [{"action": 10, "kind": "task", "delta": 1}]}]
    d["people"][0]["utility"].extend(
        [
            {"kind": "supply", "ref": 2, "weight": 2},
            {"kind": "goods", "ref": 3, "weight": -1},
            {"kind": "relation", "peer": 2, "ref": 9, "weight": 3},
        ]
    )
    d["actions"][0]["spend"] = {"s2": 2}
    w, names, menu, signals = compile_world(d)
    v = w.observe(w.session(17), "r0")
    assert utility_for(d, names, signals, v.info) == 6 + 12 - 4 + 6
    estimates = estimates_for(d, names, menu, signals, v.info, v.legal)
    assert sorted(estimates.values()) == [-5, -1, 0, 1]
    assert step(d)[1] == [None]


@pytest.mark.parametrize(
    "change", ["peer", "secret", "duplicate", "double", "missing", "badweight", "strategy"]
)
def test_no_unauthorized_or_duplicate_terms(change):
    d = document()
    p = d["people"][0]
    if change == "peer":
        p["forecasts"][0]["peer"] = 0
    if change == "secret":
        p["utility"][0]["kind"] = "readyr2"
    if change == "duplicate":
        p["utility"].append(p["utility"][0])
    if change == "double":
        p["forecasts"][0]["changes"].append({"kind": "energy", "delta": 2})
    if change == "missing":
        p["forecasts"] = []
    if change == "badweight":
        p["utility"][0]["weight"] = True
    if change == "strategy":
        p["strategy"] = "omniscient"
    with pytest.raises(Problem):
        compile_world(d)
