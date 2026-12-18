"""Offline public SDK example. Only the request travels through the signal channel."""
import json
from megumi import HumanSeat, World, history_fingerprint


def document():
    loan = dict(request='ask1', accept='yes1', decline='no1', withdraw='cancel1',
                revoke='stop1', source='cash_b', target='cash_a', amount=3,
                wait=1, reply=3, term=4, pay={'pay1':1}, claim={'draw1':1})
    actors = {k:dict(actions=ids,budget={'energy':9}) for k,ids in
              [('a',['ask1','cancel1','draw1']),('b',['yes1','no1','stop1','pay1']),('c',['look'])]}
    return dict(rounds=7,actors=actors,
                actions=[dict(id=a,cost={'energy':1},signal=1 if a=='ask1' else None)
                         for seat in actors.values() for a in seat['actions']],
                edges=[dict(source='a',target=k,detection=1,disclosure=int(k=='b')) for k in 'bc'],
                runtime=dict(initial_state=dict(cash_a=0,cash_b=3),
                             visible_fields={'a':['cash_a'],'b':['cash_b']},
                             systems=dict(accounts={f'cash_{k}':dict(owner=k,asset='cash') for k in 'ab'},
                                          commitments={'loan1':loan})))


def add_request(doc,n,*,amount=2,priority=0):
    """Author-side expansion for one more instance on the same two accounts."""
    suffix = str(n)
    key = 'loan'+suffix
    rules = doc['runtime']['systems']['commitments']
    if key in rules:
        raise ValueError('duplicate request instance')
    cue = doc.get('signal_count',2)
    doc['signal_count'] = cue+1
    rules[key] = dict(request='ask'+suffix,accept='yes'+suffix,source='cash_b',
                      target='cash_a',amount=amount,reply=2,term=3,
                      pay={'pay'+suffix:1},priority=priority)
    for owner,verb in [('a','ask'),('b','yes'),('b','pay')]:
        aid = verb+suffix
        doc['actors'][owner]['actions'].append(aid)
        doc['actions'].append(dict(id=aid,cost={'energy':1},signal=cue if verb=='ask' else None))


def start(doc):
    w = World.from_yaml(json.dumps(doc))
    return w,w.session(21,streams={'policy':123},seats={k:HumanSeat() for k in doc['actors']})


async def step(s,a='idle',b='idle'):
    async for _ in s.stream(actions={0:[a] if isinstance(a,str) else a,
                                     1:[b] if isinstance(b,str) else b,2:['idle']}):
        pass


async def verify():
    w,s = start(document())
    await step(s,'ask1')
    assert ['yes1'] in w.observe(s,'b').plans
    assert w.observe(s,'c').info.observations[0][2]=='\u22a5'
    await step(s)
    assert w.observe(s,'a').info.commitments['loan1'].status=='waiting_elapsed'
    await step(s,b='yes1')
    assert ['yes1'] not in w.observe(s,'b').plans
    await step(s,b='pay1')
    seats = {k:HumanSeat() for k in 'abc'}
    s = w.restore(s.checkpoint(w.id,w.config_hash).model_dump(),seats=seats)
    await step(s,'draw1')
    await step(s,b='pay1')
    for k in 'ab':
        v = w.observe(s,k).info
        assert v.commitments['loan1'].status=='fulfilled'
        assert v.commitments['loan1'].remaining==0
        assert v.commitment_receipts[-1].amount==1
    assert w.observe(s,'c').info.commitments is None
    assert w.observe(s,'c').info.commitment_receipts is None
    await step(s)
    wire = w.export(s).to_dict()
    replay = w.replay(wire)
    assert replay[-1].world_state.state==dict(cash_a=3,cash_b=0)
    assert wire['version']==4 and history_fingerprint(replay)==wire['fingerprint']
    return wire['fingerprint']


if __name__=='__main__':
    import asyncio
    print(asyncio.run(verify()))
