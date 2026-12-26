"""Simultaneous event accounting. Read the step-open snapshot, commit once."""
from collections import defaultdict
from dataclasses import dataclass
from fractions import Fraction
from math import isfinite

from megumi.schemas.structures import lottery_rank
from megumi.kernel.defaults import ScopeVisibility
from megumi.kernel.protocols import StatePatch, VisibilityPlan, ObjectiveVector


@dataclass(frozen=True)
class JournalPatch(StatePatch):
    entries: tuple


def apply_legs(sys,available,balances,legs):
    """Share opening liquidity, bounds and exact accounting across all payments."""
    debits, net = defaultdict(Fraction), defaultdict(Fraction)
    for source,target,amount in legs:
        debits[source] += amount
        net[source] -= amount
        net[target] += amount
    if any(available[k]<v for k,v in debits.items()):
        return 'insufficient'
    trial = {k:balances[k]+v for k,v in net.items()}
    try:
        for k,value in trial.items():
            sys.check_account(k,value)
            if Fraction(str(float(value)))!=value:
                raise ValueError('inexact balance')
            if k in sys.fields:
                sys.fields[k].check(k,float(value))
    except ValueError:
        return 'bounds'
    for key,value in debits.items():
        available[key] -= value
    balances.update(trial)


def settle_exchanges(sys, ctx, events, before, updates, rows, names):
    """Each agreement can settle once per step. Credits never fund this step."""
    current = {(names[e.actor], e.action_id) for e in events}
    previous = {(names[i], e.action_id) for i, group in ctx.history[-1].events.items()
                for e in group} if ctx.history else set()
    opening = {key:Fraction(str(before[key])) for key in sys.accounts}
    available = opening.copy()
    balances = opening.copy()
    settled_groups = set()
    def order(item):
        name,rule=item
        key=rule.lottery_key or sys._auto_draws.get(name)
        draw=''
        if key:
            seed=ctx.rng.streams[0] if ctx.rng.streams else ctx.rng.master_seed
            draw=lottery_rank(seed,ctx.rng.episode_id,ctx.t,key)
        return -rule.priority,draw,key or name
    for name, rule in sorted(sys.exchanges.items(), key=order):
        if not (current.intersection(rule.consent.items()) or previous.intersection(rule.previous.items())):
            continue
        if rule.completed and before[rule.completed]:
            rows.append(('exchange',name,'closed'))
            continue
        if not (rule.consent.items()<=current and rule.previous.items()<=previous):
            rows.append(('exchange',name,'missing_consent'))
            continue
        if rule.exclusive_group in settled_groups:
            rows.append(('exchange',name,'closed'))
            continue
        failure = apply_legs(sys,available,balances,(
            (leg.source,leg.target,Fraction(str(leg.amount))) for leg in rule.legs))
        if failure:
            rows.append(('exchange',name,failure))
            continue
        if rule.exclusive_group:
            settled_groups.add(rule.exclusive_group)
        if rule.completed:
            updates[rule.completed] = 1.
        rows.append(('exchange',name,'settled',tuple(
            (leg.source,leg.target,leg.amount) for leg in rule.legs)))
    if sys.institutions:
        from .institutions import settle as settle_institutions
        settle_institutions(sys,ctx,events,names,available,balances,rows,apply_legs,updates)
    if sys.commitments:
        from .commitments import settle
        settle(sys,ctx,events,names,available,balances,rows,apply_legs)
    updates.update({k:float(v) for k,v in balances.items() if v!=opening[k]})


def resolve_systems(sys,ctx,events,updates,assignments):
    before=ctx.world_state.state
    sys.check_state(before)
    names=ctx.bindings.meta['compiler'].names
    stable=ctx.bindings.meta['stable_ids']
    claims=defaultdict(list)
    changes=defaultdict(Fraction)
    rows=[]
    if sys.exchanges or sys.commitments or sys.institutions:
        settle_exchanges(sys,ctx,events,before,updates,rows,names)
    for rule in sys.transfers:
        for ev in events:
            if ev.action_id!=rule.action or rule.actor not in (None,names[ev.actor]):
                continue
            ref=(ctx.t,names[ev.actor],ev.event_idx,rule.action,rule.source,rule.target)
            if any(before[k]!=x for k,x in rule.when.items()):
                rows.append(('blocked',ref,rule.amount,0))
                continue
            rank=(-rule.priority,stable[ev.actor],ev.event_idx,rule.target)
            claims[rule.source].append((rank,ref,Fraction(str(rule.amount)),rule.allocation))
    for src,group in sorted(claims.items()):
        balance=Fraction(str(before[src]))
        total=sum(item[2] for item in group)
        share=min(Fraction(1),balance/total)
        for rank,ref,amount,policy in sorted(group):
            allocated=amount*share if policy=='proportional' else amount if amount<=balance else 0
            balance-=allocated
            changes[src]-=allocated
            changes[ref[-1]]+=allocated
            rows.append(('transfer',ref,float(amount),float(allocated)))
    for k,x in changes.items():
        updates[k]=float(Fraction(str(before[k]))+x)
    ids={e.action_id for e in events}
    increments=defaultdict(Fraction)
    for p in sys.processes:
        due=before[p.timer]
        if due and p.cancel in ids:
            status='cancel'
            updates[p.timer]=0
        elif due and ctx.t>=due:
            ok=(all(before[k]==x for k,x in p.require.items())
                and all(before[k]>=x for k,x in p.at_least.items())
                and all(before[k]<x for k,x in p.below.items()))
            result=p.success if ok else p.failure
            if result.keys() & updates.keys():
                raise ValueError(f'conflicting process writes at {p.timer}')
            assignments.update(result)
            updates.update(result)
            updates[p.timer]=0
            status='success' if ok else 'failure'
        elif not due and p.start in ids:
            updates[p.timer]=ctx.t+p.duration
            status='start'
        else:
            continue
        if status!='start':
            for key,value in getattr(p,status+'_add').items():
                increments[key]+=Fraction(str(value))
        rows.append(('process',p.timer,status,ctx.t,due or updates[p.timer]))
    for key,value in increments.items():
        if key in assignments:
            raise ValueError(f'conflicting process writes at {key}')
        try:
            updates[key]=float(Fraction(str(updates.get(key,before[key])))+value)
        except OverflowError as exc:
            raise ValueError('nonfinite settlement') from exc
    sys.check_state({**before,**updates})
    if not all(isfinite(x) for x in updates.values()):
        raise ValueError('nonfinite settlement')
    return JournalPatch(dict(sorted(updates.items())),tuple(rows))


@dataclass(frozen=True)
class JointDiscovery:
    rates: dict
    opposed: bool
    stable: tuple

    def __call__(self,history,actions,shock,i,rng):
        from megumi.kernel.protocols import DiscoveryVector
        from megumi.kernel.rng import STAGE_DISCOVERY
        u=rng.uniform(len(history),STAGE_DISCOVERY,actor_i=i)
        pairs=sorted((p for p in self.rates if p[0]==i),key=lambda p:self.stable[p[1]])
        return DiscoveryVector(p={p:float((u>=1-self.rates[p]) if n and self.opposed
                                         else (u<self.rates[p])) for n,p in enumerate(pairs)})


@dataclass(frozen=True)
class RoutedVisibility:
    systems: object

    def __call__(self,events,ctx):
        b=ctx.bindings
        names=b.meta['compiler'].names
        opts=b.meta['options']
        state=ctx.world_state.state
        plan=ScopeVisibility()(events,ctx)
        by_id={(e.actor,e.event_idx):e.action_id for e in events}
        active={n:{(e.source,e.target) for e in edges if e.value(state)>e.threshold}
                for n,edges in self.systems.networks.items()}

        def permits(i,j,idx):
            route=self.systems.routes.get(by_id[i,idx])
            if not route:
                return True
            a,c=names[i],names[j]
            if route.network and (a,c) not in active[route.network]:
                return False
            if route.colocated:
                fields=opts.social.positions
                if a not in fields or c not in fields:
                    return False
                loc=state[fields[a]]
                if loc!=state[fields[c]] or loc in (self.systems.transit.get(a),self.systems.transit.get(c)):
                    return False
            return True

        receivers={(i,j):tuple(idx for idx in ids if permits(i,j,idx))
                   for (i,j),ids in plan.receivers.items()}
        return VisibilityPlan(receivers=receivers,receipts=frozenset(
            (i,j,e) for i,j,e in plan.receipts if e in receivers.get((i,j),())))


@dataclass(frozen=True)
class VectorObjective:
    names: tuple
    systems: object
    fallback: object

    def __call__(self,h,i):
        keys=self.systems.objectives.get(self.names[i])
        if not keys:
            return self.fallback(h,i)
        return ObjectiveVector(tuple(h[-1].world_state.state[k] if h else 0. for k in keys))


def project_exchanges(info, sys, history, start, i, actor):
    """Only parties who actually authorized a leg learn the binary outcome."""
    if not sys.exchanges or len(history)<=start:
        return
    last = history[-1]
    receipts = []
    for effect in last.effects:
        if not isinstance(effect,JournalPatch):
            continue
        for entry in effect.entries:
            if entry[0]!='exchange':
                continue
            _, name, status = entry[:3]
            rule = sys.exchanges[name]
            if not rule.receipts:
                continue
            if actor in rule.consent:
                step, action = last, rule.consent[actor]
            elif actor in rule.previous and len(history)>1:
                step, action = history[-2], rule.previous[actor]
            else:
                continue
            if any(e.action_id==action for e in step.events.get(i,())):
                receipts.append(dict(exchange=name,step=last.t,settled=status=='settled'))
    if receipts:
        info['exchange_receipts'] = receipts


def enrich_projection(info,b,i):
    """Optional linear filters use exactly the sender symbols still in the window."""
    sys=b.meta['options'].systems
    names=b.meta['compiler'].names
    estimates={}
    for name,est in sys.estimates.items():
        if est.owner!=names[i]:
            continue
        value=est.prior
        for t,sender,symbol in info['observations']:
            if names[sender]==est.source and str(symbol) in est.evidence:
                value+=est.gain*(est.evidence[str(symbol)]-value)
        estimates[name]=value
    if estimates:
        info['estimates']=estimates
    labels={k:sys.fields[k].labels[int(v)] for k,v in info.get('visible',{}).items()
            if k in sys.fields and sys.fields[k].labels}
    if labels:
        info['labels']=labels
