"""Private observations are the only evidence available to decision rules."""

from ._validation import check


def validate_history(rows, by_id, people, owner, path):
    check(type(rows) is list and 1 <= len(rows) <= 12, path, "expected 1..12 history conditions")
    for i, c in enumerate(rows):
        at = f"{path}.{i}"
        check(
            type(c) is dict
            and c.keys() <= {"kind", "action", "source", "within", "minAge", "min", "max", "scope"},
            at,
            "invalid history fields",
        )
        ref, src = c.get("action"), c.get("source")
        check(type(ref) is int and ref in by_id, at + ".action", "unknown action")
        check(
            type(src) is int and (src == -1 or src in people - {owner}),
            at + ".source",
            "expected another sender or -1",
        )
        from ._validation import signal_scope

        signal_scope(by_id[ref], c.get("kind"), c.get("scope", "direct"), at)
        a = by_id[ref]
        tag = c["kind"]
        senders = a["targets"] if tag in ("no", "yes", "hold") else a["owners"]
        if tag == "loan":
            senders = [a["pledge"]["to"]]
        elif tag == "offer":
            senders = [a["offer"]["seller"]]
        check(
            src == -1 or not senders or src in senders, at + ".source", "sender cannot emit this signal"
        )
        age = c.get("minAge", 1)
        window = c.get("within")
        check(
            type(age) is int and type(window) is int and 1 <= age <= window <= 2**31 - 1,
            at,
            "expected 1 <= minAge <= within",
        )
        lo, hi = interval(c)
        check(
            type(lo) is int and type(hi) is int and 0 <= lo <= hi <= 2**31 - 1,
            at,
            "invalid count interval",
        )


def interval(c):
    return c.get("min", 0 if c.get("max") == 0 else 1), c.get("max", 2**31 - 1)


def matches(policy, info, rows, audit):
    for idx, c in enumerate(rows):
        count = 0
        for t, i, x in info["observations"]:
            if type(x) is not int or not c.get("minAge", 1) <= info["turn"] - t <= c["within"]:
                continue
            if c["source"] != -1 and policy.names[i] != "r" + str(c["source"]):
                continue
            tag, j, to = policy.signals[x][:3]
            if (
                tag == c["kind"]
                and policy.ids[j] == c["action"]
                and (c.get("scope") == "seen" or to in (policy.name, "receiver"))
            ):
                count += 1
        lo, hi = interval(c)
        passed = lo <= count <= hi
        if audit is not None:
            audit.setdefault("history", []).append({"index": idx, "count": count, "passed": passed})
        if not passed:
            return False
    return True


def rule_work(d, menu=None):
    slots = d.get("slots", 1)
    rounds = d["rounds"]
    seats = d["people"]
    visits = scans = sweeps = 0
    for p in seats:
        rules = p.get("rules", [])
        passes = rounds * (slots + 1 if slots > 1 else 1)
        if p.get("strategy") == "plan" and menu is not None:
            visits += passes * len(menu["r" + str(p["id"])])
            sweeps += (
                min(p["horizon"], rounds)
                * passes
                * rounds
                * (len(seats) - 1)
                * sum(len(f.get("history", [])) for f in p["forecasts"])
            )
        for r in rules:
            checks = r.get("checks", [])
            history = len(r.get("history", []))
            visits += passes * (1 + len(checks) + history)
            sweeps += (
                passes
                * (
                    history
                    + sum(c["kind"] == "inbox" for c in checks)
                    + (r["when"] in ("received", "accepted", "seen", "rejected"))
                )
                * rounds
                * (len(seats) - 1)
                * slots
            )
        if menu is not None:
            scans += passes * len(rules) * len(menu["r" + str(p["id"])])
    for what, cost, limit in (
        ("conditions", visits, 131072),
        ("candidate scans", scans, 524288),
        ("observation scans", sweeps, 8388608),
    ):
        check(cost <= limit, "people", f"rule {what} {cost} exceed {limit}")


def reveal(d, actions, people):
    if "reveal" not in d:
        return
    row = d["reveal"]
    check(type(row) is dict and row.keys() <= {"activity", "messages"}, "reveal", "invalid review scope")
    ids = row.get("activity", [])
    check(
        type(ids) is list
        and all(type(i) is int and i in people for i in ids)
        and len(ids) == len(set(ids)),
        "reveal.activity",
        "expected distinct people",
    )
    rows = row.get("messages", [])
    check(type(rows) is list, "reveal.messages", "expected messages")
    seen = set()
    for i, m in enumerate(rows):
        at = f"reveal.messages.{i}"
        check(
            type(m) is dict
            and set(m) == {"from", "to", "action"}
            and all(type(x) is int for x in m.values()),
            at,
            "expected from, to, action IDs",
        )
        a, b, k = m["from"], m["to"], m["action"]
        check(
            a in people and b in people and a != b and k in actions and (a, b, k) not in seen,
            at,
            "invalid or duplicate directed scope",
        )
        seen.add((a, b, k))
