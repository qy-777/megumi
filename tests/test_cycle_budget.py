"""Cycle capacity is a resource, distinct from the per-step cap and state."""
import asyncio
from copy import deepcopy
import json
import runpy

import httpx
import pytest

from megumi import World, HumanSeat, LLMSeat, PlanSpace, history_fingerprint

probe = runpy.run_path('tests/cycle_budget_probe.py')


def basic():
    return dict(rounds=2,actors={'device':dict(budget={'power':2},actions=['work'])},
                actions=[dict(id='work',cost={'power':1})],
                runtime=dict(phases=[dict(id=p,active=['device']) for p in ('sense','act')]))


def load(d):
    w=World.from_yaml(json.dumps(d))
    return w,w.session(8,seats={k:HumanSeat() for k in d['actors']})


def play(s,*plans):
    return list(s.events({i:[row] if isinstance(row,str) else row for i,row in enumerate(plans)}))


def test_browser_case():
    assert asyncio.run(probe['verify']())=='0bf19e6309ba246650ce41869a59e958'


@pytest.mark.parametrize('compact',[False,True])
@pytest.mark.parametrize('key,expected,terminal',[
    (None,[2,1,0,0],0), ('renewable',[2,2,2,2],2), ('cycle_renewable',[2,1,2,1],0)])
def test_three_clocks_and_rc11_hash(compact,key,expected,terminal):
    d=basic()
    d['runtime']['compact_plans']=compact
    if key:
        d['runtime'][key]=['power']
    w,s=load(d)
    if key!='cycle_renewable':
        if not compact:
            assert w.config_hash==('a4be0e328105742b3ebb20ea90ac0589' if key else
                                   'f11d0673a3f1a04ecb6f3e6be6e31193')
        d['runtime']['cycle_renewable']=[]
        assert load(d)[0].config_hash==w.config_hash
    for t,n in enumerate(expected):
        v=w.observe(s,'device')
        assert v.info.budget==[n] and v.info.logical_round==t//2
        menu=PlanSpace.restore(v.space) if compact else v.plans
        assert (['work','work'] in menu)==(n==2)
        assert ('work' in v.legal)==bool(n)
        play(s,'work' if n else 'idle')
    assert w.observe(s,'device').info.budget==[terminal]
    wire=w.export(s).to_dict()
    assert history_fingerprint(w.replay(wire))==wire['fingerprint']


def test_cannot_borrow_at_close_or_carry_a_surplus():
    d=basic()
    d['runtime']['cycle_renewable']=['power']
    w,s=load(d)
    play(s,'work')
    with pytest.raises(ValueError,match='illegal'):
        play(s,['work','work'])
    assert w.observe(s,'device').step==1
    play(s,'idle')
    assert w.observe(s,'device').info.budget==[2]
    play(s,'idle')
    play(s,'work')
    assert w.observe(s,'device').info.budget==[1]
    wire=w.export(s).to_dict()
    assert w.replay(wire)[1].costs[0].values==(0.,)
    for t,n in enumerate([2,1,2,2]):
        fork=w.resume(wire,t,seats={'device':HumanSeat()})
        assert w.observe(fork,'device').info.budget==[n]
    forged=deepcopy(wire)
    forged['actions'][1][2]=['work','work']
    with pytest.raises(ValueError):
        w.replay(forged)
    d['runtime'].pop('cycle_renewable')
    with pytest.raises(ValueError):
        load(d)[0].replay(wire)


def test_decimal_multiple_axes_and_inactive_seats():
    d=basic()
    d['actors']['device']['budget']=dict(power=0.3,credit=3,stock=6)
    d['actors']['standby']=dict(budget=dict(power=0.1,credit=1,stock=6),actions=['work'])
    d['actions'][0]['cost']=dict(power=0.1,credit=1,stock=1)
    d['runtime']['phases'][0]['active'].append('standby')
    d['runtime']['cycle_renewable']=['power','credit']
    w,s=load(d)
    d['runtime']['cycle_renewable'].reverse()
    assert w.config_hash==load(d)[0].config_hash
    play(s,['work','work'],'work')
    assert probe['balance'](w.observe(s,'device'))==dict(power=0.1,credit=1,stock=4)
    assert not w.observe(s,'standby').active
    play(s,'work')
    assert probe['balance'](w.observe(s,'device'))==dict(power=0.3,credit=3,stock=3)
    assert probe['balance'](w.observe(s,'standby'))==dict(power=0.1,credit=1,stock=5)
    play(s,['work']*3,'idle')
    play(s,'idle')
    assert w.observe(s,'device').info.budget==[0,0,0]
    rec=w.replay(w.export(s))[1]
    assert rec.costs[0].values==(1.,0.1,1.)


def test_missing_axis_gets_no_credit_and_single_phase_keeps_terminal_remainder():
    d=basic()
    d['actors']['observer']=dict(budget=dict(stock=5),actions=['work'])
    d['runtime']=dict(cycle_renewable=['power'])
    w,s=load(d)
    for _ in range(2):
        assert 'work' not in w.observe(s,'observer').legal
        assert probe['balance'](w.observe(s,'device'))['power']==2
        play(s,'work','idle')
    assert probe['balance'](w.observe(s,'device'))['power']==1


def test_boundary_clamp_applies_after_new_allowance(tmp_path):
    d=basic()
    d['runtime']['cycle_renewable']=['power']
    folder=tmp_path/'limit'
    folder.mkdir()
    (folder/'world.yaml').write_text(json.dumps(d),encoding='utf8')
    engine=dict(interventions=[dict(op='clamp_budget',actor=0,amount=1,scope=dict(t_from=2,t_to=3))])
    (folder/'manifest.json').write_text(json.dumps(dict(engine=engine)),encoding='utf8')
    w=World.load(folder)
    s=w.session(8,seats={'device':HumanSeat()})
    play(s,['work','work'])
    play(s,'idle')
    assert w.observe(s,'device').info.budget==[1]
    play(s,'work')
    assert w.observe(s,'device').info.budget==[0]
    play(s,'idle')
    assert history_fingerprint(w.replay(w.export(s)))==w.export(s).to_dict()['fingerprint']


def test_contested_trade_spends_both_efforts_not_more_goods():
    names=['seller','a','b']
    costs={'effort':1}
    ids=['offer','takeA','takeB']
    d=dict(rounds=2,actors={name:dict(actions=[aid],budget=costs) for name,aid in zip(names,ids)},
           actions=[dict(id=aid,cost=costs) for aid in ids],
           runtime=dict(phases=[dict(id=k,active=names) for k in ('early','late')],
                        cycle_renewable=['effort'],initial_state=dict(unit=1,gotA=0,gotB=0,alarm=0),
                        visible_fields={'seller':['alarm'],'a':['gotA'],'b':['gotB']},
                        effects=[dict(actions=['offer'],delay=1,set_state={'alarm':1})],
                        systems=dict(accounts={k:dict(owner=n,asset='goods') for k,n in
                                               zip(['unit','gotA','gotB'],names)},
                                     exchanges={k:dict(previous={'seller':'offer'},consent={k:'take'+k.upper()},
                                             exclusive_group='lot',receipts=True,priority=int(k=='b'),
                                             legs=[dict(source='unit',target='got'+k.upper(),amount=1)])
                                                for k in ('a','b')})))
    w,s=load(d)
    play(s,'idle','takeA','takeB')
    assert w.observe(s,'a').plans==[['idle']]
    play(s,'offer','idle','idle')
    assert w.observe(s,'seller').info.visible=={'alarm':1}
    assert all(w.observe(s,k).info.budget==[1] for k in names)
    play(s,'idle','takeA','takeB')
    for k in ('a','b'):
        info=w.observe(s,k).info
        assert info.budget==[0] and info.visible=={'got'+k.upper():int(k=='b')}
        assert info.exchange_receipts==[dict(exchange=k,step=2,settled=k=='b')]
    play(s,'idle','idle','idle')
    assert w.replay(w.export(s))[-1].world_state.state==dict(unit=0,gotA=0,gotB=1,alarm=1)


def test_private_balance_never_enters_another_seats_menu_or_http_body():
    def run(cap):
        d=basic()
        d['actors']['other']=dict(budget={'power':cap},actions=['work'])
        d['runtime'].update(cycle_renewable=['power'],compact_plans=True)
        for phase in d['runtime']['phases']:
            phase['active'].append('other')
        requests=[]
        def reply(req):
            requests.append(req.content)
            answer=json.dumps(dict(actions=['work'],rationale='fixture'))
            return httpx.Response(200,json={'choices':[{'message':{'content':answer}}]})
        w=World.from_yaml(json.dumps(d))
        s=w.session(42,seats={'device':LLMSeat(httpx.MockTransport(reply)),'other':HumanSeat()})
        views=[]
        for _ in range(4):
            views.append(w.observe(s,'device').model_dump(mode='json'))
            list(s.events({1:['idle']},credentials={0:dict(base_url='https://mock.invalid/v1')}))
        assert len(requests)==4
        assert [v['info']['budget'][0] for v in views]==[2,1,2,1]
        return views,requests
    assert run(1)==run(3)


@pytest.mark.parametrize('keys,renew',[(['power','power'],[]),(['power'],['power']),(['typo'],[])])
def test_reject_clock_conflicts(keys,renew):
    d=basic()
    d['runtime'].update(cycle_renewable=keys,renewable=renew)
    with pytest.raises(ValueError,match='cycle_renewable'):
        load(d)
