"""Finite perfect-recall games. The mediator reveals only one's own full plan."""

from collections import defaultdict
from fractions import Fraction as F
from itertools import product
from math import prod

from megumi_budget import bounded, checkpoint, high, stage

from . import _budget, _check, _evaluate, _prepare, _sum


def _validate(seats, menus, library):
    _check(type(library) is dict and library.keys() == menus.keys(), "bad players")
    for s in seats:
        plans = library[s]
        _check(type(plans) is list and plans, "empty library")
        seen = set()
        for plan in plans:
            _check(
                type(plan) is dict and plan.keys() == menus[s].keys(),
                "missing information set",
            )
            key = tuple(plan[i] for i in menus[s])
            _check(
                all(plan[i] in actions for i, actions in menus[s].items()),
                "illegal action",
            )
            _check(key not in seen, "duplicate plan")
            seen.add(key)


def _rows(seats, library, support):
    _check(type(support) is list and support, "empty support")
    seen = set()
    for row in support:
        _check(type(row) is dict and set(row) == {"profile", "probability"}, "bad row")
        p = row["profile"]
        _check(
            type(p) is list
            and len(p) == len(seats)
            and all(
                type(j) is int and 0 <= j < len(library[s]) for s, j in zip(seats, p)
            ),
            "bad profile",
        )
        _check(tuple(p) not in seen, "duplicate profile")
        seen.add(tuple(p))
        _check(type(row["probability"]) is str, "expected rational string")
        w = bounded(F(row["probability"]))
        _check(w > 0, "nonpositive mass")
        yield tuple(p), w


def _plans(seats, library, p):
    return {s: library[s][j] for s, j in zip(seats, p)}


def _response(root, k, s, menu, rec, group):
    # Each profile keeps the opponents' joint plan fixed along the entire path.
    parent = {}
    reach, reward = defaultdict(F), defaultdict(F)

    def visit(node, plans, prev, mass, obey):
        if isinstance(node, tuple):
            reward[prev] = bounded(reward[prev] + bounded(mass * node[k]))
        elif isinstance(node, list):
            for w, child in node:
                visit(child, plans, prev, bounded(mass * w), obey)
        else:
            (((player, i), options),) = node.items()
            if player != s:
                visit(options[plans[player][i]], plans, prev, mass, obey)
                return
            parent[i] = prev
            if obey:
                reach[i] = bounded(reach[i] + mass)
            for a, child in options.items():
                visit(child, plans, (i, a), mass, obey and a == rec[i])

    for plans, weight in group:
        checkpoint()
        visit(root, plans, None, weight, True)

    return _backup(menu, rec, group, parent, reach, reward)


def _backup(menu, rec, group, parent, reach, reward):
    # DFS menu order is topological by perfect recall, even across profiles.
    follow, best = reward.copy(), reward.copy()
    plan, arrivals = {}, []
    mass = _sum(w for _, w in group)
    for i in reversed(menu):
        plan[i] = max(menu[i], key=lambda a: best[i, a])
        if i not in parent:
            continue
        prev = parent[i]
        old, new = follow[i, rec[i]], best[i, plan[i]]
        if reach[i]:
            arrivals.append(
                {
                    "info": i,
                    "reach": str(bounded(reach[i] / mass)),
                    "base": str(bounded(old / reach[i])),
                    "best": str(bounded(new / reach[i])),
                    "gain": str(bounded(bounded(new - old) / reach[i])),
                }
            )
        follow[prev] = bounded(follow[prev] + old)
        best[prev] = bounded(best[prev] + new)
    return {
        "mass": str(mass),
        "base": str(bounded(follow[None] / mass)),
        "best": str(bounded(best[None] / mass)),
        "gain": str(bounded(bounded(best[None] - follow[None]) / mass)),
        "plan": plan,
        "arrivals": arrivals,
    }


def _audit(parsed, library, support):
    seats, menus, root, _ = parsed
    _validate(seats, menus, library)
    rows = list(_rows(seats, library, support))
    _check(_sum(w for _, w in rows) == 1, "mass must sum to one")
    return _report(
        seats,
        library,
        rows,
        lambda k, s, rec, group: _response(root, k, s, menus[s], rec, group),
    )


def _report(seats, library, rows, respond):
    values, audit_rows = [], []
    with stage("responses"):
        for k, s in enumerate(seats):
            groups = defaultdict(list)
            for p, w in rows:
                groups[p[k]].append((_plans(seats, library, p), w))
            value = F()
            for r, group in groups.items():
                row = respond(k, s, library[s][r], group)
                value = bounded(value + bounded(F(row["mass"]) * F(row["base"])))
                audit_rows.append(dict(player=s, recommendation=r, **row))
            values.append(str(value))
    return {
        "values": values,
        "audit": audit_rows,
        "max_gain": str(max(F(row["gain"]) for row in audit_rows)),
        "max_arrival_gain": str(
            max(
                (F(v["gain"]) for row in audit_rows for v in row["arrivals"]),
                default=F(),
            )
        ),
    }


def audit(game, library, support):
    """Exact recommendation and on-path continuation gains for a submitted law."""
    return _audit(_prepare(game, False, multi=True), library, support)


def independent(game, library, marginals):
    """No mediator. Each seat draws a private plan independently."""
    parsed = _prepare(game, False, multi=True)
    seats, menus, _, _ = parsed
    _validate(seats, menus, library)
    support = _product(seats, library, marginals)
    return _independent(seats, support, _audit(parsed, library, support))


def _product(seats, library, marginals, reserve=lambda n: None):
    _check(
        type(marginals) is dict and marginals.keys() == library.keys(), "bad marginals"
    )
    choices = []
    for s in seats:
        raw = marginals[s]
        _check(
            type(raw) is list
            and len(raw) == len(library[s])
            and all(type(x) is str for x in raw),
            "bad marginal",
        )
        law = [bounded(F(x)) for x in raw]
        _check(min(law) >= 0 and _sum(law) == 1, "invalid marginal")
        choices.append([(i, w) for i, w in enumerate(law) if w])
    _budget(prod(map(len, choices)) <= 65536, "product support too large")
    reserve(prod(map(len, choices)))
    return [
        {
            "profile": [j for j, w in combo],
            "probability": str(bounded(prod(w for j, w in combo))),
        }
        for combo in product(*choices)
    ]


def _independent(seats, support, report):
    report["gains"] = [
        str(
            bounded(
                max(F(r["best"]) for r in report["audit"] if r["player"] == s) - F(v)
            )
        )
        for s, v in zip(seats, report["values"])
    ]
    return dict(support=support, **report)


def _restricted(parsed, library, evaluate=_evaluate):
    import numpy as np
    from scipy.optimize import linprog

    seats, _menus, root, _ = parsed
    sizes = [len(library[s]) for s in seats]
    n = prod(sizes)
    m = sum(j * (j - 1) for j in sizes)
    high("plans", max(sizes))
    high("cells", n * (m + len(seats)))
    _budget(
        n <= 65536 and n * (m + len(seats)) <= 2000000, "restricted CE budget exceeded"
    )
    with stage("payoffs"):
        table = {}
        for p in product(*(range(j) for j in sizes)):
            checkpoint()
            table[p] = evaluate(root, _plans(seats, library, p))
    with stage("constraints"):
        A = np.zeros((m, n))
        rows = [
            (k, r, d)
            for k, size in enumerate(sizes)
            for r in range(size)
            for d in range(size)
            if r != d
        ]
        for i, (k, r, d) in enumerate(rows):
            checkpoint()
            for j, (p, values) in enumerate(table.items()):
                if p[k] == r:
                    A[i, j] = bounded(table[p[:k] + (d,) + p[k + 1 :]][k] - values[k])
    with stage("highs"):
        result = linprog(
            [-float(_sum(v)) for v in table.values()],
            A_ub=A if m else None,
            b_ub=np.zeros(m) if m else None,
            A_eq=np.ones((1, n)),
            b_eq=[1.0],
            method="highs",
            options={
                "primal_feasibility_tolerance": 1e-10,
                "dual_feasibility_tolerance": 1e-10,
            },
        )
    _check(
        result.success
        and np.isfinite(result.x).all()
        and min(result.x) >= -1e-10
        and abs(sum(result.x) - 1) <= 1e-9,
        "invalid LP point",
    )
    weights = [F(float(max(x, 0))) for x in result.x]
    total = _sum(weights)
    law = {p: bounded(w / total) for p, w in zip(table, weights) if w}
    support = [{"profile": list(p), "probability": str(w)} for p, w in law.items()]
    gap = F()
    for k, r, d in rows:
        checkpoint()
        mass = _sum(w for p, w in law.items() if p[k] == r)
        if mass:
            delta = _sum(
                w * bounded(table[p[:k] + (d,) + p[k + 1 :]][k] - table[p][k])
                for p, w in law.items()
                if p[k] == r
            )
            gap = max(gap, bounded(delta / mass))
    return support, gap


def search(game, initial=None, *, rounds=20, tolerance="1/10000000"):
    """Grow a restricted strategic-form CE by exact conditional responses."""
    _check(type(rounds) is int and rounds > 0, "invalid round limit")
    _check(type(tolerance) is str and F(tolerance) >= 0, "invalid tolerance")
    parsed = _prepare(game, False, multi=True)
    seats, menus, _, _ = parsed
    if initial is None:
        initial = {
            s: [{i: actions[0] for i, actions in menu.items()}]
            for s, menu in menus.items()
        }
    _validate(seats, menus, initial)
    return _grow(
        seats,
        initial,
        rounds,
        tolerance,
        lambda lib: _restricted(parsed, lib),
        lambda lib, law: _audit(parsed, lib, law),
    )


def _grow(seats, initial, rounds, tolerance, restrict, check):
    eps = F(tolerance)
    library = {s: list(initial[s]) for s in seats}
    trace = []
    for iteration in range(rounds):
        support, gap = restrict(library)
        report = check(library, support)
        updates = {s: [] for s in seats}
        for row in report["audit"]:
            s, plan = row["player"], row["plan"]
            if (
                F(row["gain"]) > eps
                and plan not in library[s]
                and plan not in updates[s]
            ):
                updates[s].append(plan)
        trace.append(
            dict(
                sizes=list(map(len, library.values())),
                support=support,
                restricted_gain=str(gap),
                **report,
            )
        )
        _check(
            gap <= F(report["max_gain"]),
            "restricted response exceeds unrestricted value",
        )
        if gap > eps:
            status = "numerical"
        elif not any(updates.values()):
            _check(
                all(F(r["gain"]) <= eps for r in report["audit"]), "response mismatch"
            )
            status = "verified"
        elif iteration + 1 == rounds:
            status = "limit"
        else:
            for s in seats:
                library[s].extend(updates[s])
            continue
        return dict(
            status=status,
            tolerance=tolerance,
            library=library,
            support=support,
            trace=trace,
            **report,
        )
