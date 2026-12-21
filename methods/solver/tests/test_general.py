from copy import deepcopy
from fractions import Fraction as F
from itertools import product
from types import SimpleNamespace

import pytest

import megumi_solve as solver
from megumi_budget import measure


def grid(n=1, zero=False):
    """Hidden matching game. Unique mix for n=1. A sees the type, B does not."""
    cases = []
    for i in range(n):
        rows = []
        for x in "LR":
            cols = []
            for y in "LR":
                u = 2 if x == y == "L" else int(x == y)
                v = -u if zero else (0 if x == y else (3 if x == "L" else 1))
                cols.append([y, dict(payoffs=[str(u), str(v)])])
            rows.append([x, dict(player="B", info="?", actions=cols)])
        cases.append([1 + i, dict(player="A", info=str(i), actions=rows)])
    return dict(players=["A", "B"], root=dict(chance=cases))


def blind():
    return dict(
        players=["A", "B"],
        root=dict(
            player="B",
            info="?",
            actions=[["L", dict(payoffs=["0", "0"])], ["R", dict(payoffs=["0", "1"])]],
        ),
    )


def test_second_gain_and_true_solution():
    game = blind()
    left = {"A": {}, "B": {"?": {"L": "1", "R": "0"}}}
    report = solver.audit_behavior(game, left, general_sum=True)
    assert report["gains"] == [0, 1] and not report["passed"]
    right = solver.sequence(game, general_sum=True)
    assert right["values"] == ["0", "1"]
    assert solver.verify_sequence(game, right, general_sum=True) == [0, 0]
    with pytest.raises(ValueError, match="zero-sum"):
        solver.verify_sequence(game, right)
    with pytest.raises(ValueError, match="claims"):
        solver.verify_sequence(game, dict(right, values=["0", "0"]), general_sum=True)
    with pytest.raises(ValueError, match="deviation"):
        solver.verify_sequence(game, dict(right, behavior=left), general_sum=True)


def exhaustive(game, behavior):
    """Independent complete deviations on the input tree, keeping both original utilities."""

    def pay(node, override, k):
        if "payoffs" in node:
            return F(node["payoffs"][k])
        if "chance" in node:
            return sum(
                w * pay(child, override, k) for w, child in node["chance"]
            ) / sum(w for w, _ in node["chance"])
        s, i = node["player"], node["info"]
        if s in override:
            return pay(dict(node["actions"])[override[s][i]], override, k)
        return sum(
            F(behavior[s][i][a]) * pay(child, override, k)
            for a, child in node["actions"]
        )

    for k, seat in enumerate(game["players"]):
        menu = behavior[seat]
        baseline = pay(game["root"], {}, k)
        best = max(
            pay(game["root"], {seat: dict(zip(menu, actions))}, k)
            for actions in product(*menu.values())
        )
        yield baseline, best - baseline


def test_mixed_and_plan_comparison():
    game = grid()
    seq = solver.sequence(game, general_sum=True)
    assert seq["values"] == ["2/3", "3/4"]
    assert seq["behavior"]["A"]["0"]["L"] == "1/4"
    assert seq["behavior"]["B"]["?"]["L"] == "1/3"
    mix = solver.solve(game)
    assert solver.verify(game, mix) == pytest.approx([0, 0])
    assert mix["values"] == pytest.approx([2 / 3, 3 / 4])


@pytest.mark.parametrize("n", [1, 2, 3])
def test_against_complete_deviations(n):
    game = grid(n)
    # Same player can quit or reach a second information set after continuing.
    game["root"] = dict(
        player="A",
        info="start",
        actions=[["go", game["root"]], ["quit", dict(payoffs=["0", "4"])]],
    )
    result = solver.sequence(game, general_sum=True)
    baseline = result["behavior"]
    trial = deepcopy(baseline)
    trial["A"]["start"] = {"go": "0", "quit": "1"}
    trial["B"]["?"] = {"L": "1", "R": "0"}
    for behavior in (baseline, trial):
        audit = solver.audit_behavior(game, behavior, general_sum=True)
        values, gains = zip(*exhaustive(game, behavior))
        assert audit["values"] == list(map(str, values))
        assert audit["gains"] == pytest.approx(list(map(float, gains)))
        assert audit["mass_error"] == [0, 0]
        assert max(audit["flow_error"]) <= solver.TOL
    assert audit["gains"] == [2, 0]


def test_large_no_matrix(monkeypatch):
    game = grid(32)
    assert measure(solver.solve, game)["status"] == "budget"
    monkeypatch.setattr(
        solver, "_matrix", lambda *a: pytest.fail("strategic expansion")
    )
    report = measure(solver.sequence, game, general_sum=True, limits=dict(plans=1))
    assert report["stats"]["plans_0"] == 2**32
    assert report["stats"]["sequences_0"] == 65
    assert report["result"]["values"] == ["2/3", "3/4"]


def test_empty_and_multiple_candidates(monkeypatch):
    import pygambit as gb

    original = gb.nash.lcp_solve

    def stub(*args, **kwargs):
        return SimpleNamespace(use_strategic=False, equilibria=[])

    monkeypatch.setattr(gb.nash, "lcp_solve", stub)
    with pytest.raises(ValueError, match="no verified"):
        solver.sequence(grid(), general_sum=True)

    def multiple(*args, **kwargs):
        computed = original(*args, **kwargs)
        return SimpleNamespace(
            use_strategic=False,
            equilibria=[dict.fromkeys(args[0].actions, 0), *computed.equilibria],
        )

    monkeypatch.setattr(gb.nash, "lcp_solve", multiple)
    assert (
        measure(solver.sequence, grid(), general_sum=True)["stats"]["candidates"] == 2
    )


def test_preallocation_guards(monkeypatch):
    import pygambit as gb

    def forbidden(*a, **kw):
        pytest.fail("solver or matrix reached")

    monkeypatch.setattr(gb.nash, "lcp_solve", forbidden)
    monkeypatch.setattr(solver, "_evaluate", forbidden)
    for f in [solver.sequence, solver.solve]:
        for key in ["nodes", "depth", "bits", "cells", "infosets"]:
            report = measure(f, grid(zero=True), limits={key: 1})
            assert report["status"] == "budget" and key in report["reason"]
            assert not {"gambit_build", "matrix"}.intersection(report["timings"])
    with pytest.raises(ValueError, match="bad budget"):
        measure(solver.solve, grid(), limits={"second": 0})


def threshold(n=109, delta=F(41, 400000000)):
    cases = []
    behavior = {"A": {}, "B": {}}
    for i in range(n):
        behavior["A"][str(i)] = {"a": "1", "b": "0"}
        cases.append(
            [
                1,
                dict(
                    player="A",
                    info=str(i),
                    actions=[
                        ["a", dict(payoffs=["999999", "0"])],
                        ["b", dict(payoffs=[str(999999 + delta), "0"])],
                    ],
                ),
            ]
        )
    return dict(players=["A", "B"], root=dict(chance=cases)), behavior


def test_large_baseline_threshold():
    game, behavior = threshold()
    audit = solver.audit_behavior(game, behavior, general_sum=True)
    assert not audit["passed"], audit["gains"]
    assert audit["exact_gains"] == ["41/400000000", "0"]
    with pytest.raises(ValueError, match="deviation"):
        solver.verify_sequence(
            game,
            dict(
                players=["A", "B"],
                behavior=behavior,
                values=["999999", "0"],
                gains=[0, 0],
            ),
            general_sum=True,
        )


@pytest.mark.parametrize("extra", [-1, 0, 1])
def test_sub_float_threshold(extra):
    delta = F(1, 10**7) + F(extra, 10**25)
    game, behavior = threshold(1, delta)
    audit = solver.audit_behavior(game, behavior, general_sum=True)
    assert audit["passed"] == (extra <= 0)
    assert audit["exact_gains"][0] == str(delta)
    claim = dict(
        players=["A", "B"],
        method="support",
        values=[999999, 0],
        gains=[1e-7, 0],
        strategies={
            "A": [dict(plan={"0": "a"}, probability=1)],
            "B": [dict(plan={}, probability=1)],
        },
    )
    if extra > 0:
        with pytest.raises(ValueError, match="profitable"):
            solver.verify(game, claim)
    else:
        assert solver.verify(game, claim) == [1e-7, 0]


@pytest.mark.parametrize("bad", [0, float("nan"), float("inf")])
def test_lp_objective_tamper(monkeypatch, bad):
    import scipy.optimize

    original = scipy.optimize.linprog

    def corrupt(*args, **kwargs):
        result = original(*args, **kwargs)
        result.fun = bad
        return result

    monkeypatch.setattr(scipy.optimize, "linprog", corrupt)
    with pytest.raises(ValueError, match="response"):
        solver.audit_behavior(
            blind(), {"A": {}, "B": {"?": {"L": "1", "R": "0"}}}, general_sum=True
        )
