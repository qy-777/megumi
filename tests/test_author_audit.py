"""Exercise the CLI implementation via installed SDK only."""

import asyncio
import json
import runpy

import pytest

from megumi.worldkit import compile_world, views_for

audit = runpy.run_path("tools/worldkit_audit.py")["audit"]
document = runpy.run_path("tests/history_probe.py")["document"]


def run(d, role="r0", **opts):
    return asyncio.run(audit(d, {"role": role, "seeds": [0]} | opts))


def test_delivery_evidence_and_independent_seats():
    d = document()
    spec = {
        "read": {"receiver": "r1", "receivedAction": 8},
        "contact": {"sender": "r0", "receiver": "r2", "status": "contact"},
    }
    for role in ("r1", "r0", "r2"):
        result = run(d, role, events=spec)
        row = result["runs"][0]
        assert row["fingerprint"] == "99e048eaff26be1cdf193aec131fc425"
        assert row["hits"]["contact"][0]["event"] == row["hits"]["read"][0]["event"]
        w = result["witnesses"]["0"]
        assert all("stages" not in x for e in w["events"] for x in e["deliveries"])
        projection = w["projections"][role]
        assert projection == [
            v.model_dump(mode="json", exclude_none=True)
            for v in asyncio.run(views_for(d, w["wire"], role))
        ]
        assert "env1" not in projection[0]["info"]["visible"]
        assert row["utility"][role] is None
        json.dumps(result, allow_nan=False)


def test_branch_evidence():
    d = document()
    r = run(
        d,
        strategies=["auto", "wait"],
        branches=[{"step": 1, "actions": ["idle"]}],
        outcomes={"r0": ["scorer0"]},
    )
    b = r["branches"][0]
    assert b["ok"] and b["changed"] and not b["outcomeChanged"]
    assert b["first"]["r1"]["actionAt"] == 3
    assert b["first"]["r1"]["observationsAfter"] == 1
    assert r["summary"]["sameOutcomeDifferentPaths"]
    assert (
        r["witnesses"][b["witness"]]["diagnostics"]["r1"][2]["passes"][0]["rules"][0]["failed"]
        == "history"
    )


def test_failures_and_nonzero_actor():
    d = document()
    d["cycle"] = {"phases": [{"active": [0, 2]}, {"active": [1, 2]}]}
    r = run(
        d,
        "r1",
        seeds={"start": 0, "stop": 2},
        strategies=["auto", "wait", {"name": "bad", "choices": [{"step": 2, "actions": ["a3"]}]}],
        branches=[{"step": 1, "actions": ["idle"]}],
    )
    assert r["summary"]["passed"] == 4 and r["summary"]["failed"] == 2
    assert all("inactive" in b["error"] for b in r["branches"])
    assert r["summary"]["byStrategy"]["wait"]["seats"]["r1"]["activeSteps"] == 4
    assert "illegal" in r["runs"][2]["error"]


def test_no_active_steps_and_non_contiguous_ids():
    d = runpy.run_path("tests/project_probe.py")["document"]()
    names = compile_world(d)[1]
    ids = [p["id"] for p in d["people"]]
    assert ids[0] != 0
    d["cycle"] = {"phases": [{"active": ids[1:]}]}
    r = run(d, names[0], detail="replay")
    stats = r["summary"]["byStrategy"]["auto"]["seats"][names[0]]
    assert stats["inactiveRuns"] == 1 and stats["noNonIdleRuns"] == 0 and not stats["choiceSteps"]
    assert set(r["witnesses"]["0"]) == {"actor", "names", "wire"}


def test_receipts_distinct_from_attempts():
    d = runpy.run_path("tests/work_probe.py")["market"]()
    _w, names, _m, _ = compile_world(d)
    for i, p in enumerate(d["people"]):
        p["rules"] = [
            {
                "kind": "take" if i else "offer",
                "action": 18,
                "when": "always",
                "source": -1,
                "event": -1,
                "value": 0,
                "priority": 1,
                "weight": 1,
                "place": -1,
                "peer": -1,
            }
        ]
    r = run(
        d,
        names[2],
        events={
            "tries": {"kind": "take"},
            **{n: {"receipt": "exchange", "owner": n, "settled": True} for n in names[1:]},
        },
    )
    hits = r["runs"][0]["hits"]
    assert len(hits["tries"]) == 2
    assert sum(len(hits[n]) for n in names[1:]) == 1


@pytest.mark.parametrize(
    "bad",
    [
        {"events": {"x": {"hidden": True}}},
        {"seeds": [True]},
        {"detail": "player"},
        {"seeds": [1, 1]},
        {"branches": [{"step": 0, "actions": ["idle"]}]},
    ],
)
def test_invalid_spec(bad):
    with pytest.raises(ValueError):
        run(document(), **bad)


def test_stable_project_cli(tmp_path, monkeypatch):
    monkeypatch.setenv("MEGUMI_SANDBOX_MODE", "1")
    main = runpy.run_path("tools/worldkit_audit.py")["main"]
    project, spec, out = (tmp_path / name for name in ("project", "spec", "out"))
    spec.write_text(json.dumps({"role": "r0", "seeds": [0]}))
    monkeypatch.setattr("sys.argv", ["audit", str(project), str(spec), "--out", str(out)])
    payload = {"type": "project", "world": document()}
    project.write_text(json.dumps(dict(payload, runtime="2.0.0rc23")))
    with pytest.raises(ValueError, match="expected 2.1.0 project"):
        main()
    project.write_text(json.dumps(dict(payload, runtime="2.1.0")))
    assert main() == 0
    assert json.loads((out / "summary.json").read_bytes())["sdk"] == "2.1.0"
