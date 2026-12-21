"""Cross-check a finite graph reduction against every SDK profile and deviation."""

import json
import sys
from fractions import Fraction
from functools import partial
from itertools import product
from pathlib import Path

from megumi_dynamic import Job, run
from megumi_graph import audit, solve

from megumi import HostSession, World, history_fingerprint

TEXT = """
rounds: 1
actors:
  sender: {actions: [bad, good, idle], budget: {unit: 1}}
  b: {actions: [buy, idle], budget: {unit: 1}}
  c: {actions: [buy, idle], budget: {unit: 1}}
actions:
  - {id: bad, signal: 0, cost: {unit: 1}}
  - {id: good, signal: 1, cost: {unit: 1}}
  - {id: buy, cost: {unit: 1}}
  - {id: idle, idle: true, cost: {unit: 0}}
edges:
  - {source: sender, target: b, detection: 0.75}
  - {source: sender, target: c, detection: 0.85}
noise: [0.85, 0.92, 0.93]
runtime:
  initial_state: {grade: 0}
  visible_fields: {sender: [grade]}
  initial_distribution:
    value:
      rows:
        '*':
          low: {weight: 1, state: {grade: 0}}
          high: {weight: 1, state: {grade: 1}}
  systems: {shared_expression: [sender]}
  phases:
    - {id: report, active: [sender]}
    - {id: decide, active: [b, c]}
"""
PLAYERS = "bc"
CHOICES = ["idle", "buy"]


def send(v):
    return "good" if v["seat"]["visible"]["grade"] else "bad"


def signal(seat):
    return str(seat["events"][0]["symbol"]) if seat["events"] else "none"


def decide(v, *, plan):
    return plan[signal(v["seat"])]


def case(world, seed):
    host = HostSession(world, seed)
    quality = int(host.observe("sender")["info"]["visible"]["grade"])
    host.advance(step=0, plans={"sender": [["bad", "good"][quality]]})
    types = {}
    factors = []
    for p, q in ("bc", "cb"):
        view = host.observe(p)
        assert {tuple(a) for a in view["plans"]} == {("idle",), ("buy",)}
        assert not view["info"]["visible"]
        types[p] = signal(view["info"])
        base = 1 if quality else -2
        factors.append({"owner": p, "scope": [p, q], "values": [0, 0, base, base + 2]})
    return {"weight": 1, "types": types, "factors": factors}


def main(path):
    world = World.from_yaml(TEXT)
    seeds = range(16)
    cases = [case(world, s) for s in seeds]
    game = {"edges": [], "actions": dict.fromkeys(PLAYERS, CHOICES), "cases": cases}
    result = solve(game)["result"]
    plans = {}
    for p in PLAYERS:
        types = sorted({c["types"][p] for c in cases})
        assert types == ["0", "1", "none"]
        plans[p] = [dict(zip(types, a)) for a in product(CHOICES, repeat=len(types))]
    profiles = list(product(plans["b"], plans["c"]))
    jobs = []
    for i, pair in enumerate(profiles):
        policies = {
            "sender": send,
            "b": partial(decide, plan=pair[0]),
            "c": partial(decide, plan=pair[1]),
        }
        jobs.extend(Job(f"{i}-{s}", TEXT, s, policies) for s in seeds)
    totals = [[0, 0] for _ in profiles]
    rows = run(jobs, workers=4)
    views = {}
    for idx, row in enumerate(rows):
        i, s = divmod(idx, len(seeds))
        assert row["name"] == f"{i}-{s}"
        wire = row["replay"]
        history = world.replay(wire)
        assert history_fingerprint(history) == row["fingerprint"]
        grade = wire["initial"]["grade"]
        bought = [history[1].actions[k] == "buy" for k in (1, 2)]
        assert [d["view"]["player"] for d in row["trace"]] == ["sender", "b", "c"]
        for k, p in enumerate(PLAYERS):
            view = row["trace"][k + 1]["view"]
            key = p, cases[s]["types"][p]
            assert signal(view["seat"]) == key[1]
            assert views.setdefault(key, view) == view
            allowed = profiles[i][k][cases[s]["types"][p]]
            assert history[1].actions[k + 1] == allowed
            if bought[k]:
                totals[i][k] += (1 if grade else -2) + 2 * bought[1 - k]
    equilibria = {}
    deviations = []
    for i, pair in enumerate(profiles):
        review = audit(game, dict(zip(PLAYERS, pair)))["result"]
        gains = {}
        for k, p in enumerate(PLAYERS):
            best = max(
                totals[j][k]
                for j, other in enumerate(profiles)
                if pair[1 - k] == other[1 - k]
            )
            gains[p] = str(Fraction(best - totals[i][k], len(seeds)))
            assert review["values"][p] == str(Fraction(totals[i][k], len(seeds)))
        assert review["gains"] == gains
        deviations.append({"plans": pair, "gains": gains, "values": review["values"]})
        if set(gains.values()) == {"0"}:
            equilibria[i] = [Fraction(t, len(seeds)) for t in totals[i]]
    assert len(equilibria) == result["count"]
    for label, op in (("min", min), ("max", max)):
        witness = result[label]
        pair = tuple(witness["profile"][p] for p in PLAYERS)
        values = equilibria[profiles.index(pair)]
        assert [str(v) for v in values] == [witness["values"][p] for p in PLAYERS]
        assert (
            sum(values)
            == op(map(sum, equilibria.values()))
            == Fraction(witness["welfare"])
        )
    evidence = {
        "profiles": len(profiles),
        "paths": len(rows),
        "equilibria": len(equilibria),
        "welfare": [result[k]["welfare"] for k in ("min", "max")],
        "cases": cases,
        "deviations": deviations,
        "graph": result,
        "fingerprints": [r["fingerprint"] for r in rows],
    }
    path.write_text(json.dumps(evidence, indent=2))
    print({k: evidence[k] for k in ("profiles", "paths", "equilibria", "welfare")})


if __name__ == "__main__":
    main(Path(sys.argv[1]))
