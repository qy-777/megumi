"""Exact private-plan responses by replaying only unilateral branches.

Trusted finite deterministic episodes only. See FRONTIER.md for the contract.
"""

from collections import defaultdict
from collections.abc import Callable
from contextlib import contextmanager
from dataclasses import dataclass
from fractions import Fraction as F
from math import prod

from megumi_budget import bounded, checkpoint, high, increment, measure
from megumi_methods import Game, _run, _serial_runner

from . import _budget, _check, _label, _sum
from . import dynamic as d


@dataclass(frozen=True)
class Episodes:
    """run(case_index, choose) returns integer or Fraction rewards in seat order.

    choose(player, information_id, ordered_menu) returns the chosen label.
    The generator must implement perfect recall and use only authorized views.
    """

    players: list[str]
    weights: list[int]
    run: Callable


DEFAULTS = {
    "seconds": 120,
    "nodes": 2_000_000,
    "depth": 256,
    "infosets": 100_000,
    "plans": 128,
    "cells": 2_000_000,
    "steps": 100_000,
    "bits": 4096,
    "seats": 256,
    "profiles": 65536,
    "entries": 500_000,
    "cases": 4096,
    "responses": 100_000,
}
_EXTRA = {"seats", "profiles", "entries", "cases", "responses"}


@contextmanager
def _episodes(source):
    if isinstance(source, Game):
        source.check()
        _check(
            source.menu is None and source.scope.plans == "all", "need all SDK plans"
        )
        with _serial_runner() as runner:

            def run(index, choose):
                row = _run(
                    source,
                    source.cases[index],
                    lambda v: choose(v["player"], v["info"], v["actions"]),
                    runner=runner,
                )
                return list(map(F, row["payoffs"]))

            yield Episodes(source.players, [c.weight for c in source.cases], run)
    else:
        _check(isinstance(source, Episodes), "expected Game or Episodes")
        yield source


def action(plan, info, actions):
    """Canonical sparse plan. Every omitted point chooses the first label."""
    if info not in plan:
        return actions[0]
    _check(plan[info] in actions and plan[info] != actions[0], "invalid override")
    return plan[info]


class _Session:
    def __init__(self, game, limits):
        self.game = game
        self.limits = limits
        self.entries = self.responses = 0
        seats = self.seats = game.players
        _check(type(seats) is list and len(seats) >= 2, "bad seats")
        self.reserve("seats", len(seats))
        _check(all(map(_label, seats)) and len(set(seats)) == len(seats), "bad seats")
        weights = game.weights
        _check(type(weights) is list and weights, "empty law")
        self.reserve("cases", len(weights))
        _check(all(type(w) is int and 0 < w < 2**63 for w in weights), "bad law")
        total = sum(weights)
        self.law = [bounded(F(w, total)) for w in weights]
        self.recall = {}
        self.overrides = defaultdict(set)

    def reserve(self, key, value):
        high(key, value)
        _budget(value <= self.limits[key], f"{key} exceeds {self.limits[key]}")

    def validate(self, lib):
        _check(type(lib) is dict and lib.keys() == set(self.seats), "bad players")
        for s in self.seats:
            plans = lib[s]
            _check(type(plans) is list and plans, "empty library")
            high("plans", len(plans))
            seen = set()
            for plan in plans:
                _check(type(plan) is dict, "bad plan")
                self.entries += len(plan)
                self.reserve("entries", self.entries)
                for i, a in plan.items():
                    _check(_label(i) and _label(a), "bad override")
                    self.overrides[s, i].add(a)
                key = frozenset(plan.items())
                _check(key not in seen, "duplicate plan")
                seen.add(key)

    def episode(self, index, prefix, plans, seat):
        checkpoint()
        memory = dict.fromkeys(self.seats)
        path = []
        obey = True
        arrivals = []

        def choose(s, i, actions):
            nonlocal obey
            increment("nodes")
            pos = len(path)
            high("depth", pos + 1)
            _check(_label(s) and s in memory and _label(i), "bad seat or info")
            _check(
                type(actions) is list
                and 0 < len(actions) <= 4096
                and all(map(_label, actions))
                and len(set(actions)) == len(actions),
                "bad menu",
            )
            menu = tuple(actions)
            signature = (memory[s], menu)
            if (s, i) not in self.recall:
                high("infosets", len(self.recall) + 1)
                _check(
                    self.overrides.get((s, i), set()).issubset(menu[1:]),
                    "invalid override",
                )
                self.recall[s, i] = signature
            _check(
                self.recall[s, i] == signature,
                "imperfect recall or inconsistent menu",
            )
            recommended = action(plans[s], i, menu)
            if pos < len(prefix):
                old_s, old_i, old_menu, j = prefix[pos]
                _check(
                    (s, i, menu) == (old_s, old_i, old_menu),
                    "inconsistent prefix",
                )
            elif s == seat:
                j = 0
                arrivals.append((i, menu, memory[s], obey))
            else:
                j = menu.index(recommended)
            path.append((s, i, menu, j))
            a = menu[j]
            memory[s] = (i, a)
            if s == seat:
                obey = obey and a == recommended
            return a

        increment("nodes")
        values = self.game.run(index, choose)
        _check(len(path) >= len(prefix), "inconsistent terminal")
        _check(
            type(values) is list
            and len(values) == len(self.seats)
            and all(type(v) in (int, F) and abs(v) <= 10**6 for v in values),
            "invalid rewards",
        )
        increment("episodes")
        return path, tuple(bounded(F(v)) for v in values), memory.get(seat), arrivals

    def paths(self, plans, seat=None):
        # A depth-first mixed-radix counter over just the responding seat.
        # Replaying an old prefix must not charge its reach a second time.
        for index, w in enumerate(self.law):
            prefix = []
            while True:
                path, values, last, arrivals = self.episode(index, prefix, plans, seat)
                yield w, values, last, arrivals
                while path:
                    s, i, menu, j = path.pop()
                    if s == seat and j + 1 < len(menu):
                        prefix = path + [(s, i, menu, j + 1)]
                        break
                else:
                    break

    def evaluate(self, _, plans):
        values = [F() for s in self.seats]
        for w, row, _, _ in self.paths(plans):
            values = [bounded(x + bounded(w * y)) for x, y in zip(values, row)]
        return tuple(values)

    def respond(self, k, s, rec, group):
        self.responses += 1
        self.reserve("responses", self.responses)
        menu, parent = {}, {}
        reach, reward = defaultdict(F), defaultdict(F)
        for plans, weight in group:
            for w, row, last, arrivals in self.paths(plans, s):
                mass = bounded(w * weight)
                reward[last] = bounded(reward[last] + bounded(mass * row[k]))
                for i, options, previous, obey in arrivals:
                    menu[i] = options
                    parent[i] = previous
                    if obey:
                        reach[i] = bounded(reach[i] + mass)
        self.entries += len(menu)
        self.reserve("entries", self.entries)
        full = {i: action(rec, i, options) for i, options in menu.items()}
        result = d._backup(menu, full, group, parent, reach, reward)
        result["plan"] = {i: a for i, a in result["plan"].items() if a != menu[i][0]}
        return result

    def support_size(self, n):
        self.reserve("profiles", n)
        high("cells", n * len(self.seats))

    def audit(self, lib, support):
        _check(type(support) is list, "bad support")
        self.support_size(len(support))
        rows = list(d._rows(self.seats, lib, support))
        _check(_sum(w for _, w in rows) == 1, "mass must sum to one")
        return d._report(self.seats, lib, rows, self.respond)

    def restrict(self, lib):
        increment("rounds_started")
        sizes = list(map(len, lib.values()))
        high("plans", max(sizes))
        self.support_size(prod(sizes))
        return d._restricted((self.seats, None, None, None), lib, self.evaluate)


def _execute(source, limits, operation):
    bounds = DEFAULTS | ({} if limits is None else limits)
    for k in _EXTRA:
        _check(type(bounds[k]) is int and bounds[k] > 0, f"bad budget: {k}")

    def solve():
        if isinstance(source, Game):
            high("cases", len(source.cases))
            _budget(
                len(source.cases) <= bounds["cases"], f"cases exceeds {bounds['cases']}"
            )
        with _episodes(source) as game:
            session = _Session(game, bounds)
            result = operation(session)
            unseen = sum(key not in session.recall for key in session.overrides)
            if unseen and result.get("status") == "verified":
                result["status"] = "unseen"
            return dict(
                players=game.players,
                default="first",
                unseen_input_infos=unseen,
                **result,
            )

    report = measure(solve, limits={k: v for k, v in bounds.items() if k not in _EXTRA})
    report["limits"] = bounds
    return report


def audit(game, library, support, *, limits=None):
    """Check a joint law on privately recommended plans."""

    def solve(session):
        session.validate(library)
        return session.audit(library, support)

    return _execute(game, limits, solve)


def independent(game, library, marginals, *, limits=None):
    """Check separate private draws without a mediator."""

    def solve(session):
        session.validate(library)
        support = d._product(session.seats, library, marginals, session.support_size)
        return d._independent(session.seats, support, session.audit(library, support))

    return _execute(game, limits, solve)


def search(game, initial=None, *, rounds=20, tolerance="1/10000000", limits=None):
    """Generate responses for a restricted strategic-form correlated equilibrium."""
    _check(type(rounds) is int and rounds > 0, "invalid round limit")
    _check(type(tolerance) is str and F(tolerance) >= 0, "invalid tolerance")

    def solve(session):
        lib = {s: [{}] for s in session.seats} if initial is None else initial
        session.validate(lib)
        return d._grow(
            session.seats, lib, rounds, tolerance, session.restrict, session.audit
        )

    return _execute(game, limits, solve)


def pure_search(game, initial=None, *, rounds=20, limits=None):
    """Synchronous strict improvements. Only zero exact gains certify a pure NE."""
    _check(type(rounds) is int and rounds > 0, "invalid round limit")

    def solve(session):
        seats = session.seats
        lib = {s: [{}] for s in seats} if initial is None else initial
        session.validate(lib)
        _check(all(len(lib[s]) == 1 for s in seats), "expected one plan per seat")
        law = [{"profile": [0] * len(seats), "probability": "1"}]
        trace = []
        visited = {}

        def key(profile):
            return tuple(frozenset(profile[s][0].items()) for s in seats)

        loop = None
        for j in range(rounds):
            increment("rounds_started")
            visited[key(lib)] = j
            report = d._independent(seats, law, session.audit(lib, law))
            trace.append(dict(library=lib, **report))
            if not F(report["max_gain"]):
                _check(not F(report["max_arrival_gain"]), "inconsistent arrivals")
                status = "verified"
                break
            following = {
                s: [row["plan"]] if F(row["gain"]) > 0 else lib[s]
                for s, row in zip(seats, report["audit"], strict=True)
            }
            loop = visited.get(key(following))
            if loop is not None:
                status = "cycle"
                break
            if j + 1 == rounds:
                status = "limit"
                break
            lib = following
        return dict(status=status, cycle_to=loop, trace=trace, library=lib, **report)

    return _execute(game, limits, solve)
