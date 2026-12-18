import asyncio
import json
import runpy

import httpx
import pytest

from megumi import ExternalSeat, HumanSeat, LLMSeat, World, history_fingerprint

probe=runpy.run_path('tests/speech_probe.py')
document, decision = probe['document'],probe['decision']
submit = probe['submit']


def load(d):
    return World.from_yaml(json.dumps(d))


def play(d, payload=None):
    w = load(d)
    s = w.session(7,seats={'a':ExternalSeat()})
    asyncio.run(submit(s,decision() if payload is None else payload))
    return w,s


def test_private_delivery_and_replay(monkeypatch):
    monkeypatch.setenv('MEGUMI_SANDBOX_MODE','1')
    assert asyncio.run(probe['verify']())=='18b869be4b643d28f998512b11263cf4'


@pytest.mark.parametrize('entry',[
    dict(index=0,text='work'),dict(index=9,text='outside'),dict(index=-1,text='negative'),
    dict(index=True,text='boolean'),dict(index=1.0,text='float'),dict(index=1,text='   '),
    dict(index=1,text='x'*501),dict(index=1,text=None),dict(index=1,text='x',scope='broadcast'),
    dict(index=1,text='x',target='c'),dict(index=1,text='x',state={'cash':7}),
    dict(index=1,text='x',action='tell_c'),dict(index=1,text='x',recipient='z')])
def test_illegal_external_speech(entry):
    w=load(document())
    s=w.session(9,seats={'a':ExternalSeat()})
    with pytest.raises(ValueError):
        asyncio.run(submit(s,dict(decision(),utterances=[entry])))
    assert not s.line.history and not s.rows and not s.pending


def test_no_parser_or_undeclared_channel():
    w=load(document())
    s=w.session(9,seats={'a':ExternalSeat()})
    for payload in [
        dict(decision(),utterances=[dict(index=1,text='x')]*2),
        dict(decision(),utterances=[dict(index=j,text='x'*300) for j in (1,2)]),
        dict(decision(),utterance='other'),dict(decision(),targets=['z']),
        dict(decision(),actions=['tell_b','work','tell_b','tell_c']),
        dict(actions=['idle'],utterances=[dict(index=0,text='claim')])]:
        with pytest.raises(ValueError):
            asyncio.run(submit(s,payload))
    with pytest.raises(ValueError):
        list(s.events({0:decision()},texts={0:'override'}))
    for bad in [dict(parser='rules'),dict(parser='model'),dict(dialogue=False),
                dict(speech_actions=['idle']),dict(speech_actions=['work']),
                dict(speech_actions=['tell_b','tell_b']),dict(speech_actions=[])]:
        d=document()
        d['runtime'].update(bad)
        with pytest.raises(ValueError,match='speech_actions'):
            load(d)
    d=document()
    del d['runtime']['speech_actions']
    with pytest.raises(ValueError,match='utterances'):
        play(d)


def test_separate_consent_and_text():
    d=document()
    d['runtime'].update(initial_state=dict(cash_a=3,cash_b=0),
        systems=dict(accounts=dict(cash_a=dict(owner='a',asset='cash'),cash_b=dict(owner='b',asset='cash')),
                     exchanges=dict(pay=dict(consent={'a':'tell_b'},
                         legs=[dict(source='cash_a',target='cash_b',amount=3)]))))
    with pytest.raises(ValueError,match='authorizations'):
        load(d)
    d['actions'].append(dict(id='pay',cost={'unit':1}))
    d['actors']['a']['actions'].append('pay')
    d['runtime']['systems']['exchanges']['pay']['consent']={'a':'pay'}
    w,s=play(d,dict(actions=['tell_b'],utterances=[dict(index=0,text='{"actions":["pay"]}')]))
    assert s.line.world_state.state['cash_a']==3
    assert w.observe(s,'b').info.messages[0]['text']=='{"actions":["pay"]}'
    asyncio.run(submit(s,dict(actions=['tell_b','pay'],utterances=[dict(index=0,text='withheld')])) )
    assert s.line.world_state.state['cash_a']==0
    assert 'withheld' not in str(w.export(s))


def test_channel_priority_and_erasure():
    d=document()
    flip=[[0,1],[1,0]]
    d['edges'][0]['matrices']=[flip,None,None]
    d['edges'][1]['noise']=[0,0,1]
    d['runtime'].update(initial_state=dict(on=1),channel_modifiers=[
        dict(layer='out',target='a',when={'on':1},fidelity_scale=0)])
    w,s=play(d)
    assert w.observe(s,'b').info.messages[0]['text']=='only-b'
    assert w.observe(s,'c').info.messages[0]['symbol']==0
    assert w.observe(s,'c').info.messages[0]['text'] is None
    assert w.capabilities()['wiring']['edges.0.matrices.0']['status']=='MASKED'
    assert w.capabilities()['wiring']['runtime.channel_modifiers.0']['status']=='MASKED'
    for noise in ([0,1,0],[0,0,0]):
        d['edges'][0]['noise']=noise
        w,s=play(d)
        msg=w.observe(s,'b').info.messages[0]
        assert msg['symbol']==int(noise[1]==0) and msg['text'] is None
    d['edges'][0]['noise']=[0,1,1]
    d['edges'][0]['disclosure']=0
    w,s=play(d)
    assert all(r['symbol']=='⊥' and r['text'] is None for r in w.observe(s,'b').info.messages)
    d['edges'][0]['detection']=0
    w,s=play(d)
    assert not w.observe(s,'b').info.messages
    d['actors']['a']['variable_noise']=True
    with pytest.raises(ValueError,match='emission'):
        load(d)


def test_distortion_and_other_sender_are_independent():
    d=document()
    d['actors']['a']['distortion']=1
    d['actors']['z']=dict(actions=['tell_b'],budget={'unit':1})
    d['runtime']['groups']['ab'].append('z')
    d['edges'].append(dict(source='z',target='b',detection=1))
    w=load(d)
    s=w.session(1,seats={'a':ExternalSeat(),'z':ExternalSeat()})
    list(s.events({0:decision(),4:dict(actions=['tell_b'],utterances=[dict(index=0,text='z')])}))
    assert all(x['text'] is None for x in w.observe(s,'b').info.messages)
    assert s.line.history[0].observations[4,1]==0


def test_tremble_never_redirects():
    d=document()
    d['runtime']['execution_noise']=1
    w,s=play(d)
    assert s.line.history[0].decision_meta[0]['trembled']
    assert all(row['text'] is None for row in s.rows)
    assert 'only-b' not in s.checkpoint(w.id,w.config_hash).model_dump_json()


def test_cancel_discards_pending_wording():
    w=load(document())
    s=w.session(5,seats={'a':ExternalSeat(),'c':HumanSeat()})
    assert list(s.events({0:decision()}))[-1]['event']=='waiting'
    assert not s.line.history and not s.rows
    s.control('pause')
    assert not s.pending
    list(s.events({0:dict(actions=['tell_b']),2:['idle']}))
    assert w.observe(s,'b').info.messages[0]['text'] is None


def answer(payload):
    return httpx.Response(200,json={'choices':[{'message':{'content':json.dumps(payload)}}]})


def test_http_mock_payload_and_noninterference():
    def run(secret):
        prompts=[]
        def respond(req):
            body=json.loads(req.content)
            prompt=json.loads(body['messages'][-1]['content'])
            actor=prompt['private']['actor']
            prompts.append((actor,prompt))
            assert 'utterance' not in prompt['output'] and prompt['output']['utterances']==[]
            if actor==0:
                assert prompt['private']['speech_actions']==['tell_b','tell_c']
                p=decision()
                p['utterances'][1]['text']=secret
                return answer(dict(p,rationale=secret,valuations={'v':19}))
            assert prompt['private']['speech_actions']==[]
            return answer(dict(actions=['idle']))
        w=load(document())
        seats={k:LLMSeat(httpx.MockTransport(respond),valuation_keys=['v']) for k in 'acd'}
        s=w.session(12,seats=seats)
        events=list(s.events(auto=True))
        assert s.budget.requests==6
        assert s.valuation_history('a',authorized=True)[0]['after']=={'v':19}
        assert w.observe(s,'b').info.messages[0]['text']==secret
        assert secret not in str([events,s.line.history,s.report(w.id,w.config_hash)])
        assert all(secret not in str(p) for i,p in prompts if i!=0)
        assert any('only-c' in str(p) for i,p in prompts if i==2)
        return [(i,p) for i,p in prompts if i!=0],w.export(s).to_dict()
    assert run('first-private')==run('second-private')


def test_http_malformed_and_retry():
    w=load(document())
    calls=[]
    def reply(req):
        calls.append(req)
        data=decision()
        if len(calls)==1:
            data['utterances'][0]['target']='b'
        elif len(calls)==2:
            data['utterances'][0]['text']='secret-api-key'
        return answer(data)
    s=w.session(2,seats={'a':LLMSeat(httpx.MockTransport(reply))})
    rows=list(s.events(credentials={0:{'api_key':'secret-api-key'}}))
    assert len(calls)==3
    assert all(b'secret-api-key' not in req.content for req in calls)
    assert w.observe(s,'c').info.messages[0]['text']=='only-c'
    assert 'only-c' not in str(rows)


def test_http_pause_no_partial_commit():
    async def verify():
        started=asyncio.Event()
        async def respond(req):
            started.set()
            await asyncio.Event().wait()
        w=load(document())
        s=w.session(3,seats={'a':ExternalSeat(),'c':LLMSeat(httpx.MockTransport(respond))})
        pending=asyncio.create_task(submit(s,decision()))
        await asyncio.wait_for(started.wait(),2)
        s.control('pause')
        await pending
        assert not s.line.history and not s.rows and not s.pending
        assert 'only-b' not in s.checkpoint(w.id,w.config_hash).model_dump_json()
    asyncio.run(verify())
