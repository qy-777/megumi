"""Run from the preview root. The argument is trusted Python source."""

import json
import random
import runpy
import sys
from dataclasses import replace
from fractions import Fraction

from megumi_methods import play, tree
from megumi_solve import audit_behavior, sequence, solve, verify


def sample_policy(entries, rng):
    # Draw once at the start of play. This closure only needs one role's plan.
    plan = rng.choices(
        [e["plan"] for e in entries], weights=[e["probability"] for e in entries]
    )[0]
    return lambda view: plan[view["info"]]


def compare(game):
    general = tree(game)
    result = solve(general)
    print(json.dumps(result))
    print("gains", verify(general, result))
    profile = sequence(general, general_sum=True)
    print(
        "original utilities",
        audit_behavior(general, profile["behavior"], general_sum=True),
    )
    rng = random.Random(1234)
    policies = {
        s: sample_policy(entries, rng) for s, entries in result["strategies"].items()
    }
    print(
        "one plan pair by case",
        [play(game, policies, k)["payoffs"] for k in range(len(game.cases))],
    )

    # A separate question: the sender now minimizes the receiver's utility.
    def opposed(case, history):
        u = game.payoff(case, history)["receiver"]
        return {"sender": -u, "receiver": u}

    zero = tree(replace(game, payoff=opposed))
    mix = solve(zero, "lp")
    behavior = sequence(zero)
    print("zero sum", mix["values"], behavior["values"], behavior["gains"])
    verify(zero, mix)
    for x, y in zip(mix["values"], behavior["values"]):
        assert abs(x - float(Fraction(y))) <= 1e-7


if __name__ == "__main__":
    compare(runpy.run_path(sys.argv[1])["game"])
