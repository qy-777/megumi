"""Independent finite normal form and deliberate misspecifications."""

from fractions import Fraction
from itertools import product
from random import Random

import pytest
from megumi_graph import audit, solve


def payoff(game, plan):
    """Plain mixed-radix lookup, no local incentive decomposition."""
    actions = game["actions"]
    totals = dict.fromkeys(actions, Fraction())
    mass = 0
    for case in game["cases"]:
        mass += case["weight"]
        for factor in case["factors"]:
            idx = 0
            for p in factor["scope"]:
                action = plan[p][case["types"][p]]
                idx = idx * len(actions[p]) + actions[p].index(action)
            totals[factor["owner"]] += case["weight"] * Fraction(factor["values"][idx])
    return {p: u / mass for p, u in totals.items()}


def exhaustive(game, all_audits=False):
    players = list(game["actions"])
    menus = []
    for p in players:
        types = sorted({c["types"][p] for c in game["cases"]})
        menus.append(
            [
                dict(zip(types, plan))
                for plan in product(game["actions"][p], repeat=len(types))
            ]
        )
    values = {
        index: payoff(game, {p: menu[i] for p, menu, i in zip(players, menus, index)})
        for index in product(*(range(len(menu)) for menu in menus))
    }
    welfare = []
    for idx, u in values.items():
        gains = {
            p: max(
                values[(*idx[:k], j, *idx[k + 1 :])][p] for j in range(len(menus[k]))
            )
            - u[p]
            for k, p in enumerate(players)
        }
        if max(gains.values()) == 0:
            welfare.append(sum(u.values()))
        if all_audits:
            plan = {p: menu[i] for p, menu, i in zip(players, menus, idx)}
            check = audit(game, plan)["result"]
            assert check["gains"] == {p: str(x) for p, x in gains.items()}
            assert check["max_gain"] == str(max(gains.values()))
            for p in players:
                response = {**plan, p: check["best_responses"][p]}
                assert payoff(game, response)[p] == u[p] + gains[p]
    ans = solve(game)["result"]
    assert ans["count"] == len(welfare)
    for which, op in [("min", min), ("max", max)]:
        if not welfare:
            assert ans[which] is None
            continue
        witness = ans[which]
        assert witness["welfare"] == str(op(welfare))
        assert witness["max_gain"] == "0"
        assert witness["values"] == {
            p: str(v) for p, v in payoff(game, witness["profile"]).items()
        }
        assert audit(game, witness["profile"])["result"] == witness
    return ans


def factor(owner, scope, values):
    return {"owner": owner, "scope": list(scope), "values": values}


@pytest.mark.parametrize("seed", range(30))
def test_asymmetric(seed):
    rng = Random(seed)
    acts = {"a": list("01"), "b": list("xyz"), "c": list("UV"), "d": ["uk"]}
    cases = []
    for k in range(4):
        factors = []
        for p in acts:
            for _ in range(rng.randrange(3)):
                scope = rng.sample(list(acts), rng.randrange(5))
                values = [
                    str(Fraction(rng.randint(-5, 5), rng.randint(1, 6)))
                    for _ in product(*(acts[q] for q in scope))
                ]
                factors.append(factor(p, scope, values))
        cases.append(
            {
                "weight": k + 1,
                "types": {"a": str(k // 2), "b": str(int(k == 0)), "c": "-", "d": "-"},
                "factors": factors,
            }
        )
    exhaustive({"actions": acts, "edges": [], "cases": cases}, seed < 3)


def two_player():
    return {
        "actions": {"a": ["0", "1"], "b": ["0", "1"]},
        "edges": [],
        "cases": [
            {
                "weight": 1,
                "types": {"a": "?", "b": "?"},
                "factors": [
                    factor("a", "ab", [1, 0, 0, 1]),
                    factor("b", "ba", [0, 1, 1, 0]),
                ],
            }
        ],
    }


def test_hidden_incentives():
    game = two_player()
    result = exhaustive(game, True)
    assert result["count"] == 0
    assert result["structure"]["off_network"] == [["a", "b"]]
    stripped = two_player()
    stripped["cases"][0]["factors"] = []
    wrong = exhaustive(stripped, True)
    assert wrong["count"] == 4
    assert audit(game, wrong["min"]["profile"])["result"]["max_gain"] == "1"


def test_joint_signal():
    def signal(pairs):
        return {
            "actions": {"a": list("01"), "b": list("01")},
            "edges": [["a", "b"]],
            "cases": [
                {
                    "state": x + y,
                    "weight": 1,
                    "types": {"a": x, "b": y},
                    "factors": [
                        factor("a", "ab", [1, 0, 0, 1]),
                        factor("b", "b", [int(y == "0"), int(y == "1")]),
                    ],
                }
                for x, y in pairs
            ],
        }

    g = signal(["00", "11"])
    independent = signal(["00", "01", "10", "11"])
    right = exhaustive(g, True)
    wrong = exhaustive(independent, True)
    assert (right["count"], right["min"]["welfare"]) == (1, "2")
    assert (wrong["count"], wrong["max"]["welfare"]) == (4, "3/2")
    report = audit(g, {"a": {"0": "1", "1": "0"}, "b": {"0": "0", "1": "1"}})["result"]
    assert report["gains"]["a"] == "1"
    assert report["interim"]["a"]["0"] == {
        "probability": "1/2",
        "gains": {"0": "1", "1": "0"},
    }


def test_owner_free_and_broadcast():
    g = two_player()
    g["actions"]["c"] = list("01")
    c = g["cases"][0]
    c["types"]["c"] = "?"
    c["factors"] = [
        factor("a", "", ["-1/2"]),
        factor("a", "bc", [3, 1, 1, 3]),
        factor("b", "ab", [1, 0, 0, 1]),
        factor("c", "ac", [1, 0, 0, 1]),
    ]
    r = exhaustive(g, True)
    assert r["count"] == 2 and r["max"]["welfare"] == "9/2"
    assert r["structure"]["incentive_scopes"] == [[0], [0, 1], [0, 2]]
    assert r["structure"]["width"] == 2


@pytest.mark.parametrize(
    "limits",
    [{"seconds": 1e-12}, {"cells": 2}, {"steps": 3}, {"infosets": 1}, {"bits": 1}],
)
def test_limits(limits):
    g = two_player()
    g["cases"][0]["factors"][0]["values"] = [1, -1, -1, 1]
    ans = solve(g, limits=limits)
    assert ans["status"] == "budget" and "result" not in ans
    assert ans["stats"][next(iter(limits))] > next(iter(limits.values()))


def test_width_after_fill():
    g = two_player()
    g["actions"]["c"] = list("01")
    c = g["cases"][0]
    c["types"]["c"] = "?"
    c["factors"] = [factor(p, p + q, [1, 0, 0, 1]) for p, q in zip("abc", "bca")]
    row = solve(g, limits={"width": 1})
    assert row["status"] == "budget" and row["stats"]["width"] == 2
    profile = {"a": {"?": "1"}, "b": {"?": "1"}, "c": {"?": "0"}}
    assert audit(g, profile, limits={"width": 1})["result"]["max_gain"] == "1"


def test_many_ties():
    acts = {str(i): list("01") for i in range(500)}
    g = {
        "actions": acts,
        "edges": [],
        "cases": [{"weight": 1, "types": dict.fromkeys(acts, "-"), "factors": []}],
    }
    assert solve(g)["result"]["count"] == 2**500
    row = solve(g, limits={"bits": 499})
    assert row["status"] == "budget" and row["stats"]["bits"] == 500


@pytest.mark.parametrize(
    "change",
    [
        lambda c: c.update(weight=True),
        lambda c: c.update(weight=0),
        lambda c: c.update(unknown=1),
        lambda c: c["types"].pop("a"),
        lambda c: c["factors"][0].update(scope=["a", "a"]),
        lambda c: c["factors"][0].update(owner="x"),
        lambda c: c["factors"][0].update(values=[1]),
        lambda c: c["factors"][0].update(values=[1, 2, 3, 1.1]),
        lambda c: c["factors"][0].update(values=[1, 2, 3, "1/0"]),
        lambda c: c["factors"][0].update(values=[1, 2, 3, "1e9999999999"]),
    ],
)
def test_invalid(change):
    game = two_player()
    change(game["cases"][0])
    with pytest.raises(ValueError):
        solve(game)


def test_extra_information():
    with pytest.raises(ValueError):
        audit(two_player(), {"a": {"?": "1", "secret": "0"}, "b": {"?": "1"}})
    with pytest.raises(ValueError):
        solve(two_player(), limits={"cells": True})


def test_bag_budget_before_rows(monkeypatch):
    import megumi_graph

    real_product = product

    def guarded(*domains):
        # Each original factor has two inputs. A three-variable bag would
        # require a call with three domains if visited prematurely.
        assert len(domains) <= 2
        return real_product(*domains)

    g = two_player()
    g["actions"]["c"] = list("01")
    c = g["cases"][0]
    c["types"]["c"] = "?"
    c["factors"] = [factor(p, p + q, [1, 0, 0, 1]) for p, q in zip("abc", "bca")]
    monkeypatch.setattr(megumi_graph, "product", guarded)
    row = solve(g, limits={"steps": 100})
    assert row["status"] == "budget" and "result" not in row
    assert row["stats"]["width"] == 2


def test_unormalized_gain_bits():
    g = two_player()
    g["cases"][0]["factors"] = [factor("a", "a", ["-1/2", "1/3"])]
    row = audit(g, {"a": {"?": "0"}, "b": {"?": "1"}}, limits={"bits": 2})
    assert row["status"] == "budget" and row["stats"]["bits"] == 3
