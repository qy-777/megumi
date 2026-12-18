"""Stable, host-auditable quote order. No decision-time account access."""

import re
from collections import defaultdict
from hashlib import blake2b

from megumi.schemas.structures import lottery_rank

from ._validation import check, resolve


def tickets(d):
    people = {}
    seen = set()
    for i, p in enumerate(d["people"]):
        field = f"people.{i}.key"
        key = p.get("key", "r" + str(p["id"]))
        check(
            type(key) is str and re.fullmatch("[a-zA-Z][a-zA-Z0-9_]{0,31}", key) and key not in seen,
            field,
            "unique stable ASCII key required (letter then up to 31 letters, digits or _)",
        )
        seen.add(key)
        people[p["id"]] = (field, p.get("key"))
    contests = defaultdict(list)
    candidates = {}
    lottery = set()
    for i, a in enumerate(d["actions"]):
        if a["kind"] != "deal":
            continue
        o = a["offer"]
        field = f"actions.{i}.offer."
        check(o.get("arbitration", "lottery") == "lottery", field + "arbitration", "expected lottery")
        check(
            o["preferred"] == -1 or not ("priorities" in o or "arbitration" in o),
            field + "preferred",
            "set preferred to -1 for lottery",
        )
        priority = o.get("priorities", {})
        check(type(priority) is dict, field + "priorities", "expected buyer to integer priority")
        for name, value in priority.items():
            check(
                name in {f"r{k}" for k in a["owners"]} and type(value) is int and 0 <= value <= 9999,
                field + "priorities." + str(name),
                "expected eligible buyer and priority 0..9999",
            )
        for buyer in a["owners"]:
            k = (i, buyer)
            rank = priority.get(f"r{buyer}", int(buyer == o["preferred"]))
            candidates[k] = rank
            if "arbitration" in o or "priorities" in o:
                lottery.add(k)
            # Each quote competes on seller stock and possibly the buyer's payment account.
            contests[o["seller"], o["give"], rank].append(k)
            if o["get"] != -1:
                contests[buyer, o["get"], rank].append(k)
    for entries in contests.values():
        if len(entries) > 1:
            lottery.update(entries)
    result = {}
    for (i, buyer), priority in candidates.items():
        fields = {"priority": priority}
        if (i, buyer) in lottery:
            field, key = people[buyer]
            check(
                key is not None,
                field,
                f"assign a stable key to r{buyer} for tied or lottery offers, keep it when renumbering",
            )
            offer = d["actions"][i]["id"]
            fields["lottery_key"] = "q" + blake2b(f"{offer}|{key}".encode(), digest_size=15).hexdigest()
        result[i, buyer] = fields
    return result


def arbitration_for(d, seed, step, action=None, *, episode=0):
    """Author-only potential order, before actual consent and solvency checks."""
    from ._validation import _validate

    d = resolve(d)
    _validate(d)
    check(type(seed) is int and 0 <= seed < 2**32, "seed", "expected streams_for seed")
    check(type(step) is int and 1 <= step <= d["rounds"], "step", "expected one-based settlement step")
    check(type(episode) is int and 0 <= episode < 2**32, "episode", "expected unsigned episode")
    rows = []
    for (i, buyer), fields in tickets(d).items():
        aid = d["actions"][i]["id"]
        if action is not None and aid != action:
            continue
        key = fields.get("lottery_key")
        rank = lottery_rank(seed, episode, step - 1, key) if key else None
        rows.append(
            {
                "action": aid,
                "buyer": buyer,
                "priority": fields["priority"],
                "draw": rank,
                "exchange": f"x{i}_r{buyer}",
            }
        )
    check(action is None or (type(action) is int and rows), "action", "expected deal id")
    return sorted(rows, key=lambda r: (-r["priority"], r["draw"] or "", r["exchange"]))
