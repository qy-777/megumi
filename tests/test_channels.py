import asyncio
import json
import runpy

import pytest

from megumi import World
from megumi.worldkit import authoring_spec, streams_for, validate_project

probe = runpy.run_path("tests/channels_probe.py")
invitation, task, files = (probe[k] for k in ("invitation", "task", "files"))


def play(d):
    a, step, v, r, h = probe["play"](d)
    return a, lambda *args: asyncio.run(step(*args)), v, r, h


@pytest.fixture(autouse=True)
def sandbox(monkeypatch):
    monkeypatch.setenv("MEGUMI_SANDBOX_MODE", "1")


def test_both():
    assert (
        asyncio.run(probe["verify"]())
        == "f0f5c7c02fdb5793a00cd3ef1f968c38 69fb8cde9b14a2bd8f837ad696e4842f"
    )
    spec = authoring_spec()
    assert spec["capabilities"]["channels"]
    assert spec["references"]["shifts"]["to"] == "actions"
    assert streams_for(invitation(), 42)["channel"] == 42
    assert streams_for(probe["base"](), 42)["channel"] == 17


@pytest.mark.parametrize(
    "stage,trace", [("out", (0, 1, 1, 1)), ("base", (0, 0, 1, 1)), ("in", (0, 0, 0, 1))]
)
def test_layers_with_protected_request(stage, trace):
    d = invitation()
    ask = dict(task(14, "request"), kind="ask", price=1, reward=1, directed=False)
    d["actions"].append(ask)
    d["channels"][0]["shifts"] = [{"from": 10, "to": 11, stage: 100}]
    a, s, v, r, h = play(d)
    s((0, "task", 0))
    assert r(1)[0]["action"] == 11 and not r(2)
    assert a(1, "yes", 3) not in v(1).legal
    s((0, "ask", 3))
    assert a(1, "yes", 3) in v(1).legal
    s((1, "yes", 3))
    s()
    assert trace in h()[1][0].channel_trace.values()


@pytest.mark.parametrize("source,dest", [(4, 0), (0, 4)])
def test_raw_matrix_cannot_enter_or_leave_pair_block(source, dest):
    d = runpy.run_path("tests/pair_probe.py")["document"](3)
    d["signal_count"] = 5
    matrix = [[int(j == (dest if i == source else i)) for j in range(5)] for i in range(5)]
    d["edges"][0]["matrices"] = [matrix, None, None]
    with pytest.raises(ValueError, match="substitution"):
        World.from_yaml(json.dumps(d))


@pytest.mark.parametrize("field,contact", [("detection", False), ("disclosure", True)])
def test_no_content_no_gate_full_view_equality(field, contact):
    d = invitation()
    d["channels"] = [{"source": 1, "target": -1, field: 0}]

    def see(i):
        a, s, v, r, _h = play(d)
        s((0, "task", i))
        assert r(1) == ([{"turn": 0, "sender": "r1", "contact": True}] if contact else [])
        assert a(1, "task", 2) not in v(1).legal
        return v(1).model_dump(), v(2).model_dump()

    assert see(0) == see(1)


def test_trace_never_carries_message_and_public_preserves_target():
    d = invitation()
    for t in d["actions"][:2]:
        t["trace"] = True
    _a, s, _v, r, _h = play(d)
    s((0, "task", 0))
    assert r(2) == [{"turn": 0, "sender": "r1", "contact": True}]
    for t in d["actions"][:2]:
        t.update(public=True, trace=False, targets=[2, 3])
    _a, s, _v, r, _h = play(d)
    s((0, "task", 0))
    assert r(1)[0]["action"] == 11 and r(2)[0]["action"] == 10
    assert r(1)[0]["target"] == r(2)[0]["target"] == "r2"


@pytest.mark.parametrize(
    "change,field",
    [
        (lambda d: d["actions"][0].update(id=15), "shifts.0.from"),
        (lambda d: d["actions"][1].update(public=True), "shifts.0.to"),
        (lambda d: d["actions"][1].update(targets=[3]), "shifts.0.to"),
        (lambda d: d["actions"][1].update(sizes=[1]), "shifts.0.to"),
        (lambda d: d["channels"][0].update(source=-1, target=-1), "target"),
        (lambda d: d["channels"][0].update(disclosure=True), "disclosure"),
        (lambda d: d["channels"][0]["shifts"][0].update(base=101), "shifts.0.base"),
        (lambda d: d["people"][1].update(reception="faithful"), "shifts"),
        (lambda d: d["channels"].insert(0, {"source": 1, "target": -1, "detection": 90}), "target"),
    ],
)
def test_cross_module_error(change, field):
    d = invitation()
    change(d)
    e = validate_project(files(d))["errors"][0]
    assert e["file"] == "parts/edges.json" and e["field"].endswith("." + field), e


def test_no_shift_into_payment():
    d = probe["funding"]()
    d["actions"].append(task(10, "notice"))
    d["channels"] = invitation()["channels"]
    d["channels"][0]["shifts"][0]["to"] = 20
    assert validate_project(files(d))["errors"][0]["field"] == "channels.0.shifts.0.to"


@pytest.mark.parametrize("seats,places,actions", [(3, 9, 3), (3, 1, 20), (12, 1, 3), (10, 1, 3)])
def test_sparse_or_extended_workload(seats, places, actions):
    d = invitation()
    d["people"] = [dict(d["people"][0], id=i + 1) for i in range(seats)]
    d["places"] = [{"id": i} for i in range(places)]
    d["actions"] += [task(10 + i, str(i)) for i in range(3, actions)]
    _a, s, _v, r, h = play(d)
    s((0, "task", 0))
    assert r(1)[0]["action"] == 11 and not r(2)
    s()
    s()
    s()
    h()


def test_extended_rejects_real_fanout():
    d = invitation()
    d["people"] += [dict(d["people"][0], id=i + 4) for i in range(9)]
    d["actions"].append(dict(task(15, "large"), owners=[], targets=[]))
    assert "exceed 64" in validate_project(files(d))["errors"][0]["message"]
