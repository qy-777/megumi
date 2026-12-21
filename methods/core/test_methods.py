from dataclasses import replace
from fractions import Fraction
from pathlib import Path
import runpy

import pytest

from megumi import World
from megumi_methods import Case, play, tree

example = runpy.run_path(str(Path(__file__).with_name("example.py")))
game, policies = example["game"], example["policies"]


def test_all_paths():
    result = tree(game, limit=15)
    assert result["players"] == ["sender", "receiver"]
    branches = result["root"]["chance"]
    assert [w for w, _ in branches] == [1, 2]
    assert branches[0][1]["info"] != branches[1][1]["info"]
    for i, (_, root) in enumerate(branches):
        receivers = dict(root["actions"])
        assert receivers["idle"]["info"] != receivers["send"]["info"]
        for signal, node in receivers.items():
            assert node["info"] == dict(branches[0][1]["actions"])[signal]["info"]
            for response, leaf in node["actions"]:
                def choose(v):
                    return {root["info"]: signal, node["info"]: response}[v["info"]]
                row = play(game, dict.fromkeys(game.players, choose), i)
                invest = int(response == "invest")
                expected = [2 * invest - (signal == "send"), (-2 + 5 * i) * invest]
                assert row["payoffs"] == leaf["payoffs"] == list(map(str, expected))
                assert len(game.world.replay(row["replay"])) == 2
    with pytest.raises(ValueError, match="nodes"):
        tree(game, 14)


def test_simultaneous_and_hidden():
    altered = replace(game, scope=replace(game.scope, prior={"0": 1, "1": 1}, conditional_seeds=True),
                      cases=[Case(1, i, {}, i, str(i)) for i in range(2)],
                      menu=lambda v: ["idle"] if v["step"] else v["actions"],
                      payoff=lambda c, h: {"sender": Fraction(c.state, 2), "receiver": 0})
    roots = [r for _, r in tree(altered)["root"]["chance"]]
    assert roots[0]["info"] == roots[1]["info"]
    assert len({n["info"] for r in roots for _, n in r["actions"]}) == 1
    assert play(altered, policies, 1)["payoffs"] == ["1/2", "0"]


def test_detached_and_budget():
    def fake(v):
        v["actions"].append("invest")
        return "invest"
    with pytest.raises(ValueError, match="expected one"):
        play(game, dict(policies, sender=fake))
    exhausted = replace(game, menu=lambda v: ["send"] if v["player"] == "sender" else ["idle"])
    with pytest.raises(ValueError, match="step 1"):
        play(exhausted, policies)
    with pytest.raises(ValueError, match="payoff"):
        tree(replace(game, payoff=lambda c, h: dict(sender=0.1, receiver=1)))


def test_link_removed():
    yaml = Path(__file__).with_name("example.yaml").read_text("utf-8")
    disconnected = replace(game, world=World.from_yaml(yaml.replace("detection: 1", "detection: 0")))
    assert play(game, policies, 1)["payoffs"] == ["1", "3"]
    assert play(disconnected, policies, 1)["payoffs"] == ["-1", "0"]
    nodes = tree(disconnected)["root"]["chance"][0][1]["actions"]
    assert nodes[0][1]["info"] == nodes[1][1]["info"]


@pytest.mark.parametrize("case", [Case(0, 1, {}), Case(1, True, {}), Case(1, 1, {"other": 1})])
def test_bad_case(case):
    with pytest.raises(ValueError):
        tree(replace(game, cases=[case]))


def test_three_players_and_memory():
    yaml = Path(__file__).with_name("example.yaml").read_text("utf-8")
    world = World.from_yaml(yaml.replace("actors:", "actors:\n  observer: {budget: 0, actions: [idle]}"))

    def menu(v):
        if v["step"] == 1:
            assert v["past"][0]["action"] == "idle"
        return ["idle"] if not v["step"] else v["actions"]

    altered = replace(game, world=world, menu=menu, scope=replace(game.scope, prior={"default": 1}), cases=[Case(1, 0, {})],
                      payoff=lambda c, h: dict(observer=1, sender=2, receiver=3))
    assert play(altered, dict(policies, observer=lambda v: "idle"))["payoffs"] == ["1", "2", "3"]
    assert tree(altered)["players"] == ["observer", "sender", "receiver"]


def test_stream_against_tree_and_partial(monkeypatch):
    import megumi_methods
    from megumi_budget import measure

    explicit = tree(game)
    def forbidden(*args, **kwargs):
        pytest.fail("implicit tree")
    monkeypatch.setattr(megumi_methods, "_enumerate", forbidden)
    rows = []
    report = measure(megumi_methods.evaluate_paths, game, policies, rows.append,
                     limits={"nodes":1, "steps":4})
    assert report["result"]["values"] == ["2/3", "2"]
    for k, (w, node) in enumerate(explicit["root"]["chance"]):
        leaf = dict(dict(node["actions"])[["idle","send"][k]]["actions"])[["idle","invest"][k]]
        assert rows[k]["probability"] == str(Fraction(w,3))
        assert rows[k]["payoffs"] == leaf["payoffs"]
        assert rows[k]["replay"] == play(game, policies, k)["replay"]
    partial = []
    report = measure(megumi_methods.evaluate_paths, game, policies, partial.append,
                     limits={"steps":2})
    assert partial == rows[:1] and report["status"] == "budget"
    assert report["stats"]["emitted"] == 1 and "result" not in report


def test_checkpoints():
    from megumi_budget import measure
    from time import sleep
    assert measure(sleep, .01, limits={"seconds": .001})["status"] == "budget"
    assert measure(tree, game, limits={"nodes":14})["status"] == "budget"
    assert measure(tree, game, limits={"steps":15})["status"] == "budget"
    assert measure(tree, game, limits={"nodes":15,"steps":16})["result"] == tree(game)
    pytest.importorskip("psutil")
    assert measure(tree, game, limits={"rss_bytes":1})["status"] == "budget"


def test_sync_runner_cleanup(monkeypatch):
    import asyncio
    import megumi_methods
    from megumi_budget import measure

    async def nested():
        with pytest.raises(RuntimeError, match="event loop"):
            tree(game)
    asyncio.run(nested())

    loops = []
    class Tracked(asyncio.Runner):
        def __enter__(self):
            loops.append(self.get_loop())
            return self
    monkeypatch.setattr(megumi_methods, "Runner", Tracked)
    def broken(*args):
        raise RuntimeError("failed callback")
    with pytest.raises(RuntimeError, match="failed callback"):
        tree(replace(game, payoff=broken))
    audit = measure(megumi_methods.preflight, game)
    assert audit["stats"]["paths"] == 8
    assert len(set(loops)) == 2 and all(loop.is_closed() for loop in loops)
