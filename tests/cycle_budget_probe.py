"""A self-contained rc12 consumer check for CPython and Pyodide."""
import json
from megumi import World, HumanSeat, PlanSpace, history_fingerprint


def document():
    return dict(rounds=2,actors={
        'hub':dict(actions=['scan'],budget=dict(energy=3,slot=2,battery=6)),
        'a':dict(actions=[],budget=dict(energy=1)),
        'b':dict(actions=[],budget=dict(energy=1))},
        actions=[dict(id='scan',cost=dict(energy=1,slot=1,battery=1),max_per_step=1)],
        edges=[dict(source='hub',target=peer,detection=1) for peer in ('a','b')],
        blueprint=dict(pairs=dict(poll=dict(owners=['hub'],targets=['a','b'],signal=1,
            cost=dict(energy=1,slot=1,battery=1),max_per_step=1))),
        runtime=dict(compact_plans=True,renewable=['slot'],cycle_renewable=['energy'],
            phases=[dict(id='sense',active=['hub']),dict(id='dispatch',active=['hub']),
                    dict(id='settle',active=[])],
            initial_state={'ready':0},visible_fields={'hub':['ready']},
            effects=[dict(actions=['scan'],delay=3,set_state={'ready':1})]))


def balance(view):
    return dict(zip(view.info.resource_names,view.info.budget))


async def advance(session,actions,auto=False):
    return [e async for e in session.stream(actions=actions,auto=auto)]


async def run(fast,checkpoint=False):
    w=World.from_yaml(json.dumps(document()))
    seats={'hub':HumanSeat()}
    s=w.session(71,seats=seats,streams={'channel':11})
    settled=[]
    for t in range(6):
        if fast and t%3==2:
            continue
        view=w.observe(s,'hub')
        assert view.step==t and view.info.logical_round==t//3
        assert view.info.visible['ready']==int(t>=3)
        assert balance(view)==dict(energy=[3,2,0,3,2,1][t],slot=2,battery=[6,5,3,3,2,1][t])
        if view.active:
            menu=PlanSpace.restore(view.space)
            picks=['scan'] if t%3==0 else (['poll_hub_b','poll_hub_a'] if t==1 else ['poll_hub_b'])
            assert all(a in menu.extend(picks[:i]) for i,a in enumerate(picks))
            plan=menu.canonical(picks)
            assert plan and plan in menu
            actions={view.info.actor:list(plan)}
        else:
            actions=None
        events=await advance(s,actions,fast)
        settled.extend(e['turn'] for e in events if e['event']=='step_settled')
        if checkpoint and t in (1,2):
            s=w.restore(s.checkpoint(w.id,w.config_hash).model_dump(),seats=seats)
    assert settled==[1,2,3,4,5,6]
    assert balance(w.observe(s,'hub'))==dict(energy=1,slot=2,battery=1)
    wire=w.export(s).to_dict()
    history=w.replay(wire)
    assert wire['version']==4 and history_fingerprint(history)==wire['fingerprint']
    assert history[3].fired and not history[2].active_actors
    return wire


async def verify():
    slow=await run(False)
    assert slow==await run(True)==await run(False,True)
    return slow['fingerprint']


if __name__=='__main__':
    import asyncio
    print(asyncio.run(verify()))
