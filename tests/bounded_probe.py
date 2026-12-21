"""Identical CPython and Pyodide vectors for bounded WorldKit domains."""
import runpy
from pathlib import Path

from megumi.worldkit import bindings_for, compile_world

source = runpy.run_path(str(Path(__file__).with_name('channels_probe.py')))


def document(count, *, sparse=True):
    d = source['base']()
    actions = [dict(source['task'](i,str(i)),targets=[],public=True)
               for i in range(count//2)]
    if count%2:
        actions.append(dict(source['task'](100,'last'),public=True))
    d.update(bindingMode='bounded', actions=actions)
    if sparse:
        d['channels'] = [dict(source=1,target=-1,shifts=[
            {'from':0,'to':1,'out':33,'base':51,'in':67}])]
    return d


async def verify():
    traces = []
    for count in (40,90):
        d = document(count)
        w,n,m,s = compile_world(d)
        assert len(s) == count
        a,step,v,r,replay = source['play'](d)
        choices = list(bindings_for(d,n,m,v(0),kind='task'))
        assert len(choices)==count
        assert choices[-1]['peer']=='r3'
        for i in range(4):
            await step((0,'task',0 if i<3 else count//2-1))
        traces.append(replay()[0])
    return ' '.join(traces)


async def verify_grant():
    from megumi import HumanSeat, history_fingerprint
    from megumi.worldkit import memory_for, query_bindings

    d = source['base']()
    d.update(bindingMode='bounded',actions=[
        dict(source['task'](7,'request'),owners=[1,3],kind='ask',directed=False,
             agreement=dict(cancelCost=1),price=1,reward=0,semantics=dict(topic='review'))])
    w,n,m,s = compile_world(d)
    game=w.session(17,seats={k:HumanSeat() for k in n})

    def query(i,kind,j):
        return query_bindings(w,game,n[i],kind=kind,action=7,peer=n[j])

    async def step(*picks):
        actions={i:['idle'] for i in range(3)}
        for i,kind,j in picks:
            actions[i]=list(query(i,kind,j))
            assert len(actions[i])==1
        async for _ in game.stream(actions=actions):
            pass

    def records():
        return memory_for(d,n,s,w.observe(game,n[1]).info)

    assert not query(1,'yes',0)
    await step((0,'ask',1),(2,'ask',1))
    assert [r['semantics']['topic'] for r in records()['events']]==['review','review']
    await step((1,'yes',0))
    assert records()['agreements']==[dict(action=7,peer='r1',active=True)]
    assert not query(1,'dissolve',2)
    await step((1,'dissolve',0),(0,'dissolve',1))
    assert not records()['agreements'][0]['active']
    assert not query(1,'dissolve',0)
    await step()
    wire=w.export(game).to_dict()
    assert history_fingerprint(w.replay(wire))==wire['fingerprint']
    return wire['fingerprint']
