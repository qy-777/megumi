import asyncio
import json
import runpy

import pytest

from megumi import HumanSeat, World
from megumi.worldkit import (
    Problem,
    compile_world,
    forced_idle,
    plan_route,
    validate_project,
)

probe = runpy.run_path("tests/response_probe.py")
document = probe["document"]


@pytest.fixture(autouse=True)
def sandbox(monkeypatch):
    monkeypatch.setenv("MEGUMI_SANDBOX_MODE", "1")


def test_interaction():
    assert (
        asyncio.run(probe["verify"]())
        == "016f0251761b92cf5a0acb73556322cc dcd2aaa7d201520f01fa0df92efc03da"
    )


def game(d):
    w, n, m, _ = compile_world(d)
    s = w.session(17, seats={name: HumanSeat() for name in n})

    def view(i=0):
        return w.observe(s, n[i])

    def pick(i, tag, peer=None):
        return next(
            k
            for k in view(i).legal
            if k != "idle"
            and m[n[i]][k]["kind"] == tag
            and (peer is None or m[n[i]][k]["peer"] == n[peer])
        )

    def step(*actions):
        plans = {i: [actions[i]] if i < len(actions) else ["idle"] for i in range(len(n))}
        list(s.events(actions=plans))

    return view, pick, step, w, s


def task(**kw):
    return {
        "id": 20,
        "kind": "task",
        "owners": [0],
        "targets": [],
        "near": False,
        "public": True,
        "place": -1,
        "follow": False,
        "cost": 1,
        "gain": 1,
    } | kw


@pytest.mark.parametrize(
    "extra",
    [
        {"interrupt": True},
        {"deadline": 2},
        {"condition": {"kind": "inbox", "sender": 1, "ref": 21, "value": 1}},
    ],
)
def test_timed_and_inbox(extra):
    d = document()
    d["actions"] += [task(**extra), task(id=21, owners=[1])]
    v, key, submit, _, _ = game(d)
    submit("idle", key(1, "task"))
    assert not forced_idle(v())
    assert key(0, "task")
    assert forced_idle(v(1))
    assert forced_idle(v(2))


def test_different_private_results_do_not_switch_timing():
    views = []
    for chance in (0, 100):
        d = document()
        d["people"][1]["chance"] = chance
        d["actions"].append(task(interrupt=True, hiddenBy=1))
        v, key, submit, _, _ = game(d)
        submit()
        views.append(v())
        submit(key(0, "task"))
        assert v().info.visible["scorer0"] == chance / 100
    assert views[0] == views[1] and not forced_idle(views[0])


def test_compact_response_and_illegal_attempt():
    d = document()
    d["slots"] = 2
    v, key, step, _w, _s = game(d)
    move = key(0, "move")
    step(key(0, "ask", 1), "idle", key(2, "ask", 1))
    assert forced_idle(v()) and forced_idle(v(2)) and not forced_idle(v(1))
    assert v().space is not None and move not in v().legal
    assert key(1, "yes", 0) and key(1, "no", 2)
    with pytest.raises(ValueError):
        step(move)
    assert v().step == 1


def test_held_remote_request_has_late_window():
    d = document()
    d["people"][1]["start"] = 1
    d["actions"][0].update(near=False, hold=True, holdSteps=2)
    v, key, step, w, s = game(d)
    step(key(0, "ask", 1))
    step("idle", key(1, "hold", 0))
    step()
    assert not forced_idle(v(1))
    step("idle", key(1, "yes", 0))
    assert v().info.visible["scorer0"] == 1
    step()
    assert forced_idle(v(1))
    step()
    assert len(w.replay(w.export(s))) == 6


def test_follow_through_after_late_acceptance():
    d = document()
    d["actions"][0].update(hold=True, holdSteps=1, follow=True)
    v, key, step, _w, _s = game(d)
    step(key(0, "ask", 1))
    step("idle", key(1, "hold", 0))
    step("idle", key(1, "yes", 0))
    assert not forced_idle(v())
    step(key(0, "finish", 1))
    assert v().info.visible["scorer0"] == 1


def test_offer_and_previous_step_consent():
    d = runpy.run_path("tests/work_probe.py")["market"]()
    d.update(rounds=6, cycle=document()["cycle"])
    v, key, step, _w, _s = game(d)
    step(key(0, "offer"))
    assert not forced_idle(v(1)) and not forced_idle(v(2))
    step("idle", key(1, "take"), key(2, "take"))
    assert sorted(v(i).info.visible[f"s0r{i}"] for i in range(3)) == [0, 0, 3]


def test_commitment_rights_before_expiry():
    d = document()
    d["stock"] = [{"id": 0, "type": "goods", "start": {"r0": 2}, "target": {}}]
    d["actions"] += [
        task(
            kind="pledge",
            public=False,
            owners=[],
            gain=0,
            reward=0,
            pledge={
                "from": 0,
                "to": 1,
                "asset": 0,
                "amount": 1,
                "reply": 1,
                "wait": 1,
                "term": 2,
                "priority": 0,
                "claim": True,
            },
        )
    ]
    v, key, step, w, s = game(d)
    step("idle", key(1, "loan"))
    assert not forced_idle(v()) and not forced_idle(v(1))
    step(key(0, "agree"))
    step()
    assert not forced_idle(v()) and not forced_idle(v(1))
    step(key(0, "pay"))
    assert v(1).info.visible["s0r1"] == 1
    step()
    assert forced_idle(v(1))
    step()
    assert len(w.replay(w.export(s))) == 6


@pytest.mark.parametrize("last", [2, 3])
def test_planner_and_timed_departure(last):
    d = document()
    d["routes"] = [{"id": 1, "source": 0, "target": 1, "cost": 1, "firstStep": 2, "lastStep": last}]
    _w, n, m, _ = compile_world(d)
    v, _key, step, _, _ = game(d)
    path = plan_route(d, n, m, v(), 1)
    assert path["arrival"] == last + 1
    step()
    assert forced_idle(v()) == (last == 3)


def test_project_and_native_validation():
    d = document()
    files = {
        "manifest.json": json.dumps({"format": "megumi-worldkit/1", "modules": ["parts/x.json"]}),
        "parts/x.json": json.dumps(d),
    }
    assert validate_project(files)["ok"]
    for invalid in (0, 1, "yes", None):
        d["cycle"]["phases"][1]["replyOnly"] = invalid
        with pytest.raises(Problem):
            compile_world(d)
    d = document()
    d["cycle"]["phases"][1]["active"] = [0]
    with pytest.raises(Problem):
        compile_world(d)
    for action, expiry in (("idle", 0), ("bogus", 0), ("x", True), ("x", 5)):
        with pytest.raises(ValueError, match="defer|deferral"):
            World.from_yaml(
                json.dumps(
                    {
                        "rounds": 1,
                        "actors": {"a": {"budget": 1}},
                        "actions": [{"id": "x", "cost": [1, 0]}],
                        "runtime": {"phases": [{"id": "p", "active": ["a"], "defer": {action: expiry}}]},
                    }
                )
            )
