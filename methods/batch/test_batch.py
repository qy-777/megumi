import asyncio
import json
from copy import deepcopy

import numpy as np
import pytest
from megumi_batch import ERASED, MISSING, sample

from megumi import World
from megumi.policies import ExternalSeat


def world():
    return {
        "rounds": 1,
        "actors": {
            n: {"budget": {"slot": 3}, "stable_actor_id": "id" + n} for n in "abc"
        },
        "actions": [
            {"id": "red", "cost": {"slot": 1}, "signal": 0, "max_per_step": 2},
            {"id": "blue", "cost": {"slot": 1}, "signal": 1},
            {"id": "idle", "cost": {"slot": 0}, "idle": True},
        ],
        "edges": [{"source": "a", "target": t, "detection": 1} for t in "bc"],
        "noise": [0.34, 0.77, 0.61],
    }


JOBS = [
    [{"a": ["red", "red", "blue"], "b": ["idle"], "c": ["idle"]}],
    [{"a": ["idle"], "b": ["idle"], "c": ["idle"]}],
]


async def audit(w, job, seed, episode):
    g = w.session(
        seed, seats={n: ExternalSeat() for n in w.rules.actors}, episode=episode
    )
    for plans in job:
        actions = {i: {"actions": plans[n]} for i, n in enumerate(w.rules.actors)}
        async for _ in g.stream(actions=actions, max_steps=1):
            pass
    return w.joint_audit(w.export(g), authorized=True)


def compare(spec, jobs=JOBS):
    source = json.dumps(spec)
    w = World.from_yaml(source)
    seeds = [2**64 - 1, 0, 0, 0, 0, 0, 1, 3, 9, 17]
    episodes = [2**32 - 1, 1, 2, 0, 0, 7, 0, 0, 0, 0]
    output = sample(source, jobs, seeds, episodes=episodes)
    for k, (seed, episode) in enumerate(zip(seeds, episodes)):
        for ix, job in enumerate(jobs):
            rows = asyncio.run(audit(w, job, seed, episode))
            cols = [e for e in output.events if e.schedule == ix]
            for e, row in zip(cols, rows, strict=True):
                assert e[1:6] == tuple(
                    row[x] for x in ("step", "source", "target", "event", "action")
                )
                assert e.attempted == row["attempted"]
                expected = (
                    [ERASED if x == "⊥" else x for x in row["trace"]]
                    if row["trace"]
                    else [MISSING] * 4
                )
                assert e.trace[k].tolist() == expected
    return output.events


@pytest.mark.parametrize("mode", ["shared", "group", "private", "loss", "matrix"])
def test_audit(mode):
    s = world()
    if mode == "shared":
        s["runtime"] = {"systems": {"shared_expression": ["a"]}}
    if mode == "group":
        s["runtime"] = {
            "joint": {
                "draws": [
                    {"source": "a", "target": t, "layer": "out", "group": "g"}
                    for t in "bc"
                ]
            }
        }
    if mode == "loss":
        s["edges"][0].update(detection=0.47)
        s["edges"][1].update(disclosure=0)
    if mode == "matrix":
        s["edges"][1].update(matrices=[[[0.8, 0.2], [0.3, 0.7]], None, None])
    ev = compare(s)
    assert len(ev) == 8 and np.all(ev[-1].trace == -1)
    red = [e for e in ev if e.action == "red"]
    assert len({e.event for e in red}) == 2
    if mode in ("shared", "group"):
        assert np.array_equal(red[0].trace[:, 1], red[2].trace[:, 1])
        assert np.array_equal(red[0].trace[:, 1], red[1].trace[:, 1]) == (
            mode == "group"
        )
    if mode == "private":
        assert not np.array_equal(red[0].trace[:, 1], red[2].trace[:, 1])
    if mode == "loss":
        assert np.all(red[2].trace[:, 3] == ERASED)
        assert np.any(red[0].trace[:, 0] == MISSING) and np.any(red[0].trace[:, 0] == 0)


def test_reuse():
    spec = world()
    src = json.dumps(spec)
    result = sample(src, JOBS, [1, 2])
    assert sample(src, JOBS, [1, 2], reuse=result) is result
    with pytest.raises(ValueError):
        result.events[0].trace.setflags(write=True)
    broken = result._replace(events=result.events[::-1])
    for old, jobs, seeds, episodes in [
        (broken, JOBS, [1, 2], None),
        (result, JOBS[::-1], [1, 2], None),
        (result, JOBS, [2, 1], None),
        (result, JOBS, [1, 2], [0, 1]),
    ]:
        with pytest.raises(ValueError, match="stale"):
            sample(src, jobs, seeds, episodes=episodes, reuse=old)
    for change in ("p", "edge", "group", "id", "signal"):
        edited = deepcopy(spec)
        if change == "p":
            edited["edges"][1]["detection"] = 0.4
        if change == "edge":
            edited["edges"].pop()
        if change == "group":
            edited["runtime"] = {
                "joint": {
                    "draws": [
                        {"source": "a", "target": "b", "layer": "in", "group": "g"}
                    ]
                }
            }
        if change == "id":
            edited["actors"]["a"]["stable_actor_id"] = "other"
        if change == "signal":
            edited["actions"][0]["signal"] = 1
        with pytest.raises(ValueError, match="stale"):
            sample(json.dumps(edited), JOBS, [1, 2], reuse=result)


@pytest.mark.parametrize(
    "options",
    [
        {"execution_noise": 0.1},
        {"systems": {"discovery": "opposed"}},
        {"joint": {"decoders": {"b": {"conflict_erasure": 0.5}}}},
    ],
)
def test_refuse(options):
    with pytest.raises(ValueError, match="unsupported runtime|static channels"):
        sample(json.dumps(dict(world(), runtime=options)), JOBS, [1])


def test_bad_requests():
    src = json.dumps(world())
    for seeds in ([], [True], [-1], [2**64]):
        with pytest.raises(ValueError):
            sample(src, JOBS, seeds)
    with pytest.raises(ValueError):
        sample(src, JOBS, [1], episodes=[])
    with pytest.raises(ValueError):
        sample(src, [[{"a": ["red"]}]], [1])


def test_legacy_singleton_coordinates():
    s = world()
    for a in s["actions"]:
        a.pop("max_per_step", None)
        a["cost"] = [a["cost"]["slot"], 0]
    for r in s["actors"].values():
        r["budget"] = 1
    jobs = [[{"a": [x], "b": ["idle"], "c": ["idle"]}] for x in ("red", "blue")]
    events = compare(s, jobs)
    assert all(e.event == -1 for e in events)
    assert np.any(events[0].trace[:, 1] == events[2].trace[:, 1])


def test_reject_hooks_and_corruption():
    with pytest.raises(ValueError, match="inline engine"):
        sample(json.dumps(dict(world(), engine={})), JOBS, [1])
    src = json.dumps(world())
    b = sample(src, JOBS, [1])
    e = b.events[0]
    edited = e._replace(data=bytes([e.data[0] ^ 1]) + e.data[1:])
    with pytest.raises(ValueError, match="damaged"):
        sample(src, JOBS, [1], reuse=b._replace(events=(edited, *b.events[1:])))


@pytest.mark.parametrize("layer", ["out", "base", "in"])
def test_across_senders_and_rows(layer):
    s = world()
    s["signal_count"] = 3
    s["actions"][1]["signal"] = 2
    s["edges"] = [{"source": name, "target": "c", "detection": 1} for name in "ab"]
    s["runtime"] = {
        "joint": {
            "draws": [
                {"source": name, "target": "c", "layer": layer, "group": "across"}
                for name in "ab"
            ]
        }
    }
    jobs = [[{"a": ["red"], "b": ["blue"], "c": ["idle"]}]]
    events = compare(s, jobs)
    assert len(events) == 2
    assert np.all(events[1].trace[:, 0] == 2)


def test_split_and_permutation():
    s = world()
    s["edges"][0]["detection"] = 0.45
    src = json.dumps(s)
    whole = sample(src, JOBS, [7] * 5, episodes=[0, 1, 2, 3, 4])
    left = sample(src, JOBS, [7] * 2, episodes=[0, 1])
    right = sample(src, JOBS, [7] * 3, episodes=[2, 3, 4])
    s["actors"] = dict(reversed(list(s["actors"].items())))
    s["edges"].reverse()
    permuted = sample(json.dumps(s), JOBS, [7] * 5, episodes=[0, 1, 2, 3, 4])
    assert {e[:-1]: e.data for e in whole.events} == {
        e[:-1]: e.data for e in permuted.events
    }
    for e, l, r in zip(whole.events, left.events, right.events, strict=True):
        assert e.data == l.data + r.data


@pytest.mark.parametrize("accuracy,shared,counts,denominator", [
    ((.9, .8, .7), True, [421, 589, 589, 901], 2500),
    ((.7, .8, .9), True, [529, 481, 481, 1009], 2500),
    ((.9, .8, .7), False, [10201, 15049, 15049, 22201], 62500),
    ((.7, .8, .9), False, [10201, 15049, 15049, 22201], 62500),
    ((.9, .8, .8), True, [173, 272, 272, 533], 1250),
])
def test_two_receiver_law(accuracy, shared, counts, denominator):
    """Condition on signal 1. Endpoints 00, 01, 10, 11 mix over the out bit."""
    spec = world()
    spec.pop("noise")
    for edge in spec["edges"]:
        edge["matrices"] = [[[p, 1-p], [1-p, p]] for p in accuracy]
    if shared:
        spec["runtime"] = {"systems": {"shared_expression": ["a"]}}
    jobs = [[{"a": ["blue"], "b": ["idle"], "c": ["idle"]}]]
    n = 32768
    events = sample(json.dumps(spec), jobs, [71]*n, episodes=list(range(n))).events
    left, right = [e.trace for e in events if e.source == "a"]
    assert np.all(left[:, 0] == 1) and np.all(right[:, 0] == 1)
    assert bool(np.array_equal(left[:, 1], right[:, 1])) == shared
    observed = np.bincount(2*left[:, 3] + right[:, 3], minlength=4) / n
    # Five standard errors at maximal Bernoulli variance, fixed coordinates.
    np.testing.assert_allclose(observed, np.array(counts)/denominator,
                               atol=2.5/np.sqrt(n), rtol=0)
