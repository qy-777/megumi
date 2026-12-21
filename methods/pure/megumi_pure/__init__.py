"""Pure Bayesian equilibria for two simultaneous decisions under a finite prior."""

from copy import deepcopy
from fractions import Fraction
from math import lcm
from collections import defaultdict

from ortools.sat.python import cp_model as cp
from megumi_solve import _prepare, _check, _budget
from megumi_budget import bounded, checkpoint, stage


def _cases(game):
    seats, menus, root, _ = _prepare(game, False)
    _check(isinstance(root, list), "expected a finite prior")
    _budget(
        sum(map(len, menus.values())) <= 64
        and all(len(a) <= 12 for m in menus.values() for a in m.values()),
        "type or menu budget",
    )
    cases = []
    for weight, first in root:
        _check(isinstance(first, dict), "expected one action per player")
        ((key, options),) = first.items()
        second = None
        table = {}
        for a, node in options.items():
            _check(isinstance(node, dict), "expected second decision")
            ((other, responses),) = node.items()
            _check(
                other[0] != key[0] and second in (None, other),
                "second decision must not observe first action",
            )
            second = other
            for b, pair in responses.items():
                _check(
                    isinstance(pair, tuple), "expected terminal after both decisions"
                )
                table[(a, b) if key[0] == seats[0] else (b, a)] = pair
        types = dict([key, second])
        cases.append((weight, tuple(types[s] for s in seats), table))
    return seats, menus, cases


def case_info(game, case, role):
    """Return the auditable [role, info] from a zero-based prior branch."""
    seats, _, cases = _cases(game)
    _check(
        type(case) is int and 0 <= case < len(cases) and role in seats,
        "unknown case or role",
    )
    return [role, cases[case][1][seats.index(role)]]


def _scope(menus, equalities):
    if equalities is None:
        return []
    _check(
        type(equalities) is list and len(equalities) <= 64, "invalid equality groups"
    )
    for group in equalities:
        _check(type(group) is list and 2 <= len(group) <= 64, "invalid equality group")
        seen = set()
        for ref in group:
            _check(
                type(ref) is list
                and len(ref) == 2
                and all(type(x) is str for x in ref),
                "invalid reference",
            )
            role, info = ref
            _check(
                role in menus and info in menus[role] and tuple(ref) not in seen,
                "unknown or duplicate information set",
            )
            labels = set(menus[role][info])
            if not seen:
                first = labels
            _check(labels == first, "different action labels")
            seen.add(tuple(ref))
    return deepcopy(equalities)


def _constraints(seats, menus, cases, groups):
    model = cp.CpModel()
    choose = {}
    for s in seats:
        for i, menu in menus[s].items():
            for a in menu:
                choose[s, i, a] = model.new_bool_var("")
            model.add_exactly_one(choose[s, i, a] for a in menu)
    for k, s in enumerate(seats):
        t = seats[1 - k]
        for i, menu in menus[s].items():
            checkpoint()
            for a in menu:
                for alt in menu:
                    if a == alt:
                        continue
                    # Unnormalized interim utility gap conditional on choosing a.
                    coeff = defaultdict(Fraction)
                    for w, types, table in cases:
                        if types[k] != i:
                            continue
                        j = types[1 - k]
                        for b in menus[t][j]:
                            base = table[(a, b) if k == 0 else (b, a)][k]
                            dev = table[(alt, b) if k == 0 else (b, alt)][k]
                            coeff[t, j, b] = bounded(
                                coeff[t, j, b] + bounded(w * bounded(base - dev))
                            )
                    scale = bounded(lcm(*(x.denominator for x in coeff.values())))
                    row = {key: int(x * scale) for key, x in coeff.items()}
                    _budget(
                        sum(map(abs, row.values())) < 2**60, "integer budget exceeded"
                    )
                    model.add(
                        sum(n * choose[key] for key, n in row.items()) >= 0
                    ).only_enforce_if(choose[s, i, a])
    # Restrict candidates only. Every deviation above still changes just one
    # decision, even when the candidate links decisions of the same player.
    for group in groups:
        s, i = group[0]
        for t, j in group[1:]:
            for a in menus[s][i]:
                model.add(choose[s, i, a] == choose[t, j, a])
    return model, choose


def _evaluate(seats, menus, cases, plans):
    _check(type(plans) is dict and set(plans) == set(seats))
    for s in seats:
        _check(type(plans[s]) is dict and set(plans[s]) == set(menus[s]))
        _check(all(a in menus[s][i] for i, a in plans[s].items()))
    # Directly accumulate the payoff of each alternative against the submitted
    # plans. This does not reuse integer coefficients or solver variables.
    totals = [Fraction(0), Fraction(0)]
    alternatives = defaultdict(Fraction)
    for w, types, table in cases:
        pair = tuple(plans[s][i] for s, i in zip(seats, types))
        for k, s in enumerate(seats):
            totals[k] += w * table[pair][k]
            i = types[k]
            for a in menus[s][i]:
                trial = list(pair)
                trial[k] = a
                alternatives[s, i, a] += w * table[tuple(trial)][k]
    for (s, i, a), payoff in alternatives.items():
        _check(payoff <= alternatives[s, i, plans[s][i]], "profitable deviation")
    return list(map(str, totals))


def pure(game, limit=1000, seconds=30, *, equalities=None):
    """Enumerate up to limit, conservatively reporting any early stop."""
    _check(
        type(limit) is int
        and 1 <= limit <= 1000
        and type(seconds) in (int, float)
        and 0 < seconds <= 60,
        "bad search budget",
    )
    seats, menus, cases = _cases(game)
    groups = _scope(menus, equalities)
    with stage("cp_build"):
        model, choose = _constraints(seats, menus, cases, groups)
    solutions = []

    class Collect(cp.CpSolverSolutionCallback):
        def on_solution_callback(self):
            plans = {s: {} for s in seats}
            for (s, i, a), var in choose.items():
                if self.boolean_value(var):
                    plans[s][i] = a
            solutions.append(
                dict(plans=plans, values=_evaluate(seats, menus, cases, plans))
            )
            if len(solutions) >= limit:
                self.stop_search()

    solver = cp.CpSolver()
    solver.parameters.enumerate_all_solutions = True
    solver.parameters.num_search_workers = 1
    solver.parameters.max_time_in_seconds = seconds
    with stage("cp_search"):
        status = solver.solve(model, Collect())
    _check(status != cp.MODEL_INVALID, "CP-SAT rejected model")
    done = len(solutions) < limit and status in (cp.OPTIMAL, cp.INFEASIBLE)
    reason = "complete" if done else ("limit" if len(solutions) == limit else "timeout")
    result = dict(players=seats, complete=done, status=reason, solutions=solutions)
    if groups:
        result["equalities"] = groups
    return result


def verify_pure(game, result, *, equalities=None):
    """For complete submissions exclude all supplied solutions and prove infeasibility."""
    seats, menus, cases = _cases(game)
    groups = _scope(menus, equalities)
    _check(
        type(result) is dict
        and set(result)
        == (
            {"players", "complete", "status", "solutions"}
            | ({"equalities"} if groups else set())
        )
        and result.get("equalities", []) == groups
        and result["players"] == seats
        and type(result["complete"]) is bool
        and result["status"] in ("complete", "limit", "timeout")
        and result["complete"] == (result["status"] == "complete")
    )
    solutions = result["solutions"]
    _check(type(solutions) is list and len(solutions) <= 1000)
    _check(result["status"] != "limit" or solutions)
    with stage("cp_build"):
        model, choose = _constraints(seats, menus, cases, groups)
    seen = set()
    for sol in solutions:
        _check(type(sol) is dict and set(sol) == {"plans", "values"})
        plans = sol["plans"]
        _check(_evaluate(seats, menus, cases, plans) == sol["values"], "wrong payoff")
        for group in groups:
            _check(len({plans[s][i] for s, i in group}) == 1, "outside declared scope")
        keys = tuple((s, i, plans[s][i]) for s in seats for i in menus[s])
        _check(keys not in seen, "duplicate")
        seen.add(keys)
        model.add_bool_or(choose[key].Not() for key in keys)
    if result["complete"]:
        solver = cp.CpSolver()
        solver.parameters.num_search_workers = 1
        solver.parameters.max_time_in_seconds = 60
        with stage("cp_exhaustion"):
            _check(solver.solve(model) == cp.INFEASIBLE, "exhaustion not proved")
    return len(solutions)
