"""Check a private-plan candidate both before play and at reached information sets."""

import argparse
import json
from fractions import Fraction as F
from pathlib import Path

from megumi_solve.dynamic import audit, search


def rare_game(d):
    def leaf(v):
        return {"payoffs": [str(v), "0"]}

    node = {
        "player": "x",
        "info": "i",
        "actions": [["a", leaf(0)], ["b", leaf(F(10) + F(d, 10**17))]],
    }
    return {"players": ["x", "y"], "root": {"chance": [[1, node], [99999999, leaf(0)]]}}


def check(tree, candidate, opening=F(1, 10**7), arrival=F(1, 10**7)):
    if min(opening, arrival) < 0:
        raise ValueError("negative tolerance")
    report = audit(tree, candidate["library"], candidate["support"])
    opening_ok = candidate["status"] == "verified" and F(report["max_gain"]) <= opening
    arrival_ok = F(report["max_arrival_gain"]) <= arrival
    return {
        "status": candidate["status"],
        "opening_bound": str(opening),
        "arrival_bound": str(arrival),
        "max_gain": report["max_gain"],
        "max_arrival_gain": report["max_arrival_gain"],
        "opening_ok": opening_ok,
        "arrival_ok": arrival_ok,
        "accepted": opening_ok and arrival_ok,
        "violations": [
            {"player": r["player"], "recommendation": r["recommendation"], **a}
            for r in report["audit"]
            for a in r["arrivals"]
            if F(a["gain"]) > arrival
        ],
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--files", nargs=2, type=Path, metavar=("TREE", "CANDIDATE"))
    parser.add_argument("--opening", type=F, default=F(1, 10**7))
    parser.add_argument("--arrival", type=F, default=F(1, 10**7))
    args = parser.parse_args()
    if args.files:
        game, result = [json.loads(p.read_text("utf-8-sig")) for p in args.files]
        row = check(game, result, args.opening, args.arrival)
        print(json.dumps(row))
        raise SystemExit(0 if row["accepted"] else 1)
    for delta in (-1, 0, 1):
        game = rare_game(delta)
        for mode, result in [
            ("first", search(game, rounds=1)),
            ("strict", search(game, tolerance="0")),
        ]:
            print(
                json.dumps(
                    {
                        "d": delta,
                        "mode": mode,
                        **check(game, result, args.opening, args.arrival),
                    }
                )
            )
