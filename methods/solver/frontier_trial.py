"""Reproducible on-demand SDK and finite ring trials."""

import json
import os
import runpy
import sys
from pathlib import Path

for name in (
    "OPENBLAS_NUM_THREADS",
    "MKL_NUM_THREADS",
    "OMP_NUM_THREADS",
    "NUMEXPR_NUM_THREADS",
):
    os.environ[name] = "1"

import psutil
from megumi_methods import Game
from megumi_solve.frontier import Episodes, audit, independent, pure_search, search

from megumi import World


def ring(n, h):
    players = [f"s{k}" for k in range(n)]

    def run(bit, choose):
        path = []
        for t in range(h):
            for k, s in enumerate(players):
                observations = [
                    (path[j * n + k], path[j * n + (k - 1) % n]) for j in range(t)
                ]
                info = str((bit if k == n - 1 else None, observations))
                path.append(int(choose(s, info, ["0", "1"])))
        values = [((6, 2), (7, 0))[path[j]][path[1 - j]] for j in range(2)]
        values.extend(3 * (path[j] == bit) for j in range(2, n))
        for t in range(1, h):
            for j in range(n):
                values[j] += 2 * (path[n * t + j] == bit)
        return values

    return Episodes(players, [1, 1], run)


def contest(n):
    source = Path(__file__).with_name("contest.py")
    base = runpy.run_path(str(source))["game"]
    extra = "defghijkl"[: n - 3]
    actors = "".join(
        "  " + s + ": {budget: {slot: 1}, actions: [idle, push]}\n" for s in extra
    )
    config = (
        source.with_suffix(".yaml")
        .read_text()
        .replace("\nactions:", "\n" + actors + "actions:")
    )
    world = World.from_yaml(config)

    def score(case, history):
        rewards = base.payoff(case, history)
        for j, s in enumerate(extra, 3):
            rewards[s] = 2 * (
                history[0].actions[j] == "idle" and history[1].actions[j] == "idle"
            ) + int((history[0].actions[j] == "push") == case.state)
        return rewards

    return Game(world, base.cases, score, scope=base.scope)


def pairs(n):
    """Even seats know a bit. Odd seats only see their partner's first move."""
    players = [f"p{k}" for k in range(n)]

    def run(bit, choose):
        actions = ["0", "1"]
        first = [
            choose(s, f"know-{bit}" if j % 2 == 0 else "blind", actions)
            for j, s in enumerate(players)
        ]
        scores = []
        for j, s in enumerate(players):
            signal = bit if j % 2 == 0 else first[j - 1]
            late = choose(s, f"late-{first[j]}-{signal}", actions)
            scores.append(int(first[j] == str(bit)) + 2 * (late == str(bit)))
        return scores

    plans = {
        s: [{"know-1": "1", "late-1-1": "1"} if j % 2 == 0 else {"late-0-1": "1"}]
        for j, s in enumerate(players)
    }
    return Episodes(players, [1, 1], run), plans


def main(out):
    out.mkdir(exist_ok=True)
    log = []

    def run(tag, fn, *args, **kwargs):
        row = fn(*args, **kwargs)
        answer = row.pop("result", None)
        row.update(
            tag=tag, rss_peak=getattr(psutil.Process().memory_info(), "peak_wset", None)
        )
        if answer:
            (out / (tag + ".json")).write_text(json.dumps(answer))
            row.update(gain=answer["max_gain"], arrival=answer["max_arrival_gain"])
            if "trace" in answer:
                row.update(
                    status_inner=answer["status"],
                    sizes=answer["trace"][-1].get(
                        "sizes", [1] * len(answer["players"])
                    ),
                    iterations=len(answer["trace"]),
                )
        log.append(row)
        (out / "cost.json").write_text(json.dumps(log, indent=2))
        print(
            tag,
            row["status"],
            row.get("status_inner"),
            round(row["elapsed"], 3),
            row["stats"].get("episodes"),
            row.get("reason"),
            flush=True,
        )
        return answer

    for n, h in [(3, 2), (3, 3), (6, 2), (12, 3), (24, 3), (6, 6), (6, 10)]:
        tag = f"ring-{n}-{h}"
        result = run(tag, search, ring(n, h), tolerance="0")
        if h <= 3:
            assert result and result["status"] == "verified"
        if result and result["status"] == "verified":
            assert result["max_gain"] == result["max_arrival_gain"] == "0"
    for key in [
        "nodes",
        "plans",
        "cells",
        "profiles",
        "entries",
        "cases",
        "responses",
        "depth",
        "seats",
        "infosets",
        "bits",
    ]:
        assert run("limit-" + key, search, ring(6, 2), limits={key: 1}) is None
    for n in (8, 24):
        game, lib = pairs(n)
        checked = run(
            f"pairs-audit-{n}", independent, game, lib, {s: ["1"] for s in lib}
        )
        assert checked["values"] == ["3", "5/2"] * (n // 2)
        assert checked["max_gain"] == checked["max_arrival_gain"] == "0"
        pure = run(f"pairs-pure-{n}", pure_search, game)
        assert pure["status"] == "verified" and pure["values"] == checked["values"]
        answer = run(f"pairs-search-{n}", search, game, tolerance="0")
        if n == 8:
            assert answer["values"] == checked["values"]
        else:
            assert answer is None and log[-1]["reason"].startswith("profiles")
    for rounds, status in [(1, "limit"), (20, "cycle")]:
        assert (
            run("pure-" + status, pure_search, ring(3, 2), rounds=rounds)["status"]
            == status
        )
    for n in (3, 8):
        game = contest(n)
        result = run(f"sdk-{n}", search, game, tolerance="0")
        assert result["values"] == ["29/4", "21/4", "3"] + ["5/2"] * (n - 3)
        assert result["status"] == "verified" and result["max_arrival_gain"] == "0"
        lib = result["library"]
        again = run(f"audit-{n}", audit, game, lib, result["support"])
        assert again["audit"] == result["audit"]
        if n == 3:
            marginals = {
                "a": ["0", "0", "3/4", "1/4"],
                "b": ["3/4", "1/4"],
                "c": ["0", "1"],
            }
            alone = run(f"alone-{n}", independent, game, lib, marginals)
            assert alone["gains"] == ["3/16", "3/16", "0"]


if __name__ == "__main__":
    main(Path(sys.argv[1]))
