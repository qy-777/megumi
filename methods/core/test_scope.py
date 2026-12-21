"""Paired counterexamples for the limits of finite seeded games."""
from dataclasses import replace
from fractions import Fraction
from pathlib import Path
import json
import runpy

import pytest
import yaml

from megumi import HostSession, World
from megumi_methods import Case, Game, Scope, play, preflight, sampling_scope, tree

example = runpy.run_path(str(Path(__file__).with_name("example.py")))
game, policies = example["game"], example["policies"]
scope = Scope({"default": 1}, "finite-seeds", "perfect-recall")


def document():
    return yaml.safe_load(Path(__file__).with_name("example.yaml").read_text("utf8"))


def compile_world(doc):
    return World.from_yaml(json.dumps(doc))


def test_root():
    d = document()
    d["runtime"] = dict(initial_state=dict(stock=0), initial_distribution=dict(
        arrival=dict(rows={"*": dict(a=dict(weight=1, state=dict(stock=1)),
                                     b=dict(weight=1, state=dict(stock=2)))})))
    c = replace(game.cases[1], seed=1, state={"stock": 999})
    g = replace(game, world=compile_world(d), cases=[game.cases[0], c])
    for f in [preflight, tree, lambda g: play(g, policies)]:
        with pytest.raises(ValueError, match="type-specific seeds"):
            f(g)
        with pytest.raises(ValueError, match="prior mismatch"):
            f(replace(g, scope=replace(g.scope, prior={"low": 1, "high": 1})))
    with pytest.raises(ValueError, match="split type"):
        tree(replace(g, cases=[game.cases[0], replace(c, kind="low")]))
    audit = preflight(replace(g, scope=replace(g.scope, conditional_seeds=True)))
    assert audit["actual"] == audit["target"] == {"low": "1/3", "high": "2/3"}
    assert audit["seeds"] == {"low": {"0": "1"}, "high": {"1": "1"}}
    row = audit["cases"][1]
    assert row["scoring_state"] == {"stock": 999}
    assert row["initial"] == {"stock": {"a": 1, "b": 2}[row["sampling"]["outcomes"]["arrival"]]}
    json.dumps(audit)


def test_detection_and_cost():
    d = document()
    d["edges"][0]["detection"] = .5
    w = compile_world(d)
    g = Game(w, [Case(1, i, {}) for i in range(12)],
             lambda c, h: dict(sender=h[0].discoveries[0, 1], receiver=0),
             lambda v: ["send" if v["step"] == 0 and v["player"] == "sender" else "idle"], scope)
    outcomes = set()
    for i, (_, leaf) in enumerate(tree(g)["root"]["chance"]):
        value = int(leaf["payoffs"][0])
        assert value in (0, 1) and value != Fraction(1, 2)
        outcomes.add(value)
        r = w.replay(play(g, policies, i)["replay"])
        assert r[0].costs[0].values == (1,)
        assert r[1].costs[0].values == (0,)
        assert bool(r[0].channel_trace) == bool(value)
    assert outcomes == {0, 1}
    with pytest.raises(ValueError, match="finite-seeds"):
        tree(replace(g, scope=replace(scope, chance="exact-channel")))


def two_signals():
    d = document()
    d["actors"]["sender"]["budget"]["slot"] = 2
    d["actors"]["sender"]["actions"].append("copy")
    d["actions"].append(dict(id="copy", signal=0, cost={"slot": 1}))
    return d


def test_full_vs_single():
    d = two_signals()
    d["rounds"] = 1

    def payoff(c, h):
        return dict(sender=int({e.action_id for e in h[0].events[0]} == {"send", "copy"}), receiver=0)

    g = Game(compile_world(d), [Case(1, 0, {})], payoff,
             lambda v: ["idle"] if v["player"] == "receiver" else v["actions"], scope)

    def best(problem):
        return max(int(n["payoffs"][0]) for _, n in tree(problem)["root"]["chance"][0][1]["actions"])

    limited = replace(g, scope=replace(scope, plans="single"))
    assert (best(g), best(limited)) == (1, 0)
    a, b = preflight(limited)["cases"][0]["paths"][0]
    assert a["excluded"]['["send","copy"]'] == "single"
    assert b["excluded"] == {"invest": "menu"}
    assert all(len(p) <= 2 for p in a["plans"].values())
    with pytest.raises(ValueError, match="Scope"):
        tree(replace(g, scope=None))


def test_window():
    d = two_signals()
    d.update(rounds=3, runtime=dict(memory_window=1))

    def menu(v):
        if v["player"] == "sender" and v["step"] == 0:
            return ["copy", "send"]
        return v["actions"] if v["player"] == "receiver" and v["step"] == 2 else ["idle"]

    g = Game(compile_world(d), [Case(1, 0, {})], None, menu, scope)
    paths = preflight(g)["cases"][0]["paths"]
    views = [p[-1]["view"] for p in paths]
    assert len({p[1]["view"]["info"] for p in paths}) == 1
    assert len({json.dumps(v["seat"]) for v in views}) == 1
    assert all(v["past"][1]["action"] == "idle" for v in views)
    assert len({json.dumps(v["past"][1]["seat"]["events"]) for v in views}) == 2
    assert len({v["info"] for v in views}) == 2
    with pytest.raises(ValueError, match="perfect-recall"):
        preflight(replace(g, scope=replace(scope, memory="window")))


@pytest.mark.parametrize("mode", ["source", "event", "group"])
def test_repeated_draws(mode):
    d = two_signals()
    d.update(rounds=1, noise=[.5, 1, 1], runtime=dict(joint=dict(sources={"send": "same"})))
    d["actors"]["other"] = d["actors"]["receiver"]
    d["edges"].append(dict(source="sender", target="other", detection=1))
    if mode == "event":
        d["runtime"]["systems"] = dict(shared_expression=["sender"])
    if mode == "group":
        d["runtime"]["joint"]["draws"] = [
            dict(source="sender", target=t, layer="out", group="g") for t in ["receiver", "other"]]
    w = compile_world(d)
    units = sampling_scope(w)
    if mode != "source":
        with pytest.raises(ValueError, match="groups|shared_expression"):
            replace(game, world=w).check()
    expected = {"group": "step-layer-group", "event": "step-layer-sender-event",
                "source": "step-layer-sender-event-target"}
    assert all(e["out"]["unit"] == expected[mode] for e in units["edges"])
    # Distinct fair binary draws per event across two targets, then across two events.
    def joint_error(events):
        keys = set()
        for e in units["edges"]:
            for i in range(events):
                row = e["out"]
                keys.add((row.get("group"), None if "group" in row else i,
                          e["target"] if row["unit"].endswith("target") else None))
        return Fraction(1, 2**len(keys))

    assert joint_error(1) == (Fraction(1, 4) if mode == "source" else Fraction(1, 2))
    assert joint_error(2) == {"group": Fraction(1, 2), "event": Fraction(1, 4),
                              "source": Fraction(1, 16)}[mode]
    pairs = set()
    for seed in range(24):
        host = HostSession(w, seed)
        host.advance(step=0, plans=dict(sender=["send", "send"], receiver=["idle"], other=["idle"]))
        r = w.replay(host.export())[0]
        rows = tuple(tuple(r.channel_trace[0, j, e.event_idx][1] for j in (1, 2)) for e in r.events[0])
        pairs.add(rows)
    assert any(a != b for row in pairs for a, b in row) == (mode == "source")
    assert any(x != y for x, y in pairs) == (mode != "group")
    assert {a for row in pairs for a, _ in row} == {0, 1}

def test_two_resource_axes_and_next_step():
    d = two_signals()
    for actor in d["actors"].values():
        actor["budget"]["fuel"] = 1
    for action in d["actions"]:
        action["cost"]["fuel"] = int(action["id"] == "send")
    w = compile_world(d)
    h = HostSession(w, 0)
    plans = h.observe("sender")["plans"]
    assert ["send", "copy"] in plans and ["send", "send"] not in plans
    with pytest.raises(ValueError, match="illegal"):
        h.advance(step=0, plans=dict(sender=["send", "send"], receiver=["idle"]))
    assert h.step == 0 and h.observe("sender")["plans"] == plans
    h.advance(step=0, plans=dict(sender=["send"], receiver=["idle"]))
    v = h.observe("sender")
    axes = v["info"]["resource_names"]
    assert dict(zip(axes, v["info"]["budget"])) == dict(slot=1, fuel=0)
    assert ["send"] not in v["plans"] and ["copy"] in v["plans"]
    h.advance(step=1, plans=dict(sender=["copy"], receiver=["idle"]))
    a, b = w.replay(h.export())
    assert dict(zip(axes, a.costs[0].values)) == dict(slot=1, fuel=1)
    assert dict(zip(axes, b.costs[0].values)) == dict(slot=1, fuel=0)
