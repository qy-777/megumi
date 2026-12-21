"""Independent full-plan enumeration directly on the raw tree."""

import runpy
from fractions import Fraction as F
from itertools import product
from pathlib import Path
from random import Random

import pytest
from megumi_budget import measure
from megumi_methods import tree
from megumi_solve.dynamic import audit, independent, search


def _menus(game):
    menus = {s: {} for s in game["players"]}

    def visit(node):
        if "payoffs" in node:
            return
        if "player" in node:
            menus[node["player"]][node["info"]] = [a for a, _ in node["actions"]]
        for _, child in node.get("actions", node.get("chance")):
            visit(child)

    visit(game["root"])
    return menus


def _plans(menu):
    return [
        dict(zip(menu, actions, strict=True)) for actions in product(*menu.values())
    ]


def _outcomes(node, policies, mass, path):
    if "payoffs" in node:
        yield mass, list(map(F, node["payoffs"])), path
    elif "chance" in node:
        total = sum(w for w, _ in node["chance"])
        for w, child in node["chance"]:
            yield from _outcomes(child, policies, mass * F(w, total), path)
    else:
        s, i = node["player"], node["info"]
        yield from _outcomes(
            dict(node["actions"])[policies[s][i]], policies, mass, path + [(s, i)]
        )


def _check_all(game, library, report):
    seats = game["players"]
    menus = _menus(game)
    for k, s in enumerate(seats):
        expected = F()
        for r in {p["profile"][k] for p in report["support"]}:
            (row,) = [
                v
                for v in report["audit"]
                if v["player"] == s and v["recommendation"] == r
            ]
            group = [p for p in report["support"] if p["profile"][k] == r]
            mass = sum(F(p["probability"]) for p in group)
            assert mass == F(row["mass"])

            def evaluate(plan, group=group, s=s, k=k):
                outcomes = []
                for p in group:
                    profile = {
                        t: library[t][j]
                        for t, j in zip(seats, p["profile"], strict=True)
                    }
                    profile[s] = plan
                    outcomes.extend(
                        _outcomes(game["root"], profile, F(p["probability"]), [])
                    )
                value = sum(w * u[k] for w, u, _ in outcomes)
                sets = {i for _, _, path in outcomes for t, i in path if t == s}
                cond = {}
                for i in sets:
                    hits = [(w, u[k]) for w, u, path in outcomes if (s, i) in path]
                    prob = sum(w for w, _ in hits)
                    cond[i] = (prob, sum(w * u for w, u in hits) / prob)
                return value, cond

            base, sets = evaluate(library[s][r])
            scores = [evaluate(plan) for plan in _plans(menus[s])]
            optimum = max(v for v, _ in scores)
            assert optimum == evaluate(row["plan"])[0]
            assert [base / mass, optimum / mass, (optimum - base) / mass] == [
                F(row[key]) for key in ("base", "best", "gain")
            ]
            expected += base
            assert set(sets) == {arrival["info"] for arrival in row["arrivals"]}
            for arrival in row["arrivals"]:
                i = arrival["info"]
                prob, old = sets[i]
                new = max(cond[i][1] for _, cond in scores if i in cond)
                assert [prob / mass, old, new, new - old] == [
                    F(arrival[key]) for key in ("reach", "base", "best", "gain")
                ]
        assert expected == F(report["values"][k])


def _random(seed):
    rng = Random(seed)

    def action(player, info, child):
        return {
            "player": player,
            "info": info,
            "actions": [[str(a), child(a)] for a in range(2)],
        }

    def terminal(_):
        return {"payoffs": [str(rng.randrange(-5, 6)) for _ in range(3)]}

    def branch(t):
        return action(
            "a",
            "start",
            lambda x: action(
                "b",
                str(t),
                lambda y: action(
                    "c",
                    "fixed",
                    lambda z: {
                        "chance": [
                            [1, terminal(z)],
                            [2, action("a", f"{x}:{y}", terminal)],
                        ]
                    },
                ),
            ),
        )

    return {
        "players": list("abc"),
        "root": {"chance": [[1, branch(0)], [3, branch(1)]]},
    }


@pytest.mark.parametrize("seed", range(12))
def test_correlated(seed):
    game = _random(seed)
    library = {
        s: _plans(m)[:: max(1, len(_plans(m)) - 1)] for s, m in _menus(game).items()
    }
    support = [
        {"profile": p, "probability": str(F(i, 6))}
        for i, p in enumerate([[0, 0, 0], [0, 1, 1], [1, 0, 1]], 1)
    ]
    _check_all(game, library, {"support": support, **audit(game, library, support)})


def test_sdk():
    game = tree(runpy.run_path(str(Path(__file__).parents[1] / "contest.py"))["game"])
    report = search(game)
    assert report["status"] == "verified"
    assert report["values"] == ["29/4", "21/4", "3"]
    assert report["max_gain"] == report["max_arrival_gain"] == "0"
    library = report["library"]
    for item in report["trace"]:
        _check_all(game, library, item)
    mid = report["trace"][1]
    assert (mid["restricted_gain"], mid["max_gain"], mid["max_arrival_gain"]) == (
        "0",
        "1",
        "2",
    )
    marginals = {
        s: [
            str(
                sum(
                    F(p["probability"])
                    for p in report["support"]
                    if p["profile"][k] == j
                )
            )
            for j in range(len(library[s]))
        ]
        for k, s in enumerate(game["players"])
    }
    alone = independent(game, library, marginals)
    _check_all(game, library, alone)
    assert alone["gains"] == ["3/16", "3/16", "0"]
    assert search(game, rounds=1)["status"] == "limit"
    assert measure(search, game, limits={"cells": 1})["status"] == "budget"


def test_forgetting():
    game = _random(1)

    def corrupt(node):
        if node.get("player") == "a" and node["info"] != "start":
            node["info"] = "forgot"
        for _, child in node.get("actions", node.get("chance", [])):
            corrupt(child)

    corrupt(game["root"])
    with pytest.raises(ValueError, match="recall"):
        search(game)


def test_hidden():
    def branch(t):
        return [
            1,
            {
                "player": "a",
                "info": "same",
                "actions": [
                    [str(a), {"payoffs": [str(int(t == a)), "0", "0"]}]
                    for a in range(2)
                ],
            },
        ]

    game = {"players": list("abc"), "root": {"chance": [branch(0), branch(1)]}}
    report = search(game)
    assert report["values"] == ["1/2", "0", "0"]
    assert report["max_gain"] == "0"
    for support in (
        [],
        report["support"] * 2,
        [{"profile": [0, 0, 0], "probability": "1/2"}],
    ):
        with pytest.raises(ValueError):
            audit(game, report["library"], support)
    with pytest.raises(ValueError):
        independent(game, report["library"], {"a": ["2"], "b": ["1"], "c": ["1"]})
    report["library"]["a"][0]["same"] = "peek"
    with pytest.raises(ValueError, match="illegal"):
        audit(game, report["library"], report["support"])


def test_rare_arrival():
    game = {
        "players": list("abc"),
        "root": {
            "chance": [
                [10**8 - 1, {"payoffs": ["0"] * 3}],
                [
                    1,
                    {
                        "player": "c",
                        "info": "rare",
                        "actions": [
                            ["x", {"payoffs": ["0"] * 3}],
                            ["y", {"payoffs": ["0", "0", "1"]}],
                        ],
                    },
                ],
            ]
        },
    }
    report = search(game)
    assert report["max_gain"] == "1/100000000"
    assert report["max_arrival_gain"] == "1"
    assert search(game, tolerance="0")["max_arrival_gain"] == "0"


def test_joint_opponents():
    # a bets on whether b and c agree. Each opponent's marginal is fair.
    def choose(s, child):
        return {
            "player": s,
            "info": "same",
            "actions": [[str(i), child(i)] for i in range(2)],
        }

    game = {
        "players": list("abc"),
        "root": choose(
            "a",
            lambda a: choose(
                "b",
                lambda b: choose(
                    "c", lambda c: {"payoffs": [str(int(a == (b == c))), "0", "0"]}
                ),
            ),
        ),
    }
    library = {s: [{"same": "0"}, {"same": "1"}] for s in "abc"}
    support = [{"profile": [0, i, i], "probability": "1/2"} for i in range(2)]
    assert audit(game, library, support)["max_gain"] == "1"
    margins = {"a": ["1", "0"], "b": ["1/2", "1/2"], "c": ["1/2", "1/2"]}
    assert independent(game, library, margins)["max_gain"] == "0"


@pytest.mark.parametrize("sign", [-1, 0, 1])
def test_tolerance_before_rounding(sign):
    gap = F(1, 10**7) + F(sign, 10**25)
    game = {
        "players": list("abc"),
        "root": {
            "player": "a",
            "info": "only",
            "actions": [
                ["x", {"payoffs": ["999999", "0", "0"]}],
                ["y", {"payoffs": [str(999999 + gap), "0", "0"]}],
            ],
        },
    }
    result = search(game, rounds=1)
    assert F(result["max_gain"]) == gap
    assert result["status"] == ("limit" if sign > 0 else "verified")
