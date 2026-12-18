import asyncio
import json
import runpy

import pytest

from megumi import HumanSeat
from megumi.worldkit import (
    ProjectProblem,
    assemble_project,
    authoring_spec,
    compile_world,
    policies_for,
    validate_project,
)

probe = runpy.run_path("tests/project_probe.py")
parts = probe["parts"]
files = probe["files"]


@pytest.fixture(autouse=True)
def sandbox(monkeypatch):
    monkeypatch.setenv("MEGUMI_SANDBOX_MODE", "1")


def error(source):
    result = validate_project(source)
    assert not result["ok"] and len(result["errors"]) == 1
    return result["errors"][0]


def test_shared_vector():
    assert asyncio.run(probe["verify"]()) == "7aa58929d5cae68684f17ca78397dafb"
    s = authoring_spec()
    s["append"].clear()
    assert "people" in authoring_spec()["append"]


@pytest.mark.parametrize(
    "name",
    [
        "../base.json",
        "parts/../bad.json",
        "parts/NUL.json",
        "parts/base.py",
        "parts/a\\b.json",
        "C:/x.json",
        "/parts/base.json",
        "parts/%2e.json",
        "parts//x.json",
        "parts/BASE.json",
        "parts/a.json/extra.json",
        "https://a/part.json",
    ],
)
def test_paths(name):
    f = files()
    m = json.loads(f["manifest.json"])
    m["modules"].append(name)
    f["manifest.json"] = json.dumps(m)
    f[name] = "{}"
    assert error(f)["file"] == "manifest.json"


@pytest.mark.parametrize(
    "bad",
    [
        '{"a":1,"a":2}',
        '{"people":[{"id":4,"id":6}]}',
        '{"hooks":"foo.py"}',
        '{"rounds":NaN}',
        '{"rounds":1e400}',
        '{"$ref":"x"}',
        '{"constructor":{}}',
        '{"prototype":{}}',
        '{"modules":[]}',
        "[]",
        '{"extra":"' + ("[" * 35) + '"}',
    ],
)
def test_invalid_json_and_fields(bad):
    f = files()
    f["parts/bad.json"] = bad
    m = json.loads(f["manifest.json"])
    m["modules"].append("parts/bad.json")
    f["manifest.json"] = json.dumps(m)
    assert error(f)["file"] == "parts/bad.json"


def test_limits_conflicts_and_missing():
    f = files()
    f["parts/worker.json"] = "[" * 40 + "0" + "]" * 40
    assert "nesting" in error(f)["message"]
    f = files()
    f["parts/end.json"] = "x" * (2**22 + 1)
    assert "bounded" in error(f)["message"]
    f = files()
    del f["parts/end.json"]
    assert "missing" in error(f)["message"]
    f = files()
    f["other.json"] = "{}"
    assert "unlisted" in error(f)["message"]
    modules = parts()
    modules["parts/end.json"]["rounds"] = 4
    assert "parts/base.json" in error(files(modules))["message"]
    modules = parts()
    modules["parts/end.json"]["actions"][0]["id"] = 20
    e = error(files(modules))
    assert (e["file"], e["field"]) == ("parts/end.json", "actions.0.id")


def test_rename_and_dangling():
    data = parts()
    data["parts/end.json"]["actions"][0]["name"] = "changed"
    d, _ = assemble_project(files(data))
    assert compile_world(d)[0].config_hash == compile_world(probe["document"]())[0].config_hash
    del data["parts/end.json"]
    e = error(files(data))
    assert (e["file"], e["field"]) == ("parts/worker.json", "people.0.rules.4.action")
    with pytest.raises(ProjectProblem):
        assemble_project(files(data))


@pytest.mark.parametrize(
    "key,value",
    [
        ("duration", True),
        ("duration", 0),
        ("travelers", []),
        ("travelers", [123]),
        ("cost", -1),
        ("source", 70),
        ("destination", 10),
        ("target", 3),
    ],
)
def test_route_source(key, value):
    data = parts()
    data["parts/network.json"]["routes"][1][key] = value
    e = error(files(data))
    assert e["file"] == "parts/network.json" and e["field"].startswith("routes.1.")


def test_no_shortcut_or_unjustified_arrival():
    d = probe["document"]()
    d["slots"] = 2
    d["rounds"] = 2
    w, n, menu, signals = compile_world(d)
    s = w.session(17, seats=policies_for(d, n, menu, signals, diagnostics=True))
    v = w.observe(s, "r4")
    assert not any(a["kind"] == "move" and key in v.legal for key, a in menu["r4"].items())
    # Original Space requires a decision step at arrival for a duration > 1.
    assert "r4_path3" not in v.legal


def test_hidden_change_and_weighted_diagnostic():
    d = probe["document"]()

    def run():
        w, n, menu, signals = compile_world(d)
        p = policies_for(d, n, menu, signals, diagnostics=True)
        s = w.session(17, seats=p)
        list(s.events())
        return p["r4"].diagnostics[0]

    d["people"][1]["rules"][2]["priority"] = 6
    record = run()
    d["people"][0]["chance"] = 100
    assert record == run()
    assert {r["status"] for r in record["passes"][0]["rules"]} >= {"weighted_out", "selected"}


def test_private_response_window_expires():
    d = runpy.run_path("tests/worldkit_probe.py")["document"]()
    w, n, menu, signals = compile_world(d)
    seats = policies_for(d, n, menu, signals)
    seats["r7"] = HumanSeat()
    s = w.session(17, seats=seats)
    actor = n.index("r7")
    list(s.events(actions={actor: ["idle"]}))
    assert "yes8_r7_r4" in w.observe(s, "r7").legal
    list(s.events(actions={actor: ["idle"]}))
    assert "yes8_r7_r4" not in w.observe(s, "r7").legal


def test_concurrent_exchange_only_one_winner():
    d = probe["document"]()
    d["people"] = [
        {"id": i, "energy": 3, "chance": 0, "goal": 0, "start": 10, "strategy": "rules"}
        for i in range(3)
    ]
    del d["routes"]
    d["stock"] = [{"id": 0, "type": "goods", "start": {"r0": 1}, "target": {}}]
    d["actions"] = [
        {
            "id": 20,
            "kind": "deal",
            "owners": [1, 2],
            "targets": [],
            "public": False,
            "follow": False,
            "near": False,
            "place": -1,
            "cost": 1,
            "price": 1,
            "gain": 0,
            "once": True,
            "offer": {"seller": 0, "give": 0, "get": -1, "preferred": 2, "amount": 1, "price": 1},
        }
    ]
    w, n, menu, _ = compile_world(d)
    s = w.session(17, seats={k: HumanSeat() for k in n})

    def act(i, kind):
        return next(k for k, a in menu[n[i]].items() if a["kind"] == kind)

    list(s.events(actions={0: [act(0, "offer")], 1: ["idle"], 2: ["idle"]}))
    both = {i: [act(i, "take")] for i in (1, 2)}
    assert all(key[0] in w.observe(s, n[i]).legal for i, key in both.items())
    list(s.events(actions={0: ["idle"], **both}))
    assert [w.observe(s, k).info.visible["s0" + k] for k in n] == [0, 0, 1]
    assert [w.observe(s, k).info.exchange_receipts[0]["settled"] for k in n[1:]] == [False, True]


def test_objectless_rule_identifies_local_peer_field():
    data = parts()
    rule = data["parts/worker.json"]["people"][0]["rules"][2]
    rule["peer"] = 8
    e = error(files(data))
    assert (e["file"], e["field"]) == ("parts/worker.json", "people.0.rules.2.peer")
    assert "20" in e["message"] and "8" in e["message"]
    with pytest.raises(ProjectProblem) as exc:
        assemble_project(files(data))
    assert exc.value.field == e["field"]


def test_peer_wildcard_preserves_conditions_and_team_membership():
    data = parts()
    worker = data["parts/worker.json"]["people"][0]
    worker["team"] = "operators"
    rule = worker["rules"][2]
    rule.update(action=-1, peer=8)
    assert error(files(data))["field"] == "people.0.rules.2.peer"
    task = data["parts/end.json"]["actions"][0]
    task.update(owners=[], ownersTeam="operators", directed=True, targets=[8], near=True)
    # Currently unreachable from the opening place, but the binding exists.
    assert validate_project(files(data))["ok"]
    rule["action"] = 21
    assert validate_project(files(data))["ok"]
    rule.update(action=20, peer=-1, when="seen", source=8)
    assert validate_project(files(data))["ok"]


@pytest.mark.parametrize("kind", ["idle", "move", "offer", "cancel"])
def test_no_individual_peer(kind):
    d = parts()
    rule = d["parts/worker.json"]["people"][0]["rules"][2]
    rule.update(kind=kind, peer=8, action=-1, place=30)
    assert error(files(d))["field"] == "people.0.rules.2.peer"


def test_explicit_rule_peer_does_not_change_receipt_binding():
    d = runpy.run_path("tests/worldkit_probe.py")["document"]()
    assert validate_project(files({"parts/one.json": d}))["ok"]
    assert d["people"][1]["rules"][0]["peer"] == 4
