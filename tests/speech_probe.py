"""Portable, network-free SDK example for action-bound wording."""
import json
from megumi import ExternalSeat, World, history_fingerprint


def document():
    flip = [[0,1],[1,0]]
    unit = [[1,0],[0,1]]
    return dict(rounds=2,actors={
        'a':dict(budget={'unit':4},emission='identity',actions=['work','tell_b','tell_c']),
        **{k:dict(budget={'unit':0},actions=[]) for k in 'bcdz'}},
        edges=[dict(source='a',target=k,detection=1) for k in 'bcdz'],
        actions=[dict(id='work',cost={'unit':1}),
                 dict(id='tell_b',signal=1,cost={'unit':1}),
                 dict(id='tell_c',signal=1,cost={'unit':1})],
        theory=dict(matrices=[flip,unit,unit]),
        runtime=dict(dialogue=True,speech_actions=['tell_b','tell_c'],compact_plans=True,
                     groups={'ab':['a','b'],'ac':['a','c']},
                     channels={'tell_b':['ab'],'tell_c':['ac']},
                     contact_traces={'tell_b':['d']},renewable=['unit']))


def decision():
    return dict(actions=['work','tell_b','tell_b','tell_c'],
                utterances=[dict(index=3,text='only-c'),dict(index=1,text='only-b')])


async def submit(s, payload):
    return [e async for e in s.stream(actions={0:payload})]


async def verify():
    w = World.from_yaml(json.dumps(document()))
    seats={'a':ExternalSeat()}
    s = w.session(99,seats=seats,streams={'channel':3})
    assert w.observe(s,'a').info.speech_actions==['tell_b','tell_c']
    assert not w.observe(s,'b').info.speech_actions
    signals = await submit(s,decision())
    b,c,d,z=[w.observe(s,k).info for k in 'bcdz']
    assert [e['text'] for e in b.messages]==['only-b',None]
    assert [e['text'] for e in c.messages]==['only-c']
    assert len(d.messages)==2 and all(e['symbol']=='⊥' and e['text'] is None for e in d.messages)
    assert not z.messages and not z.observations
    assert 'only-c' not in str(b) and 'only-b' not in str(c)
    cp = s.checkpoint(w.id,w.config_hash)
    restored = w.restore(json.loads(cp.model_dump_json()),seats=seats)
    for k in w.rules.actors:
        assert w.observe(s,k)==w.observe(restored,k)
    await submit(restored,dict(actions=['idle']))
    wire = w.export(restored).to_dict()
    assert wire['version']==4 and history_fingerprint(w.replay(wire))==wire['fingerprint']
    resume = w.resume(wire,1,seats=seats)
    assert all(e['text'] is None for e in w.observe(resume,'b').info.messages)
    for text in ('only-b','only-c'):
        assert text not in str([signals,wire,s.line.history,restored.report(w.id,w.config_hash)])
    quiet=w.session(99,seats=seats,streams={'channel':3})
    await submit(quiet,dict(actions=decision()['actions']))
    await submit(quiet,dict(actions=['idle']))
    assert w.export(quiet).to_dict()==wire
    return wire['fingerprint']


if __name__=='__main__':
    import asyncio
    print(asyncio.run(verify()))
