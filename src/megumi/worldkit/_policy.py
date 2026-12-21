"""Optional local decision rules over legally observed evidence."""

from megumi import PlanSpace, SeatPolicy

from ._relations import Records
from ._utility import Evaluation
from ._validation import Problem, check


def mission_id(visible, seat):
    # Numeric SDK state may be float. Author IDs are integral even in policy views.
    value = visible.get("mission" + seat, -1)
    if type(value) not in (int, float) or not -1 <= value < 1000000 or int(value) != value:
        raise Problem("people", "个人目标编号不是有效整数")
    return int(value)


def objectives(v, n):
    # Optional goals, computed solely from this seat's projection.
    targets = [v[k[4:]] >= value for k, value in v.items() if k.startswith("wants") and value > 0]
    mission = mission_id(v, n)
    if mission != -1:
        targets.append(bool(v[f"done{n}_{mission}"]))
    if v["goal" + n] > 0:
        targets.append(v["score" + n] >= v["goal" + n])
    return all(targets) if targets else None


class Local(SeatPolicy):
    def __init__(self, name, mode, menu, places, ids, rules, names, signals):
        self.rules, self.names, self.signals = rules, names, signals
        self.trace = {}
        self.diagnostics = None
        self.ids = ids
        self.name, self.mode, self.menu, self.places = name, mode, menu, places
        self.last = None
        self.records = None
        self.strategy = None
        self.evaluation = None
        self.width = 1
        self.combo = False
        self.strict = False

    def custom(self, info, allowed, draw, relations=None):
        v = info["visible"]
        n = self.name

        failure = "when"

        def applies(r):
            nonlocal failure
            failure = "motive"
            if "motive" in r and v["motive" + n] != r["motive"]:
                return False
            failure = "phase"
            if "phase" in r and info["turn"] % self.width != r["phase"]:
                return False
            failure = "when"
            when = r["when"]
            source = "r" + str(r["source"])
            if when == "always":
                return True
            if when in ("sentYes", "attempted"):
                return any(
                    row["kind"] == ("yes" if when == "sentYes" else "task")
                    and (r["event"] == -1 or self.ids[row["index"]] == r["event"])
                    and (r["source"] == -1 or row["peer"] == source)
                    for key in info.get("previous", []) or []
                    if (row := self.menu.get(key))
                )
            if when in ("ready", "busy"):
                return bool(v["ready" + n]) == (when == "ready")
            if when in ("stock", "above", "below"):
                key = "s" + str(r["stock"])
                current = (
                    v[key + n] if key + n in v else info["budget"][info["resource_names"].index(key)]
                )
                return (
                    current > r["value"]
                    if when == "above"
                    else current < r["value"]
                    if when == "below"
                    else current <= r["value"]
                )
            if when == "low":
                return info["budget"][info["resource_names"].index("energy")] <= r["value"]
            if when == "done":
                return bool(v[f"done{n}_{r['event']}"])
            if when == "here":
                return any(r["source"] == -1 or x == source for x in info.get("present", []) or [])
            for t, i, x in info["observations"]:
                if t != info["turn"] - 1 or type(x) is not int:
                    continue
                if r["source"] != -1 and self.names[i] != source:
                    continue
                tag, index, to = self.signals[x][:3]
                if r["event"] != -1 and self.ids[index] != r["event"]:
                    continue
                if when == "seen":
                    return True
                if to in (n, "receiver") and tag == {
                    "received": "ask",
                    "accepted": "yes",
                    "rejected": "no",
                }.get(when):
                    return True
            return False

        def extra(c):
            k, ref, num = c["kind"], c["ref"], c["value"]
            if k == "at":
                return v["loc" + n] == ref
            if k == "here":
                return "r" + str(ref) in (info.get("present") or [])
            if k == "since":
                return info["turn"] + 1 >= num
            if k == "agreement":
                from ._agreements import pact_key

                return v[pact_key(ref, n, f"r{c['peer']}")] == num
            if k == "meter":
                return v["meter" + str(ref) + n] >= num
            if k == "score":
                return v["score" + n] >= num
            if k == "ack":
                return v[f"ack{n}_{self.ids.index(ref)}"] >= num
            if k == "done":
                return bool(v[f"done{n}_{ref}"])
            if k == "inbox":
                return any(
                    t >= info["turn"] - num
                    and self.names[src] == "r" + str(c["sender"])
                    and type(x) is int
                    and self.signals[x][0] in ("ask", "task")
                    and self.ids[self.signals[x][1]] == ref
                    and self.signals[x][2] in (n, "receiver", None)
                    for t, src, x in info["observations"]
                )
            key = "energy" if k == "energy" else "s" + str(ref)
            return (
                v[key + n] if key + n in v else info["budget"][info["resource_names"].index(key)]
            ) >= num

        def matches_rule(r, key):
            a = self.menu[key]
            if r["kind"] != a["kind"]:
                return False
            if a["kind"] == "move":
                if a["index"] != r["place"]:
                    return False
            elif r["action"] != -1 and self.ids[a["index"]] != r["action"]:
                return False
            return r["peer"] == -1 or a["peer"] == "r" + str(r["peer"])

        matches = []
        audit = [] if self.diagnostics is not None else None
        if audit is not None:
            self.diagnostics[info["turn"]]["passes"].append({"legal": list(allowed), "rules": audit})
        for j, r in enumerate(self.rules):
            if audit is not None:
                candidates = (
                    ["idle"] if r["kind"] == "idle" else [key for key in allowed if matches_rule(r, key)]
                )
                row = {
                    "rule": j,
                    "when": r["when"],
                    "priority": r["priority"],
                    "weight": r["weight"],
                    "legal": candidates,
                    "status": "condition_missed",
                }
                audit.append(row)
            if not applies(r):
                if audit is not None:
                    row["failed"] = failure
                continue

            if "history" in r:
                from ._history import matches as evidence_matches

                if not evidence_matches(self, info, r["history"], row if audit is not None else None):
                    if audit is not None:
                        row["failed"] = "history"
                    continue

            def checks(r=r, row=row if audit is not None else None):
                for idx, c in enumerate(r.get("checks", ())):
                    passed = extra(c)
                    if audit is not None:
                        row.setdefault("checks", []).append({"index": idx, "passed": passed})
                    yield passed

            if not (any if r.get("anyCheck") and r.get("checks") else all)(checks()):
                if audit is not None:
                    row["failed"] = "checks"
                continue
            if audit is not None:
                row["status"] = "rank_filtered" if candidates else "no_legal_candidate"
            if r["kind"] == "idle":
                matches.append((j, r, "idle"))
                continue
            rank = r.get("rank")
            selected = best_value = None
            tied = []
            for key in allowed:
                if not matches_rule(r, key):
                    continue
                a = self.menu[key]
                if not rank:
                    if self.strategy in ("rules", "plan"):
                        tied.append(key)
                        continue
                    selected = key
                    break
                if a["peer"] is None:
                    continue
                check(relations is not None, "rank", "use policies_for for ranked rules")
                value = relations[a["peer"]][str(rank["relation"])]
                if audit is not None:
                    row.setdefault("rankValues", {})[key] = value
                if ("at_least" in rank and value < rank["at_least"]) or (
                    "below" in rank and value >= rank["below"]
                ):
                    continue
                if best_value is None or (
                    value > best_value if rank["order"] == "max" else value < best_value
                ):
                    selected, best_value = key, value
                    tied = [key]
                elif value == best_value:
                    tied.append(key)
            if self.strategy in ("rules", "plan") and tied:

                def order(key):
                    a = self.menu[key]
                    idx = a["index"]
                    return (
                        a["kind"],
                        idx if a["kind"] == "move" else self.ids[idx],
                        a["peer"] or "",
                        a.get("quantity", 1),
                    )

                tied.sort(key=order)
                selected = tied
            if selected is not None:
                matches.append((j, r, selected))
        if not matches:
            return None
        best = max(r["priority"] for _, r, _ in matches)
        options = [row for row in matches if row[1]["priority"] == best]
        total = sum(r["weight"] for _, r, _ in options)
        point = draw * total
        for j, r, key in options:
            point -= r["weight"]
            if point < 0:
                break
        if isinstance(key, list):
            # Reuse only the residual coordinate inside the winning rule's interval.
            fraction = 1 + point / r["weight"]
            key = key[min(len(key) - 1, int(fraction * len(key)))]
        if audit is not None:
            for index, rule, _ in matches:
                audit[index]["status"] = (
                    "selected"
                    if index == j
                    else "lower_priority"
                    if rule["priority"] < best
                    else "weighted_out"
                )
                audit[index]["winner"] = j
            audit[j]["id"] = key
        self.trace[info["turn"]] = {"rule": j, "weight": r["weight"], "total": total, "id": key}
        return key

    async def decide(self, info, legal, **kwargs):
        if self.diagnostics is None:
            return self._choose(info, legal, **kwargs)
        turn = info["turn"]
        record = {"turn": turn, "seat": self.name, "strategy": self.strategy or "legacy", "passes": []}
        self.diagnostics[turn] = record
        plan, meta = self._choose(info, legal, **kwargs)
        record["intent"] = list(plan)
        if self.strategy == "plan":
            record["reason"] = "planning" if "planning" in record else "rule"
            return plan, meta
        record["reason"] = (
            "utility"
            if self.strategy == "utility"
            else "rule"
            if "rule" in self.trace.get(turn, {})
            else "strict_idle"
            if self.strict
            else "fallback"
        )
        if self.strategy == "utility":
            record["utility"] = self.trace[turn]
        return plan, meta

    def _choose(self, info, legal, **kwargs):
        n = self.name
        v = info["visible"]
        allowed = [k for k in self.menu if (k,) in legal]
        if self.diagnostics is not None:
            self.diagnostics[info["turn"]]["legal"] = [
                *allowed,
                *(["idle"] if ("idle",) in legal else []),
            ]
        if self.strategy == "utility":
            plan, record = self.evaluation.choose(
                self.names, self.signals, info, allowed, legal, kwargs["draw"]
            )
            self.trace[info["turn"]] = record
            return plan, {}
        relations = self.records.values(self.names, self.signals, info) if self.records else None
        if self.rules and isinstance(legal, PlanSpace) and self.combo:
            picks = []
            reasons = []
            while True:
                more = set(legal.extend(picks))
                if not more:
                    break
                options = [key for key in self.menu if key in more]
                chosen = self.custom(info, options, kwargs["draw"], relations)
                if not chosen or chosen == "idle" and picks:
                    break
                if chosen not in more:
                    raise ValueError("非法组合")
                picks.append(chosen)
                reasons.append(self.trace[info["turn"]])
            if picks:
                self.trace[info["turn"]] = dict(reasons[0], parts=reasons)
                return legal.canonical(picks), {}
        if self.rules:
            chosen = self.custom(info, allowed, kwargs["draw"], relations)
            if chosen:
                if (chosen,) not in legal:
                    raise ValueError("规则选择不合法")
                return (chosen,), {}
        if self.strategy == "plan":
            action, evidence = self.planner.choose(self, info, allowed, kwargs["draw"])
            check((action,) in legal, "strategy", "planner returned illegal choice")
            self.trace[info["turn"]] = evidence
            if self.diagnostics is not None:
                self.diagnostics[info["turn"]]["planning"] = evidence
            return (action,), {}
        if self.strict:
            return ("idle",), {}

        def first(kind):
            return next((k for k in allowed if self.menu[k]["kind"] == kind), None)

        action = first("finish")
        if not action and first("pass"):
            action = first("pass")
            self.trace[info["turn"]] = {"fallback": True, "id": action, "canTake": bool(first("take"))}
        if not action and first("no"):
            # Fallback selects a single response from the legal menu.
            action = (first("yes") if v["ready" + n] else None) or first("no")
        goal = mission_id(v, n)
        need = goal != -1 and not v[f"done{n}_{goal}"]
        if not action and self.mode != "wait" and objectives(v, n) is not True:
            if need:
                action = next(
                    (
                        k
                        for k in allowed
                        if self.menu[k]["kind"] in ("ask", "task")
                        and self.ids[self.menu[k]["index"]] == goal
                    ),
                    None,
                )
                if action:
                    return (action,), {}
            for kind in [self.mode, "ask" if self.mode == "task" else "task"]:
                opts = [k for k in allowed if self.menu[k]["kind"] == kind]
                if opts:
                    action = (
                        opts[(opts.index(self.last) + 1) % len(opts)] if self.last in opts else opts[0]
                    )
                    self.last = action
                    break
            if not action:
                action = first("offer")
            if not action:
                wanted = [
                    self.places[x["index"]]
                    for x in self.menu.values()
                    if x["kind"] in ("task", "ask", "offer")
                ]
                action = next(
                    (
                        k
                        for k in allowed
                        if self.menu[k]["kind"] == "move" and self.menu[k]["index"] in wanted
                    ),
                    None,
                )
        return (action or "idle",), {}


def policies_for(d, names, menu, signals, *, diagnostics=False):
    """Create fresh, session-local policies. Replace controlled seats before starting."""
    check(type(diagnostics) is bool, "diagnostics", "expected explicit boolean")
    expected = ["r" + str(person["id"]) for person in d["people"]]
    check(names == expected and set(menu) == set(expected), "people", "seat mapping mismatch")
    from ._history import rule_work

    rule_work(d, menu)
    places = [a["place"] for a in d["actions"]]
    ids = [a.get("id", i) for i, a in enumerate(d["actions"])]
    result = {}
    records = Records(d) if d.get("relations") else None
    for n, person in zip(expected, d["people"]):
        policy = Local(
            n,
            person.get("mode", "wait"),
            menu[n],
            places,
            ids,
            person.get("rules", []),
            expected,
            signals,
        )
        if any("rank" in rule for rule in policy.rules):
            policy.records = records
        policy.width = len(d.get("cycle", {}).get("phases", [])) or 1
        policy.combo = d.get("slots", 1) > 1
        policy.diagnostics = {} if diagnostics else None
        policy.strategy = person.get("strategy")
        if policy.strategy in ("utility", "plan"):
            policy.evaluation = Evaluation(d, len(result), menu[n])
        if policy.strategy == "plan":
            from ._lookahead import Planner

            policy.planner = Planner(d, person, policy)
        policy.strict = policy.strategy == "rules" or person.get("strict", False)
        result[n] = policy
    return result


def streams_for(d, seed):
    """Return independent replay stream coordinates for World.session(17, ...)."""
    check(type(seed) is int and 0 <= seed < 2**32, "seed", "expected unsigned 32-bit seed")
    return {
        "initial": seed,
        "policy": seed
        if any(p.get("rules") or p.get("strategy") in ("utility", "plan") for p in d["people"])
        else 17,
        "channel": seed if d.get("detection", 100) != 100 or d.get("channels") else 17,
    }
