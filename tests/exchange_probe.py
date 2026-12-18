"""Public SDK only. Supports native and Pyodide execution."""
import json
from megumi import ExternalSeat, HumanSeat, World, history_fingerprint


def document(previous=False, stock=1):
    trade = dict(consent={'a':'pay','b':'ship'}, receipts=True, completed='done',
                 legs=[dict(source='cash_a',target='cash_b',amount=3),
                       dict(source='goods_b',target='goods_a',amount=1)])
    if previous:
        trade['previous']={'b':trade['consent'].pop('b')}
    accounts = {f'{asset}_{name}':dict(owner=name,asset=asset)
                for asset in ('cash','goods') for name in ('a','b')}
    return dict(rounds=3,
                actors={name:dict(actions=[act],budget={'energy':3})
                        for name,act in zip('abc',('pay','ship','pay'))},
                actions=[dict(id=act,cost={'energy':1}) for act in ('pay','ship')],
                runtime=dict(initial_state=dict(cash_a=5,cash_b=0,goods_a=0,goods_b=stock,done=0),
                             visible_fields={'a':['cash_a','goods_a','done'],'b':['cash_b','goods_b']},
                             systems=dict(accounts=accounts,exchanges={'trade':trade})))


async def verify(previous=False,stock=1):
    w = World.from_yaml(json.dumps(document(previous,stock)))
    seats = {k:HumanSeat() for k in 'abc'}
    s = w.session(21,seats=seats,streams={'policy':123})
    for t in range(3):
        actions = {0:['pay'],1:['ship'],2:['idle']}
        if previous:
            if t==0:
                actions[0]=['idle']
            else:
                actions[1]=['idle']
        async for _ in s.stream(actions=actions):
            pass
        if previous and t==0:
            s = w.restore(s.checkpoint(w.id,w.config_hash).model_dump(),seats=seats)
        if t==int(previous):
            for k in 'ab':
                assert w.observe(s,k).info.exchange_receipts==[
                    dict(exchange='trade',step=t,settled=bool(stock))]
            assert w.observe(s,'c').info.exchange_receipts is None
            assert w.observe(s,'a').info.budget==[2.]
    wire = w.export(s).to_dict()
    restored = w.replay(wire)
    assert wire['version']==4 and history_fingerprint(restored)==wire['fingerprint']
    assert restored[-1].world_state.state==dict(cash_a=2 if stock else 5,cash_b=3 if stock else 0,
        goods_a=int(bool(stock)),goods_b=max(0,stock-1),done=int(bool(stock)))
    return wire['fingerprint']


async def reception():
    d = dict(rounds=1,actors={k:dict(budget=4) for k in 'abcd'},noise=[1,0,0],
             edges=[dict(source='a',target=k,detection=1,disclosure=int(k!='d')) for k in 'bcd'])
    for k,mode in zip('bcd', ['identity','faithful','faithful']):
        d['actors'][k]['reception']=mode
    w = World.from_yaml(json.dumps(d))
    s = w.session(1,seats={'a':HumanSeat()})
    async for _ in s.stream(actions={0:['send']}):
        pass
    assert w.replay(w.export(s))[0].observations=={(0,1):0,(0,2):1,(0,3):'\u22a5'}


async def host():
    w = World.from_yaml(json.dumps(document()))
    buyer = ExternalSeat(valuation_keys={'resale':dict(description='Expected price',minimum=0,maximum=80)})
    s = w.session(21,seats={'a':buyer,'b':HumanSeat(),'c':HumanSeat()},streams={'policy':123})
    for t in range(3):
        payload = dict(actions=['pay'])
        if not t:
            payload['valuations']={'resale':46.57}
        async for row in s.stream(actions={0:payload,1:['ship'],2:['idle']}):
            assert 'resale' not in str(row)
        log = s.valuation_history('a',authorized=True)
        assert log[-1]['after']=={'resale':46.57} and log[-1]['actual']==['pay']
        assert 'resale' not in w.observe(s,'b').model_dump_json()
    assert s.budget.requests==0
    wire = w.export(s)
    assert 'resale' not in str(wire)
    assert history_fingerprint(w.replay(wire))==await verify()


if __name__=='__main__':
    import asyncio
    asyncio.run(reception())
    asyncio.run(host())
    for prior,stock in ((False,2),(False,0),(True,1)):
        print(prior,stock,asyncio.run(verify(prior,stock)))
