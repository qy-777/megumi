"""Portable 38-symbol regression. Run next to pair_probe.py."""
from pathlib import Path
import json
import runpy
from time import perf_counter

from megumi import HumanSeat, World, history_fingerprint


def document(public=True):
    source = runpy.run_path(str(Path(__file__).with_name('pair_probe.py')))
    d = source['document'](8, public)
    d['actions'] = [a for a in d['actions'] if not a['id'].startswith('task')]
    for i in range(6):
        name = f'task{i}'
        if i>=2:
            d['actors'][f'p{i}']['actions'].append(name)
        d['actions'].append(dict(id=name,signal=32+i,cost=dict(slot=1, energy=1)))
    d['signal_count'] = 38
    return d


async def verify(public=True):
    raw = json.dumps(document(public),separators=(',',':'))
    before = perf_counter()
    w = World.from_yaml(raw)
    start = perf_counter()
    s = w.session(37,episode=3,streams={'channel':11},seats={a:HumanSeat() for a in w.rules.actors})
    for step in range(8):
        picks = {}
        for i in range(8):
            view = w.observe(s,f'p{i}')
            prev, nxt = (i-1)%8, (i+1)%8
            options = set(view.legal)
            if step==0:
                assert {a for a in options if a.startswith('ask_')}=={
                    f'ask_p{i}_p{j}' for j in range(8) if i!=j}
            if step==1:
                assert {a for a in options if a.startswith(('accept_','decline_'))}=={
                    f'{kind}_p{i}_p{prev}' for kind in ('accept','decline')}
                assert len(view.info.observations)==(7 if public else 1)
            if step==2:
                assert {a for a in options if a.startswith('finish_')}=={f'finish_p{i}_p{nxt}'}
            if step==4:
                assert {y for _,_,y in view.info.observations if y>=32}=={
                    32+j for j in range(6) if i!=j}
            choice = [f'ask_p{i}_p{nxt}',f'accept_p{i}_p{prev}',f'finish_p{i}_p{nxt}',
                      f'task{i}' if i<6 else 'idle',f'move_p{i}_{i%3}','idle','idle','idle'][step]
            assert choice in options
            picks[i] = [choice]
        async for event in s.stream(actions=picks):
            assert event['event']!='waiting'
    stop = perf_counter()
    wire = w.export(s).to_dict()
    history = w.replay(wire)
    assert wire['version']==4 and history_fingerprint(history)==wire['fingerprint']
    assert history[-1].world_state.state['total']==8
    print('wide public' if public else 'wide private',len(raw),'compile/play/export+replay ms',
          *(round(1000*x,1) for x in (start-before,stop-start,perf_counter()-stop)),wire['fingerprint'])
    return wire['fingerprint']


if __name__=='__main__':
    import asyncio
    asyncio.run(verify())
    asyncio.run(verify(False))
