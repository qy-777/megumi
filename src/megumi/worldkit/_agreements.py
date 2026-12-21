"""Bilateral records. Every agreement id denotes one non-reusable instance."""

from ._channels import evidence_for


def pact_key(action, left, right):
    a, b = sorted((left, right), key=lambda n: int(n[1:]))
    return f"pact{action}_{a}_{b}"


def involves(grant, owner, peer):
    if not grant or "agreement" not in grant or owner == peer:
        return False
    send, recv = grant["owners"], grant["targets"]
    return (
        (not send or owner in send)
        and (not recv or peer in recv)
        or (not send or peer in send)
        and (not recv or owner in recv)
    )


def memory_for(d, names, signals, info):
    """Fold delivered evidence and authorized records only. Beliefs belong to callers."""
    seat = info if isinstance(info, dict) else info.model_dump()
    actor = names[seat["actor"]]
    events = evidence_for(d, names, signals, seat)
    meanings = {
        a.get("id", i): a["semantics"]
        for i, a in enumerate(d["actions"])
        if "semantics" in a
    }
    for seq, row in enumerate(events):
        row["sequence"] = seq
        if row.get("kind") in ("ask", "task") and row["action"] in meanings:
            row["semantics"] = dict(meanings[row["action"]])
    records = []
    for a in d["actions"]:
        if "agreement" not in a:
            continue
        for peer in names:
            key = pact_key(a["id"], actor, peer)
            status = seat.get("visible", {}).get(key)
            if status in (1, 2):
                records.append(dict(action=a["id"], peer=peer, active=status == 1))
    return dict(events=events, agreements=records)
