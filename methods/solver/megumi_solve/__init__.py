"""Two-player solvers. See dynamic for multiplayer correlated strategies."""

from fractions import Fraction
from itertools import product
from math import prod, isfinite

from megumi_budget import BudgetExceeded, bounded, checkpoint, high, increment, stage

TOL = 1e-7
_EXACT_TOL = Fraction(1, 10**7)


def _check(ok, msg="invalid game tree"):
    if not ok:
        raise ValueError(msg)


def _budget(ok, msg):
    if not ok:
        raise BudgetExceeded(msg)


def _label(x):
    return type(x) is str and 0 < len(x) <= 1024


def _prepare(game, zero, *, multi=False):
    if not isinstance(game, dict):
        from megumi_methods import tree

        game = tree(game, limit=4096)
    _check(set(game) == {"players", "root"})
    seats = game["players"]
    _check(
        type(seats) is list
        and (2 <= len(seats) <= 12 if multi else len(seats) == 2)
        and all(map(_label, seats))
        and len(set(seats)) == len(seats),
        "need 2-12 distinct players" if multi else "need two distinct players",
    )
    menus = {s: {} for s in seats}
    recall = {}
    count = 0

    def visit(node, history, depth):
        nonlocal count
        count += 1
        high("nodes", count)
        high("depth", depth)
        _budget(depth <= 64 and count <= 4096, "tree budget exceeded")
        _check(type(node) is dict)
        if set(node) == {"payoffs"}:
            raw = node["payoffs"]
            _check(
                type(raw) is list
                and len(raw) == len(seats)
                and all(
                    type(x) is str
                    and 0 < len(x) <= 64
                    and all(c in "-0123456789/" for c in x)
                    for x in raw
                )
            )
            try:
                pair = tuple(map(Fraction, raw))
            except ZeroDivisionError as exc:
                raise ValueError("bad payoff") from exc
            _check(max(map(abs, pair)) <= 10**6, "payoff out of range")
            _check(not zero or sum(pair) == 0, "requires zero-sum at every leaf")
            increment("leaves")
            return tuple(map(bounded, pair))
        chance = set(node) == {"chance"}
        _check(chance or set(node) == {"player", "info", "actions"})
        edges = node["chance" if chance else "actions"]
        _check(
            type(edges) is list
            and 0 < len(edges) <= 4096
            and all(type(e) is list and len(e) == 2 for e in edges)
        )
        keys = tuple(e[0] for e in edges)
        if chance:
            _check(all(type(k) is int and 0 < k < 2**63 for k in keys))
            total = sum(keys)
            return [
                (bounded(Fraction(w, total)), visit(child, history, depth + 1))
                for w, child in edges
            ]
        s, i = node["player"], node["info"]
        _check(
            _label(s)
            and s in seats
            and _label(i)
            and all(map(_label, keys))
            and len(set(keys)) == len(keys)
        )
        _check(
            menus[s].setdefault(i, keys) == keys, "inconsistent information set menu"
        )
        _check(recall.setdefault((s, i), history[s]) == history[s], "imperfect recall")
        high("infosets", len(recall))
        return {
            (s, i): {
                a: visit(child, {**history, s: history[s] + ((i, a),)}, depth + 1)
                for a, child in edges
            }
        }

    with stage("parse"):
        root = visit(game["root"], dict.fromkeys(seats, ()), 0)
    for k, m in enumerate(menus.values()):
        high(f"plans_{k}", prod(map(len, m.values())))
        high(f"sequences_{k}", 1 + sum(map(len, m.values())))
    return seats, menus, root, count


def _sum(terms):
    total = Fraction(0)
    for term in terms:
        total = bounded(total + bounded(term))
    return total


def _evaluate(node, plans):
    if isinstance(node, tuple):
        return node
    if isinstance(node, list):
        pairs = [(w, _evaluate(child, plans)) for w, child in node]
        return tuple(_sum(w * v[k] for w, v in pairs) for k in range(len(plans)))
    (((s, i), children),) = node.items()
    return _evaluate(children[plans[s][i]], plans)


def _matrix(game, method):
    _check(method in ("lp", "support"), "unknown method")
    seats, menus, root, count = _prepare(game, method == "lp")
    sizes = [prod(map(len, menus[s].values())) for s in seats]
    high("plans", max(sizes))
    high("cells", prod(sizes))
    _budget(
        max(sizes) <= (6 if method == "support" else 256)
        and prod(sizes) * count <= 2_000_000,
        f"plan budget exceeded: {sizes}",
    )
    with stage("matrix"):
        plans = [
            [dict(zip(m, actions)) for actions in product(*m.values())]
            for m in menus.values()
        ]
        cells = []
        for x in plans[0]:
            checkpoint()
            cells.append([_evaluate(root, dict(zip(seats, (x, y)))) for y in plans[1]])
            increment("matrix_rows")
    return seats, plans, cells


def _audit(cells, x, y):
    # Interpret the submitted binary64 weights exactly after normalization.
    def rational(mix):
        weights = [Fraction(float(v)) for v in mix]
        total = _sum(weights)
        return [bounded(v / total) for v in weights]

    x, y = rational(x), rational(y)
    rows = [_sum(w * u for w, (u, _) in zip(y, row)) for row in cells]
    cols = [_sum(w * v for w, (_, v) in zip(x, col)) for col in zip(*cells)]
    u = _sum(r * w for r, w in zip(rows, x))
    v = _sum(c * w for c, w in zip(cols, y))
    return [float(u), float(v)], [bounded(max(rows) - u), bounded(max(cols) - v)]


def solve(game, method="support"):
    """Return one checked mixed Nash candidate over complete contingent plans."""
    seats, plans, cells = _matrix(game, method)
    with stage("plan_search"):
        return _search(method, seats, plans, cells)


def _search(method, seats, plans, cells):
    import nashpy as nash
    import numpy as np

    matrices = np.asarray(cells, dtype=float).transpose(2, 0, 1)
    if method == "lp":
        candidates = [nash.Game(matrices[0]).linear_program()]
    else:
        candidates = nash.Game(*matrices).support_enumeration()
    for pair in candidates:
        if any(
            not np.isfinite(p).all() or min(p) < -TOL or abs(sum(p) - 1) > TOL
            for p in pair
        ):
            continue
        pair = [np.maximum(p, 0) / np.maximum(p, 0).sum() for p in pair]
        with stage("plan_check"):
            values, gains = _audit(cells, *pair)
        if max(gains) <= _EXACT_TOL:
            strategies = {
                s: [
                    dict(plan=plan, probability=float(p))
                    for plan, p in zip(options, mix)
                    if p > 0
                ]
                for s, options, mix in zip(seats, plans, pair)
            }
            return dict(
                method=method,
                players=seats,
                strategies=strategies,
                values=values,
                gains=list(map(float, gains)),
            )
    raise ValueError("no candidate passed the deviation check")


def _number(x):
    return type(x) in (int, float) and abs(x) < 1e100 and isfinite(x)


def verify(game, result):
    """Rebuild the game; check legal mixtures and all unilateral pure deviations."""
    _check(
        type(result) is dict
        and set(result) == {"method", "players", "strategies", "values", "gains"},
        "bad result",
    )
    seats, plans, cells = _matrix(game, result["method"])
    import numpy as np

    mixes = []
    strategies = result["strategies"]
    _check(
        result["players"] == seats
        and type(strategies) is dict
        and set(strategies) == set(seats),
        "wrong players",
    )
    for s, options in zip(seats, plans):
        entries = strategies[s]
        _check(type(entries) is list and 0 < len(entries) <= len(options))
        mix = np.zeros(len(options))
        for entry in entries:
            _check(type(entry) is dict and set(entry) == {"probability", "plan"})
            p = entry["probability"]
            idx = options.index(entry["plan"])
            _check(_number(p) and 0 < p <= 1 and mix[idx] == 0, "bad strategy")
            mix[idx] = p
        _check(abs(mix.sum() - 1) <= 1e-12, "bad mass")
        mixes.append(mix)
    values, gains = _audit(cells, *mixes)
    for key, actual in zip(("values", "gains"), (values, gains)):
        claims = result[key]
        _check(
            type(claims) is list
            and len(claims) == 2
            and all(_number(x) and abs(x - y) <= TOL for x, y in zip(claims, actual)),
            key,
        )
    _check(max(gains) <= _EXACT_TOL, "profitable deviation")
    return list(map(float, gains))


def _sequence_tree(game, general_sum):
    _check(type(general_sum) is bool, "expected boolean general_sum")
    if not isinstance(game, dict):
        from megumi_methods import tree

        game = tree(game, limit=1024)
    seats, menus, root, count = _prepare(game, not general_sum)
    _budget(
        count <= 1024 and sum(len(m) for m in menus.values()) <= 128,
        "sequence budget exceeded",
    )
    return seats, menus, root


def sequence(game, *, general_sum=False):
    """Solve directly in extensive form, returning exact behavioral probabilities."""
    seats, menus, root = _sequence_tree(game, general_sum)
    # Gambit efglcp.cc builds A(1,n,0,n), including two empty sequences
    # and two root constraints. Count scalar slots, not bytes or pivot work.
    n = 4 + sum(1 + len(a) for m in menus.values() for a in m.values())
    high("cells", n * (n + 1))
    import pygambit as gb

    g = gb.Game.new_tree(players=["first", "second"])
    infos = {}
    outcomes = {}

    def append(node, position):
        if isinstance(node, tuple):
            if node not in outcomes:
                outcomes[node] = g.add_outcome(
                    f"u{len(outcomes)}", [gb.Rational(str(x)) for x in node]
                )
            g.set_outcome(position, outcomes[node])
            return
        if isinstance(node, list):
            g.append_move(
                position, g.players.chance, [str(j) for j in range(len(node))]
            )
            g.set_chance_probs(position.infoset, [gb.Rational(str(w)) for w, _ in node])
            children = [child for _, child in node]
        else:
            ((key, options),) = node.items()
            if key in infos:
                g.append_infoset(position, infos[key])
            else:
                player = list(g.players)[seats.index(key[0])]
                g.append_move(position, player, [str(j) for j in range(len(options))])
                infos[key] = position.infoset
            children = options.values()
        for j, child in enumerate(children):
            append(child, position.children[str(j)])

    with stage("gambit_build"):
        append(root, g.root)
    with stage("lcp"):
        computation = gb.nash.lcp_solve(g, rational=True, use_strategic=False)
    _check(not computation.use_strategic, "unexpected strategic expansion")
    last = None
    for profile in computation.equilibria:
        increment("candidates")
        try:
            behavior = {s: {} for s in seats}
            for (s, i), info in infos.items():
                probs = [str(Fraction(str(profile[a]))) for a in info.actions]
                behavior[s][i] = dict(zip(menus[s][i], probs, strict=True))
            audit = _behavior_audit(root, seats, menus, behavior)
            _check(audit["passed"], "behavior failed deviation check")
            _check(
                audit["values"] == [str(profile.payoff(p)) for p in g.players],
                "payoff mismatch",
            )
        except BudgetExceeded:
            raise
        except ValueError as error:
            last = error
            continue
        return dict(
            players=seats,
            behavior=behavior,
            values=audit["values"],
            gains=audit["gains"],
        )
    raise ValueError("no verified LCP candidate") from last


def audit_behavior(game, behavior, *, general_sum=False):
    """Evaluate any legal behavior, including profitable deviations, without Gambit."""
    seats, menus, root = _sequence_tree(game, general_sum)
    return _behavior_audit(root, seats, menus, behavior)


def _behavior_audit(root, seats, menus, behavior):
    _check(type(behavior) is dict and set(behavior) == set(seats))
    mass_error = []
    for s in seats:
        error = 0
        _check(type(behavior[s]) is dict and set(behavior[s]) == set(menus[s]))
        for i, actions in menus[s].items():
            dist = behavior[s][i]
            _check(type(dist) is dict and set(dist) == set(actions))
            total = 0
            for p in dist.values():
                _check(
                    type(p) is str
                    and 0 < len(p) <= 1024
                    and all(c in "0123456789/" for c in p)
                )
                try:
                    prob = Fraction(p)
                except ZeroDivisionError as exc:
                    raise ValueError("bad probability") from exc
                _check(str(prob) == p and 0 <= prob <= 1)
                total = bounded(total + bounded(prob))
            error = max(error, abs(total - 1))
            _check(error == 0, "bad mass")
        mass_error.append(float(error))

    def value(node):
        if isinstance(node, tuple):
            return node
        pair = [Fraction(0), Fraction(0)]
        if isinstance(node, list):
            branches = node
        else:
            (((s, i), options),) = node.items()
            branches = (
                (Fraction(behavior[s][i][a]), child) for a, child in options.items()
            )
        for probability, child in branches:
            for k, payoff in enumerate(value(child)):
                pair[k] = bounded(pair[k] + bounded(probability * payoff))
        return pair

    with stage("baseline"):
        pair = value(root)
    responses = [_response(root, behavior, s, k) for k, s in enumerate(seats)]
    exact, best, residual, objective_error = map(list, zip(*responses))
    gaps = [bounded(u - v) for u, v in zip(exact, pair)]
    _check(min(gaps) >= 0, "best response below baseline")
    gains = list(map(float, gaps))
    return dict(
        players=seats,
        values=list(map(str, pair)),
        gains=gains,
        best=best,
        max_gain=max(gains),
        mass_error=mass_error,
        flow_error=residual,
        exact_best=list(map(str, exact)),
        exact_gains=list(map(str, gaps)),
        objective_error=objective_error,
        passed=max(gaps) <= _EXACT_TOL,
    )


def verify_sequence(game, result, *, general_sum=False):
    """Re-evaluate a submitted behavioral profile without invoking Gambit."""
    _check(
        type(result) is dict
        and set(result) == {"players", "behavior", "values", "gains"}
    )
    audit = audit_behavior(game, result["behavior"], general_sum=general_sum)
    _check(result["players"] == audit["players"])
    _check(audit["passed"], "behavior failed deviation check")
    values, gains = audit["values"], audit["gains"]
    _check(
        result["values"] == values
        and type(result["gains"]) is list
        and len(result["gains"]) == 2
        and all(
            _number(x) and abs(x - y) <= TOL for x, y in zip(result["gains"], gains)
        ),
        "bad behavior claims",
    )
    return gains


def _response(root, behavior, seat, k):
    """HiGHS best response in realization weights against a fixed opponent."""
    import numpy as np
    from scipy.optimize import linprog

    # Column zero is the empty sequence. Perfect recall guarantees a unique
    # preceding own sequence at each information set, even off the path.
    index = {
        (i, a): j
        for j, (i, a) in enumerate(
            ((i, a) for i, menu in behavior[seat].items() for a in menu), 1
        )
    }
    rows = {i: j for j, i in enumerate(behavior[seat], 1)}
    high("cells", (1 + len(rows)) * (1 + len(index)))
    flow = np.zeros((1 + len(rows), 1 + len(index)))
    flow[0, 0] = 1
    rhs = np.zeros(len(flow))
    rhs[0] = 1
    parents = {}
    reward = [Fraction(0)] * (1 + len(index))

    def visit(node, prev, mass):
        if isinstance(node, tuple):
            reward[prev] = bounded(reward[prev] + bounded(mass * node[k]))
        elif isinstance(node, list):
            for w, child in node:
                visit(child, prev, bounded(mass * w))
        else:
            (((s, i), options),) = node.items()
            for action, child in options.items():
                if s == seat:
                    parents.setdefault(i, prev)
                    j = index[i, action]
                    flow[rows[i], prev] = -1
                    flow[rows[i], j] = 1
                    visit(child, j, mass)
                else:
                    visit(child, prev, bounded(mass * Fraction(behavior[s][i][action])))

    with stage("flow_build"):
        visit(root, 0, Fraction(1))
    high(f"flow_nnz_{k}", int(np.count_nonzero(flow)))
    # Each information set has one preceding own sequence (perfect recall).
    # Its first DFS visit precedes those of all descendants, regardless of
    # submission order. Sum across distinct possible observations, taking
    # one maximum per information set only after combining hidden histories.
    with stage("exact_response"):
        continuation = reward.copy()
        for i in reversed(parents):
            prev = parents[i]
            optimum = max(continuation[index[i, a]] for a in behavior[seat][i])
            continuation[prev] = bounded(continuation[prev] + optimum)
        exact = continuation[0]

    with stage("highs"):
        res = linprog(
            -np.array(reward, dtype=float),
            A_eq=flow,
            b_eq=rhs,
            method="highs",
            options={
                "dual_feasibility_tolerance": 1e-10,
                "primal_feasibility_tolerance": 1e-10,
            },
        )
    _check(res.success, "could not verify deviation")
    _check(np.all(np.isfinite(res.x)) and isfinite(res.fun), "nonfinite response")
    error = float(np.max(np.abs(flow @ res.x - rhs)))
    _check(
        error <= TOL and res.x.min() >= -TOL,
        "invalid response flow",
    )
    # Never use the difference of rounded utility levels to certify a gap.
    # Check the submitted LP point as well as the backend objective.
    point_value = _sum(w * Fraction(float(x)) for w, x in zip(reward, res.x))
    reported = bounded(Fraction(float(-res.fun)))
    discrepancy = max(
        abs(bounded(exact - point_value)),
        abs(bounded(reported - point_value)),
        abs(bounded(reported - exact)),
    )
    _check(discrepancy <= _EXACT_TOL, "inconsistent response objective")
    return exact, float(-res.fun), error, float(discrepancy)
