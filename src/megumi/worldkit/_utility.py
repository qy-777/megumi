"""Private, optional linear evaluation. Predictions never enter the world ledger."""

from megumi import PlanSpace

from ._compile import costs_for
from ._relations import Records
from ._validation import check


def _key(term):
    return term["kind"], term.get("ref"), term.get("peer")


def validate_preferences(d, by_id, relations):
    people = {p["id"] for p in d["people"]}
    goods = {(x["type"], x["id"]) for x in d.get("stock", [])}
    meters = {x["id"] for x in d.get("meters", [])}
    for i, p in enumerate(d["people"]):
        path = f"people.{i}.utility"

        def valid(ok, why, path=path):
            check(ok, path, why)

        if "strategy" in p:
            valid(p["strategy"] in ("rules", "utility", "plan"), "unknown strategy")
        planning = p.get("strategy") == "plan"
        check(planning or "horizon" not in p, f"people.{i}.horizon", "requires plan strategy")
        if planning:
            check(d.get("slots", 1) == 1, "slots", "plan requires one action per step")
            check(
                type(p.get("horizon")) is int and 1 <= p["horizon"] <= 12,
                f"people.{i}.horizon",
                "expected 1..12 engine steps",
            )
            valid(p.get("forecasts") and p.get("utility"), "plan requires forecasts and utility")
        terms = p.get("utility", [])
        forecasts = p.get("forecasts", [])
        valid(type(terms) is list and len(terms) <= 32, "expected up to 32 utility terms")
        valid(type(forecasts) is list and len(forecasts) <= 128, "expected up to 128 forecasts")
        if forecasts or p.get("strategy") == "utility":
            valid(terms, "forecasts require personal utility terms")
        if p.get("strategy") == "utility":
            valid(forecasts, "utility strategy requires explicit forecasts")
        keys = set()
        for term in terms:
            valid(
                type(term) is dict
                and term.keys() <= {"kind", "ref", "peer", "weight"}
                and type(term.get("weight")) is int
                and abs(term["weight"]) <= 9999,
                "invalid utility term or weight",
            )
            kind, ref, peer = _key(term)
            if kind in ("energy", "score"):
                valid(set(term) == {"kind", "weight"}, "unexpected reference")
            else:
                valid(type(ref) is int, "missing reference")
                if kind == "relation":
                    valid(
                        ref in relations and type(peer) is int and peer in people - {p["id"]},
                        "relation requires a known peer and dimension",
                    )
                else:
                    valid(
                        "peer" not in term
                        and (
                            (kind == "meter" and ref in meters)
                            or (kind in ("goods", "supply") and (kind, ref) in goods)
                        ),
                        "unknown personal measure",
                    )
            valid(_key(term) not in keys, "duplicate utility term")
            keys.add(_key(term))
        seen = set()
        for j, row in enumerate(forecasts):
            valid(
                type(row) is dict
                and row.keys()
                <= {"kind", "action", "peer", "changes"}
                | ({"meetAt", "attempts", "history"} if planning else set()),
                "invalid forecast fields",
            )
            kind, aid, peer = row.get("kind"), row.get("action"), row.get("peer", -1)
            valid(
                type(aid) is int and type(peer) is int and (peer == -1 or peer in people - {p["id"]}),
                "invalid forecast action or peer",
            )
            if kind == "move":
                valid(aid in {x["id"] for x in d["places"]} and peer == -1, "invalid destination")
            else:
                valid(aid in by_id, "invalid action")
                a = by_id[aid]
                tags = {
                    "ask": {"ask", "yes", "no"},
                    "task": {"task"},
                    "deal": {"offer", "take", "pass"},
                    "pledge": {"loan", "agree", "deny", "withdraw", "revoke", "pay", "claim"},
                }[a["kind"]]
                if a.get("hold"):
                    tags.add("hold")
                if a.get("follow"):
                    tags.add("finish")
                if a.get("process", {}).get("cancel"):
                    tags.add("cancel")
                valid(type(kind) is str and kind in tags, "invalid forecast stage")
                if kind in ("offer", "cancel") or (kind == "task" and not a.get("directed")):
                    valid(peer == -1, "action has no individual peer")
            if planning:
                loc = f"people.{i}.forecasts.{j}"
                if "attempts" in row:
                    check(
                        type(row["attempts"]) is int and 1 <= row["attempts"] <= 99 and kind != "move",
                        loc + ".attempts",
                        "expected 1..99 non-move attempts",
                    )
                if "meetAt" in row:
                    check(
                        kind in ("ask", "task")
                        and a["near"]
                        and peer != -1
                        and type(row["meetAt"]) is int
                        and row["meetAt"] in {x["id"] for x in d["places"]}
                        and a["place"] in (-1, row["meetAt"]),
                        loc + ".meetAt",
                        "expected plausible meeting place for a specific nearby peer",
                    )
                if "history" in row:
                    from ._history import validate_history

                    validate_history(row["history"], by_id, people, p["id"], loc + ".history")
                check(
                    kind != "move" or not row["changes"] and "history" not in row,
                    loc,
                    "plan prices movement by hard costs only",
                )
            valid((kind, aid, peer) not in seen, "duplicate forecast")
            seen.add((kind, aid, peer))
            changes = row.get("changes")
            valid(
                type(changes) is list and len(changes) <= 32,
                "declare changes, including an empty list for none",
            )
            updated = set()
            for c in changes:
                valid(
                    type(c) is dict
                    and c.keys() <= {"kind", "ref", "peer", "delta"}
                    and type(c.get("delta")) is int
                    and abs(c["delta"]) <= 9999,
                    "invalid forecast change",
                )
                valid(c.get("kind") not in ("energy", "supply"), "hard costs are already included")
                valid(
                    all(type(c[k]) is int for k in ("ref", "peer") if k in c)
                    and type(c.get("kind")) is str
                    and _key(c) in keys
                    and _key(c) not in updated,
                    "forecast needs a distinct declared utility term",
                )
                updated.add(_key(c))


class Evaluation:
    """Compile only the current seat's terms, forecast deltas and public costs."""

    def __init__(self, d, i, menu):
        person = d["people"][i]
        self.index = i
        self.name = "r" + str(person["id"])
        self.weights = {_key(term): term["weight"] for term in person["utility"]}
        self.records = Records(d) if any(k[0] == "relation" for k in self.weights) else None
        forecasts = {
            (f["kind"], f["action"], f.get("peer", -1)): sum(
                self.weights[_key(c)] * c["delta"] for c in f["changes"]
            )
            for f in person.get("forecasts", [])
        }
        self.sources = {}
        self.options = {"idle": 0}
        self.order = {"idle": ("idle", -1, -1, 0)}
        for key, a in menu.items():
            kind, j = a["kind"], a["index"]
            aid = j if kind == "move" else d["actions"][j].get("id", j)
            peer = int(a["peer"][1:]) if a["peer"] else -1
            quantity = a.get("quantity", 1)
            self.order[key] = (kind, aid, peer, quantity)
            source = (kind, aid, peer) if (kind, aid, peer) in forecasts else (kind, aid, -1)
            self.sources[key] = source
            benefit = forecasts.get(source)
            if benefit is None:
                self.options[key] = None
                continue
            cost = self.weights.get(("energy", None, None), 0) * a["cost"]
            for axis, amount in costs_for(d, kind, j).items():
                cost += self.weights.get(("supply", int(axis[1:]), None), 0) * amount * quantity
            self.options[key] = benefit * quantity - cost

    def choose(self, names, signals, info, allowed, legal, draw):
        """Greedy additive approximation. Never consume a forecast twice in one plan."""
        values = self.estimates(names, signals, info, allowed)
        choices = {k: v for k, v in values.items() if v is not None}
        used = set()
        parts = []
        picks = []
        while choices:
            best = max(choices.values())
            if best <= 0:
                break
            tied = sorted((k for k, v in choices.items() if v == best), key=self.order.get)
            point = draw * len(tied)
            index = min(len(tied) - 1, int(point))
            draw = point - index
            chosen = tied[index]
            picks.append(chosen)
            parts.append({"id": chosen, "estimate": best, "ties": len(tied)})
            used.add(self.sources[chosen])
            if not isinstance(legal, PlanSpace):
                break
            choices = {
                k: values[k]
                for k in legal.extend(picks)
                if values.get(k) is not None and self.sources[k] not in used
            }
        if not picks:
            check(("idle",) in legal, "strategy", "no estimated legal option")
            reason = "no_candidates" if not allowed else "unknown" if not choices else "wait"
            return ("idle",), {"id": "idle", "reason": reason, "estimate": 0}
        plan = legal.canonical(picks) if isinstance(legal, PlanSpace) else tuple(picks)
        check(plan in legal, "strategy", "invalid utility plan")
        return plan, {
            "id": picks[0],
            "reason": "chosen",
            "estimate": sum(values[k] for k in picks),
            "parts": parts,
        }

    def actual(self, names, signals, info):
        check(info["actor"] == self.index, "actor", "wrong seat")
        visible = info.get("visible") or {}
        budget = dict(zip(info.get("resource_names") or (), info.get("budget") or ()))
        values = self.records.values(names, signals, info) if self.records else {}
        total = 0
        for (kind, ref, peer), weight in self.weights.items():
            if kind == "relation":
                value = values["r" + str(peer)][str(ref)]
            elif kind in ("energy", "supply"):
                value = budget.get("energy" if kind == "energy" else "s" + str(ref))
            else:
                field = {"score": "score", "goods": "s" + str(ref), "meter": "meter" + str(ref)}[kind]
                value = visible.get(field + self.name)
            if value is None:
                return None
            total += weight * value
        return total

    def estimates(self, names, signals, info, legal):
        known = self.actual(names, signals, info) is not None
        return {key: self.options[key] if known else None for key in legal}


def _seat(d, names, info):
    if not isinstance(info, dict):
        info = info.model_dump()
    i = info["actor"]
    check(
        type(i) is int and 0 <= i < len(names) and names[i] == "r" + str(d["people"][i]["id"]),
        "actor",
        "invalid seat",
    )
    return i, info


def utility_for(d, names, signals, info):
    """Weighted current projected holdings, or None when absent or unavailable."""
    i, info = _seat(d, names, info)
    if not d["people"][i].get("utility"):
        return None
    return Evaluation(d, i, {}).actual(names, signals, info)


def estimates_for(d, names, menu, signals, info, legal):
    """Subjective single-action deltas for view.legal. None denotes no estimate."""
    i, info = _seat(d, names, info)
    if not d["people"][i].get("utility"):
        return {}
    return Evaluation(d, i, menu[names[i]]).estimates(names, signals, info, legal)
