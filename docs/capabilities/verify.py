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


async def verify(mock=False):
    if not __debug__:
        raise RuntimeError('checks require assertions enabled')
    checks=dict(paired_views=paired, compact_views=lambda:paired(True),
                withheld_feedback=lambda:paired(silent=True), visible_conditions=visible_conditions,
                stale_evidence=stale_evidence, attempt_without_delivery=attempt_without_delivery,
                hidden_gate_rejected=hidden_gate_rejected, projection_boundary=projection_boundary)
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
