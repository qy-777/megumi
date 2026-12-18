import asyncio
from copy import deepcopy
import runpy

import httpx
import pytest
from megumi import PlanSpace, HumanSeat, LLMSeat, history_fingerprint

probe = runpy.run_path('tests/commitment_probe.py')
document,start,step = (probe[k] for k in ('document','start','step'))


def two():
    d = document()
    probe['add_request'](d,2,priority=2)
    return d


def test_checkpoint_public_probe():
    assert asyncio.run(probe['verify']())=='18919d76e1e273993537a8849f5a6c80'


def test_competing_requests_same_peer_late_answer_no_cross_credit():
    async def run():
        d = two()
        d['runtime']['initial_state']['cash_b'] = 1
        w,s = start(d)
        await step(s,['ask1','ask2'])
        p = w.observe(s,'b').plans
        assert ['yes1','yes2'] in p and ['yes1','no1'] not in p and ['yes1','yes1'] not in p
        await step(s,b=['yes1','yes2'])
        assert ['yes1'] not in w.observe(s,'b').plans
        await step(s,b=['pay1','pay2'])
        for k in 'ab':
            info = w.observe(s,k).info
            assert [(x.id,x.amount) for x in info.commitment_receipts]==[('loan2',1),('loan1',0)]
            assert info.commitments['loan1'].remaining==3
            assert info.commitments['loan2'].remaining==1
        assert w.observe(s,'b').info.budget==[5.]
        assert s.line.world_state.state=={'cash_a':1,'cash_b':0}
        await step(s,b='stop1')
        assert ['pay1'] not in w.observe(s,'b').plans
        assert ['draw1'] not in w.observe(s,'a').plans
        await step(s)
        await step(s)
        assert w.observe(s,'a').info.commitments['loan2'].status=='expired'
        await step(s)
        wire = w.export(s).to_dict()
        assert history_fingerprint(w.replay(wire))==wire['fingerprint']
        fork = w.resume(wire,2,seats={k:HumanSeat() for k in 'abc'})
        await step(fork,b='pay1')
        assert w.observe(fork,'a').info.commitments['loan1'].paid==1
        assert w.observe(fork,'a').info.commitments['loan2'].paid==0
        forged = deepcopy(wire)
        forged['actions'][0][2]=['draw1']
        with pytest.raises(ValueError):
            w.replay(forged)
    asyncio.run(run())


@pytest.mark.parametrize('a,b,status',[('cancel1','yes1','withdrawn'),('idle','no1','declined')])
def test_close_request_before_authorization(a,b,status):
    async def run():
        w,s = start(document())
        await step(s,'ask1')
        await step(s,a,b)
        assert w.observe(s,'a').info.commitments['loan1'].status==status
        assert w.observe(s,'b').plans==[['idle']]
        assert w.observe(s,'a').plans==[['idle']]
        assert not w.observe(s,'c').info.commitments
    asyncio.run(run())


def test_concurrent_pay_claim_revocation_and_expiry():
    async def run():
        w,s = start(document())
        await step(s,'ask1')
        await step(s,b='yes1')
        await step(s,'draw1','pay1')
        assert s.line.world_state.state['cash_a']==1
        await step(s,'draw1','stop1')
        assert s.line.world_state.state['cash_a']==1
        v = w.observe(s,'a').info
        assert v.commitments['loan1'].status=='revoked'
        assert v.commitments['loan1'].remaining==2
        assert len(v.commitment_receipts)==1
        assert v.budget==[6.]
        d = two()
        w,s = start(d)
        await step(s,'ask1')
        await step(s)
        await step(s)
        await step(s,'ask2')
        assert ['yes1'] not in w.observe(s,'b').plans
        assert ['yes2'] in w.observe(s,'b').plans
        await step(s,b='yes2')
        assert w.observe(s,'a').info.commitments['loan1'].status=='expired'
        assert ['ask1'] not in w.observe(s,'a').plans
    asyncio.run(run())


@pytest.mark.parametrize('erased',['detection','disclosure'])
def test_no_omniscient_grant(erased):
    async def run():
        d = document()
        d['edges'][0][erased] = 0
        w,s = start(d)
        await step(s,'ask1')
        assert w.observe(s,'b').info.commitments is None
        assert w.observe(s,'b').plans==[['idle']]
        if erased=='detection':
            _,base = start(d)
            await step(base)
            assert w.observe(base,'b')==w.observe(s,'b')
        await step(s,'cancel1')
        assert w.observe(s,'b').info.commitments is None
        assert w.observe(s,'c').info.commitments is None
    asyncio.run(run())


def test_no_funding_new_debit_with_same_step_credit():
    async def run():
        d = document()
        rt = d['runtime']
        rt['initial_state']['cash_b']=0
        rt['initial_state']['cash_c']=1
        rt['systems']['accounts']['cash_c']=dict(owner='c',asset='cash')
        rt['systems']['exchanges']={'gift':dict(consent={'c':'look'},
            legs=[dict(source='cash_c',target='cash_b',amount=1)])}
        w,s = start(d)
        await step(s,'ask1')
        await step(s,b='yes1')
        async for _ in s.stream(actions={0:['idle'],1:['pay1'],2:['look']}):
            pass
        assert s.line.world_state.state==dict(cash_a=0,cash_b=1,cash_c=0)
        assert w.observe(s,'a').info.commitment_receipts[-1].amount==0
        await step(s,b='pay1')
        assert s.line.world_state.state==dict(cash_a=1,cash_b=0,cash_c=0)
    asyncio.run(run())


@pytest.mark.parametrize('change',[
    lambda d:d['actors']['c']['actions'].append('yes1'),
    lambda d:d['runtime']['systems']['commitments']['loan1'].update(source='cash_a'),
    lambda d:d['runtime']['systems']['commitments']['loan1'].update(accept='pay1'),
    lambda d:d['runtime']['systems']['commitments']['loan1'].update(wait=4),
    lambda d:d['runtime']['systems']['commitments']['loan1'].update(amount=True),
    lambda d:d['runtime']['systems']['commitments']['loan1'].update(claim={'draw1':4}),
    lambda d:d['runtime'].update(dialogue=True,speech_actions=['ask1']),
    lambda d:d['runtime'].update(memory_window=1),
    lambda d:d['actions'][1].update(signal=1),
    lambda d:d.update(noise=[1,0,0]),
    lambda d:d['runtime']['systems'].update(exchanges={'x':dict(consent={'b':'pay1'},
        legs=[dict(source='cash_b',target='cash_a',amount=1)])}),
])
def test_reject_ambiguous_or_unsafe_grants(change):
    d=document()
    change(d)
    with pytest.raises(ValueError):
        start(d)


def test_execution_noise_cannot_make_a_fallback_open_a_request():
    d = document()
    d['runtime']['execution_noise']=1
    w,_ = start(d)
    s = w.session(89,seats={'a':LLMSeat(httpx.MockTransport(lambda req:httpx.Response(401))),
                            'b':HumanSeat(),'c':HumanSeat()})
    with pytest.raises(ValueError,match='fallback cannot authorize'):
        list(s.events({1:['idle'],2:['idle']},credentials={0:{'model':'mock'}}))
    assert not s.line.history


@pytest.mark.parametrize('stock,paid',[(3,2),(1,0)])
def test_pay_precedes_claim_even_when_unfunded(stock,paid):
    async def run():
        d = document()
        d['runtime']['systems']['commitments']['loan1']['pay']['pay1']=2
        d['runtime']['initial_state']['cash_b']=stock
        w,s = start(d)
        await step(s,'ask1')
        await step(s,b='yes1')
        await step(s,'draw1','pay1')
        assert s.line.world_state.state['cash_a']==paid
        for actor in 'ab':
            view = w.observe(s,actor).info
            assert len(view.commitment_receipts)==1
            assert view.commitment_receipts[0].amount==paid
            assert view.commitments['loan1'].remaining==3-paid
        if paid:
            assert ['pay1'] not in w.observe(s,'b').plans
        await step(s,'draw1')
        assert s.line.world_state.state['cash_a']==paid+1
    asyncio.run(run())


def test_compact_templates_and_separate_noisy_edge():
    async def run():
        d = two()
        d['runtime']['compact_plans']=True
        d['noise']=[1,0,1]
        d['edges'][0]['noise']=[1,1,1]
        d['edges'][1]['disclosure']=1
        w,s=start(d)
        plan = PlanSpace.restore(w.observe(s,'a').space)
        assert ('ask1','ask2') in plan and ('ask1','ask1') not in plan
        await step(s,['ask1','ask2'])
        assert set(w.observe(s,'b').info.commitments)=={'loan1','loan2'}
        stranger = w.observe(s,'c').info
        assert not stranger.commitments and len(stranger.observations)==2
        assert all(row[2]!=x for row,x in zip(stranger.observations,(1,2)))
        menu = PlanSpace.restore(w.observe(s,'b').space)
        assert ('yes1','yes2') in menu and ('yes1','no1') not in menu
    asyncio.run(run())


def test_reused_draw_after_expiry_is_never_legal_on_resume():
    async def run():
        d=document()
        d['runtime']['systems']['commitments']['loan1']['term']=1
        w,s=start(d)
        await step(s,'ask1')
        await step(s,b='yes1')
        await step(s,'draw1')
        for _ in range(4):
            await step(s)
        wire=w.export(s).to_dict()
        fork=w.resume(wire,3,seats={k:HumanSeat() for k in 'abc'})
        for k in 'ab':
            info=w.observe(fork,k).info
            assert info.commitments['loan1'].status=='expired'
            assert info.commitments['loan1'].remaining==2
            assert len(info.commitment_receipts)==1
        assert not w.observe(fork,'c').info.commitment_receipts
        assert w.observe(fork,'a').plans==[['idle']]
        with pytest.raises(ValueError):
            await step(fork,'draw1')
        assert fork.line.t==3 and fork.line.world_state.state['cash_a']==1
        assert history_fingerprint(w.replay(wire))==wire['fingerprint']
    asyncio.run(run())


def test_zero_symbol_is_content_and_hidden_balance_does_not_change_menu():
    async def run(stock):
        d=document()
        d['actions'][0]['signal']=0
        d['runtime']['initial_state']['cash_b']=stock
        w,s=start(d)
        await step(s,'ask1')
        assert ['yes1'] in w.observe(s,'b').plans
        await step(s,b='yes1')
        before=w.observe(s,'a')
        assert ['draw1'] in before.plans
        await step(s,'draw1')
        return before,w.observe(s,'c'),w.observe(s,'a').info.commitment_receipts[-1].amount
    full,observer,one=asyncio.run(run(1))
    empty,other,zero=asyncio.run(run(0))
    assert full==empty and observer==other and (one,zero)==(1,0)
