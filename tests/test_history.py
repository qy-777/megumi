import asyncio
import json
import runpy

import pytest

from megumi import World
from megumi.kernel.sandbox import SandboxLimitError
from megumi.worldkit import (
    Problem,
    audit_events,
    branch_once,
    compile_world,
    validate_project,
    views_for,
)

probe = runpy.run_path("tests/history_probe.py")
document, person, rule, task, run = (probe[k] for k in ("document", "person", "rule", "task", "run"))


@pytest.fixture(autouse=True)
def sandbox(monkeypatch):
    monkeypatch.setenv("MEGUMI_SANDBOX_MODE", "1")


def test_private_result_history_and_branch():
    assert (
        asyncio.run(probe["verify"]())
        == "99e048eaff26be1cdf193aec131fc425 97673a83de3f146c7e559533cd261e6e 1d1e8a6598ecfc5474d406b10eb33dca"
    )


def test_authority_and_tampering():
    d = document()
    wire, _ = asyncio.run(run(d, 0))
    with pytest.raises(PermissionError):
        audit_events(d, wire)
    with pytest.raises(ValueError):
        asyncio.run(branch_once(d, wire, 1, "r0", ["a6"]))
    wire["initial"]["env1"] = 1
    with pytest.raises(ValueError):
        asyncio.run(views_for(d, wire, "r1"))
    with pytest.raises(ValueError):
        audit_events(d, wire, authorized=True)


def test_reveal_is_metadata_and_project_is_portable():
    d = document()
    files = {
        "manifest.json": json.dumps({"format": "megumi-worldkit/1", "modules": ["parts/body.json"]}),
        "parts/body.json": json.dumps(d),
    }
    assert validate_project(files) == {"ok": True, "errors": []}
    w, *_ = compile_world(d)
    del d["reveal"]
    assert w.config_hash == compile_world(d)[0].config_hash


@pytest.mark.parametrize(
    "case", ["gate", "foreign", "window", "source", "chance", "unknown", "scope", "load"]
)
def test_reject_invalid(case):
    d = document()
    history = d["people"][1]["rules"][0]["history"][0]
    if case == "gate":
        d["actions"][1]["checks"] = [{"kind": "ack", "ref": 8, "value": 1}]
    elif case == "foreign":
        d["people"][1]["rules"][0]["checks"] = [{"kind": "ack", "ref": 8, "value": 1}]
    elif case == "window":
        history["within"] = 1
    elif case == "source":
        history["source"] = 1
    elif case == "chance":
        d["environment"][0]["chance"] = True
    elif case == "unknown":
        d["actions"][0]["hiddenEnv"] = 2
    elif case == "scope":
        d["reveal"]["messages"][0]["from"] = True
    else:
        d["rounds"] = 210
        d["people"][1]["rules"] *= 120
    with pytest.raises(Problem):
        compile_world(d)


def test_multi_delivery_and_loss():
    d = document()
    d["rounds"] = 1
    d["slots"] = 2
    d["actions"][2].update(trace=True)
    d["channels"] = [{"source": 0, "target": 1, "shifts": [dict(**{"from": 8, "to": 10}, base=100)]}]
    for detection in (100, 0):
        d["detection"] = detection
        wire, _ = asyncio.run(run(d, 0))
        events = [e for e in audit_events(d, wire, authorized=True) if e["sender"] == "r0"]
        assert len({e["event"] for e in events}) == 2
        assert {e["action"] for e in events} == {8, 10}
        for e in events:
            x = next(r for r in e["deliveries"] if r["receiver"] == "r1")
            if detection:
                assert x["received"]["action"] == 10
            else:
                assert x["status"] == "absent" and x["received"] is None


def large(n):
    ids = list(range(n))
    if n == 6:
        actions = [
            dict(
                task(i, 0, 1),
                owners=[],
                targets=[],
                directed=False,
                kind="ask",
                price=1,
                reward=1,
                trace=True,
            )
            for i in range(3)
        ]
        actions += [dict(task(3, 0, 1), owners=[], targets=[])]
        actions += [
            dict(task(i, 0, 1), owners=[], targets=[], public=True, directed=False) for i in (4, 5)
        ]
    else:
        actions = [
            dict(
                task(i, i % n, 0),
                public=True,
                owners=[] if i < 4 else [i % n],
                targets=[],
                directed=i < 4,
            )
            for i in range(49)
        ]
    people = [
        dict(person(i), rules=[rule(4 if n == 6 else 7 + i, when="always") for _ in range(35)])
        for i in ids
    ]
    return {
        "rounds": 21 if n == 6 else 12,
        "travel": 1,
        "places": [{"id": i} for i in range(3)],
        "people": people,
        "actions": actions,
        "cycle": {"phases": [{"active": ids}] * 3, "refill": True},
    }


@pytest.mark.parametrize("n", [6, 7])
def test_work_bound(n):
    d = large(n)
    w, _names, menu, _ = compile_world(d)
    assert len(w.rules.edges) == n * (n - 1)
    if n == 6:
        assert min(map(len, menu.values())) == 55
    else:
        assert w.rules.signal_count == 73
    wire, _ = asyncio.run(run(d, 2))
    assert len(w.replay(wire)) == d["rounds"]
    if n == 6:
        d["slots"] = 8
        d["rounds"] = 240
        for p in d["people"]:
            p["rules"] = []
    else:
        d["actions"].append(dict(task(49, 0, 1), public=True, owners=[], targets=[]))
    with pytest.raises(SandboxLimitError):
        compile_world(d)


def test_generated_data_does_not_relax_yaml():
    with pytest.raises(ValueError, match="64000"):
        World.from_yaml(" " * 64001)
    with pytest.raises(ValueError, match="256 KiB"):
        World._from_generated({"name": "x" * 262145})
    with pytest.raises(ValueError):
        World._from_generated({"hooks": "hidden.py"})


def test_delayed_refusal_replans_and_contact_never_counts():
    d = document()
    ask = dict(task(20, 0, 1), kind="ask", directed=False, trace=True, price=1, reward=1, once=True)
    d["actions"].append(ask)
    delayed = {"kind": "no", "action": 20, "source": 1, "minAge": 2, "within": 3}
    d["people"][0]["rules"] = [rule(20, kind="ask"), rule(10, 9, history=[delayed])]
    d["people"][1]["rules"] = [rule(20, kind="no")]
    d["people"][2]["rules"] = [rule(12, history=[dict(delayed, scope="seen")])]
    wire, _ = asyncio.run(run(d, 1))
    rows = audit_events(d, wire, authorized=True)
    assert rows[4]["kind"] == "no" and rows[9]["action"] == 10
    assert all(r["kind"] == "idle" for r in rows if r["sender"] == "r2")
    d["people"][2]["rules"][0]["history"][0].update(max=0)
    wire, _ = asyncio.run(run(d, 1))
    assert audit_events(d, wire, authorized=True)[11]["action"] == 12


def test_active_seats_and_last_step():
    d = document()
    d["cycle"] = {"phases": [{"active": [0, 2]}, {"active": [1, 2]}]}
    wire, _ = asyncio.run(run(d, 1))
    views = asyncio.run(views_for(d, wire, "r1"))
    assert not views[0].active and views[1].active
    with pytest.raises(Problem):
        asyncio.run(branch_once(d, wire, 1, "r1", ["idle"]))
    out = asyncio.run(branch_once(d, wire, 4, "r2", ["idle"]))
    assert out["actions"][:-1] == wire["actions"][:-1]
