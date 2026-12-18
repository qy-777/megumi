"""Finite declarative outcomes. Predicates read the same pre-settlement snapshot."""
from dataclasses import dataclass, replace
from math import isfinite

from megumi.kernel.defaults import StandardResolver
from megumi.kernel.protocols import ResourceVec, ScheduleEffect, StatePatch


@dataclass(frozen=True)
class AvailabilityMask:
    base: object
    gates: dict
    social: object = None

    def __call__(self,ctx,i):
        mask=dict(self.base(ctx,i))
        state=ctx.world_state.state
        b=ctx.bindings
        for action in mask:
            gate = self.gates.get(action)
            if not gate or not mask[action]:
                continue
            if gate.received:
                opts=b.meta['options']
                cue=gate.received
                width=b.meta['phase_width']
                start=ctx.t-cue.within
                if opts.memory_window is not None:
                    start=max(start,(ctx.t//width-opts.memory_window)*width)
                src=b.meta['compiler'].names.index(cue.sender)
                if not any(t>=start and sender==src and str(y) in cue.symbols
                           for t,sender,y in ctx.info_sets[i].observations):
                    mask[action]=False
                    continue
            if (ctx.bindings.rounds-ctx.t < gate.remaining
                    or any(state[k]<x for k,x in gate.at_least.items())
                    or any(state[k]>=x for k,x in gate.below.items())):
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

    def __call__(self,events,ctx):
        effects=[]
        for item in StandardResolver()(events,ctx):
            values=tuple(0. if k in self.renew else v for k,v in enumerate(item.delta.values))
            effects.append(replace(item,delta=ResourceVec(values)))
        before=ctx.world_state.state
        from collections import Counter
        counts=Counter(e.action_id for e in events)
        ids=set(counts)
        updates={}
        for rule in self.rules:
            if not ids.issuperset(rule.actions) or any(before[k]<x for k,x in rule.at_least.items()) or any(
                    before[k]>=x for k,x in rule.below.items()):
                continue
            if rule.delay:
                effects.append(ScheduleEffect(ctx.t+rule.delay,StatePatch(dict(rule.set_state))))
                continue
            updates.update(rule.set_state)
            for k,v in rule.add.items():
                updates[k]=updates.get(k,before[k])+v*(counts[rule.actions[0]] if rule.per_event else 1)
        if not all(isfinite(v) for v in updates.values()):
            raise ValueError('nonfinite outcome')
        sys=ctx.bindings.meta['options'].systems
        if sys:
            from .settlement import resolve_systems
            patch=resolve_systems(sys,ctx,events,updates)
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
