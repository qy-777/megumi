"""Execute final positive SDK profiles and their best responses, host side."""

import json
import runpy
import sys
from fractions import Fraction as F
from pathlib import Path

from megumi_methods import play
from megumi_solve.frontier import action


def policy(plan, trace):
    def choose(view):
        label = action(plan, view["info"], view["actions"])
        trace.append({"info": view["info"], "step": view["step"], "action": label})
        return label

    return choose


def main(out):
    contest = runpy.run_path(str(Path(__file__).with_name("frontier_trial.py")))[
        "contest"
    ]
    for n in (3, 8):
        result = json.loads((out / f"sdk-{n}.json").read_text())
        game = contest(n)
        records = []
        for row in result["audit"]:
            s = row["player"]
            k = game.players.index(s)
            for mode in ["base", "best"]:
                value = F()
                for profile in result["support"]:
                    indices = profile["profile"]
                    if indices[k] != row["recommendation"]:
                        continue
                    chosen = {
                        p: result["library"][p][j]
                        for p, j in zip(game.players, indices, strict=True)
                    }
                    if mode == "best":
                        chosen[s] = row["plan"]
                    for case in range(2):
                        trace = {p: [] for p in game.players}
                        policies = {
                            p: policy(plan, trace[p]) for p, plan in chosen.items()
                        }
                        wire = play(game, policies, case)
                        if mode == "base":
                            assert trace["a"][-1]["action"] == ["idle", "push"][case]
                        value += F(wire["payoffs"][k]) * F(profile["probability"]) / 2
                        records.append(
                            dict(
                                seat=s,
                                mode=mode,
                                case=case,
                                profile=indices,
                                trace=trace,
                                **wire,
                            )
                        )
                assert value / F(row["mass"]) == F(row[mode])
        print(n, len(records))
        (out / f"plays-{n}.json").write_text(json.dumps(records))


if __name__ == "__main__":
    main(Path(sys.argv[1]))
