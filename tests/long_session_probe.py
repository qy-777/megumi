"""Public rc13 probe for CPython and Pyodide."""
import json
from megumi import World, HumanSeat, PlanSpace, history_fingerprint


def document():
    return dict(rounds=3,actors={
        'a':dict(actions=['left'],budget=dict(slot=1)),
        'b':dict(actions=['right'],budget=dict(slot=1)),
        'hub':dict(actions=['start','repair','cancel'],budget=dict(slot=1))},
        actions=[dict(id=n,cost=dict(slot=1),signal=i) for i,n in enumerate(['left','right'])]+[
            dict(id=n,cost=dict(slot=1)) for n in ['start','repair','cancel']],
        edges=[dict(source=n,target='hub',detection=1) for n in ('a','b')],
        runtime=dict(compact_plans=True,renewable=['slot'],
            phases=[dict(id=f'p{i}',active=['a','b'] if i==0 else ['hub'] if i in (1,2,6) else [])
                    for i in range(20)],
            initial_state=dict(timer=0,health=0,temp=2,ok=0,points=0),
            visible_fields=dict(hub=['timer','temp','ok','points']),
            availability=dict(start=dict(below=dict(timer=1),condition={'all':[
                dict(received=dict(sender='a',symbols=['0'],within=1)),
                dict(received=dict(sender='b',symbols=['1'],within=1)),
                {'any':[dict(at_least=dict(ok=1)),{'not':dict(below=dict(temp=2))}]}]}),
                repair=dict(at_least=dict(timer=1)),cancel=dict(at_least=dict(timer=1))),
            effects=[dict(actions=['repair'],set_state=dict(health=1))],
            systems=dict(processes=[dict(start='start',timer='timer',duration=25,
                cancel='cancel',at_least=dict(health=1),success_add=dict(points=3),
                failure_add=dict(points=-2),cancel_add=dict(points=1))])))


async def run(limit=None,resume=False,choice='repair',expected=3):
    w=World.from_yaml(json.dumps(document()))
    seats={k:HumanSeat() for k in ('a','b','hub')}
    s=w.session(71,seats=seats,streams={'channel':11})
    steps=[]
    while len(steps)<60:
        t=len(steps)
        v=w.observe(s,'hub')
        assert v.step==t and 'health' not in v.info.visible
        assert v.info.visible['points']==(expected if t>26 else 0)
        actions={}
        if t%20==0:
            for n,a in [('a','left'),('b','right')]:
                actions[w.observe(s,n).info.actor]=[a]
        if v.active:
            plan=PlanSpace.restore(v.space)
            if t==1:
                assert ('start',) in plan
            pick={1:'start',2:'repair' if choice=='repair' else None,
                  26:choice if choice=='cancel' else 'repair' if choice=='late' else None}.get(t)
            actions[v.info.actor]=[pick] if pick else ['idle']
        rows=[r async for r in s.stream(actions=actions,auto=True,max_steps=limit)]
        steps.extend(r['turn'] for r in rows if r['event']=='step_settled')
        assert len(steps)>t and (limit is None or len(steps)-t<=limit)
        if resume and len(steps) in (2,26,27):
            s=w.restore(s.checkpoint(w.id,w.config_hash).model_dump(),seats=seats)
    assert steps==list(range(1,61))
    assert 'points' not in w.observe(s,'a').info.visible
    wire=w.export(s).to_dict()
    assert wire['version']==4 and history_fingerprint(w.replay(wire))==wire['fingerprint']
    return wire


async def verify():
    wire=await run()
    assert wire==await run(1,True)==await run(7)
    await run(1,True,'late',-2)
    await run(1,True,'cancel',1)
    return wire['fingerprint']


if __name__=='__main__':
    import asyncio
    print(asyncio.run(verify()))
