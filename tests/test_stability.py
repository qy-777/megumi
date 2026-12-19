"""CI checks over the installed wheel and the standalone author tool."""

import ast
import asyncio
import itertools
import json
import runpy
import sys
from pathlib import Path

import pytest
from hypothesis import given, settings, strategies as st

from megumi import PlanSpace
from megumi.worldkit import compile_world, views_for

audit = runpy.run_path("tools/worldkit_audit.py")["audit"]
document = runpy.run_path("tests/history_probe.py")["document"]


def run(d, role, seed=0, **options):
    return asyncio.run(audit(d, dict(role=role, seeds=[seed], **options)))


@pytest.mark.parametrize("detail", ["full", "replay"])
def test_rotation_recovered_and_failed_branch_has_no_witness(detail):
    d = document()
    p = d["people"][0]
    p.pop("strategy")
    p.update(mode="task", rules=[])
    d["actions"][0].pop("hiddenEnv")
    r = run(
        d,
        "r1",
        detail=detail,
        branches=[
            dict(step=1, actions=["idle"]),
            dict(step=2, actions=["nonexistent"]),
            dict(step=4, actions=["idle"]),
        ],
    )
    unchanged, failed, accepted = r["branches"]
    assert unchanged["ok"] and unchanged["fingerprint"] == r["runs"][0]["fingerprint"]
    assert not failed["ok"] and "witness" not in failed and accepted["ok"]
    assert set(r["witnesses"]) == {"0", "1", "2"}
    from megumi.worldkit import branch_once

    wire = r["witnesses"]["0"]["wire"]
    changed = asyncio.run(branch_once(d, wire, 1, "r2", ["idle"]))
    assert changed["actions"][2][2] == ["idle"]
    assert changed["actions"][3] == wire["actions"][3] == [1, 0, ["a4"]]
    for turn, actor, plan in wire["actions"]:
        same = asyncio.run(branch_once(d, wire, turn + 1, f"r{actor}", plan))
        assert same["fingerprint"] == wire["fingerprint"]
    w = compile_world(d)[0]
    for item in r["witnesses"].values():
        w.replay(item["wire"])


@settings(max_examples=48, deadline=None, derandomize=True)
@given(
    st.lists(st.integers(0, 4), min_size=2, max_size=4),
    st.integers(1, 5),
    st.integers(1, 4),
)
def test_compact_matches_enumeration(weights, slots, limit):
    costs = {str(i): (1, x) for i, x in enumerate(weights)}
    s = PlanSpace((slots, 4), costs, ["idle"], [("0", "1")], {"0": limit})
    space = PlanSpace.restore(json.loads(json.dumps(s.describe())))
    expected = {("idle",)}
    for size in range(1, slots + 1):
        for picks in itertools.combinations_with_replacement(costs, size):
            if (
                picks.count("0") <= limit
                and not {"0", "1"} <= set(picks)
                and sum(costs[a][1] for a in picks) <= 4
            ):
                expected.add(picks)
    assert space.count() == len(expected) and set(space) == expected
    for picks in expected:
        assert space[space.rank(picks)] == picks
        assert set(space.extend(picks)) == {
            a for a in costs if tuple(sorted((*picks, a))) in expected
        }


@settings(max_examples=5, deadline=None, derandomize=True)
@given(st.integers(0, 2**32 - 1), st.integers(13, 32), st.sampled_from(["r1", "r2"]))
def test_long_rotation_and_replay(seed, rounds, role):
    d = document()
    d["rounds"] = rounds
    a, b = [run(d, r, seed)["witnesses"]["0"] for r in ("r0", role)]
    assert a["wire"] == b["wire"]
    views = asyncio.run(views_for(d, b["wire"], role))
    assert len(views) == rounds + 1
    assert [v.model_dump(mode="json", exclude_none=True) for v in views] == b[
        "projections"
    ][role]
    with pytest.raises(ValueError):
        asyncio.run(views_for(d, b["wire"] | {"fingerprint": "0" * 32}, role))


@pytest.mark.parametrize("seed", [0, 7, 2**32 - 1])
def test_private_effect_changes_only_authorized_feedback(seed):
    d = document()

    def sample(chance):
        d["environment"][0]["chance"] = chance
        return run(d, "r2", seed)["witnesses"]["0"]["projections"]

    a, b = sample(0), sample(100)
    assert a["r0"][0] == b["r0"][0] and a["r0"][1] != b["r0"][1]
    for seat in ("r1", "r2"):
        assert a[seat][:2] == b[seat][:2]


@given(
    st.one_of(
        st.booleans(),
        st.floats(),
        st.integers(max_value=-1),
        st.integers(min_value=2**32),
    )
)
@settings(max_examples=12, deadline=None, derandomize=True)
def test_invalid_seed(seed):
    with pytest.raises(ValueError, match="seed"):
        run(document(), "r2", seed)


def test_standalone_public_imports():
    tree = ast.parse(Path("tools/worldkit_audit.py").read_bytes())
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom):
            assert not node.level and all(
                not n.name.startswith("_") for n in node.names
            )
            modules = [node.module]
        elif isinstance(node, ast.Import):
            modules = [n.name for n in node.names]
        else:
            continue
        for name in modules:
            assert (
                name in {"megumi", "megumi.worldkit"}
                or name.split(".")[0] in sys.stdlib_module_names
            )


def test_discovery_master_and_branch_coordinates():
    d = document()
    d["channels"] = [dict(source=0, target=1, detection=65)]
    spec = dict(
        role="r2",
        seeds=[0, 3],
        masterSeed="seed",
        streamSeed=0,
        branches=[dict(step=1, actions=["idle"])],
    )
    r = asyncio.run(audit(d, spec))
    w = compile_world(d)[0]
    for group in ("runs", "branches"):
        for row, status in zip(r[group], ["absent", "content"], strict=True):
            item = r["witnesses"][row["witness"]]
            wire = item["wire"]
            assert row["seed"] == row["masterSeed"] == wire["master_seed"]
            assert (
                row["streams"]
                == wire["sampling"]["streams"]
                == dict(initial=0, policy=0, channel=0)
            )
            assert row["episodeId"] == wire["episode_id"] == 0
            assert item["events"][0]["deliveries"][0]["status"] == status
            w.replay(wire)
    assert run(d, "r2", 3) == run(d, "r2", 3, masterSeed=17, streamSeed="seed")
    for k in ("masterSeed", "streamSeed"):
        for bad in (True, 1.0, None, -1, 2**32, "auto"):
            with pytest.raises(ValueError, match=k):
                run(d, "r2", **{k: bad})


def test_disagreement_never_commits_a_private_witness(monkeypatch):
    async def mismatch(*args):
        return {"fingerprint": "0" * 32}

    monkeypatch.setitem(audit.__globals__, "branch_once", mismatch)
    report = run(document(), "r2", branches=[dict(step=1, actions=["idle"])])
    (failed,) = report["branches"]
    assert (
        not failed["ok"]
        and "fresh policy and resumed branch disagree" in failed["error"]
    )
    assert "witness" not in failed and list(report["witnesses"]) == ["0"]
