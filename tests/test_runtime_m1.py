import asyncio

import json

import httpx

import pytest

import yaml

from megumi.runtime.adapter import build_runtime

from megumi.runtime.session import Session

from megumi.policies.seats import LLMSeat, HumanSeat, ScriptSeat

from megumi.replay.bundle import import_bundle, replay_bundle, history_fingerprint

from megumi.kernel.sandbox import SandboxLimitError

from megumi.schemas import ScenarioTemplate

def scenario(**runtime):
    return ScenarioTemplate.model_validate(dict(rounds=2,focus=['a','b'],noise=[1,1,1],
        actors={k:dict(budget=5,send=1) for k in 'abc'},
        edges=[dict(source='a',target=k,detection=1) for k in 'bc'],
        controls=dict(visibility=1,verification=0,audit=0),runtime=runtime or None))

def test_private_noninterference_and_barrier():
    async def exercise(hidden):
        s=scenario(dialogue=True,observation=['resources','channel'])
        s.edges[0].disclosure=0
        b,_=build_runtime(s)
        requests=[]
        gate=asyncio.Event()
        async def handle(req):
            nonlocal gate
            prompt=json.loads(json.loads(req.content)['messages'][-1]['content'])
            private=prompt['private']
            requests.append((private['actor'],req.content))
            if len(requests)%2:
                gate=asyncio.Event()
                await asyncio.wait_for(gate.wait(),1)
            else:
                gate.set()
            return httpx.Response(200,json={'choices':[{'message':{'content':
                json.dumps(dict(actions=['idle'],thought='ok'))}}]})
        seats={i:LLMSeat(httpx.MockTransport(handle)) for i in [1,2]}
        game=Session(b,{0:HumanSeat(),**seats},99)
        for t in range(2):
            rows=[r async for r in game.stream({0:['send']},texts={0:hidden})]
            assert rows[-1]['event']=='step_settled'
        private=[p for i,p in requests if i==1]
        assert hidden.encode() not in private[1]
        assert hidden.encode() in [p for i,p in requests if i==2][1]
        p=json.loads(json.loads(private[1])['messages'][-1]['content'])['private']
        assert p['messages'][0]['symbol']=='⊥' and p['messages'][0]['text'] is None
        assert p['channel']['0:1']['in'][0]==[0,0,1] and p['budget']==[5,6]
        return private
    assert asyncio.run(exercise('hidden-one'))==asyncio.run(exercise('hidden-two'))

def test_groups_rules_and_v2():
    s=scenario(dialogue=True,parser='rules',rules={'hello':'send'},
               groups={'team':['a','b'],'other':['b','c']},channels={'send':['team']})
    b,_=build_runtime(s)
    assert 'send' not in b.meta['actor_spaces'][2]
    game=Session(b,{0:HumanSeat(),1:ScriptSeat(),2:ScriptSeat()},21)
    for _ in range(2):
        list(game.events({0:['idle']},texts={0:'hello'}))
    assert game.line.history[0].observations[0,1]==1
    assert game.line.history[0].observations[0,2]=='∅'
    report=game.report('sample','1'*32)
    assert report['bundle']['version']==2 and 'hello' not in str(report['bundle'])
    replay=replay_bundle(import_bundle(report['bundle']),b)
    assert history_fingerprint(replay)==history_fingerprint(game.line.history)
    with pytest.raises(ValueError):
        replay_bundle(import_bundle(dict(report['bundle'],fingerprint='0'*32)),b)

def test_model_parser_budget_and_sandbox(monkeypatch):
    s=scenario(dialogue=True,parser='model',calls=1)
    b,_=build_runtime(s)
    calls=[]
    def answer(req):
        calls.append(req)
        return httpx.Response(200,json={'choices':[{'message':{'content':json.dumps(
            dict(actions=['send'],rationale='reason',utterance='hello'))}}]})
    game=Session(b,{0:LLMSeat(httpx.MockTransport(answer)),1:ScriptSeat(),2:ScriptSeat()},1)
    list(game.events(credentials={0:{'model':'local'}},auto=True))
    assert len(calls)==1 and game.line.history[0].decision_meta[0]['parser_fallback']
    assert game.line.history[1].decision_meta[0]['fallback']
    monkeypatch.setenv('MEGUMI_SANDBOX_MODE','1')
    from megumi.policies.llm_bridge import decide_async
    with pytest.raises(SandboxLimitError):
        asyncio.run(decide_async({},[('idle',)],{},httpx.MockTransport(answer)))
    assert len(calls)==1

def test_pause_during_inference_and_atomic_commit():
    async def run():
        b,_=build_runtime(scenario())
        entered=asyncio.Event()
        async def slow(req):
            entered.set()
            await asyncio.Event().wait()
        game=Session(b,{0:LLMSeat(httpx.MockTransport(slow)),1:ScriptSeat(),2:ScriptSeat()},12)
        async def advance():
            return [r async for r in game.stream(auto=True)]
        task=asyncio.create_task(advance())
        await asyncio.wait_for(entered.wait(),2)
        game.control('pause')
        rows=await asyncio.wait_for(task,2)
        assert game.state=='PAUSED' and not game.line.history
        assert not any(r['event']=='seat_decided' for r in rows)
        game.control('abort')
        assert game.state=='ABORTED'
    asyncio.run(run())
