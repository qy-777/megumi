"""Differential tests against explicit trees and full-strategy enumeration."""

import runpy
from fractions import Fraction as F
from pathlib import Path

import pytest
from megumi_methods import tree
from megumi_solve import dynamic
from megumi_solve import frontier as f

HERE = Path(__file__).parent
OLD = runpy.run_path(str(HERE / "test_dynamic.py"))


def expanded(menus, seat, plan):
    return {i: f.action(plan, i, opts) for i, opts in menus[seat].items()}


def compare(raw, lib, report, law):
    menus = OLD["_menus"](raw)
    full = {s: [expanded(menus, s, p) for p in plans] for s, plans in lib.items()}
    node = dynamic.audit(raw, full, law)
    for row in report["audit"]:
        row["plan"] = expanded(menus, row["player"], row["plan"])
    for check in (report, node):
        for row in check["audit"]:
            row["arrivals"].sort(key=lambda item: item["info"])
    for k, v in node.items():
        assert report[k] == v
    OLD["_check_all"](raw, full, {"support": law, **report})


@pytest.mark.parametrize("seed", range(12))
def test_chance(seed):
    raw = OLD["_random"](seed)

    def run(index, choose):
        root, late = divmod(index, 2)
        node = raw["root"]["chance"][root][1]
        while "payoffs" not in node:
            if "chance" in node:
                node = node["chance"][late][1]
            else:
                options = dict(node["actions"])
                node = options[choose(node["player"], node["info"], list(options))]
        return list(map(F, node["payoffs"]))

    episodes = f.Episodes(raw["players"], [1, 2, 3, 6], run)
    lib = {
        s: [{}, {i: opts[1] for i, opts in menu.items()}]
        for s, menu in OLD["_menus"](raw).items()
    }
    law = [
        {"profile": p, "probability": str(F(i, 6))}
        for i, p in enumerate([[0, 0, 0], [0, 1, 1], [1, 0, 1]], 1)
    ]
    report = f.audit(episodes, lib, law)["result"]
    compare(raw, lib, report, law)


def test_contest(monkeypatch):
    game = runpy.run_path(str(HERE.parent / "contest.py"))["game"]
    raw = tree(game)

    def forbidden(*args, **kwargs):
        pytest.fail("explicit tree requested")

    monkeypatch.setattr("megumi_methods.tree", forbidden)
    report = f.search(game, tolerance="0")["result"]
    assert report["status"] == "verified"
    assert report["default"] == "first"
    assert report["values"] == ["29/4", "21/4", "3"]
    assert report["trace"][1]["max_arrival_gain"] == "2"
    for row in report["trace"]:
        compare(raw, report["library"], row, row["support"])


LAW = [{"profile": [0, 0], "probability": "1"}]
LIB = {"a": [{}], "b": [{}]}
MENU = ["L", "R"]


def test_opponent_reacts_after_deviation():
    def run(_, choose):
        move = choose("a", "start", MENU)
        answer = choose("b", move, MENU)
        return [int(move == "R" and answer == "R"), 0]

    game = f.Episodes(["a", "b"], [1], run)
    lib = {"a": [{}], "b": [{"R": "R"}]}
    report = f.audit(game, lib, LAW)["result"]
    assert report["max_gain"] == "1" and report["audit"][0]["plan"] == {"start": "R"}
    assert f.audit(game, LIB, LAW)["result"]["max_gain"] == "0"


def test_rare_arrival():
    def run(i, choose):
        return [int(i == 1 and choose("a", "rare", MENU) == "R"), 0]

    game = f.Episodes(["a", "b"], [10**8 - 1, 1], run)
    report = f.search(game)["result"]
    assert (report["status"], report["max_gain"], report["max_arrival_gain"]) == (
        "verified",
        "1/100000000",
        "1",
    )
    assert f.search(game, tolerance="0", rounds=1)["result"]["status"] == "limit"
    assert f.search(game, tolerance="0")["result"]["max_arrival_gain"] == "0"


@pytest.mark.parametrize(
    "error", ["recall", "menu", "prefix", "duplicate", "illegal", "redundant"]
)
def test_reject(error):
    runs = []

    def run(i, choose):
        runs.append(i)
        choose(
            "a",
            str(len(runs)) if error == "prefix" else "x",
            MENU if not i or error != "menu" else MENU[::-1],
        )
        if error == "recall":
            choose("a", "forgot", MENU)
        return [0, 0]

    game = f.Episodes(["a", "b"], [1, 1], run)
    plans = {
        "duplicate": [{}, {}],
        "illegal": [{"x": "bad"}],
        "redundant": [{"x": "L"}],
    }.get(error, [{}])
    with pytest.raises(ValueError):
        f.audit(game, {"a": plans, "b": [{}]}, LAW)


def test_work_not_full_tree():
    game, lib = runpy.run_path(str(HERE.parent / "frontier_trial.py"))["pairs"](24)
    report = f.independent(game, lib, {s: ["1"] for s in lib})
    assert report["stats"]["episodes"] == 24 * 2 * 4
    assert report["result"]["gains"] == ["0"] * 24
    over = f.search(game, limits={"profiles": 32})
    assert over["status"] == "budget" and "result" not in over
    assert over["stats"]["profiles"] == 4096 and over["reason"] == "profiles exceeds 32"


def test_pure_and_cycle():
    demo = runpy.run_path(str(HERE.parent / "frontier_trial.py"))
    game, _ = demo["pairs"](24)
    answer = f.pure_search(game)["result"]
    assert answer["status"] == "verified" and len(answer["trace"]) == 3
    assert answer["values"] == ["3", "5/2"] * 12
    for row in answer["trace"]:
        review = f.independent(game, row["library"], {s: ["1"] for s in game.players})[
            "result"
        ]
        assert row["audit"] == review["audit"]
    loop = f.pure_search(demo["ring"](3, 2))["result"]
    assert loop["status"] == "cycle"
    following = loop["trace"][loop["cycle_to"]]["library"]
    for row in loop["audit"]:
        s = row["player"]
        assert following[s] == ([row["plan"]] if F(row["gain"]) else loop["library"][s])


def test_unseen_and_input():
    game = f.Episodes(["a", "b"], [1], lambda _i, _choose: [1, -1])
    lib = {"a": [{"unseen": "X"}], "b": [{}]}
    for solve in (f.search, f.pure_search):
        answer = solve(game, lib)["result"]
        assert answer["status"] == "unseen" and answer["unseen_input_infos"] == 1
    with pytest.raises(ValueError):
        f.independent(game, LIB, {"a": ["0"], "b": ["1"]})
    with pytest.raises(ValueError):
        f.audit(game, LIB, LAW + LAW)


def test_independent_gap_exceeds_bit_limit():
    from megumi_budget import measure

    def run(_, choose):
        return [[1, 0, F(6, 5)][int(choose("a", "q", ["0", "1", "2"]))], 0]

    game = f.Episodes(["a", "b"], [1], run)
    lib = {"a": [{}, {"q": "1"}], "b": [{}]}
    marginals = {"a": ["1/2", "1/2"], "b": ["1"]}
    raw = {
        "players": ["a", "b"],
        "root": {
            "player": "a",
            "info": "q",
            "actions": [
                [str(i), {"payoffs": [v, "0"]}] for i, v in enumerate(["1", "0", "6/5"])
            ],
        },
    }
    full = {"a": [{"q": "0"}, {"q": "1"}], "b": [{}]}
    for bits in [3, 4]:
        limits = {"bits": bits}
        for report in (
            f.independent(game, lib, marginals, limits=limits),
            measure(dynamic.independent, raw, full, marginals, limits=limits),
        ):
            assert report["stats"]["bits"] == 4
            if bits == 3:
                assert report["status"] == "budget" and "result" not in report
            else:
                assert report["result"]["gains"] == ["7/10", "0"]


def test_restricted_difference_before_float_conversion():
    def run(_, choose):
        return [F(1, 2) if choose("a", "x", MENU) == "L" else F(6, 5), 0]

    game = f.Episodes(["a", "b"], [1], run)
    report = f.search(game, {"a": [{}, {"x": "R"}], "b": [{}]}, limits={"bits": 3})
    assert report["status"] == "budget" and report["stats"]["bits"] == 4
    assert "constraints" in report["timings"] and "highs" not in report["timings"]
