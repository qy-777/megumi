"""Reproduce structure trials, small exhaustive checks and optional R2b replay."""

import argparse
import json
import runpy
from fractions import Fraction
from itertools import product
from math import prod
from pathlib import Path

import networkx as nx
import psutil
from megumi_graph import audit, solve


def network(n, shape):
    """Same visible path. Payoff edges may carry long-range incentives."""
    seats = [str(i) for i in range(n)]
    visible = list(nx.path_graph(seats).edges)
    if shape == "broadcast":
        links = [(p, "0") for p in seats[1:]]
    else:
        graph = {
            "path": lambda: nx.path_graph(seats),
            "cycle": lambda: nx.cycle_graph(seats),
            "feedback": lambda: nx.star_graph(seats),
            "dense": lambda: nx.complete_graph(seats),
            "cubic": lambda: nx.relabel_nodes(
                nx.random_regular_graph(3, n, seed=7), str
            ),
        }[shape]()
        links = list(graph.to_directed().edges)
    factors = [{"owner": p, "scope": [p, q], "values": [2, 0, 0, 3]} for p, q in links]
    return {
        "actions": {key: ["0", "1"] for key in seats},
        "edges": list(map(list, visible)),
        "cases": [
            {"weight": 1, "types": dict.fromkeys(seats, "blind"), "factors": factors}
        ],
    }


def plans(n):
    """R2b pairs in reduced strategic form, quotienting own unreachable choices."""
    send = ["".join(t) for t in product("01", repeat=2)]
    receive = ["".join(t) for t in product("01", repeat=3)]
    pairs = [["p" + str(i), "p" + str(i + 1)] for i in range(0, n, 2)]
    actions = {p: a for pair in pairs for p, a in zip(pair, [send, receive])}
    cases = []
    for bit in "01":
        types = {}
        factors = []
        for p, q in pairs:
            types[p] = bit
            types[q] = "blind"
            factors.extend(
                [
                    {
                        "owner": p,
                        "scope": [p],
                        "values": [(a[0] == bit) + 2 * (a[1] == bit) for a in send],
                    },
                    {
                        "owner": q,
                        "scope": [p, q],
                        "values": [
                            (b[0] == bit) + 2 * (b[1 + int(a[0])] == bit)
                            for a, b in product(send, receive)
                        ],
                    },
                ]
            )
        cases.append({"state": bit, "weight": 1, "types": types, "factors": factors})
    return {"actions": actions, "edges": pairs, "cases": cases}


def replay(pairs):
    from megumi_solve.frontier import audit as original_audit

    game = plans(2)
    old, _ = pairs(2)
    late = [f"late-{i}-{j}" for i, j in product("01", repeat=2)]
    sender = ["know-0", "know-1", *late]
    receiver = ["blind", *late]
    values = {}
    for s, t in product(
        product("01", repeat=len(sender)), product("01", repeat=len(receiver))
    ):
        a, b = dict(zip(sender, s)), dict(zip(receiver, t))
        profile = {"p0": a, "p1": b}

        def choose(p, info, menu, profile=profile):
            return profile[p][info]

        xs = [old.run(i, choose) for i in range(2)]
        values[s, t] = tuple(Fraction(l + r, 2) for l, r in zip(*xs))
        reduced = {
            "p0": {
                bit: first + a[f"late-{first}-{bit}"] for bit, first in zip("01", s[:2])
            },
            "p1": {"blind": t[0] + b[f"late-{t[0]}-0"] + b[f"late-{t[0]}-1"]},
        }
        check = audit(game, reduced)["result"]
        assert check["values"] == dict(zip(old.players, map(str, values[s, t])))
    best_a = {
        t: max(v[0] for (u, w), v in values.items() if w == t)
        for t in {k[1] for k in values}
    }
    best_b = {
        s: max(v[1] for (u, w), v in values.items() if u == s)
        for s in {k[0] for k in values}
    }
    equilibria = [sum(v) for (s, t), v in values.items() if v == (best_a[t], best_b[s])]
    small = solve(game)["result"]
    assert len(equilibria) == 16 * small["count"]
    assert (
        str(min(equilibria))
        == small["min"]["welfare"]
        == str(max(equilibria))
        == small["max"]["welfare"]
    )
    large = solve(plans(24))["result"]
    old, _ = pairs(24)
    replays = []
    for which in ["min", "max"]:
        profile = large[which]["profile"]
        library = {}
        for p, types in profile.items():
            overrides = {}
            if "blind" in types:
                first, x, y = types["blind"]
                overrides.update(
                    {"blind": first, f"late-{first}-0": x, f"late-{first}-1": y}
                )
            else:
                for bit, (first, last) in types.items():
                    overrides.update(
                        {f"know-{bit}": first, f"late-{first}-{bit}": last}
                    )
            library[p] = [{info: v for info, v in overrides.items() if v != "0"}]
        point = [{"profile": [0] * 24, "probability": "1"}]
        result = original_audit(old, library, point)
        assert result["status"] == "ok"
        ans = result["result"]
        assert ans["max_gain"] == "0" and ans["values"] == [
            large[which]["values"][p] for p in old.players
        ]
        replays.append({"endpoint": which, "library": library, "review": result})
    return {
        "complete_profiles": len(values),
        "full_equilibria": len(equilibria),
        "reduced_equilibria": small["count"],
        "welfare": [str(min(equilibria)), str(max(equilibria))],
        "original_24": replays,
    }


def save(path, obj):
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding="utf-8")


def controls(out):
    # Independent normal-form oracle is in the test suite, not in the package.
    exhaustive = runpy.run_path(
        str(Path(__file__).with_name("tests") / "test_graph.py")
    )["exhaustive"]
    path = network(5, "path")
    path["cases"][0]["factors"] = [
        {"owner": str(i), "scope": [str(i), str(i + 1)], "values": [2, 0, 0, 2]}
        for i in range(4)
    ]
    loop = network(5, "path")
    loop["cases"][0]["factors"] = [
        *path["cases"][0]["factors"],
        {"owner": "4", "scope": ["4", "0"], "values": [0, 3, 3, 0]},
    ]

    def forecast(states):
        return {
            "actions": {"a": list("01"), "b": list("01")},
            "edges": [["a", "b"]],
            "cases": [
                {
                    "state": x + y,
                    "weight": 1,
                    "types": {"a": x, "b": y},
                    "factors": [
                        {"owner": "a", "scope": ["a", "b"], "values": [1, 0, 0, 1]},
                        {
                            "owner": "b",
                            "scope": ["b"],
                            "values": [int(y == "0"), int(y == "1")],
                        },
                    ],
                }
                for x, y in states
            ],
        }

    shared = forecast(["00", "11"])
    wrong = forecast(["00", "01", "10", "11"])
    rows = {}
    for key, g in [
        ("loop", loop),
        ("truncated", path),
        ("joint", shared),
        ("product", wrong),
        ("pair", plans(2)),
        ("path8", network(8, "path")),
    ]:
        report = exhaustive(g, True)
        rows[key] = {"game": g, "checked": report}
    rows["restored"] = audit(loop, rows["truncated"]["checked"]["min"]["profile"])[
        "result"
    ]
    rows["restored_joint"] = audit(
        shared, rows["product"]["checked"]["min"]["profile"]
    )["result"]
    assert rows["restored"]["max_gain"] == "3"
    assert rows["restored_joint"]["max_gain"] != "0"
    save(out / "controls.json", rows)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path)
    parser.add_argument("--frontier", type=Path)
    args = parser.parse_args()
    out = args.output
    out.mkdir(exist_ok=True)
    rows = []

    def record(name, g):
        n = len(g["actions"])
        result = solve(g)
        peak = getattr(psutil.Process().memory_info(), "peak_wset", None)
        r = result.get("result")
        row = {
            "name": name,
            "players": n,
            "status": result["status"],
            "stats": result["stats"],
            "elapsed": result["elapsed"],
            "peak_wset": peak,
            "reason": result.get("reason"),
        }
        if r:
            structure = r["structure"]
            size = prod(len(g["actions"][p]) for p, _ in structure["variables"])
            row.update(
                profiles=str(size),
                count=r["count"],
                components=structure["components"],
                off_network=len(structure["off_network"]),
                bag_cells=sum(structure["bag_cells"]),
                welfare=[r[k]["welfare"] for k in ("min", "max")],
            )
            for k in ("min", "max"):
                assert audit(g, r[k]["profile"])["result"] == r[k]
        else:
            # Width refusal still permits direct testing of a supplied plan.
            plan = {p: {"blind": "1"} for p in g["actions"]}
            review = audit(g, plan)
            assert review["result"]["max_gain"] == "0"
            save(out / (name + "-given.json"), review)
        rows.append(row)
        print(
            name,
            row["status"],
            row["stats"].get("width"),
            row.get("count"),
            row.get("welfare"),
            flush=True,
        )
        save(out / (name + ".json"), {"game": g, "report": result})
        save(out / "results.json", rows)

    for n in [8, 64, 512, 2048]:
        record(f"path-{n}", network(n, "path"))
    for shape in ["cycle", "broadcast", "feedback", "cubic"]:
        record(shape + "-512", network(512, shape))
    record("dense-64", network(64, "dense"))
    for n in (2, 24):
        record(f"pairs-{n}", plans(n))
    controls(out)
    if args.frontier:
        save(out / "replay.json", replay(runpy.run_path(str(args.frontier))["pairs"]))


if __name__ == "__main__":
    main()
