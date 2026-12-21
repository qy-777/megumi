"""External BR check using a separate realization-flow LP on raw input edges."""

from collections import defaultdict
from fractions import Fraction as F


def check_response(raw, library, support, test):
    import numpy as np
    from scipy.optimize import linprog

    seat = test["player"]
    index = raw["players"].index(seat)
    rec = test["recommendation"]
    # Build one sequence variable per own action history. All opponents'
    # simultaneous submissions and all branches of nature are private to the judge.
    objective = defaultdict(F)
    constraints = {None: {(): 1}}
    columns = {(): 0}

    def traverse(node, seq, weight, policies):
        if "payoffs" in node:
            objective[seq] += weight * F(node["payoffs"][index])
        elif "chance" in node:
            total = sum(w for w, _ in node["chance"])
            for w, nxt in node["chance"]:
                traverse(nxt, seq, weight * F(w, total), policies)
        elif node["player"] == seat:
            info = node["info"]
            row = {seq: -1}
            for action, nxt in node["actions"]:
                child = (*seq, (info, action))
                columns.setdefault(child, len(columns))
                row[child] = 1
                traverse(nxt, child, weight, policies)
            assert constraints.setdefault(info, row) == row
        else:
            prescribed = policies[node["player"]][node["info"]]
            traverse(dict(node["actions"])[prescribed], seq, weight, policies)

    mass = F()
    for p in support:
        if p["profile"][index] == rec:
            weight = F(p["probability"])
            mass += weight
            policies = {
                s: library[s][j]
                for s, j in zip(raw["players"], p["profile"], strict=True)
            }
            traverse(raw["root"], (), weight, policies)
    assert mass == F(test["mass"])

    def score(plan):
        return (
            sum(v for seq, v in objective.items() if all(plan[i] == a for i, a in seq))
            / mass
        )

    assert score(library[seat][rec]) == F(test["base"])
    assert score(test["plan"]) == F(test["best"])
    aeq = np.zeros((len(constraints), len(columns)))
    for j, row in enumerate(constraints.values()):
        for seq, coefficient in row.items():
            aeq[j, columns[seq]] = coefficient
    rhs = np.zeros(len(aeq))
    rhs[0] = 1
    answer = linprog(
        [-float(objective[seq] / mass) for seq in columns],
        A_eq=aeq,
        b_eq=rhs,
        method="highs",
    )
    assert answer.success
    error = abs(answer.fun + float(F(test["best"])))
    residual = max(abs(aeq @ answer.x - rhs))
    assert error < 1e-8 and residual < 1e-8 and min(answer.x) >= -1e-8
    return {
        "player": seat,
        "rec": rec,
        "sequences": len(columns),
        "lp": -answer.fun,
        "gap": float(error),
        "residual": float(residual),
    }


def verify(raw, result):
    return [
        [
            check_response(raw, result["library"], entry["support"], test)
            for test in entry["audit"]
        ]
        for entry in result["trace"]
    ]
