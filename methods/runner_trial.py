"""Paired local experiment on SDK scheduling. Both arms use HostSession.advance_async."""

import json
import random
import runpy
from pathlib import Path
from time import perf_counter
from unittest.mock import patch

import megumi_methods
from megumi_methods import tree, evaluate_paths, preflight

example = runpy.run_path(str(Path(__file__).resolve().parent / "core/example.py"))
game = example["game"]


def batch():
    rows = []
    data = tree(game)
    profile = evaluate_paths(game, example["policies"], rows.append)
    return data, profile, rows, preflight(game)


def per_step():
    run = megumi_methods._run

    def legacy(*args, runner=None):
        return run(*args)

    with patch.object(megumi_methods, "_run", legacy):
        return batch()


reference = batch()
assert per_step() == reference
rng = random.Random(184)
for index in range(12):
    order = [batch, per_step]
    rng.shuffle(order)
    elapsed = {}
    for fn in order:
        start = perf_counter()
        current = fn()
        elapsed[fn.__name__] = perf_counter() - start
        assert current == reference
    print(json.dumps(dict(index=index, elapsed=elapsed, equal=True)))
