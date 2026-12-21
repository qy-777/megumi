"""Audit a pure solution as a point recommendation in the integrated environment."""

import json
import runpy
import sys
from pathlib import Path

from megumi_batch import sample
from megumi_solve.frontier import audit, pure_search


def main(out):
    solver = Path(__file__).parent / "solver"
    game, _ = runpy.run_path(str(solver / "frontier_trial.py"))["pairs"](24)
    pure = pure_search(game)["result"]
    assert pure["status"] == "verified"
    support = [{"profile": [0] * 24, "probability": "1"}]
    review = audit(game, pure["library"], support)
    point = review["result"]
    assert point["values"] == pure["values"] == ["3", "5/2"] * 12
    assert point["max_gain"] == point["max_arrival_gain"] == "0"
    assert not point["unseen_input_infos"]
    assert point["audit"] == pure["audit"]
    config = (solver / "contest.yaml").read_text()
    schedule = [
        {"a": ["idle"], "b": ["idle"], "c": ["push"]},
        {"a": ["push"], "b": ["idle"], "c": ["idle"]},
    ]
    static = sample(config, [schedule], [0])
    events = [e.trace.tolist() for e in static.events]
    assert events
    report = {
        "library": pure["library"],
        "support": support,
        "point_review": review,
        "static_example": events,
    }
    out.write_text(json.dumps(report, indent=2))


if __name__ == "__main__":
    main(Path(sys.argv[1]))
