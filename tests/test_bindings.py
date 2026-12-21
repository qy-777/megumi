import asyncio
import json
import runpy
from pathlib import Path

import pytest
from megumi import HostSession
from megumi.worldkit import Problem, compile_world, validate


@pytest.fixture
def doc():
    return json.loads(Path("examples/organization/audience.json").read_bytes())


def host(d):
    return HostSession(compile_world(d)[0], seed=17)


def test_audience():
    assert asyncio.run(runpy.run_path("tests/binding_probe.py")["verify"]()) == (
        "e4e7016d229122e6ee09a3afe15f4c0d"
    )


def test_hidden_binding_cannot_change_other_view(doc):
    first = host(doc)
    doc["organization"]["bindings"][0]["active"] = True
    second = host(doc)
    assert first.observe("r9") == second.observe("r9")
    assert first.observe("r7")["plans"] != second.observe("r7")["plans"]


@pytest.mark.parametrize("rule", [
    {"action": 5, "require": [1]}, {"action": 1, "grant": [1]},
    {"action": 0, "grant": [1], "revoke": [1]}, {"action": 0, "grant": [True]},
    {"action": 0, "grant": [2]}, {"action": 0, "requires": [1]},
])
def test_invalid_rules(doc, rule):
    doc["organization"]["rules"].append(rule)
    with pytest.raises(Problem):
        validate(doc)


def test_no_simultaneous_writers(doc):
    doc["slots"] = 2
    with pytest.raises(Problem, match="one slot"):
        compile_world(doc)


def test_consent_without_cosigner(doc):
    game = host(doc)
    for t, (a, b) in enumerate([("a3", "idle"), ("idle", "a4"), ("idle", "idle")]):
        game.advance(step=t, plans={"r4": [a], "r7": [b], "r9": ["idle"]})
        assert "a5" not in game.observe("r4")["legal"]


def test_join_merge_split_leave(doc):
    # Two seats initially outside A and B. A single registrar writes the roster.
    org = doc["organization"]
    org["bindings"] = [
        dict(id=i, person=person, writer=4, active=False)
        for i, person in enumerate((7, 9, 9))
    ]
    org["rules"] = [
        dict(action=0, forbid=[0, 1], grant=[0, 1]),  # 7 joins A, 9 joins B
        dict(action=1, require=[0, 1], grant=[2], revoke=[1]),  # B into A
        dict(action=2, require=[2], grant=[1], revoke=[2]),  # split
        dict(action=3, require=[0, 1], revoke=[0, 1]),  # both leave
    ]
    doc["actions"] = [dict(doc["actions"][0], id=i, directed=False, targets=[])
                      for i in range(4)]
    game = host(doc)
    for t, expected in enumerate([(1, 1, 0), (1, 0, 1), (1, 1, 0), (0, 0, 0)]):
        game.advance(step=t, plans={"r4": [f"a{3+t}"], "r7": ["idle"], "r9": ["idle"]})
        visible = game.observe("r4")["info"]["visible"]
        assert tuple(visible[f"binding{i}"] for i in range(3)) == expected


def test_project(doc):
    from megumi.worldkit import authoring_spec, validate_project
    files = runpy.run_path("tests/project_probe.py")["files"]
    assert authoring_spec()["capabilities"]["organization"]
    result = validate_project(files({"parts/world.json": doc}))
    assert result["ok"], result
