import pytest

from megumi_solve import sequence, solve, verify


def leaf(u):
    return dict(payoffs=[str(u), str(-u)])


def coins(n=1, observed=False):
    cases = []
    for k in range(n):
        responses = []
        for x in "HT":
            actions = [[y, leaf(1 if y == x else -1)] for y in "HT"]
            responses.append(
                [x, dict(player="B", info=x if observed else "blind", actions=actions)]
            )
        cases.append([1, dict(player="A", info=str(k), actions=responses)])
    return dict(players=["A", "B"], root=dict(chance=cases))


def test_coins():
    game = coins()
    for method in ["lp", "support"]:
        result = solve(game, method)
        assert verify(game, result) == [0, 0]
        assert result["values"] == [0, 0]
    assert solve(coins(observed=True), "lp")["values"] == [-1, 1]
    assert sequence(game)["behavior"]["B"]["blind"] == {"H": "1/2", "T": "1/2"}
    assert sequence(coins(observed=True))["values"] == ["-1", "1"]


def test_large():
    game = coins(32)
    with pytest.raises(ValueError, match="budget"):
        solve(game, "lp")
    assert sequence(game)["values"] == ["0", "0"]


def test_weighted_prior_and_beliefs():
    def guess(i, answer):
        return dict(
            player="B",
            info=i,
            actions=[[x, leaf(-1 if x == answer else 1)] for x in "HT"],
        )

    game = dict(
        players=["A", "B"],
        root=dict(chance=[[1, guess("blind", "H")], [2, guess("blind", "T")]]),
    )
    assert solve(game, "lp")["values"] == pytest.approx([-1 / 3, 1 / 3])
    assert sequence(game)["values"] == ["-1/3", "1/3"]
    game["root"]["chance"][0][1]["info"] = "visible"
    assert sequence(game)["values"] == ["-1", "1"]


def test_bad_tree_and_bounds():
    game = coins()
    actions = game["root"]["chance"][0][1]["actions"]
    actions[0][1]["actions"][0][0] = "none"
    with pytest.raises(ValueError, match="menu"):
        solve(game)
    actions[0][1]["actions"][0][0] = "H"
    for _, node in actions:
        node["player"] = "A"
    with pytest.raises(ValueError, match="recall"):
        sequence(game)
    with pytest.raises(ValueError, match="budget"):
        solve(coins(3))
    with pytest.raises(ValueError, match="budget"):
        sequence(coins(150))
    with pytest.raises(ValueError):
        solve(dict(players=["A", "B", "C"], root={}))
    game = coins()
    game["root"]["chance"][0][0] = 0
    with pytest.raises(ValueError):
        solve(game)


def test_certificate():
    game = coins()
    result = solve(game)
    result["values"][0] = 2
    with pytest.raises(ValueError):
        verify(game, result)
    result["values"][0] = 0
    result["strategies"]["A"] = [{"plan": {"0": "H"}, "probability": 1}]
    result["gains"] = [0, 1]
    with pytest.raises(ValueError, match="profitable"):
        verify(game, result)
    result["strategies"]["A"][0]["plan"]["0"] = "X"
    with pytest.raises(ValueError):
        verify(game, result)


def test_general_sum():
    game = coins()
    for x, node in game["root"]["chance"][0][1]["actions"]:
        for y, terminal in node["actions"]:
            terminal["payoffs"] = (
                (["2", "1"] if x == "H" else ["1", "2"]) if x == y else ["0", "0"]
            )
    assert verify(game, solve(game)) == [0, 0]
    with pytest.raises(ValueError, match="zero-sum"):
        solve(game, "lp")
    with pytest.raises(ValueError, match="zero-sum"):
        sequence(game)


def test_behavior_submission():
    from megumi_solve import verify_sequence

    g = coins(32)
    result = sequence(g)
    assert verify_sequence(g, result) == [0, 0]
    result["behavior"]["B"]["blind"] = {"H": "1", "T": "0"}
    with pytest.raises(ValueError, match="deviation"):
        verify_sequence(g, result)
    result["behavior"]["B"]["blind"] = {"H": "0", "T": "0"}
    with pytest.raises(ValueError, match="mass"):
        verify_sequence(g, result)


def test_oversize_utility():
    game = dict(players=["A", "B"], root=leaf(10**16))
    with pytest.raises(ValueError, match="out of range"):
        solve(game)
