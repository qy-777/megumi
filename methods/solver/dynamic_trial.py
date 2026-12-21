"""Rebuild the SDK example, counterfactuals, and a synthetic scaling series."""

import json
import os
import runpy
import sys
from fractions import Fraction as F
from pathlib import Path

for name in (
    "OPENBLAS_NUM_THREADS",
    "OMP_NUM_THREADS",
    "MKL_NUM_THREADS",
    "NUMEXPR_NUM_THREADS",
):
    os.environ[name] = "1"

import psutil
from megumi_budget import measure
from megumi_methods import Game, play, preflight, tree
from megumi_solve.dynamic import audit, independent, search

from megumi import World

LIMITS = {
    "seconds": 60,
    "rss_bytes": 2**30,
    "bits": 4096,
    "nodes": 4096,
    "cells": 2000000,
}


def ring(n, h):
    """Only the last seat sees the bit. Each seat sees its predecessor's past."""
    seats = list("abcdefghi"[:n])

    def branch(bit, path):
        t, k = divmod(len(path), n)
        if t == h:
            values = [((6, 2), (7, 0))[path[j]][path[1 - j]] for j in range(2)]
            values.extend(3 * (path[j] == bit) for j in range(2, n))
            for step in range(1, h):
                for j in range(n):
                    values[j] += 2 * (path[n * step + j] == bit)
            return {"payoffs": list(map(str, values))}
        observations = [(path[j * n + k], path[j * n + (k - 1) % n]) for j in range(t)]
        info = str((bit if k == n - 1 else None, observations))
        return {
            "player": seats[k],
            "info": info,
            "actions": [[str(a), branch(bit, path + [a])] for a in range(2)],
        }

    return {
        "players": seats,
        "root": {"chance": [[1, branch(bit, [])] for bit in range(2)]},
    }


def main(out):
    out.mkdir(exist_ok=True)
    log = []

    def save(name, value):
        (out / f"{name}.json").write_text(json.dumps(value), encoding="utf-8")

    def run(tag, fn, *args, **kwargs):
        row = measure(fn, *args, limits=LIMITS, **kwargs)
        result = row.pop("result", None)
        row.update(
            tag=tag, rss_peak=getattr(psutil.Process().memory_info(), "peak_wset", None)
        )
        if isinstance(result, dict) and "trace" in result:
            row.update(
                solve_status=result["status"],
                iterations=len(result["trace"]),
                sizes=result["trace"][-1]["sizes"],
                gain=result["max_gain"],
                arrival=result["max_arrival_gain"],
            )
        log.append(row)
        save("cost", log)
        return result

    verify = runpy.run_path(str(Path(__file__).with_name("flow_review.py")))["verify"]
    source = Path(__file__).with_name("contest.py")
    game = runpy.run_path(str(source))["game"]
    parsed = run("sdk", tree, game)
    save("tree", parsed)
    save("views", run("views", preflight, game))
    result = run("cold", search, parsed)
    assert result["status"] == "verified"
    save("search", result)
    save("sdk-flow", run("sdk-flow", verify, parsed, result))
    lib = result["library"]
    law = result["support"]
    assert run("audit", audit, parsed, lib, law)["audit"] == result["audit"]
    marginals = {
        s: [
            str(sum(F(p["probability"]) for p in law if p["profile"][k] == j))
            for j in range(len(lib[s]))
        ]
        for k, s in enumerate(game.players)
    }
    alone = run("independent", independent, parsed, lib, marginals)
    assert alone["gains"] == ["3/16", "3/16", "0"]
    save("independent", {"marginals": marginals, **alone})

    # In a different experiment, one independent equilibrium profile:
    # both contest seats make push with probability 1/3.
    mixed = {"a": ["0", "0", "2/3", "1/3"], "b": ["2/3", "1/3"], "c": ["0", "1"]}
    fixed = run("fixed", independent, parsed, lib, mixed)
    assert fixed["gains"] == ["0", "0", "0"]
    save("fixed", {"marginals": mixed, **fixed})

    def replay():
        records = []
        for step, item in enumerate(result["trace"]):
            for test in item["audit"]:
                s = test["player"]
                for deviate in (False, True):
                    value = F()
                    for pair in item["support"]:
                        p = pair["profile"]
                        if p[game.players.index(s)] != test["recommendation"]:
                            continue
                        plans = {
                            t: lib[t][j] for t, j in zip(game.players, p, strict=True)
                        }
                        if deviate:
                            plans[s] = test["plan"]
                        policies = {t: policy(plan) for t, plan in plans.items()}
                        for case in range(2):
                            row = play(game, policies, case)
                            value += (
                                F(pair["probability"])
                                * F(row["payoffs"][game.players.index(s)])
                                / 2
                            )
                            records.append(
                                {
                                    "iteration": step,
                                    "seat": s,
                                    "profile": p,
                                    "case": case,
                                    "deviation": deviate,
                                    **row,
                                }
                            )
                    assert value / F(test["mass"]) == F(
                        test["best" if deviate else "base"]
                    )
        return records

    def policy(plan):
        return lambda view: plan[view["info"]]

    save("replays", run("replays", replay))
    muted = World.from_yaml(
        source.with_suffix(".yaml").read_text().replace("detection: 1", "detection: 0")
    )
    silent = Game(muted, game.cases, game.payoff, scope=game.scope)
    blind = run("muted", search, silent)
    assert blind["values"] == ["25/4", "21/4", "3"]
    save("muted", blind)
    for n, h in [(3, 2), (4, 2), (3, 3), (5, 2), (6, 2)]:
        raw = ring(n, h)
        for rep in range(3):
            tag = f"ring-{n}-{h}-{rep}"
            sample = run(tag, search, raw)
            if sample:
                save(tag, sample)
                if not rep:
                    save(tag + "-flow", run(tag + "-flow", verify, raw, sample))
            else:
                assert n == 6 and log[-1]["status"] == "budget"
    assert run("restricted-limit", search, parsed, rounds=2)["status"] == "limit"


if __name__ == "__main__":
    main(Path(sys.argv[1]))
