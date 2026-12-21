"""Adversarial checks against installed wheels. No imports of local SDK sources."""

import asyncio
import json
import runpy
import subprocess
import sys
from dataclasses import replace
from pathlib import Path

import megumi_dynamic as dynamic
import pytest
from megumi_dynamic import Job, run

from megumi import World, history_fingerprint

trial = runpy.run_path(str(Path(__file__).with_name("trial.py")))


def idle(view):
    return "idle"


def send(view):
    return "send" if "send" in view["actions"] else "idle"


def simple():
    return Job("test", trial["make_world"](False), 0, dict.fromkeys("abc", idle))


def test_private_dictionary_order():
    def first(v):
        assert next(iter(v)) == "player"
        if v["past"]:
            assert list(v["past"][0]) == ["step", "seat", "actions", "action"]
        return next(iter(v["private"]))

    j = simple()
    job = replace(
        j, policies={**j.policies, "a": first}, private={"a": {"send": 1, "idle": 2}}
    )
    actual = run([job])
    assert actual[0]["trace"][0]["submitted"] == "idle"
    assert trial["direct"]([job]) == actual


def test_roles_follow_world_instead_of_callback_order():
    job = replace(simple(), policies=dict.fromkeys("cba", idle))
    actual = run([job])
    assert [x["view"]["player"] for x in actual[0]["trace"]] == list("abc") * 5
    assert trial["direct"]([job]) == actual


def test_launch_and_order():
    jobs = trial["jobs"](4)
    jobs.extend(
        [replace(jobs[0], name="new", seed=2**64 - 1), replace(jobs[0], name="same")]
    )
    direct = trial["direct"](jobs)
    rows = run(jobs)
    assert rows == direct == list(reversed(run(reversed(jobs))))
    assert rows == run(jobs[:3]) + run(jobs[3:])
    assert rows[0]["trace"] == rows[-1]["trace"]
    assert rows[0]["trace"] is not rows[-1]["trace"]
    trial["audit"](jobs, rows, direct)


def test_projection_and_plan_detachment():
    j = simple()
    token = "other-role-secret"

    def change(v):
        assert set(v) == {
            "player",
            "step",
            "actions",
            "plans",
            "seat",
            "private",
            "past",
            "info",
        }
        assert token not in json.dumps(v)
        assert v["private"] == {"key": [1]}
        assert v["seat"]["visible"] == {}
        for earlier in v["past"]:
            assert earlier["seat"]["actor"] == 1
            assert earlier["actions"][0] == "idle"
        v["past"].clear()
        v["seat"]["budget"][0] = -1
        v["plans"]["idle"].append("send")
        v["private"]["key"].clear()
        v["actions"].clear()
        return "idle"

    data = {"a": token, "b": {"key": [1]}}
    j = replace(j, private=data, policies={**j.policies, "b": change})
    saved = run([j])
    assert saved == run([replace(j, policies=simple().policies)])
    assert data["b"]["key"] == [1]


def test_different_hidden_initial_conditions_same_observation():
    # a sees grade. b never sees grade or a's private draw, even via its info digest.
    jobs = [replace(simple(), name=str(i), seed=i, private={"a": i}) for i in range(10)]
    rows = run(jobs)
    assert len({r["replay"]["initial"]["grade"] for r in rows}) == 2
    assert (
        len(
            {
                trial["digest"]([d for d in r["trace"] if d["view"]["player"] == "b"])
                for r in rows
            }
        )
        == 1
    )


def test_phases_feedback_and_no_double_spending():
    first, second = trial["jobs"](1)
    rows = run([first, second])
    assert [[d["view"]["player"] for d in row["trace"]] for row in rows] == [
        list("abc") * 5,
        list("abc") * 3,
    ]
    assert {
        d["view"]["step"] for d in rows[1]["trace"] if d["view"]["player"] == "a"
    } == {0, 2, 4}
    a, b, c = [
        [d["view"] for d in rows[0]["trace"] if d["view"]["player"] == p] for p in "abc"
    ]
    assert a[1]["seat"]["budget"] == [2] and a[1]["seat"]["visible"]["fog"] == 1
    assert a[3]["actions"] == ["idle"] and a[3]["seat"]["visible"]["fog"] == 0
    assert b[0]["actions"] == ["idle"] and "answer" in b[2]["actions"]
    assert c[1]["seat"]["events"] and not b[1]["seat"]["events"]
    assert a[-1]["past"][0]["action"] == '["send","send"]'


@pytest.mark.parametrize("seed", [-1, True, 2**64, 0.1])
def test_seed(seed):
    with pytest.raises(ValueError):
        run([replace(simple(), seed=seed)])


@pytest.mark.parametrize(
    "edit",
    [
        {"policies": {"a": idle}},
        {"private": {"unknown": "value"}},
        {"private": {"a": {1: 0}}},
        {"private": {"a": float("nan")}},
        {"policies": dict.fromkeys("abc", lambda v: "illegal")},
        {"policies": dict.fromkeys("abc", lambda v: v["plans"]["idle"])},
    ],
)
def test_decline(edit):
    with pytest.raises(ValueError):
        run([replace(simple(), **edit)])


def test_reject_outside_host():
    j = simple()
    spec = json.loads(j.yaml_text)
    spec["runtime"]["compact_plans"] = True
    with pytest.raises(ValueError, match="explicit plans"):
        run([replace(j, yaml_text=json.dumps(spec))])
    with pytest.raises(ValueError, match="duplicate"):
        run([j, j])
    with pytest.raises(ValueError, match="worker"):
        run([j], workers=False)

    async def nested():
        with pytest.raises(RuntimeError, match="running event loop"):
            run([j])

    asyncio.run(nested())


def test_resume(tmp_path, monkeypatch):
    j = simple()
    options = {"checkpoint": tmp_path, "revision": "study1"}
    with pytest.raises(ValueError, match="revision"):
        run([j], checkpoint=tmp_path)
    ref = run([j], **options)
    with monkeypatch.context() as patch:
        patch.setattr(
            dynamic, "HostSession", lambda *_: pytest.fail("reran saved path")
        )
        assert run([j], **options) == ref
    variants = [
        replace(j, seed=21),
        replace(j, private={"a": "updated"}),
        replace(j, yaml_text=trial["make_world"](True)),
        replace(j, policies={**j.policies, "a": send}),
    ]
    for other in variants:
        row = run([other], **options)
        assert row != ref
        assert row == run([other])
    assert run([j], checkpoint=tmp_path, revision="study2") == ref
    old = dynamic.version
    monkeypatch.setattr(
        dynamic,
        "version",
        lambda pkg: "changed" if pkg == "megumi-engine" else old(pkg),
    )
    assert run([j], **options) == ref
    assert len(list(tmp_path.glob("*.json"))) == 7


def test_recheck_callback(tmp_path, monkeypatch):
    j = simple()
    opts = {"checkpoint": tmp_path, "revision": "study1"}
    ref = run([j], **opts)
    # Same function object, same pickle name and module, different behavior.
    monkeypatch.setattr(idle, "__code__", send.__code__)
    changed = run([j], **opts)
    assert changed != ref and changed == run([j])
    assert len(list(tmp_path.glob("*.json"))) == 1
    assert (
        history_fingerprint(World.from_yaml(j.yaml_text).replay(changed[0]["replay"]))
        == changed[0]["fingerprint"]
    )


def test_corrupt_refused(tmp_path):
    j = simple()
    opts = {"checkpoint": tmp_path, "revision": "study1"}
    run([j], **opts)
    (path,) = tmp_path.glob("*.json")
    data = json.loads(path.read_bytes())
    data["row"]["trace"][0]["view"]["private"] = "foreign"
    path.write_text(json.dumps(data))
    with pytest.raises(ValueError, match="corrupt"):
        run([j], **opts)


def test_replace_interrupted(tmp_path, monkeypatch):
    j = simple()
    opts = {"checkpoint": tmp_path, "revision": "study1"}

    def interrupted(*args):
        raise OSError("interrupted replace")

    with monkeypatch.context() as patch:
        patch.setattr(dynamic.os, "replace", interrupted)
        with pytest.raises(OSError, match="interrupted"):
            run([j], **opts)
    assert not list(tmp_path.iterdir())
    assert run([j], **opts) == run([j])


def test_spawn_and_recover(tmp_path):
    subprocess.run(
        [
            sys.executable,
            "-I",
            str(Path(__file__).with_name("recovery.py")),
            str(tmp_path),
        ],
        check=True,
        timeout=120,
    )


def test_single_information_set_deviation_replays_the_suffix():
    job = simple()
    baseline, = run([job])
    pivot = baseline["trace"][3]["view"]
    assert pivot["player"] == "a" and "send" in pivot["actions"]

    def deviate(view):
        return "send" if view["info"] == pivot["info"] else idle(view)

    branch = replace(job, name="branch", policies={**job.policies, "a": deviate})
    changed, = run([branch])
    assert changed == trial["direct"]([branch])[0]
    assert changed["trace"][:3] == baseline["trace"][:3]
    assert changed["trace"][3]["view"] == pivot
    assert changed["trace"][3]["submitted"] == "send"
    assert changed["trace"][6]["view"]["past"][-1]["action"] == "send"
    assert changed["trace"][6]["submitted"] == "idle"
    assert changed["fingerprint"] != baseline["fingerprint"]
