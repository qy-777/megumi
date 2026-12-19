"""Bounded, private rolling estimates. Actual plans always come from the current legal menu."""

from collections import Counter

from ._compile import costs_for
from ._history import matches
from ._planning import departure, refill

MAX_TRANSITIONS = 4096


class Planner:
    def __init__(self, d, person, policy):
        self.rounds = d["rounds"]
        self.cycle = d.get("cycle", {})
        self.horizon = person["horizon"]
        self.owner = person["id"]
        self.capacity = person["energy"]
        self.options = {}
        self.energy = policy.evaluation.weights.get(("energy", None, None), 0)
        forecasts = {(f["kind"], f["action"], f.get("peer", -1)): f for f in person["forecasts"]}
        self.history = {k: f["history"] for k, f in forecasts.items() if f.get("history")}
        self.order = policy.evaluation.order
        self.prices = {}
        self.values = {}
        self.sources = {}
        for key, row in policy.menu.items():
            tag, j = row["kind"], row["index"]
            order = self.order[key]
            self.sources[key] = order[:3]
            forecast = forecasts.get(policy.evaluation.sources[key])
            cost = {
                "energy": row["cost"],
                **{axis: v * row.get("quantity", 1) for axis, v in costs_for(d, tag, j).items()},
            }
            if tag == "move":
                value = -cost["energy"] * self.energy
                for axis, v in cost.items():
                    if axis != "energy":
                        value -= policy.evaluation.weights.get(("supply", int(axis[1:]), None), 0) * v
                a = {}
            elif forecast is not None:
                value = policy.evaluation.options[key]
                # Keep only public prerequisites. No other person's state or forecasts.
                a = d["actions"][j]
                uncertain = "hiddenEnv" in a or a.get("hiddenBy", -1) != -1
                a = {
                    k: a[k]
                    for k in (
                        "place",
                        "requires",
                        "once",
                        "near",
                        "deadline",
                        "every",
                        "follow",
                        "interrupt",
                        "checks",
                        "condition",
                        "anyCheck",
                        "needs",
                        "sellerNeeds",
                        "process",
                        "directed",
                        "offer",
                    )
                    if k in a
                }
                a["uncertain"] = uncertain
            else:
                continue
            self.prices[key] = cost
            self.options[key] = (row, forecast or {}, a)
            self.values[key] = value

    def future(self, key, step, place, phase, done, info):
        row, f, a = self.options[key]
        tag, aid, _ = self.sources[key]
        if (
            tag not in ("ask", "task", "offer")
            or a.get("condition")
            or a.get("anyCheck")
            or a.get("process")
        ):
            return False
        deadline = a.get("deadline") or self.rounds
        if tag in ("ask", "offer"):
            deadline -= 1 + int(tag == "ask" and a["follow"])
        if step > deadline or a["place"] not in (-1, place):
            return False
        period = a.get("every", 1)
        if (step - 1) % period:
            return False
        if phase.get("replyOnly") and not (
            a.get("interrupt")
            or period > 1
            or step == (deadline if tag != "task" else a.get("deadline"))
        ):
            return False
        before = a.get("requires", -1)
        if before != -1 and before not in done or a.get("once") and aid in done and tag != "offer":
            return False
        for dep in a.get("sellerNeeds" if tag == "offer" else "needs", []):
            if dep["person"] == self.owner:
                if dep["action"] not in done:
                    return False
            elif not info["visible"].get(f"doner{dep['person']}_{dep['action']}"):
                return False
        if tag == "offer":
            o = a["offer"]
            if info["visible"].get(f"s{o['give']}r{self.owner}", -1) < o["amount"]:
                return False
        if tag == "ask" and info["visible"].get(f"pendingr{self.owner}_{aid}", 0) > 0:
            return False
        if tag != "offer" and a["near"] and row["peer"]:
            if info["visible"][f"locr{self.owner}"] == place:
                if row["peer"] not in (info.get("present") or []):
                    return False
            elif f.get("meetAt", a["place"]) != place:
                return False
        for c in a.get("checks", []):
            k = c["kind"]
            if not (
                k == "since"
                and step >= c["value"]
                or k == "done"
                and c["ref"] in done
                or k == "at"
                and c["ref"] == place
            ):
                return False
        return True

    def choose(self, policy, info, allowed, draw):
        start = info["turn"] + 1
        end = min(self.rounds, start + self.horizon - 1)
        limits = set()
        report = {
            "horizon": self.horizon,
            "expanded": 0,
            "reason": "no_positive_path",
            "estimate": 0,
            "path": [],
            "limits": [],
        }
        if policy.evaluation.actual(policy.names, policy.signals, info) is None:
            return "idle", dict(report, reason="unknown_utility")
        phases = self.cycle.get("phases")
        budget = dict(zip(info["resource_names"], info["budget"]))
        where = info["visible"]["loc" + policy.name]
        done = frozenset(i for i in policy.ids if info["visible"].get(f"done{policy.name}_{i}"))
        counts = Counter()
        for key, count in (info.get("own_counts") or {}).items():
            if key in self.sources:
                counts[self.sources[key]] += count
        # Age only already delivered evidence. Never insert hypothetical receipts.
        eligible = {
            (t, k): matches(policy, dict(info, turn=t - 1), h, None)
            for t in range(start, end + 1)
            for k, h in self.history.items()
        }
        options = []
        for key in sorted(
            self.options, key=lambda k: (self.order[k], self.options[k][0].get("route", -1))
        ):
            row, f, a = self.options[key]
            if counts[self.sources[key]] >= f.get("attempts", float("inf")):
                limits.add("attempts")
            else:
                options.append(key)
        if set(allowed) - self.options.keys():
            limits.add("unpriced")
        # Keep the best prefix per reachable state, never speculate about an external reply.
        frontier = {}
        best = (0, 0, 0)
        paths = {}

        def push(t, loc, money, completed, used, total, path):
            if t > end:
                return
            state = (loc, tuple(money.items()), completed, used)
            bucket = frontier.setdefault(t, {})
            if state not in bucket or bucket[state][0] < total:
                bucket[state] = (total, path)

        push(start, where, budget, done, frozenset(), 0, [])
        for t in range(start, end + 1):
            phase = phases[(t - 1) % len(phases)] if phases else {}
            active = not phases or self.owner in phase["active"]
            for (loc, cash, completed, used), (total, path) in frontier.pop(t, {}).items():
                if report["expanded"] >= MAX_TRANSITIONS:
                    limits.add("transition_cap")
                    break
                money = dict(cash)
                wait = money.copy()
                wait["energy"] = refill(self.cycle, self.capacity, t, t + 1, money["energy"])
                push(
                    t + 1,
                    loc,
                    wait,
                    completed,
                    used,
                    total,
                    path
                    + [
                        {
                            "step": t,
                            "id": "idle" if active else None,
                            "kind": "idle" if active else "inactive",
                        }
                    ],
                )
                if not active or loc == -1:
                    continue
                for key in options:
                    if report["expanded"] >= MAX_TRANSITIONS:
                        limits.add("transition_cap")
                        break
                    report["expanded"] += 1
                    if not eligible.get((t, policy.evaluation.sources[key]), True):
                        limits.add("history")
                        continue
                    if t == start and key not in allowed:
                        continue
                    row, f, a = self.options[key]
                    tag, aid, peer = self.sources[key]
                    if self.sources[key] in used:
                        continue
                    if any(money[x] < v for x, v in self.prices[key].items()):
                        continue
                    arrival = t + 1
                    dest = loc
                    if tag == "move":
                        arrival = departure(row, loc, t, phase, self.rounds)
                        if not arrival or arrival > end:
                            continue
                        dest = row["index"]
                    elif t != start and not self.future(key, t, loc, phase, completed, info):
                        limits.add("future_gate_or_response")
                        continue
                    value = total + self.values[key]
                    item = {
                        "step": t,
                        "id": key,
                        "kind": tag,
                        "action": aid,
                        "peer": peer,
                        "delta": self.values[key],
                    }
                    if tag == "move":
                        item["arrival"] = arrival
                    if "meetAt" in f:
                        item["meetAt"] = f["meetAt"]
                    seq = path + [item]
                    deterministic = tag == "task" and not (
                        a.get("directed") or a.get("process") or a["uncertain"]
                    )
                    if tag != "move":
                        if not deterministic:
                            item["attempt"] = True
                        rank = (value, -t, -sum(x["kind"] == "move" for x in seq))
                        if rank > best:
                            best, paths = rank, {}
                        if rank == best and value > 0:
                            paths.setdefault(seq[0]["id"], seq)
                        if not deterministic or aid in completed and self.values[key] <= 0:
                            continue
                    left = money.copy()
                    for axis, v in self.prices[key].items():
                        left[axis] -= v
                    left["energy"] = refill(self.cycle, self.capacity, t, arrival, left["energy"])
                    push(
                        arrival,
                        dest,
                        left,
                        completed | {aid} if deterministic else completed,
                        used | {self.sources[key]} if deterministic else used,
                        value,
                        seq,
                    )
        report["limits"] = sorted(limits)
        if not paths:
            if not any(k in self.options and self.sources[k][0] != "move" for k in allowed):
                report["reason"] = "no_priced_action" if allowed else "no_current_action"
            return "idle", report
        keys = sorted(paths, key=self.order.get)
        chosen = keys[min(len(keys) - 1, int(draw * len(keys)))]
        return chosen, dict(
            report, path=paths[chosen], estimate=best[0], reason="chosen", ties=len(keys)
        )
