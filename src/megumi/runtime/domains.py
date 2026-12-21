"""Indexes over the canonical ID registry. No plans or histories cached here."""

from dataclasses import dataclass

from megumi.kernel.defaults import StaticCost
from .effects import accepts


@dataclass(frozen=True)
class Domains:
    cost: StaticCost
    order: dict
    groups: tuple
    by_cue: dict
    unconditional: tuple

    @classmethod
    def compile(cls, ids, cost, gates, names):
        # Identical predicates and costs can be tested once even across families.
        order = {key: i for i, key in enumerate(ids)}
        groups, by_cue, unconditional = {}, {}, []
        for key in ids:
            gate = gates.get(key)
            signature = cost.table[key].values, gate.model_dump_json() if gate else None
            groups.setdefault(signature, []).append(key)
        rows = []
        for keys in groups.values():
            gate = gates.get(keys[0])
            index = len(rows)
            if gate and gate.received:
                sender = names.index(gate.received.sender)
                for value in gate.received.symbols:
                    by_cue.setdefault((sender, value), []).append(index)
            else:
                unconditional.append(index)
            rows.append((cost.table[keys[0]], gate, tuple(keys)))
        return cls(cost, order, tuple(rows), by_cue, tuple(unconditional))

    def candidates(self, ctx, actor):
        indices = set(self.unconditional)
        if self.by_cue:
            for _, sender, value in ctx.info_sets[actor].observations:
                indices.update(self.by_cue.get((sender, str(value)), ()))
        # The membership index is only a necessary condition. Recheck the
        # evidence window, current state, budget and all conjunctions.
        selected = []
        for index in indices:
            cost, gate, keys = self.groups[index]
            if cost <= ctx.budgets[actor] and (not gate or accepts(gate, ctx, actor)):
                selected.extend(keys)
        return dict.fromkeys(sorted(selected, key=self.order.__getitem__), True)
