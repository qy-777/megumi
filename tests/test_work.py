import asyncio
import json
import runpy
from copy import deepcopy

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from megumi import HumanSeat, World
from megumi.worldkit import (
    Problem,
    arbitration_for,
    compile_world,
    plan_route,
    policies_for,
    validate_project,
)

p = runpy.run_path("tests/work_probe.py")
workspace = p["workspace"]
market = p["market"]
contest = p["contest"]


@pytest.fixture(autouse=True, scope="module")
def sandbox():
    with pytest.MonkeyPatch.context() as mp:
        mp.setenv("MEGUMI_SANDBOX_MODE", "1")
        yield


def test_work_vectors():
    assert (
        asyncio.run(p["verify"]())
        == "939e0ab54298b05410df879e1b41ad01 51d6048f075e0b8daddb7fb25960579e 9cf3d737fa44eae8b8d831845d7d0edc 27631bea7625c791343fdb6ba0c6322d 9880259a02ad3bb23db4d826be6eb88c"
    )


@pytest.mark.parametrize("twin", [False, True])
def test_key_renumber_order_priority(twin):
    d = market(twin)
    e = deepcopy(d)
    e["people"][1].update(id=15, name="renamed")
    e["people"].reverse()
    e["actions"].reverse()
    for x in e["actions"]:
        x["owners"] = [15 if i == 1 else i for i in reversed(x["owners"])]
    winners = set()
    for seed in range(6):
        winner = asyncio.run(contest(d, seed))[0]
        winners.add(winner)
        assert asyncio.run(contest(e, seed))[0] == winner
        tied = deepcopy(e)
        for x in tied["actions"]:
            x["offer"].update(arbitration="lottery", priorities={f"r{i}": 2 for i in x["owners"]})
        assert asyncio.run(contest(tied, seed))[0] == winner
    assert winners == {"unit1", "unit2"}
    for x in e["actions"]:
        x["offer"].update(priorities={f"r{i}": int(i == 2) for i in x["owners"]})
    assert asyncio.run(contest(e, 2))[0] == "unit2"


def test_no_unkeyed_implicit_priority():
    d = market()
    del d["people"][1]["key"]
    files = {
        "manifest.json": json.dumps(
            {"format": "megumi-worldkit/1", "modules": ["parts/base.json", "parts/buyers.json"]}
        ),
        "parts/buyers.json": json.dumps({"people": d.pop("people")}),
        "parts/base.json": json.dumps(d),
    }
    error = validate_project(files)["errors"][0]
    assert error["file"] == "parts/buyers.json" and error["field"] == "people.1.key"
    d = market()
    d["actions"][0]["offer"]["priorities"] = {"r15": 1}
    with pytest.raises(Problem, match="eligible buyer"):
        arbitration_for(d, 1, 2)


def test_private_derived_source_required():
    with pytest.raises(ValueError, match="projected sources"):
        World.from_yaml(
            json.dumps(
                {
                    "rounds": 1,
                    "actors": {"a": {"budget": 1, "actions": ["go"]}},
                    "actions": [{"id": "go", "cost": [1, 0]}],
                    "runtime": {
                        "initial_state": {"secret": 3},
                        "visible_fields": {"a": []},
                        "visible_equal": {"a": {"flag": ["secret", 3]}},
                    },
                }
            )
        )


def test_projected_threshold_direct_and_readers():
    d = workspace()
    d["meters"] = [{"id": i, "start": 0} for i in range(11)]
    d["actions"][0]["place"] = 1
    d["actions"][8]["condition"] = {"kind": "at", "ref": 1, "value": 1}
    w, n, m, _ = compile_world(d)
    s = w.session(17, seats={k: HumanSeat() for k in n})
    assert len(w.rules.runtime.initial_state) <= 128 and w.rules.runtime.visible_equal
    for step in range(2):
        v = w.observe(s, "r0")
        assert v.info.visible["atr0_1"] == step
        assert any(m["r0"].get(k, {}).get("index") == 8 for k in v.legal) == bool(step)
        assert any(x.startswith("ask0_r1_") for x in w.observe(s, "r1").legal) == bool(step)
        if not step:
            moves = {
                k: [next(a for a, z in m[k].items() if z["kind"] == "move" and z["index"] == 1)]
                for k in n
            }
            asyncio.run(p["submit"](s, n, moves))
    d["meters"] = [{"id": i, "start": 0} for i in range(16)]
    full, n, _, _ = compile_world(d)
    assert len(full.rules.runtime.initial_state) > 128
    game = full.session(17, seats={k: HumanSeat() for k in n})
    for _ in range(16):
        asyncio.run(p["submit"](game, n, {}))
    assert len(full.replay(full.export(game).to_dict())) == 16


def test_window_overlap_and_origin():
    d = workspace(1)
    d["routes"].append(dict(d["routes"][0], id=100, firstStep=12, lastStep=14))
    with pytest.raises(Problem, match="overlaps"):
        compile_world(d)
    d["routes"][-1]["firstStep"] = 13
    compile_world(d)
    d["routes"][-1]["firstStep"] = False
    with pytest.raises(Problem, match="one-based"):
        compile_world(d)


def test_route_prefix_information_boundary():
    d = workspace(2)
    w, n, m, signals = compile_world(d)
    people = {k: HumanSeat() for k in n}
    s = w.session(17, seats=people)
    for _ in range(12):
        asyncio.run(p["submit"](s, n, {}))
    s = w.restore(s.checkpoint(w.id, w.config_hash).model_dump(), seats=people)
    v = w.observe(s, "r0")
    assert plan_route(d, n, m, v, 1, last_step=15) is None
    result = plan_route(d, n, m, v, 1, first_step=16, last_step=16)
    assert result == {
        "arrival": 16,
        "present": 16,
        "moves": [{"step": 13, "route": 2}, {"step": 14, "route": 3}],
    }
    ai = w.restore(s.checkpoint(w.id, w.config_hash).model_dump(), seats=policies_for(d, n, m, signals))
    assert w.observe(ai, "r0") == v
    e = deepcopy(d)
    e["people"][1]["chance"] = 100
    assert plan_route(e, n, m, v, 1) == result
    for row in result["moves"]:
        asyncio.run(p["submit"](s, n, {"r0": [f"r0_path{row['route']}"]}))
    with pytest.raises(Problem, match="transit"):
        plan_route(d, n, m, w.observe(s, "r0"), 1)


@settings(max_examples=18, deadline=None, derandomize=True)
@given(st.integers(1, 3), st.integers(1, 3), st.integers(1, 4), st.booleans())
def test_against_actual_small_graph(first, duration, energy, refill):
    d = workspace(1)
    d.update(
        rounds=6,
        people=d["people"][:2],
        meters=[],
        actions=[dict(p["action"](11), targets=[1])],
        channels=[],
        cycle={"phases": [{"active": [0, 1]}, {"active": [1]}], "refill": refill},
        routes=[
            {"id": 0, "source": 0, "target": 2, "firstStep": first, "duration": duration, "cost": 1},
            {"id": 1, "source": 2, "target": 1, "cost": 1},
        ],
    )
    d["people"][0]["energy"] = energy
    w, n, m, _ = compile_world(d)
    s = w.session(17, seats={k: HumanSeat() for k in n})
    path = plan_route(d, n, m, w.observe(s, "r0"), 1, last_step=6)
    # In this directed line with no closing edges, earliest legal departure
    # on each leg is an independent witness from the actual SDK.
    actual = None
    for t in range(1, 7):
        v = w.observe(s, "r0")
        if v.info.visible["locr0"] == 1:
            actual = t
            break
        move = next((k for k in v.legal if k.startswith("r0_path")), None)
        asyncio.run(p["submit"](s, n, {"r0": [move]} if move and v.active else {}))
    assert (path and path["arrival"]) == actual


def test_state_payload_limits_do_not_change_other_replay_parameters():
    from megumi import ReplayBundle
    from megumi.schemas.wire import replay_wire

    for sampled in (False, True):
        wire = asyncio.run(p["verify_payload"](sampled))
        replay_wire.validate_python(wire)
        oversized = {f"field{i:022}": 1.0 for i in range(250)}
        bad = dict(wire, initial=oversized)
        with pytest.raises(ValueError, match="initial payload"):
            replay_wire.validate_python(bad)
        with pytest.raises(ValueError, match="initial payload"):
            ReplayBundle.from_dict(bad)
    wire = asyncio.run(p["verify_payload"](False))
    w = World.from_yaml(json.dumps(p["payload"]()))
    for key, value in [
        ("settings", {"x": 0}),
        ("overrides", {f"z{i}": 1 for i in range(129)}),
        ("unknown", 0),
        ("initial", {**wire["initial"], "unlisted": 0}),
        ("overrides", {"fake": 0}),
    ]:
        with pytest.raises(ValueError):
            w.replay(dict(wire, **{key: value}))
    d = p["payload"]()
    d["rounds"] = 500
    with pytest.raises(ValueError, match="field-steps"):
        World.from_yaml(json.dumps(d))


def test_large_factor_reserves_largest_possible_value():
    # Short defaults fit. Reserving the longest alternative for every
    # independently writable field must prevent an unexportable draw.
    d = p["payload"]()
    rt = d["runtime"]
    rt["initial_state"].update({f"k{i}": 0 for i in range(160)})
    World.from_yaml(json.dumps(d))
    rt["initial_distribution"] = {
        "sample": {
            "rows": {
                "*": {
                    "x": {"weight": 1, "state": {k: 1.7976931348623157e308 for k in rt["initial_state"]}}
                }
            }
        }
    }
    with pytest.raises(ValueError, match="initial payload"):
        World.from_yaml(json.dumps(d))
