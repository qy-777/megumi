"""Finite declarative outcomes. Predicates read the same pre-settlement snapshot."""
from dataclasses import dataclass, replace
from math import isfinite

from megumi.schemas.conditions import Condition
from megumi.kernel.defaults import StandardResolver
from megumi.kernel.protocols import ResourceVec, ScheduleEffect, StatePatch


def accepts(node,ctx,i):
    if isinstance(node,Condition):
        if node.all:
            return all(accepts(child,ctx,i) for child in node.all)
        if node.any:
            return any(accepts(child,ctx,i) for child in node.any)
        if node.negated:
            return not accepts(node.negated,ctx,i)
    elif node.condition and not accepts(node.condition,ctx,i):
        return False
    state=ctx.world_state.state
    if (ctx.bindings.rounds-ctx.t < (node.remaining or 1)
            or any(state[k]<x for k,x in (node.at_least or {}).items())
            or any(state[k]>=x for k,x in (node.below or {}).items())):
        return False
    if not node.received:
        return True
    meta=ctx.bindings.meta
    window=meta['options'].memory_window
    width=meta['phase_width']
    cue=node.received
    start=ctx.t-cue.within
    if window is not None:
        start=max(start,(ctx.t//width-window)*width)
    src=meta['compiler'].names.index(cue.sender)
    return any(t>=start and sender==src and str(y) in cue.symbols
               for t,sender,y in ctx.info_sets[i].observations)


@dataclass(frozen=True)
class AvailabilityMask:
    base: object
    gates: dict
    social: object = None

    def __call__(self,ctx,i):
        b=ctx.bindings
        domain=b.meta.get('domains',{}).get(i)
        indexed=domain is not None and b.cost is domain.cost and 'query_ids' not in b.meta
        mask=domain.candidates(ctx,i) if indexed else dict(self.base(ctx,i))
        phases=b.meta['options'].phases
        deferred=phases[ctx.t%len(phases)].defer if phases else {}
        for action in mask:
            if action in deferred and deferred[action]!=ctx.t+1:
                mask[action]=False
                continue
            gate = self.gates.get(action)
            if indexed or not gate or not mask[action]:
                continue
            if not accepts(gate,ctx,i):
                mask[action]=False
        if self.social:
            from .social import project_social
            seen=project_social(ctx.bindings,ctx,i)
            for item in seen.get('blocked_meetings',()):
                mask[item['action']]=False
            for item in seen.get('requests',()):
                if item['status'] in ('waiting','partial'):
                    mask[item['action']]=False
        sys = getattr(b.meta.get('options'),'systems',None)
        if sys and sys.commitments:
            from .commitments import restrict
            restrict(mask,ctx,i,sys)
        return mask


@dataclass(frozen=True)
class Ledger:
    rules: tuple
    renew: frozenset
    cycle: frozenset = frozenset()

    def __call__(self,events,ctx):
        effects=[]
        # The committed balance belongs to t+1. Charge the closing plan against
        # the old menu. Never create a fresh allowance beyond the horizon.
        b=ctx.bindings
        reset = self.cycle and ctx.t+1 < b.rounds and (ctx.t+1)%b.meta['phase_width']==0
        for item in StandardResolver()(events,ctx):
            values=tuple(0. if k in self.renew else v for k,v in enumerate(item.delta.values))
            if reset:
                # Spend + expire the unused remainder, then issue the exact cap.
                # Two existing deltas avoid rounding a difference of floats.
                # StepRecord.costs still records only the executed bundle.
                actor=item.actor_id
                opening=ctx.budgets[actor]
                caps=b.meta['actor_budgets'][actor]
                closing=tuple(-opening[k] if k in self.cycle else v for k,v in enumerate(values))
                effects.append(replace(item,delta=ResourceVec(closing)))
                values=tuple(float(x) if k in self.cycle else 0. for k,x in enumerate(caps))
            effects.append(replace(item,delta=ResourceVec(values)))
        before=ctx.world_state.state
        from collections import Counter
        counts=Counter(e.action_id for e in events)
        ids=set(counts)
        updates={}
        assignments=set()
        for rule in self.rules:
            if not ids.issuperset(rule.actions) or any(before[k]<x for k,x in rule.at_least.items()) or any(
                    before[k]>=x for k,x in rule.below.items()):
                continue
            if rule.delay:
                effects.append(ScheduleEffect(ctx.t+rule.delay,StatePatch(dict(rule.set_state))))
                continue
            assignments.update(rule.set_state)
            updates.update(rule.set_state)
            for k,v in rule.add.items():
                updates[k]=updates.get(k,before[k])+v*(counts[rule.actions[0]] if rule.per_event else 1)
        if not all(isfinite(v) for v in updates.values()):
            raise ValueError('nonfinite outcome')
        sys=ctx.bindings.meta['options'].systems
        if sys:
            from .settlement import resolve_systems
            patch=resolve_systems(sys,ctx,events,updates,assignments)
            if updates or patch.entries:
                effects.append(patch)
        elif updates:
            effects.append(StatePatch(updates))
        return tuple(effects)


@dataclass(frozen=True)
class Outcomes:
    keys: tuple
    default: object

    def __call__(self,history,i):
        if self.keys[i] is None:
            return self.default(history,i)
        return history[-1].world_state.state[self.keys[i]] if history else 0.
