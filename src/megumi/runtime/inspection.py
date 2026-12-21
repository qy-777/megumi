"""Read-only author views. Never used as a policy input or a play endpoint."""
from types import SimpleNamespace

from megumi.kernel.kernel import prepare_step, apply_interventions, action_menu
from megumi.replay.bundle import history_fingerprint
from megumi.kernel.telemetry import extract_misreading_chains
from megumi.runtime.dialogue import player_view


from megumi.kernel.sandbox import request_budget


@request_budget()
def projection(game, actor):
    line=game.line
    b=apply_interventions(line.bindings,game.ops,line.history,line.t)
    if actor not in b.actors:
        raise ValueError('unknown actor')
    done=line.t>=b.rounds or line.world_state.terminated
    if done:
        ctx=SimpleNamespace(bindings=b,t=line.t,history=line.history,budgets=line.budgets,
                            world_state=line.world_state,info_sets={actor:b.info(line.history,actor,line.t)})
        active=()
    else:
        ctx,active,_=prepare_step(b,line.history,line.budgets,line.t,line.rng,world_state=line.world_state)
    mask,menu=action_menu(ctx,actor) if actor in active else (None,None)
    info=game._seat_info(ctx,actor,mask)
    result=dict(view='seat',step=line.t,active=actor in active,legal=[],
                info=player_view(b,line.history,info,game.rows))
    if actor in active:
        result['legal']=[a for a in b.meta.get('menu_ids',{}).get(actor,b.actions) if mask.get(a)]
        if hasattr(menu,'describe'):
            result['space']=menu.describe()
        else:
            result['plans']=[row for row in menu if row] if menu is not None else [(a,) for a in result['legal']]
    return result


def trace(rec,previous):
    state=rec.world_state.state
    return dict(turn=rec.t,actions={i:[e.action_id for e in events] for i,events in rec.events.items()},
        observed=extract_misreading_chains([rec]),
        changed={k:[previous.get(k),v] for k,v in state.items() if previous.get(k)!=v},
        ledger=[entry for effect in rec.effects for entry in getattr(effect,'entries',())],
        due=[item.trigger_t for item in rec.world_state.scheduled],
        fired=len(rec.fired),budgets={i:b.values for i,b in rec.budgets.items()})


def inspect_world(game):
    line=game.line
    b=line.bindings
    s=b.meta['scenario']
    sys=s.runtime.systems if s.runtime else None
    names=list(s.actors)
    state=line.world_state.state
    networks={'information':[dict(source=names[i],target=names[j],value=p*s.controls.reach,
                                   active=p*s.controls.reach>0)
                             for (i,j),p in b.meta['compiler'].detection.items()]}
    if sys:
        for name,edges in sys.networks.items():
            networks[name]=[dict(source=e.source,target=e.target,value=e.value(state),
                                 active=e.value(state)>e.threshold) for e in edges]
    result=dict(view='author',eligible_for_evaluation=False,step=line.t,
                fingerprint=history_fingerprint(line.history),actors=names,
                entities=sys.entities if sys else {},networks=networks,state=dict(state),
                remaining={i:list(x.values) for i,x in line.budgets.items()},
                resources=b.meta['resource_names'])
    if line.history:
        previous=line.history[-2].world_state.state if line.t>1 else game.initial
        result['last']=trace(line.history[-1],previous)
    return result


def diagnose(game):
    """Explain current single-action masks, never assert global reachability from a witness."""
    line=game.line
    b=line.bindings
    s=b.meta['scenario']
    axes=b.meta['resource_names']
    opts=s.runtime
    rows={}
    for i,name in enumerate(s.actors):
        view=projection(game,i)
        budget=view['info']['budget']
        own=b.meta['actor_spaces'][i]
        inventory={}
        for a in own:
            cost=b.cost(a,line.history,i,line.t).values
            reason=[]
            if not view['active']:
                reason.append('inactive')
            if a not in view['legal']:
                reason.extend(f'budget.{k}' for k,x,y in zip(axes,cost,budget) if x>y)
                gate=opts.availability.get(a) if opts else None
                if gate:
                    visible=view['info'].get('visible',{})
                    reason.extend('below_min.'+k for k,v in gate.at_least.items() if visible.get(k,0)<v)
                    reason.extend('above_max.'+k for k,v in gate.below.items() if visible.get(k,0)>=v)
                    if b.rounds-line.t<gate.remaining:
                        reason.append('remaining')
                if not reason:
                    reason.append('feasibility')
            inventory[a]=dict(cost=dict(zip(axes,cost)),blocked=reason)
        rows[name]=inventory
    return rows


@request_budget()
def restricted_menu(game, actor, keys, prefix):
    """Evaluate a subset-closed plan family without constructing a full projection."""
    line=game.line
    b=apply_interventions(line.bindings,game.ops,line.history,line.t)
    if line.t>=b.rounds or line.world_state.terminated:
        return ()
    domain=b.meta['domains'][actor]
    ids=tuple(sorted(set(keys).union(prefix),key=domain.order.__getitem__))
    social=b.meta['options'].social
    groups=(social.meetings,social.requests) if social else ({},{})
    b=b.replace_meta(
        query_ids=ids,
        menu_ids={actor:ids},
        social_ids={actor:tuple(tuple(k for k in ids if k in group) for group in groups)},
    )
    ctx,active,_=prepare_step(b,line.history,line.budgets,line.t,line.rng,world_state=line.world_state)
    if actor not in active:
        return ()
    mask,menu=action_menu(ctx,actor)
    if hasattr(menu,'canonical'):
        return tuple(k for k in keys if menu.canonical((*prefix,k)))
    if prefix:
        return ()
    return tuple(k for k in keys if mask.get(k))
