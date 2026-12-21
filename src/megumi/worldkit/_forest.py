"""Immutable host-side reporting lines and one-turn bilateral consent."""

from dataclasses import dataclass
from graphlib import TopologicalSorter

from ._validation import check


@dataclass(frozen=True, slots=True)
class Forest:
    """Indices follow compile_world names. Only view(i) is for seat i."""

    parent: tuple[int, ...]
    span: int
    pending: tuple[int, ...] = ()
    officers: frozenset[int] = frozenset()

    def _seat(self, i):
        return type(i) is int and 0 <= i < len(self.parent)

    def __post_init__(self):
        check(type(self.parent) is tuple and len(self.parent) > 0, "parent", "expected seats")
        check(type(self.span) is int and self.span > 0, "span", "expected positive integer")
        if type(self.pending) is tuple and not self.pending:
            object.__setattr__(self, "pending", (-1,) * len(self.parent))
        check(type(self.pending) is tuple and len(self.pending) == len(self.parent),
              "pending", "expected one target per seat")
        load = [0] * len(self.parent)
        for row in (self.parent, self.pending):
            for i, j in enumerate(row):
                check(type(j) is int and (j == -1 or self._seat(j) and i != j),
                      "edge", "invalid endpoint")
        for p in self.parent:
            if p >= 0:
                load[p] += 1
        check(max(load) <= self.span, "span", "over capacity")
        tuple(TopologicalSorter({i: [p] for i, p in enumerate(self.parent) if p >= 0}).static_order())
        check(type(self.officers) is frozenset and all(
            self._seat(i) and self.parent[i] >= 0 for i in self.officers
        ), "officers", "expected appointed reports")

    def view(self, i):
        check(self._seat(i), "seat", "unknown")
        children = tuple(j for j, p in enumerate(self.parent) if p == i)
        return dict(parent=self.parent[i], children=children, appointed=i in self.officers,
                    officers=tuple(j for j in children if j in self.officers),
                    applied=self.pending[i],
                    requests=tuple(j for j, p in enumerate(self.pending) if p == i))

    def permits(self, sender, receiver):
        """Directed dispatch from supervisor to report, or officer to supervisor."""
        check(self._seat(sender) and self._seat(receiver), "seat", "unknown")
        return self.parent[receiver] == sender or (
            sender in self.officers and self.parent[sender] == receiver
        )

    def step(self, plans):
        """Return fresh state and host-only successful (operation, actor, target) rows."""
        check(type(plans) is dict, "plans", "expected one command per acting seat")
        p = list(self.parent)
        waiting = [-1] * len(p)
        staff = set(self.officers)
        events = []
        moves = {}
        for i, pair in plans.items():
            check(self._seat(i) and type(pair) is tuple and len(pair) == 2, "plan", "invalid command")
            op, j = pair
            check(type(op) is str and op in (
                "leave", "dismiss", "apply", "accept", "reject", "appoint", "revoke"
            ), "plan", "unknown operation")
            check(type(j) is int and (j == -1 if op == "leave" else self._seat(j) and i != j),
                  "target", "invalid target")
        for i, (op, j) in sorted(plans.items()):
            if op == "leave" and p[i] >= 0:
                p[i] = -1
                staff.discard(i)
            elif op == "dismiss" and p[j] == i:
                p[j] = -1
                staff.discard(j)
            elif op == "apply":
                waiting[i] = j
            elif op in ("accept", "reject") and self.pending[j] == i:
                if op == "accept":
                    moves[j] = i
                    continue
            else:
                continue
            events.append((op, i, j))

        load = [0] * len(p)
        for boss in p:
            if boss >= 0:
                load[boss] += 1
        for j, i in sorted(moves.items()):
            if plans.get(j, ("",))[0] in ("leave", "apply") or p[j] == i or load[i] >= self.span:
                continue
            ancestor = i
            while ancestor >= 0 and ancestor != j:
                ancestor = p[ancestor]
            if ancestor == j:
                continue
            if p[j] >= 0:
                load[p[j]] -= 1
            p[j] = i
            load[i] += 1
            staff.discard(j)
            events.append(("accept", i, j))
        for i, (op, j) in sorted(plans.items()):
            if op in ("appoint", "revoke") and self.parent[j] == p[j] == i:
                if op == "appoint":
                    staff.add(j)
                else:
                    staff.discard(j)
                events.append((op, i, j))
        return Forest(tuple(p), self.span, tuple(waiting), frozenset(staff)), tuple(events)

    def settle(self, names, menu, record, bindings):
        """Translate actual SDK events via authored action IDs. Host only."""
        check(len(names) == len(self.parent), "names", "seat count mismatch")
        plans = {}
        for i, rows in record.events.items():
            for event in rows:
                key = event.action_id
                if key not in bindings:
                    continue
                peer = menu[names[i]][key]["peer"]
                op = bindings[key]
                check(i not in plans, "bindings", "multiple commands for one seat")
                plans[i] = (op, -1 if op == "leave" else names.index(peer))
        return self.step(plans)
