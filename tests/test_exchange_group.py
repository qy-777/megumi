import asyncio
import json
import runpy
import pytest
from megumi import ExternalSeat, World

probe = runpy.run_path('tests/exchange_probe.py')


def market():
    d = probe['document'](True,4)
    rt = d['runtime']
    rt['initial_state'].update(cash_c=6,goods_c=0)
    rt['visible_fields']={'a':['cash_a','goods_a'],'c':['cash_c','goods_c']}
    sys = rt['systems']
    for asset in ('cash','goods'):
        sys['accounts'][asset+'_c']=dict(owner='c',asset=asset)
    sale=sys['exchanges'].pop('trade')
    sale.pop('completed')
    sale['exclusive_group']='offer'
    sys['exchanges']['sale_c']=dict(consent={'c':'pay'},previous={'b':'ship'},receipts=True,
        exclusive_group='offer',legs=[dict(source='cash_c',target='cash_b',amount=3),
                                    dict(source='goods_b',target='goods_c',amount=1)])
    sys['exchanges']['sale_a']=sale
    return d


def decision(a,b,c):
    return {i:dict(actions=[act]) for i,act in enumerate((a,b,c))}


def run(d):
    w=World.from_yaml(json.dumps(d))
    s=w.session(1,seats={k:ExternalSeat() for k in 'abc'},streams={'channel':3})
    list(s.events(decision('idle','ship','idle')))
    list(s.events(decision('pay','idle','pay')))
    views=[w.observe(s,k) for k in 'abc']
    list(s.events(decision('pay','idle','pay')))
    state=w.replay(w.export(s))[-1].world_state.state
    return state,views


@pytest.mark.parametrize('winner',['tie','priority','insufficient','bounds'])
def test_group(winner):
    d=market()
    rt=d['runtime']
    sys=rt['systems']
    if winner=='priority':
        sys['exchanges']['sale_c']['priority']=1
    if winner=='insufficient':
        rt['initial_state']['cash_a']=2
    if winner=='bounds':
        sys['fields']={'goods_a':{'maximum':0}}
    state,views=run(d)
    assert state['goods_b']==3 and state['cash_b']==3
    assert state['goods_a']==int(winner=='tie') and state['goods_c']==int(winner!='tie')
    assert views[0].info.exchange_receipts==[dict(exchange='sale_a',step=1,settled=winner=='tie')]
    assert views[2].info.exchange_receipts==[dict(exchange='sale_c',step=1,settled=winner!='tie')]
    assert len(views[1].info.exchange_receipts)==2
    sys['exchanges']=dict(reversed(sys['exchanges'].items()))
    assert run(d)==(state,views)


def test_loser_cannot_distinguish_competing_winner():
    d=market()
    v=run(d)[1][2]
    d['runtime']['initial_state']['goods_b']=0
    assert run(d)[1][2]==v


@pytest.mark.parametrize('case',['cross_time','other_group','unset'])
def test_reuse_requires_explicit_same_scope(case):
    d=market()
    sale=d['runtime']['systems']['exchanges']['sale_c']
    if case=='cross_time':
        sale['consent'].update(sale.pop('previous'))
    if case=='other_group':
        sale['exclusive_group']='unrelated'
    if case=='unset':
        del sale['exclusive_group']
    with pytest.raises(ValueError,match='same-group'):
        World.from_yaml(json.dumps(d))


def test_external_sandbox(monkeypatch):
    monkeypatch.setenv('MEGUMI_SANDBOX_MODE','1')
    asyncio.run(probe['host']())
    w=World.from_yaml(json.dumps(market()))
    seats={k:ExternalSeat(valuation_keys={'bid':dict(minimum=0,maximum=20)}) for k in 'abc'}
    s=w.session(9,seats=seats)
    ok={'actions':['pay'],'valuations':{'bid':9}}
    for invalid in [dict(ok,state={}),dict(ok,actor=1),dict(ok,actions=['ship']),dict(ok,actions=['pay']*4),
                    dict(ok,valuations={'bid':False}),dict(ok,valuations={'bid':21}),dict(ok,valuations={'other':4})]:
        with pytest.raises(ValueError):
            list(s.events({0:ok,2:invalid}))
        assert not s.pending and s.line.t==0 and not s.valuation_history('a',authorized=True)
    async def delegated():
        return [event async for event in s.stream({0:ok},delegated={0:0})]
    with pytest.raises(ValueError,match='external'):
        asyncio.run(delegated())
    for option in ['texts','beliefs','credentials']:
        with pytest.raises(ValueError):
            list(s.events({0:ok},**{option:{0:'bad' if option=='texts' else {}}}))
    assert list(s.events({0:ok}))[-1]['event']=='waiting'
    ok['valuations']['bid']=19
    assert not s.valuation_history('a',authorized=True)
    list(s.events({1:{'actions':['ship']},2:{'actions':['idle']}}))
    assert s.valuation_history('a',authorized=True)[0]['after']=={'bid':9}
    assert s.budget.requests==0
