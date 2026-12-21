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
