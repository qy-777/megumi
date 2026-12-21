import runpy
from fractions import Fraction as F
from pathlib import Path

import pytest
from megumi_solve.dynamic import audit, search

example = runpy.run_path(str(Path(__file__).parents[1] / "check_arrivals.py"))


@pytest.mark.parametrize("d", [-1, 0, 1])
def test_rare_threshold(d):
    tree = example["rare_game"](d)
    result = search(tree, rounds=1)
    assert result["status"] == ("limit" if d == 1 else "verified")
    assert F(result["max_gain"]) == F(1, 10**7) + F(d, 10**25)
    assert F(result["max_arrival_gain"]) == 10 + F(d, 10**17)
    # A stored summary cannot conceal the deviation from a fresh tree audit.
    result["max_arrival_gain"] = "0"
    row = example["check"](tree, result)
    assert row["opening_ok"] == (d <= 0)
    assert not row["accepted"] and not row["arrival_ok"]
    (hit,) = row["violations"]
    assert hit["info"] == "i" and hit["reach"] == "1/100000000"
    assert F(hit["gain"]) == 10 + F(d, 10**17)
    strict = example["check"](tree, search(tree, tolerance="0"), F(0), F(0))
    assert strict["accepted"] and not strict["violations"]


def test_explicit_singleton():
    game = {
        "players": ["x", "y"],
        "root": {
            "player": "x",
            "info": "mandatory",
            "actions": [["only", {"payoffs": ["1", "0"]}]],
        },
    }
    result = search(game)
    assert result["library"] == {"x": [{"mandatory": "only"}], "y": [{}]}
    assert audit(game, result["library"], result["support"])["values"] == ["1", "0"]
    with pytest.raises(ValueError, match="missing information set"):
        audit(game, {"x": [{}], "y": [{}]}, result["support"])
