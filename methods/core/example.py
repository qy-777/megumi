import json
from pathlib import Path

from megumi import World
from megumi_methods import Case, Game, Scope, play, preflight


def menu(view):
    turn = ["sender", "receiver"][view["step"]]
    return view["actions"] if turn == view["player"] else ["idle"]


def payoff(case, history):
    sent = "send" in history[0].actions.values()
    invested = "invest" in history[1].actions.values()
    return {"sender": 2 * invested - sent,
            "receiver": (3 if case.private["sender"] else -2) * invested}


def sender(view):
    return "send" if view["private"] else "idle"


def receiver(view):
    return "invest" if view["seat"]["events"] else "idle"


world = World.from_yaml(Path(__file__).with_name("example.yaml").read_text("utf-8-sig"))
cases = [Case(1, 0, {"sender": 0}, kind="low"), Case(2, 0, {"sender": 1}, kind="high")]
scope = Scope({"low": 1, "high": 2}, "finite-seeds", "perfect-recall")
game = Game(world, cases, payoff, menu, scope)
policies = {"sender": sender, "receiver": receiver}

if __name__ == "__main__":
    preflight(game)
    print(json.dumps([play(game, policies, i) for i in range(len(cases))]))
