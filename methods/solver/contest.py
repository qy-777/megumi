"""A simultaneous contest and private forecast, with every SDK plan."""

import json
import sys
from pathlib import Path

from megumi_methods import Case, Game, Scope, preflight, tree

from megumi import World


def payoff(case, history):
    def active(step, seat):
        return history[step].actions["abc".index(seat)] == "push"

    a, b, c = [active(0, seat) for seat in "abc"]
    return {
        "a": ((6, 2), (7, 0))[a][b] + 2 * (active(1, "a") == case.state),
        "b": ((6, 2), (7, 0))[b][a] - active(1, "b"),
        "c": 3 * (c == case.state) - active(1, "c"),
    }


world = World.from_yaml(Path(__file__).with_suffix(".yaml").read_text("utf-8"))
cases = [Case(1, 0, {"c": i}, state=i, kind=str(i)) for i in range(2)]
game = Game(
    world,
    cases,
    payoff,
    scope=Scope({"0": 1, "1": 1}, "finite-seeds", "perfect-recall"),
)

if __name__ == "__main__":
    out = Path(sys.argv[1])
    for name, data in [("tree", tree(game)), ("views", preflight(game))]:
        (out / f"{name}.json").write_text(json.dumps(data), encoding="utf-8")
