from itertools import product
import pytest
from megumi_pure import pure, verify_pure


def simultaneous(n=6, choices=3, *, opposed=False, ties=False):
    branches = []
    for i, j in product(range(n), repeat=2):
        actions = []
        for a in range(choices):
            responses = []
            for b in range(choices):
                u = int(ties or a == b)
                v = -u if opposed else 2 * u
                responses.append([str(b), dict(payoffs=[str(u), str(v)])])
            actions.append([str(a), dict(player="B", info=str(j), actions=responses)])
        branches.append([1 + (i == j), dict(player="A", info=str(i), actions=actions)])
    return dict(players=["A", "B"], root=dict(chance=branches))


def test_full():
    g = simultaneous()
    ans = pure(g)
    assert ans["complete"]
    assert verify_pure(g, ans) == len(ans["solutions"]) == 153
    # Independent vectorized best responses for all 729 × 729 pairs.
    import numpy as np

    plans = np.asarray(list(product(range(3), repeat=6)))
    score = np.zeros((729, 729), dtype=int)
    for i, j in product(range(6), repeat=2):
        score += (1 + (i == j)) * (plans[:, i, None] == plans[None, :, j])
    xs, ys = np.where(
        (score == score.max(axis=0)) & (score == score.max(axis=1, keepdims=True))
    )
    expected = {(tuple(plans[x]), tuple(plans[y])) for x, y in zip(xs, ys)}
    actual = {
        tuple(tuple(map(int, sol["plans"][s].values())) for s in "AB")
        for sol in ans["solutions"]
    }
    assert actual == expected
    ans["solutions"].pop()
    with pytest.raises(ValueError, match="exhaustion"):
        verify_pure(g, ans)


def test_independent():
    # Cross-check the complete set with a small direct finite comparison.
    g = simultaneous(2, 2)
    answers = pure(g)
    plans = list(product(range(2), repeat=2))

    def score(x, y):
        return sum(
            (1 + (i == j)) * (x[i] == y[j]) for i, j in product(range(2), repeat=2)
        )

    expected = {
        (x, y)
        for x, y in product(plans, repeat=2)
        if all(score(x, y) >= max(score(z, y), score(x, z)) for z in plans)
    }
    actual = {
        tuple(tuple(map(int, sol["plans"][s].values())) for s in "AB")
        for sol in answers["solutions"]
    }
    assert actual == expected
    assert verify_pure(g, answers) == len(expected)


def test_stop_and_no_solution():
    g = simultaneous(1, 2, opposed=True)
    result = pure(g)
    assert result["complete"] and verify_pure(g, result) == 0
    g = simultaneous(2, 2, ties=True)
    result = pure(g, limit=3)
    assert result["status"] == "limit" and not result["complete"]
    assert verify_pure(g, result) == 3
    assert verify_pure(g, pure(g)) == 16
    result = pure(g, seconds=1e-9)
    assert result["status"] == "timeout" and not result["complete"]


def test_bad():
    g = simultaneous(1, 2)
    result = pure(g)
    result["solutions"][0]["plans"]["A"]["0"] = "x"
    with pytest.raises(ValueError):
        verify_pure(g, result)
    g["root"]["chance"][0][1]["actions"][0][1]["info"] = "peek"
    with pytest.raises(ValueError, match="observe"):
        pure(g)


def test_scoped_exhaustion():
    from megumi_pure import case_info

    g = simultaneous(5, 2, ties=True)
    assert pure(g)["status"] == "limit"  # 2**10 unconditional solutions
    groups = [[case_info(g, 5 * k + k, s) for s in "AB"] for k in range(5)]
    result = pure(g, equalities=groups)
    assert result["complete"] and verify_pure(g, result, equalities=groups) == 32
    with pytest.raises(ValueError):
        verify_pure(g, result)
    with pytest.raises(ValueError):
        verify_pure(g, result, equalities=groups[:-1])
    with pytest.raises(ValueError):
        verify_pure(g, pure(g, limit=1), equalities=groups)
    result["solutions"].pop()
    with pytest.raises(ValueError, match="exhaustion"):
        verify_pure(g, result, equalities=groups)
    plan = result["solutions"][0]["plans"]["A"]
    plan["0"] = str(1 - int(plan["0"]))
    with pytest.raises(ValueError, match="scope"):
        verify_pure(g, result, equalities=groups)


def test_unrestricted_deviation():
    g = simultaneous(2, 2)
    # Each A type strictly prefers a different action. Tying them cannot
    # convert a profitable unilateral change into a Nash equilibrium.
    for _, first in g["root"]["chance"]:
        for a, second in first["actions"]:
            for _, terminal in second["actions"]:
                terminal["payoffs"] = [str(int(a == first["info"])), "0"]
    groups = [[["A", "0"], ["A", "1"]]]
    result = pure(g, equalities=groups)
    assert result["complete"] and verify_pure(g, result, equalities=groups) == 0
    assert len(pure(g)["solutions"]) == 4
    with pytest.raises(ValueError):
        pure(g, equalities=[[["A", "0"], ["A", "unknown"]]])
    g = simultaneous(1, 2)
    g["root"]["chance"][0][1]["actions"][0][0] = "other"
    with pytest.raises(ValueError, match="different action"):
        pure(g, equalities=[[["A", "0"], ["B", "0"]]])
