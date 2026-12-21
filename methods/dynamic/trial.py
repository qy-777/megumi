"""Exercise mixed horizons, delayed effects, observation-gated plans, and feedback."""

import argparse
import asyncio
import json
from collections import Counter
from copy import deepcopy
from hashlib import sha256
from time import perf_counter

from megumi_dynamic import Job, run

from megumi import ExternalSeat, HostSession, World, history_fingerprint


def make_world(phased):
    runtime = {
        "initial_state": {"fog": 0, "grade": 0},
        "initial_distribution": {
            "quality": {
                "rows": {
                    "*": {
                        k: {"weight": 1, "state": {"grade": i}}
                        for i, k in enumerate(("low", "high"))
                    }
                }
            }
        },
        "visible_fields": {"a": ["grade", "fog"]},
        "effects": [
            {"actions": ["send"], "set_state": {"fog": 1}},
            {"actions": ["answer"], "set_state": {"fog": 0}, "delay": 1},
        ],
        "channel_modifiers": [
            {"target": "a", "layer": "base", "when": {"fog": 1}, "fidelity_scale": 0.15}
        ],
        "availability": {
            "answer": {"received": {"sender": "a", "symbols": ["1"], "within": 1}}
        },
        "memory_window": 2,
        "joint": {
            "draws": [
                {"source": "a", "target": p, "layer": "out", "group": "common"}
                for p in "bc"
            ]
        },
    }
    if phased:
        runtime.update(
            systems={
                "networks": {
                    "feed": [
                        {"source": "a", "target": "b"},
                        {"source": "a", "target": "c", "field": "fog"},
                    ]
                },
                "routes": {a: {"network": "feed"} for a in ("send", "low")},
            },
            phases=[
                {"id": "call", "active": ["a"]},
                {"id": "reply", "active": ["b", "c"]},
            ],
        )
    return json.dumps(
        {
            "rounds": 3 if phased else 5,
            "actors": {
                p: {
                    "budget": {"slot": n},
                    "actions": acts + ["idle"],
                    "stable_actor_id": "seat_" + p,
                }
                for p, n, acts in zip(
                    "abc", [4, 2, 2], [["send", "low"], ["answer"], ["echo"]]
                )
            },
            "actions": [
                {"id": "send", "signal": 1, "cost": {"slot": 1}, "max_per_step": 2},
                {"id": "low", "signal": 0, "cost": {"slot": 1}},
                {"id": "answer", "signal": 0, "cost": {"slot": 1}},
                {"id": "echo", "signal": 1, "cost": {"slot": 1}},
                {"id": "idle", "idle": True, "cost": {"slot": 0}},
            ],
            "noise": [0.78, 0.91, 0.72],
            "edges": [
                {
                    "source": i,
                    "target": j,
                    "detection": 0.84,
                    "disclosure": 0.75 if j == "c" else 1,
                }
                for i, j in ("ab", "ac", "ba", "ca")
            ],
            "runtime": runtime,
        }
    )


def policy(v):
    events = v["seat"]["events"]
    role = v["player"]
    if role == "a":
        if not v["past"]:
            return next(k for k, p in v["plans"].items() if p == ["send", "send"])
        if any(e["sender"] == 1 for e in events):
            return "idle"
        pick = "low" if v["seat"]["visible"]["grade"] == v["private"] else "send"
    elif role == "b":
        pick = "answer"
    else:
        pick = "echo" if events and events[-1]["symbol"] == 1 else "idle"
    return pick if pick in v["actions"] else "idle"


def jobs(count):
    worlds = list(map(make_world, [False, True]))
    return [
        Job(f"{i}-{seed}", text, seed, dict.fromkeys("abc", policy), {"a": seed % 2})
        for seed in range(count)
        for i, text in enumerate(worlds)
    ]


def encode(obj):
    return json.dumps(
        obj, sort_keys=True, allow_nan=False, separators=(",", ":")
    ).encode()


def digest(obj):
    return sha256(encode(obj)).hexdigest()


def direct(items):
    # Independent synchronous SDK path, same observations, decisions and audit payload.
    worlds = {
        text: World.from_yaml(text)
        for text in dict.fromkeys(j.yaml_text for j in items)
    }
    rows = []
    for j in items:
        world = worlds[j.yaml_text]
        host = HostSession(world, j.seed)
        past = {p: [] for p in world.rules.actors}
        private = json.loads(encode(j.private))
        trace = []
        while not host.finished:
            plans = {}
            for p in world.rules.actors:
                seat = host.observe(p)
                if not seat["active"]:
                    continue
                options = {}
                for plan in seat["plans"]:
                    label = plan[0] if len(plan) == 1 else encode(plan).decode()
                    options[label] = plan
                v = {
                    "player": p,
                    "step": seat["step"],
                    "seat": seat["info"],
                    "private": private.get(p),
                    "past": list(past[p]),
                    "actions": list(options),
                }
                v.update(info=digest(v), plans=options)
                selected = j.policies[p](deepcopy(v))
                plans[p] = options[selected]
                trace.append({"view": v, "submitted": selected})
                past[p].append(
                    {
                        "step": v["step"],
                        "seat": v["seat"],
                        "actions": v["actions"],
                        "action": selected,
                    }
                )
            host.advance(step=host.step, plans=plans)
        replay = host.export()
        rows.append(
            {
                "name": j.name,
                "trace": trace,
                "replay": replay,
                "fingerprint": replay["fingerprint"],
            }
        )
    return rows


async def live_check(world, job, row, history):
    names = list(world.rules.actors)
    game = world.session(job.seed, seats={name: ExternalSeat() for name in names})
    steps = iter(row["trace"])
    for t, rec in enumerate(history):
        actions = {}
        for i, name in enumerate(names):
            raw = world.observe(game, name).model_dump(mode="json")
            if not raw["active"]:
                continue
            decision = next(steps)
            view = decision["view"]
            assert (view["player"], view["step"]) == (name, t)
            assert view["seat"] == raw["info"]
            assert list(view["plans"].values()) == raw["plans"]
            actions[i] = {"actions": view["plans"][decision["submitted"]]}
        async for _ in game.stream(actions=actions, max_steps=1):
            pass
        actual = game.line.history[-1]
        for field in (
            "actions",
            "events",
            "budgets",
            "world_state",
            "channel_trace",
            "event_observations",
            "discoveries",
            "receipts",
            "active_actors",
        ):
            assert getattr(actual, field) == getattr(rec, field), (job.name, t, field)
    assert next(steps, None) is None
    assert world.export(game).to_dict() == row["replay"]
    assert history_fingerprint(game.line.history) == row["fingerprint"]


def audit(items, rows, reference):
    worlds = {
        text: World.from_yaml(text)
        for text in dict.fromkeys(j.yaml_text for j in items)
    }
    counts = Counter()
    for j, row, expected in zip(items, rows, reference, strict=True):
        w = worlds[j.yaml_text]
        assert encode(row) == encode(expected)
        history = w.replay(row["replay"])
        assert history_fingerprint(history) == expected["fingerprint"]
        asyncio.run(live_check(w, j, row, history))
        if w.rules.runtime.phases:
            for rec in history:
                for event in rec.events.get(0, ()):
                    if event.action_id in ("send", "low"):
                        routed = (0, 2, event.event_idx) in rec.event_observations
                        counts["open" if routed else "closed"] += 1
                        if rec.t == 0:
                            assert not routed
        events = w.joint_audit(row["replay"], authorized=True)
        assert events == w.joint_audit(expected["replay"], authorized=True)
        counts.update(e["status"] for e in events)
        counts["events"] += len(events)
        counts["steps"] += len(history)
        counts["decisions"] += len(row["trace"])
        counts["fog"] += sum(r.world_state.state["fog"] == 1 for r in history)
        counts.update("plan_" + r["submitted"] for r in row["trace"])
        counts.update(
            "flip_" + str(i)
            for e in events
            if e["trace"]
            for i, (a, b) in enumerate(zip(e["trace"], e["trace"][1:]))
            if a != b and b != "⊥"
        )
    assert all(
        counts[k]
        for k in (
            "fog",
            "open",
            "closed",
            "plan_answer",
            "plan_echo",
            "contact",
            "absent",
            "flip_0",
            "flip_1",
            "flip_2",
        )
    )
    return {"counts": counts, "sha256": digest(rows)}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--seeds", type=int, default=8)
    parser.add_argument("--workers", type=int, default=2)
    parser.add_argument("--reverse", action="store_true")
    args = parser.parse_args()
    items = jobs(args.seeds)
    runs = {
        "direct": direct,
        "serial": run,
        "parallel": lambda x: run(x, workers=args.workers),
    }
    times = {}
    rows = {}
    for name in reversed(runs) if args.reverse else runs:
        started = perf_counter()
        rows[name] = runs[name](items)
        times[name] = perf_counter() - started
    assert digest(rows["serial"]) == digest(rows["parallel"])
    started = perf_counter()
    result = audit(items, rows["parallel"], rows["direct"])
    times["audit"] = perf_counter() - started
    print(json.dumps(dict(args=vars(args), seconds=times, **result), indent=2))


if __name__ == "__main__":
    main()
