"""Directional records derived exclusively from one seat's delivered symbols."""

from ._validation import check


class Records:
    """Index public event definitions once. No realized information is retained."""

    def __init__(self, d):
        self.starts = {}
        self.index = {}
        self.ids = [a.get("id", i) for i, a in enumerate(d["actions"])]
        for axis in d.get("relations", ()):
            rid = axis["id"]
            self.starts[str(rid)] = axis.get("start", 0)
            for event in axis["events"]:
                k = event["action"], event["kind"]
                self.index.setdefault(k, []).append((rid, event["delta"], event.get("scope", "direct")))

    def events(self, names, signals, info):
        actor = info["actor"]
        check(type(actor) is int and 0 <= actor < len(names), "actor", "invalid seat")
        for t, src, symbol in info["observations"]:
            # Unknown contact is not content. A concrete zero is a normal symbol.
            if type(symbol) is not int or src == actor or not 0 <= t < info["turn"]:
                continue
            check(
                type(src) is int and 0 <= src < len(names) and 0 <= symbol < len(signals),
                "observations",
                "invalid sender or signal",
            )
            kind, index, target = signals[symbol][:3]
            action = self.ids[index]
            direct = target in (names[actor], "receiver")
            for rid, delta, scope in self.index.get((action, kind), ()):
                if direct or scope == "seen":
                    yield t, names[src], rid, action, kind, delta

    def values(self, names, signals, info):
        if not self.starts:
            return {}
        result = {peer: self.starts.copy() for i, peer in enumerate(names) if i != info["actor"]}
        for _, peer, rid, _, _, delta in self.events(names, signals, info):
            result[peer][str(rid)] += delta
        return result


def _info(info):
    if isinstance(info, dict):
        return info
    return {"actor": info.actor, "turn": info.turn, "observations": info.observations}


def relations_for(d, names, signals, info):
    """Given a compiled document and authorized view.info, return peer -> string ID -> value."""
    return Records(d).values(names, signals, _info(info))


def relation_events_for(d, names, signals, info):
    """Explain changes using only the same seat's observations, in delivery order."""
    return [
        {"turn": t, "peer": peer, "relation": rid, "action": action, "kind": kind, "delta": delta}
        for t, peer, rid, action, kind, delta in Records(d).events(names, signals, _info(info))
    ]
