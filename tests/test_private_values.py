import json
import runpy

import httpx
import pytest

from megumi import World, HumanSeat, LLMSeat, history_fingerprint

schema = {'resale':dict(description='Estimate sale price from delivered signals',minimum=0,maximum=80)}
trade = runpy.run_path('tests/exchange_probe.py')['document']


def response(**data):
    return httpx.Response(200,json={'choices':[{'message':{'content':json.dumps(data)}}]})


def valuation_world(hidden=8):
    return World.from_yaml(json.dumps(dict(rounds=3,actors=dict(a=dict(budget=5),b=dict(budget=5)),
        edges=[dict(source='b',target='a',detection=1,disclosure=0)],
        runtime=dict(visible_fields={'b':['hidden']}, initial_state={'hidden':hidden}))))


def test_private_memory_http_and_independent_evidence():
    def run(hidden,value):
        prompts=[]
        def reply(request):
            body=json.loads(request.content)
            assert str(request.url)=='https://example.invalid/v1/chat/completions'
            assert body['temperature']==.25 and request.headers['authorization']=='Bearer secret-test'
            payload=json.loads(body['messages'][-1]['content'])
            assert 'secret-test' not in str(payload)
            assert payload['valuation_items']==schema
            info=payload['private']
            assert 'hidden' not in info.get('visible',{})
            prompts.append(payload)
            if info['turn']==0:
                assert info['valuations']=={}
                return response(actions=['idle'],valuations=dict(resale=value))
            assert info['observations'][0][-1]=='⊥'
            if info['turn']==1:
                return response(actions=['send' if info['valuations']['resale']>40 else 'idle'])
            return response(actions=['idle'],valuations={'resale':15},rationale='private note')
        w=valuation_world(hidden)
        seat=LLMSeat(httpx.MockTransport(reply),valuation_keys=schema)
        s=w.session(88,seats=dict(a=seat,b=HumanSeat()),streams={'policy':2})
        credentials={0:dict(base_url='https://example.invalid/v1',temperature=.25,api_key='secret-test')}
        public=[]
        for _ in range(3):
            public.extend(s.events({1:['send']},credentials=credentials))
        assert len(prompts)==3
        with pytest.raises(PermissionError):
            s.valuation_history('a')
        log=s.valuation_history('a',authorized=True)
        assert log[1]==dict(step=1,before={'resale':value},updates={},after={'resale':value},
                            actual=['send' if value>40 else 'idle'])
        assert log[2]['before']==log[0]['after'] and log[2]['after']=={'resale':15}
        log[2]['after'].clear()
        assert s.valuation_history('a',authorized=True)[2]['after']=={'resale':15}
        assert s.valuation_history('b',authorized=True)==[]
        wire=w.export(s).to_dict()
        private_checkpoint=s.checkpoint(w.id,w.config_hash)
        data=str([public,w.observe(s,'b'),w.observe(s,'a'),s.line.history,private_checkpoint,
                  s.report(w.id,w.config_hash),wire])
        for key in ('resale','private note','secret-test'):
            assert key not in data
        assert w.restore(private_checkpoint,seats={'a':seat}).valuation_history('a',authorized=True)==[]
        assert w.resume(wire,1,seats={'a':seat}).valuation_history('a',authorized=True)==[]
        assert wire['fingerprint']==history_fingerprint(w.replay(wire))
        return prompts,wire
    a,w=run(8,46.57)
    b,_=run(999,46.57)
    assert a==b
    _,alt=run(8,63.2)
    assert w==alt
    _,low=run(8,20)
    assert w['actions']!=low['actions']


def test_reused_seat_and_handoff():
    seen=[]
    def respond(req):
        info=json.loads(json.loads(req.content)['messages'][-1]['content'])['private']
        seen.append((info['actor'],info['valuations']))
        return response(actions=['idle'],valuations={'v':info['actor']+1})
    def make():
        return LLMSeat(httpx.MockTransport(respond),valuation_keys=['v'])
    w=valuation_world()
    seat=make()
    s=w.session(1,seats={'a':seat,'b':seat})
    list(s.events())
    list(s.events())
    assert sorted(seen[:2])==[(0,{}),(1,{})]
    assert sorted(seen[2:])==[(0,{'v':1}),(1,{'v':2})]
    s.seats[0]=make()
    assert s.valuation_history('a',authorized=True)==[]
    list(s.events())
    assert (0,{}) in seen[-2:]
    other=w.session(2,seats={'a':seat})
    list(other.events())
    assert seen[-1]==(0,{})


@pytest.mark.parametrize('extra',[{'state':{'cash_a':100}}, {'transfers':[]}, {'cost':0},
                        {'scores':[999]}, {'belief':{}}, {'utterance':'ignored'}, {'valuations':{'x':1}},
                        {'valuations':{'resale':True}}, {'valuations':{'resale':81}},
                        {'valuations':{'resale':float('nan')}}])
def test_reject_invalid_updates_and_account_forgery(extra):
    d=trade()
    def reply(req):
        return response(actions=['pay'],rationale='invalid',**extra)
    w=World.from_yaml(json.dumps(d))
    s=w.session(1,seats=dict(a=LLMSeat(httpx.MockTransport(reply),valuation_keys=schema),b=HumanSeat()))
    events=list(s.events({1:['ship']}))
    assert s.budget.requests==3
    assert any(e.get('actor')==0 and e.get('fallback') for e in events)
    assert s.line.world_state.state==d['runtime']['initial_state']
    assert s.valuation_history('a',authorized=True)[0]['updates']=={}


def test_disabled_notes_and_bounds():
    w=valuation_world()
    def reply(req):
        return response(actions=['send'],rationale='x',valuations={'resale':40})
    s=w.session(1,seats={'a':LLMSeat(httpx.MockTransport(reply))})
    list(s.events())
    assert s.line.history[0].decision_meta[0]['fallback'] and s.budget.requests==3
    for bad in [{'v':{'minimum':9,'maximum':2}}, {'v':{'minimum':False}}, {'v':{'write':'balance'}},
                ['v','v'],['bad name'],{'v':{'maximum':float('inf')}}]:
        with pytest.raises(ValueError):
            LLMSeat(valuation_keys=bad)


@pytest.mark.parametrize('parser',[True,False])
@pytest.mark.parametrize('previous',[True,False])
def test_401_plus_execution_noise_never_authorizes(parser,previous):
    d=trade(previous)
    rt=d['runtime']
    rt['execution_noise']=1
    rt['dialogue']=parser
    rt['parser']='model' if parser else 'passthrough'
    for actor in d['actors'].values():
        actor['budget']['energy']=1
    if not previous:
        rule=rt['systems']['exchanges']['trade']
        rule['consent']={'a':'pay'}
        rule['legs']=rule['legs'][:1]
    model='b' if previous else 'a'
    other='a' if previous else 'b'
    def reply(req):
        prompt=json.loads(json.loads(req.content)['messages'][-1]['content'])
        if parser and 'utterance' not in prompt['private']:
            return response(actions=['idle'],utterance='hello',valuations={'resale':7})
        return httpx.Response(401)
    w=World.from_yaml(json.dumps(d))
    seats={model:LLMSeat(httpx.MockTransport(reply),valuation_keys=schema),other:HumanSeat()}
    s=w.session(89,seats=seats)
    with pytest.raises(ValueError,match='fallback cannot authorize'):
        list(s.events({0 if previous else 1:['idle']},credentials={int(previous):{'model':'mock'}}))
    assert s.budget.requests==1+int(parser)
    assert s.line.t==0 and not s.line.history and not s.pending
    assert not s.valuation_history(model,authorized=True)
    assert s.line.world_state.state==rt['initial_state']
    assert w.observe(s,model).info.budget==[1.]
