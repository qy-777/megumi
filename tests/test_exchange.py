from copy import deepcopy
import asyncio
import json
import runpy
import pytest

from megumi import World, HumanSeat

sample=runpy.run_path('tests/exchange_probe.py')
document=sample['document']


def play(d, steps, **session):
    w = World.from_yaml(json.dumps(d))
    s = w.session(8,seats={k:HumanSeat() for k in 'abc'},**session)
    for row in steps:
        list(s.events({i:row.get(i,['idle']) for i in range(3)}))
    return w,s


def test_portable():
    for prior,stock,fp in [(False,2,'58078136160f6f435d283d02372125a1'),
                           (False,0,'e1981dc0a0bf28006f51cf151cadd82b'),
                           (True,1,'f5b5ea3e0e533a1479c0283d83215df3')]:
        assert asyncio.run(sample['verify'](prior,stock))==fp


def test_consent_is_actor_scoped_and_not_predicted():
    d=document()
    w,s=play(d,[{2:['pay'],1:['ship']}])
    assert s.line.world_state.state==d['runtime']['initial_state']
    assert w.observe(s,'a').info.exchange_receipts is None
    assert w.observe(s,'c').info.exchange_receipts is None
    assert w.observe(s,'b').info.exchange_receipts==[dict(exchange='trade',step=0,settled=False)]
    # A real execution tremble removes authorization even when intent matches.
    d['runtime']['execution_noise']=1
    for actor in d['actors'].values():
        actor['budget']['energy']=1
    w,s=play(d,[{0:['idle'],1:['ship']}])
    assert s.line.history[0].actions[0]=='pay' and s.line.history[0].actions[1]=='idle'
    assert s.line.world_state.state==d['runtime']['initial_state']
    assert not w.observe(s,'a').info.exchange_receipts[0]['settled']


def test_expiry_once_and_takeover():
    d=document(True,3)
    rt=d['runtime']
    rt['initial_state']['cash_a']=12
    del rt['systems']['exchanges']['trade']['completed']
    for steps,remaining in [
            ([{1:['ship']},{},{0:['pay']}],12),
            ([{1:['ship']},{0:['pay']},{0:['pay']}],9),
            ([{0:['pay'],1:['ship']},{0:['pay']},{0:['pay']}],9)]:
        w,s=play(d,steps,streams={'policy':9})
        assert s.line.world_state.state['cash_a']==remaining
        assert w.replay(w.export(s))[-1].world_state.state==s.line.world_state.state
        resumed=w.resume(w.export(s),1,seats={k:HumanSeat() for k in 'abc'})
        list(resumed.events({0:['pay'],1:['idle'],2:['idle']}))
        assert resumed.line.world_state.state['cash_a']==9


@pytest.mark.parametrize('case',['owner','foreign','duplicate','previous','asset','effect','legacy',
                                'closed','unknown','negative','bool','nonfinite','idle','double'])
def test_invalid(case):
    d=document()
    rt=d['runtime']
    sys=rt['systems']
    rule=sys['exchanges']['trade']
    if case=='owner':
        del rule['consent']['b']
    if case=='foreign':
        rule['consent']['a']='ship'
    if case=='duplicate':
        sys['exchanges']['second']=dict(consent=dict(a='pay'),legs=rule['legs'][:1])
    if case=='previous':
        sys['exchanges']['later']=dict(consent=dict(c='pay'),previous=dict(a='pay'),legs=rule['legs'][:1])
    if case=='double':
        rule['previous']=dict(b='ship')
    if case=='asset':
        rule['legs'][0]['target']='goods_a'
    if case=='effect':
        rt['effects']=[dict(actions=['pay'],set_state=dict(cash_b=200))]
    if case=='legacy':
        sys['transfers']=[dict(action='pay',source='cash_a',target='cash_b',amount=1)]
    if case=='closed':
        rt['initial_state']['done']=1
    if case=='unknown':
        rule['legs'][0]['source']='energy'
    if case=='negative':
        rt['initial_state']['goods_a']=-1
    if case=='bool':
        rule['legs'][0]['amount']=True
    if case=='nonfinite':
        rule['legs'][0]['amount']=float('inf')
    if case=='idle':
        rule['consent']['b']='idle'
    with pytest.raises(ValueError):
        World.from_yaml(json.dumps(d))


def test_multiple_claims_aggregate_and_priority():
    d=document()
    rt=d['runtime']
    sys=rt['systems']
    trade=sys['exchanges']['trade']
    trade['legs'].append(dict(source='cash_a',target='cash_b',amount=3))
    _,s=play(d,[{0:['pay'],1:['ship']}])
    assert s.line.world_state.state==rt['initial_state']
    trade['legs'].pop()
    d['actions'].append(dict(id='gift',cost={'energy':1}))
    d['actors']['a']['actions'].append('gift')
    sys['accounts']['cash_c']=dict(owner='c',asset='cash')
    rt['initial_state']['cash_c']=0
    gift=dict(consent={'a':'gift'},priority=2,legs=[dict(source='cash_a',target='cash_c',amount=4)])
    sys['exchanges']['gift']=gift
    steps=[{0:['pay','gift'],1:['ship']}]
    for high in [True,False]:
        if not high:
            trade['priority']=3
        for reverse in [True,False]:
            if reverse:
                sys['exchanges']=dict(reversed(sys['exchanges'].items()))
            w,s=play(d,steps)
            state=s.line.world_state.state
            assert [state[k] for k in ['cash_a','cash_b','cash_c','goods_a','done']]==(
                [1,0,4,0,0] if high else [2,3,0,1,1])
            assert w.observe(s,'a').info.budget==[1.]
            assert w.observe(s,'c').info.exchange_receipts is None


def test_no_same_step_credit_or_duplicate_consent():
    d=document()
    rt=d['runtime']
    sys=rt['systems']
    d['actions'].append(dict(id='returncash',cost={'energy':1}))
    d['actors']['b']['actions'].append('returncash')
    sys['exchanges']['refund']=dict(consent={'b':'returncash'},priority=-1,
        legs=[dict(source='cash_b',target='cash_a',amount=3)])
    rt['initial_state']['cash_a']=12
    sys['exchanges']['trade'].pop('completed')
    rt['initial_state']['goods_b']=2
    w,s=play(d,[{0:['pay','pay'],1:['ship','returncash']}])
    assert s.line.world_state.state['cash_a']==9 and w.observe(s,'a').info.budget==[1.]
    list(s.events({0:['idle'],1:['returncash'],2:['idle']}))
    assert s.line.world_state.state['cash_a']==12


def test_failed_trial_does_not_lock_funds():
    d=document()
    rt=d['runtime']
    rt['systems']['fields']={'goods_a':dict(maximum=0)}
    _,s=play(d,[{0:['pay'],1:['ship']}])
    assert s.line.world_state.state==rt['initial_state']
    d=document()
    d['runtime']['initial_state']['cash_b']=.2
    d['runtime']['systems']['exchanges']['trade']['legs'][0]['amount']=.1
    _,s=play(d,[{0:['pay'],1:['ship']}])
    assert s.line.world_state.state['cash_b']==.3


def test_forged_opening_and_hidden_ledger():
    d=document()
    w,s=play(d,[{}, {}, {}])
    wire=w.export(s).to_dict()
    for key in ('cash_a','done'):
        bad=deepcopy(wire)
        bad['initial'][key]+=1
        with pytest.raises(ValueError,match='initialization'):
            w.replay(bad)
    steps=[{0:['pay'],1:['ship']}]
    w,s=play(d,steps)
    v,t=play(document(stock=0),steps)
    assert w.observe(s,'c')==v.observe(t,'c')
    assert w.observe(s,'a').info.exchange_receipts!=v.observe(t,'a').info.exchange_receipts


def test_reaction_uses_remaining_budget_and_visible_completion():
    d=document()
    d['actors']['a']['reactions']=[dict(budget_min={'energy':3},when={'done':0},choose={'pay':1})]
    d['actors']['b']['reactions']=[dict(choose={'ship':1})]
    w=World.from_yaml(json.dumps(d))
    s=w.session(3)
    list(s.events(auto=True))
    assert [r.actions[0] for r in s.line.history]==['pay','idle','idle']
    assert s.line.world_state.state['done']==1
    d['actors']['a']['reactions'][0]['budget_min']={'unknown':1}
    with pytest.raises(ValueError,match='budget'):
        World.from_yaml(json.dumps(d))
