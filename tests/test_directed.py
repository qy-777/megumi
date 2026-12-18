import asyncio
import json
import runpy

import pytest

from megumi import HumanSeat, PlanSpace, World
from megumi.kernel.sandbox import SandboxLimitError

probe = runpy.run_path('tests/pair_probe.py')
document = probe['document']


@pytest.fixture(autouse=True)
def sandbox(monkeypatch):
    monkeypatch.setenv('MEGUMI_SANDBOX_MODE','1')


def load(d, **kw):
    return World.from_yaml(json.dumps(d,separators=(',',':')), **kw)


@pytest.mark.parametrize('n,public,fp', [
    (3,False,'dddd0c1c109f71e584780ca97102ae75'),
    (6,False,'86188956a8e68da5de6d4655f677e2ef'),
    (7,False,'02bf4177b13feff2645abe5742851830'),
    (8,False,'53899b97169c6bf0b3e2c8387861fc80'),
    (8,True,'8c9cb5e97afbb99fe6b6f795e03ea722')])
def test_equal_wire(n,public,fp):
    wire = asyncio.run(probe['verify'](n,public))
    assert wire['fingerprint']==fp
    assert wire==asyncio.run(probe['verify'](n,public,True))
    wire['actions'][0][2] = ['ask_p0_p2']
    with pytest.raises(ValueError):
        load(document(n,public)).replay(wire)


def test_indices_and_channels():
    d = document(8,True)
    w = load(d)
    b = w.bindings
    assert len(b.actions)==251 and len(b.value.signals)==224
    assert sum(map(len,b.meta['menu_ids'].values()))==258
    assert len({id(v) for v in b.meta['compiler'].matrices.values()})==1
    assert len({id(v) for v in b.cost.table.values()})==3
    d['edges'][0]['disclosure']=0.1
    d['edges'][1]['noise']=[1,1,1]
    d['actors']['p1']['contact_only']=True
    matrices = load(d).bindings.meta['compiler'].matrices
    assert matrices[0,1].decode[0][-1]==1 and matrices[0,2].decode[0][-1]==0
    assert matrices[0,2] is not matrices[0,3]


def play(w, actions):
    s = w.session(9, seats={k:HumanSeat() for k in w.rules.actors})
    async def run():
        for row in actions:
            submitted = {i:row.get(i,['idle']) for i in range(len(w.rules.actors))}
            async for event in s.stream(actions=submitted):
                assert event['event']!='waiting'
    asyncio.run(run())
    return s


def test_projected_evidence_only():
    d = document(4)
    w = load(d)
    a = play(w,[{0:['ask_p0_p1']}])
    b = play(w,[{0:['ask_p0_p2']}])
    assert w.observe(a,'p3')==w.observe(b,'p3')
    assert w.observe(a,'p3').info.observations==[]
    assert w.observe(a,'p0').info.requests[0]['status']=='waiting'
    d['actors']['p1']['contact_only']=True
    w = load(d)
    a = play(w,[{0:['ask_p0_p1']}])
    view = w.observe(a,'p1')
    assert str(view.info.observations[0][-1])=='⊥' and 'accept_p1_p0' not in view.legal
    d = document(4,True)
    w = load(d)
    a = play(w,[{0:['ask_p0_p1']}])
    third = w.observe(a,'p2')
    assert third.info.observations[0][-1]==1 and 'accept_p2_p0' not in third.legal
    assert 'accept_p1_p0' in w.observe(a,'p1').legal
    a = play(w,[{0:['ask_p0_p1']},{1:['decline_p1_p0']}])
    assert w.observe(a,'p0').info.requests[0]['status']=='answered'
    assert 'finish_p0_p1' not in w.observe(a,'p0').legal


def test_deadline_state_and_effects():
    d = document(3)
    d['blueprint']['pairs']['ask'].update(
        remaining=8, below={'done_{owner}':1}, at_least={'done_{owner}':0},
        set_state={'done_{target}':1})
    w = load(d)
    s = play(w,[{0:['ask_p0_p1']}])
    assert w.observe(s,'p1').info.visible['done_p1']==1
    assert 'ask_p2_p1' not in w.observe(s,'p2').legal
    d['blueprint']['pairs']['ask']['below']={'done_{target}':1}
    with pytest.raises(ValueError,match='hidden'):
        load(d)


@pytest.mark.parametrize('case',['family','ordinary','target','wrong','owner','reverse','noise','hidden','override'])
def test_ambiguity(case):
    d = document(4,True)
    f = d['blueprint']['pairs']
    if case=='family':
        f['accept']['signal']['p2']=0
    if case=='ordinary':
        d['actions'][0]['signal']=0
    if case=='target':
        f['ask']['signal']['p1']=0
    if case=='wrong':
        f['accept']['received']='decline'
    if case=='owner':
        d['actors']['p2']['actions'].append('accept_p1_p0')
    if case=='reverse':
        f['finish']['received']='unknown'
    if case=='noise':
        d['edges'][0]['noise']=[1,.9,1]
    if case=='hidden':
        d['actors']['p0']['distortion']=.2
    with pytest.raises(ValueError,match='pair|answer|substitution'):
        load(d,overrides={'noise_base':.9} if case=='override' else None)


@pytest.mark.parametrize('case',['cells','edges','axis','explicit','fanout','expansion','turns','seat','projection','idle'])
def test_limits(case):
    d = document(8, True)
    if case=='projection':
        d['runtime']['observation']=['channel']
    if case=='idle':
        # Even an actor with no work can emit idle over every outgoing edge.
        d['runtime']['phases'].extend(dict(id=f't{i}',active=list(d['actors'])) for i in range(8,11))
        for k in ('p6','p7'):
            for f in d['blueprint']['pairs'].values():
                f['owners'].remove(k)
                f['targets'].remove(k)
                del f['signal'][k]
            d['actors'][k]['actions']=[]
    if case=='cells':
        for i,e in enumerate(d['edges']):
            e['disclosure']=(i+1)/60
    if case=='edges':
        d = document(9)
    if case=='axis':
        d['actors']['p1']['budget'].update({f'x{i}':1 for i in range(8)})
    if case in ('explicit','fanout'):
        for seat in d['actors'].values():
            seat['budget']['slot']=2
        d['runtime']['compact_plans']=case=='fanout'
    if case=='turns':
        d['rounds']=2
    if case=='expansion':
        d=document(15)
    if case=='seat':
        for i in range(40):
            d['actions'].append(dict(id=f'opt{i}',cost={'slot':1}))
            d['actors']['p1']['actions'].append(f'opt{i}')
    expected = ValueError if case=='expansion' else SandboxLimitError
    with pytest.raises(expected, match='exceed'):
        load(d)


def test_compact_pair_selection():
    d = document(6)
    for seat in d['actors'].values():
        seat['budget']['slot']=2
    d['runtime']['compact_plans']=True
    d['blueprint']['pairs']['ask'].update(mutex=True,max_per_step=1)
    w=load(d)
    view=w.observe(w.session(1),'p0')
    space=PlanSpace.restore(view.space)
    assert space.canonical(['ask_p0_p1','ask_p0_p2']) is None
    assert space.canonical(['ask_p0_p1']*2) is None
    assert space.canonical(['task0','ask_p0_p1'])==('task0','ask_p0_p1')
    assert not space.extend(['task0','ask_p0_p1'])
    s=play(w,[{0:['task0','ask_p0_p1'],1:['task1']}])
    assert 'accept_p1_p0' in w.observe(s,'p1').legal
    restored = w.restore(s.checkpoint(w.id,w.config_hash).model_dump())
    assert w.observe(restored,'p1')==w.observe(s,'p1')
    list(restored.events(auto=True))
    assert w.replay(w.export(restored))[-1].world_state.state['milestone']==1


def test_public_plan_space():
    space=probe['many']()
    with pytest.raises(ValueError,match='too large'):
        list(space)
    for update in (dict(order=['a0']),dict(budget=['NaN']),dict(mutex=[['unknown']]),
                   dict(limits={'a0':False}),dict(idle=['a1'])):
        with pytest.raises(ValueError):
            PlanSpace.restore(dict(space.describe(),**update))
