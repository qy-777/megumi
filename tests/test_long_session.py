import asyncio
import json
import runpy

import pytest
from megumi import World, HumanSeat, PlanSpace, history_fingerprint
from megumi.kernel.sandbox import SandboxLimitError, request_budget

probe=runpy.run_path('tests/long_session_probe.py')
document=probe['document']


@pytest.fixture(autouse=True)
def sandbox(monkeypatch):
    monkeypatch.setenv('MEGUMI_SANDBOX_MODE','1')


def compile_world(d):
    return World.from_yaml(json.dumps(d))


def test_public_long_session():
    assert asyncio.run(probe['verify']())=='65033fbf5684328290aef753cae19f71'


def basic(n):
    return dict(rounds=n,actors=dict(device=dict(budget=100)),
                actions=[dict(id='pulse',cost=[1,0],signal=0)],edges=[])


@pytest.mark.parametrize('steps',[1,2,13,240])
def test_stream_budget_and_deadline(steps):
    w=compile_world(basic(steps))
    s=w.session(81,streams=dict(channel=99))
    for bad in (0,-1,1.0,True):
        with pytest.raises(ValueError,match='max_steps'):
            list(s.events(auto=True,max_steps=bad))
    with pytest.raises(SandboxLimitError,match='deadline'):
        with request_budget(-1):
            list(s.events(auto=True))
    turns=[]
    while len(turns)<steps:
        rows=list(s.events(auto=True,max_steps=11))
        batch=[r['turn'] for r in rows if r['event']=='step_settled']
        assert 0<len(batch)<=11
        turns.extend(batch)
    assert turns==list(range(1,steps+1))
    wire=w.export(s).to_dict()
    assert history_fingerprint(w.replay(wire))==wire['fingerprint']


def test_work_bounds():
    with pytest.raises(SandboxLimitError,match='action_rows'):
        compile_world(basic(10**8))
    d=document()
    d['runtime']['compact_plans']=False
    d['actors']['hub']['budget']['slot']=100
    with pytest.raises(SandboxLimitError,match='plan_search'):
        compile_world(d)
    d=document()
    d['rounds']=57
    with pytest.raises(SandboxLimitError,match='history_work'):
        compile_world(d)


def view(d,omitted=None):
    w=compile_world(d)
    s=w.session(1,seats={n:HumanSeat() for n in d['actors']})
    actions={w.observe(s,n).info.actor:['idle' if n==omitted else a]
             for n,a in [('a','left'),('b','right')]}
    list(s.events(actions=actions,auto=True,max_steps=1))
    return w.observe(s,'hub')


def test_evidence_and_noninterference():
    d=document()
    v=view(d)
    d['runtime']['initial_state']['health']=1
    v2=view(d)
    assert v.info==v2.info and v.space==v2.space
    assert ('start',) in PlanSpace.restore(v.space)
    for sender in ('a','b'):
        assert ('start',) not in PlanSpace.restore(view(d,sender).space)
    d['runtime']['initial_state']['temp']=1
    assert ('start',) not in PlanSpace.restore(view(d).space)
    d['runtime']['initial_state']['ok']=1
    assert ('start',) in PlanSpace.restore(view(d).space)


@pytest.mark.parametrize('invalid',[
    {'any':[{'remaining':1},{'not':{'at_least':{'health':1}}}]},
    {'received':dict(sender='a',symbols=['∅'],within=1)},
    {'received':dict(sender='a',symbols=['2'],within=1)},
    {'all':[]},{'remaining':1,'any':[{'remaining':2}]},
    {'all':[{'remaining':1}]*128}, {'not':{'action':'repair'}}])
def test_invalid_gate(invalid):
    d=document()
    d['runtime']['availability']['start']['condition']=invalid
    with pytest.raises(ValueError):
        compile_world(d)


def test_protected_delay_and_accounts():
    d=document()
    d['runtime']['effects'][0]['set_state']['timer']=0
    with pytest.raises(ValueError,match='reserved'):
        compile_world(d)
    d=document()
    d['runtime']['systems']['accounts']=dict(points=dict(owner='hub',asset='coin'))
    with pytest.raises(ValueError,match='reserved'):
        compile_world(d)


def test_due_add_combines_with_concurrent_add_and_blocks_set():
    d=document()
    rt=d['runtime']
    rt['systems']['processes'][0]['duration']=1
    for mode in ['add','set_state']:
        rt['effects']=[dict(actions=['repair'],**{mode:dict(points=5)})]
        w=compile_world(d)
        s=w.session(1,seats={n:HumanSeat() for n in d['actors']})
        for requests in [dict(a='left',b='right'),dict(hub='start'),dict(hub='repair')]:
            actions={w.observe(s,n).info.actor:[a] for n,a in requests.items()}
            if mode=='set_state' and 'repair' in requests.values():
                with pytest.raises(ValueError,match='conflicting process'):
                    list(s.events(actions=actions))
                assert w.observe(s,'hub').step==2
            else:
                list(s.events(actions=actions))
        if mode=='add':
            assert w.observe(s,'hub').info.visible['points']==3


def test_family_gates_bind_and_validate_all_owners():
    d=runpy.run_path('tests/cycle_budget_probe.py')['document']()
    pair=d['blueprint']['pairs']['poll']
    pair['condition']={'not':{'below':{'ready':1}}}
    w=compile_world(d)
    v=w.observe(w.session(7),'hub')
    assert set(PlanSpace.restore(v.space).extend([]))=={'idle','scan'}
    pair['condition']={'any':[dict(remaining=1),dict(below={'hidden':2})]}
    with pytest.raises(ValueError,match='hidden'):
        compile_world(d)


def test_wait_and_untrusted_resume():
    d=document()
    seats={a:HumanSeat() for a in d['actors']}
    w=compile_world(d)
    s=w.session(42,seats=seats)
    list(s.events(auto=True,max_steps=8))
    assert w.observe(s,'hub').step==0
    actions={w.observe(s,n).info.actor:[a] for n,a in [('a','left'),('b','right')]}
    list(s.events(auto=True,max_steps=8,actions=actions))
    assert w.observe(s,'hub').step==1
    list(s.events(actions={w.observe(s,'hub').info.actor:['start']}))
    cp=s.checkpoint(w.id,w.config_hash).model_dump()
    cp['state_hash']='a'*64
    with pytest.raises(ValueError,match='checksum'):
        w.restore(cp,seats=seats)
    w=compile_world(dict(d,rounds=1))
    s=w.session(42)
    list(s.events(auto=True))
    wire=w.export(s).to_dict()
    wire['initial']['timer']=99
    with pytest.raises(ValueError,match='initialization mismatch'):
        w.replay(wire)


def test_long_world_forbids_external_parser():
    d=document()
    d['runtime'].update(dialogue=True,parser='model')
    with pytest.raises(SandboxLimitError):
        compile_world(d)


def test_deep_gate():
    d=document()
    node={'remaining':1}
    for _ in range(16):
        node={'not':node}
    d['runtime']['availability']['start']['condition']=node
    with pytest.raises(ValueError,match='depth'):
        compile_world(d)
