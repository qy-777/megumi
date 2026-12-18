"""Public SDK handoff checks. CPython uses a mock transport. Pyodide runs the offline subset."""
import asyncio
import json
import sys
from copy import deepcopy
from pathlib import Path
from megumi import World, HumanSeat, LLMSeat, PlanSpace, history_fingerprint

ROOT = Path(__file__).resolve().parent


def read(name):
    return json.loads((ROOT/name).read_text(encoding='utf8'))


CASES = read('cases.json')


def compile_world(doc):
    return World.from_yaml(json.dumps(doc))


def start(doc, model=None):
    world = compile_world(doc)
    seats = dict(tx=model or HumanSeat(), rx=HumanSeat())
    return world, world.session(CASES['seed'], seats=seats, streams=CASES['streams'])


async def advance(w,s,step,model=False):
    indices = {k:w.observe(s,k).info.actor for k in ('rx','tx')}
    actions = {indices[k]:a for k,a in step.items() if not model or k!='tx'}
    config = {indices['tx']:dict(base_url='https://mock.invalid/v1')} if model else None
    async for event in s.stream(actions=actions,credentials=config):
        assert event['event']!='waiting'
        if model and event['event']=='seat_decided' and event['actor']==indices['tx']:
            assert not event['fallback']


def plans(view):
    if view.space is None:
        return view.plans
    space = PlanSpace.restore(view.space)
    return [row for row in CASES['send_plans'] if row in space]


def hint(view):
    # Example adapter. Never inspect the source, another seat or a diagnostic.
    return 'attempt_available' if 'transmit' in view.legal else 'attempt_unavailable'


def reject(doc,text):
    try:
        compile_world(doc)
    except ValueError as exc:
        assert text in str(exc),str(exc)
    else:
        raise AssertionError('unsafe input accepted')


async def run_case(case,compact=False,model=False,silent=False):
    doc = read(case['world'])
    doc['runtime']['compact_plans']=compact
    prompts = []
    if model:
        import httpx
        def respond(req):
            assert req.url.host=='mock.invalid'
            prompts.append(req.content)
            info=json.loads(json.loads(req.content)['messages'][-1]['content'])['private']
            answer=dict(actions=case['steps'][info['turn']]['tx'],rationale='fixture')
            return httpx.Response(200,json={'choices':[{'message':{'content':json.dumps(answer)}}]})
        seat=LLMSeat(httpx.MockTransport(respond))
    else:
        seat=None
    w,s=start(doc,seat)
    views=[]
    for t,step in enumerate(case['steps']):
        tx,rx=w.observe(s,'tx'),w.observe(s,'rx')
        views.append((tx.model_dump(mode='json'),hint(tx)))
        assert 'headroom' not in tx.model_dump_json()
        assert 'outcome' not in tx.model_dump_json() and 'wear' not in tx.model_dump_json()
        assert ('transmit' in tx.legal)==(t==CASES['send_step'])
        assert 'transmit' not in rx.legal
        if t==1:
            assert tx.info.present==['rx'] and tx.info.observations==[(0,rx.info.actor,0)]
            assert plans(tx)==CASES['send_plans']
        if t==2:
            assert dict(zip(tx.info.resource_names,tx.info.budget))==CASES['after_attempt_budget']
            assert all(rx.info.visible[k]==v for k,v in case['rx_after_attempt'].items())
            assert set(rx.legal)=={'idle',step['rx'][0]}
            if silent:
                step=dict(tx=['idle'],rx=['idle'])
        if t==3 and not silent:
            assert tx.info.observations[-1]==(2,rx.info.actor,case['tx_feedback'])
        await advance(w,s,step,model)
    bundle=w.export(s).to_dict()
    assert bundle['version']==4
    assert history_fingerprint(w.replay(bundle))==bundle['fingerprint']
    if not compact and not silent:
        assert bundle['fingerprint']==case['fingerprint']
    if model:
        assert len(prompts)==4
        assert all(b'headroom' not in p and b'outcome' not in p and b'wear' not in p for p in prompts)
    return views,prompts,bundle


async def paired(compact=False,model=False,silent=False):
    (a,x,u),(b,y,v)=[await run_case(c,compact,model,silent) for c in CASES['runs']]
    for step in CASES['equal_before_steps']:
        assert a[step]==b[step],step
        if model:
            assert x[step]==y[step],step
    if not compact and not silent:
        expected=read('tx.expected.json')
        assert expected['role']==CASES['compare_role']
        for name,views in [('ok',a),('fail',b)]:
            assert [dict(view=v,hint=h) for v,h in views]==expected['common']+[expected['feedback'][name]]
    assert (a[3]==b[3])==silent
    if model:
        assert (x[3]==y[3])==silent
    # A replay is host data, even if feedback was withheld.
    assert u['initial']['headroom']!=v['initial']['headroom']
    assert u['fingerprint']!=v['fingerprint']


async def visible_conditions():
    control=read(CASES['runs'][0]['world'])
    for case in CASES['blocked']:
        d=deepcopy(control)
        parts=case['path'].split('/')[1:]
        row=d
        for field in parts[:-1]:
            row=row[int(field)] if isinstance(row,list) else row[field]
        row[parts[-1]]=case['value']
        w,s=start(d)
        await advance(w,s,CASES['runs'][0]['steps'][0])
        tx=w.observe(s,'tx')
        assert 'transmit' not in tx.legal and not any('transmit' in p for p in tx.plans),case
        if case['name']=='contact_only':
            assert tx.info.observations==[(0,1,'\u22a5')]
        if case['name']=='unnoticed':
            assert tx.info.observations==[]
    # Same position at a different site must still fail the interval test.
    d=deepcopy(control)
    d['runtime']['initial_state'].update(dock=3,port=3)
    w,s=start(d)
    await advance(w,s,CASES['runs'][0]['steps'][0])
    tx=w.observe(s,'tx')
    assert tx.info.present==['rx'] and 'transmit' not in tx.legal


async def stale_evidence():
    d=read('devices.ok.json')
    d['runtime']['availability']['transmit']['remaining']=1
    w,s=start(d)
    await advance(w,s,CASES['runs'][0]['steps'][0])
    await advance(w,s,dict(tx=['idle'],rx=['idle']))
    tx=w.observe(s,'tx')
    assert tx.info.observations and 'transmit' not in tx.legal
    assert w.observe(s,'rx').info.visible['wear']==0


async def attempt_without_delivery():
    d=read('devices.ok.json')
    d['edges'][1]['detection']=0
    w,s=start(d)
    for row in CASES['runs'][0]['steps'][:2]:
        await advance(w,s,row)
    rx=w.observe(s,'rx')
    assert rx.info.visible['outcome']==1 and rx.info.observations==[]
    assert set(rx.legal)=={'idle'}


async def hidden_gate_rejected():
    reject(read(CASES['reject']['world']),CASES['reject']['message'])
    d=read('devices.ok.json')
    d['runtime']['availability']['transmit']['below']['headroom']=6
    reject(d,CASES['reject']['message'])
    d=read('devices.ok.json')
    d['actors']['tx']['reactions']=[dict(when={'headroom':5},choose={'sample':1})]
    reject(d,'reaction requires visible state')
    d=read('devices.ok.json')
    d['actions'][0]['cost']['energy']='headroom'
    reject(d,'cost')


async def projection_boundary():
    a,b=[read(c['world']) for c in CASES['runs']]
    a['runtime']['initial_state']['headroom']=4
    assert a==b
    # A declared co-presence channel explicitly releases equality of positions.
    # This counterexample must NOT be used as a private threshold encoding.
    leaked=[]
    for c in CASES['runs']:
        d=read(c['world'])
        d['runtime']['initial_state']['dock']=5
        d['runtime']['social']['positions']['rx']='headroom'
        w,s=start(d)
        leaked.append(w.observe(s,'tx').info.present)
    assert leaked==[['rx'],[]]


CYCLE=read('cycle.cases.json')


def cycle(doc=None,extra=None):
    w=compile_world(doc or read(CYCLE['world']))
    return w,w.session(CYCLE['seed'],streams=CYCLE['streams'],seats={'hub':HumanSeat(),**(extra or {})})


async def submit(session,actions=None,auto=False):
    return [event async for event in session.stream(actions=actions,auto=auto)]


def build(view):
    # Only this seat's legal space is used during selection. A click is never a step.
    order=next(row['picks'] for row in CYCLE['choices'] if row['step']==view.step)
    space=PlanSpace.restore(view.space)
    picks=[]
    for aid in order:
        assert aid in space.extend(picks)
        picks.append(aid)
    exact=space.canonical(picks)
    assert exact and exact in space
    return {view.info.actor:list(exact)}


async def cycle_run(fast):
    w,s=cycle()
    expected=CYCLE['expected']
    turns=[]
    waits=[]
    if fast:
        initial,=await submit(s,auto=True)
        assert initial['event']=='waiting'
        waits.append(initial['info']['turn'])
    while True:
        view=w.observe(s,'hub')
        t=view.step
        assert t<expected['steps']
        assert (view.info.logical_round,view.info.phase)==(t//5,CYCLE['phase_order'][t%5])
        budget=dict(zip(view.info.resource_names,view.info.budget))
        assert budget==dict(slot=expected['slot'],energy=expected['energy'][t])
        assert view.info.visible['result']==int(t>=expected['result_due'])
        assert view.active==(t%5 in (0,1))
        if t%5==0:
            assert not set(CYCLE['targets']).intersection(view.legal)
            assert w.observe(s,'a').info.visible['busy_a']==0
        if t%5==1:
            assert set(CYCLE['targets']).intersection(view.legal)=={'poll_hub_a','poll_hub_b'}
            assert w.observe(s,'a').info.visible['busy_a']==1
        if t%5==2:
            assert 'reply_a_hub' in w.observe(s,'a').legal and not w.observe(s,'b').active
        if t%5==3:
            assert 'reply_b_hub' not in w.observe(s,'b').legal
            assert 'late' in w.observe(s,'b').legal and not w.observe(s,'a').active
        if t%5==4:
            assert all(not w.observe(s,k).active for k in ('hub','a','b','c'))
            assert (t-2,1,2) in view.info.observations and (t-1,2,4) in view.info.observations
        actions=build(view) if view.active else None
        assert w.observe(s,'hub')==view
        events=await submit(s,actions,fast)
        turns.extend(e['turn'] for e in events if e['event']=='step_settled')
        waits.extend(e['info']['turn'] for e in events if e['event']=='waiting')
        if s.state=='FINISHED':
            break
        assert w.observe(s,'hub').step>t
    assert turns==list(range(1,11)) and waits==([0,1,5,6] if fast else [])
    wire=w.export(s).to_dict()
    assert wire['version']==4 and wire['fingerprint']==expected['fingerprint']
    assert history_fingerprint(w.replay(wire))==wire['fingerprint']
    return wire


async def cycle_clocks():
    assert await cycle_run(False)==await cycle_run(True)


async def menu_vectors():
    w,s=cycle()
    for vector in read('menu.vectors.json'):
        view=w.observe(s,'hub')
        assert view.step==vector['step'] and view.model_dump(mode='json')['space']==vector['space']
        space=PlanSpace.restore(view.space)
        for row in vector['checks']:
            picks=row['picks']
            assert sorted(space.extend(picks))==row['next']
            assert space.canonical(picks)==(tuple(row['exact']) if row['exact'] else None)
        await submit(s,build(view),True)


async def target_isolation():
    for target in ('a','b'):
        w,s=cycle()
        await submit(s,{0:['calibrate']})
        event,=await submit(s)
        assert event['event']=='waiting'
        assert set(event['families']['poll'])=={'poll_hub_a','poll_hub_b'}
        assert w.observe(s,'hub').step==1
        await submit(s,{0:['poll_hub_'+target]})
        for peer in ('a','b','c'):
            items=w.observe(s,peer).info.observations
            assert ((1,0,1) in items)==(peer==target)
        assert ('reply_a_hub' in w.observe(s,'a').legal)==(target=='a')
        await submit(s)
        assert ('late' in w.observe(s,'b').legal)==(target=='b')
    d=read('cycle.json')
    d['blueprint']['pairs']['poll']['mutex']=True
    w,s=cycle(d)
    await submit(s,{0:['calibrate']})
    space=PlanSpace.restore(w.observe(s,'hub').space)
    assert 'poll_hub_b' in space.extend() and 'poll_hub_b' not in space.extend(['poll_hub_a'])
    d=read('cycle.json')
    d['runtime']['systems']={'entities':{'ghost':'device'}}
    d['blueprint']['pairs']['poll']['targets'].append('ghost')
    reject(d,'invalid pair endpoints')


async def invalid_plan():
    for picks in (['isolate','poll_hub_a'],['poll_hub_a','poll_hub_a'],['poll_hub_c'],
                  ['sample','calibrate','poll_hub_a','poll_hub_b']):
        w,s=cycle()
        await submit(s,{0:['calibrate']})
        before=w.observe(s,'hub')
        try:
            await submit(s,{0:picks})
        except ValueError as exc:
            assert 'illegal' in str(exc)
        else:
            raise AssertionError(picks)
        assert w.observe(s,'hub')==before


async def pending_is_private():
    from megumi import ExternalSeat
    async def staged(actor,aid):
        w,s=cycle(extra={'hub':ExternalSeat(),'a':ExternalSeat()})
        await submit(s,{0:{'actions':['calibrate']},1:{'actions':['pulse_a_hub']}})
        peer=('a','hub')[actor]
        before=w.observe(s,peer)
        events=await submit(s,{actor:{'actions':[aid]}},True)
        assert len(events)==1 and events[0]['event']=='waiting'
        assert events[0]['info']['actor']==before.info.actor
        assert w.observe(s,peer)==before and before.step==1
        await submit(s,{1-actor:{'actions':['idle']}})
        assert w.observe(s,peer).step==2
        return events[0]
    assert await staged(0,'poll_hub_a')==await staged(0,'poll_hub_b')
    assert await staged(1,'tap')==await staged(1,'idle')


async def due_clock():
    w,s=cycle()
    await submit(s,{0:['calibrate']})
    await submit(s,{0:['sample']})
    assert w.observe(s,'a').info.visible['busy_a']==1
    restored=w.restore(s.checkpoint(w.id,w.config_hash).model_dump(),seats={'hub':HumanSeat()})
    for game in (s,restored):
        for t in (2,3,4):
            v=w.observe(game,'hub')
            assert v.step==t and v.info.visible['result']==int(t==4)
            assert w.observe(game,'a').info.visible['busy_a']==1
            await submit(game)
        assert w.observe(game,'a').info.visible['busy_a']==0
    # A five-step delay from dispatch 1 is due on dispatch 6, not on cycle start 5.
    d=read('cycle.json')
    d['runtime']['effects'][0]['delay']=5
    w,s=cycle(d)
    await submit(s,{0:['calibrate']})
    await submit(s,{0:['sample']},True)
    assert w.observe(s,'hub').step==5 and w.observe(s,'hub').info.visible['result']==0
    await submit(s,{0:['calibrate']})
    assert w.observe(s,'hub').step==6 and w.observe(s,'hub').info.visible['result']==1
    d['runtime']['effects'][0].update(add={'result':1})
    reject(d,'delay requires set_state only')


async def verify(mock=False):
    if not __debug__:
        raise RuntimeError('checks require assertions enabled')
    checks=dict(paired_views=paired, compact_views=lambda:paired(True),
                withheld_feedback=lambda:paired(silent=True), visible_conditions=visible_conditions,
                stale_evidence=stale_evidence, attempt_without_delivery=attempt_without_delivery,
                hidden_gate_rejected=hidden_gate_rejected, projection_boundary=projection_boundary,
                cycle_clocks=cycle_clocks,menu_vectors=menu_vectors,target_isolation=target_isolation,
                invalid_plan=invalid_plan,pending_is_private=pending_is_private,due_clock=due_clock)
    if mock:
        checks.update(mock_inputs=lambda:paired(model=True),
                      mock_compact_inputs=lambda:paired(True,True),
                      mock_withheld=lambda:paired(True,True,True))
    index=read('index.json')
    assert index['protocol']=='megumi-capabilities/1'
    names=set()
    for cap in index['capabilities'].values():
        assert all(cap.get(k) for k in ('entrypoints','positive','negative','limits','semantics'))
        names.update(cap['positive']+cap['negative'])
    assert names==set(checks)|set(index['mock_only'])
    for name,check in checks.items():
        await check()
    return dict(protocol=index['protocol'],revision=index['revision'],sdk=index['sdk']['version'],
                passed=list(checks),skipped=sorted(names-set(checks)))


if __name__=='__main__':
    from importlib.metadata import version
    if version('megumi-engine')!=read('index.json')['sdk']['version']:
        raise SystemExit('install the pinned rc11 wheel')
    print(json.dumps(asyncio.run(verify(mock='--offline' not in sys.argv))))
