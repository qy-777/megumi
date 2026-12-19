"""Response opportunities on the ordinary, public engine clock."""

from megumi import PlanSpace


def forced_idle(view):
    """True only for a currently active WorldKit seat with exactly one idle plan."""
    if not view.active or view.legal != ["idle"]:
        return False
    if view.space is not None:
        return PlanSpace.restore(view.space).singles == (("idle",),)
    return view.plans == [["idle"]]


def last_departure(row, rounds):
    duration = row.get("duration", 1)
    if duration <= 1:
        return row.get("lastStep", 0)
    return min(row.get("lastStep", rounds), rounds - duration)


def restrict_phases(d, raw, menu):
    """Only defer fresh initiatives. The normal feasibility mask still applies."""
    from ._validation import leaves

    phases = d.get("cycle", {}).get("phases", [])
    if not any(p.get("replyOnly") for p in phases):
        return
    deferred = {}
    for choices in menu.values():
        for key, row in choices.items():
            kind = row["kind"]
            if kind == "move":
                deferred[key] = max(0, last_departure(row, d["rounds"]))
                continue
            if kind not in ("task", "ask", "offer", "loan"):
                continue
            a = d["actions"][row["index"]]
            if a.get("interrupt") or a.get("every", 1) > 1:
                continue
            clauses = a.get("checks", []) + list(leaves(a.get("condition")))
            if any(c["kind"] == "inbox" for c in clauses):
                continue
            last = a.get("deadline", 0)
            if kind in ("ask", "offer"):
                last = (last or d["rounds"]) - 1 - int(kind == "ask" and a["follow"])
            elif a.get("process"):
                last = (last or d["rounds"]) - a["process"]["duration"]
            deferred[key] = max(0, last)
    for p, phase in zip(phases, raw["runtime"]["phases"], strict=True):
        if p.get("replyOnly"):
            phase["defer"] = deferred
