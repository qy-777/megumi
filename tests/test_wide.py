import asyncio
import json
import runpy

import pytest

from megumi import World
from megumi.kernel.guards import audit_bindings
from megumi.kernel.sandbox import SandboxLimitError
from megumi.runtime.world import local_value

probe = runpy.run_path('tests/wide_probe.py')
document = probe['document']


@pytest.fixture(autouse=True)
def sandbox(monkeypatch):
    monkeypatch.setenv('MEGUMI_SANDBOX_MODE','1')


def test_same_history_as_dense_rc7():
    assert asyncio.run(probe['verify']())=='4269d0dff8171193bc44b213551bf5ca'
    assert asyncio.run(probe['verify'](False))=='e0978f0edd7b706b488eebdcadeaef90'


def test_preflight_and_scoring(monkeypatch):
    d = document()
    d['edges'][0]['detection']=0.5
    w = World.from_yaml(json.dumps(d))
    b = w.bindings
    assert len(b.actions)==255 and len(b.pairs)==56
    c = b.meta['compiler']
    assert c.identity
    assert len({id(layer) for layers in c.matrices.values() for layer in layers})==1
    assert len(c.matrices[0,1].out)==39
    assert c.matrices[0,1].out[-1][-1]==1
    assert b.channel(37,(),{0:'task5'},None,0,1,'in',None)=={37:1.}
    report = audit_bindings(b)
    assert report['status']=='ok'
    # 28 addressed choices, three moves, one task, idle and empty.
    assert any('34 feasible bundles' in row['detail'] for row in report['checks'])
    assert local_value(b,0,['ask_p0_p1'])==6.5/7
    assert local_value(b,0,['task0'])==0
    # The ordinary dense implementation is an independent reference for the solver.
    from megumi.runtime.world import WorldCompiler
    monkeypatch.setattr(type(w.rules),'shared_identity',lambda *_:False)
    dense = WorldCompiler.compile(w.rules)
    assert not dense.identity
    reference = b.replace_meta(compiler=dense)
    for aid in b.meta['menu_ids'][0]:
        assert local_value(b,0,[aid])==local_value(reference,0,[aid])


def test_all_addresses_and_private_noninterference():
    play = runpy.run_path('tests/test_directed.py')['play']
    w = World.from_yaml(json.dumps(document()))
    for offset in range(1,8):
        s = play(w,[{i:[f'ask_p{i}_p{(i+offset)%8}'] for i in range(8)}])
        for i in range(8):
            view = w.observe(s,f'p{i}')
            assert {x for x in view.legal if x.startswith('accept_')}=={f'accept_p{i}_p{(i-offset)%8}'}
    w = World.from_yaml(json.dumps(document(False)))
    a = play(w,[{0:['ask_p0_p1']}])
    b = play(w,[{0:['ask_p0_p2']}])
    assert w.observe(a,'p7')==w.observe(b,'p7')
    assert not w.observe(a,'p7').info.observations


@pytest.mark.parametrize('case',['projection','noise','disclosure','expression','variable','modifier',
                                  'distortion','visibility','cubic','delivery','oversize','override'])
def test_reject_before_allocating(case,monkeypatch):
    d = document()
    if case=='projection':
        d['runtime']['observation']=['channel']
    if case=='noise':
        d['edges'][0]['noise']=[1,.9,1]
    if case=='disclosure':
        d['edges'][0]['disclosure']=.8
    if case=='expression':
        d['actors']['p1']['expression']=.9
    if case=='variable':
        d['actors']['p1']['variable_noise']=True
        d['controls']={'friction':.1}
    if case=='modifier':
        d['runtime']['channel_modifiers']=[dict(target='p1',layer='in',when={'total':0},fidelity_scale=.2)]
    if case=='distortion':
        d['actors']['p1']['distortion']=.05
    if case=='visibility':
        d['controls']=dict(visibility=.9)
    if case=='cubic':
        d['signal_count']=40
    if case=='oversize':
        d['signal_count']=120
    if case=='delivery':
        d['runtime']['compact_plans']=True
        for seat in d['actors'].values():
            seat['budget']['slot']=2
    from megumi.runtime.world import WorldCompiler
    monkeypatch.setattr(WorldCompiler,'compile',lambda *_:pytest.fail('allocated before preflight'))
    with pytest.raises(SandboxLimitError):
        World.from_yaml(json.dumps(d),overrides={'noise_in':.8} if case=='override' else None)


def test_cubic_boundary():
    d = document()
    d['signal_count']=39
    assert World.from_yaml(json.dumps(d)).bindings.meta['compiler'].identity
