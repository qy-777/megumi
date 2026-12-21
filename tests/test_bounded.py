import asyncio
import runpy

import pytest

from megumi.kernel.sandbox import bounded_work
from megumi.schemas.channels import SparseLayer
from megumi.worldkit import Problem, bindings_for, compile_world

probe = runpy.run_path('tests/bounded_probe.py')
source = probe['source']
document = probe['document']


@pytest.fixture(autouse=True)
def sandbox(monkeypatch):
    monkeypatch.setenv('MEGUMI_SANDBOX_MODE','1')


@pytest.mark.parametrize('limit',[63,64])
def test_static_boundary(limit):
    d = document(limit-1,sparse=False)
    static = d.copy()
    del static['bindingMode']
    if limit == 64:
        with pytest.raises(Problem,match='actions plus idle exceed'):
            compile_world(static)
    else:
        assert len(compile_world(static)[2]['r1'])==63
    w,n,m,s = compile_world(d)
    assert len(m[n[0]])==limit
    assert len(w.bindings.meta['domains'][0].groups)<limit
    assert len({id(layer) for layers in w.bindings.meta['compiler'].matrices.values()
                for layer in layers})==1


def test_sparse_shared():
    w,n,m,s = compile_world(document(90))
    c = w.bindings.meta['compiler']
    assert c.matrices[0,1] is c.matrices[0,2]
    assert isinstance(c.matrices[0,1].out,SparseLayer)
    work = bounded_work(w.rules,w.rules.action_pool(),4)
    assert work['matrix_cells']==3*6+4*2*3
    assert work['deliveries']==24


def test_old_dense_physics():
    async def play(bounded):
        d=source['invitation']()
        d['channels'][0].update(disclosure=75,shifts=[
            {'from':10,'to':11,'out':20,'base':34,'in':50}])
        if bounded:
            d['bindingMode']='bounded'
        a,step,v,r,replay=source['play'](d)
        views=[]
        for _ in range(4):
            views.append([v(i).model_dump() for i in range(3)])
            await step((0,'task',0))
        fingerprint,history=replay()
        return views,fingerprint,[h.channel_trace for h in history]
    assert asyncio.run(play(True))==asyncio.run(play(False))


def test_bounded_probe():
    assert asyncio.run(probe['verify_grant']())=="69e1e8543eadee08441fc26da029f604"
    assert asyncio.run(probe['verify']())=="fd8d7c5eee6989de9137fa448e9f2ef7 191d15060eb771f8bd29fc0ed73ac05a"


@pytest.mark.parametrize('layer',['out','base','in'])
def test_sparse_draws_and_dense_fallback(layer):
    joint=runpy.run_path('tests/joint_probe.py')
    index=('out','base','in').index(layer)
    d=joint['example'](0)
    d['noise']=[1,1,1]
    d['runtime']['bounded']=True
    for e in d['edges']:
        e['shifts']=[[index,0,1,50],[index,1,0,50]]

    def samples():
        return [{r['target']:r['trace'][index+1] for r in joint['run'](d,i)[2]
                 if r['source']=='a'} for i in range(10)]

    independent=samples()
    assert any(r['c']!=r['d'] for r in independent)
    d['runtime']['joint']['draws']=[
        dict(source='a',target=n,layer=layer,group='pair') for n in 'cd']
    shared=samples()
    assert all(r['c']==r['d'] for r in shared)
    assert [r['e'] for r in shared]==[r['e'] for r in independent]
    for e in d['edges']:
        del e['shifts']
    d['noise'][index]=.5
    assert samples()==shared


def test_quantity_domain_and_prefix():
    d=source['base']()
    d.update(bindingMode='bounded',slots=2,channels=[],actions=[
        dict(source['task'](10,'quantity'),targets=[],sizes=[1,2,5],near=True)])
    w,n,m,s=compile_world(d)
    _,_,view,_,_=source['play'](d)
    current=view(0)
    rows=list(bindings_for(d,n,m,current,action=10))
    assert [(x['peer'],x['quantity']) for x in rows]==[
        ('r2',1),('r2',2),('r3',1),('r3',2)]
    assert {r['peer'] for r in bindings_for(d,n,m,current,prefix=[rows[1]['id']])}=={'r3'}
    with pytest.raises(ValueError):
        list(bindings_for(d,n,m,current,prefix=['forged']))


def test_direct_query_without_full_menu(monkeypatch):
    from megumi.worldkit import query_bindings
    from megumi import HumanSeat
    from megumi.runtime.domains import Domains
    d=source['base']()
    d.update(bindingMode='bounded',slots=2,actions=[
        dict(source['task'](10,'quantity'),targets=[],sizes=[1,2,5],near=True)])
    w,n,m,s=compile_world(d)
    game=w.session(17,seats={k:HumanSeat() for k in n})
    def query(**kwargs):
        return query_bindings(w,game,'r1',kind='task',action=10,**kwargs)
    expected=[r['id'] for r in bindings_for(d,n,m,w.observe(game,'r1'),action=10)]
    monkeypatch.setattr(Domains,'candidates',lambda *_:pytest.fail('built full domain'))
    assert list(query())==expected
    assert query(peer='r2',quantity=2)==(expected[1],)
    assert query(peer='r2',quantity=5)==()
    assert query(peer='r2',prefix=[expected[1]])==()
    assert query(peer='r3',prefix=[expected[1]])==tuple(expected[2:])
