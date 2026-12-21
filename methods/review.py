"""Reproduce the R1b checks. Run from the unpacked kit with installed wheels."""

import os

for key in (
    "OMP_NUM_THREADS",
    "OPENBLAS_NUM_THREADS",
    "MKL_NUM_THREADS",
    "NUMEXPR_NUM_THREADS",
):
    os.environ[key] = "1"

import json
import runpy
from fractions import Fraction
from pathlib import Path
from time import perf_counter, sleep

import psutil
from megumi_budget import measure
from megumi_methods import tree, evaluate_paths
from megumi_solve import sequence, audit_behavior, solve, verify

HERE = Path(__file__).resolve().parent
fixtures = runpy.run_path(str(HERE / "solver/tests/test_general.py"))
grid = fixtures["grid"]
process = psutil.Process()
limits = dict(seconds=30, rss_bytes=2**30, steps=4096, bits=4096, cells=200_000)


def run(task, n, rep, fn, *args, budget=None, expected="ok", **kwargs):
    record = measure(fn, *args, limits=limits if budget is None else budget, **kwargs)
    assert record["status"] == expected, record
    record.update(
        task=task,
        n=n,
        rep=rep,
        windows_peak_wset=getattr(process.memory_info(), "peak_wset", None),
    )
    print(json.dumps(record, allow_nan=False), flush=True)
    return record.get("result")


def growth(zero, method, n, rep):
    data = grid(n, zero)
    if zero:
        # Public type. Both seats have n information sets and 2**n plans.
        for _, node in data["root"]["chance"]:
            for _, child in node["actions"]:
                child["info"] = node["info"]
    task = ("zero_" if zero else "general_") + method
    expected = (
        "budget"
        if (
            (method == "lp" and n >= 8)
            or (method == "support" and n >= 3)
            or (method == "sequence" and n > 127)
        )
        else "ok"
    )
    if method == "sequence":
        result = run(
            task, n, rep, sequence, data, general_sum=not zero, expected=expected
        )
        if result:
            check = run(
                task + "_audit",
                n,
                rep,
                audit_behavior,
                data,
                result["behavior"],
                general_sum=not zero,
            )
            assert check["passed"] and check["values"] == result["values"]
    else:
        result = run(task, n, rep, solve, data, method, expected=expected)
        if result:
            run(task + "_audit", n, rep, verify, data, result)
    if result:
        target = [2 / 3, -2 / 3 if zero else 3 / 4]
        assert all(
            abs(float(Fraction(x)) - y) < 1e-7 for x, y in zip(result["values"], target)
        )


def main():
    start = perf_counter()
    example = runpy.run_path(str(HERE / "core/example.py"))
    game = example["game"]
    print(json.dumps(dict(task="load_game", elapsed=perf_counter() - start)))
    for rep in range(4):
        data = run("signal_tree", 2, rep, tree, game)
        result = run("signal_sequence", 2, rep, sequence, data, general_sum=True)
        check = run(
            "signal_audit",
            2,
            rep,
            audit_behavior,
            data,
            result["behavior"],
            general_sum=True,
        )
        assert check["passed"] and check["values"] == result["values"]
        mix = run("signal_support", 2, rep, solve, data)
        run("signal_verify", 2, rep, verify, data, mix)
        rows = []
        fixed = run(
            "signal_paths",
            2,
            rep,
            evaluate_paths,
            game,
            example["policies"],
            rows.append,
        )
        assert fixed["values"] == ["2/3", "2"] and len(rows) == 2
    for rep in range(3):
        for n in (1, 2, 4, 6, 7, 8):
            for method in ("lp", "sequence"):
                growth(True, method, n, rep)
        for n in (1, 2, 3, 8, 32, 64, 128):
            for method in ("support", "sequence"):
                growth(False, method, n, rep)
    witness, profile = fixtures["threshold"]()
    checked = run(
        "threshold", 109, 0, audit_behavior, witness, profile, general_sum=True
    )
    assert not checked["passed"] and checked["exact_gains"] == ["41/400000000", "0"]
    for i in range(2):
        behavior = {"A": {}, "B": {"?": {"L": str(1 - i), "R": str(i)}}}
        report = run(
            "blind",
            1,
            i,
            audit_behavior,
            fixtures["blind"](),
            behavior,
            general_sum=True,
        )
        assert report["gains"] == [0, 1 - i] and report["values"] == ["0", str(i)]
    for key, value in (("rss_bytes", 1), ("steps", 2), ("nodes", 14), ("bits", 1)):
        run("guard_" + key, 2, 0, tree, game, budget={key: value}, expected="budget")
    run(
        "guard_seconds", 1, 0, sleep, 0.01, budget={"seconds": 0.001}, expected="budget"
    )
    for method in (solve, sequence):
        run(
            "guard_cells_" + method.__name__,
            1,
            0,
            method,
            grid(zero=True),
            budget={"cells": 1},
            expected="budget",
        )
    from megumi_pure import pure, verify_pure

    simultaneous = runpy.run_path(str(HERE / "pure/tests/test_pure.py"))["simultaneous"]
    data = simultaneous(2, 2)
    for cap in (1, 1000):
        result = run("cp", 2, cap, pure, data, limit=cap)
        assert result["complete"] == (cap > 1)
        run("cp_audit", 2, cap, verify_pure, data, result)


if __name__ == "__main__":
    main()
