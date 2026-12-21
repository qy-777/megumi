"""Exact pure Bayesian equilibria for additive one-shot games."""

from collections import Counter
from dataclasses import dataclass
from fractions import Fraction
from itertools import combinations, product
from math import isfinite, prod
from time import perf_counter

import networkx as nx
from networkx.algorithms.approximation.treewidth import (
    MinDegreeHeuristic,
    treewidth_decomp,
)

DEFAULTS = {
    "seconds": 30,
    "width": 18,
    "cells": 2_000_000,
    "steps": 20_000_000,
    "bits": 4096,
    "infosets": 4096,
}


class _Budget(Exception):
    pass


class _Meter:
    def __init__(self, limits):
        self.start = perf_counter()
        self.stats = Counter()
        self.limits = DEFAULTS.copy()
        for k, v in ({} if limits is None else limits).items():
            if (
                k not in DEFAULTS
                or not (
                    type(v) is int
                    or k == "seconds"
                    and type(v) is float
                    and isfinite(v)
                )
                or v <= 0
            ):
                raise ValueError(f"invalid limit {k}")
            self.limits[k] = v

    def high(self, k, v):
        self.stats[k] = max(self.stats[k], v)
        if v > self.limits[k]:
            raise _Budget(f"{k} exceeds {self.limits[k]}")

    def charge(self, cells=0, steps=1):
        self.high("cells", self.stats["cells"] + cells)
        self.high("steps", self.stats["steps"] + steps)
        self.high("seconds", perf_counter() - self.start)

    def check(self, x):
        self.high("bits", max(x.numerator.bit_length(), x.denominator.bit_length()))
        return x


def _require(ok, message):
    if not ok:
        raise ValueError(message)


def _list(x, label):
    _require(type(x) is list, label)
    return x


def _labels(xs):
    return all(type(s) is str and s for s in xs) and len(set(xs)) == len(xs)


@dataclass
class _Term:
    owner: int
    scope: tuple
    rows: dict


class _Game:
    def __init__(self, g, m):
        self.m = m
        _require(
            type(g) is dict and set(g) == {"actions", "edges", "cases"}, "game fields"
        )
        a = g["actions"]
        _require(type(a) is dict and a and _labels(a), "actions")
        m.high("infosets", len(a))
        self.actions = a
        for choices in a.values():
            m.charge(len(_list(choices, "actions")))
            _require(choices and _labels(choices), "action labels")
        self.edges = set()
        for edge in _list(g["edges"], "edges"):
            m.charge(1)
            _require(
                len(_list(edge, "edge")) == 2
                and _labels(edge)
                and set(edge) <= a.keys(),
                "edge",
            )
            self.edges.add(tuple(sorted(edge)))

        self.ids = {}
        self.terms = []
        self.total = 0
        self.mass = Counter()
        self.cases = []
        for c in _list(g["cases"], "cases"):
            m.charge(len(a))
            _require(
                type(c) is dict
                and set(c) - {"state"} == {"types", "weight", "factors"}
                and type(c.get("state", "")) is str,
                "case fields",
            )
            w = c["weight"]
            _require(type(w) is int and w > 0, "weight")
            self.total = m.check(self.total + w)
            types = c["types"]
            _require(type(types) is dict and types.keys() == a.keys(), "types")
            variables = {}
            for p in sorted(a):
                t = types[p]
                _require(type(t) is str and t, "type label")
                i = self.ids.setdefault((p, t), len(self.ids))
                m.high("infosets", len(self.ids))
                variables[p] = i
                self.mass[i] = m.check(self.mass[i] + w)
            self.cases.append(
                {"state": c.get("state"), "weight": w, "variables": variables}
            )
            for f in _list(c["factors"], "factors"):
                _require(
                    type(f) is dict and set(f) == {"owner", "scope", "values"},
                    "factor fields",
                )
                p = f["owner"]
                s = _list(f["scope"], "factor scope")
                _require(
                    type(p) is str and p in a and _labels(s) and set(s) <= a.keys(),
                    "factor scope or owner",
                )
                xs = _list(f["values"], "factor values")
                n = prod(len(a[q]) for q in s)
                _require(len(xs) == n, "factor table size")
                m.charge(n, n * (len(s) + 1))
                rows = {}
                for idx, (k, x) in enumerate(zip(product(*(a[q] for q in s)), xs)):
                    if idx % 256 == 0:
                        m.charge()
                    _require(type(x) in (int, str), "exact payoff required")
                    if type(x) is str:
                        # Never accept scientific notation with an unbounded exponent.
                        if len(x) > 2 * m.limits["bits"] + 2:
                            raise _Budget("payoff literal too long")
                        parts = x.split("/")
                        _require(
                            len(parts) <= 2
                            and all(y.removeprefix("-").isdecimal() for y in parts)
                            and not (len(parts) == 2 and parts[1].startswith("-")),
                            "fraction syntax",
                        )

                    try:
                        rows[k] = m.check(w * m.check(Fraction(x)))
                    except ZeroDivisionError as e:
                        raise ValueError("zero denominator") from e
                self.terms.append(
                    _Term(variables[p], tuple(variables[q] for q in s), rows)
                )
        _require(self.total, "empty prior")
        self.labels = list(self.ids)
        self.dom = [a[p] for p, t in self.labels]
        m.charge(sum(map(len, self.dom)))

    def plan(self, choices):
        profile = {p: {} for p in self.actions}
        for (p, t), i in self.ids.items():
            profile[p][t] = choices[i]
        return profile

    def review(self, profile):
        """Full unilateral plan gain, computed directly from original tables."""
        m = self.m
        m.charge(sum(map(len, self.dom)), sum(map(len, self.dom)))
        _require(
            type(profile) is dict and profile.keys() == self.actions.keys(),
            "profile players",
        )
        choices = []
        totals = []
        for (p, t), i in self.ids.items():
            _require(
                type(profile[p]) is dict and profile[p].get(t) in self.dom[i],
                "profile action",
            )
            choices.append(profile[p][t])
            totals.append(dict.fromkeys(self.dom[i], Fraction()))
        _require(self.plan(choices) == profile, "profile types")
        for term in self.terms:
            i = term.owner
            m.charge(steps=(len(term.scope) + 1) * len(self.dom[i]))
            for alt in self.dom[i]:
                key = tuple(alt if j == i else choices[j] for j in term.scope)
                totals[i][alt] = m.check(totals[i][alt] + term.rows[key])
        values = Counter()
        gains = Counter()
        br = []
        interim = {p: {} for p in self.actions}
        welfare = Fraction()
        for i, (p, t) in enumerate(self.labels):
            row = totals[i]
            best = max(row, key=row.get)
            br.append(best)
            u = row[choices[i]]
            gain = m.check(row[best] - u)
            values[p] = m.check(values[p] + u)
            gains[p] = m.check(gains[p] + gain)
            welfare = m.check(welfare + u)
            interim[p][t] = {
                "probability": str(m.check(Fraction(self.mass[i], self.total))),
                "gains": {
                    b: str(m.check(m.check(v - u) / self.mass[i]))
                    for b, v in row.items()
                },
            }

        def expected(x):
            return str(m.check(x / self.total))

        return {
            "profile": self.plan(choices),
            "values": {p: expected(v) for p, v in values.items()},
            "welfare": expected(welfare),
            "max_gain": expected(max(gains.values())),
            "gains": {p: expected(v) for p, v in gains.items()},
            "best_responses": self.plan(br),
            "interim": interim,
        }


@dataclass
class _Entry:
    count: int
    lo: Fraction
    hi: Fraction
    low_plan: tuple
    high_plan: tuple


def _structure(g):
    """Cover one best-response relation per type plus all welfare terms."""
    m = g.m
    n = len(g.dom)
    graph = nx.empty_graph(n)
    deps = [{i} for i in range(n)]
    terms = [[] for _ in range(n)]
    extra = []
    off = set()
    for term in g.terms:
        owner = term.owner
        for j in term.scope:
            pair = tuple(sorted((g.labels[owner][0], g.labels[j][0])))
            if j != owner and pair not in g.edges:
                off.add(pair)
        if owner in term.scope:
            deps[owner].update(term.scope)
            terms[owner].append(term)
        else:
            extra.append(term)
    for s in [*deps, *(term.scope for term in extra)]:
        m.high("width", len(s) - 1)
        m.charge(len(s) * (len(s) - 1) // 2)
        graph.add_edges_from(combinations(sorted(s), 2))

    # Same NetworkX minimum-degree decomposition, with a check *before*
    # each fill clique is materialized. Pin the callback API in pyproject.
    heuristic = MinDegreeHeuristic(graph)

    def bounded_choice(adjacency):
        node = heuristic.best_node(adjacency)
        degree = len(adjacency) - 1 if node is None else len(adjacency[node])
        m.high("width", degree)
        m.charge(degree + 1, 1 + degree * degree)
        return node

    width, tree = treewidth_decomp(graph, bounded_choice)
    m.high("width", width)
    m.charge()
    root = next(iter(tree))
    bags = list(nx.bfs_tree(tree, root))
    index = {b: k for k, b in enumerate(bags)}
    parent = [None] + [index[b] for b, _ in nx.bfs_edges(tree, root)]
    home = {}
    children = [[] for _ in bags]
    order = []
    sep = []
    for k, b in enumerate(bags):
        order.append(sorted(b))
        par = parent[k]
        if par is not None:
            children[par].append(k)
        sep.append([] if par is None else sorted(b & bags[par]))
        for i in b:
            home.setdefault(i, k)

    def locate(s):
        # Among the first bags introducing each member, the last contains
        # the whole clique by running intersection.
        k = max((home[i] for i in s), default=0)
        if not bags[k].issuperset(s):
            raise RuntimeError("uncovered relation")
        return k

    owners = [[] for _ in bags]
    external = [[] for _ in bags]
    for i, s in enumerate(deps):
        owners[locate(s)].append(i)
    for term in extra:
        external[locate(term.scope)].append(term)
    volumes = []
    for k, b in enumerate(bags):
        size = prod(len(g.dom[i]) for i in b)
        volumes.append(size)
        work = 1 + len(b) + sum(1 + len(sep[j]) for j in children[k])
        work += sum(1 + len(t.scope) for t in external[k])
        for i in owners[k]:
            work += len(g.dom[i]) * (1 + sum(1 + len(t.scope) for t in terms[i]))
        # Reserve before visiting a single assignment.
        m.charge(size, size * work)
    structure = {
        "width": width,
        "bags": order,
        "parent": parent,
        "variables": [list(x) for x in g.labels],
        "off_network": [list(x) for x in sorted(off)],
        "incentive_scopes": list(map(sorted, deps)),
        "welfare_scopes": [list(t.scope) for t in g.terms],
        "factor_owners": [t.owner for t in g.terms],
        "cases": g.cases,
        "components": nx.number_connected_components(graph),
        "bag_cells": volumes,
    }
    return structure, terms, owners, external, children, sep


def _solve(g, profile):
    m = g.m
    structure, terms, owners, external, children, sep = _structure(g)
    bags = structure["bags"]
    tables = [{} for b in bags]
    for k in reversed(range(len(bags))):
        bag = bags[k]

        def local_value(k, assignment):
            val = Fraction()
            for i in owners[k]:
                scores = {}
                for a in g.dom[i]:
                    score = Fraction()
                    for t in terms[i]:
                        key = tuple(a if i == j else assignment[j] for j in t.scope)
                        score = m.check(score + t.rows[key])
                    scores[a] = score
                if m.check(max(scores.values()) - scores[assignment[i]]) > 0:
                    return None
                val = m.check(val + scores[assignment[i]])
            for t in external[k]:
                val = m.check(val + t.rows[tuple(assignment[j] for j in t.scope)])
            return val

        for row, plan in enumerate(product(*(g.dom[i] for i in bag))):
            if row % 256 == 0:
                m.charge()
            assignment = dict(zip(bag, plan))
            lo = hi = local_value(k, assignment)
            if lo is None:
                continue
            count = 1
            for j in children[k]:
                child = tables[j].get(tuple(assignment[v] for v in sep[j]))
                if child is None:
                    break
                count = m.check(count * child.count)
                lo = m.check(lo + child.lo)
                hi = m.check(hi + child.hi)
            else:
                key = tuple(assignment[v] for v in sep[k])
                entry = tables[k].get(key)
                if entry is None:
                    tables[k][key] = _Entry(count, lo, hi, plan, plan)
                else:
                    entry.count = m.check(entry.count + count)
                    if lo < entry.lo:
                        entry.lo, entry.low_plan = lo, plan
                    if hi > entry.hi:
                        entry.hi, entry.high_plan = hi, plan
    root = tables[0].get(())

    def witness(which, score):
        assignment = {}
        for k, bag in enumerate(bags):
            key = tuple(assignment[v] for v in sep[k])
            assignment.update(zip(bag, getattr(tables[k][key], which)))
        result = g.review(g.plan(assignment))
        if result["max_gain"] != "0" or result["welfare"] != str(
            m.check(score / g.total)
        ):
            raise RuntimeError("witness failed independent audit")
        return result

    result = {
        "structure": structure,
        "count": root.count if root else 0,
        "min": witness("low_plan", root.lo) if root else None,
        "max": witness("high_plan", root.hi) if root else None,
    }
    if profile is not None:
        result["audit"] = g.review(profile)
    return result


def _run(game, limits, fn):
    meter = _Meter(limits)
    try:
        result = fn(_Game(game, meter))
        meter.charge()
        report = {"status": "ok", "result": result}
    except _Budget as exc:
        report = {"status": "budget", "reason": str(exc)}
    return dict(
        report,
        stats=dict(meter.stats),
        limits=meter.limits,
        elapsed=perf_counter() - meter.start,
    )


def solve(game, *, profile=None, limits=None):
    """Count pure equilibria and report both welfare endpoints with witnesses."""
    return _run(game, limits, lambda g: _solve(g, profile))


def audit(game, profile, *, limits=None):
    """Compare a pure profile against all unilateral plans without decomposition."""
    return _run(game, limits, lambda g: g.review(profile))
