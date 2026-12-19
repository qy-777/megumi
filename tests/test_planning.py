import asyncio
import runpy

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from megumi.worldkit import (
    authoring_spec,
    compile_world,
    policies_for,
    streams_for,
    views_for,
)

probe = runpy.run_path("tests/planning_probe.py")
document, forecast = probe["document"], probe["forecast"]


def run(d):
    return asyncio.run(probe["play"](d))


def first(d):
    return run(d)[1][0]["planning"]["path"][0]


def test_response():
    assert authoring_spec()["capabilities"]["planning"]
    assert asyncio.run(probe["verify"]()) == "7ff436bc4cc0fbfdc6247c002110aa77"


@pytest.mark.parametrize("change", ["price", "close", "supply", "horizon", "phase", "deadline"])
def test_opportunity_lost(change):
    d = document()
    if change == "price":
        d["routes"][1]["cost"] = 3
    elif change == "close":
        d["routes"][1]["firstStep"] = 7
    elif change == "supply":
        d.update(
            stock=[{"id": 3, "type": "supply", "start": {"r1": 1}, "target": {}}], moveSpend={"s3": 1}
        )
    elif change == "horizon":
        d["people"][1]["horizon"] = 4
    elif change == "phase":
        d["cycle"]["phases"] = [
            {"active": [0, 1, 2]},
            {"active": [0, 2]},
            {"active": [0, 2]},
            {"active": [0, 2]},
        ]
    else:
        d["actions"][0]["deadline"] = 4
    assert first(d)["action"] == 9


def test_reorder_route_and_inactive_time():
    d = document()
    d["actions"][1]["cost"] = 3
    d["routes"].append({"id": 8, "source": 0, "target": 2, "cost": 1, "duration": 2})
    d["cycle"]["phases"][1] = {"active": [0, 2]}
    for _ in range(2):
        _wire, log = run(d)
        assert log[0]["intent"] == ["r1_path8"]
        assert 1 not in log and log[2]["intent"] == ["ask8_r1_r2"]
        d["actions"].reverse()
        d["routes"].reverse()
    d["routes"][2]["cost"] = 4
    assert first(d)["action"] == 1


def test_expiring_evidence_and_absent():
    d = document()
    d["actions"][1]["deadline"] = 2
    d["people"][1]["energy"] = 8
    d["actions"][2]["place"] = 0
    d["routes"].append({"id": 6, "source": 2, "target": 0, "cost": 1})
    d["rounds"] = 10
    h = d["people"][1]["forecasts"][2]["history"][0]
    h["within"] = 1
    wire, log = run(d)
    assert log[6]["intent"] == ["idle"] and "history" in log[6]["planning"]["limits"]
    h["within"] = 3
    assert run(d)[1][6]["intent"] == ["r1_path6"]
    d["channels"] = [{"source": 2, "target": 1, "detection": 0}]
    lost, log = run(d)
    assert lost["actions"][:18] == wire["actions"][:18]
    assert log[6]["intent"] == ["idle"]
    assert "attempts" in log[6]["planning"]["limits"]


def test_preparation_costs_once_and_window():
    d = document()
    d["people"][1]["horizon"] = 7
    d["actions"] = d["actions"][1:]
    d["people"][2]["rules"] = []
    d["people"][1]["forecasts"] = [forecast("task", 9, 0), forecast("task", 10, 9)]
    d["actions"][0].update(cost=1, once=False, gain=0)
    d["actions"][1].update(requires=9)
    d["rounds"] = 10
    _wire, log = run(d)
    assert [x["action"] for x in log[0]["planning"]["path"] if "action" in x] == [9, 1, 2, 10]
    assert [x["intent"] for x in log.values()].count(log[0]["intent"]) == 1
    d["people"][1]["energy"] = 3
    assert run(d)[1][0]["intent"] == ["idle"]
    d["cycle"]["refill"] = True
    assert run(d)[1][0]["intent"] == log[0]["intent"]


def test_competition_receipts_replan():
    d = runpy.run_path("tests/work_probe.py")["market"]()
    d["actions"].append(
        {
            "id": 30,
            "kind": "task",
            "owners": [1, 2],
            "targets": [],
            "cost": 1,
            "place": -1,
            "public": False,
            "near": False,
            "follow": False,
            "gain": 1,
            "checks": [{"kind": "since", "ref": -1, "value": 3}],
        }
    )
    d["actions"].append(
        dict(d["actions"][-1], id=31, gain=4, checks=[{"kind": "goods", "ref": 0, "value": 3}])
    )
    for i, p in enumerate(d["people"]):
        p.update(
            strategy="plan",
            horizon=3,
            utility=[{"kind": "score", "weight": 1}],
            forecasts=[forecast("offer" if not i else "take", 18, 10, attempts=1)],
        )
        if i:
            p["forecasts"].extend([forecast("task", 30, 1), forecast("task", 31, 4)])
    wire, _ = run(d)
    for i in [1, 2]:
        views = asyncio.run(views_for(d, wire, f"r{i}"))
        assert views[2].info.exchange_receipts
        won = views[2].info.exchange_receipts[0]["settled"]
        assert views[3].info.visible[f"scorer{i}"] == (4 if won else 1)
    assert (
        sum(asyncio.run(views_for(d, wire, f"r{i}"))[3].info.visible[f"s0r{i}"] for i in range(3)) == 3
    )


def test_recover_and_hidden_location():
    async def compare():
        d = document()
        w, n, m, g = compile_world(d)
        s = w.session(17, seats=policies_for(d, n, m, g), streams=streams_for(d, 0))
        async for _ in s.stream(auto=True, max_steps=5):
            pass
        s = w.restore(s.checkpoint(w.id, w.config_hash).model_dump(), seats=policies_for(d, n, m, g))
        async for _ in s.stream(auto=True):
            pass
        original, log = await probe["play"](d)
        assert w.export(s).to_dict() == original
        d["people"][2]["start"] = 1
        _, other = await probe["play"](d)
        assert other[0] == log[0]
        assert other[2]["intent"] == ["ask8_r1_r2"] and log[2]["intent"] == ["r1_path5"]
        assert other[4]["intent"] == ["r1_path5"] and other[4]["planning"]["path"][-1]["action"] == 10

    asyncio.run(compare())


@given(st.integers(1, 5), st.integers(1, 5))
@settings(max_examples=10, deadline=None, derandomize=True)
def test_minimum_cost_route(a, b):
    d = document()
    d["actions"][1]["cost"] = 3
    d["routes"][0]["cost"] = a
    d["routes"].append({"id": 9, "source": 0, "target": 2, "cost": b})
    first_choice = first(d)
    assert first_choice["action"] == (9 if min(a + 1, b) > 3 else 2 if b <= a + 1 else 1)


@pytest.mark.parametrize("bad", [0, 13, True, 1.5])
def test_horizon(bad):
    d = document()
    d["people"][1]["horizon"] = bad
    with pytest.raises(ValueError, match="engine steps"):
        compile_world(d)


def test_transition_cap_and_only_authorized_first_move():
    d = document()
    d.pop("cycle")
    d["rounds"] = 12
    d["people"][2]["rules"] = []
    p = d["people"][1]
    p.update(horizon=12, energy=30)
    d["actions"] = [dict(d["actions"][1], id=i, place=-1, cost=1) for i in range(10)]
    p["forecasts"] = [forecast("task", i, i + 2) for i in range(10)]
    wire, log = run(d)
    item = log[0]["planning"]
    assert item["expanded"] == 4096 and "transition_cap" in item["limits"]
    assert item["path"][0]["id"] in log[0]["legal"]
    assert wire["actions"][1][2] == log[0]["intent"]


def test_control_and_diagnostics_do_not_change_history():
    d = document()
    wire, _ = run(d)
    audit = runpy.run_path("tools/worldkit_audit.py")["audit"]
    for i in range(3):
        r = asyncio.run(
            audit(
                d, dict(role=f"r{i}", seeds=[0], branches=[dict(step=1, actions=wire["actions"][i][2])])
            )
        )
        assert r["runs"][0]["fingerprint"] == r["branches"][0]["fingerprint"] == wire["fingerprint"]
    d["people"][1].update(strategy="rules", rules=[])
    d["people"][1].pop("horizon")
    d["people"][1].pop("forecasts")
    w = compile_world(d)[0]
    w.replay(wire)
    assert asyncio.run(views_for(d, wire, "r1"))[-1].info.own_counts is None
